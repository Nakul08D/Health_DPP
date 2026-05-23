"""
Vendor SFTP configuration for MEA file uploads.
"""

from typing import Dict, Any, Optional

# Vendor SFTP configurations
VENDOR_SFTP_CONFIGS = {
    "reveleer": {
        "secret_name": "reveleer-sftp-cred",
        "secret_keys": {
            "host": "Host",
            "username": "User",
            "private_key": "qualexa_key1",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/VOYAGER_MA/UAT/File_Transfer/To_Dynamic",
            "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/To_Dynamic",
            "EDI": {
                "remote_directory": "/VOYAGER_MA/UAT/File_Transfer/To_Dynamic/EDPS/Test",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/To_Dynamic/EDPS/Production",
            },
            "PROVIDER": {
                "remote_directory": "/VOYAGER_MA/UAT/File_Transfer/To_Dynamic/PROVIDER",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/To_Dynamic/PROVIDER",
            },
            "CMS_820": {
                "remote_directory": "/VOYAGER_MA/UAT/File_Transfer/From_CMS/820 Format Payment Advice Data File [PLAN820D]",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/820 Format Payment Advice Data File [PLAN820D]",
            },
            "ENROLLMENT": {
                "remote_directory": "/VOYAGER_MA/UAT/File_Transfer/From_CMS/Monthly Full Enrollment Data File [FEFD]",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/Monthly Full Enrollment Data File [FEFD]",
            },
            "MCMD": {
                "remote_directory": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/Monthly Medicare Advantage Medicaid Status Data File [MCMD]",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/Monthly Medicare Advantage Medicaid Status Data File [MCMD]",
            },
            "CMS_RA_MODEL_OUTPUT": {
                "remote_directory": "/VOYAGER_MA/UAT/File_Transfer/From_CMS/Part C Risk Adjustment Model Output Data File [HCCMODD]",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/Part C Risk Adjustment Model Output Data File [HCCMODD]",
            },
            "MSPCOBMA": {
                "remote_directory": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/Other Health Coverage Information Data File [MSPCOBMA]",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/Other Health Coverage Information Data File [MSPCOBMA]",
            },
            "EECS_834": {
                "remote_directory": "/VOYAGER_MA/UAT/File_Transfer/From_Dynamic/EECS_834/QUEUE",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_Dynamic/EECS_834/QUEUE",
            },
            "RAS_RXHCC_MODR": {
                "remote_directory": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/RAS RxHCC Model Data Output Report [PTDMODR]",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/RAS RxHCC Model Data Output Report [PTDMODR]",
            },
            "RAS_RXHCC_MODD": {
                "remote_directory": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/RAS RxHCC Model Output Data File [PTDMODD]",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/RAS RxHCC Model Output Data File [PTDMODD]",
            },
            "BEQ_RESPONSE": {
                "remote_directory": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/Batch Eligibility Query (BEQ) Response File [BQN4]",
                "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/Batch Eligibility Query (BEQ) Response File [BQN4]",
            },
        },
    },
    "avesis": {
        "secret_name": "Avesis-sftp-cred",
        "secret_keys": {
            "host": "SFTP_Avesis_Server",
            "username": "SFTP_Avesis_UserName",
            "private_key": "",
            "password": "SFTP_Avesis_Password",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "Test",
            "remote_directory_prod": "inbound",
            "EDI": {"remote_directory": "Test", "remote_directory_prod": "inbound"},
        },
    },
    "scripius": {
        "secret_name": "Scripius-Elig-Cred",
        "secret_keys": {"host": "host", "username": "User", "password": "Password"},
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "EDI": {"remote_directory": "/IN", "remote_directory_prod": "/IN"},
        },
    },
    "papa": {
        "secret_name": "Papas_Sftp_Cred",
        "secret_keys": {
            "host": "Host",
            "username": "Username",
            "private_key": "Private_key",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/sftp-joinpapa/healthy-mississippi/TEST/",
            "remote_directory_prod": "/sftp-joinpapa/healthy-mississippi/",
            "EDI_837": {
                "remote_directory": "/sftp-joinpapa/healthy-mississippi/reporting-encounter/test",
                "remote_directory_prod": "/sftp-joinpapa/healthy-mississippi/reporting-encounter/",
                "remote_directory_archive": "/sftp-joinpapa/healthy-mississippi/reporting-encounter/test/archive",
                "remote_directory_prod_archive": "/sftp-joinpapa/healthy-mississippi/reporting-encounter/archive",
            },
        },
    },
    "capitalrx": {
        "secret_name": "capitalrx-sftp-cred",
        "secret_keys": {
            "host": "host",
            "username": "user",
            "private_key": "",
            "password": "password",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "uploads",
            "remote_directory_prod": "uploads",
        },
    },
    "amps": {
        "secret_name": "advancepricing-cred",
        "secret_keys": {
            "host": "Server",
            "username": "Username",
            "password": "Password",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/test/eligibility/",
            "remote_directory_prod": "/eligibility/",
        },
    },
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
            "remote_directory_prod": ".",
        },
    },
    "cervey": {
        "secret_name": "cervey-sftp-cred",
        "secret_keys": {
            "host": "host",
            "username": "user",
            "private_key": "",
            "password": "password",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/ClaimsSupport/Eligibility",
            "remote_directory_prod": "/ClaimsSupport/Eligibility",
            "ACCUMULATOR": {
                "remote_directory": "/ClaimsSupport/Accumulator",
                "remote_directory_prod": "/ClaimsSupport/Accumulator",
            },
            "PAIDCLAIMS": {
                "remote_directory": "/ClaimsSupport/PaidClaims",
                "remote_directory_prod": "/ClaimsSupport/PaidClaims",
                "s3_prefix": "cervey-rxpaidclaims-dailyjob",
                "delete_remote_after_success": False,
            },
            "RXCLAIMS": {
                "remote_directory": "/Seva Rx/Rx Claims/Test",
                "remote_directory_prod": "/Seva Rx/Rx Claims/Prod",
            },
            "BALDWIN_COUNTY": {
                "remote_directory": "/Eligibility/In",
                "remote_directory_prod": "/Eligibility/In",
                "remote_directory_archive": "/Eligibility/Processed",
                "s3_prefix": "baldwin-county",
            },
        },
    },
    "cas": {
        "secret_name": "qualexa/sftp/cas-benefits/credentials",
        "secret_keys": {
            "host": "HOST",
            "username": "AGENT",
            "private_key": "",
            "password": "PASSWORD",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/Seva Rx/Accumulators/Prod",
            "remote_directory_prod": "/Seva Rx/Accumulators/Prod",
        },
    },
    "cigna": {
        "secret_name": "cigna-sftp-cred",
        "secret_keys": {
            "host": "host",
            "username": "user",
            "private_key": "",
            "password": "password",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/Out/TestClaims",
            "remote_directory_prod": "/In/PaidClaims",
            "EDI": {
                "remote_directory": "/In/Elig/TEST",
                "remote_directory_prod": "/In/Elig",
            },
        },
    },
    "zelis_connecture": {
        "secret_name": "qualexa/sftp/zelis-connecture/config",
        "secret_keys": {
            "host": "host",
            "username": "username",
            "private_key": "",
            "password": "password",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/",
            "remote_directory_prod": "/",
        },
    },
    "nations-benefit": {
        "secret_name": "qualexa/dev/sftp/nations-benefits/config",
        "secret_keys": {"host": "host", "username": "username", "password": "password"},
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "Nations Benefits/Outbound",
            "remote_directory_prod": "Nations Benefits/Outbound",
        },
    },
    "sunfire": {
        "secret_name": "qualexa/sftp/sunfire/config",
        "secret_keys": {
            "host": "hostname",
            "username": "username",
            "private_key": "",
            "password": "password",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "PROVIDER": {"remote_directory_prod": "/Files/Provider"},
        },
    },
    "nomi-idcard": {
        "secret_name": "qualexa/sftp/nomi-card-id/config",
        "secret_keys": {
            "host": "host",
            "username": "username",
            "private_key": "privateKey",
            "password": "",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/eh-ftp-ingest-bucket-prod-us-west-2/testing/qualexa_test/inbound/id_cards",
            "remote_directory_prod": "/eh-ftp-ingest-bucket-prod-us-west-2/qualexa/inbound/id_cards",
            "payments": {
                "remote_directory": "/eh-ftp-ingest-bucket-prod-us-west-2/testing/qualexa_test/inbound/payments",
                "remote_directory_prod": "/eh-ftp-ingest-bucket-prod-us-west-2/qualexa/inbound/payments",
            },
        },
    },
    "medxoom": {
        "secret_name": "qualexa/sftp/medxoom/config",
        "secret_keys": {
            "host": "host",
            "username": "username",
            "private_key": "",
            "password": "password",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/in",
            "remote_directory_prod": "/in",
        },
    },
    "akos-eligibility": {
        "secret_name": "qualexa/sftp/akos-md/config",
        "secret_keys": {
            "host": "host",
            "username": "username",
            "private_key": "",
            "password": "password",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/upload/eligibility_from_qualexa",
            "remote_directory_prod": "/upload/eligibility_from_qualexa",
        },
    },
    "sds-eligibility": {
        "secret_name": "qualexa/ftp/smart-data-solutions/config",
        "secret_keys": {
            "host": "HOST",
            "username": "USERNAME",
            "private_key": "",
            "password": "PASSWORD",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/home/qualexaftp/in",
            "remote_directory_prod": "/home/qualexaftp/in",
        },
    },
    "sds-claim-status": {
        "secret_name": "qualexa/ftp/smart-data-solutions/config",
        "secret_keys": {
            "host": "HOST",
            "username": "USERNAME",
            "private_key": "",
            "password": "PASSWORD",
        },
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/home/qualexaftp/in/CORE/test",
            "remote_directory_prod": "/home/qualexaftp/in/CORE",
        },
    },
    "hri": {
        "secret_name": "qualexa/sftp/hri-dental/config",
        "secret_keys": {"host": "host", "username": "username", "password": "password"},
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "EDI": {"remote_directory": "/", "remote_directory_prod": "/in"},
        },
    },
    "outcomes": {
        "secret_name": "qualexa/sftp/outcomes/config",
        "secret_keys": {"host": "host", "username": "username", "password": "password"},
        "sftp_settings": {
            "port": 22,
            "timeout": 30,
            "remote_directory": "/to_outcomes",
            "remote_directory_prod": "/to_outcomes",
            "RESPONSE": {
                "remote_directory": "/from_outcomes",
                "remote_directory_prod": "/from_outcomes",
            },
        },
    },
}


def get_vendor_sftp_config(vendor_name: str) -> Optional[Dict[str, Any]]:
    """
    Get SFTP configuration for a specific vendor.

    Args:
        vendor_name: Name of the vendor (case-insensitive)

    Returns:
        Vendor SFTP configuration dictionary or None if not found
    """
    return VENDOR_SFTP_CONFIGS.get(vendor_name.lower())


def get_supported_vendors() -> list:
    """
    Get list of supported vendors.

    Returns:
        List of supported vendor names
    """
    return list(VENDOR_SFTP_CONFIGS.keys())
