"""
Comprehensive test cases for Nomi ID Card Job.

This module tests the nomi_idcard_job module including:
- Main job execution
- Environment configuration
- Output directory determination
- Logging functionality
- Error handling
- Integration with NomiIDCardService
"""

import os
import sys
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch, call

import pytest

from app.jobs.nomi_idcard_job import (
    main,
    _log_environment_info,
    _log_job_parameters,
    _get_output_directory
)


class TestLogEnvironmentInfo:
    """Test cases for _log_environment_info function."""

    def test_log_environment_info_local(self):
        """Test logging for local environment."""
        with patch('app.jobs.nomi_idcard_job.logger') as mock_logger:
            _log_environment_info('local', None)

            mock_logger.info.assert_called_once()
            assert 'local' in str(mock_logger.info.call_args)

    def test_log_environment_info_production_with_bucket(self):
        """Test logging for production environment with S3 bucket."""
        with patch('app.jobs.nomi_idcard_job.logger') as mock_logger:
            _log_environment_info('production', 'my-s3-bucket')

            assert mock_logger.info.call_count == 2
            calls = [str(call) for call in mock_logger.info.call_args_list]
            assert any('production' in call for call in calls)
            assert any('my-s3-bucket' in call for call in calls)

    def test_log_environment_info_production_without_bucket(self):
        """Test logging for production environment without S3 bucket."""
        with patch('app.jobs.nomi_idcard_job.logger') as mock_logger:
            _log_environment_info('production', None)

            mock_logger.warning.assert_called_once()
            assert 'S3_BUCKET not configured' in str(mock_logger.warning.call_args)

    def test_log_environment_info_development_with_bucket(self):
        """Test logging for development environment with S3 bucket."""
        with patch('app.jobs.nomi_idcard_job.logger') as mock_logger:
            _log_environment_info('development', 'dev-bucket')

            # Development is treated like local, no S3 bucket warning
            mock_logger.warning.assert_not_called()


class TestLogJobParameters:
    """Test cases for _log_job_parameters function."""

    def test_log_job_parameters(self):
        """Test job parameters logging."""
        with patch('app.jobs.nomi_idcard_job.logger') as mock_logger:
            _log_job_parameters()

            assert mock_logger.info.call_count >= 2
            calls = [str(call) for call in mock_logger.info.call_args_list]
            assert any('Job Parameters' in call for call in calls)
            assert any('All groups' in call for call in calls)


class TestGetOutputDirectory:
    """Test cases for _get_output_directory function."""

    def test_get_output_directory_local_default(self):
        """Test output directory for local environment with default."""
        with patch('app.jobs.nomi_idcard_job.logger'):
            with patch.dict(os.environ, {}, clear=True):
                result = _get_output_directory('local')

                assert result == "app/output/nomi_idcard"

    def test_get_output_directory_local_custom(self):
        """Test output directory for local environment with custom path."""
        with patch('app.jobs.nomi_idcard_job.logger'):
            with patch.dict(os.environ, {'LOCAL_OUTPUT_DIR': '/custom/path'}):
                result = _get_output_directory('local')

                assert result == "/custom/path"

    def test_get_output_directory_production(self):
        """Test output directory for production environment."""
        with patch('app.jobs.nomi_idcard_job.logger'):
            result = _get_output_directory('production')

            assert result == "temp/nomi_idcard"

    def test_get_output_directory_development(self):
        """Test output directory for development environment."""
        with patch('app.jobs.nomi_idcard_job.logger'):
            result = _get_output_directory('development')

            assert result == "temp/nomi_idcard"

    def test_get_output_directory_staging(self):
        """Test output directory for staging environment."""
        with patch('app.jobs.nomi_idcard_job.logger'):
            result = _get_output_directory('staging')

            assert result == "temp/nomi_idcard"

    def test_get_output_directory_logs_result(self):
        """Test that output directory is logged."""
        with patch('app.jobs.nomi_idcard_job.logger') as mock_logger:
            _get_output_directory('local')

            mock_logger.info.assert_called_once()
            assert 'Output directory' in str(mock_logger.info.call_args)


