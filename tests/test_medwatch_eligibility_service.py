"""
Test suite for MedWatch Eligibility Service.

This module contains comprehensive tests for the MedWatch eligibility service,
covering data fetching, transformation, file generation, and upload operations.
"""

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch, mock_open, MagicMock, call
import pytest

from app.services.medwatch_eligibility_service import MedWatchEligibilityService


class TestMedWatchEligibilityServiceInitialization:
    """Test cases for service initialization."""

    @pytest.fixture
    def sample_layout_config(self):
        """Sample layout configuration for testing."""
        return {
            "fileFormat": "pipe_delimited",
            "delimiter": "|",
            "hasHeader": True,
            "hasTrailer": False,
            "fileNameTemplate": "Qualexa_Eligibility_{date}",
            "field_mappings": {
                "GroupID": {
                    "source": "GroupID",
                    "required": True,
                    "max_length": 20,
                    "field_type": "Alpha"
                },
                "MemberId": {
                    "source": "MemberId",
                    "required": True,
                    "max_length": 20,
                    "field_type": "Alpha"
                },
                "FirstName": {
                    "source": "FirstName",
                    "required": True,
                    "max_length": 50,
                    "field_type": "Alpha"
                },
                "LastName": {
                    "source": "LastName",
                    "required": True,
                    "max_length": 50,
                    "field_type": "Alpha"
                },
                "DateOfBirth": {
                    "source": "DateOfBirth",
                    "required": True,
                    "max_length": 8,
                    "field_type": "Date"
                }
            },
            "transformations": {
                "date_fields": ["DateOfBirth"],
                "phone_fields": ["PhoneNumber"],
                "boolean_fields": ["IsActive"]
            }
        }

    @patch('app.services.medwatch_eligibility_service.SecretsManagerUtils')
    @patch('app.services.medwatch_eligibility_service.RestClient')
    def test_initialization_with_default_config_path(self, mock_rest_client, mock_secrets, sample_layout_config):
        """Test service initialization with default config path."""
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_layout_config))):
            with patch.dict(os.environ, {'API_ENV': 'development', 'COREAPI_BASE_URL': 'http://test-api.com'}):
                service = MedWatchEligibilityService()

                assert service.layout_config == sample_layout_config
                assert service.api_env == 'development'
                assert service.core_api_base_url == 'http://test-api.com'
                mock_rest_client.assert_called_once_with(base_url='http://test-api.com')

    @patch('app.services.medwatch_eligibility_service.SecretsManagerUtils')
    @patch('app.services.medwatch_eligibility_service.RestClient')
    def test_initialization_with_custom_config_path(self, mock_rest_client, mock_secrets, sample_layout_config):
        """Test service initialization with custom config path."""
        custom_path = '/custom/path/config.json'
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_layout_config))):
            with patch.dict(os.environ, {'API_ENV': 'production'}):
                service = MedWatchEligibilityService(config_path=custom_path)

                assert service.config_path == custom_path
                assert service.api_env == 'production'

    @patch('app.services.medwatch_eligibility_service.SecretsManagerUtils')
    @patch('app.services.medwatch_eligibility_service.RestClient')
    def test_initialization_config_file_not_found(self, mock_rest_client, mock_secrets):
        """Test initialization when config file is not found."""
        with patch('builtins.open', side_effect=FileNotFoundError("Config not found")):
            with patch.dict(os.environ, {'API_ENV': 'development'}):
                with pytest.raises(FileNotFoundError):
                    MedWatchEligibilityService()

    @patch('app.services.medwatch_eligibility_service.SecretsManagerUtils')
    @patch('app.services.medwatch_eligibility_service.RestClient')
    def test_initialization_invalid_json_config(self, mock_rest_client, mock_secrets):
        """Test initialization with invalid JSON in config file."""
        with patch('builtins.open', mock_open(read_data='invalid json {')):
            with patch.dict(os.environ, {'API_ENV': 'development'}):
                with pytest.raises(json.JSONDecodeError):
                    MedWatchEligibilityService()

    @patch('app.services.medwatch_eligibility_service.SecretsManagerUtils')
    @patch('app.services.medwatch_eligibility_service.RestClient')
    def test_initialization_environment_variables(self, mock_rest_client, mock_secrets, sample_layout_config):
        """Test that environment variables are correctly loaded."""
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_layout_config))):
            with patch.dict(os.environ, {
                'API_ENV': 'staging',
                'COREAPI_BASE_URL': 'http://staging-api.com',
                'S3_BUCKET': 'staging-bucket'
            }):
                service = MedWatchEligibilityService()

                assert service.api_env == 'staging'
                assert service.core_api_base_url == 'http://staging-api.com'
                assert service.s3_bucket == 'staging-bucket'

    @patch('app.services.medwatch_eligibility_service.SecretsManagerUtils')
    @patch('app.services.medwatch_eligibility_service.RestClient')
    def test_initialization_default_environment_values(self, mock_rest_client, mock_secrets, sample_layout_config):
        """Test default values when environment variables are not set."""
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_layout_config))):
            env_without_vars = {k: v for k, v in os.environ.items()
                               if k not in ['API_ENV', 'COREAPI_BASE_URL', 'S3_BUCKET']}
            with patch.dict(os.environ, env_without_vars, clear=True):
                service = MedWatchEligibilityService()

                assert service.api_env == 'production'
                assert service.core_api_base_url == 'http://localhost:3000'
                assert service.s3_bucket is None


