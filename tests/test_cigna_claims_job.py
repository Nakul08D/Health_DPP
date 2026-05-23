"""
Test suite for Cigna Claims Job.

This module contains comprehensive tests for the Cigna claims job,
covering main function, date range calculation, environment handling,
and error scenarios.
"""

import logging
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch, call

import pytest

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

import app.jobs.cigna_claims_job
from app.jobs.cigna_claims_job import (
    main,
    get_prior_month_date_range,
    _log_environment_info,
    _resolve_date_range,
    _get_output_directory,
    _log_job_parameters
)
from app.constants import API_ENV, ENV_S3_BUCKET

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


class TestGetPriorMonthDateRange:
    """Test cases for get_prior_month_date_range function."""

    def test_prior_month_date_range_mid_year(self):
        """Test prior month calculation for mid-year date."""
        with patch('app.jobs.cigna_claims_job.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime(2025, 7, 15)
            mock_datetime.strptime = datetime.strptime

            first_day, last_day = get_prior_month_date_range()

            assert first_day == '2025-06-01'
            assert last_day == '2025-06-30'

    def test_prior_month_date_range_january(self):
        """Test prior month calculation for January (crosses year boundary)."""
        with patch('app.jobs.cigna_claims_job.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime(2025, 1, 1)
            mock_datetime.strptime = datetime.strptime

            first_day, last_day = get_prior_month_date_range()

            assert first_day == '2024-12-01'
            assert last_day == '2024-12-31'

    def test_prior_month_date_range_march_leap_year(self):
        """Test prior month calculation for March in leap year (February has 29 days)."""
        with patch('app.jobs.cigna_claims_job.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 3, 1)
            mock_datetime.strptime = datetime.strptime

            first_day, last_day = get_prior_month_date_range()

            assert first_day == '2024-02-01'
            assert last_day == '2024-02-29'

    def test_prior_month_date_range_march_non_leap_year(self):
        """Test prior month calculation for March in non-leap year."""
        with patch('app.jobs.cigna_claims_job.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime(2025, 3, 1)
            mock_datetime.strptime = datetime.strptime

            first_day, last_day = get_prior_month_date_range()

            assert first_day == '2025-02-01'
            assert last_day == '2025-02-28'


class TestLogEnvironmentInfo:
    """Test cases for _log_environment_info function."""

    @patch('app.jobs.cigna_claims_job.logger')
    def test_log_environment_info_production_with_bucket(self, mock_logger):
        """Test logging for production environment with S3 bucket configured."""
        _log_environment_info('production', 'my-bucket')

        mock_logger.info.assert_any_call("Running in environment: production")
        mock_logger.info.assert_any_call("S3 bucket configured: my-bucket")
        mock_logger.warning.assert_not_called()

    @patch('app.jobs.cigna_claims_job.logger')
    def test_log_environment_info_production_without_bucket(self, mock_logger):
        """Test logging for production environment without S3 bucket."""
        _log_environment_info('production', None)

        mock_logger.info.assert_called_with("Running in environment: production")
        mock_logger.warning.assert_called_with(
            "S3_BUCKET not configured - S3 upload will be skipped"
        )

    @patch('app.jobs.cigna_claims_job.logger')
    def test_log_environment_info_local(self, mock_logger):
        """Test logging for local environment."""
        _log_environment_info('local', None)

        mock_logger.info.assert_called_with("Running in environment: local")
        mock_logger.warning.assert_not_called()

    @patch('app.jobs.cigna_claims_job.logger')
    def test_log_environment_info_development(self, mock_logger):
        """Test logging for development environment."""
        _log_environment_info('development', 'dev-bucket')

        mock_logger.info.assert_called_with("Running in environment: development")
        mock_logger.warning.assert_not_called()


class TestResolveDateRange:
    """Test cases for _resolve_date_range function."""

    @patch('app.jobs.cigna_claims_job.get_prior_month_date_range')
    def test_resolve_date_range_both_provided(self, mock_get_prior):
        """Test date range resolution when both dates are provided."""
        result = _resolve_date_range('2025-01-01', '2025-01-31')

        assert result == ('2025-01-01', '2025-01-31')
        mock_get_prior.assert_not_called()

    @patch('app.jobs.cigna_claims_job.get_prior_month_date_range')
    def test_resolve_date_range_none_provided(self, mock_get_prior):
        """Test date range resolution when no dates are provided."""
        mock_get_prior.return_value = ('2025-06-01', '2025-06-30')

        result = _resolve_date_range(None, None)

        assert result == ('2025-06-01', '2025-06-30')
        mock_get_prior.assert_called_once()

    @patch('app.jobs.cigna_claims_job.get_prior_month_date_range')
    def test_resolve_date_range_only_from_provided(self, mock_get_prior):
        """Test date range resolution when only from date is provided."""
        mock_get_prior.return_value = ('2025-06-01', '2025-06-30')

        result = _resolve_date_range('2025-05-15', None)

        assert result == ('2025-05-15', '2025-06-30')

    @patch('app.jobs.cigna_claims_job.get_prior_month_date_range')
    def test_resolve_date_range_only_to_provided(self, mock_get_prior):
        """Test date range resolution when only to date is provided."""
        mock_get_prior.return_value = ('2025-06-01', '2025-06-30')

        result = _resolve_date_range(None, '2025-07-15')

        assert result == ('2025-06-01', '2025-07-15')


class TestGetOutputDirectory:
    """Test cases for _get_output_directory function."""

    def test_get_output_directory_local(self):
        """Test output directory for local environment."""
        result = _get_output_directory('local')
        assert result == 'app/output/cigna_claims'

    def test_get_output_directory_local_with_custom_dir(self):
        """Test output directory for local environment with custom dir."""
        with patch.dict(os.environ, {'LOCAL_OUTPUT_DIR': 'custom/output'}):
            result = _get_output_directory('local')
            assert result == 'custom/output'

    def test_get_output_directory_development(self):
        """Test output directory for development environment."""
        result = _get_output_directory('development')
        assert result == 'temp/cigna_claims'

    def test_get_output_directory_production(self):
        """Test output directory for production environment."""
        result = _get_output_directory('production')
        assert result == 'temp/cigna_claims'

    def test_get_output_directory_case_insensitive(self):
        """Test output directory is case insensitive for local."""
        result = _get_output_directory('LOCAL')
        assert result == 'app/output/cigna_claims'


class TestLogJobParameters:
    """Test cases for _log_job_parameters function."""

    @patch('app.jobs.cigna_claims_job.logger')
    def test_log_job_parameters_with_group_id(self, mock_logger):
        """Test logging job parameters with group ID."""
        _log_job_parameters('2025-01-01', '2025-01-31', 'QUALXGGG')

        mock_logger.info.assert_any_call("Paid date from: 2025-01-01")
        mock_logger.info.assert_any_call("Paid date to: 2025-01-31")
        mock_logger.info.assert_any_call("Group ID: QUALXGGG")

    @patch('app.jobs.cigna_claims_job.logger')
    def test_log_job_parameters_without_group_id(self, mock_logger):
        """Test logging job parameters without group ID."""
        _log_job_parameters('2025-01-01', '2025-01-31', None)

        mock_logger.info.assert_any_call("Paid date from: 2025-01-01")
        mock_logger.info.assert_any_call("Paid date to: 2025-01-31")
        mock_logger.info.assert_any_call("Group ID: not specified (all groups)")


class TestCignaClaimsJobMain:
    """Test cases for main function."""

    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_main_success(self, mock_service_class):
        """Test successful job execution."""
        mock_service = Mock()
        mock_service.process_claims_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            result = main(
                paid_date_from='2025-01-01',
                paid_date_to='2025-01-31',
                group_id='QUALXGGG'
            )

        assert result == 0
        mock_service.process_claims_file.assert_called_once()

    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_main_failure(self, mock_service_class):
        """Test job execution failure."""
        mock_service = Mock()
        mock_service.process_claims_file.return_value = False
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            result = main()

        assert result == 1

    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_main_exception_handling(self, mock_service_class):
        """Test exception handling in main function."""
        mock_service_class.side_effect = Exception("Service initialization error")

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            result = main()

        assert result == 1

    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_main_default_parameters(self, mock_service_class):
        """Test main with default parameters uses prior month."""
        mock_service = Mock()
        mock_service.process_claims_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.cigna_claims_job.get_prior_month_date_range') as mock_date:
                mock_date.return_value = ('2025-06-01', '2025-06-30')
                result = main()

        assert result == 0
        call_args = mock_service.process_claims_file.call_args
        assert call_args.kwargs['paid_date_from'] == '2025-06-01'
        assert call_args.kwargs['paid_date_to'] == '2025-06-30'

    @patch('app.jobs.cigna_claims_job.logger')
    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_main_detailed_logging_flow(self, mock_service_class, mock_logger):
        """Test detailed logging flow throughout main function."""
        mock_service = Mock()
        mock_service.process_claims_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {
            'API_ENV': 'production',
            'S3_BUCKET': 'test-bucket'
        }):
            result = main(
                paid_date_from='2025-01-01',
                paid_date_to='2025-01-31'
            )

        assert result == 0
        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]

        expected_logs = [
            "Starting Cigna claims file generation job (monthly)",
            "Running in environment: production",
            "S3 bucket configured: test-bucket",
            "Cigna claims file generation completed successfully"
        ]

        for expected_log in expected_logs:
            assert any(expected_log in log_msg for log_msg in info_calls), \
                f"Expected log not found: {expected_log}"

    @patch('app.jobs.cigna_claims_job.logger')
    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_main_s3_bucket_none_warning(self, mock_service_class, mock_logger):
        """Test warning when S3_BUCKET is not configured in production."""
        mock_service = Mock()
        mock_service.process_claims_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'production'}, clear=True):
            result = main()

        assert result == 0
        mock_logger.warning.assert_called_with(
            "S3_BUCKET not configured - S3 upload will be skipped"
        )

    @patch('app.jobs.cigna_claims_job.logger')
    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_main_exception_logging(self, mock_service_class, mock_logger):
        """Test exception logging details."""
        error_message = "Test error for logging verification"
        mock_service_class.side_effect = Exception(error_message)

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            result = main()

        assert result == 1
        mock_logger.error.assert_called()

        # Check that the error message appears in any of the error log calls
        all_error_calls = [str(call) for call in mock_logger.error.call_args_list]
        assert any(error_message in call for call in all_error_calls), \
            f"Expected '{error_message}' in error logs, but got: {all_error_calls}"


