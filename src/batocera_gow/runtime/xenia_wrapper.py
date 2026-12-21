"""Run Xenia's Winebus preflight before the selected stock launcher and configgen.

The packaged xenia_launcher.py shim loads this module in the same Python process:

    EmulationStation
      -> xenia_launcher.py -> this module
          -> check Winebus readiness
          -> exec the selected stock launcher with the original arguments
              -> configgen
              -> Xenia

The check must precede configgen because configgen itself invokes Wine.
Successful exec replaces this Python process with the stock launcher, so this
module does not remain as an extra supervising process. Stock Batocera retains
responsibility for emulator selection, controller configuration and game launch.
"""

import fcntl
import math
import os
import re
import selectors
import signal
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from contextlib import suppress
from pathlib import Path

from batocera_gow.runtime.emulator_lifecycle import PrivateOutput
from batocera_gow.runtime.project_debug import (
    DebugPolicyError,
    ProjectEvents,
    debug_value,
)
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session_process import unreaped_child_identity
from batocera_gow.runtime.stock_contract import StockContract

PREFIX = Path("/userdata/system/wine-bottles/xbox360")
WINE64 = Path("/usr/wine/wine-proton/bin/wine64")
IMAGE_SELECTION = Path("/opt/gow-full-x86/image-selection.json")
_SERVICE = r"HKLM\System\CurrentControlSet\Services\winebus"
_ROOT_DEVICE = r"HKLM\System\CurrentControlSet\Enum\ROOT\WINE\WINEBUS"
_SYSTEM_GUID = "{4D36E97D-E325-11CE-BFC1-08002BE10318}"
_PENDING = ".gow-winebus-initializing"
_MAX_OUTPUT = 64 * 1024
_MAX_UPDATE_BYTES = 100
_DRIVER = "drive_c/windows/system32/drivers/winebus.sys"


class ReadinessError(Exception):
    """Refuse launch with a caller-safe message, without raw Wine diagnostics."""


