import unittest
from unittest.mock import Mock, patch, MagicMock
import sys
from pathlib import Path

# Add the app directory to the Python path for testing
sys.path.append(str(Path(__file__).parent.parent))

from app.services.sqs_job_dispatcher import SQSJobDispatcher


class TestSQSJobDispatcherAMPS(unittest.TestCase):
    """Test cases for SQS Job Dispatcher AMPS functionality"""

    def setUp(self):
        """Set up test fixtures"""
        with patch('app.services.sqs_job_dispatcher.get_logger'):
            self.dispatcher = SQSJobDispatcher()
        
        self.sample_amps_message = {
            "job_type": "amps_eligibility_export",
            "job_id": "amps_test_20240101_120000",
            "parameters": {
                "effective_date_from": "2024-01-01",
                "effective_date_to": "2024-12-31",
                "term_date_from": "2024-06-01",
                "limit": 1000,
                "output_dir": "test/output/amps"
            }
        }

    def test_amps_job_in_registry(self):
        """Test that AMPS job is registered"""
        available_jobs = self.dispatcher.get_available_job_types()
        self.assertIn('amps_eligibility_export', available_jobs)

    @patch('app.services.sqs_job_dispatcher.run_amps_eligibility_export')
    def test_handle_amps_eligibility_export_success_int_return(self, mock_run_amps):
        """Test AMPS eligibility export handler with integer return (success)"""
        mock_run_amps.return_value = 0  # Success exit code
        
        result = self.dispatcher._handle_amps_eligibility_export(self.sample_amps_message)
        
        self.assertTrue(result['success'])
        self.assertEqual(result['job_type'], 'amps_eligibility_export')
        self.assertEqual(result['exit_code'], 0)
        self.assertEqual(result['output_dir'], 'test/output/amps')
        self.assertIn('effective_date_from', result['api_params'])
        self.assertIn('effective_date_to', result['api_params'])
        self.assertEqual(result['date_filters']['effective_date_from'], '2024-01-01')

    @patch('app.services.sqs_job_dispatcher.run_amps_eligibility_export')
    def test_handle_amps_eligibility_export_failure_int_return(self, mock_run_amps):
        """Test AMPS eligibility export handler with integer return (failure)"""
        mock_run_amps.return_value = 1  # Failure exit code
        
        result = self.dispatcher._handle_amps_eligibility_export(self.sample_amps_message)
        
        self.assertFalse(result['success'])
        self.assertEqual(result['job_type'], 'amps_eligibility_export')
        self.assertEqual(result['exit_code'], 1)

    @patch('app.services.sqs_job_dispatcher.run_amps_eligibility_export')
    def test_handle_amps_eligibility_export_bool_return_true(self, mock_run_amps):
        """Test AMPS eligibility export handler with integer return (success)"""
        # Mock the AMPS job to return 0 (success) - job now returns integers
        mock_run_amps.return_value = 0
        
        # Test the handler
        result = self.dispatcher._handle_amps_eligibility_export(self.sample_amps_message)
        
        # Verify the response structure
        self.assertTrue(result['success'])
        self.assertEqual(result['job_type'], 'amps_eligibility_export')
        self.assertEqual(result['exit_code'], 0)
        self.assertIn('api_params', result)
        self.assertIn('date_filters', result)

    @patch('app.services.sqs_job_dispatcher.run_amps_eligibility_export')
    def test_handle_amps_eligibility_export_bool_return_false(self, mock_run_amps):
        """Test AMPS eligibility export handler with integer return (failure)"""
        # Mock the AMPS job to return 1 (failure) - job now returns integers
        mock_run_amps.return_value = 1
        
        # Test the handler
        result = self.dispatcher._handle_amps_eligibility_export(self.sample_amps_message)
        
        # Verify the response structure
        self.assertFalse(result['success'])
        self.assertEqual(result['job_type'], 'amps_eligibility_export')
        self.assertEqual(result['exit_code'], 1)
        self.assertIn('api_params', result)
        self.assertIn('date_filters', result)

    @patch('app.services.sqs_job_dispatcher.run_amps_eligibility_export')
    def test_handle_amps_eligibility_export_exception(self, mock_run_amps):
        """Test AMPS eligibility export handler with exception"""
        mock_run_amps.side_effect = Exception("Test exception")
        
        result = self.dispatcher._handle_amps_eligibility_export(self.sample_amps_message)
        
        self.assertFalse(result['success'])
        self.assertEqual(result['job_type'], 'amps_eligibility_export')
        self.assertIn('errors', result)
        self.assertIn('Test exception', result['errors'][0])

    @patch('app.services.sqs_job_dispatcher.run_amps_eligibility_export')
    def test_handle_amps_eligibility_export_no_parameters(self, mock_run_amps):
        """Test AMPS eligibility export handler with no parameters"""
        mock_run_amps.return_value = 0
        
        message_without_params = {
            "job_type": "amps_eligibility_export",
            "job_id": "amps_test_20240101_120000"
        }
        
        result = self.dispatcher._handle_amps_eligibility_export(message_without_params)
        
        self.assertTrue(result['success'])
        self.assertEqual(result['job_type'], 'amps_eligibility_export')
        self.assertEqual(result['output_dir'], 'app/output/amps_eligibility')  # Default
        self.assertEqual(result['api_params'], {})
        self.assertEqual(result['date_filters'], {})

    @patch('app.services.sqs_job_dispatcher.run_amps_eligibility_export')
    def test_handle_amps_eligibility_export_limit_enforcement(self, mock_run_amps):
        """Test AMPS eligibility export handler enforces API limit maximum"""
        mock_run_amps.return_value = 0
        
        message_with_high_limit = {
            "job_type": "amps_eligibility_export",
            "job_id": "amps_test_20240101_120000",
            "parameters": {
                "limit": 15000  # Exceeds API maximum of 10000
            }
        }
        
        result = self.dispatcher._handle_amps_eligibility_export(message_with_high_limit)
        
        self.assertTrue(result['success'])
        self.assertEqual(result['api_params']['limit'], 10000)  # Should be capped

    @patch('app.services.sqs_job_dispatcher.run_amps_eligibility_export')
    def test_dispatch_job_amps_success(self, mock_run_amps):
        """Test dispatching AMPS job through main dispatcher"""
        mock_run_amps.return_value = 0
        
        result = self.dispatcher.dispatch_job(self.sample_amps_message)
        
        self.assertTrue(result['success'])
        self.assertEqual(result['job_type'], 'amps_eligibility_export')
        self.assertIn('start_time', result)
        self.assertIn('end_time', result)


if __name__ == '__main__':
    unittest.main()
