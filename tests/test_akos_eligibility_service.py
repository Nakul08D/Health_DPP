"""
Comprehensive test cases for AKOS Eligibility Service.

This module tests the AKOSEligibilityService class including:
- Service initialization
- Member data fetching with pagination
- Data mapping and validation
- File generation for VPC and DPC file types
- SFTP and S3 uploads
- End-to-end processing
"""

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch, mock_open, call

import pytest

from app.services.akos_eligibility_service import AKOSEligibilityService


@pytest.fixture
def sample_config():
    """Sample layout configuration for testing."""
    return {
        "file_config": {
            "production_pattern": "Eligibility_{file_type}_{timestamp}.txt",
            "test_pattern": "Eligibility_{file_type}_TEST_{timestamp}.txt",
            "timestamp_format": "YYYY_MM_DD"
        },
        "delimiter": "|",
        "has_header": True,
        "headers": [
            "External_ID",
            "First_name",
            "Last_name",
            "DOB",
            "GENDER",
            "ADDRESS_LINE_1",
            "CITY",
            "STATE",
            "ZIP_CODE",
            "PHONE_NUMBER",
            "EMAIL",
            "Effective_Date",
            "Term_Date",
            "GROUP_ID",
            "PLAN_CODE"
        ],
        "field_mappings": {
            "External_ID": {
                "source": "External_ID",
                "required": True,
                "max_length": 50
            },
            "First_name": {
                "source": "First_name",
                "required": True,
                "max_length": 50
            },
            "Last_name": {
                "source": "Last_name",
                "required": True,
                "max_length": 50
            },
            "DOB": {
                "source": "DOB",
                "required": True,
                "max_length": 10,
                "format": "YYYY-MM-DD"
            },
            "GENDER": {
                "source": "gender",
                "required": False,
                "max_length": 10
            },
            "ADDRESS_LINE_1": {
                "source": "address_line_1",
                "required": False
            },
            "CITY": {
                "source": "city",
                "required": False
            },
            "STATE": {
                "source": "state",
                "required": False
            },
            "ZIP_CODE": {
                "source": "zip_code",
                "required": False
            },
            "PHONE_NUMBER": {
                "source": "phone_number",
                "required": False
            },
            "EMAIL": {
                "source": "email",
                "required": False
            },
            "Effective_Date": {
                "source": "Effective_Date",
                "required": True,
                "format": "YYYY-MM-DD"
            },
            "Term_Date": {
                "source": "Term_Date",
                "required": False,
                "format": "YYYY-MM-DD"
            },
            "GROUP_ID": {
                "source": "group_id",
                "required": True
            },
            "PLAN_CODE": {
                "source": "plan_code",
                "required": False
            }
        },
        "validation_rules": {
            "date_format": "YYYY-MM-DD"
        }
    }


@pytest.fixture
def sample_member_data_vpc():
    """Sample VPC member data for testing."""
    return [
        {
            "External_ID": "VPC001",
            "First_name": "John",
            "Last_name": "Doe",
            "DOB": "1980-01-15",
            "gender": "M",
            "address_line_1": "123 Main St",
            "city": "New York",
            "state": "NY",
            "zip_code": "10001",
            "phone_number": "555-1234",
            "email": "john.doe@example.com",
            "Effective_Date": "2024-01-01",
            "Term_Date": "",
            "group_id": "VPC_GROUP_001",
            "plan_code": "VPC_PLAN_A"
        },
        {
            "External_ID": "VPC002",
            "First_name": "Jane",
            "Last_name": "Smith",
            "DOB": "1985-05-20",
            "gender": "F",
            "address_line_1": "456 Oak Ave",
            "city": "Los Angeles",
            "state": "CA",
            "zip_code": "90001",
            "phone_number": "555-5678",
            "email": "jane.smith@example.com",
            "Effective_Date": "2024-01-01",
            "Term_Date": "",
            "group_id": "VPC_GROUP_001",
            "plan_code": "VPC_PLAN_B"
        }
    ]


@pytest.fixture
def sample_member_data_dpc():
    """Sample DPC member data for testing."""
    return [
        {
            "External_ID": "DPC001",
            "First_name": "Alice",
            "Last_name": "Johnson",
            "DOB": "1975-03-10",
            "gender": "F",
            "address_line_1": "789 Pine Rd",
            "city": "Chicago",
            "state": "IL",
            "zip_code": "60601",
            "phone_number": "555-9012",
            "email": "alice.johnson@example.com",
            "Effective_Date": "2024-01-01",
            "Term_Date": "",
            "group_id": "DPC_GROUP_001",
            "plan_code": "DPC_PLAN_A"
        }
    ]


@pytest.fixture
def temp_config_file(tmp_path, sample_config):
    """Create a temporary config file for testing."""
    config_file = tmp_path / "test_akos_eligibility_layout.json"
    with open(config_file, 'w') as f:
        json.dump(sample_config, f)
    return str(config_file)


@pytest.fixture
def service(temp_config_file):
    """Create an AKOSEligibilityService instance for testing."""
    with patch.dict(os.environ, {
        'API_ENV': 'local',
        'COREAPI_BASE_URL': 'http://test-api.com',
        'S3_BUCKET': 'test-bucket'
    }):
        with patch('app.services.akos_eligibility_service.RestClient'):
            with patch('app.services.akos_eligibility_service.SecretsManagerUtils'):
                return AKOSEligibilityService(config_path=temp_config_file)


