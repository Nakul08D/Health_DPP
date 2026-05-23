"""
Unit tests for SDS Eligibility Job.

This module contains comprehensive tests for the SDS eligibility job,
including job execution, error handling, and return codes.
"""

import os
import sys
import unittest
from unittest.mock import Mock, patch, call

import pytest

from app.jobs import sds_eligibility_job
from app.jobs.sds_eligibility_job import run_sds_eligibility_job, main


class TestSDSEligibilityJobExecution(unittest.TestCase):
    """Test cases for SDS eligibility job execution."""

    @patch('app.jobs.sds_eligibility_job.SDSEligibilityService')
    @patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'})
    def test_run_job_success(self, mock_service_class):
        """Test successful job execution."""
        # Setup mock service
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        result = run_sds_eligibility_job()

        assert result['success'] is True
        assert 'message' in result
        assert 'job_type' in result
        assert result['job_type'] == 'sds_eligibility'
        mock_service.process_eligibility_file.assert_called_once()

    @patch('app.jobs.sds_eligibility_job.SDSEligibilityService')
    @patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'})
    def test_run_job_with_custom_params(self, mock_service_class):
        """Test job execution with custom API parameters."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service

        custom_params = {'status': 'active', 'group_id': 'TEST_GROUP'}
        result = run_sds_eligibility_job(api_params=custom_params)

        assert result['success'] is True
        # Verify custom params were passed
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs.get('api_params') == custom_params

    @patch('app.jobs.sds_eligibility_job.SDSEligibilityService')
    @patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'})
    def test_run_job_service_failure(self, mock_service_class):
        """Test job execution when service returns False."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = False
        mock_service_class.return_value = mock_service

        result = run_sds_eligibility_job()

        assert result['success'] is False
        assert 'message' in result

    @patch('app.jobs.sds_eligibility_job.SDSEligibilityService')
    @patch.dict(os.environ, {'API_ENV': 'development', 'S3_BUCKET': 'test-bucket'})
    def test_run_job_service_exception(self, mock_service_class):
        """Test job execution when service raises an exception."""
        mock_service = Mock()
        mock_service.process_eligibility_file.side_effect = Exception("Service error")
        mock_service_class.return_value = mock_service

        result = run_sds_eligibility_job()

        assert result['success'] is False
        assert 'error' in result
        assert 'Service error' in result['error']


class TestSDSEligibilityJobMain(unittest.TestCase):
    """Test cases for main function."""

    @patch('app.jobs.sds_eligibility_job.run_sds_eligibility_job')
    def test_main_success(self, mock_run_job):
        """Test main function with successful job execution."""
        mock_run_job.return_value = {'success': True, 'message': 'Success'}

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 0
        mock_run_job.assert_called_once()

    @patch('app.jobs.sds_eligibility_job.run_sds_eligibility_job')
    def test_main_failure(self, mock_run_job):
        """Test main function with failed job execution."""
        mock_run_job.return_value = {'success': False, 'message': 'Test error'}

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 1

    @patch('app.jobs.sds_eligibility_job.run_sds_eligibility_job')
    def test_main_exception(self, mock_run_job):
        """Test main function when job raises an exception."""
        mock_run_job.return_value = {'success': False, 'error': 'Unexpected error'}

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 1


class TestSDSEligibilityJobIntegration(unittest.TestCase):
    """Integration tests for the job module."""

    def test_module_imports(self):
        """Test that all required imports work correctly."""
        try:
            from app.jobs.sds_eligibility_job import run_sds_eligibility_job, main
            from app.jobs.sds_eligibility_job import logger

            assert callable(run_sds_eligibility_job)
            assert callable(main)
            assert logger is not None
        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    def test_constants_accessible(self):
        """Test that required constants are accessible."""
        from app.constants import API_ENV, ENV_S3_BUCKET

        assert API_ENV is not None
        assert ENV_S3_BUCKET is not None

    def test_service_import(self):
        """Test that SDSEligibilityService can be imported."""
        try:
            from app.services.sds_eligibility_service import SDSEligibilityService

            assert SDSEligibilityService is not None
        except ImportError as e:
            pytest.fail(f"Import error: {e}")


if __name__ == '__main__':
    pytest.main([__file__, '-v'])

