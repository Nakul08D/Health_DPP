"""
Core API Client for CMS Provider Directory
Fetches provider data from Core API endpoints with pagination support
"""

import os
import logging
from typing import List, Dict, Optional
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
    after_log
)
import requests
from app.utils.rest_client import RestClient
from app.utils.logging_utils import setup_logging

logger = setup_logging()


class CoreAPIClient:
    """Client for fetching provider data from Core API with automatic pagination"""

    def __init__(self, base_url: Optional[str] = None):
        """
        Initialize Core API client

        Args:
            base_url: Base URL for Core API. If None, uses environment variable.
        """
        if base_url is None:
            base_url = os.getenv('COREAPI_BASE_URL', 'http://localhost:3000')

        self.rest_client = RestClient(base_url=base_url)
        self.base_url = base_url
        logger.info(f"Core API client initialized with base URL: {base_url}")

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((requests.RequestException, ConnectionError, TimeoutError)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        after=after_log(logger, logging.INFO)
    )
    def _fetch_with_retry(self, endpoint: str, params: dict) -> dict:
        """
        Fetch data from Core API with retry logic.

        Retries: 3 attempts with exponential backoff (2s, 4s, 8s)

        Args:
            endpoint: API endpoint to call
            params: Query parameters

        Returns:
            API response data

        Raises:
            Exception: After all retry attempts are exhausted
        """
        try:
            return self.rest_client.fetch_data(endpoint, params=params)
        except Exception as e:
            logger.error(f"Error fetching data from {endpoint}: {e}")
            raise  # Let tenacity handle the retry

    def _parse_response(self, response, current_page: int):
        """
        Parse API response and extract data and pagination info.

        Args:
            response: API response
            current_page: Current page number

        Returns:
            Tuple of (page_records, pagination_info) or None if list response
        """
        if isinstance(response, dict):
            page_records = response.get('data', [])
            pagination_info = response.get('pagination', {})
            return page_records, pagination_info
        elif isinstance(response, list):
            logger.info(f"API returned list format (no pagination) with {len(response)} records")
            return None, response
        else:
            logger.warning(f"Unexpected API response format on page {current_page}")
            return [], {}

    def _log_page_progress(self, category_name: str, current_page: int,
                          page_records: List, all_records: List, pagination_info: dict):
        """
        Log progress for current page fetch.

        Args:
            category_name: Category name for logging
            current_page: Current page number
            page_records: Records from current page
            all_records: All records fetched so far
            pagination_info: Pagination metadata
        """
        total_records = pagination_info.get('total_records', 'unknown')
        returned_records = pagination_info.get('returned_records', len(page_records))
        logger.info(f"Fetched {returned_records} {category_name} from page {current_page}. "
                   f"Total so far: {len(all_records)}/{total_records}")

    def _update_total_pages(self, total_pages: Optional[int], pagination_info: dict) -> int:
        """
        Update total pages count on first iteration.

        Args:
            total_pages: Current total pages value
            pagination_info: Pagination metadata

        Returns:
            Updated total pages count
        """
        if total_pages is None:
            total_pages = pagination_info.get('total_pages', 1)
            if total_pages > 1:
                logger.info(f"Total pages to process: {total_pages}")
        return total_pages

    def _should_stop_pagination(self, pagination_info: dict, current_page: int,
                               total_pages: int, page_records: List, params: dict) -> bool:
        """
        Determine if pagination should stop.

        Args:
            pagination_info: Pagination metadata
            current_page: Current page number
            total_pages: Total pages count
            page_records: Records from current page
            params: Request parameters

        Returns:
            True if pagination should stop, False otherwise
        """
        # Check has_next flag
        has_next = pagination_info.get('has_next', False)
        if not has_next:
            logger.info("No more pages available (has_next=False)")
            return True

        # Check if reached last page
        if current_page >= total_pages:
            logger.info(f"Reached last page ({current_page}/{total_pages})")
            return True

        # Check if current page has fewer records than limit
        page_limit = pagination_info.get('limit', params.get('limit', 1000))
        if len(page_records) < page_limit:
            logger.info(f"Page {current_page} has {len(page_records)} records "
                       f"(less than limit {page_limit}), indicating last page")
            return True

        # Safety check to prevent infinite loops
        if current_page >= 1000:
            logger.warning("Reached safety limit of 1000 pages, stopping pagination")
            return True

        return False

    def _fetch_with_pagination(self, endpoint: str, category_name: str) -> List[Dict]:
        """
        Generic method to fetch data with pagination support

        Core API Pagination Response Format:
        {
            "data": [...],
            "pagination": {
                "total_records": 1539,
                "returned_records": 1000,
                "page_size": 1000,
                "current_page": 1,
                "total_pages": 2,
                "offset": 0,
                "limit": 1000,
                "has_next": true,
                "has_previous": false
            }
        }

        Args:
            endpoint: API endpoint to call
            category_name: Name of the category for logging

        Returns:
            List of all records across all pages
        """
        try:
            all_records = []
            current_page = 1
            total_pages = None

            params = {
                'page': current_page,
                'limit': 1000  # Use 1000 to match Core API page size
            }

            logger.info(f"Starting to fetch {category_name} from Core API")

            while True:
                params['page'] = current_page
                logger.info(f"Fetching {category_name} - page {current_page} with limit {params['limit']}")

                response = self._fetch_with_retry(endpoint, params)

                # Parse response
                page_records, pagination_info = self._parse_response(response, current_page)

                # Handle list response (no pagination)
                if page_records is None:
                    return pagination_info

                # Check if we got any records
                if not page_records:
                    logger.info(f"No {category_name} found on page {current_page}")
                    break

                # Add records from current page
                all_records.extend(page_records)

                # Log progress
                self._log_page_progress(category_name, current_page, page_records, all_records, pagination_info)

                # Update total pages on first iteration
                total_pages = self._update_total_pages(total_pages, pagination_info)

                # Check if should stop pagination
                if self._should_stop_pagination(pagination_info, current_page, total_pages, page_records, params):
                    break

                # Move to next page
                current_page += 1

            logger.info(f"Completed fetching {category_name}. Total records retrieved: {len(all_records)} "
                       f"from {current_page} pages")

            return all_records

        except Exception as e:
            logger.error(f"Error fetching {category_name}: {e}")
            raise
    
    def fetch_primary_care_providers(self) -> List[Dict]:
        """
        Fetch all primary care providers from Core API with pagination

        Returns:
            List of all primary care provider dictionaries
        """
        return self._fetch_with_pagination(
            endpoint="/cms-directory-pdf/primary-care",
            category_name="primary care providers"
        )

    def fetch_specialists(self) -> List[Dict]:
        """
        Fetch all specialists from Core API with pagination

        Returns:
            List of all specialist provider dictionaries
        """
        return self._fetch_with_pagination(
            endpoint="/cms-directory-pdf/specialists",
            category_name="specialists"
        )

    def fetch_hospitals(self) -> List[Dict]:
        """
        Fetch all hospitals from Core API with pagination

        Returns:
            List of all hospital dictionaries
        """
        return self._fetch_with_pagination(
            endpoint="/cms-directory-pdf/hospitals",
            category_name="hospitals"
        )

    def fetch_skilled_nursing_facilities(self) -> List[Dict]:
        """
        Fetch all skilled nursing facilities from Core API with pagination

        Returns:
            List of all skilled nursing facility dictionaries
        """
        return self._fetch_with_pagination(
            endpoint="/cms-directory-pdf/skilled-nursing-facilities",
            category_name="skilled nursing facilities"
        )

    def fetch_mental_health_providers(self) -> List[Dict]:
        """
        Fetch all mental health providers from Core API with pagination

        Returns:
            List of all mental health provider dictionaries
        """
        return self._fetch_with_pagination(
            endpoint="/cms-directory-pdf/mental-health",
            category_name="mental health providers"
        )

