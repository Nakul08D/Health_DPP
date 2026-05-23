import os
import io
import pytest
from unittest.mock import MagicMock

import app.jobs.sftp_ingestion as pipeline


class DummySSHClient:
    def __init__(self):
        self._transport = MagicMock()
        self._sftp = None
        self.connect_args = None
        self.closed = False

    def set_missing_host_key_policy(self, policy):
        return None  # No-op for test stub

    def connect(self, **kwargs):
        # record all args incl. password/pkey
        self.connect_args = kwargs

    def get_transport(self):
        return self._transport

    def open_sftp(self):
        return self._sftp

    def close(self):
        self.closed = True


class DummySFTP:
    def __init__(self, files):
        self.files = files  # dict: name->bytes
        self.removed = []
        self.closed = False

    def listdir(self, path):
        return list(self.files.keys())

    def open(self, path, mode):
        name = os.path.basename(path)
        return io.BytesIO(self.files[name])

    def remove(self, path):
        self.removed.append(path)

    def close(self):
        self.closed = True


class DummyS3Utils:
    def __init__(self):
        self.uploaded = []
        self.bucket_name = "dummy-bucket"

    def upload_fileobj(self, key, fileobj, config=None):
        self.uploaded.append((key, fileobj.read()))
        return {"message": "ok", "key": key}

    def object_exists(self, key: str) -> bool:
        return False


class DummySecrets:
    def __init__(self, data):
        self.data = data

    def get_secret(self, secret_name):
        return self.data


def test_vendor_password_auth_transfer_and_delete(monkeypatch):
    # Configure connecture vendor via multi-vendor envs
    monkeypatch.setenv("VENDORS", "connecture")
    monkeypatch.setenv("CONNECTURE_SFTP_HOST", "h")
    monkeypatch.setenv("CONNECTURE_SFTP_PORT", "21289")
    monkeypatch.setenv("CONNECTURE_SFTP_USER", "u")
    monkeypatch.setenv("CONNECTURE_REMOTE_PATH", "/OAM")
    monkeypatch.setenv("CONNECTURE_SECRET_NAME", "secretX")
    # Disable deletion explicitly for this test
    monkeypatch.setenv("CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS", "false")

    # Secrets: password-based auth
    monkeypatch.setattr(
        pipeline, "SecretsManagerUtils", lambda: DummySecrets({"password": "pw"})
    )

    # Dummy SSH client with SFTP containing one file
    client = DummySSHClient()
    client._sftp = DummySFTP({"a.txt": b"data"})
    monkeypatch.setattr(pipeline.paramiko, "SSHClient", lambda: client)

    # Dummy S3 utils
    dummy_s3 = DummyS3Utils()
    monkeypatch.setattr(pipeline, "s3_utils", dummy_s3)

    vendors = pipeline.get_vendor_configs()
    assert "connecture" in vendors
    cfg = vendors["connecture"]

    entry, result = pipeline.transfer_file_for_vendor("a.txt", cfg)
    assert entry == "a.txt"
    assert isinstance(result, dict) and result.get("message") == "ok"

    # Remote delete should NOT happen
    assert client._sftp.removed == []

    # Password was used in connect args (no pkey)
    assert client.connect_args["password"] == "pw"
    assert "pkey" not in client.connect_args or client.connect_args["pkey"] is None


def test_vendor_config_loads_for_connecture(monkeypatch):
    monkeypatch.setenv("VENDORS", "connecture")
    monkeypatch.setenv("CONNECTURE_SFTP_HOST", "h")
    monkeypatch.setenv("CONNECTURE_SFTP_PORT", "21289")
    monkeypatch.setenv("CONNECTURE_SFTP_USER", "u")
    monkeypatch.setenv("CONNECTURE_REMOTE_PATH", "/OAM")
    monkeypatch.setenv("CONNECTURE_SECRET_NAME", "secretX")
    monkeypatch.setattr(
        pipeline, "SecretsManagerUtils", lambda: DummySecrets({"password": "pw"})
    )
    vendors = pipeline.get_vendor_configs()
    assert "connecture" in vendors


