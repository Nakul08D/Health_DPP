"""
NOMI Payment File Generator

This module generates NOMI payment files with multiple record types:
- HDR: Header record
- PAY: Payment record
- EOB: Explanation of Benefits record
- CLP: Claim-level payment details
- SVC: Service line details
- ADJ: Adjustment records
- DED: Deductible information (optional)
- TRL: Trailer record with totals
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class NomiPaymentGenerator:
    """Generator for NOMI payment files"""

    def __init__(self, layout_path: Optional[str] = None):
        """
        Initialize NOMI payment generator.

        Args:
            layout_path: Path to layout configuration file
        """
        self.layout_path = layout_path or os.path.join(
            os.path.dirname(__file__), '..', 'config', 'nomi_payment_layout.json'
        )
        self.layout = self._load_layout()
        self.delimiter = self.layout.get('delimiter', '*')

    def _load_layout(self) -> Dict[str, Any]:
        """Load the NOMI payment layout configuration"""
        try:
            with open(self.layout_path, 'r', encoding='utf-8') as f:
                layout = json.load(f)
            logger.info(f"Loaded NOMI payment layout: {self.layout_path}")
            return layout
        except FileNotFoundError:
            logger.error(f"Layout file not found: {self.layout_path}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in layout file: {e}")
            raise

    def generate_filename(self, sender_id: str = None, date_str: str = None,
                         time_str: str = None, sequence: str = "001") -> str:
        """
        Generate filename according to NOMI convention.

        Args:
            sender_id: Sender ID (default from layout)
            date_str: Date string in YYYYMMDD format
            time_str: Time string in HHMMSS format
            sequence: Sequence number (default: "001")

        Returns:
            Generated filename
        """
        now = datetime.now()
        sender_id = sender_id or self.layout.get('defaults', {}).get('SENDER_ID', 'TPA0001')
        date_str = date_str or now.strftime("%Y%m%d")
        time_str = time_str or now.strftime("%H%M%S")

        template = self.layout.get('fileNameTemplate', '{sender_id}_{date}_{time}_{sequence}')
        extension = self.layout.get('fileExtension', '.txt')

        filename = template.format(
            sender_id=sender_id,
            date=date_str,
            time=time_str,
            sequence=sequence
        )
        return f"{filename}{extension}"

    def _format_record(self, record_type: str, data: Dict[str, Any]) -> str:
        """
        Format a single record according to NOMI specification.

        Args:
            record_type: Type of record (HDR, PAY, EOB, CLP, SVC, ADJ, DED, TRL)
            data: Record data

        Returns:
            Formatted record string
        """
        record_types = self.layout.get('record_types', {})
        if record_type not in record_types:
            raise ValueError(f"Unknown record type: {record_type}")

        fields = record_types[record_type]['fields']
        values = []

        for field in fields:
            value = data.get(field, '')
            # Convert None to empty string
            if value is None:
                value = ''
            values.append(str(value))

        return self.delimiter.join(values)

    def _create_header_record(self, file_date: str, file_time: str,
                             total_records: int, file_id: str) -> str:
        """Create HDR (Header) record"""
        defaults = self.layout.get('defaults', {})

        hdr_data = {
            'RECORD_TYPE': 'HDR',
            'FILE_ID': file_id,
            'FILE_DATE': file_date,
            'FILE_TIME': file_time,
            'SENDER_ID': defaults.get('SENDER_ID', 'TPA0001'),
            'SENDER_NAME': defaults.get('SENDER_NAME', 'Example TPA Inc'),
            'RECEIVER_ID': defaults.get('RECEIVER_ID', '1NOMI'),
            'FILE_VERSION': defaults.get('FILE_VERSION', '1.3'),
            'TEST_INDICATOR': defaults.get('TEST_INDICATOR', 'T'),
            'TOTAL_RECORDS': str(total_records)
        }

        return self._format_record('HDR', hdr_data)

    def _create_trailer_record(self, total_records: int, total_claims: int,
                               total_services: int, total_billed: int,
                               total_allowed: int, total_paid: int) -> str:
        """Create TRL (Trailer) record"""
        trl_data = {
            'RECORD_TYPE': 'TRL',
            'TOTAL_RECORDS': str(total_records),
            'TOTAL_CLAIMS': str(total_claims),
            'TOTAL_SERVICES': str(total_services),
            'TOTAL_BILLED': str(total_billed),
            'TOTAL_ALLOWED': str(total_allowed),
            'TOTAL_PAID': str(total_paid)
        }

        return self._format_record('TRL', trl_data)

    def generate_file(self, payment_data: List[Dict[str, Any]], output_path: str) -> Dict[str, Any]:
        """
        Generate NOMI payment file from payment data.

        Args:
            payment_data: List of payment records from API
            output_path: Output file path

        Returns:
            Dictionary with generation results
        """
        try:
            # Ensure output directory exists
            output_dir = os.path.dirname(output_path)
            if output_dir:
                Path(output_dir).mkdir(parents=True, exist_ok=True)

            # Generate file metadata
            now = datetime.now()
            file_date = now.strftime("%Y%m%d")
            file_time = now.strftime("%H%M%S")
            file_id = f"{self.layout.get('defaults', {}).get('SENDER_ID', 'TPA0001')}_{file_date}_{file_time}_001"

            # Process records and calculate totals
            records = []
            total_claims = 0
            total_services = 0
            total_billed = 0
            total_allowed = 0
            total_paid = 0

            for record in payment_data:
                record_type = record.get('RECORD_TYPE', '')

                if record_type == 'HDR' or record_type == 'TRL':
                    # Skip HDR and TRL from input data - we'll generate them
                    continue

                # Format and add the record
                formatted_record = self._format_record(record_type, record)
                records.append(formatted_record)

                # Update totals
                if record_type == 'CLP':
                    total_claims += 1
                    total_billed += int(record.get('TOTAL_BILLED_AMOUNT', 0) or 0)
                    total_allowed += int(record.get('TOTAL_ALLOWED_AMOUNT', 0) or 0)
                    total_paid += int(record.get('TOTAL_PAYMENT_AMOUNT', 0) or 0)
                elif record_type == 'SVC':
                    total_services += 1

            # Calculate total records (including HDR and TRL)
            total_records = len(records) + 2

            # Create header and trailer
            header = self._create_header_record(file_date, file_time, total_records, file_id)
            trailer = self._create_trailer_record(total_records, total_claims, total_services,
                                                  total_billed, total_allowed, total_paid)

            # Write file
            with open(output_path, 'w', encoding='utf-8') as f:
                # Write header
                f.write(header + '\n')

                # Write all records
                for record in records:
                    f.write(record + '\n')

                # Write trailer
                f.write(trailer + '\n')

            logger.info(f"Successfully generated NOMI payment file: {output_path}")
            logger.info(f"Total records: {total_records}, Claims: {total_claims}, Services: {total_services}")

            return {
                'success': True,
                'filename': os.path.basename(output_path),
                'file_path': output_path,
                'total_records': total_records,
                'total_claims': total_claims,
                'total_services': total_services,
                'total_billed': total_billed,
                'total_allowed': total_allowed,
                'total_paid': total_paid
            }

        except Exception as e:
            logger.error(f"Error generating NOMI payment file: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e)
            }

