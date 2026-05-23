"""
Tests for Papa 837 SFTP ingestion job.
"""
import os
import pytest
from unittest.mock import patch, MagicMock

from app.jobs.papa_837_ingestion import (
    run_papa_837_ingestion,
    process_papa_837_files,
    _build_s3_prefix,
    _resolve_post_upload_mode,
    _resolve_remote_path,
    _resolve_archive_remote_path,
    _list_remote_files,
    _filter_existing,
    _transfer_file,
    _archive_remote_file,
    _transfer_one_file,
    _get_sftp_client,
    VENDOR_NAME,
    SFTP_SETTINGS_KEY,
    PAPA_B2BI_TP_ENV,
    DEFAULT_TRADING_PARTNER_ID,
    LOG_PREFIX,
)



# ---------------------------------------------------------------------------
# _build_s3_prefix
# ---------------------------------------------------------------------------
class TestBuildS3Prefix:
    """Tests for building the S3 key prefix."""

    @patch.dict(os.environ, {PAPA_B2BI_TP_ENV: "tp-abc123"})
    def test_uses_env_var(self):
        assert _build_s3_prefix() == "papa/inbound/837P/input/tp-abc123"

    @patch.dict(os.environ, {}, clear=True)
    def test_uses_default_when_env_not_set(self):
        os.environ.pop(PAPA_B2BI_TP_ENV, None)
        assert _build_s3_prefix() == f"papa/inbound/837P/input/{DEFAULT_TRADING_PARTNER_ID}"


# ---------------------------------------------------------------------------
# _resolve_remote_path
# ---------------------------------------------------------------------------
class TestResolveRemotePath:
    """Tests for resolving the SFTP remote directory."""

    VENDOR_CONFIG = {
        "sftp_settings": {
            "EDI_837": {
                "remote_directory": "/sftp-joinpapa/healthy-mississippi/reporting-encounter/test",
                "remote_directory_prod": "/sftp-joinpapa/healthy-mississippi/reporting-encounter/",
            }
        }
    }

    @patch.dict(os.environ, {"API_ENV": "development"})
    def test_non_prod_uses_dev(self):
        path = _resolve_remote_path(self.VENDOR_CONFIG)
        assert path == "/sftp-joinpapa/healthy-mississippi/reporting-encounter/test"

    @patch.dict(os.environ, {"API_ENV": "production"})
    def test_prod_uses_prod(self):
        path = _resolve_remote_path(self.VENDOR_CONFIG)
        assert path == "/sftp-joinpapa/healthy-mississippi/reporting-encounter"

    @patch.dict(os.environ, {"API_ENV": "prod"})
    def test_prod_short_alias(self):
        path = _resolve_remote_path(self.VENDOR_CONFIG)
        assert path == "/sftp-joinpapa/healthy-mississippi/reporting-encounter"

    @patch.dict(os.environ, {"API_ENV": "development"})
    def test_missing_edi_key_raises(self):
        with pytest.raises(ValueError, match="No remote directory configured"):
            _resolve_remote_path({"sftp_settings": {}})

    @patch.dict(os.environ, {"API_ENV": "development"})
    def test_strips_trailing_slash(self):
        cfg = {
            "sftp_settings": {
                "EDI_837": {
                    "remote_directory": "/some/path/",
                    "remote_directory_prod": "/prod/path/",
                }
            }
        }
        assert _resolve_remote_path(cfg) == "/some/path"


