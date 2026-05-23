# app/jobs/sftp_ingestion.py

import os
import time
import tempfile
import re
import uuid
from datetime import datetime, date
from concurrent.futures import ThreadPoolExecutor, as_completed

import boto3
import paramiko
from paramiko.ssh_exception import SSHException, AuthenticationException, PasswordRequiredException
from boto3.s3.transfer import TransferConfig

from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.utils.s3util import S3Utils
from app.utils.logging_utils import setup_logging
from app.utils.anonymizer import anonymize_member

from dataclasses import dataclass

from app.constants import (
    SECRET_NAME,
    SECRET_KEY_PASSWORD,
    SECRET_KEY_PRIVATE_PEM,
    ENV_S3_BUCKET,
    ENV_SFTP_HOST,
    ENV_SFTP_PORT,
    ENV_SFTP_USER,
    ENV_REMOTE_PATH,
    DEV_API_ENV,
    DEFAULT_SFTP_PORT,
    PEM_FILE_SUFFIX,
    MEMBER_FILENAME,
    API_ENV,
    MULTIPART_THRESHOLD,
    MULTIPART_CHUNKSIZE,
    TRANSFER_MAX_CONCURRENCY,
    TRANSFER_NUM_DOWNLOADS,
    SSH_TIMEOUT_SECONDS,
    SSH_KEEPALIVE_SECONDS,
    MAX_THREAD_WORKERS,
    PEM_BEGIN_PATTERN,
    PEM_END_PATTERN,
    OPENSSH_BEGIN_PATTERN,
    OPENSSH_END_PATTERN,
    ENV_DELETE_REMOTE_AFTER_SUCCESS,
    ENV_VENDORS,
    BASE_PREFIX,
    DATE_FORMAT,
    SSH_BANNER_TIMEOUT_SECS,
    CONNECTURE_BASE_PREFIX,
    ENV_CONNECTURE_SFTP_HOST,
    ENV_CONNECTURE_SFTP_PORT,
    ENV_CONNECTURE_SFTP_USER,
    ENV_CONNECTURE_REMOTE_PATH,
    ENV_CONNECTURE_SECRET_NAME,
    ENV_CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS,
    CAS_BASE_PREFIX,
    CAS_DEFAULT_REMOTE_PATH,
    ENV_CAS_DELETE_REMOTE_AFTER_SUCCESS,
    REVELEER820_BASE_PREFIX,
    REVELEERMCMD_BASE_PREFIX,
    REVELEER_MSPCOBMA_BASE_PREFIX,
    REVELEER_RAS_RXHCC_BASE_PREFIX,
    REVELEER_BEQ_RESPONSE_BASE_PREFIX,
)

# ─── Secrets & Clients ────────────────────────────────────────────────────────────
sm = SecretsManagerUtils()
secrets = sm.get_secret(SECRET_NAME)
SFTP_PASSWORD = secrets.get(SECRET_KEY_PASSWORD)
PEM_CONTENT   = secrets.get(SECRET_KEY_PRIVATE_PEM)

S3_BUCKET     = os.getenv(ENV_S3_BUCKET, "")
s3_utils      = S3Utils(S3_BUCKET)

logger = setup_logging()

# ─── SFTP / Paths ─────────────────────────────────────────────────────────────────
SFTP_HOST       = os.getenv(ENV_SFTP_HOST, "")
SFTP_PORT       = int(os.getenv(ENV_SFTP_PORT, DEFAULT_SFTP_PORT))
SFTP_USER       = os.getenv(ENV_SFTP_USER,"")
REMOTE_PATH_DIR = os.getenv(ENV_REMOTE_PATH,"").rstrip('/')

# ─── TransferConfig ──────────────────────────────────────────────────────────────
transfer_config = TransferConfig(
    multipart_threshold    = MULTIPART_THRESHOLD,
    multipart_chunksize    = MULTIPART_CHUNKSIZE,
    max_concurrency        = TRANSFER_MAX_CONCURRENCY,
    num_download_attempts  = TRANSFER_NUM_DOWNLOADS
)


def run_ingestion():
    """
    Execute the legacy SFTP ingestion process.

    Returns:
        dict: Response with statusCode and body containing results or error message.
    """
    return process_sftp_files_parallel()

def process_sftp_files_parallel():
    """
    Process SFTP files in parallel using the legacy VBA configuration.

    Lists files from the configured SFTP server, filters out existing files,
    and transfers them to S3 using concurrent processing.

    Returns:
        dict: Response containing statusCode (200/500) and body with transfer results.
    """
    start_time = time.time()

    try:
        entries = _list_sftp_entries()
    except Exception as e:
        return _make_error_response(e, start_time)

    if not entries:
        return _no_files_response(start_time)

    # Optionally filter out files that already exist in S3 (best-effort)
    try:
        entries = _filter_new_entries(entries)
    except Exception:
        # Never fail the run due to filtering; proceed with original list
        pass

    if not entries:
        return _no_files_response(start_time)

    successes, failures = _process_entries(entries)
    return _format_results(successes, failures, start_time)


def _list_sftp_entries():
    """
    List all files in the remote SFTP directory.

    Returns:
        list[str]: List of filenames in the remote directory.

    Raises:
        Exception: If SFTP connection or listing fails.
    """
    ssh = get_sftp_client()
    sftp = None
    try:
        sftp = ssh.open_sftp()
        return sftp.listdir(REMOTE_PATH_DIR)
    finally:
        if sftp:
            sftp.close()
        ssh.close()


def _no_files_response(start_time):
    """
    Generate a response for when no files are found to transfer.

    Args:
        start_time (float): Process start time for elapsed calculation.

    Returns:
        dict: Success response with no files message.
    """
    elapsed = time.time() - start_time
    msg = f"No files to transfer. Time taken: {elapsed:.2f}s"
    logger.info(msg)
    return {"statusCode": 200, "body": msg}


def _make_error_response(exc, start_time):
    """
    Generate an error response with exception details and timing.

    Args:
        exc (Exception): The exception that occurred.
        start_time (float): Process start time for elapsed calculation.

    Returns:
        dict: Error response with statusCode 500 and error details.
    """
    elapsed = time.time() - start_time
    logger.exception(f"Setup failed after {elapsed:.2f}s")
    return {
        "statusCode": 500,
        "body": f"Setup failed: {exc} (Time: {elapsed:.2f}s)"
    }


def _process_entries(entries):
    """
    Process file entries using concurrent transfers.

    Args:
        entries (list[str]): List of filenames to transfer.

    Returns:
        tuple[list, list]: (successes, failures) where failures contain (entry, error_msg) tuples.
    """
    max_workers = min(MAX_THREAD_WORKERS, len(entries))
    successes, failures = [], []

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(transfer_file, e): e for e in entries}
        for fut in as_completed(futures):
            entry = futures[fut]
            try:
                entry, ok, msg = _normalize_transfer_result(fut.result())
            except Exception as e:
                ok, msg = False, str(e)

            if ok:
                successes.append(entry)
            else:
                failures.append((entry, msg))

    return successes, failures


def _normalize_transfer_result(ret):
    """
    Normalize transfer_file return values to consistent 3-tuple format.

    transfer_file may return:
      - (entry, result_dict) on success
      - (entry, False, error_msg) on failure

    Args:
        ret: Return value from transfer_file function.

    Returns:
        tuple[str, bool, str|None]: (entry, success_flag, error_message)
    """
    if len(ret) == 2:
        entry, _ = ret
        return entry, True, None
    entry, ok, msg = ret
    return entry, ok, msg


def _format_results(successes, failures, start_time):
    """
    Format final results into response dictionary.

    Args:
        successes (list): List of successfully transferred entries.
        failures (list): List of (entry, error_msg) tuples for failed transfers.
        start_time (float): Process start time for elapsed calculation.

    Returns:
        dict: Response with statusCode and formatted results.
    """
    elapsed = time.time() - start_time
    logger.info(f"Total execution time: {elapsed:.2f}s")

    if failures:
        body = {
            "transferred": successes,
            "failed":      failures,
            "time_taken":  elapsed
        }
        logger.error(body)
        return {
            "statusCode": 500,
            "body": str(body),
            "transferred_files": successes,
            "failed_files": failures,
            "time_taken": elapsed,
        }

    msg = f"Transferred all {len(successes)} files in {elapsed:.2f}s."
    logger.info(msg)
    return {
        "statusCode": 200,
        "body": msg,
        "transferred_files": successes,
        "failed_files": [],
        "time_taken": elapsed,
    }


# --- Helpers to reduce cognitive complexity in SSH client creation ---

def _secret_map_or_raise(secret_name: str | None):
    sm_local = SecretsManagerUtils()
    secrets_local = sm_local.get_secret(secret_name or SECRET_NAME)
    if isinstance(secrets_local, dict) and secrets_local.get("error"):
        raise RuntimeError(
            f"Failed to fetch secret {secret_name or SECRET_NAME}: {secrets_local['error']}"
        )
    return secrets_local


def _first_match(d: dict, keys: list[str]):
    for k in keys:
        if k in d and d[k]:
            return d[k]
    return None


