"""Unit tests for SDSClaimStatusSFTPService."""

import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.services.sds_claim_status_sftp_service import (
    SDSClaimStatusSFTPService,
    SDSClaimStatusValidationError,
    run_sds_claim_status_sftp_delivery,
)
from app.utils.sftp_util import SFTPError


VALID_HEADER = ",".join([f"col{i}" for i in range(49)])
VALID_ROW = ",".join([f"val{i}" for i in range(49)])
VALID_ROW_WITH_QUOTED_COMMA = '"value, with comma",' + ",".join(
    [f"val{i}" for i in range(48)]
)
VALID_CONTENT = f"{VALID_HEADER}\n{VALID_ROW}\n{VALID_ROW}\n"


def _write(path: str, content: str) -> str:
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def _make_service(**overrides):
    """Build a service with S3 client + secrets manager mocked out."""
    env = {
        "S3_BUCKET": "test-bucket",
        "API_ENV": overrides.pop("api_env", "production"),
    }
    with (
        patch.dict(os.environ, env, clear=False),
        patch("app.services.sds_claim_status_sftp_service.S3Utils") as mock_s3_cls,
        patch(
            "app.services.sds_claim_status_sftp_service.SecretsManagerUtils"
        ) as mock_secrets_cls,
    ):
        mock_s3 = MagicMock()
        mock_s3.s3_client = MagicMock()
        mock_s3_cls.return_value = mock_s3
        mock_secrets_cls.return_value = MagicMock()
        service = SDSClaimStatusSFTPService(
            sleep_fn=overrides.pop("sleep_fn", lambda _s: None),
            **overrides,
        )
        service._mock_s3_client = mock_s3.s3_client  # type: ignore[attr-defined]
    return service


class TestValidation(unittest.TestCase):
    def test_validate_accepts_well_formed_file(self):
        service = _make_service()
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(os.path.join(tmp, "good.csv"), VALID_CONTENT)
            service.validate_file(path)

    def test_validate_accepts_quoted_csv_values(self):
        service = _make_service()
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(
                os.path.join(tmp, "good.csv"),
                f"{VALID_HEADER}\n{VALID_ROW_WITH_QUOTED_COMMA}\n",
            )
            service.validate_file(path)

    def test_validate_rejects_empty_file(self):
        service = _make_service()
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(os.path.join(tmp, "empty.csv"), "")
            with pytest.raises(SDSClaimStatusValidationError):
                service.validate_file(path)

    def test_validate_rejects_header_only_file(self):
        service = _make_service()
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(os.path.join(tmp, "header_only.csv"), VALID_HEADER + "\n")
            with pytest.raises(SDSClaimStatusValidationError):
                service.validate_file(path)

    def test_validate_rejects_wrong_column_count(self):
        service = _make_service()
        bad_row = ",".join([f"val{i}" for i in range(48)])
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(os.path.join(tmp, "bad.csv"), f"{VALID_HEADER}\n{bad_row}\n")
            with pytest.raises(SDSClaimStatusValidationError):
                service.validate_file(path)

    def test_validate_rejects_missing_file(self):
        service = _make_service()
        with pytest.raises(SDSClaimStatusValidationError):
            service.validate_file("/nonexistent/path.csv")


class TestCompression(unittest.TestCase):
    def test_compress_produces_valid_archive(self):
        service = _make_service()
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = _write(os.path.join(tmp, "claim.csv"), VALID_CONTENT)
            zip_path = service.compress_to_zip(csv_path)

            assert zip_path.endswith(".zip")
            assert Path(zip_path).exists()
            with zipfile.ZipFile(zip_path) as zf:
                names = zf.namelist()
                assert names == ["claim.csv"]
                assert zf.read("claim.csv").decode() == VALID_CONTENT


