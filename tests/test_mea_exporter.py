"""
Tests for MEA exporter module.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import date, datetime
import tempfile
import os

from app.services.mea.mea_exporter import MEAExporter


class TestMEAExporter:
    """Test cases for MEAExporter class."""
    
    @patch.dict(os.environ, {
        'COREAPI_BASE_URL': 'http://test-api.com',
        'API_ENV': 'development',
        'S3_BUCKET': 'test-bucket'
    })
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.S3Utils')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_mea_exporter_initialization(self, mock_secrets, mock_generator, mock_s3, mock_api_client):
        """Test MEA exporter initialization."""
        exporter = MEAExporter()
        
        assert exporter.environment == 'development'
        assert exporter.s3_bucket == 'test-bucket'
        assert exporter.file_prefix == 'T'  # Test mode
    
    @patch.dict(os.environ, {'API_ENV': 'production'})
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.S3Utils')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_mea_exporter_prod_environment(self, mock_secrets, mock_generator, mock_s3, mock_api_client):
        """Test MEA exporter in production environment."""
        exporter = MEAExporter()
        
        assert exporter.file_prefix == 'P'  # Production mode
    
    @patch('app.services.mea.mea_exporter.get_vendor_sftp_config')
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_validate_vendor_config_success(self, mock_secrets, mock_generator, mock_api_client, mock_get_config):
        """Test successful vendor configuration validation."""
        mock_config = {
            'secret_name': 'test-secret',
            'secret_keys': {'host': 'test_host'},
            'sftp_settings': {'port': 22}
        }
        mock_get_config.return_value = mock_config
        
        exporter = MEAExporter()
        result = {}
        
        config = exporter._validate_vendor_config('reveleer', result)
        
        assert config == mock_config
        assert len(result.get('errors', [])) == 0
        mock_get_config.assert_called_once_with('reveleer')
    
    @patch('app.services.mea.mea_exporter.get_vendor_sftp_config')
    @patch('app.services.mea.mea_exporter.get_supported_vendors')
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_validate_vendor_config_unsupported(self, mock_secrets, mock_generator, mock_api_client, 
                                               mock_get_vendors, mock_get_config):
        """Test vendor configuration validation with unsupported vendor."""
        mock_get_config.return_value = None
        mock_get_vendors.return_value = ['Reveleer', 'Vendor2']
        
        exporter = MEAExporter()
        result = {'errors': []}
        
        config = exporter._validate_vendor_config('unknown', result)
        
        assert config is None
        assert len(result['errors']) == 1
        assert 'Unsupported vendor' in result['errors'][0]
    
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_generate_s3_key_with_vendor(self, mock_secrets, mock_generator, mock_api_client):
        """Test S3 key generation with vendor name."""
        exporter = MEAExporter()
        
        s3_key = exporter._generate_s3_key('test_file.dat', 'reveleer')
        
        assert s3_key == 'reveleer/mea/test_file.dat'
    
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_generate_s3_key_without_vendor(self, mock_secrets, mock_generator, mock_api_client):
        """Test S3 key generation without vendor name."""
        exporter = MEAExporter()
        
        s3_key = exporter._generate_s3_key('test_file.dat', None)
        
        assert s3_key == 'mea/test_file.dat'
    
    @patch('app.services.mea.mea_exporter.create_benefit_plan_name')
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_prepare_mea_data(self, mock_secrets, mock_generator, mock_api_client, mock_create_name):
        """Test MEA data preparation."""
        enrollment_data = {
            'contract_id': 'H8879',
            'plan_id': '001',
            'premium_deducted': True,
            'other_coverage': False,
            'email_opt_in': None,
            'work_status': 'Yes',
            'spouse_work_status': 'No'
        }
        
        mock_create_name.return_value = 'H8879_001'
        
        exporter = MEAExporter()
        result = exporter._prepare_mea_data(enrollment_data)
        
        assert result['benefit_plan_name'] == 'H8879_001'
        assert result['premium_deducted'] == 'Y'
        assert result['other_coverage'] == 'N'
        assert result['email_opt_in'] == ''
        assert result['work_status'] == 'Y'
        assert result['spouse_work_status'] == 'N'


class TestMEAExportFlow:
    """Test MEA export flow integration."""
    
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_export_enrollments_no_data(self, mock_secrets, mock_generator, mock_api_client):
        """Test export when no enrollment data is found."""
        # Mock API response with no enrollments
        mock_api_instance = Mock()
        mock_api_instance.fetch_enrollments_for_export.return_value = {
            'enrollments': []
        }
        mock_api_client.return_value = mock_api_instance
        
        exporter = MEAExporter()
        result = exporter.export_enrollments(contract_id='H8879')
        
        assert result['success'] is True
        assert result['records_processed'] == 0
        assert result['records_exported'] == 0
        assert 'No enrollment records found' in result['warnings'][0]
    
    @patch.dict(os.environ, {'ENVIRONMENT': 'test', 'S3_BUCKET': 'test-bucket'})
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    @patch('app.services.mea.mea_exporter.S3Utils')
    @patch('app.services.mea.mea_exporter.get_vendor_sftp_config')
    @patch('app.services.mea.mea_exporter.create_benefit_plan_name')
    def test_export_enrollments_with_vendor_success(self, mock_create_name, mock_vendor_config, 
                                                   mock_s3_utils, mock_secrets, mock_generator, mock_api_client):
        """Test successful export with vendor SFTP upload."""
        # Mock enrollment data
        mock_enrollment = {
            'id': 1,
            'contract_id': 'H8879',
            'plan_id': '001',
            'applicant_first_name': 'John',
            'applicant_last_name': 'Doe'
        }
        
        # Mock API responses
        mock_api_instance = Mock()
        mock_api_instance.fetch_enrollments_for_export.return_value = {
            'enrollments': [mock_enrollment]
        }
        mock_api_instance.validate_enrollment_data.return_value = {'errors': []}
        mock_api_instance.update_export_status.return_value = {'success': True}
        mock_api_client.return_value = mock_api_instance
        
        # Mock vendor config
        mock_vendor_config.return_value = {
            'secret_name': 'test-secret',
            'secret_keys': {'host': 'test_host'},
            'sftp_settings': {'remote_directory': '/uploads'}
        }
        
        # Mock create benefit plan name
        mock_create_name.return_value = 'H8879_001'
        
        # Mock file generator
        mock_gen_instance = Mock()
        mock_gen_instance.generate_mea_file.return_value = ('test_file.dat', '/tmp/test_file.dat')
        mock_gen_instance.cleanup_temp_file = Mock()
        mock_generator.return_value = mock_gen_instance
        
        # Mock S3 utils
        mock_s3_instance = Mock()
        mock_s3_instance.upload_file_with_metadata.return_value = 's3://test-bucket/test_file.dat'
        mock_s3_utils.return_value = mock_s3_instance
        
        # Mock secrets manager
        mock_secrets_instance = Mock()
        mock_secrets.return_value = mock_secrets_instance
        
        exporter = MEAExporter()
        
        with patch.object(exporter, '_upload_to_sftp') as mock_upload_sftp:
            mock_upload_sftp.return_value = {
                'sftp_uploaded': True,
                'sftp_remote_path': '/uploads/test_file.dat'
            }
            
            result = exporter.export_enrollments(
                contract_id='H8879',
                vendor_name='reveleer'
            )
            
            assert result['success'] is True
            assert result['records_processed'] == 1
            assert result['records_exported'] == 1
            assert result['sftp_uploaded'] is True
            assert result['vendor_name'] == 'reveleer'
    
    @patch('app.services.mea.mea_exporter.create_sftp_client_from_vendor_config')
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_upload_to_sftp_success(self, mock_secrets_class, mock_generator, mock_api_client, mock_create_client):
        """Test successful SFTP upload."""
        # Mock SFTP client
        mock_sftp_client = Mock()
        mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
        mock_sftp_client.__exit__ = Mock(return_value=None)
        mock_sftp_client.upload_file.return_value = True
        mock_create_client.return_value = mock_sftp_client
        
        # Mock secrets manager
        mock_secrets = Mock()
        mock_secrets.get_secret.return_value = {
            'sftp_host': 'test.example.com',
            'sftp_username': 'testuser',
            'sftp_private_key': 'test_key'
        }
        
        vendor_config = {
            'secret_name': 'test-secret',
            'secret_keys': {
                'host': 'sftp_host',
                'username': 'sftp_username',
                'private_key': 'sftp_private_key'
            },
            'sftp_settings': {
                'remote_directory': '/uploads/mea'
            }
        }
        
        exporter = MEAExporter()
        exporter.secrets_manager = mock_secrets
        
        with tempfile.NamedTemporaryFile() as temp_file:
            result = exporter._upload_to_sftp(temp_file.name, 'test.dat', vendor_config)
            
            assert result['sftp_uploaded'] is True
            assert result['sftp_remote_path'] == '/uploads/mea/test.dat'
            mock_sftp_client.upload_file.assert_called_once()
    
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_upload_to_sftp_secrets_error(self, mock_secrets_class, mock_generator, mock_api_client):
        """Test SFTP upload with secrets retrieval error."""
        vendor_config = {
            'secret_name': 'test-secret',
            'secret_keys': {
                'host': 'sftp_host',
                'username': 'sftp_username',
                'private_key': 'sftp_private_key'
            },
            'sftp_settings': {
                'remote_directory': '/uploads/mea'
            }
        }
        
        mock_secrets = Mock()
        mock_secrets.get_secret.return_value = {'error': 'Secret not found'}
        
        exporter = MEAExporter()
        exporter.secrets_manager = mock_secrets
        
        with tempfile.NamedTemporaryFile() as temp_file:
            with pytest.raises(Exception):  # SFTPError should be raised
                exporter._upload_to_sftp(temp_file.name, 'test.dat', vendor_config)


class TestMEAExporterBooleanHandling:
    """Test boolean field handling in MEA exporter."""
    
    @patch('app.services.mea.mea_exporter.create_benefit_plan_name')
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_prepare_mea_data_boolean_conversions(self, mock_secrets, mock_generator, 
                                                 mock_api_client, mock_create_name):
        """Test various boolean field conversions."""
        mock_create_name.return_value = 'H8879_001'
        
        test_cases = [
            # (input_value, expected_output)
            (True, 'Y'),
            (False, 'N'),
            (None, 'N'),  # For most fields
        ]
        
        exporter = MEAExporter()
        
        for input_val, expected in test_cases:
            enrollment_data = {
                'contract_id': 'H8879',
                'plan_id': '001',
                'premium_deducted': input_val,
                'other_coverage': input_val,
                'long_term': input_val,
                'esrd': input_val,
                'state_medicaid': input_val
            }
            
            result = exporter._prepare_mea_data(enrollment_data)
            
            assert result['premium_deducted'] == expected
            assert result['other_coverage'] == expected
            assert result['long_term'] == expected
            assert result['esrd'] == expected
            assert result['state_medicaid'] == expected
    
    @patch('app.services.mea.mea_exporter.create_benefit_plan_name')
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_prepare_mea_data_work_status_conversions(self, mock_secrets, mock_generator, 
                                                     mock_api_client, mock_create_name):
        """Test work status field conversions."""
        mock_create_name.return_value = 'H8879_001'
        
        work_status_test_cases = [
            ('Yes', 'Y'),
            ('No', 'N'),
            ('yes', 'Y'),
            ('no', 'N'),
            ('Y', 'Y'),
            ('N', 'N'),
        ]
        
        exporter = MEAExporter()
        
        for input_val, expected in work_status_test_cases:
            enrollment_data = {
                'contract_id': 'H8879',
                'plan_id': '001',
                'work_status': input_val,
                'spouse_work_status': input_val
            }
            
            result = exporter._prepare_mea_data(enrollment_data)
            
            assert result['work_status'] == expected
            assert result['spouse_work_status'] == expected
    
    @patch('app.services.mea.mea_exporter.create_benefit_plan_name')
    @patch('app.services.mea.mea_exporter.EnrollmentAPIClient')
    @patch('app.services.mea.mea_exporter.MEAFileGenerator')
    @patch('app.services.mea.mea_exporter.SecretsManagerUtils')
    def test_prepare_mea_data_email_opt_in_special_case(self, mock_secrets, mock_generator, 
                                                       mock_api_client, mock_create_name):
        """Test email_opt_in field which allows empty string."""
        mock_create_name.return_value = 'H8879_001'
        
        test_cases = [
            (True, 'Y'),
            (False, 'N'),
            (None, ''),  # Special case for email_opt_in
            ('', ''),
        ]
        
        exporter = MEAExporter()
        
        for input_val, expected in test_cases:
            enrollment_data = {
                'contract_id': 'H8879',
                'plan_id': '001',
                'email_opt_in': input_val
            }
            result = exporter._prepare_mea_data(enrollment_data)
            assert result['email_opt_in'] == expected
