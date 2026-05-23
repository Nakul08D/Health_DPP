"""
Comprehensive test suite for CAS to Cervey Eligibility Job.

This module contains tests for the CAS to Cervey eligibility job orchestrator,
covering job execution, Excel file generation, and environment-specific behavior.
"""

import os
import sys
import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock, call

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.jobs.cas_to_cervey_eligibility_job import run_cas_to_cervey_eligibility_job, main


class TestRunCASToCerveyEligibilityJob:
    """Test cases for run_cas_to_cervey_eligibility_job function."""

    @patch('app.jobs.cas_to_cervey_eligibility_job.CASToCerveyEligibilityService')
    @patch('app.jobs.cas_to_cervey_eligibility_job.os.getenv')
    def test_job_success(self, mock_getenv, mock_service_class):
        """Test successful job execution."""
        mock_getenv.return_value = 'local'

        # Mock service
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        # Run job
        result = run_cas_to_cervey_eligibility_job()

        # Verify result
        assert result['success'] is True
        assert result['job_type'] == 'cas_to_cervey_eligibility'
        assert 'generated and uploaded successfully' in result['message']

        # Verify service was called
        mock_service_instance.process_eligibility_file.assert_called_once()

    @patch('app.jobs.cas_to_cervey_eligibility_job.CASToCerveyEligibilityService')
    @patch('app.jobs.cas_to_cervey_eligibility_job.os.getenv')
    def test_job_failure(self, mock_getenv, mock_service_class):
        """Test job execution failure."""
        mock_getenv.return_value = 'local'

        # Mock service to return failure
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = False
        mock_service_class.return_value = mock_service_instance

        # Run job
        result = run_cas_to_cervey_eligibility_job()

        # Verify result
        assert result['success'] is False
        assert result['job_type'] == 'cas_to_cervey_eligibility'
        assert 'generation failed' in result['message']

    @patch('app.jobs.cas_to_cervey_eligibility_job.CASToCerveyEligibilityService')
    @patch('app.jobs.cas_to_cervey_eligibility_job.os.getenv')
    def test_job_exception_handling(self, mock_getenv, mock_service_class):
        """Test job handles exceptions gracefully."""
        mock_getenv.return_value = 'local'

        # Mock service to raise exception
        mock_service_class.side_effect = Exception("Test error")

        # Run job
        result = run_cas_to_cervey_eligibility_job()

        # Verify result
        assert result['success'] is False
        assert 'Test error' in result['message']
        assert result['job_type'] == 'cas_to_cervey_eligibility'

    @patch('app.jobs.cas_to_cervey_eligibility_job.CASToCerveyEligibilityService')
    @patch('app.jobs.cas_to_cervey_eligibility_job.os.getenv')
    def test_job_with_api_params(self, mock_getenv, mock_service_class):
        """Test job execution with API parameters."""
        mock_getenv.return_value = 'local'

        # Mock service
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        # Run job with parameters
        api_params = {'limit': 100, 'page': 1}
        result = run_cas_to_cervey_eligibility_job(api_params=api_params)

        # Verify result
        assert result['success'] is True

        # Verify service was called with parameters
        call_args = mock_service_instance.process_eligibility_file.call_args
        assert call_args.kwargs['api_params'] == api_params


class TestMainFunction:
    """Test cases for main function."""

    @patch('app.jobs.cas_to_cervey_eligibility_job.CASToCerveyEligibilityService')
    @patch('app.jobs.cas_to_cervey_eligibility_job.os.getenv')
    @patch('app.jobs.cas_to_cervey_eligibility_job.sys.exit')
    def test_main_success(self, mock_exit, mock_getenv, mock_service_class):
        """Test main function executes successfully."""
        mock_getenv.return_value = 'local'

        # Mock service
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service_instance

        # Call main
        main()

        # Verify exit code
        mock_exit.assert_called_once_with(0)

        # Verify service was called
        mock_service_instance.process_eligibility_file.assert_called_once()

    @patch('app.jobs.cas_to_cervey_eligibility_job.CASToCerveyEligibilityService')
    @patch('app.jobs.cas_to_cervey_eligibility_job.os.getenv')
    @patch('app.jobs.cas_to_cervey_eligibility_job.sys.exit')
    def test_main_failure(self, mock_exit, mock_getenv, mock_service_class):
        """Test main function handles failure."""
        mock_getenv.return_value = 'local'

        # Mock service to return failure
        mock_service_instance = MagicMock()
        mock_service_instance.process_eligibility_file.return_value = False
        mock_service_class.return_value = mock_service_instance

        # Call main
        main()

        # Verify exit code
        mock_exit.assert_called_once_with(1)

    @patch('app.jobs.cas_to_cervey_eligibility_job.CASToCerveyEligibilityService')
    @patch('app.jobs.cas_to_cervey_eligibility_job.os.getenv')
    @patch('app.jobs.cas_to_cervey_eligibility_job.sys.exit')
    def test_main_exception(self, mock_exit, mock_getenv, mock_service_class):
        """Test main function handles exceptions."""
        mock_getenv.return_value = 'local'

        # Mock service to raise exception
        mock_service_class.side_effect = Exception("Test error")

        # Call main
        main()

        # Verify exit code
        mock_exit.assert_called_once_with(1)

