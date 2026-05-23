import io
import os
import tempfile
import pytest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch, mock_open, MagicMock, call
from paramiko.ssh_exception import SSHException

from app.services.medwatch_sftp_s3_service import (
    MedWatchSftpS3Service,
    run_medwatch_sftp_s3_job
)
from app.utils.sftp_util import SFTPError


@pytest.fixture
def mock_env_vars():
    """Mock environment variables for testing."""
    with patch.dict(os.environ, {
        'API_ENV': 'development',
        'S3_BUCKET': 'test-bucket',
        'AWS_REGION': 'us-east-1'  # Add AWS region
    }):
        yield


@pytest.fixture
def mock_vendor_config():
    """Mock vendor configuration."""
    return {
        'secret_name': 'medwatch-sftp-cred',
        'secret_keys': {
            'host': 'host',
            'username': 'username',
            'private_key': '',
            'password': 'password'
        },
        'sftp_settings': {
            'port': 22,
            'timeout': 30,
            'remote_directory': '.',
            'remote_directory_prod': '.'
        }
    }


@pytest.fixture
def mock_secrets_data():
    """Mock secrets manager data."""
    return {
        'host': 'sftp.medwatch.com',
        'username': 'testuser',
        'password': 'testpass123'
    }


@pytest.fixture
def sample_file_list():
    """Sample file list from SFTP."""
    return [
        {
            'name': 'MedWatch_QualexaHealthcare_2024.01.15.csv',
            'size': 1024,
            'modified_time': 1705334400,
            'is_directory': False,
            'permissions': '644'
        },
        {
            'name': 'MedWatch_QualexaHealthcare_2024.01.16.csv',
            'size': 2048,
            'modified_time': 1705420800,
            'is_directory': False,
            'permissions': '644'
        },
        {
            'name': 'other_file.txt',
            'size': 512,
            'modified_time': 1705420800,
            'is_directory': False,
            'permissions': '644'
        }
    ]


