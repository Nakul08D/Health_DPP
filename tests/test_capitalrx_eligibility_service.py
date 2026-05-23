"""
Test suite for CapitalRX Eligibility Service.

This module contains comprehensive tests for the CapitalRXEligibilityService class,
covering file processing, S3 operations, SFTP uploads, and error handling.
"""

import os
import pytest
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock, call
from botocore.exceptions import BotoCoreError, ClientError
from tenacity import RetryError

from app.services.capitalrx_eligibility_service import CapitalRXEligibilityService


class TestCapitalRXEligibilityServiceInitialization:
    """Test cases for service initialization."""

    @patch.dict(os.environ, {
        'S3_BUCKET': 'test-bucket',
        'API_ENV': 'development',
        'AWS_REGION': 'us-east-1'
    })
    @patch('app.services.capitalrx_eligibility_service.S3Utils')
    @patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config')
    def test_initialization_with_defaults(self, mock_get_config, mock_s3_utils):
        """Test service initialization with default parameters."""
        mock_config = {
            'secret_name': 'capitalrx-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
            'sftp_settings': {'port': 22, 'timeout': 30}
        }
        mock_get_config.return_value = mock_config

        service = CapitalRXEligibilityService()

        assert service.s3_bucket == 'test-bucket'
        assert service.vendor_name == 'capitalrx'
        assert service.api_env == 'development'
        assert service.working_dir == 'capitalrx_eligibility'
        mock_get_config.assert_called_once_with('capitalrx')

    @patch.dict(os.environ, {
        'S3_BUCKET': 'test-bucket',
        'API_ENV': 'production',
        'AWS_REGION': 'us-east-1'
    })
    @patch('app.services.capitalrx_eligibility_service.S3Utils')
    @patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config')
    def test_initialization_with_custom_parameters(self, mock_get_config, mock_s3_utils):
        """Test service initialization with custom parameters."""
        mock_config = {
            'secret_name': 'capitalrx-sftp-cred',
            'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
            'sftp_settings': {'port': 22, 'timeout': 30}
        }
        mock_get_config.return_value = mock_config

        service = CapitalRXEligibilityService(
            s3_bucket='custom-bucket',
            s3_prefix='custom/prefix',
            working_dir='custom_dir'
        )

        assert service.s3_bucket == 'custom-bucket'
        assert service.s3_prefix == 'custom/prefix'
        assert service.working_dir == 'custom_dir'

    @patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'})
    @patch('app.services.capitalrx_eligibility_service.S3Utils')
    @patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config')
    def test_initialization_no_vendor_config(self, mock_get_config, mock_s3_utils):
        """Test service initialization when vendor config is not found."""
        mock_get_config.return_value = None

        with pytest.raises(ValueError, match="SFTP configuration not found for vendor: capitalrx"):
            CapitalRXEligibilityService()


