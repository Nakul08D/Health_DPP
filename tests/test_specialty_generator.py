"""
Comprehensive test suite for SpecialtyFileGenerator class.
"""

import pytest
import tempfile
import os
from pathlib import Path
from datetime import datetime
from unittest.mock import Mock, patch, MagicMock, call

from app.utils.specialty_generator import SpecialtyFileGenerator
from app.utils.specialty_mapper import SpecialtyFieldMapper


@pytest.fixture
def temp_output_dir():
    """Create temporary output directory for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def generator(temp_output_dir):
    """Create SpecialtyFileGenerator instance for testing."""
    return SpecialtyFileGenerator(output_dir=temp_output_dir, s3_only_mode=False)


@pytest.fixture
def s3_generator():
    """Create SpecialtyFileGenerator in S3-only mode."""
    return SpecialtyFileGenerator(s3_only_mode=True)


@pytest.fixture
def sample_specialty_records():
    """Sample specialty records for testing."""
    return [
        {
            "specialty_code": "1012",
            "specialty_code_description": "FAMILY PRACTICE",
            "contract_id": "H8879",
        },
        {
            "specialty_code": "NP11",
            "specialty_code_description": "NURSE PRACTITIONER",
            "contract_id": "H8879",
        },
        {
            "specialty_code": "1025",
            "specialty_code_description": "CARDIOLOGY",
            "contract_id": "H8879",
        },
    ]


@pytest.fixture
def mock_field_mapper():
    """Mock SpecialtyFieldMapper for testing."""
    mapper = Mock(spec=SpecialtyFieldMapper)
    mapper.get_record_length.return_value = 131
    mapper.map_specialty_to_file.return_value = {
        1: "1012      ",
        2: "FAMILY PRACTICE" + " " * 105,
        3: "N",
    }
    mapper.field_definitions = {
        "standard_fields": [
            {
                "field_number": 1,
                "start_position": 1,
                "end_position": 10,
                "length": 10,
                "field_name": "provider_specialty_code",
            },
            {
                "field_number": 2,
                "start_position": 11,
                "end_position": 130,
                "length": 120,
                "field_name": "specialty_code_description",
            },
            {
                "field_number": 3,
                "start_position": 131,
                "end_position": 131,
                "length": 1,
                "field_name": "raps_indicator",
            },
        ]
    }
    return mapper


class TestSpecialtyFileGeneratorInitialization:
    """Test SpecialtyFileGenerator initialization."""

    def test_init_with_output_dir(self, temp_output_dir):
        """Test initialization with custom output directory."""
        generator = SpecialtyFileGenerator(output_dir=temp_output_dir)
        assert generator.output_dir == Path(temp_output_dir)
        assert generator.output_dir.exists()
        assert generator.s3_only_mode is False

    def test_init_s3_only_mode(self):
        """Test initialization in S3-only mode."""
        generator = SpecialtyFileGenerator(s3_only_mode=True)
        assert generator.s3_only_mode is True
        assert generator.output_dir is None

    def test_init_with_env_var_output_dir(self, temp_output_dir, monkeypatch):
        """Test initialization using environment variable."""
        monkeypatch.setenv("LOCAL_OUTPUT_DIR", temp_output_dir)
        generator = SpecialtyFileGenerator()
        assert str(generator.output_dir) == temp_output_dir

    def test_init_creates_output_directory(self):
        """Test that output directory is created if it doesn't exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            new_dir = Path(tmpdir) / "new_output"
            generator = SpecialtyFileGenerator(output_dir=str(new_dir))
            assert new_dir.exists()

    def test_init_field_mapper_created(self, generator):
        """Test that field mapper is initialized."""
        assert generator.field_mapper is not None
        assert isinstance(generator.field_mapper, SpecialtyFieldMapper)

    def test_init_record_length_set(self, generator):
        """Test that record length is set correctly."""
        assert generator.record_length == 131


