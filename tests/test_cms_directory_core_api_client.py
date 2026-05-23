"""
Comprehensive test suite for CMS Directory Core API Client.
Tests API client functionality, pagination, retry logic, and error handling.
"""

import pytest
import os
from unittest.mock import Mock, patch, MagicMock
from requests.exceptions import RequestException, HTTPError, ConnectionError, Timeout
import tenacity

from app.services.cms_directory.core_api_client import CoreAPIClient
from app.utils.logging_utils import setup_logging

logger = setup_logging()


class TestCoreAPIClient:
    """Test suite for CoreAPIClient class."""

    @pytest.fixture
    def mock_rest_client(self):
        """Mock REST client for testing."""
        mock_client = Mock()
        return mock_client

    @pytest.fixture
    def api_client(self, mock_rest_client):
        """Create API client instance with mocked REST client."""
        with patch('app.services.cms_directory.core_api_client.RestClient', return_value=mock_rest_client):
            client = CoreAPIClient(base_url='http://test-api.com')
            client.rest_client = mock_rest_client
            return client

    @pytest.fixture
    def sample_api_response(self):
        """Sample API response for testing."""
        return {
            'data': [
                {
                    'id': 1,
                    'first_name': 'John',
                    'last_name': 'Doe',
                    'specialty': 'Family Medicine',
                    'org_name': 'Test Medical Center',
                    'org_address': '123 Main St',
                    'org_city': 'Jackson',
                    'org_state': 'MS',
                    'org_county': 'Hinds',
                    'org_zipcode': '39201',
                    'phone_number': '601-555-0123',
                    'accepting_patients': True,
                    'network_tier': 'Tier 1'
                },
                {
                    'id': 2,
                    'first_name': 'Jane',
                    'last_name': 'Smith',
                    'specialty': 'Cardiology',
                    'org_name': 'Heart Specialists',
                    'org_address': '456 Oak Ave',
                    'org_city': 'Biloxi',
                    'org_state': 'MS',
                    'org_county': 'Harrison',
                    'org_zipcode': '39530',
                    'phone_number': '228-555-0456',
                    'accepting_patients': False,
                    'network_tier': 'Tier 2'
                }
            ],
            'pagination': {
                'page': 1,
                'per_page': 100,
                'total': 2,
                'total_pages': 1
            }
        }

    @pytest.fixture
    def paginated_response_page1(self):
        """First page of paginated response."""
        return {
            'data': [{'id': i, 'name': f'Provider {i}'} for i in range(1, 101)],
            'pagination': {
                'page': 1,
                'per_page': 100,
                'total': 250,
                'total_pages': 3
            }
        }

    @pytest.fixture
    def paginated_response_page2(self):
        """Second page of paginated response."""
        return {
            'data': [{'id': i, 'name': f'Provider {i}'} for i in range(101, 201)],
            'pagination': {
                'page': 2,
                'per_page': 100,
                'total': 250,
                'total_pages': 3
            }
        }

    @pytest.fixture
    def paginated_response_page3(self):
        """Third page of paginated response."""
        return {
            'data': [{'id': i, 'name': f'Provider {i}'} for i in range(201, 251)],
            'pagination': {
                'page': 3,
                'per_page': 100,
                'total': 250,
                'total_pages': 3
            }
        }

    def test_client_initialization_default_url(self):
        """Test client initialization with default URL."""
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'http://env-api.com'}):
            with patch('app.services.cms_directory.core_api_client.RestClient') as mock_rest_client_class:
                client = CoreAPIClient()
                assert client.base_url == 'http://env-api.com'
                mock_rest_client_class.assert_called_once_with(base_url='http://env-api.com')

    def test_client_initialization_custom_url(self):
        """Test client initialization with custom URL."""
        with patch('app.services.cms_directory.core_api_client.RestClient') as mock_rest_client_class:
            client = CoreAPIClient(base_url='http://custom-api.com')
            assert client.base_url == 'http://custom-api.com'
            mock_rest_client_class.assert_called_once_with(base_url='http://custom-api.com')

    def test_client_initialization_fallback_url(self):
        """Test client initialization with fallback URL when env var not set."""
        with patch.dict(os.environ, {}, clear=True):
            with patch('app.services.cms_directory.core_api_client.RestClient') as mock_rest_client_class:
                client = CoreAPIClient()
                assert client.base_url == 'http://localhost:3000'
                mock_rest_client_class.assert_called_once_with(base_url='http://localhost:3000')

    def test_fetch_with_retry_success(self, api_client, sample_api_response):
        """Test successful API fetch with retry logic."""
        api_client.rest_client.fetch_data.return_value = sample_api_response
        
        result = api_client._fetch_with_retry('/test-endpoint', {'param': 'value'})
        
        assert result == sample_api_response
        api_client.rest_client.fetch_data.assert_called_once_with('/test-endpoint', params={'param': 'value'})

    def test_fetch_with_retry_failure(self, api_client):
        """Test API fetch failure with retry logic."""
        api_client.rest_client.fetch_data.side_effect = RequestException('Connection failed')

        with pytest.raises(tenacity.RetryError):
            api_client._fetch_with_retry('/test-endpoint', {})

    def test_fetch_with_pagination_basic_functionality(self, api_client):
        """Test basic pagination functionality."""
        # Mock a simple single-page response
        mock_response = {
            'data': [{'id': 1, 'name': 'Provider 1'}],
            'pagination': {'page': 1, 'total_pages': 1, 'has_next': False}
        }
        api_client.rest_client.fetch_data.return_value = mock_response

        result = api_client._fetch_with_pagination('/test-endpoint', 'test providers')

        assert len(result) == 1
        assert result[0]['id'] == 1
        api_client.rest_client.fetch_data.assert_called_once_with(
            '/test-endpoint',
            params={'page': 1, 'limit': 1000}
        )

    def test_fetch_with_pagination_single_page(self, api_client, sample_api_response):
        """Test pagination with single page response."""
        api_client.rest_client.fetch_data.return_value = sample_api_response

        result = api_client._fetch_with_pagination('/test-endpoint', 'test providers')

        assert len(result) == 2
        assert result[0]['id'] == 1
        assert result[1]['id'] == 2
        api_client.rest_client.fetch_data.assert_called_once()

    def test_fetch_with_pagination_multiple_pages(self, api_client):
        """Test pagination with multiple pages."""
        # Create responses with full pages (1000 records each to match limit)
        page1_response = {
            'data': [{'id': i, 'name': f'Provider {i}'} for i in range(1, 1001)],
            'pagination': {
                'page': 1,
                'per_page': 1000,
                'total': 2500,
                'total_pages': 3,
                'has_next': True,
                'limit': 1000
            }
        }

        page2_response = {
            'data': [{'id': i, 'name': f'Provider {i}'} for i in range(1001, 2001)],
            'pagination': {
                'page': 2,
                'per_page': 1000,
                'total': 2500,
                'total_pages': 3,
                'has_next': True,
                'limit': 1000
            }
        }

        page3_response = {
            'data': [{'id': i, 'name': f'Provider {i}'} for i in range(2001, 2501)],
            'pagination': {
                'page': 3,
                'per_page': 500,
                'total': 2500,
                'total_pages': 3,
                'has_next': False,
                'limit': 1000
            }
        }

        api_client.rest_client.fetch_data.side_effect = [
            page1_response,
            page2_response,
            page3_response
        ]

        result = api_client._fetch_with_pagination('/test-endpoint', 'test providers')

        assert len(result) == 2500  # Total records across all pages
        assert result[0]['id'] == 1
        assert result[999]['id'] == 1000
        assert result[1000]['id'] == 1001
        assert result[1999]['id'] == 2000
        assert result[2000]['id'] == 2001
        assert result[2499]['id'] == 2500
        assert api_client.rest_client.fetch_data.call_count == 3

    def test_fetch_with_pagination_empty_response(self, api_client):
        """Test pagination with empty response."""
        empty_response = {
            'data': [],
            'pagination': {'page': 1, 'per_page': 100, 'total': 0, 'total_pages': 0}
        }
        api_client.rest_client.fetch_data.return_value = empty_response

        result = api_client._fetch_with_pagination('/test-endpoint', 'test providers')

        assert result == []
        api_client.rest_client.fetch_data.assert_called_once()

    def test_fetch_with_pagination_error_handling(self, api_client):
        """Test pagination error handling."""
        api_client.rest_client.fetch_data.side_effect = RequestException('API Error')

        with pytest.raises(tenacity.RetryError):
            api_client._fetch_with_pagination('/test-endpoint', 'test providers')

    def test_fetch_primary_care_providers(self, api_client, sample_api_response):
        """Test fetching primary care providers."""
        api_client.rest_client.fetch_data.return_value = sample_api_response

        result = api_client.fetch_primary_care_providers()

        assert len(result) == 2
        api_client.rest_client.fetch_data.assert_called_once_with(
            '/cms-directory-pdf/primary-care',
            params={'page': 1, 'limit': 1000}
        )

    def test_fetch_specialists(self, api_client, sample_api_response):
        """Test fetching specialists."""
        api_client.rest_client.fetch_data.return_value = sample_api_response

        result = api_client.fetch_specialists()

        assert len(result) == 2
        api_client.rest_client.fetch_data.assert_called_once_with(
            '/cms-directory-pdf/specialists',
            params={'page': 1, 'limit': 1000}
        )

    def test_fetch_hospitals(self, api_client, sample_api_response):
        """Test fetching hospitals."""
        api_client.rest_client.fetch_data.return_value = sample_api_response

        result = api_client.fetch_hospitals()

        assert len(result) == 2
        api_client.rest_client.fetch_data.assert_called_once_with(
            '/cms-directory-pdf/hospitals',
            params={'page': 1, 'limit': 1000}
        )

    def test_fetch_skilled_nursing_facilities(self, api_client, sample_api_response):
        """Test fetching skilled nursing facilities."""
        api_client.rest_client.fetch_data.return_value = sample_api_response

        result = api_client.fetch_skilled_nursing_facilities()

        assert len(result) == 2
        api_client.rest_client.fetch_data.assert_called_once_with(
            '/cms-directory-pdf/skilled-nursing-facilities',
            params={'page': 1, 'limit': 1000}
        )

    def test_fetch_mental_health_providers(self, api_client, sample_api_response):
        """Test fetching mental health providers."""
        api_client.rest_client.fetch_data.return_value = sample_api_response

        result = api_client.fetch_mental_health_providers()

        assert len(result) == 2
        api_client.rest_client.fetch_data.assert_called_once_with(
            '/cms-directory-pdf/mental-health',
            params={'page': 1, 'limit': 1000}
        )

    def test_pagination_with_missing_data_key(self, api_client):
        """Test pagination handling when data key is missing."""
        invalid_response = {'pagination': {'page': 1, 'total_pages': 1}}
        api_client.rest_client.fetch_data.return_value = invalid_response

        result = api_client._fetch_with_pagination('/test-endpoint', 'test providers')

        assert result == []

    def test_pagination_with_missing_pagination_key(self, api_client):
        """Test pagination handling when pagination key is missing."""
        invalid_response = {'data': [{'id': 1}]}
        api_client.rest_client.fetch_data.return_value = invalid_response

        result = api_client._fetch_with_pagination('/test-endpoint', 'test providers')

        assert len(result) == 1
        assert result[0]['id'] == 1

    def test_parse_response_dict_format(self, api_client):
        """Test parsing response in dictionary format."""
        response = {
            'data': [{'id': 1, 'name': 'Provider 1'}],
            'pagination': {'page': 1, 'total_pages': 1}
        }

        page_records, pagination_info = api_client._parse_response(response, 1)

        assert len(page_records) == 1
        assert page_records[0]['id'] == 1
        assert pagination_info['page'] == 1

    @patch('app.services.cms_directory.core_api_client.logger')
    def test_logging_during_pagination(self, mock_logger, api_client, sample_api_response):
        """Test that appropriate logging occurs during pagination."""
        api_client.rest_client.fetch_data.return_value = sample_api_response

        api_client._fetch_with_pagination('/test-endpoint', 'test providers')

        # Should log fetching and completion messages
        assert mock_logger.info.call_count >= 2