class TestFilenameGeneration:
    """Test cases for filename generation."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'test-secret',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {'port': 22, 'timeout': 30}
                    }
                    return CapitalRXEligibilityService()

    def test_generate_filename_development_environment(self, service):
        """Test filename generation for development environment."""
        service.api_env = 'development'

        with patch('app.services.capitalrx_eligibility_service.datetime') as mock_datetime:
            mock_now = Mock()
            mock_now.strftime.side_effect = lambda fmt: '20240315' if '%Y%m%d' in fmt else '143000'
            mock_datetime.now.return_value = mock_now

            filename = service._generate_filename()

            assert filename.startswith('P_ELIG_STANDARD_MEDICARE_')
            assert '20240315' in filename
            assert 'P143000' in filename
            assert filename.endswith('.CSV')

    def test_generate_filename_production_environment(self, service):
        """Test filename generation for production environment."""
        service.api_env = 'production'

        with patch('app.services.capitalrx_eligibility_service.datetime') as mock_datetime:
            mock_now = Mock()
            mock_now.strftime.side_effect = lambda fmt: '20240315' if '%Y%m%d' in fmt else '143000'
            mock_datetime.now.return_value = mock_now

            filename = service._generate_filename()

            assert filename.startswith('P_ELIG_STANDARD_MEDICARE_')
            assert '20240315' in filename
            assert 'P143000' in filename

    def test_generate_filename_test_environment(self, service):
        """Test filename generation for test environment."""
        service.api_env = 'test'

        with patch('app.services.capitalrx_eligibility_service.datetime') as mock_datetime:
            mock_now = Mock()
            mock_now.strftime.side_effect = lambda fmt: '20240315' if '%Y%m%d' in fmt else '143000'
            mock_datetime.now.return_value = mock_now

            filename = service._generate_filename()

            assert filename.startswith('T_ELIG_STANDARD_MEDICARE_')
            assert '20240315' in filename
            assert 'T143000' in filename

    def test_generate_filename_with_original_filename(self, service):
        """Test filename generation with original filename for logging."""
        service.api_env = 'development'

        with patch('app.services.capitalrx_eligibility_service.datetime') as mock_datetime:
            mock_now = Mock()
            mock_now.strftime.side_effect = lambda fmt: '20240315' if '%Y%m%d' in fmt else '143000'
            mock_datetime.now.return_value = mock_now

            filename = service._generate_filename('original_file.csv')

            assert filename.startswith('P_ELIG_STANDARD_MEDICARE_')
            assert filename.endswith('.CSV')


class TestSFTPClientCreation:
    """Test cases for SFTP client creation."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'capitalrx-sftp-cred',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {'port': 22, 'timeout': 30}
                    }
                    return CapitalRXEligibilityService()

    @patch('app.services.capitalrx_eligibility_service.SecretsManagerUtils')
    @patch('app.services.capitalrx_eligibility_service.SFTPUtil')
    def test_get_sftp_client_success(self, mock_sftp_util, mock_secrets_manager, service):
        """Test successful SFTP client creation."""
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = {
            'host': 'sftp.capitalrx.com',
            'user': 'testuser',
            'password': 'testpass'
        }
        mock_secrets_manager.return_value = mock_secrets_instance

        mock_sftp_client = Mock()
        mock_sftp_util.return_value = mock_sftp_client

        client = service._get_sftp_client()

        assert client == mock_sftp_client
        mock_sftp_util.assert_called_once_with(
            host='sftp.capitalrx.com',
            username='testuser',
            secret_name='capitalrx-sftp-cred',
            password_field='password',
            use_password=True,
            port=22,
            timeout=30
        )

    @patch('app.services.capitalrx_eligibility_service.SecretsManagerUtils')
    def test_get_sftp_client_missing_credentials(self, mock_secrets_manager, service):
        """Test SFTP client creation with missing credentials."""
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = {}
        mock_secrets_manager.return_value = mock_secrets_instance

        with pytest.raises(ValueError, match="Missing required SFTP credentials"):
            service._get_sftp_client()

    @patch('app.services.capitalrx_eligibility_service.SecretsManagerUtils')
    def test_get_sftp_client_secrets_manager_error(self, mock_secrets_manager, service):
        """Test SFTP client creation when secrets manager fails."""
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.side_effect = Exception("Secrets Manager error")
        mock_secrets_manager.return_value = mock_secrets_instance

        with pytest.raises(Exception, match="Secrets Manager error"):
            service._get_sftp_client()


