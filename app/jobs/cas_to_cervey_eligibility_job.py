"""
CAS to Cervey Eligibility Job

This job handles the generation and delivery of eligibility files from CAS to Cervey.
It fetches member data from the Core API, generates Excel (.xlsx) files,
and uploads them based on the environment.


Behavior by environment:
- Local: File saved locally only (app/output/cas_to_cervey_eligibility/)
- Development: File uploaded to S3 only (SFTP upload skipped), then local file cleaned up
- Production: File uploaded to both S3 and SFTP, then local file cleaned up

The job will automatically fetch ALL member records across all pages from the API.
"""

import os
import sys
from datetime import datetime
from typing import Optional

from app.services.cas_to_cervey_eligibility_service import CASToCerveyEligibilityService
from app.constants import API_ENV
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def run_cas_to_cervey_eligibility_job(api_params: Optional[dict] = None) -> dict:
    """
    Run the CAS to Cervey eligibility file generation job.

    This function is called by the scheduler and SQS job dispatcher.
    Fetches all current member data from the API.

    Args:
        api_params: Optional API parameters for filtering data

    Returns:
        Job result dictionary with success status and details
    """
    try:
        logger.info("=" * 80)
        logger.info("CAS TO CERVEY ELIGIBILITY JOB STARTED")
        logger.info(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info("=" * 80)

        # Get environment
        api_env = os.getenv(API_ENV, 'production').lower()
        logger.info(f"Running in environment: {api_env}")

        # Initialize service
        service = CASToCerveyEligibilityService()

        # Use different output directory for local vs remote environments
        if api_env in ['local']:
            output_dir = os.getenv("LOCAL_OUTPUT_DIR", "app/output/cas_to_cervey_eligibility")
        else:
            output_dir = "temp/cas_to_cervey_eligibility"

        # Execute the job - this will fetch ALL records across all pages
        logger.info("Processing eligibility file (will fetch all pages)")
        success = service.process_eligibility_file(
            api_params=api_params,
            output_dir=output_dir
        )

        if success:
            logger.info("=" * 80)
            logger.info("CAS TO CERVEY ELIGIBILITY JOB COMPLETED SUCCESSFULLY")
            logger.info("=" * 80)
            return {
                'success': True,
                'message': 'CAS to Cervey eligibility file generated and uploaded successfully',
                'job_type': 'cas_to_cervey_eligibility'
            }
        else:
            logger.error("=" * 80)
            logger.error("CAS TO CERVEY ELIGIBILITY JOB FAILED")
            logger.error("=" * 80)
            return {
                'success': False,
                'message': 'CAS to Cervey eligibility file generation failed',
                'job_type': 'cas_to_cervey_eligibility'
            }

    except Exception as e:
        logger.error(f"Unexpected error in CAS to Cervey eligibility job: {e}", exc_info=True)
        return {
            'success': False,
            'message': f'Job failed with error: {str(e)}',
            'job_type': 'cas_to_cervey_eligibility'
        }


def main():
    """
    Main entry point for command-line execution.

    Behavior by environment:
    - Local: File saved locally only (app/output/cas_to_cervey_eligibility/)
    - Development: File uploaded to S3 only (SFTP upload skipped), then local file cleaned up
    - Production: File uploaded to both S3 and SFTP, then local file cleaned up

    The job will automatically fetch ALL member records across all pages from the API.

    Usage:
        python -m app.jobs.cas_to_cervey_eligibility_job

    Returns:
        Exit code (0 for success, 1 for failure)
    """
    # Run the job
    result = run_cas_to_cervey_eligibility_job(api_params=None)

    # Exit with appropriate code
    sys.exit(0 if result.get('success') else 1)


if __name__ == "__main__":
    main()

