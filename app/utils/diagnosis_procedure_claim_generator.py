"""
Diagnosis Procedure Claim Generator

This module generates CSV/XLSX files for diagnosis and procedure claim data.
It handles field mapping, validation, and file generation according to client specifications.
"""

import csv
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment

from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class DiagnosisProcedureClaimGenerator:
    """Generator for diagnosis and procedure claim CSV files."""
    
    def __init__(self, layout_path: Optional[str] = None):
        """
        Initialize the generator with layout configuration.
        
        Args:
            layout_path: Path to the layout configuration JSON file
        """
        self.layout_path = layout_path or "app/config/diagnosis_procedure_claim_layout.json"
        self.layout = self._load_layout()
        logger.info(f"Initialized DiagnosisProcedureClaimGenerator with layout: {self.layout_path}")
    
    def _load_layout(self) -> Dict:
        """Load the layout configuration from JSON file."""
        try:
            with open(self.layout_path, 'r', encoding='utf-8') as file:
                layout = json.load(file)
                logger.info("Successfully loaded layout configuration")
                return layout
        except FileNotFoundError:
            logger.error(f"Layout file not found: {self.layout_path}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in layout file: {e}")
            raise
    
    def generate_filename(self, date_str: Optional[str] = None, timestamp_str: Optional[str] = None) -> str:
        """
        Generate filename according to the template.

        Args:
            date_str: Date string in YYYYMMDD format (default: current date)
            timestamp_str: Timestamp string in HHMMSS format (default: current time)

        Returns:
            Generated filename
        """
        if not date_str:
            date_str = datetime.now().strftime("%Y%m%d")
        if not timestamp_str:
            timestamp_str = datetime.now().strftime("%H%M%S")

        template = self.layout.get('fileNameTemplate', '{date}DiagnosisandProcedureReport.xlsx')
        filename = template.replace('{date}', date_str).replace('{timestamp}', timestamp_str)

        logger.info(f"Generated filename: {filename}")
        return filename
    
    def _format_date(self, date_value: Any, format_type: str) -> str:
        """
        Format date value according to specified format.
        
        Args:
            date_value: Date value to format
            format_type: Target format (e.g., 'MM/DD/YYYY')
            
        Returns:
            Formatted date string
        """
        if not date_value:
            return ""
        
        try:
            # Convert to string if not already
            date_str = str(date_value)
            
            # If already in correct format, return as-is
            if format_type == "MM/DD/YYYY" and "/" in date_str and len(date_str) == 10:
                return date_str
            
            # Try to parse various date formats
            date_obj = None
            for fmt in ["%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y", "%Y%m%d"]:
                try:
                    date_obj = datetime.strptime(date_str, fmt)
                    break
                except ValueError:
                    continue
            
            if date_obj:
                if format_type == "MM/DD/YYYY":
                    return date_obj.strftime("%m/%d/%Y")
                return date_obj.strftime("%Y-%m-%d")
            
            # If parsing failed, return original value
            return date_str
            
        except Exception as e:
            logger.warning(f"Error formatting date {date_value}: {e}")
            return str(date_value)
    
    def _format_field(self, field_name: str, value: Any, field_config: Dict) -> str:
        """
        Format a field value according to its configuration.
        
        Args:
            field_name: Name of the field
            value: Field value
            field_config: Field configuration from layout
            
        Returns:
            Formatted field value as string
        """
        # Handle None or empty values
        if value is None or value == "":
            default = field_config.get('default', '')
            return str(default) if default is not None else ""
        
        # Convert to string
        value_str = str(value)
        
        # Apply date formatting if specified
        if field_config.get('format') == 'MM/DD/YYYY':
            value_str = self._format_date(value, 'MM/DD/YYYY')
        
        # Apply max_length truncation if specified
        max_length = field_config.get('max_length')
        if max_length and len(value_str) > max_length:
            logger.warning(f"Field '{field_name}' value truncated from {len(value_str)} to {max_length} characters")
            value_str = value_str[:max_length]
        
        return value_str
    
    def _map_claim_data(self, claim_data: Dict) -> Dict:
        """
        Map claim data from API format to output format.
        
        Args:
            claim_data: Raw claim data from API
            
        Returns:
            Mapped claim data
        """
        mapped_data = {}
        field_mappings = self.layout.get('field_mappings', {})
        
        for output_field, config in field_mappings.items():
            source_field = config.get('source')
            value = claim_data.get(source_field) if source_field else None
            mapped_data[output_field] = self._format_field(output_field, value, config)
        
        return mapped_data
    
    def _validate_required_fields(self, record: Dict) -> List[str]:
        """
        Validate that all required fields are present and non-empty.
        
        Args:
            record: Mapped record to validate
            
        Returns:
            List of validation error messages
        """
        errors = []
        field_mappings = self.layout.get('field_mappings', {})
        
        for field_name, config in field_mappings.items():
            if config.get('required', False):
                value = record.get(field_name, '')
                if not value or value == '':
                    errors.append(f"Required field '{field_name}' is missing or empty")
        
        return errors
    
    def _ensure_output_directory(self, output_path: str) -> str:
        """
        Ensure output directory exists and is clean.
        
        Args:
            output_path: Path to output directory or file
            
        Returns:
            Path to output directory
        """
        # Get directory path
        if os.path.isfile(output_path):
            output_dir = os.path.dirname(output_path)
        else:
            output_dir = output_path
        
        # Create directory if it doesn't exist
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        
        # Clean temp directory if it exists
        if 'temp' in output_dir.lower():
            self._clear_temp_directory(output_dir)
        
        return output_dir
    
    def _clear_temp_directory(self, temp_dir: str):
        """
        Clear all files in temp directory.
        
        Args:
            temp_dir: Path to temp directory
        """
        if not os.path.exists(temp_dir):
            return
        
        try:
            for item in os.listdir(temp_dir):
                item_path = os.path.join(temp_dir, item)
                try:
                    if os.path.isfile(item_path):
                        os.unlink(item_path)
                    elif os.path.isdir(item_path):
                        shutil.rmtree(item_path)
                except Exception as e:
                    logger.warning(f"Error removing {item_path}: {e}")
        except Exception as e:
            logger.warning(f"Error clearing temp directory {temp_dir}: {e}")
    
    def _write_xlsx_file(self, file_path: str, headers: List[str], mapped_records: List[Dict]):
        """
        Write data to XLSX file.

        Args:
            file_path: Path to output file
            headers: List of column headers
            mapped_records: List of mapped records
        """
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Diagnosis and Procedure"

        # Write headers with formatting
        header_font = Font(bold=True)
        header_alignment = Alignment(horizontal='left', vertical='center')

        for col_idx, header in enumerate(headers, start=1):
            cell = sheet.cell(row=1, column=col_idx, value=header)
            cell.font = header_font
            cell.alignment = header_alignment

        # Write data rows
        for row_idx, record in enumerate(mapped_records, start=2):
            for col_idx, header in enumerate(headers, start=1):
                value = record.get(header, '')
                sheet.cell(row=row_idx, column=col_idx, value=value)

        # Auto-adjust column widths
        for col_idx, header in enumerate(headers, start=1):
            max_length = len(header)
            for row_idx in range(2, len(mapped_records) + 2):
                cell_value = str(sheet.cell(row=row_idx, column=col_idx).value or '')
                max_length = max(max_length, len(cell_value))
            # Set column width (add some padding)
            sheet.column_dimensions[sheet.cell(row=1, column=col_idx).column_letter].width = min(max_length + 2, 50)

        # Save workbook
        workbook.save(file_path)
        logger.info(f"XLSX file written successfully: {file_path}")

    def generate_file(self, claim_data: List[Dict], output_path: str) -> Dict:
        """
        Generate CSV or XLSX file from claim data based on layout configuration.

        Args:
            claim_data: List of claim records
            output_path: Path to output directory or file

        Returns:
            Dictionary with generation results
        """
        try:
            # Validate input
            if not claim_data:
                logger.warning("No claim data provided")
                return {
                    'success': False,
                    'error': 'No claim data provided',
                    'records_processed': 0
                }

            # Ensure output directory exists
            output_dir = self._ensure_output_directory(output_path)

            # Generate filename
            filename = self.generate_filename()
            file_path = os.path.join(output_dir, filename)

            # Get headers from field mappings
            headers = list(self.layout.get('field_mappings', {}).keys())

            # Map and validate data
            mapped_records = []
            validation_errors = []

            for idx, record in enumerate(claim_data):
                mapped_record = self._map_claim_data(record)
                errors = self._validate_required_fields(mapped_record)

                if errors:
                    validation_errors.append({
                        'record_index': idx,
                        'errors': errors
                    })
                    logger.warning(f"Validation errors for record {idx}: {errors}")
                else:
                    mapped_records.append(mapped_record)

            if not mapped_records:
                logger.error("No valid records to write")
                return {
                    'success': False,
                    'error': 'No valid records after validation',
                    'validation_errors': validation_errors,
                    'total_input_records': len(claim_data),
                    'records_processed': 0
                }

            # Determine file format
            file_format = self.layout.get('fileFormat', 'csv').lower()

            # Write file based on format
            if file_format == 'xlsx':
                self._write_xlsx_file(file_path, headers, mapped_records)
            else:
                # Write CSV file
                with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
                    writer = csv.DictWriter(csvfile, fieldnames=headers)
                    writer.writeheader()
                    writer.writerows(mapped_records)

            logger.info(f"Successfully generated file: {file_path}")
            logger.info(f"Records processed: {len(mapped_records)} out of {len(claim_data)}")

            return {
                'success': True,
                'file_path': file_path,
                'filename': filename,
                'records_processed': len(mapped_records),
                'total_input_records': len(claim_data),
                'validation_errors': validation_errors
            }

        except Exception as e:
            logger.error(f"Error generating file: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e),
                'records_processed': 0
            }

