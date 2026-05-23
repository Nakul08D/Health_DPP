"""
Test cases for CMS Directory Scheduler Auto Year Detection
"""

import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime

from app.jobs.scheduler import run_cms_directory_pdf_generation_with_auto_year


class TestCMSDirectorySchedulerAutoYear:
    """Test cases for CMS Directory Scheduler Auto Year Detection functionality"""

    @patch('app.jobs.scheduler.CMSDirectoryService')
    @patch('app.jobs.scheduler.os.getenv')
    @patch('app.jobs.scheduler.datetime')
    def test_auto_year_detection_2025(self, mock_datetime, mock_getenv, mock_service_class):
        """Test auto year detection for 2025"""
        # Mock current year as 2025
        mock_datetime.now.return_value = datetime(2025, 6, 15)
        
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'local',
            'S3_BUCKET': None
        }.get(key, default)
        
        # Mock service instance
        mock_service = MagicMock()
        mock_service.generate_and_upload.return_value = {
            'local_path': '/path/to/cms_directory.pdf'
        }
        mock_service_class.return_value = mock_service
        
        # Execute function
        result = run_cms_directory_pdf_generation_with_auto_year()
        
        # Assertions
        assert result is True
        mock_service_class.assert_called_once_with(year="2025")
        mock_service.generate_and_upload.assert_called_once_with(upload_to_s3=False)

    @patch('app.jobs.scheduler.CMSDirectoryService')
    @patch('app.jobs.scheduler.os.getenv')
    @patch('app.jobs.scheduler.datetime')
    def test_auto_year_detection_2026(self, mock_datetime, mock_getenv, mock_service_class):
        """Test auto year detection for 2026"""
        # Mock current year as 2026
        mock_datetime.now.return_value = datetime(2026, 3, 10)
        
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'S3_BUCKET': 'test-bucket'
        }.get(key, default)
        
        # Mock service instance
        mock_service = MagicMock()
        mock_service.generate_and_upload.return_value = {
            'local_path': '/path/to/cms_directory.pdf',
            's3_key': 'cms-directory/cms_directory.pdf'
        }
        mock_service_class.return_value = mock_service
        
        # Execute function
        result = run_cms_directory_pdf_generation_with_auto_year()
        
        # Assertions
        assert result is True
        mock_service_class.assert_called_once_with(year="2026")
        mock_service.generate_and_upload.assert_called_once_with(upload_to_s3=True)

    @patch('app.jobs.scheduler.CMSDirectoryService')
    @patch('app.jobs.scheduler.os.getenv')
    @patch('app.jobs.scheduler.datetime')
    def test_auto_year_detection_future_year(self, mock_datetime, mock_getenv, mock_service_class):
        """Test auto year detection for future years (should use 2026 config)"""
        # Mock current year as 2030
        mock_datetime.now.return_value = datetime(2030, 1, 1)
        
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'S3_BUCKET': 'test-bucket'
        }.get(key, default)
        
        # Mock service instance
        mock_service = MagicMock()
        mock_service.generate_and_upload.return_value = {
            'local_path': '/path/to/cms_directory.pdf'
        }
        mock_service_class.return_value = mock_service
        
        # Execute function
        result = run_cms_directory_pdf_generation_with_auto_year()
        
        # Assertions
        assert result is True
        mock_service_class.assert_called_once_with(year="2026")  # Should use 2026 config for future years

    @patch('app.jobs.scheduler.CMSDirectoryService')
    @patch('app.jobs.scheduler.os.getenv')
    @patch('app.jobs.scheduler.datetime')
    def test_auto_year_detection_past_year(self, mock_datetime, mock_getenv, mock_service_class):
        """Test auto year detection for past years (should fallback to 2025)"""
        # Mock current year as 2024
        mock_datetime.now.return_value = datetime(2024, 12, 31)
        
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'local',
            'S3_BUCKET': None
        }.get(key, default)
        
        # Mock service instance
        mock_service = MagicMock()
        mock_service.generate_and_upload.return_value = {
            'local_path': '/path/to/cms_directory.pdf'
        }
        mock_service_class.return_value = mock_service
        
        # Execute function
        result = run_cms_directory_pdf_generation_with_auto_year()
        
        # Assertions
        assert result is True
        mock_service_class.assert_called_once_with(year="2025")  # Should fallback to 2025 for past years

    @patch('app.jobs.scheduler.CMSDirectoryService')
    @patch('app.jobs.scheduler.os.getenv')
    @patch('app.jobs.scheduler.datetime')
    def test_auto_year_detection_error_handling(self, mock_datetime, mock_getenv, mock_service_class):
        """Test error handling in auto year detection"""
        # Mock current year as 2025
        mock_datetime.now.return_value = datetime(2025, 6, 15)

        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'local',
            'S3_BUCKET': None
        }.get(key, default)

        # Mock service to raise exception
        mock_service_class.side_effect = Exception("Service initialization failed")

        # Execute function
        result = run_cms_directory_pdf_generation_with_auto_year()

        # Assertions
        assert result is False
        mock_service_class.assert_called_once_with(year="2025")

    @patch('app.jobs.scheduler.CMSDirectoryService')
    @patch('app.jobs.scheduler.os.getenv')
    @patch('app.jobs.scheduler.datetime')
    def test_auto_year_detection_empty_s3_bucket(self, mock_datetime, mock_getenv, mock_service_class):
        """Test auto year detection with empty S3 bucket (should not upload)"""
        # Mock current year as 2025
        mock_datetime.now.return_value = datetime(2025, 6, 15)

        # Mock environment variables with empty S3_BUCKET
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'S3_BUCKET': ''  # Empty string should be treated as no bucket
        }.get(key, default)

        # Mock service instance
        mock_service = MagicMock()
        mock_service.generate_and_upload.return_value = {
            'local_path': '/path/to/cms_directory.pdf'
        }
        mock_service_class.return_value = mock_service

        # Execute function
        result = run_cms_directory_pdf_generation_with_auto_year()

        # Assertions
        assert result is True
        mock_service_class.assert_called_once_with(year="2025")
        mock_service.generate_and_upload.assert_called_once_with(upload_to_s3=False)  # Should not upload with empty bucket
