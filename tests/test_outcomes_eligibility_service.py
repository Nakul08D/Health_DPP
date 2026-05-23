"""
Test cases for Outcomes Eligibility Service.

Covers:
- Service initialisation
- Member data fetching with pagination
- Field mapping (all 29 fields)
- File generation (pipe-delimited, headers, UTF-8)
- Filename pattern (test vs production)
- S3 upload
- SFTP upload (runs in dev + prod)
- Upload orchestration
- Error handling
"""

import os
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch

import pytest

from app.services.outcomes_eligibility_service import OutcomesEligibilityService


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SAMPLE_LAYOUT = {
    "delimiter": "|",
    "has_header": True,
    "headers": [
        "MEMBER_ID", "MEMBER_LAST_NAME", "MEMBER_FIRST_NAME", "MEMBER_MIDDLE_INITIAL",
        "MEMBER_GENDER", "MEMBER_DATE_OF_BIRTH", "MEMBER_ADDRESS1", "MEMBER_ADDRESS2",
        "MEMBER_CITY", "MEMBER_STATE", "MEMBER_ZIP_CODE", "MEMBER_PHONE_NUMBER",
        "PLAN_EFFECTIVE_DATE", "PLAN_TERM_DATE", "DATE_OF_DEATH",
        "CLIENT_INTERNAL_MAPPING_CODE", "MTM_EFFECTIVE_DATE", "MEMBER_MBI",
        "CMS_CONTRACT_NUMBER", "CMS_PBP_NUMBER", "CARRIER", "ACCOUNT", "GROUP",
        "ACCESSIBLE_FORMAT", "ISO_LANGUAGE", "MEMBER_PRIMARY_LANGUAGE",
        "NEEDS_TRANSLATION", "DMP_STATUS", "DMP_DATE",
    ],
    "field_mappings": {
        "MEMBER_ID":                    {"source": "MEMBER_ID",                    "required": True,  "max_length": 50},
        "MEMBER_LAST_NAME":             {"source": "MEMBER_LAST_NAME",             "required": True,  "max_length": 100},
        "MEMBER_FIRST_NAME":            {"source": "MEMBER_FIRST_NAME",            "required": True,  "max_length": 100},
        "MEMBER_MIDDLE_INITIAL":        {"source": "MEMBER_MIDDLE_INITIAL",        "required": False, "max_length": 1},
        "MEMBER_GENDER":                {"source": "MEMBER_GENDER",                "required": False, "max_length": 1},
        "MEMBER_DATE_OF_BIRTH":         {"source": "MEMBER_DATE_OF_BIRTH",         "required": False, "max_length": 10, "format": "YYYY-MM-DD"},
        "MEMBER_ADDRESS1":              {"source": "MEMBER_ADDRESS1",              "required": False, "max_length": 100},
        "MEMBER_ADDRESS2":              {"source": "MEMBER_ADDRESS2",              "required": False, "max_length": 100},
        "MEMBER_CITY":                  {"source": "MEMBER_CITY",                  "required": False, "max_length": 50},
        "MEMBER_STATE":                 {"source": "MEMBER_STATE",                 "required": False, "max_length": 2},
        "MEMBER_ZIP_CODE":              {"source": "MEMBER_ZIP_CODE",              "required": False, "max_length": 10},
        "MEMBER_PHONE_NUMBER":          {"source": "MEMBER_PHONE_NUMBER",          "required": False, "max_length": 10},
        "PLAN_EFFECTIVE_DATE":          {"source": "PLAN_EFFECTIVE_DATE",          "required": False, "max_length": 10, "format": "YYYY-MM-DD"},
        "PLAN_TERM_DATE":               {"source": "PLAN_TERM_DATE",               "required": False, "max_length": 10, "format": "YYYY-MM-DD"},
        "DATE_OF_DEATH":                {"source": "DATE_OF_DEATH",                "required": False, "max_length": 10, "format": "YYYY-MM-DD"},
        "CLIENT_INTERNAL_MAPPING_CODE": {"source": "CLIENT_INTERNAL_MAPPING_CODE", "required": False, "max_length": 50},
        "MTM_EFFECTIVE_DATE":           {"source": "MTM_EFFECTIVE_DATE",           "required": False, "max_length": 10, "format": "YYYY-MM-DD"},
        "MEMBER_MBI":                   {"source": "MEMBER_MBI",                   "required": False, "max_length": 50},
        "CMS_CONTRACT_NUMBER":          {"source": "CMS_CONTRACT_NUMBER",          "required": False, "max_length": 20},
        "CMS_PBP_NUMBER":               {"source": "CMS_PBP_NUMBER",               "required": False, "max_length": 20},
        "CARRIER":                      {"source": "CARRIER",                      "required": False, "max_length": 50},
        "ACCOUNT":                      {"source": "ACCOUNT",                      "required": False, "max_length": 50},
        "GROUP":                        {"source": "GROUP",                        "required": False, "max_length": 50},
        "ACCESSIBLE_FORMAT":            {"source": "ACCESSIBLE_FORMAT",            "required": False, "max_length": 50},
        "ISO_LANGUAGE":                 {"source": "ISO_LANGUAGE",                 "required": False, "max_length": 10},
        "MEMBER_PRIMARY_LANGUAGE":      {"source": "MEMBER_PRIMARY_LANGUAGE",      "required": False, "max_length": 100},
        "NEEDS_TRANSLATION":            {"source": "NEEDS_TRANSLATION",            "required": False, "max_length": 10},
        "DMP_STATUS":                   {"source": "DMP_STATUS",                   "required": False, "max_length": 50},
        "DMP_DATE":                     {"source": "DMP_DATE",                     "required": False, "max_length": 10, "format": "YYYY-MM-DD"},
    },
    "validation_rules": {"date_format": "YYYY-MM-DD"},
    "file_config": {
        "production_pattern": "Qualexa_Eligibility_{timestamp}.txt",
        "test_pattern":        "Qualexa_Eligibility_TEST_{timestamp}.txt",
        "timestamp_format":    "%Y%m%d_%H%M%S",
    },
}

