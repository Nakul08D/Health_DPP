"""
Tests for app.services.b2bi_validation_handler

Covers:
 - B2BiValidationHandler.__init__
 - handle_s3_event (pre-converted & raw Records formats, skips, errors)
 - _extract_original_filename
 - _normalize_errors
 - _check_validation_report_with_retry (found, retry, timeout)
 - _process_validation_result (pass, fail, no tracker, exception)
 - _download_and_parse_json
 - _check_validation_report
 - _find_tracker_record
 - _update_tracker_validation / _update_tracker_sftp
 - _upload_to_sftp (multiple error paths + success)
 - handle_b2bi_validation_event module-level function
"""
import json
import os
from unittest.mock import patch, MagicMock, PropertyMock

import pytest
import requests

from app.services.b2bi_validation_handler import (
    B2BiValidationHandler,
    handle_b2bi_validation_event,
    B2BI_OUTPUT_PATTERN,
    VALIDATION_REPORT_MAX_WAIT,
    VALIDATION_REPORT_POLL_INTERVAL,
)
from app.utils.sftp_util import SFTPError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SAMPLE_OUTPUT_KEY = "reveleer/inbound/837P/output/tp-abc123/T.EDPS.PROF.D20260226.T043158.DAT.2026-02-25T23:02:03.320Z.json"
SAMPLE_ORIGINAL_FILENAME = "T.EDPS.PROF.D20260226.T043158.DAT"
SAMPLE_BUCKET = "qhs-xfer"
SAMPLE_TP_ID = "tp-abc123"
SAMPLE_EDI_TYPE = "837P"

SAMPLE_PARSED_JSON_PASSED = {
    "_validationStatus": "PASSED",
    "_errorCount": 0,
    "_errors": [],
    "_errorSummary": {},
    "_claimType": "837P",
}

SAMPLE_PARSED_JSON_FAILED = {
    "_validationStatus": "FAILED",
    "_errorCount": 2,
    "_errors": [
        {"context": "CLM01", "message": "Missing required field"},
        {"context": "NM109", "errorCode": "INVALID_VALUE"},
    ],
    "_errorSummary": {"total": 2},
    "_claimType": "837P",
}


def _make_pre_converted_event(bucket=SAMPLE_BUCKET, key=SAMPLE_OUTPUT_KEY):
    """Build a pre-converted SQS message dict."""
    return {
        "s3_bucket": bucket,
        "s3_key": key,
        "s3_event_name": "ObjectCreated:Put",
        "job_type": "b2bi_validation_result",
    }


def _make_raw_s3_event(bucket=SAMPLE_BUCKET, key=SAMPLE_OUTPUT_KEY):
    """Build a raw S3 event notification dict."""
    return {
        "Records": [
            {
                "s3": {
                    "bucket": {"name": bucket},
                    "object": {"key": key},
                }
            }
        ]
    }


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def _env(monkeypatch):
    """Set common env vars for all tests."""
    monkeypatch.setenv("COREAPI_BASE_URL", "http://localhost:3000")
    monkeypatch.setenv("S3_BUCKET", SAMPLE_BUCKET)
    monkeypatch.setenv("API_ENV", "development")


@pytest.fixture
def handler(_env):
    """Return a B2BiValidationHandler with mocked external dependencies."""
    with patch("app.services.b2bi_validation_handler.S3Utils") as mock_s3_cls, \
         patch("app.services.b2bi_validation_handler.SecretsManagerUtils") as mock_sec_cls:
        mock_s3 = MagicMock()
        mock_s3_cls.return_value = mock_s3

        mock_secrets = MagicMock()
        mock_sec_cls.return_value = mock_secrets

        h = B2BiValidationHandler()
        # Expose mocks on the instance for assertion convenience
        h._mock_s3 = mock_s3
        h._mock_secrets = mock_secrets
        yield h


# ===========================================================================
# __init__
# ===========================================================================

class TestInit:
    def test_init_with_coreapi_url(self, handler):
        assert handler.coreapi_base_url == "http://localhost:3000"

    def test_init_without_coreapi_url(self, monkeypatch):
        monkeypatch.delenv("COREAPI_BASE_URL", raising=False)
        monkeypatch.setenv("S3_BUCKET", SAMPLE_BUCKET)
        with patch("app.services.b2bi_validation_handler.S3Utils"), \
             patch("app.services.b2bi_validation_handler.SecretsManagerUtils"):
            h = B2BiValidationHandler()
            assert h.coreapi_base_url is None


# ===========================================================================
# _extract_original_filename
# ===========================================================================

class TestExtractOriginalFilename:
    def test_standard_pattern(self, handler):
        name = "T.EDPS.PROF.D20260226.T043158.DAT.2026-02-25T23:02:03.320Z.json"
        assert handler._extract_original_filename(name) == "T.EDPS.PROF.D20260226.T043158.DAT"

    def test_inst_pattern(self, handler):
        name = "T.EDPS.INST.D20260226.T043158.DAT.2026-02-25T23:02:03.320Z.json"
        assert handler._extract_original_filename(name) == "T.EDPS.INST.D20260226.T043158.DAT"

    def test_scripius_dat_pattern(self, handler):
        name = "HMI_834_20260310.dat.2026-03-10T08:00:00.000Z.json"
        assert handler._extract_original_filename(name) == "HMI_834_20260310.dat"

    def test_avesis_834_pattern(self, handler):
        name = "T.MEMBER.ELIGIBILITY.EXPORT.20260317_001347.834.2026-03-17T00:13:47.000Z.json"
        assert handler._extract_original_filename(name) == "T.MEMBER.ELIGIBILITY.EXPORT.20260317_001347.834"

    def test_hri_dat_pattern(self, handler):
        name = "T.EDPS.HRI.D20260331.T120000.DAT.2026-03-31T12:00:00.000Z.json"
        assert handler._extract_original_filename(name) == "T.EDPS.HRI.D20260331.T120000.DAT"

    def test_fallback_pattern(self, handler):
        # Non-standard name triggers rsplit fallback
        name = "some_file.timestamp.json"
        result = handler._extract_original_filename(name)
        assert result == "some_file"

    def test_single_component_returns_none(self, handler):
        # A filename with no dots should hit len(parts) < 2 → None
        # Actually rsplit('.', 2) on "noext" gives ["noext"] — len 1 → goes past if → returns None
        assert handler._extract_original_filename("noext") is None


