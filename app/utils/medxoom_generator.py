"""
Medxoom file generator for creating pipe-delimited claim files.
"""
import os
import hashlib
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.utils.medxoom_mapper import MedxoomFieldMapper
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class MedxoomFileGenerator:
    """Generates Medxoom claim files in pipe-delimited format."""
    
    def __init__(self, output_dir: Optional[str] = None, s3_only_mode: bool = False):
        """
        Initialize Medxoom file generator.
        
        Args:
            output_dir: Directory to save files
            s3_only_mode: If True, files are only created temporarily for S3 upload
        """
        self.s3_only_mode = s3_only_mode
        
        if not s3_only_mode:
            if output_dir is None:
                output_dir = os.getenv("LOCAL_OUTPUT_DIR", "./medxoom_output")
            self.output_dir = Path(output_dir)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created/verified local output directory: {self.output_dir}")
        else:
            self.output_dir = None
        
        self.header_mapper = MedxoomFieldMapper('header')
        self.detail_mapper = MedxoomFieldMapper('detail')
        
        mode_desc = "S3-only mode" if s3_only_mode else f"local output directory: {self.output_dir}"
        logger.info(f"Medxoom file generator initialized with {mode_desc}")
    
    def generate_filename(self, file_type: str = 'header') -> str:
        """
        Generate Medxoom filename according to specification.
        
        Format: MX_Claim_Header_YYYYMMDD_HHMMSS.txt or MX_Claim_Detail_YYYYMMDD_HHMMSS.txt
        
        Args:
            file_type: 'header' or 'detail'
        
        Returns:
            Generated filename
        """
        now = datetime.now()
        datetime_part = now.strftime('%Y%m%d_%H%M%S')
        
        if file_type == 'header':
            filename = f"MX_Claim_Header_{datetime_part}.txt"
        elif file_type == 'detail':
            filename = f"MX_Claim_Detail_{datetime_part}.txt"
        else:
            raise ValueError(f"Invalid file_type: {file_type}. Must be 'header' or 'detail'")
        
        return filename
    
    def generate_header_file(self, header_records: List[Dict],
                            filename: Optional[str] = None,
                            include_header: bool = True) -> Tuple[str, str]:
        """
        Generate claim header file from header records.
        
        Args:
            header_records: List of claim header data dictionaries
            filename: Optional custom filename
            include_header: Whether to include header line
            
        Returns:
            Tuple of (filename, file_path)
        """
        if not header_records:
            raise ValueError("No header records provided")
        
        # Remove duplicates
        unique_records = self._deduplicate_header_records(header_records)
        logger.info(f"Original header records: {len(header_records)}, Unique: {len(unique_records)}, "
                   f"Duplicates removed: {len(header_records) - len(unique_records)}")
        
        if not unique_records:
            raise ValueError("No unique header records found after deduplication")
        
        # Generate filename if not provided
        if filename is None:
            filename = self.generate_filename('header')
        
        # Determine file path based on mode
        if self.s3_only_mode:
            temp_fd, file_path = tempfile.mkstemp(suffix='.txt', prefix='medxoom_header_')
            file_path = Path(file_path)
            os.close(temp_fd)
        else:
            file_path = self.output_dir / filename
        
        logger.info(f"Generating Medxoom claim header file: {filename} with {len(unique_records)} unique records")
        
        try:
            with open(file_path, 'w', encoding='utf-8', newline='') as f:
                # Write header if requested
                if include_header:
                    header_line = self.header_mapper.create_header_line()
                    f.write(header_line + '\n')
                
                # Write data records
                for i, header_data in enumerate(unique_records, 1):
                    field_values = self.header_mapper.map_record_to_file(header_data)
                    record_line = self.header_mapper.create_record_line(field_values)
                    f.write(record_line + '\n')
            
            mode_info = "temporary file for S3 upload" if self.s3_only_mode else "local file"
            logger.info(f"Medxoom claim header {mode_info} generated successfully: {file_path}")
            
            file_hash = self._calculate_file_hash(file_path)
            logger.info(f"Header file hash (MD5): {file_hash}")
            
            return filename, str(file_path)
            
        except Exception as e:
            logger.error(f"Error generating Medxoom claim header file: {e}")
            if file_path.exists():
                file_path.unlink()
            raise
    
    def generate_detail_file(self, detail_records: List[Dict],
                            filename: Optional[str] = None,
                            include_header: bool = True) -> Tuple[str, str]:
        """
        Generate claim detail file from detail records.
        
        Args:
            detail_records: List of claim detail data dictionaries
            filename: Optional custom filename
            include_header: Whether to include header line
            
        Returns:
            Tuple of (filename, file_path)
        """
        if not detail_records:
            raise ValueError("No detail records provided")
        
        # Remove duplicates
        unique_records = self._deduplicate_detail_records(detail_records)
        logger.info(f"Original detail records: {len(detail_records)}, Unique: {len(unique_records)}, "
                   f"Duplicates removed: {len(detail_records) - len(unique_records)}")
        
        if not unique_records:
            raise ValueError("No unique detail records found after deduplication")
        
        # Generate filename if not provided
        if filename is None:
            filename = self.generate_filename('detail')
        
        # Determine file path based on mode
        if self.s3_only_mode:
            temp_fd, file_path = tempfile.mkstemp(suffix='.txt', prefix='medxoom_detail_')
            file_path = Path(file_path)
            os.close(temp_fd)
        else:
            file_path = self.output_dir / filename
        
        logger.info(f"Generating Medxoom claim detail file: {filename} with {len(unique_records)} unique records")
        
        try:
            with open(file_path, 'w', encoding='utf-8', newline='') as f:
                # Write header if requested
                if include_header:
                    header_line = self.detail_mapper.create_header_line()
                    f.write(header_line + '\n')
                
                # Write data records
                for i, detail_data in enumerate(unique_records, 1):
                    field_values = self.detail_mapper.map_record_to_file(detail_data)
                    record_line = self.detail_mapper.create_record_line(field_values)
                    f.write(record_line + '\n')
            
            mode_info = "temporary file for S3 upload" if self.s3_only_mode else "local file"
            logger.info(f"Medxoom claim detail {mode_info} generated successfully: {file_path}")
            
            file_hash = self._calculate_file_hash(file_path)
            logger.info(f"Detail file hash (MD5): {file_hash}")
            
            return filename, str(file_path)
            
        except Exception as e:
            logger.error(f"Error generating Medxoom claim detail file: {e}")
            if file_path.exists():
                file_path.unlink()
            raise
    
    def _deduplicate_header_records(self, records: List[Dict]) -> List[Dict]:
        """Remove exact duplicate header records where ALL field values match."""
        unique_records = []
        seen_records = set()
        duplicate_count = 0
        
        for i, record in enumerate(records):
            try:
                # Create a hashable signature from all field values
                # Sort keys to ensure consistent ordering
                record_tuple = tuple(sorted((k, str(v)) for k, v in record.items()))
                
                if record_tuple not in seen_records:
                    unique_records.append(record)
                    seen_records.add(record_tuple)
                else:
                    duplicate_count += 1
                    claim_number = record.get('claim_number', 'Unknown')
                    logger.debug(f"Exact duplicate header record found at index {i}: claim_number={claim_number}")
                    
            except Exception as e:
                logger.warning(f"Error processing header record at index {i}: {e}")
                continue
        
        if duplicate_count > 0:
            logger.info(f"Removed {duplicate_count} exact duplicate header records during deduplication")
        
        return unique_records
    
    def _deduplicate_detail_records(self, records: List[Dict]) -> List[Dict]:
        """Remove exact duplicate detail records where ALL field values match."""
        unique_records = []
        seen_records = set()
        duplicate_count = 0
        
        for i, record in enumerate(records):
            try:
                # Create a hashable signature from all field values
                # Sort keys to ensure consistent ordering
                record_tuple = tuple(sorted((k, str(v)) for k, v in record.items()))
                
                if record_tuple not in seen_records:
                    unique_records.append(record)
                    seen_records.add(record_tuple)
                else:
                    duplicate_count += 1
                    claim_number = record.get('claim_number', 'Unknown')
                    line_number = record.get('line_number', 'Unknown')
                    logger.debug(f"Exact duplicate detail record found at index {i}: claim={claim_number}, line={line_number}")
                    
            except Exception as e:
                logger.warning(f"Error processing detail record at index {i}: {e}")
                continue
        
        if duplicate_count > 0:
            logger.info(f"Removed {duplicate_count} exact duplicate detail records during deduplication")
        
        return unique_records
    
    def cleanup_temp_file(self, file_path: str) -> None:
        """Clean up temporary file after S3 upload."""
        if self.s3_only_mode:
            try:
                Path(file_path).unlink(missing_ok=True)
                logger.debug(f"Cleaned up temporary file: {file_path}")
            except Exception as e:
                logger.warning(f"Error cleaning up temporary file {file_path}: {e}")
    
    def _calculate_file_hash(self, file_path: Path) -> str:
        """Calculate MD5 hash of the generated file."""
        hash_md5 = hashlib.md5()
        
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        
        return hash_md5.hexdigest()