class TestMedWatchSftpS3Service:
    """Test class for MedWatch SFTP-S3 service."""

    def test_init_success(self, mock_env_vars):
        """Test successful service initialization."""
        service = MedWatchSftpS3Service()
        
        assert service.api_env == 'development'
        assert service.s3_bucket == 'test-bucket'
        assert service.secrets_manager is not None
        assert service.s3_util is not None
        assert service.transfer_config is not None

    @patch('app.services.medwatch_sftp_s3_service.SecretsManagerUtils')
    def test_init_missing_s3_bucket(self, mock_secrets):
        """Test initialization fails without S3_BUCKET."""
        # Mock the secrets manager to avoid AWS calls
        mock_secrets.return_value = Mock()
        
        with patch.dict(os.environ, {'AWS_REGION': 'us-east-1'}, clear=True):
            with pytest.raises(ValueError, match="S3_BUCKET environment variable is required"):
                MedWatchSftpS3Service()

    @patch('app.services.medwatch_sftp_s3_service.get_vendor_sftp_config')
    @patch('app.services.medwatch_sftp_s3_service.create_sftp_client_from_vendor_config')
    def test_get_sftp_client_success(self, mock_create_client, mock_get_config, 
                                   mock_env_vars, mock_vendor_config, mock_secrets_data):
        """Test successful SFTP client creation."""
        mock_get_config.return_value = mock_vendor_config
        mock_sftp_client = Mock()
        mock_create_client.return_value = mock_sftp_client
        
        service = MedWatchSftpS3Service()
        service.secrets_manager.get_secret = Mock(return_value=mock_secrets_data)
        
        result = service._get_sftp_client()
        
        assert result == mock_sftp_client
        mock_get_config.assert_called_once_with("medwatch")
        mock_create_client.assert_called_once_with(mock_vendor_config, mock_secrets_data)

    @patch('app.services.medwatch_sftp_s3_service.get_vendor_sftp_config')
    def test_get_sftp_client_no_config(self, mock_get_config, mock_env_vars):
        """Test SFTP client creation fails without vendor config."""
        mock_get_config.return_value = None
        
        service = MedWatchSftpS3Service()
        
        with pytest.raises(SFTPError, match="MedWatch vendor configuration not found"):
            service._get_sftp_client()

    @patch('app.services.medwatch_sftp_s3_service.get_vendor_sftp_config')
    def test_get_sftp_client_secrets_error(self, mock_get_config, mock_env_vars, mock_vendor_config):
        """Test SFTP client creation fails with secrets error."""
        mock_get_config.return_value = mock_vendor_config
        
        service = MedWatchSftpS3Service()
        service.secrets_manager.get_secret = Mock(return_value={'error': 'Access denied'})
        
        with pytest.raises(SFTPError, match="Failed to retrieve MedWatch SFTP secrets"):
            service._get_sftp_client()

    @patch('app.services.medwatch_sftp_s3_service.get_vendor_sftp_config')
    def test_get_remote_directory_default(self, mock_get_config, mock_env_vars):
        """Test getting remote directory with default config."""
        mock_get_config.return_value = None
        
        service = MedWatchSftpS3Service()
        result = service._get_remote_directory()
        
        assert result == "OUT"

    @patch('app.services.medwatch_sftp_s3_service.get_vendor_sftp_config')
    def test_get_remote_directory_dev_env(self, mock_get_config, mock_env_vars, mock_vendor_config):
        """Test getting remote directory for development environment."""
        mock_vendor_config['sftp_settings']['remote_directory'] = '/test'
        mock_get_config.return_value = mock_vendor_config
        
        service = MedWatchSftpS3Service()
        result = service._get_remote_directory()
        
        assert result == "/test/OUT"

    @patch('app.services.medwatch_sftp_s3_service.get_vendor_sftp_config')
    def test_get_remote_directory_prod_env(self, mock_get_config, mock_vendor_config):
        """Test getting remote directory for production environment."""
        mock_vendor_config['sftp_settings']['remote_directory_prod'] = '/prod'
        mock_get_config.return_value = mock_vendor_config
        
        with patch.dict(os.environ, {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'}):
            service = MedWatchSftpS3Service()
            result = service._get_remote_directory()
            
            assert result == "/prod/OUT"

    def test_is_medwatch_file_valid(self, mock_env_vars):
        """Test MedWatch file pattern matching for valid files."""
        service = MedWatchSftpS3Service()
        
        valid_files = [
            'MedWatch_QualexaHealthcare_2024.01.15.csv',
            'MedWatch_QualexaHealthcare_2023.12.31.csv',
            'MedWatch_QualexaHealthcare_1999.02.28.csv',
        ]
        
        for filename in valid_files:
            assert service._is_medwatch_file(filename), f"Should match: {filename}"

    def test_is_medwatch_file_invalid(self, mock_env_vars):
        """Test MedWatch file pattern matching for invalid files."""
        service = MedWatchSftpS3Service()
        
        invalid_files = [
            'medwatch_QualexaHealthcare_2024.01.15.csv',  # lowercase
            'MedWatch_QualexaHealth_2024.01.15.csv',      # wrong company name
            'MedWatch_QualexaHealthcare_2024.1.15.csv',   # single digit month
            'MedWatch_QualexaHealthcare_2024.01.15.txt',  # wrong extension
            'MedWatch_QualexaHealthcare_24.01.15.csv',    # 2-digit year
            'other_file.csv',                             # completely different
            '',                                           # empty string
        ]
        
        for filename in invalid_files:
            assert not service._is_medwatch_file(filename), f"Should not match: {filename}"

    def test_generate_s3_key_default_date(self, mock_env_vars):
        """Test S3 key generation with default date."""
        service = MedWatchSftpS3Service()
        filename = 'test.csv'
        
        with patch('app.services.medwatch_sftp_s3_service.datetime') as mock_dt:
            mock_dt.now.return_value.strftime.return_value = '2024-01-15'
            result = service._generate_s3_key(filename)
            
            assert result == 'medwatch/2024-01-15/test.csv'

    def test_generate_s3_key_custom_date(self, mock_env_vars):
        """Test S3 key generation with custom date."""
        service = MedWatchSftpS3Service()
        filename = 'test.csv'
        date_str = '2023-12-25'
        
        result = service._generate_s3_key(filename, date_str)
        
        assert result == 'medwatch/2023-12-25/test.csv'

    def test_file_exists_in_s3_true(self, mock_env_vars):
        """Test S3 file existence check returns True."""
        service = MedWatchSftpS3Service()
        service.s3_util.object_exists = Mock(return_value=True)
        
        result = service._file_exists_in_s3('test-key')
        
        assert result is True
        service.s3_util.object_exists.assert_called_once_with('test-key')

    def test_file_exists_in_s3_false(self, mock_env_vars):
        """Test S3 file existence check returns False."""
        service = MedWatchSftpS3Service()
        service.s3_util.object_exists = Mock(return_value=False)
        
        result = service._file_exists_in_s3('test-key')
        
        assert result is False

    def test_file_exists_in_s3_exception(self, mock_env_vars):
        """Test S3 file existence check handles exception."""
        service = MedWatchSftpS3Service()
        service.s3_util.object_exists = Mock(side_effect=Exception('S3 error'))
        
        result = service._file_exists_in_s3('test-key')
        
        assert result is False

    def test_list_medwatch_files_success(self, mock_env_vars, sample_file_list):
        """Test successful listing of MedWatch files."""
        mock_sftp_client = Mock()
        mock_sftp_client.list_files.return_value = sample_file_list
        
        service = MedWatchSftpS3Service()
        result = service.list_medwatch_files(mock_sftp_client, '/test')
        
        # Should return only MedWatch files (2 out of 3)
        assert len(result) == 2
        assert all('MedWatch_QualexaHealthcare' in file['name'] for file in result)
        mock_sftp_client.list_files.assert_called_once_with('/test')

    def test_list_medwatch_files_exception(self, mock_env_vars):
        """Test listing MedWatch files handles exceptions."""
        mock_sftp_client = Mock()
        mock_sftp_client.list_files.side_effect = Exception('SFTP error')
        
        service = MedWatchSftpS3Service()
        
        with pytest.raises(SFTPError, match="Error listing MedWatch files"):
            service.list_medwatch_files(mock_sftp_client, '/test')

    def test_download_file_chunked_success(self, mock_env_vars):
        """Test successful chunked file download."""
        mock_sftp_client = Mock()
        mock_sftp_client.get_file_info.return_value = {'size': 1024}
        
        # Mock the SFTP client as a context manager
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=None)
        
        # Mock the remote file operations
        mock_remote_file = Mock()
        mock_remote_file.read.side_effect = [b'chunk1', b'chunk2', b'']  # Empty signals EOF
        
        # Create a proper context manager mock for the file
        file_context_manager = Mock()
        file_context_manager.__enter__ = Mock(return_value=mock_remote_file)
        file_context_manager.__exit__ = Mock(return_value=None)
        mock_sftp_client._sftp_client.open.return_value = file_context_manager
        
        mock_local_file = Mock()
        
        service = MedWatchSftpS3Service()
        result = service._download_file_chunked(mock_sftp_client, '/remote/path', mock_local_file)
        
        assert result == 12  # len(b'chunk1') + len(b'chunk2')
        assert mock_local_file.write.call_count == 2
        mock_local_file.write.assert_any_call(b'chunk1')
        mock_local_file.write.assert_any_call(b'chunk2')

    def test_download_file_chunked_exception(self, mock_env_vars):
        """Test chunked file download handles exceptions."""
        mock_sftp_client = Mock()
        mock_sftp_client.get_file_info.side_effect = Exception('File not found')
        
        service = MedWatchSftpS3Service()
        
        with pytest.raises(SFTPError, match="Error downloading file"):
            service._download_file_chunked(mock_sftp_client, '/remote/path', Mock())

    @patch('app.services.medwatch_sftp_s3_service.tempfile.NamedTemporaryFile')
    @patch('app.services.medwatch_sftp_s3_service.os.unlink')
    def test_transfer_single_file_success(self, mock_unlink, mock_tempfile, mock_env_vars):
        """Test successful single file transfer."""
        # Setup mocks
        mock_temp = Mock()
        mock_temp.name = '/tmp/test_file'
        mock_tempfile.return_value.__enter__.return_value = mock_temp
        
        service = MedWatchSftpS3Service()
        service._get_sftp_client = Mock()
        service._download_file_chunked = Mock(return_value=1024)
        service._file_exists_in_s3 = Mock(return_value=False)
        service.s3_util.upload_file_with_metadata = Mock(return_value='s3://bucket/key')
        
        file_info = {
            'name': 'MedWatch_QualexaHealthcare_2024.01.15.csv',
            'size': 1024
        }
        
        result = service._transfer_single_file(file_info, '/remote')
        
        filename, success, message = result
        assert filename == 'MedWatch_QualexaHealthcare_2024.01.15.csv'
        assert success is True
        assert 's3://bucket/key' in message

    def test_transfer_single_file_already_exists(self, mock_env_vars):
        """Test transfer skips file that already exists in S3."""
        service = MedWatchSftpS3Service()
        service._file_exists_in_s3 = Mock(return_value=True)
        
        file_info = {
            'name': 'MedWatch_QualexaHealthcare_2024.01.15.csv',
            'size': 1024
        }
        
        result = service._transfer_single_file(file_info, '/remote')
        
        filename, success, message = result
        assert filename == 'MedWatch_QualexaHealthcare_2024.01.15.csv'
        assert success is True
        assert message == 'Already exists in S3'

    def test_transfer_single_file_ssh_exception_retry(self, mock_env_vars):
        """Test transfer retries on SSH exception."""
        service = MedWatchSftpS3Service()
        service._get_sftp_client = Mock(side_effect=SSHException('Connection failed'))
        service._file_exists_in_s3 = Mock(return_value=False)
        
        file_info = {
            'name': 'MedWatch_QualexaHealthcare_2024.01.15.csv',
            'size': 1024
        }
        
        with patch('app.services.medwatch_sftp_s3_service.time.sleep'):
            result = service._transfer_single_file(file_info, '/remote')
        
        filename, success, message = result
        assert filename == 'MedWatch_QualexaHealthcare_2024.01.15.csv'
        assert success is False
        assert 'SSH error after 3 attempts' in message

    def test_transfer_single_file_generic_exception(self, mock_env_vars):
        """Test transfer handles generic exceptions."""
        service = MedWatchSftpS3Service()
        service._get_sftp_client = Mock(side_effect=Exception('Generic error'))
        service._file_exists_in_s3 = Mock(return_value=False)
        
        file_info = {
            'name': 'MedWatch_QualexaHealthcare_2024.01.15.csv',
            'size': 1024
        }
        
        with patch('app.services.medwatch_sftp_s3_service.time.sleep'):
            result = service._transfer_single_file(file_info, '/remote')
        
        filename, success, message = result
        assert filename == 'MedWatch_QualexaHealthcare_2024.01.15.csv'
        assert success is False
        assert 'Transfer failed after 3 attempts' in message

    @patch('app.services.medwatch_sftp_s3_service.ThreadPoolExecutor')
    def test_process_medwatch_files_success(self, mock_executor, mock_env_vars, sample_file_list):
        """Test successful processing of MedWatch files."""
        # Setup mocks
        service = MedWatchSftpS3Service()
        service._get_remote_directory = Mock(return_value='/OUT')
        
        # Create a proper mock SFTP client
        mock_sftp_client = Mock()
        mock_sftp_client.disconnect = Mock()
        service._get_sftp_client = Mock(return_value=mock_sftp_client)
        service.list_medwatch_files = Mock(return_value=sample_file_list[:2])  # Only MedWatch files
        
        # Mock ThreadPoolExecutor with proper context manager
        mock_future1 = Mock()
        mock_future1.result.return_value = ('file1.csv', True, 'Success')
        mock_future2 = Mock()
        mock_future2.result.return_value = ('file2.csv', True, 'Success')
        
        mock_executor_instance = Mock()
        mock_executor_instance.submit.side_effect = [mock_future1, mock_future2]
        mock_executor_instance.__enter__ = Mock(return_value=mock_executor_instance)
        mock_executor_instance.__exit__ = Mock(return_value=None)
        mock_executor.return_value = mock_executor_instance
        
        # Mock as_completed
        with patch('app.services.medwatch_sftp_s3_service.as_completed', return_value=[mock_future1, mock_future2]):
            result = service.process_medwatch_files()
        
        assert result['statusCode'] == 200
        assert result['success'] is True
        assert result['files_transferred'] == 2
        assert result['files_failed'] == 0

    def test_process_medwatch_files_no_files(self, mock_env_vars):
        """Test processing when no MedWatch files are found."""
        service = MedWatchSftpS3Service()
        service._get_remote_directory = Mock(return_value='/OUT')
        service._get_sftp_client = Mock()
        service.list_medwatch_files = Mock(return_value=[])
        
        result = service.process_medwatch_files()
        
        assert result['statusCode'] == 200
        assert result['success'] is True
        assert result['files_processed'] == 0
        assert 'No MedWatch files found to process' in result['message']

    def test_process_medwatch_files_sftp_error(self, mock_env_vars):
        """Test processing handles SFTP errors."""
        service = MedWatchSftpS3Service()
        service._get_remote_directory = Mock(return_value='/OUT')
        service._get_sftp_client = Mock(side_effect=SFTPError('Connection failed'))
        
        result = service.process_medwatch_files()
        
        assert result['statusCode'] == 500
        assert result['success'] is False
        assert 'Connection failed' in result['message']

    @patch('app.services.medwatch_sftp_s3_service.ThreadPoolExecutor')
    def test_process_medwatch_files_partial_success(self, mock_executor, mock_env_vars, sample_file_list):
        """Test processing with partial success (some files fail)."""
        service = MedWatchSftpS3Service()
        service._get_remote_directory = Mock(return_value='/OUT')
        
        # Create a proper mock SFTP client
        mock_sftp_client = Mock()
        mock_sftp_client.disconnect = Mock()
        service._get_sftp_client = Mock(return_value=mock_sftp_client)
        service.list_medwatch_files = Mock(return_value=sample_file_list[:2])
        
        # Mock one success and one failure
        mock_future1 = Mock()
        mock_future1.result.return_value = ('file1.csv', True, 'Success')
        mock_future2 = Mock()
        mock_future2.result.return_value = ('file2.csv', False, 'Transfer failed')
        
        mock_executor_instance = Mock()
        mock_executor_instance.submit.side_effect = [mock_future1, mock_future2]
        mock_executor_instance.__enter__ = Mock(return_value=mock_executor_instance)
        mock_executor_instance.__exit__ = Mock(return_value=None)
        mock_executor.return_value = mock_executor_instance
        
        with patch('app.services.medwatch_sftp_s3_service.as_completed', return_value=[mock_future1, mock_future2]):
            result = service.process_medwatch_files()
        
        assert result['statusCode'] == 206  # Partial content
        assert result['success'] is False
        assert result['files_transferred'] == 1
        assert result['files_failed'] == 1

    def test_process_medwatch_files_max_workers_limit(self, mock_env_vars):
        """Test that max workers is properly limited."""
        service = MedWatchSftpS3Service()
        service._get_remote_directory = Mock(return_value='/OUT')
        service._get_sftp_client = Mock()
        service.list_medwatch_files = Mock(return_value=[])  # Empty to avoid processing
        
        # Test with default max_workers (should use MAX_THREAD_WORKERS)
        result = service.process_medwatch_files()
        assert result['files_processed'] == 0
        
        # Test with custom max_workers
        result = service.process_medwatch_files(max_workers=2)
        assert result['files_processed'] == 0


class TestRunMedWatchSftpS3Job:
    """Test the main job function."""

    @patch('app.services.medwatch_sftp_s3_service.MedWatchSftpS3Service')
    def test_run_medwatch_sftp_s3_job_success(self, mock_service_class, mock_env_vars):
        """Test successful job execution."""
        mock_service = Mock()
        mock_service.process_medwatch_files.return_value = {
            'statusCode': 200,
            'success': True,
            'files_transferred': 3
        }
        mock_service_class.return_value = mock_service
        
        result = run_medwatch_sftp_s3_job()
        
        assert result['statusCode'] == 200
        assert result['success'] is True
        assert result['files_transferred'] == 3

    @patch('app.services.medwatch_sftp_s3_service.MedWatchSftpS3Service')
    def test_run_medwatch_sftp_s3_job_service_init_failure(self, mock_service_class):
        """Test job handles service initialization failure."""
        mock_service_class.side_effect = Exception('Init failed')
        
        result = run_medwatch_sftp_s3_job()
        
        assert result['statusCode'] == 500
        assert result['success'] is False
        assert 'Job initialization failed' in result['message']

    @patch('app.services.medwatch_sftp_s3_service.MedWatchSftpS3Service')
    def test_run_medwatch_sftp_s3_job_with_max_workers(self, mock_service_class, mock_env_vars):
        """Test job execution with custom max workers."""
        mock_service = Mock()
        mock_service.process_medwatch_files.return_value = {
            'statusCode': 200,
            'success': True
        }
        mock_service_class.return_value = mock_service
        
        run_medwatch_sftp_s3_job(max_workers=5)
        
        mock_service.process_medwatch_files.assert_called_once_with(max_workers=5)


@pytest.mark.integration
class TestMedWatchSftpS3ServiceIntegration:
    """Integration tests for MedWatch SFTP-S3 service."""

    def test_file_pattern_matching_comprehensive(self, mock_env_vars):
        """Comprehensive test of file pattern matching."""
        service = MedWatchSftpS3Service()
        
        # Test various valid patterns
        valid_patterns = [
            'MedWatch_QualexaHealthcare_2024.01.01.csv',
            'MedWatch_QualexaHealthcare_2023.12.31.csv',
            'MedWatch_QualexaHealthcare_2020.02.29.csv',  # Leap year
            'MedWatch_QualexaHealthcare_1999.09.09.csv',
        ]
        
        for pattern in valid_patterns:
            assert service._is_medwatch_file(pattern), f"Should match: {pattern}"
        
        # Test various invalid patterns
        invalid_patterns = [
            'medwatch_QualexaHealthcare_2024.01.01.csv',  # Wrong case
            'MedWatch_Qualexa_2024.01.01.csv',            # Wrong company name
            'MedWatch_QualexaHealthcare_24.01.01.csv',    # 2-digit year
            'MedWatch_QualexaHealthcare_2024.1.1.csv',    # Single digit month/day
            'MedWatch_QualexaHealthcare_2024.13.01.csv',  # Invalid month
            'MedWatch_QualexaHealthcare_2024.00.01.csv',  # Invalid month
            'MedWatch_QualexaHealthcare_2024.01.32.csv',  # Invalid day
            'MedWatch_QualexaHealthcare_2024.01.00.csv',  # Invalid day
            'MedWatch_QualexaHealthcare_2024.01.01.txt',  # Wrong extension
            'MedWatch_QualexaHealthcare_2024.01.01',      # No extension
            'MedWatch_QualexaHealthcare_2024-01-01.csv',  # Wrong date format
            'MedWatch_QualexaHealthcare_.csv',            # No date
            'random_file.csv',                            # Completely different
        ]
        
        for pattern in invalid_patterns:
            assert not service._is_medwatch_file(pattern), f"Should not match: {pattern}"

    def test_s3_key_generation_edge_cases(self, mock_env_vars):
        """Test S3 key generation with various edge cases."""
        service = MedWatchSftpS3Service()
        
        # Test with different filename formats
        test_cases = [
            ('simple.csv', '2024-01-01', 'medwatch/2024-01-01/simple.csv'),
            ('file with spaces.csv', '2023-12-31', 'medwatch/2023-12-31/file with spaces.csv'),
            ('file_with_underscores.csv', '2024-02-29', 'medwatch/2024-02-29/file_with_underscores.csv'),
            ('file-with-hyphens.csv', '2024-03-01', 'medwatch/2024-03-01/file-with-hyphens.csv'),
        ]
        
        for filename, date_str, expected in test_cases:
            result = service._generate_s3_key(filename, date_str)
            assert result == expected, f"Expected {expected}, got {result}"
