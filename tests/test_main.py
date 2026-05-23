import os
import threading
import pytest
from unittest.mock import patch, MagicMock, call
from fastapi.testclient import TestClient

# Set environment variables needed during app import
os.environ["AWS_REGION"] = "us-east-1"
os.environ["AWS_ACCESS_KEY_ID"] = "dummy"
os.environ["AWS_SECRET_ACCESS_KEY"] = "dummy"
os.environ["SECRET_NAME"] = "dummy-secret-name"

# Patch boto3.client BEFORE importing anything else
mock_secrets_client = MagicMock()
mock_secrets_client.get_secret_value.return_value = {
    "SecretString": '{"SERVICE_NAME": "edi_service", "OTEL_COLLECTOR_URL": "http://localhost:4317"}'
}

with patch("app.utils.secrets_manager_utils.boto3.client", return_value=mock_secrets_client):
    from main import app  # safe now

@pytest.fixture
def client():
    return TestClient(app)


class TestSQSListenerSupervisor:
    """Tests for the SQS Listener supervisor (_run_sqs_listener_with_restart)."""

    def setup_method(self):
        """Reset module-level state before each test."""
        import main
        main._sqs_stop_event.clear()
        main._sqs_listener = None
        main._sqs_thread = None
        main._sqs_lock = threading.Lock()

    def test_supervisor_restarts_after_crash(self):
        """Test that the supervisor restarts the listener after a crash."""
        import main

        start_count = 0

        def mock_start():
            nonlocal start_count
            start_count += 1
            if start_count == 1:
                raise RuntimeError("Simulated crash")
            # On second start, signal stop so the supervisor exits
            main._sqs_stop_event.set()

        mock_listener = MagicMock()
        mock_listener.start.side_effect = mock_start

        with patch("app.services.sqs_listener.SQSListener", return_value=mock_listener):
            main._run_sqs_listener_with_restart()

        assert start_count == 2

    def test_supervisor_exits_when_stop_event_set(self):
        """Test that the supervisor exits promptly when the stop event is set."""
        import main

        main._sqs_stop_event.set()

        mock_listener = MagicMock()
        with patch("app.services.sqs_listener.SQSListener", return_value=mock_listener):
            main._run_sqs_listener_with_restart()

        mock_listener.start.assert_not_called()

    def test_supervisor_logs_stopped_on_clean_exit(self, caplog):
        """Test that the supervisor logs the stopped message on clean exit."""
        import main
        import logging

        main._sqs_stop_event.set()

        with patch("app.services.sqs_listener.SQSListener"):
            with caplog.at_level(logging.INFO):
                main._run_sqs_listener_with_restart()

        assert any("SQS Listener supervisor stopped" in r.message for r in caplog.records)

    def test_supervisor_does_not_restart_when_stop_event_set_after_exit(self):
        """Test that the supervisor does not restart if the stop event is set after listener exits."""
        import main

        def mock_start():
            # Signal stop during the listener's run to prevent restart
            main._sqs_stop_event.set()

        mock_listener = MagicMock()
        mock_listener.start.side_effect = mock_start

        with patch("app.services.sqs_listener.SQSListener", return_value=mock_listener):
            main._run_sqs_listener_with_restart()

        # Listener should have started exactly once
        mock_listener.start.assert_called_once()


# @patch("app.services.edi_processor.EDIProcessor.generate_and_upload")
# @patch("app.services.edi_processor.EDIProcessor.__init__", return_value=None)
# def test_generate_edi_on_startup(mock_init, mock_generate_and_upload, client):
#     """
#     Test that the EDI file generation and upload happens at startup.
#     This also ensures that the generate_and_upload method is called once.
#     """
#     mock_generate_and_upload.return_value = None  # simulate success

#     with client:
#         pass  # triggers FastAPI startup events

#     mock_init.assert_called_once_with(s3_bucket="qualexa-cotiviti")
#     mock_generate_and_upload.assert_called_once_with(
#         vendor="vendor1",
#         edi_type="837",
#         data={
#             "sender_id": "SENDX",
#             "receiver_id": "RECVX",
#             "submitter_id": "SUBMIT123",
#             "submitter_name": "ABC Health",
#             "receiver_name": "Insurance Co",
#             "date": "250410",
#             "time": "1300",
#             "loop_data": "NM1*IL*1*Sri*Prat****MI*123456789~",
#             "segment_count": "6",
#             "transaction_control_number": "0003"
#         }
#     )