def _resolve_credentials_from_secret(secrets_local: dict):
    pem_content = _first_match(
        secrets_local,
        [
            SECRET_KEY_PRIVATE_PEM,  # "private_key"
            "PRIVATE_KEY",
            "ssh_private_key",
            "pem",
            "key",
            "rsa_private_key",
            "qualexa_key1",      # Key name mentioned in AWS Secret manager for Reveleer
        ],
    )
    password = _first_match(
        secrets_local,
        [
            SECRET_KEY_PASSWORD,  # "password"
            "PASSWORD",
            "SFTP_PASSWORD",
            "passphrase",
            "PASSPHRASE",
        ],
    )
    # Fallback to legacy globals if not present in secret
    if not pem_content and 'PEM_CONTENT' in globals() and PEM_CONTENT:
        pem_content = PEM_CONTENT
    if (password is None or password == "") and 'SFTP_PASSWORD' in globals() and SFTP_PASSWORD:
        password = SFTP_PASSWORD
    return pem_content, password


def _try_key_auth(ssh, host: str, port: int, user: str, pem_content: str, password: str | None, name_for_logs: str) -> bool:
    try:
        pem_clean = normalize_pem(pem_content)
        fd, pem_path = tempfile.mkstemp(suffix=PEM_FILE_SUFFIX)
        try:
            with os.fdopen(fd, 'w') as f:
                f.write(pem_clean)
                f.flush()

            # Try to load key with automatic type detection
            # Paramiko will auto-detect RSA, ECDSA, Ed25519, and OpenSSH formats
            pkey = None
            key_types = [
                paramiko.RSAKey,
                paramiko.Ed25519Key,
                paramiko.ECDSAKey,
            ]

            for key_class in key_types:
                try:
                    pkey = key_class.from_private_key_file(pem_path, password=password)
                    logger.info(f"Successfully loaded {key_class.__name__} for {name_for_logs}")
                    break
                except (SSHException, ValueError):
                    continue

            if pkey is None:
                raise ValueError("Could not load private key with any supported key type")

        finally:
            try:
                os.remove(pem_path)
            except OSError:
                pass
    except (SSHException, ValueError) as e:
        logger.warning("Failed to load private key for %s: %s", name_for_logs, e)
        return False

    for attempt in (1, 2):
        try:
            ssh.connect(
                hostname=host,
                port=port,
                username=user,
                pkey=pkey,
                look_for_keys=False,
                allow_agent=False,
                timeout=SSH_TIMEOUT_SECONDS,
                banner_timeout=SSH_BANNER_TIMEOUT_SECS,
            )
            return True
        except SSHException as e:
            logger.warning(
                "Key auth failed for %s on attempt %d: %s", name_for_logs, attempt, e
            )
            if attempt == 2:
                return False
    return False


def _try_password_auth(ssh, host: str, port: int, user: str, password: str, name_for_logs: str) -> bool:
    for attempt in (1, 2):
        try:
            ssh.connect(
                hostname=host,
                port=port,
                username=user,
                password=password,
                look_for_keys=False,
                allow_agent=False,
                timeout=SSH_TIMEOUT_SECONDS,
                banner_timeout=SSH_BANNER_TIMEOUT_SECS,
            )
            return True
        except TypeError:
            # Fallback for stub clients that don't accept 'password' kwarg
            ssh.connect(
                hostname=host,
                port=port,
                username=user,
                pkey=None,
                look_for_keys=False,
                allow_agent=False,
                timeout=SSH_TIMEOUT_SECONDS,
                banner_timeout=SSH_BANNER_TIMEOUT_SECS,
            )
            return True
        except SSHException as e:
            logger.warning(
                "Password auth failed for %s on attempt %d: %s", name_for_logs, attempt, e
            )
            if attempt == 2:
                return False
    return False

def _build_ssh_client_from_secret(host: str, port: int, user: str, secret_name: str | None, name_for_logs: str = "sftp"):
    """
    Create and return a connected paramiko.SSHClient using AWS Secrets Manager credentials.

    Tries private key authentication first (if a key is present) and falls back to
    password authentication. Both paths retry once on transient SSH/Authentication
    errors. Raises AuthenticationException if neither method succeeds.
    """
    secrets_local = _secret_map_or_raise(secret_name)
    pem_content, password = _resolve_credentials_from_secret(secrets_local)

    has_key = bool(pem_content)
    has_pwd = password is not None and password != ""

    if not has_key and not has_pwd:
        raise ValueError(
            f"Secret {secret_name or SECRET_NAME} does not contain 'private_key' or 'password'"
        )

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    connected = False
    if has_key:
        connected = _try_key_auth(ssh, host, port, user, pem_content, password, name_for_logs)
        if not connected and has_pwd:
            connected = _try_password_auth(ssh, host, port, user, password, name_for_logs)
    else:
        connected = _try_password_auth(ssh, host, port, user, password, name_for_logs)

    if not connected:
        raise AuthenticationException(
            f"Authentication failed for {name_for_logs}; no working method"
        )

    ssh.get_transport().set_keepalive(SSH_KEEPALIVE_SECONDS)
    return ssh

def get_sftp_client():
    """
    Create an SSH client using legacy secret-based authentication.

    Returns:
        paramiko.SSHClient: Connected SSH client for legacy VBA configuration.
    """
    return _build_ssh_client_from_secret(SFTP_HOST, SFTP_PORT, SFTP_USER, SECRET_NAME, "legacy")


def _handle_legacy_remote_file_deletion(sftp, remote_path: str, delete_after_success: bool):
    """
    Handle deletion of remote file after successful upload for legacy SFTP.

    Args:
        sftp: SFTP client connection.
        remote_path (str): Path to remote file.
        delete_after_success (bool): Whether upload was successful.
    """
    if not delete_after_success:
        logger.debug(f"ℹ️ Skipping deletion (upload not successful): {remote_path}")
        return

    should_delete = should_delete_remote()
    if should_delete:
        try:
            sftp.remove(remote_path)
            logger.info(f"✅ Deleted remote file: {remote_path}")
        except Exception as e:
            logger.warning(f"⚠️ Failed to delete remote file {remote_path}: {e}")
    else:
        logger.debug(f"ℹ️ Skipping deletion of remote file (DELETE_REMOTE_AFTER_SUCCESS=false): {remote_path}")


def _handle_legacy_file_access_error(e: Exception, entry: str):
    """
    Handle and log file access errors for legacy SFTP, raising appropriate exceptions.

    Args:
        e (Exception): The caught exception.
        entry (str): Filename that caused the error.

    Raises:
        IOError: If entry is a directory or other file access error.
    """
    error_msg = str(e)
    if "is a directory" in error_msg.lower() or not error_msg:
        logger.warning(f"Skipping '{entry}' - appears to be a directory, not a file")
        raise IOError(f"'{entry}' is a directory, not a file")
    logger.error(f"Failed to open or read '{entry}': {error_msg}")
    raise


def _do_transfer(entry: str, s3_key: str, is_dev_member: bool):
    """
    Perform one SFTP→S3 transfer without retry logic.

    Downloads file from SFTP, optionally anonymizes member data in dev environment,
    uploads to S3, and deletes remote file on success if configured.

    Args:
        entry (str): Filename to transfer.
        s3_key (str): S3 destination key.
        is_dev_member (bool): Whether to apply member data anonymization.

    Returns:
        dict: Upload result from S3Utils.

    Raises:
        Exception: If transfer fails at any step.
    """
    ssh = get_sftp_client()
    sftp = ssh.open_sftp()
    remote_path = f"{REMOTE_PATH_DIR}/{entry}"
    delete_after_success = False

    try:
        remote_f = sftp.open(remote_path, 'rb')
        try:
            fileobj = _prepare_file_for_upload(remote_f, is_dev_member)
            if fileobj is None:
                return {"message": "Skipped empty anonymized"}

            result = s3_utils.upload_fileobj(
                key=s3_key,
                fileobj=fileobj,
                config=transfer_config
            )
            # Treat as success if no explicit error key
            if isinstance(result, dict) and not result.get("error"):
                delete_after_success = True
            return result
        finally:
            try:
                remote_f.close()
            finally:
                _handle_legacy_remote_file_deletion(sftp, remote_path, delete_after_success)
    except (OSError, IOError) as e:
        _handle_legacy_file_access_error(e, entry)
    finally:
        sftp.close()
        ssh.close()


def transfer_file(entry: str):
    """
    Transfer a single file from SFTP to S3 with retry logic for SSH failures.

    Args:
        entry (str): Filename to transfer.

    Returns:
        tuple: (entry, result_dict) on success, or (entry, False, error_msg) on failure.
    """
    today = datetime.now().strftime(DATE_FORMAT)
    s3_key = f"{BASE_PREFIX}/{today}/{entry}"

    # Anonymization only applies to DEV environment, not QA or PROD
    env_val = DEV_API_ENV.lower()
    is_dev_member = (
        entry.lower() == MEMBER_FILENAME and
        env_val == os.getenv(API_ENV, "").lower()
    )

    for attempt in (1, 2):
        try:
            result = _do_transfer(entry, s3_key, is_dev_member)
            return entry, result

        except SSHException as e:
            logger.warning("SSH banner error on attempt %d for %s: %s", attempt, entry, e)
            if attempt == 2:
                return entry, False, str(e)
            time.sleep(2)

        except Exception as e:
            logger.exception("Unexpected error transferring %s on attempt %d", entry, attempt)
            return entry, False, str(e)


    return entry, False, "Transfer logic exhausted"