# ===========================================================================
# _normalize_errors
# ===========================================================================

class TestNormalizeErrors:
    def test_none_returns_empty_list(self):
        assert B2BiValidationHandler._normalize_errors(None) == []

    def test_dict_returns_list_of_one(self):
        err = {"context": "CLM01", "message": "bad"}
        assert B2BiValidationHandler._normalize_errors(err) == [err]

    def test_list_returned_as_is(self):
        errs = [{"a": 1}, {"b": 2}]
        assert B2BiValidationHandler._normalize_errors(errs) == errs

    def test_other_type_returns_empty(self):
        assert B2BiValidationHandler._normalize_errors("bad") == []

    def test_empty_list(self):
        assert B2BiValidationHandler._normalize_errors([]) == []

    def test_integer_returns_empty(self):
        assert B2BiValidationHandler._normalize_errors(42) == []


# ===========================================================================
# _download_and_parse_json
# ===========================================================================

class TestDownloadAndParseJson:
    def test_success(self, handler):
        data = {"_validationStatus": "PASSED"}
        handler._mock_s3.get_object.return_value = json.dumps(data).encode("utf-8")
        result = handler._download_and_parse_json("some/key.json")
        assert result == data

    def test_returns_none_when_s3_returns_none(self, handler):
        handler._mock_s3.get_object.return_value = None
        assert handler._download_and_parse_json("k") is None

    def test_returns_none_on_exception(self, handler):
        handler._mock_s3.get_object.side_effect = Exception("boom")
        assert handler._download_and_parse_json("k") is None


# ===========================================================================
# _check_validation_report
# ===========================================================================

class TestCheckValidationReport:
    _KEY = "reveleer/inbound/837P/output/tp-abc123/T.EDPS.PROF.json"

    def test_no_slash_in_key(self, handler):
        key, cnt, txt = handler._check_validation_report("noSlash")
        assert key is None and cnt == 0 and txt is None

    def test_file_does_not_exist(self, handler):
        handler._mock_s3.object_exists.return_value = False
        key, cnt, txt = handler._check_validation_report(self._KEY)
        assert key is None and cnt == 0 and txt is None

    def test_file_exists_content_none(self, handler):
        handler._mock_s3.object_exists.return_value = True
        handler._mock_s3.get_object.return_value = None
        key, cnt, txt = handler._check_validation_report(self._KEY)
        expected_key = "reveleer/inbound/837P/output/tp-abc123/VALIDATION_REPORT/T.EDPS.PROF.json.validation-errors.txt"
        assert key == expected_key
        assert cnt == 0

    def test_file_exists_with_errors(self, handler):
        handler._mock_s3.object_exists.return_value = True
        error_text = (
            "Line 1: *** error one\n"
            "Line 2: *** error two\n"
            "summary: 2 errors detected\n"
        )
        handler._mock_s3.get_object.return_value = error_text.encode("utf-8")
        key, cnt, txt = handler._check_validation_report(self._KEY)
        assert key is not None
        assert cnt == 2
        assert "*** error one" in txt

    def test_detected_count_overrides_star_count(self, handler):
        handler._mock_s3.object_exists.return_value = True
        error_text = "*** one\n10 errors detected\n"
        handler._mock_s3.get_object.return_value = error_text.encode("utf-8")
        _, cnt, _ = handler._check_validation_report(self._KEY)
        # max(1 star-line, 10 detected) == 10
        assert cnt == 10

    def test_zero_errors(self, handler):
        handler._mock_s3.object_exists.return_value = True
        error_text = "No errors found\n"
        handler._mock_s3.get_object.return_value = error_text.encode("utf-8")
        _, cnt, _ = handler._check_validation_report(self._KEY)
        assert cnt == 0

    def test_exception_returns_defaults(self, handler):
        handler._mock_s3.object_exists.side_effect = Exception("s3 fail")
        key, cnt, txt = handler._check_validation_report(self._KEY)
        assert key is None and cnt == 0 and txt is None


# ===========================================================================
# _check_validation_report_with_retry
# ===========================================================================

class TestCheckValidationReportWithRetry:
    def test_found_on_first_try(self, handler):
        handler._check_validation_report = MagicMock(
            return_value=("some/key.txt", 0, "")
        )
        key, cnt, txt = handler._check_validation_report_with_retry("out.json")
        assert key == "some/key.txt"
        handler._check_validation_report.assert_called_once()

    @patch("app.services.b2bi_validation_handler.time.sleep")
    def test_retries_then_found(self, mock_sleep, handler):
        handler._check_validation_report = MagicMock(
            side_effect=[
                (None, 0, None),   # first poll — not found
                ("key.txt", 2, "errors"),  # second poll — found
            ]
        )
        key, cnt, txt = handler._check_validation_report_with_retry("out.json")
        assert key == "key.txt"
        assert cnt == 2
        mock_sleep.assert_called_once_with(VALIDATION_REPORT_POLL_INTERVAL)

    @patch("app.services.b2bi_validation_handler.time.sleep")
    @patch("app.services.b2bi_validation_handler.VALIDATION_REPORT_MAX_WAIT", 0)
    def test_timeout_returns_none(self, mock_sleep, handler):
        handler._check_validation_report = MagicMock(
            return_value=(None, 0, None)
        )
        key, cnt, txt = handler._check_validation_report_with_retry("out.json")
        assert key is None and cnt == 0 and txt is None


