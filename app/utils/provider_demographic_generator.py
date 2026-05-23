"""
Provider Demographic Generator.

Generates pipe-delimited provider demographic files using the layout configuration.
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.constants import API_ENV
from app.utils.base_generator import BaseGenerator
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class ProviderDemographicGenerator(BaseGenerator):
    """Generator for zelis/Connecture provider demographic files."""

    def __init__(self, layout_path: str):
        super().__init__(layout_path)
        self.api_env = os.getenv(API_ENV, "production").lower()

    def generate_filename(self, date_str: Optional[str] = None, timestamp_str: Optional[str] = None) -> str:
        file_config = self.layout.get("file_config", {})
        date_format = file_config.get("date_format", "YYYYMMDD")
        fmt = date_format.replace("YYYY", "%Y").replace("MM", "%m").replace("DD", "%d")

        if not date_str:
            date_str = datetime.now().strftime(fmt)

        pattern = file_config.get("test_pattern", "ProviderDemographicFile_{date}.txt")
        if self.api_env not in ["development", "local"]:
            pattern = file_config.get("production_pattern", pattern)

        return pattern.format(date=date_str)

    def _transform_gender_field(self, value: Any) -> str:
        if value is None:
            return ""

        val = str(value).strip().lower()
        mapping = {
            "male": "M",
            "m": "M",
            "man": "M",
            "female": "F",
            "f": "F",
            "woman": "F",
        }
        return mapping.get(val, str(value).strip())

    def _apply_transformations(self, mapped: Dict[str, Any]) -> Dict[str, Any]:
        transformations = self.layout.get("transformations", {})

        for field in transformations.get("boolean_fields", []):
            mapped[field] = self._transform_boolean_value(mapped.get(field))

        for field in transformations.get("phone_fields", []):
            mapped[field] = self._normalize_phone(mapped.get(field))

        for field in transformations.get("gender_fields", []):
            mapped[field] = self._transform_gender_field(mapped.get(field))

        if mapped.get("First Name") == "Organization":
            mapped["First Name"] = ""
            mapped["Last Name"] = ""
            mapped["Middle Initial"] = ""
            mapped["Gender"] = ""

        return mapped

    def _map_record(self, source: Dict[str, Any]) -> Dict[str, Any]:
        mapped: Dict[str, Any] = {}
        field_mappings = self.layout.get("field_mappings", {})

        for target, cfg in field_mappings.items():
            source_field = cfg.get("source")
            value = source.get(source_field)
            mapped[target] = "" if value is None else value

        return self._apply_transformations(mapped)

    def _build_validation_context(self, rules: Dict[str, Any]) -> tuple[Dict[str, Optional[re.Pattern]], set]:
        regex_rules: Dict[str, Optional[re.Pattern]] = {}
        for key in ("email_format", "website_format", "state_format", "zip_code_format"):
            pattern = rules.get(key, "")
            regex_rules[key] = re.compile(pattern) if pattern else None

        boolean_values = set(rules.get("boolean_values", []))
        return regex_rules, boolean_values

    def _is_blank(self, value: Any) -> bool:
        return value is None or str(value).strip() == ""

    def _validate_format(
        self,
        output_field: str,
        fmt: str,
        value: Any,
        regex_rules: Dict[str, Optional[re.Pattern]],
        boolean_values: set,
    ) -> List[str]:
        if self._is_blank(value):
            return []

        if fmt == "boolean_values" and str(value) not in boolean_values:
            return [f"{output_field}: Field does not follow format"]

        regex = regex_rules.get(fmt)
        if regex and regex.pattern and not regex.match(str(value)):
            return [f"{output_field}: Field does not follow format"]

        return []

    def _validate_exact_length(self, output_field: str, exact_length: Any, value: Any) -> List[str]:
        if self._is_blank(value):
            return []

        if len(str(value)) != int(exact_length):
            return [f"{output_field}: Field does not match exact length {exact_length}"]

        return []

    def _validate_field(
        self,
        output_field: str,
        cfg: Dict[str, Any],
        value: Any,
        regex_rules: Dict[str, Optional[re.Pattern]],
        boolean_values: set,
    ) -> List[str]:
        errors: List[str] = []

        if cfg.get("required", False) and self._is_blank(value):
            return [f"{output_field}: Field contains null"]

        fmt = cfg.get("format")
        if fmt:
            errors.extend(self._validate_format(output_field, fmt, value, regex_rules, boolean_values))

        exact_length = cfg.get("exact_length")
        if exact_length:
            errors.extend(self._validate_exact_length(output_field, exact_length, value))

        return errors

    def _validate_record(self, record: Dict[str, Any]) -> List[str]:
        errors: List[str] = []
        field_mappings = self.layout.get("field_mappings", {})
        rules = self.layout.get("validation_rules", {})

        regex_rules, boolean_values = self._build_validation_context(rules)

        for output_field, cfg in field_mappings.items():
            value = record.get(output_field)
            errors.extend(self._validate_field(output_field, cfg, value, regex_rules, boolean_values))

        return errors

    def generate_file(self, records: List[Dict[str, Any]], output_path: str) -> Dict[str, Any]:
        try:
            import pandas as pd

            mapped_records: List[Dict[str, Any]] = []
            validation_errors: List[str] = []
            records_with_errors = 0

            for idx, record in enumerate(records):
                mapped = self._map_record(record)
                mapped_records.append(mapped)

                errors = self._validate_record(mapped)
                if errors:
                    records_with_errors += 1
                    validation_errors.extend([f"Record {idx + 1}: {e}" for e in errors])

            if not mapped_records:
                raise ValueError("No records to generate file")

            headers = self.layout.get("headers", [])
            df = pd.DataFrame(mapped_records)
            df = df.reindex(columns=headers)

            df.to_csv(output_path, index=False, header=headers, sep="|")

            if validation_errors:
                logger.error(
                    "Validation errors found: %d record(s), %d issue(s). No rows were skipped.",
                    records_with_errors,
                    len(validation_errors)
                )

            return {
                "success": True,
                "file_path": output_path,
                "filename": os.path.basename(output_path),
                "records_processed": len(mapped_records),
                "total_input_records": len(records),
                "validation_errors": validation_errors,
            }

        except Exception as e:
            logger.error(f"Provider demographic file generation failed: {e}")
            return {
                "success": False,
                "error": str(e),
                "records_processed": 0,
            }

