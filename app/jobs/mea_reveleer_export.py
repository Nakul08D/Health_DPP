"""
MEA Reveleer export scheduled job.
"""
import os
from datetime import datetime, date, timedelta
from typing import Dict, Any

from app.services.mea.mea_exporter import MEAExporter
from app.constants import REVELEER_PLAN_ID, should_use_mea_v2

from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def run_mea_reveleer_export() -> Dict[str, Any]:
    """
    Run the scheduled MEA export for Reveleer vendor.
    
    Returns:
        Export result dictionary
    """
    try:
        # Log MEA version being used
        mea_version = "2.0" if should_use_mea_v2() else "1.0"
        logger.info(f"Starting scheduled MEA Reveleer export job using MEA layout v{mea_version}")
        
        # Get configuration from environment variables
        contract_id = REVELEER_PLAN_ID
        vendor_name = 'Reveleer'
        api_base_url= os.getenv("COREAPI_BASE_URL")
        
        # Initialize MEA exporter (version will be auto-detected)
        exporter = MEAExporter(api_base_url=api_base_url)
        
        # Run the export
        result = exporter.export_enrollments(
            contract_id=contract_id,
            vendor_name=vendor_name
        )
        
        # Log results
        if result.get('success'):
            logger.info("✅ MEA Reveleer export completed successfully")
            logger.info(f"📊 Records exported: {result.get('records_exported', 0)}")
            logger.info(f"📄 Filename: {result.get('filename')}")
            logger.info(f"🔢 MEA Version: {result.get('mea_version', 'unknown')}")
            
            if result.get('s3_url'):
                logger.info(f"☁️ S3 URL: {result.get('s3_url')}")
            
            if result.get('sftp_uploaded'):
                logger.info(f"📤 SFTP upload successful: {result.get('sftp_remote_path')}")
            
            if result.get('warnings'):
                logger.warning(f"⚠️ {len(result.get('warnings'))} warnings during export")
        else:
            logger.error("❌ MEA Reveleer export failed")
            for error in result.get('errors', []):
                logger.error(f"   - {error}")
        
        return result
        
    except Exception as e:
        error_msg = f"MEA Reveleer export job failed: {e}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'errors': [error_msg],
            'job_timestamp': datetime.now().isoformat(),
            'vendor_name': 'reveleer'
        }


def health_check_mea_reveleer() -> bool:
    """
    Perform health check for MEA Reveleer export job.
    
    Returns:
        True if health check passes
    """
    try:
        logger.info("Performing MEA Reveleer export health check...")
        
        # Initialize exporter
        exporter = MEAExporter()
        
        # Validate vendor configuration
        vendor_config = exporter._validate_vendor_config('reveleer', {})
        if not vendor_config:
            logger.error("Health check failed: Invalid Reveleer vendor configuration")
            return False
        
        # Check if secrets are accessible
        secret_name = vendor_config['secret_name']
        secrets_data = exporter.secrets_manager.get_secret(secret_name)
        if 'error' in secrets_data:
            logger.error(f"Health check failed: Cannot access secrets: {secrets_data['error']}")
            return False
        
        logger.info("✅ MEA Reveleer export health check passed")
        return True
        
    except Exception as e:
        logger.error(f"MEA Reveleer export health check failed: {e}", exc_info=True)
        return False