# Additional coverage for vendor paths


def _mk_cfg():
    return pipeline.VendorConfig(
        name="x",
        host="h",
        port=22,
        user="u",
        remote_path="/p",
        secret_name="sec",
        s3_prefix="x",
    )


def test_should_delete_remote_for_vendor_fallback_and_override(monkeypatch):
    cfg = _mk_cfg()
    # Fallback to global
    monkeypatch.delenv("X_DELETE_REMOTE_AFTER_SUCCESS", raising=False)
    monkeypatch.setenv("DELETE_REMOTE_AFTER_SUCCESS", "true")
    assert pipeline.should_delete_remote_for_vendor(cfg) is True
    # Override to false
    monkeypatch.setenv("X_DELETE_REMOTE_AFTER_SUCCESS", "false")
    assert pipeline.should_delete_remote_for_vendor(cfg) is False
    # Override to true
    monkeypatch.setenv("X_DELETE_REMOTE_AFTER_SUCCESS", "true")
    assert pipeline.should_delete_remote_for_vendor(cfg) is True


def test_filter_new_entries_for_vendor_exception_included(monkeypatch):
    class DummyS3:
        bucket_name = "b"

        def object_exists(self, key):
            raise RuntimeError("boom")

    monkeypatch.setattr(pipeline, "s3_utils", DummyS3())
    out = pipeline._filter_new_entries_for_vendor(["a.txt"], "x")
    assert out == ["a.txt"]


def test_process_vendor_listdir_failure(monkeypatch):
    cfg = _mk_cfg()

    class SFTP:
        def listdir(self, p):
            raise RuntimeError("fail")

        def close(self):
            return None  # No-op for test stub

    class SSH:
        def open_sftp(self):
            return SFTP()

        def close(self):
            return None  # No-op for test stub

    monkeypatch.setattr(pipeline, "get_sftp_client_for_vendor", lambda c: SSH())
    resp = pipeline.process_sftp_files_for_vendor(cfg)
    assert resp["statusCode"] == 500


def test_process_vendor_empty_after_filter(monkeypatch):
    cfg = _mk_cfg()

    class SFTP:
        def listdir(self, p):
            return ["a.txt"]

        def close(self):
            return None  # No-op for test stub

    class SSH:
        def open_sftp(self):
            return SFTP()

        def close(self):
            return None  # No-op for test stub

    monkeypatch.setattr(pipeline, "get_sftp_client_for_vendor", lambda c: SSH())
    monkeypatch.setattr(
        pipeline, "_filter_new_entries_for_vendor", lambda entries, prefix: []
    )
    resp = pipeline.process_sftp_files_for_vendor(cfg)
    assert resp["statusCode"] == 200 and "No files" in resp["body"]


def test_process_vendor_parallel_success_and_failure(monkeypatch):
    cfg = _mk_cfg()

    class SFTP:
        def listdir(self, p):
            return ["x.txt", "y.txt"]

        def close(self):
            return None  # No-op for test stub

    class SSH:
        def open_sftp(self):
            return SFTP()

        def close(self):
            return None  # No-op for test stub

    monkeypatch.setattr(pipeline, "get_sftp_client_for_vendor", lambda c: SSH())

    def tf(e, c):
        return (e, {"ok": True}) if e == "x.txt" else (e, False, "err")

    monkeypatch.setattr(pipeline, "transfer_file_for_vendor", tf)
    resp = pipeline.process_sftp_files_for_vendor(cfg)
    assert resp["statusCode"] == 500 and "failed" in resp["body"]