# ---------------------------------------------------------------------------
# _resolve_archive_remote_path / _resolve_post_upload_mode
# ---------------------------------------------------------------------------
class TestArchivePathAndMode:
    """Tests for archive path and post-upload mode resolution."""

    VENDOR_CONFIG = {
        "sftp_settings": {
            "EDI_837": {
                "remote_directory_archive": "/sftp-joinpapa/healthy-mississippi/reporting-encounter/test/archive",
                "remote_directory_prod_archive": "/sftp-joinpapa/healthy-mississippi/reporting-encounter/archive/",
            }
        }
    }

    @patch.dict(os.environ, {"API_ENV": "development"})
    def test_archive_non_prod_uses_dev_archive(self):
        assert _resolve_archive_remote_path(self.VENDOR_CONFIG) == "/sftp-joinpapa/healthy-mississippi/reporting-encounter/test/archive"

    @patch.dict(os.environ, {"API_ENV": "production"})
    def test_archive_prod_uses_prod_archive(self):
        assert _resolve_archive_remote_path(self.VENDOR_CONFIG) == "/sftp-joinpapa/healthy-mississippi/reporting-encounter/archive"

    @patch.dict(os.environ, {"API_ENV": "development"})
    def test_missing_archive_path_raises(self):
        with pytest.raises(ValueError, match="No archive remote directory configured"):
            _resolve_archive_remote_path({"sftp_settings": {"EDI_837": {}}})

    @patch("app.jobs.papa_837_ingestion.PAPA_SFTP_UPLOAD_MOVE", False)
    def test_mode_copy_when_flag_false(self):
        assert _resolve_post_upload_mode() is False

    @patch("app.jobs.papa_837_ingestion.PAPA_SFTP_UPLOAD_MOVE", True)
    def test_mode_move_from_constant(self):
        assert _resolve_post_upload_mode() is True

    @patch("app.jobs.papa_837_ingestion.PAPA_SFTP_UPLOAD_MOVE", 1)
    def test_mode_truthy_flag_moves(self):
        assert _resolve_post_upload_mode() is True


# ---------------------------------------------------------------------------
# _list_remote_files
# ---------------------------------------------------------------------------
class TestListRemoteFiles:
    """Tests for listing remote SFTP files."""

    def test_returns_sorted_non_directory_files(self):
        sftp = MagicMock()
        sftp.list_files.return_value = [
            {"name": "b_file.837", "is_directory": False},
            {"name": "subdir", "is_directory": True},
            {"name": "a_file.837", "is_directory": False},
        ]
        result = _list_remote_files(sftp, "/remote")
        assert result == ["a_file.837", "b_file.837"]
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
        s3.object_exists.side_effect = lambda k: k.endswith("exists.837")

        result = _filter_existing(
            ["exists.837", "new.837"], s3, "papa/inbound/837/input/tp-x"
        )
        assert result == ["new.837"]

    def test_keeps_all_on_error(self):
        s3 = MagicMock()
        s3.bucket_name = "my-bucket"
        s3.object_exists.side_effect = Exception("boom")

        result = _filter_existing(["a.837"], s3, "prefix")
        assert result == ["a.837"]

    def test_keeps_all_when_no_bucket(self):
        s3 = MagicMock()
        s3.bucket_name = ""
        result = _filter_existing(["a.837"], s3, "prefix")
        assert result == ["a.837"]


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

        name, ok, err = _transfer_file(sftp, "/remote", "f.837", s3, "prefix")
        assert ok is True
        assert err is None
        s3.upload_fileobj.assert_called_once_with(key="prefix/f.837", fileobj=fake_fobj)

    def test_s3_error(self):
        sftp = MagicMock()
        fake_fobj = MagicMock()
        fake_fobj.__enter__ = MagicMock(return_value=fake_fobj)
        fake_fobj.__exit__ = MagicMock(return_value=False)
        sftp._sftp_client.open.return_value = fake_fobj

        s3 = MagicMock()
        s3.upload_fileobj.return_value = {"error": "AccessDenied"}

        name, ok, err = _transfer_file(sftp, "/remote", "f.837", s3, "prefix")
        assert ok is False
        assert "AccessDenied" in err

    def test_exception(self):
        sftp = MagicMock()
        sftp._ensure_connected.side_effect = Exception("network down")

        s3 = MagicMock()

        name, ok, err = _transfer_file(sftp, "/remote", "f.837", s3, "prefix")
        assert ok is False
        assert "network down" in err


# ---------------------------------------------------------------------------
# _archive_remote_file
# ---------------------------------------------------------------------------
class TestArchiveRemoteFile:
    """Tests for post-upload archive behavior."""

    def _build_sftp_mock(self):
        sftp = MagicMock()

        src = MagicMock()
        src.__enter__ = MagicMock(return_value=src)
        src.__exit__ = MagicMock(return_value=False)
        src.read.side_effect = [b"abc", b""]

        dst = MagicMock()
        dst.__enter__ = MagicMock(return_value=dst)
        dst.__exit__ = MagicMock(return_value=False)

        def open_side_effect(path, mode):
            return src if mode == "rb" else dst

        sftp._sftp_client.open.side_effect = open_side_effect
        return sftp, src, dst

    def test_copy_mode_keeps_source(self):
        sftp, _src, dst = self._build_sftp_mock()

        _archive_remote_file(
            sftp=sftp,
            remote_path="/remote",
            archive_path="/archive",
            filename="f.837",
            post_upload_mode=False,
        )

        sftp.create_directory.assert_called_once_with("/archive")
        sftp.delete_file.assert_not_called()
        assert dst.write.call_count == 1

    def test_move_mode_moves_source(self):
        sftp, _src, _dst = self._build_sftp_mock()

        _archive_remote_file(
            sftp=sftp,
            remote_path="/remote",
            archive_path="/archive",
            filename="f.837",
            post_upload_mode=True,
        )

        sftp.delete_file.assert_called_once_with("/remote/f.837")


