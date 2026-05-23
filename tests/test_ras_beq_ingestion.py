import pytest
from datetime import date
from unittest.mock import patch

from app.jobs.sftp_ingestion import (
    VendorConfig,
    parse_ras_rxhcc_line,
    parse_beq_line,
    parse_date,
    run_ras_rxhcc_ingestion,
    run_beq_ingestion,
    get_ras_rxhcc_configs,
    get_beq_config,
)
from app.constants import REVELEER_RAS_RXHCC_BASE_PREFIX, REVELEER_BEQ_RESPONSE_BASE_PREFIX

def test_parse_date():
    assert parse_date("20240101") == date(2024, 1, 1)
    assert parse_date("00000000") is None
    assert parse_date("") is None
    assert parse_date("invalid") is None

def test_parse_ras_rxhcc_line_valid():
    # 180 chars
    line = "6" + "MBI12345678" + "LASTNAME    " + "FIRST  " + "I" + "19600101" + "1" + ("1"*24) + "1" + "0" + ("0"*84) + ("1"*7) + (" "*22)
    assert len(line) == 180
    parsed = parse_ras_rxhcc_line(line)
    assert parsed is not None
    assert parsed[0] == "6"
    assert parsed[1] == "MBI12345678"
    assert parsed[5] == date(1960, 1, 1)
    assert parsed[6] == "1"
    # Age groups (indices 7 to 30)
    assert all(parsed[7:31])
    # Originally disabled
    assert parsed[31] is True
    assert parsed[32] is False
    # RXHCC (indices 33 to 116)
    assert not any(parsed[33:117])
    # Non-aged (indices 117 to 123)
    assert all(parsed[117:124])

def test_parse_ras_rxhcc_line_short():
    assert parse_ras_rxhcc_line("too short") is None

def test_parse_beq_line_valid():
    # BEQD + enough chars (1734)
    line = "BEQD    " + "BENE12345678" + (" " * 9) + "19500101" + "2" + (" " * 7) + "Y" + "Y" + \
           "20200101" + "00000000" + "20200101" + "00000000" + "1" + \
           ("20210101" + "20211231") * 10 + \
           (" " * 33) + \
           ("20220101" + "20221231" + "1" + "050") * 2 + \
           "D" * 10 + \
           ("20230101" + "0000001") * 20 + \
           " " * 9 + \
           "SMITH".ljust(40) + "JOHN".ljust(30) + "A" + \
           "01" + "001" + "00000000" + " " * 28 + "Y" + " " * 12 + \
           "ADDR1".ljust(40) + "ADDR2".ljust(40) + "ADDR3".ljust(40) + "ADDR4".ljust(40) + "ADDR5".ljust(40) + "ADDR6".ljust(40) + \
           "CITY".ljust(40) + "ST" + "12345".ljust(15) + "20240101" + \
           " " * 113 + \
           ("20250101" + "20251231") * 10 + \
           ("20260101" + "20261231") * 10 + \
           (" " * 60) + \
           "MBI12345678".ljust(11) + \
           (" " * 8) + \
           ("20270101" + "20271231") * 10
    
    # Pad to 1734 if needed
    if len(line) < 1734:
        line = line.ljust(1734)
    
    parsed = parse_beq_line(line)
    assert parsed is not None
    assert parsed[0] == "BEQD"
    assert parsed[1] == "BENE12345678"
    assert parsed[2] == date(1950, 1, 1)
    assert parsed[3] == "2"
    assert parsed[6] == date(2020, 1, 1) # Part A start
    assert parsed[10] == "1" # Medicaid
    assert parsed[11] == date(2021, 1, 1) # Part D 1 start
    assert parsed[31] == date(2022, 1, 1) # LIS 1 start
    assert parsed[39] == "D" # RDS 1
    assert parsed[49] == date(2023, 1, 1) # Uncovered 1 start
    assert parsed[89] == "SMITH"
    assert parsed[90] == "JOHN"
    assert parsed[92] == "01" # State (index 92)
    assert parsed[93] == "001" # County (index 93)
    assert parsed[95] == "Y" # ESRD (index 95)
    assert parsed[96] == "ADDR1" # Addr (index 96)
    assert parsed[102] == "CITY"
    assert parsed[105] == date(2024, 1, 1) # Addr start (index 105)
    assert parsed[106] == date(2025, 1, 1) # Incarc 1 start (index 106)
    assert parsed[126] == date(2026, 1, 1) # Lawful 1 start (index 126)
    assert parsed[146] == "MBI12345678" # Active MBI (index 146)
    assert parsed[147] == date(2027, 1, 1) # CARA 1 start (index 147)

def test_parse_beq_line_short():
    assert parse_beq_line("BEQD".ljust(1733)) is None


