import unittest
from unittest.mock import mock_open, patch, call
import builtins

# Let's assume the script is in `app/utils/generate_member_csv.py`
from app.utils.anonymizer.generate_member_csv import raw_data

class TestGenerateMemberCSV(unittest.TestCase):
    @patch("builtins.open", new_callable=mock_open)
    @patch("csv.writer")
    def test_csv_generation(self, mock_csv_writer, mock_open_file):
        # Simulate the writer object
        mock_writer_instance = mock_csv_writer.return_value

        # Split raw data into expected rows
        lines = raw_data.strip().split("\n")
        expected_rows = [line.split("\t") for line in lines]

        # Dynamically import the module (to run its top-level code)
        with patch("builtins.print"):
            import importlib
            import app.utils.anonymizer.generate_member_csv
            importlib.reload(app.utils.anonymizer.generate_member_csv)

        # Ensure open was called with correct args
        mock_open_file.assert_called_once_with("member.csv", "w", newline="", encoding="utf-8")
        # Ensure csv.writer was called with correct delimiter
        mock_csv_writer.assert_called_once_with(mock_open_file(), delimiter="\t")
        # Ensure all rows were written
        mock_writer_instance.writerows.assert_called_once_with(expected_rows)

if __name__ == "__main__":
    unittest.main()
