"""
Sunfire file generator for creating pipe-delimited format files.
"""

import hashlib
import tempfile
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.utils.sunfire_mapper import SunfireFieldMapper
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class SunfireFileGenerator:
    """Generates Sunfire files in pipe-delimited format."""
    
    def __init__(self, output_dir: Optional[str] = None, s3_only_mode: bool = False):
        """
        Initialize Sunfire file generator.
        
        Args:
            output_dir: Directory to save files
            s3_only_mode: If True, files are only created temporarily for S3 upload
        """
        self.s3_only_mode = s3_only_mode
        
        if not s3_only_mode:
            if output_dir is None:
                output_dir = os.getenv("LOCAL_OUTPUT_DIR", "./sunfire_output")
            self.output_dir = Path(output_dir)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created/verified local output directory: {self.output_dir}")
        else:
            self.output_dir = None
        
        self.provider_mapper = SunfireFieldMapper('provider')
        
        mode_desc = "S3-only mode" if s3_only_mode else f"local output directory: {self.output_dir}"
        logger.info(f"Sunfire file generator initialized with {mode_desc}")
    
    def generate_filename(self, file_type: str = 'provider') -> str:
        """
        Generate Sunfire filename according to specification.
        
        Format: Healthy Mississippi Inc_Provider_MMDDYYYY.txt
        
        Args:
            file_type: 'provider' (default)
        
        Returns:
            Generated filename
        """
        now = datetime.now()
        date_part = now.strftime('%m%d%Y')
        
        filename = f"Healthy Mississippi Inc_{file_type.capitalize()}_{date_part}.txt"
        return filename
    
    def generate_provider_file(self, provider_records: List[Dict],
                              filename: Optional[str] = None,
                              include_header: bool = True) -> Tuple[str, str]:
        """
        Generate provider file from provider records.
        
        Args:
            provider_records: List of provider data dictionaries
            filename: Optional custom filename
            include_header: Whether to include header line
            
        Returns:
            Tuple of (filename, file_path)
        """
        if not provider_records:
            raise ValueError("No provider records provided")
        
        # Remove duplicates
        unique_records = self._deduplicate_records(provider_records)
        logger.info(f"Original records: {len(provider_records)}, Unique: {len(unique_records)}, Duplicates removed: {len(provider_records) - len(unique_records)}")
        
        if not unique_records:
            raise ValueError("No unique provider records found after deduplication")
        
        # Generate filename if not provided
        if filename is None:
            filename = self.generate_filename('provider')
        
        # Determine file path based on mode
        if self.s3_only_mode:
            temp_fd, file_path = tempfile.mkstemp(suffix='.txt', prefix='sunfire_provider_')
            file_path = Path(file_path)
            os.close(temp_fd)
        else:
            file_path = self.output_dir / filename
        
        logger.info(f"Generating Sunfire provider file: {filename} with {len(unique_records)} unique records")
        
        try:
            with open(file_path, 'w', encoding='utf-8', newline='') as f:
                # Write header if requested
                if include_header:
                    header_line = self.provider_mapper.create_header_line()
                    f.write(header_line + '\n')
                
                # Write data records
                for i, provider_data in enumerate(unique_records, 1):
                    try:
                        field_values = self.provider_mapper.map_record_to_file(provider_data)
                        record_line = self.provider_mapper.create_record_line(field_values)
                        f.write(record_line + '\n')
                        
                    except Exception as e:
                        logger.error(f"Error creating provider record {i}: {e}")
                        raise
            
            mode_info = "temporary file for S3 upload" if self.s3_only_mode else "local file"
            logger.info(f"Sunfire provider {mode_info} generated successfully: {file_path}")
            
            file_hash = self._calculate_file_hash(file_path)
            logger.info(f"File hash (MD5): {file_hash}")
            
            return filename, str(file_path)
            
        except Exception as e:
            logger.error(f"Error generating Sunfire provider file: {e}")
            if file_path.exists():
                file_path.unlink()
            raise
    
    def _deduplicate_records(self, records: List[Dict]) -> List[Dict]:
        """Remove duplicate records based on all field values."""
        unique_records = []
        seen_signatures = set()
        duplicate_count = 0
        
        for i, record in enumerate(records):
            try:
                field_values = self.provider_mapper.map_record_to_file(record)
                record_signature = self.provider_mapper.create_record_line(field_values)
                
                if record_signature in seen_signatures:
                    duplicate_count += 1
                    logger.debug(f"Duplicate provider record found at index {i}")
                else:
                    seen_signatures.add(record_signature)
                    unique_records.append(record)
                    
            except Exception as e:
                logger.error(f"Error processing provider record {i} for deduplication: {e}")
                continue
        
        if duplicate_count > 0:
            logger.info(f"Removed {duplicate_count} duplicate provider records during deduplication")
        
        return unique_records
    
    def cleanup_temp_file(self, file_path: str) -> None:
        """Clean up temporary file after S3 upload."""
        if self.s3_only_mode:
            try:
                temp_path = Path(file_path)
                if temp_path.exists():
                    temp_path.unlink()
                    logger.info(f"Cleaned up temporary file: {file_path}")
            except Exception as e:
                logger.warning(f"Failed to clean up temporary file {file_path}: {e}")
    
    def _calculate_file_hash(self, file_path: Path) -> str:
        """Calculate MD5 hash of the generated file."""
        hash_md5 = hashlib.md5()
        
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        
        return hash_md5.hexdigest()
