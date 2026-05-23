"""
Provider export scheduled job.
"""
import os
import argparse
from datetime import datetime, date, timedelta
from typing import Dict, Any, Optional

from app.services.provider.provider_exporter import ProviderExporter
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def run_provider_export(contract_id: str = "H8879", vendor_name: str = "reveleer", 
                       is_test: bool = True, date_from: Optional[str] = None, 
                       date_to: Optional[str] = None) -> Dict[str, Any]:
    """Run the scheduled provider export job."""
    try:
        logger.info(f"Starting scheduled provider export job for contract {contract_id}")
        
        if date_from or date_to:
            logger.info(f"Date range filtering: {date_from} to {date_to}")
        
        api_base_url = os.getenv("COREAPI_BASE_URL")
        
        exporter = ProviderExporter(api_base_url=api_base_url)
        
        result = exporter.export_providers(
            contract_id=contract_id,
            vendor_name=vendor_name,
            is_test=is_test,
            date_from=date_from,
            date_to=date_to
        )
        
        if result.get('success'):
            logger.info("Provider export completed successfully")
            logger.info(f"Records exported: {result.get('records_exported', 0)}")
            logger.info(f"Filename: {result.get('filename')}")
            
            if result.get('s3_url'):
                logger.info(f"S3 URL: {result.get('s3_url')}")
            
            if result.get('sftp_uploaded'):
                logger.info(f"SFTP upload successful: {result.get('sftp_remote_path')}")
        else:
            logger.error("Provider export failed")
            for error in result.get('errors', []):
                logger.error(f"   - {error}")
        
        return result
        
    except Exception as e:
        error_msg = f"Provider export job failed: {e}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'errors': [error_msg],
            'job_timestamp': datetime.now().isoformat(),
            'contract_id': contract_id,
            'vendor_name': vendor_name
        }


def health_check_provider_export() -> bool:
    """
    Perform health check for provider export job.
    
    Returns:
        True if health check passes
    """
    try:
        logger.info("Performing provider export health check...")
        
        # Initialize exporter
        api_base_url = os.getenv("COREAPI_BASE_URL")
        exporter = ProviderExporter(api_base_url=api_base_url)
        
        # Validate vendor configuration
        vendor_config = exporter._validate_vendor_config('reveleer', {})
        if not vendor_config:
            logger.error("Health check failed: Invalid vendor configuration")
            return False
        
        # Check if secrets are accessible
        secret_name = vendor_config['secret_name']
        secrets_data = exporter.secrets_manager.get_secret(secret_name)
        if 'error' in secrets_data:
            logger.error(f"Health check failed: Cannot access secrets: {secrets_data['error']}")
            return False
        
        logger.info("Provider export health check passed")
        return True
        
    except Exception as e:
        logger.error(f"Provider export health check failed: {e}", exc_info=True)
        return False


def run_provider_reveleer_export(date_from: Optional[str] = None, 
                                date_to: Optional[str] = None) -> Dict[str, Any]:
    """
    Run provider export specifically for Reveleer vendor.
    
    Args:
        date_from: Start date for filtering (YYYY-MM-DD format)
        date_to: End date for filtering (YYYY-MM-DD format)
    
    Returns:
        Export result dictionary
    """
    return run_provider_export(
        contract_id=os.getenv("REVELEER_CONTRACT_ID", "H8879"),
        vendor_name='reveleer',
        date_from=date_from,
        date_to=date_to
    )


