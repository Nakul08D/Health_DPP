"""
Application constants
"""


# Environment names
class Environment:
    DEVELOPMENT = "development"
    QA = "qa"
    STAGING = "staging"
    PRODUCTION = "production"


# Configuration keys
class ConfigKeys:
    API_ENV = "API_ENV"
    API_HOST = "API_HOST"
    API_PORT = "API_PORT"


# Default values
class Defaults:
    HOST = "0.0.0.0"
    PORT = "8000"
    ENVIRONMENT = Environment.DEVELOPMENT


import os
from datetime import timedelta, date

# ─── Secrets & Resource Names ────────────────────────────────────────────────────
ENV_SECRET_NAME = "SECRET_NAME"
SECRET_NAME = os.getenv(ENV_SECRET_NAME, "vba-sftp-private-key")
SECRET_KEY_PASSWORD = "password"
SECRET_KEY_PRIVATE_PEM = "private_key"

# ─── Environment Variable Keys ───────────────────────────────────────────────────
ENV_S3_BUCKET = "S3_BUCKET"
ENV_SFTP_HOST = "SFTP_HOST"
ENV_SFTP_PORT = "SFTP_PORT"
ENV_SFTP_USER = "SFTP_USER"
ENV_REMOTE_PATH = "REMOTE_PATH"
DEV_API_ENV = "development"
QA_API_ENV = "qa"
PROD_API_ENV = "production"

# Connecture-specific environment variables
ENV_CONNECTURE_SFTP_HOST = "CONNECTURE_SFTP_HOST"
ENV_CONNECTURE_SFTP_PORT = "CONNECTURE_SFTP_PORT"
ENV_CONNECTURE_SFTP_USER = "CONNECTURE_SFTP_USER"
ENV_CONNECTURE_REMOTE_PATH = "CONNECTURE_REMOTE_PATH"
ENV_CONNECTURE_SECRET_NAME = "CONNECTURE_SECRET_NAME"
ENV_CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS = "CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS"

# CAS-specific environment variables
ENV_CAS_SFTP_HOST = "CAS_SFTP_HOST"
ENV_CAS_SFTP_PORT = "CAS_SFTP_PORT"
ENV_CAS_SFTP_USER = "CAS_SFTP_USER"
ENV_CAS_REMOTE_PATH = "CAS_REMOTE_PATH"
ENV_CAS_SECRET_NAME = "CAS_SECRET_NAME"
ENV_CAS_DELETE_REMOTE_AFTER_SUCCESS = "CAS_DELETE_REMOTE_AFTER_SUCCESS"

# ─── Default Values ─────────────────────────────────────────────────────────────
DEFAULT_SFTP_PORT = 56022
BASE_PREFIX = "vba"
PEM_FILE_SUFFIX = ".pem"
MEMBER_FILENAME = "member.txt"
API_ENV = "API_ENV"

# ─── TransferConfig Settings ────────────────────────────────────────────────────
MULTIPART_THRESHOLD = 5 * 1024 * 1024  # 5 MB
MULTIPART_CHUNKSIZE = 8 * 1024 * 1024  # 8 MB
TRANSFER_MAX_CONCURRENCY = 4
TRANSFER_NUM_DOWNLOADS = 2

# ─── SFTP / SSH Settings ─────────────────────────────────────────────────────────
SSH_TIMEOUT_SECONDS = 30
SSH_KEEPALIVE_SECONDS = 60
SSH_BANNER_TIMEOUT_SECS = 30

# ─── Concurrency ─────────────────────────────────────────────────────────────────
MAX_THREAD_WORKERS = 8

# ─── PEM Normalization ──────────────────────────────────────────────────────────
PEM_BEGIN_PATTERN = r"-----BEGIN RSA PRIVATE KEY-----"
PEM_END_PATTERN = r"-----END RSA PRIVATE KEY-----"

