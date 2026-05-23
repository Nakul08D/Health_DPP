"""
Enrollment API client for MEA exporter.
Provides methods to interact with enrollment data APIs.
"""

import os
from datetime import date
from typing import Dict, List, Optional, Any

from app.utils.rest_client import RestClient
from app.utils.logging_utils import get_logger
logger = get_logger(__name__)


class EnrollmentAPIClient:
    """Client for enrollment API operations."""
    
    def __init__(self, api_base_url: Optional[str] = None):
        """
        Initialize enrollment API client.
        
        Args:
            api_base_url: Base URL for the enrollment API. If None, uses environment variable.
        """
        if api_base_url is None:
            api_base_url = os.getenv('ENROLLMENT_API_BASE_URL', 'http://localhost:8000')
        
        self.rest_client = RestClient(api_base_url)
        logger.info(f"Enrollment API client initialized with base URL: {api_base_url}")
    
    def fetch_enrollments_for_export(self,
                                   from_date: Optional[date] = None,
                                   to_date: Optional[date] = None,
                                   enrollment_ids: Optional[List[int]] = None,
                                   contract_id: Optional[str] = None,
                                   force: bool = False,
                                   limit: Optional[int] = None,
                                   offset: Optional[int] = None) -> Dict[str, Any]:
        """
        Fetch enrollment records for export via API.
        
        Args:
            from_date: Start date filter
            to_date: End date filter
            enrollment_ids: Specific enrollment IDs
            contract_id: Filter by contract ID
            force: Include already exported records
            limit: Maximum records to return
            offset: Number of records to skip
            
        Returns:
            API response with enrollment data
        """
        params = {}
        
        if from_date:
            params['from_date'] = from_date.isoformat()
        if to_date:
            params['to_date'] = to_date.isoformat()
        if enrollment_ids:
            params['enrollment_ids'] = ','.join(map(str, enrollment_ids))
        if contract_id:
            params['contract_id'] = contract_id
        if force:
            params['force'] = 'true'
        if limit:
            params['limit'] = str(limit)
        if offset:
            params['offset'] = str(offset)
        
        logger.info(f"Fetching enrollments for export with params: {params}")
        return self.rest_client.fetch_data('api/enrollment/fetch', params=params)
    
    def update_export_status(self,
                           enrollment_ids: List[int],
                           status: str = 'exported',
                           filename: Optional[str] = None,
                           export_timestamp: Optional[str] = None) -> Dict[str, Any]:
        """
        Update export status for enrollments via API.
        
        Args:
            enrollment_ids: List of enrollment IDs
            status: Export status
            filename: Export filename
            export_timestamp: Export timestamp (ISO format)
            
        Returns:
            API response
        """
        data = {
            'enrollment_ids': enrollment_ids,
            'status': status
        }
        
        if filename:
            data['filename'] = filename
        if export_timestamp:
            data['export_timestamp'] = export_timestamp
        
        logger.info(f"Updating export status for {len(enrollment_ids)} enrollments to '{status}'")
        return self.rest_client.post_data('api/enrollment/update-export-status', json_data=data)
    
    def validate_enrollment_data(self, enrollment_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate enrollment data via API.
        
        Args:
            enrollment_data: Enrollment data to validate
            
        Returns:
            Validation response with errors if any
        """
        data = {'enrollment_data': enrollment_data}
        logger.info("Validating enrollment data via API")
        return self.rest_client.post_data('api/enrollment/validate', json_data=data)
    
    def get_enrollment_by_id(self, enrollment_id: int) -> Dict[str, Any]:
        """
        Get a single enrollment by ID via API.
        
        Args:
            enrollment_id: Enrollment ID
            
        Returns:
            Enrollment data
        """
        logger.info(f"Fetching enrollment {enrollment_id} via API")
        return self.rest_client.fetch_data(f'api/enrollment/{enrollment_id}')
    
    def get_export_statistics(self) -> Dict[str, Any]:
        """
        Get export statistics via API.
        
        Returns:
            Export statistics
        """
        logger.info("Fetching export statistics via API")
        return self.rest_client.fetch_data('api/enrollment/statistics')
    
    def reset_export_status(self, enrollment_ids: List[int]) -> Dict[str, Any]:
        """
        Reset export status for enrollments via API.
        
        Args:
            enrollment_ids: List of enrollment IDs to reset
            
        Returns:
            API response
        """
        logger.info(f"Resetting export status for {len(enrollment_ids)} enrollments via API")
        return self.rest_client.post_data('api/enrollment/reset-export-status', json_data=enrollment_ids)