def normalize_pem(raw: str) -> str:
    """
    Normalize a space-wrapped or single-line PEM into proper multi-line format.

    Handles PEM keys that may be stored as single lines or with irregular spacing
    and reformats them into standard 64-character line format.

    Supports both RSA PEM format and OpenSSH format keys.

    Args:
        raw (str): Raw PEM string that may be malformed.

    Returns:
        str: Properly formatted PEM string with correct line breaks.
    """
    # Strip quotes/spaces
    s = raw.strip().strip('"')

    # Detect key format (OpenSSH vs RSA PEM)
    is_openssh = OPENSSH_BEGIN_PATTERN in s or "OPENSSH PRIVATE KEY" in s

    if is_openssh:
        begin_pattern = OPENSSH_BEGIN_PATTERN
        end_pattern = OPENSSH_END_PATTERN
    else:
        begin_pattern = PEM_BEGIN_PATTERN
        end_pattern = PEM_END_PATTERN

    # Remove markers
    body = re.sub(begin_pattern, "", s)
    body = re.sub(end_pattern, "", body)

    # Split on whitespace
    parts = re.split(r"\s+", body.strip())

    # Extract metadata lines (only for RSA PEM, not OpenSSH)
    metadata, idx = [], 0
    if not is_openssh and parts and parts[0].startswith("Proc-Type:"):
        metadata.append(" ".join(parts[0:2])); idx = 2
        if len(parts) > 3 and parts[2].startswith("DEK-Info:"):
            metadata.append(" ".join(parts[2:4])); idx = 4

    # Reflow base64 into 64-char lines
    b64str = "".join(parts[idx:])
    lines = [b64str[i:i+64] for i in range(0, len(b64str), 64)]

    # Reconstruct PEM
    out = [begin_pattern]
    if metadata:
        out.extend(metadata)
        out.append("")  # blank line after metadata
    out.extend(lines)
    out.append(end_pattern)

    return "\n".join(out) + "\n"


def env_bool(name: str, default: bool) -> bool:
    """
    Parse environment variable as boolean value.

    Args:
        name (str): Environment variable name.
        default (bool): Default value if variable is not set.

    Returns:
        bool: True for values like "1", "true", "yes", "y", "on" (case-insensitive).
    """
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "y", "on")


def should_delete_remote() -> bool:
    """
    Check global toggle for deleting remote files after successful upload.

    Returns:
        bool: True if remote files should be deleted after successful S3 upload.
    """
    return env_bool(ENV_DELETE_REMOTE_AFTER_SUCCESS, False)


def should_delete_remote_for_vendor(cfg) -> bool:
    """
    Check vendor-specific toggle for deleting remote files.

    Priority order:
    1. VendorConfig.delete_remote_after_success (if explicitly set in config)
    2. Environment variable {VENDOR_NAME}_DELETE_REMOTE_AFTER_SUCCESS
    3. Global DELETE_REMOTE_AFTER_SUCCESS environment variable

    Default behavior: DO NOT DELETE files (returns False)

    Args:
        cfg (VendorConfig): Vendor configuration object.

    Returns:
        bool: True if remote files should be deleted for this vendor.
    """
    # Priority 1: Check if explicitly set in VendorConfig
    if cfg.delete_remote_after_success is not None:
        return cfg.delete_remote_after_success

    # Priority 2: Check vendor-specific environment variable
    key = f"{cfg.name.upper()}_DELETE_REMOTE_AFTER_SUCCESS"
    val = os.getenv(key)
    if val is not None:
        return env_bool(key, False)

    # Priority 3: Fall back to global toggle (defaults to False)
    return should_delete_remote()



def _filter_new_entries(entries):
    """
    Filter entries to only include files not already present in S3.

    Best-effort filtering that falls back to including all entries on any error
    to avoid incorrectly skipping files.

    Args:
        entries (list[str]): List of filenames to check.

    Returns:
        list[str]: Filtered list of filenames not present in S3.
    """
    filtered = []
    today = datetime.now().strftime(DATE_FORMAT)
    for e in entries:
        try:
            s3_key = f"{today}/{e}"
            if hasattr(s3_utils, "object_exists") and s3_utils.bucket_name:
                if not s3_utils.object_exists(s3_key):
                    filtered.append(e)
            else:
                # If S3 is not configured, don't filter
                filtered.append(e)
        except Exception:
            # On any error, include the entry so we don't skip incorrectly
            filtered.append(e)
    return filtered

# ─── Multi‑vendor support ──────────────────────────────────────────────────────────
@dataclass
class VendorConfig:
    name: str
    host: str
    port: int
    user: str
    remote_path: str
    secret_name: str | None = None
    s3_prefix: str | None = None
    delete_remote_after_success: bool | None = None


def get_vendor_configs() -> dict[str, VendorConfig]:
    """
    Build vendor configurations from environment variables.

    Supports both generic discovery (VENDORS env var) and backward compatibility
    for Connecture-specific environment variables.

    Returns:
        dict[str, VendorConfig]: Dictionary mapping vendor names to their configurations.
    """
    vendors = {}

    # Generic discovery
    names = [v.strip().lower() for v in os.getenv(ENV_VENDORS, "").split(",") if v.strip()]
    for name in names:
        P = name.upper()
        host = os.getenv(f"{P}_SFTP_HOST")
        user = os.getenv(f"{P}_SFTP_USER")
        rpath = os.getenv(f"{P}_REMOTE_PATH")
        port = int(os.getenv(f"{P}_SFTP_PORT", "22"))
        sec  = os.getenv(f"{P}_SECRET_NAME") or SECRET_NAME

        # Use vendor-specific base prefix if available, fallback to generic
        vendor_prefix = os.getenv(f"{P}_BASE_PREFIX")

        if host and user and rpath:
            vendors[name] = VendorConfig(
                name=name,
                host=host,
                port=port,
                user=user,
                remote_path=rpath.rstrip('/'),
                secret_name=sec,
                s3_prefix=vendor_prefix,
            )


    return vendors


def get_sftp_client_for_vendor(cfg: VendorConfig):
    """
    Create an SSH client for a specific vendor configuration.

    Args:
        cfg (VendorConfig): Vendor configuration containing connection details.

    Returns:
        paramiko.SSHClient: Connected SSH client for the vendor.
    """
    return _build_ssh_client_from_secret(cfg.host, cfg.port, cfg.user, cfg.secret_name, cfg.name)


def _filter_new_entries_for_vendor(entries, vendor_prefix: str):
    """
    Filter entries for vendor-specific S3 prefix to avoid re-uploading existing files.
    """
    filtered = []
    today = datetime.now().strftime(DATE_FORMAT)
    for e in entries:
        try:
            s3_key = f"{vendor_prefix}/{today}/{e}"  # Include date in path
            if hasattr(s3_utils, "object_exists") and s3_utils.bucket_name:
                if not s3_utils.object_exists(s3_key):
                    filtered.append(e)
            else:
                filtered.append(e)
        except Exception:
            filtered.append(e)
    return filtered



def _prepare_file_for_upload(remote_f, is_dev_member: bool):
    """
    Prepare file object for upload, applying anonymization if needed.

    Args:
        remote_f: Remote file object from SFTP.
        is_dev_member (bool): Whether to apply member data anonymization.

    Returns:
        File object ready for upload, or None if anonymization resulted in empty file.
    """
    if is_dev_member:
        fileobj = anonymize_member.anonymize(remote_f)
        if not fileobj:
            return None
        return fileobj
    return remote_f


def _handle_remote_file_deletion(sftp, remote_path: str, cfg: VendorConfig, delete_after_success: bool):
    """
    Handle deletion of remote file after successful upload.

    Args:
        sftp: SFTP client connection.
        remote_path (str): Path to remote file.
        cfg (VendorConfig): Vendor configuration.
        delete_after_success (bool): Whether upload was successful.
    """
    if not delete_after_success:
        logger.debug(f"[{cfg.name}] ℹ️ Skipping deletion (upload not successful): {remote_path}")
        return

    should_delete = should_delete_remote_for_vendor(cfg)
    if should_delete:
        try:
            sftp.remove(remote_path)
            logger.info(f"[{cfg.name}] ✅ Deleted remote file: {remote_path}")
        except Exception as e:
            logger.warning(f"[{cfg.name}] ⚠️ Failed to delete remote file {remote_path}: {e}")
    else:
        logger.debug(f"[{cfg.name}] ℹ️ Skipping deletion of remote file (delete_remote_after_success=false): {remote_path}")


def _handle_file_access_error(e: Exception, entry: str, cfg: VendorConfig):
    """
    Handle and log file access errors, raising appropriate exceptions.

    Args:
        e (Exception): The caught exception.
        entry (str): Filename that caused the error.
        cfg (VendorConfig): Vendor configuration.

    Raises:
        IOError: If entry is a directory or other file access error.
    """
    error_msg = str(e)
    if "is a directory" in error_msg.lower() or not error_msg:
        logger.warning(f"[{cfg.name}] Skipping '{entry}' - appears to be a directory, not a file")
        raise IOError(f"'{entry}' is a directory, not a file")
    logger.error(f"[{cfg.name}] Failed to open or read '{entry}': {error_msg}")
    raise


def _do_transfer_for_vendor(entry: str, cfg: VendorConfig, s3_key: str, is_dev_member: bool):
    """
    Perform one SFTP→S3 transfer for a specific vendor without retry logic.
    Returns the S3 upload result dict.
    """
    ssh = get_sftp_client_for_vendor(cfg)
    sftp = ssh.open_sftp()
    remote_path = f"{cfg.remote_path}/{entry}"
    delete_after_success = False

    try:
        remote_f = sftp.open(remote_path, 'rb')
        try:
            fileobj = _prepare_file_for_upload(remote_f, is_dev_member)
            if fileobj is None:
                return {"message": "Skipped empty anonymized"}

            result = s3_utils.upload_fileobj(
                key=s3_key,
                fileobj=fileobj,
                config=transfer_config,
            )
            if isinstance(result, dict) and not result.get("error"):
                delete_after_success = True
            return result
        finally:
            try:
                remote_f.close()
            finally:
                _handle_remote_file_deletion(sftp, remote_path, cfg, delete_after_success)
    except (OSError, IOError) as e:
        _handle_file_access_error(e, entry, cfg)
    finally:
        sftp.close()
        ssh.close()


