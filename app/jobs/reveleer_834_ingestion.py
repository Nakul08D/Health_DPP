"""
Reveleer 834 SFTP Ingestion Job

This module handles ingestion of Reveleer 834 EECS enrollment files from the
Reveleer SFTP server to S3 for B2BI validation processing.

Source: Reveleer SFTP — /VOYAGER_MA/{env}/File_Transfer/From_Dynamic/EECS_834/QUEUE
Destination: S3 — reveleer/inbound/834/input/{REVELEER_B2BI_TRADING_PARTNER_ID}/{filename}

The files are placed in the B2BI inbound path so they flow through the standard
B2BI validation pipeline (validation → tracker → SFTP upload).
"""

import os
import time
from typing import Dict, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.utils.sftp_util import SFTPUtil, SFTPError, create_sftp_client_from_vendor_config
from app.utils.s3util import S3Utils
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.utils.logging_utils import setup_logging
from app.constants import (
    API_ENV,
    ENV_S3_BUCKET,
    MAX_THREAD_WORKERS,
)

logger = setup_logging()

# ─── Constants ─────────────────────────────────────────────────────────────────
VENDOR_NAME = "reveleer"
SFTP_SETTINGS_KEY = "EECS_834"
REVELEER_B2BI_TP_ENV = "REVELEER_B2BI_TRADING_PARTNER_ID"
DEFAULT_TRADING_PARTNER_ID = "tp-reveleer"
LOG_PREFIX = "[REVELEER_834]"


def _build_s3_prefix() -> str:
    """
    Build the S3 prefix for Reveleer 834 B2BI inbound path.

    Returns:
        S3 prefix string, e.g. ``reveleer/inbound/834/input/tp-xxx``
    """
    tp_id = os.getenv(REVELEER_B2BI_TP_ENV, DEFAULT_TRADING_PARTNER_ID)
    return f"reveleer/inbound/834/input/{tp_id}"


def _get_sftp_client(vendor_config: dict) -> SFTPUtil:
    """
    Create an ``SFTPUtil`` instance for the Reveleer vendor using the standard
    ``create_sftp_client_from_vendor_config`` factory.

    Args:
        vendor_config: Reveleer entry from ``VENDOR_SFTP_CONFIGS``.

    Returns:
        Connected ``SFTPUtil`` (use as context manager).
    """
    secret_name = vendor_config["secret_name"]
    sm = SecretsManagerUtils()
    secrets = sm.get_secret(secret_name)
    if not secrets or (isinstance(secrets, dict) and secrets.get("error")):
        raise SFTPError(f"Failed to retrieve secrets for {secret_name}")
    return create_sftp_client_from_vendor_config(vendor_config, secrets)


def _resolve_remote_path(vendor_config: dict) -> str:
    """
    Determine the SFTP remote directory based on the current environment.

    Uses the ``EECS_834`` sub-key inside the Reveleer ``sftp_settings``.

    Returns:
        Absolute SFTP path (without trailing slash).

    Raises:
        ValueError: If the path cannot be resolved from configuration.
    """
    sftp_settings = vendor_config.get("sftp_settings", {})
    eecs_settings = sftp_settings.get(SFTP_SETTINGS_KEY, {})

    env = os.getenv(API_ENV, "development")
    is_prod = env.lower() in ("production", "prod")

    remote_path = (
        eecs_settings.get("remote_directory_prod")
        if is_prod
        else eecs_settings.get("remote_directory")
    )

    if not remote_path:
        raise ValueError(
            f"No remote directory configured for {VENDOR_NAME}/{SFTP_SETTINGS_KEY} "
            f"(env={env})"
        )
    return remote_path.rstrip("/")


def _list_remote_files(sftp: SFTPUtil, remote_path: str) -> List[str]:
    """
    List non-directory files in *remote_path* via ``SFTPUtil.list_files``.

    Returns:
        Sorted list of filenames.
    """
    entries = sftp.list_files(remote_path)
    filenames = sorted(
        e["name"] for e in entries if not e.get("is_directory", False)
    )
    logger.info(f"{LOG_PREFIX} Found {len(filenames)} file(s) in {remote_path}")
    return filenames


def _filter_existing(filenames: List[str], s3_utils: S3Utils, s3_prefix: str) -> List[str]:
    """
    Remove filenames whose corresponding S3 key already exists.

    Best-effort: on any error the filename is kept so it won't be silently
    skipped.
    """
    filtered: List[str] = []
    for name in filenames:
        try:
            key = f"{s3_prefix}/{name}"
            if s3_utils.bucket_name and s3_utils.object_exists(key):
                logger.info(f"{LOG_PREFIX} Skipping existing: {name}")
                continue
        except Exception as exc:
            logger.warning(f"{LOG_PREFIX} Existence check failed for {name}: {exc}")
        filtered.append(name)
    return filtered


def _transfer_file(
    sftp: SFTPUtil,
    remote_path: str,
    filename: str,
    s3_utils: S3Utils,
    s3_prefix: str,
) -> Tuple[str, bool, Optional[str]]:
    """
    Download a single file from SFTP and upload it to S3.

    Args:
        sftp: Connected ``SFTPUtil`` instance.
        remote_path: SFTP directory containing the file.
        filename: Name of the file to transfer.
        s3_utils: Initialised ``S3Utils`` instance.
        s3_prefix: S3 key prefix (without trailing /).

    Returns:
        ``(filename, True, None)`` on success, ``(filename, False, error_msg)``
        on failure.
    """
    remote_file = f"{remote_path}/{filename}"
    s3_key = f"{s3_prefix}/{filename}"
    try:
        sftp._ensure_connected()
        with sftp._sftp_client.open(remote_file, "rb") as fobj:
            result = s3_utils.upload_fileobj(key=s3_key, fileobj=fobj)
        if isinstance(result, dict) and result.get("error"):
            return filename, False, result["error"]
        logger.info(f"{LOG_PREFIX} Uploaded {filename} -> s3://.../{s3_key}")
        return filename, True, None
    except Exception as exc:
        logger.error(f"{LOG_PREFIX} Failed to transfer {filename}: {exc}")
        return filename, False, str(exc)


