from typing import Any, Dict, Optional
from app.utils.base_generator import BaseGenerator


class CerveyAccumulatorGenerator(BaseGenerator):
    """
    Cervey Accumulator Generator.

    Thin wrapper around BaseGenerator.
    """

    def __init__(self, layout_path: Optional[str] = None):
        super().__init__(
            layout_path
            or "app/config/cervey_accumulator_layout.json"
        )
        self.layout["fileFormat"] = "xlsx"
        self.layout["fileExtension"] = ".xlsx"

    @staticmethod
    def _normalize_cardholder_id(cardholder_id: Any) -> Any:
        if cardholder_id is None:
            return cardholder_id

        cardholder_id_str = str(cardholder_id).strip()
        if len(cardholder_id_str) == 11:
            return cardholder_id_str[:-2]

        return cardholder_id_str

    @staticmethod
    def _normalize_relationship(value: Any) -> str:
        relationship = str(value or "").strip()
        if relationship == "01":
            return "1"
        if relationship == "02":
            return "2"
        return "3"

    def _map_record(self, source: Dict[str, Any]) -> Dict[str, Any]:
        normalized_source = dict(source)
        normalized_source["Cardholder ID"] = self._normalize_cardholder_id(
            source.get("Cardholder ID")
        )
        normalized_source["Relationship"] = self._normalize_relationship(
            source.get("Relationship")
        )
        return super()._map_record(normalized_source)
