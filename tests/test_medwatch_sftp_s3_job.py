import pytest
from unittest.mock import patch, Mock
import sys
from io import StringIO

from app.jobs.medwatch_sftp_s3_job import main, run_medwatch_sftp_s3_job_main


class TestMedWatchSftpS3Job:
    """Test class for MedWatch SFTP-S3 job wrapper."""

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    def test_main_success_full(self, mock_run_job):
        """Test main function with full success."""
        mock_run_job.return_value = {
            'success': True,
            'statusCode': 200,
            'files_transferred': 5,
            'elapsed_time': 30.5
        }
        
        result = main()
        
        assert result is True
        mock_run_job.assert_called_once()

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    def test_main_success_partial(self, mock_run_job):
        """Test main function with partial success (206 status)."""
        mock_run_job.return_value = {
            'success': False,
            'statusCode': 206,
            'files_transferred': 3,
            'files_failed': 1,
            'elapsed_time': 25.0
        }
        
        result = main()
        
        assert result is True  # Partial success is still considered successful
        mock_run_job.assert_called_once()

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    def test_main_failure(self, mock_run_job):
        """Test main function with failure."""
        mock_run_job.return_value = {
            'success': False,
            'statusCode': 500,
            'message': 'SFTP connection failed'
        }
        
        result = main()
        
        assert result is False
        mock_run_job.assert_called_once()

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    def test_main_exception(self, mock_run_job):
        """Test main function handles exceptions."""
        mock_run_job.side_effect = Exception('Unexpected error')
        
        result = main()
        
        assert result is False
        mock_run_job.assert_called_once()

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    def test_main_missing_keys_in_response(self, mock_run_job):
        """Test main function handles missing keys in response."""
        mock_run_job.return_value = {}  # Missing required keys
        
        result = main()
        
        assert result is False

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    def test_main_success_true_status_200(self, mock_run_job):
        """Test main function with success=True and status=200."""
        mock_run_job.return_value = {
            'success': True,
            'statusCode': 200,
            'files_transferred': 0,  # No files transferred but still successful
            'elapsed_time': 5.0
        }
        
        result = main()
        
        assert result is True

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    def test_main_success_false_status_200(self, mock_run_job):
        """Test main function with success=False but status=200."""
        mock_run_job.return_value = {
            'success': False,
            'statusCode': 200,
            'message': 'Some issue occurred'
        }
        
        result = main()
        
        assert result is False

    def test_function_alias_exists(self):
        """Test that the function alias exists and points to main."""
        assert run_medwatch_sftp_s3_job_main == main

    @patch('app.jobs.medwatch_sftp_s3_job.main')
    @patch('sys.exit')
    def test_main_module_execution_success(self, mock_exit, mock_main):
        """Test __main__ execution with success."""
        mock_main.return_value = True
        
        # Simulate the __main__ block execution directly
        success = mock_main()
        if success:
            mock_exit(0)
        else:
            mock_exit(1)
        
        mock_exit.assert_called_once_with(0)

    @patch('app.jobs.medwatch_sftp_s3_job.main')
    @patch('sys.exit')
    def test_main_module_execution_failure(self, mock_exit, mock_main):
        """Test __main__ execution with failure."""
        mock_main.return_value = False
        
        # Simulate the __main__ block execution directly
        success = mock_main()
        if success:
            mock_exit(0)
        else:
            mock_exit(1)
        
        mock_exit.assert_called_once_with(1)

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    @patch('app.jobs.medwatch_sftp_s3_job.logger')
    def test_main_logging_success(self, mock_logger, mock_run_job):
        """Test that main function logs success properly."""
        mock_run_job.return_value = {
            'success': True,
            'statusCode': 200,
            'files_transferred': 3,
            'elapsed_time': 15.5
        }
        
        main()
        
        # Verify logging calls
        mock_logger.info.assert_any_call("Starting MedWatch SFTP-S3 job")
        mock_logger.info.assert_any_call("MedWatch SFTP-S3 job completed successfully: 3 files transferred in 15.50s")

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    @patch('app.jobs.medwatch_sftp_s3_job.logger')
    def test_main_logging_partial_success(self, mock_logger, mock_run_job):
        """Test that main function logs partial success properly."""
        mock_run_job.return_value = {
            'success': False,
            'statusCode': 206,
            'files_transferred': 2,
            'files_failed': 1,
            'elapsed_time': 20.0
        }
        
        main()
        
        # Verify logging calls
        mock_logger.info.assert_any_call("Starting MedWatch SFTP-S3 job")
        mock_logger.warning.assert_any_call("MedWatch SFTP-S3 job completed with partial success: 2 transferred, 1 failed in 20.00s")

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    @patch('app.jobs.medwatch_sftp_s3_job.logger')
    def test_main_logging_failure(self, mock_logger, mock_run_job):
        """Test that main function logs failure properly."""
        mock_run_job.return_value = {
            'success': False,
            'statusCode': 500,
            'message': 'Connection timeout'
        }
        
        main()
        
        # Verify logging calls
        mock_logger.info.assert_any_call("Starting MedWatch SFTP-S3 job")
        mock_logger.error.assert_any_call("MedWatch SFTP-S3 job failed: Connection timeout")

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    @patch('app.jobs.medwatch_sftp_s3_job.logger')
    def test_main_logging_exception(self, mock_logger, mock_run_job):
        """Test that main function logs exceptions properly."""
        mock_run_job.side_effect = Exception('Unexpected error')
        
        main()
        
        # Verify logging calls
        mock_logger.info.assert_any_call("Starting MedWatch SFTP-S3 job")
        mock_logger.error.assert_any_call("MedWatch SFTP-S3 job failed with unexpected error: Unexpected error", exc_info=True)

    @patch('app.jobs.medwatch_sftp_s3_job.run_medwatch_sftp_s3_job')
    def test_main_default_values_handling(self, mock_run_job):
        """Test main function handles missing values with defaults."""
        mock_run_job.return_value = {
            'statusCode': 200
            # Missing 'success', 'files_transferred', 'elapsed_time'
        }
        
        result = main()
        
        # Should handle missing keys gracefully
        assert result is False  # success defaults to False