def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Provider Export Job')
    
    parser.add_argument(
        '--contract_id',
        type=str,
        default=os.getenv("CONTRACT_ID", "H8879"),
        help='Contract ID to export providers for (default: H8879)'
    )
    
    parser.add_argument(
        '--vendor_name',
        type=str,
        default=os.getenv("VENDOR_NAME", "reveleer"),
        help='Vendor name for SFTP upload (default: reveleer)'
    )
    
    parser.add_argument(
        '--is_test',
        action='store_true',
        default=os.getenv("IS_TEST", "true").lower() == "true",
        help='Run in test mode (default: true)'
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


def validate_date_format(date_string: str, param_name: str) -> bool:
    """Validate date string format."""
    if not date_string:
        return True
    
    try:
        datetime.strptime(date_string, '%Y-%m-%d')
        return True
    except ValueError:
        logger.error(f"Invalid {param_name} format: {date_string}. Expected format: YYYY-MM-DD")
        return False


def main():
    """Main function to trigger provider export from command line."""
    try:
        # Parse command line arguments
        args = parse_arguments()
        
        # Validate date formats if provided
        if args.date_from and not validate_date_format(args.date_from, 'date_from'):
            return 1
        
        if args.date_to and not validate_date_format(args.date_to, 'date_to'):
            return 1
        
        logger.info("PROVIDER EXPORT JOB STARTED")
        logger.info(f"Contract ID: {args.contract_id}")
        logger.info(f"Vendor: {args.vendor_name}")
        logger.info(f"Test Mode: {args.is_test}")
        
        if args.date_from or args.date_to:
            logger.info(f"Date Range: {args.date_from or 'N/A'} to {args.date_to or 'N/A'}")
        
        if args.vendor_name.lower() == 'reveleer':
            result = run_provider_export(
                contract_id=os.getenv("REVELEER_CONTRACT_ID", args.contract_id),
                vendor_name='reveleer',
                is_test=args.is_test,
                date_from=args.date_from,
                date_to=args.date_to
            )
        else:
            result = run_provider_export(
                contract_id=args.contract_id,
                vendor_name=args.vendor_name,
                is_test=args.is_test,
                date_from=args.date_from,
                date_to=args.date_to
            )
        
        logger.info("EXPORT SUMMARY:")
        
        if result.get('success'):
            logger.info("Status: SUCCESS")
            logger.info(f"Records Fetched: {result.get('records_fetched', 0)}")
            logger.info(f"Records Exported: {result.get('records_exported', 0)}")
            
            specialty_records = result.get('specialty_records', 0)
            if specialty_records > 0:
                logger.info(f"Specialty Records: {specialty_records}")
            
            duplicates_removed = result.get('duplicates_removed', 0)
            if duplicates_removed > 0:
                logger.info(f"Duplicates Removed: {duplicates_removed}")
            
            logger.info(f"Provider Filename: {result.get('provider_filename', 'N/A')}")
            if result.get('specialty_filename'):
                logger.info(f"Specialty Filename: {result.get('specialty_filename', 'N/A')}")
            logger.info(f"Processing Time: {result.get('processing_time', 0):.2f}s")
            
            # Handle S3 URLs (now a dict)
            s3_urls = result.get('s3_urls', {})
            if s3_urls:
                if 'provider' in s3_urls:
                    logger.info(f"Provider S3 URL: {s3_urls['provider']}")
                if 'specialty' in s3_urls:
                    logger.info(f"Specialty S3 URL: {s3_urls['specialty']}")
            
            # Handle SFTP results (now a dict)
            sftp_results = result.get('sftp_results', {})
            if sftp_results:
                provider_sftp = sftp_results.get('provider', {})
                if provider_sftp and provider_sftp.get('sftp_uploaded'):
                    logger.info(f"Provider SFTP: Uploaded to {provider_sftp.get('sftp_remote_path', 'N/A')}")
                    logger.info(f"Server: {provider_sftp.get('sftp_server', 'N/A')}")
                elif provider_sftp and provider_sftp.get('sftp_error'):
                    logger.warning(f"Provider SFTP Error: {provider_sftp.get('sftp_error')}")
                
                specialty_sftp = sftp_results.get('specialty', {})
                if specialty_sftp and specialty_sftp.get('sftp_uploaded'):
                    logger.info(f"Specialty SFTP: Uploaded to {specialty_sftp.get('sftp_remote_path', 'N/A')}")
                elif specialty_sftp and specialty_sftp.get('sftp_error'):
                    logger.warning(f"Specialty SFTP Error: {specialty_sftp.get('sftp_error')}")
            
            # Handle local file paths
            if result.get('local_provider_file'):
                logger.info(f"Local Provider File: {result.get('local_provider_file')}")
            if result.get('local_specialty_file'):
                logger.info(f"Local Specialty File: {result.get('local_specialty_file')}")
        else:
            logger.error("Status: FAILED")
            errors = result.get('errors', [])
            for i, error in enumerate(errors, 1):
                logger.error(f"   {i}. {error}")
        
        logger.info("PROVIDER EXPORT JOB COMPLETED")
        
        return 0 if result.get('success') else 1
        
    except Exception as e:
        logger.error("PROVIDER EXPORT JOB CRASHED")
        logger.error(f"Error: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    """Entry point when script is run directly."""
    exit_code = main()
    exit(exit_code)