class TestPendingFiles(unittest.TestCase):
    def test_get_pending_files_filters_processed_and_non_csv(self):
        service = _make_service()
        paginator = MagicMock()
        paginator.paginate.return_value = [
            {
                "Contents": [
                    {"Key": "sds/claim-status/claim_2026_04_17.csv"},
                    {"Key": "sds/claim-status/manifest.txt"},
                    {"Key": "sds/claim-status/processed/old.csv"},
                    {"Key": "sds/claim-status/old_format.dat"},
                    {"Key": "sds/claim-status/claim_2026_04_16.csv"},
                ]
            }
        ]
        service._mock_s3_client.get_paginator.return_value = paginator

        pending = service.get_pending_files()

        assert pending == [
            "sds/claim-status/claim_2026_04_17.csv",
            "sds/claim-status/claim_2026_04_16.csv",
        ]


class TestMarkProcessed(unittest.TestCase):
    def test_mark_as_processed_copies_then_deletes(self):
        service = _make_service()
        new_key = service.mark_as_processed("sds/claim-status/claim.csv")

        assert new_key == "sds/claim-status/processed/claim.csv"
        service._mock_s3_client.copy_object.assert_called_once_with(
            Bucket="test-bucket",
            CopySource={"Bucket": "test-bucket", "Key": "sds/claim-status/claim.csv"},
            Key="sds/claim-status/processed/claim.csv",
        )
        service._mock_s3_client.delete_object.assert_called_once_with(
            Bucket="test-bucket", Key="sds/claim-status/claim.csv"
        )


class TestSftpUploadRetries(unittest.TestCase):
    @patch(
        "app.services.sds_claim_status_sftp_service.create_sftp_client_from_vendor_config"
    )
    @patch("app.services.sds_claim_status_sftp_service.get_vendor_sftp_config")
    def test_retries_then_succeeds(self, mock_get_config, mock_factory):
        sleeps = []
        service = _make_service(sleep_fn=sleeps.append)
        mock_get_config.return_value = {
            "secret_name": "dummy-secret",
            "sftp_settings": {"remote_directory_prod": "/inbound/claim-status"},
        }
        service.secrets_manager.get_secret = MagicMock(return_value={"HOST": "h"})

        sftp_client = MagicMock()
        sftp_client.connect.side_effect = [Exception("boom"), None]
        mock_factory.return_value = sftp_client

        with tempfile.TemporaryDirectory() as tmp:
            local = _write(os.path.join(tmp, "x.zip"), "payload")
            ok = service.upload_to_sftp(local, "x.zip")

        assert ok is True
        assert sftp_client.upload_file.call_args.args == (
            local,
            "/inbound/claim-status/x.zip",
        )
        assert sleeps == [30]
        assert mock_factory.call_count == 1

    @patch(
        "app.services.sds_claim_status_sftp_service.create_sftp_client_from_vendor_config"
    )
    @patch("app.services.sds_claim_status_sftp_service.get_vendor_sftp_config")
    def test_config_error_fails_fast_without_retry(self, mock_get_config, mock_factory):
        """SFTPError from _build_sftp_client is permanent — no backoff."""
        sleeps = []
        service = _make_service(sleep_fn=sleeps.append)
        mock_get_config.return_value = {
            "secret_name": "dummy-secret",
            "sftp_settings": {"remote_directory_prod": "/inbound/claim-status"},
        }
        service.secrets_manager.get_secret = MagicMock(
            side_effect=SFTPError("secret missing")
        )

        with tempfile.TemporaryDirectory() as tmp:
            local = _write(os.path.join(tmp, "x.zip"), "payload")
            ok = service.upload_to_sftp(local, "x.zip")

        assert ok is False
        assert sleeps == []  # no backoff for permanent errors
        mock_factory.assert_not_called()

    @patch(
        "app.services.sds_claim_status_sftp_service.create_sftp_client_from_vendor_config"
    )
    @patch("app.services.sds_claim_status_sftp_service.get_vendor_sftp_config")
    def test_permanent_failure_returns_false_after_three_tries(
        self, mock_get_config, mock_factory
    ):
        sleeps = []
        service = _make_service(sleep_fn=sleeps.append)
        mock_get_config.return_value = {
            "secret_name": "dummy-secret",
            "sftp_settings": {"remote_directory_prod": "/inbound/claim-status"},
        }
        service.secrets_manager.get_secret = MagicMock(return_value={"HOST": "h"})

        always_fail = MagicMock()
        always_fail.connect.side_effect = Exception("net down")
        mock_factory.return_value = always_fail

        with tempfile.TemporaryDirectory() as tmp:
            local = _write(os.path.join(tmp, "x.zip"), "payload")
            ok = service.upload_to_sftp(local, "x.zip")

        assert ok is False
        assert sleeps == [30, 60]  # backoffs between the 3 attempts


