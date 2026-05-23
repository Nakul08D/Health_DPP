"""
Medxoom Accumulator Job.

This job orchestrates the generation and delivery of accumulator files for Medxoom.

Schedule: 
"""

import sys
import os
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.services.medxoom_accumulator_service import MedxoomAccumulatorService
from app.constants import API_ENV, ENV_S3_BUCKET
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def main():
    """
    Main function to execute Medxoom accumulator file generation.

    Behavior by environment:
    - Local: File saved locally only (app/output/medxoom_accumulator/)
    - Development/Production: File uploaded to both S3 and SFTP, then local file cleaned up

    Schedule:
    - 

    Returns:
        int: Exit code (0 for success, 1 for failure)
    """
    try:
        logger.info("Starting Medxoom accumulator file generation job")

        # Log environment information
        api_env = os.getenv(API_ENV, 'production')
        s3_bucket = os.getenv(ENV_S3_BUCKET)
        logger.info(f"Running in environment: {api_env}")

        if api_env not in ['local', 'development']:
            if s3_bucket:
                logger.info(f"S3 bucket configured: {s3_bucket}")
            else:
                logger.warning("S3_BUCKET not configured - S3 upload will be skipped")

        # Initialize service
        service = MedxoomAccumulatorService()

        # Use different output directory for local vs remote environments
        if api_env.lower() in ['local']:
            output_dir = os.getenv("LOCAL_OUTPUT_DIR", "app/output/medxoom_accumulator")
        else:
            output_dir = "temp/medxoom_accumulator"

        # Execute the job without date filtering
        logger.info("Processing medxoom accumulator file (no date filtering)")
        success = service.process_accumulator_file(
            api_params=None,
            output_dir=output_dir
        )
        
        if success:
            logger.info("Medxoom accumulator file generation completed successfully")
            return 0
        else:
            logger.error("Medxoom accumulator file generation failed")
            return 1
            
    except Exception as e:
        logger.error(f"Unexpected error in Medxoom accumulator job: {e}")
        return 1


if __name__ == "__main__":
    # Run the job without any arguments
    exit_code = main()
    sys.exit(exit_code)

