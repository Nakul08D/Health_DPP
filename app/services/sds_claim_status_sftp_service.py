"""
SDS Claim Status SFTP Delivery Service.

This service delivers CoreAPI-generated SDS Claim Status .csv files from S3
to the Smart Data Solutions (SDS) SFTP server. It is the second leg of the
SDS 276/277 claim status pipeline:

    CoreAPI -> S3 (<prefix>/*.csv) -> this service -> SDS SFTP

Per SDS's requirements, files are ZIP-compressed before upload. Delivered
files are moved to a `processed/` prefix in S3 so they are not re-delivered.

Environment behavior mirrors the other SDS jobs:
- local:        validate + zip locally using files already present in S3.  SFTP
                upload and the `processed/` move are skipped.  Requires
                ``S3_BUCKET`` to be set (the pipeline rehearses end-to-end
                against the real bucket layout).
- development:  deliver via SFTP using the dev credentials, move to processed
- production:   deliver via SFTP using the prod credentials, move to processed
"""

import csv
import os
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

from botocore.exceptions import BotoCoreError, ClientError

from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import (
    API_ENV,
    ENV_S3_BUCKET,
    SDS_CLAIM_STATUS_EXPECTED_COLUMNS,
    SDS_CLAIM_STATUS_MAX_UPLOAD_RETRIES,
    SDS_CLAIM_STATUS_PROCESSED_PREFIX,
    SDS_CLAIM_STATUS_RETRY_BACKOFFS_SECONDS,
    SDS_CLAIM_STATUS_S3_PREFIX,
)
from app.utils.logging_utils import get_logger
from app.utils.s3util import S3Utils
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.sftp_util import SFTPError, create_sftp_client_from_vendor_config

logger = get_logger(__name__)

VENDOR_KEY = "sds-claim-status"


class SDSClaimStatusValidationError(Exception):
    """Raised when a .csv file fails the pre-upload sanity check."""