def transfer_file_for_vendor(entry: str, cfg: VendorConfig):
    """
    Transfer a single file for a specific vendor with retry logic.

    Args:
        entry (str): Filename to transfer.
        cfg (VendorConfig): Vendor configuration.

    Returns:
        tuple: (entry, result_dict) on success, or (entry, False, error_msg) on failure.
    """
    today = datetime.now().strftime(DATE_FORMAT)
    vendor_prefix = cfg.s3_prefix
    s3_key = f"{vendor_prefix}/{today}/{entry}"  # Structure: vendor_prefix/YYYY-MM-DD/filename

    # Anonymization only applies to DEV environment, not QA or PROD
    env_val = DEV_API_ENV.lower()
    is_dev_member = (
        entry.lower() == MEMBER_FILENAME and
        env_val == os.getenv(API_ENV, "").lower()
    )

    for attempt in (1, 2):
        try:
            result = _do_transfer_for_vendor(entry, cfg, s3_key, is_dev_member)
            return entry, result
        except SSHException as e:
            logger.warning("[%s] SSH banner error on attempt %d for %s: %s", cfg.name, attempt, entry, e)
            if attempt == 2:
                return entry, False, str(e)
            time.sleep(2)
        except Exception as e:
            logger.exception("[%s] Unexpected error transferring %s on attempt %d", cfg.name, entry, attempt)
            return entry, False, str(e)

    return entry, False, "Transfer logic exhausted"


def process_sftp_files_for_vendor(cfg: VendorConfig):
    """
    Process all SFTP files for a specific vendor configuration.

    Lists files, filters existing ones, and transfers remaining files in parallel.

    Args:
        cfg (VendorConfig): Vendor configuration.

    Returns:
        dict: Response with statusCode and transfer results.
    """
    start_time = time.time()

    try:
        entries = _list_entries_for_vendor(cfg)
    except Exception as e:
        return _make_error_response(e, start_time)

    if not entries:
        logger.info(f"[{cfg.name.upper()}] No files found in remote directory: {cfg.remote_path}")
        return _no_files_response(start_time)

    logger.info(f"[{cfg.name.upper()}] Found {len(entries)} file(s) in remote directory")

    vendor_prefix = cfg.s3_prefix
    try:
        original_count = len(entries)
        entries = _filter_new_entries_for_vendor(entries, vendor_prefix)
        filtered_count = original_count - len(entries)
        if filtered_count > 0:
            logger.info(f"[{cfg.name.upper()}] Filtered out {filtered_count} file(s) already in S3")
    except Exception:
        pass

    if not entries:
        logger.info(f"[{cfg.name.upper()}] No new files to transfer (all files already processed)")
        return _no_files_response(start_time)

    successes, failures = _process_vendor_entries_in_parallel(entries, cfg)
    return _format_results(successes, failures, start_time)


def _list_entries_for_vendor(cfg: VendorConfig) -> list[str]:
    """List remote directory entries for a vendor and ensure connections are closed."""
    ssh = get_sftp_client_for_vendor(cfg)
    sftp = None
    try:
        sftp = ssh.open_sftp()
        return sftp.listdir(cfg.remote_path)
    finally:
        if sftp:
            sftp.close()
        ssh.close()


def _process_vendor_entries_in_parallel(
    entries: list[str],
    cfg: VendorConfig,
) -> tuple[list[str], list[tuple[str, str]]]:
    """Transfer vendor files in parallel and return success/failure collections."""
    max_workers = min(MAX_THREAD_WORKERS, len(entries))
    successes: list[str] = []
    failures: list[tuple[str, str]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(transfer_file_for_vendor, entry, cfg): entry for entry in entries}
        for fut in as_completed(futures):
            entry = futures[fut]
            try:
                entry, ok, msg = _normalize_transfer_result(fut.result())
            except Exception as e:
                ok, msg = False, str(e)

            if ok:
                successes.append(entry)
            else:
                failures.append((entry, msg))
    return successes, failures


def run_ingestion_for_vendor(vendor_name: str):
    """
    Run SFTP ingestion for a specific vendor by name.

    Args:
        vendor_name (str): Name of the vendor to process.

    Returns:
        dict: Response with statusCode and results, or error if vendor not found.
    """
    vendors = get_vendor_configs()
    cfg = vendors.get(vendor_name)
    if not cfg:
        return {"statusCode": 400, "body": f"Unknown vendor: {vendor_name}"}
    return process_sftp_files_for_vendor(cfg)


def run_connecture_hourly_ingestion():
    """
    Run CONNECTURE SFTP ingestion job scheduled to run every hour.

    This function specifically handles CONNECTURE vendor SFTP file ingestion
    with proper logging, error handling, and follows current code standards.

    Returns:
        dict: Response with statusCode and body containing results or error message.
    """
    start_time = time.time()

    try:
        logger.info("[CONNECTURE] Starting CONNECTURE hourly SFTP ingestion job")

        # Get CONNECTURE configuration
        connecture_config = _get_connecture_config()
        if not connecture_config:
            error_msg = "CONNECTURE configuration not found or incomplete"
            logger.error(f"[CONNECTURE] {error_msg}")
            return {
                "statusCode": 500,
                "body": f"Configuration error: {error_msg}"
            }

        logger.info(f"[CONNECTURE] CONNECTURE config loaded - Host: {connecture_config.host}, User: {connecture_config.user}")

        # Process SFTP files for CONNECTURE
        result = process_sftp_files_for_vendor(connecture_config)

        elapsed = time.time() - start_time

        if result.get("statusCode") == 200:
            logger.info(f"[CONNECTURE] CONNECTURE hourly ingestion completed successfully in {elapsed:.2f}s")
        else:
            logger.error(f"[CONNECTURE] CONNECTURE hourly ingestion failed after {elapsed:.2f}s: {result.get('body', 'Unknown error')}")

        return result

    except Exception as e:
        elapsed = time.time() - start_time
        logger.exception(f"[CONNECTURE] CONNECTURE hourly ingestion failed with unexpected error after {elapsed:.2f}s")
        return {
            "statusCode": 500,
            "body": f"Unexpected error in CONNECTURE hourly ingestion: {str(e)} (Time: {elapsed:.2f}s)"
        }


def _get_connecture_config():
    """
    Get CONNECTURE vendor configuration from environment variables.

    Returns:
        VendorConfig: CONNECTURE configuration object, or None if incomplete.
    """
    try:
        host = os.getenv(ENV_CONNECTURE_SFTP_HOST)
        port = int(os.getenv(ENV_CONNECTURE_SFTP_PORT, "22"))
        user = os.getenv(ENV_CONNECTURE_SFTP_USER)
        remote_path = os.getenv(ENV_CONNECTURE_REMOTE_PATH)
        secret_name = os.getenv(ENV_CONNECTURE_SECRET_NAME) or SECRET_NAME

        if not all([host, user, remote_path]):
            logger.warning(
                f"[CONNECTURE] Incomplete CONNECTURE configuration: "
                f"host={bool(host)}, user={bool(user)}, remote_path={bool(remote_path)}"
            )
            return None

        return VendorConfig(
            name="connecture",
            host=host,
            port=port,
            user=user,
            remote_path=remote_path.rstrip('/'),
            secret_name=secret_name,
            s3_prefix=CONNECTURE_BASE_PREFIX
        )

    except (ValueError, TypeError) as e:
        logger.error(f"[CONNECTURE] Error parsing CONNECTURE configuration: {e}")
        return None




def run_cas_daily_ingestion():
    """
    Run CAS SFTP ingestion job scheduled to run daily between 9:00-10:00 AM.

    Returns:
        dict: Response with statusCode and body containing results or error message.
    """
    start_time = time.time()

    try:
        logger.info("[CAS] Starting CAS daily SFTP ingestion job")

        cas_config = _get_cas_config()
        if not cas_config:
            error_msg = "CAS configuration not found or incomplete"
            logger.error(f"[CAS] {error_msg}")
            return {
                "statusCode": 500,
                "body": f"Configuration error: {error_msg}"
            }

        logger.info(f"[CAS] CAS config loaded - Host: {cas_config.host}, User: {cas_config.user}")

        result = process_sftp_files_for_vendor(cas_config)
        elapsed = time.time() - start_time

        if result.get("statusCode") == 200:
            logger.info(f"[CAS] CAS daily ingestion completed successfully in {elapsed:.2f}s")
        else:
            logger.error(f"[CAS] CAS daily ingestion failed after {elapsed:.2f}s: {result.get('body', 'Unknown error')}")

        return result

    except Exception as e:
        elapsed = time.time() - start_time
        logger.exception(f"[CAS] CAS daily ingestion failed with unexpected error after {elapsed:.2f}s")
        return {
            "statusCode": 500,
            "body": f"Unexpected error in CAS daily ingestion: {str(e)} (Time: {elapsed:.2f}s)"
        }


