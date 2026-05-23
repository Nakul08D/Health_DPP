"""Constants for Nations Benefit eligibility processing"""

# File generation constants
DEFAULT_CONTRACT_NUMBER = "H8879001"
DEFAULT_PBP_ID = "001"
DEFAULT_PLAN_ID = "MSH8879001"
DEFAULT_PLAN_NAME = "Healthy MS 001"
DEFAULT_GROUP_NUMBER = "HMH8879"
DEFAULT_GROUP_NAME = "Healthy Mississippi Inc"
DEFAULT_LANGUAGE = "English"

# File format constants
FILE_NAME_TEMPLATE = "H729_ELF2_NPP_WLY_{environment}_{date}"
FILE_EXTENSION = ".txt"
DELIMITER = "|"
DATE_FORMAT = "%Y%m%d"
DATE_FORMAT_YYYYMMDD = "YYYYMMDD"

# Field validation constants
PHONE_LENGTH = 10
NPI_LENGTH = 10
STATE_LENGTH = 2
MAX_MIDDLE_INITIAL_LENGTH = 1
MAX_MEMBER_ID_LENGTH = 20
MAX_FIRST_NAME_LENGTH = 50
MAX_LAST_NAME_LENGTH = 50

# Gender values
GENDER_MALE = "M"
GENDER_FEMALE = "F"
VALID_GENDERS = [GENDER_MALE, GENDER_FEMALE, ""]

# Boolean indicators
BOOLEAN_YES = "Y"
BOOLEAN_NO = "N"
VALID_BOOLEAN_VALUES = [BOOLEAN_YES, BOOLEAN_NO, ""]

# SSBCI indicators
SSBCI_TRUE_VALUES = ["Y", "YES", "TRUE", "1"]
FOREIGN_TRUE_VALUES = ["Y", "YES", "TRUE", "1"]

# Environment constants
ENV_PRODUCTION = "PROD"
ENV_TEST = "TEST"
ENV_LOCAL = "local"
ENV_DEVELOPMENT = "development"
ENV_STAGING = "staging"

# API pagination constants
DEFAULT_PAGE_SIZE = 100
DEFAULT_PAGE = 1

# File paths
DEFAULT_OUTPUT_DIR = "app/output/nations_benefit_eligibility"
TEMP_OUTPUT_DIR = "temp/nations_benefit_eligibility"
LOCAL_OUTPUT_DIR_ENV = "LOCAL_OUTPUT_DIR"

# Trailer record constants
TRAILER_RECORD_TYPE = "TRL"
HEADER_TRAILER_COUNT = 2  # Header + Trailer records

# Phone formatting constants
US_COUNTRY_CODE = "1"
PHONE_PADDING_DIGIT = "9"

# Validation error messages
ERROR_REQUIRED_FIELD_MISSING = "Required field '{field_name}' is missing or empty"
ERROR_FIELD_LENGTH_EXCEEDED = "Field '{field_name}' length {actual_length} exceeds maximum {max_length}"
ERROR_TRANSFORMATION_ERROR = "Record {record_number}: Transformation error - {error}"
ERROR_NO_VALID_RECORDS = "No valid records to generate file"

# S3 upload paths
S3_NATIONS_BENEFIT_PREFIX = "nations-benefit/eligibility/"

# Medicare ID generation
MEDICARE_ID_LENGTH = 11
MEDICARE_ID_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