class WinebusReadiness:
    """Own one prefix's first-use setup and validate Winebus through live Wine.

    Args:
        prefix: Absolute Xbox360 prefix path. Its final directory must belong to
            the unprivileged calling app identity and must not be a symlink.
        wine64: Absolute stock Wine executable, injectable for process tests.
        environment: Borrowed inherited environment. A private copy is used for
            Wine only; graphics settings and the caller's mapping are preserved.
        command_timeout: Maximum seconds for each Wine command and lock wait.
        command_observer: Optional private evidence owner. Receives original
            bounded bytes, exceptions and pre-cleanup/settled child facts.
            Callback failures propagate and cannot authorize launch.

    A failed first-use setup remains in place and is refused on subsequent calls.
    There is no automatic repair, reset, controller requirement or success marker.
    """

    def __init__(
        self,
        prefix: Path = PREFIX,
        wine64: Path = WINE64,
        environment: Mapping[str, str] | None = None,
        *,
        command_timeout: float = 60,
        command_observer: Callable[[dict[str, object]], None] | None = None,
    ) -> None:
        """Select a prefix and bounded process policy without starting Wine."""
        if (
            not prefix.is_absolute()
            or not wine64.is_absolute()
            or not math.isfinite(command_timeout)
            or command_timeout <= 0
        ):
            message = "Winebus checker requires absolute paths and a positive timeout"
            raise ReadinessError(message)
        self._prefix: Path = prefix
        self._wine64: Path = wine64
        self._environment: dict[str, str] = dict(
            os.environ if environment is None else environment
        )
        self._environment["GOW_DEBUG"] = debug_value(self._environment)
        # Wineboot can select a different INF through these variables. Its
        # timestamp would invalidate the no-implicit-update admission below.
        if any(self._environment.get(name) for name in ("WINEBUILDDIR", "WINEDATADIR")):
            message = "Winebus readiness cannot query a redirected Wine installation"
            raise ReadinessError(message)
        self._environment["WINEPREFIX"] = str(prefix)
        self._environment["WINEARCH"] = "win64"
        # Match stock Xenia's Wine lookup, including the 32-bit loader used
        # during prefix setup. This private environment never reaches configgen.
        self._environment["LD_LIBRARY_PATH"] = ":".join(
            ("/usr/lib", "/lib32", str(wine64.parent.parent / "lib/wine"))
        )
        self._timeout: float = command_timeout
        self._command_observer = command_observer
        self._events: ProjectEvents = ProjectEvents(
            component="winebus", environment=self._environment, stream=sys.stderr
        )
        self._stage: str = "identity"

    def ensure_ready(self) -> str:
        """Initialize an absent prefix once, then check live service/device state.

        Returns:
            ``initialized`` after first-use setup, otherwise ``ready``.

        Raises:
            ReadinessError: If ownership, initialization or live validation fails.
                Existing incomplete data is preserved and never auto-repaired.
        """
        try:
            result = self._ensure_ready()
        except (ReadinessError, OSError) as error:
            self._events.refused(self._stage, error)
            raise
        self._events.emit("ready", result)
        return result

    def _enter(self, stage: str) -> None:
        self._stage = stage
        self._events.emit(stage, "entered")

    def _ensure_ready(self) -> str:
        self._enter("identity")
        if os.getuid() == 0 or os.getuid() != os.geteuid():
            message = "Winebus readiness must run as the unprivileged application user"
            raise ReadinessError(message)
        try:
            self._enter("lock")
            self._prefix.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(
                self._prefix.parent / ("." + self._prefix.name + ".gow-winebus.lock"),
                os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
                0o600,
            )
            with os.fdopen(descriptor, "rb") as lock:
                info = os.fstat(lock.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
                    message = (
                        "Winebus prefix lock is not an application-owned regular file"
                    )
                    raise ReadinessError(message)
                self._acquire_lock(lock.fileno())
                return self._ensure_locked()
        except OSError as error:
            message = "Winebus prefix or lock is unavailable; no reset was attempted"
            raise ReadinessError(message) from error

    def _acquire_lock(self, descriptor: int) -> None:
        deadline = time.monotonic() + self._timeout
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    message = "Winebus prefix is busy; readiness lock wait timed out"
                    raise ReadinessError(message) from error
                time.sleep(min(0.05, remaining))
            else:
                return

    def _ensure_locked(self) -> str:
        self._enter("prefix")
        try:
            info = self._prefix.lstat()
        except FileNotFoundError:
            self._prefix.mkdir(mode=0o700)
            pending = self._prefix / _PENDING
            # A failure receipt is not readiness truth. It prevents a partially
            # completed/aborted first setup being mistaken for operator data.
            pending.touch(exist_ok=False, mode=0o600)
            setup_environment = dict(self._environment)
            overrides = setup_environment.get("WINEDLLOVERRIDES", "")
            setup_environment["WINEDLLOVERRIDES"] = (
                overrides + ";winemenubuilder.exe=;mscoree="
            ).lstrip(";")
            self._enter("initialize")
            self._command(["wineboot.exe", "--update"], setup_environment)
            # wineboot may exit before its server flushes the registry files.
            # Wait only for this newly created prefix, never an operator session.
            self._enter("flush")
            self._command(
                ["-w"],
                setup_environment,
                executable=self._wine64.with_name("wineserver"),
            )
            self._validate_files()
            # Query tools can initialize Wine too. Only the controlled setup
            # above skips Mono; readiness must pass under normal launch policy.
            self._validate_registry()
            pending.unlink()
            return "initialized"
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            message = (
                "Xbox360 prefix must be an application-owned directory, not a link"
            )
            raise ReadinessError(message)
        if os.path.lexists(self._prefix / _PENDING):
            message = (
                "Xbox360 prefix has an unfinished first-use setup; "
                "operator inspection is required and no repair was attempted"
            )
            raise ReadinessError(message)
        self._validate_files()
        self._validate_registry()
        return "ready"

    def _validate_files(self) -> None:
        self._enter("files")
        # Do this before reg.exe: querying an empty directory could create a
        # prefix, which would silently repair an incomplete existing install.
        for relative in ("system.reg", "user.reg", "userdef.reg", _DRIVER):
            try:
                descriptor = os.open(
                    self._prefix / relative,
                    os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                )
                with os.fdopen(descriptor, "rb") as stream:
                    info = os.fstat(stream.fileno())
                    if not stat.S_ISREG(info.st_mode) or not stream.read(1):
                        message = (
                            "Xbox360 prefix registry or Winebus driver is incomplete"
                        )
                        raise ReadinessError(message)
            except OSError as error:
                message = (
                    "Xbox360 prefix registry or Winebus driver is missing or unreadable"
                )
                raise ReadinessError(message) from error

    def _validate_update_state(self) -> None:
        """Admit queries only when Wine has no pending automatic INF update."""
        self._enter("update")
        try:
            descriptor = os.open(
                self._prefix / ".update-timestamp",
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            )
            with os.fdopen(descriptor, "rb") as stream:
                info = os.fstat(stream.fileno())
                marker = stream.read(100) if stat.S_ISREG(info.st_mode) else b""
            reference = self._wine64.parent.parent / "share/wine/wine.inf"
            expected = reference.stat().st_mtime_ns // 1_000_000_000
        except OSError as error:
            message = (
                "Cannot establish Wine update compatibility; "
                "no query or repair attempted"
            )
            raise ReadinessError(message) from error
        # Wine's own timestamp is only a no-implicit-update admission gate.
        # Every admitted prefix still needs the live service/device/driver check.
        if (
            len(marker) >= _MAX_UPDATE_BYTES
            or re.fullmatch(rb"[0-9]+(?:\r?\n)?", marker) is None
            or int(marker) != expected
        ):
            message = (
                "Xbox360 prefix has missing or incompatible Wine update state; "
                "operator-managed setup is required, not automatic repair"
            )
            raise ReadinessError(message)

    def _query(self, key: str) -> dict[str, tuple[str, str]]:
        output = self._command(["reg.exe", "query", key], self._environment)
        values: dict[str, tuple[str, str]] = {}
        for line in output.splitlines():
            match = re.fullmatch(r"\s+(\S+)\s+(REG_[A-Z_]+)\s+(.*?)\s*", line)
            if match is not None:
                name, kind, value = match.groups()
                folded = name.casefold()
                if folded in values:
                    message = "Winebus live registry contains ambiguous values"
                    raise ReadinessError(message)
                values[folded] = (kind, value)
        return values

    def _validate_registry(self) -> None:
        self._validate_update_state()
        self._enter("service")
        service = self._query(_SERVICE)
        self._enter("root")
        root = self._query(_ROOT_DEVICE)
        expected_service = {
            "type": ("REG_DWORD", "0x1"),
            "imagepath": (
                "REG_EXPAND_SZ",
                r"C:\windows\system32\drivers\winebus.sys",
            ),
        }
        expected_root = {
            "class": ("REG_SZ", "System"),
            "classguid": ("REG_SZ", _SYSTEM_GUID),
            "configflags": ("REG_DWORD", "0x0"),
            "hardwareid": ("REG_MULTI_SZ", r"root\winebus"),
            "service": ("REG_SZ", "winebus"),
        }
        for actual, expected in ((service, expected_service), (root, expected_root)):
            for name, value in expected.items():
                observed = actual.get(name)
                if observed is None or tuple(
                    part.casefold() for part in observed
                ) != tuple(part.casefold() for part in value):
                    message = (
                        "Winebus live service or root-device registration is incomplete"
                    )
                    raise ReadinessError(message)
        start = service.get("start")
        if (
            start is None
            or start[0] != "REG_DWORD"
            or start[1]
            not in {
                "0x0",
                "0x1",
                "0x2",
                "0x3",
            }
        ):
            message = "Winebus service is disabled or has an invalid startup policy"
            raise ReadinessError(message)
        driver = root.get("driver")
        if (
            driver is None
            or driver[0] != "REG_SZ"
            or re.fullmatch(
                re.escape(_SYSTEM_GUID) + r"\\[0-9]{4}", driver[1], re.IGNORECASE
            )
            is None
        ):
            message = (
                "Winebus root device is not associated with the System class driver"
            )
            raise ReadinessError(message)
        self._enter("registration")
        association = self._query(
            r"HKLM\System\CurrentControlSet\Control\Class" + "\\" + driver[1],
        )
        if association.get("infpath") != ("REG_SZ", "winebus.inf"):
            message = "Winebus root device has no matching installed driver association"
            raise ReadinessError(message)

    def _observe_command(
        self,
        process: subprocess.Popen[bytes],
        observation: dict[str, object] | None,
        errors: PrivateOutput | None,
        *,
        event: str,
        error: BaseException | None,
    ) -> None:
        """Publish borrowed private bytes without changing guard admission."""
        if self._command_observer is None or observation is None:
            return
        if errors is not None:
            if event == "settled":
                deadline = observation.get("deadline_monotonic")
                remaining = (
                    max(0.001, float(deadline) - time.monotonic())
                    if isinstance(deadline, (int, float))
                    else 0.001
                )
                errors.read_complete(timeout=remaining)
            payload, state = errors.snapshot_original()
            observation["stderr"] = {**state, "bytes": payload}
        observation.update(
            event=event,
            exit=process.returncode,
            original_error=error,
            cleanup_required=event == "before-cleanup" and error is not None,
        )
        # Publication is secondary when the original command already refused.
        try:
            self._command_observer(dict(observation))
        except Exception as publication_error:
            if error is None:
                raise
            error.add_note(
                "Wine command observation failed: "
                f"{type(publication_error).__name__}: {str(publication_error)[:4096]}"
            )

    def _command(  # noqa: C901, PLR0912, PLR0915 - one authoritative command deadline and owned failure-cleanup boundary.
        self,
        arguments: list[str],
        environment: Mapping[str, str],
        *,
        executable: Path | None = None,
    ) -> str:
        """Keep guard execution authoritative and optionally retain private facts."""
        observer = self._command_observer
        observation: dict[str, object] | None = None
        errors: PrivateOutput | None = None
        error_writer = subprocess.DEVNULL
        if observer is not None:
            errors, error_writer = PrivateOutput.open_pipe()
            observation = {
                "argv": [
                    str(self._wine64 if executable is None else executable),
                    *arguments,
                ],
                "started_monotonic": time.monotonic(),
                "timeout": self._timeout,
            }
        try:
            try:
                process = subprocess.Popen(  # noqa: S603 - Absolute configured Wine with fixed operation arguments.
                    [
                        str(self._wine64 if executable is None else executable),
                        *arguments,
                    ],
                    env=environment,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=error_writer,
                    start_new_session=True,
                )
            except OSError as error:
                message = "Cannot execute stock Wine for Xbox360 readiness"
                raise ReadinessError(message) from error
            finally:
                if errors is not None:
                    os.close(error_writer)
            completed = False
            original_error: BaseException | None = None
            identity_error: OSError | None = None
            try:
                if observation is not None:
                    observation["pid"] = process.pid
                    try:
                        parent, start = unreaped_child_identity(process)
                    except OSError as error:
                        identity_error = error
                        observation["identity_failure"] = {
                            "class": type(error).__name__,
                            "message": str(error)[:4096],
                            "errno": error.errno,
                        }
                    else:
                        observation.update(parent=parent, start=start)
                response = self._read_response(process, observation)
            except ReadinessError as error:
                original_error = error
                raise
            except subprocess.TimeoutExpired as error:
                message = "Winebus readiness command timed out; launch refused"
                original_error = ReadinessError(message)
                raise original_error from error
            except OSError as error:
                message = "Cannot read Wine readiness response; launch refused"
                original_error = ReadinessError(message)
                raise original_error from error
            else:
                completed = True
                if identity_error is not None:
                    # The original reader has drained and waited. Missing
                    # diagnostics refuse readiness, not the actual child result.
                    original_error = ReadinessError(
                        "Cannot establish Wine readiness child identity"
                    )
                    raise original_error from identity_error
                return response
            finally:
                try:
                    self._observe_command(
                        process=process,
                        observation=observation,
                        errors=errors,
                        event="before-cleanup",
                        error=original_error,
                    )
                finally:
                    if not completed:
                        # Never terminate a global server or another prefix.
                        with suppress(ProcessLookupError):
                            os.killpg(process.pid, signal.SIGKILL)
                        try:
                            process.wait(timeout=1)
                        except subprocess.TimeoutExpired as error:
                            message = (
                                "Wine readiness child did not stop after its timeout"
                            )
                            raise ReadinessError(message) from error
                    self._observe_command(
                        process=process,
                        observation=observation,
                        errors=errors,
                        event="settled",
                        error=original_error,
                    )
        finally:
            if errors is not None:
                errors.close()

    def _read_response(  # noqa: C901 - sole bounded stdout reader preserves partial failure output.
        self,
        process: subprocess.Popen[bytes],
        observation: dict[str, object] | None = None,
    ) -> str:
        """Bound pipe draining even when a descendant outlives the command process."""
        output = bytearray()
        deadline = time.monotonic() + self._timeout
        if observation is not None:
            observation["deadline_monotonic"] = deadline
        eof = False
        read_failed = False
        try:
            if process.stdout is None:
                message = "Cannot read Wine readiness response"
                raise ReadinessError(message)
            with process.stdout, selectors.DefaultSelector() as selector:
                os.set_blocking(process.stdout.fileno(), False)
                selector.register(process.stdout, selectors.EVENT_READ)
                while selector.get_map():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        message = "Winebus readiness command timed out; launch refused"
                        raise ReadinessError(message)
                    for key, _ in selector.select(remaining):
                        chunk = os.read(key.fd, 8192)
                        if not chunk:
                            eof = True
                            selector.unregister(key.fileobj)
                            continue
                        output.extend(chunk)
                        if len(output) > _MAX_OUTPUT:
                            message = (
                                "Winebus readiness response exceeded its output limit"
                            )
                            raise ReadinessError(message)
                status = process.wait(timeout=max(0.001, deadline - time.monotonic()))
            if status != 0:
                message = (
                    "Stock Wine could not complete Xbox360 readiness; launch refused"
                )
                raise ReadinessError(message)
            return output.decode("utf-8", errors="replace")
        except OSError:
            read_failed = True
            raise
        finally:
            if observation is not None:
                observation["stdout"] = {
                    "bytes": bytes(output[:_MAX_OUTPUT]),
                    "observed_bytes": len(output),
                    "eof": eof,
                    "truncated": len(output) > _MAX_OUTPUT,
                    "read_failed": read_failed,
                }
            output.clear()


def main(
    *,
    selection: ImageSelection | None = None,
    prefix: Path = PREFIX,
    wine: Path | None = None,
    launcher: str | None = None,
) -> int:
    """Prepare Winebus before configgen, then exec stock with original arguments.

    Args:
        selection: Validated packaged selection, or load immutable image metadata.
        prefix: Owned Xbox360 bottle, injectable for isolated process tests.
        wine: Explicit executable for isolated tests; production uses stock Wine.
        launcher: Explicit test exec target; production uses the stock launcher.

    Argument forwarding preserves the controller and game-launch information
    supplied by EmulationStation:

    - sys.argv[0] names our launcher script, so it is discarded.
    - sys.argv[1:] contains the original controller and game-launch arguments.
    - * expands those arguments into the replacement launcher's argument list.
    - The immutable image selection supplies the stock Wine and launcher paths.

    Successful exec replaces this process and never returns. The stock launcher
    determines the eventual exit status; handled preflight or exec failures
    return 1.
    """
    try:
        os.environ["GOW_DEBUG"] = debug_value(os.environ)
        stock = StockContract(
            ImageSelection.load(IMAGE_SELECTION) if selection is None else selection
        )
        stock_launcher = stock.launcher if launcher is None else launcher
        WinebusReadiness(
            prefix=prefix, wine64=Path(stock.wine) if wine is None else wine
        ).ensure_ready()
        os.execv(  # noqa: S606 - Absolute stock launcher.
            stock_launcher, [stock_launcher, *sys.argv[1:]]
        )
    except DebugPolicyError as error:
        sys.stderr.write("Xenia Winebus readiness: " + str(error) + ".\n")
        return 1
    except ReadinessError as error:
        sys.stderr.write("Xenia Winebus readiness: " + str(error) + ".\n")
        return 1
    except (ValueError, TypeError):
        sys.stderr.write("Xenia Winebus readiness: invalid packaged image selection.\n")
        return 1
    except OSError:
        sys.stderr.write("Xenia Winebus readiness: cannot exec the stock launcher.\n")
        return 1
    # Successful execv replaces this process; this explicit return is unreachable.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
