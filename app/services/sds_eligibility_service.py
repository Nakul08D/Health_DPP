"""
SDS Eligibility Service

This service handles the generation and delivery of eligibility files for SDS.
It fetches member data from the API, transforms it according to SDS specifications,
and generates pipe-delimited files.

Environment-specific behavior:
- Local: File saved locally only (no S3 or SFTP uploads)
- Development: File uploaded to S3 only (SFTP upload skipped)
- Production: File uploaded to both S3 and SFTP
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

from app.utils.rest_client import RestClient
from app.utils.sftp_util import create_sftp_client_from_vendor_config, SFTPError
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.s3util import S3Utils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import API_ENV, ENV_S3_BUCKET
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class SDSEligibilityService:
    """Service for processing SDS eligibility files."""
    
    def __init__(self, config_path: str = None):
        """
        Initialize SDS eligibility service.

        Args:
            config_path: Path to layout configuration file
        """
        if config_path:
            self.config_path = config_path
        else:
            # Resolve path relative to this file's location
            service_dir = Path(__file__).parent.parent
            self.config_path = str(service_dir / "config" / "sds_eligibility_layout.json")

        self.layout_config = self._load_layout_config()
        self.api_env = os.getenv(API_ENV, 'production').lower()
        self.core_api_base_url = os.getenv('COREAPI_BASE_URL', 'http://localhost:3000')
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.secrets_manager = SecretsManagerUtils()
        self.sftp_client = None
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)
        
        logger.info(f"Initialized SDSEligibilityService (Environment: {self.api_env})")
    
    def _load_layout_config(self) -> Dict:
        """Load the SDS eligibility layout configuration."""
        try:
            with open(self.config_path, 'r') as file:
                return json.load(file)
        except FileNotFoundError:
            logger.error(f"Layout config file not found: {self.config_path}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in layout config: {e}")
            raise
    
    def _initialize_fetch_params(self, params: Optional[Dict]) -> Dict:
        """
        Initialize and validate fetch parameters.

        Args:
            params: Optional API parameters

        Returns:
            Initialized parameters with defaults
        """
        if params is None:
            params = {}
        if 'limit' not in params:
            params['limit'] = 1000  # Default page size
        return params

    def _is_last_page(self, current_page: int, total_pages: int, page_members: List, page_limit: int) -> bool:
        """
        Determine if current page is the last page.

        Args:
            current_page: Current page number
            total_pages: Total number of pages
            page_members: Members from current page
            page_limit: Expected page limit

        Returns:
            True if this is the last page, False otherwise
        """
        if current_page >= total_pages:
            logger.info(f"Reached last page ({current_page}/{total_pages})")
            return True

        if len(page_members) < page_limit:
            logger.info(f"Page {current_page} has {len(page_members)} records (less than limit {page_limit}), "
                      f"indicating last page")
            return True

        return False

    def _fetch_single_page(self, params: Dict, current_page: int) -> Optional[Dict]:
        """
        Fetch a single page of member data.

        Args:
            params: API parameters
            current_page: Page number to fetch

        Returns:
            API response data or None if invalid
        """
        params['page'] = current_page
        logger.info(f"Fetching page {current_page} with limit {params['limit']}")

        data = self.rest_client.fetch_data("eligibility/sds-eligibility", params=params)

        if not isinstance(data, dict):
            logger.warning(f"Unexpected API response format on page {current_page}")
            return None

        return data

    def fetch_member_data(self, params: Optional[Dict] = None) -> List[Dict]:
        """
        Fetch member data from API with pagination support to get all records.

        Args:
            params: Additional API parameters

        Returns:
            List of all member records across all pages
        """
        try:
            all_members = []
            current_page = 1
            total_pages = None
            params = self._initialize_fetch_params(params)

            logger.info("Starting to fetch SDS eligibility member data")

            while current_page <= 1000:  # Safety limit
                data = self._fetch_single_page(params, current_page)

                if data is None:
                    break

                page_members = data.get('data', [])
                pagination_info = data.get('pagination', {})

                if not page_members:
                    logger.info(f"No member data found on page {current_page}")
                    break

                all_members.extend(page_members)

                current_count = len(all_members)
                total_records = pagination_info.get('total', 'unknown')
                logger.info(f"Fetched {len(page_members)} members from page {current_page}. "
                          f"Total so far: {current_count}/{total_records}")

                if total_pages is None:
                    total_pages = pagination_info.get('pages', 1)
                    logger.info(f"Total pages to process: {total_pages}")

                page_limit = pagination_info.get('limit', params.get('limit', 1000))
                if self._is_last_page(current_page, total_pages, page_members, page_limit):
                    break

                current_page += 1

            if current_page > 1000:
                logger.warning("Reached safety limit of 1000 pages, stopping pagination")

            logger.info(f"Completed fetching member data. Total members retrieved: {len(all_members)} "
                       f"from {current_page} pages")

            return all_members

        except Exception as e:
            logger.error(f"Error fetching member data: {e}")
            return []

    def _transform_member_data(self, member: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform member data according to SDS specifications.

        Args:
            member: Raw member data from API

        Returns:
            Transformed member data
        """
        # Return member data as-is since API already provides the correct format
        return member

    def _generate_filename(self) -> str:
        """
        Generate filename for SDS eligibility file.

        Returns:
            Generated filename
        """
        date_str = datetime.now().strftime("%Y%m%d")
        template = self.layout_config.get('fileNameTemplate', 'SDS_Eligibility_{date}')
        filename = template.replace('{date}', date_str)
        return f"{filename}.txt"

    def _generate_file_content(self, members_data: List[Dict]) -> str:
        """
        Generate pipe-delimited file content from member data.

        Args:
            members_data: List of member records

        Returns:
            File content as string
        """
        delimiter = self.layout_config.get('delimiter', '|')
        field_mappings = self.layout_config.get('field_mappings', {})

        # Get field names in order
        field_names = list(field_mappings.keys())

        # Build header row
        lines = []
        if self.layout_config.get('hasHeader', True):
            lines.append(delimiter.join(field_names))

        # Build data rows
        for member in members_data:
            transformed_member = self._transform_member_data(member)
            row_values = []

            for field_name in field_names:
                field_config = field_mappings[field_name]
                source_field = field_config.get('source', field_name)
                value = transformed_member.get(source_field, '')

                # Convert None to empty string
                if value is None:
                    value = ''

                # Convert to string
                value = str(value)

                row_values.append(value)

            lines.append(delimiter.join(row_values))

        return '\n'.join(lines)

    def _initialize_sftp_client(self) -> None:
        """Initialize SFTP client using vendor configuration."""
        try:
            vendor_config = get_vendor_sftp_config("sds-eligibility")
            if not vendor_config:
                raise SFTPError("SDS SFTP configuration not found")

            secret_name = vendor_config['secret_name']
            secrets_data = self.secrets_manager.get_secret(secret_name)

            if not secrets_data:
                raise SFTPError(f"Failed to retrieve secrets for {secret_name}")

            self.sftp_client = create_sftp_client_from_vendor_config(vendor_config, secrets_data)
            self.sftp_client.connect()

            logger.info("SFTP client initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize SFTP client: {e}")
            raise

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
                logger.warning("S3_BUCKET environment variable not set, skipping S3 upload")
                return False

            # Create S3 key with sds/eligibility/ prefix
            s3_key = f"sds/eligibility/{filename}"

            logger.info(f"Uploading file to S3: {local_file_path} -> s3://{self.s3_bucket}/{s3_key}")

            # Initialize S3 utility
            s3_util = S3Utils(bucket_name=self.s3_bucket)

            # Prepare metadata
            metadata = {
                'environment': self.api_env,
                'upload_timestamp': datetime.now().isoformat(),
                'vendor': 'sds',
                'file_type': 'eligibility'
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
            logger.error(f"Error uploading file to S3: {e}")
            return False

    def _cleanup_local_file(self, file_path: str) -> None:
        """
        Clean up local file after successful upload.

        Args:
            file_path: Path to the local file to remove
        """
        try:
            os.remove(file_path)
            logger.info(f"Cleaned up local file: {file_path}")
        except Exception as e:
            logger.warning(f"Failed to clean up local file: {e}")

    def _handle_local_environment(self, file_path: str) -> bool:
        """
        Handle file processing for local environment.

        Args:
            file_path: Path to the generated file

        Returns:
            True (file saved locally, no uploads)
        """
        logger.info(f"Local environment detected ({self.api_env})")
        logger.info(f"Skipping S3 and SFTP uploads - file saved locally: {file_path}")
        logger.info("SDS eligibility file generated successfully (local mode)")
        return True

    def _handle_development_environment(self, file_path: str, filename: str) -> bool:
        """
        Handle file processing for development environment.
        Uploads to S3 only, skips SFTP.

        Args:
            file_path: Path to the generated file
            filename: Name of the file

        Returns:
            True if S3 upload successful, False otherwise
        """
        logger.info(f"Development environment detected ({self.api_env})")
        logger.info("Uploading file to S3 only (SFTP upload skipped for development)")

        s3_success = self._upload_to_s3(file_path, filename)

        if s3_success:
            logger.info("S3 upload successful")
            self._cleanup_local_file(file_path)
            return True
        else:
            logger.error("S3 upload failed")
            return False

    def _handle_production_environment(self, file_path: str, filename: str) -> bool:
        """
        Handle file processing for production environment.
        Uploads to both S3 and SFTP.

        Args:
            file_path: Path to the generated file
            filename: Name of the file

        Returns:
            True if both S3 and SFTP uploads succeeded, False otherwise
        """
        logger.info(f"Production environment detected ({self.api_env})")
        upload_results = []

        # Upload to S3
        logger.info("Uploading file to S3")
        s3_success = self._upload_to_s3(file_path, filename)
        upload_results.append(("S3", s3_success))

        # Upload to SFTP
        logger.info("Uploading file to SFTP")
        sftp_success = self.upload_to_sftp(file_path, filename)
        upload_results.append(("SFTP", sftp_success))

        # Log upload results
        for destination, success in upload_results:
            status = "successful" if success else "failed"
            logger.info(f"{destination} upload {status}")

        # Clean up SFTP client
        if self.sftp_client:
            self.sftp_client.disconnect()
            self.sftp_client = None

        # Clean up local file after successful uploads
        if all(success for _, success in upload_results):
            self._cleanup_local_file(file_path)

        # Return True only if both uploads succeeded
        return all(success for _, success in upload_results)

    def _handle_file_upload_by_environment(self, file_path: str, filename: str) -> bool:
        """
        Route file upload to appropriate handler based on environment.

        Args:
            file_path: Path to the generated file
            filename: Name of the file

        Returns:
            True if successful, False otherwise
        """
        if self.api_env in ['local']:
            return self._handle_local_environment(file_path)
        elif self.api_env in ['development']:
            return self._handle_development_environment(file_path, filename)
        else:
            return self._handle_production_environment(file_path, filename)

    def _generate_and_write_file(self, api_params: Optional[Dict], output_dir: str) -> tuple[str, str]:
        """
        Generate eligibility file and write to disk.

        Args:
            api_params: Additional API parameters
            output_dir: Directory for output files

        Returns:
            Tuple of (file_path, filename) if successful

        Raises:
            ValueError: If no member data received from API
        """
        # Create output directory if it doesn't exist
        Path(output_dir).mkdir(parents=True, exist_ok=True)

        # Generate filename
        filename = self._generate_filename()
        file_path = os.path.join(output_dir, filename)

        logger.info(f"Starting SDS eligibility file generation: {filename}")

        # Fetch member data from API
        logger.info("Fetching member data from API")
        members_data = self.fetch_member_data(api_params)

        if not members_data:
            logger.warning("No member data received from API")
            raise ValueError("No member data received from API")

        logger.info(f"Retrieved {len(members_data)} member records")

        # Generate file content
        logger.info("Generating file content")
        file_content = self._generate_file_content(members_data)

        # Write file to disk
        logger.info(f"Writing file to: {file_path}")
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(file_content)

        logger.info(f"File generated successfully: {file_path}")

        return file_path, filename

    def _get_sftp_remote_directory(self) -> str:
        """
        Get the remote SFTP directory based on environment.

        Returns:
            Remote directory path with trailing slash
        """
        vendor_config = get_vendor_sftp_config("sds-eligibility")
        sftp_settings = vendor_config['sftp_settings']

        # Determine remote directory based on environment
        if self.api_env in ['development', 'local']:
            remote_directory = sftp_settings.get('remote_directory', '/home/qualexaftp/in')
        else:
            remote_directory = sftp_settings.get('remote_directory_prod', '/home/qualexaftp/in')

        # Ensure remote directory ends with /
        if not remote_directory.endswith('/'):
            remote_directory += '/'

        return remote_directory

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

            # Get remote directory and construct full path
            remote_directory = self._get_sftp_remote_directory()
            remote_path = f"{remote_directory}{remote_filename}"

            logger.info(f"Uploading file to SFTP: {local_file_path} -> {remote_path}")

            # Upload file
            self.sftp_client.upload_file(local_file_path, remote_path)

            logger.info(f"Successfully uploaded file to SFTP: {remote_path}")
            return True

        except Exception as e:
            logger.error(f"Error uploading file to SDS SFTP: {e}")
            return False

    def process_eligibility_file(self, api_params: Optional[Dict] = None, output_dir: str = "temp") -> bool:
        """
        Main method to process eligibility file generation.

        Args:
            api_params: Additional API parameters
            output_dir: Directory for output files

        Returns:
            True if successful, False otherwise
        """
        try:
            # Generate and write file to disk
            file_path, filename = self._generate_and_write_file(api_params, output_dir)

            # Handle different environments using dedicated methods
            return self._handle_file_upload_by_environment(file_path, filename)

        except ValueError:
            # No member data received - already logged in helper method
            return False
        except Exception as e:
            logger.error(f"Error processing SDS eligibility file: {e}", exc_info=True)
            return False

