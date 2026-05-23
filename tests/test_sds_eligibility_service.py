"""
Unit tests for SDS Eligibility Service.

This module contains comprehensive tests for the SDSEligibilityService class,
including API data fetching, file generation, S3/SFTP uploads, and error handling.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch, mock_open, call

import pytest

from app.services.sds_eligibility_service import SDSEligibilityService


class TestSDSEligibilityServiceInitialization(unittest.TestCase):
    """Test cases for SDSEligibilityService initialization."""

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development', 'COREAPI_BASE_URL': 'http://test-api.com'})
    def test_initialization_with_default_config(self, mock_rest_client, mock_secrets):
        """Test service initialization with default configuration path."""
        sample_config = {
            "fileFormat": "pipe_delimited",
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "SDS_Eligibility_{date}",
            "field_mappings": {}
        }
        
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            service = SDSEligibilityService()
            
            assert service.api_env == 'development'
            assert service.core_api_base_url == 'http://test-api.com'
            assert service.layout_config == sample_config
            mock_rest_client.assert_called_once_with(base_url='http://test-api.com')

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_initialization_with_custom_config_path(self, mock_rest_client, mock_secrets):
        """Test service initialization with custom configuration path."""
        custom_config_path = "/custom/path/config.json"
        sample_config = {"delimiter": "|"}
        
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            service = SDSEligibilityService(config_path=custom_config_path)
            
            assert service.config_path == custom_config_path
            assert service.api_env == 'production'

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    def test_initialization_missing_config_file(self, mock_rest_client, mock_secrets):
        """Test service initialization with missing configuration file."""
        with patch('builtins.open', side_effect=FileNotFoundError("Config not found")):
            with pytest.raises(FileNotFoundError):
                SDSEligibilityService()

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    def test_initialization_invalid_json_config(self, mock_rest_client, mock_secrets):
        """Test service initialization with invalid JSON configuration."""
        with patch('builtins.open', mock_open(read_data="invalid json {")):
            with pytest.raises(json.JSONDecodeError):
                SDSEligibilityService()

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket'})
    def test_initialization_with_s3_bucket(self, mock_rest_client, mock_secrets):
        """Test service initialization with S3 bucket configured."""
        sample_config = {"delimiter": "|"}
        
        with patch('builtins.open', mock_open(read_data=json.dumps(sample_config))):
            service = SDSEligibilityService()
            
            assert service.s3_bucket == 'test-bucket'


class TestSDSEligibilityServiceFetchMemberData(unittest.TestCase):
    """Test cases for fetch_member_data method."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.sample_config = {
            "delimiter": "|",
            "fileNameTemplate": "SDS_Eligibility_{date}",
            "field_mappings": {}
        }

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_fetch_member_data_single_page(self, mock_rest_client_class, mock_secrets):
        """Test fetching member data with single page response."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()
            
            mock_response = {
                'data': [
                    {'Member_ID': '12345', 'Member_First_Name': 'John', 'Member_Last_Name': 'Doe'},
                    {'Member_ID': '67890', 'Member_First_Name': 'Jane', 'Member_Last_Name': 'Smith'}
                ],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 2}
            }
            
            service.rest_client.fetch_data = Mock(return_value=mock_response)
            
            result = service.fetch_member_data()
            
            assert len(result) == 2
            assert result[0]['Member_ID'] == '12345'
            assert result[1]['Member_ID'] == '67890'
            service.rest_client.fetch_data.assert_called_once()

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_fetch_member_data_multiple_pages(self, mock_rest_client_class, mock_secrets):
        """Test fetching member data with multiple pages."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()
            
            # Mock responses for 3 pages
            page1_response = {
                'data': [{'Member_ID': f'ID{i}'} for i in range(1000)],
                'pagination': {'pages': 3, 'page': 1, 'limit': 1000, 'total': 2500}
            }
            page2_response = {
                'data': [{'Member_ID': f'ID{i}'} for i in range(1000, 2000)],
                'pagination': {'pages': 3, 'page': 2, 'limit': 1000, 'total': 2500}
            }
            page3_response = {
                'data': [{'Member_ID': f'ID{i}'} for i in range(2000, 2500)],
                'pagination': {'pages': 3, 'page': 3, 'limit': 1000, 'total': 2500}
            }

            service.rest_client.fetch_data = Mock(side_effect=[page1_response, page2_response, page3_response])

            result = service.fetch_member_data()

            assert len(result) == 2500
            assert service.rest_client.fetch_data.call_count == 3

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_fetch_member_data_empty_response(self, mock_rest_client_class, mock_secrets):
        """Test fetching member data with empty response."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_response = {
                'data': [],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 0}
            }

            service.rest_client.fetch_data = Mock(return_value=mock_response)

            result = service.fetch_member_data()

            assert len(result) == 0
            assert result == []

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_fetch_member_data_no_data_key(self, mock_rest_client_class, mock_secrets):
        """Test fetching member data when response has no 'data' key."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_response = {
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 0}
            }

            service.rest_client.fetch_data = Mock(return_value=mock_response)

            result = service.fetch_member_data()

            assert len(result) == 0

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_fetch_member_data_api_error(self, mock_rest_client_class, mock_secrets):
        """Test fetching member data when API raises an error."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            service.rest_client.fetch_data = Mock(side_effect=Exception("API Error"))

            # Service catches exceptions and returns empty list
            result = service.fetch_member_data()

            assert result == []

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_fetch_member_data_with_custom_params(self, mock_rest_client_class, mock_secrets):
        """Test fetching member data with custom parameters."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_response = {
                'data': [{'Member_ID': '12345'}],
                'pagination': {'pages': 1, 'page': 1, 'limit': 500, 'total': 1}
            }

            service.rest_client.fetch_data = Mock(return_value=mock_response)

            custom_params = {'limit': 500, 'group_id': 'TEST_GROUP'}
            result = service.fetch_member_data(params=custom_params)

            assert len(result) == 1
            service.rest_client.fetch_data.assert_called_once()
            call_args = service.rest_client.fetch_data.call_args
            assert call_args[1]['params']['limit'] == 500
            assert call_args[1]['params']['group_id'] == 'TEST_GROUP'

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_fetch_member_data_invalid_response_format(self, mock_rest_client_class, mock_secrets):
        """Test fetching member data with invalid response format."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            # Return a list instead of dict
            service.rest_client.fetch_data = Mock(return_value=[])

            result = service.fetch_member_data()

            assert result == []

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_fetch_member_data_safety_limit(self, mock_rest_client_class, mock_secrets):
        """Test fetching member data hits safety limit."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            # Mock response with full page (1000 records) to continue pagination
            mock_response = {
                'data': [{'Member_ID': f'ID{i}'} for i in range(1000)],  # Full page
                'pagination': {'pages': 2000, 'page': 1, 'limit': 1000, 'total': 2000000}
            }

            service.rest_client.fetch_data = Mock(return_value=mock_response)

            result = service.fetch_member_data()

            # Should stop at safety limit of 1000 pages
            assert service.rest_client.fetch_data.call_count == 1000


