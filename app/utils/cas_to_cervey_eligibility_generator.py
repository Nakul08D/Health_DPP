"""
CAS to Cervey Eligibility File Generator.

This module generates Excel-based eligibility files for CAS to Cervey
following their specific format requirements.
"""

import json
import os
import shutil
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path

from app.utils.logging_utils import get_logger

logger = get_logger(__name__)

# Date format constants
DATE_FORMAT_MM_DD_YYYY = "MM/DD/YYYY"


class CASToCerveyEligibilityGenerator:
    """Generator for CAS to Cervey eligibility Excel files"""

    def __init__(self, layout_path: Optional[str] = None):
        """
        Initialize CAS to Cervey eligibility generator.

        Args:
            layout_path: Path to layout configuration file
        """
        self.layout_path = layout_path or os.path.join(
            os.path.dirname(__file__), '..', 'config', 'cas_to_cervey_eligibility_layout.json'
        )

        self.layout = self._load_layout()

    def _load_layout(self) -> Dict[str, Any]:
        """
        Load the CAS to Cervey layout configuration.

        Returns:
            Layout configuration dictionary

        Raises:
            FileNotFoundError: If layout file not found
            json.JSONDecodeError: If layout file has invalid JSON
        """
        try:
            with open(self.layout_path, 'r', encoding='utf-8') as f:
                layout = json.load(f)
            logger.info(f"Loaded CAS to Cervey layout configuration from {self.layout_path}")
            return layout
        except FileNotFoundError:
            logger.error(f"Layout file not found: {self.layout_path}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in layout file: {e}")
            raise

    def generate_filename(self, date_str: Optional[str] = None, timestamp_str: Optional[str] = None) -> str:
        """
        Generate filename according to CAS to Cervey convention.

        Format: CAS_eligibility_YYYYMMDD.xlsx

        Args:
            date_str: Date string in YYYYMMDD format (default: current date)
            timestamp_str: Timestamp string in HHMMSS format (default: current time, not used in current template)

        Returns:
            Generated filename
        """
        now = datetime.now()

        if not date_str:
            date_str = now.strftime("%Y%m%d")

        if not timestamp_str:
            timestamp_str = now.strftime("%H%M%S")

        template = self.layout.get("fileNameTemplate", "CAS_eligibility_{date}")
        extension = self.layout.get("fileExtension", ".xlsx")
        return f"{template.format(date=date_str, timestamp=timestamp_str)}{extension}"

    def _validate_required_fields(self, record: Dict[str, Any]) -> List[str]:
        """
        Validate required fields are present and not empty.

        Args:
            record: Member record to validate

        Returns:
            List of validation error messages
        """
        errors = []
        field_mappings = self.layout.get('field_mappings', {})

        for field_name, field_config in field_mappings.items():
            if field_config.get('required', False):
                value = record.get(field_name)
                if value is None or str(value).strip() == "":
                    errors.append(f"Required field '{field_name}' is missing or empty")

        return errors

    def _format_date(self, date_value: Any, format_type: str = DATE_FORMAT_MM_DD_YYYY) -> str:
        """
        Format date value according to specified format.

        Args:
            date_value: Date value to format
            format_type: Target date format

        Returns:
            Formatted date string or empty string
        """
        if not date_value or str(date_value).strip() == "":
            return ""

        date_str = str(date_value).strip()

        # If already in correct format, return as-is
        if format_type == DATE_FORMAT_MM_DD_YYYY and "/" in date_str:
            return date_str

        # Try to parse and reformat if needed
        try:
            # Handle various input formats
            for fmt in ["%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y", "%Y/%m/%d"]:
                try:
                    dt = datetime.strptime(date_str, fmt)
                    if format_type == DATE_FORMAT_MM_DD_YYYY:
                        return dt.strftime("%m/%d/%Y")
                    return date_str
                except ValueError:
                    continue

            # If no format matched, return original
            return date_str
        except Exception as e:
            logger.warning(f"Error formatting date '{date_value}': {e}")
            return date_str

    def _format_digits_only_field(
        self, field_name: str, value: Any, field_config: Dict[str, Any]
    ) -> str:
        """Return only digits, enforcing max_length after digit extraction."""
        digits = "".join(c for c in str(value) if c.isdigit())
        max_length = field_config.get("max_length")

        if not max_length or len(digits) <= max_length:
            return digits

        if len(digits) == 11 and digits[0] == "1" and max_length == 10:
            return digits[1:]

        logger.warning(
            f"Field '{field_name}' digit sequence length {len(digits)} "
            f"reduced to {max_length} (last {max_length} digits)"
        )
        return digits[-max_length:]

    def _format_string_field(
        self, field_name: str, value: Any, field_config: Dict[str, Any]
    ) -> str:
        """Return a trimmed string, truncating when max_length is configured."""
        str_value = str(value).strip()
        max_length = field_config.get("max_length")

        if max_length and len(str_value) > max_length:
            logger.warning(
                f"Field '{field_name}' truncated from {len(str_value)} "
                f"to {max_length} characters"
            )
            return str_value[:max_length]

        return str_value

    def _format_field(self, field_name: str, value: Any, field_config: Dict[str, Any]) -> Any:
        """
        Format a field value according to its configuration.

        Args:
            field_name: Name of the field
            value: Field value to format
            field_config: Field configuration from layout

        Returns:
            Formatted field value
        """
        # Handle None or empty values
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return field_config.get("default", "")

        # Get format type
        format_type = field_config.get("format", "")

        # Apply formatting based on type
        if format_type in [DATE_FORMAT_MM_DD_YYYY]:
            return self._format_date(value, format_type)
        elif format_type == "digits_only":
            return self._format_digits_only_field(field_name, value, field_config)
        elif format_type == "zero_padded":
            # Pad with zeros to max_length
            max_length = field_config.get("max_length", 2)
            return str(value).zfill(max_length)
        else:
            return self._format_string_field(field_name, value, field_config)

    def _map_member_data(self, member_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map API data to CAS to Cervey eligibility format.

        Args:
            member_data: Raw member data from API

        Returns:
            Mapped member data
        """
        mapped_data = {}
        field_mappings = self.layout.get('field_mappings', {})

        for cervey_field, mapping_config in field_mappings.items():
            source_field = mapping_config.get('source')

            # Get value from source data
            raw_value = member_data.get(source_field)

            # Format the field value
            mapped_data[cervey_field] = self._format_field(
                cervey_field, raw_value, mapping_config
            )

        return mapped_data

    def _ensure_output_directory(self, output_path: str) -> str:
        """
        Ensure output directory exists and handle temp folder cleanup.

        Args:
            output_path: Output file path or directory

        Returns:
            Output directory path
        """
        # Get the directory path
        if output_path.endswith('.xlsx'):
            output_dir = os.path.dirname(output_path)
        else:
            output_dir = output_path

        # Create directory if it doesn't exist
        try:
            os.makedirs(output_dir, exist_ok=True)
            logger.info(f"Ensured output directory exists: {output_dir}")
        except Exception as e:
            logger.error(f"Failed to create directory {output_dir}: {e}")
            raise

        # Check if directory has 'temp' in the name and clear it if needed
        if 'temp' in output_dir.lower():
            self._clear_temp_directory(output_dir)

        return output_dir

    def _clear_temp_directory(self, directory: str) -> None:
        """
        Clear all files in a temp directory.

        Args:
            directory: Directory path to clear
        """
        try:
            if os.path.exists(directory):
                for filename in os.listdir(directory):
                    file_path = os.path.join(directory, filename)
                    try:
                        if os.path.isfile(file_path):
                            os.unlink(file_path)
                        elif os.path.isdir(file_path):
                            shutil.rmtree(file_path)
                    except Exception as e:
                        logger.warning(f"Failed to delete {file_path}: {e}")
                logger.info(f"Cleared temp directory: {directory}")
        except Exception as e:
            logger.warning(f"Error clearing temp directory {directory}: {e}")


    def generate_file(self,
                     member_data: List[Dict[str, Any]],
                     output_path: str) -> Dict[str, Any]:
        """
        Generate CAS to Cervey eligibility Excel file.

        Args:
            member_data: List of member records
            output_path: Output file path or directory

        Returns:
            Result dictionary with success status and details
        """
        try:
            # Import pandas and openpyxl here to avoid import errors if not installed
            try:
                import pandas as pd
            except ImportError:
                logger.error("pandas is required for Excel file generation. Install with: pip install pandas openpyxl")
                raise

            # Ensure output directory exists and handle temp cleanup
            output_dir = self._ensure_output_directory(output_path)

            # Transform data
            transformed_data = []
            validation_errors = []

            for i, member in enumerate(member_data):
                try:
                    # Map member data
                    mapped_member = self._map_member_data(member)

                    # Validate mapped data
                    field_errors = self._validate_required_fields(mapped_member)

                    if field_errors:
                        validation_errors.extend([
                            f"Record {i+1}: {error}" for error in field_errors
                        ])
                        logger.warning(f"Validation errors for record {i+1}: {field_errors}")
                        continue

                    transformed_data.append(mapped_member)

                except Exception as e:
                    error_msg = f"Record {i+1}: Transformation error - {str(e)}"
                    validation_errors.append(error_msg)
                    logger.error(error_msg)
                    continue

            if not transformed_data:
                raise ValueError("No valid records to generate file")

            # Generate filename if not provided
            if not output_path.endswith('.xlsx'):
                filename = self.generate_filename()
                output_path = os.path.join(output_dir, filename)

            # Create DataFrame
            df = pd.DataFrame(transformed_data)

            # Ensure columns are in the correct order
            headers = self.layout.get('headers', [])
            df = df[headers]

            # Write to Excel file
            sheet_name = self.layout.get('sheetName', 'Sheet1')
            df.to_excel(output_path, sheet_name=sheet_name, index=False, engine='openpyxl')

            logger.info(f"Successfully generated CAS to Cervey eligibility file: {output_path}")
            logger.info(f"Total records: {len(transformed_data)}, Validation errors: {len(validation_errors)}")

            return {
                'success': True,
                'file_path': output_path,
                'filename': os.path.basename(output_path),
                'records_processed': len(transformed_data),
                'validation_errors': validation_errors,
                'total_input_records': len(member_data)
            }

        except Exception as e:
            logger.error(f"Error generating CAS to Cervey eligibility file: {e}")
            return {
                'success': False,
                'error': str(e),
                'file_path': None,
                'filename': None,
                'records_processed': 0
            }