# Support for OpenSSH format keys
OPENSSH_BEGIN_PATTERN = r"-----BEGIN OPENSSH PRIVATE KEY-----"
OPENSSH_END_PATTERN = r"-----END OPENSSH PRIVATE KEY-----"

# ─── Time Formatting ─────────────────────────────────────────────────────────────
DATE_FORMAT = "%Y-%m-%d"

# Run ingestion job once a day at this hour/minute
SCHEDULE_HOUR_DEV = 8
SCHEDULE_MINUTE_DEV = 1

SCHEDULE_HOUR_QA = 7
SCHEDULE_MINUTE_QA = 30

SCHEDULE_HOUR_PROD = 7
SCHEDULE_MINUTE_PROD = 1

# ID to use when scheduling the SFTP ingestion job
SFTP_INGESTION_JOB_ID = "sftp_ingestion_job"

# MEA Reveleer Export Job Constants
MEA_REVELEER_JOB_ID = "mea_reveleer_daily_export"
MEA_SCHEDULE_HOUR_DEV = 9
MEA_SCHEDULE_MINUTE_DEV = 0
MEA_SCHEDULE_HOUR_QA = 8
MEA_SCHEDULE_MINUTE_QA = 30
MEA_SCHEDULE_HOUR_PROD = 8
MEA_SCHEDULE_MINUTE_PROD = 0

REVELEER_PLAN_ID = "H8879"

# Avesis EDI Export Job Constants
AVESIS_EDI_JOB_ID = "avesis_edi_weekly_export"
AVESIS_SCHEDULE_DAY_OF_WEEK = 0  # Run every Monday (0=Monday, 6=Sunday)
AVESIS_SCHEDULE_HOUR_DEV = 10
AVESIS_SCHEDULE_MINUTE_DEV = 0
AVESIS_SCHEDULE_HOUR_PROD = 9
AVESIS_SCHEDULE_MINUTE_PROD = 0

# CONNECTURE SFTP Ingestion Job Constants (Hourly)
CONNECTURE_SFTP_JOB_ID = "connecture_sftp_hourly_ingestion"
CONNECTURE_BASE_PREFIX = "connecture"

# CAS SFTP Ingestion Job Constants (Daily)
CAS_SFTP_JOB_ID = "cas_sftp_daily_ingestion"
CAS_SCHEDULE_HOUR_DEV = 10
CAS_SCHEDULE_MINUTE_DEV = 0
CAS_SCHEDULE_HOUR_PROD = 10
CAS_SCHEDULE_MINUTE_PROD = 0
CAS_BASE_PREFIX = "cas"
CAS_DEFAULT_REMOTE_PATH = "/Seva Rx/Accumulators/Prod"

# CMS Enrollment SFTP Ingestion Job Constants (Daily at 9:00 AM)
CMS_ENROLLMENT_JOB_ID = "cms_enrollment_daily_ingestion"
CMS_ENROLLMENT_SCHEDULE_HOUR_DEV = 9
CMS_ENROLLMENT_SCHEDULE_MINUTE_DEV = 0
CMS_ENROLLMENT_SCHEDULE_HOUR_PROD = 9
CMS_ENROLLMENT_SCHEDULE_MINUTE_PROD = 0
CMS_ENROLLMENT_S3_PREFIX = "cms/enrollment"

# CapitalRX EDI Export Job Constants
CAPITALRX_EDI_JOB_ID = "capitalrx_edi_daily_export"
CAPITALRX_SCHEDULE_HOUR_DEV = 11
CAPITALRX_SCHEDULE_MINUTE_DEV = 30
CAPITALRX_SCHEDULE_HOUR_PROD = 10
CAPITALRX_SCHEDULE_MINUTE_PROD = 0
CAPITALRX_BASE_PREFIX = "capitalrx-eligibility"
CAPITALRX_END_YEAR = 2025


