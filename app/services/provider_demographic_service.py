"""
Provider Demographic Service.

Fetches provider demographic data from Core API and generates output files.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.constants import API_ENV, ENV_S3_BUCKET, ZELIS_CONNECTURE_PROVIDER_GROUP_ID
from app.services.base_service import BaseService
from app.services.pagination_utils import fetch_all_pages
from app.utils.provider_demographic_generator import ProviderDemographicGenerator
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class ProviderDemographicService(BaseService):
    """Service for zelis/Connecture provider demographic export."""

    api_path = "/zelisconnecture-provider-data"
    vendor_name = "zelis_connecture"
    s3_prefix = "zelis/provider"
    default_remote_directory = "/zelis_Connecture/Provider"
    config_default_path = "app/config/provider_demographic_layout.json"
    generator_class = ProviderDemographicGenerator

    def __init__(self, config_path: Optional[str] = None):
        super().__init__(config_path=config_path)
        self.api_env = os.getenv(API_ENV, "production").lower()
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)

    def _initialize_params(self, group_id: str, params: Optional[Dict]) -> Dict:
        params = params or {}
        params.setdefault("limit", 10000)
        params["group_id"] = group_id
        return params

    def _fetch_page(self, params: Dict, current_page: int) -> Tuple[List[Dict], Dict]:
        params["page"] = current_page
        logger.info(f"Fetching page {current_page} with limit {params['limit']}")

        data = self.rest_client.fetch_data(self.api_path, params=params)
        if not isinstance(data, dict):
            logger.warning(f"Unexpected API response format on page {current_page}")
            return [], {}

        return data.get("data", []), data.get("pagination", {})

    def fetch_provider_data(self, group_id: str = ZELIS_CONNECTURE_PROVIDER_GROUP_ID, params: Optional[Dict] = None) -> List[Dict]:
        try:
            params = self._initialize_params(group_id, params)

            logger.info(f"Starting to fetch provider data for group_id: {group_id}")

            api_data, current_page = fetch_all_pages(self._fetch_page, logger, params, max_pages=1000)

            logger.info(
                f"Completed fetching provider data. Total rows retrieved: {len(api_data)} "
                f"from {current_page} pages"
            )
            return api_data

        except Exception as e:
            logger.error(f"Error fetching provider demographic data: {e}")
            return []

    def _generate_file_path(self, output_dir: str) -> Tuple[str, str]:
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        date_str = datetime.now().strftime("%Y%m%d")
        filename = self.generator.generate_filename(date_str=date_str)
        local_file_path = f"{output_dir}/{filename}"
        return local_file_path, filename

    def _upload_to_s3(self, local_file_path: str, filename: str) -> bool:
        try:
            if not self.s3_bucket:
                logger.warning("S3_BUCKET environment variable not set, skipping S3 upload")
                return False

            s3_key = f"{self.s3_prefix}/{filename}"
            logger.info(f"Uploading file to S3: {local_file_path} -> s3://{self.s3_bucket}/{s3_key}")

            from app.utils.s3util import S3Utils

            s3_util = S3Utils(bucket_name=self.s3_bucket)
            metadata = {
                "environment": self.api_env,
                "upload_timestamp": datetime.now().isoformat(),
                "vendor": "zelis_connecture",
                "file_type": "eligibility",
            }

            s3_url = s3_util.upload_file_with_metadata(
                local_file_path=local_file_path,
                bucket=self.s3_bucket,
                s3_key=s3_key,
                metadata=metadata,
            )

            logger.info(f"Successfully uploaded file to S3: {s3_url}")
            return True

        except Exception as e:
            logger.error(f"Error uploading file to S3: {e}")
            return False

    def process_provider_demographic_file(
        self,
        group_id: str = ZELIS_CONNECTURE_PROVIDER_GROUP_ID,
        api_params: Optional[Dict] = None,
        output_dir: str = "temp",
    ) -> bool:
        try:
            local_file_path, filename = self._generate_file_path(output_dir)

            logger.info(f"Fetching provider demographic data for group_id: {group_id}")
            provider_data = self.fetch_provider_data(group_id, api_params)

            if not provider_data:
                logger.warning("No provider demographic data received from API")
                return False

            result = self.generator.generate_file(provider_data, local_file_path)
            if not result.get("success"):
                logger.error(f"File generation failed: {result.get('error')}")
                return False

            logger.info(f"Provider demographic file generated at: {local_file_path}")

            if self.api_env in ["local"]:
                logger.info(f"Local environment detected ({self.api_env})")
                logger.info(f"Skipping SFTP upload - file saved locally: {local_file_path}")
                logger.info("Provider demographic file generated successfully (local mode)")
                return True

            return self._perform_uploads(local_file_path, filename)

        except Exception as e:
            logger.error(f"Error processing provider demographic file: {e}")
            return False

