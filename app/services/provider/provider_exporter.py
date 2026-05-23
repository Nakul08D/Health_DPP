"""
Provider export service for generating and uploading provider import files.
"""

import os
from datetime import datetime, date
from typing import Dict, List, Optional, Any
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.utils.provider_generator import ProviderFileGenerator
from app.utils.specialty_generator import SpecialtyFileGenerator
from app.utils.rest_client import RestClient
from app.utils.s3util import S3Utils
from app.utils.sftp_util import create_sftp_client_from_vendor_config
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.logging_utils import get_logger
from app.constants import PROD_API_ENV

logger = get_logger(__name__)


class ProviderExporter:
    """Service for exporting provider data to various vendors."""

    def __init__(
        self, api_base_url: Optional[str] = None, s3_bucket: Optional[str] = None
    ):
        """
        Initialize provider exporter.

        Args:
            api_base_url: Base URL for the Core API
            s3_bucket: S3 bucket name for file uploads
        """
        self.api_base_url = api_base_url or os.getenv("COREAPI_BASE_URL")
        self.s3_bucket = s3_bucket or os.getenv("S3_BUCKET", "qhs-xfer")

        if not self.api_base_url:
            raise ValueError(
                "API base URL must be provided or set in COREAPI_BASE_URL environment variable"
            )

        self.rest_client = RestClient(self.api_base_url)
        self.s3_utils = S3Utils(self.s3_bucket)
        self.secrets_manager = SecretsManagerUtils()

        # Check if running in local environment to determine file generation mode
        api_env = os.getenv("API_ENV", "").lower()
        is_local_env = api_env == "local"

        # Initialize file generators based on environment
        if is_local_env:
            # Local mode: save files to local directory
            local_output_dir = os.getenv("LOCAL_OUTPUT_DIR", "./provider_output")
            self.file_generator = ProviderFileGenerator(
                output_dir=local_output_dir, s3_only_mode=False
            )
            self.specialty_generator = SpecialtyFileGenerator(
                output_dir=local_output_dir, s3_only_mode=False
            )
        else:
            # Cloud mode: S3-only mode for temporary files
            self.file_generator = ProviderFileGenerator(s3_only_mode=True)
            self.specialty_generator = SpecialtyFileGenerator(s3_only_mode=True)

        logger.info(
            f"Provider exporter initialized with API: {self.api_base_url}, S3 bucket: {self.s3_bucket}"
        )
        logger.info(f"File generation mode: {'Local' if is_local_env else 'S3-only'}")

    def export_providers(
        self,
        contract_id: str,
        vendor_name: str,
        is_test: bool = False,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Export provider data for specified contract and vendor.
        Now generates both provider and specialty files.

        Args:
            contract_id: Contract ID to export providers for
            vendor_name: Target vendor name for SFTP upload
            is_test: True for test mode, False for production
            force_export: Force export even if no new data
            date_from: Start date for filtering (YYYY-MM-DD format)
            date_to: End date for filtering (YYYY-MM-DD format)

        Returns:
            Dictionary containing export results
        """
        start_time = datetime.now()

        try:
            logger.info(
                f"Starting provider export for contract {contract_id}, vendor {vendor_name}"
            )

            if date_from or date_to:
                logger.info(f"Date filtering: from={date_from}, to={date_to}")

            # Check if running in local environment
            api_env = os.getenv("API_ENV", "").lower()
            is_local_env = api_env == "local"

            if is_local_env:
                logger.info(
                    "Running in LOCAL environment - skipping S3 and SFTP uploads"
                )

            # Validate vendor configuration (only if not local)
            vendor_config = None
            if not is_local_env:
                vendor_config = self._validate_vendor_config(vendor_name, contract_id)
                if not vendor_config:
                    return self._create_error_result(
                        "Invalid vendor configuration", start_time
                    )

            # Fetch provider data from API with date filters
            provider_data = self._fetch_provider_data(contract_id, date_from, date_to)
            if not provider_data:
                return self._create_error_result("No provider data found", start_time)

            # Validate that provider_data contains dictionaries
            valid_provider_data = []
            for item in provider_data:
                if isinstance(item, dict):
                    valid_provider_data.append(item)
                else:
                    logger.warning(
                        f"Skipping invalid provider record type: {type(item)}"
                    )

            if not valid_provider_data:
                return self._create_error_result(
                    "No valid provider data found after validation", start_time
                )

            original_count = len(valid_provider_data)
            logger.info(f"Retrieved {original_count} valid provider records from API")

            # Generate provider file (deduplication happens inside generator)
            provider_filename, provider_file_path = (
                self.file_generator.generate_provider_file(
                    provider_records=valid_provider_data,
                    plan_name=contract_id,
                    is_test=is_test,
                )
            )

            # Extract unique specialties from provider data for specialty file
            specialty_data = self._extract_specialty_data(valid_provider_data)
            specialty_filename = None
            specialty_file_path = None

            # Generate specialty file if we have specialty data
            if specialty_data:
                logger.info(
                    f"Generating specialty file with {len(specialty_data)} unique specialties"
                )
                specialty_filename, specialty_file_path = (
                    self.specialty_generator.generate_specialty_file(
                        specialty_records=specialty_data,
                        plan_name=contract_id,
                        is_test=is_test,
                    )
                )

            # Get actual record count from provider file
            with open(provider_file_path, "r", encoding="ascii") as f:
                actual_records = len([line for line in f if line.strip()])

            duplicates_removed = original_count - actual_records

            s3_urls = {}
            sftp_results = {}

            # Upload files to S3 only if not in local environment
            if not is_local_env:
                # Upload provider file
                provider_s3_key = f"reveleer/provider-imports/{provider_filename}"
                s3_urls["provider"] = self._upload_to_s3(
                    provider_file_path, provider_s3_key
                )

                # Upload specialty file if it exists
                if specialty_file_path:
                    specialty_s3_key = f"reveleer/provider-imports/{specialty_filename}"
                    s3_urls["specialty"] = self._upload_to_s3(
                        specialty_file_path, specialty_s3_key
                    )

                # Upload files to vendor SFTP in production only
                is_production = os.getenv("API_ENV", "").lower() == PROD_API_ENV
                if is_production:
                    sftp_results["provider"] = self._upload_to_sftp(
                        provider_file_path, provider_filename, vendor_config
                    )
                    if specialty_file_path:
                        sftp_results["specialty"] = self._upload_to_sftp(
                            specialty_file_path, specialty_filename, vendor_config
                        )
                else:
                    logger.info(
                        f"Skipping SFTP upload in '{os.getenv('API_ENV', '')}' environment (production only)"
                    )
            else:
                logger.info("Skipping S3 upload (local environment)")
                logger.info("Skipping SFTP upload (local environment)")
                logger.info(f"Provider file generated locally: {provider_file_path}")
                if specialty_file_path:
                    logger.info(
                        f"Specialty file generated locally: {specialty_file_path}"
                    )

            # Clean up temporary files (only if S3 upload happened and not in local env)
            if not is_local_env:
                self.file_generator.cleanup_temp_file(provider_file_path)
                if specialty_file_path:
                    self.specialty_generator.cleanup_temp_file(specialty_file_path)

            # Create success result
            result = {
                "success": True,
                "provider_filename": provider_filename,
                "specialty_filename": specialty_filename,
                "records_fetched": original_count,
                "records_exported": actual_records,
                "specialty_records": len(specialty_data) if specialty_data else 0,
                "duplicates_removed": duplicates_removed,
                "contract_id": contract_id,
                "vendor_name": vendor_name,
                "export_timestamp": start_time.isoformat(),
                "processing_time": (datetime.now() - start_time).total_seconds(),
                "is_test_mode": is_test,
                "is_local_env": is_local_env,
            }

            # Add S3 URLs if uploaded
            if s3_urls:
                result["s3_urls"] = s3_urls

            # Add local file paths if in local environment
            if is_local_env:
                result["local_provider_file"] = provider_file_path
                if specialty_file_path:
                    result["local_specialty_file"] = specialty_file_path

            # Add SFTP results if applicable
            if sftp_results:
                result["sftp_results"] = sftp_results

            env_msg = "locally" if is_local_env else "to cloud services"
            logger.info(
                f"Provider export completed successfully {env_msg} in {result['processing_time']:.2f}s"
            )

            if duplicates_removed > 0:
                logger.info(
                    f"Deduplication: {duplicates_removed} duplicate records removed"
                )

            return result

        except Exception as e:
            logger.error(f"Provider export failed: {e}", exc_info=True)
            return self._create_error_result(str(e), start_time)

    def _extract_specialty_data(
        self, provider_data: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Extract unique specialty data from provider records.

        Args:
            provider_data: List of provider records

        Returns:
            List of unique specialty records
        """
        specialty_map = {}

        for provider in provider_data:
            # Defensive check: ensure provider is a dictionary
            if not isinstance(provider, dict):
                logger.warning(
                    f"Skipping non-dictionary provider record: {type(provider)}"
                )
                continue

            specialty_code = (
                provider.get("specialty_code", "").strip()
                if isinstance(provider.get("specialty_code"), str)
                else ""
            )
            specialty_description = (
                provider.get("specialty_code_description", "").strip()
                if isinstance(provider.get("specialty_code_description"), str)
                else ""
            )

            if specialty_code and specialty_code not in specialty_map:
                specialty_map[specialty_code] = {
                    "specialty_code": specialty_code,
                    "specialty_code_description": specialty_description or "",
                    "contract_id": provider.get("contract_id", ""),
                }

        specialty_list = list(specialty_map.values())
        logger.info(
            f"Extracted {len(specialty_list)} unique specialties from {len(provider_data)} provider records"
        )

        return specialty_list

    def _fetch_provider_data(
        self,
        contract_id: str,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Fetch provider data from the Core API with pagination support.

        Args:
            contract_id: Contract ID to fetch providers for
            date_from: Start date for filtering (YYYY-MM-DD format)
            date_to: End date for filtering (YYYY-MM-DD format)

        Returns:
            List of provider records
        """
        try:
            all_provider_records = []
            page = 1
            limit = 100  # Fetch more records per page for efficiency

            logger.info(
                f"Fetching provider data for contract {contract_id} with pagination"
            )

            while True:
                endpoint = f"reveleer/837/providers"

                # Add pagination parameters
                params = {"page": page, "limit": limit}

                # Add date filters if provided
                if date_from:
                    params["date_from"] = date_from
                    logger.info(f"Using date_from filter: {date_from}")

                if date_to:
                    params["date_to"] = date_to
                    logger.info(f"Using date_to filter: {date_to}")

                logger.info(
                    f"Fetching page {page} from endpoint: {endpoint} with params: {params}"
                )

                # Fetch data from API
                response = self.rest_client.fetch_data(endpoint, params=params)

                if not response:
                    logger.warning(
                        f"No response returned for contract {contract_id}, page {page}"
                    )
                    break

                # Extract provider records from nested response structure
                provider_records = []

                if isinstance(response, dict):
                    # Handle the nested structure: response.data.data
                    data_section = response.get("data", {})
                    if isinstance(data_section, dict):
                        provider_records = data_section.get("data", [])
                        pagination_info = data_section.get("pagination", {})
                    else:
                        logger.error(
                            f"Unexpected data section format: {type(data_section)}"
                        )
                        break
                else:
                    logger.error(f"Unexpected API response format: {type(response)}")
                    break

                if not provider_records:
                    logger.info(
                        f"No provider records found on page {page}, stopping pagination"
                    )
                    break

                logger.info(
                    f"Retrieved {len(provider_records)} provider records from page {page}"
                )
                all_provider_records.extend(provider_records)

                # Check pagination info to determine if we should continue
                if pagination_info:
                    current_page = pagination_info.get("page", page)
                    total_pages = pagination_info.get("pages", 1)
                    total_records = pagination_info.get("total", 0)

                    logger.info(
                        f"Pagination: page {current_page}/{total_pages}, "
                        f"total records: {total_records}, "
                        f"fetched so far: {len(all_provider_records)}"
                    )

                    # If we've reached the last page, break
                    if current_page >= total_pages:
                        logger.info("Reached last page, stopping pagination")
                        break
                else:
                    # No pagination info, assume this is the last page
                    logger.info(
                        "No pagination info found, assuming single page response"
                    )
                    break

                # Move to next page
                page += 1

                # Safety check to prevent infinite loops
                if page > 1000:  # Reasonable upper limit
                    logger.error(
                        "Reached maximum page limit (1000), stopping to prevent infinite loop"
                    )
                    break

            logger.info(
                f"Successfully fetched {len(all_provider_records)} total provider records across {page - 1} pages"
            )
            return all_provider_records

        except Exception as e:
            logger.error(f"Error fetching provider data: {e}")
            raise

    def _upload_to_s3(self, file_path: str, s3_key: str) -> str:
        """
        Upload file to S3.

        Args:
            file_path: Local file path
            s3_key: S3 key for the file

        Returns:
            S3 URL of uploaded file
        """
        try:
            logger.info(f"Uploading to S3: {s3_key}")

            s3_url = self.s3_utils.upload_file(
                local_file_path=file_path, bucket=self.s3_bucket, s3_key=s3_key
            )

            logger.info(f"Successfully uploaded to S3: {s3_url}")
            return s3_url

        except Exception as e:
            logger.error(f"S3 upload failed: {e}")
            raise

    def _upload_to_sftp(
        self, file_path: str, filename: str, vendor_config: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Upload file to vendor SFTP server.

        Args:
            file_path: Local file path
            filename: Remote filename
            vendor_config: Vendor SFTP configuration

        Returns:
            Dictionary with SFTP upload results or None if no SFTP config
        """
        if not vendor_config or "sftp_settings" not in vendor_config:
            logger.info("No SFTP configuration found, skipping SFTP upload")
            return None

        try:
            logger.info("Starting SFTP upload for provider file...")

            # Get secrets for SFTP connection
            secret_name = vendor_config["secret_name"]
            secrets_data = self.secrets_manager.get_secret(secret_name)

            if "error" in secrets_data:
                raise Exception(f"Failed to get SFTP secrets: {secrets_data['error']}")

            # Create SFTP client
            sftp_client = create_sftp_client_from_vendor_config(
                vendor_config, secrets_data
            )

            # Determine remote directory - check for PROVIDER-specific config first
            is_test_mode = "test" in filename.lower() or filename.startswith("T.")
            sftp_settings = vendor_config["sftp_settings"]

            # Look for PROVIDER-specific directory configuration
            if "PROVIDER" in sftp_settings:
                provider_settings = sftp_settings["PROVIDER"]
                if is_test_mode:
                    remote_dir = provider_settings.get("remote_directory", "/")
                else:
                    remote_dir = provider_settings.get(
                        "remote_directory_prod",
                        provider_settings.get("remote_directory", "/"),
                    )
                logger.info(f"Using PROVIDER-specific SFTP directory: {remote_dir}")
            else:
                # Fallback to general directory settings
                if is_test_mode:
                    remote_dir = sftp_settings.get("remote_directory", "/")
                else:
                    remote_dir = sftp_settings.get(
                        "remote_directory_prod",
                        sftp_settings.get("remote_directory", "/"),
                    )
                logger.info(f"Using general SFTP directory: {remote_dir}")

            remote_path = f"{remote_dir.rstrip('/')}/{filename}"

            # Upload file
            with sftp_client:
                success = sftp_client.upload_file(file_path, remote_path)

                if success:
                    logger.info(
                        f"Successfully uploaded provider file to SFTP: {remote_path}"
                    )
                    return {
                        "sftp_uploaded": True,
                        "sftp_remote_path": remote_path,
                        "sftp_server": sftp_client.host,
                        "sftp_directory_type": (
                            "PROVIDER-specific"
                            if "PROVIDER" in sftp_settings
                            else "general"
                        ),
                    }
                else:
                    raise Exception("SFTP upload returned False")

        except Exception as e:
            logger.error(f"Provider SFTP upload failed: {e}")
            return {"sftp_uploaded": False, "sftp_error": str(e)}

    def _validate_vendor_config(
        self, vendor_name: str, contract_id: Optional[Any] = None
    ) -> Optional[Dict]:
        """
        Validate vendor configuration.

        Args:
            vendor_name: Name of the vendor
            contract_id: Legacy unused parameter kept for backward compatibility

        Returns:
            Vendor configuration dictionary or None if invalid
        """
        try:
            del contract_id

            vendor_key = vendor_name.lower()
            vendor_config = get_vendor_sftp_config(vendor_key)

            if not vendor_config:
                logger.error(f"No SFTP configuration found for vendor: {vendor_name}")
                return None

            # Validate required configuration keys
            required_keys = ["secret_name", "secret_keys", "sftp_settings"]
            for key in required_keys:
                if key not in vendor_config:
                    logger.error(f"Missing required configuration key: {key}")
                    return None

            logger.info(f"Vendor configuration validated for: {vendor_name}")
            return vendor_config

        except Exception as e:
            logger.error(f"Error validating vendor configuration: {e}")
            return None

    def _create_error_result(
        self, error_message: str, start_time: datetime
    ) -> Dict[str, Any]:
        """
        Create standardized error result.

        Args:
            error_message: Error description
            start_time: Export start time

        Returns:
            Error result dictionary
        """
        return {
            "success": False,
            "errors": [error_message],
            "export_timestamp": start_time.isoformat(),
            "processing_time": (datetime.now() - start_time).total_seconds(),
        }

    def get_export_history(self, contract_id: str, limit: int = 10) -> List[Dict]:
        """
        Get recent export history for a contract.

        Args:
            contract_id: Contract ID
            limit: Maximum number of records to return

        Returns:
            List of export history records
        """
        try:
            # This would typically query a database or logging system
            # For now, return empty list as placeholder
            logger.info(f"Fetching export history for contract {contract_id}")
            return []

        except Exception as e:
            logger.error(f"Error fetching export history: {e}")
            return []

    def validate_provider_data(self, provider_records: List[Dict]) -> List[str]:
        """
        Validate provider data before export.

        Args:
            provider_records: List of provider records to validate

        Returns:
            List of validation errors
        """
        errors = []

        for i, record in enumerate(provider_records, 1):
            # Check required fields
            required_fields = ["provider_id", "name", "npi_number"]
            for field in required_fields:
                if not record.get(field):
                    errors.append(f"Record {i}: Missing required field '{field}'")

            # Validate NPI format (10 digits)
            npi = record.get("npi_number", "")
            if npi and not (npi.isdigit() and len(npi) == 10):
                errors.append(
                    f"Record {i}: Invalid NPI format '{npi}' (must be 10 digits)"
                )

            # Validate state code (2 characters)
            state = record.get("state_code", "")
            if state and len(state) != 2:
                errors.append(
                    f"Record {i}: Invalid state code '{state}' (must be 2 characters)"
                )

        if errors:
            logger.warning(f"Found {len(errors)} validation errors in provider data")

        return errors
