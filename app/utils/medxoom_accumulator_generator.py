from typing import Optional
from app.utils.base_generator import BaseGenerator


class MedxoomAccumulatorGenerator(BaseGenerator):
    """
    Medxoom Accumulator Generator.

    Thin wrapper around BaseGenerator.
    All shared logic lives in the base class to avoid Sonar duplication.
    """

    def __init__(self, layout_path: Optional[str] = None):
        super().__init__(
            layout_path
            or "app/config/medxoom_accumulator_layout.json"
        )