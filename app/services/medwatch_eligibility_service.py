"""
MedWatch Eligibility Service

This service handles the generation and delivery of eligibility files for MedWatch.
It fetches member data from the API, transforms it according to MedWatch specifications,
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


class MedWatchEligibilityService:
    """Service for processing MedWatch eligibility files."""

    def __init__(self, config_path: str = None):
        """
        Initialize MedWatch eligibility service.

        Args:
            config_path: Path to layout configuration file
        """
        if config_path:
            self.config_path = config_path
        else:
            # Resolve path relative to this file's location
            service_dir = Path(__file__).parent.parent
            self.config_path = str(service_dir / "config" / "medwatch_layout.json")

        self.layout_config = self._load_layout_config()
        self.api_env = os.getenv(API_ENV, "production").lower()
        self.core_api_base_url = os.getenv("COREAPI_BASE_URL", "http://localhost:3000")
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.secrets_manager = SecretsManagerUtils()
        self.sftp_client = None
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)

    def _load_layout_config(self) -> Dict:
        """Load the MedWatch eligibility layout configuration."""
        try:
            with open(self.config_path, "r") as file:
                return json.load(file)
        except FileNotFoundError:
            logger.error(f"Layout config file not found: {self.config_path}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in layout config: {e}")
            raise

    def _initialize_fetch_params(self, group_id: str, params: Optional[Dict]) -> Dict:
        """
        Initialize and prepare API parameters for fetching member data.

        Args:
            group_id: Group ID to filter members
            params: Additional API parameters

        Returns:
            Prepared parameters dictionary
        """
        if params is None:
            params = {}

        params["group_id"] = group_id

        # Set default date_from and date_to to system date if not provided
        if "date_from" not in params:
            params["date_from"] = datetime.now().strftime("%Y-%m-%d")
            logger.info(
                f"date_from not provided, using system date: {params['date_from']}"
            )

        if "date_to" not in params:
            params["date_to"] = datetime.now().strftime("%Y-%m-%d")
            logger.info(f"date_to not provided, using system date: {params['date_to']}")

        if "limit" not in params:
            params["limit"] = 1000  # Default page size

        return params

    def _should_stop_pagination(
        self,
        current_page: int,
        total_pages: Optional[int],
        page_members: List[Dict],
        page_limit: int,
    ) -> bool:
        """
        Determine if pagination should stop based on current state.

        Args:
            current_page: Current page number
            total_pages: Total number of pages (if known)
            page_members: Members fetched in current page
            page_limit: Expected page size limit

        Returns:
            True if pagination should stop, False otherwise
        """
        # Safety check to prevent infinite loops
        if current_page > 1000:
            logger.warning("Reached safety limit of 1000 pages, stopping pagination")
            return True

        # Check if we've reached the last page
        if total_pages and current_page >= total_pages:
            logger.info(f"Reached last page ({current_page}/{total_pages})")
            return True

        # Check if current page has fewer records than limit (indicates last page)
        if len(page_members) < page_limit:
            logger.info(
                f"Page {current_page} has {len(page_members)} records "
                f"(less than limit {page_limit}), indicating last page"
            )
            return True

        return False

    def fetch_member_data(
        self, group_id: str = "MHR1", params: Dict = None
    ) -> List[Dict]:
        """
        Fetch member data from API with pagination support to get all records.

        Args:
            group_id: Group ID to filter members
            params: Additional API parameters

        Returns:
            List of member records
        """
        try:
            all_members = []
            current_page = 1
            total_pages = None

            params = self._initialize_fetch_params(group_id, params)
            logger.info(f"Starting to fetch member data for group_id: {group_id}")

            while True:
                params["page"] = current_page
                logger.info(
                    f"Fetching page {current_page} with limit {params['limit']}"
                )

                data = self.rest_client.fetch_data(
                    "eligibility/medwatch/", params=params
                )

                if not isinstance(data, dict):
                    logger.warning(
                        f"Unexpected API response format on page {current_page}"
                    )
                    break

                page_members = data.get("data", [])
                pagination_info = data.get("pagination", {})

                if not page_members:
                    logger.info(f"No member data found on page {current_page}")
                    break

                all_members.extend(page_members)

                # Log progress
                total_records = pagination_info.get("total", "unknown")
                logger.info(
                    f"Fetched {len(page_members)} members from page {current_page}. "
                    f"Total so far: {len(all_members)}/{total_records}"
                )

                # Update total pages on first iteration
                if total_pages is None:
                    total_pages = pagination_info.get("pages", 1)
                    logger.info(f"Total pages to process: {total_pages}")

                # Check if we should stop pagination
                page_limit = pagination_info.get("limit", params.get("limit", 1000))
                if self._should_stop_pagination(
                    current_page, total_pages, page_members, page_limit
                ):
                    break

                current_page += 1

            logger.info(
                f"Completed fetching member data. Total members retrieved: {len(all_members)} "
                f"from {current_page} pages"
            )

            return all_members

        except Exception as e:
            logger.error(f"Error fetching member data: {e}")
            return []

    def _transform_date_field(self, value: Any) -> str:
        """
        Transform date values to MedWatch format (YYYYMMDD).

        Args:
            value: Date value to transform

        Returns:
            Formatted date string
        """
        if not value:
            return ""

        try:
            if isinstance(value, str):
                # Try to parse various date formats
                for fmt in ["%Y-%m-%d", "%m/%d/%Y", "%Y%m%d", "%Y-%m-%d %H:%M:%S"]:
                    try:
                        date_obj = datetime.strptime(value, fmt)
                        return date_obj.strftime("%Y%m%d")
                    except ValueError:
                        continue
            elif hasattr(value, "strftime"):
                return value.strftime("%Y%m%d")
        except Exception as e:
            logger.warning(f"Error transforming date field {value}: {e}")

        return ""

    def _transform_phone_field(self, value: Any) -> str:
        """
        Transform phone numbers for MedWatch (allows extensions).

        Args:
            value: Phone value to transform

        Returns:
            Formatted phone string
        """
        if not value:
            return ""

        # MedWatch allows phone numbers with extensions, so preserve the format
        phone_str = str(value).strip()

        # Return as-is since MedWatch accepts various phone formats
        return phone_str

    def _transform_boolean_field(self, value: Any) -> str:
        """
        Transform boolean values to MedWatch format (0 or 1).

        Args:
            value: Boolean value to transform

        Returns:
            "0", "1", or ""
        """
        if value is None or value == "":
            return ""

        # Handle different boolean representations
        if isinstance(value, bool):
            return "1" if value else "0"
        elif isinstance(value, (int, float)):
            if value == 1:
                return "1"
            elif value == 0:
                return "0"
            else:
                return ""
        elif isinstance(value, str):
            value_lower = value.lower().strip()
            if value_lower in ["true", "yes", "1", "t", "y"]:
                return "1"
            elif value_lower in ["false", "no", "0", "f", "n"]:
                return "0"
            else:
                return ""

        return ""

    def _apply_transformations(self, data: Dict, field_name: str, value: Any) -> str:
        """
        Apply field-specific transformations based on layout configuration.

        Args:
            data: Source data dictionary
            field_name: Name of the field being transformed
            value: Value to transform

        Returns:
            Transformed value as string
        """
        transformations = self.layout_config.get("transformations", {})

        if field_name in transformations.get("date_fields", []):
            transformed = self._transform_date_field(value)
        elif field_name in transformations.get("phone_fields", []):
            transformed = self._transform_phone_field(value)
        elif field_name in transformations.get("boolean_fields", []):
            transformed = self._transform_boolean_field(value)
        else:
            # Default string conversion with null handling
            if value is None:
                transformed = ""
            elif isinstance(value, str):
                transformed = value.strip()
            else:
                transformed = str(value)

        # Validate and truncate if necessary
        field_mappings = self.layout_config.get("field_mappings", {})
        field_config = field_mappings.get(field_name, {})
        max_length = field_config.get("max_length")

        if max_length and len(transformed) > max_length:
            logger.warning(
                f"Field {field_name} exceeds max length {max_length}. "
                f"Truncating from {len(transformed)} to {max_length} characters"
            )
            transformed = transformed[:max_length]

        return transformed

    def _map_member_data(self, member_data: Dict) -> Dict:
        """
        Map API data to MedWatch eligibility format.

        Args:
            member_data: Source member data from API

        Returns:
            Mapped data dictionary
        """
        mapped_data = {}
        field_mappings = self.layout_config.get("field_mappings", {})

        for medwatch_field, mapping_config in field_mappings.items():
            source_field = mapping_config.get("source")
            default_value = mapping_config.get("default", "")

            # Get value from source data
            raw_value = member_data.get(source_field)

            # Use default if no value found
            if raw_value is None or raw_value == "":
                value = default_value
            else:
                value = raw_value

            # Apply transformations
            mapped_data[medwatch_field] = self._apply_transformations(
                member_data, medwatch_field, value
            )

        return mapped_data

    def _validate_required_fields(
        self, mapped_data: Dict, member_id: str = "Unknown"
    ) -> bool:
        """
        Validate that required fields are present.

        Args:
            mapped_data: Mapped member data
            member_id: Member ID for logging purposes

        Returns:
            True if all required fields are present, False otherwise
        """
        field_mappings = self.layout_config.get("field_mappings", {})
        missing_fields = []

        for medwatch_field, mapping_config in field_mappings.items():
            if mapping_config.get("required", False):
                # Check if field exists and is not None or empty string
                # Note: "0" is a valid value, so we check explicitly for None and ""
                value = mapped_data.get(medwatch_field)
                if value is None or value == "":
                    missing_fields.append(medwatch_field)

        if missing_fields:
            logger.warning(
                f"Member {member_id}: Missing required fields: {missing_fields}"
            )
            return False

        return True

    def get_required_fields(self) -> List[str]:
        """
        Get list of all required fields from layout configuration.

        Returns:
            List of required field names
        """
        field_mappings = self.layout_config.get("field_mappings", {})
        required_fields = []

        for medwatch_field, mapping_config in field_mappings.items():
            if mapping_config.get("required", False):
                source_field = mapping_config.get("source")
                required_fields.append(
                    {
                        "output_field": medwatch_field,
                        "source_field": source_field,
                        "max_length": mapping_config.get("max_length"),
                        "field_type": mapping_config.get("field_type"),
                    }
                )

        return required_fields

    def generate_pipe_delimited_file(
        self, members_data: List[Dict], output_path: str
    ) -> str:
        """
        Generate pipe-delimited file from member data.

        Args:
            members_data: List of member data dictionaries
            output_path: Path where file should be saved

        Returns:
            Path to generated file
        """
        try:
            # Get field names in order
            field_mappings = self.layout_config.get("field_mappings", {})
            headers = list(field_mappings.keys())
            delimiter = self.layout_config.get("delimiter", "|")

            with open(output_path, "w", encoding="utf-8") as file:
                # Write header if configured
                if self.layout_config.get("hasHeader", True):
                    file.write(delimiter.join(headers) + "\n")

                valid_members = 0
                for member in members_data:
                    mapped_member = self._map_member_data(member)
                    member_id = member.get("MemberId", "Unknown")

                    if self._validate_required_fields(mapped_member, member_id):
                        # Write data row
                        row_values = [mapped_member.get(field, "") for field in headers]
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
            logger.error(f"Error generating pipe-delimited file: {e}")
            raise

    def _generate_filename(self, date_str: str = None) -> str:
        """
        Generate filename based on MedWatch's naming convention and environment.

        Args:
            date_str: Date string for filename (YYYYMMDD format)

        Returns:
            Generated filename
        """
        if not date_str:
            date_str = datetime.now().strftime("%Y%m%d")

        file_config = self.layout_config.get(
            "fileNameTemplate", "medwatch_eligibility_{environment}_{date}"
        )

        # Determine environment suffix (QA uses TEST like DEV)
        environment = (
            "TEST" if self.api_env in ["development", "qa", "local"] else "PROD"
        )

        filename = file_config.format(environment=environment, date=date_str)

        # Add .txt extension if not present
        if not filename.endswith(".txt"):
            filename += ".txt"

        logger.info(f"Generated filename: {filename} (Environment: {self.api_env})")
        return filename

    def _upload_to_s3(self, local_file_path: str, filename: str) -> bool:
        """
        Upload the generated file to S3.

        Args:
            local_file_path: Path to local file
            filename: Name of the file

        Returns:
            True if successful, False otherwise
        """
        try:
            if not self.s3_bucket:
                logger.warning(
                    "S3_BUCKET environment variable not set, skipping S3 upload"
                )
                return False

            # Create S3 key with medwatch/eligibility/ prefix
            s3_key = f"medwatch/eligibility/{filename}"

            logger.info(
                f"Uploading file to S3: {local_file_path} -> s3://{self.s3_bucket}/{s3_key}"
            )

            # Initialize S3 utility
            s3_util = S3Utils(bucket_name=self.s3_bucket)

            # Prepare metadata
            metadata = {
                "environment": self.api_env,
                "upload_timestamp": datetime.now().isoformat(),
                "vendor": "medwatch",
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

    def _initialize_sftp_client(self) -> None:
        """Initialize SFTP client using MedWatch vendor configuration and secrets manager."""
        try:
            # Get MedWatch vendor configuration
            vendor_config = get_vendor_sftp_config("medwatch")
            if not vendor_config:
                raise ValueError("MedWatch vendor configuration not found")

            # Get secrets from AWS Secrets Manager
            secret_name = vendor_config["secret_name"]
            logger.info(f"Retrieving MedWatch SFTP secrets: {secret_name}")

            secrets_data = self.secrets_manager.get_secret(secret_name)
            if "error" in secrets_data:
                raise SFTPError(
                    f"Failed to retrieve MedWatch SFTP secrets: {secrets_data['error']}"
                )

            # Validate that we have the required credentials
            # MedWatch uses password authentication (private_key field is empty)
            private_key_field = vendor_config["secret_keys"].get("private_key", "")
            password_field = vendor_config["secret_keys"].get("password", "password")

            # Check if using password or private key authentication
            use_password = not private_key_field or private_key_field == ""

            if use_password:
                # Validate password exists
                if not secrets_data.get(password_field):
                    raise SFTPError(
                        f"MedWatch password '{password_field}' not found in secrets"
                    )
                logger.info("MedWatch SFTP will use password authentication")
            else:
                # Validate private key exists
                if not secrets_data.get(private_key_field):
                    raise SFTPError(
                        f"MedWatch private key '{private_key_field}' not found in secrets"
                    )
                logger.info("MedWatch SFTP will use private key authentication")

            # Log connection details for debugging (without exposing sensitive data)
            host = secrets_data.get(vendor_config["secret_keys"]["host"])
            username = secrets_data.get(vendor_config["secret_keys"]["username"])
            logger.info(
                f"MedWatch SFTP connection details - Host: {host}, Username: {username}"
            )

            # Create SFTP client using vendor configuration
            self.sftp_client = create_sftp_client_from_vendor_config(
                vendor_config, secrets_data
            )
            logger.info("MedWatch SFTP client initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize MedWatch SFTP client: {e}")
            raise

    def upload_to_sftp(self, local_file_path: str, remote_filename: str) -> bool:
        """
        Upload the generated file to SFTP server.

        Args:
            local_file_path: Path to local file
            remote_filename: Name for remote file

        Returns:
            True if successful, False otherwise
        """
        try:
            if not self.sftp_client:
                self._initialize_sftp_client()

            # Get vendor configuration for remote directory
            vendor_config = get_vendor_sftp_config("medwatch")
            sftp_settings = vendor_config["sftp_settings"]

            # Determine remote directory based on environment
            if self.api_env in ["development", "qa", "local"]:
                remote_directory = sftp_settings.get("remote_directory", "/test/")
            else:
                remote_directory = sftp_settings.get("remote_directory_prod", "/prod/")

            # Construct full remote path
            remote_path = f"{remote_directory.rstrip('/')}/{remote_filename}"

            logger.info(f"Uploading file to SFTP: {local_file_path} -> {remote_path}")

            # Upload file using SFTP client with better error handling
            try:
                with self.sftp_client:
                    success = self.sftp_client.upload_file(local_file_path, remote_path)

                if success:
                    logger.info(
                        f"Successfully uploaded file to MedWatch SFTP: {remote_path}"
                    )
                    return True
                else:
                    logger.error("MedWatch SFTP upload returned False")
                    return False

            except Exception as upload_error:
                # Check if it's a connection/network error
                error_msg = str(upload_error).lower()
                if any(
                    keyword in error_msg
                    for keyword in ["connection", "timeout", "10060", "network", "host"]
                ):
                    logger.error(
                        f"MedWatch SFTP connection/network error: {upload_error}"
                    )
                    logger.error(
                        "This may indicate IP whitelisting issues or network connectivity problems"
                    )
                    logger.error("Please verify:")
                    logger.error("1. Your IP address is whitelisted with MedWatch")
                    logger.error("2. Network connectivity to MedWatch's SFTP servers")
                    logger.error("3. Firewall settings allow outbound SFTP connections")
                else:
                    logger.error(f"MedWatch SFTP upload error: {upload_error}")
                raise

        except Exception as e:
            logger.error(f"Error uploading file to MedWatch SFTP: {e}")
            return False

    def process_eligibility_file(
        self,
        group_id: str = "MHR1",
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        api_params: Optional[Dict] = None,
        output_dir: str = "temp",
    ) -> bool:
        """
        Main method to process eligibility file generation.

        Args:
            group_id: Group ID to filter members
            date_from: Start date filter (YYYY-MM-DD format). Defaults to system date if not provided.
            date_to: End date filter (YYYY-MM-DD format). Defaults to system date if not provided.
            api_params: Additional API parameters
            output_dir: Directory for output files

        Returns:
            True if successful, False otherwise
        """
        try:
            # Initialize api_params if None
            if api_params is None:
                api_params = {}

            # Add date_from and date_to to api_params if provided
            if date_from:
                api_params["date_from"] = date_from
                logger.info(f"Using provided date_from: {date_from}")

            if date_to:
                api_params["date_to"] = date_to
                logger.info(f"Using provided date_to: {date_to}")

            # Create output directory if it doesn't exist
            Path(output_dir).mkdir(parents=True, exist_ok=True)

            # Generate filename with MedWatch's convention
            date_str = datetime.now().strftime("%Y%m%d")
            filename = self._generate_filename(date_str)
            local_file_path = f"{output_dir}/{filename}"

            # Fetch member data from API
            logger.info(f"Fetching member data for group_id: {group_id}")
            members_data = self.fetch_member_data(group_id, api_params)

            if not members_data:
                logger.info("No member data found for the specified criteria")
                logger.info(
                    "This is not an error - no eligibility file will be generated"
                )
                return True

            # Generate pipe-delimited file
            logger.info(f"Generating pipe-delimited file: {local_file_path}")
            file_path = self.generate_pipe_delimited_file(members_data, local_file_path)

            # Handle different environments
            if self.api_env in ["local"]:
                logger.info(f"Local environment detected ({self.api_env})")
                logger.info(
                    f"Skipping SFTP upload - file saved locally: {local_file_path}"
                )
                logger.info(
                    "MedWatch eligibility file generated successfully (local mode)"
                )
                return True
            else:
                # For non-local environments, upload to both S3 and SFTP
                upload_results = []

                # Upload to S3
                logger.info("Uploading file to S3")
                s3_success = self._upload_to_s3(file_path, filename)
                upload_results.append(("S3", s3_success))

                # Upload to SFTP (production only)
                is_production = self.api_env == PROD_API_ENV
                if is_production:
                    logger.info("Uploading file to SFTP")
                    sftp_success = self.upload_to_sftp(file_path, filename)
                    upload_results.append(("SFTP", sftp_success))
                else:
                    logger.info(
                        f"Skipping SFTP upload in '{self.api_env}' environment (production only)"
                    )

                # Log results
                successful_uploads = [
                    name for name, success in upload_results if success
                ]
                failed_uploads = [
                    name for name, success in upload_results if not success
                ]

                if successful_uploads:
                    logger.info(
                        f"Successfully uploaded to: {', '.join(successful_uploads)}"
                    )

                if failed_uploads:
                    logger.error(f"Failed to upload to: {', '.join(failed_uploads)}")

                # Consider the process successful if at least one upload succeeded
                overall_success = len(successful_uploads) > 0

                if overall_success:
                    logger.info("MedWatch eligibility file processed successfully")
                    # Clean up local file after successful upload(s)
                    Path(local_file_path).unlink()
                    return True
                else:
                    logger.error("All upload methods failed")
                    return False

        except Exception as e:
            logger.error(f"Error processing eligibility file: {e}")
            return False


# Example usage function
def run_medwatch_eligibility_job(
    group_id: str = "MHR1",
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
):
    """
    Example function to run the MedWatch eligibility job.

    Args:
        group_id: Group ID to filter members (default: "MHR1")
        date_from: Start date filter in YYYY-MM-DD format. Defaults to system date if not provided.
        date_to: End date filter in YYYY-MM-DD format. Defaults to system date if not provided.

    Returns:
        True if successful, False otherwise

    Examples:
        # Use system date for both date_from and date_to
        run_medwatch_eligibility_job(group_id="BVHC")

        # Use specific date range
        run_medwatch_eligibility_job(group_id="BVHC", date_from="2024-01-01", date_to="2024-12-31")
    """
    service = MedWatchEligibilityService()

    # Process the file with provided parameters
    success = service.process_eligibility_file(
        group_id=group_id, date_from=date_from, date_to=date_to, api_params=None
    )

    return success


if __name__ == "__main__":
    # Example: Run with system date (default)
    # run_medwatch_eligibility_job(group_id="BVHC")

    # Example: Run with specific date range
    # run_medwatch_eligibility_job(group_id="BVHC", date_from="2024-01-01", date_to="2024-12-31")

    run_medwatch_eligibility_job()
