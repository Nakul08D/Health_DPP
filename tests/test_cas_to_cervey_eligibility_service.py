"""
Comprehensive test suite for CAS to Cervey Eligibility Service.

This module contains tests for the CASToCerveyEligibilityService class,
covering initialization, data fetching, file generation, and upload operations.
"""

import os
import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock, call
from datetime import datetime

from app.services.cas_to_cervey_eligibility_service import CASToCerveyEligibilityService
from app.utils.sftp_util import SFTPError


class TestServiceInitialization:
    """Test cases for service initialization."""

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_init_default_config(self, mock_secrets, mock_rest_client, mock_generator):
        """Test service initialization with default config path."""
        # Execute
        service = CASToCerveyEligibilityService()

        # Verify
        assert service.config_path == "app/config/cas_to_cervey_eligibility_layout.json"
        assert service.api_env == os.getenv('API_ENV', 'production').lower()
        assert service.sftp_client is None
        mock_generator.assert_called_once_with("app/config/cas_to_cervey_eligibility_layout.json")

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_init_custom_config(self, mock_secrets, mock_rest_client, mock_generator):
        """Test service initialization with custom config path."""
        # Execute
        custom_path = "custom/config/path.json"
        service = CASToCerveyEligibilityService(config_path=custom_path)

        # Verify
        assert service.config_path == custom_path
        mock_generator.assert_called_once_with(custom_path)

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'development', 'COREAPI_BASE_URL': 'http://test:8000'})
    def test_init_environment_variables(self, mock_secrets, mock_rest_client, mock_generator):
        """Test service initialization reads environment variables."""
        # Execute
        service = CASToCerveyEligibilityService()

        # Verify
        assert service.api_env == 'development'
        assert service.core_api_base_url == 'http://test:8000'


class TestFetchParameters:
    """Test cases for fetch parameter initialization."""

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_initialize_fetch_params_none(self, mock_secrets, mock_rest_client, mock_generator):
        """Test parameter initialization with None input."""
        service = CASToCerveyEligibilityService()

        # Execute
        params = service._initialize_fetch_params(None)

        # Verify
        assert params == {'limit': 1000}

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_initialize_fetch_params_empty_dict(self, mock_secrets, mock_rest_client, mock_generator):
        """Test parameter initialization with empty dict."""
        service = CASToCerveyEligibilityService()

        # Execute
        params = service._initialize_fetch_params({})

        # Verify
        assert params == {'limit': 1000}

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_initialize_fetch_params_with_limit(self, mock_secrets, mock_rest_client, mock_generator):
        """Test parameter initialization preserves existing limit."""
        service = CASToCerveyEligibilityService()

        # Execute
        params = service._initialize_fetch_params({'limit': 500})

        # Verify
        assert params == {'limit': 500}

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_initialize_fetch_params_with_other_params(self, mock_secrets, mock_rest_client, mock_generator):
        """Test parameter initialization preserves other parameters."""
        service = CASToCerveyEligibilityService()

        # Execute
        params = service._initialize_fetch_params({'filter': 'active', 'sort': 'name'})

        # Verify
        assert params == {'filter': 'active', 'sort': 'name', 'limit': 1000}


class TestIsLastPage:
    """Test cases for last page detection."""

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_is_last_page_by_page_number(self, mock_secrets, mock_rest_client, mock_generator):
        """Test last page detection by page number."""
        service = CASToCerveyEligibilityService()

        # Execute
        result = service._is_last_page(current_page=5, total_pages=5, page_members=[1, 2, 3], page_limit=1000)

        # Verify
        assert result is True

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_is_last_page_by_member_count(self, mock_secrets, mock_rest_client, mock_generator):
        """Test last page detection by member count less than limit."""
        service = CASToCerveyEligibilityService()

        # Execute - page has fewer members than limit
        result = service._is_last_page(current_page=3, total_pages=5, page_members=[1, 2], page_limit=1000)

        # Verify
        assert result is True




    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_is_not_last_page(self, mock_secrets, mock_rest_client, mock_generator):
        """Test detection when not on last page."""
        service = CASToCerveyEligibilityService()

        # Execute - page 3 of 5 with full page
        result = service._is_last_page(current_page=3, total_pages=5, page_members=list(range(1000)), page_limit=1000)

        # Verify
        assert result is False

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_is_last_page_exceeds_total(self, mock_secrets, mock_rest_client, mock_generator):
        """Test last page detection when current page exceeds total."""
        service = CASToCerveyEligibilityService()

        # Execute
        result = service._is_last_page(current_page=6, total_pages=5, page_members=[1], page_limit=1000)

        # Verify
        assert result is True