# ===========================================================================
# _find_tracker_record
# ===========================================================================

class TestFindTrackerRecord:
    @patch("app.services.b2bi_validation_handler.requests.get")
    def test_success(self, mock_get, handler):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": {"id": 42, "file_name": "test.DAT"}}
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        record = handler._find_tracker_record("test.DAT")
        assert record == {"id": 42, "file_name": "test.DAT"}

    @patch("app.services.b2bi_validation_handler.requests.get")
    def test_404_returns_none(self, mock_get, handler):
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        mock_get.return_value = mock_resp

        assert handler._find_tracker_record("missing.DAT") is None

    @patch("app.services.b2bi_validation_handler.requests.get")
    def test_exception_returns_none(self, mock_get, handler):
        mock_get.side_effect = Exception("network error")
        assert handler._find_tracker_record("test.DAT") is None


# ===========================================================================
# _update_tracker_validation
# ===========================================================================

class TestUpdateTrackerValidation:
    @patch("app.services.b2bi_validation_handler.RestClient")
    def test_success(self, mock_rest_cls, handler):
        mock_rest = MagicMock()
        mock_rest_cls.return_value = mock_rest

        handler._update_tracker_validation(
            tracker_id=1,
            validation_passed=True,
            parsed_json_key="key.json",
            error_count=0,
            errors=[],
            error_summary={},
            validation_errors_key=None,
            validation_error_count=0,
            validation_errors_text=None,
        )
        mock_rest.put_data.assert_called_once()
        call_args = mock_rest.put_data.call_args
        assert "edi-tracker/files/1/validation" in call_args[0]

    @patch("app.services.b2bi_validation_handler.RestClient")
    def test_exception_is_swallowed(self, mock_rest_cls, handler):
        mock_rest = MagicMock()
        mock_rest.put_data.side_effect = Exception("api down")
        mock_rest_cls.return_value = mock_rest

        # Should not raise
        handler._update_tracker_validation(
            tracker_id=1,
            validation_passed=False,
            parsed_json_key="k",
            error_count=1,
            errors=[{"msg": "bad"}],
            error_summary={"t": 1},
            validation_errors_key="vk",
            validation_error_count=1,
            validation_errors_text="text",
        )

    @patch("app.services.b2bi_validation_handler.RestClient")
    def test_payload_contains_correct_keys(self, mock_rest_cls, handler):
        mock_rest = MagicMock()
        mock_rest_cls.return_value = mock_rest

        handler._update_tracker_validation(
            tracker_id=5,
            validation_passed=True,
            parsed_json_key="pkey",
            error_count=0,
            errors=[],
            error_summary={},
            validation_errors_key="vkey",
            validation_error_count=0,
            validation_errors_text="vtext",
        )
        payload = mock_rest.put_data.call_args[1]["json_data"]
        assert payload["b2bi_validation_passed"] is True
        assert payload["b2bi_parsed_json_key"] == "pkey"
        assert payload["b2bi_validation_errors_key"] == "vkey"


# ===========================================================================
# _update_tracker_sftp
# ===========================================================================

class TestUpdateTrackerSftp:
    @patch("app.services.b2bi_validation_handler.RestClient")
    def test_success(self, mock_rest_cls, handler):
        mock_rest = MagicMock()
        mock_rest_cls.return_value = mock_rest

        handler._update_tracker_sftp(
            tracker_id=1,
            sftp_uploaded=True,
            sftp_remote_path="/remote/file.DAT",
        )
        mock_rest.put_data.assert_called_once()
        payload = mock_rest.put_data.call_args[1]["json_data"]
        assert payload["sftp_uploaded"] is True
        assert payload["sftp_remote_path"] == "/remote/file.DAT"

    @patch("app.services.b2bi_validation_handler.RestClient")
    def test_exception_is_swallowed(self, mock_rest_cls, handler):
        mock_rest = MagicMock()
        mock_rest.put_data.side_effect = Exception("fail")
        mock_rest_cls.return_value = mock_rest

        handler._update_tracker_sftp(tracker_id=1, sftp_uploaded=False, sftp_error="err")


# ===========================================================================
# _upload_to_sftp
# ===========================================================================

