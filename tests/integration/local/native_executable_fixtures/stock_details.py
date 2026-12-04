"""Own a synthetic GetDetails peer, never stock Hotkeygen or input devices.

The retained v44 common.py DBusDetails and interfaces.py GetDetails export declare
((sa{sv})a((ssss)(a{ts}a{ts}))). Only that protocol is modeled here. Host Python
cannot import stock's Python3.14 package, so the observer supplies its two public
routing constants, not replacement reader, identity, normalization or bus code.
"""

import asyncio
import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from dbus_fast import Message, MessageType, RequestNameReply, Variant
from dbus_fast.aio import MessageBus

from batocera_gow.runtime.native_diagnostics import DiagnosticError
from batocera_gow.runtime.native_keyboard import read_stock_details
from batocera_gow.runtime.stock_shortcut_service import output_admitted


class DetailsPeer:
    """Reply only to the fixed public read-only method with actual typed values."""

    def __init__(self, outcome: str) -> None:
        """Select one valid, malformed or explicitly failed protocol response."""
        self.outcome = outcome

    def reply(self, message: Message) -> Message | None:
        """Do not interpret or execute any context/action strings."""
        if (
            message.message_type != MessageType.METHOD_CALL
            or message.path != "/"
            or message.interface != "org.batocera.Hotkeygen"
            or message.member != "GetDetails"
        ):
            return None
        if self.outcome == "error":
            return Message.new_error(
                msg=message,
                error_name="org.batocera.Hotkeygen.Error.Fixture",
                error_text="Synthetic details refusal",
            )
        if self.outcome == "malformed":
            return Message.new_method_return(
                msg=message, signature="s", body=["not details"]
            )
        context = [
            "libretro",
            {
                "menu": Variant("v", Variant("ai", [29, 59])),
                "exit": Variant("i", 1),
                "metadata": Variant(
                    "a{sv}",
                    {
                        "enabled": Variant("b", value=True),
                        "wide": Variant("a{ts}", {18446744073709551615: "opaque"}),
                    },
                ),
            },
        ]
        mappings = [
            [
                ["/synthetic/event83", "Protocol peer", "fixture.json", "/synthetic"],
                [{18446744073709551615: "unused"}, {139: "menu", 174: "exit"}],
            ],
        ]
        return Message.new_method_return(
            msg=message,
            signature="((sa{sv})a((ssss)(a{ts}a{ts})))",
            body=[[context, mappings]],
        )


async def serve(address: str, outcome: str) -> None:
    """Signal readiness after name acquisition; EOF owns orderly disconnect."""
    bus = await MessageBus(bus_address=address).connect()
    loop = asyncio.get_running_loop()
    stopped = asyncio.Event()
    try:
        bus.add_message_handler(DetailsPeer(outcome).reply)
        result = await bus.request_name("org.batocera.Hotkeygen")
        if result != RequestNameReply.PRIMARY_OWNER:
            message = "Synthetic service did not acquire its private name"
            raise RuntimeError(message)
        loop.add_reader(sys.stdin.fileno(), stopped.set)
        sys.stdout.write(str(bus.unique_name) + "\n")
        sys.stdout.flush()
        await asyncio.wait_for(stopped.wait(), timeout=15)
    finally:
        loop.remove_reader(sys.stdin.fileno())
        bus.disconnect()
        # dbus-fast5.2 types the bus but omits this async method's return annotation.
        disconnected: Callable[[], Awaitable[None]] = bus.wait_for_disconnect
        await asyncio.wait_for(disconnected(), timeout=3)


def ready(child: subprocess.Popen[str]) -> str:
    """Wait for one bounded line, with EOF/process failure treated as refusal."""
    assert child.stdout is not None
    readable, _, _ = select.select([child.stdout], [], [], 5)
    if not readable:
        message = "Owned protocol child did not publish readiness"
        raise TimeoutError(message)
    line = child.stdout.readline().strip()
    if not line:
        message = "Owned protocol child exited before readiness"
        raise RuntimeError(message)
    return line


