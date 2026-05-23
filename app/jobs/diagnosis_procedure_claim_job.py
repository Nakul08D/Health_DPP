"""
Diagnosis Procedure Claim Job

This job runs every Monday to fetch the prior week's paid claims data,
generate a CSV file, upload to S3, and send via email using SMTP.

Schedule: Weekly on Mondays at 6:00 AM
API Endpoint: /diagnosisandprocedure/paid-claims?group_id=HMH8879
"""

import argparse
import sys
from datetime import datetime
from typing import Optional

from app.services.diagnosis_procedure_claim_service import DiagnosisProcedureClaimService
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def run_diagnosis_procedure_claim_job(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    group_id: str = "HMH8879"
) -> bool:
    """
    Run the diagnosis procedure claim job.
    
    This job fetches paid claims data for the prior week (Monday to Sunday),
    generates a CSV file, uploads to S3, and sends via email.
    
    Args:
        date_from: Start date (YYYY-MM-DD). If None, uses prior week Monday.
        date_to: End date (YYYY-MM-DD). If None, uses prior week Sunday.
        group_id: Group ID for filtering claims (default: HMH8879)
        
    Returns:
        True if job completed successfully, False otherwise
    """
    try:
        logger.info("=" * 80)
        logger.info("DIAGNOSIS PROCEDURE CLAIM JOB STARTED")
        logger.info(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"Group ID: {group_id}")
        if date_from and date_to:
            logger.info(f"Custom date range: {date_from} to {date_to}")
        else:
            logger.info("Using prior week date range (auto-calculated)")
        logger.info("=" * 80)
        
        # Initialize service
        service = DiagnosisProcedureClaimService(group_id=group_id)
        
        # Process claim file
        result = service.process_claim_file(
            date_from=date_from,
            date_to=date_to
        )
        
        # Log results
        if result.get('success'):
            logger.info("=" * 80)

            # Check if no data was found
            if result.get('no_data'):
                logger.info("JOB COMPLETED - NO DATA FOUND")
                logger.info(f"Message: {result.get('message')}")
                logger.info(f"Date range: {result.get('date_range')}")
                logger.info(f"Group ID: {result.get('group_id')}")
                logger.info("=" * 80)
                return True

            # Normal success with data
            logger.info("JOB COMPLETED SUCCESSFULLY")
            logger.info(f"File: {result.get('filename')}")
            logger.info(f"Records processed: {result.get('records_processed')}")
            logger.info(f"Date range: {result.get('date_range')}")
            logger.info(f"S3 uploaded: {result.get('s3_uploaded')}")
            logger.info(f"Email sent: {result.get('email_sent')}")

            if result.get('validation_errors'):
                logger.warning(f"Validation errors: {len(result.get('validation_errors'))}")
                for error in result.get('validation_errors')[:5]:  # Log first 5 errors
                    logger.warning(f"  - Record {error.get('record_index')}: {error.get('errors')}")

            logger.info("=" * 80)
            return True
        else:
            logger.error("=" * 80)
            logger.error("JOB FAILED")
            logger.error(f"Error: {result.get('error')}")
            logger.error(f"Date range: {result.get('date_range')}")
            logger.error("=" * 80)
            return False
            
    except Exception as e:
        logger.error("=" * 80)
        logger.error("JOB FAILED WITH EXCEPTION")
        logger.error(f"Error: {e}", exc_info=True)
        logger.error("=" * 80)
        return False


def main():
    """
    Main entry point for command-line execution.
    
    Usage:
        # Run with default settings (prior week)
        python -m app.jobs.diagnosis_procedure_claim_job
        
        # Run with custom date range
        python -m app.jobs.diagnosis_procedure_claim_job --date_from 2025-12-01 --date_to 2025-12-07
        
        # Run with custom group ID
        python -m app.jobs.diagnosis_procedure_claim_job --group_id HMH8879
    """
    parser = argparse.ArgumentParser(
        description='Diagnosis Procedure Claim Job - Fetches prior week paid claims and sends via email'
    )
    
    parser.add_argument(
        '--date_from',
        type=str,
        help='Start date for claims (YYYY-MM-DD). If not provided, uses prior week Monday.',
        default=None
    )
    
    parser.add_argument(
        '--date_to',
        type=str,
        help='End date for claims (YYYY-MM-DD). If not provided, uses prior week Sunday.',
        default=None
    )
    
    parser.add_argument(
        '--group_id',
        type=str,
        help='Group ID for filtering claims (default: HMH8879)',
        default='HMH8879'
    )
    
    args = parser.parse_args()
    
    # Validate date format if provided
    if args.date_from:
        try:
            datetime.strptime(args.date_from, '%Y-%m-%d')
        except ValueError:
            logger.error(f"Invalid date_from format: {args.date_from}. Expected YYYY-MM-DD")
            sys.exit(1)
    
    if args.date_to:
        try:
            datetime.strptime(args.date_to, '%Y-%m-%d')
        except ValueError:
            logger.error(f"Invalid date_to format: {args.date_to}. Expected YYYY-MM-DD")
            sys.exit(1)
    
    # Run the job
    success = run_diagnosis_procedure_claim_job(
        date_from=args.date_from,
        date_to=args.date_to,
        group_id=args.group_id
    )
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()

