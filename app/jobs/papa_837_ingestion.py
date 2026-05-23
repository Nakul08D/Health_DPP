"""
Papa 837 SFTP Ingestion Job

This module handles ingestion of Papa 837 encounter files from the
Papa SFTP server to S3.

Source: Papa SFTP — /sftp-joinpapa/healthy-mississippi/reporting-encounter/
Destination: S3 — papa/inbound/837P/input/{PAPA_B2BI_TRADING_PARTNER_ID}/{filename}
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
    PAPA_SFTP_UPLOAD_MOVE,
)

logger = setup_logging()

# ─── Constants ─────────────────────────────────────────────────────────────────
VENDOR_NAME = "papa"
SFTP_SETTINGS_KEY = "EDI_837"
PAPA_B2BI_TP_ENV = "PAPA_B2BI_TRADING_PARTNER_ID"
DEFAULT_TRADING_PARTNER_ID = "tp-papa"
LOG_PREFIX = "[PAPA_837]"


def _build_s3_prefix() -> str:
    """
    Build the S3 prefix for Papa 837 B2BI inbound path.

    Returns:
        S3 prefix string, e.g. ``papa/inbound/837P/input/tp-xxx``
    """
    tp_id = os.getenv(PAPA_B2BI_TP_ENV, DEFAULT_TRADING_PARTNER_ID)
    return f"papa/inbound/837P/input/{tp_id}"


def _is_prod_env() -> bool:
    """Return True when running in production/prod environment."""
    return os.getenv(API_ENV, "development").lower() in ("production", "prod")


def _resolve_post_upload_mode() -> bool:
    """
    Resolve post-upload archive action from constant configuration.

    Returns:
      - False : Copy uploaded file to archive path and keep source file.
      - True  : Move uploaded file to archive path (copy + delete source).
    """
    return bool(PAPA_SFTP_UPLOAD_MOVE)


def _get_sftp_client(vendor_config: dict) -> SFTPUtil:
    """
    Create an ``SFTPUtil`` instance for the Papa vendor using the standard
    ``create_sftp_client_from_vendor_config`` factory.

    Logs secret retrieval outcome and available secret fields for easier
    QA/production debugging.

    Args:
        vendor_config: Papa entry from ``VENDOR_SFTP_CONFIGS``.

    Returns:
        Connected ``SFTPUtil`` (use as context manager).
    """
    secret_name = vendor_config["secret_name"]
    logger.info("%s Fetching AWS secret '%s' …", LOG_PREFIX, secret_name)

    sm = SecretsManagerUtils()
    secrets = sm.get_secret(secret_name)

    # ── Validate secret retrieval ────────────────────────────────────────────
    if not secrets:
        logger.error(
            "%s [FAIL] Secret '%s' returned empty/None — "
            "ensure the secret exists in this AWS account/region.",
            LOG_PREFIX, secret_name,
        )
        raise SFTPError(f"Failed to retrieve secrets for '{secret_name}' (empty response).")

    if isinstance(secrets, dict) and secrets.get("error"):
        logger.error(
            "%s [FAIL] Secret '%s' retrieval error: %s — "
            "check IAM permissions and that the secret exists in the current environment.",
            LOG_PREFIX, secret_name, secrets["error"],
        )
        raise SFTPError(f"Failed to retrieve secrets for '{secret_name}': {secrets['error']}")

    available_fields = list(secrets.keys()) if isinstance(secrets, dict) else []
    logger.info(
        "%s [OK]   Secret '%s' retrieved. Available fields: %s",
        LOG_PREFIX, secret_name, available_fields,
    )

    return create_sftp_client_from_vendor_config(vendor_config, secrets)


def _resolve_remote_path(vendor_config: dict) -> str:
    """
    Determine the SFTP remote directory based on the current environment.

    Uses the ``EDI_837`` sub-key inside the Papa ``sftp_settings``.

    Returns:
        Absolute SFTP path (without trailing slash).

    Raises:
        ValueError: If the path cannot be resolved from configuration.
    """
    sftp_settings = vendor_config.get("sftp_settings", {})
    edi_837_settings = sftp_settings.get(SFTP_SETTINGS_KEY, {})

    env = os.getenv(API_ENV, "development")
    is_prod = _is_prod_env()

    remote_path = (
        edi_837_settings.get("remote_directory_prod")
        if is_prod
        else edi_837_settings.get("remote_directory")
    )

    if not remote_path:
        raise ValueError(
            f"No remote directory configured for {VENDOR_NAME}/{SFTP_SETTINGS_KEY} "
            f"(env={env})"
        )
    return remote_path.rstrip("/")


def _resolve_archive_remote_path(vendor_config: dict) -> str:
    """
    Resolve the Papa 837 archive path based on current environment.

    Uses ``remote_directory_archive`` (non-prod) or
    ``remote_directory_prod_archive`` (prod).
    """
    sftp_settings = vendor_config.get("sftp_settings", {})
    edi_837_settings = sftp_settings.get(SFTP_SETTINGS_KEY, {})

    env = os.getenv(API_ENV, "development")
    archive_path = (
        edi_837_settings.get("remote_directory_prod_archive")
        if _is_prod_env()
        else edi_837_settings.get("remote_directory_archive")
    )
    if not archive_path:
        raise ValueError(
            f"No archive remote directory configured for {VENDOR_NAME}/{SFTP_SETTINGS_KEY} "
            f"(env={env})"
        )
    return archive_path.rstrip("/")


def _list_remote_files(sftp: SFTPUtil, remote_path: str) -> List[str]:
    """
    List non-directory files in *remote_path* via ``SFTPUtil.list_files``.

    Returns:
        Sorted list of filenames.
    """
    logger.info("%s Listing SFTP remote path: %s", LOG_PREFIX, remote_path)
    entries = sftp.list_files(remote_path)
    filenames = sorted(
        e["name"] for e in entries if not e.get("is_directory", False)
    )
    dir_count = sum(1 for e in entries if e.get("is_directory", False))
    logger.info(
        "%s SFTP listing complete — %d file(s) and %d sub-directory(ies) found in '%s'.",
        LOG_PREFIX, len(filenames), dir_count, remote_path,
    )
    if filenames:
        for idx, fn in enumerate(filenames, 1):
            logger.info("%s   [%03d] %s", LOG_PREFIX, idx, fn)
    else:
        logger.warning("%s No files found in remote path '%s'.", LOG_PREFIX, remote_path)
    return filenames


def _filter_existing(
    filenames: List[str], s3_utils: S3Utils, s3_prefix: str
) -> List[str]:
    """
    Backward-compatible helper that returns only files not present in S3.

    For richer behavior (including duplicate archive retries), use
    ``_classify_by_s3_presence``.
    """
    new_files, _duplicates = _classify_by_s3_presence(filenames, s3_utils, s3_prefix)
    return new_files


def _classify_by_s3_presence(
    filenames: List[str], s3_utils: S3Utils, s3_prefix: str
) -> Tuple[List[str], List[str]]:
    """
    Split filenames into (new_files, duplicate_files) based on S3 key existence.

    Best-effort: on any S3 check error the file is treated as new to avoid silent
    data loss.
    """
    logger.info(
        "%s Checking %d SFTP file(s) against S3 prefix '%s' …",
        LOG_PREFIX, len(filenames), s3_prefix,
    )
    new_files: List[str] = []
    duplicate_files: List[str] = []

    for name in filenames:
        try:
            key = f"{s3_prefix}/{name}"
            if s3_utils.bucket_name and s3_utils.object_exists(key):
                logger.warning(
                    "%s [DUPLICATE] '%s' already exists in S3 at s3://%s/%s — upload skipped, archive retry eligible.",
                    LOG_PREFIX, name, s3_utils.bucket_name, key,
                )
                duplicate_files.append(name)
                continue
            logger.info(
                "%s [NEW]       '%s' not yet in S3 — queued for upload.",
                LOG_PREFIX, name,
            )
        except Exception:
            logger.warning(
                "%s [WARN]      S3 existence check failed for '%s' — treating as new file.",
                LOG_PREFIX, name, exc_info=True,
            )
        new_files.append(name)

    logger.info(
        "%s S3 duplicate check complete: %d new file(s), %d duplicate(s).",
        LOG_PREFIX, len(new_files), len(duplicate_files),
    )
    return new_files, duplicate_files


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
        logger.info("%s Uploaded %s -> s3://.../%s", LOG_PREFIX, filename, s3_key)
        return filename, True, None
    except Exception as exc:
        logger.error("%s Failed to transfer %s: %s", LOG_PREFIX, filename, exc)
        return filename, False, str(exc)


def _archive_remote_file(
    sftp: SFTPUtil,
    remote_path: str,
    archive_path: str,
    filename: str,
    post_upload_mode: bool,
) -> None:
    """Copy uploaded file to archive and optionally delete source file."""
    source_path = f"{remote_path}/{filename}"
    archive_file_path = f"{archive_path}/{filename}"

    sftp._ensure_connected()
    sftp.create_directory(archive_path)

    # SFTP does not provide universal server-side copy, so stream file content.
    with sftp._sftp_client.open(source_path, "rb") as src_file:
        with sftp._sftp_client.open(archive_file_path, "wb") as dst_file:
            while True:
                chunk = src_file.read(65536)
                if not chunk:
                    break
                dst_file.write(chunk)

    if post_upload_mode:
        sftp.delete_file(source_path)
        logger.info(
            "%s Archived and moved %s -> %s",
            LOG_PREFIX,
            source_path,
            archive_file_path,
        )
    else:
        logger.info(
            "%s Archived by copy %s -> %s",
            LOG_PREFIX,
            source_path,
            archive_file_path,
        )


def _rollback_uploaded_s3_object(s3_utils: S3Utils, s3_key: str) -> Optional[str]:
    """Best-effort rollback of a just-uploaded S3 object."""
    if not s3_utils.bucket_name:
        msg = "S3 rollback skipped: bucket name is not configured"
        logger.warning("%s %s", LOG_PREFIX, msg)
        return msg

    try:
        s3_utils.s3_client.delete_object(Bucket=s3_utils.bucket_name, Key=s3_key)
        logger.info(
            "%s Rolled back uploaded S3 object s3://%s/%s",
            LOG_PREFIX,
            s3_utils.bucket_name,
            s3_key,
        )
        return None
    except Exception as exc:
        msg = f"S3 rollback failed for s3://{s3_utils.bucket_name}/{s3_key}: {exc}"
        logger.error("%s %s", LOG_PREFIX, msg)
        return msg


def _transfer_one_file(
    vendor_config: dict,
    remote_path: str,
    archive_path: str,
    post_upload_mode: bool,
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
            _, ok, msg = _transfer_file(sftp, remote_path, filename, s3_utils, s3_prefix)
            if not ok:
                return filename, False, msg
            try:
                _archive_remote_file(
                    sftp=sftp,
                    remote_path=remote_path,
                    archive_path=archive_path,
                    filename=filename,
                    post_upload_mode=post_upload_mode,
                )
            except Exception as archive_exc:
                s3_key = f"{s3_prefix}/{filename}"
                rollback_error = _rollback_uploaded_s3_object(s3_utils, s3_key)
                err = (
                    f"Uploaded to S3 but failed to archive '{filename}' "
                    f"to '{archive_path}' with move_after_archive={post_upload_mode}: {archive_exc}"
                )
                if rollback_error:
                    err = f"{err}; {rollback_error}"
                logger.error("%s %s", LOG_PREFIX, err)
                return filename, False, err

            return filename, True, None
    except Exception as exc:
        return filename, False, str(exc)


def _collect_transfer_results(futures_map) -> Tuple[List[str], List[Tuple[str, str]]]:
    """Collect transfer outcomes from completed futures."""
    successes: List[str] = []
    failures: List[Tuple[str, str]] = []

    for fut in as_completed(futures_map):
        filename = futures_map[fut]
        try:
            _, ok, msg = fut.result()
        except Exception as exc:
            ok, msg = False, str(exc)

        if ok:
            successes.append(filename)
        else:
            failures.append((filename, msg))

    return successes, failures


def _archive_one_file(
    vendor_config: dict,
    remote_path: str,
    archive_path: str,
    post_upload_mode: bool,
    filename: str,
) -> Tuple[str, bool, Optional[str]]:
    """Archive a single file already present in S3 (no upload attempt)."""
    try:
        sftp = _get_sftp_client(vendor_config)
        with sftp:
            _archive_remote_file(
                sftp=sftp,
                remote_path=remote_path,
                archive_path=archive_path,
                filename=filename,
                post_upload_mode=post_upload_mode,
            )
        return filename, True, None
    except Exception as exc:
        err = f"Failed to archive duplicate '{filename}': {exc}"
        logger.error("%s %s", LOG_PREFIX, err)
        return filename, False, err


def _archive_duplicate_files(
    vendor_config: dict,
    remote_path: str,
    archive_path: str,
    post_upload_mode: bool,
    duplicate_filenames: List[str],
) -> Tuple[List[str], List[Tuple[str, str]]]:
    """Archive/move duplicate files so archive failures are retried on later runs."""
    if not duplicate_filenames:
        return [], []

    max_workers = min(MAX_THREAD_WORKERS, len(duplicate_filenames))
    logger.info(
        "%s Archiving %d duplicate file(s) already present in S3 (workers=%d)",
        LOG_PREFIX, len(duplicate_filenames), max_workers,
    )

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(
                _archive_one_file,
                vendor_config,
                remote_path,
                archive_path,
                post_upload_mode,
                fn,
            ): fn
            for fn in duplicate_filenames
        }
        return _collect_transfer_results(futures)


def process_papa_837_files() -> Dict:
    """
    Pull all 837 files from Papa SFTP and upload them to S3.

    Returns:
        ``{"statusCode": 200|400|500, "body": ...}``
    """
    start = time.time()

    # ── Configuration ──────────────────────────────────────────────────────
    vendor_config = get_vendor_sftp_config(VENDOR_NAME)
    if not vendor_config:
        logger.error("%s No vendor configuration found for '%s'.", LOG_PREFIX, VENDOR_NAME)
        return {"statusCode": 400, "body": f"No vendor config for {VENDOR_NAME}"}

    try:
        remote_path = _resolve_remote_path(vendor_config)
    except ValueError as exc:
        logger.error("%s Remote path resolution failed: %s", LOG_PREFIX, exc)
        return {"statusCode": 400, "body": str(exc)}

    post_upload_mode = _resolve_post_upload_mode()
    try:
        archive_path = _resolve_archive_remote_path(vendor_config)
    except ValueError as exc:
        logger.error("%s Archive path resolution failed: %s", LOG_PREFIX, exc)
        return {"statusCode": 400, "body": str(exc)}

    s3_prefix = _build_s3_prefix()
    bucket = os.getenv(ENV_S3_BUCKET, "")
    s3_utils = S3Utils(bucket)

    env = os.getenv(API_ENV, "development")
    logger.info(
        "%s ══════════════════════════════════════════════════════════",
        LOG_PREFIX,
    )
    logger.info("%s  Starting Papa 837 SFTP → S3 ingestion", LOG_PREFIX)
    logger.info("%s  Environment  : %s", LOG_PREFIX, env)
    logger.info("%s  SFTP path    : %s", LOG_PREFIX, remote_path)
    logger.info("%s  Archive path : %s", LOG_PREFIX, archive_path)
    logger.info("%s  Post-upload  : %s", LOG_PREFIX, "MOVE" if post_upload_mode else "COPY")
    logger.info("%s  S3 bucket    : %s", LOG_PREFIX, bucket or "(not set)")
    logger.info("%s  S3 prefix    : %s", LOG_PREFIX, s3_prefix)
    logger.info(
        "%s ══════════════════════════════════════════════════════════",
        LOG_PREFIX,
    )

    # ── List files ─────────────────────────────────────────────────────────
    logger.info("%s Establishing SFTP connection to retrieve file list …", LOG_PREFIX)
    try:
        sftp = _get_sftp_client(vendor_config)
    except Exception as exc:
        elapsed = time.time() - start
        logger.error(
            "%s [FAIL] SFTP connection / secret retrieval failed after %.2fs: %s",
            LOG_PREFIX, elapsed, exc,
        )
        return {
            "statusCode": 500,
            "body": f"SFTP connect failed: {exc} ({elapsed:.2f}s)",
        }

    try:
        with sftp:
            filenames = _list_remote_files(sftp, remote_path)
    except Exception as exc:
        elapsed = time.time() - start
        logger.error(
            "%s [FAIL] SFTP file listing failed after %.2fs: %s",
            LOG_PREFIX, elapsed, exc,
        )
        return {
            "statusCode": 500,
            "body": f"SFTP listing failed: {exc} ({elapsed:.2f}s)",
        }

    if not filenames:
        elapsed = time.time() - start
        logger.info(
            "%s No files found in remote path '%s' — nothing to transfer (%.2fs).",
            LOG_PREFIX, remote_path, elapsed,
        )
        return {"statusCode": 200, "body": f"No files to transfer ({elapsed:.2f}s)"}

    # ── Filter already-uploaded ────────────────────────────────────────────
    original_count = len(filenames)
    filenames, duplicate_filenames = _classify_by_s3_presence(filenames, s3_utils, s3_prefix)
    if original_count != len(filenames):
        logger.info(
            "%s After S3 duplicate filter: %d new file(s) to transfer, %d skipped.",
            LOG_PREFIX, len(filenames), original_count - len(filenames),
        )

    archived_duplicates, duplicate_archive_failures = _archive_duplicate_files(
        vendor_config=vendor_config,
        remote_path=remote_path,
        archive_path=archive_path,
        post_upload_mode=post_upload_mode,
        duplicate_filenames=duplicate_filenames,
    )

    if not filenames:
        elapsed = time.time() - start
        if duplicate_archive_failures:
            body = {
                "transferred": [],
                "archived_duplicates": archived_duplicates,
                "failed": [
                    {"file": fn, "error": msg} for fn, msg in duplicate_archive_failures
                ],
                "time": round(elapsed, 2),
            }
            logger.error("%s Completed with duplicate archive failures: %s", LOG_PREFIX, body)
            return {"statusCode": 500, "body": body}

        logger.info(
            "%s All %d SFTP file(s) already exist in S3; archived %d duplicate file(s) (%.2fs).",
            LOG_PREFIX, original_count, len(archived_duplicates), elapsed,
        )
        return {
            "statusCode": 200,
            "body": f"No new files to transfer; archived {len(archived_duplicates)} duplicate file(s) ({elapsed:.2f}s)",
        }

    # ── Transfer ───────────────────────────────────────────────────────────
    max_workers = min(MAX_THREAD_WORKERS, len(filenames))

    logger.info(
        "%s Transferring %d file(s) (workers=%d)",
        LOG_PREFIX, len(filenames), max_workers,
    )

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(
                _transfer_one_file,
                vendor_config,
                remote_path,
                archive_path,
                post_upload_mode,
                fn,
                s3_utils,
                s3_prefix,
            ): fn
            for fn in filenames
        }
        successes, failures = _collect_transfer_results(futures)

    elapsed = time.time() - start
    combined_failures = failures + duplicate_archive_failures
    if combined_failures:
        body = {
            "transferred": successes,
            "archived_duplicates": archived_duplicates,
            "failed": [
                {"file": fn, "error": msg} for fn, msg in combined_failures
            ],
            "time": round(elapsed, 2),
        }
        logger.error("%s Completed with failures: %s", LOG_PREFIX, body)
        return {"statusCode": 500, "body": body}

    msg = f"Transferred {len(successes)} file(s) in {elapsed:.2f}s"
    logger.info("%s %s", LOG_PREFIX, msg)
    return {"statusCode": 200, "body": msg}


# ─── Public entry point ───────────────────────────────────────────────────────
def run_papa_837_ingestion() -> Dict:
    """
    Execute the Papa 837 SFTP → S3 ingestion job.

    Returns:
        ``{"statusCode": 200|400|500, "body": ...}``
    """
    try:
        logger.info("%s Starting Papa 837 SFTP ingestion job", LOG_PREFIX)
        return process_papa_837_files()
    except Exception as exc:
        error = f"Unexpected error in Papa 837 ingestion: {exc}"
        logger.exception("%s %s", LOG_PREFIX, error)
        return {"statusCode": 500, "body": error}


def main():
    """CLI entry point: ``python -m app.jobs.papa_837_ingestion``"""
    import json

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    logger.info("=" * 80)
    logger.info("PAPA 837 INGESTION — Manual Execution")
    logger.info("=" * 80)

    result = run_papa_837_ingestion()
    logger.info("RESULT: %s", json.dumps(result, indent=2, default=str))
    return 0 if result.get("statusCode") == 200 else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
