"""
Unit tests for Baldwin County Eligibility Service
"""

import unittest
from unittest.mock import Mock, patch, MagicMock
import pandas as pd
import tempfile
import os
import json
from pathlib import Path

from app.services.baldwin_county_eligibility_service import BaldwinCountyEligibilityService


class TestBaldwinCountyEligibilityService(unittest.TestCase):
    """Test cases for BaldwinCountyEligibilityService"""

    def setUp(self):
        """Set up test fixtures"""
        self.mock_vendor_config = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {
                "host": "HOST",
                "username": "USER"
            },
            "sftp_settings": {
                "port": 22,
                "timeout": 30,
                "remote_directory": "/ClaimsSupport/Eligibility",
                "remote_directory_prod": "/ClaimsSupport/Eligibility",
                "BALDWIN_COUNTY": {
                    "remote_directory": "/Eligibility/In",
                    "remote_directory_prod": "/Eligibility/In",
                    "remote_directory_archive": "/Eligibility/Processed",
                    "s3_prefix": "baldwin-county"
                }
            }
        }

    @patch('app.services.baldwin_county_eligibility_service.get_vendor_sftp_config')
    @patch('app.services.baldwin_county_eligibility_service.SecretsManagerUtils')
    @patch('app.services.baldwin_county_eligibility_service.S3Utils')
    def test_service_initialization(self, mock_s3_utils, mock_secrets_mgr, mock_vendor_config):
        """Test service initialization"""
        mock_vendor_config.return_value = self.mock_vendor_config
        mock_secrets_instance = Mock()
        mock_secrets_mgr.return_value = mock_secrets_instance
        mock_secrets_instance.get_secret.return_value = {
            "HOST": "test.example.com",
            "USER": "testuser"
        }

        service = BaldwinCountyEligibilityService()

        self.assertIsNotNone(service)
        self.assertEqual(service.s3_input_dir, "baldwin-county/Eligibility/In")
        self.assertEqual(service.s3_archive_dir, "baldwin-county/Eligibility/Processed")
        self.assertEqual(service.s3_prefix, "baldwin-county")

    def test_parse_csv_file(self):
        """Test CSV file parsing"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("CARDID,PERSON,REL,LNAME,FNAME,OTHSTSDTL\n")
            f.write("1234567890,01,1,DOE,JOHN,00101\n")
            f.write("9876543210,02,2,SMITH,JANE,00103\n")
            temp_path = f.name

        try:
            result = service._parse_csv_file(temp_path)

            self.assertEqual(len(result), 2)
            self.assertEqual(result[0]['CARDID'], '1234567890')
            self.assertEqual(result[0]['LNAME'], 'DOE')
            self.assertEqual(result[1]['CARDID'], '9876543210')
            self.assertEqual(result[1]['LNAME'], 'SMITH')
        finally:
            os.unlink(temp_path)

    def test_parse_csv_file_handles_nan(self):
        """Test that CSV parsing properly handles NaN values"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("CARDID,PERSON,REL,LNAME,FNAME,EMAIL,OTHSTSDTL\n")
            f.write("1234567890,01,1,DOE,JOHN,,00101\n")
            temp_path = f.name

        try:
            result = service._parse_csv_file(temp_path)

            self.assertEqual(len(result), 1)
            # NaN should be converted to empty string
            self.assertEqual(result[0]['EMAIL'], '')
        finally:
            os.unlink(temp_path)

    def test_derive_artype_bldwnc_101(self):
        """Test ARType derivation: OTHSTSDTL 101 → BLDWNC"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        record = {"OTHSTSDTL": "00101", "ARTYPE": ""}
        service._derive_artype(record)
        self.assertEqual(record["ARTYPE"], "BLDWNC")

    def test_derive_artype_bldwnc_102(self):
        """Test ARType derivation: OTHSTSDTL 102 → BLDWNC"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        record = {"OTHSTSDTL": "00102", "ARTYPE": ""}
        service._derive_artype(record)
        self.assertEqual(record["ARTYPE"], "BLDWNC")

    def test_derive_artype_bldwn3_103(self):
        """Test ARType derivation: OTHSTSDTL 103 → BLDWN3"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        record = {"OTHSTSDTL": "00103", "ARTYPE": ""}
        service._derive_artype(record)
        self.assertEqual(record["ARTYPE"], "BLDWN3")

    def test_derive_artype_empty_othstsdtl(self):
        """Test ARType derivation: empty OTHSTSDTL leaves ARTYPE unchanged"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        record = {"OTHSTSDTL": "", "ARTYPE": ""}
        service._derive_artype(record)
        self.assertEqual(record["ARTYPE"], "")

    def test_derive_artype_unknown_code(self):
        """Test ARType derivation: unknown OTHSTSDTL code leaves ARTYPE unchanged"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        record = {"OTHSTSDTL": "00999", "ARTYPE": ""}
        service._derive_artype(record)
        self.assertEqual(record["ARTYPE"], "")

    def test_derive_artype_no_false_positive_substring(self):
        """Test ARType derivation: values that merely contain but don't end with 101/102/103 do not match"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        for bad_val in ["10100", "21013", "01023"]:
            record = {"OTHSTSDTL": bad_val, "ARTYPE": ""}
            service._derive_artype(record)
            self.assertEqual(record["ARTYPE"], "", f"OTHSTSDTL='{bad_val}' should not match")

    def test_cap_relationship_within_range(self):
        """Test Relationship capping: values 1, 2, 3 are unchanged"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        for rel_val in ["1", "2", "3"]:
            record = {"REL": rel_val}
            service._cap_relationship(record)
            self.assertEqual(record["REL"], rel_val)

    def test_cap_relationship_greater_than_3(self):
        """Test Relationship capping: values > 3 are capped to 3"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        for rel_val in ["4", "5", "9"]:
            record = {"REL": rel_val}
            service._cap_relationship(record)
            self.assertEqual(record["REL"], "3")

    def test_cap_relationship_empty(self):
        """Test Relationship capping: empty REL is left unchanged"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        record = {"REL": ""}
        service._cap_relationship(record)
        self.assertEqual(record["REL"], "")

    def test_parse_csv_applies_artype_and_relationship(self):
        """Test that CSV parsing applies ARType derivation and Relationship capping"""
        service = BaldwinCountyEligibilityService.__new__(BaldwinCountyEligibilityService)
        service.logger = Mock()

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("CARDID,PERSON,REL,LNAME,FNAME,OTHSTSDTL,ARTYPE\n")
            f.write("1234567890,01,1,DOE,JOHN,00101,\n")
            f.write("9876543210,02,2,SMITH,JANE,00103,\n")
            f.write("5555555555,01,6,BROWN,BOB,00102,\n")
            temp_path = f.name

        try:
            result = service._parse_csv_file(temp_path)

            self.assertEqual(len(result), 3)

            # Record 1: OTHSTSDTL=00101 → ARType=BLDWNC, REL=1 unchanged
            self.assertEqual(result[0]['ARTYPE'], 'BLDWNC')
            self.assertEqual(result[0]['REL'], '1')

            # Record 2: OTHSTSDTL=00103 → ARType=BLDWN3, REL=2 unchanged
            self.assertEqual(result[1]['ARTYPE'], 'BLDWN3')
            self.assertEqual(result[1]['REL'], '2')

            # Record 3: OTHSTSDTL=00102 → ARType=BLDWNC, REL=6 capped to 3
            self.assertEqual(result[2]['ARTYPE'], 'BLDWNC')
            self.assertEqual(result[2]['REL'], '3')
        finally:
            os.unlink(temp_path)


class TestBaldwinCountyFieldMappings(unittest.TestCase):
    """Test field mapping accuracy"""

    def test_crosswalk_mappings(self):
        """Verify that field mappings match the crosswalk exactly"""
        layout_path = Path(__file__).resolve().parent.parent / 'app' / 'config' / 'baldwin_county_eligibility_layout.json'
        with open(layout_path, 'r') as f:
            layout = json.load(f)

        field_mappings = layout.get('field_mappings', {})

        # Test source mappings from CSV columns per crosswalk
        expected_source_mappings = {
            'CardholderID': 'CARDID',
            'PersonCode': 'PERSON',
            'Relationship': 'REL',
            'LastName': 'LNAME',
            'FirstName': 'FNAME',
            'MiddleName': 'MNAME',
            'Suffix': 'NAMSFX',
            'Gender': 'GENDER',
            'DOB': 'DOB',
            'SSN': 'SSN',
            'Addr1': 'ADDR1',
            'Addr2': 'ADDR2',
            'City': 'CITY',
            'State': 'STATE',
            'Zip': 'ZIP5',
            'Homephone': 'HMPHONE',
            'EffectiveStart': 'EFFSTART',
            'EffectiveEnd': 'EFFEND',
            'EmployeeStatus': 'EMPSTATUS',
            'EmployeeStatusDetail': 'EMPSTSDTL',
            'PrintCard': 'PRTCARD',
            'EmployeeLocation': 'EMPLOC',
            'EmployeeLocationDetail': 'EMPLOCDTL',
            'OtherStatusDetail': 'OTHSTSDTL',
            'Email Address': 'EMAIL',
        }

        for cervey_field, baldwin_field in expected_source_mappings.items():
            self.assertIn(cervey_field, field_mappings)
            self.assertEqual(
                field_mappings[cervey_field]['source'],
                baldwin_field,
                f"Mapping mismatch for {cervey_field}"
            )

    def test_leave_blank_fields_have_no_source(self):
        """Verify fields marked 'leave blank' in crosswalk have empty source"""
        layout_path = Path(__file__).resolve().parent.parent / 'app' / 'config' / 'baldwin_county_eligibility_layout.json'
        with open(layout_path, 'r') as f:
            layout = json.load(f)

        field_mappings = layout.get('field_mappings', {})

        # Fields that should have empty source per crosswalk
        leave_blank_fields = [
            'PrintCardDate', 'ExternalID', 'ARDelete', 'Secondary Coverage Only',
            'Suspend', 'EmployeeStatusStart', 'Client ID', 'EmployeeLocationStart',
            'Coverage Level Code', 'AlternateID', 'OtherStatus', 'OtherStatusStart',
            'COBRA', 'OtherStatus2', 'OtherStatusDetail2', 'OtherStatusStart2',
            'OtherStatus3', 'OtherStatusDetail3', 'OtherStatusStart3',
            'Medicare Indicator', 'Medicare ID', 'Medicare Plan', 'Medicare Effective Date',
            'Mailing Addr1', 'Mailing Addr2', 'Mailing City', 'Mailing State', 'Mailing Zip',
            'Employee Status Effective End', 'Other Status Effective End',
            'Other Status Effective End 2', 'Other Status Effective End 3',
            'Employee Location Effective End', 'Marital Status', 'Hire Date',
        ]

        for field in leave_blank_fields:
            self.assertIn(field, field_mappings, f"Missing field {field}")
            self.assertEqual(
                field_mappings[field]['source'], '',
                f"Field {field} should have empty source (leave blank per crosswalk)"
            )

    def test_required_fields(self):
        """Verify required fields match the crosswalk"""
        layout_path = Path(__file__).resolve().parent.parent / 'app' / 'config' / 'baldwin_county_eligibility_layout.json'
        with open(layout_path, 'r') as f:
            layout = json.load(f)

        field_mappings = layout.get('field_mappings', {})

        required_fields = [
            'CardholderID', 'PersonCode', 'Relationship',
            'LastName', 'FirstName', 'Gender', 'DOB',
            'Addr1', 'City', 'State', 'Zip',
            'EffectiveStart', 'EmployeeLocation', 'EmployeeLocationDetail',
        ]

        for field in required_fields:
            self.assertTrue(
                field_mappings[field].get('required', False),
                f"Field {field} should be required per crosswalk"
            )

    def test_max_lengths_match_crosswalk(self):
        """Verify max_length values match the crosswalk"""
        layout_path = Path(__file__).resolve().parent.parent / 'app' / 'config' / 'baldwin_county_eligibility_layout.json'
        with open(layout_path, 'r') as f:
            layout = json.load(f)

        field_mappings = layout.get('field_mappings', {})

        expected_lengths = {
            'CardholderID': 10,
            'PersonCode': 2,
            'Relationship': 1,
            'LastName': 50,
            'FirstName': 50,
            'MiddleName': 25,
            'Suffix': 3,
            'Gender': 1,
            'SSN': 9,
            'Addr1': 50,
            'Addr2': 25,
            'State': 2,
            'Zip': 5,
            'EmployeeLocation': 25,
            'EmployeeLocationDetail': 25,
            'EmployeeStatusDetail': 25,
            'Email Address': 25,
        }

        for field, expected_len in expected_lengths.items():
            actual_len = field_mappings[field]['max_length']
            self.assertEqual(
                actual_len, expected_len,
                f"Field {field}: expected max_length={expected_len}, got {actual_len}"
            )

    def test_personcode_zero_padded(self):
        """Verify PersonCode has zero_padded format"""
        layout_path = Path(__file__).resolve().parent.parent / 'app' / 'config' / 'baldwin_county_eligibility_layout.json'
        with open(layout_path, 'r') as f:
            layout = json.load(f)

        field_mappings = layout.get('field_mappings', {})

        self.assertEqual(
            field_mappings['PersonCode'].get('format'), 'zero_padded',
            "PersonCode should have zero_padded format per crosswalk"
        )

    def test_cardholder_and_phone_use_digits_only(self):
        """CARDID and HMPHONE export as digits-only per Cervey field lengths."""
        layout_path = Path(__file__).resolve().parent.parent / 'app' / 'config' / 'baldwin_county_eligibility_layout.json'
        with open(layout_path, 'r') as f:
            layout = json.load(f)

        field_mappings = layout.get('field_mappings', {})
        self.assertEqual(field_mappings['CardholderID'].get('format'), 'digits_only')
        self.assertEqual(field_mappings['Homephone'].get('format'), 'digits_only')

    def test_all_headers_have_mappings(self):
        """Verify all headers have corresponding field mappings"""
        layout_path = Path(__file__).resolve().parent.parent / 'app' / 'config' / 'baldwin_county_eligibility_layout.json'
        with open(layout_path, 'r') as f:
            layout = json.load(f)

        headers = layout.get('headers', [])
        field_mappings = layout.get('field_mappings', {})

        self.assertEqual(len(headers), len(field_mappings), "Headers and field mappings count should match")

        for header in headers:
            self.assertIn(header, field_mappings, f"Missing mapping for {header}")


if __name__ == '__main__':
    unittest.main()
