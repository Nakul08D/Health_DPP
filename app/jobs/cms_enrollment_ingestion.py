"""
CMS Enrollment SFTP Ingestion Job

This module handles daily ingestion of CMS enrollment files from Reveleer SFTP
to S3. Files are downloaded from the CMS enrollment directory and uploaded to
the cms/enrollment prefix in S3.

Schedule: Daily at 9:00 AM
Source: Reveleer SFTP - CMS Monthly Full Enrollment Data File directory
Destination: S3 - cms/enrollment/ (without date prefix)
"""

import os
import time
from typing import Dict, Optional, Tuple, List
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor, as_completed
from boto3.s3.transfer import TransferConfig
from paramiko.ssh_exception import SSHException

from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.utils.logging_utils import setup_logging
from app.utils.s3util import S3Utils
from app.constants import (
    SECRET_NAME,
    API_ENV,
    ENV_S3_BUCKET,
    MULTIPART_THRESHOLD,
    MULTIPART_CHUNKSIZE,
    TRANSFER_MAX_CONCURRENCY,
    TRANSFER_NUM_DOWNLOADS,
    MAX_THREAD_WORKERS,
)

# Import reusable components from sftp_ingestion
from app.jobs.sftp_ingestion import (
    VendorConfig,
    get_sftp_client_for_vendor,
    should_delete_remote_for_vendor,
)

logger = setup_logging()

# CMS Enrollment specific constants
CMS_ENROLLMENT_S3_PREFIX = "cms/enrollment"
CMS_ENROLLMENT_VENDOR = "reveleer"
CMS_ENROLLMENT_REMOTE_DIR_KEY = "ENROLLMENT"

# Initialize S3 utilities
S3_BUCKET = os.getenv(ENV_S3_BUCKET, "")
s3_utils = S3Utils(S3_BUCKET)

# Transfer configuration for S3 multipart uploads
transfer_config = TransferConfig(
    multipart_threshold=MULTIPART_THRESHOLD,
    multipart_chunksize=MULTIPART_CHUNKSIZE,
    max_concurrency=TRANSFER_MAX_CONCURRENCY,
    num_download_attempts=TRANSFER_NUM_DOWNLOADS
)


@dataclass
class CMSEnrollmentConfig(VendorConfig):
    """Extended configuration specific to CMS enrollment ingestion."""
    
    @classmethod
    def from_vendor_config(cls, vendor_config: Dict, environment: str) -> Optional['CMSEnrollmentConfig']:
        """
        Create CMSEnrollmentConfig from vendor_sftp_config dictionary.
        
        Args:
            vendor_config: Vendor configuration from vendor_sftp_config.py
            environment: Current environment (development, qa, production)
            
        Returns:
            CMSEnrollmentConfig instance or None if configuration is incomplete
        """
        try:
            # Get secrets
            secret_name = vendor_config.get("secret_name", SECRET_NAME)
            sm = SecretsManagerUtils()
            secrets = sm.get_secret(secret_name)
            
            if not secrets or isinstance(secrets, dict) and secrets.get("error"):
                logger.error(f"Failed to retrieve secrets for {secret_name}")
                return None
            
            # Extract credentials from secrets
            secret_keys = vendor_config.get("secret_keys", {})
            host = secrets.get(secret_keys.get("host"))
            user = secrets.get(secret_keys.get("username"))
            
            # Get enrollment-specific settings
            sftp_settings = vendor_config.get("sftp_settings", {})
            port = int(sftp_settings.get("port", 22))
            
            # Get enrollment-specific remote directory
            enrollment_settings = sftp_settings.get(CMS_ENROLLMENT_REMOTE_DIR_KEY, {})
            
            # Use environment-appropriate directory
            is_production = environment.lower() in ("production", "prod")
            remote_path = (
                enrollment_settings.get("remote_directory_prod")
                if is_production
                else enrollment_settings.get("remote_directory")
            )
            
            if not all([host, user, remote_path]):
                logger.warning(
                    f"Incomplete CMS enrollment configuration: "
                    f"host={bool(host)}, user={bool(user)}, remote_path={bool(remote_path)}"
                )
                return None
            
            return cls(
                name=f"{CMS_ENROLLMENT_VENDOR}_enrollment",
                host=host,
                port=port,
                user=user,
                remote_path=remote_path.rstrip('/'),
                secret_name=secret_name,
                s3_prefix=CMS_ENROLLMENT_S3_PREFIX,
            )
            
        except (ValueError, TypeError, KeyError) as e:
            logger.error(f"Error parsing CMS enrollment configuration: {e}")
            return None


