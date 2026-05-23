# data-pipelines-python

The home for all ETL pipelines implemented in python

## Requirements

> Python 3.12
> FastAPI 0.103.1
> uvicorn 0.23.2
> pydantic 2.3.0
> python-dotenv 1.0.0
> pytest 7.4.0
> httpx 0.24.1

## Installation and Configuration

> 1. Create and activate a virtual environment:
>
>    ```bash
>    python3.12 -m venv .venv
>    source .venv/bin/activate  # On Windows: .venv\Scripts\activate
>    ```
>
> 2. Install dependencies:
>
>    ```bash
>    pip install -r requirements.txt
>    ```
>
> 3. Set up environment variables:
>    ```bash
>    cp .env.example .env  # Adjust configuration as needed
>    ```
>
> Alternatively, run the setup script:
>
> ```bash
> ./setup.sh
> ```

## CMS Provider Directory PDF Generator

The CMS Provider Directory module generates CMS-compliant provider directory PDFs by fetching provider data from Core API endpoints and creating formatted PDF documents.

### Features

- **CMS Compliance**: Generates PDFs that meet CMS requirements for Medicare Advantage provider directories
- **Multiple Provider Categories**: Supports Primary Care, Specialists, Hospitals, Skilled Nursing Facilities, and Mental Health providers
- **Core API Integration**: Fetches provider data from Core API endpoints
- **Automatic PDF Generation**: Creates formatted PDFs with table of contents, geographic sorting, and required disclaimers
- **S3 Upload**: Optionally uploads generated PDFs to S3
- **RESTful API**: FastAPI endpoints for PDF generation

### API Endpoints

#### Generate Provider Directory PDF

```bash
.venv\Scripts\python.exe -m app.jobs.cms_directory_job
```




## EDI File Processor

The `EDIProcessor` class is the core component for generating EDI files. It supports both local file output and S3 uploads with concurrent processing capabilities.

### Features

- **Multi-vendor support**: Reveleer, and extensible for other vendors
- **Multiple EDI types**: 837P (Professional), 837I (Institutional), 834 (Membership), etc.
- **Dual output modes**: Local filesystem or AWS S3
- **Batch processing**: Single claim per file OR multiple claims per file (up to 3000)
- **Concurrent processing**: Configurable thread pool for parallel processing
- **Schema validation**: Built-in EDI schema validation using pyx12
- **Paginated data fetching**: Efficient handling of large datasets
- **Comprehensive logging**: Detailed performance and error logging

### Prerequisite

If running in local mode, please make sure to first run the coreapi server locally, and feed the core api base url to this application as environment variable mentioned below

### Environment Variables

#### Required for All Modes
```bash
EDI_ENV_PREFIX=T          # File prefix: T (test) or P (production)
COREAPI_BASE_URL=http://127.0.0.1:3000  # Base URL for vendor API endpoints
```

#### Local Mode Configuration
```bash
ENVIRONMENT=local         # Set to 'local' for local file output
LOCAL_OUTPUT_DIR=./edi_output  # Local directory for output files
```

#### S3 Mode Configuration
```bash
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
S3_BUCKET_NAME=your-edi-bucket
```

### Usage

#### Command Line Interface

The EDI processor can be run as a standalone script:

```bash
# Basic usage
python -m app.services.edi_processor <vendor> <edi_type> [options]

 
# Examples

## Basic Usage

### Single Claim Files (Default Mode)
```bash
# Generate individual EDI files (one claim per file)
python -m app.services.edi_processor Reveleer 837P --page 1 --limit 10
python -m app.services.edi_processor Reveleer 837I --page 1 --limit 5
python -m app.services.edi_processor Reveleer 834 --page 1





```

### Batch Processing Mode
```bash
# Generate batch EDI files with multiple claims per file
python -m app.services.edi_processor Reveleer 837P --page 1 --batch-size 50
python -m app.services.edi_processor Reveleer 837I --page 1 --batch-size 100 --limit 500
python -m app.services.edi_processor Reveleer 837P --page 1 --batch-size 3000  # Maximum batch size


# Avesis 834 -  save files locally

# will generate last 7 days file
 python -m app.jobs.avesis_edi_export

# CAS to Cervey Eligibility Export
# Generate and export CAS to Cervey eligibility file
python -m app.jobs.cas_to_cervey_eligibility_job


#ENVIRONMENT=local
python -m app.services.edi_processor Avesis 834  --date_from 2025-01-01 --date_to 2025-08-31 --limit 3000  --batch-size 3000


# Avesis 834 -  save files to S3 - no SFTP
#ENVIRONMENT=development
python -m app.services.edi.avesis_edi_exporter   --no-sftp --date_from 2025-08-13 --date_to 2025-10-13 --s3-bucket avesis-edi-dev

# Avesis 834 -  save files to S3 - with SFTP
#ENVIRONMENT=development
python -m app.services.edi.avesis_edi_exporter    --date_from 2025-08-13 --date_to 2025-10-13 --s3-bucket avesis-edi-dev


# Scripius 834 - save files locally
#ENVIRONMENT=local
python -m app.services.edi_processor Scripius 834 --date_from 2025-01-01 --date_to 2025-08-31 --limit 3000 --batch-size 3000

# Scripius 834 - save files to S3
#ENVIRONMENT=development
python -m app.services.edi_processor Scripius 834 --date_from 2025-08-13 --date_to 2025-10-13 --s3-bucket scripius-edi-dev --batch-size 3000

```

### Local Development Examples
```bash
# Set up local environment
export ENVIRONMENT=local
export LOCAL_OUTPUT_DIR=./edi_output
export EDI_ENV_PREFIX=T
export COREAPI_BASE_URL=http://127.0.0.1:3000

# Generate single claim files locally
python -m app.services.edi_processor Reveleer 837P --page 1 --limit 5

# Generate batch files locally with 25 claims per file
python -m app.services.edi_processor Reveleer 837P --page 1 --batch-size 25

# Generate files with date filters
python -m app.services.edi_processor Reveleer 837P \
  --page 1 \
  --batch-size 100 \
  --date_from 2024-01-01 \
  --date_to 2024-12-31

# Generate files with pagination
python -m app.services.edi_processor Reveleer 837I \
  --page 1 \
  --batch-size 50 \
  --limit 200
```

### Production S3 Examples
```bash
# Set up production environment
export AWS_ACCESS_KEY_ID=your_access_key
export AWS_SECRET_ACCESS_KEY=your_secret_key
export S3_BUCKET_NAME=production-edi-bucket
export EDI_ENV_PREFIX=P
export COREAPI_BASE_URL=https://api.production.com

# Generate large batch files for production
python -m app.services.edi_processor Reveleer 837P \
  --page 1 \
  --batch-size 1000 \
  --max-workers 10

# Process multiple pages with batch mode
python -m app.services.edi_processor Reveleer 837I \
  --page 1 \
  --limit 3000 \
  --batch-size 500 \
  --max-workers 8

# Custom S3 bucket override
python -m app.services.edi_processor Reveleer 837P \
  --page 1 \
  --batch-size 200 \
  --s3-bucket custom-edi-bucket
```

### Configuration Validation
```bash
# Validate configuration without processing
python -m app.services.edi_processor Reveleer 837P --dry-run

# Validate with specific parameters
python -m app.services.edi_processor Reveleer 837I \
  --batch-size 500 \
  --date_from 2024-01-01 \
  --dry-run
```

### Performance Optimization Examples
```bash
# High throughput processing with maximum workers
python -m app.services.edi_processor Reveleer 837P \
  --page 1 \
  --batch-size 1000 \
  --max-workers 15 \
  --limit 3000

# Memory-efficient processing with smaller batches
python -m app.services.edi_processor Reveleer 837I \
  --page 1 \
  --batch-size 100 \
  --max-workers 5 \
  --limit 2000

# Date-range processing with optimal batch size
python -m app.services.edi_processor Reveleer 837P \
  --page 1 \
  --batch-size 500 \
  --date_from 2024-01-01 \
  --date_to 2024-01-31 \
  --max-workers 8
```

### File Output Examples

#### Single Claim Mode Output
```bash
# Files generated (one per claim):
T.EDPS.REV837P.12042024.T00001.dat  # Claim 1
T.EDPS.REV837P.12042024.T00002.dat  # Claim 2
T.EDPS.REV837P.12042024.T00003.dat  # Claim 3
```

#### Batch Mode Output
```bash
# Files generated (multiple claims per file):
T.EDPS.REV837P.12042024.B00001.dat  # Batch 1 (e.g., 100 claims)
T.EDPS.REV837P.12042024.B00002.dat  # Batch 2 (e.g., 100 claims)
T.EDPS.REV837P.12042024.B00003.dat  # Batch 3 (e.g., 50 claims)
```

### Advanced Filtering Examples
```bash
# Process specific date range
python -m app.services.edi_processor Reveleer 837P \
  --page 1 \
  --batch-size 200 \
  --date_from 2024-11-01 \
  --date_to 2024-11-30

# Process large dataset in optimal batches
python -m app.services.edi_processor Reveleer 837I \
  --page 1 \
  --limit 3000 \
  --batch-size 1000 \
  --max-workers 12

# Multi-page processing with consistent batch size
python -m app.services.edi_processor Reveleer 837P \
  --page 1 \
  --limit 3000 \
  --batch-size 500 \
  --date_from 2024-01-01