# ---------------------------------------------------------------------------
# _transfer_one_file (thread wrapper)
# ---------------------------------------------------------------------------
class TestTransferOneFile:
    """Tests for the thread-safe single-file wrapper."""

    @patch("app.jobs.papa_837_ingestion._archive_remote_file")
    @patch("app.jobs.papa_837_ingestion._get_sftp_client")
    def test_success(self, mock_get_sftp, mock_archive):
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

        name, ok, err = _transfer_one_file({}, "/remote", "/archive", False, "f.837", s3, "prefix")
        assert ok is True
        mock_archive.assert_called_once()

    @patch("app.jobs.papa_837_ingestion._get_sftp_client")
    def test_connect_failure(self, mock_get_sftp):
        mock_get_sftp.side_effect = Exception("auth failed")
        name, ok, err = _transfer_one_file({}, "/remote", "/archive", False, "f.837", MagicMock(), "prefix")
        assert ok is False
        assert "auth failed" in err

    @patch("app.jobs.papa_837_ingestion._rollback_uploaded_s3_object")
    @patch("app.jobs.papa_837_ingestion._get_sftp_client")
    def test_archive_failure_after_upload(self, mock_get_sftp, mock_rollback):
        sftp = MagicMock()
        sftp.__enter__ = MagicMock(return_value=sftp)
        sftp.__exit__ = MagicMock(return_value=False)

        fake_fobj = MagicMock()
        fake_fobj.__enter__ = MagicMock(return_value=fake_fobj)
        fake_fobj.__exit__ = MagicMock(return_value=False)
        sftp._sftp_client.open.return_value = fake_fobj

        # Upload path succeeds, archive copy path fails.
        def open_side_effect(path, mode):
            if mode == "rb":
                return fake_fobj
            raise RuntimeError("archive write denied")

        sftp._sftp_client.open.side_effect = open_side_effect
        mock_get_sftp.return_value = sftp

        s3 = MagicMock()
        s3.upload_fileobj.return_value = {"message": "ok"}
        mock_rollback.return_value = None

        _name, ok, err = _transfer_one_file({}, "/remote", "/archive", False, "f.837", s3, "prefix")
        assert ok is False
        assert "failed to archive" in err
        mock_rollback.assert_called_once_with(s3, "prefix/f.837")

    @patch("app.jobs.papa_837_ingestion._rollback_uploaded_s3_object")
    @patch("app.jobs.papa_837_ingestion._get_sftp_client")
    def test_archive_failure_with_rollback_failure_in_error(self, mock_get_sftp, mock_rollback):
        sftp = MagicMock()
        sftp.__enter__ = MagicMock(return_value=sftp)
        sftp.__exit__ = MagicMock(return_value=False)

        fake_fobj = MagicMock()
        fake_fobj.__enter__ = MagicMock(return_value=fake_fobj)
        fake_fobj.__exit__ = MagicMock(return_value=False)

        def open_side_effect(path, mode):
            if mode == "rb":
                return fake_fobj
            raise RuntimeError("archive write denied")

        sftp._sftp_client.open.side_effect = open_side_effect
        mock_get_sftp.return_value = sftp

        s3 = MagicMock()
        s3.upload_fileobj.return_value = {"message": "ok"}
        mock_rollback.return_value = "S3 rollback failed for s3://bucket/prefix/f.837: denied"

        _name, ok, err = _transfer_one_file({}, "/remote", "/archive", False, "f.837", s3, "prefix")
        assert ok is False
        assert "failed to archive" in err
        assert "S3 rollback failed" in err


