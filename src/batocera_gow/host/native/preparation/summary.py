"""Shareable preparation projections without private ownership or stream bytes."""

import string
from collections.abc import Mapping

from batocera_gow.common.records import record

_IMAGE_ID_LENGTH = 71


_CASE_ID_LENGTH = 96


_PUBLIC_CASE_ID_ALPHABET = string.digits + string.ascii_lowercase + "-"


_MAX_ERRNO = 4095


def _preparation_error_summary(value: object) -> dict[str, object]:
    """Expose typed outcomes, never original messages or private encoded streams."""
    source = record(value) if isinstance(value, dict) else {}
    facts = record(source.get("facts")) if isinstance(source.get("facts"), dict) else {}
    nested = (
        record(facts.get("failure")) if isinstance(facts.get("failure"), dict) else {}
    )
    classes = {
        "NativeError",
        "ImageDeliveryError",
        "StorageAdmissionError",
        "ProcessBoundaryError",
        "OSError",
        "PermissionError",
        "FileNotFoundError",
        "BrokenPipeError",
        "BlockingIOError",
        "TimeoutExpired",
        "CalledProcessError",
        "ValueError",
        "JSONDecodeError",
        "RuntimeError",
        "InterruptedError",
        "KeyboardInterrupt",
        "SystemExit",
    }
    kind = source.get("class", nested.get("class"))
    result: dict[str, object] = {
        "class": kind if isinstance(kind, str) and kind in classes else "other"
    }
    operation = facts.get("operation", source.get("operation"))
    if isinstance(operation, str) and operation in {
        "save-compress-ssh-load",
        "ssh-load",
        "storage-admission",
        "observe-storage",
    }:
        result["operation"] = operation
    reason = facts.get("reason")
    if isinstance(reason, str) and reason in {
        "bytes-insufficient",
        "inodes-insufficient",
        "allowance-unknown",
        "memory-insufficient",
    }:
        result["reason"] = reason
    error_number = source.get("errno", nested.get("errno"))
    if type(error_number) is int and 1 <= error_number <= _MAX_ERRNO:
        result["errno"] = error_number
    return result


def _preparation_pipeline_summary(value: object) -> dict[str, object]:
    """Retain only numerical byte/exit facts and independently observed closures."""
    source = record(value) if isinstance(value, dict) else {}
    result: dict[str, object] = {}
    for key in (
        "raw_bytes",
        "wire_bytes",
        "wire_bytes_sent",
        "save_exit",
        "ssh_exit",
        "load_exit",
    ):
        observed = source.get(key)
        if type(observed) is int or (
            key.endswith("_exit") and key in source and observed is None
        ):
            result[key] = observed
    for key in (
        "stdin_eof",
        "stdin_closed",
        "stdout_eof",
        "stderr_eof",
        "stdout_truncated",
        "stderr_truncated",
        "save_stdout_eof",
        "save_stderr_eof",
        "ssh_stdout_eof",
        "ssh_stderr_eof",
        "save_stderr_truncated",
        "ssh_stdout_truncated",
        "ssh_stderr_truncated",
        "save_completed",
        "save_descendants_settled",
        "ssh_descendants_settled",
        "load_descendants_settled",
    ):
        if type(source.get(key)) is bool:
            result[key] = source[key]
    if isinstance(source.get("failure"), dict):
        result["failure"] = _preparation_error_summary(source["failure"])
    if isinstance(source.get("cleanup_failures"), list):
        result["cleanup_failed"] = bool(source["cleanup_failures"])
    if "cleanup_failure" in source:
        result["cleanup_failed"] = True
    return result


def _preparation_transfer_summary(transfer: Mapping[str, object]) -> dict[str, object]:
    """Allowlist allocation and cleanup facts without private ownership pins."""
    public_transfer: dict[str, object] = {}
    case_id = transfer.get("case_id")
    if (
        isinstance(case_id, str)
        and len(case_id) <= _CASE_ID_LENGTH
        and all(c in _PUBLIC_CASE_ID_ALPHABET for c in case_id)
    ):
        public_transfer["case_id"] = case_id
    for key in ("cleanup_complete", "state_cleanup_complete"):
        if type(transfer.get(key)) is bool:
            public_transfer[key] = transfer[key]
    public_transfer["allocation_observed"] = transfer.get("pin") is not None
    if transfer.get("pin") is None:
        public_transfer["pin"] = None
    if "cleanup_failure" in transfer:
        public_transfer["cleanup_failure"] = _preparation_error_summary(
            transfer["cleanup_failure"]
        )
    return public_transfer


def preparation_summary(preparation: Mapping[str, object]) -> dict[str, object]:
    """Build the shareable envelope separately from the exact owner-only record."""
    status = preparation.get("status")
    result: dict[str, object] = {
        "schema": 1,
        "status": status
        if isinstance(status, str)
        and status in {"not-run", "preparing", "passed", "failed"}
        else "unknown",
        "private_evidence": "image-preparation-private.json",
    }
    image = preparation.get("image")
    if (
        isinstance(image, str)
        and image.startswith("sha256:")
        and len(image) == _IMAGE_ID_LENGTH
        and all(c in "0123456789abcdef" for c in image[7:])
    ):
        result["image"] = image
    if type(preparation.get("reused")) is bool:
        result["reused"] = preparation["reused"]
    result["storage"] = {
        scope: "admitted" if isinstance(preparation.get(key), dict) else "not-observed"
        for scope, key in (
            ("local", "local_storage"),
            ("remote", "remote_storage"),
            ("export", "local_export_storage"),
        )
    }
    if isinstance(preparation.get("transfer"), dict):
        result["transfer"] = _preparation_transfer_summary(
            record(preparation["transfer"])
        )
    pipeline = (
        record(preparation["pipeline"])
        if isinstance(preparation.get("pipeline"), dict)
        else {}
    )
    original = (
        record(preparation["original_failure"])
        if isinstance(preparation.get("original_failure"), dict)
        else {}
    )
    failed = (
        record(original["facts"]) if isinstance(original.get("facts"), dict) else {}
    )
    local = pipeline.get("local_pipeline", failed)
    remote = pipeline.get("pipeline", failed.get("remote_failure"))
    if local or remote:
        result["pipeline"] = {
            "local": _preparation_pipeline_summary(local),
            "remote": _preparation_pipeline_summary(remote),
        }
    for key in ("original_failure", "finalization_failure"):
        if key in preparation:
            result[key] = _preparation_error_summary(preparation[key])
    return result