class TestRemoteDirectorySelection:
    """Test cases for remote directory selection."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'test-secret',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {
                            'port': 22,
                            'timeout': 30,
                            'remote_directory': 'uploads/test',
                            'remote_directory_prod': 'uploads/prod'
                        }
                    }
                    return CapitalRXEligibilityService()

    def test_get_remote_directory_development(self, service):
        """Test remote directory selection for development environment."""
        service.api_env = 'development'
        remote_dir = service._get_remote_directory()
        assert remote_dir == 'uploads/test'

    def test_get_remote_directory_production(self, service):
        """Test remote directory selection for production environment."""
        service.api_env = 'production'
        remote_dir = service._get_remote_directory()
        assert remote_dir == 'uploads/prod'

    def test_get_remote_directory_prod_alias(self, service):
        """Test remote directory selection for 'prod' environment."""
        service.api_env = 'prod'
        remote_dir = service._get_remote_directory()
        assert remote_dir == 'uploads/prod'

    def test_get_remote_directory_default(self, service):
        """Test remote directory selection for other environments."""
        service.api_env = 'staging'
        remote_dir = service._get_remote_directory()
        assert remote_dir == 'uploads/test'


class TestS3FileOperations:
    """Test cases for S3 file operations."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'test-secret',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {'port': 22, 'timeout': 30}
                    }
                    return CapitalRXEligibilityService()

    @patch('app.services.capitalrx_eligibility_service.boto3.resource')
    def test_list_s3_files_success(self, mock_boto3_resource, service):
        """Test successful listing of S3 files."""
        mock_bucket = Mock()
        mock_obj1 = Mock()
        mock_obj1.key = 'capitalrx/file1.CSV'
        mock_obj1.size = 1024
        mock_obj1.last_modified = datetime(2024, 3, 15, 10, 30, 0)

        mock_obj2 = Mock()
        mock_obj2.key = 'capitalrx/file2.csv'
        mock_obj2.size = 2048
        mock_obj2.last_modified = datetime(2024, 3, 15, 11, 30, 0)

        mock_bucket.objects.filter.return_value = [mock_obj1, mock_obj2]
        mock_s3_resource = Mock()
        mock_s3_resource.Bucket.return_value = mock_bucket
        mock_boto3_resource.return_value = mock_s3_resource

        files = service._list_s3_files('capitalrx/')

        assert len(files) == 2
        assert files[0]['key'] == 'capitalrx/file1.CSV'
        assert files[0]['size'] == 1024
        assert files[0]['filename'] == 'file1.CSV'
        assert files[1]['key'] == 'capitalrx/file2.csv'

    @patch('app.services.capitalrx_eligibility_service.boto3.resource')
    def test_list_s3_files_filters_non_csv(self, mock_boto3_resource, service):
        """Test that non-CSV files are filtered out."""
        mock_bucket = Mock()
        mock_obj1 = Mock()
        mock_obj1.key = 'capitalrx/file1.CSV'
        mock_obj1.size = 1024
        mock_obj1.last_modified = datetime(2024, 3, 15, 10, 30, 0)

        mock_obj2 = Mock()
        mock_obj2.key = 'capitalrx/file2.txt'
        mock_obj2.size = 2048
        mock_obj2.last_modified = datetime(2024, 3, 15, 11, 30, 0)

        mock_bucket.objects.filter.return_value = [mock_obj1, mock_obj2]
        mock_s3_resource = Mock()
        mock_s3_resource.Bucket.return_value = mock_bucket
        mock_boto3_resource.return_value = mock_s3_resource

        files = service._list_s3_files('capitalrx/')

        assert len(files) == 1
        assert files[0]['key'] == 'capitalrx/file1.CSV'

    @patch('app.services.capitalrx_eligibility_service.boto3.resource')
    def test_list_s3_files_empty_bucket(self, mock_boto3_resource, service):
        """Test listing files from empty bucket."""
        mock_bucket = Mock()
        mock_bucket.objects.filter.return_value = []
        mock_s3_resource = Mock()
        mock_s3_resource.Bucket.return_value = mock_bucket
        mock_boto3_resource.return_value = mock_s3_resource

        files = service._list_s3_files('capitalrx/')

        assert len(files) == 0

    @patch('app.services.capitalrx_eligibility_service.boto3.resource')
    def test_list_s3_files_boto_error(self, mock_boto3_resource, service):
        """Test listing files when boto3 raises an error."""
        mock_boto3_resource.side_effect = BotoCoreError()

        files = service._list_s3_files('capitalrx/')

        assert files == []

    @patch('app.services.capitalrx_eligibility_service.boto3.resource')
    def test_list_s3_files_client_error(self, mock_boto3_resource, service):
        """Test listing files when client error occurs."""
        mock_boto3_resource.side_effect = ClientError(
            {'Error': {'Code': 'NoSuchBucket', 'Message': 'Bucket not found'}},
            'ListObjects'
        )

        files = service._list_s3_files('capitalrx/')

        assert files == []

    def test_download_from_s3_success(self, service):
        """Test successful file download from S3."""
        mock_s3_client = Mock()
        mock_s3_client.get_object.return_value = b'test file content'
        service.s3_client = mock_s3_client

        with tempfile.TemporaryDirectory() as temp_dir:
            local_path = os.path.join(temp_dir, 'test_file.csv')

            result = service._download_from_s3('capitalrx/test.csv', local_path)

            assert result is True
            assert os.path.exists(local_path)
            with open(local_path, 'rb') as f:
                assert f.read() == b'test file content'

    def test_download_from_s3_file_not_found(self, service):
        """Test download when file is not found in S3."""
        mock_s3_client = Mock()
        mock_s3_client.get_object.return_value = None
        service.s3_client = mock_s3_client

        with tempfile.TemporaryDirectory() as temp_dir:
            local_path = os.path.join(temp_dir, 'test_file.csv')

            # Retry decorator wraps the exception in RetryError after exhausting retries
            with pytest.raises(RetryError):
                service._download_from_s3('capitalrx/test.csv', local_path)

    def test_download_from_s3_write_error(self, service):
        """Test download when file write fails."""
        mock_s3_client = Mock()
        mock_s3_client.get_object.return_value = b'test content'
        service.s3_client = mock_s3_client

        # Use invalid path to trigger write error
        with pytest.raises(Exception):
            service._download_from_s3('capitalrx/test.csv', '/invalid/path/file.csv')


