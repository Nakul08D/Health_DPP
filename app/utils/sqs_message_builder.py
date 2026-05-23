"""
SQS Message Builder - Utility to create properly formatted SQS messages for job triggering.
"""
import json
import uuid
from datetime import datetime
from typing import Dict, Any, Optional


class SQSMessageBuilder:
    """Builder class for creating SQS job messages."""

    @staticmethod
    def build_sftp_ingestion_message(job_id: Optional[str] = None) -> Dict[str, Any]:
        """Build message for SFTP ingestion job."""
        return SQSMessageBuilder._build_base_message(
            job_type='sftp_ingestion',
            job_id=job_id,
            description='Trigger SFTP ingestion job'
        )

    @staticmethod
    def build_sftp_vendor_ingestion_message(vendor_name: str, job_id: Optional[str] = None) -> Dict[str, Any]:
        """Build message for vendor-specific SFTP ingestion job."""
        return SQSMessageBuilder._build_base_message(
            job_type='sftp_vendor_ingestion',
            job_id=job_id,
            parameters={'vendor_name': vendor_name},
            description=f'Trigger SFTP ingestion for vendor: {vendor_name}'
        )

    @staticmethod
    def build_mea_reveleer_export_message(job_id: Optional[str] = None) -> Dict[str, Any]:
        """Build message for MEA Reveleer export job."""
        return SQSMessageBuilder._build_base_message(
            job_type='mea_reveleer_export',
            job_id=job_id,
            description='Trigger MEA Reveleer export job'
        )

    @staticmethod
    def build_avesis_edi_export_message(job_id: Optional[str] = None) -> Dict[str, Any]:
        """Build message for Avesis EDI export job."""
        return SQSMessageBuilder._build_base_message(
            job_type='avesis_edi_export',
            job_id=job_id,
            description='Trigger Avesis EDI export job'
        )

    @staticmethod
    def build_papa_eligibility_export_message(job_id: Optional[str] = None) -> Dict[str, Any]:
        """Build message for Papa eligibility export job."""
        return SQSMessageBuilder._build_base_message(
            job_type='papa_eligibility_export',
            job_id=job_id,
            description='Trigger Papa eligibility export job'
        )

    @staticmethod
    def build_capitalrx_eligibility_export_message(job_id: Optional[str] = None) -> Dict[str, Any]:
        """Build message for CapitalRX eligibility export job."""
        return SQSMessageBuilder._build_base_message(
            job_type='capitalrx_eligibility_export',
            job_id=job_id,
            description='Trigger CapitalRX eligibility export job'
        )

    @staticmethod
    def build_cervey_eligibility_export_message(
        job_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Build message for Cervey eligibility export job.

        Args:
            job_id: Optional job identifier

        Returns:
            SQS message dictionary
        """
        return SQSMessageBuilder._build_base_message(
            job_type='cervey_eligibility_export',
            job_id=job_id,
            parameters={},
            description='Trigger Cervey eligibility export job'
        )

    @staticmethod
    def build_akos_eligibility_export_message(
        job_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Build message for AKOS eligibility export job.

        Args:
            job_id: Optional job identifier

        Returns:
            SQS message dictionary
        """
        return SQSMessageBuilder._build_base_message(
            job_type='akos_eligibility_export',
            job_id=job_id,
            parameters={},
            description='Trigger AKOS eligibility export job'
        )

    @staticmethod
    def build_nations_benefit_eligibility_export_message(
        group_id: str = 'HMH8879',
        api_params: Optional[Dict] = None,
        output_dir: Optional[str] = None,
        job_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Build message for Nations Benefit eligibility export job."""
        parameters = {'group_id': group_id}

        if api_params:
            parameters['api_params'] = api_params
        if output_dir:
            parameters['output_dir'] = output_dir

        return SQSMessageBuilder._build_base_message(
            job_type='nations_benefit_eligibility_export',
            job_id=job_id,
            parameters=parameters,
            description=f'Trigger Nations Benefit eligibility export for group: {group_id}'
        )

    @staticmethod
    def build_sds_eligibility_export_message(
        api_params: Optional[Dict] = None,
        job_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Build message for SDS eligibility export job.

        Args:
            api_params: Optional API parameters for filtering data
            job_id: Optional job identifier

        Returns:
            SQS message dictionary
        """
        parameters = {}

        if api_params:
            parameters['api_params'] = api_params

        return SQSMessageBuilder._build_base_message(
            job_type='sds_eligibility_export',
            job_id=job_id,
            parameters=parameters,
            description='Trigger SDS eligibility export job'
        )

    @staticmethod
    def build_cms_directory_pdf_generation_message(
        upload_to_s3: bool = True,
        job_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Build message for CMS Provider Directory PDF generation job."""
        parameters = {
            'upload_to_s3': upload_to_s3
        }

        return SQSMessageBuilder._build_base_message(
            job_type='cms_directory_pdf_daily_generation',
            job_id=job_id,
            parameters=parameters,
            description='Trigger CMS Provider Directory PDF generation'
        )

    @staticmethod
    def build_cigna_claims_export_message(
        paid_date_from: Optional[str] = None,
        paid_date_to: Optional[str] = None,
        group_id: Optional[str] = None,
        job_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Build message for Cigna Claims export job.

        Args:
            paid_date_from: Start date for paid claims (YYYY-MM-DD). If None, uses prior month.
            paid_date_to: End date for paid claims (YYYY-MM-DD). If None, uses prior month.
            group_id: Optional group ID to filter claims.
            job_id: Optional custom job ID.

        Returns:
            SQS message dictionary for Cigna Claims export job.
        """
        parameters = {}

        if paid_date_from:
            parameters['paid_date_from'] = paid_date_from
        if paid_date_to:
            parameters['paid_date_to'] = paid_date_to
        if group_id:
            parameters['group_id'] = group_id

        description = 'Trigger Cigna Claims export job'
        if paid_date_from and paid_date_to:
            description += f' for period {paid_date_from} to {paid_date_to}'
        if group_id:
            description += f' (group: {group_id})'

        return SQSMessageBuilder._build_base_message(
            job_type='cigna_claims_export',
            job_id=job_id,
            parameters=parameters,
            description=description
        )

    @staticmethod
    def build_edi_processing_message(
        vendor: str,
        edi_type: str,
        s3_bucket: Optional[str] = None,
        max_workers: int = 5,
        batch_size: Optional[int] = None,
        single_transaction_set: bool = False,
        api_params: Optional[Dict] = None,
        # Command-line style parameters
        page: Optional[int] = None,
        limit: Optional[int] = None,
        status: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        job_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Build message for EDI processing job."""
        parameters = {
            'vendor': vendor,
            'edi_type': edi_type,
            'max_workers': max_workers,
            'single_transaction_set': single_transaction_set
        }
        
        if s3_bucket:
            parameters['s3_bucket'] = s3_bucket
        if batch_size:
            parameters['batch_size'] = batch_size
        if api_params:
            parameters['api_params'] = api_params
        
        # Add command-line style parameters
        if page:
            parameters['page'] = page
        if limit:
            parameters['limit'] = limit
        if status:
            parameters['status'] = status
        if date_from:
            parameters['date_from'] = date_from
        if date_to:
            parameters['date_to'] = date_to
            
        return SQSMessageBuilder._build_base_message(
            job_type='edi_processing',
            job_id=job_id,
            parameters=parameters,
            description=f'Trigger EDI processing: {vendor} {edi_type}'
        )

    @staticmethod
    def _build_base_message(
        job_type: str,
        job_id: Optional[str] = None,
        parameters: Optional[Dict] = None,
        description: Optional[str] = None
    ) -> Dict[str, Any]:
        """Build base SQS message structure."""
        if not job_id:
            job_id = f"{job_type}_{uuid.uuid4().hex[:8]}"
            
        message = {
            'job_type': job_type,
            'job_id': job_id,
            'timestamp': datetime.now().isoformat(),
            'parameters': parameters or {}
        }
        
        if description:
            message['description'] = description
            
        return message

    @staticmethod
    def to_sqs_message_body(message: Dict[str, Any]) -> str:
        """Convert message dict to JSON string for SQS."""
        return json.dumps(message, indent=2)

    @staticmethod
    def get_available_job_types() -> list:
        """Get list of available job types."""
        return [
            'sftp_ingestion',
            'sftp_vendor_ingestion',
            'connecture_hourly_ingestion',
            'reveleerlishist_ingestion',
            'mea_reveleer_export',
            'avesis_edi_export',
            'papa_eligibility_export',
            'cervey_eligibility_export',
            'capitalrx_eligibility_export',
            'akos_eligibility_export',
            'nations_benefit_eligibility_export',
            'sds_eligibility_export',
            'cigna_claims_export',
            'cms_directory_pdf_daily_generation',
            'edi_processing'
        ]


# Example usage
if __name__ == "__main__":
    # Example: Create a Papa eligibility export message
    message = SQSMessageBuilder.build_papa_eligibility_export_message()
    print("Papa Eligibility Export Message:")
    print(SQSMessageBuilder.to_sqs_message_body(message))

    # Example: Create a Cervey eligibility export message
    cervey_message = SQSMessageBuilder.build_cervey_eligibility_export_message()
    print("\nCervey Eligibility Export Message:")
    print(SQSMessageBuilder.to_sqs_message_body(cervey_message))

    # Example: Create a CMS Directory PDF generation message
    cms_message = SQSMessageBuilder.build_cms_directory_pdf_generation_message(
        upload_to_s3=True
    )
    print("\nCMS Directory PDF Generation Message:")
    print(SQSMessageBuilder.to_sqs_message_body(cms_message))

    # Example: Create an EDI processing message
    edi_message = SQSMessageBuilder.build_edi_processing_message(
        vendor='reveleer',
        edi_type='837P',
        batch_size=10,
        api_params={'page': 1, 'limit': 100}
    )
    print("\nEDI Processing Message:")
    print(SQSMessageBuilder.to_sqs_message_body(edi_message))

    # Example: Create an EDI processing message with filtering parameters
    edi_message = SQSMessageBuilder.build_edi_processing_message(
        vendor='reveleer',
        edi_type='837P',
        batch_size=10,
        page=1,
        limit=100,
        status='active',
        date_from='2024-11-01',
        date_to='2024-11-30',
        api_params={'additional_filter': 'value'}
    )
    print("\nEDI Processing Message with Filters:")
    print(SQSMessageBuilder.to_sqs_message_body(edi_message))
