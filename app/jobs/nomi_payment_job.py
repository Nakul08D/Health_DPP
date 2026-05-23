"""
NOMI Payment Job

This job generates and delivers NOMI payment files.
It can be run manually or scheduled via the job scheduler.

Usage:
    python -m app.jobs.nomi_payment_job
    python -m app.jobs.nomi_payment_job --paid_date 2024-01-31
"""

import logging
import sys
import os
import argparse
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.services.nomi_payment_service import NomiPaymentService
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


def _log_job_parameters(paid_date: str) -> None:
    """Log job parameters."""
    logger.info("Job Parameters:")
    logger.info(f"  Paid Date: {paid_date if paid_date else 'not specified (all dates)'}")


def _get_output_directory(api_env: str) -> str:
    """
    Get output directory based on environment.

    Args:
        api_env: Environment name

    Returns:
        Output directory path
    """
    if api_env in ['local']:
        return "app/output/nomi_payment"
    else:
        return "temp"


def _parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Generate NOMI payment files')
    parser.add_argument(
        '--paid_date',
        type=str,
        default=None,
        help='Optional payment date filter (YYYY-MM-DD format). When omitted the API returns all records.'
    )
    return parser.parse_args()


def main():
    """
    Main function to execute NOMI payment file generation.

    Behavior by environment:
    - Local: File saved locally only (app/output/nomi_payment/)
    - Development/QA: File uploaded to S3 only (SFTP upload skipped)
    - Production: File uploaded to both S3 and SFTP, then local file cleaned up

    Required environment variables:
    - API_ENV: Environment (local, development, production, qa)
    - S3_BUCKET: S3 bucket name for file storage (non-local environments)
    - AWS credentials for S3 access (non-local environments)
    - COREAPI_BASE_URL: Base URL for payment data API

    Returns:
        int: Exit code (0 for success, 1 for failure)
    """
    try:
        import uuid
        execution_id = str(uuid.uuid4())[:8]
        logger.info("=" * 80)
        logger.info(f"Starting NOMI payment file generation job - Execution ID: {execution_id}")
        logger.info("=" * 80)

        # Parse command line arguments
        args = _parse_arguments()
        paid_date = args.paid_date

        api_env = os.getenv(API_ENV, 'production')
        s3_bucket = os.getenv(ENV_S3_BUCKET)
        _log_environment_info(api_env, s3_bucket)

        service = NomiPaymentService()
        _log_job_parameters(paid_date)

        output_dir = _get_output_directory(api_env)

        date_label = paid_date if paid_date else "all dates"
        logger.info(f"Processing payment file for {date_label}")
        success = service.process_payment_file(
            paid_date=paid_date,
            api_params=None,
            output_dir=output_dir
        )

        if success:
            logger.info("=" * 80)
            logger.info(f"NOMI payment file generation completed successfully - Execution ID: {execution_id}")
            logger.info("=" * 80)
            return 0

        logger.error("=" * 80)
        logger.error(f"NOMI payment file generation failed - Execution ID: {execution_id}")
        logger.error("=" * 80)
        return 1

    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"Unexpected error in NOMI payment job: {e}", exc_info=True)
        logger.error("=" * 80)
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)

