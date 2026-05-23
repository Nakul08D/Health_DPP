# tests/test_mapper.py

import unittest
import json
from app.utils.data_mapper.mapper import Mapper

class TestMapper(unittest.TestCase):
    def test_map_with_valid_dict(self):
        raw = {
            "a": None,
            "b": {
                "c": "value",
                "d": None
            },
            "e": [1, None, {"f": None, "g": [None, 2]}]
        }
        expected = {
            "a": "",
            "b": {
                "c": "value",
                "d": ""
            },
            "e": [1, "", {"f": "", "g": ["", 2]}]
        }
        result = Mapper.map(raw)
        self.assertEqual(result, expected)

    def test_map_with_empty_dict(self):
        raw = {}
        result = Mapper.map(raw)
        self.assertEqual(result, {})

    def test_map_with_json_string(self):
        raw_obj = {"x": None, "y": [None, {"z": 3}]}
        raw = json.dumps(raw_obj)
        result = Mapper.map(raw)
        self.assertEqual(result, {"x": "", "y": ["", {"z": 3}]})

    def test_map_invalid_json_string_raises(self):
        raw = '{"a": invalid}'
        with self.assertRaises(ValueError) as cm:
            Mapper.map(raw)
        self.assertIn("Invalid JSON passed to mapper", str(cm.exception))

    def test_map_json_string_not_dict_raises(self):
        # JSON string that loads to a list, not a dict
        raw = json.dumps([1, 2, 3])
        with self.assertRaises(ValueError) as cm:
            Mapper.map(raw)
        self.assertIn("Expected a dict or JSON-string", str(cm.exception))

    def test_map_non_str_non_dict_raises(self):
        # Passing a list directly should raise
        raw = [1, 2, 3]
        with self.assertRaises(ValueError) as cm:
            Mapper.map(raw)
        self.assertIn("Expected a dict or JSON-string", str(cm.exception))

if __name__ == "__main__":
    unittest.main()