class TestGenerateFilename:
    """Test filename generation."""

    def test_generate_filename_production(self, generator):
        """Test production filename generation."""
        filename = generator.generate_filename(
            contract_id="H8879", sequence_number=1, is_test=False
        )
        assert filename.startswith("P.PRV_SPEC.")
        assert ".H8879." in filename
        assert filename.endswith(".00000001.dat")

    def test_generate_filename_test(self, generator):
        """Test test filename generation."""
        filename = generator.generate_filename(
            contract_id="H8879", sequence_number=1, is_test=True
        )
        assert filename.startswith("T.PRV_SPEC.")
        assert ".H8879." in filename

    def test_generate_filename_with_date_time(self, generator):
        """Test filename includes date and time."""
        now = datetime.now()
        filename = generator.generate_filename(contract_id="H8879", sequence_number=1)

        date_part = now.strftime("%Y%m%d")
        assert date_part in filename
        assert filename.count(".") == 6  # Expected number of dots in filename

    def test_generate_filename_sequence_padding(self, generator):
        """Test sequence number is zero-padded to 8 digits."""
        filename = generator.generate_filename(contract_id="H8879", sequence_number=42)
        assert ".00000042.dat" in filename

    def test_generate_filename_special_characters_in_contract(self, generator):
        """Test cleaning special characters in contract ID."""
        filename = generator.generate_filename(
            contract_id="H@88#79!", sequence_number=1
        )
        assert "H_88_79" in filename or "H88_79" in filename

    def test_generate_filename_default_contract(self, generator):
        """Test default contract ID."""
        filename = generator.generate_filename(sequence_number=1)
        assert "CONTRACT" in filename


class TestCleanContractNameForFilename:
    """Test contract name cleaning for filename."""

    def test_clean_contract_name_alphanumeric(self, generator):
        """Test cleaning alphanumeric contract name."""
        result = generator._clean_contract_name_for_filename("H8879")
        assert result == "H8879"

    def test_clean_contract_name_with_special_chars(self, generator):
        """Test cleaning special characters."""
        result = generator._clean_contract_name_for_filename("H@88#79!")
        assert "@" not in result
        assert "#" not in result
        assert "!" not in result

    def test_clean_contract_name_with_spaces(self, generator):
        """Test replacing spaces with underscores."""
        result = generator._clean_contract_name_for_filename("H 88 79")
        assert result == "H_88_79"

    def test_clean_contract_name_truncate_long(self, generator):
        """Test truncating long contract names."""
        long_name = "A" * 20
        result = generator._clean_contract_name_for_filename(long_name)
        assert len(result) <= 15

    def test_clean_contract_name_empty_string(self, generator):
        """Test handling empty string."""
        result = generator._clean_contract_name_for_filename("")
        assert result == "CONTRACT"

    def test_clean_contract_name_uppercase_conversion(self, generator):
        """Test uppercase conversion."""
        result = generator._clean_contract_name_for_filename("h8879")
        assert result == "H8879"

    def test_clean_contract_name_leading_trailing_underscores(self, generator):
        """Test removing leading/trailing underscores."""
        result = generator._clean_contract_name_for_filename("__H8879__")
        assert not result.startswith("_")
        assert not result.endswith("_")


class TestCreateSpecialtyRecord:
    """Test creation of individual specialty records."""

    def test_create_specialty_record_basic(self, generator, sample_specialty_records):
        """Test creating basic specialty record."""
        record = generator.create_specialty_record(sample_specialty_records[0])
        assert len(record) == 131
        assert isinstance(record, str)

    def test_create_specialty_record_correct_length(
        self, generator, sample_specialty_records
    ):
        """Test record has exact correct length."""
        record = generator.create_specialty_record(sample_specialty_records[0])
        assert len(record) == generator.record_length

    def test_create_specialty_record_field_positions(self, generator):
        """Test fields are placed at correct positions."""
        specialty_data = {
            "specialty_code": "1012",
            "specialty_code_description": "FAMILY PRACTICE",
        }
        record = generator.create_specialty_record(specialty_data)

        # Check specialty code at position 0-9
        assert record[0:10].strip() == "1012"

    def test_create_specialty_record_with_padding(self, generator):
        """Test record padding with spaces."""
        specialty_data = {"specialty_code": "NP", "specialty_code_description": "TEST"}
        record = generator.create_specialty_record(specialty_data)
        assert len(record) == 131
        # Should have spaces for padding
        assert " " in record

    def test_create_specialty_record_truncate_long_fields(self, generator):
        """Test truncation of fields that are too long."""
        specialty_data = {
            "specialty_code": "1" * 20,  # Too long
            "specialty_code_description": "TEST",
        }
        record = generator.create_specialty_record(specialty_data)
        assert len(record) == 131

    def test_create_specialty_record_all_fields_present(
        self, generator, sample_specialty_records
    ):
        """Test all fields are present in record."""
        record = generator.create_specialty_record(sample_specialty_records[0])

        # Verify no missing sections (all filled with data or spaces)
        assert len(record.replace(" ", "").replace("\x00", "")) > 0


