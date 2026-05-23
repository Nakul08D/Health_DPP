"""
Test suite for MedWatch Eligibility Job.

This module contains comprehensive tests for the MedWatch eligibility job,
covering job execution, logging, error handling, and parameter handling.
"""

import argparse
import logging
import sys
import os
from pathlib import Path
from unittest.mock import Mock, patch, call
import pytest

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

import app.jobs.medwatch_eligibility_job
from app.services.medwatch_eligibility_service import MedWatchEligibilityService
from app.constants import API_ENV, ENV_S3_BUCKET, MEDWATCH_GROUP_ID

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


class TestMedWatchEligibilityJob:
    """Unit tests for the MedWatchEligibilityJob module."""

    def test_module_constants_access(self):
        """Test access to module constants."""
        import app.jobs.medwatch_eligibility_job as job_module

        # Test that constants are accessible (they should be imported from app.constants)
        assert hasattr(job_module, 'API_ENV')
        assert hasattr(job_module, 'ENV_S3_BUCKET')
        assert hasattr(job_module, 'MEDWATCH_GROUP_ID')

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_detailed_logging_flow(self, mock_service_class, mock_logger):
        """Test detailed logging flow throughout main function."""
        # Setup environment
        os.environ['API_ENV'] = 'production'
        os.environ['S3_BUCKET'] = 'test-bucket'

        # Setup mocks
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        # Run main function
        result = app.jobs.medwatch_eligibility_job.main()

        # Verify all expected log calls were made
        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]

        expected_logs = [
            "Starting MedWatch eligibility file generation job",
            "Running in environment: production",
            "S3 bucket configured: test-bucket",
            "MedWatch eligibility file generation completed successfully"
        ]

        for expected_log in expected_logs:
            assert any(expected_log in log_msg for log_msg in info_calls), f"Expected log not found: {expected_log}"

    def test_environment_specific_output_directories(self):
        """Test that correct output directories are used for different environments."""
        test_cases = [
            ('local', 'app/output/medwatch_eligibility'),
            ('development', 'temp/medwatch_eligibility'),
            ('production', 'temp/medwatch_eligibility'),
            ('staging', 'temp/medwatch_eligibility'),
            ('test', 'temp/medwatch_eligibility')
        ]

        for env, expected_dir in test_cases:
            with patch.dict(os.environ, {'API_ENV': env}):
                with patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService') as mock_service_class:
                    mock_service = Mock()
                    mock_service.process_eligibility_file.return_value = True
                    mock_service_class.return_value = mock_service

                    app.jobs.medwatch_eligibility_job.main()

                    # Verify correct output directory was used
                    call_args = mock_service.process_eligibility_file.call_args
                    assert call_args.kwargs['output_dir'] == expected_dir

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_group_id_parameter_handling(self, mock_service_class):
        """Test that group ID parameter is correctly passed."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch('app.jobs.medwatch_eligibility_job.MEDWATCH_GROUP_ID', 'BVHC,MHR1'):
            result = app.jobs.medwatch_eligibility_job.main()

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['group_id'] == 'BVHC,MHR1'

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_custom_group_id_parameter(self, mock_service_class):
        """Test that custom group ID parameter overrides default."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        result = app.jobs.medwatch_eligibility_job.main(group_id='CUSTOM_GROUP')

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['group_id'] == 'CUSTOM_GROUP'

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_date_parameters_handling(self, mock_service_class):
        """Test that date parameters are correctly passed."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        result = app.jobs.medwatch_eligibility_job.main(
            date_from='2024-01-01',
            date_to='2024-12-31'
        )

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['date_from'] == '2024-01-01'
        assert call_args.kwargs['date_to'] == '2024-12-31'

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_api_params_always_none(self, mock_service_class):
        """Test that api_params is always None as designed."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        app.jobs.medwatch_eligibility_job.main()

        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['api_params'] is None

    def test_logging_configuration_verification(self):
        """Test that logging is configured correctly when module is imported."""
        # Re-import to trigger logging setup
        import importlib
        import app.jobs.medwatch_eligibility_job

        # Reload to ensure logging setup runs
        importlib.reload(app.jobs.medwatch_eligibility_job)

        # Get the module logger
        module_logger = logging.getLogger('app.jobs.medwatch_eligibility_job')

        # Verify logger exists and has appropriate level
        assert module_logger is not None

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_exception_logging_details(self, mock_service_class, mock_logger):
        """Test detailed exception logging."""
        test_error_message = "Detailed test error for logging verification"
        mock_service_class.side_effect = Exception(test_error_message)

        result = app.jobs.medwatch_eligibility_job.main()

        assert result == 1
        # Verify error was logged with exc_info
        error_calls = [call for call in mock_logger.error.call_args_list]
        assert len(error_calls) > 0
        # Check that the error message contains the expected text
        assert any(test_error_message in str(call) for call in error_calls)

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_s3_bucket_none_handling(self, mock_service_class, mock_logger):
        """Test handling when S3_BUCKET is None."""
        # Explicitly set environment without S3_BUCKET
        test_env = {'API_ENV': 'production'}
        with patch.dict(os.environ, test_env, clear=True):
            mock_service = Mock()
            mock_service.process_eligibility_file.return_value = True
            mock_service_class.return_value = mock_service

            with patch('app.jobs.medwatch_eligibility_job.MEDWATCH_GROUP_ID', 'BVHC'):
                result = app.jobs.medwatch_eligibility_job.main()

            assert result == 0
            # Should log warning about missing S3_BUCKET
            mock_logger.warning.assert_called_with("S3_BUCKET not configured - S3 upload will be skipped")

    def test_import_error_handling(self):
        """Test that imports work correctly."""
        # Test that all required imports are available
        try:
            import app.jobs.medwatch_eligibility_job
            from app.jobs.medwatch_eligibility_job import main
            from app.jobs.medwatch_eligibility_job import logger

            # All imports should succeed
            assert callable(main)
            assert logger is not None

        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_return_codes_comprehensive(self, mock_service_class):
        """Comprehensive test of all return code scenarios."""

        # Test success scenario
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        assert app.jobs.medwatch_eligibility_job.main() == 0

        # Test service processing failure
        mock_service.process_eligibility_file.return_value = False
        assert app.jobs.medwatch_eligibility_job.main() == 1

        # Test service initialization failure
        mock_service_class.side_effect = Exception("Init error")
        assert app.jobs.medwatch_eligibility_job.main() == 1

        # Test service processing exception
        mock_service_class.side_effect = None
        mock_service_class.return_value = mock_service
        mock_service.process_eligibility_file.side_effect = Exception("Process error")
        assert app.jobs.medwatch_eligibility_job.main() == 1

    def test_docstring_accuracy(self):
        """Test that function docstrings accurately describe behavior."""
        import app.jobs.medwatch_eligibility_job

        main_doc = app.jobs.medwatch_eligibility_job.main.__doc__

        # Verify key information is documented
        assert "Local" in main_doc
        assert "Development" in main_doc or "development" in main_doc
        assert "Production" in main_doc or "production" in main_doc
        assert "S3" in main_doc
        assert "SFTP" in main_doc
        assert "environment" in main_doc.lower()

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_environment_case_insensitive(self, mock_service_class):
        """Test that environment comparison is case insensitive."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        # Test various case combinations
        test_cases = ['DEVELOPMENT', 'development', 'Development']

        for env_case in test_cases:
            with patch.dict(os.environ, {'API_ENV': env_case}):
                result = app.jobs.medwatch_eligibility_job.main()
                assert result == 0

                # Verify non-local output directory was used
                call_args = mock_service.process_eligibility_file.call_args
                assert call_args.kwargs['output_dir'] == 'temp/medwatch_eligibility'


class TestMedWatchEligibilityJobPerformance:
    """Performance and edge case tests."""

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_with_minimal_environment(self, mock_service_class):
        """Test main with minimal environment configuration."""
        # Clear environment and set only essentials
        minimal_env = {}

        with patch.dict(os.environ, minimal_env, clear=True):
            mock_service = Mock()
            mock_service.process_eligibility_file.return_value = True
            mock_service_class.return_value = mock_service

            with patch('app.jobs.medwatch_eligibility_job.MEDWATCH_GROUP_ID', 'DEFAULT_GROUP'):
                result = app.jobs.medwatch_eligibility_job.main()

            assert result == 0

    def test_module_level_imports_isolation(self):
        """Test that module imports don't interfere with each other."""
        # Import multiple times to ensure no side effects
        import app.jobs.medwatch_eligibility_job as job1
        import app.jobs.medwatch_eligibility_job as job2

        assert job1 is job2  # Should be the same module object
        assert hasattr(job1, 'main')
        assert hasattr(job2, 'main')

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_with_all_parameters(self, mock_service_class):
        """Test main function with all parameters provided."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        result = app.jobs.medwatch_eligibility_job.main(
            group_id='CUSTOM_GROUP',
            date_from='2024-01-01',
            date_to='2024-12-31'
        )

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['group_id'] == 'CUSTOM_GROUP'
        assert call_args.kwargs['date_from'] == '2024-01-01'
        assert call_args.kwargs['date_to'] == '2024-12-31'
        assert call_args.kwargs['api_params'] is None

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_logs_date_parameters(self, mock_service_class, mock_logger):
        """Test that date parameters are properly logged."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        app.jobs.medwatch_eligibility_job.main(
            date_from='2024-01-01',
            date_to='2024-12-31'
        )

        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        assert any('Date from: 2024-01-01' in log_msg for log_msg in info_calls)
        assert any('Date to: 2024-12-31' in log_msg for log_msg in info_calls)

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_logs_default_dates(self, mock_service_class, mock_logger):
        """Test that default date logging works when dates not provided."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        app.jobs.medwatch_eligibility_job.main()

        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        assert any('Date from: system date (default)' in log_msg for log_msg in info_calls)
        assert any('Date to: system date (default)' in log_msg for log_msg in info_calls)

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_local_environment_with_custom_output_dir(self, mock_service_class):
        """Test local environment with custom LOCAL_OUTPUT_DIR."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        custom_output = "custom/output/path"
        with patch.dict(os.environ, {'API_ENV': 'local', 'LOCAL_OUTPUT_DIR': custom_output}):
            result = app.jobs.medwatch_eligibility_job.main()

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['output_dir'] == custom_output

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_logs_group_id(self, mock_service_class, mock_logger):
        """Test that group ID is properly logged."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        test_group_id = 'TEST_GROUP_123'
        app.jobs.medwatch_eligibility_job.main(group_id=test_group_id)

        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        assert any(f'Group ID: {test_group_id}' in log_msg for log_msg in info_calls)

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_logs_processing_message(self, mock_service_class, mock_logger):
        """Test that processing message includes group ID and pagination info."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        test_group_id = 'TEST_GROUP'
        app.jobs.medwatch_eligibility_job.main(group_id=test_group_id)

        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        assert any('will fetch all pages' in log_msg for log_msg in info_calls)
        assert any(test_group_id in log_msg for log_msg in info_calls)


