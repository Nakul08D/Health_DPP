"""
Tests for enrollment API client module.
"""

import pytest
from unittest.mock import Mock, patch
from datetime import date
import requests

from app.utils.enrollment_api_client import EnrollmentAPIClient


class TestEnrollmentAPIClient:
    """Test cases for EnrollmentAPIClient class."""
    
    def test_initialization_with_default_url(self):
        """Test client initialization with default URL from environment."""
        with patch.dict('os.environ', {'ENROLLMENT_API_BASE_URL': 'http://custom-api.com'}):
            client = EnrollmentAPIClient()
            assert client.rest_client.base_url == 'http://custom-api.com'
    
    def test_initialization_with_custom_url(self):
        """Test client initialization with custom URL."""
        client = EnrollmentAPIClient('http://test-api.com')
        assert client.rest_client.base_url == 'http://test-api.com'
    
    def test_initialization_with_fallback_url(self):
        """Test client initialization with fallback URL when env var not set."""
        with patch.dict('os.environ', {}, clear=True):
            client = EnrollmentAPIClient()
            assert client.rest_client.base_url == 'http://localhost:8000'
    
    @patch('app.utils.enrollment_api_client.RestClient')
    def test_fetch_enrollments_for_export_with_all_params(self, mock_rest_client):
        """Test fetching enrollments with all parameters."""
        mock_client_instance = Mock()
        mock_client_instance.fetch_data.return_value = {'enrollments': [{'id': 1}]}
        mock_rest_client.return_value = mock_client_instance
        
        client = EnrollmentAPIClient('http://test-api.com')
        
        result = client.fetch_enrollments_for_export(
            from_date=date(2024, 1, 1),
            to_date=date(2024, 1, 31),
            enrollment_ids=[1, 2, 3],
            contract_id='H8879',
            force=True,
            limit=100,
            offset=50
        )
        
        expected_params = {
            'from_date': '2024-01-01',
            'to_date': '2024-01-31',
            'enrollment_ids': '1,2,3',
            'contract_id': 'H8879',
            'force': 'true',
            'limit': '100',
            'offset': '50'
        }
        
        mock_client_instance.fetch_data.assert_called_once_with('api/enrollment/fetch', params=expected_params)
        assert result == {'enrollments': [{'id': 1}]}
    
    @patch('app.utils.enrollment_api_client.RestClient')
    def test_fetch_enrollments_for_export_with_minimal_params(self, mock_rest_client):
        """Test fetching enrollments with minimal parameters."""
        mock_client_instance = Mock()
        mock_client_instance.fetch_data.return_value = {'enrollments': []}
        mock_rest_client.return_value = mock_client_instance
        
        client = EnrollmentAPIClient('http://test-api.com')
        
        result = client.fetch_enrollments_for_export()
        
        mock_client_instance.fetch_data.assert_called_once_with('api/enrollment/fetch', params={})
        assert result == {'enrollments': []}
    
    @patch('app.utils.enrollment_api_client.RestClient')
    def test_update_export_status_with_all_params(self, mock_rest_client):
        """Test updating export status with all parameters."""
        mock_client_instance = Mock()
        mock_client_instance.post_data.return_value = {'success': True, 'updated_count': 5}
        mock_rest_client.return_value = mock_client_instance
        
        client = EnrollmentAPIClient('http://test-api.com')
        
        result = client.update_export_status(
            enrollment_ids=[1, 2, 3, 4, 5],
            status='exported',
            filename='test_file.dat',
            export_timestamp='2024-01-01T10:00:00'
        )
        
        expected_data = {
            'enrollment_ids': [1, 2, 3, 4, 5],
            'status': 'exported',
            'filename': 'test_file.dat',
            'export_timestamp': '2024-01-01T10:00:00'
        }
        
        mock_client_instance.post_data.assert_called_once_with('api/enrollment/update-export-status', json_data=expected_data)
        assert result == {'success': True, 'updated_count': 5}
    
    @patch('app.utils.enrollment_api_client.RestClient')
    def test_update_export_status_minimal_params(self, mock_rest_client):
        """Test updating export status with minimal parameters."""
        mock_client_instance = Mock()
        mock_client_instance.post_data.return_value = {'success': True}
        mock_rest_client.return_value = mock_client_instance
        
        client = EnrollmentAPIClient('http://test-api.com')
        
        result = client.update_export_status([1, 2, 3])
        
        expected_data = {
            'enrollment_ids': [1, 2, 3],
            'status': 'exported'
        }
        
        mock_client_instance.post_data.assert_called_once_with('api/enrollment/update-export-status', json_data=expected_data)
        assert result == {'success': True}
    
    @patch('app.utils.enrollment_api_client.RestClient')
    def test_validate_enrollment_data(self, mock_rest_client):
        """Test validating enrollment data."""
        mock_client_instance = Mock()
        mock_client_instance.post_data.return_value = {'errors': []}
        mock_rest_client.return_value = mock_client_instance
        
        client = EnrollmentAPIClient('http://test-api.com')
        enrollment_data = {'id': 1, 'name': 'John Doe'}
        
        result = client.validate_enrollment_data(enrollment_data)
        
        expected_data = {'enrollment_data': enrollment_data}
        mock_client_instance.post_data.assert_called_once_with('api/enrollment/validate', json_data=expected_data)
        assert result == {'errors': []}
    
    @patch('app.utils.enrollment_api_client.RestClient')
    def test_get_enrollment_by_id(self, mock_rest_client):
        """Test getting enrollment by ID."""
        mock_client_instance = Mock()
        mock_client_instance.fetch_data.return_value = {'id': 123, 'name': 'John Doe'}
        mock_rest_client.return_value = mock_client_instance
        
        client = EnrollmentAPIClient('http://test-api.com')
        
        result = client.get_enrollment_by_id(123)
        
        mock_client_instance.fetch_data.assert_called_once_with('api/enrollment/123')
        assert result == {'id': 123, 'name': 'John Doe'}
    
    @patch('app.utils.enrollment_api_client.RestClient')
    def test_get_export_statistics(self, mock_rest_client):
        """Test getting export statistics."""
        mock_client_instance = Mock()
        mock_client_instance.fetch_data.return_value = {'total': 100, 'exported': 50}
        mock_rest_client.return_value = mock_client_instance
        
        client = EnrollmentAPIClient('http://test-api.com')
        
        result = client.get_export_statistics()
        
        mock_client_instance.fetch_data.assert_called_once_with('api/enrollment/statistics')
        assert result == {'total': 100, 'exported': 50}
    
    @patch('app.utils.enrollment_api_client.RestClient')
    def test_reset_export_status(self, mock_rest_client):
        """Test resetting export status."""
        mock_client_instance = Mock()
        mock_client_instance.post_data.return_value = {'updated_count': 3}
        mock_rest_client.return_value = mock_client_instance
        
        client = EnrollmentAPIClient('http://test-api.com')
        
        result = client.reset_export_status([1, 2, 3])
        
        mock_client_instance.post_data.assert_called_once_with('api/enrollment/reset-export-status', json_data=[1, 2, 3])
        assert result == {'updated_count': 3}
    
    @patch('app.utils.enrollment_api_client.RestClient')
    def test_api_error_handling(self, mock_rest_client):
        """Test API error handling."""
        mock_client_instance = Mock()
        mock_client_instance.fetch_data.side_effect = requests.RequestException('API Error')
        mock_rest_client.return_value = mock_client_instance
        
        client = EnrollmentAPIClient('http://test-api.com')
        
        with pytest.raises(requests.RequestException):
            client.fetch_enrollments_for_export()