@contextmanager
def child_process(
    arguments: list[str], *, daemon: bool = False
) -> Iterator[subprocess.Popen[str]]:
    """Reap even partial setup, retaining stderr and closing every pipe."""
    with subprocess.Popen(  # noqa: S603 - fixed fixture/daemon argv, no shell or payload execution.
        args=arguments,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as child:
        try:
            yield child
        finally:
            assert child.stdin is not None
            child.stdin.close()
            child.stdin = None
            if daemon:
                child.terminate()
            try:
                stdout, stderr = child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                child.terminate()
                try:
                    stdout, stderr = child.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    stdout, stderr = child.communicate(timeout=5)
            assert not stdout, stdout
            assert not stderr, stderr
            assert child.returncode is not None
            assert not Path(f"/proc/{child.pid}").exists()


@dataclass(frozen=True)
class PrivatePeer:
    """Actual ordinary-user private address and independently observed child IDs."""

    address: str
    daemon: subprocess.Popen[str]
    service: subprocess.Popen[str] | None
    owner: str | None


@contextmanager
def private_peer(outcome: str) -> Iterator[PrivatePeer]:
    """Keep the socket short and private and remove only this owned directory."""
    if os.getuid() == 0:
        message = "Protocol fixture requires an ordinary user"
        raise RuntimeError(message)
    daemon = shutil.which("dbus-daemon")
    if daemon is None:
        message = "Protocol fixture requires dbus-daemon"
        raise FileNotFoundError(message)
    with tempfile.TemporaryDirectory(prefix="gow-bus-") as directory:
        socket = Path(directory) / "bus"
        address = "unix:path=" + str(socket)
        with child_process(
            [
                daemon,
                "--session",
                "--nofork",
                "--print-address=1",
                "--address=" + address,
            ],
            daemon=True,
        ) as bus:
            assert ready(bus).startswith(address + ",guid=")
            if outcome == "missing-owner":
                yield PrivatePeer(address=address, daemon=bus, service=None, owner=None)
            else:
                with child_process(
                    [sys.executable, __file__, "serve", address, outcome],
                ) as service:
                    owner = ready(service)
                    assert owner.startswith(":")
                    yield PrivatePeer(
                        address=address,
                        daemon=bus,
                        service=service,
                        owner=owner,
                    )
        assert not socket.exists()
    assert not Path(directory).exists()


def descriptors() -> dict[str, str]:
    """Snapshot real live FD targets, excluding the directory iterator itself."""
    result = {}
    for path in Path("/proc/self/fd").iterdir():
        try:
            result[path.name] = str(path.readlink())
        except FileNotFoundError:
            continue
    return result


class RoutingConstants(ModuleType):
    """Only the public stock routing fields needed by the host observer."""

    DBUS_PATH = "/"
    HOTKEYGEN_INTERFACE = "org.batocera.Hotkeygen"


@contextmanager
def routing_constants() -> Iterator[None]:
    """Model public stock constants and supply Nix's actual identity-tool path.

    The stock image has dbus-send on os.defpath. Nix's host does not; select the
    installed executable's directory without replacing any bus/identity call.
    """
    name = "hotkeygen.dbus.common"
    previous = sys.modules.get(name)
    tool = shutil.which("dbus-send")
    if tool is None:
        message = "Protocol fixture requires dbus-send"
        raise FileNotFoundError(message)
    previous_defpath = os.defpath
    os.defpath = str(Path(tool).parent) + os.pathsep + previous_defpath
    sys.modules[name] = RoutingConstants(name)
    try:
        yield
    finally:
        os.defpath = previous_defpath
        if previous is None:
            del sys.modules[name]
        else:
            sys.modules[name] = previous


async def observed_details(address: str) -> dict[str, object]:
    """Observe reader connection withdrawal and FD closure even after refusal.

    A distinct monitoring connection subscribes before the read. Daemon signals
    drive the cleanup barrier without sleeps, polling or a production test seam.
    """
    monitor = await MessageBus(bus_address=address).connect()
    active: set[str] = set()
    changed = asyncio.Event()

    def names(message: Message) -> None:
        if (
            message.message_type == MessageType.SIGNAL
            and message.interface == "org.freedesktop.DBus"
            and message.member == "NameOwnerChanged"
        ):
            name, _old, new = message.body
            if isinstance(name, str) and name.startswith(":"):
                if new:
                    active.add(name)
                else:
                    active.discard(name)
                changed.set()

    try:
        monitor.add_message_handler(names)
        reply = await monitor.call(
            Message(
                destination="org.freedesktop.DBus",
                path="/org/freedesktop/DBus",
                interface="org.freedesktop.DBus",
                member="AddMatch",
                signature="s",
                body=[
                    "type='signal',interface='org.freedesktop.DBus',member='NameOwnerChanged'"
                ],
            ),
        )
        assert reply.message_type == MessageType.METHOD_RETURN
        before = descriptors()
        try:
            with routing_constants():
                return await asyncio.wait_for(read_stock_details(address), timeout=3)
        finally:
            # GetNameOwner's response can arrive before its acquisition signal.
            # A same-daemon method reply fences all earlier emitted signals.
            barrier = await monitor.call(
                Message(
                    destination="org.freedesktop.DBus",
                    path="/org/freedesktop/DBus",
                    interface="org.freedesktop.DBus",
                    member="ListNames",
                ),
            )
            assert barrier.message_type == MessageType.METHOD_RETURN
            async with asyncio.timeout(3):
                while active:
                    changed.clear()
                    await changed.wait()
            assert descriptors() == before
    finally:
        monitor.disconnect()
        disconnected: Callable[[], Awaitable[None]] = monitor.wait_for_disconnect
        await asyncio.wait_for(disconnected(), timeout=3)


class ObservationError(RuntimeError):
    """Deliberate observer failure after actual allocation, not a service fault."""


def fail_observation() -> None:
    """Fail the observer while the actual owned service and bus are still live."""
    message = "Deliberate observation failure after successful details"
    raise ObservationError(message)


def smoke(outcome: str) -> dict[str, object]:
    """Retain real owner/refusal and independently observed terminal cleanup."""
    before = descriptors()
    result: dict[str, object] = {"outcome": outcome, "uid": os.getuid()}
    peer: PrivatePeer | None = None
    try:
        with private_peer("valid" if outcome == "cleanup-error" else outcome) as peer:
            result.update(
                address=peer.address,
                daemon_pid=peer.daemon.pid,
                service_pid=peer.service.pid if peer.service else None,
                service_owner=peer.owner,
            )
            try:
                details = asyncio.run(observed_details(peer.address))
            except DiagnosticError as error:
                if outcome not in {"malformed", "error", "missing-owner"}:
                    raise
                result["refusal"] = type(error).__name__
            else:
                assert outcome in {"valid", "cleanup-error"}
                assert peer.service is not None
                assert (details["owner"], details["pid"], details["uid"]) == (
                    peer.owner,
                    peer.service.pid,
                    os.getuid(),
                )
                result["details"] = details
                result["mapped_output_admitted"] = output_admitted(
                    details=details,
                    node="/synthetic/event83",
                    configured={"1": [139, 174], "2": []},
                )
            if outcome == "cleanup-error":
                fail_observation()
    except ObservationError:
        assert outcome == "cleanup-error"
        result["deliberate_observer_failure"] = True
    assert peer is not None
    socket = Path(peer.address.removeprefix("unix:path="))
    assert not socket.exists()
    assert not socket.parent.exists()
    assert not Path(f"/proc/{peer.daemon.pid}").exists()
    assert peer.service is None or not Path(f"/proc/{peer.service.pid}").exists()
    assert descriptors() == before
    result.update(
        daemon_exit=peer.daemon.returncode,
        service_exit=peer.service.returncode if peer.service else None,
        socket_absent=True,
        temporary_root_absent=True,
        children_reaped=True,
        descriptors_restored=True,
    )
    return result


def main() -> None:
    """Expose fixed service and ordinary protocol/cleanup smoke roles."""
    if len(sys.argv) == 3 and sys.argv[1] == "smoke":
        sys.stdout.write(json.dumps(smoke(sys.argv[2]), indent=2) + "\n")
    elif len(sys.argv) == 4 and sys.argv[1] == "serve":
        asyncio.run(serve(sys.argv[2], sys.argv[3]))
    else:
        message = "Expected serve ADDRESS OUTCOME or smoke OUTCOME"
        raise ValueError(message)


if __name__ == "__main__":
    main()
