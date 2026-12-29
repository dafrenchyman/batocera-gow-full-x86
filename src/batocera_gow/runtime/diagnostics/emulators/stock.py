"""Bounded stock api observations for owned emulator diagnostics."""

import importlib.util
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, runtime_checkable

from batocera_gow.runtime.diagnostics.emulators.records import record, records
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.diagnostics.input.receiver.probe import Probe


class HotkeysGenerator(Protocol):
    """Stock configgen's authoritative shortcut declaration."""

    def getHotkeysContext(self) -> dict[str, object]:  # noqa: N802  # Exact stock library API.
        """Return the stock shortcut context, never a project replacement."""
        ...


@runtime_checkable
class DuckstationGeneratorAPI(Protocol):
    """Stock firmware lookup and shortcut generator used by the Qt backend."""

    bios_lists: object

    def find_bios(self, lists: object) -> Mapping[str, str]:
        """Return stock-recognized firmware names without copying content."""
        ...

    def DuckstationGenerator(self) -> HotkeysGenerator:  # noqa: N802  # Exact stock library API.
        """Construct the unchanged stock shortcut generator."""
        ...


@runtime_checkable
class XemuGeneratorAPI(Protocol):
    """Stock xemu shortcut declaration."""

    def XemuGenerator(self) -> HotkeysGenerator:  # noqa: N802  # Exact stock library API.
        """Construct the unchanged stock generator."""
        ...


@runtime_checkable
class LibretroGeneratorAPI(Protocol):
    """Stock RetroArch shortcut declaration."""

    def LibretroGenerator(self) -> HotkeysGenerator:  # noqa: N802  # Exact stock library API.
        """Construct the unchanged stock generator."""
        ...


@runtime_checkable
class V44DuckstationFirmwareAPI(Protocol):
    """The inspected44 stock firmware discovery function."""

    def _find_bios(self) -> Mapping[str, str]:
        """Return stock-recognized firmware names without copying content."""
        ...


@runtime_checkable
class HotkeyContextAPI(Protocol):
    """Selected44 stock conversion from declared keys to the live numeric mapping."""

    def get_hotkeys_context(
        self, context: dict[str, object], *, include_common: bool
    ) -> dict[str, object]:
        """Use the daemon's unchanged conversion without adding common actions."""
        ...


def hotkeys(path: Path) -> dict[str, object]:
    """Read a stock context as typed JSON without preserving private text."""
    return record(json.loads(path.read_text(encoding="utf-8")))


def stock_sources(probe: Probe) -> list[dict[str, object]]:
    """Validate transport sources before reading producer identities."""
    return records(probe.status().get("sources", []))


def _exit_binding(context: dict[str, object]) -> object:
    """Read the stock exit action only after validating its keys object."""
    return record(context["keys"]).get("exit")


def validate_exit_context(
    observed: dict[str, object],
    expected: dict[str, object],
    backend: str,
    *,
    numeric: bool = False,
) -> None:
    """Keep all backends on the unchanged stock generator's exit action."""
    declared = expected
    if numeric:
        stock = importlib.import_module("hotkeygen.utils")
        if not isinstance(stock, HotkeyContextAPI):
            message = "Stock live context conversion unavailable"
            raise ProbeError(message)
        expected = stock.get_hotkeys_context(expected, include_common=False)
    require(
        observed["name"] == expected["name"]
        and _exit_binding(observed) == _exit_binding(expected),
        "Unchanged stock generator exit context missing",
    )
    if backend in ("duckstation", "xemu", "xenia-canary"):
        require(
            _exit_binding(declared) == ["KEY_LEFTALT", "KEY_F4"],
            "Unchanged stock standalone exit binding missing",
        )
    if backend == "xemu":
        require(observed["name"] == "xemu", "Unchanged stock xemu exit context missing")


def stock_duckstation_generator() -> DuckstationGeneratorAPI:
    """Load stock PS1 firmware and shortcut declarations without replacing them."""
    module = importlib.import_module(
        "configgen.generators.duckstation.duckstationGenerator"
    )
    if not isinstance(module, DuckstationGeneratorAPI):
        message = "Stock DuckStation generator contract unavailable"
        raise ProbeError(message)
    return module


def stock_xemu_generator() -> XemuGeneratorAPI:
    """Load the stock Xbox shortcut declaration."""
    module = importlib.import_module("configgen.generators.xemu.xemuGenerator")
    if not isinstance(module, XemuGeneratorAPI):
        message = "Stock xemu generator contract unavailable"
        raise ProbeError(message)
    return module


def stock_libretro_generator() -> LibretroGeneratorAPI:
    """Load the stock RetroArch shortcut declaration."""
    module = importlib.import_module("configgen.generators.libretro.libretroGenerator")
    if not isinstance(module, LibretroGeneratorAPI):
        message = "Stock libretro generator contract unavailable"
        raise ProbeError(message)
    return module
