"""Serve the isolated, bounded read-only proc/sys reference protocol."""

import json
import sys
import types
from collections.abc import Mapping
from pathlib import Path

# sudo -I executes this file without the checkout or installed package on sys.path.
# Install only fixed source-relative package namespaces, never caller search paths.
if __name__ == "__main__" and not __package__:
    # Reading sibling source must not create privileged bytecode in the checkout.
    sys.dont_write_bytecode = True
    source_root = Path(__file__).resolve().parents[2]
    for package_name, directory in (
        ("batocera_gow", source_root),
        ("batocera_gow.host", source_root / "host"),
        ("batocera_gow.host.output", source_root / "host/output"),
    ):
        package = types.ModuleType(package_name)
        package.__dict__["__path__"] = [str(directory)]
        package.__package__ = package_name
        sys.modules[package_name] = package

from batocera_gow.host.output.descriptor_pins import (
    MAX_RETENTION_DESCRIPTORS,
    RETENTION_BUNDLE_SIZE,
    RETENTION_PROTOCOL_VERSION,
    caller_ancestors,
    validate_descriptor_pins,
    validate_retention_bundle,
)
from batocera_gow.host.output.local_references import scan_local
from batocera_gow.host.output.reference_matches import ReferenceMatches
from batocera_gow.host.output.visibility import ReferenceVisibilityError

PROTOCOL_VERSION = 1
_MAX_HELPER_REQUEST_BYTES = 64 * 1024


def _helper_request(
    request: object,
) -> tuple[Path, list[Path], Path, Path, list[Mapping[str, object]]]:
    if (
        not isinstance(request, dict)
        or type(request.get("version")) is not int
        or not (
            (
                request.get("version") == PROTOCOL_VERSION
                and set(request)
                == {"version", "root", "candidates", "proc_root", "sys_root"}
            )
            or (
                request.get("version") == RETENTION_PROTOCOL_VERSION
                and set(request)
                == {
                    "version",
                    "root",
                    "candidates",
                    "proc_root",
                    "sys_root",
                    "retention_pins",
                }
                and bool(request.get("retention_pins"))
            )
        )
    ):
        operation = "invalid visibility request"
        raise ReferenceVisibilityError(operation)
    root = request["root"]
    candidates = request["candidates"]
    proc = request["proc_root"]
    system = request["sys_root"]
    if (
        not isinstance(root, str)
        or not isinstance(proc, str)
        or not isinstance(system, str)
    ):
        operation = "invalid visibility request"
        raise ReferenceVisibilityError(operation)
    if not isinstance(candidates, list) or any(
        not isinstance(path, str) for path in candidates
    ):
        operation = "invalid visibility request"
        raise ReferenceVisibilityError(operation)
    paths = [Path(path) for path in candidates if isinstance(path, str)]
    raw_pins = request.get("retention_pins", [])
    if not isinstance(raw_pins, list) or len(raw_pins) > MAX_RETENTION_DESCRIPTORS:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    pins: list[Mapping[str, object]] = []
    ancestors = caller_ancestors() if raw_pins else set()
    for value in raw_pins:
        if (
            not isinstance(value, dict)
            or set(value)
            != {
                "pid",
                "descriptor",
                "start_ticks",
                "boot_id",
                "pid_namespace",
                "device",
                "inode",
                "reference",
                "uid",
            }
            or type(value.get("pid")) is not int
            or value["pid"] not in ancestors
        ):
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        pins.append(value)
    validate_descriptor_pins(pins)
    if pins and Path(str(pins[0].get("reference"))) not in {
        path.absolute() for path in paths
    }:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    validate_retention_bundle(pins)
    for start in range(RETENTION_BUNDLE_SIZE, len(pins), RETENTION_BUNDLE_SIZE):
        reference = Path(str(pins[start].get("reference")))
        if reference not in {path.absolute() for path in paths} and any(
            reference.is_relative_to(path.absolute()) for path in paths
        ):
            operation = "active retained consumer descriptor"
            raise ReferenceVisibilityError(operation)
    return Path(root), paths, Path(proc), Path(system), pins


def _read_helper_request() -> tuple[
    Path, list[Path], Path, Path, list[Mapping[str, object]]
]:
    request = sys.stdin.read(_MAX_HELPER_REQUEST_BYTES + 1)
    if len(request) > _MAX_HELPER_REQUEST_BYTES:
        operation = "invalid visibility request"
        raise ReferenceVisibilityError(operation)
    return _helper_request(json.loads(request))


def _helper_main() -> int:
    """Serve one versioned JSON request, scanning proc/sys without Docker."""
    protocol = PROTOCOL_VERSION
    try:
        root, paths, proc, system, pins = _read_helper_request()
        protocol = RETENTION_PROTOCOL_VERSION if pins else PROTOCOL_VERSION
        matches = ReferenceMatches(root=root, candidates=paths, retention_pins=pins)
        scan_local(matches, proc, system)
        validate_descriptor_pins(pins)
        validate_retention_bundle(pins)
        response: dict[str, object] = {
            "version": protocol,
            "protected": [
                {"index": index, "reason": matches.protected[path]}
                for index, path in enumerate(paths)
                if path in matches.protected
            ],
            "unknown": None,
        }
    except ReferenceVisibilityError as error:
        response = {
            "version": protocol,
            "protected": [],
            "unknown": error.operation,
        }
    except (ValueError, OSError, RuntimeError):
        response = {
            "version": protocol,
            "protected": [],
            "unknown": "process/mount/loop visibility incomplete",
        }
    json.dump(response, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] != ["--scan"]:
        raise SystemExit(2)
    raise SystemExit(_helper_main())
