"""
Tests for Reveleer 834 EECS SFTP ingestion job.
"""
import os
import pytest
from unittest.mock import patch, MagicMock, PropertyMock

from app.jobs.reveleer_834_ingestion import (
    run_reveleer_834_ingestion,
    process_reveleer_834_files,
    _build_s3_prefix,
    _resolve_remote_path,
    _list_remote_files,
    _filter_existing,
    _transfer_file,
    _transfer_one_file,
    _get_sftp_client,
    VENDOR_NAME,
    SFTP_SETTINGS_KEY,
    REVELEER_B2BI_TP_ENV,
    DEFAULT_TRADING_PARTNER_ID,
    LOG_PREFIX,
)


# ---------------------------------------------------------------------------
# _build_s3_prefix
# ---------------------------------------------------------------------------
class TestBuildS3Prefix:
    """Tests for building the S3 key prefix."""

    @patch.dict(os.environ, {REVELEER_B2BI_TP_ENV: "tp-abc123"})
    def test_uses_env_var(self):
        assert _build_s3_prefix() == "reveleer/inbound/834/input/tp-abc123"

    @patch.dict(os.environ, {}, clear=True)
    def test_uses_default_when_env_not_set(self):
        # Ensure the env var is not set
        os.environ.pop(REVELEER_B2BI_TP_ENV, None)
        assert _build_s3_prefix() == f"reveleer/inbound/834/input/{DEFAULT_TRADING_PARTNER_ID}"


# ---------------------------------------------------------------------------
# _resolve_remote_path
# ---------------------------------------------------------------------------
class TestResolveRemotePath:
    """Tests for resolving the SFTP remote directory."""

    VENDOR_CONFIG = {
        "sftp_settings": {
            "EECS_834": {
                "remote_directory": "/VOYAGER_MA/UAT/File_Transfer/From_Dynamic/EECS_834/QUEUE",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_Dynamic/EECS_834/QUEUE",
            }
        }
    }

    @patch.dict(os.environ, {"API_ENV": "development"})
    def test_non_prod_uses_uat(self):
        path = _resolve_remote_path(self.VENDOR_CONFIG)
        assert path == "/VOYAGER_MA/UAT/File_Transfer/From_Dynamic/EECS_834/QUEUE"

    @patch.dict(os.environ, {"API_ENV": "production"})
    def test_prod_uses_prod(self):
        path = _resolve_remote_path(self.VENDOR_CONFIG)
        assert path == "/VOYAGER_MA/Prod/File_Transfer/From_Dynamic/EECS_834/QUEUE"

    @patch.dict(os.environ, {"API_ENV": "prod"})
    def test_prod_short_alias(self):
        path = _resolve_remote_path(self.VENDOR_CONFIG)
        assert path == "/VOYAGER_MA/Prod/File_Transfer/From_Dynamic/EECS_834/QUEUE"

    @patch.dict(os.environ, {"API_ENV": "development"})
    def test_missing_eecs_key_raises(self):
        with pytest.raises(ValueError, match="No remote directory configured"):
            _resolve_remote_path({"sftp_settings": {}})

    @patch.dict(os.environ, {"API_ENV": "development"})
    def test_strips_trailing_slash(self):
        cfg = {
            "sftp_settings": {
                "EECS_834": {
                    "remote_directory": "/some/path/",
                    "remote_directory_prod": "/prod/path/",
                }
            }
        }
        assert _resolve_remote_path(cfg) == "/some/path"


# ---------------------------------------------------------------------------
# _list_remote_files
# ---------------------------------------------------------------------------
class TestListRemoteFiles:
    """Tests for listing remote SFTP files."""

    def test_returns_sorted_non_directory_files(self):
        sftp = MagicMock()
        sftp.list_files.return_value = [
            {"name": "b_file.834", "is_directory": False},
            {"name": "subdir", "is_directory": True},
            {"name": "a_file.834", "is_directory": False},
        ]
        result = _list_remote_files(sftp, "/remote")
        assert result == ["a_file.834", "b_file.834"]
        sftp.list_files.assert_called_once_with("/remote")

    def test_returns_empty_when_no_files(self):
        sftp = MagicMock()
        sftp.list_files.return_value = []
        assert _list_remote_files(sftp, "/remote") == []