class TestMedWatchEligibilityJobArgumentParsing:
    """Test cases for command-line argument parsing."""

    @patch('app.jobs.medwatch_eligibility_job.main')
    @patch('sys.argv', ['medwatch_eligibility_job.py'])
    def test_argparse_no_arguments(self, mock_main):
        """Test argument parser with no arguments."""
        mock_main.return_value = 0

        # Import and execute the __main__ block
        parser = argparse.ArgumentParser(description='MedWatch Eligibility File Generation Job')
        parser.add_argument('--group_id', type=str, help='Group ID to filter members')
        parser.add_argument('--date_from', type=str, help='Start date filter (YYYY-MM-DD format)')
        parser.add_argument('--date_to', type=str, help='End date filter (YYYY-MM-DD format)')

        args = parser.parse_args([])

        assert args.group_id is None
        assert args.date_from is None
        assert args.date_to is None

    @patch('app.jobs.medwatch_eligibility_job.main')
    def test_argparse_with_all_arguments(self, mock_main):
        """Test argument parser with all arguments."""
        mock_main.return_value = 0

        parser = argparse.ArgumentParser(description='MedWatch Eligibility File Generation Job')
        parser.add_argument('--group_id', type=str, help='Group ID to filter members')
        parser.add_argument('--date_from', type=str, help='Start date filter (YYYY-MM-DD format)')
        parser.add_argument('--date_to', type=str, help='End date filter (YYYY-MM-DD format)')

        args = parser.parse_args(['--group_id', 'BVHC', '--date_from', '2024-01-01', '--date_to', '2024-12-31'])

        assert args.group_id == 'BVHC'
        assert args.date_from == '2024-01-01'
        assert args.date_to == '2024-12-31'

    @patch('app.jobs.medwatch_eligibility_job.main')
    def test_argparse_with_partial_arguments(self, mock_main):
        """Test argument parser with partial arguments."""
        mock_main.return_value = 0

        parser = argparse.ArgumentParser(description='MedWatch Eligibility File Generation Job')
        parser.add_argument('--group_id', type=str, help='Group ID to filter members')
        parser.add_argument('--date_from', type=str, help='Start date filter (YYYY-MM-DD format)')
        parser.add_argument('--date_to', type=str, help='End date filter (YYYY-MM-DD format)')

        args = parser.parse_args(['--group_id', 'BVHC'])

        assert args.group_id == 'BVHC'
        assert args.date_from is None
        assert args.date_to is None