class TestMedWatchEligibilityServiceFetchParams:
    """Test cases for fetch parameter initialization."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {
            "field_mappings": {},
            "transformations": {}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient'):
                    with patch.dict(os.environ, {'API_ENV': 'development'}):
                        return MedWatchEligibilityService()

    def test_initialize_fetch_params_with_none(self, service):
        """Test parameter initialization when params is None."""
        result = service._initialize_fetch_params('TEST_GROUP', None)

        assert result['group_id'] == 'TEST_GROUP'
        assert 'date_from' in result
        assert 'date_to' in result
        assert result['limit'] == 1000

    def test_initialize_fetch_params_with_existing_params(self, service):
        """Test parameter initialization with existing params."""
        params = {'custom_param': 'value'}
        result = service._initialize_fetch_params('TEST_GROUP', params)

        assert result['group_id'] == 'TEST_GROUP'
        assert result['custom_param'] == 'value'
        assert 'date_from' in result
        assert 'date_to' in result

    def test_initialize_fetch_params_preserves_dates(self, service):
        """Test that existing date parameters are preserved."""
        params = {
            'date_from': '2024-01-01',
            'date_to': '2024-12-31'
        }
        result = service._initialize_fetch_params('TEST_GROUP', params)

        assert result['date_from'] == '2024-01-01'
        assert result['date_to'] == '2024-12-31'

    def test_initialize_fetch_params_default_dates(self, service):
        """Test that default dates are set to system date."""
        result = service._initialize_fetch_params('TEST_GROUP', {})

        today = datetime.now().strftime("%Y-%m-%d")
        assert result['date_from'] == today
        assert result['date_to'] == today

    def test_initialize_fetch_params_custom_limit(self, service):
        """Test that custom limit is preserved."""
        params = {'limit': 500}
        result = service._initialize_fetch_params('TEST_GROUP', params)

        assert result['limit'] == 500


class TestMedWatchEligibilityServicePagination:
    """Test cases for pagination logic."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {"field_mappings": {}, "transformations": {}}
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient'):
                    with patch.dict(os.environ, {'API_ENV': 'development'}):
                        return MedWatchEligibilityService()

    def test_should_stop_pagination_safety_limit(self, service):
        """Test pagination stops at safety limit of 1000 pages."""
        result = service._should_stop_pagination(1001, None, [{'id': 1}], 100)
        assert result is True

    def test_should_stop_pagination_last_page(self, service):
        """Test pagination stops when reaching last page."""
        result = service._should_stop_pagination(5, 5, [{'id': 1}], 100)
        assert result is True

    def test_should_stop_pagination_partial_page(self, service):
        """Test pagination stops when page has fewer records than limit."""
        result = service._should_stop_pagination(3, None, [{'id': 1}, {'id': 2}], 100)
        assert result is True

    def test_should_stop_pagination_continue(self, service):
        """Test pagination continues when conditions not met."""
        members = [{'id': i} for i in range(100)]
        result = service._should_stop_pagination(3, 10, members, 100)
        assert result is False

    def test_should_stop_pagination_exact_limit(self, service):
        """Test pagination continues when page has exact limit."""
        members = [{'id': i} for i in range(100)]
        result = service._should_stop_pagination(3, None, members, 100)
        assert result is False





