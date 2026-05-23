"""
NOMI Payment Service

This service handles the generation and delivery of NOMI payment files.
It fetches payment data from the API, transforms it according to NOMI specifications,
and generates text files with multiple record types.

Environment-specific behavior:
- Local: File saved to local output folder only (S3 and SFTP uploads skipped)
- Development/QA: File uploaded to S3 and SFTP (test paths), local file cleaned up on success
- Production: File uploaded to S3 and SFTP, local file cleaned up on success
"""

import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

from app.utils.rest_client import RestClient
from app.utils.sftp_util import create_sftp_client_from_vendor_config, SFTPError
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.s3util import S3Utils
from app.utils.nomi_payment_generator import NomiPaymentGenerator
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import API_ENV, ENV_S3_BUCKET
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class NomiPaymentService:
    """Service for processing NOMI payment files."""

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize NOMI payment service.

        Args:
            config_path: Path to layout configuration file
        """
        self.config_path = config_path or "app/config/nomi_payment_layout.json"
        self.generator = NomiPaymentGenerator(self.config_path)
        self.api_env = os.getenv(API_ENV, 'production').lower()
        self.core_api_base_url = os.getenv('COREAPI_BASE_URL', 'http://localhost:8006')
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.secrets_manager = SecretsManagerUtils()
        self.sftp_client = None
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)

        logger.info(f"Initialized NomiPaymentService (Environment: {self.api_env})")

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

    def _is_last_page(self, current_page: int, total_pages: int, page_records: List, page_limit: int) -> bool:
        """
        Determine if current page is the last page.

        Args:
            current_page: Current page number
            total_pages: Total number of pages
            page_records: Records from current page
            page_limit: Expected page limit

        Returns:
            True if this is the last page, False otherwise
        """
        if current_page >= total_pages:
            logger.info(f"Reached last page ({current_page}/{total_pages})")
            return True

        if len(page_records) < page_limit:
            logger.info(f"Page {current_page} has {len(page_records)} records (less than limit {page_limit}), "
                      f"indicating last page")
            return True

        return False

    def _fetch_single_page(self, params: Dict, current_page: int) -> Optional[Dict]:
        """
        Fetch a single page of payment data.

        Args:
            params: API parameters
            current_page: Page number to fetch

        Returns:
            API response data or None if invalid
        """
        params['page'] = current_page
        logger.info(f"Fetching page {current_page} with limit {params['limit']}")

        data = self.rest_client.fetch_data("nomi-payment", params=params)

        if not isinstance(data, dict):
            logger.warning(f"Unexpected API response format on page {current_page}")
            return None

        return data

    def fetch_payment_data(self, paid_date: Optional[str] = None, params: Optional[Dict] = None) -> List[Dict]:
        """
        Fetch payment data from API with pagination support to get all records.

        Args:
            paid_date: Optional specific payment date filter (YYYY-MM-DD format).
                       When omitted the API returns all available records.
            params: Additional API parameters

        Returns:
            List of all payment records across all pages
        """
        try:
            all_records = []
            current_page = 1
            total_pages = None
            params = self._initialize_fetch_params(params)

            # Add paid_date filter only when provided
            if paid_date:
                params['paid_date'] = paid_date

            date_label = paid_date if paid_date else "all dates"
            logger.info(f"Starting to fetch NOMI payment data for {date_label}")

            while current_page <= 1000:  # Safety limit
                data = self._fetch_single_page(params, current_page)

                if data is None:
                    break

                page_records = data.get('data', [])
                pagination_info = data.get('pagination', {})

                if not page_records:
                    logger.info(f"No payment data found on page {current_page}")
                    break

                all_records.extend(page_records)

                current_count = len(all_records)
                total_count = pagination_info.get('total', 'unknown')
                logger.info(f"Fetched {len(page_records)} records from page {current_page}. "
                          f"Total so far: {current_count}/{total_count}")

                if total_pages is None:
                    total_pages = pagination_info.get('total_pages', 1)
                    logger.info(f"Total pages to process: {total_pages}")

                page_limit = pagination_info.get('limit', params.get('limit', 1000))
                if self._is_last_page(current_page, total_pages, page_records, page_limit):
                    break

                current_page += 1

            if current_page > 1000:
                logger.warning("Reached safety limit of 1000 pages, stopping pagination")

            logger.info(f"Completed fetching payment data. Total records retrieved: {len(all_records)} "
                       f"from {current_page} pages")

            return all_records

        except Exception as e:
            logger.error(f"Error fetching payment data: {e}")
            return []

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
        date_str = now.strftime("%Y%m%d")
        time_str = now.strftime("%H%M%S")
        filename = self.generator.generate_filename(date_str=date_str, time_str=time_str)
        local_file_path = f"{output_dir}/{filename}"
        return local_file_path, filename

    def _initialize_sftp_client(self) -> None:
        """Initialize SFTP client using vendor configuration."""
        try:
            vendor_config = get_vendor_sftp_config("nomi-idcard")
            if not vendor_config:
                raise SFTPError("NOMI SFTP configuration not found")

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

            # Create S3 key with nomi/payment/ prefix
            s3_key = f"nomi/payment/{filename}"

            logger.info(f"Uploading file to S3: {local_file_path} -> s3://{self.s3_bucket}/{s3_key}")

            # Initialize S3 utility
            s3_util = S3Utils(bucket_name=self.s3_bucket)

            # Prepare metadata
            metadata = {
                'environment': self.api_env,
                'upload_timestamp': datetime.now().isoformat(),
                'vendor': 'nomi',
                'file_type': 'payment',
                'source': 'tpa'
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
        S3 and SFTP uploads are skipped; the file is retained in the local output folder.

        Args:
            file_path: Path to the generated file

        Returns:
            Always True — file saved locally is considered a success
        """
        logger.info(f"Local environment detected ({self.api_env})")
        logger.info(f"S3 and SFTP uploads skipped — file saved locally: {file_path}")
        return True

    def _handle_development_environment(self, file_path: str, filename: str) -> bool:
        """
        Handle file processing for development/qa environment.
        Uploads to both S3 and SFTP test path.

        Args:
            file_path: Path to the generated file
            filename: Name of the file

        Returns:
            True if both S3 and SFTP uploads succeeded, False otherwise
        """
        logger.info(f"Development/QA environment detected ({self.api_env})")
        upload_results = []

        # Upload to S3
        logger.info("Uploading file to S3")
        s3_success = self._upload_to_s3(file_path, filename)
        upload_results.append(("S3", s3_success))

        # Upload to SFTP test path
        logger.info("Uploading file to SFTP test path")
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

        return all(success for _, success in upload_results)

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
        elif self.api_env in ['development', 'qa']:
            return self._handle_development_environment(file_path, filename)
        else:
            return self._handle_production_environment(file_path, filename)

    def _get_sftp_remote_directory(self) -> str:
        """
        Get the remote SFTP directory based on environment.

        Returns:
            Remote directory path with trailing slash
        """
        vendor_config = get_vendor_sftp_config("nomi-idcard")
        payments_settings = vendor_config['sftp_settings']['payments']

        # Determine remote directory based on environment
        if self.api_env in ['development', 'local', 'qa']:
            remote_directory = payments_settings.get('remote_directory', '/nomi/payment')
        else:
            remote_directory = payments_settings.get('remote_directory_prod', '/nomi/payment')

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
            logger.error(f"Error uploading file to NOMI SFTP: {e}")
            return False

    def process_payment_file(self, paid_date: Optional[str] = None,
                            api_params: Optional[Dict] = None, output_dir: str = "temp") -> bool:
        """
        Main method to process payment file generation.

        Args:
            paid_date: Optional specific payment date filter (YYYY-MM-DD format).
                       When omitted the API returns all available records.
            api_params: Additional API parameters
            output_dir: Directory for output files

        Returns:
            True if successful, False otherwise
        """
        try:
            # Generate file path
            file_path, filename = self._generate_file_path(output_dir)

            logger.info(f"Starting NOMI payment file generation: {filename}")

            # Fetch payment data from API
            date_label = paid_date if paid_date else "all dates"
            logger.info(f"Fetching payment data for {date_label}")
            payment_data = self.fetch_payment_data(paid_date, api_params)

            if not payment_data:
                logger.warning("No payment data received from API")
                return False

            logger.info(f"Retrieved {len(payment_data)} payment records")

            # Generate file using generator
            logger.info(f"Generating payment file: {file_path}")
            result = self.generator.generate_file(payment_data, file_path)

            if not result.get('success'):
                error_msg = f"Failed to generate file: {result.get('error')}"
                logger.error(error_msg)
                return False

            logger.info(f"File generated successfully: {result.get('filename')}")
            logger.info(f"Records processed: {result.get('total_records')}")

            # Handle different environments using dedicated methods
            return self._handle_file_upload_by_environment(file_path, filename)

        except Exception as e:
            logger.error(f"Error processing NOMI payment file: {e}", exc_info=True)
            return False