class TestFetchSinglePage:
    """Test cases for single page fetching."""

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_fetch_single_page_success(self, mock_secrets, mock_rest_client_class, mock_generator):
        """Test successful single page fetch."""
        # Setup
        mock_rest_instance = Mock()
        mock_rest_client_class.return_value = mock_rest_instance

        mock_data = {
            'data': [{'id': 1}, {'id': 2}],
            'pagination': {'page': 1, 'total': 2}
        }
        mock_rest_instance.fetch_data.return_value = mock_data

        service = CASToCerveyEligibilityService()

        # Execute
        params = {'limit': 1000}
        result = service._fetch_single_page(params, 1)

        # Verify
        assert result == mock_data
        assert params['page'] == 1
        mock_rest_instance.fetch_data.assert_called_once_with("eligibility/cas-to-cervey", params=params)

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_fetch_single_page_invalid_response(self, mock_secrets, mock_rest_client_class, mock_generator):
        """Test single page fetch with invalid response format."""
        # Setup
        mock_rest_instance = Mock()
        mock_rest_client_class.return_value = mock_rest_instance
        mock_rest_instance.fetch_data.return_value = "invalid_response"  # Not a dict

        service = CASToCerveyEligibilityService()

        # Execute
        result = service._fetch_single_page({'limit': 1000}, 1)

        # Verify
        assert result is None


class TestFetchMemberData:
    """Test cases for member data fetching with pagination."""

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_fetch_member_data_single_page(self, mock_secrets, mock_rest_client_class, mock_generator):
        """Test fetching member data with single page."""
        # Setup
        mock_rest_instance = Mock()
        mock_rest_client_class.return_value = mock_rest_instance

        mock_data = {
            'data': [{'id': 1}, {'id': 2}, {'id': 3}],
            'pagination': {'page': 1, 'total': 3, 'total_pages': 1, 'limit': 1000}
        }
        mock_rest_instance.fetch_data.return_value = mock_data

        service = CASToCerveyEligibilityService()

        # Execute
        result = service.fetch_member_data()

        # Verify
        assert len(result) == 3
        assert result[0]['id'] == 1

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_fetch_member_data_multiple_pages(self, mock_secrets, mock_rest_client_class, mock_generator):
        """Test fetching member data across multiple pages."""
        # Setup
        mock_rest_instance = Mock()
        mock_rest_client_class.return_value = mock_rest_instance

        # Mock responses for 3 pages
        page1_data = {
            'data': [{'id': i} for i in range(1, 1001)],  # 1000 records
            'pagination': {'page': 1, 'total': 2500, 'total_pages': 3, 'limit': 1000}
        }
        page2_data = {
            'data': [{'id': i} for i in range(1001, 2001)],  # 1000 records
            'pagination': {'page': 2, 'total': 2500, 'total_pages': 3, 'limit': 1000}
        }
        page3_data = {
            'data': [{'id': i} for i in range(2001, 2501)],  # 500 records (last page)
            'pagination': {'page': 3, 'total': 2500, 'total_pages': 3, 'limit': 1000}
        }

        mock_rest_instance.fetch_data.side_effect = [page1_data, page2_data, page3_data]

        service = CASToCerveyEligibilityService()

        # Execute
        result = service.fetch_member_data()

        # Verify
        assert len(result) == 2500
        assert mock_rest_instance.fetch_data.call_count == 3

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_fetch_member_data_empty_response(self, mock_secrets, mock_rest_client_class, mock_generator):
        """Test fetching member data with empty response."""
        # Setup
        mock_rest_instance = Mock()
        mock_rest_client_class.return_value = mock_rest_instance

        mock_data = {
            'data': [],
            'pagination': {'page': 1, 'total': 0, 'total_pages': 0, 'limit': 1000}
        }
        mock_rest_instance.fetch_data.return_value = mock_data

        service = CASToCerveyEligibilityService()

        # Execute
        result = service.fetch_member_data()

        # Verify
        assert len(result) == 0

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_fetch_member_data_exception_handling(self, mock_secrets, mock_rest_client_class, mock_generator):
        """Test exception handling during member data fetch."""
        # Setup
        mock_rest_instance = Mock()
        mock_rest_client_class.return_value = mock_rest_instance
        mock_rest_instance.fetch_data.side_effect = Exception("API Error")

        service = CASToCerveyEligibilityService()

        # Execute
        result = service.fetch_member_data()

        # Verify
        assert result == []

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_fetch_member_data_safety_limit(self, mock_secrets, mock_rest_client_class, mock_generator):
        """Test safety limit of 1000 pages."""
        # Setup
        mock_rest_instance = Mock()
        mock_rest_client_class.return_value = mock_rest_instance

        # Mock response that would cause infinite loop without safety limit
        mock_data = {
            'data': [{'id': i} for i in range(1000)],
            'pagination': {'page': 1, 'total': 2000000, 'total_pages': 2000, 'limit': 1000}
        }
        mock_rest_instance.fetch_data.return_value = mock_data

        service = CASToCerveyEligibilityService()

        # Execute
        result = service.fetch_member_data()

        # Verify - should stop at 1000 pages
        assert mock_rest_instance.fetch_data.call_count == 1000