class TestMedWatchEligibilityServiceDataTransformations:
    """Test cases for data transformation methods."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {
            "field_mappings": {
                "DateOfBirth": {"source": "dob", "max_length": 8},
                "PhoneNumber": {"source": "phone", "max_length": 15},
                "IsActive": {"source": "active", "max_length": 1},
                "FirstName": {"source": "first_name", "max_length": 50}
            },
            "transformations": {
                "date_fields": ["DateOfBirth"],
                "phone_fields": ["PhoneNumber"],
                "boolean_fields": ["IsActive"]
            }
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient'):
                    with patch.dict(os.environ, {'API_ENV': 'development'}):
                        return MedWatchEligibilityService()

    def test_transform_date_field_iso_format(self, service):
        """Test date transformation from ISO format."""
        result = service._transform_date_field("2024-01-15")
        assert result == "20240115"

    def test_transform_date_field_us_format(self, service):
        """Test date transformation from US format."""
        result = service._transform_date_field("01/15/2024")
        assert result == "20240115"

    def test_transform_date_field_already_formatted(self, service):
        """Test date transformation when already in YYYYMMDD format."""
        result = service._transform_date_field("20240115")
        assert result == "20240115"

    def test_transform_date_field_with_timestamp(self, service):
        """Test date transformation with timestamp."""
        result = service._transform_date_field("2024-01-15 10:30:00")
        assert result == "20240115"

    def test_transform_date_field_empty_value(self, service):
        """Test date transformation with empty value."""
        assert service._transform_date_field("") == ""
        assert service._transform_date_field(None) == ""

    def test_transform_date_field_invalid_format(self, service):
        """Test date transformation with invalid format."""
        result = service._transform_date_field("invalid-date")
        assert result == ""

    def test_transform_phone_field_valid(self, service):
        """Test phone transformation with valid number."""
        result = service._transform_phone_field("555-123-4567")
        assert result == "555-123-4567"

    def test_transform_phone_field_with_extension(self, service):
        """Test phone transformation with extension."""
        result = service._transform_phone_field("555-123-4567 ext 123")
        assert result == "555-123-4567 ext 123"

    def test_transform_phone_field_empty(self, service):
        """Test phone transformation with empty value."""
        assert service._transform_phone_field("") == ""
        assert service._transform_phone_field(None) == ""

    def test_transform_boolean_field_true_values(self, service):
        """Test boolean transformation with various true values."""
        assert service._transform_boolean_field(True) == "1"
        assert service._transform_boolean_field(1) == "1"
        assert service._transform_boolean_field("true") == "1"
        assert service._transform_boolean_field("yes") == "1"
        assert service._transform_boolean_field("Y") == "1"

    def test_transform_boolean_field_false_values(self, service):
        """Test boolean transformation with various false values."""
        assert service._transform_boolean_field(False) == "0"
        assert service._transform_boolean_field(0) == "0"
        assert service._transform_boolean_field("false") == "0"
        assert service._transform_boolean_field("no") == "0"
        assert service._transform_boolean_field("N") == "0"

    def test_transform_boolean_field_empty_values(self, service):
        """Test boolean transformation with empty values."""
        assert service._transform_boolean_field(None) == ""
        assert service._transform_boolean_field("") == ""

    def test_transform_boolean_field_invalid_values(self, service):
        """Test boolean transformation with invalid values."""
        assert service._transform_boolean_field("invalid") == ""
        assert service._transform_boolean_field(5) == ""

    def test_apply_transformations_date_field(self, service):
        """Test applying transformations to date field."""
        data = {"dob": "2024-01-15"}
        result = service._apply_transformations(data, "DateOfBirth", "2024-01-15")
        assert result == "20240115"

    def test_apply_transformations_phone_field(self, service):
        """Test applying transformations to phone field."""
        data = {"phone": "555-123-4567"}
        result = service._apply_transformations(data, "PhoneNumber", "555-123-4567")
        assert result == "555-123-4567"

    def test_apply_transformations_boolean_field(self, service):
        """Test applying transformations to boolean field."""
        data = {"active": True}
        result = service._apply_transformations(data, "IsActive", True)
        assert result == "1"

    def test_apply_transformations_default_string(self, service):
        """Test applying transformations to regular string field."""
        data = {"name": "John Doe"}
        result = service._apply_transformations(data, "Name", "John Doe")
        assert result == "John Doe"

    def test_apply_transformations_null_value(self, service):
        """Test applying transformations to null value."""
        data = {"field": None}
        result = service._apply_transformations(data, "Field", None)
        assert result == ""

    def test_apply_transformations_truncate_long_value(self, service):
        """Test that long values are truncated to max_length."""
        # The service loads the actual medwatch_layout.json which has FirstName max_length of 50
        data = {"first_name": "A" * 100}
        long_value = "A" * 100
        result = service._apply_transformations(data, "FirstName", long_value)
        # The actual max_length from medwatch_layout.json is 50
        assert len(result) <= 50  # Should be truncated to max_length




class TestMedWatchEligibilityServiceDataMapping:
    """Test cases for data mapping functionality."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {
            "field_mappings": {
                "MemberId": {
                    "source": "member_id",
                    "required": True,
                    "max_length": 20
                },
                "FirstName": {
                    "source": "first_name",
                    "required": True,
                    "max_length": 50
                },
                "MiddleName": {
                    "source": "middle_name",
                    "required": False,
                    "default": "",
                    "max_length": 50
                },
                "DateOfBirth": {
                    "source": "dob",
                    "required": True,
                    "max_length": 8
                }
            },
            "transformations": {
                "date_fields": ["DateOfBirth"]
            }
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient'):
                    with patch.dict(os.environ, {'API_ENV': 'development'}):
                        return MedWatchEligibilityService()

    def test_map_member_data_complete(self, service):
        """Test mapping complete member data."""
        member_data = {
            "member_id": "12345",
            "first_name": "John",
            "middle_name": "M",
            "dob": "2024-01-15"
        }
        result = service._map_member_data(member_data)

        assert result["MemberId"] == "12345"
        assert result["FirstName"] == "John"
        assert result["MiddleName"] == "M"
        assert result["DateOfBirth"] == "20240115"

    def test_map_member_data_with_defaults(self, service):
        """Test mapping with default values for missing fields."""
        member_data = {
            "member_id": "12345",
            "first_name": "John",
            "dob": "2024-01-15"
        }
        result = service._map_member_data(member_data)

        assert result["MiddleName"] == ""

    def test_map_member_data_empty_values(self, service):
        """Test mapping with empty string values."""
        member_data = {
            "member_id": "12345",
            "first_name": "John",
            "middle_name": "",
            "dob": "2024-01-15"
        }
        result = service._map_member_data(member_data)

        assert result["MiddleName"] == ""