# ---------------------------------------------------------------------------
# _filter_existing
# ---------------------------------------------------------------------------
class TestFilterExisting:
    """Tests for filtering out files that already exist in S3."""

    def test_filters_existing_files(self):
        s3 = MagicMock()
        s3.bucket_name = "my-bucket"
        s3.object_exists.side_effect = lambda k: k.endswith("exists.834")

        result = _filter_existing(
            ["exists.834", "new.834"], s3, "reveleer/inbound/834/input/tp-x"
        )
        assert result == ["new.834"]

    def test_keeps_all_on_error(self):
        s3 = MagicMock()
        s3.bucket_name = "my-bucket"
        s3.object_exists.side_effect = Exception("boom")

        result = _filter_existing(["a.834"], s3, "prefix")
        assert result == ["a.834"]

    def test_keeps_all_when_no_bucket(self):
        s3 = MagicMock()
        s3.bucket_name = ""
        result = _filter_existing(["a.834"], s3, "prefix")
        assert result == ["a.834"]


# ---------------------------------------------------------------------------
# _transfer_file
# ---------------------------------------------------------------------------
class TestTransferFile:
    """Tests for the single-file transfer function."""

    def test_success(self):
        sftp = MagicMock()
        fake_fobj = MagicMock()
        fake_fobj.__enter__ = MagicMock(return_value=fake_fobj)
        fake_fobj.__exit__ = MagicMock(return_value=False)
        sftp._sftp_client.open.return_value = fake_fobj

        s3 = MagicMock()
        s3.upload_fileobj.return_value = {"message": "Upload successful", "key": "k"}

        name, ok, err = _transfer_file(sftp, "/remote", "f.834", s3, "prefix")
        assert ok is True
        assert err is None
        s3.upload_fileobj.assert_called_once_with(key="prefix/f.834", fileobj=fake_fobj)

    def test_s3_error(self):
        sftp = MagicMock()
        fake_fobj = MagicMock()
        fake_fobj.__enter__ = MagicMock(return_value=fake_fobj)
        fake_fobj.__exit__ = MagicMock(return_value=False)
        sftp._sftp_client.open.return_value = fake_fobj

        s3 = MagicMock()
        s3.upload_fileobj.return_value = {"error": "AccessDenied"}

        name, ok, err = _transfer_file(sftp, "/remote", "f.834", s3, "prefix")
        assert ok is False
        assert "AccessDenied" in err

    def test_exception(self):
        sftp = MagicMock()
        sftp._ensure_connected.side_effect = Exception("network down")

        s3 = MagicMock()

        name, ok, err = _transfer_file(sftp, "/remote", "f.834", s3, "prefix")
        assert ok is False
        assert "network down" in err


# ---------------------------------------------------------------------------
# _transfer_one_file (thread wrapper)
# ---------------------------------------------------------------------------
class TestTransferOneFile:
    """Tests for the thread-safe single-file wrapper."""

    @patch("app.jobs.reveleer_834_ingestion._get_sftp_client")
    def test_success(self, mock_get_sftp):
        sftp = MagicMock()
        sftp.__enter__ = MagicMock(return_value=sftp)
        sftp.__exit__ = MagicMock(return_value=False)
        fake_fobj = MagicMock()
        fake_fobj.__enter__ = MagicMock(return_value=fake_fobj)
        fake_fobj.__exit__ = MagicMock(return_value=False)
        sftp._sftp_client.open.return_value = fake_fobj
        mock_get_sftp.return_value = sftp

        s3 = MagicMock()
        s3.upload_fileobj.return_value = {"message": "ok"}

        name, ok, err = _transfer_one_file({}, "/remote", "f.834", s3, "prefix")
        assert ok is True

    @patch("app.jobs.reveleer_834_ingestion._get_sftp_client")
    def test_connect_failure(self, mock_get_sftp):
        mock_get_sftp.side_effect = Exception("auth failed")
        name, ok, err = _transfer_one_file({}, "/remote", "f.834", MagicMock(), "prefix")
        assert ok is False
        assert "auth failed" in err


