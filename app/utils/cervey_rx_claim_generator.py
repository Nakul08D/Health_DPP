import os
from typing import Optional
from datetime import datetime
from app.utils.base_generator import BaseGenerator


class CerveyRxClaimGenerator(BaseGenerator):
    """
    Cervey RX Claim Generator.

    Generates outbound TPA RX claim files in tab-delimited TXT format.
    File naming convention: RXCLAIMS_<YYYYMMDD>_<Count>.txt
    Count auto-increments if a file for that date already exists in the output directory.
    """

    def __init__(self, layout_path: Optional[str] = None):
        super().__init__(
            layout_path or "app/config/cervey_rx_claim_layout.json"
        )
        self.layout["fileFormat"] = "txt"
        self.layout["fileExtension"] = ".txt"
        self.layout["delimiter"] = "\t"

    def generate_filename(
        self,
        date_str: Optional[str] = None,
        timestamp_str: Optional[str] = None,
        output_dir: Optional[str] = None,
    ) -> str:
        """
        Generate filename following Cervey convention: RXCLAIMS_<YYYYMMDD>_<Count>.txt

        Count starts at 1 and auto-increments if a file for that date already exists.
        """
        date_str = date_str or datetime.now().strftime("%Y%m%d")
        extension = self.layout.get("fileExtension", ".txt")

        count = 1
        if output_dir and os.path.isdir(output_dir):
            while os.path.exists(os.path.join(output_dir, f"RXCLAIMS_{date_str}_{count}{extension}")):
                count += 1

        return f"RXCLAIMS_{date_str}_{count}{extension}"
