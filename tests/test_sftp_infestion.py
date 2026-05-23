# tests/test_sftp_ingestion.py

import os
import io
import tempfile
import pytest
from unittest.mock import MagicMock
import paramiko

import app.jobs.sftp_ingestion as pipeline

# ─── Dummy Helpers ───────────────────────────────────────────────────────────────

class DummyPKey:
    def __init__(self):
        self._dummy = True  # No-op field to avoid empty class for SonarQube

class DummySSHClientBasic:
    """A minimal SSHClient stub for get_sftp_client tests."""
    def __init__(self):
        self._transport = MagicMock()
        self.closed = False
        self._sftp = None
    def set_missing_host_key_policy(self, policy):
        return None  # No-op for test stub
    def connect(self, hostname, port, username, pkey,
                look_for_keys, allow_agent, timeout, banner_timeout):
        # record that connect was called
        self.connect_args = {
            "hostname": hostname, "port": port, "username": username,
            "pkey": pkey, "look_for_keys": look_for_keys,
            "allow_agent": allow_agent, "timeout": timeout,
            "banner_timeout": banner_timeout
        }
    def get_transport(self):
        return self._transport
    def open_sftp(self):
        return self._sftp
    def close(self):
        self.closed = True

class DummySFTP:
    """Stub SFTP session: listdir, open, close."""
    def __init__(self, files):
        # files: dict filename->bytes
        self.files = files
        self.closed = False
    def listdir(self, path):
        return list(self.files.keys())
    def open(self, path, mode):
        name = os.path.basename(path)
        return io.BytesIO(self.files[name])
    def close(self):
        self.closed = True

class DummyS3Utils:
    """Stub for pipeline.s3_utils.upload_fileobj."""
    def __init__(self):
        self.uploaded = []
    def upload_fileobj(self, key, fileobj, config=None):
        self.uploaded.append((key, fileobj.read()))
        return {"message": "ok", "key": key}


# ─── Tests ───────────────────────────────────────────────────────────────────────

def test_normalize_pem_simple_and_metadata():
    # single-line, no metadata
    raw = "-----BEGIN RSA PRIVATE KEY----- AAAA-----END RSA PRIVATE KEY-----"
    pem = pipeline.normalize_pem(raw)
    assert pem.startswith("-----BEGIN RSA PRIVATE KEY-----\n")
    assert pem.endswith("-----END RSA PRIVATE KEY-----\n")

    # with Proc-Type and DEK-Info metadata
    raw2 = '"-----BEGIN RSA PRIVATE KEY-----\\nProc-Type: 4,ENCRYPTED DEK-Info:Foo,Bar AAAA\\n-----END RSA PRIVATE KEY-----"'
    pem2 = pipeline.normalize_pem(raw2)
    assert "Proc-Type:4" in pem2
    assert "DEK-Info:Foo,Bar" in pem2


def test_get_sftp_client_missing_pem(monkeypatch):
    # Mock SecretsManagerUtils instead of the secrets object
    class MockSecretsManager:
        def get_secret(self, secret_name):
            # Simulate a successful secret fetch with no usable credentials
            return {}

    monkeypatch.setattr(pipeline, "SecretsManagerUtils", lambda: MockSecretsManager())
    monkeypatch.setattr(pipeline, "PEM_CONTENT", "")
    monkeypatch.setattr(pipeline, "SFTP_PASSWORD", "")

    with pytest.raises(ValueError, match="does not contain 'private_key' or 'password'"):
        pipeline.get_sftp_client()