SAMPLE_MEMBER = {
    "MEMBER_ID": "00135920201",
    "MEMBER_LAST_NAME": "Gomez",
    "MEMBER_FIRST_NAME": "Thomas",
    "MEMBER_MIDDLE_INITIAL": "B",
    "MEMBER_GENDER": "F",
    "MEMBER_DATE_OF_BIRTH": "2000-10-14",
    "MEMBER_ADDRESS1": "303 S HICKORY ST",
    "MEMBER_ADDRESS2": "",
    "MEMBER_CITY": "ABERDEEN",
    "MEMBER_STATE": "MS",
    "MEMBER_ZIP_CODE": "39730-3109",
    "MEMBER_PHONE_NUMBER": "9096688394",
    "PLAN_EFFECTIVE_DATE": "2026-01-01",
    "PLAN_TERM_DATE": "2026-12-31",
    "DATE_OF_DEATH": "",
    "CLIENT_INTERNAL_MAPPING_CODE": "",
    "MTM_EFFECTIVE_DATE": "",
    "MEMBER_MBI": "2C41MH8JM92",
    "CMS_CONTRACT_NUMBER": "H8879",
    "CMS_PBP_NUMBER": "",
    "CARRIER": "",
    "ACCOUNT": "",
    "GROUP": "",
    "ACCESSIBLE_FORMAT": "",
    "ISO_LANGUAGE": "",
    "MEMBER_PRIMARY_LANGUAGE": "UNKNOWN",
    "NEEDS_TRANSLATION": "",
    "DMP_STATUS": "",
    "DMP_DATE": "",
}


@pytest.fixture
def service():
    with patch.dict(os.environ, {"API_ENV": "development", "S3_BUCKET": "test-bucket"}):
        with patch.object(OutcomesEligibilityService, "_load_layout_config", return_value=SAMPLE_LAYOUT):
            svc = OutcomesEligibilityService()
    return svc


# ---------------------------------------------------------------------------
# Initialisation
# ---------------------------------------------------------------------------

class TestServiceInitialisation:

    def test_initialises_with_development_env(self, service):
        assert service.api_env == "development"

    def test_initialises_with_s3_bucket(self, service):
        assert service.s3_bucket == "test-bucket"

    def test_initialises_with_default_coreapi_url(self):
        with patch.dict(os.environ, {"API_ENV": "local", "COREAPI_BASE_URL": "http://localhost:3000"}):
            with patch.object(OutcomesEligibilityService, "_load_layout_config", return_value=SAMPLE_LAYOUT):
                svc = OutcomesEligibilityService()
        assert "localhost" in svc.core_api_base_url

    def test_loads_layout_config(self, service):
        assert service.layout_config is not None
        assert "headers" in service.layout_config
        assert len(service.layout_config["headers"]) == 29


