"""Read-only native inspection entry points with bounded, private-safe output."""

import builtins
import importlib
import json
import os
import stat
import sys
from pathlib import Path
from types import TracebackType
from typing import Self

from batocera_gow.runtime.integration_cases import NATIVE_REPLAY_RECORD
from batocera_gow.runtime.selection import ImageSelection

LINUX_MAX_ERRNO = 4095
EXPECTED_ARGC = 2
_FILESYSTEM_ROOT = Path("/")
_ROOT_RECEIPT_MODE = 0o644
_MAX_RECEIPT_BYTES = 65536

INSPECTION_FAILURES = {
    "Diagnostic object missing": "diagnostic-object-missing",
    "Invalid inventory inspection path": "invalid-inventory-path",
    "Installed inventory path is not a file": "inventory-file-missing",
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
    "Legacy transport Worker/final identity missing": "legacy-worker-final-missing",
    "Legacy transport final creator missing": "legacy-final-creator-missing",
    "Legacy transport Worker lifetime differs": "legacy-worker-lifetime",
    "Legacy transport final node differs": "legacy-final-node",
    "Legacy transport Worker final reader differs": "legacy-worker-final-reader",
    "Legacy transport Worker environment exceeds bound": "legacy-worker-environment",
    "Legacy transport Worker display is unauthenticated": "legacy-worker-authority",
    "Legacy transport process changed during inspection": "legacy-process-changed",
}
EXCEPTION_CLASSES = (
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


def record(value: object) -> dict[str, object]:
    """Require a JSON object with string keys at the reader boundary."""
    if not isinstance(value, dict):
        message = "Invalid native reader object"
        raise TypeError(message)
    entries: dict[object, object] = value
    result: dict[str, object] = {}
    for key, item in entries.items():
        if not isinstance(key, str):
            message = "Invalid native reader object"
            raise TypeError(message)
        result[key] = item
    return result


def text(value: object) -> str:
    """Require a nonempty textual identity without exposing the invalid value."""
    if not isinstance(value, str) or not value:
        message = "Invalid native reader identity"
        raise ValueError(message)
    return value


def input_path(path: Path, *, readonly: bool = False) -> str:
    """Observe a stable regular input and require firmware mounts read-only."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size == 0:
            message = "Nonregular native input"
            raise ValueError(message)
        if readonly and not os.fstatvfs(stream.fileno()).f_flag & os.ST_RDONLY:
            message = "Writable native firmware"
            raise ValueError(message)
        value = str(path)
        after = os.fstat(stream.fileno())
        if (before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            message = "Native input changed during inspection"
            raise ValueError(message)
        return value


def qualified_input(
    expected: dict[str, object], *, root: Path = _FILESYSTEM_ROOT
) -> bool:
    """Match installed inputs below an explicit filesystem root without launch."""
    # Import only after the entry point has suppressed incidental library output.
    from batocera_gow.runtime.emulators.media.records import read_selection  # noqa: PLC0415 - import only inside redirected output envelope.

    selection_value: object = json.loads(
        (root / "opt/gow-full-x86/image-selection.json").read_text(encoding="utf-8")
    )
    packaged = ImageSelection.from_record(record(selection_value))
    if expected.get("image_selection") != packaged.record():
        return False

    selection = read_selection(
        root / "home/retro" / NATIVE_REPLAY_RECORD,
        root / "home/retro/userdata/roms",
        catalog_path=root / "usr/share/emulationstation/es_systems.cfg",
        image_selection=packaged,
    )
    profile = record(expected["profile"])
    media = record(expected["media"])
    template = root / "opt/gow-full-x86/suite-es-input.cfg"
    mapping = template.read_text(encoding="utf-8").replace(
        "{guid}", text(profile["guid"])
    )
    matched = (
        selection.system == expected["system"]
        and selection.identity == media["identity"]
        and mapping == profile["mapping"]
        and profile["template"] == "/opt/gow-full-x86/suite-es-input.cfg"
        and profile["definition"] == "/opt/gow-full-x86/suite-gamepad.json"
        and (root / "opt/gow-full-x86/suite-gamepad.json").is_file()
    )
    prerequisites = record(expected.get("prerequisites", {}))
    if expected["backend"] == "duckstation":
        legacy = packaged.release == "43.1"
        generator = importlib.import_module(
            "configgen.generators.duckstation.duckstationGenerator"
            if legacy
            else "batocera_launch.emulators.duckstation"
        )
        members: dict[str, object] = vars(generator)
        finder = members["find_bios" if legacy else "_find_bios"]
        if not callable(finder):
            message = "Stock firmware finder unavailable"
            raise ValueError(message)
        found: object = finder(vars(generator)["bios_lists"]) if legacy else finder()
        identities = sorted(
            [region, "/userdata/bios/" + text(name)]
            for region, name in record(found).items()
            if input_path(root / "userdata/bios" / text(name), readonly=True)
        )
        matched = (
            matched
            and bool(identities)
            and identities == record(prerequisites["bios"])["identity"]
        )
    elif expected["backend"] == "xemu":
        matched = (
            matched
            and all(
                input_path(root / path.lstrip("/"), readonly=True)
                and path == record(prerequisites[key])["identity"]
                for key, path in (
                    ("mcpx", "/userdata/bios/mcpx_1.0.bin"),
                    ("bios", "/userdata/bios/Complex_4627.bin"),
                )
            )
            and bool(input_path(root / "usr/share/xemu/data/xbox_hdd.qcow2"))
            and record(prerequisites["hdd"])["source_identity"]
            == "/usr/share/xemu/data/xbox_hdd.qcow2"
        )
    return matched


def inspection(request: dict[str, object]) -> dict[str, object]:
    """Translate packaged inspector failures without returning arbitrary messages."""
    # Stock diagnostic imports may print; main has already suppressed both FDs.
    from batocera_gow.runtime.diagnostics.input.inspection.package import (  # noqa: PLC0415 - imports stay inside the private output envelope.
        inspect_runtime,
    )
    from batocera_gow.runtime.input.admission import DiagnosticError  # noqa: PLC0415 - the same closed inspection boundary.

    try:
        return {"ok": True, "result": inspect_runtime(request)}
    except DiagnosticError as error:
        message = error.args[0] if len(error.args) == 1 else None
        code = (
            INSPECTION_FAILURES.get(message, "unknown-diagnostic")
            if isinstance(message, str)
            else "unknown-diagnostic"
        )
        return {"ok": False, "inspection_failure": {"code": code}}


class _Envelope:
    """Own output descriptors and sanitize every exception crossing the reader."""

    def __init__(self, operation: str) -> None:
        """Prepare operation-specific privacy state without redirecting on import."""
        self.operation: str = operation
        self.response: dict[str, object] = {}
        self.output: int = -1
        self.error_output: int = -1

    def __enter__(self) -> Self:
        """Redirect both borrowed process streams for the checked operation."""
        self.output = os.dup(1)
        try:
            self.error_output = os.dup(2)
            with Path(os.devnull).open("w", encoding="utf-8") as discard:
                os.dup2(discard.fileno(), 1)
                os.dup2(discard.fileno(), 2)
        except OSError:
            os.close(self.output)
            if self.error_output >= 0:
                os.close(self.error_output)
            raise
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        """Emit only a sanitized bounded response and restore owned descriptors."""
        # This is the process privacy boundary, including unknown dependency
        # exception subclasses. Never serialize their messages or tracebacks.
        if error is not None:
            known_types = {getattr(builtins, name): name for name in EXCEPTION_CLASSES}
            failure: dict[str, object] = {
                "code": "os-error"
                if isinstance(error, OSError)
                else "unexpected-exception",
                "exception_class": known_types.get(type(error), "Exception"),
            }
            if (
                isinstance(error, OSError)
                and type(error.errno) is int
                and 0 < error.errno <= LINUX_MAX_ERRNO
            ):
                failure["errno"] = error.errno
            self.response = (
                {"matched": False}
                if self.operation == "qualified"
                else {"ok": False, "inspection_failure": failure}
            )
        try:
            sys.stdout.flush()
            sys.stderr.flush()
            encoded = json.dumps(self.response).encode("utf-8")
            if len(encoded) > 24 * 1024 * 1024:
                encoded = (
                    b'{"ok":false,"inspection_failure":{"code":"response-too-large"}}'
                )
            os.dup2(self.output, 1)
            os.dup2(self.error_output, 2)
            with os.fdopen(self.output, "wb", closefd=False) as stream:
                stream.write(encoded)
        finally:
            os.close(self.output)
            os.close(self.error_output)
        return error is not None


def stock_game_stop_receipt(
    root: Path = Path("/run/gow-full-x86-native"),
) -> dict[str, object]:
    """Read only the fixed independent root receipt, refusing unsafe publication.

    The host collector invokes this installed reader as root. No request path
    or observer callback can request a metadata notification.
    """
    directory = os.open(
        root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        parent = os.fstat(directory)
        if parent.st_uid != 0 or parent.st_mode & 0o022:
            msg = "Unsafe root lifecycle receipt directory"
            raise PermissionError(msg)
        descriptor = os.open(
            "stock-game-stop.json",
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=directory,
        )
        try:
            before = os.fstat(descriptor)
            payload = os.read(descriptor, _MAX_RECEIPT_BYTES + 1)
            after = os.fstat(descriptor)
            current = os.stat(
                "stock-game-stop.json", dir_fd=directory, follow_symlinks=False
            )
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != 0
                or stat.S_IMODE(before.st_mode) != _ROOT_RECEIPT_MODE
                or before.st_nlink != 1
                or len(payload) > _MAX_RECEIPT_BYTES
                or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
                or (before.st_dev, before.st_ino) != (current.st_dev, current.st_ino)
            ):
                msg = "Unsafe or changed root lifecycle receipt"
                raise PermissionError(msg)
            value: object = json.loads(payload)
            if not isinstance(value, dict):
                msg = "Invalid root lifecycle receipt object"
                raise ValueError(msg)  # noqa: TRY004 - malformed external JSON is a value error, not a caller type error.
            return record(value)
        finally:
            os.close(descriptor)
    finally:
        os.close(directory)


def main() -> int:
    """Emit one bounded JSON envelope, never incidental stdout or stderr."""
    operation = sys.argv[1] if len(sys.argv) == EXPECTED_ARGC else ""
    with _Envelope(operation) as envelope:
        request_value: object = json.load(sys.stdin)
        request = record(request_value)
        if operation == "inspect":
            envelope.response = inspection(request)
        elif operation == "qualified":
            envelope.response = {"matched": qualified_input(request)}
        elif operation == "stock-game-stop-receipt" and not request:
            envelope.response = {"ok": True, "receipt": stock_game_stop_receipt()}
        else:
            message = "Unknown native reader operation"
            raise ValueError(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