class TestMedWatchEligibilityServiceValidation:
    """Test cases for field validation."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {
            "field_mappings": {
                "MemberId": {
                    "source": "member_id",
                    "required": True
                },
                "FirstName": {
                    "source": "first_name",
                    "required": True
                },
                "MiddleName": {
                    "source": "middle_name",
                    "required": False
                },
                "IsActive": {
                    "source": "active",
                    "required": False
                }
            },
            "transformations": {}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient'):
                    with patch.dict(os.environ, {'API_ENV': 'development'}):
                        return MedWatchEligibilityService()

    def test_validate_required_fields_all_present(self, service):
        """Test validation when all required fields are present."""
        mapped_data = {
            "MemberId": "12345",
            "FirstName": "John",
            "MiddleName": ""
        }
        result = service._validate_required_fields(mapped_data, "12345")
        assert result is True

    def test_validate_required_fields_missing_field(self, service):
        """Test validation when required field is missing."""
        mapped_data = {
            "MemberId": "12345",
            "MiddleName": ""
        }
        result = service._validate_required_fields(mapped_data, "12345")
        assert result is False

    def test_validate_required_fields_empty_string(self, service):
        """Test validation when required field is empty string."""
        mapped_data = {
            "MemberId": "",
            "FirstName": "John"
        }
        result = service._validate_required_fields(mapped_data, "12345")
        assert result is False

    def test_validate_required_fields_zero_is_valid(self, service):
        """Test that zero is considered a valid value."""
        mapped_data = {
            "MemberId": "12345",
            "FirstName": "John",
            "IsActive": "0"
        }
        result = service._validate_required_fields(mapped_data, "12345")
        assert result is True

    def test_get_required_fields(self, service):
        """Test getting list of required fields."""
        required_fields = service.get_required_fields()

        assert len(required_fields) == 2
        field_names = [f['output_field'] for f in required_fields]
        assert 'MemberId' in field_names
        assert 'FirstName' in field_names




class TestMedWatchEligibilityServiceFileGeneration:
    """Test cases for file generation functionality."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {
            "fileFormat": "pipe_delimited",
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "Qualexa_Eligibility_{date}",
            "field_mappings": {
                "MemberId": {"source": "member_id", "required": True},
                "FirstName": {"source": "first_name", "required": True},
                "LastName": {"source": "last_name", "required": True}
            },
            "transformations": {}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient'):
                    with patch.dict(os.environ, {'API_ENV': 'development'}):
                        return MedWatchEligibilityService()

    def test_generate_filename_production(self, service):
        """Test filename generation for production environment."""
        service.api_env = 'production'
        filename = service._generate_filename()

        assert filename.startswith('Qualexa_Eligibility_')
        assert filename.endswith('.txt')
        assert len(filename) > 20

    def test_generate_filename_development(self, service):
        """Test filename generation for development environment."""
        service.api_env = 'development'
        filename = service._generate_filename('20251119')

        assert filename.startswith('Qualexa_Eligibility_')
        assert '20251119' in filename
        assert filename.endswith('.txt')

    def test_generate_filename_local(self, service):
        """Test filename generation for local environment."""
        service.api_env = 'local'
        filename = service._generate_filename('20251119')

        assert filename.startswith('Qualexa_Eligibility_')
        assert '20251119' in filename
        assert filename.endswith('.txt')

    def test_generate_pipe_delimited_file_with_data(self, service):
        """Test generating pipe-delimited file with member data."""
        member_data = [
            {"member_id": "12345", "first_name": "John", "last_name": "Doe"},
            {"member_id": "67890", "first_name": "Jane", "last_name": "Smith"}
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "test_output.txt"

            result = service.generate_pipe_delimited_file(member_data, str(output_path))

            assert result == str(output_path)
            assert output_path.exists()

            with open(output_path, 'r', encoding='utf-8') as file:
                lines = file.readlines()
                assert len(lines) == 3  # Header + 2 data rows
                assert 'MemberId|FirstName|LastName' in lines[0]

    def test_generate_pipe_delimited_file_empty_data(self, service):
        """Test generating file with empty data list."""
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "test_output.txt"

            result = service.generate_pipe_delimited_file([], str(output_path))

            assert result == str(output_path)
            assert output_path.exists()

            with open(output_path, 'r', encoding='utf-8') as file:
                lines = file.readlines()
                assert len(lines) == 1  # Only header

    def test_generate_pipe_delimited_file_invalid_path(self, service):
        """Test generating file with invalid output path."""
        member_data = [{"member_id": "12345", "first_name": "John", "last_name": "Doe"}]

        with pytest.raises(Exception):
            service.generate_pipe_delimited_file(member_data, "/invalid/path/file.txt")


class TestMedWatchEligibilityServiceS3Upload:
    """Test cases for S3 upload functionality."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {"field_mappings": {}, "transformations": {}}
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient'):
                    with patch.dict(os.environ, {
                        'API_ENV': 'production',
                        'S3_BUCKET': 'test-bucket'
                    }):
                        return MedWatchEligibilityService()

    @patch('app.services.medwatch_eligibility_service.S3Utils')
    def test_upload_to_s3_success(self, mock_s3_utils, service):
        """Test successful S3 upload."""
        mock_s3_instance = Mock()
        mock_s3_utils.return_value = mock_s3_instance
        mock_s3_instance.upload_file_with_metadata.return_value = 's3://test-bucket/medwatch/eligibility/test_file.txt'

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.txt') as temp_file:
            temp_file.write("test content")
            temp_file_path = temp_file.name

        try:
            result = service._upload_to_s3(temp_file_path, 'test_file.txt')

            assert result is True
            mock_s3_instance.upload_file_with_metadata.assert_called_once()
        finally:
            Path(temp_file_path).unlink(missing_ok=True)

    @patch('app.services.medwatch_eligibility_service.S3Utils')
    def test_upload_to_s3_failure(self, mock_s3_utils, service):
        """Test S3 upload failure."""
        mock_s3_instance = Mock()
        mock_s3_utils.return_value = mock_s3_instance
        mock_s3_instance.upload_file_with_metadata.side_effect = Exception("Upload failed")

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.txt') as temp_file:
            temp_file.write("test content")
            temp_file_path = temp_file.name

        try:
            result = service._upload_to_s3(temp_file_path, 'test_file.txt')

            assert result is False
        finally:
            Path(temp_file_path).unlink(missing_ok=True)

    @patch('app.services.medwatch_eligibility_service.S3Utils')
    def test_upload_to_s3_file_not_found(self, mock_s3_utils, service):
        """Test S3 upload with non-existent file."""
        mock_s3_instance = Mock()
        mock_s3_utils.return_value = mock_s3_instance
        mock_s3_instance.upload_file_with_metadata.side_effect = Exception("File not found")

        result = service._upload_to_s3('/non/existent/file.txt', 'test_file.txt')

        assert result is False




class TestMedWatchEligibilityServiceSFTPUpload:
    """Test cases for SFTP upload functionality."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {"field_mappings": {}, "transformations": {}}
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient'):
                    with patch.dict(os.environ, {'API_ENV': 'production'}):
                        return MedWatchEligibilityService()

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.medwatch_eligibility_service.create_sftp_client_from_vendor_config')
    def test_initialize_sftp_client_success(self, mock_create_client, mock_get_config, service):
        """Test successful SFTP client initialization."""
        mock_config = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'port': 22}
        }
        mock_get_config.return_value = mock_config
        mock_sftp_client = Mock()
        mock_create_client.return_value = mock_sftp_client
        service.secrets_manager.get_secret.return_value = {
            'host': 'sftp.example.com',
            'username': 'testuser',
            'password': 'testpass'
        }

        service._initialize_sftp_client()

        assert service.sftp_client == mock_sftp_client
        mock_get_config.assert_called_once_with('medwatch')

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    def test_initialize_sftp_client_config_not_found(self, mock_get_config, service):
        """Test SFTP client initialization when config not found."""
        mock_get_config.return_value = None

        with pytest.raises(ValueError):
            service._initialize_sftp_client()

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.medwatch_eligibility_service.create_sftp_client_from_vendor_config')
    def test_initialize_sftp_client_exception(self, mock_create_client, mock_get_config, service):
        """Test SFTP client initialization with exception."""
        mock_config = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'port': 22}
        }
        mock_get_config.return_value = mock_config
        mock_create_client.side_effect = Exception("Connection failed")
        service.secrets_manager.get_secret.return_value = {
            'host': 'sftp.example.com',
            'username': 'testuser',
            'password': 'testpass'
        }

        with pytest.raises(Exception):
            service._initialize_sftp_client()

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    def test_upload_to_sftp_success(self, mock_get_config, service):
        """Test successful SFTP upload."""
        mock_sftp_client = Mock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        mock_sftp_client.upload_file.return_value = True
        service.sftp_client = mock_sftp_client

        mock_config = {
            'sftp_settings': {
                'remote_directory': '/test/',
                'remote_directory_prod': '/prod/'
            }
        }
        mock_get_config.return_value = mock_config

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.txt') as temp_file:
            temp_file.write("test content")
            temp_file_path = temp_file.name

        try:
            result = service.upload_to_sftp(temp_file_path, 'test_file.txt')

            assert result is True
            mock_sftp_client.upload_file.assert_called_once()
        finally:
            Path(temp_file_path).unlink(missing_ok=True)

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    def test_upload_to_sftp_client_init_failure(self, mock_get_config, service):
        """Test SFTP upload when client initialization fails."""
        mock_get_config.return_value = None

        result = service.upload_to_sftp('/path/to/file.txt', 'test_file.txt')

        # The service catches the ValueError and returns False
        assert result is False

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    def test_upload_to_sftp_upload_failure(self, mock_get_config, service):
        """Test SFTP upload when upload fails."""
        mock_sftp_client = Mock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        mock_sftp_client.upload_file.side_effect = Exception("Upload failed")
        service.sftp_client = mock_sftp_client

        mock_config = {
            'sftp_settings': {
                'remote_directory': '/test/',
                'remote_directory_prod': '/prod/'
            }
        }
        mock_get_config.return_value = mock_config

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.txt') as temp_file:
            temp_file.write("test content")
            temp_file_path = temp_file.name

        try:
            result = service.upload_to_sftp(temp_file_path, 'test_file.txt')

            assert result is False
        finally:
            Path(temp_file_path).unlink(missing_ok=True)


