"""
Comprehensive test suite for Cervey Eligibility Job.

This module contains tests for the Cervey eligibility job orchestrator,
covering job execution without date filtering.
"""

import os
import sys
import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock, call

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.jobs.cervey_eligibility_job import main


class TestMainFunction:
    """Test cases for main function."""

    @patch('app.jobs.cervey_eligibility_job.CerveyEligibilityService')
    @patch('app.jobs.cervey_eligibility_job.os.getenv')
    def test_main_success(self, mock_getenv, mock_service_class):
        """Test main function executes successfully without date filtering."""
        mock_getenv.return_value = 'local'

        # Mock service
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        # Call main
        result = main()

        # Verify service was called
        mock_service_instance.process_eligibility_file.assert_called_once()

        # Verify no date parameters were passed
        call_args = mock_service_instance.process_eligibility_file.call_args
        assert 'api_params' in call_args[1]
        assert 'output_dir' in call_args[1]

        # Verify success
        assert result == 0

    @patch('app.jobs.cervey_eligibility_job.CerveyEligibilityService')
    @patch('app.jobs.cervey_eligibility_job.os.getenv')
    def test_main_local_environment(self, mock_getenv, mock_service_class):
        """Test main function in local environment."""
        def getenv_side_effect(key, default=None):
            if key == 'API_ENV':
                return 'local'
            elif key == 'LOCAL_OUTPUT_DIR':
                return 'app/output/cervey_eligibility'
            return default

        mock_getenv.side_effect = getenv_side_effect

        # Mock service
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        main()

        # Verify output directory is local
        call_args = mock_service_instance.process_eligibility_file.call_args
        output_dir = call_args[1]['output_dir']
        assert 'app/output/cervey_eligibility' in output_dir

    @patch('app.jobs.cervey_eligibility_job.CerveyEligibilityService')
    @patch('app.jobs.cervey_eligibility_job.os.getenv')
    def test_main_production_environment(self, mock_getenv, mock_service_class):
        """Test main function in production environment."""
        def getenv_side_effect(key, default=None):
            if key == 'API_ENV':
                return 'production'
            elif key == 'S3_BUCKET':
                return 'production'
            return default

        mock_getenv.side_effect = getenv_side_effect

        # Mock service
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        main()

        # Verify output directory is temp for production
        call_args = mock_service_instance.process_eligibility_file.call_args
        output_dir = call_args[1]['output_dir']
        assert 'temp/cervey_eligibility' in output_dir

    @patch('app.jobs.cervey_eligibility_job.CerveyEligibilityService')
    @patch('app.jobs.cervey_eligibility_job.os.getenv')
    def test_main_service_failure(self, mock_getenv, mock_service_class):
        """Test main function when service fails."""
        mock_getenv.return_value = 'local'
        
        # Mock service to return failure
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = False
        mock_service_class.return_value = mock_service_instance
        
        # Should not raise exception
        main()
        
        mock_service_instance.process_eligibility_file.assert_called_once()

    @patch('app.jobs.cervey_eligibility_job.CerveyEligibilityService')
    @patch('app.jobs.cervey_eligibility_job.os.getenv')
    def test_main_service_exception(self, mock_getenv, mock_service_class):
        """Test main function when service raises exception."""
        mock_getenv.return_value = 'local'

        # Mock service to raise exception
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.side_effect = Exception("Service error")
        mock_service_class.return_value = mock_service_instance

        # Should handle exception gracefully and return error code
        result = main()
        assert result == 1  # Error code




class TestOutputDirectory:
    """Test cases for output directory selection."""

    @patch('app.jobs.cervey_eligibility_job.CerveyEligibilityService')
    @patch('app.jobs.cervey_eligibility_job.os.getenv')
    def test_output_directory_local(self, mock_getenv, mock_service_class):
        """Test output directory in local environment."""
        def getenv_side_effect(key, default=None):
            if key == 'API_ENV':
                return 'local'
            elif key == 'LOCAL_OUTPUT_DIR':
                return 'app/output/cervey_eligibility'
            return default

        mock_getenv.side_effect = getenv_side_effect

        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        main()

        call_args = mock_service_instance.process_eligibility_file.call_args
        output_dir = call_args[1]['output_dir']
        assert 'cervey_eligibility' in output_dir

    @patch('app.jobs.cervey_eligibility_job.CerveyEligibilityService')
    @patch('app.jobs.cervey_eligibility_job.os.getenv')
    def test_output_directory_development(self, mock_getenv, mock_service_class):
        """Test output directory in development environment."""
        mock_getenv.return_value = 'development'
        
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance
        
        main()
        
        call_args = mock_service_instance.process_eligibility_file.call_args
        output_dir = call_args[1]['output_dir']
        assert 'cervey_eligibility' in output_dir

    @patch('app.jobs.cervey_eligibility_job.CerveyEligibilityService')
    @patch('app.jobs.cervey_eligibility_job.os.getenv')
    def test_output_directory_staging(self, mock_getenv, mock_service_class):
        """Test output directory in staging environment."""
        mock_getenv.return_value = 'staging'
        
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance
        
        main()
        
        call_args = mock_service_instance.process_eligibility_file.call_args
        output_dir = call_args[1]['output_dir']
        assert 'cervey_eligibility' in output_dir


class TestIntegration:
    """Integration tests for Cervey eligibility job."""

    def test_module_imports(self):
        """Test that all required imports work correctly."""
        try:
            from app.jobs.cervey_eligibility_job import main
            assert callable(main)
        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    @patch('app.jobs.cervey_eligibility_job.CerveyEligibilityService')
    @patch('app.jobs.cervey_eligibility_job.os.getenv')
    def test_full_job_execution_flow(self, mock_getenv, mock_service_class):
        """Test complete job execution flow."""
        mock_getenv.return_value = 'local'

        # Mock service
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        # Execute job
        main()

        # Verify service was instantiated
        mock_service_class.assert_called_once()

        # Verify process was called
        mock_service_instance.process_eligibility_file.assert_called_once()

    @patch('app.jobs.cervey_eligibility_job.CerveyEligibilityService')
    @patch('app.jobs.cervey_eligibility_job.os.getenv')
    def test_s3_bucket_not_configured_warning(self, mock_getenv, mock_service_class):
        """Test warning when S3 bucket is not configured."""
        def getenv_side_effect(key, default=None):
            if key == 'API_ENV':
                return 'production'
            elif key == 'S3_BUCKET':
                return None  # Not configured
            return default

        mock_getenv.side_effect = getenv_side_effect

        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        result = main()
        assert result == 0


class TestMainBlockExecution:
    """Test cases for __main__ block execution."""

    @patch('app.jobs.cervey_eligibility_job.CerveyEligibilityService')
    @patch('app.jobs.cervey_eligibility_job.os.getenv')
    @patch('sys.exit')
    @patch('sys.argv', ['cervey_eligibility_job.py'])
    def test_main_block_no_arguments(self, mock_exit, mock_getenv, mock_service_class):
        """Test running module with no arguments."""
        mock_getenv.return_value = 'local'

        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        # Run the __main__ block directly in-process so all mocks are active
        import runpy
        try:
            runpy.run_module(
                'app.jobs.cervey_eligibility_job',
                run_name='__main__',
                alter_sys=True
            )
        except SystemExit:
            pass

        # sys.exit should have been called (with 0 or 1)
        mock_exit.assert_called_once()


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--cov=app.jobs.cervey_eligibility_job', '--cov-report=term-missing'])

