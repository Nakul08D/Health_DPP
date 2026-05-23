"""
Tests for job executor service.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from app.services.job_executor import JobExecutor, JobStatus, execute_job


@pytest.fixture
def mock_dispatcher():
    """Mock SQSJobDispatcher for testing."""
    with patch("app.services.job_executor.SQSJobDispatcher") as mock:
        dispatcher_instance = MagicMock()
        dispatcher_instance.get_available_job_types.return_value = [
            "sftp_ingestion",
            "mea_reveleer_export",
            "papa_eligibility_export",
            "edi_processing",
        ]
        dispatcher_instance.dispatch_job.return_value = {
            "job_id": "test-job-123",
            "job_type": "sftp_ingestion",
            "success": True,
            "start_time": "2024-01-01T10:00:00",
            "end_time": "2024-01-01T10:05:00",
            "errors": [],
            "warnings": [],
        }
        mock.return_value = dispatcher_instance
        yield dispatcher_instance


class TestJobExecutor:
    """Test suite for JobExecutor class."""

    def test_executor_initialization(self, mock_dispatcher):
        """Test executor initializes with dispatcher and empty job store."""
        executor = JobExecutor()

        assert executor.dispatcher is not None
        assert executor.job_store == {}
        assert isinstance(executor.job_store, dict)

    def test_execute_job_success(self, mock_dispatcher):
        """Test successful job execution."""
        executor = JobExecutor()

        result = executor.execute_job("sftp_ingestion", {"vendor": "test"})

        assert result["success"] is True
        assert result["job_type"] == "sftp_ingestion"
        assert result["status"] == JobStatus.COMPLETED.value
        assert "job_id" in result

        # Verify dispatcher was called
        mock_dispatcher.dispatch_job.assert_called_once()
        call_args = mock_dispatcher.dispatch_job.call_args[0][0]
        assert call_args["job_type"] == "sftp_ingestion"
        assert call_args["parameters"] == {"vendor": "test"}

    def test_execute_job_invalid_type(self, mock_dispatcher):
        """Test job execution with invalid job type."""
        executor = JobExecutor()

        result = executor.execute_job("invalid_job_type", {})

        assert result["success"] is False
        assert result["status"] == JobStatus.FAILED.value
        assert len(result["errors"]) > 0
        assert "Unknown job type" in result["errors"][0]

        # Verify dispatcher was NOT called
        mock_dispatcher.dispatch_job.assert_not_called()

    def test_execute_job_failure(self, mock_dispatcher):
        """Test job execution that fails."""
        mock_dispatcher.dispatch_job.return_value = {
            "job_id": "test-job-456",
            "job_type": "papa_eligibility_export",
            "success": False,
            "start_time": "2024-01-01T10:00:00",
            "end_time": "2024-01-01T10:05:00",
            "errors": ["Export failed: Connection timeout"],
            "warnings": [],
        }

        executor = JobExecutor()
        result = executor.execute_job("papa_eligibility_export", {})

        assert result["success"] is False
        assert result["status"] == JobStatus.FAILED.value
        assert len(result["errors"]) > 0
        assert "Export failed: Connection timeout" in result["errors"]

    def test_execute_job_exception_handling(self, mock_dispatcher):
        """Test job execution handles exceptions gracefully."""
        mock_dispatcher.dispatch_job.side_effect = Exception("Unexpected error")

        executor = JobExecutor()
        result = executor.execute_job("edi_processing", {"vendor": "test"})

        assert result["success"] is False
        assert result["status"] == JobStatus.FAILED.value
        assert len(result["errors"]) > 0
        assert "Unexpected error" in result["errors"][0]

    def test_job_status_tracking(self, mock_dispatcher):
        """Test job status is properly tracked throughout execution."""
        executor = JobExecutor()

        result = executor.execute_job("mea_reveleer_export", {})
        job_id = result["job_id"]

        # Get job status
        job_status = executor.get_job_status(job_id)

        assert job_status is not None
        assert job_status["job_id"] == job_id
        assert job_status["status"] == JobStatus.COMPLETED.value
        assert job_status["start_time"] is not None
        assert job_status["end_time"] is not None
        assert job_status["result"] is not None

    def test_get_all_jobs(self, mock_dispatcher):
        """Test retrieving all tracked jobs."""
        executor = JobExecutor()

        # Execute multiple jobs
        executor.execute_job("sftp_ingestion", {})
        executor.execute_job("papa_eligibility_export", {})
        executor.execute_job("mea_reveleer_export", {})

        all_jobs = executor.get_all_jobs()

        assert len(all_jobs) == 3
        assert all(isinstance(job_id, str) for job_id in all_jobs.keys())
        assert all("status" in job_info for job_info in all_jobs.values())
        assert all("start_time" in job_info for job_info in all_jobs.values())

    def test_execute_job_convenience_function(self, mock_dispatcher):
        """Test convenience execute_job function."""
        result = execute_job("sftp_ingestion", {"vendor": "test"})

        assert result["success"] is True
        assert result["job_type"] == "sftp_ingestion"
        assert result["status"] == JobStatus.COMPLETED.value
        assert "job_id" in result
