import unittest
from unittest.mock import Mock, patch, mock_open
import json
import sys
from pathlib import Path

# Add the app directory to the Python path for testing
sys.path.append(str(Path(__file__).parent.parent))

from app.services.amps_eligibility_service import AMPSEligibilityService


class TestAMPSValidation(unittest.TestCase):
    """Test cases for AMPS eligibility data validation"""

    def setUp(self):
        """Set up test fixtures"""
        self.mock_layout_config = {
            "field_mappings": {
                "MEMBER ID": {"source": "member_id", "required": True, "max_length": 20},
                "MEMBER TYPE": {"source": "member_type", "required": True, "max_length": 1, "valid_values": ["P", "D"], "default": "P"},
                "FIRST NAME": {"source": "first_name", "required": True, "max_length": 50},
                "LAST NAME": {"source": "last_name", "required": True, "max_length": 50},
                "GENDER": {"source": "gender", "required": True, "max_length": 1, "valid_values": ["M", "F"]},
                "STATE": {"source": "state", "required": True, "max_length": 2},
                "ZIP CODE": {"source": "zip_code", "required": True, "max_length": 5}
            },
            "validation_rules": {
                "length_validations": {
                    "MEMBER TYPE": {"exact_length": 1},
                    "STATE": {"exact_length": 2},
                    "ZIP CODE": {"exact_length": 5},
                    "GENDER": {"exact_length": 1}
                }
            },
            "transformations": {
                "date_fields": ["EFFECTIVE DATE", "BIRTHDATE"],
                "phone_fields": ["PHONE NUMBER"]
            }
        }

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_validate_required_fields_success(self, mock_file, mock_getenv):
        """Test successful required field validation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Valid mapped data
            mapped_data = {
                "MEMBER ID": "123456",
                "MEMBER TYPE": "P",
                "FIRST NAME": "John",
                "LAST NAME": "Doe",
                "GENDER": "M",
                "STATE": "TN",
                "ZIP CODE": "37201"
            }
            
            result = service._validate_required_fields(mapped_data)
            self.assertTrue(result)

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_validate_required_fields_failure(self, mock_file, mock_getenv):
        """Test required field validation failure"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Missing required fields
            mapped_data = {
                "MEMBER ID": "",  # Required but empty
                "MEMBER TYPE": "P",
                "FIRST NAME": "John"
                # Missing LAST NAME (required)
            }
            
            result = service._validate_required_fields(mapped_data)
            self.assertFalse(result)

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_validate_field_length_success(self, mock_file, mock_getenv):
        """Test successful field length validation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Valid field lengths
            self.assertTrue(service._validate_field_length("MEMBER TYPE", "P"))
            self.assertTrue(service._validate_field_length("STATE", "TN"))
            self.assertTrue(service._validate_field_length("ZIP CODE", "37201"))
            self.assertTrue(service._validate_field_length("GENDER", "M"))

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_validate_field_length_failure(self, mock_file, mock_getenv):
        """Test field length validation failure"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Invalid field lengths
            self.assertFalse(service._validate_field_length("MEMBER TYPE", "PRIMARY"))  # Too long
            self.assertFalse(service._validate_field_length("STATE", "TENNESSEE"))  # Too long
            self.assertFalse(service._validate_field_length("ZIP CODE", "372011234"))  # Too long
            self.assertFalse(service._validate_field_length("GENDER", "MALE"))  # Too long

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_date_transformation_validation(self, mock_file, mock_getenv):
        """Test date transformation and validation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Valid date transformations
            self.assertEqual(service._transform_date_field("2011-04-01"), "04/01/2011")
            self.assertEqual(service._transform_date_field("04/01/2011"), "04/01/2011")
            self.assertEqual(service._transform_date_field("20110401"), "04/01/2011")
            
            # Invalid date transformations
            self.assertEqual(service._transform_date_field("invalid-date"), "")
            self.assertEqual(service._transform_date_field(""), "")
            self.assertEqual(service._transform_date_field(None), "")

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_phone_transformation_validation(self, mock_file, mock_getenv):
        """Test phone number transformation and validation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Valid phone transformations
            self.assertEqual(service._transform_phone_field("615-444-1212"), "6154441212")
            self.assertEqual(service._transform_phone_field("(615) 444-1212"), "6154441212")
            self.assertEqual(service._transform_phone_field("6154441212"), "6154441212")
            
            # Edge cases
            self.assertEqual(service._transform_phone_field(""), "")
            self.assertEqual(service._transform_phone_field(None), "")

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_gender_transformation_validation(self, mock_file, mock_getenv):
        """Test gender transformation and validation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Valid gender transformations
            self.assertEqual(service._transform_gender_field("M"), "M")
            self.assertEqual(service._transform_gender_field("MALE"), "M")
            self.assertEqual(service._transform_gender_field("F"), "F")
            self.assertEqual(service._transform_gender_field("FEMALE"), "F")
            
            # Invalid gender values
            self.assertEqual(service._transform_gender_field("X"), "")
            self.assertEqual(service._transform_gender_field(""), "")
            self.assertEqual(service._transform_gender_field(None), "")

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_zip_code_transformation_validation(self, mock_file, mock_getenv):
        """Test ZIP code transformation and validation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Valid ZIP code transformations
            self.assertEqual(service._transform_zip_code_field("70105"), "70105")
            self.assertEqual(service._transform_zip_code_field("70105-1234"), "70105")
            self.assertEqual(service._transform_zip_code_field("701"), "00701")  # Pad with zeros
            
            # Edge cases
            self.assertEqual(service._transform_zip_code_field(""), "")
            self.assertEqual(service._transform_zip_code_field(None), "")

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_transform_member_type_field(self, mock_file, mock_getenv):
        """Test member type field transformation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Test member type transformations
            self.assertEqual(service._transform_member_type_field("P"), "P")
            self.assertEqual(service._transform_member_type_field("PRIMARY"), "P")
            self.assertEqual(service._transform_member_type_field("SUBSCRIBER"), "P")
            self.assertEqual(service._transform_member_type_field("D"), "D")
            self.assertEqual(service._transform_member_type_field("DEPENDENT"), "D")
            self.assertEqual(service._transform_member_type_field("SPOUSE"), "D")
            self.assertEqual(service._transform_member_type_field(""), "P")  # Default
            self.assertEqual(service._transform_member_type_field(None), "P")  # Default

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_comprehensive_member_data_mapping(self, mock_file, mock_getenv):
        """Test comprehensive member data mapping with validation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Sample member data
            member_data = {
                "member_id": "65000001",
                "member_type": "PRIMARY",  # Should be transformed to "P"
                "first_name": "John",
                "last_name": "Smith",
                "gender": "MALE",  # Should be transformed to "M"
                "state": "tn",  # Should be transformed to "TN"
                "zip_code": "70105-1234"  # Should be transformed to "70105"
            }
            
            mapped_data = service._map_member_data(member_data)
            
            # Verify transformations
            self.assertEqual(mapped_data["MEMBER ID"], "65000001")
            self.assertEqual(mapped_data["MEMBER TYPE"], "P")  # Transformed from PRIMARY
            self.assertEqual(mapped_data["FIRST NAME"], "John")
            self.assertEqual(mapped_data["LAST NAME"], "Smith")
            self.assertEqual(mapped_data["GENDER"], "M")  # Transformed from MALE
            self.assertEqual(mapped_data["STATE"], "TN")  # Transformed from tn
            self.assertEqual(mapped_data["ZIP CODE"], "70105")  # Transformed from 70105-1234


if __name__ == '__main__':
    unittest.main()
