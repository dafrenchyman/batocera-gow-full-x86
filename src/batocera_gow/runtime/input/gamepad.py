"""Keep the fixed regression pad inside the existing root input-service owner.

Only fixed capabilities and validated controller edges cross this boundary. No
creator descriptor, raw device authority or arbitrary target event reaches the
application. Ordinary Wolf devices continue through unchanged stock processing.
"""

import importlib
import json
import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Protocol, runtime_checkable

from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.sources import Source, node_identity, sysname
from batocera_gow.runtime.resources import RUNTIME_ROOT

EV_ABS = 3
AXIS_MIN = -32768
AXIS_MAX = 32767


@runtime_checkable
class PadWriter(Protocol):
    """Actual evdev output writer, borrowed by edge validation."""

    def write(self, etype: int, code: int, value: int, /) -> None:
        """Emit one validated fixed-pad edge."""
        ...

    def syn(self) -> None:
        """Commit the current fixed-pad frame."""
        ...


@runtime_checkable
class KernelPad(PadWriter, Protocol):
    """Owned fixed device created only by the existing privileged service."""

    fd: int

    def close(self) -> None:
        """Close the sole privileged fixed-pad creator."""
        ...


@runtime_checkable
class Evdev(Protocol):
    """Stock evdev constructors needed for this one fixed definition."""

    def AbsInfo(  # noqa: N802, PLR0913, PLR0917 - exact stock constructor ABI.
        self,
        value: int,
        min: int,  # noqa: A002 - exact stock keyword ABI.
        max: int,  # noqa: A002 - exact stock keyword ABI.
        fuzz: int,
        flat: int,
        resolution: int,
    ) -> object:
        """Construct stock's absolute-axis capability record."""
        ...

    def UInput(  # noqa: N802, PLR0913 - exact stock constructor ABI.
        self,
        *,
        events: object,
        name: str,
        bustype: int,
        vendor: int,
        product: int,
        version: int,
        max_effects: int,
    ) -> KernelPad:
        """Create the one packaged suite pad using stock evdev."""
        ...


class PadEdges:
    """Validate fixed input ranges and retain actual holds for ordered withdrawal."""

    def __init__(
        self, *, writer: PadWriter, buttons: list[int], axes: list[int], hats: list[int]
    ) -> None:
        """Borrow one writer and the immutable shipped capability sets."""
        self.writer = writer
        self.buttons, self.axes, self.hats = set(buttons), set(axes), set(hats)
        self.held: dict[tuple[int, int], int] = {}

    def edge(self, *, kind: int, code: int, value: int) -> None:
        """Write exactly one admitted edge, refusing duplicate or foreign input."""
        valid = all(type(item) is int for item in (kind, code, value))
        if kind == 1:
            valid = valid and code in self.buttons and value in (0, 1)
        elif kind == EV_ABS:
            valid = valid and (
                (code in self.axes and AXIS_MIN <= value <= AXIS_MAX)
                or (code in self.hats and -1 <= value <= 1)
            )
        else:
            valid = False
        if not valid or self.held.get((kind, code), 0) == value:
            message = "Invalid fixed suite pad edge"
            raise ValueError(message)
        self.writer.write(kind, code, value)
        if value:
            self.held[kind, code] = value
        else:
            self.held.pop((kind, code), None)

    def neutral(self) -> None:
        """Release active buttons in reverse press order and clear active axes."""
        for release_kind in (1, 3):
            for kind, code in reversed(self.held):
                if kind == release_kind:
                    self.writer.write(kind, code, 0)
        self.writer.syn()
        self.held.clear()


def _integer(value: object) -> int:
    if type(value) is not int:
        message = "Invalid fixed suite definition integer"
        raise ValueError(message)
    return value


def _codes(value: object) -> list[int]:
    if not isinstance(value, list):
        message = "Invalid fixed suite definition codes"
        raise ValueError(message)  # noqa: TRY004 - malformed packaged definition JSON.
    return [_integer(item) for item in value]