def process_reveleer_834_files() -> Dict:
    """
    Pull all 834 files from Reveleer SFTP and upload them to S3.

    Returns:
        ``{"statusCode": 200|400|500, "body": ...}``
    """
    start = time.time()

    # ── Configuration ──────────────────────────────────────────────────────
    vendor_config = get_vendor_sftp_config(VENDOR_NAME)
    if not vendor_config:
        return {"statusCode": 400, "body": f"No vendor config for {VENDOR_NAME}"}

    try:
        remote_path = _resolve_remote_path(vendor_config)
    except ValueError as exc:
        return {"statusCode": 400, "body": str(exc)}

    s3_prefix = _build_s3_prefix()
    bucket = os.getenv(ENV_S3_BUCKET, "")
    s3_utils = S3Utils(bucket)

    logger.info(
        f"{LOG_PREFIX} Starting ingestion  "
        f"SFTP={remote_path}  S3={s3_prefix}"
    )

    # ── List files ─────────────────────────────────────────────────────────
    try:
        sftp = _get_sftp_client(vendor_config)
    except Exception as exc:
        elapsed = time.time() - start
        return {"statusCode": 500, "body": f"SFTP connect failed: {exc} ({elapsed:.2f}s)"}

    try:
        with sftp:
            filenames = _list_remote_files(sftp, remote_path)
    except Exception as exc:
        elapsed = time.time() - start
        return {"statusCode": 500, "body": f"SFTP listing failed: {exc} ({elapsed:.2f}s)"}

    if not filenames:
        elapsed = time.time() - start
        return {"statusCode": 200, "body": f"No files to transfer ({elapsed:.2f}s)"}

    # ── Filter already-uploaded ────────────────────────────────────────────
    original_count = len(filenames)
    filenames = _filter_existing(filenames, s3_utils, s3_prefix)
    if original_count != len(filenames):
        logger.info(
            f"{LOG_PREFIX} Filtered to {len(filenames)} new file(s) "
            f"(skipped {original_count - len(filenames)})"
        )
    if not filenames:
        elapsed = time.time() - start
        return {"statusCode": 200, "body": f"No new files to transfer ({elapsed:.2f}s)"}

    # ── Transfer ───────────────────────────────────────────────────────────
    successes: List[str] = []
    failures: List[Tuple[str, str]] = []
    max_workers = min(MAX_THREAD_WORKERS, len(filenames))

    logger.info(f"{LOG_PREFIX} Transferring {len(filenames)} file(s) (workers={max_workers})")

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(
                _transfer_one_file, vendor_config, remote_path, fn, s3_utils, s3_prefix
            ): fn
            for fn in filenames
        }
        for fut in as_completed(futures):
            fn = futures[fut]
            try:
                _, ok, msg = fut.result()
            except Exception as exc:
                ok, msg = False, str(exc)
            if ok:
                successes.append(fn)
            else:
                failures.append((fn, msg))

    elapsed = time.time() - start
    if failures:
        body = {
            "transferred": successes,
            "failed": [
                {"file": fn, "error": msg} for fn, msg in failures
            ],
            "time": round(elapsed, 2),
        }
        logger.error(f"{LOG_PREFIX} Completed with failures: {body}")
        return {"statusCode": 500, "body": body}

    msg = f"Transferred {len(successes)} file(s) in {elapsed:.2f}s"
    logger.info(f"{LOG_PREFIX} {msg}")
    return {"statusCode": 200, "body": msg}


def _transfer_one_file(
    vendor_config: dict,
    remote_path: str,
    filename: str,
    s3_utils: S3Utils,
    s3_prefix: str,
) -> Tuple[str, bool, Optional[str]]:
    """
    Thread-safe wrapper: opens its own SFTP connection and transfers one file.
    """
    try:
        sftp = _get_sftp_client(vendor_config)
        with sftp:
            return _transfer_file(sftp, remote_path, filename, s3_utils, s3_prefix)
    except Exception as exc:
        return filename, False, str(exc)


# ─── Public entry point ───────────────────────────────────────────────────────
def run_reveleer_834_ingestion() -> Dict:
    """
    Execute the Reveleer 834 SFTP → S3 ingestion job.

    Returns:
        ``{"statusCode": 200|400|500, "body": ...}``
    """
    try:
        logger.info(f"{LOG_PREFIX} Starting Reveleer 834 SFTP ingestion job")
        return process_reveleer_834_files()
    except Exception as exc:
        error = f"Unexpected error in Reveleer 834 ingestion: {exc}"
        logger.exception(f"{LOG_PREFIX} {error}")
        return {"statusCode": 500, "body": error}


def main():
    """CLI entry point: ``python -m app.jobs.reveleer_834_ingestion``"""
    import json

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    logger.info("=" * 80)
    logger.info("REVELEER 834 INGESTION — Manual Execution")
    logger.info("=" * 80)

    result = run_reveleer_834_ingestion()
    print("\n" + "=" * 80)
    print("RESULT:")
    print(json.dumps(result, indent=2, default=str))
    print("=" * 80)
    return 0 if result.get("statusCode") == 200 else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
