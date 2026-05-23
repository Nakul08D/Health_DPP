"""
Test suite for CapitalRX Eligibility Job.

This module contains comprehensive tests for the CapitalRX eligibility job,
covering job execution, logging, error handling, and health checks.
"""

import os
import sys
import pytest
import logging
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch, call, MagicMock

from app.jobs.capitalrx_eligibility_job import (
    run_capitalrx_eligibility_job,
    health_check_capitalrx,
    main,
    _log_processing_success,
    _log_processing_failure
)
from app.services.capitalrx_eligibility_service import CapitalRXEligibilityService
from app.constants import CAPITALRX_BASE_PREFIX


class TestRunCapitalRXEligibilityJob:
    """Test cases for run_capitalrx_eligibility_job function."""

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'development'})
    def test_run_job_success(self, mock_service_class):
        """Test successful job execution."""
        # Setup mock service
        mock_service = Mock()
        mock_result = {
            'success': True,
            'timestamp': '2024-03-15T10:30:00',
            'files_processed': 3,
            'files_uploaded': 3,
            'files_failed': 0,
            'processed_files': [
                {'original_filename': 'file1.csv', 'new_filename': 'P_ELIG_STANDARD_MEDICARE_20240315_P103000.CSV'},
                {'original_filename': 'file2.csv', 'new_filename': 'P_ELIG_STANDARD_MEDICARE_20240315_P103001.CSV'},
                {'original_filename': 'file3.csv', 'new_filename': 'P_ELIG_STANDARD_MEDICARE_20240315_P103002.CSV'}
            ]
        }
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        # Run job
        result = run_capitalrx_eligibility_job()

        # Verify service was initialized correctly
        mock_service_class.assert_called_once_with(s3_bucket='test-bucket', s3_prefix=None)

        # Verify process_files was called
        mock_service.process_files.assert_called_once_with(s3_prefix=None, max_files=None)

        # Verify result
        assert result['success'] is True
        assert result['files_processed'] == 3
        assert result['files_uploaded'] == 3
        assert result['files_failed'] == 0

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'production'})
    def test_run_job_with_custom_prefix(self, mock_service_class):
        """Test job execution with custom S3 prefix."""
        mock_service = Mock()
        mock_result = {'success': True, 'files_processed': 1, 'files_uploaded': 1, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        # Run job with custom prefix
        result = run_capitalrx_eligibility_job(s3_prefix='custom-prefix/')

        # Verify service was initialized with custom prefix
        mock_service_class.assert_called_once_with(s3_bucket='test-bucket', s3_prefix='custom-prefix/')

        # Verify process_files was called with custom prefix
        mock_service.process_files.assert_called_once_with(s3_prefix='custom-prefix/', max_files=None)

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'development'})
    def test_run_job_with_max_files_limit(self, mock_service_class):
        """Test job execution with max files limit."""
        mock_service = Mock()
        mock_result = {'success': True, 'files_processed': 5, 'files_uploaded': 5, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        # Run job with max files limit
        result = run_capitalrx_eligibility_job(max_files=5)

        # Verify process_files was called with max_files
        mock_service.process_files.assert_called_once_with(s3_prefix=None, max_files=5)

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'production'})
    def test_run_job_with_failures(self, mock_service_class):
        """Test job execution with some file failures."""
        mock_service = Mock()
        mock_result = {
            'success': False,
            'timestamp': '2024-03-15T10:30:00',
            'files_processed': 3,
            'files_uploaded': 2,
            'files_failed': 1,
            'errors': ['Failed to upload file1.csv'],
            'failed_files': [
                {'filename': 'file1.csv', 'error': 'SFTP connection failed'}
            ]
        }
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        # Run job
        result = run_capitalrx_eligibility_job()

        # Verify result shows failure
        assert result['success'] is False
        assert result['files_failed'] == 1
        assert len(result['errors']) > 0

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'development'})
    def test_run_job_service_exception(self, mock_service_class):
        """Test job execution when service raises exception."""
        # Setup mock to raise exception
        mock_service_class.side_effect = Exception("Service initialization failed")

        # Run job
        result = run_capitalrx_eligibility_job()

        # Verify error result
        assert result['success'] is False
        assert 'Service initialization failed' in result['errors'][0]
        assert result['files_processed'] == 0
        assert result['vendor_name'] == 'capitalrx'

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'local'})
    def test_run_job_uses_default_prefix(self, mock_service_class):
        """Test that job uses CAPITALRX_BASE_PREFIX when no prefix provided."""
        mock_service = Mock()
        mock_result = {'success': True, 'files_processed': 0, 'files_uploaded': 0, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        # Run job without prefix
        result = run_capitalrx_eligibility_job()

        # Verify service was initialized without prefix (will use default internally)
        mock_service_class.assert_called_once_with(s3_bucket='test-bucket', s3_prefix=None)

    @patch('app.jobs.capitalrx_eligibility_job.logger')
    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'production'})
    def test_run_job_logging_configuration(self, mock_service_class, mock_logger):
        """Test that job logs configuration details."""
        mock_service = Mock()
        mock_result = {'success': True, 'files_processed': 0, 'files_uploaded': 0, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        # Run job
        run_capitalrx_eligibility_job(s3_prefix='test-prefix/', max_files=10)

        # Verify configuration was logged
        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]

        # Check for key log messages
        assert any('Starting CapitalRX Eligibility File Processing Job' in msg for msg in info_calls)
        assert any('test-bucket' in msg for msg in info_calls)
        assert any('production' in msg for msg in info_calls)
        assert any('test-prefix/' in msg for msg in info_calls)
        assert any('10' in msg for msg in info_calls)


