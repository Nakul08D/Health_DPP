import unittest
from unittest.mock import Mock, patch, MagicMock
import sys
import os
import argparse
from pathlib import Path

# Add the app directory to the Python path for testing
sys.path.append(str(Path(__file__).parent.parent))

from app.jobs.amps_eligibility_job import main, parse_arguments, validate_date_format


class TestAMPSEligibilityJob(unittest.TestCase):
    """Test cases for AMPS Eligibility Job"""

    def setUp(self):
        """Set up test fixtures"""
        self.valid_date = "2024-01-01"
        self.invalid_date = "invalid-date"
        
    def test_validate_date_format_valid(self):
        """Test valid date format validation"""
        result = validate_date_format(self.valid_date, "test_param")
        self.assertEqual(result, self.valid_date)
    
    def test_validate_date_format_invalid(self):
        """Test invalid date format validation"""
        with patch('app.jobs.amps_eligibility_job.logger') as mock_logger:
            result = validate_date_format(self.invalid_date, "test_param")
            self.assertIsNone(result)
            mock_logger.error.assert_called_once()
    
    def test_validate_date_format_none(self):
        """Test None date validation"""
        result = validate_date_format(None, "test_param")
        self.assertIsNone(result)
    
    def test_validate_date_format_empty(self):
        """Test empty date validation"""
        result = validate_date_format("", "test_param")
        self.assertIsNone(result)

    def test_parse_arguments(self):
        """Test argument parsing"""
        test_args = [
            '--effective-date-from', '2024-01-01',
            '--effective-date-to', '2024-12-31',
            '--term-date-from', '2024-06-01',
            '--term-date-to', '2024-12-31',
            '--limit', '500',
            '--output-dir', '/test/output'
        ]
        
        with patch('sys.argv', ['amps_eligibility_job.py'] + test_args):
            args = parse_arguments()
            
            self.assertEqual(args.effective_date_from, '2024-01-01')
            self.assertEqual(args.effective_date_to, '2024-12-31')
            self.assertEqual(args.term_date_from, '2024-06-01')
            self.assertEqual(args.term_date_to, '2024-12-31')
            self.assertEqual(args.limit, 500)
            self.assertEqual(args.output_dir, '/test/output')

    @patch('app.jobs.amps_eligibility_job.os.getenv')
    @patch('app.jobs.amps_eligibility_job.AMPSEligibilityService')
    @patch('app.jobs.amps_eligibility_job.logger')
    def test_main_success_local_env(self, mock_logger, mock_service_class, mock_getenv):
        """Test successful job execution in local environment"""
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'local',
            'ENV_S3_BUCKET': None,
            'LOCAL_OUTPUT_DIR': '/test/output'
        }.get(key, default)
        
        # Mock service
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        # Mock sys.argv to simulate no command line arguments
        with patch('sys.argv', ['amps_eligibility_job.py']):
            result = main()
            
        self.assertEqual(result, 0)
        mock_service.process_eligibility_file.assert_called_once()

    @patch('app.jobs.amps_eligibility_job.os.getenv')
    @patch('app.jobs.amps_eligibility_job.AMPSEligibilityService')
    @patch('app.jobs.amps_eligibility_job.logger')
    def test_main_success_production_env(self, mock_logger, mock_service_class, mock_getenv):
        """Test successful job execution in production environment"""
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'ENV_S3_BUCKET': 'test-bucket',
            'LOCAL_OUTPUT_DIR': None
        }.get(key, default)
        
        # Mock service
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        # Mock sys.argv to simulate no command line arguments
        with patch('sys.argv', ['amps_eligibility_job.py']):
            result = main()
            
        self.assertEqual(result, 0)
        mock_service.process_eligibility_file.assert_called_once()

    @patch('app.jobs.amps_eligibility_job.os.getenv')
    @patch('app.jobs.amps_eligibility_job.AMPSEligibilityService')
    @patch('app.jobs.amps_eligibility_job.logger')
    def test_main_with_command_line_args(self, mock_logger, mock_service_class, mock_getenv):
        """Test job execution with command line arguments"""
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'ENV_S3_BUCKET': 'test-bucket'
        }.get(key, default)
        
        # Mock service
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        test_args = [
            'amps_eligibility_job.py',
            '--effective-date-from', '2024-01-01',
            '--effective-date-to', '2024-12-31',
            '--limit', '1000'
        ]
        
        with patch('sys.argv', test_args):
            result = main()
            
        self.assertEqual(result, 0)
        
        # Verify that process_eligibility_file was called with expected parameters
        call_args = mock_service.process_eligibility_file.call_args
        self.assertIsNotNone(call_args)
        
        # Check that api_params were passed
        api_params = call_args[1]['api_params']
        self.assertEqual(api_params['effective_date_from'], '2024-01-01')
        self.assertEqual(api_params['effective_date_to'], '2024-12-31')
        self.assertEqual(api_params['limit'], 1000)

    @patch('app.jobs.amps_eligibility_job.os.getenv')
    @patch('app.jobs.amps_eligibility_job.AMPSEligibilityService')
    @patch('app.jobs.amps_eligibility_job.logger')
    def test_main_with_invalid_date_args(self, mock_logger, mock_service_class, mock_getenv):
        """Test job execution with invalid date arguments"""
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'ENV_S3_BUCKET': 'test-bucket'
        }.get(key, default)
        
        # Mock service
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        test_args = [
            'amps_eligibility_job.py',
            '--effective-date-from', 'invalid-date',
            '--limit', '1000'
        ]
        
        with patch('sys.argv', test_args):
            result = main()
            
        self.assertEqual(result, 0)
        
        # Verify that invalid date was filtered out
        call_args = mock_service.process_eligibility_file.call_args
        api_params = call_args[1]['api_params']
        self.assertNotIn('effective_date_from', api_params)
        self.assertEqual(api_params['limit'], 1000)

    @patch('app.jobs.amps_eligibility_job.os.getenv')
    @patch('app.jobs.amps_eligibility_job.AMPSEligibilityService')
    @patch('app.jobs.amps_eligibility_job.logger')
    def test_main_service_failure(self, mock_logger, mock_service_class, mock_getenv):
        """Test job execution when service fails"""
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'local',
            'ENV_S3_BUCKET': None
        }.get(key, default)
        
        # Mock service to return failure
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = False
        mock_service_class.return_value = mock_service
        
        with patch('sys.argv', ['amps_eligibility_job.py']):
            result = main()
            
        self.assertEqual(result, 1)

    @patch('app.jobs.amps_eligibility_job.os.getenv')
    @patch('app.jobs.amps_eligibility_job.AMPSEligibilityService')
    @patch('app.jobs.amps_eligibility_job.logger')
    def test_main_exception_handling(self, mock_logger, mock_service_class, mock_getenv):
        """Test job execution exception handling"""
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'local',
            'ENV_S3_BUCKET': None
        }.get(key, default)
        
        # Mock service to raise exception
        mock_service_class.side_effect = Exception("Test exception")
        
        with patch('sys.argv', ['amps_eligibility_job.py']):
            result = main()
            
        self.assertEqual(result, 1)
        mock_logger.error.assert_called()

    @patch('app.jobs.amps_eligibility_job.os.getenv')
    @patch('app.jobs.amps_eligibility_job.AMPSEligibilityService')
    @patch('app.jobs.amps_eligibility_job.logger')
    def test_main_limit_enforcement(self, mock_logger, mock_service_class, mock_getenv):
        """Test that API limit is enforced to maximum 10000"""
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'ENV_S3_BUCKET': 'test-bucket'
        }.get(key, default)
        
        # Mock service
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        test_args = [
            'amps_eligibility_job.py',
            '--limit', '15000'  # Exceeds maximum
        ]
        
        with patch('sys.argv', test_args):
            result = main()
            
        self.assertEqual(result, 0)
        
        # Verify that limit was capped at 10000
        call_args = mock_service.process_eligibility_file.call_args
        api_params = call_args[1]['api_params']
        self.assertEqual(api_params['limit'], 10000)

    @patch('app.jobs.amps_eligibility_job.os.getenv')
    @patch('app.jobs.amps_eligibility_job.AMPSEligibilityService')
    @patch('app.jobs.amps_eligibility_job.logger')
    def test_main_custom_output_dir(self, mock_logger, mock_service_class, mock_getenv):
        """Test job execution with custom output directory"""
        # Mock environment variables
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'local',
            'ENV_S3_BUCKET': None
        }.get(key, default)
        
        # Mock service
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        test_args = [
            'amps_eligibility_job.py',
            '--output-dir', '/custom/output/path'
        ]
        
        with patch('sys.argv', test_args):
            result = main()
            
        self.assertEqual(result, 0)
        
        # Verify that custom output directory was used
        call_args = mock_service.process_eligibility_file.call_args
        output_dir = call_args[1]['output_dir']
        self.assertEqual(output_dir, '/custom/output/path')

    @patch('app.jobs.amps_eligibility_job.os.getenv')
    @patch('app.jobs.amps_eligibility_job.AMPSEligibilityService')
    @patch('app.jobs.amps_eligibility_job.logger')
    def test_main_no_s3_bucket_warning(self, mock_logger, mock_service_class, mock_getenv):
        """Test warning when S3 bucket is not configured in non-local environment"""
        # Mock environment variables - production without S3 bucket
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'ENV_S3_BUCKET': None
        }.get(key, default)
        
        # Mock service
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        with patch('sys.argv', ['amps_eligibility_job.py']):
            result = main()
            
        self.assertEqual(result, 0)
        
        # Verify warning was logged
        warning_calls = [call for call in mock_logger.warning.call_args_list 
                        if 'S3_BUCKET not configured' in str(call)]
        self.assertTrue(len(warning_calls) > 0)


if __name__ == '__main__':
    unittest.main()