# MedWatch Eligibility Export Job Constants
MEDWATCH_ELIGIBILITY_JOB_ID = "medwatch_eligibility_daily_export"
MEDWATCH_SCHEDULE_HOUR_DEV = 11
MEDWATCH_SCHEDULE_MINUTE_DEV = 30
MEDWATCH_SCHEDULE_HOUR_PROD = 10
MEDWATCH_SCHEDULE_MINUTE_PROD = 0
MEDWATCH_BASE_PREFIX = "medwatch-eligibility"
# Environment variable to enable/disable MedWatch scheduled job
ENV_ENABLE_MEDWATCH_JOB = "ENABLE_MEDWATCH_JOB"


SFTP_DEFAULT_PORT = 22
SFTP_DEFAULT_TIMEOUT = 30
SFTP_CONNECTION_RETRIES = 3
# Comma-separated list of vendor names to enable generic vendor discovery
ENV_VENDORS = "VENDORS"

# Global toggle: delete remote SFTP file after successful upload
ENV_DELETE_REMOTE_AFTER_SUCCESS = "DELETE_REMOTE_AFTER_SUCCESS"

REVELEER_PLAN_NAME = "HEALTHYMS"  # default: false

# REVELEERLISHIST SFTP Ingestion Job Constants
REVELEERLISHIST_JOB_ID = "reveleerlishist_sftp_ingestion"
REVELEERLISHIST_SCHEDULE_DAY = 10  # Run on the 10th of every month
REVELEERLISHIST_SCHEDULE_HOUR_DEV = 8
REVELEERLISHIST_SCHEDULE_MINUTE_DEV = 30
REVELEERLISHIST_SCHEDULE_HOUR_PROD = (
    8  # Push files from here and  10:30 AM we have to Schedule job in coreAPI -
)
REVELEERLISHIST_SCHEDULE_MINUTE_PROD = 30

# REVELEER CMS 820 SFTP Ingestion Job Constants
REVELEER820_SFTP_JOB_ID = "reveleer820_sftp_ingestion"
REVELEER820_SCHEDULE_DAYS = "22-30"
REVELEER820_SCHEDULE_HOUR_DEV = 8
REVELEER820_SCHEDULE_MINUTE_DEV = 35
REVELEER820_SCHEDULE_HOUR_PROD = 8
REVELEER820_SCHEDULE_MINUTE_PROD = 35
REVELEER820_BASE_PREFIX = "reveleer/cms820"

# REVELEER MCMD SFTP Ingestion Job Constants
REVELEERMCMD_SFTP_JOB_ID = "reveleermcmd_sftp_ingestion"
REVELEERMCMD_SCHEDULE_DAY = 1  # Run on the 1st of every month (CMS publishes monthly)
REVELEERMCMD_SCHEDULE_HOUR_DEV = 8
REVELEERMCMD_SCHEDULE_MINUTE_DEV = 40
REVELEERMCMD_SCHEDULE_HOUR_PROD = 8
REVELEERMCMD_SCHEDULE_MINUTE_PROD = 40
REVELEERMCMD_BASE_PREFIX = "reveleer/mcmd"

# REVELEER MSPCOBMA SFTP Ingestion Job Constants
REVELEER_MSPCOBMA_SFTP_JOB_ID = "reveleermspcobma_sftp_ingestion"
REVELEER_MSPCOBMA_SCHEDULE_DAY = (
    1  # Run on the 1st of every month (CMS publishes monthly)
)
REVELEER_MSPCOBMA_SCHEDULE_HOUR_DEV = 8
REVELEER_MSPCOBMA_SCHEDULE_MINUTE_DEV = 45
REVELEER_MSPCOBMA_SCHEDULE_HOUR_PROD = 8
REVELEER_MSPCOBMA_SCHEDULE_MINUTE_PROD = 45
REVELEER_MSPCOBMA_BASE_PREFIX = "reveleer/mspcobma"
REVELEER_RAS_RXHCC_BASE_PREFIX = "reveleer/ras-rxhcc"
REVELEER_BEQ_RESPONSE_BASE_PREFIX = "reveleer/beq-response"
# CAS_ELIGIBILITY SFTP Ingestion Job Constants . get files from sftp and upload to s3 only
CAS_ELIGIBILITY_JOB_ID = "cas_eligibility_sftp_ingestion"
CAS_ELIGIBILITY_SCHEDULE_HOUR_DEV = 10  # Run daily at 10:00 AM
CAS_ELIGIBILITY_SCHEDULE_MINUTE_DEV = 0
CAS_ELIGIBILITY_SCHEDULE_HOUR_PROD = 10  # Run daily at 10:00 AM
CAS_ELIGIBILITY_SCHEDULE_MINUTE_PROD = 0

