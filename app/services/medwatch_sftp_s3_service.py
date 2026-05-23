"""
MedWatch SFTP-S3 Service

This service handles downloading files from MedWatch's SFTP OUT folder and uploading them to S3.
It processes files matching the pattern: MedWatch_QualexaHealthcare_YYYY.MM.DD.csv
"""

import io
import logging
import os
import re
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

from boto3.s3.transfer import TransferConfig
from paramiko.ssh_exception import SSHException

from app.utils.sftp_util import SFTPUtil, SFTPError, create_sftp_client_from_vendor_config
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.s3util import S3Utils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import (
    API_ENV, 
    ENV_S3_BUCKET,
    MULTIPART_THRESHOLD,
    MULTIPART_CHUNKSIZE,
    TRANSFER_MAX_CONCURRENCY,
    TRANSFER_NUM_DOWNLOADS,
    SSH_TIMEOUT_SECONDS,
    MAX_THREAD_WORKERS,
    DATE_FORMAT
)

logger = logging.getLogger(__name__)


class MedWatchSftpS3Service:
    """Service for downloading MedWatch files from SFTP to S3."""
    
    # File pattern for MedWatch files - more restrictive to validate dates properly
    MEDWATCH_FILE_PATTERN = re.compile(r'^MedWatch_QualexaHealthcare_(\d{4})\.(\d{2})\.(\d{2})\.csv$')
    
    # Default remote directory for MedWatch OUT folder
    MEDWATCH_OUT_DIRECTORY = "OUT"
    
    # Chunk size for file reading (8MB)
    CHUNK_SIZE = 8 * 1024 * 1024
    
    # Maximum retry attempts for SFTP operations
    MAX_RETRIES = 3
    
    def __init__(self):
        """Initialize MedWatch SFTP-S3 service."""
        self.api_env = os.getenv(API_ENV, 'production').lower()
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)
        self.secrets_manager = SecretsManagerUtils()
        
        # Initialize S3 utility
        if not self.s3_bucket:
            raise ValueError("S3_BUCKET environment variable is required")
        self.s3_util = S3Utils(bucket_name=self.s3_bucket)
        
        # Configure S3 transfer settings for optimal performance
        self.transfer_config = TransferConfig(
            multipart_threshold=MULTIPART_THRESHOLD,
            multipart_chunksize=MULTIPART_CHUNKSIZE,
            max_concurrency=TRANSFER_MAX_CONCURRENCY,
            num_download_attempts=TRANSFER_NUM_DOWNLOADS
        )
        
        logger.info(f"MedWatch SFTP-S3 service initialized for environment: {self.api_env}")
    
    def _get_sftp_client(self) -> SFTPUtil:
        """
        Create and return SFTP client for MedWatch using vendor configuration.
        
        Returns:
            SFTPUtil: Configured SFTP client for MedWatch
            
        Raises:
            SFTPError: If SFTP client creation fails
        """
        try:
            # Get MedWatch vendor configuration
            vendor_config = get_vendor_sftp_config("medwatch")
            if not vendor_config:
                raise SFTPError("MedWatch vendor configuration not found")
            
            # Get secrets from AWS Secrets Manager
            secret_name = vendor_config['secret_name']
            logger.debug(f"Retrieving MedWatch SFTP secrets: {secret_name}")
            
            secrets_data = self.secrets_manager.get_secret(secret_name)
            if 'error' in secrets_data:
                raise SFTPError(f"Failed to retrieve MedWatch SFTP secrets: {secrets_data['error']}")
            
            # Create SFTP client using vendor configuration
            sftp_client = create_sftp_client_from_vendor_config(vendor_config, secrets_data)
            logger.info("MedWatch SFTP client created successfully")
            
            return sftp_client
            
        except Exception as e:
            logger.error(f"Failed to create MedWatch SFTP client: {e}")
            raise SFTPError(f"Failed to create MedWatch SFTP client: {e}")
    
    def _get_remote_directory(self) -> str:
        """
        Get the appropriate remote directory based on environment.
        
        Returns:
            str: Remote directory path for MedWatch files
        """
        vendor_config = get_vendor_sftp_config("medwatch")
        if not vendor_config:
            return self.MEDWATCH_OUT_DIRECTORY
        
        sftp_settings = vendor_config.get('sftp_settings', {})
        
        # Use environment-specific directory if available (QA uses dev path)
        if self.api_env in ['development', 'qa', 'local']:
            base_dir = sftp_settings.get('remote_directory', '.')
        else:
            base_dir = sftp_settings.get('remote_directory_prod', '.')
        
        # Append OUT subdirectory
        if base_dir == '.':
            return self.MEDWATCH_OUT_DIRECTORY
        else:
            return f"{base_dir.rstrip('/')}/{self.MEDWATCH_OUT_DIRECTORY}"
    
    def _is_medwatch_file(self, filename: str) -> bool:
        """
        Check if filename matches MedWatch file pattern with date validation.
        
        Args:
            filename: Filename to check
            
        Returns:
            bool: True if filename matches MedWatch pattern and has valid date
        """
        match = self.MEDWATCH_FILE_PATTERN.match(filename)
        if not match:
            return False
        
        # Extract date components and validate
        try:
            year, month, day = match.groups()
            year_int = int(year)
            month_int = int(month)
            day_int = int(day)
            
            # Basic date validation
            if not (1 <= month_int <= 12):
                return False
            if not (1 <= day_int <= 31):
                return False
            if year_int < 1900 or year_int > 2100:  # Reasonable year range
                return False
                
            # More specific month/day validation
            if month_int in [4, 6, 9, 11] and day_int > 30:
                return False
            if month_int == 2:
                # Leap year check
                is_leap = (year_int % 4 == 0 and year_int % 100 != 0) or (year_int % 400 == 0)
                max_day = 29 if is_leap else 28
                if day_int > max_day:
                    return False
            
            return True
        except (ValueError, IndexError):
            return False

    def _generate_s3_key(self, filename: str, date_str: str = None) -> str:
        """
        Generate S3 key for MedWatch file.
        
        Args:
            filename: Original filename
            date_str: Date string for S3 path (defaults to today)
            
        Returns:
            str: S3 key path
        """
        if not date_str:
            date_str = datetime.now().strftime(DATE_FORMAT)
        
        return f"medwatch/{date_str}/{filename}"
    
    def _file_exists_in_s3(self, s3_key: str) -> bool:
        """
        Check if file already exists in S3.
        
        Args:
            s3_key: S3 key to check
            
        Returns:
            bool: True if file exists in S3
        """
        try:
            return self.s3_util.object_exists(s3_key)
        except Exception as e:
            logger.warning(f"Error checking S3 existence for {s3_key}: {e}")
            return False  # Assume doesn't exist on error
    
    def list_medwatch_files(self, sftp_client: SFTPUtil, remote_directory: str) -> List[Dict[str, Any]]:
        """
        List MedWatch files in the remote directory.
        
        Args:
            sftp_client: Connected SFTP client
            remote_directory: Remote directory path
            
        Returns:
            List of file information dictionaries
            
        Raises:
            SFTPError: If listing fails
        """
        try:
            logger.info(f"Listing MedWatch files in directory: {remote_directory}")
            
            # List all files in directory
            all_files = sftp_client.list_files(remote_directory)
            
            # Filter for MedWatch files
            medwatch_files = []
            for file_info in all_files:
                filename = file_info['name']
                if not file_info['is_directory'] and self._is_medwatch_file(filename):
                    medwatch_files.append(file_info)
                    logger.debug(f"Found MedWatch file: {filename} ({file_info['size']} bytes)")
            
            logger.info(f"Found {len(medwatch_files)} MedWatch files out of {len(all_files)} total files")
            return medwatch_files
            
        except Exception as e:
            logger.error(f"Error listing MedWatch files: {e}")
            raise SFTPError(f"Error listing MedWatch files: {e}")
    
    def _download_file_chunked(self, sftp_client: SFTPUtil, remote_path: str, 
                              local_file_obj: Any) -> int:
        """
        Download file from SFTP in chunks to manage memory usage.
        
        Args:
            sftp_client: Connected SFTP client
            remote_path: Remote file path
            local_file_obj: Local file object to write to
            
        Returns:
            int: Total bytes downloaded
            
        Raises:
            SFTPError: If download fails
        """
        try:
            # Get file size first
            file_info = sftp_client.get_file_info(remote_path)
            file_size = file_info['size']
            
            logger.debug(f"Downloading file {remote_path} ({file_size} bytes) in chunks")
            
            # Use SFTP client's underlying connection for chunked download
            # Check if sftp_client supports context manager protocol
            if hasattr(sftp_client, '__enter__') and hasattr(sftp_client, '__exit__'):
                with sftp_client:
                    # Open remote file for reading
                    with sftp_client._sftp_client.open(remote_path, 'rb') as remote_file:
                        return self._read_file_chunks(remote_file, local_file_obj, file_size)
            else:
                # Fallback for clients that don't support context manager
                with sftp_client._sftp_client.open(remote_path, 'rb') as remote_file:
                    return self._read_file_chunks(remote_file, local_file_obj, file_size)
                    
        except Exception as e:
            logger.error(f"Error downloading file {remote_path}: {e}")
            raise SFTPError(f"Error downloading file {remote_path}: {e}")
    
    def _read_file_chunks(self, remote_file, local_file_obj, file_size: int) -> int:
        """
        Read file in chunks and write to local file object.
        
        Args:
            remote_file: Remote file handle
            local_file_obj: Local file object to write to
            file_size: Size of the file
            
        Returns:
            int: Total bytes downloaded
        """
        total_downloaded = 0
        
        while True:
            # Read chunk
            chunk = remote_file.read(self.CHUNK_SIZE)
            if not chunk:
                break
            
            # Write chunk to local file
            local_file_obj.write(chunk)
            total_downloaded += len(chunk)
            
            # Log progress for large files
            if file_size > 0 and total_downloaded % (10 * 1024 * 1024) == 0:  # Every 10MB
                progress = (total_downloaded / file_size) * 100
                logger.debug(f"Download progress: {progress:.1f}% ({total_downloaded}/{file_size} bytes)")
        
        logger.debug(f"Download completed: {total_downloaded} bytes")
        return total_downloaded

    def _transfer_single_file(self, file_info: Dict[str, Any], remote_directory: str) -> Tuple[str, bool, str]:
        """
        Transfer a single file from SFTP to S3 with retry logic.
        
        Args:
            file_info: File information dictionary
            remote_directory: Remote directory path
            
        Returns:
            Tuple of (filename, success, message)
        """
        filename = file_info['name']
        remote_path = f"{remote_directory.rstrip('/')}/{filename}"
        s3_key = self._generate_s3_key(filename)
        
        # Check if file already exists in S3
        if self._file_exists_in_s3(s3_key):
            logger.info(f"File {filename} already exists in S3, skipping")
            return filename, True, "Already exists in S3"
        
        # Retry logic for file transfer
        for attempt in range(1, self.MAX_RETRIES + 1):
            sftp_client = None
            temp_file = None
            
            try:
                logger.info(f"Transferring file {filename} (attempt {attempt}/{self.MAX_RETRIES})")
                
                # Create SFTP client
                sftp_client = self._get_sftp_client()
                
                # Create temporary file for download
                with tempfile.NamedTemporaryFile(delete=False) as temp_file:
                    temp_file_path = temp_file.name
                    
                    # Download file in chunks
                    downloaded_bytes = self._download_file_chunked(sftp_client, remote_path, temp_file)
                    
                    # Verify download size
                    expected_size = file_info['size']
                    if downloaded_bytes != expected_size:
                        raise SFTPError(f"Size mismatch: downloaded {downloaded_bytes}, expected {expected_size}")
                
                # Upload to S3 using the temporary file
                logger.debug(f"Uploading {filename} to S3: {s3_key}")
                
                # Prepare metadata
                metadata = {
                    'source': 'medwatch-sftp',
                    'environment': self.api_env,
                    'upload_timestamp': datetime.now().isoformat(),
                    'original_size': str(file_info['size']),
                    'download_timestamp': datetime.now().isoformat()
                }
                
                # Upload with metadata
                s3_url = self.s3_util.upload_file_with_metadata(
                    local_file_path=temp_file_path,
                    bucket=self.s3_bucket,
                    s3_key=s3_key,
                    metadata=metadata
                )
                
                logger.info(f"Successfully transferred {filename} to {s3_url}")
                
                # Clean up temporary file
                try:
                    os.unlink(temp_file_path)
                except OSError:
                    pass
                
                return filename, True, f"Transferred to {s3_url}"
                
            except SSHException as e:
                logger.warning(f"SSH error on attempt {attempt} for {filename}: {e}")
                if attempt == self.MAX_RETRIES:
                    return filename, False, f"SSH error after {self.MAX_RETRIES} attempts: {e}"
                time.sleep(2 ** attempt)  # Exponential backoff
                
            except Exception as e:
                logger.error(f"Error transferring {filename} on attempt {attempt}: {e}")
                if attempt == self.MAX_RETRIES:
                    return filename, False, f"Transfer failed after {self.MAX_RETRIES} attempts: {e}"
                time.sleep(2 ** attempt)  # Exponential backoff
                
            finally:
                # Clean up resources
                if sftp_client:
                    try:
                        sftp_client.disconnect()
                    except Exception:
                        pass
                
                if temp_file and hasattr(temp_file, 'name'):
                    try:
                        os.unlink(temp_file.name)
                    except (OSError, AttributeError):
                        pass
        
        return filename, False, "All retry attempts exhausted"
    
    def process_medwatch_files(self, max_workers: int = None) -> Dict[str, Any]:
        """
        Process all MedWatch files from SFTP to S3 using parallel workers.
        
        Args:
            max_workers: Maximum number of worker threads (defaults to MAX_THREAD_WORKERS)
            
        Returns:
            Dictionary with transfer results
        """
        start_time = time.time()
        
        if max_workers is None:
            max_workers = MAX_THREAD_WORKERS
        
        try:
            logger.info("Starting MedWatch SFTP-S3 file processing")
            
            # Get remote directory
            remote_directory = self._get_remote_directory()
            logger.info(f"Using remote directory: {remote_directory}")
            
            # Create SFTP client and list files
            sftp_client = self._get_sftp_client()
            try:
                medwatch_files = self.list_medwatch_files(sftp_client, remote_directory)
            finally:
                sftp_client.disconnect()
            
            if not medwatch_files:
                elapsed = time.time() - start_time
                message = f"No MedWatch files found to process. Time taken: {elapsed:.2f}s"
                logger.info(message)
                return {
                    "statusCode": 200,
                    "success": True,
                    "message": message,
                    "files_processed": 0,
                    "files_transferred": 0,
                    "files_failed": 0,
                    "elapsed_time": elapsed
                }
            
            logger.info(f"Processing {len(medwatch_files)} MedWatch files with {max_workers} workers")
            
            # Process files in parallel
            successes = []
            failures = []
            
            # Limit workers to available files
            actual_workers = min(max_workers, len(medwatch_files))
            
            with ThreadPoolExecutor(max_workers=actual_workers) as executor:
                # Submit all file transfer tasks
                future_to_file = {
                    executor.submit(self._transfer_single_file, file_info, remote_directory): file_info
                    for file_info in medwatch_files
                }
                
                # Collect results as they complete
                for future in as_completed(future_to_file):
                    file_info = future_to_file[future]
                    try:
                        filename, success, message = future.result()
                        if success:
                            successes.append({
                                "filename": filename,
                                "message": message,
                                "size": file_info['size']
                            })
                        else:
                            failures.append({
                                "filename": filename,
                                "error": message,
                                "size": file_info['size']
                            })
                    except Exception as e:
                        failures.append({
                            "filename": file_info['name'],
                            "error": f"Unexpected error: {e}",
                            "size": file_info['size']
                        })
            
            # Calculate results
            elapsed = time.time() - start_time
            files_processed = len(medwatch_files)
            files_transferred = len(successes)
            files_failed = len(failures)
            
            # Log summary
            if failures:
                logger.warning(f"MedWatch processing completed with {files_failed} failures out of {files_processed} files")
                for failure in failures:
                    logger.error(f"Failed to transfer {failure['filename']}: {failure['error']}")
            else:
                logger.info(f"All {files_transferred} MedWatch files transferred successfully")
            
            # Calculate total bytes transferred
            total_bytes = sum(success['size'] for success in successes)
            
            result = {
                "statusCode": 200 if not failures else 206,  # 206 = Partial Content if some failures
                "success": len(failures) == 0,
                "message": f"Processed {files_processed} files: {files_transferred} successful, {files_failed} failed",
                "files_processed": files_processed,
                "files_transferred": files_transferred,
                "files_failed": files_failed,
                "total_bytes_transferred": total_bytes,
                "elapsed_time": elapsed,
                "successes": successes,
                "failures": failures
            }
            
            logger.info(f"MedWatch SFTP-S3 processing completed in {elapsed:.2f}s")
            return result
            
        except Exception as e:
            elapsed = time.time() - start_time
            error_msg = f"MedWatch SFTP-S3 processing failed: {e}"
            logger.error(error_msg, exc_info=True)
            
            return {
                "statusCode": 500,
                "success": False,
                "message": error_msg,
                "files_processed": 0,
                "files_transferred": 0,
                "files_failed": 0,
                "elapsed_time": elapsed,
                "error": str(e)
            }


def run_medwatch_sftp_s3_job(max_workers: int = None) -> Dict[str, Any]:
    """
    Run the MedWatch SFTP-S3 job.
    
    Args:
        max_workers: Maximum number of worker threads
        
    Returns:
        Dictionary with job results
    """
    try:
        service = MedWatchSftpS3Service()
        return service.process_medwatch_files(max_workers=max_workers)
    except Exception as e:
        logger.error(f"MedWatch SFTP-S3 job failed: {e}", exc_info=True)
        return {
            "statusCode": 500,
            "success": False,
            "message": f"Job initialization failed: {e}",
            "error": str(e)
        }


# Example usage
if __name__ == "__main__":
    import json
    
    # Load environment variables if available
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    
    result = run_medwatch_sftp_s3_job()
    print(json.dumps(result, indent=2, default=str))
