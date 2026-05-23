import unittest
import tempfile
import os
import json
import shutil
from datetime import datetime, date
from pathlib import Path
from unittest.mock import patch, MagicMock, mock_open
import sys

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.utils.nations_benefit_eligibility_generator import NationsBenefitEligibilityGenerator
from app.utils.nations_benefit_transformer import NationsBenefitTransformer
from app.services.nations_benefit_eligibility_service import NationsBenefitEligibilityService
from app.nations_benefit_constants import *

class TestNationsBenefitTransformer(unittest.TestCase):
    """Comprehensive test cases for Nations Benefit transformer"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.mock_config = {
            "field_mappings": {
                "MemberID": {"source": "member_id", "required": True},
                "SubscriberID": {"source": "subscriber_id", "required": True},
                "FirstName": {"source": "first_name", "required": True},
                "LastName": {"source": "last_name", "required": True},
                "MiddleInitial": {"source": "middle_name", "required": False},
                "Gender": {"source": "gender", "required": False},
                "Birthdate": {"source": "date_of_birth", "required": True, "format": "YYYYMMDD"},
                "PhoneNbr": {"source": "phone", "required": True, "format": "10_digits"},
                "MemberLanguage": {"source": "language", "default": "English"},
                "SSBCI_IND": {"source": "ssbci_indicator"},
                "IsResidentialForeign": {"source": "is_foreign", "default": "N"},
                "PCP_NPI": {"source": "pcp_npi"},
                "ResidentialAddress1": {"source": "address1"},
                "ResidentialCity": {"source": "city"},
                "ResidentialState": {"source": "state"},
                "ResidentialZipcode": {"source": "zipcode"}
            }
        }
        
        # Mock the config file loading
        with patch('builtins.open', mock_open(read_data=json.dumps(self.mock_config))):
            self.transformer = NationsBenefitTransformer()
        
        self.sample_member = {
            'member_id': '12345678901',
            'first_name': 'John',
            'last_name': 'Doe',
            'gender': 'M',
            'date_of_birth': '1955-03-15',
            'phone': '601-555-1234',
            'address1': '123 Main Street',
            'city': 'Jackson',
            'state': 'MS',
            'zipcode': '39201'
        }
    
    def test_transformer_initialization_success(self):
        """Test successful transformer initialization"""
        self.assertIsInstance(self.transformer.field_mappings, dict)
        self.assertGreater(len(self.transformer.field_mappings), 0)
    
    def test_transformer_initialization_file_not_found(self):
        """Test transformer initialization with missing config file"""
        with patch('builtins.open', side_effect=FileNotFoundError):
            transformer = NationsBenefitTransformer()
            self.assertEqual(len(transformer.field_mappings), 0)
    
    def test_transformer_initialization_invalid_json(self):
        """Test transformer initialization with invalid JSON"""
        with patch('builtins.open', mock_open(read_data="invalid json")):
            transformer = NationsBenefitTransformer()
            self.assertEqual(len(transformer.field_mappings), 0)
    
    def test_basic_field_transformation(self):
        """Test basic field transformation"""
        result = self.transformer.transform(self.sample_member)
        
        self.assertEqual(result['MemberID'], '12345678901')
        self.assertEqual(result['FirstName'], 'JOHN')
        self.assertEqual(result['LastName'], 'DOE')
        self.assertEqual(result['Gender'], 'M')
    
    def test_date_formatting_yyyymmdd_existing(self):
        """Test date formatting when already in YYYYMMDD format"""
        member = self.sample_member.copy()
        member['Birthdate'] = '19550315'
        result = self.transformer.transform(member)
        self.assertEqual(result['Birthdate'], '19550315')
    
    def test_date_formatting_various_formats(self):
        """Test date formatting with various input formats"""
        test_cases = [
            ('1955-03-15', '19550315'),
            ('1955/03/15', '19550315'),
            ('03/15/1955', '19550315'),  # This was failing - MM/DD/YYYY format
            ('03-15-1955', '19550315'),
            ('19550315', '19550315')
        ]
        
        for input_date, expected in test_cases:
            member = self.sample_member.copy()
            member['Birthdate'] = input_date
            result = self.transformer.transform(member)
            # Updated assertion message to help debug
            self.assertEqual(result['Birthdate'], expected, 
                           f"Failed for input: {input_date}, got: {result.get('Birthdate', 'NOT_FOUND')}")

    def test_middle_initial_extraction(self):
        """Test middle initial extraction"""
        member = self.sample_member.copy()
        member['middle_name'] = 'William'
        result = self.transformer.transform(member)
        # MiddleInitial should be present in result
        self.assertIn('MiddleInitial', result)
        self.assertEqual(result['MiddleInitial'], 'W')

    def test_npi_formatting(self):
        """Test NPI formatting"""
        test_cases = [
            ('1234567890', '1234567890'),
            ('123-456-7890', '1234567890'),
            ('123456789', ''),  # Too short
            ('12345678901', ''),  # Too long
            ('', ''),
            ('abc123def456ghi', '')  # Non-digits removed, but invalid length
        ]
        
        for input_npi, expected in test_cases:
            member = self.sample_member.copy()
            member['pcp_npi'] = input_npi
            result = self.transformer.transform(member)
            self.assertEqual(result['PCP_NPI'], expected, f"Failed for input: {input_npi}")

    def test_subscriber_id_generation(self):
        """Test subscriber ID generation from member ID"""
        member = self.sample_member.copy()
        member['member_id'] = '12345678901'
        # Don't provide subscriber_id to test generation
        if 'subscriber_id' in member:
            del member['subscriber_id']
        result = self.transformer.transform(member)
        # SubscriberID should be present in result
        self.assertIn('SubscriberID', result)
        self.assertEqual(result['SubscriberID'], '123456789')  # Removed '01' suffix
    
    def test_language_default(self):
        """Test language default value"""
        member = self.sample_member.copy()
        # No language provided
        result = self.transformer.transform(member)
        self.assertEqual(result['MemberLanguage'], 'English')
    
    def test_medicare_id_generation(self):
        """Test Medicare ID generation when requested"""
        member = self.sample_member.copy()
        member['generate_medicare_id'] = True
        result = self.transformer._get_medicare_id(member)
        self.assertEqual(len(result), MEDICARE_ID_LENGTH)
        self.assertTrue(all(c in MEDICARE_ID_CHARS for c in result))


class TestNationsBenefitGenerator(unittest.TestCase):
    """Comprehensive test cases for Nations Benefit generator"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.mock_layout = {
            "fileNameTemplate": "H729_ELF2_NPP_WLY_{environment}_{date}",
            "delimiter": "|",
            "hasHeader": True,
            "hasTrailer": True,
            "fields": [
                {"fieldName": "MemberID", "fieldType": "Alpha", "maxLength": 20, "required": True},
                {"fieldName": "FirstName", "fieldType": "Alpha", "maxLength": 50, "required": True},
                {"fieldName": "LastName", "fieldType": "Alpha", "maxLength": 50, "required": True},
                {"fieldName": "PhoneNbr", "fieldType": "Numeric", "maxLength": 10, "required": True}
            ],
            "trailerRecord": {
                "fields": [
                    {"fieldName": "RecordType", "value": "TRL"},
                    {"fieldName": "RecordCount"}
                ]
            }
        }
        
        self.sample_data = [{
            'member_id': '123456789',
            'first_name': 'John',
            'last_name': 'Doe',
            'phone': '6015551234'
        }]
        
        # Mock transformer
        self.mock_transformer = MagicMock()
        self.mock_transformer.transform.return_value = {
            'MemberID': '123456789',
            'FirstName': 'JOHN',
            'LastName': 'DOE',
            'PhoneNbr': '6015551234'
        }
    
    @patch('builtins.open', mock_open())
    def test_generator_initialization(self):
        """Test generator initialization"""
        with patch('json.load', return_value=self.mock_layout):
            generator = NationsBenefitEligibilityGenerator()
            self.assertIsNotNone(generator.layout)
    
    def test_filename_generation(self):
        """Test filename generation"""
        with patch('builtins.open', mock_open()):
            with patch('json.load', return_value=self.mock_layout):
                generator = NationsBenefitEligibilityGenerator()
                
                filename = generator.generate_filename("TEST", "20250120")
                self.assertEqual(filename, "H729_ELF2_NPP_WLY_TEST_20250120.txt")
    
    @patch('os.makedirs')
    @patch('os.path.getsize', return_value=1000)
    @patch('app.utils.file_utils.ensure_directory_exists')
    def test_successful_file_generation(self, mock_ensure_dir, mock_getsize, mock_makedirs):
        """Test successful file generation"""
        with patch('builtins.open', mock_open()) as mock_file:
            with patch('json.load', return_value=self.mock_layout):
                with patch.object(NationsBenefitTransformer, '__init__', return_value=None):
                    generator = NationsBenefitEligibilityGenerator()
                    generator.transformer = self.mock_transformer
                    
                    with tempfile.TemporaryDirectory() as temp_dir:
                        output_file = os.path.join(temp_dir, "test_output.txt")
                        result = generator.generate_file(
                            member_data=self.sample_data,
                            output_path=output_file,
                            environment="TEST"
                        )
                        
                        self.assertTrue(result['success'])
                        self.assertEqual(result['records_processed'], 1)
                        self.assertEqual(result['records_written'], 1)
                        self.assertIn('file_path', result)

    def test_validation_error_handling(self):
        """Test validation error handling"""
        # Mock transformer that returns invalid data
        mock_transformer = MagicMock()
        mock_transformer.transform.return_value = {
            'MemberID': '',  # Missing required field
            'FirstName': 'JOHN',
            'LastName': 'DOE',
            'PhoneNbr': '6015551234'
        }
        
        with patch('builtins.open', mock_open()):
            with patch('json.load', return_value=self.mock_layout):
                with patch('app.utils.file_utils.ensure_directory_exists'):
                    with patch.object(NationsBenefitTransformer, '__init__', return_value=None):
                        generator = NationsBenefitEligibilityGenerator()
                        generator.transformer = mock_transformer
                        
                        with tempfile.TemporaryDirectory() as temp_dir:
                            output_file = os.path.join(temp_dir, "test_output.txt")
                            result = generator.generate_file(
                                member_data=self.sample_data,
                                output_path=output_file,
                                environment="TEST"
                            )
                            
                            # Should succeed but have validation errors
                            self.assertFalse(result['success'])
                            self.assertIn('error', result)

    def test_temp_directory_cleanup(self):
        """Test temp directory cleanup functionality"""
        with patch('builtins.open', mock_open()):
            with patch('json.load', return_value=self.mock_layout):
                with patch.object(NationsBenefitTransformer, '__init__', return_value=None):
                    generator = NationsBenefitEligibilityGenerator()
                    
                    with tempfile.TemporaryDirectory() as temp_dir:
                        temp_subdir = os.path.join(temp_dir, 'temp_nations_benefit')
                        os.makedirs(temp_subdir, exist_ok=True)
                        
                        # Create some test files
                        test_file = os.path.join(temp_subdir, 'test.txt')
                        with open(test_file, 'w') as f:
                            f.write('test')
                        
                        generator._clear_temp_directory(temp_subdir)
                        self.assertFalse(os.path.exists(test_file))
    
    def test_header_generation(self):
        """Test header generation"""
        with patch('builtins.open', mock_open()):
            with patch('json.load', return_value=self.mock_layout):
                generator = NationsBenefitEligibilityGenerator()
                header = generator._generate_header()
                
                expected = "MemberID|FirstName|LastName|PhoneNbr"
                self.assertEqual(header, expected)
    
    def test_trailer_generation(self):
        """Test trailer generation"""
        with patch('builtins.open', mock_open()):
            with patch('json.load', return_value=self.mock_layout):
                generator = NationsBenefitEligibilityGenerator()
                trailer = generator._generate_trailer(2)  # 2 data records
                
                expected = "TRL|4"  # Header + 2 data + trailer = 4 total
                self.assertEqual(trailer, expected)