# Papa Eligibility Export Job Constants
PAPA_ELIGIBILITY_JOB_ID = "papa_eligibility_weekly_export"
PAPA_SCHEDULE_DAY = 6  # Sunday (0=Monday, 6=Sunday)
PAPA_SCHEDULE_HOUR_DEV = 2
PAPA_SCHEDULE_MINUTE_DEV = 0
PAPA_SCHEDULE_HOUR_PROD = 2
PAPA_SCHEDULE_MINUTE_PROD = 0

# Papa group ID for eligibility processing
PAPA_GROUP_ID = "HMH8879"

# Papa 837 SFTP Ingestion Job Constants
PAPA_837_INGESTION_JOB_ID = "papa_837_ingestion"

PAPA_SFTP_UPLOAD_MOVE = True


# ZELIS Connecture Provider Export Job Constants (Monthly on the 8th)
ZELIS_CONNECTURE_PROVIDER_JOB_ID = "zelis_connecture_monthly_export"
ZELIS_CONNECTURE_PROVIDER_SCHEDULE_DAY = 8
ZELIS_CONNECTURE_PROVIDER_SCHEDULE_HOUR_DEV = 2
ZELIS_CONNECTURE_PROVIDER_SCHEDULE_MINUTE_DEV = 0
ZELIS_CONNECTURE_PROVIDER_SCHEDULE_HOUR_PROD = 2
ZELIS_CONNECTURE_PROVIDER_SCHEDULE_MINUTE_PROD = 0
# Environment variable to enable/disable ZELIS Connecture Provider job
ENV_ENABLE_ZELIS_CONNECTURE_PROVIDER = "ENABLE_ZELIS_CONNECTURE_PROVIDER"
# ZELIS Connecture Provider group ID for provider demographic processing
ZELIS_CONNECTURE_PROVIDER_GROUP_ID = "HMH8879"

# Nations Benefit Eligibility Export Job Constants (Weekly on Mondays at 6:30 AM CST / 12:30 PM UTC)
NATIONS_BENEFIT_ELIGIBILITY_JOB_ID = "nations_benefit_eligibility_weekly_export"
NATIONS_BENEFIT_SCHEDULE_DAY_OF_WEEK = 0  # Monday
NATIONS_BENEFIT_SCHEDULE_HOUR_DEV = 12  # 12:30 PM UTC = 6:30 AM CST
NATIONS_BENEFIT_SCHEDULE_MINUTE_DEV = 30
NATIONS_BENEFIT_SCHEDULE_HOUR_PROD = 12  # 12:30 PM UTC = 6:30 AM CST
NATIONS_BENEFIT_SCHEDULE_MINUTE_PROD = 30
NATIONS_BENEFIT_GROUP_ID = "HMH8879"

# AMPS Eligibility Export Job Constants (Daily at 6:30 AM CST / 12:30 PM UTC)
AMPS_ELIGIBILITY_JOB_ID = "amps_eligibility_daily_export"
AMPS_SCHEDULE_HOUR_DEV = 12  # 12:30 PM UTC = 6:30 AM CST
AMPS_SCHEDULE_MINUTE_DEV = 30
AMPS_SCHEDULE_HOUR_PROD = 12  # 12:30 PM UTC = 6:30 AM CST
AMPS_SCHEDULE_MINUTE_PROD = 30