def _get_cas_config():
    """
    Get CAS vendor configuration from vendor_sftp_config.

    Returns:
        VendorConfig: CAS configuration object, or None if incomplete.
    """
    try:
        vendor_config = get_vendor_sftp_config("cas")
        if not vendor_config:
            logger.error("[CAS] Vendor SFTP config not found for CAS")
            return None

        secret_name = vendor_config.get("secret_name") or SECRET_NAME
        secrets_data = sm.get_secret(secret_name)

        if not secrets_data or "error" in secrets_data:
            logger.error(f"[CAS] Failed to retrieve CAS secrets: {secrets_data.get('error') if isinstance(secrets_data, dict) else 'Unknown error'}")
            return None

        secret_keys = vendor_config.get("secret_keys", {})
        host_key = secret_keys.get("host")
        user_key = secret_keys.get("username")

        host = secrets_data.get(host_key) if host_key else None
        user = secrets_data.get(user_key) if user_key else None

        sftp_settings = vendor_config.get("sftp_settings", {})
        port = int(sftp_settings.get("port", "22"))

        if os.getenv(API_ENV, "").lower() in ("development", "local"):
            remote_path = sftp_settings.get("remote_directory", CAS_DEFAULT_REMOTE_PATH)
        else:
            remote_path = sftp_settings.get("remote_directory_prod", CAS_DEFAULT_REMOTE_PATH)

        if not all([host, user, remote_path]):
            logger.warning(
                f"[CAS] Incomplete CAS configuration: "
                f"host={bool(host)}, user={bool(user)}, remote_path={bool(remote_path)}"
            )
            return None

        return VendorConfig(
            name="cas",
            host=host,
            port=port,
            user=user,
            remote_path=remote_path.rstrip('/'),
            secret_name=secret_name,
            s3_prefix=CAS_BASE_PREFIX
        )

    except (ValueError, TypeError) as e:
        logger.error(f"[CAS] Error parsing CAS configuration: {e}")
        return None


def _get_reveleer_820_config():
    """
    Get REVELEER CMS 820 configuration from vendor_sftp_config.

    Returns:
        VendorConfig: REVELEER 820 configuration object, or None if incomplete.
    """
    try:
        vendor_config = get_vendor_sftp_config("reveleer")
        if not vendor_config:
            logger.error("[REVELEER820] Vendor SFTP config not found for reveleer")
            return None

        secret_name = vendor_config.get("secret_name") or SECRET_NAME
        secrets_data = sm.get_secret(secret_name)

        if not secrets_data or "error" in secrets_data:
            logger.error(
                f"[REVELEER820] Failed to retrieve Reveleer secrets: "
                f"{secrets_data.get('error') if isinstance(secrets_data, dict) else 'Unknown error'}"
            )
            return None

        secret_keys = vendor_config.get("secret_keys", {})
        host_key = secret_keys.get("host")
        user_key = secret_keys.get("username")

        host = secrets_data.get(host_key) if host_key else None
        user = secrets_data.get(user_key) if user_key else None

        sftp_settings = vendor_config.get("sftp_settings", {})
        cms_820_settings = sftp_settings.get("CMS_820", {})
        port = int(sftp_settings.get("port", "22"))

        if os.getenv(API_ENV, "").lower() in ("development", "local", "qa"):
            remote_path = cms_820_settings.get("remote_directory")
        else:
            remote_path = cms_820_settings.get("remote_directory_prod")

        if not all([host, user, remote_path]):
            logger.warning(
                f"[REVELEER820] Incomplete configuration: "
                f"host={bool(host)}, user={bool(user)}, remote_path={bool(remote_path)}"
            )
            return None

        s3_prefix = os.getenv("REVELEER820_BASE_PREFIX", REVELEER820_BASE_PREFIX)

        return VendorConfig(
            name="reveleer820",
            host=host,
            port=port,
            user=user,
            remote_path=remote_path.rstrip('/'),
            secret_name=secret_name,
            s3_prefix=s3_prefix
        )

    except (ValueError, TypeError) as e:
        logger.error(f"[REVELEER820] Error parsing configuration: {e}")
        return None


def run_reveleer_820_ingestion():
    """
    Run REVELEER CMS 820 SFTP ingestion job.

    Returns:
        dict: Response with statusCode and body containing results or error message.
    """
    start_time = time.time()

    try:
        logger.info("[REVELEER820] Starting REVELEER CMS 820 SFTP ingestion job")

        reveleer_820_config = _get_reveleer_820_config()
        if not reveleer_820_config:
            error_msg = "REVELEER CMS 820 configuration not found or incomplete"
            logger.error(f"[REVELEER820] {error_msg}")
            return {
                "statusCode": 500,
                "body": f"Configuration error: {error_msg}"
            }

        logger.info(
            f"[REVELEER820] Config loaded - Host: {reveleer_820_config.host}, "
            f"User: {reveleer_820_config.user}"
        )

        result = process_sftp_files_for_vendor(reveleer_820_config)
        elapsed = time.time() - start_time

        if result.get("statusCode") == 200:
            logger.info(f"[REVELEER820] Ingestion completed successfully in {elapsed:.2f}s")
        else:
            logger.error(
                f"[REVELEER820] Ingestion failed after {elapsed:.2f}s: "
                f"{result.get('body', 'Unknown error')}"
            )

        return result

    except Exception as e:
        elapsed = time.time() - start_time
        logger.exception(f"[REVELEER820] Ingestion failed with unexpected error after {elapsed:.2f}s")
        return {
            "statusCode": 500,
            "body": f"Unexpected error in REVELEER CMS 820 ingestion: {str(e)} (Time: {elapsed:.2f}s)"
        }


def get_reveleer_mcmd_config():
    """
    Get REVELEER MCMD configuration from vendor_sftp_config.

    Returns:
        VendorConfig: REVELEER MCMD configuration object, or None if incomplete.
    """
    try:
        vendor_config = get_vendor_sftp_config("reveleer")
        if not vendor_config:
            logger.error("[REVELEERMCMD] Vendor SFTP config not found for reveleer")
            return None

        secret_name = vendor_config.get("secret_name") or SECRET_NAME
        secrets_data = sm.get_secret(secret_name)

        if not secrets_data or "error" in secrets_data:
            logger.error(
                f"[REVELEERMCMD] Failed to retrieve Reveleer secrets: "
                f"{secrets_data.get('error') if isinstance(secrets_data, dict) else 'Unknown error'}"
            )
            return None

        secret_keys = vendor_config.get("secret_keys", {})
        host_key = secret_keys.get("host")
        user_key = secret_keys.get("username")

        host = secrets_data.get(host_key) if host_key else None
        user = secrets_data.get(user_key) if user_key else None

        sftp_settings = vendor_config.get("sftp_settings", {})
        mcmd_settings = sftp_settings.get("MCMD", {})
        port = int(sftp_settings.get("port", "22"))

        if os.getenv(API_ENV, "").lower() in ("development", "local", "qa"):
            remote_path = mcmd_settings.get("remote_directory")
        else:
            remote_path = mcmd_settings.get("remote_directory_prod")

        if not all([host, user, remote_path]):
            logger.warning(
                f"[REVELEERMCMD] Incomplete configuration: "
                f"host={bool(host)}, user={bool(user)}, remote_path={bool(remote_path)}"
            )
            return None

        s3_prefix = os.getenv("REVELEERMCMD_BASE_PREFIX", REVELEERMCMD_BASE_PREFIX)

        return VendorConfig(
            name="reveleermcmd",
            host=host,
            port=port,
            user=user,
            remote_path=remote_path.rstrip("/"),
            secret_name=secret_name,
            s3_prefix=s3_prefix,
        )

    except (ValueError, TypeError) as e:
        logger.error(f"[REVELEERMCMD] Error parsing configuration: {e}")
        return None


def run_reveleer_mcmd_ingestion():
    """
    Run REVELEER MCMD SFTP ingestion job.

    Downloads Monthly Medicare Advantage Medicaid Status Data files
    from the Reveleer SFTP and uploads them to S3.

    Returns:
        dict: Response with statusCode and body containing results or error message.
    """
    start_time = time.time()

    try:
        logger.info("[REVELEERMCMD] Starting REVELEER MCMD SFTP ingestion job")

        mcmd_config = get_reveleer_mcmd_config()
        if not mcmd_config:
            error_msg = "REVELEER MCMD configuration not found or incomplete"
            logger.error(f"[REVELEERMCMD] {error_msg}")
            return {"statusCode": 500, "body": f"Configuration error: {error_msg}"}

        logger.info(
            f"[REVELEERMCMD] Config loaded - Host: {mcmd_config.host}, "
            f"User: {mcmd_config.user}"
        )

        result = process_sftp_files_for_vendor(mcmd_config)
        elapsed = time.time() - start_time

        if result.get("statusCode") == 200:
            logger.info(
                f"[REVELEERMCMD] Ingestion completed successfully in {elapsed:.2f}s"
            )
        else:
            logger.error(
                f"[REVELEERMCMD] Ingestion failed after {elapsed:.2f}s: "
                f"{result.get('body', 'Unknown error')}"
            )

        return result

    except Exception as e:
        elapsed = time.time() - start_time
        logger.exception(
            f"[REVELEERMCMD] Ingestion failed with unexpected error after {elapsed:.2f}s"
        )
        return {
            "statusCode": 500,
            "body": f"Unexpected error in REVELEER MCMD ingestion: {str(e)} (Time: {elapsed:.2f}s)",
        }


