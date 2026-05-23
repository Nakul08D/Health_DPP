from datetime import date

import pytest

from app.parsers.cms_ra_model_output import (
    CMSRAModelOutputParseError,
    parse_detail_j,
    parse_detail_k,
    parse_detail_line,
    parse_header,
    parse_model_output_lines,
    parse_trailer,
    validate_line_length,
)
from app.parsers.cms_ra_model_output_layouts import DETAIL_LAYOUTS


def _blank_line() -> list[str]:
    return [" "] * 200


def _write_field(chars: list[str], start: int, end: int, value: str) -> None:
    width = end - start + 1
    rendered = value[:width].ljust(width)
    chars[start - 1 : end] = list(rendered)


def build_header(
    contract_number: str = "H1234",
    run_date: str = "20260131",
    payment_year_month: str = "202501",
) -> str:
    chars = _blank_line()
    _write_field(chars, 1, 1, "1")
    _write_field(chars, 2, 6, contract_number)
    _write_field(chars, 7, 14, run_date)
    _write_field(chars, 15, 20, payment_year_month)
    return "".join(chars)


def build_trailer(contract_number: str = "H1234", total_count: int = 4) -> str:
    chars = _blank_line()
    _write_field(chars, 1, 1, "3")
    _write_field(chars, 2, 6, contract_number)
    _write_field(chars, 7, 15, f"{total_count:09d}")
    return "".join(chars)


def build_detail(
    record_type: str,
    *,
    mbi: str = "1EG4TE5MK73",
    last_name: str = "SMITH",
    first_name: str = "JOHN",
    initial: str = "Q",
    dob: str = "19500101",
    sex: str = "1",
    enabled_flags: dict[str, str] | None = None,
    payment_hcc_count: str | None = None,
) -> str:
    layout = DETAIL_LAYOUTS[record_type]
    chars = _blank_line()
    _write_field(chars, 1, 1, record_type)

    common = layout.common_fields
    _write_field(chars, *common.mbi, mbi)
    _write_field(chars, *common.beneficiary_last_name, last_name)
    _write_field(chars, *common.beneficiary_first_name, first_name)
    _write_field(chars, *common.beneficiary_initial, initial)
    _write_field(chars, *common.date_of_birth, dob)
    _write_field(chars, *common.sex_code, sex)

    for offset in range(len(layout.sequential_keys)):
        position = layout.sequential_start + offset
        _write_field(chars, position, position, "0")

    for key, value in (enabled_flags or {}).items():
        offset = layout.sequential_keys.index(key)
        position = layout.sequential_start + offset
        _write_field(chars, position, position, value)

    if payment_hcc_count is not None:
        for key, start, end in layout.extra_fields:
            if key == "payment_hcc_count":
                _write_field(chars, start, end, payment_hcc_count)

    return "".join(chars)


def test_line_length_validation() -> None:
    with pytest.raises(CMSRAModelOutputParseError):
        validate_line_length("X" * 199)


def test_record_type_dispatch() -> None:
    detail = build_detail("J")
    parsed = parse_detail_line(detail, payment_year=2025, payment_month=1)
    assert parsed["record_type"] == "J"


def test_header_parsing() -> None:
    parsed = parse_header(build_header())
    assert parsed["contract_number"] == "H1234"
    assert parsed["run_date"] == date(2026, 1, 31)
    assert parsed["payment_year_month"] == "202501"
    assert parsed["payment_year"] == 2025
    assert parsed["payment_month"] == 1


def test_header_rejects_invalid_payment_month() -> None:
    with pytest.raises(CMSRAModelOutputParseError, match="Invalid payment year/month"):
        parse_header(build_header(payment_year_month="202513"))


def test_trailer_parsing() -> None:
    parsed = parse_trailer(build_trailer(total_count=12))
    assert parsed["contract_number"] == "H1234"
    assert parsed["total_record_count"] == 12


def test_trailer_parsing_rejects_non_numeric_total_count() -> None:
    invalid_trailer = build_trailer(total_count=12).replace("000000012", "0000000AB", 1)

    with pytest.raises(CMSRAModelOutputParseError, match="Invalid trailer total record count"):
        parse_trailer(invalid_trailer)


def test_detail_parser_j() -> None:
    detail = build_detail(
        "J",
        enabled_flags={"medicaid": "1", "hcc_001": "1", "schizophrenia_chf": "1"},
        payment_hcc_count="03",
    )
    parsed = parse_detail_j(detail, payment_year=2025, payment_month=1)

    assert parsed["model_version"] == "V24"
    assert parsed["is_pace"] is False
    assert parsed["is_esrd"] is False
    assert parsed["mbi"] == "1EG4TE5MK73"
    assert parsed["beneficiary_last_name"] == "SMITH"
    assert parsed["date_of_birth"] == date(1950, 1, 1)
    assert parsed["parsed_payload_json"]["medicaid"] is True
    assert parsed["parsed_payload_json"]["hcc_001"] is True
    assert parsed["parsed_payload_json"]["payment_hcc_count"] == 3


def test_detail_parser_k() -> None:
    detail = build_detail(
        "K",
        enabled_flags={"medicaid": "1", "hcc_085": "1", "disabled_hcc_85": "1"},
    )
    parsed = parse_detail_k(detail, payment_year=2025, payment_month=1)

    assert parsed["model_version"] == "V22"
    assert parsed["is_pace"] is True
    assert parsed["is_esrd"] is False
    assert parsed["parsed_payload_json"]["medicaid"] is True
    assert parsed["parsed_payload_json"]["hcc_085"] is True
    assert parsed["parsed_payload_json"]["disabled_hcc_85"] is True


def test_successful_end_to_end_parse_of_mixed_file() -> None:
    lines = [
        build_header(),
        build_detail("J", enabled_flags={"hcc_001": "1"}, payment_hcc_count="01"),
        build_detail("K", enabled_flags={"hcc_085": "1"}),
        build_trailer(total_count=4),
    ]

    parsed = parse_model_output_lines(lines)

    assert parsed.line_count == 4
    assert parsed.header["payment_year"] == 2025
    assert parsed.trailer["total_record_count"] == 4
    assert [detail["record_type"] for detail in parsed.details] == ["J", "K"]


def test_trailer_count_mismatch_failure() -> None:
    lines = [
        build_header(),
        build_detail("J"),
        build_trailer(total_count=99),
    ]

    with pytest.raises(CMSRAModelOutputParseError, match="Trailer total record count"):
        parse_model_output_lines(lines)


def test_rejects_records_after_trailer() -> None:
    lines = [
        build_header(),
        build_trailer(total_count=2),
        build_detail("J"),
    ]

    with pytest.raises(CMSRAModelOutputParseError, match="after trailer"):
        parse_model_output_lines(lines)


def test_unsupported_record_type_failure() -> None:
    unsupported = build_detail("J").replace("J", "E", 1)
    lines = [build_header(), unsupported, build_trailer(total_count=3)]

    with pytest.raises(CMSRAModelOutputParseError, match="Unsupported detail record type"):
        parse_model_output_lines(lines)