# Cervey Eligibility Export Job Constants
CERVEY_ELIGIBILITY_JOB_ID = "cervey_eligibility_weekly_export"
CERVEY_SCHEDULE_DAY_OF_WEEK = 0  # Run every Monday (0=Monday, 6=Sunday)
CERVEY_SCHEDULE_HOUR_DEV = 23
CERVEY_SCHEDULE_MINUTE_DEV = 0
CERVEY_SCHEDULE_HOUR_PROD = 23
CERVEY_SCHEDULE_MINUTE_PROD = 0

# Cervey AR Type for eligibility processing
CERVEY_AR_TYPE = "NWAECH"
CERVEY_EXCLUDED_GROUP = "HMH8879"

# Cervey Eligibility Job Feature Flag
ENV_ENABLE_CERVEY_ELIGIBILITY = "ENABLE_CERVEY_ELIGIBILITY"

# SQS Configuration Constants
SQS_LISTENER_JOB_ID = "sqs_listener"
SQS_MAX_MESSAGES_PER_POLL = 10
SQS_WAIT_TIME_SECONDS = 20
SQS_VISIBILITY_TIMEOUT = 300  # 5 minutes
SQS_MAX_WORKERS = 5
SQS_HEALTH_CHECK_INTERVAL = 300  # 5 minutes

# MedWatch Configuration
MEDWATCH_GROUP_ID = (
    "BVHC,MHR1,HSK,IRH,OMPHY,ZHR1,ZS"  # MedWatch group ID for eligibility
)
MEDWATCH_SFTP_S3_JOB_ID = "medwatch_sftp_s3_job"

# CMS Provider Directory PDF Generation Job Constants
CMS_DIRECTORY_JOB_ID = "cms_directory_pdf_daily_generation"
CMS_DIRECTORY_SCHEDULE_HOUR_DEV = 0  # 12:15 AM in development
CMS_DIRECTORY_SCHEDULE_MINUTE_DEV = 15
CMS_DIRECTORY_SCHEDULE_HOUR_PROD = 0  # 12:15 AM in production
CMS_DIRECTORY_SCHEDULE_MINUTE_PROD = 15
# Environment variable to enable/disable CMS Directory scheduled job
ENV_ENABLE_CMS_DIRECTORY_JOB = "ENABLE_CMS_DIRECTORY_JOB"

# MEA Layout Version Configuration
MEA_V2_EFFECTIVE_DATE = date(2026, 1, 1)  # January 1, 2026

# Environment variable to enable/disable Medxoom Eligibility file export job
ENV_ENABLE_MEDXOOM_ELIGIBILITY = "ENABLE_MEDXOOM_ELIGIBILITY"


def should_use_mea_v2() -> bool:
    """
    Determine if MEA v2 layout should be used.

    Version Selection Logic:
    - Development/QA environment: Always use v2 (for testing)
    - Production/Staging: Use v2 only if current date >= January 1, 2026

    This allows development/testing of v2 format before production cutover.

    Returns:
        bool: True if MEA v2 layout should be used, False for v1
    """
    current_env = os.getenv(API_ENV, "").lower()
    return (
        current_env in [DEV_API_ENV, QA_API_ENV]
        or date.today() >= MEA_V2_EFFECTIVE_DATE
    )


SCRIPIUS_SCHEDULE_HOUR = 1
SCRIPIUS_SCHEDULE_MINUTE = 0
SCRIPIUS_EDI_JOB_ID = "scripius_edi_834_job"

# Cigna 834 EDI Export Job Constants (Daily at 12:30 UTC, production only)
CIGNA_EDI_834_JOB_ID = "cigna_edi_834_job"
CIGNA_834_SCHEDULE_HOUR = 12  # 12:30 UTC
CIGNA_834_SCHEDULE_MINUTE = 30

# Environment variable to enable/disable Cigna 834 scheduled job
ENV_ENABLE_CIGNA_834_JOB = "ENABLE_CIGNA_834_JOB"