def get_reveleer_mspcobma_config():
    """
    Get REVELEER MSPCOBMA configuration from vendor_sftp_config.
    """
    try:
        vendor_config = get_vendor_sftp_config("reveleer")
        if not vendor_config:
            logger.error("[REVELEERMSPCOBMA] Vendor SFTP config not found for reveleer")
            return None

        secret_name = vendor_config.get("secret_name") or SECRET_NAME
        secrets_data = sm.get_secret(secret_name)
        if not isinstance(secrets_data, dict) or "error" in secrets_data:
            err = secrets_data.get("error") if isinstance(secrets_data, dict) else ""
            msg = f": {err}" if err else ""
            logger.error(f"[REVELEERMSPCOBMA] Failed to retrieve Reveleer secrets{msg}")
            return None

        secret_keys = vendor_config.get("secret_keys", {})
        host = secrets_data.get(secret_keys.get("host"))
        user = secrets_data.get(secret_keys.get("username"))

        sftp_settings = vendor_config.get("sftp_settings", {})
        mspcobma_settings = sftp_settings.get("MSPCOBMA", {})
        env = os.getenv(API_ENV, "").lower()
        path_key = "remote_directory" if env in ("development", "local", "qa") else "remote_directory_prod"
        remote_path = mspcobma_settings.get(path_key)

        if not all([host, user, remote_path]):
            missing = ", ".join(k for k, v in [("host", host), ("user", user), ("remote_path", remote_path)] if not v)
            logger.warning(f"[REVELEERMSPCOBMA] Incomplete configuration: missing {missing}")
            return None

        return VendorConfig(
            name="reveleermspcobma",
            host=host,
            port=int(sftp_settings.get("port", "22")),
            user=user,
            remote_path=remote_path.rstrip("/"),
            secret_name=secret_name,
            s3_prefix=os.getenv("REVELEER_MSPCOBMA_BASE_PREFIX", REVELEER_MSPCOBMA_BASE_PREFIX),
        )

    except (ValueError, TypeError) as e:
        logger.error(f"[REVELEERMSPCOBMA] Error parsing configuration: {e}")
        return None


def run_reveleer_mspcobma_ingestion():
    """
    Run REVELEER MSPCOBMA SFTP ingestion job.
    """
    start_time = time.time()
    try:
        logger.info("[REVELEERMSPCOBMA] Starting REVELEER MSPCOBMA SFTP ingestion job")

        mspcobma_config = get_reveleer_mspcobma_config()
        if not mspcobma_config:
            error_msg = "REVELEER MSPCOBMA configuration not found or incomplete"
            logger.error(f"[REVELEERMSPCOBMA] {error_msg}")
            return {"statusCode": 500, "body": f"Configuration error: {error_msg}"}

        result = process_sftp_files_for_vendor(mspcobma_config)
        elapsed = time.time() - start_time

        if result.get("statusCode") == 200:
            logger.info(f"[REVELEERMSPCOBMA] Ingestion completed successfully in {elapsed:.2f}s")
        else:
            logger.error(f"[REVELEERMSPCOBMA] Ingestion failed after {elapsed:.2f}s: {result.get('body', 'Unknown error')}")

        return result

    except Exception as e:
        elapsed = time.time() - start_time
        logger.exception(f"[REVELEERMSPCOBMA] Ingestion failed with unexpected error after {elapsed:.2f}s")
        return {"statusCode": 500, "body": f"Unexpected error: {str(e)}"}


def get_reveleerlishist_config() -> VendorConfig:
    """
    Get REVELEERLISHIST configuration directly from environment variables.

    This function creates a VendorConfig for REVELEERLISHIST without relying on
    the VENDORS environment variable, ensuring it runs independently.

    Returns:
        VendorConfig: REVELEERLISHIST configuration.

    Raises:
        ValueError: If required REVELEERLISHIST environment variables are missing.
    """
    host = os.getenv("REVELEERLISHIST_SFTP_HOST")
    user = os.getenv("REVELEERLISHIST_SFTP_USER")
    remote_path = os.getenv("REVELEERLISHIST_REMOTE_PATH")
    port = int(os.getenv("REVELEERLISHIST_SFTP_PORT", "22"))
    secret_name = os.getenv("REVELEERLISHIST_SECRET_NAME")
    s3_prefix = os.getenv("REVELEERLISHIST_BASE_PREFIX", "reveleerlishist")

    if not all([host, user, remote_path]):
        missing = []
        if not host: missing.append("REVELEERLISHIST_SFTP_HOST")
        if not user: missing.append("REVELEERLISHIST_SFTP_USER")
        if not remote_path: missing.append("REVELEERLISHIST_REMOTE_PATH")
        raise ValueError(f"Missing required REVELEERLISHIST environment variables: {', '.join(missing)}")

    return VendorConfig(
        name="reveleerlishist",
        host=host,
        port=port,
        user=user,
        remote_path=remote_path.rstrip('/'),
        secret_name=secret_name,
        s3_prefix=s3_prefix,
    )


def run_reveleerlishist_ingestion():
    """
    Execute SFTP ingestion specifically for REVELEERLISHIST vendor.

    This function is designed to be called by the scheduler on the 10th of every month
    to process REVELEERLISHIST files from SFTP to S3. It uses dedicated REVELEERLISHIST
    configuration and does NOT interfere with other vendor operations.

    Returns:
        dict: Response with statusCode and body containing results or error message.
    """
    try:
        logger.info("Starting REVELEERLISHIST SFTP ingestion job")

        # Get REVELEERLISHIST-specific configuration
        try:
            reveleerlishist_config = get_reveleerlishist_config()
            logger.info(f"Using REVELEERLISHIST configuration: {reveleerlishist_config.host}")
        except ValueError as e:
            error_msg = f"REVELEERLISHIST configuration error: {e}"
            logger.error(error_msg)
            return {
                "statusCode": 400,
                "body": error_msg
            }

        # Process REVELEERLISHIST files using dedicated configuration
        result = process_sftp_files_for_vendor(reveleerlishist_config)

        # Log the result
        if result.get('statusCode') == 200:
            logger.info("REVELEERLISHIST SFTP ingestion completed successfully")
        else:
            logger.error("REVELEERLISHIST SFTP ingestion failed")
            logger.error(f"Error details: {result.get('body', 'Unknown error')}")

        return result

    except Exception as e:
        error_msg = f"REVELEERLISHIST SFTP ingestion job failed: {e}"
        logger.error(error_msg, exc_info=True)
        return {
            "statusCode": 500,
            "body": error_msg
        }


def get_cas_eligibility_config() -> VendorConfig:
    """
    Get CAS_ELIGIBILITY configuration directly from environment variables.

    This function creates a VendorConfig for CAS_ELIGIBILITY without relying on
    the VENDORS environment variable, ensuring it runs independently.

    Returns:
        VendorConfig: CAS_ELIGIBILITY configuration.

    Raises:
        ValueError: If required CAS_ELIGIBILITY environment variables are missing.
    """
    host = os.getenv("CAS_ELIGIBILITY_SFTP_HOST")
    user = os.getenv("CAS_ELIGIBILITY_SFTP_USER")
    remote_path = os.getenv("CAS_ELIGIBILITY_REMOTE_PATH")
    port = int(os.getenv("CAS_ELIGIBILITY_SFTP_PORT", "22"))
    secret_name = os.getenv("CAS_ELIGIBILITY_SECRET_NAME")
    s3_prefix = os.getenv("CAS_ELIGIBILITY_BASE_PREFIX", "cas-eligibility")

    if not all([host, user, remote_path]):
        missing = []
        if not host: missing.append("CAS_ELIGIBILITY_SFTP_HOST")
        if not user: missing.append("CAS_ELIGIBILITY_SFTP_USER")
        if not remote_path: missing.append("CAS_ELIGIBILITY_REMOTE_PATH")
        raise ValueError(f"Missing required CAS_ELIGIBILITY environment variables: {', '.join(missing)}")

    return VendorConfig(
        name="cas_eligibility",
        host=host,
        port=port,
        user=user,
        remote_path=remote_path.rstrip('/'),
        secret_name=secret_name,
        s3_prefix=s3_prefix,
    )


def run_cas_eligibility_ingestion():
    """
    Execute SFTP ingestion specifically for CAS_ELIGIBILITY vendor.

    This function is designed to be called by the scheduler daily at 10:00 AM
    to process CAS eligibility files from SFTP to S3 for import to Cervey.
    It uses dedicated CAS_ELIGIBILITY configuration and does NOT interfere with other vendor operations.

    Returns:
        dict: Response with statusCode and body containing results or error message.
    """
    try:
        logger.info("Starting CAS_ELIGIBILITY SFTP ingestion job")

        # Get CAS_ELIGIBILITY-specific configuration
        try:
            cas_eligibility_config = get_cas_eligibility_config()
            logger.info(f"Using CAS_ELIGIBILITY configuration: {cas_eligibility_config.host}")
        except ValueError as e:
            error_msg = f"CAS_ELIGIBILITY configuration error: {e}"
            logger.error(error_msg)
            return {
                "statusCode": 400,
                "body": error_msg
            }

        # Process CAS_ELIGIBILITY files using dedicated configuration
        result = process_sftp_files_for_vendor(cas_eligibility_config)

        # Log the result
        if result.get('statusCode') == 200:
            logger.info("CAS_ELIGIBILITY SFTP ingestion completed successfully")
        else:
            logger.error("CAS_ELIGIBILITY SFTP ingestion failed")
            logger.error(f"Error details: {result.get('body', 'Unknown error')}")

        return result

    except Exception as e:
        error_msg = f"CAS_ELIGIBILITY SFTP ingestion job failed: {e}"
        logger.error(error_msg, exc_info=True)
        return {
            "statusCode": 500,
            "body": error_msg
        }


