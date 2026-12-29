"""Observe fixed stock private-bus identities and read-only service details."""

import asyncio
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from .admission import DiagnosticError

PAIR_SIZE = 2


def bus_connection_identity(
    env: Mapping[str, str], name: str
) -> tuple[int, int] | None:
    """Read the selected private bus owner's PID and UID, never a host bus.

    An unclaimed service returns None. Connection, authorization, protocol and
    timeout failures refuse startup rather than masquerade as delayed readiness.
    """
    address = env.get("DBUS_SYSTEM_BUS_ADDRESS")
    if not address:
        message = "Private bus address is missing"
        raise RuntimeError(message)
    executable = shutil.which("dbus-send", path=env.get("PATH"))
    if executable is None:
        message = "Private bus owner query requires dbus-send"
        raise RuntimeError(message)
    values: list[int] = []
    for method in ("GetConnectionUnixProcessID", "GetConnectionUnixUser"):
        result = subprocess.run(  # noqa: S603 - fixed bus API and validated private address, no shell.
            [
                executable,
                "--bus=" + address,
                "--print-reply",
                "--reply-timeout=1000",
                "--dest=org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus." + method,
                "string:" + name,
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if result.returncode:
            if "org.freedesktop.DBus.Error.NameHasNoOwner:" in result.stderr:
                return None
            message = "Private bus owner query failed: " + result.stderr.strip()
            raise RuntimeError(message)
        match = re.fullmatch(
            r"method return [^\n]*\n\s+uint32 ([0-9]+)\s*", result.stdout
        )
        if match is None:
            message = "Private bus owner query returned an invalid identity"
            raise RuntimeError(message)
        values.append(int(match[1]))
    return values[0], values[1]


@runtime_checkable
class BusReply(Protocol):
    """Selected dbus-fast reply fields, validated before reading body values."""

    body: list[object]
    message_type: object


@runtime_checkable
class BusConnection(Protocol):
    """Only the dbus-fast operations needed by the read-only details role."""

    async def connect(self) -> "BusConnection":
        """Connect only to the explicitly selected private bus."""
        ...

    async def call(self, message: object) -> BusReply:
        """Read one actual response to a fixed read-only request."""
        ...

    def disconnect(self) -> None:
        """Close the private observer connection on every handled exit."""
        ...


@runtime_checkable
class BusFactory(Protocol):
    """Construct one explicit private-system-bus client."""

    def __call__(self, *, bus_address: str) -> BusConnection:
        """Construct the installed private-bus client."""
        ...


@runtime_checkable
class MessageFactory(Protocol):
    """Construct a read-only D-Bus request with an explicit signature/body."""

    def __call__(  # noqa: PLR0913 - exact dbus-fast message fields, without an arbitrary command or dispatch interface.
        self,
        *,
        destination: str,
        path: str,
        interface: str,
        member: str,
        signature: str,
        body: list[object],
    ) -> object:
        """Build the actual fixed-signature read-only D-Bus message."""
        ...


@runtime_checkable
class BusVariant(Protocol):
    """Actual stock context values carry a dbus-fast Variant wrapper."""

    signature: str
    value: object


def _unpack(value: object) -> object:
    if isinstance(value, BusVariant):
        return _unpack(value.value)
    if isinstance(value, dict):
        return {str(key): _unpack(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_unpack(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    message = "Unsupported stock bus value"
    raise DiagnosticError(message)


async def read_stock_details(address: str) -> dict[str, object]:
    """Read the actual private bus owner and unchanged stock GetDetails response."""
    module = importlib.import_module("dbus_fast")
    factory: object = importlib.import_module("dbus_fast.aio").MessageBus
    message_factory: object = module.Message
    error_type: object = module.MessageType.ERROR
    if not isinstance(factory, BusFactory) or not isinstance(
        message_factory, MessageFactory
    ):
        message = "Stock private-bus API unavailable"
        raise DiagnosticError(message)
    connection = await factory(bus_address=address).connect()

    async def call(request: object) -> list[object]:
        reply = await connection.call(request)
        if reply.message_type == error_type:
            message = "Actual stock private-bus request failed"
            raise DiagnosticError(message)
        return reply.body

    try:
        owner_reply = await call(
            message_factory(
                destination="org.freedesktop.DBus",
                path="/org/freedesktop/DBus",
                interface="org.freedesktop.DBus",
                member="GetNameOwner",
                signature="s",
                body=["org.batocera.Hotkeygen"],
            )
        )
        if len(owner_reply) != 1 or not isinstance(owner_reply[0], str):
            message = "Actual stock service owner missing"
            raise DiagnosticError(message)
        owner = owner_reply[0]
        identity = bus_connection_identity(
            {"DBUS_SYSTEM_BUS_ADDRESS": address, "PATH": os.defpath}, owner
        )
        if identity is None:
            message = "Actual stock service owner lost its private bus connection"
            raise DiagnosticError(message)
        common = importlib.import_module("hotkeygen.dbus.common")
        path: object = common.DBUS_PATH
        interface: object = common.HOTKEYGEN_INTERFACE
        if not isinstance(path, str) or not isinstance(interface, str):
            message = "Actual stock bus constants missing"
            raise DiagnosticError(message)
        details = await call(
            message_factory(
                destination=owner,
                path=path,
                interface=interface,
                member="GetDetails",
                signature="",
                body=[],
            )
        )
        unpacked = _unpack(details)
        if (
            not isinstance(unpacked, list)
            or len(unpacked) != 1
            or not isinstance(unpacked[0], list)
            or len(unpacked[0]) != PAIR_SIZE
        ):
            message = "Actual stock GetDetails shape differs"
            raise DiagnosticError(message)
        return {
            "owner": owner,
            "pid": identity[0],
            "uid": identity[1],
            "context": unpacked[0][0],
            "mappings": unpacked[0][1],
        }
    finally:
        connection.disconnect()


def main() -> None:
    """Run only the fixed read-only stock-details role."""
    if sys.argv[1:] != ["details"]:
        message = "Only fixed keyboard internal roles are supported"
        raise DiagnosticError(message)
    value = asyncio.run(
        asyncio.wait_for(
            read_stock_details(os.environ["DBUS_SYSTEM_BUS_ADDRESS"]), timeout=2.5
        )
    )
    sys.stdout.write(json.dumps(value) + "\n")


if __name__ == "__main__":
    main()