# Diagnosis Procedure Claim Export Job Constants
DIAGNOSIS_PROCEDURE_CLAIM_JOB_ID = "diagnosis_procedure_claim_weekly_export"
DIAGNOSIS_PROCEDURE_CLAIM_SCHEDULE_DAY_OF_WEEK = (
    0  # Run every Monday (0=Monday, 6=Sunday)
)
DIAGNOSIS_PROCEDURE_CLAIM_SCHEDULE_HOUR_DEV = 6
DIAGNOSIS_PROCEDURE_CLAIM_SCHEDULE_MINUTE_DEV = 0
DIAGNOSIS_PROCEDURE_CLAIM_SCHEDULE_HOUR_PROD = 6
DIAGNOSIS_PROCEDURE_CLAIM_SCHEDULE_MINUTE_PROD = 0
DIAGNOSIS_PROCEDURE_CLAIM_GROUP_ID = "HMH8879"  # Group ID for paid claims
ENV_ENABLE_DIAGNOSIS_PROCEDURE_CLAIM = "ENABLE_DIAGNOSIS_PROCEDURE_CLAIM"

# Cigna Claims Export Job Constants (Monthly - runs on 1st of each month for prior month)
CIGNA_CLAIMS_JOB_ID = "cigna_claims_monthly_export"
CIGNA_CLAIMS_SCHEDULE_DAY = 1  # 1st day of each month
CIGNA_CLAIMS_SCHEDULE_HOUR_DEV = 12
CIGNA_CLAIMS_SCHEDULE_MINUTE_DEV = 0
CIGNA_CLAIMS_SCHEDULE_HOUR_PROD = 11
CIGNA_CLAIMS_SCHEDULE_MINUTE_PROD = 0
CIGNA_CLAIMS_BASE_PREFIX = "cigna-claims"

# Environment variable to enable/disable Cigna Claims scheduled job
ENV_ENABLE_CIGNA_CLAIMS_JOB = "ENABLE_CIGNA_CLAIMS_JOB"

# Sunfire Export Job Constants (Monthly - runs on second Friday of each month)
SUNFIRE_EXPORT_JOB_ID = "sunfire_provider_monthly_export"
SUNFIRE_SCHEDULE_HOUR_DEV = 10
SUNFIRE_SCHEDULE_MINUTE_DEV = 0
SUNFIRE_SCHEDULE_HOUR_PROD = 9
SUNFIRE_SCHEDULE_MINUTE_PROD = 0
SUNFIRE_CONTRACT_ID = "H8879"

# Nomi ID Card Export Job Constants (Daily at 7:00 AM)
NOMI_IDCARD_JOB_ID = "nomi_idcard_daily_export"
NOMI_IDCARD_SCHEDULE_HOUR_DEV = 7
NOMI_IDCARD_SCHEDULE_MINUTE_DEV = 0
NOMI_IDCARD_SCHEDULE_HOUR_PROD = 7
NOMI_IDCARD_SCHEDULE_MINUTE_PROD = 0
ENV_ENABLE_NOMI_IDCARD_JOB = "ENABLE_NOMI_IDCARD_JOB"