```

### Troubleshooting Examples
```bash
# Test with minimal dataset
python -m app.services.edi_processor Reveleer 837P \
  --page 1 \
  --limit 1 \
  --dry-run

# Debug with single worker and small batch
python -m app.services.edi_processor Reveleer 837P \
  --page 1 \
  --limit 10 \
  --batch-size 5 \
  --max-workers 1

# Validate specific date range
python -m app.services.edi_processor Reveleer 837I \
  --page 1 \
  --date_from 2024-12-01 \
  --date_to 2024-12-01 \
  --limit 5 \
  --dry-run
```

#### Command Line Options

```bash
positional arguments:
  vendor                Vendor name (e.g., Reveleer)
  edi_type             EDI type (e.g., 837P, 837I, 834)

optional arguments:
  --page PAGE          Page number (default: 1, minimum: 1)
  --limit LIMIT        Results per page (default: 100, maximum: 3000)
  --batch-size SIZE    Number of claims per EDI file (default: 1 claim per file, max: 3000)
  --date_from DATE     Start Entry_Date in YYYY-MM-DD format. If not provided and date_to
                       is given, defaults to 30 days before date_to. If neither date is
                       provided, defaults to 30 days ago.
  --date_to DATE       End Entry_Date in YYYY-MM-DD format. If not provided and date_from
                       is given, defaults to today. If neither date is provided, defaults
                       to today.
  --max-workers N      Max concurrent workers (default: 5)
  --s3-bucket BUCKET   S3 bucket name (overrides env var)
  --dry-run           Validate configuration without processing
  -h, --help          Show help message and exit
```

#### Date Range Behavior

The date filtering follows these rules:

- **Both dates provided**: Uses exact date range
  ```bash
  --date_from 2024-01-01 --date_to 2024-01-31
  ```

- **Only date_from provided**: Uses date_from to today
  ```bash
  --date_from 2024-01-01  # From Jan 1st to today
  ```

- **Only date_to provided**: Uses 30 days before date_to to date_to
  ```bash
  --date_to 2024-01-31  # From Jan 1st to Jan 31st (30 days)
  ```

- **No dates provided**: Uses last 30 days
  ```bash
  # No date arguments = last 30 days from today
  ```

#### Local Development Setup

1. **Set up local environment:**
   ```bash
   export ENVIRONMENT=local
   export LOCAL_OUTPUT_DIR=/path/to/your/output
   export EDI_ENV_PREFIX=T
   ```

2. **Run EDI processor:**
   ```bash
   python -m app.services.edi_processor Reveleer 837P --page 1 --limit 5
   ```

3. **Check output:**
   ```bash
   ls -la /path/to/your/output/
   # Files will be named: T.EDPS.[file_code].MMDDYYYY.TNNNNN.dat
   ```

#### Production S3 Setup

1. **Set up S3 environment:**
   ```bash
   export AWS_ACCESS_KEY_ID=your_key
   export AWS_SECRET_ACCESS_KEY=your_secret
   export S3_BUCKET_NAME=your-production-bucket
   export EDI_ENV_PREFIX=P
   ```

2. **Run EDI processor:**
   ```bash
   python -m app.services.edi_processor Reveleer 837P --page 1
   ```

#### Configuration Validation

Use dry-run mode to validate your configuration:

```bash
python -m app.services.edi_processor Reveleer 837P --dry-run
```

### File Naming Convention

Generated EDI files follow this naming pattern:

#### Single Claim Mode
```
[EDI_ENV_PREFIX].EDPS.[FILE_CODE].[MMDDYYYY].[(T/P)NNNNN].dat
```

#### Batch Mode
```
[EDI_ENV_PREFIX].EDPS.[FILE_CODE].[MMDDYYYY].[(T/P)NNNNN].dat
```

Where:
- `EDI_ENV_PREFIX`: T (test) or P (production)
- `FILE_CODE`: Vendor-specific file code from configuration (e.g., REV837P, REV837I)
- `MMDDYYYY`: Current date (month/day/year)
- `TNNNNN`: Sequential counter with prefix

Examples:
- Single: `T.EDPS.REV837P.12042024.T00001.dat`
- Batch: `T.EDPS.REV837P.12042024.B00001.dat`

### Programmatic Usage

```python
from app.services.edi_processor import EDIProcessor

# Initialize processor for single claim mode
processor = EDIProcessor(
    s3_bucket="your-bucket",
    max_workers=5
)

# Initialize processor for batch mode
batch_processor = EDIProcessor(
    s3_bucket="your-bucket",
    max_workers=10,
    batch_size=500  # 500 claims per file
)

# Process EDI files
params = {
    'page': 1,
    'limit': 3000,
    'date_from': '2024-01-01',
    'date_to': '2024-12-31'
}

# Generate single claim files
processor.generate_and_upload('Reveleer', '837P', params)

# Generate batch files
batch_processor.generate_and_upload('Reveleer', '837P', params)
```

### Supported Vendors and EDI Types

#### Reveleer
- **837P**: Professional claims
- **837I**: Institutional claims
- **834**: Membership/enrollment data

#### Scripius
- **834**: Membership/enrollment data with Medicare reporting categories (LICS, ESRD/SCKD, HSPC)

## MEA File Generator

The MEA (Medicare Enrollment Application) file generator creates fixed-width format files for Medicare enrollment data submission. It supports vendor-specific field mappings and transformations.

### Features

- **Fixed-width format generation**: Creates MEA files with exact field positioning
- **Field mapping and transformation**: Maps enrollment data to MEA format with 200+ field transformations
- **Dual output modes**: Local filesystem or temporary files for S3 upload
- **Data validation**: Comprehensive field validation and error reporting
- **File management**: Automatic filename generation with sequence numbering
- **Conditional logic**: Support for conditional field mappings based on enrollment data

### Environment Variables

#### Required for All Modes
```bash
MEA_ENV_PREFIX=T          # File prefix: T (test) or P (production)
```

#### Local Mode Configuration
```bash
ENVIRONMENT=local         # Set to 'local' for local file output
MEA_OUTPUT_DIR=./mea_output  # Local directory for MEA files
```

#### S3 Mode Configuration
```bash
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
S3_BUCKET_NAME=your-mea-bucket
```

### Usage

#### Command Line Interface

```bash
# Generate MEA files from enrollment records
python -m app.services.mea_exporter --page 1 --limit 100
python -m app.services.mea_exporter --contract_id H8879 --date_from 2024-01-01
```

#### Programmatic Usage

```python
from app.utils.mea_generator import MEAFileGenerator
from app.utils.mea_mapper import MEAFieldMapper

# Initialize for local output
generator = MEAFileGenerator(
    output_dir="./mea_output",
    s3_only_mode=False
)

# Initialize for S3 upload
s3_generator = MEAFileGenerator(s3_only_mode=True)

# Generate MEA file
enrollment_records = [
    {
        'confirmation_number': 'CONF123456',
        'contract_id': 'H8879',
        'applicant_first_name': 'John',
        'applicant_last_name': 'Doe',
        'submit_date': '2024-03-15',
        # ... other enrollment fields
    }
]

filename, file_path = generator.generate_mea_file(
    enrollment_records,
    plan_name="H8879_001",
    is_test=True
)

# Get file information
file_info = generator.get_file_info(filename)
print(f"Generated file: {filename}")
print(f"Record count: {file_info['record_count']}")
print(f"File size: {file_info['file_size']} bytes")
```

### MEA Field Mapping

The MEA mapper (`MEAFieldMapper`) handles the complex transformation of enrollment data to MEA format:

```python
from app.utils.mea_mapper import MEAFieldMapper

# Initialize mapper
mapper = MEAFieldMapper()

# Map enrollment data to MEA fields
enrollment_data = {
    'confirmation_number': 'CONF123456',
    'contract_id': 'H8879',
    'applicant_birth_date': '1950-01-01',
    'applicant_phone': '555-123-4567'
}

mea_fields = mapper.map_enrollment_to_mea(enrollment_data)
# Returns: {1: 'CONF123456...', 2: 'H8879', 78: '19500101', ...}

# Validate mapped record
errors = mapper.validate_mapped_record(mea_fields)
if errors:
    print(f"Validation errors: {errors}")
