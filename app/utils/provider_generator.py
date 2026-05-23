"""
Provider import file generator for creating fixed-width format files.
"""

import hashlib
import tempfile
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.utils.provider_mapper import ProviderFieldMapper
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class ProviderFileGenerator:
    """Generates provider import files in fixed-width format."""
    
    def __init__(self, output_dir: Optional[str] = None, s3_only_mode: bool = False):
        """
        Initialize provider file generator.
        
        Args:
            output_dir: Directory to save provider files. Defaults to LOCAL_OUTPUT_DIR or ./provider_output
            s3_only_mode: If True, files are only created temporarily for S3 upload
        """
        self.s3_only_mode = s3_only_mode
        
        if not s3_only_mode:
            if output_dir is None:
                # Check environment variable first, then use default
                output_dir = os.getenv("LOCAL_OUTPUT_DIR", "./edi_output")
            self.output_dir = Path(output_dir)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created/verified local output directory: {self.output_dir}")
        else:
            self.output_dir = None
            
        self.field_mapper = ProviderFieldMapper()
        self.record_length = self.field_mapper.get_record_length()
        
        mode_desc = "S3-only mode" if s3_only_mode else f"local output directory: {self.output_dir}"
        logger.info(f"Provider file generator initialized with {mode_desc}")
    
    def generate_filename(self, contract_id: str = "CONTRACT", sequence_number: int = 1, 
                         is_test: bool = False) -> str:
        """
        Generate provider filename according to specification.
        
        Format: [P/T].PROVIDER.YYYYMMDD.Thhmmss.CONTRACT.nnnnnnnn.dat
        
        Args:
            contract_id: Contract identifier (will be cleaned for filename use)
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
        
        # Clean contract ID for filename
        contract_clean = self._clean_contract_name_for_filename(contract_id)
        
        filename = f"{file_type}.PROVIDER.{date_part}.{time_part}.{contract_clean}.{sequence_part}.dat"
        return filename
    
    def generate_provider_file(self, provider_records: List[Dict], 
                         filename: Optional[str] = None, 
                         plan_name: Optional[str] = None,
                         is_test: bool = False) -> Tuple[str, str]:
        """
        Generate provider file from provider records.
        
        Args:
            provider_records: List of provider data dictionaries
            filename: Optional custom filename
            plan_name: Optional plan name override. If None, extracts from first record
            is_test: True for test mode, False for production mode
            
        Returns:
            Tuple of (filename, file_path)
        """
        if not provider_records:
            raise ValueError("No provider records provided")
        
        # Remove duplicate records before processing
        unique_records = self._deduplicate_records(provider_records)
        logger.info(f"Original records: {len(provider_records)}, Unique records: {len(unique_records)}, Duplicates removed: {len(provider_records) - len(unique_records)}")
        
        if not unique_records:
            raise ValueError("No unique provider records found after deduplication")
        
        # Extract plan name from first record if not provided
        if plan_name is None:
            plan_name = self._extract_plan_name_from_record(unique_records[0])
        
        # Generate filename if not provided
        if filename is None:
            sequence_number = self._get_next_sequence_number(plan_name, is_test)
            filename = self.generate_filename(plan_name, sequence_number, is_test)
        
        # Determine file path based on mode
        if self.s3_only_mode:
            # Create temporary file for S3 upload
            temp_fd, file_path = tempfile.mkstemp(suffix='.dat', prefix='provider_')
            file_path = Path(file_path)
            os.close(temp_fd)  # Close the file descriptor, we'll open it ourselves
        else:
            file_path = self.output_dir / filename
        
        logger.info(f"Generating provider file: {filename} with {len(unique_records)} unique records")
        
        try:
            with open(file_path, 'w', encoding='ascii', newline='') as f:
                for i, provider_data in enumerate(unique_records, 1):
                    try:
                        # Create provider record
                        provider_record = self.create_provider_record(provider_data)
                        
                        # Validate record length
                        if len(provider_record) != self.record_length:
                            logger.error(f"Record {i} length is {len(provider_record)}, expected {self.record_length}")
                            raise ValueError(f"Record {i} has incorrect length: {len(provider_record)} (expected {self.record_length})")
                        
                        # Write record with newline (except for last record)
                        if i < len(unique_records):
                            f.write(provider_record + '\n')
                        else:
                            f.write(provider_record)  # No newline after last record
                        
                    except Exception as e:
                        logger.error(f"Error creating provider record {i}: {e}")
                        raise
            
            mode_info = "temporary file for S3 upload" if self.s3_only_mode else "local file"
            logger.info(f"Provider {mode_info} generated successfully: {file_path}")
            
            # Validate final file
            self._validate_generated_file(file_path, len(unique_records))
            
            # Calculate file hash
            file_hash = self._calculate_file_hash(file_path)
            logger.info(f"File hash (MD5): {file_hash}")
            
            return filename, str(file_path)
            
        except Exception as e:
            logger.error(f"Error generating provider file: {e}")
            # Clean up partial file
            if file_path.exists():
                file_path.unlink()
            raise

    def _deduplicate_records(self, provider_records: List[Dict]) -> List[Dict]:
        """
        Remove duplicate provider records based on all field values.
        Two records are considered duplicates if all mapped field values are identical.
        
        Args:
            provider_records: List of provider data dictionaries
            
        Returns:
            List of unique provider records
        """
        unique_records = []
        seen_signatures = set()
        duplicate_count = 0
        
        for i, record in enumerate(provider_records):
            try:
                # Generate the actual provider record string to check for duplicates
                provider_record = self.create_provider_record(record)
                
                # Use the full record as signature for deduplication
                record_signature = provider_record
                
                if record_signature in seen_signatures:
                    duplicate_count += 1
                    logger.debug(f"Duplicate record found at index {i}: provider_id={record.get('provider_id', 'N/A')}")
                else:
                    seen_signatures.add(record_signature)
                    unique_records.append(record)
                    
            except Exception as e:
                logger.error(f"Error processing record {i} for deduplication: {e}")
                # Skip this record if we can't process it
                continue
        
        if duplicate_count > 0:
            logger.info(f"Removed {duplicate_count} duplicate records during deduplication")
        
        return unique_records

    def _validate_generated_file(self, file_path: Path, expected_records: int) -> None:
        """
        Validate the generated provider file format.
        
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
        expected_length = (self.record_length * expected_records) + (expected_records - 1) # records + newlines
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
    
    def _get_next_sequence_number(self, contract_id: str, is_test: bool = False) -> int:
        """
        Get next sequence number for the contract.
        
        Args:
            contract_id: Contract ID to search for
            is_test: True for test files, False for production files
            
        Returns:
            Next sequence number
        """
        if self.s3_only_mode:
            # In S3-only mode, we can't check existing files locally
            # Return a timestamp-based sequence number
            return int(datetime.now().strftime('%H%M%S'))
        
        file_prefix = "T" if is_test else "P"
        contract_upper = contract_id.upper()
        pattern = f"{file_prefix}.PROVIDER.*.{contract_upper}.*.dat"
        existing_files = list(self.output_dir.glob(pattern))
        
        if not existing_files:
            return 1
        
        max_sequence = 0
        for file_path in existing_files:
            try:
                # Extract sequence number from filename
                parts = file_path.stem.split('.')
                if len(parts) >= 6:
                    sequence_str = parts[5]  # 6th part (0-indexed)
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
    
    def _clean_contract_name_for_filename(self, contract_id: str) -> str:
        """
        Clean contract ID to be suitable for filename.
        
        Args:
            contract_id: Raw contract ID
            
        Returns:
            Cleaned contract ID suitable for filename
        """
        import re
        
        # Remove leading/trailing whitespace
        clean_name = contract_id.strip()
        
        # Replace invalid filename characters with underscores
        # Keep alphanumeric, underscore, hyphen
        clean_name = re.sub(r'[^A-Za-z0-9_\-]', '_', clean_name)
        
        # Remove multiple consecutive underscores
        clean_name = re.sub(r'_+', '_', clean_name)
        
        # Remove leading/trailing underscores
        clean_name = clean_name.strip('_')
        
        # Limit length for filename (max 15 characters for contract part)
        if len(clean_name) > 15:
            clean_name = clean_name[:15]
            logger.info(f"Truncated contract ID to 15 characters: {clean_name}")
        
        # Ensure it's not empty
        if not clean_name:
            clean_name = "CONTRACT"
        
        # Convert to uppercase for consistency
        return clean_name.upper()
    
    def _extract_plan_name_from_record(self, provider_data: Dict) -> str:
        """
        Extract plan name from provider record to use in filename.
        
        Args:
            provider_data: Dictionary containing provider record data
            
        Returns:
            Plan name suitable for filename (cleaned and formatted)
        """
        try:
            # For provider files, use provider_group_id or contract info as plan name
            plan_name = provider_data.get('provider_group_id') or provider_data.get('contract_id', 'H8879')
            
            if plan_name and str(plan_name).strip():
                # Clean the plan name for filename use
                clean_name = self._clean_contract_name_for_filename(str(plan_name))
                logger.info(f"Extracted plan name from provider record: '{plan_name}' -> '{clean_name}'")
                return clean_name
            else:
                logger.warning("Could not extract plan name from provider record, using default")
                return "H8879"
                
        except Exception as e:
            logger.error(f"Error extracting plan name from provider record: {e}")
            return "H8879"

    def create_provider_record(self, provider_data: Dict) -> str:
        """
        Create a single provider record from provider data.
        
        Args:
            provider_data: Dictionary containing provider record data
            
        Returns:
            Fixed-width provider record string of exactly record_length characters
        """
        # Map provider data to provider fields
        provider_fields = self.field_mapper.map_provider_to_file(provider_data)
        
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
            field_value = provider_fields.get(field_num, '')
            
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

    def get_file_info(self, filename: str) -> Dict:
        """
        Get information about a provider file.
        
        Args:
            filename: Name of the provider file
            
        Returns:
            Dictionary with file information
        """
        if self.s3_only_mode:
            logger.warning("get_file_info() not available in S3-only mode")
            return {}
        
        file_path = self.output_dir / filename
        
        if not file_path.exists():
            raise FileNotFoundError(f"Provider file not found: {filename}")
        
        # Get file stats
        file_stats = file_path.stat()

        # Count records
        record_count = 0
        with open(file_path, 'r', encoding='ascii') as f:
            for line in f:
                if line.strip():  # Skip empty lines
                    record_count += 1
        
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
    
    def list_provider_files(self) -> List[Dict]:
        """
        List all provider files in output directory.
        
        Returns:
            List of file information dictionaries
        """
        if self.s3_only_mode:
            logger.warning("list_provider_files() not available in S3-only mode")
            return []
        
        provider_files = []
        
        # Look for both PROVIDER and PRV_SPEC files
        for pattern in ["*.PROVIDER.*.dat", "*.PRV_SPEC.*.dat"]:
            for file_path in self.output_dir.glob(pattern):
                try:
                    file_info = self.get_file_info(file_path.name)
                    provider_files.append(file_info)
                except Exception as e:
                    logger.error(f"Error getting info for {file_path.name}: {e}")
        
        # Sort by creation time (newest first)
        provider_files.sort(key=lambda x: x['created_time'], reverse=True)
        
        return provider_files
