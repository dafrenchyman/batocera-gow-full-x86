"""Own first-use prefix setup and live Winebus admission without repairing data."""

import fcntl
import math
import os
import re
import stat
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path

from batocera_gow.runtime.emulators.xenia.command import WineCommand
from batocera_gow.runtime.emulators.xenia.errors import ReadinessError
from batocera_gow.runtime.emulators.xenia.process import PREFIX
from batocera_gow.runtime.project_debug import ProjectEvents, debug_value

WINE64 = Path("/usr/wine/wine-proton/bin/wine64")
_SERVICE = r"HKLM\System\CurrentControlSet\Services\winebus"
_ROOT_DEVICE = r"HKLM\System\CurrentControlSet\Enum\ROOT\WINE\WINEBUS"
_SYSTEM_GUID = "{4D36E97D-E325-11CE-BFC1-08002BE10318}"
_PENDING = ".gow-winebus-initializing"
_MAX_UPDATE_BYTES = 100
_DRIVER = "drive_c/windows/system32/drivers/winebus.sys"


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
        self._commands: WineCommand = WineCommand(
            wine64=wine64, timeout=command_timeout, observer=command_observer
        )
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
            self._commands.run(["wineboot.exe", "--update"], setup_environment)
            # wineboot may exit before its server flushes the registry files.
            # Wait only for this newly created prefix, never an operator session.
            self._enter("flush")
            self._commands.run(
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
        output = self._commands.run(["reg.exe", "query", key], self._environment)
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
