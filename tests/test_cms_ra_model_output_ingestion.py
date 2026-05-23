from unittest.mock import MagicMock, patch

from app.jobs.cms_ra_model_output_ingestion import (
    _process_remote_entry,
    run_cms_ra_model_output_ingestion,
)
from app.parsers.cms_ra_model_output import ParsedCMSRAModelOutputFile


@patch("app.jobs.cms_ra_model_output_ingestion._archive_raw_file_to_s3")
def test_process_remote_entry_skips_processed_duplicate(
    mock_archive: MagicMock,
) -> None:
    sftp = MagicMock()
    sftp.open.return_value.__enter__.return_value.read.return_value = b"abc"
    cur = MagicMock()
    cur.fetchone.return_value = (9, "processed", "bucket", "cms/ra-model-output/raw/sha/sample.dat")
    conn = MagicMock()
    cfg = MagicMock(remote_path="/remote")
    s3_utils = MagicMock(bucket_name="bucket")
    result = {
        "success": False,
        "job_type": "cms_ra_model_output_ingestion",
        "files_processed": 0,
        "files_skipped": 0,
        "files_archived": 0,
        "records_inserted": 0,
        "errors": [],
        "warnings": [],
    }

    _process_remote_entry(sftp, cur, conn, cfg, s3_utils, "sample.dat", result)

    assert result["files_skipped"] == 1
    assert result["files_processed"] == 0
    assert result["files_archived"] == 0
    mock_archive.assert_not_called()


def test_process_remote_entry_counts_unreadable_file_as_skipped() -> None:
    sftp = MagicMock()
    sftp.open.side_effect = OSError("permission denied")
    cur = MagicMock()
    conn = MagicMock()
    cfg = MagicMock(remote_path="/remote")
    s3_utils = MagicMock(bucket_name="bucket")
    result = {
        "success": False,
        "job_type": "cms_ra_model_output_ingestion",
        "files_processed": 0,
        "files_skipped": 0,
        "files_archived": 0,
        "records_inserted": 0,
        "errors": [],
        "warnings": [],
    }

    _process_remote_entry(sftp, cur, conn, cfg, s3_utils, "sample.dat", result)

    assert result["files_skipped"] == 1
    assert result["files_processed"] == 0
    assert result["warnings"] == ["Skipped sample.dat: permission denied"]


@patch("app.jobs.cms_ra_model_output_ingestion._archive_raw_file_to_s3")
@patch("app.jobs.cms_ra_model_output_ingestion._maybe_delete_remote_file")
@patch("app.jobs.cms_ra_model_output_ingestion._bulk_insert_detail_records", return_value=2)
@patch("app.jobs.cms_ra_model_output_ingestion.parse_model_output_lines")
def test_process_remote_entry_success(
    mock_parse_model_output_lines: MagicMock,
    mock_bulk_insert_detail_records: MagicMock,
    mock_delete_remote_file: MagicMock,
    mock_archive: MagicMock,
) -> None:
    sftp = MagicMock()
    sftp.open.return_value.__enter__.return_value.read.return_value = b"sample"
    cur = MagicMock()
    cur.fetchone.side_effect = [None, (123,)]
    conn = MagicMock()
    cfg = MagicMock(remote_path="/remote")
    s3_utils = MagicMock(bucket_name="test-bucket")
    result = {
        "success": False,
        "job_type": "cms_ra_model_output_ingestion",
        "files_processed": 0,
        "files_skipped": 0,
        "files_archived": 0,
        "records_inserted": 0,
        "errors": [],
        "warnings": [],
    }

    mock_parse_model_output_lines.return_value = ParsedCMSRAModelOutputFile(
        header={
            "contract_number": "H1234",
            "run_date": None,
            "payment_year_month": "202501",
        },
        trailer={"total_record_count": 4},
        details=[
            {
                "record_type": "J",
                "model_version": "V24",
                "is_pace": False,
                "is_esrd": False,
                "mbi": "1EG4TE5MK73",
                "beneficiary_last_name": "SMITH",
                "beneficiary_first_name": "JOHN",
                "beneficiary_initial": "Q",
                "date_of_birth": None,
                "sex_code": "1",
                "payment_year": 2025,
                "payment_month": 1,
                "parsed_payload_json": {"hcc_001": True},
                "raw_line": "J" + ("0" * 199),
            },
            {
                "record_type": "K",
                "model_version": "V22",
                "is_pace": True,
                "is_esrd": False,
                "mbi": "1EG4TE5MK74",
                "beneficiary_last_name": "DOE",
                "beneficiary_first_name": "JANE",
                "beneficiary_initial": "R",
                "date_of_birth": None,
                "sex_code": "2",
                "payment_year": 2025,
                "payment_month": 1,
                "parsed_payload_json": {"hcc_085": True},
                "raw_line": "K" + ("0" * 199),
            },
        ],
        line_count=4,
    )

    _process_remote_entry(sftp, cur, conn, cfg, s3_utils, "sample.dat", result)

    assert result["files_processed"] == 1
    assert result["files_archived"] == 1
    assert result["records_inserted"] == 2
    assert result["errors"] == []
    assert conn.commit.call_count >= 2
    mock_archive.assert_called_once()
    mock_bulk_insert_detail_records.assert_called_once()
    mock_delete_remote_file.assert_called_once()


@patch("app.jobs.cms_ra_model_output_ingestion._archive_raw_file_to_s3")
def test_process_remote_entry_archives_processed_duplicate_missing_s3_reference(
    mock_archive: MagicMock,
) -> None:
    sftp = MagicMock()
    sftp.open.return_value.__enter__.return_value.read.return_value = b"abc"
    cur = MagicMock()
    cur.fetchone.return_value = (9, "processed", None, None)
    conn = MagicMock()
    cfg = MagicMock(remote_path="/remote")
    s3_utils = MagicMock(bucket_name="test-bucket")
    result = {
        "success": False,
        "job_type": "cms_ra_model_output_ingestion",
        "files_processed": 0,
        "files_skipped": 0,
        "files_archived": 0,
        "records_inserted": 0,
        "errors": [],
        "warnings": [],
    }

    _process_remote_entry(sftp, cur, conn, cfg, s3_utils, "sample.dat", result)

    assert result["files_skipped"] == 1
    assert result["files_archived"] == 1
    assert result["files_processed"] == 0
    mock_archive.assert_called_once()
    assert conn.commit.call_count == 1


@patch("app.jobs.cms_ra_model_output_ingestion.get_cms_ra_model_output_config", return_value=None)
def test_run_ingestion_missing_config(mock_get_config: MagicMock) -> None:
    result = run_cms_ra_model_output_ingestion()
    assert result["success"] is False
    assert "configuration" in result["errors"][0].lower()