class TestFileGeneration:
    """Test cases for file generation."""

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cas_to_cervey_eligibility_service.Path')
    @patch('app.services.cas_to_cervey_eligibility_service.datetime')
    def test_generate_file_path(self, mock_datetime, mock_path, mock_secrets, mock_rest_client, mock_generator_class):
        """Test file path generation."""
        # Setup
        mock_now = Mock()
        mock_now.strftime.side_effect = lambda fmt: "20240101" if "%Y%m%d" in fmt else "120000"
        mock_datetime.now.return_value = mock_now

        mock_generator_instance = Mock()
        mock_generator_instance.generate_filename.return_value = "test_file.xlsx"
        mock_generator_class.return_value = mock_generator_instance

        service = CASToCerveyEligibilityService()

        # Execute
        file_path, filename = service._generate_file_path("output")

        # Verify
        assert filename == "test_file.xlsx"
        assert file_path == "output/test_file.xlsx"
        mock_generator_instance.generate_filename.assert_called_once_with("20240101", "120000")


class TestSFTPOperations:
    """Test cases for SFTP operations."""

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cas_to_cervey_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.cas_to_cervey_eligibility_service.create_sftp_client_from_vendor_config')
    def test_initialize_sftp_client_success(self, mock_create_sftp, mock_get_config, mock_secrets_class,
                                           mock_rest_client, mock_generator):
        """Test successful SFTP client initialization."""
        # Setup
        mock_vendor_config = {
            'secret_name': 'cervey_secret',
            'sftp_settings': {}
        }
        mock_get_config.return_value = mock_vendor_config

        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = {'username': 'test', 'password': 'pass'}
        mock_secrets_class.return_value = mock_secrets_instance

        mock_sftp_client = Mock()
        mock_create_sftp.return_value = mock_sftp_client

        service = CASToCerveyEligibilityService()

        # Execute
        service._initialize_sftp_client()

        # Verify
        assert service.sftp_client == mock_sftp_client
        mock_sftp_client.connect.assert_called_once()

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cas_to_cervey_eligibility_service.get_vendor_sftp_config')
    def test_initialize_sftp_client_no_config(self, mock_get_config, mock_secrets, mock_rest_client, mock_generator):
        """Test SFTP client initialization with no config."""
        # Setup
        mock_get_config.return_value = None

        service = CASToCerveyEligibilityService()

        # Execute & Verify
        with pytest.raises(SFTPError, match="Cervey SFTP configuration not found"):
            service._initialize_sftp_client()
    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cas_to_cervey_eligibility_service.get_vendor_sftp_config')
    def test_initialize_sftp_client_no_secrets(self, mock_get_config, mock_secrets_class, mock_rest_client, mock_generator):
        """Test SFTP client initialization with no secrets."""
        # Setup
        mock_vendor_config = {
            'secret_name': 'cervey_secret',
            'sftp_settings': {}
        }
        mock_get_config.return_value = mock_vendor_config

        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = None
        mock_secrets_class.return_value = mock_secrets_instance

        service = CASToCerveyEligibilityService()

        # Execute & Verify
        with pytest.raises(SFTPError, match="Failed to retrieve secrets"):
            service._initialize_sftp_client()

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cas_to_cervey_eligibility_service.get_vendor_sftp_config')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_get_sftp_remote_directory_development(self, mock_get_config, mock_secrets, mock_rest_client, mock_generator):
        """Test getting SFTP remote directory for development environment."""
        # Setup
        mock_vendor_config = {
            'sftp_settings': {
                'remote_directory': '/dev/path',
                'remote_directory_prod': '/prod/path'
            }
        }
        mock_get_config.return_value = mock_vendor_config

        service = CASToCerveyEligibilityService()

        # Execute
        result = service._get_sftp_remote_directory()

        # Verify
        assert result == '/dev/path/'

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cas_to_cervey_eligibility_service.get_vendor_sftp_config')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_get_sftp_remote_directory_production(self, mock_get_config, mock_secrets, mock_rest_client, mock_generator):
        """Test getting SFTP remote directory for production environment."""
        # Setup
        mock_vendor_config = {
            'sftp_settings': {
                'remote_directory': '/dev/path',
                'remote_directory_prod': '/prod/path'
            }
        }
        mock_get_config.return_value = mock_vendor_config

        service = CASToCerveyEligibilityService()

        # Execute
        result = service._get_sftp_remote_directory()

        # Verify
        assert result == '/prod/path/'

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cas_to_cervey_eligibility_service.get_vendor_sftp_config')
    @patch.dict(os.environ, {'API_ENV': 'qa'})
    def test_get_sftp_remote_directory_qa(self, mock_get_config, mock_secrets, mock_rest_client, mock_generator):
        """Test getting SFTP remote directory for qa environment."""
        # Setup
        mock_vendor_config = {
            'sftp_settings': {
                'remote_directory': '/dev/path',
                'remote_directory_prod': '/prod/path'
            }
        }
        mock_get_config.return_value = mock_vendor_config

        service = CASToCerveyEligibilityService()

        # Execute
        result = service._get_sftp_remote_directory()

        # Verify
        assert result == '/dev/path/'


    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_upload_to_sftp_success(self, mock_secrets, mock_rest_client, mock_generator):
        """Test successful SFTP upload."""
        # Setup
        service = CASToCerveyEligibilityService()

        mock_sftp_client = Mock()
        service.sftp_client = mock_sftp_client

        with patch.object(service, '_get_sftp_remote_directory', return_value='/remote/'):
            # Execute
            result = service.upload_to_sftp('/local/file.xlsx', 'file.xlsx')

            # Verify
            assert result is True
            mock_sftp_client.upload_file.assert_called_once_with('/local/file.xlsx', '/remote/file.xlsx')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_upload_to_sftp_failure(self, mock_secrets, mock_rest_client, mock_generator):
        """Test SFTP upload failure."""
        # Setup
        service = CASToCerveyEligibilityService()

        mock_sftp_client = Mock()
        mock_sftp_client.upload_file.side_effect = Exception("Upload failed")
        service.sftp_client = mock_sftp_client

        with patch.object(service, '_get_sftp_remote_directory', return_value='/remote/'):
            # Execute
            result = service.upload_to_sftp('/local/file.xlsx', 'file.xlsx')

            # Verify
            assert result is False


