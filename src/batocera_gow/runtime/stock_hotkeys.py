"""Construct stock final input, then run its daemon without root command authority.

Stock v44 accepts shell commands in contexts. Dropping only capabilities while
retaining UID0 is not enough. The service keeps its already-created UInput file
descriptor, but runs stock mappings and commands as the application account.
The daemon is nondumpable, and its retained descriptors cannot survive exec.
"""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import importlib
import os
import re
import socket
import stat
import struct
from pathlib import Path
from types import new_class
from typing import TYPE_CHECKING, ClassVar, Protocol, runtime_checkable

from .input_transport import (
    LIBC,
    device_identity,
    no_new_privileges,
    process_stat,
    sysname,
)
from .native_ordinary import (
    COMPLETION_TIMEOUT,
    ROOT,
    OwnedInput,
    Reader,
    StockCompletion,
    Target,
    load_route,
)

if TYPE_CHECKING:
    # Typeshed's inherited ctypes _fields_ contract uses this private alias.
    from _ctypes import _CDataType  # pyright: ignore[reportPrivateUsage]
    from collections.abc import Awaitable, Callable, Mapping, Sequence


COMPLETION_MODE = 0o660


@runtime_checkable
class InputTarget(Protocol):
    """The retained stock UInput creator descriptor."""

    fd: int


class InputDevice(Protocol):
    """Only the pyudev path required by namespace admission."""

    device_node: str | None


@runtime_checkable
class DeviceHandler(Protocol):
    """The exact unchanged stock asynchronous daemon admission callback."""

    def __call__(self, daemon: object, device: InputDevice, /) -> None:
        """Admit a stock-enumerated input device."""
        ...


@runtime_checkable
class Daemon(Protocol):
    """Stock asynchronous daemon lifecycle without importing host-only stubs."""

    target: InputTarget

    def run(self) -> Awaitable[None]:
        """Run unchanged stock processing with the already-created target."""
        ...


@runtime_checkable
class DaemonFactory(Protocol):
    """The exact v44 constructor inspected by the packaged API gate."""

    def __call__(self, *, permanent: bool, debug: bool) -> Daemon:
        """Create the final input device before the irreversible UID drop."""
        ...


@runtime_checkable
class StockLoop(Protocol):
    """The unchanged stock DeviceLoop and its own mapped activation state."""

    mappings: dict[int, str]
    active_hotkeys: Mapping[int, object]

    def start(self, complete: Callable[[StockLoop], None]) -> StockLoop:
        """Start stock's task and its original close/completion callbacks."""
        ...


class LoopFactory(Protocol):
    """Construct the original loop, never replace its processing or cancellation."""

    def __call__(
        self,
        device: OwnedInput,
        mappings: dict[int, str],
        begin: Callable[[str], Awaitable[object]],
        *,
        debug: bool,
    ) -> StockLoop:
        """Construct unchanged stock mapped-event processing."""
        ...


class TargetFactory(Protocol):
    """The single bounded stock final constructor invocation."""

    def __call__(self, *, name: str, events: dict[int, list[int]]) -> Target:
        """Create the sole stock final during privileged bootstrap."""
        ...


class ReaderFactory(Protocol):
    """Open the precise root-authorized evmapy event node."""

    def __call__(self, path: str) -> Reader:
        """Open the authorized node using stock's original evdev factory."""
        ...


class EvdevAPI(Protocol):
    """The inspected constructor seams restored before daemon.run."""

    UInput: TargetFactory
    InputDevice: ReaderFactory


@runtime_checkable
class StockAPI(Protocol):
    """Existing stock factories; original DeviceLoop is always retained."""

    evdev: EvdevAPI
    DeviceLoop: LoopFactory

    def get_device_mapping(self, device: Reader, debug: bool) -> dict[int, str]:  # noqa: FBT001 - original positional stock API.
        """Read stock associations without inventing fallback mappings."""
        ...


@runtime_checkable
class OwnedDaemon(Protocol):
    """Only state used by the stock scoped admission override."""

    target: Target
    device_loops: dict[str, StockLoop]
    debug: bool


@runtime_checkable
class BeginHotkey(Protocol):
    """Stock's unchanged bound activation callback."""

    def __call__(self, action: str) -> Awaitable[object]:
        """Begin stock's selected action unchanged."""
        ...


@runtime_checkable
class CompleteLoop(Protocol):
    """Stock's unchanged removal callback, including device reader close."""

    def __call__(self, loop: StockLoop) -> None:
        """Run stock's device-loop removal callback."""
        ...