class TestLogProcessingSuccess:
    """Test cases for _log_processing_success function."""

    @patch('app.jobs.capitalrx_eligibility_job.logger')
    def test_log_success_with_processed_files(self, mock_logger):
        """Test logging successful processing with files."""
        result = {
            'timestamp': '2024-03-15T10:30:00',
            'files_processed': 2,
            'files_uploaded': 2,
            'files_failed': 0,
            'processed_files': [
                {'original_filename': 'file1.csv', 'new_filename': 'P_ELIG_STANDARD_MEDICARE_20240315_P103000.CSV'},
                {'original_filename': 'file2.csv', 'new_filename': 'P_ELIG_STANDARD_MEDICARE_20240315_P103001.CSV'}
            ]
        }

        _log_processing_success(result)

        # Verify success message was logged
        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        assert any('SUCCESS' in msg for msg in info_calls)
        assert any('Files Processed: 2' in msg for msg in info_calls)
        assert any('file1.csv' in msg for msg in info_calls)
        assert any('file2.csv' in msg for msg in info_calls)

    @patch('app.jobs.capitalrx_eligibility_job.logger')
    def test_log_success_without_processed_files(self, mock_logger):
        """Test logging successful processing without files."""
        result = {
            'timestamp': '2024-03-15T10:30:00',
            'files_processed': 0,
            'files_uploaded': 0,
            'files_failed': 0
        }

        _log_processing_success(result)

        # Verify success message was logged
        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        assert any('SUCCESS' in msg for msg in info_calls)
        assert any('Files Processed: 0' in msg for msg in info_calls)