class TestHappyPath(unittest.TestCase):
    @patch(
        "app.services.sds_claim_status_sftp_service.create_sftp_client_from_vendor_config"
    )
    @patch("app.services.sds_claim_status_sftp_service.get_vendor_sftp_config")
    def test_end_to_end_uploads_zipped_file_and_marks_processed(
        self, mock_get_config, mock_factory
    ):
        service = _make_service()
        mock_get_config.return_value = {
            "secret_name": "dummy-secret",
            "sftp_settings": {"remote_directory_prod": "/inbound/claim-status"},
        }
        service.secrets_manager.get_secret = MagicMock(return_value={"HOST": "h"})

        paginator = MagicMock()
        paginator.paginate.return_value = [
            {"Contents": [{"Key": "sds/claim-status/claim.csv"}]}
        ]
        service._mock_s3_client.get_paginator.return_value = paginator

        def fake_download(bucket, key, path):
            _write(path, VALID_CONTENT)

        service._mock_s3_client.download_file.side_effect = fake_download

        sftp_client = MagicMock()
        captured = {}

        def fake_upload(local_path, remote_path):
            with open(local_path, "rb") as f:
                captured["bytes"] = f.read()
            captured["remote_path"] = remote_path

        sftp_client.upload_file.side_effect = fake_upload
        mock_factory.return_value = sftp_client

        summary = service.run()

        assert summary["success"] is True
        assert summary["files_total"] == 1
        assert summary["files_uploaded"] == 1
        assert summary["files_failed"] == 0
        assert summary["files_skipped"] == 0

        assert captured["remote_path"] == "/inbound/claim-status/claim.zip"
        import io

        with zipfile.ZipFile(io.BytesIO(captured["bytes"])) as zf:
            assert zf.namelist() == ["claim.csv"]
            assert zf.read("claim.csv").decode() == VALID_CONTENT

        service._mock_s3_client.copy_object.assert_called_once()
        service._mock_s3_client.delete_object.assert_called_once()

    @patch(
        "app.services.sds_claim_status_sftp_service.create_sftp_client_from_vendor_config"
    )
    @patch("app.services.sds_claim_status_sftp_service.get_vendor_sftp_config")
    def test_invalid_file_is_skipped_not_uploaded_not_marked(
        self, mock_get_config, mock_factory
    ):
        service = _make_service()
        mock_get_config.return_value = {
            "secret_name": "dummy-secret",
            "sftp_settings": {"remote_directory_prod": "/inbound/claim-status"},
        }

        paginator = MagicMock()
        paginator.paginate.return_value = [
            {"Contents": [{"Key": "sds/claim-status/bad.csv"}]}
        ]
        service._mock_s3_client.get_paginator.return_value = paginator

        def fake_download(bucket, key, path):
            _write(path, "only-one-line\n")

        service._mock_s3_client.download_file.side_effect = fake_download

        summary = service.run()

        assert summary["files_skipped"] == 1
        assert summary["files_uploaded"] == 0
        assert summary["files_failed"] == 1
        assert summary["success"] is False
        mock_factory.assert_not_called()
        service._mock_s3_client.copy_object.assert_not_called()
        service._mock_s3_client.delete_object.assert_not_called()


class TestEntryPoint(unittest.TestCase):
    @patch("app.services.sds_claim_status_sftp_service.SDSClaimStatusSFTPService")
    def test_run_entry_point_delegates_to_service(self, mock_service_cls):
        mock_instance = MagicMock()
        mock_instance.run.return_value = {"success": True, "files_total": 0}
        mock_service_cls.return_value = mock_instance

        result = run_sds_claim_status_sftp_delivery()

        assert result == {"success": True, "files_total": 0}
        mock_instance.run.assert_called_once()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