class TestUploadToSftp:
    """Test all branches in the _upload_to_sftp method."""

    def _patch_sftp_deps(self):
        """Return a context-manager-like set of patches for SFTP tests."""
        return (
            patch("app.services.b2bi_validation_handler.get_vendor_sftp_config"),
            patch("app.services.b2bi_validation_handler.create_sftp_client_from_vendor_config"),
        )

    def test_s3_download_fails(self, handler):
        handler._mock_s3.get_object.return_value = None
        result = handler._upload_to_sftp("reveleer", "file.DAT", "837P", SAMPLE_TP_ID)
        assert result["success"] is False
        assert "Failed to download" in result["error"]

    def test_no_vendor_config(self, handler):
        handler._mock_s3.get_object.return_value = b"EDI content"
        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=None):
            result = handler._upload_to_sftp("reveleer", "file.DAT", "837P", SAMPLE_TP_ID)
        assert result["success"] is False
        assert "No SFTP configuration" in result["error"]

    def test_no_edi_key_in_sftp_settings(self, handler):
        handler._mock_s3.get_object.return_value = b"EDI content"
        vendor_cfg = {"sftp_settings": {}}
        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg):
            result = handler._upload_to_sftp("reveleer", "file.DAT", "837P", SAMPLE_TP_ID)
        assert result["success"] is False
        assert "EDI key not found" in result["error"]

    def test_no_secret_name(self, handler):
        handler._mock_s3.get_object.return_value = b"EDI content"
        vendor_cfg = {"sftp_settings": {"EDI": {"remote_directory": "/dir"}}}
        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg):
            result = handler._upload_to_sftp("reveleer", "file.DAT", "837P", SAMPLE_TP_ID)
        assert result["success"] is False
        assert "Secret name not configured" in result["error"]

    def test_secret_retrieval_error(self, handler):
        handler._mock_s3.get_object.return_value = b"EDI content"
        handler._mock_secrets.get_secret.return_value = {"error": "denied"}
        vendor_cfg = {
            "sftp_settings": {"EDI": {"remote_directory": "/dir"}},
            "secret_name": "my-secret",
        }
        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg):
            result = handler._upload_to_sftp("reveleer", "file.DAT", "837P", SAMPLE_TP_ID)
        assert result["success"] is False
        assert "Failed to retrieve secrets" in result["error"]

    def test_no_remote_directory(self, handler, monkeypatch):
        monkeypatch.setenv("API_ENV", "development")
        handler._mock_s3.get_object.return_value = b"EDI content"
        handler._mock_secrets.get_secret.return_value = {"host": "sftp.example.com"}
        vendor_cfg = {
            "sftp_settings": {"EDI": {}},
            "secret_name": "my-secret",
        }
        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg):
            result = handler._upload_to_sftp("reveleer", "file.DAT", "837P", SAMPLE_TP_ID)
        assert result["success"] is False
        assert "Remote directory not configured" in result["error"]

    def test_avesis_upload_success(self, handler, monkeypatch):
        """Test SFTP upload succeeds for Avesis 834."""
        monkeypatch.setenv("API_ENV", "development")
        handler._mock_s3.get_object.return_value = b"EDI content"
        handler._mock_secrets.get_secret.return_value = {"host": "sftp.example.com"}
        vendor_cfg = {
            "sftp_settings": {"EDI": {"remote_directory": "Test", "remote_directory_prod": "inbound"}},
            "secret_name": "Avesis-sftp-cred",
        }
        mock_sftp_client = MagicMock()
        mock_sftp_client.__enter__ = MagicMock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = MagicMock(return_value=False)
        mock_sftp_client.upload_file_content.return_value = True

        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg), \
             patch("app.services.b2bi_validation_handler.create_sftp_client_from_vendor_config",
                   return_value=mock_sftp_client):
            result = handler._upload_to_sftp("avesis", "T.MEMBER.ELIGIBILITY.EXPORT.20260317_001347.834", "834", "tp-avesis")
        assert result["success"] is True
        assert result["remote_path"] == "Test/T.MEMBER.ELIGIBILITY.EXPORT.20260317_001347.834"

    def test_skip_sftp_non_prod_same_dirs(self, handler, monkeypatch):
        """When remote_directory == remote_directory_prod and env is not prod, skip SFTP."""
        monkeypatch.setenv("API_ENV", "development")
        handler._mock_s3.get_object.return_value = b"EDI content"
        handler._mock_secrets.get_secret.return_value = {"host": "sftp.example.com"}
        vendor_cfg = {
            "sftp_settings": {"EDI": {"remote_directory": "/IN", "remote_directory_prod": "/IN"}},
            "secret_name": "my-secret",
        }
        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg):
            result = handler._upload_to_sftp("scripius", "HMI_834_20260310.dat", "834", "tp-scrip")
        assert result["success"] is False
        assert result["remote_path"] is None
        assert result["skipped"] is True
        assert "no test path" in result["error"].lower()

    def test_no_skip_sftp_prod_same_dirs(self, handler, monkeypatch):
        """When remote_directory == remote_directory_prod and env IS prod, proceed with SFTP."""
        monkeypatch.setenv("API_ENV", "production")
        handler._mock_s3.get_object.return_value = b"EDI content"
        handler._mock_secrets.get_secret.return_value = {"host": "sftp.example.com"}
        vendor_cfg = {
            "sftp_settings": {"EDI": {"remote_directory": "/IN", "remote_directory_prod": "/IN"}},
            "secret_name": "my-secret",
        }
        mock_sftp_client = MagicMock()
        mock_sftp_client.__enter__ = MagicMock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = MagicMock(return_value=False)
        mock_sftp_client.upload_file_content.return_value = True

        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg), \
             patch("app.services.b2bi_validation_handler.create_sftp_client_from_vendor_config",
                   return_value=mock_sftp_client):
            result = handler._upload_to_sftp("scripius", "HMI_834_20260310.dat", "834", "tp-scrip")
        assert result["success"] is True
        assert result["remote_path"] == "/IN/HMI_834_20260310.dat"

    def test_prod_remote_directory(self, handler, monkeypatch):
        """When API_ENV == production, should use remote_directory_prod."""
        monkeypatch.setenv("API_ENV", "production")
        handler._mock_s3.get_object.return_value = b"EDI content"
        handler._mock_secrets.get_secret.return_value = {"host": "sftp.example.com"}
        vendor_cfg = {
            "sftp_settings": {
                "EDI": {
                    "remote_directory": "/dev",
                    "remote_directory_prod": "/prod",
                }
            },
            "secret_name": "my-secret",
        }
        mock_sftp_client = MagicMock()
        mock_sftp_client.__enter__ = MagicMock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = MagicMock(return_value=False)
        mock_sftp_client.upload_file_content.return_value = True

        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg), \
             patch("app.services.b2bi_validation_handler.create_sftp_client_from_vendor_config",
                   return_value=mock_sftp_client):
            result = handler._upload_to_sftp("reveleer", "file.DAT", "837P", SAMPLE_TP_ID)
        assert result["success"] is True
        assert "/prod/" in result["remote_path"]

    def test_upload_success(self, handler, monkeypatch):
        monkeypatch.setenv("API_ENV", "development")
        handler._mock_s3.get_object.return_value = b"EDI content"
        handler._mock_secrets.get_secret.return_value = {"host": "sftp.example.com"}
        vendor_cfg = {
            "sftp_settings": {"EDI": {"remote_directory": "/upload/"}},
            "secret_name": "my-secret",
        }
        mock_sftp_client = MagicMock()
        mock_sftp_client.__enter__ = MagicMock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = MagicMock(return_value=False)
        mock_sftp_client.upload_file_content.return_value = True

        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg), \
             patch("app.services.b2bi_validation_handler.create_sftp_client_from_vendor_config",
                   return_value=mock_sftp_client):
            result = handler._upload_to_sftp("reveleer", "file.DAT", "837P", SAMPLE_TP_ID)
        assert result["success"] is True
        assert result["remote_path"] == "/upload/file.DAT"

    def test_upload_returns_false(self, handler, monkeypatch):
        monkeypatch.setenv("API_ENV", "development")
        handler._mock_s3.get_object.return_value = b"EDI content"
        handler._mock_secrets.get_secret.return_value = {"host": "sftp.example.com"}
        vendor_cfg = {
            "sftp_settings": {"EDI": {"remote_directory": "/upload/"}},
            "secret_name": "my-secret",
        }
        mock_sftp_client = MagicMock()
        mock_sftp_client.__enter__ = MagicMock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = MagicMock(return_value=False)
        mock_sftp_client.upload_file_content.return_value = False

        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg), \
             patch("app.services.b2bi_validation_handler.create_sftp_client_from_vendor_config",
                   return_value=mock_sftp_client):
            result = handler._upload_to_sftp("reveleer", "file.DAT", "837P", SAMPLE_TP_ID)
        assert result["success"] is False
        assert "returned False" in result["error"]

    def test_sftp_error(self, handler, monkeypatch):
        monkeypatch.setenv("API_ENV", "development")
        handler._mock_s3.get_object.return_value = b"EDI content"
        handler._mock_secrets.get_secret.return_value = {"host": "sftp.example.com"}
        vendor_cfg = {
            "sftp_settings": {"EDI": {"remote_directory": "/upload/"}},
            "secret_name": "my-secret",
        }
        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg), \
             patch("app.services.b2bi_validation_handler.create_sftp_client_from_vendor_config",
                   side_effect=SFTPError("connection refused")):
            result = handler._upload_to_sftp("reveleer", "file.DAT", "837P", SAMPLE_TP_ID)
        assert result["success"] is False
        assert "SFTP error" in result["error"]

    def test_generic_exception(self, handler, monkeypatch):
        monkeypatch.setenv("API_ENV", "development")
        handler._mock_s3.get_object.return_value = b"EDI content"
        handler._mock_secrets.get_secret.return_value = {"host": "sftp.example.com"}
        vendor_cfg = {
            "sftp_settings": {"EDI": {"remote_directory": "/upload/"}},
            "secret_name": "my-secret",
        }
        with patch("app.services.b2bi_validation_handler.get_vendor_sftp_config", return_value=vendor_cfg), \
             patch("app.services.b2bi_validation_handler.create_sftp_client_from_vendor_config",
                   side_effect=RuntimeError("unexpected")):
            result = handler._upload_to_sftp("reveleer", "file.DAT", "837P", SAMPLE_TP_ID)
        assert result["success"] is False
        assert "Unexpected error" in result["error"]


