"""
Tests for MEA Reveleer export job.
"""

import pytest
import os
from unittest.mock import Mock, patch
from datetime import datetime, date

from app.jobs.mea_reveleer_export import (
    run_mea_reveleer_export,
    health_check_mea_reveleer
)


class TestMEAReveleerExport:
    """Test cases for MEA Reveleer export job."""
    
    @patch.dict('os.environ', {'COREAPI_BASE_URL': 'http://test-api.com'})
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_run_mea_reveleer_export_success(self, mock_exporter_class):
        """Test successful MEA Reveleer export job."""
        # Mock exporter instance and result
        mock_exporter = Mock()
        mock_exporter.export_enrollments.return_value = {
            'success': True,
            'records_exported': 5,
            'filename': 'test_file.dat',
            's3_url': 's3://bucket/test_file.dat',
            'sftp_uploaded': True,
            'sftp_remote_path': '/uploads/test_file.dat',
            'warnings': []
        }
        mock_exporter_class.return_value = mock_exporter
        
        result = run_mea_reveleer_export()
        
        assert result['success'] is True
        assert result['records_exported'] == 5
        assert result['filename'] == 'test_file.dat'
        
        # Verify exporter was called with correct parameters
        mock_exporter.export_enrollments.assert_called_once_with(
            contract_id='H8879',  # REVELEER_PLAN_ID
            vendor_name='Reveleer'
        )

    @patch.dict('os.environ', {'COREAPI_BASE_URL': 'http://test-api.com'})
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_run_mea_reveleer_export_with_warnings(self, mock_exporter_class):
        """Test MEA export job with warnings."""
        mock_exporter = Mock()
        mock_exporter.export_enrollments.return_value = {
            'success': True,
            'records_exported': 3,
            'filename': 'test_file.dat',
            's3_url': 's3://bucket/test_file.dat',
            'sftp_uploaded': False,  # SFTP failed
            'warnings': ['SFTP upload failed', 'Invalid record skipped']
        }
        mock_exporter_class.return_value = mock_exporter
        
        result = run_mea_reveleer_export()
        
        assert result['success'] is True
        assert len(result['warnings']) == 2
    
    @patch.dict('os.environ', {'COREAPI_BASE_URL': 'http://test-api.com'})
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_run_mea_reveleer_export_failure(self, mock_exporter_class):
        """Test MEA export job failure."""
        mock_exporter = Mock()
        mock_exporter.export_enrollments.return_value = {
            'success': False,
            'errors': ['Database connection failed', 'Invalid configuration']
        }
        mock_exporter_class.return_value = mock_exporter
        
        result = run_mea_reveleer_export()
        
        assert result['success'] is False
        assert len(result['errors']) == 2
    
    @patch.dict('os.environ', {'COREAPI_BASE_URL': 'http://test-api.com'})
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_run_mea_reveleer_export_exception(self, mock_exporter_class):
        """Test MEA export job with exception."""
        mock_exporter_class.side_effect = Exception('Unexpected error')
        
        result = run_mea_reveleer_export()
        
        assert result['success'] is False
        assert len(result['errors']) == 1
        assert 'Unexpected error' in result['errors'][0]
        assert 'vendor_name' in result
        assert result['vendor_name'] == 'reveleer'
    
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_health_check_mea_reveleer_success(self, mock_exporter_class):
        """Test successful health check."""
        mock_exporter = Mock()
        mock_vendor_config = {
            'secret_name': 'test-secret',
            'secret_keys': {'host': 'test_host'}
        }
        mock_exporter._validate_vendor_config.return_value = mock_vendor_config
        mock_exporter.secrets_manager.get_secret.return_value = {
            'sftp_host': 'test.example.com',
            'sftp_username': 'testuser'
        }
        mock_exporter_class.return_value = mock_exporter
        
        result = health_check_mea_reveleer()
        
        assert result is True
        mock_exporter._validate_vendor_config.assert_called_once_with('reveleer', {})
        mock_exporter.secrets_manager.get_secret.assert_called_once_with('test-secret')
    
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_health_check_mea_reveleer_invalid_vendor(self, mock_exporter_class):
        """Test health check with invalid vendor configuration."""
        mock_exporter = Mock()
        mock_exporter._validate_vendor_config.return_value = None
        mock_exporter_class.return_value = mock_exporter
        
        result = health_check_mea_reveleer()
        
        assert result is False
    
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_health_check_mea_reveleer_secrets_error(self, mock_exporter_class):
        """Test health check with secrets access error."""
        mock_exporter = Mock()
        mock_vendor_config = {'secret_name': 'test-secret'}
        mock_exporter._validate_vendor_config.return_value = mock_vendor_config
        mock_exporter.secrets_manager.get_secret.return_value = {
            'error': 'Access denied'
        }
        mock_exporter_class.return_value = mock_exporter
        
        result = health_check_mea_reveleer()
        
        assert result is False
    
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_health_check_mea_reveleer_exception(self, mock_exporter_class):
        """Test health check with exception."""
        mock_exporter_class.side_effect = Exception('Initialization failed')
        
        result = health_check_mea_reveleer()
        
        assert result is False


