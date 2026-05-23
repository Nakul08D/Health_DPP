"""
CapitalRX Eligibility File Processing Job.

This job reads eligibility files from S3, renames them with current date/time,
and uploads them to CapitalRX SFTP server.
"""

import os
from datetime import datetime
from typing import Dict, Any

from app.services.capitalrx_eligibility_service import CapitalRXEligibilityService
from app.constants import CAPITALRX_BASE_PREFIX
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def _log_processing_success(result: Dict[str, Any]) -> None:
    """Log successful processing details."""
    logger.info("=" * 80)
    logger.info("✅ CapitalRX Eligibility File Processing - SUCCESS")
    logger.info("=" * 80)
    logger.info(f"Timestamp: {result.get('timestamp')}")
    logger.info(f"Files Processed: {result.get('files_processed', 0)}")
    logger.info(f"Files Uploaded: {result.get('files_uploaded', 0)}")
    logger.info(f"Files Failed: {result.get('files_failed', 0)}")
    
    if result.get('processed_files'):
        logger.info("\n📁 Processed Files:")
        for file_info in result['processed_files']:
            logger.info(f"   • {file_info['original_filename']} → {file_info['new_filename']}")
    
    logger.info("=" * 80)


def _log_processing_failure(result: Dict[str, Any]) -> None:
    """Log processing failure details."""
    logger.error("=" * 80)
    logger.error("❌ CapitalRX Eligibility File Processing - FAILED")
    logger.error("=" * 80)
    logger.error(f"Timestamp: {result.get('timestamp')}")
    logger.error(f"Files Processed: {result.get('files_processed', 0)}")
    logger.error(f"Files Uploaded: {result.get('files_uploaded', 0)}")
    logger.error(f"Files Failed: {result.get('files_failed', 0)}")
    
    if result.get('errors'):
        logger.error("\n❌ Errors:")
        for error in result['errors']:
            logger.error(f"   • {error}")
    
    if result.get('failed_files'):
        logger.error("\n📁 Failed Files:")
        for file_info in result['failed_files']:
            logger.error(f"   • {file_info['filename']}: {file_info.get('error', 'Unknown error')}")
    
    logger.error("=" * 80)


def run_capitalrx_eligibility_job(s3_prefix: str = None, max_files: int = None) -> Dict[str, Any]:
    """
    Run the CapitalRX eligibility file processing job.

    This job:
    1. Reads CSV files from CapitalRX S3 bucket with prefix "capitalrx-eligibility"
    2. Renames them with current date/time (P_ELIG_STANDARD_MEDICARE_YYYYMMDD_PHHMMSS.CSV)
    3. Uploads to CapitalRX SFTP server

    Args:
        s3_prefix: S3 key prefix to filter files (default: None uses CAPITALRX_BASE_PREFIX = "capitalrx-eligibility")
        max_files: Maximum number of files to process (default: None for all)

    Returns:
        Processing result dictionary

    Environment Variables Required:
        - S3_BUCKET: S3 bucket name
        - API_ENV: Environment (development, production, etc.)
        - AWS credentials for S3 access
        - AWS Secrets Manager access for SFTP credentials
    """
    try:
        logger.info("=" * 80)
        logger.info("🚀 Starting CapitalRX Eligibility File Processing Job")
        logger.info("=" * 80)

        # Get configuration from environment
        s3_bucket = os.getenv('S3_BUCKET')
        api_env = os.getenv('API_ENV', 'local')

        # Use default prefix if not provided
        effective_prefix = s3_prefix if s3_prefix is not None else CAPITALRX_BASE_PREFIX

        logger.info("Configuration:")
        logger.info(f"   S3 Bucket: {s3_bucket}")
        logger.info(f"   Environment: {api_env}")
        logger.info(f"   S3 Prefix: '{effective_prefix}'")
        logger.info(f"   Max Files: {max_files if max_files else 'All'}")
        logger.info("")

        # Initialize service
        service = CapitalRXEligibilityService(s3_bucket=s3_bucket, s3_prefix=s3_prefix)

        # Process files
        result = service.process_files(
            s3_prefix=s3_prefix,
            max_files=max_files
        )

        # Log results
        if result.get('success'):
            _log_processing_success(result)
        else:
            _log_processing_failure(result)

        return result

    except Exception as e:
        error_msg = f"CapitalRX eligibility job failed: {e}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'errors': [error_msg],
            'timestamp': datetime.now().isoformat(),
            'vendor_name': 'capitalrx',
            'files_processed': 0,
            'files_uploaded': 0,
            'files_failed': 0
        }


def health_check_capitalrx() -> bool:
    """
    Perform health check for CapitalRX eligibility job.

    Returns:
        True if health check passes
    """
    try:
        logger.info("Performing CapitalRX eligibility job health check...")

        # Check environment variables
        s3_bucket = os.getenv('S3_BUCKET')
        if not s3_bucket:
            logger.warning("S3_BUCKET environment variable not set")

        # Initialize service (this will validate SFTP config)
        CapitalRXEligibilityService(s3_bucket=s3_bucket)

        logger.info("✅ CapitalRX eligibility job health check passed")
        return True

    except Exception as e:
        logger.error(f"❌ CapitalRX eligibility job health check failed: {e}", exc_info=True)
        return False


def main():
    """
    Main function to execute CapitalRX eligibility file processing.

    Usage:
        # Process all files with default prefix "capitalrx-eligibility"
        python -m app.jobs.capitalrx_eligibility_job

        # Process with custom prefix
        python -m app.jobs.capitalrx_eligibility_job "custom-prefix/"

        # Process with max files limit
        python -m app.jobs.capitalrx_eligibility_job "" 10

        # Or import and use programmatically
        from app.jobs.capitalrx_eligibility_job import run_capitalrx_eligibility_job
        result = run_capitalrx_eligibility_job(s3_prefix="custom/", max_files=10)
    """
    import sys

    # Parse command line arguments (optional)
    s3_prefix = sys.argv[1] if len(sys.argv) > 1 else None
    if s3_prefix == "":
        s3_prefix = None  # Use default prefix
    max_files = int(sys.argv[2]) if len(sys.argv) > 2 else None

    # Run the job
    result = run_capitalrx_eligibility_job(s3_prefix=s3_prefix, max_files=max_files)

    # Exit with appropriate code
    sys.exit(0 if result.get('success') else 1)


if __name__ == "__main__":
    main()

