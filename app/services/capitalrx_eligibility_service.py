"""
CapitalRX Eligibility File Service.

This service reads eligibility files from S3 bucket, renames them with current date/time,
and uploads them to CapitalRX SFTP server.
"""

import os
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
    after_log
)

from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import CAPITALRX_BASE_PREFIX, SFTP_CONNECTION_RETRIES
from app.utils.s3util import S3Utils
from app.utils.sftp_util import SFTPUtil, SFTPError
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)

# Constants for environment types
PRODUCTION_ENVIRONMENTS = ('production', 'prod')
DEVELOPMENT_ENVIRONMENTS = ('development', 'dev')
ALL_PRODUCTION_ENVS = ('development', 'production', 'prod')


class CapitalRXEligibilityService:
    """Service for processing CapitalRX eligibility files from S3 to SFTP."""

    def __init__(self, s3_bucket: Optional[str] = None, s3_prefix: Optional[str] = None,
                 working_dir: Optional[str] = None):
        """
        Initialize CapitalRX eligibility service.

        Args:
            s3_bucket: S3 bucket name containing CapitalRX files
            s3_prefix: S3 key prefix for CapitalRX files (default: from CAPITALRX_BASE_PREFIX constant)
            working_dir: Working directory for file downloads (default: "capitalrx_eligibility")
        """
        self.s3_bucket = s3_bucket or os.getenv('S3_BUCKET')
        self.s3_prefix = s3_prefix or CAPITALRX_BASE_PREFIX
        self.vendor_name = 'capitalrx'
        self.api_env = os.getenv('API_ENV', 'development').lower()

        # Set working directory for file downloads
        self.working_dir = working_dir or "capitalrx_eligibility"

        # Initialize S3 client
        self.s3_client = S3Utils(bucket_name=self.s3_bucket)

        # Get vendor SFTP configuration
        self.vendor_config = get_vendor_sftp_config(self.vendor_name)
        if not self.vendor_config:
            raise ValueError(f"SFTP configuration not found for vendor: {self.vendor_name}")

        logger.info(f"Initialized CapitalRX service with S3 bucket: {self.s3_bucket}, prefix: {self.s3_prefix}")
        logger.info(f"Working directory: {self.working_dir}")

    def _generate_filename(self, original_filename: str = None) -> str:
        """
        Generate CapitalRX filename with current date/time.

        Format: P_ELIG_STANDARD_MEDICARE_YYYYMMDD_PHHMMSS.CSV
        - P/T: Production/Test prefix
        - YYYYMMDD: Current date
        - PHHMMSS: Time with P prefix

        Args:
            original_filename: Original filename (optional, for logging)

        Returns:
            Generated filename
        """
        # Determine environment prefix
        env_prefix = "P" if self.api_env in ALL_PRODUCTION_ENVS else "T"

        # Get current date and time
        now = datetime.now()
        date_str = now.strftime("%Y%m%d")
        time_str = now.strftime("%H%M%S")

        # Build filename: P_ELIG_STANDARD_MEDICARE_YYYYMMDD_PHHMMSS.CSV
        filename = f"{env_prefix}_ELIG_STANDARD_MEDICARE_{date_str}_{env_prefix}{time_str}.CSV"

        logger.info(f"Generated filename: {filename}")
        if original_filename:
            logger.debug(f"Original filename: {original_filename}")

        return filename

    def _get_sftp_client(self) -> SFTPUtil:
        """
        Create and return SFTP client for CapitalRX.

        Returns:
            Configured SFTPUtil instance

        Raises:
            Exception: If SFTP configuration is invalid
        """
        try:
            # Get secret configuration
            secret_name = self.vendor_config['secret_name']
            secret_keys = self.vendor_config['secret_keys']
            sftp_settings = self.vendor_config['sftp_settings']

            # Retrieve credentials from AWS Secrets Manager
            secrets_manager = SecretsManagerUtils()
            secret_data = secrets_manager.get_secret(secret_name)

            # Extract connection details
            host = secret_data.get(secret_keys['host'])
            username = secret_data.get(secret_keys['username'])


            if not host or not username:
                raise ValueError("Missing required SFTP credentials (host or username)")

            # CapitalRX uses password authentication
            sftp_client = SFTPUtil(
                host=host,
                username=username,
                secret_name=secret_name,
                password_field=secret_keys.get('password', 'password'),
                use_password=True,
                port=sftp_settings.get('port', 22),
                timeout=sftp_settings.get('timeout', 30)
            )

            logger.info(f"SFTP client created for {self.vendor_name} at {host}")
            return sftp_client

        except Exception as e:
            logger.error(f"Failed to create SFTP client: {e}", exc_info=True)
            raise

    def _get_remote_directory(self) -> str:
        """
        Get remote SFTP directory based on environment.

        Returns:
            Remote directory path
        """
        sftp_settings = self.vendor_config['sftp_settings']

        if self.api_env in PRODUCTION_ENVIRONMENTS:
            remote_dir = sftp_settings.get('remote_directory_prod', 'uploads')
        else:
            remote_dir = sftp_settings.get('remote_directory', 'uploads')

        logger.debug(f"Using remote directory: {remote_dir}")
        return remote_dir

    def _list_s3_files(self, prefix: str = "") -> List[Dict[str, Any]]:
        """
        List CSV files in S3 bucket.

        Args:
            prefix: S3 key prefix to filter files

        Returns:
            List of file metadata dictionaries
        """
        try:
            s3_resource = boto3.resource('s3')
            bucket = s3_resource.Bucket(self.s3_bucket)

            files = []
            for obj in bucket.objects.filter(Prefix=prefix):
                # Only process CSV files
                if obj.key.upper().endswith('.CSV'):
                    files.append({
                        'key': obj.key,
                        'size': obj.size,
                        'last_modified': obj.last_modified,
                        'filename': os.path.basename(obj.key)
                    })

            logger.info(f"Found {len(files)} CSV files in S3 bucket '{self.s3_bucket}' with prefix '{prefix}'")
            return files

        except (BotoCoreError, ClientError) as e:
            logger.error(f"Failed to list S3 files: {e}", exc_info=True)
            return []

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((Exception,)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        after=after_log(logger, logging.INFO)
    )
    def _download_from_s3(self, s3_key: str, local_path: str) -> bool:
        """
        Download file from S3 to local path with retry logic.

        Retries: 3 attempts with exponential backoff (2s, 4s, 8s)

        Args:
            s3_key: S3 object key
            local_path: Local file path to save

        Returns:
            True if successful, False otherwise

        Raises:
            Exception: After all retry attempts are exhausted
        """
        try:
            logger.info(f"Downloading s3://{self.s3_bucket}/{s3_key} to {local_path}")

            file_data = self.s3_client.get_object(s3_key)
            if file_data is None:
                error_msg = f"Failed to download file from S3: {s3_key}"
                logger.error(error_msg)
                raise RuntimeError(error_msg)

            # Write to local file
            with open(local_path, 'wb') as f:
                f.write(file_data)

            logger.info(f"✅ Successfully downloaded file: {local_path}")
            return True

        except Exception as e:
            logger.error(f"❌ Error downloading from S3: {e}")
            raise  # Let tenacity handle the retry

    @retry(
        stop=stop_after_attempt(SFTP_CONNECTION_RETRIES),
        wait=wait_exponential(multiplier=2, min=5, max=20),
        retry=retry_if_exception_type((SFTPError, ConnectionError, TimeoutError, OSError)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        after=after_log(logger, logging.INFO)
    )
    def _upload_to_sftp(self, local_file_path: str, remote_filename: str) -> bool:
        """
        Upload file to CapitalRX SFTP server with retry logic.

        Retries: 3 attempts (from SFTP_CONNECTION_RETRIES constant)
        Backoff: Exponential (5s, 10s, 20s)

        Args:
            local_file_path: Local file path
            remote_filename: Remote filename

        Returns:
            True if successful

        Raises:
            Exception: After all retry attempts are exhausted
        """
        sftp_client = None
        try:
            # Get SFTP client
            sftp_client = self._get_sftp_client()

            # Connect to SFTP
            sftp_client.connect()
            logger.info("✅ Connected to CapitalRX SFTP server")

            # Get remote directory
            remote_dir = self._get_remote_directory()

            # Build remote path
            remote_path = f"{remote_dir}/{remote_filename}" if remote_dir else remote_filename

            # Upload file
            logger.info(f"Uploading {local_file_path} to {remote_path}")
            sftp_client.upload_file(local_file_path, remote_path)

            logger.info(f"✅ Successfully uploaded file to SFTP: {remote_path}")
            return True

        except Exception as e:
            logger.error(f"❌ Failed to upload to SFTP: {e}")
            raise  # Let tenacity handle the retry

        finally:
            if sftp_client:
                try:
                    sftp_client.disconnect()
                    logger.debug("Disconnected from SFTP server")
                except (OSError, IOError) as e:
                    logger.warning(f"Error disconnecting from SFTP: {e}")

    def _cleanup_local_file(self, local_path: str) -> None:
        """
        Remove local file after processing.

        Args:
            local_path: Path to local file to remove
        """
        try:
            os.remove(local_path)
            logger.info(f"🗑️  Removed local file: {local_path}")
        except (OSError, IOError) as e:
            logger.warning(f"Failed to remove local file {local_path}: {e}")

    def _process_single_file(self, file_info: Dict[str, Any], result: Dict[str, Any]) -> None:
        """
        Process a single file from S3 to SFTP.

        Args:
            file_info: File metadata dictionary
            result: Result dictionary to update
        """
        s3_key = file_info['key']
        original_filename = file_info['filename']
        local_path = None

        try:
            logger.info(f"Processing file: {original_filename}")

            # Download from S3 to working directory (with retry)
            local_path = os.path.join(self.working_dir, original_filename)
            try:
                self._download_from_s3(s3_key, local_path)
            except Exception as e:
                logger.error(f"Failed to download from S3 after retries: {e}")
                result['files_failed'] += 1
                result['failed_files'].append({
                    'filename': original_filename,
                    'error': f'Failed to download from S3 after retries: {str(e)}'
                })
                return

            # Generate new filename with current date/time
            new_filename = self._generate_filename(original_filename)

            # Upload to SFTP with new filename (with retry)
            self._upload_and_cleanup(local_path, new_filename, original_filename, s3_key, result)
            result['files_processed'] += 1

        except Exception as e:
            logger.error(f"Error processing file {original_filename}: {e}", exc_info=True)
            result['files_failed'] += 1
            result['failed_files'].append({
                'filename': original_filename,
                'error': str(e)
            })

            # Clean up local file on error if it exists
            if local_path and os.path.exists(local_path):
                self._cleanup_local_file(local_path)

    def _upload_and_cleanup(self, local_path: str, new_filename: str,
                           original_filename: str, s3_key: str, result: Dict[str, Any]) -> None:
        """
        Upload file to SFTP and cleanup on success.

        Args:
            local_path: Local file path
            new_filename: New filename for SFTP
            original_filename: Original filename
            s3_key: S3 object key
            result: Result dictionary to update
        """
        try:
            self._upload_to_sftp(local_path, new_filename)

            # Success!
            result['files_uploaded'] += 1
            result['processed_files'].append({
                'original_filename': original_filename,
                'new_filename': new_filename,
                's3_key': s3_key,
                'status': 'success'
            })
            logger.info(f"✅ Successfully processed: {original_filename} -> {new_filename}")

            # Remove file after successful upload
            self._cleanup_local_file(local_path)

        except Exception as e:
            logger.error(f"Failed to upload to SFTP after retries: {e}")
            result['files_failed'] += 1
            result['failed_files'].append({
                'filename': original_filename,
                'error': f'Failed to upload to SFTP after retries: {str(e)}'
            })

    def _initialize_result(self) -> Dict[str, Any]:
        """
        Initialize result dictionary.

        Returns:
            Initialized result dictionary
        """
        return {
            'success': False,
            'vendor_name': self.vendor_name,
            'files_processed': 0,
            'files_uploaded': 0,
            'files_failed': 0,
            'processed_files': [],
            'failed_files': [],
            'errors': [],
            'timestamp': datetime.now().isoformat()
        }

    def _log_processing_summary(self, result: Dict[str, Any]) -> None:
        """
        Log processing summary.

        Args:
            result: Result dictionary with processing details
        """
        logger.info("📊 CapitalRX Processing Summary:")
        logger.info(f"   Total files processed: {result['files_processed']}")
        logger.info(f"   Successfully uploaded: {result['files_uploaded']}")
        logger.info(f"   Failed: {result['files_failed']}")

    def process_files(self, s3_prefix: Optional[str] = None, max_files: Optional[int] = None) -> Dict[str, Any]:
        """
        Process eligibility files from S3 to SFTP.

        This method:
        1. Lists CSV files in S3 bucket
        2. Downloads each file
        3. Renames with current date/time
        4. Uploads to CapitalRX SFTP

        Args:
            s3_prefix: S3 key prefix to filter files (default: uses CAPITALRX_BASE_PREFIX from constants)
            max_files: Maximum number of files to process (default: None for all)

        Returns:
            Result dictionary with processing details
        """
        # Use instance prefix if not provided
        effective_prefix = s3_prefix if s3_prefix is not None else self.s3_prefix
        result = self._initialize_result()

        try:
            logger.info(f"Starting CapitalRX eligibility file processing from S3 bucket: {self.s3_bucket}")

            # Create working directory if it doesn't exist
            working_path = Path(self.working_dir)
            working_path.mkdir(parents=True, exist_ok=True)
            logger.info(f"Using working directory: {working_path.absolute()}")

            # List files in S3
            s3_files = self._list_s3_files(prefix=effective_prefix)

            if not s3_files:
                logger.warning(f"No CSV files found in S3 bucket '{self.s3_bucket}' with prefix '{effective_prefix}'")
                result['errors'].append("No files found in S3 bucket")
                return result

            # Limit files if specified
            if max_files:
                s3_files = s3_files[:max_files]
                logger.info(f"Processing limited to {max_files} files")

            # Process each file
            for file_info in s3_files:
                self._process_single_file(file_info, result)

            # Determine overall success
            result['success'] = result['files_uploaded'] > 0

            # Log summary
            self._log_processing_summary(result)

            return result

        except Exception as e:
            error_msg = f"CapitalRX file processing failed: {e}"
            logger.error(error_msg, exc_info=True)
            result['errors'].append(error_msg)
            return result