# ===========================================================================
# _process_validation_result
# ===========================================================================

class TestProcessValidationResult:
    """Integration-style tests for the main processing pipeline."""

    def test_json_download_fails(self, handler):
        handler._download_and_parse_json = MagicMock(return_value=None)
        result = handler._process_validation_result(
            SAMPLE_OUTPUT_KEY, "reveleer", "837P", SAMPLE_TP_ID, SAMPLE_ORIGINAL_FILENAME
        )
        assert result["validation_passed"] is False
        assert len(result["errors"]) == 1
        assert "Failed to download" in result["errors"][0]

    def test_validation_passed_with_tracker(self, handler):
        handler._download_and_parse_json = MagicMock(return_value=SAMPLE_PARSED_JSON_PASSED)
        handler._check_validation_report_with_retry = MagicMock(return_value=(None, 0, None))
        handler._find_tracker_record = MagicMock(return_value={"id": 10})
        handler._update_tracker_validation = MagicMock()
        handler._upload_to_sftp = MagicMock(return_value={"success": True, "remote_path": "/remote/path", "error": None})
        handler._update_tracker_sftp = MagicMock()

        result = handler._process_validation_result(
            SAMPLE_OUTPUT_KEY, "reveleer", "837P", SAMPLE_TP_ID, SAMPLE_ORIGINAL_FILENAME
        )
        assert result["validation_passed"] is True
        assert result["sftp_uploaded"] is True
        handler._update_tracker_validation.assert_called_once()
        handler._update_tracker_sftp.assert_called_once_with(
            tracker_id=10,
            sftp_uploaded=True,
            sftp_remote_path="/remote/path",
            sftp_error=None,
        )

    def test_validation_failed_jsonata(self, handler):
        handler._download_and_parse_json = MagicMock(return_value=SAMPLE_PARSED_JSON_FAILED)
        handler._check_validation_report_with_retry = MagicMock(return_value=(None, 0, None))
        handler._find_tracker_record = MagicMock(return_value={"id": 20})
        handler._update_tracker_validation = MagicMock()
        handler._update_tracker_sftp = MagicMock()

        result = handler._process_validation_result(
            SAMPLE_OUTPUT_KEY, "reveleer", "837P", SAMPLE_TP_ID, SAMPLE_ORIGINAL_FILENAME
        )
        assert result["validation_passed"] is False
        assert result["sftp_uploaded"] is False
        handler._update_tracker_sftp.assert_not_called()

    def test_validation_failed_schema(self, handler):
        """JSONATA passes but schema validation has errors."""
        handler._download_and_parse_json = MagicMock(return_value=SAMPLE_PARSED_JSON_PASSED)
        handler._check_validation_report_with_retry = MagicMock(
            return_value=("vr_key", 3, "*** error\n*** error\n*** error")
        )
        handler._find_tracker_record = MagicMock(return_value={"id": 30})
        handler._update_tracker_validation = MagicMock()
        handler._update_tracker_sftp = MagicMock()

        result = handler._process_validation_result(
            SAMPLE_OUTPUT_KEY, "reveleer", "837P", SAMPLE_TP_ID, SAMPLE_ORIGINAL_FILENAME
        )
        assert result["validation_passed"] is False
        handler._update_tracker_sftp.assert_not_called()

    def test_no_tracker_record(self, handler):
        handler._download_and_parse_json = MagicMock(return_value=SAMPLE_PARSED_JSON_PASSED)
        handler._check_validation_report_with_retry = MagicMock(return_value=(None, 0, None))
        handler._find_tracker_record = MagicMock(return_value=None)
        handler._update_tracker_validation = MagicMock()

        result = handler._process_validation_result(
            SAMPLE_OUTPUT_KEY, "reveleer", "837P", SAMPLE_TP_ID, SAMPLE_ORIGINAL_FILENAME
        )
        # Should still mark as passed but skip tracker update and SFTP
        assert result["validation_passed"] is True
        handler._update_tracker_validation.assert_not_called()

    def test_exception_in_processing(self, handler):
        handler._download_and_parse_json = MagicMock(side_effect=RuntimeError("boom"))
        result = handler._process_validation_result(
            SAMPLE_OUTPUT_KEY, "reveleer", "837P", SAMPLE_TP_ID, SAMPLE_ORIGINAL_FILENAME
        )
        assert result["validation_passed"] is False
        assert len(result["errors"]) == 1
        assert "boom" in result["errors"][0]

    def test_combined_errors_logged(self, handler):
        """Both JSONATA errors and schema errors present."""
        failed_json = {
            "_validationStatus": "FAILED",
            "_errorCount": 1,
            "_errors": {"context": "CLM01", "message": "bad field"},
            "_errorSummary": {"total": 1},
            "_claimType": "837P",
        }
        handler._download_and_parse_json = MagicMock(return_value=failed_json)
        handler._check_validation_report_with_retry = MagicMock(
            return_value=("vr_key", 1, "*** schema error line")
        )
        handler._find_tracker_record = MagicMock(return_value={"id": 99})
        handler._update_tracker_validation = MagicMock()

        result = handler._process_validation_result(
            SAMPLE_OUTPUT_KEY, "reveleer", "837P", SAMPLE_TP_ID, SAMPLE_ORIGINAL_FILENAME
        )
        assert result["validation_passed"] is False

    def test_errors_with_errorCode_fallback(self, handler):
        """Error dict uses errorCode instead of message."""
        failed_json = {
            "_validationStatus": "FAILED",
            "_errorCount": 1,
            "_errors": [{"context": "NM109", "errorCode": "INVALID"}],
            "_errorSummary": {},
            "_claimType": "837P",
        }
        handler._download_and_parse_json = MagicMock(return_value=failed_json)
        handler._check_validation_report_with_retry = MagicMock(return_value=(None, 0, None))
        handler._find_tracker_record = MagicMock(return_value={"id": 50})
        handler._update_tracker_validation = MagicMock()

        result = handler._process_validation_result(
            SAMPLE_OUTPUT_KEY, "reveleer", "837P", SAMPLE_TP_ID, SAMPLE_ORIGINAL_FILENAME
        )
        assert result["validation_passed"] is False


