"""Ephemeral stdlib-only native test operations, delivered over SSH stdin.

No request, API response, configuration or environment dump is saved remotely.
Importing this module has no effects. The host owns sequencing and deadlines;
each invocation independently validates identities before an owned effect.
"""

import base64
import fcntl
import json
import math
import os
import re
import select
import shutil
import signal
import stat
import subprocess
import sys
import time
import tomllib
import zlib
from collections import Counter
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, suppress
from io import BufferedReader
from itertools import chain, zip_longest
from pathlib import Path
from types import FrameType
from typing import IO

from batocera_gow.host.audio_health import (
    AudioObservationError,
    discover_audio,
    pulse_module_withdrawal_preserves_protected,
    require_service_health,
)
from batocera_gow.host.cleanup_target import DockerResources
from batocera_gow.host.development_remote import (
    SnapshotUpload,
    admit_snapshot_mounts,
    bind_sources,
)
from batocera_gow.host.native_image_archive import (
    PARSER_MEMORY_BYTES,
    ImageArchive,
    image_byte_limit,
    image_entry_limit,
)
from batocera_gow.host.output_references import (
    ReferenceVisibilityError,
    RetentionReferenceMatches,
    container_bind_sources,
    parse_mountinfo,
    scan_local,
)
from batocera_gow.host.parent_input_remote import ParentOperationError, supervise
from batocera_gow.host.qualification_process import (
    OwnedCommand,
    ProcessBoundaryError,
    process_start_ticks,
)
from batocera_gow.host.renderer_provider_remote import (
    MAX_PROVIDER_ACTOR_BYTES,
    PROVIDER_ACTOR_FILE,
    observe_provider,
    provider_preflight,
)
from batocera_gow.runtime.diagnostics.renderer_provider_contract import ProviderError
from batocera_gow.runtime.integration_cases import (
    NATIVE_REPLAY_RECORD,
    CaseDefinition,
    get_case,
    native_session_command,
)
from batocera_gow.runtime.selection import ImageSelection

LINUX_MAX_ERRNO = 4095
ASCII_SPACE = 32
MAX_PROCESS_ID = (1 << 31) - 1
MAX_USER_ID = (1 << 32) - 2
PRIVATE_FILE_MODE = 0o600
PROCESS_TABLE_COLUMNS = 4
SCRIPT_ACTION_INDEX = 2
MOUNTINFO_PREFIX_FIELDS = 6
DEVICE_TABLE_COLUMNS = 2
INPUT_DEVICE_MAJOR = 13
MAX_INIT_COMMAND_BYTES = 4096
_RAW_TRANSPORT_INIT_COMMAND = [
    "/usr/bin/python3",
    "/opt/gow-full-x86/transport_probe.py",
]
_RAW_NATIVE_INIT_COMMANDS = (
    ["/opt/gow-full-x86/frontend.sh"],
    _RAW_TRANSPORT_INIT_COMMAND,
    ["/usr/bin/python3", "/opt/gow-full-x86/emulator_probe.py"],
)
MAX_TRANSPORT_STDERR_BYTES = 65536
_CURL_HTTP_ERROR = 22
_LOBBY_STOP_STATUS = "\nGOW_STOP_HTTP_STATUS="
_MAX_LOBBY_STOP_RESPONSE_BYTES = 65536
PROC_START_FIELD = 19
MAX_IMAGE_BYTES = 32 * 1024**3
STORAGE_RESERVE_BYTES = 4 * 1024**3
STORAGE_RESERVE_INODES = 4096
IMAGE_BUFFER_BYTES = 1024**2
_IMAGE_STREAM_ENTERED = "image-stream-entered.json"
_IMAGE_STREAM_SETTLED = "image-stream-settled.json"
_IMAGE_STREAM_SETTLED_BYTES = 512 * 1024
MOUNTINFO_BACKEND_FIELDS = 3
UNIX_SOCKET_FIELDS = 8
PROCESS_CREDENTIAL_FIELDS = 4
_LOCAL_STORAGE_SECONDS = 15
_MAX_ERROR_CHAIN = 9
_PRIVATE_ERROR_OUTPUT_BYTES = 65536
_MAX_DEADLINE_FRAMES = 8
_RETENTION_PIN_FIELDS = 5
_PRIVATE_DIRECTORY_MODE = 0o700
_MAX_RETENTION_RESOURCES = 64
_MAX_RETENTION_ID_CHARS = 128
_MAX_DEVELOPMENT_MOUNTS = 128
_SNAPSHOT_LAYOUT_PARENTS = 3
_MAX_PARENT_CASES = 12
_MAX_RETENTION_PATH_CHARS = 4096
_MAX_RETENTION_TARGET_CHARS = 255
_MAX_RETENTION_LOBBIES = 4096
_MAX_RETENTION_LOBBY_NAME_CHARS = 256
_SYSTEM_MEMORY_BYTES = 4 * 1024**3
_SYSTEM_NANO_CPUS = 2_000_000_000
_SYSTEM_PROCESS_LIMIT = 512
STOCK_GAME_RECEIPT_CASES = (
    "mrboom-mrboom",
    "psx-duckstation",
    "psx-duckstation-vulkan",
    "xbox360-xenia-canary",
    "xbox-xemu",
)


def required_stock_game_receipt_phases(
    definition: CaseDefinition, probe: Mapping[str, object]
) -> tuple[str, ...]:
    """Require callbacks only for successful or actually reached normal exits."""
    phases = (
        ("fresh", "cold")
        if definition.legacy_name == "xbox360-xenia-canary"
        else ("fresh",)
    )
    if probe.get("status") not in ("failed", "skipped-no-media"):
        return phases
    sessions = probe.get("xenia_sessions")
    completed = tuple(
        phase
        for phase in phases
        if len(phases) > 1
        and isinstance(sessions, list)
        and any(
            isinstance(session, dict)
            and session.get("phase") == phase
            and session.get("cold_after_exit") is True
            for session in sessions[:2]
        )
    )
    # A refusal can kill an emulator or even send the chord early. Neither
    # demonstrates normal exit, but keep any completed earlier Canary phase.
    chord = probe.get("chord")
    termination = probe.get("termination_observation")
    if not (
        definition.control == "none"
        and isinstance(chord, dict)
        and chord.get("pressed") is True
        and chord.get("released") is True
        and isinstance(termination, dict)
    ):
        return completed
    launcher, emulator = termination.get("launcher"), termination.get("emulator")
    if not (
        isinstance(launcher, dict)
        and type(launcher.get("code")) is int
        and launcher["code"] == 0
        and isinstance(emulator, dict)
        and emulator.get("live") is False
    ):
        return completed
    if not completed:
        return phases[:1]
    # A failed cold phase can still carry the previous phase's termination.
    active_launcher = probe.get("launcher_operation")
    if isinstance(active_launcher, dict) and all(
        type(launcher.get(key)) is int and active_launcher.get(key) == launcher[key]
        for key in ("pid", "start")
    ):
        return phases
    return completed


def _stock_game_receipt_failure(error: Exception) -> dict[str, object]:
    """Retain the original read or identity refusal separately from behavior."""
    return {
        "operation": "read-stock-game-stop-receipt",
        "class": type(error).__name__,
        "message": str(error),
        "errno": error.errno if isinstance(error, OSError) else None,
    }


_INVENTORY_PATH_DEPTH = 12
_INVENTORY_PATH_BYTES = 256


def _inventory_mounts_equal(before: object, after: object) -> bool:
    """Compare complete Moby inspect mount records, including duplicate counts."""
    if (
        not isinstance(before, list)
        or not isinstance(after, list)
        or len(before) != len(after)
        or not all(isinstance(mount, dict) for mount in before)
        or not all(isinstance(mount, dict) for mount in after)
    ):
        return False
    # Inspect builds this array from a Go map. Sort object keys, not nested
    # arrays, and keep scalar types distinct (e.g. false is not 0).
    return Counter(json.dumps(mount, sort_keys=True) for mount in before) == Counter(
        json.dumps(mount, sort_keys=True) for mount in after
    )


def _inventory_field_paths(
    before: object, after: object, path: tuple[str | int, ...]
) -> Iterator[tuple[str | int, ...] | None]:
    """Locate changed JSON fields, keeping list indices and literal object keys."""
    if before == after:
        return
    if len(path) == _INVENTORY_PATH_DEPTH:
        yield None
    elif isinstance(before, dict) and isinstance(after, dict):
        for key, value in before.items():
            if key in after:
                yield from _inventory_field_paths(value, after[key], (*path, key))
            else:
                yield (*path, key)
        for key in after:
            if key not in before:
                yield (*path, key)
    elif isinstance(before, list) and isinstance(after, list):
        pairs = zip_longest(before, after, fillvalue=object())
        for index, (left, right) in enumerate(pairs):
            yield from _inventory_field_paths(left, right, (*path, index))
    else:
        yield path


def _inventory_row_paths(
    before: dict[str, object], after: dict[str, object]
) -> Iterator[tuple[str | int, ...] | None]:
    """Locate changed fields without assigning unstable indices to inspect mounts."""
    if not _inventory_mounts_equal(before.get("Mounts"), after.get("Mounts")):
        yield ("Mounts",)
    for key, value in before.items():
        if key == "Mounts":
            continue
        if key in after:
            yield from _inventory_field_paths(value, after[key], (key,))
        else:
            yield (key,)
    for key in after:
        if key not in before and key != "Mounts":
            yield (key,)


def _inventory_difference(
    before: list[dict[str, object]], after: list[dict[str, object]]
) -> dict[str, object]:
    """Describe the strict comparison without copying any inspected field values."""
    opening = {text(row["Id"]): row for row in before}
    closing = {text(row["Id"]): row for row in after}
    missing = [identifier for identifier in opening if identifier not in closing]
    added = [identifier for identifier in closing if identifier not in opening]
    common_open = [identifier for identifier in opening if identifier in closing]
    common_close = [identifier for identifier in closing if identifier in opening]
    row_limit = 16
    path_limit = 8
    truncated = max(len(missing), len(added)) > row_limit
    changed: list[dict[str, object]] = []
    for identifier in common_open:
        field_paths = _inventory_row_paths(opening[identifier], closing[identifier])
        first = next(field_paths, ())
        if first == ():
            continue
        if len(changed) == row_limit:
            truncated = True
            break
        paths = []
        for index, path in enumerate(chain((first,), field_paths)):
            if index == path_limit:
                truncated = True
                break
            if (
                path is None
                or any(
                    isinstance(part, str) and len(part) > _INVENTORY_PATH_BYTES
                    for part in path
                )
                or len(json.dumps(path)) > _INVENTORY_PATH_BYTES
            ):
                truncated = True
            else:
                paths.append(path)
        changed.append({"id": identifier, "field_paths": paths})
    return {
        "missing": missing[:row_limit],
        "added": added[:row_limit],
        "changed": changed,
        "order_changed": common_open != common_close,
        "truncated": truncated,
    }


class NativeError(RuntimeError):
    """A prerequisite, observation or owned operation failed closed."""


class ImageDeliveryError(NativeError):
    """Retain bounded private pipeline facts independently of cleanup failures."""

    def __init__(self, message: str, facts: dict[str, object]) -> None:
        """Keep the original operation and independently observed settlement."""
        super().__init__(message)
        self.facts: dict[str, object] = facts


class StorageAdmissionError(NativeError):
    """Retain actual private capacity operands when admission refuses."""

    def __init__(self, message: str, facts: dict[str, object]) -> None:
        """Keep phase, consuming storage and expected/observed allowance."""
        super().__init__(message)
        self.facts: dict[str, object] = facts


OPERATION_FAILURES = {
    "Remote image load settlement is unknown; retain owned state": (
        "image-load-settlement-unknown"
    ),
    "Remote image load settlement is unresolved; retain owned state": (
        "image-load-settlement-unresolved"
    ),
    "Image transfer control identity changed": "image-transfer-control-changed",
    "Container may still use disposable state": "state-consumer-present",
    "External operation failed: docker": "docker-command",
    "Bounded external operation unavailable or timed out": "external-unavailable",
    "Owned container is absent or ambiguous": "owned-container-unresolved",
    "Owned container identity mismatch": "owned-container-identity",
    "Control directory changed before lease update": "lease-control-identity",
    "Remote operation deadline expired": "deadline",
    "Native operation deadline expired": "deadline",
    "Native owned container init binding failed": "native-init-binding",
    "Native owned container init changed": "native-init-changed",
    "Legacy required hotkeys process visibility failed": "legacy-role-visibility",
    "Legacy required hotkeys process binding failed": "legacy-role-binding",
    "Legacy required hotkeys process ambiguous": "legacy-role-ambiguous",
    "Legacy required hotkeys process changed": "legacy-role-changed",
    "Legacy required hotkeys installed binding failed": "legacy-role-installed-binding",
}

# Only fixed messages raised by the packaged read-only inspect_runtime path.
# Unknown DiagnosticError messages must never become public diagnostics.
INSPECTION_FAILURES = {
    "Diagnostic object missing": "diagnostic-object-missing",
    "Invalid inventory inspection path": "invalid-inventory-path",
    "Installed inventory path is not a file": "inventory-path-not-file",
    "Additive package is writable or has ACLs": "package-writable-or-acl",
    "Userdata is not confined to the native disposable home": "userdata-not-confined",
    "App real/effective/saved identity differs": "app-identity-mismatch",
    "Capability-free non-root app ancestry not observed": "app-ancestry-missing",
    "Supervisor PID/app identity is not established": "supervisor-identity-missing",
    "Effective container seccomp filter missing": "seccomp-missing",
    "Native uinput device missing": "uinput-not-character-device",
    "Native app cannot read/write uinput": "app-uinput-access",
    "Native final source is not unique": "native-final-source-not-unique",
    "Native display/input roots are not established": "native-roots-not-established",
    "Native process is outside owned app ancestry": "native-app-ancestry",
    "Native app retains supplementary root group": "native-root-group",
    "Native application has raw UInput node authority": "native-uinput-authority",
    "Native final event node is absent": "native-final-node-missing",
    "Native compositor has no final input descriptor": "native-final-fd-missing",
    "Native display/input root identity changed": "native-root-identity-changed",
    "Native display/input roots are no longer live": "native-roots-not-live",
    "Native application identity was not pinned": "native-app-unpinned",
    "Stock service lacks its sole retained creator": "native-creator-missing",
    "Non-service native process retained UInput": "native-creator-inherited",
    "Native app identity changed during inspection": "native-app-identity-changed",
    "Native owned init identity is not established": "native-init-identity",
    "Native owned init identity changed during inspection": "native-init-changed",
    "Native owned init source is not established": "native-init-source",
    "Native keyboard source observation refused": "native-keyboard-source",
    "Native shortcut creator observation refused": "native-shortcut-creator",
}
INSPECTION_EXCEPTION_CLASSES = (
    "OSError",
    "FileNotFoundError",
    "PermissionError",
    "NotADirectoryError",
    "IsADirectoryError",
    "ValueError",
    "TypeError",
    "KeyError",
    "RuntimeError",
    "ImportError",
    "ModuleNotFoundError",
    "SyntaxError",
    "AttributeError",
    "Exception",
)


# These are complete fixed fatal lines from the packaged startup entry points,
# not substrings of arbitrary exceptions or a general container-log sanitizer.
STARTUP_FAILURES = {
    (
        "gow-full-x86: Wolf session Pulse server, sink and source are required"
    ): "runtime-audio-contract",
    "gow-full-x86: Wolf WAYLAND_DISPLAY is missing": "runtime-wayland-display-missing",
    "gow-full-x86: Wolf XDG_RUNTIME_DIR is missing": "runtime-directory-missing",
    (
        "gow-full-x86: authenticated Xwayland readiness timed out after ten seconds"
    ): "runtime-xwayland-timeout",
    "gow-full-x86: D-Bus readiness timed out": "runtime-dbus-timeout",
    (
        "gow-full-x86: hotkeygen reload-handler readiness timed out"
    ): "runtime-hotkeys-timeout",
    (
        "gow-full-x86: required process exited: "
        "['/usr/bin/python3', '/opt/gow-full-x86/runtime.py', 'hotkeys']"
    ): "runtime-required-hotkeys-exited",
    (
        "gow-input-transport: input transport readiness timed out"
    ): "transport-readiness-timeout",
    (
        "gow-input-transport: input worker closed while application remained running"
    ): "transport-worker-closed",
}
STARTUP_ROLES = (
    "supervisor",
    "input-worker",
    "runtime-entrypoint",
    "runtime-session",
    "runtime-hotkeys",
    "runtime-frontend",
    "runtime-native-client",
    "stock-hotkeys",
    "stock-udev",
    "frontend-observer",
    "receiver-probe",
    "emulator-probe",
    "stock-launcher",
    "retroarch",
    "duckstation-qt",
    "xemu",
    "xwayland",
    "session-bus",
    "window-manager",
    "emulationstation",
)
STARTUP_OUTPUT_BYTES = 64 * 1024
STARTUP_PROCESS_LIMIT = 64
EMULATOR_BOUNDARY_FILES = (
    "emulator-before-chord.json",
    "emulator-chord-pressed.json",
    "emulator-chord-released.json",
    "emulator-launcher-exit.json",
    "emulator-failure.json",
    "emulator-cleanup-start.json",
    "emulator-cleanup-returned.json",
    "stock-launcher-operation.json",
    "observed-selection.json",
)
TRANSPORT_STDERR_FILES = tuple(
    f"native-transport-{role}-stderr.log"
    for role in ("foreground", "cover", "wayland", "x11")
)
XENIA_WINEBUS_EVIDENCE = frozenset(
    item.name
    for item in get_case("xenia/canary").evidence(
        ImageSelection("44", "v3", "stock-labwc")
    )
    if item.name.startswith("winebus-")
)
SELECTED_EVIDENCE = frozenset(
    (
        "startup.json",
        "integration-manifest.json",
        "selection.json",
        "resolution-contract.json",
        "selected.log",
        "frontend-probe.json",
        "transport-probe.json",
        "native-transport-consumers.json",
        *TRANSPORT_STDERR_FILES,
        "emulator-probe.json",
        "source-log-containment.json",
        "system-probe.json",
        "system-operations.json",
        "system-progress.jsonl",
        PROVIDER_ACTOR_FILE,
        "duckstation-source-log-private.json",
        "launcher-output-private.json",
        "retroarch-metadata-private.json",
        "duckstation-metadata-private.json",
        "xemu-metadata-private.json",
        "launcher-settlement-private.json",
        "xenia-fresh-windows-observer.json",
        "xenia-cold-windows-observer.json",
        *XENIA_WINEBUS_EVIDENCE,
        "xenia-fresh-launcher-private.json",
        "xenia-cold-launcher-private.json",
        "xenia-first-use-private.json",
        "xenia-first-use-operation.json",
        "xenia-failure-captures.json",
        "xenia-failure-log-private.json",
        "xenia-failure-setup-leaf-private.json",
        "mrboom-launcher-private.json",
        *EMULATOR_BOUNDARY_FILES,
        *(
            f"xenia-{phase}-{name}"
            for phase in ("fresh", "cold")
            for name in EMULATOR_BOUNDARY_FILES
        ),
        "frontend-ready.png",
        "frontend-returned.png",
        "frontend-keyboard-before.png",
        "frontend-keyboard-after-1.png",
        "frontend-keyboard-after-2.png",
        "frontend-failure.png",
        "retroarch-wayland.png",
        "retroarch-wayland.log",
        "retroarch-x11.png",
        "retroarch-x11.log",
        "emulator-before-exit.png",
        "emulator-failure.png",
        "emulator-failure-selected.png",
        "xenia-fresh-before-input.png",
        "xenia-fresh-after-input.png",
        "xenia-cold-before-input.png",
        "xenia-cold-after-input.png",
        "xenia-cold-emulator-before-exit.png",
        "mrboom-title.png",
        "mrboom-menu-open-1.png",
        "mrboom-menu-open-2.png",
        "mrboom-menu-closed.png",
        "receiver-failure.png",
        "stock_combo_exit_held_and_pointer_reset.png",
        "stock_context_pointer_button.png",
        "context_switch_without_shortcut_leakage.png",
        "held_graceful_source_removal_and_recreation.png",
        "stock_command_once_per_stock_release.png",
    )
)


