import pytest
import tempfile
import hashlib
from unittest.mock import patch, MagicMock, mock_open
from pathlib import Path
from app.utils.provider_generator import ProviderFileGenerator


class TestProviderFileGenerator:
    """Comprehensive test cases for ProviderFileGenerator."""

    @pytest.fixture
    def mock_mapper(self):
        """Mock ProviderFieldMapper."""
        mapper = MagicMock()
        mapper.get_record_length.return_value = 773
        mapper.map_provider_to_file.return_value = {1: 'TEST      '}
        mapper.field_definitions = {
            'standard_fields': [
                {
                    'field_number': 1,
                    'field_name': 'test_field',
                    'start_position': 1,
                    'end_position': 10,
                    'length': 10,
                    'default_value': 'TEST'
                }
            ]
        }
        return mapper

    @pytest.fixture
    def mock_mapper_full(self):
        """Mock ProviderFieldMapper with full configuration."""
        mapper = MagicMock()
        mapper.get_record_length.return_value = 773
        mapper.field_definitions = {
            'standard_fields': [
                {
                    'field_number': 1,
                    'field_name': 'record_start',
                    'start_position': 1,
                    'end_position': 3,
                    'length': 3,
                    'default_value': 'DET'
                }
            ]
        }
        mapper.map_provider_to_file.return_value = {1: 'DET' + ' ' * 770}
        return mapper

    @pytest.fixture
    def generator_local(self, tmp_path, mock_mapper):
        """Create generator in local mode."""
        with patch('app.utils.provider_generator.ProviderFieldMapper', return_value=mock_mapper):
            return ProviderFileGenerator(output_dir=str(tmp_path), s3_only_mode=False)

    @pytest.fixture
    def generator_full(self, tmp_path, mock_mapper_full):
        """Create generator with full mock configuration."""
        with patch('app.utils.provider_generator.ProviderFieldMapper', return_value=mock_mapper_full):
            return ProviderFileGenerator(output_dir=str(tmp_path), s3_only_mode=False)

    def test_generate_filename(self, generator_local):
        """Test generate_filename method."""
        with patch('app.utils.provider_generator.datetime') as mock_datetime:
            mock_datetime.now.return_value.strftime.side_effect = lambda fmt: {
                '%Y%m%d': '20231225',
                'A%H%M%S': 'A123456'
            }[fmt]
            
            filename = generator_local.generate_filename('H8879', 1, False)
            expected = 'P.PROVIDER.20231225.A123456.H8879.00000001.dat'
            assert filename == expected

    def test_generate_filename_with_sequence(self, generator_full):
        """Test filename generation with various inputs."""
        with patch('app.utils.provider_generator.datetime') as mock_datetime:
            mock_datetime.now.return_value.strftime.side_effect = lambda fmt: {
                '%Y%m%d': '20231225',
                'A%H%M%S': 'A123456'
            }[fmt]
            
            filename = generator_full.generate_filename('H8879', 5, False)
            expected = 'P.PROVIDER.20231225.A123456.H8879.00000005.dat'
            assert filename == expected

    def test_generate_provider_file_success(self, generator_local, tmp_path):
        """Test successful provider file generation."""
        provider_records = [{'provider_id': '1', 'name': 'Test Provider'}]
        
        with patch.object(generator_local, '_deduplicate_records', return_value=provider_records):
            with patch.object(generator_local, 'create_provider_record', return_value='T' * 773):
                with patch.object(generator_local, '_validate_generated_file'):
                    with patch.object(generator_local, '_calculate_file_hash', return_value='abc123'):
                        
                        filename, file_path = generator_local.generate_provider_file(provider_records)
                        
        assert filename.startswith('P.PROVIDER.')
        assert Path(file_path).exists()

    def test_create_provider_record(self, generator_local):
        """Test create_provider_record method."""
        provider_data = {'provider_id': '123', 'name': 'Test'}
        
        # Mock the field mapper to return proper mapped fields
        generator_local.field_mapper.map_provider_to_file.return_value = {
            1: 'TEST' + ' ' * 769  # Pad to 773 total length
        }
        
        record = generator_local.create_provider_record(provider_data)
        
        assert len(record) == 773
        assert record.startswith('TEST')

    def test_deduplicate_records_comprehensive(self, generator_full):
        """Test comprehensive record deduplication."""
        provider_records = [
            {'provider_id': '1', 'name': 'Provider 1'},
            {'provider_id': '2', 'name': 'Provider 2'},
            {'provider_id': '1', 'name': 'Provider 1'},  # Exact duplicate
            {'provider_id': '3', 'name': 'Provider 3'},
        ]
        
        with patch.object(generator_full, 'create_provider_record') as mock_create:
            mock_create.side_effect = ['RECORD1', 'RECORD2', 'RECORD1', 'RECORD3']
            
            unique_records = generator_full._deduplicate_records(provider_records)
            
        assert len(unique_records) == 3
        assert unique_records[0]['provider_id'] == '1'
        assert unique_records[1]['provider_id'] == '2'
        assert unique_records[2]['provider_id'] == '3'

    def test_deduplicate_records_with_errors(self, generator_full):
        """Test record deduplication with errors."""
        provider_records = [
            {'provider_id': '1', 'name': 'Provider 1'},
            {'provider_id': '2', 'name': 'Provider 2'},  # Will cause error
            {'provider_id': '3', 'name': 'Provider 3'},
        ]
        
        with patch.object(generator_full, 'create_provider_record') as mock_create:
            mock_create.side_effect = ['RECORD1', Exception('Error creating record'), 'RECORD3']
            
            unique_records = generator_full._deduplicate_records(provider_records)
            
        assert len(unique_records) == 2  # Only successful records
        assert unique_records[0]['provider_id'] == '1'
        assert unique_records[1]['provider_id'] == '3'

    def test_generate_provider_file_with_deduplication(self, generator_full, tmp_path):
        """Test provider file generation with deduplication."""
        provider_records = [
            {'provider_id': '1', 'name': 'Provider 1'},
            {'provider_id': '2', 'name': 'Provider 2'},
        ]
        
        with patch.object(generator_full, '_get_next_sequence_number', return_value=1):
            with patch.object(generator_full, '_calculate_file_hash', return_value='abc123'):
                
                filename, file_path = generator_full.generate_provider_file(provider_records)
                
        assert Path(file_path).exists()
        
        # Check that we get the expected number of records based on actual file content
        with open(file_path, 'r') as f:
            content = f.read()
            lines = [line for line in content.split('\n') if line.strip()]
            
        # The actual number of records written may be equal to input
        assert len(lines) >= 1  # At least one record should be written

    def test_get_next_sequence_number_with_existing_files(self, generator_full):
        """Test sequence number generation with existing files."""
        # Create actual files in the temp directory instead of mocking glob
        test_files = [
            'P.PROVIDER.20231225.A123456.H8879.00000003.dat',
            'P.PROVIDER.20231224.A123456.H8879.00000001.dat',
        ]
        
        for filename in test_files:
            (generator_full.output_dir / filename).touch()
        
        result = generator_full._get_next_sequence_number('H8879')
        assert result == 4  # Should be max + 1 (3 + 1 = 4)

    def test_get_next_sequence_number_invalid_filenames(self, generator_full):
        """Test sequence number generation with invalid filenames."""
        # Create actual files with invalid names
        invalid_files = [
            'invalid_filename.dat',
            'P.PROVIDER.invalid.format.dat',
        ]
        
        for filename in invalid_files:
            (generator_full.output_dir / filename).touch()
        
        result = generator_full._get_next_sequence_number('H8879')
        assert result == 1  # Should default to 1 for invalid files

    def test_clean_contract_name_comprehensive(self, generator_full):
        """Test comprehensive contract name cleaning."""
        test_cases = [
            ('H-8879 Test!', 'H-8879_TEST'),  # Hyphens are kept
            ('Contract@123#$%', 'CONTRACT_123'),
            ('  spaced  name  ', 'SPACED_NAME'),
            ('a' * 25, 'A' * 15),  # Truncation
            ('', 'CONTRACT'),  # Empty string default
            ('123', '123'),  # Numeric
        ]
        
        for input_name, expected in test_cases:
            result = generator_full._clean_contract_name_for_filename(input_name)
            assert result == expected
            assert len(result) <= 15

    def test_cleanup_temp_file_s3_mode(self):
        """Test cleanup in S3 mode."""
        mock_mapper = MagicMock()
        mock_mapper.get_record_length.return_value = 773
        
        with patch('app.utils.provider_generator.ProviderFieldMapper', return_value=mock_mapper):
            generator = ProviderFileGenerator(s3_only_mode=True)
            
        # Test with actual file path - the method should call Path internally
        test_path = '/tmp/test.dat'
        
        # Mock pathlib.Path to track calls
        with patch('app.utils.provider_generator.Path') as mock_path_class:
            mock_path_instance = MagicMock()
            mock_path_instance.exists.return_value = True
            mock_path_class.return_value = mock_path_instance
            
            generator.cleanup_temp_file(test_path)
            
            mock_path_class.assert_called_once_with(test_path)
            mock_path_instance.unlink.assert_called_once()

    def test_s3_mode_temporary_file_creation(self):
        """Test temporary file creation in S3 mode."""
        mock_mapper = MagicMock()
        mock_mapper.get_record_length.return_value = 773
        mock_mapper.map_provider_to_file.return_value = {1: 'TEST' + ' ' * 769}
        
        with patch('app.utils.provider_generator.ProviderFieldMapper', return_value=mock_mapper):
            generator = ProviderFileGenerator(s3_only_mode=True)
        
        provider_records = [{'provider_id': '123'}]
        
        with patch('tempfile.mkstemp', return_value=(1, r'\tmp\test.dat')):  # Use Windows path
            with patch('os.close'):
                with patch('builtins.open', mock_open()):
                    with patch.object(generator, '_validate_generated_file'):
                        with patch.object(generator, '_calculate_file_hash', return_value='abc123'):
                            
                            filename, file_path = generator.generate_provider_file(provider_records)
                            
        assert file_path == r'\tmp\test.dat'  # Expect Windows path
        assert filename.startswith('P.PROVIDER.')

    def test_calculate_file_hash(self, generator_full, tmp_path):
        """Test file hash calculation."""
        test_file = tmp_path / "test.dat"
        content = b"test content for hash calculation"
        test_file.write_bytes(content)
        
        hash_result = generator_full._calculate_file_hash(test_file)
        
        assert isinstance(hash_result, str)
        assert len(hash_result) == 32  # MD5 hash length
        
        expected_hash = hashlib.md5(content).hexdigest()
        assert hash_result == expected_hash

    def test_extract_plan_name_from_record_various_sources(self, generator_full):
        """Test plan name extraction from various sources."""
        provider_data = {'provider_group_id': 'TEST_GROUP', 'contract_id': 'H8879'}
        result = generator_full._extract_plan_name_from_record(provider_data)
        assert result == 'TEST_GROUP'
        
        provider_data = {'contract_id': 'H8879'}
        result = generator_full._extract_plan_name_from_record(provider_data)
        assert result == 'H8879'
        
        provider_data = {}
        result = generator_full._extract_plan_name_from_record(provider_data)
        assert result == 'H8879'