def connect_completion(route: Mapping[str, object]) -> StockCompletion:
    """Connect only to this root-owned generation's completion receiver."""
    details = route.get("completion")
    generation = route.get("generation")
    if not isinstance(details, dict) or type(generation) is not int:
        message = "Missing owned stock completion authorization"
        raise ValueError(message)
    token, pid, start = details.get("token"), details.get("pid"), details.get("start")
    if (
        type(token) is not int
        or not 0 < token < 2**31
        or type(pid) is not int
        or type(start) is not int
    ):
        message = "Invalid owned stock completion identity"
        raise ValueError(message)
    path = ROOT / f"shortcut-drain-{token}.socket"
    info = path.stat(follow_symlinks=False)
    if (
        not stat.S_ISSOCK(info.st_mode)
        or info.st_uid != 0
        or stat.S_IMODE(info.st_mode) != COMPLETION_MODE
        or info.st_nlink != 1
    ):
        message = "Stock completion socket is not root-owned"
        raise PermissionError(message)
    channel = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        channel.settimeout(COMPLETION_TIMEOUT)
        channel.connect(str(path))
        actual_pid, uid, _gid = struct.unpack(
            "3i", channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        if actual_pid != pid or uid != 0 or process_stat(pid)[1] != start:
            message = "Stock completion receiver identity changed"
            raise PermissionError(message)  # noqa: TRY301 - peer rejection must close the newly connected channel through the same cleanup boundary.
        return StockCompletion(channel=channel, generation=generation, token=token)
    except BaseException:
        channel.close()
        raise


def admit_owned(module: StockAPI, daemon: object, route: Mapping[str, object]) -> None:  # noqa: C901 - independently bind opened node, configured events and retained stock final before admission.
    """Admit even an association-empty owned source without inventing mappings."""
    if not isinstance(daemon, OwnedDaemon):
        msg = "Missing owned stock input loop state"
        raise TypeError(msg)
    node = route["node"]
    if not isinstance(node, str):
        msg = "Owned ordinary input node is absent"
        raise TypeError(msg)
    final = route.get("final")
    if (
        not isinstance(final, dict)
        or not isinstance(final.get("process"), dict)
        or final["process"].get("pid") != os.getpid()
        or final["process"].get("start") != process_stat(os.getpid())[1]
        or final.get("creator_fd") != daemon.target.fd
        or final.get("sysname") != sysname(daemon.target.fd)
    ):
        msg = "Ordinary route names a different stock final creator"
        raise RuntimeError(msg)
    if node in daemon.device_loops:
        return
    # These inspected stock callbacks retain activation and loop-close ownership.
    begin: object = getattr(daemon, "_Daemon__begin_hotkey")  # noqa: B009 - inspected runtime-private callback, absent from the public structural protocol.
    complete: object = getattr(daemon, "_Daemon__on_device_loop_complete")  # noqa: B009 - inspected runtime-private callback, absent from the public structural protocol.
    if not isinstance(begin, BeginHotkey) or not isinstance(complete, CompleteLoop):
        msg = "Missing unchanged stock loop callbacks"
        raise TypeError(msg)
    reader = module.evdev.InputDevice(node)
    wrapped: OwnedInput | None = None
    try:
        info = os.fstat(reader.fd)
        capabilities = reader.capabilities(absinfo=False)
        events = route["events"]
        if (
            not isinstance(events, dict)
            or set(events) != {"1", "2"}
            or route["node_identity"] != [info.st_dev, info.st_ino, info.st_rdev]
            or reader.name != "evmapy"
        ):
            msg = "Opened ordinary input differs from root authorization"
            raise RuntimeError(msg)  # noqa: TRY301 - close the newly opened reader on refused identity.
        checked: dict[str, list[int]] = {}
        for kind in (1, 2):
            codes = events[str(kind)]
            if (
                not isinstance(codes, list)
                or any(type(code) is not int for code in codes)
                or codes != sorted(set(codes))
                or capabilities.get(kind, []) != codes
            ):
                msg = "Ordinary input capabilities differ from root authorization"
                raise RuntimeError(msg)  # noqa: TRY301 - close the newly opened reader on refused capabilities.
            checked[str(kind)] = codes
        mappings = module.get_device_mapping(reader, daemon.debug)
        wrapped = OwnedInput(
            reader=reader,
            target=daemon.target,
            events=checked,
            mappings=lambda: loop.mappings,
            active=lambda code: code in loop.active_hotkeys,
            completion=connect_completion(route),
        )
        loop = module.DeviceLoop(wrapped, mappings, begin, debug=daemon.debug)
        daemon.device_loops[node] = loop.start(complete)
    except BaseException:
        if wrapped is not None:
            wrapped.close()
        else:
            reader.close()
        raise


def admit_device(
    handler: DeviceHandler,
    daemon: object,
    device: InputDevice,
    *,
    final_node: str,
) -> None:
    """Ignore only an exact unexposed event-node open, never owned final loss."""
    try:
        handler(daemon, device)
    except FileNotFoundError as error:
        node = device.device_node
        if (
            node == final_node
            or node != error.filename
            or node is None
            or re.fullmatch(r"/dev/input/event[0-9]+", node) is None
        ):
            raise


def construct_daemon(daemon_class: type, module: object) -> Daemon:  # noqa: C901 - retain exact original stock constructors and restore the sole bootstrap factory on every path.
    """Adapt only the owned ordinary source; retain original stock loop behavior."""
    handler: object = getattr(daemon_class, "_Daemon__add_udev_device", None)
    if not isinstance(handler, DeviceHandler) or not isinstance(module, StockAPI):
        message = "Missing stock input admission callback or constructor API"
        raise TypeError(message)
    final_node: str | None = None

    def add_device(daemon: object, device: InputDevice) -> None:
        if final_node is None:
            message = "Stock input admission preceded final device creation"
            raise RuntimeError(message)
        route = load_route(device.device_node)
        if route is None:
            admit_device(handler, daemon, device, final_node=final_node)
        else:
            admit_owned(module, daemon, route)

    def namespace(values: dict[str, object]) -> None:
        values["_Daemon__add_udev_device"] = add_device

    factory: object = new_class(
        "ContainerNativeHotkeys", (daemon_class,), exec_body=namespace
    )
    if not isinstance(factory, DaemonFactory):
        message = "Missing asynchronous stock hotkey daemon constructor"
        raise TypeError(message)
    original = module.evdev.UInput
    created: Target | None = None

    def final_factory(*, name: str, events: dict[int, list[int]]) -> Target:
        nonlocal created
        if created is not None or set(events) != {1, 2} or events[2] != [0, 1]:
            msg = "Stock final constructor differs from the inspected API"
            raise RuntimeError(msg)
        # Bootstrap only: stock declares X/Y; configured wheel output needs its
        # real kernel capability on this same final, never a second writer.
        created = original(name=name, events={1: events[1], 2: [0, 1, 8]})
        return created

    module.evdev.UInput = final_factory
    try:
        daemon = factory(permanent=True, debug=False)
    finally:
        module.evdev.UInput = original
    if daemon.target is not created:
        msg = "Stock final target is not its sole bootstrap device"
        raise RuntimeError(msg)
    if not isinstance(daemon, Daemon) or not isinstance(daemon.target, InputTarget):
        message = "Missing asynchronous stock hotkey lifecycle or retained target"
        raise TypeError(message)
    event, _ = device_identity(sysname(daemon.target.fd))
    final_node = "/dev/input/" + event
    return daemon


class _CapabilityHeader(ctypes.Structure):
    """Linux capability ABI version and calling process identifier."""

    _fields_: ClassVar[
        Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]
    ] = [
        ("version", ctypes.c_uint32),
        ("pid", ctypes.c_int),
    ]