class TestMedWatchEligibilityServiceDataFetching:
    """Test cases for member data fetching."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {"field_mappings": {}, "transformations": {}}
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient') as mock_rest:
                    with patch.dict(os.environ, {'API_ENV': 'development'}):
                        service = MedWatchEligibilityService()
                        service.rest_client = mock_rest.return_value
                        return service

    def test_fetch_member_data_single_page(self, service):
        """Test fetching member data with single page."""
        mock_response = {
            'data': [
                {'member_id': '12345', 'first_name': 'John'},
                {'member_id': '67890', 'first_name': 'Jane'}
            ],
            'pagination': {'current_page': 1, 'pages': 1, 'limit': 1000}
        }
        service.rest_client.fetch_data.return_value = mock_response

        result = service.fetch_member_data('TEST_GROUP')

        assert len(result) == 2
        assert result[0]['member_id'] == '12345'
        service.rest_client.fetch_data.assert_called_once()

    def test_fetch_member_data_multiple_pages(self, service):
        """Test fetching member data with multiple pages."""
        page1_response = {
            'data': [{'member_id': str(i)} for i in range(100)],
            'pagination': {'current_page': 1, 'pages': 3, 'limit': 100}
        }
        page2_response = {
            'data': [{'member_id': str(i)} for i in range(100, 200)],
            'pagination': {'current_page': 2, 'pages': 3, 'limit': 100}
        }
        page3_response = {
            'data': [{'member_id': str(i)} for i in range(200, 250)],
            'pagination': {'current_page': 3, 'pages': 3, 'limit': 100}
        }

        service.rest_client.fetch_data.side_effect = [page1_response, page2_response, page3_response]

        result = service.fetch_member_data('TEST_GROUP')

        assert len(result) == 250
        assert service.rest_client.fetch_data.call_count == 3

    def test_fetch_member_data_empty_response(self, service):
        """Test fetching member data with empty response."""
        mock_response = {
            'data': [],
            'pagination': {'current_page': 1, 'pages': 1, 'limit': 1000}
        }
        service.rest_client.fetch_data.return_value = mock_response

        result = service.fetch_member_data('TEST_GROUP')

        assert len(result) == 0

    def test_fetch_member_data_with_params(self, service):
        """Test fetching member data with custom parameters."""
        mock_response = {
            'data': [{'member_id': '12345'}],
            'pagination': {'current_page': 1, 'pages': 1, 'limit': 1000}
        }
        service.rest_client.fetch_data.return_value = mock_response

        params = {'date_from': '2024-01-01', 'date_to': '2024-12-31'}
        result = service.fetch_member_data('TEST_GROUP', params)

        assert len(result) == 1
        call_args = service.rest_client.fetch_data.call_args
        assert 'date_from' in call_args[1]['params']




class TestMedWatchEligibilityServiceIntegration:
    """Test cases for end-to-end integration scenarios."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {
            "fileFormat": "pipe_delimited",
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "Qualexa_Eligibility_{date}",
            "field_mappings": {
                "MemberId": {"source": "member_id", "required": True, "max_length": 20},
                "FirstName": {"source": "first_name", "required": True, "max_length": 50},
                "LastName": {"source": "last_name", "required": True, "max_length": 50}
            },
            "transformations": {}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient') as mock_rest:
                    with patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'}):
                        service = MedWatchEligibilityService()
                        service.rest_client = mock_rest.return_value
                        return service

    @patch('app.services.medwatch_eligibility_service.S3Utils')
    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.medwatch_eligibility_service.create_sftp_client_from_vendor_config')
    def test_process_eligibility_file_success(self, mock_create_sftp, mock_get_config, mock_s3, service):
        """Test complete eligibility file processing."""
        mock_response = {
            'data': [
                {'member_id': '12345', 'first_name': 'John', 'last_name': 'Doe'},
                {'member_id': '67890', 'first_name': 'Jane', 'last_name': 'Smith'}
            ],
            'pagination': {'current_page': 1, 'pages': 1, 'limit': 1000}
        }
        service.rest_client.fetch_data.return_value = mock_response

        mock_s3_instance = Mock()
        mock_s3.return_value = mock_s3_instance
        mock_s3_instance.upload_file_with_metadata.return_value = 's3://test-bucket/medwatch/eligibility/test.txt'

        mock_sftp_client = Mock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        mock_sftp_client.upload_file.return_value = True
        mock_get_config.return_value = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'port': 22, 'remote_directory': '/test/', 'remote_directory_prod': '/prod/'}
        }
        mock_create_sftp.return_value = mock_sftp_client

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service.process_eligibility_file('TEST_GROUP', output_dir=temp_dir)

            assert result is True

    @patch('app.services.medwatch_eligibility_service.S3Utils')
    def test_process_eligibility_file_no_data(self, mock_s3, service):
        """Test processing when no member data is returned."""
        mock_response = {
            'data': [],
            'pagination': {'current_page': 1, 'pages': 1, 'limit': 1000}
        }
        service.rest_client.fetch_data.return_value = mock_response

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service.process_eligibility_file('TEST_GROUP', output_dir=temp_dir)

            assert result is True

    def test_process_eligibility_file_api_error(self, service):
        """Test processing when API returns error."""
        service.rest_client.fetch_data.side_effect = Exception("API Error")

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service.process_eligibility_file('TEST_GROUP', output_dir=temp_dir)

            # The service catches the exception in fetch_member_data which returns empty list
            # Then process_eligibility_file sees no data and returns True (not an error condition)
            assert result is True