class TestLogProcessingFailure:
    """Test cases for _log_processing_failure function."""

    @patch('app.jobs.capitalrx_eligibility_job.logger')
    def test_log_failure_with_errors(self, mock_logger):
        """Test logging processing failure with errors."""
        result = {
            'timestamp': '2024-03-15T10:30:00',
            'files_processed': 2,
            'files_uploaded': 1,
            'files_failed': 1,
            'errors': ['SFTP connection failed', 'File upload timeout'],
            'failed_files': [
                {'filename': 'file1.csv', 'error': 'SFTP connection failed'}
            ]
        }

        _log_processing_failure(result)

        # Verify failure message was logged
        error_calls = [call.args[0] for call in mock_logger.error.call_args_list]
        assert any('FAILED' in msg for msg in error_calls)
        assert any('Files Failed: 1' in msg for msg in error_calls)
        assert any('SFTP connection failed' in msg for msg in error_calls)
        assert any('file1.csv' in msg for msg in error_calls)

    @patch('app.jobs.capitalrx_eligibility_job.logger')
    def test_log_failure_without_details(self, mock_logger):
        """Test logging processing failure without detailed errors."""
        result = {
            'timestamp': '2024-03-15T10:30:00',
            'files_processed': 0,
            'files_uploaded': 0,
            'files_failed': 0
        }

        _log_processing_failure(result)

        # Verify failure message was logged
        error_calls = [call.args[0] for call in mock_logger.error.call_args_list]
        assert any('FAILED' in msg for msg in error_calls)


class TestHealthCheckCapitalRX:
    """Test cases for health_check_capitalrx function."""

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket'})
    def test_health_check_success(self, mock_service_class):
        """Test successful health check."""
        mock_service = Mock()
        mock_service_class.return_value = mock_service

        result = health_check_capitalrx()

        assert result is True
        mock_service_class.assert_called_once_with(s3_bucket='test-bucket')

    @patch('app.jobs.capitalrx_eligibility_job.logger')
    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {}, clear=True)
    def test_health_check_missing_s3_bucket(self, mock_service_class, mock_logger):
        """Test health check with missing S3_BUCKET."""
        mock_service = Mock()
        mock_service_class.return_value = mock_service

        result = health_check_capitalrx()

        # Should still pass but log warning
        assert result is True
        mock_logger.warning.assert_called_once()
        warning_msg = mock_logger.warning.call_args[0][0]
        assert 'S3_BUCKET' in warning_msg

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket'})
    def test_health_check_service_failure(self, mock_service_class):
        """Test health check when service initialization fails."""
        mock_service_class.side_effect = Exception("Service initialization failed")

        result = health_check_capitalrx()

        assert result is False


class TestMainFunction:
    """Test cases for main function."""

    @patch('app.jobs.capitalrx_eligibility_job.run_capitalrx_eligibility_job')
    @patch('sys.argv', ['capitalrx_eligibility_job.py'])
    def test_main_no_arguments(self, mock_run_job):
        """Test main function with no command line arguments."""
        mock_run_job.return_value = {'success': True}

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 0
        mock_run_job.assert_called_once_with(s3_prefix=None, max_files=None)

    @patch('app.jobs.capitalrx_eligibility_job.run_capitalrx_eligibility_job')
    @patch('sys.argv', ['capitalrx_eligibility_job.py', 'custom-prefix/'])
    def test_main_with_prefix_argument(self, mock_run_job):
        """Test main function with custom prefix argument."""
        mock_run_job.return_value = {'success': True}

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 0
        mock_run_job.assert_called_once_with(s3_prefix='custom-prefix/', max_files=None)

    @patch('app.jobs.capitalrx_eligibility_job.run_capitalrx_eligibility_job')
    @patch('sys.argv', ['capitalrx_eligibility_job.py', '', '10'])
    def test_main_with_empty_prefix_and_max_files(self, mock_run_job):
        """Test main function with empty prefix and max files."""
        mock_run_job.return_value = {'success': True}

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 0
        # Empty string should be converted to None
        mock_run_job.assert_called_once_with(s3_prefix=None, max_files=10)

    @patch('app.jobs.capitalrx_eligibility_job.run_capitalrx_eligibility_job')
    @patch('sys.argv', ['capitalrx_eligibility_job.py', 'test-prefix/', '5'])
    def test_main_with_both_arguments(self, mock_run_job):
        """Test main function with both prefix and max files arguments."""
        mock_run_job.return_value = {'success': True}

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 0
        mock_run_job.assert_called_once_with(s3_prefix='test-prefix/', max_files=5)

    @patch('app.jobs.capitalrx_eligibility_job.run_capitalrx_eligibility_job')
    @patch('sys.argv', ['capitalrx_eligibility_job.py'])
    def test_main_job_failure(self, mock_run_job):
        """Test main function when job fails."""
        mock_run_job.return_value = {'success': False, 'errors': ['Test error']}

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 1

    @patch('app.jobs.capitalrx_eligibility_job.run_capitalrx_eligibility_job')
    @patch('sys.argv', ['capitalrx_eligibility_job.py'])
    def test_main_job_exception(self, mock_run_job):
        """Test main function when job raises exception."""
        mock_run_job.side_effect = Exception("Unexpected error")

        with pytest.raises(Exception, match="Unexpected error"):
            main()