@patch("app.jobs.sftp_ingestion.process_sftp_files_for_vendor")
@patch("app.jobs.sftp_ingestion.get_ras_rxhcc_configs")
def test_run_ras_rxhcc_ingestion_uses_sftp_only_configs(mock_get_configs, mock_process, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    modr = VendorConfig(
        name="reveleer_modr",
        host="sftp.reveleer.com",
        port=22,
        user="qualexa",
        remote_path="/ptdmodr",
        secret_name="reveleer-sftp-cred",
        s3_prefix="reveleer/ras-rxhcc/modr",
    )
    modd = VendorConfig(
        name="reveleer_modd",
        host="sftp.reveleer.com",
        port=22,
        user="qualexa",
        remote_path="/ptdmodd",
        secret_name="reveleer-sftp-cred",
        s3_prefix="reveleer/ras-rxhcc/modd",
    )
    mock_get_configs.return_value = [modr, modd]
    mock_process.return_value = {"statusCode": 200, "body": "Transferred files"}

    result = run_ras_rxhcc_ingestion()

    assert result["statusCode"] == 200
    assert mock_process.call_count == 2
    mock_process.assert_any_call(modr)
    mock_process.assert_any_call(modd)


@patch("app.jobs.sftp_ingestion.process_sftp_files_for_vendor")
@patch("app.jobs.sftp_ingestion.get_beq_config")
def test_run_beq_ingestion_uses_sftp_only_config(mock_get_config, mock_process, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    cfg = VendorConfig(
        name="reveleer_beq_response",
        host="sftp.reveleer.com",
        port=22,
        user="qualexa",
        remote_path="/bqn4",
        secret_name="reveleer-sftp-cred",
        s3_prefix="reveleer/beq-response",
    )
    mock_get_config.return_value = cfg
    mock_process.return_value = {"statusCode": 200, "body": "Transferred files"}

    result = run_beq_ingestion()

    assert result["statusCode"] == 200
    mock_process.assert_called_once_with(cfg)


_VENDOR_CONFIG_FIXTURE = {
    "secret_name": "reveleer-sftp-cred",
    "secret_keys": {"host": "Host", "username": "User"},
    "sftp_settings": {
        "port": 22,
        "RAS_RXHCC_MODR": {
            "remote_directory": "/dev/modr/",
            "remote_directory_prod": "/prod/modr",
        },
        "RAS_RXHCC_MODD": {
            "remote_directory": "/dev/modd/",
            "remote_directory_prod": "/prod/modd",
        },
        "BEQ_RESPONSE": {
            "remote_directory": "/dev/beq/",
            "remote_directory_prod": "/prod/beq",
        },
    },
}
_SECRETS_FIXTURE = {"Host": "sftp.reveleer.com", "User": "qualexa"}


class TestGetRasRxhccConfigs:
    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_prod_path_selected_for_production_env(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", "production")

        configs = get_ras_rxhcc_configs()

        assert len(configs) == 2
        assert configs[0].remote_path == "/prod/modr"
        assert configs[1].remote_path == "/prod/modd"

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_prod_path_selected_for_staging_env(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Staging and other non-dev envs should use remote_directory_prod."""
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", "staging")

        configs = get_ras_rxhcc_configs()

        assert len(configs) == 2
        assert configs[0].remote_path == "/prod/modr"
        assert configs[1].remote_path == "/prod/modd"

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    @pytest.mark.parametrize("env", ["development", "local", "qa"])
    def test_dev_path_selected_for_non_prod_envs(self, mock_get_secret, mock_get_vendor_config, monkeypatch, env):
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", env)

        configs = get_ras_rxhcc_configs()

        assert len(configs) == 2
        assert configs[0].remote_path == "/dev/modr"
        assert configs[1].remote_path == "/dev/modd"

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_trailing_slash_stripped(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", "development")

        configs = get_ras_rxhcc_configs()

        assert not configs[0].remote_path.endswith("/")
        assert not configs[1].remote_path.endswith("/")

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_default_s3_prefix(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", "production")
        monkeypatch.delenv("REVELEER_RAS_RXHCC_MODR_BASE_PREFIX", raising=False)
        monkeypatch.delenv("REVELEER_RAS_RXHCC_MODD_BASE_PREFIX", raising=False)

        configs = get_ras_rxhcc_configs()

        assert configs[0].s3_prefix == f"{REVELEER_RAS_RXHCC_BASE_PREFIX}/modr"
        assert configs[1].s3_prefix == f"{REVELEER_RAS_RXHCC_BASE_PREFIX}/modd"

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_s3_prefix_env_var_override(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", "production")
        monkeypatch.setenv("REVELEER_RAS_RXHCC_MODR_BASE_PREFIX", "custom/modr/prefix")
        monkeypatch.setenv("REVELEER_RAS_RXHCC_MODD_BASE_PREFIX", "custom/modd/prefix")

        configs = get_ras_rxhcc_configs()

        assert configs[0].s3_prefix == "custom/modr/prefix"
        assert configs[1].s3_prefix == "custom/modd/prefix"


class TestGetBeqConfig:
    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_prod_path_selected_for_production_env(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", "production")

        cfg = get_beq_config()

        assert cfg is not None
        assert cfg.remote_path == "/prod/beq"

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_prod_path_selected_for_staging_env(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Staging and other non-dev envs should use remote_directory_prod."""
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", "staging")

        cfg = get_beq_config()

        assert cfg is not None
        assert cfg.remote_path == "/prod/beq"

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    @pytest.mark.parametrize("env", ["development", "local", "qa"])
    def test_dev_path_selected_for_non_prod_envs(self, mock_get_secret, mock_get_vendor_config, monkeypatch, env):
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", env)

        cfg = get_beq_config()

        assert cfg is not None
        assert cfg.remote_path == "/dev/beq"

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_trailing_slash_stripped(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", "development")

        cfg = get_beq_config()

        assert cfg is not None
        assert not cfg.remote_path.endswith("/")

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_default_s3_prefix(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", "production")
        monkeypatch.delenv("REVELEER_BEQ_RESPONSE_BASE_PREFIX", raising=False)

        cfg = get_beq_config()

        assert cfg is not None
        assert cfg.s3_prefix == REVELEER_BEQ_RESPONSE_BASE_PREFIX

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_s3_prefix_env_var_override(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = _VENDOR_CONFIG_FIXTURE
        mock_get_secret.return_value = _SECRETS_FIXTURE
        monkeypatch.setenv("API_ENV", "production")
        monkeypatch.setenv("REVELEER_BEQ_RESPONSE_BASE_PREFIX", "custom/beq/prefix")

        cfg = get_beq_config()

        assert cfg is not None
        assert cfg.s3_prefix == "custom/beq/prefix"