class TestDeduplicateRecords:
    """Test record deduplication."""

    def test_deduplicate_unique_records(self, generator, sample_specialty_records):
        """Test deduplication with unique records."""
        result = generator._deduplicate_records(sample_specialty_records)
        assert len(result) == 3

    def test_deduplicate_duplicate_codes(self, generator):
        """Test deduplication removes duplicate codes."""
        records = [
            {"specialty_code": "1012", "specialty_code_description": "FAMILY PRACTICE"},
            {"specialty_code": "1012", "specialty_code_description": "DIFFERENT DESC"},
            {
                "specialty_code": "NP11",
                "specialty_code_description": "NURSE PRACTITIONER",
            },
        ]
        result = generator._deduplicate_records(records)
        assert len(result) == 2
        # Should keep first occurrence
        assert result[0]["specialty_code"] == "1012"
        assert result[0]["specialty_code_description"] == "FAMILY PRACTICE"

    def test_deduplicate_empty_list(self, generator):
        """Test deduplication with empty list."""
        result = generator._deduplicate_records([])
        assert result == []

    def test_deduplicate_missing_specialty_code(self, generator):
        """Test deduplication with missing specialty codes."""
        records = [
            {"specialty_code": "", "specialty_code_description": "TEST1"},
            {"specialty_code": None, "specialty_code_description": "TEST2"},
            {"specialty_code": "1012", "specialty_code_description": "TEST3"},
        ]
        result = generator._deduplicate_records(records)
        # Only record with valid code should be kept
        assert len(result) == 1
        assert result[0]["specialty_code"] == "1012"

    def test_deduplicate_preserves_order(self, generator):
        """Test deduplication preserves order of first occurrence."""
        records = [
            {"specialty_code": "AAA", "specialty_code_description": "First"},
            {"specialty_code": "BBB", "specialty_code_description": "Second"},
            {"specialty_code": "AAA", "specialty_code_description": "Duplicate"},
            {"specialty_code": "CCC", "specialty_code_description": "Third"},
        ]
        result = generator._deduplicate_records(records)
        assert len(result) == 3
        assert result[0]["specialty_code"] == "AAA"
        assert result[1]["specialty_code"] == "BBB"
        assert result[2]["specialty_code"] == "CCC"


class TestGenerateSpecialtyFile:
    """Test complete specialty file generation."""

    def test_generate_specialty_file_success(self, generator, sample_specialty_records):
        """Test successful file generation."""
        filename, file_path = generator.generate_specialty_file(
            sample_specialty_records
        )

        assert filename.endswith(".dat")
        assert Path(file_path).exists()

        # Verify file content
        with open(file_path, "r") as f:
            content = f.read()
            lines = content.split("\n")
            assert len([l for l in lines if l.strip()]) == 3

    def test_generate_specialty_file_empty_records(self, generator):
        """Test error when no records provided."""
        with pytest.raises(ValueError, match="No specialty records provided"):
            generator.generate_specialty_file([])

    def test_generate_specialty_file_custom_filename(
        self, generator, sample_specialty_records
    ):
        """Test generation with custom filename."""
        custom_filename = "custom.PRV_SPEC.20240101.T120000.H8879.00000001.dat"
        filename, file_path = generator.generate_specialty_file(
            sample_specialty_records, filename=custom_filename
        )

        assert filename == custom_filename
        assert Path(file_path).exists()

    def test_generate_specialty_file_s3_mode(
        self, s3_generator, sample_specialty_records
    ):
        """Test file generation in S3-only mode."""
        filename, file_path = s3_generator.generate_specialty_file(
            sample_specialty_records
        )

        assert filename.endswith(".dat")
        # File should be in temp directory - check if temp dir is in the file's parent chain
        temp_dir_resolved = Path(tempfile.gettempdir()).resolve()
        file_path_resolved = Path(file_path).resolve()
        assert temp_dir_resolved in file_path_resolved.parents or temp_dir_resolved == file_path_resolved.parent

    def test_generate_specialty_file_deduplicates(self, generator):
        """Test that file generation deduplicates records."""
        records_with_duplicates = [
            {"specialty_code": "1012", "specialty_code_description": "FAMILY PRACTICE"},
            {"specialty_code": "1012", "specialty_code_description": "DUPLICATE"},
            {
                "specialty_code": "NP11",
                "specialty_code_description": "NURSE PRACTITIONER",
            },
        ]

        filename, file_path = generator.generate_specialty_file(records_with_duplicates)

        with open(file_path, "r") as f:
            content = f.read()
            lines = [l for l in content.split("\n") if l.strip()]
            assert len(lines) == 2  # Only 2 unique records

    def test_generate_specialty_file_validation(
        self, generator, sample_specialty_records
    ):
        """Test file validation after generation."""
        filename, file_path = generator.generate_specialty_file(
            sample_specialty_records
        )

        # Validation should pass without errors
        with open(file_path, "r") as f:
            lines = f.read().split("\n")
            for line in lines:
                if line.strip():
                    assert len(line) == 131

    def test_generate_specialty_file_no_trailing_newline_last_record(
        self, generator, sample_specialty_records
    ):
        """Test that last record has no trailing newline."""
        filename, file_path = generator.generate_specialty_file(
            sample_specialty_records
        )

        with open(file_path, "r") as f:
            content = f.read()
            assert not content.endswith("\n\n")

    def test_generate_specialty_file_error_cleanup(
        self, generator, sample_specialty_records
    ):
        """Test file cleanup on error."""
        with patch.object(
            generator,
            "create_specialty_record",
            side_effect=Exception("Creation error"),
        ):
            with pytest.raises(Exception):
                generator.generate_specialty_file(sample_specialty_records)

            # File should be cleaned up
            files_after = list(generator.output_dir.glob("*.dat"))
            assert len(files_after) == 0