# ---------------------------------------------------------------------------
# _get_sftp_client
# ---------------------------------------------------------------------------
class TestGetSftpClient:
    """Tests for SFTP client creation."""

    @patch("app.jobs.papa_837_ingestion.create_sftp_client_from_vendor_config")
    @patch("app.jobs.papa_837_ingestion.SecretsManagerUtils")
    def test_creates_client(self, mock_sm_class, mock_factory):
        mock_sm = MagicMock()
        mock_sm.get_secret.return_value = {"Host": "h", "Username": "u"}
        mock_sm_class.return_value = mock_sm

        vendor_cfg = {"secret_name": "Papas_Sftp_Cred", "secret_keys": {}, "sftp_settings": {}}
        _get_sftp_client(vendor_cfg)

        mock_factory.assert_called_once_with(vendor_cfg, {"Host": "h", "Username": "u"})

    @patch("app.jobs.papa_837_ingestion.SecretsManagerUtils")
    def test_raises_on_secret_error(self, mock_sm_class):
        mock_sm = MagicMock()
        mock_sm.get_secret.return_value = {"error": "not found"}
        mock_sm_class.return_value = mock_sm

        with pytest.raises(Exception, match="Failed to retrieve secrets"):
            _get_sftp_client({"secret_name": "bad"})