class TestS3Operations:
    """Test cases for S3 operations."""

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cas_to_cervey_eligibility_service.S3Utils')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket'})
    def test_upload_to_s3_success(self, mock_s3_utils_class, mock_secrets, mock_rest_client, mock_generator):
        """Test successful S3 upload."""
        # Setup
        mock_s3_instance = Mock()
        mock_s3_instance.upload_file_with_metadata.return_value = 's3://test-bucket/cas/cervey/eligibility/file.xlsx'
        mock_s3_utils_class.return_value = mock_s3_instance

        service = CASToCerveyEligibilityService()

        # Execute
        result = service._upload_to_s3('/local/file.xlsx', 'file.xlsx')

        # Verify
        assert result is True
        mock_s3_instance.upload_file_with_metadata.assert_called_once()
        call_args = mock_s3_instance.upload_file_with_metadata.call_args
        assert call_args.kwargs['local_file_path'] == '/local/file.xlsx'
        assert call_args.kwargs['s3_key'] == 'cas/cervey/eligibility/file.xlsx'

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_upload_to_s3_no_bucket(self, mock_secrets, mock_rest_client, mock_generator):
        """Test S3 upload with no bucket configured."""
        # Setup
        service = CASToCerveyEligibilityService()
        service.s3_bucket = None

        # Execute
        result = service._upload_to_s3('/local/file.xlsx', 'file.xlsx')

        # Verify
        assert result is False
    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cas_to_cervey_eligibility_service.S3Utils')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket'})
    def test_upload_to_s3_failure(self, mock_s3_utils_class, mock_secrets, mock_rest_client, mock_generator):
        """Test S3 upload failure."""
        # Setup
        mock_s3_instance = Mock()
        mock_s3_instance.upload_file_with_metadata.side_effect = Exception("S3 upload failed")
        mock_s3_utils_class.return_value = mock_s3_instance

        service = CASToCerveyEligibilityService()

        # Execute
        result = service._upload_to_s3('/local/file.xlsx', 'file.xlsx')

        # Verify
        assert result is False

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cas_to_cervey_eligibility_service.os.remove')
    def test_cleanup_local_file_success(self, mock_remove, mock_secrets, mock_rest_client, mock_generator):
        """Test successful local file cleanup."""
        # Setup
        service = CASToCerveyEligibilityService()

        # Execute
        service._cleanup_local_file('/local/file.xlsx')

        # Verify
        mock_remove.assert_called_once_with('/local/file.xlsx')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch('app.services.cas_to_cervey_eligibility_service.os.remove')
    def test_cleanup_local_file_failure(self, mock_remove, mock_secrets, mock_rest_client, mock_generator):
        """Test local file cleanup failure."""
        # Setup
        mock_remove.side_effect = Exception("File not found")
        service = CASToCerveyEligibilityService()

        # Execute - should not raise exception
        service._cleanup_local_file('/local/file.xlsx')

        # Verify
        mock_remove.assert_called_once_with('/local/file.xlsx')


