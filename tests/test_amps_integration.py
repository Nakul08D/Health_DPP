import unittest
from unittest.mock import Mock, patch, MagicMock
import sys
import json
import tempfile
import shutil
from pathlib import Path

# Add the app directory to the Python path for testing
sys.path.append(str(Path(__file__).parent.parent))

from app.services.amps_eligibility_service import AMPSEligibilityService
from app.jobs.amps_eligibility_job import main as amps_job_main
from app.services.sqs_job_dispatcher import SQSJobDispatcher


class TestAMPSIntegration(unittest.TestCase):
    """Integration tests for AMPS eligibility functionality"""

    def setUp(self):
        """Set up test fixtures"""
        self.test_dir = tempfile.mkdtemp()
        
        self.mock_layout_config = {
            "file_name_pattern": "QXA_Eligibility_{timestamp}.txt",
            "delimiter": "|",
            "has_header": True,
            "headers": ["MEMBER ID", "MEMBER TYPE", "FIRST NAME", "LAST NAME"],
            "field_mappings": {
                "MEMBER ID": {"source": "member_id", "required": True},
                "MEMBER TYPE": {"source": "member_type", "required": True, "default": "P"},
                "FIRST NAME": {"source": "first_name", "required": True},
                "LAST NAME": {"source": "last_name", "required": True}
            },
            "file_config": {
                "production_pattern": "QXA_Eligibility_{timestamp}.txt",
                "test_pattern": "QXA_Eligibility_TEST_{timestamp}.txt"
            }
        }

    def tearDown(self):
        """Clean up test fixtures"""
        shutil.rmtree(self.test_dir, ignore_errors=True)

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open')
    def test_end_to_end_file_generation(self, mock_open, mock_getenv):
        """Test end-to-end file generation process"""
        mock_getenv.return_value = 'local'
        mock_open.return_value.__enter__.return_value.read.return_value = json.dumps(self.mock_layout_config)
        
        with patch('app.services.amps_eligibility_service.RestClient') as mock_rest_client, \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            # Mock API response
            mock_rest_client.return_value.fetch_data.return_value = {
                'data': [{'member_id': '123', 'member_type': 'P', 'first_name': 'John', 'last_name': 'Doe'}],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 1}
            }
            
            service = AMPSEligibilityService()
            
            with patch.object(service, 'generate_txt_file', return_value='test_file.txt') as mock_generate:
                success = service.process_eligibility_file(output_dir=self.test_dir)
                
                self.assertTrue(success)
                mock_generate.assert_called_once()

    @patch('app.jobs.amps_eligibility_job.os.getenv')
    @patch('app.jobs.amps_eligibility_job.AMPSEligibilityService')
    def test_job_execution_integration(self, mock_service_class, mock_getenv):
        """Test job execution integration"""
        mock_getenv.return_value = 'local'
        
        # Mock service
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        with patch('sys.argv', ['amps_eligibility_job.py']):
            result = amps_job_main()
            
        self.assertEqual(result, 0)
        mock_service.process_eligibility_file.assert_called_once()

    @patch('app.services.sqs_job_dispatcher.run_amps_eligibility_export')
    def test_sqs_dispatcher_integration(self, mock_run_amps):
        """Test SQS dispatcher integration with AMPS job"""
        mock_run_amps.return_value = 0
        
        with patch('app.services.sqs_job_dispatcher.get_logger'):
            dispatcher = SQSJobDispatcher()
            
            message = {
                'job_type': 'amps_eligibility_export',
                'job_id': 'test_job_123',
                'parameters': {
                    'effective_date_from': '2024-01-01',
                    'limit': 1000
                }
            }
            
            result = dispatcher.dispatch_job(message)
            
            self.assertTrue(result['success'])
            self.assertEqual(result['job_type'], 'amps_eligibility_export')
            mock_run_amps.assert_called_once()

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open')
    def test_date_filtering_integration(self, mock_open, mock_getenv):
        """Test date filtering integration"""
        mock_getenv.return_value = 'local'
        mock_open.return_value.__enter__.return_value.read.return_value = json.dumps(self.mock_layout_config)
        
        with patch('app.services.amps_eligibility_service.RestClient') as mock_rest_client, \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            # Mock API response
            mock_rest_client.return_value.fetch_data.return_value = {
                'data': [],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 0}
            }
            
            service = AMPSEligibilityService()
            
            # Test with date filters
            params = {
                'effective_date_from': '2024-01-01',
                'effective_date_to': '2024-12-31'
            }
            
            with patch.object(service, '_generate_empty_file_with_headers', return_value='empty_file.txt'):
                success = service.process_eligibility_file(api_params=params, output_dir=self.test_dir)
                
                self.assertTrue(success)
                
                # Verify API was called with date filters
                call_args = mock_rest_client.return_value.fetch_data.call_args
                self.assertIn('effective_date_from', call_args[1]['params'])
                self.assertEqual(call_args[1]['params']['effective_date_from'], '2024-01-01')

    def test_vendor_config_integration(self):
        """Test vendor configuration integration"""
        from app.config.vendor_sftp_config import get_vendor_sftp_config
        
        # Test AMPS vendor config exists
        amps_config = get_vendor_sftp_config('amps')
        self.assertIsNotNone(amps_config)
        self.assertIn('secret_name', amps_config)
        self.assertIn('sftp_settings', amps_config)
        self.assertEqual(amps_config['secret_name'], 'advancepricing-cred')


if __name__ == '__main__':
    unittest.main()