class TestValidateGeneratedFile:
    """Test file validation."""

    def test_validate_generated_file_success(self, generator, temp_output_dir):
        """Test validation of correctly formatted file."""
        file_path = Path(temp_output_dir) / "test.dat"

        # Create valid file
        with open(file_path, "w") as f:
            f.write("A" * 131 + "\n")
            f.write("B" * 131 + "\n")
            f.write("C" * 131)

        # Should not raise exception
        generator._validate_generated_file(file_path, 3)

    def test_validate_generated_file_wrong_record_count(
        self, generator, temp_output_dir
    ):
        """Test validation fails with wrong record count."""
        file_path = Path(temp_output_dir) / "test.dat"

        with open(file_path, "w") as f:
            f.write("A" * 131 + "\n")
            f.write("B" * 131)

        with pytest.raises(ValueError, match="has 2 records, expected 3"):
            generator._validate_generated_file(file_path, 3)

    def test_validate_generated_file_wrong_record_length(
        self, generator, temp_output_dir
    ):
        """Test validation fails with wrong record length."""
        file_path = Path(temp_output_dir) / "test.dat"

        with open(file_path, "w") as f:
            f.write("A" * 100)  # Wrong length

        with pytest.raises(ValueError, match="length is 100, expected 131"):
            generator._validate_generated_file(file_path, 1)

    def test_validate_generated_file_empty_lines_ignored(
        self, generator, temp_output_dir
    ):
        """Test validation ignores empty lines."""
        file_path = Path(temp_output_dir) / "test.dat"

        with open(file_path, "w") as f:
            f.write("A" * 131 + "\n")
            f.write("\n")  # Empty line
            f.write("B" * 131)

        generator._validate_generated_file(file_path, 2)


class TestGetNextSequenceNumber:
    """Test sequence number generation."""

    def test_get_next_sequence_number_first_file(self, generator):
        """Test sequence number for first file."""
        seq = generator._get_next_sequence_number("H8879")
        assert seq == 1

    def test_get_next_sequence_number_existing_files(self, generator, temp_output_dir):
        """Test sequence number with existing files."""
        # Create existing files
        Path(temp_output_dir, "P.PRV_SPEC.20240101.T120000.H8879.00000001.dat").touch()
        Path(temp_output_dir, "P.PRV_SPEC.20240101.T130000.H8879.00000002.dat").touch()

        seq = generator._get_next_sequence_number("H8879")
        assert seq == 3

    def test_get_next_sequence_number_test_mode(self, generator, temp_output_dir):
        """Test sequence number for test files."""
        Path(temp_output_dir, "T.PRV_SPEC.20240101.T120000.H8879.00000001.dat").touch()

        seq = generator._get_next_sequence_number("H8879", is_test=True)
        assert seq == 2

    def test_get_next_sequence_number_s3_mode(self, s3_generator):
        """Test sequence number in S3-only mode uses timestamp."""
        seq = s3_generator._get_next_sequence_number("H8879")
        # Should return a number (based on current time)
        assert isinstance(seq, int)
        assert seq > 0

    def test_get_next_sequence_number_invalid_filenames(
        self, generator, temp_output_dir
    ):
        """Test handling of invalid filename formats."""
        # Create file with invalid format
        Path(temp_output_dir, "invalid_file.dat").touch()

        seq = generator._get_next_sequence_number("H8879")
        assert seq == 1  # Should ignore invalid files