class TestMedWatchEligibilityServiceErrorHandling:
    """Test cases for error handling scenarios."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {
            "field_mappings": {
                "MemberId": {"source": "member_id", "required": True}
            },
            "transformations": {}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient') as mock_rest:
                    with patch.dict(os.environ, {'API_ENV': 'development'}):
                        service = MedWatchEligibilityService()
                        service.rest_client = mock_rest.return_value
                        return service

    def test_fetch_member_data_api_exception(self, service):
        """Test handling of API exceptions during data fetch."""
        service.rest_client.fetch_data.side_effect = Exception("Connection timeout")

        # The service catches exceptions and returns empty list
        result = service.fetch_member_data('TEST_GROUP')
        assert result == []

    def test_fetch_member_data_invalid_response_format(self, service):
        """Test handling of invalid API response format."""
        service.rest_client.fetch_data.return_value = {'invalid': 'format'}

        # The service logs a warning and returns empty list for invalid format
        result = service.fetch_member_data('TEST_GROUP')
        assert result == []

    def test_map_member_data_missing_source_field(self, service):
        """Test mapping when source field is missing."""
        member_data = {'first_name': 'John'}

        result = service._map_member_data(member_data)

        assert 'MemberId' in result
        assert result['MemberId'] == ''

    def test_transform_date_field_multiple_formats(self, service):
        """Test date transformation with various input formats."""
        test_cases = [
            ("2024-01-15", "20240115"),
            ("01/15/2024", "20240115"),
            ("20240115", "20240115"),
            ("2024-01-15 10:30:00", "20240115"),
            ("", ""),
            (None, ""),
            ("invalid", "")
        ]

        for input_date, expected_output in test_cases:
            result = service._transform_date_field(input_date)
            assert result == expected_output

    def test_transform_boolean_field_edge_cases(self, service):
        """Test boolean transformation with edge cases."""
        test_cases = [
            (True, "1"),
            (False, "0"),
            (1, "1"),
            (0, "0"),
            ("true", "1"),
            ("false", "0"),
            ("yes", "1"),
            ("no", "0"),
            ("Y", "1"),
            ("N", "0"),
            ("t", "1"),
            ("f", "0"),
            (None, ""),
            ("", ""),
            ("invalid", ""),
            (999, "")
        ]

        for input_value, expected_output in test_cases:
            result = service._transform_boolean_field(input_value)
            assert result == expected_output


class TestMedWatchEligibilityServiceEdgeCases:
    """Test cases for edge cases and boundary conditions."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {
            "field_mappings": {
                "MemberId": {"source": "member_id", "required": True, "max_length": 10},
                "Name": {"source": "name", "required": False, "max_length": 5}
            },
            "transformations": {}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient'):
                    with patch.dict(os.environ, {'API_ENV': 'development'}):
                        return MedWatchEligibilityService()

    def test_map_member_data_truncate_long_values(self, service):
        """Test that values exceeding max_length are truncated."""
        member_data = {
            "member_id": "12345678901234567890",  # 20 chars, max is 10
            "name": "VeryLongName"  # 12 chars, max is 5
        }

        result = service._map_member_data(member_data)

        assert len(result["MemberId"]) <= 10
        assert len(result["Name"]) <= 5

    def test_map_member_data_special_characters(self, service):
        """Test mapping with special characters in data."""
        member_data = {
            "member_id": "ID|123|456",
            "name": "O'Brien"
        }

        result = service._map_member_data(member_data)

        assert result["MemberId"] == "ID|123|456"[:10]
        assert result["Name"] == "O'Bri"

    def test_pagination_safety_limit(self, service):
        """Test that pagination stops at safety limit."""
        result = service._should_stop_pagination(1001, None, [{'id': 1}], 100)
        assert result is True

    def test_pagination_partial_last_page(self, service):
        """Test pagination with partial last page."""
        members = [{'id': i} for i in range(50)]
        result = service._should_stop_pagination(5, None, members, 100)
        assert result is True