```

### File Naming Convention

MEA files follow this naming pattern:

```
[P/T].STD.MEA.YYYYMMDD.Thhmmss.PLANNAME.nnnnnnnn.dat
```

Where:
- `P/T`: Production/Test indicator
- `YYYYMMDD`: Date of generation
- `Thhmmss`: Time of generation (T prefix + time)
- `PLANNAME`: Plan identifier (cleaned for filename use)
- `nnnnnnnn`: 8-digit sequence number

Examples:
- `P.STD.MEA.20240315.T143052.H8879_001.00000001.dat`
- `T.STD.MEA.20240315.T143052.TEST_PLAN.00000001.dat`

### MEA Layout Versions

The MEA file generator supports multiple layout versions to comply with CMS requirements:

#### MEA Layout v1 (Current - Until December 31, 2025)
- **File**: `app/config/mea_layout.json`
- **Effective**: Current production standard
- **Valid Through**: December 31, 2025
- **Race/Ethnicity**: Includes fields 211 (Race) and 213 (Ethnicity)
- **Gender Field**: Field 79 supports M/F/U (Male/Female/Unknown)

#### MEA Layout v2 (Effective January 1, 2026)
- **File**: `app/config/mea_layout_v2.json`
- **Effective Date**: January 1, 2026
- **CMS Compliance**: Updated for 2026 CMS directives

**Key Changes in v2:**
1. **Field 79: Gender Code → Sex Code**
   - Renamed from "Gender Code" to "Sex Code"
   - Removed "Unknown" option
   - Valid values: M (Male) or F (Female) only

2. **Field 211: Race (REMOVED)**
   - Field removed per CMS directive
   - Defaults to blank/"I choose not to answer"
   - Position maintained for backwards compatibility

3. **Field 213: Ethnicity (REMOVED)**
   - Field removed per CMS directive
   - Defaults to blank/"I choose not to answer"
   - Position maintained for backwards compatibility

4. **Field 214: OEC Flag (NEW)**
   - Required field (Y/N)
   - Indicates if enrollment is through Online Enrollment Center
   - Position: 5529

5. **Field 215: OEC Application Date (NEW)**
   - Situational - Required when OEC Flag = Y
   - Date format: CCYYMMDD
   - Position: 5530-5537

6. **Field 216: OEC Application Number (NEW)**
   - Situational - Required when OEC Flag = Y
   - Length: 12 characters
   - Position: 5538-5549

#### Version Selection Logic

The application automatically selects the appropriate MEA layout version based on:

```python
# From app/constants.py
MEA_V2_EFFECTIVE_DATE = date(2026, 1, 1)  # January 1, 2026

def should_use_mea_v2() -> bool:
    """
    Determine if MEA v2 layout should be used.
    Returns True if API_ENV is 'development' OR current date is >= 2026-01-01
    """
    return os.getenv(API_ENV, "").lower() == DEV_API_ENV or date.today() >= MEA_V2_EFFECTIVE_DATE
```

**Version Selection Rules:**
- **Development Environment**: Always uses v2 for testing
- **Production Environment (Before Jan 1, 2026)**: Uses v1
- **Production Environment (On/After Jan 1, 2026)**: Uses v2
- **Staging/Other Environments**: Uses v2 if date >= Jan 1, 2026

#### Testing MEA v2

```bash
# Force v2 usage in any environment
export API_ENV=development

# Generate MEA file with v2 layout
python -m app.services.mea.mea_exporter --contract_id H8879

# The service will automatically use mea_layout_v2.json
```

#### Migration Timeline

| Date | Environment | Layout Version |
|------|-------------|----------------|
| Now - Dec 31, 2025 | Production | v1 |
| Now - Dec 31, 2025 | Development | v2 (for testing) |
| Jan 1, 2026+ | All Environments | v2 |

#### Configuration Files

```bash
# MEA Layout v1 (current)
app/config/mea_layout.json

# MEA Layout v2 (2026+)
app/config/mea_layout_v2.json
```

The MEA generator will automatically load the correct layout file based on the environment and date.

### Supported Transformations

The MEA mapper supports over 40 different field transformations:

#### Basic Transformations
- `string_pad`: Pad string with spaces to exact length
- `string_pad_upper`: Convert to uppercase and pad
- `zero_pad`: Pad numeric values with leading zeros
- `date_ccyymmdd`: Format dates to CCYYMMDD format

#### Phone and Address Transformations
- `phone_area_code`: Extract 3-digit area code
- `phone_number`: Extract 7-digit phone number
- `zip_code_5`: Extract 5-digit zip code
- `zip_code_plus4`: Extract zip+4 extension

#### Name Transformations
- `extract_first_name`: Extract first name from full name
- `extract_last_name`: Extract last name from full name

#### Boolean Transformations
- `boolean_yn`: Convert boolean values to Y/N
- `boolean_yn_optional`: Allow empty values for optional fields

#### Code Mappings
- `race_code_to_yn`: Convert race codes to Y/N format
- `race_code_to_letter`: Map race codes to specific letters
- `ethnicity_code_to_letter`: Map ethnicity codes to letters
- `language_code_mapping`: Map language values to standard codes

#### Conditional Transformations
- `extract_last_name_conditional`: Extract name only if authorized rep exists
- `individual_signature_indicator_conditional`: Set signature indicator based on rep status
- `guardian_signature_date_conditional`: Set guardian signature date conditionally

## Utility Classes

### Secrets Manager Utils (`secrets_manager_utils.py`)

Provides secure access to AWS Secrets Manager for storing and retrieving sensitive configuration data.

```python
from app.utils.secrets_manager_utils import SecretsManagerClient

# Initialize client
secrets = SecretsManagerClient(region_name='us-east-1')

# Get secret
db_config = secrets.get_secret('database-config')
api_key = secrets.get_secret('vendor-api-key')

# Store secret
secrets.put_secret('new-api-key', {'key': 'value'})
```

### Enrollment API Client (`enrollment_api_client.py`)

HTTP client for interacting with enrollment data APIs with built-in retry logic and error handling.

```python
from app.utils.enrollment_api_client import EnrollmentAPIClient

# Initialize client
client = EnrollmentAPIClient(
    base_url="https://api.example.com",
    api_key="your-api-key"
)

# Fetch enrollment data
enrollments = client.get_enrollments(
    page=1,
    limit=100,
    date_from='2024-01-01',
    plan_id='H8879'
)

# Get specific enrollment
enrollment = client.get_enrollment_by_id('CONF123456')
```

### Anonymizer Utils

Data anonymization utilities for protecting sensitive information in test environments.

#### Anonymize Member (`anonymize_member.py`)

```python
from app.utils.anonymizer.anonymize_member import anonymize_member_data

# Anonymize member data
original_data = {
    'first_name': 'John',
    'last_name': 'Doe',
    'ssn': '123-45-6789',
    'email': 'john.doe@email.com'
}

anonymized = anonymize_member_data(original_data)
# Returns: {'first_name': 'Jane', 'last_name': 'Smith', 'ssn': '***-**-****', ...}
```

#### Generate Member CSV (`generate_member_csv.py`)

```python
from app.utils.anonymizer.generate_member_csv import generate_test_members

# Generate test member data
test_members = generate_test_members(count=1000)

