"""
Comprehensive test suite for Cervey Eligibility Service.

This module contains tests for the CerveyEligibilityService class,
covering API integration, file uploads, and end-to-end processing.
"""

import os
import sys
import pytest
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock, call

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.services.cervey_eligibility_service import CerveyEligibilityService, run_cervey_eligibility_job
from app.utils.sftp_util import SFTPError


class TestCerveyEligibilityServiceInit:
    """Test cases for CerveyEligibilityService initialization."""

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_init_default_config(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test initialization with default configuration."""
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'COREAPI_BASE_URL': 'http://localhost:3000',
            'S3_BUCKET': 'test-bucket'
        }.get(key, default)
        
        service = CerveyEligibilityService()
        
        assert service.api_env == 'production'
        assert service.core_api_base_url == 'http://localhost:3000'
        assert service.s3_bucket == 'test-bucket'
        assert service.generator is not None

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_init_custom_config_path(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test initialization with custom config path."""
        mock_getenv.return_value = 'local'

        # Use actual config path that exists
        custom_path = "app/config/cervey_eligibility_layout.json"
        service = CerveyEligibilityService(config_path=custom_path)

        assert service.config_path == custom_path

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_init_local_environment(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test initialization in local environment."""
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'local',
            'COREAPI_BASE_URL': 'http://localhost:3000'
        }.get(key, default)
        
        service = CerveyEligibilityService()
        
        assert service.api_env == 'local'


class TestFetchMemberData:
    """Test cases for fetch_member_data method."""

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_fetch_member_data_success(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test successful member data fetching with single page."""
        mock_getenv.return_value = 'local'

        # Mock API response with pagination
        mock_api_response = {
            'data': [
                {'CardHolderID': '12345', 'FirstName': 'John', 'LastName': 'Doe'},
                {'CardHolderID': '67890', 'FirstName': 'Jane', 'LastName': 'Smith'}
            ],
            'pagination': {
                'total': 2,
                'page': 1,
                'limit': 1000,
                'total_pages': 1,
                'has_next': False,
                'has_prev': False
            }
        }

        mock_client_instance = MagicMock()
        mock_client_instance.fetch_data.return_value = mock_api_response
        mock_rest_client.return_value = mock_client_instance

        service = CerveyEligibilityService()
        members = service.fetch_member_data()

        assert len(members) == 2
        assert members[0]['CardHolderID'] == '12345'
        mock_client_instance.fetch_data.assert_called_once()

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_fetch_member_data_with_group_id(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test member data fetching with group_id filter."""
        mock_getenv.return_value = 'local'

        mock_api_response = {
            'data': [],
            'pagination': {
                'total': 0,
                'page': 1,
                'limit': 1000,
                'total_pages': 1,
                'has_next': False,
                'has_prev': False
            }
        }
        mock_client_instance = MagicMock()
        mock_client_instance.fetch_data.return_value = mock_api_response
        mock_rest_client.return_value = mock_client_instance

        service = CerveyEligibilityService()
        service.fetch_member_data(group_id='GROUP123')

        # Verify group_id was passed in params
        call_args = mock_client_instance.fetch_data.call_args
        assert call_args[1]['params']['group_id'] == 'GROUP123'

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_fetch_member_data_api_error(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test member data fetching with API error."""
        mock_getenv.return_value = 'local'

        mock_client_instance = MagicMock()
        mock_client_instance.fetch_data.side_effect = Exception("API Error")
        mock_rest_client.return_value = mock_client_instance

        service = CerveyEligibilityService()
        members = service.fetch_member_data()

        assert members == []

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_fetch_member_data_invalid_response(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test member data fetching with invalid API response."""
        mock_getenv.return_value = 'local'

        # Return non-dict response
        mock_client_instance = MagicMock()
        mock_client_instance.fetch_data.return_value = "invalid response"
        mock_rest_client.return_value = mock_client_instance

        service = CerveyEligibilityService()
        members = service.fetch_member_data()

        assert members == []

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_fetch_member_data_with_additional_params(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test member data fetching with additional parameters."""
        mock_getenv.return_value = 'local'

        mock_api_response = {
            'data': [],
            'pagination': {
                'total': 0,
                'page': 1,
                'limit': 1000,
                'total_pages': 1,
                'has_next': False,
                'has_prev': False
            }
        }
        mock_client_instance = MagicMock()
        mock_client_instance.fetch_data.return_value = mock_api_response
        mock_rest_client.return_value = mock_client_instance

        service = CerveyEligibilityService()
        additional_params = {'custom_param': 'value'}
        service.fetch_member_data(params=additional_params)

        # Verify additional params were passed
        call_args = mock_client_instance.fetch_data.call_args
        assert call_args[1]['params']['custom_param'] == 'value'

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_fetch_member_data_multiple_pages(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test member data fetching with multiple pages."""
        mock_getenv.return_value = 'local'

        # Mock API responses for multiple pages
        page1_response = {
            'data': [
                {'CardHolderID': '12345', 'FirstName': 'John', 'LastName': 'Doe'},
                {'CardHolderID': '67890', 'FirstName': 'Jane', 'LastName': 'Smith'}
            ],
            'pagination': {
                'total': 1163,
                'page': 1,
                'limit': 1000,
                'total_pages': 2,
                'has_next': True,
                'has_prev': False
            }
        }

        page2_response = {
            'data': [
                {'CardHolderID': '11111', 'FirstName': 'Bob', 'LastName': 'Johnson'}
            ],
            'pagination': {
                'total': 1163,
                'page': 2,
                'limit': 1000,
                'total_pages': 2,
                'has_next': False,
                'has_prev': True
            }
        }

        mock_client_instance = MagicMock()
        mock_client_instance.fetch_data.side_effect = [page1_response, page2_response]
        mock_rest_client.return_value = mock_client_instance

        service = CerveyEligibilityService()
        members = service.fetch_member_data()

        # Should have fetched all members from both pages
        assert len(members) == 3
        assert members[0]['CardHolderID'] == '12345'
        assert members[2]['CardHolderID'] == '11111'
        assert mock_client_instance.fetch_data.call_count == 2


class TestInitializeSFTPClient:
    """Test cases for _initialize_sftp_client method."""

    @patch('app.services.cervey_eligibility_service.create_sftp_client_from_vendor_config')
    @patch('app.services.cervey_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_initialize_sftp_client_success(self, mock_getenv, mock_secrets_class, 
                                           mock_rest_client, mock_get_config, mock_create_client):
        """Test successful SFTP client initialization."""
        mock_getenv.return_value = 'production'
        
        # Mock vendor config
        mock_vendor_config = {
            'secret_name': 'cervey-sftp-secret',
            'secret_keys': {
                'host': 'sftp_host',
                'username': 'sftp_username'
            }
        }
        mock_get_config.return_value = mock_vendor_config
        
        # Mock secrets manager
        mock_secrets_instance = MagicMock()
        mock_secrets_instance.get_secret.return_value = {
            'sftp_host': 'sftp.cervey.com',
            'sftp_username': 'user123'
        }
        mock_secrets_class.return_value = mock_secrets_instance
        
        # Mock SFTP client
        mock_sftp_client = MagicMock()
        mock_create_client.return_value = mock_sftp_client
        
        service = CerveyEligibilityService()
        service._initialize_sftp_client()
        
        assert service.sftp_client is not None
        mock_get_config.assert_called_once_with("cervey")
        mock_secrets_instance.get_secret.assert_called_once()

    @patch('app.services.cervey_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_initialize_sftp_client_no_config(self, mock_getenv, mock_secrets_class,
                                              mock_rest_client, mock_get_config):
        """Test SFTP client initialization with no vendor config."""
        mock_getenv.return_value = 'production'
        mock_get_config.return_value = None

        service = CerveyEligibilityService()

        with pytest.raises(SFTPError, match="Cervey vendor configuration not found"):
            service._initialize_sftp_client()

    @patch('app.services.cervey_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_initialize_sftp_client_secrets_error(self, mock_getenv, mock_secrets_class,
                                                  mock_rest_client, mock_get_config):
        """Test SFTP client initialization with secrets retrieval error."""
        mock_getenv.return_value = 'production'

        mock_vendor_config = {
            'secret_name': 'cervey-sftp-secret',
            'secret_keys': {'host': 'sftp_host', 'username': 'sftp_username'}
        }
        mock_get_config.return_value = mock_vendor_config

        mock_secrets_instance = MagicMock()
        mock_secrets_instance.get_secret.return_value = {'error': 'Secret not found'}
        mock_secrets_class.return_value = mock_secrets_instance

        service = CerveyEligibilityService()

        with pytest.raises(SFTPError, match="Failed to retrieve Cervey SFTP secrets"):
            service._initialize_sftp_client()


class TestUploadToSFTP:
    """Test cases for upload_to_sftp method."""

    @patch('app.services.cervey_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_upload_to_sftp_success(self, mock_getenv, mock_secrets_class,
                                    mock_rest_client, mock_get_config):
        """Test successful SFTP upload."""
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production'
        }.get(key, default)
        
        mock_vendor_config = {
            'secret_name': 'cervey-sftp-secret',
            'secret_keys': {'host': 'sftp_host', 'username': 'sftp_username'},
            'sftp_settings': {
                'remote_directory': '/test/dir',
                'remote_directory_prod': '/prod/dir'
            }
        }
        mock_get_config.return_value = mock_vendor_config
        
        service = CerveyEligibilityService()
        
        # Mock SFTP client
        mock_sftp_client = MagicMock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        mock_sftp_client.upload_file.return_value = True
        service.sftp_client = mock_sftp_client
        
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_file.write(b'test data')
            temp_file_path = temp_file.name
        
        try:
            result = service.upload_to_sftp(temp_file_path, 'test_file.xlsx')
            assert result is True
            mock_sftp_client.upload_file.assert_called_once()
        finally:
            os.unlink(temp_file_path)

    @patch('app.services.cervey_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_upload_to_sftp_connection_error(self, mock_getenv, mock_secrets_class,
                                             mock_rest_client, mock_get_config):
        """Test SFTP upload with connection error."""
        mock_getenv.return_value = 'production'
        
        mock_vendor_config = {
            'secret_name': 'cervey-sftp-secret',
            'secret_keys': {'host': 'sftp_host', 'username': 'sftp_username'},
            'sftp_settings': {'remote_directory': '/test/dir'}
        }
        mock_get_config.return_value = mock_vendor_config
        
        service = CerveyEligibilityService()
        
        # Mock SFTP client with connection error
        mock_sftp_client = MagicMock()
        mock_sftp_client.__enter__ = Mock(side_effect=Exception("Connection timeout 10060"))
        service.sftp_client = mock_sftp_client
        
        result = service.upload_to_sftp('/fake/path.xlsx', 'test_file.xlsx')
        assert result is False

    @patch('app.services.cervey_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_upload_to_sftp_returns_false(self, mock_getenv, mock_secrets_class,
                                          mock_rest_client, mock_get_config):
        """Test SFTP upload when upload returns False."""
        mock_getenv.return_value = 'production'

        mock_vendor_config = {
            'secret_name': 'cervey-sftp-secret',
            'secret_keys': {'host': 'sftp_host', 'username': 'sftp_username'},
            'sftp_settings': {'remote_directory': '/test/dir', 'remote_directory_prod': '/prod/dir'}
        }
        mock_get_config.return_value = mock_vendor_config

        service = CerveyEligibilityService()

        # Mock SFTP client that returns False
        mock_sftp_client = MagicMock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=False)
        mock_sftp_client.upload_file.return_value = False
        service.sftp_client = mock_sftp_client

        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_file.write(b'test data')
            temp_file_path = temp_file.name

        try:
            result = service.upload_to_sftp(temp_file_path, 'test_file.xlsx')
            assert result is False
        finally:
            os.unlink(temp_file_path)

    @patch('app.services.cervey_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_upload_to_sftp_generic_error(self, mock_getenv, mock_secrets_class,
                                          mock_rest_client, mock_get_config):
        """Test SFTP upload with generic error."""
        mock_getenv.return_value = 'production'

        mock_vendor_config = {
            'secret_name': 'cervey-sftp-secret',
            'secret_keys': {'host': 'sftp_host', 'username': 'sftp_username'},
            'sftp_settings': {'remote_directory': '/test/dir'}
        }
        mock_get_config.return_value = mock_vendor_config

        service = CerveyEligibilityService()

        # Mock SFTP client with generic error
        mock_sftp_client = MagicMock()
        mock_sftp_client.__enter__ = Mock(side_effect=Exception("Generic upload error"))
        service.sftp_client = mock_sftp_client

        result = service.upload_to_sftp('/fake/path.xlsx', 'test_file.xlsx')
        assert result is False


class TestUploadToS3:
    """Test cases for _upload_to_s3 method."""

    @patch('app.services.cervey_eligibility_service.S3Utils')
    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_upload_to_s3_success(self, mock_getenv, mock_secrets, mock_rest_client, mock_s3_utils):
        """Test successful S3 upload."""
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'S3_BUCKET': 'test-bucket'
        }.get(key, default)

        # Mock S3Utils
        mock_s3_instance = MagicMock()
        mock_s3_instance.upload_file_with_metadata.return_value = 's3://test-bucket/cervey/eligibility/test.xlsx'
        mock_s3_utils.return_value = mock_s3_instance

        service = CerveyEligibilityService()

        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_file.write(b'test data')
            temp_file_path = temp_file.name

        try:
            result = service._upload_to_s3(temp_file_path, 'test.xlsx')
            assert result is True
            mock_s3_instance.upload_file_with_metadata.assert_called_once()
        finally:
            os.unlink(temp_file_path)

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_upload_to_s3_no_bucket(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test S3 upload with no bucket configured."""
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'S3_BUCKET': None
        }.get(key, default)

        service = CerveyEligibilityService()
        result = service._upload_to_s3('/fake/path.xlsx', 'test.xlsx')

        assert result is False

    @patch('app.services.cervey_eligibility_service.S3Utils')
    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_upload_to_s3_error(self, mock_getenv, mock_secrets, mock_rest_client, mock_s3_utils):
        """Test S3 upload with error."""
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'S3_BUCKET': 'test-bucket'
        }.get(key, default)

        # Mock S3Utils to raise exception
        mock_s3_instance = MagicMock()
        mock_s3_instance.upload_file_with_metadata.side_effect = Exception("S3 Error")
        mock_s3_utils.return_value = mock_s3_instance

        service = CerveyEligibilityService()
        result = service._upload_to_s3('/fake/path.xlsx', 'test.xlsx')

        assert result is False


class TestProcessEligibilityFile:
    """Test cases for process_eligibility_file method."""

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_process_eligibility_file_local_success(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test successful file processing in local environment."""
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'local',
            'COREAPI_BASE_URL': 'http://localhost:3000'
        }.get(key, default)

        # Mock API response
        mock_api_response = {
            'data': [{
                'CardHolderID': '12345',
                'Relationship': '1',
                'LastName': 'Doe',
                'FirstName': 'John',
                'DOB': '01/01/1980',
                'ARType': 'NWAECH',
                'EffectiveStart': '01/01/2025',
                'Client ID': 'CLIENT123'
            }],
            'total': 1
        }

        mock_client_instance = MagicMock()
        mock_client_instance.fetch_data.return_value = mock_api_response
        mock_rest_client.return_value = mock_client_instance

        service = CerveyEligibilityService()

        # Mock generator
        mock_generator = MagicMock()
        mock_generator.generate_filename.return_value = 'test_file.xlsx'
        mock_generator.generate_file.return_value = {
            'success': True,
            'filename': 'test_file.xlsx',
            'records_processed': 1,
            'total_input_records': 1
        }
        service.generator = mock_generator

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service.process_eligibility_file(output_dir=temp_dir)

            assert result is True

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_process_eligibility_file_no_data(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test file processing with no member data."""
        mock_getenv.return_value = 'local'

        # Mock empty API response
        mock_client_instance = MagicMock()
        mock_client_instance.fetch_data.return_value = {'data': [], 'total': 0}
        mock_rest_client.return_value = mock_client_instance

        service = CerveyEligibilityService()

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service.process_eligibility_file(output_dir=temp_dir)

            assert result is False

    @patch('app.services.cervey_eligibility_service.S3Utils')
    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    @patch('app.services.cervey_eligibility_service.Path')
    def test_process_eligibility_file_production_success(self, mock_path, mock_getenv,
                                                         mock_secrets, mock_rest_client, mock_s3_utils):
        """Test successful file processing in production environment."""
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'S3_BUCKET': 'test-bucket',
            'COREAPI_BASE_URL': 'http://localhost:3000'
        }.get(key, default)

        # Mock API response
        mock_api_response = {
            'data': [{
                'CardHolderID': '12345',
                'Relationship': '1',
                'LastName': 'Doe',
                'FirstName': 'John',
                'DOB': '01/01/1980',
                'ARType': 'NWAECH',
                'EffectiveStart': '01/01/2025',
                'Client ID': 'CLIENT123'
            }],
            'total': 1
        }

        mock_client_instance = MagicMock()
        mock_client_instance.fetch_data.return_value = mock_api_response
        mock_rest_client.return_value = mock_client_instance

        # Mock S3 upload
        mock_s3_instance = MagicMock()
        mock_s3_instance.upload_file_with_metadata.return_value = 's3://test-bucket/cervey/eligibility/test.xlsx'
        mock_s3_utils.return_value = mock_s3_instance

        service = CerveyEligibilityService()

        # Mock generator
        mock_generator = MagicMock()
        mock_generator.generate_filename.return_value = 'test_file.xlsx'
        mock_generator.generate_file.return_value = {
            'success': True,
            'filename': 'test_file.xlsx',
            'records_processed': 1,
            'total_input_records': 1
        }
        service.generator = mock_generator

        # Mock SFTP upload
        service.upload_to_sftp = MagicMock(return_value=True)

        # Mock Path.unlink
        mock_path_instance = MagicMock()
        mock_path.return_value = mock_path_instance

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service.process_eligibility_file(output_dir=temp_dir)

            assert result is True

    @patch('app.services.cervey_eligibility_service.RestClient')
    @patch('app.services.cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cervey_eligibility_service.os.getenv')
    def test_process_eligibility_file_generation_error(self, mock_getenv, mock_secrets, mock_rest_client):
        """Test file processing with generation error."""
        mock_getenv.return_value = 'local'

        # Mock API response
        mock_api_response = {'data': [{'CardHolderID': '12345'}], 'total': 1}
        mock_client_instance = MagicMock()
        mock_client_instance.fetch_data.return_value = mock_api_response
        mock_rest_client.return_value = mock_client_instance

        service = CerveyEligibilityService()

        # Mock generator to return failure
        mock_generator = MagicMock()
        mock_generator.generate_filename.return_value = 'test_file.xlsx'
        mock_generator.generate_file.return_value = {
            'success': False,
            'error': 'Generation failed'
        }
        service.generator = mock_generator

        with tempfile.TemporaryDirectory() as temp_dir:
            result = service.process_eligibility_file(output_dir=temp_dir)

            assert result is False


class TestRunCerveyEligibilityJob:
    """Test cases for run_cervey_eligibility_job function."""

    @patch('app.services.cervey_eligibility_service.CerveyEligibilityService')
    def test_run_cervey_eligibility_job_success(self, mock_service_class):
        """Test successful job execution."""
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        result = run_cervey_eligibility_job()

        assert result is True
        mock_service_instance.process_eligibility_file.assert_called_once()

    @patch('app.services.cervey_eligibility_service.CerveyEligibilityService')
    def test_run_cervey_eligibility_job_failure(self, mock_service_class):
        """Test failed job execution."""
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = False
        mock_service_class.return_value = mock_service_instance

        result = run_cervey_eligibility_job()

        assert result is False


class TestIntegration:
    """Integration tests for CerveyEligibilityService."""

    def test_module_imports(self):
        """Test that all required imports work correctly."""
        try:
            from app.services.cervey_eligibility_service import (
                CerveyEligibilityService,
                run_cervey_eligibility_job
            )
            assert callable(CerveyEligibilityService)
            assert callable(run_cervey_eligibility_job)
        except ImportError as e:
            pytest.fail(f"Import error: {e}")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--cov=app.services.cervey_eligibility_service', '--cov-report=term-missing'])