# Medxoom Accumulator Export Job Constants (Daily at 7:00 AM)
MEDXOOM_ACCUMULATOR_JOB_ID = "medxoom_accumulator_daily_export"
MEDXOOM_ACCUMULATOR_SCHEDULE_HOUR_DEV = 7
MEDXOOM_ACCUMULATOR_SCHEDULE_MINUTE_DEV = 0
MEDXOOM_ACCUMULATOR_SCHEDULE_HOUR_PROD = 7
MEDXOOM_ACCUMULATOR_SCHEDULE_MINUTE_PROD = 0
# Environment variable to enable/disable Medxoom Accumulator scheduled job
ENV_ENABLE_MEDXOOM_ACCUMULATOR = "ENABLE_MEDXOOM_ACCUMULATOR"
# Cervey Accumulator Export Job Constants (Daily at 10:30 AM)
CERVEY_ACCUMULATOR_JOB_ID = "cervey_accumulator_daily_export"
CERVEY_ACCUMULATOR_SCHEDULE_HOUR_DEV = 10
CERVEY_ACCUMULATOR_SCHEDULE_MINUTE_DEV = 30
CERVEY_ACCUMULATOR_SCHEDULE_HOUR_PROD = 10
CERVEY_ACCUMULATOR_SCHEDULE_MINUTE_PROD = 30
# Environment variable to enable/disable Cervey Accumulator scheduled job
ENV_ENABLE_CERVEY_ACCUMULATOR = "ENABLE_CERVEY_ACCUMULATOR"

# Medxoom Eligibility Export Job Constants
MEDXOOM_ELIGIBILITY_JOB_ID = "medxoom_eligibility_daily_export"
MEDXOOM_ELIGIBILITY_SCHEDULE_HOUR_DEV = 9
MEDXOOM_ELIGIBILITY_SCHEDULE_MINUTE_DEV = 0
MEDXOOM_ELIGIBILITY_SCHEDULE_HOUR_PROD = 9
MEDXOOM_ELIGIBILITY_SCHEDULE_MINUTE_PROD = 0
# Medxoom Claims Export Job Constants (Daily at 11:00 PM)
MEDXOOM_EXPORT_JOB_ID = "medxoom_claims_daily_export"
MEDXOOM_SCHEDULE_HOUR_DEV = 23
MEDXOOM_SCHEDULE_MINUTE_DEV = 0
MEDXOOM_SCHEDULE_HOUR_PROD = 23
MEDXOOM_SCHEDULE_MINUTE_PROD = 0
ENV_ENABLE_MEDXOOM_EXPORT = "ENABLE_MEDXOOM_EXPORT"
# Environment variable to enable/disable Medxoom Eligibility scheduled job
ENV_ENABLE_MEDXOOM_ELIGIBILITY = "ENABLE_MEDXOOM_ELIGIBILITY"

# AKOS Eligibility Export Job Constants (Weekly on Mondays at 11:00 PM)
AKOS_ELIGIBILITY_JOB_ID = "akos_eligibility_weekly_export"
AKOS_SCHEDULE_DAY_OF_WEEK = 0  # Run every Monday (0=Monday, 6=Sunday)
AKOS_SCHEDULE_HOUR_DEV = 23
AKOS_SCHEDULE_MINUTE_DEV = 0
AKOS_SCHEDULE_HOUR_PROD = 23
AKOS_SCHEDULE_MINUTE_PROD = 0
# Environment variable to enable/disable AKOS Eligibility scheduled job
ENV_ENABLE_AKOS_ELIGIBILITY_JOB = "ENABLE_AKOS_ELIGIBILITY_JOB"


# SDS Eligibility Export Job Constants (Weekly on Mondays)
SDS_ELIGIBILITY_JOB_ID = "sds_eligibility_weekly_export"
SDS_SCHEDULE_DAY_OF_WEEK = 0  # Run every Monday (0=Monday, 6=Sunday)
SDS_SCHEDULE_HOUR_DEV = 8
SDS_SCHEDULE_MINUTE_DEV = 0
SDS_SCHEDULE_HOUR_PROD = 7
SDS_SCHEDULE_MINUTE_PROD = 30
# Environment variable to enable/disable SDS Eligibility scheduled job
ENV_ENABLE_SDS_ELIGIBILITY = "ENABLE_SDS_ELIGIBILITY"