# ---------------------------------------------------------------------------
# Fetch member data
# ---------------------------------------------------------------------------

class TestFetchMemberData:

    def test_fetches_single_page(self, service):
        api_response = {
            "data": [SAMPLE_MEMBER],
            "pagination": {"has_next": False, "total_pages": 1, "total": 1},
        }
        service.rest_client.fetch_data = Mock(return_value=api_response)

        members = service.fetch_member_data()

        assert len(members) == 1
        assert members[0]["MEMBER_ID"] == "00135920201"

    def test_fetches_multiple_pages(self, service):
        page1 = {
            "data": [SAMPLE_MEMBER] * 3,
            "pagination": {"has_next": True, "total_pages": 2, "total": 5},
        }
        page2 = {
            "data": [SAMPLE_MEMBER] * 2,
            "pagination": {"has_next": False, "total_pages": 2, "total": 5},
        }
        service.rest_client.fetch_data = Mock(side_effect=[page1, page2])

        members = service.fetch_member_data()

        assert len(members) == 5
        assert service.rest_client.fetch_data.call_count == 2

    def test_returns_empty_list_when_no_data(self, service):
        api_response = {
            "data": [],
            "pagination": {"has_next": False, "total_pages": 1, "total": 0},
        }
        service.rest_client.fetch_data = Mock(return_value=api_response)

        members = service.fetch_member_data()

        assert members == []

    def test_stops_pagination_when_has_next_false(self, service):
        api_response = {
            "data": [SAMPLE_MEMBER],
            "pagination": {"has_next": False, "total_pages": 1, "total": 1},
        }
        service.rest_client.fetch_data = Mock(return_value=api_response)

        service.fetch_member_data()

        assert service.rest_client.fetch_data.call_count == 1

    def test_raises_on_api_error(self, service):
        service.rest_client.fetch_data = Mock(side_effect=Exception("API error"))

        with pytest.raises(Exception, match="API error"):
            service.fetch_member_data()

    def test_default_limit_is_1000(self, service):
        api_response = {
            "data": [],
            "pagination": {"has_next": False, "total_pages": 1, "total": 0},
        }
        service.rest_client.fetch_data = Mock(return_value=api_response)

        service.fetch_member_data()

        call_params = service.rest_client.fetch_data.call_args.kwargs["params"]
        assert call_params["limit"] == 1000


# ---------------------------------------------------------------------------
# Field mapping
# ---------------------------------------------------------------------------

class TestFieldMapping:

    def test_all_29_fields_present(self, service):
        mapped = service._map_member(SAMPLE_MEMBER)
        assert len(mapped) == 29

    def test_member_id_mapped_correctly(self, service):
        mapped = service._map_member(SAMPLE_MEMBER)
        assert mapped["MEMBER_ID"] == "00135920201"

    def test_cms_contract_number_is_h8879(self, service):
        mapped = service._map_member(SAMPLE_MEMBER)
        assert mapped["CMS_CONTRACT_NUMBER"] == "H8879"

    def test_language_defaults_to_unknown(self, service):
        mapped = service._map_member(SAMPLE_MEMBER)
        assert mapped["MEMBER_PRIMARY_LANGUAGE"] == "UNKNOWN"

    def test_none_value_becomes_empty_string(self, service):
        member = {**SAMPLE_MEMBER, "MEMBER_ADDRESS2": None}
        mapped = service._map_member(member)
        assert mapped["MEMBER_ADDRESS2"] == ""

    def test_missing_field_becomes_empty_string(self, service):
        member = {k: v for k, v in SAMPLE_MEMBER.items() if k != "PLAN_TERM_DATE"}
        mapped = service._map_member(member)
        assert mapped["PLAN_TERM_DATE"] == ""

    def test_middle_initial_truncated_to_1_char(self, service):
        member = {**SAMPLE_MEMBER, "MEMBER_MIDDLE_INITIAL": "AB"}
        mapped = service._map_member(member)
        assert mapped["MEMBER_MIDDLE_INITIAL"] == "A"

    def test_state_truncated_to_2_chars(self, service):
        member = {**SAMPLE_MEMBER, "MEMBER_STATE": "MIS"}
        mapped = service._map_member(member)
        assert mapped["MEMBER_STATE"] == "MI"

    def test_date_of_birth_format(self, service):
        mapped = service._map_member(SAMPLE_MEMBER)
        assert mapped["MEMBER_DATE_OF_BIRTH"] == "2000-10-14"

    def test_plan_term_date_empty_for_active_member(self, service):
        member = {**SAMPLE_MEMBER, "PLAN_TERM_DATE": ""}
        mapped = service._map_member(member)
        assert mapped["PLAN_TERM_DATE"] == ""

    def test_required_field_missing_logs_error(self, service):
        member = {**SAMPLE_MEMBER, "MEMBER_ID": ""}
        with patch.object(service, "_map_member", wraps=service._map_member):
            with patch("app.services.outcomes_eligibility_service.logger") as mock_logger:
                service._map_member(member)
                calls = [str(c) for c in mock_logger.error.call_args_list]
                assert any("MEMBER_ID" in c for c in calls)


