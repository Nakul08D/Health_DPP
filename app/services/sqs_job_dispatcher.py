"""
SQS Job Dispatcher - Maps job types to their corresponding functions and handles execution.
"""

import os
from datetime import datetime
from typing import Any, Callable, Dict

from app.jobs.sftp_ingestion import (
    run_ingestion,
    run_ingestion_for_vendor,
    run_connecture_hourly_ingestion,
    run_cas_daily_ingestion,
    run_cas_eligibility_ingestion,
    run_reveleer_820_ingestion,
    run_reveleerlishist_ingestion,
    run_reveleer_mcmd_ingestion,
    run_reveleer_mspcobma_ingestion,
    run_cervey_paidclaims_ingestion,
    run_ras_rxhcc_ingestion,
    run_beq_ingestion,
)
from app.jobs.cms_enrollment_ingestion import run_cms_enrollment_daily_ingestion
from app.jobs.reveleer_834_ingestion import run_reveleer_834_ingestion
from app.jobs.papa_837_ingestion import run_papa_837_ingestion
from app.jobs.nomi_idcard_job import main as run_nomi_idcard_export
from app.jobs.nomi_payment_job import (
    _get_output_directory as get_nomi_payment_output_directory,
)
from app.services.nomi_payment_service import NomiPaymentService
from app.jobs.mea_reveleer_export import run_mea_reveleer_export
from app.jobs.avesis_edi_export import run_avesis_edi_export
from app.jobs.hri_834_job import run_hri_834_export
from app.jobs.scheduler import run_scripius_edi_export, run_cigna_edi_834_export, run_baldwin_county_eligibility_ingestion
from app.jobs.papa_eligibility_job import main as run_papa_eligibility_export
from app.jobs.cervey_eligibility_job import main as run_cervey_eligibility_export
from app.jobs.capitalrx_eligibility_job import run_capitalrx_eligibility_job
from app.jobs.amps_eligibility_job import main as run_amps_eligibility_export
from app.jobs.medwatch_eligibility_job import main as run_medwatch_eligibility_export
from app.jobs.medwatch_sftp_s3_job import main as run_medwatch_sftp_s3_job
from app.jobs.akos_eligibility_job import main as run_akos_eligibility_export
from app.jobs.outcomes_eligibility_job import main as run_outcomes_eligibility_export
from app.jobs.sds_eligibility_job import run_sds_eligibility_job
from app.jobs.sds_claim_status_sftp_job import run_sds_claim_status_sftp_job
from app.jobs.cas_to_cervey_eligibility_job import run_cas_to_cervey_eligibility_job
from app.jobs.diagnosis_procedure_claim_job import run_diagnosis_procedure_claim_job
from app.jobs.cms_directory_job import main as run_cms_directory_pdf_generation
from app.jobs.cigna_claims_job import main as run_cigna_claims_export
from app.jobs.medxoom_accumulator_job import main as run_medxoom_accumulator_job
from app.jobs.medxoom_eligibility_job import main as run_medxoom_eligibility_export
from app.jobs.cervey_accumulator_job import main as run_cervey_accumulator_job
from app.jobs.cervey_rx_claim_job import main as run_cervey_rx_claim_export
from app.services.nations_benefit_eligibility_service import (
    NationsBenefitEligibilityService,
)
from app.services.edi_processor import EDIProcessor
from app.services.b2bi_validation_handler import handle_b2bi_validation_event
from app.services.medwatch_sftp_s3_service import (
    run_medwatch_sftp_s3_job as run_medwatch_sftp_s3_service,
)
from app.utils.logging_utils import get_logger
from app.jobs.provider_export import run_provider_export
from app.jobs.sunfire_export import run_sunfire_export
from app.jobs.medxoom_export import run_medxoom_export
from app.jobs.provider_demographic_job import main as run_provider_demographic_export

logger = get_logger(__name__)


