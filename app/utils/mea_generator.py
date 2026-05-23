"""
MEA file generator for creating fixed-width format files.
"""

import hashlib
import tempfile
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.utils.mea_mapper import MEAFieldMapper
from app.utils.logging_utils import get_logger
from app.constants import should_use_mea_v2

logger = get_logger(__name__)


class MEAFileGenerator:
    """Generates MEA files in fixed-width format."""
    
    def __init__(self, output_dir: Optional[str] = None, s3_only_mode: bool = False, version: Optional[str] = None):
        """
        Initialize MEA file generator.
        
        Args:
            output_dir: Directory to save MEA files. Defaults to ./output
            s3_only_mode: If True, files are only created temporarily for S3 upload
            version: MEA layout version ("1.0" or "2.0"). If None, auto-detects based on date/environment
        """
        self.s3_only_mode = s3_only_mode
        
        # Auto-detect version if not specified
        if version is None:
            version = "2.0" if should_use_mea_v2() else "1.0"
        
        self.version = version
        
        if not s3_only_mode:
            if output_dir is None:
                output_dir = Path(__file__).parent.parent / 'output'
            self.output_dir = Path(output_dir)
            self.output_dir.mkdir(exist_ok=True)
        else:
            self.output_dir = None
            
        self.field_mapper = MEAFieldMapper(version=version)
        self.record_length = self.field_mapper.get_record_length()
        
        mode_desc = "S3-only mode" if s3_only_mode else f"local output directory: {self.output_dir}"
        logger.info(f"MEA file generator initialized with {mode_desc}, MEA version: {version}")
    
    def generate_filename(self, plan_name: str = "PLAN", sequence_number: int = 1, 
                         is_test: bool = False) -> str:
        """
        Generate MEA filename according to specification.
        
        Format: [P/T].STD.MEA.YYYYMMDD.Thhmmss.PLANNAME.nnnnnnnn.dat
        
        Args:
            plan_name: Plan name identifier (will be cleaned for filename use)
            sequence_number: Sequence number for the file
            is_test: True for test mode (T prefix), False for production (P prefix)
        
        Returns:
            Generated filename
        """
        file_type = "T" if is_test else "P"
        now = datetime.now()
        date_part = now.strftime('%Y%m%d')
        time_part = now.strftime('A%H%M%S')  # Use A prefix for time part
        sequence_part = f"{sequence_number:08d}"
        
        # Clean and format plan name for filename
        plan_name_clean = self._clean_plan_name_for_filename(plan_name)
        
        filename = f"{file_type}.STD.MEA.{date_part}.{time_part}.{plan_name_clean}.{sequence_part}.dat"
        return filename
    
    def generate_mea_file(self, enrollment_records: List[Dict], 
                         filename: Optional[str] = None, 
                         plan_name: Optional[str] = None,
                         is_test: bool = False) -> Tuple[str, str]:
        """
        Generate MEA file from enrollment records.
        
        Args:
            enrollment_records: List of enrollment data dictionaries
            filename: Optional custom filename
            plan_name: Optional plan name override. If None, extracts from first record
            is_test: True for test mode, False for production mode
            
        Returns:
            Tuple of (filename, file_path)
        """
        if not enrollment_records:
            raise ValueError("No enrollment records provided")
        
        # Extract plan name from first record if not provided
        if plan_name is None:
            plan_name = self._extract_plan_name_from_record(enrollment_records[0])
        
        # Generate filename if not provided
        if filename is None:
            sequence_number = self._get_next_sequence_number(plan_name, is_test)
            filename = self.generate_filename(plan_name, sequence_number, is_test)
        
        # Determine file path based on mode
        if self.s3_only_mode:
            # Create temporary file for S3 upload
            temp_fd, file_path = tempfile.mkstemp(suffix='.dat', prefix='mea_')
            file_path = Path(file_path)
            os.close(temp_fd)  # Close the file descriptor, we'll open it ourselves
        else:
            file_path = self.output_dir / filename
        
        logger.info(f"Generating MEA file (v{self.version}): {filename} with {len(enrollment_records)} records")
        
        try:
            with open(file_path, 'w', encoding='ascii', newline='') as f:
                for i, enrollment_data in enumerate(enrollment_records, 1):
                    try:
                        # Validate v2 specific fields if using v2
                        if self.version == "2.0":
                            v2_errors = self.field_mapper.validate_oec_conditional_fields(enrollment_data)
                            if v2_errors:
                                logger.warning(f"Record {i} MEA v2 validation warnings: {v2_errors}")
                        
                        # Create MEA record
                        mea_record = self.create_mea_record(enrollment_data)
                        
                        # Validate record length
                        if len(mea_record) != self.record_length:
                            logger.error(f"Record {i} length is {len(mea_record)}, expected {self.record_length}")
                            raise ValueError(f"Record {i} has incorrect length: {len(mea_record)} (expected {self.record_length})")
                        
                        # Write record with newline (except for last record)
                        if i < len(enrollment_records):
                            f.write(mea_record + '\n')
                        else:
                            f.write(mea_record)  # No newline after last record
                        
                    except Exception as e:
                        logger.error(f"Error creating MEA record {i}: {e}")
                        raise
            
            mode_info = "temporary file for S3 upload" if self.s3_only_mode else "local file"
            logger.info(f"MEA {mode_info} generated successfully (v{self.version}): {file_path}")
            
            # Validate final file
            self._validate_generated_file(file_path, len(enrollment_records))
            
            # Calculate file hash
            file_hash = self._calculate_file_hash(file_path)
            logger.info(f"File hash (MD5): {file_hash}")
            
            return filename, str(file_path)
            
        except Exception as e:
            logger.error(f"Error generating MEA file: {e}")
            # Clean up partial file
            if file_path.exists():
                file_path.unlink()
            raise

    def _validate_generated_file(self, file_path: Path, expected_records: int) -> None:
        """
        Validate the generated MEA file format.
        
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
            raise ValueError(f"File has {actual_records} records, expected {expected_records}")
        
        # Check total file length
        expected_length = (self.record_length * expected_records) + (expected_records - 1)  # records + newlines
        actual_length = len(content)
        
        if actual_length != expected_length:
            logger.warning(f"File length is {actual_length}, expected {expected_length}")
        
        # Validate each record length
        record_lines = content.split('\n')
        for i, line in enumerate(record_lines, 1):
            if line.strip():  # Skip empty lines
                if len(line) != self.record_length:
                    raise ValueError(f"Record {i} length is {len(line)}, expected {self.record_length}")
        
        logger.info(f"File validation passed: {actual_records} records, {actual_length} characters")

    def cleanup_temp_file(self, file_path: str) -> None:
        """
        Clean up temporary file after S3 upload.
        
        Args:
            file_path: Path to the temporary file to clean up
        """
        if self.s3_only_mode:
            try:
                temp_path = Path(file_path)
                if temp_path.exists():
                    temp_path.unlink()
                    logger.info(f"Cleaned up temporary file: {file_path}")
            except Exception as e:
                logger.warning(f"Failed to clean up temporary file {file_path}: {e}")
    
    def _get_next_sequence_number(self, plan_name: str, is_test: bool = False) -> int:
        """
        Get next sequence number for the plan.
        
        Args:
            plan_name: Plan name to search for
            is_test: True for test files, False for production files
            
        Returns:
            Next sequence number
        """
        if self.s3_only_mode:
            # In S3-only mode, we can't check existing files locally
            # Return a timestamp-based sequence number
            return int(datetime.now().strftime('%H%M%S'))
        
        file_prefix = "T" if is_test else "P"
        plan_name_upper = plan_name.upper()
        pattern = f"{file_prefix}.STD.MEA.*.{plan_name_upper}.*.dat"
        existing_files = list(self.output_dir.glob(pattern))
        
        if not existing_files:
            return 1
        
        max_sequence = 0
        for file_path in existing_files:
            try:
                # Extract sequence number from filename
                parts = file_path.stem.split('.')
                if len(parts) >= 7:
                    sequence_str = parts[6]  # 8th part (0-indexed)
                    sequence_num = int(sequence_str)
                    max_sequence = max(max_sequence, sequence_num)
            except (ValueError, IndexError):
                logger.warning(f"Could not extract sequence number from: {file_path}")
                continue
        
        return max_sequence + 1
    
    def _calculate_file_hash(self, file_path: Path) -> str:
        """
        Calculate MD5 hash of the generated file.
        
        Args:
            file_path: Path to the file
            
        Returns:
            MD5 hash as hexadecimal string
        """
        hash_md5 = hashlib.md5()
        
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        
        return hash_md5.hexdigest()
    
    def validate_record_format(self, record: str) -> List[str]:
        """
        Validate MEA record format.
        
        Args:
            record: MEA record string
            
        Returns:
            List of validation errors
        """
        errors = []
        
        # Check record length
        if len(record) != self.record_length:
            errors.append(f"Record length {len(record)} does not match expected {self.record_length}")
        
        # Check for non-ASCII characters
        try:
            record.encode('ascii')
        except UnicodeEncodeError as e:
            errors.append(f"Record contains non-ASCII characters: {e}")
        
        # Validate field positions
        for field_def in self.field_mapper.field_definitions['standard_fields']:
            start_pos = field_def['start_position']
            end_pos = field_def['end_position']
            field_length = field_def['length']
            field_name = field_def['field_name']
            
            if start_pos > len(record):
                errors.append(f"Record too short for field {field_name} at position {start_pos}")
                break
            
            field_value = record[start_pos-1:end_pos] if end_pos <= len(record) else record[start_pos-1:]
            
            if len(field_value) != field_length:
                errors.append(f"Field {field_name} has incorrect length: expected {field_length}, got {len(field_value)}")
        
        return errors
    
    def get_file_info(self, filename: str) -> Dict:
        """
        Get information about a MEA file.
        
        Args:
            filename: Name of the MEA file
            
        Returns:
            Dictionary with file information
        """
        file_path = self.output_dir / filename
        
        if not file_path.exists():
            raise FileNotFoundError(f"MEA file not found: {filename}")
        
        # Get file stats

        # Count records
        record_count = 0
        with open(file_path, 'r', encoding='ascii') as f:
            for line in f:
                if line.strip():  # Skip empty lines
                    record_count += 1
        file_stats = file_path.stat()
        
        file_hash = self._calculate_file_hash(file_path)
        
        return {
            'filename': filename,
            'file_path': str(file_path),
            'record_count': record_count,
            'file_size': file_stats.st_size,
            'created_time': datetime.fromtimestamp(file_stats.st_ctime),
            'modified_time': datetime.fromtimestamp(file_stats.st_mtime),
            'file_hash': file_hash
        }
    
    def list_mea_files(self) -> List[Dict]:
        """
        List all MEA files in output directory.
        
        Returns:
            List of file information dictionaries
        """
        if self.s3_only_mode:
            logger.warning("list_mea_files() not available in S3-only mode")
            return []
        
        mea_files = []
        
        for file_path in self.output_dir.glob("*.STD.MEA.*.dat"):
            try:
                file_info = self.get_file_info(file_path.name)
                mea_files.append(file_info)
            except Exception as e:
                logger.error(f"Error getting info for {file_path.name}: {e}")
        
        # Sort by creation time (newest first)
        mea_files.sort(key=lambda x: x['created_time'], reverse=True)
        
        return mea_files
    
    def _extract_plan_name_from_record(self, enrollment_data: Dict) -> str:
        """
        Extract benefit plan name from enrollment record to use in filename.
        
        Args:
            enrollment_data: Dictionary containing enrollment record data
            
        Returns:
            Plan name suitable for filename (cleaned and formatted)
        """
        try:
            # Map the enrollment data to get MEA fields
            mea_fields = self.field_mapper.map_enrollment_to_mea(enrollment_data)
            
            # Find the benefit_plan_name field (field number 4)
            benefit_plan_name = None
            for field_def in self.field_mapper.field_definitions['standard_fields']:
                if field_def['field_name'] == 'benefit_plan_name':
                    field_num = field_def['field_number']
                    benefit_plan_name = mea_fields.get(field_num, '').strip()
                    break
            
            if benefit_plan_name and benefit_plan_name != ' ' * len(benefit_plan_name):
                # Clean the plan name for filename use
                # Remove invalid filename characters and limit length
                clean_name = self._clean_plan_name_for_filename(benefit_plan_name)
                logger.info(f"Extracted plan name from record: '{benefit_plan_name}' -> '{clean_name}'")
                return clean_name
            else:
                logger.warning("Could not extract benefit_plan_name from record, using default")
                return "UNKNOWN_PLAN"
                
        except Exception as e:
            logger.error(f"Error extracting plan name from record: {e}")
            return "ERROR_PLAN"
    
    def _clean_plan_name_for_filename(self, plan_name: str) -> str:
        """
        Clean plan name to be suitable for filename.
        
        Args:
            plan_name: Raw plan name from MEA field
            
        Returns:
            Cleaned plan name suitable for filename
        """
        # Remove leading/trailing whitespace
        clean_name = plan_name.strip()
        
        # Replace invalid filename characters with underscores
        # Keep alphanumeric, underscore, hyphen
        clean_name = re.sub(r'[^A-Za-z0-9_\-]', '_', clean_name)
        
        # Remove multiple consecutive underscores
        clean_name = re.sub(r'_+', '_', clean_name)
        
        # Remove leading/trailing underscores
        clean_name = clean_name.strip('_')
        
        # Limit length for filename (max 20 characters for plan name part)
        if len(clean_name) > 20:
            clean_name = clean_name[:20]
            logger.info(f"Truncated plan name to 20 characters: {clean_name}")
        
        # Ensure it's not empty
        if not clean_name:
            clean_name = "PLAN"
        
        # Convert to uppercase for consistency
        return clean_name.upper()
    
    def create_mea_record(self, enrollment_data: Dict) -> str:
        """
        Create a single MEA record from enrollment data.
        
        Args:
            enrollment_data: Dictionary containing enrollment record data
            
        Returns:
            Fixed-width MEA record string of exactly 5889 characters
        """
        # Map enrollment data to MEA fields
        mea_fields = self.field_mapper.map_enrollment_to_mea(enrollment_data)
        
        # Build fixed-width record using exact field positions
        record = [' '] * self.record_length  # Initialize with spaces
        
        # Process fields in order
        for field_def in self.field_mapper.field_definitions['standard_fields']:
            field_num = field_def['field_number']
            start_pos = field_def['start_position'] - 1  # Convert to 0-based index
            end_pos = field_def['end_position']  # End position is inclusive
            field_length = field_def['length']
            field_name = field_def['field_name']
            
            # Get field value
            field_value = mea_fields.get(field_num, '')
            
            # Ensure field value is a string
            if field_value is None:
                field_value = ''
            else:
                field_value = str(field_value)
            
            # Pad or truncate to exact field length
            if len(field_value) > field_length:
                logger.warning(f"Field {field_name} ({field_num}) truncated from {len(field_value)} to {field_length} chars")
                field_value = field_value[:field_length]
            elif len(field_value) < field_length:
                field_value = field_value.ljust(field_length)  # Pad with spaces
            
            # Place field value in record at exact position
            for i, char in enumerate(field_value):
                if start_pos + i < len(record):
                    record[start_pos + i] = char
                else:
                    logger.error(f"Field {field_name} position {start_pos + i} exceeds record length {len(record)}")
                    break
        
        final_record = ''.join(record)
        
        # Final validation
        if len(final_record) != self.record_length:
            logger.error(f"Final record length is {len(final_record)}, expected {self.record_length}")
            # Force correct length
            if len(final_record) < self.record_length:
                final_record = final_record.ljust(self.record_length)
            else:
                final_record = final_record[:self.record_length]
        
        return final_record
    
    def list_mea_files(self) -> List[Dict]:
        """
        List all MEA files in output directory.
        
        Returns:
            List of file information dictionaries
        """
        if self.s3_only_mode:
            logger.warning("list_mea_files() not available in S3-only mode")
            return []
        
        mea_files = []
        
        for file_path in self.output_dir.glob("*.STD.MEA.*.dat"):
            try:
                file_info = self.get_file_info(file_path.name)
                mea_files.append(file_info)
            except Exception as e:
                logger.error(f"Error getting info for {file_path.name}: {e}")
        
        # Sort by creation time (newest first)
        mea_files.sort(key=lambda x: x['created_time'], reverse=True)
        
        return mea_files