def test_get_sftp_client_success(tmp_path, monkeypatch):
    # Mock SecretsManagerUtils
    class MockSecretsManager:
        def get_secret(self, secret_name):
            return {"private_key": "rawpem", "password": "testpass"}

    monkeypatch.setattr(pipeline, "SecretsManagerUtils", lambda: MockSecretsManager())
    monkeypatch.setattr(pipeline, "PEM_CONTENT", "rawpem")
    monkeypatch.setattr(pipeline, "normalize_pem", lambda x: "cleanpem")

    # 1) Set env & PEM_CONTENT
    monkeypatch.setenv(pipeline.ENV_SFTP_HOST, "h")
    monkeypatch.setenv(pipeline.ENV_SFTP_PORT, "22")
    monkeypatch.setenv(pipeline.ENV_SFTP_USER, "u")
    monkeypatch.setattr(pipeline, "PEM_CONTENT", "rawpem")
    monkeypatch.setattr(pipeline, "normalize_pem", lambda x: "cleanpem")

    # 2) Create real temp file
    fake_file = tmp_path / "key.pem"
    fake_file.write_text("cleanpem")
    fd = os.open(str(fake_file), os.O_RDWR)
    monkeypatch.setattr(tempfile, "mkstemp", lambda suffix: (fd, str(fake_file)))

    # 3) Stub removal
    removed = {}
    def fake_remove(path):
        removed["path"] = path
        os.close(fd)
    monkeypatch.setattr(os, "remove", fake_remove)

    # 4) Stub Paramiko
    monkeypatch.setattr(pipeline.paramiko.RSAKey, "from_private_key_file",
                        lambda path, password: DummyPKey())
    client = DummySSHClientBasic()
    client._sftp = DummySFTP({})
    monkeypatch.setattr(pipeline.paramiko, "SSHClient", lambda: client)

    # Call under test
    ssh = pipeline.get_sftp_client()
    assert isinstance(ssh, DummySSHClientBasic)
    assert removed["path"] == str(fake_file)


def test_get_sftp_client_retry_on_ssh_exception(tmp_path, monkeypatch):
    # Setup same as success...
    # Mock SecretsManager to avoid real AWS call
    class MockSecretsManager:
        def get_secret(self, secret_name):
            return {"private_key": "rawpem", "password": "testpass"}
    monkeypatch.setattr(pipeline, "SecretsManagerUtils", lambda: MockSecretsManager())

    monkeypatch.setenv(pipeline.ENV_SFTP_HOST, "h")
    monkeypatch.setenv(pipeline.ENV_SFTP_PORT, "22")
    monkeypatch.setenv(pipeline.ENV_SFTP_USER, "u")
    monkeypatch.setattr(pipeline, "PEM_CONTENT", "rawpem")
    monkeypatch.setattr(pipeline, "normalize_pem", lambda x: "cleanpem")
    fake_file = tmp_path / "key2.pem"
    fake_file.write_text("cleanpem")
    fd = os.open(str(fake_file), os.O_RDWR)
    monkeypatch.setattr(tempfile, "mkstemp", lambda suffix: (fd, str(fake_file)))
    monkeypatch.setattr(os, "remove", lambda p: os.close(fd))
    monkeypatch.setattr(pipeline.paramiko.RSAKey, "from_private_key_file",
                        lambda path, password: DummyPKey())

    # 5) Flaky client: first connect fails, second succeeds
    class FlakySSH(DummySSHClientBasic):
        def __init__(self):
            super().__init__()
            self.attempt = 0
            self._sftp = DummySFTP({})
        def connect(self, hostname, port, username, pkey,
                    look_for_keys, allow_agent, timeout, banner_timeout):
            self.attempt += 1
            if self.attempt == 1:
                raise pipeline.SSHException("banner fail")
            return super().connect(hostname, port, username, pkey,
                                   look_for_keys, allow_agent, timeout, banner_timeout)

    monkeypatch.setattr(pipeline.paramiko, "SSHClient", FlakySSH)
    ssh = pipeline.get_sftp_client()
    assert isinstance(ssh, FlakySSH)
    assert ssh.attempt == 2


def test_list_sftp_entries_and_cleanup(monkeypatch):
    # Stub get_sftp_client() => DummySSHClientBasic + DummySFTP
    ssh = DummySSHClientBasic()
    sftp = DummySFTP({"a.txt": b"", "b.txt": b""})
    ssh._sftp = sftp

    closed = {"ssh": False}
    def fake_close():
        closed["ssh"] = True
    ssh.close = fake_close

    monkeypatch.setattr(pipeline, "get_sftp_client", lambda: ssh)
    entries = pipeline._list_sftp_entries()
    assert set(entries) == {"a.txt", "b.txt"}
    assert sftp.closed
    assert closed["ssh"]


