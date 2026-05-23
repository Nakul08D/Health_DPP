import pytest
import json
import os
import csv
from unittest.mock import Mock, patch, mock_open, MagicMock
from datetime import datetime
from pathlib import Path
import tempfile
import shutil

# Add app to path for imports
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'app'))

from app.services.papa_eligibility_service import PapaEligibilityService


class TestPapaEligibilityService:
    """Test suite for PapaEligibilityService with comprehensive coverage."""
    
    @pytest.fixture
    def sample_config(self):
        """Sample configuration for testing."""
        return {
            "headers": [
                "MEMBER_ID", "FIRST_NAME", "LAST_NAME", "MIDDLE_INITIAL",
                "DOB", "GENDER", "PHONE_NUMBER", "EMAIL", "IS_ACTIVE"
            ],
            "field_mappings": {
                "MEMBER_ID": {"source": "member_id", "required": True},
                "FIRST_NAME": {"source": "first_name", "required": True},
                "LAST_NAME": {"source": "last_name", "required": True},
                "MIDDLE_INITIAL": {"source": "middle_name", "default": ""},
                "DOB": {"source": "date_of_birth", "required": True},
                "GENDER": {"source": "gender", "default": "unknown"},
                "PHONE_NUMBER": {"source": "phone", "default": ""},
                "EMAIL": {"source": "email", "default": ""},
                "IS_ACTIVE": {"source": "active", "default": "0"}
            },
            "transformations": {
                "boolean_fields": ["IS_ACTIVE"],
                "date_fields": ["DOB"],
                "phone_fields": ["PHONE_NUMBER"],
                "integer_fields": ["MEMBER_ID"]
            },
            "validation_rules": {
                "length_validations": {
                    "MEMBER_ID": {"max_length": 20},
                    "FIRST_NAME": {"max_length": 50, "min_length": 1},
                    "MIDDLE_INITIAL": {"exact_length": 2},
                    "PHONE_NUMBER": {"exact_length": 10}
                }
            },
            "file_config": {
                "production_pattern": "HMI_Eligibility_{date}.csv",
                "test_pattern": "HMI_EligibilityTest_{date}.csv"
            }
        }
    
    @pytest.fixture
    def sample_member_data(self):
        """Sample member data for testing."""
        return [
            {
                "member_id": "123456",
                "first_name": "John",
                "last_name": "Doe",
                "middle_name": "Michael",
                "date_of_birth": "1990-01-15",
                "gender": "M",
                "phone": "5551234567",
                "email": "john.doe@email.com",
                "active": True
            },
            {
                "member_id": "789012",
                "first_name": "Jane",
                "last_name": "Smith",
                "middle_name": None,
                "date_of_birth": "1985-05-20",
                "gender": "F",
                "phone": "15559876543",
                "email": "jane.smith@email.com",
                "active": False
            }
        ]
    
    @pytest.fixture
    def service(self, sample_config):
        """Create service instance with mocked config and dependencies."""
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch.dict(os.environ, {
                'API_ENV': 'development',
                'COREAPI_BASE_URL': 'http://test-api.com',
                'S3_BUCKET': 'test-bucket',
                'AWS_DEFAULT_REGION': 'us-east-1'
            }):
                with patch('app.services.papa_eligibility_service.SecretsManagerUtils') as mock_secrets:
                    mock_secrets_instance = Mock()
                    mock_secrets.return_value = mock_secrets_instance
                    return PapaEligibilityService()
    
    def test_init_default_config(self):
        """Test service initialization with default config path."""
        with patch('builtins.open', mock_open(read_data='{"test": "config"}')):
            with patch.dict(os.environ, {'API_ENV': 'production', 'AWS_DEFAULT_REGION': 'us-east-1'}):
                with patch('app.services.papa_eligibility_service.SecretsManagerUtils'):
                    service = PapaEligibilityService()
                    assert service.config_path == "app/config/papa_eligibility_layout.json"
                    assert service.api_env == 'production'
    
    def test_init_custom_config(self):
        """Test service initialization with custom config path."""
        with patch('builtins.open', mock_open(read_data='{"test": "config"}')):
            with patch.dict(os.environ, {'AWS_DEFAULT_REGION': 'us-east-1'}):
                with patch('app.services.papa_eligibility_service.SecretsManagerUtils'):
                    service = PapaEligibilityService(config_path="custom/config.json")
                    assert service.config_path == "custom/config.json"
    
    def test_load_layout_config_success(self, sample_config):
        """Test successful layout config loading."""
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            with patch.dict(os.environ, {'AWS_DEFAULT_REGION': 'us-east-1'}):
                with patch('app.services.papa_eligibility_service.SecretsManagerUtils'):
                    service = PapaEligibilityService()
                    assert service.layout_config == sample_config
    
    def test_load_layout_config_file_not_found(self):
        """Test config loading with file not found."""
        with patch('builtins.open', side_effect=FileNotFoundError("File not found")):
            with patch.dict(os.environ, {'AWS_DEFAULT_REGION': 'us-east-1'}):
                with patch('app.services.papa_eligibility_service.SecretsManagerUtils'):
                    with pytest.raises(FileNotFoundError):
                        PapaEligibilityService()
    
    def test_load_layout_config_invalid_json(self):
        """Test config loading with invalid JSON."""
        with patch('builtins.open', mock_open(read_data='invalid json')):
            with patch.dict(os.environ, {'AWS_DEFAULT_REGION': 'us-east-1'}):
                with patch('app.services.papa_eligibility_service.SecretsManagerUtils'):
                    with pytest.raises(json.JSONDecodeError):
                        PapaEligibilityService()
    
    @patch('app.services.papa_eligibility_service.RestClient')
    def test_fetch_member_data_single_page(self, mock_rest_client, service):
        """Test fetching member data with single page response."""
        mock_client = Mock()
        mock_rest_client.return_value = mock_client
        
        # Mock API response
        mock_response = {
            'data': [{'member_id': '123', 'name': 'John'}],
            'pagination': {'pages': 1, 'total': 1, 'limit': 100}
        }
        mock_client.fetch_data.return_value = mock_response
        
        # Create new service to use mocked RestClient
        service.rest_client = mock_client
        
        result = service.fetch_member_data("TEST_GROUP")
        
        assert len(result) == 1
        assert result[0]['member_id'] == '123'
        mock_client.fetch_data.assert_called_once()
    
    @patch('app.services.papa_eligibility_service.RestClient')
    def test_fetch_member_data_multiple_pages(self, mock_rest_client, service):
        """Test fetching member data with multiple pages."""
        mock_client = Mock()
        mock_rest_client.return_value = mock_client
        
        # Mock API responses for multiple pages
        responses = [
            {
                'data': [{'member_id': '123', 'name': 'John'}],
                'pagination': {'pages': 2, 'total': 2, 'limit': 1}
            },
            {
                'data': [{'member_id': '456', 'name': 'Jane'}],
                'pagination': {'pages': 2, 'total': 2, 'limit': 1}
            }
        ]
        mock_client.fetch_data.side_effect = responses
        
        service.rest_client = mock_client
        
        result = service.fetch_member_data("TEST_GROUP")
        
        assert len(result) == 2
        assert result[0]['member_id'] == '123'
        assert result[1]['member_id'] == '456'
        assert mock_client.fetch_data.call_count == 2
    
    @patch('app.services.papa_eligibility_service.RestClient')
    def test_fetch_member_data_empty_response(self, mock_rest_client, service):
        """Test fetching member data with empty response."""
        mock_client = Mock()
        mock_rest_client.return_value = mock_client
        mock_client.fetch_data.return_value = {'data': [], 'pagination': {'pages': 1, 'total': 0}}
        
        service.rest_client = mock_client
        
        result = service.fetch_member_data("TEST_GROUP")
        
        assert result == []
    
    @patch('app.services.papa_eligibility_service.RestClient')
    def test_fetch_member_data_api_error(self, mock_rest_client, service):
        """Test fetching member data with API error."""
        mock_client = Mock()
        mock_rest_client.return_value = mock_client
        mock_client.fetch_data.side_effect = Exception("API Error")
        
        service.rest_client = mock_client
        
        result = service.fetch_member_data("TEST_GROUP")
        
        assert result == []
    
    @patch('app.services.papa_eligibility_service.RestClient')
    def test_fetch_member_data_safety_limit(self, mock_rest_client, service):
        """Test fetching member data with safety limit reached."""
        mock_client = Mock()
        mock_rest_client.return_value = mock_client
        
        # Mock response that would cause infinite loop
        mock_response = {
            'data': [{'member_id': '123', 'name': 'John'}],
            'pagination': {'pages': 2000, 'total': 2000, 'limit': 1}
        }
        mock_client.fetch_data.return_value = mock_response
        
        service.rest_client = mock_client
        
        result = service.fetch_member_data("TEST_GROUP")
        
        # Should stop at safety limit
        assert len(result) == 1000  # 1000 pages * 1 record per page
    
    def test_transform_boolean_field_true_values(self, service):
        """Test boolean transformation with true values."""
        assert service._transform_boolean_field(True) == "1"
        assert service._transform_boolean_field(1) == "1"
        assert service._transform_boolean_field(1.0) == "1"
        assert service._transform_boolean_field("true") == "1"
        assert service._transform_boolean_field("TRUE") == "1"
        assert service._transform_boolean_field("yes") == "1"
        assert service._transform_boolean_field("1") == "1"
        assert service._transform_boolean_field("t") == "1"
        assert service._transform_boolean_field("y") == "1"
    
    def test_transform_boolean_field_false_values(self, service):
        """Test boolean transformation with false values."""
        assert service._transform_boolean_field(False) == "0"
        assert service._transform_boolean_field(0) == "0"
        assert service._transform_boolean_field(0.0) == "0"
        assert service._transform_boolean_field("false") == "0"
        assert service._transform_boolean_field("FALSE") == "0"
        assert service._transform_boolean_field("no") == "0"
        assert service._transform_boolean_field("0") == "0"
        assert service._transform_boolean_field("f") == "0"
        assert service._transform_boolean_field("n") == "0"
    
    def test_transform_boolean_field_null_values(self, service):
        """Test boolean transformation with null/empty values."""
        assert service._transform_boolean_field(None) == ""
        assert service._transform_boolean_field("") == ""
        assert service._transform_boolean_field("invalid") == ""
        assert service._transform_boolean_field(2) == ""
    
    def test_transform_date_field_valid_dates(self, service):
        """Test date transformation with valid dates."""
        assert service._transform_date_field("2023-01-15") == "2023-01-15"
        assert service._transform_date_field("01/15/2023") == "2023-01-15"
        assert service._transform_date_field("2023-01-15 10:30:00") == "2023-01-15"
        
        # Test with datetime object
        dt = datetime(2023, 1, 15)
        assert service._transform_date_field(dt) == "2023-01-15"
    
    def test_transform_date_field_invalid_dates(self, service):
        """Test date transformation with invalid dates."""
        assert service._transform_date_field(None) == ""
        assert service._transform_date_field("") == ""
        assert service._transform_date_field("invalid-date") == ""
        assert service._transform_date_field("2023-13-01") == ""
    
    def test_transform_phone_field_valid_phones(self, service):
        """Test phone transformation with valid phone numbers."""
        assert service._transform_phone_field("5551234567") == "5551234567"
        assert service._transform_phone_field("15551234567") == "5551234567"
        assert service._transform_phone_field("(555) 123-4567") == "5551234567"
        assert service._transform_phone_field("555-123-4567") == "5551234567"
        assert service._transform_phone_field("555.123.4567") == "5551234567"
        assert service._transform_phone_field("555 123 4567") == "5551234567"
        assert service._transform_phone_field(5551234567) == "5551234567"
    
    def test_transform_phone_field_invalid_phones(self, service):
        """Test phone transformation with invalid phone numbers."""
        assert service._transform_phone_field(None) == ""
        assert service._transform_phone_field("") == ""
        assert service._transform_phone_field("123") == ""  # Too short
        assert service._transform_phone_field("abc") == ""  # No digits
        assert service._transform_phone_field("12345678901234") == "1234567890"  # Truncated to 10
    
    def test_transform_gender_field_valid_genders(self, service):
        """Test gender transformation with valid values."""
        assert service._transform_gender_field("M") == "male"
        assert service._transform_gender_field("F") == "female"
        assert service._transform_gender_field("male") == "male"
        assert service._transform_gender_field("FEMALE") == "female"
        assert service._transform_gender_field("X") == "diverse"
        assert service._transform_gender_field("U") == "unknown"
    
    def test_transform_gender_field_invalid_genders(self, service):
        """Test gender transformation with invalid values."""
        assert service._transform_gender_field(None) == "unknown"
        assert service._transform_gender_field("") == "unknown"
        assert service._transform_gender_field("invalid") == "unknown"
    
    def test_transform_integer_field_valid_integers(self, service):
        """Test integer transformation with valid values."""
        assert service._transform_integer_field(123) == "123"
        assert service._transform_integer_field("456") == "456"
        assert service._transform_integer_field(78.9) == "78"
        assert service._transform_integer_field("90.1") == "90"
    
    def test_transform_integer_field_invalid_integers(self, service):
        """Test integer transformation with invalid values."""
        assert service._transform_integer_field(None) == ""
        assert service._transform_integer_field("") == ""
        assert service._transform_integer_field("abc") == ""
    
    def test_validate_field_length_valid(self, service):
        """Test field length validation with valid lengths."""
        assert service._validate_field_length("FIRST_NAME", "John") == True
        assert service._validate_field_length("FIRST_NAME", "A") == True  # Min length 1
        assert service._validate_field_length("MEMBER_ID", "12345") == True  # Max length 20
        assert service._validate_field_length("PHONE_NUMBER", "1234567890") == True  # Exact length 10
    
    def test_validate_field_length_invalid(self, service):
        """Test field length validation with invalid lengths."""
        # Empty values are considered valid (handled elsewhere)
        assert service._validate_field_length("FIRST_NAME", "") == True  # Empty is valid
        assert service._validate_field_length("MEMBER_ID", "a" * 25) == False  # Exceeds max length
        assert service._validate_field_length("PHONE_NUMBER", "123") == False  # Below exact length
        assert service._validate_field_length("PHONE_NUMBER", "12345678901") == False  # Above exact length
    
    def test_validate_field_length_no_validation(self, service):
        """Test field length validation with no rules defined."""
        assert service._validate_field_length("UNKNOWN_FIELD", "any value") == True
        assert service._validate_field_length("EMAIL", "") == True  # No validation rules
    
    def test_apply_transformations_boolean_field(self, service, sample_member_data):
        """Test applying transformations to boolean fields."""
        result = service._apply_transformations(sample_member_data[0], "IS_ACTIVE", True)
        assert result == "1"
        
        result = service._apply_transformations(sample_member_data[0], "IS_ACTIVE", False)
        assert result == "0"
    
    def test_apply_transformations_date_field(self, service, sample_member_data):
        """Test applying transformations to date fields."""
        result = service._apply_transformations(sample_member_data[0], "DOB", "2023-01-15")
        assert result == "2023-01-15"
    
    def test_apply_transformations_phone_field(self, service, sample_member_data):
        """Test applying transformations to phone fields."""
        result = service._apply_transformations(sample_member_data[0], "PHONE_NUMBER", "5551234567")
        assert result == "5551234567"
    
    def test_apply_transformations_integer_field(self, service, sample_member_data):
        """Test applying transformations to integer fields."""
        result = service._apply_transformations(sample_member_data[0], "MEMBER_ID", 123)
        assert result == "123"
    
    def test_apply_transformations_gender_field(self, service, sample_member_data):
        """Test applying transformations to gender field."""
        result = service._apply_transformations(sample_member_data[0], "GENDER", "M")
        assert result == "male"
    
    def test_apply_transformations_middle_initial(self, service, sample_member_data):
        """Test applying transformations to middle initial field."""
        result = service._apply_transformations(sample_member_data[0], "MIDDLE_INITIAL", "John")
        assert result == "Jo"
        
        # For single character that doesn't meet exact length requirement, it gets truncated/handled
        result = service._apply_transformations(sample_member_data[0], "MIDDLE_INITIAL", "A")
        assert result == ""  # Fails validation due to exact_length requirement
        
        result = service._apply_transformations(sample_member_data[0], "MIDDLE_INITIAL", None)
        assert result == ""
    
    def test_apply_transformations_default_string(self, service, sample_member_data):
        """Test applying transformations to default string fields."""
        result = service._apply_transformations(sample_member_data[0], "EMAIL", "test@email.com")
        assert result == "test@email.com"
        
        result = service._apply_transformations(sample_member_data[0], "EMAIL", None)
        assert result == ""
        
        result = service._apply_transformations(sample_member_data[0], "EMAIL", 123)
        assert result == "123"
    
    def test_apply_transformations_length_validation_truncation(self, service, sample_member_data):
        """Test transformations with length validation and truncation."""
        # Test required field truncation
        long_name = "A" * 60  # Exceeds max length of 50
        result = service._apply_transformations(sample_member_data[0], "FIRST_NAME", long_name)
        assert result == "A" * 50  # Should be truncated
        
        # Test optional field truncation - MEMBER_ID is also a required field and integer field
        long_id = "1" * 25  # Exceeds max length of 20
        result = service._apply_transformations(sample_member_data[0], "MEMBER_ID", long_id)
        # Integer transformation happens first, then length validation
        assert len(result) == 20  # Should be truncated to max length
    
    def test_map_member_data_complete(self, service, sample_member_data):
        """Test mapping member data with complete information."""
        mapped = service._map_member_data(sample_member_data[0])
        
        assert mapped["MEMBER_ID"] == "123456"
        assert mapped["FIRST_NAME"] == "John"
        assert mapped["LAST_NAME"] == "Doe"
        assert mapped["MIDDLE_INITIAL"] == "Mi"  # First 2 chars of "Michael"
        assert mapped["DOB"] == "1990-01-15"
        assert mapped["GENDER"] == "male"
        assert mapped["PHONE_NUMBER"] == "5551234567"
        assert mapped["EMAIL"] == "john.doe@email.com"
        assert mapped["IS_ACTIVE"] == "1"
    
    def test_map_member_data_missing_fields(self, service, sample_member_data):
        """Test mapping member data with missing fields."""
        mapped = service._map_member_data(sample_member_data[1])
        
        assert mapped["MEMBER_ID"] == "789012"
        assert mapped["FIRST_NAME"] == "Jane"
        assert mapped["LAST_NAME"] == "Smith"
        assert mapped["MIDDLE_INITIAL"] == ""  # None value becomes empty
        assert mapped["DOB"] == "1985-05-20"
        assert mapped["GENDER"] == "female"
        assert mapped["PHONE_NUMBER"] == "5559876543"  # US country code removed
        assert mapped["EMAIL"] == "jane.smith@email.com"
        assert mapped["IS_ACTIVE"] == "0"  # False becomes "0"
    
    def test_map_member_data_defaults(self, service):
        """Test mapping member data with default values."""
        empty_member = {"member_id": "999", "first_name": "Test", "last_name": "User"}
        mapped = service._map_member_data(empty_member)
        
        assert mapped["MEMBER_ID"] == "999"
        assert mapped["FIRST_NAME"] == "Test"
        assert mapped["LAST_NAME"] == "User"
        assert mapped["MIDDLE_INITIAL"] == ""  # Default
        assert mapped["GENDER"] == "unknown"  # Default
        assert mapped["PHONE_NUMBER"] == ""  # Default
        assert mapped["EMAIL"] == ""  # Default
        assert mapped["IS_ACTIVE"] == "0"  # Default
    
    def test_validate_required_fields_valid(self, service):
        """Test required field validation with valid data."""
        mapped_data = {
            "MEMBER_ID": "123",
            "FIRST_NAME": "John",
            "LAST_NAME": "Doe",
            "DOB": "1990-01-15"
        }
        
        assert service._validate_required_fields(mapped_data) == True
    
    def test_validate_required_fields_missing(self, service):
        """Test required field validation with missing fields."""
        mapped_data = {
            "MEMBER_ID": "123",
            "FIRST_NAME": "",  # Missing required field
            "LAST_NAME": "Doe",
            "DOB": "1990-01-15"
        }
        
        assert service._validate_required_fields(mapped_data) == False
    
    def test_generate_csv_file_success(self, service, sample_member_data, tmp_path):
        """Test successful CSV file generation."""
        output_file = tmp_path / "test_output.csv"
        
        result = service.generate_csv_file(sample_member_data, str(output_file))
        
        assert result == str(output_file)
        assert output_file.exists()
        
        # Verify CSV content
        with open(output_file, 'r') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            assert len(rows) == 2
            assert rows[0]["MEMBER_ID"] == "123456"
            assert rows[1]["MEMBER_ID"] == "789012"
    
    def test_generate_csv_file_validation_failure(self, service, tmp_path):
        """Test CSV generation with validation failures."""
        output_file = tmp_path / "test_output.csv"
        
        # Member data missing required fields
        invalid_member = [{"member_id": "", "first_name": "", "last_name": ""}]
        
        result = service.generate_csv_file(invalid_member, str(output_file))
        
        assert result == str(output_file)
        assert output_file.exists()
        
        # Verify empty CSV (header only)
        with open(output_file, 'r') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            assert len(rows) == 0
    
    def test_generate_csv_file_error(self, service, sample_member_data):
        """Test CSV generation with file error."""
        invalid_path = "/invalid/path/file.csv"
        
        with pytest.raises(Exception):
            service.generate_csv_file(sample_member_data, invalid_path)
    
    @patch('app.services.papa_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.papa_eligibility_service.create_sftp_client_from_vendor_config')
    def test_initialize_sftp_client_success(self, mock_create_client, mock_get_config, service):
        """Test successful SFTP client initialization."""
        mock_config = {
            'secret_name': 'papa-sftp-secrets',
            'secret_keys': {
                'host': 'sftp_host',
                'username': 'sftp_username',
                'private_key': 'Private_key'
            }
        }
        mock_get_config.return_value = mock_config
        
        mock_secrets = {
            'sftp_host': 'test.host.com',
            'sftp_username': 'testuser',
            'Private_key': 'test-private-key'
        }
        
        # Mock the secrets manager get_secret method
        with patch.object(service.secrets_manager, 'get_secret', return_value=mock_secrets):
            mock_sftp_client = Mock()
            mock_create_client.return_value = mock_sftp_client
            
            service._initialize_sftp_client()
            
            assert service.sftp_client == mock_sftp_client
            mock_get_config.assert_called_once_with("papa")
            service.secrets_manager.get_secret.assert_called_once_with('papa-sftp-secrets')
            mock_create_client.assert_called_once_with(mock_config, mock_secrets)
    
    @patch('app.services.papa_eligibility_service.get_vendor_sftp_config')
    def test_initialize_sftp_client_no_config(self, mock_get_config, service):
        """Test SFTP client initialization with no config."""
        mock_get_config.return_value = None
        
        with pytest.raises(Exception, match="Papa vendor configuration not found"):
            service._initialize_sftp_client()
    
    @patch('app.services.papa_eligibility_service.get_vendor_sftp_config')
    def test_initialize_sftp_client_secrets_error(self, mock_get_config, service):
        """Test SFTP client initialization with secrets error."""
        mock_config = {'secret_name': 'papa-sftp-secrets', 'secret_keys': {'private_key': 'Private_key'}}
        mock_get_config.return_value = mock_config
        
        # Mock the secrets manager get_secret method
        with patch.object(service.secrets_manager, 'get_secret', return_value={'error': 'Secret not found'}):
            with pytest.raises(Exception, match="Failed to retrieve Papa SFTP secrets"):
                service._initialize_sftp_client()
    
    @patch('app.services.papa_eligibility_service.get_vendor_sftp_config')
    def test_initialize_sftp_client_missing_private_key(self, mock_get_config, service):
        """Test SFTP client initialization with missing private key."""
        mock_config = {
            'secret_name': 'papa-sftp-secrets',
            'secret_keys': {'private_key': 'Private_key'}
        }
        mock_get_config.return_value = mock_config
        
        # Mock the secrets manager get_secret method
        with patch.object(service.secrets_manager, 'get_secret', return_value={}):  # No private key
            with pytest.raises(Exception, match="Papa private key 'Private_key' not found in secrets"):
                service._initialize_sftp_client()
    
    @patch('app.services.papa_eligibility_service.get_vendor_sftp_config')
    def test_upload_to_sftp_success(self, mock_get_config, service, tmp_path):
        """Test successful SFTP upload."""
        # Create test file
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        # Mock vendor config
        mock_config = {
            'sftp_settings': {
                'remote_directory': '/sftp-joinpapa/healthy-mississippi/TEST/',
                'remote_directory_prod': '/sftp-joinpapa/healthy-mississippi/'
            }
        }
        mock_get_config.return_value = mock_config
        
        # Mock SFTP client
        mock_sftp_client = Mock()
        mock_sftp_client.upload_file.return_value = True
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=None)
        service.sftp_client = mock_sftp_client
        
        result = service.upload_to_sftp(str(test_file), "test.csv")
        
        assert result == True
        mock_sftp_client.upload_file.assert_called_once_with(
            str(test_file), 
            "/sftp-joinpapa/healthy-mississippi/TEST/test.csv"
        )
    
    @patch('app.services.papa_eligibility_service.get_vendor_sftp_config')
    def test_upload_to_sftp_production_directory(self, mock_get_config, service, tmp_path):
        """Test SFTP upload with production directory."""
        # Set production environment
        service.api_env = 'production'
        
        # Create test file
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        # Mock vendor config
        mock_config = {
            'sftp_settings': {
                'remote_directory': '/sftp-joinpapa/healthy-mississippi/TEST/',
                'remote_directory_prod': '/sftp-joinpapa/healthy-mississippi/'
            }
        }
        mock_get_config.return_value = mock_config
        
        # Mock SFTP client
        mock_sftp_client = Mock()
        mock_sftp_client.upload_file.return_value = True
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=None)
        service.sftp_client = mock_sftp_client
        
        result = service.upload_to_sftp(str(test_file), "test.csv")
        
        assert result == True
        mock_sftp_client.upload_file.assert_called_once_with(
            str(test_file), 
            "/sftp-joinpapa/healthy-mississippi/test.csv"
        )
    
    def test_upload_to_sftp_connection_error(self, service, tmp_path):
        """Test SFTP upload with connection error."""
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        # Mock SFTP client with connection error
        mock_sftp_client = Mock()
        mock_sftp_client.upload_file.side_effect = Exception("Connection timeout error 10060")
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=None)
        service.sftp_client = mock_sftp_client
        
        with patch('app.services.papa_eligibility_service.get_vendor_sftp_config'):
            result = service.upload_to_sftp(str(test_file), "test.csv")
            
        assert result == False
    
    def test_upload_to_sftp_upload_failure(self, service, tmp_path):
        """Test SFTP upload with upload failure."""
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        # Mock SFTP client returning False
        mock_sftp_client = Mock()
        mock_sftp_client.upload_file.return_value = False
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=None)
        service.sftp_client = mock_sftp_client
        
        with patch('app.services.papa_eligibility_service.get_vendor_sftp_config'):
            result = service.upload_to_sftp(str(test_file), "test.csv")
            
        assert result == False
    
    def test_generate_filename_development(self, service):
        """Test filename generation for development environment."""
        service.api_env = 'development'
        filename = service._generate_filename("20230115")
        assert filename == "HMI_EligibilityTest_20230115.csv"
    
    def test_generate_filename_local(self, service):
        """Test filename generation for local environment."""
        service.api_env = 'local'
        filename = service._generate_filename("20230115")
        assert filename == "HMI_EligibilityTest_20230115.csv"
    
    def test_generate_filename_production(self, service):
        """Test filename generation for production environment."""
        service.api_env = 'production'
        filename = service._generate_filename("20230115")
        assert filename == "HMI_Eligibility_20230115.csv"
    
    def test_generate_filename_default_date(self, service):
        """Test filename generation with default date."""
        with patch('app.services.papa_eligibility_service.datetime') as mock_dt:
            mock_dt.now.return_value.strftime.return_value = "20230115"
            filename = service._generate_filename()
            assert "20230115" in filename
    
    @patch('app.services.papa_eligibility_service.S3Utils')
    def test_upload_to_s3_success(self, mock_s3_utils, service, tmp_path):
        """Test successful S3 upload."""
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        mock_s3_instance = Mock()
        mock_s3_instance.upload_file_with_metadata.return_value = "s3://test-bucket/papa/eligibility/test.csv"
        mock_s3_utils.return_value = mock_s3_instance
        
        result = service._upload_to_s3(str(test_file), "test.csv")
        
        assert result == True
        mock_s3_instance.upload_file_with_metadata.assert_called_once()
    
    def test_upload_to_s3_no_bucket(self, service, tmp_path):
        """Test S3 upload with no bucket configured."""
        service.s3_bucket = None
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        result = service._upload_to_s3(str(test_file), "test.csv")
        
        assert result == False
    
    @patch('app.services.papa_eligibility_service.S3Utils')
    def test_upload_to_s3_error(self, mock_s3_utils, service, tmp_path):
        """Test S3 upload with error."""
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        mock_s3_instance = Mock()
        mock_s3_instance.upload_file_with_metadata.side_effect = Exception("S3 Error")
        mock_s3_utils.return_value = mock_s3_instance
        
        result = service._upload_to_s3(str(test_file), "test.csv")
        
        assert result == False
    
    def test_process_eligibility_file_local_environment(self, service, sample_member_data, tmp_path):
        """Test process eligibility file in local environment."""
        service.api_env = 'local'
        
        with patch.object(service, 'fetch_member_data', return_value=sample_member_data):
            with patch.object(service, 'generate_csv_file', return_value=str(tmp_path / "test.csv")):
                result = service.process_eligibility_file(
                    group_id="TEST_GROUP",
                    output_dir=str(tmp_path)
                )
                
        assert result == True
    
    def test_process_eligibility_file_no_member_data(self, service, tmp_path):
        """Test process eligibility file with no member data."""
        with patch.object(service, 'fetch_member_data', return_value=[]):
            result = service.process_eligibility_file(
                group_id="TEST_GROUP",
                output_dir=str(tmp_path)
            )
                
        assert result == False
    
    def test_process_eligibility_file_non_local_success(self, service, sample_member_data, tmp_path):
        """Test process eligibility file in non-local environment with successful uploads."""
        service.api_env = 'production'
        
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        with patch.object(service, 'fetch_member_data', return_value=sample_member_data):
            with patch.object(service, 'generate_csv_file', return_value=str(test_file)):
                with patch.object(service, '_upload_to_s3', return_value=True):
                    with patch.object(service, 'upload_to_sftp', return_value=True):
                        with patch('pathlib.Path.unlink'):
                            result = service.process_eligibility_file(
                                group_id="TEST_GROUP",
                                output_dir=str(tmp_path)
                            )
                
        assert result == True
    
    def test_process_eligibility_file_partial_upload_success(self, service, sample_member_data, tmp_path):
        """Test process eligibility file with partial upload success."""
        service.api_env = 'production'
        
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        with patch.object(service, 'fetch_member_data', return_value=sample_member_data):
            with patch.object(service, 'generate_csv_file', return_value=str(test_file)):
                with patch.object(service, '_upload_to_s3', return_value=True):
                    with patch.object(service, 'upload_to_sftp', return_value=False):
                        with patch('pathlib.Path.unlink'):
                            result = service.process_eligibility_file(
                                group_id="TEST_GROUP",
                                output_dir=str(tmp_path)
                            )
                
        assert result == True  # Should succeed if at least one upload works
    
    def test_process_eligibility_file_all_uploads_fail(self, service, sample_member_data, tmp_path):
        """Test process eligibility file with all uploads failing."""
        service.api_env = 'production'
        
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        with patch.object(service, 'fetch_member_data', return_value=sample_member_data):
            with patch.object(service, 'generate_csv_file', return_value=str(test_file)):
                with patch.object(service, '_upload_to_s3', return_value=False):
                    with patch.object(service, 'upload_to_sftp', return_value=False):
                        result = service.process_eligibility_file(
                            group_id="TEST_GROUP",
                            output_dir=str(tmp_path)
                        )
                
        assert result == False
    
    def test_process_eligibility_file_exception(self, service, tmp_path):
        """Test process eligibility file with exception."""
        with patch.object(service, 'fetch_member_data', side_effect=Exception("API Error")):
            result = service.process_eligibility_file(
                group_id="TEST_GROUP",
                output_dir=str(tmp_path)
            )
                
        assert result == False

    # Additional tests for edge cases and better coverage
    def test_edge_case_empty_string_transformations(self, service):
        """Test edge cases with empty strings in transformations."""
        assert service._transform_boolean_field("") == ""
        assert service._transform_date_field("") == ""
        assert service._transform_phone_field("") == ""
        assert service._transform_gender_field("") == "unknown"
        assert service._transform_integer_field("") == ""

    def test_edge_case_whitespace_handling(self, service):
        """Test whitespace handling in transformations."""
        assert service._transform_boolean_field("  true  ") == "1"
        assert service._transform_gender_field("  M  ") == "male"
        
        # Test middle initial with whitespace
        result = service._apply_transformations({}, "MIDDLE_INITIAL", "  John  ")
        assert result == "Jo"

    def test_phone_transformation_edge_cases(self, service):
        """Test edge cases for phone number transformation."""
        # Test with international format
        assert service._transform_phone_field("+1-555-123-4567") == "5551234567"
        
        # Test with extension
        assert service._transform_phone_field("555-123-4567 x123") == "5551234567"
        
        # Test with letters - this actually returns empty due to insufficient digits
        assert service._transform_phone_field("1-800-FLOWERS") == ""  # Only 4 digits after filtering
        
        # Test very short number
        assert service._transform_phone_field("123") == ""

    def test_date_transformation_edge_cases(self, service):
        """Test edge cases for date transformation."""
        # Test with time component
        assert service._transform_date_field("2023-01-15 14:30:45") == "2023-01-15"
        
        # Test with invalid date
        assert service._transform_date_field("2023-02-30") == ""
        
        # Test with month/day format
        assert service._transform_date_field("12/25/2023") == "2023-12-25"

    def test_gender_transformation_case_insensitive(self, service):
        """Test gender transformation is case insensitive."""
        assert service._transform_gender_field("male") == "male"
        assert service._transform_gender_field("MALE") == "male"
        assert service._transform_gender_field("MaLe") == "male"
        assert service._transform_gender_field("f") == "female"
        assert service._transform_gender_field("FEMALE") == "female"

    def test_validation_rules_exact_length_middle_initial(self, service):
        """Test exact length validation for middle initial."""
        # Valid middle initial (2 characters)
        assert service._validate_field_length("MIDDLE_INITIAL", "Jo") == True
        
        # Invalid middle initial (1 character)
        assert service._validate_field_length("MIDDLE_INITIAL", "J") == False
        
        # Invalid middle initial (3 characters)
        assert service._validate_field_length("MIDDLE_INITIAL", "Jon") == False

    def test_csv_generation_with_unicode_characters(self, service, tmp_path):
        """Test CSV generation with Unicode characters."""
        unicode_data = [{
            "member_id": "123",
            "first_name": "José",
            "last_name": "García",
            "middle_name": "Ñ",
            "date_of_birth": "1990-01-15",
            "gender": "M",
            "phone": "5551234567",
            "email": "josé@email.com",
            "active": True
        }]
        
        output_file = tmp_path / "unicode_test.csv"
        result = service.generate_csv_file(unicode_data, str(output_file))
        
        assert result == str(output_file)
        assert output_file.exists()
        
        # Verify content can be read back
        with open(output_file, 'r', encoding='utf-8') as f:
            content = f.read()
            assert "José" in content
            assert "García" in content

    def test_fetch_member_data_pagination_edge_cases(self, service):
        """Test pagination edge cases."""
        mock_client = Mock()
        
        # Test case where API returns None for pages - this causes an error
        responses = [
            {
                'data': [{'member_id': '123'}],
                'pagination': {'pages': None, 'total': 1, 'limit': 100}  # None pages
            }
        ]
        mock_client.fetch_data.side_effect = responses
        service.rest_client = mock_client
        
        result = service.fetch_member_data("TEST_GROUP")
        assert len(result) == 0  # Returns empty due to error handling

    @patch('app.services.papa_eligibility_service.get_vendor_sftp_config')
    def test_upload_to_sftp_no_vendor_config(self, mock_get_config, service, tmp_path):
        """Test SFTP upload when vendor config is None."""
        mock_get_config.return_value = None
        
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        # Should return False instead of raising exception
        result = service.upload_to_sftp(str(test_file), "test.csv")
        assert result == False

    def test_generate_filename_custom_date(self, service):
        """Test filename generation with custom date."""
        custom_date = "20231225"
        filename = service._generate_filename(custom_date)
        
        assert custom_date in filename
        if service.api_env in ['development', 'local']:
            assert "Test" in filename
        else:
            assert "Test" not in filename

    def test_transform_integer_field_edge_cases(self, service):
        """Test integer transformation edge cases."""
        # Test with float values
        assert service._transform_integer_field(123.7) == "123"
        assert service._transform_integer_field("456.9") == "456"
        
        # Test with negative numbers
        assert service._transform_integer_field(-123) == "-123"
        
        # Test with scientific notation
        assert service._transform_integer_field("1e3") == "1000"

    def test_apply_transformations_unknown_field(self, service):
        """Test transformations for unknown/unmapped fields."""
        result = service._apply_transformations({}, "UNKNOWN_FIELD", "test_value")
        assert result == "test_value"

    def test_validate_required_fields_all_present(self, service):
        """Test validation when all required fields are present."""
        complete_data = {
            "MEMBER_ID": "123",
            "FIRST_NAME": "John",
            "LAST_NAME": "Doe", 
            "DOB": "1990-01-15",
            "GENDER": "male",
            "IS_ACTIVE": "1"
        }
        
        assert service._validate_required_fields(complete_data) == True

    def test_csv_generation_empty_dataset(self, service, tmp_path):
        """Test CSV generation with empty dataset."""
        output_file = tmp_path / "empty_test.csv"
        
        result = service.generate_csv_file([], str(output_file))
        
        assert result == str(output_file)
        assert output_file.exists()
        
        # Should have header row only
        with open(output_file, 'r') as f:
            lines = f.readlines()
            assert len(lines) == 1  # Header only

    def test_service_initialization_missing_environment_vars(self):
        """Test service initialization with missing environment variables."""
        with patch.dict(os.environ, {'AWS_DEFAULT_REGION': 'us-east-1'}, clear=True):  # Keep region
            with patch('builtins.open', mock_open(read_data='{"test": "config"}')):
                with patch('app.services.papa_eligibility_service.SecretsManagerUtils'):
                    service = PapaEligibilityService()
                    
                    # Should use defaults
                    assert service.api_env == 'production'
                    assert service.core_api_base_url == 'http://localhost:3000'
                    assert service.s3_bucket is None

    @patch('app.services.papa_eligibility_service.S3Utils')
    def test_upload_to_s3_metadata_verification(self, mock_s3_utils, service, tmp_path):
        """Test that S3 upload includes correct metadata."""
        test_file = tmp_path / "test.csv"
        test_file.write_text("test content")
        
        mock_s3_instance = Mock()
        mock_s3_instance.upload_file_with_metadata.return_value = "s3://test-bucket/papa/eligibility/test.csv"
        mock_s3_utils.return_value = mock_s3_instance
        
        service._upload_to_s3(str(test_file), "test.csv")
        
        # Verify metadata was passed
        call_args = mock_s3_instance.upload_file_with_metadata.call_args
        metadata = call_args.kwargs['metadata']
        
        assert metadata['environment'] == service.api_env
        assert metadata['vendor'] == 'papa'
        assert metadata['file_type'] == 'eligibility'
        assert 'upload_timestamp' in metadata

    def test_field_length_validation_edge_cases(self, service):
        """Test field length validation edge cases."""
        # Test with None field name
        assert service._validate_field_length("NON_EXISTENT_FIELD", "any_value") == True
        
        # Test with empty value (should always pass)
        assert service._validate_field_length("FIRST_NAME", "") == True
        assert service._validate_field_length("FIRST_NAME", None) == True

    def test_boolean_transformation_numeric_edge_cases(self, service):
        """Test boolean transformation with numeric edge cases."""
        assert service._transform_boolean_field(1.0) == "1"
        assert service._transform_boolean_field(0.0) == "0"
        assert service._transform_boolean_field(2) == ""  # Not 1 or 0
        assert service._transform_boolean_field(-1) == ""  # Negative

    def test_process_eligibility_file_with_api_params(self, service, sample_member_data, tmp_path):
        """Test process eligibility file with custom API parameters."""
        service.api_env = 'local'
        custom_params = {'custom_filter': 'active_only'}
        
        with patch.object(service, 'fetch_member_data', return_value=sample_member_data) as mock_fetch:
            with patch.object(service, 'generate_csv_file', return_value=str(tmp_path / "test.csv")):
                result = service.process_eligibility_file(
                    group_id="TEST_GROUP",
                    api_params=custom_params,
                    output_dir=str(tmp_path)
                )
                
        assert result == True
        mock_fetch.assert_called_once_with("TEST_GROUP", custom_params)

    def test_run_papa_eligibility_job_function(self):
        """Test the standalone run_papa_eligibility_job function."""
        with patch('app.services.papa_eligibility_service.PapaEligibilityService') as mock_service_class:
            mock_service = Mock()
            mock_service.process_eligibility_file.return_value = True
            mock_service_class.return_value = mock_service
            
            from app.services.papa_eligibility_service import run_papa_eligibility_job
            
            result = run_papa_eligibility_job()
            
            assert result == True
            mock_service_class.assert_called_once()
            mock_service.process_eligibility_file.assert_called_once_with(
                group_id="HMH8879",
                api_params=None
            )


