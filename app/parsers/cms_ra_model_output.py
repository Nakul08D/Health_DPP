"""Parser for inbound CMS Part C Risk Adjustment Model Output files."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from app.parsers.cms_ra_model_output_layouts import (
    CommonBeneficiaryFieldMapping,
    DETAIL_LAYOUTS,
    DetailLayout,
)


EXPECTED_RECORD_LENGTH = 200
HEADER_RECORD_TYPE = "1"
TRAILER_RECORD_TYPE = "3"


class CMSRAModelOutputParseError(ValueError):
    """Raised when a CMS RA model output file cannot be parsed safely."""


@dataclass(frozen=True)
class ParsedCMSRAModelOutputFile:
    header: dict
    trailer: dict
    details: list[dict]
    line_count: int


@dataclass
class _ParseState:
    """Mutable parse state while iterating through file records."""

    header: dict | None = None
    trailer: dict | None = None
    details: list[dict] = field(default_factory=list)


def slice_field(line: str, start_pos_1_based: int, end_pos_1_based: int) -> str:
    """Slice a fixed-width field using 1-based inclusive positions."""

    return line[start_pos_1_based - 1 : end_pos_1_based]


def normalize_string(value: str) -> str | None:
    """Normalize a fixed-width string field."""

    normalized = value.strip()
    return normalized or None


def parse_char_flag(value: str) -> bool | str | None:
    """Parse a 1-character CMS flag into a boolean when possible."""

    normalized = normalize_string(value)
    if normalized is None:
        return None

    upper_value = normalized.upper()
    if upper_value in {"1", "Y"}:
        return True
    if upper_value in {"0", "N"}:
        return False
    return normalized


def parse_date_yyyymmdd(value: str) -> date | None:
    """Parse a CCYYMMDD date field."""

    normalized = normalize_string(value)
    if normalized is None or normalized == "00000000":
        return None

    if len(normalized) != 8 or not normalized.isdigit():
        return None

    year = int(normalized[0:4])
    month = int(normalized[4:6])
    day = int(normalized[6:8])
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_common_beneficiary_fields(
    line: str,
    mapping: CommonBeneficiaryFieldMapping,
) -> dict:
    """Parse common beneficiary fields shared by detail layouts."""

    return {
        "mbi": normalize_string(slice_field(line, *mapping.mbi)),
        "beneficiary_last_name": normalize_string(
            slice_field(line, *mapping.beneficiary_last_name)
        ),
        "beneficiary_first_name": normalize_string(
            slice_field(line, *mapping.beneficiary_first_name)
        ),
        "beneficiary_initial": normalize_string(
            slice_field(line, *mapping.beneficiary_initial)
        ),
        "date_of_birth": parse_date_yyyymmdd(slice_field(line, *mapping.date_of_birth)),
        "sex_code": normalize_string(slice_field(line, *mapping.sex_code)),
    }


def validate_line_length(line: str) -> None:
    """Ensure every line matches the fixed CMS length."""

    if len(line) != EXPECTED_RECORD_LENGTH:
        raise CMSRAModelOutputParseError(
            f"Expected {EXPECTED_RECORD_LENGTH} characters, got {len(line)}"
        )


def parse_header(line: str) -> dict:
    """Parse a header record."""

    validate_line_length(line)
    record_type = slice_field(line, 1, 1)
    if record_type != HEADER_RECORD_TYPE:
        raise CMSRAModelOutputParseError(
            f"Expected header record type {HEADER_RECORD_TYPE}, got {record_type!r}"
        )

    payment_year_month = normalize_string(slice_field(line, 15, 20))
    payment_year = None
    payment_month = None
    if payment_year_month is not None:
        if len(payment_year_month) != 6 or not payment_year_month.isdigit():
            raise CMSRAModelOutputParseError(
                f"Invalid payment year/month value {payment_year_month!r}"
            )
        payment_year = int(payment_year_month[:4])
        payment_month = int(payment_year_month[4:6])
        if not 1 <= payment_month <= 12:
            raise CMSRAModelOutputParseError(
                f"Invalid payment year/month value {payment_year_month!r}"
            )

    return {
        "record_type": record_type,
        "contract_number": normalize_string(slice_field(line, 2, 6)),
        "run_date": parse_date_yyyymmdd(slice_field(line, 7, 14)),
        "payment_year_month": payment_year_month,
        "payment_year": payment_year,
        "payment_month": payment_month,
        "raw_line": line,
    }


def parse_trailer(line: str) -> dict:
    """Parse a trailer record."""

    validate_line_length(line)
    record_type = slice_field(line, 1, 1)
    if record_type != TRAILER_RECORD_TYPE:
        raise CMSRAModelOutputParseError(
            f"Expected trailer record type {TRAILER_RECORD_TYPE}, got {record_type!r}"
        )

    total_record_count = normalize_string(slice_field(line, 7, 15))
    if total_record_count is not None and not total_record_count.isdigit():
        raise CMSRAModelOutputParseError(
            f"Invalid trailer total record count value {total_record_count!r}"
        )
    return {
        "record_type": record_type,
        "contract_number": normalize_string(slice_field(line, 2, 6)),
        "total_record_count": int(total_record_count) if total_record_count else None,
        "raw_line": line,
    }


def supported_detail_record_types_for_payment_year(payment_year: int) -> set[str]:
    """Return the active detail record types for the given payment year."""

    return {
        record_type
        for record_type, layout in DETAIL_LAYOUTS.items()
        if layout.valid_from_payment_year <= payment_year <= layout.valid_to_payment_year
    }


def get_detail_layout(record_type: str, payment_year: int) -> DetailLayout:
    """Get a layout for a supported detail record type and payment year."""

    layout = DETAIL_LAYOUTS.get(record_type)
    if layout is None:
        raise CMSRAModelOutputParseError(f"Unsupported detail record type {record_type!r}")

    if payment_year < 2025:
        raise CMSRAModelOutputParseError(
            f"Payment year {payment_year} is out of scope; only PY2025+ is supported"
        )

    if not (layout.valid_from_payment_year <= payment_year <= layout.valid_to_payment_year):
        raise CMSRAModelOutputParseError(
            f"Record type {record_type!r} is not active for payment year {payment_year}"
        )

    return layout


def _parse_payload_field(line: str, start: int, end: int) -> bool | int | str | None:
    raw_value = slice_field(line, start, end)
    if start == end:
        return parse_char_flag(raw_value)

    normalized = normalize_string(raw_value)
    if normalized is None:
        return None
    if normalized.isdigit():
        return int(normalized)
    return normalized


def _parse_detail_with_layout(
    line: str,
    layout: DetailLayout,
    payment_year: int,
    payment_month: int | None,
) -> dict:
    validate_line_length(line)

    if slice_field(line, 1, 1) != layout.record_type:
        raise CMSRAModelOutputParseError(
            f"Expected record type {layout.record_type!r}, got {slice_field(line, 1, 1)!r}"
        )

    common_fields = parse_common_beneficiary_fields(line, layout.common_fields)

    parsed_payload_json: dict[str, bool | int | str | None] = {}
    for offset, key in enumerate(layout.sequential_keys):
        position = layout.sequential_start + offset
        parsed_payload_json[key] = parse_char_flag(slice_field(line, position, position))

    for key, start, end in layout.extra_fields:
        parsed_payload_json[key] = _parse_payload_field(line, start, end)

    is_pace = layout.default_is_pace
    if (
        layout.pace_ambiguity_starts_in_payment_year is not None
        and payment_year >= layout.pace_ambiguity_starts_in_payment_year
    ):
        parsed_payload_json["pace_status_ambiguous_for_payment_year"] = True
        is_pace = False

    return {
        "record_type": layout.record_type,
        "model_version": layout.model_version,
        "is_pace": is_pace,
        "is_esrd": layout.default_is_esrd,
        "payment_year": payment_year,
        "payment_month": payment_month,
        "parsed_payload_json": parsed_payload_json,
        "raw_line": line,
        **common_fields,
    }


def parse_detail_b(
    line: str,
    payment_year: int,
    payment_month: int | None = None,
) -> dict:
    """Parse detail record type B."""

    return _parse_detail_with_layout(line, get_detail_layout("B", payment_year), payment_year, payment_month)


def parse_detail_j(
    line: str,
    payment_year: int,
    payment_month: int | None = None,
) -> dict:
    """Parse detail record type J."""

    return _parse_detail_with_layout(line, get_detail_layout("J", payment_year), payment_year, payment_month)


def parse_detail_k(
    line: str,
    payment_year: int,
    payment_month: int | None = None,
) -> dict:
    """Parse detail record type K."""

    return _parse_detail_with_layout(line, get_detail_layout("K", payment_year), payment_year, payment_month)


def parse_detail_l(
    line: str,
    payment_year: int,
    payment_month: int | None = None,
) -> dict:
    """Parse detail record type L."""

    return _parse_detail_with_layout(line, get_detail_layout("L", payment_year), payment_year, payment_month)


def parse_detail_m(
    line: str,
    payment_year: int,
    payment_month: int | None = None,
) -> dict:
    """Parse detail record type M."""

    return _parse_detail_with_layout(line, get_detail_layout("M", payment_year), payment_year, payment_month)


DETAIL_PARSERS: dict[str, Callable[[str, int, int | None], dict]] = {
    "B": parse_detail_b,
    "J": parse_detail_j,
    "K": parse_detail_k,
    "L": parse_detail_l,
    "M": parse_detail_m,
}


def parse_detail_line(
    line: str,
    payment_year: int,
    payment_month: int | None = None,
) -> dict:
    """Dispatch detail parsing by record type."""

    record_type = slice_field(line, 1, 1)
    try:
        parser = DETAIL_PARSERS[record_type]
    except KeyError as exc:
        raise CMSRAModelOutputParseError(
            f"Unsupported detail record type {record_type!r} for payment year {payment_year}"
        ) from exc
    return parser(line, payment_year, payment_month)


def _ensure_not_after_trailer(state: _ParseState, line_number: int) -> None:
    if state.trailer is not None:
        raise CMSRAModelOutputParseError(
            f"Encountered record after trailer on line {line_number}"
        )


def _try_parse_header_record(record_type: str, line: str, state: _ParseState) -> bool:
    if record_type != HEADER_RECORD_TYPE:
        return False
    if state.header is not None:
        raise CMSRAModelOutputParseError("Multiple header records found")
    state.header = parse_header(line)
    return True


def _try_parse_trailer_record(record_type: str, line: str, state: _ParseState) -> bool:
    if record_type != TRAILER_RECORD_TYPE:
        return False
    if state.trailer is not None:
        raise CMSRAModelOutputParseError("Multiple trailer records found")
    state.trailer = parse_trailer(line)
    return True


def _require_header_payment_context(state: _ParseState, line_number: int) -> tuple[int, int | None]:
    if state.header is None:
        raise CMSRAModelOutputParseError(
            f"Encountered detail record before header on line {line_number}"
        )

    payment_year = state.header["payment_year"]
    if payment_year is None:
        raise CMSRAModelOutputParseError("Header payment year/month is required")
    return payment_year, state.header["payment_month"]


def _validate_file_summary(state: _ParseState, line_count: int) -> tuple[dict, dict]:
    if state.header is None:
        raise CMSRAModelOutputParseError("Header record is required")
    if state.trailer is None:
        raise CMSRAModelOutputParseError("Trailer record is required")

    if (
        state.trailer["total_record_count"] is not None
        and state.trailer["total_record_count"] != line_count
    ):
        raise CMSRAModelOutputParseError(
            "Trailer total record count does not match parsed line count"
        )

    header_contract = state.header.get("contract_number")
    trailer_contract = state.trailer.get("contract_number")
    if header_contract and trailer_contract and header_contract != trailer_contract:
        raise CMSRAModelOutputParseError(
            "Trailer contract number does not match header contract number"
        )

    return state.header, state.trailer


def parse_model_output_lines(lines: list[str]) -> ParsedCMSRAModelOutputFile:
    """Parse and validate a full CMS RA model output file."""

    if not lines:
        raise CMSRAModelOutputParseError("File is empty")

    state = _ParseState()

    for line_number, line in enumerate(lines, start=1):
        validate_line_length(line)
        _ensure_not_after_trailer(state, line_number)

        record_type = slice_field(line, 1, 1)
        if _try_parse_header_record(record_type, line, state):
            continue
        if _try_parse_trailer_record(record_type, line, state):
            continue

        payment_year, payment_month = _require_header_payment_context(state, line_number)
        state.details.append(parse_detail_line(line, payment_year, payment_month))

    header, trailer = _validate_file_summary(state, len(lines))

    return ParsedCMSRAModelOutputFile(
        header=header,
        trailer=trailer,
        details=state.details,
        line_count=len(lines),
    )
