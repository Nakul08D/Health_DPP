"""
Cigna Claims Job

This job generates and delivers paid claims files for Cigna.
It runs monthly on the 1st of each month and exports the prior month's claims data.
It can be run manually or scheduled via the job scheduler.

Usage:
    # Run with default parameters (prior month's date range)
    python -m app.jobs.cigna_claims_job

    # Run with specific date range (overrides prior month calculation)
    python -m app.jobs.cigna_claims_job --paid_date_from 2025-01-01 --paid_date_to 2025-01-31

    # Run with specific group_id
    python -m app.jobs.cigna_claims_job --group_id QUALXGGG

    # Run with all parameters
    python -m app.jobs.cigna_claims_job --paid_date_from 2025-01-01 --paid_date_to 2025-01-31 --group_id QUALXGGG

Example:
    When run on July 1st, 2025 (without date parameters):
    - paid_date_from = 2025-06-01
    - paid_date_to = 2025-06-30
"""

import argparse
import logging
import sys
import os
from datetime import datetime, timedelta
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.services.cigna_claims_service import CignaClaimsService
from app.constants import API_ENV, ENV_S3_BUCKET

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def get_prior_month_date_range():
    """
    Calculate the prior month's date range.

    Returns:
        tuple: (first_day_str, last_day_str) in YYYY-MM-DD format

    Example:
        If today is July 1st, 2025:
        Returns: ('2025-06-01', '2025-06-30')
    """
    today = datetime.now()

    # Get the first day of the current month
    first_day_current_month = today.replace(day=1)

    # Get the last day of the prior month (one day before first of current month)
    last_day_prior_month = first_day_current_month - timedelta(days=1)

    # Get the first day of the prior month
    first_day_prior_month = last_day_prior_month.replace(day=1)

    # Format as YYYY-MM-DD
    first_day_str = first_day_prior_month.strftime('%Y-%m-%d')
    last_day_str = last_day_prior_month.strftime('%Y-%m-%d')

    logger.info(f"Calculated prior month date range: {first_day_str} to {last_day_str}")

    return first_day_str, last_day_str


def _log_environment_info(api_env: str, s3_bucket: str) -> None:
    """Log environment and S3 bucket configuration."""
    logger.info(f"Running in environment: {api_env}")

    if api_env not in ['local', 'development', 'qa'] and not s3_bucket:
        logger.warning("S3_BUCKET not configured - S3 upload will be skipped")
    elif api_env not in ['local', 'development', 'qa']:
        logger.info(f"S3 bucket configured: {s3_bucket}")


def _resolve_date_range(paid_date_from: str, paid_date_to: str) -> tuple:
    """
    Resolve date range, using prior month defaults if not provided.

    Returns:
        tuple: (paid_date_from, paid_date_to)
    """
    if paid_date_from and paid_date_to:
        logger.info(f"Using provided date range: {paid_date_from} to {paid_date_to}")
        return paid_date_from, paid_date_to

    prior_month_from, prior_month_to = get_prior_month_date_range()

    if not paid_date_from:
        paid_date_from = prior_month_from
        logger.info(f"Using prior month start date: {paid_date_from}")

    if not paid_date_to:
        paid_date_to = prior_month_to
        logger.info(f"Using prior month end date: {paid_date_to}")

    return paid_date_from, paid_date_to


def _get_output_directory(api_env: str) -> str:
    """Get output directory based on environment."""
    if api_env.lower() == 'local':
        return os.getenv("LOCAL_OUTPUT_DIR", "app/output/cigna_claims")
    return "temp/cigna_claims"


def _log_job_parameters(paid_date_from: str, paid_date_to: str, group_id: str) -> None:
    """Log job parameters."""
    logger.info(f"Paid date from: {paid_date_from}")
    logger.info(f"Paid date to: {paid_date_to}")
    group_info = group_id if group_id else "not specified (all groups)"
    logger.info(f"Group ID: {group_info}")


def main(paid_date_from: str = None, paid_date_to: str = None, group_id: str = None):
    """
    Main function to execute Cigna claims file generation.

    This job runs monthly and exports the prior month's claims data.
    When run on July 1st, it exports claims from June 1st to June 30th.

    Behavior by environment:
    - Local: File saved locally only (app/output/cigna_claims/)
    - Development/Production: File uploaded to both S3 and SFTP, then local file cleaned up

    The job will automatically fetch ALL claim records across all pages from the API.

    Args:
        paid_date_from: Start date filter for paid claims (YYYY-MM-DD).
                        If not provided, defaults to first day of prior month.
        paid_date_to: End date filter for paid claims (YYYY-MM-DD).
                      If not provided, defaults to last day of prior month.
        group_id: Group ID to filter claims.

    Required environment variables:
    - API_ENV: Environment (local, development, production, staging)
    - S3_BUCKET: S3 bucket name for file storage (non-local environments)
    - AWS credentials for S3 access (non-local environments)
    - COREAPI_BASE_URL: Base URL for claims data API

    Returns:
        int: Exit code (0 for success, 1 for failure)
    """
    try:
        import uuid
        execution_id = str(uuid.uuid4())[:8]
        logger.info("=" * 80)
        logger.info(f"Starting Cigna claims file generation job (monthly) - Execution ID: {execution_id}")
        logger.info("=" * 80)

        api_env = os.getenv(API_ENV, 'production')
        s3_bucket = os.getenv(ENV_S3_BUCKET)
        _log_environment_info(api_env, s3_bucket)

        paid_date_from, paid_date_to = _resolve_date_range(paid_date_from, paid_date_to)

        service = CignaClaimsService()
        _log_job_parameters(paid_date_from, paid_date_to, group_id)

        output_dir = _get_output_directory(api_env)

        logger.info(f"Processing claims file for period: {paid_date_from} to {paid_date_to}")
        success = service.process_claims_file(
            paid_date_from=paid_date_from,
            paid_date_to=paid_date_to,
            group_id=group_id,
            api_params=None,
            output_dir=output_dir
        )

        if success:
            logger.info("=" * 80)
            logger.info(f"Cigna claims file generation completed successfully - Execution ID: {execution_id}")
            logger.info("=" * 80)
            return 0

        logger.error("=" * 80)
        logger.error(f"Cigna claims file generation failed - Execution ID: {execution_id}")
        logger.error("=" * 80)
        return 1

    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"Unexpected error in Cigna claims job - Execution ID: {execution_id}: {e}", exc_info=True)
        logger.error("=" * 80)
        return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Cigna Claims File Generation Job')
    parser.add_argument('--paid_date_from', type=str,
                        help='Start date filter for paid claims (YYYY-MM-DD format)')
    parser.add_argument('--paid_date_to', type=str,
                        help='End date filter for paid claims (YYYY-MM-DD format)')
    parser.add_argument('--group_id', type=str,
                        help='Group ID to filter claims')

    args = parser.parse_args()

    exit_code = main(
        paid_date_from=args.paid_date_from,
        paid_date_to=args.paid_date_to,
        group_id=args.group_id
    )
    sys.exit(exit_code)

