"""
Unit tests for Medxoom export job.
"""
import pytest
import os
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

from app.jobs.medxoom_export import run_medxoom_export, parse_arguments, main


class TestMedxoomExportJob:
    """Test cases for Medxoom export job function."""
    
    @patch('app.jobs.medxoom_export.MedxoomExporter')
    def test_run_medxoom_export_success(self, mock_exporter_class):
        """Test successful Medxoom export."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter
        
        mock_exporter.export_files.return_value = {
            'success': True,
            'header_records': 100,
            'detail_records': 250,
            'header_filename': 'MX_Claim_Header_20260131_230000.txt',
            'detail_filename': 'MX_Claim_Detail_20260131_230000.txt',
            'processing_time': 45.2
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            result = run_medxoom_export()
        
        assert result['success'] is True
        assert result['header_records'] == 100
        assert result['detail_records'] == 250
        mock_exporter.export_files.assert_called_once()
    
    @patch('app.jobs.medxoom_export.MedxoomExporter')
    def test_run_medxoom_export_with_parameters(self, mock_exporter_class):
        """Test Medxoom export with contract and date parameters."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter
        
        mock_exporter.export_files.return_value = {
            'success': True,
            'header_records': 50,
            'detail_records': 125,
            'contract_id': 'CONTRACT123',
            'date_from': '2024-01-01',
            'date_to': '2024-01-31'
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            result = run_medxoom_export(
                contract_id='CONTRACT123',
                date_from='2024-01-01',
                date_to='2024-01-31'
            )
        
        assert result['success'] is True
        assert result['contract_id'] == 'CONTRACT123'
        mock_exporter.export_files.assert_called_once_with(
            contract_id='CONTRACT123',
            date_from='2024-01-01',
            date_to='2024-01-31'
        )
    
    @patch('app.jobs.medxoom_export.MedxoomExporter')
    def test_run_medxoom_export_failure(self, mock_exporter_class):
        """Test Medxoom export failure."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter
        
        mock_exporter.export_files.side_effect = Exception("Export failed")
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            result = run_medxoom_export()
        
        assert result['success'] is False
        assert 'Export failed' in result['errors'][0]
    
    @patch('app.jobs.medxoom_export.MedxoomExporter')
    def test_run_medxoom_export_no_data(self, mock_exporter_class):
        """Test Medxoom export with no data."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter
        
        mock_exporter.export_files.return_value = {
            'success': False,
            'errors': ['No claim header data found for specified filters'],
            'header_records': 0,
            'detail_records': 0
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            result = run_medxoom_export()
        
        assert result['success'] is False
        assert 'errors' in result


class TestMedxoomExportJobArguments:
    """Test cases for command-line argument parsing."""
    
    def test_parse_arguments_no_args(self):
        """Test parsing with no arguments."""
        with patch('sys.argv', ['medxoom_export.py']):
            args = parse_arguments()
        
        assert args.contract_id is None
        assert args.date_from is None
        assert args.date_to is None
    
    def test_parse_arguments_with_contract_id(self):
        """Test parsing with contract ID."""
        with patch('sys.argv', ['medxoom_export.py', '--contract_id', 'CONTRACT123']):
            args = parse_arguments()
        
        assert args.contract_id == 'CONTRACT123'
    
    def test_parse_arguments_with_date_range(self):
        """Test parsing with date range."""
        with patch('sys.argv', [
            'medxoom_export.py',
            '--date_from', '2024-01-01',
            '--date_to', '2024-01-31'
        ]):
            args = parse_arguments()
        
        assert args.date_from == '2024-01-01'
        assert args.date_to == '2024-01-31'
    
    def test_parse_arguments_all_parameters(self):
        """Test parsing with all parameters."""
        with patch('sys.argv', [
            'medxoom_export.py',
            '--contract_id', 'CONTRACT123',
            '--date_from', '2024-01-01',
            '--date_to', '2024-01-31'
        ]):
            args = parse_arguments()
        
        assert args.contract_id == 'CONTRACT123'
        assert args.date_from == '2024-01-01'
        assert args.date_to == '2024-01-31'


class TestMedxoomExportJobMain:
    """Test cases for main function."""
    
    @patch('app.jobs.medxoom_export.run_medxoom_export')
    @patch('app.jobs.medxoom_export.parse_arguments')
    def test_main_success(self, mock_parse_args, mock_run_export):
        """Test successful main execution."""
        mock_args = Mock()
        mock_args.contract_id = None
        mock_args.date_from = None
        mock_args.date_to = None
        mock_parse_args.return_value = mock_args
        
        mock_run_export.return_value = {
            'success': True,
            'header_records': 100,
            'detail_records': 250
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            exit_code = main()
        
        assert exit_code == 0
        mock_run_export.assert_called_once_with(
            contract_id=None,
            date_from=None,
            date_to=None
        )
    
    @patch('app.jobs.medxoom_export.run_medxoom_export')
    @patch('app.jobs.medxoom_export.parse_arguments')
    def test_main_with_parameters(self, mock_parse_args, mock_run_export):
        """Test main execution with parameters."""
        mock_args = Mock()
        mock_args.contract_id = 'CONTRACT123'
        mock_args.date_from = '2024-01-01'
        mock_args.date_to = '2024-01-31'
        mock_parse_args.return_value = mock_args
        
        mock_run_export.return_value = {
            'success': True,
            'contract_id': 'CONTRACT123',
            'header_records': 50,
            'detail_records': 125
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            exit_code = main()
        
        assert exit_code == 0
        mock_run_export.assert_called_once_with(
            contract_id='CONTRACT123',
            date_from='2024-01-01',
            date_to='2024-01-31'
        )
    
    @patch('app.jobs.medxoom_export.run_medxoom_export')
    @patch('app.jobs.medxoom_export.parse_arguments')
    def test_main_failure(self, mock_parse_args, mock_run_export):
        """Test main execution failure."""
        mock_args = Mock()
        mock_args.contract_id = None
        mock_args.date_from = None
        mock_args.date_to = None
        mock_parse_args.return_value = mock_args
        
        mock_run_export.return_value = {
            'success': False,
            'errors': ['Export failed']
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            exit_code = main()
        
        assert exit_code == 1
    
    @patch('app.jobs.medxoom_export.run_medxoom_export')
    @patch('app.jobs.medxoom_export.parse_arguments')
    def test_main_exception_handling(self, mock_parse_args, mock_run_export):
        """Test main exception handling."""
        mock_args = Mock()
        mock_args.contract_id = None
        mock_args.date_from = None
        mock_args.date_to = None
        mock_parse_args.return_value = mock_args
        
        mock_run_export.side_effect = Exception("Unexpected error")
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            exit_code = main()
        
        assert exit_code == 1


class TestMedxoomExportJobIntegration:
    """Integration tests for Medxoom export job."""
    
    @patch('app.jobs.medxoom_export.MedxoomExporter')
    def test_full_export_workflow(self, mock_exporter_class):
        """Test complete export workflow."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter
        
        mock_exporter.export_files.return_value = {
            'success': True,
            'export_timestamp': '2024-03-15T10:30:00',
            'contract_id': None,
            'date_from': None,
            'date_to': None,
            'header_records': 100,
            'detail_records': 250,
            'header_filename': 'MX_Claim_Header_20240315_103000.txt',
            'detail_filename': 'MX_Claim_Detail_20240315_103000.txt',
            'header_s3_url': 's3://bucket/medxoom/claims/header.txt',
            'detail_s3_url': 's3://bucket/medxoom/claims/detail.txt',
            'sftp_uploaded': True,
            'sftp_header_path': '/upload/MX_Claim_Header_20240315_103000.txt',
            'sftp_detail_path': '/upload/MX_Claim_Detail_20240315_103000.txt',
            'processing_time': 45.2
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            result = run_medxoom_export()
        
        assert result['success'] is True
        assert result['header_records'] == 100
        assert result['detail_records'] == 250
        assert 'header_s3_url' in result
        assert 'detail_s3_url' in result
        assert result['sftp_uploaded'] is True
        assert result['processing_time'] == 45.2
    
    @patch('app.jobs.medxoom_export.MedxoomExporter')
    def test_export_with_date_filtering(self, mock_exporter_class):
        """Test export with date range filtering."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter
        
        mock_exporter.export_files.return_value = {
            'success': True,
            'date_from': '2024-01-01',
            'date_to': '2024-01-31',
            'header_records': 25,
            'detail_records': 75,
            'header_filename': 'MX_Claim_Header_20240315_103000.txt',
            'detail_filename': 'MX_Claim_Detail_20240315_103000.txt'
        }
        
        with patch.dict(os.environ, {'COREAPI_BASE_URL': 'https://api.example.com'}):
            result = run_medxoom_export(
                date_from='2024-01-01',
                date_to='2024-01-31'
            )
        
        assert result['success'] is True
        assert result['date_from'] == '2024-01-01'
        assert result['date_to'] == '2024-01-31'
        assert result['header_records'] < 100  # Filtered results
    
    @patch('app.jobs.medxoom_export.MedxoomExporter')
    def test_export_local_mode(self, mock_exporter_class):
        """Test export in local mode."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter
        
        mock_exporter.export_files.return_value = {
            'success': True,
            'header_records': 100,
            'detail_records': 250,
            'header_filename': 'MX_Claim_Header_20240315_103000.txt',
            'detail_filename': 'MX_Claim_Detail_20240315_103000.txt',
            'local_header_file': './medxoom_output/MX_Claim_Header_20240315_103000.txt',
            'local_detail_file': './medxoom_output/MX_Claim_Detail_20240315_103000.txt',
            'processing_time': 25.5
        }
        
        with patch.dict(os.environ, {
            'COREAPI_BASE_URL': 'https://api.example.com',
            'API_ENV': 'local'
        }):
            result = run_medxoom_export()
        
        assert result['success'] is True
        assert 'local_header_file' in result
        assert 'local_detail_file' in result
        assert 'header_s3_url' not in result  # No S3 in local mode
