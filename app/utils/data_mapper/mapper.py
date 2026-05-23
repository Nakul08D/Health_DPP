# app/utils/data_mapper/mapper.py

import json
from typing import Any, Dict

class Mapper:
    @staticmethod
    def map(raw: Any) -> Dict[str, Any]:
        """
        Turn the raw API response (dict or JSON string) into a clean
        context dict for rendering the 837I template.
        
        - If you pass in a JSON string, it's loaded.
        - All None values become empty strings.
        - Lists and nested dicts are traversed.
        """
        # 1) If it's a string, try to parse JSON
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError as e:
                raise ValueError(f"Invalid JSON passed to mapper: {e}")

        def _clean(obj: Any) -> Any:
            # Recursively replace None->"" in dicts/lists
            if isinstance(obj, dict):
                return {k: _clean(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [_clean(v) for v in obj]
            if obj is None:
                return ""
            return obj

        if not isinstance(raw, dict):
            raise ValueError("Expected a dict or JSON-string for 837I mapping")
        
        return _clean(raw)
