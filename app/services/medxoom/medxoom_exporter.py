"""
Medxoom export service for generating and uploading claim files.
"""
import os
from datetime import datetime
from typing import Dict, List, Optional, Any

from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.utils.medxoom_generator import MedxoomFileGenerator
from app.utils.rest_client import RestClient
from app.utils.s3util import S3Utils
from app.utils.sftp_util import create_sftp_client_from_vendor_config, SFTPError
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.logging_utils import get_logger
from app.constants import API_ENV, PROD_API_ENV

logger = get_logger(__name__)


class MedxoomExporter:
    """Service for exporting claim data to Medxoom."""
    
    def __init__(self, api_base_url: Optional[str] = None, s3_bucket: Optional[str] = None):
        """
        Initialize Medxoom exporter.
        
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
            local_output_dir = os.getenv("LOCAL_OUTPUT_DIR", "./medxoom_output")
            self.file_generator = MedxoomFileGenerator(output_dir=local_output_dir, s3_only_mode=False)
        else:
            self.file_generator = MedxoomFileGenerator(s3_only_mode=True)
        
        logger.info(f"Medxoom exporter initialized with API: {self.api_base_url}, S3 bucket: {self.s3_bucket}")
        logger.info(f"File generation mode: {'Local' if is_local_env else 'S3-only'}")
    
    def _setup_environment(self) -> tuple[bool, bool, Optional[Dict]]:
        """Setup environment and vendor configuration.
        
        Returns:
            Tuple of (is_local_env, is_production, vendor_config)
        """
        api_env = os.getenv(API_ENV, "").lower()
        is_local_env = api_env == "local"
        is_production = api_env == PROD_API_ENV
        
        if is_local_env:
            logger.info("Running in LOCAL environment - files will be saved locally only")
            return is_local_env, is_production, None
        
        if not is_production:
            logger.info(f"Running in {api_env.upper()} environment")
        
        # Validate vendor configuration only in production
        vendor_config = None
        if is_production:
            vendor_config = self._validate_vendor_config("medxoom")
            if not vendor_config:
                raise ValueError("Vendor configuration for 'medxoom' not found or invalid")
        
        return is_local_env, is_production, vendor_config
    
    def _generate_export_files(self, header_data: List[Dict], detail_data: List[Dict]) -> tuple[str, str, str, str]:
        """Generate header and detail files.
        
        Returns:
            Tuple of (header_filename, header_file_path, detail_filename, detail_file_path)
        """
        header_filename, header_file_path = self.file_generator.generate_header_file(
            header_records=header_data,
            include_header=True
        )
        logger.info(f"Header file generated: {header_filename}")
        
        detail_filename, detail_file_path = self.file_generator.generate_detail_file(
            detail_records=detail_data,
            include_header=True
        )
        logger.info(f"Detail file generated: {detail_filename}")
        
        return header_filename, header_file_path, detail_filename, detail_file_path
    
    def _upload_files_to_s3(self, header_file_path: str, header_filename: str,
                           detail_file_path: str, detail_filename: str) -> tuple[str, str]:
        """Upload both files to S3.
        
        Returns:
            Tuple of (header_s3_url, detail_s3_url)
        """
        header_s3_key = f"medxoom/claims/{header_filename}"
        header_s3_url = self._upload_to_s3(header_file_path, header_s3_key)
        logger.info(f"Header file uploaded to S3: {header_s3_url}")
        
        detail_s3_key = f"medxoom/claims/{detail_filename}"
        detail_s3_url = self._upload_to_s3(detail_file_path, detail_s3_key)
        logger.info(f"Detail file uploaded to S3: {detail_s3_url}")
        
        return header_s3_url, detail_s3_url
    
    def _upload_files_to_sftp(self, header_file_path: str, header_filename: str,
                             detail_file_path: str, detail_filename: str,
                             vendor_config: Dict) -> tuple[Optional[Dict], Optional[Dict]]:
        """Upload both files to SFTP.
        
        Returns:
            Tuple of (header_sftp_result, detail_sftp_result)
        """
        header_sftp_result = self._upload_to_sftp(
            header_file_path, header_filename, vendor_config
        )
        if header_sftp_result:
            logger.info(f"Header file uploaded to SFTP: {header_sftp_result.get('sftp_remote_path')}")
        
        detail_sftp_result = self._upload_to_sftp(
            detail_file_path, detail_filename, vendor_config
        )
        if detail_sftp_result:
            logger.info(f"Detail file uploaded to SFTP: {detail_sftp_result.get('sftp_remote_path')}")
        
        return header_sftp_result, detail_sftp_result
    
    def export_files(self, contract_id: Optional[str] = None, date_from: Optional[str] = None,
                    date_to: Optional[str] = None) -> Dict[str, Any]:
        """
        Export claim data for Medxoom.
        
        Args:
            contract_id: Contract ID to export data for (optional)
            date_from: Start date for filtering (YYYY-MM-DD format)
            date_to: End date for filtering (YYYY-MM-DD format)
            
        Returns:
            Dictionary containing export results
        """
        start_time = datetime.now()
        
        try:
            logger.info("Starting Medxoom claims export")
            
            if contract_id:
                logger.info(f"Contract ID filter: {contract_id}")
            if date_from or date_to:
                logger.info(f"Date range filter: {date_from or 'N/A'} to {date_to or 'N/A'}")
            
            # Setup environment and configuration
            is_local_env, is_production, vendor_config = self._setup_environment()
            
            # Fetch claim data from API
            header_data = self._fetch_claim_header_data(contract_id, date_from, date_to)
            detail_data = self._fetch_claim_detail_data(contract_id, date_from, date_to)
            
            if not header_data:
                return self._create_error_result("No claim header data found for specified filters", start_time)
            if not detail_data:
                return self._create_error_result("No claim detail data found for specified filters", start_time)
            
            original_header_count = len(header_data)
            original_detail_count = len(detail_data)
            logger.info(f"Retrieved {original_header_count} header records and {original_detail_count} detail records from API")
            
            # Generate files
            header_filename, header_file_path, detail_filename, detail_file_path = self._generate_export_files(
                header_data, detail_data
            )
            
            # Prepare result dictionary
            result = {
                'success': True,
                'export_timestamp': start_time.isoformat(),
                'contract_id': contract_id,
                'date_from': date_from,
                'date_to': date_to,
                'header_records': original_header_count,
                'detail_records': original_detail_count,
                'header_filename': header_filename,
                'detail_filename': detail_filename,
                'local_header_file': header_file_path if is_local_env else None,
                'local_detail_file': detail_file_path if is_local_env else None,
                'processing_time': (datetime.now() - start_time).total_seconds()
            }
            
            # Upload to S3 and SFTP if not in local mode
            if not is_local_env:
                header_s3_url, detail_s3_url = self._upload_files_to_s3(
                    header_file_path, header_filename, detail_file_path, detail_filename
                )
                result['header_s3_url'] = header_s3_url
                result['detail_s3_url'] = detail_s3_url
                
                # Upload to SFTP in production
                if is_production and vendor_config:
                    header_sftp_result, detail_sftp_result = self._upload_files_to_sftp(
                        header_file_path, header_filename, detail_file_path, detail_filename, vendor_config
                    )
                    if header_sftp_result:
                        result['header_sftp_result'] = header_sftp_result
                    if detail_sftp_result:
                        result['detail_sftp_result'] = detail_sftp_result
                
                # Clean up temporary files
                self.file_generator.cleanup_temp_file(header_file_path)
                self.file_generator.cleanup_temp_file(detail_file_path)
            
            result['processing_time'] = (datetime.now() - start_time).total_seconds()
            logger.info(f"Medxoom export completed successfully in {result['processing_time']:.2f}s")
            
            return result
            
        except Exception as e:
            error_msg = f"Medxoom export failed: {e}"
            logger.error(error_msg, exc_info=True)
            return self._create_error_result(error_msg, start_time)
    
    def _build_api_params(self, page: int, page_size: int, contract_id: Optional[str] = None,
                         date_from: Optional[str] = None, date_to: Optional[str] = None) -> Dict[str, Any]:
        """Build API query parameters for pagination and filtering."""
        params = {
            'page': page,
            'page_size': page_size
        }
        
        if contract_id:
            params['contract_id'] = contract_id
        if date_from:
            params['date_from'] = date_from
        if date_to:
            params['date_to'] = date_to
        
        return params
    
    def _fetch_paginated_data(self, endpoint: str, contract_id: Optional[str] = None,
                             date_from: Optional[str] = None, date_to: Optional[str] = None,
                             data_type: str = "records") -> List[Dict[str, Any]]:
        """Fetch paginated data from API endpoint.
        
        Args:
            endpoint: API endpoint path
            contract_id: Contract ID filter
            date_from: Start date filter
            date_to: End date filter
            data_type: Description of data type for logging
            
        Returns:
            List of all fetched records
        """
        all_records = []
        page = 1
        page_size = 5000
        
        logger.info(f"Fetching {data_type} from API...")
        
        while True:
            params = self._build_api_params(page, page_size, contract_id, date_from, date_to)
            response = self.rest_client.fetch_data(endpoint, params=params)
            
            if not response or 'data' not in response:
                logger.warning(f"No data returned for page {page}")
                break
            
            records = response.get('data', [])
            if not records:
                break
            
            all_records.extend(records)
            logger.info(f"Fetched page {page}: {len(records)} {data_type}")
            
            pagination = response.get('pagination', {})
            if not pagination.get('has_next', False):
                break
            
            page += 1
        
        logger.info(f"Total {data_type} fetched: {len(all_records)}")
        return all_records
    
    def _fetch_claim_header_data(self, contract_id: Optional[str] = None, 
                                date_from: Optional[str] = None,
                                date_to: Optional[str] = None) -> List[Dict[str, Any]]:
        """Fetch claim header data from the Core API with pagination."""
        try:
            return self._fetch_paginated_data(
                '/medxoom/claims/headers',
                contract_id=contract_id,
                date_from=date_from,
                date_to=date_to,
                data_type="header records"
            )
        except Exception as e:
            logger.error(f"Error fetching claim header data: {e}", exc_info=True)
            raise
    
    def _fetch_claim_detail_data(self, contract_id: Optional[str] = None,
                                date_from: Optional[str] = None,
                                date_to: Optional[str] = None) -> List[Dict[str, Any]]:
        """Fetch claim detail data from the Core API with pagination."""
        try:
            return self._fetch_paginated_data(
                '/medxoom/claims/details',
                contract_id=contract_id,
                date_from=date_from,
                date_to=date_to,
                data_type="detail records"
            )
        except Exception as e:
            logger.error(f"Error fetching claim detail data: {e}", exc_info=True)
            raise
    
    def _upload_to_s3(self, file_path: str, s3_key: str) -> str:
        """Upload file to S3."""
        try:
            self.s3_utils.upload_file(
                local_file_path=file_path,
                bucket=self.s3_bucket,
                s3_key=s3_key
            )
            s3_url = f"s3://{self.s3_bucket}/{s3_key}"
            return s3_url
            
        except Exception as e:
            logger.error(f"Error uploading file to S3: {e}", exc_info=True)
            raise
    
    def _upload_to_sftp(self, file_path: str, filename: str,
                       vendor_config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Upload file to vendor SFTP server."""
        if not vendor_config or 'sftp_settings' not in vendor_config:
            logger.warning("SFTP settings not configured")
            return None
        
        # Validate required keys before accessing
        for required_key in ('secret_name', 'secret_keys'):
            if required_key not in vendor_config:
                logger.error(f"Missing required vendor config key: {required_key}")
                return {
                    'sftp_uploaded': False,
                    'sftp_error': f"Missing required vendor config key: {required_key}"
                }
        
        try:
            logger.info("Starting SFTP upload for Medxoom claims file...")
            
            sftp_settings = vendor_config['sftp_settings']
            
            # Retrieve SFTP secrets
            secret_name = vendor_config['secret_name']
            secrets_data = self.secrets_manager.get_secret(secret_name)
            
            if 'error' in secrets_data:
                raise SFTPError(f"Failed to get SFTP secrets: {secrets_data['error']}")
            
            # Create SFTP client
            sftp_client = create_sftp_client_from_vendor_config(vendor_config, secrets_data)
            
            if not sftp_client:
                logger.error("Failed to create SFTP client")
                return None
            
            # Determine remote directory based on environment
            is_test_mode = 'test' in filename.lower()
            if is_test_mode:
                remote_dir = sftp_settings.get('remote_directory', '/')
            else:
                remote_dir = sftp_settings.get('remote_directory_prod',
                                             sftp_settings.get('remote_directory', '/'))
            
            remote_path = f"{remote_dir.rstrip('/')}/{filename}"
            
            logger.info(f"Uploading to SFTP: {remote_path}")
            
            # Upload file using SFTPUtil context manager
            with sftp_client:
                success = sftp_client.upload_file(file_path, remote_path)
                
                if success:
                    logger.info(f"Successfully uploaded Medxoom claims file to SFTP: {remote_path}")
                    return {
                        'sftp_uploaded': True,
                        'sftp_remote_path': remote_path,
                        'sftp_server': sftp_client.host
                    }
                else:
                    raise SFTPError("SFTP upload returned False")
        
        except Exception as e:
            logger.error(f"Medxoom claims SFTP upload failed: {e}", exc_info=True)
            return {
                'sftp_uploaded': False,
                'sftp_error': str(e)
            }
    
    def _validate_vendor_config(self, vendor_name: str) -> Optional[Dict]:
        """Validate vendor configuration."""
        try:
            vendor_config = get_vendor_sftp_config(vendor_name)
            
            if not vendor_config:
                logger.error(f"Vendor configuration for '{vendor_name}' not found")
                return None
            
            # Check for all required configuration keys
            required_keys = ['secret_name', 'secret_keys', 'sftp_settings']
            for key in required_keys:
                if key not in vendor_config:
                    logger.error(f"Missing required configuration key: {key}")
                    return None
            
            logger.info(f"Vendor configuration for '{vendor_name}' validated successfully")
            return vendor_config
            
        except Exception as e:
            logger.error(f"Error validating vendor configuration: {e}", exc_info=True)
            return None
    
    def _create_error_result(self, error_message: str, start_time: datetime) -> Dict[str, Any]:
        """Create standardized error result."""
        return {
            'success': False,
            'errors': [error_message],
            'export_timestamp': start_time.isoformat(),
            'processing_time': (datetime.now() - start_time).total_seconds()
        }