class SDSClaimStatusSFTPService:
    """Delivers SDS claim status files from S3 to SDS SFTP."""

    def __init__(
        self,
        s3_bucket: Optional[str] = None,
        s3_prefix: str = SDS_CLAIM_STATUS_S3_PREFIX,
        processed_prefix: str = SDS_CLAIM_STATUS_PROCESSED_PREFIX,
        compress_zip: bool = True,
        sleep_fn=time.sleep,
    ):
        self.api_env = os.getenv(API_ENV, "production").lower()
        self.s3_bucket = s3_bucket or os.getenv(ENV_S3_BUCKET)
        self.s3_prefix = s3_prefix if s3_prefix.endswith("/") else f"{s3_prefix}/"
        self.processed_prefix = (
            processed_prefix
            if processed_prefix.endswith("/")
            else f"{processed_prefix}/"
        )
        self.compress_zip = compress_zip
        self._sleep = sleep_fn

        if not self.s3_bucket:
            raise ValueError(
                f"{ENV_S3_BUCKET} environment variable is required for "
                "SDSClaimStatusSFTPService"
            )

        self.s3_util = S3Utils(bucket_name=self.s3_bucket)
        self.secrets_manager = SecretsManagerUtils()

        logger.info(
            "SDSClaimStatusSFTPService initialized "
            f"(env={self.api_env}, bucket={self.s3_bucket}, prefix={self.s3_prefix})"
        )

    # ---------- S3 operations -------------------------------------------------

    def get_pending_files(self) -> List[str]:
        """List .csv files in S3 under the claim-status prefix that are not yet processed."""
        try:
            paginator = self.s3_util.s3_client.get_paginator("list_objects_v2")
            pending: List[str] = []
            for page in paginator.paginate(
                Bucket=self.s3_bucket, Prefix=self.s3_prefix
            ):
                for obj in page.get("Contents", []) or []:
                    key = obj["Key"]
                    if key.startswith(self.processed_prefix):
                        continue
                    if not key.lower().endswith(".csv"):
                        continue
                    pending.append(key)
            logger.info(
                f"Found {len(pending)} pending SDS claim status file(s) in s3://{self.s3_bucket}/{self.s3_prefix}"
            )
            return pending
        except (BotoCoreError, ClientError) as e:
            logger.error(f"Failed to list pending SDS claim status files: {e}")
            raise

    def download_from_s3(self, key: str, local_path: str) -> str:
        """Download a .csv file from S3 to local filesystem."""
        logger.info(f"Downloading s3://{self.s3_bucket}/{key} -> {local_path}")
        self.s3_util.s3_client.download_file(self.s3_bucket, key, local_path)
        return local_path

    def mark_as_processed(self, key: str) -> str:
        """Move the S3 object to the processed/ prefix."""
        filename = key.rsplit("/", 1)[-1]
        new_key = f"{self.processed_prefix}{filename}"
        logger.info(
            f"Marking processed: s3://{self.s3_bucket}/{key} -> s3://{self.s3_bucket}/{new_key}"
        )
        self.s3_util.s3_client.copy_object(
            Bucket=self.s3_bucket,
            CopySource={"Bucket": self.s3_bucket, "Key": key},
            Key=new_key,
        )
        self.s3_util.s3_client.delete_object(Bucket=self.s3_bucket, Key=key)
        return new_key

    # ---------- Validation & packaging ---------------------------------------

    def validate_file(self, local_path: str) -> None:
        """Sanity-check a .csv file before upload.

        Raises SDSClaimStatusValidationError on any failure.
        """
        path = Path(local_path)
        if not path.exists():
            raise SDSClaimStatusValidationError(f"File does not exist: {local_path}")

        if path.stat().st_size == 0:
            raise SDSClaimStatusValidationError(f"File is empty: {local_path}")

        line_count = 0
        with open(path, "r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            for columns in reader:
                if not columns:
                    continue
                line_count += 1
                if len(columns) != SDS_CLAIM_STATUS_EXPECTED_COLUMNS:
                    raise SDSClaimStatusValidationError(
                        f"Line {line_count} has {len(columns)} columns, "
                        f"expected {SDS_CLAIM_STATUS_EXPECTED_COLUMNS}: {local_path}"
                    )

        if line_count < 2:
            raise SDSClaimStatusValidationError(
                f"File must contain a header and at least one data row "
                f"(got {line_count} lines): {local_path}"
            )

        logger.info(f"Validated {local_path} ({line_count} lines)")

    def compress_to_zip(
        self, input_path: str, output_path: Optional[str] = None
    ) -> str:
        """ZIP-compress a .csv file. Returns the zip path."""
        if output_path is None:
            if input_path.lower().endswith(".csv"):
                output_path = input_path[: -len(".csv")] + ".zip"
            else:
                output_path = input_path + ".zip"

        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(input_path, os.path.basename(input_path))

        logger.info(f"Compressed {input_path} -> {output_path}")
        return output_path

    # ---------- SFTP ----------------------------------------------------------

    def _build_sftp_client(self):
        vendor_config = get_vendor_sftp_config(VENDOR_KEY)
        if not vendor_config:
            raise SFTPError(f"Vendor SFTP config not found for '{VENDOR_KEY}'")

        secret_name = vendor_config["secret_name"]
        secrets_data = self.secrets_manager.get_secret(secret_name)
        if not secrets_data or "error" in secrets_data:
            raise SFTPError(f"Failed to retrieve secrets for {secret_name}")

        return create_sftp_client_from_vendor_config(vendor_config, secrets_data)

    def _get_remote_directory(self) -> str:
        vendor_config = get_vendor_sftp_config(VENDOR_KEY)
        if not vendor_config:
            raise SFTPError(f"Vendor SFTP config not found for '{VENDOR_KEY}'")
        sftp_settings = vendor_config["sftp_settings"]
        if self.api_env in ("development", "local", "qa"):
            remote_directory = sftp_settings.get("remote_directory", "/")
        else:
            remote_directory = sftp_settings.get("remote_directory_prod", "/")
        if not remote_directory.endswith("/"):
            remote_directory += "/"
        return remote_directory

    def upload_to_sftp(self, local_path: str, remote_filename: str) -> bool:
        """Upload a file to SDS SFTP with retries and exponential backoff.

        Configuration/secrets errors (``SFTPError``, ``KeyError``) are treated
        as permanent and fail immediately — no retry is going to fix a missing
        vendor config or a missing secret, and burning 3 minutes of backoff
        would mask the misconfiguration.

        Only transient errors (network, authentication, remote I/O) are
        retried with exponential backoff.

        Returns True on success. Returns False if all retries are exhausted
        or a permanent error is hit.
        """
        # These calls raise SFTPError for missing config — let that propagate
        # to the caller as a permanent failure rather than retrying.
        remote_directory = self._get_remote_directory()
        remote_path = f"{remote_directory}{remote_filename}"

        try:
            sftp_client = self._build_sftp_client()
        except (SFTPError, KeyError) as e:
            logger.error(
                f"SDS SFTP upload aborted due to configuration error (no retry): {e}"
            )
            return False

        last_error: Optional[Exception] = None
        for attempt in range(1, SDS_CLAIM_STATUS_MAX_UPLOAD_RETRIES + 1):
            try:
                logger.info(
                    f"Uploading to SDS SFTP (attempt {attempt}/"
                    f"{SDS_CLAIM_STATUS_MAX_UPLOAD_RETRIES}): {local_path} -> {remote_path}"
                )
                try:
                    sftp_client.connect()
                    sftp_client.upload_file(local_path, remote_path)
                finally:
                    sftp_client.disconnect()
                logger.info(f"SDS SFTP upload succeeded: {remote_path}")
                return True
            except Exception as e:  # network / auth / remote I/O
                last_error = e
                logger.warning(
                    f"SDS SFTP upload attempt {attempt} failed for {remote_path}: {e}"
                )
                if attempt < SDS_CLAIM_STATUS_MAX_UPLOAD_RETRIES:
                    delay = SDS_CLAIM_STATUS_RETRY_BACKOFFS_SECONDS[
                        min(
                            attempt - 1,
                            len(SDS_CLAIM_STATUS_RETRY_BACKOFFS_SECONDS) - 1,
                        )
                    ]
                    logger.info(f"Backing off {delay}s before retry")
                    self._sleep(delay)

        logger.error(
            f"SDS SFTP upload failed after {SDS_CLAIM_STATUS_MAX_UPLOAD_RETRIES} "
            f"attempts: {remote_path} ({last_error})"
        )
        return False

    # ---------- Orchestration -------------------------------------------------

    def _process_single_file(self, s3_key: str) -> Dict[str, object]:
        filename = s3_key.rsplit("/", 1)[-1]
        result: Dict[str, object] = {
            "s3_key": s3_key,
            "filename": filename,
            "uploaded": False,
            "processed": False,
            "skipped": False,
            "error": None,
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            local_csv = os.path.join(tmpdir, filename)

            try:
                self.download_from_s3(s3_key, local_csv)
                self.validate_file(local_csv)
            except SDSClaimStatusValidationError as e:
                logger.error(f"Skipping invalid file {s3_key}: {e}")
                result["skipped"] = True
                result["error"] = str(e)
                return result

            try:
                if self.compress_zip:
                    local_upload = self.compress_to_zip(local_csv)
                    remote_filename = Path(local_upload).name
                else:
                    local_upload = local_csv
                    remote_filename = filename

                if self.api_env == "local":
                    logger.info(
                        "Local mode: skipping SFTP upload and S3 move for "
                        f"{s3_key} (would upload {local_upload} as {remote_filename})"
                    )
                    result["uploaded"] = True
                    return result

                uploaded = self.upload_to_sftp(local_upload, remote_filename)
                result["uploaded"] = uploaded
                if not uploaded:
                    result["error"] = "SFTP upload failed after retries"
                    return result

                try:
                    self.mark_as_processed(s3_key)
                    result["processed"] = True
                except (BotoCoreError, ClientError) as e:
                    logger.error(
                        f"FILE WAS UPLOADED — NEXT RUN WILL RE-DELIVER: "
                        f"Failed to mark {s3_key} as processed: {e}"
                    )
                    result["error"] = f"Failed to mark as processed: {e}"
            except Exception as e:
                logger.error(
                    f"Unexpected error processing {s3_key}: {e}", exc_info=True
                )
                result["error"] = str(e)

        return result

    def run(self) -> Dict[str, object]:
        """Main orchestrator — picks up pending files and delivers them."""
        summary: Dict[str, object] = {
            "success": True,
            "files_total": 0,
            "files_uploaded": 0,
            "files_skipped": 0,
            "files_failed": 0,
            "results": [],
        }

        try:
            pending = self.get_pending_files()
        except (BotoCoreError, ClientError) as e:
            summary["success"] = False
            summary["error"] = f"Failed to list S3 files: {e}"
            return summary

        summary["files_total"] = len(pending)
        if not pending:
            logger.info("No pending SDS claim status files to deliver.")
            return summary

        for key in pending:
            result = self._process_single_file(key)
            summary["results"].append(result)
            if result.get("uploaded") and (
                result.get("processed") or self.api_env == "local"
            ):
                summary["files_uploaded"] += 1
            elif result.get("skipped"):
                summary["files_skipped"] += 1
                summary["files_failed"] += 1
            else:
                summary["files_failed"] += 1

        summary["success"] = summary["files_failed"] == 0
        logger.info(
            "SDS claim status delivery summary: "
            f"total={summary['files_total']}, "
            f"uploaded={summary['files_uploaded']}, "
            f"skipped={summary['files_skipped']}, "
            f"failed={summary['files_failed']}"
        )
        return summary


def run_sds_claim_status_sftp_delivery() -> Dict[str, object]:
    """Module-level entry point used by the job runner and SQS dispatcher."""
    service = SDSClaimStatusSFTPService()
    return service.run()
