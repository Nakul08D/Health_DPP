import os
import pytest
from fastapi.testclient import TestClient

# Set AWS region early at import time so module imports (which may create boto3 clients)
# do not fail with NoRegionError during test collection.
os.environ.setdefault("AWS_REGION", "us-east-1")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")


def pytest_configure(config):
    """Register custom pytest marks."""
    config.addinivalue_line(
        "markers",
        "integration: marks tests as integration tests (may be slower or require external resources)",
    )


@pytest.fixture
def test_client():
    """
    Create a FastAPI test client for API testing.

    Provides a TestClient instance configured with the main FastAPI app,
    including all registered routers (health, jobs, etc.).
    """
    from main import app

    return TestClient(app)