class TestSFTPUpload:
    """Test cases for SFTP upload operations."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'test-secret',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {
                            'port': 22,
                            'timeout': 30,
                            'remote_directory': 'uploads/test',
                            'remote_directory_prod': 'uploads/prod'
                        }
                    }
                    return CapitalRXEligibilityService()

    @patch.object(CapitalRXEligibilityService, '_get_sftp_client')
    def test_upload_to_sftp_success(self, mock_get_sftp_client, service):
        """Test successful SFTP upload."""
        mock_sftp_client = Mock()
        mock_sftp_client.connect.return_value = None
        mock_sftp_client.upload_file.return_value = True
        mock_sftp_client.disconnect.return_value = None
        mock_get_sftp_client.return_value = mock_sftp_client

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.csv') as temp_file:
            temp_file.write('test content')
            temp_file_path = temp_file.name

        try:
            result = service._upload_to_sftp(temp_file_path, 'test_file.csv')

            assert result is True
            mock_sftp_client.connect.assert_called_once()
            mock_sftp_client.upload_file.assert_called_once_with(
                temp_file_path,
                'uploads/test/test_file.csv'
            )
            mock_sftp_client.disconnect.assert_called_once()
        finally:
            os.unlink(temp_file_path)

    @patch.object(CapitalRXEligibilityService, '_get_sftp_client')
    def test_upload_to_sftp_connection_error(self, mock_get_sftp_client, service):
        """Test SFTP upload with connection error."""
        mock_sftp_client = Mock()
        mock_sftp_client.connect.side_effect = ConnectionError("Connection failed")
        mock_get_sftp_client.return_value = mock_sftp_client

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.csv') as temp_file:
            temp_file.write('test content')
            temp_file_path = temp_file.name

        try:
            # Retry decorator wraps the exception in RetryError after exhausting retries
            with pytest.raises(RetryError):
                service._upload_to_sftp(temp_file_path, 'test_file.csv')
        finally:
            os.unlink(temp_file_path)

    @patch.object(CapitalRXEligibilityService, '_get_sftp_client')
    def test_upload_to_sftp_upload_error(self, mock_get_sftp_client, service):
        """Test SFTP upload with upload error."""
        mock_sftp_client = Mock()
        mock_sftp_client.connect.return_value = None
        mock_sftp_client.upload_file.side_effect = Exception("Upload failed")
        mock_get_sftp_client.return_value = mock_sftp_client

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.csv') as temp_file:
            temp_file.write('test content')
            temp_file_path = temp_file.name

        try:
            with pytest.raises(Exception, match="Upload failed"):
                service._upload_to_sftp(temp_file_path, 'test_file.csv')

            mock_sftp_client.disconnect.assert_called_once()
        finally:
            os.unlink(temp_file_path)

    @patch.object(CapitalRXEligibilityService, '_get_sftp_client')
    def test_upload_to_sftp_disconnect_error(self, mock_get_sftp_client, service):
        """Test SFTP upload with disconnect error (should not raise)."""
        mock_sftp_client = Mock()
        mock_sftp_client.connect.return_value = None
        mock_sftp_client.upload_file.return_value = True
        mock_sftp_client.disconnect.side_effect = OSError("Disconnect failed")
        mock_get_sftp_client.return_value = mock_sftp_client

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.csv') as temp_file:
            temp_file.write('test content')
            temp_file_path = temp_file.name

        try:
            result = service._upload_to_sftp(temp_file_path, 'test_file.csv')

            assert result is True
            mock_sftp_client.disconnect.assert_called_once()
        finally:
            os.unlink(temp_file_path)


class TestFileCleanup:
    """Test cases for local file cleanup."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'test-secret',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {'port': 22, 'timeout': 30}
                    }
                    return CapitalRXEligibilityService()

    def test_cleanup_local_file_success(self, service):
        """Test successful local file cleanup."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False) as temp_file:
            temp_file.write('test content')
            temp_file_path = temp_file.name

        assert os.path.exists(temp_file_path)

        service._cleanup_local_file(temp_file_path)

        assert not os.path.exists(temp_file_path)

    def test_cleanup_local_file_not_exists(self, service):
        """Test cleanup when file doesn't exist (should not raise)."""
        non_existent_path = '/tmp/non_existent_file_12345.csv'

        # Should not raise exception
        service._cleanup_local_file(non_existent_path)

    def test_cleanup_local_file_permission_error(self, service):
        """Test cleanup with permission error (should not raise)."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False) as temp_file:
            temp_file.write('test content')
            temp_file_path = temp_file.name

        with patch('os.remove', side_effect=OSError("Permission denied")):
            # Should not raise exception
            service._cleanup_local_file(temp_file_path)

        # Clean up the file
        os.unlink(temp_file_path)


class TestHelperMethods:
    """Test cases for helper methods."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'test-secret',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {'port': 22, 'timeout': 30}
                    }
                    return CapitalRXEligibilityService()

    def test_initialize_result(self, service):
        """Test result dictionary initialization."""
        result = service._initialize_result()

        assert result['success'] is False
        assert result['vendor_name'] == 'capitalrx'
        assert result['files_processed'] == 0
        assert result['files_uploaded'] == 0
        assert result['files_failed'] == 0
        assert result['processed_files'] == []
        assert result['failed_files'] == []
        assert result['errors'] == []
        assert 'timestamp' in result

    def test_log_processing_summary(self, service):
        """Test processing summary logging."""
        result = {
            'files_processed': 5,
            'files_uploaded': 4,
            'files_failed': 1
        }

        # Should not raise exception
        service._log_processing_summary(result)