class _CapabilityData(ctypes.Structure):
    """One 32-bit word of each independently cleared capability set."""

    _fields_: ClassVar[
        Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]
    ] = [
        ("effective", ctypes.c_uint32),
        ("permitted", ctypes.c_uint32),
        ("inheritable", ctypes.c_uint32),
    ]


def clear_capability_sets() -> None:
    """Clear effective, permitted, inheritable and ambient capabilities.

    Call after changing UID. The bounding set is unchanged; callers requiring
    full application confinement should use confine_service instead.
    """
    header = _CapabilityHeader(version=0x20080522, pid=0)
    data = (_CapabilityData * 2)()
    if LIBC.capset(ctypes.byref(header), ctypes.byref(data)):
        raise OSError(ctypes.get_errno(), "cannot clear service capability sets")
    if LIBC.prctl(47, 4, 0, 0, 0):  # PR_CAP_AMBIENT_CLEAR_ALL
        raise OSError(ctypes.get_errno(), "cannot clear service ambient capabilities")


def confine_service(*, uid: int, gid: int, groups: list[int]) -> None:
    """Irreversibly drop root and prevent same-UID access to the retained UIFD."""
    for descriptor in Path("/proc/self/fd").iterdir():
        number = int(descriptor.name)
        if number in (0, 1, 2):
            continue
        try:
            os.set_inheritable(number, False)  # noqa: FBT003 - this positional-only OS API explicitly clears FD inheritance.
        except OSError:
            # Listing /proc/self/fd includes the now-closed directory descriptor.
            if descriptor.exists():
                raise
    last_capability = int(Path("/proc/sys/kernel/cap_last_cap").read_text().strip())
    for capability in range(last_capability + 1):
        if LIBC.prctl(24, capability, 0, 0, 0):  # PR_CAPBSET_DROP
            raise OSError(ctypes.get_errno(), "cannot clear service capability bound")
    os.setgroups(groups)
    os.setgid(gid)
    os.setuid(uid)
    # UID changes alone do not clear inherited sets or inherited keepcaps state.
    clear_capability_sets()
    no_new_privileges()
    if LIBC.prctl(4, 0, 0, 0, 0):  # PR_SET_DUMPABLE
        raise OSError(ctypes.get_errno(), "cannot protect retained input descriptor")
    if os.getresuid() != (uid, uid, uid) or os.getresgid() != (gid, gid, gid):
        message = "Stock input service did not permanently surrender root"
        raise RuntimeError(message)


