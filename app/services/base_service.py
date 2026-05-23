"""
Shared base service for accumulator exports.

Provides common pagination, SFTP, S3, and file generation logic shared by accumulator services.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Type

from app.utils.rest_client import RestClient
from app.utils.sftp_util import create_sftp_client_from_vendor_config, SFTPError
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.s3util import S3Utils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import API_ENV, ENV_S3_BUCKET, PROD_API_ENV
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class BaseService:
    """Base class for accumulator services."""

    api_path: str = ""
    vendor_name: str = ""
    s3_prefix: str = ""
    default_remote_directory: str = ""
    config_default_path: str = ""
    generator_class: Type

    def __init__(self, config_path: Optional[str] = None):
        if not self.generator_class:
            raise ValueError("generator_class must be defined in subclass")
        if not self.config_default_path:
            raise ValueError("config_default_path must be defined in subclass")
        if not self.api_path or not self.vendor_name or not self.s3_prefix:
            raise ValueError(
                "api_path, vendor_name, and s3_prefix must be defined in subclass"
            )

        self.config_path = config_path or self.config_default_path
        self.generator = self.generator_class(self.config_path)
        self.api_env = os.getenv(API_ENV, "production").lower()
        self.core_api_base_url = os.getenv("COREAPI_BASE_URL", "http://localhost:3000")
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.secrets_manager = SecretsManagerUtils()
        self.sftp_client = None
        self.s3_bucket = os.getenv(ENV_S3_BUCKET)

        logger.info(
            f"Initialized {self.__class__.__name__} (Environment: {self.api_env})"
        )

    def _build_api_params(self, params: Optional[Dict]) -> Dict:
        api_params = params if params is not None else {}
        if "limit" not in api_params:
            api_params["limit"] = 1000
        return api_params

    def _fetch_page(self, params: Dict, current_page: int) -> Optional[Dict]:
        params["page"] = current_page
        logger.info(f"Fetching page {current_page} with limit {params['limit']}")

        data = self.rest_client.fetch_data(self.api_path, params=params)

        if not isinstance(data, dict):
            logger.warning(f"Unexpected API response format on page {current_page}")
            return None

        return data

    def _should_continue_pagination(
        self, pagination_info: Dict, current_page: int
    ) -> bool:
        has_next = pagination_info.get("has_next", False)
        total_pages = pagination_info.get("total_pages", 1)
        return has_next and current_page < total_pages

    def fetch_accumulator_data(self, params: Optional[Dict] = None) -> List[Dict]:
        try:
            api_params = self._build_api_params(params)
            logger.info("Fetching accumulator data")

            all_accumulators: List[Dict] = []
            current_page = 1

            while True:
                data = self._fetch_page(api_params, current_page)
                if data is None:
                    break

                page_accumulators = data.get("data", [])
                if not page_accumulators:
                    logger.info(f"No accumulator data found on page {current_page}")
                    break

                all_accumulators.extend(page_accumulators)

                pagination_info = data.get("pagination", {})
                total_records = pagination_info.get("total", "unknown")
                logger.info(
                    f"Fetched {len(page_accumulators)} accumulators from page {current_page}. "
                    f"Total so far: {len(all_accumulators)}/{total_records}"
                )

                if not self._should_continue_pagination(pagination_info, current_page):
                    total_pages = pagination_info.get("total_pages", current_page)
                    logger.info(
                        f"Completed fetching all pages. Total pages: {total_pages}"
                    )
                    break

                current_page += 1

            logger.info(
                f"Successfully fetched {len(all_accumulators)} total accumulators across {current_page} page(s)"
            )
            return all_accumulators

        except Exception as e:
            logger.error(f"Error fetching accumulator data: {e}")
            return []

    def _initialize_sftp_client(self) -> None:
        try:
            vendor_config = get_vendor_sftp_config(self.vendor_name)
            if not vendor_config:
                raise SFTPError(f"{self.vendor_name} vendor configuration not found")

            secret_name = vendor_config["secret_name"]
            logger.info(f"Retrieving {self.vendor_name} SFTP secrets: {secret_name}")

            secrets_data = self.secrets_manager.get_secret(secret_name)
            if "error" in secrets_data:
                raise SFTPError(
                    f"Failed to retrieve {self.vendor_name} SFTP secrets: {secrets_data['error']}"
                )

            host = secrets_data.get(vendor_config["secret_keys"]["host"])
            username = secrets_data.get(vendor_config["secret_keys"]["username"])
            logger.info(
                f"{self.vendor_name} SFTP connection details - Host: {host}, Username: {username}"
            )

            self.sftp_client = create_sftp_client_from_vendor_config(
                vendor_config, secrets_data
            )
            logger.info(f"{self.vendor_name} SFTP client initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize {self.vendor_name} SFTP client: {e}")
            raise

    def _get_remote_directory(self) -> str:
        vendor_config = get_vendor_sftp_config(self.vendor_name)
        sftp_settings = vendor_config["sftp_settings"]

        if self.api_env in ["development", "local"]:
            return sftp_settings.get("remote_directory", self.default_remote_directory)

        return sftp_settings.get("remote_directory_prod", self.default_remote_directory)

    def upload_to_sftp(self, local_file_path: str, remote_filename: str) -> bool:
        try:
            if not self.sftp_client:
                self._initialize_sftp_client()

            remote_directory = self._get_remote_directory()
            remote_path = f"{remote_directory.rstrip('/')}/{remote_filename}"

            logger.info(f"Uploading file to SFTP: {local_file_path} -> {remote_path}")

            with self.sftp_client:
                success = self.sftp_client.upload_file(local_file_path, remote_path)

            if success:
                logger.info(
                    f"Successfully uploaded file to {self.vendor_name} SFTP: {remote_path}"
                )
                return True

            logger.error(f"{self.vendor_name} SFTP upload returned False")
            return False

        except Exception as e:
            logger.error(f"Error uploading file to {self.vendor_name} SFTP: {e}")
            return False

    def _generate_file_path(self, output_dir: str) -> Tuple[str, str]:
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        date_str = now.strftime("%Y%m%d")
        timestamp_str = now.strftime("%H%M%S")
        filename = self.generator.generate_filename(date_str, timestamp_str)
        local_file_path = f"{output_dir}/{filename}"
        return local_file_path, filename

    def _handle_upload_results(
        self, upload_results: List[Tuple[str, bool]], local_file_path: str
    ) -> bool:
        successful_uploads = [name for name, success in upload_results if success]
        failed_uploads = [name for name, success in upload_results if not success]

        if successful_uploads:
            logger.info(f"Successfully uploaded to: {', '.join(successful_uploads)}")
        if failed_uploads:
            logger.error(f"Failed to upload to: {', '.join(failed_uploads)}")

        overall_success = len(successful_uploads) > 0
        if overall_success:
            logger.info(f"{self.vendor_name} accumulator file processed successfully")
            Path(local_file_path).unlink()
            return True

        logger.error("All upload methods failed")
        return False

    def _perform_uploads(self, local_file_path: str, filename: str) -> bool:
        upload_results = []

        logger.info("Uploading file to S3")
        s3_success = self._upload_to_s3(local_file_path, filename)
        upload_results.append(("S3", s3_success))

        is_production = self.api_env == PROD_API_ENV
        if is_production:
            logger.info("Uploading file to SFTP")
            sftp_success = self.upload_to_sftp(local_file_path, filename)
            upload_results.append(("SFTP", sftp_success))
        else:
            logger.info(
                f"Skipping SFTP upload in '{self.api_env}' environment (production only)"
            )

        return self._handle_upload_results(upload_results, local_file_path)

    def _upload_to_s3(self, local_file_path: str, filename: str) -> bool:
        try:
            if not self.s3_bucket:
                logger.warning(
                    "S3_BUCKET environment variable not set, skipping S3 upload"
                )
                return False

            s3_key = f"{self.s3_prefix}/{filename}"

            logger.info(
                f"Uploading file to S3: {local_file_path} -> s3://{self.s3_bucket}/{s3_key}"
            )

            s3_util = S3Utils(bucket_name=self.s3_bucket)

            metadata = {
                "environment": self.api_env,
                "upload_timestamp": datetime.now().isoformat(),
                "vendor": self.vendor_name,
                "file_type": "accumulator",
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

    def process_accumulator_file(
        self, api_params: Optional[Dict] = None, output_dir: str = "temp"
    ) -> bool:
        try:
            local_file_path, filename = self._generate_file_path(output_dir)

            logger.info("Fetching accumulator data (no date filtering)")
            accumulators_data = self.fetch_accumulator_data(api_params)

            if not accumulators_data:
                logger.warning("No accumulator data received from API")
                return False

            logger.info(f"Generating text file: {local_file_path}")
            result = self.generator.generate_file(accumulators_data, local_file_path)

            if not result.get("success"):
                logger.error(f"Failed to generate file: {result.get('error')}")
                return False

            logger.info(f"File generated successfully: {result.get('filename')}")
            logger.info(
                f"Records processed: {result.get('records_processed')}/{result.get('total_input_records')}"
            )

            if self.api_env in ["local"]:
                logger.info(f"Local environment detected ({self.api_env})")
                logger.info(
                    f"Skipping SFTP upload - file saved locally: {local_file_path}"
                )
                logger.info(
                    f"{self.vendor_name} accumulator file generated successfully (local mode)"
                )
                return True

            return self._perform_uploads(local_file_path, filename)

        except Exception as e:
            logger.error(f"Error processing accumulator file: {e}")
            return False