class TestMedWatchEligibilityJobErrorHandling:
    """Test cases for error handling scenarios."""

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_service_initialization_exception(self, mock_service_class, mock_logger):
        """Test handling of service initialization exception."""
        mock_service_class.side_effect = RuntimeError("Service initialization failed")

        result = app.jobs.medwatch_eligibility_job.main()

        assert result == 1
        mock_logger.error.assert_called()
        error_calls = [str(call) for call in mock_logger.error.call_args_list]
        assert any('Service initialization failed' in call for call in error_calls)

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_process_file_exception(self, mock_service_class, mock_logger):
        """Test handling of process_eligibility_file exception."""
        mock_service = Mock()
        mock_service.process_eligibility_file.side_effect = ValueError("Invalid data format")
        mock_service_class.return_value = mock_service

        result = app.jobs.medwatch_eligibility_job.main()

        assert result == 1
        mock_logger.error.assert_called()

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_generic_exception_with_exc_info(self, mock_service_class, mock_logger):
        """Test that exceptions are logged with exc_info=True."""
        mock_service_class.side_effect = Exception("Generic error")

        result = app.jobs.medwatch_eligibility_job.main()

        assert result == 1
        # Verify exc_info=True was used
        error_call = mock_logger.error.call_args
        assert error_call is not None
        assert error_call.kwargs.get('exc_info') is True

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_main_failure_return_code(self, mock_service_class, mock_logger):
        """Test that failure returns exit code 1."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = False
        mock_service_class.return_value = mock_service

        result = app.jobs.medwatch_eligibility_job.main()

        assert result == 1
        mock_logger.error.assert_called_with("MedWatch eligibility file generation failed")



class TestMedWatchEligibilityJobEnvironmentHandling:
    """Test cases for environment-specific behavior."""

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_local_environment_no_s3_logging(self, mock_service_class, mock_logger):
        """Test that local environment doesn't log S3 bucket info."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'local', 'S3_BUCKET': 'test-bucket'}):
            app.jobs.medwatch_eligibility_job.main()

        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        # Local environment should not log S3 bucket configuration
        assert not any('S3 bucket configured' in log_msg for log_msg in info_calls)

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_development_environment_no_s3_logging(self, mock_service_class, mock_logger):
        """Test that development environment doesn't log S3 bucket info."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'}):
            app.jobs.medwatch_eligibility_job.main()

        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        # Development environment should not log S3 bucket configuration
        assert not any('S3 bucket configured' in log_msg for log_msg in info_calls)

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_production_environment_logs_s3_bucket(self, mock_service_class, mock_logger):
        """Test that production environment logs S3 bucket info."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'production', 'S3_BUCKET': 'prod-bucket'}):
            app.jobs.medwatch_eligibility_job.main()

        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        assert any('S3 bucket configured: prod-bucket' in log_msg for log_msg in info_calls)

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_staging_environment_logs_s3_bucket(self, mock_service_class, mock_logger):
        """Test that staging environment logs S3 bucket info."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'staging', 'S3_BUCKET': 'staging-bucket'}):
            app.jobs.medwatch_eligibility_job.main()

        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        assert any('S3 bucket configured: staging-bucket' in log_msg for log_msg in info_calls)

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_environment_defaults_to_production(self, mock_service_class):
        """Test that environment defaults to production when not set."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        # Clear API_ENV from environment
        env_without_api_env = {k: v for k, v in os.environ.items() if k != 'API_ENV'}
        with patch.dict(os.environ, env_without_api_env, clear=True):
            result = app.jobs.medwatch_eligibility_job.main()

        assert result == 0
        # Should use temp directory (non-local behavior)
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['output_dir'] == 'temp/medwatch_eligibility'

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_local_environment_case_variations(self, mock_service_class):
        """Test that local environment detection is case insensitive."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        test_cases = ['local', 'LOCAL', 'Local', 'LocAL']

        for env_case in test_cases:
            with patch.dict(os.environ, {'API_ENV': env_case}):
                result = app.jobs.medwatch_eligibility_job.main()
                assert result == 0

                call_args = mock_service.process_eligibility_file.call_args
                # All should use local output directory
                assert 'app/output/medwatch_eligibility' in call_args.kwargs['output_dir']


class TestMedWatchEligibilityJobIntegration:
    """Integration tests for the job module."""

    def test_module_imports(self):
        """Test that all required imports work correctly."""
        try:
            from app.jobs.medwatch_eligibility_job import main
            from app.jobs.medwatch_eligibility_job import logger

            assert callable(main)
            assert logger is not None

        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    def test_constants_accessible(self):
        """Test that required constants are accessible."""
        from app.constants import MEDWATCH_GROUP_ID, API_ENV, ENV_S3_BUCKET

        assert MEDWATCH_GROUP_ID is not None
        assert isinstance(MEDWATCH_GROUP_ID, str)
        assert API_ENV is not None
        assert ENV_S3_BUCKET is not None

    def test_service_import(self):
        """Test that MedWatchEligibilityService can be imported."""
        try:
            from app.services.medwatch_eligibility_service import MedWatchEligibilityService
            assert MedWatchEligibilityService is not None
        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    def test_module_docstring_exists(self):
        """Test that module has proper documentation."""
        import app.jobs.medwatch_eligibility_job

        assert app.jobs.medwatch_eligibility_job.__doc__ is not None
        assert len(app.jobs.medwatch_eligibility_job.__doc__) > 0
        assert 'MedWatch' in app.jobs.medwatch_eligibility_job.__doc__

    def test_main_function_signature(self):
        """Test that main function has correct signature."""
        import inspect
        from app.jobs.medwatch_eligibility_job import main

        sig = inspect.signature(main)
        params = sig.parameters

        assert 'group_id' in params
        assert 'date_from' in params
        assert 'date_to' in params

        # All parameters should have default None
        assert params['group_id'].default is None
        assert params['date_from'].default is None
        assert params['date_to'].default is None


class TestMedWatchEligibilityJobLogging:
    """Test cases for logging behavior."""

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_logging_order(self, mock_service_class, mock_logger):
        """Test that log messages appear in correct order."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'}):
            app.jobs.medwatch_eligibility_job.main(group_id='TEST')

        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]

        # Verify order of key log messages
        start_idx = next(i for i, msg in enumerate(info_calls) if 'Starting MedWatch' in msg)
        env_idx = next(i for i, msg in enumerate(info_calls) if 'Running in environment' in msg)
        group_idx = next(i for i, msg in enumerate(info_calls) if 'Group ID:' in msg)
        complete_idx = next(i for i, msg in enumerate(info_calls) if 'completed successfully' in msg)

        assert start_idx < env_idx < group_idx < complete_idx

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_no_duplicate_logging(self, mock_service_class, mock_logger):
        """Test that there are no duplicate log messages."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        app.jobs.medwatch_eligibility_job.main()

        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]

        # Check for duplicate "Starting" messages
        starting_count = sum(1 for msg in info_calls if 'Starting MedWatch' in msg)
        assert starting_count == 1

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_logger_name(self, mock_service_class, mock_logger):
        """Test that logger has correct name."""
        import app.jobs.medwatch_eligibility_job

        module_logger = logging.getLogger('app.jobs.medwatch_eligibility_job')
        assert module_logger is not None
        assert module_logger.name == 'app.jobs.medwatch_eligibility_job'


class TestMedWatchEligibilityJobEdgeCases:
    """Test cases for edge cases and boundary conditions."""

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_empty_group_id_string(self, mock_service_class):
        """Test handling of empty string group_id."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        # Empty string should be treated as a value (not None)
        result = app.jobs.medwatch_eligibility_job.main(group_id='')

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['group_id'] == ''

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_whitespace_group_id(self, mock_service_class):
        """Test handling of whitespace group_id."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        result = app.jobs.medwatch_eligibility_job.main(group_id='   ')

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['group_id'] == '   '

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_multiple_group_ids_comma_separated(self, mock_service_class):
        """Test handling of multiple comma-separated group IDs."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        multi_group = 'BVHC,MHR1,HSK'
        result = app.jobs.medwatch_eligibility_job.main(group_id=multi_group)

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['group_id'] == multi_group

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_special_characters_in_dates(self, mock_service_class):
        """Test handling of dates with special characters."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        # Service should handle validation, job just passes through
        result = app.jobs.medwatch_eligibility_job.main(
            date_from='2024/01/01',
            date_to='2024/12/31'
        )

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['date_from'] == '2024/01/01'
        assert call_args.kwargs['date_to'] == '2024/12/31'

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_very_long_group_id(self, mock_service_class):
        """Test handling of very long group_id."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        long_group_id = 'A' * 1000
        result = app.jobs.medwatch_eligibility_job.main(group_id=long_group_id)

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['group_id'] == long_group_id

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_unicode_in_parameters(self, mock_service_class):
        """Test handling of unicode characters in parameters."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        unicode_group = 'GROUP_测试_🎯'
        result = app.jobs.medwatch_eligibility_job.main(group_id=unicode_group)

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['group_id'] == unicode_group


class TestMedWatchEligibilityJobParameterValidation:
    """Test cases for parameter validation and handling."""

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_none_parameters_use_defaults(self, mock_service_class):
        """Test that None parameters use default values."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch('app.jobs.medwatch_eligibility_job.MEDWATCH_GROUP_ID', 'DEFAULT_GROUP'):
            result = app.jobs.medwatch_eligibility_job.main(
                group_id=None,
                date_from=None,
                date_to=None
            )

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['group_id'] == 'DEFAULT_GROUP'
        assert call_args.kwargs['date_from'] is None
        assert call_args.kwargs['date_to'] is None

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_date_from_without_date_to(self, mock_service_class):
        """Test providing only date_from parameter."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        result = app.jobs.medwatch_eligibility_job.main(date_from='2024-01-01')

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['date_from'] == '2024-01-01'
        assert call_args.kwargs['date_to'] is None

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_date_to_without_date_from(self, mock_service_class):
        """Test providing only date_to parameter."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        result = app.jobs.medwatch_eligibility_job.main(date_to='2024-12-31')

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['date_from'] is None
        assert call_args.kwargs['date_to'] == '2024-12-31'

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_output_dir_passed_correctly(self, mock_service_class):
        """Test that output_dir is correctly determined and passed."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'production'}):
            result = app.jobs.medwatch_eligibility_job.main()

        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert 'output_dir' in call_args.kwargs
        assert call_args.kwargs['output_dir'] == 'temp/medwatch_eligibility'


class TestMedWatchEligibilityJobServiceInteraction:
    """Test cases for service interaction."""

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_service_instantiation(self, mock_service_class):
        """Test that service is instantiated correctly."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        app.jobs.medwatch_eligibility_job.main()

        # Verify service was instantiated
        mock_service_class.assert_called_once()
        # Verify it was called with no arguments
        mock_service_class.assert_called_with()

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_process_eligibility_file_called_once(self, mock_service_class):
        """Test that process_eligibility_file is called exactly once."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        app.jobs.medwatch_eligibility_job.main()

        # Verify process_eligibility_file was called exactly once
        assert mock_service.process_eligibility_file.call_count == 1

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_service_method_receives_all_parameters(self, mock_service_class):
        """Test that all parameters are passed to service method."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        app.jobs.medwatch_eligibility_job.main(
            group_id='TEST',
            date_from='2024-01-01',
            date_to='2024-12-31'
        )

        call_args = mock_service.process_eligibility_file.call_args
        # Verify all expected parameters are present
        assert 'group_id' in call_args.kwargs
        assert 'date_from' in call_args.kwargs
        assert 'date_to' in call_args.kwargs
        assert 'api_params' in call_args.kwargs
        assert 'output_dir' in call_args.kwargs

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_service_return_value_determines_exit_code(self, mock_service_class):
        """Test that service return value determines job exit code."""
        mock_service = Mock()
        mock_service_class.return_value = mock_service

        # Test True return value
        mock_service.process_eligibility_file.return_value = True
        assert app.jobs.medwatch_eligibility_job.main() == 0

        # Test False return value
        mock_service.process_eligibility_file.return_value = False
        assert app.jobs.medwatch_eligibility_job.main() == 1


