import logging
import os
from typing import Dict, List, Any, Optional
from datetime import datetime
from pathlib import Path

from app.utils.nations_benefit_eligibility_generator import NationsBenefitEligibilityGenerator
from app.utils.s3util import S3Utils
from app.utils.rest_client import RestClient as APIClient
from app.utils.sftp_util import SFTPUtil, create_sftp_client_from_vendor_config
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import (
    API_ENV, ENV_S3_BUCKET, NATIONS_BENEFIT_GROUP_ID,
)

class NationsBenefitEligibilityService:
    """Service for processing Nations Benefit eligibility files"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        try:
            self.generator = NationsBenefitEligibilityGenerator()
        except Exception as e:
            self.logger.error(f"Failed to initialize generator: {e}")
            raise
        
        self.core_api_base_url = os.getenv('COREAPI_BASE_URL', 'http://localhost:3000')
        self.api_client = APIClient(base_url=self.core_api_base_url)
        
        # Initialize cloud services for non-local environments
        self.api_env = os.getenv(API_ENV, 'production').lower()
        self.secrets_manager = SecretsManagerUtils()
        self.sftp_client = None
        
        if self.api_env not in ['local']:
            self.s3_utils = S3Utils(bucket_name=os.getenv(ENV_S3_BUCKET))
        else:
            self.s3_utils = None

    def fetch_member_data(self, group_id: str, api_params: Optional[Dict] = None) -> List[Dict[str, Any]]:
        """
        Fetch member data from API with automatic pagination
        
        Args:
            group_id: Group ID to filter members
            api_params: Additional API parameters (optional)
            
        Returns:
            List of member records
        """
        try:
            all_members = []
            page = 1
            page_size = 100
            
            # Default API parameters
            params = {
                'group_id': group_id,
                'limit': page_size,
                'page': page
            }
            
            # Merge with provided params
            if api_params:
                params.update(api_params)
            
            while True:
                params['page'] = page
                
                # Fetch data from API
                response = self.api_client.fetch_data('eligibility/nations-benefit', params)
                
                if not response:
                    self.logger.warning(f"No response returned for page {page}")
                    break
                
                # Extract data from the new API response format
                members = response.get('data', [])
                pagination = response.get('pagination', {})
                
                if not members:
                    break
                
                all_members.extend(members)
                
                # Check pagination info for more pages
                total_pages = pagination.get('pages', 1)
                current_page = pagination.get('page', page)
                
                if current_page >= total_pages:
                    break
                
                page += 1
            
            return all_members
            
        except Exception as e:
            self.logger.error(f"Error fetching member data: {e}")
            raise

    def process_eligibility_file(self, 
                               group_id: str, 
                               api_params: Optional[Dict] = None,
                               output_dir: str = "app/output/nations_benefit_eligibility") -> bool:
        """
        Process complete eligibility file workflow
        
        Args:
            group_id: Group ID to process
            api_params: Additional API parameters
            output_dir: Directory for output files
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Fetch member data
            members = self.fetch_member_data(group_id, api_params)
            
            if not members:
                self.logger.warning("No member data found - skipping file generation")
                return False
            
            # Determine environment for filename
            environment = "TEST" if self.api_env in ['local', 'development', 'staging'] else "PROD"
            
            # Generate output file
            output_result = self.generator.generate_file(
                member_data=members,
                output_path=output_dir,
                environment=environment
            )
            
            if not output_result['success']:
                self.logger.error(f"File generation failed: {output_result.get('error')}")
                return False
            
            file_path = output_result['file_path']
            self.logger.info(f"File generated successfully: {file_path}")
            self.logger.info(f"Records processed: {output_result['records_processed']}")
            self.logger.info(f"Records written: {output_result['records_written']}")
            
            # Handle validation errors
            validation_errors = output_result.get('validation_errors', [])
            if validation_errors:
                self.logger.warning(f"Validation errors encountered: {len(validation_errors)}")
                for i, error in enumerate(validation_errors[:10]):  # Log first 10 errors
                    self.logger.warning(f"Validation error {i+1}: {error}")
                if len(validation_errors) > 10:
                    self.logger.warning(f"... and {len(validation_errors) - 10} more validation errors")
            
            # Upload to cloud services for non-local environments
            if self.api_env not in ['local']:
                success = self._upload_to_cloud_services(file_path)
                
                # Clean up local file after upload
                if success:
                    try:
                        os.remove(file_path)
                    except Exception as e:
                        self.logger.warning(f"Failed to clean up local file: {e}")
                
                return success
            else:
                return True
                
        except Exception as e:
            self.logger.error(f"Error processing Nations Benefit eligibility file: {e}")
            return False
    
    def _initialize_sftp_client(self) -> None:
        """Initialize SFTP client using Nations Benefit vendor configuration and secrets manager."""
        try:
            # Get Nations Benefit vendor configuration
            vendor_config = get_vendor_sftp_config("nations-benefit")
            if not vendor_config:
                raise Exception("Nations Benefit vendor configuration not found")
            
            # Get secrets from AWS Secrets Manager
            secret_name = vendor_config['secret_name']
            self.logger.info(f"Retrieving Nations Benefit SFTP secrets: {secret_name}")
            
            secrets_data = self.secrets_manager.get_secret(secret_name)
            if 'error' in secrets_data:
                raise Exception(f"Failed to retrieve Nations Benefit SFTP secrets: {secrets_data['error']}")
            
            # Log connection details for debugging (without exposing sensitive data)
            host = secrets_data.get(vendor_config['secret_keys']['host'])
            username = secrets_data.get(vendor_config['secret_keys']['username'])
            self.logger.info(f"Nations Benefit SFTP connection details - Host: {host}, Username: {username}")
            
            # Create SFTP client using vendor configuration
            self.sftp_client = create_sftp_client_from_vendor_config(vendor_config, secrets_data)
            self.logger.info("Nations Benefit SFTP client initialized successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to initialize Nations Benefit SFTP client: {e}")
            raise

    def _upload_to_sftp(self, local_file_path: str, remote_filename: str) -> bool:
        """Upload the generated file to Nations Benefit SFTP server."""
        try:
            if not self.sftp_client:
                self._initialize_sftp_client()
            
            # Get vendor configuration for remote directory
            vendor_config = get_vendor_sftp_config("nations-benefit")
            sftp_settings = vendor_config['sftp_settings']
            
            # Determine remote directory based on environment
            if self.api_env in ['development', 'qa', 'local']:
                remote_directory = sftp_settings.get('remote_directory', 'Nations Benefits/Outbound')
            else:
                remote_directory = sftp_settings.get('remote_directory_prod', 'Nations Benefits/Outbound')
            
            # Construct full remote path
            remote_path = f"{remote_directory.rstrip('/')}/{remote_filename}"
            
            self.logger.info(f"Uploading file to SFTP: {local_file_path} -> {remote_path}")
            
            # Upload file using SFTP client with better error handling
            try:
                with self.sftp_client:
                    success = self.sftp_client.upload_file(local_file_path, remote_path)
                    
                if success:
                    self.logger.info(f"Successfully uploaded file to Nations Benefit SFTP: {remote_path}")
                    return True
                else:
                    self.logger.error("Nations Benefit SFTP upload returned False")
                    return False
                    
            except Exception as upload_error:
                # Check if it's a connection/network error
                error_msg = str(upload_error).lower()
                if any(keyword in error_msg for keyword in ['connection', 'timeout', '10060', 'network', 'host']):
                    self.logger.error(f"Nations Benefit SFTP connection/network error: {upload_error}")
                    self.logger.error("This may indicate IP whitelisting issues or network connectivity problems")
                    self.logger.error("Please verify:")
                    self.logger.error("1. Your IP address is whitelisted with Nations Benefit")
                    self.logger.error("2. Network connectivity to Nations Benefit's SFTP servers")
                    self.logger.error("3. Firewall settings allow outbound SFTP connections")
                else:
                    self.logger.error(f"Nations Benefit SFTP upload error: {upload_error}")
                raise
                
        except Exception as e:
            self.logger.error(f"Error uploading file to Nations Benefit SFTP: {e}")
            return False
    
    def _upload_to_cloud_services(self, file_path: str) -> bool:
        """
        Upload file to S3 and SFTP
        
        Args:
            file_path: Local file path to upload
            
        Returns:
            bool: True if at least one upload successful
        """
        upload_results = []
        filename = os.path.basename(file_path)
        
        # Upload to S3
        if self.s3_utils:
            try:
                s3_bucket = os.getenv(ENV_S3_BUCKET)
                if s3_bucket:
                    s3_key = f"nations-benefit/eligibility/{filename}"
                    s3_success = self.s3_utils.upload_file(file_path, s3_bucket, s3_key)
                    
                    if s3_success:
                        self.logger.info(f"File uploaded to S3: s3://{s3_bucket}/{s3_key}")
                        upload_results.append(("S3", True))
                    else:
                        self.logger.error("S3 upload failed")
                        upload_results.append(("S3", False))
                else:
                    self.logger.warning("S3_BUCKET not configured - skipping S3 upload")
            except Exception as e:
                self.logger.error(f"Error uploading to S3: {e}")
                upload_results.append(("S3", False))
        
        # Upload to SFTP
        try:
            sftp_success = self._upload_to_sftp(file_path, filename)
            upload_results.append(("SFTP", sftp_success))
        except Exception as e:
            self.logger.error(f"Error uploading to SFTP: {e}")
            upload_results.append(("SFTP", False))
        
        # Log results
        successful_uploads = [name for name, success in upload_results if success]
        failed_uploads = [name for name, success in upload_results if not success]
        
        if successful_uploads:
            self.logger.info(f"Successfully uploaded to: {', '.join(successful_uploads)}")
        
        if failed_uploads:
            self.logger.error(f"Failed to upload to: {', '.join(failed_uploads)}")
        
        # Consider successful if at least one upload succeeded
        return len(successful_uploads) > 0
    
    def generate_test_file(self, sample_size: int = 10, output_dir: str = "app/output/nations_benefit_eligibility") -> bool:
        """
        Generate a test file with sample data
        
        Args:
            sample_size: Number of sample records to include
            output_dir: Output directory
            
        Returns:
            bool: True if successful
        """
        try:
            # Generate sample member data
            sample_members = self._generate_sample_data(sample_size)
            
            # Generate file
            output_result = self.generator.generate_file(
                member_data=sample_members,
                output_path=output_dir,
                environment="TEST"
            )
            
            if output_result['success']:
                return True
            else:
                self.logger.error(f"Test file generation failed: {output_result.get('error')}")
                return False
                
        except Exception as e:
            self.logger.error(f"Error generating test file: {e}")
            return False
    
    def _generate_sample_data(self, count: int) -> List[Dict[str, Any]]:
        """Generate sample member data for testing"""
        import random
        from datetime import date, timedelta
        
        sample_data = []
        
        for i in range(count):
            # Generate random birth date (age 65-90)
            age = random.randint(65, 90)
            birth_date = date.today() - timedelta(days=age * 365)
            
            sample_member = {
                'member_id': f"{i+1:011d}01",
                'subscriber_id': f"{i+1:09d}",
                'family_link_id': f"{i+1:09d}",
                'alternate_id': f"{i+1:09d}",
                'medicaid_id': "",
                'medicare_id': f"{''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', k=11))}",
                'first_name': f"TestFirst{i+1}",
                'middle_name': random.choice(['A', 'B', 'C', 'D', '']),
                'last_name': f"TestLast{i+1}",
                'gender': random.choice(['M', 'F']),
                'date_of_birth': birth_date.strftime('%Y%m%d'),
                'language': 'English',
                'phone': f"60155{i+1:05d}",
                'alternate_phone': "",
                'effective_date': "20250101",
                'termination_date': "20251231",
                'contract_number': "H8879",
                'pbp_id': "001",
                'plan_id': "MSH8879001",
                'ssbci_indicator': random.choice(['Y', 'N']),
                'plan_name': "Healthy MS 001",
                'benefit_level': "",
                'group_number': "HMH8879",
                'group_name': "Healthy Mississippi Inc",
                'address1': f"{100 + i} Test Street",
                'address2': "",
                'city': "Jackson",
                'state': "MS",
                'zipcode': f"391{i+1:02d}",
                'is_foreign': "N",
                'mailing_address1': "",
                'mailing_address2': "",
                'mailing_city': "",
                'mailing_state': "",
                'mailing_zipcode': "",
                'is_mailing_foreign': "N",
                'pcp_npi': "",
                'pcp_phone': "",
                'pcp_effective_date': "",
                'pcp_end_date': "",
                'caregiver_name': "",
                'caregiver_relationship': "",
                'caregiver_phone': "",
                'condition_code': ""
            }
            sample_data.append(sample_member)
        
        return sample_data
