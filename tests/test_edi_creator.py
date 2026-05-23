# tests/test_vendor_edi_service.py
import os
from unittest.mock import patch, MagicMock
import pytest
from jinja2 import TemplateNotFound, TemplateError

# Ensure TEMPLATE_PATH points to our test directory
@pytest.fixture(autouse=True)
def set_template_path(tmp_path, monkeypatch):
    # Create a temporary templates directory
    templates_dir = tmp_path / "templates"
    templates_dir.mkdir()
    monkeypatch.setenv("TEMPLATE_PATH", str(templates_dir))
    return templates_dir

@pytest.fixture
def valid_data():
    return {
        "sender_id": "SENDX",
        "receiver_id": "RECVX",
        "submitter_id": "SUBMIT123",
        "submitter_name": "ABC Health",
        "receiver_name": "Insurance Co",
        "date": "20250410",
        "time": "1300",
        "loop_data": "NM1*IL*1*DOE*JOHN****MI*123456789~",
        "segment_count": "10"
    }

@pytest.fixture
def service():
    # Import inside fixture so TEMPLATE_PATH is set
    from app.utils.edi_creator import VendorEDIService
    return VendorEDIService()

# Helper to write a simple template
@pytest.fixture
def simple_template(set_template_path):
    # Template uses all keys in valid_data
    content = (
        "ISA*{{ sender_id }}*{{ receiver_id }}*{{ submitter_id }}~\n"
        "GS*{{ loop_data }}~"
    )
    file_path = set_template_path / "test_template.j2"
    file_path.write_text(content)
    return "test_template.j2"

# Test for successful EDI generation
def test_generate_edi_success(service, valid_data, simple_template):
    edi_str = service.generate_edi(
        vendor="vendor1",
        edi_type="837P",
        context=valid_data,
        template_path=simple_template
    )
    assert "ISA*SENDX*RECVX" in edi_str
    assert edi_str.strip().endswith("~")

# Test for missing template argument
def test_generate_edi_missing_template_arg(service, valid_data):
    with pytest.raises(ValueError, match="Missing template for vendor=vendor1, type=837P"):
        service.generate_edi(
            vendor="vendor1",
            edi_type="837P",
            context=valid_data,
            template_path=""
        )

# Test for TemplateNotFound when file does not exist
def test_generate_edi_template_not_found(service, valid_data):
    with pytest.raises(TemplateNotFound):
        service.generate_edi(
            vendor="vendor1",
            edi_type="837P",
            context=valid_data,
            template_path="nonexistent.j2"
        )

# Test for rendering exception due to missing data
def test_generate_edi_render_exception(service, valid_data, simple_template):
    broken_data = valid_data.copy()
    # Remove required key to trigger StrictUndefined
    broken_data.pop("sender_id", None)
    with pytest.raises(TemplateError) as exc:
        service.generate_edi(
            vendor="vendor1",
            edi_type="837P",
            context=broken_data,
            template_path=simple_template
        )
    assert "'sender_id' is undefined" in str(exc.value)
