"""Ingest inbound CMS Part C Risk Adjustment Model Output files from Reveleer SFTP.

The raw inbound file is archived to S3 before the parse is treated as successful so
the tracked database row can always reference the original source artifact.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import psycopg2
from psycopg2.extras import Json, execute_values

from app.constants import API_ENV, ENV_S3_BUCKET, SECRET_NAME
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.jobs.sftp_ingestion import (
    VendorConfig,
    get_sftp_client_for_vendor,
    should_delete_remote_for_vendor,
)
from app.parsers.cms_ra_model_output import (
    CMSRAModelOutputParseError,
    EXPECTED_RECORD_LENGTH,
    ParsedCMSRAModelOutputFile,
    parse_model_output_lines,
)
from app.utils.logging_utils import setup_logging
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.s3util import S3Utils


logger = setup_logging()

CMS_RA_MODEL_OUTPUT_VENDOR = "reveleer"
CMS_RA_MODEL_OUTPUT_REMOTE_DIR_KEY = "CMS_RA_MODEL_OUTPUT"
CMS_RA_MODEL_OUTPUT_S3_PREFIX = "cms/ra-model-output/raw"


@dataclass
class CMSRAModelOutputConfig(VendorConfig):
    """Typed config for CMS RA model output SFTP ingestion."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _get_db_url() -> str:
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise RuntimeError("DATABASE_URL is required for CMS RA model output ingestion")
    return db_url


def _get_s3_bucket() -> str:
    bucket = os.getenv(ENV_S3_BUCKET, "").strip()
    if not bucket:
        raise RuntimeError("S3_BUCKET is required for CMS RA model output ingestion")
    return bucket


def get_cms_ra_model_output_config() -> CMSRAModelOutputConfig | None:
    """Build the Reveleer SFTP config for the CMS RA model output directory."""

    try:
        vendor_config = get_vendor_sftp_config(CMS_RA_MODEL_OUTPUT_VENDOR)
        if not vendor_config:
            logger.error("[CMS_RA_MODEL_OUTPUT] Vendor config not found for reveleer")
            return None

        secret_name = vendor_config.get("secret_name") or SECRET_NAME
        secrets_manager = SecretsManagerUtils()
        secret_data = secrets_manager.get_secret(secret_name)

        if not secret_data or (isinstance(secret_data, dict) and secret_data.get("error")):
            logger.error("[CMS_RA_MODEL_OUTPUT] Failed to load Reveleer SFTP secrets")
            return None

        secret_keys = vendor_config.get("secret_keys", {})
        host = secret_data.get(secret_keys.get("host"))
        user = secret_data.get(secret_keys.get("username"))

        sftp_settings = vendor_config.get("sftp_settings", {})
        cms_settings = sftp_settings.get(CMS_RA_MODEL_OUTPUT_REMOTE_DIR_KEY, {})
        port = int(sftp_settings.get("port", 22))
        environment = os.getenv(API_ENV, "development").lower()
        is_prod = environment in {"production", "prod"}
        remote_path = (
            cms_settings.get("remote_directory_prod")
            if is_prod
            else cms_settings.get("remote_directory")
        )
        delete_remote_after_success = cms_settings.get("delete_remote_after_success")

        if not all([host, user, remote_path]):
            logger.warning(
                "[CMS_RA_MODEL_OUTPUT] Incomplete config: host=%s user=%s remote_path=%s",
                bool(host),
                bool(user),
                bool(remote_path),
            )
            return None

        return CMSRAModelOutputConfig(
            name="cms_ra_model_output",
            host=host,
            port=port,
            user=user,
            remote_path=remote_path.rstrip("/"),
            secret_name=secret_name,
            delete_remote_after_success=delete_remote_after_success,
        )
    except Exception as exc:
        logger.error("[CMS_RA_MODEL_OUTPUT] Failed to build config: %s", exc, exc_info=True)
        return None


def _download_remote_file_bytes(sftp: Any, remote_path: str) -> bytes:
    with sftp.open(remote_path, "rb") as remote_file:
        return remote_file.read()


