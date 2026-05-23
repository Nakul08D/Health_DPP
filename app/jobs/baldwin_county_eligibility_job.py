"""
Baldwin County Eligibility Job

Scheduled job to process Baldwin County eligibility files from S3,
transform them to Cervey format, and deliver to Cervey SFTP.

Scheduled: Weekly (Mondays at 1:00 PM CST)
"""

import os
from typing import Dict, Any

from app.services.baldwin_county_eligibility_service import BaldwinCountyEligibilityService
from app.utils.logging_utils import setup_logging

logger = setup_logging()


def run_baldwin_county_eligibility_ingestion() -> Dict[str, Any]:
    """
    Execute Baldwin County eligibility file ingestion job.

    This job is scheduled to run weekly (Mondays at 1:00 PM CST) via
    AWS EventBridge Scheduler to process Baldwin County eligibility files.

    Workflow:
    1. Fetch CSV files from qhs-xfer S3 bucket (baldwin-county/Eligibility/In)
    2. Archive original CSV to main S3 bucket
    3. Transform to Cervey Excel format
    4. Upload Excel to S3 (tracking) and Cervey SFTP (delivery in prod only)
    5. Move processed CSV to baldwin-county/Eligibility/Processed in S3

    Returns:
        dict: Response with statusCode and body containing results
    """

    try:
        logger.info("[BALDWIN] Starting Baldwin County eligibility ingestion job")

        # Initialize service
        service = BaldwinCountyEligibilityService()

        # Process all files
        result = service.process_eligibility_files()

        # Format response
        if result["success"]:
            logger.info(
                f"[BALDWIN] Job completed successfully. "
                f"Processed {result['files_processed']} file(s)"
            )
            return {
                "statusCode": 200,
                "body": result
            }
        else:
            logger.error(f"[BALDWIN] Job completed with errors: {result.get('message')}")
            return {
                "statusCode": 500,
                "body": result
            }

    except Exception as e:
        logger.exception(f"[BALDWIN] Job failed with unexpected error: {e}")
        return {
            "statusCode": 500,
            "body": {
                "success": False,
                "error": str(e),
                "message": "Job failed unexpectedly"
            }
        }


def main():
    """CLI entry point for manual testing."""
    import json
    result = run_baldwin_county_eligibility_ingestion()
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