class TestSDSEligibilityServiceHelperMethods(unittest.TestCase):
    """Test cases for helper methods."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.sample_config = {
            "delimiter": "|",
            "fileNameTemplate": "SDS_Eligibility_{date}",
            "field_mappings": {
                "Member_ID": {"source": "Member_ID", "required": True},
                "Member_First_Name": {"source": "Member_First_Name", "required": True}
            }
        }

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_initialize_fetch_params_with_none(self, mock_rest_client, mock_secrets):
        """Test _initialize_fetch_params with None params."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            result = service._initialize_fetch_params(None)

            assert result is not None
            assert result['limit'] == 1000

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_initialize_fetch_params_with_existing_limit(self, mock_rest_client, mock_secrets):
        """Test _initialize_fetch_params with existing limit."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            params = {'limit': 500}
            result = service._initialize_fetch_params(params)

            assert result['limit'] == 500

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_is_last_page_by_page_number(self, mock_rest_client, mock_secrets):
        """Test _is_last_page when current page equals total pages."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            result = service._is_last_page(3, 3, [{'id': '1'}], 1000)

            assert result is True

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_is_last_page_by_member_count(self, mock_rest_client, mock_secrets):
        """Test _is_last_page when page has fewer members than limit."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            page_members = [{'id': str(i)} for i in range(500)]
            result = service._is_last_page(2, 5, page_members, 1000)

            assert result is True

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_is_last_page_not_last(self, mock_rest_client, mock_secrets):
        """Test _is_last_page when not on last page."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            page_members = [{'id': str(i)} for i in range(1000)]
            result = service._is_last_page(2, 5, page_members, 1000)

            assert result is False


