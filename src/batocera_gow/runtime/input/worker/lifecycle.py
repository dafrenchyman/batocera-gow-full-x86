"""One stock constructor, retained generation and release-before-close owner."""

import os
import socket
import stat
from collections.abc import Callable
from typing import cast

from batocera_gow.runtime.input.sources import device_identity, sysname

from . import prepared
from .descriptors import STDERR_FILENO, descriptors, identity
from .interfaces import Multiplexer, MultiplexerFactory, Target, TargetFactory
from .protocol import send


def _events(events: dict[int, list[int]]) -> dict[str, list[int]]:
    if set(events) != {1, 2} or any(
        type(code) is not int or code < 0 for codes in events.values() for code in codes
    ):
        message = "Unexpected stock shortcut output types"
        raise RuntimeError(message)
    return {str(kind): sorted(set(codes)) for kind, codes in events.items()}


class StockLifecycle:
    """Own construction, output validation, neutralization and stock cleanup.

    Dependencies are the actual imported modules in production. Behavioral tests
    provide modeled stock objects; they never create a kernel input device.
    """

    def __init__(
        self, *, channel: socket.socket, directory: int, evdev: object, stock: object
    ) -> None:
        """Borrow the channel and transfer stock-created resources to this owner."""
        self.channel: socket.socket = channel
        self.directory: int = directory
        self.evdev: object = evdev
        self.stock: object = stock
        self.mux: Multiplexer | None = None
        self.target: Target | None = None
        self.target_admitted: bool = False
        self.requested: dict[str, list[int]] | None = None
        self.attempts: int = 0
        self.socket_identity: tuple[int, int, int] | None = None
        self.initial_descriptors: set[int] = descriptors()

    def construct(self) -> None:
        """Temporarily adapt only UInput while calling a fresh stock constructor."""
        original: object = getattr(self.evdev, "UInput", None)
        factory: object = getattr(self.stock, "Multiplexer", None)
        if not isinstance(original, TargetFactory) or not isinstance(
            factory, MultiplexerFactory
        ):
            message = "Missing actual stock constructor interfaces"
            raise TypeError(message)
        path = prepared.CONFIGURATION / "evmapy.socket"
        if path.exists() or path.is_symlink():
            message = "Refusing preexisting stock shortcut control socket"
            raise RuntimeError(message)

        def create(*, events: dict[int, list[int]], name: str) -> Target:
            self.attempts += 1
            if self.attempts != 1 or name != "evmapy":
                message = "Unexpected repeated stock shortcut target request"
                raise RuntimeError(message)
            self.requested = _events(events)
            send(
                self.channel,
                {"phase": "creating", "events": self.requested, "name": name},
            )
            target = original(
                events=events,
                name=name,
                devnode=f"/proc/self/fd/{self.directory}/uinput",
                # Key/relative targets must not inherit evdev's implicit EV_FF.
                max_effects=0,
            )
            self.target = target
            return target

        vars(self.evdev)["UInput"] = create
        try:
            self.mux = factory()
        finally:
            vars(self.evdev)["UInput"] = original
            self._retain_socketidentity()

    def _retain_socketidentity(self) -> None:
        """Pin only a newly bound socket belonging to this generation."""
        path = prepared.CONFIGURATION / "evmapy.socket"
        for number in descriptors() - self.initial_descriptors:
            if not stat.S_ISSOCK(os.fstat(number).st_mode):
                continue
            with socket.socket(fileno=os.dup(number)) as retained:
                if (
                    retained.family != socket.AF_UNIX
                    or retained.type != socket.SOCK_DGRAM
                    or retained.getsockname() != str(path)
                ):
                    continue
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISSOCK(info.st_mode) and info.st_uid == os.geteuid():
                self.socket_identity = identity(info)
                break

    def _source_union(
        self, mux: Multiplexer
    ) -> tuple[list[dict[str, object]], dict[str, list[int]]]:
        """Read numeric output unions from the admitted stock sources."""
        codes: object = getattr(self.evdev, "ecodes", None)
        ecodes: object = getattr(codes, "ecodes", None)
        if not isinstance(ecodes, dict):
            message = "Missing stock event code table"
            raise TypeError(message)
        event_codes = cast("dict[str, object]", ecodes)
        union: dict[int, list[int]] = {1: [], 2: []}
        sources: list[dict[str, object]] = []
        for source in mux.devices:
            events: dict[int, list[int]] = {1: [], 2: []}
            keys = source.getTargetKeys()
            for label, kind in (("key", 1), ("rel", 2)):
                for key in keys[label]:
                    code = event_codes[key]
                    if type(code) is not int:
                        message = "Non-numeric stock target code"
                        raise TypeError(message)
                    events[kind].append(code)
                union[kind].extend(events[kind])
            sources.append({"path": source.device["path"], "events": _events(events)})
        return sources, _events(union)

    def receipt(self, grant: tuple[int, int, int]) -> dict[str, object]:
        """Refuse WARN-ready, changed unions and same-name foreign fallbacks."""
        mux = self.mux
        if (
            mux is None
            or self.attempts != 1
            or self.requested is None
            # The stock target has no public accessor.
            or mux._uinput is not self.target  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        ):
            message = "Incomplete stock shortcut construction"
            raise RuntimeError(message)
        sources, union = self._source_union(mux)
        if union != self.requested:
            message = "Admitted stock source union changed"
            raise RuntimeError(message)
        result: dict[str, object] = {
            "creator": None,
            "sysname": None,
            "node": None,
            "devt": None,
            "events": self.requested,
            "sources": sources,
        }
        configured = any(self.requested.values())
        target = self.target
        if target is None:
            if configured:
                message = "Stock warned without a required shortcut target"
                raise RuntimeError(message)
            result["output"] = "action-only" if sources else "inactive-no-output"
            return result
        creator = os.fstat(target.fd)
        if (
            not stat.S_ISCHR(creator.st_mode)
            or creator.st_rdev != os.makedev(10, 223)
            or identity(creator) != grant
            or creator.st_nlink != 0
        ):
            message = "Stock target did not retain the deleted private grant"
            raise RuntimeError(message)
        actual_sysname = sysname(target.fd)
        event, devt = device_identity(actual_sysname)
        device = target.device
        if device is None or device.path != "/dev/input/" + event:
            message = "Stock target discovery returned a foreign or missing device"
            raise RuntimeError(message)
        node = os.fstat(device.fd)
        path_node = os.stat(device.path, follow_symlinks=False)  # noqa: PTH116 - descriptor/path identity syscall is modeled independently in tests.
        if (
            not stat.S_ISCHR(node.st_mode)
            or node.st_rdev != devt
            or identity(node) != identity(path_node)
        ):
            message = "Stock target reader does not match its kernel event node"
            raise RuntimeError(message)
        caps = device.capabilities(verbose=False, absinfo=False)
        if (
            set(caps) - {0, 1, 2}
            or _events({kind: caps.get(kind, []) for kind in (1, 2)}) != self.requested
        ):
            message = "Stock target capabilities disagree with admitted mappings"
            raise RuntimeError(message)
        self.target_admitted = True
        result.update(
            creator=target.fd,
            sysname=actual_sysname,
            node=device.path,
            devt=devt,
            output="usable"
            if configured
            else ("action-only" if sources else "inactive-no-output"),
        )
        return result

    def close(  # noqa: C901, PLR0912, PLR0915 - ordered best-effort teardown must attempt every independently owned resource.
        self, *, drain: Callable[[Target], None] | None = None
    ) -> None:
        """Neutralize, await an authorized consumer barrier, then close all.

        A failed barrier is not completion. Cleanup still destroys every owned
        resource, then reports the failure instead of hanging or retrying input.
        """
        failures: list[Exception] = []
        mux = self.mux
        target = self.target
        self.mux = None
        self.target = None
        if mux is not None:
            # Stock exposes cancellation state only through these retained fields.
            mux._delayed.clear()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
            mux._mousePosition["x"] = 0  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
            mux._mousePosition["y"] = 0  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        if target is not None and self.target_admitted:
            try:
                if target.device is not None:
                    for code in target.device.active_keys():
                        target.write(1, code, 0)
                    target.syn()
                    if drain is not None:
                        drain(target)
            except Exception as error:  # noqa: BLE001 - a release failure must not skip descriptor cleanup.
                failures.append(error)
        if mux is not None:
            try:
                # Stock cleanup unlinks blindly. Pin the generation's socket first.
                path = prepared.CONFIGURATION / "evmapy.socket"
                if (
                    self.socket_identity is not None
                    and identity(path.lstat()) == self.socket_identity
                ):
                    mux._controller.cleanup()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
                else:
                    mux._controller._socket.close()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
            except Exception as error:  # noqa: BLE001 - stock cleanup errors must not skip sources or target.
                mux._controller._socket.close()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
                failures.append(error)
            for source in mux.devices:
                try:
                    source._device.close()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
                except Exception as error:  # noqa: BLE001 - continue closing other retained sources.
                    failures.append(error)
            mux._fds.clear()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        if target is not None:
            try:
                target.close()
            except Exception as error:  # noqa: BLE001 - still reclaim descriptors after third-party target close fails.
                failures.append(error)
        if self.socket_identity is not None:
            path = prepared.CONFIGURATION / "evmapy.socket"
            try:
                if identity(path.lstat()) == self.socket_identity:
                    path.unlink()
            except FileNotFoundError:
                pass
        self.socket_identity = None
        for number in descriptors() - self.initial_descriptors:
            if number > STDERR_FILENO:
                try:
                    os.close(number)
                except OSError as error:
                    failures.append(error)
        if failures:
            message = "Shortcut neutralization or cleanup failed"
            raise ExceptionGroup(message, failures)
