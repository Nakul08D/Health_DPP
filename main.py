import os
import threading
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from test_data import testData
import uvicorn

# App-specific imports
from app.constants import Environment, ConfigKeys, Defaults
from app.services.edi_processor import EDIProcessor
from app.api.health import router as health_router

# Logging and Tracing
from app.utils.logging_utils import setup_metrics, setup_tracing, setup_logging

# --- Load environment variables ---
load_dotenv()
env = os.getenv(ConfigKeys.API_ENV, Defaults.ENVIRONMENT)

# --- Setup OpenTelemetry ---
# setup_tracing()  # Set up tracing using the existing setup_tracing from logging_utils
logger = setup_logging()
# meter = setup_metrics()

# Example: create a counter metric
# request_counter = meter.create_counter(
#    name="http_requests_total",
#    description="Total number of HTTP requests",
# )

# Somewhere in your app logic:
# request_counter.add(1, attributes={"endpoint": "/health", "method": "GET"})

# --- SQS Listener ---
_sqs_listener = None
_sqs_thread = None
_sqs_stop_event = threading.Event()
_sqs_lock = threading.Lock()


def _run_sqs_listener_with_restart() -> None:
    global _sqs_listener

    while not _sqs_stop_event.is_set():
        try:
            from app.services.sqs_listener import SQSListener

            with _sqs_lock:
                if _sqs_stop_event.is_set():
                    break
                _sqs_listener = SQSListener()

            # Double-check stop event after lock release to close the small window
            # between listener creation and start()
            if _sqs_stop_event.is_set():
                break

            logger.info("🟢 SQS Listener started")
            _sqs_listener.start()  # blocks until stopped or crashes
        except SystemExit as e:  # NOSONAR - sys.exit() from a job must restart the listener, not terminate the process
            logger.error(
                f"SQS Listener exited via sys.exit() — restarting: {e}", exc_info=True
            )
        except Exception as e:
            logger.error(f"SQS Listener crashed: {e}", exc_info=True)

        if _sqs_stop_event.is_set():
            break

        logger.warning("SQS Listener exited unexpectedly — restarting in 10s...")
        _sqs_stop_event.wait(timeout=10)

    logger.info("🛑 SQS Listener supervisor stopped")


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _sqs_thread

    sqs_queue_url = os.getenv("SQS_QUEUE_URL")
    if sqs_queue_url:
        _sqs_stop_event.clear()
        _sqs_thread = threading.Thread(
            target=_run_sqs_listener_with_restart, daemon=True, name="sqs-listener"
        )
        _sqs_thread.start()
    else:
        logger.warning("SQS_QUEUE_URL not set — SQS Listener will not start")

    yield

    if _sqs_thread and _sqs_thread.is_alive():
        logger.info("🛑 Shutting down SQS Listener...")
        _sqs_stop_event.set()
        with _sqs_lock:
            current_listener = _sqs_listener
        if current_listener:
            current_listener.stop()
        _sqs_thread.join(timeout=10)
        if _sqs_thread.is_alive():
            logger.warning("SQS Listener thread did not stop cleanly within timeout")


# --- FastAPI app creation ---
docs_url = None if env == Environment.PRODUCTION else "/docs"
redoc_url = None if env == Environment.PRODUCTION else "/redoc"

app = FastAPI(
    title="Data Pipelines API",
    description="API for data pipelines",
    version="0.1.0",
    docs_url=docs_url,
    redoc_url=redoc_url,
    lifespan=lifespan,
)

# --- CORS Middleware ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Include API routers ---
app.include_router(health_router)


# --- Main Entry Point ---
if __name__ == "__main__":
    host = os.getenv(ConfigKeys.API_HOST, Defaults.HOST)
    port = int(os.getenv(ConfigKeys.API_PORT, Defaults.PORT))

    logger.info(f"🚀 Starting API server on http://{host}:{port}")
    uvicorn.run(
        "main:app", host=host, port=port, reload=(env == Environment.DEVELOPMENT)
    )
