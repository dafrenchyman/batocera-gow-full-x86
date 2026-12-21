"""Bind stock-dispatched game events to the live native final keyboard.

This supports the explicitly admitted stock backends, not a generic wake interface.
Only stock gameStop after a previously pinned emulator dies and stock restores
its default context can request a classification refresh and metadata CHANGE.
"""

import json
import os
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from . import xenia_process
from .input_transport import (
    OwnedProcess,
    Source,
    final_input_descriptors,
    live,
    node_identity,
    process_stat,
    verify_application,
)
from .native_keyboard import open_udev_monitor, process_receipt, read_ioctl_bits
from .resources import RUNTIME_ROOT
from .selection import profile_selection
from .session_timing import inspect_retroarch_hotkey_delay
from .stock_contract import StockContract
from .stock_game_hook import HOOK_PATH, hook_identity, validate_launch_arguments
from .stock_game_receipt import open_receipt_control, publish_stock_game_receipt

MAX_PACKET = 65536
STOP_REQUEST_SECONDS = 4.0
CONTEXT_FIELDS = 2
HOOK_MODE = 0o755
HOOK_PROCESS_ARGUMENTS = 7

COLD_XENIA_LAUNCH = 2
_SELECTION = profile_selection("batocera-v44-v3")
_PF_EXITING = 0x00000004


def _pinned_task_exiting(process: OwnedProcess) -> bool:
    """Detect procfs teardown before the original pidfd becomes readable."""
    try:
        raw = Path(f"/proc/{process.pid}/stat").read_text(encoding="utf-8")
        fields = raw[raw.rindex(")") + 2 :].split()
        return int(fields[19]) == process.start and bool(int(fields[6]) & _PF_EXITING)
    except (OSError, ValueError, IndexError):
        return False


class ArgumentsPendingError(ValueError):
    """The process has no readable argv at this observation."""


def command_line(pid: int) -> list[str]:
    """Read bounded actual argv, never trust a request's claimed ancestry."""
    with Path(f"/proc/{pid}/cmdline").open("rb") as stream:
        payload = stream.read(MAX_PACKET + 1)
    if not payload:
        msg = "Process arguments not yet observable"
        raise ArgumentsPendingError(msg)
    if len(payload) > MAX_PACKET or not payload.endswith(b"\0"):
        msg = "Missing or oversized process arguments"
        raise ValueError(msg)
    return [item.decode("utf-8", "strict") for item in payload[:-1].split(b"\0")]


def stock_details(
    env: Mapping[str, str], final: Source, uid: int, *, timeout: float = 1.0
) -> dict[str, object]:
    """Read real stock bus details and bind its owner to the final creator."""
    result = subprocess.run(
        [
            sys.executable,
            "-E",
            "-s",
            "-B",
            "-m",
            "batocera_gow.runtime.native_keyboard",
            "details",
        ],
        env=env,
        cwd=RUNTIME_ROOT,
        capture_output=True,
        timeout=timeout,
        check=True,
    )
    value: object = json.loads(result.stdout)
    if (
        len(result.stdout) > MAX_PACKET
        or not isinstance(value, dict)
        or value.get("pid") != final.process.pid
        or value.get("uid") != uid
    ):
        msg = "Stock final service owner changed"
        raise RuntimeError(msg)
    return {str(key): item for key, item in value.items()}


def persisted_context() -> dict[str, object]:
    """Expose the stock-selected persisted context without granting write access."""
    descriptor = os.open(
        "/var/run/hotkeygen.state",
        os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
    )
    try:
        info = os.fstat(descriptor)
        payload = os.read(descriptor, MAX_PACKET + 1)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_mode & 0o022
            or len(payload) > MAX_PACKET
        ):
            msg = "Unsafe stock persisted context"
            raise RuntimeError(msg)
        value: object = json.loads(payload)
        if not isinstance(value, dict) or not isinstance(value.get("context"), dict):
            msg = "Stock persisted context is absent"
            raise ValueError(msg)  # noqa: TRY004 - malformed persisted stock JSON.
        return {str(key): item for key, item in value["context"].items()}
    finally:
        os.close(descriptor)


def default_context_name() -> str:
    """Read the actual packaged stock default, not an invented context label."""
    with Path("/etc/hotkeygen/default_context.conf").open("rb") as stream:
        payload = stream.read(MAX_PACKET + 1)
    value: object = json.loads(payload)
    name = value.get("name") if isinstance(value, dict) else None
    if len(payload) > MAX_PACKET or not isinstance(name, str):
        msg = "Actual stock default context is unavailable"
        raise ValueError(msg)
    return name


