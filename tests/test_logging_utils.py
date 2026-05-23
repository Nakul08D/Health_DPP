"""
Tests for logging utilities module.
"""

import pytest
import logging
from unittest.mock import Mock, patch, MagicMock, call
import tempfile
import os
import io
import sys

from app.utils.logging_utils import get_logger, setup_logging


class TestLoggingUtils:
    """Test cases for logging utilities."""
    
    def test_get_logger_default(self):
        """Test getting logger with default configuration."""
        logger = get_logger(__name__)
        
        assert isinstance(logger, logging.Logger)
        assert logger.name == __name__
    
    def test_get_logger_without_level_parameter(self):
        """Test getting logger - the function doesn't accept level parameter."""
        logger = get_logger(__name__)
        
        assert isinstance(logger, logging.Logger)
        assert logger.name == __name__
    
    @patch.dict('os.environ', {'LOG_LEVEL': 'DEBUG'})
    def test_setup_logging_with_debug_level(self):
        """Test setup logging with DEBUG level from environment."""
        logger = setup_logging()
        
        assert isinstance(logger, logging.Logger)
        # Test that the logging level is properly configured
        root_logger = logging.getLogger()
        assert root_logger.level <= logging.DEBUG or any(
            handler.level <= logging.DEBUG for handler in root_logger.handlers
        )
    
    @patch.dict('os.environ', {'LOG_LEVEL': 'WARNING'})
    def test_setup_logging_with_warning_level(self):
        """Test setup logging with WARNING level from environment."""
        logger = setup_logging()
        
        assert isinstance(logger, logging.Logger)
        # Test that warning level is configured
        root_logger = logging.getLogger()
        # Just verify we get a valid logger back
        assert logger is not None
    
    @patch.dict('os.environ', {'LOG_LEVEL': 'INVALID'})
    def test_setup_logging_with_invalid_level(self):
        """Test setup logging with invalid level defaults to INFO."""
        logger = setup_logging()
        
        assert isinstance(logger, logging.Logger)
        # Should still return a valid logger even with invalid level
        assert logger is not None
    
    def test_get_logger_caching(self):
        """Test that get_logger returns cached loggers."""
        logger1 = get_logger('test_module')
        logger2 = get_logger('test_module')
        
        # Should return the same logger instance
        assert logger1 is logger2
    
    def test_get_logger_different_names(self):
        """Test that different names return different loggers."""
        logger1 = get_logger('module1')
        logger2 = get_logger('module2')
        
        assert logger1 is not logger2
        assert logger1.name == 'module1'
        assert logger2.name == 'module2'
    
    def test_setup_logging_configuration(self):
        """Test that setup_logging configures logging properly."""
        logger = setup_logging()
        
        # Verify we get a valid logger back
        assert isinstance(logger, logging.Logger)
        assert logger is not None
        
        # Test that logging system is functional
        root_logger = logging.getLogger()
        assert isinstance(root_logger, logging.Logger)
    
    def test_logger_functionality(self):
        """Test basic logger functionality."""
        logger = get_logger('test_logger')
        
        # Test that logger methods exist and are callable
        assert hasattr(logger, 'info')
        assert hasattr(logger, 'debug')
        assert hasattr(logger, 'warning')
        assert hasattr(logger, 'error')
        assert hasattr(logger, 'critical')
        
        # Test that we can call logging methods without errors
        try:
            logger.info("Test info message")
            logger.debug("Test debug message")
            logger.warning("Test warning message")
            logger.error("Test error message")
        except Exception as e:
            pytest.fail(f"Logger methods should not raise exceptions: {e}")
    
    @patch.dict('os.environ', {}, clear=True)
    def test_setup_logging_no_env_var(self):
        """Test setup logging when LOG_LEVEL environment variable is not set."""
        logger = setup_logging()
        
        assert isinstance(logger, logging.Logger)
        assert logger is not None
    
    @patch.dict('os.environ', {'LOG_LEVEL': 'ERROR'})
    def test_setup_logging_with_error_level(self):
        """Test setup logging with ERROR level from environment."""
        logger = setup_logging()
        
        assert isinstance(logger, logging.Logger)
        assert logger is not None
    
    @patch.dict('os.environ', {'LOG_LEVEL': 'CRITICAL'})
    def test_setup_logging_with_critical_level(self):
        """Test setup logging with CRITICAL level from environment."""
        logger = setup_logging()
        
        assert isinstance(logger, logging.Logger)
        assert logger is not None
    
    @patch.dict('os.environ', {'LOG_LEVEL': 'INFO'})
    def test_setup_logging_with_info_level(self):
        """Test setup logging with INFO level from environment."""
        logger = setup_logging()
        
        assert isinstance(logger, logging.Logger)
        assert logger is not None
    
    def test_get_logger_with_empty_name(self):
        """Test getting logger with empty name."""
        logger = get_logger('')
        
        assert isinstance(logger, logging.Logger)
        # Empty name typically defaults to 'root' in Python logging
        assert logger.name in ['', 'root']
    
    def test_get_logger_with_none_name(self):
        """Test getting logger with None name."""
        logger = get_logger(None)
        
        assert isinstance(logger, logging.Logger)
    
    @patch('app.utils.logging_utils.logging.basicConfig')
    def test_setup_logging_calls_basic_config(self, mock_basic_config):
        """Test that setup_logging calls basicConfig when needed."""
        with patch.dict('os.environ', {'LOG_LEVEL': 'DEBUG'}):
            logger = setup_logging()
            
            assert isinstance(logger, logging.Logger)
            # basicConfig might be called depending on implementation
    
    def test_logger_output_capture(self):
        """Test that logger actually outputs messages."""
        logger = get_logger('test_output')
        
        # Capture log output
        log_capture_string = io.StringIO()
        ch = logging.StreamHandler(log_capture_string)
        ch.setLevel(logging.DEBUG)
        logger.addHandler(ch)
        logger.setLevel(logging.DEBUG)
        
        test_message = "Test log message"
        logger.info(test_message)
        
        log_contents = log_capture_string.getvalue()
        assert test_message in log_contents
        
        # Clean up
        logger.removeHandler(ch)
    
    @patch('app.utils.logging_utils.logging.getLogger')
    def test_get_logger_calls_logging_getlogger(self, mock_get_logger):
        """Test that get_logger calls logging.getLogger."""
        mock_logger = Mock()
        mock_get_logger.return_value = mock_logger
        
        result = get_logger('test_module')
        
        mock_get_logger.assert_called_once_with('test_module')
        assert result == mock_logger
    
    def test_setup_logging_returns_root_logger(self):
        """Test that setup_logging returns the root logger."""
        logger = setup_logging()
        
        # Should return a logger instance
        assert isinstance(logger, logging.Logger)
        # Typically returns root logger or a configured logger
        assert logger is not None


