"""
Nomi ID Card Service

This service handles the generation and delivery of ID card files for Nomi.
It fetches member data from the API, transforms it according to Nomi specifications,
and generates pipe-delimited files.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

from app.utils.rest_client import RestClient
from app.utils.sftp_util import (
    SFTPUtil,
    SFTPError,
    create_sftp_client_from_vendor_config,
)
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.s3util import S3Utils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import API_ENV, ENV_S3_BUCKET, PROD_API_ENV

logger = logging.getLogger(__name__)


class NomiIDCardService:
    """Service for processing Nomi ID card files."""

    def __init__(self, config_path: str = None):
        """
        Initialize Nomi ID card service.

        Args:
            config_path: Path to layout configuration file
        """
        if config_path:
            self.config_path = config_path
        else:
            service_dir = Path(__file__).parent.parent
            self.config_path = str(service_dir / "config" / "nomi_idcard_layout.json")

        self.layout_config = self._load_layout_config()
        self.api_env = os.getenv(API_ENV, "production").lower()
        self.core_api_base_url = os.getenv("COREAPI_BASE_URL")
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.secrets_manager = SecretsManagerUtils()
        self.sftp_client = None
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)

    def _load_layout_config(self) -> Dict:
        """Load the Nomi ID card layout configuration."""
        try:
            with open(self.config_path, "r") as file:
                return json.load(file)
        except FileNotFoundError:
            logger.error(f"Layout config file not found: {self.config_path}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in layout config: {e}")
            raise

    def _initialize_fetch_params(self, params: Optional[Dict]) -> Dict:
        """
        Initialize and prepare API parameters for fetching member data.

        Args:
            params: Additional API parameters

        Returns:
            Prepared parameters dictionary
        """
        if params is None:
            params = {}

        return params

    def fetch_member_data(
        self, group_id: str = None, params: Dict = None
    ) -> List[Dict]:
        """
        Fetch member data from API for ID card generation.

        Args:
            group_id: Group ID to filter members
            params: Additional API parameters

        Returns:
            List of member records
        """
        try:
            params = self._initialize_fetch_params(params)

            if group_id:
                params["group_id"] = group_id

            # Remove pagination parameters to fetch all data in single request
            params.pop("page", None)
            params.pop("limit", None)

            logger.info(
                f"Fetching member data (single request, no pagination) with params: {params}"
            )

            data = self.rest_client.fetch_data("/nomi-id-card", params=params)

            if not isinstance(data, dict):
                logger.warning("Unexpected API response format")
                return []

            # API returns 'records' instead of 'data'
            members = data.get("records", data.get("data", []))

            if not members:
                logger.info("No member data found for the specified criteria")
                return []

            # API returns 'total_count' instead of pagination object
            total_records = data.get(
                "total_count", data.get("pagination", {}).get("total", len(members))
            )
            logger.info(
                f"Successfully fetched {len(members)} members (total: {total_records})"
            )

            return members

        except Exception as e:
            logger.error(f"Error fetching member data: {e}")
            return []

    def _map_member_data(self, member: Dict) -> Dict:
        """
        Map member data to output format based on layout configuration.

        Args:
            member: Raw member data from API

        Returns:
            Mapped member data
        """
        mapped_data = {}
        field_mappings = self.layout_config.get("field_mappings", {})

        for field_name, field_config in field_mappings.items():
            source_field = field_config.get("source", "")
            value = member.get(source_field, "")

            # Apply transformations if needed
            if value:
                value = str(value).strip()

            mapped_data[field_name] = value

        return mapped_data

    def _validate_required_fields(self, member_data: Dict, member_id: str) -> bool:
        """
        Validate that all required fields are present.

        Args:
            member_data: Mapped member data
            member_id: Member ID for logging

        Returns:
            True if all required fields are present, False otherwise
        """
        field_mappings = self.layout_config.get("field_mappings", {})
        missing_fields = []

        for field_name, field_config in field_mappings.items():
            if field_config.get("required", False):
                value = member_data.get(field_name, "")
                if not value or str(value).strip() == "":
                    missing_fields.append(field_name)

        if missing_fields:
            logger.warning(
                f"Member {member_id} missing required fields: {', '.join(missing_fields)}"
            )
            return False

        return True

    def _generate_filename(self, date_str: str) -> str:
        """
        Generate filename based on template.

        Args:
            date_str: Date string in YYYYMMDD format

        Returns:
            Generated filename
        """
        template = self.layout_config.get("fileNameTemplate", "NOMI_IDCard_{date}")
        filename = template.replace("{date}", date_str)
        return f"{filename}.txt"

    def generate_file(
        self, members_data: List[Dict], output_path: str
    ) -> Optional[str]:
        """
        Generate ID card file from member data.

        Args:
            members_data: List of member records
            output_path: Output file path

        Returns:
            Path to generated file, or None if generation failed
        """
        try:
            delimiter = self.layout_config.get("delimiter", "|")
            field_mappings = self.layout_config.get("field_mappings", {})
            headers = list(field_mappings.keys())

            logger.info(f"Generating ID card file: {output_path}")
            logger.info(f"Total members to process: {len(members_data)}")

            with open(output_path, "w", encoding="utf-8") as file:
                if self.layout_config.get("hasHeader", True):
                    file.write(delimiter.join(headers) + "\n")

                valid_members = 0
                for member in members_data:
                    mapped_member = self._map_member_data(member)
                    member_id = member.get("member_id", "Unknown")

                    if self._validate_required_fields(mapped_member, member_id):
                        # Convert None values to empty strings
                        row_values = [
                            str(mapped_member.get(field, ""))
                            if mapped_member.get(field) is not None
                            else ""
                            for field in headers
                        ]
                        file.write(delimiter.join(row_values) + "\n")
                        valid_members += 1
                    else:
                        logger.warning(
                            f"Skipping member {member_id} due to validation errors"
                        )

                logger.info(
                    f"Generated file with {valid_members} valid members out of "
                    f"{len(members_data)} total"
                )
                return output_path

        except Exception as e:
            logger.error(f"Error generating file: {e}", exc_info=True)
            return None

    def _initialize_sftp_client(self):
        """Initialize SFTP client using vendor configuration."""
        try:
            logger.info("Initializing SFTP client for nomi-idcard")

            # Get vendor configuration
            vendor_config = get_vendor_sftp_config("nomi-idcard")
            if not vendor_config:
                raise SFTPError("nomi-idcard vendor configuration not found")

            # Get secrets from AWS Secrets Manager
            secret_name = vendor_config["secret_name"]
            logger.debug(f"Retrieving nomi-idcard SFTP secrets: {secret_name}")

            secrets_data = self.secrets_manager.get_secret(secret_name)
            if "error" in secrets_data:
                raise SFTPError(
                    f"Failed to retrieve nomi-idcard SFTP secrets: {secrets_data['error']}"
                )

            # Create SFTP client using vendor configuration
            self.sftp_client = create_sftp_client_from_vendor_config(
                vendor_config, secrets_data
            )
            logger.info("SFTP client initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize SFTP client: {e}")
            raise

    def _upload_to_s3(self, local_file_path: str, filename: str) -> bool:
        """Upload the generated file to S3."""
        try:
            if not self.s3_bucket:
                logger.warning(
                    "S3_BUCKET environment variable not set, skipping S3 upload"
                )
                return False

            s3_key = f"nomi/idcard/{filename}"
            logger.info(
                f"Uploading file to S3: {local_file_path} -> s3://{self.s3_bucket}/{s3_key}"
            )

            s3_util = S3Utils(bucket_name=self.s3_bucket)

            metadata = {
                "environment": self.api_env,
                "upload_timestamp": datetime.now().isoformat(),
                "vendor": "nomi",
                "file_type": "id_card",
            }

            s3_url = s3_util.upload_file_with_metadata(
                local_file_path=local_file_path,
                bucket=self.s3_bucket,
                s3_key=s3_key,
                metadata=metadata,
            )

            logger.info(f"Successfully uploaded file to S3: {s3_url}")
            return True

        except Exception as e:
            logger.error(f"Error uploading to S3: {e}", exc_info=True)
            return False

    def _handle_file_uploads(self, local_file_path: str, filename: str) -> None:
        """
        Handle file uploads to S3 and SFTP.

        Args:
            local_file_path: Path to the local file
            filename: Name of the file
        """
        logger.info("Uploading file to S3 and SFTP...")

        s3_success = self._upload_to_s3(local_file_path, filename)
        self._log_upload_result("S3", s3_success)

        is_production = self.api_env == PROD_API_ENV
        if is_production:
            sftp_success = self.upload_to_sftp(local_file_path, filename)
            self._log_upload_result("SFTP", sftp_success)
        else:
            logger.info(
                f"Skipping SFTP upload in '{self.api_env}' environment (production only)"
            )
            sftp_success = False

        if s3_success or sftp_success:
            self._cleanup_local_file(local_file_path)

    def _log_upload_result(self, upload_type: str, success: bool) -> None:
        """
        Log the result of an upload operation.

        Args:
            upload_type: Type of upload (e.g., 'S3', 'SFTP')
            success: Whether the upload was successful
        """
        if success:
            logger.info(f"{upload_type} upload successful")
        else:
            logger.warning(f"{upload_type} upload failed or skipped")

    def _cleanup_local_file(self, local_file_path: str) -> None:
        """
        Clean up local file after successful upload.

        Args:
            local_file_path: Path to the local file to remove
        """
        try:
            if os.path.exists(local_file_path):
                os.remove(local_file_path)
                logger.info(f"Local file removed after upload: {local_file_path}")
        except Exception as e:
            logger.warning(f"Failed to remove local file: {e}")

    def _prepare_file_generation(self, output_dir: str) -> tuple[str, str]:
        """
        Prepare for file generation by creating directory and generating filename.

        Args:
            output_dir: Output directory for generated files

        Returns:
            Tuple of (filename, local_file_path)
        """
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        date_str = datetime.now().strftime("%Y%m%d")
        filename = self._generate_filename(date_str)
        local_file_path = f"{output_dir}/{filename}"
        return filename, local_file_path

    def upload_to_sftp(self, local_file_path: str, remote_filename: str) -> bool:
        """Upload the generated file to SFTP server."""
        try:
            if not self.sftp_client:
                self._initialize_sftp_client()

            vendor_config = get_vendor_sftp_config("nomi-idcard")
            sftp_settings = vendor_config["sftp_settings"]

            if self.api_env in ["development", "qa", "local"]:
                remote_directory = sftp_settings.get("remote_directory")
            else:
                remote_directory = sftp_settings.get("remote_directory_prod")

            remote_path = f"{remote_directory}/{remote_filename}"

            logger.info(f"Uploading file to SFTP: {local_file_path} -> {remote_path}")
            self.sftp_client.upload_file(local_file_path, remote_path)
            logger.info(f"Successfully uploaded file to SFTP: {remote_path}")

            return True

        except SFTPError as e:
            logger.error(f"SFTP upload failed: {e}", exc_info=True)
            return False
        except Exception as e:
            logger.error(f"Unexpected error during SFTP upload: {e}", exc_info=True)
            return False

    def process_idcard_file(
        self,
        group_id: Optional[str] = None,
        api_params: Optional[Dict] = None,
        output_dir: str = "app/output/nomi_idcard",
    ) -> bool:
        """
        Main method to process ID card file generation and delivery.

        Args:
            group_id: Group ID to filter members
            api_params: Additional API parameters
            output_dir: Output directory for generated files

        Returns:
            True if successful, False otherwise
        """
        try:
            api_params = api_params or {}
            filename, local_file_path = self._prepare_file_generation(output_dir)

            members_data = self._fetch_and_validate_members(group_id, api_params)
            if members_data is None:
                return True

            if not self._generate_and_validate_file(members_data, local_file_path):
                return False

            self._handle_file_delivery(local_file_path, filename)
            return True

        except Exception as e:
            logger.error(f"Error processing ID card file: {e}", exc_info=True)
            return False

    def _fetch_and_validate_members(
        self, group_id: Optional[str], api_params: Dict
    ) -> Optional[List[Dict]]:
        """
        Fetch member data and validate if any members exist.

        Args:
            group_id: Group ID to filter members
            api_params: Additional API parameters

        Returns:
            List of member data if found, None if no members found
        """
        logger.info(f"Fetching member data (group_id={group_id})")
        members_data = self.fetch_member_data(group_id=group_id, params=api_params)

        if not members_data:
            logger.info("No member data found for the specified criteria")
            logger.info("This is not an error - no ID card file will be generated")
            return None

        return members_data

    def _generate_and_validate_file(
        self, members_data: List[Dict], local_file_path: str
    ) -> bool:
        """
        Generate file and validate if generation was successful.

        Args:
            members_data: List of member records
            local_file_path: Path where file should be generated

        Returns:
            True if file generated successfully, False otherwise
        """
        logger.info(f"Generating ID card file with {len(members_data)} members")
        generated_file = self.generate_file(members_data, local_file_path)

        if not generated_file:
            logger.error("File generation failed")
            return False

        logger.info(f"File generated successfully: {generated_file}")
        return True

    def _handle_file_delivery(self, local_file_path: str, filename: str) -> None:
        """
        Handle file delivery based on environment.

        Args:
            local_file_path: Path to the local file
            filename: Name of the file
        """
        if self.api_env not in ["local"]:
            self._handle_file_uploads(local_file_path, filename)
        else:
            logger.info(f"Local environment - file saved at: {local_file_path}")


def run_nomi_idcard_job(group_id: Optional[str] = None):
    """
    Example function to run the Nomi ID card job.

    Args:
        group_id: Group ID to filter members

    Returns:
        True if successful, False otherwise
    """
    service = NomiIDCardService()

    success = service.process_idcard_file(group_id=group_id, api_params=None)

    return success


if __name__ == "__main__":
    run_nomi_idcard_job()