# ---------------------------------------------------------------------------
# _get_sftp_client
# ---------------------------------------------------------------------------
class TestGetSftpClient:
    """Tests for SFTP client creation."""

    @patch("app.jobs.reveleer_834_ingestion.create_sftp_client_from_vendor_config")
    @patch("app.jobs.reveleer_834_ingestion.SecretsManagerUtils")
    def test_creates_client(self, mock_sm_class, mock_factory):
        mock_sm = MagicMock()
        mock_sm.get_secret.return_value = {"Host": "h", "User": "u"}
        mock_sm_class.return_value = mock_sm

        vendor_cfg = {"secret_name": "reveleer-sftp-cred", "secret_keys": {}, "sftp_settings": {}}
        _get_sftp_client(vendor_cfg)

        mock_factory.assert_called_once_with(vendor_cfg, {"Host": "h", "User": "u"})

    @patch("app.jobs.reveleer_834_ingestion.SecretsManagerUtils")
    def test_raises_on_secret_error(self, mock_sm_class):
        mock_sm = MagicMock()
        mock_sm.get_secret.return_value = {"error": "not found"}
        mock_sm_class.return_value = mock_sm

        with pytest.raises(Exception, match="Failed to retrieve secrets"):
            _get_sftp_client({"secret_name": "bad"})


# ---------------------------------------------------------------------------
# process_reveleer_834_files (integration-style)
# ---------------------------------------------------------------------------
class TestProcessReveleer834Files:
    """Integration-style tests for the main processing function."""

    @patch("app.jobs.reveleer_834_ingestion.S3Utils")
    @patch("app.jobs.reveleer_834_ingestion._transfer_one_file")
    @patch("app.jobs.reveleer_834_ingestion._get_sftp_client")
    @patch("app.jobs.reveleer_834_ingestion._resolve_remote_path")
    @patch("app.jobs.reveleer_834_ingestion.get_vendor_sftp_config")
    @patch.dict(os.environ, {REVELEER_B2BI_TP_ENV: "tp-test", "S3_BUCKET": "bucket"})
    def test_success(self, mock_vendor, mock_path, mock_sftp, mock_xfer, mock_s3_cls):
        mock_vendor.return_value = {"secret_name": "s", "sftp_settings": {}}
        mock_path.return_value = "/remote"

        sftp = MagicMock()
        sftp.__enter__ = MagicMock(return_value=sftp)
        sftp.__exit__ = MagicMock(return_value=False)
        sftp.list_files.return_value = [
            {"name": "a.834", "is_directory": False},
            {"name": "b.834", "is_directory": False},
        ]
        mock_sftp.return_value = sftp

        s3 = MagicMock()
        s3.bucket_name = "bucket"
        s3.object_exists.return_value = False
        mock_s3_cls.return_value = s3

        mock_xfer.return_value = ("a.834", True, None)

        result = process_reveleer_834_files()
        assert result["statusCode"] == 200

    @patch("app.jobs.reveleer_834_ingestion.get_vendor_sftp_config")
    def test_no_vendor_config(self, mock_vendor):
        mock_vendor.return_value = None
        result = process_reveleer_834_files()
        assert result["statusCode"] == 400

    @patch("app.jobs.reveleer_834_ingestion._resolve_remote_path")
    @patch("app.jobs.reveleer_834_ingestion.get_vendor_sftp_config")
    def test_bad_remote_path(self, mock_vendor, mock_path):
        mock_vendor.return_value = {"sftp_settings": {}}
        mock_path.side_effect = ValueError("No remote directory configured")
        result = process_reveleer_834_files()
        assert result["statusCode"] == 400

    @patch("app.jobs.reveleer_834_ingestion.S3Utils")
    @patch("app.jobs.reveleer_834_ingestion._get_sftp_client")
    @patch("app.jobs.reveleer_834_ingestion._resolve_remote_path")
    @patch("app.jobs.reveleer_834_ingestion.get_vendor_sftp_config")
    @patch.dict(os.environ, {REVELEER_B2BI_TP_ENV: "tp-test", "S3_BUCKET": "b"})
    def test_sftp_connect_failure(self, mock_vendor, mock_path, mock_sftp, mock_s3_cls):
        mock_vendor.return_value = {"secret_name": "s", "sftp_settings": {}}
        mock_path.return_value = "/remote"
        mock_sftp.side_effect = Exception("connect failed")
        mock_s3_cls.return_value = MagicMock()

        result = process_reveleer_834_files()
        assert result["statusCode"] == 500
        assert "SFTP connect failed" in result["body"]

    @patch("app.jobs.reveleer_834_ingestion.S3Utils")
    @patch("app.jobs.reveleer_834_ingestion._get_sftp_client")
    @patch("app.jobs.reveleer_834_ingestion._resolve_remote_path")
    @patch("app.jobs.reveleer_834_ingestion.get_vendor_sftp_config")
    @patch.dict(os.environ, {REVELEER_B2BI_TP_ENV: "tp-test", "S3_BUCKET": "b"})
    def test_no_files(self, mock_vendor, mock_path, mock_sftp, mock_s3_cls):
        mock_vendor.return_value = {"secret_name": "s", "sftp_settings": {}}
        mock_path.return_value = "/remote"
        sftp = MagicMock()
        sftp.__enter__ = MagicMock(return_value=sftp)
        sftp.__exit__ = MagicMock(return_value=False)
        sftp.list_files.return_value = []
        mock_sftp.return_value = sftp
        mock_s3_cls.return_value = MagicMock()

        result = process_reveleer_834_files()
        assert result["statusCode"] == 200
        assert "No files" in result["body"]

    @patch("app.jobs.reveleer_834_ingestion.S3Utils")
    @patch("app.jobs.reveleer_834_ingestion._transfer_one_file")
    @patch("app.jobs.reveleer_834_ingestion._get_sftp_client")
    @patch("app.jobs.reveleer_834_ingestion._resolve_remote_path")
    @patch("app.jobs.reveleer_834_ingestion.get_vendor_sftp_config")
    @patch.dict(os.environ, {REVELEER_B2BI_TP_ENV: "tp-test", "S3_BUCKET": "b"})
    def test_partial_failure(self, mock_vendor, mock_path, mock_sftp, mock_xfer, mock_s3_cls):
        mock_vendor.return_value = {"secret_name": "s", "sftp_settings": {}}
        mock_path.return_value = "/remote"

        sftp = MagicMock()
        sftp.__enter__ = MagicMock(return_value=sftp)
        sftp.__exit__ = MagicMock(return_value=False)
        sftp.list_files.return_value = [
            {"name": "ok.834", "is_directory": False},
            {"name": "bad.834", "is_directory": False},
        ]
        mock_sftp.return_value = sftp

        s3 = MagicMock()
        s3.bucket_name = "b"
        s3.object_exists.return_value = False
        mock_s3_cls.return_value = s3

        def xfer_side_effect(cfg, rp, fn, s3u, pfx):
            if fn == "ok.834":
                return "ok.834", True, None
            return "bad.834", False, "upload error"

        mock_xfer.side_effect = xfer_side_effect

        result = process_reveleer_834_files()
        assert result["statusCode"] == 500