class TestMEAReveleerExportConfiguration:
    """Test MEA Reveleer export configuration."""
    
    @patch.dict('os.environ', {
        'COREAPI_BASE_URL': 'http://custom-api.com'
    })
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_custom_api_base_url(self, mock_exporter_class):
        """Test export job with custom API base URL."""
        mock_exporter = Mock()
        mock_exporter.export_enrollments.return_value = {'success': True}
        mock_exporter_class.return_value = mock_exporter
        
        run_mea_reveleer_export()
        
        # Verify exporter was initialized with custom API URL
        mock_exporter_class.assert_called_once_with(api_base_url='http://custom-api.com')
    
    def test_constants_usage(self):
        """Test that job uses correct constants."""
        from app.constants import REVELEER_PLAN_ID
        
        assert REVELEER_PLAN_ID == 'H8879'


class TestMEAReveleerExportVersionDetection:
    """Test MEA Reveleer export version detection."""
    
    @patch('app.constants.should_use_mea_v2', return_value=True)
    @patch.dict(os.environ, {'COREAPI_BASE_URL': 'http://test-api.com', 'USE_MEA_V2': 'true'})
    @patch('app.jobs.mea_reveleer_export.logger')
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_version_logging(self, mock_exporter_class, mock_logger, mock_should_use_mea_v2):
        """Test that version is logged at job start."""
        
    @patch('app.constants.should_use_mea_v2', return_value=False)
    @patch.dict(os.environ, {'COREAPI_BASE_URL': 'http://test-api.com', 'USE_MEA_V2': 'false'})
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_run_mea_reveleer_export_v1(self, mock_exporter_class, mock_should_use_v2):
        """Test MEA Reveleer export job with v1."""
        # Mock exporter instance and result
        mock_exporter = Mock()
        mock_exporter.export_enrollments.return_value = {
            'success': True,
            'records_exported': 5,
            'filename': 'test_file.dat',
            'mea_version': '1.0',
            's3_url': 's3://bucket/test_file.dat',
            'sftp_uploaded': True,
            'sftp_remote_path': '/uploads/test_file.dat',
            'warnings': []
        }
        mock_exporter_class.return_value = mock_exporter
        
        result = run_mea_reveleer_export()
        
        assert result['success'] is True
        assert result['mea_version'] == '1.0'
    
    @patch('app.constants.should_use_mea_v2', return_value=True)
    @patch.dict(os.environ, {'COREAPI_BASE_URL': 'http://test-api.com', 'USE_MEA_V2': 'true'})
    @patch('app.jobs.mea_reveleer_export.MEAExporter')
    def test_run_mea_reveleer_export_v2(self, mock_exporter_class, mock_should_use_v2):
        """Test MEA Reveleer export job with v2."""
        mock_exporter = Mock()
        mock_exporter.export_enrollments.return_value = {
            'success': True,
            'records_exported': 3,
            'filename': 'test_file.dat', 
            'mea_version': '2.0',
            's3_url': 's3://bucket/test_file.dat',
            'warnings': []
        }
        mock_exporter_class.return_value = mock_exporter
        
        result = run_mea_reveleer_export()
        
        assert result['success'] is True
        assert result['mea_version'] == '2.0'