# Export to CSV
import csv
with open('test_members.csv', 'w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=test_members[0].keys())
    writer.writeheader()
    writer.writerows(test_members)
```

### SFTP Utilities (`sftp_util.py`)

Secure file transfer utilities for vendor integrations with connection pooling and retry logic.

```python
from app.utils.sftp_util import SFTPClient

# Initialize SFTP client
sftp = SFTPClient(
    hostname='sftp.vendor.com',
    username='user',
    password='pass',
    port=22
)

# Upload files
with sftp:
    sftp.upload_file('/local/file.dat', '/remote/file.dat')
    
    # Upload directory
    sftp.upload_directory('/local/dir/', '/remote/dir/')
    
    # Download files
    sftp.download_file('/remote/file.dat', '/local/file.dat')
    
    # List directory
    files = sftp.list_directory('/remote/dir/')
```

### Vendor SFTP Configuration (`vendor_sftp_config.py`)

Centralized configuration for vendor SFTP connections.

```python
from app.config.vendor_sftp_config import get_vendor_sftp_config

# Get vendor SFTP configuration
config = get_vendor_sftp_config('Reveleer')
# Returns: {'hostname': '...', 'username': '...', 'port': 22, ...}

# List available vendors
vendors = get_vendor_sftp_config.list_vendors()
```

## Runtime

## Before run FastAPI application use below configuration for vendor specific configuration


### SFTP ingestion vendor configuration (before running main.py)

Set the following environment variables for multi-vendor SFTP ingestion. Add them to your `.env` (recommended) or export them in your shell before starting the app.
VENDOR is empty by default. Add the vendor name to the VENDORS list to enable it.

```bash
# Comma-separated list of enabled vendors
VENDORS=vendorname

# VBA
VBA_SFTP_HOST=
VBA_SFTP_PORT=
VBA_SFTP_USER=
VBA_REMOTE_PATH=
VBA_SECRET_NAME=
AWS_REGION=
VBA_BASE_PREFIX=

# CONNECTURE
CONNECTURE_SFTP_HOST=
CONNECTURE_SFTP_PORT=
CONNECTURE_REMOTE_PATH=
CONNECTURE_SECRET_NAME=
AWS_REGION=
CONNECTURE_BASE_PREFIX=
CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS=false 
```

Note:
- Keep only one AWS_REGION definition in your final .env to avoid duplicates.
- The CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS flag controls whether remote files are deleted after a successful upload.


> Start the FastAPI application:
>
> ```bash
> python main.py
> ```
>
> This will start the API server on http://localhost:8000
>
> Health check endpoint: http://localhost:8000/health
> API documentation: http://localhost:8000/docs
> Alternative documentation: http://localhost:8000/redoc

## Further Documentation

> API project structure:
>
> - `main.py`: Application entry point
> - `app/`: Application modules
>   - `services/`: Core business logic
>     - `edi_processor.py`: **EDI file generation and processing (Core Component)**
>     - `mea/`: **MEA-specific services**
>       - `mea_exporter.py`: **MEA file export service**
>   - `api/`: API routes and endpoints
>     - `health.py`: Health check endpoint
>   - `utils/`: Utility modules
>     - `edi_creator.py`: EDI template rendering
>     - `mea_generator.py`: **MEA file generation (Core Component)**
>     - `mea_mapper.py`: **MEA field mapping and transformations (Core Component)**
>     - `data_mapper/`: Data mapping for various EDI types
>       - `Reveleer_837p_mapper.py`: 837P professional claims mapping
>       - `Reveleer_837i_mapper.py`: 837I institutional claims mapping
>     - `anonymizer/`: **Data anonymization utilities**
>       - `anonymize_member.py`: **Member data anonymization**
>       - `generate_member_csv.py`: **Test member data generation**
>     - `enrollment_api_client.py`: **Enrollment data API client**
>     - `secrets_manager_utils.py`: **AWS Secrets Manager integration**
>     - `sftp_util.py`: **SFTP utilities for vendor file transfers**
>     - `s3util.py`: AWS S3 utilities
>     - `rest_client.py`: HTTP client for vendor APIs
>     - `logging_utils.py`: Logging configuration
>   - `config/`: Configuration files
>     - `mea_layout.json`: **MEA field layout and transformation definitions**
>     - `vendor_sftp_config.py`: **Vendor SFTP connection configurations**
> - `templates/`: Jinja2 EDI templates
>   - `vendors/`: Vendor-specific templates
> - `tests/`: Test modules
>   - `test_*.py`: Unit and integration tests
>   - `test_mea_mapper.py`: **MEA mapper comprehensive tests**
>   - `test_mea_generator.py`: **MEA generator comprehensive tests**

### Key Components Added

1. **MEA File Generator** (`mea_generator.py`): Generates fixed-width MEA files with proper field positioning
2. **MEA Field Mapper** (`mea_mapper.py`): Maps enrollment data to MEA format with 40+ transformations
3. **MEA Exporter Service** (`mea_exporter.py`): Service layer for MEA file generation and export
4. **Anonymization Utilities**: Tools for protecting sensitive data in test environments
5. **Enrollment API Client**: Dedicated client for enrollment data retrieval
6. **Secrets Manager Utils**: Secure configuration management via AWS Secrets Manager
7. **SFTP Utilities**: Enhanced file transfer capabilities for vendor integrations
8. **Vendor SFTP Configuration**: Centralized vendor connection management

All new components include comprehensive test coverage and follow the established patterns for logging, error handling, and configuration management.

## Papa Eligibility File Generator

The Papa eligibility service generates member eligibility files in CSV format for Papa vendor requirements. It supports dual output modes (local and remote) with comprehensive data transformation and validation.

### Features

- **CSV format generation**: Creates Papa-compliant eligibility files with 100+ fields
- **Field mapping and transformation**: Maps member data to Papa format with data cleaning
- **Dual output modes**: Local filesystem for development, S3 + SFTP for production
- **Data validation**: Phone number formatting, gender mapping, date transformations
- **Boolean field handling**: Converts various boolean representations to 1/0/blank format
- **Environment-based processing**: Different behaviors for local vs production environments
- **Comprehensive logging**: Detailed processing and error reporting

### Environment Variables

#### Required for All Modes
```bash
API_ENV=development           # Environment: local, development, production, staging
COREAPI_BASE_URL=http://127.0.0.1:3000  # Base URL for member data API
```

#### Local Development Configuration
```bash
API_ENV=local                # Set to 'local' for local file output only
```

#### Production Configuration
```bash
API_ENV=production           # Set to 'production' for S3 + SFTP upload
S3_BUCKET=your_bucket   # S3 bucket for file storage
# AWS credentials for S3 access
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
AWS_REGION=us-east-1
# Papa SFTP credentials stored in AWS Secrets Manager
```

### Usage

#### Command Line Interface

```bash
# Basic usage - generate Papa eligibility files
python -m app.jobs.papa_eligibility_job

# The job automatically:
# - Fetches member data for group HMH8879
# - Applies Papa-specific field transformations
# - Generates CSV file with proper naming convention
# - Uploads to S3 and SFTP (production) or saves locally (development)
```

#### Local Development Examples

```bash
# Set up local environment
export API_ENV=local
export COREAPI_BASE_URL=http://127.0.0.1:3000

# Generate eligibility file locally
python -m app.jobs.papa_eligibility_job

# Output: Saves file to app/output/papa_eligibility/
# Filename format: HMI_EligibilityTest_YYYYMMDD.csv
```

#### Production Examples

```bash
# Set up production environment
export API_ENV=production
export S3_BUCKET=your_s3_bucket
export AWS_ACCESS_KEY_ID=your_access_key
export AWS_SECRET_ACCESS_KEY=your_secret_key
export COREAPI_BASE_URL=https://api.production.com

# Generate and upload eligibility file
python -m app.jobs.papa_eligibility_job

# Output: Uploads to both S3 and Papa SFTP server
# S3 Key: papa/eligibility/HMI_Eligibility_YYYYMMDD.csv
# SFTP Path: /sftp-joinpapa/healthy-mississippi/HMI_Eligibility_YYYYMMDD.csv
```

### Programmatic Usage

```python
from app.services.papa_eligibility_service import PapaEligibilityService

# Initialize service
service = PapaEligibilityService()

# Process eligibility file with custom parameters
success = service.process_eligibility_file(
    group_id="HMH8879",
    api_params=None,  # Optional API parameters
    output_dir="custom/output/path"
)

# Check result
if success:
    print("Papa eligibility file processed successfully")
else:
    print("Processing failed - check logs for details")
```

### File Naming Convention

Papa eligibility files follow environment-specific naming patterns:

#### Development/Test Environment
```
HMI_EligibilityTest_YYYYMMDD.csv
```

#### Production Environment
```
HMI_Eligibility_YYYYMMDD.csv
```

Where:
- `YYYYMMDD`: Current date (year/month/day)
- File includes 100+ fields as per Papa specification

### Scheduled Processing

The Papa eligibility job can be scheduled using the built-in scheduler:

```python
# Weekly processing (runs every Sunday at 2 AM)
# Automatically configured in the application scheduler
```

### File Upload Destinations

#### S3 Upload
- **Bucket**: Configured via `S3_BUCKET` environment variable
- **Key Pattern**: `papa/eligibility/{filename}`
- **Metadata**: Includes environment, timestamp, vendor, and file type

#### SFTP Upload
- **Server**: Papa's SFTP server (configured in vendor SFTP config)
- **Path**: Environment-specific directories
  - Test: `/sftp-joinpapa/healthy-mississippi/TEST/`
  - Production: `/sftp-joinpapa/healthy-mississippi/`
- **Authentication**: Private key authentication via AWS Secrets Manager

### Error Handling and Validation

#### Data Validation
- Required field validation per Papa specifications
- Field length validation with automatic truncation
- Data type validation and conversion
- Phone number format validation

#### Error Recovery
- Graceful handling of missing or invalid data
- Detailed logging for troubleshooting
- Partial success handling (S3 OR SFTP success = overall success)
- Field-level error reporting

### Performance Considerations

- **Batch Processing**: Processes all eligible members in a single job run
- **Memory Efficiency**: Streams data processing to handle large member datasets
- **Concurrent Uploads**: Parallel uploads to S3 and SFTP for faster processing
- **Error Tolerance**: Continues processing even if individual member records have issues

### Troubleshooting

#### Common Issues

1. **API Connection Failures**
   ```bash
   # Check API connectivity
   curl $COREAPI_BASE_URL/member-data/?group_id=HMH8879
   ```

2. **SFTP Upload Failures**
   ```bash
   # Check SFTP credentials in AWS Secrets Manager
   # Verify IP whitelisting with Papa
   # Check network connectivity to Papa's SFTP servers
   ```

3. **Data Validation Errors**
   ```bash
   # Check member data quality in source system
   # Review Papa field requirements
   # Validate phone number and date formats
   ```

4. **S3 Upload Issues**
   ```bash
   # Verify AWS credentials and permissions
   # Check S3 bucket exists and is accessible
   # Ensure proper IAM policies for PutObject
   ```

#### Logging

The Papa eligibility service provides comprehensive logging:
- Member data fetching progress
- Field transformation details
- Upload status for both S3 and SFTP
- Validation error details
- Performance metrics

Check logs for detailed processing information and error diagnosis.

 ## Scheduled Jobs

Scheduled jobs are triggered by **AWS EventBridge Scheduler** via SQS messages sent directly to the job queue. See [SQS Based Job Triggers](#sqs-based-job-triggers) and `app/docs/sqs_job_documentation.md` for message format, job types, and examples.

### Available Scheduled Jobs

#### SFTP Ingestion Job
- **Purpose**: Ingest files from vendor SFTP servers
- **Schedule**: Daily at configured hours
- **Environments**: Development and Production

#### MEA Reveleer Export Job
- **Purpose**: Export MEA files to Reveleer
- **Schedule**: Daily at configured hours
- **Configuration**: Uses `MEA_REVELEER_JOB_ID` constant

#### Avesis EDI Export Job
- **Purpose**: Export EDI files to Avesis
- **Schedule**: Daily at configured hours
- **Configuration**: Uses `AVESIS_EDI_JOB_ID` constant

#### Papa Eligibility Export Job
- **Purpose**: Generate and upload Papa eligibility files
- **Schedule**: Weekly (Sundays at 2:00 AM)
- **Configuration**: Uses `PAPA_ELIGIBILITY_JOB_ID` constant

#### Cervey Eligibility Export Job
- **Purpose**: Generate and upload Cervey eligibility files
- **Schedule**: Weekly (Mondays at 11:00 PM)
- **Configuration**: Uses `CERVEY_ELIGIBILITY_JOB_ID` constant

#### Connecture SFTP Ingestion Job
- **Purpose**: Hourly ingestion from Connecture SFTP
- **Schedule**: Every hour
- **Configuration**: Uses `CONNECTURE_SFTP_JOB_ID` constant

#### Reveleer LISHIST SFTP Ingestion Job
- **Purpose**: Monthly Reveleer LISHIST file ingestion
- **Schedule**: Monthly on the 10th at configured hours
- **Configuration**: Uses `REVELEERLISHIST_JOB_ID` constant

### Manual Job Execution

Individual jobs can be executed manually for testing:

```bash
# Run Papa eligibility job immediately
python -m app.jobs.papa_eligibility_job

# Run Cervey eligibility job immediately
python -m app.jobs.cervey_eligibility_job

# Run Nomi ID Card export job immediately
python -m app.jobs.nomi_idcard_job

# Run AKOS eligibility job immediately
python -m app.jobs.akos_eligibility_job

# Run SDS eligibility job immediately
python -m app.jobs.sds_eligibility_job

# Run MEA export job
python -m app.services.mea.mea_exporter --contract_id H8879

# Run EDI export job
python -m app.services.edi_processor Avesis 834 --page 1 --batch-size 1000
```

## Nations Benefit Eligibility

### Overview
The Nations Benefit eligibility system generates pipe-delimited eligibility files following the Nations Benefit file format specification.

### File Format
- **Format**: Pipe-delimited (|) text file
- **Naming Convention**: `H729_ELF2_NPP_WLY_{ENVIRONMENT}_{YYYYMMDD}.txt`
- **Structure**: Header + Data Records + Trailer
- **Fields**: 44 member data fields as specified in the layout

### Usage

#### Running the Job
```bash
# Production environment
python -m app.jobs.nations_benefit_eligibility_job

# Local development
API_ENV=local python -m app.jobs.nations_benefit_eligibility_job
```

#### Generating Test Files
```python
from app.services.nations_benefit_eligibility_service import NationsBenefitEligibilityService

service = NationsBenefitEligibilityService()
service.generate_test_file(sample_size=10)
```

### Configuration
- **Group ID**: Set `NATIONS_BENEFIT_GROUP_ID` in constants.py
- **Layout**: Defined in `app/config/nations_benefit_layout.json`
- **Output**: 
  - Local: `app/output/nations_benefit_eligibility/`
  - Production: S3 and SFTP upload

## Cigna Claims Export Job

### Overview
The Cigna Claims export system generates pipe-delimited paid claims files for Cigna. It runs monthly on the 1st of each month and exports the prior month's claims data.

### File Format
- **Format**: Pipe-delimited (|) text file
- **Naming Convention**: `QUALX_PaidClaims_{YYYYMMDD}.txt`
- **Structure**: 36 fields including claim details, provider info, patient data, and financial amounts

### Usage

#### Running the Job
```bash
# Run with default parameters (prior month's date range)
python -m app.jobs.cigna_claims_job

# Run with specific date range (overrides prior month calculation)
python -m app.jobs.cigna_claims_job --paid_date_from 2025-06-01 --paid_date_to 2025-06-30

# Local development
API_ENV=local python -m app.jobs.cigna_claims_job
```

#### Programmatic Usage
```python
from app.services.cigna_claims_service import CignaClaimsService

service = CignaClaimsService()

# Use prior month (default)
service.process_claims_file()

# With specific dates
service.process_claims_file(
    paid_date_from="2025-06-01",
    paid_date_to="2025-06-30",
)
```

### Date Parameters
- **paid_date_from**: Start date filter (YYYY-MM-DD format). Defaults to first day of prior month.
- **paid_date_to**: End date filter (YYYY-MM-DD format). Defaults to last day of prior month.
- When run on July 1st, it automatically exports claims from June 1st to June 30th.

### Schedule
- **Frequency**: Monthly (1st of each month)
- **Hour (Dev)**: 12:00
- **Hour (Prod)**: 11:00
- **Enable Flag**: `ENABLE_CIGNA_CLAIMS_JOB=true`

### Configuration
- **Output**:
  - Local: `app/output/cigna_claims/`
  - Production: S3 and SFTP upload
- **SFTP Path**: `/In/PaidClaims/`
- **SFTP Path Dev And Test**: `/Out/TestClaims`



### File Structure

## MedWatch Eligibility

### Overview
The MedWatch eligibility system generates pipe-delimited eligibility files following the MedWatch file format specification.

### File Format
- **Format**: Pipe-delimited (|) text file
- **Naming Convention**: `MedWatch_Eligibility_{YYYYMMDD}.txt`
- **Structure**: Member data records with MedWatch-specific field mappings

### Usage

#### Running the Job
```bash
# Use system date (default for both date_from and date_to)
python -m app.jobs.medwatch_eligibility_job

# With all  group_id 
python -m  app.jobs.medwatch_eligibility_job --date_from 2025-08-01 --date_to 2025-11-01

# With specific group_id
python -m app.jobs.medwatch_eligibility_job --group_id BVHC

# With specific date range
python -m app.jobs.medwatch_eligibility_job --group_id BVHC --date_from 2024-01-01 --date_to 2024-12-31

# Local development
API_ENV=local python -m app.jobs.medwatch_eligibility_job --group_id BVHC
```

#### Programmatic Usage
```python
from app.services.medwatch_eligibility_service import MedWatchEligibilityService

service = MedWatchEligibilityService()

# Use system date (default)
service.process_eligibility_file(group_id="BVHC")

# With specific dates
service.process_eligibility_file(
    group_id="BVHC",
    date_from="2024-01-01",
    date_to="2024-12-31"
)
```

### Date Parameters
- **date_from**: Start date filter (YYYY-MM-DD format). Defaults to system date if not provided.
- **date_to**: End date filter (YYYY-MM-DD format). Defaults to system date if not provided.
- Both parameters are optional and will use the current system date when not specified.

### Configuration
- **Group ID**: Set `MEDWATCH_GROUP_ID` in constants.py or pass via command line
- **Output**:
  - Local: `app/output/medwatch_eligibility/`
  - Production: S3 and SFTP upload

## Diagnosis and Procedure Report

### Overview
The Diagnosis and Procedure Report generates weekly paid claims data in Excel format, including diagnosis codes, procedure codes, and service location information.

### File Format
- **Format**: Excel (.xlsx)
- **Naming Convention**: `YYYYMMDDDiagnosisandProcedureReport.xlsx`
- **Sheet Name**: "Diagnosis and Procedure"
- **Structure**: Header row with bold formatting + claim data records

### Usage

#### Running the Job
```bash
# Run with default settings (prior week)
python -m app.jobs.diagnosis_procedure_claim_job

# Run with custom date range
python -m app.jobs.diagnosis_procedure_claim_job --date_from 2025-08-01 --date_to 2025-08-30

# Run with specific group ID
python -m app.jobs.diagnosis_procedure_claim_job --group_id HMH8879 --date_from 2025-08-01 --date_to 2025-08-30
```

### Schedule
- **Frequency**: Weekly (Every Monday at 6:00 AM)
- **Data Range**: Prior week's paid claims (Monday to Sunday)
- **Output Format**: Excel (.xlsx) with formatted headers and auto-adjusted columns

### Fields Included
- Member information (ID, Name, Date of Birth)
- Claim details (Claim ID, Date of Service)
- Diagnosis codes (up to 12 codes)
- Procedure codes (up to 9 codes)
- Provider information (First Name, Last Name)
- Service location details (Location, City, State, Zip)
- Place of Service (POS ID)

### Configuration
- **Group ID**: Set `DIAGNOSIS_PROCEDURE_CLAIM_GROUP_ID` in constants.py (default: HMH8879)
- **API Endpoint**: `/diagnosisandprocedure/paid-claims`
- **Enable/Disable**: Set `ENABLE_DIAGNOSIS_PROCEDURE_CLAIM` environment variable
- **Output**:
  - Local: `app/output/diagnosis_procedure_claim/`
  - Production: S3 upload to `s3://{bucket}/diagnosis_procedure_claim/`

### Parameters
- **date_from**: Start date for claims (YYYY-MM-DD). Defaults to prior week Monday if not provided.
- **date_to**: End date for claims (YYYY-MM-DD). Defaults to prior week Sunday if not provided.
- **group_id**: Group ID for filtering claims (default: HMH8879)

### Output Locations
- **Local**: `app/output/diagnosis_procedure_claim/`
- **S3**: `s3://{bucket}/diagnosis_procedure_claim/`
- **Email**: SMTP delivery (non-local environments)

### Features
- Automatic pagination to fetch all claims
- Excel formatting with bold headers
- Auto-adjusted column widths for readability
- Data validation and error reporting
- S3 upload and email delivery
- Comprehensive logging

## Cervey Eligibility Export Job

The Cervey eligibility service generates member eligibility files in Excel format for Cervey vendor requirements.

### Usage

```bash
# Run with automatic date calculation (past 7 days: Tuesday to Monday)
python -m app.jobs.cervey_eligibility_job


```

### Schedule
- **Frequency**: Weekly (Every Monday at 11:00 PM)
- **Data Range**: Past 7 days (Tuesday through Monday)
- **Output Format**: Excel (.xlsx) with 61 fields
- **File Name**: `QualexaMemberimportMMDDYYYY_HHMMSS.xlsx`

### Output Locations
- **Local**: `app/output/cervey_eligibility/`
- **S3**: `s3://{bucket}/cervey/eligibility/`
- **SFTP**: Configured per vendor settings

## Cervey Accumulator Export Job

The Cervey accumulator service generates daily accumulator files for Cervey.

### Usage

```bash
# Run cervey accumulator export
python -m app.jobs.cervey_accumulator_job
```

### Schedule
- **Frequency**: Daily at 10:30 AM
- **Output Format**: Excel (.xlsx)
- **File Name**: `CAS_Accums_YYYYMMDD.xlsx`

### Output Locations
- **Local**: `app/output/cervey_accumulator/`
- **S3**: `s3://{bucket}/cervey/accumulator/` (or configured bucket/prefix)
- **SFTP**: `/ClaimsSupport/Accumulator`

### Transformations
- **Cardholder ID**: If value length is 11, drop the last 2 characters (person code)
- **DOB**: Output as `MM/DD/YYYY`
- **Gender**: Normalize to `F`, `M`, or `U` (fallback `U`)
- **Relationship**: `01 -> 1`, `02 -> 2`, all others -> `3`
- **Amount Applied To Deductible**: blank/null -> `0.00`
- **Amount Applied To OOP**: blank/null -> `0.00`
- **Plan Pd Amt**: blank/null -> `0.00`


# SQS Based Job Triggers
- refer app/docs/sqs_job_documentation.md

## MedWatch SFTP-S3 Service

The MedWatch SFTP-S3 service automatically downloads files from MedWatch's SFTP server and uploads them to S3 for processing. It specifically targets files matching the pattern `MedWatch_QualexaHealthcare_YYYY.MM.DD.csv` from the OUT folder.

### Features

- **Pattern-based file discovery**: Automatically finds files matching MedWatch naming convention
- **Chunked file transfers**: Downloads files in 8MB chunks for memory efficiency
- **Multi-worker processing**: Parallel file transfers using configurable thread pools
- **S3 integration**: Uploads files to S3 with proper metadata and key structure
- **Retry logic**: Implements exponential backoff for SFTP connection and transfer failures
- **Memory management**: Proper cleanup of temporary files and SFTP connections
- **Environment support**: Handles both development and production configurations
- **Comprehensive logging**: Detailed logging for monitoring and debugging

### Environment Variables

#### Required Configuration
```bash
API_ENV=development           # Environment: development, production
S3_BUCKET=your_s3_bucket     # S3 bucket for file storage
AWS_REGION=us-east-1         # AWS region
# AWS credentials for S3 access
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
```

#### MedWatch SFTP Configuration
MedWatch SFTP credentials are managed through AWS Secrets Manager and the vendor SFTP configuration system. The service automatically retrieves connection details from the `medwatch` vendor configuration.

### Usage

#### Scheduled Processing (Automatic)
The MedWatch SFTP-S3 service runs automatically every 8 hours:
- **Development**: 1:00 AM, 9:00 AM, 5:00 PM
- **Production**: 12:00 AM, 8:00 AM, 4:00 PM

#### Manual Execution
```bash
# Run the job immediately
python -m app.jobs.medwatch_sftp_s3_job

# The job will:
# - Connect to MedWatch SFTP server
# - List files in the OUT directory
# - Filter for MedWatch_QualexaHealthcare_*.csv files
# - Download new files not already in S3
# - Upload to S3 with proper organization
```

#### Programmatic Usage
```python
from app.services.medwatch_sftp_s3_service import MedWatchSftpS3Service

# Initialize service
service = MedWatchSftpS3Service()

# Process all MedWatch files
result = service.process_medwatch_files(max_workers=5)

# Check result
if result['success']:
    print(f"Transferred {result['files_transferred']} files")
    print(f"Total bytes: {result['total_bytes_transferred']}")
else:
    print(f"Processing failed: {result['message']}")
```

### File Organization

#### Source (MedWatch SFTP)
- **Directory**: `/OUT/`
- **Pattern**: `MedWatch_QualexaHealthcare_YYYY.MM.DD.csv`
- **Examples**: 
  - `MedWatch_QualexaHealthcare_2024.01.15.csv`
  - `MedWatch_QualexaHealthcare_2024.12.31.csv`

#### Destination (S3)
- **Key Pattern**: `medwatch/{YYYY-MM-DD}/{filename}`
- **Examples**:
  - `medwatch/2024-01-15/MedWatch_QualexaHealthcare_2024.01.15.csv`
  - `medwatch/2024-12-31/MedWatch_QualexaHealthcare_2024.12.31.csv`

#### Metadata
Files uploaded to S3 include comprehensive metadata:
```json
{
  "source": "medwatch-sftp",
  "environment": "development",
  "upload_timestamp": "2024-01-15T10:30:00",
  "original_size": "1048576",
  "download_timestamp": "2024-01-15T10:29:45"
}
```

### Configuration

#### Vendor SFTP Configuration
The service uses the existing vendor SFTP configuration system:

```python
# In app/config/vendor_sftp_config.py
"medwatch": {
    "secret_name": "medwatch-sftp-cred",
    "secret_keys": {
        "host": "host",
        "username": "username",
        "private_key": "",
        "password": "password",
    },
    "sftp_settings": {
        "port": 22,
        "timeout": 30,
        "remote_directory": ".",
        "remote_directory_prod": "."
    }
}
```

#### Performance Settings
```python
# Configurable in constants.py
CHUNK_SIZE = 8 * 1024 * 1024  # 8MB chunks for file transfer
MAX_RETRIES = 3               # Maximum retry attempts
MAX_THREAD_WORKERS = 8        # Default worker threads
```

### Error Handling and Recovery

#### SFTP Connection Issues
- Automatic retry with exponential backoff
- Support for both password and private key authentication
- Comprehensive connection error logging

#### File Transfer Failures
- Per-file retry logic (up to 3 attempts)
- Partial success handling (continues with other files)
- Detailed error reporting for failed transfers

#### Memory Management
- Chunked file downloads to prevent memory issues
- Automatic cleanup of temporary files
- Proper SFTP connection management

### Monitoring and Logging

#### Key Metrics Logged
- Number of files discovered and processed
- Transfer rates and file sizes
- Success/failure rates
- Processing time and performance metrics

#### Log Examples
```
[INFO] Found 3 MedWatch files out of 15 total files
[INFO] Transferring file MedWatch_QualexaHealthcare_2024.01.15.csv (attempt 1/3)
[INFO] Successfully transferred MedWatch_QualexaHealthcare_2024.01.15.csv to s3://bucket/medwatch/2024-01-15/
[INFO] MedWatch SFTP-S3 processing completed in 45.2s: 3 files transferred
```

### Integration with SQS

The MedWatch SFTP-S3 service can be triggered via SQS messages:

```json
{
  "job_type": "medwatch_sftp_s3",
  "parameters": {
    "max_workers": 5
  }
}
```

### Troubleshooting

#### Common Issues

1. **SFTP Connection Failures**
   ```bash
   # Check MedWatch SFTP credentials in AWS Secrets Manager
   # Verify IP whitelisting with MedWatch
   # Check network connectivity to MedWatch's SFTP servers
   ```

2. **File Pattern Matching Issues**
   ```bash
   # Verify file names exactly match: MedWatch_QualexaHealthcare_YYYY.MM.DD.csv
   # Check for case sensitivity in file names
   # Ensure date format is correct (YYYY.MM.DD)
   ```

3. **S3 Upload Issues**
   ```bash
   # Verify AWS credentials and permissions
   # Check S3 bucket exists and is accessible
   # Ensure proper IAM policies for PutObject
   ```

4. **Memory Issues with Large Files**
   ```bash
   # The service uses 8MB chunks to handle large files
   # Monitor memory usage during transfers
   # Adjust MAX_THREAD_WORKERS if needed
   ```

#### Health Checks

The service provides comprehensive health monitoring:
- File discovery and filtering metrics
- Transfer success/failure rates
- Performance benchmarks
- Error categorization and reporting

---

## SQS Integration Updates

### Available Job Types (Add to existing SQS section)

#### SFTP Ingestion Jobs
- `sftp_ingestion`: Legacy SFTP ingestion
- `sftp_vendor_ingestion`: Vendor-specific SFTP ingestion
- `connecture_hourly_ingestion`: Connecture hourly ingestion
- `reveleerlishist_ingestion`: Reveleer LISHIST ingestion
- **`medwatch_sftp_s3`: MedWatch SFTP-S3 file transfer** ← Add this line

- `cas_daily_ingestion`: CAS daily SFTP ingestion

#### Export Jobs
- `cervey_eligibility_export`: Cervey eligibility export
- `cervey_accumulator_export`: Cervey accumulator export

### SQS Message Examples (Add to existing SQS section)

#### MedWatch SFTP-S3 Job Examples

##### Basic MedWatch SFTP-S3 Job
```json
{
  "job_type": "medwatch_sftp_s3",
  "job_id": "medwatch_sync_20241205",
  "parameters": {
    "max_workers": 5
  }
}
```

##### MedWatch SFTP-S3 with Default Settings
```json
{
  "job_type": "medwatch_sftp_s3"
}
```

### Job Response Examples (Add to existing SQS section)

#### Successful MedWatch SFTP-S3 Job Response
```json
{
  "job_id": "medwatch_sync_20241205",
  "job_type": "medwatch_sftp_s3",
  "success": true,
  "start_time": "2024-12-05T10:00:00",
  "end_time": "2024-12-05T10:05:30",
  "files_processed": 5,
  "files_transferred": 5,
  "files_failed": 0,
  "total_bytes_transferred": 10485760,
  "elapsed_time": 330.5,
  "max_workers": 5
}
```

#### Failed MedWatch SFTP-S3 Job Response
```json
{
  "job_id": "medwatch_sync_20241205",
  "job_type": "medwatch_sftp_s3",
  "success": false,
  "start_time": "2024-12-05T10:00:00",
  "end_time": "2024-12-05T10:01:15",
  "errors": [
    "SFTP connection failed: Connection timeout"
  ],
  "max_workers": 5
}
```

---

## Scheduled Jobs Updates (Add to existing Scheduled Jobs section)

#### MedWatch SFTP-S3 Ingestion Job
- **Purpose**: Download MedWatch files from SFTP and upload to S3
- **Schedule**: Every 8 hours (different times for dev/prod environments)
- **Configuration**: Uses `MEDWATCH_SFTP_S3_JOB_ID` constant
- **Pattern**: Targets `MedWatch_QualexaHealthcare_YYYY.MM.DD.csv` files
- **Environment Differences**: 
  - Dev: 1:00 AM, 9:00 AM, 5:00 PM
  - Prod: 12:00 AM, 8:00 AM, 4:00 PM
### Manual Job Execution (Add to existing section)

```bash
# Run MedWatch SFTP-S3 job immediately
python -m app.jobs.medwatch_sftp_s3_job
```

#### CAS Daily SFTP Ingestion Job
- **Purpose**: Pull CAS accumulator files from SFTP and upload to S3
- **Schedule**: Daily at 10:30 AM
- **Configuration**: Uses `CAS_SFTP_JOB_ID` constant
- **Remote Path**: `/Seva Rx/Accumulators/Prod`
- **Filename Pattern**: `CAS_Accums_YYYYMMDD.txt`

#### Cervey Accumulator Export Job
- **Purpose**: Export daily accumulator file for Cervey
- **Schedule**: Daily at 10:30 AM
- **Configuration**: Uses `CERVEY_ACCUMULATOR_JOB_ID` constant
- **Output**: `CAS_Accums_YYYYMMDD.xlsx` to `/ClaimsSupport/Accumulator`

#### zelis/Connecture Provider Demographic Export Job
- **Purpose**: Export provider demographic file for zelis/Connecture
- **Schedule**: Monthly on the 8th (time varies by environment)
- **Configuration**: `ENABLE_ZELIS_CONNECTURE_PROVIDER=true` and `ZELIS_CONNECTURE_PROVIDER_JOB_ID`
- **Output**: S3 key `zelis/provider/{filename}` and SFTP directory from vendor config
- **Manual Run**: `python -m app.jobs.provider_demographic_job`

##### Manual Run Instructions (Provider Demographic Job)

Run from `data-pipelines-python`:

```bash
# Local mode: generates file locally only (no S3/SFTP upload)
export API_ENV=local
export COREAPI_BASE_URL=http://localhost:3000
export LOCAL_OUTPUT_DIR=app/output/zelis_connecture_provider
python -m app.jobs.provider_demographic_job
```
Expected behavior:
- Local (`API_ENV=local`): file is written to `LOCAL_OUTPUT_DIR` (default: `app/output/zelis_connecture_provider`).
- Non-local (`API_ENV=development` or `production`): file is generated in `temp/zelis_connecture_provider`, uploaded to S3 (`zelis/provider/{filename}`) and vendor SFTP, then removed locally if at least one upload succeeds.

##### File Structure (Provider Demographic)

```text
data-pipelines-python/
  app/
    config/
      provider_demographic_layout.json            # Field layout and output
```



## Sunfire Provider Export

### Overview
The Sunfire export system generates pipe-delimited provider files following the Sunfire file format specification. It runs monthly on the second Friday of each month and exports provider network data.

### File Format
- **Format**: Pipe-delimited (|) text file
- **Naming Convention**: `Healthy Mississippi Inc_Provider_MMDDYYYY.txt`
- **Structure**: Header row + Provider data records
- **Fields**: 14 provider data fields including NPI, demographics, address, and specialty information

### Usage

#### Running the Job
```bash
# Run with default settings (exports all providers for contract H8879)
python -m app.jobs.sunfire_export

# Run with specific contract ID
python -m app.jobs.sunfire_export --contract_id H8879

# Run with date range filtering
python -m app.jobs.sunfire_export --contract_id H8879 --date_from 2024-01-01 --date_to 2024-12-31

# Local development (saves file locally, skips S3 and SFTP)
API_ENV=local python -m app.jobs.sunfire_export --contract_id H8879
```

#### Programmatic Usage
```python
from app.jobs.sunfire_export import run_sunfire_export

# Basic export
result = run_sunfire_export(contract_id="H8879")

# With date filtering
result = run_sunfire_export(
    contract_id="H8879",
    date_from="2024-01-01",
    date_to="2024-12-31"
)

# Check result
if result.get('success'):
    print(f"Exported {result['provider_records']} provider records")
    print(f"File: {result['provider_filename']}")
    if result.get('s3_url'):
        print(f"S3 URL: {result['s3_url']}")
else:
    print(f"Export failed: {result.get('errors')}")
```

### Schedule
- **Frequency**: Monthly (2nd Friday of each month)
- **Hour (Dev)**: 10:00 AM
- **Hour (Prod)**: 9:00 AM
- **Default Contract**: H8879 (Healthy Mississippi)

### Environment Modes

#### Local Development Mode
```bash
export API_ENV=local
export COREAPI_BASE_URL=http://127.0.0.1:3000
python -m app.jobs.sunfire_export

# Output:
# - Saves file to: ./sunfire_output/
# - Skips S3 upload
# - Skips SFTP upload
# - File: Healthy Mississippi Inc_Provider_MMDDYYYY.txt
```

#### Development Mode (Non-Production)
```bash
export API_ENV=development
export S3_BUCKET=your-dev-bucket
python -m app.jobs.sunfire_export

# Output:
# - Uploads to S3 only
# - Skips SFTP upload
# - S3 Key: sunfire/provider/{filename}
```

#### Production Mode
```bash
export API_ENV=production
export S3_BUCKET=your-prod-bucket
python -m app.jobs.sunfire_export

# Output:
# - Uploads to S3
# - Uploads to Sunfire SFTP server
# - SFTP Path: Configured per vendor settings
```

### Configuration
- **Contract ID**: Set `SUNFIRE_CONTRACT_ID` in constants.py (default: H8879)
- **API Endpoint**: `/sunfire/providers`
- **Enable/Disable**: Set `ENABLE_SUNFIRE_JOB` environment variable
- **Output**:
  - Local: `./sunfire_output/`
  - S3: `s3://{bucket}/sunfire/provider/`
  - SFTP: Configured in vendor SFTP settings

### File Structure

#### Provider File Fields (14 total)
1. NPI (10 chars, numeric)
2. Provider Name (100 chars)
3. Specialty (50 chars)
4. Address Line 1 (100 chars)
5. Address Line 2 (100 chars)
6. City (50 chars)
7. State (2 chars)
8. ZIP Code (5 chars)
9. Phone Area Code (3 chars)
10. Phone Number (7 chars)
11. Gender (1 char: M/F)
12. Accepting New Patients (1 char: Y/N)
13. Network Status (20 chars)
14. Effective Date (10 chars: YYYY-MM-DD)

#### Sample Record
```
1234567890|Dr. John Smith MD|Internal Medicine|123 Main Street|Suite 100|Jackson|MS|39201|601|5551234|M|Y|In-Network|2024-01-01
```

### Parameters
- **contract_id**: Medicare Advantage contract ID (default: H8879)
- **date_from**: Filter providers by effective date start (YYYY-MM-DD format, optional)
- **date_to**: Filter providers by effective date end (YYYY-MM-DD format, optional)

### Data Processing
- **Automatic deduplication**: Removes duplicate provider records based on all field values
- **Field validation**: Validates required fields and data formats
- **Transformation**: Applies Sunfire-specific field transformations:
  - Phone number formatting (area code + 7-digit number)
  - ZIP code extraction (first 5 digits only)
  - Boolean Y/N conversions
  - String truncation to max lengths
  - Gender code mapping

### SFTP Configuration
Sunfire SFTP credentials are managed through AWS Secrets Manager and the vendor SFTP configuration system:

```python
# In app/config/vendor_sftp_config.py
"sunfire": {
    "secret_name": "sunfire-sftp-cred",
    "secret_keys": {
        "host": "host",
        "username": "username",
        "password": "password",
    },
    "sftp_settings": {
        "port": 22,
        "remote_directory": "/test/inbound",
        "remote_directory_prod": "/prod/inbound",
        "PROVIDER": {
            "remote_directory": "/test/providers",
            "remote_directory_prod": "/prod/providers"
        }
    }
}
```

### Features
- **Pagination support**: Automatically fetches all provider pages from API
- **Duplicate detection**: Removes duplicate provider records before file generation
- **MD5 hash generation**: Calculates file hash for integrity verification
- **Comprehensive logging**: Detailed logging for monitoring and debugging
- **Error handling**: Graceful error handling with detailed error messages
- **Temporary file cleanup**: Automatic cleanup of temporary files in S3 mode

### Error Handling

#### Common Issues

1. **API Connection Failures**
   ```bash
   # Check API connectivity
   curl $COREAPI_BASE_URL/sunfire/providers?contract_id=H8879&page=1&limit=10
   ```

2. **SFTP Upload Failures**
   ```bash
   # Check SFTP credentials in AWS Secrets Manager
   # Verify IP whitelisting with Sunfire
   # Check network connectivity to Sunfire's SFTP servers
   ```

3. **No Provider Data**
   ```bash
   # Verify contract ID is correct
   # Check date range filters if specified
   # Ensure providers exist for the given contract
   ```

4. **S3 Upload Issues**
   ```bash
   # Verify AWS credentials and permissions
   # Check S3 bucket exists and is accessible
   # Ensure proper IAM policies for PutObject
   ```

### SQS Integration

The Sunfire export can be triggered via SQS messages:

```json
{
  "job_type": "sunfire_export",
  "job_id": "sunfire_monthly_20240315",
  "parameters": {
    "contract_id": "H8879",
    "date_from": "2024-01-01",
    "date_to": "2024-12-31"
  }
}
```

#### Successful Response
```json
{
  "job_id": "sunfire_monthly_20240315",
  "job_type": "sunfire_export",
  "success": true,
  "start_time": "2024-03-15T09:00:00",
  "end_time": "2024-03-15T09:05:30",
  "provider_records": 150,
  "provider_filename": "Healthy Mississippi Inc_Provider_03152024.txt",
  "contract_id": "H8879",
  "s3_url": "s3://bucket/sunfire/provider/Healthy Mississippi Inc_Provider_03152024.txt",
  "sftp_result": {
    "sftp_uploaded": true,
    "sftp_remote_path": "/prod/providers/Healthy Mississippi Inc_Provider_03152024.txt"
  },
  "processing_time": 330.5
}
```

#### Failed Response
```json
{
  "job_id": "sunfire_monthly_20240315",
  "job_type": "sunfire_export",
  "success": false,
  "start_time": "2024-03-15T09:00:00",
  "end_time": "2024-03-15T09:01:15",
  "errors": [
    "No provider data found for contract H8879"
  ]
}
```

### Logging

The Sunfire export provides comprehensive logging:
- Provider data fetching with pagination details
- Deduplication statistics
- File generation progress
- S3 upload confirmation
- SFTP upload status
- Processing time and performance metrics

Check logs for detailed processing information:
```bash
# View recent Sunfire export logs
tail -f logs/sunfire_export.log

# Search for specific contract exports
grep "contract_id=H8879" logs/sunfire_export.log
```

### Troubleshooting

#### Debug Mode
```bash
# Enable debug logging
export LOG_LEVEL=DEBUG
python -m app.jobs.sunfire_export --contract_id H8879

# Test with minimal dataset
python -m app.jobs.sunfire_export --contract_id H8879 --date_from 2024-01-01 --date_to 2024-01-01
```

#### Validation
```bash
# Validate generated file locally
cat ./sunfire_output/Healthy\ Mississippi\ Inc_Provider_*.txt | head -5

# Count records in file
wc -l ./sunfire_output/Healthy\ Mississippi\ Inc_Provider_*.txt

# Check for duplicates
cat file.txt | sort | uniq -c | sort -nr | head
```

### Performance Metrics

- **Typical Processing Time**: 2-5 minutes for 100-200 providers
- **API Pagination**: Fetches 100 providers per page
- **File Size**: ~15-20 KB per 100 providers
- **Deduplication**: Typically removes 0-5% duplicates

# Medxoom Claims Export Integration

## Overview

The Medxoom claims export system generates and delivers claim files to Medxoom in pipe-delimited format. The system exports both claim header and detail files according to Medxoom specifications.

## File Specifications

### Claim Header File
- **Format**: Pipe-delimited text file (|)
- **Naming Convention**: `MX_Claim_Header_YYYYMMDD_HHMMSS.txt`
- **Content**: One record per claim containing header-level information
- **Key Fields**: 54 fields including claim number, provider details, member information, billing amounts

### Claim Detail File
- **Format**: Pipe-delimited text file (|)
- **Naming Convention**: `MX_Claim_Detail_YYYYMMDD_HHMMSS.txt`
- **Content**: One or more service line records per claim
- **Key Fields**: 50 fields including line number, service dates, procedure codes, diagnosis codes, amounts

## Architecture

The Medxoom export system follows the same pattern as Sunfire export:

```
┌─────────────────────┐
│  Scheduled Job      │
│  medxoom_export.py  │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│  Exporter Service   │
│ medxoom_exporter.py │
└──────────┬──────────┘
           │
           ├──► Fetch Data from Core API
           │
           ▼
┌─────────────────────┐
│  File Generator     │
│medxoom_generator.py │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│  Field Mapper       │
│ medxoom_mapper.py   │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│  Output Files       │
│ Header + Detail     │
└─────────────────────┘
```

## Components

### 1. Configuration Files

#### `medxoom_claim_header_layout.json`
- Defines 54 fields for claim header records
- Specifies field transformations (string, numeric, date, decimal)
- Contains field requirements (R=Required, O=Optional)
- Maps source fields to output fields

#### `medxoom_claim_detail_layout.json`
- Defines 50 fields for claim detail records
- Includes service line information, diagnosis codes, amounts
- Specifies field transformations and requirements

### 2. Mapper (`medxoom_mapper.py`)

**Class**: `MedxoomFieldMapper`

**Features**:
- Supports both 'header' and 'detail' layout types
- Transforms data according to field specifications
- Handles date formatting (YYYY-MM-DD)
- Manages decimal formatting (2 decimal places)
- Validates required fields
- Enforces maximum field lengths

**Key Methods**:
- `map_record_to_file()`: Maps record data to file format
- `create_header_line()`: Generates header row with field names
- `create_record_line()`: Creates pipe-delimited data row
- `validate_mapped_record()`: Validates field requirements

**Transformations**:
- `string_value`: Standard string with max length enforcement
- `numeric_value`: Digits only, no formatting
- `date_value`: YYYY-MM-DD format
- `decimal_value`: Two decimal places, negative values allowed

### 3. Generator (`medxoom_generator.py`)

**Class**: `MedxoomFileGenerator`

**Features**:
- Generates both header and detail files
- Supports local and S3-only modes
- Deduplicates records automatically
- Calculates MD5 file hashes
- Manages temporary files

**Key Methods**:
- `generate_header_file()`: Creates claim header file
- `generate_detail_file()`: Creates claim detail file
- `generate_filename()`: Creates specification-compliant filenames
- `cleanup_temp_file()`: Removes temporary files after upload

**Deduplication**:
- Header: By `claim_number`
- Detail: By `claim_number` + `line_number`

### 4. Exporter Service (`medxoom_exporter.py`)

**Class**: `MedxoomExporter`

**Features**:
- Fetches claim data from Core API with pagination
- Generates header and detail files
- Uploads to S3 and SFTP
- Supports filtering by contract ID and date range
- Environment-aware (local, development, production)

**Key Methods**:
- `export_files()`: Main export orchestration
- `_fetch_claim_header_data()`: Retrieves header records from API
- `_fetch_claim_detail_data()`: Retrieves detail records from API
- `_upload_to_s3()`: Uploads files to S3 bucket
- `_upload_to_sftp()`: Uploads files to vendor SFTP

**API Endpoints** (expected):
- `/medxoom/claims/headers` - Claim header records
- `/medxoom/claims/details` - Claim detail records

### 5. Scheduled Job (`medxoom_export.py`)

**Function**: `run_medxoom_export()`

**Features**:
- Command-line interface with arguments
- Comprehensive logging
- Error handling and reporting
- Result summarization

**Command-Line Arguments**:
```bash
python -m app.jobs.medxoom_export --contract_id <id> --date_from <YYYY-MM-DD> --date_to <YYYY-MM-DD>
```

## Configuration

### Environment Variables

```bash
# Required
COREAPI_BASE_URL=https://api.example.com

# Optional
S3_BUCKET=qhs-xfer
LOCAL_OUTPUT_DIR=./medxoom_output
ENABLE_MEDXOOM_EXPORT=true
API_ENV=production
```

### Constants (`constants.py`)

```python
MEDXOOM_EXPORT_JOB_ID = "medxoom_claims_daily_export"
MEDXOOM_SCHEDULE_HOUR_DEV = 23
MEDXOOM_SCHEDULE_MINUTE_DEV = 0
MEDXOOM_SCHEDULE_HOUR_PROD = 23
MEDXOOM_SCHEDULE_MINUTE_PROD = 0
ENV_ENABLE_MEDXOOM_EXPORT = "ENABLE_MEDXOOM_EXPORT"
```

# Medxoom Eligibility File

## TODO: Developer that wrote this feature failed to update README

## Execution

```bash
uv run python3 -m app.jobs.medxoom_eligibility_job
```