class TestMedWatchEligibilityServiceAdditionalCoverage:
    """Additional test cases to improve code coverage."""

    @pytest.fixture
    def service(self):
        """Create a service instance with mocked dependencies."""
        sample_config = {
            "field_mappings": {
                "MemberId": {"source": "member_id", "required": True},
                "FirstName": {"source": "first_name", "required": True},
                "DateOfBirth": {"source": "dob"}
            },
            "transformations": {
                "date_fields": ["DateOfBirth"]
            }
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient'):
                    with patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'}):
                        return MedWatchEligibilityService()

    def test_fetch_member_data_non_dict_response(self, service):
        """Test handling of non-dict API response."""
        service.rest_client.fetch_data.return_value = "invalid response"

        result = service.fetch_member_data('TEST_GROUP')

        assert result == []

    def test_transform_date_field_with_datetime_object(self, service):
        """Test date transformation with datetime object."""
        from datetime import datetime
        date_obj = datetime(2024, 1, 15, 10, 30, 0)

        result = service._transform_date_field(date_obj)

        assert result == "20240115"

    def test_transform_date_field_exception_handling(self, service):
        """Test date transformation with exception."""
        # Pass an object that will cause an exception
        result = service._transform_date_field({'invalid': 'object'})

        assert result == ""

    def test_transform_phone_field_none_value(self, service):
        """Test phone transformation with None value."""
        result = service._transform_phone_field(None)

        assert result == ""

    def test_apply_transformations_non_string_value(self, service):
        """Test apply transformations with non-string value."""
        data = {"member_id": 12345}

        result = service._apply_transformations(data, "MemberId", 12345)

        assert result == "12345"

    def test_generate_pipe_delimited_file_with_validation_errors(self, service):
        """Test file generation with members that fail validation."""
        members_data = [
            {'member_id': '12345', 'first_name': 'John'},  # Valid
            {'first_name': 'Jane'},  # Missing required member_id
            {'member_id': '67890', 'first_name': 'Bob'}   # Valid
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = f"{temp_dir}/test_file.txt"
            result = service.generate_pipe_delimited_file(members_data, output_path)

            assert result == output_path
            assert Path(result).exists()

    @patch('app.services.medwatch_eligibility_service.S3Utils')
    def test_upload_to_s3_without_bucket(self, mock_s3):
        """Test S3 upload when S3_BUCKET is not set."""
        sample_config = {
            "field_mappings": {"MemberId": {"source": "member_id"}}
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient'):
                    with patch.dict(os.environ, {'API_ENV': 'development'}, clear=True):
                        service = MedWatchEligibilityService()

                        result = service._upload_to_s3('/path/to/file.txt', 'test.txt')

                        assert result is False

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    def test_initialize_sftp_client_with_secrets_error(self, mock_get_config, service):
        """Test SFTP client initialization when secrets retrieval fails."""
        mock_get_config.return_value = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'port': 22}
        }
        service.secrets_manager.get_secret.return_value = {'error': 'Secret not found'}

        with pytest.raises(Exception):
            service._initialize_sftp_client()

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    def test_initialize_sftp_client_missing_password(self, mock_get_config, service):
        """Test SFTP client initialization when password is missing."""
        mock_get_config.return_value = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'port': 22, 'use_password': True}
        }
        service.secrets_manager.get_secret.return_value = {
            'host': 'sftp.example.com',
            'username': 'testuser'
            # Missing password
        }

        with pytest.raises(Exception):
            service._initialize_sftp_client()

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    def test_initialize_sftp_client_missing_private_key(self, mock_get_config, service):
        """Test SFTP client initialization when private key is missing."""
        mock_get_config.return_value = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'private_key': 'private_key'},
            'sftp_settings': {'port': 22, 'use_password': False}
        }
        service.secrets_manager.get_secret.return_value = {
            'host': 'sftp.example.com',
            'username': 'testuser'
            # Missing private_key
        }

        with pytest.raises(Exception):
            service._initialize_sftp_client()

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.medwatch_eligibility_service.create_sftp_client_from_vendor_config')
    def test_upload_to_sftp_upload_returns_false(self, mock_create_sftp, mock_get_config, service):
        """Test SFTP upload when upload_file returns False."""
        mock_sftp_client = Mock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        mock_sftp_client.upload_file.return_value = False

        mock_get_config.return_value = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'port': 22, 'remote_directory': '/test/', 'remote_directory_prod': '/prod/'}
        }
        mock_create_sftp.return_value = mock_sftp_client

        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_file.write(b"test data")
            temp_file_path = temp_file.name

        try:
            result = service.upload_to_sftp(temp_file_path, 'test_file.txt')
            assert result is False
        finally:
            Path(temp_file_path).unlink(missing_ok=True)

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.medwatch_eligibility_service.create_sftp_client_from_vendor_config')
    def test_upload_to_sftp_connection_error(self, mock_create_sftp, mock_get_config, service):
        """Test SFTP upload with connection error."""
        mock_sftp_client = Mock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        mock_sftp_client.upload_file.side_effect = Exception("Connection timeout 10060")

        mock_get_config.return_value = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'port': 22, 'remote_directory': '/test/', 'remote_directory_prod': '/prod/'}
        }
        mock_create_sftp.return_value = mock_sftp_client

        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_file.write(b"test data")
            temp_file_path = temp_file.name

        try:
            result = service.upload_to_sftp(temp_file_path, 'test_file.txt')
            assert result is False
        finally:
            Path(temp_file_path).unlink(missing_ok=True)

    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.medwatch_eligibility_service.create_sftp_client_from_vendor_config')
    def test_upload_to_sftp_generic_error(self, mock_create_sftp, mock_get_config, service):
        """Test SFTP upload with generic error."""
        mock_sftp_client = Mock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        mock_sftp_client.upload_file.side_effect = Exception("Generic upload error")

        mock_get_config.return_value = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'port': 22, 'remote_directory': '/test/', 'remote_directory_prod': '/prod/'}
        }
        mock_create_sftp.return_value = mock_sftp_client

        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_file.write(b"test data")
            temp_file_path = temp_file.name

        try:
            result = service.upload_to_sftp(temp_file_path, 'test_file.txt')
            assert result is False
        finally:
            Path(temp_file_path).unlink(missing_ok=True)

    @patch('app.services.medwatch_eligibility_service.S3Utils')
    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.medwatch_eligibility_service.create_sftp_client_from_vendor_config')
    def test_process_eligibility_file_with_date_params(self, mock_create_sftp, mock_get_config, mock_s3, service):
        """Test process eligibility file with date parameters."""
        mock_response = {
            'data': [{'member_id': '12345', 'first_name': 'John'}],
            'pagination': {'current_page': 1, 'pages': 1, 'limit': 1000}
        }
        service.rest_client.fetch_data.return_value = mock_response

        mock_s3_instance = Mock()
        mock_s3.return_value = mock_s3_instance
        mock_s3_instance.upload_file_with_metadata.return_value = 's3://test-bucket/medwatch/eligibility/test.txt'

        mock_sftp_client = Mock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        mock_sftp_client.upload_file.return_value = True
        mock_get_config.return_value = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'port': 22, 'remote_directory': '/test/', 'remote_directory_prod': '/prod/'}
        }
        mock_create_sftp.return_value = mock_sftp_client

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service.process_eligibility_file(
                'TEST_GROUP',
                date_from='2024-01-01',
                date_to='2024-12-31',
                output_dir=temp_dir
            )

            assert result is True

    @patch('app.services.medwatch_eligibility_service.S3Utils')
    def test_process_eligibility_file_local_environment(self, mock_s3):
        """Test process eligibility file in local environment."""
        sample_config = {
            "field_mappings": {
                "MemberId": {"source": "member_id", "required": True}
            },
            "fileNameTemplate": "test_{date}"
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch('app.services.medwatch_eligibility_service.SecretsManagerUtils'):
                with patch('app.services.medwatch_eligibility_service.RestClient') as mock_rest:
                    with patch.dict(os.environ, {'API_ENV': 'local', 'S3_BUCKET': 'test-bucket'}):
                        service = MedWatchEligibilityService()
                        service.rest_client = mock_rest.return_value

                        mock_response = {
                            'data': [{'member_id': '12345'}],
                            'pagination': {'current_page': 1, 'pages': 1, 'limit': 1000}
                        }
                        service.rest_client.fetch_data.return_value = mock_response

                        with tempfile.TemporaryDirectory() as temp_dir:
                            result = service.process_eligibility_file('TEST_GROUP', output_dir=temp_dir)

                            assert result is True

    @patch('app.services.medwatch_eligibility_service.S3Utils')
    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.medwatch_eligibility_service.create_sftp_client_from_vendor_config')
    def test_process_eligibility_file_partial_upload_failure(self, mock_create_sftp, mock_get_config, mock_s3, service):
        """Test process eligibility file when one upload fails but another succeeds."""
        mock_response = {
            'data': [{'member_id': '12345', 'first_name': 'John'}],
            'pagination': {'current_page': 1, 'pages': 1, 'limit': 1000}
        }
        service.rest_client.fetch_data.return_value = mock_response

        # S3 upload succeeds
        mock_s3_instance = Mock()
        mock_s3.return_value = mock_s3_instance
        mock_s3_instance.upload_file_with_metadata.return_value = 's3://test-bucket/medwatch/eligibility/test.txt'

        # SFTP upload fails
        mock_sftp_client = Mock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        mock_sftp_client.upload_file.return_value = False
        mock_get_config.return_value = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'port': 22, 'remote_directory': '/test/', 'remote_directory_prod': '/prod/'}
        }
        mock_create_sftp.return_value = mock_sftp_client

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service.process_eligibility_file('TEST_GROUP', output_dir=temp_dir)

            # Should still return True because S3 upload succeeded
            assert result is True

    @patch('app.services.medwatch_eligibility_service.S3Utils')
    @patch('app.services.medwatch_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.medwatch_eligibility_service.create_sftp_client_from_vendor_config')
    def test_process_eligibility_file_all_uploads_fail(self, mock_create_sftp, mock_get_config, mock_s3, service):
        """Test process eligibility file when all uploads fail."""
        mock_response = {
            'data': [{'member_id': '12345', 'first_name': 'John'}],
            'pagination': {'current_page': 1, 'pages': 1, 'limit': 1000}
        }
        service.rest_client.fetch_data.return_value = mock_response

        # S3 upload fails with exception
        mock_s3_instance = Mock()
        mock_s3.return_value = mock_s3_instance
        mock_s3_instance.upload_file_with_metadata.side_effect = Exception("S3 upload failed")

        # SFTP upload fails
        mock_sftp_client = Mock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        mock_sftp_client.upload_file.return_value = False
        mock_get_config.return_value = {
            'secret_name': 'medwatch-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'username', 'password': 'password'},
            'sftp_settings': {'port': 22, 'remote_directory': '/test/', 'remote_directory_prod': '/prod/'}
        }
        mock_create_sftp.return_value = mock_sftp_client

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service.process_eligibility_file('TEST_GROUP', output_dir=temp_dir)

            # Should return False because all uploads failed
            assert result is False
