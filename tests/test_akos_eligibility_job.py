"""
Comprehensive test cases for AKOS Eligibility Job.

This module tests the akos_eligibility_job module including:
- Main job execution
- Environment configuration
- Output directory determination
- Logging functionality
- Error handling
- Integration with AKOSEligibilityService
- Multiple file type processing (VPC and DPC)
"""

import os
import sys
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch, call

import pytest

from app.jobs.akos_eligibility_job import main


class TestMainFunctionSuccess:
    """Test cases for successful main job execution."""

    def test_main_success_local_environment(self):
        """Test successful job execution in local environment."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 0
                mock_service.process_all_file_types.assert_called_once()

                call_args = mock_service.process_all_file_types.call_args
                assert call_args.kwargs['api_params'] is None
                assert 'output_dir' in call_args.kwargs

    def test_main_success_production_environment(self):
        """Test successful job execution in production environment."""
        with patch.dict(os.environ, {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 0
                mock_service.process_all_file_types.assert_called_once()

    def test_main_success_development_environment(self):
        """Test successful job execution in development environment."""
        with patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'dev-bucket'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 0

    def test_main_uses_correct_output_directory_local(self):
        """Test that main uses correct output directory for local environment."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                main()

                call_args = mock_service.process_all_file_types.call_args
                assert call_args.kwargs['output_dir'] == "app/output/akos_eligibility"

    def test_main_uses_correct_output_directory_production(self):
        """Test that main uses correct output directory for production environment."""
        with patch.dict(os.environ, {'API_ENV': 'production'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                main()

                call_args = mock_service.process_all_file_types.call_args
                assert call_args.kwargs['output_dir'] == "temp/akos_eligibility"

    def test_main_uses_custom_local_output_directory(self):
        """Test that main uses custom LOCAL_OUTPUT_DIR when provided."""
        with patch.dict(os.environ, {'API_ENV': 'local', 'LOCAL_OUTPUT_DIR': '/custom/path'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                main()

                call_args = mock_service.process_all_file_types.call_args
                assert call_args.kwargs['output_dir'] == "/custom/path"


class TestMainFunctionFailure:
    """Test cases for failure scenarios in main job execution."""

    def test_main_failure_vpc_only(self):
        """Test job execution when only VPC file type fails."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': False, 'DPC': True}
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 1

    def test_main_failure_dpc_only(self):
        """Test job execution when only DPC file type fails."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': False}
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 1

    def test_main_failure_both_file_types(self):
        """Test job execution when both file types fail."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': False, 'DPC': False}
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 1


class TestMainFunctionExceptionHandling:
    """Test cases for exception handling in main job execution."""

    def test_main_exception_during_service_initialization(self):
        """Test exception handling when service initialization fails."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service_class.side_effect = Exception("Service initialization failed")

                result = main()

                assert result == 1

    def test_main_exception_during_processing(self):
        """Test exception handling when service processing raises exception."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.side_effect = Exception("Processing failed")
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 1

    def test_main_exception_with_runtime_error(self):
        """Test exception handling with RuntimeError."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service_class.side_effect = RuntimeError("Runtime error occurred")

                result = main()

                assert result == 1

    def test_main_exception_with_value_error(self):
        """Test exception handling with ValueError."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service_class.side_effect = ValueError("Invalid value")

                result = main()

                assert result == 1


class TestMainFunctionLogging:
    """Test cases for logging functionality in main job execution."""

    def test_main_logs_start_message(self):
        """Test that main function logs start message."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                with patch('app.jobs.akos_eligibility_job.logger') as mock_logger:
                    main()

                    calls = [str(call) for call in mock_logger.info.call_args_list]
                    assert any('AKOS ELIGIBILITY FILE GENERATION JOB STARTED' in call for call in calls)

    def test_main_logs_environment_info(self):
        """Test that main function logs environment information."""
        with patch.dict(os.environ, {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                with patch('app.jobs.akos_eligibility_job.logger') as mock_logger:
                    main()

                    calls = [str(call) for call in mock_logger.info.call_args_list]
                    assert any('production' in call for call in calls)
                    assert any('test-bucket' in call for call in calls)

    def test_main_logs_success_message(self):
        """Test that main function logs success message."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                with patch('app.jobs.akos_eligibility_job.logger') as mock_logger:
                    main()

                    calls = [str(call) for call in mock_logger.info.call_args_list]
                    assert any('completed successfully for all file types' in call for call in calls)

    def test_main_logs_failure_message_with_failed_types(self):
        """Test that main function logs failure message with failed file types."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': False, 'DPC': True}
                mock_service_class.return_value = mock_service

                with patch('app.jobs.akos_eligibility_job.logger') as mock_logger:
                    main()

                    calls = [str(call) for call in mock_logger.error.call_args_list]
                    assert any('failed for' in call for call in calls)
                    assert any('VPC' in call for call in calls)

    def test_main_logs_exception_message(self):
        """Test that main function logs exception message."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service_class.side_effect = Exception("Test error")

                with patch('app.jobs.akos_eligibility_job.logger') as mock_logger:
                    main()

                    calls = [str(call) for call in mock_logger.error.call_args_list]
                    assert any('Unexpected error' in call for call in calls)

    def test_main_logs_warning_when_s3_bucket_not_configured(self):
        """Test that main function logs warning when S3 bucket is not configured."""
        with patch.dict(os.environ, {'API_ENV': 'production'}, clear=True):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                with patch('app.jobs.akos_eligibility_job.logger') as mock_logger:
                    main()

                    calls = [str(call) for call in mock_logger.warning.call_args_list]
                    assert any('S3_BUCKET not configured' in call for call in calls)

    def test_main_no_s3_warning_for_local_environment(self):
        """Test that main function does not log S3 warning for local environment."""
        with patch.dict(os.environ, {'API_ENV': 'local'}, clear=True):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                with patch('app.jobs.akos_eligibility_job.logger') as mock_logger:
                    main()

                    # Should not have any S3 warnings for local environment
                    warning_calls = [str(call) for call in mock_logger.warning.call_args_list]
                    assert not any('S3_BUCKET' in call for call in warning_calls)


class TestMainFunctionEnvironmentVariables:
    """Test cases for environment variable handling."""

    def test_main_default_environment_is_production(self):
        """Test that main function defaults to production when API_ENV not set."""
        with patch.dict(os.environ, {}, clear=True):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                with patch('app.jobs.akos_eligibility_job.logger') as mock_logger:
                    main()

                    # Should default to 'production'
                    calls = [str(call) for call in mock_logger.info.call_args_list]
                    assert any('production' in call for call in calls)

    def test_main_uses_environment_variables_correctly(self):
        """Test that main function uses environment variables correctly."""
        with patch.dict(os.environ, {
            'API_ENV': 'staging',
            'S3_BUCKET': 'staging-bucket'
        }):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                with patch('app.jobs.akos_eligibility_job.logger') as mock_logger:
                    main()

                    calls = [str(call) for call in mock_logger.info.call_args_list]
                    assert any('staging' in call for call in calls)
                    assert any('staging-bucket' in call for call in calls)

    def test_main_case_insensitive_local_environment(self):
        """Test that local environment check is case-insensitive."""
        with patch.dict(os.environ, {'API_ENV': 'LOCAL'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                main()

                call_args = mock_service.process_all_file_types.call_args
                # Should use local output directory
                assert 'app/output/akos_eligibility' in call_args.kwargs['output_dir']

    def test_main_with_minimal_environment(self):
        """Test main with minimal environment configuration."""
        minimal_env = {'API_ENV': 'local'}

        with patch.dict(os.environ, minimal_env, clear=True):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 0


class TestMainFunctionServiceInteraction:
    """Test cases for service interaction."""

    def test_main_calls_process_all_file_types_once(self):
        """Test that main calls process_all_file_types exactly once."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                main()

                assert mock_service.process_all_file_types.call_count == 1

    def test_main_passes_none_api_params(self):
        """Test that main passes None for api_params."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                main()

                call_args = mock_service.process_all_file_types.call_args
                assert call_args.kwargs['api_params'] is None

    def test_main_service_initialization_called_once(self):
        """Test that service is initialized exactly once."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                main()

                assert mock_service_class.call_count == 1

    def test_main_handles_empty_results_dict(self):
        """Test that main handles empty results dictionary."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {}
                mock_service_class.return_value = mock_service

                result = main()

                # Empty dict means all() returns True
                assert result == 0

    def test_main_handles_partial_results(self):
        """Test that main handles partial results (only one file type)."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True}
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 0


class TestJobIntegration:
    """Integration tests for the job module."""

    def test_module_imports(self):
        """Test that all required imports work correctly."""
        try:
            from app.jobs.akos_eligibility_job import main
            from app.jobs.akos_eligibility_job import logger

            assert callable(main)
            assert logger is not None

        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    def test_constants_accessible(self):
        """Test that required constants are accessible."""
        from app.constants import API_ENV

        assert API_ENV is not None
        assert isinstance(API_ENV, str)

    def test_service_import(self):
        """Test that AKOSEligibilityService can be imported."""
        try:
            from app.services.akos_eligibility_service import AKOSEligibilityService

            assert AKOSEligibilityService is not None

        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    def test_job_can_be_run_as_module(self):
        """Test that job can be run as a module."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.akos_eligibility_job.AKOSEligibilityService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_all_file_types.return_value = {'VPC': True, 'DPC': True}
                mock_service_class.return_value = mock_service

                # This simulates running: python -m app.jobs.akos_eligibility_job
                result = main()

                assert result == 0


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--cov=app.jobs.akos_eligibility_job', '--cov-report=term-missing'])