def test_vendor_anonymization_skipped_empty(monkeypatch):
    cfg = _mk_cfg()

    class SFTP:
        def open(self, path, mode):
            return io.BytesIO(b"x")

        def close(self):
            return None  # No-op for test stub

    class SSH:
        def open_sftp(self):
            return SFTP()

        def close(self):
            return None  # No-op for test stub

    monkeypatch.setattr(pipeline, "get_sftp_client_for_vendor", lambda c: SSH())
    monkeypatch.setenv(pipeline.API_ENV, pipeline.DEV_API_ENV)
    monkeypatch.setattr(
        pipeline,
        "anonymize_member",
        type("X", (), {"anonymize": staticmethod(lambda f: None)}),
    )

    # s3 utils shouldn't be called but provide stub anyway
    class S3:
        def upload_fileobj(self, *a, **k):
            return {"message": "ok"}

    monkeypatch.setattr(pipeline, "s3_utils", S3())
    entry, result = pipeline.transfer_file_for_vendor(pipeline.MEMBER_FILENAME, cfg)
    assert isinstance(result, dict) and result.get("message", "").startswith("Skipped")


def test_vendor_delete_after_success_true_and_remove_error(monkeypatch):
    cfg = _mk_cfg()
    attempted = {"remove": False}

    class SFTP:
        def open(self, path, mode):
            return io.BytesIO(b"data")

        def remove(self, path):
            attempted["remove"] = True
            raise RuntimeError("rm fail")

        def close(self):
            return None  # No-op for test stub

    class SSH:
        def open_sftp(self):
            return SFTP()

        def close(self):
            return None  # No-op for test stub

    monkeypatch.setenv("X_DELETE_REMOTE_AFTER_SUCCESS", "true")
    monkeypatch.setattr(pipeline, "get_sftp_client_for_vendor", lambda c: SSH())

    class S3:
        def upload_fileobj(self, *a, **k):
            return {"message": "ok"}

    monkeypatch.setattr(pipeline, "s3_utils", S3())
    entry, result = pipeline.transfer_file_for_vendor("a.txt", cfg)
    assert isinstance(result, dict) and attempted["remove"] is True


def test_run_ingestion_for_unknown_vendor(monkeypatch):
    monkeypatch.setenv("VENDORS", "")
    out = pipeline.run_ingestion_for_vendor("unknown")
    assert out["statusCode"] == 400 and "Unknown vendor" in out["body"]


def test_transfer_file_for_vendor_ssh_exception_retry(monkeypatch):
    cfg = _mk_cfg()
    # Make get_sftp_client_for_vendor raise SSHException both attempts
    attempts = {"n": 0}

    def client_fail(_):
        attempts["n"] += 1
        raise pipeline.SSHException("banner")

    monkeypatch.setattr(pipeline, "get_sftp_client_for_vendor", client_fail)
    entry, ok, msg = pipeline.transfer_file_for_vendor("a.txt", cfg)
    assert ok is False and "banner" in msg and attempts["n"] == 2


def test_transfer_file_for_vendor_generic_exception(monkeypatch):
    cfg = _mk_cfg()
    monkeypatch.setattr(
        pipeline,
        "get_sftp_client_for_vendor",
        lambda c: (_ for _ in ()).throw(Exception("boom")),
    )
    entry, ok, msg = pipeline.transfer_file_for_vendor("a.txt", cfg)
    assert ok is False and "boom" in msg


# Additional vendor coverage targets


def test_filter_new_entries_for_vendor_no_bucket(monkeypatch):
    class S3:
        bucket_name = ""  # falsy bucket

        def object_exists(self, key):
            raise AssertionError("should not be called")

    monkeypatch.setattr(pipeline, "s3_utils", S3())
    out = pipeline._filter_new_entries_for_vendor(["a.txt"], "x")
    assert out == ["a.txt"]


def test_vendor_delete_after_success_true_successful_remove(monkeypatch):
    cfg = _mk_cfg()
    removed = []

    class SFTP:
        def open(self, path, mode):
            return io.BytesIO(b"data")

        def remove(self, path):
            removed.append(path)

        def close(self):
            return None  # No-op for test stub

    class SSH:
        def open_sftp(self):
            return SFTP()

        def close(self):
            return None  # No-op for test stub

    monkeypatch.setenv("X_DELETE_REMOTE_AFTER_SUCCESS", "true")
    monkeypatch.setattr(pipeline, "get_sftp_client_for_vendor", lambda c: SSH())

    class S3:
        def upload_fileobj(self, *a, **k):
            return {"message": "ok"}

    monkeypatch.setattr(pipeline, "s3_utils", S3())
    entry, result = pipeline.transfer_file_for_vendor("a.txt", cfg)
    assert isinstance(result, dict) and removed