def _compute_sha256(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()


def _split_fixed_width_lines(file_bytes: bytes) -> list[str]:
    try:
        text = file_bytes.decode("ascii")
    except UnicodeDecodeError as exc:
        raise CMSRAModelOutputParseError("File is not valid ASCII text") from exc

    lines = text.splitlines()
    if not lines:
        raise CMSRAModelOutputParseError("File is empty")
    return lines


def _get_existing_file_by_sha(cur: Any, raw_sha256: str) -> dict | None:
    cur.execute(
        """
        SELECT id, status, s3_bucket, s3_key
        FROM cms_ra_model_output_files
        WHERE raw_sha256 = %s
        ORDER BY id DESC
        LIMIT 1
        """,
        (raw_sha256,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return {"id": row[0], "status": row[1], "s3_bucket": row[2], "s3_key": row[3]}


def _insert_processing_file_row(
    cur: Any,
    source_filename: str,
    raw_sha256: str,
    s3_bucket: str,
    s3_key: str,
    downloaded_at: datetime,
) -> int:
    cur.execute(
        """
        INSERT INTO cms_ra_model_output_files
        (
            source_filename,
            raw_sha256,
            s3_bucket,
            s3_key,
            record_length,
            status,
            downloaded_at,
            created_at,
            updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            source_filename,
            raw_sha256,
            s3_bucket,
            s3_key,
            EXPECTED_RECORD_LENGTH,
            "processing",
            downloaded_at,
            downloaded_at,
            downloaded_at,
        ),
    )
    return int(cur.fetchone()[0])


def _update_file_archive_location(
    cur: Any,
    file_id: int,
    s3_bucket: str,
    s3_key: str,
    updated_at: datetime,
) -> None:
    cur.execute(
        """
        UPDATE cms_ra_model_output_files
        SET s3_bucket = %s,
            s3_key = %s,
            updated_at = %s
        WHERE id = %s
        """,
        (s3_bucket, s3_key, updated_at, file_id),
    )


def _mark_file_processed(
    cur: Any,
    file_id: int,
    parsed_file: ParsedCMSRAModelOutputFile,
    processed_at: datetime,
) -> None:
    header = parsed_file.header
    trailer = parsed_file.trailer
    cur.execute(
        """
        UPDATE cms_ra_model_output_files
        SET contract_number = %s,
            run_date = %s,
            payment_year_month = %s,
            total_record_count_from_trailer = %s,
            status = %s,
            processed_at = %s,
            updated_at = %s
        WHERE id = %s
        """,
        (
            header.get("contract_number"),
            header.get("run_date"),
            header.get("payment_year_month"),
            trailer.get("total_record_count"),
            "processed",
            processed_at,
            processed_at,
            file_id,
        ),
    )


def _mark_file_failed(cur: Any, file_id: int, failed_at: datetime) -> None:
    cur.execute(
        """
        UPDATE cms_ra_model_output_files
        SET status = %s,
            updated_at = %s
        WHERE id = %s
        """,
        ("failed", failed_at, file_id),
    )


def _prepare_detail_records(
    file_id: int,
    parsed_file: ParsedCMSRAModelOutputFile,
) -> list[tuple]:
    records: list[tuple] = []
    for detail in parsed_file.details:
        records.append(
            (
                file_id,
                detail["record_type"],
                detail["model_version"],
                detail["is_pace"],
                detail["is_esrd"],
                detail["mbi"],
                detail["beneficiary_last_name"],
                detail["beneficiary_first_name"],
                detail["beneficiary_initial"],
                detail["date_of_birth"],
                detail["sex_code"],
                detail["payment_year"],
                detail["payment_month"],
                Json(detail["parsed_payload_json"]),
                detail["raw_line"],
                _utcnow(),
                _utcnow(),
            )
        )
    return records


def _bulk_insert_detail_records(cur: Any, detail_records: list[tuple]) -> int:
    if not detail_records:
        return 0

    execute_values(
        cur,
        """
        INSERT INTO cms_ra_model_output_details
        (
            file_id,
            record_type,
            model_version,
            is_pace,
            is_esrd,
            mbi,
            beneficiary_last_name,
            beneficiary_first_name,
            beneficiary_initial,
            date_of_birth,
            sex_code,
            payment_year,
            payment_month,
            parsed_payload_json,
            raw_line,
            created_at,
            updated_at
        )
        VALUES %s
        """,
        detail_records,
    )
    return len(detail_records)


def _build_s3_key(source_filename: str, raw_sha256: str) -> str:
    """Build a deterministic S3 key for the archived raw inbound file."""

    return f"{CMS_RA_MODEL_OUTPUT_S3_PREFIX}/{raw_sha256}/{source_filename}"


def _archive_raw_file_to_s3(
    s3_utils: S3Utils,
    s3_key: str,
    file_bytes: bytes,
) -> None:
    """Upload the raw inbound CMS file to S3 for long-term reference."""

    result = s3_utils.put_object(s3_key, file_bytes)
    if result.get("error"):
        raise RuntimeError(f"Failed to archive raw file to s3://{s3_utils.bucket_name}/{s3_key}: {result['error']}")


def _maybe_delete_remote_file(sftp: Any, remote_path: str, cfg: CMSRAModelOutputConfig) -> None:
    if not should_delete_remote_for_vendor(cfg):
        return
    sftp.remove(remote_path)
    logger.info("[CMS_RA_MODEL_OUTPUT] Deleted remote file %s", remote_path)


def _process_remote_entry(
    sftp: Any,
    cur: Any,
    conn: Any,
    cfg: CMSRAModelOutputConfig,
    s3_utils: S3Utils,
    entry: str,
    result: dict,
) -> None:
    remote_path = f"{cfg.remote_path}/{entry}"
    downloaded_at = _utcnow()
    file_id: int | None = None

    try:
        file_bytes = _download_remote_file_bytes(sftp, remote_path)
    except OSError as exc:
        logger.warning("[CMS_RA_MODEL_OUTPUT] Skipping %s: %s", entry, exc)
        result["warnings"].append(f"Skipped {entry}: {exc}")
        result["files_skipped"] += 1
        return

    raw_sha256 = _compute_sha256(file_bytes)
    existing = _get_existing_file_by_sha(cur, raw_sha256)
    if existing and existing["status"] == "processed" and existing.get("s3_key"):
        logger.info(
            "[CMS_RA_MODEL_OUTPUT] Skipping duplicate processed file %s (sha=%s)",
            entry,
            raw_sha256,
        )
        result["files_skipped"] += 1
        return

    try:
        # Archive the raw inbound artifact before marking the file as processed
        # so we always retain a source-of-truth copy alongside parsed rows.
        s3_key = _build_s3_key(entry, raw_sha256)
        _archive_raw_file_to_s3(s3_utils, s3_key, file_bytes)
        result["files_archived"] += 1

        if existing and existing["status"] == "processed":
            _update_file_archive_location(
                cur,
                existing["id"],
                s3_utils.bucket_name,
                s3_key,
                _utcnow(),
            )
            conn.commit()
            logger.info(
                "[CMS_RA_MODEL_OUTPUT] Archived previously processed duplicate %s to s3://%s/%s",
                entry,
                s3_utils.bucket_name,
                s3_key,
            )
            result["files_skipped"] += 1
            return

        file_id = _insert_processing_file_row(
            cur,
            entry,
            raw_sha256,
            s3_utils.bucket_name,
            s3_key,
            downloaded_at,
        )
        conn.commit()

        parsed_file = parse_model_output_lines(_split_fixed_width_lines(file_bytes))
        detail_records = _prepare_detail_records(file_id, parsed_file)
        inserted_count = _bulk_insert_detail_records(cur, detail_records)
        _mark_file_processed(cur, file_id, parsed_file, _utcnow())
        conn.commit()

        result["files_processed"] += 1
        result["records_inserted"] += inserted_count
        logger.info(
            "[CMS_RA_MODEL_OUTPUT] Processed %s: %s detail rows",
            entry,
            inserted_count,
        )
        _maybe_delete_remote_file(sftp, remote_path, cfg)
    except Exception as exc:
        conn.rollback()
        if file_id is not None:
            _mark_file_failed(cur, file_id, _utcnow())
            conn.commit()
        logger.error("[CMS_RA_MODEL_OUTPUT] Failed processing %s: %s", entry, exc, exc_info=True)
        result["errors"].append(f"{entry}: {exc}")


def process_cms_ra_model_output_files(cfg: CMSRAModelOutputConfig) -> dict:
    """Process all files in the configured CMS RA model output directory."""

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

    ssh = get_sftp_client_for_vendor(cfg)
    sftp = None
    conn = None
    cur = None
    s3_utils = S3Utils(_get_s3_bucket())

    try:
        sftp = ssh.open_sftp()
        entries = sorted(sftp.listdir(cfg.remote_path))
        logger.info(
            "[CMS_RA_MODEL_OUTPUT] Found %s entries in %s",
            len(entries),
            cfg.remote_path,
        )

        conn = psycopg2.connect(_get_db_url())
        cur = conn.cursor()

        for entry in entries:
            _process_remote_entry(sftp, cur, conn, cfg, s3_utils, entry, result)

        result["success"] = not result["errors"]
        return result
    finally:
        if cur is not None:
            cur.close()
        if conn is not None:
            conn.close()
        if sftp is not None:
            sftp.close()
        ssh.close()


def run_cms_ra_model_output_ingestion() -> dict:
    """Entry point used by schedulers and the SQS dispatcher."""

    try:
        cfg = get_cms_ra_model_output_config()
        if cfg is None:
            return {
                "success": False,
                "job_type": "cms_ra_model_output_ingestion",
                "errors": ["CMS RA model output configuration is missing or incomplete"],
            }
        return process_cms_ra_model_output_files(cfg)
    except Exception as exc:
        logger.error("[CMS_RA_MODEL_OUTPUT] Unexpected failure: %s", exc, exc_info=True)
        return {
            "success": False,
            "job_type": "cms_ra_model_output_ingestion",
            "errors": [str(exc)],
        }