class TestAKOSEligibilityServiceInitialization:
    """Test cases for service initialization."""

    def test_service_initialization_with_config_path(self, temp_config_file):
        """Test service initialization with custom config path."""
        with patch.dict(os.environ, {'API_ENV': 'local', 'COREAPI_BASE_URL': 'http://test.com'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                with patch('app.services.akos_eligibility_service.SecretsManagerUtils'):
                    service = AKOSEligibilityService(config_path=temp_config_file)

                    assert service.config_path == temp_config_file
                    assert service.layout_config is not None
                    assert service.api_env == 'local'
                    assert service.s3_bucket == os.getenv('S3_BUCKET')

    def test_service_initialization_without_config_path(self):
        """Test service initialization with default config path."""
        with patch.dict(os.environ, {'API_ENV': 'production', 'COREAPI_BASE_URL': 'http://test.com'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                with patch('app.services.akos_eligibility_service.SecretsManagerUtils'):
                    with patch('builtins.open', mock_open(read_data='{"field_mappings": {}, "file_config": {}}')):
                        service = AKOSEligibilityService()

                        assert service.config_path is not None
                        assert 'akos_eligibility_layout.json' in service.config_path
                        assert service.api_env == 'production'

    def test_load_layout_config_file_not_found(self):
        """Test error handling when config file is not found."""
        with patch.dict(os.environ, {'API_ENV': 'local', 'COREAPI_BASE_URL': 'http://test.com'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                with pytest.raises(FileNotFoundError):
                    AKOSEligibilityService(config_path='/nonexistent/path/config.json')

    def test_load_layout_config_invalid_json(self, tmp_path):
        """Test error handling when config file contains invalid JSON."""
        invalid_config_file = tmp_path / "invalid_config.json"
        with open(invalid_config_file, 'w') as f:
            f.write("{ invalid json }")

        with patch.dict(os.environ, {'API_ENV': 'local', 'COREAPI_BASE_URL': 'http://test.com'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                with pytest.raises(json.JSONDecodeError):
                    AKOSEligibilityService(config_path=str(invalid_config_file))

    def test_service_initialization_environment_variables(self, temp_config_file):
        """Test that service correctly reads environment variables."""
        with patch.dict(os.environ, {
            'API_ENV': 'production',
            'COREAPI_BASE_URL': 'https://prod-api.com',
            'S3_BUCKET': 'prod-bucket'
        }):
            with patch('app.services.akos_eligibility_service.RestClient'):
                with patch('app.services.akos_eligibility_service.SecretsManagerUtils'):
                    service = AKOSEligibilityService(config_path=temp_config_file)

                    assert service.api_env == 'production'
                    assert service.core_api_base_url == 'https://prod-api.com'
                    assert service.s3_bucket == 'prod-bucket'


class TestFetchMemberData:
    """Test cases for fetching member data."""

    def test_fetch_member_data_single_page(self, service, sample_member_data_vpc):
        """Test fetching member data with single page response."""
        mock_response = {
            'data': sample_member_data_vpc,
            'pagination': {
                'current_page': 1,
                'total_pages': 1,
                'has_next': False,
                'total': 2,
                'limit': 1000
            }
        }

        with patch.object(service.rest_client, 'fetch_data', return_value=mock_response):
            result = service.fetch_member_data('VPC')

            assert len(result) == 2
            assert result == sample_member_data_vpc
            service.rest_client.fetch_data.assert_called_once()

    def test_fetch_member_data_multiple_pages(self, service, sample_member_data_vpc, sample_member_data_dpc):
        """Test fetching member data with multiple pages."""
        # First page has 2 records with limit 1000, so it will stop (less than limit)
        # We need to set limit to 2 to trigger pagination
        page1_response = {
            'data': sample_member_data_vpc,
            'pagination': {
                'current_page': 1,
                'total_pages': 2,
                'has_next': True,
                'total': 3,
                'limit': 1000
            }
        }

        page2_response = {
            'data': sample_member_data_dpc,
            'pagination': {
                'current_page': 2,
                'total_pages': 2,
                'has_next': False,
                'total': 3,
                'limit': 1000
            }
        }

        # Use custom params with smaller limit to trigger pagination
        custom_params = {'limit': 2}

        with patch.object(service.rest_client, 'fetch_data', side_effect=[page1_response, page2_response]):
            result = service.fetch_member_data('VPC', params=custom_params)

            assert len(result) == 3
            assert result[:2] == sample_member_data_vpc
            assert result[2:] == sample_member_data_dpc
            assert service.rest_client.fetch_data.call_count == 2

    def test_fetch_member_data_empty_response(self, service):
        """Test fetching member data with empty response."""
        mock_response = {
            'data': [],
            'pagination': {
                'current_page': 1,
                'total_pages': 0,
                'has_next': False,
                'total': 0,
                'limit': 1000
            }
        }

        with patch.object(service.rest_client, 'fetch_data', return_value=mock_response):
            result = service.fetch_member_data('VPC')

            assert len(result) == 0
            assert result == []

    def test_fetch_member_data_with_custom_params(self, service, sample_member_data_vpc):
        """Test fetching member data with custom parameters."""
        mock_response = {
            'data': sample_member_data_vpc,
            'pagination': {
                'current_page': 1,
                'total_pages': 1,
                'has_next': False,
                'total': 2,
                'limit': 500
            }
        }

        custom_params = {'limit': 500, 'group_id': 'VPC_GROUP_001'}

        with patch.object(service.rest_client, 'fetch_data', return_value=mock_response) as mock_fetch:
            result = service.fetch_member_data('VPC', params=custom_params)

            assert len(result) == 2
            # Verify that custom params were passed along with file_type and page
            call_args = mock_fetch.call_args
            assert call_args[0][0] == 'eligibility/akos'
            assert call_args[1]['params']['file_type'] == 'VPC'
            assert call_args[1]['params']['group_id'] == 'VPC_GROUP_001'
            assert call_args[1]['params']['limit'] == 500

    def test_fetch_member_data_api_error(self, service):
        """Test error handling when API returns an error."""
        with patch.object(service.rest_client, 'fetch_data', side_effect=Exception("API Error")):
            with pytest.raises(Exception, match="API Error"):
                service.fetch_member_data('VPC')

    def test_fetch_member_data_invalid_response_format(self, service):
        """Test handling of invalid API response format."""
        with patch.object(service.rest_client, 'fetch_data', return_value="invalid response"):
            result = service.fetch_member_data('VPC')

            # Should return empty list when response is not a dict
            assert result == []

    def test_fetch_member_data_pagination_limit_enforcement(self, service, sample_member_data_vpc):
        """Test that pagination limit is enforced to max 10000."""
        mock_response = {
            'data': sample_member_data_vpc,
            'pagination': {
                'current_page': 1,
                'total_pages': 1,
                'has_next': False,
                'total': 2,
                'limit': 10000
            }
        }

        # Try to set limit higher than 10000
        custom_params = {'limit': 15000}

        with patch.object(service.rest_client, 'fetch_data', return_value=mock_response) as mock_fetch:
            service.fetch_member_data('VPC', params=custom_params)

            # Verify limit was capped at 10000
            call_args = mock_fetch.call_args
            assert call_args[1]['params']['limit'] == 10000


class TestMapMemberData:
    """Test cases for mapping member data."""

    def test_map_member_data_all_fields(self, service, sample_member_data_vpc):
        """Test mapping member data with all fields present."""
        member = sample_member_data_vpc[0]
        mapped = service._map_member_data(member)

        assert mapped['External_ID'] == 'VPC001'
        assert mapped['First_name'] == 'John'
        assert mapped['Last_name'] == 'Doe'
        assert mapped['DOB'] == '1980-01-15'
        assert mapped['GENDER'] == 'M'
        assert mapped['EMAIL'] == 'john.doe@example.com'

    def test_map_member_data_missing_optional_fields(self, service):
        """Test mapping member data with missing optional fields."""
        member = {
            "External_ID": "TEST001",
            "First_name": "Test",
            "Last_name": "User",
            "DOB": "1990-01-01",
            "Effective_Date": "2024-01-01",
            "group_id": "TEST_GROUP"
        }

        mapped = service._map_member_data(member)

        assert mapped['External_ID'] == 'TEST001'
        assert mapped['First_name'] == 'Test'
        assert mapped['Last_name'] == 'User'
        assert mapped['GENDER'] == ''  # Missing optional field
        assert mapped['EMAIL'] == ''  # Missing optional field

    def test_map_member_data_none_values(self, service):
        """Test mapping member data with None values."""
        member = {
            "External_ID": "TEST001",
            "First_name": "Test",
            "Last_name": "User",
            "DOB": "1990-01-01",
            "gender": None,
            "email": None,
            "Effective_Date": "2024-01-01",
            "group_id": "TEST_GROUP"
        }

        mapped = service._map_member_data(member)

        assert mapped['GENDER'] == ''
        assert mapped['EMAIL'] == ''

    def test_map_member_data_numeric_values(self, service):
        """Test mapping member data with numeric values."""
        member = {
            "External_ID": 12345,
            "First_name": "Test",
            "Last_name": "User",
            "DOB": "1990-01-01",
            "zip_code": 10001,
            "Effective_Date": "2024-01-01",
            "group_id": "TEST_GROUP"
        }

        mapped = service._map_member_data(member)

        assert mapped['External_ID'] == '12345'
        assert mapped['ZIP_CODE'] == '10001'


class TestGenerateFilename:
    """Test cases for filename generation."""

    def test_generate_filename_production_environment(self, service):
        """Test filename generation for production environment."""
        with patch.dict(os.environ, {'API_ENV': 'production'}):
            service.api_env = 'production'
            timestamp = '2024_01_01'
            filename = service._generate_filename('VPC', timestamp)

            assert filename == 'Eligibility_VPC_2024_01_01.txt'
            assert 'TEST' not in filename

    def test_generate_filename_test_environment(self, service):
        """Test filename generation for test environments."""
        for env in ['local', 'development', 'qa']:
            with patch.dict(os.environ, {'API_ENV': env}):
                service.api_env = env
                timestamp = '2024_01_01'
                filename = service._generate_filename('DPC', timestamp)

                assert filename == 'Eligibility_DPC_TEST_2024_01_01.txt'
                assert 'TEST' in filename

    def test_generate_filename_different_file_types(self, service):
        """Test filename generation for different file types."""
        timestamp = '2024_01_01'

        vpc_filename = service._generate_filename('VPC', timestamp)
        dpc_filename = service._generate_filename('DPC', timestamp)

        assert 'VPC' in vpc_filename
        assert 'DPC' in dpc_filename
        assert vpc_filename != dpc_filename


class TestGenerateTxtFile:
    """Test cases for TXT file generation."""

    def test_generate_txt_file_with_data(self, service, sample_member_data_vpc, tmp_path):
        """Test generating TXT file with member data."""
        output_path = tmp_path / "test_output.txt"

        result = service.generate_txt_file(sample_member_data_vpc, str(output_path))

        assert result == str(output_path)
        assert output_path.exists()

        # Verify file content
        with open(output_path, 'r') as f:
            lines = f.readlines()
            assert len(lines) == 3  # Header + 2 data rows
            assert 'External_ID' in lines[0]  # Header row
            assert 'VPC001' in lines[1]  # First data row
            assert 'VPC002' in lines[2]  # Second data row

    def test_generate_txt_file_delimiter(self, service, sample_member_data_vpc, tmp_path):
        """Test that TXT file uses correct delimiter."""
        output_path = tmp_path / "test_output.txt"

        service.generate_txt_file(sample_member_data_vpc, str(output_path))

        with open(output_path, 'r') as f:
            first_line = f.readline()
            assert '|' in first_line  # Pipe delimiter

    def test_generate_txt_file_empty_data(self, service, tmp_path):
        """Test generating TXT file with empty data."""
        output_path = tmp_path / "test_output.txt"

        result = service.generate_txt_file([], str(output_path))

        assert result == str(output_path)
        assert output_path.exists()

        # Should only have header
        with open(output_path, 'r') as f:
            lines = f.readlines()
            assert len(lines) == 1  # Only header

    def test_generate_txt_file_error_handling(self, service, sample_member_data_vpc):
        """Test error handling when file generation fails."""
        invalid_path = "/invalid/path/output.txt"

        with pytest.raises(Exception):
            service.generate_txt_file(sample_member_data_vpc, invalid_path)


class TestGenerateEmptyFileWithHeaders:
    """Test cases for generating empty files with headers."""

    def test_generate_empty_file_with_headers(self, service, tmp_path):
        """Test generating empty file with headers only."""
        output_path = tmp_path / "empty_file.txt"

        service._generate_empty_file_with_headers(str(output_path))

        assert output_path.exists()

        with open(output_path, 'r') as f:
            lines = f.readlines()
            assert len(lines) == 1  # Only header
            assert 'External_ID' in lines[0]
            assert 'First_name' in lines[0]

    def test_generate_empty_file_uses_correct_delimiter(self, service, tmp_path):
        """Test that empty file uses correct delimiter."""
        output_path = tmp_path / "empty_file.txt"

        service._generate_empty_file_with_headers(str(output_path))

        with open(output_path, 'r') as f:
            header = f.readline()
            assert '|' in header


class TestUploadToS3:
    """Test cases for S3 upload functionality."""

    def test_upload_to_s3_success(self, service, tmp_path):
        """Test successful S3 upload."""
        test_file = tmp_path / "test_file.txt"
        test_file.write_text("test content")

        with patch('app.services.akos_eligibility_service.S3Utils') as mock_s3:
            mock_s3_instance = Mock()
            mock_s3.return_value = mock_s3_instance
            mock_s3_instance.upload_file_with_metadata.return_value = "s3://test-bucket/akos/eligibility/VPC/test_file.txt"

            result = service._upload_to_s3(str(test_file), 'test_file.txt', 'VPC')

            assert result is True
            mock_s3_instance.upload_file_with_metadata.assert_called_once()

    def test_upload_to_s3_no_bucket_configured(self, service, tmp_path):
        """Test S3 upload when bucket is not configured."""
        service.s3_bucket = None
        test_file = tmp_path / "test_file.txt"
        test_file.write_text("test content")

        result = service._upload_to_s3(str(test_file), 'test_file.txt', 'VPC')

        assert result is False

    def test_upload_to_s3_failure(self, service, tmp_path):
        """Test S3 upload failure handling."""
        test_file = tmp_path / "test_file.txt"
        test_file.write_text("test content")

        with patch('app.services.akos_eligibility_service.S3Utils') as mock_s3:
            mock_s3_instance = Mock()
            mock_s3.return_value = mock_s3_instance
            mock_s3_instance.upload_file_with_metadata.side_effect = Exception("S3 upload failed")

            result = service._upload_to_s3(str(test_file), 'test_file.txt', 'VPC')

            assert result is False


class TestUploadToSFTP:
    """Test cases for SFTP upload functionality."""

    def test_upload_to_sftp_skipped_in_local_environment(self, service, tmp_path):
        """Test that SFTP upload is skipped in local environment."""
        test_file = tmp_path / "test_file.txt"
        test_file.write_text("test content")

        # Service fixture uses 'local' environment, so SFTP should be skipped
        result = service.upload_to_sftp(str(test_file), 'test_file.txt')

        assert result is True  # Returns True but skips actual upload

    def test_upload_to_sftp_skipped_in_development_environment(self, temp_config_file, tmp_path):
        """Test that SFTP upload is skipped in development environment."""
        test_file = tmp_path / "test_file.txt"
        test_file.write_text("test content")

        with patch.dict(os.environ, {'API_ENV': 'development'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                with patch('app.services.akos_eligibility_service.SecretsManagerUtils'):
                    service = AKOSEligibilityService(config_path=temp_config_file)
                    result = service.upload_to_sftp(str(test_file), 'test_file.txt')

                    assert result is True  # Returns True but skips actual upload

    def test_upload_to_sftp_skipped_in_qa_environment(self, temp_config_file, tmp_path):
        """Test that SFTP upload is skipped in QA environment."""
        test_file = tmp_path / "test_file.txt"
        test_file.write_text("test content")

        with patch.dict(os.environ, {'API_ENV': 'qa'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                with patch('app.services.akos_eligibility_service.SecretsManagerUtils'):
                    service = AKOSEligibilityService(config_path=temp_config_file)
                    result = service.upload_to_sftp(str(test_file), 'test_file.txt')

                    assert result is True  # Returns True but skips actual upload

    def test_upload_to_sftp_success_in_production(self, temp_config_file, tmp_path):
        """Test successful SFTP upload in production environment."""
        test_file = tmp_path / "test_file.txt"
        test_file.write_text("test content")

        mock_sftp_client = Mock()
        mock_sftp_client.upload_file.return_value = True
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)

        mock_sftp_config = {
            'secret_name': 'test-secret',
            'secret_keys': {
                'host': 'host',
                'username': 'username'
            },
            'sftp_settings': {
                'remote_directory': '/upload/eligibility_from_qualexa',
                'remote_directory_prod': '/upload/eligibility_from_qualexa'
            }
        }

        mock_secrets_data = {
            'host': 'test.sftp.com',
            'username': 'testuser',
            'password': 'testpass'
        }

        with patch.dict(os.environ, {'API_ENV': 'production'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                with patch('app.services.akos_eligibility_service.SecretsManagerUtils') as mock_secrets_class:
                    mock_secrets_manager = Mock()
                    mock_secrets_manager.get_secret.return_value = mock_secrets_data
                    mock_secrets_class.return_value = mock_secrets_manager

                    service = AKOSEligibilityService(config_path=temp_config_file)

                    with patch('app.services.akos_eligibility_service.get_vendor_sftp_config', return_value=mock_sftp_config):
                        with patch('app.services.akos_eligibility_service.create_sftp_client_from_vendor_config', return_value=mock_sftp_client):
                            result = service.upload_to_sftp(str(test_file), 'test_file.txt')

                            assert result is True
                            mock_sftp_client.upload_file.assert_called_once_with(str(test_file), '/upload/eligibility_from_qualexa/test_file.txt')

    def test_upload_to_sftp_no_config_in_production(self, temp_config_file, tmp_path):
        """Test SFTP upload when config is not found in production."""
        test_file = tmp_path / "test_file.txt"
        test_file.write_text("test content")

        with patch.dict(os.environ, {'API_ENV': 'production'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                with patch('app.services.akos_eligibility_service.SecretsManagerUtils'):
                    service = AKOSEligibilityService(config_path=temp_config_file)

                    with patch('app.services.akos_eligibility_service.get_vendor_sftp_config', return_value=None):
                        result = service.upload_to_sftp(str(test_file), 'test_file.txt')

                        assert result is False

    def test_upload_to_sftp_failure_in_production(self, temp_config_file, tmp_path):
        """Test SFTP upload failure handling in production."""
        test_file = tmp_path / "test_file.txt"
        test_file.write_text("test content")

        mock_sftp_client = Mock()
        mock_sftp_client.upload_file.side_effect = Exception("SFTP upload failed")
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)

        mock_sftp_config = {
            'secret_name': 'test-secret',
            'secret_keys': {
                'host': 'host',
                'username': 'username'
            },
            'sftp_settings': {
                'remote_directory': '/upload/eligibility_from_qualexa',
                'remote_directory_prod': '/upload/eligibility_from_qualexa'
            }
        }

        mock_secrets_data = {
            'host': 'test.sftp.com',
            'username': 'testuser',
            'password': 'testpass'
        }

        with patch.dict(os.environ, {'API_ENV': 'production'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                with patch('app.services.akos_eligibility_service.SecretsManagerUtils') as mock_secrets_class:
                    mock_secrets_manager = Mock()
                    mock_secrets_manager.get_secret.return_value = mock_secrets_data
                    mock_secrets_class.return_value = mock_secrets_manager

                    service = AKOSEligibilityService(config_path=temp_config_file)

                    with patch('app.services.akos_eligibility_service.get_vendor_sftp_config', return_value=mock_sftp_config):
                        with patch('app.services.akos_eligibility_service.create_sftp_client_from_vendor_config', return_value=mock_sftp_client):
                            result = service.upload_to_sftp(str(test_file), 'test_file.txt')

                            assert result is False


class TestProcessEligibilityFile:
    """Test cases for processing individual file types."""

    def test_process_eligibility_file_vpc_success_local(self, service, sample_member_data_vpc, tmp_path):
        """Test successful processing of VPC file type in local environment."""
        service.api_env = 'local'
        mock_response = {
            'data': sample_member_data_vpc,
            'pagination': {
                'current_page': 1,
                'total_pages': 1,
                'has_next': False,
                'total': 2,
                'limit': 1000
            }
        }

        with patch.object(service.rest_client, 'fetch_data', return_value=mock_response):
            result = service.process_eligibility_file('VPC', output_dir=str(tmp_path))

            assert result is True

    def test_process_eligibility_file_dpc_success_production(self, service, sample_member_data_dpc, tmp_path):
        """Test successful processing of DPC file type in production environment."""
        service.api_env = 'production'
        mock_response = {
            'data': sample_member_data_dpc,
            'pagination': {
                'current_page': 1,
                'total_pages': 1,
                'has_next': False,
                'total': 1,
                'limit': 1000
            }
        }

        with patch.object(service.rest_client, 'fetch_data', return_value=mock_response):
            with patch.object(service, '_upload_to_s3', return_value=True):
                with patch.object(service, 'upload_to_sftp', return_value=True):
                    result = service.process_eligibility_file('DPC', output_dir=str(tmp_path))

                    assert result is True

    def test_process_eligibility_file_no_data(self, service, tmp_path):
        """Test processing file type with no data."""
        service.api_env = 'local'
        mock_response = {
            'data': [],
            'pagination': {
                'current_page': 1,
                'total_pages': 0,
                'has_next': False,
                'total': 0,
                'limit': 1000
            }
        }

        with patch.object(service.rest_client, 'fetch_data', return_value=mock_response):
            result = service.process_eligibility_file('VPC', output_dir=str(tmp_path))

            # Should still succeed but generate empty file with headers
            assert result is True

    def test_process_eligibility_file_api_error(self, service, tmp_path):
        """Test processing file type when API returns error."""
        with patch.object(service.rest_client, 'fetch_data', side_effect=Exception("API Error")):
            result = service.process_eligibility_file('VPC', output_dir=str(tmp_path))

            assert result is False

    def test_process_eligibility_file_upload_failure_both(self, service, sample_member_data_vpc, tmp_path):
        """Test processing file type when both uploads fail."""
        service.api_env = 'production'
        mock_response = {
            'data': sample_member_data_vpc,
            'pagination': {
                'current_page': 1,
                'total_pages': 1,
                'has_next': False,
                'total': 2,
                'limit': 1000
            }
        }

        with patch.object(service.rest_client, 'fetch_data', return_value=mock_response):
            with patch.object(service, '_upload_to_s3', return_value=False):
                with patch.object(service, 'upload_to_sftp', return_value=False):
                    result = service.process_eligibility_file('VPC', output_dir=str(tmp_path))

                    # Should return False when all uploads fail in non-local environment
                    assert result is False

    def test_process_eligibility_file_sftp_failure_production(self, service, sample_member_data_vpc, tmp_path):
        """Test that job fails in production when SFTP fails, even if S3 succeeds."""
        service.api_env = 'production'
        mock_response = {
            'data': sample_member_data_vpc,
            'pagination': {
                'current_page': 1,
                'total_pages': 1,
                'has_next': False,
                'total': 2,
                'limit': 1000
            }
        }

        with patch.object(service.rest_client, 'fetch_data', return_value=mock_response):
            with patch.object(service, '_upload_to_s3', return_value=True):
                with patch.object(service, 'upload_to_sftp', return_value=False):
                    result = service.process_eligibility_file('VPC', output_dir=str(tmp_path))

                    # Should return False because SFTP is primary delivery in production
                    assert result is False

    def test_process_eligibility_file_s3_failure_sftp_success_production(self, service, sample_member_data_vpc, tmp_path):
        """Test that job fails in production when S3 fails, even if SFTP succeeds (both required)."""
        service.api_env = 'production'
        mock_response = {
            'data': sample_member_data_vpc,
            'pagination': {
                'current_page': 1,
                'total_pages': 1,
                'has_next': False,
                'total': 2,
                'limit': 1000
            }
        }

        with patch.object(service.rest_client, 'fetch_data', return_value=mock_response):
            with patch.object(service, '_upload_to_s3', return_value=False):
                with patch.object(service, 'upload_to_sftp', return_value=True):
                    result = service.process_eligibility_file('VPC', output_dir=str(tmp_path))

                    # Should return False because both S3 and SFTP are required in production
                    assert result is False

    def test_process_eligibility_file_s3_only_dev_environment(self, service, sample_member_data_vpc, tmp_path):
        """Test that job succeeds in dev when S3 succeeds (SFTP is skipped)."""
        service.api_env = 'development'
        mock_response = {
            'data': sample_member_data_vpc,
            'pagination': {
                'current_page': 1,
                'total_pages': 1,
                'has_next': False,
                'total': 2,
                'limit': 1000
            }
        }

        with patch.object(service.rest_client, 'fetch_data', return_value=mock_response):
            with patch.object(service, '_upload_to_s3', return_value=True):
                # SFTP is skipped in dev, so we don't need to mock it
                result = service.process_eligibility_file('VPC', output_dir=str(tmp_path))

                # Should return True because S3 succeeded (SFTP skipped in dev)
                assert result is True


class TestProcessAllFileTypes:
    """Test cases for processing all file types."""

    def test_process_all_file_types_success(self, service, sample_member_data_vpc, sample_member_data_dpc, tmp_path):
        """Test successful processing of all file types."""
        vpc_response = {
            'data': sample_member_data_vpc,
            'pagination': {'current_page': 1, 'total_pages': 1, 'has_next': False, 'total': 2, 'limit': 1000}
        }

        dpc_response = {
            'data': sample_member_data_dpc,
            'pagination': {'current_page': 1, 'total_pages': 1, 'has_next': False, 'total': 1, 'limit': 1000}
        }

        with patch.object(service.rest_client, 'fetch_data', side_effect=[vpc_response, dpc_response]):
            with patch.object(service, '_upload_to_s3', return_value=True):
                result = service.process_all_file_types(output_dir=str(tmp_path))

                assert result == {'VPC': True, 'DPC': True}

    def test_process_all_file_types_vpc_failure(self, service, sample_member_data_dpc, tmp_path):
        """Test processing all file types when VPC fails."""
        dpc_response = {
            'data': sample_member_data_dpc,
            'pagination': {'current_page': 1, 'total_pages': 1, 'has_next': False, 'total': 1, 'limit': 1000}
        }

        with patch.object(service.rest_client, 'fetch_data', side_effect=[Exception("VPC Error"), dpc_response]):
            with patch.object(service, '_upload_to_s3', return_value=True):
                result = service.process_all_file_types(output_dir=str(tmp_path))

                assert result == {'VPC': False, 'DPC': True}

    def test_process_all_file_types_dpc_failure(self, service, sample_member_data_vpc, tmp_path):
        """Test processing all file types when DPC fails."""
        vpc_response = {
            'data': sample_member_data_vpc,
            'pagination': {'current_page': 1, 'total_pages': 1, 'has_next': False, 'total': 2, 'limit': 1000}
        }

        with patch.object(service.rest_client, 'fetch_data', side_effect=[vpc_response, Exception("DPC Error")]):
            with patch.object(service, '_upload_to_s3', return_value=True):
                result = service.process_all_file_types(output_dir=str(tmp_path))

                assert result == {'VPC': True, 'DPC': False}

    def test_process_all_file_types_both_failure(self, service, tmp_path):
        """Test processing all file types when both fail."""
        with patch.object(service.rest_client, 'fetch_data', side_effect=Exception("API Error")):
            result = service.process_all_file_types(output_dir=str(tmp_path))

            assert result == {'VPC': False, 'DPC': False}

    def test_process_all_file_types_with_custom_params(self, service, sample_member_data_vpc, sample_member_data_dpc, tmp_path):
        """Test processing all file types with custom API parameters."""
        vpc_response = {
            'data': sample_member_data_vpc,
            'pagination': {'current_page': 1, 'total_pages': 1, 'has_next': False, 'total': 2, 'limit': 500}
        }

        dpc_response = {
            'data': sample_member_data_dpc,
            'pagination': {'current_page': 1, 'total_pages': 1, 'has_next': False, 'total': 1, 'limit': 500}
        }

        custom_params = {'limit': 500, 'group_id': 'TEST_GROUP'}

        with patch.object(service.rest_client, 'fetch_data', side_effect=[vpc_response, dpc_response]) as mock_fetch:
            with patch.object(service, '_upload_to_s3', return_value=True):
                result = service.process_all_file_types(api_params=custom_params, output_dir=str(tmp_path))

                assert result == {'VPC': True, 'DPC': True}
                # Verify custom params were used
                assert mock_fetch.call_count == 2




class TestFieldValidation:
    """Test cases for field validation constraints (required, max_length)."""

    def test_validate_required_field_with_value(self, service, caplog):
        """Test required field validation with valid value."""
        field_config = {'required': True, 'source': 'External_ID'}
        member = {'External_ID': 'TEST001'}

        service._validate_required_field('TEST001', 'External_ID', field_config, member)

        # No error should be logged
        assert 'Required field' not in caplog.text

    def test_validate_required_field_missing(self, service, caplog):
        """Test required field validation with missing value."""
        field_config = {'required': True, 'source': 'External_ID'}
        member = {'External_ID': ''}

        service._validate_required_field('', 'External_ID', field_config, member)

        # Error should be logged
        assert 'Required field' in caplog.text
        assert 'External_ID' in caplog.text

    def test_validate_required_field_optional(self, service, caplog):
        """Test optional field validation with missing value."""
        field_config = {'required': False, 'source': 'Middle_name'}
        member = {'External_ID': 'TEST001'}

        service._validate_required_field('', 'Middle_name', field_config, member)

        # No error should be logged for optional fields
        assert 'Required field' not in caplog.text

    def test_validate_max_length_within_limit(self, service, caplog):
        """Test max_length validation with value within limit."""
        field_config = {'max_length': 50, 'source': 'First_name'}
        member = {'External_ID': 'TEST001'}

        result = service._validate_max_length('John', 'First_name', field_config, member)

        assert result == 'John'
        assert 'exceeds max_length' not in caplog.text

    def test_validate_max_length_exceeds_limit(self, service, caplog):
        """Test max_length validation with value exceeding limit."""
        field_config = {'max_length': 10, 'source': 'First_name'}
        member = {'External_ID': 'TEST001'}
        long_value = 'A' * 20

        result = service._validate_max_length(long_value, 'First_name', field_config, member)

        assert result == 'A' * 10  # Truncated to max_length
        assert 'exceeds max_length' in caplog.text
        assert '20 > 10' in caplog.text

    def test_validate_max_length_no_limit(self, service, caplog):
        """Test max_length validation when no limit is specified."""
        field_config = {'source': 'First_name'}  # No max_length
        member = {'External_ID': 'TEST001'}
        long_value = 'A' * 100

        result = service._validate_max_length(long_value, 'First_name', field_config, member)

        assert result == long_value  # Not truncated
        assert 'exceeds max_length' not in caplog.text

    def test_validate_max_length_empty_value(self, service):
        """Test max_length validation with empty value."""
        field_config = {'max_length': 10, 'source': 'First_name'}
        member = {'External_ID': 'TEST001'}

        result = service._validate_max_length('', 'First_name', field_config, member)

        assert result == ''

    def test_validate_max_length_state_field(self, service, caplog):
        """Test max_length validation for State field (2 chars)."""
        field_config = {'max_length': 2, 'source': 'State'}
        member = {'External_ID': 'TEST001'}

        # Valid state code
        result = service._validate_max_length('MS', 'State', field_config, member)
        assert result == 'MS'

        # Invalid state code (too long)
        result = service._validate_max_length('MISSISSIPPI', 'State', field_config, member)
        assert result == 'MI'  # Truncated to 2 chars
        assert 'exceeds max_length' in caplog.text

    def test_map_member_data_enforces_required_constraint(self, temp_config_file, caplog):
        """Test that _map_member_data enforces required field constraints."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                service = AKOSEligibilityService(config_path=temp_config_file)

                # Member missing required field
                member = {
                    'External_ID': '',  # Required but empty
                    'First_name': 'John',
                    'Last_name': 'Doe',
                    'DOB': '1980-01-15'
                }

                result = service._map_member_data(member)

                # Should still map the data but log error
                assert result['External_ID'] == ''
                assert 'Required field' in caplog.text

    def test_map_member_data_enforces_max_length_constraint(self, temp_config_file, caplog):
        """Test that _map_member_data enforces max_length constraints."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                service = AKOSEligibilityService(config_path=temp_config_file)

                # Member with field exceeding max_length
                member = {
                    'External_ID': 'TEST001',
                    'First_name': 'A' * 100,  # Exceeds max_length of 50
                    'Last_name': 'Doe',
                    'DOB': '1980-01-15'
                }

                result = service._map_member_data(member)

                # Should truncate the value
                assert len(result['First_name']) <= 50
                assert 'exceeds max_length' in caplog.text

    def test_map_member_data_all_validations(self, temp_config_file, caplog):
        """Test that _map_member_data applies all validations in sequence."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                service = AKOSEligibilityService(config_path=temp_config_file)

                member = {
                    'External_ID': '',  # Required but missing
                    'First_name': 'A' * 100,  # Exceeds max_length
                    'Last_name': 'Doe',
                    'DOB': '01/15/1980',  # Invalid date format (has format field in config)
                    'Effective_Date': '2024-01-01',
                    'gender': 'M',
                    'address_line_1': '',
                    'city': '',
                    'state': '',
                    'zip_code': '',
                    'phone_number': '',
                    'email': '',
                    'Term_Date': '',
                    'GROUP_ID': 'TEST'
                }

                result = service._map_member_data(member)

                # All validations should be applied
                assert 'Required field' in caplog.text  # Required validation
                assert 'exceeds max_length' in caplog.text  # Max length validation
                # Verify multiple validation types were triggered
                assert len(caplog.records) >= 2


class TestDateValidation:
    """Test cases for date format validation."""

    def test_validate_date_format_valid_date(self, service):
        """Test validation with valid date format."""
        result = service._validate_date_format('2024-01-15', 'DOB')
        assert result is True

    def test_validate_date_format_empty_value(self, service):
        """Test validation with empty value (should pass)."""
        result = service._validate_date_format('', 'DOB')
        assert result is True

    def test_validate_date_format_none_value(self, service):
        """Test validation with None value (should pass)."""
        result = service._validate_date_format(None, 'DOB')
        assert result is True

    def test_validate_date_format_invalid_format(self, service):
        """Test validation with invalid date format."""
        result = service._validate_date_format('01/15/2024', 'DOB')
        assert result is False

    def test_validate_date_format_invalid_date(self, service):
        """Test validation with invalid calendar date."""
        result = service._validate_date_format('2024-02-30', 'DOB')
        assert result is False

    def test_validate_date_format_invalid_month(self, service):
        """Test validation with invalid month."""
        result = service._validate_date_format('2024-13-01', 'DOB')
        assert result is False

    def test_validate_date_format_invalid_day(self, service):
        """Test validation with invalid day."""
        result = service._validate_date_format('2024-01-32', 'DOB')
        assert result is False

    def test_validate_date_format_wrong_separator(self, service):
        """Test validation with wrong separator."""
        result = service._validate_date_format('2024/01/15', 'DOB')
        assert result is False

    def test_validate_date_format_incomplete_date(self, service):
        """Test validation with incomplete date."""
        result = service._validate_date_format('2024-01', 'DOB')
        assert result is False

    def test_map_member_data_with_valid_dates(self, temp_config_file):
        """Test mapping member data with valid date fields."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                service = AKOSEligibilityService(config_path=temp_config_file)

                member = {
                    'External_ID': 'TEST001',
                    'First_name': 'John',
                    'Last_name': 'Doe',
                    'DOB': '1980-01-15',
                    'Effective_Date': '2024-01-01',
                    'Term_Date': '2024-12-31'
                }

                result = service._map_member_data(member)

                assert result['DOB'] == '1980-01-15'
                assert result['Effective_Date'] == '2024-01-01'
                assert result['Term_Date'] == '2024-12-31'

    def test_map_member_data_with_invalid_dates(self, temp_config_file):
        """Test mapping member data with invalid date fields - invalid dates are kept."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                service = AKOSEligibilityService(config_path=temp_config_file)

                member = {
                    'External_ID': 'TEST002',
                    'First_name': 'Jane',
                    'Last_name': 'Smith',
                    'DOB': '01/15/1980',  # Invalid format
                    'Effective_Date': '2024-02-30',  # Invalid date
                    'Term_Date': ''
                }

                result = service._map_member_data(member)

                # Invalid dates are kept (validation logs errors but doesn't reject data)
                assert result['DOB'] == '01/15/1980'
                assert result['Effective_Date'] == '2024-02-30'
                assert result['Term_Date'] == ''

    def test_map_member_data_with_empty_dates(self, temp_config_file):
        """Test mapping member data with empty date fields."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.services.akos_eligibility_service.RestClient'):
                service = AKOSEligibilityService(config_path=temp_config_file)

                member = {
                    'External_ID': 'TEST003',
                    'First_name': 'Bob',
                    'Last_name': 'Johnson',
                    'DOB': '1975-06-20',
                    'Effective_Date': '2024-01-01',
                    'Term_Date': ''  # Empty is valid
                }

                result = service._map_member_data(member)

                assert result['DOB'] == '1975-06-20'
                assert result['Effective_Date'] == '2024-01-01'
                assert result['Term_Date'] == ''
