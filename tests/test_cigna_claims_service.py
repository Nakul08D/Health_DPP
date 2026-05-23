"""
Test suite for CignaClaimsService.

This module contains comprehensive tests for the Cigna claims service,
covering initialization, data fetching, transformations, file generation,
and upload functionality.
"""

import json
import os
import pytest
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch, mock_open, MagicMock

from app.services.cigna_claims_service import CignaClaimsService, run_cigna_claims_job


class TestCignaClaimsServiceInitialization:
    """Test cases for CignaClaimsService initialization."""

    @pytest.fixture
    def sample_layout_config(self):
        """Sample layout configuration for testing."""
        return {
            "fileFormat": "pipe_delimited",
            "delimiter": "|",
            "hasHeader": True,
            "hasTrailer": False,
            "fileNameTemplate": "QUALX_PaidClaims_{date}",
            "field_mappings": {
                "Payer Assigned Claim Number": {
                    "source": "payer_assigned_claim_number",
                    "required": True,
                    "max_length": 50
                },
                "Claim Line Sequence": {
                    "source": "claim_line_sequence",
                    "required": True,
                    "max_length": 10
                },
                "Patient Last Name": {
                    "source": "patient_last_name",
                    "required": True,
                    "max_length": 50
                },
                "Patient First Name": {
                    "source": "patient_first_name",
                    "required": True,
                    "max_length": 50
                },
                "Patient Date of Birth": {
                    "source": "patient_date_of_birth",
                    "required": True,
                    "max_length": 8
                },
                "Paid Date": {
                    "source": "paid_date",
                    "required": True,
                    "max_length": 8
                },
                "Charge": {
                    "source": "charge",
                    "required": True,
                    "max_length": 15
                },
                "Paid Amount": {
                    "source": "paid_amount",
                    "required": True,
                    "max_length": 15
                }
            },
            "transformations": {
                "date_fields": ["Patient Date of Birth", "Paid Date"],
                "decimal_fields": ["Charge", "Paid Amount"]
            }
        }

    @pytest.fixture
    def sample_claims_data(self):
        """Sample claims data for testing."""
        return [
            {
                "payer_assigned_claim_number": "CLM001",
                "claim_line_sequence": "1",
                "patient_last_name": "Doe",
                "patient_first_name": "John",
                "patient_date_of_birth": "1990-01-15",
                "paid_date": "2024-11-01",
                "charge": 150.00,
                "paid_amount": 120.00
            },
            {
                "payer_assigned_claim_number": "CLM002",
                "claim_line_sequence": "1",
                "patient_last_name": "Smith",
                "patient_first_name": "Jane",
                "patient_date_of_birth": "1985-05-20",
                "paid_date": "2024-11-02",
                "charge": 200.50,
                "paid_amount": 180.25
            }
        ]

    def test_init_with_default_config_path(self, sample_layout_config):
        """Test service initialization with default config path."""
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_layout_config))):
            with patch.dict(os.environ, {
                'API_ENV': 'development',
                'COREAPI_BASE_URL': 'http://test-api.com',
                'S3_BUCKET': 'test-bucket'
            }):
                with patch('app.services.cigna_claims_service.SecretsManagerUtils'):
                    with patch('app.services.cigna_claims_service.RestClient'):
                        service = CignaClaimsService()
                        assert 'cigna_claims_layout.json' in service.config_path
                        assert service.api_env == 'development'

    def test_init_with_custom_config_path(self, sample_layout_config):
        """Test service initialization with custom config path."""
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_layout_config))):
            with patch.dict(os.environ, {'API_ENV': 'production'}):
                with patch('app.services.cigna_claims_service.SecretsManagerUtils'):
                    with patch('app.services.cigna_claims_service.RestClient'):
                        service = CignaClaimsService(config_path="custom/config.json")
                        assert service.config_path == "custom/config.json"

    def test_init_config_file_not_found(self):
        """Test initialization when config file is not found."""
        with patch('builtins.open', side_effect=FileNotFoundError("File not found")):
            with patch.dict(os.environ, {'API_ENV': 'development'}):
                with patch('app.services.cigna_claims_service.SecretsManagerUtils'):
                    with patch('app.services.cigna_claims_service.RestClient'):
                        with pytest.raises(FileNotFoundError):
                            CignaClaimsService(config_path="nonexistent.json")

    def test_init_invalid_json_config(self):
        """Test initialization with invalid JSON config."""
        with patch('builtins.open', mock_open(read_data='invalid json')):
            with patch.dict(os.environ, {'API_ENV': 'development'}):
                with patch('app.services.cigna_claims_service.SecretsManagerUtils'):
                    with patch('app.services.cigna_claims_service.RestClient'):
                        with pytest.raises(json.JSONDecodeError):
                            CignaClaimsService(config_path="invalid.json")


