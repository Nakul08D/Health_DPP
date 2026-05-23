"""
MEA export orchestration module.
Handles coordinating MEA file generation using REST API calls.
"""
import os
from datetime import datetime, date
from typing import Dict, List, Optional, Any

from app.utils.enrollment_api_client import EnrollmentAPIClient
from app.utils.mea_generator import MEAFileGenerator
from app.utils.mea_mapper import create_benefit_plan_name
from app.utils.s3util import S3Utils
from app.utils.sftp_util import SFTPError, create_sftp_client_from_vendor_config
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.config.vendor_sftp_config import get_vendor_sftp_config, get_supported_vendors
from app.constants import API_ENV, PROD_API_ENV, REVELEER_PLAN_NAME, should_use_mea_v2

from app.utils.logging_utils import get_logger

logger = get_logger(__name__)

class MEAExporter:
    """Orchestrates MEA file export from enrollment data using REST APIs."""

    def __init__(self, output_dir: Optional[str] = None, api_base_url: Optional[str] = None, version: Optional[str] = None):
        """
        Initialize MEA exporter.
        Args:
            output_dir: Directory for MEA files
            api_base_url: Base URL for enrollment API
            version: MEA layout version ("1.0" or "2.0"). If None, auto-detects based on date/environment
        """
        # Auto-detect version if not specified
        if version is None:
            version = "2.0" if should_use_mea_v2() else "1.0"
        
        self.version = version
        
        # Initialize API client for enrollment operations
        api_base_url= os.getenv("COREAPI_BASE_URL")
        self.enrollment_api = EnrollmentAPIClient(api_base_url)
        
        # S3 configuration
        self.environment = os.getenv(API_ENV, 'local').lower()
        self.s3_bucket = os.getenv('S3_BUCKET')
        self.s3_utils = S3Utils(self.s3_bucket) if self.environment != 'local' and self.s3_bucket else None
        
        # Determine if we should use S3-only mode
        self.s3_only_mode = self.environment != 'local' and self.s3_utils is not None and self.s3_bucket
        
        # Initialize MEA generator with appropriate mode and version
        self.mea_generator = MEAFileGenerator(output_dir, s3_only_mode=self.s3_only_mode, version=version)
        
        # Determine file prefix based on environment
        self.file_prefix = 'P' if self.environment == PROD_API_ENV else 'T'
        
        # Initialize secrets manager for SFTP configurations
        self.secrets_manager = SecretsManagerUtils()
        
        logger.info(f"MEA Exporter initialized - Environment: {self.environment}, S3-only mode: {self.s3_only_mode}, MEA version: {version}")

    def export_enrollments(self, 
                          from_date: Optional[date] = None,
                          to_date: Optional[date] = None,
                          enrollment_ids: Optional[List[int]] = None,
                          contract_id: Optional[str] = None,
                          force: bool = False,
                          plan_name: str = "PLAN",
                          is_test: bool = False,
                          vendor_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Export enrollments to MEA file using REST API calls.
        
        Args:
            from_date: Start date filter (inclusive)
            to_date: End date filter (inclusive) 
            enrollment_ids: Specific enrollment IDs to export
            contract_id: Filter by contract ID
            force: Ignore export status and re-export
            plan_name: Plan name for filename
            is_test: True for test mode, False for production mode
            vendor_name: Name of vendor for SFTP upload (optional)
            
        Returns:
            Export result dictionary
        """
        result = {
            'success': False,
            'filename': None,
            'file_path': None,
            's3_key': None,
            's3_url': None,
            'sftp_uploaded': False,
            'sftp_remote_path': None,
            'vendor_name': vendor_name,
            'records_exported': 0,
            'records_processed': 0,
            'records_skipped': 0,
            'errors': [],
            'warnings': [],
            'export_timestamp': datetime.now(),
            's3_only_mode': self.s3_only_mode,
            'contract_id': contract_id,
            'mea_version': self.version  # Add version info to result
        }
        
        temp_file_path = None
        sftp_client = None
        
        try:
            # Log version being used
            logger.info(f"Using MEA layout version: {self.version}")
            
            # Validate vendor configuration if provided
            vendor_config = None
            if vendor_name:
                vendor_config = self._validate_vendor_config(vendor_name, result)
                if not vendor_config:
                    return result
            
            logger.info(f"Fetching enrollment records for export via API (contract_id: {contract_id})...")
            
            # Use enrollment API to fetch data
            try:
                enrollment_response = self.enrollment_api.fetch_enrollments_for_export(
                    from_date=from_date,
                    to_date=to_date,
                    enrollment_ids=enrollment_ids,
                    contract_id=contract_id,
                    force=force
                )
                
                enrollments = enrollment_response.get('enrollments', [])
                result['records_processed'] = len(enrollments)
                
                logger.info(f"Found {len(enrollments)} enrollment records via API for contract_id: {contract_id}")
            except Exception as e:
                error_msg = f"Failed to fetch enrollments via API: {e}"
                logger.error(error_msg)
                result['errors'].append(error_msg)
                return result

            if not enrollments:
                logger.info("No enrollment records found for export.")
                result['warnings'].append("No enrollment records found for export")
                result['success'] = True
                return result

            # Extract plan name from first enrollment if not provided or default
            if plan_name == "PLAN" and enrollments:
                first_enrollment = enrollments[0]
                extracted_plan_name = create_benefit_plan_name(
                    first_enrollment.get('contract_id', ''),
                    first_enrollment.get('plan_id', '')
                )
                if extracted_plan_name:
                    plan_name = extracted_plan_name
                    logger.info(f"Extracted plan name from data: {plan_name}")

            logger.info("Validating and preparing enrollment data...")
            mea_ready_data = []
            skipped_count = 0
            
            for enrollment in enrollments:
                try:
                    # Validate enrollment data via API
                    validation_response = self.enrollment_api.validate_enrollment_data(enrollment)
                    validation_errors = validation_response.get('errors', [])
                    
                    if validation_errors:
                        logger.warning(f"Enrollment ID {enrollment['id']} failed validation: {validation_errors}")
                        result['warnings'].extend([
                            f"Enrollment ID {enrollment['id']}: {error}"
                            for error in validation_errors
                        ])
                        skipped_count += 1
                        continue
                    
                    mea_data = self._prepare_mea_data(enrollment)
                    mea_ready_data.append({
                        'enrollment_id': enrollment['id'],
                        'mea_data': mea_data
                    })
                except Exception as e:
                    error_msg = f"Error processing enrollment ID {enrollment.get('id')}: {e}"
                    logger.error(error_msg)
                    result['errors'].append(error_msg)
                    skipped_count += 1
                    continue

            result['records_skipped'] = skipped_count

            logger.info(f"{len(mea_ready_data)} records ready for MEA generation. {skipped_count} records skipped.")

            if not mea_ready_data:
                logger.warning("No valid enrollment records after validation.")
                result['errors'].append("No valid enrollment records after validation")
                return result

            try:
                mode_info = "temporary file for S3" if self.s3_only_mode else "MEA file"
                logger.info(f"Generating {mode_info} using MEA v{self.version}...")
                enrollment_data_list = [record['mea_data'] for record in mea_ready_data]
                
                # Override is_test based on environment if not explicitly set
                if not is_test:
                    is_test = self.file_prefix == 'T'
                if vendor_name.lower() == 'reveleer':
                    plan_name = REVELEER_PLAN_NAME
                filename, file_path = self.mea_generator.generate_mea_file(
                    enrollment_data_list, None, plan_name, is_test
                )
                result['filename'] = filename
                result['file_path'] = file_path if not self.s3_only_mode else None
                result['records_exported'] = len(mea_ready_data)
                temp_file_path = file_path

                # Upload to S3 if S3 mode is active
                if self.s3_only_mode:
                    try:
                        logger.info("Uploading MEA file to S3...")
                        s3_key = self._generate_s3_key(filename, vendor_name)
                        
                        # Prepare metadata
                        metadata = {
                            'environment': self.environment,
                            'file_prefix': self.file_prefix,
                            'record_count': str(len(mea_ready_data)),
                            'export_timestamp': result['export_timestamp'].isoformat(),
                            'plan_name': plan_name,
                            'mea_version': self.version  # Add version to metadata
                        }
                        
                        s3_url = self.s3_utils.upload_file_with_metadata(
                            file_path, self.s3_bucket, s3_key, metadata
                        )
                        result['s3_key'] = s3_key
                        result['s3_url'] = s3_url
                        logger.info(f"MEA file uploaded to S3: {s3_url}")
                        
                        
                        
                        
                    except Exception as e:
                        error_msg = f"Error uploading to S3: {e}"
                        logger.error(error_msg)
                        result['errors'].append(error_msg)
                        return result

                # Upload to SFTP if vendor is specified
                if vendor_name and vendor_config:
                    try:
                        sftp_result = self._upload_to_sftp(file_path, filename, vendor_config)
                        result.update(sftp_result)
                    except Exception as e:
                        error_msg = f"Error uploading to SFTP for vendor {vendor_name}: {e}"
                        logger.error(error_msg)
                        result['errors'].append(error_msg)
                        # Don't return here - continue with other operations
                # Clean up temporary file        
                self.mea_generator.cleanup_temp_file(file_path)
                temp_file_path = None
                logger.info("Updating export status via API...")
                enrollment_ids_exported = [record['enrollment_id'] for record in mea_ready_data]
                
                try:
                    self.enrollment_api.update_export_status(
                        enrollment_ids_exported, 
                        status='exported',
                        filename=filename,
                        export_timestamp=result['export_timestamp'].isoformat()
                    )
                except Exception as e:
                    error_msg = f"Error updating export status via API: {e}"
                    logger.error(error_msg)
                    result['warnings'].append(error_msg)

                result['success'] = True
                success_msg = f"MEA export completed successfully"
                if self.s3_only_mode:
                    success_msg += f" to S3: {filename}"
                if vendor_name and result.get('sftp_uploaded'):
                    success_msg += f" and SFTP ({vendor_name}): {result.get('sftp_remote_path')}"
                logger.info(success_msg)

            except Exception as e:
                error_msg = f"Error generating MEA file: {e}"
                logger.error(error_msg)
                result['errors'].append(error_msg)
                return result

        except Exception as e:
            error_msg = f"Export failed: {e}"
            logger.error(error_msg)
            result['errors'].append(error_msg)
        
        finally:
            # Clean up SFTP connection
            if sftp_client:
                try:
                    sftp_client.disconnect()
                except Exception as e:
                    logger.warning(f"Error disconnecting SFTP: {e}")
            
            # Clean up any remaining temporary file
            if temp_file_path and self.s3_only_mode:
                self.mea_generator.cleanup_temp_file(temp_file_path)
            
        return result

    def _validate_vendor_config(self, vendor_name: str, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Validate vendor configuration and return config if valid.
        
        Args:
            vendor_name: Name of the vendor
            result: Result dictionary to update with errors
            
        Returns:
            Vendor configuration dictionary or None if invalid
        """
        try:
            vendor_config = get_vendor_sftp_config(vendor_name)
            if not vendor_config:
                supported_vendors = get_supported_vendors()
                error_msg = f"Unsupported vendor '{vendor_name}'. Supported vendors: {supported_vendors}"
                logger.error(error_msg)
                result['errors'].append(error_msg)
                return None
            
            logger.info(f"Using SFTP configuration for vendor: {vendor_name.lower()}")
            return vendor_config
            
        except Exception as e:
            error_msg = f"Error validating vendor configuration for {vendor_name}: {e}"
            logger.error(error_msg)
            result['errors'].append(error_msg)
            return None

    def _upload_to_sftp(self, file_path: str, filename: str, vendor_config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Upload MEA file to vendor SFTP server.
        
        Args:
            file_path: Local path to MEA file
            filename: Name of the MEA file
            vendor_config: Vendor SFTP configuration
            
        Returns:
            Dictionary with SFTP upload results
        """
        sftp_result = {
            'sftp_uploaded': False,
            'sftp_remote_path': None
        }
        
        try:
            logger.info(f"Uploading MEA file to SFTP server for vendor...")
            
            # Get SFTP credentials from secrets manager
            secret_name = vendor_config['secret_name']
            secrets_data = self.secrets_manager.get_secret(secret_name)
            
            if 'error' in secrets_data:
                raise SFTPError(f"Failed to retrieve SFTP secrets: {secrets_data['error']}")
            
            # Create SFTP client
            sftp_client = create_sftp_client_from_vendor_config(vendor_config, secrets_data)
            
            # Determine remote path
            if self.environment == PROD_API_ENV:
                remote_directory = vendor_config['sftp_settings'].get('remote_directory_prod', '/')
                remote_path = f"{remote_directory.rstrip('/')}/{filename}"
            else:
                remote_directory = vendor_config['sftp_settings'].get('remote_directory', '/')
                remote_path = f"{remote_directory.rstrip('/')}/{filename}"
            
            # Upload file
            with sftp_client:
                # Ensure remote directory exists
                if remote_directory != '/':
                    try:
                        sftp_client.create_directory(remote_directory)
                    except SFTPError as e:
                        # Directory might already exist
                        logger.debug(f"Directory creation info: {e}")
                
                # Upload the file
                success = sftp_client.upload_file(file_path, remote_path)
                
                if success:
                    sftp_result['sftp_uploaded'] = True
                    sftp_result['sftp_remote_path'] = remote_path
                    logger.info(f"Successfully uploaded MEA file to SFTP: {remote_path}")
                else:
                    raise SFTPError("SFTP upload returned False")
            
        except Exception as e:
            logger.error(f"SFTP upload failed: {e}")
            raise SFTPError(f"SFTP upload failed: {e}")
        
        return sftp_result

    def _generate_s3_key(self, filename: str, vendor_name: Optional[str]) -> str:
        """Generate S3 key for MEA file based on today's date and environment."""
        today = datetime.now()
        
        # Structure: vendor/mea/filename or just mea/filename if no vendor
        if vendor_name:
            s3_key = f"{vendor_name.lower()}/mea/{filename}"
        else:
            s3_key = f"mea/{filename}"
        
        logger.info(f"Generated S3 key: {s3_key}")
        return s3_key
    
    def _prepare_mea_data(self, enrollment: Dict) -> Dict:
        """
        Prepare enrollment data for MEA generation.
        
        Args:
            enrollment: Raw enrollment record dictionary
            
        Returns:
            Processed data dictionary for MEA generation
        """
        # Add computed fields
        mea_data = enrollment.copy()
        
        # Create benefit plan name from contract_id and plan_id
        mea_data['benefit_plan_name'] = create_benefit_plan_name(
            enrollment.get('contract_id', ''),
            enrollment.get('plan_id', '')
        )
        
        # Handle boolean conversions for fields that come as Python booleans
        boolean_fields = {
            'premium_deducted': 'N',  # Default to N if None
            'other_coverage': 'N',
            'email_opt_in': '',  # This field allows empty
            'long_term': 'N',
            'esrd': 'N',
            'state_medicaid': 'N'
        }
        
        # V2 specific fields
        if self.version == "2.0":
            boolean_fields['oec_flag'] = 'N'  # Default OEC flag to N
        
        for field, default_val in boolean_fields.items():
            if field in mea_data:
                value = mea_data[field]
                if value is None:
                    mea_data[field] = default_val
                elif isinstance(value, bool):
                    mea_data[field] = 'Y' if value else 'N'
        
        # Handle work status fields that come as "Yes"/"No" strings
        work_status_fields = ['work_status', 'spouse_work_status']
        for field in work_status_fields:
            if field in mea_data and mea_data[field]:
                value = str(mea_data[field]).lower()
                if value in ['yes', 'y', 'true']:
                    mea_data[field] = 'Y'
                elif value in ['no', 'n', 'false']:
                    mea_data[field] = 'N'
        
        return mea_data

    def get_export_statistics(self) -> Dict[str, Any]:
        """Get export statistics using enrollment API."""
        try:
            return self.enrollment_api.get_export_statistics()
        except Exception as e:
            logger.error(f"Error getting export statistics via API: {e}")
            raise
    
    def reset_export_status(self, enrollment_ids: List[int]) -> int:
        """Reset export status using enrollment API."""
        try:
            response = self.enrollment_api.reset_export_status(enrollment_ids)
            return response.get('updated_count', 0)
        except Exception as e:
            logger.error(f"Error resetting export status via API: {e}")
            raise

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run MEA Exporter")
    parser.add_argument('--from-date', type=str, help='Start date (YYYY-MM-DD)')
    parser.add_argument('--to-date', type=str, help='End date (YYYY-MM-DD)')
    parser.add_argument('--enrollment-ids', type=str, help='Comma-separated enrollment IDs')
    parser.add_argument('--contract-id', type=str, help='Filter by contract ID (e.g., H8879)')
    parser.add_argument('--plan-name', type=str, default='PLAN', help='Plan name for filename')
    parser.add_argument('--output-dir', type=str, default=None, help='Output directory for MEA files')
    parser.add_argument('--api-base-url', type=str, default=None, help='Base URL for enrollment API')
    parser.add_argument('--force', action='store_true', help='Force re-export')
    parser.add_argument('--test', action='store_true', help='Test mode (T prefix)')
    parser.add_argument('--vendor', type=str, help='Vendor name for SFTP upload (e.g., Reveleer)')
    args = parser.parse_args()

    from datetime import datetime

    from_date = datetime.strptime(args.from_date, '%Y-%m-%d').date() if args.from_date else None
    to_date = datetime.strptime(args.to_date, '%Y-%m-%d').date() if args.to_date else None
    enrollment_ids = [int(eid) for eid in args.enrollment_ids.split(',')] if args.enrollment_ids else None

    exporter = MEAExporter(output_dir=args.output_dir, api_base_url=args.api_base_url)
    result = exporter.export_enrollments(
        from_date=from_date,
        to_date=to_date,
        enrollment_ids=enrollment_ids,
        contract_id=args.contract_id,
        force=args.force,
        plan_name=args.plan_name,
        is_test=args.test,
        vendor_name=args.vendor
    )

    print("\nMEA Export Result:")
    for k, v in result.items():
        print(f"{k}: {v}")