# SDS Claim Status SFTP Delivery Job Constants (Daily)
# CoreAPI drops .csv files in s3://<S3_BUCKET>/<SDS_CLAIM_STATUS_S3_PREFIX>,
# this job delivers them to the SDS SFTP server.
SDS_CLAIM_STATUS_SFTP_JOB_ID = "sds_claim_status_sftp_delivery"
SDS_CLAIM_STATUS_SCHEDULE_HOUR_DEV = 9
SDS_CLAIM_STATUS_SCHEDULE_MINUTE_DEV = 0
SDS_CLAIM_STATUS_SCHEDULE_HOUR_PROD = 8
SDS_CLAIM_STATUS_SCHEDULE_MINUTE_PROD = 0
ENV_ENABLE_SDS_CLAIM_STATUS_SFTP = "ENABLE_SDS_CLAIM_STATUS_SFTP"

# S3 layout for SDS claim status files (written by CoreAPI, delivered by this app)
SDS_CLAIM_STATUS_S3_PREFIX = "sds/claim-status/"
SDS_CLAIM_STATUS_PROCESSED_PREFIX = "sds/claim-status/processed/"

# SDS claim status file format — 49 comma-delimited CSV columns with header row
SDS_CLAIM_STATUS_EXPECTED_COLUMNS = 49
SDS_CLAIM_STATUS_DELIMITER = ","

# Retry policy for SDS SFTP uploads: 3 attempts, exponential backoff
SDS_CLAIM_STATUS_MAX_UPLOAD_RETRIES = 3
SDS_CLAIM_STATUS_RETRY_BACKOFFS_SECONDS = (30, 60, 120)

# CAS to Cervey Eligibility Export Job Constants (Daily at 1:00 PM)
CAS_TO_CERVEY_ELIGIBILITY_JOB_ID = "cas_to_cervey_eligibility_daily_export"
CAS_TO_CERVEY_SCHEDULE_HOUR_DEV = 13
CAS_TO_CERVEY_SCHEDULE_MINUTE_DEV = 0
CAS_TO_CERVEY_SCHEDULE_HOUR_PROD = 13
CAS_TO_CERVEY_SCHEDULE_MINUTE_PROD = 0
# Environment variable to enable/disable CAS to Cervey Eligibility scheduled job
ENV_ENABLE_CAS_TO_CERVEY_ELIGIBILITY = "ENABLE_CAS_TO_CERVEY_ELIGIBILITY"

# Cervey RX Claim Export Job Constants (Daily at 7:00 AM, pulls previous day's data)
CERVEY_RX_CLAIM_JOB_ID = "cervey_rx_claim_daily_export"
CERVEY_RX_CLAIM_SCHEDULE_HOUR_DEV = 7
CERVEY_RX_CLAIM_SCHEDULE_MINUTE_DEV = 0
CERVEY_RX_CLAIM_SCHEDULE_HOUR_PROD = 7
CERVEY_RX_CLAIM_SCHEDULE_MINUTE_PROD = 0
# Environment variable to enable/disable Cervey RX Claim export job
ENV_ENABLE_CERVEY_RX_CLAIM = "ENABLE_CERVEY_RX_CLAIM"

# Baldwin County Eligibility Ingestion Job Constants (Weekly on Mondays at 1:00 PM CST)
BALDWIN_COUNTY_ELIGIBILITY_JOB_ID = "baldwin_county_eligibility_weekly_ingestion"
BALDWIN_COUNTY_SCHEDULE_DAY_OF_WEEK = 0  # Run every Monday (0=Monday, 6=Sunday)
BALDWIN_COUNTY_SCHEDULE_HOUR_DEV = 13  # 1:00 PM CST
BALDWIN_COUNTY_SCHEDULE_MINUTE_DEV = 0
BALDWIN_COUNTY_SCHEDULE_HOUR_PROD = 13  # 1:00 PM CST
BALDWIN_COUNTY_SCHEDULE_MINUTE_PROD = 0
BALDWIN_COUNTY_BASE_PREFIX = "baldwin-county"
# Environment variable to enable/disable Baldwin County Eligibility scheduled job
ENV_ENABLE_BALDWIN_COUNTY_ELIGIBILITY = "ENABLE_BALDWIN_COUNTY_ELIGIBILITY"
