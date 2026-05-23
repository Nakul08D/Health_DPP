"""
Nomi ID Card Job

This job generates and delivers ID card files for Nomi.
It can be run manually or scheduled via the job scheduler.

Usage:
    python -m app.jobs.nomi_idcard_job
"""

import logging
import sys
import os
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.services.nomi_idcard_service import NomiIDCardService
from app.constants import API_ENV, ENV_S3_BUCKET

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def _log_environment_info(api_env: str, s3_bucket: str) -> None:
    """Log environment and S3 bucket configuration."""
    logger.info(f"Running in environment: {api_env}")

    if api_env not in ['local', 'development', 'qa'] and not s3_bucket:
        logger.warning("S3_BUCKET not configured - S3 upload will be skipped")
    elif api_env not in ['local', 'development', 'qa']:
        logger.info(f"S3 bucket configured: {s3_bucket}")


def _log_job_parameters() -> None:
    """Log job parameters."""
    logger.info("Job Parameters:")
    logger.info("  Group ID: All groups")


def _get_output_directory(api_env: str) -> str:
    """
    Determine output directory based on environment.

    Args:
        api_env: API environment (local, development, production, etc.)

    Returns:
        Output directory path
    """
    if api_env.lower() in ['local']:
        output_dir = os.getenv("LOCAL_OUTPUT_DIR", "app/output/nomi_idcard")
    else:
        output_dir = "temp/nomi_idcard"

    logger.info(f"Output directory: {output_dir}")
    return output_dir


def main():
    """
    Main function to execute Nomi ID card file generation.

    Behavior by environment:
    - Local: File saved locally only (app/output/nomi_idcard/)
    - Development/Production: File uploaded to both S3 and SFTP, then local file cleaned up

    The job will automatically fetch ALL member records from the API.

    Required environment variables:
    - API_ENV: Environment (local, development, production, staging)
    - S3_BUCKET: S3 bucket name for file storage (non-local environments)
    - AWS credentials for S3 access (non-local environments)
    - COREAPI_BASE_URL: Base URL for member data API

    Returns:
        int: Exit code (0 for success, 1 for failure)
    """
    try:
        import uuid
        execution_id = str(uuid.uuid4())[:8]
        logger.info("=" * 80)
        logger.info(f"Starting Nomi ID card file generation job - Execution ID: {execution_id}")
        logger.info("=" * 80)

        api_env = os.getenv(API_ENV, 'production')
        s3_bucket = os.getenv(ENV_S3_BUCKET)
        _log_environment_info(api_env, s3_bucket)

        service = NomiIDCardService()
        _log_job_parameters()

        output_dir = _get_output_directory(api_env)

        logger.info("Processing ID card file for all groups")
        success = service.process_idcard_file(
            group_id=None,
            api_params=None,
            output_dir=output_dir
        )

        if success:
            logger.info("=" * 80)
            logger.info(f"Nomi ID card file generation completed successfully - Execution ID: {execution_id}")
            logger.info("=" * 80)
            return 0

        logger.error("=" * 80)
        logger.error(f"Nomi ID card file generation failed - Execution ID: {execution_id}")
        logger.error("=" * 80)
        return 1

    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"Unexpected error in Nomi ID card job - Execution ID: {execution_id}: {e}", exc_info=True)
        logger.error("=" * 80)
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)

