"""
Comprehensive test suite for CMS Directory Service.
Tests service orchestration, PDF generation workflow, and S3 integration.
"""

import pytest
import os
import tempfile
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

from app.services.cms_directory_service import CMSDirectoryService
from app.utils.logging_utils import setup_logging

logger = setup_logging()


class TestCMSDirectoryService:
    """Test suite for CMSDirectoryService class."""

    @pytest.fixture
    def temp_output_dir(self):
        """Create temporary output directory for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def mock_config_2025(self):
        """Mock 2025 configuration."""
        return Mock(
            PLAN_INFO={'name': 'Healthy Mississippi (HMO)', 'year': '2025'},
            DOCUMENT_METADATA={'filename_pattern': 'CMS_Provider_Directory.pdf', 'smid': 'H8879_A6F1L3_C', 'copy_filename_pattern': 'CMS_Provider_Directory_20250101.pdf'},
            PROVIDER_CATEGORIES={
                'primary_care': {'title': 'Primary Care Providers', 'type': 'individual'},
                'specialists': {'title': 'Specialists', 'type': 'individual'},
                'hospitals': {'title': 'Hospitals', 'type': 'facility'}
            }
        )

    @pytest.fixture
    def mock_config_2026(self):
        """Mock 2026 configuration."""
        return Mock(
            PLAN_INFO={'name': 'Healthy Mississippi Premier Advantage (HMO-POS)', 'year': '2026'},
            DOCUMENT_METADATA={'filename_pattern': 'CMS_Provider_Directory.pdf', 'smid': 'H8879_A6F1L3_C', 'copy_filename_pattern': 'CMS_Provider_Directory_20260101.pdf'},
            PROVIDER_CATEGORIES={
                'primary_care': {'title': 'Primary Care Providers', 'type': 'individual'},
                'specialists': {'title': 'Specialists', 'type': 'individual'},
                'hospitals': {'title': 'Hospitals', 'type': 'facility'}
            }
        )

    @pytest.fixture
    def mock_core_api_client(self):
        """Mock Core API client."""
        mock_client = Mock()
        mock_client.fetch_primary_care_providers.return_value = [
            {'id': 1, 'name': 'Dr. John Doe', 'specialty': 'Family Medicine'}
        ]
        mock_client.fetch_specialists.return_value = [
            {'id': 2, 'name': 'Dr. Jane Smith', 'specialty': 'Cardiology'}
        ]
        mock_client.fetch_hospitals.return_value = [
            {'id': 3, 'name': 'Test Hospital', 'type': 'General Hospital'}
        ]
        mock_client.fetch_skilled_nursing_facilities.return_value = [
            {'id': 4, 'name': 'Test SNF', 'type': 'Skilled Nursing'}
        ]
        mock_client.fetch_mental_health_providers.return_value = [
            {'id': 5, 'name': 'Dr. Mental Health', 'specialty': 'Psychiatry'}
        ]
        return mock_client

    @pytest.fixture
    def mock_s3_utils(self):
        """Mock S3 utilities."""
        mock_s3 = Mock()
        mock_s3.upload_file_with_metadata.return_value = True
        return mock_s3

    @pytest.fixture
    def service_2025(self, mock_config_2025, mock_core_api_client, mock_s3_utils):
        """Create service instance for 2025."""
        with patch('app.services.cms_directory_service.CoreAPIClient', return_value=mock_core_api_client):
            with patch('app.services.cms_directory_service.S3Utils', return_value=mock_s3_utils):
                with patch.object(CMSDirectoryService, '_load_config', return_value=mock_config_2025):
                    service = CMSDirectoryService(
                        core_api_base_url='http://test-api.com',
                        s3_bucket='test-bucket',
                        year='2025'
                    )
                    service.core_api_client = mock_core_api_client
                    service.s3_util = mock_s3_utils
                    return service

    @pytest.fixture
    def service_2026(self, mock_config_2026, mock_core_api_client, mock_s3_utils):
        """Create service instance for 2026."""
        with patch('app.services.cms_directory_service.CoreAPIClient', return_value=mock_core_api_client):
            with patch('app.services.cms_directory_service.S3Utils', return_value=mock_s3_utils):
                with patch.object(CMSDirectoryService, '_load_config', return_value=mock_config_2026):
                    service = CMSDirectoryService(
                        core_api_base_url='http://test-api.com',
                        s3_bucket='test-bucket',
                        year='2026'
                    )
                    service.core_api_client = mock_core_api_client
                    service.s3_util = mock_s3_utils
                    return service

    @pytest.fixture
    def sample_provider_data(self):
        """Sample provider data for testing."""
        return {
            'primary_care': [
                {'id': 1, 'name': 'Dr. John Doe', 'specialty': 'Family Medicine'}
            ],
            'specialists': [
                {'id': 2, 'name': 'Dr. Jane Smith', 'specialty': 'Cardiology'}
            ],
            'hospitals': [
                {'id': 3, 'name': 'Test Hospital', 'type': 'General Hospital'}
            ],
            'skilled_nursing_facilities': [
                {'id': 4, 'name': 'Test SNF', 'type': 'Skilled Nursing'}
            ],
            'mental_health_providers': [
                {'id': 5, 'name': 'Dr. Mental Health', 'specialty': 'Psychiatry'}
            ]
        }

    def test_service_initialization_2025(self, service_2025):
        """Test service initialization for 2025."""
        assert service_2025.year == '2025'
        assert service_2025.config.PLAN_INFO['year'] == '2025'
        assert service_2025.s3_bucket == 'test-bucket'
        assert service_2025.core_api_client is not None
        assert service_2025.s3_util is not None

    def test_service_initialization_2026(self, service_2026):
        """Test service initialization for 2026."""
        assert service_2026.year == '2026'
        assert service_2026.config.PLAN_INFO['year'] == '2026'
        assert service_2026.s3_bucket == 'test-bucket'

    @patch.dict(os.environ, {'S3_BUCKET': 'env-bucket', 'API_ENV': 'development'})
    def test_service_initialization_from_env(self, mock_config_2025, mock_core_api_client):
        """Test service initialization from environment variables."""
        with patch('app.services.cms_directory_service.CoreAPIClient', return_value=mock_core_api_client):
            with patch('app.services.cms_directory_service.S3Utils') as mock_s3_class:
                with patch.object(CMSDirectoryService, '_load_config', return_value=mock_config_2025):
                    service = CMSDirectoryService()
                    
                    assert service.s3_bucket == 'env-bucket'
                    assert service.api_env == 'development'
                    mock_s3_class.assert_called_once_with(bucket_name='env-bucket')

    def test_load_config_2025(self):
        """Test loading 2025 configuration."""
        # Since the method uses direct imports, we need to test the actual behavior
        service = CMSDirectoryService.__new__(CMSDirectoryService)
        result = service._load_config('2025')

        # Verify it returns a config module with expected attributes
        assert hasattr(result, 'PROVIDER_CATEGORIES')
        assert hasattr(result, 'DOCUMENT_METADATA')

    def test_load_config_2026(self):
        """Test loading 2026 configuration."""
        # Since the method uses direct imports, we need to test the actual behavior
        service = CMSDirectoryService.__new__(CMSDirectoryService)
        result = service._load_config('2026')

        # Verify it returns a config module with expected attributes
        assert hasattr(result, 'PROVIDER_CATEGORIES')
        assert hasattr(result, 'DOCUMENT_METADATA')

    def test_load_config_invalid_year(self):
        """Test loading configuration with invalid year."""
        service = CMSDirectoryService.__new__(CMSDirectoryService)
        
        with pytest.raises(ImportError, match="Configuration for year 2024 is not available"):
            service._load_config('2024')

    def test_fetch_all_providers(self, service_2025, mock_core_api_client):
        """Test fetching all provider data."""
        result = service_2025.fetch_all_providers()
        
        # Should call all fetch methods
        mock_core_api_client.fetch_primary_care_providers.assert_called_once()
        mock_core_api_client.fetch_specialists.assert_called_once()
        mock_core_api_client.fetch_hospitals.assert_called_once()
        mock_core_api_client.fetch_skilled_nursing_facilities.assert_called_once()
        mock_core_api_client.fetch_mental_health_providers.assert_called_once()
        
        # Should return organized data
        assert 'primary_care' in result
        assert 'specialists' in result
        assert 'hospitals' in result
        assert 'skilled_nursing_facilities' in result
        assert 'mental_health' in result
        
        assert len(result['primary_care']) == 1
        assert len(result['specialists']) == 1

    def test_fetch_all_providers_with_exception(self, service_2025, mock_core_api_client):
        """Test fetching providers with API exception."""
        mock_core_api_client.fetch_primary_care_providers.side_effect = Exception('API Error')

        with pytest.raises(Exception, match='API Error'):
            service_2025.fetch_all_providers()

    @patch('app.services.cms_directory_service.Path')
    @patch('app.services.cms_directory_service.ProviderDirectoryPDF')
    def test_generate_pdf(self, mock_pdf_class, mock_path, service_2025, sample_provider_data, temp_output_dir):
        """Test PDF generation."""
        # Mock Path behavior
        mock_path.return_value.mkdir.return_value = None
        mock_path.return_value.__truediv__.return_value = Path(temp_output_dir) / 'test.pdf'

        # Mock PDF generator
        mock_pdf_generator = Mock()
        mock_pdf_generator.generate.return_value = 'test.pdf'
        mock_pdf_class.return_value = mock_pdf_generator

        # Mock file existence and size
        with patch('app.services.cms_directory_service.os.path.exists', return_value=True):
            with patch('app.services.cms_directory_service.os.path.getsize', return_value=1024000):
                result = service_2025.generate_pdf(sample_provider_data)

        # Should create PDF generator and call generate
        mock_pdf_class.assert_called_once()
        mock_pdf_generator.generate.assert_called_once_with(sample_provider_data)

        # Should return path
        assert result.endswith('test.pdf')

    @patch('app.services.cms_directory_service.Path')
    @patch('app.services.cms_directory_service.ProviderDirectoryPDF')
    def test_generate_pdf_custom_filename(self, mock_pdf_class, mock_path, service_2025, sample_provider_data):
        """Test PDF generation with custom filename."""
        # Mock Path to return a proper path-like object
        mock_output_dir = Mock()
        mock_output_dir.mkdir.return_value = None
        mock_pdf_path = Mock()
        mock_pdf_path.__str__ = Mock(return_value='output/cms_directory/custom.pdf')
        mock_output_dir.__truediv__ = Mock(return_value=mock_pdf_path)
        mock_path.return_value = mock_output_dir

        mock_pdf_generator = Mock()
        mock_pdf_class.return_value = mock_pdf_generator

        with patch('app.services.cms_directory_service.os.path.exists', return_value=False):
            result = service_2025.generate_pdf(sample_provider_data, filename='custom.pdf')

        assert result == 'output/cms_directory/custom.pdf'

    @patch('app.services.cms_directory_service.Path')
    @patch('app.services.cms_directory_service.ProviderDirectoryPDF')
    def test_generate_pdf_exception(self, mock_pdf_class, mock_path, service_2025, sample_provider_data):
        """Test PDF generation with exception."""
        mock_path.return_value.mkdir.return_value = None
        mock_pdf_class.side_effect = Exception('PDF Error')

        with pytest.raises(Exception, match='PDF Error'):
            service_2025.generate_pdf(sample_provider_data)

    @patch('app.services.cms_directory_service.datetime')
    def test_upload_to_s3(self, mock_datetime, service_2025, mock_s3_utils):
        """Test S3 upload functionality."""
        mock_datetime.now.return_value.isoformat.return_value = '2025-01-01T12:00:00'

        # Mock the dynamic metadata function
        service_2025.config.get_document_metadata.return_value = {
            'current_date': 'December 29, 2025',
            'smid': 'H8879_A6F1L3_C',
            'copy_filename_pattern': 'CMS_Provider_Directory_20251229.pdf'
        }

        result = service_2025.upload_to_s3('/local/path/test.pdf')

        # Should call upload twice (main and dated copy)
        assert mock_s3_utils.upload_file_with_metadata.call_count == 2

        # Should return S3 key (uses basename of input file)
        assert result == 'cms-provider-directory/test.pdf'

    def test_upload_to_s3_custom_key(self, service_2025, mock_s3_utils):
        """Test S3 upload with custom key."""
        # Mock the dynamic metadata function
        service_2025.config.get_document_metadata.return_value = {
            'current_date': 'December 29, 2025',
            'smid': 'H8879_A6F1L3_C',
            'copy_filename_pattern': 'CMS_Provider_Directory_20251229.pdf'
        }

        result = service_2025.upload_to_s3('/local/path/test.pdf', s3_key='custom/key.pdf')

        # Should use custom key
        assert result == 'custom/key.pdf'

    def test_upload_to_s3_exception(self, service_2025, mock_s3_utils):
        """Test S3 upload with exception."""
        # Mock the dynamic metadata function
        service_2025.config.get_document_metadata.return_value = {
            'current_date': 'December 29, 2025',
            'smid': 'H8879_A6F1L3_C',
            'copy_filename_pattern': 'CMS_Provider_Directory_20251229.pdf'
        }

        mock_s3_utils.upload_file_with_metadata.side_effect = Exception('S3 Error')

        with pytest.raises(Exception, match='S3 Error'):
            service_2025.upload_to_s3('/local/path/test.pdf')

    @patch('app.services.cms_directory_service.os.path.exists')
    @patch('app.services.cms_directory_service.os.remove')
    def test_generate_and_upload_workflow(self, mock_remove, mock_exists, service_2025,
                                         mock_core_api_client, mock_s3_utils):
        """Test complete generation and upload workflow."""
        mock_exists.return_value = True

        with patch.object(service_2025, 'fetch_all_providers') as mock_fetch:
            with patch.object(service_2025, 'generate_pdf') as mock_generate:
                with patch.object(service_2025, 'upload_to_s3') as mock_upload:
                    mock_fetch.return_value = {'primary_care': []}
                    mock_generate.return_value = '/local/test.pdf'
                    mock_upload.return_value = 's3://bucket/test.pdf'

                    result = service_2025.generate_and_upload(upload_to_s3=True)

        # Should call all methods in sequence
        mock_fetch.assert_called_once()
        mock_generate.assert_called_once()
        mock_upload.assert_called_once_with('/local/test.pdf')

        # Should remove local file after upload
        mock_remove.assert_called_once_with('/local/test.pdf')

        # Should return both paths
        assert result['local_path'] == '/local/test.pdf'
        assert result['s3_key'] == 's3://bucket/test.pdf'

    def test_generate_and_upload_no_s3(self, service_2025):
        """Test workflow without S3 upload."""
        with patch.object(service_2025, 'fetch_all_providers') as mock_fetch:
            with patch.object(service_2025, 'generate_pdf') as mock_generate:
                mock_fetch.return_value = {'primary_care': []}
                mock_generate.return_value = '/local/test.pdf'

                result = service_2025.generate_and_upload(upload_to_s3=False)

        # Should not upload to S3
        assert result['s3_key'] is None
        assert result['local_path'] == '/local/test.pdf'

    def test_generate_and_upload_no_s3_bucket(self, service_2025):
        """Test workflow when S3 bucket is not configured."""
        service_2025.s3_bucket = None

        with patch.object(service_2025, 'fetch_all_providers') as mock_fetch:
            with patch.object(service_2025, 'generate_pdf') as mock_generate:
                mock_fetch.return_value = {'primary_care': []}
                mock_generate.return_value = '/local/test.pdf'

                result = service_2025.generate_and_upload(upload_to_s3=True)

        # Should not upload to S3 when bucket not configured
        assert result['s3_key'] is None

    @patch('app.services.cms_directory_service.os.remove')
    def test_generate_and_upload_remove_file_error(self, mock_remove, service_2025):
        """Test workflow when file removal fails."""
        mock_remove.side_effect = OSError('Permission denied')

        with patch.object(service_2025, 'fetch_all_providers') as mock_fetch:
            with patch.object(service_2025, 'generate_pdf') as mock_generate:
                with patch.object(service_2025, 'upload_to_s3') as mock_upload:
                    with patch('app.services.cms_directory_service.os.path.exists', return_value=True):
                        mock_fetch.return_value = {'primary_care': []}
                        mock_generate.return_value = '/local/test.pdf'
                        mock_upload.return_value = 's3://bucket/test.pdf'

                        # Should not raise exception, just log warning
                        result = service_2025.generate_and_upload(upload_to_s3=True)

                        assert result['s3_key'] == 's3://bucket/test.pdf'