class TestProcessSingleFile:
    """Test cases for single file processing."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'test-secret',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {'port': 22, 'timeout': 30}
                    }
                    return CapitalRXEligibilityService()

    @patch.object(CapitalRXEligibilityService, '_download_from_s3')
    @patch.object(CapitalRXEligibilityService, '_upload_and_cleanup')
    @patch.object(CapitalRXEligibilityService, '_generate_filename')
    def test_process_single_file_success(self, mock_generate_filename, mock_upload_cleanup, mock_download, service):
        """Test successful single file processing."""
        file_info = {
            'key': 'capitalrx/test.csv',
            'filename': 'test.csv',
            'size': 1024
        }
        result = service._initialize_result()

        mock_download.return_value = True
        mock_generate_filename.return_value = 'P_ELIG_STANDARD_MEDICARE_20240315_P143000.CSV'

        service._process_single_file(file_info, result)

        assert result['files_processed'] == 1
        mock_download.assert_called_once()
        mock_upload_cleanup.assert_called_once()

    @patch.object(CapitalRXEligibilityService, '_download_from_s3')
    @patch.object(CapitalRXEligibilityService, '_cleanup_local_file')
    def test_process_single_file_download_failure(self, mock_cleanup, mock_download, service):
        """Test single file processing with download failure."""
        file_info = {
            'key': 'capitalrx/test.csv',
            'filename': 'test.csv',
            'size': 1024
        }
        result = service._initialize_result()

        mock_download.side_effect = Exception("Download failed")

        service._process_single_file(file_info, result)

        assert result['files_failed'] == 1
        assert len(result['failed_files']) == 1
        assert 'Download failed' in result['failed_files'][0]['error']

    @patch.object(CapitalRXEligibilityService, '_download_from_s3')
    @patch.object(CapitalRXEligibilityService, '_generate_filename')
    @patch.object(CapitalRXEligibilityService, '_upload_and_cleanup')
    def test_process_single_file_upload_failure(self, mock_upload_cleanup,
                                                mock_generate_filename, mock_download, service):
        """Test single file processing with upload failure."""
        file_info = {
            'key': 'capitalrx/test.csv',
            'filename': 'test.csv',
            'size': 1024
        }
        result = service._initialize_result()

        mock_download.return_value = True
        mock_generate_filename.return_value = 'P_ELIG_STANDARD_MEDICARE_20240315_P143000.CSV'
        mock_upload_cleanup.side_effect = Exception("Upload failed")

        service._process_single_file(file_info, result)

        assert result['files_failed'] == 1
        # Note: cleanup is not called when upload_and_cleanup raises exception
        # because the exception is caught in _process_single_file


class TestUploadAndCleanup:
    """Test cases for upload and cleanup operations."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'test-secret',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {'port': 22, 'timeout': 30}
                    }
                    return CapitalRXEligibilityService()

    @patch.object(CapitalRXEligibilityService, '_upload_to_sftp')
    @patch.object(CapitalRXEligibilityService, '_cleanup_local_file')
    def test_upload_and_cleanup_success(self, mock_cleanup, mock_upload, service):
        """Test successful upload and cleanup."""
        result = service._initialize_result()
        mock_upload.return_value = True

        with tempfile.NamedTemporaryFile(mode='w', delete=False) as temp_file:
            temp_file.write('test content')
            temp_file_path = temp_file.name

        try:
            service._upload_and_cleanup(
                temp_file_path,
                'new_file.csv',
                'original_file.csv',
                'capitalrx/original_file.csv',
                result
            )

            assert result['files_uploaded'] == 1
            assert len(result['processed_files']) == 1
            assert result['processed_files'][0]['status'] == 'success'
            mock_cleanup.assert_called_once_with(temp_file_path)
        finally:
            if os.path.exists(temp_file_path):
                os.unlink(temp_file_path)

    @patch.object(CapitalRXEligibilityService, '_upload_to_sftp')
    def test_upload_and_cleanup_upload_failure(self, mock_upload, service):
        """Test upload and cleanup with upload failure."""
        result = service._initialize_result()
        mock_upload.side_effect = Exception("Upload failed")

        with tempfile.NamedTemporaryFile(mode='w', delete=False) as temp_file:
            temp_file.write('test content')
            temp_file_path = temp_file.name

        try:
            service._upload_and_cleanup(
                temp_file_path,
                'new_file.csv',
                'original_file.csv',
                'capitalrx/original_file.csv',
                result
            )

            assert result['files_failed'] == 1
            assert len(result['failed_files']) == 1
            assert 'Upload failed' in result['failed_files'][0]['error']
        finally:
            if os.path.exists(temp_file_path):
                os.unlink(temp_file_path)


