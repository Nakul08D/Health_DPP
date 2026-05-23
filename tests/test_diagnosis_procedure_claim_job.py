"""
Unit tests for app.jobs.diagnosis_procedure_claim_job module.
"""

import sys
import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

from app.jobs.diagnosis_procedure_claim_job import (
    run_diagnosis_procedure_claim_job,
    main
)


class TestRunDiagnosisProcedureClaimJob:
    """Test cases for run_diagnosis_procedure_claim_job function."""

    @patch('app.jobs.diagnosis_procedure_claim_job.DiagnosisProcedureClaimService')
    def test_successful_job_with_data(self, mock_service_class):
        """Test successful job execution with data."""
        # Mock service instance
        mock_service = MagicMock()
        mock_service.process_claim_file.return_value = {
            'success': True,
            'filename': '20251218DiagnosisandProcedureReport.xlsx',
            'records_processed': 318,
            'date_range': '2025-12-01 to 2025-12-07',
            's3_uploaded': True,
            'email_sent': True,
            'validation_errors': []
        }
        mock_service_class.return_value = mock_service

        # Run job
        result = run_diagnosis_procedure_claim_job(
            date_from='2025-12-01',
            date_to='2025-12-07',
            group_id='HMH8879'
        )

        # Verify success
        assert result is True

        # Verify service was initialized with correct group_id
        mock_service_class.assert_called_once_with(group_id='HMH8879')

        # Verify process_claim_file was called with correct parameters
        mock_service.process_claim_file.assert_called_once_with(
            date_from='2025-12-01',
            date_to='2025-12-07'
        )

    @patch('app.jobs.diagnosis_procedure_claim_job.DiagnosisProcedureClaimService')
    def test_successful_job_no_data(self, mock_service_class):
        """Test successful job execution with no data found."""
        # Mock service instance
        mock_service = MagicMock()
        mock_service.process_claim_file.return_value = {
            'success': True,
            'no_data': True,
            'message': 'No paid claims found for the specified date range',
            'date_range': '2025-12-01 to 2025-12-07',
            'group_id': 'HMH8879'
        }
        mock_service_class.return_value = mock_service

        # Run job
        result = run_diagnosis_procedure_claim_job(
            date_from='2025-12-01',
            date_to='2025-12-07',
            group_id='HMH8879'
        )

        # Verify success (no data is still a successful execution)
        assert result is True

    @patch('app.jobs.diagnosis_procedure_claim_job.DiagnosisProcedureClaimService')
    def test_successful_job_with_validation_errors(self, mock_service_class):
        """Test successful job execution with validation errors."""
        # Mock service instance
        mock_service = MagicMock()
        mock_service.process_claim_file.return_value = {
            'success': True,
            'filename': '20251218DiagnosisandProcedureReport.xlsx',
            'records_processed': 318,
            'date_range': '2025-12-01 to 2025-12-07',
            's3_uploaded': True,
            'email_sent': True,
            'validation_errors': [
                {'record_index': 1, 'errors': ['Invalid date format']},
                {'record_index': 5, 'errors': ['Missing required field']},
                {'record_index': 10, 'errors': ['Invalid value']},
                {'record_index': 15, 'errors': ['Data too long']},
                {'record_index': 20, 'errors': ['Invalid format']},
                {'record_index': 25, 'errors': ['Missing data']},
            ]
        }
        mock_service_class.return_value = mock_service

        # Run job
        result = run_diagnosis_procedure_claim_job(
            date_from='2025-12-01',
            date_to='2025-12-07'
        )

        # Verify success (validation errors don't fail the job)
        assert result is True

    @patch('app.jobs.diagnosis_procedure_claim_job.DiagnosisProcedureClaimService')
    def test_job_failure(self, mock_service_class):
        """Test job failure handling."""
        # Mock service instance
        mock_service = MagicMock()
        mock_service.process_claim_file.return_value = {
            'success': False,
            'error': 'API request failed',
            'date_range': '2025-12-01 to 2025-12-07'
        }
        mock_service_class.return_value = mock_service

        # Run job
        result = run_diagnosis_procedure_claim_job(
            date_from='2025-12-01',
            date_to='2025-12-07'
        )

        # Verify failure
        assert result is False

    @patch('app.jobs.diagnosis_procedure_claim_job.DiagnosisProcedureClaimService')
    def test_job_exception_handling(self, mock_service_class):
        """Test exception handling during job execution."""
        # Mock service to raise exception
        mock_service_class.side_effect = Exception('Service initialization failed')

        # Run job
        result = run_diagnosis_procedure_claim_job(
            date_from='2025-12-01',
            date_to='2025-12-07'
        )

        # Verify failure
        assert result is False

    @patch('app.jobs.diagnosis_procedure_claim_job.DiagnosisProcedureClaimService')
    def test_job_with_default_parameters(self, mock_service_class):
        """Test job execution with default parameters (no dates provided)."""
        # Mock service instance
        mock_service = MagicMock()
        mock_service.process_claim_file.return_value = {
            'success': True,
            'filename': '20251218DiagnosisandProcedureReport.xlsx',
            'records_processed': 100,
            'date_range': 'Auto-calculated prior week',
            's3_uploaded': True,
            'email_sent': True,
            'validation_errors': []
        }
        mock_service_class.return_value = mock_service

        # Run job without date parameters
        result = run_diagnosis_procedure_claim_job()

        # Verify success
        assert result is True

        # Verify service was initialized with default group_id
        mock_service_class.assert_called_once_with(group_id='HMH8879')

        # Verify process_claim_file was called with None dates (auto-calculate)
        mock_service.process_claim_file.assert_called_once_with(
            date_from=None,
            date_to=None
        )

    @patch('app.jobs.diagnosis_procedure_claim_job.DiagnosisProcedureClaimService')
    def test_job_with_custom_group_id(self, mock_service_class):
        """Test job execution with custom group ID."""
        # Mock service instance
        mock_service = MagicMock()
        mock_service.process_claim_file.return_value = {
            'success': True,
            'filename': '20251218DiagnosisandProcedureReport.xlsx',
            'records_processed': 50,
            'date_range': '2025-12-01 to 2025-12-07',
            's3_uploaded': True,
            'email_sent': True,
            'validation_errors': []
        }
        mock_service_class.return_value = mock_service

        # Run job with custom group_id
        result = run_diagnosis_procedure_claim_job(
            date_from='2025-12-01',
            date_to='2025-12-07',
            group_id='CUSTOM123'
        )

        # Verify success
        assert result is True

        # Verify service was initialized with custom group_id
        mock_service_class.assert_called_once_with(group_id='CUSTOM123')

    @patch('app.jobs.diagnosis_procedure_claim_job.DiagnosisProcedureClaimService')
    def test_job_process_claim_file_exception(self, mock_service_class):
        """Test exception handling when process_claim_file raises exception."""
        # Mock service instance
        mock_service = MagicMock()
        mock_service.process_claim_file.side_effect = Exception('Processing failed')
        mock_service_class.return_value = mock_service

        # Run job
        result = run_diagnosis_procedure_claim_job(
            date_from='2025-12-01',
            date_to='2025-12-07'
        )

        # Verify failure
        assert result is False


