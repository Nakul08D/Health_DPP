"""
Test suite for NOMI Payment Job.

Covers _log_environment_info, _log_job_parameters,
_get_output_directory, _parse_arguments, and main().
"""

import os
import sys
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

import pytest

# Ensure app root is on the path
sys.path.append(str(Path(__file__).parent.parent))

from app.jobs.nomi_payment_job import (
    _log_environment_info,
    _log_job_parameters,
    _get_output_directory,
    _parse_arguments,
    main,
)


# ---------------------------------------------------------------------------
# TestLogEnvironmentInfo
# ---------------------------------------------------------------------------

class TestLogEnvironmentInfo:
    """Test cases for _log_environment_info."""

    @patch('app.jobs.nomi_payment_job.logger')
    def test_local_env_logs_info_no_warning(self, mock_logger):
        _log_environment_info('local', None)
        mock_logger.info.assert_called_once()
        mock_logger.warning.assert_not_called()

    @patch('app.jobs.nomi_payment_job.logger')
    def test_development_env_no_warning(self, mock_logger):
        _log_environment_info('development', 'my-bucket')
        mock_logger.warning.assert_not_called()

    @patch('app.jobs.nomi_payment_job.logger')
    def test_qa_env_no_warning(self, mock_logger):
        _log_environment_info('qa', None)
        mock_logger.warning.assert_not_called()

    @patch('app.jobs.nomi_payment_job.logger')
    def test_production_with_bucket_logs_bucket(self, mock_logger):
        _log_environment_info('production', 'prod-bucket')
        assert mock_logger.info.call_count == 2
        calls = [str(c) for c in mock_logger.info.call_args_list]
        assert any('production' in c for c in calls)
        assert any('prod-bucket' in c for c in calls)
        mock_logger.warning.assert_not_called()

    @patch('app.jobs.nomi_payment_job.logger')
    def test_production_without_bucket_warns(self, mock_logger):
        _log_environment_info('production', None)
        mock_logger.warning.assert_called_once()
        assert 'S3_BUCKET not configured' in str(mock_logger.warning.call_args)


# ---------------------------------------------------------------------------
# TestLogJobParameters
# ---------------------------------------------------------------------------

class TestLogJobParameters:
    """Test cases for _log_job_parameters."""

    @patch('app.jobs.nomi_payment_job.logger')
    def test_logs_paid_date_when_provided(self, mock_logger):
        _log_job_parameters('2026-03-20')
        calls = [str(c) for c in mock_logger.info.call_args_list]
        assert any('2026-03-20' in c for c in calls)

    @patch('app.jobs.nomi_payment_job.logger')
    def test_logs_all_dates_label_when_none(self, mock_logger):
        _log_job_parameters(None)
        calls = [str(c) for c in mock_logger.info.call_args_list]
        assert any('all dates' in c for c in calls)

    @patch('app.jobs.nomi_payment_job.logger')
    def test_logs_job_parameters_header(self, mock_logger):
        _log_job_parameters('2026-03-20')
        calls = [str(c) for c in mock_logger.info.call_args_list]
        assert any('Job Parameters' in c for c in calls)


# ---------------------------------------------------------------------------
# TestGetOutputDirectory
# ---------------------------------------------------------------------------

class TestGetOutputDirectory:
    """Test cases for _get_output_directory."""

    def test_local_returns_local_output_path(self):
        assert _get_output_directory('local') == 'app/output/nomi_payment'

    def test_development_returns_temp(self):
        assert _get_output_directory('development') == 'temp'

    def test_production_returns_temp(self):
        assert _get_output_directory('production') == 'temp'

    def test_qa_returns_temp(self):
        assert _get_output_directory('qa') == 'temp'

    def test_staging_returns_temp(self):
        assert _get_output_directory('staging') == 'temp'

    def test_unknown_env_returns_temp(self):
        assert _get_output_directory('unknown') == 'temp'


# ---------------------------------------------------------------------------
# TestParseArguments
# ---------------------------------------------------------------------------