class TestCignaClaimsJobEnvironment:
    """Test cases for environment-specific behavior."""

    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_environment_specific_output_directories(self, mock_service_class):
        """Test correct output directories for different environments."""
        test_cases = [
            ('local', 'app/output/cigna_claims'),
            ('development', 'temp/cigna_claims'),
            ('production', 'temp/cigna_claims'),
            ('staging', 'temp/cigna_claims')
        ]

        for env, expected_dir in test_cases:
            mock_service = Mock()
            mock_service.process_claims_file.return_value = True
            mock_service_class.return_value = mock_service

            with patch.dict(os.environ, {'API_ENV': env}):
                main(paid_date_from='2025-01-01', paid_date_to='2025-01-31')

                call_args = mock_service.process_claims_file.call_args
                assert call_args.kwargs['output_dir'] == expected_dir, \
                    f"Failed for environment: {env}"

    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_main_api_params_always_none(self, mock_service_class):
        """Test that api_params is always None as designed."""
        mock_service = Mock()
        mock_service.process_claims_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            main()

        call_args = mock_service.process_claims_file.call_args
        assert call_args.kwargs['api_params'] is None

    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_main_return_codes_comprehensive(self, mock_service_class):
        """Comprehensive test of all return code scenarios."""
        with patch.dict(os.environ, {'API_ENV': 'local'}):
            # Test success scenario
            mock_service = Mock()
            mock_service.process_claims_file.return_value = True
            mock_service_class.return_value = mock_service
            assert main() == 0

            # Test service processing failure
            mock_service.process_claims_file.return_value = False
            assert main() == 1

            # Test service initialization failure
            mock_service_class.side_effect = Exception("Init error")
            assert main() == 1

            # Test service processing exception
            mock_service_class.side_effect = None
            mock_service_class.return_value = mock_service
            mock_service.process_claims_file.side_effect = Exception("Process error")
            assert main() == 1