class SessionGamepad:
    """Own fixed creation, publication, validated events and final neutral release."""

    def __init__(self, *, gid: int, root: Path) -> None:
        """Create the packaged suite definition, never a request-supplied device."""
        value: object = json.loads(
            (RUNTIME_ROOT / "suite-gamepad.json").read_text(encoding="utf-8")
        )
        if not isinstance(value, dict):
            message = "Missing fixed suite gamepad definition"
            raise ValueError(message)  # noqa: TRY004 - malformed packaged definition JSON.
        definition: dict[str, object] = {str(key): item for key, item in value.items()}
        backend: object = importlib.import_module("evdev")
        if not isinstance(backend, Evdev):
            message = "Missing stock evdev suite constructors"
            raise TypeError(message)
        buttons, axes, hats = (
            _codes(definition[key]) for key in ("buttons", "axes", "hat")
        )
        self.definition = definition
        self.pin = OwnedProcess(os.getpid())
        self.source: Source | None = None
        self.pad: KernelPad | None = None
        self.root = root
        try:
            self.pad = backend.UInput(
                events={
                    1: buttons,
                    3: [
                        (
                            code,
                            backend.AbsInfo(
                                value=0,
                                min=-32768,
                                max=32767,
                                fuzz=0,
                                flat=0,
                                resolution=0,
                            ),
                        )
                        for code in axes
                    ]
                    + [
                        (
                            code,
                            backend.AbsInfo(
                                value=0, min=-1, max=1, fuzz=0, flat=0, resolution=0
                            ),
                        )
                        for code in hats
                    ],
                },
                name=str(definition["name"]),
                bustype=_integer(definition["bus"]),
                vendor=_integer(definition["vendor"]),
                product=_integer(definition["product"]),
                version=_integer(definition["version"]),
                max_effects=0,
            )
            self.edges = PadEdges(
                writer=self.pad, buttons=buttons, axes=axes, hats=hats
            )
            self.source = Source(
                process=self.pin,
                creator=(self.pad.fd, os.dup(self.pad.fd)),
                name=sysname(self.pad.fd),
                gid=gid,
                publish_shortcuts=False,
                suite=True,
                session_owned=True,
            )
            self._publish(self.state())
        except BaseException:
            self.close()
            raise

    def _publish(self, value: Mapping[str, object]) -> None:
        temporary = self.root / "suite-pad.tmp"
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(dict(value), stream)
        temporary.chmod(0o644)
        temporary.replace(self.root / "suite-pad.json")

    def state(self) -> dict[str, object]:
        """Return independent root publication for exactly this live creator pair."""
        source, pad = self.source, self.pad
        if (
            source is None
            or source.node is None
            or source.creator is None
            or pad is None
            or not source.valid()
        ):
            message = "Session suite pad is no longer live"
            raise ProcessLookupError(message)
        return {
            "phase": "running",
            "source": source.summary(),
            "definition": self.definition,
            "creator": self.pin.pid,
            "creator_start": self.pin.start,
            "creator_fds": [pad.fd, source.creator],
            "node_identity": list(node_identity(source.node.path.stat())),
        }

    def close(self) -> None:
        """Neutralize then withdraw publication before closing the kernel creator."""
        try:
            if self.pad is not None:
                try:
                    self.edges.neutral()
                finally:
                    try:
                        if self.source is not None:
                            self.source.close()
                    finally:
                        self.pad.close()
                        self.pad = None
        finally:
            self._publish({"phase": "stopped"})
            self.pin.close()


class SessionPad:
    """Control the root-owned fixed suite pad without receiving creation authority."""

    def __init__(
        self, *, request: Callable[[Mapping[str, object]], dict[str, object]]
    ) -> None:
        """Borrow the authenticated request client and track transmitted states."""
        self.request = request
        self.values: dict[tuple[int, int], int] = {}

    def write(self, event_type: int, code: int, value: int) -> None:
        """Submit one fixed-definition event to the existing input owner."""
        identity = (event_type, code)
        if self.values.get(identity, 0) == value:
            return
        self.request(
            {
                "command": "suite-pad",
                "operation": "edge",
                "type": event_type,
                "code": code,
                "value": value,
            }
        )
        self.values[identity] = value

    def syn(self) -> None:
        """Commit the fixed source's ordered event frame."""
        self.request({"command": "suite-pad", "operation": "syn"})

    def close(self) -> None:
        """Withdraw only the suite source, never the final keyboard."""
        self.request({"command": "suite-pad", "operation": "close"})
