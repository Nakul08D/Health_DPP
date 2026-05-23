"""
Unit tests for Medxoom exporter service.
"""
import os
import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

from app.services.medxoom.medxoom_exporter import MedxoomExporter


class TestMedxoomExporter:
    """Test cases for MedxoomExporter class."""
    
    @pytest.fixture
    def mock_rest_client(self):
        """Mock REST client."""
        with patch('app.services.medxoom.medxoom_exporter.RestClient') as mock:
            yield mock.return_value
    
    @pytest.fixture
    def mock_s3_utils(self):
        """Mock S3 utilities."""
        with patch('app.services.medxoom.medxoom_exporter.S3Utils') as mock:
            yield mock.return_value
    
    @pytest.fixture
    def mock_secrets_manager(self):
        """Mock secrets manager."""
        with patch('app.services.medxoom.medxoom_exporter.SecretsManagerUtils') as mock:
            yield mock.return_value
    
    @pytest.fixture
    def mock_file_generator(self):
        """Mock file generator."""
        with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator') as mock:
            yield mock.return_value
    
    @pytest.fixture
    def sample_header_data(self):
        """Sample header data."""
        return [
            {
                'claim_number': 'CLM001',
                'service_from_date': '2024-03-01',
                'billed_amount': '1500.00',
                'billing_provider_npi': '1234567890'
            },
            {
                'claim_number': 'CLM002',
                'service_from_date': '2024-03-02',
                'billed_amount': '2500.00',
                'billing_provider_npi': '0987654321'
            }
        ]
    
    @pytest.fixture
    def sample_detail_data(self):
        """Sample detail data."""
        return [
            {
                'claim_number': 'CLM001',
                'line_number': '0100',
                'procedure_code': '99213',
                'billed_amount': '150.00'
            },
            {
                'claim_number': 'CLM002',
                'line_number': '0100',
                'procedure_code': '99214',
                'billed_amount': '200.00'
            }
        ]
    
    def test_init_with_api_url(self, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test initialization with API URL."""
        api_url = "https://api.example.com"
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': api_url}, clear=False):
            # Remove S3_BUCKET if it exists to test default value
            if 'S3_BUCKET' in os.environ:
                del os.environ['S3_BUCKET']
            
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter(api_base_url=api_url)
                
                assert exporter.api_base_url == api_url
                assert exporter.s3_bucket == "qhs-xfer"
    
    def test_init_with_env_vars(self, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test initialization with environment variables."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'S3_BUCKET': 'test-bucket',
            'API_ENV': 'production'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                assert exporter.api_base_url == 'https://api.example.com'
                assert exporter.s3_bucket == 'test-bucket'
    
    def test_init_without_api_url_raises_error(self, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test initialization without API URL raises error."""
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(ValueError, match="API base URL must be provided"):
                MedxoomExporter()
    
    def test_init_local_environment(self, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test initialization in local environment."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator') as mock_gen:
                exporter = MedxoomExporter()
                
                mock_gen.assert_called_once()
                call_kwargs = mock_gen.call_args[1]
                assert call_kwargs['s3_only_mode'] is False
    
    def test_init_production_environment(self, mock_rest_client, mock_s3_utils, mock_secrets_manager):
        """Test initialization in production environment."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'production'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator') as mock_gen:
                exporter = MedxoomExporter()
                
                mock_gen.assert_called_once()
                call_kwargs = mock_gen.call_args[1]
                assert call_kwargs['s3_only_mode'] is True
    
    @patch('app.services.medxoom.medxoom_exporter.get_vendor_sftp_config')
    @patch('app.services.medxoom.medxoom_exporter.create_sftp_client_from_vendor_config')
    def test_export_files_success_local(
        self,
        mock_sftp_client,
        mock_vendor_config,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager,
        sample_header_data,
        sample_detail_data
    ):
        """Test successful file export in local environment."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator') as mock_gen_class:
                mock_generator = Mock()
                mock_gen_class.return_value = mock_generator
                mock_generator.generate_header_file.return_value = ('header.txt', '/path/header.txt')
                mock_generator.generate_detail_file.return_value = ('detail.txt', '/path/detail.txt')
                
                exporter = MedxoomExporter()
                
                # Mock API responses
                mock_rest_client.fetch_data.side_effect = [
                    {'data': sample_header_data, 'pagination': {'has_next': False}},
                    {'data': sample_detail_data, 'pagination': {'has_next': False}}
                ]
                
                result = exporter.export_files()
                
                assert result['success'] is True
                assert result['header_records'] == 2
                assert result['detail_records'] == 2
                assert result['header_filename'] == 'header.txt'
                assert result['detail_filename'] == 'detail.txt'
                assert 'header_s3_url' not in result  # Not uploaded in local mode
    
    @patch('app.services.medxoom.medxoom_exporter.get_vendor_sftp_config')
    @patch('app.services.medxoom.medxoom_exporter.create_sftp_client_from_vendor_config')
    def test_export_files_success_production(
        self,
        mock_sftp_client,
        mock_vendor_config,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager,
        sample_header_data,
        sample_detail_data
    ):
        """Test successful file export in production environment."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'production',
            'S3_BUCKET': 'test-bucket'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator') as mock_gen_class:
                mock_generator = Mock()
                mock_gen_class.return_value = mock_generator
                mock_generator.generate_header_file.return_value = ('header.txt', '/tmp/header.txt')
                mock_generator.generate_detail_file.return_value = ('detail.txt', '/tmp/detail.txt')
                
                # Mock vendor config
                mock_vendor_config.return_value = {
                    'secret_name': 'qualexa/sftp/medxoom/config',
                    'secret_keys': {
                        'host': 'host',
                        'username': 'username',
                        'password': 'password'
                    },
                    'sftp_settings': {
                        'host': 'sftp.example.com',
                        'remote_directory': '/in',
                        'remote_directory_prod': '/in'
                    }
                }
                
                # Mock secrets manager
                mock_secrets_manager.return_value.get_secret.return_value = {'username': 'user', 'password': 'pass'}
                
                # Mock SFTP client with context manager support
                mock_sftp = Mock()
                mock_sftp.upload_file.return_value = True
                mock_sftp.host = 'sftp.example.com'
                mock_sftp.__enter__ = Mock(return_value=mock_sftp)
                mock_sftp.__exit__ = Mock(return_value=False)
                mock_sftp_client.return_value = mock_sftp
                
                exporter = MedxoomExporter()
                
                # Mock API responses
                mock_rest_client.fetch_data.side_effect = [
                    {'data': sample_header_data, 'pagination': {'has_next': False}},
                    {'data': sample_detail_data, 'pagination': {'has_next': False}}
                ]
                
                result = exporter.export_files()
                
                assert result['success'] is True
                assert 'header_s3_url' in result
                assert 'detail_s3_url' in result
    
    def test_export_files_with_filters(
        self,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager,
        sample_header_data,
        sample_detail_data
    ):
        """Test file export with date and contract filters."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator') as mock_gen_class:
                mock_generator = Mock()
                mock_gen_class.return_value = mock_generator
                mock_generator.generate_header_file.return_value = ('header.txt', '/path/header.txt')
                mock_generator.generate_detail_file.return_value = ('detail.txt', '/path/detail.txt')
                
                exporter = MedxoomExporter()
                
                # Mock API responses
                mock_rest_client.fetch_data.side_effect = [
                    {'data': sample_header_data, 'pagination': {'has_next': False}},
                    {'data': sample_detail_data, 'pagination': {'has_next': False}}
                ]
                
                result = exporter.export_files(
                    contract_id='CONTRACT123',
                    date_from='2024-01-01',
                    date_to='2024-03-31'
                )
                
                assert result['success'] is True
                assert result['contract_id'] == 'CONTRACT123'
                assert result['date_from'] == '2024-01-01'
                assert result['date_to'] == '2024-03-31'
    
    def test_export_files_no_header_data(
        self,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager
    ):
        """Test export fails when no header data available."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                # Mock API responses with no data
                mock_rest_client.fetch_data.return_value = {'data': [], 'pagination': {'has_next': False}}
                
                result = exporter.export_files()
                
                assert result['success'] is False
                assert 'No claim header data found' in result['errors'][0]
    
    def test_export_files_no_detail_data(
        self,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager,
        sample_header_data
    ):
        """Test export fails when no detail data available."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                # Mock API responses
                mock_rest_client.fetch_data.side_effect = [
                    {'data': sample_header_data, 'pagination': {'has_next': False}},
                    {'data': [], 'pagination': {'has_next': False}}
                ]
                
                result = exporter.export_files()
                
                assert result['success'] is False
                assert 'No claim detail data found' in result['errors'][0]
    
    def test_fetch_claim_header_data(
        self,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager,
        sample_header_data
    ):
        """Test fetching claim header data."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                # Mock API response
                mock_rest_client.fetch_data.return_value = {
                    'data': sample_header_data,
                    'pagination': {'has_next': False}
                }
                
                result = exporter._fetch_claim_header_data()
                
                assert len(result) == 2
                assert result[0]['claim_number'] == 'CLM001'
    
    def test_fetch_claim_header_data_pagination(
        self,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager
    ):
        """Test fetching claim header data with pagination."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                # Mock paginated API responses
                mock_rest_client.fetch_data.side_effect = [
                    {
                        'data': [{'claim_number': 'CLM001'}],
                        'pagination': {'has_next': True}
                    },
                    {
                        'data': [{'claim_number': 'CLM002'}],
                        'pagination': {'has_next': False}
                    }
                ]
                
                result = exporter._fetch_claim_header_data()
                
                assert len(result) == 2
                assert result[0]['claim_number'] == 'CLM001'
                assert result[1]['claim_number'] == 'CLM002'
    
    def test_fetch_claim_detail_data(
        self,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager,
        sample_detail_data
    ):
        """Test fetching claim detail data."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                # Mock API response
                mock_rest_client.fetch_data.return_value = {
                    'data': sample_detail_data,
                    'pagination': {'has_next': False}
                }
                
                result = exporter._fetch_claim_detail_data()
                
                assert len(result) == 2
                assert result[0]['claim_number'] == 'CLM001'
    
    def test_upload_to_s3(
        self,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager
    ):
        """Test uploading file to S3."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'S3_BUCKET': 'test-bucket'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                s3_url = exporter._upload_to_s3('/path/to/file.txt', 'medxoom/claims/file.txt')
                
                assert s3_url == 's3://test-bucket/medxoom/claims/file.txt'
                mock_s3_utils.upload_file.assert_called_once_with(
                    local_file_path='/path/to/file.txt',
                    bucket='test-bucket',
                    s3_key='medxoom/claims/file.txt'
                )
    
    def test_upload_to_s3_error(
        self,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager
    ):
        """Test S3 upload error handling."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'S3_BUCKET': 'test-bucket'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                mock_s3_utils.upload_file.side_effect = Exception("S3 upload failed")
                
                with pytest.raises(Exception, match="S3 upload failed"):
                    exporter._upload_to_s3('/path/to/file.txt', 'key')
    
    @patch('app.services.medxoom.medxoom_exporter.get_vendor_sftp_config')
    @patch('app.services.medxoom.medxoom_exporter.create_sftp_client_from_vendor_config')
    def test_upload_to_sftp_success(
        self,
        mock_sftp_client_func,
        mock_vendor_config,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager
    ):
        """Test successful SFTP upload."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                vendor_config = {
                    'secret_name': 'medxoom-sftp-secret',
                    'secret_keys': {
                        'host': 'host',
                        'username': 'username',
                        'password': 'password'
                    },
                    'sftp_settings': {
                        'host': 'sftp.example.com',
                        'remote_directory': '/in',
                        'remote_directory_prod': '/in'
                    }
                }
                
                mock_secrets_manager.return_value.get_secret.return_value = {'username': 'user', 'password': 'pass'}
                exporter.secrets_manager = mock_secrets_manager.return_value
                
                mock_sftp_client = Mock()
                mock_sftp_client.upload_file.return_value = True
                mock_sftp_client.host = 'sftp.example.com'
                mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
                mock_sftp_client.__exit__ = Mock(return_value=False)
                mock_sftp_client_func.return_value = mock_sftp_client
                
                result = exporter._upload_to_sftp('/path/file.txt', 'file.txt', vendor_config)
                
                assert result['sftp_uploaded'] is True
                assert result['sftp_remote_path'] == '/in/file.txt'
                mock_sftp_client.upload_file.assert_called_once()
    
    @patch('app.services.medxoom.medxoom_exporter.get_vendor_sftp_config')
    def test_upload_to_sftp_no_config(
        self,
        mock_vendor_config,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager
    ):
        """Test SFTP upload with no config."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                result = exporter._upload_to_sftp('/path/file.txt', 'file.txt', None)
                
                assert result is None
    
    @patch('app.services.medxoom.medxoom_exporter.get_vendor_sftp_config')
    @patch('app.services.medxoom.medxoom_exporter.create_sftp_client_from_vendor_config')
    def test_upload_to_sftp_error(
        self,
        mock_sftp_client_func,
        mock_vendor_config,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager
    ):
        """Test SFTP upload error handling."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                vendor_config = {
                    'secret_name': 'medxoom-sftp-secret',
                    'secret_keys': {
                        'host': 'host',
                        'username': 'username',
                        'password': 'password'
                    },
                    'sftp_settings': {
                        'host': 'sftp.example.com',
                        'remote_directory': '/in',
                        'remote_directory_prod': '/in'
                    }
                }
                
                mock_secrets_manager.return_value.get_secret.return_value = {'username': 'user', 'password': 'pass'}
                exporter.secrets_manager = mock_secrets_manager.return_value
                
                mock_sftp_client_func.side_effect = Exception("SFTP connection failed")
                
                result = exporter._upload_to_sftp('/path/file.txt', 'file.txt', vendor_config)
                
                assert result['sftp_uploaded'] is False
                assert 'SFTP connection failed' in result['sftp_error']
    
    @patch('app.services.medxoom.medxoom_exporter.get_vendor_sftp_config')
    def test_validate_vendor_config_success(
        self,
        mock_vendor_config_func,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager
    ):
        """Test successful vendor config validation."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                mock_vendor_config_func.return_value = {
                    'secret_name': 'qualexa/sftp/medxoom/config',
                    'secret_keys': {
                        'host': 'host',
                        'username': 'username',
                        'password': 'password'
                    },
                    'sftp_settings': {
                        'host': 'sftp.example.com'
                    }
                }
                
                result = exporter._validate_vendor_config('medxoom')
                
                assert result is not None
                assert 'sftp_settings' in result
                assert 'secret_name' in result
                assert 'secret_keys' in result
    
    @patch('app.services.medxoom.medxoom_exporter.get_vendor_sftp_config')
    def test_validate_vendor_config_no_config(
        self,
        mock_vendor_config_func,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager
    ):
        """Test vendor config validation with no config."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                mock_vendor_config_func.return_value = None
                
                result = exporter._validate_vendor_config('medxoom')
                
                assert result is None
    
    def test_create_error_result(
        self,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager
    ):
        """Test error result creation."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                start_time = datetime.now()
                result = exporter._create_error_result("Test error message", start_time)
                
                assert result['success'] is False
                assert 'Test error message' in result['errors']
                assert 'processing_time' in result
    
    def test_export_files_api_error(
        self,
        mock_rest_client,
        mock_s3_utils,
        mock_secrets_manager
    ):
        """Test export handles API errors."""
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            with patch('app.services.medxoom.medxoom_exporter.MedxoomFileGenerator'):
                exporter = MedxoomExporter()
                
                mock_rest_client.fetch_data.side_effect = Exception("API connection failed")
                
                result = exporter.export_files()
                
                assert result['success'] is False
                assert 'Medxoom export failed' in result['errors'][0]
                assert 'API connection failed' in result['errors'][0]