def get_cms_enrollment_config() -> Optional[CMSEnrollmentConfig]:
    """
    Get CMS enrollment configuration from vendor_sftp_config.
    
    Returns:
        CMSEnrollmentConfig instance or None if configuration is incomplete
    """
    try:
        # Get Reveleer vendor configuration
        vendor_config = get_vendor_sftp_config(CMS_ENROLLMENT_VENDOR)
        
        if not vendor_config:
            logger.error(f"Vendor configuration not found for {CMS_ENROLLMENT_VENDOR}")
            return None
        
        # Get current environment
        environment = os.getenv(API_ENV, "development")
        
        # Build CMS enrollment specific config
        cms_config = CMSEnrollmentConfig.from_vendor_config(vendor_config, environment)
        
        if cms_config:
            logger.info(
                f"CMS enrollment configuration loaded - "
                f"Host: {cms_config.host}, "
                f"Environment: {environment}, "
                f"Remote path: {cms_config.remote_path}"
            )
        
        return cms_config
        
    except Exception as e:
        logger.error(f"Failed to get CMS enrollment configuration: {e}", exc_info=True)
        return None


def _transfer_cms_enrollment_file(entry: str, cfg: CMSEnrollmentConfig) -> Tuple:
    """
    Transfer a single CMS enrollment file from SFTP to S3 without date prefix.
    
    Unlike the generic vendor transfer, this stores files directly under the
    s3_prefix without adding a date subdirectory.
    
    Args:
        entry: Filename to transfer
        cfg: CMS enrollment configuration
        
    Returns:
        tuple: (entry, result_dict) on success, or (entry, False, error_msg) on failure
    """
    # S3 key without date prefix: cms/enrollment/{filename}
    s3_key = f"{cfg.s3_prefix}/{entry}"
    
    # Retry logic for SSH failures
    for attempt in (1, 2):
        try:
            result = _do_cms_enrollment_transfer(entry, cfg, s3_key)
            return entry, result
            
        except SSHException as e:
            logger.warning(
                f"[CMS_ENROLLMENT] SSH error on attempt {attempt} for {entry}: {e}"
            )
            if attempt == 2:
                return entry, False, str(e)
            time.sleep(2)
            
        except Exception as e:
            logger.exception(
                f"[CMS_ENROLLMENT] Unexpected error transferring {entry} on attempt {attempt}"
            )
            return entry, False, str(e)
    
    return entry, False, "Transfer logic exhausted"


def _do_cms_enrollment_transfer(
    entry: str,
    cfg: CMSEnrollmentConfig,
    s3_key: str
) -> Dict:
    """
    Perform the actual SFTP→S3 transfer for CMS enrollment file.
    
    Args:
        entry: Filename to transfer
        cfg: CMS enrollment configuration
        s3_key: S3 destination key
        
    Returns:
        dict: Upload result from S3Utils
        
    Raises:
        Exception: If transfer fails at any step
    """
    ssh = get_sftp_client_for_vendor(cfg)
    sftp = ssh.open_sftp()
    remote_path = f"{cfg.remote_path}/{entry}"
    delete_after_success = False

    try:
        remote_f = sftp.open(remote_path, 'rb')
        try:
            # Upload to S3 directly
            result = s3_utils.upload_fileobj(
                key=s3_key,
                fileobj=remote_f,
                config=transfer_config
            )

            # Mark for deletion if upload succeeded
            if isinstance(result, dict) and not result.get("error"):
                delete_after_success = True

            return result

        finally:
            try:
                remote_f.close()
            finally:
                # Delete remote file if configured and upload succeeded
                if delete_after_success:
                    should_delete = should_delete_remote_for_vendor(cfg)
                    if should_delete:
                        try:
                            sftp.remove(remote_path)
                            logger.info(f"[CMS_ENROLLMENT] ✅ Deleted remote file: {remote_path}")
                        except Exception as e:
                            logger.warning(f"[CMS_ENROLLMENT] ⚠️ Failed to delete remote file {remote_path}: {e}")
                    else:
                        logger.debug(f"[CMS_ENROLLMENT] ℹ️ Skipping deletion of remote file (delete_remote_after_success=false): {remote_path}")
                else:
                    logger.debug(f"[CMS_ENROLLMENT] ℹ️ Skipping deletion (upload not successful): {remote_path}")
    except (OSError, IOError) as e:
        # Handle directory or file access errors
        error_msg = str(e)
        if "is a directory" in error_msg.lower() or not error_msg:
            logger.warning(f"[CMS_ENROLLMENT] Skipping '{entry}' - appears to be a directory, not a file")
            raise IOError(f"'{entry}' is a directory, not a file")
        else:
            logger.error(f"[CMS_ENROLLMENT] Failed to open or read '{entry}': {error_msg}")
            raise
    finally:
        sftp.close()
        ssh.close()


