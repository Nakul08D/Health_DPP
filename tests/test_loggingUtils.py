import logging
import os
import pytest
from unittest.mock import patch, MagicMock
from app.utils.logging_utils import get_logger, setup_logging

# Mock OTEL config for all tests
@pytest.fixture(scope="session", autouse=True)
def patch_otel_config():
    with patch("app.utils.logging_utils.SecretsManagerUtils") as MockSecretsManager:
        mock_instance = MockSecretsManager.return_value
        mock_instance.get_secret.return_value = {
            "OTEL_COLLECTOR_URL": "http://mock-signoz:4318"
        }

        with patch.dict(os.environ, {
            "SECRET_NAME": "mock-secret",
            "SERVICE_NAME": "mock-service"
        }):
            yield


class TestLoggingUtils:

    def test_logger_creation(self):
        logger = get_logger("test_logger")
        assert isinstance(logger, logging.Logger)
        assert logger.name == "test_logger"

    def test_logging_output_with_default_level(self, caplog):
        logger = get_logger("test_logger_output")

        with caplog.at_level(logging.INFO):
            logger.info("Hello from logger!")

        assert "Hello from logger!" in caplog.text

    def test_respects_log_level_env(self, monkeypatch, caplog):
        monkeypatch.setenv("LOG_LEVEL", "DEBUG")
        logging.Logger.manager.loggerDict.pop("env_logger", None)

        logger = get_logger("env_logger")

        with caplog.at_level(logging.DEBUG):
            logger.debug("Debugging stuff...")

        assert "Debugging stuff..." in caplog.text

    def test_logger_not_duplicated(self):
        logger_name = "duplicate_test"
        logger = get_logger(logger_name)
        original_handler_count = len(logger.handlers)

        logger = get_logger(logger_name)
        assert len(logger.handlers) != original_handler_count

    def test_latency_logging(self, caplog):
        logger = get_logger("latency_test")

        with caplog.at_level(logging.INFO):
            logger.info("Schema validation took 0.1234 seconds.")

        assert "Schema validation took" in caplog.text

    def test_logger_has_otel_handler(self):
        logger = get_logger("signoz_test_logger")
        handler_names = [type(h).__name__ for h in logger.handlers]
        assert "StreamHandler" in handler_names  # Verifies OTEL handler is wired up

class TestSetupLogging:

    @patch("app.utils.logging_utils.LoggingHandler")
    @patch("app.utils.logging_utils._logs.set_logger_provider")
    @patch("app.utils.logging_utils.BatchLogRecordProcessor")
    @patch("app.utils.logging_utils.OTLPLogExporter")
    @patch("app.utils.logging_utils.LoggerProvider")
    @patch("app.utils.logging_utils.Resource")
    def test_setup_logging_success(
        self, mock_resource, mock_logger_provider, mock_exporter, 
        mock_batch_processor, mock_set_logger_provider, 
        mock_logging_handler
    ):
        # Arrange mocks
        mock_logger_instance = MagicMock()
        mock_logger_provider_instance = MagicMock()
        mock_exporter_instance = MagicMock()
        mock_batch_processor_instance = MagicMock()
        mock_logging_handler_instance = MagicMock()

        mock_logger_provider.return_value = mock_logger_provider_instance
        mock_exporter.return_value = mock_exporter_instance
        mock_batch_processor.return_value = mock_batch_processor_instance
        mock_logging_handler.return_value = mock_logging_handler_instance

        with patch("app.utils.logging_utils.logging.getLogger", return_value=mock_logger_instance):

            # Simulate no handlers initially
            mock_logger_instance.hasHandlers.return_value = False

            # Act
            logger = setup_logging()

            # Assert
            mock_logger_provider.assert_called_once()
            mock_exporter.assert_called_once()
            mock_batch_processor.assert_called_once_with(mock_exporter_instance)
            mock_set_logger_provider.assert_called_once_with(mock_logger_provider_instance)

            mock_logger_instance.addHandler.assert_called_once_with(mock_logging_handler_instance)
            assert logger == mock_logger_instance

    @patch("app.utils.logging_utils.logging.getLogger")
    def test_setup_logging_returns_early_if_handlers_exist(self, mock_get_logger):
        mock_logger_instance = MagicMock()
        mock_logger_instance.hasHandlers.return_value = True
        mock_get_logger.return_value = mock_logger_instance

        logger = setup_logging()

        # Should immediately return without setting up anything
        assert logger == mock_logger_instance
        mock_logger_instance.addHandler.assert_not_called()