class TestCignaClaimsJobModuleLevel:
    """Test cases for module-level functionality."""

    def test_module_constants_access(self):
        """Test access to module constants."""
        import app.jobs.cigna_claims_job as job_module

        assert hasattr(job_module, 'API_ENV')
        assert hasattr(job_module, 'ENV_S3_BUCKET')

    def test_import_error_handling(self):
        """Test that imports work correctly."""
        try:
            import app.jobs.cigna_claims_job
            from app.jobs.cigna_claims_job import main
            from app.jobs.cigna_claims_job import get_prior_month_date_range
            from app.jobs.cigna_claims_job import logger

            assert callable(main)
            assert callable(get_prior_month_date_range)
            assert logger is not None

        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    def test_docstring_accuracy(self):
        """Test that function docstrings accurately describe behavior."""
        import app.jobs.cigna_claims_job

        main_doc = app.jobs.cigna_claims_job.main.__doc__

        # Verify key information is documented
        assert "Local" in main_doc
        assert "S3" in main_doc
        assert "SFTP" in main_doc
        assert "environment" in main_doc.lower()
        assert "paid_date_from" in main_doc
        assert "paid_date_to" in main_doc

    def test_module_level_imports_isolation(self):
        """Test that module imports don't interfere with each other."""
        import app.jobs.cigna_claims_job as job1
        import app.jobs.cigna_claims_job as job2

        assert job1 is job2
        assert hasattr(job1, 'main')
        assert hasattr(job2, 'main')