# ---------------------------------------------------------------------------
# process_papa_837_files (integration-style)
# ---------------------------------------------------------------------------
class TestProcessPapa837Files:
    """Integration-style tests for the main processing function."""

    @patch("app.jobs.papa_837_ingestion.S3Utils")
    @patch("app.jobs.papa_837_ingestion._archive_one_file")
    @patch("app.jobs.papa_837_ingestion._transfer_one_file")
    @patch("app.jobs.papa_837_ingestion._get_sftp_client")
    @patch("app.jobs.papa_837_ingestion._resolve_archive_remote_path")
    @patch("app.jobs.papa_837_ingestion._resolve_remote_path")
    @patch("app.jobs.papa_837_ingestion.get_vendor_sftp_config")
    @patch.dict(os.environ, {PAPA_B2BI_TP_ENV: "tp-test", "S3_BUCKET": "b"})
    def test_success(self, mock_vendor, mock_path, mock_archive_path, mock_sftp, mock_xfer, mock_archive_one, mock_s3_cls):
        mock_vendor.return_value = {"secret_name": "s", "sftp_settings": {}}
        mock_path.return_value = "/remote"
        mock_archive_path.return_value = "/archive"

        sftp = MagicMock()
        sftp.__enter__ = MagicMock(return_value=sftp)
        sftp.__exit__ = MagicMock(return_value=False)
        sftp.list_files.return_value = [
            {"name": "a.837", "is_directory": False},
            {"name": "b.837", "is_directory": False},
        ]
        mock_sftp.return_value = sftp

        s3 = MagicMock()
        s3.bucket_name = "bucket"
        s3.object_exists.return_value = False
        mock_s3_cls.return_value = s3

        mock_xfer.return_value = ("a.837", True, None)

        result = process_papa_837_files()
        assert result["statusCode"] == 200

    @patch("app.jobs.papa_837_ingestion.get_vendor_sftp_config")
    def test_no_vendor_config(self, mock_vendor):
        mock_vendor.return_value = None
        result = process_papa_837_files()
        assert result["statusCode"] == 400

    @patch("app.jobs.papa_837_ingestion._resolve_remote_path")
    @patch("app.jobs.papa_837_ingestion.get_vendor_sftp_config")
    def test_bad_remote_path(self, mock_vendor, mock_path):
        mock_vendor.return_value = {"sftp_settings": {}}
        mock_path.side_effect = ValueError("No remote directory configured")
        result = process_papa_837_files()
        assert result["statusCode"] == 400

    @patch("app.jobs.papa_837_ingestion.S3Utils")
    @patch("app.jobs.papa_837_ingestion._get_sftp_client")
    @patch("app.jobs.papa_837_ingestion._resolve_archive_remote_path")
    @patch("app.jobs.papa_837_ingestion._resolve_remote_path")
    @patch("app.jobs.papa_837_ingestion.get_vendor_sftp_config")
    @patch.dict(os.environ, {PAPA_B2BI_TP_ENV: "tp-test", "S3_BUCKET": "b"})
    def test_sftp_connect_failure(self, mock_vendor, mock_path, mock_archive_path, mock_sftp, mock_s3_cls):
        mock_vendor.return_value = {"secret_name": "s", "sftp_settings": {}}
        mock_path.return_value = "/remote"
        mock_archive_path.return_value = "/archive"
        mock_sftp.side_effect = Exception("connect failed")
        mock_s3_cls.return_value = MagicMock()

        result = process_papa_837_files()
        assert result["statusCode"] == 500
        assert "SFTP connect failed" in result["body"]

    @patch("app.jobs.papa_837_ingestion.S3Utils")
    @patch("app.jobs.papa_837_ingestion._get_sftp_client")
    @patch("app.jobs.papa_837_ingestion._resolve_archive_remote_path")
    @patch("app.jobs.papa_837_ingestion._resolve_remote_path")
    @patch("app.jobs.papa_837_ingestion.get_vendor_sftp_config")
    @patch.dict(os.environ, {PAPA_B2BI_TP_ENV: "tp-test", "S3_BUCKET": "b"})
    def test_no_files(self, mock_vendor, mock_path, mock_archive_path, mock_sftp, mock_s3_cls):
        mock_vendor.return_value = {"secret_name": "s", "sftp_settings": {}}
        mock_path.return_value = "/remote"
        mock_archive_path.return_value = "/archive"
        sftp = MagicMock()
        sftp.__enter__ = MagicMock(return_value=sftp)
        sftp.__exit__ = MagicMock(return_value=False)
        sftp.list_files.return_value = []
        mock_sftp.return_value = sftp
        mock_s3_cls.return_value = MagicMock()

        result = process_papa_837_files()
        assert result["statusCode"] == 200
        assert "No files" in result["body"]

    @patch("app.jobs.papa_837_ingestion.S3Utils")
    @patch("app.jobs.papa_837_ingestion._transfer_one_file")
    @patch("app.jobs.papa_837_ingestion._get_sftp_client")
    @patch("app.jobs.papa_837_ingestion._resolve_archive_remote_path")
    @patch("app.jobs.papa_837_ingestion._resolve_remote_path")
    @patch("app.jobs.papa_837_ingestion.get_vendor_sftp_config")
    @patch.dict(os.environ, {PAPA_B2BI_TP_ENV: "tp-test", "S3_BUCKET": "b"})
    def test_partial_failure(self, mock_vendor, mock_path, mock_archive_path, mock_sftp, mock_xfer, mock_s3_cls):
        mock_vendor.return_value = {"secret_name": "s", "sftp_settings": {}}
        mock_path.return_value = "/remote"
        mock_archive_path.return_value = "/archive"

        sftp = MagicMock()
        sftp.__enter__ = MagicMock(return_value=sftp)
        sftp.__exit__ = MagicMock(return_value=False)
        sftp.list_files.return_value = [
            {"name": "ok.837", "is_directory": False},
            {"name": "bad.837", "is_directory": False},
        ]
        mock_sftp.return_value = sftp

        s3 = MagicMock()
        s3.bucket_name = "b"
        s3.object_exists.return_value = False
        mock_s3_cls.return_value = s3

        def xfer_side_effect(cfg, rp, ap, mode, fn, s3u, pfx):
            if fn == "ok.837":
                return "ok.837", True, None
            return "bad.837", False, "upload error"

        mock_xfer.side_effect = xfer_side_effect

        result = process_papa_837_files()
        assert result["statusCode"] == 500

    @patch("app.jobs.papa_837_ingestion.S3Utils")
    @patch("app.jobs.papa_837_ingestion._archive_one_file")
    @patch("app.jobs.papa_837_ingestion._transfer_one_file")
    @patch("app.jobs.papa_837_ingestion._get_sftp_client")
    @patch("app.jobs.papa_837_ingestion._resolve_archive_remote_path")
    @patch("app.jobs.papa_837_ingestion._resolve_remote_path")
    @patch("app.jobs.papa_837_ingestion.get_vendor_sftp_config")
    @patch.dict(os.environ, {PAPA_B2BI_TP_ENV: "tp-test", "S3_BUCKET": "b"})
    def test_duplicate_files_are_archived_without_upload(
        self,
        mock_vendor,
        mock_path,
        mock_archive_path,
        mock_sftp,
        mock_xfer,
        mock_archive_one,
        mock_s3_cls,
    ):
        mock_vendor.return_value = {"secret_name": "s", "sftp_settings": {}}
        mock_path.return_value = "/remote"
        mock_archive_path.return_value = "/archive"

        sftp = MagicMock()
        sftp.__enter__ = MagicMock(return_value=sftp)
        sftp.__exit__ = MagicMock(return_value=False)
        sftp.list_files.return_value = [
            {"name": "dup.837", "is_directory": False},
        ]
        mock_sftp.return_value = sftp

        s3 = MagicMock()
        s3.bucket_name = "b"
        s3.object_exists.return_value = True
        mock_s3_cls.return_value = s3

        mock_archive_one.return_value = ("dup.837", True, None)

        result = process_papa_837_files()

        assert result["statusCode"] == 200
        assert "No new files to transfer; archived 1 duplicate file(s)" in result["body"]
        mock_archive_one.assert_called_once()
        mock_xfer.assert_not_called()

    @patch("app.jobs.papa_837_ingestion.S3Utils")
    @patch("app.jobs.papa_837_ingestion._archive_one_file")
    @patch("app.jobs.papa_837_ingestion._transfer_one_file")
    @patch("app.jobs.papa_837_ingestion._get_sftp_client")
    @patch("app.jobs.papa_837_ingestion._resolve_archive_remote_path")
    @patch("app.jobs.papa_837_ingestion._resolve_remote_path")
    @patch("app.jobs.papa_837_ingestion.get_vendor_sftp_config")
    @patch.dict(os.environ, {PAPA_B2BI_TP_ENV: "tp-test", "S3_BUCKET": "b"})
    def test_duplicate_archive_failure_returns_500(
        self,
        mock_vendor,
        mock_path,
        mock_archive_path,
        mock_sftp,
        mock_xfer,
        mock_archive_one,
        mock_s3_cls,
    ):
        mock_vendor.return_value = {"secret_name": "s", "sftp_settings": {}}
        mock_path.return_value = "/remote"
        mock_archive_path.return_value = "/archive"

        sftp = MagicMock()
        sftp.__enter__ = MagicMock(return_value=sftp)
        sftp.__exit__ = MagicMock(return_value=False)
        sftp.list_files.return_value = [
            {"name": "dup.837", "is_directory": False},
        ]
        mock_sftp.return_value = sftp

        s3 = MagicMock()
        s3.bucket_name = "b"
        s3.object_exists.return_value = True
        mock_s3_cls.return_value = s3

        mock_archive_one.return_value = ("dup.837", False, "archive denied")

        result = process_papa_837_files()

        assert result["statusCode"] == 500
        assert result["body"]["failed"][0]["file"] == "dup.837"
        mock_xfer.assert_not_called()


