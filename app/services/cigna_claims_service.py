"""
Cigna Claims Service

This service handles the generation and delivery of paid claims files for Cigna.
It fetches claims data from the API, transforms it according to Cigna specifications,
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


class CignaClaimsService:
    """Service for processing Cigna paid claims files."""

    def __init__(self, config_path: str = None):
        """
        Initialize Cigna claims service.

        Args:
            config_path: Path to layout configuration file
        """
        if config_path:
            self.config_path = config_path
        else:
            service_dir = Path(__file__).parent.parent
            self.config_path = str(service_dir / "config" / "cigna_claims_layout.json")

        self.layout_config = self._load_layout_config()
        self.api_env = os.getenv(API_ENV, "production").lower()
        self.core_api_base_url = os.getenv("COREAPI_BASE_URL", "http://localhost:3000")
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.secrets_manager = SecretsManagerUtils()
        self.sftp_client = None
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)

    def _load_layout_config(self) -> Dict:
        """Load the Cigna claims layout configuration."""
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
        Initialize and prepare API parameters for fetching claims data.

        Args:
            params: Additional API parameters

        Returns:
            Prepared parameters dictionary
        """
        if params is None:
            params = {}

        return params

    def fetch_claims_data(
        self,
        paid_date_from: str = None,
        paid_date_to: str = None,
        group_id: str = None,
        params: Dict = None,
    ) -> List[Dict]:
        """
        Fetch claims data from API in a single request (no pagination).

        Args:
            paid_date_from: Start date for paid claims (YYYY-MM-DD)
            paid_date_to: End date for paid claims (YYYY-MM-DD)
            group_id: Group ID to filter claims
            params: Additional API parameters

        Returns:
            List of claim records
        """
        try:
            params = self._initialize_fetch_params(params)

            if paid_date_from:
                params["paid_date_from"] = paid_date_from
            if paid_date_to:
                params["paid_date_to"] = paid_date_to
            if group_id:
                params["group_id"] = group_id

            # Remove pagination parameters to fetch all data in single request
            params.pop("page", None)
            params.pop("limit", None)

            logger.info(
                f"Fetching claims data (single request, no pagination) with params: {params}"
            )

            data = self.rest_client.fetch_data("claims/cigna-paid", params=params)

            if not isinstance(data, dict):
                logger.warning("Unexpected API response format")
                return []

            claims = data.get("data", [])

            if not claims:
                logger.info("No claims data found for the specified criteria")
                return []

            total_records = data.get("pagination", {}).get("total", len(claims))
            logger.info(
                f"Successfully fetched {len(claims)} claims (total: {total_records})"
            )

            return claims

        except Exception as e:
            logger.error(f"Error fetching claims data: {e}")
            return []

    def _transform_date_field(self, value: Any) -> str:
        """Transform date values to YYYYMMDD format."""
        if not value:
            return ""

        try:
            if isinstance(value, str):
                for fmt in ["%Y-%m-%d", "%m/%d/%Y", "%Y%m%d", "%Y-%m-%d %H:%M:%S"]:
                    try:
                        date_obj = datetime.strptime(value, fmt)
                        return date_obj.strftime("%Y%m%d")
                    except ValueError:
                        continue
                return value
            elif hasattr(value, "strftime"):
                return value.strftime("%Y%m%d")
        except Exception as e:
            logger.warning(f"Error transforming date field {value}: {e}")

        return ""

    def _transform_decimal_field(self, value: Any) -> str:
        """Transform decimal values to string format."""
        if value is None or value == "":
            return "0.00"

        try:
            if isinstance(value, (int, float, str)):
                return f"{float(value):.2f}"
        except (ValueError, TypeError) as e:
            logger.warning(f"Error transforming decimal field {value}: {e}")
            return "0.00"

        return str(value)

    def _apply_transformations(self, field_name: str, value: Any) -> str:
        """Apply field-specific transformations based on layout configuration."""
        transformations = self.layout_config.get("transformations", {})

        if field_name in transformations.get("date_fields", []):
            transformed = self._transform_date_field(value)
        elif field_name in transformations.get("decimal_fields", []):
            transformed = self._transform_decimal_field(value)
        else:
            if value is None:
                transformed = ""
            elif isinstance(value, str):
                transformed = value.strip()
            else:
                transformed = str(value)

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

    def _map_claim_data(self, claim_data: Dict) -> Dict:
        """Map API data to Cigna claims format."""
        mapped_data = {}
        field_mappings = self.layout_config.get("field_mappings", {})

        for output_field, mapping_config in field_mappings.items():
            source_field = mapping_config.get("source")
            default_value = mapping_config.get("default", "")

            raw_value = claim_data.get(source_field)

            if raw_value is None or raw_value == "":
                value = default_value
            else:
                value = raw_value

            mapped_data[output_field] = self._apply_transformations(output_field, value)

        return mapped_data

    def _validate_required_fields(
        self, mapped_data: Dict, claim_id: str = "Unknown"
    ) -> bool:
        """Validate that required fields are present."""
        field_mappings = self.layout_config.get("field_mappings", {})
        missing_fields = []

        for output_field, mapping_config in field_mappings.items():
            if mapping_config.get("required", False):
                value = mapped_data.get(output_field)
                if value is None or value == "":
                    missing_fields.append(output_field)

        if missing_fields:
            logger.warning(
                f"Claim {claim_id}: Missing required fields: {missing_fields}"
            )
            return False

        return True

    def generate_pipe_delimited_file(
        self, claims_data: List[Dict], output_path: str
    ) -> str:
        """Generate pipe-delimited file from claims data."""
        try:
            field_mappings = self.layout_config.get("field_mappings", {})
            headers = list(field_mappings.keys())
            delimiter = self.layout_config.get("delimiter", "|")

            with open(output_path, "w", encoding="utf-8") as file:
                if self.layout_config.get("hasHeader", True):
                    file.write(delimiter.join(headers) + "\n")

                valid_claims = 0
                for claim in claims_data:
                    mapped_claim = self._map_claim_data(claim)
                    claim_id = claim.get("payer_assigned_claim_number", "Unknown")

                    if self._validate_required_fields(mapped_claim, claim_id):
                        row_values = [mapped_claim.get(field, "") for field in headers]
                        file.write(delimiter.join(row_values) + "\n")
                        valid_claims += 1
                    else:
                        logger.warning(
                            f"Skipping claim {claim_id} due to validation errors"
                        )

                logger.info(
                    f"Generated file with {valid_claims} valid claims out of "
                    f"{len(claims_data)} total"
                )
                return output_path

        except Exception as e:
            logger.error(f"Error generating pipe-delimited file: {e}")
            raise

    def _generate_filename(self, date_str: str = None) -> str:
        """Generate filename based on Cigna's naming convention."""
        if not date_str:
            date_str = datetime.now().strftime("%Y%m%d")

        file_template = self.layout_config.get(
            "fileNameTemplate", "QUALX_PaidClaims_{date}"
        )
        filename = file_template.format(date=date_str)

        if not filename.endswith(".txt"):
            filename += ".txt"

        logger.info(f"Generated filename: {filename}")
        return filename

    def _upload_to_s3(self, local_file_path: str, filename: str) -> bool:
        """Upload the generated file to S3."""
        try:
            if not self.s3_bucket:
                logger.warning(
                    "S3_BUCKET environment variable not set, skipping S3 upload"
                )
                return False

            s3_key = f"cigna/claims/{filename}"
            logger.info(
                f"Uploading file to S3: {local_file_path} -> s3://{self.s3_bucket}/{s3_key}"
            )

            s3_util = S3Utils(bucket_name=self.s3_bucket)

            metadata = {
                "environment": self.api_env,
                "upload_timestamp": datetime.now().isoformat(),
                "vendor": "cigna",
                "file_type": "paid_claims",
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
            logger.error(f"Error uploading file to S3: {e}")
            return False

    def _initialize_sftp_client(self) -> None:
        """Initialize SFTP client using Cigna vendor configuration."""
        try:
            vendor_config = get_vendor_sftp_config("cigna")
            if not vendor_config:
                raise ValueError("Cigna vendor configuration not found")

            secret_name = vendor_config["secret_name"]
            logger.info(f"Retrieving Cigna SFTP secrets: {secret_name}")

            secrets_data = self.secrets_manager.get_secret(secret_name)
            if "error" in secrets_data:
                raise SFTPError(
                    f"Failed to retrieve Cigna SFTP secrets: {secrets_data['error']}"
                )

            private_key_field = vendor_config["secret_keys"].get("private_key", "")
            password_field = vendor_config["secret_keys"].get("password", "password")

            use_password = not private_key_field or private_key_field == ""

            if use_password:
                if not secrets_data.get(password_field):
                    raise SFTPError(
                        f"Cigna password '{password_field}' not found in secrets"
                    )
                logger.info("Cigna SFTP will use password authentication")
            else:
                if not secrets_data.get(private_key_field):
                    raise SFTPError(
                        f"Cigna private key '{private_key_field}' not found in secrets"
                    )
                logger.info("Cigna SFTP will use private key authentication")

            host = secrets_data.get(vendor_config["secret_keys"]["host"])
            username = secrets_data.get(vendor_config["secret_keys"]["username"])
            logger.info(
                f"Cigna SFTP connection details - Host: {host}, Username: {username}"
            )

            self.sftp_client = create_sftp_client_from_vendor_config(
                vendor_config, secrets_data
            )
            logger.info("Cigna SFTP client initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize Cigna SFTP client: {e}")
            raise

    def upload_to_sftp(self, local_file_path: str, remote_filename: str) -> bool:
        """Upload the generated file to SFTP server."""
        try:
            if not self.sftp_client:
                self._initialize_sftp_client()

            vendor_config = get_vendor_sftp_config("cigna")
            sftp_settings = vendor_config["sftp_settings"]

            if self.api_env in ["development", "qa", "local"]:
                remote_directory = sftp_settings.get(
                    "remote_directory", "/In/PaidClaims"
                )
            else:
                remote_directory = sftp_settings.get(
                    "remote_directory_prod", "/In/PaidClaims"
                )

            remote_path = f"{remote_directory.rstrip('/')}/{remote_filename}"
            logger.info(f"Uploading file to SFTP: {local_file_path} -> {remote_path}")

            try:
                with self.sftp_client:
                    success = self.sftp_client.upload_file(local_file_path, remote_path)

                if success:
                    logger.info(
                        f"Successfully uploaded file to Cigna SFTP: {remote_path}"
                    )
                    return True
                else:
                    logger.error("Cigna SFTP upload returned False")
                    return False

            except Exception as upload_error:
                error_msg = str(upload_error).lower()
                if any(
                    keyword in error_msg
                    for keyword in ["connection", "timeout", "10060", "network", "host"]
                ):
                    logger.error(f"Cigna SFTP connection/network error: {upload_error}")
                    logger.error(
                        "Please verify IP whitelisting and network connectivity"
                    )
                else:
                    logger.error(f"Cigna SFTP upload error: {upload_error}")
                raise

        except Exception as e:
            logger.error(f"Error uploading file to Cigna SFTP: {e}")
            return False

    def process_claims_file(
        self,
        paid_date_from: Optional[str] = None,
        paid_date_to: Optional[str] = None,
        group_id: Optional[str] = None,
        api_params: Optional[Dict] = None,
        output_dir: str = "temp",
    ) -> bool:
        """
        Main method to process claims file generation.

        Args:
            paid_date_from: Start date for paid claims (YYYY-MM-DD)
            paid_date_to: End date for paid claims (YYYY-MM-DD)
            group_id: Group ID to filter claims
            api_params: Additional API parameters
            output_dir: Directory for output files

        Returns:
            True if successful, False otherwise
        """
        try:
            if api_params is None:
                api_params = {}

            Path(output_dir).mkdir(parents=True, exist_ok=True)

            date_str = datetime.now().strftime("%Y%m%d")
            filename = self._generate_filename(date_str)
            local_file_path = f"{output_dir}/{filename}"

            logger.info(
                f"Fetching claims data (paid_date_from={paid_date_from}, "
                f"paid_date_to={paid_date_to}, group_id={group_id})"
            )
            claims_data = self.fetch_claims_data(
                paid_date_from=paid_date_from,
                paid_date_to=paid_date_to,
                group_id=group_id,
                params=api_params,
            )

            if not claims_data:
                logger.info("No claims data found for the specified criteria")
                logger.info("This is not an error - no claims file will be generated")
                return True

            logger.info(f"Generating pipe-delimited file: {local_file_path}")
            file_path = self.generate_pipe_delimited_file(claims_data, local_file_path)

            if self.api_env in ["local"]:
                logger.info(f"Local environment detected ({self.api_env})")
                logger.info(
                    f"Skipping SFTP upload - file saved locally: {local_file_path}"
                )
                logger.info("Cigna claims file generated successfully (local mode)")
                return True
            else:
                upload_results = []

                logger.info("Uploading file to S3")
                s3_success = self._upload_to_s3(file_path, filename)
                upload_results.append(("S3", s3_success))

                is_production = self.api_env == PROD_API_ENV
                if is_production:
                    logger.info("Uploading file to SFTP")
                    sftp_success = self.upload_to_sftp(file_path, filename)
                    upload_results.append(("SFTP", sftp_success))
                else:
                    logger.info(
                        f"Skipping SFTP upload in '{self.api_env}' environment (production only)"
                    )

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

                overall_success = len(successful_uploads) > 0

                if overall_success:
                    logger.info("Cigna claims file processed successfully")
                    Path(local_file_path).unlink()
                    return True
                else:
                    logger.error("All upload methods failed")
                    return False

        except Exception as e:
            logger.error(f"Error processing claims file: {e}")
            return False


def run_cigna_claims_job(
    paid_date_from: Optional[str] = None,
    paid_date_to: Optional[str] = None,
    group_id: Optional[str] = None,
):
    """
    Example function to run the Cigna claims job.

    Args:
        paid_date_from: Start date for paid claims (YYYY-MM-DD)
        paid_date_to: End date for paid claims (YYYY-MM-DD)
        group_id: Group ID to filter claims

    Returns:
        True if successful, False otherwise
    """
    service = CignaClaimsService()

    success = service.process_claims_file(
        paid_date_from=paid_date_from,
        paid_date_to=paid_date_to,
        group_id=group_id,
        api_params=None,
    )

    return success


if __name__ == "__main__":
    run_cigna_claims_job()