# ===========================================================================
# handle_s3_event
# ===========================================================================

class TestHandleS3Event:
    def test_pre_converted_format_success(self, handler):
        """Event with s3_bucket/s3_key keys."""
        handler._process_validation_result = MagicMock(
            return_value={"file_name": "test.DAT", "validation_passed": True, "sftp_uploaded": True, "errors": []}
        )
        event = _make_pre_converted_event()
        result = handler.handle_s3_event(event)
        assert result["success"] is True
        assert len(result["processed_files"]) == 1

    def test_raw_records_format_success(self, handler):
        """Event with Records[] array."""
        handler._process_validation_result = MagicMock(
            return_value={"file_name": "test.DAT", "validation_passed": True, "sftp_uploaded": True, "errors": []}
        )
        event = _make_raw_s3_event()
        result = handler.handle_s3_event(event)
        assert result["success"] is True
        assert len(result["processed_files"]) == 1

    def test_empty_event_no_records(self, handler):
        """No Records and no s3_bucket/s3_key → success with no processing."""
        result = handler.handle_s3_event({"Records": []})
        assert result["success"] is True
        assert len(result["processed_files"]) == 0

    def test_empty_event_no_keys(self, handler):
        """Completely empty event dict → success with no processing."""
        result = handler.handle_s3_event({})
        assert result["success"] is True

    def test_skip_non_reveleer_key(self, handler):
        """Key that doesn't match B2BI_OUTPUT_PATTERN is skipped."""
        event = _make_pre_converted_event(key="other/path/file.json")
        result = handler.handle_s3_event(event)
        assert result["success"] is True
        assert len(result["processed_files"]) == 0

    def test_skip_ack_subfolder(self, handler):
        """ACK subfolder files are skipped."""
        key = "reveleer/inbound/837P/output/tp-abc123/ACK/file.json"
        # This key won't match B2BI_OUTPUT_PATTERN because ACK/ is a subfolder
        event = _make_pre_converted_event(key=key)
        result = handler.handle_s3_event(event)
        assert result["success"] is True
        assert len(result["processed_files"]) == 0

    def test_skip_validation_report_subfolder(self, handler):
        key = "reveleer/inbound/837P/output/tp-abc123/VALIDATION_REPORT/file.json"
        event = _make_pre_converted_event(key=key)
        result = handler.handle_s3_event(event)
        assert result["success"] is True
        assert len(result["processed_files"]) == 0

    def test_skip_parsed_subfolder(self, handler):
        key = "reveleer/inbound/837P/output/tp-abc123/parsed/file.json"
        event = _make_pre_converted_event(key=key)
        result = handler.handle_s3_event(event)
        assert result["success"] is True
        assert len(result["processed_files"]) == 0

    def test_bad_filename_extraction_skipped(self, handler):
        """JSON filename that yields None from _extract_original_filename."""
        handler._extract_original_filename = MagicMock(return_value=None)
        event = _make_pre_converted_event()
        result = handler.handle_s3_event(event)
        assert result["success"] is True
        assert len(result["processed_files"]) == 0

    def test_error_in_individual_record(self, handler):
        """Exception in one record loop iteration is caught, added to errors."""
        handler._process_validation_result = MagicMock(side_effect=RuntimeError("record fail"))
        # Need a real _extract_original_filename so use the real one
        event = _make_pre_converted_event()
        result = handler.handle_s3_event(event)
        assert result["success"] is False
        assert len(result["errors"]) == 1
        assert "record fail" in result["errors"][0]

    def test_top_level_exception(self, handler):
        """Exception before the for-loop is caught at the outer try/except."""
        # Force an exception by making the event non-iterable in a creative way
        event = _make_pre_converted_event()
        # Patch _extract_original_filename to return a valid name,
        # but make _process_validation_result raise
        handler._extract_original_filename = MagicMock(return_value=SAMPLE_ORIGINAL_FILENAME)
        # We'll test the outer except by patching unquote_plus to raise
        with patch("app.services.b2bi_validation_handler.unquote_plus", side_effect=Exception("outer fail")):
            result = handler.handle_s3_event(event)
        assert result["success"] is False
        assert "outer fail" in result["errors"][0]

    def test_url_encoded_key_decoded(self, handler):
        """s3_key with URL encoding (%20) is properly decoded."""
        handler._process_validation_result = MagicMock(
            return_value={"file_name": "test.DAT", "validation_passed": True, "sftp_uploaded": True, "errors": []}
        )
        key = "reveleer/inbound/837P/output/tp-abc123/T.EDPS.PROF.D20260226.T043158.DAT.2026-02-25T23%3A02%3A03.320Z.json"
        event = _make_pre_converted_event(key=key)
        result = handler.handle_s3_event(event)
        assert result["success"] is True

    def test_multiple_records_in_raw_event(self, handler):
        """Multiple records in the Records[] array."""
        handler._process_validation_result = MagicMock(
            return_value={"file_name": "f.DAT", "validation_passed": True, "sftp_uploaded": True, "errors": []}
        )
        event = {
            "Records": [
                {"s3": {"bucket": {"name": SAMPLE_BUCKET}, "object": {"key": SAMPLE_OUTPUT_KEY}}},
                {"s3": {"bucket": {"name": SAMPLE_BUCKET}, "object": {"key": SAMPLE_OUTPUT_KEY.replace("837P", "837I").replace("PROF", "INST")}}},
            ]
        }
        result = handler.handle_s3_event(event)
        assert result["success"] is True
        assert len(result["processed_files"]) == 2

    def test_837i_event(self, handler):
        """Verify 837I type is extracted correctly."""
        handler._process_validation_result = MagicMock(
            return_value={"file_name": "test.DAT", "validation_passed": True, "sftp_uploaded": True, "errors": []}
        )
        key = "reveleer/inbound/837I/output/tp-abc123/T.EDPS.INST.D20260226.T043158.DAT.2026-02-25T23:02:03.320Z.json"
        event = _make_pre_converted_event(key=key)
        result = handler.handle_s3_event(event)
        assert result["success"] is True
        # Verify the edi_type passed to _process_validation_result
        call_kwargs = handler._process_validation_result.call_args[1]
        assert call_kwargs["edi_type"] == "837I"

    def test_avesis_834_event(self, handler):
        """Verify Avesis 834 S3 event is processed correctly."""
        handler._process_validation_result = MagicMock(
            return_value={"file_name": "T.MEMBER.ELIGIBILITY.EXPORT.20260317_001347.834", "validation_passed": True, "sftp_uploaded": True, "errors": []}
        )
        key = "avesis/inbound/834/output/tp-avesis456/T.MEMBER.ELIGIBILITY.EXPORT.20260317_001347.834.2026-03-17T00:13:47.000Z.json"
        event = _make_pre_converted_event(key=key)
        result = handler.handle_s3_event(event)
        assert result["success"] is True
        assert len(result["processed_files"]) == 1
        call_kwargs = handler._process_validation_result.call_args[1]
        assert call_kwargs["vendor"] == "avesis"
        assert call_kwargs["edi_type"] == "834"

    def test_hri_834_event(self, handler):
        """Verify HRI 834 S3 event is processed correctly."""
        handler._process_validation_result = MagicMock(
            return_value={"file_name": "T.EDPS.HRI.D20260331.T120000.DAT", "validation_passed": True, "sftp_uploaded": True, "errors": []}
        )
        key = "hri/inbound/834/output/tp-hri789/T.EDPS.HRI.D20260331.T120000.DAT.2026-03-31T12:00:00.000Z.json"
        event = _make_pre_converted_event(key=key)
        result = handler.handle_s3_event(event)
        assert result["success"] is True
        assert len(result["processed_files"]) == 1
        call_kwargs = handler._process_validation_result.call_args[1]
        assert call_kwargs["vendor"] == "hri"
        assert call_kwargs["edi_type"] == "834"