# ---------------------------------------------------------------------------
# File generation
# ---------------------------------------------------------------------------

class TestFileGeneration:

    def test_generates_pipe_delimited_file(self, service):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            output_path = f.name

        try:
            service.generate_file([SAMPLE_MEMBER], output_path)

            with open(output_path, encoding="utf-8") as f:
                content = f.read()

            assert "|" in content
        finally:
            Path(output_path).unlink(missing_ok=True)

    def test_first_row_is_header(self, service):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            output_path = f.name

        try:
            service.generate_file([SAMPLE_MEMBER], output_path)

            with open(output_path, encoding="utf-8") as f:
                first_line = f.readline().strip()

            assert "MEMBER_ID" in first_line
            assert "MEMBER_LAST_NAME" in first_line
        finally:
            Path(output_path).unlink(missing_ok=True)

    def test_correct_record_count(self, service):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            output_path = f.name

        try:
            service.generate_file([SAMPLE_MEMBER, SAMPLE_MEMBER], output_path)

            with open(output_path, encoding="utf-8") as f:
                lines = [l for l in f.readlines() if l.strip()]

            # 1 header + 2 data rows
            assert len(lines) == 3
        finally:
            Path(output_path).unlink(missing_ok=True)

    def test_no_quotes_in_file(self, service):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            output_path = f.name

        try:
            service.generate_file([SAMPLE_MEMBER], output_path)

            with open(output_path, encoding="utf-8") as f:
                content = f.read()

            assert '"' not in content
        finally:
            Path(output_path).unlink(missing_ok=True)

    def test_pipe_in_field_value_does_not_add_quotes(self, service):
        """Field values containing pipe must not be quoted — spec says no quotes."""
        member = {**SAMPLE_MEMBER, "MEMBER_ADDRESS1": "123 MAIN ST|APT 1"}
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            output_path = f.name

        try:
            service.generate_file([member], output_path)

            with open(output_path, encoding="utf-8") as f:
                content = f.read()

            assert '"' not in content
        finally:
            Path(output_path).unlink(missing_ok=True)

    def test_file_is_utf8_encoded(self, service):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            output_path = f.name

        try:
            service.generate_file([SAMPLE_MEMBER], output_path)
            # Reading with utf-8 should not raise
            with open(output_path, encoding="utf-8") as f:
                f.read()
        finally:
            Path(output_path).unlink(missing_ok=True)

    def test_empty_file_has_headers_only(self, service):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            output_path = f.name

        try:
            service._generate_empty_file(output_path)

            with open(output_path, encoding="utf-8") as f:
                lines = [l for l in f.readlines() if l.strip()]

            assert len(lines) == 1
            assert "MEMBER_ID" in lines[0]
        finally:
            Path(output_path).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Filename generation
# ---------------------------------------------------------------------------

class TestFilenameGeneration:

    def test_development_filename_has_test_suffix(self, service):
        service.api_env = "development"
        filename = service._generate_filename()
        assert "TEST" in filename
        assert filename.startswith("Qualexa_Eligibility_TEST_")
        assert filename.endswith(".txt")

    def test_qa_filename_has_test_suffix(self, service):
        service.api_env = "qa"
        filename = service._generate_filename()
        assert "TEST" in filename

    def test_local_filename_has_test_suffix(self, service):
        service.api_env = "local"
        filename = service._generate_filename()
        assert "TEST" in filename

    def test_production_filename_has_no_test_suffix(self, service):
        service.api_env = "production"
        filename = service._generate_filename()
        assert "TEST" not in filename
        assert filename.startswith("Qualexa_Eligibility_")
        assert filename.endswith(".txt")

    def test_filename_contains_timestamp(self, service):
        filename = service._generate_filename()
        # Timestamp format is %Y%m%d_%H%M%S — check date portion
        today = datetime.now().strftime("%Y%m%d")
        assert today in filename


