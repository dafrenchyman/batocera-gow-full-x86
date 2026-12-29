"""Project existing private cleanup failures without exporting sensitive operands."""

import re
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.native.failures import MAX_CAUSES
from batocera_gow.host.output.payload_contracts import public_payload_name

_MAX_STACK_FRAMES = 32
_MAX_NAME = 96
_BOOLEAN_FACTS = (
    "timed_out",
    "settled",
    "exit_observed",
    "payload_received",
    "stdout_eof",
    "stderr_eof",
)


def _site(error: BaseException | None) -> tuple[dict[str, object] | None, bool]:
    observed: dict[str, object] | None = None
    current = error.__traceback__ if error is not None else None
    count = 0
    while current is not None:
        if count == _MAX_STACK_FRAMES:
            return observed, True
        frame = current.tb_frame
        package = frame.f_globals.get("__package__")
        if isinstance(package, str) and (
            package == "batocera_gow" or package.startswith("batocera_gow.")
        ):
            code = frame.f_code
            filename = Path(code.co_filename).name
            observed = {
                "file": filename[:_MAX_NAME],
                "function": code.co_name[:_MAX_NAME],
                "line": current.tb_lineno,
                "name_truncated": len(filename) > _MAX_NAME
                or len(code.co_name) > _MAX_NAME,
            }
        current = current.tb_next
        count += 1
    return observed, False


def _code(value: object) -> str | None:
    if (
        isinstance(value, str)
        and len(value) <= _MAX_NAME
        and re.fullmatch(r"[A-Za-z0-9_.:-]+", value)
    ):
        return value
    return None


def _saved_site(value: object) -> dict[str, object] | None:
    if not isinstance(value, Mapping):
        return None
    file, function = _code(value.get("file")), _code(value.get("function"))
    line = value.get("line")
    if file is None or function is None or type(line) is not int:
        return None
    return {
        "file": file,
        "function": function,
        "line": line,
        "name_truncated": value.get("name_truncated") is True,
    }


def _summary(
    value: Mapping[str, object], error: BaseException | None
) -> dict[str, object]:
    name, number = value.get("class"), value.get("errno")
    site, clipped = _site(error)
    if error is None:
        site = _saved_site(value.get("site"))
        clipped = value.get("site_truncated") is True
    return {
        "class": _code(name[:_MAX_NAME]) if isinstance(name, str) else None,
        "class_truncated": value.get("class_truncated") is True
        or (isinstance(name, str) and len(name) > _MAX_NAME),
        "errno": number if type(number) is int else None,
        "site": site,
        "site_observed": site is not None,
        "site_truncated": clipped,
    }


def _project_failure(
    private: Mapping[str, object], error: BaseException | None
) -> dict[str, object]:
    """Keep obtained class/errno/site facts, never messages, locals or private paths.

    Input is the existing bounded failure_record, which remains unchanged in any
    private owner journal. Missing remote or local guard facts stay unobserved.
    """
    result = {**_summary(private, error), "operation": _code(private.get("operation"))}
    current = _cause(error) if error is not None else None
    causes: list[dict[str, object]] = []
    original = private.get("causes")
    if isinstance(original, list):
        for cause in original[:MAX_CAUSES]:
            if isinstance(cause, Mapping):
                causes.append(_summary(cause, current))
                current = _cause(current) if current is not None else None
    details = private.get("details")
    observed: dict[str, object] = {}
    if isinstance(details, Mapping):
        observed.update(
            {
                key: details[key]
                for key in _BOOLEAN_FACTS
                if type(details.get(key)) is bool
            }
        )
        if type(details.get("returncode")) is int:
            observed["returncode"] = details["returncode"]
    result.update(
        causes=causes,
        cause_chain_truncated=private.get("cause_chain_truncated") is True
        or (isinstance(original, list) and len(original) > MAX_CAUSES),
        cause_chain_cycle=private.get("cause_chain_cycle") is True,
        details=observed,
        details_observed=private.get("details_observed", isinstance(details, Mapping))
        is True,
    )
    return result


def _cause(error: BaseException) -> BaseException | None:
    return error.__cause__ or (
        error.__context__ if not error.__suppress_context__ else None
    )


def public_failure(
    private: Mapping[str, object], error: BaseException
) -> dict[str, object]:
    """Keep obtained class/errno/site facts from the original exception."""
    return _project_failure(private, error)


def private_cleanup_failure(
    private: dict[str, object], error: BaseException
) -> dict[str, object]:
    """Add the observed site without discarding the original private record."""
    site, clipped = _site(error)
    private.update(site=site, site_truncated=clipped)
    return private


def _disposition(value: object) -> str | None:
    if isinstance(value, str) and value.startswith("unknown use:"):
        return "unknown-use"
    return _code(value)


def _scalar_fields(row: Mapping[str, object]) -> dict[str, object]:
    result: dict[str, object] = {
        key: _disposition(row[key])
        for key in ("status", "eligibility", "reason", "disposition", "kind", "error")
        if key in row
    }
    for key in ("available", "reconciled", "current_available", "one_current_output"):
        if key in row and (row[key] is None or type(row[key]) is bool):
            result[key] = row[key]
    for key in ("schema", "logical_size", "owned_request_count"):
        if key in row and type(row[key]) is int:
            result[key] = row[key]
    if "allocated_bytes_reclaimed" in row:
        result["allocated_bytes_reclaimed"] = None
    image = row.get("image")
    if isinstance(image, str) and re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        result["image"] = image
    directory = row.get("directory")
    if isinstance(directory, str):
        owner = Path(directory).name
        if re.fullmatch(r"[a-f0-9]{32}", owner):
            result["owner"] = owner
    return result


def cleanup_summary(row: Mapping[str, object], *, depth: int = 3) -> dict[str, object]:
    """Report decisions, never raw transport facts, errors or resource operands."""
    result = _scalar_fields(row)
    failure = row.get("failure")
    if isinstance(failure, Mapping):
        result["failure"] = _project_failure(failure, None)
    if depth <= 0:
        return result
    resources = row.get("resources")
    if isinstance(resources, list):
        result["resources"] = [
            cleanup_summary(resource, depth=depth - 1)
            for resource in resources
            if isinstance(resource, Mapping)
        ]
    if "retirement" in row:
        retirement = row["retirement"]
        result["retirement"] = (
            _scalar_fields(retirement) if isinstance(retirement, Mapping) else None
        )
    return result


def build_output_summary(row: Mapping[str, object]) -> dict[str, object]:
    """Project only the build category's top-level canonical payload names."""
    result = cleanup_summary(row)
    payloads = row.get("payloads")
    if isinstance(payloads, Mapping):
        result["payloads"] = {
            public_payload_name(name) or f"unlisted-{index}": cleanup_summary(
                payload, depth=0
            )
            for index, (name, payload) in enumerate(payloads.items(), 1)
            if isinstance(payload, Mapping)
        }
        result["current"] = public_payload_name(row.get("current"))
    return result