class TestEnvironmentHandlers:
    """Test cases for environment-specific handlers."""

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'local'})
    def test_handle_local_environment(self, mock_secrets, mock_rest_client, mock_generator):
        """Test local environment handler."""
        # Setup
        service = CASToCerveyEligibilityService()

        # Execute
        result = service._handle_local_environment('/local/file.xlsx')

        # Verify
        assert result is True

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_handle_development_environment_success(self, mock_secrets, mock_rest_client, mock_generator):
        """Test development environment handler with successful S3 upload."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_upload_to_s3', return_value=True) as mock_s3:
            with patch.object(service, '_cleanup_local_file') as mock_cleanup:
                # Execute
                result = service._handle_development_environment('/local/file.xlsx', 'file.xlsx')

                # Verify
                assert result is True
                mock_s3.assert_called_once_with('/local/file.xlsx', 'file.xlsx')
                mock_cleanup.assert_called_once_with('/local/file.xlsx')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_handle_development_environment_s3_failure(self, mock_secrets, mock_rest_client, mock_generator):
        """Test development environment handler with S3 upload failure."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_upload_to_s3', return_value=False) as mock_s3:
            with patch.object(service, '_cleanup_local_file') as mock_cleanup:
                # Execute
                result = service._handle_development_environment('/local/file.xlsx', 'file.xlsx')

                # Verify
                assert result is False
                mock_s3.assert_called_once_with('/local/file.xlsx', 'file.xlsx')
                mock_cleanup.assert_not_called()

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'qa'})
    def test_handle_qa_environment_success(self, mock_secrets, mock_rest_client, mock_generator):
        """Test qa environment handler with successful S3 upload."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_upload_to_s3', return_value=True) as mock_s3:
            with patch.object(service, '_cleanup_local_file') as mock_cleanup:
                # Execute
                result = service._handle_development_environment('/local/file.xlsx', 'file.xlsx')

                # Verify
                assert result is True
                mock_s3.assert_called_once_with('/local/file.xlsx', 'file.xlsx')
                mock_cleanup.assert_called_once_with('/local/file.xlsx')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'qa'})
    def test_handle_qa_environment_s3_failure(self, mock_secrets, mock_rest_client, mock_generator):
        """Test qa environment handler with S3 upload failure."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_upload_to_s3', return_value=False) as mock_s3:
            with patch.object(service, '_cleanup_local_file') as mock_cleanup:
                # Execute
                result = service._handle_development_environment('/local/file.xlsx', 'file.xlsx')

                # Verify
                assert result is False
                mock_s3.assert_called_once_with('/local/file.xlsx', 'file.xlsx')
                mock_cleanup.assert_not_called()


    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_handle_production_environment_both_succeed(self, mock_secrets, mock_rest_client, mock_generator):
        """Test production environment handler with both uploads successful."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_upload_to_s3', return_value=True) as mock_s3:
            with patch.object(service, 'upload_to_sftp', return_value=True) as mock_sftp:
                with patch.object(service, '_cleanup_local_file') as mock_cleanup:
                    # Execute
                    result = service._handle_production_environment('/local/file.xlsx', 'file.xlsx')

                    # Verify
                    assert result is True
                    mock_s3.assert_called_once_with('/local/file.xlsx', 'file.xlsx')
                    mock_sftp.assert_called_once_with('/local/file.xlsx', 'file.xlsx')
                    mock_cleanup.assert_called_once_with('/local/file.xlsx')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_handle_production_environment_s3_fails(self, mock_secrets, mock_rest_client, mock_generator):
        """Test production environment handler with S3 upload failure."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_upload_to_s3', return_value=False) as mock_s3:
            with patch.object(service, 'upload_to_sftp', return_value=True) as mock_sftp:
                with patch.object(service, '_cleanup_local_file') as mock_cleanup:
                    # Execute
                    result = service._handle_production_environment('/local/file.xlsx', 'file.xlsx')

                    # Verify
                    assert result is False
                    mock_s3.assert_called_once()
                    mock_sftp.assert_called_once()
                    mock_cleanup.assert_not_called()  # Don't cleanup if any upload fails

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_handle_production_environment_sftp_fails(self, mock_secrets, mock_rest_client, mock_generator):
        """Test production environment handler with SFTP upload failure."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_upload_to_s3', return_value=True) as mock_s3:
            with patch.object(service, 'upload_to_sftp', return_value=False) as mock_sftp:
                with patch.object(service, '_cleanup_local_file') as mock_cleanup:
                    # Execute
                    result = service._handle_production_environment('/local/file.xlsx', 'file.xlsx')

                    # Verify
                    assert result is False
                    mock_s3.assert_called_once()
                    mock_sftp.assert_called_once()
                    mock_cleanup.assert_not_called()  # Don't cleanup if any upload fails
    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'local'})
    def test_handle_file_upload_by_environment_local(self, mock_secrets, mock_rest_client, mock_generator):
        """Test environment routing for local environment."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_handle_local_environment', return_value=True) as mock_local:
            # Execute
            result = service._handle_file_upload_by_environment('/local/file.xlsx', 'file.xlsx')

            # Verify
            assert result is True
            mock_local.assert_called_once_with('/local/file.xlsx')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_handle_file_upload_by_environment_development(self, mock_secrets, mock_rest_client, mock_generator):
        """Test environment routing for development environment."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_handle_development_environment', return_value=True) as mock_dev:
            # Execute
            result = service._handle_file_upload_by_environment('/local/file.xlsx', 'file.xlsx')

            # Verify
            assert result is True
            mock_dev.assert_called_once_with('/local/file.xlsx', 'file.xlsx')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'qa'})
    def test_handle_file_upload_by_environment_qa(self, mock_secrets, mock_rest_client, mock_generator):
        """Test environment routing for qa environment."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_handle_development_environment', return_value=True) as mock_dev:
            # Execute
            result = service._handle_file_upload_by_environment('/local/file.xlsx', 'file.xlsx')

            # Verify
            assert result is True
            mock_dev.assert_called_once_with('/local/file.xlsx', 'file.xlsx')


    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_handle_file_upload_by_environment_production(self, mock_secrets, mock_rest_client, mock_generator):
        """Test environment routing for production environment."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_handle_production_environment', return_value=True) as mock_prod:
            # Execute
            result = service._handle_file_upload_by_environment('/local/file.xlsx', 'file.xlsx')

            # Verify
            assert result is True
            mock_prod.assert_called_once_with('/local/file.xlsx', 'file.xlsx')


class TestProcessEligibilityFile:
    """Test cases for the main process eligibility file method."""

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_generate_and_write_file_success(self, mock_secrets, mock_rest_client_class, mock_generator_class):
        """Test successful file generation and writing."""
        # Setup
        mock_rest_instance = Mock()
        mock_rest_client_class.return_value = mock_rest_instance

        mock_data = {
            'data': [{'id': 1}, {'id': 2}],
            'pagination': {'page': 1, 'total': 2, 'total_pages': 1, 'limit': 1000}
        }
        mock_rest_instance.fetch_data.return_value = mock_data

        mock_generator_instance = Mock()
        mock_generator_instance.generate_file.return_value = {
            'success': True,
            'filename': 'test_file.xlsx',
            'records_processed': 2,
            'total_input_records': 2
        }
        mock_generator_class.return_value = mock_generator_instance

        service = CASToCerveyEligibilityService()

        with patch.object(service, '_generate_file_path', return_value=('/output/test.xlsx', 'test.xlsx')):
            # Execute
            file_path, filename = service._generate_and_write_file(None, 'output')

            # Verify
            assert file_path == '/output/test.xlsx'
            assert filename == 'test.xlsx'
            mock_generator_instance.generate_file.assert_called_once()

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_generate_and_write_file_no_member_data(self, mock_secrets, mock_rest_client_class, mock_generator):
        """Test file generation with no member data."""
        # Setup
        mock_rest_instance = Mock()
        mock_rest_client_class.return_value = mock_rest_instance

        mock_data = {
            'data': [],
            'pagination': {'page': 1, 'total': 0, 'total_pages': 0, 'limit': 1000}
        }
        mock_rest_instance.fetch_data.return_value = mock_data

        service = CASToCerveyEligibilityService()

        with patch.object(service, '_generate_file_path', return_value=('/output/test.xlsx', 'test.xlsx')):
            # Execute & Verify
            with pytest.raises(ValueError, match="No member data received from API"):
                service._generate_and_write_file(None, 'output')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_generate_and_write_file_generation_failure(self, mock_secrets, mock_rest_client_class, mock_generator_class):
        """Test file generation failure."""
        # Setup
        mock_rest_instance = Mock()
        mock_rest_client_class.return_value = mock_rest_instance

        mock_data = {
            'data': [{'id': 1}],
            'pagination': {'page': 1, 'total': 1, 'total_pages': 1, 'limit': 1000}
        }
        mock_rest_instance.fetch_data.return_value = mock_data

        mock_generator_instance = Mock()
        mock_generator_instance.generate_file.return_value = {
            'success': False,
            'error': 'File generation error'
        }
        mock_generator_class.return_value = mock_generator_instance

        service = CASToCerveyEligibilityService()

        with patch.object(service, '_generate_file_path', return_value=('/output/test.xlsx', 'test.xlsx')):
            # Execute & Verify
            with pytest.raises(ValueError, match="Failed to generate file"):
                service._generate_and_write_file(None, 'output')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'local'})
    def test_process_eligibility_file_success_local(self, mock_secrets, mock_rest_client, mock_generator):
        """Test successful eligibility file processing in local environment."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_generate_and_write_file', return_value=('/local/file.xlsx', 'file.xlsx')):
            with patch.object(service, '_handle_file_upload_by_environment', return_value=True) as mock_upload:
                # Execute
                result = service.process_eligibility_file()

                # Verify
                assert result is True
                mock_upload.assert_called_once_with('/local/file.xlsx', 'file.xlsx')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'development'})
    def test_process_eligibility_file_success_development(self, mock_secrets, mock_rest_client, mock_generator):
        """Test successful eligibility file processing in development environment."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_generate_and_write_file', return_value=('/local/file.xlsx', 'file.xlsx')):
            with patch.object(service, '_handle_file_upload_by_environment', return_value=True) as mock_upload:
                # Execute
                result = service.process_eligibility_file(api_params={'limit': 500})

                # Verify
                assert result is True
                mock_upload.assert_called_once_with('/local/file.xlsx', 'file.xlsx')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'qa'})
    def test_process_eligibility_file_success_qa(self, mock_secrets, mock_rest_client, mock_generator):
        """Test successful eligibility file processing in qa environment."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_generate_and_write_file', return_value=('/local/file.xlsx', 'file.xlsx')):
            with patch.object(service, '_handle_file_upload_by_environment', return_value=True) as mock_upload:
                # Execute
                result = service.process_eligibility_file(api_params={'limit': 500})

                # Verify
                assert result is True
                mock_upload.assert_called_once_with('/local/file.xlsx', 'file.xlsx')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_process_eligibility_file_success_production(self, mock_secrets, mock_rest_client, mock_generator):
        """Test successful eligibility file processing in production environment."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_generate_and_write_file', return_value=('/local/file.xlsx', 'file.xlsx')):
            with patch.object(service, '_handle_file_upload_by_environment', return_value=True) as mock_upload:
                # Execute
                result = service.process_eligibility_file(output_dir='custom_output')

                # Verify
                assert result is True
                mock_upload.assert_called_once_with('/local/file.xlsx', 'file.xlsx')

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_process_eligibility_file_value_error(self, mock_secrets, mock_rest_client, mock_generator):
        """Test eligibility file processing with ValueError (no member data)."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_generate_and_write_file', side_effect=ValueError("No member data")):
            # Execute
            result = service.process_eligibility_file()

            # Verify
            assert result is False

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_process_eligibility_file_exception(self, mock_secrets, mock_rest_client, mock_generator):
        """Test eligibility file processing with unexpected exception."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_generate_and_write_file', side_effect=Exception("Unexpected error")):
            # Execute
            result = service.process_eligibility_file()

            # Verify
            assert result is False

    @patch('app.services.cas_to_cervey_eligibility_service.CASToCerveyEligibilityGenerator')
    @patch('app.services.cas_to_cervey_eligibility_service.RestClient')
    @patch('app.services.cas_to_cervey_eligibility_service.SecretsManagerUtils')
    def test_process_eligibility_file_upload_failure(self, mock_secrets, mock_rest_client, mock_generator):
        """Test eligibility file processing with upload failure."""
        # Setup
        service = CASToCerveyEligibilityService()

        with patch.object(service, '_generate_and_write_file', return_value=('/local/file.xlsx', 'file.xlsx')):
            with patch.object(service, '_handle_file_upload_by_environment', return_value=False) as mock_upload:
                # Execute
                result = service.process_eligibility_file()

                # Verify
                assert result is False
                mock_upload.assert_called_once_with('/local/file.xlsx', 'file.xlsx')