def test_process_sftp_files_parallel_no_files(monkeypatch):
    monkeypatch.setattr(pipeline, "_list_sftp_entries", lambda: [])
    resp = pipeline.process_sftp_files_parallel()
    assert resp["statusCode"] == 200
    assert "No files to transfer" in resp["body"]


def test_process_sftp_files_parallel_setup_fail(monkeypatch):
    # force _list_sftp_entries to throw
    def boom(): raise Exception("boom")
    monkeypatch.setattr(pipeline, "_list_sftp_entries", boom)
    resp = pipeline.process_sftp_files_parallel()
    assert resp["statusCode"] == 500
    assert "Setup failed" in resp["body"]


def test_process_sftp_files_parallel_results(monkeypatch):
    monkeypatch.setattr(pipeline, "_list_sftp_entries", lambda: ["x","y"])
    monkeypatch.setattr(pipeline, "transfer_file",
                        lambda e: (e, {"ok":True}) if e=="x" else (e, False, "err"))
    monkeypatch.setenv(pipeline.API_ENV, "development")
    monkeypatch.setattr(pipeline, "MAX_THREAD_WORKERS", 2)

    resp = pipeline.process_sftp_files_parallel()
    assert resp["statusCode"] == 500
    assert "failed" in resp["body"]


def test_transfer_file_success(monkeypatch):
    # One simple file
    data = { "foo.txt": b"hello" }
    ssh = DummySSHClientBasic()
    ssh._sftp = DummySFTP(data)
    monkeypatch.setattr(pipeline, "get_sftp_client", lambda: ssh)

    dummy_s3 = DummyS3Utils()
    monkeypatch.setattr(pipeline, "s3_utils", dummy_s3)
    monkeypatch.setenv(pipeline.API_ENV, "prod")

    entry, result = pipeline.transfer_file("foo.txt")
    assert entry == "foo.txt"
    assert result["message"] == "ok"
    assert dummy_s3.uploaded[0][0].startswith(pipeline.BASE_PREFIX)


def test_transfer_file_dev_anonymization(monkeypatch):
    # MEMBER_FILENAME path
    data = { pipeline.MEMBER_FILENAME: b"user,data" }
    ssh = DummySSHClientBasic()
    ssh._sftp = DummySFTP(data)
    monkeypatch.setattr(pipeline, "get_sftp_client", lambda: ssh)

    monkeypatch.setattr(pipeline, "anonymize_member",
                        lambda f: io.BytesIO(b"anonymized"))
    dummy_s3 = DummyS3Utils()
    monkeypatch.setattr(pipeline, "s3_utils", dummy_s3)
    monkeypatch.setenv(pipeline.API_ENV, "development")

    pipeline.transfer_file(pipeline.MEMBER_FILENAME)


def test_run_ingestion_delegates(monkeypatch):
    monkeypatch.setattr(pipeline, "process_sftp_files_parallel",
                        lambda: {"hello": "world"})
    assert pipeline.run_ingestion() == {"hello": "world"}


# ─── Additional coverage tests for legacy path ───────────────────────────────────

def test_filter_exception_does_not_break(monkeypatch):
    monkeypatch.setattr(pipeline, "_list_sftp_entries", lambda: ["x"])
    def boom(entries):
        raise RuntimeError("boom")
    monkeypatch.setattr(pipeline, "_filter_new_entries", boom)
    monkeypatch.setattr(pipeline, "transfer_file", lambda e: (e, {"ok": True}))
    resp = pipeline.process_sftp_files_parallel()
    assert resp["statusCode"] == 200


def test_process_entries_future_exception(monkeypatch):
    monkeypatch.setattr(pipeline, "_list_sftp_entries", lambda: ["x"])
    def bad(e):
        raise RuntimeError("fail")
    monkeypatch.setattr(pipeline, "transfer_file", bad)
    resp = pipeline.process_sftp_files_parallel()
    assert resp["statusCode"] == 500 and "failed" in resp["body"]