# ===========================================================================
# handle_b2bi_validation_event (module-level function)
# ===========================================================================

class TestHandleB2biValidationEvent:
    @patch("app.services.b2bi_validation_handler.B2BiValidationHandler")
    def test_success(self, mock_handler_cls):
        mock_instance = MagicMock()
        mock_instance.handle_s3_event.return_value = {
            "success": True,
            "processed_files": [{"file_name": "x.DAT"}],
            "errors": [],
        }
        mock_handler_cls.return_value = mock_instance

        result = handle_b2bi_validation_event({"job_type": "b2bi_validation_result"})
        assert result["success"] is True
        assert len(result["processed_files"]) == 1

    @patch("app.services.b2bi_validation_handler.B2BiValidationHandler")
    def test_exception(self, mock_handler_cls):
        mock_handler_cls.side_effect = RuntimeError("init failed")
        result = handle_b2bi_validation_event({})
        assert result["success"] is False
        assert "init failed" in result["errors"][0]


# ===========================================================================
# B2BI_OUTPUT_PATTERN regex
# ===========================================================================

class TestB2biOutputPattern:
    def test_matches_reveleer_837p(self):
        key = "reveleer/inbound/837P/output/tp-ff3ff22f13214994b/T.EDPS.PROF.D20260226.T043158.DAT.2026-02-25T23:02:03.320Z.json"
        m = B2BI_OUTPUT_PATTERN.match(key)
        assert m is not None
        assert m.group("vendor") == "reveleer"
        assert m.group("edi_type") == "837P"
        assert m.group("tp") == "tp-ff3ff22f13214994b"

    def test_matches_reveleer_837i(self):
        key = "reveleer/inbound/837I/output/tp-abc/file.json"
        m = B2BI_OUTPUT_PATTERN.match(key)
        assert m is not None
        assert m.group("vendor") == "reveleer"
        assert m.group("edi_type") == "837I"

    def test_matches_cigna_834(self):
        key = "cigna/inbound/834/output/tp-xyz/Qualexa_Eligibility_CIGNA_20260304.txt.2026-03-04T10:05:00.000Z.json"
        m = B2BI_OUTPUT_PATTERN.match(key)
        assert m is not None
        assert m.group("vendor") == "cigna"
        assert m.group("edi_type") == "834"
        assert m.group("tp") == "tp-xyz"

    def test_matches_scripius_834(self):
        key = "scripius/inbound/834/output/tp-scrip123/HMI_834_20260310.dat.2026-03-10T08:00:00.000Z.json"
        m = B2BI_OUTPUT_PATTERN.match(key)
        assert m is not None
        assert m.group("vendor") == "scripius"
        assert m.group("edi_type") == "834"
        assert m.group("tp") == "tp-scrip123"

    def test_matches_avesis_834(self):
        key = "avesis/inbound/834/output/tp-avesis456/T.MEMBER.ELIGIBILITY.EXPORT.20260317_001347.834.2026-03-17T00:13:47.000Z.json"
        m = B2BI_OUTPUT_PATTERN.match(key)
        assert m is not None
        assert m.group("vendor") == "avesis"
        assert m.group("edi_type") == "834"
        assert m.group("tp") == "tp-avesis456"

    def test_matches_hri_834(self):
        key = "hri/inbound/834/output/tp-hri789/T.EDPS.HRI.D20260331.T120000.DAT.2026-03-31T12:00:00.000Z.json"
        m = B2BI_OUTPUT_PATTERN.match(key)
        assert m is not None
        assert m.group("vendor") == "hri"
        assert m.group("edi_type") == "834"
        assert m.group("tp") == "tp-hri789"

    def test_does_not_match_subfolder(self):
        key = "reveleer/inbound/837P/output/tp-abc/parsed/file.json"
        m = B2BI_OUTPUT_PATTERN.match(key)
        assert m is None

    def test_does_not_match_non_json(self):
        key = "reveleer/inbound/837P/output/tp-abc/file.txt"
        m = B2BI_OUTPUT_PATTERN.match(key)
        assert m is None

    def test_does_not_match_wrong_prefix(self):
        key = "other/inbound/837P/output/tp-abc/file.json"
        m = B2BI_OUTPUT_PATTERN.match(key)
        assert m is None