class TestMainFunction:
    """Test cases for main function (CLI entry point)."""

    @patch('app.jobs.diagnosis_procedure_claim_job.run_diagnosis_procedure_claim_job')
    @patch('sys.argv', ['diagnosis_procedure_claim_job.py'])
    def test_main_with_default_arguments(self, mock_run_job):
        """Test main function with default arguments."""
        mock_run_job.return_value = True

        with pytest.raises(SystemExit) as exc_info:
            main()

        # Verify exit code 0 (success)
        assert exc_info.value.code == 0

        # Verify job was called with default parameters
        mock_run_job.assert_called_once_with(
            date_from=None,
            date_to=None,
            group_id='HMH8879'
        )

    @patch('app.jobs.diagnosis_procedure_claim_job.run_diagnosis_procedure_claim_job')
    @patch('sys.argv', [
        'diagnosis_procedure_claim_job.py',
        '--date_from', '2025-12-01',
        '--date_to', '2025-12-07'
    ])
    def test_main_with_custom_dates(self, mock_run_job):
        """Test main function with custom date range."""
        mock_run_job.return_value = True

        with pytest.raises(SystemExit) as exc_info:
            main()

        # Verify exit code 0 (success)
        assert exc_info.value.code == 0

        # Verify job was called with custom dates
        mock_run_job.assert_called_once_with(
            date_from='2025-12-01',
            date_to='2025-12-07',
            group_id='HMH8879'
        )

    @patch('app.jobs.diagnosis_procedure_claim_job.run_diagnosis_procedure_claim_job')
    @patch('sys.argv', [
        'diagnosis_procedure_claim_job.py',
        '--date_from', '2025-12-01',
        '--date_to', '2025-12-07',
        '--group_id', 'CUSTOM123'
    ])
    def test_main_with_custom_group_id(self, mock_run_job):
        """Test main function with custom group ID."""
        mock_run_job.return_value = True

        with pytest.raises(SystemExit) as exc_info:
            main()

        # Verify exit code 0 (success)
        assert exc_info.value.code == 0

        # Verify job was called with custom group_id
        mock_run_job.assert_called_once_with(
            date_from='2025-12-01',
            date_to='2025-12-07',
            group_id='CUSTOM123'
        )

    @patch('app.jobs.diagnosis_procedure_claim_job.run_diagnosis_procedure_claim_job')
    @patch('sys.argv', [
        'diagnosis_procedure_claim_job.py',
        '--date_from', '2025-12-01',
        '--date_to', '2025-12-07'
    ])
    def test_main_job_failure(self, mock_run_job):
        """Test main function when job fails."""
        mock_run_job.return_value = False

        with pytest.raises(SystemExit) as exc_info:
            main()

        # Verify exit code 1 (failure)
        assert exc_info.value.code == 1

    @patch('sys.argv', [
        'diagnosis_procedure_claim_job.py',
        '--date_from', 'invalid-date',
        '--date_to', '2025-12-07'
    ])
    def test_main_invalid_date_from_format(self):
        """Test main function with invalid date_from format."""
        with pytest.raises(SystemExit) as exc_info:
            main()

        # Verify exit code 1 (failure)
        assert exc_info.value.code == 1

    @patch('sys.argv', [
        'diagnosis_procedure_claim_job.py',
        '--date_from', '2025-12-01',
        '--date_to', 'invalid-date'
    ])
    def test_main_invalid_date_to_format(self):
        """Test main function with invalid date_to format."""
        with pytest.raises(SystemExit) as exc_info:
            main()

        # Verify exit code 1 (failure)
        assert exc_info.value.code == 1

    @patch('sys.argv', [
        'diagnosis_procedure_claim_job.py',
        '--date_from', '12/01/2025',
        '--date_to', '2025-12-07'
    ])
    def test_main_wrong_date_format(self):
        """Test main function with wrong date format (MM/DD/YYYY instead of YYYY-MM-DD)."""
        with pytest.raises(SystemExit) as exc_info:
            main()

        # Verify exit code 1 (failure)
        assert exc_info.value.code == 1

    @patch('app.jobs.diagnosis_procedure_claim_job.run_diagnosis_procedure_claim_job')
    @patch('sys.argv', [
        'diagnosis_procedure_claim_job.py',
        '--date_from', '2025-12-01'
    ])
    def test_main_with_only_date_from(self, mock_run_job):
        """Test main function with only date_from provided."""
        mock_run_job.return_value = True

        with pytest.raises(SystemExit) as exc_info:
            main()

        # Verify exit code 0 (success)
        assert exc_info.value.code == 0

        # Verify job was called with date_from and None for date_to
        mock_run_job.assert_called_once_with(
            date_from='2025-12-01',
            date_to=None,
            group_id='HMH8879'
        )

    @patch('app.jobs.diagnosis_procedure_claim_job.run_diagnosis_procedure_claim_job')
    @patch('sys.argv', [
        'diagnosis_procedure_claim_job.py',
        '--date_to', '2025-12-07'
    ])
    def test_main_with_only_date_to(self, mock_run_job):
        """Test main function with only date_to provided."""
        mock_run_job.return_value = True

        with pytest.raises(SystemExit) as exc_info:
            main()

        # Verify exit code 0 (success)
        assert exc_info.value.code == 0

        # Verify job was called with None for date_from and date_to
        mock_run_job.assert_called_once_with(
            date_from=None,
            date_to='2025-12-07',
            group_id='HMH8879'
        )

    @patch('app.jobs.diagnosis_procedure_claim_job.run_diagnosis_procedure_claim_job')
    @patch('sys.argv', [
        'diagnosis_procedure_claim_job.py',
        '--group_id', 'TEST_GROUP'
    ])
    def test_main_with_only_group_id(self, mock_run_job):
        """Test main function with only group_id provided."""
        mock_run_job.return_value = True

        with pytest.raises(SystemExit) as exc_info:
            main()

        # Verify exit code 0 (success)
        assert exc_info.value.code == 0

        # Verify job was called with custom group_id and None dates
        mock_run_job.assert_called_once_with(
            date_from=None,
            date_to=None,
            group_id='TEST_GROUP'
        )

    @patch('sys.argv', [
        'diagnosis_procedure_claim_job.py',
        '--date_from', '2025-02-30',  # Invalid date (Feb 30th doesn't exist)
        '--date_to', '2025-12-07'
    ])
    def test_main_invalid_date_value(self):
        """Test main function with invalid date value."""
        with pytest.raises(SystemExit) as exc_info:
            main()

        # Verify exit code 1 (failure)
        assert exc_info.value.code == 1

