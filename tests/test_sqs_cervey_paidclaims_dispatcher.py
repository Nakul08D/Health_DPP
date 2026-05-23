"""
Tests for Cervey Paid Claims SFTP ingestion job in SQS dispatcher.
"""
import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime

from app.services.sqs_job_dispatcher import SQSJobDispatcher


class TestSQSCerveyPaidClaimsDispatcher:
    """Test cases for Cervey Paid Claims job in SQS dispatcher."""

    @patch('app.services.sqs_job_dispatcher.run_cervey_paidclaims_ingestion')
    def test_dispatch_cervey_paidclaims_ingestion_success(self, mock_run_ingestion):
        """Test successful dispatch of Cervey Paid Claims ingestion job."""
        # Setup
        mock_run_ingestion.return_value = {
            "statusCode": 200,
            "body": "Transferred 5 files successfully"
        }

        dispatcher = SQSJobDispatcher()
        message_body = {
            "job_type": "cervey_paidclaims_ingestion",
            "job_id": "test_job_123"
        }

        # Execute
        result = dispatcher.dispatch_job(message_body)

        # Verify
        assert result["success"] is True
        assert result["job_type"] == "cervey_paidclaims_ingestion"
        assert result["job_id"] == "test_job_123"
        mock_run_ingestion.assert_called_once()

    @patch('app.services.sqs_job_dispatcher.run_cervey_paidclaims_ingestion')
    def test_dispatch_cervey_paidclaims_ingestion_failure(self, mock_run_ingestion):
        """Test dispatch of Cervey Paid Claims ingestion job with failure."""
        # Setup
        mock_run_ingestion.return_value = {
            "statusCode": 500,
            "body": "Transfer failed: Connection timeout"
        }

        dispatcher = SQSJobDispatcher()
        message_body = {
            "job_type": "cervey_paidclaims_ingestion",
            "job_id": "test_job_456"
        }

        # Execute
        result = dispatcher.dispatch_job(message_body)

        # Verify
        assert result["success"] is False
        assert result["job_type"] == "cervey_paidclaims_ingestion"
        assert result["job_id"] == "test_job_456"
        mock_run_ingestion.assert_called_once()

    @patch('app.services.sqs_job_dispatcher.run_cervey_paidclaims_ingestion')
    def test_dispatch_cervey_paidclaims_ingestion_exception(self, mock_run_ingestion):
        """Test dispatch of Cervey Paid Claims ingestion job with exception."""
        # Setup
        mock_run_ingestion.side_effect = Exception("Unexpected error")

        dispatcher = SQSJobDispatcher()
        message_body = {
            "job_type": "cervey_paidclaims_ingestion",
            "job_id": "test_job_789"
        }

        # Execute
        result = dispatcher.dispatch_job(message_body)

        # Verify
        assert result["success"] is False
        assert "Unexpected error" in str(result.get("errors", []))
        mock_run_ingestion.assert_called_once()

    def test_cervey_paidclaims_ingestion_in_job_registry(self):
        """Test that cervey_paidclaims_ingestion is registered in job registry."""
        # Setup
        dispatcher = SQSJobDispatcher()

        # Verify
        assert "cervey_paidclaims_ingestion" in dispatcher.job_registry
        assert callable(dispatcher.job_registry["cervey_paidclaims_ingestion"])

    @patch('app.services.sqs_job_dispatcher.run_cervey_paidclaims_ingestion')
    def test_dispatch_cervey_paidclaims_ingestion_auto_job_id(self, mock_run_ingestion):
        """Test dispatch generates job_id automatically if not provided."""
        # Setup
        mock_run_ingestion.return_value = {
            "statusCode": 200,
            "body": "Transferred 5 files successfully"
        }

        dispatcher = SQSJobDispatcher()
        message_body = {
            "job_type": "cervey_paidclaims_ingestion"
            # No job_id provided
        }

        # Execute
        result = dispatcher.dispatch_job(message_body)

        # Verify
        assert result["success"] is True
        assert result["job_type"] == "cervey_paidclaims_ingestion"
        assert "job_id" in result
        assert result["job_id"].startswith("cervey_paidclaims_ingestion_")
        mock_run_ingestion.assert_called_once()

    @patch('app.services.sqs_job_dispatcher.run_cervey_paidclaims_ingestion')
    def test_dispatch_cervey_paidclaims_ingestion_includes_timestamps(self, mock_run_ingestion):
        """Test dispatch includes start_time and end_time in result."""
        # Setup
        mock_run_ingestion.return_value = {
            "statusCode": 200,
            "body": "Transferred 5 files successfully"
        }

        dispatcher = SQSJobDispatcher()
        message_body = {
            "job_type": "cervey_paidclaims_ingestion",
            "job_id": "test_job_timestamp"
        }

        # Execute
        result = dispatcher.dispatch_job(message_body)

        # Verify
        assert "start_time" in result
        assert "end_time" in result
        # Verify timestamps are valid ISO format
        datetime.fromisoformat(result["start_time"])
        datetime.fromisoformat(result["end_time"])
        mock_run_ingestion.assert_called_once()

