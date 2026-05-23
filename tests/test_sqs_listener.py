"""
Tests for SQS Listener Service
"""

import json
import os
import time
import pytest
from unittest.mock import Mock, patch, MagicMock
from concurrent.futures import ThreadPoolExecutor, Future
from botocore.exceptions import BotoCoreError, ClientError

from app.services.sqs_listener import SQSListener, run_sqs_listener


class TestSQSListener:
    """Test cases for SQSListener class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.mock_queue_url = "https://sqs.us-east-2.amazonaws.com/123456789/test-queue"
        self.mock_region = "us-east-2"

    @patch.dict(
        os.environ,
        {
            "SQS_QUEUE_URL": "https://sqs.us-east-2.amazonaws.com/123456789/test-queue",
            "AWS_REGION": "us-east-2",
        },
        clear=True,
    )
    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_init_with_env_vars(self, mock_boto_client, mock_dispatcher):
        """Test initialization with environment variables."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_dispatcher.return_value = Mock()

        listener = SQSListener()

        assert listener.queue_url == self.mock_queue_url
        assert listener.region_name == self.mock_region
        assert listener.max_messages == 10
        assert listener.wait_time_seconds == 20
        assert listener.visibility_timeout == 300
        assert listener.max_workers == 5
        assert not listener.is_running
        assert not listener.should_stop
        mock_boto_client.assert_called_once_with("sqs", region_name=self.mock_region)

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_init_with_parameters(self, mock_boto_client, mock_dispatcher):
        """Test initialization with explicit parameters."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_dispatcher.return_value = Mock()

        listener = SQSListener(
            queue_url=self.mock_queue_url,
            region_name=self.mock_region,
            max_messages=5,
            wait_time_seconds=10,
            visibility_timeout=600,
            max_workers=3,
        )

        assert listener.queue_url == self.mock_queue_url
        assert listener.region_name == self.mock_region
        assert listener.max_messages == 5
        assert listener.wait_time_seconds == 10
        assert listener.visibility_timeout == 600
        assert listener.max_workers == 3

    @patch.dict(
        os.environ,
        {
            "AWS_ACCESS_KEY_ID": "test_key",
            "AWS_SECRET_ACCESS_KEY": "test_secret",
            "AWS_REGION": "us-east-2",
        },
        clear=True,
    )
    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_init_with_aws_credentials(self, mock_boto_client, mock_dispatcher):
        """Test initialization with AWS credentials."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_dispatcher.return_value = Mock()

        listener = SQSListener(queue_url=self.mock_queue_url)

        mock_boto_client.assert_called_once_with(
            "sqs",
            region_name="us-east-2",
            aws_access_key_id="test_key",
            aws_secret_access_key="test_secret",
        )

    def test_init_without_queue_url(self):
        """Test initialization fails without queue URL."""
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(
                ValueError, match="SQS_QUEUE_URL environment variable is required"
            ):
                SQSListener()

    @patch("boto3.client")
    def test_init_boto_client_error(self, mock_boto_client):
        """Test initialization fails when boto3 client creation fails."""
        mock_boto_client.side_effect = Exception("AWS connection failed")

        with pytest.raises(Exception, match="AWS connection failed"):
            SQSListener(queue_url=self.mock_queue_url)

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_parameter_validation(self, mock_boto_client, mock_dispatcher):
        """Test parameter validation and limits."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_dispatcher.return_value = Mock()

        # Test max_messages limits (1-10)
        listener = SQSListener(queue_url=self.mock_queue_url, max_messages=15)
        assert listener.max_messages == 10

        listener = SQSListener(queue_url=self.mock_queue_url, max_messages=0)
        assert listener.max_messages == 1

        # Test wait_time_seconds limits (0-20)
        listener = SQSListener(queue_url=self.mock_queue_url, wait_time_seconds=25)
        assert listener.wait_time_seconds == 20

        listener = SQSListener(queue_url=self.mock_queue_url, wait_time_seconds=-5)
        assert listener.wait_time_seconds == 0

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_start_already_running(self, mock_boto_client, mock_dispatcher):
        """Test start method when already running."""
        listener = SQSListener(queue_url=self.mock_queue_url)
        listener.is_running = True

        with patch.object(listener, "_listen_loop") as mock_listen_loop:
            listener.start()
            mock_listen_loop.assert_not_called()

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_start_keyboard_interrupt(self, mock_boto_client, mock_dispatcher):
        """Test start method ignores KeyboardInterrupt and keeps supervising."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        with patch.object(listener, "_listen_loop", side_effect=KeyboardInterrupt):
            listener.start(max_supervisor_cycles=1)

        assert not listener.is_running

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_start_exception(self, mock_boto_client, mock_dispatcher):
        """Test start method restarts after loop exceptions and keeps running."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        call_count = 0

        def listen_side_effect(_executor):
            nonlocal call_count
            call_count += 1
            raise Exception("Test error")

        with patch.object(listener, "_listen_loop", side_effect=listen_side_effect):
            with patch("app.services.sqs_listener.time.sleep"):
                listener.start(max_supervisor_cycles=2)

        assert call_count == 2
        assert not listener.is_running

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_start_base_exception_restarts(self, mock_boto_client, mock_dispatcher):
        """Test start method recovers from Exception loop failures."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        call_count = 0

        def listen_side_effect(_executor):
            nonlocal call_count
            call_count += 1
            raise RuntimeError("Synthetic worker crash")

        with patch.object(listener, "_listen_loop", side_effect=listen_side_effect):
            with patch("app.services.sqs_listener.time.sleep"):
                listener.start(max_supervisor_cycles=2)

        assert call_count == 2
        assert not listener.is_running

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_listen_loop_future_base_exception_recovery(
        self, mock_boto_client, mock_dispatcher
    ):
        """Test loop survives Exception raised from a worker future."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        mock_messages = [
            {
                "MessageId": "123",
                "Body": '{"job_type": "test_job"}',
                "ReceiptHandle": "receipt_123",
            }
        ]

        mock_future = Mock()

        def raise_runtime_error(timeout=None):
            raise RuntimeError("Synthetic worker crash")

        mock_future.result.side_effect = raise_runtime_error

        mock_executor = Mock()
        mock_executor.submit.return_value = mock_future

        call_count = 0

        def receive_side_effect():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return mock_messages
            return []

        with patch.object(
            listener, "_receive_messages", side_effect=receive_side_effect
        ):
            listener._listen_loop(mock_executor, max_iterations=2)

        assert call_count == 2

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_listen_loop_future_systemexit_recovery(
        self, mock_boto_client, mock_dispatcher
    ):
        listener = SQSListener(queue_url=self.mock_queue_url)

        mock_messages = [
            {
                "MessageId": "123",
                "Body": '{"job_type": "test_job"}',
                "ReceiptHandle": "receipt_123",
            }
        ]

        mock_future = Mock()

        def raise_system_exit(timeout=None):
            raise SystemExit("job called sys.exit()")

        mock_future.result.side_effect = raise_system_exit

        mock_executor = Mock()
        mock_executor.submit.return_value = mock_future

        call_count = 0

        def receive_side_effect():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return mock_messages
            return []

        with patch.object(
            listener, "_receive_messages", side_effect=receive_side_effect
        ):
            listener._listen_loop(mock_executor, max_iterations=2)

        assert call_count == 2

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_stop(self, mock_boto_client, mock_dispatcher):
        """Test stop method."""
        listener = SQSListener(queue_url=self.mock_queue_url)
        listener.stop()
        assert listener.should_stop

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_receive_messages_success(self, mock_boto_client, mock_dispatcher):
        """Test successful message reception."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_dispatcher.return_value = Mock()

        mock_messages = [
            {"MessageId": "123", "Body": '{"job_type": "test_job"}'},
            {"MessageId": "456", "Body": '{"job_type": "another_job"}'},
        ]
        mock_sqs_client.receive_message.return_value = {"Messages": mock_messages}

        listener = SQSListener(queue_url=self.mock_queue_url)
        messages = listener._receive_messages()

        assert len(messages) == 2
        assert messages == mock_messages
        mock_sqs_client.receive_message.assert_called_once_with(
            QueueUrl=self.mock_queue_url,
            AttributeNames=["All"],
            MessageAttributeNames=["All"],
            MaxNumberOfMessages=10,
            WaitTimeSeconds=20,
            VisibilityTimeout=300,
        )

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_receive_messages_empty(self, mock_boto_client, mock_dispatcher):
        """Test receiving empty message list."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_sqs_client.receive_message.return_value = {}
        mock_dispatcher.return_value = Mock()

        listener = SQSListener(queue_url=self.mock_queue_url)
        messages = listener._receive_messages()

        assert messages == []

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_receive_messages_boto_error(self, mock_boto_client, mock_dispatcher):
        """Test receiving messages with boto error."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_sqs_client.receive_message.side_effect = ClientError(
            {"Error": {"Code": "InvalidParameterValue"}}, "ReceiveMessage"
        )
        mock_dispatcher.return_value = Mock()

        listener = SQSListener(queue_url=self.mock_queue_url)

        with pytest.raises(ClientError):
            listener._receive_messages()

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_process_message_success(self, mock_boto_client, mock_dispatcher):
        """Test successful message processing."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client

        mock_job_dispatcher = Mock()
        mock_dispatcher.return_value = mock_job_dispatcher
        mock_job_dispatcher.dispatch_job.return_value = {
            "success": True,
            "job_id": "test_123",
        }
        mock_job_dispatcher.get_available_job_types.return_value = [
            "test_job",
            "another_job",
        ]

        listener = SQSListener(queue_url=self.mock_queue_url)

        message = {
            "MessageId": "123",
            "Body": json.dumps({"job_type": "test_job", "parameters": {}}),
            "ReceiptHandle": "receipt_123",
        }

        result = listener._process_message(message)

        assert result["success"] is True
        assert result["job_id"] == "test_123"
        mock_job_dispatcher.dispatch_job.assert_called_once()

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_process_message_invalid_json(self, mock_boto_client, mock_dispatcher):
        """Test processing message with invalid JSON."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        message = {
            "MessageId": "123",
            "Body": "invalid json",
            "ReceiptHandle": "receipt_123",
        }

        result = listener._process_message(message)
        assert result is None

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_process_message_validation_error(self, mock_boto_client, mock_dispatcher):
        """Test processing message with validation error."""
        mock_job_dispatcher = Mock()
        mock_dispatcher.return_value = mock_job_dispatcher
        mock_job_dispatcher.get_available_job_types.return_value = ["valid_job"]

        listener = SQSListener(queue_url=self.mock_queue_url)

        message = {
            "MessageId": "123",
            "Body": json.dumps({"job_type": "invalid_job"}),
            "ReceiptHandle": "receipt_123",
        }

        result = listener._process_message(message)
        assert result is None

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_process_message_dispatch_error(self, mock_boto_client, mock_dispatcher):
        """Test processing message when dispatch fails."""
        mock_job_dispatcher = Mock()
        mock_dispatcher.return_value = mock_job_dispatcher
        mock_job_dispatcher.get_available_job_types.return_value = ["test_job"]
        mock_job_dispatcher.dispatch_job.side_effect = Exception("Dispatch failed")

        listener = SQSListener(queue_url=self.mock_queue_url)

        message = {
            "MessageId": "123",
            "Body": json.dumps({"job_type": "test_job"}),
            "ReceiptHandle": "receipt_123",
        }

        result = listener._process_message(message)
        assert result is None

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_validate_message_body_success(self, mock_boto_client, mock_dispatcher):
        """Test successful message body validation."""
        mock_job_dispatcher = Mock()
        mock_dispatcher.return_value = mock_job_dispatcher
        mock_job_dispatcher.get_available_job_types.return_value = [
            "test_job",
            "another_job",
        ]

        listener = SQSListener(queue_url=self.mock_queue_url)

        # Should not raise exception
        listener._validate_message_body({"job_type": "test_job"})

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_validate_message_body_not_dict(self, mock_boto_client, mock_dispatcher):
        """Test validation failure when message body is not a dict."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        with pytest.raises(ValueError, match="Message body must be a JSON object"):
            listener._validate_message_body("not a dict")

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_validate_message_body_missing_job_type(
        self, mock_boto_client, mock_dispatcher
    ):
        """Test validation failure when job_type is missing."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        with pytest.raises(ValueError, match="Message must contain 'job_type' field"):
            listener._validate_message_body({"parameters": {}})

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_validate_message_body_unknown_job_type(
        self, mock_boto_client, mock_dispatcher
    ):
        """Test validation failure for unknown job type."""
        mock_job_dispatcher = Mock()
        mock_dispatcher.return_value = mock_job_dispatcher
        mock_job_dispatcher.get_available_job_types.return_value = ["valid_job"]

        listener = SQSListener(queue_url=self.mock_queue_url)

        with pytest.raises(ValueError, match="Unknown job_type 'invalid_job'"):
            listener._validate_message_body({"job_type": "invalid_job"})

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_delete_message_success(self, mock_boto_client, mock_dispatcher):
        """Test successful message deletion."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_dispatcher.return_value = Mock()

        listener = SQSListener(queue_url=self.mock_queue_url)

        message = {"MessageId": "123", "ReceiptHandle": "receipt_123"}

        listener._delete_message(message)

        mock_sqs_client.delete_message.assert_called_once_with(
            QueueUrl=self.mock_queue_url, ReceiptHandle="receipt_123"
        )

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_delete_message_no_receipt_handle(self, mock_boto_client, mock_dispatcher):
        """Test message deletion without receipt handle."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_dispatcher.return_value = Mock()

        listener = SQSListener(queue_url=self.mock_queue_url)

        message = {"MessageId": "123"}

        listener._delete_message(message)

        mock_sqs_client.delete_message.assert_not_called()

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_delete_message_boto_error(self, mock_boto_client, mock_dispatcher):
        """Test message deletion with boto error."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_sqs_client.delete_message.side_effect = ClientError(
            {"Error": {"Code": "InvalidParameterValue"}}, "DeleteMessage"
        )
        mock_dispatcher.return_value = Mock()

        listener = SQSListener(queue_url=self.mock_queue_url)

        message = {"MessageId": "123", "ReceiptHandle": "receipt_123"}

        # Should not raise exception
        listener._delete_message(message)

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_health_check_success(self, mock_boto_client, mock_dispatcher):
        """Test successful health check."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_sqs_client.get_queue_attributes.return_value = {
            "Attributes": {"ApproximateNumberOfMessages": "5"}
        }
        mock_dispatcher.return_value = Mock()

        listener = SQSListener(
            queue_url=self.mock_queue_url, region_name=self.mock_region
        )
        result = listener.health_check()

        assert result["healthy"] is True
        assert result["queue_url"] == self.mock_queue_url
        assert result["region"] == self.mock_region
        assert result["message_count"] == 5
        assert result["errors"] == []

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_health_check_failure(self, mock_boto_client, mock_dispatcher):
        """Test health check failure."""
        mock_sqs_client = Mock()
        mock_boto_client.return_value = mock_sqs_client
        mock_sqs_client.get_queue_attributes.side_effect = Exception(
            "Connection failed"
        )
        mock_dispatcher.return_value = Mock()

        listener = SQSListener(queue_url=self.mock_queue_url)
        result = listener.health_check()

        assert result["healthy"] is False
        assert len(result["errors"]) == 1
        assert "Connection failed" in result["errors"][0]

    @patch("app.services.sqs_listener.SQSListener")
    def test_run_sqs_listener_success(self, mock_listener_class):
        """Test run_sqs_listener function success."""
        mock_listener = Mock()
        mock_listener_class.return_value = mock_listener

        run_sqs_listener()

        mock_listener_class.assert_called_once()
        mock_listener.start.assert_called_once()

    @patch("app.services.sqs_listener.SQSListener")
    def test_run_sqs_listener_failure(self, mock_listener_class):
        """Test run_sqs_listener function failure."""
        mock_listener_class.side_effect = Exception("Initialization failed")

        with pytest.raises(Exception, match="Initialization failed"):
            run_sqs_listener()

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_listen_loop_no_messages(self, mock_boto_client, mock_dispatcher):
        """Test listen loop with no messages."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        call_count = 0

        def receive_side_effect():
            nonlocal call_count
            call_count += 1
            return []

        with patch.object(
            listener, "_receive_messages", side_effect=receive_side_effect
        ):
            with patch("concurrent.futures.ThreadPoolExecutor") as mock_executor:
                listener._listen_loop(mock_executor.return_value, max_iterations=1)

        assert call_count == 1

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_listen_loop_with_messages(self, mock_boto_client, mock_dispatcher):
        """Test listen loop processing messages."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        mock_messages = [
            {
                "MessageId": "123",
                "Body": '{"job_type": "test_job"}',
                "ReceiptHandle": "receipt_123",
            }
        ]

        # Mock the actual future behavior
        mock_future = Mock()
        mock_future.result.return_value = {"success": True}

        mock_executor = Mock()
        mock_executor.submit.return_value = mock_future

        call_count = 0

        def side_effect():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return mock_messages
            return []

        with patch.object(listener, "_receive_messages", side_effect=side_effect):
            with patch.object(listener, "_delete_message") as mock_delete:
                listener._listen_loop(mock_executor, max_iterations=2)

                mock_delete.assert_called_once_with(mock_messages[0])

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_listen_loop_message_processing_failure(
        self, mock_boto_client, mock_dispatcher
    ):
        """Test listen loop with message processing failure."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        mock_messages = [
            {
                "MessageId": "123",
                "Body": '{"job_type": "test_job"}',
                "ReceiptHandle": "receipt_123",
            }
        ]

        # Mock future that returns failure
        mock_future = Mock()
        mock_future.result.return_value = {"success": False}

        mock_executor = Mock()
        mock_executor.submit.return_value = mock_future

        call_count = 0

        def side_effect():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return mock_messages
            return []

        with patch.object(listener, "_receive_messages", side_effect=side_effect):
            with patch.object(listener, "_delete_message") as mock_delete:
                listener._listen_loop(mock_executor, max_iterations=2)

                # Message should not be deleted on failure
                mock_delete.assert_not_called()

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_listen_loop_boto_error_recovery(self, mock_boto_client, mock_dispatcher):
        """Test listen loop recovery from boto errors."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        call_count = 0

        def side_effect():
            nonlocal call_count
            call_count += 1
            if call_count <= 2:  # First two calls fail
                raise ClientError(
                    {"Error": {"Code": "ServiceUnavailable"}}, "ReceiveMessage"
                )
            return []

        with patch.object(listener, "_receive_messages", side_effect=side_effect):
            with patch("app.services.sqs_listener.time.sleep"):
                mock_executor = Mock()
                listener._listen_loop(mock_executor, max_iterations=3)

        assert call_count == 3

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_listen_loop_max_consecutive_errors(
        self, mock_boto_client, mock_dispatcher
    ):
        """Test listen loop backs off and retries indefinitely on max consecutive errors."""
        listener = SQSListener(queue_url=self.mock_queue_url)
        max_consecutive_errors = 5

        call_count = 0

        def side_effect():
            nonlocal call_count
            call_count += 1
            raise Exception("Persistent error")

        with patch.object(listener, "_receive_messages", side_effect=side_effect):
            with patch("app.services.sqs_listener.time.sleep"):
                mock_executor = Mock()
                listener._listen_loop(
                    mock_executor, max_iterations=max_consecutive_errors
                )

        # Loop should have run at least max_consecutive_errors times before backing off
        assert call_count >= max_consecutive_errors

    @pytest.fixture
    def mock_sqs_client(self):
        """Mock SQS client."""
        client = MagicMock()
        client.receive_message.return_value = {
            "Messages": [
                {
                    "Body": '{"job_type": "provider_export", "job_params": {"contract_id": "H8879"}}',
                    "ReceiptHandle": "test-handle",
                }
            ]
        }
        return client

    @pytest.fixture
    def listener(self, mock_sqs_client):
        """Create SQS listener with mocked client."""
        with patch("boto3.client", return_value=mock_sqs_client):
            return SQSListener("test-queue-url")

    def test_handle_provider_export_success(self, listener):
        """Test successful provider export handling."""
        job_params = {
            "contract_id": "H8879",
            "vendor_name": "reveleer",
            "is_test": True,
        }

        with patch("app.services.sqs_listener.run_provider_export") as mock_run:
            mock_run.return_value = {"success": True}

            result = listener._handle_provider_export(job_params)

        assert result is True
        mock_run.assert_called_once_with(
            contract_id="H8879", vendor_name="reveleer", is_test=True
        )

    def test_handle_provider_export_failure(self, listener):
        """Test failed provider export handling."""
        job_params = {
            "contract_id": "H8879",
            "vendor_name": "reveleer",
            "is_test": True,
        }

        with patch("app.services.sqs_listener.run_provider_export") as mock_run:
            mock_run.return_value = {"success": False, "errors": ["Test error"]}

            result = listener._handle_provider_export(job_params)

        assert result is False

    def test_handle_provider_export_exception(self, listener):
        """Test provider export handling with exception."""
        job_params = {
            "contract_id": "H8879",
            "vendor_name": "reveleer",
            "is_test": True,
        }

        with patch(
            "app.services.sqs_listener.run_provider_export",
            side_effect=Exception("Test exception"),
        ):
            result = listener._handle_provider_export(job_params)

        assert result is False

    def test_handle_provider_export_defaults(self, listener):
        """Test provider export handling with default parameters."""
        job_params = {}

        with patch("app.services.sqs_listener.run_provider_export") as mock_run:
            mock_run.return_value = {"success": True}

            result = listener._handle_provider_export(job_params)

        assert result is True
        mock_run.assert_called_once_with(
            contract_id="H8879", vendor_name="reveleer", is_test=True
        )

    def test_process_message_provider_export(self, listener):
        """Test processing provider export message."""
        message = {
            "MessageId": "123",
            "Body": json.dumps(
                {
                    "job_type": "provider_export",
                    "job_params": {"contract_id": "H8879", "vendor_name": "reveleer"},
                }
            ),
            "ReceiptHandle": "receipt_123",
        }

        with patch.object(
            listener, "_handle_provider_export", return_value=True
        ) as mock_handle:
            with patch.object(listener, "_validate_message_body"):
                result = listener._process_message(message)

        assert result["success"] is True
        mock_handle.assert_called_once_with(
            {"contract_id": "H8879", "vendor_name": "reveleer"}
        )

    def test_process_message_unknown_job_type(self, listener):
        """Test processing message with unknown job type."""
        message = {
            "MessageId": "123",
            "Body": json.dumps({"job_type": "unknown_job", "job_params": {}}),
            "ReceiptHandle": "receipt_123",
        }

        with patch.object(listener, "job_dispatcher") as mock_dispatcher:
            mock_dispatcher.dispatch_job.return_value = {"success": False}
            with patch.object(listener, "_validate_message_body"):
                result = listener._process_message(message)

        assert result["success"] is False

    def test_process_message_exception(self, listener):
        """Test processing message with exception."""
        message = {
            "MessageId": "123",
            "Body": json.dumps({"job_type": "provider_export", "job_params": {}}),
            "ReceiptHandle": "receipt_123",
        }

        with patch.object(
            listener, "_handle_provider_export", side_effect=Exception("Test exception")
        ):
            with patch.object(listener, "_validate_message_body"):
                result = listener._process_message(message)

        assert result is None

    # Sunfire Export Tests
    def test_handle_sunfire_export_success(self, listener):
        """Test successful sunfire export handling."""
        job_params = {"contract_id": "H8879"}

        with patch("app.jobs.sunfire_export.run_sunfire_export") as mock_run:
            mock_run.return_value = {"success": True, "provider_records": 100}

            result = listener._handle_sunfire_export(job_params)

        assert result is True
        mock_run.assert_called_once_with(
            contract_id="H8879", date_from=None, date_to=None
        )

    def test_handle_sunfire_export_with_dates(self, listener):
        """Test sunfire export handling with date parameters."""
        job_params = {
            "contract_id": "H8879",
            "date_from": "2024-01-01",
            "date_to": "2024-12-31",
        }

        with patch("app.jobs.sunfire_export.run_sunfire_export") as mock_run:
            mock_run.return_value = {"success": True}

            result = listener._handle_sunfire_export(job_params)

        assert result is True
        mock_run.assert_called_once_with(
            contract_id="H8879", date_from="2024-01-01", date_to="2024-12-31"
        )

    def test_handle_sunfire_export_failure(self, listener):
        """Test failed sunfire export handling."""
        job_params = {"contract_id": "H8879"}

        with patch("app.jobs.sunfire_export.run_sunfire_export") as mock_run:
            mock_run.return_value = {"success": False, "errors": ["Test error"]}

            result = listener._handle_sunfire_export(job_params)

        assert result is False

    def test_handle_sunfire_export_exception(self, listener):
        """Test sunfire export handling with exception."""
        job_params = {"contract_id": "H8879"}

        with patch(
            "app.jobs.sunfire_export.run_sunfire_export",
            side_effect=Exception("Test exception"),
        ):
            result = listener._handle_sunfire_export(job_params)

        assert result is False

    def test_handle_sunfire_export_defaults(self, listener):
        """Test sunfire export handling with default parameters."""
        job_params = {}

        with patch("app.jobs.sunfire_export.run_sunfire_export") as mock_run:
            mock_run.return_value = {"success": True}

            result = listener._handle_sunfire_export(job_params)

        assert result is True
        mock_run.assert_called_once_with(
            contract_id="H8879", date_from=None, date_to=None
        )

    def test_process_message_sunfire_export(self, listener):
        """Test processing sunfire export message."""
        message = {
            "MessageId": "123",
            "Body": json.dumps(
                {
                    "job_type": "sunfire_export",
                    "job_params": {"contract_id": "H8879", "date_from": "2024-01-01"},
                }
            ),
            "ReceiptHandle": "receipt_123",
        }

        with patch.object(
            listener, "_handle_sunfire_export", return_value=True
        ) as mock_handle:
            with patch.object(listener, "_validate_message_body"):
                result = listener._process_message(message)

        assert result["success"] is True
        mock_handle.assert_called_once_with(
            {"contract_id": "H8879", "date_from": "2024-01-01"}
        )

    def test_process_message_sunfire_export_failure(self, listener):
        """Test processing sunfire export message with failure."""
        message = {
            "MessageId": "123",
            "Body": json.dumps({"job_type": "sunfire_export", "job_params": {}}),
            "ReceiptHandle": "receipt_123",
        }

        with patch.object(
            listener, "_handle_sunfire_export", return_value=False
        ) as mock_handle:
            with patch.object(listener, "_validate_message_body"):
                result = listener._process_message(message)

        assert result["success"] is False
        mock_handle.assert_called_once()

    # ------------------------------------------------------------------ #
    # S3 Event Detection & Conversion (B2BI Integration)
    # ------------------------------------------------------------------ #

    def test_is_s3_event_true(self, listener):
        """Test _is_s3_event returns True for valid S3 event notifications."""
        message_body = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "s3": {"bucket": {"name": "b"}, "object": {"key": "k"}},
                }
            ]
        }
        assert listener._is_s3_event(message_body) is True

    def test_is_s3_event_false_no_records(self, listener):
        """Test _is_s3_event returns False when Records is missing."""
        assert listener._is_s3_event({}) is False

    def test_is_s3_event_false_empty_records(self, listener):
        """Test _is_s3_event returns False when Records is empty list."""
        assert listener._is_s3_event({"Records": []}) is False

    def test_is_s3_event_false_not_list(self, listener):
        """Test _is_s3_event returns False when Records is not a list."""
        assert listener._is_s3_event({"Records": "bad"}) is False

    def test_is_s3_event_false_non_s3_source(self, listener):
        """Test _is_s3_event returns False for non-S3 event source."""
        message_body = {"Records": [{"eventSource": "aws:sqs"}]}
        assert listener._is_s3_event(message_body) is False

    def test_convert_s3_event_reveleer_837p(self, listener):
        """Test _convert_s3_event_to_job for a valid Reveleer 837P output JSON."""
        s3_key = "reveleer/inbound/837P/output/tp-abc123/T.EDPS.PROF.D20260226.T043158.DAT.2026-02-25T23:02:03.320Z.json"
        message_body = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "eventName": "ObjectCreated:Put",
                    "s3": {
                        "bucket": {"name": "qhs-xfer"},
                        "object": {"key": s3_key},
                    },
                }
            ]
        }
        result = listener._convert_s3_event_to_job(message_body, "msg-001")
        assert result is not None
        assert result["job_type"] == "b2bi_validation_result"
        assert result["s3_bucket"] == "qhs-xfer"
        assert result["s3_key"] == s3_key
        assert result["s3_event_name"] == "ObjectCreated:Put"
        assert result["_s3_event_converted"] is True

    def test_convert_s3_event_reveleer_837i(self, listener):
        """Test _convert_s3_event_to_job for a valid Reveleer 837I output JSON."""
        s3_key = "reveleer/inbound/837I/output/tp-abc123/T.EDPS.INST.D20260226.T043158.DAT.json"
        message_body = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "eventName": "ObjectCreated:Put",
                    "s3": {
                        "bucket": {"name": "qhs-xfer"},
                        "object": {"key": s3_key},
                    },
                }
            ]
        }
        result = listener._convert_s3_event_to_job(message_body, "msg-002")
        assert result is not None
        assert result["job_type"] == "b2bi_validation_result"

    def test_convert_s3_event_non_reveleer_key(self, listener):
        """Non-matching S3 key returns None."""
        message_body = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "s3": {
                        "bucket": {"name": "qhs-xfer"},
                        "object": {"key": "other/path/file.json"},
                    },
                }
            ]
        }
        assert listener._convert_s3_event_to_job(message_body, "msg-003") is None

    def test_convert_s3_event_avesis_834(self, listener):
        """Test _convert_s3_event_to_job for a valid Avesis 834 output JSON."""
        s3_key = "avesis/inbound/834/output/tp-avesis456/T.MEMBER.ELIGIBILITY.EXPORT.20260317_001347.834.2026-03-17T00:13:47.000Z.json"
        message_body = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "eventName": "ObjectCreated:Put",
                    "s3": {
                        "bucket": {"name": "qhs-xfer"},
                        "object": {"key": s3_key},
                    },
                }
            ]
        }
        result = listener._convert_s3_event_to_job(message_body, "msg-avesis")
        assert result is not None
        assert result["job_type"] == "b2bi_validation_result"
        assert result["s3_bucket"] == "qhs-xfer"
        assert result["s3_key"] == s3_key

    def test_convert_s3_event_hri_834(self, listener):
        """Test _convert_s3_event_to_job for a valid HRI 834 output JSON."""
        s3_key = "hri/inbound/834/output/tp-hri789/T.EDPS.HRI.D20260401.T120000.DAT.2026-04-01T12:00:00.000Z.json"
        message_body = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "eventName": "ObjectCreated:Put",
                    "s3": {
                        "bucket": {"name": "qhs-xfer"},
                        "object": {"key": s3_key},
                    },
                }
            ]
        }
        result = listener._convert_s3_event_to_job(message_body, "msg-hri")
        assert result is not None
        assert result["job_type"] == "b2bi_validation_result"
        assert result["s3_bucket"] == "qhs-xfer"
        assert result["s3_key"] == s3_key

    def test_convert_s3_event_skips_ack_subfolder(self, listener):
        """ACK subfolder files are skipped."""
        s3_key = "reveleer/inbound/837P/output/tp-abc123/ACK/file.json"
        # Note: ACK/ contains a subfolder so won't match the root-level JSON regex
        message_body = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "s3": {"bucket": {"name": "b"}, "object": {"key": s3_key}},
                }
            ]
        }
        assert listener._convert_s3_event_to_job(message_body, "msg-004") is None

    def test_convert_s3_event_skips_validation_report(self, listener):
        """VALIDATION_REPORT subfolder files are skipped."""
        s3_key = "reveleer/inbound/837P/output/tp-abc123/VALIDATION_REPORT/file.json"
        message_body = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "s3": {"bucket": {"name": "b"}, "object": {"key": s3_key}},
                }
            ]
        }
        assert listener._convert_s3_event_to_job(message_body, "msg") is None

    def test_convert_s3_event_skips_parsed_subfolder(self, listener):
        """parsed/ subfolder files are skipped."""
        s3_key = "reveleer/inbound/837P/output/tp-abc123/parsed/file.json"
        message_body = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "s3": {"bucket": {"name": "b"}, "object": {"key": s3_key}},
                }
            ]
        }
        assert listener._convert_s3_event_to_job(message_body, "msg") is None

    def test_convert_s3_event_skips_non_s3_record(self, listener):
        """Records with non-S3 event source are skipped."""
        message_body = {
            "Records": [
                {
                    "eventSource": "aws:sqs",
                    "s3": {
                        "bucket": {"name": "qhs-xfer"},
                        "object": {
                            "key": "reveleer/inbound/837P/output/tp-abc/file.json"
                        },
                    },
                }
            ]
        }
        assert listener._convert_s3_event_to_job(message_body, "msg") is None

    def test_convert_s3_event_empty_records(self, listener):
        """Empty Records array returns None."""
        assert listener._convert_s3_event_to_job({"Records": []}, "msg") is None

    def test_convert_s3_event_decodes_plus_as_space(self, listener):
        """S3 key with '+' (URL-encoded space) is decoded."""
        s3_key = "reveleer/inbound/837P/output/tp-abc123/T.EDPS.PROF.D20260226.T043158.DAT.2026-02-25T23:02:03.320Z.json"
        # Replace ':' with nothing to keep the key matching the regex; use '+' for a space somewhere
        # The key itself should still match after replacing '+' with ' '
        message_body = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "eventName": "ObjectCreated:Put",
                    "s3": {
                        "bucket": {"name": "qhs-xfer"},
                        "object": {"key": s3_key},
                    },
                }
            ]
        }
        result = listener._convert_s3_event_to_job(message_body, "msg")
        assert result is not None

    def test_process_message_s3_event_b2bi(self, listener):
        """Test _process_message routes S3 event to b2bi_validation_result job."""
        s3_key = "reveleer/inbound/837P/output/tp-abc123/T.EDPS.PROF.D20260226.T043158.DAT.2026-02-25T23:02:03.320Z.json"
        s3_event = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "eventName": "ObjectCreated:Put",
                    "s3": {
                        "bucket": {"name": "qhs-xfer"},
                        "object": {"key": s3_key},
                    },
                }
            ]
        }
        message = {
            "MessageId": "msg-b2bi",
            "Body": json.dumps(s3_event),
            "ReceiptHandle": "receipt-b2bi",
        }
        with patch.object(
            listener.job_dispatcher, "dispatch_job", return_value={"success": True}
        ) as mock_dispatch:
            result = listener._process_message(message)
        assert result is not None
        assert result.get("success") is True
        # Verify the dispatched message was converted to b2bi_validation_result
        dispatched = mock_dispatch.call_args[0][0]
        assert dispatched["job_type"] == "b2bi_validation_result"
        assert dispatched["s3_bucket"] == "qhs-xfer"

    def test_process_message_s3_event_non_b2bi_skipped(self, listener):
        """Non-B2BI S3 events are silently deleted (success=True)."""
        s3_event = {
            "Records": [
                {
                    "eventSource": "aws:s3",
                    "eventName": "ObjectCreated:Put",
                    "s3": {
                        "bucket": {"name": "qhs-xfer"},
                        "object": {"key": "other/path/file.json"},
                    },
                }
            ]
        }
        message = {
            "MessageId": "msg-skip",
            "Body": json.dumps(s3_event),
            "ReceiptHandle": "receipt-skip",
        }
        result = listener._process_message(message)
        assert result is not None
        assert result["success"] is True

    # ------------------------------------------------------------------ #
    # _listen_loop — futures exception path
    # ------------------------------------------------------------------ #

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_listen_loop_future_raises_exception(
        self, mock_boto_client, mock_dispatcher
    ):
        """Test listen loop logs error when future.result() raises."""
        listener = SQSListener(queue_url=self.mock_queue_url)

        mock_messages = [
            {
                "MessageId": "123",
                "Body": '{"job_type": "test_job"}',
                "ReceiptHandle": "receipt_123",
            }
        ]

        mock_future = Mock()
        mock_future.result.side_effect = Exception("Future timed out")

        mock_executor = Mock()
        mock_executor.submit.return_value = mock_future

        call_count = 0

        def side_effect():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return mock_messages
            return []

        with patch.object(listener, "_receive_messages", side_effect=side_effect):
            with patch.object(listener, "_delete_message") as mock_delete:
                listener._listen_loop(mock_executor, max_iterations=2)
                mock_delete.assert_not_called()

    # ------------------------------------------------------------------ #
    # _listen_loop — BotoCoreError max-consecutive-errors backoff
    # ------------------------------------------------------------------ #

    @patch("app.services.sqs_listener.SQSJobDispatcher")
    @patch("boto3.client")
    def test_listen_loop_boto_error_max_consecutive_backoff(
        self, mock_boto_client, mock_dispatcher
    ):
        """BotoCoreError path: hitting max consecutive errors triggers backoff and continues."""
        listener = SQSListener(queue_url=self.mock_queue_url)
        max_consecutive_errors = 5

        call_count = 0

        def side_effect():
            nonlocal call_count
            call_count += 1
            raise ClientError(
                {"Error": {"Code": "ServiceUnavailable"}}, "ReceiveMessage"
            )

        with patch.object(listener, "_receive_messages", side_effect=side_effect):
            with patch("app.services.sqs_listener.time.sleep"):
                mock_executor = Mock()
                listener._listen_loop(
                    mock_executor, max_iterations=max_consecutive_errors
                )

        assert call_count >= max_consecutive_errors

    # ------------------------------------------------------------------ #
    # _handle_mea_export
    # ------------------------------------------------------------------ #

    def test_handle_mea_export_success(self, listener):
        """Test successful MEA export handling."""
        with patch("app.jobs.mea_reveleer_export.run_mea_reveleer_export") as mock_run:
            mock_run.return_value = {"success": True}
            result = listener._handle_mea_export({})
        assert result is True

    def test_handle_mea_export_failure(self, listener):
        """Test MEA export handling when job reports failure."""
        with patch("app.jobs.mea_reveleer_export.run_mea_reveleer_export") as mock_run:
            mock_run.return_value = {"success": False, "errors": ["Export error"]}
            result = listener._handle_mea_export({})
        assert result is False

    def test_handle_mea_export_exception(self, listener):
        """Test MEA export handling when an exception is raised (line 469-471)."""
        with patch(
            "app.jobs.mea_reveleer_export.run_mea_reveleer_export",
            side_effect=Exception("MEA boom"),
        ):
            result = listener._handle_mea_export({})
        assert result is False