class TestCignaClaimsServiceDataFetching:
    """Test cases for data fetching functionality."""

    @pytest.fixture
    def service_with_mocks(self):
        """Create service instance with mocked dependencies."""
        sample_config = {
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "QUALX_PaidClaims_{date}",
            "field_mappings": {},
            "transformations": {"date_fields": [], "decimal_fields": []}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch.dict(os.environ, {
                'API_ENV': 'development',
                'COREAPI_BASE_URL': 'http://test-api.com'
            }):
                with patch('app.services.cigna_claims_service.SecretsManagerUtils'):
                    with patch('app.services.cigna_claims_service.RestClient') as mock_rest:
                        service = CignaClaimsService()
                        yield service, mock_rest

    def test_fetch_claims_data_success(self, service_with_mocks):
        """Test fetching claims data successfully (no pagination)."""
        service, _ = service_with_mocks
        mock_response = {
            'data': [{'claim_id': '1'}, {'claim_id': '2'}],
            'pagination': {'total': 2}
        }
        service.rest_client.fetch_data = Mock(return_value=mock_response)

        result = service.fetch_claims_data(
            paid_date_from='2024-01-01',
            paid_date_to='2024-01-31'
        )

        assert len(result) == 2
        service.rest_client.fetch_data.assert_called_once()

        # Verify pagination parameters are removed
        call_args = service.rest_client.fetch_data.call_args
        params = call_args[1]['params']
        assert 'page' not in params
        assert 'limit' not in params

    def test_fetch_claims_data_empty_response(self, service_with_mocks):
        """Test fetching claims data with empty response."""
        service, _ = service_with_mocks
        mock_response = {'data': [], 'pagination': {'total': 0, 'pages': 0}}
        service.rest_client.fetch_data = Mock(return_value=mock_response)

        result = service.fetch_claims_data()

        assert result == []

    def test_fetch_claims_data_api_error(self, service_with_mocks):
        """Test handling API errors during data fetch."""
        service, _ = service_with_mocks
        service.rest_client.fetch_data = Mock(side_effect=Exception("API Error"))

        result = service.fetch_claims_data()

        assert result == []

    def test_fetch_claims_data_with_group_id(self, service_with_mocks):
        """Test fetching claims data with group_id filter."""
        service, _ = service_with_mocks
        mock_response = {
            'data': [{'claim_id': '1', 'group_id': 'GRP001'}],
            'pagination': {'total': 1, 'pages': 1, 'limit': 1000}
        }
        service.rest_client.fetch_data = Mock(return_value=mock_response)

        result = service.fetch_claims_data(group_id='GRP001')

        assert len(result) == 1
        call_args = service.rest_client.fetch_data.call_args
        assert call_args[1]['params']['group_id'] == 'GRP001'




class TestCignaClaimsServiceTransformations:
    """Test cases for data transformation functionality."""

    @pytest.fixture
    def service_with_config(self):
        """Create service with transformation config."""
        config = {
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "QUALX_PaidClaims_{date}",
            "field_mappings": {
                "Date Field": {"source": "date_field", "max_length": 8},
                "Amount Field": {"source": "amount_field", "max_length": 15},
                "Text Field": {"source": "text_field", "max_length": 10}
            },
            "transformations": {
                "date_fields": ["Date Field"],
                "decimal_fields": ["Amount Field"]
            }
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(config))):
            with patch.dict(os.environ, {'API_ENV': 'development'}):
                with patch('app.services.cigna_claims_service.SecretsManagerUtils'):
                    with patch('app.services.cigna_claims_service.RestClient'):
                        return CignaClaimsService()

    def test_transform_date_field_iso_format(self, service_with_config):
        """Test date transformation from ISO format."""
        result = service_with_config._transform_date_field("2024-11-15")
        assert result == "20241115"

    def test_transform_date_field_us_format(self, service_with_config):
        """Test date transformation from US format."""
        result = service_with_config._transform_date_field("11/15/2024")
        assert result == "20241115"

    def test_transform_date_field_already_formatted(self, service_with_config):
        """Test date transformation when already in YYYYMMDD format."""
        result = service_with_config._transform_date_field("20241115")
        assert result == "20241115"

    def test_transform_date_field_with_timestamp(self, service_with_config):
        """Test date transformation from datetime with timestamp."""
        result = service_with_config._transform_date_field("2024-11-15 10:30:00")
        assert result == "20241115"

    def test_transform_date_field_empty(self, service_with_config):
        """Test date transformation with empty value."""
        result = service_with_config._transform_date_field("")
        assert result == ""

    def test_transform_date_field_none(self, service_with_config):
        """Test date transformation with None value."""
        result = service_with_config._transform_date_field(None)
        assert result == ""

    def test_transform_date_field_datetime_object(self, service_with_config):
        """Test date transformation with datetime object."""
        date_obj = datetime(2024, 11, 15)
        result = service_with_config._transform_date_field(date_obj)
        assert result == "20241115"

    def test_transform_decimal_field_float(self, service_with_config):
        """Test decimal transformation with float value."""
        result = service_with_config._transform_decimal_field(150.50)
        assert result == "150.50"

    def test_transform_decimal_field_integer(self, service_with_config):
        """Test decimal transformation with integer value."""
        result = service_with_config._transform_decimal_field(100)
        assert result == "100.00"

    def test_transform_decimal_field_string(self, service_with_config):
        """Test decimal transformation with string value."""
        result = service_with_config._transform_decimal_field("75.25")
        assert result == "75.25"

    def test_transform_decimal_field_none(self, service_with_config):
        """Test decimal transformation with None value."""
        result = service_with_config._transform_decimal_field(None)
        assert result == "0.00"

    def test_transform_decimal_field_empty_string(self, service_with_config):
        """Test decimal transformation with empty string."""
        result = service_with_config._transform_decimal_field("")
        assert result == "0.00"

    def test_transform_decimal_field_invalid(self, service_with_config):
        """Test decimal transformation with invalid value."""
        result = service_with_config._transform_decimal_field("invalid")
        assert result == "0.00"

    def test_apply_transformations_date_field(self, service_with_config):
        """Test apply transformations for date field."""
        result = service_with_config._apply_transformations("Date Field", "2024-11-15")
        assert result == "20241115"

    def test_apply_transformations_decimal_field(self, service_with_config):
        """Test apply transformations for decimal field."""
        result = service_with_config._apply_transformations("Amount Field", 150.50)
        assert result == "150.50"

    def test_apply_transformations_text_field(self, service_with_config):
        """Test apply transformations for text field."""
        result = service_with_config._apply_transformations("Text Field", "  test  ")
        assert result == "test"

    def test_apply_transformations_truncation(self, service_with_config):
        """Test field truncation when exceeding max length."""
        result = service_with_config._apply_transformations("Text Field", "This is a very long text")
        assert len(result) == 10

    def test_apply_transformations_none_value(self, service_with_config):
        """Test apply transformations with None value."""
        result = service_with_config._apply_transformations("Text Field", None)
        assert result == ""