def _normalize_transfer_result(ret: Tuple) -> Tuple[str, bool, Optional[str]]:
    """
    Normalize transfer result to consistent 3-tuple format.
    
    Args:
        ret: Return value from transfer function
        
    Returns:
        tuple: (entry, success_flag, error_message)
    """
    if len(ret) == 2:
        entry, _ = ret
        return entry, True, None
    entry, ok, msg = ret
    return entry, ok, msg


def _filter_existing_files(entries: List[str], s3_prefix: str) -> List[str]:
    """
    Filter out files that already exist in S3.
    
    Best-effort filtering that includes all entries on any error to avoid
    incorrectly skipping files.
    
    Args:
        entries: List of filenames to check
        s3_prefix: S3 prefix to check (without trailing slash)
        
    Returns:
        list: Filtered list of filenames not present in S3
    """
    filtered = []
    for entry in entries:
        try:
            s3_key = f"{s3_prefix}/{entry}"
            if hasattr(s3_utils, "object_exists") and s3_utils.bucket_name:
                if not s3_utils.object_exists(s3_key):
                    filtered.append(entry)
                else:
                    logger.info(f"[CMS_ENROLLMENT] Skipping existing file: {entry}")
            else:
                # If S3 is not configured, include all files
                filtered.append(entry)
        except Exception as e:
            # On any error, include the entry to avoid incorrect skipping
            logger.warning(f"[CMS_ENROLLMENT] Error checking existence for {entry}: {e}")
            filtered.append(entry)
    return filtered


def process_cms_enrollment_files(cfg: CMSEnrollmentConfig) -> Dict:
    """
    Process all CMS enrollment files from SFTP to S3.
    
    Lists files from SFTP, filters existing ones, and transfers remaining files
    in parallel without date prefix in the S3 path.
    
    Args:
        cfg: CMS enrollment configuration
        
    Returns:
        dict: Response with statusCode and transfer results
    """
    start_time = time.time()
    
    # List files from SFTP
    try:
        ssh = get_sftp_client_for_vendor(cfg)
        sftp = None
        try:
            sftp = ssh.open_sftp()
            entries = sftp.listdir(cfg.remote_path)
            logger.info(f"[CMS_ENROLLMENT] Found {len(entries)} entries in {cfg.remote_path}")
        finally:
            if sftp:
                sftp.close()
            ssh.close()
    except Exception as e:
        elapsed = time.time() - start_time
        logger.exception(f"[CMS_ENROLLMENT] Failed to list SFTP files after {elapsed:.2f}s")
        return {
            "statusCode": 500,
            "body": f"SFTP listing failed: {e} (Time: {elapsed:.2f}s)"
        }
    
    if not entries:
        elapsed = time.time() - start_time
        msg = f"No files to transfer. Time taken: {elapsed:.2f}s"
        logger.info(f"[CMS_ENROLLMENT] {msg}")
        return {"statusCode": 200, "body": msg}
    
    # Filter out files that already exist in S3
    try:
        original_count = len(entries)
        entries = _filter_existing_files(entries, cfg.s3_prefix)
        if len(entries) < original_count:
            logger.info(
                f"[CMS_ENROLLMENT] Filtered to {len(entries)} new files "
                f"(skipped {original_count - len(entries)} existing)"
            )
    except Exception as e:
        logger.warning(f"[CMS_ENROLLMENT] Error during filtering: {e}")
    
    if not entries:
        elapsed = time.time() - start_time
        msg = f"No new files to transfer. Time taken: {elapsed:.2f}s"
        logger.info(f"[CMS_ENROLLMENT] {msg}")
        return {"statusCode": 200, "body": msg}
    
    # Process files in parallel
    max_workers = min(MAX_THREAD_WORKERS, len(entries))
    successes, failures = [], []
    
    logger.info(f"[CMS_ENROLLMENT] Starting parallel transfer of {len(entries)} files")
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(_transfer_cms_enrollment_file, e, cfg): e
            for e in entries
        }
        
        for fut in as_completed(futures):
            entry = futures[fut]
            try:
                entry, ok, msg = _normalize_transfer_result(fut.result())
            except Exception as e:
                ok, msg = False, str(e)
            
            if ok:
                successes.append(entry)
                logger.info(f"[CMS_ENROLLMENT] ✓ Transferred: {entry}")
            else:
                failures.append((entry, msg))
                logger.error(f"[CMS_ENROLLMENT] ✗ Failed: {entry} - {msg}")
    
    # Format results
    elapsed = time.time() - start_time
    logger.info(f"[CMS_ENROLLMENT] Total execution time: {elapsed:.2f}s")
    
    if failures:
        body = {
            "transferred": successes,
            "failed": failures,
            "time_taken": elapsed
        }
        logger.error(f"[CMS_ENROLLMENT] Completed with failures: {body}")
        return {"statusCode": 500, "body": str(body)}
    
    msg = f"Transferred all {len(successes)} files in {elapsed:.2f}s."
    logger.info(f"[CMS_ENROLLMENT] {msg}")
    return {"statusCode": 200, "body": msg}