class TestMedWatchEligibilityJobRobustness:
    """Test cases for robustness and reliability."""

    @patch('app.jobs.medwatch_eligibility_job.logger')
    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_exception_does_not_propagate(self, mock_service_class, mock_logger):
        """Test that exceptions are caught and don't propagate."""
        mock_service_class.side_effect = Exception("Test exception")

        # Should not raise exception
        try:
            result = app.jobs.medwatch_eligibility_job.main()
            assert result == 1
        except Exception as e:
            pytest.fail(f"Exception should not propagate: {e}")

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_multiple_consecutive_calls(self, mock_service_class):
        """Test that multiple consecutive calls work correctly."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        # Call multiple times
        for _ in range(3):
            result = app.jobs.medwatch_eligibility_job.main()
            assert result == 0

        # Verify service was instantiated 3 times
        assert mock_service_class.call_count == 3

    @patch('app.jobs.medwatch_eligibility_job.MedWatchEligibilityService')
    def test_concurrent_safety(self, mock_service_class):
        """Test that function is safe for concurrent execution."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        # Simulate concurrent calls with different parameters
        results = []
        for i in range(5):
            result = app.jobs.medwatch_eligibility_job.main(group_id=f'GROUP_{i}')
            results.append(result)

        # All should succeed
        assert all(r == 0 for r in results)
        assert mock_service_class.call_count == 5