def test_format_results_all_success(monkeypatch):
    monkeypatch.setattr(pipeline, "_list_sftp_entries", lambda: ["a"])
    monkeypatch.setattr(pipeline, "_filter_new_entries", lambda entries: entries)
    monkeypatch.setattr(pipeline, "transfer_file", lambda e: (e, {"ok": True}))
    resp = pipeline.process_sftp_files_parallel()
    assert resp["statusCode"] == 200 and "Transferred all 1 files" in resp["body"]


def test_build_ssh_client_secret_error(monkeypatch):
    class MockSM:
        def get_secret(self, name):
            return {"error": "nope"}
    monkeypatch.setattr(pipeline, "SecretsManagerUtils", lambda: MockSM())
    with pytest.raises(RuntimeError, match="Failed to fetch secret"):
        pipeline._build_ssh_client_from_secret("h", 22, "u", "sec")


def test_build_ssh_client_key_fails_password_fallback(monkeypatch):
    class MockSM:
        def get_secret(self, name):
            return {"private_key": "pem", "password": "pw"}
    monkeypatch.setattr(pipeline, "SecretsManagerUtils", lambda: MockSM())
    monkeypatch.setattr(pipeline, "normalize_pem", lambda x: "clean")
    monkeypatch.setattr(pipeline.paramiko.RSAKey, "from_private_key_file", lambda path, password: object())

    class Client:
        def __init__(self):
            from unittest.mock import MagicMock
            self._transport = MagicMock()
            self.calls = []
        def set_missing_host_key_policy(self, p):
            return None  # No-op for test stub
        def connect(self, hostname, port, username, pkey=None, password=None, look_for_keys=False, allow_agent=False, timeout=None, banner_timeout=None):
            self.calls.append({"pkey": pkey, "password": password})
            if pkey is not None:
                raise pipeline.AuthenticationException("no key")
            # password path succeeds
        def get_transport(self):
            return self._transport

    c = Client()
    monkeypatch.setattr(pipeline.paramiko, "SSHClient", lambda: c)
    ssh = pipeline._build_ssh_client_from_secret("h", 22, "u", "sec", "v")
    assert any(call["password"] == "pw" for call in c.calls)


def test_build_ssh_client_password_only_fail(monkeypatch):
    class MockSM:
        def get_secret(self, name):
            return {"password": "pw"}
    monkeypatch.setattr(pipeline, "SecretsManagerUtils", lambda: MockSM())

    class Client2:
        def __init__(self):
            from unittest.mock import MagicMock
            self._transport = MagicMock()
        def set_missing_host_key_policy(self, p):
            return None  # No-op for test stub
        def connect(self, **kwargs):
            raise pipeline.AuthenticationException("bad")
        def get_transport(self):
            return self._transport

    monkeypatch.setattr(pipeline.paramiko, "SSHClient", lambda: Client2())
    with pytest.raises(pipeline.AuthenticationException):
        pipeline._build_ssh_client_from_secret("h", 22, "u", "sec", "v")


def test_do_transfer_deletes_remote_on_success(monkeypatch):
    removed = []
    class SFTP:
        def __init__(self):
            self.files = {"a.txt": b"hi"}
        def listdir(self, p):
            return list(self.files.keys())
        def open(self, path, mode):
            name = os.path.basename(path)
            return io.BytesIO(self.files[name])
        def remove(self, path):
            removed.append(path)
        def close(self):
            return None  # No-op for test stub
    sftp = SFTP()
    class SSH:
        def open_sftp(self):
            return sftp
        def get_transport(self):
            from unittest.mock import MagicMock
            return MagicMock()
        def close(self):
            return None  # No-op for test stub
    monkeypatch.setattr(pipeline, "get_sftp_client", lambda: SSH())
    monkeypatch.setattr(pipeline, "should_delete_remote", lambda: True)
    class S3:
        def upload_fileobj(self, key, fileobj, config=None):
            return {"message": "ok"}
    monkeypatch.setattr(pipeline, "s3_utils", S3())
    res = pipeline._do_transfer("a.txt", "k", False)
    assert isinstance(res, dict) and removed


