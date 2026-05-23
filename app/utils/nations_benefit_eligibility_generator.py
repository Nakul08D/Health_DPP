import json
import os
import shutil
from datetime import datetime
from typing import List, Dict, Any
import logging
from app.utils.nations_benefit_transformer import NationsBenefitTransformer

class NationsBenefitEligibilityGenerator:
    def __init__(self, layout_path: str = None):
        """Initialize Nations Benefit eligibility generator"""
        self.logger = logging.getLogger(__name__)
        
        self.layout_path = layout_path or os.path.join(
            os.path.dirname(__file__), '..', 'config', 'nations_benefit_layout.json'
        )
        
        self.layout = self._load_layout()
        self.transformer = NationsBenefitTransformer(self.layout_path)
        
    def _load_layout(self) -> Dict[str, Any]:
        """Load the Nations Benefit layout configuration"""
        try:
            with open(self.layout_path, 'r') as f:
                layout = json.load(f)
            return layout
        except FileNotFoundError:
            self.logger.error(f"Layout file not found: {self.layout_path}")
            raise
        except json.JSONDecodeError as e:
            self.logger.error(f"Invalid JSON in layout file: {e}")
            raise
    
    def generate_filename(self, environment: str = "PROD", date_str: str = None) -> str:
        """Generate filename according to Nations Benefit convention"""
        if not date_str:
            date_str = datetime.now().strftime("%Y%m%d")
        
        template = self.layout.get("fileNameTemplate", "H729_ELF2_NPP_WLY_{environment}_{date}")
        return f"{template.format(environment=environment, date=date_str)}.txt"
    
    def _validate_required_fields(self, record: Dict[str, Any]) -> List[str]:
        """Validate required fields are present and not empty"""
        errors = []
        for field in self.layout["fields"]:
            if field["required"]:
                field_name = field["fieldName"]
                if not record.get(field_name) or str(record[field_name]).strip() == "":
                    errors.append(f"Required field '{field_name}' is missing or empty")
        return errors
    
    def _validate_field_length(self, record: Dict[str, Any]) -> List[str]:
        """Validate field lengths don't exceed maximum"""
        errors = []
        for field in self.layout["fields"]:
            field_name = field["fieldName"]
            max_length = field["maxLength"]
            value = str(record.get(field_name, ""))
            if len(value) > max_length:
                errors.append(f"Field '{field_name}' length {len(value)} exceeds maximum {max_length}")
        return errors
    
    def _format_record(self, record: Dict[str, Any]) -> str:
        """Format a single record according to layout"""
        formatted_fields = []
        
        for field in self.layout["fields"]:
            field_name = field["fieldName"]
            value = str(record.get(field_name, "")).strip()
            
            # Apply field-specific formatting
            if field["fieldType"] == "Numeric" and value:
                # Remove any non-numeric characters for numeric fields
                value = ''.join(filter(str.isdigit, value))
            
            # Truncate if exceeds max length
            max_length = field["maxLength"]
            if len(value) > max_length:
                value = value[:max_length]
                self.logger.warning(f"Field '{field_name}' truncated to {max_length} characters")
            
            formatted_fields.append(value)
        
        return self.layout["delimiter"].join(formatted_fields)
    
    def _generate_header(self) -> str:
        """Generate header row with field names"""
        field_names = [field["fieldName"] for field in self.layout["fields"]]
        return self.layout["delimiter"].join(field_names)
    
    def _generate_trailer(self, record_count: int) -> str:
        """Generate trailer record"""
        trailer_fields = []
        for field in self.layout["trailerRecord"]["fields"]:
            if field["fieldName"] == "RecordType":
                trailer_fields.append(field["value"])
            elif field["fieldName"] == "RecordCount":
                # Include header + data records + trailer = total records
                trailer_fields.append(str(record_count + 2))
        
        return self.layout["delimiter"].join(trailer_fields)
    
    def _ensure_output_directory(self, output_path: str) -> str:
        """Ensure output directory exists and handle temp folder cleanup"""
        # Get the directory path
        if output_path.endswith('.txt'):
            output_dir = os.path.dirname(output_path)
        else:
            output_dir = output_path
        
        # Create directory if it doesn't exist
        try:
            os.makedirs(output_dir, exist_ok=True)
        except Exception as e:
            self.logger.error(f"Failed to create directory {output_dir}: {e}")
            raise
        
        # Check if directory has 'temp' in the name and clear it if needed
        if 'temp' in output_dir.lower():
            self._clear_temp_directory(output_dir)
        
        return output_dir
    
    def _clear_temp_directory(self, temp_dir: str):
        """Clear contents of temp directory"""
        try:
            if os.path.exists(temp_dir) and os.path.isdir(temp_dir):
                # Remove all files and subdirectories
                for filename in os.listdir(temp_dir):
                    file_path = os.path.join(temp_dir, filename)
                    try:
                        if os.path.isfile(file_path) or os.path.islink(file_path):
                            os.unlink(file_path)
                        elif os.path.isdir(file_path):
                            shutil.rmtree(file_path)
                    except Exception as e:
                        self.logger.warning(f"Failed to remove {file_path}: {e}")
        except Exception as e:
            self.logger.error(f"Error clearing temp directory {temp_dir}: {e}")

    def generate_file(self, 
                     member_data: List[Dict[str, Any]], 
                     output_path: str,
                     environment: str = "PROD") -> Dict[str, Any]:
        """Generate Nations Benefit eligibility file"""
        
        try:
            # Ensure output directory exists and handle temp cleanup
            output_dir = self._ensure_output_directory(output_path)
            
            # Transform data
            transformed_data = []
            validation_errors = []
            
            for i, member in enumerate(member_data):
                try:
                    # Transform member data
                    transformed_member = self.transformer.transform(member)
                    
                    # Validate transformed data
                    field_errors = self._validate_required_fields(transformed_member)
                    length_errors = self._validate_field_length(transformed_member)
                    
                    if field_errors or length_errors:
                        all_errors = field_errors + length_errors
                        validation_errors.extend([
                            f"Record {i+1}: {error}" for error in all_errors
                        ])
                        continue
                    
                    transformed_data.append(transformed_member)
                    
                except Exception as e:
                    error_msg = f"Record {i+1}: Transformation error - {str(e)}"
                    validation_errors.append(error_msg)
                    continue
            
            if not transformed_data:
                raise ValueError("No valid records to generate file")
            
            # Generate filename if not provided
            if not output_path.endswith('.txt'):
                filename = self.generate_filename(environment)
                output_path = os.path.join(output_dir, filename)
            
            # Write file
            with open(output_path, 'w', newline='', encoding='utf-8') as f:
                # Write header if specified in layout
                if self.layout.get("hasHeader", False):
                    header = self._generate_header()
                    f.write(header + '\n')
                
                # Write data records
                for record in transformed_data:
                    formatted_record = self._format_record(record)
                    f.write(formatted_record + '\n')
                
                # Write trailer if specified in layout
                if self.layout.get("hasTrailer", False):
                    trailer = self._generate_trailer(len(transformed_data))
                    f.write(trailer)
            
            file_size = os.path.getsize(output_path)
            
            # Return generation summary
            return {
                "success": True,
                "file_path": output_path,
                "records_processed": len(member_data),
                "records_written": len(transformed_data),
                "validation_errors": validation_errors,
                "file_size_bytes": file_size
            }
            
        except Exception as e:
            self.logger.error(f"Error generating Nations Benefit eligibility file: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "records_processed": len(member_data) if member_data else 0,
                "records_written": 0,
                "validation_errors": validation_errors if 'validation_errors' in locals() else []
            }
