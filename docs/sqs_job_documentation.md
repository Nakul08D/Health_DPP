# SQS Job Triggering System Documentation

## Table of Contents
- [Overview](#overview)
- [Architecture & Strategy](#architecture--strategy)
- [Message Format Standards](#message-format-standards)
- [Available Jobs](#available-jobs)
- [Usage Examples](#usage-examples)
- [Error Handling](#error-handling)
- [Best Practices](#best-practices)

## Overview

The SQS Job Triggering System allows independent execution of data processing jobs through AWS SQS messages.
This system decouples job scheduling from job execution, enabling:

- **On-demand job triggering** from external systems
- **Retry mechanisms** with dead letter queues
- **Horizontal scaling** of job processing
- **Event-driven architecture** for better system integration
- **Independent job execution** without scheduler dependencies

> **Documentation Status**: This document covers the most commonly used jobs. The system currently supports **33 registered job types**
> (see [Summary of Available Jobs](#summary-of-available-jobs) for the complete list). Some jobs may have limited documentation.
> For the authoritative list of available jobs, refer to `app/services/sqs_job_dispatcher.py`.

## Architecture & Strategy

### Core Components

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   External      │    │   AWS SQS       │    │   SQS Listener  │
│   Systems       │───▶│   Queue         │───▶│   Service       │
│                 │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                                        │
                                                        ▼
                                              ┌─────────────────┐
                                              │   Job           │
                                              │   Dispatcher    │
                                              │                 │
                                              └─────────────────┘
                                                        │
                                                        ▼
                              ┌─────────────────────────────────────────┐
                              │           Individual Jobs               │
                              │  ┌─────────┐ ┌─────────┐ ┌─────────┐   │
                              │  │ SFTP    │ │ EDI     │ │ Export  │   │
                              │  │ Ingest  │ │ Process │ │ Jobs    │   │
                              │  └─────────┘ └─────────┘ └─────────┘   │
                              └─────────────────────────────────────────┘
```

### Strategy Benefits

1. **Decoupling**: Jobs can be triggered independently of the scheduler
2. **Scalability**: Multiple workers can process jobs concurrently
3. **Reliability**: SQS provides message durability and retry mechanisms
4. **Monitoring**: Built-in AWS CloudWatch metrics for queue monitoring
5. **Flexibility**: Different job types can have different processing requirements

### Execution Strategy

- **Concurrent Processing**: Uses ThreadPoolExecutor with configurable workers (default: 5)
- **Message Visibility**: 300-second timeout prevents duplicate processing
- **Error Handling**: Failed jobs remain in queue for retry or manual inspection
- **Long Polling**: 20-second wait reduces API calls and improves responsiveness
- **Batch Processing**: Processes up to 10 messages per poll cycle

## Message Format Standards

All SQS messages must follow this JSON structure:

```json
{
  "job_type": "string",           // Required: Job type identifier
  "job_id": "string",            // Optional: Unique job identifier (auto-generated if not provided)
  "timestamp": "ISO 8601",       // Optional: Job creation timestamp (auto-generated)
  "description": "string",       // Optional: Human-readable job description
  "parameters": {                // Optional: Job-specific parameters
    "key": "value"
  }
}
```

### Common Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `job_type` | string | Yes | Identifies which job to execute |
| `job_id` | string | No | Unique identifier (auto-generated if missing) |
| `timestamp` | string | No | ISO 8601 timestamp (auto-generated) |
| `description` | string | No | Human-readable description |
| `parameters` | object | No | Job-specific configuration |

## Available Jobs

### 1. SFTP Ingestion Jobs

#### Remote File Deletion Behavior

All SFTP ingestion jobs support configurable remote file deletion after successful S3 upload. The deletion behavior follows this priority order:

1. **Vendor Config Setting**: `delete_remote_after_success` in `vendor_sftp_config.py`
   - Example: Cervey Paid Claims explicitly sets `delete_remote_after_success: false`
2. **Vendor-Specific Environment Variable**: `{VENDOR_NAME}_DELETE_REMOTE_AFTER_SUCCESS`
   - Example: `CERVEY_PAIDCLAIMS_DELETE_REMOTE_AFTER_SUCCESS=true`
3. **Global Environment Variable**: `DELETE_REMOTE_AFTER_SUCCESS`
   - Default: `false` (files are NOT deleted unless explicitly configured)

**Default Behavior for ALL Vendors**: Files are **NOT deleted** from SFTP after successful upload unless explicitly configured.

**Configuration Examples**:
```bash
# Global setting (applies to all vendors without specific config)
DELETE_REMOTE_AFTER_SUCCESS=false

# Vendor-specific override (takes precedence over global)
CAS_DELETE_REMOTE_AFTER_SUCCESS=true
CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS=false
```

**Important Notes**:
- Files are only deleted after **successful** S3 upload
- If S3 upload fails, remote files are always preserved
- Vendor config settings (in `vendor_sftp_config.py`) override environment variables
- Check individual job documentation for vendor-specific deletion behavior

---

#### 1.1 Generic SFTP Ingestion
**Job Type**: `sftp_ingestion`

Executes the legacy SFTP ingestion process for all configured vendors.

```json
{
  "job_type": "sftp_ingestion",
  "job_id": "sftp_daily_20241104",
  "description": "Daily SFTP ingestion for all vendors",
  "parameters": {}
}
```

**Parameters**: None required

#### 1.2 Vendor-Specific SFTP Ingestion
**Job Type**: `sftp_vendor_ingestion`

Executes SFTP ingestion for a specific vendor.

```json
{
  "job_type": "sftp_vendor_ingestion",
  "job_id": "sftp_reveleer_20241104",
  "description": "SFTP ingestion for Reveleer vendor",
  "parameters": {
    "vendor_name": "vba"
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `vendor_name` | string | Yes | Name of the vendor to process |

**Supported Vendors**: `vba`, `connecture` etc.

#### 1.3 Connecture Hourly Ingestion
**Job Type**: `connecture_hourly_ingestion`

Executes hourly SFTP ingestion specifically for Connecture.

```json
{
  "job_type": "connecture_hourly_ingestion",
  "job_id": "connecture_hourly_20241104_14",
  "description": "Hourly Connecture SFTP ingestion",
  "parameters": {}
}
```

**Parameters**: None required

#### 1.4 CAS Daily Ingestion
**Job Type**: `cas_daily_ingestion`

Executes daily SFTP ingestion for CAS vendor (accumulator files).

```json
{
  "job_type": "cas_daily_ingestion",
  "job_id": "cas_daily_20260217",
  "description": "Daily CAS SFTP ingestion",
  "parameters": {}
}
```

**Parameters**: None required

**Source**: CAS SFTP `/Seva Rx/Accumulators/Prod`
**Destination**: S3 `cas/{YYYYMMDD}/` (date-based folder structure)
  - Example: `cas/20260319/CAS_Accums_20260319.txt`

---

#### 1.5 CAS Eligibility SFTP Ingestion
**Job Type**: `cas_eligibility_sftp_ingestion`

Executes daily SFTP ingestion for CAS eligibility files (for Cervey import).

```json
{
  "job_type": "cas_eligibility_sftp_ingestion",
  "job_id": "cas_eligibility_sftp_20260318",
  "description": "CAS Eligibility SFTP ingestion for Cervey import",
  "parameters": {}
}
```

**Parameters**: None required

**Schedule**: Daily at 10:00 AM (defined in `app/constants.py`)
**Source**: CAS SFTP `/Seva Rx/Eligibility/Prod`
**Destination**: S3 `cas-eligibility/`
**Configuration**: Uses `CAS_ELIGIBILITY_*` environment variables
**Function**: `app.jobs.sftp_ingestion.run_cas_eligibility_ingestion()`

**Environment Variables Required**:
- `CAS_ELIGIBILITY_SFTP_HOST`
- `CAS_ELIGIBILITY_SFTP_PORT`
- `CAS_ELIGIBILITY_SFTP_USER`
- `CAS_ELIGIBILITY_REMOTE_PATH`
- `CAS_ELIGIBILITY_SECRET_NAME`
- `CAS_ELIGIBILITY_BASE_PREFIX`

**Notes**:
- Runs daily to fetch CAS files from SFTP server
- Uploads files to S3 with proper organization
- **Remote File Deletion**: Files ARE deleted from remote server after successful transfer (CAS has hardcoded default `delete_remote_after_success: true`)
- Can be overridden via `CAS_DELETE_REMOTE_AFTER_SUCCESS` environment variable
- Uses CAS-specific configuration from vendor SFTP config
- Comprehensive logging with [CAS] prefix for easy monitoring

#### 1.5 Reveleerlishist Ingestion
**Job Type**: `reveleerlishist_ingestion`

Executes monthly SFTP ingestion for Reveleerlishist vendor.

```json
{
  "job_type": "reveleerlishist_ingestion",
  "job_id": "reveleerlishist_monthly_20241104",
  "description": "Monthly Reveleerlishist SFTP ingestion",
  "parameters": {}
}
```

**Parameters**: None required

#### 1.6 Papa 837 Ingestion
**Job Type**: `papa_837_ingestion`

```json
{
  "job_type": "papa_837_ingestion",
  "job_id": "papa_837_20260411_001",
  "description": "Papa 837 ingestion"
}
```

**Parameters**: None required

#### 1.7 Cervey Paid Claims Ingestion
**Job Type**: `cervey_paidclaims_ingestion`

Executes SFTP ingestion for Cervey Paid Claims vendor. Downloads paid claims files from Cervey SFTP server and uploads them to S3.

```json
{
  "job_type": "cervey_paidclaims_ingestion",
  "job_id": "cervey_paidclaims_20260312",
  "description": "Cervey Paid Claims SFTP ingestion",
  "parameters": {}
}
```

**Parameters**: None required

**Notes**:
- Downloads files from Cervey SFTP remote directory (configured in `vendor_sftp_config.py` under `PAIDCLAIMS.remote_directory`)
- Uploads to S3 with date-based organization: `{s3_prefix}/YYYY-MM-DD/`
- Uses password authentication (not key-based)
- **Remote File Deletion**: Files are NOT deleted from remote server after successful transfer (configured via `delete_remote_after_success: false` in vendor config)
- Automatically skips files already processed (checks S3 for duplicates)
- Comprehensive logging with [CERVEY_PAIDCLAIMS] prefix for easy monitoring
- Parallel file transfer using ThreadPoolExecutor for improved performance

**Configuration Source**:
- **Vendor Config**: `vendor_sftp_config.py` → `cervey` → `PAIDCLAIMS` section
- **AWS Secret**: `cervey-sftp-cred` (contains SFTP host, username, and password)
- **Secret Key Mappings**: Defined in `vendor_sftp_config.py` under `secret_keys`
- **Remote Path**: Configured in `sftp_settings.PAIDCLAIMS.remote_directory` (dev) or `remote_directory_prod` (prod)
- **S3 Prefix**: Configured in `sftp_settings.PAIDCLAIMS.s3_prefix`

---

### 2. Export Jobs

#### 2.1 MEA Reveleer Export
**Job Type**: `mea_reveleer_export`

Exports MEA data for Reveleer vendor.

```json
{
  "job_type": "mea_reveleer_export",
  "job_id": "mea_reveleer_20241104",
  "description": "MEA export for Reveleer",
  "parameters": {}
}
```

**Parameters**: None required (uses environment configuration)

#### 2.2 Avesis EDI Export
**Job Type**: `avesis_edi_export`

Exports EDI files for Avesis vendor.

```json
{
  "job_type": "avesis_edi_export",
  "job_id": "avesis_edi_20241104",
  "description": "Avesis EDI 834 export",
  "parameters": {
    "page": 1,
    "limit": 100,
    "upload_to_sftp": true
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `page` | integer | No | Starting page number (default: 1) |
| `limit` | integer | No | Records per page limit |
| `upload_to_sftp` | boolean | No | Whether to upload to SFTP (default: true) |
| `date_from` | string | No | Date filter in YYYY-MM-DD format |
| `date_to` | string | No | Date filter in YYYY-MM-DD format |

#### 2.3 Papa Eligibility Export
**Job Type**: `papa_eligibility_export`

Exports eligibility files for Papa vendor.

```json
{
  "job_type": "papa_eligibility_export",
  "job_id": "papa_eligibility_20241104",
  "description": "Weekly Papa eligibility export",
  "parameters": {
    "group_id": "HMH8879",
    "api_params": {
      "limit": 100
    }
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `group_id` | string | No | Group ID filter (default: "HMH8879") |
| `api_params` | object | No | Additional API parameters |

#### 2.4 CapitalRX Eligibility Export
**Job Type**: `capitalrx_eligibility_export`

Processes CapitalRX eligibility files from S3 to SFTP.

```json
{
  "job_type": "capitalrx_eligibility_export",
  "job_id": "capitalrx_eligibility_20241104",
  "description": "CapitalRX eligibility file processing",
  "parameters": {
    "s3_prefix": "capitalrx/eligibility/",
    "max_files": 10
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `s3_prefix` | string | No | S3 prefix to filter files |
| `max_files` | integer | No | Maximum files to process |

#### 2.5 Nations Benefit Eligibility Export
**Job Type**: `nations_benefit_eligibility_export`

Exports eligibility files for Nations Benefit vendor.

```json
{
  "job_type": "nations_benefit_eligibility_export",
  "job_id": "nations_benefit_20241104",
  "description": "Nations Benefit eligibility export",
  "parameters": {
    "group_id": "HMH8879",
    "api_params": {
      "page": 1,
      "limit": 100
    }
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `group_id` | string | No | Group ID (default: "HMH8879") |
| `api_params` | object | No | API query parameters |
| `output_dir` | string | No | Output directory path |

#### 2.6 Cervey Eligibility Export
**Job Type**: `cervey_eligibility_export`

Exports eligibility files for Cervey vendor. Runs weekly on Mondays and fetches data for the previous 7 days.

```json
{
  "job_type": "cervey_eligibility_export",
  "job_id": "cervey_eligibility_20241125",
  "description": "Weekly Cervey eligibility export",
  "parameters": {}
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `date_from` | string | No | Start date filter (YYYY-MM-DD). Defaults to system date if not provided |
| `date_to` | string | No | End date filter (YYYY-MM-DD). Defaults to system date if not provided |

**Notes**:
- Automatically fetches ALL member records across all pages from the API
- Filters by AR Type: "NWAECH"
- Excludes group: "HMH8879"
- In local environment: saves to `app/output/cervey_eligibility/`
- In dev/prod: uploads to S3 and SFTP, then cleans up local files

#### 2.7 MedWatch Eligibility Export
**Job Type**: `medwatch_eligibility_export`

Exports eligibility files for MedWatch vendor. Processes multiple group IDs.

```json
{
  "job_type": "medwatch_eligibility_export",
  "job_id": "medwatch_eligibility_20241125",
  "description": "Daily MedWatch eligibility export",
  "parameters": {
    "group_id": "BVHC,MHR1,HSK,IRH,OMPHY,ZHR1,ZS",
    "date_from": "2024-11-25",
    "date_to": "2024-11-25"
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `group_id` | string | No | Comma-separated group IDs (default: "BVHC,MHR1,HSK,IRH,OMPHY,ZHR1,ZS") |
| `date_from` | string | No | Start date filter (YYYY-MM-DD). Defaults to system date if not provided |
| `date_to` | string | No | End date filter (YYYY-MM-DD). Defaults to system date if not provided |

**Notes**:
- Automatically fetches ALL member records across all pages from the API
- Supports multiple group IDs in a single export
- In local environment: saves to `app/output/medwatch_eligibility/`
- In dev/prod: uploads to S3 and SFTP, then cleans up local files

#### 2.8 Cigna Claims Export
**Job Type**: `cigna_claims_export`

Exports claims data from Cigna API. Runs monthly to export prior month's claims data.

```json
{
  "job_type": "cigna_claims_export",
  "job_id": "cigna_claims_20250125",
  "description": "Monthly Cigna claims export for January 2025",
  "parameters": {
    "paid_date_from": "2025-01-01",
    "paid_date_to": "2025-01-31"
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `paid_date_from` | string | No | Start date for paid claims (YYYY-MM-DD). Defaults to prior month if not provided |
| `paid_date_to` | string | No | End date for paid claims (YYYY-MM-DD). Defaults to prior month if not provided |
| `group_id` | string | No | Optional group ID filter |

**Notes**:
- Automatically fetches ALL claims across all pages from the Cigna API
- Uses pagination with proper handling of `page`, `limit`, `total`, `total_pages`
- If dates not provided, automatically uses prior month's date range
- In local environment: saves to `app/output/cigna_claims/`
- In dev/prod: uploads to S3 and SFTP, then cleans up local files
- Returns exit code: 0 for success, 1 for failure

#### 2.9 Nomi ID Card Export
**Job Type**: `nomi_idcard_export`

Exports member ID card data for Nomi vendor. Generates ID card files with member information.

```json
{
  "job_type": "nomi_idcard_export",
  "job_id": "nomi_idcard_20250119",
  "description": "Nomi ID Card export",
  "parameters": {}
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `group_id` | string | No | Optional group ID filter |
| `date_from` | string | No | Start date filter (YYYY-MM-DD) |
| `date_to` | string | No | End date filter (YYYY-MM-DD) |

**Notes**:
- Fetches member data from Core API
- Generates ID card files in vendor-specific format
- In local environment: saves to `app/output/nomi_idcard/`
- In dev/prod: uploads to S3 and SFTP, then cleans up local files
- Returns exit code: 0 for success, 1 for failure

#### 2.10 NOMI Payment Export
**Job Type**: `nomi_payment_export`

Exports payment data for NOMI vendor. Fetches payment records from the Core API and generates a delimited text file in NOMI's payment file format (HDR, PAY, EOB, CLP, SVC, ADJ, TRL records).

```json
{
  "job_type": "nomi_payment_export",
  "parameters": {
    "paid_date": "2026-03-20"
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `paid_date` | string | No | Payment date filter (YYYY-MM-DD). When omitted, the API returns all available records. |

**Notes**:
- `paid_date` is optional — omit `parameters` entirely or leave `paid_date` out to fetch all records
- In local environment: saves to `app/output/nomi_payment/`, S3 and SFTP uploads skipped
- In dev/QA environment: uploads to S3 and SFTP (test paths), then cleans up local file
- In production: uploads to S3 and SFTP (prod paths), then cleans up local file
- SFTP uses `nomi-idcard` vendor credentials; payments sub-config selects the remote directory

#### 2.11 AKOS Eligibility Export
**Job Type**: `akos_eligibility_export`

Exports eligibility files for AKOS vendor. Generates VPC (Vision Plus Care) and DPC (Dental Plus Care) eligibility files with member information.

```json
{
  "job_type": "akos_eligibility_export",
  "job_id": "akos_eligibility_20260202",
  "description": "Daily AKOS eligibility export",
  "parameters": {}
}
```

**Parameters**: None required (uses environment configuration)

**Features**:
- Generates two file types: VPC (Vision) and DPC (Dental)
- Fetches member data from Core API with automatic pagination
- Validates date fields (DOB, Effective_Date, Term_Date) using YYYY-MM-DD format
- Filters members by AR Type and Group ID based on file type
- Generates pipe-delimited (|) text files with headers

**File Types**:
- **VPC (Vision Plus Care)**: AR Type = "NWAECH", excludes Group ID "HMH8879"
- **DPC (Dental Plus Care)**: AR Type = "NWAECH", Group ID = "HMH8879"

**Environment-Specific Behavior**:
- **Local**: Files saved to `app/output/akos_eligibility/` only
- **Development/QA**: Files uploaded to S3 only (SFTP skipped)
- **Production**: Files uploaded to both S3 and SFTP (SFTP required for success)

**File Naming**:
- **Test environments** (local/dev/qa): `Eligibility_{file_type}_TEST_{timestamp}.txt`
- **Production**: `Eligibility_{file_type}_{timestamp}.txt`
- Example: `Eligibility_VPC_TEST_2026_02_02.txt`

**Success Criteria**:
- **Local/Dev/QA**: File generation succeeds
- **Production**: SFTP upload must succeed (S3 is backup/archive)

**Output Fields**:
- External_ID, First_name, Middle_name, Last_name, DOB, Gender
- Member_Type, Subscriber_ID, SSN, Division, Plan
- Effective_Date, Term_Date, Email, Phone numbers
- Address fields, Insurance details, Location, Provider, Company

**Notes**:
- Date validation logs errors but keeps invalid dates in output
- Temp files automatically cleaned up after upload (non-local environments)
- Returns exit code: 0 for success, 1 for failure
- **SFTP Configuration**: Uses `akos-eligibility` vendor config from `vendor_sftp_config.py` (credentials from AWS Secrets Manager)

#### 2.12 SDS Eligibility Export
**Job Type**: `sds_eligibility_export`

Exports eligibility files for Smart Data Solutions (SDS) vendor. Generates pipe-delimited eligibility files with member information.

```json
{
  "job_type": "sds_eligibility_export",
  "job_id": "sds_eligibility_20260204",
  "description": "Weekly SDS eligibility export",
  "parameters": {
    "api_params": {
      "page": 1,
      "limit": 1000
    }
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `api_params` | object | No | Optional API parameters for filtering data |

**Features**:
- Fetches member data from Core API endpoint `/eligibility/sds-eligibility`
- Automatic pagination to fetch ALL member records across all pages
- Generates pipe-delimited (|) text files with headers
- Uses layout configuration from `app/config/sds_eligibility_layout.json`
- Safety limit: stops at 1000 pages to prevent infinite loops

**Environment-Specific Behavior**:
- **Local**: File saved to `app/output/sds_eligibility/` only
- **Development**: File uploaded to S3 only (SFTP upload skipped), then local file cleaned up
- **Production**: File uploaded to both S3 and SFTP, then local file cleaned up

**File Naming**:
- Format: `SDS_Eligibility_{YYYYMMDD}.txt`
- Example: `SDS_Eligibility_20260204.txt`

**SFTP Configuration**:
- **Vendor Config**: `vendor_sftp_config.py` → `sds-eligibility` section
- **AWS Secret**: Secret name configured in `vendor_sftp_config.py` under `secret_name`
- **Remote Directory**: Configured in `sftp_settings.remote_directory` (dev) or `remote_directory_prod` (prod)
- **Credentials**: SFTP host, username, and password retrieved from AWS Secrets Manager using secret key mappings

**S3 Upload**:
- Bucket: Configured via `S3_BUCKET` environment variable
- Metadata: Includes environment, vendor, and file_type tags

**Output Fields** (from layout config):
- Subscriber_ID, Member_ID, Alternate_ID, SSN, Group_Number
- Member_DOB, Member_First_Name, Member_Last_Name, Member_Middle_Initial
- Member_Address, Member_City, Member_State, Member_Zip
- Member_Effective_Date, Member_Termination_Date
- Primary_Network, Primary_Network_Group_Identifier
- Wrap_Network, Wrap_Network_Group_Identifier

**Success Criteria**:
- **Local**: File generation succeeds
- **Development**: S3 upload succeeds
- **Production**: Both S3 and SFTP uploads must succeed

**Notes**:
- Scheduled weekly on Mondays (controlled by `ENABLE_SDS_ELIGIBILITY` flag)
- Temp files automatically cleaned up after upload (non-local environments)
- Returns dict with `success`, `message`, and `job_type` keys
- SFTP client automatically disconnects after upload in production

#### 2.13 CAS to Cervey Eligibility Export
**Job Type**: `cas_to_cervey_eligibility_export`

Exports eligibility files f to Cervey vendor. Generates Excel files with member eligibility information.

```json
{
  "job_type": "cas_to_cervey_eligibility_export",
  "job_id": "cas_to_cervey_eligibility_20260217",
  "description": "CAS to Cervey eligibility export",
  "parameters": {
    "api_params": {
      "page": 1,
      "limit": 1000
    }
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `api_params` | object | No | Optional API parameters for filtering data |

**Features**:
- Fetches member data from Core API endpoint `/eligibility/cas-eligibility`
- Automatic pagination to fetch ALL member records across all pages
- Generates Excel (.xlsx) files with 58 fields as per Cervey specification
- Uses layout configuration from `app/config/cas_to_cervey_eligibility_layout.json`
- Safety limit: stops at 1000 pages to prevent infinite loops
- Field transformations: date formatting, zero padding, max length enforcement

**Environment-Specific Behavior**:
- **Local**: File saved to `app/output/cas_to_cervey_eligibility/` only
- **Development**: File uploaded to S3 only (SFTP upload skipped), then local file cleaned up
- **Production**: File uploaded to both S3 and SFTP, then local file cleaned up

**File Naming**:
- Format: `QualexaMemberimportMMDDYYYY_HHMMSS.xlsx`
- Example: `QualexaMemberimport02172026_143052.xlsx`


**S3 Upload**:
- Bucket: Configured via `S3_BUCKET` environment variable
- Key pattern: `cas_to_cervey/eligibility/{filename}`
- Metadata: Includes environment, vendor, and file_type tags


**Success Criteria**:
- **Local**: File generation succeeds
- **Development**: S3 upload succeeds
- **Production**: Both S3 and SFTP uploads must succeed

**Notes**:
- Excel file generated using pandas DataFrame and openpyxl engine
- Column headers are bold and auto-width adjusted
- Sheet name: "Member Import"
- Temp files automatically cleaned up after upload (non-local environments)
- Returns dict with `success`, `message`, and `job_type` keys
- SFTP client automatically disconnects after upload in production

#### 2.14 Cervey Accumulator Export
**Job Type**: `cervey_accumulator_export`

Exports accumulator data for Cervey vendor. Generates Excel files with member accumulator information including deductibles and out-of-pocket amounts.

```json
{
  "job_type": "cervey_accumulator_export",
  "job_id": "cervey_accumulator_20260320",
  "description": "Daily Cervey accumulator export"
}
```

**Parameters**: None required (uses environment configuration)

**Features**:
- Fetches accumulator data from Core API endpoint `/cervey/accumulator`
- Automatic pagination to fetch ALL accumulator records across all pages
- Generates Excel (.xlsx) files with accumulator details
- Uses layout configuration from `app/config/cervey_accumulator_layout.json`
- Safety limit: stops at 1000 pages to prevent infinite loops

**Environment-Specific Behavior**:
- **Local**: File saved to `app/output/cervey_accumulator/` only
- **Development**: File uploaded to S3 and SFTP, then local file cleaned up
- **Production**: File uploaded to both S3 and SFTP, then local file cleaned up

**File Naming**:
- Format: `CAS_Accums_{YYYYMMDD}.xlsx`
- Example: `CAS_Accums_20260320.xlsx`

**SFTP Configuration**:
- **Vendor Config**: `vendor_sftp_config.py` → `cervey` → `ACCUMULATOR` section
- **AWS Secret**: `cervey-sftp-cred` (contains SFTP host, username, and password)
- **Remote Directory**: `/ClaimsSupport/Accumulator` (both dev and prod)
- **Credentials**: Retrieved from AWS Secrets Manager using secret key mappings

**S3 Upload**:
- Bucket: Configured via `S3_BUCKET` environment variable
- Key pattern: `cervey/accumulator/{filename}`
  - Example: `cervey/accumulator/CAS_Accums_20260320.xlsx`
- Metadata tags:
  - `environment`: API environment (local/development/production)
  - `upload_timestamp`: ISO 8601 timestamp of upload
  - `vendor`: `cervey`
  - `file_type`: `accumulator`

**Output Fields** (20 columns):
- Cardholder ID, SSN, LastName, FirstName, DOB, Gender
- Relationship, Date Of Service
- Amount Applied To Deductible, Amount Applied To OOP
- Benefit Code, File Date, Period Begin, Notes
- Client ID, PersonCode, Plan Pd Amt
- Alternate ID, Member SSN, Unique Key

**Success Criteria**:
- **Local**: File generation succeeds
- **Development/Production**: Both S3 and SFTP uploads must succeed

**Notes**:
- Scheduled daily at 10:30 AM
- Excel file generated using pandas DataFrame and openpyxl engine
- Column headers included in output
- Temp files automatically cleaned up after upload (non-local environments)
- Returns exit code: 0 for success, 1 for failure
- SFTP client automatically disconnects after upload

---

### 3. PDF Generation Jobs

#### 3.1 CMS Provider Directory PDF Generation
**Job Type**: `cms_directory_pdf_daily_generation`

Generates the CMS-compliant Provider Directory PDF with all network providers. This job fetches provider data from Core API, generates a formatted PDF, and uploads it to S3.

```json
{
  "job_type": "cms_directory_pdf_daily_generation",
  "job_id": "cms_directory_pdf_20241223",
  "description": "Daily CMS Provider Directory PDF generation",
  "parameters": {
    "upload_to_s3": true
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `upload_to_s3` | boolean | No | Upload PDF to S3 (default: true for SQS jobs) |

**Features**:
- Fetches all provider data from Core API with automatic pagination
- Generates CMS-compliant PDF with proper formatting and structure
- Includes cover page, table of contents, and provider sections
- Organizes providers by category (Primary Care, Specialists, Hospitals, etc.)
- Sorts providers geographically (MS state first, then alphabetically)
- Uploads to S3 in non-local environments
- Local PDF saved to `output/cms_directory/`

**Output**:
- **Local Path**: `output/cms_directory/CMS_Provider_Directory_YYYYMMDD.pdf`
- **S3 Key**: `cms-directory/CMS_Provider_Directory_YYYYMMDD.pdf`
- **File Size**: Typically 500KB - 5MB depending on provider count

**Scheduled Execution**:
- Runs daily at 12:15 AM (controlled by `ENABLE_CMS_DIRECTORY_JOB` env var)
- Can be triggered on-demand via SQS message

**Notes**:
- Requires `COREAPI_BASE_URL` environment variable
- In local environment: PDF saved locally only
- In dev/prod: PDF uploaded to S3 bucket specified in `S3_BUCKET` env var
- Uses refactored code with reduced cognitive complexity (SonarQube compliant)
- Comprehensive test coverage (100%)

---

### 4. EDI Processing Jobs

#### 4.1 EDI Processing
**Job Type**: `edi_processing`

General EDI file processing for various vendors and transaction types.

```json
{
  "job_type": "edi_processing",
  "job_id": "edi_reveleer_837p_20241104",
  "description": "Process Reveleer 837P EDI files with date filter",
  "parameters": {
    "vendor": "Reveleer",
    "edi_type": "837P",
    "limit": 100,
    "date_from": "2024-11-01",
    "date_to": "2024-11-30"
  }
}
```

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `vendor` | string | Yes | Vendor name (reveleer, avesis, scripius) |
| `edi_type` | string | Yes | EDI transaction type (837P, 837I, 834) |
| `s3_bucket` | string | No | S3 bucket for file storage |
| `max_workers` | integer | No | Concurrent workers (default: 5) |
| `batch_size` | integer | No | Records per EDI file |
| `single_transaction_set` | boolean | No | Single vs multiple ST/SE (default: false) |
| `page` | integer | No | Starting page number (default: 1) |
| `limit` | integer | No | Records per page limit |
| `status` | string | No | Record status filter (e.g., "active", "pending") |
| `date_from` | string | No | Date from filter (YYYY-MM-DD format) |
| `date_to` | string | No | Date to filter (YYYY-MM-DD format) |
| `api_params` | object | No | Additional API query parameters |

**Supported Combinations**:
- **Reveleer**: `837P`, `837I`
- **Avesis**: `834`
- **Scripius**: `834`

## Usage Examples

### Example 1: Trigger Daily SFTP Ingestion

```python
import boto3
import json

# Create SQS client
sqs = boto3.client('sqs', region_name='us-east-2')

# Build message
message = {
    "job_type": "sftp_ingestion",
    "job_id": "daily_sftp_20241104",
    "description": "Daily SFTP ingestion for all vendors"
}

# Send to SQS
response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message)
)

print(f"Message sent: {response['MessageId']}")
```

### Example 2: Trigger Batch EDI Processing with Date Filters

```python
import boto3
import json
from datetime import datetime

sqs = boto3.client('sqs', region_name='us-east-2')

message = {
    "job_type": "edi_processing",
    "job_id": f"edi_reveleer_837p_{datetime.now().strftime('%Y%m%d_%H%M')}",
    "description": "Process Reveleer 837P claims with date filter",
    "parameters": {
        "vendor": "reveleer",
        "edi_type": "837P",
        "batch_size": 50,
        "max_workers": 10,
        "page": 1,
        "limit": 500,
        "status": "active",
        "date_from": "2024-11-01",
        "date_to": "2024-11-30"
    }
}

response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message, indent=2)
)
```

### Example 3: Trigger Weekly Papa Export

```bash
# Using AWS CLI
aws sqs send-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/123456789012/job-queue \
  --message-body '{
    "job_type": "papa_eligibility_export",
    "job_id": "papa_weekly_20241104",
    "description": "Weekly Papa eligibility export",
    "parameters": {
      "group_id": "HMH8879",
      "api_params": {
        "limit": 1000
      }
    }
  }'
```

### Example 4: Trigger Weekly Cervey Export

```python
import boto3
import json
from datetime import datetime, timedelta

sqs = boto3.client('sqs', region_name='us-east-2')

# Calculate date range for previous 7 days (Monday to Monday)
today = datetime.now()
date_to = today.strftime('%Y-%m-%d')
date_from = (today - timedelta(days=7)).strftime('%Y-%m-%d')

message = {
    "job_type": "cervey_eligibility_export",
    "job_id": f"cervey_weekly_{today.strftime('%Y%m%d')}",
    "description": "Weekly Cervey eligibility export for previous 7 days",
    "parameters": {}
}

response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message, indent=2)
)

print(f"Cervey export triggered: {response['MessageId']}")
```

### Example 5: Trigger Daily MedWatch Export

```python
import boto3
import json
from datetime import datetime

sqs = boto3.client('sqs', region_name='us-east-2')

# Use current date for daily export
current_date = datetime.now().strftime('%Y-%m-%d')

message = {
    "job_type": "medwatch_eligibility_export",
    "job_id": f"medwatch_daily_{datetime.now().strftime('%Y%m%d')}",
    "description": "Daily MedWatch eligibility export for all groups",
    "parameters": {
        "group_id": "BVHC,MHR1,HSK,IRH,OMPHY,ZHR1,ZS",
        "date_from": current_date,
        "date_to": current_date
    }
}

response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message, indent=2)
)

print(f"MedWatch export triggered: {response['MessageId']}")
```

### Example 6: Trigger CMS Provider Directory PDF Generation

```python
import boto3
import json
from datetime import datetime

sqs = boto3.client('sqs', region_name='us-east-2')

# Trigger daily CMS Provider Directory PDF generation
message = {
    "job_type": "cms_directory_pdf_daily_generation",
    "job_id": f"cms_directory_pdf_{datetime.now().strftime('%Y%m%d')}",
    "description": "Daily CMS Provider Directory PDF generation",
    "parameters": {
        "upload_to_s3": True
    }
}

response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message, indent=2)
)

print(f"CMS Directory PDF generation triggered: {response['MessageId']}")
```

**Using SQSMessageBuilder**:
```python
from app.utils.sqs_message_builder import SQSMessageBuilder
import boto3

# Build message using helper
message = SQSMessageBuilder.build_cms_directory_pdf_generation_message(
    upload_to_s3=True
)

# Send to SQS
sqs = boto3.client('sqs', region_name='us-east-2')
response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=SQSMessageBuilder.to_sqs_message_body(message)
)

print(f"Message sent: {response['MessageId']}")
```

### Example 7: Trigger MedWatch Export for Specific Group

```bash
# Using AWS CLI for a specific group
aws sqs send-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/123456789012/job-queue \
  --message-body '{
    "job_type": "medwatch_eligibility_export",
    "job_id": "medwatch_bvhc_20241125",
    "description": "MedWatch eligibility export for BVHC group only",
    "parameters": {
      "group_id": "BVHC",
      "date_from": "2024-11-25",
      "date_to": "2024-11-25"
    }
  }'
```

### Example 8: Trigger Cigna Claims Export

```python
import boto3
import json
from datetime import datetime

sqs = boto3.client('sqs', region_name='us-east-2')

# Trigger monthly Cigna claims export for specific date range
message = {
    "job_type": "cigna_claims_export",
    "job_id": f"cigna_claims_{datetime.now().strftime('%Y%m%d')}",
    "description": "Monthly Cigna claims export for January 2025",
    "parameters": {
        "paid_date_from": "2025-01-01",
        "paid_date_to": "2025-01-31",
        "group_id": "QUALXGGG"
    }
}

response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message, indent=2)
)

print(f"Cigna claims export triggered: {response['MessageId']}")
```

**Using SQSMessageBuilder**:
```python
from app.utils.sqs_message_builder import SQSMessageBuilder
import boto3

# Build message using helper
message = SQSMessageBuilder.build_cigna_claims_export_message(
    paid_date_from='2025-01-01',
    paid_date_to='2025-01-31',
    group_id='QUALXGGG'
)

# Send to SQS
sqs = boto3.client('sqs', region_name='us-east-2')
response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=SQSMessageBuilder.to_sqs_message_body(message)
)

print(f"Message sent: {response['MessageId']}")
```

**Using AWS CLI**:
```bash
# Trigger Cigna claims export for prior month (uses defaults)
aws sqs send-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/123456789012/job-queue \
  --message-body '{
    "job_type": "cigna_claims_export",
    "job_id": "cigna_claims_monthly_20250125",
    "description": "Monthly Cigna claims export (prior month)",
    "parameters": {}
  }'
```

### Example 9: Trigger Nomi ID Card Export

```python
import boto3
import json
from datetime import datetime

sqs = boto3.client('sqs', region_name='us-east-2')

# Trigger Nomi ID Card export
message = {
    "job_type": "nomi_idcard_export",
    "job_id": f"nomi_idcard_{datetime.now().strftime('%Y%m%d')}",
    "description": "Nomi ID Card export",
    "parameters": {}
}

response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message, indent=2)
)

print(f"Nomi ID Card export triggered: {response['MessageId']}")
```

**Using AWS CLI**:
```bash
# Trigger Nomi ID Card export
aws sqs send-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/123456789012/job-queue \
  --message-body '{
    "job_type": "nomi_idcard_export",
    "job_id": "nomi_idcard_20250119",
    "description": "Nomi ID Card export",
    "parameters": {}
  }'
```

### Example 10: Trigger NOMI Payment Export

```python
import boto3
import json
from datetime import datetime

sqs = boto3.client('sqs', region_name='us-east-2')

# Trigger NOMI Payment export for a specific date
message = {
    "job_type": "nomi_payment_export",
    "parameters": {
        "paid_date": "2026-03-20"
    }
}

response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message, indent=2)
)

print(f"NOMI Payment export triggered: {response['MessageId']}")
```

**Using AWS CLI**:
```bash
# Trigger NOMI Payment export for a specific date
aws sqs send-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/123456789012/job-queue \
  --message-body '{
    "job_type": "nomi_payment_export",
    "parameters": {
      "paid_date": "2026-03-20"
    }
  }'

# Trigger NOMI Payment export for all available records (omit paid_date)
aws sqs send-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/123456789012/job-queue \
  --message-body '{
    "job_type": "nomi_payment_export",
    "parameters": {}
  }'
```

### Example 11: Trigger AKOS Eligibility Export

```python
import boto3
import json
from datetime import datetime

sqs = boto3.client('sqs', region_name='us-east-2')

# Trigger daily AKOS eligibility export (VPC and DPC files)
message = {
    "job_type": "akos_eligibility_export",
    "job_id": f"akos_eligibility_{datetime.now().strftime('%Y%m%d')}",
    "description": "Daily AKOS eligibility export for Vision and Dental",
    "parameters": {}
}

response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message, indent=2)
)

print(f"AKOS eligibility export triggered: {response['MessageId']}")
```

**Using AWS CLI**:
```bash
# Trigger AKOS eligibility export
aws sqs send-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/123456789012/job-queue \
  --message-body '{
    "job_type": "akos_eligibility_export",
    "job_id": "akos_eligibility_20260202",
    "description": "Daily AKOS eligibility export",
    "parameters": {}
  }'
```

**Notes**:
- Generates both VPC (Vision) and DPC (Dental) files automatically
- In production, SFTP upload must succeed for job success
- In dev/qa, only S3 upload is performed
- Files are automatically cleaned up after upload

### Example 12: Trigger SDS Eligibility Export

```python
import boto3
import json
from datetime import datetime

sqs = boto3.client('sqs', region_name='us-east-2')

# Trigger weekly SDS eligibility export (fetches all records)
message = {
    "job_type": "sds_eligibility_export",
    "job_id": f"sds_eligibility_{datetime.now().strftime('%Y%m%d')}",
    "description": "Weekly SDS eligibility export",
    "parameters": {}
}

response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message, indent=2)
)

print(f"SDS eligibility export triggered: {response['MessageId']}")
```

**With API Parameters**:
```python
# Trigger with custom API parameters
message = {
    "job_type": "sds_eligibility_export",
    "job_id": f"sds_eligibility_{datetime.now().strftime('%Y%m%d')}",
    "description": "SDS eligibility export with custom parameters",
    "parameters": {
        "api_params": {
            "page": 1,
            "limit": 500
        }
    }
}

response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message, indent=2)
)
```

**Using SQSMessageBuilder**:
```python
from app.utils.sqs_message_builder import SQSMessageBuilder
import boto3

# Build message using helper
message = SQSMessageBuilder.build_sds_eligibility_export_message()

# Or with API parameters
message = SQSMessageBuilder.build_sds_eligibility_export_message(
    api_params={'page': 1, 'limit': 500}
)

# Send to SQS
sqs = boto3.client('sqs', region_name='us-east-2')
response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=SQSMessageBuilder.to_sqs_message_body(message)
)

print(f"SDS eligibility export triggered: {response['MessageId']}")
```

**Using AWS CLI**:
```bash
# Trigger SDS eligibility export
aws sqs send-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/123456789012/job-queue \
  --message-body '{
    "job_type": "sds_eligibility_export",
    "job_id": "sds_eligibility_20260204",
    "description": "Weekly SDS eligibility export",
    "parameters": {}
  }'
```

**Notes**:
- Automatically fetches ALL member records across all pages
- In production, both S3 and SFTP uploads must succeed
- In development, only S3 upload is performed
- Files are automatically cleaned up after upload (non-local environments)
- Scheduled weekly on Mondays (can also be triggered on-demand via SQS)

### Example 13: Trigger Cervey Paid Claims Ingestion

```python
import boto3
import json
from datetime import datetime

sqs = boto3.client('sqs', region_name='us-east-2')

# Trigger Cervey Paid Claims SFTP ingestion
message = {
    "job_type": "cervey_paidclaims_ingestion",
    "job_id": f"cervey_paidclaims_{datetime.now().strftime('%Y%m%d')}",
    "description": "Cervey Paid Claims SFTP ingestion",
    "parameters": {}
}

response = sqs.send_message(
    QueueUrl='https://sqs.us-east-2.amazonaws.com/123456789012/job-queue',
    MessageBody=json.dumps(message, indent=2)
)

print(f"Cervey Paid Claims ingestion triggered: {response['MessageId']}")
```

**Using AWS CLI**:
```bash
# Trigger Cervey Paid Claims ingestion
aws sqs send-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/123456789012/job-queue \
  --message-body '{
    "job_type": "cervey_paidclaims_ingestion",
    "job_id": "cervey_paidclaims_20260312",
    "description": "Cervey Paid Claims SFTP ingestion",
    "parameters": {}
  }'
```

**Notes**:
- Downloads files from Cervey SFTP (remote path configured in `vendor_sftp_config.py`)
- Uploads to S3 with date-based organization (S3 prefix configured in vendor config)
- Automatically skips files already in S3 (duplicate prevention)
- **Remote File Deletion**: Files are kept on remote server (configured via `delete_remote_after_success: false` in vendor config)
- Uses password authentication with credentials from AWS Secrets Manager (`cervey-sftp-cred` secret)
- Parallel file transfer for improved performance



## Error Handling

### Message Processing Errors

When a job fails, the SQS message remains in the queue for retry. The system logs detailed error information:

```json
{
  "job_id": "failed_job_123",
  "job_type": "edi_processing",
  "success": false,
  "start_time": "2024-11-04T10:00:00Z",
  "end_time": "2024-11-04T10:05:30Z",
  "errors": [
    "API returned error (status 500): Internal server error",
    "Failed to generate EDI files: Connection timeout"
  ],
  "warnings": []
}
```

### Common Error Types

1. **Configuration Errors**
   - Missing required parameters
   - Invalid vendor/EDI type combinations
   - Missing environment variables

2. **API Errors**
   - Network connectivity issues
   - Authentication failures
   - Data validation errors

3. **Processing Errors**
   - File generation failures
   - SFTP upload errors
   - S3 upload failures

### Dead Letter Queues

Configure dead letter queues for messages that fail repeatedly:

```json
{
  "maxReceiveCount": 3,
  "deadLetterTargetArn": "arn:aws:sqs:us-east-2:123456789012:job-queue-dlq"
}
```

## Best Practices

### 1. Message Design

- **Unique Job IDs**: Always provide meaningful job IDs for tracking
- **Descriptive Messages**: Include clear descriptions for monitoring
- **Idempotency**: Design jobs to be safely retryable
- **Parameter Validation**: Validate parameters before sending messages

### 2. Queue Configuration

- **Visibility Timeout**: Set to job duration + buffer (default: 300s)
- **Message Retention**: Configure based on retry requirements (default: 14 days)
- **Dead Letter Queue**: Set up for failed message analysis
- **Monitoring**: Enable CloudWatch metrics and alarms

### 3. Job Scheduling Strategy

```python
# For regular jobs - use scheduled triggers
# For on-demand jobs - use SQS triggers
# For external integrations - use SQS triggers
# For retry scenarios - use SQS triggers

# Example: Mixed approach
def schedule_jobs():
    # Regular scheduled jobs
    scheduler.add_job(daily_sftp_job, 'cron', hour=2, minute=0)
    
    # On-demand jobs via SQS
    # External systems can trigger via SQS messages
```

### 4. Monitoring and Alerting

- **Queue Depth**: Monitor message count in queue
- **Processing Time**: Track job execution duration
- **Error Rate**: Monitor failed message percentage
- **Dead Letter Queue**: Alert on messages in DLQ

### 5. Security Considerations

- **IAM Permissions**: Restrict SQS access to authorized services
- **Message Encryption**: Enable SQS encryption at rest
- **Network Security**: Use VPC endpoints for internal communication
- **Audit Logging**: Enable CloudTrail for SQS API calls

### 6. Performance Optimization

- **Batch Processing**: Use appropriate batch sizes for EDI jobs
- **Worker Scaling**: Adjust max_workers based on system capacity
- **Message Grouping**: Use FIFO queues for ordered processing when needed
- **Long Polling**: Reduces API calls and improves efficiency

## Environment Variables

Required environment variables for SQS job system:

```bash
# SQS Configuration
SQS_QUEUE_URL=https://sqs.us-east-2.amazonaws.com/123456789012/job-queue
ENABLE_SQS_LISTENER=true
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
AWS_REGION=us-east-2

# Job Configuration
COREAPI_BASE_URL=https://api.example.com
S3_BUCKET=your-data-bucket
ENVIRONMENT=production

# Optional SQS Settings
SQS_MAX_WORKERS=5
SQS_VISIBILITY_TIMEOUT=300
SQS_WAIT_TIME_SECONDS=20
```

## Troubleshooting

### Common Issues

1. **Jobs Not Processing**
   - Check SQS_QUEUE_URL environment variable
   - Verify AWS credentials and permissions
   - Check SQS listener is running

2. **Authentication Errors**
   - Verify AWS credentials are correct
   - Check IAM permissions for SQS access
   - Ensure secrets manager access for job credentials

3. **Job Failures**
   - Check CloudWatch logs for detailed errors
   - Verify API endpoints are accessible
   - Check SFTP/S3 connectivity and credentials

4. **Performance Issues**
   - Monitor queue depth and processing time
   - Adjust max_workers based on system capacity
   - Consider batch size optimization for EDI jobs

### Useful Commands

```bash
# Check queue attributes
aws sqs get-queue-attributes --queue-url $SQS_QUEUE_URL --attribute-names All

# Send test message
aws sqs send-message --queue-url $SQS_QUEUE_URL --message-body '{"job_type":"sftp_ingestion"}'

# Monitor queue depth
aws sqs get-queue-attributes --queue-url $SQS_QUEUE_URL --attribute-names ApproximateNumberOfMessages

# Purge queue (development only)
aws sqs purge-queue --queue-url $SQS_QUEUE_URL
```

---

## Summary of Available Jobs

> **Note**: This summary reflects all job types registered in `SQSJobDispatcher._build_job_registry()`.
> For detailed documentation on each job, see the sections above. Some jobs may not have full documentation yet.

### SFTP Ingestion Jobs (11)
- `sftp_ingestion` - Generic SFTP ingestion for all vendors
- `sftp_vendor_ingestion` - Vendor-specific SFTP ingestion
- `connecture_hourly_ingestion` - Hourly Connecture ingestion
- `cas_daily_ingestion` - Daily CAS ingestion (accumulator files)
- `cas_eligibility_sftp_ingestion` - CAS Eligibility SFTP ingestion (for Cervey import)
- `reveleer820_ingestion` - Reveleer CMS 820 ingestion
- `reveleerlishist_ingestion` - Monthly Reveleerlishist ingestion
- `cms_enrollment_ingestion` - CMS enrollment ingestion
- `medwatch_sftp_s3` - MedWatch SFTP to S3 transfer
- `cervey_paidclaims_ingestion` - Cervey Paid Claims ingestion
- `papa_837_ingestion` - Papa 837 ingestion

### Export Jobs (22)
- `mea_reveleer_export` - MEA Reveleer export
- `provider_export` - Provider data export
- `sunfire_export` - Sunfire claims export
- `medxoom_export` - Medxoom claims export
- `avesis_edi_export` - Avesis EDI 834 export
- `cigna_834_edi_export` - Cigna EDI 834 export
- `scripius_edi_export` - Scripius EDI export
- `papa_eligibility_export` - Papa eligibility export (weekly)
- `cervey_eligibility_export` - Cervey eligibility export (weekly)
- `cervey_accumulator_export` - Cervey accumulator export
- `capitalrx_eligibility_export` - CapitalRX eligibility export (daily)
- `nations_benefit_eligibility_export` - Nations Benefit eligibility export
- `amps_eligibility_export` - AMPS eligibility export
- `medwatch_eligibility_export` - MedWatch eligibility export (daily)
- `sds_eligibility_export` - SDS eligibility export (weekly)
- `cas_to_cervey_eligibility_export` - CAS to Cervey eligibility export
- `diagnosis_procedure_claim_export` - Diagnosis Procedure Claim export (weekly)
- `cigna_claims_export` - Cigna claims export (monthly)
- `nomi_idcard_export` - Nomi ID Card export
- `nomi_payment_export` - NOMI Payment export (optional paid_date filter)
- `medxoom_accumulator_export` - Medxoom accumulator export
- `medxoom_eligibility_export` - Medxoom eligibility export
- `akos_eligibility_export` - AKOS eligibility export (daily) - VPC and DPC files

### PDF Generation Jobs (1)
- `cms_directory_pdf_daily_generation` - CMS Provider Directory PDF generation (daily)

### EDI Processing Jobs (1)
- `edi_processing` - General EDI file processing for various vendors and transaction types

### Event-Driven Jobs (1)
- `b2bi_validation_result` - B2BI validation result handler (triggered by S3 event notifications)

**Total Available Jobs**: 45

> **Verification**: To get the current list of registered jobs programmatically, use:
> ```python
> from app.services.sqs_job_dispatcher import SQSJobDispatcher
> dispatcher = SQSJobDispatcher()
> available_jobs = dispatcher.get_available_job_types()
> print(f"Total jobs: {len(available_jobs)}")
> ```

---

**Last Updated**: April 16, 2026
**Version**: 2.1
**Maintainer**: Python Team

---

## Changelog

### Version 2.1 (April 16, 2026)
- Added `papa_837_ingestion` job to SFTP Ingestion Jobs

### Version 2.0 (March 16, 2026)
- **BREAKING**: Updated job count from 24 to 33 to reflect actual SQSJobDispatcher registry
- Added missing jobs: `reveleer820_ingestion`, `cms_enrollment_ingestion`, `medwatch_sftp_s3`, `provider_export`, `sunfire_export`, `medxoom_export`, `cigna_834_edi_export`, `scripius_edi_export`, `cervey_accumulator_export`, `medxoom_accumulator_export`, `medxoom_eligibility_export`, `b2bi_validation_result`
- Added documentation status note referencing authoritative source (`sqs_job_dispatcher.py`)
- Added programmatic verification example for job count
- Removed hardcoded SFTP configuration values (host, username, paths)
- Updated to reference configuration sources (`vendor_sftp_config.py`, AWS Secrets Manager)
- Added comprehensive "Remote File Deletion Behavior" section with priority order
- Documented vendor-specific deletion behavior (Cervey, CAS)

### Version 1.7 (March 12, 2026)
- Added Cervey Paid Claims ingestion job
- Added CAS to Cervey eligibility export job