class StockGameLifecycle:
    """Own one actual stock launch and its independent root callback receipt."""

    def __init__(  # noqa: PLR0913 - independently owned root, app credentials, service environment, final and compositor remain explicit.
        self,
        *,
        root: Path,
        uid: int,
        gid: int,
        env: Mapping[str, str],
        final: Source,
        compositor: OwnedProcess,
        check: Callable[[], None],
        receipt_directory: Path | None = None,
    ) -> None:
        """Borrow existing service/final authority without starting another actor."""
        self.root, self.uid, self.gid = root, uid, gid
        self.env, self.final, self.compositor, self.check = (
            dict(env),
            final,
            compositor,
            check,
        )
        self.hook: dict[str, object] = {}
        self.launcher: OwnedProcess | None = None
        self.launcher_identity: dict[str, object] | None = None
        self.emulator: OwnedProcess | None = None
        self.emulator_identity: dict[str, object] | None = None
        self.pin_refusal: str | None = None
        self.arguments: list[str] = []
        self.default_context: object = None
        self.device: dict[str, object] | None = None
        self.admission: list[dict[str, object]] = []
        self.receipt: dict[str, object] | None = None
        self.xenia_launches: int = 0
        self.receipt_directory = receipt_directory
        self.receipt_directory_identity: tuple[int, int] | None = None
        if receipt_directory is not None:
            descriptor = open_receipt_control(receipt_directory)
            try:
                info = os.fstat(descriptor)
                self.receipt_directory_identity = info.st_dev, info.st_ino
            finally:
                os.close(descriptor)

    def final_state(self) -> tuple[dict[str, object], list[dict[str, object]]]:
        """Independently inspect creator, live record bytes and sole LabWC FDs."""
        self.check()
        final = self.final
        if (
            not final.valid()
            or final.node is None
            or final.udev is None
            or final.udev.record is None
            or not self.compositor.valid()
        ):
            msg = "Stock lifecycle lost the same final keyboard"
            raise RuntimeError(msg)
        record = final.udev.record
        if record.fd is None or record.identity is None:
            msg = "Final keyboard metadata disappeared"
            raise RuntimeError(msg)
        descriptor = os.open(
            record.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=record.fd
        )
        try:
            info = os.fstat(descriptor)
            content = os.read(descriptor, MAX_PACKET)
            if (
                (info.st_dev, info.st_ino) != record.identity
                or info.st_uid != 0
                or info.st_mode & 0o022
                or content != record.content
            ):
                msg = "Final keyboard metadata changed"
                raise RuntimeError(msg)
        finally:
            os.close(descriptor)
        node = final.node.path.stat()
        descriptors = final_input_descriptors(self.compositor.pid, node)
        if len(descriptors) != 1:
            msg = "Stock lifecycle requires the sole final LabWC FD"
            raise RuntimeError(msg)
        device: dict[str, object] = {
            "source": final.summary(),
            "creator": process_receipt(final.process),
            "creator_fd": final.number,
            "node_identity": list(node_identity(node)),
            "devt": node.st_rdev,
            "metadata_identity": list(record.identity),
            "metadata": content.decode("ascii"),
        }
        admission: list[dict[str, object]] = [
            {
                "fd": number,
                "node_identity": list(
                    node_identity(
                        Path(f"/proc/{self.compositor.pid}/fd/{number}").stat()
                    )
                ),
            }
            for number in descriptors
        ]
        return device, admission

    def state(self) -> dict[str, object]:
        """Read evidence only. This method never emits events or notifications."""
        device, admission = self.final_state()
        details = stock_details(self.env, self.final, self.uid)
        try:
            context: object = persisted_context()
        except FileNotFoundError:
            context = None
        numeric = details["context"]
        if not isinstance(numeric, list) or len(numeric) != CONTEXT_FIELDS:
            msg = "Stock live context shape differs"
            raise ValueError(msg)
        mappings = details.get("mappings")
        if not isinstance(mappings, list):
            msg = "Stock live device-loop membership is absent"
            raise ValueError(msg)  # noqa: TRY004 - malformed external stock bus details.
        return {
            "device": device,
            "admission": admission,
            "context": {"name": numeric[0], "keys": numeric[1]},
            "persisted_context": context,
            "numeric_context": numeric,
            "mappings": mappings,
            "baseline_context": self.default_context,
            "default_context_reset": self.default_context is not None
            and numeric == self.default_context,
            "receipt": self.receipt,
            "hook": self.hook,
            "emulator": self.emulator_identity,
            "launcher": self.launcher_identity,
            "pin_refusal": self.pin_refusal,
        }

    def _peer(self, peer: OwnedProcess, arguments: list[str]) -> OwnedProcess:
        if not self.hook.get("effective_executable"):
            msg = "Stock hook did not pass effective execution admission"
            raise PermissionError(msg)
        script = hook_identity(HOOK_PATH)
        if (
            script["inode"] != self.hook.get("inode")
            or script["content"] != self.hook.get("content")
            or script["mode"] != HOOK_MODE
        ):
            msg = "Stock hook was modified after admission"
            raise PermissionError(msg)
        argv = command_line(peer.pid)
        if (
            len(argv) != HOOK_PROCESS_ARGUMENTS
            or argv[1:] != [str(HOOK_PATH), *arguments]
            or not Path(f"/proc/{peer.pid}/exe").samefile("/usr/bin/python3")
        ):
            msg = "Lifecycle request did not originate in the stock hook"
            raise PermissionError(msg)
        launcher = OwnedProcess(peer.parent)
        try:
            verify_application(process=launcher, uid=self.uid, gid=self.gid)
            validate_launch_arguments(arguments, command_line(launcher.pid))
            if not Path(f"/proc/{launcher.pid}/exe").samefile("/usr/bin/python3"):
                msg = "Stock launcher interpreter identity changed"
                raise PermissionError(msg)  # noqa: TRY301 - close the launcher pin on refused executable.
            current = launcher.pid
            while current != self.compositor.pid:
                if current <= 1:
                    msg = "Stock launcher is outside owned LabWC ancestry"
                    raise PermissionError(msg)  # noqa: TRY301 - close the launcher pin on refused ancestry.
                current, _start = process_stat(current)
            if not peer.valid() or not launcher.valid():
                raise ProcessLookupError(peer.pid)  # noqa: TRY301 - close the launcher pin on concurrent exit.
        except BaseException:
            launcher.close()
            raise
        return launcher

    def event(self, peer: OwnedProcess, arguments: Sequence[str]) -> dict[str, object]:
        """Admit actual stock dispatch, distinguishing unsupported routes honestly."""
        args = list(arguments)
        accepted = self._peer(peer, args)
        launcher: OwnedProcess | None = accepted
        try:
            if args[1:4] not in (
                ["mrboom", "libretro", "mrboom"],
                ["psx", "duckstation", "duckstation"],
                ["xbox360", "xenia-canary", "xenia-canary"],
                ["xbox", "xemu", "xemu"],
            ):
                return {"applicability": "not-qualified", "arguments": args}
            if args[0] == "gameStart":
                if self.launcher is not None and self.launcher.valid():
                    msg = "Stock lifecycle launch collision"
                    raise RuntimeError(msg)
                self.close()
                if args[1:4] == ["xbox360", "xenia-canary", "xenia-canary"]:
                    self.xenia_launches += 1
                self.launcher = accepted
                launcher = None
                self.launcher_identity = process_receipt(accepted)
                self.launcher_identity["argv"] = command_line(accepted.pid)
                self.arguments = args
                self._publish(
                    {
                        "status": "pending",
                        "event": "gameStart",
                        "arguments": args,
                        "launcher": self.launcher_identity,
                    }
                )
                self.default_context = stock_details(self.env, self.final, self.uid)[
                    "context"
                ]
                if (
                    not isinstance(self.default_context, list)
                    or len(self.default_context) != CONTEXT_FIELDS
                    or self.default_context[0] != default_context_name()
                    or not isinstance(self.default_context[1], dict)
                ):
                    msg = "Stock launch did not begin in its default context"
                    raise RuntimeError(msg)
                self.device, self.admission = self.final_state()
                self._publish(
                    {
                        "status": "pending",
                        "event": "gameStart",
                        "arguments": args,
                        "launcher": self.launcher_identity,
                        "baseline_context": self.default_context,
                    }
                )
                return {"event": "gameStart", "accepted": True}
            if (
                self.launcher is None
                or self.launcher_identity is None
                or process_receipt(accepted)
                != {
                    key: value
                    for key, value in self.launcher_identity.items()
                    if key != "argv"
                }
                or command_line(accepted.pid) != self.launcher_identity["argv"]
                or args[1:] != self.arguments[1:]
            ):
                msg = "Stock gameStop launch identity disagrees"
                raise PermissionError(msg)
            return self._stop(peer, args)
        finally:
            if launcher is not None:
                launcher.close()

    def _emulator_selection(self, accepted: OwnedProcess) -> tuple[list[str], bool]:
        """Distinguish torn-down procfs reads from malformed live process data."""
        try:
            argv = command_line(accepted.pid)
            selected = self._selected_emulator(accepted.pid, argv)
        except ValueError as error:
            # The kernel can release argv before publishing pidfd exit readiness.
            if accepted.valid() and not _pinned_task_exiting(accepted):
                raise
            raise ProcessLookupError(accepted.pid) from error
        if not accepted.valid():
            raise ProcessLookupError(accepted.pid)
        return argv, selected

    def _emulator_arguments(self, accepted: OwnedProcess) -> list[str]:
        """Validate the existing stock backend, ancestry or exact Wine authority."""
        launcher = self.launcher
        if launcher is None or not launcher.valid():
            msg = "No accepted active stock launch"
            raise PermissionError(msg)
        if self.arguments[1:4] == ["xbox360", "xenia-canary", "xenia-canary"]:
            if accepted.start < launcher.start:
                msg = "Wine guest is outside the accepted launch epoch"
                raise PermissionError(msg)
        else:
            current = accepted.pid
            while current != launcher.pid:
                if current <= 1:
                    msg = "Emulator is outside the accepted launcher"
                    raise PermissionError(msg)
                current, _start = process_stat(current)
        argv, selected = self._emulator_selection(accepted)
        if not selected:
            msg = "Actual emulator selection differs from stock hook"
            raise PermissionError(msg)
        verify_application(process=accepted, uid=self.uid, gid=self.gid)
        if not accepted.valid() or not launcher.valid():
            raise ProcessLookupError(accepted.pid)
        return argv

    def _selected_emulator(self, pid: int, argv: list[str]) -> bool:
        """Match the actual executable and selection for the accepted stock route."""
        if self.arguments[1:4] == ["xbox360", "xenia-canary", "xenia-canary"]:
            return xenia_process.selected_process(
                pid, self.arguments[-1], selection=_SELECTION, uid=self.uid
            )
        if self.arguments[1:4] == ["psx", "duckstation", "duckstation"]:
            return Path(f"/proc/{pid}/exe").samefile(
                "/usr/bin/duckstation-qt"
            ) and argv == [
                "/usr/bin/duckstation-qt",
                "-batch",
                "-nogui",
                "--",
                self.arguments[-1],
            ]
        if self.arguments[1:4] == ["xbox", "xemu", "xemu"]:
            # Stock44 selects the disc through its generated TOML, not argv.
            # Exact launch ancestry and this closed command exclude -version.
            return Path(f"/proc/{pid}/exe").samefile("/usr/bin/xemu") and argv == [
                "/usr/bin/xemu",
                "-config_path",
                "/userdata/system/configs/xemu/xemu.toml",
            ]
        positions = [index for index, value in enumerate(argv) if value == "-L"]
        return (
            Path(f"/proc/{pid}/exe").samefile("/usr/bin/retroarch")
            and len(positions) == 1
            and positions[0] + 1 < len(argv)
            and argv[positions[0] + 1] == "/usr/lib/libretro/mrboom_libretro.so"
            and self.arguments[-1] in argv
        )

    def menu_modifier_seconds(self) -> float:
        """Hold Guide through the actual MrBoom hotkey suppression frame policy."""
        emulator = self.emulator
        if emulator is None or self.emulator_identity is None or not emulator.valid():
            message = "No pinned MrBoom emulator for menu modifier admission"
            raise RuntimeError(message)
        arguments = command_line(emulator.pid)
        if arguments != self.emulator_identity.get("argv") or not Path(
            f"/proc/{emulator.pid}/exe"
        ).samefile("/usr/bin/retroarch"):
            message = "Pinned MrBoom emulator changed before its menu chord"
            raise RuntimeError(message)
        frames = inspect_retroarch_hotkey_delay(
            argv=arguments,
            cwd=Path(f"/proc/{emulator.pid}/cwd").resolve(strict=True),
        )
        # MrBoom's libretro core executes at 60Hz, independently of output mode.
        # Include one whole frame for the modifier's position within a core tick.
        return (frames + 1) / 60

    def tick(self) -> None:
        """Discover one exact production actor, without diagnostic registration."""
        if (
            self.launcher is None
            or not self.launcher.valid()
            or self.emulator is not None
            or self.pin_refusal is not None
        ):
            return
        candidates: list[tuple[OwnedProcess, dict[str, object]]] = []
        try:
            self._discover_emulators(candidates)
            if self.pin_refusal is not None or not candidates:
                return
            if len(candidates) != 1:
                self.pin_refusal = (
                    "Multiple exact emulators match the accepted stock launch"
                )
                return
            self.emulator, self.emulator_identity = candidates.pop()
        except ArgumentsPendingError:
            # During exec, the new exe can be visible before argv. Defer the
            # whole discovery pass so a second match cannot hide that candidate.
            return
        finally:
            for candidate, _identity in candidates:
                candidate.close()

    def _emulator_executable(self) -> Path:
        """Select only the executable of the already admitted stock hook route."""
        if self.arguments[1:4] == ["xbox360", "xenia-canary", "xenia-canary"]:
            return Path(StockContract(_SELECTION).wine_preloader)
        if self.arguments[1:4] == ["psx", "duckstation", "duckstation"]:
            return Path("/usr/bin/duckstation-qt")
        if self.arguments[1:4] == ["xbox", "xemu", "xemu"]:
            return Path("/usr/bin/xemu")
        return Path("/usr/bin/retroarch")

    def _discover_emulators(
        self, candidates: list[tuple[OwnedProcess, dict[str, object]]]
    ) -> None:
        """Keep every matching pidfd until uniqueness and authority are established."""
        executable = self._emulator_executable()
        for entry in Path("/proc").iterdir():
            if not entry.name.isdecimal():
                continue
            pid = int(entry.name)
            try:
                if not (entry / "exe").samefile(executable):
                    continue
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
            candidate: OwnedProcess | None = None
            try:
                candidate = OwnedProcess(pid)
                _argv, selected = self._emulator_selection(candidate)
                if not selected:
                    continue
                argv = self._emulator_arguments(candidate)
                candidates.append(
                    (candidate, {**process_receipt(candidate), "argv": argv})
                )
                candidate = None
            except PermissionError as error:
                self.pin_refusal = str(error)
                return
            except (FileNotFoundError, ProcessLookupError):
                continue
            finally:
                if candidate is not None:
                    candidate.close()

    def _publish(self, value: dict[str, object]) -> None:
        self.receipt = value
        temporary = self.root / "stock-game-stop.tmp"
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(value, stream)
            stream.write("\n")
        temporary.chmod(0o644)
        temporary.replace(self.root / "stock-game-stop.json")
        if (
            value.get("event") == "gameStop"
            and self.receipt_directory is not None
            and self.receipt_directory_identity is not None
        ):
            publish_stock_game_receipt(
                self.receipt_directory,
                self.receipt_directory_identity,
                value,
                filename=(
                    "stock-game-stop-cold.json"
                    if self.arguments[1:4]
                    == ["xbox360", "xenia-canary", "xenia-canary"]
                    and self.xenia_launches == COLD_XENIA_LAUNCH
                    else "stock-game-stop.json"
                ),
            )

    def _stop(self, peer: OwnedProcess, arguments: list[str]) -> dict[str, object]:  # noqa: C901, PLR0912, PLR0915 - retain all independent same-device, death/reset, timing, notification and failure-publication checks in one bounded transaction.
        started = time.monotonic()
        receipt: dict[str, object] = {
            "status": "failed",
            "event": "gameStop",
            "arguments": arguments,
            "effective_executable": True,
            "stock_dispatched": True,
            "independent": True,
            "request_accepted": False,
            "metadata_change": False,
            "emulator_exited": False,
            "default_context_reset": False,
            "launcher": self.launcher_identity,
            "emulator": self.emulator_identity,
            "caller": process_receipt(peer),
            "compatibility_path": (
                "actual stock-dispatched owned gameStop metadata refresh"
            ),
            "autonomous_launcher_exit": False,
        }
        receipt["baseline_context"] = self.default_context
        receipt["pin_refusal"] = self.pin_refusal
        try:
            if self.receipt is not None and self.receipt.get("event") == "gameStop":
                msg = "Stock gameStop callback was already consumed"
                raise PermissionError(msg)
            if self.emulator is None or live(self.emulator.fd):
                msg = "Stock gameStop preceded pinned emulator death"
                raise PermissionError(msg)
            receipt["emulator_exited"] = True
            details = stock_details(self.env, self.final, self.uid, timeout=1.0)
            if details["context"] != self.default_context:
                msg = "Stock gameStop preceded default-context reset"
                raise PermissionError(msg)
            receipt.update(
                default_context_reset=True,
                context=details["context"],
                reset_context=details["context"],
            )
            if self.final.reader is None:
                msg = "Final keyboard neutral-state reader disappeared"
                raise RuntimeError(msg)  # noqa: TRY301 - publish independent failure evidence and elapsed bound.
            while read_ioctl_bits(
                descriptor=self.final.reader, request=0x80604518, size=96
            ):
                if time.monotonic() >= started + STOP_REQUEST_SECONDS - 1.0:
                    msg = "Final keyboard remained held after stock exit"
                    raise TimeoutError(msg)
                self.check()
                time.sleep(0.01)
            receipt["neutral"] = True
            before, admission_before = self.final_state()
            if before != self.device or admission_before != self.admission:
                msg = "Final creator/device/admission changed during game"
                raise PermissionError(msg)
            receipt.update(
                device_before=before,
                admission_before=admission_before,
                request_accepted=True,
            )
            if self.final.udev is None:
                msg = "Final keyboard metadata authority disappeared"
                raise RuntimeError(msg)  # noqa: TRY301 - publish independent failure evidence and elapsed bound.

            def unchanged() -> None:
                current_device, current_admission = self.final_state()
                if (
                    current_device != before
                    or current_admission != admission_before
                    or not peer.valid()
                    or self.launcher is None
                    or not self.launcher.valid()
                ):
                    msg = "Stock callback final authority changed before notification"
                    raise PermissionError(msg)
                if (
                    self.launcher_identity is None
                    or process_receipt(self.launcher)
                    != {
                        key: value
                        for key, value in self.launcher_identity.items()
                        if key != "argv"
                    }
                    or command_line(self.launcher.pid) != self.launcher_identity["argv"]
                    or process_receipt(peer) != receipt["caller"]
                ):
                    msg = "Stock callback process identity changed before notification"
                    raise PermissionError(msg)
                if self.final.reader is None or read_ioctl_bits(
                    descriptor=self.final.reader, request=0x80604518, size=96
                ):
                    msg = "Final keyboard became held before metadata CHANGE"
                    raise PermissionError(msg)

            monitor = open_udev_monitor()
            receipt["notification"] = self.final.udev.refresh(
                deadline=started + STOP_REQUEST_SECONDS - 0.25, guard=unchanged
            )
            observed = False
            while time.monotonic() < started + STOP_REQUEST_SECONDS:
                event = monitor.poll(
                    timeout=min(
                        0.05,
                        max(0.0, started + STOP_REQUEST_SECONDS - time.monotonic()),
                    )
                )
                if (
                    getattr(event, "action", None) == "change"
                    and self.final.node is not None
                    and getattr(event, "device_node", None) == str(self.final.node.path)
                ):
                    receipt["notification_observed"] = {
                        "action": "change",
                        "node": str(self.final.node.path),
                        "monotonic_ns": time.monotonic_ns(),
                    }
                    observed = True
                    break
            if not observed:
                msg = "Independent same-device metadata CHANGE observation missing"
                raise TimeoutError(msg)
            receipt["metadata_change"] = True
            after, admission_after = self.final_state()
            receipt.update(device_after=after, admission_after=admission_after)
            if after != before or admission_after != admission_before:
                msg = "Metadata refresh changed the final keyboard or admission"
                raise RuntimeError(msg)  # noqa: TRY301 - publish independent changed-authority failure evidence.
            elapsed = time.monotonic() - started
            receipt["request_seconds"] = elapsed
            if elapsed > STOP_REQUEST_SECONDS:
                msg = "Stock lifecycle request exceeded its bound"
                raise TimeoutError(msg)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            receipt["error"] = str(error)
            raise
        else:
            receipt["status"] = "passed"
            return receipt
        finally:
            receipt["request_seconds"] = time.monotonic() - started
            self._publish(receipt)

    def close(self) -> None:
        """Release pins only, never signal a stock launcher or emulator."""
        if self.emulator is not None:
            self.emulator.close()
            self.emulator = None
        if self.launcher is not None:
            self.launcher.close()
            self.launcher = None
        self.emulator_identity = None
        self.launcher_identity = None
        self.pin_refusal = None
