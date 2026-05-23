"""
Unit tests for Sunfire exporter service.
"""
import os
import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

from app.services.sunfire.sunfire_exporter import SunfireExporter


class TestSunfireExporter:
    """Test cases for SunfireExporter class."""
    
    @pytest.fixture
    def mock_rest_client(self):
        """Mock REST client."""
        with patch('app.services.sunfire.sunfire_exporter.RestClient') as mock:
            yield mock.return_value
    
    @pytest.fixture
    def mock_s3_utils(self):
        """Mock S3 utilities."""
        with patch('app.services.sunfire.sunfire_exporter.S3Utils') as mock:
            yield mock.return_value
    
    @pytest.fixture
    def mock_secrets_manager(self):
        """Mock secrets manager."""
        with patch('app.services.sunfire.sunfire_exporter.SecretsManagerUtils') as mock:
            yield mock.return_value
    
    @pytest.fixture
    def mock_file_generator(self):
        """Mock file generator."""
        with patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator') as mock:
            yield mock.return_value
    
    @pytest.fixture
    def sample_provider_data(self):
        """Sample provider data."""
        return [
            {
                'npi': '1234567890',
                'provider_name': 'Dr. John Smith',
                'address1': '123 Main St',
                'city': 'Jackson',
                'state': 'MS',
                'zip_code': '39201'
            },
            {
                'npi': '0987654321',
                'provider_name': 'Dr. Jane Doe',
                'address1': '456 Oak Ave',
                'city': 'Biloxi',
                'state': 'MS',
                'zip_code': '39530'
            }
        ]
    
    def test_init_with_api_url(self, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test initialization with API URL."""
        api_url = "https://api.example.com"
        
        with patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator'):
            exporter = SunfireExporter(api_base_url=api_url)
            
            assert exporter.api_base_url == api_url
            assert exporter.s3_bucket == "test-bucket"
    
    def test_init_with_env_vars(self, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test initialization with environment variables."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'S3_BUCKET': 'test-bucket'
        }):
            with patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator'):
                exporter = SunfireExporter()
                
                assert exporter.api_base_url == 'https://api.example.com'
                assert exporter.s3_bucket == 'test-bucket'
    
    def test_init_without_api_url_raises_error(self, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test initialization without API URL raises error."""
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(ValueError, match="API base URL must be provided"):
                SunfireExporter()
    
    def test_init_local_environment(self, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test initialization in local environment."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            with patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator') as mock_gen:
                exporter = SunfireExporter()
                
                mock_gen.assert_called_once()
                call_kwargs = mock_gen.call_args[1]
                assert call_kwargs['s3_only_mode'] is False
    
    def test_init_production_environment(self, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test initialization in production environment."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'production'
        }):
            with patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator') as mock_gen:
                exporter = SunfireExporter()
                
                mock_gen.assert_called_once()
                call_kwargs = mock_gen.call_args[1]
                assert call_kwargs['s3_only_mode'] is True
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    def test_export_files_success_local(self, mock_gen_class, mock_rest_client, mock_s3_utils, 
                                       mock_secrets_manager, sample_provider_data):
        """Test successful export in local environment."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            mock_gen = mock_gen_class.return_value
            mock_gen.generate_provider_file.return_value = ('test_file.txt', '/local/path/test_file.txt')
            
            mock_rest_client.fetch_data.return_value = {
                'data': {
                    'data': sample_provider_data,
                    'pagination': {'page': 1, 'pages': 1}
                }
            }
            
            exporter = SunfireExporter()
            result = exporter.export_files(contract_id='H8879')
            
            assert result['success'] is True
            assert result['provider_records'] == 2
            assert result['is_local_env'] is True
            assert 'local_provider_file' in result
            assert 's3_url' not in result
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    @patch('app.services.sunfire.sunfire_exporter.get_vendor_sftp_config')
    def test_export_files_success_production(self, mock_vendor_config, mock_gen_class, 
                                            mock_rest_client, mock_s3_utils, mock_secrets_manager,
                                            sample_provider_data):
        """Test successful export in production environment."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'production'
        }):
            mock_gen = mock_gen_class.return_value
            mock_gen.generate_provider_file.return_value = ('test_file.txt', '/tmp/test_file.txt')
            
            mock_rest_client.fetch_data.return_value = {
                'data': {
                    'data': sample_provider_data,
                    'pagination': {'page': 1, 'pages': 1}
                }
            }
            
            mock_vendor_config.return_value = {
                'secret_name': 'sunfire-secret',
                'secret_keys': {},
                'sftp_settings': {}
            }
            
            mock_s3_utils.upload_file.return_value = 's3://bucket/sunfire/provider/test_file.txt'
            mock_secrets_manager.get_secret.return_value = {'username': 'test', 'password': 'test'}
            
            with patch('app.services.sunfire.sunfire_exporter.create_sftp_client_from_vendor_config') as mock_sftp:
                mock_sftp_client = MagicMock()
                mock_sftp_client.host = 'sftp.example.com'
                mock_sftp_client.upload_file.return_value = True
                mock_sftp_client.__enter__.return_value = mock_sftp_client
                mock_sftp_client.__exit__.return_value = None
                mock_sftp.return_value = mock_sftp_client
                
                exporter = SunfireExporter()
                result = exporter.export_files(contract_id='H8879')
                
                assert result['success'] is True
                assert result['is_production'] is True
                assert 's3_url' in result
                assert 'sftp_result' in result
                assert result['sftp_result']['sftp_uploaded'] is True
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    def test_export_files_no_provider_data(self, mock_gen_class, mock_rest_client, 
                                          mock_s3_utils, mock_secrets_manager):
        """Test export with no provider data."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            mock_rest_client.fetch_data.return_value = {
                'data': {'data': [], 'pagination': {}}
            }
            
            exporter = SunfireExporter()
            result = exporter.export_files(contract_id='H8879')
            
            assert result['success'] is False
            assert 'No provider data found' in result['errors'][0]
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    def test_export_files_with_date_filtering(self, mock_gen_class, mock_rest_client,
                                              mock_s3_utils, mock_secrets_manager, sample_provider_data):
        """Test export with date filtering."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            mock_gen = mock_gen_class.return_value
            mock_gen.generate_provider_file.return_value = ('test_file.txt', '/local/path/test_file.txt')
            
            mock_rest_client.fetch_data.return_value = {
                'data': {
                    'data': sample_provider_data,
                    'pagination': {'page': 1, 'pages': 1}
                }
            }
            
            exporter = SunfireExporter()
            result = exporter.export_files(
                contract_id='H8879',
                date_from='2024-01-01',
                date_to='2024-12-31'
            )
            
            assert result['success'] is True
            
            # Verify date parameters were passed to API
            call_args = mock_rest_client.fetch_data.call_args
            assert call_args[1]['params']['date_from'] == '2024-01-01'
            assert call_args[1]['params']['date_to'] == '2024-12-31'
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    def test_fetch_provider_data_pagination(self, mock_gen_class, mock_rest_client,
                                           mock_s3_utils, mock_secrets_manager):
        """Test provider data fetching with pagination."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            # Mock paginated responses
            page1_data = [{'npi': '1234567890'}]
            page2_data = [{'npi': '0987654321'}]
            
            mock_rest_client.fetch_data.side_effect = [
                {
                    'data': {
                        'data': page1_data,
                        'pagination': {'page': 1, 'pages': 2}
                    }
                },
                {
                    'data': {
                        'data': page2_data,
                        'pagination': {'page': 2, 'pages': 2}
                    }
                }
            ]
            
            exporter = SunfireExporter()
            provider_data = exporter._fetch_provider_data('H8879')
            
            assert len(provider_data) == 2
            assert mock_rest_client.fetch_data.call_count == 2
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    def test_fetch_provider_data_empty_response(self, mock_gen_class, mock_rest_client,
                                                mock_s3_utils, mock_secrets_manager):
        """Test fetching provider data with empty response."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            mock_rest_client.fetch_data.return_value = None
            
            exporter = SunfireExporter()
            provider_data = exporter._fetch_provider_data('H8879')
            
            assert provider_data == []
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    def test_fetch_provider_data_max_pages(self, mock_gen_class, mock_rest_client,
                                          mock_s3_utils, mock_secrets_manager):
        """Test provider data fetching stops at max pages."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            # Mock response that would cause infinite pagination
            mock_rest_client.fetch_data.return_value = {
                'data': {
                    'data': [{'npi': '1234567890'}],
                    'pagination': {'page': 1, 'pages': 2000}  # More than max
                }
            }
            
            exporter = SunfireExporter()
            provider_data = exporter._fetch_provider_data('H8879')
            
            # Should stop at 1000 pages
            assert mock_rest_client.fetch_data.call_count <= 1000
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    def test_upload_to_s3(self, mock_gen_class, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test S3 upload."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            mock_s3_utils.upload_file.return_value = 's3://bucket/key/file.txt'
            
            exporter = SunfireExporter()
            s3_url = exporter._upload_to_s3('/local/file.txt', 'sunfire/provider/file.txt')
            
            assert s3_url == 's3://bucket/key/file.txt'
            mock_s3_utils.upload_file.assert_called_once()
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    def test_upload_to_s3_failure(self, mock_gen_class, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test S3 upload failure."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            mock_s3_utils.upload_file.side_effect = Exception("S3 upload failed")
            
            exporter = SunfireExporter()
            
            with pytest.raises(Exception, match="S3 upload failed"):
                exporter._upload_to_s3('/local/file.txt', 'sunfire/provider/file.txt')
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    @patch('app.services.sunfire.sunfire_exporter.get_vendor_sftp_config')
    def test_upload_to_sftp_success(self, mock_vendor_config, mock_gen_class,
                                    mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test successful SFTP upload."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            vendor_config = {
                'secret_name': 'sunfire-secret',
                'sftp_settings': {
                    'PROVIDER': {
                        'remote_directory': '/test',
                        'remote_directory_prod': '/prod'
                    }
                }
            }
            
            mock_secrets_manager.get_secret.return_value = {'username': 'test'}
            
            with patch('app.services.sunfire.sunfire_exporter.create_sftp_client_from_vendor_config') as mock_sftp:
                mock_sftp_client = MagicMock()
                mock_sftp_client.host = 'sftp.example.com'
                mock_sftp_client.upload_file.return_value = True
                mock_sftp_client.__enter__.return_value = mock_sftp_client
                mock_sftp_client.__exit__.return_value = None
                mock_sftp.return_value = mock_sftp_client
                
                exporter = SunfireExporter()
                result = exporter._upload_to_sftp('/local/file.txt', 'file.txt', vendor_config)
                
                assert result['sftp_uploaded'] is True
                assert 'sftp_remote_path' in result
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    def test_upload_to_sftp_no_config(self, mock_gen_class, mock_rest_client,
                                      mock_s3_utils, mock_secrets_manager):
        """Test SFTP upload with no configuration."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            exporter = SunfireExporter()
            result = exporter._upload_to_sftp('/local/file.txt', 'file.txt', None)
            
            assert result is None
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    @patch('app.services.sunfire.sunfire_exporter.get_vendor_sftp_config')
    def test_validate_vendor_config_success(self, mock_vendor_config, mock_gen_class,
                                           mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test successful vendor configuration validation."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            mock_vendor_config.return_value = {
                'secret_name': 'sunfire-secret',
                'secret_keys': {},
                'sftp_settings': {}
            }
            
            exporter = SunfireExporter()
            config = exporter._validate_vendor_config('sunfire')
            
            assert config is not None
            assert config['secret_name'] == 'sunfire-secret'
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    @patch('app.services.sunfire.sunfire_exporter.get_vendor_sftp_config')
    def test_validate_vendor_config_missing_keys(self, mock_vendor_config, mock_gen_class,
                                                 mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test vendor configuration validation with missing keys."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            mock_vendor_config.return_value = {
                'secret_name': 'sunfire-secret'
                # Missing secret_keys and sftp_settings
            }
            
            exporter = SunfireExporter()
            config = exporter._validate_vendor_config('sunfire')
            
            assert config is None
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    def test_create_error_result(self, mock_gen_class, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test error result creation."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            exporter = SunfireExporter()
            start_time = datetime.now()
            
            error_result = exporter._create_error_result("Test error", start_time)
            
            assert error_result['success'] is False
            assert 'Test error' in error_result['errors']
            assert 'export_timestamp' in error_result
            assert 'processing_time' in error_result
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    @patch('app.services.sunfire.sunfire_exporter.get_vendor_sftp_config')
    def test_export_files_invalid_vendor_config(self, mock_vendor_config, mock_gen_class,
                                               mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test export with invalid vendor configuration."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'production'
        }):
            mock_vendor_config.return_value = None
            
            exporter = SunfireExporter()
            result = exporter.export_files(contract_id='H8879')
            
            assert result['success'] is False
            assert 'Invalid vendor configuration' in result['errors'][0]
    
    @patch('app.services.sunfire.sunfire_exporter.SunfireFileGenerator')
    def test_export_files_exception_handling(self, mock_gen_class, mock_rest_client,
                                            mock_s3_utils, mock_secrets_manager):
        """Test exception handling in export_files."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            mock_rest_client.fetch_data.side_effect = Exception("API error")
            
            exporter = SunfireExporter()
            result = exporter.export_files(contract_id='H8879')
            
            assert result['success'] is False
            assert 'API error' in result['errors'][0]
