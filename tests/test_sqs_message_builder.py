"""
Tests for SQS Message Builder utility.
"""
import pytest
import json
from datetime import datetime
from unittest.mock import patch

from app.utils.sqs_message_builder import SQSMessageBuilder


class TestSQSMessageBuilder:
    """Test cases for SQSMessageBuilder class."""

    def test_build_sftp_ingestion_message(self):
        """Test building SFTP ingestion message."""
        message = SQSMessageBuilder.build_sftp_ingestion_message()

        assert message['job_type'] == 'sftp_ingestion'
        assert 'job_id' in message
        assert message['job_id'].startswith('sftp_ingestion_')
        assert 'timestamp' in message
        assert message['parameters'] == {}
        assert message['description'] == 'Trigger SFTP ingestion job'

    def test_build_sftp_ingestion_message_with_custom_job_id(self):
        """Test building SFTP ingestion message with custom job ID."""
        custom_id = 'custom_job_123'
        message = SQSMessageBuilder.build_sftp_ingestion_message(job_id=custom_id)

        assert message['job_id'] == custom_id

    def test_build_sftp_vendor_ingestion_message(self):
        """Test building vendor-specific SFTP ingestion message."""
        vendor_name = 'test_vendor'
        message = SQSMessageBuilder.build_sftp_vendor_ingestion_message(vendor_name)

        assert message['job_type'] == 'sftp_vendor_ingestion'
        assert message['parameters']['vendor_name'] == vendor_name
        assert f'vendor: {vendor_name}' in message['description']

    def test_build_mea_reveleer_export_message(self):
        """Test building MEA Reveleer export message."""
        message = SQSMessageBuilder.build_mea_reveleer_export_message()

        assert message['job_type'] == 'mea_reveleer_export'
        assert 'job_id' in message
        assert message['description'] == 'Trigger MEA Reveleer export job'

    def test_build_avesis_edi_export_message(self):
        """Test building Avesis EDI export message."""
        message = SQSMessageBuilder.build_avesis_edi_export_message()

        assert message['job_type'] == 'avesis_edi_export'
        assert 'job_id' in message
        assert message['description'] == 'Trigger Avesis EDI export job'

    def test_build_papa_eligibility_export_message(self):
        """Test building Papa eligibility export message."""
        message = SQSMessageBuilder.build_papa_eligibility_export_message()

        assert message['job_type'] == 'papa_eligibility_export'
        assert 'job_id' in message
        assert message['description'] == 'Trigger Papa eligibility export job'

    def test_build_capitalrx_eligibility_export_message(self):
        """Test building CapitalRX eligibility export message."""
        message = SQSMessageBuilder.build_capitalrx_eligibility_export_message()

        assert message['job_type'] == 'capitalrx_eligibility_export'
        assert 'job_id' in message
        assert message['description'] == 'Trigger CapitalRX eligibility export job'

    def test_build_akos_eligibility_export_message(self):
        """Test building AKOS eligibility export message."""
        message = SQSMessageBuilder.build_akos_eligibility_export_message()

        assert message['job_type'] == 'akos_eligibility_export'
        assert 'job_id' in message
        assert message['job_id'].startswith('akos_eligibility_export_')
        assert 'timestamp' in message
        assert message['parameters'] == {}
        assert message['description'] == 'Trigger AKOS eligibility export job'

    def test_build_akos_eligibility_export_message_with_custom_job_id(self):
        """Test building AKOS eligibility export message with custom job ID."""
        custom_id = 'akos_custom_job_123'
        message = SQSMessageBuilder.build_akos_eligibility_export_message(job_id=custom_id)

        assert message['job_id'] == custom_id
        assert message['job_type'] == 'akos_eligibility_export'

    def test_build_nations_benefit_eligibility_export_message_default(self):
        """Test building Nations Benefit eligibility export message with defaults."""
        message = SQSMessageBuilder.build_nations_benefit_eligibility_export_message()

        assert message['job_type'] == 'nations_benefit_eligibility_export'
        assert message['parameters']['group_id'] == 'HMH8879'
        assert 'group: HMH8879' in message['description']

    def test_build_nations_benefit_eligibility_export_message_with_params(self):
        """Test building Nations Benefit eligibility export message with custom parameters."""
        group_id = 'CUSTOM123'
        api_params = {'page': 1, 'limit': 100}
        output_dir = '/tmp/output'

        message = SQSMessageBuilder.build_nations_benefit_eligibility_export_message(
            group_id=group_id,
            api_params=api_params,
            output_dir=output_dir
        )

        assert message['parameters']['group_id'] == group_id
        assert message['parameters']['api_params'] == api_params
        assert message['parameters']['output_dir'] == output_dir
        assert f'group: {group_id}' in message['description']

    def test_build_cms_directory_pdf_generation_message_default(self):
        """Test building CMS Directory PDF generation message with defaults."""
        message = SQSMessageBuilder.build_cms_directory_pdf_generation_message()

        assert message['job_type'] == 'cms_directory_pdf_daily_generation'
        assert message['parameters']['upload_to_s3'] is True
        assert message['description'] == 'Trigger CMS Provider Directory PDF generation'

    def test_build_cms_directory_pdf_generation_message_no_upload(self):
        """Test building CMS Directory PDF generation message without S3 upload."""
        message = SQSMessageBuilder.build_cms_directory_pdf_generation_message(upload_to_s3=False)

        assert message['parameters']['upload_to_s3'] is False

    def test_build_sds_eligibility_export_message_default(self):
        """Test building SDS eligibility export message with defaults."""
        message = SQSMessageBuilder.build_sds_eligibility_export_message()

        assert message['job_type'] == 'sds_eligibility_export'
        assert 'job_id' in message
        assert message['job_id'].startswith('sds_eligibility_export_')
        assert 'timestamp' in message
        assert message['parameters'] == {}
        assert message['description'] == 'Trigger SDS eligibility export job'

    def test_build_sds_eligibility_export_message_with_api_params(self):
        """Test building SDS eligibility export message with API parameters."""
        api_params = {'page': 1, 'limit': 500}
        message = SQSMessageBuilder.build_sds_eligibility_export_message(api_params=api_params)

        assert message['job_type'] == 'sds_eligibility_export'
        assert message['parameters']['api_params'] == api_params

    def test_build_sds_eligibility_export_message_with_custom_job_id(self):
        """Test building SDS eligibility export message with custom job ID."""
        custom_id = 'sds_custom_job_123'
        message = SQSMessageBuilder.build_sds_eligibility_export_message(job_id=custom_id)

        assert message['job_id'] == custom_id
        assert message['job_type'] == 'sds_eligibility_export'

    def test_build_cigna_claims_export_message_default(self):
        """Test building Cigna Claims export message with defaults."""
        message = SQSMessageBuilder.build_cigna_claims_export_message()

        assert message['job_type'] == 'cigna_claims_export'
        assert 'job_id' in message
        assert message['parameters'] == {}
        assert message['description'] == 'Trigger Cigna Claims export job'

    def test_build_cigna_claims_export_message_with_dates(self):
        """Test building Cigna Claims export message with date range."""
        paid_date_from = '2025-01-01'
        paid_date_to = '2025-01-31'

        message = SQSMessageBuilder.build_cigna_claims_export_message(
            paid_date_from=paid_date_from,
            paid_date_to=paid_date_to
        )

        assert message['parameters']['paid_date_from'] == paid_date_from
        assert message['parameters']['paid_date_to'] == paid_date_to
        assert f'period {paid_date_from} to {paid_date_to}' in message['description']

    def test_build_cigna_claims_export_message_with_group_id(self):
        """Test building Cigna Claims export message with group ID."""
        group_id = 'QUALXGGG'

        message = SQSMessageBuilder.build_cigna_claims_export_message(group_id=group_id)

        assert message['parameters']['group_id'] == group_id
        assert f'group: {group_id}' in message['description']

    def test_build_cigna_claims_export_message_with_all_params(self):
        """Test building Cigna Claims export message with all parameters."""
        paid_date_from = '2025-01-01'
        paid_date_to = '2025-01-31'
        group_id = 'QUALXGGG'
        custom_job_id = 'cigna_test_123'

        message = SQSMessageBuilder.build_cigna_claims_export_message(
            paid_date_from=paid_date_from,
            paid_date_to=paid_date_to,
            group_id=group_id,
            job_id=custom_job_id
        )

        assert message['job_type'] == 'cigna_claims_export'
        assert message['job_id'] == custom_job_id
        assert message['parameters']['paid_date_from'] == paid_date_from
        assert message['parameters']['paid_date_to'] == paid_date_to
        assert message['parameters']['group_id'] == group_id
        assert f'period {paid_date_from} to {paid_date_to}' in message['description']
        assert f'group: {group_id}' in message['description']

    def test_build_edi_processing_message_basic(self):
        """Test building EDI processing message with basic parameters."""
        vendor = 'reveleer'
        edi_type = '837P'

        message = SQSMessageBuilder.build_edi_processing_message(
            vendor=vendor,
            edi_type=edi_type
        )

        assert message['job_type'] == 'edi_processing'
        assert message['parameters']['vendor'] == vendor
        assert message['parameters']['edi_type'] == edi_type
        assert message['parameters']['max_workers'] == 5
        assert message['parameters']['single_transaction_set'] is False
        assert f'{vendor} {edi_type}' in message['description']

    def test_build_edi_processing_message_with_optional_params(self):
        """Test building EDI processing message with optional parameters."""
        vendor = 'scripius'
        edi_type = '834'
        s3_bucket = 'test-bucket'
        max_workers = 10
        batch_size = 3000
        single_transaction_set = True

        message = SQSMessageBuilder.build_edi_processing_message(
            vendor=vendor,
            edi_type=edi_type,
            s3_bucket=s3_bucket,
            max_workers=max_workers,
            batch_size=batch_size,
            single_transaction_set=single_transaction_set
        )

        assert message['parameters']['s3_bucket'] == s3_bucket
        assert message['parameters']['max_workers'] == max_workers
        assert message['parameters']['batch_size'] == batch_size
        assert message['parameters']['single_transaction_set'] is True

    def test_build_edi_processing_message_with_api_params(self):
        """Test building EDI processing message with API parameters."""
        vendor = 'reveleer'
        edi_type = '837P'
        api_params = {'page': 1, 'limit': 100, 'status': 'active'}

        message = SQSMessageBuilder.build_edi_processing_message(
            vendor=vendor,
            edi_type=edi_type,
            api_params=api_params
        )

        assert message['parameters']['api_params'] == api_params

    def test_build_edi_processing_message_with_filter_params(self):
        """Test building EDI processing message with filter parameters."""
        vendor = 'reveleer'
        edi_type = '837P'
        page = 1
        limit = 100
        status = 'active'
        date_from = '2024-11-01'
        date_to = '2024-11-30'

        message = SQSMessageBuilder.build_edi_processing_message(
            vendor=vendor,
            edi_type=edi_type,
            page=page,
            limit=limit,
            status=status,
            date_from=date_from,
            date_to=date_to
        )

        assert message['parameters']['page'] == page
        assert message['parameters']['limit'] == limit
        assert message['parameters']['status'] == status
        assert message['parameters']['date_from'] == date_from
        assert message['parameters']['date_to'] == date_to

    def test_to_sqs_message_body(self):
        """Test converting message to JSON string."""
        message = {
            'job_type': 'test_job',
            'job_id': 'test_123',
            'parameters': {'key': 'value'}
        }

        json_str = SQSMessageBuilder.to_sqs_message_body(message)

        # Verify it's valid JSON
        parsed = json.loads(json_str)
        assert parsed['job_type'] == 'test_job'
        assert parsed['job_id'] == 'test_123'
        assert parsed['parameters']['key'] == 'value'

    def test_get_available_job_types(self):
        """Test getting list of available job types."""
        job_types = SQSMessageBuilder.get_available_job_types()

        assert isinstance(job_types, list)
        assert 'sftp_ingestion' in job_types
        assert 'sftp_vendor_ingestion' in job_types
        assert 'mea_reveleer_export' in job_types
        assert 'avesis_edi_export' in job_types
        assert 'papa_eligibility_export' in job_types
        assert 'capitalrx_eligibility_export' in job_types
        assert 'nations_benefit_eligibility_export' in job_types
        assert 'sds_eligibility_export' in job_types
        assert 'cigna_claims_export' in job_types
        assert 'cms_directory_pdf_daily_generation' in job_types
        assert 'edi_processing' in job_types
        assert 'connecture_hourly_ingestion' in job_types
        assert 'reveleerlishist_ingestion' in job_types

    def test_base_message_structure(self):
        """Test that all messages have required base structure."""
        message = SQSMessageBuilder.build_sftp_ingestion_message()

        # All messages should have these fields
        assert 'job_type' in message
        assert 'job_id' in message
        assert 'timestamp' in message
        assert 'parameters' in message

        # Timestamp should be valid ISO format
        datetime.fromisoformat(message['timestamp'])

    def test_generated_job_id_format(self):
        """Test that generated job IDs follow expected format."""
        message = SQSMessageBuilder.build_papa_eligibility_export_message()

        job_id = message['job_id']
        assert job_id.startswith('papa_eligibility_export_')
        # Should have job type + underscore + 8 character hex
        assert len(job_id) == len('papa_eligibility_export_') + 8