# ---------------------------------------------------------------------------
# S3 upload
# ---------------------------------------------------------------------------

class TestS3Upload:

    def test_upload_to_s3_success(self, service):
        with patch("app.services.outcomes_eligibility_service.S3Utils") as mock_s3:
            mock_s3.return_value.upload_file_with_metadata.return_value = "s3://test-bucket/key"

            result = service._upload_to_s3("local/path/file.txt", "file.txt")

            assert result is True

    def test_upload_to_s3_skipped_when_no_bucket(self, service):
        service.s3_bucket = None

        result = service._upload_to_s3("local/path/file.txt", "file.txt")

        assert result is False

    def test_perform_uploads_logs_warning_not_error_when_s3_not_configured(self, service):
        """S3 not configured should log warning (skipped), not error (failed)."""
        service.s3_bucket = None

        with patch.object(service, "upload_to_sftp", return_value=True):
            with patch("app.services.outcomes_eligibility_service.Path"):
                with patch("app.services.outcomes_eligibility_service.logger") as mock_logger:
                    service._perform_uploads("local/file.txt", "file.txt")

                    warning_calls = [str(c) for c in mock_logger.warning.call_args_list]
                    error_calls = [str(c) for c in mock_logger.error.call_args_list]
                    assert any("S3 bucket is not configured" in c for c in warning_calls)
                    assert not any("S3 failed" in c for c in error_calls)

    def test_upload_to_s3_returns_false_on_exception(self, service):
        with patch("app.services.outcomes_eligibility_service.S3Utils") as mock_s3:
            mock_s3.return_value.upload_file_with_metadata.side_effect = Exception("S3 error")

            result = service._upload_to_s3("local/path/file.txt", "file.txt")

            assert result is False

    def test_s3_key_uses_outcomes_prefix(self, service):
        with patch("app.services.outcomes_eligibility_service.S3Utils") as mock_s3:
            mock_instance = mock_s3.return_value
            mock_instance.upload_file_with_metadata.return_value = "s3://bucket/key"

            service._upload_to_s3("local/file.txt", "Qualexa_Eligibility_TEST_20260414.txt")

            call_kwargs = mock_instance.upload_file_with_metadata.call_args.kwargs
            assert call_kwargs["s3_key"].startswith("outcomes/eligibility/")


# ---------------------------------------------------------------------------
# SFTP upload
# ---------------------------------------------------------------------------

class TestSFTPUpload:

    def test_sftp_upload_success(self, service):
        mock_sftp = MagicMock()
        mock_sftp.__enter__ = Mock(return_value=mock_sftp)
        mock_sftp.__exit__ = Mock(return_value=False)
        mock_sftp.upload_file.return_value = True
        service.sftp_client = mock_sftp

        mock_vendor_config = {
            "sftp_settings": {
                "remote_directory": "/to_outcomes",
                "remote_directory_prod": "/to_outcomes",
            }
        }
        service.vendor_config = mock_vendor_config

        result = service.upload_to_sftp("local/file.txt", "file.txt")

        assert result is True

    def test_sftp_upload_returns_false_on_exception(self, service):
        service.sftp_client = None

        with patch.object(service, "_initialize_sftp_client", side_effect=Exception("SFTP init failed")):
            result = service.upload_to_sftp("local/file.txt", "file.txt")

        assert result is False

    def test_sftp_upload_runs_in_development(self, service):
        """SFTP must run in development (not just production) for test file delivery."""
        service.api_env = "development"

        mock_sftp = MagicMock()
        mock_sftp.__enter__ = Mock(return_value=mock_sftp)
        mock_sftp.__exit__ = Mock(return_value=False)
        mock_sftp.upload_file.return_value = True
        service.sftp_client = mock_sftp
        service.vendor_config = {
            "sftp_settings": {
                "remote_directory": "/to_outcomes",
                "remote_directory_prod": "/to_outcomes",
            }
        }

        result = service.upload_to_sftp("local/file.txt", "file.txt")

        assert result is True

    def test_sftp_remote_path_uses_to_outcomes(self, service):
        mock_sftp = MagicMock()
        mock_sftp.__enter__ = Mock(return_value=mock_sftp)
        mock_sftp.__exit__ = Mock(return_value=False)
        mock_sftp.upload_file.return_value = True
        service.sftp_client = mock_sftp
        service.vendor_config = {
            "sftp_settings": {
                "remote_directory": "/to_outcomes",
                "remote_directory_prod": "/to_outcomes",
            }
        }

        service.upload_to_sftp("local/file.txt", "myfile.txt")

        call_args = mock_sftp.upload_file.call_args.args
        assert "/to_outcomes/myfile.txt" in call_args


