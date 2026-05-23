"""
Test fixtures for job endpoints.

Provides common fixtures for testing job endpoints including:
- Sample job parameters
- Mock job executor
- Valid job types
"""

import pytest
from unittest.mock import Mock, patch


@pytest.fixture(scope="session")
def valid_job_types():
    """Provide list of valid job types from SQS job dispatcher."""
    from app.services.sqs_job_dispatcher import SQSJobDispatcher

    dispatcher = SQSJobDispatcher()
    return dispatcher.get_available_job_types()


@pytest.fixture
def sample_job_params():
    """Provide sample job parameters for different job types."""
    return {
        "sftp_vendor_ingestion": {
            "job_type": "sftp_vendor_ingestion",
            "parameters": {"vendor_name": "connecture"},
        },
        "mea_reveleer_export": {
            "job_type": "mea_reveleer_export",
            "parameters": {"contract_id": "H8879"},
        },
        "provider_export": {
            "job_type": "provider_export",
            "parameters": {
                "contract_id": "H8879",
                "vendor_name": "reveleer",
                "is_test": True,
            },
        },
        "sunfire_export": {
            "job_type": "sunfire_export",
            "parameters": {
                "contract_id": "H8879",
                "date_from": "2024-01-01",
                "date_to": "2024-12-31",
            },
        },
        "medxoom_export": {
            "job_type": "medxoom_export",
            "parameters": {
                "contract_id": "H8879",
                "date_from": "2024-01-01",
                "date_to": "2024-12-31",
            },
        },
        "edi_processing": {
            "job_type": "edi_processing",
            "parameters": {
                "vendor": "Reveleer",
                "edi_type": "837P",
                "api_params": {"page": 1, "limit": 100},
            },
        },
        "papa_eligibility_export": {
            "job_type": "papa_eligibility_export",
            "parameters": {
                "group_id": "HMH8879",
                "output_dir": "app/output/papa_eligibility",
            },
        },
        "cervey_eligibility_export": {
            "job_type": "cervey_eligibility_export",
            "parameters": {},
        },
        "medwatch_eligibility_export": {
            "job_type": "medwatch_eligibility_export",
            "parameters": {
                "group_id": "BVHC",
                "date_from": "2024-01-01",
                "date_to": "2024-12-31",
            },
        },
        "cigna_claims_export": {
            "job_type": "cigna_claims_export",
            "parameters": {
                "paid_date_from": "2024-06-01",
                "paid_date_to": "2024-06-30",
            },
        },
    }


@pytest.fixture
def mock_job_executor():
    """Mock job executor for unit tests."""
    with patch("app.services.sqs_job_dispatcher.SQSJobDispatcher") as mock_dispatcher:
        # Configure mock to return successful job execution
        mock_instance = Mock()
        mock_instance.dispatch_job.return_value = {
            "job_id": "test_job_123",
            "job_type": "test_job",
            "success": True,
            "start_time": "2024-01-01T00:00:00",
            "end_time": "2024-01-01T00:01:00",
            "errors": [],
            "warnings": [],
        }
        mock_instance.get_available_job_types.return_value = [
            "sftp_ingestion",
            "mea_reveleer_export",
            "edi_processing",
        ]
        mock_dispatcher.return_value = mock_instance
        yield mock_instance


@pytest.fixture
def mock_successful_job_response():
    """Mock response for successful job execution."""
    return {
        "job_id": "test_job_123",
        "job_type": "mea_reveleer_export",
        "success": True,
        "start_time": "2024-01-01T00:00:00",
        "end_time": "2024-01-01T00:01:00",
        "errors": [],
        "warnings": [],
    }


@pytest.fixture
def mock_failed_job_response():
    """Mock response for failed job execution."""
    return {
        "job_id": "test_job_456",
        "job_type": "mea_reveleer_export",
        "success": False,
        "start_time": "2024-01-01T00:00:00",
        "end_time": "2024-01-01T00:01:00",
        "errors": ["Job execution failed: Connection timeout"],
        "warnings": [],
    }