class TestExtractPlanNameFromRecord:
    """Test plan name extraction."""

    def test_extract_plan_name_from_record(self, generator):
        """Test extracting plan name from record."""
        specialty_data = {"contract_id": "H8879", "specialty_code": "1012"}
        plan_name = generator._extract_plan_name_from_record(specialty_data)
        assert plan_name == "H8879"

    def test_extract_plan_name_missing(self, generator):
        """Test default plan name when missing."""
        specialty_data = {"specialty_code": "1012"}
        plan_name = generator._extract_plan_name_from_record(specialty_data)
        assert plan_name == "H8879"

    def test_extract_plan_name_empty_string(self, generator):
        """Test handling empty string contract ID."""
        specialty_data = {"contract_id": "", "specialty_code": "1012"}
        plan_name = generator._extract_plan_name_from_record(specialty_data)
        assert plan_name == "H8879"

    def test_extract_plan_name_special_characters(self, generator):
        """Test cleaning special characters in plan name."""
        specialty_data = {"contract_id": "H@88#79", "specialty_code": "1012"}
        plan_name = generator._extract_plan_name_from_record(specialty_data)
        assert "@" not in plan_name
        assert "#" not in plan_name


class TestCleanupTempFile:
    """Test temporary file cleanup."""

    def test_cleanup_temp_file_s3_mode(self, s3_generator):
        """Test cleanup in S3-only mode."""
        # Create temp file
        with tempfile.NamedTemporaryFile(delete=False) as tf:
            temp_path = tf.name

        s3_generator.cleanup_temp_file(temp_path)
        assert not Path(temp_path).exists()

    def test_cleanup_temp_file_not_s3_mode(self, generator, temp_output_dir):
        """Test cleanup is skipped when not in S3 mode."""
        test_file = Path(temp_output_dir) / "test.dat"
        test_file.touch()

        generator.cleanup_temp_file(str(test_file))
        # File should still exist
        assert test_file.exists()

    def test_cleanup_temp_file_nonexistent(self, s3_generator):
        """Test cleanup of nonexistent file doesn't error."""
        # Should not raise exception
        s3_generator.cleanup_temp_file("/nonexistent/file.dat")

    def test_cleanup_temp_file_permission_error(self, s3_generator):
        """Test handling permission error during cleanup."""
        with tempfile.NamedTemporaryFile(delete=False) as tf:
            temp_path = tf.name

        with patch("pathlib.Path.unlink", side_effect=PermissionError("Cannot delete")):
            # Should log warning but not raise
            s3_generator.cleanup_temp_file(temp_path)


class TestIntegrationScenarios:
    """Test complete integration scenarios."""

    def test_end_to_end_file_generation(self, generator, sample_specialty_records):
        """Test complete end-to-end file generation."""
        filename, file_path = generator.generate_specialty_file(
            sample_specialty_records, plan_name="H8879", is_test=False
        )

        # Verify file exists
        assert Path(file_path).exists()

        # Verify filename format
        assert filename.startswith("P.PRV_SPEC.")
        assert filename.endswith(".dat")

        # Verify file content
        with open(file_path, "r", encoding="ascii") as f:
            content = f.read()
            lines = [l for l in content.split("\n") if l.strip()]

            # Should have 3 unique records
            assert len(lines) == 3

            # Each line should be exactly 131 characters
            for line in lines:
                assert len(line) == 131

    def test_multiple_file_generation_sequence(
        self, generator, sample_specialty_records
    ):
        """Test generating multiple files increments sequence."""
        # Generate first file
        filename1, _ = generator.generate_specialty_file(sample_specialty_records)

        # Generate second file
        filename2, _ = generator.generate_specialty_file(sample_specialty_records)

        # Extract sequence numbers
        seq1 = int(filename1.split(".")[-2])
        seq2 = int(filename2.split(".")[-2])

        assert seq2 == seq1 + 1
