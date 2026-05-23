"""
Specialty import file generator for creating fixed-width format files.
"""

import hashlib
import tempfile
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.utils.specialty_mapper import SpecialtyFieldMapper
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class SpecialtyFileGenerator:
    """Generates specialty import files in fixed-width format."""
    
    def __init__(self, output_dir: Optional[str] = None, s3_only_mode: bool = False):
        """
        Initialize specialty file generator.
        
        Args:
            output_dir: Directory to save specialty files
            s3_only_mode: If True, files are only created temporarily for S3 upload
        """
        self.s3_only_mode = s3_only_mode
        
        if not s3_only_mode:
            if output_dir is None:
                output_dir = os.getenv("LOCAL_OUTPUT_DIR", "./edi_output")
            self.output_dir = Path(output_dir)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created/verified local output directory: {self.output_dir}")
        else:
            self.output_dir = None
            
        self.field_mapper = SpecialtyFieldMapper()
        self.record_length = self.field_mapper.get_record_length()
        
        logger.info(f"Specialty file generator initialized with record length: {self.record_length}")
    
    def generate_filename(self, contract_id: str = "CONTRACT", sequence_number: int = 1, 
                         is_test: bool = False) -> str:
        """
        Generate specialty filename according to specification.
        
        Format: [P/T].PRV_SPEC.YYYYMMDD.Thhmmss.CONTRACT.nnnnnnnn.dat
        """
        file_type = "T" if is_test else "P"
        now = datetime.now()
        date_part = now.strftime('%Y%m%d')
        time_part = now.strftime('T%H%M%S')
        sequence_part = f"{sequence_number:08d}"
        
        contract_clean = self._clean_contract_name_for_filename(contract_id)
        
        filename = f"{file_type}.PRV_SPEC.{date_part}.{time_part}.{contract_clean}.{sequence_part}.dat"
        return filename
    
    def generate_specialty_file(self, specialty_records: List[Dict], 
                              filename: Optional[str] = None, 
                              plan_name: Optional[str] = None,
                              is_test: bool = False) -> Tuple[str, str]:
        """
        Generate specialty file from specialty records.
        
        Returns:
            Tuple of (filename, file_path)
        """
        if not specialty_records:
            raise ValueError("No specialty records provided")
        
        unique_records = self._deduplicate_records(specialty_records)
        logger.info(f"Original records: {len(specialty_records)}, Unique records: {len(unique_records)}")
        
        if not unique_records:
            raise ValueError("No unique specialty records found after deduplication")
        
        if plan_name is None:
            plan_name = self._extract_plan_name_from_record(unique_records[0])
        
        if filename is None:
            sequence_number = self._get_next_sequence_number(plan_name, is_test)
            filename = self.generate_filename(plan_name, sequence_number, is_test)
        
        if self.s3_only_mode:
            temp_fd, file_path = tempfile.mkstemp(suffix='.dat', prefix='specialty_')
            file_path = Path(file_path)
            os.close(temp_fd)
        else:
            file_path = self.output_dir / filename
        
        logger.info(f"Generating specialty file: {filename} with {len(unique_records)} unique records")
        
        try:
            with open(file_path, 'w', encoding='ascii', newline='') as f:
                for i, specialty_data in enumerate(unique_records, 1):
                    try:
                        specialty_record = self.create_specialty_record(specialty_data)
                        
                        # Validate record length - this is critical for specialty files
                        if len(specialty_record) != self.record_length:
                            logger.error(f"Specialty record {i} length is {len(specialty_record)}, expected {self.record_length}")
                            logger.error(f"Record content: '{specialty_record}'")
                            raise ValueError(f"Specialty record {i} has incorrect length: {len(specialty_record)} (expected {self.record_length})")
                        
                        if i < len(unique_records):
                            f.write(specialty_record + '\n')
                        else:
                            f.write(specialty_record)
                        
                    except Exception as e:
                        logger.error(f"Error creating specialty record {i}: {e}")
                        raise
            
            logger.info(f"Specialty file generated successfully: {file_path}")
            
            # Validate final file
            self._validate_generated_file(file_path, len(unique_records))
            
            return filename, str(file_path)
            
        except Exception as e:
            logger.error(f"Error generating specialty file: {e}")
            if file_path.exists():
                file_path.unlink()
            raise

    def create_specialty_record(self, specialty_data: Dict) -> str:
        """
        Create a single specialty record from specialty data.
        
        Returns:
            Fixed-width specialty record string of exactly 131 characters
        """
        specialty_fields = self.field_mapper.map_specialty_to_file(specialty_data)
        
        # Build record with exact field positions - 131 characters total
        record = [' '] * self.record_length
        
        for field_def in self.field_mapper.field_definitions['standard_fields']:
            field_num = field_def['field_number']
            start_pos = field_def['start_position'] - 1  # Convert to 0-based
            end_pos = field_def['end_position']
            field_length = field_def['length']
            field_name = field_def['field_name']
            
            field_value = specialty_fields.get(field_num, '')
            
            if field_value is None:
                field_value = ''
            else:
                field_value = str(field_value)
            
            # Ensure field value is exact length
            if len(field_value) > field_length:
                logger.warning(f"Specialty field {field_name} ({field_num}) truncated from {len(field_value)} to {field_length} chars")
                field_value = field_value[:field_length]
            elif len(field_value) < field_length:
                field_value = field_value.ljust(field_length)  # Pad with spaces
            
            # Place field value in record at exact position
            for i, char in enumerate(field_value):
                if start_pos + i < len(record) and start_pos + i < end_pos:
                    record[start_pos + i] = char
                else:
                    logger.error(f"Specialty field {field_name} position {start_pos + i} exceeds bounds")
                    break
        
        final_record = ''.join(record)
        
        # Final validation - must be exactly 131 characters
        if len(final_record) != self.record_length:
            logger.error(f"Final specialty record length is {len(final_record)}, expected {self.record_length}")
            logger.error(f"Record content: '{final_record}'")
            # Force correct length
            if len(final_record) < self.record_length:
                final_record = final_record.ljust(self.record_length)
            else:
                final_record = final_record[:self.record_length]
        
        return final_record

    def _validate_generated_file(self, file_path: Path, expected_records: int) -> None:
        """
        Validate the generated specialty file format.
        
        Args:
            file_path: Path to the generated file
            expected_records: Expected number of records
        """
        with open(file_path, 'r', encoding='ascii') as f:
            content = f.read()
        
        # Count actual records by splitting on newlines
        lines = content.split('\n')
        actual_records = len([line for line in lines if line.strip()])
        
        if actual_records != expected_records:
            raise ValueError(f"Specialty file has {actual_records} records, expected {expected_records}")
        
        # Validate each record length - critical for specialty files
        record_lines = content.split('\n')
        for i, line in enumerate(record_lines, 1):
            if line.strip():  # Skip empty lines
                if len(line) != self.record_length:
                    logger.error(f"Specialty record {i} has length {len(line)}, expected {self.record_length}")
                    logger.error(f"Record content: '{line}'")
                    raise ValueError(f"Specialty record {i} length is {len(line)}, expected {self.record_length}")
        
        logger.info(f"Specialty file validation passed: {actual_records} records, each with {self.record_length} characters")

    def _deduplicate_records(self, specialty_records: List[Dict]) -> List[Dict]:
        """Remove duplicate specialty records based on specialty_code."""
        unique_records = []
        seen_codes = set()
        
        for record in specialty_records:
            specialty_code = record.get('specialty_code', '')
            if specialty_code and specialty_code not in seen_codes:
                seen_codes.add(specialty_code)
                unique_records.append(record)
        
        return unique_records

    def _get_next_sequence_number(self, contract_id: str, is_test: bool = False) -> int:
        """Get next sequence number for the contract."""
        if self.s3_only_mode:
            return int(datetime.now().strftime('%H%M%S'))
        
        file_prefix = "T" if is_test else "P"
        contract_upper = contract_id.upper()
        pattern = f"{file_prefix}.PRV_SPEC.*.{contract_upper}.*.dat"
        existing_files = list(self.output_dir.glob(pattern))
        
        if not existing_files:
            return 1
        
        max_sequence = 0
        for file_path in existing_files:
            try:
                parts = file_path.stem.split('.')
                if len(parts) >= 6:
                    sequence_str = parts[5]
                    sequence_num = int(sequence_str)
                    max_sequence = max(max_sequence, sequence_num)
            except (ValueError, IndexError):
                continue
        
        return max_sequence + 1

    def _clean_contract_name_for_filename(self, contract_id: str) -> str:
        """Clean contract ID to be suitable for filename."""
        import re
        
        clean_name = contract_id.strip()
        clean_name = re.sub(r'[^A-Za-z0-9_\-]', '_', clean_name)
        clean_name = re.sub(r'_+', '_', clean_name)
        clean_name = clean_name.strip('_')
        
        if len(clean_name) > 15:
            clean_name = clean_name[:15]
        
        if not clean_name:
            clean_name = "CONTRACT"
        
        return clean_name.upper()

    def _extract_plan_name_from_record(self, specialty_data: Dict) -> str:
        """Extract plan name from specialty record."""
        try:
            plan_name = specialty_data.get('contract_id', 'H8879')
            if plan_name and str(plan_name).strip():
                return self._clean_contract_name_for_filename(str(plan_name))
            else:
                return "H8879"
        except Exception as e:
            logger.error(f"Error extracting plan name from specialty record: {e}")
            return "H8879"

    def cleanup_temp_file(self, file_path: str) -> None:
        """Clean up temporary file after S3 upload."""
        if self.s3_only_mode:
            try:
                temp_path = Path(file_path)
                if temp_path.exists():
                    temp_path.unlink()
                    logger.info(f"Cleaned up temporary specialty file: {file_path}")
            except Exception as e:
                logger.warning(f"Failed to clean up temporary specialty file {file_path}: {e}")