# ---------------------------------------------------------------------------
# run_papa_837_ingestion (top-level entry)
# ---------------------------------------------------------------------------
class TestRunPapa837Ingestion:
    """Tests for the public entry point."""

    @patch("app.jobs.papa_837_ingestion.process_papa_837_files")
    def test_success(self, mock_process):
        mock_process.return_value = {"statusCode": 200, "body": "ok"}
        result = run_papa_837_ingestion()
        assert result["statusCode"] == 200

    @patch("app.jobs.papa_837_ingestion.process_papa_837_files")
    def test_unexpected_exception(self, mock_process):
        mock_process.side_effect = RuntimeError("kaboom")
        result = run_papa_837_ingestion()
        assert result["statusCode"] == 500
        assert "kaboom" in result["body"]


# ---------------------------------------------------------------------------
# SQS dispatcher registration (smoke test)
# ---------------------------------------------------------------------------
class TestSQSDispatcherRegistration:
    """Verify the job is registered in SQSJobDispatcher."""

    @patch("app.services.sqs_job_dispatcher.run_papa_837_ingestion")
    def test_papa_837_ingestion_registered(self, mock_run):
        mock_run.return_value = {"statusCode": 200, "body": "ok"}
        from app.services.sqs_job_dispatcher import SQSJobDispatcher

        dispatcher = SQSJobDispatcher()
        assert "papa_837_ingestion" in dispatcher.get_available_job_types()


# ---------------------------------------------------------------------------
# vendor_sftp_config — EDI_837 key presence
# ---------------------------------------------------------------------------
class TestVendorConfigEDI837:
    """Verify EDI_837 is present in vendor_sftp_config for Papa."""

    def test_edi_837_key_exists(self):
        from app.config.vendor_sftp_config import get_vendor_sftp_config

        cfg = get_vendor_sftp_config("papa")
        assert cfg is not None
        edi = cfg["sftp_settings"]["EDI_837"]
        assert "remote_directory" in edi
        assert "remote_directory_prod" in edi
        assert "reporting-encounter" in edi["remote_directory"]
