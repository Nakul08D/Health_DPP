"""
Sunfire export scheduled job.
"""
import os
import argparse
from datetime import datetime
from typing import Dict, Any, Optional

from app.services.sunfire.sunfire_exporter import SunfireExporter
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def run_sunfire_export(contract_id: str = "H8879", date_from: Optional[str] = None,
                      date_to: Optional[str] = None) -> Dict[str, Any]:
    """Run the scheduled Sunfire export job."""
    try:
        logger.info(f"Starting scheduled Sunfire export job for contract {contract_id}")
        
        if date_from or date_to:
            logger.info(f"Date range filtering: {date_from} to {date_to}")
        
        api_base_url = os.getenv("COREAPI_BASE_URL")
        
        exporter = SunfireExporter(api_base_url=api_base_url)
        
        result = exporter.export_files(
            contract_id=contract_id,
            date_from=date_from,
            date_to=date_to
        )
        
        if result.get('success'):
            logger.info("Sunfire export completed successfully")
            logger.info(f"Provider records: {result.get('provider_records', 0)}")
            logger.info(f"Provider filename: {result.get('provider_filename')}")
            
            if result.get('s3_url'):
                logger.info(f"S3 URL: {result.get('s3_url')}")
            
            if result.get('sftp_result'):
                logger.info(f"SFTP result: {result.get('sftp_result')}")
        else:
            logger.error("Sunfire export failed")
            for error in result.get('errors', []):
                logger.error(f"   - {error}")
        
        return result
        
    except Exception as e:
        error_msg = f"Sunfire export job failed: {e}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'errors': [error_msg],
            'job_timestamp': datetime.now().isoformat(),
            'contract_id': contract_id
        }


def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Sunfire Export Job')
    
    parser.add_argument(
        '--contract_id',
        type=str,
        default=os.getenv("CONTRACT_ID", "H8879"),
        help='Contract ID to export data for (default: H8879)'
    )
    
    parser.add_argument(
        '--date_from',
        type=str,
        help='Start date for filtering (YYYY-MM-DD format)'
    )
    
    parser.add_argument(
        '--date_to',
        type=str,
        help='End date for filtering (YYYY-MM-DD format)'
    )
    
    return parser.parse_args()


def main():
    """Main function to trigger Sunfire export from command line."""
    try:
        args = parse_arguments()
        
        logger.info("SUNFIRE EXPORT JOB STARTED")
        logger.info(f"Contract ID: {args.contract_id}")
        
        if args.date_from or args.date_to:
            logger.info(f"Date Range: {args.date_from or 'N/A'} to {args.date_to or 'N/A'}")
        
        result = run_sunfire_export(
            contract_id=args.contract_id,
            date_from=args.date_from,
            date_to=args.date_to
        )
        
        logger.info("EXPORT SUMMARY:")
        
        if result.get('success'):
            logger.info("Status: SUCCESS")
            logger.info(f"Provider Records: {result.get('provider_records', 0)}")
            logger.info(f"Provider Filename: {result.get('provider_filename', 'N/A')}")
            logger.info(f"Processing Time: {result.get('processing_time', 0):.2f}s")
            
            if result.get('s3_url'):
                logger.info(f"Provider S3 URL: {result.get('s3_url')}")
            
            if result.get('sftp_result') and result.get('sftp_result', {}).get('sftp_uploaded'):
                logger.info(f"Provider SFTP: {result.get('sftp_result', {}).get('sftp_remote_path')}")
            
            if result.get('local_provider_file'):
                logger.info(f"Local Provider File: {result.get('local_provider_file')}")
        else:
            logger.error("Status: FAILED")
            errors = result.get('errors', [])
            for i, error in enumerate(errors, 1):
                logger.error(f"   {i}. {error}")
        
        logger.info("SUNFIRE EXPORT JOB COMPLETED")
        
        return 0 if result.get('success') else 1
        
    except Exception as e:
        logger.error("SUNFIRE EXPORT JOB CRASHED")
        logger.error(f"Error: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    exit_code = main()
    exit(exit_code)
