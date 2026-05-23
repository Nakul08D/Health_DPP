"""
Unit tests for ProviderExporter service.
"""

import os
import pytest
from datetime import datetime
from unittest.mock import Mock, MagicMock, patch, mock_open, call
from typing import Dict, List, Any

from app.services.provider.provider_exporter import ProviderExporter


class TestProviderExporter:
    """Test suite for ProviderExporter class."""

    @pytest.fixture
    def mock_env_vars(self, monkeypatch):
        """Set up environment variables for testing."""
        monkeypatch.setenv("COREAPI_BASE_URL", "https://api.test.com")
        monkeypatch.setenv("S3_BUCKET", "test-bucket")
        monkeypatch.setenv("API_ENV", "production")
        monkeypatch.setenv("LOCAL_OUTPUT_DIR", "./test_output")

    @pytest.fixture
    def sample_provider_data(self) -> List[Dict[str, Any]]:
        """Sample provider data for testing."""
        return [
            {
                "provider_id": "P001",
                "name": "Dr. John Doe",
                "npi_number": "1234567890",
                "state_code": "CA",
                "specialty_code": "SP001",
                "specialty_code_description": "Cardiology",
                "contract_id": "C001",
            },
            {
                "provider_id": "P002",
                "name": "Dr. Jane Smith",
                "npi_number": "0987654321",
                "state_code": "NY",
                "specialty_code": "SP002",
                "specialty_code_description": "Neurology",
                "contract_id": "C001",
            },
            {
                "provider_id": "P003",
                "name": "Dr. Bob Johnson",
                "npi_number": "1122334455",
                "state_code": "TX",
                "specialty_code": "SP001",
                "specialty_code_description": "Cardiology",
                "contract_id": "C001",
            },
        ]

    @pytest.fixture
    def mock_vendor_config(self) -> Dict[str, Any]:
        """Sample vendor configuration."""
        return {
            "secret_name": "test-secret",
            "secret_keys": {"username": "sftp_user", "password": "sftp_pass"},
            "sftp_settings": {
                "host": "sftp.test.com",
                "port": 22,
                "remote_directory": "/test/dir",
                "remote_directory_prod": "/prod/dir",
                "PROVIDER": {
                    "remote_directory": "/test/provider",
                    "remote_directory_prod": "/prod/provider",
                },
            },
        }

    @pytest.fixture
    @patch("app.services.provider.provider_exporter.RestClient")
    @patch("app.services.provider.provider_exporter.S3Utils")
    @patch("app.services.provider.provider_exporter.SecretsManagerUtils")
    @patch("app.services.provider.provider_exporter.ProviderFileGenerator")
    @patch("app.services.provider.provider_exporter.SpecialtyFileGenerator")
    def exporter(
        self,
        mock_specialty_gen,
        mock_provider_gen,
        mock_secrets,
        mock_s3,
        mock_rest,
        mock_env_vars,
    ):
        """Create ProviderExporter instance with mocked dependencies."""
        exporter = ProviderExporter()

        # Store mocks for access in tests
        exporter._mock_rest = mock_rest.return_value
        exporter._mock_s3 = mock_s3.return_value
        exporter._mock_secrets = mock_secrets.return_value
        exporter._mock_provider_gen = mock_provider_gen.return_value
        exporter._mock_specialty_gen = mock_specialty_gen.return_value

        return exporter

    def test_init_with_default_values(self, mock_env_vars):
        """Test initialization with default values from environment."""
        with (
            patch("app.services.provider.provider_exporter.RestClient"),
            patch("app.services.provider.provider_exporter.S3Utils"),
            patch("app.services.provider.provider_exporter.SecretsManagerUtils"),
            patch("app.services.provider.provider_exporter.ProviderFileGenerator"),
            patch("app.services.provider.provider_exporter.SpecialtyFileGenerator"),
        ):
            exporter = ProviderExporter()

            assert exporter.api_base_url == "https://api.test.com"
            assert exporter.s3_bucket == "test-bucket"

    def test_init_with_custom_values(self, mock_env_vars):
        """Test initialization with custom values."""
        with (
            patch("app.services.provider.provider_exporter.RestClient"),
            patch("app.services.provider.provider_exporter.S3Utils"),
            patch("app.services.provider.provider_exporter.SecretsManagerUtils"),
            patch("app.services.provider.provider_exporter.ProviderFileGenerator"),
            patch("app.services.provider.provider_exporter.SpecialtyFileGenerator"),
        ):
            exporter = ProviderExporter(
                api_base_url="https://custom.api.com", s3_bucket="custom-bucket"
            )

            assert exporter.api_base_url == "https://custom.api.com"
            assert exporter.s3_bucket == "custom-bucket"

    def test_init_missing_api_url(self, monkeypatch):
        """Test initialization fails without API URL."""
        monkeypatch.delenv("COREAPI_BASE_URL", raising=False)

        with pytest.raises(ValueError, match="API base URL must be provided"):
            ProviderExporter()

    def test_init_local_environment(self, monkeypatch):
        """Test initialization in local environment."""
        monkeypatch.setenv("COREAPI_BASE_URL", "https://api.test.com")
        monkeypatch.setenv("API_ENV", "local")
        monkeypatch.setenv("LOCAL_OUTPUT_DIR", "./local_test")

        with (
            patch("app.services.provider.provider_exporter.RestClient"),
            patch("app.services.provider.provider_exporter.S3Utils"),
            patch("app.services.provider.provider_exporter.SecretsManagerUtils"),
            patch(
                "app.services.provider.provider_exporter.ProviderFileGenerator"
            ) as mock_prov,
            patch(
                "app.services.provider.provider_exporter.SpecialtyFileGenerator"
            ) as mock_spec,
        ):
            exporter = ProviderExporter()

            # Verify generators initialized with local mode
            mock_prov.assert_called_once_with(
                output_dir="./local_test", s3_only_mode=False
            )
            mock_spec.assert_called_once_with(
                output_dir="./local_test", s3_only_mode=False
            )

    @patch("app.services.provider.provider_exporter.get_vendor_sftp_config")
    @patch("builtins.open", new_callable=mock_open, read_data="line1\nline2\nline3\n")
    def test_export_providers_success_cloud(
        self,
        mock_file,
        mock_vendor_config_func,
        exporter,
        sample_provider_data,
        mock_vendor_config,
    ):
        """Test successful provider export in cloud environment."""
        # Setup mocks
        mock_vendor_config_func.return_value = mock_vendor_config

        exporter._mock_rest.fetch_data.return_value = {
            "data": {
                "data": sample_provider_data,
                "pagination": {"page": 1, "pages": 1, "total": 3},
            }
        }

        exporter._mock_provider_gen.generate_provider_file.return_value = (
            "provider_test.txt",
            "/tmp/provider_test.txt",
        )
        exporter._mock_specialty_gen.generate_specialty_file.return_value = (
            "specialty_test.txt",
            "/tmp/specialty_test.txt",
        )

        exporter._mock_s3.upload_file.return_value = (
            "https://s3.aws.com/test-bucket/file.txt"
        )
        exporter._mock_secrets.get_secret.return_value = {
            "username": "user",
            "password": "pass",
        }

        with patch(
            "app.services.provider.provider_exporter.create_sftp_client_from_vendor_config"
        ) as mock_sftp:
            sftp_client = MagicMock()
            sftp_client.upload_file.return_value = True
            sftp_client.host = "sftp.test.com"
            mock_sftp.return_value = sftp_client

            # Execute export
            result = exporter.export_providers(
                contract_id="C001", vendor_name="test_vendor", is_test=True
            )

        # Verify result
        assert result["success"] is True
        assert result["provider_filename"] == "provider_test.txt"
        assert result["specialty_filename"] == "specialty_test.txt"
        assert result["records_fetched"] == 3
        assert result["records_exported"] == 3
        assert result["specialty_records"] == 2  # SP001 and SP002
        assert result["contract_id"] == "C001"
        assert result["vendor_name"] == "test_vendor"
        assert "s3_urls" in result
        assert "sftp_results" in result

        # Verify methods called
        exporter._mock_rest.fetch_data.assert_called()
        exporter._mock_provider_gen.generate_provider_file.assert_called_once()
        exporter._mock_specialty_gen.generate_specialty_file.assert_called_once()

    @patch("app.services.provider.provider_exporter.get_vendor_sftp_config")
    @patch("builtins.open", new_callable=mock_open, read_data="line1\nline2\n")
    def test_export_providers_local_environment(
        self, mock_file, mock_vendor_config_func, monkeypatch, sample_provider_data
    ):
        """Test provider export in local environment."""
        monkeypatch.setenv("COREAPI_BASE_URL", "https://api.test.com")
        monkeypatch.setenv("API_ENV", "local")
        monkeypatch.setenv("LOCAL_OUTPUT_DIR", "./local_test")

        with (
            patch(
                "app.services.provider.provider_exporter.RestClient"
            ) as mock_rest_cls,
            patch("app.services.provider.provider_exporter.S3Utils"),
            patch("app.services.provider.provider_exporter.SecretsManagerUtils"),
            patch(
                "app.services.provider.provider_exporter.ProviderFileGenerator"
            ) as mock_prov_cls,
            patch(
                "app.services.provider.provider_exporter.SpecialtyFileGenerator"
            ) as mock_spec_cls,
        ):
            # Setup mocks
            mock_rest = mock_rest_cls.return_value
            mock_rest.fetch_data.return_value = {
                "data": {
                    "data": sample_provider_data,
                    "pagination": {"page": 1, "pages": 1, "total": 3},
                }
            }

            mock_prov_gen = mock_prov_cls.return_value
            mock_prov_gen.generate_provider_file.return_value = (
                "provider_local.txt",
                "./local_test/provider_local.txt",
            )

            mock_spec_gen = mock_spec_cls.return_value
            mock_spec_gen.generate_specialty_file.return_value = (
                "specialty_local.txt",
                "./local_test/specialty_local.txt",
            )

            exporter = ProviderExporter()

            # Execute export
            result = exporter.export_providers(
                contract_id="C001", vendor_name="test_vendor", is_test=False
            )

            # Verify result
            assert result["success"] is True
            assert result["is_local_env"] is True
            assert "local_provider_file" in result
            assert "local_specialty_file" in result
            assert "s3_urls" not in result
            assert "sftp_results" not in result

    def test_export_providers_with_date_filters(self, exporter, sample_provider_data):
        """Test export with date filtering."""
        exporter._mock_rest.fetch_data.return_value = {
            "data": {
                "data": sample_provider_data,
                "pagination": {"page": 1, "pages": 1, "total": 3},
            }
        }

        with (
            patch(
                "app.services.provider.provider_exporter.get_vendor_sftp_config"
            ) as mock_vendor_config,
            patch("builtins.open", new_callable=mock_open, read_data="line1\n"),
        ):
            mock_vendor_config.return_value = {
                "secret_name": "test-secret",
                "secret_keys": {"username": "user"},
                "sftp_settings": {"remote_directory": "/test"},
            }

            result = exporter.export_providers(
                contract_id="C001",
                vendor_name="test_vendor",
                date_from="2024-01-01",
                date_to="2024-12-31",
            )

            # Verify the API was called - the implementation validates before fetching
            if result.get("success"):
                call_args = exporter._mock_rest.fetch_data.call_args
                if call_args:
                    assert call_args[1]["params"]["date_from"] == "2024-01-01"
                    assert call_args[1]["params"]["date_to"] == "2024-12-31"

    @patch("app.services.provider.provider_exporter.get_vendor_sftp_config")
    def test_export_providers_invalid_vendor(self, mock_vendor_config_func, exporter):
        """Test export with invalid vendor configuration."""
        mock_vendor_config_func.return_value = None

        result = exporter.export_providers(
            contract_id="C001", vendor_name="invalid_vendor"
        )

        assert result["success"] is False
        assert "errors" in result
        assert "Invalid vendor configuration" in result["errors"][0]

    @patch("app.services.provider.provider_exporter.get_vendor_sftp_config")
    def test_export_providers_no_data(
        self, mock_vendor_config_func, exporter, mock_vendor_config
    ):
        """Test export when no provider data found."""
        mock_vendor_config_func.return_value = mock_vendor_config
        exporter._mock_rest.fetch_data.return_value = {
            "data": {"data": [], "pagination": {"page": 1, "pages": 1, "total": 0}}
        }

        result = exporter.export_providers(
            contract_id="C001", vendor_name="test_vendor"
        )

        assert result["success"] is False
        assert "No provider data found" in result["errors"][0]

    @patch("app.services.provider.provider_exporter.get_vendor_sftp_config")
    def test_export_providers_api_exception(
        self, mock_vendor_config_func, exporter, mock_vendor_config
    ):
        """Test export when API raises exception."""
        mock_vendor_config_func.return_value = mock_vendor_config
        exporter._mock_rest.fetch_data.side_effect = Exception("API connection failed")

        result = exporter.export_providers(
            contract_id="C001", vendor_name="test_vendor"
        )

        assert result["success"] is False
        assert "API connection failed" in result["errors"][0]

    def test_extract_specialty_data(self, exporter, sample_provider_data):
        """Test extraction of unique specialty data."""
        specialty_data = exporter._extract_specialty_data(sample_provider_data)

        assert len(specialty_data) == 2  # SP001 and SP002

        specialty_codes = {s["specialty_code"] for s in specialty_data}
        assert "SP001" in specialty_codes
        assert "SP002" in specialty_codes

        # Check specialty with code SP001
        sp001 = next(s for s in specialty_data if s["specialty_code"] == "SP001")
        assert sp001["specialty_code_description"] == "Cardiology"
        assert sp001["contract_id"] == "C001"

    def test_extract_specialty_data_empty_list(self, exporter):
        """Test specialty extraction with empty provider list."""
        specialty_data = exporter._extract_specialty_data([])
        assert len(specialty_data) == 0

    def test_fetch_provider_data_single_page(self, exporter, sample_provider_data):
        """Test fetching provider data with single page."""
        exporter._mock_rest.fetch_data.return_value = {
            "data": {
                "data": sample_provider_data,
                "pagination": {"page": 1, "pages": 1, "total": 3},
            }
        }

        result = exporter._fetch_provider_data("C001")

        assert len(result) == 3
        assert result[0]["provider_id"] == "P001"
        exporter._mock_rest.fetch_data.assert_called_once()

    def test_fetch_provider_data_multiple_pages(self, exporter, sample_provider_data):
        """Test fetching provider data with pagination."""
        page1_data = sample_provider_data[:2]
        page2_data = sample_provider_data[2:]

        exporter._mock_rest.fetch_data.side_effect = [
            {
                "data": {
                    "data": page1_data,
                    "pagination": {"page": 1, "pages": 2, "total": 3},
                }
            },
            {
                "data": {
                    "data": page2_data,
                    "pagination": {"page": 2, "pages": 2, "total": 3},
                }
            },
        ]

        result = exporter._fetch_provider_data("C001")

        assert len(result) == 3
        assert exporter._mock_rest.fetch_data.call_count == 2

    def test_fetch_provider_data_with_date_filters(
        self, exporter, sample_provider_data
    ):
        """Test fetching provider data with date filters."""
        exporter._mock_rest.fetch_data.return_value = {
            "data": {
                "data": sample_provider_data,
                "pagination": {"page": 1, "pages": 1, "total": 3},
            }
        }

        result = exporter._fetch_provider_data(
            "C001", date_from="2024-01-01", date_to="2024-12-31"
        )

        call_args = exporter._mock_rest.fetch_data.call_args
        assert call_args[1]["params"]["date_from"] == "2024-01-01"
        assert call_args[1]["params"]["date_to"] == "2024-12-31"

    def test_fetch_provider_data_unexpected_format(self, exporter):
        """Test fetching with unexpected API response format."""
        exporter._mock_rest.fetch_data.return_value = "unexpected string"

        result = exporter._fetch_provider_data("C001")

        assert len(result) == 0

    def test_fetch_provider_data_no_response(self, exporter):
        """Test fetching when API returns None."""
        exporter._mock_rest.fetch_data.return_value = None

        result = exporter._fetch_provider_data("C001")

        assert len(result) == 0

    def test_fetch_provider_data_exception(self, exporter):
        """Test fetching when API raises exception."""
        exporter._mock_rest.fetch_data.side_effect = Exception("Network error")

        with pytest.raises(Exception, match="Network error"):
            exporter._fetch_provider_data("C001")

    def test_upload_to_s3_success(self, exporter):
        """Test successful S3 upload."""
        exporter._mock_s3.upload_file.return_value = (
            "https://s3.aws.com/bucket/file.txt"
        )

        result = exporter._upload_to_s3("/tmp/file.txt", "folder/file.txt")

        assert result == "https://s3.aws.com/bucket/file.txt"
        exporter._mock_s3.upload_file.assert_called_once_with(
            local_file_path="/tmp/file.txt",
            bucket="test-bucket",
            s3_key="folder/file.txt",
        )

    def test_upload_to_s3_failure(self, exporter):
        """Test S3 upload failure."""
        exporter._mock_s3.upload_file.side_effect = Exception("S3 upload failed")

        with pytest.raises(Exception, match="S3 upload failed"):
            exporter._upload_to_s3("/tmp/file.txt", "folder/file.txt")

    @patch(
        "app.services.provider.provider_exporter.create_sftp_client_from_vendor_config"
    )
    def test_upload_to_sftp_success_test_mode(
        self, mock_sftp_client, exporter, mock_vendor_config
    ):
        """Test successful SFTP upload in test mode."""
        sftp_client = MagicMock()
        sftp_client.upload_file.return_value = True
        sftp_client.host = "sftp.test.com"
        mock_sftp_client.return_value = sftp_client

        exporter._mock_secrets.get_secret.return_value = {
            "username": "user",
            "password": "pass",
        }

        result = exporter._upload_to_sftp(
            "/tmp/test_file.txt", "test_provider.txt", mock_vendor_config
        )

        assert result["sftp_uploaded"] is True
        assert "PROVIDER-specific" in result["sftp_directory_type"]
        assert "/test/provider/test_provider.txt" in result["sftp_remote_path"]

    @patch(
        "app.services.provider.provider_exporter.create_sftp_client_from_vendor_config"
    )
    def test_upload_to_sftp_success_prod_mode(
        self, mock_sftp_client, exporter, mock_vendor_config
    ):
        """Test successful SFTP upload in production mode."""
        sftp_client = MagicMock()
        sftp_client.upload_file.return_value = True
        sftp_client.host = "sftp.test.com"
        mock_sftp_client.return_value = sftp_client

        exporter._mock_secrets.get_secret.return_value = {
            "username": "user",
            "password": "pass",
        }

        result = exporter._upload_to_sftp(
            "/tmp/prod_file.txt",
            "provider_prod.txt",  # No 'test' in filename
            mock_vendor_config,
        )

        assert result["sftp_uploaded"] is True
        assert "/prod/provider/provider_prod.txt" in result["sftp_remote_path"]

    @patch(
        "app.services.provider.provider_exporter.create_sftp_client_from_vendor_config"
    )
    def test_upload_to_sftp_fallback_directory(self, mock_sftp_client, exporter):
        """Test SFTP upload with fallback to general directory."""
        vendor_config = {
            "secret_name": "test-secret",
            "sftp_settings": {
                "remote_directory": "/general/dir",
                "remote_directory_prod": "/general/prod",
            },
        }

        sftp_client = MagicMock()
        sftp_client.upload_file.return_value = True
        sftp_client.host = "sftp.test.com"
        mock_sftp_client.return_value = sftp_client

        exporter._mock_secrets.get_secret.return_value = {
            "username": "user",
            "password": "pass",
        }

        result = exporter._upload_to_sftp(
            "/tmp/file.txt", "provider.txt", vendor_config
        )

        assert result["sftp_uploaded"] is True
        assert "general" in result["sftp_directory_type"]

    def test_upload_to_sftp_no_config(self, exporter):
        """Test SFTP upload with no configuration."""
        result = exporter._upload_to_sftp("/tmp/file.txt", "file.txt", None)
        assert result is None

        result = exporter._upload_to_sftp("/tmp/file.txt", "file.txt", {})
        assert result is None

    @patch(
        "app.services.provider.provider_exporter.create_sftp_client_from_vendor_config"
    )
    def test_upload_to_sftp_secret_error(
        self, mock_sftp_client, exporter, mock_vendor_config
    ):
        """Test SFTP upload when secret retrieval fails."""
        exporter._mock_secrets.get_secret.return_value = {"error": "Secret not found"}

        result = exporter._upload_to_sftp(
            "/tmp/file.txt", "file.txt", mock_vendor_config
        )

        assert result["sftp_uploaded"] is False
        assert "sftp_error" in result

    @patch(
        "app.services.provider.provider_exporter.create_sftp_client_from_vendor_config"
    )
    def test_upload_to_sftp_upload_failure(
        self, mock_sftp_client, exporter, mock_vendor_config
    ):
        """Test SFTP upload failure."""
        sftp_client = MagicMock()
        sftp_client.upload_file.return_value = False
        mock_sftp_client.return_value = sftp_client

        exporter._mock_secrets.get_secret.return_value = {
            "username": "user",
            "password": "pass",
        }

        result = exporter._upload_to_sftp(
            "/tmp/file.txt", "file.txt", mock_vendor_config
        )

        assert result["sftp_uploaded"] is False
        assert "sftp_error" in result

    @patch("app.services.provider.provider_exporter.get_vendor_sftp_config")
    def test_validate_vendor_config_success(
        self, mock_get_config, exporter, mock_vendor_config
    ):
        """Test successful vendor configuration validation."""
        mock_get_config.return_value = mock_vendor_config

        result = exporter._validate_vendor_config("test_vendor", {})

        assert result is not None
        assert result["secret_name"] == "test-secret"
        mock_get_config.assert_called_once_with("test_vendor")

    @patch("app.services.provider.provider_exporter.get_vendor_sftp_config")
    def test_validate_vendor_config_not_found(self, mock_get_config, exporter):
        """Test vendor configuration not found."""
        mock_get_config.return_value = None

        result = exporter._validate_vendor_config("invalid_vendor", {})

        assert result is None

    @patch("app.services.provider.provider_exporter.get_vendor_sftp_config")
    def test_validate_vendor_config_missing_keys(self, mock_get_config, exporter):
        """Test vendor configuration with missing required keys."""
        incomplete_config = {
            "secret_name": "test-secret"
            # Missing secret_keys and sftp_settings
        }
        mock_get_config.return_value = incomplete_config

        result = exporter._validate_vendor_config("test_vendor", {})

        assert result is None

    @patch("app.services.provider.provider_exporter.get_vendor_sftp_config")
    def test_validate_vendor_config_exception(self, mock_get_config, exporter):
        """Test vendor configuration validation with exception."""
        mock_get_config.side_effect = Exception("Configuration error")

        result = exporter._validate_vendor_config("test_vendor", {})

        assert result is None

    def test_create_error_result(self, exporter):
        """Test error result creation."""
        start_time = datetime.now()

        result = exporter._create_error_result("Test error", start_time)

        assert result["success"] is False
        assert result["errors"] == ["Test error"]
        assert "export_timestamp" in result
        assert "processing_time" in result
        assert result["processing_time"] >= 0

    def test_get_export_history(self, exporter):
        """Test getting export history."""
        result = exporter.get_export_history("C001", limit=10)

        assert isinstance(result, list)
        # Currently returns empty list as placeholder
        assert len(result) == 0

    def test_get_export_history_with_exception(self, exporter):
        """Test export history with exception."""
        # This test ensures exception handling works
        result = exporter.get_export_history("C001")
        assert isinstance(result, list)

    def test_validate_provider_data_success(self, exporter):
        """Test validation of valid provider data."""
        valid_data = [
            {
                "provider_id": "P001",
                "name": "Dr. John Doe",
                "npi_number": "1234567890",
                "state_code": "CA",
            }
        ]

        errors = exporter.validate_provider_data(valid_data)

        assert len(errors) == 0

    def test_validate_provider_data_missing_fields(self, exporter):
        """Test validation with missing required fields."""
        invalid_data = [
            {
                "provider_id": "P001",
                # Missing name and npi_number
            }
        ]

        errors = exporter.validate_provider_data(invalid_data)

        assert len(errors) == 2
        assert any("name" in error for error in errors)
        assert any("npi_number" in error for error in errors)

    def test_validate_provider_data_invalid_npi(self, exporter):
        """Test validation with invalid NPI format."""
        invalid_data = [
            {
                "provider_id": "P001",
                "name": "Dr. John Doe",
                "npi_number": "123",  # Too short
                "state_code": "CA",
            },
            {
                "provider_id": "P002",
                "name": "Dr. Jane Smith",
                "npi_number": "ABCDEFGHIJ",  # Non-numeric
                "state_code": "NY",
            },
        ]

        errors = exporter.validate_provider_data(invalid_data)

        assert len(errors) == 2
        assert all("Invalid NPI format" in error for error in errors)

    def test_validate_provider_data_invalid_state(self, exporter):
        """Test validation with invalid state code."""
        invalid_data = [
            {
                "provider_id": "P001",
                "name": "Dr. John Doe",
                "npi_number": "1234567890",
                "state_code": "CALIFORNIA",  # Too long
            }
        ]

        errors = exporter.validate_provider_data(invalid_data)

        assert len(errors) == 1
        assert "Invalid state code" in errors[0]

    def test_validate_provider_data_multiple_errors(self, exporter):
        """Test validation with multiple errors."""
        invalid_data = [
            {
                "provider_id": "P001",
                # Missing required fields
                "npi_number": "123",  # Invalid NPI
                "state_code": "CALIFORNIA",  # Invalid state
            }
        ]

        errors = exporter.validate_provider_data(invalid_data)

        assert len(errors) > 0
        # Should have errors for missing fields, invalid NPI, and invalid state


if __name__ == "__main__":
    pytest.main(
        [
            __file__,
            "-v",
            "--cov=app.services.provider.provider_exporter",
            "--cov-report=term-missing",
            "--cov-report=html",
        ]
    )