class TestParseArguments:
    """Test cases for _parse_arguments (mocking sys.argv)."""

    def test_parses_explicit_paid_date(self):
        with patch('sys.argv', ['prog', '--paid_date', '2026-03-20']):
            args = _parse_arguments()
        assert args.paid_date == '2026-03-20'

    def test_defaults_to_none_when_no_args(self):
        with patch('sys.argv', ['prog']):
            args = _parse_arguments()
        assert args.paid_date is None

    def test_paid_date_attribute_exists(self):
        with patch('sys.argv', ['prog']):
            args = _parse_arguments()
        assert hasattr(args, 'paid_date')


# ---------------------------------------------------------------------------
# TestMainFunction
# ---------------------------------------------------------------------------

class TestMainFunction:
    """Test cases for main()."""

    def _mock_args(self, paid_date=None):
        args = MagicMock()
        args.paid_date = paid_date
        return args

    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_success_with_paid_date_returns_zero(self, mock_parse, mock_svc_cls):
        mock_parse.return_value = self._mock_args('2026-03-20')
        mock_svc = Mock()
        mock_svc.process_payment_file.return_value = True
        mock_svc_cls.return_value = mock_svc

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            result = main()

        assert result == 0
        mock_svc.process_payment_file.assert_called_once_with(
            paid_date='2026-03-20',
            api_params=None,
            output_dir='app/output/nomi_payment',
        )

    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_success_without_paid_date_returns_zero(self, mock_parse, mock_svc_cls):
        mock_parse.return_value = self._mock_args()
        mock_svc = Mock()
        mock_svc.process_payment_file.return_value = True
        mock_svc_cls.return_value = mock_svc

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            result = main()

        assert result == 0
        call_kwargs = mock_svc.process_payment_file.call_args.kwargs
        assert call_kwargs['paid_date'] is None

    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_service_returns_false_gives_exit_code_one(self, mock_parse, mock_svc_cls):
        mock_parse.return_value = self._mock_args('2026-03-20')
        mock_svc = Mock()
        mock_svc.process_payment_file.return_value = False
        mock_svc_cls.return_value = mock_svc

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            result = main()

        assert result == 1

    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_service_exception_gives_exit_code_one(self, mock_parse, mock_svc_cls):
        mock_parse.return_value = self._mock_args('2026-03-20')
        mock_svc_cls.side_effect = Exception("init failure")

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            result = main()

        assert result == 1

    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_process_exception_gives_exit_code_one(self, mock_parse, mock_svc_cls):
        mock_parse.return_value = self._mock_args('2026-03-20')
        mock_svc = Mock()
        mock_svc.process_payment_file.side_effect = RuntimeError("boom")
        mock_svc_cls.return_value = mock_svc

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            result = main()

        assert result == 1

    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_defaults_to_production_when_api_env_not_set(self, mock_parse, mock_svc_cls):
        mock_parse.return_value = self._mock_args('2026-03-20')
        mock_svc = Mock()
        mock_svc.process_payment_file.return_value = True
        mock_svc_cls.return_value = mock_svc

        env_without_api_env = {k: v for k, v in os.environ.items() if k != 'API_ENV'}
        with patch.dict(os.environ, env_without_api_env, clear=True):
            with patch('app.jobs.nomi_payment_job._log_environment_info') as mock_log_env:
                main()
            mock_log_env.assert_called_once()
            assert mock_log_env.call_args[0][0] == 'production'

    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_production_env_uses_temp_output_dir(self, mock_parse, mock_svc_cls):
        mock_parse.return_value = self._mock_args('2026-03-20')
        mock_svc = Mock()
        mock_svc.process_payment_file.return_value = True
        mock_svc_cls.return_value = mock_svc

        with patch.dict(os.environ, {'API_ENV': 'production', 'S3_BUCKET': 'prod-bucket'}):
            result = main()

        assert result == 0
        call_kwargs = mock_svc.process_payment_file.call_args.kwargs
        assert call_kwargs['output_dir'] == 'temp'

    @patch('app.jobs.nomi_payment_job.logger')
    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_success_logs_execution_id_and_completed(self, mock_parse, mock_svc_cls, mock_logger):
        mock_parse.return_value = self._mock_args('2026-03-20')
        mock_svc = Mock()
        mock_svc.process_payment_file.return_value = True
        mock_svc_cls.return_value = mock_svc

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            main()

        calls = [str(c) for c in mock_logger.info.call_args_list]
        assert any('Execution ID' in c for c in calls)
        assert any('completed successfully' in c for c in calls)

    @patch('app.jobs.nomi_payment_job.logger')
    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_failure_logs_failed_message(self, mock_parse, mock_svc_cls, mock_logger):
        mock_parse.return_value = self._mock_args('2026-03-20')
        mock_svc = Mock()
        mock_svc.process_payment_file.return_value = False
        mock_svc_cls.return_value = mock_svc

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            main()

        calls = [str(c) for c in mock_logger.error.call_args_list]
        assert any('failed' in c for c in calls)

    @patch('app.jobs.nomi_payment_job.logger')
    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_exception_logs_unexpected_error(self, mock_parse, mock_svc_cls, mock_logger):
        mock_parse.return_value = self._mock_args()
        mock_svc_cls.side_effect = Exception("critical failure")

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            main()

        calls = [str(c) for c in mock_logger.error.call_args_list]
        assert any('Unexpected error' in c for c in calls)

    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_calls_log_environment_info(self, mock_parse, mock_svc_cls):
        mock_parse.return_value = self._mock_args('2026-03-20')
        mock_svc = Mock()
        mock_svc.process_payment_file.return_value = True
        mock_svc_cls.return_value = mock_svc

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            with patch('app.jobs.nomi_payment_job._log_environment_info') as mock_log_env:
                main()
            mock_log_env.assert_called_once()

    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_api_params_always_none(self, mock_parse, mock_svc_cls):
        mock_parse.return_value = self._mock_args('2026-03-20')
        mock_svc = Mock()
        mock_svc.process_payment_file.return_value = True
        mock_svc_cls.return_value = mock_svc

        with patch.dict(os.environ, {'API_ENV': 'local'}):
            main()

        call_kwargs = mock_svc.process_payment_file.call_args.kwargs
        assert call_kwargs['api_params'] is None


