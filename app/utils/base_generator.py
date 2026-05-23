"""
Shared Base Generator.

This class centralizes common delimited-file generation logic to eliminate duplication.

Concrete generators should ONLY provide:
- layout_path
- optional overrides if behavior truly differs
"""

import json
import os
import shutil
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

from app.utils.logging_utils import get_logger

logger = get_logger(__name__)

# ---------------- Constants ----------------

SUPPORTED_DATE_FORMATS = [
    "%Y%m%d",
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%Y/%m/%d",
]

SUPPORTED_DATE_OUTPUT_FORMATS = {
    "YYYYMMDD": "%Y%m%d",
    "YYYY-MM-DD": "%Y-%m-%d",
    "MM/DD/YYYY": "%m/%d/%Y",
}

FILE_EXT_TXT = ".txt"
FILE_EXT_CSV = ".csv"
FILE_EXT_XLSX = ".xlsx"
KNOWN_FILE_EXTENSIONS = {FILE_EXT_TXT, FILE_EXT_CSV, FILE_EXT_XLSX}

class BaseGenerator:
    """Base generator containing shared file generation logic"""

    def __init__(self, layout_path: str):
        self.layout_path = layout_path
        self.layout = self._load_layout()

    # ---------------- Layout ----------------

    def _load_layout(self) -> Dict[str, Any]:
        try:
            with open(self.layout_path, 'r', encoding='utf-8') as f:
                layout = json.load(f)
            logger.info(f"Loaded layout: {self.layout_path}")
            return layout
        except Exception as e:
            logger.error(f"Failed to load layout {self.layout_path}: {e}")
            raise

    # ---------------- Filename ----------------

    def generate_filename(self, date_str: Optional[str] = None, timestamp_str: Optional[str] = None) -> str:
        now = datetime.now()
        date_str = date_str or now.strftime("%Y%m%d")
        timestamp_str = timestamp_str or now.strftime("%H%M%S")

        template = self.layout.get("fileNameTemplate", "MX_{date}_{timestamp}")
        extension = self.layout.get("fileExtension", ".txt")

        return f"{template.format(date=date_str, timestamp=timestamp_str)}{extension}"

    # ---------------- Validation ----------------

    def _validate_required_fields(self, record: Dict[str, Any]) -> List[str]:
        errors: List[str] = []
        required_fields = self.layout.get("validation_rules", {}).get("required_fields", [])

        for field in required_fields:
            value = record.get(field)
            if value is None or str(value).strip() == "":
                errors.append(f"Required field '{field}' is missing or empty")

        return errors

    # ---------------- Formatting ----------------

    def _format_date(self, value: Any, output_format: str) -> str:
        if not value or str(value).strip() == "":
            return ""

        raw = str(value).strip()
        for fmt in SUPPORTED_DATE_FORMATS:
            try:
                dt = datetime.strptime(raw, fmt)
                return dt.strftime(output_format)
            except ValueError:
                continue

        logger.warning(f"Unable to parse date '{value}', returning original")
        return raw

    @staticmethod
    def _normalize_gender_fmu(value: Any) -> str:
        """Normalize gender values to F/M/U with U as fallback."""
        if value is None:
            return "U"

        normalized = str(value).strip().upper()
        if normalized in {"F", "M", "U"}:
            return normalized

        return "U"

    @staticmethod
    def _normalize_decimal_or_zero(value: Any) -> str:
        """Normalize numeric values to two decimals; null/blank/invalid become 0.00."""
        if value is None:
            return "0.00"

        text = str(value).strip()
        if not text:
            return "0.00"

        try:
            return f"{Decimal(text):.2f}"
        except (InvalidOperation, ValueError, TypeError):
            return "0.00"

    def _format_field(self, field: str, value: Any, config: Dict[str, Any]) -> str:
        if value is None or (isinstance(value, str) and not value.strip()):
            return config.get("default", "")

        fmt = config.get("format")

        if fmt in SUPPORTED_DATE_OUTPUT_FORMATS.keys():
            logger.info(f"Formatting field '{field}' as date with format '{fmt}'")
            return self._format_date(value, SUPPORTED_DATE_OUTPUT_FORMATS[fmt])

        if fmt == "digits_only":
            return ''.join(filter(str.isdigit, str(value)))

        if fmt == "zero_padded":
            return str(value).zfill(config.get("max_length", 2))

        if fmt == "gender_fmu":
            return self._normalize_gender_fmu(value)

        if fmt == "decimal_2":
            return self._normalize_decimal_or_zero(value)

        if fmt == "map_values":
            mapping = config.get("map_values", {})
            return mapping.get(str(value).strip(), str(value).strip())

        text = str(value).strip()
        max_len = config.get("max_length")
        if max_len and len(text) > max_len:
            logger.warning(f"Field '{field}' truncated to {max_len} chars")
            return text[:max_len]

        return text

    # ---------------- Common Transformations ----------------

    def _transform_boolean_value(self, value: Any) -> str:
        """
        Normalize boolean-like values to 'Y'/'N' or '' for unknown.
        """
        if value is None:
            return ""

        val = str(value).strip().lower()
        true_values = {"1", "true", "t", "yes", "y"}
        false_values = {"0", "false", "f", "no", "n"}

        if val in true_values:
            return "Y"
        if val in false_values:
            return "N"
        return ""

    def _normalize_phone(self, value: Any) -> str:
        """
        Normalize phone/fax to ddd-ddd-dddd or '' if invalid.
        """
        if not value:
            return ""

        import re

        digits = re.sub(r"\D", "", str(value).strip())
        if digits.startswith("1") and len(digits) >= 11:
            digits = digits[1:]
        if len(digits) > 10:
            digits = digits[:10]
        if len(digits) != 10:
            logger.warning(f"Invalid phone/fax number: '{value}' -> '{digits}' ({len(digits)} digits)")
            return ""

        return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"

    # ---------------- Mapping ----------------

    def _map_record(self, source: Dict[str, Any]) -> Dict[str, Any]:
        mapped: Dict[str, Any] = {}
        field_mappings = self.layout.get("field_mappings", {})

        for target, cfg in field_mappings.items():
            source_field = cfg.get("source")
            mapped[target] = self._format_field(target, source.get(source_field), cfg)

        return mapped

    # ---------------- Output Directory ----------------

    def _ensure_output_directory(self, output_path: str) -> str:
        _, ext = os.path.splitext(output_path)
        directory = os.path.dirname(output_path) if ext.lower() in KNOWN_FILE_EXTENSIONS else output_path
        if not directory:
            directory = "."
        os.makedirs(directory, exist_ok=True)

        if 'temp' in directory.lower():
            self._clear_temp_directory(directory)

        return directory

    def _clear_temp_directory(self, directory: str) -> None:
        for name in os.listdir(directory):
            path = os.path.join(directory, name)
            try:
                if os.path.isfile(path) or os.path.islink(path):
                    os.unlink(path)
                elif os.path.isdir(path):
                    shutil.rmtree(path)
            except Exception as e:
                logger.warning(f"Failed to remove {path}: {e}")

    # ---------------- File Generation ----------------

    def generate_file(self, records: List[Dict[str, Any]], output_path: str) -> Dict[str, Any]:
        try:
            import pandas as pd

            output_dir = self._ensure_output_directory(output_path)
            transformed: List[Dict[str, Any]] = []
            validation_errors: List[str] = []

            for idx, record in enumerate(records):
                try:
                    mapped = self._map_record(record)
                    errors = self._validate_required_fields(mapped)

                    if errors:
                        validation_errors.extend([f"Record {idx + 1}: {e}" for e in errors])
                        continue

                    transformed.append(mapped)

                except Exception as e:
                    validation_errors.append(f"Record {idx + 1}: {e}")

            if not transformed:
                raise ValueError("No valid records to generate file")

            _, path_ext = os.path.splitext(output_path)
            if path_ext.lower() not in KNOWN_FILE_EXTENSIONS:
                output_path = os.path.join(output_dir, self.generate_filename())

            df = pd.DataFrame(transformed)
            headers = self.layout.get("headers", [])
            df = df[headers]

            file_format = str(self.layout.get("fileFormat", "")).strip().lower()
            extension = str(self.layout.get("fileExtension", "")).strip().lower()
            if file_format == "xlsx" or extension == FILE_EXT_XLSX or output_path.lower().endswith(FILE_EXT_XLSX):
                df.to_excel(output_path, index=False)
            else:
                delimiter = self.layout.get("delimiter", "|")
                df.to_csv(output_path, sep=delimiter, index=False)

            logger.info(f"Generated file: {output_path}")

            return {
                'success': True,
                'file_path': output_path,
                'filename': os.path.basename(output_path),
                'records_processed': len(transformed),
                'total_input_records': len(records),
                'validation_errors': validation_errors,
            }

        except Exception as e:
            logger.error(f"File generation failed: {e}")
            return {
                'success': False,
                'error': str(e),
                'records_processed': 0,
            }
