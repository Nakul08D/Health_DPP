import pytest
from unittest.mock import patch, MagicMock

from app.jobs.scheduler import run_scripius_edi_export, run_cigna_edi_834_export


@patch("app.jobs.scheduler.EDIProcessor")
def test_run_scripius_edi_export_success(mock_edi_processor, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "test-bucket")

    mock_processor_instance = MagicMock()
    mock_processor_instance.generate_and_upload.return_value = [
        "file1.edi",
        "file2.edi",
    ]
    mock_edi_processor.return_value = mock_processor_instance

    result = run_scripius_edi_export()

    assert result is True
    mock_edi_processor.assert_called_once_with(
        s3_bucket="test-bucket",
        max_workers=8,
        batch_size=3000,
        single_transaction_set=True,
    )
    mock_processor_instance.generate_and_upload.assert_called_once_with(
        "Scripius", "834"
    )


@patch("app.jobs.scheduler.EDIProcessor")
def test_run_scripius_edi_export_failure(mock_edi_processor, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "test-bucket")

    mock_processor_instance = MagicMock()
    mock_processor_instance.generate_and_upload.side_effect = Exception(
        "EDI generation failed"
    )
    mock_edi_processor.return_value = mock_processor_instance

    result = run_scripius_edi_export()

    assert result is False


@patch("app.jobs.scheduler.EDIProcessor")
def test_run_cigna_edi_834_export_success(mock_edi_processor, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "test-bucket")

    mock_processor_instance = MagicMock()
    mock_processor_instance.generate_and_upload.return_value = [
        "file1.txt",
        "file2.txt",
    ]
    mock_edi_processor.return_value = mock_processor_instance

    result = run_cigna_edi_834_export()

    assert result is True
    mock_edi_processor.assert_called_once_with(
        s3_bucket="test-bucket",
        max_workers=8,
        batch_size=3000,
        single_transaction_set=True,
    )
    mock_processor_instance.generate_and_upload.assert_called_once_with("Cigna", "834")


@patch("app.jobs.scheduler.EDIProcessor")
def test_run_cigna_edi_834_export_failure(mock_edi_processor, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "test-bucket")

    mock_processor_instance = MagicMock()
    mock_processor_instance.generate_and_upload.side_effect = Exception(
        "EDI generation failed"
    )
    mock_edi_processor.return_value = mock_processor_instance

    result = run_cigna_edi_834_export()

    assert result is False