class TestCignaClaimsServiceDataMapping:
    """Test cases for data mapping functionality."""

    @pytest.fixture
    def service_with_mappings(self):
        """Create service with field mappings."""
        config = {
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "QUALX_PaidClaims_{date}",
            "field_mappings": {
                "Claim Number": {"source": "claim_id", "required": True, "max_length": 50},
                "Patient Name": {"source": "patient_name", "required": True, "max_length": 100},
                "Amount": {"source": "amount", "required": True, "max_length": 15, "default": "0.00"},
                "Optional Field": {"source": "optional", "required": False, "default": "N/A"}
            },
            "transformations": {"date_fields": [], "decimal_fields": ["Amount"]}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(config))):
            with patch.dict(os.environ, {'API_ENV': 'development'}):
                with patch('app.services.cigna_claims_service.SecretsManagerUtils'):
                    with patch('app.services.cigna_claims_service.RestClient'):
                        return CignaClaimsService()

    def test_map_claim_data_complete(self, service_with_mappings):
        """Test mapping complete claim data."""
        claim = {
            "claim_id": "CLM001",
            "patient_name": "John Doe",
            "amount": 150.00,
            "optional": "Some Value"
        }
        result = service_with_mappings._map_claim_data(claim)

        assert result["Claim Number"] == "CLM001"
        assert result["Patient Name"] == "John Doe"
        assert result["Amount"] == "150.00"
        assert result["Optional Field"] == "Some Value"

    def test_map_claim_data_with_defaults(self, service_with_mappings):
        """Test mapping claim data with default values."""
        claim = {"claim_id": "CLM001", "patient_name": "John Doe"}
        result = service_with_mappings._map_claim_data(claim)

        assert result["Amount"] == "0.00"
        assert result["Optional Field"] == "N/A"

    def test_validate_required_fields_success(self, service_with_mappings):
        """Test validation passes with all required fields."""
        mapped_data = {
            "Claim Number": "CLM001",
            "Patient Name": "John Doe",
            "Amount": "150.00",
            "Optional Field": ""
        }
        result = service_with_mappings._validate_required_fields(mapped_data, "CLM001")
        assert result is True

    def test_validate_required_fields_missing(self, service_with_mappings):
        """Test validation fails with missing required fields."""
        mapped_data = {
            "Claim Number": "",
            "Patient Name": "John Doe",
            "Amount": "150.00",
            "Optional Field": ""
        }
        result = service_with_mappings._validate_required_fields(mapped_data, "CLM001")
        assert result is False