def _get_cervey_paidclaims_config():
    """
    Get Cervey Paid Claims vendor configuration from vendor_sftp_config.

    Returns:
        VendorConfig: Cervey Paid Claims configuration object, or None if incomplete.
    """
    try:
        vendor_config = get_vendor_sftp_config("cervey")
        if not vendor_config:
            logger.error("[CERVEY_PAIDCLAIMS] Vendor SFTP config not found for cervey")
            return None

        secret_name = vendor_config.get("secret_name") or SECRET_NAME
        secrets_data = sm.get_secret(secret_name)

        if not secrets_data or "error" in secrets_data:
            logger.error(
                f"[CERVEY_PAIDCLAIMS] Failed to retrieve Cervey secrets: "
                f"{secrets_data.get('error') if isinstance(secrets_data, dict) else 'Unknown error'}"
            )
            return None

        secret_keys = vendor_config.get("secret_keys", {})
        host_key = secret_keys.get("host")
        user_key = secret_keys.get("username")

        host = secrets_data.get(host_key) if host_key else None
        user = secrets_data.get(user_key) if user_key else None

        sftp_settings = vendor_config.get("sftp_settings", {})
        paidclaims_settings = sftp_settings.get("PAIDCLAIMS", {})
        port = int(sftp_settings.get("port", "22"))

        if os.getenv(API_ENV, "").lower() in ("development", "local"):
            remote_path = paidclaims_settings.get("remote_directory", "/ClaimsSupport/PaidClaims")
        else:
            remote_path = paidclaims_settings.get("remote_directory_prod", "/ClaimsSupport/PaidClaims")

        if not all([host, user, remote_path]):
            logger.warning(
                f"[CERVEY_PAIDCLAIMS] Incomplete Cervey Paid Claims configuration: "
                f"host={bool(host)}, user={bool(user)}, remote_path={bool(remote_path)}"
            )
            return None

        # Read delete_remote_after_success from PAIDCLAIMS settings
        delete_remote = paidclaims_settings.get("delete_remote_after_success")

        return VendorConfig(
            name="cervey_paidclaims",
            host=host,
            port=port,
            user=user,
            remote_path=remote_path.rstrip('/'),
            secret_name=secret_name,
            s3_prefix=paidclaims_settings.get("s3_prefix", "cervey-rxpaidclaims-dailyjob"),
            delete_remote_after_success=delete_remote
        )

    except (ValueError, TypeError) as e:
        logger.error(f"[CERVEY_PAIDCLAIMS] Error parsing Cervey Paid Claims configuration: {e}")
        return None


def run_cervey_paidclaims_ingestion():
    """
    Execute SFTP ingestion for Cervey Paid Claims.

    This function downloads paid claims files from the Cervey SFTP server
    and uploads them to S3. Files are NOT deleted from the remote server
    after successful upload (as per configuration).

    Returns:
        dict: Response with statusCode and body containing results or error message.
    """
    start_time = time.time()

    try:
        logger.info("[CERVEY_PAIDCLAIMS] Starting Cervey Paid Claims SFTP ingestion job")

        cervey_paidclaims_config = _get_cervey_paidclaims_config()
        if not cervey_paidclaims_config:
            error_msg = "Cervey Paid Claims configuration not found or incomplete"
            logger.error(f"[CERVEY_PAIDCLAIMS] {error_msg}")
            return {
                "statusCode": 500,
                "body": f"Configuration error: {error_msg}"
            }

        logger.info(
            f"[CERVEY_PAIDCLAIMS] Cervey Paid Claims config loaded - "
            f"Host: {cervey_paidclaims_config.host}, User: {cervey_paidclaims_config.user}, "
            f"Remote Path: {cervey_paidclaims_config.remote_path}"
        )

        result = process_sftp_files_for_vendor(cervey_paidclaims_config)
        elapsed = time.time() - start_time

        if result.get("statusCode") == 200:
            logger.info(
                f"[CERVEY_PAIDCLAIMS] Cervey Paid Claims ingestion completed successfully in {elapsed:.2f}s"
            )
        else:
            logger.error(
                f"[CERVEY_PAIDCLAIMS] Cervey Paid Claims ingestion failed after {elapsed:.2f}s: "
                f"{result.get('body', 'Unknown error')}"
            )

        return result

    except Exception as e:
        elapsed = time.time() - start_time
        logger.exception(
            f"[CERVEY_PAIDCLAIMS] Cervey Paid Claims ingestion failed with unexpected error after {elapsed:.2f}s"
        )
        return {
            "statusCode": 500,
            "body": f"Unexpected error in Cervey Paid Claims ingestion: {str(e)} (Time: {elapsed:.2f}s)"
        }


def parse_date(date_str: str) -> date | None:
    """Helper to parse CCYYMMDD dates."""
    date_str = date_str.strip()
    if not date_str or date_str == '00000000' or len(date_str) < 8:
        return None
    try:
        return datetime.strptime(date_str[:8], "%Y%m%d").date()
    except ValueError:
        return None


def parse_ras_rxhcc_line(line: str) -> tuple | None:
    """
    Parses a 180-character fixed-width CMS RAS RxHCC line.
    """
    if len(line) < 180:
        return None

    # Core fields
    record_type_code = line[0:1].strip()
    mbi = line[1:12].strip()
    last_name = line[12:24].strip()
    first_name = line[24:31].strip()
    initial = line[31:32].strip()
    dob_raw = line[32:40].strip()
    sex = line[40:41].strip()

    dob = parse_date(dob_raw)

    # Age Group Flags (42-65) - 24 columns
    age_groups = [line[i] == '1' for i in range(41, 65)]

    # Originally Disabled (66-67)
    originally_disabled_female = line[65] == '1'
    originally_disabled_male = line[66] == '1'

    # Disease Coefficients (68-151) - 84 columns
    rxhccs = [line[i] == '1' for i in range(67, 151)]

    # Non-Aged (152-158) - 7 columns
    nonaged = [line[i] == '1' for i in range(151, 158)]

    # Combine all fields for bulk insert
    return (
        record_type_code, mbi, last_name, first_name, initial, dob, sex,
        *age_groups,
        originally_disabled_female, originally_disabled_male,
        *rxhccs,
        *nonaged,
        datetime.now().date(),  # record_insert_date
        datetime.now(),         # import_timestamp
    )


def _get_ras_rxhcc_remote_paths(settings: dict) -> list[tuple[str, str]]:
    """Return configured RAS RxHCC remote directories keyed by feed type."""
    env = os.getenv(API_ENV, "development").lower()
    path_key = "remote_directory" if env in ("development", "local", "qa") else "remote_directory_prod"
    paths = []
    for key in ["RAS_RXHCC_MODR", "RAS_RXHCC_MODD"]:
        path_settings = settings.get(key, {})
        remote_dir = path_settings.get(path_key)
        if remote_dir:
            paths.append((key, remote_dir))
    return paths


def _build_reveleer_vendor_config(
    vendor_key: str,
    job_name: str,
    remote_path: str,
    s3_prefix: str,
) -> VendorConfig | None:
    """Build a Reveleer SFTP-only vendor config for a specific remote path."""
    vendor_config = get_vendor_sftp_config("reveleer")
    if not vendor_config:
        logger.error("[%s] Vendor config for reveleer not found", job_name)
        return None

    secret_name = vendor_config.get("secret_name") or SECRET_NAME
    secrets_data = sm.get_secret(secret_name)
    if not isinstance(secrets_data, dict) or "error" in secrets_data:
        err = secrets_data.get("error") if isinstance(secrets_data, dict) else ""
        msg = f": {err}" if err else ""
        logger.error("[%s] Failed to retrieve Reveleer secrets%s", job_name, msg)
        return None

    secret_keys = vendor_config.get("secret_keys", {})
    host = secrets_data.get(secret_keys.get("host"))
    user = secrets_data.get(secret_keys.get("username"))
    port = int(vendor_config.get("sftp_settings", {}).get("port", "22"))

    if not all([host, user, remote_path]):
        missing = ", ".join(
            key for key, value in [("host", host), ("user", user), ("remote_path", remote_path)] if not value
        )
        logger.warning("[%s] Incomplete configuration: missing %s", job_name, missing)
        return None

    return VendorConfig(
        name=vendor_key,
        host=host,
        port=port,
        user=user,
        remote_path=remote_path.rstrip("/"),
        secret_name=secret_name,
        s3_prefix=s3_prefix,
    )


def get_ras_rxhcc_configs() -> list[VendorConfig]:
    """Build SFTP-only configs for the Reveleer RAS RxHCC directories."""
    vendor_config = get_vendor_sftp_config("reveleer")
    if not vendor_config:
        logger.error("[RASRXHCC] Vendor config for reveleer not found")
        return []

    configs = []
    settings = vendor_config.get("sftp_settings", {})
    for key, remote_path in _get_ras_rxhcc_remote_paths(settings):
        suffix = key.lower().replace("ras_rxhcc_", "")
        s3_prefix = os.getenv(
            f"REVELEER_{key}_BASE_PREFIX",
            f"{REVELEER_RAS_RXHCC_BASE_PREFIX}/{suffix}",
        )
        config = _build_reveleer_vendor_config(
            vendor_key=f"reveleer_{suffix}",
            job_name="RASRXHCC",
            remote_path=remote_path,
            s3_prefix=s3_prefix,
        )
        if config:
            configs.append(config)

    return configs