# ---------------------------------------------------------------------------
# run_reveleer_834_ingestion (top-level entry)
# ---------------------------------------------------------------------------
class TestRunReveleer834Ingestion:
    """Tests for the public entry point."""

    @patch("app.jobs.reveleer_834_ingestion.process_reveleer_834_files")
    def test_success(self, mock_process):
        mock_process.return_value = {"statusCode": 200, "body": "ok"}
        result = run_reveleer_834_ingestion()
        assert result["statusCode"] == 200

    @patch("app.jobs.reveleer_834_ingestion.process_reveleer_834_files")
    def test_unexpected_exception(self, mock_process):
        mock_process.side_effect = RuntimeError("kaboom")
        result = run_reveleer_834_ingestion()
        assert result["statusCode"] == 500
        assert "kaboom" in result["body"]


# ---------------------------------------------------------------------------
# SQS dispatcher registration (smoke test)
# ---------------------------------------------------------------------------
class TestSQSDispatcherRegistration:
    """Verify the job is registered in SQSJobDispatcher."""

    @patch("app.services.sqs_job_dispatcher.run_reveleer_834_ingestion")
    def test_reveleer_834_ingestion_registered(self, mock_run):
        mock_run.return_value = {"statusCode": 200, "body": "ok"}
        from app.services.sqs_job_dispatcher import SQSJobDispatcher

        dispatcher = SQSJobDispatcher()
        assert "reveleer_834_ingestion" in dispatcher.get_available_job_types()


# ---------------------------------------------------------------------------
# vendor_sftp_config — EECS_834 key presence
# ---------------------------------------------------------------------------
class TestVendorConfigEECS834:
    """Verify EECS_834 is present in vendor_sftp_config for Reveleer."""

    def test_eecs_834_key_exists(self):
        from app.config.vendor_sftp_config import get_vendor_sftp_config

        cfg = get_vendor_sftp_config("reveleer")
        assert cfg is not None
        eecs = cfg["sftp_settings"]["EECS_834"]
        assert "remote_directory" in eecs
        assert "remote_directory_prod" in eecs
        assert "QUEUE" in eecs["remote_directory_prod"]