# Additional integration-style tests
class TestPapaEligibilityServiceIntegration:
    """Integration tests for PapaEligibilityService."""
    
    @pytest.fixture
    def sample_config(self):
        """Sample configuration for testing."""
        return {
            "headers": [
                "MEMBER_ID", "FIRST_NAME", "LAST_NAME", "MIDDLE_INITIAL",
                "DOB", "GENDER", "PHONE_NUMBER", "EMAIL", "IS_ACTIVE"
            ],
            "field_mappings": {
                "MEMBER_ID": {"source": "member_id", "required": True},
                "FIRST_NAME": {"source": "first_name", "required": True},
                "LAST_NAME": {"source": "last_name", "required": True},
                "MIDDLE_INITIAL": {"source": "middle_name", "default": ""},
                "DOB": {"source": "date_of_birth", "required": True},
                "GENDER": {"source": "gender", "default": "unknown"},
                "PHONE_NUMBER": {"source": "phone", "default": ""},
                "EMAIL": {"source": "email", "default": ""},
                "IS_ACTIVE": {"source": "active", "default": "0"}
            },
            "transformations": {
                "boolean_fields": ["IS_ACTIVE"],
                "date_fields": ["DOB"],
                "phone_fields": ["PHONE_NUMBER"],
                "integer_fields": ["MEMBER_ID"]
            },
            "validation_rules": {
                "length_validations": {
                    "MEMBER_ID": {"max_length": 20},
                    "FIRST_NAME": {"max_length": 50, "min_length": 1},
                    "MIDDLE_INITIAL": {"exact_length": 2},
                    "PHONE_NUMBER": {"exact_length": 10}
                }
            },
            "file_config": {
                "production_pattern": "HMI_Eligibility_{date}.csv",
                "test_pattern": "HMI_EligibilityTest_{date}.csv"
            }
        }
    
    @pytest.fixture
    def temp_config_file(self, tmp_path, sample_config):
        """Create a temporary config file for testing."""
        config_file = tmp_path / "test_config.json"
        with open(config_file, 'w') as f:
            json.dump(sample_config, f)
        return str(config_file)
    
    def test_full_workflow_local_environment(self, temp_config_file, tmp_path):
        """Test full workflow in local environment."""
        sample_member_data = [
            {
                "member_id": "123456",
                "first_name": "John",
                "last_name": "Doe",
                "middle_name": "Michael",
                "date_of_birth": "1990-01-15",
                "gender": "M",
                "phone": "5551234567",
                "email": "john.doe@email.com",
                "active": True
            }
        ]
        
        with patch.dict(os.environ, {'API_ENV': 'local', 'AWS_DEFAULT_REGION': 'us-east-1'}):
            with patch('app.services.papa_eligibility_service.SecretsManagerUtils'):
                service = PapaEligibilityService(config_path=temp_config_file)
                
                # Mock the API call
                with patch.object(service, 'fetch_member_data', return_value=sample_member_data):
                    result = service.process_eligibility_file(
                        group_id="TEST_GROUP",
                        output_dir=str(tmp_path)
                    )
                    
        assert result == True
        
        # Verify file was created
        generated_files = list(tmp_path.glob("*.csv"))
        assert len(generated_files) == 1
        
        # Verify file content
        with open(generated_files[0], 'r') as f:
            content = f.read()
            assert "MEMBER_ID" in content  # Header
            assert "123456" in content     # Data

    def test_error_recovery_partial_data(self, temp_config_file, tmp_path):
        """Test error recovery with partial invalid data."""
        # Mix of valid and invalid member data
        mixed_data = [
            {  # Valid member
                "member_id": "123456",
                "first_name": "John",
                "last_name": "Doe",
                "date_of_birth": "1990-01-15"
            },
            {  # Invalid member (missing required fields)
                "member_id": "",
                "first_name": "",
                "last_name": ""
            },
            {  # Another valid member
                "member_id": "789012",
                "first_name": "Jane", 
                "last_name": "Smith",
                "date_of_birth": "1985-05-20"
            }
        ]
        
        with patch.dict(os.environ, {'API_ENV': 'local', 'AWS_DEFAULT_REGION': 'us-east-1'}):
            with patch('app.services.papa_eligibility_service.SecretsManagerUtils'):
                service = PapaEligibilityService(config_path=temp_config_file)
                
                with patch.object(service, 'fetch_member_data', return_value=mixed_data):
                    result = service.process_eligibility_file(
                        group_id="TEST_GROUP",
                        output_dir=str(tmp_path)
                    )
                    
        assert result == True
        
        # Verify only valid records were written
        generated_files = list(tmp_path.glob("*.csv"))
        with open(generated_files[0], 'r') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            assert len(rows) == 2  # Only valid records
