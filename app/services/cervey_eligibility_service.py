"""
Cervey Eligibility Service.

This service handles the generation and delivery of eligibility files for Cervey.
"""

import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

from app.utils.rest_client import RestClient
from app.utils.sftp_util import create_sftp_client_from_vendor_config, SFTPError
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.s3util import S3Utils
from app.utils.cervey_eligibility_generator import CerveyEligibilityGenerator
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import API_ENV, ENV_S3_BUCKET, PROD_API_ENV
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class CerveyEligibilityService:
    """Service for generating and delivering Cervey eligibility files"""

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize Cervey eligibility service.

        Args:
            config_path: Path to layout configuration file
        """
        self.config_path = config_path or "app/config/cervey_eligibility_layout.json"
        self.generator = CerveyEligibilityGenerator(self.config_path)
        self.api_env = os.getenv(API_ENV, "production").lower()
        self.core_api_base_url = os.getenv("COREAPI_BASE_URL", "http://localhost:3000")
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.secrets_manager = SecretsManagerUtils()
        self.sftp_client = None
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)

        logger.info(
            f"Initialized CerveyEligibilityService (Environment: {self.api_env})"
        )

    def _build_api_params(
        self, group_id: Optional[str], params: Optional[Dict]
    ) -> Dict:
        """
        Build API parameters with optional filters.

        Args:
            group_id: Group ID to filter members
            params: Additional API parameters

        Returns:
            Dictionary of API parameters
        """
        api_params = params if params is not None else {}

        # Add optional filters
        if group_id:
            api_params["group_id"] = group_id

        # Set default page size
        if "limit" not in api_params:
            api_params["limit"] = 1000

        return api_params

    def _fetch_page(self, params: Dict, current_page: int) -> Optional[Dict]:
        """
        Fetch a single page of member data.

        Args:
            params: API parameters
            current_page: Current page number

        Returns:
            API response data or None if invalid
        """
        params["page"] = current_page
        logger.info(f"Fetching page {current_page} with limit {params['limit']}")

        data = self.rest_client.fetch_data("eligibility/cervey", params=params)

        if not isinstance(data, dict):
            logger.warning(f"Unexpected API response format on page {current_page}")
            return None

        return data

    def _should_continue_pagination(
        self, pagination_info: Dict, current_page: int
    ) -> bool:
        """
        Determine if pagination should continue.

        Args:
            pagination_info: Pagination metadata from API
            current_page: Current page number

        Returns:
            True if more pages exist, False otherwise
        """
        has_next = pagination_info.get("has_next", False)
        total_pages = pagination_info.get("total_pages", 1)
        return has_next and current_page < total_pages

    def fetch_member_data(
        self, group_id: Optional[str] = None, params: Optional[Dict] = None
    ) -> List[Dict]:
        """
        Fetch member data from API with pagination support.

        Args:
            group_id: Group ID to filter members (optional)
            params: Additional API parameters

        Returns:
            List of member records from all pages
        """
        try:
            api_params = self._build_api_params(group_id, params)

            logger.info(f"Fetching member data (group_id: {group_id or 'None'})")

            all_members = []
            current_page = 1

            while True:
                data = self._fetch_page(api_params, current_page)
                if data is None:
                    break

                page_members = data.get("data", [])
                if not page_members:
                    logger.info(f"No member data found on page {current_page}")
                    break

                all_members.extend(page_members)

                pagination_info = data.get("pagination", {})
                total_records = pagination_info.get("total", "unknown")
                logger.info(
                    f"Fetched {len(page_members)} members from page {current_page}. "
                    f"Total so far: {len(all_members)}/{total_records}"
                )

                if not self._should_continue_pagination(pagination_info, current_page):
                    total_pages = pagination_info.get("total_pages", current_page)
                    logger.info(
                        f"Completed fetching all pages. Total pages: {total_pages}"
                    )
                    break

                current_page += 1

            logger.info(
                f"Successfully fetched {len(all_members)} total members across {current_page} page(s)"
            )
            return all_members

        except Exception as e:
            logger.error(f"Error fetching member data: {e}")
            return []

    def _initialize_sftp_client(self) -> None:
        """Initialize SFTP client using Cervey vendor configuration and secrets manager."""
        try:
            # Get Cervey vendor configuration
            vendor_config = get_vendor_sftp_config("cervey")
            if not vendor_config:
                raise SFTPError("Cervey vendor configuration not found")

            # Get secrets from AWS Secrets Manager
            secret_name = vendor_config["secret_name"]
            logger.info(f"Retrieving Cervey SFTP secrets: {secret_name}")

            secrets_data = self.secrets_manager.get_secret(secret_name)
            if "error" in secrets_data:
                raise SFTPError(
                    f"Failed to retrieve Cervey SFTP secrets: {secrets_data['error']}"
                )

            # Log connection details for debugging (without exposing sensitive data)
            host = secrets_data.get(vendor_config["secret_keys"]["host"])
            username = secrets_data.get(vendor_config["secret_keys"]["username"])
            logger.info(
                f"Cervey SFTP connection details - Host: {host}, Username: {username}"
            )

            # Create SFTP client using vendor configuration
            self.sftp_client = create_sftp_client_from_vendor_config(
                vendor_config, secrets_data
            )
            logger.info("Cervey SFTP client initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize Cervey SFTP client: {e}")
            raise

    def upload_to_sftp(self, local_file_path: str, remote_filename: str) -> bool:
        """
        Upload the generated file to SFTP server.

        Args:
            local_file_path: Path to local file
            remote_filename: Remote filename

        Returns:
            True if upload successful, False otherwise
        """
        try:
            if not self.sftp_client:
                self._initialize_sftp_client()

            # Get vendor configuration for remote directory
            vendor_config = get_vendor_sftp_config("cervey")
            sftp_settings = vendor_config["sftp_settings"]

            # Determine remote directory based on environment
            if self.api_env in ["development", "qa", "local"]:
                remote_directory = sftp_settings.get(
                    "remote_directory", "/ClaimsSupport/Eligibility"
                )
            else:
                remote_directory = sftp_settings.get(
                    "remote_directory_prod", "/ClaimsSupport/Eligibility"
                )

            # Construct full remote path
            remote_path = f"{remote_directory.rstrip('/')}/{remote_filename}"

            logger.info(f"Uploading file to SFTP: {local_file_path} -> {remote_path}")

            # Upload file using SFTP client with better error handling
            try:
                with self.sftp_client:
                    success = self.sftp_client.upload_file(local_file_path, remote_path)

                if success:
                    logger.info(
                        f"Successfully uploaded file to Cervey SFTP: {remote_path}"
                    )
                    return True
                else:
                    logger.error("Cervey SFTP upload returned False")
                    return False

            except Exception as upload_error:
                # Check if it's a connection/network error
                error_msg = str(upload_error).lower()
                if any(
                    keyword in error_msg
                    for keyword in ["connection", "timeout", "10060", "network", "host"]
                ):
                    logger.error(
                        f"Cervey SFTP connection/network error: {upload_error}"
                    )
                    logger.error(
                        "This may indicate IP whitelisting issues or network connectivity problems"
                    )
                    logger.error("Please verify:")
                    logger.error("1. Your IP address is whitelisted with Cervey")
                    logger.error("2. Network connectivity to Cervey's SFTP servers")
                    logger.error("3. Firewall settings allow outbound SFTP connections")
                else:
                    logger.error(f"Cervey SFTP upload error: {upload_error}")
                raise

        except Exception as e:
            logger.error(f"Error uploading file to Cervey SFTP: {e}")
            return False

    def _generate_file_path(self, output_dir: str) -> Tuple[str, str]:
        """
        Generate file path and filename.

        Args:
            output_dir: Output directory

        Returns:
            Tuple of (local_file_path, filename)
        """
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        date_str = now.strftime("%m%d%Y")
        timestamp_str = now.strftime("%H%M%S")
        filename = self.generator.generate_filename(date_str, timestamp_str)
        local_file_path = f"{output_dir}/{filename}"
        return local_file_path, filename

    def _handle_upload_results(
        self, upload_results: List[Tuple[str, bool]], local_file_path: str
    ) -> bool:
        """
        Process upload results and determine overall success.

        Args:
            upload_results: List of (upload_name, success) tuples
            local_file_path: Path to local file for cleanup

        Returns:
            True if at least one upload succeeded, False otherwise
        """
        successful_uploads = [name for name, success in upload_results if success]
        failed_uploads = [name for name, success in upload_results if not success]

        if successful_uploads:
            logger.info(f"Successfully uploaded to: {', '.join(successful_uploads)}")

        if failed_uploads:
            logger.error(f"Failed to upload to: {', '.join(failed_uploads)}")

        overall_success = len(successful_uploads) > 0

        if overall_success:
            logger.info("Cervey eligibility file processed successfully")
            Path(local_file_path).unlink()
            return True

        logger.error("All upload methods failed")
        return False

    def _perform_uploads(self, local_file_path: str, filename: str) -> bool:
        """
        Perform S3 and SFTP uploads and handle results.

        Args:
            local_file_path: Path to local file
            filename: Name of the file

        Returns:
            True if at least one upload succeeded, False otherwise
        """
        upload_results = []

        logger.info("Uploading file to S3")
        s3_success = self._upload_to_s3(local_file_path, filename)
        upload_results.append(("S3", s3_success))

        is_production = self.api_env == PROD_API_ENV
        if is_production:
            logger.info("Uploading file to SFTP")
            sftp_success = self.upload_to_sftp(local_file_path, filename)
            upload_results.append(("SFTP", sftp_success))
        else:
            logger.info(
                f"Skipping SFTP upload in '{self.api_env}' environment (production only)"
            )

        return self._handle_upload_results(upload_results, local_file_path)

    def _upload_to_s3(self, local_file_path: str, filename: str) -> bool:
        """
        Upload the generated file to S3.

        Args:
            local_file_path: Path to local file
            filename: Filename for S3 key

        Returns:
            True if upload successful, False otherwise
        """
        try:
            if not self.s3_bucket:
                logger.warning(
                    "S3_BUCKET environment variable not set, skipping S3 upload"
                )
                return False

            # Create S3 key with cervey/eligibility/ prefix
            s3_key = f"cervey/eligibility/{filename}"

            logger.info(
                f"Uploading file to S3: {local_file_path} -> s3://{self.s3_bucket}/{s3_key}"
            )

            # Initialize S3 utility
            s3_util = S3Utils(bucket_name=self.s3_bucket)

            # Prepare metadata
            metadata = {
                "environment": self.api_env,
                "upload_timestamp": datetime.now().isoformat(),
                "vendor": "cervey",
                "file_type": "eligibility",
            }

            # Upload file with metadata
            s3_url = s3_util.upload_file_with_metadata(
                local_file_path=local_file_path,
                bucket=self.s3_bucket,
                s3_key=s3_key,
                metadata=metadata,
            )

            logger.info(f"Successfully uploaded file to S3: {s3_url}")
            return True

        except Exception as e:
            logger.error(f"Error uploading file to S3: {e}")
            return False

    def process_eligibility_file(
        self,
        group_id: Optional[str] = None,
        api_params: Optional[Dict] = None,
        output_dir: str = "temp",
    ) -> bool:
        """
        Main method to process eligibility file generation.

        Args:
            group_id: Group ID to filter members (optional)
            api_params: Additional API parameters
            output_dir: Output directory for generated file

        Returns:
            True if processing successful, False otherwise
        """
        try:
            # Generate file path and filename
            local_file_path, filename = self._generate_file_path(output_dir)

            # Fetch member data from API (no date filtering)
            logger.info(
                f"Fetching member data (no date filtering, group_id: {group_id or 'None'})"
            )
            members_data = self.fetch_member_data(group_id, api_params)

            if not members_data:
                logger.warning("No member data received from API")
                return False

            # Generate Excel file
            logger.info(f"Generating Excel file: {local_file_path}")
            result = self.generator.generate_file(members_data, local_file_path)

            if not result.get("success"):
                logger.error(f"Failed to generate file: {result.get('error')}")
                return False

            logger.info(f"File generated successfully: {result.get('filename')}")
            logger.info(
                f"Records processed: {result.get('records_processed')}/{result.get('total_input_records')}"
            )

            # Handle different environments
            if self.api_env in ["local"]:
                logger.info(f"Local environment detected ({self.api_env})")
                logger.info(
                    f"Skipping SFTP upload - file saved locally: {local_file_path}"
                )
                logger.info(
                    "Cervey eligibility file generated successfully (local mode)"
                )
                return True

            # For non-local environments, perform uploads
            return self._perform_uploads(local_file_path, filename)

        except Exception as e:
            logger.error(f"Error processing eligibility file: {e}")
            return False


def run_cervey_eligibility_job():
    """
    Example function to run the Cervey eligibility job.
    Processes all eligibility data without date filtering.
    """
    service = CerveyEligibilityService()

    # Process the file (no date filtering)
    success = service.process_eligibility_file(api_params=None)

    return success


if __name__ == "__main__":
    run_cervey_eligibility_job()