class TestMainFunction:
    """Test cases for the main job function."""

    def test_main_success_local_environment(self):
        """Test successful job execution in local environment."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_idcard_file.return_value = True
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 0
                mock_service.process_idcard_file.assert_called_once()

                call_args = mock_service.process_idcard_file.call_args
                assert call_args.kwargs['group_id'] is None
                assert call_args.kwargs['api_params'] is None
                assert 'output_dir' in call_args.kwargs

    def test_main_success_production_environment(self):
        """Test successful job execution in production environment."""
        with patch.dict(os.environ, {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'}):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_idcard_file.return_value = True
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 0
                mock_service.process_idcard_file.assert_called_once()

    def test_main_failure(self):
        """Test job execution when service returns failure."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_idcard_file.return_value = False
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 1

    def test_main_exception_handling(self):
        """Test exception handling in main function."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service_class.side_effect = Exception("Service initialization failed")

                result = main()

                assert result == 1

    def test_main_service_exception(self):
        """Test exception handling when service raises exception."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_idcard_file.side_effect = Exception("Processing failed")
                mock_service_class.return_value = mock_service

                result = main()

                assert result == 1

    def test_main_uses_environment_variables(self):
        """Test that main function uses environment variables correctly."""
        with patch.dict(os.environ, {
            'API_ENV': 'staging',
            'S3_BUCKET': 'staging-bucket'
        }):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_idcard_file.return_value = True
                mock_service_class.return_value = mock_service

                with patch('app.jobs.nomi_idcard_job._log_environment_info') as mock_log_env:
                    main()

                    mock_log_env.assert_called_once_with('staging', 'staging-bucket')

    def test_main_default_environment(self):
        """Test that main function defaults to production when API_ENV not set."""
        with patch.dict(os.environ, {}, clear=True):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_idcard_file.return_value = True
                mock_service_class.return_value = mock_service

                with patch('app.jobs.nomi_idcard_job._log_environment_info') as mock_log_env:
                    main()

                    # Should default to 'production'
                    call_args = mock_log_env.call_args
                    assert call_args[0][0] == 'production'

    def test_main_logs_execution_id(self):
        """Test that main function logs execution ID."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_idcard_file.return_value = True
                mock_service_class.return_value = mock_service

                with patch('app.jobs.nomi_idcard_job.logger') as mock_logger:
                    main()

                    # Check that execution ID is logged
                    calls = [str(call) for call in mock_logger.info.call_args_list]
                    assert any('Execution ID' in call for call in calls)

    def test_main_logs_success_message(self):
        """Test that main function logs success message."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_idcard_file.return_value = True
                mock_service_class.return_value = mock_service

                with patch('app.jobs.nomi_idcard_job.logger') as mock_logger:
                    main()

                    calls = [str(call) for call in mock_logger.info.call_args_list]
                    assert any('completed successfully' in call for call in calls)

    def test_main_logs_failure_message(self):
        """Test that main function logs failure message."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_idcard_file.return_value = False
                mock_service_class.return_value = mock_service

                with patch('app.jobs.nomi_idcard_job.logger') as mock_logger:
                    main()

                    calls = [str(call) for call in mock_logger.error.call_args_list]
                    assert any('failed' in call for call in calls)

    def test_main_logs_exception_message(self):
        """Test that main function logs exception message."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service_class.side_effect = Exception("Test error")

                with patch('app.jobs.nomi_idcard_job.logger') as mock_logger:
                    main()

                    calls = [str(call) for call in mock_logger.error.call_args_list]
                    assert any('Unexpected error' in call for call in calls)

    def test_main_calls_helper_functions(self):
        """Test that main function calls all helper functions."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_idcard_file.return_value = True
                mock_service_class.return_value = mock_service

                with patch('app.jobs.nomi_idcard_job._log_environment_info') as mock_log_env:
                    with patch('app.jobs.nomi_idcard_job._log_job_parameters') as mock_log_params:
                        with patch('app.jobs.nomi_idcard_job._get_output_directory') as mock_get_dir:
                            mock_get_dir.return_value = 'test/dir'

                            main()

                            mock_log_env.assert_called_once()
                            mock_log_params.assert_called_once()
                            mock_get_dir.assert_called_once()


class TestJobIntegration:
    """Integration tests for the job."""

    def test_job_module_imports(self):
        """Test that all required imports work correctly."""
        try:
            from app.jobs.nomi_idcard_job import (
                main,
                _log_environment_info,
                _log_job_parameters,
                _get_output_directory
            )
            assert callable(main)
            assert callable(_log_environment_info)
            assert callable(_log_job_parameters)
            assert callable(_get_output_directory)
        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    def test_job_can_be_run_as_module(self):
        """Test that job can be run as a module."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.nomi_idcard_job.NomiIDCardService') as mock_service_class:
                mock_service = Mock()
                mock_service.process_idcard_file.return_value = True
                mock_service_class.return_value = mock_service

                # This simulates running: python -m app.jobs.nomi_idcard_job
                result = main()

                assert result == 0


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--cov=app.jobs.nomi_idcard_job', '--cov-report=term-missing'])
