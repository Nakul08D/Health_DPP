"""
Integration test suite for CMS Directory Provider system.
Tests end-to-end workflows and component integration.
"""

import pytest
import os
import tempfile
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

from app.services.cms_directory_service import CMSDirectoryService
from app.services.cms_directory.core_api_client import CoreAPIClient
from app.services.cms_directory.pdf_generator import ProviderDirectoryPDF
from app.utils.logging_utils import setup_logging

logger = setup_logging()


@pytest.mark.integration
class TestCMSDirectoryIntegration:
    """Integration test suite for CMS Directory system."""

    @pytest.fixture
    def temp_output_dir(self):
        """Create temporary output directory for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def mock_provider_data(self):
        """Comprehensive mock provider data for integration testing."""
        return {
            'primary_care': [
                {
                    'id': 1,
                    'first_name': 'John',
                    'last_name': 'Doe',
                    'middle_name': 'M',
                    'suffix': 'MD',
                    'specialty': 'Family Medicine',
                    'org_name': 'Jackson Family Medical Center',
                    'org_address': '123 Main Street',
                    'org_address2': 'Suite 100',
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
                    'first_name': 'Sarah',
                    'last_name': 'Johnson',
                    'specialty': 'Internal Medicine',
                    'org_name': 'Biloxi Internal Medicine',
                    'org_address': '456 Beach Boulevard',
                    'org_city': 'Biloxi',
                    'org_state': 'MS',
                    'org_county': 'Harrison',
                    'org_zipcode': '39530',
                    'phone_number': '228-555-0456',
                    'accepting_patients': False,
                    'network_tier': 'Tier 2'
                }
            ],
            'specialists': [
                {
                    'id': 3,
                    'first_name': 'Michael',
                    'last_name': 'Smith',
                    'specialty': 'Cardiology',
                    'org_name': 'Mississippi Heart Institute',
                    'org_address': '789 Medical Drive',
                    'org_city': 'Jackson',
                    'org_state': 'MS',
                    'org_county': 'Hinds',
                    'org_zipcode': '39202',
                    'phone_number': '601-555-0789',
                    'accepting_patients': True,
                    'network_tier': 'Tier 1'
                }
            ],
            'hospitals': [
                {
                    'id': 4,
                    'org_name': 'University of Mississippi Medical Center',
                    'org_address': '2500 North State Street',
                    'org_city': 'Jackson',
                    'org_state': 'MS',
                    'org_county': 'Hinds',
                    'org_zipcode': '39216',
                    'phone_number': '601-984-1000',
                    'accepting_patients': True,
                    'network_tier': 'Tier 1'
                }
            ],
            'skilled_nursing_facilities': [
                {
                    'id': 5,
                    'org_name': 'Golden Years Skilled Nursing',
                    'org_address': '100 Care Lane',
                    'org_city': 'Hattiesburg',
                    'org_state': 'MS',
                    'org_county': 'Forrest',
                    'org_zipcode': '39401',
                    'phone_number': '601-555-1000',
                    'accepting_patients': True,
                    'network_tier': 'Tier 1'
                }
            ],
            'mental_health_providers': [
                {
                    'id': 6,
                    'first_name': 'Lisa',
                    'last_name': 'Williams',
                    'specialty': 'Psychiatry',
                    'org_name': 'Mississippi Mental Health Services',
                    'org_address': '200 Wellness Way',
                    'org_city': 'Meridian',
                    'org_state': 'MS',
                    'org_county': 'Lauderdale',
                    'org_zipcode': '39301',
                    'phone_number': '601-555-2000',
                    'accepting_patients': True,
                    'network_tier': 'Tier 1'
                }
            ]
        }

    @patch('app.services.cms_directory.core_api_client.RestClient')
    def test_core_api_client_integration(self, mock_rest_client_class, mock_provider_data):
        """Test Core API Client integration with mocked REST client."""
        # Setup mock REST client
        mock_rest_client = Mock()
        mock_rest_client_class.return_value = mock_rest_client
        
        # Mock API responses for each endpoint
        mock_rest_client.fetch_data.side_effect = [
            {'data': mock_provider_data['primary_care'], 'pagination': {'page': 1, 'total_pages': 1}},
            {'data': mock_provider_data['specialists'], 'pagination': {'page': 1, 'total_pages': 1}},
            {'data': mock_provider_data['hospitals'], 'pagination': {'page': 1, 'total_pages': 1}},
            {'data': mock_provider_data['skilled_nursing_facilities'], 'pagination': {'page': 1, 'total_pages': 1}},
            {'data': mock_provider_data['mental_health_providers'], 'pagination': {'page': 1, 'total_pages': 1}}
        ]
        
        # Create client and fetch all data
        client = CoreAPIClient(base_url='http://test-api.com')
        
        primary_care = client.fetch_primary_care_providers()
        specialists = client.fetch_specialists()
        hospitals = client.fetch_hospitals()
        snfs = client.fetch_skilled_nursing_facilities()
        mental_health = client.fetch_mental_health_providers()
        
        # Verify data integrity
        assert len(primary_care) == 2
        assert len(specialists) == 1
        assert len(hospitals) == 1
        assert len(snfs) == 1
        assert len(mental_health) == 1
        
        # Verify API calls were made
        assert mock_rest_client.fetch_data.call_count == 5

    @patch('app.services.cms_directory.pdf_generator.SimpleDocTemplate.build')
    def test_pdf_generator_integration(self, mock_build, temp_output_dir, mock_provider_data):
        """Test PDF Generator integration with real configuration."""
        from app.services.cms_directory import config_2025
        
        # Create PDF generator with real config
        pdf_path = os.path.join(temp_output_dir, 'test_integration.pdf')
        generator = ProviderDirectoryPDF(filename=pdf_path, config=config_2025)
        
        # Generate PDF
        result = generator.generate(mock_provider_data)
        
        # Verify PDF generation was attempted
        mock_build.assert_called_once()
        assert result == pdf_path
        
        # Verify story was built
        assert len(generator.story) > 0
        assert len(generator.toc_entries) > 0
        
        # Verify TOC entries include all sections
        toc_titles = [entry[0] for entry in generator.toc_entries]
        assert 'Section 1 – Introduction' in toc_titles
        assert 'Section 2 – List of Network Providers' in toc_titles
        assert 'Primary Care Providers (PCPs)' in toc_titles
        assert 'Specialists' in toc_titles
        assert 'Hospitals' in toc_titles

    @patch('app.services.cms_directory_service.CoreAPIClient')
    @patch('app.services.cms_directory_service.ProviderDirectoryPDF')
    @patch('app.services.cms_directory_service.S3Utils')
    def test_service_integration_2025(self, mock_s3_class, mock_pdf_class, mock_client_class, 
                                     temp_output_dir, mock_provider_data):
        """Test full service integration for 2025."""
        # Setup mocks
        mock_client = Mock()
        mock_client.fetch_primary_care_providers.return_value = mock_provider_data['primary_care']
        mock_client.fetch_specialists.return_value = mock_provider_data['specialists']
        mock_client.fetch_hospitals.return_value = mock_provider_data['hospitals']
        mock_client.fetch_skilled_nursing_facilities.return_value = mock_provider_data['skilled_nursing_facilities']
        mock_client.fetch_mental_health_providers.return_value = mock_provider_data['mental_health_providers']
        mock_client_class.return_value = mock_client
        
        mock_pdf = Mock()
        mock_pdf.generate.return_value = 'test.pdf'
        mock_pdf_class.return_value = mock_pdf
        
        mock_s3 = Mock()
        mock_s3.upload_file_with_metadata.return_value = True
        mock_s3_class.return_value = mock_s3
        
        # Create service
        service = CMSDirectoryService(
            core_api_base_url='http://test-api.com',
            s3_bucket='test-bucket',
            year='2025'
        )
        
        # Execute workflow
        with patch('app.services.cms_directory_service.Path') as mock_path:
            mock_path.return_value.mkdir.return_value = None
            mock_path.return_value.__truediv__.return_value = Path(temp_output_dir) / 'test.pdf'
            
            with patch('app.services.cms_directory_service.os.path.exists', return_value=True):
                with patch('app.services.cms_directory_service.os.path.getsize', return_value=1024000):
                    with patch('app.services.cms_directory_service.os.remove'):
                        result = service.generate_and_upload(upload_to_s3=True)
        
        # Verify workflow execution
        assert 'local_path' in result
        assert 's3_key' in result
        
        # Verify all components were called
        mock_client.fetch_primary_care_providers.assert_called_once()
        mock_client.fetch_specialists.assert_called_once()
        mock_client.fetch_hospitals.assert_called_once()
        mock_client.fetch_skilled_nursing_facilities.assert_called_once()
        mock_client.fetch_mental_health_providers.assert_called_once()
        
        mock_pdf.generate.assert_called_once()
        assert mock_s3.upload_file_with_metadata.call_count == 2  # Main and dated copy

    @patch('app.services.cms_directory_service.CoreAPIClient')
    @patch('app.services.cms_directory_service.ProviderDirectoryPDF')
    def test_service_integration_2026(self, mock_pdf_class, mock_client_class, mock_provider_data):
        """Test full service integration for 2026."""
        # Setup mocks
        mock_client = Mock()
        mock_client.fetch_primary_care_providers.return_value = mock_provider_data['primary_care']
        mock_client.fetch_specialists.return_value = mock_provider_data['specialists']
        mock_client.fetch_hospitals.return_value = mock_provider_data['hospitals']
        mock_client.fetch_skilled_nursing_facilities.return_value = mock_provider_data['skilled_nursing_facilities']
        mock_client.fetch_mental_health_providers.return_value = mock_provider_data['mental_health_providers']
        mock_client_class.return_value = mock_client

        mock_pdf = Mock()
        mock_pdf.generate.return_value = 'test.pdf'
        mock_pdf_class.return_value = mock_pdf

        # Create service for 2026
        service = CMSDirectoryService(
            core_api_base_url='http://test-api.com',
            s3_bucket=None,  # No S3 bucket
            year='2026'
        )

        # Execute workflow without S3 upload
        with patch('app.services.cms_directory_service.Path') as mock_path:
            mock_path.return_value.mkdir.return_value = None
            mock_path.return_value.__truediv__.return_value = Path('/tmp/test.pdf')

            with patch('app.services.cms_directory_service.os.path.exists', return_value=True):
                with patch('app.services.cms_directory_service.os.path.getsize', return_value=1024000):
                    result = service.generate_and_upload(upload_to_s3=False)

        # Verify workflow execution
        assert result['s3_key'] is None
        assert result['local_path'].endswith('test.pdf')

        # Verify 2026 configuration was used
        assert service.year == '2026'
        assert service.config.PLAN_INFO['year'] == '2026'

    def test_error_handling_integration(self, mock_provider_data):
        """Test error handling across integrated components."""
        with patch('app.services.cms_directory_service.CoreAPIClient') as mock_client_class:
            # Setup client to raise exception
            mock_client = Mock()
            mock_client.fetch_primary_care_providers.side_effect = Exception('API Error')
            mock_client_class.return_value = mock_client

            # Create service
            service = CMSDirectoryService(year='2025')

            # Should propagate exception
            with pytest.raises(Exception, match='API Error'):
                service.fetch_all_providers()

    def test_pagination_integration(self):
        """Test pagination handling in integration scenario."""
        with patch('app.services.cms_directory_service.CoreAPIClient') as mock_client_class:
            with patch('app.services.cms_directory_service.S3Utils') as mock_s3_util:
                # Mock client that returns paginated data
                mock_client = Mock()
                mock_client_class.return_value = mock_client

                # Mock large dataset to simulate pagination results
                large_dataset = [{'id': i, 'name': f'Provider {i}', 'org_state': 'MS', 'org_county': 'Harrison', 'org_city': 'Gulfport', 'last_name': f'Provider{i}'} for i in range(1, 1001)]

                # Mock all provider type methods
                mock_client.fetch_primary_care_providers.return_value = large_dataset
                mock_client.fetch_specialists.return_value = []
                mock_client.fetch_hospitals.return_value = []
                mock_client.fetch_skilled_nursing_facilities.return_value = []
                mock_client.fetch_mental_health_providers.return_value = []

                # Create service and fetch all providers
                service = CMSDirectoryService(year='2025')
                result = service.fetch_all_providers()

                # Verify large dataset was handled correctly
                assert len(result['primary_care']) == 1000
                # After sorting, the order may change, so just verify we have the right count and range
                ids = [p['id'] for p in result['primary_care']]
                assert min(ids) == 1
                assert max(ids) == 1000
                assert len(set(ids)) == 1000  # All IDs are unique

    def test_geographic_sorting_integration(self):
        """Test geographic sorting in integration scenario using service layer."""
        with patch('app.services.cms_directory_service.CoreAPIClient') as mock_client_class:
            with patch('app.services.cms_directory_service.S3Utils') as mock_s3_util:
                # Mock client that returns unsorted data
                mock_client = Mock()
                mock_client_class.return_value = mock_client

                # Mock unsorted provider data
                unsorted_data = [
                    {'id': 1, 'org_state': 'AL', 'org_county': 'Mobile', 'org_city': 'Mobile', 'last_name': 'Smith'},
                    {'id': 2, 'org_state': 'MS', 'org_county': 'Harrison', 'org_city': 'Gulfport', 'last_name': 'Jones'},
                    {'id': 3, 'org_state': 'MS', 'org_county': 'Hinds', 'org_city': 'Jackson', 'last_name': 'Brown'},
                    {'id': 4, 'org_state': 'MS', 'org_county': 'Harrison', 'org_city': 'Biloxi', 'last_name': 'Davis'},
                ]

                # Mock all provider type methods to return empty lists except primary care
                mock_client.fetch_primary_care_providers.return_value = unsorted_data
                mock_client.fetch_specialists.return_value = []
                mock_client.fetch_hospitals.return_value = []
                mock_client.fetch_skilled_nursing_facilities.return_value = []
                mock_client.fetch_mental_health_providers.return_value = []

                # Create service and fetch all providers (which includes sorting)
                service = CMSDirectoryService(year='2025')
                result = service.fetch_all_providers()

                # Verify geographic sorting: MS first, then by county, city, last_name
                primary_care = result['primary_care']
                assert primary_care[0]['org_state'] == 'MS'
                assert primary_care[0]['org_county'] == 'Harrison'  # Harrison comes before Hinds alphabetically
                assert primary_care[0]['org_city'] == 'Biloxi'  # Biloxi comes before Gulfport
                assert primary_care[0]['last_name'] == 'Davis'

                assert primary_care[1]['org_state'] == 'MS'
                assert primary_care[1]['org_county'] == 'Harrison'
                assert primary_care[1]['org_city'] == 'Gulfport'
                assert primary_care[1]['last_name'] == 'Jones'

                assert primary_care[2]['org_state'] == 'MS'
                assert primary_care[2]['org_county'] == 'Hinds'  # Hinds comes after Harrison alphabetically
                assert primary_care[2]['org_city'] == 'Jackson'
                assert primary_care[2]['last_name'] == 'Brown'

                assert primary_care[3]['org_state'] == 'AL'  # AL comes after MS
                assert primary_care[3]['last_name'] == 'Smith'

    @patch('app.services.cms_directory_service.logger')
    def test_logging_integration(self, mock_logger, mock_provider_data):
        """Test logging throughout integrated workflow."""
        with patch('app.services.cms_directory_service.CoreAPIClient') as mock_client_class:
            with patch('app.services.cms_directory_service.ProviderDirectoryPDF') as mock_pdf_class:
                # Setup mocks
                mock_client = Mock()
                mock_client.fetch_primary_care_providers.return_value = []
                mock_client.fetch_specialists.return_value = []
                mock_client.fetch_hospitals.return_value = []
                mock_client.fetch_skilled_nursing_facilities.return_value = []
                mock_client.fetch_mental_health_providers.return_value = []
                mock_client_class.return_value = mock_client

                mock_pdf = Mock()
                mock_pdf.generate.return_value = 'test.pdf'
                mock_pdf_class.return_value = mock_pdf

                # Create service and execute workflow
                service = CMSDirectoryService(year='2025')

                with patch('app.services.cms_directory_service.Path') as mock_path:
                    mock_path.return_value.mkdir.return_value = None
                    mock_path.return_value.__truediv__.return_value = Path('/tmp/test.pdf')

                    with patch('app.services.cms_directory_service.os.path.exists', return_value=False):
                        service.generate_and_upload(upload_to_s3=False)

                # Verify logging occurred
                assert mock_logger.info.call_count >= 3  # Service init, workflow start, completion