def run_cms_enrollment_daily_ingestion() -> Dict[str, any]:
    """
    Execute daily CMS enrollment SFTP ingestion job.
    
    This function downloads CMS enrollment files from the Reveleer SFTP server
    and uploads them to S3 under the cms/enrollment prefix. It is designed to
    run daily in the morning to capture new enrollment files.
    
    Returns:
        dict: Response with statusCode (200/400/500) and body containing results or error message.
              Success: {"statusCode": 200, "body": "Transferred N files in X.XXs"}
              Failure: {"statusCode": 500, "body": "Error message"}
    
    Example:
        >>> result = run_cms_enrollment_daily_ingestion()
        >>> print(result)
        {"statusCode": 200, "body": "Transferred all 3 files in 45.23s."}
    """
    start_time = time.time()
    
    try:
        logger.info("[CMS_ENROLLMENT] Starting CMS enrollment daily SFTP ingestion job")
        
        # Get CMS enrollment configuration
        cms_config = get_cms_enrollment_config()
        
        if not cms_config:
            error_msg = "CMS enrollment configuration not found or incomplete"
            logger.error(f"[CMS_ENROLLMENT] {error_msg}")
            return {
                "statusCode": 400,
                "body": f"Configuration error: {error_msg}"
            }
        
        logger.info(
            f"[CMS_ENROLLMENT] Processing files from {cms_config.remote_path} "
            f"to S3 prefix {cms_config.s3_prefix}"
        )
        
        # Process SFTP files using custom CMS enrollment transfer (no date prefix)
        result = process_cms_enrollment_files(cms_config)
        
        elapsed = time.time() - start_time
        
        if result.get("statusCode") == 200:
            logger.info(
                f"[CMS_ENROLLMENT] CMS enrollment daily ingestion "
                f"completed successfully in {elapsed:.2f}s"
            )
        else:
            logger.error(
                f"[CMS_ENROLLMENT] CMS enrollment daily ingestion failed "
                f"after {elapsed:.2f}s: {result.get('body', 'Unknown error')}"
            )
        
        return result
        
    except Exception as e:
        elapsed = time.time() - start_time
        error_msg = f"Unexpected error in CMS enrollment daily ingestion: {str(e)}"
        logger.exception(f"[CMS_ENROLLMENT] {error_msg} (Time: {elapsed:.2f}s)")
        return {
            "statusCode": 500,
            "body": f"{error_msg} (Time: {elapsed:.2f}s)"
        }


def main():
    """
    CLI entry point for testing CMS enrollment ingestion.
    
    Usage:
        python -m app.jobs.cms_enrollment_ingestion
    """
    import json
    
    # Load environment variables from .env if available
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        logger.warning("python-dotenv not available, skipping .env loading")
    
    logger.info("=" * 80)
    logger.info("CMS ENROLLMENT INGESTION - Manual Execution")
    logger.info("=" * 80)
    
    result = run_cms_enrollment_daily_ingestion()
    
    print("\n" + "=" * 80)
    print("EXECUTION RESULT:")
    print("=" * 80)
    print(json.dumps(result, indent=2, default=str))
    print("=" * 80)
    
    # Exit with appropriate status code
    exit_code = 0 if result.get("statusCode") == 200 else 1
    return exit_code


if __name__ == "__main__":
    import sys
    sys.exit(main())
