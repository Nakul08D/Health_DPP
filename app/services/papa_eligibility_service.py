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


class PapaEligibilityService:
    def __init__(self, config_path: str = None):
        self.config_path = config_path or "app/config/papa_eligibility_layout.json"
        self.layout_config = self._load_layout_config()
        self.api_env = os.getenv(API_ENV, "production").lower()
        self.core_api_base_url = os.getenv("COREAPI_BASE_URL", "http://localhost:3000")
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.secrets_manager = SecretsManagerUtils()
        self.sftp_client = None
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)

    def _load_layout_config(self) -> Dict:
        """Load the Papa eligibility layout configuration."""
        try:
            with open(self.config_path, "r") as file:
                return json.load(file)
        except FileNotFoundError:
            logger.error(f"Layout config file not found: {self.config_path}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in layout config: {e}")
            raise

    def fetch_member_data(
        self, group_id: str = "HMH8879", params: Dict = None
    ) -> List[Dict]:
        """Fetch member data from API with pagination support to get all records."""
        try:
            all_members = []
            current_page = 1
            total_pages = None

            # Initialize params if not provided
            if params is None:
                params = {}

            # Add group_id to params
            params["group_id"] = group_id

            logger.info(f"Starting to fetch member data for group_id: {group_id}")

            while True:
                # Set current page in params
                params["page"] = current_page

                # Use a reasonable page size if not specified
                if "limit" not in params:
                    params["limit"] = 100  # Default page size

                logger.info(
                    f"Fetching page {current_page} with limit {params['limit']}"
                )

                # Use rest_client fetch_data method
                data = self.rest_client.fetch_data("member-data/", params=params)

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
                page_limit = pagination_info.get("limit", params.get("limit", 100))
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
                        "Reached safety limit of 1000 pages, stopping pagination"
                    )
                    break

            logger.info(
                f"Completed fetching member data. Total members retrieved: {len(all_members)} "
                f"from {current_page} pages"
            )

            return all_members

        except Exception as e:
            logger.error(f"Error fetching member data: {e}")
            return []

    def _transform_boolean_field(self, value: Any) -> str:
        """Transform boolean values to Papa format (1, 0, or blank)."""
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

    def _transform_date_field(self, value: Any, format_type: str = "YYYY-MM-DD") -> str:
        """Transform date values to Papa format."""
        if not value:
            return ""

        try:
            if isinstance(value, str):
                # Try to parse various date formats
                for fmt in ["%Y-%m-%d", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S"]:
                    try:
                        date_obj = datetime.strptime(value, fmt)
                        return date_obj.strftime("%Y-%m-%d")
                    except ValueError:
                        continue
            elif hasattr(value, "strftime"):
                return value.strftime("%Y-%m-%d")
        except Exception as e:
            logger.warning(f"Error transforming date field {value}: {e}")

        return ""

    def _transform_phone_field(self, value: Any) -> str:
        """Transform phone numbers to 10-digit format for Papa."""
        if not value:
            return ""

        # Convert to string and remove all non-digit characters
        phone_str = str(value)
        phone_digits = "".join(filter(str.isdigit, phone_str))

        # Handle different phone number lengths
        if len(phone_digits) == 10:
            return phone_digits
        elif len(phone_digits) == 11 and phone_digits.startswith("1"):
            return phone_digits[1:]  # Remove US country code
        elif len(phone_digits) > 10:
            # Take first 10 digits if longer (handles extensions)
            return phone_digits[:10]
        elif len(phone_digits) < 10:
            # If less than 10 digits, return empty (invalid)
            logger.warning(
                f"Invalid phone number format: {value} (only {len(phone_digits)} digits)"
            )
            return ""

        return ""

    def _transform_gender_field(self, value: Any) -> str:
        """Transform gender values to Papa format."""
        if not value:
            return "unknown"  # Return "unknown" for empty/None values instead of empty string

        gender_str = str(value).upper().strip()

        # Map single character codes to full words
        gender_mapping = {
            "M": "male",
            "F": "female",
            "MALE": "male",
            "FEMALE": "female",
            "X": "diverse",
            "U": "unknown",
            "DIVERSE": "diverse",
            "UNKNOWN": "unknown",
        }

        return gender_mapping.get(gender_str, "unknown")

    def _transform_integer_field(self, value: Any) -> str:
        """Transform integer values for Papa format."""
        if value is None or value == "":
            return ""

        try:
            # Convert to integer first, then to string
            int_value = int(float(str(value)))
            return str(int_value)
        except (ValueError, TypeError):
            logger.warning(f"Could not convert to integer: {value}")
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

        # Check min length
        if "min_length" in field_validation:
            min_len = field_validation["min_length"]
            if value_len < min_len:
                logger.warning(
                    f"Field {field_name} below min length. Min: {min_len}, Got: {value_len}, Value: {value}"
                )
                return False

        return True

    def _apply_transformations(self, data: Dict, field_name: str, value: Any) -> str:
        """Apply field-specific transformations."""
        transformations = self.layout_config.get("transformations", {})

        if field_name in transformations.get("boolean_fields", []):
            transformed = self._transform_boolean_field(value)
        elif field_name in transformations.get("date_fields", []):
            transformed = self._transform_date_field(value)
        elif field_name in transformations.get("phone_fields", []):
            transformed = self._transform_phone_field(value)
        elif field_name in transformations.get("integer_fields", []):
            transformed = self._transform_integer_field(value)
        elif field_name == "GENDER":
            transformed = self._transform_gender_field(value)
        elif field_name == "MIDDLE_INITIAL":
            # Special handling for middle initial - take first 2 characters
            if value is None:
                transformed = ""
            elif isinstance(value, str):
                transformed = value.strip()[:2]  # Take first 2 characters
            else:
                transformed = str(value)[
                    :2
                ]  # Convert to string and take first 2 characters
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
                validation_rules = self.layout_config.get("validation_rules", {})
                length_validations = validation_rules.get("length_validations", {})
                if (
                    field_name in length_validations
                    and "max_length" in length_validations[field_name]
                ):
                    max_len = length_validations[field_name]["max_length"]
                    if len(transformed) > max_len:
                        transformed = transformed[:max_len]
                        logger.info(
                            f"Truncated optional field {field_name} to {max_len} characters: {transformed}"
                        )
                else:
                    # No specific max length defined, set to empty
                    transformed = ""

        return transformed

    def _map_member_data(self, member_data: Dict) -> Dict:
        """Map API data to Papa eligibility format."""
        mapped_data = {}
        field_mappings = self.layout_config.get("field_mappings", {})

        for papa_field, mapping_config in field_mappings.items():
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
            mapped_data[papa_field] = self._apply_transformations(
                member_data, papa_field, value
            )

        return mapped_data

    def _validate_required_fields(self, mapped_data: Dict) -> bool:
        """Validate that required fields are present."""
        field_mappings = self.layout_config.get("field_mappings", {})
        missing_fields = []

        for papa_field, mapping_config in field_mappings.items():
            if mapping_config.get("required", False):
                if not mapped_data.get(papa_field):
                    missing_fields.append(papa_field)

        if missing_fields:
            logger.warning(f"Missing required fields: {missing_fields}")
            return False

        return True

    def generate_csv_file(self, members_data: List[Dict], output_path: str) -> str:
        """Generate CSV file from member data."""
        headers = self.layout_config.get("headers", [])

        try:
            with open(output_path, "w", newline="", encoding="utf-8") as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=headers)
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
                    f"Generated CSV with {valid_members} valid members out of {len(members_data)} total"
                )
                return output_path

        except Exception as e:
            logger.error(f"Error generating CSV file: {e}")
            raise

    def _initialize_sftp_client(self) -> None:
        """Initialize SFTP client using Papa vendor configuration and secrets manager."""
        try:
            # Get Papa vendor configuration
            vendor_config = get_vendor_sftp_config("papa")
            if not vendor_config:
                raise Exception("Papa vendor configuration not found")

            # Get secrets from AWS Secrets Manager
            secret_name = vendor_config["secret_name"]
            logger.info(f"Retrieving Papa SFTP secrets: {secret_name}")

            secrets_data = self.secrets_manager.get_secret(secret_name)
            if "error" in secrets_data:
                raise Exception(
                    f"Failed to retrieve Papa SFTP secrets: {secrets_data['error']}"
                )

            # Validate that we have the required private key
            private_key_field = vendor_config["secret_keys"].get(
                "private_key", "Private_key"
            )
            if not secrets_data.get(private_key_field):
                raise ValueError(
                    f"Papa private key '{private_key_field}' not found in secrets"
                )

            # Log connection details for debugging (without exposing sensitive data)
            host = secrets_data.get(vendor_config["secret_keys"]["host"])
            username = secrets_data.get(vendor_config["secret_keys"]["username"])
            logger.info(
                f"Papa SFTP connection details - Host: {host}, Username: {username}"
            )

            # Create SFTP client using vendor configuration
            self.sftp_client = create_sftp_client_from_vendor_config(
                vendor_config, secrets_data
            )
            logger.info("Papa SFTP client initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize Papa SFTP client: {e}")
            raise

    def upload_to_sftp(self, local_file_path: str, remote_filename: str) -> bool:
        """Upload the generated file to SFTP server."""
        try:
            if not self.sftp_client:
                self._initialize_sftp_client()

            # Get vendor configuration for remote directory
            vendor_config = get_vendor_sftp_config("papa")
            sftp_settings = vendor_config["sftp_settings"]

            # Determine remote directory based on environment
            if self.api_env in ["development", "qa", "local"]:
                remote_directory = sftp_settings.get(
                    "remote_directory", "/sftp-joinpapa/healthy-mississippi/TEST/"
                )
            else:
                remote_directory = sftp_settings.get(
                    "remote_directory_prod", "/sftp-joinpapa/healthy-mississippi/"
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
                        f"Successfully uploaded file to Papa SFTP: {remote_path}"
                    )
                    return True
                else:
                    logger.error("Papa SFTP upload returned False")
                    return False

            except Exception as upload_error:
                # Check if it's a connection/network error
                error_msg = str(upload_error).lower()
                if any(
                    keyword in error_msg
                    for keyword in ["connection", "timeout", "10060", "network", "host"]
                ):
                    logger.error(f"Papa SFTP connection/network error: {upload_error}")
                    logger.error(
                        "This may indicate IP whitelisting issues or network connectivity problems"
                    )
                    logger.error("Please verify:")
                    logger.error("1. Your IP address is whitelisted with Papa")
                    logger.error("2. Network connectivity to Papa's SFTP servers")
                    logger.error("3. Firewall settings allow outbound SFTP connections")
                else:
                    logger.error(f"Papa SFTP upload error: {upload_error}")
                raise

        except Exception as e:
            logger.error(f"Error uploading file to Papa SFTP: {e}")
            return False

    def _generate_filename(self, date_str: str = None) -> str:
        """Generate filename based on Papa's naming convention and environment."""
        if not date_str:
            date_str = datetime.now().strftime("%Y%m%d")

        file_config = self.layout_config.get("file_config", {})

        # Determine if this is a test environment (dev or qa use test naming)
        is_test = self.api_env in ["development", "qa", "local"]

        if is_test:
            pattern = file_config.get("test_pattern", "HMI_EligibilityTest_{date}.csv")
        else:
            pattern = file_config.get(
                "production_pattern", "HMI_Eligibility_{date}.csv"
            )

        filename = pattern.format(date=date_str)

        logger.info(
            f"Generated filename: {filename} (Environment: {self.api_env}, Test: {is_test})"
        )
        return filename

    def _upload_to_s3(self, local_file_path: str, filename: str) -> bool:
        """Upload the generated file to S3."""
        try:
            if not self.s3_bucket:
                logger.warning(
                    "S3_BUCKET environment variable not set, skipping S3 upload"
                )
                return False

            # Create S3 key with papa/eligibility/ prefix
            s3_key = f"papa/eligibility/{filename}"

            logger.info(
                f"Uploading file to S3: {local_file_path} -> s3://{self.s3_bucket}/{s3_key}"
            )

            # Initialize S3 utility
            s3_util = S3Utils(bucket_name=self.s3_bucket)

            # Prepare metadata
            metadata = {
                "environment": self.api_env,
                "upload_timestamp": datetime.now().isoformat(),
                "vendor": "papa",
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
        group_id: str = "HMH8879",
        api_params: Dict = None,
        output_dir: str = "temp",
    ) -> bool:
        """Main method to process eligibility file generation."""
        try:
            # Create output directory if it doesn't exist
            Path(output_dir).mkdir(parents=True, exist_ok=True)

            # Generate filename with Papa's convention
            date_str = datetime.now().strftime("%Y%m%d")
            filename = self._generate_filename(date_str)
            local_file_path = f"{output_dir}/{filename}"

            # Fetch member data from API
            logger.info(f"Fetching member data for group_id: {group_id}")
            members_data = self.fetch_member_data(group_id, api_params)

            if not members_data:
                logger.warning("No member data received from API")
                return False

            # Generate CSV file
            logger.info(f"Generating CSV file: {local_file_path}")
            csv_path = self.generate_csv_file(members_data, local_file_path)

            # Handle different environments
            if self.api_env in ["local"]:
                logger.info(f"Local environment detected ({self.api_env})")
                logger.info(
                    f"Skipping SFTP upload - file saved locally: {local_file_path}"
                )
                logger.info("Papa eligibility file generated successfully (local mode)")
                return True
            else:
                # For non-local environments, upload to both S3 and SFTP
                upload_results = []

                # Upload to S3
                logger.info("Uploading file to S3")
                s3_success = self._upload_to_s3(csv_path, filename)
                upload_results.append(("S3", s3_success))

                # Upload to SFTP (production only)
                is_production = self.api_env == PROD_API_ENV
                if is_production:
                    logger.info("Uploading file to SFTP")
                    sftp_success = self.upload_to_sftp(csv_path, filename)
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
                    logger.info("Papa eligibility file processed successfully")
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
def run_papa_eligibility_job():
    """Example function to run the Papa eligibility job."""
    service = PapaEligibilityService()

    # Process the file with HMH8879 group
    success = service.process_eligibility_file(group_id="HMH8879", api_params=None)

    return success


if __name__ == "__main__":
    run_papa_eligibility_job()