class SQSJobDispatcher:
    """Dispatcher for handling SQS-triggered jobs."""

    def __init__(self):
        """Initialize job dispatcher with job registry."""
        self.job_registry = self._build_job_registry()
        logger.info(
            f"SQS Job Dispatcher initialized with {len(self.job_registry)} job types"
        )

    def _build_job_registry(self) -> Dict[str, Callable]:
        """
        Build registry of available jobs.

        Returns:
            Dictionary mapping job types to their functions
        """
        return {
            # SFTP Ingestion Jobs
            "sftp_ingestion": self._handle_sftp_ingestion,
            "sftp_vendor_ingestion": self._handle_sftp_vendor_ingestion,
            "connecture_hourly_ingestion": self._handle_connecture_hourly_ingestion,
            "cas_daily_ingestion": self._handle_cas_daily_ingestion,
            "cas_eligibility_sftp_ingestion": self._handle_cas_eligibility_sftp_ingestion,
            "reveleer820_ingestion": self._handle_reveleer820_ingestion,
            "reveleerlishist_ingestion": self._handle_reveleerlishist_ingestion,
            "reveleermcmd_ingestion": self._handle_reveleermcmd_ingestion,
            "reveleermspcobma_sftp_ingestion": self._handle_reveleer_mspcobma_ingestion,
            "cms_enrollment_ingestion": self._handle_cms_enrollment_ingestion,
            "reveleer_834_ingestion": self._handle_reveleer_834_ingestion,
            "ras_rxhcc_ingestion": self._handle_ras_rxhcc_ingestion,
            "beq_ingestion": self._handle_beq_ingestion,
            "papa_837_ingestion": self._handle_papa_837_ingestion,
            "medwatch_sftp_s3": self._handle_medwatch_sftp_s3,
            "cervey_paidclaims_ingestion": self._handle_cervey_paidclaims_ingestion,
            "baldwin_county_eligibility_ingestion": self._handle_baldwin_county_eligibility_ingestion,
            # Export Jobs
            "mea_reveleer_export": self._handle_mea_reveleer_export,
            "provider_export": self._handle_provider_export,
            "provider_demographic_export": self._handle_provider_demographic_export,
            "sunfire_export": self._handle_sunfire_export,
            "medxoom_export": self._handle_medxoom_export,
            "avesis_edi_export": self._handle_avesis_edi_export,
            "cigna_834_edi_export": self._handle_cigna_834_edi_export,
            "scripius_edi_export": self._handle_scripius_edi_export,
            "hri_834_export": self._handle_hri_834_edi_export,
            "papa_eligibility_export": self._handle_papa_eligibility_export,
            "cervey_eligibility_export": self._handle_cervey_eligibility_export,
            "cervey_accumulator_export": self._handle_cervey_accumulator_export,
            "cervey_rx_claim_export": self._handle_cervey_rx_claim_export,
            "capitalrx_eligibility_export": self._handle_capitalrx_eligibility_export,
            "nations_benefit_eligibility_export": self._handle_nations_benefit_eligibility_export,
            "amps_eligibility_export": self._handle_amps_eligibility_export,
            "medwatch_eligibility_export": self._handle_medwatch_eligibility_export,
            "sds_eligibility_export": self._handle_sds_eligibility_export,
            "sds_claim_status_sftp_delivery": self._handle_sds_claim_status_sftp_delivery,
            "cas_to_cervey_eligibility_export": self._handle_cas_to_cervey_eligibility_export,
            "diagnosis_procedure_claim_export": self._handle_diagnosis_procedure_claim_export,
            "cigna_claims_export": self._handle_cigna_claims_export,
            "nomi_idcard_export": self._handle_nomi_idcard_export,
            "nomi_payment_export": self._handle_nomi_payment_export,
            "medxoom_accumulator_export": self._handle_medxoom_accumulator_export,
            "medxoom_eligibility_export": self._handle_medxoom_eligibility_export,
            "akos_eligibility_export": self._handle_akos_eligibility_export,
            "outcomes_eligibility_export": self._handle_outcomes_eligibility_export,
            # PDF Generation Jobs
            "cms_directory_pdf_daily_generation": self._handle_cms_directory_pdf_generation,
            # EDI Processing Jobs
            "edi_processing": self._handle_edi_processing,
            # B2BI Validation Result (triggered by S3 event notification)
            "b2bi_validation_result": self._handle_b2bi_validation_result,
        }

    def dispatch_job(self, message_body: Dict[str, Any]) -> Dict[str, Any]:
        """
        Dispatch job based on message content.

        Args:
            message_body: SQS message body containing job configuration

        Returns:
            Job execution result
        """
        job_type = message_body.get("job_type")
        job_id = message_body.get(
            "job_id", f"{job_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        )

        logger.info(f"Dispatching SQS job: {job_type} (ID: {job_id})")

        result = {
            "job_id": job_id,
            "job_type": job_type,
            "success": False,
            "start_time": datetime.now().isoformat(),
            "end_time": None,
            "errors": [],
            "warnings": [],
        }

        try:
            if job_type not in self.job_registry:
                raise ValueError(f"Unknown job type: {job_type}")

            # Execute job
            job_function = self.job_registry[job_type]
            job_result = job_function(message_body)

            # Update result
            result.update(job_result)
            result["success"] = job_result.get("success", False)
            result["end_time"] = datetime.now().isoformat()

            if result["success"]:
                logger.info(
                    f"SQS job completed successfully: {job_type} (ID: {job_id})"
                )
            else:
                logger.error(f"SQS job failed: {job_type} (ID: {job_id})")

        except Exception as e:
            error_msg = f"SQS job execution failed: {e}"
            logger.error(error_msg, exc_info=True)
            result["errors"].append(error_msg)
            result["end_time"] = datetime.now().isoformat()

        return result

    # SFTP Ingestion Job Handlers
    def _handle_sftp_ingestion(self, message_body: Dict[str, Any]) -> Dict[str, Any]:
        """Handle generic SFTP ingestion job."""
        try:
            result = run_ingestion()
            return self._standardize_result(result, "sftp_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_sftp_vendor_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle vendor-specific SFTP ingestion job."""
        try:
            vendor_name = message_body.get("parameters", {}).get("vendor_name")
            if not vendor_name:
                raise ValueError("vendor_name required for sftp_vendor_ingestion")

            result = run_ingestion_for_vendor(vendor_name)
            return self._standardize_result(result, "sftp_vendor_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_connecture_hourly_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Connecture hourly ingestion job."""
        try:
            result = run_connecture_hourly_ingestion()
            return self._standardize_result(result, "connecture_hourly_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_cas_daily_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle CAS daily ingestion job."""
        try:
            result = run_cas_daily_ingestion()
            return self._standardize_result(result, "cas_daily_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_cas_eligibility_sftp_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle CAS Eligibility SFTP ingestion job."""
        try:
            result = run_cas_eligibility_ingestion()
            return self._standardize_result(result, "cas_eligibility_sftp_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_reveleerlishist_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Reveleerlishist ingestion job."""
        try:
            result = run_reveleerlishist_ingestion()
            return self._standardize_result(result, "reveleerlishist_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_reveleermcmd_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Reveleer MCMD ingestion job."""
        try:
            result = run_reveleer_mcmd_ingestion()
            return self._standardize_result(result, "reveleermcmd_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_reveleer_mspcobma_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Reveleer MSPCOBMA ingestion job."""
        try:
            result = run_reveleer_mspcobma_ingestion()
            return self._standardize_result(result, "reveleermspcobma_sftp_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_reveleer_834_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Reveleer 834 EECS SFTP ingestion job."""
        try:
            result = run_reveleer_834_ingestion()

            if isinstance(result, dict) and "statusCode" in result and "body" in result:
                body = result["body"]
                success = result["statusCode"] == 200
                if isinstance(body, dict):
                    body["success"] = success
                    body["job_type"] = "reveleer_834_ingestion"
                    return body
                return {
                    "success": success,
                    "job_type": "reveleer_834_ingestion",
                    "message": str(body),
                }

            return self._standardize_result(result, "reveleer_834_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_ras_rxhcc_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle RAS RxHCC SFTP ingestion job."""
        try:
            result = run_ras_rxhcc_ingestion()
            return self._standardize_result(result, "ras_rxhcc_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_beq_ingestion(self, message_body: Dict[str, Any]) -> Dict[str, Any]:
        """Handle BEQ Response SFTP ingestion job."""
        try:
            result = run_beq_ingestion()
            return self._standardize_result(result, "beq_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_papa_837_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Papa 837 SFTP ingestion job."""
        try:
            result = run_papa_837_ingestion()

            if isinstance(result, dict) and "statusCode" in result and "body" in result:
                body = result["body"]
                success = result["statusCode"] == 200
                if isinstance(body, dict):
                    body["success"] = success
                    body["job_type"] = "papa_837_ingestion"
                    return body
                return {
                    "success": success,
                    "job_type": "papa_837_ingestion",
                    "message": str(body),
                }

            return self._standardize_result(result, "papa_837_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_cms_enrollment_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle CMS enrollment daily ingestion job."""
        try:
            result = run_cms_enrollment_daily_ingestion()

            # Handle Lambda-style response format (statusCode + body)
            if isinstance(result, dict) and "statusCode" in result and "body" in result:
                body = result["body"]
                success = result["statusCode"] == 200

                if isinstance(body, dict):
                    body["success"] = success
                    body["job_type"] = "cms_enrollment_ingestion"
                    return body
                else:
                    return {
                        "success": success,
                        "job_type": "cms_enrollment_ingestion",
                        "message": str(body),
                    }

            return self._standardize_result(result, "cms_enrollment_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_baldwin_county_eligibility_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Baldwin County eligibility ingestion job."""
        try:
            result = run_baldwin_county_eligibility_ingestion()

            if isinstance(result, dict) and "statusCode" in result and "body" in result:
                body = result["body"]
                success = result["statusCode"] == 200
                if isinstance(body, dict):
                    body["success"] = success
                    body["job_type"] = "baldwin_county_eligibility_ingestion"
                    return body
                return {
                    "success": success,
                    "job_type": "baldwin_county_eligibility_ingestion",
                    "message": str(body),
                }

            return self._standardize_result(result, "baldwin_county_eligibility_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_reveleer820_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Reveleer CMS 820 ingestion job."""
        try:
            result = run_reveleer_820_ingestion()
            return self._standardize_result(result, "reveleer820_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_cervey_paidclaims_ingestion(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Cervey Paid Claims SFTP ingestion job."""
        try:
            result = run_cervey_paidclaims_ingestion()
            return self._standardize_result(result, "cervey_paidclaims_ingestion")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    # Export Job Handlers
    def _handle_mea_reveleer_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle MEA Reveleer export job."""
        try:
            result = run_mea_reveleer_export()
            return self._standardize_result(result, "mea_reveleer_export")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_avesis_edi_export(self, message_body: Dict[str, Any]) -> Dict[str, Any]:
        """Handle Avesis EDI export job."""
        try:
            result = run_avesis_edi_export()
            # Handle similar to scripius/cigna if it returns a boolean
            if isinstance(result, bool):
                return {
                    "success": result,
                    "job_type": "avesis_edi_export",
                    "message": "Avesis EDI export completed successfully"
                    if result
                    else "Avesis EDI export failed",
                }
            return self._standardize_result(result, "avesis_edi_export")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_cigna_834_edi_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Cigna 834 EDI export job."""
        try:
            result = run_cigna_edi_834_export()
            if isinstance(result, bool):
                return {
                    "success": result,
                    "job_type": "cigna_834_edi_export",
                    "message": "Cigna 834 EDI export completed successfully"
                    if result
                    else "Cigna 834 EDI export failed",
                }
            return self._standardize_result(result, "cigna_834_edi_export")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_scripius_edi_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Scripius EDI export job."""
        try:
            result = run_scripius_edi_export()
            # Scripius returns boolean True/False
            if isinstance(result, bool):
                return {
                    "success": result,
                    "job_type": "scripius_edi_export",
                    "message": "Scripius EDI export completed successfully"
                    if result
                    else "Scripius EDI export failed",
                }
            return self._standardize_result(result, "scripius_edi_export")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_hri_834_edi_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle HRI Dental 834 EDI export job."""
        try:
            result = run_hri_834_export()
            if isinstance(result, bool):
                return {
                    "success": result,
                    "job_type": "hri_834_export",
                    "message": "HRI 834 EDI export completed successfully"
                    if result
                    else "HRI 834 EDI export failed",
                }
            return self._standardize_result(result, "hri_834_export")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_papa_eligibility_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Papa eligibility export job."""
        try:
            params = message_body.get("parameters", {})

            # Extract parameters with defaults
            group_id = params.get("group_id", "HMH8879")
            output_dir = params.get("output_dir", "app/output/papa_eligibility")

            result = run_papa_eligibility_export()

            # Papa job returns 0 for success, 1 for failure (Unix-style exit codes)
            if isinstance(result, int):
                success = result == 0  # 0 = success, non-zero = failure
                return {
                    "success": success,
                    "job_type": "papa_eligibility_export",
                    "group_id": group_id,
                    "output_dir": output_dir,
                    "exit_code": result,
                }
            elif isinstance(result, bool):
                # Handle boolean returns (True/False)
                return {
                    "success": result,
                    "job_type": "papa_eligibility_export",
                    "group_id": group_id,
                    "output_dir": output_dir,
                }
            elif isinstance(result, dict):
                # If it returns a dict, ensure it has the required fields
                standardized_result = {
                    "success": result.get("success", False),
                    "job_type": "papa_eligibility_export",
                    "group_id": group_id,
                    "output_dir": output_dir,
                }
                # Merge any additional fields from the result
                standardized_result.update(result)
                return standardized_result
            else:
                return {
                    "success": False,
                    "job_type": "papa_eligibility_export",
                    "errors": [
                        f"Unexpected return type from Papa job: {type(result)} (value: {result})"
                    ],
                    "group_id": group_id,
                    "output_dir": output_dir,
                }
        except Exception as e:
            return {
                "success": False,
                "job_type": "papa_eligibility_export",
                "errors": [str(e)],
            }

    def _handle_cervey_eligibility_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Cervey eligibility export job."""
        try:
            # Execute the Cervey job - returns integer (0/1)
            # No date parameters needed - job runs without date filtering
            logger.info("Executing Cervey eligibility export (no date filtering)")
            result = run_cervey_eligibility_export()

            # Create base response structure
            response_base: Dict[str, Any] = {"job_type": "cervey_eligibility_export"}

            # Handle return from the job
            # Note: Check bool before int because bool is a subclass of int in Python
            if isinstance(result, bool):
                # Boolean returns (True/False)
                response_base.update({"success": result})
                return response_base

            elif isinstance(result, int):
                # Unix-style exit codes (0 = success, non-zero = failure)
                success = result == 0
                response_base.update({"success": success, "exit_code": result})
                return response_base

            elif isinstance(result, dict):
                # Dictionary returns - merge with base response
                response_base.update({"success": result.get("success", False)})
                response_base.update(result)
                return response_base

            else:
                # Unexpected return type
                response_base.update(
                    {
                        "success": False,
                        "errors": [
                            f"Unexpected return type from Cervey job: {type(result)} (value: {result})"
                        ],
                    }
                )
                return response_base

        except Exception as e:
            return {
                "success": False,
                "job_type": "cervey_eligibility_export",
                "errors": [str(e)],
            }

    def _handle_cervey_accumulator_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Cervey accumulator export job."""
        try:
            result = run_cervey_accumulator_job()
            return self._standardize_result(result, "cervey_accumulator_export")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_cervey_rx_claim_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Cervey RX Claim export job.

        Returns a custom dict (not _standardize_result) because the job returns
        an int exit code, which _standardize_result does not handle.
        """
        try:
            params = message_body.get("parameters", {})
            service_date = params.get("service_date")

            if service_date is not None:
                try:
                    datetime.strptime(service_date, "%Y-%m-%d")
                except ValueError:
                    return {
                        "success": False,
                        "job_type": "cervey_rx_claim_export",
                        "errors": [f"Invalid service_date format '{service_date}': expected YYYY-MM-DD"],
                    }

            logger.info(
                f"Executing Cervey RX Claim export job via SQS (service_date={service_date or 'yesterday'})"
            )

            result = run_cervey_rx_claim_export(service_date=service_date)

            return {
                "success": result == 0,
                "exit_code": result,
                "job_type": "cervey_rx_claim_export",
                "service_date": service_date,
            }
        except Exception as e:
            return {
                "success": False,
                "job_type": "cervey_rx_claim_export",
                "errors": [str(e)],
            }

    def _handle_capitalrx_eligibility_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle CapitalRX eligibility export job."""
        try:
            result = run_capitalrx_eligibility_job()
            return self._standardize_result(result, "capitalrx_eligibility_export")
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_nations_benefit_eligibility_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Nations Benefit eligibility export job."""
        try:
            service = NationsBenefitEligibilityService()

            # Extract parameters
            params = message_body.get("parameters", {})
            group_id = params.get("group_id", "HMH8879")
            api_params = params.get("api_params")
            output_dir = params.get(
                "output_dir", "app/output/nations_benefit_eligibility"
            )

            success = service.process_eligibility_file(
                group_id=group_id, api_params=api_params, output_dir=output_dir
            )

            return {
                "success": success,
                "job_type": "nations_benefit_eligibility_export",
                "group_id": group_id,
            }
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_amps_eligibility_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle AMPS eligibility export job."""
        try:
            params = message_body.get("parameters", {})

            # Extract parameters with defaults
            api_params = params.get("api_params", {})
            output_dir = params.get("output_dir", "app/output/amps_eligibility")

            # Add date filtering parameters from message if provided
            date_filters = {}
            for date_param in [
                "effective_date_from",
                "effective_date_to",
                "term_date_from",
                "term_date_to",
            ]:
                if date_param in params and params[date_param]:
                    date_filters[date_param] = params[date_param]
                    api_params[date_param] = params[date_param]

            # Add pagination parameters
            if "limit" in params and params["limit"]:
                api_params["limit"] = min(params["limit"], 10000)  # Respect API maximum

            # Log the parameters being used
            if api_params:
                logger.info(f"AMPS job using API parameters: {api_params}")

            # Execute the AMPS job - it now ALWAYS returns integer (0/1)
            result = run_amps_eligibility_export()

            # Create base response structure
            response_base = {
                "job_type": "amps_eligibility_export",
                "output_dir": output_dir,
                "api_params": api_params,
                "date_filters": date_filters,
            }

            # Handle return from the job - should always be integer now
            if isinstance(result, int):
                # Unix-style exit codes (0 = success, non-zero = failure)
                success = result == 0
                response_base.update({"success": success, "exit_code": result})
                return response_base

            elif isinstance(result, bool):
                # Legacy boolean handling (should not happen with fixed job)
                response_base.update({"success": result})
                return response_base

            elif isinstance(result, dict):
                # Dictionary returns - merge with base response
                response_base.update({"success": result.get("success", False)})
                response_base.update(result)
                return response_base

            else:
                # Unexpected return type
                response_base.update(
                    {
                        "success": False,
                        "errors": [
                            f"Unexpected return type from AMPS job: {type(result)} (value: {result})"
                        ],
                    }
                )
                return response_base

        except Exception as e:
            return {
                "success": False,
                "job_type": "amps_eligibility_export",
                "errors": [str(e)],
            }

    def _handle_provider_export(self, message_body: Dict[str, Any]) -> Dict[str, Any]:
        """Handle provider export job."""
        try:
            params = message_body.get("parameters", {})
            job_params = message_body.get("job_params", params)

            contract_id = job_params.get("contract_id", "H8879")
            vendor_name = job_params.get("vendor_name", "reveleer")
            is_test = job_params.get("is_test", True)

            logger.info(
                f"Executing provider export: contract={contract_id}, vendor={vendor_name}"
            )

            result = run_provider_export(
                contract_id=contract_id, vendor_name=vendor_name, is_test=is_test
            )

            return self._standardize_result(result, "provider_export")

        except Exception as e:
            return {"success": False, "job_type": "provider_export", "errors": [str(e)]}

    def _handle_provider_demographic_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle provider demographic export job."""
        try:
            logger.info("Executing provider demographic export")

            result = run_provider_demographic_export()

            # The main() job returns 0 on success, 1 on failure
            if isinstance(result, int):
                success = result == 0
                return {
                    "success": success,
                    "job_type": "provider_demographic_export",
                    "exit_code": result,
                }

            return self._standardize_result(result, "provider_demographic_export")

        except Exception as e:
            logger.error(f"Provider demographic export failed: {e}", exc_info=True)
            return {
                "success": False,
                "job_type": "provider_demographic_export",
                "errors": [str(e)],
            }

    def _handle_sunfire_export(self, message_body: Dict[str, Any]) -> Dict[str, Any]:
        """Handle Sunfire export job."""
        try:
            params = message_body.get("parameters", {})
            job_params = message_body.get("job_params", params)

            contract_id = job_params.get("contract_id", "H8879")
            date_from = job_params.get("date_from")
            date_to = job_params.get("date_to")

            logger.info(f"Executing Sunfire export: contract={contract_id}")
            if date_from or date_to:
                logger.info(f"Date filtering: from={date_from}, to={date_to}")

            result = run_sunfire_export(
                contract_id=contract_id, date_from=date_from, date_to=date_to
            )

            return self._standardize_result(result, "sunfire_export")

        except Exception as e:
            return {"success": False, "job_type": "sunfire_export", "errors": [str(e)]}

    def _handle_medxoom_export(self, message_body: Dict[str, Any]) -> Dict[str, Any]:
        """Handle Medxoom claims export job."""
        try:
            params = message_body.get("parameters", {})
            job_params = message_body.get("job_params", params)

            contract_id = job_params.get("contract_id")
            date_from = job_params.get("date_from")
            date_to = job_params.get("date_to")

            logger.info("Executing Medxoom claims export")
            if contract_id:
                logger.info(f"Contract ID: {contract_id}")
            if date_from or date_to:
                logger.info(f"Date filtering: from={date_from}, to={date_to}")

            result = run_medxoom_export(
                contract_id=contract_id, date_from=date_from, date_to=date_to
            )

            return self._standardize_result(result, "medxoom_export")

        except Exception as e:
            logger.error(f"Medxoom export failed: {e}", exc_info=True)
            return {"success": False, "job_type": "medxoom_export", "errors": [str(e)]}

    def _handle_medwatch_eligibility_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle MedWatch eligibility export job."""
        try:
            params = message_body.get("parameters", {})

            # Extract parameters with defaults
            group_id = params.get("group_id")  # Will use default from job if None
            date_from = params.get("date_from")  # Will use system date if None
            date_to = params.get("date_to")  # Will use system date if None

            # Log the parameters being used
            logger.info(
                f"MedWatch job parameters - group_id: {group_id}, date_from: {date_from}, date_to: {date_to}"
            )

            # Execute the MedWatch job - returns integer (0/1)
            result = run_medwatch_eligibility_export(
                group_id=group_id, date_from=date_from, date_to=date_to
            )

            # Create base response structure
            response_base = {
                "job_type": "medwatch_eligibility_export",
                "group_id": group_id,
                "date_from": date_from,
                "date_to": date_to,
            }

            # Handle return from the job
            if isinstance(result, int):
                # Unix-style exit codes (0 = success, non-zero = failure)
                success = result == 0
                response_base.update({"success": success, "exit_code": result})
                return response_base

            elif isinstance(result, bool):
                # Boolean returns (True/False)
                response_base.update({"success": result})
                return response_base

            elif isinstance(result, dict):
                # Dictionary returns - merge with base response
                response_base.update({"success": result.get("success", False)})
                response_base.update(result)
                return response_base

            else:
                # Unexpected return type
                response_base.update(
                    {
                        "success": False,
                        "errors": [
                            f"Unexpected return type from MedWatch job: {type(result)} (value: {result})"
                        ],
                    }
                )
                return response_base

        except Exception as e:
            return {
                "success": False,
                "job_type": "medwatch_eligibility_export",
                "errors": [str(e)],
            }

    def _handle_sds_eligibility_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle SDS eligibility export job."""
        try:
            params = message_body.get("parameters", {})

            # Extract parameters with defaults
            api_params = params.get("api_params")

            # Log the parameters being used
            if api_params:
                logger.info(f"SDS eligibility job using API parameters: {api_params}")
            else:
                logger.info(
                    "SDS eligibility job running without API parameters (will fetch all records)"
                )

            # Execute the SDS eligibility job - returns dict with success, message, job_type
            result = run_sds_eligibility_job(api_params=api_params)

            # The job already returns a properly formatted dict
            return result

        except Exception as e:
            return {
                "success": False,
                "job_type": "sds_eligibility_export",
                "errors": [str(e)],
            }

    def _handle_sds_claim_status_sftp_delivery(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle SDS claim status SFTP delivery job."""
        logger.info("Executing SDS claim status SFTP delivery via SQS")
        return run_sds_claim_status_sftp_job()

    def _handle_cas_to_cervey_eligibility_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle CAS to Cervey eligibility export job."""
        try:
            params = message_body.get("parameters", {})

            # Extract parameters with defaults
            api_params = params.get("api_params")

            # Log the parameters being used
            if api_params:
                logger.info(
                    f"CAS to Cervey eligibility job using API parameters: {api_params}"
                )
            else:
                logger.info(
                    "CAS to Cervey eligibility job running without API parameters (will fetch all records)"
                )

            # Execute the CAS to Cervey eligibility job - returns dict with success, message, job_type
            result = run_cas_to_cervey_eligibility_job(api_params=api_params)

            # The job already returns a properly formatted dict
            return result

        except Exception as e:
            return {
                "success": False,
                "job_type": "cas_to_cervey_eligibility_export",
                "errors": [str(e)],
            }

    def _handle_diagnosis_procedure_claim_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Diagnosis Procedure Claim export job."""
        try:
            params = message_body.get("parameters", {})

            # Extract parameters with defaults
            date_from = params.get("date_from")  # Will use prior week Monday if None
            date_to = params.get("date_to")  # Will use prior week Sunday if None
            group_id = params.get("group_id", "HMH8879")

            # Log the parameters being used
            logger.info(
                f"Diagnosis Procedure Claim job parameters - group_id: {group_id}, date_from: {date_from}, date_to: {date_to}"
            )

            # Execute the Diagnosis Procedure Claim job - returns boolean (True/False)
            result = run_diagnosis_procedure_claim_job(
                date_from=date_from, date_to=date_to, group_id=group_id
            )

            # Create base response structure
            response_base = {
                "job_type": "diagnosis_procedure_claim_export",
                "group_id": group_id,
                "date_from": date_from,
                "date_to": date_to,
            }

            # Handle return from the job
            if isinstance(result, bool):
                # Boolean returns (True/False)
                response_base.update({"success": result})
                return response_base

            elif isinstance(result, dict):
                # Dictionary returns - merge with base response
                response_base.update({"success": result.get("success", False)})
                response_base.update(result)
                return response_base

            else:
                # Unexpected return type
                response_base.update(
                    {
                        "success": False,
                        "errors": [
                            f"Unexpected return type from Diagnosis Procedure Claim job: {type(result)} (value: {result})"
                        ],
                    }
                )
                return response_base

        except Exception as e:
            return {
                "success": False,
                "job_type": "diagnosis_procedure_claim_export",
                "errors": [str(e)],
            }

    def _handle_cigna_claims_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Cigna Claims export job."""
        try:
            params = message_body.get("parameters", {})

            # Extract parameters with defaults
            paid_date_from = params.get(
                "paid_date_from"
            )  # Will use prior month if None
            paid_date_to = params.get("paid_date_to")  # Will use prior month if None
            group_id = params.get("group_id")  # Optional group_id filter

            # Log the parameters being used
            logger.info(
                f"Cigna Claims job parameters - group_id: {group_id}, paid_date_from: {paid_date_from}, paid_date_to: {paid_date_to}"
            )

            # Execute the Cigna Claims job - returns integer (0/1)
            result = run_cigna_claims_export(
                paid_date_from=paid_date_from,
                paid_date_to=paid_date_to,
                group_id=group_id,
            )

            # Create base response structure
            response_base = {
                "job_type": "cigna_claims_export",
                "group_id": group_id,
                "paid_date_from": paid_date_from,
                "paid_date_to": paid_date_to,
            }

            # Handle return from the job
            # Note: Check bool before int because bool is a subclass of int in Python
            if isinstance(result, bool):
                # Boolean returns (True/False)
                response_base.update({"success": result})
                return response_base

            elif isinstance(result, int):
                # Unix-style exit codes (0 = success, non-zero = failure)
                success = result == 0
                response_base.update({"success": success, "exit_code": result})
                return response_base

            elif isinstance(result, dict):
                # Dictionary returns - merge with base response
                response_base.update({"success": result.get("success", False)})
                response_base.update(result)
                return response_base

            else:
                # Unexpected return type
                response_base.update(
                    {
                        "success": False,
                        "errors": [
                            f"Unexpected return type from Cigna Claims job: {type(result)} (value: {result})"
                        ],
                    }
                )
                return response_base

        except Exception as e:
            return {
                "success": False,
                "job_type": "cigna_claims_export",
                "errors": [str(e)],
            }

    def _handle_nomi_idcard_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Nomi ID Card export job."""
        try:
            logger.info("Executing Nomi ID Card export job via SQS")

            # Execute the Nomi ID Card job
            result = run_nomi_idcard_export()

            # Create base response structure
            response_base: Dict[str, Any] = {"job_type": "nomi_idcard_export"}

            # Handle return from the job
            # Note: Check bool before int because bool is a subclass of int in Python
            if isinstance(result, bool):
                # Boolean returns (True/False)
                response_base.update({"success": result})
                return response_base

            elif isinstance(result, int):
                # Unix-style exit codes (0 = success, non-zero = failure)
                success = result == 0
                response_base.update({"success": success, "exit_code": result})
                return response_base

            elif isinstance(result, dict):
                # Dictionary returns - merge with base response
                response_base.update({"success": result.get("success", False)})
                response_base.update(result)
                return response_base

            else:
                # Unexpected return type
                response_base.update(
                    {
                        "success": False,
                        "errors": [
                            f"Unexpected return type from Nomi ID Card job: {type(result)} (value: {result})"
                        ],
                    }
                )
                return response_base

        except Exception as e:
            return {
                "success": False,
                "job_type": "nomi_idcard_export",
                "errors": [str(e)],
            }

    def _handle_nomi_payment_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle NOMI Payment export job.

        Accepts an optional paid_date parameter (YYYY-MM-DD).
        When omitted the API returns all available records.

        Example SQS message body::

            {
                "job_type": "nomi_payment_export",
                "parameters": {
                    "paid_date": "2026-03-20"
                }
            }
        """
        try:
            params = message_body.get("parameters", {})
            paid_date = params.get("paid_date")

            date_label = paid_date if paid_date else "all dates"
            logger.info(
                f"Executing NOMI Payment export job via SQS (paid_date={date_label})"
            )

            api_env = os.getenv("API_ENV", "production")
            output_dir = get_nomi_payment_output_directory(api_env)

            service = NomiPaymentService()
            success = service.process_payment_file(
                paid_date=paid_date, output_dir=output_dir
            )

            return {
                "success": success,
                "job_type": "nomi_payment_export",
                "paid_date": paid_date,
            }

        except Exception as e:
            return {
                "success": False,
                "job_type": "nomi_payment_export",
                "errors": [str(e)],
            }

    def _handle_medxoom_accumulator_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Medxoom accumulator export job.

        Note: medxoom_accumulator_job.main() returns int (0 for success, 1 for failure).
        """
        try:
            result = run_medxoom_accumulator_job()
            return {
                "success": result == 0,
                "exit_code": result,
                "job_type": "medxoom_accumulator_export",
            }
        except Exception as e:
            return {
                "success": False,
                "job_type": "medxoom_accumulator_export",
                "errors": [str(e)],
            }

    def _handle_medxoom_eligibility_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Medxoom eligibility export job.

        Note: medxoom_eligibility_job.main() returns int (0 for success, 1 for failure).
        """
        try:
            result = run_medxoom_eligibility_export()
            return {
                "success": result == 0,
                "exit_code": result,
                "job_type": "medxoom_eligibility_export",
            }
        except Exception as e:
            return {
                "success": False,
                "job_type": "medxoom_eligibility_export",
                "errors": [str(e)],
            }

    def _handle_akos_eligibility_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle AKOS eligibility export job.

        Note: akos_eligibility_job.main() returns int (0 for success, 1 for failure).
        """
        try:
            logger.info("Executing AKOS eligibility export job via SQS")

            # Execute the AKOS eligibility job - returns int (0 = success, 1 = failure)
            result = run_akos_eligibility_export()

            # Unix-style exit codes (0 = success, non-zero = failure)
            success = result == 0

            return {
                "success": success,
                "exit_code": result,
                "job_type": "akos_eligibility_export",
            }

        except Exception as e:
            return {
                "success": False,
                "job_type": "akos_eligibility_export",
                "errors": [str(e)],
            }

    def _handle_outcomes_eligibility_export(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle Outcomes eligibility export job.

        Note: outcomes_eligibility_job.main() returns int (0 for success, 1 for failure).
        Schedule: Weekly (Mondays) via AWS EventBridge.
        """
        try:
            logger.info("Executing Outcomes eligibility export job via SQS")
            result = run_outcomes_eligibility_export()
            return {
                "success": result == 0,
                "exit_code": result,
                "job_type": "outcomes_eligibility_export",
            }
        except Exception as e:
            return {
                "success": False,
                "job_type": "outcomes_eligibility_export",
                "errors": [str(e)],
            }

    def _handle_cms_directory_pdf_generation(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle CMS Provider Directory PDF generation job."""
        try:
            params = message_body.get("parameters", {})

            # Extract optional parameters
            upload_to_s3 = params.get(
                "upload_to_s3", True
            )  # Default to True for SQS jobs

            # Log the parameters being used
            logger.info(
                f"CMS Directory PDF generation job parameters - upload_to_s3: {upload_to_s3}"
            )

            # Execute the CMS Directory PDF generation job
            result = run_cms_directory_pdf_generation(cli_args=[])

            # Create base response structure
            response_base = {
                "job_type": "cms_directory_pdf_daily_generation",
                "upload_to_s3": upload_to_s3,
            }

            # Handle return from the job
            if isinstance(result, dict):
                # Dictionary returns - merge with base response
                response_base.update(
                    {
                        "success": result.get("success", True),
                        "local_path": result.get("local_path"),
                        "s3_key": result.get("s3_key"),
                        "s3_url": result.get("s3_url"),
                        "file_size": result.get("file_size"),
                        "generation_time": result.get("generation_time"),
                    }
                )

                # Include errors if any
                if "errors" in result:
                    response_base["errors"] = result["errors"]
                if "message" in result:
                    response_base["message"] = result["message"]

                return response_base

            elif result is None or result == 0:
                # Success - job completed without errors
                response_base.update(
                    {
                        "success": True,
                        "message": "CMS Directory PDF generated successfully",
                    }
                )
                return response_base

            else:
                # Unexpected return type
                response_base.update(
                    {
                        "success": False,
                        "errors": [
                            f"Unexpected return type from CMS Directory PDF job: {type(result)} (value: {result})"
                        ],
                    }
                )
                return response_base

        except Exception as e:
            return {
                "success": False,
                "job_type": "cms_directory_pdf_daily_generation",
                "errors": [str(e)],
            }

    def _handle_medwatch_sftp_s3(self, message_body: Dict[str, Any]) -> Dict[str, Any]:
        """Handle MedWatch SFTP-S3 ingestion job."""
        try:
            params = message_body.get("parameters", {})

            # Extract optional parameters
            max_workers = params.get("max_workers")  # Use service default if None

            # Log the parameters being used
            if max_workers:
                logger.info(
                    f"MedWatch SFTP-S3 job parameters - max_workers: {max_workers}"
                )
            else:
                logger.info("MedWatch SFTP-S3 job using default parameters")

            # Execute the MedWatch SFTP-S3 job via the service function
            result = run_medwatch_sftp_s3_service(max_workers=max_workers)

            # Create base response structure
            response_base = {"job_type": "medwatch_sftp_s3", "max_workers": max_workers}

            # Handle return from the service
            if isinstance(result, dict):
                # Dictionary returns - merge with base response
                response_base.update(
                    {
                        "success": result.get("success", False),
                        "statusCode": result.get("statusCode", 500),
                        "files_processed": result.get("files_processed", 0),
                        "files_transferred": result.get("files_transferred", 0),
                        "files_failed": result.get("files_failed", 0),
                        "elapsed_time": result.get("elapsed_time", 0),
                        "total_bytes_transferred": result.get(
                            "total_bytes_transferred", 0
                        ),
                    }
                )

                # Include additional details if available
                if "successes" in result:
                    response_base["successes"] = result["successes"]
                if "failures" in result:
                    response_base["failures"] = result["failures"]
                if "message" in result:
                    response_base["message"] = result["message"]

                return response_base
            else:
                # Unexpected return type
                response_base.update(
                    {
                        "success": False,
                        "errors": [
                            f"Unexpected return type from MedWatch SFTP-S3 job: {type(result)} (value: {result})"
                        ],
                    }
                )
                return response_base

        except Exception as e:
            return {
                "success": False,
                "job_type": "medwatch_sftp_s3",
                "errors": [str(e)],
            }

    def _handle_edi_processing(self, message_body: Dict[str, Any]) -> Dict[str, Any]:
        """Handle EDI processing job."""
        try:
            params = message_body.get("parameters", {})

            # Required parameters
            vendor = params.get("vendor")
            edi_type = params.get("edi_type")

            if not vendor or not edi_type:
                raise ValueError("vendor and edi_type are required for edi_processing")

            # Optional parameters
            s3_bucket = params.get("s3_bucket")
            max_workers = params.get("max_workers", 5)
            batch_size = params.get("batch_size", 3000)
            single_transaction_set = params.get("single_transaction_set", False)

            # API parameters for data filtering
            api_params = params.get("api_params", {})

            # Add command-line style parameters to api_params
            if params.get("limit"):
                api_params["limit"] = params.get("limit")
            if params.get("status"):
                api_params["status"] = params.get("status")
            if params.get("date_from"):
                api_params["date_from"] = params.get("date_from")
            if params.get("date_to"):
                api_params["date_to"] = params.get("date_to")
            if params.get("page"):
                api_params["page"] = params.get("page")

            # Initialize EDI processor
            processor = EDIProcessor(
                s3_bucket=s3_bucket or os.getenv("S3_BUCKET", ""),
                max_workers=max_workers,
                batch_size=batch_size,
                single_transaction_set=single_transaction_set,
            )

            # Process files
            generated_files = processor.generate_and_upload(
                vendor, edi_type, api_params
            )

            return {
                "success": True,
                "job_type": "edi_processing",
                "vendor": vendor,
                "edi_type": edi_type,
                "files_generated": len(generated_files),
                "generated_files": [f.get("filename") for f in generated_files],
                "api_params": api_params,
            }
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _handle_b2bi_validation_result(
        self, message_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Handle B2BI validation result triggered by S3 event notification.

        The message_body is pre-processed by SQSListener to extract S3 event
        details and wrap them in our standard job format.

        Expected message_body keys:
            - s3_bucket: The S3 bucket name
            - s3_key: The S3 object key (B2BI output JSON)
            - s3_event_name: The S3 event type (e.g. 's3:ObjectCreated:Put')
        """
        try:
            result = handle_b2bi_validation_event(message_body)
            return self._standardize_result(result, "b2bi_validation_result")
        except Exception as e:
            logger.error(f"B2BI validation result handling failed: {e}", exc_info=True)
            return {"success": False, "errors": [str(e)]}

    def _standardize_result(self, result: Any, job_type: str) -> Dict[str, Any]:
        """
        Standardize job result format.

        Args:
            result: Raw job result
            job_type: Type of job

        Returns:
            Standardized result dictionary
        """
        if isinstance(result, dict):
            standardized = result.copy()
            standardized["job_type"] = job_type
            if "success" not in standardized and "statusCode" in standardized:
                standardized["success"] = standardized["statusCode"] == 200
            return standardized
        elif isinstance(result, bool):
            return {"success": result, "job_type": job_type}
        else:
            return {
                "success": False,
                "job_type": job_type,
                "errors": [f"Unexpected result type: {type(result)}"],
            }

    def get_available_job_types(self) -> list:
        """
        Get list of available job types.

        Returns:
            List of job type strings
        """
        return list(self.job_registry.keys())