class TestNationsBenefitService(unittest.TestCase):
    """Comprehensive test cases for Nations Benefit service"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.mock_api_response = {
            'data': [
                {
                    'member_id': '123456789',
                    'first_name': 'John',
                    'last_name': 'Doe'
                }
            ],
            'pagination': {
                'page': 1,
                'pages': 1,
                'total': 1
            }
        }
    
    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_service_initialization(self):
        """Test service initialization"""
        with patch.object(NationsBenefitEligibilityGenerator, '__init__', return_value=None):
            service = NationsBenefitEligibilityService()
            self.assertIsNotNone(service.generator)
            self.assertIsNone(service.s3_utils)
    
    def test_fetch_member_data_success(self):
        """Test successful member data fetching"""
        mock_api_client = MagicMock()
        mock_api_client.fetch_data.return_value = self.mock_api_response
        
        with patch.object(NationsBenefitEligibilityGenerator, '__init__', return_value=None):
            service = NationsBenefitEligibilityService()
            service.api_client = mock_api_client
            
            members = service.fetch_member_data('TEST_GROUP')
            
            self.assertEqual(len(members), 1)
            self.assertEqual(members[0]['member_id'], '123456789')
    
    def test_fetch_member_data_pagination(self):
        """Test member data fetching with pagination"""
        # Mock responses for multiple pages
        page1_response = {
            'data': [{'member_id': '123456789'}],
            'pagination': {'page': 1, 'pages': 2, 'total': 2}
        }
        page2_response = {
            'data': [{'member_id': '987654321'}],
            'pagination': {'page': 2, 'pages': 2, 'total': 2}
        }
        
        mock_api_client = MagicMock()
        mock_api_client.fetch_data.side_effect = [page1_response, page2_response]
        
        with patch.object(NationsBenefitEligibilityGenerator, '__init__', return_value=None):
            service = NationsBenefitEligibilityService()
            service.api_client = mock_api_client
            
            members = service.fetch_member_data('TEST_GROUP')
            
            self.assertEqual(len(members), 2)
            self.assertEqual(mock_api_client.fetch_data.call_count, 2)
    
    def test_fetch_member_data_no_response(self):
        """Test member data fetching with no API response"""
        mock_api_client = MagicMock()
        mock_api_client.fetch_data.return_value = None
        
        with patch.object(NationsBenefitEligibilityGenerator, '__init__', return_value=None):
            service = NationsBenefitEligibilityService()
            service.api_client = mock_api_client
            
            members = service.fetch_member_data('TEST_GROUP')
            self.assertEqual(len(members), 0)
    
    def test_process_eligibility_file_success(self):
        """Test successful eligibility file processing"""
        mock_generator = MagicMock()
        mock_generator.generate_file.return_value = {
            'success': True,
            'file_path': '/tmp/test.txt',  # Fix: Use 'output_path' instead of 'file_path'
            'records_processed': 1,
            'records_written': 1,
            'validation_errors': []
        }
        
        mock_api_client = MagicMock()
        mock_api_client.fetch_data.return_value = self.mock_api_response
        
        with patch.dict('os.environ', {'API_ENV': 'local'}):
            service = NationsBenefitEligibilityService()
            service.generator = mock_generator
            service.api_client = mock_api_client
            
            result = service.process_eligibility_file('TEST_GROUP')
            self.assertTrue(result)
    
    def test_generate_sample_data(self):
        """Test sample data generation"""
        with patch.object(NationsBenefitEligibilityGenerator, '__init__', return_value=None):
            service = NationsBenefitEligibilityService()
            sample_data = service._generate_sample_data(5)
            
            self.assertEqual(len(sample_data), 5)
            self.assertIn('member_id', sample_data[0])
            self.assertIn('first_name', sample_data[0])
    
    @patch('os.remove')
    def test_upload_to_cloud_services(self, mock_remove):
        """Test cloud services upload"""
        mock_s3_utils = MagicMock()
        mock_s3_utils.upload_file.return_value = True
        
        with patch.dict('os.environ', {'API_ENV': 'production', 'S3_BUCKET': 'test-bucket'}):
            service = NationsBenefitEligibilityService()
            service.s3_utils = mock_s3_utils
            
            result = service._upload_to_cloud_services('/tmp/test.txt')
            self.assertTrue(result)


class TestConstants(unittest.TestCase):
    """Test constants are properly defined"""
    
    def test_constants_existence(self):
        """Test that all required constants exist"""
        constants_to_check = [
            'DEFAULT_CONTRACT_NUMBER', 'DEFAULT_PBP_ID', 'FILE_NAME_TEMPLATE',
            'PHONE_LENGTH', 'NPI_LENGTH', 'GENDER_MALE', 'GENDER_FEMALE',
            'BOOLEAN_YES', 'BOOLEAN_NO', 'TRAILER_RECORD_TYPE'
        ]
        
        for constant in constants_to_check:
            self.assertTrue(hasattr(sys.modules['app.nations_benefit_constants'], constant))
    
    def test_constant_values(self):
        """Test specific constant values"""
        self.assertEqual(DEFAULT_CONTRACT_NUMBER, "H8879001")
        self.assertEqual(PHONE_LENGTH, 10)
        self.assertEqual(NPI_LENGTH, 10)
        self.assertEqual(GENDER_MALE, "M")
        self.assertEqual(BOOLEAN_YES, "Y")


if __name__ == '__main__':
    # Create test suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    
    # Add all test classes
    suite.addTests(loader.loadTestsFromTestCase(TestNationsBenefitTransformer))
    suite.addTests(loader.loadTestsFromTestCase(TestNationsBenefitGenerator))
    suite.addTests(loader.loadTestsFromTestCase(TestNationsBenefitService))
    suite.addTests(loader.loadTestsFromTestCase(TestConstants))
    
    # Run tests with detailed output
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    # Print coverage summary
    print(f"\nTests run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")
