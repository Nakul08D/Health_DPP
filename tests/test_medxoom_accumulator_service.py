from unittest.mock import MagicMock, patch
from pathlib import Path

import pytest

from app.services.medxoom_accumulator_service import MedxoomAccumulatorService


@pytest.fixture
def service(tmp_path):
    svc = MedxoomAccumulatorService()
    svc.generator = MagicMock()
    svc.generator.generate_filename.return_value = "file.txt"
    svc.generator.generate_file.return_value = {"success": True}
    return svc


# ---------- api params ----------

def test_build_api_params_default(service):
    params = service._build_api_params(None)
    assert params["limit"] == 1000


def test_build_api_params_existing(service):
    params = service._build_api_params({"limit": 5})
    assert params["limit"] == 5


# ---------- pagination ----------

def test_should_continue_pagination_true(service):
    assert service._should_continue_pagination(
        {"has_next": True, "total_pages": 3}, 1
    )


def test_should_continue_pagination_false(service):
    assert not service._should_continue_pagination(
        {"has_next": False}, 1
    )


# ---------- fetch ----------
def test_fetch_page_invalid_response(service):
    service.rest_client.fetch_data = MagicMock(return_value="invalid")

    params = {"limit": 10}
    result = service._fetch_page(params, 1)

    assert result is None


# ---------- uploads ----------

def test_handle_upload_results_success(tmp_path, service):
    f = tmp_path / "x.txt"
    f.write_text("x")

    result = service._handle_upload_results(
        [("S3", True), ("SFTP", False)],
        str(f)
    )
    assert result is True
    assert not f.exists()


def test_handle_upload_results_failure(tmp_path, service):
    f = tmp_path / "x.txt"
    f.write_text("x")

    result = service._handle_upload_results(
        [("S3", False), ("SFTP", False)],
        str(f)
    )
    assert result is False
    assert f.exists()


def test_perform_uploads(service):
    service._upload_to_s3 = MagicMock(return_value=True)
    service.upload_to_sftp = MagicMock(return_value=False)
    service._handle_upload_results = MagicMock(return_value=True)

    assert service._perform_uploads("x", "y") is True


# ---------- process ----------

def test_process_accumulator_no_data(service):
    service.fetch_accumulator_data = MagicMock(return_value=[])
    assert service.process_accumulator_file() is False


def test_process_accumulator_local_env(service, monkeypatch):
    monkeypatch.setattr(service, "api_env", "local")
    service.fetch_accumulator_data = MagicMock(return_value=[{"x": 1}])
    assert service.process_accumulator_file() is True


def test_process_accumulator_exception(service):
    service.fetch_accumulator_data = MagicMock(side_effect=Exception("boom"))
    assert service.process_accumulator_file() is False