def test_process_vendor_filter_exception_pass(monkeypatch):
    cfg = _mk_cfg()

    class SFTP:
        def listdir(self, p):
            return ["a.txt"]

        def close(self):
            return None  # No-op for test stub

    class SSH:
        def open_sftp(self):
            return SFTP()

        def close(self):
            return None  # No-op for test stub

    monkeypatch.setattr(pipeline, "get_sftp_client_for_vendor", lambda c: SSH())
    monkeypatch.setattr(
        pipeline,
        "_filter_new_entries_for_vendor",
        lambda entries, prefix: (_ for _ in ()).throw(Exception("oops")),
    )
    monkeypatch.setattr(
        pipeline, "transfer_file_for_vendor", lambda e, c: (e, {"ok": True})
    )
    resp = pipeline.process_sftp_files_for_vendor(cfg)
    assert resp["statusCode"] == 200


def test_process_vendor_parallel_future_exception(monkeypatch):
    cfg = _mk_cfg()

    class SFTP:
        def listdir(self, p):
            return ["x.txt", "y.txt"]

        def close(self):
            return None  # No-op for test stub

    class SSH:
        def open_sftp(self):
            return SFTP()

        def close(self):
            return None  # No-op for test stub

    monkeypatch.setattr(pipeline, "get_sftp_client_for_vendor", lambda c: SSH())

    def tf(e, c):
        if e == "x.txt":
            return (e, {"ok": True})
        raise RuntimeError("boom")

    monkeypatch.setattr(pipeline, "transfer_file_for_vendor", tf)
    resp = pipeline.process_sftp_files_for_vendor(cfg)
    assert resp["statusCode"] == 500 and "failed" in resp["body"]


def test_run_ingestion_for_vendor_success_delegates(monkeypatch):
    cfg = _mk_cfg()
    monkeypatch.setattr(pipeline, "get_vendor_configs", lambda: {"x": cfg})
    monkeypatch.setattr(
        pipeline, "process_sftp_files_for_vendor", lambda c: {"ok": True}
    )
    out = pipeline.run_ingestion_for_vendor("x")
    assert out == {"ok": True}


def test_process_vendor_initial_no_entries(monkeypatch):
    cfg = _mk_cfg()

    class SFTP:
        def listdir(self, p):
            return []

        def close(self):
            return None  # No-op for test stub

    class SSH:
        def open_sftp(self):
            return SFTP()

        def close(self):
            return None  # No-op for test stub

    monkeypatch.setattr(pipeline, "get_sftp_client_for_vendor", lambda c: SSH())
    resp = pipeline.process_sftp_files_for_vendor(cfg)
    assert resp["statusCode"] == 200 and "No files" in resp["body"]


def test_reveleer820_processing_does_not_publish_coreapi_sqs(monkeypatch):
    cfg = pipeline.VendorConfig(
        name="reveleer820",
        host="h",
        port=22,
        user="u",
        remote_path="/x",
        secret_name="sec",
        s3_prefix="reveleer/cms820",
    )
    monkeypatch.delenv("COREAPI_SQS_JOB_QUEUE_URL", raising=False)
    monkeypatch.delenv("SQS_JOB_QUEUE_URL", raising=False)
    monkeypatch.delenv("SQS_QUEUE_URL", raising=False)

    class SFTP:
        def listdir(self, _path):
            return ["f1.txt"]

        def close(self):
            return None

    class SSH:
        def open_sftp(self):
            return SFTP()

        def close(self):
            return None

    monkeypatch.setattr(pipeline, "get_sftp_client_for_vendor", lambda c: SSH())
    monkeypatch.setattr(
        pipeline, "transfer_file_for_vendor", lambda e, c: (e, {"ok": True})
    )

    resp = pipeline.process_sftp_files_for_vendor(cfg)

    assert resp["statusCode"] == 200
    assert hasattr(pipeline, "_publish_reveleer820_sqs_messages") is False
