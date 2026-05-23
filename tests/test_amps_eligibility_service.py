import unittest
from unittest.mock import Mock, patch, MagicMock, mock_open
import json
import os
import tempfile
import shutil
from pathlib import Path
from datetime import datetime
import csv

from app.services.amps_eligibility_service import AMPSEligibilityService


class TestAMPSEligibilityService(unittest.TestCase):
    """Test cases for AMPS Eligibility Service"""

    def setUp(self):
        """Set up test fixtures"""
        # Mock layout configuration
        self.mock_layout_config = {
            "file_name_pattern": "QXA_Eligibility_{timestamp}.txt",
            "delimiter": "|",
            "has_header": True,
            "headers": [
                "MEMBER ID", "MEMBER TYPE", "PRIMARY MEMBER ID", "FIRST NAME", "LAST NAME",
                "ADDRESS LINE 1", "ADDRESS LINE 2", "CITY", "STATE", "ZIP CODE",
                "PHONE NUMBER", "FAX NUMBER", "EMAIL ADDRESS", "GENDER",
                "EFFECTIVE DATE", "TERMINATION DATE", "BIRTHDATE", "CLIENT CODE",
                "GROUP NUMBER", "SUB-GROUP NUMBER", "PLAN CODE"
            ],
            "field_mappings": {
                "MEMBER ID": {"source": "member_id", "required": True, "max_length": 20},
                "MEMBER TYPE": {"source": "member_type", "required": True, "max_length": 1, "default": "P"},
                "PRIMARY MEMBER ID": {"source": "primary_member_id", "required": False, "max_length": 20},
                "FIRST NAME": {"source": "first_name", "required": True, "max_length": 50},
                "LAST NAME": {"source": "last_name", "required": True, "max_length": 50},
                "ADDRESS LINE 1": {"source": "address_line_1", "required": True, "max_length": 50},
                "ADDRESS LINE 2": {"source": "address_line_2", "required": False, "max_length": 50},
                "CITY": {"source": "city", "required": True, "max_length": 50},
                "STATE": {"source": "state", "required": True, "max_length": 2},
                "ZIP CODE": {"source": "zip_code", "required": True, "max_length": 5},
                "PHONE NUMBER": {"source": "phone_number", "required": False, "max_length": 15},
                "FAX NUMBER": {"source": "fax_number", "required": False, "max_length": 15},
                "EMAIL ADDRESS": {"source": "email_address", "required": False, "max_length": 100},
                "GENDER": {"source": "gender", "required": True, "max_length": 1},
                "EFFECTIVE DATE": {"source": "effective_date", "required": True, "max_length": 10, "format": "MM/DD/YYYY"},
                "TERMINATION DATE": {"source": "termination_date", "required": False, "max_length": 10, "format": "MM/DD/YYYY"},
                "BIRTHDATE": {"source": "birthdate", "required": True, "max_length": 10, "format": "MM/DD/YYYY"},
                "CLIENT CODE": {"source": "client_code", "required": True, "max_length": 20},
                "GROUP NUMBER": {"source": "group_number", "required": True, "max_length": 20},
                "SUB-GROUP NUMBER": {"source": "sub_group_number", "required": False, "max_length": 20},
                "PLAN CODE": {"source": "plan_code", "required": False, "max_length": 20}
            },
            "transformations": {
                "date_fields": ["EFFECTIVE DATE", "TERMINATION DATE", "BIRTHDATE"],
                "phone_fields": ["PHONE NUMBER", "FAX NUMBER"]
            },
            "validation_rules": {
                "length_validations": {
                    "MEMBER ID": {"max_length": 20},
                    "MEMBER TYPE": {"exact_length": 1},
                    "STATE": {"exact_length": 2},
                    "ZIP CODE": {"exact_length": 5},
                    "GENDER": {"exact_length": 1}
                }
            },
            "file_config": {
                "production_pattern": "QXA_Eligibility_{timestamp}.txt",
                "test_pattern": "QXA_Eligibility_TEST_{timestamp}.txt"
            }
        }
        
        # Create temporary directory for tests
        self.test_dir = tempfile.mkdtemp()
        
        # Sample member data
        self.sample_member_data = [
            {
                "member_id": "65000001",
                "member_type": "P",
                "primary_member_id": None,
                "first_name": "John",
                "last_name": "Smith",
                "address_line_1": "123 Main Street",
                "address_line_2": "",
                "city": "Nashville",
                "state": "TN",
                "zip_code": "70105",
                "phone_number": "6154441212",
                "fax_number": "",
                "email_address": "john.smith@gmail.com",
                "gender": "M",
                "effective_date": "2011-04-01",
                "termination_date": None,
                "birthdate": "1972-07-05",
                "client_code": "IHS",
                "group_number": "GC100",
                "sub_group_number": "200",
                "plan_code": "Gold"
            }
        ]

    def tearDown(self):
        """Clean up test fixtures"""
        # Remove temporary directory
        shutil.rmtree(self.test_dir, ignore_errors=True)

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_init_success(self, mock_file, mock_getenv):
        """Test successful initialization"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'COREAPI_BASE_URL': 'http://localhost:3000',
            'ENV_S3_BUCKET': 'test-bucket'
        }.get(key, default)
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            service = AMPSEligibilityService()
            self.assertIsNotNone(service)
            self.assertEqual(service.api_env, 'production')

    @patch('builtins.open', side_effect=FileNotFoundError)
    def test_init_config_file_not_found(self, mock_file):
        """Test initialization with missing config file"""
        with self.assertRaises(FileNotFoundError):
            AMPSEligibilityService()

    @patch('builtins.open', new_callable=mock_open)
    def test_init_invalid_json_config(self, mock_file):
        """Test initialization with invalid JSON config"""
        mock_file.return_value.read.return_value = "invalid json"
        with self.assertRaises(json.JSONDecodeError):
            AMPSEligibilityService()

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_fetch_member_data_success(self, mock_file, mock_getenv):
        """Test successful member data fetch"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient') as mock_rest_client, \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            # Mock API responses
            mock_rest_client.return_value.fetch_data.side_effect = [
                {
                    'data': self.sample_member_data,
                    'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 1}
                }
            ]
            
            service = AMPSEligibilityService()
            result = service.fetch_member_data()
            
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]['member_id'], '65000001')

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_fetch_member_data_with_date_filters(self, mock_file, mock_getenv):
        """Test member data fetch with date filters"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient') as mock_rest_client, \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            mock_rest_client.return_value.fetch_data.return_value = {
                'data': [],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 0}
            }
            
            service = AMPSEligibilityService()
            params = {
                'effective_date_from': '2024-01-01',
                'effective_date_to': '2024-12-31',
                'term_date_from': '2024-06-01',
                'limit': 500
            }
            
            result = service.fetch_member_data(params)
            self.assertEqual(len(result), 0)

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_fetch_member_data_invalid_date_format(self, mock_file, mock_getenv):
        """Test member data fetch with invalid date format"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient') as mock_rest_client, \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            mock_rest_client.return_value.fetch_data.return_value = {
                'data': [],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 0}
            }
            
            service = AMPSEligibilityService()
            params = {'effective_date_from': 'invalid-date'}
            
            result = service.fetch_member_data(params)
            self.assertEqual(len(result), 0)

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_transform_date_field(self, mock_file, mock_getenv):
        """Test date field transformation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Test various date formats
            self.assertEqual(service._transform_date_field("2011-04-01"), "04/01/2011")
            self.assertEqual(service._transform_date_field("04/01/2011"), "04/01/2011")
            self.assertEqual(service._transform_date_field("2011-04-01 10:30:00"), "04/01/2011")
            self.assertEqual(service._transform_date_field("20110401"), "04/01/2011")
            self.assertEqual(service._transform_date_field(""), "")
            self.assertEqual(service._transform_date_field(None), "")
            
            # Test invalid date
            self.assertEqual(service._transform_date_field("invalid-date"), "")

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_transform_phone_field(self, mock_file, mock_getenv):
        """Test phone field transformation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Test various phone formats
            self.assertEqual(service._transform_phone_field("615-444-1212"), "6154441212")
            self.assertEqual(service._transform_phone_field("(615) 444-1212"), "6154441212")
            self.assertEqual(service._transform_phone_field("6154441212"), "6154441212")
            self.assertEqual(service._transform_phone_field("615.444.1212"), "6154441212")
            self.assertEqual(service._transform_phone_field(""), "")
            self.assertEqual(service._transform_phone_field(None), "")

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_transform_gender_field(self, mock_file, mock_getenv):
        """Test gender field transformation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Test gender transformations
            self.assertEqual(service._transform_gender_field("M"), "M")
            self.assertEqual(service._transform_gender_field("MALE"), "M")
            self.assertEqual(service._transform_gender_field("F"), "F")
            self.assertEqual(service._transform_gender_field("FEMALE"), "F")
            self.assertEqual(service._transform_gender_field(""), "")
            self.assertEqual(service._transform_gender_field(None), "")
            self.assertEqual(service._transform_gender_field("X"), "")

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_transform_zip_code_field(self, mock_file, mock_getenv):
        """Test ZIP code field transformation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Test ZIP code transformations
            self.assertEqual(service._transform_zip_code_field("70105"), "70105")
            self.assertEqual(service._transform_zip_code_field("70105-1234"), "70105")
            self.assertEqual(service._transform_zip_code_field("701"), "00701")
            self.assertEqual(service._transform_zip_code_field(""), "")
            self.assertEqual(service._transform_zip_code_field(None), "")

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_validate_field_length(self, mock_file, mock_getenv):
        """Test field length validation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Test field length validation
            self.assertTrue(service._validate_field_length("MEMBER ID", "12345"))
            self.assertTrue(service._validate_field_length("STATE", "TN"))
            self.assertFalse(service._validate_field_length("STATE", "TEN"))
            self.assertTrue(service._validate_field_length("UNKNOWN_FIELD", "any_value"))

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_map_member_data(self, mock_file, mock_getenv):
        """Test member data mapping"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            mapped_data = service._map_member_data(self.sample_member_data[0])
            
            self.assertEqual(mapped_data["MEMBER ID"], "65000001")
            self.assertEqual(mapped_data["MEMBER TYPE"], "P")
            self.assertEqual(mapped_data["FIRST NAME"], "John")
            self.assertEqual(mapped_data["LAST NAME"], "Smith")
            self.assertEqual(mapped_data["STATE"], "TN")
            self.assertEqual(mapped_data["ZIP CODE"], "70105")
            self.assertEqual(mapped_data["GENDER"], "M")
            self.assertEqual(mapped_data["EFFECTIVE DATE"], "04/01/2011")
            self.assertEqual(mapped_data["BIRTHDATE"], "07/05/1972")

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_validate_required_fields(self, mock_file, mock_getenv):
        """Test required field validation"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'production'
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            service = AMPSEligibilityService()
            
            # Valid data
            mapped_data = service._map_member_data(self.sample_member_data[0])
            self.assertTrue(service._validate_required_fields(mapped_data))
            
            # Missing required field
            invalid_data = mapped_data.copy()
            invalid_data["MEMBER ID"] = ""
            self.assertFalse(service._validate_required_fields(invalid_data))

    @patch('app.services.amps_eligibility_service.os.getenv')
    def test_generate_txt_file(self, mock_getenv):
        """Test TXT file generation"""
        mock_getenv.return_value = 'production'
        
        with patch('builtins.open', mock_open()) as mock_file, \
             patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            # Mock the config file read
            mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
            
            service = AMPSEligibilityService()
            
            # Create actual file for testing
            output_path = os.path.join(self.test_dir, "test_output.txt")
            
            # Reset the mock to handle actual file operations
            with patch('builtins.open', mock_open()) as mock_file_write:
                result_path = service.generate_txt_file(self.sample_member_data, output_path)
                
                # Verify the method was called and returned the expected path
                self.assertEqual(result_path, output_path)
                
                # Verify open was called with correct parameters
                mock_file_write.assert_called_with(output_path, 'w', newline='', encoding='utf-8')

    @patch('app.services.amps_eligibility_service.os.getenv')
    def test_generate_empty_file_with_headers(self, mock_getenv):
        """Test empty file generation with headers"""
        mock_getenv.return_value = 'production'
        
        with patch('builtins.open', mock_open()) as mock_file, \
             patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'):
            
            # Mock the config file read
            mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
            
            service = AMPSEligibilityService()
            
            output_path = os.path.join(self.test_dir, "test_empty.txt")
            
            # Reset the mock to handle actual file operations
            with patch('builtins.open', mock_open()) as mock_file_write:
                result_path = service._generate_empty_file_with_headers(output_path)
                
                # Verify the method was called and returned the expected path
                self.assertEqual(result_path, output_path)
                
                # Verify open was called with correct parameters
                mock_file_write.assert_called_with(output_path, 'w', newline='', encoding='utf-8')

    @patch('app.services.amps_eligibility_service.os.getenv')
    def test_upload_to_sftp_success(self, mock_getenv):
        """Test successful SFTP upload"""
        mock_getenv.return_value = 'production'
        
        with patch('builtins.open', mock_open()) as mock_file, \
             patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'), \
             patch('app.services.amps_eligibility_service.get_vendor_sftp_config') as mock_vendor_config:
            
            # Mock the config file read
            mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
            
            # Mock vendor config
            mock_vendor_config.return_value = {
                'sftp_settings': {
                    'remote_directory': '/test/',
                    'remote_directory_prod': '/prod/'
                }
            }
            
            # Mock SFTP client
            mock_sftp_client = Mock()
            mock_sftp_client.upload_file.return_value = True
            mock_sftp_client.__enter__ = Mock(return_value=mock_sftp_client)
            mock_sftp_client.__exit__ = Mock(return_value=None)
            
            service = AMPSEligibilityService()
            service.sftp_client = mock_sftp_client
            
            result = service.upload_to_sftp("/local/path/file.txt", "file.txt")
            self.assertTrue(result)

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_upload_to_s3_success(self, mock_file, mock_getenv):
        """Test successful S3 upload"""
        with patch('app.services.amps_eligibility_service.os.getenv') as mock_getenv, \
             patch('builtins.open', mock_open()) as mock_file, \
             patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'), \
             patch('app.services.amps_eligibility_service.S3Utils') as mock_s3:
            
            # Mock environment variables BEFORE creating service instance
            mock_getenv.side_effect = lambda key, default=None: {
                'API_ENV': 'production',
                'S3_BUCKET': 'test-bucket',
                'COREAPI_BASE_URL': 'http://localhost:3000'
            }.get(key, default)
            
            # Mock the config file read
            mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
            
            # Mock S3 utility
            mock_s3_instance = Mock()
            mock_s3_instance.upload_file_with_metadata.return_value = "s3://test-bucket/amps/eligibility/file.txt"
            mock_s3.return_value = mock_s3_instance
            
            # Create service AFTER mocking environment variables
            service = AMPSEligibilityService()
            result = service._upload_to_s3("/local/path/file.txt", "file.txt")
            
            self.assertTrue(result)
            mock_s3_instance.upload_file_with_metadata.assert_called_once()

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_upload_to_s3_local_environment(self, mock_file, mock_getenv):
        """Test S3 upload in local environment (should skip and return True)"""
        # Mock environment variables for local environment
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'local',
            'ENV_S3_BUCKET': None,
            'COREAPI_BASE_URL': 'http://localhost:3000'
        }.get(key, default)
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'), \
             patch('app.services.amps_eligibility_service.S3Utils') as mock_s3:
            
            # Mock the config file read
            mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
            
            # Mock S3 utility
            mock_s3_instance = Mock()
            mock_s3.return_value = mock_s3_instance
            
            service = AMPSEligibilityService()
            result = service._upload_to_s3("/local/path/file.txt", "file.txt")
            
            # Should return True for local environment (expected behavior)
            self.assertTrue(result)
            # S3 upload should not be called in local environment
            mock_s3_instance.upload_file_with_metadata.assert_not_called()

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_upload_to_s3_no_bucket_configured(self, mock_file, mock_getenv):
        """Test S3 upload with no bucket configured"""
        # Mock environment variables for production without S3 bucket
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'ENV_S3_BUCKET': None,  # No S3 bucket configured
            'COREAPI_BASE_URL': 'http://localhost:3000'
        }.get(key, default)
        
        with patch('app.services.amps_eligibility_service.RestClient'), \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'), \
             patch('app.services.amps_eligibility_service.S3Utils') as mock_s3:
            
            # Mock the config file read
            mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
            
            # Mock S3 utility
            mock_s3_instance = Mock()
            mock_s3.return_value = mock_s3_instance
            
            service = AMPSEligibilityService()
            result = service._upload_to_s3("/local/path/file.txt", "file.txt")
            
            # Should return False when no bucket is configured in non-local environment
            self.assertFalse(result)
            # S3 upload should not be called when no bucket is configured
            mock_s3_instance.upload_file_with_metadata.assert_not_called()

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_process_eligibility_file_local_env(self, mock_file, mock_getenv):
        """Test process eligibility file in local environment"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'local'
        
        with patch('app.services.amps_eligibility_service.RestClient') as mock_rest_client, \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'), \
             patch('app.services.amps_eligibility_service.Path') as mock_path:
            
            # Mock API response
            mock_rest_client.return_value.fetch_data.return_value = {
                'data': self.sample_member_data,
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 1}
            }
            
            # Mock Path operations
            mock_path.return_value.mkdir.return_value = None
            
            service = AMPSEligibilityService()
            
            with patch.object(service, 'generate_txt_file') as mock_generate:
                mock_generate.return_value = f"{self.test_dir}/test_file.txt"
                
                result = service.process_eligibility_file(output_dir=self.test_dir)
                self.assertTrue(result)

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_process_eligibility_file_no_data(self, mock_file, mock_getenv):
        """Test process eligibility file with no data"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'local'
        
        with patch('app.services.amps_eligibility_service.RestClient') as mock_rest_client, \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'), \
             patch('app.services.amps_eligibility_service.Path') as mock_path:
            
            # Mock API response with no data
            mock_rest_client.return_value.fetch_data.return_value = {
                'data': [],
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 0}
            }
            
            mock_path.return_value.mkdir.return_value = None
            
            service = AMPSEligibilityService()
            
            with patch.object(service, '_generate_empty_file_with_headers') as mock_generate_empty:
                mock_generate_empty.return_value = f"{self.test_dir}/empty_file.txt"
                
                result = service.process_eligibility_file(output_dir=self.test_dir)
                self.assertTrue(result)
                mock_generate_empty.assert_called_once()

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_process_eligibility_file_production_env(self, mock_file, mock_getenv):
        """Test process eligibility file in production environment"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.side_effect = lambda key, default=None: {
            'API_ENV': 'production',
            'ENV_S3_BUCKET': 'test-bucket'
        }.get(key, default)
        
        with patch('app.services.amps_eligibility_service.RestClient') as mock_rest_client, \
             patch('app.services.amps_eligibility_service.SecretsManagerUtils'), \
             patch('app.services.amps_eligibility_service.Path') as mock_path:
            
            # Mock API response
            mock_rest_client.return_value.fetch_data.return_value = {
                'data': self.sample_member_data,
                'pagination': {'pages': 1, 'page': 1, 'limit': 1000, 'total': 1}
            }
            
            mock_path.return_value.mkdir.return_value = None
            mock_path.return_value.unlink.return_value = None
            
            service = AMPSEligibilityService()
            
            with patch.object(service, 'generate_txt_file') as mock_generate, \
                 patch.object(service, '_upload_to_s3') as mock_s3_upload, \
                 patch.object(service, 'upload_to_sftp') as mock_sftp_upload:
                
                mock_generate.return_value = f"{self.test_dir}/test_file.txt"
                mock_s3_upload.return_value = True
                mock_sftp_upload.return_value = True
                
                result = service.process_eligibility_file(output_dir=self.test_dir)
                self.assertTrue(result)
                mock_s3_upload.assert_called_once()
                mock_sftp_upload.assert_called_once()

    @patch('app.services.amps_eligibility_service.os.getenv')
    @patch('builtins.open', new_callable=mock_open)
    def test_run_amps_eligibility_job(self, mock_file, mock_getenv):
        """Test the run_amps_eligibility_job function"""
        mock_file.return_value.read.return_value = json.dumps(self.mock_layout_config)
        mock_getenv.return_value = 'local'
        
        from app.services.amps_eligibility_service import run_amps_eligibility_job
        
        with patch('app.services.amps_eligibility_service.AMPSEligibilityService') as mock_service_class:
            mock_service = Mock()
            mock_service.process_eligibility_file.return_value = True
            mock_service_class.return_value = mock_service
            
            result = run_amps_eligibility_job()
            self.assertTrue(result)


if __name__ == '__main__':
    unittest.main()
