"""
Tests for Cervey RX Claim Job.
Covers: main() success, failure, exception, date argument, environment handling.
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch

from app.jobs.cervey_rx_claim_job import main


@patch("app.jobs.cervey_rx_claim_job.CerveyRxClaimService")
def test_job_success(mock_service):
    instance = mock_service.return_value
    instance.process_accumulator_file.return_value = True

    result = main()

    assert result == 0


@patch("app.jobs.cervey_rx_claim_job.CerveyRxClaimService")
def test_job_failure(mock_service):
    instance = mock_service.return_value
    instance.process_accumulator_file.return_value = False

    result = main()

    assert result == 1


@patch("app.jobs.cervey_rx_claim_job.CerveyRxClaimService", side_effect=Exception("boom"))
def test_job_exception(mock_service):
    result = main()

    assert result == 1


@patch("app.jobs.cervey_rx_claim_job.CerveyRxClaimService")
def test_job_with_service_date(mock_service):
    instance = mock_service.return_value
    instance.process_accumulator_file.return_value = True

    result = main(service_date="2026-03-14")

    assert result == 0
    instance.process_accumulator_file.assert_called_once()
    call_kwargs = instance.process_accumulator_file.call_args
    assert call_kwargs.kwargs["api_params"] == {"service_date": "2026-03-14"}


@patch("app.jobs.cervey_rx_claim_job.CerveyRxClaimService")
def test_job_no_date_defaults_to_yesterday(mock_service):
    instance = mock_service.return_value
    instance.process_accumulator_file.return_value = True

    result = main(service_date=None)

    assert result == 0
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    call_kwargs = instance.process_accumulator_file.call_args
    assert call_kwargs.kwargs["api_params"] == {"service_date": yesterday}


@patch("app.jobs.cervey_rx_claim_job.CerveyRxClaimService")
def test_job_local_output_dir(mock_service):
    instance = mock_service.return_value
    instance.process_accumulator_file.return_value = True

    with patch.dict("os.environ", {"API_ENV": "local"}):
        result = main()

    assert result == 0
    call_kwargs = instance.process_accumulator_file.call_args
    assert "app/output/cervey_rx_claim" in call_kwargs.kwargs["output_dir"]


@patch("app.jobs.cervey_rx_claim_job.CerveyRxClaimService")
def test_job_non_local_output_dir(mock_service):
    instance = mock_service.return_value
    instance.process_accumulator_file.return_value = True

    with patch.dict("os.environ", {"API_ENV": "production"}):
        result = main()

    assert result == 0
    call_kwargs = instance.process_accumulator_file.call_args
    assert call_kwargs.kwargs["output_dir"] == "temp/cervey_rx_claim"