def private_error(
    operation: str,
    error: BaseException,
    operands: dict[str, object] | None = None,
    *,
    operations: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    """Retain bounded original errors on the private SSH/evidence channel."""
    chain: list[dict[str, object]] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while (
        current is not None
        and len(chain) < _MAX_ERROR_CHAIN
        and id(current) not in seen
    ):
        seen.add(id(current))
        message = str(current)
        maximum = _PRIVATE_ERROR_OUTPUT_BYTES if not chain else 8192
        facts: dict[str, object] = {
            "class": type(current).__name__,
            "message": message[:maximum],
            "message_truncated": len(message) > maximum,
            "errno": current.errno if isinstance(current, OSError) else None,
        }
        if isinstance(current, OSError):
            facts["filename"] = (
                os.fsdecode(current.filename)[:4096]
                if current.filename is not None
                else None
            )
            facts["filename2"] = (
                os.fsdecode(current.filename2)[:4096]
                if current.filename2 is not None
                else None
            )
        if isinstance(current, ParentOperationError):
            facts["process"] = current.facts
        if isinstance(current, subprocess.CalledProcessError):
            facts["returncode"] = current.returncode
            facts["command"] = current.cmd
            for stream_name, output in (
                ("stdout", current.output),
                ("stderr", current.stderr),
            ):
                if isinstance(output, bytes):
                    facts[stream_name + "_base64"] = base64.b64encode(
                        output[:_PRIVATE_ERROR_OUTPUT_BYTES]
                    ).decode("ascii")
                    facts[stream_name + "_truncated"] = (
                        len(output) > _PRIVATE_ERROR_OUTPUT_BYTES
                    )
        chain.append(facts)
        current = current.__cause__ or (
            current.__context__ if not current.__suppress_context__ else None
        )
    result = chain[0]
    result.update(
        operation=operation,
        operands=dict(operands or {}),
        causes=chain[1:],
        cause_chain_truncated=current is not None,
        cause_chain_cycle=current is not None and id(current) in seen,
    )
    if operations:
        # Fixed handlers issue finitely many bounded command/inspection receipts.
        # Detach before cleanup can append or mutate the private journal.
        result["operations"] = json.loads(json.dumps(operations))
    return result


class InspectionError(NativeError):
    """Carry only validated inspection codes across both helper boundaries."""

    def __init__(self, failure: dict[str, object]) -> None:
        """Accept only fixed inspection categories and bounded platform errno."""
        code = failure.get("code")
        if not isinstance(code, str) or code not in (
            *INSPECTION_FAILURES.values(),
            "unknown-diagnostic",
            "os-error",
            "unexpected-exception",
            "response-too-large",
        ):
            msg = "Invalid inspection failure category"
            raise NativeError(msg)
        self.failure: dict[str, object] = {"code": code}
        message = "Packaged inspection failed: " + code
        if code in ("os-error", "unexpected-exception"):
            kind = failure.get("exception_class")
            if not isinstance(kind, str) or kind not in INSPECTION_EXCEPTION_CLASSES:
                msg = "Invalid inspection exception category"
                raise NativeError(msg)
            self.failure["exception_class"] = kind
            message += "; " + kind
            errno = failure.get("errno")
            if (
                code == "os-error"
                and type(errno) is int
                and 0 < errno <= LINUX_MAX_ERRNO
            ):
                self.failure["errno"] = errno
                message += "; errno=" + str(errno)
        super().__init__(message)


def record(value: object) -> dict[str, object]:
    """Validate an external object without admitting non-string keys."""
    if not isinstance(value, dict) or any(not isinstance(k, str) for k in value):
        msg = "Expected an object"
        raise NativeError(msg)
    return {str(k): v for k, v in value.items()}


def sequence(value: object) -> list[object]:
    """Validate an external array."""
    if not isinstance(value, list):
        msg = "Expected an array"
        raise NativeError(msg)
    return list(value)


def text(value: object) -> str:
    """Require nonempty non-control text at a request boundary."""
    if (
        not isinstance(value, str)
        or not value
        or any(ord(c) < ASCII_SPACE for c in value)
    ):
        msg = "Expected nonempty literal text"
        raise NativeError(msg)
    return value


def number(value: object) -> float:
    """Require a positive finite duration."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        msg = "Expected finite positive duration"
        raise NativeError(msg)
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        msg = "Expected finite positive duration"
        raise NativeError(msg)
    return result


def operation_failure(value: object) -> dict[str, object]:
    """Accept only fixed failure categories and numeric errno, never messages."""
    failure = record(value)
    errno_value = failure.get("errno")
    if (
        set(failure) != {"category", "code", "errno"}
        or failure["category"] not in ("native", "os", "value", "subprocess")
        or failure["code"] not in (*OPERATION_FAILURES.values(), "unclassified")
        or (
            errno_value is not None
            and (
                type(errno_value) is not int or not 1 <= errno_value <= LINUX_MAX_ERRNO
            )
        )
    ):
        msg = "Invalid delivered operation failure"
        raise NativeError(msg)
    return failure


def _startup_state(state: dict[str, object]) -> None:
    """Accept only complete fixed startup state and bounded numeric identities."""
    if set(state) != {
        "running",
        "paused",
        "restarting",
        "dead",
        "oom_killed",
        "exit_code",
        "pid",
    } or any(
        type(state.get(key)) is not bool
        for key in ("running", "paused", "restarting", "dead", "oom_killed")
    ):
        msg = "Invalid startup state observation"
        raise NativeError(msg)
    for key in ("exit_code", "pid"):
        number_value = state.get(key)
        if type(number_value) is not int or not 0 <= number_value <= MAX_PROCESS_ID:
            msg = "Invalid startup numeric state"
            raise NativeError(msg)


def _startup_roles(processes: dict[str, object]) -> None:
    """Accept only known process roles and numeric identities, never process args."""
    roles = sequence(processes["roles"])
    if len(roles) > STARTUP_PROCESS_LIMIT or (
        processes["status"] == "unavailable" and roles
    ):
        msg = "Invalid startup process count"
        raise NativeError(msg)
    for raw_role in roles:
        role = record(raw_role)
        if (
            set(role) != {"role", "pid", "parent_pid", "uid"}
            or role.get("role") not in STARTUP_ROLES
        ):
            msg = "Invalid startup process role"
            raise NativeError(msg)
        for key in ("pid", "parent_pid", "uid"):
            number_value = role.get(key)
            maximum = MAX_USER_ID if key == "uid" else MAX_PROCESS_ID
            minimum = 1 if key == "pid" else 0
            if type(number_value) is not int or not minimum <= number_value <= maximum:
                msg = "Invalid startup process identity"
                raise NativeError(msg)


def startup_observation(value: object) -> dict[str, object]:
    """Validate the entire privacy-safe startup schema before host persistence.

    Diagnostic process roles and log findings are observations, never authority
    for input or teardown. Unknown and proven-absent containers remain distinct.
    No dynamic text or unrecognized fields may cross this boundary.
    """
    observed = record(value)
    presence = observed.get("container")
    if presence in ("absent", "unknown") and set(observed) == {"container"}:
        return observed
    if presence != "present" or set(observed) != {
        "container",
        "state",
        "logs",
        "processes",
    }:
        msg = "Invalid startup observation"
        raise NativeError(msg)
    _startup_state(record(observed["state"]))
    logs, processes = record(observed["logs"]), record(observed["processes"])
    if set(logs) != {"status", "failure_codes"} or set(processes) != {
        "status",
        "roles",
    }:
        msg = "Invalid startup evidence fields"
        raise NativeError(msg)
    for source in (logs, processes):
        if source.get("status") not in ("complete", "truncated", "unavailable"):
            msg = "Invalid startup evidence availability"
            raise NativeError(msg)
    codes = sequence(logs["failure_codes"])
    if (
        len(codes) > len(STARTUP_FAILURES)
        or any(
            not isinstance(code, str) or code not in STARTUP_FAILURES.values()
            for code in codes
        )
        or len(set(codes)) != len(codes)
        or (logs["status"] == "unavailable" and codes)
    ):
        msg = "Invalid startup failure categories"
        raise NativeError(msg)
    _startup_roles(processes)
    return observed


def _startup_role(
    arguments: list[str], scripts: dict[str, str], executables: dict[str, str]
) -> str | None:
    """Classify only approved executable or exact installed script roles."""
    executable = Path(arguments[0]).name
    role = executables.get(executable)
    if re.fullmatch(r"python(?:3(?:\.(?:12|14))?)?", executable) and len(arguments) > 1:
        role = scripts.get(arguments[1])
        if len(arguments) > SCRIPT_ACTION_INDEX:
            if arguments[1] == "/opt/gow-full-x86/runtime.py" and arguments[2] in (
                "entrypoint",
                "session",
                "hotkeys",
                "frontend",
                "native-client",
            ):
                role = "runtime-" + arguments[2]
            elif arguments[1:3] == [
                "/opt/gow-full-x86/native_diagnostics.py",
                "frontend",
            ]:
                role = "frontend-observer"
    return role


def startup_processes(output: bytes, status: str) -> dict[str, object]:
    """Select only numeric identities and known roles from bounded Docker top."""
    unavailable: dict[str, object] = {"status": "unavailable", "roles": []}
    if status == "unavailable":
        return unavailable
    lines = output.decode("utf-8", errors="replace").splitlines()
    if not lines or lines[0].split() != ["PID", "PPID", "UID", "COMMAND"]:
        return unavailable
    scripts = {
        "/opt/gow-full-x86/startup.py": "supervisor",
        "/opt/gow-full-x86/input_worker.py": "input-worker",
        "/opt/gow-full-x86/transport_probe.py": "receiver-probe",
        "/opt/gow-full-x86/emulator_probe.py": "emulator-probe",
        "/opt/gow-full-x86/stock_hotkeys.py": "stock-hotkeys",
        "/opt/gow-full-x86/native_frontend.py": "frontend-observer",
        "/usr/bin/emulatorlauncher": "stock-launcher",
        "/usr/bin/batocera-launch": "stock-launcher",
    }
    executables = {
        "Xwayland": "xwayland",
        "dbus-daemon": "session-bus",
        "openbox": "window-manager",
        "labwc": "window-manager",
        "udevd": "stock-udev",
        "emulationstation": "emulationstation",
        "emulatorlauncher": "stock-launcher",
        "batocera-launch": "stock-launcher",
        "retroarch": "retroarch",
        "duckstation-qt": "duckstation-qt",
        "xemu": "xemu",
    }
    roles: list[object] = []
    for line in lines[1 : STARTUP_PROCESS_LIMIT + 1]:
        fields = line.split(None, 3)
        if len(fields) != PROCESS_TABLE_COLUMNS or any(
            re.fullmatch(r"[0-9]+", field) is None for field in fields[:3]
        ):
            return unavailable
        arguments = fields[3].split()
        if not arguments:
            return unavailable
        role = _startup_role(arguments, scripts, executables)
        if role is not None:
            roles.append(
                {
                    "role": role,
                    "pid": int(fields[0]),
                    "parent_pid": int(fields[1]),
                    "uid": int(fields[2]),
                }
            )
    return {
        "status": "truncated"
        if status == "truncated" or len(lines) > STARTUP_PROCESS_LIMIT + 1
        else "complete",
        "roles": roles,
    }


def identity(info: os.stat_result) -> list[int]:
    """Pin filesystem identity, including owner/group and file type."""
    return [
        info.st_dev,
        info.st_ino,
        stat.S_IFMT(info.st_mode),
        info.st_uid,
        info.st_gid,
    ]


def open_directory(path: Path) -> int:
    """Open every absolute component without following symlinks.

    Returns:
        An owned directory descriptor, which the caller must close.
    """
    if not path.is_absolute() or ".." in path.parts:
        msg = "Expected canonical absolute directory"
        raise NativeError(msg)
    descriptor = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor
            )
            os.close(descriptor)
            descriptor = child
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def read_at(
    directory: int,
    name: str,
    maximum: int = 16 * 1024 * 1024,
    *,
    owner: tuple[int, int] | None = None,
) -> bytes:
    """Read a bounded regular file, optionally requiring private owned evidence."""
    descriptor = os.open(
        name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
    )
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > maximum:
            msg = "Evidence is not a bounded regular file"
            raise NativeError(msg)
        if owner is not None and (
            (before.st_uid, before.st_gid) != owner
            or stat.S_IMODE(before.st_mode) != PRIVATE_FILE_MODE
            or before.st_nlink != 1
        ):
            msg = "Evidence is not an exclusively owned private file"
            raise NativeError(msg)
        chunks = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, min(remaining, 65536))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        after = os.fstat(descriptor)
        if remaining == 0 or (before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            msg = "Evidence changed during read"
            raise NativeError(msg)
        if owner is not None and (
            identity(before) != identity(after)
            or before.st_mode != after.st_mode
            or before.st_nlink != after.st_nlink
            or before.st_ctime_ns != after.st_ctime_ns
            or identity(os.stat(name, dir_fd=directory, follow_symlinks=False))
            != identity(after)
        ):
            msg = "Owned evidence identity changed during read"
            raise NativeError(msg)
        return b"".join(chunks)
    finally:
        os.close(descriptor)


def write_at(
    directory: int,
    name: str,
    data: bytes,
    mode: int = 0o600,
    *,
    owner: tuple[int, int] | None = None,
) -> None:
    """Publish a new regular file exclusively, refusing replacements."""
    descriptor = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
        mode,
        dir_fd=directory,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        if owner is not None:
            os.fchown(stream.fileno(), *owner)
            os.fchmod(stream.fileno(), mode)
        stream.flush()
        os.fsync(stream.fileno())


def image_identity(image: Mapping[str, object]) -> dict[str, object]:
    """Require the complete config and ordered uncompressed layer identities."""
    identifier = text(image.get("Id"))
    layers = [
        text(value) for value in sequence(record(image.get("RootFS")).get("Layers"))
    ]
    if (
        record(image.get("RootFS")).get("Type") != "layers"
        or re.fullmatch(r"sha256:[0-9a-f]{64}", identifier) is None
        or not layers
        or any(re.fullmatch(r"sha256:[0-9a-f]{64}", layer) is None for layer in layers)
    ):
        message = "Complete native image layer identity is unavailable"
        raise NativeError(message)
    return {
        "Id": identifier,
        "Config": record(image.get("Config")),
        "RootFS": {"Type": "layers", "Layers": layers},
        "Architecture": text(image.get("Architecture")),
        "Os": text(image.get("Os")),
    }


def storage_observation(path: Path) -> dict[str, object]:
    """Inspect an existing consuming filesystem, refusing unknown quota policy.

    Bytes and inodes use the effective writer's available allowance. Filesystems
    with quota accounting that cannot be established here refuse, never inherit
    a different mount's allowance.
    """
    canonical = path.resolve(strict=True)
    descriptor = open_directory(canonical)
    try:
        info, space = os.fstat(descriptor), os.fstatvfs(descriptor)
        candidates: list[tuple[Path, list[str], list[str]]] = []
        for line in (
            Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
        ):
            left, separator, right = line.partition(" - ")
            fields, backend = left.split(), right.split()
            if (
                not separator
                or len(fields) < MOUNTINFO_PREFIX_FIELDS
                or len(backend) < MOUNTINFO_BACKEND_FIELDS
            ):
                message = "Consuming mount identity is unknown"
                raise NativeError(message)
            mount = Path(
                re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[4])
            )
            if canonical.is_relative_to(mount):
                candidates.append((mount, fields, backend))
        if not candidates:
            message = "Consuming mount identity is unknown"
            raise NativeError(message)
        mount, fields, backend = max(candidates, key=lambda row: len(row[0].parts))
        options = set(fields[5].split(",")) | set(backend[2].split(","))
        if (
            "ro" in options
            or backend[0] not in ("ext4", "xfs", "tmpfs", "overlay")
            or any("quota" in option and option != "noquota" for option in options)
        ):
            message = "Consuming filesystem quota or write allowance is unknown"
            raise NativeError(message)
        # Overlay statvfs alone cannot establish upperdir quotas or storage identity.
        if backend[0] == "overlay":
            uppers = [
                option.removeprefix("upperdir=")
                for option in options
                if option.startswith("upperdir=")
            ]
            if len(uppers) != 1:
                message = "Consuming overlay backing is unknown"
                raise NativeError(message)
            return storage_observation(Path(uppers[0]))
        if space.f_favail <= 0 or space.f_frsize <= 0:
            message = "Consuming filesystem inode allowance is unknown"
            raise NativeError(message)
        return {
            "path": str(canonical),
            "device": info.st_dev,
            "mount_id": fields[0],
            "mount": str(mount),
            "filesystem": backend[0],
            "available_bytes": space.f_bavail * space.f_frsize,
            "available_inodes": space.f_favail,
            "allocation_unit": max(space.f_frsize, space.f_bsize),
            "quota": "not-enabled",
            "writer_uid": os.geteuid(),
            "writer_gid": os.getegid(),
        }
    finally:
        os.close(descriptor)


def _admit_memory(memory: int, memory_available: int | None, phase: str) -> int | None:
    """Admit the phase's tmpfs memory against the effective host/cgroup allowance."""
    allowance = (
        available_memory() if memory and memory_available is None else memory_available
    )
    if memory and (allowance is None or memory + STORAGE_RESERVE_BYTES > allowance):
        message = "Insufficient memory for bounded tmpfs allocation"
        raise StorageAdmissionError(
            message,
            {
                "operation": "storage-admission",
                "phase": phase,
                "reason": "memory-insufficient",
                "memory_bytes": memory,
                "available_memory": allowance,
                "reserve": STORAGE_RESERVE_BYTES,
            },
        )
    return allowance


def _storage_demands(
    observations: Mapping[str, object],
    allocations: object,
    phase: str,
) -> tuple[dict[int, tuple[int, int, dict[str, object]]], int]:
    """Group one phase's simultaneous allocations by observed filesystem."""
    memory = 0
    grouped: dict[int, tuple[int, int, dict[str, object]]] = {}
    for consumer, allocation in record(allocations).items():
        observed = record(observations.get(consumer))
        demand = record(allocation)
        memory += text_number(demand.get("memory_bytes", 0))
        units = demand.get("allocation_units", 0)
        unit = observed.get("allocation_unit")
        size, inodes = demand.get("bytes"), demand.get("inodes")
        device = observed.get("device")
        available, inode_allowance = (
            observed.get("available_bytes"),
            observed.get("available_inodes"),
        )
        if (
            type(device) is not int
            or type(size) is not int
            or size < 0
            or type(inodes) is not int
            or inodes < 0
            or type(available) is not int
            or available < 0
            or type(inode_allowance) is not int
            or inode_allowance <= 0
            or observed.get("quota") != "not-enabled"
            or type(units) is not int
            or units < 0
            or (units > 0 and (type(unit) is not int or unit <= 0))
        ):
            message = "Consuming storage allowance is unknown"
            raise StorageAdmissionError(
                message,
                {
                    "operation": "storage-admission",
                    "phase": phase,
                    "consumer": consumer,
                    "reason": "allowance-unknown",
                    "observed": observed,
                    "demand": demand,
                },
            )
        if units:
            size += units * text_number(unit)
        prior_size, prior_inodes, prior = grouped.get(device, (0, 0, observed))
        combined = dict(observed)
        combined["available_bytes"] = min(
            available, text_number(prior["available_bytes"])
        )
        combined["available_inodes"] = min(
            inode_allowance, text_number(prior["available_inodes"])
        )
        grouped[device] = (prior_size + size, prior_inodes + inodes, combined)
    return grouped, memory


def admit_storage(
    observations: Mapping[str, object],
    phases: Mapping[str, object],
    *,
    memory_available: int | None = None,
) -> dict[str, object]:
    """Admit each phase's grouped byte/inode peak, including tmpfs memory.

    Each phase maps an observed consumer name to bytes/inodes. Distinct phases
    do not coexist; allocations within a phase do. Existing reserves apply to
    each physical filesystem, not each path alias.
    """
    admitted: dict[str, object] = {}
    if memory_available is not None:
        text_number(memory_available)
    if not phases:
        message = "Storage phases are unavailable"
        raise NativeError(message)
    for phase, value in phases.items():
        if not record(value):
            message = "Storage phase has no declared allocations"
            raise NativeError(message)
        grouped, memory = _storage_demands(
            observations=observations,
            allocations=value,
            phase=phase,
        )
        for size, inodes, observed in grouped.values():
            byte_reserve = (
                0 if observed.get("filesystem") == "tmpfs" else STORAGE_RESERVE_BYTES
            )
            inode_reserve = (
                0 if observed.get("filesystem") == "tmpfs" else STORAGE_RESERVE_INODES
            )
            if size + byte_reserve > text_number(
                observed["available_bytes"]
            ) or inodes + inode_reserve > text_number(observed["available_inodes"]):
                message = "Insufficient consuming filesystem bytes or inodes"
                raise StorageAdmissionError(
                    message,
                    {
                        "operation": "storage-admission",
                        "phase": phase,
                        "observed": observed,
                        "bytes": size,
                        "inodes": inodes,
                        "byte_reserve": byte_reserve,
                        "inode_reserve": inode_reserve,
                        "reason": "bytes-insufficient"
                        if size + byte_reserve
                        > text_number(observed["available_bytes"])
                        else "inodes-insufficient",
                    },
                )
            if observed.get("filesystem") == "tmpfs":
                memory += size
        allowance = _admit_memory(
            memory=memory, memory_available=memory_available, phase=phase
        )
        admitted[phase] = {
            "filesystems": len(grouped),
            "tmpfs_bytes": memory,
            "available_memory": allowance,
        }
    return admitted


def text_number(value: object) -> int:
    """Require an observed nonnegative integer, never a truthy unknown."""
    if type(value) is not int or value < 0:
        message = "Expected a nonnegative storage integer"
        raise NativeError(message)
    return value


def available_memory(*, process: Path = Path("/proc/self")) -> int:
    """Return host memory constrained by every enclosing cgroup-v2 allowance."""
    values = [
        int(line.split()[1]) * 1024
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines()
        if line.startswith("MemAvailable:")
    ]
    if len(values) != 1:
        message = "Available tmpfs memory is unknown"
        raise NativeError(message)
    groups = (process / "cgroup").read_text(encoding="ascii").splitlines()
    unified = [line.removeprefix("0::") for line in groups if line.startswith("0::")]
    if len(unified) != 1 or ".." in Path(unified[0]).parts:
        message = "Available cgroup memory is unknown"
        raise NativeError(message)
    root = Path("/sys/fs/cgroup")
    current = root / unified[0].lstrip("/")
    while True:
        try:
            maximum = (current / "memory.max").read_text(encoding="ascii").strip()
        except FileNotFoundError:
            if current != root:
                raise
            # The real cgroup-v2 root has no configurable memory.max.
            break
        if maximum != "max":
            used = int((current / "memory.current").read_text(encoding="ascii"))
            values.append(max(0, int(maximum) - used))
        if current == root:
            break
        if not current.is_relative_to(root):
            message = "Available cgroup memory is unknown"
            raise NativeError(message)
        current = current.parent
    return min(values)


def validate_shared_root(
    root: Path,
    local_root: str,
    mounts: list[dict[str, object]],
    local_identity: list[int],
    protected: list[str],
) -> list[int]:
    """Validate actual root backing and protected overlap before any write."""
    descriptor = open_directory(root)
    try:
        info = os.fstat(descriptor)
        pin = identity(info)
        if (info.st_uid != 0 and info.st_uid != os.geteuid()) or info.st_mode & 0o022:
            msg = "Shared state root has unsafe ownership/mode"
            raise NativeError(msg)
    finally:
        os.close(descriptor)
    mapping = [
        m
        for m in mounts
        if m.get("Destination") == local_root
        and m.get("Source") == str(root)
        and m.get("Type") == "bind"
        and m.get("RW") is True
    ]
    if len(mapping) != 1 or local_identity != pin[:2]:
        msg = "Host/local Wolf shared backing is not proven"
        raise NativeError(msg)
    test_parent = root / "test-runs"
    if test_parent.resolve() != test_parent:
        msg = "Owned test-runs parent is symlinked"
        raise NativeError(msg)
    for name in protected:
        path = Path(name)
        if not path.is_absolute() or ".." in path.parts:
            msg = "Protected root is not an absolute literal"
            raise NativeError(msg)
        # Existing authorized content binds may use a host symlink. Resolve only
        # on this Docker host for overlap refusal; never mutate that target.
        canonical = path.resolve()
        if canonical.is_relative_to(test_parent) or test_parent.is_relative_to(
            canonical
        ):
            msg = "Test state overlaps protected state/content"
            raise NativeError(msg)
    return pin


def retention_target_identity() -> dict[str, str]:
    """Observe the machine separately from public SSH qualification identity."""
    directory = open_directory(Path("/etc"))
    try:
        machine = read_at(directory, "machine-id", 128).decode("ascii").strip()
    finally:
        os.close(directory)
    if re.fullmatch(r"[a-f0-9]{32}", machine) is None:
        message = "Original retention target machine identity is unavailable"
        raise NativeError(message)
    return {"machine_id": machine}


def _retention_pin(value: object, kind: int) -> list[int]:
    """Require a complete bounded original allocation identity, never a new stat."""
    if (
        not isinstance(value, list)
        or len(value) != _RETENTION_PIN_FIELDS
        or any(type(part) is not int or not 0 <= part < 2**64 for part in value)
        or value[1] == 0
        or value[2] != kind
        or value[3] > MAX_USER_ID
        or value[4] > MAX_USER_ID
    ):
        message = "Incomplete original retention allocation pin"
        raise NativeError(message)
    return value


class OwnedState:
    """One exclusively allocated home below a verified shared Wolf root."""

    def __init__(self, root: Path, run_id: str, token: str, uid: int, gid: int) -> None:
        """Bind owned identity and non-root credentials without effects."""
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{15,95}", run_id):
            msg = "Invalid native run identity"
            raise NativeError(msg)
        self.root: Path
        self.run_id: str
        self.token: str
        self.uid: int
        self.gid: int
        self.root, self.run_id, self.token = root, run_id, token
        self.uid, self.gid = uid, gid
        self.path: Path = root / "test-runs" / run_id

    def allocate(self) -> dict[str, object]:
        """Allocate exclusively and remove pinned partial state if setup fails."""
        root = open_directory(self.root)
        try:
            with suppress(FileExistsError):
                os.mkdir("test-runs", 0o711, dir_fd=root)
            parent = os.open(
                "test-runs",
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=root,
            )
            try:
                parent_info = os.fstat(parent)
                if parent_info.st_uid != os.geteuid() or parent_info.st_mode & 0o022:
                    msg = "Unsafe test-runs parent"
                    raise NativeError(msg)
                home = -1
                allocated = False
                completed = False
                try:
                    os.mkdir(self.run_id, 0o750, dir_fd=parent)
                    allocated = True
                    home = os.open(
                        self.run_id,
                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                        dir_fd=parent,
                    )
                    os.fchown(home, self.uid, self.gid)
                    write_at(home, ".native-owner", self.token.encode())
                    os.mkdir(".native-control", 0o755, dir_fd=home)
                    os.mkdir(".native-evidence", 0o700, dir_fd=home)
                    os.chown(
                        ".native-evidence",
                        self.uid,
                        self.gid,
                        dir_fd=home,
                        follow_symlinks=False,
                    )
                    result: dict[str, object] = {
                        "root": identity(os.fstat(root)),
                        "parent": identity(parent_info),
                        "home": identity(os.fstat(home)),
                        "control": identity(
                            os.stat(
                                ".native-control", dir_fd=home, follow_symlinks=False
                            )
                        ),
                        "evidence": identity(
                            os.stat(
                                ".native-evidence", dir_fd=home, follow_symlinks=False
                            )
                        ),
                        "marker": identity(
                            os.stat(".native-owner", dir_fd=home, follow_symlinks=False)
                        ),
                    }
                    completed = True
                    return result
                finally:
                    try:
                        if allocated and not completed:
                            if home < 0:
                                os.rmdir(self.run_id, dir_fd=parent)
                            elif identity(
                                os.stat(
                                    self.run_id, dir_fd=parent, follow_symlinks=False
                                )
                            ) == identity(os.fstat(home)):
                                shutil.rmtree(self.run_id, dir_fd=parent)
                            else:
                                msg = (
                                    "Partial native state identity changed "
                                    "before cleanup"
                                )
                                raise NativeError(msg)
                    finally:
                        if home >= 0:
                            os.close(home)
            finally:
                os.close(parent)
        finally:
            os.close(root)

    def _check_marker(self, home: int, pin: dict[str, object]) -> None:
        """Check the pinned home and private owner marker through one live fd."""
        if identity(os.fstat(home)) != pin.get("home"):
            msg = "Home changed while validating marker"
            raise NativeError(msg)
        if (
            identity(os.stat(".native-owner", dir_fd=home, follow_symlinks=False))
            != pin.get("marker")
            or read_at(home, ".native-owner", 4096) != self.token.encode()
        ):
            msg = "Native state marker changed"
            raise NativeError(msg)

    def checked(self, pin: dict[str, object]) -> int:
        """Revalidate the complete pinned path and ownership marker."""
        paths = (
            (self.root, "root"),
            (self.path.parent, "parent"),
            (self.path, "home"),
            (self.path / ".native-control", "control"),
            (self.path / ".native-evidence", "evidence"),
        )
        for path, key in paths:
            descriptor = open_directory(path)
            try:
                if identity(os.fstat(descriptor)) != pin.get(key):
                    message = "Native state identity changed: " + key
                    raise NativeError(message)
            finally:
                os.close(descriptor)
        home = open_directory(self.path)
        try:
            self._check_marker(home, pin)
        except BaseException:
            os.close(home)
            raise
        return home

    def checked_evidence(self, home: int, pin: dict[str, object]) -> int:
        """Open the exact allocated evidence directory beneath the checked home."""
        evidence = os.open(
            ".native-evidence",
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=home,
        )
        admitted = False
        try:
            admitted = identity(os.fstat(evidence)) == pin.get("evidence")
        finally:
            if not admitted:
                os.close(evidence)
        if not admitted:
            message = "Provider evidence allocation changed"
            raise ProviderError(message)
        return evidence

    def remove(self, pin: dict[str, object]) -> None:
        """Remove pinned state only after the caller has proved native absence."""
        for line in (
            Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
        ):
            fields = line.split()
            if len(fields) < MOUNTINFO_PREFIX_FIELDS:
                msg = "Cannot qualify cleanup mount boundaries"
                raise NativeError(msg)
            name = re.sub(
                r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), fields[4]
            )
            if Path(name).is_relative_to(self.path):
                msg = "Nested mount forbids recursive state removal"
                raise NativeError(msg)
        descriptor = self.checked(pin)
        os.close(descriptor)
        parent = open_directory(self.path.parent)
        try:
            if identity(os.fstat(parent)) != pin.get("parent"):
                msg = "Parent changed before removal"
                raise NativeError(msg)
            if identity(
                os.stat(self.run_id, dir_fd=parent, follow_symlinks=False)
            ) != pin.get("home"):
                msg = "Home replaced before removal"
                raise NativeError(msg)
            if not shutil.rmtree.avoids_symlink_attacks:
                msg = "Platform lacks descriptor-safe recursive removal"
                raise NativeError(msg)
            shutil.rmtree(self.run_id, dir_fd=parent)
        finally:
            os.close(parent)