# ---------------------------------------------------------------------------
# process_eligibility_file (main entry point)
# ---------------------------------------------------------------------------

class TestProcessEligibilityFile:

    def test_local_env_saves_file_locally_no_uploads(self, service):
        service.api_env = "local"

        with patch.object(service, "fetch_member_data", return_value=[SAMPLE_MEMBER]):
            with patch.object(service, "generate_file", return_value="temp/file.txt"):
                with patch.object(service, "_perform_uploads") as mock_uploads:
                    with patch("app.services.outcomes_eligibility_service.Path"):
                        result = service.process_eligibility_file(output_dir="app/output/outcomes_eligibility")

        assert result is True
        mock_uploads.assert_not_called()

    def test_non_local_performs_uploads(self, service):
        service.api_env = "development"

        with patch.object(service, "fetch_member_data", return_value=[SAMPLE_MEMBER]):
            with patch.object(service, "generate_file", return_value="temp/file.txt"):
                with patch.object(service, "_perform_uploads", return_value=True) as mock_uploads:
                    with patch("app.services.outcomes_eligibility_service.Path"):
                        result = service.process_eligibility_file(output_dir="temp/outcomes_eligibility")

        assert result is True
        mock_uploads.assert_called_once()

    def test_generates_empty_file_when_no_members(self, service):
        service.api_env = "local"

        with patch.object(service, "fetch_member_data", return_value=[]):
            with patch.object(service, "_generate_empty_file") as mock_empty:
                with patch.object(service, "generate_file") as mock_gen:
                    with patch("app.services.outcomes_eligibility_service.Path"):
                        service.process_eligibility_file(output_dir="app/output/outcomes_eligibility")

        mock_empty.assert_called_once()
        mock_gen.assert_not_called()

    def test_returns_false_on_exception(self, service):
        with patch.object(service, "fetch_member_data", side_effect=Exception("fetch failed")):
            result = service.process_eligibility_file()

        assert result is False

    def test_perform_uploads_s3_and_sftp(self, service):
        with patch.object(service, "_upload_to_s3", return_value=True) as mock_s3:
            with patch.object(service, "upload_to_sftp", return_value=True) as mock_sftp:
                with patch("app.services.outcomes_eligibility_service.Path"):
                    result = service._perform_uploads("local/file.txt", "file.txt")

        assert result is True
        mock_s3.assert_called_once()
        mock_sftp.assert_called_once()

    def test_perform_uploads_returns_false_when_sftp_fails(self, service):
        with patch.object(service, "_upload_to_s3", return_value=True):
            with patch.object(service, "upload_to_sftp", return_value=False):
                with patch("app.services.outcomes_eligibility_service.Path"):
                    result = service._perform_uploads("local/file.txt", "file.txt")

        assert result is False

    def test_temp_file_deleted_after_successful_uploads(self, service):
        with patch.object(service, "_upload_to_s3", return_value=True):
            with patch.object(service, "upload_to_sftp", return_value=True):
                with patch("app.services.outcomes_eligibility_service.Path") as mock_path:
                    service._perform_uploads("local/file.txt", "file.txt")
                    mock_path.return_value.unlink.assert_called_once()

    def test_temp_file_retained_when_sftp_fails(self, service):
        with patch.object(service, "_upload_to_s3", return_value=True):
            with patch.object(service, "upload_to_sftp", return_value=False):
                with patch("app.services.outcomes_eligibility_service.Path") as mock_path:
                    service._perform_uploads("local/file.txt", "file.txt")
                    mock_path.return_value.unlink.assert_not_called()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
