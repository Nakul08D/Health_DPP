import unittest
import tempfile
import os
from datetime import datetime
from pathlib import Path
from unittest.mock import patch, MagicMock, mock_open
import sys

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.utils.nations_benefit_eligibility_generator import NationsBenefitEligibilityGenerator
from app.utils.nations_benefit_transformer import NationsBenefitTransformer
from app.services.nations_benefit_eligibility_service import NationsBenefitEligibilityService

class TestNationsBenefitEligibility(unittest.TestCase):
    """Test cases for Nations Benefit eligibility system"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.generator = NationsBenefitEligibilityGenerator()
        self.transformer = NationsBenefitTransformer()
        
        # Sample member data
        self.sample_member = {
            'id': '123456789',
            'first_name': 'John',
            'last_name': 'Doe',
            'date_of_birth': '1955-03-15',
            'gender': 'M',
            'phone': '6015551234',
            'address1': '123 Main Street',
            'city': 'Jackson',
            'state': 'MS',
            'zipcode': '39201',
            'effective_date': '2025-01-01',
            'contract_number': 'H8879001',
            'pbp_id': '001',
            'plan_name': 'Healthy MS 001'
        }
    
    def test_transformer_basic_fields(self):
        """Test basic field transformation"""
        result = self.transformer.transform(self.sample_member)
        
        # Test required fields
        self.assertEqual(result['MemberID'], '123456789')
        self.assertEqual(result['FirstName'], 'JOHN')
        self.assertEqual(result['LastName'], 'DOE')
        self.assertEqual(result['Gender'], 'M')
        self.assertEqual(result['Birthdate'], '19550315')
        self.assertEqual(result['PhoneNbr'], '6015551234')
        self.assertEqual(result['ContractNbr'], 'H8879001')
    
    def test_transformer_address_formatting(self):
        """Test address field formatting"""
        result = self.transformer.transform(self.sample_member)
        
        self.assertEqual(result['ResidentialAddress1'], '123 MAIN STREET')
        self.assertEqual(result['ResidentialCity'], 'JACKSON')
        self.assertEqual(result['ResidentialState'], 'MS')
        self.assertEqual(result['ResidentialZipcode'], '39201')
        self.assertEqual(result['IsResidentialForeign'], 'N')
    
    def test_transformer_date_formatting(self):
        """Test date field formatting"""
        result = self.transformer.transform(self.sample_member)
        
        self.assertEqual(result['Birthdate'], '19550315')
        self.assertEqual(result['EffectiveDate'], '20250101')
    
    def test_transformer_phone_formatting(self):
        """Test phone number formatting"""
        test_cases = [
            ('601-555-1234', '6015551234'),
            ('(601) 555-1234', '6015551234'),
            ('1-601-555-1234', '6015551234'),
            ('601.555.1234', '6015551234'),
            ('601 555 1234', '6015551234'),
            ('6015551234', '6015551234'),
        ]
        
        for input_phone, expected in test_cases:
            member_data = self.sample_member.copy()
            member_data['phone'] = input_phone
            result = self.transformer.transform(member_data)
            self.assertEqual(result['PhoneNbr'], expected, f"Failed for input: {input_phone}")
    
    def test_generator_filename_generation(self):
        """Test filename generation"""
        # Test PROD environment
        filename = self.generator.generate_filename("PROD", "20250120")
        self.assertEqual(filename, "H729_ELF2_NPP_WLY_PROD_20250120.txt")
        
        # Test TEST environment
        filename = self.generator.generate_filename("TEST", "20250120")
        self.assertEqual(filename, "H729_ELF2_NPP_WLY_TEST_20250120.txt")
    
    def test_generator_file_creation(self):
        """Test file generation"""
        with tempfile.TemporaryDirectory() as temp_dir:
            # Generate file
            result = self.generator.generate_file(
                member_data=[self.sample_member],
                output_path=temp_dir,
                environment="TEST"
            )
            
            # Verify result
            self.assertTrue(result['success'])
            self.assertEqual(result['records_processed'], 1)
            self.assertEqual(result['records_written'], 1)
            self.assertTrue(os.path.exists(result['file_path']))
            
            # Verify file content
            with open(result['file_path'], 'r') as f:
                content = f.read()
                self.assertIn('MemberID', content)  # Header
                self.assertIn('123456789', content)  # Data
                self.assertIn('TRL', content)  # Trailer
    
    def test_generator_validation_errors(self):
        """Test validation error handling"""
        # Create invalid member (missing required fields)
        invalid_member = {
            'id': '123456789'
            # Missing required fields like first_name, last_name, etc.
        }
        
        with tempfile.TemporaryDirectory() as temp_dir:
            result = self.generator.generate_file(
                member_data=[invalid_member],
                output_path=temp_dir,
                environment="TEST"
            )
            
            # Should fail due to validation errors
            self.assertFalse(result['success'])
            self.assertIn('error', result)
    
    def test_service_sample_data_generation(self):
        """Test sample data generation for testing"""
        with patch.dict('os.environ', {'API_ENV': 'local'}):
            service = NationsBenefitEligibilityService()
            success = service.generate_test_file(sample_size=5)
            # This test assumes the service can generate sample data
            # In a real scenario, you might want to mock external dependencies
    
    def test_field_length_validation(self):
        """Test field length validation"""
        # Create member with field exceeding max length
        long_member = self.sample_member.copy()
        long_member['first_name'] = 'A' * 100  # Exceeds 50 character limit
        
        with tempfile.TemporaryDirectory() as temp_dir:
            result = self.generator.generate_file(
                member_data=[long_member],
                output_path=temp_dir,
                environment="TEST"
            )
            
            # Should succeed but have validation errors or truncation warnings
            if result['success']:
                # File was created successfully (field was truncated)
                self.assertTrue(result['success'])
                self.assertIn('file_path', result)
                
                # Check that field was truncated in the file
                with open(result['file_path'], 'r') as f:
                    content = f.read()
                    lines = content.split('\n')
                    if len(lines) > 1:  # Has header and data
                        data_line = lines[1]  # Skip header
                        fields = data_line.split('|')
                        # FirstName field should be truncated to max length
                        if len(fields) > 6:  # Ensure we have enough fields
                            first_name_field = fields[6]  # Adjust index based on actual layout
                            self.assertLessEqual(len(first_name_field), 50)
            else:
                # File generation failed due to validation errors
                self.assertFalse(result['success'])
                self.assertIn('error', result)
                # Should have validation errors about field length
                validation_errors = result.get('validation_errors', [])
                self.assertTrue(any('length' in str(error).lower() for error in validation_errors))
    
    def test_trailer_record_count(self):
        """Test trailer record count calculation"""
        with tempfile.TemporaryDirectory() as temp_dir:
            result = self.generator.generate_file(
                member_data=[self.sample_member, self.sample_member],
                output_path=temp_dir,
                environment="TEST"
            )
            
            self.assertTrue(result['success'])
            
            # Check trailer record count
            with open(result['file_path'], 'r') as f:
                lines = f.readlines()
                trailer_line = lines[-1].strip()
                fields = trailer_line.split('|')
                
                # Should be TRL|4 (header + 2 data records + trailer = 4 total)
                self.assertEqual(fields[0], 'TRL')
                self.assertEqual(fields[1], '4')

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_service_initialization_local_env(self):
        """Test service initialization in local environment"""
        service = NationsBenefitEligibilityService()
        self.assertIsNone(service.s3_utils)
        self.assertEqual(service.api_env, 'local')

    @patch.dict('os.environ', {'API_ENV': 'production', 'ENV_S3_BUCKET': 'test-bucket'})
    @patch('app.services.nations_benefit_eligibility_service.S3Utils')
    def test_service_initialization_production_env(self, mock_s3):
        """Test service initialization in production environment"""
        service = NationsBenefitEligibilityService()
        self.assertIsNotNone(service.s3_utils)
        mock_s3.assert_called_once()

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_service_initialization_generator_failure(self):
        """Test service initialization when generator fails"""
        with patch('app.services.nations_benefit_eligibility_service.NationsBenefitEligibilityGenerator', 
                  side_effect=Exception("Generator init failed")):
            with self.assertRaises(Exception):
                NationsBenefitEligibilityService()

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_fetch_member_data_no_response(self):
        """Test fetch_member_data when API returns None"""
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        service.api_client.fetch_data.return_value = None
        
        result = service.fetch_member_data('TEST_GROUP')
        self.assertEqual(result, [])

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_fetch_member_data_empty_response(self):
        """Test fetch_member_data when API returns empty data"""
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        service.api_client.fetch_data.return_value = {
            'data': [],
            'pagination': {'page': 1, 'pages': 1, 'total': 0}
        }
        
        result = service.fetch_member_data('TEST_GROUP')
        self.assertEqual(result, [])

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_fetch_member_data_with_api_params(self):
        """Test fetch_member_data with additional API parameters"""
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        service.api_client.fetch_data.return_value = {
            'data': [self.sample_member],
            'pagination': {'page': 1, 'pages': 1, 'total': 1}
        }
        
        api_params = {'filter_active': True}
        result = service.fetch_member_data('TEST_GROUP', api_params)
        
        # Verify API was called with merged parameters
        expected_params = {
            'group_id': 'TEST_GROUP',
            'limit': 100,
            'page': 1,
            'filter_active': True
        }
        service.api_client.fetch_data.assert_called_with('eligibility/nations-benefit', expected_params)
        self.assertEqual(len(result), 1)

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_fetch_member_data_pagination(self):
        """Test fetch_member_data with multiple pages"""
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        
        # Mock responses for multiple pages
        responses = [
            {'data': [{'id': '1'}], 'pagination': {'page': 1, 'pages': 2, 'total': 2}},
            {'data': [{'id': '2'}], 'pagination': {'page': 2, 'pages': 2, 'total': 2}}
        ]
        service.api_client.fetch_data.side_effect = responses
        
        result = service.fetch_member_data('TEST_GROUP')
        self.assertEqual(len(result), 2)
        self.assertEqual(service.api_client.fetch_data.call_count, 2)

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_fetch_member_data_api_exception(self):
        """Test fetch_member_data when API throws exception"""
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        service.api_client.fetch_data.side_effect = Exception("API Error")
        
        with self.assertRaises(Exception):
            service.fetch_member_data('TEST_GROUP')

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_process_eligibility_file_no_members(self):
        """Test process_eligibility_file when no members found"""
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        service.api_client.fetch_data.return_value = {
            'data': [],
            'pagination': {'page': 1, 'pages': 1, 'total': 0}
        }
        
        result = service.process_eligibility_file('TEST_GROUP')
        self.assertFalse(result)

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_process_eligibility_file_generator_failure(self):
        """Test process_eligibility_file when generator fails"""
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        service.api_client.fetch_data.return_value = {
            'data': [self.sample_member],
            'pagination': {'page': 1, 'pages': 1, 'total': 1}
        }
        service.generator = MagicMock()
        service.generator.generate_file.return_value = {
            'success': False,
            'error': 'Generation failed'
        }
        
        result = service.process_eligibility_file('TEST_GROUP')
        self.assertFalse(result)

    @patch.dict('os.environ', {'API_ENV': 'production', 'ENV_S3_BUCKET': 'test-bucket'})
    @patch('app.services.nations_benefit_eligibility_service.S3Utils')
    @patch('os.remove')
    def test_process_eligibility_file_production_success(self, mock_remove, mock_s3_class):
        """Test process_eligibility_file in production environment with successful upload"""
        mock_s3 = MagicMock()
        mock_s3_class.return_value = mock_s3
        
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        service.api_client.fetch_data.return_value = {
            'data': [self.sample_member],
            'pagination': {'page': 1, 'pages': 1, 'total': 1}
        }
        service.generator = MagicMock()
        service.generator.generate_file.return_value = {
            'success': True,
            'file_path': '/tmp/test.txt',
            'records_processed': 1,
            'records_written': 1,
            'validation_errors': []
        }
        
        # Mock successful S3 upload
        service.s3_utils.upload_file.return_value = True
        
        result = service.process_eligibility_file('TEST_GROUP')
        self.assertTrue(result)

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_process_eligibility_file_local_success(self):
        """Test process_eligibility_file in local environment"""
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        service.api_client.fetch_data.return_value = {
            'data': [self.sample_member],
            'pagination': {'page': 1, 'pages': 1, 'total': 1}
        }
        service.generator = MagicMock()
        service.generator.generate_file.return_value = {
            'success': True,
            'file_path': '/tmp/test.txt',
            'records_processed': 1,
            'records_written': 1,
            'validation_errors': []
        }
        
        result = service.process_eligibility_file('TEST_GROUP')
        self.assertTrue(result)

    @patch.dict('os.environ', {'API_ENV': 'production', 'ENV_S3_BUCKET': 'test-bucket'})
    @patch('app.services.nations_benefit_eligibility_service.S3Utils')
    def test_process_eligibility_file_upload_failure(self, mock_s3_class):
        """Test process_eligibility_file when cloud upload fails"""
        mock_s3 = MagicMock()
        mock_s3_class.return_value = mock_s3
        
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        service.api_client.fetch_data.return_value = {
            'data': [self.sample_member],
            'pagination': {'page': 1, 'pages': 1, 'total': 1}
        }
        service.generator = MagicMock()
        service.generator.generate_file.return_value = {
            'success': True,
            'file_path': '/tmp/test.txt',
            'records_processed': 1,
            'records_written': 1,
            'validation_errors': []
        }
        
        # Mock failed S3 upload
        service.s3_utils.upload_file.return_value = False
        
        result = service.process_eligibility_file('TEST_GROUP')

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_process_eligibility_file_with_validation_errors(self):
        """Test process_eligibility_file with validation errors"""
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        service.api_client.fetch_data.return_value = {
            'data': [self.sample_member],
            'pagination': {'page': 1, 'pages': 1, 'total': 1}
        }
        service.generator = MagicMock()
        service.generator.generate_file.return_value = {
            'success': True,
            'file_path': '/tmp/test.txt',
            'records_processed': 1,
            'records_written': 1,
            'validation_errors': ['Error 1', 'Error 2'] * 6  # More than 10 errors
        }
        
        result = service.process_eligibility_file('TEST_GROUP')
        self.assertTrue(result)

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_process_eligibility_file_exception(self):
        """Test process_eligibility_file when exception occurs"""
        service = NationsBenefitEligibilityService()
        service.fetch_member_data = MagicMock(side_effect=Exception("Fetch failed"))
        
        result = service.process_eligibility_file('TEST_GROUP')
        self.assertFalse(result)

    @patch.dict('os.environ', {'API_ENV': 'production', 'ENV_S3_BUCKET': 'test-bucket'})
    @patch('app.services.nations_benefit_eligibility_service.S3Utils')
    @patch('os.remove', side_effect=Exception("Remove failed"))
    def test_process_eligibility_file_cleanup_failure(self, mock_remove, mock_s3_class):
        """Test process_eligibility_file when file cleanup fails"""
        mock_s3 = MagicMock()
        mock_s3_class.return_value = mock_s3
        
        service = NationsBenefitEligibilityService()
        service.api_client = MagicMock()
        service.api_client.fetch_data.return_value = {
            'data': [self.sample_member],
            'pagination': {'page': 1, 'pages': 1, 'total': 1}
        }
        service.generator = MagicMock()
        service.generator.generate_file.return_value = {
            'success': True,
            'file_path': '/tmp/test.txt',
            'records_processed': 1,
            'records_written': 1,
            'validation_errors': []
        }
        service.s3_utils.upload_file.return_value = True
        
        result = service.process_eligibility_file('TEST_GROUP')
        self.assertTrue(result)  # Should still succeed despite cleanup failure

    @patch.dict('os.environ', {'API_ENV': 'production', 'ENV_S3_BUCKET': ''})
    @patch('app.services.nations_benefit_eligibility_service.S3Utils')
    def test_upload_to_cloud_services_no_bucket(self, mock_s3_class):
        """Test _upload_to_cloud_services when S3 bucket is not configured"""
        service = NationsBenefitEligibilityService()
        
        result = service._upload_to_cloud_services('/tmp/test.txt')
        self.assertTrue(result)  # Should succeed but skip S3 upload

    @patch.dict('os.environ', {'API_ENV': 'production', 'ENV_S3_BUCKET': 'test-bucket'})
    @patch('app.services.nations_benefit_eligibility_service.S3Utils')
    def test_upload_to_cloud_services_success(self, mock_s3_class):
        """Test _upload_to_cloud_services when S3 upload succeeds"""
        mock_s3 = MagicMock()
        mock_s3_class.return_value = mock_s3
        mock_s3.upload_file.return_value = True
        
        service = NationsBenefitEligibilityService()
        
        result = service._upload_to_cloud_services('/tmp/test.txt')
        self.assertTrue(result)

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_generate_test_file_success(self):
        """Test generate_test_file success case"""
        service = NationsBenefitEligibilityService()
        service.generator = MagicMock()
        service.generator.generate_file.return_value = {
            'success': True,
            'file_path': '/tmp/test.txt'
        }
        
        result = service.generate_test_file(5, '/tmp')
        self.assertTrue(result)

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_generate_test_file_failure(self):
        """Test generate_test_file failure case"""
        service = NationsBenefitEligibilityService()
        service.generator = MagicMock()
        service.generator.generate_file.return_value = {
            'success': False,
            'error': 'Generation failed'
        }
        
        result = service.generate_test_file(5, '/tmp')
        self.assertFalse(result)

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_generate_test_file_exception(self):
        """Test generate_test_file when exception occurs"""
        service = NationsBenefitEligibilityService()
        service._generate_sample_data = MagicMock(side_effect=Exception("Sample data error"))
        
        result = service.generate_test_file(5, '/tmp')
        self.assertFalse(result)

    @patch.dict('os.environ', {'API_ENV': 'local'})
    def test_generate_sample_data(self):
        """Test _generate_sample_data method"""
        service = NationsBenefitEligibilityService()
        
        sample_data = service._generate_sample_data(3)
        
        self.assertEqual(len(sample_data), 3)
        for member in sample_data:
            self.assertIn('member_id', member)
            self.assertIn('first_name', member)
            self.assertIn('last_name', member)
            self.assertIn('date_of_birth', member)
            self.assertEqual(len(member['date_of_birth']), 8)  # YYYYMMDD format
            self.assertEqual(len(member['phone']), 10)  # 10 digit phone

    # Add transformer coverage tests
    def test_transformer_edge_cases(self):
        """Test transformer edge cases for better coverage"""
        # Test empty field mappings
        with patch('builtins.open', side_effect=FileNotFoundError):
            transformer = NationsBenefitTransformer()
            result = transformer.transform(self.sample_member)
            self.assertEqual(len(result), 0)

    def test_transformer_date_edge_cases(self):
        """Test date formatting edge cases"""
        transformer = self.transformer
        
        # Test date formatting with exceptions
        test_cases = [
            (None, ''),
            ('', ''),
            ('invalid-date', ''),
            ('abc-def-ghi', ''),  # Completely invalid format
            ('2025-02-30', ''),   # Invalid date that should be rejected by datetime validation
        ]
        
        for input_date, expected in test_cases:
            result = transformer._format_date(input_date)
            self.assertEqual(result, expected, f"Failed for input: {input_date}")
    
    def test_transformer_date_valid_cases(self):
        """Test valid date formatting cases"""
        transformer = self.transformer
        
        # Test valid dates that should pass validation
        test_cases = [
            ('2025-01-15', '20250115'),
            ('01/15/2025', '20250115'),
            ('2025/01/15', '20250115'),
            ('01-15-2025', '20250115'),
            ('20250115', '20250115'),  # Already in correct format
        ]
        
        for input_date, expected in test_cases:
            result = transformer._format_date(input_date)
            self.assertEqual(result, expected, f"Failed for input: {input_date}")

    def test_transformer_phone_edge_cases(self):
        """Test phone formatting edge cases"""
        transformer = self.transformer
        
        test_cases = [
            ('', ''),
            ('123', '1239999999'),  # Padded short number
            ('12345678901234', '1234567890'),  # Truncated long number
            ('abc', '9999999999'),  # Non-numeric padded
        ]
        
        for input_phone, expected in test_cases:
            result = transformer._format_phone(input_phone)
            self.assertEqual(result, expected, f"Failed for input: {input_phone}")

    def test_transformer_gender_edge_cases(self):
        """Test gender formatting edge cases"""
        transformer = self.transformer
        
        test_cases = [
            ('', ''),
            ('Male', 'M'),
            ('Female', 'F'),
            ('X', ''),  # Unknown gender
        ]
        
        for input_gender, expected in test_cases:
            result = transformer._format_gender(input_gender)
            self.assertEqual(result, expected, f"Failed for input: {input_gender}")

    def test_transformer_zipcode_edge_cases(self):
        """Test zipcode formatting edge cases"""
        transformer = self.transformer
        
        test_cases = [
            ('', ''),
            ('12345', '12345'),
            ('12345-6789', '123456789'),  # ZIP+4
            ('123456789012', '123456789'),  # Truncated to 9
            ('12a34', '1234'),  # Non-digits removed
        ]
        
        for input_zip, expected in test_cases:
            result = transformer._format_zipcode(input_zip)
            self.assertEqual(result, expected, f"Failed for input: {input_zip}")

    def test_transformer_npi_edge_cases(self):
        """Test NPI formatting edge cases"""
        transformer = self.transformer
        
        test_cases = [
            ('', ''),
            ('1234567890', '1234567890'),  # Valid 10-digit NPI
            ('123-456-7890', '1234567890'),  # With dashes
            ('123456789', ''),  # Too short
            ('12345678901', ''),  # Too long
        ]
        
        for input_npi, expected in test_cases:
            result = transformer._format_npi(input_npi)
            self.assertEqual(result, expected, f"Failed for input: {input_npi}")

    def test_transformer_medicare_id_generation(self):
        """Test Medicare ID generation"""
        transformer = self.transformer
        
        # Test with generate flag
        data = {'generate_medicare_id': True}
        result = transformer._get_medicare_id(data)
        self.assertEqual(len(result), 11)
        
        # Test without generate flag
        data = {'medicare_id': 'TEST123'}
        result = transformer._get_medicare_id(data)
        self.assertEqual(result, 'TEST123')

    def test_transformer_medicaid_id(self):
        """Test Medicaid ID retrieval"""
        transformer = self.transformer
        
        data = {'medicaid_id': 'MEDICAID123'}
        result = transformer._get_medicaid_id(data)
        self.assertEqual(result, 'MEDICAID123')

    def test_transformer_additional_edge_cases(self):
        """Test additional transformer edge cases"""
        transformer = self.transformer
        
        # Test state formatting
        test_cases = [
            ('Mississippi', 'MI'),  # Truncated to 2 chars
            ('MS', 'MS'),
            ('M', 'M'),  # Single character
            ('', ''),
        ]
        
        for input_state, expected in test_cases:
            result = transformer._format_state(input_state)
            self.assertEqual(result, expected, f"Failed for input: {input_state}")

    def test_transformer_ssbci_indicator(self):
        """Test SSBCI indicator formatting"""
        transformer = self.transformer
        
        test_cases = [
            ('Y', 'Y'),
            ('YES', 'Y'),
            ('TRUE', 'Y'),
            ('1', 'Y'),
            ('N', ''),
            ('NO', ''),
            ('FALSE', ''),
            ('0', ''),
            ('', ''),
        ]
        
        for input_indicator, expected in test_cases:
            result = transformer._format_ssbci_indicator(input_indicator)
            self.assertEqual(result, expected, f"Failed for input: {input_indicator}")

    def test_transformer_foreign_indicator(self):
        """Test foreign indicator formatting"""
        transformer = self.transformer
        
        test_cases = [
            ('Y', 'Y'),
            ('YES', 'Y'),
            ('TRUE', 'Y'),
            ('1', 'Y'),
            ('N', 'N'),
            ('NO', 'N'),
            ('FALSE', 'N'),
            ('0', 'N'),
            ('', 'N'),  # Default to N
        ]
        
        for input_indicator, expected in test_cases:
            result = transformer._format_foreign_indicator(input_indicator)
            self.assertEqual(result, expected, f"Failed for input: {input_indicator}")

    def test_transformer_language_formatting(self):
        """Test language formatting"""
        transformer = self.transformer
        
        test_cases = [
            ('english', 'English'),
            ('SPANISH', 'Spanish'),
            ('french', 'French'),
            ('', 'English'),  # Default
        ]
        
        for input_lang, expected in test_cases:
            result = transformer._format_language(input_lang)
            self.assertEqual(result, expected, f"Failed for input: {input_lang}")

    def test_transformer_special_id_methods(self):
        """Test special ID generation methods"""
        transformer = self.transformer
        
        # Test subscriber ID generation with different member IDs
        test_cases = [
            ({'member_id': '12345678901'}, '123456789'),  # Remove '01' suffix
            ({'member_id': '12345678902'}, '12345678902'),  # Keep if not ending in '01'
            ({'member_id': '123456789'}, '123456789'),  # Keep as is if short
        ]
        
        for data, expected in test_cases:
            result = transformer._get_subscriber_id(data)
            self.assertEqual(result, expected, f"Failed for input: {data}")

    def test_transformer_middle_initial(self):
        """Test middle initial extraction"""
        transformer = self.transformer
        
        test_cases = [
            ({'middle_name': 'William'}, 'W'),
            ({'middle_initial': 'J'}, 'J'),
            ({'middle_name': ''}, ''),
            ({}, ''),
        ]
        
        for data, expected in test_cases:
            result = transformer._get_middle_initial(data)
            self.assertEqual(result, expected, f"Failed for input: {data}")

if __name__ == '__main__':
    unittest.main()
