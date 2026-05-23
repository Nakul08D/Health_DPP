"""
CMS Provider Directory Service
Orchestrates PDF generation by fetching data from Core API and generating PDFs
"""

import os
from datetime import datetime
from typing import Dict, List, Optional
from pathlib import Path

from app.services.cms_directory.core_api_client import CoreAPIClient
from app.services.cms_directory.pdf_generator import ProviderDirectoryPDF
from app.utils.logging_utils import setup_logging
from app.utils.s3util import S3Utils
from app.constants import ENV_S3_BUCKET, API_ENV

logger = setup_logging()


class CMSDirectoryService:
    """Service for generating CMS Provider Directory PDFs"""

    def __init__(self, core_api_base_url: Optional[str] = None, s3_bucket: Optional[str] = None, year: str = "2025"):
        """
        Initialize CMS Directory Service

        Args:
            core_api_base_url: Base URL for Core API
            s3_bucket: S3 bucket name for uploading PDFs
            year: Plan year (2025 or 2026) to determine configuration
        """
        self.year = year
        self.config = self._load_config(year)
        self.core_api_client = CoreAPIClient(base_url=core_api_base_url)
        self.s3_bucket = s3_bucket or os.getenv(ENV_S3_BUCKET)
        self.api_env = os.getenv(API_ENV, 'production').lower()
        self.s3_util = S3Utils(bucket_name=self.s3_bucket) if self.s3_bucket else None

        logger.info(f"CMS Directory Service initialized (Environment: {self.api_env}, Year: {self.year})")

    def _load_config(self, year: str):
        """
        Load configuration based on year

        Args:
            year: Plan year (2025 or 2026)

        Returns:
            Configuration module

        Raises:
            ImportError: If year is not supported
        """
        if year == "2026":
            from app.services.cms_directory import config_2026 as config
            logger.info("Loaded 2026 HMO-POS configuration")
        elif year == "2025":
            from app.services.cms_directory import config_2025 as config
            logger.info("Loaded 2025 HMO configuration")
        else:
            raise ImportError(f"Configuration for year {year} is not available. Supported years: 2025, 2026")

        return config
    
    def _sort_providers_geographically(self, providers: List[Dict], provider_type: str = "individual") -> List[Dict]:
        """
        Sort providers geographically with MS state first, then alphabetically

        Args:
            providers: List of provider dictionaries
            provider_type: Type of provider ("individual" or "facility")

        Returns:
            Sorted list of providers
        """
        def sort_key(provider):
            # MS state comes first (0), all others come after (1)
            state_priority = 0 if provider.get('org_state') == 'MS' else 1
            state = provider.get('org_state', '')
            county = provider.get('org_county', '')
            city = provider.get('org_city', '')

            if provider_type == "individual":
                # For individual providers: state -> county -> city -> last_name -> first_name -> address
                last_name = provider.get('last_name', '')
                first_name = provider.get('first_name', '')
                address = provider.get('org_address', '')
                return (state_priority, state, county, city, last_name, first_name, address)
            else:
                # For facilities: state -> county -> city -> org_name -> address
                org_name = provider.get('org_name', '')
                address = provider.get('org_address', '')
                return (state_priority, state, county, city, org_name, address)

        return sorted(providers, key=sort_key)

    def fetch_all_providers(self) -> Dict[str, List[Dict]]:
        """
        Fetch all provider categories from Core API

        Returns:
            Dictionary with provider data organized by category
        """
        logger.info("Fetching all provider categories from Core API")

        provider_data = {}

        try:
            # Fetch each category
            logger.info("Fetching primary care providers...")
            provider_data['primary_care'] = self.core_api_client.fetch_primary_care_providers()

            logger.info("Fetching specialists...")
            provider_data['specialists'] = self.core_api_client.fetch_specialists()

            logger.info("Fetching hospitals...")
            provider_data['hospitals'] = self.core_api_client.fetch_hospitals()

            logger.info("Fetching skilled nursing facilities...")
            provider_data['skilled_nursing_facilities'] = self.core_api_client.fetch_skilled_nursing_facilities()

            logger.info("Fetching mental health providers...")
            provider_data['mental_health'] = self.core_api_client.fetch_mental_health_providers()

            # Sort each category geographically (MS first, then alphabetically)
            logger.info("Sorting providers geographically (MS state first)...")

            for category_key, providers in provider_data.items():
                if providers:
                    category_info = self.config.PROVIDER_CATEGORIES.get(category_key, {})
                    provider_type = category_info.get('type', 'individual')
                    provider_data[category_key] = self._sort_providers_geographically(providers, provider_type)
                    logger.info(f"  Sorted {len(providers)} {category_key} ({provider_type})")

            # Log summary
            total = sum(len(providers) for providers in provider_data.values())
            logger.info(f"Fetched and sorted {total} total providers across {len(provider_data)} categories")

            for category, providers in provider_data.items():
                logger.info(f"  {category}: {len(providers)} providers")

            return provider_data

        except Exception as e:
            logger.error(f"Error fetching provider data: {e}")
            raise
    
    def generate_pdf(self, provider_data: Dict[str, List[Dict]], filename: Optional[str] = None) -> str:
        """
        Generate PDF from provider data
        
        Args:
            provider_data: Dictionary with provider data organized by category
            filename: Optional custom filename for the PDF
            
        Returns:
            Path to the generated PDF file
        """
        try:
            # Create output directory if needed
            output_dir = Path("output/cms_directory")
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # Generate filename if not provided
            if filename is None:
                filename = self.config.DOCUMENT_METADATA['filename_pattern']
            
            # Full path for the PDF
            pdf_path = output_dir / filename
            
            logger.info(f"Generating PDF: {pdf_path}")
            
            # Generate PDF
            pdf_generator = ProviderDirectoryPDF(str(pdf_path), config=self.config)
            pdf_generator.generate(provider_data)

            # Get file size if file exists (for testing, file might not exist if mocked)
            if os.path.exists(pdf_path):
                file_size = os.path.getsize(pdf_path)
                file_size_mb = file_size / (1024 * 1024)
                logger.info(f"PDF generated successfully: {pdf_path} ({file_size_mb:.2f} MB)")
            else:
                logger.info(f"PDF generation completed: {pdf_path}")
            
            return str(pdf_path)
            
        except Exception as e:
            logger.error(f"Error generating PDF: {e}")
            raise
    
    def upload_to_s3(self, local_file_path: str, s3_key: Optional[str] = None) -> str:
        """
        Upload PDF to S3 with CacheControl and ContentDisposition headers.
        Also uploads a dated copy for update history tracking.

        Args:
            local_file_path: Path to the local PDF file
            s3_key: Optional S3 key. If None, uses filename with prefix

        Returns:
            S3 key of the main uploaded file
        """
        if not self.s3_util or not self.s3_bucket:
            logger.warning("S3 upload skipped: S3 bucket not configured")
            return ""

        try:
            # Generate S3 key if not provided
            if s3_key is None:
                filename = os.path.basename(local_file_path)
                s3_key = f"cms-provider-directory/{filename}"

            # Get current metadata with fresh dates
            current_metadata = self.config.get_document_metadata()

            # Prepare metadata
            metadata = {
                'environment': self.api_env,
                'upload_timestamp': datetime.now().isoformat(),
                'document_type': 'cms_provider_directory',
                'smid': current_metadata['smid']
            }

            # Upload main PDF with CacheControl and ContentDisposition
            logger.info(f"Uploading main PDF to S3: s3://{self.s3_bucket}/{s3_key}")
            self.s3_util.upload_file_with_metadata(
                local_file_path=local_file_path,
                bucket=self.s3_bucket,
                s3_key=s3_key,
                metadata=metadata,
                cache_control='max-age=86400, public',  # 24 hours
                content_disposition='inline'  # Display in browser
            )
            logger.info(f"Main PDF uploaded successfully to S3: {s3_key}")

            # Upload dated copy for update history using current date pattern
            dated_filename = current_metadata['copy_filename_pattern']
            dated_s3_key = f"cms-provider-directory/{dated_filename}"

            logger.info(f"Uploading dated copy to S3: s3://{self.s3_bucket}/{dated_s3_key}")
            self.s3_util.upload_file_with_metadata(
                local_file_path=local_file_path,
                bucket=self.s3_bucket,
                s3_key=dated_s3_key,
                metadata=metadata,
                cache_control='max-age=86400, public',  # 24 hours
                content_disposition='inline'  # Display in browser
            )
            logger.info(f"Dated copy uploaded successfully to S3: {dated_s3_key}")

            return s3_key
            
        except Exception as e:
            logger.error(f"Error uploading PDF to S3: {e}")
            raise
    
    def generate_and_upload(self, upload_to_s3: bool = True) -> Dict[str, str]:
        """
        Complete workflow: Fetch data, generate PDF, and optionally upload to S3

        Args:
            upload_to_s3: Whether to upload the PDF to S3

        Returns:
            Dictionary with local_path and s3_key (if uploaded)
        """
        try:
            logger.info("Starting CMS Provider Directory generation workflow")

            # Fetch all provider data
            provider_data = self.fetch_all_providers()

            # Generate PDF
            local_path = self.generate_pdf(provider_data)

            result = {
                "local_path": local_path,
                "s3_key": None
            }

            # Upload to S3 if requested
            if upload_to_s3 and self.s3_bucket:
                s3_key = self.upload_to_s3(local_path)
                result["s3_key"] = s3_key

                # Remove local file after successful upload
                try:
                    if os.path.exists(local_path):
                        os.remove(local_path)
                        logger.info(f"Local PDF file removed after successful S3 upload: {local_path}")
                except Exception as e:
                    logger.warning(f"Failed to remove local PDF file {local_path}: {e}")

            logger.info("CMS Provider Directory generation workflow completed successfully")

            return result

        except Exception as e:
            logger.error(f"Error in CMS Provider Directory generation workflow: {e}")
            raise

