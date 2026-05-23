"""
Test suite for CMS Directory Dynamic Date Fix
Verifies that dates are generated dynamically at runtime, not at import time
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch
from app.services.cms_directory import config_2025, config_2026
from app.services.cms_directory_service import CMSDirectoryService


class TestCMSDirectoryDynamicDateFix:
    """Test dynamic date generation fix"""

    def test_dynamic_date_generation_2025(self):
        """Test that 2025 config generates current date dynamically"""
        # Get metadata twice with a small delay
        meta1 = config_2025.get_document_metadata()
        meta2 = config_2025.get_document_metadata()
        
        # Both should have current date
        current_date_str = datetime.now().strftime("%B %d, %Y")
        assert meta1['current_date'] == current_date_str
        assert meta2['current_date'] == current_date_str
        
        # Both should have today's date in filename
        today_str = datetime.now().strftime("%Y%m%d")
        assert today_str in meta1['copy_filename_pattern']
        assert today_str in meta2['copy_filename_pattern']

    def test_dynamic_date_generation_2026(self):
        """Test that 2026 config generates current date dynamically"""
        # Get metadata twice with a small delay
        meta1 = config_2026.get_document_metadata()
        meta2 = config_2026.get_document_metadata()
        
        # Both should have current date
        current_date_str = datetime.now().strftime("%B %d, %Y")
        assert meta1['current_date'] == current_date_str
        assert meta2['current_date'] == current_date_str
        
        # Both should have today's date in filename
        today_str = datetime.now().strftime("%Y%m%d")
        assert today_str in meta1['copy_filename_pattern']
        assert today_str in meta2['copy_filename_pattern']

    @patch('app.services.cms_directory.config_2025.datetime')
    def test_mocked_date_2025(self, mock_datetime):
        """Test that 2025 config uses mocked date when datetime is patched"""
        # Mock a specific date
        mock_date = datetime(2025, 1, 15, 10, 30, 0)
        mock_datetime.now.return_value = mock_date
        
        meta = config_2025.get_document_metadata()
        
        assert meta['current_date'] == "January 15, 2025"
        assert meta['copy_filename_pattern'] == "CMS_Provider_Directory_20250115.pdf"

    @patch('app.services.cms_directory.config_2026.datetime')
    def test_mocked_date_2026(self, mock_datetime):
        """Test that 2026 config uses mocked date when datetime is patched"""
        # Mock a specific date
        mock_date = datetime(2026, 6, 20, 14, 45, 0)
        mock_datetime.now.return_value = mock_date
        
        meta = config_2026.get_document_metadata()
        
        assert meta['current_date'] == "June 20, 2026"
        assert meta['copy_filename_pattern'] == "CMS_Provider_Directory_20260620.pdf"

    def test_service_uses_dynamic_metadata(self):
        """Test that CMSDirectoryService uses dynamic metadata"""
        service_2025 = CMSDirectoryService(year='2025')
        service_2026 = CMSDirectoryService(year='2026')
        
        # Get dynamic metadata from services
        meta_2025 = service_2025.config.get_document_metadata()
        meta_2026 = service_2026.config.get_document_metadata()
        
        # Should have current date
        current_date_str = datetime.now().strftime("%B %d, %Y")
        assert meta_2025['current_date'] == current_date_str
        assert meta_2026['current_date'] == current_date_str
        
        # Should have correct SMIDs
        assert meta_2025['smid'] == 'H8879_A6F1L3_C'  # 2025 SMID
        assert meta_2026['smid'] == 'H8879_A6F1L4_C'  # 2026 SMID

    def test_static_vs_dynamic_metadata(self):
        """Test difference between static and dynamic metadata"""
        # Static metadata should not have current_date or copy_filename_pattern
        static_2025 = config_2025.DOCUMENT_METADATA
        static_2026 = config_2026.DOCUMENT_METADATA
        
        assert 'current_date' not in static_2025
        assert 'copy_filename_pattern' not in static_2025
        assert 'current_date' not in static_2026
        assert 'copy_filename_pattern' not in static_2026
        
        # Dynamic metadata should have all fields
        dynamic_2025 = config_2025.get_document_metadata()
        dynamic_2026 = config_2026.get_document_metadata()
        
        assert 'current_date' in dynamic_2025
        assert 'copy_filename_pattern' in dynamic_2025
        assert 'current_date' in dynamic_2026
        assert 'copy_filename_pattern' in dynamic_2026

    def test_filename_pattern_format(self):
        """Test that filename patterns follow correct format"""
        meta_2025 = config_2025.get_document_metadata()
        meta_2026 = config_2026.get_document_metadata()
        
        # Should start with correct prefix and end with .pdf
        assert meta_2025['copy_filename_pattern'].startswith('CMS_Provider_Directory_')
        assert meta_2025['copy_filename_pattern'].endswith('.pdf')
        assert meta_2026['copy_filename_pattern'].startswith('CMS_Provider_Directory_')
        assert meta_2026['copy_filename_pattern'].endswith('.pdf')
        
        # Should contain 8-digit date (YYYYMMDD)
        import re
        date_pattern = r'CMS_Provider_Directory_(\d{8})\.pdf'
        
        match_2025 = re.match(date_pattern, meta_2025['copy_filename_pattern'])
        match_2026 = re.match(date_pattern, meta_2026['copy_filename_pattern'])
        
        assert match_2025 is not None
        assert match_2026 is not None
        
        # Date should be today
        today_str = datetime.now().strftime("%Y%m%d")
        assert match_2025.group(1) == today_str
        assert match_2026.group(1) == today_str