class TestCignaClaimsServiceFileGeneration:
    """Test cases for file generation functionality."""

    @pytest.fixture
    def service_for_file_gen(self):
        """Create service for file generation tests."""
        config = {
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "QUALX_PaidClaims_{date}",
            "field_mappings": {
                "Claim ID": {"source": "claim_id", "required": True, "max_length": 50},
                "Amount": {"source": "amount", "required": True, "max_length": 15}
            },
            "transformations": {"date_fields": [], "decimal_fields": ["Amount"]}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(config))):
            with patch.dict(os.environ, {'API_ENV': 'development'}):
                with patch('app.services.cigna_claims_service.SecretsManagerUtils'):
                    with patch('app.services.cigna_claims_service.RestClient'):
                        return CignaClaimsService()

    def test_generate_filename_with_date(self, service_for_file_gen):
        """Test filename generation with specific date."""
        result = service_for_file_gen._generate_filename("20241115")
        assert result == "QUALX_PaidClaims_20241115.txt"

    def test_generate_filename_default_date(self, service_for_file_gen):
        """Test filename generation with default date."""
        result = service_for_file_gen._generate_filename()
        today = datetime.now().strftime("%Y%m%d")
        assert result == f"QUALX_PaidClaims_{today}.txt"

    def test_generate_pipe_delimited_file(self, service_for_file_gen):
        """Test pipe-delimited file generation."""
        claims_data = [
            {"claim_id": "CLM001", "amount": 100.00},
            {"claim_id": "CLM002", "amount": 200.50}
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = os.path.join(temp_dir, "test_output.txt")
            result = service_for_file_gen.generate_pipe_delimited_file(claims_data, output_path)

            assert result == output_path
            assert os.path.exists(output_path)

            with open(output_path, 'r') as f:
                lines = f.readlines()

            assert len(lines) == 3  # Header + 2 data rows
            assert "Claim ID|Amount" in lines[0]
            assert "CLM001|100.00" in lines[1]
            assert "CLM002|200.50" in lines[2]

    def test_generate_pipe_delimited_file_skips_invalid(self, service_for_file_gen):
        """Test that invalid claims are skipped during file generation."""
        claims_data = [
            {"claim_id": "CLM001", "amount": 100.00},
            {"claim_id": "", "amount": 200.50},  # Invalid - missing required field
            {"claim_id": "CLM003", "amount": 300.00}
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = os.path.join(temp_dir, "test_output.txt")
            service_for_file_gen.generate_pipe_delimited_file(claims_data, output_path)

            with open(output_path, 'r') as f:
                lines = f.readlines()

            # Header + 2 valid data rows (CLM002 skipped)
            assert len(lines) == 3


class TestCignaClaimsServiceUpload:
    """Test cases for upload functionality."""

    @pytest.fixture
    def service_for_upload(self):
        """Create service for upload tests."""
        config = {
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "QUALX_PaidClaims_{date}",
            "field_mappings": {},
            "transformations": {"date_fields": [], "decimal_fields": []}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(config))):
            with patch.dict(os.environ, {
                'API_ENV': 'development',
                'S3_BUCKET': 'test-bucket'
            }):
                with patch('app.services.cigna_claims_service.SecretsManagerUtils'):
                    with patch('app.services.cigna_claims_service.RestClient'):
                        return CignaClaimsService()

    @patch('app.services.cigna_claims_service.S3Utils')
    def test_upload_to_s3_success(self, mock_s3_utils, service_for_upload):
        """Test successful S3 upload."""
        mock_s3_instance = Mock()
        mock_s3_instance.upload_file_with_metadata.return_value = "s3://test-bucket/cigna/claims/test.txt"
        mock_s3_utils.return_value = mock_s3_instance

        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("test content")
            temp_path = f.name

        try:
            result = service_for_upload._upload_to_s3(temp_path, "test.txt")
            assert result is True
            mock_s3_instance.upload_file_with_metadata.assert_called_once()
        finally:
            os.unlink(temp_path)

    def test_upload_to_s3_no_bucket(self, service_for_upload):
        """Test S3 upload when bucket is not configured."""
        service_for_upload.s3_bucket = None
        result = service_for_upload._upload_to_s3("/path/to/file.txt", "file.txt")
        assert result is False

    @patch('app.services.cigna_claims_service.S3Utils')
    def test_upload_to_s3_error(self, mock_s3_utils, service_for_upload):
        """Test S3 upload error handling."""
        mock_s3_utils.side_effect = Exception("S3 Error")

        result = service_for_upload._upload_to_s3("/path/to/file.txt", "file.txt")
        assert result is False

    @patch('app.services.cigna_claims_service.get_vendor_sftp_config')
    @patch('app.services.cigna_claims_service.create_sftp_client_from_vendor_config')
    def test_initialize_sftp_client_success(self, mock_create_sftp, mock_get_config, service_for_upload):
        """Test successful SFTP client initialization."""
        mock_get_config.return_value = {
            'secret_name': 'cigna-sftp-secret',
            'secret_keys': {
                'host': 'host',
                'username': 'username',
                'password': 'password',
                'private_key': ''
            },
            'sftp_settings': {'remote_directory': '/In/PaidClaims'}
        }
        service_for_upload.secrets_manager.get_secret = Mock(return_value={
            'host': 'sftp.cigna.com',
            'username': 'user',
            'password': 'pass'
        })
        mock_create_sftp.return_value = Mock()

        service_for_upload._initialize_sftp_client()

        assert service_for_upload.sftp_client is not None
        mock_create_sftp.assert_called_once()

    @patch('app.services.cigna_claims_service.get_vendor_sftp_config')
    def test_initialize_sftp_client_no_config(self, mock_get_config, service_for_upload):
        """Test SFTP initialization when config is not found."""
        mock_get_config.return_value = None

        with pytest.raises(ValueError, match="Cigna vendor configuration not found"):
            service_for_upload._initialize_sftp_client()

    @patch('app.services.cigna_claims_service.get_vendor_sftp_config')
    def test_upload_to_sftp_success(self, mock_get_config, service_for_upload):
        """Test successful SFTP upload."""
        mock_get_config.return_value = {
            'secret_name': 'cigna-sftp-secret',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'remote_directory': '/In/PaidClaims'}
        }

        mock_sftp_client = MagicMock()
        mock_sftp_client.upload_file.return_value = True
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        service_for_upload.sftp_client = mock_sftp_client

        result = service_for_upload.upload_to_sftp("/path/to/file.txt", "file.txt")

        assert result is True

    @patch('app.services.cigna_claims_service.get_vendor_sftp_config')
    def test_upload_to_sftp_failure(self, mock_get_config, service_for_upload):
        """Test SFTP upload failure."""
        mock_get_config.return_value = {
            'secret_name': 'cigna-sftp-secret',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'remote_directory': '/In/PaidClaims'}
        }

        mock_sftp_client = MagicMock()
        mock_sftp_client.upload_file.return_value = False
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        service_for_upload.sftp_client = mock_sftp_client

        result = service_for_upload.upload_to_sftp("/path/to/file.txt", "file.txt")

        assert result is False


