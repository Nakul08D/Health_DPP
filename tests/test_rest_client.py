"""
Tests for REST client module.
"""

import pytest
from unittest.mock import Mock, patch
import requests

from app.utils.rest_client import RestClient


class TestRestClient:
    """Test cases for RestClient class."""
    
    def test_rest_client_initialization(self):
        """Test REST client initialization."""
        client = RestClient('http://test-api.com')
        assert client.base_url == 'http://test-api.com'
    
    @patch('app.utils.rest_client.requests.get')
    def test_fetch_data_success(self, mock_get):
        """Test successful data fetching."""
        mock_response = Mock()
        mock_response.json.return_value = {'data': 'test'}
        mock_response.raise_for_status = Mock()
        mock_get.return_value = mock_response
        
        client = RestClient('http://test-api.com')
        result = client.fetch_data('endpoint', params={'param1': 'value1'})
        
        assert result == {'data': 'test'}
        mock_get.assert_called_once_with(
            'http://test-api.com/endpoint',
            params={'param1': 'value1'}
        )
        mock_response.raise_for_status.assert_called_once()
    
    @patch('app.utils.rest_client.requests.get')
    def test_fetch_data_request_exception(self, mock_get):
        """Test fetch data with request exception."""
        mock_get.side_effect = requests.RequestException('Connection error')
        
        client = RestClient('http://test-api.com')
        
        with pytest.raises(requests.RequestException):
            client.fetch_data('endpoint')
    
    @patch('app.utils.rest_client.requests.post')
    def test_post_data_with_json(self, mock_post):
        """Test POST with JSON data."""
        mock_response = Mock()
        mock_response.json.return_value = {'success': True}
        mock_response.raise_for_status = Mock()
        mock_post.return_value = mock_response
        
        client = RestClient('http://test-api.com')
        result = client.post_data('endpoint', json_data={'key': 'value'})
        
        assert result == {'success': True}
        mock_post.assert_called_once_with(
            'http://test-api.com/endpoint',
            json={'key': 'value'}
        )
    
    @patch('app.utils.rest_client.requests.post')
    def test_post_data_with_form_data(self, mock_post):
        """Test POST with form data."""
        mock_response = Mock()
        mock_response.json.return_value = {'success': True}
        mock_response.raise_for_status = Mock()
        mock_post.return_value = mock_response
        
        client = RestClient('http://test-api.com')
        result = client.post_data('endpoint', data={'key': 'value'})
        
        assert result == {'success': True}
        mock_post.assert_called_once_with(
            'http://test-api.com/endpoint',
            data={'key': 'value'}
        )
    
    @patch('app.utils.rest_client.requests.put')
    def test_put_data_success(self, mock_put):
        """Test successful PUT request."""
        mock_response = Mock()
        mock_response.json.return_value = {'updated': True}
        mock_response.raise_for_status = Mock()
        mock_put.return_value = mock_response
        
        client = RestClient('http://test-api.com')
        result = client.put_data('endpoint', json_data={'key': 'value'})
        
        assert result == {'updated': True}
        mock_put.assert_called_once_with(
            'http://test-api.com/endpoint',
            json={'key': 'value'}
        )
    
    @patch('app.utils.rest_client.requests.delete')
    def test_delete_data_success(self, mock_delete):
        """Test successful DELETE request."""
        mock_response = Mock()
        mock_response.json.return_value = {'deleted': True}
        mock_response.raise_for_status = Mock()
        mock_delete.return_value = mock_response
        
        client = RestClient('http://test-api.com')
        result = client.delete_data('endpoint')
        
        assert result == {'deleted': True}
        mock_delete.assert_called_once_with('http://test-api.com/endpoint')
    
    @patch('app.utils.rest_client.requests.delete')
    def test_delete_data_request_exception(self, mock_delete):
        """Test delete data with request exception."""
        mock_delete.side_effect = requests.RequestException('Delete error')
        
        client = RestClient('http://test-api.com')
        
        with pytest.raises(requests.RequestException):
            client.delete_data('endpoint')
    
    def test_endpoint_formatting(self):
        """Test endpoint URL formatting."""
        client = RestClient('http://test-api.com')
        
        # Test with leading slash - the implementation correctly strips the leading slash
        with patch('app.utils.rest_client.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.json.return_value = {}
            mock_response.raise_for_status = Mock()
            mock_get.return_value = mock_response
            
            client.fetch_data('/endpoint')
            # The implementation strips leading slash, so it produces single slash
            mock_get.assert_called_once_with('http://test-api.com/endpoint', params=None)