from unittest.mock import patch
from app.jobs.cervey_accumulator_job import main


@patch("app.jobs.cervey_accumulator_job.CerveyAccumulatorService")
def test_job_success(mock_service):
    instance = mock_service.return_value
    instance.process_accumulator_file.return_value = True

    result = main()

    assert result == 0


@patch("app.jobs.cervey_accumulator_job.CerveyAccumulatorService")
def test_job_failure(mock_service):
    instance = mock_service.return_value
    instance.process_accumulator_file.return_value = False

    result = main()

    assert result == 1


@patch("app.jobs.cervey_accumulator_job.CerveyAccumulatorService", side_effect=Exception("boom"))
def test_job_exception(mock_service):
    result = main()
    assert result == 1