def get_beq_config() -> VendorConfig | None:
    """Build an SFTP-only config for the Reveleer BEQ response directory."""
    vendor_config = get_vendor_sftp_config("reveleer")
    if not vendor_config:
        logger.error("[BEQ] Vendor config for reveleer not found")
        return None

    env = os.getenv(API_ENV, "development").lower()
    path_key = "remote_directory" if env in ("development", "local", "qa") else "remote_directory_prod"
    settings = vendor_config.get("sftp_settings", {})
    remote_path = settings.get("BEQ_RESPONSE", {}).get(path_key)

    return _build_reveleer_vendor_config(
        vendor_key="reveleer_beq_response",
        job_name="BEQ",
        remote_path=remote_path,
        s3_prefix=os.getenv("REVELEER_BEQ_RESPONSE_BASE_PREFIX", REVELEER_BEQ_RESPONSE_BASE_PREFIX),
    )


def run_ras_rxhcc_ingestion() -> dict:
    """
    Main ingestion job for RAS RxHCC data.
    """
    start_time = time.time()
    logger.info("Starting RAS RxHCC ingestion job")
    try:
        configs = get_ras_rxhcc_configs()
        if not configs:
            error_msg = "RAS RxHCC configuration not found or incomplete"
            logger.error(error_msg)
            return {"statusCode": 500, "body": f"Configuration error: {error_msg}"}

        failures = []
        for cfg in configs:
            result = process_sftp_files_for_vendor(cfg)
            if result.get("statusCode") != 200:
                failures.append(f"{cfg.remote_path}: {result.get('body', 'Unknown error')}")

        elapsed = time.time() - start_time
        if failures:
            logger.error("RAS RxHCC ingestion failed after %.2fs: %s", elapsed, "; ".join(failures))
            return {"statusCode": 500, "body": "; ".join(failures)}

        logger.info("RAS RxHCC ingestion completed successfully in %.2fs", elapsed)
        return {
            "statusCode": 200,
            "body": f"Transferred RAS RxHCC files from {len(configs)} directory(s)",
        }
    except Exception as e:
        logger.exception(f"Error during RAS RxHCC ingestion: {e}")
        elapsed = time.time() - start_time
        return {
            "statusCode": 500,
            "body": f"Unexpected error in RAS RxHCC ingestion: {str(e)} (Time: {elapsed:.2f}s)",
        }


def _parse_part_d_enrollment(line: str) -> list:
    part_d_dates = []
    for i in range(10):
        start = parse_date(line[80 + (i*16): 88 + (i*16)])
        end = parse_date(line[88 + (i*16): 96 + (i*16)])
        part_d_dates.extend([start, end])
    return part_d_dates


def _parse_lis_data(line: str) -> list:
    lis_data = []
    for i in range(2):
        start = parse_date(line[273 + (i*20): 281 + (i*20)])
        end = parse_date(line[281 + (i*20): 289 + (i*20)])
        copay = line[289 + (i*20): 290 + (i*20)].strip()
        premium = line[290 + (i*20): 293 + (i*20)].strip()
        lis_data.extend([start, end, copay, premium])
    return lis_data


def _parse_uncovered_months(line: str) -> list:
    uncovered_months = []
    for i in range(20):
        start = parse_date(line[323 + (i*15): 331 + (i*15)])
        count = line[331 + (i*15): 338 + (i*15)].strip()
        uncovered_months.extend([start, count])
    return uncovered_months


def _parse_incarceration(line: str) -> list:
    incarcerations = []
    for i in range(10):
        start = parse_date(line[1175 + (i*16): 1183 + (i*16)])
        end = parse_date(line[1183 + (i*16): 1191 + (i*16)])
        incarcerations.extend([start, end])
    return incarcerations


def _parse_lawful_presence(line: str) -> list:
    lawful_presences = []
    for i in range(10):
        start = parse_date(line[1335 + (i*16): 1343 + (i*16)])
        end = parse_date(line[1343 + (i*16): 1351 + (i*16)])
        lawful_presences.extend([start, end])
    return lawful_presences


def _parse_cara(line: str) -> list:
    caras = []
    for i in range(10):
        start = parse_date(line[1574 + (i*16): 1582 + (i*16)])
        end = parse_date(line[1582 + (i*16): 1590 + (i*16)])
        caras.extend([start, end])
    return caras


def parse_beq_line(line: str) -> tuple | None:
    """
    Parses a CMS BEQ Response detail record.
    """
    if len(line) < 1734:  # Detailed records are long
        return None

    record_type = line[0:8].strip()
    beneficiary_id = line[8:20].strip()
    dob = parse_date(line[29:37])
    sex_code = line[37:38].strip()
    processed_flag = line[45:46].strip()
    beneficiary_match_flag = line[46:47].strip()

    part_a_start = parse_date(line[47:55])
    part_a_end = parse_date(line[55:63])
    part_b_start = parse_date(line[63:71])
    part_b_end = parse_date(line[71:79])
    medicaid_indicator = line[79:80].strip()

    rds_indicators = [line[i] for i in range(313, 323)]
    
    last_name = line[632:672].strip()
    first_name = line[672:702].strip()
    middle_initial = line[702:703].strip()
    state_code = line[703:705].strip()
    county_code = line[705:708].strip()
    date_of_death = parse_date(line[708:716])
    esrd_indicator = line[744:745].strip()

    addr_line1 = line[757:797].strip()
    addr_line2 = line[797:837].strip()
    addr_line3 = line[837:877].strip()
    addr_line4 = line[877:917].strip()
    addr_line5 = line[917:957].strip()
    addr_line6 = line[957:997].strip()
    addr_city = line[997:1037].strip()
    addr_state = line[1037:1039].strip()
    addr_zip = line[1039:1054].strip()
    addr_start = parse_date(line[1054:1062])
    active_mbi = line[1555:1566].strip()

    return (
        record_type, beneficiary_id, dob, sex_code, processed_flag, beneficiary_match_flag,
        part_a_start, part_a_end, part_b_start, part_b_end, medicaid_indicator,
        *_parse_part_d_enrollment(line),
        *_parse_lis_data(line),
        *rds_indicators,
        *_parse_uncovered_months(line),
        last_name, first_name, middle_initial, state_code, county_code, date_of_death, esrd_indicator,
        addr_line1, addr_line2, addr_line3, addr_line4, addr_line5, addr_line6, addr_city, addr_state, addr_zip, addr_start,
        *_parse_incarceration(line),
        *_parse_lawful_presence(line),
        active_mbi,
        *_parse_cara(line),
        datetime.now()  # import_timestamp
    )


def run_beq_ingestion() -> dict:
    """
    Main ingestion job for BEQ Response data.
    """
    start_time = time.time()
    logger.info("Starting BEQ Response ingestion job")
    try:
        beq_config = get_beq_config()
        if not beq_config:
            error_msg = "BEQ configuration not found or incomplete"
            logger.error(error_msg)
            return {"statusCode": 500, "body": f"Configuration error: {error_msg}"}

        result = process_sftp_files_for_vendor(beq_config)
        elapsed = time.time() - start_time
        if result.get("statusCode") == 200:
            logger.info("BEQ Response ingestion completed successfully in %.2fs", elapsed)
        else:
            logger.error(
                "BEQ Response ingestion failed after %.2fs: %s",
                elapsed,
                result.get("body", "Unknown error"),
            )
        return result
    except Exception as e:
        logger.exception(f"BEQ Ingestion failed: {e}")
        elapsed = time.time() - start_time
        return {
            "statusCode": 500,
            "body": f"Unexpected error in BEQ ingestion: {str(e)} (Time: {elapsed:.2f}s)",
        }


if __name__ == "__main__":
    import argparse, json, sys, os
    # Load .env if available (safe no-op if python-dotenv is not installed)
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="SFTP→S3 ingestion runner")
    parser.add_argument("--vendor", help="Vendor name to run (generic multi-vendor path)")
    parser.add_argument("--file", help="Single file name to transfer (requires --vendor)")
    parser.add_argument("--reveleerlishist", action="store_true", help="Run REVELEERLISHIST ingestion job")
    parser.add_argument("--reveleer820", action="store_true", help="Run REVELEER CMS 820 ingestion job")
    parser.add_argument("--reveleermcmd", action="store_true", help="Run REVELEER MCMD ingestion job")
    parser.add_argument("--reveleermspcobma", action="store_true", help="Run REVELEER MSPCOBMA ingestion job")
    args = parser.parse_args()

    try:
        if args.reveleerlishist:
            # Run REVELEERLISHIST specific ingestion
            out = run_reveleerlishist_ingestion()
            print(json.dumps(out, default=str, indent=2))
        elif args.reveleer820:
            # Run REVELEER CMS 820 specific ingestion
            out = run_reveleer_820_ingestion()
            print(json.dumps(out, default=str, indent=2))
        elif args.reveleermcmd:
            # Run REVELEER MCMD specific ingestion
            out = run_reveleer_mcmd_ingestion()
            print(json.dumps(out, default=str, indent=2))
        elif args.reveleermspcobma:
            out = run_reveleer_mspcobma_ingestion()
            print(json.dumps(out, default=str, indent=2))
        elif args.vendor:
            vname = args.vendor.lower()
            vendors = get_vendor_configs()
            cfg = vendors.get(vname)
            if not cfg:
                print(f"Unknown vendor: {args.vendor}", file=sys.stderr)
                sys.exit(2)
            if args.file:
                entry, result = transfer_file_for_vendor(args.file, cfg)
                print(json.dumps({"entry": entry, "result": result}, default=str, indent=2))
            else:
                out = run_ingestion_for_vendor(vname)
                print(json.dumps(out, default=str, indent=2))
        else:
            # Legacy VBA path
            out = run_ingestion()
            print(json.dumps(out, default=str, indent=2))
    except SystemExit:
        raise
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