class TestCignaClaimsServiceProcessing:
    """Test cases for the main processing workflow."""

    @pytest.fixture
    def service_for_processing(self):
        """Create service for processing tests."""
        config = {
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "QUALX_PaidClaims_{date}",
            "field_mappings": {
                "Claim ID": {"source": "claim_id", "required": True, "max_length": 50}
            },
            "transformations": {"date_fields": [], "decimal_fields": []}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(config))):
            with patch.dict(os.environ, {
                'API_ENV': 'local',
                'COREAPI_BASE_URL': 'http://test-api.com'
            }):
                with patch('app.services.cigna_claims_service.SecretsManagerUtils'):
                    with patch('app.services.cigna_claims_service.RestClient'):
                        return CignaClaimsService()

    def test_process_claims_file_no_data(self, service_for_processing):
        """Test processing when no claims data is found."""
        service_for_processing.fetch_claims_data = Mock(return_value=[])

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service_for_processing.process_claims_file(output_dir=temp_dir)

        assert result is True

    def test_process_claims_file_local_mode(self, service_for_processing):
        """Test processing in local mode (no uploads)."""
        service_for_processing.fetch_claims_data = Mock(return_value=[
            {"claim_id": "CLM001"}
        ])

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service_for_processing.process_claims_file(output_dir=temp_dir)

        assert result is True

    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_process_claims_file_production_mode(self, service_for_processing):
        """Test processing in production mode with uploads."""
        service_for_processing.api_env = 'production'
        service_for_processing.fetch_claims_data = Mock(return_value=[
            {"claim_id": "CLM001"}
        ])
        service_for_processing._upload_to_s3 = Mock(return_value=True)
        service_for_processing.upload_to_sftp = Mock(return_value=True)

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service_for_processing.process_claims_file(output_dir=temp_dir)

        assert result is True
        service_for_processing._upload_to_s3.assert_called_once()
        service_for_processing.upload_to_sftp.assert_called_once()

    def test_process_claims_file_error_handling(self, service_for_processing):
        """Test error handling during processing."""
        service_for_processing.fetch_claims_data = Mock(side_effect=Exception("Processing error"))

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service_for_processing.process_claims_file(output_dir=temp_dir)

        assert result is False