class TestEnvironmentConfiguration:
    """Test cases for environment configuration handling."""

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'prod-bucket', 'API_ENV': 'production'})
    def test_production_environment_configuration(self, mock_service_class):
        """Test job configuration in production environment."""
        mock_service = Mock()
        mock_result = {'success': True, 'files_processed': 0, 'files_uploaded': 0, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        result = run_capitalrx_eligibility_job()

        # Verify production bucket was used
        mock_service_class.assert_called_once_with(s3_bucket='prod-bucket', s3_prefix=None)

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'dev-bucket', 'API_ENV': 'development'})
    def test_development_environment_configuration(self, mock_service_class):
        """Test job configuration in development environment."""
        mock_service = Mock()
        mock_result = {'success': True, 'files_processed': 0, 'files_uploaded': 0, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        result = run_capitalrx_eligibility_job()

        # Verify development bucket was used
        mock_service_class.assert_called_once_with(s3_bucket='dev-bucket', s3_prefix=None)

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'API_ENV': 'local'}, clear=True)
    def test_missing_s3_bucket_environment(self, mock_service_class):
        """Test job when S3_BUCKET environment variable is missing."""
        mock_service = Mock()
        mock_result = {'success': True, 'files_processed': 0, 'files_uploaded': 0, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        result = run_capitalrx_eligibility_job()

        # Should still run with None bucket
        mock_service_class.assert_called_once_with(s3_bucket=None, s3_prefix=None)

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket'}, clear=True)
    def test_missing_api_env_defaults_to_local(self, mock_service_class):
        """Test that missing API_ENV defaults to 'local'."""
        mock_service = Mock()
        mock_result = {'success': True, 'files_processed': 0, 'files_uploaded': 0, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        result = run_capitalrx_eligibility_job()

        # Job should run successfully with default environment
        assert result['success'] is True


class TestEdgeCases:
    """Test cases for edge cases and boundary conditions."""

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'development'})
    def test_zero_max_files(self, mock_service_class):
        """Test job with max_files set to 0."""
        mock_service = Mock()
        mock_result = {'success': True, 'files_processed': 0, 'files_uploaded': 0, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        result = run_capitalrx_eligibility_job(max_files=0)

        # Should pass 0 to service
        mock_service.process_files.assert_called_once_with(s3_prefix=None, max_files=0)

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'development'})
    def test_empty_string_prefix(self, mock_service_class):
        """Test job with empty string prefix."""
        mock_service = Mock()
        mock_result = {'success': True, 'files_processed': 0, 'files_uploaded': 0, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        result = run_capitalrx_eligibility_job(s3_prefix='')

        # Empty string should be passed as-is
        mock_service_class.assert_called_once_with(s3_bucket='test-bucket', s3_prefix='')

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'development'})
    def test_large_max_files(self, mock_service_class):
        """Test job with very large max_files value."""
        mock_service = Mock()
        mock_result = {'success': True, 'files_processed': 1000, 'files_uploaded': 1000, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        result = run_capitalrx_eligibility_job(max_files=10000)

        # Should handle large numbers
        mock_service.process_files.assert_called_once_with(s3_prefix=None, max_files=10000)

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'development'})
    def test_result_missing_success_key(self, mock_service_class):
        """Test handling of result without success key."""
        mock_service = Mock()
        # Result without 'success' key
        mock_result = {'files_processed': 0, 'files_uploaded': 0, 'files_failed': 0}
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        result = run_capitalrx_eligibility_job()

        # Should handle missing success key gracefully
        assert result is not None


