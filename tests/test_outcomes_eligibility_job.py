"""
Test cases for Outcomes Eligibility Job.

Covers:
- Successful execution across environments
- Output directory selection
- Error and exception handling
- Logging behaviour
- Environment variable handling
- Service interaction
"""

import os
from unittest.mock import Mock, patch

import pytest

from app.jobs.outcomes_eligibility_job import main


class TestMainFunctionSuccess:
    """Successful execution scenarios."""

    def test_main_success_local_environment(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                assert main() == 0
                mock_svc.process_eligibility_file.assert_called_once()

    def test_main_success_development_environment(self):
        with patch.dict(os.environ, {"API_ENV": "development", "S3_BUCKET": "dev-bucket"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                assert main() == 0

    def test_main_success_production_environment(self):
        with patch.dict(os.environ, {"API_ENV": "production", "S3_BUCKET": "prod-bucket"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                assert main() == 0


class TestMainFunctionOutputDirectory:
    """Output directory selection by environment."""

    def test_local_uses_app_output_dir(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                main()

                call_kwargs = mock_svc.process_eligibility_file.call_args.kwargs
                assert call_kwargs["output_dir"] == "app/output/outcomes_eligibility"

    def test_local_uses_custom_local_output_dir(self):
        with patch.dict(os.environ, {"API_ENV": "local", "LOCAL_OUTPUT_DIR": "/custom/path"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                main()

                call_kwargs = mock_svc.process_eligibility_file.call_args.kwargs
                assert call_kwargs["output_dir"] == "/custom/path"

    def test_development_uses_temp_dir(self):
        with patch.dict(os.environ, {"API_ENV": "development"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                main()

                call_kwargs = mock_svc.process_eligibility_file.call_args.kwargs
                assert call_kwargs["output_dir"] == "temp/outcomes_eligibility"

    def test_production_uses_temp_dir(self):
        with patch.dict(os.environ, {"API_ENV": "production"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                main()

                call_kwargs = mock_svc.process_eligibility_file.call_args.kwargs
                assert call_kwargs["output_dir"] == "temp/outcomes_eligibility"


class TestMainFunctionFailure:
    """Failure scenarios."""

    def test_main_returns_1_when_service_returns_false(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = False
                mock_cls.return_value = mock_svc

                assert main() == 1

    def test_main_returns_1_on_service_init_exception(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_cls.side_effect = Exception("Service init failed")

                assert main() == 1

    def test_main_returns_1_on_processing_exception(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.side_effect = Exception("Processing failed")
                mock_cls.return_value = mock_svc

                assert main() == 1

    def test_main_returns_1_on_runtime_error(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_cls.side_effect = RuntimeError("Runtime error")

                assert main() == 1


class TestMainFunctionLogging:
    """Logging behaviour."""

    def test_logs_job_started(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                with patch("app.jobs.outcomes_eligibility_job.logger") as mock_logger:
                    main()
                    calls = [str(c) for c in mock_logger.info.call_args_list]
                    assert any("OUTCOMES ELIGIBILITY FILE GENERATION JOB STARTED" in c for c in calls)

    def test_logs_success(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                with patch("app.jobs.outcomes_eligibility_job.logger") as mock_logger:
                    main()
                    calls = [str(c) for c in mock_logger.info.call_args_list]
                    assert any("COMPLETED SUCCESSFULLY" in c for c in calls)

    def test_logs_failure(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = False
                mock_cls.return_value = mock_svc

                with patch("app.jobs.outcomes_eligibility_job.logger") as mock_logger:
                    main()
                    calls = [str(c) for c in mock_logger.error.call_args_list]
                    assert any("FAILED" in c for c in calls)

    def test_logs_s3_bucket(self):
        with patch.dict(os.environ, {"API_ENV": "production", "S3_BUCKET": "my-bucket"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                with patch("app.jobs.outcomes_eligibility_job.logger") as mock_logger:
                    main()
                    calls = [str(c) for c in mock_logger.info.call_args_list]
                    assert any("my-bucket" in c for c in calls)

    def test_logs_s3_warning_when_no_bucket(self):
        with patch.dict(os.environ, {"API_ENV": "production"}, clear=True):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                with patch("app.jobs.outcomes_eligibility_job.logger") as mock_logger:
                    main()
                    calls = [str(c) for c in mock_logger.warning.call_args_list]
                    assert any("S3_BUCKET not configured" in c for c in calls)

    def test_logs_exception_message(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_cls.side_effect = Exception("Boom")

                with patch("app.jobs.outcomes_eligibility_job.logger") as mock_logger:
                    main()
                    calls = [str(c) for c in mock_logger.error.call_args_list]
                    assert any("Unexpected error" in c for c in calls)


class TestMainFunctionServiceInteraction:
    """Service interaction."""

    def test_service_initialized_once(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                main()

                assert mock_cls.call_count == 1

    def test_process_eligibility_file_called_once(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                main()

                assert mock_svc.process_eligibility_file.call_count == 1

    def test_api_params_passed_as_none(self):
        with patch.dict(os.environ, {"API_ENV": "local"}):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                main()

                call_kwargs = mock_svc.process_eligibility_file.call_args.kwargs
                assert call_kwargs["api_params"] is None


class TestJobIntegration:
    """Import and integration checks."""

    def test_module_imports(self):
        from app.jobs.outcomes_eligibility_job import main, logger
        assert callable(main)
        assert logger is not None

    def test_service_import(self):
        from app.services.outcomes_eligibility_service import OutcomesEligibilityService
        assert OutcomesEligibilityService is not None

    def test_constants_accessible(self):
        from app.constants import API_ENV, ENV_S3_BUCKET
        assert isinstance(API_ENV, str)
        assert isinstance(ENV_S3_BUCKET, str)

    def test_default_environment_is_production(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("app.jobs.outcomes_eligibility_job.OutcomesEligibilityService") as mock_cls:
                mock_svc = Mock()
                mock_svc.process_eligibility_file.return_value = True
                mock_cls.return_value = mock_svc

                with patch("app.jobs.outcomes_eligibility_job.logger") as mock_logger:
                    main()
                    calls = [str(c) for c in mock_logger.info.call_args_list]
                    assert any("production" in c for c in calls)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
