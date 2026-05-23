"""
Unit tests for Sunfire file generator.
"""

import os
import tempfile
import pytest
from pathlib import Path
from unittest.mock import Mock, patch, mock_open
from datetime import datetime

from app.utils.sunfire_generator import SunfireFileGenerator


class TestSunfireFileGenerator:
    """Test cases for SunfireFileGenerator class."""

    @pytest.fixture
    def temp_output_dir(self, tmp_path):
        """Create temporary output directory."""
        return str(tmp_path / "sunfire_output")

    @pytest.fixture
    def sample_provider_records(self):
        """Sample provider records for testing."""
        return [
            {
                "npi": "1234567890",
                "provider_name": "Dr. John Smith",
                "address1": "123 Main St",
                "city": "Jackson",
                "state": "MS",
                "zip_code": "39201-1234",
                "phone": "6015551234",
            },
            {
                "npi": "0987654321",
                "provider_name": "Dr. Jane Doe",
                "address1": "456 Oak Ave",
                "city": "Biloxi",
                "state": "MS",
                "zip_code": "39530",
                "phone": "2285559876",
            },
        ]

    def test_init_local_mode(self, temp_output_dir):
        """Test initialization in local mode."""
        generator = SunfireFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)

        assert generator.s3_only_mode is False
        assert generator.output_dir == Path(temp_output_dir)
        assert generator.output_dir.exists()
        assert generator.provider_mapper is not None

    def test_init_s3_only_mode(self):
        """Test initialization in S3-only mode."""
        generator = SunfireFileGenerator(s3_only_mode=True)

        assert generator.s3_only_mode is True
        assert generator.output_dir is None
        assert generator.provider_mapper is not None

    def test_init_default_output_dir(self):
        """Test initialization with default output directory."""
        with patch.dict(os.environ, {"LOCAL_OUTPUT_DIR": "./test_sunfire_output"}):
            generator = SunfireFileGenerator(s3_only_mode=False)
            # Path resolves relative paths, so compare the basename
            assert generator.output_dir.name == "test_sunfire_output"

    def test_generate_filename_provider(self):
        """Test filename generation for provider file."""
        generator = SunfireFileGenerator(s3_only_mode=True)

        with patch("app.utils.sunfire_generator.datetime") as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 3, 15, 10, 30, 0)
            mock_now = Mock()
            mock_now.strftime.return_value = "03152024"
            mock_datetime.now.return_value = mock_now

            filename = generator.generate_filename("provider")

            assert filename == "Healthy Mississippi Inc_Provider_03152024.txt"

    def test_generate_filename_default(self):
        """Test filename generation with default file type."""
        generator = SunfireFileGenerator(s3_only_mode=True)

        filename = generator.generate_filename()

        assert "Healthy Mississippi Inc_Provider_" in filename
        assert filename.endswith(".txt")

    def test_generate_provider_file_local_mode(
        self, temp_output_dir, sample_provider_records
    ):
        """Test provider file generation in local mode."""
        generator = SunfireFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)

        filename, file_path = generator.generate_provider_file(
            provider_records=sample_provider_records, include_header=True
        )

        assert filename.startswith("Healthy Mississippi Inc_Provider_")
        assert filename.endswith(".txt")
        assert Path(file_path).exists()
        assert Path(file_path).parent == Path(temp_output_dir)

        # Verify file content
        with open(file_path, "r") as f:
            lines = f.readlines()
            assert len(lines) == 3  # Header + 2 records
            assert lines[0].strip()  # Header line exists

    def test_generate_provider_file_s3_mode(self, sample_provider_records):
        """Test provider file generation in S3-only mode."""
        generator = SunfireFileGenerator(s3_only_mode=True)

        filename, file_path = generator.generate_provider_file(
            provider_records=sample_provider_records, include_header=True
        )

        assert filename.startswith("Healthy Mississippi Inc_Provider_")
        assert Path(file_path).exists()
        # Verify the file is created in the system temp directory using structural path check
        temp_dir = Path(tempfile.gettempdir()).resolve()
        file_path_resolved = Path(file_path).resolve()
        assert file_path_resolved.is_relative_to(temp_dir)

        # Clean up
        Path(file_path).unlink()

    def test_generate_provider_file_no_header(
        self, temp_output_dir, sample_provider_records
    ):
        """Test provider file generation without header."""
        generator = SunfireFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)

        filename, file_path = generator.generate_provider_file(
            provider_records=sample_provider_records, include_header=False
        )

        with open(file_path, "r") as f:
            lines = f.readlines()
            assert len(lines) == 2  # Only 2 data records, no header

    def test_generate_provider_file_custom_filename(
        self, temp_output_dir, sample_provider_records
    ):
        """Test provider file generation with custom filename."""
        generator = SunfireFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)
        custom_filename = "custom_provider_file.txt"

        filename, file_path = generator.generate_provider_file(
            provider_records=sample_provider_records, filename=custom_filename
        )

        assert filename == custom_filename
        assert Path(file_path).name == custom_filename

    def test_generate_provider_file_empty_records(self, temp_output_dir):
        """Test provider file generation with empty records."""
        generator = SunfireFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)

        with pytest.raises(ValueError, match="No provider records provided"):
            generator.generate_provider_file(provider_records=[])

    def test_generate_provider_file_with_duplicates(
        self, temp_output_dir, sample_provider_records
    ):
        """Test provider file generation with duplicate records."""
        # Add duplicate record
        records_with_duplicates = sample_provider_records + [sample_provider_records[0]]

        generator = SunfireFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)

        filename, file_path = generator.generate_provider_file(
            provider_records=records_with_duplicates, include_header=True
        )

        with open(file_path, "r") as f:
            lines = f.readlines()
            assert len(lines) == 3  # Header + 2 unique records (duplicate removed)

    def test_deduplicate_records(self, sample_provider_records):
        """Test record deduplication."""
        generator = SunfireFileGenerator(s3_only_mode=True)

        # Add duplicates
        records_with_duplicates = sample_provider_records + [sample_provider_records[0]]

        unique_records = generator._deduplicate_records(records_with_duplicates)

        assert len(unique_records) == 2
        assert len(records_with_duplicates) == 3

    def test_deduplicate_records_all_duplicates(self, sample_provider_records):
        """Test deduplication when all records are duplicates."""
        generator = SunfireFileGenerator(s3_only_mode=True)

        # All same records
        all_duplicates = [sample_provider_records[0]] * 5

        unique_records = generator._deduplicate_records(all_duplicates)

        assert len(unique_records) == 1

    def test_deduplicate_records_with_error(self, sample_provider_records):
        """Test deduplication with mapping error."""
        generator = SunfireFileGenerator(s3_only_mode=True)

        # Add invalid record
        invalid_record = {"invalid": "data"}
        records_with_invalid = sample_provider_records + [invalid_record]

        with patch.object(
            generator.provider_mapper,
            "map_record_to_file",
            side_effect=[
                ["field1", "field2"],
                ["field3", "field4"],
                Exception("Mapping error"),
            ],
        ):
            unique_records = generator._deduplicate_records(records_with_invalid)

            # Should skip the invalid record
            assert len(unique_records) == 2

    def test_cleanup_temp_file_s3_mode(self):
        """Test temporary file cleanup in S3 mode."""
        generator = SunfireFileGenerator(s3_only_mode=True)

        # Create a temporary file
        temp_fd, temp_path = tempfile.mkstemp(suffix=".txt")
        os.close(temp_fd)
        Path(temp_path).write_text("test content")

        assert Path(temp_path).exists()

        generator.cleanup_temp_file(temp_path)

        assert not Path(temp_path).exists()

    def test_cleanup_temp_file_local_mode(self, temp_output_dir):
        """Test that cleanup doesn't delete files in local mode."""
        generator = SunfireFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)

        test_file = Path(temp_output_dir)
        test_file.mkdir(parents=True, exist_ok=True)
        test_file = test_file / "test_file.txt"
        test_file.write_text("test content")

        generator.cleanup_temp_file(str(test_file))

        assert test_file.exists()  # Should not be deleted in local mode

    def test_cleanup_nonexistent_file(self):
        """Test cleanup of non-existent file doesn't raise error."""
        generator = SunfireFileGenerator(s3_only_mode=True)

        # Should not raise exception
        generator.cleanup_temp_file("/nonexistent/path/file.txt")

    def test_calculate_file_hash(self, temp_output_dir):
        """Test MD5 hash calculation."""
        generator = SunfireFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)

        test_file = Path(temp_output_dir)
        test_file.mkdir(parents=True, exist_ok=True)
        test_file = test_file / "test_hash.txt"
        test_file.write_text("test content for hashing")

        file_hash = generator._calculate_file_hash(test_file)

        assert file_hash is not None
        assert len(file_hash) == 32  # MD5 hash is 32 characters
        assert file_hash.isalnum()

    def test_generate_provider_file_with_mapping_error(self, temp_output_dir):
        """Test provider file generation with mapping error."""
        generator = SunfireFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)

        # Invalid record that will cause mapping error
        invalid_records = [{"invalid_field": "value"}]

        with patch.object(
            generator.provider_mapper,
            "map_record_to_file",
            side_effect=Exception("Mapping error"),
        ):
            with pytest.raises(Exception):
                generator.generate_provider_file(provider_records=invalid_records)

    def test_generate_provider_file_cleanup_on_error(
        self, temp_output_dir, sample_provider_records
    ):
        """Test that file is cleaned up on error."""
        generator = SunfireFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)

        with patch.object(
            generator.provider_mapper,
            "create_record_line",
            side_effect=Exception("Write error"),
        ):
            with pytest.raises(Exception):
                generator.generate_provider_file(
                    provider_records=sample_provider_records
                )

            # Verify no partial files are left
            output_path = Path(temp_output_dir)
            if output_path.exists():
                txt_files = list(output_path.glob("*.txt"))
                assert len(txt_files) == 0

    def test_generate_provider_file_no_unique_records(self, temp_output_dir):
        """Test error when no unique records after deduplication."""
        generator = SunfireFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)

        # Mock deduplication to return empty list
        with patch.object(generator, "_deduplicate_records", return_value=[]):
            with pytest.raises(ValueError, match="No unique provider records found"):
                generator.generate_provider_file(provider_records=[{"npi": "123"}])