class TestProcessFiles:
    """Test cases for main process_files method."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'test-secret',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {'port': 22, 'timeout': 30}
                    }
                    return CapitalRXEligibilityService()

    @patch.object(CapitalRXEligibilityService, '_list_s3_files')
    @patch.object(CapitalRXEligibilityService, '_process_single_file')
    def test_process_files_success(self, mock_process_single, mock_list_files, service):
        """Test successful file processing."""
        mock_list_files.return_value = [
            {'key': 'capitalrx/file1.csv', 'filename': 'file1.csv', 'size': 1024},
            {'key': 'capitalrx/file2.csv', 'filename': 'file2.csv', 'size': 2048}
        ]

        def process_side_effect(file_info, result):
            result['files_processed'] += 1
            result['files_uploaded'] += 1

        mock_process_single.side_effect = process_side_effect

        with tempfile.TemporaryDirectory() as temp_dir:
            service.working_dir = temp_dir
            result = service.process_files()

        assert result['success'] is True
        assert result['files_processed'] == 2
        assert result['files_uploaded'] == 2
        assert mock_process_single.call_count == 2

    @patch.object(CapitalRXEligibilityService, '_list_s3_files')
    def test_process_files_no_files_found(self, mock_list_files, service):
        """Test processing when no files are found."""
        mock_list_files.return_value = []

        with tempfile.TemporaryDirectory() as temp_dir:
            service.working_dir = temp_dir
            result = service.process_files()

        assert result['success'] is False
        assert len(result['errors']) == 1
        assert 'No files found' in result['errors'][0]

    @patch.object(CapitalRXEligibilityService, '_list_s3_files')
    @patch.object(CapitalRXEligibilityService, '_process_single_file')
    def test_process_files_with_max_files_limit(self, mock_process_single, mock_list_files, service):
        """Test processing with max_files limit."""
        mock_list_files.return_value = [
            {'key': 'capitalrx/file1.csv', 'filename': 'file1.csv', 'size': 1024},
            {'key': 'capitalrx/file2.csv', 'filename': 'file2.csv', 'size': 2048},
            {'key': 'capitalrx/file3.csv', 'filename': 'file3.csv', 'size': 3072}
        ]

        def process_side_effect(file_info, result):
            result['files_processed'] += 1
            result['files_uploaded'] += 1

        mock_process_single.side_effect = process_side_effect

        with tempfile.TemporaryDirectory() as temp_dir:
            service.working_dir = temp_dir
            result = service.process_files(max_files=2)

        assert result['files_processed'] == 2
        assert mock_process_single.call_count == 2

    @patch.object(CapitalRXEligibilityService, '_list_s3_files')
    @patch.object(CapitalRXEligibilityService, '_process_single_file')
    def test_process_files_with_custom_prefix(self, mock_process_single, mock_list_files, service):
        """Test processing with custom S3 prefix."""
        mock_list_files.return_value = [
            {'key': 'custom/file1.csv', 'filename': 'file1.csv', 'size': 1024}
        ]

        def process_side_effect(file_info, result):
            result['files_processed'] += 1
            result['files_uploaded'] += 1

        mock_process_single.side_effect = process_side_effect

        with tempfile.TemporaryDirectory() as temp_dir:
            service.working_dir = temp_dir
            result = service.process_files(s3_prefix='custom/')

        assert result['success'] is True
        mock_list_files.assert_called_once_with(prefix='custom/')

    @patch.object(CapitalRXEligibilityService, '_list_s3_files')
    @patch.object(CapitalRXEligibilityService, '_process_single_file')
    def test_process_files_partial_success(self, mock_process_single, mock_list_files, service):
        """Test processing with some files failing."""
        mock_list_files.return_value = [
            {'key': 'capitalrx/file1.csv', 'filename': 'file1.csv', 'size': 1024},
            {'key': 'capitalrx/file2.csv', 'filename': 'file2.csv', 'size': 2048}
        ]

        def process_side_effect(file_info, result):
            if file_info['filename'] == 'file1.csv':
                result['files_processed'] += 1
                result['files_uploaded'] += 1
            else:
                result['files_failed'] += 1

        mock_process_single.side_effect = process_side_effect

        with tempfile.TemporaryDirectory() as temp_dir:
            service.working_dir = temp_dir
            result = service.process_files()

        assert result['success'] is True  # At least one file uploaded
        assert result['files_uploaded'] == 1
        assert result['files_failed'] == 1

    @patch.object(CapitalRXEligibilityService, '_list_s3_files')
    @patch.object(CapitalRXEligibilityService, '_process_single_file')
    def test_process_files_all_failures(self, mock_process_single, mock_list_files, service):
        """Test processing when all files fail."""
        mock_list_files.return_value = [
            {'key': 'capitalrx/file1.csv', 'filename': 'file1.csv', 'size': 1024}
        ]

        def process_side_effect(file_info, result):
            result['files_failed'] += 1

        mock_process_single.side_effect = process_side_effect

        with tempfile.TemporaryDirectory() as temp_dir:
            service.working_dir = temp_dir
            result = service.process_files()

        assert result['success'] is False
        assert result['files_uploaded'] == 0
        assert result['files_failed'] == 1

    @patch.object(CapitalRXEligibilityService, '_list_s3_files')
    def test_process_files_exception_handling(self, mock_list_files, service):
        """Test processing with exception during execution."""
        mock_list_files.side_effect = Exception("Unexpected error")

        with tempfile.TemporaryDirectory() as temp_dir:
            service.working_dir = temp_dir
            result = service.process_files()

        assert result['success'] is False
        assert len(result['errors']) == 1
        assert 'Unexpected error' in result['errors'][0]

    @patch.object(CapitalRXEligibilityService, '_list_s3_files')
    @patch.object(CapitalRXEligibilityService, '_process_single_file')
    def test_process_files_creates_working_directory(self, mock_process_single, mock_list_files, service):
        """Test that process_files creates working directory if it doesn't exist."""
        mock_list_files.return_value = [
            {'key': 'capitalrx/file1.csv', 'filename': 'file1.csv', 'size': 1024}
        ]

        def process_side_effect(file_info, result):
            result['files_processed'] += 1
            result['files_uploaded'] += 1

        mock_process_single.side_effect = process_side_effect

        with tempfile.TemporaryDirectory() as temp_dir:
            working_dir = os.path.join(temp_dir, 'new_working_dir')
            service.working_dir = working_dir

            assert not os.path.exists(working_dir)

            result = service.process_files()

            assert os.path.exists(working_dir)
            assert result['success'] is True


