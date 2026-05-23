"""
B2BI Validation Handler

Processes AWS B2B Data Interchange validation output for EDI files.
Supported vendors: Reveleer (837P/837I), Cigna (834), Scripius (834), Avesis (834), HRI (834).
Triggered by S3 event notifications sent to the QHSJobRunner SQS queue when B2BI writes
parsed JSON output files to the output folder.

Workflow:
1. Receive S3 event from SQS (B2BI wrote output JSON to output/)
2. Download and parse the B2BI output JSON (_validationStatus, _errors, etc.)
3. Check for VALIDATION_REPORT/ errors (schema-level validation)
4. Look up the tracker record in coreapi by file name
5. Update tracker with validation results
6. If PASSED: Download original EDI from S3 → SFTP upload to Reveleer → Update tracker
7. If FAILED: Update tracker with errors and sftp_uploaded=false
"""
import json
import os
import re
import time
import requests
from typing import Dict, Any, List, Optional, Tuple
from urllib.parse import unquote_plus

from app.utils.s3util import S3Utils
from app.utils.rest_client import RestClient
from app.utils.sftp_util import create_sftp_client_from_vendor_config, SFTPError
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.utils.logging_utils import get_logger
from app.constants import PROD_API_ENV, API_ENV

logger = get_logger(__name__)

# S3 output path patterns for B2BI-enabled vendors
# Reveleer: reveleer/inbound/{837P|837I}/output/tp-{id}/{filename}.json
# Cigna:    cigna/inbound/834/output/tp-{id}/{filename}.json
# Avesis:   avesis/inbound/834/output/tp-{id}/{filename}.json
# NOTE: Only match root-level JSON files — NOT parsed/ or ACK/ subfolder files.
B2BI_OUTPUT_PATTERN = re.compile(
    r'^(?P<vendor>reveleer|cigna|scripius|avesis|hri)/inbound/(?P<edi_type>837[PI]|834)/output/(?P<tp>tp-[^/]+)/(?P<json_file>[^/]+\.json)$'
)

# Map S3 path vendor prefix → canonical vendor name
_VENDOR_MAP = {
    "reveleer": "reveleer",
    "cigna": "cigna",
    "scripius": "scripius",
    "avesis": "avesis",
    "hri": "hri",
}

# How long (seconds) to wait for the VALIDATION_REPORT file to appear in S3
# B2BI may write the schema-level report slightly after the JSONATA output.
VALIDATION_REPORT_MAX_WAIT = 30
VALIDATION_REPORT_POLL_INTERVAL = 5

# S3 bucket
DEFAULT_S3_BUCKET = os.getenv("S3_BUCKET", "qhs-xfer")


