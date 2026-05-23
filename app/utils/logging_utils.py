import logging
import os
from dotenv import load_dotenv
from opentelemetry import _logs, trace
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.utils.secrets_manager_utils import SecretsManagerUtils

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry import metrics



# Load environment variables from .env file
load_dotenv()

SERVICE_NAME_KEY = "service.name"

def load_otel_config():
    """
    Loads OpenTelemetry configuration from environment variables and secrets manager.
    """
    secrets_manager = SecretsManagerUtils(os.getenv("AWS_REGION"))
    secret = secrets_manager.get_secret(os.getenv("OTEL_SECRET_NAME"))

    if "error" in secret:
        return '', ''
    # Extract the OpenTelemetry configuration from the secret

    service_name = os.getenv("SERVICE_NAME")
    otel_collector_url = secret.get("OTEL_COLLECTOR_URL")

    return service_name, otel_collector_url


# Load OpenTelemetry configuration
SERVICE_NAME, OTEL_COLLECTOR_URL = load_otel_config()

def setup_metrics():
    resource = Resource(attributes={SERVICE_NAME_KEY: SERVICE_NAME})

    exporter = OTLPMetricExporter(endpoint=f"{OTEL_COLLECTOR_URL}/v1/metrics")
    reader = PeriodicExportingMetricReader(exporter)

    provider = MeterProvider(resource=resource, metric_readers=[reader])
    metrics.set_meter_provider(provider)

    meter = metrics.get_meter(SERVICE_NAME)
    return meter

def setup_logging():
    """
    Configures the logging system to log to both console and Signoz via OpenTelemetry.
    """

    logger = logging.getLogger(SERVICE_NAME)

    # Check if handlers are already attached to avoid adding them multiple times
    if logger.hasHandlers():
        return logger

    # Create a resource for the service name
    resource = Resource(attributes={SERVICE_NAME_KEY: SERVICE_NAME})

    # Set up OpenTelemetry LoggerProvider with resource
    provider = LoggerProvider(resource=resource)

    # Set up OTLP Log Exporter to send logs to Signoz
    exporter = OTLPLogExporter(endpoint=f"{OTEL_COLLECTOR_URL}/v1/logs")
    processor = BatchLogRecordProcessor(exporter)
    provider.add_log_record_processor(processor)

    # Set the OpenTelemetry logging provider
    _logs.set_logger_provider(provider)

    # Set up basic logging configuration
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s"
    )

    # Add OpenTelemetry LoggingHandler to send logs to Signoz
    handler = LoggingHandler(level=logging.INFO, logger_provider=provider)
    logger.addHandler(handler)

    return logger


def get_logger(name: str = "app_logger") -> logging.Logger:
    """Returns a configured logger that sends logs to both console and Signoz."""

    # Initialize OpenTelemetry logging configuration (only once)
    logger = logging.getLogger(name)
    
    # Set the logger level based on the environment variable
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    logger.setLevel(getattr(logging, log_level, logging.INFO))

    # Avoid adding duplicate handlers
    if not logger.hasHandlers():
        setup_logging()  # Set up logging only if no handlers are present

    formatter = logging.Formatter(
        fmt="%(asctime)s - [%(levelname)s] - %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Console logger
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    return logger


def setup_tracing():
    resource = Resource(attributes={SERVICE_NAME_KEY: SERVICE_NAME})

    provider = TracerProvider(resource=resource)
    trace.set_tracer_provider(provider)

    exporter = OTLPSpanExporter(endpoint=f"{OTEL_COLLECTOR_URL}/v1/traces")
    processor = BatchSpanProcessor(exporter)
    provider.add_span_processor(processor)

    tracer = trace.get_tracer(SERVICE_NAME)
    return tracer