class TestRunCignaClaimsJob:
    """Test cases for run_cigna_claims_job function."""

    @patch('app.services.cigna_claims_service.CignaClaimsService')
    def test_run_cigna_claims_job_success(self, mock_service_class):
        """Test successful job execution."""
        mock_service_instance = Mock()
        mock_service_instance.process_claims_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        result = run_cigna_claims_job(
            paid_date_from='2024-01-01',
            paid_date_to='2024-01-31',
            group_id='GRP001'
        )

        assert result is True
        mock_service_instance.process_claims_file.assert_called_once_with(
            paid_date_from='2024-01-01',
            paid_date_to='2024-01-31',
            group_id='GRP001',
            api_params=None
        )

    @patch('app.services.cigna_claims_service.CignaClaimsService')
    def test_run_cigna_claims_job_failure(self, mock_service_class):
        """Test job execution failure."""
        mock_service_instance = Mock()
        mock_service_instance.process_claims_file.return_value = False
        mock_service_class.return_value = mock_service_instance

        result = run_cigna_claims_job()

        assert result is False

    @patch('app.services.cigna_claims_service.CignaClaimsService')
    def test_run_cigna_claims_job_default_params(self, mock_service_class):
        """Test job execution with default parameters."""
        mock_service_instance = Mock()
        mock_service_instance.process_claims_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        result = run_cigna_claims_job()

        assert result is True
        mock_service_instance.process_claims_file.assert_called_once_with(
            paid_date_from=None,
            paid_date_to=None,
            group_id=None,
            api_params=None
        )


class TestIntegration:
    """Integration tests for CignaClaimsService."""

    def test_module_imports(self):
        """Test that all required imports work correctly."""
        try:
            from app.services.cigna_claims_service import (
                CignaClaimsService,
                run_cigna_claims_job
            )
            assert callable(CignaClaimsService)
            assert callable(run_cigna_claims_job)
        except ImportError as e:
            pytest.fail(f"Import error: {e}")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--cov=app.services.cigna_claims_service', '--cov-report=term-missing'])