def attest_service_confinement(
    *, uid: int, gid: int, groups: list[int]
) -> dict[str, object]:
    """Return a receipt only if the process still has exactly the app's authority.

    Check all UID/GID slots, groups, capability sets, no-new-privileges, and
    dumpability. Raise RuntimeError before admitting any mismatched process.
    """
    fields = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text().splitlines()
        if ":" in line
    )
    if (
        os.getresuid() != (uid,) * 3
        or os.getresgid() != (gid,) * 3
        or sorted(os.getgroups()) != sorted(groups)
    ):
        message = "Shortcut child identity changed"
        raise RuntimeError(message)
    if (
        fields["Uid"].split() != [str(uid)] * 4
        or fields["Gid"].split() != [str(gid)] * 4
    ):
        message = "Shortcut child identity changed"
        raise RuntimeError(message)
    if any(
        int(fields[key].strip(), 16)
        for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
    ):
        message = "Shortcut child retained capabilities"
        raise RuntimeError(message)
    if fields["NoNewPrivs"].strip() != "1" or LIBC.prctl(3, 0, 0, 0, 0) != 0:
        message = "Shortcut child confinement changed"
        raise RuntimeError(message)
    return {
        "uid": uid,
        "gid": gid,
        "groups": sorted(groups),
        "capabilities": 0,
        "bounding": 0,
        "ambient": 0,
        "no_new_privs": 1,
        "dumpable": 0,
    }


async def run_service(*, uid: int, gid: int, groups: list[int]) -> None:
    """Create stock UInput as root and permanently surrender root before run.

    Root owns surrounding device publication, not context command execution.
    The same unprivileged app identity preserves stock userdata/game authority.
    """
    if os.geteuid() != 0 or uid <= 0 or gid <= 0 or 0 in groups:
        message = "Stock input bootstrap requires root and a non-root service identity"
        raise RuntimeError(message)
    module = importlib.import_module("hotkeygen.daemon")
    daemon_class: object = getattr(module, "Daemon", None)
    if not isinstance(daemon_class, type):
        message = "Missing asynchronous stock hotkey daemon class"
        raise TypeError(message)
    daemon = construct_daemon(daemon_class, module)
    confine_service(uid=uid, gid=gid, groups=groups)
    await daemon.run()


class Arguments(argparse.Namespace):
    """Explicit service identity selected by root startup."""

    # argparse populates every required identity argument before returning.
    uid: int  # pyright: ignore[reportUninitializedInstanceVariable]
    gid: int  # pyright: ignore[reportUninitializedInstanceVariable]
    groups: str  # pyright: ignore[reportUninitializedInstanceVariable]


def main() -> None:
    """Run the stock asynchronous lifecycle using production's event loop API."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("uid", type=int)
    parser.add_argument("gid", type=int)
    parser.add_argument("groups")
    args = parser.parse_args(namespace=Arguments())
    groups = [int(value) for value in args.groups.split(",")]
    asyncio.run(run_service(uid=args.uid, gid=args.gid, groups=groups))


if __name__ == "__main__":
    main()