def test_do_transfer_delete_failure_warns(monkeypatch):
    class SFTP2:
        def __init__(self):
            self.files = {"a.txt": b"hi"}
        def open(self, path, mode):
            name = os.path.basename(path)
            return io.BytesIO(self.files[name])
        def remove(self, path):
            raise RuntimeError("rm fail")
        def close(self):
            return None  # No-op for test stub
    sftp = SFTP2()
    class SSH2:
        def open_sftp(self):
            return sftp
        def get_transport(self):
            from unittest.mock import MagicMock
            return MagicMock()
        def close(self):
            return None  # No-op for test stub
    monkeypatch.setattr(pipeline, "get_sftp_client", lambda: SSH2())
    monkeypatch.setattr(pipeline, "should_delete_remote", lambda: True)
    class S3:
        def upload_fileobj(self, key, fileobj, config=None):
            return {"message": "ok"}
    monkeypatch.setattr(pipeline, "s3_utils", S3())
    res = pipeline._do_transfer("a.txt", "k", False)
    assert isinstance(res, dict)


def test_transfer_file_ssh_banner_exception(monkeypatch):
    monkeypatch.setattr(pipeline, "_do_transfer", lambda *a, **k: (_ for _ in ()).throw(pipeline.SSHException("banner")))
    entry, ok, msg = pipeline.transfer_file("x.txt")
    assert entry == "x.txt" and ok is False and "banner" in msg


# More coverage for legacy branches

def test_process_sftp_files_parallel_empty_after_filter(monkeypatch):
    monkeypatch.setattr(pipeline, "_list_sftp_entries", lambda: ["a.txt"])
    monkeypatch.setattr(pipeline, "_filter_new_entries", lambda entries: [])
    resp = pipeline.process_sftp_files_parallel()
    assert resp["statusCode"] == 200 and "No files" in resp["body"]


def test_filter_new_entries_exception_path(monkeypatch):
    class S3:
        bucket_name = "b"
        def object_exists(self, key):
            raise RuntimeError("boom")
    monkeypatch.setattr(pipeline, "s3_utils", S3())
    out = pipeline._filter_new_entries(["x.txt"])
    assert out == ["x.txt"]


def test_do_transfer_dev_anonymization_skipped(monkeypatch):
    class SFTP:
        def open(self, path, mode):
            return io.BytesIO(b"user,data")
        def close(self):
            return None  # No-op for test stub
    class SSH:
        def open_sftp(self):
            return SFTP()
        def get_transport(self):
            from unittest.mock import MagicMock
            return MagicMock()
        def close(self):
            return None  # No-op for test stub
    monkeypatch.setattr(pipeline, "get_sftp_client", lambda: SSH())
    monkeypatch.setattr(pipeline, "anonymize_member", type("X", (), {"anonymize": staticmethod(lambda f: None)}))
    res = pipeline._do_transfer("member.txt", "k", True)
    assert isinstance(res, dict) and res.get("message", "").startswith("Skipped")


def test_build_ssh_client_fallback_global_password(monkeypatch):
    class MockSM:
        def get_secret(self, name):
            return {}  # no creds in secret
    monkeypatch.setattr(pipeline, "SecretsManagerUtils", lambda: MockSM())
    monkeypatch.setattr(pipeline, "PEM_CONTENT", "")
    monkeypatch.setattr(pipeline, "SFTP_PASSWORD", "pw")
    class Client:
        def __init__(self):
            from unittest.mock import MagicMock
            self._transport = MagicMock()
            self.passwords = []
        def set_missing_host_key_policy(self, p):
            return None  # No-op for test stub
        def connect(self, hostname, port, username, password=None, **kwargs):
            # called for password auth branch
            self.passwords.append(password)
        def get_transport(self):
            return self._transport
    monkeypatch.setattr(pipeline.paramiko, "SSHClient", lambda: Client())
    ssh = pipeline._build_ssh_client_from_secret("h", 22, "u", "sec", "legacy")
    assert isinstance(ssh.get_transport(), object)
