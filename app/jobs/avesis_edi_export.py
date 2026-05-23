"""
Avesis EDI 834 export scheduled job.
"""
import os
from datetime import datetime
from typing import Dict, Any

from app.services.edi.avesis_edi_exporter import AvesisEDIExporter
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def _log_sftp_upload_results(sftp_files: list) -> None:
    """Log SFTP upload results."""
    logger.info(f"📤 SFTP upload successful: {len(sftp_files)} files")
    for file_info in sftp_files:
        logger.info(f"   - {file_info['filename']} -> {file_info['remote_path']}")


def _log_warnings(warnings: list) -> None:
    """Log export warnings."""
    logger.warning(f"⚠️ {len(warnings)} warnings during export")
    for warning in warnings:
        logger.warning(f"   - {warning}")


def _log_export_success(result: Dict[str, Any]) -> None:
    """Log successful export results."""
    logger.info("✅ Avesis EDI 834 export completed successfully")
    logger.info(f"📄 EDI Type: {result.get('edi_type')}")

    if result.get('sftp_uploaded'):
        _log_sftp_upload_results(result.get('sftp_files', []))

    if result.get('warnings'):
        _log_warnings(result.get('warnings'))


def _log_export_failure(result: Dict[str, Any]) -> None:
    """Log export failure."""
    logger.error("❌ Avesis EDI 834 export failed")
    for error in result.get('errors', []):
        logger.error(f"   - {error}")


def run_avesis_edi_export() -> Dict[str, Any]:
    """
    Run the scheduled Avesis EDI 834 export job.

    This job runs every Monday and processes all available data without date filtering.

    Returns:
        Export result dictionary
    """
    try:
        logger.info("Starting scheduled Avesis EDI 834 weekly export job")

        # Get configuration from environment variables
        s3_bucket = os.getenv('S3_BUCKET')
        batch_size = os.getenv('AVESIS_BATCH_SIZE')  # Optional: records per file

        # Initialize Avesis EDI exporter
        exporter = AvesisEDIExporter(
            s3_bucket=s3_bucket,
            batch_size=int(batch_size) if batch_size else None
        )

        # Run the export with SFTP upload (no date filtering)
        result = exporter.export_edi_files(
            params={'page': 1},
            upload_to_sftp=True
        )

        # Log results
        if result.get('success'):
            _log_export_success(result)
        else:
            _log_export_failure(result)

        return result

    except Exception as e:
        error_msg = f"Avesis EDI 834 export job failed: {e}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'errors': [error_msg],
            'job_timestamp': datetime.now().isoformat(),
            'vendor_name': 'avesis',
            'edi_type': '834'
        }


def health_check_avesis_edi() -> bool:
    """
    Perform health check for Avesis EDI export job.
    
    Returns:
        True if health check passes
    """
    try:
        logger.info("Performing Avesis EDI export health check...")
        
        # Initialize exporter
        exporter = AvesisEDIExporter()
        
        # Run health check
        return exporter.health_check()
        
    except Exception as e:
        logger.error(f"Avesis EDI export health check failed: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    # Run the export job
    result = run_avesis_edi_export()
    
    # Print summary
    print("\n" + "="*60)
    print("Avesis EDI 834 Export Job Summary")
    print("="*60)
    print(f"Success: {result.get('success')}")
    print(f"Timestamp: {result.get('export_timestamp')}")
    print(f"SFTP Uploaded: {result.get('sftp_uploaded')}")
    
    if result.get('sftp_files'):
        print(f"\nFiles uploaded ({len(result['sftp_files'])}):")
        for file_info in result['sftp_files']:
            print(f"  ✓ {file_info['filename']}")
    
    if result.get('errors'):
        print(f"\nErrors ({len(result['errors'])}):")
        for error in result['errors']:
            print(f"  ✗ {error}")
    
    if result.get('warnings'):
        print(f"\nWarnings ({len(result['warnings'])}):")
        for warning in result['warnings']:
            print(f"  ⚠ {warning}")
    
    print("="*60)