class LocalNamespace:
    """An exclusively created root namespace, never an inferred cleanup grant."""

    def __init__(self, request: dict[str, object]) -> None:
        """Admit the exact local plan and machine before any namespace operation."""
        self.request = request
        self.value = record(request.get("local_namespace"))
        if set(self.value) != {
            "root",
            "run_id",
            "owner_token",
            "image",
            "build_id",
            "target_identity",
            "pin",
        }:
            message = "Unknown local namespace context"
            raise NativeError(message)
        self.root = Path(text(self.value.get("root")))
        self.run_id = text(self.value.get("run_id"))
        self.token = text(self.value.get("owner_token"))
        if (
            os.geteuid() != 0
            or os.getegid() != 0
            or re.fullmatch(r"[a-f0-9]{32}", self.run_id) is None
            or str(self.root) != "/tmp/gow-native-" + self.run_id  # noqa: S108 - exact owned namespace validation; original pins remain required.
            or request.get("host_root") != str(self.root)
            or re.fullmatch(r"[a-f0-9]{64}", self.token) is None
            or self.value.get("image") != request.get("image")
            or self.value.get("build_id") != request.get("build_id")
            or re.fullmatch(r"sha256:[a-f0-9]{64}", text(request.get("image"))) is None
            or re.fullmatch(r"[a-f0-9]{32}", text(request.get("build_id"))) is None
        ):
            message = "Invalid local namespace authority"
            raise NativeError(message)
        etc = open_directory(Path("/etc"))
        try:
            machine = read_at(etc, "machine-id", 128).decode("ascii").strip()
        finally:
            os.close(etc)
        expected = {"machine_id": machine}
        if (
            re.fullmatch(r"[a-f0-9]{32}", machine) is None
            or request.get("target") != "local"
            or request.get("target_identity") != expected
            or self.value.get("target_identity") != expected
        ):
            message = "Local target machine identity differs"
            raise NativeError(message)

    def marker(self) -> bytes:
        """Serialize the original plan without its subsequently observed pin."""
        return json.dumps(
            {key: value for key, value in self.value.items() if key != "pin"},
            sort_keys=True,
        ).encode()

    @staticmethod
    def pin(info: os.stat_result) -> dict[str, object]:
        """Retain the original filesystem and exact root permission identity."""
        return {
            "device": info.st_dev,
            "inode": info.st_ino,
            "uid": info.st_uid,
            "gid": info.st_gid,
            "mode": stat.S_IMODE(info.st_mode),
        }

    def saved_pin(self) -> dict[str, object]:
        """Validate the saved original namespace pin without reopening its path."""
        saved = record(self.value.get("pin"))
        marker = saved.get("marker")
        device, inode = saved.get("device"), saved.get("inode")
        if (
            set(saved) != {"device", "inode", "uid", "gid", "mode", "marker"}
            or any(
                type(saved.get(key)) is not int
                for key in ("device", "inode", "uid", "gid", "mode")
            )
            or saved["uid"] != 0
            or saved["gid"] != 0
            or saved["mode"] != _PRIVATE_DIRECTORY_MODE
            or type(device) is not int
            or type(inode) is not int
            or device < 0
            or inode <= 0
            or not isinstance(marker, list)
            or len(marker) != _RETENTION_PIN_FIELDS
            or any(type(value) is not int for value in marker)
            or marker[2:] != [stat.S_IFREG, 0, 0]
        ):
            message = "Invalid original local namespace pin"
            raise NativeError(message)
        return saved

    def _check_original(self, descriptor: int, saved: dict[str, object]) -> None:
        """Join the live root descriptor and marker to the original saved pin."""
        observed = self.pin(os.fstat(descriptor))
        if (
            observed != {key: saved.get(key) for key in observed}
            or observed["uid"] != 0
            or observed["gid"] != 0
            or observed["mode"] != _PRIVATE_DIRECTORY_MODE
        ):
            message = "Original local namespace pin changed"
            raise NativeError(message)
        marker = os.stat(
            ".native-local-owner", dir_fd=descriptor, follow_symlinks=False
        )
        if (
            identity(marker) != saved.get("marker")
            or stat.S_IMODE(marker.st_mode) != PRIVATE_FILE_MODE
            or read_at(descriptor, ".native-local-owner", 16384, owner=(0, 0))
            != self.marker()
        ):
            message = "Original local namespace owner changed"
            raise NativeError(message)

    def checked(self) -> int:
        """Check the saved original root and private owner through a live fd."""
        saved = self.saved_pin()
        descriptor = open_directory(self.root)
        try:
            self._check_original(descriptor, saved)
        except BaseException:
            os.close(descriptor)
            raise
        return descriptor

    def create(self) -> dict[str, object]:
        """Allocate only the exact unallocated plan and return durable root pins."""
        if self.value.get("pin") is not None:
            message = "Local namespace creation requires an unallocated plan"
            raise NativeError(message)
        parent = open_directory(Path("/tmp"))  # noqa: S108 - fixed namespace parent; private roots require original ownership pins.
        try:
            info = os.fstat(parent)
            if info.st_uid != 0 or not info.st_mode & stat.S_ISVTX:
                message = "Unsafe local namespace parent"
                raise NativeError(message)
            os.mkdir(self.root.name, 0o700, dir_fd=parent)
            descriptor = open_directory(self.root)
            try:
                os.fchmod(descriptor, 0o700)
                write_at(descriptor, ".native-local-owner", self.marker())
                pin = {
                    **self.pin(os.fstat(descriptor)),
                    "marker": identity(
                        os.stat(
                            ".native-local-owner",
                            dir_fd=descriptor,
                            follow_symlinks=False,
                        )
                    ),
                }
                os.fsync(descriptor)
                os.fsync(parent)
            finally:
                os.close(descriptor)
        finally:
            os.close(parent)
        return {
            "local_namespace": {**self.value, "pin": pin},
            "effective_identity": {"uid": os.geteuid(), "gid": os.getegid()},
        }

    def _require_unused(self, containers: list[dict[str, object]]) -> None:
        """Require a fresh complete bind and mount observation of this exact root."""
        self.saved_pin()
        for source in bind_sources(containers):
            if source.is_relative_to(self.root) or self.root.is_relative_to(source):
                message = "Local namespace still has a Docker bind consumer"
                raise NativeError(message)
        for line in (
            Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
        ):
            fields = line.split()
            if len(fields) < MOUNTINFO_PREFIX_FIELDS:
                message = "Local namespace mount visibility is incomplete"
                raise NativeError(message)
            mount = Path(
                re.sub(
                    r"\\([0-7]{3})",
                    lambda match: chr(int(match.group(1), 8)),
                    fields[4],
                )
            )
            if mount.is_relative_to(self.root):
                message = "Local namespace has an active mount"
                raise NativeError(message)

    def inspect(self, containers: list[dict[str, object]]) -> dict[str, object]:
        """Observe original namespace presence without allocating or removing it."""
        self.saved_pin()
        parent = open_directory(Path("/tmp"))  # noqa: S108 - fixed namespace parent; private roots require original ownership pins.
        try:
            try:
                os.stat(self.root.name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError as error:
                self._require_unused(containers)
                try:
                    os.stat(self.root.name, dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    return {
                        "present": False,
                        "non_use_verified": True,
                        "local_namespace": self.value,
                    }
                message = "Local namespace appeared during inspection"
                raise NativeError(message) from error
        finally:
            os.close(parent)
        descriptor = self.checked()
        os.close(descriptor)
        return {
            "present": True,
            "non_use_verified": False,
            "local_namespace": self.value,
        }

    def remove(self, containers: list[dict[str, object]]) -> dict[str, object]:
        """Require original authority and fresh bind/mount non-use before removal."""
        self._require_unused(containers)
        parent = open_directory(Path("/tmp"))  # noqa: S108 - fixed namespace parent; private roots require original ownership pins.
        try:
            try:
                os.stat(self.root.name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                return {
                    "removed": True,
                    "already_absent": True,
                    "non_use_verified": True,
                    "local_namespace": self.value,
                }
        finally:
            os.close(parent)
        descriptor = self.checked()
        try:
            names = set(os.listdir(descriptor))  # noqa: PTH208 - list through the checked original directory fd.
            if names - {".native-local-owner", "test-runs"}:
                message = "Unknown local namespace content prevents removal"
                raise NativeError(message)
            if "test-runs" in names:
                os.rmdir("test-runs", dir_fd=descriptor)
            os.unlink(".native-local-owner", dir_fd=descriptor)
            os.fsync(descriptor)
            parent = open_directory(Path("/tmp"))  # noqa: S108 - fixed namespace parent; private roots require original ownership pins.
            try:
                if self.pin(
                    os.stat(self.root.name, dir_fd=parent, follow_symlinks=False)
                ) != self.pin(os.fstat(descriptor)):
                    message = "Local namespace replaced before removal"
                    raise NativeError(message)
                os.rmdir(self.root.name, dir_fd=parent)
                os.fsync(parent)
            finally:
                os.close(parent)
        finally:
            os.close(descriptor)
        return {
            "removed": True,
            "non_use_verified": True,
            "local_namespace": self.value,
        }


class Operations:
    """Bounded Docker/API inspection and effects for one configured target."""

    def __init__(self, request: dict[str, object]) -> None:
        """Borrow one private request and establish its finite operation deadline."""
        self.request: dict[str, object] = request
        self.deadline: float = time.monotonic() + number(request.get("timeout"))
        self.deadline_context: dict[str, object] = {}
        image_only = (
            str(request.get("action", "")).startswith("image_")
            or request.get("action") == "retention_inspect"
        )
        self.wolf: str | None = (
            None if image_only else text(request.get("wolf_container"))
        )
        self.socket: str | None = (
            None if image_only else text(request.get("api_socket"))
        )
        self.environment: Mapping[str, str] = dict(os.environ)
        self.system_operations: list[dict[str, object]] = []

    def remaining(self) -> float:
        """Return the invocation's remaining finite call budget."""
        result = self.deadline - time.monotonic()
        if result <= 0:
            msg = "Remote operation deadline expired"
            raise NativeError(msg)
        return result

    def _command_result(
        self, argv: list[str], data: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Retain bounded output privately for exact operation-specific admission."""
        try:
            completed = subprocess.run(  # noqa: S603 - checked argv boundary; no shell and arbitrary stderr is discarded.
                argv,
                input=data,
                text=True,
                capture_output=True,
                timeout=self.remaining(),
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            msg = "Bounded external operation unavailable or timed out"
            raise NativeError(msg) from error
        if len(completed.stdout) > 24 * 1024 * 1024:
            msg = "External response exceeded limit"
            raise NativeError(msg)
        return completed

    def command(self, argv: list[str], data: str | None = None) -> str:
        """Execute argv without a shell and never expose arbitrary stderr."""
        completed = self._command_result(argv, data)
        if completed.returncode:
            message = "External operation failed: " + argv[0]
            raise NativeError(message)
        return completed.stdout

    def docker(self, *args: str) -> str:
        """Use root Docker privileges inherited from the authorized SSH entry."""
        return self.command(["docker", *args])

    def _stop_lobby_response(
        self, argv: list[str], payload: dict[str, object] | None
    ) -> dict[str, object]:
        """Distinguish only Wolf's documented missing-ID response from stop errors."""
        argv[1] = "--fail-with-body"
        argv.extend(["--write-out", _LOBBY_STOP_STATUS + "%{http_code}\n"])
        completed = self._command_result(
            argv, json.dumps(payload) if payload is not None else None
        )
        body, marker, status = completed.stdout.rpartition(_LOBBY_STOP_STATUS)
        if not marker or len(body.encode()) > _MAX_LOBBY_STOP_RESPONSE_BYTES:
            msg = "Invalid lobby stop HTTP response"
            raise NativeError(msg)
        value = record(json.loads(body))
        if (
            completed.returncode == 0
            and status == "200\n"
            and value.get("success") is True
        ):
            return value
        if (
            completed.returncode == _CURL_HTTP_ERROR
            and status == "500\n"
            and set(value) == {"success", "error"}
            and value.get("success") is False
            and value.get("error") == "Invalid lobby ID"
        ):
            return value
        msg = "External operation failed: curl"
        raise NativeError(msg)

    def api(
        self, endpoint: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        """Keep private API payloads solely in memory and stdin."""
        argv = [
            "curl",
            "--fail",
            "--silent",
            "--show-error",
            "--max-time",
            str(self.remaining()),
            "--unix-socket",
            text(self.socket),
            "http://localhost/api/v1/" + endpoint,
        ]
        if payload is not None:
            argv.extend(
                ["--header", "Content-Type: application/json", "--data-binary", "@-"]
            )
        if endpoint == "lobbies/stop":
            return self._stop_lobby_response(argv, payload)
        value = record(
            json.loads(
                self.command(argv, json.dumps(payload) if payload is not None else None)
            )
        )
        if value.get("success") is not True:
            message = "API did not confirm success: " + endpoint
            raise NativeError(message)
        return value

    def inspect_all(self) -> list[dict[str, object]]:
        """Require every listed row, except conclusively absent bound owned state."""
        ids = self.docker("ps", "-aq", "--no-trunc").split()
        if len(set(ids)) != len(ids) or any(
            re.fullmatch(r"[0-9a-f]{64}", identifier) is None for identifier in ids
        ):
            msg = "Incomplete Docker container listing"
            raise NativeError(msg)
        if not ids:
            return []
        completed = self._command_result(["docker", "inspect", *ids])
        expected = self.request.get("container_id")
        missing = completed.returncode != 0
        if missing:
            if (
                completed.returncode != 1
                or not isinstance(expected, str)
                or expected not in ids
                or self.request.get("startup_resolved") is not True
                or completed.stderr.splitlines()
                != ["Error: No such object: " + expected]
            ):
                msg = "External operation failed: docker"
                raise NativeError(msg)
            # The host only binds this ID after independent owner/image/home
            # discovery. Revalidate its pinned home/marker before using absence.
            home = self.state().checked(record(self.request.get("pin")))
            os.close(home)
        containers = [record(v) for v in sequence(json.loads(completed.stdout))]
        observed = [text(container.get("Id")) for container in containers]
        wanted = set(ids) - ({expected} if missing else set())
        if len(set(observed)) != len(observed) or set(observed) != wanted:
            msg = "Incomplete Docker container inspection"
            raise NativeError(msg)
        if missing and self.exact_container_present(text(expected)):
            msg = "Owned container absence was not confirmed"
            raise NativeError(msg)
        return containers

    def _read_startup_pipe(
        self, child: subprocess.Popen[bytes], max_lines: int
    ) -> tuple[bytes, str]:
        """Read one live pipe with finite byte, line and operation time bounds."""
        if child.stdout is None:
            msg = "Startup observation pipe unavailable"
            raise NativeError(msg)
        descriptor = child.stdout.fileno()
        os.set_blocking(descriptor, False)
        output = bytearray()
        line_count = 0
        while True:
            if not select.select([descriptor], [], [], self.remaining())[0]:
                return b"", "unavailable"
            data = os.read(
                descriptor, min(4096, STARTUP_OUTPUT_BYTES + 1 - len(output))
            )
            if not data:
                break
            output.extend(data)
            line_count += data.count(b"\n")
            if line_count > max_lines:
                return (
                    b"".join(output.splitlines(keepends=True)[:max_lines]),
                    "truncated",
                )
            if len(output) > STARTUP_OUTPUT_BYTES:
                return bytes(output[:STARTUP_OUTPUT_BYTES]), "truncated"
        if child.wait(timeout=self.remaining()):
            return b"", "unavailable"
        return bytes(output), "complete"

    def bounded_startup_output(
        self, *args: str, max_lines: int = 64
    ) -> tuple[bytes, str]:
        """Read bounded bytes/lines without persisting raw logs or process args."""
        child = None
        try:
            self.remaining()
            child = subprocess.Popen(  # noqa: S603 - maintained read-only Docker argv; never a shell.
                ["docker", *args],  # noqa: S607 - installed target Docker binary.
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            return self._read_startup_pipe(child, max_lines)
        except (NativeError, OSError, subprocess.SubprocessError):
            return b"", "unavailable"
        finally:
            if child is not None:
                if child.poll() is None:
                    child.kill()
                # Independent bounded reaping also runs after the observation's
                # own deadline. No helper child may inherit an unbounded wait.
                child.wait(timeout=1)
                if child.stdout is not None:
                    child.stdout.close()

    def observe_startup(self) -> dict[str, object]:
        """Attribute missing startup only to revalidated owned-container evidence."""
        try:
            container = self.owned_container(allow_absent=True)
        except (NativeError, OSError, ValueError):
            return {"container": "unknown"}
        if not container:
            return {"container": "absent"}
        state = record(container.get("State"))
        state_observation = {
            key: state.get(source)
            for key, source in (
                ("running", "Running"),
                ("paused", "Paused"),
                ("restarting", "Restarting"),
                ("dead", "Dead"),
                ("oom_killed", "OOMKilled"),
                ("exit_code", "ExitCode"),
                ("pid", "Pid"),
            )
        }
        identifier = text(container.get("Id"))
        raw_logs, log_status = self.bounded_startup_output(
            "logs", "--tail", "64", identifier
        )
        # Only complete exact lines qualify. A truncated final line cannot
        # fabricate a fatal message by losing its private suffix.
        lines = raw_logs.splitlines()
        if raw_logs and not raw_logs.endswith((b"\n", b"\r")):
            lines = lines[:-1]
        codes = sorted(
            {
                STARTUP_FAILURES[line]
                for raw_line in lines[:64]
                if (line := raw_line.decode("utf-8", errors="replace"))
                in STARTUP_FAILURES
            }
        )
        raw_processes, process_status = self.bounded_startup_output(
            "top", identifier, "-eo", "pid,ppid,uid,args", max_lines=65
        )
        return startup_observation(
            {
                "container": "present",
                "state": state_observation,
                "logs": {"status": log_status, "failure_codes": codes},
                "processes": startup_processes(raw_processes, process_status),
            }
        )

    def state(self) -> OwnedState:
        """Construct only the explicitly selected disposable state capability."""
        uid, gid = self.request.get("uid"), self.request.get("gid")
        if type(uid) is not int or type(gid) is not int or uid <= 0 or gid <= 0:
            msg = "Non-root app UID/GID required"
            raise NativeError(msg)
        return OwnedState(
            Path(text(self.request.get("host_root"))),
            text(self.request.get("case_id")),
            text(self.request.get("token")),
            uid,
            gid,
        )

    def exact_container_present(self, expected: str) -> bool:
        """Query all Docker states for one complete ID, never a prefix or name."""
        if re.fullmatch(r"[0-9a-f]{64}", expected) is None:
            msg = "Complete owned container ID required"
            raise NativeError(msg)
        observed = self.docker("ps", "-aq", "--no-trunc", "--filter", "id=" + expected)
        if observed == "":
            return False
        if observed not in (expected, expected + "\n"):
            msg = "Incomplete exact container presence observation"
            raise NativeError(msg)
        return True

    def completed_lease_inspection(self, expected: str) -> str | None:
        """Distinguish exact owned withdrawal from a failed Docker observation."""
        result = self._command_result(["docker", "inspect", expected])
        if result.returncode == 0:
            return result.stdout
        if (
            result.returncode != 1
            or result.stdout.strip() != "[]"
            or result.stderr.splitlines() != ["Error: No such object: " + expected]
            or self.request.get("action") != "lease"
            or self.request.get("startup_resolved") is not True
            or self.exact_container_present(expected)
        ):
            msg = "External operation failed: docker"
            raise NativeError(msg)
        home = self.state().checked(record(self.request.get("pin")))
        os.close(home)
        return None

    def owned_container(
        self, *, allow_absent: bool = False, completed_lease: bool = False
    ) -> dict[str, object]:
        """Revalidate exact Docker ID, image, marker and native home before effects."""
        expected = text(self.request.get("container_id"))
        if re.fullmatch(r"[0-9a-f]{64}", expected) is None:
            msg = "Complete owned container ID required"
            raise NativeError(msg)
        if allow_absent and not self.exact_container_present(expected):
            return {}
        if completed_lease:
            observed = self.completed_lease_inspection(expected)
            if observed is None:
                return {}
        else:
            try:
                observed = self.docker("inspect", expected)
            except NativeError:
                if allow_absent and not self.exact_container_present(expected):
                    return {}
                raise
        containers = [record(v) for v in sequence(json.loads(observed))]
        if len(containers) != 1 or containers[0].get("Id") != expected:
            msg = "Owned container is absent or ambiguous"
            raise NativeError(msg)
        container = containers[0]
        config = record(container.get("Config"))
        labels = record(config.get("Labels") or {})
        mounts = [record(v) for v in sequence(container.get("Mounts"))]
        homes = [
            v
            for v in mounts
            if str(v.get("Destination", "")).rstrip("/") == "/home/retro"
        ]
        if (
            container.get("Image") != self.request.get("image")
            or labels.get("io.gow.integration.owner") != self.request.get("token")
            or len(homes) != 1
            or homes[0].get("Source") != str(self.state().path)
        ):
            msg = "Owned container identity mismatch"
            raise NativeError(msg)
        return container

    def service_health(self, observed: list[dict[str, object]]) -> dict[str, object]:
        """Query the pinned running Wolf and its real embedded Pulse protocol."""
        wolves = [
            c
            for c in observed
            if c.get("Id") == text(self.wolf) or c.get("Name") == "/" + text(self.wolf)
        ]
        if len(wolves) != 1:
            msg = "Expected one independently observed Wolf service"
            raise NativeError(msg)
        wolf = wolves[0]
        state = record(wolf.get("State"))
        environment = sequence(record(wolf.get("Config")).get("Env"))
        env = dict(text(v).split("=", 1) for v in environment if "=" in text(v))
        local, host, _driver = self._runtime_mounts(
            env, [record(m) for m in sequence(wolf.get("Mounts"))]
        )
        identifier = text(wolf.get("Id"))
        healthy: dict[str, object] = {
            "wolf_id": identifier,
            "wolf_started": state.get("StartedAt"),
            "wolf_running": state.get("Running") is True
            and state.get("Paused") is not True
            and state.get("Restarting") is not True,
            "pulse_socket": (host / "pulse-socket").is_socket(),
        }
        healthy["pulse_audio"] = self._pulse_health(
            identifier=identifier,
            local=local,
            host=host,
            observed=observed,
        )
        return healthy

    def _pulse_health(
        self,
        *,
        identifier: str,
        local: Path,
        host: Path,
        observed: list[dict[str, object]],
    ) -> dict[str, object]:
        """Keep complete private query responses even when later discovery fails."""
        server = "unix:" + str(local / "pulse-socket")
        queries: dict[str, object] = {}
        responses: dict[str, object] = {}
        routes: list[dict[str, str]] = []
        app_containers: list[object] = []
        try:
            for kind in ("info", "sinks", "sources", "modules"):
                completed = self._command_result(
                    [
                        "docker",
                        "exec",
                        identifier,
                        "timeout",
                        "5",
                        "pactl",
                        "--server=" + server,
                        "--format=json",
                        *(["info"] if kind == "info" else ["list", kind]),
                    ]
                )
                queries[kind] = {
                    "status": completed.returncode,
                    "stdout": completed.stdout,
                    "stderr": completed.stderr,
                }
                if completed.returncode != 0:
                    message = "Required Pulse query failed"
                    raise AudioObservationError(message)
                responses[kind] = json.loads(completed.stdout)
            routes, app_containers = self._pulse_routes(
                server=server,
                socket=host / "pulse-socket",
                information=record(responses["info"]),
                observed=observed,
            )
            return discover_audio(
                server=server,
                routes=routes,
                query_results=queries,
            )
        except (NativeError, OSError, ValueError) as error:
            return {
                "schema": 1,
                "server": server,
                "healthy": False,
                "raw": {
                    "queries": queries,
                    "responses": responses,
                    "routes": routes,
                    "app_containers": app_containers,
                },
                "failure": private_error("pulse-health", error),
            }

    @staticmethod
    def _pulse_environment(container: dict[str, object]) -> dict[str, str]:
        """Reject duplicate configured Pulse variables before resolving routes."""
        environment: dict[str, str] = {}
        for value in sequence(record(container.get("Config")).get("Env", [])):
            key, separator, item = text(value).partition("=")
            if separator and key.startswith("PULSE_"):
                if key in environment:
                    message = "Configured Pulse route is ambiguous"
                    raise AudioObservationError(message)
                environment[key] = item
        return environment

    @staticmethod
    def _pulse_routes(
        *,
        server: str,
        socket: Path,
        information: dict[str, object],
        observed: list[dict[str, object]],
    ) -> tuple[list[dict[str, str]], list[object]]:
        """Bind defaults and configured apps to this socket, retaining app IDs."""
        routes = [
            {
                "server": server,
                "sink": text(information.get("default_sink_name")),
                "source": text(information.get("default_source_name")),
            }
        ]
        app_containers: list[object] = []
        for container in observed:
            if record(container.get("State")).get("Running") is not True:
                continue
            environment = Operations._pulse_environment(container)
            address = environment.get("PULSE_SERVER", "").removeprefix("unix:")
            if not address.startswith("/"):
                continue
            candidate = Path(address)
            bindings = []
            for value in sequence(container.get("Mounts")):
                mount = record(value)
                destination = Path(text(mount.get("Destination")))
                if candidate.is_relative_to(destination):
                    bindings.append((destination, Path(text(mount.get("Source")))))
            if not bindings:
                continue
            destination, source = max(bindings, key=lambda pair: len(pair[0].parts))
            if source / candidate.relative_to(destination) != socket:
                continue
            app_containers.append(container.get("Id"))
            routes.append(
                {
                    "server": server,
                    "sink": text(environment.get("PULSE_SINK")),
                    "source": text(environment.get("PULSE_SOURCE")),
                }
            )
        return routes, app_containers

    def snapshot(self) -> dict[str, object]:
        """Return minimal discovery fields, never raw session/config/env records."""
        original, observed = self._snapshot_once()
        health = record(original["health"])
        vanished = self._split_pulse_default(record(health["pulse_audio"]))
        nondefault = vanished is None
        if nondefault:
            vanished = self._split_pulse_app(health, observed)
        owned = self._pulse_transition_owner(observed, vanished)
        if owned is None:
            return original
        # Reobserve the entire read-only snapshot once, within the existing
        # operation budget. Docker app routes can disappear with the sink.
        fresh, current = self._snapshot_once()
        after = record(fresh["health"])
        audio = record(after["pulse_audio"])
        container_running = any(
            row.get("Id") == owned and record(row.get("State")).get("Running") is True
            for row in current
        )
        lobby_present = any(
            record(row).get("id") == self.request.get("lobby_id")
            for row in sequence(fresh["lobbies"])
        )
        # Pulse can withdraw before Wolf removes the lobby. Keep the fresh
        # lobby rows intact so callers still have to verify owned absence.
        admitted = (
            audio.get("healthy") is True
            and not container_running
            and all(
                after.get(key) == value
                for key, value in health.items()
                if key != "pulse_audio"
            )
            and not any(
                record(row).get("name") == vanished
                for row in sequence(record(audio["raw"])["sinks"])
            )
        )
        if admitted and nondefault and vanished is not None:
            remaining = any(row.get("Id") == owned for row in current)
            admitted = not remaining or self._observed_pulse_app_exit(current, owned)
            try:
                admitted = admitted and pulse_module_withdrawal_preserves_protected(
                    record(health["pulse_audio"]), audio, sink=vanished
                )
            except AudioObservationError:
                admitted = False
        selected = fresh if admitted else original
        selected["pulse_transition"] = {
            "admitted": admitted,
            "discarded_health": health if admitted else after,
            "reobserved_owned_lobby_present": lobby_present,
            "reobserved_owned_container_running": container_running,
        }
        return selected

    def _split_pulse_app(
        self, health: dict[str, object], observed: list[dict[str, object]]
    ) -> str | None:
        """Identify an owned app whose endpoint reads precede module removal."""
        audio = record(health["pulse_audio"])
        healthy = audio.get("healthy") is True
        if not healthy and record(audio["failure"]).get("message") not in (
            "Configured audio module is missing or ambiguous",
            "Configured audio endpoint is missing or ambiguous",
        ):
            return None
        lobby = self.request.get("lobby_id")
        container = self.request.get("container_id")
        if not isinstance(lobby, str) or not isinstance(container, str):
            return None
        if healthy and not self._observed_pulse_app_exit(observed, container):
            return None
        sink = "virtual_sink_" + lobby
        source = sink + ".monitor"
        raw = record(audio["raw"])
        routes = [record(row) for row in sequence(raw["routes"])]
        positions = [
            index
            for index, row in enumerate(routes)
            if row.get("sink") == sink or row.get("source") == source
        ]
        if healthy:
            if positions or any(
                isinstance(argument := record(row).get("argument"), str)
                and "sink_name=" + sink in argument.split()
                for row in sequence(raw["modules"])
            ):
                return None
        elif not self._split_pulse_app_route(audio, raw, routes, positions, sink):
            return None
        responses = raw if healthy else record(raw["responses"])
        sinks = [record(row) for row in sequence(responses["sinks"])]
        sources = [record(row) for row in sequence(responses["sources"])]
        pair = [row for row in sinks if row.get("name") == sink]
        monitors = [row for row in sources if row.get("name") == source]
        if not pair and not monitors:
            # Only an exact, stale app route can identify a fully withdrawn pair.
            eligible = not healthy
        else:
            eligible = self._listed_withdrawing_pulse_pair(
                pair, monitors, sink
            ) and not any(
                row.get("name") not in (sink, source)
                and row.get("owner_module") == (pair or monitors)[0]["owner_module"]
                for rows in (sinks, sources)
                for row in rows
            )
        return sink if eligible else None

    @staticmethod
    def _listed_withdrawing_pulse_pair(
        sinks: list[dict[str, object]], sources: list[dict[str, object]], name: str
    ) -> bool:
        """Recognize the exact owned pair, including one surviving endpoint."""
        if len(sinks) == len(sources) == 1:
            return Operations._listed_pulse_pair(sinks[0], sources[0], name)
        if len(sinks) + len(sources) != 1:
            return False
        row = (sinks or sources)[0]
        owner = row.get("owner_module")
        return (
            type(owner) is int
            and owner >= 0
            and row.get("driver") == "module-null-sink.c"
            and record(row.get("properties")).get("device.class")
            == ("abstract" if sinks else "monitor")
            and row.get("monitor_source") == (name + ".monitor" if sinks else name)
            and (bool(sinks) or row.get("monitor_of_sink", name) == name)
        )

    @staticmethod
    def _observed_pulse_app_exit(
        observed: list[dict[str, object]], container: str
    ) -> bool:
        """Require the original Docker snapshot to show this actor exited."""
        return any(
            row.get("Id") == container
            and (state := record(row.get("State"))).get("Running") is False
            and state.get("Paused") is False
            and state.get("Status") == "exited"
            for row in observed
        )

    def _split_pulse_app_route(
        self,
        audio: dict[str, object],
        raw: dict[str, object],
        routes: list[dict[str, object]],
        positions: list[int],
        sink: str,
    ) -> bool:
        """Join the stale non-default app route to the exact inspected actor."""
        apps = sequence(raw["app_containers"])
        return (
            len(positions) == 1
            and positions[0] != 0
            and len(routes) == len(apps) + 1
            and apps[positions[0] - 1] == self.request.get("container_id")
            and routes[positions[0]]
            == {"server": audio["server"], "sink": sink, "source": sink + ".monitor"}
        )

    def _pulse_transition_owner(
        self, observed: list[dict[str, object]], sink: str | None
    ) -> str | None:
        """Only a pinned case container may account for disappearing audio."""
        container = self.request.get("container_id")
        token = self.request.get("token")
        case = self.request.get("case_id")
        if (
            not sink
            or not isinstance(container, str)
            or not token
            or not isinstance(case, str)
        ):
            return None
        home = str(Path(text(self.request.get("host_root"))) / "test-runs" / case)
        for row in observed:
            if row.get("Id") != container:
                continue
            if row.get("Image") != self.request.get("image"):
                return None
            config = record(row.get("Config"))
            labels = record(config.get("Labels") or {})
            homes = [
                mount.get("Source")
                for value in sequence(row.get("Mounts"))
                if (mount := record(value)).get("Destination") == "/home/retro"
            ]
            env = self._pulse_environment(row)
            if (
                labels.get("io.gow.integration.owner") == token
                and homes == [home]
                and env.get("PULSE_SINK") == sink
                and env.get("PULSE_SOURCE") == sink + ".monitor"
            ):
                return container
            return None
        # Wolf can remove the owned container before Pulse finishes removing
        # the lobby's independently named null sink. In that order use the
        # original case request's already-pinned lobby and container IDs.
        lobby = self.request.get("lobby_id")
        if (
            isinstance(lobby, str)
            and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", lobby)
            and isinstance(self.request.get("runner"), dict)
            and sink == "virtual_sink_" + lobby
        ):
            return container
        return None

    def _split_pulse_default(self, audio: dict[str, object]) -> str | None:
        """Recognize a split read of the test-owned default during withdrawal."""
        if audio.get("healthy") is not False:
            return None
        try:
            failure = record(audio["failure"]).get("message")
            if failure not in (
                "Configured audio endpoint is missing or ambiguous",
                "Configured audio module is missing or ambiguous",
            ):
                return None
            raw = record(audio["raw"])
            responses = record(raw["responses"])
            info = record(responses["info"])
            sink = info.get("default_sink_name")
            source = info.get("default_source_name")
            sinks = [record(row) for row in sequence(responses["sinks"])]
            sources = [record(row) for row in sequence(responses["sources"])]
            if not (
                isinstance(sink, str)
                and sink != "auto_null"
                and source == sink + ".monitor"
            ):
                return None
            if failure == "Configured audio module is missing or ambiguous":
                # The later module query saw only the restored fallback.
                # snapshot() still has to prove this lobby's withdrawal.
                split = (
                    len(sinks) == len(sources) == 1
                    and self._only_owned_pulse_routes(audio, sink)
                    and Operations._listed_pulse_pair(sinks[0], sources[0], sink)
                    and Operations._listed_pulse_idle_modules(
                        sequence(responses["modules"])
                    )
                )
            else:
                split = self._split_pulse_endpoints(audio, sink, sinks, sources)
        except (KeyError, NativeError):
            return None
        else:
            return sink if split else None

    def _only_owned_pulse_routes(self, audio: dict[str, object], sink: str) -> bool:
        """Require the default alone or one identical route from the exact case app."""
        raw = record(audio["raw"])
        routes = sequence(raw["routes"])
        apps = raw["app_containers"]
        container = self.request.get("container_id")
        route = {"server": audio["server"], "sink": sink, "source": sink + ".monitor"}
        return (routes == [route] and apps == []) or (
            routes == [route, route]
            and isinstance(container, str)
            and apps == [container]
        )

    def _split_pulse_endpoints(
        self,
        audio: dict[str, object],
        sink: str,
        sinks: list[dict[str, object]],
        sources: list[dict[str, object]],
    ) -> bool:
        """Recognize a stale default whose monitor or whole pair vanished."""
        source = sink + ".monitor"
        if any(row.get("name") == source for row in sources):
            return False
        remaining_count = sum(row.get("name") == sink for row in sinks)
        if remaining_count == 0:
            # A missing default can mask another missing configured route.
            raw = record(audio["raw"])
            return (
                self._only_owned_pulse_routes(audio, sink)
                and len(sinks) == len(sources) == 1
                and Operations._listed_pulse_idle_pair(
                    sink=sinks[0],
                    source=sources[0],
                    modules=sequence(record(raw["responses"])["modules"]),
                )
            )
        if remaining_count != 1:
            return False
        remaining = {text(row.get("name")) for row in sinks}
        remaining.discard(sink)
        remaining.add("auto_null")
        return any(
            isinstance(link := row.get("monitor_source"), str) and link in remaining
            for row in sources
        )

    @staticmethod
    def _listed_pulse_idle_pair(
        *,
        sink: dict[str, object],
        source: dict[str, object],
        modules: list[object],
    ) -> bool:
        """Corroborate the PulseAudio always-sink pair without trusting stale info."""
        return Operations._listed_pulse_pair(
            sink, source, "auto_null"
        ) and Operations._listed_pulse_idle_modules(modules)

    @staticmethod
    def _listed_pulse_idle_modules(modules: list[object]) -> bool:
        """Identify the singleton idle fallback in a later module reply."""
        arguments: dict[str, list[object]] = {}
        for value in modules:
            row = record(value)
            arguments.setdefault(text(row.get("name")), []).append(row.get("argument"))
        fallback = (
            "sink_name=auto_null "
            """sink_properties='device.description="Dummy Output"'"""
        )
        return arguments.get("module-always-sink") in (
            [""],
            ["sink_name=auto_null"],
        ) and arguments.get("module-null-sink") == [fallback]

    @staticmethod
    def _listed_pulse_pair(
        sink: dict[str, object], source: dict[str, object], name: str
    ) -> bool:
        """Verify the reciprocal null-sink/monitor identity from endpoint replies."""
        monitor = name + ".monitor"
        owner = sink.get("owner_module")
        return (
            sink.get("name") == name
            and source.get("name") == monitor
            and sink.get("monitor_source") == monitor
            and source.get("monitor_source") == name
            and source.get("monitor_of_sink", name) == name
            and type(owner) is int
            and owner >= 0
            and type(source.get("owner_module")) is int
            and source["owner_module"] == owner
            and sink.get("driver") == source.get("driver") == "module-null-sink.c"
            and record(sink.get("properties")).get("device.class") == "abstract"
            and record(source.get("properties")).get("device.class") == "monitor"
        )

    def _snapshot_once(self) -> tuple[dict[str, object], list[dict[str, object]]]:
        sessions = sequence(self.api("sessions").get("sessions"))
        lobbies = [record(v) for v in sequence(self.api("lobbies").get("lobbies"))]
        selected = []
        for lobby in lobbies:
            runner = record(lobby.get("runner"))
            # Keep the exact runner for owned-lobby comparisons.
            selected.append(
                {
                    "id": text(lobby.get("id")),
                    "name": text(lobby.get("name")),
                    "profile": text(lobby.get("started_by_profile_id")),
                    "pin_required": lobby.get("pin_required"),
                    "connected": len(sequence(lobby.get("connected_sessions"))),
                    "runner": runner,
                }
            )
        containers = []
        observed = self.inspect_all()
        for container in observed:
            config = record(container.get("Config"))
            state = record(container.get("State"))
            mounts = [record(v) for v in sequence(container.get("Mounts"))]
            labels = record(config.get("Labels") or {})
            containers.append(
                {
                    "id": text(container.get("Id")),
                    "name": text(container.get("Name")),
                    "image": text(container.get("Image")),
                    "running": state.get("Running"),
                    "paused": state.get("Paused"),
                    "status": state.get("Status"),
                    "owner": labels.get("io.gow.integration.owner"),
                    "home": [
                        m.get("Source")
                        for m in mounts
                        if str(m.get("Destination", "")).rstrip("/") == "/home/retro"
                    ],
                    "native": any(
                        str(m.get("Destination", "")).rstrip("/")
                        in ("/home/retro", "/run/udev")
                        for m in mounts
                    )
                    or bool(
                        re.search(
                            r"_(?:[0-9]+|[0-9a-fA-F-]{36})$",
                            str(container.get("Name", "")),
                        )
                    ),
                }
            )
        return (
            {
                "health": self.service_health(observed),
                "session_count": len(sessions),
                "lobbies": selected,
                "containers": containers,
            },
            observed,
        )

    def docker_inspect_runtime(self) -> dict[str, object]:
        """Bind native inspection to the actual owned init, not a PID1 assumption."""
        if (
            self.request.get("display_backend") == "xwayland-openbox"
            and self.request.get("transport_diagnostic") is True
        ):
            return self._legacy_required_hotkeys()
        if self.request.get("display_backend") != "stock-labwc":
            return self._inspect_installed(
                {
                    "transport_diagnostic": self.request.get("transport_diagnostic")
                    is True
                }
            )
        with ExitStack() as handles:
            container = self.owned_container()
            pid = record(container.get("State")).get("Pid")
            if type(pid) is not int or pid <= 1:
                msg = "Native owned container init binding failed"
                raise NativeError(msg)
            descriptor = os.pidfd_open(pid)
            handles.callback(os.close, descriptor)
            expected = self._native_init_snapshot(container)
            if select.select([descriptor], [], [], 0)[0]:
                msg = "Native owned container init changed"
                raise NativeError(msg)
            try:
                binding: dict[str, object] = {"native_init": expected}
                keyboard = self._diagnostic_binding(expected, kind="keyboard")
                if keyboard is not None:
                    binding["keyboard_source"] = keyboard
                return self._inspect_installed(binding)
            finally:
                current = self.owned_container()
                if (
                    record(current.get("State")).get("Pid") != pid
                    or select.select([descriptor], [], [], 0)[0]
                    or self._native_init_snapshot(current) != expected
                ):
                    msg = "Native owned container init changed"
                    raise NativeError(msg)

    @staticmethod
    def _legacy_namespace_ids(host_pid: int) -> list[int]:
        """Read host-to-container PID mapping without repeating init authority."""
        process = Path("/proc") / str(host_pid)
        status = (process / "status").read_text(encoding="utf-8").splitlines()
        mappings = [line.split()[1:] for line in status if line.startswith("NSpid:")]
        msg = "Legacy required hotkeys process binding failed"
        if len(mappings) != 1 or len(mappings[0]) <= 1:
            raise NativeError(msg)
        pids = [int(value) for value in mappings[0]]
        if pids[0] != host_pid or any(pid <= 0 for pid in pids):
            raise NativeError(msg)
        return pids

    def _legacy_role_process(
        self, host_pid: int
    ) -> tuple[dict[str, int], bytes, int, list[int]]:
        """Read root proc authority, keeping raw argv local to this invocation."""
        process = Path("/proc") / str(host_pid)
        with (process / "cmdline").open("rb") as stream:
            arguments = stream.read(MAX_INIT_COMMAND_BYTES + 1)
        stat_value = (process / "stat").read_text(encoding="utf-8")
        fields = stat_value.rsplit(") ", 1)[1].split()
        pids = self._legacy_namespace_ids(host_pid)
        if len(arguments) > MAX_INIT_COMMAND_BYTES or fields[0] in ("Z", "X", "x"):
            msg = "Legacy required hotkeys process binding failed"
            raise NativeError(msg)
        parent, start = int(fields[1]), int(fields[PROC_START_FIELD])
        if start <= 0:
            msg = "Legacy required hotkeys process binding failed"
            raise NativeError(msg)
        namespace, executable = (process / "ns/pid").stat(), (process / "exe").stat()
        return (
            {
                "pid": pids[-1],
                "parent": 0,
                "start": start,
                "pid_namespace_device": namespace.st_dev,
                "pid_namespace_inode": namespace.st_ino,
                "executable_device": executable.st_dev,
                "executable_inode": executable.st_ino,
                "host_pid": host_pid,
            },
            arguments,
            parent,
            pids,
        )

    def _legacy_role_candidates(self, container: dict[str, object]) -> list[int]:
        """Resolve bounded host PID locators without trusting Docker role text."""
        output, status = self.bounded_startup_output(
            "top",
            text(container.get("Id")),
            "-eo",
            "pid,ppid,uid,args",
            max_lines=65,
        )
        lines = output.decode("utf-8", errors="strict").splitlines()
        msg = "Legacy required hotkeys process visibility failed"
        if (
            status != "complete"
            or not lines
            or lines[0].split() != ["PID", "PPID", "UID", "COMMAND"]
            or len(lines) > STARTUP_PROCESS_LIMIT + 1
        ):
            raise NativeError(msg)
        candidates: list[int] = []
        for line in lines[1:]:
            fields = line.split(None, 3)
            if len(fields) != PROCESS_TABLE_COLUMNS or not fields[0].isdigit():
                raise NativeError(msg)
            pid = int(fields[0])
            if not 1 < pid <= MAX_PROCESS_ID or pid in candidates:
                raise NativeError(msg)
            candidates.append(pid)
        return candidates

    def _legacy_pin_roles(
        self, container: dict[str, object], handles: ExitStack, descriptors: list[int]
    ) -> dict[str, tuple[dict[str, int], bytes, int, list[int]]]:
        """Authenticate exact installed commands and pin their actual processes."""
        prefix = ["/usr/bin/python3", "/opt/gow-full-x86/runtime.py"]
        command = sequence(record(container.get("Config")).get("Cmd"))
        commands = {
            "creator": [*prefix, "hotkeys"],
            "session": [*prefix, "session", *[text(value) for value in command]],
        }
        encoded_commands: dict[str, tuple[bytes, ...]] = {
            role: (b"\0".join(value.encode() for value in arguments) + b"\0",)
            for role, arguments in commands.items()
        }
        # session.sh execs the command word python3; hotkeys uses sys.executable.
        # Both session spellings still require the exact immutable command tail
        # and the independently observed installed Python executable identity.
        encoded_commands["session"] += (
            b"python3" + encoded_commands["session"][0][len(b"/usr/bin/python3") :],
        )
        roles: dict[str, tuple[dict[str, int], bytes, int, list[int]]] = {}
        for host_pid in self._legacy_role_candidates(container):
            if host_pid == record(container.get("State")).get("Pid"):
                continue
            observed = self._legacy_role_process(host_pid)
            for role, arguments in encoded_commands.items():
                if observed[1] not in arguments:
                    continue
                if role in roles:
                    msg = "Legacy required hotkeys process ambiguous"
                    raise NativeError(msg)
                descriptor = os.pidfd_open(host_pid)
                handles.callback(os.close, descriptor)
                descriptors.append(descriptor)
                if self._legacy_role_process(host_pid) != observed:
                    msg = "Legacy required hotkeys process changed"
                    raise NativeError(msg)
                roles[role] = observed
        if set(roles) != {"creator", "session"}:
            msg = "Legacy required hotkeys process binding failed"
            raise NativeError(msg)
        return roles

    @staticmethod
    def _legacy_join_roles(
        *,
        roles: dict[str, tuple[dict[str, int], bytes, int, list[int]]],
        init: dict[str, int],
        init_pids: list[int],
        init_pid: int,
        python: os.stat_result,
    ) -> None:
        """Join role namespace/executable identities and real host parent chain."""
        msg = "Legacy required hotkeys process binding failed"
        for observed in roles.values():
            receipt = observed[0]
            if (
                len(observed[3]) != len(init_pids)
                or any(
                    receipt[key] != init[key]
                    for key in ("pid_namespace_device", "pid_namespace_inode")
                )
                or (receipt["executable_device"], receipt["executable_inode"])
                != (python.st_dev, python.st_ino)
            ):
                raise NativeError(msg)
        if (
            roles["creator"][2] != roles["session"][0]["host_pid"]
            or roles["session"][2] != init_pid
        ):
            raise NativeError(msg)

    @staticmethod
    def _legacy_join_installed(
        result: dict[str, object], creator: dict[str, int], session: dict[str, int]
    ) -> None:
        """Join the installed final source and actual uinput application root."""
        legacy = record(result.get("legacy_input"))
        finals = [
            record(value)
            for value in sequence(legacy.get("sources"))
            if record(value).get("role") == "final"
        ]
        actors = [record(value) for value in sequence(result.get("uinput_actors"))]
        if (
            len(finals) != 1
            or type(finals[0].get("source_pid")) is not int
            or finals[0].get("source_pid") != creator["pid"]
            or type(legacy.get("final_source_start")) is not int
            or legacy.get("final_source_start") != creator["start"]
            or not actors
            or any(
                actor.get("application_root_pid") != session["pid"] for actor in actors
            )
            or not any(
                actor.get("pid") == creator["pid"]
                and actor.get("parent_pid") == session["pid"]
                and actor.get("start_time_ticks") == creator["start"]
                for actor in actors
            )
        ):
            msg = "Legacy required hotkeys installed binding failed"
            raise NativeError(msg)

    def _legacy_required_hotkeys(self) -> dict[str, object]:
        """Bind installed legacy source to the maintained required child role.

        Docker top supplies bounded locators only. Root proc and live pidfds
        authenticate the exact runtime commands and parent relation. LegacySession
        spawns hotkeys and checks that same child throughout its frontend loop.
        """
        with ExitStack() as handles:
            container = self.owned_container()
            init_pid = record(container.get("State")).get("Pid")
            if type(init_pid) is not int or init_pid <= 1:
                msg = "Native owned container init binding failed"
                raise NativeError(msg)
            init_handle = os.pidfd_open(init_pid)
            handles.callback(os.close, init_handle)
            init = self._native_init_snapshot(container)
            init_pids = self._legacy_namespace_ids(init_pid)
            if init_pids[-1] != 1:
                msg = "Legacy required hotkeys process binding failed"
                raise NativeError(msg)
            python = (Path("/proc") / str(init_pid) / "root/usr/bin/python3").stat()
            descriptors = [init_handle]
            roles = self._legacy_pin_roles(
                container=container, handles=handles, descriptors=descriptors
            )
            self._legacy_join_roles(
                roles=roles,
                init=init,
                init_pids=init_pids,
                init_pid=init_pid,
                python=python,
            )
            creator, session = roles["creator"][0], roles["session"][0]
            if select.select(descriptors, [], [], 0)[0]:
                msg = "Legacy required hotkeys process changed"
                raise NativeError(msg)
            result = self._inspect_installed({"transport_diagnostic": True})
            self._legacy_join_installed(result=result, creator=creator, session=session)
            current = self.owned_container()
            if (
                record(current.get("State")).get("Pid") != init_pid
                or self._native_init_snapshot(current) != init
                or self._legacy_namespace_ids(init_pid) != init_pids
                or any(
                    self._legacy_role_process(observed[0]["host_pid"]) != observed
                    for observed in roles.values()
                )
                or select.select(descriptors, [], [], 0)[0]
            ):
                msg = "Legacy required hotkeys process changed"
                raise NativeError(msg)
            creator["parent"], session["parent"] = session["pid"], 1
            result["legacy_required_hotkeys"] = {
                "source": "root-host-proc-inspection",
                "init": init,
                "creator": creator,
                "session": session,
                "creator_role": "runtime-hotkeys",
                "session_role": "runtime-session",
                "required_relation": "LegacySession-required-hotkeys",
            }
            return result

    def _diagnostic_binding(
        self, native_init: dict[str, int], *, kind: str
    ) -> dict[str, object] | None:
        """Recover only the exact host-seeded diagnostic request, never app JSON."""
        if kind not in ("keyboard", "transport"):
            msg = "Unknown native diagnostic binding"
            raise NativeError(msg)
        if self.request.get(kind + "_diagnostic") is not True:
            return None
        state = self.state()
        pin = record(self.request.get("pin"))
        home = state.checked(pin)
        os.close(home)
        control = open_directory(state.path / ".native-control")
        try:
            info = os.fstat(control)
            if (
                identity(info) != pin.get("control")
                or info.st_uid != 0
                or info.st_mode & 0o022
            ):
                msg = "Native diagnostic control is not pinned root state"
                raise NativeError(msg)
            try:
                data = read_at(control, kind + "-request.json", 16384)
            except FileNotFoundError:
                return None
            expected = self.diagnostic_request(state, pin, native_init)
            if record(json.loads(data)) != expected:
                msg = "Native diagnostic request binding changed"
                raise NativeError(msg)
            return expected
        finally:
            os.close(control)

    def diagnostic_request(
        self,
        state: OwnedState,
        pin: dict[str, object],
        native_init: Mapping[str, object],
    ) -> dict[str, object]:
        """Build the single closed build binding from independently checked pins."""
        build_id = text(self.request.get("build_id"))
        if not re.fullmatch(r"[a-f0-9]{32}", build_id):
            msg = "Native diagnostic build identity is missing"
            raise NativeError(msg)
        return {
            "schema": 1,
            "run_id": state.run_id,
            "image": self.request.get("image"),
            "build_id": build_id,
            "container_id": self.request.get("container_id"),
            "token": state.token,
            "home": pin.get("home"),
            "control": pin.get("control"),
            "init": native_init,
        }

    def seed_keyboard(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Arm only the original exact owned frontend keyboard challenge."""
        return self._seed_diagnostic(state, pin, kind="keyboard")

    def seed_transport(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Arm the exact owned native receiver's finite eight-case transaction."""
        return self._seed_diagnostic(state, pin, kind="transport")

    def _seed_diagnostic(
        self, state: OwnedState, pin: dict[str, object], *, kind: str
    ) -> dict[str, object]:
        """Publish one fixed diagnostic request without creating a kernel device."""
        if kind not in ("keyboard", "transport"):
            msg = "Unknown native diagnostic binding"
            raise NativeError(msg)
        suffix = "-frontend" if kind == "keyboard" else "-receivers"
        prefix = "GOW_NATIVE_" + kind.upper()
        if (
            self.request.get(kind + "_diagnostic") is not True
            or self.request.get("display_backend")
            not in (
                ("stock-labwc", "xwayland-openbox")
                if kind == "transport"
                else ("stock-labwc",)
            )
            or not state.run_id.endswith(suffix)
            or os.geteuid() != 0
        ):
            msg = "Native diagnostic is not the exact owned selected case"
            raise NativeError(msg)
        with ExitStack() as resources:
            container = self.owned_container()
            pid = record(container.get("State")).get("Pid")
            if type(pid) is not int or pid <= 1:
                msg = "Native owned container init binding failed"
                raise NativeError(msg)
            handle = os.pidfd_open(pid)
            resources.callback(os.close, handle)
            native_init = self._native_init_snapshot(container)
            expected_env = {
                prefix: "key-menu-once" if kind == "keyboard" else "stock-eight",
                prefix + "_RUN": state.run_id,
                prefix + "_IMAGE": text(self.request.get("image")),
                prefix + "_BUILD_ID": text(self.request.get("build_id")),
                prefix + "_OWNER": state.token,
            }
            env = sequence(record(container.get("Config")).get("Env"))
            if any(
                [
                    item
                    for item in env
                    if isinstance(item, str) and item.startswith(key + "=")
                ]
                != [key + "=" + value]
                for key, value in expected_env.items()
            ):
                msg = "Native diagnostic environment differs from its owner"
                raise NativeError(msg)
            checked = state.checked(pin)
            resources.callback(os.close, checked)
            control = open_directory(state.path / ".native-control")
            resources.callback(os.close, control)
            info = os.fstat(control)
            if (
                identity(info) != pin.get("control")
                or info.st_uid != 0
                or info.st_mode & 0o022
            ):
                msg = "Native diagnostic control is not pinned root state"
                raise NativeError(msg)
            binding = self.diagnostic_request(state, pin, native_init)
            if select.select([handle], [], [], 0)[0]:
                msg = "Native owned container init changed"
                raise NativeError(msg)
            write_at(
                directory=control,
                name=kind + "-request.json",
                data=json.dumps(binding, sort_keys=True).encode(),
                mode=0o600,
            )
            current = self.owned_container()
            if (
                record(current.get("State")).get("Pid") != pid
                or select.select([handle], [], [], 0)[0]
                or self._native_init_snapshot(current) != native_init
            ):
                msg = "Native owned container init changed"
                raise NativeError(msg)
            return {"seeded": True, "binding": binding}

    def _admit_native_init_command(
        self, command: object, selection: ImageSelection
    ) -> None:
        """Join Docker CMD to the owned leaf, or admit an existing raw caller."""
        identifier = self.request.get("canonical_id")
        legacy = selection.display_backend == "xwayland-openbox"
        msg = "Native owned container init binding failed"
        if "canonical_id" not in self.request:
            approved = (
                (_RAW_TRANSPORT_INIT_COMMAND,) if legacy else _RAW_NATIVE_INIT_COMMANDS
            )
            if command not in approved:
                raise NativeError(msg)
            return
        if not isinstance(identifier, str):
            raise NativeError(msg)
        try:
            definition = get_case(identifier)
        except ValueError as error:
            raise NativeError(msg) from error
        transport = definition.probe in ("receivers", "transport")
        transport_required = legacy or self.request.get("transport_diagnostic") is True
        keyboard = (
            definition.probe == "frontend" and definition.frontend_scope == "full"
        )
        if (
            definition.adapter != "session"
            or not definition.applicable(selection)
            or (transport_required and not transport)
            or (self.request.get("keyboard_diagnostic") is True and not keyboard)
            or command != native_session_command(definition.id)
        ):
            raise NativeError(msg)

    def _native_init_snapshot(self, container: dict[str, object]) -> dict[str, int]:
        """Recheck immutable source/startup/private namespace and real init files."""
        image = self.verified_image()
        selection = ImageSelection.from_record(self.request)
        entrypoint = record(image.get("Config")).get("Entrypoint")
        config, host, state = (
            record(container.get("Config")),
            record(container.get("HostConfig")),
            record(container.get("State")),
        )
        command = config.get("Cmd")
        pid = state.get("Pid")
        legacy = selection.display_backend == "xwayland-openbox"
        if (
            config.get("Entrypoint") != entrypoint
            or host.get("Privileged") is not False
            or host.get("PidMode") not in ("", "private")
            or state.get("Running") is not True
            or type(pid) is not int
            or pid <= 1
        ):
            msg = "Native owned container init binding failed"
            raise NativeError(msg)
        self._admit_native_init_command(command, selection)
        prefix = (
            [text(item).encode() for item in sequence(entrypoint)[1:]]
            if legacy
            else [b"/opt/gow-full-x86/runtime.py", b"entrypoint"]
        )
        process = Path("/proc") / str(pid)
        with (process / "cmdline").open("rb") as stream:
            arguments = stream.read(MAX_INIT_COMMAND_BYTES + 1)
        stat_value = (process / "stat").read_text(encoding="utf-8")
        try:
            fields = stat_value[stat_value.rindex(")") + 2 :].split()
            start = int(fields[PROC_START_FIELD])
            valid = fields[0] not in ("Z", "X", "x") and start > 0
        except (IndexError, ValueError):
            valid, start = False, 0
        if (
            not valid
            or len(arguments) > MAX_INIT_COMMAND_BYTES
            or arguments.split(b"\0")[1:]
            != [
                *prefix,
                *[text(item).encode() for item in sequence(command)],
                b"",
            ]
        ):
            msg = "Native owned container init binding failed"
            raise NativeError(msg)
        namespace, executable = (process / "ns/pid").stat(), (process / "exe").stat()
        return {
            "start_time_ticks": start,
            "pid_namespace_device": namespace.st_dev,
            "pid_namespace_inode": namespace.st_ino,
            "executable_device": executable.st_dev,
            "executable_inode": executable.st_ino,
        }

    def _inspect_installed(self, binding: dict[str, object]) -> dict[str, object]:
        """Execute the checked reader with its bounded native binding, if selected."""
        argv = [
            "docker",
            "exec",
            "-i",
            text(self.request.get("container_id")),
            "/usr/bin/python3",
            "-B",
            "/opt/gow-full-x86/native_checks.py",
            "inspect",
        ]
        data = self.command(
            argv,
            json.dumps(
                {
                    "inventory": self.request.get("inventory"),
                    "uid": self.request.get("uid"),
                    "gid": self.request.get("gid"),
                    **binding,
                }
            ),
        )
        response = record(json.loads(data))
        if response.get("ok") is not True:
            raise InspectionError(record(response.get("inspection_failure")))
        return record(response.get("result"))

    def verified_image(self) -> dict[str, object]:
        """Validate immutable image labels and startup commands before use."""
        images = sequence(
            json.loads(self.docker("image", "inspect", text(self.request.get("image"))))
        )
        if len(images) != 1:
            msg = "Exact local image unavailable"
            raise NativeError(msg)
        image = record(images[0])
        config = record(image.get("Config"))
        labels = record(config.get("Labels") or {})
        if (
            image.get("Id") != self.request.get("image")
            or not re.fullmatch(r"[a-f0-9]{32}", text(self.request.get("build_id")))
            or labels.get("org.opencontainers.image.revision")
            != self.request.get("source")
            or labels.get("io.gow.full-x86.build-id") != self.request.get("build_id")
            or (
                self.request.get("release"),
                self.request.get("cpu_variant"),
                self.request.get("display_backend"),
            )
            not in (
                ("43.1", "generic", "xwayland-openbox"),
                ("44", "v3", "stock-labwc"),
            )
            or labels.get("org.opencontainers.image.version")
            != self.request.get("release")
            or labels.get("io.gow.full-x86.cpu-variant")
            != self.request.get("cpu_variant")
            or labels.get("io.gow.full-x86.display-backend")
            != self.request.get("display_backend")
            or labels.get("io.gow.full-x86.experimental") != "true"
        ):
            msg = "Image/build metadata mismatch"
            raise NativeError(msg)
        entry = [
            "/usr/bin/python3",
            "/opt/gow-full-x86/startup.py",
            "--",
            "/opt/gow-full-x86/entrypoint.sh",
        ]
        if config.get("Entrypoint") != entry or config.get("Cmd") != [
            "/opt/gow-full-x86/frontend.sh"
        ]:
            msg = "Packaged supervisor/default frontend ancestry mismatch"
            raise NativeError(msg)
        selected_source = text(self.request.get("source"))
        source_kind = "worktree" if selected_source == "worktree" else "git"
        if (
            selected_source != "worktree"
            and not re.fullmatch(r"[a-f0-9]{40}", selected_source)
        ) or labels.get("io.gow.full-x86.source.kind") != source_kind:
            msg = "Image source-kind identity is inconsistent"
            raise NativeError(msg)
        return image

    def _runtime_mounts(
        self, env: dict[str, str], mounts: list[dict[str, object]]
    ) -> tuple[Path, Path, dict[str, object] | None]:
        """Resolve installed socket backing and optional GPU driver volume."""
        local_runtime = Path(env.get("XDG_RUNTIME_DIR", "/tmp/sockets"))  # noqa: S108 - stock Wolf socket mount contract, never a temporary file publication.
        if not local_runtime.is_absolute() or ".." in local_runtime.parts:
            msg = "Native runtime socket root is not absolute/literal"
            raise NativeError(msg)
        candidates = [
            m
            for m in mounts
            if m.get("Type") == "bind"
            and local_runtime.is_relative_to(Path(text(m.get("Destination"))))
        ]
        if not candidates:
            msg = "Native runtime socket backing is unknown"
            raise NativeError(msg)
        runtime_mount = max(
            candidates, key=lambda m: len(Path(text(m.get("Destination"))).parts)
        )
        host_runtime = (
            Path(text(runtime_mount.get("Source")))
            / local_runtime.relative_to(Path(text(runtime_mount.get("Destination"))))
        ).resolve(strict=True)
        runtime_fd = open_directory(host_runtime)
        os.close(runtime_fd)
        driver_mount: dict[str, object] | None = None
        if env.get("NVIDIA_DRIVER_VOLUME_NAME"):
            volume = record(
                sequence(
                    json.loads(
                        self.docker(
                            "volume", "inspect", env["NVIDIA_DRIVER_VOLUME_NAME"]
                        )
                    )
                )[0]
            )
            driver_mount = {
                "name": env["NVIDIA_DRIVER_VOLUME_NAME"],
                "source": text(volume.get("Mountpoint")),
            }
        return local_runtime, host_runtime, driver_mount

    @staticmethod
    def _native_device_rules() -> list[str]:
        """Read effective kernel character-device majors required by native input."""
        majors: dict[str, int] = {}
        for line in Path("/proc/devices").read_text(encoding="utf-8").splitlines():
            fields = line.split()
            if len(fields) == DEVICE_TABLE_COLUMNS and fields[0].isdecimal():
                majors[fields[1]] = int(fields[0])
        if majors.get("input") != INPUT_DEVICE_MAJOR or "hidraw" not in majors:
            msg = "Native input/hidraw cgroup capabilities are incomplete"
            raise NativeError(msg)
        return ["c 13:* rwm", "c " + str(majors["hidraw"]) + ":* rwm"]

    def image_snapshot(self) -> dict[str, object]:
        """Inspect all Docker bind consumers without requiring a Wolf service."""
        containers: list[object] = []
        for container in self.inspect_all():
            mounts = [record(v) for v in sequence(container.get("Mounts"))]
            containers.append(
                {
                    "id": text(container.get("Id")),
                    "owner": record(
                        record(container.get("Config")).get("Labels") or {}
                    ).get("io.gow.integration.owner"),
                    "home": [
                        m.get("Source") for m in mounts if m.get("Type") == "bind"
                    ],
                }
            )
        return {"containers": containers, "lobbies": []}

    def image_preflight(self) -> dict[str, object]:
        """Pin only Docker, the authorized disposable root and protected paths."""
        info = record(json.loads(self.docker("info", "--format", "{{json .}}")))
        if info.get("OSType") != "linux" or info.get("SecurityOptions") is None:
            message = "Configured Docker target is not an observed Linux daemon"
            raise NativeError(message)
        self._docker_daemon(info)
        root = Path(text(self.request.get("host_root")))
        descriptor = open_directory(root)
        try:
            observed = os.fstat(descriptor)
            if observed.st_uid != os.geteuid() or observed.st_mode & 0o022:
                message = "Unsafe disposable root"
                raise NativeError(message)
            for value in sequence(self.request.get("protected")):
                protected = Path(text(value))
                if (
                    root.is_relative_to(protected)
                    or protected == root / "test-runs"
                    or protected.is_relative_to(root / "test-runs")
                ):
                    message = "Disposable state overlaps protected content"
                    raise NativeError(message)
            return {
                "root_pin": identity(observed),
                "docker_id": text(info.get("ID")),
                "retention_target_identity": retention_target_identity(),
            }
        finally:
            os.close(descriptor)

    def _docker_endpoint(self) -> Path:
        """Resolve the CLI's actual local Unix endpoint, refusing remote contexts."""
        configured = (
            self.environment.get("DOCKER_HOST")
            if not self.environment.get("DOCKER_CONTEXT")
            else None
        )
        endpoint = configured or text(
            json.loads(
                self.docker(
                    "context", "inspect", "--format", "{{json .Endpoints.docker.Host}}"
                )
            )
        )
        if not endpoint.startswith("unix:///"):
            message = "Docker consuming storage is not on this observed host"
            raise NativeError(message)
        path = Path(endpoint.removeprefix("unix://")).resolve(strict=True)
        if not path.is_socket():
            message = "Docker endpoint is not an observed Unix socket"
            raise NativeError(message)
        return path

    def _require_daemon_endpoint(self, daemon: Path) -> None:
        """Bind storage inspection to the actual daemon owning the selected socket."""
        endpoint = self._docker_endpoint()
        before = endpoint.stat()
        inodes: set[str] = set()
        for line in (daemon / "net/unix").read_text(encoding="utf-8").splitlines()[1:]:
            fields = line.split(maxsplit=7)
            if (
                len(fields) == UNIX_SOCKET_FIELDS
                and Path(fields[7]).is_absolute()
                and Path(fields[7]).resolve() == endpoint
            ):
                inodes.add("socket:[" + fields[6] + "]")
        owned: set[str] = set()
        for descriptor in (daemon / "fd").iterdir():
            try:
                owned.add(str(descriptor.readlink()))
            except FileNotFoundError:
                continue
        if not inodes.intersection(owned) or identity(endpoint.stat()) != identity(
            before
        ):
            message = "Selected Docker daemon storage authority is unknown"
            raise NativeError(message)

    def _state_storage_path(self) -> Path:
        """Resolve the actual existing allocation parent or pinned consuming home."""
        root = Path(text(self.request.get("host_root")))
        parent = root / "test-runs"
        if self.request.get("pin") is not None:
            state = self.state()
            descriptor = state.checked(record(self.request.get("pin")))
            os.close(descriptor)
            return state.path
        if parent.exists():
            descriptor = open_directory(parent)
            os.close(descriptor)
            return parent
        return root

    def _docker_daemon(self, info: Mapping[str, object]) -> tuple[Path, int]:
        """Authenticate the rootful daemon whose actual Unix endpoint was selected."""
        security = [text(value) for value in sequence(info.get("SecurityOptions"))]
        if any("rootless" in value or "userns" in value for value in security):
            message = "Docker mapped-writer storage allowance is unknown"
            raise NativeError(message)
        daemons: list[Path] = []
        for process in Path("/proc").iterdir():
            if not process.name.isdecimal():
                continue
            try:
                executable = (process / "exe").readlink()
            except FileNotFoundError:
                continue
            if executable.name == "dockerd":
                daemons.append(process)
        if len(daemons) != 1:
            message = "Docker daemon storage authority is ambiguous"
            raise NativeError(message)
        daemon = daemons[0]
        credentials = (daemon / "status").read_text(encoding="ascii").splitlines()
        uids = [line.split()[1:] for line in credentials if line.startswith("Uid:")]
        gids = [line.split()[1:] for line in credentials if line.startswith("Gid:")]
        if (
            len(uids) != 1
            or uids[0] != ["0"] * 4
            or len(gids) != 1
            or len(gids[0]) != PROCESS_CREDENTIAL_FIELDS
        ):
            message = "Docker effective writer credentials are unknown"
            raise NativeError(message)
        if identity((daemon / "ns/user").stat()) != identity(
            Path("/proc/self/ns/user").stat()
        ):
            message = "Docker writer namespace mapping is unknown"
            raise NativeError(message)
        self._require_daemon_endpoint(daemon)
        if (daemon / "ns/mnt").stat() != Path("/proc/self/ns/mnt").stat():
            message = "Docker daemon storage namespace is inaccessible"
            raise NativeError(message)
        return daemon, int(gids[0][1])

    @staticmethod
    def _observe_storage(role: str, path: Path) -> dict[str, object]:
        try:
            return storage_observation(path)
        except (NativeError, OSError, ValueError) as error:
            message = "Consuming storage observation is unavailable"
            raise StorageAdmissionError(
                message,
                {
                    "operation": "observe-storage",
                    "role": role,
                    "path": str(path),
                    "failure": {
                        "class": type(error).__name__,
                        "message": str(error),
                        "errno": error.errno if isinstance(error, OSError) else None,
                    },
                },
            ) from error

    def _daemon_storage(
        self, info: Mapping[str, object], daemon: Path
    ) -> dict[str, object]:
        """Observe daemon-owned allocations under the authenticated writer."""
        data = Path(text(info.get("DockerRootDir"))).resolve(strict=True)
        if info.get("Driver") not in ("overlay2", "overlayfs", "vfs"):
            message = "Docker storage backend is unknown"
            raise NativeError(message)
        environment = dict(
            entry.split(b"=", 1)
            for entry in (daemon / "environ").read_bytes().split(b"\0")
            if b"=" in entry
        )
        temporary = Path(
            os.fsdecode(environment.get(b"DOCKER_TMPDIR", os.fsencode(data / "tmp")))
        )
        if not temporary.is_absolute():
            message = "Docker temporary storage is not an absolute observed path"
            raise NativeError(message)
        paths = {"docker": data, "docker_tmp": temporary}
        status = [sequence(row) for row in sequence(info.get("DriverStatus") or [])]
        if info.get("Driver") == "overlayfs" or any(
            "io.containerd.snapshotter.v1" in str(row) for row in status
        ):
            paths["image_store"] = self._image_store_root(daemon)
        else:
            paths["image_store"] = data
        observations: dict[str, object] = {
            role: self._observe_storage(role, path) for role, path in paths.items()
        }
        self.remaining()
        return observations

    def image_storage(self) -> dict[str, object]:
        """Admit actual writer storage, namespace, quota and memory allowances."""
        phases = record(self.request.get("storage_phases"))
        roles = {role for phase in phases.values() for role in record(phase)}
        info = record(json.loads(self.docker("info", "--format", "{{json .}}")))
        daemon, daemon_gid = self._docker_daemon(info)
        memory = min(available_memory(), available_memory(process=daemon))
        observations: dict[str, object] = {}
        if roles != {"state"}:
            observations.update(self._daemon_storage(info, daemon))
        if "state" in roles:
            observations["state"] = self._observe_storage(
                "state", self._state_storage_path()
            )
        try:
            admission = admit_storage(
                observations=observations, phases=phases, memory_available=memory
            )
        except StorageAdmissionError as error:
            observed = record(error.facts.get("observed", {}))
            device = observed.get("device")
            # Never retire images for independent Wolf state, temporary
            # storage, memory or unobservable capacity.
            error.facts["image_store_pressure"] = (
                error.facts.get("reason")
                in ("bytes-insufficient", "inodes-insufficient")
                and type(device) is int
                and any(
                    record(observations.get(role, {})).get("device") == device
                    for role in ("docker", "image_store")
                )
            )
            raise
        return {
            "observations": observations,
            "admission": admission,
            "writers": [
                {"role": "host", "uid": os.geteuid(), "gid": os.getegid()},
                {"role": "daemon", "uid": 0, "gid": daemon_gid},
                {"role": "container-root", "uid": 0, "gid": 0},
            ],
        }

    def _image_store_root(self, daemon: Path) -> Path:
        """Resolve the selected daemon child's declared containerd store root."""
        roots: list[Path] = []
        for process in Path("/proc").iterdir():
            if not process.name.isdecimal():
                continue
            try:
                if (process / "exe").readlink().name != "containerd":
                    continue
                arguments = (process / "cmdline").read_bytes().split(b"\0")
                parent = (
                    (process / "stat")
                    .read_text(encoding="ascii")
                    .rsplit(") ", 1)[1]
                    .split()[1]
                )
            except FileNotFoundError:
                continue
            if parent != daemon.name:
                continue
            for index, argument in enumerate(arguments[:-1]):
                if argument == b"--root":
                    roots.append(Path(os.fsdecode(arguments[index + 1])))
                elif argument == b"--config":
                    with Path(os.fsdecode(arguments[index + 1])).open(
                        "rb"
                    ) as configuration:
                        configured = tomllib.load(configuration).get("root")
                    roots.append(Path(text(configured)))
        if len(roots) != 1:
            message = "Separate Docker image store is unknown"
            raise NativeError(message)
        return roots[0]

    def _image_stream_receipt(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Read private terminal facts for the pinned stream without removing it."""
        settled = _read_stream_settlement(state, pin)
        if settled is None:
            return {"entered": False}
        if settled["entered"] != {
            "case_id": state.run_id,
            "image": self.request.get("image"),
            "home": pin.get("home"),
        }:
            message = "Image stream receipt identity changed"
            raise NativeError(message)
        return {
            "settled": settled.get("settled"),
            "child_created": settled.get("child_created"),
            "receiver": record(settled.get("receiver")),
        }

    def image_remove_state(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Read the pinned receipt or remove state after independent non-use checks."""
        if "receipt_only" in self.request:
            if self.request["receipt_only"] is not True:
                message = "Invalid image stream receipt request"
                raise NativeError(message)
            return self._image_stream_receipt(state, pin)
        if (
            str(self.request.get("canonical_id", "")).startswith("system/")
            and self._system_identity(state) is not None
        ):
            message = "Original system container still uses owned state"
            raise NativeError(message)
        require_unentered = "require_unentered" in self.request
        if require_unentered and self.request["require_unentered"] is not True:
            message = "Invalid unentered image stream cleanup request"
            raise NativeError(message)
        home = state.checked(pin)
        try:
            # A receiver that has not entered must acquire this same lock
            # and publish its entry before Docker can consume any bytes.
            fcntl.flock(home, fcntl.LOCK_EX | fcntl.LOCK_NB)
            receipt = self._image_stream_receipt(state, pin)
            if receipt.get("entered") is not False and (
                require_unentered or receipt.get("settled") is not True
            ):
                message = (
                    "Remote image load settlement is unresolved; retain owned state"
                )
                raise NativeError(message)
            self._require_unused_state(state, self.image_snapshot())
            state.remove(pin)
        finally:
            os.close(home)
        return {"removed": True}

    def _system_command(self, arguments: list[str]) -> bytes:
        """Drain the bounded owned child, retaining both original output streams."""
        try:
            result = supervise(
                argv=["docker", *arguments],
                timeout=self.remaining(),
                operation="system.docker." + arguments[0],
                stdout_limit=1024 * 1024,
            )
        except ParentOperationError as error:
            self.system_operations.append(error.facts)
            message = "Owned system Docker operation failed"
            raise NativeError(message) from error
        self.system_operations.append(
            {
                **result.facts,
                "private_output": {
                    "stdout": base64.b64encode(
                        result.stdout[:_PRIVATE_ERROR_OUTPUT_BYTES]
                    ).decode("ascii"),
                    "stderr": base64.b64encode(
                        result.stderr[:_PRIVATE_ERROR_OUTPUT_BYTES]
                    ).decode("ascii"),
                    "stdout_sample_truncated": len(result.stdout)
                    > _PRIVATE_ERROR_OUTPUT_BYTES,
                    "stderr_sample_truncated": len(result.stderr)
                    > _PRIVATE_ERROR_OUTPUT_BYTES,
                },
            }
        )
        if result.facts.get("returncode") != 0:
            cause = subprocess.CalledProcessError(
                returncode=int(str(result.facts["returncode"])),
                cmd=["docker", *arguments],
                output=result.stdout,
                stderr=result.stderr,
            )
            message = "System Docker operation refused"
            raise NativeError(message) from cause
        return result.stdout

    def _development_bindings(self) -> list[dict[str, str]]:
        """Require a completed frozen upload before any container creation."""
        return admit_snapshot_mounts(
            host_root=Path(text(self.request.get("host_root"))),
            mode=self.request.get("execution_mode", "packaged"),
            identifier=self.request.get("development_snapshot"),
            mounts=self.request.get("development_mounts", []),
        )

    def image_development_begin(
        self, state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Allocate the requested snapshot under this checked original state."""
        return SnapshotUpload(state.path, text(self.request.get("snapshot_id"))).begin()

    def image_development_put(
        self, state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Write only declared files into the owned unfinished snapshot."""
        files = [record(value) for value in sequence(self.request.get("files"))]
        return SnapshotUpload(state.path, text(self.request.get("snapshot_id"))).put(
            files
        )

    def image_development_freeze(
        self, state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Freeze declared files and retain the original directory identity."""
        names = [text(value) for value in sequence(self.request.get("files"))]
        upload = SnapshotUpload(state.path, text(self.request.get("snapshot_id")))
        result = upload.freeze(names)
        descriptor = open_directory(upload.path)
        try:
            result["retention_snapshot"] = {
                "snapshot": upload.identifier,
                "pin": identity(os.fstat(descriptor)),
            }
        finally:
            os.close(descriptor)
        return result

    def image_development_retire(
        self, state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Retire only the original snapshot after repeated complete non-use proof."""
        upload = SnapshotUpload(state.path, text(self.request.get("snapshot_id")))
        saved = upload.checked()
        descriptor = open_directory(upload.path)
        try:
            original = identity(os.fstat(descriptor))
        finally:
            os.close(descriptor)
        if saved.get("directory") != original[:2]:
            message = "Original development snapshot changed before retirement"
            raise NativeError(message)
        historical = self.request.get("retention_snapshot")
        if historical is not None and historical != {
            "snapshot": upload.identifier,
            "pin": original,
        }:
            message = "Original development snapshot retirement pin differs"
            raise NativeError(message)

        def check_nonuse() -> None:
            self._require_snapshot_unused(
                state=state, allocation=_pin, upload=upload, original=original
            )

        return upload.retire(self.inspect_all(), check_nonuse=check_nonuse)

    def _system_expected(self, state: OwnedState) -> dict[str, object]:
        identifier = text(self.request.get("canonical_id"))
        if re.fullmatch(r"system/[a-z0-9-]+(?:/[a-z0-9-]+)*", identifier) is None:
            message = "Fixed installed system case required"
            raise NativeError(message)
        if (
            self.request.get("root_pin") != identity(state.root.stat())
            or self.request.get("root_pin")
            != record(self.request.get("pin")).get("root")
            or self.request.get("target_kind") not in ("ssh", "local")
            or not isinstance(self.request.get("target"), str)
            or not self.request.get("target")
        ):
            message = "System root or target authority differs"
            raise NativeError(message)
        return {
            "name": "gow-system-" + state.run_id,
            "image": self.request.get("image"),
            "token": state.token,
            "case_id": identifier,
            "run_id": state.run_id,
            "uid": state.uid,
            "gid": state.gid,
            "host_root": str(state.root),
            "pin": self.request.get("pin"),
            "root_pin": self.request.get("root_pin"),
            "build_id": self.request.get("build_id"),
            "target_kind": self.request.get("target_kind"),
            "target": self.request.get("target"),
            "target_identity": self.request.get("target_identity"),
        }

    def _system_checkpoint(
        self, state: OwnedState, name: str
    ) -> dict[str, object] | None:
        """Read only a private original checkpoint under the checked state pin."""
        control = open_directory(state.path / ".native-control")
        try:
            try:
                return record(
                    json.loads(
                        read_at(
                            control,
                            name,
                            maximum=16384,
                            owner=(os.geteuid(), os.getegid()),
                        )
                    )
                )
            except FileNotFoundError:
                return None
        finally:
            os.close(control)

    def _system_original(self, state: OwnedState) -> dict[str, object] | None:
        """Authenticate the original creation ID, not isolation policy or a name."""
        expected = self._system_expected(state)
        entered = self._system_checkpoint(state, "system-create-entered.json")
        saved = self._system_checkpoint(state, "system-container.json")
        if entered is not None and entered != expected:
            message = "System create checkpoint differs from owned request"
            raise NativeError(message)
        if saved is None and (
            entered is not None
            or self.request.get("container_id") is not None
            or self.request.get("startup_resolved") is not True
        ):
            message = "Original system creation identity is unresolved"
            raise NativeError(message)
        if saved is not None and (
            entered is None
            or {key: saved.get(key) for key in expected} != expected
            or re.fullmatch(r"[a-f0-9]{64}", text(saved.get("id"))) is None
        ):
            message = "Original system container checkpoint differs"
            raise NativeError(message)
        present = (
            self._system_command(
                [
                    "ps",
                    "-aq",
                    "--no-trunc",
                    "--filter",
                    "name=^/" + text(expected["name"]) + "$",
                ]
            )
            .decode("ascii")
            .split()
        )
        if not present:
            if (
                saved is not None
                and self._system_command(
                    [
                        "ps",
                        "-aq",
                        "--no-trunc",
                        "--filter",
                        "id=" + text(saved.get("id")),
                    ]
                ).strip()
            ):
                message = "Original system container name changed"
                raise NativeError(message)
            return None
        if saved is None or present != [saved.get("id")]:
            message = "System container ownership identity differs"
            raise NativeError(message)
        values = sequence(json.loads(self._system_command(["inspect", present[0]])))
        if len(values) != 1:
            message = "System container inspection is ambiguous"
            raise NativeError(message)
        container = record(values[0])
        labels = record(record(container.get("Config")).get("Labels"))
        if (
            container.get("Id") != saved.get("id")
            or self.request.get("container_id") not in (None, saved.get("id"))
            or container.get("Name") != "/" + text(expected["name"])
            or container.get("Image") != expected["image"]
            or container.get("RestartCount") != 0
            or labels.get("io.gow.integration.owner") != state.token
            or labels.get("io.gow.integration.run") != state.run_id
            or labels.get("io.gow.integration.case") != expected["case_id"]
        ):
            message = "System container ownership identity differs"
            raise NativeError(message)
        return container

    def _system_identity(self, state: OwnedState) -> dict[str, object] | None:
        """Admit the original start epoch or an actual never-started creation."""
        container = self._system_original(state)
        if container is None:
            return None
        epoch = self._system_checkpoint(state, "system-started.json")
        status = record(container.get("State"))
        if epoch is None:
            if (
                status.get("Running") is not False
                or status.get("Status") != "created"
                or status.get("StartedAt") != "0001-01-01T00:00:00Z"
            ):
                message = "Original system start epoch is unresolved"
                raise NativeError(message)
        elif epoch.get("id") != container.get("Id") or epoch.get(
            "started_at"
        ) != status.get("StartedAt"):
            message = "System container original start epoch differs"
            raise NativeError(message)
        return container

    def _system_policy(self, state: OwnedState, container: dict[str, object]) -> None:
        """Require full isolation at creation, startup and active observation."""
        expected = self._system_expected(state)
        configuration = record(container.get("Config"))
        development = self._development_bindings()
        observed_development = [
            record(value)
            for value in sequence(container.get("Mounts"))
            if str(record(value).get("Destination", "")).startswith("/opt/gow-full-x86")
        ]
        if len(observed_development) != len(development) or any(
            not any(
                value.get("Source") == mount["source"]
                and value.get("Destination") == mount["destination"]
                and value.get("Type") == "bind"
                and value.get("RW") is False
                for value in observed_development
            )
            for mount in development
        ):
            message = "Actual system development mounts differ from snapshot"
            raise NativeError(message)
        host = record(container.get("HostConfig"))
        home = [
            record(value)
            for value in sequence(container.get("Mounts"))
            if record(value).get("Destination") == "/home/retro"
        ]
        command = [
            "/opt/gow-full-x86/integration.py",
            "run",
            expected["case_id"],
            "--manifest-version",
            "1",
        ]
        if (
            configuration.get("Entrypoint") != ["/usr/bin/python3"]
            or configuration.get("Cmd") != command
            or configuration.get("WorkingDir") != "/opt/gow-full-x86"
            or configuration.get("User") not in ("", "0", "root")
            or len(home) != 1
            or home[0].get("Type") != "bind"
            or home[0].get("Source") != str(state.path)
            or home[0].get("RW") is not True
            or host.get("NetworkMode") != "none"
            or host.get("Privileged") is not False
            or host.get("PidMode") not in ("", None)
            or host.get("IpcMode") != "private"
            or host.get("Devices") not in (None, [])
            or sorted(text(value) for value in sequence(host.get("CapAdd")))
            != ["CHOWN", "DAC_OVERRIDE", "FOWNER", "KILL", "SETGID", "SETUID"]
            or host.get("SecurityOpt")
            not in (["no-new-privileges"], ["no-new-privileges:true"])
            or host.get("RestartPolicy") != {"Name": "no", "MaximumRetryCount": 0}
            or record(host.get("LogConfig")).get("Type") != "json-file"
            or record(record(host.get("LogConfig")).get("Config"))
            != {"max-size": "64k", "max-file": "2"}
            or record(host.get("Tmpfs"))
            != {
                "/tmp": "rw,exec,nosuid,nodev,size=32m",  # noqa: S108 - bounded private in-container tmpfs, not a host temporary file.
                "/run": "rw,exec,nosuid,nodev,size=32m",
            }
            or any(
                record(value).get("Type") != "tmpfs"
                and record(value).get("Destination") != "/home/retro"
                and not any(
                    record(value).get("Destination") == mount["destination"]
                    for mount in development
                )
                for value in sequence(container.get("Mounts"))
            )
            or host.get("CapDrop") != ["ALL"]
            or host.get("Memory") != _SYSTEM_MEMORY_BYTES
            or host.get("MemorySwap") != _SYSTEM_MEMORY_BYTES
            or host.get("NanoCpus") != _SYSTEM_NANO_CPUS
            or host.get("PidsLimit") != _SYSTEM_PROCESS_LIMIT
        ):
            message = "System container lower-level isolation policy differs"
            raise NativeError(message)
        policy = self._system_checkpoint(state, "system-policy.json")
        if policy is None:
            message = "Original system execution policy unavailable"
            raise NativeError(message)
        required = {
            "PUID": str(state.uid),
            "PGID": str(state.gid),
            "GOW_DEBUG": policy.get("GOW_DEBUG"),
            "GOW_NATIVE_RESULTS": "/home/retro/.native-evidence",
            "GOW_INTEGRATION_MODE": text(
                self.request.get("execution_mode", "packaged")
            ),
            **(
                {
                    "GOW_DEVELOPMENT_SNAPSHOT": text(
                        self.request.get("development_snapshot")
                    )
                }
                if development
                else {}
            ),
        }
        if policy != required or policy.get("GOW_DEBUG") not in ("0", "1"):
            message = "Original system execution policy differs"
            raise NativeError(message)
        environment = sequence(configuration.get("Env"))
        for key, value in policy.items():
            if [item for item in environment if str(item).startswith(key + "=")] != [
                key + "=" + text(value)
            ]:
                message = "System container application environment policy differs"
                raise NativeError(message)

    def image_system_create(
        self, state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Create installed system code without Wolf, devices or licensed media."""
        self.verified_image()
        expected = self._system_expected(state)
        debug = self.request.get("debug")
        if debug not in ("0", "1"):
            message = "System debug requires literal zero or one"
            raise NativeError(message)
        development = self._development_bindings()
        development_arguments = [
            argument
            for mount in development
            for argument in (
                "--mount",
                "type=bind,src="
                + mount["source"]
                + ",dst="
                + mount["destination"]
                + ",readonly",
            )
        ]
        if development:
            development_arguments.extend(
                (
                    "--env",
                    "GOW_DEVELOPMENT_SNAPSHOT="
                    + text(self.request.get("development_snapshot")),
                )
            )
        control = open_directory(state.path / ".native-control")
        try:
            write_at(
                control, "system-create-entered.json", json.dumps(expected).encode()
            )
            write_at(
                control,
                "system-policy.json",
                json.dumps(
                    {
                        "PUID": str(state.uid),
                        "PGID": str(state.gid),
                        "GOW_DEBUG": str(debug),
                        "GOW_NATIVE_RESULTS": "/home/retro/.native-evidence",
                        "GOW_INTEGRATION_MODE": text(
                            self.request.get("execution_mode", "packaged")
                        ),
                        **(
                            {
                                "GOW_DEVELOPMENT_SNAPSHOT": text(
                                    self.request.get("development_snapshot")
                                )
                            }
                            if development
                            else {}
                        ),
                    }
                ).encode(),
            )
        finally:
            os.close(control)
        identifier = (
            self._system_command(
                [
                    "create",
                    "--pull",
                    "never",
                    "--name",
                    text(expected["name"]),
                    "--label",
                    "io.gow.integration.owner=" + state.token,
                    "--label",
                    "io.gow.integration.run=" + state.run_id,
                    "--label",
                    "io.gow.integration.case=" + text(expected["case_id"]),
                    "--user",
                    "0",
                    "--network",
                    "none",
                    "--ipc",
                    "private",
                    "--workdir",
                    "/opt/gow-full-x86",
                    "--cap-drop",
                    "ALL",
                    "--cap-add",
                    "CHOWN",
                    "--cap-add",
                    "DAC_OVERRIDE",
                    "--cap-add",
                    "FOWNER",
                    "--cap-add",
                    "SETUID",
                    "--cap-add",
                    "SETGID",
                    # PID1 must signal/reap its owned children after dropping their UID.
                    "--cap-add",
                    "KILL",
                    "--security-opt",
                    "no-new-privileges",
                    "--memory",
                    "4294967296",
                    "--memory-swap",
                    "4294967296",
                    "--cpus",
                    "2",
                    "--pids-limit",
                    "512",
                    "--log-driver",
                    "json-file",
                    "--log-opt",
                    "max-size=64k",
                    "--log-opt",
                    "max-file=2",
                    "--tmpfs",
                    "/tmp:rw,exec,nosuid,nodev,size=32m",  # noqa: S108 - bounded private in-container tmpfs, not a host temporary file.
                    "--tmpfs",
                    "/run:rw,exec,nosuid,nodev,size=32m",
                    "--mount",
                    "type=bind,src=" + str(state.path) + ",dst=/home/retro",
                    "--env",
                    "PUID=" + str(state.uid),
                    "--env",
                    "PGID=" + str(state.gid),
                    "--env",
                    "GOW_DEBUG=" + str(debug),
                    "--env",
                    "GOW_NATIVE_RESULTS=/home/retro/.native-evidence",
                    "--env",
                    "GOW_INTEGRATION_MODE="
                    + text(self.request.get("execution_mode", "packaged")),
                    *development_arguments,
                    "--entrypoint",
                    "/usr/bin/python3",
                    text(expected["image"]),
                    "/opt/gow-full-x86/integration.py",
                    "run",
                    text(expected["case_id"]),
                    "--manifest-version",
                    "1",
                ]
            )
            .decode("ascii")
            .strip()
        )
        if re.fullmatch(r"[a-f0-9]{64}", identifier) is None:
            message = "Created system container identity unavailable"
            raise NativeError(message)
        control = open_directory(state.path / ".native-control")
        try:
            write_at(
                control,
                "system-container.json",
                json.dumps({**expected, "id": identifier}).encode(),
            )
        finally:
            os.close(control)
        original = self._system_identity(state)
        if original is None:
            message = "Created system container identity unavailable"
            raise NativeError(message)
        self._system_policy(state, original)
        self._system_command(["start", identifier])
        started = self._system_original(state)
        if started is None:
            message = "Started system container identity unavailable"
            raise NativeError(message)
        epoch = record(started.get("State")).get("StartedAt")
        if not isinstance(epoch, str) or not epoch or epoch.startswith("0001-"):
            message = "Original system container start epoch unavailable"
            raise NativeError(message)
        control = open_directory(state.path / ".native-control")
        try:
            write_at(
                control,
                "system-started.json",
                json.dumps(
                    {
                        "id": identifier,
                        "started_at": epoch,
                    }
                ).encode(),
            )
        finally:
            os.close(control)
        self._system_policy(state, started)
        return {"container_id": identifier, "operations": self.system_operations}

    def image_system_observe(
        self, state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Observe this exact container lifetime, not host/session service state."""
        container = self._system_identity(state)
        if container is None:
            message = "Original system container disappeared before settlement"
            raise NativeError(message)
        self._system_policy(state, container)
        control = open_directory(state.path / ".native-control")
        try:
            read_at(
                control,
                "system-started.json",
                maximum=16384,
                owner=(os.geteuid(), os.getegid()),
            )
        finally:
            os.close(control)
        return {
            "container": container,
            "state": container.get("State"),
            "operations": self.system_operations,
        }

    def image_system_stop(
        self, state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Settle only the currently admitted owned actor before final acquisition."""
        container = self._system_identity(state)
        if (
            container is not None
            and record(container.get("State")).get("Running") is True
        ):
            self._system_command(["stop", "--time", "2", text(container.get("Id"))])
            container = self._system_identity(state)
        if (
            container is not None
            and record(container.get("State")).get("Running") is not False
        ):
            message = "Owned system actor settlement unavailable"
            raise NativeError(message)
        return {"settled": True, "operations": self.system_operations}

    def image_system_collect(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Retain fixed installed artifacts and original console bytes after exit."""
        container = self._system_identity(state)
        if (
            container is not None
            and record(container.get("State")).get("Running") is not False
        ):
            message = "System artifacts require settled original writers"
            raise NativeError(message)
        if container is None:
            self._require_unused_state(state, self.image_snapshot())
        self.request["files"] = [
            "integration-manifest.json",
            "system-probe.json",
            "system-operations.json",
            "system-progress.jsonl",
        ]
        try:
            result = self.collect_evidence(state, pin)
        except (NativeError, OSError, ValueError) as error:
            result = {
                "files": {},
                "collection_failures": [private_error("collect-system-files", error)],
            }
        console_failure: dict[str, object] | None = None
        if container is not None:
            try:
                self._system_command(["logs", text(container.get("Id"))])
            except (NativeError, OSError, ValueError) as error:
                console_failure = private_error(
                    "collect-system-console",
                    error,
                    operations=self.system_operations,
                )
        return {
            **result,
            "state": container.get("State") if container is not None else None,
            "operations": self.system_operations,
            "console_observation": "observed"
            if container is not None and console_failure is None
            else "unavailable",
            **(
                {"console_failure": console_failure}
                if console_failure is not None
                else {}
            ),
        }

    def image_system_cleanup(
        self, state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Remove a freshly admitted stopped actor, preserving foreign bindings."""
        container = self._system_identity(state)
        if container is not None:
            if record(container.get("State")).get("Running") is not False:
                message = "System actor is not settled for removal"
                raise NativeError(message)
            self._system_command(["rm", text(container.get("Id"))])
            if self._system_identity(state) is not None:
                message = "System actor removal not observed"
                raise NativeError(message)
        return {"absent": True, "operations": self.system_operations}

    def stream_image(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Consume one finite gzip stream into Docker without retaining an archive."""
        home = state.checked(pin)
        try:
            self.image_storage()
            entered: dict[str, object] = {
                "case_id": state.run_id,
                "image": self.request.get("image"),
                "home": pin.get("home"),
            }
            # Cleanup may have won the lock; the checkpoint revalidates the pin.
            fcntl.flock(home, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _stream_checkpoint(
                state=state, pin=pin, name=_IMAGE_STREAM_ENTERED, value=entered
            )
        finally:
            os.close(home)
        return _ImageLoad(self).run(state=state, pin=pin, entered=entered)

    def preflight(self) -> dict[str, object]:
        """Inspect installed roots and exact already-local packaged image."""
        wolf_values = sequence(json.loads(self.docker("inspect", text(self.wolf))))
        if len(wolf_values) != 1:
            msg = "Expected one Wolf container"
            raise NativeError(msg)
        wolf = record(wolf_values[0])
        environment = sequence(record(wolf.get("Config")).get("Env"))
        env = dict(text(v).split("=", 1) for v in environment if "=" in text(v))
        host_root = Path(text(self.request.get("host_root")))
        local_root = text(self.request.get("local_root"))
        # HOST_APPS_STATE_FOLDER is Wolf's local/container root. Wolf derives
        # the Docker-host root through its own container mount introspection.
        if env.get("HOST_APPS_STATE_FOLDER", "/etc/wolf") != local_root:
            msg = "Configured Wolf local state root disagrees with request"
            raise NativeError(msg)
        if self.request.get("content_roots") is not None:
            content_roots = record(self.request.get("content_roots"))
            for key in ("roms", "bios"):
                if not Path(text(content_roots.get(key))).resolve(strict=True).is_dir():
                    msg = "Authorized content source is not a directory"
                    raise NativeError(msg)
        render_node = Path(text(self.request.get("render_node")))
        if not stat.S_ISCHR(render_node.stat().st_mode):
            msg = "Selected native render node is not available"
            raise NativeError(msg)
        mounts = [record(v) for v in sequence(wolf.get("Mounts"))]
        local_stat = [
            int(v)
            for v in self.docker(
                "exec", text(wolf.get("Id")), "stat", "-Lc", "%d %i", local_root
            ).split()
        ]
        root_pin = validate_shared_root(
            host_root,
            local_root,
            mounts,
            local_stat,
            [text(v) for v in sequence(self.request.get("protected"))],
        )
        wolf_image = record(
            sequence(
                json.loads(self.docker("image", "inspect", text(wolf.get("Image"))))
            )[0]
        )
        wolf_revision = record(
            record(wolf_image.get("Config")).get("Labels") or {}
        ).get("org.opencontainers.image.revision")
        if (
            # pragma: allowlist nextline secret
            wolf_revision != "2438f657400a304fd4d3ac485399d568a99d9975"
            or record(wolf.get("State")).get("Running") is not True
        ):
            msg = "Installed Wolf lifecycle/API revision is not qualified"
            raise NativeError(msg)
        profiles = [record(v) for v in sequence(self.api("profiles").get("profiles"))]
        if (
            len([p for p in profiles if p.get("id") == self.request.get("profile")])
            != 1
        ):
            msg = "Expected existing profile is unavailable"
            raise NativeError(msg)
        image = (
            {"Id": None}
            if self.request.get("prepare_image") is True
            else self.verified_image()
        )
        local_runtime, host_runtime, driver_mount = self._runtime_mounts(env, mounts)
        device_rules = self._native_device_rules()
        return {
            "wolf_id": text(wolf.get("Id")),
            "wolf_revision": wolf_revision,
            "root_pin": root_pin,
            "retention_target_identity": retention_target_identity(),
            "runtime_local": str(local_runtime),
            "runtime_host": str(host_runtime),
            "driver_mount": driver_mount,
            "device_rules": device_rules,
            "stop_container_on_exit": env.get("WOLF_STOP_CONTAINER_ON_EXIT") == "TRUE",
            "image": image.get("Id"),
            "source": self.request.get("source"),
            "build_id": self.request.get("build_id"),
            "snapshot": self.snapshot(),
            "automatic_pull_race": (
                "Exact local image exists now; concurrent external removal can "
                "still trigger stock Wolf's automatic pull fallback."
            ),
        }

    def image_status(self) -> dict[str, object]:
        """Inspect immutable remote image availability without loading or pulling."""
        wanted = text(self.request.get("image"))
        available = self.docker("image", "ls", "--quiet", "--no-trunc").split()
        if wanted not in available:
            return {"present": False}
        image = self.verified_image()
        expected = self.request.get("image_identity")
        if expected is not None and image_identity(image) != record(expected):
            message = "Resident native image configuration or ordered layers mismatch"
            raise NativeError(message)
        return {
            "present": True,
            "image": image.get("Id"),
            "identity": image_identity(image) if expected is not None else None,
        }

    def allocate(self, state: OwnedState) -> dict[str, object]:
        """Allocate only beneath the previously pinned authorized shared root."""
        descriptor = open_directory(state.root)
        try:
            if identity(os.fstat(descriptor)) != self.request.get("root_pin"):
                msg = "Shared root identity changed before allocation"
                raise NativeError(msg)
        finally:
            os.close(descriptor)
        return {"pin": state.allocate()}

    def create_lobby(
        self, state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Create exactly the lobby whose payload names this disposable state."""
        payload = record(self.request.get("payload"))
        development = self._development_bindings()
        runner = record(payload.get("runner"))
        requested = [text(value) for value in sequence(runner.get("mounts"))]
        expected = [
            mount["source"] + ":" + mount["destination"] + ":ro"
            for mount in development
        ]
        actual = [value for value in requested if ":/opt/gow-full-x86" in value]
        if sorted(actual) != sorted(expected):
            message = "Session development mounts differ from uploaded snapshot"
            raise NativeError(message)
        if (
            payload.get("runner_state_folder") != "test-runs/" + state.run_id
            or payload.get("name") != state.run_id
            or payload.get("profile_id") != self.request.get("profile")
        ):
            msg = "Create request does not match owned state"
            raise NativeError(msg)
        return self.api("lobbies/create", payload)

    def inspect_container(
        self, _state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Inspect the owned container and canonicalize actual bind sources."""
        container = self.owned_container()
        roots_value = self.request.get("content_roots")
        canonical_roots: dict[str, object] | None = None
        if roots_value is not None:
            roots = record(roots_value)
            canonical_roots = {}
            for key in ("roms", "bios"):
                canonical = Path(text(roots.get(key))).resolve(strict=True)
                if not canonical.is_dir():
                    msg = "Authorized content source is not a directory"
                    raise NativeError(msg)
                canonical_roots[key] = str(canonical)
        observed_mounts = [record(v) for v in sequence(container.get("Mounts"))]
        for mount in observed_mounts:
            if mount.get("Type") == "bind":
                mount["Source"] = str(
                    Path(text(mount.get("Source"))).resolve(strict=True)
                )
        container["Mounts"] = observed_mounts
        return {"container": container, "content_roots": canonical_roots}

    def inspect_integrity(
        self, _state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Invoke the checked installed read-only integrity inspector."""
        self.owned_container()
        return self.docker_inspect_runtime()

    def seed_selection(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Seed one bounded private replay record for the exact selected case."""
        container = self.owned_container()
        environment = sequence(record(container.get("Config")).get("Env"))
        selected = [
            text(setting).removeprefix("GOW_EMULATOR_CASE=")
            for setting in environment
            if text(setting).startswith("GOW_EMULATOR_CASE=")
        ]
        system = text(self.request.get("system"))
        value = record(self.request.get("selection"))
        data = json.dumps(value, sort_keys=True).encode("utf-8")
        if (
            value.get("schema") != 1
            or len(selected) != 1
            or not selected[0].startswith(system + "-")
            or not state.run_id.endswith("-" + selected[0])
            or value.get("system") != system
            or len(data) > 1024 * 1024
        ):
            msg = "Invalid bounded selected-case reproduction record"
            raise NativeError(msg)
        home = state.checked(pin)
        with ExitStack() as pinned:
            pinned.callback(os.close, home)
            name = NATIVE_REPLAY_RECORD.parent.name
            os.mkdir(name, 0o700, dir_fd=home)
            replay = os.open(
                name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=home
            )
            pinned.callback(os.close, replay)
            before = os.fstat(replay)
            if before.st_uid != os.geteuid() or before.st_mode & 0o077:
                msg = "Unsafe native replay directory before seeding"
                raise NativeError(msg)
            # Keep the directory inaccessible to the app until the file is complete.
            write_at(
                replay, NATIVE_REPLAY_RECORD.name, data, owner=(state.uid, state.gid)
            )
            os.fchmod(replay, 0o700)
            os.fchown(replay, state.uid, state.gid)
            if identity(os.stat(name, dir_fd=home, follow_symlinks=False)) != identity(
                os.fstat(replay)
            ):
                msg = "Native replay directory changed during seeding"
                raise NativeError(msg)
        return {"seeded": True}

    def verify_qualified(
        self, state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Recheck the qualified case through the checked installed reader."""
        container = self.owned_container()
        expected = record(self.request.get("expected"))
        case = text(expected.get("case"))
        environment = sequence(record(container.get("Config")).get("Env"))
        if (
            not state.run_id.endswith("-" + case)
            or "GOW_EMULATOR_CASE=" + case not in environment
            or expected.get("backend") not in ("libretro", "duckstation", "xemu")
        ):
            msg = "Qualified case does not match owned native session"
            raise NativeError(msg)
        actor = str(state.uid) + ":" + str(state.gid)
        prefix = [
            "docker",
            "exec",
            "-i",
            "--user",
            actor,
            text(self.request.get("container_id")),
            "/usr/bin/python3",
            "-B",
        ]
        response = record(
            json.loads(
                self.command(
                    [*prefix, "/opt/gow-full-x86/native_checks.py", "qualified"],
                    json.dumps(expected),
                )
            )
        )
        return {"matched": response.get("matched") is True}

    def _lease_completed(self, state: OwnedState, pin: dict[str, object]) -> bool:
        """Check the owned actor and an emulator's final publication, not its proof."""
        container = self.owned_container(completed_lease=True)
        if not container:
            return True
        identifier = self.request.get("canonical_id")
        if identifier is None:
            return False
        definition = get_case(text(identifier))
        if definition.adapter != "session" or definition.probe != "emulator":
            return False
        if (
            self.request.get("startup_resolved") is not True
            or not definition.applicable(ImageSelection.from_record(self.request))
            or not state.run_id.endswith("-" + definition.legacy_name)
            or record(container.get("Config")).get("Cmd")
            != native_session_command(definition.id)
        ):
            message = "Emulator lease does not match the owned case"
            raise NativeError(message)
        running = record(container.get("State")).get("Running")
        if type(running) is not bool:
            message = "Incomplete Docker activity for emulator lease"
            raise NativeError(message)
        if not running:
            return True
        evidence = open_directory(state.path / ".native-evidence")
        try:
            if identity(os.fstat(evidence)) != pin.get("evidence"):
                message = "Evidence directory changed before emulator lease"
                raise NativeError(message)
            # The producer links this final name only after writing the
            # complete report. Even an unsafe entry stops grants; collection
            # still has to admit its metadata, bytes and scenario assertions.
            try:
                os.stat("emulator-probe.json", dir_fd=evidence, follow_symlinks=False)
            except FileNotFoundError:
                return False
            return True
        finally:
            os.close(evidence)

    def update_lease(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Publish or revoke only the pinned owned control lease."""
        action = text(self.request.get("action"))
        completed = action == "lease" and self._lease_completed(state, pin)
        control = open_directory(state.path / ".native-control")
        try:
            if identity(os.fstat(control)) != pin.get("control"):
                msg = "Control directory changed before lease update"
                raise NativeError(msg)
            if action == "revoke" or completed:
                with suppress(FileNotFoundError):
                    os.unlink("lease", dir_fd=control)
            else:
                data = json.dumps(
                    {
                        "expires": time.monotonic()
                        + number(self.request.get("lease_seconds"))
                    }
                ).encode()
                write_at(control, "lease-next", data, 0o644)
                os.replace(
                    "lease-next", "lease", src_dir_fd=control, dst_dir_fd=control
                )
        finally:
            os.close(control)
        if completed:
            # A terminal observation revokes the old grant but is not proof
            # of success. The host still needs the final report and cleanup.
            return {"confirmed": False, "completed": True}
        return {"confirmed": True}

    def _transport_observation(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Read exact root-private proof without extending the app's lifetime."""
        if (
            self.request.get("transport_diagnostic") is not True
            or self.request.get("display_backend")
            not in ("stock-labwc", "xwayland-openbox")
            or not state.run_id.endswith("-receivers")
        ):
            msg = "Transport proof is not an owned native receiver"
            raise NativeError(msg)
        binding = record(self.request.get("transport_binding"))
        expected = self.diagnostic_request(state, pin, record(binding.get("init")))
        if binding != expected:
            msg = "Transport proof differs from its independently seeded owner"
            raise NativeError(msg)
        with ExitStack() as handles:
            home = state.checked(pin)
            handles.callback(os.close, home)
            control = open_directory(state.path / ".native-control")
            handles.callback(os.close, control)
            info = os.fstat(control)
            if (
                identity(info) != pin.get("control")
                or (info.st_uid, info.st_gid) != (0, 0)
                or info.st_mode & 0o022
            ):
                msg = "Transport proof control directory identity changed"
                raise NativeError(msg)
            seeded = read_at(control, "transport-request.json", 16384, owner=(0, 0))
            if record(json.loads(seeded)) != binding:
                msg = "Transport proof seed changed before collection"
                raise NativeError(msg)
            data = read_at(control, "transport-result.json", 65536, owner=(0, 0))
            try:
                receipt: object = json.loads(data)
            except ValueError:
                # Retain bounded root bytes even when their JSON is malformed.
                receipt = None
            if identity(os.fstat(control)) != identity(info) or identity(
                os.stat(".native-control", dir_fd=home, follow_symlinks=False)
            ) != identity(info):
                msg = "Transport proof control directory changed during collection"
                raise NativeError(msg)
            return {
                "binding": binding,
                "receipt": receipt,
                "bytes_base64": base64.b64encode(data).decode("ascii"),
                "observation": {
                    "source": "root-owned-durable-control",
                    "control": identity(info),
                    "current_compositor": "unobserved",
                    "live_fd_inspection": "phase-time root facts, not fresh host facts",
                },
            }

    def _collect_transport_evidence(
        self,
        state: OwnedState,
        pin: dict[str, object],
        files: dict[str, object],
        result: dict[str, object],
    ) -> None:
        """Keep the root-plane refusal separate from retained application files."""
        if (
            self.request.get("transport_diagnostic") is True
            and self.request.get("transport_full") is True
            and (
                "transport-probe.json" in files
                or (
                    self.request.get("display_backend") == "xwayland-openbox"
                    and self.request.get("transport_binding") is not None
                )
            )
        ):
            try:
                observed = self._transport_observation(state, pin)
                result["transport_root"] = observed
                if (
                    self.request.get("display_backend") == "xwayland-openbox"
                    and record(observed.get("receipt")).get("status")
                    == "terminal-fault"
                ):
                    observed["terminal_lifecycle"] = self.observe_startup()
                    self._legacy_terminal_kernel(
                        state=state, pin=pin, observed=observed
                    )
            except FileNotFoundError as error:
                if "transport-probe.json" in files:
                    result["transport_inspection_failure"] = private_error(
                        "inspect-transport-root",
                        error,
                        {"case_id": state.run_id},
                    )
            except (NativeError, OSError, ValueError) as error:
                # Application files survive independently of failed root collection.
                result["transport_inspection_failure"] = private_error(
                    "inspect-transport-root",
                    error,
                    {"case_id": state.run_id},
                )

    @staticmethod
    def _legacy_retired_publication(
        state: OwnedState,
        pin: dict[str, object],
        observed: dict[str, object],
        inspection: dict[str, object],
        home: int,
    ) -> bool:
        """Prove whole-udev path absence through the unchanged owned home."""
        if record(observed.get("terminal_lifecycle")).get("container") != "absent":
            msg = "Legacy publication retirement requires container absence"
            raise NativeError(msg)
        inspection["operation"] = "owned-home-recheck"
        checked = state.checked(pin)
        try:
            if identity(os.fstat(home)) != identity(os.fstat(checked)):
                msg = "Legacy terminal home changed"
                raise NativeError(msg)
            inspection["home_rechecked"] = True
            try:
                os.stat("udev", dir_fd=checked, follow_symlinks=False)
            except FileNotFoundError:
                inspection["metadata_absence"] = {
                    "publication": "retired-udev",
                    "parent": inspection["observed_home"],
                }
                return True
        finally:
            os.close(checked)
        msg = "Legacy terminal publication reappeared"
        raise NativeError(msg)

    @staticmethod
    def _legacy_terminal_metadata(
        state: OwnedState,
        pin: dict[str, object],
        observed: dict[str, object],
        inspection: dict[str, object],
        metadata: str,
    ) -> bool:
        """Keep live-directory identity strict; recognize Wolf's whole-tree teardown."""
        with ExitStack() as handles:
            inspection["operation"] = "owned-home"
            inspection["expected_home"] = pin.get("home")
            home = state.checked(pin)
            handles.callback(os.close, home)
            inspection["observed_home"] = identity(os.fstat(home))
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            inspection["operation"] = "udev-directory-open"
            try:
                udev = os.open("udev", flags, dir_fd=home)
            except FileNotFoundError:
                return Operations._legacy_retired_publication(
                    state, pin, observed, inspection, home
                )
            handles.callback(os.close, udev)
            inspection["operation"] = "metadata-directory-open"
            # DATA alone disappearing lacks an original udev-parent pin.
            directory = os.open("data", flags, dir_fd=udev)
            handles.callback(os.close, directory)
            inspection["operation"] = "metadata-directory-identity"
            receipt = record(observed.get("receipt"))
            removal = record(record(receipt.get("removals")).get("final"))
            expected = removal.get("metadata_directory")
            inspection["expected_metadata_directory"] = expected
            actual = identity(os.fstat(directory))
            inspection["observed_metadata_directory"] = actual
            if actual != expected:
                msg = "Legacy terminal metadata directory changed"
                raise NativeError(msg)
            inspection["operation"] = "metadata-entry-stat"
            try:
                os.stat(metadata, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                return True
            else:
                return False

    @staticmethod
    def _legacy_terminal_source(observed: dict[str, object]) -> tuple[str, int]:
        """Validate the independently retained final device before kernel queries."""
        receipt = record(observed.get("receipt"))
        final = record(record(receipt.get("preparation")).get("final"))
        name = text(record(final.get("source")).get("sysname"))
        devt = final.get("devt")
        if re.fullmatch(r"input[0-9]+", name) is None or type(devt) is not int:
            msg = "Invalid legacy terminal kernel pin"
            raise NativeError(msg)
        return name, devt

    @staticmethod
    def _legacy_terminal_kernel(
        *, state: OwnedState, pin: dict[str, object], observed: dict[str, object]
    ) -> None:
        """Join the same publication, retaining only actually reached failure facts."""
        inspection: dict[str, object] = {"operation": "source-pin"}
        observed["terminal_kernel_inspection"] = inspection
        try:
            name, devt = Operations._legacy_terminal_source(observed)
            metadata = f"c{os.major(devt)}:{os.minor(devt)}"
            metadata_absent = Operations._legacy_terminal_metadata(
                state, pin, observed, inspection, metadata
            )
            inspection["operation"] = "sysfs-observation"
            try:
                os.lstat(Path("/sys/devices/virtual/input") / name)
            except FileNotFoundError:
                sysfs_absent = True
            else:
                sysfs_absent = False
            observed["terminal_kernel"] = {
                "sysname": name,
                "devt": devt,
                "sysfs_absent": sysfs_absent,
                "metadata_absent": metadata_absent,
            }
            inspection["operation"] = "complete"
        except (NativeError, OSError, ValueError) as error:
            inspection["exception_class"] = type(error).__name__
            inspection["errno"] = error.errno if isinstance(error, OSError) else None
            raise

    def _stock_game_receipt(
        self,
        *,
        state: OwnedState,
        pin: dict[str, object],
        paired: bool,
        required: tuple[str, ...],
        result: dict[str, object],
    ) -> None:
        """Read each original; only a missing file can be excused by stage."""
        with ExitStack() as handles:
            home = state.checked(pin)
            handles.callback(os.close, home)
            control = open_directory(state.path / ".native-control")
            handles.callback(os.close, control)
            info = os.fstat(control)
            if (
                identity(info) != pin.get("control")
                or (info.st_uid, info.st_gid) != (0, 0)
                or info.st_mode & 0o022
            ):
                msg = "Stock receipt control directory identity changed"
                raise NativeError(msg)
            receipts: dict[str, object] = {}
            names = [("fresh", "stock-game-stop.json")]
            if paired:
                names.append(("cold", "stock-game-stop-cold.json"))
            for phase, name in names:
                try:
                    if phase not in required:
                        try:
                            os.stat(name, dir_fd=control, follow_symlinks=False)
                        except FileNotFoundError:
                            continue
                    receipts[phase] = record(
                        json.loads(read_at(control, name, 65536, owner=(0, 0)))
                    )
                except (NativeError, OSError, ValueError) as error:
                    result.setdefault(
                        "stock_game_stop_receipt_failure",
                        _stock_game_receipt_failure(error),
                    )
            if identity(
                os.stat(".native-control", dir_fd=home, follow_symlinks=False)
            ) != identity(info):
                msg = "Stock receipt control directory changed during collection"
                raise NativeError(msg)
            if receipts:
                result["stock_game_stop_receipt"] = (
                    receipts if paired else receipts["fresh"]
                )

    def _stock_game_receipt_definition(self, state: OwnedState) -> CaseDefinition:
        """Require the callback recipe to match the owned state and selection."""
        definition = get_case(text(self.request.get("canonical_id")))
        if (
            definition.probe != "emulator"
            or definition.legacy_name not in STOCK_GAME_RECEIPT_CASES
            or not state.run_id.endswith("-" + definition.legacy_name)
            or not definition.applicable(ImageSelection.from_record(self.request))
        ):
            message = "Stock gameStop receipt does not match the owned case"
            raise NativeError(message)
        return definition

    def _collect_stock_game_receipt(
        self,
        *,
        state: OwnedState,
        pin: dict[str, object],
        probe: bytes,
        result: dict[str, object],
    ) -> None:
        """Join receipt obligations to the owned canonical emulator recipe."""
        try:
            definition = self._stock_game_receipt_definition(state)
            # A malformed app report must not excuse a missing root receipt
            # or stop acquisition of one that is present.
            report: dict[str, object] = {}
            with suppress(NativeError, ValueError):
                report = record(json.loads(probe))
            self._stock_game_receipt(
                state=state,
                pin=pin,
                paired=definition.legacy_name == "xbox360-xenia-canary",
                required=required_stock_game_receipt_phases(definition, report),
                result=result,
            )
        except (NativeError, OSError, ValueError) as error:
            result.setdefault(
                "stock_game_stop_receipt_failure", _stock_game_receipt_failure(error)
            )

    def _selected_evidence(self, state: OwnedState) -> list[str]:
        """Admit finite names and bind private case receipts to their recipes."""
        selected = [text(name) for name in sequence(self.request.get("files"))]
        if (
            len(selected) > len(SELECTED_EVIDENCE)
            or len(selected) != len(set(selected))
            or any(name not in SELECTED_EVIDENCE for name in selected)
        ):
            message = "Invalid selected evidence name"
            raise NativeError(message)
        restricted = XENIA_WINEBUS_EVIDENCE.intersection(selected)
        if PROVIDER_ACTOR_FILE in selected:
            restricted = restricted | {PROVIDER_ACTOR_FILE}
        if not restricted:
            return selected
        message = (
            "DuckStation actor receipt does not match case or release"
            if PROVIDER_ACTOR_FILE in restricted
            else "Canary Winebus receipt does not match case or release"
        )
        identifier = self.request.get("canonical_id")
        if not isinstance(identifier, str):
            raise NativeError(message)
        try:
            definition = get_case(identifier)
            selection = ImageSelection.from_record(self.request)
        except ValueError as error:
            raise NativeError(message) from error
        if (
            not definition.applicable(selection)
            or not state.run_id.endswith("-" + definition.legacy_name)
            or not restricted.issubset(
                item.name for item in definition.evidence(selection)
            )
        ):
            raise NativeError(message)
        return selected

    @staticmethod
    def _read_selected_evidence(
        directory: int,
        name: str,
        collected_bytes: int,
        owner: tuple[int, int],
    ) -> bytes:
        """Admit aggregate quota before one bounded original evidence read."""
        if (
            collected_bytes
            + os.stat(
                name,
                dir_fd=directory,
                follow_symlinks=False,
            ).st_size
            > 256 * 1024**2
        ):
            message = "Case collection byte quota exceeded"
            raise NativeError(message)
        return read_at(
            directory=directory,
            name=name,
            maximum=(
                MAX_PROVIDER_ACTOR_BYTES
                if name == PROVIDER_ACTOR_FILE
                else MAX_TRANSPORT_STDERR_BYTES
                if name in TRANSPORT_STDERR_FILES
                else 16 * 1024 * 1024
            ),
            owner=owner,
        )

    def collect_evidence(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Read independently completed allowlisted owned evidence files."""
        evidence = open_directory(state.path / ".native-evidence")
        files: dict[str, object] = {}
        emulator_probe: bytes | None = None
        collected_bytes = 0
        collection_failures: list[dict[str, object]] = []
        try:
            info = os.fstat(evidence)
            if identity(info) != pin.get("evidence"):
                msg = "Evidence directory changed before collection"
                raise NativeError(msg)
            selected = self._selected_evidence(state)
            unavailable: list[str] = []
            # Final names are exclusive atomic publications. A final report
            # is not a completion barrier for independently completed files.
            for name in selected:
                try:
                    data = self._read_selected_evidence(
                        directory=evidence,
                        name=name,
                        collected_bytes=collected_bytes,
                        owner=(info.st_uid, info.st_gid),
                    )
                except FileNotFoundError:
                    continue
                except (NativeError, OSError, ValueError) as error:
                    unavailable.append(name)
                    # Retain typed original acquisition facts independently of
                    # already collected original bytes.
                    files_error: dict[str, object] = {
                        "operation": "read-selected-artifact",
                        "name": name,
                        "class": type(error).__name__,
                        "message": str(error),
                        "errno": error.errno if isinstance(error, OSError) else None,
                    }
                    collection_failures.append(files_error)
                    continue
                collected_bytes += len(data)
                files[name] = base64.b64encode(data).decode("ascii")
                if name == "emulator-probe.json":
                    emulator_probe = data
        finally:
            os.close(evidence)
        result: dict[str, object] = {
            "files": files,
            "unavailable": unavailable,
            "collection_failures": collection_failures,
        }
        if (
            self.request.get("keyboard_diagnostic") is True
            and "frontend-probe.json" in files
        ):
            try:
                result["keyboard_source"] = self.docker_inspect_runtime().get(
                    "keyboard_source"
                )
            except (NativeError, OSError, ValueError) as error:
                # A refused live join must not discard completed private files.
                result["keyboard_inspection_failure"] = private_error(
                    "inspect-keyboard-source",
                    error,
                    {"case_id": state.run_id},
                )
        self._collect_transport_evidence(state, pin, files, result)
        if (
            self.request.get("display_backend") == "stock-labwc"
            and any(
                state.run_id.endswith("-" + name) for name in STOCK_GAME_RECEIPT_CASES
            )
            and emulator_probe is not None
        ):
            self._collect_stock_game_receipt(
                state=state, pin=pin, probe=emulator_probe, result=result
            )
        if ("startup.json" in selected and "startup.json" not in files) or (
            self.request.get("observe_incomplete") is True
            and not any(
                name.endswith("-probe.json") and name in files for name in selected
            )
        ):
            result["startup_observation"] = self.observe_startup()
        return result

    @staticmethod
    def _require_revoked_lease(state: OwnedState, pin: dict[str, object]) -> None:
        """Recheck the original home/control capability and require no input grant."""
        home = state.checked(pin)
        os.close(home)
        control = open_directory(state.path / ".native-control")
        try:
            if identity(os.fstat(control)) != pin.get("control"):
                msg = "Control directory changed before lobby completion"
                raise NativeError(msg)
            try:
                os.stat("lease", dir_fd=control, follow_symlinks=False)
            except FileNotFoundError:
                return
            msg = "Input lease remains before lobby completion"
            raise NativeError(msg)
        finally:
            os.close(control)

    def _require_unused_state(
        self, state: OwnedState, snapshot: dict[str, object]
    ) -> None:
        """Keep resource absence identical for cleanup and concurrent completion."""
        for container_value in sequence(snapshot.get("containers")):
            container = record(container_value)
            if container.get("owner") == self.request.get("token") or any(
                Path(text(source)).is_relative_to(state.path)
                for source in sequence(container.get("home"))
            ):
                msg = "Container may still use disposable state"
                raise NativeError(msg)
        for lobby_value in sequence(snapshot.get("lobbies")):
            lobby = record(lobby_value)
            if lobby.get("name") == self.request.get("case_id") or lobby.get(
                "runner"
            ) == self.request.get("runner"):
                msg = "Lobby may still use disposable state"
                raise NativeError(msg)

    def _confirm_lobby_disappearance(
        self, state: OwnedState, pin: dict[str, object], initial: dict[str, object]
    ) -> dict[str, object]:
        """Withdraw no authority: independently prove absence after the exact error."""
        if self.request.get("startup_resolved") is not True:
            msg = "Unresolved startup forbids lobby completion"
            raise NativeError(msg)
        fresh = self.snapshot()
        try:
            before = require_service_health(initial.get("health"))
            after = require_service_health(fresh.get("health"))
        except AudioObservationError as error:
            message = "Independent service health changed during lobby completion"
            raise NativeError(message) from error
        if any(after.get(key) != before[key] for key in ("wolf_id", "wolf_started")):
            msg = "Independent service health changed during lobby completion"
            raise NativeError(msg)
        self._require_unused_state(state, fresh)
        if any(
            record(row).get("id") == self.request.get("lobby_id")
            for row in sequence(fresh.get("lobbies"))
        ):
            msg = "Original lobby remains after its missing-ID response"
            raise NativeError(msg)
        if self.exact_container_present(text(self.request.get("container_id"))):
            msg = "Original container remains after lobby completion"
            raise NativeError(msg)
        self._require_revoked_lease(state, pin)
        return {"already_absent": True}

    def stop_lobby(
        self, _state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Stop only the exact observed lobby identity."""
        wanted = text(self.request.get("lobby_id"))
        initial = self.snapshot()
        matches = [
            v for v in sequence(initial.get("lobbies")) if record(v).get("id") == wanted
        ]
        if not matches:
            return {"already_absent": True}
        if (
            len(matches) != 1
            or record(matches[0]).get("runner") != self.request.get("runner")
            or record(matches[0]).get("name") != self.request.get("case_id")
            or record(matches[0]).get("profile") != self.request.get("profile")
        ):
            msg = "Lobby identity changed before stop"
            raise NativeError(msg)
        result = self.api(
            "lobbies/stop",
            {"lobby_id": wanted, "pin": self.request.get("lobby_pin")},
        )
        if result.get("success") is True:
            return result
        return self._confirm_lobby_disappearance(_state, _pin, initial)

    def stop_container(
        self, _state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Stop the exact owned container and resolve concurrent absence."""
        if not self.owned_container(allow_absent=True):
            return {"already_absent": True}
        try:
            self.docker("stop", "--time", "3", text(self.request.get("container_id")))
        except NativeError:
            if self.exact_container_present(text(self.request.get("container_id"))):
                raise
            return {"already_absent": True}
        return {"confirmed": True}

    def remove_container(
        self, _state: OwnedState, _pin: dict[str, object]
    ) -> dict[str, object]:
        """Remove only a proven stopped owned container."""
        container = self.owned_container(allow_absent=True)
        if not container:
            return {"already_absent": True}
        status = record(container.get("State"))
        if status.get("Running") is not False or status.get("Paused") is not False:
            msg = "Refusing to remove a running or unknown container"
            raise NativeError(msg)
        try:
            self.docker("rm", text(self.request.get("container_id")))
        except NativeError:
            if self.exact_container_present(text(self.request.get("container_id"))):
                raise
            return {"already_absent": True}
        return {"confirmed": True}

    def remove_state(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Remove pinned state only after independent process/lobby absence proof."""
        if self.request.get("startup_resolved") is not True:
            msg = "Unresolved startup forbids state removal"
            raise NativeError(msg)
        snapshot = self.snapshot()
        self._require_unused_state(state, snapshot)
        state.remove(pin)
        return {"removed": True}

    def _provider_preflight(self) -> dict[str, object]:
        """Translate provider refusal without losing its original private cause."""
        try:
            return provider_preflight(self)
        except ProviderError as error:
            message = "Required renderer provider prerequisites failed"
            raise NativeError(message) from error

    def _provider_observe(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Observe only an already checked owned allocation and exact game actor."""
        try:
            return observe_provider(self, state, pin)
        except ProviderError as error:
            message = "Required renderer provider observation failed"
            raise NativeError(message) from error

    def _retention_snapshot_path(
        self,
        state: OwnedState,
        snapshot: object,
        mounts: list[object],
    ) -> Path:
        """Admit a frozen original upload's ownership and exact mount layout."""
        saved = record(self.request.get("retention_snapshot"))
        if set(saved) != {"snapshot", "pin"} or saved["snapshot"] != snapshot:
            message = "Original development snapshot pin is unavailable"
            raise NativeError(message)
        snapshot_pin = _retention_pin(saved["pin"], stat.S_IFDIR)
        if snapshot_pin[3] != os.geteuid():
            message = "Original development snapshot ownership differs"
            raise NativeError(message)
        runtime: Path | None = None
        for value in mounts:
            mount = record(value)
            source = Path(text(mount.get("source")))
            destination = Path(text(mount.get("destination")))
            expected_runtime = source.parent
            if len(expected_runtime.parents) < _SNAPSHOT_LAYOUT_PARENTS:
                message = "Original development snapshot layout differs"
                raise NativeError(message)
            home = expected_runtime.parents[2]
            if (
                set(mount) != {"source", "destination", "mode"}
                or mount["mode"] != "ro"
                or not source.is_absolute()
                or ".." in source.parts
                or home.parent != state.root / "test-runs"
                or re.fullmatch(r"[a-z0-9][a-z0-9-]{15,95}", home.name) is None
                or expected_runtime
                != home
                / ".native-control"
                / ("development-" + text(snapshot))
                / "runtime"
                or destination != Path("/opt/gow-full-x86") / source.name
                or (runtime is not None and runtime != expected_runtime)
            ):
                message = "Original development snapshot layout differs"
                raise NativeError(message)
            runtime = expected_runtime
        if runtime is None:
            message = "Original development snapshot is missing"
            raise NativeError(message)
        return runtime.parent

    @staticmethod
    def _retention_resource_ids(resources: dict[str, object]) -> None:
        """Admit complete bounded original container and lobby identifiers."""
        for name in ("containers", "lobbies"):
            values = sequence(resources.get(name))
            if (
                len(values) > _MAX_RETENTION_RESOURCES
                or any(
                    not isinstance(value, str)
                    or len(value) > _MAX_RETENTION_ID_CHARS
                    or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]*", value) is None
                    for value in values
                )
                or len(set(values)) != len(values)
            ):
                message = "Invalid original retention resource identities"
                raise NativeError(message)
            if name == "containers" and any(
                re.fullmatch(r"[a-f0-9]{64}", text(value)) is None for value in values
            ):
                message = "Invalid original retention container identity"
                raise NativeError(message)

    def _retention_resources(
        self, state: OwnedState
    ) -> tuple[dict[str, object], list[Path]]:
        """Admit bounded original resource IDs and derived frozen snapshot paths."""
        resources = record(self.request.get("retention_resources"))
        if set(resources) != {
            "containers",
            "lobbies",
            "development_snapshot",
            "shared_container",
        }:
            message = "Incomplete original retention resource identities"
            raise NativeError(message)
        self._retention_resource_ids(resources)
        for field, collection in (
            ("container_id", "containers"),
            ("lobby_id", "lobbies"),
        ):
            if self.request.get(field) is not None and self.request[
                field
            ] not in sequence(resources[collection]):
                message = "Original observed resource identity was omitted"
                raise NativeError(message)
        shared = resources.get("shared_container")
        if shared is not None and re.fullmatch(r"[a-f0-9]{64}", text(shared)) is None:
            message = "Invalid original shared container identity"
            raise NativeError(message)
        snapshot = resources.get("development_snapshot")
        if snapshot != self.request.get("development_snapshot"):
            message = "Original development snapshot identity differs"
            raise NativeError(message)
        candidates = [state.path]
        mounts = sequence(self.request.get("development_mounts", []))
        if snapshot is None:
            if (
                mounts
                or self.request.get("execution_mode", "packaged") != "packaged"
                or self.request.get("retention_snapshot") is not None
            ):
                message = "Missing original development snapshot identity"
                raise NativeError(message)
            return resources, candidates
        if (
            re.fullmatch(r"[a-f0-9]{32}", text(snapshot)) is None
            or self.request.get("execution_mode") != "development"
            or not mounts
            or len(mounts) > _MAX_DEVELOPMENT_MOUNTS
        ):
            message = "Invalid original development snapshot context"
            raise NativeError(message)
        candidates.append(
            self._retention_snapshot_path(
                state=state,
                snapshot=snapshot,
                mounts=mounts,
            )
        )
        return resources, candidates

    def _retention_bind_uses(
        self,
        *,
        matches: RetentionReferenceMatches,
        containers: list[dict[str, object]],
        shared: tuple[str, str, Path, Path] | None,
        shared_container: object,
    ) -> None:
        """Inspect every declared bind, including stopped and missing-path rows."""
        for container in containers:
            identifier = text(container.get("Id"))
            sources = container_bind_sources(container)
            host = record(container.get("HostConfig"))
            configs = [record(value) for value in sequence(host.get("Mounts") or [])]
            for mount in configs:
                if mount.get("Type") == "bind":
                    sources.append(text(mount.get("Source")))
            for source in sources:
                if not Path(source).is_absolute():
                    message = "Incomplete original container bind visibility"
                    raise NativeError(message)
                if (
                    shared is not None
                    and identifier == shared_container
                    and Path(source) == shared[2]
                ):
                    mounts = [record(value) for value in sequence(container["Mounts"])]
                    binds = sequence(host.get("Binds") or [])
                    if (
                        all(
                            mount.get("Destination") == str(shared[3])
                            for mount in mounts
                            if mount.get("Type") == "bind"
                            and mount.get("Source") == source
                        )
                        and all(
                            text(bind).split(":")[1] == str(shared[3])
                            for bind in binds
                            if text(bind).split(":")[0] == source
                        )
                        and all(
                            mount.get("Target") == str(shared[3])
                            for mount in configs
                            if mount.get("Type") == "bind"
                            and mount.get("Source") == source
                        )
                    ):
                        continue
                matches.add(source, "container bind", broad=True)

    def _require_snapshot_unused(
        self,
        *,
        state: OwnedState,
        allocation: dict[str, object],
        upload: SnapshotUpload,
        original: list[int],
    ) -> None:
        """Require actual snapshot-specific non-use without excluding its owner.

        The only candidate is the fixed original snapshot directory. Its parent
        state and ordinary verified Wolf root may remain, but any snapshot bind,
        mount alias, process reference, replacement or incomplete scan refuses.
        """
        try:
            home = state.checked(allocation)
            os.close(home)
            saved = upload.checked()
            descriptor = open_directory(upload.path)
            try:
                if (
                    identity(os.fstat(descriptor)) != original
                    or saved.get("directory") != original[:2]
                ):
                    message = (
                        "Original development snapshot retirement identity changed"
                    )
                    raise NativeError(message)
            finally:
                os.close(descriptor)
            machine = retention_target_identity()
            containers = self.inspect_all()
            selected = self.request.get("wolf_container")
            wolves = [
                container
                for container in containers
                if isinstance(selected, str)
                and (
                    container.get("Id") == selected
                    or container.get("Name") == "/" + selected
                )
                and any(
                    record(mount).get("Type") == "bind"
                    and record(mount).get("Source") == str(state.root)
                    and record(mount).get("Destination")
                    == self.request.get("local_root")
                    for mount in sequence(container.get("Mounts"))
                )
            ]
            if len(wolves) > 1:
                message = "Shared snapshot root binding is ambiguous"
                raise NativeError(message)
            shared_id = text(wolves[0].get("Id")) if wolves else None
            resources: dict[str, object] = {
                "shared_container": shared_id,
                "lobbies": [],
            }
            shared = (
                self._retention_shared(state, resources, containers)
                if shared_id is not None
                else None
            )
            matches = RetentionReferenceMatches(
                root=state.root,
                candidates=[upload.path],
                inodes={(original[0], original[1]): upload.path},
                shared=shared,
            )
            self._retention_bind_uses(
                matches=matches,
                containers=containers,
                shared=shared,
                shared_container=shared_id,
            )
            scan_local(matches, Path("/proc"), Path("/sys"))
            if matches.protected:
                message = "Development snapshot has resource consumers: " + "; ".join(
                    sorted(set(matches.protected.values()))
                )
                raise NativeError(message)
            fresh = self.inspect_all()
            if any(_inventory_difference(containers, fresh).values()) or (
                shared_id is not None
                and self._retention_shared(state, resources, fresh) != shared
            ):
                message = "Development snapshot resource visibility changed"
                raise NativeError(message)
            if retention_target_identity() != machine:
                message = "Development snapshot target identity changed"
                raise NativeError(message)
            home = state.checked(allocation)
            os.close(home)
            saved = upload.checked()
            descriptor = open_directory(upload.path)
            try:
                if (
                    identity(os.fstat(descriptor)) != original
                    or saved.get("directory") != original[:2]
                ):
                    message = (
                        "Original development snapshot changed during non-use "
                        "observation"
                    )
                    raise NativeError(message)
            finally:
                os.close(descriptor)
        except (ReferenceVisibilityError, OSError, ValueError) as error:
            message = "Development snapshot non-use visibility is incomplete"
            raise NativeError(message) from error

    def _retention_shared(
        self,
        state: OwnedState,
        resources: dict[str, object],
        containers: list[dict[str, object]],
    ) -> tuple[str, str, Path, Path] | None:
        """Prove the actual original Wolf bind using its current process root."""
        local = Path(text(self.request.get("local_root")))
        if not local.is_absolute() or ".." in local.parts:
            message = "Invalid original shared local root"
            raise NativeError(message)
        shared = resources.get("shared_container")
        if shared is None:
            if local != state.root or sequence(resources["lobbies"]):
                message = "Original shared-root binding is unavailable"
                raise NativeError(message)
            return None
        matches = [
            container for container in containers if container.get("Id") == shared
        ]
        if len(matches) != 1:
            message = "Original shared container is unavailable"
            raise NativeError(message)
        container = matches[0]
        mappings = [record(value) for value in sequence(container.get("Mounts"))]
        wanted = [
            mount
            for mount in mappings
            if mount.get("Type") == "bind"
            and mount.get("Destination") == str(local)
            and mount.get("Source") == str(state.root)
            and mount.get("RW") is True
        ]
        status = record(container.get("State"))
        pid = status.get("Pid")
        if (
            len(wanted) != 1
            or status.get("Running") is not True
            or type(pid) is not int
            or not 0 < pid <= MAX_PROCESS_ID
        ):
            message = "Original shared-root process binding is unavailable"
            raise NativeError(message)
        process = Path("/proc") / str(pid)
        process_info = (process / "root").stat()
        namespace = str((process / "ns/mnt").readlink())
        process_root = f"{process_info.st_dev}:{process_info.st_ino}"
        descriptor = open_directory(state.root)
        try:
            root = os.fstat(descriptor)
        finally:
            os.close(descriptor)
        if identity((process / "root" / local.relative_to("/")).stat()) != identity(
            root
        ):
            message = "Original shared-root backing differs"
            raise NativeError(message)
        host_rows = parse_mountinfo(
            Path("/proc/self/mountinfo").read_text(encoding="utf-8")
        )
        covering = [row for row in host_rows if state.root.is_relative_to(row[2])]
        if not covering:
            message = "Original shared-root mount provenance is unavailable"
            raise NativeError(message)
        device, backing, point, _options = max(
            covering, key=lambda row: len(Path(row[2]).parts)
        )
        backing_root = Path(backing) / state.root.relative_to(point)
        rows = parse_mountinfo((process / "mountinfo").read_text(encoding="utf-8"))
        exact = [
            row
            for row in rows
            if row[0] == device
            and Path(row[1]) == backing_root
            and Path(row[2]) == local
        ]
        if len(exact) != 1:
            message = "Original shared-root mount provenance differs"
            raise NativeError(message)
        # Extra aliases of this same root are consumers, not the ordinary Wolf
        # root exposure. Do not let the namespace exemption conceal them.
        if any(
            row[0] == device and Path(row[1]) == backing_root and Path(row[2]) != local
            for row in rows
        ):
            message = "Original shared root has another live mount alias"
            raise NativeError(message)
        return namespace, process_root, state.root, local

    def _retention_parent_roots(self) -> list[dict[str, object]]:
        """Admit only original fixed parent-input producer capabilities."""
        roots = sequence(self.request.get("retention_parent_roots", []))
        if len(roots) > _MAX_RETENTION_RESOURCES:
            message = "Original parent root inventory exceeds bound"
            raise NativeError(message)
        admitted: dict[str, dict[str, object]] = {}
        fields = {
            "schema",
            "root",
            "device",
            "inode",
            "uid",
            "token",
            "owner",
            "image",
            "build_id",
            "required_cases",
            "creator_pid",
            "creator_start",
            "boot_id",
        }
        for value in roots:
            pin = record(value)
            root = text(pin.get("root"))
            if (
                set(pin) != fields
                or type(pin.get("schema")) is not int
                or pin["schema"] != 1
                or len(root) > _MAX_RETENTION_ID_CHARS
                or re.fullmatch(r"/tmp/gp-[A-Za-z0-9_-]+", root) is None  # noqa: S108 - exact owned namespace validation; original pins remain required.
                or any(
                    type(pin.get(key)) is not int
                    for key in (
                        "device",
                        "inode",
                        "uid",
                        "creator_pid",
                        "required_cases",
                    )
                )
                or pin["uid"] != os.geteuid()
                or pin["image"] != self.request.get("image")
                or pin["build_id"] != self.request.get("build_id")
                or re.fullmatch(r"[a-f0-9]{64}", text(pin.get("token"))) is None
                or re.fullmatch(r"[a-f0-9]{32}", text(pin.get("owner"))) is None
                or re.fullmatch(r"[1-9][0-9]{0,31}", text(pin.get("creator_start")))
                is None
                or re.fullmatch(
                    r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",
                    text(pin.get("boot_id")),
                )
                is None
            ):
                message = "Original parent root capability differs"
                raise NativeError(message)
            _retention_pin(
                [pin["device"], pin["inode"], stat.S_IFDIR, pin["uid"], 0], stat.S_IFDIR
            )
            creator, required = pin["creator_pid"], pin["required_cases"]
            if (
                type(creator) is not int
                or not 0 < creator <= MAX_PROCESS_ID
                or type(required) is not int
                or not 1 <= required <= _MAX_PARENT_CASES
            ):
                message = "Original parent root creator or case identity differs"
                raise NativeError(message)
            if root in admitted and admitted[root] != pin:
                message = "Original parent root identities conflict"
                raise NativeError(message)
            admitted[root] = pin
        return list(admitted.values())

    @staticmethod
    def _retention_upload_mounts(
        state: OwnedState,
        original: dict[str, object],
        owner: dict[str, object],
        snapshot: dict[str, object],
        resources: dict[str, object],
    ) -> None:
        """Join the first uploaded mounts only to their original unbound allocation."""
        if (
            original.get("development_snapshot") is not None
            or original.get("development_mounts") not in (None, [])
            or original.get("retention_snapshot") not in (None, snapshot)
            or resources["development_snapshot"] is not None
        ):
            message = "Original uploaded snapshot identity cannot be replaced"
            raise NativeError(message)
        runtime = (
            state.path
            / ".native-control"
            / ("development-" + text(snapshot["snapshot"]))
            / "runtime"
        )
        mounts = sequence(owner.get("development_mounts"))
        if not mounts or len(mounts) > _MAX_DEVELOPMENT_MOUNTS:
            message = "Original uploaded mount inventory is unavailable"
            raise NativeError(message)
        for mount in mounts:
            source = Path(text(record(mount).get("source")))
            if source.parent != runtime:
                message = "Original upload is outside its allocated state"
                raise NativeError(message)

    def _retention_uploaded_observation(
        self,
        *,
        state: OwnedState,
        original: dict[str, object],
        core: set[str],
    ) -> dict[str, object]:
        """Join an unchanged allocation with a separately saved original upload."""
        binding_fields = ("development_snapshot", "development_mounts")
        changed = any(
            original.get(key) != self.request.get(key) for key in binding_fields
        )
        value = self.request.get("retention_upload")
        if not changed and value is None:
            return original
        proof = record(value)
        if set(proof) != {"request", "snapshot"}:
            message = "Original uploaded lifecycle proof is unavailable"
            raise NativeError(message)
        owner = record(proof["request"])
        configuration = record(owner.get("configuration"))
        snapshot = record(proof["snapshot"])
        resources = record(original.get("retention_resources"))
        if set(resources) != {
            "containers",
            "lobbies",
            "development_snapshot",
            "shared_container",
        }:
            message = "Original allocation resource identities are incomplete"
            raise NativeError(message)
        readonly = self.request.get("action") == "retention_inspect"
        projected = {"target_identity"}
        if readonly and resources["shared_container"] is None:
            if self.request.get("local_root") != original.get(
                "local_root"
            ) or original.get("local_root") != str(state.root):
                message = "Original readonly root projection differs"
                raise NativeError(message)
            projected.add("local_root")
        public_identity = (
            None
            if readonly and self.request.get("target_kind") == "ssh"
            else self.request.get("target_identity")
        )
        immutable = ("canonical_id", "local_namespace", "execution_mode")
        configuration_fields = {
            "image",
            "build_id",
            "host_root",
            "uid",
            "gid",
            "target_kind",
            "target",
            "target_identity",
            "local_namespace",
            "local_root",
            "execution_mode",
            "development_snapshot",
            "development_mounts",
        }
        if (
            not core.issubset(owner)
            or any(owner[key] != original[key] for key in core)
            or any(owner.get(key) != original.get(key) for key in immutable)
            or not configuration_fields.issubset(configuration)
            or any(
                configuration[key] != owner.get(key)
                or (
                    key not in projected and configuration[key] != self.request.get(key)
                )
                for key in configuration_fields
            )
            or configuration["target_identity"] != public_identity
            or any(owner.get(key) != self.request.get(key) for key in binding_fields)
            or original.get("execution_mode") != "development"
            or set(snapshot) != {"snapshot", "pin"}
            or snapshot["snapshot"] != owner.get("development_snapshot")
            or re.fullmatch(r"[a-f0-9]{32}", text(snapshot.get("snapshot"))) is None
        ):
            message = "Original uploaded lifecycle bindings differ"
            raise NativeError(message)
        snapshot_pin = _retention_pin(snapshot["pin"], stat.S_IFDIR)
        if snapshot_pin[3] != os.geteuid():
            message = "Original uploaded snapshot ownership differs"
            raise NativeError(message)
        if changed:
            self._retention_upload_mounts(
                state=state,
                original=original,
                owner=owner,
                snapshot=snapshot,
                resources=resources,
            )
        elif original.get("retention_snapshot") not in (None, snapshot):
            message = "Original uploaded snapshot receipt differs"
            raise NativeError(message)
        # This is a read-only join of two historical facts. Neither durable
        # record is relabeled, and no current filesystem stat supplies a pin.
        return {
            **original,
            "development_snapshot": owner["development_snapshot"],
            "development_mounts": owner["development_mounts"],
            "retention_snapshot": snapshot,
            "retention_resources": {
                **resources,
                "development_snapshot": snapshot["snapshot"],
            },
        }

    def _original_retention_observation(
        self,
        state: OwnedState,
    ) -> tuple[dict[str, object], dict[str, object]]:
        """Validate the allocation and independent original lifecycle facts."""
        original = record(self.request.get("retention_original"))
        required = {
            "case_id",
            "token",
            "pin",
            "root_pin",
            "image",
            "build_id",
            "host_root",
            "uid",
            "gid",
            "target_kind",
            "target",
        }
        if (
            not required.issubset(original)
            or any(original[key] != self.request.get(key) for key in required)
            or any(
                original.get(key) != self.request.get(key)
                for key in ("canonical_id", "local_namespace", "execution_mode")
            )
        ):
            message = "Original retained resource capability differs"
            raise NativeError(message)
        observation = self._retention_uploaded_observation(
            state=state, original=original, core=required
        )
        machine = original.get("retention_target_identity")
        if machine is None:
            machine = original.get("target_identity")
        if (
            not isinstance(machine, dict)
            or any(not isinstance(key, str) for key in machine)
            or set(machine) != {"machine_id"}
            or self.request.get("retention_target_identity") not in (None, machine)
        ):
            message = "Original retained target identity is unavailable"
            raise NativeError(message)
        return observation, record(machine)

    def _already_absent_image_state(
        self,
        state: OwnedState,
        pin: dict[str, object],
    ) -> dict[str, object]:
        """Observe repeated cleanup only under the matching original capability."""
        observation, machine = self._original_retention_observation(state)

        def require_absent() -> None:
            if self.request.get("target_kind") == "local":
                descriptor = LocalNamespace(self.request).checked()
                os.close(descriptor)
            for path, key in ((state.root, "root"), (state.path.parent, "parent")):
                expected = _retention_pin(pin.get(key), stat.S_IFDIR)
                descriptor = open_directory(path)
                try:
                    if identity(os.fstat(descriptor)) != expected:
                        message = "Original absent-state directory binding differs"
                        raise NativeError(message)
                    if key == "parent":
                        try:
                            os.stat(
                                state.run_id, dir_fd=descriptor, follow_symlinks=False
                            )
                        except FileNotFoundError:
                            pass
                        else:
                            message = (
                                "Original state is present during absence "
                                "reconciliation"
                            )
                            raise NativeError(message)
                finally:
                    os.close(descriptor)

        require_absent()
        request = self.request
        socket = self.socket
        try:
            # Borrow the historical envelope only for the same read-only
            # implementation. The current deadline and external observers stay
            # unchanged; no new allocation, permission or lease is reconstructed.
            self.request = {
                **observation,
                "action": "retention_inspect",
                "run_id": state.run_id,
                "target_identity": machine,
            }
            observed = self._inspect_retention(state_only=True)
        finally:
            self.request = request
            self.socket = socket
        self.system_operations.append(
            {
                "operation": "retention_inspect",
                "state_only": True,
                "settled_staging": False,
                "result": observed,
            }
        )
        if observed.get("complete") is not True or observed.get("protected") != []:
            message = (
                "Original absent state still has protected or unknown resource use"
            )
            raise NativeError(message)
        require_absent()
        return {"removed": True, "already_absent": True, "non_use_verified": True}

    def retention_inspect(self) -> dict[str, object]:
        """Inspect the entire original resource scope without authorizing effects."""
        if (
            self.request.get("retention_original") is None
            and self.request.get("retention_upload") is None
        ):
            return self._inspect_retention()
        state = self.state()
        observation, machine = self._original_retention_observation(state)
        if (
            self.request.get("target_identity") != machine
            or self.request.get("run_id") != state.run_id
            or self.request.get("retention_snapshot")
            != observation.get("retention_snapshot")
            or self.request.get("retention_resources")
            != observation.get("retention_resources")
        ):
            message = "Original readonly lifecycle projection differs"
            raise NativeError(message)
        parent_roots = [
            *sequence(observation.get("retention_parent_roots", [])),
            *sequence(self.request.get("retention_parent_roots", [])),
        ]
        request, socket = self.request, self.socket
        try:
            self.request = {
                **observation,
                "action": "retention_inspect",
                "run_id": state.run_id,
                "target_identity": machine,
                "retention_parent_roots": parent_roots,
            }
            return self._inspect_retention()
        finally:
            self.request, self.socket = request, socket

    def _settled_staging_contract(self) -> None:
        settlement = record(self.request.get("staging_settlement"))
        intent = record(self.request.get("staging_intent"))
        fields = (
            "case_id",
            "token",
            "pin",
            "root_pin",
            "image",
            "build_id",
            "target_kind",
            "target",
            "host_root",
        )
        if (
            settlement.get("schema") != 1
            or settlement.get("cleanup_complete") is not True
            or settlement.get("status")
            not in (
                "passed",
                "failed",
                "blocked",
                "visual review pending",
                "reconciled",
            )
            or any(settlement.get(field) != self.request.get(field) for field in fields)
            or intent.get("schema") != 1
            or re.fullmatch(r"[a-f0-9]{32}", text(intent.get("operation"))) is None
            or not Path(text(intent.get("directory"))).is_absolute()
            or not Path(text(intent.get("original_run"))).is_absolute()
        ):
            message = (
                "Settled staging requires original terminal ownership and durable"
                " intent"
            )
            raise NativeError(message)
        if settlement["status"] != "reconciled":
            ended = settlement.get("ended_utc")
            if (
                not isinstance(ended, (int, float))
                or isinstance(ended, bool)
                or not math.isfinite(ended)
                or ended <= 0
            ):
                message = "Settled staging completion time is unavailable"
                raise NativeError(message)

    def _settled_staging_nonuse(
        self, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Inspect full original resource use, targeting only owned structure."""
        self._require_revoked_lease(state, pin)
        request, socket = self.request, self.socket
        try:
            original = record(request.get("retention_original"))
            machine = original.get("retention_target_identity")
            if machine is None:
                machine = original.get("target_identity")
            self.request = {
                **request,
                "action": "retention_inspect",
                "local_root": original.get("local_root"),
                "target_identity": machine,
            }
            observation, machine = self._original_retention_observation(state)
            self.request = {
                **observation,
                "action": "retention_inspect",
                "run_id": state.run_id,
                "target_identity": machine,
                "retention_parent_roots": [
                    *sequence(observation.get("retention_parent_roots", [])),
                    *sequence(request.get("retention_parent_roots", [])),
                ],
            }
            observed = self._inspect_retention(settled_staging=True)
        finally:
            self.request, self.socket = request, socket
        self.system_operations.append(
            {
                "operation": "retention_inspect",
                "state_only": False,
                "settled_staging": True,
                "result": observed,
            }
        )
        if observed.get("complete") is not True or sequence(observed.get("protected")):
            message = "Settled staging still has actual users or incomplete visibility"
            raise NativeError(message)
        self._require_revoked_lease(state, pin)
        return {
            **record(observed.get("structural_presence")),
            "development_snapshot": observation.get("development_snapshot"),
            "retention_snapshot": observation.get("retention_snapshot"),
        }

    def retire_settled_staging(self) -> dict[str, object]:
        """Sweep one settled original state without stop, lease revoke or adoption."""
        self._settled_staging_contract()
        state = self.state()
        pin = record(self.request.get("pin"))
        if self.request.get("target_kind") == "local" and state.root.exists():
            descriptor = LocalNamespace(self.request).checked()
            os.close(descriptor)
        try:
            descriptor = state.checked(pin)
        except FileNotFoundError:
            return self._already_absent_image_state(state, pin)
        os.close(descriptor)
        structural = self._settled_staging_nonuse(state, pin)
        snapshot_retired = False
        if structural.get("snapshot") is True:
            identifier = text(structural.get("development_snapshot"))
            upload = SnapshotUpload(state.path, identifier)
            if upload.checked().get("frozen") is not True:
                message = "Only an original frozen snapshot can be swept"
                raise NativeError(message)
            self.request["snapshot_id"] = identifier
            self.request["retention_snapshot"] = structural["retention_snapshot"]
            self.image_development_retire(state, pin)
            snapshot_retired = True
        self._settled_staging_nonuse(state, pin)
        result = self.image_remove_state(state, pin)
        return {
            **result,
            "non_use_verified": True,
            "snapshot_retired": snapshot_retired,
        }

    def _retention_original_pins(self, state: OwnedState) -> dict[str, object]:
        """Admit exact target, credentials and original allocation bindings."""
        if (
            self.request.get("run_id") != state.run_id
            or re.fullmatch(r"[a-f0-9]{64}", state.token) is None
            or state.uid > MAX_USER_ID
            or state.gid > MAX_USER_ID
            or len(str(state.root)) > _MAX_RETENTION_PATH_CHARS
            or str(state.root) != text(self.request.get("host_root"))
            or not state.root.is_absolute()
            or ".." in state.root.parts
            or state.root == Path("/")
            or self.request.get("target_kind") not in {"local", "ssh"}
            or len(text(self.request.get("target"))) > _MAX_RETENTION_TARGET_CHARS
            or re.fullmatch(r"sha256:[a-f0-9]{64}", text(self.request.get("image")))
            is None
            or re.fullmatch(r"[a-f0-9]{32}", text(self.request.get("build_id"))) is None
            or self.request.get("target_identity") != retention_target_identity()
        ):
            message = "Original retention target or allocation identity differs"
            raise NativeError(message)
        pins = record(self.request.get("pin"))
        if set(pins) != {"root", "parent", "home", "control", "evidence", "marker"}:
            message = "Incomplete original retention allocation pins"
            raise NativeError(message)
        for name in pins:
            pin = _retention_pin(
                pins[name], stat.S_IFREG if name == "marker" else stat.S_IFDIR
            )
            if name in {"home", "evidence"} and pin[3:] != [state.uid, state.gid]:
                message = "Original retention allocation credentials differ"
                raise NativeError(message)
            if name in {"parent", "control", "marker"} and pin[3] != os.geteuid():
                message = "Original retention control ownership differs"
                raise NativeError(message)
            if name == "root" and pin[3] not in {0, os.geteuid()}:
                message = "Original retention root ownership differs"
                raise NativeError(message)
        if self.request.get("root_pin") != pins["root"]:
            message = "Original retention root binding differs"
            raise NativeError(message)
        return pins

    def _retention_expected_container(self, state: OwnedState) -> None:
        """Admit the original expected container after its resource identities."""
        expected = self.request.get("expected_container")
        if expected is not None:
            original = record(expected)
            fields = {
                "image",
                "token",
                "run_id",
                "uid",
                "gid",
                "host_root",
                "pin",
                "root_pin",
                "build_id",
                "target_kind",
                "target",
            }
            if (
                not fields.issubset(original)
                or original.get("name") != "gow-system-" + state.run_id
                or any(original[field] != self.request.get(field) for field in fields)
            ):
                message = "Original expected container bindings differ"
                raise NativeError(message)

    def _retention_state_presence(
        self,
        state: OwnedState,
        pins: dict[str, object],
        protected: list[str],
        *,
        state_only: bool,
        settled_staging: bool,
    ) -> bool:
        """Recheck original directories, distinguishing structural state from users."""
        local = self.request["target_kind"] == "local"
        present = False
        for path, name in (
            (state.root, "root"),
            (state.path.parent, "parent"),
            (state.path, "home"),
        ):
            try:
                descriptor = open_directory(path)
            except FileNotFoundError:
                if name == "root" and not local:
                    message = "Original shared retention root is unavailable"
                    raise NativeError(message) from None
                continue
            try:
                if name != "home" and identity(os.fstat(descriptor)) != pins[name]:
                    message = "Original retention directory binding changed"
                    raise NativeError(message)
                if name == "home":
                    present = True
                    if (
                        settled_staging
                        and identity(os.fstat(descriptor)) != pins["home"]
                    ):
                        message = "Original settled home identity changed"
                        raise NativeError(message)
                if not settled_staging and (
                    name == "home" or (name == "root" and local and not state_only)
                ):
                    protected.append("original " + name + " remains present")
            finally:
                os.close(descriptor)
        return present

    @staticmethod
    def _retention_snapshot_presence(
        snapshot_pin: list[int] | None,
        snapshot_path: Path | None,
        protected: list[str],
        *,
        settled_staging: bool,
    ) -> bool:
        """Recheck the original frozen snapshot without deriving replacement pins."""
        present = False
        if snapshot_pin is not None and snapshot_path is not None:
            try:
                descriptor = open_directory(snapshot_path)
            except FileNotFoundError:
                pass
            else:
                try:
                    if identity(os.fstat(descriptor)) != snapshot_pin:
                        message = "Original development snapshot binding changed"
                        raise NativeError(message)
                    present = True
                    if not settled_staging:
                        protected.append(
                            "original development snapshot remains present"
                        )
                finally:
                    os.close(descriptor)
        return present

    @staticmethod
    def _retention_parent_presence(
        parent_roots: list[dict[str, object]], protected: list[str]
    ) -> None:
        """Recheck original parent roots and actual matching creator lifetimes."""
        for parent_pin in parent_roots:
            parent_root = Path(text(parent_pin["root"]))
            try:
                descriptor = open_directory(parent_root)
            except FileNotFoundError:
                pass
            else:
                try:
                    observed = os.fstat(descriptor)
                    if (observed.st_dev, observed.st_ino, observed.st_uid) != (
                        parent_pin["device"],
                        parent_pin["inode"],
                        parent_pin["uid"],
                    ) or stat.S_IMODE(observed.st_mode) != _PRIVATE_DIRECTORY_MODE:
                        message = "Original parent root binding changed"
                        raise NativeError(message)
                    protected.append("original parent root remains present")
                finally:
                    os.close(descriptor)
            boot = (
                Path("/proc/sys/kernel/random/boot_id")
                .read_text(encoding="utf-8")
                .strip()
            )
            creator = parent_pin["creator_pid"]
            if type(creator) is not int:
                message = "Original parent creator identity is unavailable"
                raise NativeError(message)
            if (
                boot == parent_pin["boot_id"]
                and process_start_ticks(creator) == parent_pin["creator_start"]
            ):
                protected.append("original parent creator remains active")

    def _retention_lobbies(
        self,
        state: OwnedState,
        resources: dict[str, object],
        protected: list[str],
    ) -> None:
        """Observe bounded lobby identities without stopping or adopting actors."""
        self.socket = text(self.request.get("api_socket"))
        lobbies = sequence(self.api("lobbies").get("lobbies"))
        if len(lobbies) > _MAX_RETENTION_LOBBIES:
            message = "Retention lobby inventory exceeds bound"
            raise NativeError(message)
        for value in lobbies:
            lobby = record(value)
            identifier, name = text(lobby.get("id")), text(lobby.get("name"))
            runner = record(lobby.get("runner"))
            if (
                len(identifier) > _MAX_RETENTION_ID_CHARS
                or len(name) > _MAX_RETENTION_LOBBY_NAME_CHARS
            ):
                message = "Retention lobby identity exceeds bound"
                raise NativeError(message)
            if (
                identifier in sequence(resources["lobbies"])
                or name == state.run_id
                or (
                    self.request.get("runner") is not None
                    and runner == self.request["runner"]
                )
            ):
                protected.append("original lobby remains present")

    def _retention_candidates(
        self,
        state: OwnedState,
        *,
        state_only: bool,
    ) -> tuple[dict[str, object], list[Path], Path | None]:
        """Project original resource candidates to the requested inspection scope."""
        resources, candidates = self._retention_resources(state)
        snapshot_path = candidates[1] if len(candidates) > 1 else None
        if state_only:
            candidates = [
                candidate
                for candidate in candidates
                if candidate.is_relative_to(state.path)
            ]
            if snapshot_path is not None and not snapshot_path.is_relative_to(
                state.path
            ):
                snapshot_path = None
        return resources, candidates, snapshot_path

    def _retention_inodes(
        self,
        state: OwnedState,
        pins: dict[str, object],
        snapshot_path: Path | None,
        parent_roots: list[dict[str, object]],
    ) -> tuple[dict[tuple[int, int], Path], list[int] | None]:
        """Index original allocation/upload/parent identities for the kernel scan."""
        inodes = {
            (pin[0], pin[1]): state.path
            for name in ("home", "control", "evidence", "marker")
            for pin in [
                _retention_pin(
                    pins[name], stat.S_IFREG if name == "marker" else stat.S_IFDIR
                )
            ]
        }
        snapshot_pin: list[int] | None = None
        if snapshot_path is not None:
            snapshot_pin = _retention_pin(
                record(self.request["retention_snapshot"])["pin"], stat.S_IFDIR
            )
            inodes[(snapshot_pin[0], snapshot_pin[1])] = snapshot_path
        for parent_pin in parent_roots:
            parent_root = Path(text(parent_pin["root"]))
            parent_identity = _retention_pin(
                [
                    parent_pin["device"],
                    parent_pin["inode"],
                    stat.S_IFDIR,
                    parent_pin["uid"],
                    0,
                ],
                stat.S_IFDIR,
            )
            inodes[(parent_identity[0], parent_identity[1])] = parent_root
        return inodes, snapshot_pin

    @staticmethod
    def _retention_namespace_inodes(
        namespace: LocalNamespace,
        pins: dict[str, object],
        candidates: list[Path],
        inodes: dict[tuple[int, int], Path],
    ) -> None:
        """Join the namespace's original marker and root to the allocation scan."""
        saved = namespace.saved_pin()
        if [
            saved["device"],
            saved["inode"],
            stat.S_IFDIR,
            saved["uid"],
            saved["gid"],
        ] != pins["root"]:
            message = "Original local namespace and allocation root differ"
            raise NativeError(message)
        candidates.append(namespace.root)
        root_pin = _retention_pin(pins["root"], stat.S_IFDIR)
        inodes[(root_pin[0], root_pin[1])] = namespace.root
        marker_pin = _retention_pin(saved["marker"], stat.S_IFREG)
        inodes[(marker_pin[0], marker_pin[1])] = namespace.root

    def _retention_container_presence(
        self,
        state: OwnedState,
        resources: dict[str, object],
        containers: list[dict[str, object]],
        protected: list[str],
    ) -> None:
        """Protect every original, labeled or expected container in any state."""
        expected = self.request.get("expected_container")
        for container in containers:
            identifier = text(container.get("Id"))
            labels = record(record(container.get("Config")).get("Labels") or {})
            name = text(container.get("Name"))
            if (
                identifier in sequence(resources["containers"])
                or labels.get("io.gow.integration.owner") == state.token
                or labels.get("io.gow.integration.run") == state.run_id
                or name == "/gow-system-" + state.run_id
                or (
                    expected is not None
                    and name == "/" + text(record(expected).get("name"))
                )
            ):
                protected.append("original container remains present")

    def _require_stable_retention_inventory(
        self,
        *,
        state: OwnedState,
        resources: dict[str, object],
        containers: list[dict[str, object]],
        shared: tuple[str, str, Path, Path] | None,
    ) -> None:
        """Refuse any strict mismatch and retain only private comparison facts."""
        fresh = self.inspect_all()
        difference = _inventory_difference(containers, fresh)
        rows_changed = any(
            difference[field]
            for field in ("missing", "added", "changed", "order_changed")
        )
        fields = []
        try:
            fresh_shared = self._retention_shared(state, resources, fresh)
        except (NativeError, OSError, ValueError):
            if not rows_changed:
                raise
            # A failed diagnostic probe cannot replace the original refusal.
            status = "unavailable"
        else:
            if shared is None or fresh_shared is None:
                fields = ["presence"] if shared != fresh_shared else []
            else:
                names = ("mount_namespace", "process_root", "source", "destination")
                fields = [
                    field
                    for field, old, new in zip(names, shared, fresh_shared, strict=True)
                    if old != new
                ]
            status = "changed" if fields else "unchanged"
        if rows_changed or status == "changed":
            self.system_operations.append(
                {
                    "operation": "retention_inventory_comparison",
                    **difference,
                    "shared_binding": {"status": status, "fields": fields},
                }
            )
            message = "Retention resource inventory changed during observation"
            raise NativeError(message)

    def _inspect_retention(
        self, *, state_only: bool = False, settled_staging: bool = False
    ) -> dict[str, object]:
        """Inspect originals read-only, including when their allocation is gone.

        Missing historical authority or incomplete visibility never establishes
        non-use. No state check, allocation, owner replay or lease access occurs.
        """
        state = self.state()
        pins = self._retention_original_pins(state)
        resources, candidates, snapshot_path = self._retention_candidates(
            state=state,
            state_only=state_only,
        )
        self._retention_expected_container(state)
        namespace = (
            LocalNamespace(self.request)
            if self.request["target_kind"] == "local"
            else None
        )
        parent_roots = self._retention_parent_roots() if not state_only else []
        inodes, snapshot_pin = self._retention_inodes(
            state=state,
            pins=pins,
            snapshot_path=snapshot_path,
            parent_roots=parent_roots,
        )
        candidates.extend(Path(text(pin["root"])) for pin in parent_roots)
        if namespace is not None and not state_only and not settled_staging:
            self._retention_namespace_inodes(
                namespace=namespace,
                pins=pins,
                candidates=candidates,
                inodes=inodes,
            )
        protected: list[str] = []
        structural_presence: dict[str, bool] = {"home": False, "snapshot": False}

        def presence() -> None:
            structural_presence.update(home=False, snapshot=False)
            structural_presence["home"] = self._retention_state_presence(
                state=state,
                pins=pins,
                protected=protected,
                state_only=state_only,
                settled_staging=settled_staging,
            )
            structural_presence["snapshot"] = self._retention_snapshot_presence(
                snapshot_pin=snapshot_pin,
                snapshot_path=snapshot_path,
                protected=protected,
                settled_staging=settled_staging,
            )
            self._retention_parent_presence(parent_roots, protected)

        matches: RetentionReferenceMatches | None = None
        try:
            presence()
            containers = self.inspect_all()
            shared = self._retention_shared(state, resources, containers)
            matches = RetentionReferenceMatches(
                root=state.root.parent
                if namespace is not None and not state_only and not settled_staging
                else state.root,
                candidates=candidates,
                inodes=inodes,
                shared=shared,
            )
            self._retention_container_presence(
                state=state,
                resources=resources,
                containers=containers,
                protected=protected,
            )
            self._retention_bind_uses(
                matches=matches,
                containers=containers,
                shared=shared,
                shared_container=resources["shared_container"],
            )
            if shared is not None:
                self._retention_lobbies(
                    state=state, resources=resources, protected=protected
                )
            scan_local(matches, Path("/proc"), Path("/sys"))
            protected.extend(matches.protected.values())
            # A changing inventory or root is uncertainty, never a negative
            # observation. No cleanup flags or old startup grants are consulted.
            self._require_stable_retention_inventory(
                state=state, resources=resources, containers=containers, shared=shared
            )
            if shared is not None:
                self._retention_lobbies(
                    state=state, resources=resources, protected=protected
                )
            presence()
            if retention_target_identity() != self.request["target_identity"]:
                message = "Retention target identity changed during observation"
                raise NativeError(message)
        except (ReferenceVisibilityError, OSError, ValueError) as error:
            return {
                "complete": False,
                "protected": sorted(
                    {
                        *protected,
                        "original resource visibility incomplete: "
                        + (
                            error.operation
                            if isinstance(error, ReferenceVisibilityError)
                            else type(error).__name__
                            + (
                                f" errno={error.errno}"
                                if isinstance(error, OSError)
                                else ""
                            )
                        ),
                    }
                ),
                "visibility_error": error.private_facts()
                if isinstance(error, ReferenceVisibilityError)
                else {
                    "error_class": type(error).__name__,
                    **(
                        {
                            "errno": error.errno,
                            "filename": os.fsdecode(error.filename)[:4096]
                            if error.filename is not None
                            else None,
                            "strerror": error.strerror[:1024]
                            if error.strerror is not None
                            else None,
                        }
                        if isinstance(error, OSError)
                        else {}
                    ),
                },
                "visibility_events": matches.visibility_events
                if matches is not None
                else [],
            }
        return {
            "complete": True,
            "protected": sorted(set(protected)),
            "visibility_events": matches.visibility_events,
            "target_identity": self.request["target_identity"],
            **({"structural_presence": structural_presence} if settled_staging else {}),
            "bindings": {
                "state": str(state.path),
                "root_pin": pins["root"],
                "resources": resources,
            },
        }

    def _dispatch_local_namespace(self, action: str) -> dict[str, object] | None:
        """Admit local namespace operations before shared state/handler dispatch."""
        if self.request.get("target_kind") == "local":
            namespace = LocalNamespace(self.request)
            if action == "image_local_root_create":
                return namespace.create()
            if action == "image_local_root_remove":
                return namespace.remove(self.inspect_all())
            if action == "image_local_root_inspect":
                return namespace.inspect(self.inspect_all())
            descriptor = namespace.checked()
            os.close(descriptor)
        elif action.startswith("image_local_root_"):
            message = "Local namespace operation requires explicit local target"
            raise NativeError(message)
        return None

    def _dispatch_owned(self, action: str) -> dict[str, object]:
        """Allocate once or dispatch only after admitting the exact original state."""
        state = self.state()
        if action in ("allocate", "image_allocate"):
            return self.allocate(state)
        pin = record(self.request.get("pin"))
        try:
            home = state.checked(pin)
        except FileNotFoundError:
            if action != "image_remove_state" or "receipt_only" in self.request:
                raise
            return self._already_absent_image_state(state, pin)
        os.close(home)
        handlers = {
            "create": self.create_lobby,
            "provider-observe": self._provider_observe,
            "inspect": self.inspect_container,
            "integrity": self.inspect_integrity,
            "seed_selection": self.seed_selection,
            "seed_keyboard": self.seed_keyboard,
            "seed_transport": self.seed_transport,
            "verify_qualified": self.verify_qualified,
            "lease": self.update_lease,
            "revoke": self.update_lease,
            "collect": self.collect_evidence,
            "stop_lobby": self.stop_lobby,
            "stop_container": self.stop_container,
            "remove_container": self.remove_container,
            "remove_state": self.remove_state,
            "image_stream": self.stream_image,
            "image_remove_state": self.image_remove_state,
            "image_system_create": self.image_system_create,
            "image_system_observe": self.image_system_observe,
            "image_system_stop": self.image_system_stop,
            "image_system_collect": self.image_system_collect,
            "image_system_cleanup": self.image_system_cleanup,
            "image_development_begin": self.image_development_begin,
            "image_development_put": self.image_development_put,
            "image_development_freeze": self.image_development_freeze,
            "image_development_retire": self.image_development_retire,
        }
        handler = handlers.get(action)
        if handler is None:
            msg = "Unknown native operation"
            raise NativeError(msg)
        return handler(state, pin)

    def dispatch(self) -> dict[str, object]:
        """Validate shared ownership once before dispatching a checked operation."""
        action = text(self.request.get("action"))
        if action in ("image_cleanup_observe", "image_cleanup_remove"):
            return _CleanupOperations(self.request).cleanup()
        if action == "image_retire_settled":
            return self.retire_settled_staging()
        if action == "retention_inspect":
            return self.retention_inspect()
        local_result = self._dispatch_local_namespace(action)
        if local_result is not None:
            return local_result
        readonly = {
            "preflight": self.preflight,
            "image_preflight": self.image_preflight,
            "image_snapshot": self.image_snapshot,
            "image_capacity": self.image_storage,
            "snapshot": self.snapshot,
            "provider-preflight": self._provider_preflight,
            "image_status": self.image_status,
        }
        if action in readonly:
            return readonly[action]()
        return self._dispatch_owned(action)


def _stream_checkpoint(
    state: OwnedState, pin: dict[str, object], name: str, value: dict[str, object]
) -> None:
    """Publish entered/settled facts under the pinned root-owned control owner."""
    home = state.checked(pin)
    os.close(home)
    control = open_directory(state.path / ".native-control")
    try:
        if identity(os.fstat(control)) != pin.get("control"):
            message = "Image transfer control identity changed"
            raise NativeError(message)
        data = json.dumps(value).encode("utf-8")
        if len(data) > _IMAGE_STREAM_SETTLED_BYTES:
            message = "Image transfer checkpoint exceeded its evidence bound"
            raise NativeError(message)
        write_at(directory=control, name=name, data=data)
        os.fsync(control)
    finally:
        os.close(control)


def _read_stream_settlement(
    state: OwnedState, pin: dict[str, object]
) -> dict[str, object] | None:
    """Distinguish never entered from missing or mismatched settlement proof."""
    control = open_directory(state.path / ".native-control")
    try:
        if identity(os.fstat(control)) != pin.get("control"):
            message = "Image transfer control identity changed"
            raise NativeError(message)
        owner = (os.geteuid(), os.getegid())
        try:
            entered = record(
                json.loads(
                    read_at(
                        directory=control,
                        name=_IMAGE_STREAM_ENTERED,
                        maximum=16384,
                        owner=owner,
                    )
                )
            )
        except FileNotFoundError:
            return None
        try:
            settled = record(
                json.loads(
                    read_at(
                        directory=control,
                        name=_IMAGE_STREAM_SETTLED,
                        maximum=_IMAGE_STREAM_SETTLED_BYTES,
                        owner=owner,
                    )
                )
            )
        except FileNotFoundError as error:
            message = "Remote image load settlement is unknown; retain owned state"
            raise NativeError(message) from error
        if settled.get("entered") != entered:
            message = "Remote image load settlement is unresolved; retain owned state"
            raise NativeError(message)
        return settled
    finally:
        os.close(control)


class _ImageLoad:
    """Own one receiver's decompression, pipe drainage and settled checkpoint."""

    def __init__(self, operations: Operations) -> None:
        self.operations: Operations = operations
        self.started_ns: int = time.monotonic_ns()
        self.stage_ns: dict[str, int] = {
            "input_wait": 0,
            "load_write_wait": 0,
            "settlement_wait": 0,
            "decode": 0,
            "validate": 0,
        }
        self.facts: dict[str, object] = {
            "operation": "ssh-load",
            "wire_bytes": 0,
            "raw_bytes": 0,
            "stage_ns": self.stage_ns,
            "terminal_phase": "open",
            "stdin_eof": False,
            "stdin_closed": False,
        }
        self.child: OwnedCommand | None = None
        self.outputs: dict[int, tuple[str, bytearray]] = {}
        self.pending: bytearray = bytearray()
        self.pending_peak: int = 0
        self.load_written: int = 0
        self.decompressor = zlib.decompressobj(wbits=31)
        self.eof: bool = False
        self.wire: int = 0
        self.raw: int = 0
        self.byte_limit = MAX_IMAGE_BYTES
        self.archive: ImageArchive | None = None

    def _open(self) -> tuple[OwnedCommand, IO[bytes], int]:
        phases = record(self.operations.request.get("storage_phases"))
        load_state = record(record(phases.get("load")).get("state"))
        if text_number(load_state.get("memory_bytes", 0)) < PARSER_MEMORY_BYTES:
            message = "Image archive parser memory has not been admitted"
            raise NativeError(message)
        self.byte_limit = image_byte_limit(
            self.operations.request.get("image_byte_limit", MAX_IMAGE_BYTES),
            ceiling=MAX_IMAGE_BYTES,
        )
        layers = sequence(
            record(
                record(self.operations.request.get("image_identity")).get("RootFS")
            ).get("Layers")
        )
        self.archive = ImageArchive(
            layer_count=len(layers),
            entry_limit=image_entry_limit(
                self.operations.request.get("image_entry_limit", 262144)
            ),
            byte_limit=self.byte_limit,
            expected_layers=tuple(text(value) for value in layers),
        )
        self.facts["byte_limit"] = self.byte_limit
        source_fd = sys.stdin.buffer.fileno()
        os.set_blocking(source_fd, False)
        child = OwnedCommand(["docker", "image", "load"], input_pipe=True)
        self.child = child
        if child.stdin is None or child.stdout is None or child.stderr is None:
            message = "Image load pipes unavailable"
            raise NativeError(message)
        for pipe in (child.stdin, child.stdout, child.stderr):
            os.set_blocking(pipe.fileno(), False)
        self.outputs = {
            child.stdout.fileno(): ("stdout", bytearray()),
            child.stderr.fileno(): ("stderr", bytearray()),
        }
        return child, child.stdin, source_fd

    def _output(self, descriptor: int, data: bytes) -> None:
        name, sample = self.outputs[descriptor]
        if data:
            self.facts[name + "_truncated"] = (
                self.facts.get(name + "_truncated") is True
                or len(sample) + len(data) > MAX_TRANSPORT_STDERR_BYTES
            )
            sample.extend(data[: max(0, MAX_TRANSPORT_STDERR_BYTES - len(sample))])
        else:
            self.facts[name] = base64.b64encode(sample).decode("ascii")
            self.facts[name + "_eof"] = True
            del self.outputs[descriptor]

    def _write(self, stdin: IO[bytes]) -> None:
        self.facts["terminal_phase"] = "load_write"
        count = os.write(stdin.fileno(), self.pending)
        self.load_written += count
        del self.pending[:count]

    def _ready(
        self, reads: list[int], writes: list[int], stage: str
    ) -> tuple[list[int], list[int]]:
        self.facts["terminal_phase"] = stage
        remaining = self.operations.remaining()
        started = time.monotonic_ns()
        try:
            ready, writable, _ = select.select(reads, writes, [], remaining)
        finally:
            self.stage_ns[stage] += time.monotonic_ns() - started
        return ready, writable

    def _write_pending(self, stdin: IO[bytes]) -> None:
        while self.pending:
            ready, writable = self._ready(
                reads=list(self.outputs),
                writes=[stdin.fileno()],
                stage="load_write_wait",
            )
            if not ready and not writable:
                message = "Image load deadline expired"
                raise NativeError(message)
            for descriptor in ready:
                self._output(
                    descriptor, os.read(descriptor, MAX_TRANSPORT_STDERR_BYTES)
                )
            if writable:
                self._write(stdin)

    def _decompress_chunk(self, data: bytes) -> bytes:
        self.facts["terminal_phase"] = "decode"
        started = time.monotonic_ns()
        try:
            return self.decompressor.decompress(data, IMAGE_BUFFER_BYTES)
        finally:
            self.stage_ns["decode"] += time.monotonic_ns() - started

    def _decode(self, data: bytes, stdin: IO[bytes]) -> None:
        if not data:
            self.eof = True
            self.facts["stdin_eof"] = True
            if not self.decompressor.eof or not self.wire or not self.raw:
                message = "Incomplete compressed image stream"
                raise NativeError(message)
            if self.archive is None:
                message = "Image archive admission is unavailable"
                raise NativeError(message)
            self.facts["terminal_phase"] = "validate"
            started = time.monotonic_ns()
            try:
                self.facts["archive"] = self.archive.finish()
            finally:
                self.stage_ns["validate"] += time.monotonic_ns() - started
            return
        self.wire += len(data)
        self.facts["wire_bytes"] = self.wire
        if self.wire > self.byte_limit:
            message = "Image wire byte limit exceeded"
            raise NativeError(message)
        decoded = self._decompress_chunk(data)
        while True:
            self.raw += len(decoded)
            self.facts["raw_bytes"] = self.raw
            if self.raw > self.byte_limit:
                message = "Image raw byte limit exceeded"
                raise NativeError(message)
            if self.archive is None:
                message = "Image archive admission is unavailable"
                raise NativeError(message)
            self.facts["terminal_phase"] = "validate"
            started = time.monotonic_ns()
            try:
                self.archive.feed(decoded)
            finally:
                self.stage_ns["validate"] += time.monotonic_ns() - started
            self.pending.extend(decoded)
            self.pending_peak = max(self.pending_peak, len(self.pending))
            if not self.decompressor.unconsumed_tail:
                break
            self._write_pending(stdin)
            decoded = self._decompress_chunk(self.decompressor.unconsumed_tail)
        if self.decompressor.unused_data:
            message = "Trailing image stream data"
            raise NativeError(message)

    def _pump(self, child: OwnedCommand, stdin: IO[bytes], source_fd: int) -> None:
        while (
            self.outputs
            or child.poll() is None
            or not self.eof
            or self.pending
            or not stdin.closed
        ):
            reads = list(self.outputs)
            can_read_input = not self.eof and not self.pending
            if can_read_input:
                reads.append(source_fd)
            writes = [stdin.fileno()] if self.pending and not stdin.closed else []
            if not reads and not writes:
                self.facts["terminal_phase"] = "settlement_wait"
                started = time.monotonic_ns()
                try:
                    child.wait(timeout=self.operations.remaining())
                finally:
                    self.stage_ns["settlement_wait"] += time.monotonic_ns() - started
                break
            # Input is eligible only when no pending raw bytes need writing.
            stage = (
                "input_wait"
                if can_read_input
                else "load_write_wait"
                if writes
                else "settlement_wait"
            )
            ready, writable = self._ready(reads=reads, writes=writes, stage=stage)
            if not ready and not writable:
                message = "Image load deadline expired"
                raise NativeError(message)
            for descriptor in ready:
                data = os.read(descriptor, MAX_TRANSPORT_STDERR_BYTES)
                if descriptor == source_fd:
                    self._decode(data, stdin)
                else:
                    self._output(descriptor, data)
            if writable:
                self._write(stdin)
            if self.eof and not self.pending and not stdin.closed:
                stdin.close()
                self.facts["stdin_closed"] = True

    def _result(self, child: OwnedCommand) -> dict[str, object]:
        self.facts["terminal_phase"] = "load_exit"
        self.facts["load_exit"] = child.wait(timeout=self.operations.remaining())
        if self.facts["load_exit"] != 0:
            message = "Bounded image load failed"
            raise NativeError(message)
        self.facts["terminal_phase"] = "verify_identity"
        loaded = self.operations.verified_image()
        if image_identity(loaded) != record(
            self.operations.request.get("image_identity")
        ):
            message = "Loaded native image configuration or ordered layers mismatch"
            raise NativeError(message)
        self.operations.remaining()
        return {
            "image": loaded.get("Id"),
            "identity": image_identity(loaded),
            "pipeline": self.facts,
        }

    def _settle(self) -> None:
        """Record owned exit, output EOF and descendant settlement separately."""
        for name, sample in self.outputs.values():
            self.facts[name] = base64.b64encode(sample).decode("ascii")
            self.facts[name + "_eof"] = False
        if self.child is not None:
            outcome = self.child.settle()
            self.facts["load_exit"] = outcome.get("returncode")
            self.facts["load_descendants_settled"] = (
                outcome.get("cleanup_complete") is True
            )
            if outcome.get("cleanup_complete") is not True:
                self.facts["cleanup_failure"] = outcome
                if "failure" not in self.facts:
                    self.facts["terminal_phase"] = "settlement"

    def _checkpoint(
        self,
        state: OwnedState,
        pin: dict[str, object],
        entered: dict[str, object],
        original: BaseException | None,
    ) -> None:
        try:
            _stream_checkpoint(
                state=state,
                pin=pin,
                name=_IMAGE_STREAM_SETTLED,
                value={
                    "entered": entered,
                    "settled": "cleanup_failure" not in self.facts,
                    "child_created": self.child is not None,
                    "load_exit": self.facts.get("load_exit"),
                    "receiver": self.facts,
                },
            )
        except (NativeError, OSError, ValueError) as error:
            self.facts["checkpoint_failure"] = {
                "class": type(error).__name__,
                "message": str(error),
            }
            if original is None:
                message = "Native image load settlement checkpoint failed"
                raise ImageDeliveryError(message, self.facts) from error
        if original is None:
            try:
                self.operations.remaining()
            except NativeError as error:
                self.facts["failure"] = {
                    "class": type(error).__name__,
                    "message": str(error),
                }
                message = "Native image load deadline expired"
                raise ImageDeliveryError(message, self.facts) from error

    def run(
        self, state: OwnedState, pin: dict[str, object], entered: dict[str, object]
    ) -> dict[str, object]:
        """Keep original operation errors separate from settlement and publication."""
        original: BaseException | None = None
        try:
            child, stdin, source_fd = self._open()
            self._pump(child=child, stdin=stdin, source_fd=source_fd)
            result = self._result(child)
        except (
            NativeError,
            OSError,
            ValueError,
            zlib.error,
            subprocess.SubprocessError,
        ) as error:
            original = error
            self.facts["failure"] = {
                "class": type(error).__name__,
                "message": str(error),
                "errno": error.errno if isinstance(error, OSError) else None,
            }
            if isinstance(error, ProcessBoundaryError):
                self.facts["process_failure"] = error.facts
            message = "Native image load failed"
            raise ImageDeliveryError(message, self.facts) from error
        else:
            return result
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            self.facts.update(
                elapsed_ns=time.monotonic_ns() - self.started_ns,
                pending_bytes=len(self.pending),
                pending_peak_bytes=self.pending_peak,
                load_bytes_written=self.load_written,
            )
            if self.operations.deadline_context:
                self.facts["deadline"] = self.operations.deadline_context
            self._settle()
            settlement_error = None
            if original is None and "cleanup_failure" in self.facts:
                settlement_error = ImageDeliveryError(
                    "Native image load settlement failed", self.facts
                )
            self._checkpoint(
                state=state,
                pin=pin,
                entered=entered,
                original=original or settlement_error,
            )
            if settlement_error is not None:
                raise settlement_error


class _CleanupOperations(Operations):
    """Fixed exact-image cleanup through the existing bounded native transport."""

    def __init__(self, request: dict[str, object]) -> None:
        super().__init__(request)
        self.endpoint: Path | None = None
        supplied = request.get("cleanup_endpoint")
        if supplied is not None:
            if (
                request.get("target_kind") != "local"
                or not isinstance(supplied, str)
                or not supplied.startswith("unix:///")
            ):
                message = "Cleanup endpoint requires an explicit local Unix socket"
                raise NativeError(message)
            self.endpoint = Path(supplied.removeprefix("unix://")).resolve(strict=True)
        elif request.get("target_kind") == "local":
            message = "Local cleanup requires its actual configured endpoint"
            raise NativeError(message)
        else:
            self.endpoint = super()._docker_endpoint()
        if not self.endpoint.is_socket():
            message = "Cleanup Docker endpoint is not a local Unix socket"
            raise NativeError(message)
        self.socket = text(request.get("api_socket"))

    def _docker_endpoint(self) -> Path:
        if self.endpoint is None:
            return super()._docker_endpoint()
        return self.endpoint

    def docker(self, *args: str) -> str:
        if self.endpoint is None:
            return super().docker(*args)
        return self.command(["docker", "--host", "unix://" + str(self.endpoint), *args])

    def _binding(self) -> dict[str, object]:
        """Bind actual machine, daemon lifetime, socket and authorized existing root."""
        kind = self.request.get("target_kind")
        if kind not in ("local", "ssh") or (
            kind == "local" and self.request.get("target") != "local"
        ):
            message = "Cleanup target boundary is unresolved"
            raise NativeError(message)
        root_pin: list[int] | None = None
        raw = self.request.get("host_root")
        if kind == "ssh" and (
            self.request.get("cleanup_observation_authorized") is not True
            or raw != self.request.get("cleanup_authorized_root")
        ):
            message = "Remote cleanup requires fresh exact root authority"
            raise NativeError(message)
        if raw is not None:
            root = Path(text(raw))
            if (
                not root.is_absolute()
                or ".." in root.parts
                or root == Path("/")
                or root.resolve(strict=True) != root
            ):
                message = "Cleanup resource root is unsafe"
                raise NativeError(message)
            descriptor = open_directory(root)
            try:
                metadata = os.fstat(descriptor)
                if metadata.st_uid != os.geteuid() or metadata.st_mode & 0o022:
                    message = "Cleanup resource root is not owned"
                    raise NativeError(message)
                root_pin = identity(metadata)
            finally:
                os.close(descriptor)
        info = record(json.loads(self.docker("info", "--format", "{{json .}}")))
        daemon, _gid = self._docker_daemon(info)
        start = process_start_ticks(int(daemon.name))
        if start is None:
            message = "Cleanup daemon lifetime is unavailable"
            raise NativeError(message)
        return {
            "machine": retention_target_identity(),
            "docker_id": text(info.get("ID")),
            "daemon_start": start,
            "endpoint": str(self._docker_endpoint()),
            "endpoint_pin": identity(self._docker_endpoint().stat()),
            "host_root": raw,
            "root_pin": root_pin,
        }

    def _state_protection(self) -> bool:
        """Unsettled native allocations never become unused because clients ended."""
        raw = self.request.get("host_root")
        if raw is None:
            return False
        parent = Path(text(raw)) / "test-runs"
        if parent.is_symlink():
            message = "Cleanup native allocation inventory is redirected"
            raise NativeError(message)
        if not parent.exists():
            return False
        descriptor = open_directory(parent)
        try:
            names = os.listdir(descriptor)  # noqa: PTH208 - list through the checked original directory fd.
            if len(names) > _MAX_RETENTION_LOBBIES:
                message = "Cleanup allocation inventory exceeds its bound"
                raise NativeError(message)
            return bool(names)
        finally:
            os.close(descriptor)

    def _require_cleanup_nonuse(self, binding: dict[str, object]) -> None:
        if binding != self._binding() or self._state_protection():
            message = "Cleanup target changed or native allocation remains active"
            raise NativeError(message)

    def cleanup(self) -> dict[str, object]:
        """Inspect or ordinarily retire one exact image; no generic root operation."""
        binding = self._binding()
        resources = DockerResources(
            docker=self.docker,
            api=self.api,
            check_nonuse=lambda: self._require_cleanup_nonuse(binding),
        )
        if self.request["action"] == "image_cleanup_observe":
            observed = resources.observe()
            if binding != self._binding():
                message = "Cleanup target identity changed during observation"
                raise NativeError(message)
            observed["target_binding"] = binding
            if self._state_protection():
                observed["protected_images"] = {
                    text(record(image).get("Id")): "unsettled-native-allocation"
                    for image in sequence(observed.get("images"))
                }
            return observed
        if (
            self.request.get("cleanup_authorized") is not True
            or self.request.get("cleanup_target_binding") != binding
        ):
            message = "Image retirement requires fresh exact target authority"
            raise NativeError(message)
        if self._state_protection():
            return {
                "status": "protected",
                "available": True,
                "reason": "unsettled-native-allocation",
            }
        expected = record(self.request.get("expected_image"))
        labels = record(record(expected.get("Config")).get("Labels"))
        if not re.fullmatch(
            r"[a-f0-9]{32}", text(labels.get("io.gow.full-x86.build-id"))
        ) or (
            labels.get("io.gow.full-x86.experimental") != "true"
            and labels.get("io.gow.full-x86.role") != "stock-base"
        ):
            message = "Image cleanup requires exact project ownership labels"
            raise NativeError(message)
        return resources.remove(expected)


class LocalStorageProbe(Operations):
    """Read-only privileged observation of one selected local Unix daemon.

    Structured inputs select only the endpoint and expected identity. They never
    supply a command, source program, environment or operation dispatch action.
    Caller-owned state and caller memory remain outside this privileged probe.
    """

    def __init__(self, request: dict[str, object]) -> None:
        """Validate socket and namespace pins before any daemon observation."""
        if set(request) != {
            "endpoint",
            "endpoint_pin",
            "info",
            "timeout",
            "namespaces",
        }:
            message = "Invalid local storage probe request"
            raise NativeError(message)
        super().__init__({"action": "image_capacity", "timeout": request["timeout"]})
        self.probe: dict[str, object] = request
        self.endpoint: Path = Path(text(request["endpoint"])).resolve(strict=True)
        if (
            not self.endpoint.is_socket()
            or identity(self.endpoint.stat()) != request["endpoint_pin"]
        ):
            message = "Selected local Docker socket changed"
            raise NativeError(message)
        namespaces = record(request["namespaces"])
        if set(namespaces) != {"mnt", "user"} or any(
            identity(Path("/proc/self/ns", name).stat()) != pin
            for name, pin in namespaces.items()
        ):
            message = "Local storage helper namespace differs from caller"
            raise NativeError(message)

    def _docker_endpoint(self) -> Path:
        return self.endpoint

    def docker(self, *args: str) -> str:
        """Permit only a fixed read-only info command against the selected socket."""
        if args != ("info", "--format", "{{json .}}"):
            message = "Local storage probe permits only Docker info"
            raise NativeError(message)
        return self.command(["docker", "--host", "unix://" + str(self.endpoint), *args])

    def observe(self) -> dict[str, object]:
        """Authenticate selected daemon and return private root-writer facts."""
        if os.geteuid() != 0:
            message = "Local storage inspection requires read-only root capability"
            raise NativeError(message)
        info = record(json.loads(self.docker("info", "--format", "{{json .}}")))
        expected = record(self.probe["info"])
        keys = {"ID", "DockerRootDir", "Driver", "DriverStatus", "SecurityOptions"}
        if set(expected) != keys or expected != {key: info.get(key) for key in keys}:
            message = "Selected local Docker daemon identity changed"
            raise NativeError(message)
        daemon, gid = self._docker_daemon(info)
        observations = self._daemon_storage(info, daemon)
        if identity(self.endpoint.stat()) != self.probe["endpoint_pin"]:
            message = "Selected local Docker socket changed"
            raise NativeError(message)
        return {
            "observations": observations,
            "available_memory": min(
                available_memory(), available_memory(process=daemon)
            ),
            "writers": [
                {"role": "daemon", "uid": 0, "gid": gid},
                {"role": "container-root", "uid": 0, "gid": 0},
            ],
        }


def _local_storage_request() -> dict[str, object]:
    data = sys.stdin.buffer.read(1024**2 + 1)
    if len(data) > 1024**2:
        message = "Local storage probe request exceeded limit"
        raise NativeError(message)
    request = record(json.loads(data))
    if number(request.get("timeout")) > _LOCAL_STORAGE_SECONDS:
        message = "Local storage probe timeout exceeded limit"
        raise NativeError(message)
    return request


def local_storage_main() -> None:
    """Serve only the bounded read-only local storage protocol."""

    def expired(_signum: int, _frame: object) -> None:
        message = "Local storage inspection deadline expired"
        raise NativeError(message)

    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, _LOCAL_STORAGE_SECONDS)
    try:
        request = _local_storage_request()
        signal.setitimer(signal.ITIMER_REAL, number(request["timeout"]))
        json.dump(
            {"ok": True, "result": LocalStorageProbe(request).observe()}, sys.stdout
        )
    except (NativeError, OSError, ValueError, subprocess.SubprocessError) as error:
        json.dump(
            {
                "ok": False,
                "failure": {
                    "class": type(error).__name__,
                    "message": str(error),
                    "errno": error.errno if isinstance(error, OSError) else None,
                },
            },
            sys.stdout,
        )
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def read_request() -> dict[str, object]:
    """Read bounded control JSON or the length-framed image-stream header.

    Only image framing leaves binary bytes on stdin. Read it without buffered
    read-ahead so that stream has exactly one subsequent consumer.
    """
    source = sys.stdin.buffer
    raw = source.raw if isinstance(source, BufferedReader) else source

    def exact(count: int) -> bytes:
        data = bytearray()
        while len(data) < count:
            chunk = raw.read(count - len(data))
            if not chunk:
                message = "Incomplete native image request framing"
                raise NativeError(message)
            data.extend(chunk)
        return bytes(data)

    first = exact(1)
    if first == b"G":
        if first + exact(7) != b"GOWIMG1\n":
            message = "Invalid native image request framing"
            raise NativeError(message)
        size = int.from_bytes(exact(4), "big")
        if not 0 < size <= 1024**2:
            message = "Native image request header exceeded limit"
            raise NativeError(message)
        request = record(json.loads(exact(size)))
        if request.get("action") != "image_stream":
            message = "Image framing requires the fixed image stream operation"
            raise NativeError(message)
        return request
    data = first + sys.stdin.buffer.read(24 * 1024**2)
    if len(data) > 24 * 1024**2:
        message = "Native control request exceeded limit"
        raise NativeError(message)
    return record(json.loads(data))


def main(*, local_only: bool = False) -> int:
    """Accept one private JSON request and emit one bounded private response."""
    deadline_context: dict[str, object] = {}

    def expired(_signum: int, frame: FrameType | None) -> None:
        # Retain only observed code locations, never frame locals or source text.
        frames: list[dict[str, object]] = []
        while frame is not None and len(frames) < _MAX_DEADLINE_FRAMES:
            frames.append(
                {
                    "file": Path(frame.f_code.co_filename).name[:512],
                    "function": frame.f_code.co_name[:128],
                    "line": frame.f_lineno,
                }
            )
            frame = frame.f_back
        deadline_context.update(
            interrupted_stack=frames, stack_truncated=frame is not None
        )
        msg = "Native operation deadline expired"
        raise NativeError(msg)

    request: dict[str, object] = {}
    operations: Operations | None = None
    try:
        signal.signal(signal.SIGALRM, expired)
        signal.setitimer(signal.ITIMER_REAL, 15)
        request = read_request()
        if local_only and request.get("target_kind") != "local":
            message = "Fixed local helper requires explicit local target"
            raise NativeError(message)  # noqa: TRY301 - keep primary refusal inside JSON/deadline boundary.
        signal.signal(signal.SIGALRM, expired)
        signal.setitimer(signal.ITIMER_REAL, number(request.get("timeout")))
        operations = Operations(request)
        operations.deadline_context = deadline_context
        response = operations.dispatch()
        json.dump({"ok": True, "result": response}, sys.stdout)
    except StorageAdmissionError as error:
        json.dump({"ok": False, "storage_failure": error.facts}, sys.stdout)
        return 1
    except ImageDeliveryError as error:
        if deadline_context:
            error.facts["deadline"] = deadline_context
        json.dump({"ok": False, "delivery_failure": error.facts}, sys.stdout)
        return 1
    except InspectionError as error:
        json.dump(
            {
                "ok": False,
                "inspection_failure": error.failure,
                "private_failure": private_error(
                    "integrity",
                    error,
                    operations=operations.system_operations
                    if operations is not None
                    else None,
                ),
            },
            sys.stdout,
        )
        return 1
    except (NativeError, OSError, ValueError, subprocess.SubprocessError) as error:
        # This SSH response is private evidence, not the shareable CLI summary.
        json.dump(
            {
                "ok": False,
                "private_failure": private_error(
                    operation=text(request.get("action", "read-request")),
                    error=error,
                    operands={
                        **{
                            key: request[key]
                            for key in (
                                "case_id",
                                "container_id",
                                "image",
                                "build_id",
                                "uid",
                                "gid",
                            )
                            if key in request
                        },
                        **({"deadline": deadline_context} if deadline_context else {}),
                    },
                    operations=operations.system_operations
                    if operations is not None
                    else None,
                ),
                "operation_failure": {
                    "category": (
                        "native"
                        if isinstance(error, NativeError)
                        else "os"
                        if isinstance(error, OSError)
                        else "subprocess"
                        if isinstance(error, subprocess.SubprocessError)
                        else "value"
                    ),
                    "code": OPERATION_FAILURES.get(str(error), "unclassified"),
                    "errno": (
                        error.errno
                        if isinstance(error, OSError)
                        and type(error.errno) is int
                        and 1 <= error.errno <= LINUX_MAX_ERRNO
                        else None
                    ),
                },
                "error": (
                    "Native operation failed closed; inspect the reported phase "
                    "and owned identities."
                ),
            },
            sys.stdout,
        )
        return 1
    else:
        return 0
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


if __name__ == "__main__":
    raise SystemExit(main())