class B2BiValidationHandler:
    """Handles B2BI validation output for EDI files (Reveleer 837P/837I, Cigna 834, Scripius 834, Avesis 834)."""

    def __init__(self):
        self.s3_utils = S3Utils(bucket_name=DEFAULT_S3_BUCKET)
        self.coreapi_base_url = os.getenv("COREAPI_BASE_URL")
        self.secrets_manager = SecretsManagerUtils()

        if not self.coreapi_base_url:
            logger.warning("COREAPI_BASE_URL not set — tracker API calls will fail")

    def handle_s3_event(self, s3_event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main entry point — process a B2BI validation output event.

        Accepts EITHER:
          - A pre-converted message from SQSListener with keys:
            {s3_bucket, s3_key, s3_event_name, job_type, ...}
          - A raw S3 event notification with Records[] array

        Returns:
            Result dict with success status and details
        """
        result = {"success": False, "processed_files": [], "errors": []}

        try:
            items_to_process = self._collect_s3_items(s3_event)
            if items_to_process is None:
                # Empty raw event — nothing to do
                result["success"] = True
                return result

            for key in items_to_process:
                try:
                    file_result = self._process_single_output_key(key)
                    if file_result is not None:
                        result["processed_files"].append(file_result)
                except Exception as e:
                    error_msg = f"Error processing record: {e}"
                    logger.error(error_msg, exc_info=True)
                    result["errors"].append(error_msg)

            result["success"] = len(result["errors"]) == 0
            return result

        except Exception as e:
            error_msg = f"B2BI validation handler failed: {e}"
            logger.error(error_msg, exc_info=True)
            result["errors"].append(error_msg)
            return result

    def _collect_s3_items(
        self, s3_event: Dict[str, Any]
    ) -> Optional[List[str]]:
        """
        Extract decoded S3 keys from either a pre-converted or raw S3 event.

        All events are expected to target DEFAULT_S3_BUCKET (the handler's
        S3Utils instance is bound to that bucket).  If a different bucket is
        encountered a warning is logged and the record is skipped.

        Returns None when there are zero records in a raw event (caller should
        return early with success=True).
        """
        if "s3_bucket" in s3_event and "s3_key" in s3_event:
            bucket = s3_event["s3_bucket"]
            if bucket != DEFAULT_S3_BUCKET:
                logger.warning(
                    f"Event bucket '{bucket}' does not match expected bucket "
                    f"'{DEFAULT_S3_BUCKET}' — skipping"
                )
                return []
            key = unquote_plus(s3_event["s3_key"])
            return [key]

        records = s3_event.get("Records", [])
        if not records:
            logger.info("No records in S3 event and no s3_bucket/s3_key, skipping")
            return None

        keys: List[str] = []
        for record in records:
            bucket = record["s3"]["bucket"]["name"]
            if bucket != DEFAULT_S3_BUCKET:
                logger.warning(
                    f"Event bucket '{bucket}' does not match expected bucket "
                    f"'{DEFAULT_S3_BUCKET}' — skipping record"
                )
                continue
            key = unquote_plus(record["s3"]["object"]["key"])
            keys.append(key)
        return keys

    def _process_single_output_key(
        self, key: str
    ) -> Optional[Dict[str, Any]]:
        """
        Validate and process one S3 output key.

        Returns a file_result dict, or None if the key should be skipped.
        """
        logger.info(f"Processing B2BI output: s3://{DEFAULT_S3_BUCKET}/{key}")

        match = B2BI_OUTPUT_PATTERN.match(key)
        if not match:
            logger.debug(f"Skipping non-B2BI-output file: {key}")
            return None

        if "/ACK/" in key or "/VALIDATION_REPORT/" in key or "/parsed/" in key:
            logger.debug(f"Skipping ACK/VALIDATION_REPORT/parsed file: {key}")
            return None

        vendor = _VENDOR_MAP[match.group("vendor")]
        edi_type = match.group("edi_type")
        trading_partner_id = match.group("tp")
        json_filename = match.group("json_file")

        original_filename = self._extract_original_filename(json_filename)
        if not original_filename:
            logger.warning(f"Could not extract original filename from: {json_filename}")
            return None

        logger.info(
            f"Processing validation output: vendor={vendor}, edi_type={edi_type}, "
            f"original_file={original_filename}, output_json={key}"
        )

        return self._process_validation_result(
            output_json_key=key,
            vendor=vendor,
            edi_type=edi_type,
            trading_partner_id=trading_partner_id,
            original_filename=original_filename,
        )

    def _extract_original_filename(self, json_filename: str) -> Optional[str]:
        """
        Extract original EDI filename from B2BI output JSON filename.

        B2BI names output files like:
            Reveleer: T.EDPS.PROF.D20260226.T043158.DAT.2026-02-25T23:02:03.320Z.json
            Cigna:    Qualexa_Eligibility_CIGNA_20260304.txt.2026-03-04T10:05:00.000Z.json

        We need to extract the original filename before the ISO timestamp.
        """
        # Pattern: original filename ends with known extension, followed by ISO timestamp and .json
        # Supports .DAT (Reveleer), .txt (Cigna), .dat (Scripius), .834 (Avesis)
        match = re.match(r'^(.+\.(?:DAT|dat|txt|834))\.\d{4}-\d{2}-\d{2}T[\d:.]+Z\.json$', json_filename)
        if match:
            return match.group(1)

        # Fallback: strip the last two dot-separated parts (.timestamp.json)
        parts = json_filename.rsplit('.', 2)
        if len(parts) >= 2:
            return parts[0]

        return None

    @staticmethod
    def _normalize_errors(raw_errors) -> List[Dict]:
        """
        Normalize the _errors field from the B2BI output JSON.

        B2BI returns:
          - A single dict when _errorCount == 1
          - A list of dicts when _errorCount > 1
          - An empty list / None when _errorCount == 0

        Always returns a list of dicts.
        """
        if raw_errors is None:
            return []
        if isinstance(raw_errors, dict):
            return [raw_errors]
        if isinstance(raw_errors, list):
            return raw_errors
        return []

    def _check_validation_report_with_retry(
        self,
        output_json_key: str,
    ) -> Tuple[Optional[str], int, Optional[str]]:
        """
        Check for schema-level VALIDATION_REPORT, retrying if not yet available.

        B2BI may write the VALIDATION_REPORT file a few seconds after the
        JSONATA output JSON.  We poll for up to VALIDATION_REPORT_MAX_WAIT
        seconds before giving up.
        """
        elapsed = 0
        while True:
            key, count, text = self._check_validation_report(output_json_key)
            # Found the file (even if 0 errors)
            if key is not None:
                return key, count, text
            # Not found yet — wait and retry
            if elapsed >= VALIDATION_REPORT_MAX_WAIT:
                logger.info(
                    f"VALIDATION_REPORT not found after {elapsed}s for {output_json_key} "
                    f"— proceeding without schema validation errors"
                )
                return None, 0, None
            logger.debug(
                f"VALIDATION_REPORT not yet available, retrying in {VALIDATION_REPORT_POLL_INTERVAL}s..."
            )
            time.sleep(VALIDATION_REPORT_POLL_INTERVAL)
            elapsed += VALIDATION_REPORT_POLL_INTERVAL

    def _process_validation_result(
        self,
        output_json_key: str,
        vendor: str,
        edi_type: str,
        trading_partner_id: str,
        original_filename: str,
    ) -> Dict[str, Any]:
        """
        Process a single B2BI validation result:
        1. Parse the output JSON
        2. Check for VALIDATION_REPORT errors
        3. Look up tracker in coreapi
        4. Update tracker with validation results
        5. If passed, do SFTP upload
        """
        file_result = {
            "file_name": original_filename,
            "vendor": vendor,
            "edi_type": edi_type,
            "validation_passed": False,
            "sftp_uploaded": False,
            "errors": [],
        }

        try:
            # Step 1: Download and parse the B2BI output JSON
            parsed_json = self._download_and_parse_json(output_json_key)
            if parsed_json is None:
                file_result["errors"].append(f"Failed to download/parse B2BI output: {output_json_key}")
                return file_result

            # Extract validation fields from parsed JSON
            validation_status = parsed_json.get("_validationStatus", "UNKNOWN")
            error_count = parsed_json.get("_errorCount", 0)
            raw_errors = parsed_json.get("_errors", [])
            error_summary = parsed_json.get("_errorSummary", {})

            # Normalize _errors — B2BI returns a single object when errorCount=1
            # and an array when errorCount>1.  Always work with a list.
            errors: List[Dict] = self._normalize_errors(raw_errors)

            logger.info(
                f"B2BI JSONATA validation for {original_filename}: "
                f"status={validation_status}, errors={error_count}"
            )

            # Step 2: Check for VALIDATION_REPORT (schema-level errors from B2BI default validation)
            # The report may be written slightly after the JSONATA JSON, so retry with a short wait.
            validation_errors_key, validation_error_count, validation_errors_text = \
                self._check_validation_report_with_retry(output_json_key)

            # Determine overall pass/fail
            jsonata_passed = validation_status == "PASSED"
            schema_passed = validation_error_count == 0
            overall_passed = jsonata_passed and schema_passed

            file_result["validation_passed"] = overall_passed

            # Log collated error summary
            self._log_collated_errors(
                original_filename, errors, error_count, validation_status,
                validation_error_count, validation_errors_text,
                jsonata_passed, schema_passed, overall_passed,
            )

            # Step 3: Find tracker record in coreapi by file name
            tracker_record = self._find_tracker_record(original_filename)
            if not tracker_record:
                logger.warning(
                    f"No tracker record found for file: {original_filename}. "
                    f"Skipping SFTP upload and tracker update — only tracked files are sent to SFTP."
                )
                return file_result

            tracker_id = tracker_record["id"]

            # Step 4: Update tracker with validation results
            self._update_tracker_validation(
                tracker_id=tracker_id,
                validation_passed=overall_passed,
                parsed_json_key=output_json_key,
                error_count=error_count,
                errors=errors,
                error_summary=error_summary,
                validation_errors_key=validation_errors_key,
                validation_error_count=validation_error_count,
                validation_errors_text=validation_errors_text,
            )

            # Step 5: If validation passed, upload to SFTP
            if overall_passed:
                logger.info(f"Validation PASSED for {original_filename} — proceeding with SFTP upload")
                sftp_result = self._upload_to_sftp(vendor, original_filename, edi_type, trading_partner_id)
                sftp_skipped = sftp_result.get("skipped", False)
                sftp_uploaded = sftp_result.get("success", False) and not sftp_skipped
                file_result["sftp_uploaded"] = sftp_uploaded
                # Update tracker with SFTP result
                self._update_tracker_sftp(
                    tracker_id=tracker_id,
                    sftp_uploaded=sftp_uploaded,
                    sftp_remote_path=sftp_result.get("remote_path"),
                    sftp_error=sftp_result.get("error"),
                )
            else:
                logger.info(
                    f"Validation FAILED for {original_filename} — "
                    f"JSONATA errors: {error_count}, Schema errors: {validation_error_count}. "
                    f"SFTP upload skipped."
                )

            return file_result

        except Exception as e:
            error_msg = f"Error processing validation for {original_filename}: {e}"
            logger.error(error_msg, exc_info=True)
            file_result["errors"].append(error_msg)
            return file_result

    @staticmethod
    def _build_collated_error_lines(
        errors: List[Dict],
        error_count: int,
        validation_status: str,
        validation_error_count: int,
        validation_errors_text: Optional[str],
    ) -> List[str]:
        """Build human-readable error lines for logging."""
        lines: List[str] = []
        if errors:
            lines.append(
                f"JSONATA Validation: {error_count} error(s) — status={validation_status}"
            )
            for err in errors:
                ctx = err.get('context', '')
                msg = err.get('message', err.get('errorCode', 'unknown'))
                lines.append(f"  [{ctx}] {msg}")
        if validation_error_count > 0 and validation_errors_text:
            lines.append(
                f"Schema Validation (pyx12): {validation_error_count} error(s)"
            )
            for line in validation_errors_text.splitlines():
                if '***' in line:
                    lines.append(f"  {line.strip()}")
        return lines

    def _log_collated_errors(
        self,
        original_filename: str,
        errors: List[Dict],
        error_count: int,
        validation_status: str,
        validation_error_count: int,
        validation_errors_text: Optional[str],
        jsonata_passed: bool,
        schema_passed: bool,
        overall_passed: bool,
    ) -> None:
        """Log collated error summary for a single file."""
        combined_error_lines = self._build_collated_error_lines(
            errors, error_count, validation_status,
            validation_error_count, validation_errors_text,
        )
        if combined_error_lines:
            logger.warning(
                f"Collated errors for {original_filename}:\n" +
                "\n".join(combined_error_lines)
            )
        else:
            logger.info(f"No errors for {original_filename} — all validations PASSED")

        logger.info(
            f"Validation result for {original_filename}: "
            f"jsonata_passed={jsonata_passed}, schema_passed={schema_passed}, "
            f"overall={overall_passed}"
        )

    def _download_and_parse_json(self, key: str) -> Optional[Dict]:
        """Download a JSON file from S3 and parse it."""
        try:
            content = self.s3_utils.get_object(key)
            if content is None:
                return None
            return json.loads(content.decode("utf-8"))
        except Exception as e:
            logger.error(f"Failed to download/parse JSON from s3://{DEFAULT_S3_BUCKET}/{key}: {e}")
            return None

    def _check_validation_report(
        self,
        output_json_key: str,
    ) -> Tuple[Optional[str], int, Optional[str]]:
        """
        Check for schema-level validation errors in VALIDATION_REPORT/ folder.

        B2BI writes these as:
            .../output/tp-xxx/VALIDATION_REPORT/{original_json_filename}.validation-errors.txt

        Returns:
            (validation_errors_key, error_count, error_text)
        """
        try:
            # Construct the expected VALIDATION_REPORT path
            # output_json_key: reveleer/inbound/837P/output/tp-xxx/T.EDPS.PROF....json
            # validation key:  reveleer/inbound/837P/output/tp-xxx/VALIDATION_REPORT/T.EDPS.PROF....json.validation-errors.txt
            parts = output_json_key.rsplit("/", 1)
            if len(parts) != 2:
                return None, 0, None

            base_path = parts[0]
            json_filename = parts[1]
            validation_key = f"{base_path}/VALIDATION_REPORT/{json_filename}.validation-errors.txt"

            # Check if the validation error file exists
            if not self.s3_utils.object_exists(validation_key):
                logger.debug(f"No VALIDATION_REPORT found at: {validation_key}")
                return None, 0, None

            # Download the validation error text
            content = self.s3_utils.get_object(validation_key)
            if content is None:
                return validation_key, 0, None

            text = content.decode("utf-8")

            # Count errors — look for lines containing "errors detected" or "***"
            error_lines = [line for line in text.split("\n") if "***" in line]
            error_count = len(error_lines)

            # Also check for "X errors detected" at the end
            detected_match = re.search(r'(\d+)\s+errors?\s+detected', text)
            if detected_match:
                error_count = max(error_count, int(detected_match.group(1)))

            logger.info(f"VALIDATION_REPORT found: {validation_key}, {error_count} schema errors")
            return validation_key, error_count, text

        except Exception as e:
            logger.error(f"Error checking VALIDATION_REPORT: {e}")
            return None, 0, None

    def _find_tracker_record(self, file_name: str) -> Optional[Dict]:
        """Look up tracker record in coreapi by file name."""
        try:
            url = f"{self.coreapi_base_url}/edi-tracker/files/by-name/{file_name}"
            response = requests.get(url)

            if response.status_code == 404:
                logger.info(f"No tracker record found for file: {file_name}")
                return None

            response.raise_for_status()
            result = response.json()
            return result.get("data")
        except Exception as e:
            logger.error(f"Failed to find tracker record for {file_name}: {e}")
            return None

    def _update_tracker_validation(
        self,
        tracker_id: int,
        validation_passed: bool,
        parsed_json_key: Optional[str],
        error_count: int,
        errors: list,
        error_summary: dict,
        validation_errors_key: Optional[str],
        validation_error_count: int,
        validation_errors_text: Optional[str],
    ):
        """Update tracker record with validation results via coreapi API."""
        try:
            rest = RestClient(self.coreapi_base_url)
            payload = {
                "b2bi_validation_passed": validation_passed,
                "b2bi_parsed_json_key": parsed_json_key,
                "b2bi_error_count": error_count,
                "b2bi_errors": json.dumps(errors) if errors else None,
                "b2bi_error_summary": json.dumps(error_summary) if error_summary else None,
                "b2bi_validation_errors_key": validation_errors_key,
                "b2bi_validation_error_count": validation_error_count,
                "b2bi_validation_errors": validation_errors_text,
            }
            rest.put_data(f"edi-tracker/files/{tracker_id}/validation", json_data=payload)
            logger.info(f"Updated tracker {tracker_id} validation: passed={validation_passed}")
        except Exception as e:
            logger.error(f"Failed to update tracker {tracker_id} validation: {e}")

    def _update_tracker_sftp(
        self,
        tracker_id: int,
        sftp_uploaded: bool,
        sftp_remote_path: Optional[str] = None,
        sftp_error: Optional[str] = None,
    ):
        """Update tracker record with SFTP upload status via coreapi API."""
        try:
            rest = RestClient(self.coreapi_base_url)
            payload = {
                "sftp_uploaded": sftp_uploaded,
                "sftp_remote_path": sftp_remote_path,
                "sftp_error": sftp_error,
            }
            rest.put_data(f"edi-tracker/files/{tracker_id}/sftp", json_data=payload)
            logger.info(f"Updated tracker {tracker_id} SFTP: uploaded={sftp_uploaded}")
        except Exception as e:
            logger.error(f"Failed to update tracker {tracker_id} SFTP status: {e}")

    def _upload_to_sftp(self, vendor: str, file_name: str, edi_type: str, trading_partner_id: str) -> Dict[str, Any]:
        """
        Download the original EDI file from S3 and upload to vendor SFTP.

        Args:
            vendor: Vendor name (reveleer, cigna)
            file_name: Original EDI filename
            edi_type: EDI type (837P, 837I, 834)
            trading_partner_id: B2BI trading partner ID parsed from the output key

        Returns:
            Dict with success, remote_path, and error keys
        """
        result = {"success": False, "remote_path": None, "error": None}

        try:
            # Reconstruct the original S3 key for the EDI file (input folder)
            # Pattern: {vendor}/inbound/{edi_type}/input/{trading_partner_id}/{file_name}
            input_key = f"{vendor}/inbound/{edi_type}/input/{trading_partner_id}/{file_name}"

            # Download the original EDI file from S3
            logger.info(f"Downloading EDI file from S3: s3://{DEFAULT_S3_BUCKET}/{input_key}")
            file_content = self.s3_utils.get_object(input_key)
            if file_content is None:
                result["error"] = f"Failed to download EDI file from S3: {input_key}"
                logger.error(result["error"])
                return result

            file_content_str = file_content.decode("utf-8")

            # Get Reveleer SFTP configuration
            vendor_config = get_vendor_sftp_config(vendor)
            if not vendor_config:
                result["error"] = f"No SFTP configuration for vendor: {vendor}"
                logger.error(result["error"])
                return result

            sftp_settings = vendor_config.get("sftp_settings", {})
            if "EDI" not in sftp_settings:
                result["error"] = f"EDI key not found in SFTP settings for vendor: {vendor}"
                logger.error(result["error"])
                return result

            # Get secrets for SFTP connection
            secret_name = vendor_config.get("secret_name")
            if not secret_name:
                result["error"] = f"Secret name not configured for vendor: {vendor}"
                logger.error(result["error"])
                return result

            secrets_data = self.secrets_manager.get_secret(secret_name)
            if "error" in secrets_data:
                result["error"] = f"Failed to retrieve secrets: {secrets_data['error']}"
                logger.error(result["error"])
                return result

            # Determine remote directory based on environment
            environment = os.getenv(API_ENV, "development").lower()
            edi_settings = sftp_settings["EDI"]

            if environment == PROD_API_ENV:
                remote_directory = edi_settings.get("remote_directory_prod")
            else:
                remote_directory = edi_settings.get("remote_directory")

            if not remote_directory:
                result["error"] = f"Remote directory not configured for environment: {environment}"
                logger.error(result["error"])
                return result

            # Skip SFTP upload in non-prod environments when dev and prod
            # directories are identical (no separate test path available).
            dir_dev = edi_settings.get("remote_directory", "")
            dir_prod = edi_settings.get("remote_directory_prod", "")
            if (
                environment != PROD_API_ENV
                and dir_dev
                and dir_prod
                and dir_dev == dir_prod
            ):
                logger.info(
                    f"Skipping SFTP upload for {vendor} in {environment} environment — "
                    f"remote_directory and remote_directory_prod are identical ({dir_dev})"
                )
                result["success"] = False
                result["remote_path"] = None
                result["error"] = "No test path present for vendor SFTP"
                result["skipped"] = True
                return result

            remote_file_path = f"{remote_directory.rstrip('/')}/{file_name}"
            logger.info(f"Uploading to SFTP: {remote_file_path}")

            # Create SFTP client and upload
            sftp_client = create_sftp_client_from_vendor_config(vendor_config, secrets_data)
            with sftp_client:
                success = sftp_client.upload_file_content(file_content_str, remote_file_path)
                if success:
                    result["success"] = True
                    result["remote_path"] = remote_file_path
                    logger.info(f"SFTP upload successful: {remote_file_path}")
                else:
                    result["error"] = f"SFTP upload returned False for: {file_name}"
                    logger.error(result["error"])

        except SFTPError as e:
            result["error"] = f"SFTP error: {e}"
            logger.error(result["error"])
        except Exception as e:
            result["error"] = f"Unexpected error during SFTP upload: {e}"
            logger.error(result["error"], exc_info=True)

        return result


def handle_b2bi_validation_event(message_body: Dict[str, Any]) -> Dict[str, Any]:
    """
    Entry point for SQS job dispatcher.
    Handles S3 event notifications for B2BI validation output files.

    Args:
        message_body: SQS message body (S3 event notification format)

    Returns:
        Job result dict
    """
    try:
        handler = B2BiValidationHandler()
        result = handler.handle_s3_event(message_body)

        return {
            "success": result.get("success", False),
            "processed_files": result.get("processed_files", []),
            "errors": result.get("errors", []),
        }

    except Exception as e:
        error_msg = f"B2BI validation handler failed: {e}"
        logger.error(error_msg, exc_info=True)
        return {"success": False, "errors": [error_msg]}
