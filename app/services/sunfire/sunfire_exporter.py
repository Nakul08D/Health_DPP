"""
Sunfire export service for generating and uploading provider files.
"""

import os
from datetime import datetime
from typing import Dict, List, Optional, Any

from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.utils.sunfire_generator import SunfireFileGenerator
from app.utils.rest_client import RestClient
from app.utils.s3util import S3Utils
from app.utils.sftp_util import create_sftp_client_from_vendor_config
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.logging_utils import get_logger
from app.constants import API_ENV, PROD_API_ENV

logger = get_logger(__name__)


class SunfireExporter:
    """Service for exporting provider data to Sunfire."""
    
    def __init__(self, api_base_url: Optional[str] = None, s3_bucket: Optional[str] = None):
        """
        Initialize Sunfire exporter.
        
        Args:
            api_base_url: Base URL for the Core API
            s3_bucket: S3 bucket name for file uploads
        """
        self.api_base_url = api_base_url or os.getenv("COREAPI_BASE_URL")
        self.s3_bucket = s3_bucket or os.getenv("S3_BUCKET", "qhs-xfer")
        
        if not self.api_base_url:
            raise ValueError("API base URL must be provided or set in COREAPI_BASE_URL environment variable")
        
        self.rest_client = RestClient(self.api_base_url)
        self.s3_utils = S3Utils(self.s3_bucket)
        self.secrets_manager = SecretsManagerUtils()
        
        # Check if running in local environment
        api_env = os.getenv(API_ENV, "").lower()
        is_local_env = api_env == "local"
        
        # Initialize file generator based on environment
        if is_local_env:
            local_output_dir = os.getenv("LOCAL_OUTPUT_DIR", "./sunfire_output")
            self.file_generator = SunfireFileGenerator(output_dir=local_output_dir, s3_only_mode=False)
        else:
            self.file_generator = SunfireFileGenerator(s3_only_mode=True)
        
        logger.info(f"Sunfire exporter initialized with API: {self.api_base_url}, S3 bucket: {self.s3_bucket}")
        logger.info(f"File generation mode: {'Local' if is_local_env else 'S3-only'}")
    
    def  export_files(self, contract_id: str, date_from: Optional[str] = None,
                    date_to: Optional[str] = None) -> Dict[str, Any]:
        """
        Export provider data for Sunfire.
        
        Args:
            contract_id: Contract ID to export data for
            date_from: Start date for filtering (YYYY-MM-DD format)
            date_to: End date for filtering (YYYY-MM-DD format)
            
        Returns:
            Dictionary containing export results
        """
        start_time = datetime.now()
        
        try:
            logger.info(f"Starting Sunfire export for contract {contract_id}")
            
            if date_from or date_to:
                logger.info(f"Date filtering: from={date_from}, to={date_to}")
            
            # Check environment
            api_env = os.getenv(API_ENV, "").lower()
            is_local_env = api_env == "local"
            is_production = api_env == PROD_API_ENV
            
            if is_local_env:
                logger.info("Running in LOCAL environment - skipping S3 and SFTP uploads")
            elif not is_production:
                logger.info("Running in NON-PRODUCTION environment - S3 upload only, no SFTP")
            
            # Validate vendor configuration (only if production and not local)
            vendor_config = None
            if is_production and not is_local_env:
                vendor_config = self._validate_vendor_config('sunfire')
                if not vendor_config:
                    return self._create_error_result("Invalid vendor configuration", start_time)
            
            # Fetch provider data from API
            provider_data = self._fetch_provider_data(contract_id, date_from, date_to)
            if not provider_data:
                return self._create_error_result("No provider data found", start_time)
            
            original_provider_count = len(provider_data)
            logger.info(f"Retrieved {original_provider_count} provider records from API")
            
            # Generate provider file
            provider_filename, provider_file_path = self.file_generator.generate_provider_file(
                provider_records=provider_data,
                include_header=True
            )
            
            s3_url = None
            sftp_result = None
            
            # Upload file to S3 only if not in local environment
            if not is_local_env:
                provider_s3_key = f"sunfire/provider/{provider_filename}"
                s3_url = self._upload_to_s3(provider_file_path, provider_s3_key)
                
                # Upload file to vendor SFTP only if production
                if is_production:
                    sftp_result = self._upload_to_sftp(provider_file_path, provider_filename, vendor_config)
                else:
                    logger.info("Skipping SFTP upload (non-production environment)")
            else:
                logger.info("Skipping S3 upload (local environment)")
                logger.info("Skipping SFTP upload (local environment)")
                logger.info(f"Provider file generated locally: {provider_file_path}")
            
            # Clean up temporary files (only if S3 upload happened and not in local env)
            if not is_local_env:
                self.file_generator.cleanup_temp_file(provider_file_path)
            
            # Create success result
            result = {
                'success': True,
                'provider_filename': provider_filename,
                'provider_records': original_provider_count,
                'contract_id': contract_id,
                'vendor_name': 'sunfire',
                'export_timestamp': start_time.isoformat(),
                'processing_time': (datetime.now() - start_time).total_seconds(),
                'is_local_env': is_local_env,
                'is_production': is_production
            }
            
            # Add S3 URL if uploaded
            if s3_url:
                result['s3_url'] = s3_url
            
            # Add local file path if in local environment
            if is_local_env:
                result['local_provider_file'] = provider_file_path
            
            # Add SFTP result if applicable
            if sftp_result:
                result['sftp_result'] = sftp_result
            
            env_msg = "locally" if is_local_env else ("to cloud services with SFTP" if is_production else "to S3 only")
            logger.info(f"Sunfire export completed successfully {env_msg} in {result['processing_time']:.2f}s")
            
            return result
            
        except Exception as e:
            logger.error(f"Sunfire export failed: {e}", exc_info=True)
            return self._create_error_result(str(e), start_time)
    
    def _fetch_provider_data(self, contract_id: str, date_from: Optional[str] = None,
                           date_to: Optional[str] = None) -> List[Dict[str, Any]]:
        """Fetch provider data from the Core API with pagination."""
        try:
            all_provider_records = []
            page = 1
            limit = 100
            
            logger.info(f"Fetching provider data for contract {contract_id} with pagination")
            
            while True:
                endpoint = f"sunfire/providers"
                
                params = {
                    'contract_id': contract_id,
                    'page': page,
                    'limit': limit
                }
                
                if date_from:
                    params['date_from'] = date_from
                if date_to:
                    params['date_to'] = date_to
                
                logger.info(f"Fetching page {page} from endpoint: {endpoint}")
                
                response = self.rest_client.fetch_data(endpoint, params=params)
                
                if not response:
                    logger.warning(f"No response returned for contract {contract_id}, page {page}")
                    break
                
                provider_records = []
                
                if isinstance(response, dict):
                    data_section = response.get('data', {})
                    if isinstance(data_section, dict):
                        provider_records = data_section.get('data', [])
                        pagination_info = data_section.get('pagination', {})
                    else:
                        logger.error(f"Unexpected data section format: {type(data_section)}")
                        break
                else:
                    logger.error(f"Unexpected API response format: {type(response)}")
                    break
                
                if not provider_records:
                    logger.info(f"No provider records found on page {page}, stopping pagination")
                    break
                
                logger.info(f"Retrieved {len(provider_records)} provider records from page {page}")
                all_provider_records.extend(provider_records)
                
                if pagination_info:
                    current_page = pagination_info.get('page', page)
                    total_pages = pagination_info.get('pages', 1)
                    
                    logger.info(f"Pagination: page {current_page}/{total_pages}")
                    
                    if current_page >= total_pages:
                        logger.info("Reached last page, stopping pagination")
                        break
                else:
                    logger.info("No pagination info found, assuming single page response")
                    break
                
                page += 1
                
                if page > 1000:
                    logger.error("Reached maximum page limit (1000), stopping")
                    break
            
            logger.info(f"Successfully fetched {len(all_provider_records)} total provider records")
            return all_provider_records
            
        except Exception as e:
            logger.error(f"Error fetching provider data: {e}")
            raise
    
    def _upload_to_s3(self, file_path: str, s3_key: str) -> str:
        """Upload file to S3."""
        try:
            logger.info(f"Uploading to S3: {s3_key}")
            
            s3_url = self.s3_utils.upload_file(
                local_file_path=file_path,
                bucket=self.s3_bucket,
                s3_key=s3_key
            )
            
            logger.info(f"Successfully uploaded to S3: {s3_url}")
            return s3_url
            
        except Exception as e:
            logger.error(f"S3 upload failed: {e}")
            raise
    
    def _upload_to_sftp(self, file_path: str, filename: str,
                       vendor_config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Upload file to vendor SFTP server."""
        if not vendor_config or 'sftp_settings' not in vendor_config:
            logger.info("No SFTP configuration found, skipping SFTP upload")
            return None
        
        try:
            logger.info(f"Starting SFTP upload for Sunfire provider file...")
            
            secret_name = vendor_config['secret_name']
            secrets_data = self.secrets_manager.get_secret(secret_name)
            
            if 'error' in secrets_data:
                raise Exception(f"Failed to get SFTP secrets: {secrets_data['error']}")
            
            sftp_client = create_sftp_client_from_vendor_config(vendor_config, secrets_data)
            
            # Determine remote directory
            sftp_settings = vendor_config['sftp_settings']
            is_test_mode = 'test' in filename.lower()
            
            if 'PROVIDER' in sftp_settings:
                type_settings = sftp_settings['PROVIDER']
                if is_test_mode:
                    remote_dir = type_settings.get('remote_directory', '/')
                else:
                    remote_dir = type_settings.get('remote_directory_prod',
                                                 type_settings.get('remote_directory', '/'))
                logger.info(f"Using provider-specific SFTP directory: {remote_dir}")
            else:
                if is_test_mode:
                    remote_dir = sftp_settings.get('remote_directory', '/')
                else:
                    remote_dir = sftp_settings.get('remote_directory_prod',
                                                 sftp_settings.get('remote_directory', '/'))
                logger.info(f"Using general SFTP directory: {remote_dir}")
            
            remote_path = f"{remote_dir.rstrip('/')}/{filename}"
            
            with sftp_client:
                success = sftp_client.upload_file(file_path, remote_path)
                
                if success:
                    logger.info(f"Successfully uploaded Sunfire provider file to SFTP: {remote_path}")
                    return {
                        'sftp_uploaded': True,
                        'sftp_remote_path': remote_path,
                        'sftp_server': sftp_client.host
                    }
                else:
                    raise Exception("SFTP upload returned False")
        
        except Exception as e:
            logger.error(f"Sunfire provider SFTP upload failed: {e}")
            return {
                'sftp_uploaded': False,
                'sftp_error': str(e)
            }
    
    def _validate_vendor_config(self, vendor_name: str) -> Optional[Dict]:
        """Validate vendor configuration."""
        try:
            vendor_config = get_vendor_sftp_config(vendor_name.lower())
            
            if not vendor_config:
                logger.error(f"No SFTP configuration found for vendor: {vendor_name}")
                return None
            
            required_keys = ['secret_name', 'secret_keys', 'sftp_settings']
            for key in required_keys:
                if key not in vendor_config:
                    logger.error(f"Missing required configuration key: {key}")
                    return None
            
            logger.info(f"Vendor configuration validated for: {vendor_name}")
            return vendor_config
            
        except Exception as e:
            logger.error(f"Error validating vendor configuration: {e}")
            return None
    
    def _create_error_result(self, error_message: str, start_time: datetime) -> Dict[str, Any]:
        """Create standardized error result."""
        return {
            'success': False,
            'errors': [error_message],
            'export_timestamp': start_time.isoformat(),
            'processing_time': (datetime.now() - start_time).total_seconds()
        }
