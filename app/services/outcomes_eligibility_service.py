"""
Outcomes Eligibility Service

Generates a pipe-delimited eligibility file for the Outcomes vendor by calling
the coreapi /eligibility/outcomes endpoint and delivering it to:
  - S3:           outcomes/eligibility/<filename>
  - Outcomes SFTP: /to_outcomes/<filename>

File spec: 29 fields, pipe-delimited, UTF-8, headers in first row, full replacement.
Schedule: Weekly (Mondays).
"""

import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import API_ENV, ENV_S3_BUCKET, PROD_API_ENV
from app.utils.logging_utils import get_logger
from app.utils.rest_client import RestClient
from app.utils.s3util import S3Utils
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.sftp_util import SFTPError, create_sftp_client_from_vendor_config

logger = get_logger(__name__)

VENDOR_NAME = "outcomes"
API_ENDPOINT = "eligibility/outcomes"


class OutcomesEligibilityService:
    """Service for generating and delivering Outcomes eligibility files."""

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or "app/config/outcomes_eligibility_layout.json"
        self.layout_config = self._load_layout_config()
        self.api_env = os.getenv(API_ENV, "production").lower()
        self.core_api_base_url = os.getenv("COREAPI_BASE_URL", "http://localhost:3000")
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.secrets_manager = SecretsManagerUtils()
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)
        self.sftp_client = None
        self.vendor_config = None

        logger.info(f"Initialized OutcomesEligibilityService (Environment: {self.api_env})")

    def _load_layout_config(self) -> Dict:
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            logger.error(f"Layout config not found: {self.config_path}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in layout config: {e}")
            raise

    # -------------------------------------------------------------------------
    # API fetch
    # -------------------------------------------------------------------------

    def _fetch_page(self, params: Dict, page: int) -> Optional[Dict]:
        params["page"] = page
        logger.info(f"Fetching page {page} with limit {params['limit']}")
        data = self.rest_client.fetch_data(API_ENDPOINT, params=params)
        if not isinstance(data, dict):
            logger.warning(f"Unexpected API response format on page {page}")
            return None
        return data

    def _should_continue_pagination(self, pagination: Dict, current_page: int) -> bool:
        return (
            pagination.get("has_next", False)
            and current_page < pagination.get("total_pages", 1)
        )

    def fetch_member_data(self, params: Optional[Dict] = None) -> List[Dict]:
        """Fetch all member pages from coreapi /eligibility/outcomes."""
        try:
            api_params = params or {}
            api_params.setdefault("limit", 1000)
            all_members: List[Dict] = []
            current_page = 1

            while True:
                data = self._fetch_page(api_params, current_page)
                if not data:
                    break

                page_members = data.get("data", [])
                if not page_members:
                    logger.info(f"No data on page {current_page}")
                    break

                all_members.extend(page_members)
                pagination = data.get("pagination", {})
                logger.info(
                    f"Page {current_page}: {len(page_members)} records. "
                    f"Total so far: {len(all_members)}/{pagination.get('total', 'unknown')}"
                )

                if not self._should_continue_pagination(pagination, current_page):
                    break

                current_page += 1

            logger.info(
                f"Fetched {len(all_members)} total members across {current_page} page(s)"
            )
            return all_members

        except Exception as e:
            logger.error(f"Error fetching member data: {e}", exc_info=True)
            raise

    # -------------------------------------------------------------------------
    # File generation
    # -------------------------------------------------------------------------

    def _map_member(self, member: Dict) -> Dict:
        """Map a single API record to the 29-field Outcomes layout."""
        mapped: Dict[str, str] = {}
        for field_name, field_config in self.layout_config.get("field_mappings", {}).items():
            source = field_config.get("source")
            raw = member.get(source)
            value = "" if raw is None else str(raw)

            max_length = field_config.get("max_length")
            if max_length and len(value) > max_length:
                logger.warning(
                    f"Field '{field_name}' truncated ({len(value)} -> {max_length}) "
                    f"for member {member.get('MEMBER_ID', 'unknown')}"
                )
                value = value[:max_length]

            if field_config.get("required") and not value:
                logger.error(
                    f"Required field '{field_name}' missing for member "
                    f"{member.get('MEMBER_ID', 'unknown')}"
                )

            mapped[field_name] = value
        return mapped

    def _generate_filename(self) -> str:
        file_config = self.layout_config.get("file_config", {})
        timestamp = datetime.now().strftime(
            file_config.get("timestamp_format", "%Y%m%d_%H%M%S")
        )
        if self.api_env in ["local", "development", "qa"]:
            pattern = file_config.get(
                "test_pattern", "Qualexa_Outcomes_Eligibility_TEST_{timestamp}.txt"
            )
        else:
            pattern = file_config.get(
                "production_pattern", "Qualexa_Outcomes_Eligibility_{timestamp}.txt"
            )
        return pattern.replace("{timestamp}", timestamp)

    def _prepare_output_path(self, output_dir: str) -> Tuple[str, str]:
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        filename = self._generate_filename()
        return f"{output_dir}/{filename}", filename

    def generate_file(self, members_data: List[Dict], output_path: str) -> str:
        """Write pipe-delimited eligibility file with headers."""
        headers = self.layout_config.get("headers", [])
        delimiter = self.layout_config.get("delimiter", "|")
        mapped = [self._map_member(m) for m in members_data]

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=headers,
                delimiter=delimiter,
                extrasaction="ignore",
                quoting=csv.QUOTE_NONE,
                escapechar="\\",
            )
            if self.layout_config.get("has_header", True):
                writer.writeheader()
            writer.writerows(mapped)

        logger.info(f"Generated file with {len(mapped)} records: {output_path}")
        return output_path

    def _generate_empty_file(self, output_path: str) -> None:
        """Write headers-only file when there is no data."""
        headers = self.layout_config.get("headers", [])
        delimiter = self.layout_config.get("delimiter", "|")
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=headers, delimiter=delimiter)
            if self.layout_config.get("has_header", True):
                writer.writeheader()
        logger.info(f"Generated empty file with headers: {output_path}")

    # -------------------------------------------------------------------------
    # S3 upload
    # -------------------------------------------------------------------------

    def _upload_to_s3(self, local_file_path: str, filename: str) -> bool:
        try:
            if not self.s3_bucket:
                logger.warning("S3_BUCKET not set — skipping S3 upload")
                return False

            s3_key = f"outcomes/eligibility/{filename}"
            s3_util = S3Utils(bucket_name=self.s3_bucket)
            metadata = {
                "environment": self.api_env,
                "upload_timestamp": datetime.now().isoformat(),
                "vendor": VENDOR_NAME,
                "file_type": "eligibility",
            }
            s3_url = s3_util.upload_file_with_metadata(
                local_file_path=local_file_path,
                bucket=self.s3_bucket,
                s3_key=s3_key,
                metadata=metadata,
            )
            logger.info(f"Uploaded to S3: {s3_url}")
            return True

        except Exception as e:
            logger.error(f"S3 upload failed: {e}", exc_info=True)
            return False

    # -------------------------------------------------------------------------
    # SFTP upload
    # -------------------------------------------------------------------------

    def _initialize_sftp_client(self) -> None:
        self.vendor_config = get_vendor_sftp_config(VENDOR_NAME)
        if not self.vendor_config:
            raise SFTPError("Outcomes vendor configuration not found")

        secret_name = self.vendor_config["secret_name"]
        logger.info(f"Retrieving Outcomes SFTP secrets: {secret_name}")

        secrets_data = self.secrets_manager.get_secret(secret_name)
        if "error" in secrets_data:
            raise SFTPError(
                f"Failed to retrieve Outcomes SFTP secrets: {secrets_data['error']}"
            )

        host = secrets_data.get(self.vendor_config["secret_keys"]["host"])
        username = secrets_data.get(self.vendor_config["secret_keys"]["username"])
        logger.info(f"Outcomes SFTP — Host: {host}, Username: {username}")

        self.sftp_client = create_sftp_client_from_vendor_config(
            self.vendor_config, secrets_data
        )
        logger.info("Outcomes SFTP client initialized successfully")

    def upload_to_sftp(self, local_file_path: str, filename: str) -> bool:
        """
        Upload to Outcomes SFTP /to_outcomes.

        Runs in all non-local environments so test files can be delivered
        to the vendor from the development environment on AWS.
        """
        try:
            if not self.sftp_client:
                self._initialize_sftp_client()

            sftp_settings = self.vendor_config["sftp_settings"]
            if self.api_env == PROD_API_ENV:
                remote_directory = sftp_settings.get("remote_directory_prod", "/to_outcomes")
            else:
                remote_directory = sftp_settings.get("remote_directory", "/to_outcomes")

            remote_path = f"{remote_directory.rstrip('/')}/{filename}"
            logger.info(f"Uploading to Outcomes SFTP: {local_file_path} -> {remote_path}")

            with self.sftp_client:
                success = self.sftp_client.upload_file(local_file_path, remote_path)

            self.sftp_client = None

            if success:
                logger.info(f"Successfully uploaded to Outcomes SFTP: {remote_path}")
                return True

            logger.error("Outcomes SFTP upload returned False")
            return False

        except Exception as e:
            self.sftp_client = None
            error_msg = str(e).lower()
            if any(kw in error_msg for kw in ["connection", "timeout", "network", "host"]):
                logger.error(f"Outcomes SFTP connection error: {e}", exc_info=True)
                logger.error(
                    "Verify the AWS IP is whitelisted with Outcomes "
                    "(54.221.208.40/32 or 107.21.62.14/32)"
                )
            else:
                logger.error(f"Outcomes SFTP upload error: {e}", exc_info=True)
            return False

    # -------------------------------------------------------------------------
    # Upload orchestration
    # -------------------------------------------------------------------------

    def _perform_uploads(self, local_file_path: str, filename: str) -> bool:
        s3_bucket_configured = bool(self.s3_bucket)
        s3_success = self._upload_to_s3(local_file_path, filename)
        sftp_success = self.upload_to_sftp(local_file_path, filename)

        if s3_success:
            logger.info("Upload to S3 succeeded")
        elif not s3_bucket_configured:
            logger.warning("Upload to S3 skipped: S3 bucket is not configured")
        else:
            logger.error("Upload to S3 failed")

        if sftp_success:
            logger.info("Upload to SFTP succeeded")
        else:
            logger.error("Upload to SFTP failed")

        if not sftp_success:
            logger.error("SFTP upload failed — eligibility file not delivered to Outcomes")
            logger.info(f"Retaining local file for debugging/retry: {local_file_path}")
            return False

        Path(local_file_path).unlink(missing_ok=True)
        return True

    # -------------------------------------------------------------------------
    # Main entry point
    # -------------------------------------------------------------------------

    def process_eligibility_file(
        self, api_params: Optional[Dict] = None, output_dir: str = "temp"
    ) -> bool:
        """
        Fetch member data, generate file, and deliver to S3 + Outcomes SFTP.

        Args:
            api_params: Optional additional query parameters for the API call.
            output_dir: Directory for the temporary local file.

        Returns:
            True if processing and delivery succeeded, False otherwise.
        """
        try:
            local_file_path, filename = self._prepare_output_path(output_dir)
            logger.info(f"Output file: {local_file_path}")

            members_data = self.fetch_member_data(api_params)

            if not members_data:
                logger.warning("No member data from API — generating empty file with headers")
                self._generate_empty_file(local_file_path)
            else:
                self.generate_file(members_data, local_file_path)

            if self.api_env == "local":
                logger.info(f"Local environment — file saved at: {local_file_path}")
                return True

            return self._perform_uploads(local_file_path, filename)

        except Exception as e:
            logger.error(f"Error processing Outcomes eligibility file: {e}", exc_info=True)
            return False
