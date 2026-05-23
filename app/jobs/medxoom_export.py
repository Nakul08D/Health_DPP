"""
Medxoom claims export scheduled job.
"""
import os
import argparse
from datetime import datetime
from typing import Dict, Any, Optional

from app.services.medxoom.medxoom_exporter import MedxoomExporter
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def _log_export_success(result: Dict[str, Any]) -> None:
    """Log successful export result details."""
    logger.info("Medxoom claims export completed successfully")
    logger.info(f"Header records: {result.get('header_records', 0)}")
    logger.info(f"Detail records: {result.get('detail_records', 0)}")
    logger.info(f"Header filename: {result.get('header_filename')}")
    logger.info(f"Detail filename: {result.get('detail_filename')}")
    
    if result.get('header_s3_url'):
        logger.info(f"Header S3 URL: {result.get('header_s3_url')}")
    if result.get('detail_s3_url'):
        logger.info(f"Detail S3 URL: {result.get('detail_s3_url')}")
    
    if result.get('header_sftp_result'):
        logger.info(f"Header SFTP result: {result.get('header_sftp_result')}")
    if result.get('detail_sftp_result'):
        logger.info(f"Detail SFTP result: {result.get('detail_sftp_result')}")


def _log_export_failure(result: Dict[str, Any]) -> None:
    """Log failed export result details."""
    logger.error("Medxoom claims export failed")
    for error in result.get('errors', []):
        logger.error(f"   - {error}")


def run_medxoom_export(contract_id: Optional[str] = None, date_from: Optional[str] = None,
                      date_to: Optional[str] = None) -> Dict[str, Any]:
    """Run the scheduled Medxoom claims export job."""
    try:
        logger.info("Starting scheduled Medxoom claims export job")
        
        if contract_id:
            logger.info(f"Contract ID filter: {contract_id}")
        if date_from or date_to:
            logger.info(f"Date range filtering: {date_from or 'N/A'} to {date_to or 'N/A'}")
        
        api_base_url = os.getenv("COREAPI_BASE_URL")
        exporter = MedxoomExporter(api_base_url=api_base_url)
        
        result = exporter.export_files(
            contract_id=contract_id,
            date_from=date_from,
            date_to=date_to
        )
        
        if result.get('success'):
            _log_export_success(result)
        else:
            _log_export_failure(result)
        
        return result
        
    except Exception as e:
        error_msg = f"Medxoom claims export job failed: {e}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'errors': [error_msg],
            'job_timestamp': datetime.now().isoformat(),
            'contract_id': contract_id
        }


def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Medxoom Claims Export Job')
    
    parser.add_argument(
        '--contract_id',
        type=str,
        help='Contract ID to export data for (optional)'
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


def _log_summary_success(result: Dict[str, Any]) -> None:
    """Log export summary for successful export."""
    logger.info("Status: SUCCESS")
    logger.info(f"Header Records: {result.get('header_records', 0)}")
    logger.info(f"Detail Records: {result.get('detail_records', 0)}")
    logger.info(f"Header Filename: {result.get('header_filename', 'N/A')}")
    logger.info(f"Detail Filename: {result.get('detail_filename', 'N/A')}")
    logger.info(f"Processing Time: {result.get('processing_time', 0):.2f}s")
    
    if result.get('header_s3_url'):
        logger.info(f"Header S3 URL: {result.get('header_s3_url')}")
    if result.get('detail_s3_url'):
        logger.info(f"Detail S3 URL: {result.get('detail_s3_url')}")
    
    header_sftp = result.get('header_sftp_result', {})
    if header_sftp.get('sftp_uploaded'):
        logger.info(f"Header SFTP: {header_sftp.get('sftp_remote_path')}")
    
    detail_sftp = result.get('detail_sftp_result', {})
    if detail_sftp.get('sftp_uploaded'):
        logger.info(f"Detail SFTP: {detail_sftp.get('sftp_remote_path')}")
    
    if result.get('local_header_file'):
        logger.info(f"Local Header File: {result.get('local_header_file')}")
    if result.get('local_detail_file'):
        logger.info(f"Local Detail File: {result.get('local_detail_file')}")


def _log_summary_failure(result: Dict[str, Any]) -> None:
    """Log export summary for failed export."""
    logger.error("Status: FAILED")
    errors = result.get('errors', [])
    for i, error in enumerate(errors, 1):
        logger.error(f"   {i}. {error}")


def main():
    """Main function to trigger Medxoom claims export from command line."""
    try:
        args = parse_arguments()
        
        logger.info("MEDXOOM CLAIMS EXPORT JOB STARTED")
        
        if args.contract_id:
            logger.info(f"Contract ID: {args.contract_id}")
        if args.date_from or args.date_to:
            logger.info(f"Date Range: {args.date_from or 'N/A'} to {args.date_to or 'N/A'}")
        
        result = run_medxoom_export(
            contract_id=args.contract_id,
            date_from=args.date_from,
            date_to=args.date_to
        )
        
        logger.info("EXPORT SUMMARY:")
        
        if result.get('success'):
            _log_summary_success(result)
        else:
            _log_summary_failure(result)
        
        logger.info("MEDXOOM CLAIMS EXPORT JOB COMPLETED")
        
        return 0 if result.get('success') else 1
        
    except Exception as e:
        logger.error("MEDXOOM CLAIMS EXPORT JOB CRASHED")
        logger.error(f"Error: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    exit_code = main()
    exit(exit_code)
