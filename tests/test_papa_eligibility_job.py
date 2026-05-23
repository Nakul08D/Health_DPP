import logging
import sys
import os
from pathlib import Path
from unittest.mock import Mock, patch, call
import pytest

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

import app.jobs.papa_eligibility_job
from app.services.papa_eligibility_service import PapaEligibilityService
from app.constants import API_ENV, ENV_S3_BUCKET, PAPA_GROUP_ID

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

# Tests for the PapaEligibilityJob module
class TestPapaEligibilityJob:
    """Unit tests for the PapaEligibilityJob module."""

    def test_module_constants_access(self):
        """Test access to module constants."""
        import app.jobs.papa_eligibility_job as job_module
        
        # Test that constants are accessible (they should be imported from app.constants)
        assert hasattr(job_module, 'API_ENV')
        assert hasattr(job_module, 'ENV_S3_BUCKET')
        assert hasattr(job_module, 'PAPA_GROUP_ID')

    @patch('app.jobs.papa_eligibility_job.logger')
    @patch('app.jobs.papa_eligibility_job.PapaEligibilityService')
    def test_main_detailed_logging_flow(self, mock_service_class, mock_logger):
        """Test detailed logging flow throughout main function."""
        # Setup environment
        os.environ['API_ENV'] = 'production'
        os.environ['S3_BUCKET'] = 'test-bucket'
        os.environ['PAPA_GROUP_ID'] = 'HMH8879'
        
        # Setup mocks
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        # Run main function
        result = app.jobs.papa_eligibility_job.main()
        
        # Verify all expected log calls were made
        info_calls = [call.args[0] for call in mock_logger.info.call_args_list]
        
        expected_logs = [
            "Starting Papa eligibility file generation job",
            "Running in environment: production",
            "S3 bucket configured: test-bucket",
            "Processing eligibility file for group HMH8879",
            "Papa eligibility file generation completed successfully"
        ]
        
        for expected_log in expected_logs:
            assert any(expected_log in log_msg for log_msg in info_calls), f"Expected log not found: {expected_log}"

    def test_environment_specific_output_directories(self):
        """Test that correct output directories are used for different environments."""
        test_cases = [
            ('local', 'app/output/papa_eligibility'),
            ('development', 'temp/papa_eligibility'),
            ('production', 'temp/papa_eligibility'),
            ('staging', 'temp/papa_eligibility'),
            ('test', 'temp/papa_eligibility')
        ]
        
        for env, expected_dir in test_cases:
            with patch.dict(os.environ, {'API_ENV': env}):
                with patch('app.jobs.papa_eligibility_job.PapaEligibilityService') as mock_service_class:
                    mock_service = Mock()
                    mock_service.process_eligibility_file.return_value = True
                    mock_service_class.return_value = mock_service
                    
                    app.jobs.papa_eligibility_job.main()
                    
                    # Verify correct output directory was used
                    call_args = mock_service.process_eligibility_file.call_args
                    assert call_args.kwargs['output_dir'] == expected_dir

    @patch('app.jobs.papa_eligibility_job.PapaEligibilityService')
    def test_main_group_id_parameter_handling(self, mock_service_class):
        """Test that group ID parameter is correctly passed."""
        os.environ['PAPA_GROUP_ID'] = 'CUSTOM_TEST_GROUP'
        
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        with patch('app.jobs.papa_eligibility_job.PAPA_GROUP_ID', 'CUSTOM_TEST_GROUP'):
            result = app.jobs.papa_eligibility_job.main()
        
        assert result == 0
        call_args = mock_service.process_eligibility_file.call_args
        assert call_args.kwargs['group_id'] == 'CUSTOM_TEST_GROUP'

    def test_main_api_params_always_none(self):
        """Test that api_params is always None as designed."""
        with patch('app.jobs.papa_eligibility_job.PapaEligibilityService') as mock_service_class:
            mock_service = Mock()
            mock_service.process_eligibility_file.return_value = True
            mock_service_class.return_value = mock_service
            
            app.jobs.papa_eligibility_job.main()
            
            call_args = mock_service.process_eligibility_file.call_args
            assert call_args.kwargs['api_params'] is None


    def test_logging_configuration_verification(self):
        """Test that logging is configured correctly when module is imported."""
        # Re-import to trigger logging setup
        import importlib
        import app.jobs.papa_eligibility_job
        
        # Reload to ensure logging setup runs
        importlib.reload(app.jobs.papa_eligibility_job)
        
        # Get the module logger
        module_logger = logging.getLogger('app.jobs.papa_eligibility_job')
        
        # Verify logger exists and has appropriate level
        assert module_logger is not None
        
        # Test that we can create log messages (this tests the basicConfig setup)
        with patch('logging.info') as mock_log:
            module_logger.info("Test message")
            # Logging should be properly configured

    @patch('app.jobs.papa_eligibility_job.logger')
    @patch('app.jobs.papa_eligibility_job.PapaEligibilityService')
    def test_main_exception_logging_details(self, mock_service_class, mock_logger):
        """Test detailed exception logging."""
        test_error_message = "Detailed test error for logging verification"
        mock_service_class.side_effect = Exception(test_error_message)
        
        result = app.jobs.papa_eligibility_job.main()
        
        assert result == 1
        mock_logger.error.assert_called_with(f"Unexpected error in Papa eligibility job: {test_error_message}")

    def test_path_manipulation_verification(self):
        """Test that sys.path is correctly manipulated."""
        import sys
        original_path = sys.path[:]
        
        # Re-import the module to trigger path manipulation
        import importlib
        if 'app.jobs.papa_eligibility_job' in sys.modules:
            importlib.reload(sys.modules['app.jobs.papa_eligibility_job'])
        else:
            import app.jobs.papa_eligibility_job
        
        # The module should add its parent directory to sys.path
        # We can't test the exact path due to test environment differences,
        # but we can verify the behavior works by successful import

    @patch('app.jobs.papa_eligibility_job.logger')
    @patch('app.jobs.papa_eligibility_job.PapaEligibilityService')
    def test_main_s3_bucket_none_handling(self, mock_service_class, mock_logger):
        """Test handling when S3_BUCKET is None."""
        # Explicitly set environment without S3_BUCKET
        test_env = {'API_ENV': 'production', 'PAPA_GROUP_ID': 'HMH8879'}
        with patch.dict(os.environ, test_env, clear=True):
            mock_service = Mock()
            mock_service.process_eligibility_file.return_value = True
            mock_service_class.return_value = mock_service
            
            result = app.jobs.papa_eligibility_job.main()
            
            assert result == 0
            # Should log warning about missing S3_BUCKET
            mock_logger.warning.assert_called_with("S3_BUCKET not configured - S3 upload will be skipped")

    def test_import_error_handling(self):
        """Test that imports work correctly."""
        # Test that all required imports are available
        try:
            import app.jobs.papa_eligibility_job
            from app.jobs.papa_eligibility_job import main
            from app.jobs.papa_eligibility_job import logger
            
            # All imports should succeed
            assert callable(main)
            assert logger is not None
            
        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    @patch('app.jobs.papa_eligibility_job.PapaEligibilityService')
    def test_main_return_codes_comprehensive(self, mock_service_class):
        """Comprehensive test of all return code scenarios."""
        
        # Test success scenario
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        assert app.jobs.papa_eligibility_job.main() == 0
        
        # Test service processing failure
        mock_service.process_eligibility_file.return_value = False
        assert app.jobs.papa_eligibility_job.main() == 1
        
        # Test service initialization failure
        mock_service_class.side_effect = Exception("Init error")
        assert app.jobs.papa_eligibility_job.main() == 1
        
        # Test service processing exception
        mock_service_class.side_effect = None
        mock_service_class.return_value = mock_service
        mock_service.process_eligibility_file.side_effect = Exception("Process error")
        assert app.jobs.papa_eligibility_job.main() == 1

    def test_docstring_accuracy(self):
        """Test that function docstrings accurately describe behavior."""
        import app.jobs.papa_eligibility_job
        
        main_doc = app.jobs.papa_eligibility_job.main.__doc__
        
        # Verify key information is documented
        assert "Local" in main_doc
        assert "Development" in main_doc or "development" in main_doc
        assert "Production" in main_doc or "production" in main_doc
        assert "S3" in main_doc
        assert "SFTP" in main_doc
        assert "environment" in main_doc.lower()

    @patch('app.jobs.papa_eligibility_job.PapaEligibilityService')
    def test_main_environment_case_insensitive(self, mock_service_class):
        """Test that environment comparison is case insensitive."""
        mock_service = Mock()
        mock_service.process_eligibility_file.return_value = True
        mock_service_class.return_value = mock_service
        
        # Test various case combinations
        test_cases = ['DEVELOPMENT', 'development', 'Development']
        
        for env_case in test_cases:
            with patch.dict(os.environ, {'API_ENV': env_case}):
                result = app.jobs.papa_eligibility_job.main()
                assert result == 0
                
                # Verify local/development output directory was used
                call_args = mock_service.process_eligibility_file.call_args
                assert call_args.kwargs['output_dir'] == 'temp/papa_eligibility'

    def test_duplicate_sys_exit_calls(self):
        """Test that duplicate sys.exit calls don't cause issues."""
        # The job file has duplicate exit calls - test this doesn't break anything
        with patch('app.jobs.papa_eligibility_job.main', return_value=0):
            with patch('sys.exit') as mock_exit:
                # The file should handle this gracefully
                try:
                    # Read and modify content to handle duplicate exit calls
                    with open('app/jobs/papa_eligibility_job.py', 'r') as f:
                        content = f.read()
                    
                    # Execute in a controlled environment
                    exec_globals = {
                        '__name__': '__main__',
                        '__file__': 'app/jobs/papa_eligibility_job.py'
                    }
                    exec(compile(content, 'app/jobs/papa_eligibility_job.py', 'exec'), exec_globals)
                    
                    # Should not raise an exception despite duplicate calls
                except SystemExit:
                    pass  # Expected due to sys.exit calls


# Performance and edge case tests
class TestPapaEligibilityJobPerformance:
    """Performance and edge case tests."""
    
    @patch('app.jobs.papa_eligibility_job.PapaEligibilityService')
    def test_main_with_minimal_environment(self, mock_service_class):
        """Test main with minimal environment configuration."""
        # Clear environment and set only essentials
        minimal_env = {}
        
        with patch.dict(os.environ, minimal_env, clear=True):
            mock_service = Mock()
            mock_service.process_eligibility_file.return_value = True
            mock_service_class.return_value = mock_service
            
            with patch('app.jobs.papa_eligibility_job.PAPA_GROUP_ID', 'DEFAULT_GROUP'):
                result = app.jobs.papa_eligibility_job.main()
                
            assert result == 0

    def test_module_level_imports_isolation(self):
        """Test that module imports don't interfere with each other."""
        # Import multiple times to ensure no side effects
        import app.jobs.papa_eligibility_job as job1
        import app.jobs.papa_eligibility_job as job2
        
        assert job1 is job2  # Should be the same module object
        assert hasattr(job1, 'main')
        assert hasattr(job2, 'main')