# ---------------------------------------------------------------------------
# TestJobIntegration
# ---------------------------------------------------------------------------

class TestJobIntegration:
    """Integration-style tests for nomi_payment_job module."""

    def test_module_functions_are_callable(self):
        assert callable(_log_environment_info)
        assert callable(_log_job_parameters)
        assert callable(_get_output_directory)
        assert callable(_parse_arguments)
        assert callable(main)

    def test_module_constants_accessible(self):
        import app.jobs.nomi_payment_job as job_module
        assert hasattr(job_module, 'logger')

    @patch('app.jobs.nomi_payment_job.NomiPaymentService')
    @patch('app.jobs.nomi_payment_job._parse_arguments')
    def test_full_workflow_all_environments(self, mock_parse, mock_svc_cls):
        envs = [
            ('local', 'app/output/nomi_payment'),
            ('development', 'temp'),
            ('qa', 'temp'),
            ('production', 'temp'),
        ]
        for env, expected_dir in envs:
            mock_parse.return_value = MagicMock(paid_date='2026-03-20')
            mock_svc = Mock()
            mock_svc.process_payment_file.return_value = True
            mock_svc_cls.return_value = mock_svc

            with patch.dict(os.environ, {'API_ENV': env}):
                result = main()

            assert result == 0, f"Expected 0 for env={env}"
            call_kwargs = mock_svc.process_payment_file.call_args.kwargs
            assert call_kwargs['output_dir'] == expected_dir, f"Wrong dir for env={env}"


if __name__ == '__main__':
    pytest.main([__file__, '-v',
                 '--cov=app.jobs.nomi_payment_job',
                 '--cov-report=term-missing'])

