"""
Cervey Eligibility Job.

This job orchestrates the generation and delivery of eligibility files for Cervey.

Schedule: Runs weekly every Monday at 11:00 PM
"""

import sys
import os
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.services.cervey_eligibility_service import CerveyEligibilityService
from app.constants import API_ENV, ENV_S3_BUCKET
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def main():
    """
    Main function to execute Cervey eligibility file generation.

    Behavior by environment:
    - Local: File saved locally only (app/output/cervey_eligibility/)
    - Development/Production: File uploaded to both S3 and SFTP, then local file cleaned up

    Schedule:
    - Runs weekly every Monday at 11:00 PM

    Returns:
        int: Exit code (0 for success, 1 for failure)
    """
    try:
        logger.info("Starting Cervey eligibility file generation job")

        # Log environment information
        api_env = os.getenv(API_ENV, 'production')
        s3_bucket = os.getenv(ENV_S3_BUCKET)
        logger.info(f"Running in environment: {api_env}")

        if api_env not in ['local', 'development', 'qa']:
            if s3_bucket:
                logger.info(f"S3 bucket configured: {s3_bucket}")
            else:
                logger.warning("S3_BUCKET not configured - S3 upload will be skipped")

        # Initialize service
        service = CerveyEligibilityService()

        # Use different output directory for local vs remote environments
        if api_env.lower() in ['local']:
            output_dir = os.getenv("LOCAL_OUTPUT_DIR", "app/output/cervey_eligibility")
        else:
            output_dir = "temp/cervey_eligibility"

        # Execute the job without date filtering
        logger.info("Processing eligibility file (no date filtering)")
        success = service.process_eligibility_file(
            api_params=None,
            output_dir=output_dir
        )
        
        if success:
            logger.info("Cervey eligibility file generation completed successfully")
            return 0
        else:
            logger.error("Cervey eligibility file generation failed")
            return 1
            
    except Exception as e:
        logger.error(f"Unexpected error in Cervey eligibility job: {e}")
        return 1


if __name__ == "__main__":
    # Run the job without any arguments
    exit_code = main()
    sys.exit(exit_code)