class TestRetryBehavior:
    """Test cases for retry behavior."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'test-secret',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {'port': 22, 'timeout': 30}
                    }
                    return CapitalRXEligibilityService()

    def test_download_from_s3_retry_on_failure(self, service):
        """Test that download retries on failure."""
        mock_s3_client = Mock()
        # Fail twice, then succeed
        mock_s3_client.get_object.side_effect = [
            Exception("Temporary error"),
            Exception("Temporary error"),
            b'test content'
        ]
        service.s3_client = mock_s3_client

        with tempfile.TemporaryDirectory() as temp_dir:
            local_path = os.path.join(temp_dir, 'test_file.csv')

            result = service._download_from_s3('capitalrx/test.csv', local_path)

            assert result is True
            assert mock_s3_client.get_object.call_count == 3

    def test_download_from_s3_exhausts_retries(self, service):
        """Test that download fails after exhausting retries."""
        mock_s3_client = Mock()
        mock_s3_client.get_object.side_effect = Exception("Persistent error")
        service.s3_client = mock_s3_client

        with tempfile.TemporaryDirectory() as temp_dir:
            local_path = os.path.join(temp_dir, 'test_file.csv')

            # Retry decorator wraps the exception in RetryError after exhausting retries
            with pytest.raises(RetryError):
                service._download_from_s3('capitalrx/test.csv', local_path)

            # Should have tried 3 times (default retry count)
            assert mock_s3_client.get_object.call_count == 3


class TestEdgeCases:
    """Test cases for edge cases and boundary conditions."""

    @pytest.fixture
    def service(self):
        """Create service instance for testing."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'AWS_REGION': 'us-east-1'}):
            with patch('app.services.capitalrx_eligibility_service.S3Utils'):
                with patch('app.services.capitalrx_eligibility_service.get_vendor_sftp_config') as mock_config:
                    mock_config.return_value = {
                        'secret_name': 'test-secret',
                        'secret_keys': {'host': 'host', 'username': 'user', 'password': 'password'},
                        'sftp_settings': {'port': 22, 'timeout': 30}
                    }
                    return CapitalRXEligibilityService()

    def test_environment_prefix_all_production_envs(self, service):
        """Test environment prefix for all production environment variations."""
        for env in ['development', 'production', 'prod']:
            service.api_env = env
            filename = service._generate_filename()
            assert filename.startswith('P_')

    def test_environment_prefix_non_production(self, service):
        """Test environment prefix for non-production environments."""
        for env in ['test', 'staging', 'local']:
            service.api_env = env
            filename = service._generate_filename()
            assert filename.startswith('T_')

    @patch('app.services.capitalrx_eligibility_service.boto3.resource')
    def test_list_s3_files_case_insensitive_csv(self, mock_boto3_resource, service):
        """Test that CSV filtering is case-insensitive."""
        mock_bucket = Mock()
        mock_obj1 = Mock()
        mock_obj1.key = 'capitalrx/file1.CSV'
        mock_obj1.size = 1024
        mock_obj1.last_modified = datetime(2024, 3, 15, 10, 30, 0)

        mock_obj2 = Mock()
        mock_obj2.key = 'capitalrx/file2.csv'
        mock_obj2.size = 2048
        mock_obj2.last_modified = datetime(2024, 3, 15, 11, 30, 0)

        mock_obj3 = Mock()
        mock_obj3.key = 'capitalrx/file3.Csv'
        mock_obj3.size = 3072
        mock_obj3.last_modified = datetime(2024, 3, 15, 12, 30, 0)

        mock_bucket.objects.filter.return_value = [mock_obj1, mock_obj2, mock_obj3]
        mock_s3_resource = Mock()
        mock_s3_resource.Bucket.return_value = mock_bucket
        mock_boto3_resource.return_value = mock_s3_resource

        files = service._list_s3_files('capitalrx/')

        assert len(files) == 3

    def test_remote_directory_without_trailing_slash(self, service):
        """Test remote path construction without trailing slash in directory."""
        service.vendor_config['sftp_settings']['remote_directory'] = 'uploads'

        remote_dir = service._get_remote_directory()
        assert remote_dir == 'uploads'

    @patch.object(CapitalRXEligibilityService, '_list_s3_files')
    def test_process_files_with_zero_max_files(self, mock_list_files, service):
        """Test processing with max_files=0."""
        mock_list_files.return_value = [
            {'key': 'capitalrx/file1.csv', 'filename': 'file1.csv', 'size': 1024}
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            service.working_dir = temp_dir
            result = service.process_files(max_files=0)

        # Should process no files
        assert result['files_processed'] == 0