class TestCignaClaimsJobIntegration:
    """Integration tests for Cigna Claims Job."""

    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_full_workflow_local_environment(self, mock_service_class):
        """Test full workflow in local environment."""
        mock_service = Mock()
        mock_service.process_claims_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            result = main(
                paid_date_from='2025-01-01',
                paid_date_to='2025-01-31',
                group_id='QUALXGGG'
            )

        assert result == 0
        mock_service.process_claims_file.assert_called_once_with(
            paid_date_from='2025-01-01',
            paid_date_to='2025-01-31',
            group_id='QUALXGGG',
            api_params=None,
            output_dir='app/output/cigna_claims'
        )

    @patch('app.jobs.cigna_claims_job.CignaClaimsService')
    def test_full_workflow_production_environment(self, mock_service_class):
        """Test full workflow in production environment."""
        mock_service = Mock()
        mock_service.process_claims_file.return_value = True
        mock_service_class.return_value = mock_service

        with patch.dict(os.environ, {
            'API_ENV': 'production',
            'S3_BUCKET': 'prod-bucket'
        }):
            result = main(
                paid_date_from='2025-01-01',
                paid_date_to='2025-01-31'
            )

        assert result == 0
        mock_service.process_claims_file.assert_called_once_with(
            paid_date_from='2025-01-01',
            paid_date_to='2025-01-31',
            group_id=None,
            api_params=None,
            output_dir='temp/cigna_claims'
        )


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--cov=app.jobs.cigna_claims_job', '--cov-report=term-missing'])