class TestLoggingBehavior:
    """Test cases for logging behavior."""

    @patch('app.jobs.capitalrx_eligibility_job.logger')
    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'production'})
    def test_success_logging_called(self, mock_service_class, mock_logger):
        """Test that success logging is called for successful jobs."""
        mock_service = Mock()
        mock_result = {
            'success': True,
            'timestamp': '2024-03-15T10:30:00',
            'files_processed': 1,
            'files_uploaded': 1,
            'files_failed': 0,
            'processed_files': [
                {'original_filename': 'test.csv', 'new_filename': 'P_ELIG_STANDARD_MEDICARE_20240315_P103000.CSV'}
            ]
        }
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        run_capitalrx_eligibility_job()

        # Verify success logging was called
        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        assert any('SUCCESS' in msg for msg in info_calls)

    @patch('app.jobs.capitalrx_eligibility_job.logger')
    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'production'})
    def test_failure_logging_called(self, mock_service_class, mock_logger):
        """Test that failure logging is called for failed jobs."""
        mock_service = Mock()
        mock_result = {
            'success': False,
            'timestamp': '2024-03-15T10:30:00',
            'files_processed': 1,
            'files_uploaded': 0,
            'files_failed': 1,
            'errors': ['Upload failed']
        }
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        run_capitalrx_eligibility_job()

        # Verify failure logging was called
        error_calls = [call.args[0] for call in mock_logger.error.call_args_list]
        assert any('FAILED' in msg for msg in error_calls)

    @patch('app.jobs.capitalrx_eligibility_job.logger')
    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'development'})
    def test_exception_logging(self, mock_service_class, mock_logger):
        """Test that exceptions are properly logged."""
        mock_service_class.side_effect = Exception("Test exception")

        result = run_capitalrx_eligibility_job()

        # Verify exception was logged
        mock_logger.error.assert_called()
        error_call = mock_logger.error.call_args[0][0]
        assert 'Test exception' in error_call


class TestIntegration:
    """Integration tests for the job module."""

    def test_module_imports(self):
        """Test that all required imports work correctly."""
        try:
            from app.jobs.capitalrx_eligibility_job import (
                run_capitalrx_eligibility_job,
                health_check_capitalrx,
                main
            )
            assert callable(run_capitalrx_eligibility_job)
            assert callable(health_check_capitalrx)
            assert callable(main)
        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    def test_constants_accessible(self):
        """Test that required constants are accessible."""
        from app.constants import CAPITALRX_BASE_PREFIX
        assert CAPITALRX_BASE_PREFIX is not None
        assert isinstance(CAPITALRX_BASE_PREFIX, str)

    @patch('app.jobs.capitalrx_eligibility_job.CapitalRXEligibilityService')
    @patch.dict(os.environ, {'S3_BUCKET': 'test-bucket', 'API_ENV': 'development'})
    def test_end_to_end_success_flow(self, mock_service_class):
        """Test complete end-to-end success flow."""
        mock_service = Mock()
        mock_result = {
            'success': True,
            'timestamp': datetime.now().isoformat(),
            'vendor_name': 'capitalrx',
            'files_processed': 2,
            'files_uploaded': 2,
            'files_failed': 0,
            'processed_files': [
                {'original_filename': 'file1.csv', 'new_filename': 'P_ELIG_STANDARD_MEDICARE_20240315_P103000.CSV'},
                {'original_filename': 'file2.csv', 'new_filename': 'P_ELIG_STANDARD_MEDICARE_20240315_P103001.CSV'}
            ]
        }
        mock_service.process_files.return_value = mock_result
        mock_service_class.return_value = mock_service

        # Run the job
        result = run_capitalrx_eligibility_job()

        # Verify complete flow
        assert result['success'] is True
        assert result['files_processed'] == 2
        assert result['files_uploaded'] == 2
        assert result['files_failed'] == 0
        assert 'timestamp' in result
        assert 'processed_files' in result
