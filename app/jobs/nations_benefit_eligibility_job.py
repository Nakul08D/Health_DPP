import logging
import sys
import os
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.services.nations_benefit_eligibility_service import NationsBenefitEligibilityService
from app.constants import API_ENV, ENV_S3_BUCKET, NATIONS_BENEFIT_GROUP_ID

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

def main():
    """
    Main function to execute Nations Benefit eligibility file generation.
    
    Behavior by environment:
    - Local: File saved locally only (app/output/nations_benefit_eligibility/)
    - Development/Production: File uploaded to both S3 and SFTP, then local file cleaned up
    
    The job will automatically fetch ALL member records across all pages from the API.
    
    Required environment variables:
    - API_ENV: Environment (local, development, production, staging)
    - S3_BUCKET: S3 bucket name for file storage (non-local environments)
    - AWS credentials for S3 access (non-local environments)
    - COREAPI_BASE_URL: Base URL for member data API
    
    Returns:
        int: Exit code (0 for success, 1 for failure)
    """
    try:
        logger.info("Starting Nations Benefit eligibility file generation job")
        
        # Log environment information
        api_env = os.getenv(API_ENV, 'production')
        s3_bucket = os.getenv(ENV_S3_BUCKET)
        logger.info(f"Running in environment: {api_env}")
        
        if api_env not in ['local', 'development', 'qa']:
            if s3_bucket:
                logger.info(f"S3 bucket configured: {s3_bucket}")
            else:
                logger.warning("S3_BUCKET not configured - S3 upload will be skipped")
            logger.info("SFTP upload will be attempted for Nations Benefit")
        
        # Initialize service
        service = NationsBenefitEligibilityService()
        
        # Configure job parameters using constants
        group_id = NATIONS_BENEFIT_GROUP_ID  # Use constant for Nations Benefit group ID
        
        # Use different output directory for local vs remote environments
        if api_env.lower() in ['local']:
            output_dir = os.getenv("LOCAL_OUTPUT_DIR", "app/output/nations_benefit_eligibility")
        else:
            output_dir = "temp/nations_benefit_eligibility"
        
        # Execute the job - this will now fetch ALL records across all pages
        logger.info(f"Processing eligibility file for group {group_id} (will fetch all pages)")
        success = service.process_eligibility_file(
            group_id=group_id,
            api_params=None,  # Let the service handle pagination automatically
            output_dir=output_dir
        )
        
        if success:
            logger.info("Nations Benefit eligibility file generation completed successfully")
            return 0
        else:
            logger.error("Nations Benefit eligibility file generation failed")
            return 1
            
    except Exception as e:
        logger.error(f"Unexpected error in Nations Benefit eligibility job: {e}")
        return 1

if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
