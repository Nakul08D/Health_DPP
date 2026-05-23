"""
Unit tests for Sunfire export job.
"""
import os
import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

from app.jobs.sunfire_export import run_sunfire_export, parse_arguments, main


class TestSunfireExportJob:
    """Test cases for Sunfire export job."""
    
    @pytest.fixture
    def mock_exporter(self):
        """Mock SunfireExporter."""
        with patch('app.jobs.sunfire_export.SunfireExporter') as mock:
            yield mock.return_value
    
    def test_run_sunfire_export_success(self, mock_exporter):
        """Test successful Sunfire export run."""
        mock_exporter.export_files.return_value = {
            'success': True,
            'provider_records': 100,
            'provider_filename': 'test_file.txt',
            's3_url': 's3://bucket/test_file.txt',
            'sftp_result': {
                'sftp_uploaded': True,
                'sftp_remote_path': '/inbound/test_file.txt'
            }
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            result = run_sunfire_export(contract_id='H8879')
            
            assert result['success'] is True
            assert result['provider_records'] == 100
            mock_exporter.export_files.assert_called_once_with(
                contract_id='H8879',
                date_from=None,
                date_to=None
            )
    
    def test_run_sunfire_export_with_dates(self, mock_exporter):
        """Test Sunfire export with date filtering."""
        mock_exporter.export_files.return_value = {
            'success': True,
            'provider_records': 50
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            result = run_sunfire_export(
                contract_id='H8879',
                date_from='2024-01-01',
                date_to='2024-12-31'
            )
            
            assert result['success'] is True
            mock_exporter.export_files.assert_called_once_with(
                contract_id='H8879',
                date_from='2024-01-01',
                date_to='2024-12-31'
            )
    
    def test_run_sunfire_export_failure(self, mock_exporter):
        """Test failed Sunfire export run."""
        mock_exporter.export_files.return_value = {
            'success': False,
            'errors': ['API connection failed', 'SFTP upload failed']
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            result = run_sunfire_export(contract_id='H8879')
            
            assert result['success'] is False
            assert len(result['errors']) == 2
    
    def test_run_sunfire_export_exception(self, mock_exporter):
        """Test Sunfire export with exception."""
        mock_exporter.export_files.side_effect = Exception("Unexpected error")
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            result = run_sunfire_export(contract_id='H8879')
            
            assert result['success'] is False
            assert 'Unexpected error' in result['errors'][0]
            assert 'job_timestamp' in result
            assert 'contract_id' in result
    
    def test_run_sunfire_export_default_contract(self, mock_exporter):
        """Test Sunfire export with default contract ID."""
        mock_exporter.export_files.return_value = {'success': True}
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            result = run_sunfire_export()
            
            mock_exporter.export_files.assert_called_once()
            call_args = mock_exporter.export_files.call_args
            assert call_args[1]['contract_id'] == 'H8879'
    
    def test_parse_arguments_default(self):
        """Test argument parsing with defaults."""
        with patch('sys.argv', ['sunfire_export.py']):
            with patch.dict(os.environ, {'CONTRACT_ID': 'H8879'}):
                args = parse_arguments()
                
                assert args.contract_id == 'H8879'
                assert args.date_from is None
                assert args.date_to is None
    
    def test_parse_arguments_with_contract_id(self):
        """Test argument parsing with contract ID."""
        with patch('sys.argv', ['sunfire_export.py', '--contract_id', 'TEST123']):
            args = parse_arguments()
            
            assert args.contract_id == 'TEST123'
    
    def test_parse_arguments_with_dates(self):
        """Test argument parsing with date parameters."""
        with patch('sys.argv', [
            'sunfire_export.py',
            '--contract_id', 'H8879',
            '--date_from', '2024-01-01',
            '--date_to', '2024-12-31'
        ]):
            args = parse_arguments()
            
            assert args.contract_id == 'H8879'
            assert args.date_from == '2024-01-01'
            assert args.date_to == '2024-12-31'
    
    def test_main_success(self, mock_exporter):
        """Test main function with successful export."""
        mock_exporter.export_files.return_value = {
            'success': True,
            'provider_records': 100,
            'provider_filename': 'test_file.txt',
            'processing_time': 45.2,
            's3_url': 's3://bucket/test_file.txt',
            'sftp_result': {
                'sftp_uploaded': True,
                'sftp_remote_path': '/inbound/test_file.txt'
            }
        }
        
        with patch('sys.argv', ['sunfire_export.py', '--contract_id', 'H8879']):
            with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
                exit_code = main()
                
                assert exit_code == 0
    
    def test_main_failure(self, mock_exporter):
        """Test main function with failed export."""
        mock_exporter.export_files.return_value = {
            'success': False,
            'errors': ['API error', 'SFTP error']
        }
        
        with patch('sys.argv', ['sunfire_export.py', '--contract_id', 'H8879']):
            with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
                exit_code = main()
                
                assert exit_code == 1
    
    def test_main_with_dates(self, mock_exporter):
        """Test main function with date parameters."""
        mock_exporter.export_files.return_value = {
            'success': True,
            'provider_records': 50,
            'provider_filename': 'test_file.txt',
            'processing_time': 30.5
        }
        
        with patch('sys.argv', [
            'sunfire_export.py',
            '--contract_id', 'H8879',
            '--date_from', '2024-01-01',
            '--date_to', '2024-12-31'
        ]):
            with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
                exit_code = main()
                
                assert exit_code == 0
                mock_exporter.export_files.assert_called_once_with(
                    contract_id='H8879',
                    date_from='2024-01-01',
                    date_to='2024-12-31'
                )
    
    def test_main_exception(self, mock_exporter):
        """Test main function with exception."""
        mock_exporter.export_files.side_effect = Exception("Crash")
        
        with patch('sys.argv', ['sunfire_export.py', '--contract_id', 'H8879']):
            with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
                exit_code = main()
                
                assert exit_code == 1
    
    def test_main_local_environment(self, mock_exporter):
        """Test main function in local environment."""
        mock_exporter.export_files.return_value = {
            'success': True,
            'provider_records': 75,
            'provider_filename': 'test_file.txt',
            'local_provider_file': './sunfire_output/test_file.txt',
            'is_local_env': True,
            'processing_time': 25.0
        }
        
        with patch('sys.argv', ['sunfire_export.py', '--contract_id', 'H8879']):
            with patch.dict(os.environ, {
                'COREAPI_BASE_URL': 'https://api.example.com',
                'API_ENV': 'local'
            }):
                exit_code = main()
                
                assert exit_code == 0
    
    def test_run_sunfire_export_logs_results(self, mock_exporter):
        """Test that run_sunfire_export logs results correctly."""
        mock_exporter.export_files.return_value = {
            'success': True,
            'provider_records': 100,
            'provider_filename': 'test_file.txt'
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            with patch('app.jobs.sunfire_export.logger') as mock_logger:
                result = run_sunfire_export(contract_id='H8879')
                
                assert mock_logger.info.called
                assert result['success'] is True
    
    def test_run_sunfire_export_logs_errors(self, mock_exporter):
        """Test that run_sunfire_export logs errors correctly."""
        mock_exporter.export_files.return_value = {
            'success': False,
            'errors': ['Test error 1', 'Test error 2']
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            with patch('app.jobs.sunfire_export.logger') as mock_logger:
                result = run_sunfire_export(contract_id='H8879')
                
                assert mock_logger.error.called
                assert result['success'] is False
