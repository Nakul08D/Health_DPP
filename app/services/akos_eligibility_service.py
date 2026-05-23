"""
AKOS Eligibility Service

This service handles the generation of AKOS eligibility files for VPC and DPC file types.
It fetches data from the Core API endpoint /eligibility/akos with file_type parameter
and generates pipe-delimited text files.
"""

import json
import csv
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any

from app.utils.rest_client import RestClient
from app.utils.sftp_util import create_sftp_client_from_vendor_config, SFTPError
from app.utils.s3util import S3Utils
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import API_ENV, ENV_S3_BUCKET
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class AKOSEligibilityService:
    """Service for generating AKOS eligibility files for VPC and DPC file types."""

    def __init__(self, config_path: str = None):
        """
        Initialize AKOS Eligibility Service.

        Args:
            config_path: Path to layout configuration file
        """
        self.config_path = config_path or "app/config/akos_eligibility_layout.json"
        self.layout_config = self._load_layout_config()
        self.api_env = os.getenv(API_ENV, 'production').lower()
        self.core_api_base_url = os.getenv('COREAPI_BASE_URL', 'http://localhost:3000')
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.secrets_manager = SecretsManagerUtils()
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)
        self.sftp_client = None
        self.vendor_config = None

    def _load_layout_config(self) -> Dict:
        """
        Load the AKOS eligibility layout configuration.

        Returns:
            Dictionary containing layout configuration

        Raises:
            FileNotFoundError: If config file not found
            json.JSONDecodeError: If config file contains invalid JSON
        """
        try:
            with open(self.config_path, 'r', encoding='utf-8') as file:
                return json.load(file)
        except FileNotFoundError:
            logger.error(f"Layout config file not found: {self.config_path}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in layout config: {e}")
            raise

    def _initialize_fetch_params(self, file_type: str, params: Dict = None) -> Dict:
        """
        Initialize and validate parameters for API fetch.

        Args:
            file_type: File type (VPC or DPC)
            params: Additional API parameters

        Returns:
            Initialized parameters dictionary
        """
        if params is None:
            params = {}

        params['file_type'] = file_type

        # Use a reasonable page size if not specified
        if 'limit' not in params:
            params['limit'] = 1000
        else:
            params['limit'] = min(params['limit'], 10000)

        return params

    def _should_stop_pagination(self, page_members: List[Dict], pagination_info: Dict, limit: int) -> bool:
        """
        Determine if pagination should stop.

        Args:
            page_members: Members from current page
            pagination_info: Pagination metadata
            limit: Page size limit

        Returns:
            True if pagination should stop, False otherwise
        """
        # No more pages available
        if not pagination_info.get('has_next', False):
            logger.info("No more pages available (has_next=False)")
            return True

        # Current page has fewer records than limit (indicates last page)
        if len(page_members) < limit:
            logger.info(f"Page has {len(page_members)} records "
                      f"(less than limit {limit}), indicating last page")
            return True

        return False

    def _fetch_single_page(self, params: Dict, current_page: int) -> tuple:
        """
        Fetch a single page of data from the API.

        Args:
            params: API parameters
            current_page: Current page number

        Returns:
            Tuple of (page_members, pagination_info, should_continue)
        """
        params['page'] = current_page
        logger.info(f"Fetching page {current_page} with limit {params['limit']}")

        data = self.rest_client.fetch_data("eligibility/akos", params=params)

        if not isinstance(data, dict):
            logger.warning(f"Unexpected API response format on page {current_page}")
            return [], {}, False

        page_members = data.get('data', [])
        pagination_info = data.get('pagination', {})

        if not page_members:
            logger.info(f"No member data found on page {current_page}")
            return [], pagination_info, False

        return page_members, pagination_info, True

    def fetch_member_data(self, file_type: str, params: Dict = None) -> List[Dict]:
        """
        Fetch member data from API with pagination support.

        Args:
            file_type: File type (VPC or DPC)
            params: Additional API parameters

        Returns:
            List of member records

        Raises:
            Exception: If API fetch fails
        """
        try:
            all_members = []
            current_page = 1
            total_pages = None

            params = self._initialize_fetch_params(file_type, params)
            logger.info(f"Starting to fetch member data for file_type: {file_type}")

            while True:
                page_members, pagination_info, should_continue = self._fetch_single_page(params, current_page)

                if not should_continue:
                    break

                # Add members from current page to total collection
                all_members.extend(page_members)

                # Log progress
                total_records = pagination_info.get('total', 'unknown')
                logger.info(f"Fetched {len(page_members)} members from page {current_page}. "
                          f"Total so far: {len(all_members)}/{total_records}")

                # Update total pages on first iteration
                if total_pages is None and 'total_pages' in pagination_info:
                    total_pages = pagination_info['total_pages']
                    logger.info(f"Total pages to fetch: {total_pages}")

                # Check if we should stop pagination
                if self._should_stop_pagination(page_members, pagination_info, params['limit']):
                    break

                # Move to next page
                current_page += 1

            logger.info(f"Completed fetching member data for {file_type}. "
                       f"Total records retrieved: {len(all_members)} from {current_page} pages")

            return all_members

        except Exception as e:
            logger.error(f"Error fetching member data for {file_type}: {e}", exc_info=True)
            raise



    def _validate_date_format(self, value: str, field_name: str) -> bool:
        """
        Validate date format according to validation rules.

        Args:
            value: Date value to validate
            field_name: Name of the field being validated

        Returns:
            True if valid or empty, False otherwise
        """
        if not value or value == '':
            return True

        validation_rules = self.layout_config.get('validation_rules', {})
        expected_format = validation_rules.get('date_format', 'YYYY-MM-DD')

        # Convert format string to regex pattern
        # YYYY-MM-DD -> ^\d{4}-\d{2}-\d{2}$
        if expected_format == 'YYYY-MM-DD':
            import re
            pattern = r'^\d{4}-\d{2}-\d{2}$'
            if not re.match(pattern, value):
                logger.warning(f"Invalid date format for {field_name}: '{value}'. Expected format: {expected_format}")
                return False

            # Additional validation: check if it's a valid date
            try:
                from datetime import datetime
                datetime.strptime(value, '%Y-%m-%d')
                return True
            except ValueError:
                logger.warning(f"Invalid date value for {field_name}: '{value}'. Not a valid calendar date")
                return False

        return True

    def _normalize_field_value(self, value: Any) -> str:
        """
        Normalize field value to string format.

        Args:
            value: Raw field value

        Returns:
            Normalized string value
        """
        if value is None or value == '':
            return ''
        return str(value)

    def _validate_required_field(self, value: str, field_name: str, field_config: Dict, member: Dict) -> None:
        """
        Validate required field constraint and log errors if missing.

        Args:
            value: Field value to validate
            field_name: Name of the field
            field_config: Field configuration from layout
            member: Full member data for context in error messages
        """
        is_required = field_config.get('required', False)

        if is_required and (not value or value == ''):
            member_id = member.get('External_ID', 'unknown')
            logger.error(
                f"Required field '{field_name}' is missing or empty "
                f"for member {member_id}"
            )

    def _validate_max_length(self, value: str, field_name: str, field_config: Dict, member: Dict) -> str:
        """
        Validate and enforce max_length constraint by truncating if necessary.

        Args:
            value: Field value to validate
            field_name: Name of the field
            field_config: Field configuration from layout
            member: Full member data for context in error messages

        Returns:
            Truncated value if it exceeds max_length, otherwise original value
        """
        if not value or value == '':
            return value

        max_length = field_config.get('max_length')

        if max_length and len(value) > max_length:
            member_id = member.get('External_ID', 'unknown')
            logger.warning(
                f"Field '{field_name}' exceeds max_length ({len(value)} > {max_length}), "
                f"truncating for member {member_id}: '{value}' -> '{value[:max_length]}'"
            )
            return value[:max_length]

        return value

    def _validate_and_log_date_field(self, value: str, field_name: str, field_config: Dict, member: Dict) -> None:
        """
        Validate date field and log errors if validation fails.

        Args:
            value: Field value to validate
            field_name: Name of the field
            field_config: Field configuration
            member: Member data for error logging
        """
        field_format = field_config.get('format')
        if not field_format:
            return

        if 'date' not in field_format.lower():
            return

        if self._validate_date_format(value, field_name):
            return

        member_id = member.get('External_ID', 'unknown')
        logger.error(
            f"Date validation failed for field '{field_name}' "
            f"with value '{value}' in member {member_id}"
        )

    def _map_member_data(self, member: Dict) -> Dict:
        """
        Map member data to output format based on field mappings.

        Args:
            member: Raw member data from API

        Returns:
            Mapped member data
        """
        mapped_data = {}
        field_mappings = self.layout_config.get('field_mappings', {})

        for field_name, field_config in field_mappings.items():
            source_field = field_config.get('source')
            raw_value = member.get(source_field, '')

            # Normalize value
            value = self._normalize_field_value(raw_value)

            # Validate required constraint
            self._validate_required_field(value, field_name, field_config, member)

            # Validate and enforce max_length constraint
            value = self._validate_max_length(value, field_name, field_config, member)

            # Validate date format
            self._validate_and_log_date_field(value, field_name, field_config, member)

            mapped_data[field_name] = value

        return mapped_data

    def _generate_filename(self, file_type: str, timestamp_str: str) -> str:
        """
        Generate filename based on layout configuration.

        Args:
            file_type: File type (VPC or DPC)
            timestamp_str: Timestamp string

        Returns:
            Generated filename
        """
        file_config = self.layout_config.get('file_config', {})

        # Determine pattern based on environment
        if self.api_env.lower() in ['local', 'development', 'qa']:
            pattern = file_config.get('test_pattern', 'AKOS_Eligibility_{file_type}_TEST_{timestamp}.txt')
        else:
            pattern = file_config.get('production_pattern', 'AKOS_Eligibility_{file_type}_{timestamp}.txt')

        # Replace placeholders
        filename = pattern.replace('{file_type}', file_type).replace('{timestamp}', timestamp_str)

        logger.info(f"Generated filename: {filename}")
        return filename

    def generate_txt_file(self, members_data: List[Dict], output_path: str) -> str:
        """
        Generate pipe-delimited text file from member data.

        Args:
            members_data: List of member records
            output_path: Path to output file

        Returns:
            Path to generated file

        Raises:
            Exception: If file generation fails
        """
        try:
            headers = self.layout_config.get('headers', [])
            delimiter = self.layout_config.get('delimiter', '|')

            # Map member data
            mapped_members = [self._map_member_data(member) for member in members_data]

            # Write to file
            with open(output_path, 'w', newline='', encoding='utf-8') as file:
                writer = csv.DictWriter(file, fieldnames=headers, delimiter=delimiter, extrasaction='ignore')

                # Write header if configured
                if self.layout_config.get('has_header', True):
                    writer.writeheader()

                # Write data rows
                writer.writerows(mapped_members)

            logger.info(f"Generated TXT file with {len(mapped_members)} records: {output_path}")
            return output_path

        except Exception as e:
            logger.error(f"Error generating TXT file: {e}", exc_info=True)
            raise

    def _generate_empty_file_with_headers(self, output_path: str) -> None:
        """
        Generate empty file with headers only.

        Args:
            output_path: Path to output file

        Raises:
            Exception: If file generation fails
        """
        try:
            headers = self.layout_config.get('headers', [])
            delimiter = self.layout_config.get('delimiter', '|')

            with open(output_path, 'w', newline='', encoding='utf-8') as file:
                writer = csv.DictWriter(file, fieldnames=headers, delimiter=delimiter)
                if self.layout_config.get('has_header', True):
                    writer.writeheader()

            logger.info(f"Generated empty file with headers: {output_path}")

        except Exception as e:
            logger.error(f"Error generating empty file: {e}", exc_info=True)
            raise

    def _upload_to_s3(self, local_file_path: str, filename: str, file_type: str) -> bool:
        """
        Upload file to S3.

        Args:
            local_file_path: Path to local file
            filename: Name of the file
            file_type: File type (VPC or DPC)

        Returns:
            True if upload successful, False otherwise
        """
        try:
            if not self.s3_bucket:
                logger.warning("S3_BUCKET environment variable not set, skipping S3 upload")
                return False

            # Create S3 key with akos/eligibility/ prefix
            s3_key = f"akos/eligibility/{file_type}/{filename}"

            logger.info(f"Uploading file to S3: {local_file_path} -> s3://{self.s3_bucket}/{s3_key}")

            # Initialize S3 utility
            s3_util = S3Utils(bucket_name=self.s3_bucket)

            # Prepare metadata
            metadata = {
                'environment': self.api_env,
                'upload_timestamp': datetime.now().isoformat(),
                'vendor': 'akos',
                'file_type': file_type.lower()
            }

            # Upload file with metadata
            s3_url = s3_util.upload_file_with_metadata(
                local_file_path=local_file_path,
                bucket=self.s3_bucket,
                s3_key=s3_key,
                metadata=metadata
            )

            logger.info(f"Successfully uploaded file to S3: {s3_url}")
            return True

        except Exception as e:
            logger.error(f"Error uploading file to S3: {e}", exc_info=True)
            return False

    def _initialize_sftp_client(self) -> None:
        """
        Initialize SFTP client using AKOS vendor configuration and secrets manager.

        Retrieves vendor configuration, fetches secrets from AWS Secrets Manager,
        and creates SFTP client with proper authentication.
        Stores vendor configuration as instance variable for reuse.

        Raises:
            SFTPError: If vendor configuration not found or secrets retrieval fails
            Exception: If SFTP client initialization fails
        """
        try:
            # Get AKOS vendor configuration and store it for reuse
            self.vendor_config = get_vendor_sftp_config('akos-eligibility')
            if not self.vendor_config:
                raise SFTPError("AKOS vendor configuration not found")

            # Get secrets from AWS Secrets Manager
            secret_name = self.vendor_config['secret_name']
            logger.info(f"Retrieving AKOS SFTP secrets: {secret_name}")

            secrets_data = self.secrets_manager.get_secret(secret_name)
            if 'error' in secrets_data:
                raise SFTPError(f"Failed to retrieve AKOS SFTP secrets: {secrets_data['error']}")

            # Log connection details for debugging (without exposing sensitive data)
            host = secrets_data.get(self.vendor_config['secret_keys']['host'])
            username = secrets_data.get(self.vendor_config['secret_keys']['username'])
            logger.info(f"AKOS SFTP connection details - Host: {host}, Username: {username}")

            # Create SFTP client using vendor configuration
            self.sftp_client = create_sftp_client_from_vendor_config(self.vendor_config, secrets_data)
            logger.info("AKOS SFTP client initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize AKOS SFTP client: {e}")
            raise

    def upload_to_sftp(self, local_file_path: str, filename: str) -> bool:
        """
        Upload file to AKOS SFTP server.

        Note: SFTP upload is only performed in production environment.
        For development, QA, and local environments, SFTP upload is skipped.

        Args:
            local_file_path: Path to local file
            filename: Name of the file

        Returns:
            True if upload successful (or skipped for non-production), False otherwise
        """
        # Skip SFTP upload for non-production environments
        if self.api_env.lower() in ['development', 'qa', 'local']:
            logger.info(f"Skipping SFTP upload for AKOS in {self.api_env} environment")
            return True

        logger.info(f"Uploading file to AKOS SFTP: {filename}")

        try:
            # Initialize SFTP client if not already initialized
            if not self.sftp_client:
                self._initialize_sftp_client()

            # Use stored vendor configuration for remote directory
            sftp_settings = self.vendor_config['sftp_settings']

            # Determine remote directory based on environment
            if self.api_env in ['development', 'qa', 'local']:
                remote_directory = sftp_settings.get('remote_directory', '/upload/eligibility_from_qualexa')
            else:
                remote_directory = sftp_settings.get('remote_directory_prod', '/upload/eligibility_from_qualexa')

            # Construct full remote path
            remote_path = f"{remote_directory.rstrip('/')}/{filename}"

            logger.info(f"Uploading file to SFTP: {local_file_path} -> {remote_path}")

            # Upload file using SFTP client with context manager
            with self.sftp_client:
                success = self.sftp_client.upload_file(local_file_path, remote_path)

            # Clean up stale reference after context manager exits
            self.sftp_client = None

            if success:
                logger.info(f"Successfully uploaded file to AKOS SFTP: {remote_path}")
                return True
            else:
                logger.error("AKOS SFTP upload returned False")
                return False

        except Exception as e:
            # Clean up stale reference on error
            self.sftp_client = None

            # Check if it's a connection/network error and provide helpful diagnostics
            error_msg = str(e).lower()
            if any(keyword in error_msg for keyword in ['connection refused', 'connection timed out', 'timeout', '10060', 'network unreachable', 'no route to host']):
                logger.error(f"AKOS SFTP connection/network error: {e}", exc_info=True)
                logger.error("This may indicate IP whitelisting issues or network connectivity problems")
                logger.error("Please verify:")
                logger.error("1. Your IP address is whitelisted with AKOS")
                logger.error("2. Network connectivity to AKOS SFTP server")
                logger.error("3. Firewall rules allow outbound SFTP connections")
            else:
                logger.error(f"Error uploading file to AKOS SFTP: {e}", exc_info=True)

            return False

    def _cleanup_temp_file(self, file_path: str) -> None:
        """
        Clean up temporary file after upload.

        Args:
            file_path: Path to the temporary file to clean up
        """
        try:
            temp_path = Path(file_path)
            if temp_path.exists():
                temp_path.unlink()
                logger.info(f"Cleaned up temporary file: {file_path}")
        except Exception as e:
            logger.warning(f"Failed to clean up temporary file {file_path}: {e}")


    def _prepare_file_path(self, file_type: str, output_dir: str) -> tuple[str, str]:
        """
        Prepare output directory and generate file path.

        Args:
            file_type: File type (VPC or DPC)
            output_dir: Output directory for generated files

        Returns:
            Tuple of (local_file_path, filename)
        """
        Path(output_dir).mkdir(parents=True, exist_ok=True)

        timestamp_format = self.layout_config.get('file_config', {}).get('timestamp_format', 'YYYY_MM_DD')
        strftime_format = timestamp_format.replace('YYYY', '%Y').replace('MM', '%m').replace('DD', '%d')
        timestamp_str = datetime.now().strftime(strftime_format)
        filename = self._generate_filename(file_type, timestamp_str)
        local_file_path = f"{output_dir}/{filename}"

        return local_file_path, filename

    def _generate_file_content(self, file_type: str, local_file_path: str, api_params: Dict) -> None:
        """
        Fetch member data and generate file content.

        Args:
            file_type: File type (VPC or DPC)
            local_file_path: Path where file will be saved
            api_params: Additional API parameters
        """
        logger.info(f"Fetching member data for {file_type}")
        members_data = self.fetch_member_data(file_type, api_params)

        if not members_data:
            logger.warning(f"No member data received from API for {file_type} - generating empty file with headers")
            self._generate_empty_file_with_headers(local_file_path)
        else:
            logger.info(f"Generating TXT file with {len(members_data)} members: {local_file_path}")
            self.generate_txt_file(members_data, local_file_path)

    def _handle_production_upload_result(self, file_type: str, s3_success: bool, sftp_success: bool, local_file_path: str) -> bool:
        """
        Handle upload results for production environment.

        In production, both S3 and SFTP uploads are required for success.
        S3 provides backup/audit trail, SFTP is primary delivery to vendor.

        Args:
            file_type: File type (VPC or DPC)
            s3_success: Whether S3 upload succeeded
            sftp_success: Whether SFTP upload succeeded
            local_file_path: Path to local file for cleanup

        Returns:
            True if both S3 and SFTP uploads succeeded, False otherwise
        """
        # Check if both uploads succeeded
        if s3_success and sftp_success:
            logger.info(f"AKOS eligibility file for {file_type} delivered successfully via both S3 and SFTP")
            self._cleanup_temp_file(local_file_path)
            return True

        # Log specific failures
        if not s3_success and not sftp_success:
            logger.error(f"Both S3 and SFTP uploads failed for {file_type} - job failed")
        elif not s3_success:
            logger.error(f"S3 upload failed for {file_type} - job failed (S3 backup required in production)")
        elif not sftp_success:
            logger.error(f"SFTP upload failed for {file_type} - job failed (SFTP delivery required in production)")

        self._cleanup_temp_file(local_file_path)
        return False

    def _handle_dev_qa_upload_result(self, file_type: str, s3_success: bool, local_file_path: str) -> bool:
        """
        Handle upload results for dev/qa environment.

        Args:
            file_type: File type (VPC or DPC)
            s3_success: Whether S3 upload succeeded
            local_file_path: Path to local file for cleanup

        Returns:
            True if S3 upload succeeded, False otherwise
        """
        if s3_success:
            logger.info(f"AKOS eligibility file for {file_type} uploaded successfully to S3")
            self._cleanup_temp_file(local_file_path)
            return True

        logger.error(f"S3 upload failed for {file_type} file")
        self._cleanup_temp_file(local_file_path)
        return False

    def _perform_uploads(self, file_type: str, local_file_path: str, filename: str) -> tuple[bool, bool]:
        """
        Perform S3 and SFTP uploads and log results.

        Args:
            file_type: File type (VPC or DPC)
            local_file_path: Path to local file
            filename: Name of the file

        Returns:
            Tuple of (s3_success, sftp_success)
        """
        logger.info(f"Uploading {file_type} file to S3")
        s3_success = self._upload_to_s3(local_file_path, filename, file_type)

        logger.info(f"Uploading {file_type} file to SFTP")
        sftp_success = self.upload_to_sftp(local_file_path, filename)

        # Log upload results
        for destination, success in [("S3", s3_success), ("SFTP", sftp_success)]:
            if success:
                logger.info(f"{file_type} file uploaded successfully to {destination}")
            else:
                logger.error(f"{file_type} file upload to {destination} failed")

        return s3_success, sftp_success

    def process_eligibility_file(
        self,
        file_type: str,
        api_params: Dict = None,
        output_dir: str = "temp"
    ) -> bool:
        """
        Main method to process eligibility file generation for a specific file type.

        Generates file, uploads to S3 and SFTP based on environment.
        - Local: File saved locally only
        - Dev/QA: S3 upload required, SFTP skipped
        - Production: Both S3 and SFTP uploads required (S3 for backup/audit, SFTP for delivery)

        Args:
            file_type: File type (VPC or DPC)
            api_params: Additional API parameters
            output_dir: Output directory for generated files (default: "temp")

        Returns:
            True if successful, False otherwise
        """
        try:
            local_file_path, filename = self._prepare_file_path(file_type, output_dir)

            logger.info(f"Processing AKOS eligibility file for {file_type}")
            logger.info(f"Output file: {local_file_path}")

            self._generate_file_content(file_type, local_file_path, api_params)

            # Handle local environment
            if self.api_env.lower() in ['local']:
                logger.info(f"Local environment detected ({self.api_env})")
                logger.info(f"File saved locally: {local_file_path}")
                logger.info(f"AKOS eligibility file for {file_type} generated successfully (local mode)")
                return True

            # Handle non-local environments (dev/qa/production)
            s3_success, sftp_success = self._perform_uploads(file_type, local_file_path, filename)

            # Determine success based on environment
            if self.api_env.lower() in ['production']:
                return self._handle_production_upload_result(file_type, s3_success, sftp_success, local_file_path)

            return self._handle_dev_qa_upload_result(file_type, s3_success, local_file_path)

        except Exception as e:
            logger.error(f"Error processing eligibility file for {file_type}: {e}", exc_info=True)
            return False

    def process_all_file_types(
        self,
        api_params: Dict = None,
        output_dir: str = "temp"
    ) -> Dict[str, bool]:
        """
        Process eligibility files for all file types (VPC and DPC) sequentially.

        Args:
            api_params: Additional API parameters
            output_dir: Output directory for generated files

        Returns:
            Dictionary with results for each file type
        """
        results = {}
        file_types = ['VPC', 'DPC']

        logger.info("=" * 80)
        logger.info("Starting AKOS eligibility file generation for all file types")
        logger.info("=" * 80)

        for file_type in file_types:
            logger.info(f"\n{'=' * 80}")
            logger.info(f"Processing file type: {file_type}")
            logger.info(f"{'=' * 80}\n")

            success = self.process_eligibility_file(
                file_type=file_type,
                api_params=api_params,
                output_dir=output_dir
            )

            results[file_type] = success

            if success:
                logger.info(f"{file_type} file generation completed successfully")
            else:
                logger.error(f"{file_type} file generation failed")

        logger.info("\n" + "=" * 80)
        logger.info("AKOS eligibility file generation summary:")
        logger.info("=" * 80)
        for file_type, success in results.items():
            status = "SUCCESS" if success else "FAILED"
            logger.info(f"{file_type}: {status}")
        logger.info("=" * 80)

        return results

