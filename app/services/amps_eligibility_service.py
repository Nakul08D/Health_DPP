import json
import csv
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

from app.utils.rest_client import RestClient
from app.utils.sftp_util import SFTPUtil, create_sftp_client_from_vendor_config
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.s3util import S3Utils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import API_ENV, ENV_S3_BUCKET, PROD_API_ENV

logger = logging.getLogger(__name__)


class AMPSEligibilityService:
    def __init__(self, config_path: str = None):
        self.config_path = config_path or "app/config/amps_eligibility_layout.json"
        self.layout_config = self._load_layout_config()
        self.api_env = os.getenv(API_ENV, "production").lower()
        self.core_api_base_url = os.getenv("COREAPI_BASE_URL", "http://localhost:3000")
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.secrets_manager = SecretsManagerUtils()
        self.sftp_client = None
        # Store the S3 bucket value from environment at initialization
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)

    def _load_layout_config(self) -> Dict:
        """Load the AMPS eligibility layout configuration."""
        try:
            with open(self.config_path, "r") as file:
                return json.load(file)
        except FileNotFoundError:
            logger.error(f"Layout config file not found: {self.config_path}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in layout config: {e}")
            raise

    def fetch_member_data(self, params: Dict = None) -> List[Dict]:
        """Fetch member data from API with pagination support to get all records."""
        try:
            all_members = []
            current_page = 1
            total_pages = None

            # Initialize params if not provided
            if params is None:
                params = {}

            logger.info(f"Starting to fetch member data with parameters: {params}")

            # Validate date parameters if provided
            date_params = [
                "effective_date_from",
                "effective_date_to",
                "term_date_from",
                "term_date_to",
            ]
            for date_param in date_params:
                if date_param in params and params[date_param]:
                    # Validate date format (YYYY-MM-DD)
                    date_value = params[date_param]
                    try:
                        datetime.strptime(date_value, "%Y-%m-%d")
                        logger.info(f"Using date filter {date_param}: {date_value}")
                    except ValueError:
                        logger.warning(
                            f"Invalid date format for {date_param}: {date_value}. Expected YYYY-MM-DD format."
                        )
                        # Remove invalid date parameter
                        del params[date_param]

            while True:
                # Set current page in params
                params["page"] = current_page

                # Use a reasonable page size if not specified (max 10000 per API spec)
                if "limit" not in params:
                    params["limit"] = (
                        1000  # Default page size, increased from 100 for efficiency
                    )
                else:
                    # Ensure limit doesn't exceed API maximum
                    params["limit"] = min(params["limit"], 10000)

                logger.info(
                    f"Fetching page {current_page} with limit {params['limit']}"
                )

                # Use rest_client fetch_data method
                data = self.rest_client.fetch_data(
                    "eligibility/amps-eligibility/", params=params
                )

                if not isinstance(data, dict):
                    logger.warning(
                        f"Unexpected API response format on page {current_page}"
                    )
                    break

                # Extract member data from current page
                page_members = data.get("data", [])
                pagination_info = data.get("pagination", {})

                if not page_members:
                    logger.info(f"No member data found on page {current_page}")
                    break

                # Add members from current page to total collection
                all_members.extend(page_members)

                # Log progress
                current_count = len(all_members)
                total_records = pagination_info.get("total", "unknown")
                logger.info(
                    f"Fetched {len(page_members)} members from page {current_page}. "
                    f"Total so far: {current_count}/{total_records}"
                )

                # Check if we've reached the last page
                if total_pages is None:
                    total_pages = pagination_info.get("pages", 1)
                    logger.info(f"Total pages to process: {total_pages}")

                # Break if we've processed all pages
                if current_page >= total_pages:
                    logger.info(f"Reached last page ({current_page}/{total_pages})")
                    break

                # Check if current page has fewer records than limit (indicates last page)
                page_limit = pagination_info.get("limit", params.get("limit", 1000))
                if len(page_members) < page_limit:
                    logger.info(
                        f"Page {current_page} has {len(page_members)} records (less than limit {page_limit}), "
                        f"indicating last page"
                    )
                    break

                # Move to next page
                current_page += 1

                # Safety check to prevent infinite loops
                if current_page > 1000:  # Reasonable upper limit
                    logger.warning(
                        f"Reached safety limit of 1000 pages, stopping pagination"
                    )
                    break

            # Log summary with date filters if applied
            date_filter_info = []
            for date_param in date_params:
                if date_param in params and params[date_param]:
                    date_filter_info.append(f"{date_param}={params[date_param]}")

            filter_summary = (
                f" with filters: {', '.join(date_filter_info)}"
                if date_filter_info
                else ""
            )
            logger.info(
                f"Completed fetching member data{filter_summary}. "
                f"Total members retrieved: {len(all_members)} from {current_page} pages"
            )

            return all_members

        except Exception as e:
            logger.error(f"Error fetching member data: {e}")
            return []

    def _transform_date_field(self, value: Any, format_type: str = "MM/DD/YYYY") -> str:
        """Transform date values to AMPS format (MM/DD/YYYY)."""
        if not value:
            return ""

        try:
            if isinstance(value, str):
                # Try to parse various date formats
                for fmt in ["%Y-%m-%d", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%Y%m%d"]:
                    try:
                        date_obj = datetime.strptime(value, fmt)
                        return date_obj.strftime("%m/%d/%Y")
                    except ValueError:
                        continue
            elif hasattr(value, "strftime"):
                return value.strftime("%m/%d/%Y")
        except Exception as e:
            logger.warning(f"Error transforming date field {value}: {e}")

        return ""

    def _transform_phone_field(self, value: Any) -> str:
        """Transform phone numbers for AMPS format."""
        if not value:
            return ""

        # Convert to string and remove all non-digit characters
        phone_str = str(value)
        phone_digits = "".join(filter(str.isdigit, phone_str))

        # Handle different phone number lengths
        if len(phone_digits) >= 10:
            # For AMPS, return the full phone number (up to 15 digits)
            return phone_digits[:15]
        elif len(phone_digits) > 0:
            # Return what we have if it's not empty
            return phone_digits

        return ""

    def _transform_gender_field(self, value: Any) -> str:
        """Transform gender values to AMPS format (M/F)."""
        if not value:
            return ""

        gender_str = str(value).upper().strip()

        # Map various gender representations to M/F
        if gender_str in ["M", "MALE"]:
            return "M"
        elif gender_str in ["F", "FEMALE"]:
            return "F"

        return ""

    def _transform_member_type_field(self, value: Any) -> str:
        """Transform member type values to AMPS format (P/D)."""
        if not value:
            return "P"  # Default to Primary

        member_type_str = str(value).upper().strip()

        # Map various member type representations to P/D
        if member_type_str in ["P", "PRIMARY", "SUBSCRIBER", "MAIN", "1"]:
            return "P"
        elif member_type_str in ["D", "DEPENDENT", "SPOUSE", "CHILD", "2"]:
            return "D"

        return "P"  # Default to Primary if unknown

    def _transform_zip_code_field(self, value: Any) -> str:
        """Transform ZIP code values to AMPS format (5 digits)."""
        if not value:
            return ""

        # Convert to string and remove all non-digit characters
        zip_str = str(value)
        zip_digits = "".join(filter(str.isdigit, zip_str))

        # Handle different ZIP code lengths
        if len(zip_digits) >= 5:
            # For AMPS, return exactly 5 digits
            return zip_digits[:5]
        elif len(zip_digits) > 0:
            # If less than 5 digits, pad with zeros (common for ZIP codes)
            return zip_digits.zfill(5)

        return ""

    def _validate_field_length(self, field_name: str, value: str) -> bool:
        """Validate field length according to configuration."""
        if not value:  # Empty values are generally acceptable
            return True

        validation_rules = self.layout_config.get("validation_rules", {})
        length_validations = validation_rules.get("length_validations", {})

        if field_name not in length_validations:
            return True  # No length validation defined

        field_validation = length_validations[field_name]
        value_len = len(str(value))

        # Check exact length
        if "exact_length" in field_validation:
            expected_len = field_validation["exact_length"]
            if value_len != expected_len:
                logger.warning(
                    f"Field {field_name} length mismatch. Expected: {expected_len}, Got: {value_len}, Value: {value}"
                )
                return False

        # Check max length
        if "max_length" in field_validation:
            max_len = field_validation["max_length"]
            if value_len > max_len:
                logger.warning(
                    f"Field {field_name} exceeds max length. Max: {max_len}, Got: {value_len}, Value: {value}"
                )
                return False

        return True

    def _apply_transformations(self, data: Dict, field_name: str, value: Any) -> str:
        """Apply field-specific transformations."""
        transformations = self.layout_config.get("transformations", {})

        if field_name in transformations.get("date_fields", []):
            transformed = self._transform_date_field(value)
        elif field_name in transformations.get("phone_fields", []):
            transformed = self._transform_phone_field(value)
        elif field_name == "GENDER":
            transformed = self._transform_gender_field(value)
        elif field_name == "MEMBER TYPE":
            transformed = self._transform_member_type_field(value)
        elif field_name == "ZIP CODE":
            transformed = self._transform_zip_code_field(value)
        elif field_name == "STATE":
            # Ensure state is uppercase and 2 characters
            if value is None:
                transformed = ""
            elif isinstance(value, str):
                transformed = value.strip().upper()[:2]
            else:
                transformed = str(value).upper()[:2]
        else:
            # Default string conversion with null handling
            if value is None:
                transformed = ""
            elif isinstance(value, str):
                transformed = value.strip()
            else:
                transformed = str(value)

        # Validate length after transformation
        if not self._validate_field_length(field_name, transformed):
            field_mappings = self.layout_config.get("field_mappings", {})
            field_config = field_mappings.get(field_name, {})

            if field_config.get("required", False):
                logger.error(f"Required field {field_name} failed length validation")
                # For required fields, try to truncate if it's a max_length issue
                validation_rules = self.layout_config.get("validation_rules", {})
                length_validations = validation_rules.get("length_validations", {})
                if (
                    field_name in length_validations
                    and "max_length" in length_validations[field_name]
                ):
                    max_len = length_validations[field_name]["max_length"]
                    transformed = transformed[:max_len]
                    logger.warning(
                        f"Truncated {field_name} to {max_len} characters: {transformed}"
                    )
            else:
                # For optional fields with length issues, truncate to max length if specified
                field_mappings = self.layout_config.get("field_mappings", {})
                field_config = field_mappings.get(field_name, {})
                if "max_length" in field_config:
                    max_len = field_config["max_length"]
                    if len(transformed) > max_len:
                        transformed = transformed[:max_len]
                        logger.info(
                            f"Truncated optional field {field_name} to {max_len} characters: {transformed}"
                        )

        return transformed

    def _map_member_data(self, member_data: Dict) -> Dict:
        """Map API data to AMPS eligibility format."""
        mapped_data = {}
        field_mappings = self.layout_config.get("field_mappings", {})

        for amps_field, mapping_config in field_mappings.items():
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
            mapped_data[amps_field] = self._apply_transformations(
                member_data, amps_field, value
            )

        return mapped_data

    def _validate_required_fields(self, mapped_data: Dict) -> bool:
        """Validate that required fields are present."""
        field_mappings = self.layout_config.get("field_mappings", {})
        missing_fields = []

        for amps_field, mapping_config in field_mappings.items():
            if mapping_config.get("required", False):
                if not mapped_data.get(amps_field):
                    missing_fields.append(amps_field)

        if missing_fields:
            logger.warning(f"Missing required fields: {missing_fields}")
            return False

        return True

    def generate_txt_file(self, members_data: List[Dict], output_path: str) -> str:
        """Generate pipe-delimited TXT file from member data."""
        headers = self.layout_config.get("headers", [])
        delimiter = self.layout_config.get("delimiter", "|")

        try:
            with open(output_path, "w", newline="", encoding="utf-8") as txtfile:
                writer = csv.DictWriter(
                    txtfile, fieldnames=headers, delimiter=delimiter
                )
                writer.writeheader()

                valid_members = 0
                for member in members_data:
                    mapped_member = self._map_member_data(member)

                    if self._validate_required_fields(mapped_member):
                        writer.writerow(mapped_member)
                        valid_members += 1
                    else:
                        logger.warning(
                            f"Skipping member due to validation errors: {member.get('member_id', 'Unknown')}"
                        )

                logger.info(
                    f"Generated TXT file with {valid_members} valid members out of {len(members_data)} total"
                )
                return output_path

        except Exception as e:
            logger.error(f"Error generating TXT file: {e}")
            raise

    def _initialize_sftp_client(self) -> None:
        """Initialize SFTP client using AMPS vendor configuration and secrets manager."""
        try:
            # Get AMPS vendor configuration
            vendor_config = get_vendor_sftp_config("amps")
            if not vendor_config:
                raise Exception("AMPS vendor configuration not found")

            # Get secrets from AWS Secrets Manager
            secret_name = vendor_config["secret_name"]
            logger.info(f"Retrieving AMPS SFTP secrets: {secret_name}")

            secrets_data = self.secrets_manager.get_secret(secret_name)
            if "error" in secrets_data:
                raise Exception(
                    f"Failed to retrieve AMPS SFTP secrets: {secrets_data['error']}"
                )

            # Log connection details for debugging (without exposing sensitive data)
            host = secrets_data.get(vendor_config["secret_keys"]["host"])
            username = secrets_data.get(vendor_config["secret_keys"]["username"])
            logger.info(
                f"AMPS SFTP connection details - Host: {host}, Username: {username}"
            )

            # Create SFTP client using vendor configuration
            self.sftp_client = create_sftp_client_from_vendor_config(
                vendor_config, secrets_data
            )
            logger.info("AMPS SFTP client initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize AMPS SFTP client: {e}")
            raise

    def upload_to_sftp(self, local_file_path: str, remote_filename: str) -> bool:
        """Upload the generated file to SFTP server."""
        try:
            if not self.sftp_client:
                self._initialize_sftp_client()

            # Get vendor configuration for remote directory
            vendor_config = get_vendor_sftp_config("amps")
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
                        f"Successfully uploaded file to AMPS SFTP: {remote_path}"
                    )
                    return True
                else:
                    logger.error("AMPS SFTP upload returned False")
                    return False

            except Exception as upload_error:
                # Check if it's a connection/network error
                error_msg = str(upload_error).lower()
                if any(
                    keyword in error_msg
                    for keyword in ["connection", "timeout", "10060", "network", "host"]
                ):
                    logger.error(f"AMPS SFTP connection/network error: {upload_error}")
                    logger.error(
                        "This may indicate IP whitelisting issues or network connectivity problems"
                    )
                    logger.error("Please verify:")
                    logger.error("1. Your IP address is whitelisted with AMPS")
                    logger.error("2. Network connectivity to AMPS's SFTP servers")
                    logger.error("3. Firewall settings allow outbound SFTP connections")
                else:
                    logger.error(f"AMPS SFTP upload error: {upload_error}")
                raise

        except Exception as e:
            logger.error(f"Error uploading file to AMPS SFTP: {e}")
            return False

    def _generate_filename(self, timestamp_str: str = None) -> str:
        """Generate filename based on AMPS's naming convention and environment."""
        if not timestamp_str:
            timestamp_str = datetime.now().strftime("%Y%m%d%H%M%S")

        file_config = self.layout_config.get("file_config", {})

        # Determine if this is a test environment (dev or qa use test naming)
        is_test = self.api_env in ["development", "qa", "local"]

        if is_test:
            pattern = file_config.get(
                "test_pattern", "QXA_Eligibility_TEST_{timestamp}.txt"
            )
        else:
            pattern = file_config.get(
                "production_pattern", "QXA_Eligibility_{timestamp}.txt"
            )

        filename = pattern.format(timestamp=timestamp_str)

        logger.info(
            f"Generated filename: {filename} (Environment: {self.api_env}, Test: {is_test})"
        )
        return filename

    def _upload_to_s3(self, local_file_path: str, filename: str) -> bool:
        """Upload the generated file to S3."""
        try:
            # Only skip S3 upload in local environment
            if self.api_env in ["local"]:
                logger.info("Local environment detected, skipping S3 upload")
                return (
                    True  # Return True for local environment as it's expected behavior
                )

            # Check if S3 bucket is configured - use the stored value
            if not self.s3_bucket:
                logger.warning(
                    "S3_BUCKET environment variable not set, skipping S3 upload"
                )
                return False

            # Create S3 key with amps/eligibility/ prefix
            s3_key = f"amps/eligibility/{filename}"

            logger.info(
                f"Uploading file to S3: {local_file_path} -> s3://{self.s3_bucket}/{s3_key}"
            )

            # Initialize S3 utility
            s3_util = S3Utils(bucket_name=self.s3_bucket)

            # Prepare metadata
            metadata = {
                "environment": self.api_env,
                "upload_timestamp": datetime.now().isoformat(),
                "vendor": "amps",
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
        self, api_params: Dict = None, output_dir: str = "temp"
    ) -> bool:
        """Main method to process eligibility file generation."""
        try:
            # Create output directory if it doesn't exist
            Path(output_dir).mkdir(parents=True, exist_ok=True)

            # Generate filename with AMPS's convention
            timestamp_str = datetime.now().strftime("%Y%m%d%H%M%S")
            filename = self._generate_filename(timestamp_str)
            local_file_path = f"{output_dir}/{filename}"

            # Log API parameters being used
            if api_params:
                logger.info(f"Using API parameters: {api_params}")

                # Log date filters specifically for transparency
                date_filters = {
                    k: v
                    for k, v in api_params.items()
                    if k
                    in [
                        "effective_date_from",
                        "effective_date_to",
                        "term_date_from",
                        "term_date_to",
                    ]
                    and v
                }
                if date_filters:
                    logger.info(f"Date filters applied: {date_filters}")

            # Fetch member data from API
            logger.info(f"Fetching member data")
            members_data = self.fetch_member_data(api_params)

            # Generate TXT file (with headers even if no data)
            if not members_data:
                logger.warning(
                    "No member data received from API - generating empty file with headers"
                )
                # Generate empty file with headers only
                self._generate_empty_file_with_headers(local_file_path)
            else:
                logger.info(
                    f"Generating TXT file with {len(members_data)} members: {local_file_path}"
                )
                txt_path = self.generate_txt_file(members_data, local_file_path)

            # Handle different environments
            if self.api_env in ["local"]:
                logger.info(f"Local environment detected ({self.api_env})")
                logger.info(f"File saved locally: {local_file_path}")
                logger.info("AMPS eligibility file generated successfully (local mode)")
                return True
            else:
                # For non-local environments, upload to both S3 and SFTP
                upload_results = []

                # Upload to S3
                logger.info("Uploading file to S3")
                s3_success = self._upload_to_s3(local_file_path, filename)
                upload_results.append(("S3", s3_success))

                # Upload to SFTP (production only)
                is_production = self.api_env == PROD_API_ENV
                if is_production:
                    logger.info("Uploading file to SFTP")
                    sftp_success = self.upload_to_sftp(local_file_path, filename)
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
                    logger.info("AMPS eligibility file processed successfully")
                    # Clean up local file after successful upload(s)
                    Path(local_file_path).unlink()
                    return True
                else:
                    logger.error("All upload methods failed")
                    return False

        except Exception as e:
            logger.error(f"Error processing eligibility file: {e}")
            return False

    def _generate_empty_file_with_headers(self, output_path: str) -> str:
        """Generate an empty TXT file with headers only."""
        headers = self.layout_config.get("headers", [])
        delimiter = self.layout_config.get("delimiter", "|")

        try:
            with open(output_path, "w", newline="", encoding="utf-8") as txtfile:
                writer = csv.DictWriter(
                    txtfile, fieldnames=headers, delimiter=delimiter
                )
                writer.writeheader()

            logger.info(f"Generated empty TXT file with headers: {output_path}")
            return output_path

        except Exception as e:
            logger.error(f"Error generating empty TXT file: {e}")
            raise


# Example usage function
def run_amps_eligibility_job():
    """Example function to run the AMPS eligibility job."""
    service = AMPSEligibilityService()

    # Process the file without specifying group_id
    success = service.process_eligibility_file(api_params=None)

    return success


if __name__ == "__main__":
    run_amps_eligibility_job()
