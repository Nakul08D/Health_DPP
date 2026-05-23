"""
Comprehensive test suite for CMS Directory Job.
Tests job execution, command line argument parsing, and environment handling.
"""

import pytest
import sys
from unittest.mock import Mock, patch, MagicMock
from io import StringIO

from app.jobs.cms_directory_job import main
from app.utils.logging_utils import setup_logging

logger = setup_logging()


class TestCMSDirectoryJob:
    """Test suite for CMS Directory Job."""

    @pytest.fixture
    def mock_cms_service(self):
        """Mock CMS Directory Service."""
        mock_service = Mock()
        mock_service.generate_and_upload.return_value = {
            'local_path': '/output/CMS_Provider_Directory.pdf',
            's3_key': 'cms-provider-directory/CMS_Provider_Directory.pdf'
        }
        return mock_service

    @pytest.fixture
    def mock_cms_service_class(self, mock_cms_service):
        """Mock CMS Directory Service class."""
        with patch('app.jobs.cms_directory_job.CMSDirectoryService', return_value=mock_cms_service) as mock_class:
            yield mock_class

    def test_main_default_2025(self, mock_cms_service_class, mock_cms_service):
        """Test main function with default 2025 year."""
        with patch.object(sys, 'argv', ['cms_directory_job.py']):
            with patch.dict('os.environ', {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'}):
                main()

        # Should create service with 2025 year
        mock_cms_service_class.assert_called_once_with(year='2025')

        # Should call generate_and_upload with upload_to_s3=True for production with S3_BUCKET
        mock_cms_service.generate_and_upload.assert_called_once_with(upload_to_s3=True)

    def test_main_explicit_2025(self, mock_cms_service_class, mock_cms_service):
        """Test main function with explicit 2025 year."""
        with patch.object(sys, 'argv', ['cms_directory_job.py', '2025']):
            with patch.dict('os.environ', {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'}):
                main()

        mock_cms_service_class.assert_called_once_with(year='2025')
        mock_cms_service.generate_and_upload.assert_called_once_with(upload_to_s3=True)

    def test_main_2026(self, mock_cms_service_class, mock_cms_service):
        """Test main function with 2026 year."""
        with patch.object(sys, 'argv', ['cms_directory_job.py', '2026']):
            with patch.dict('os.environ', {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'}):
                main()

        mock_cms_service_class.assert_called_once_with(year='2026')
        mock_cms_service.generate_and_upload.assert_called_once_with(upload_to_s3=True)

    def test_main_local_environment(self, mock_cms_service_class, mock_cms_service):
        """Test main function in local environment."""
        with patch.object(sys, 'argv', ['cms_directory_job.py']):
            with patch.dict('os.environ', {'API_ENV': 'local'}):
                main()
        
        # Should not upload to S3 in local environment
        mock_cms_service.generate_and_upload.assert_called_once_with(upload_to_s3=False)

    def test_main_development_environment(self, mock_cms_service_class, mock_cms_service):
        """Test main function in development environment."""
        with patch.object(sys, 'argv', ['cms_directory_job.py']):
            with patch.dict('os.environ', {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'}):
                main()

        # Should upload to S3 in development environment with S3_BUCKET
        mock_cms_service.generate_and_upload.assert_called_once_with(upload_to_s3=True)

    def test_main_no_s3_bucket(self, mock_cms_service_class, mock_cms_service):
        """Test main function without S3 bucket configured."""
        with patch.object(sys, 'argv', ['cms_directory_job.py']):
            with patch.dict('os.environ', {'API_ENV': 'production', 'S3_BUCKET': ''}, clear=False):
                main()

        # Should not upload to S3 without bucket configured
        mock_cms_service.generate_and_upload.assert_called_once_with(upload_to_s3=False)

    def test_main_invalid_year(self, mock_cms_service_class):
        """Test main function with invalid year - argparse will handle this."""
        with patch.object(sys, 'argv', ['cms_directory_job.py', '2024']):
            with pytest.raises(SystemExit):
                main()

        # Should not create service due to argparse error
        mock_cms_service_class.assert_not_called()

    def test_main_service_exception(self, mock_cms_service_class, mock_cms_service):
        """Test main function when service raises exception."""
        mock_cms_service.generate_and_upload.side_effect = Exception('Service error')

        with patch.object(sys, 'argv', ['cms_directory_job.py']):
            with patch.dict('os.environ', {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'}):
                result = main()

        # Should return exit code 1 for failure
        assert result == 1

    def test_main_success_with_s3_upload(self, mock_cms_service_class, mock_cms_service):
        """Test successful execution with S3 upload."""
        mock_cms_service.generate_and_upload.return_value = {
            'local_path': '/output/CMS_Provider_Directory.pdf',
            's3_key': 'cms-provider-directory/CMS_Provider_Directory.pdf'
        }
        
        with patch.object(sys, 'argv', ['cms_directory_job.py']):
            with patch.dict('os.environ', {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'}):
                result = main()

        # Should return exit code 0 for success
        assert result == 0

    def test_main_success_local_only(self, mock_cms_service_class, mock_cms_service):
        """Test successful execution without S3 upload."""
        mock_cms_service.generate_and_upload.return_value = {
            'local_path': '/output/CMS_Provider_Directory.pdf',
            's3_key': None
        }

        with patch.object(sys, 'argv', ['cms_directory_job.py']):
            with patch.dict('os.environ', {'API_ENV': 'local'}):
                result = main()

        # Should return exit code 0 for success
        assert result == 0
    def test_main_environment_variable_handling(self, mock_cms_service_class, mock_cms_service):
        """Test environment variable handling."""
        # Test with missing API_ENV (should default to production behavior)
        with patch.object(sys, 'argv', ['cms_directory_job.py']):
            with patch.dict('os.environ', {'S3_BUCKET': 'test-bucket'}):
                main()

        # Should default to upload_to_s3=True when API_ENV is not set but S3_BUCKET is set
        mock_cms_service.generate_and_upload.assert_called_once_with(upload_to_s3=True)