class TestSDSEligibilityServiceFileGeneration(unittest.TestCase):
    """Test cases for file generation methods."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.sample_config = {
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "SDS_Eligibility_{date}",
            "field_mappings": {
                "Member_ID": {"source": "Member_ID", "required": True},
                "Member_First_Name": {"source": "first_name", "required": True},
                "Member_Last_Name": {"source": "last_name", "required": True}
            }
        }

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_transform_member_data(self, mock_rest_client, mock_secrets):
        """Test _transform_member_data returns data as-is."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            member = {'Member_ID': '12345', 'first_name': 'John'}
            result = service._transform_member_data(member)

            assert result == member

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    @patch('app.services.sds_eligibility_service.datetime')
    def test_generate_filename(self, mock_datetime, mock_rest_client, mock_secrets):
        """Test _generate_filename creates correct filename."""
        mock_datetime.now.return_value.strftime.return_value = '20240101'

        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            filename = service._generate_filename()

            assert filename == 'SDS_Eligibility_20240101.txt'

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_generate_file_content_with_header(self, mock_rest_client, mock_secrets):
        """Test _generate_file_content with header."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            members = [
                {'Member_ID': '12345', 'first_name': 'John', 'last_name': 'Doe'},
                {'Member_ID': '67890', 'first_name': 'Jane', 'last_name': 'Smith'}
            ]

            content = service._generate_file_content(members)

            lines = content.split('\n')
            assert len(lines) == 3  # Header + 2 data rows
            assert lines[0] == 'Member_ID|Member_First_Name|Member_Last_Name'
            assert lines[1] == '12345|John|Doe'
            assert lines[2] == '67890|Jane|Smith'

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_generate_file_content_without_header(self, mock_rest_client, mock_secrets):
        """Test _generate_file_content without header."""
        config_no_header = self.sample_config.copy()
        config_no_header['hasHeader'] = False

        with patch('builtins.open', mock_open(read_data=json.dumps(config_no_header))):
            service = SDSEligibilityService()

            members = [{'Member_ID': '12345', 'first_name': 'John', 'last_name': 'Doe'}]

            content = service._generate_file_content(members)

            lines = content.split('\n')
            assert len(lines) == 1  # Only data row
            assert lines[0] == '12345|John|Doe'

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_generate_file_content_with_none_values(self, mock_rest_client, mock_secrets):
        """Test _generate_file_content handles None values."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            members = [{'Member_ID': '12345', 'first_name': None, 'last_name': 'Doe'}]

            content = service._generate_file_content(members)

            lines = content.split('\n')
            assert lines[1] == '12345||Doe'

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_generate_file_content_with_missing_fields(self, mock_rest_client, mock_secrets):
        """Test _generate_file_content handles missing fields."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            members = [{'Member_ID': '12345'}]  # Missing first_name and last_name

            content = service._generate_file_content(members)

            lines = content.split('\n')
            assert lines[1] == '12345||'


class TestSDSEligibilityServiceS3Upload(unittest.TestCase):
    """Test cases for S3 upload functionality."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.sample_config = {"delimiter": "|", "field_mappings": {}}

    @patch('app.services.sds_eligibility_service.S3Utils')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'})
    def test_upload_to_s3_success(self, mock_rest_client, mock_secrets, mock_s3_utils):
        """Test successful S3 upload."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_s3_instance = MagicMock()
            mock_s3_instance.upload_file_with_metadata.return_value = 's3://test-bucket/sds/eligibility/test.txt'
            mock_s3_utils.return_value = mock_s3_instance

            result = service._upload_to_s3('/tmp/test.txt', 'test.txt')

            assert result is True
            mock_s3_instance.upload_file_with_metadata.assert_called_once()

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_upload_to_s3_no_bucket(self, mock_rest_client, mock_secrets):
        """Test S3 upload when bucket is not configured."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()
            service.s3_bucket = None

            result = service._upload_to_s3('/tmp/test.txt', 'test.txt')

            assert result is False

    @patch('app.services.sds_eligibility_service.S3Utils')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'})
    def test_upload_to_s3_failure(self, mock_rest_client, mock_secrets, mock_s3_utils):
        """Test S3 upload failure."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_s3_instance = MagicMock()
            mock_s3_instance.upload_file_with_metadata.side_effect = Exception("S3 Error")
            mock_s3_utils.return_value = mock_s3_instance

            result = service._upload_to_s3('/tmp/test.txt', 'test.txt')

            assert result is False


class TestSDSEligibilityServiceSFTPUpload(unittest.TestCase):
    """Test cases for SFTP upload functionality."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.sample_config = {"delimiter": "|", "field_mappings": {}}

    @patch('app.services.sds_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.sds_eligibility_service.create_sftp_client_from_vendor_config')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_initialize_sftp_client_success(self, mock_rest_client, mock_secrets_class,
                                           mock_create_sftp, mock_get_config):
        """Test successful SFTP client initialization."""
        vendor_config = {
            'secret_name': 'sds-sftp-cred',
            'sftp_settings': {'port': 22}
        }
        mock_get_config.return_value = vendor_config

        mock_secrets_instance = MagicMock()
        mock_secrets_instance.get_secret.return_value = {'host': 'test.com', 'username': 'user', 'password': 'pass'}
        mock_secrets_class.return_value = mock_secrets_instance

        mock_sftp_client = MagicMock()
        mock_create_sftp.return_value = mock_sftp_client

        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()
            service._initialize_sftp_client()

            assert service.sftp_client is not None
            mock_sftp_client.connect.assert_called_once()

    @patch('app.services.sds_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_initialize_sftp_client_no_config(self, mock_rest_client, mock_secrets_class, mock_get_config):
        """Test SFTP client initialization with no config."""
        mock_get_config.return_value = None

        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            with pytest.raises(Exception):
                service._initialize_sftp_client()

    @patch('app.services.sds_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_upload_to_sftp_success(self, mock_rest_client, mock_secrets_class, mock_get_config):
        """Test successful SFTP upload."""
        vendor_config = {
            'secret_name': 'sds-sftp-cred',
            'sftp_settings': {'remote_directory': '/test/', 'remote_directory_prod': '/test/', 'port': 22}
        }
        mock_get_config.return_value = vendor_config

        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_sftp_client = MagicMock()
            service.sftp_client = mock_sftp_client

            result = service.upload_to_sftp('/tmp/test.txt', 'test.txt')

            assert result is True
            mock_sftp_client.upload_file.assert_called_once_with('/tmp/test.txt', '/test/test.txt')

    @patch('app.services.sds_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.sds_eligibility_service.create_sftp_client_from_vendor_config')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_upload_to_sftp_initializes_client(self, mock_rest_client, mock_secrets_class,
                                               mock_create_sftp, mock_get_config):
        """Test SFTP upload initializes client if not present."""
        vendor_config = {
            'secret_name': 'sds-sftp-cred',
            'sftp_settings': {'remote_directory': '/test/', 'port': 22}
        }
        mock_get_config.return_value = vendor_config

        mock_secrets_instance = MagicMock()
        mock_secrets_instance.get_secret.return_value = {'host': 'test.com'}
        mock_secrets_class.return_value = mock_secrets_instance

        mock_sftp_client = MagicMock()
        mock_create_sftp.return_value = mock_sftp_client

        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            result = service.upload_to_sftp('/tmp/test.txt', 'test.txt')

            assert result is True
            mock_sftp_client.connect.assert_called_once()

    @patch('app.services.sds_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_upload_to_sftp_failure(self, mock_rest_client, mock_secrets_class, mock_get_config):
        """Test SFTP upload failure."""
        vendor_config = {
            'secret_name': 'sds-sftp-cred',
            'sftp_settings': {'remote_directory': '/test/', 'port': 22}
        }
        mock_get_config.return_value = vendor_config

        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_sftp_client = MagicMock()
            mock_sftp_client.upload_file.side_effect = Exception("SFTP Error")
            service.sftp_client = mock_sftp_client

            result = service.upload_to_sftp('/tmp/test.txt', 'test.txt')

            assert result is False

    @patch('app.services.sds_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_get_sftp_remote_directory_development(self, mock_rest_client, mock_secrets, mock_get_config):
        """Test getting SFTP remote directory for development environment."""
        vendor_config = {
            'sftp_settings': {
                'remote_directory': '/test/',
                'remote_directory_prod': '/prod/'
            }
        }
        mock_get_config.return_value = vendor_config

        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            directory = service._get_sftp_remote_directory()

            assert directory == '/test/'

    @patch('app.services.sds_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_get_sftp_remote_directory_production(self, mock_rest_client, mock_secrets, mock_get_config):
        """Test getting SFTP remote directory for production environment."""
        vendor_config = {
            'sftp_settings': {
                'remote_directory': '/test/',
                'remote_directory_prod': '/prod/'
            }
        }
        mock_get_config.return_value = vendor_config

        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            directory = service._get_sftp_remote_directory()

            assert directory == '/prod/'


class TestSDSEligibilityServiceEnvironmentHandling(unittest.TestCase):
    """Test cases for environment-specific file handling."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.sample_config = {"delimiter": "|", "field_mappings": {}}

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'local'})
    def test_handle_local_environment(self, mock_rest_client, mock_secrets):
        """Test file handling in local environment."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            result = service._handle_local_environment('/tmp/test.txt')

            assert result is True

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'})
    def test_handle_development_environment_success(self, mock_rest_client, mock_secrets):
        """Test file handling in development environment with successful S3 upload."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            with patch.object(service, '_upload_to_s3', return_value=True):
                with patch.object(service, '_cleanup_local_file'):
                    result = service._handle_development_environment('/tmp/test.txt', 'test.txt')

                    assert result is True
                    service._cleanup_local_file.assert_called_once_with('/tmp/test.txt')

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'})
    def test_handle_development_environment_failure(self, mock_rest_client, mock_secrets):
        """Test file handling in development environment with failed S3 upload."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            with patch.object(service, '_upload_to_s3', return_value=False):
                result = service._handle_development_environment('/tmp/test.txt', 'test.txt')

                assert result is False

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'})
    def test_handle_production_environment_both_success(self, mock_rest_client, mock_secrets):
        """Test file handling in production with both S3 and SFTP success."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            with patch.object(service, '_upload_to_s3', return_value=True):
                with patch.object(service, 'upload_to_sftp', return_value=True):
                    with patch.object(service, '_cleanup_local_file'):
                        result = service._handle_production_environment('/tmp/test.txt', 'test.txt')

                        assert result is True
                        service._cleanup_local_file.assert_called_once_with('/tmp/test.txt')

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'})
    def test_handle_production_environment_partial_success(self, mock_rest_client, mock_secrets):
        """Test file handling in production with partial success (S3 success, SFTP fail)."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            with patch.object(service, '_upload_to_s3', return_value=True):
                with patch.object(service, 'upload_to_sftp', return_value=False):
                    result = service._handle_production_environment('/tmp/test.txt', 'test.txt')

                    # Should return False if both uploads didn't succeed
                    assert result is False

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'})
    def test_handle_production_environment_both_fail(self, mock_rest_client, mock_secrets):
        """Test file handling in production with both uploads failing."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            with patch.object(service, '_upload_to_s3', return_value=False):
                with patch.object(service, 'upload_to_sftp', return_value=False):
                    result = service._handle_production_environment('/tmp/test.txt', 'test.txt')

                    assert result is False

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_handle_production_environment_disconnects_sftp(self, mock_rest_client, mock_secrets):
        """Test that production environment handler disconnects SFTP client."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_sftp_client = MagicMock()
            service.sftp_client = mock_sftp_client

            with patch.object(service, '_upload_to_s3', return_value=True):
                with patch.object(service, 'upload_to_sftp', return_value=True):
                    with patch.object(service, '_cleanup_local_file'):
                        service._handle_production_environment('/tmp/test.txt', 'test.txt')

                        mock_sftp_client.disconnect.assert_called_once()
                        assert service.sftp_client is None

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'local'})
    def test_handle_file_upload_by_environment_local(self, mock_rest_client, mock_secrets):
        """Test routing to local environment handler."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            with patch.object(service, '_handle_local_environment', return_value=True) as mock_handler:
                result = service._handle_file_upload_by_environment('/tmp/test.txt', 'test.txt')

                assert result is True
                mock_handler.assert_called_once_with('/tmp/test.txt')

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_handle_file_upload_by_environment_development(self, mock_rest_client, mock_secrets):
        """Test routing to development environment handler."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            with patch.object(service, '_handle_development_environment', return_value=True) as mock_handler:
                result = service._handle_file_upload_by_environment('/tmp/test.txt', 'test.txt')

                assert result is True
                mock_handler.assert_called_once_with('/tmp/test.txt', 'test.txt')

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_handle_file_upload_by_environment_production(self, mock_rest_client, mock_secrets):
        """Test routing to production environment handler."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            with patch.object(service, '_handle_production_environment', return_value=True) as mock_handler:
                result = service._handle_file_upload_by_environment('/tmp/test.txt', 'test.txt')

                assert result is True
                mock_handler.assert_called_once_with('/tmp/test.txt', 'test.txt')


class TestSDSEligibilityServiceCleanup(unittest.TestCase):
    """Test cases for cleanup functionality."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.sample_config = {"delimiter": "|", "field_mappings": {}}

    @patch('app.services.sds_eligibility_service.os.remove')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_cleanup_local_file_success(self, mock_rest_client, mock_secrets, mock_remove):
        """Test successful local file cleanup."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            service._cleanup_local_file('/tmp/test.txt')

            mock_remove.assert_called_once_with('/tmp/test.txt')

    @patch('app.services.sds_eligibility_service.os.remove')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_cleanup_local_file_failure(self, mock_rest_client, mock_secrets, mock_remove):
        """Test local file cleanup failure."""
        mock_remove.side_effect = Exception("File not found")

        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            # Should not raise exception
            service._cleanup_local_file('/tmp/test.txt')


class TestSDSEligibilityServiceGenerateAndWriteFile(unittest.TestCase):
    """Test cases for file generation and writing."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.sample_config = {
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "SDS_Eligibility_{date}",
            "field_mappings": {
                "Member_ID": {"source": "Member_ID", "required": True}
            }
        }

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_generate_and_write_file_success(self, mock_rest_client, mock_secrets):
        """Test successful file generation and writing."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))) as mock_file:
            service = SDSEligibilityService()

            mock_response = {
                'data': [{'Member_ID': '12345'}],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 1}
            }
            service.rest_client.fetch_data = Mock(return_value=mock_response)

            with tempfile.TemporaryDirectory() as temp_dir:
                with patch('app.services.sds_eligibility_service.datetime') as mock_datetime:
                    mock_datetime.now.return_value.strftime.return_value = '20240101'

                    file_path, filename = service._generate_and_write_file(None, temp_dir)

                    assert filename == 'SDS_Eligibility_20240101.txt'
                    assert temp_dir in file_path

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_generate_and_write_file_no_data(self, mock_rest_client, mock_secrets):
        """Test file generation with no member data."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_response = {
                'data': [],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 0}
            }
            service.rest_client.fetch_data = Mock(return_value=mock_response)

            with tempfile.TemporaryDirectory() as temp_dir:
                with pytest.raises(ValueError, match="No member data received from API"):
                    service._generate_and_write_file(None, temp_dir)

    @patch('app.services.sds_eligibility_service.Path')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_generate_and_write_file_creates_directory(self, mock_rest_client, mock_secrets, mock_path):
        """Test that file generation creates output directory."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_response = {
                'data': [{'Member_ID': '12345'}],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 1}
            }
            service.rest_client.fetch_data = Mock(return_value=mock_response)

            mock_path_instance = MagicMock()
            mock_path.return_value = mock_path_instance

            with patch('app.services.sds_eligibility_service.datetime') as mock_datetime:
                mock_datetime.now.return_value.strftime.return_value = '20240101'

                try:
                    service._generate_and_write_file(None, '/tmp/output')
                except:
                    pass  # We're just testing directory creation

                mock_path_instance.mkdir.assert_called_once_with(parents=True, exist_ok=True)


class TestSDSEligibilityServiceProcessEligibilityFile(unittest.TestCase):
    """Test cases for main process_eligibility_file method."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.sample_config = {
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "SDS_Eligibility_{date}",
            "field_mappings": {
                "Member_ID": {"source": "Member_ID", "required": True}
            }
        }

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'local'})
    def test_process_eligibility_file_local_success(self, mock_rest_client, mock_secrets):
        """Test successful eligibility file processing in local environment."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_response = {
                'data': [{'Member_ID': '12345'}],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 1}
            }
            service.rest_client.fetch_data = Mock(return_value=mock_response)

            with tempfile.TemporaryDirectory() as temp_dir:
                result = service.process_eligibility_file(output_dir=temp_dir)

                assert result is True

    @patch('app.services.sds_eligibility_service.S3Utils')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'})
    def test_process_eligibility_file_development_success(self, mock_rest_client, mock_secrets, mock_s3):
        """Test successful eligibility file processing in development environment."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_response = {
                'data': [{'Member_ID': '12345'}],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 1}
            }
            service.rest_client.fetch_data = Mock(return_value=mock_response)

            mock_s3_instance = MagicMock()
            mock_s3_instance.upload_file_with_metadata.return_value = 's3://test-bucket/file.txt'
            mock_s3.return_value = mock_s3_instance

            with tempfile.TemporaryDirectory() as temp_dir:
                with patch('app.services.sds_eligibility_service.os.remove'):
                    result = service.process_eligibility_file(output_dir=temp_dir)

                    assert result is True

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'local'})
    def test_process_eligibility_file_no_data(self, mock_rest_client, mock_secrets):
        """Test eligibility file processing with no member data."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_response = {
                'data': [],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 0}
            }
            service.rest_client.fetch_data = Mock(return_value=mock_response)

            with tempfile.TemporaryDirectory() as temp_dir:
                result = service.process_eligibility_file(output_dir=temp_dir)

                assert result is False

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'local'})
    def test_process_eligibility_file_exception(self, mock_rest_client, mock_secrets):
        """Test eligibility file processing with exception."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            service.rest_client.fetch_data = Mock(side_effect=Exception("API Error"))

            with tempfile.TemporaryDirectory() as temp_dir:
                result = service.process_eligibility_file(output_dir=temp_dir)

                assert result is False

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'local'})
    def test_process_eligibility_file_with_custom_params(self, mock_rest_client, mock_secrets):
        """Test eligibility file processing with custom API parameters."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_response = {
                'data': [{'Member_ID': '12345'}],
                'pagination': {'pages': 1, 'page': 1, 'limit': 500, 'total': 1}
            }
            service.rest_client.fetch_data = Mock(return_value=mock_response)

            custom_params = {'limit': 500, 'group_id': 'TEST_GROUP'}

            with tempfile.TemporaryDirectory() as temp_dir:
                result = service.process_eligibility_file(api_params=custom_params, output_dir=temp_dir)

                assert result is True


class TestSDSEligibilityServiceEdgeCases(unittest.TestCase):
    """Test cases for edge cases and error scenarios."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.sample_config = {
            "delimiter": "|",
            "hasHeader": True,
            "fileNameTemplate": "SDS_Eligibility_{date}",
            "field_mappings": {
                "Member_ID": {"source": "Member_ID", "required": True}
            }
        }

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_fetch_single_page_with_none_response(self, mock_rest_client, mock_secrets):
        """Test _fetch_single_page returns None for invalid response."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            service.rest_client.fetch_data = Mock(return_value="invalid")

            result = service._fetch_single_page({'limit': 1000}, 1)

            assert result is None

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_fetch_single_page_valid_response(self, mock_rest_client, mock_secrets):
        """Test _fetch_single_page returns valid response."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_response = {
                'data': [{'Member_ID': '12345'}],
                'pagination': {'pages': 1, 'page': 1}
            }
            service.rest_client.fetch_data = Mock(return_value=mock_response)

            result = service._fetch_single_page({'limit': 1000}, 1)

            assert result == mock_response

    @patch('app.services.sds_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'local'})
    def test_get_sftp_remote_directory_adds_trailing_slash(self, mock_rest_client, mock_secrets, mock_get_config):
        """Test that _get_sftp_remote_directory adds trailing slash if missing."""
        vendor_config = {
            'sftp_settings': {
                'remote_directory': '/test'  # No trailing slash
            }
        }
        mock_get_config.return_value = vendor_config

        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            directory = service._get_sftp_remote_directory()

            assert directory == '/test/'

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_generate_file_content_with_custom_delimiter(self, mock_rest_client, mock_secrets):
        """Test file content generation with custom delimiter."""
        custom_config = {
            "delimiter": ",",
            "hasHeader": True,
            "fileNameTemplate": "SDS_Eligibility_{date}",
            "field_mappings": {
                "Member_ID": {"source": "Member_ID", "required": True},
                "First_Name": {"source": "first_name", "required": True}
            }
        }

        with patch('builtins.open', mock_open(read_data=json.dumps(custom_config))):
            service = SDSEligibilityService()

            members = [{'Member_ID': '12345', 'first_name': 'John'}]
            content = service._generate_file_content(members)

            # Check that comma delimiter is used
            lines = content.split('\n')
            assert ',' in lines[0]  # Header should have comma
            assert ',' in lines[1]  # Data should have comma
            assert '|' not in content

    @patch('app.services.sds_eligibility_service.S3Utils')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'})
    def test_upload_to_s3_with_metadata(self, mock_rest_client, mock_secrets, mock_s3_utils):
        """Test S3 upload includes correct metadata."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            mock_s3_instance = MagicMock()
            mock_s3_utils.return_value = mock_s3_instance

            service._upload_to_s3('/tmp/test.txt', 'test.txt')

            # Verify metadata was passed
            call_args = mock_s3_instance.upload_file_with_metadata.call_args
            assert 'metadata' in call_args[1]
            metadata = call_args[1]['metadata']
            assert metadata['environment'] == 'development'
            assert metadata['vendor'] == 'sds'
            assert metadata['file_type'] == 'eligibility'

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_fetch_member_data_page_with_less_than_limit(self, mock_rest_client, mock_secrets):
        """Test fetch stops when page has fewer records than limit."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            # First page has 500 records (less than limit of 1000)
            mock_response = {
                'data': [{'Member_ID': f'ID{i}'} for i in range(500)],
                'pagination': {'pages': 2, 'page': 1, 'limit': 1000, 'total': 500}
            }

            service.rest_client.fetch_data = Mock(return_value=mock_response)

            result = service.fetch_member_data()

            # Should only call once since page has fewer records than limit
            assert len(result) == 500
            assert service.rest_client.fetch_data.call_count == 1

    @patch('app.services.sds_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'})
    def test_production_environment_no_cleanup_on_partial_failure(self, mock_rest_client, mock_secrets, mock_get_config):
        """Test production environment doesn't cleanup file on partial failure."""
        vendor_config = {
            'sftp_settings': {'remote_directory': '/test/'}
        }
        mock_get_config.return_value = vendor_config

        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            with patch.object(service, '_upload_to_s3', return_value=True):
                with patch.object(service, 'upload_to_sftp', return_value=False):
                    with patch.object(service, '_cleanup_local_file') as mock_cleanup:
                        service._handle_production_environment('/tmp/test.txt', 'test.txt')

                        # Should not cleanup if not all uploads succeeded
                        mock_cleanup.assert_not_called()

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {})
    def test_initialization_with_default_environment(self, mock_rest_client, mock_secrets):
        """Test service initialization with default environment when not set."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            # Should default to 'production'
            assert service.api_env == 'production'

    @patch('app.services.sds_eligibility_service.SecretsManagerUtils')
    @patch('app.services.sds_eligibility_service.RestClient')
    @patch.dict(os.environ, {})
    def test_initialization_with_default_base_url(self, mock_rest_client, mock_secrets):
        """Test service initialization with default base URL when not set."""
        with patch('builtins.open', mock_open(read_data=json.dumps(self.sample_config))):
            service = SDSEligibilityService()

            # Should default to localhost
            assert service.core_api_base_url == 'http://localhost:3000'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])

