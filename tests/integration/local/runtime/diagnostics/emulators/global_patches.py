"""Preserve original diagnostic module-global fault boundaries after extraction."""

from collections.abc import Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager
from importlib import import_module
from typing import TYPE_CHECKING, Protocol, overload
from unittest.mock import DEFAULT, MagicMock, patch

if TYPE_CHECKING:
    import pytest


GLOBAL_TARGETS: dict[str, tuple[str, ...]] = {
    "Clock": (
        "batocera_gow.runtime.diagnostics.emulators.xenia.session.Clock",
        "batocera_gow.runtime.diagnostics.emulators.probe.Clock",
        "batocera_gow.runtime.diagnostics.emulators.lifecycle.clock.Clock",
    ),
    "CoreInfo": (
        "batocera_gow.runtime.diagnostics.emulators.metadata.identity.CoreInfo",
    ),
    "DUCKSTATION_SETTINGS": (
        "batocera_gow.runtime.diagnostics.emulators.backends.duckstation.DUCKSTATION_SETTINGS",
        "batocera_gow.runtime.diagnostics.emulators.source_logs.duckstation.DUCKSTATION_SETTINGS",
        "batocera_gow.runtime.diagnostics.emulators.launch.DUCKSTATION_SETTINGS",
        "batocera_gow.runtime.diagnostics.emulators.probe.DUCKSTATION_SETTINGS",
        "batocera_gow.runtime.diagnostics.emulators.configuration.DUCKSTATION_SETTINGS",
    ),
    "DuckstationGeneratorAPI": (
        "batocera_gow.runtime.diagnostics.emulators.stock.DuckstationGeneratorAPI",
    ),
    "EmulatorProbe": (
        "batocera_gow.runtime.diagnostics.emulators.entrypoint.EmulatorProbe",
        "batocera_gow.runtime.diagnostics.emulators.probe.EmulatorProbe",
    ),
    "ExitBudgets": (
        "batocera_gow.runtime.diagnostics.emulators.source_logs.duckstation.ExitBudgets",
        "batocera_gow.runtime.diagnostics.emulators.launch.ExitBudgets",
        "batocera_gow.runtime.diagnostics.emulators.xenia.session.ExitBudgets",
        "batocera_gow.runtime.diagnostics.emulators.probe.ExitBudgets",
    ),
    "HOTKEYGEN": (
        "batocera_gow.runtime.diagnostics.emulators.legacy.default_context.HOTKEYGEN",
        "batocera_gow.runtime.diagnostics.emulators.configuration.HOTKEYGEN",
    ),
    "LEGACY_CONTEXT": (
        "batocera_gow.runtime.diagnostics.emulators.input_route.LEGACY_CONTEXT",
        "batocera_gow.runtime.diagnostics.emulators.legacy.default_context.LEGACY_CONTEXT",
    ),
    "LibretroGeneratorAPI": (
        "batocera_gow.runtime.diagnostics.emulators.stock.LibretroGeneratorAPI",
    ),
    "PROFILE": (
        "batocera_gow.runtime.diagnostics.emulators.gamepad.assets.PROFILE",
        "batocera_gow.runtime.diagnostics.emulators.gamepad.session.PROFILE",
        "batocera_gow.runtime.diagnostics.emulators.launch.PROFILE",
        "batocera_gow.runtime.diagnostics.emulators.cleanup.PROFILE",
        "batocera_gow.runtime.diagnostics.emulators.configuration.PROFILE",
    ),
    "Path": (
        "batocera_gow.runtime.diagnostics.emulators.stock.Path",
        "batocera_gow.runtime.diagnostics.emulators.gamepad.assets.Path",
        "batocera_gow.runtime.diagnostics.emulators.process_metadata.Path",
        "batocera_gow.runtime.diagnostics.emulators.metadata.command.Path",
        "batocera_gow.runtime.diagnostics.emulators.xenia.first_use.Path",
        "batocera_gow.runtime.diagnostics.emulators.metadata.identity.Path",
        "batocera_gow.runtime.diagnostics.emulators.gamepad.sdl3.Path",
        "batocera_gow.runtime.diagnostics.emulators.backends.xemu_seed.Path",
        "batocera_gow.runtime.diagnostics.emulators.pixels.Path",
        "batocera_gow.runtime.diagnostics.emulators.gamepad.discovery.Path",
        "batocera_gow.runtime.diagnostics.emulators.legacy.reader.Path",
        "batocera_gow.runtime.diagnostics.emulators.entrypoint.Path",
        "batocera_gow.runtime.diagnostics.emulators.media.Path",
        "batocera_gow.runtime.diagnostics.emulators.gamepad.session.Path",
        "batocera_gow.runtime.diagnostics.emulators.backends.xemu.Path",
        "batocera_gow.runtime.diagnostics.emulators.backends.duckstation.Path",
        "batocera_gow.runtime.diagnostics.emulators.source_logs.duckstation.Path",
        "batocera_gow.runtime.diagnostics.emulators.xenia.input.Path",
        "batocera_gow.runtime.diagnostics.emulators.launch.Path",
        "batocera_gow.runtime.diagnostics.emulators.processes.Path",
        "batocera_gow.runtime.diagnostics.emulators.input_route.Path",
        "batocera_gow.runtime.diagnostics.emulators.legacy.default_context.Path",
        "batocera_gow.runtime.diagnostics.emulators.legacy.chords.Path",
        "batocera_gow.runtime.diagnostics.emulators.chords.Path",
        "batocera_gow.runtime.diagnostics.emulators.observation.Path",
        "batocera_gow.runtime.diagnostics.emulators.display.Path",
        "batocera_gow.runtime.diagnostics.emulators.capture.Path",
        "batocera_gow.runtime.diagnostics.emulators.xenia.session.Path",
        "batocera_gow.runtime.diagnostics.emulators.configuration.Path",
        "batocera_gow.runtime.diagnostics.emulators.probe.Path",
    ),
    "PrivateOutput": (
        "batocera_gow.runtime.diagnostics.emulators.metadata.command.PrivateOutput",
        "batocera_gow.runtime.diagnostics.emulators.xenia.first_use.PrivateOutput",
        "batocera_gow.runtime.diagnostics.emulators.xenia.input.PrivateOutput",
        "batocera_gow.runtime.diagnostics.emulators.launch.PrivateOutput",
    ),
    "UdevAPI": ("batocera_gow.runtime.diagnostics.emulators.gamepad.api.UdevAPI",),
    "UdevDevices": (
        "batocera_gow.runtime.diagnostics.emulators.gamepad.api.UdevDevices",
    ),
    "XEMU_CONFIG": (
        "batocera_gow.runtime.diagnostics.emulators.backends.xemu.XEMU_CONFIG",
        "batocera_gow.runtime.diagnostics.emulators.launch.XEMU_CONFIG",
        "batocera_gow.runtime.diagnostics.emulators.configuration.XEMU_CONFIG",
    ),
    "XemuGeneratorAPI": (
        "batocera_gow.runtime.diagnostics.emulators.stock.XemuGeneratorAPI",
    ),
    "_stock_duckstation_generator": (
        "batocera_gow.runtime.diagnostics.emulators.stock.stock_duckstation_generator",
        "batocera_gow.runtime.diagnostics.emulators.backends.duckstation.stock_duckstation_generator",
    ),
    "_stock_libretro_generator": (
        "batocera_gow.runtime.diagnostics.emulators.stock.stock_libretro_generator",
        "batocera_gow.runtime.diagnostics.emulators.input_route.stock_libretro_generator",
    ),
    "_stock_udev": (
        "batocera_gow.runtime.diagnostics.emulators.gamepad.api.stock_udev",
        "batocera_gow.runtime.diagnostics.emulators.backends.duckstation.stock_udev",
        "batocera_gow.runtime.diagnostics.emulators.input_route.stock_udev",
    ),
    "_stock_xemu_generator": (
        "batocera_gow.runtime.diagnostics.emulators.stock.stock_xemu_generator",
        "batocera_gow.runtime.diagnostics.emulators.backends.xemu.stock_xemu_generator",
    ),
    "backend_versions": (
        "batocera_gow.runtime.diagnostics.emulators.processes.backend_versions",
        "batocera_gow.runtime.diagnostics.emulators.metadata.identity.backend_versions",
    ),
    "capture_checkpoint": (
        "batocera_gow.runtime.diagnostics.emulators.capture.capture_checkpoint",
    ),
    "capture_native": (
        "batocera_gow.runtime.diagnostics.emulators.capture.capture_native",
    ),
    "collect_resolution_contract": (
        "batocera_gow.runtime.diagnostics.emulators.capture.collect_resolution_contract",
    ),
    "command_line": (
        "batocera_gow.runtime.diagnostics.emulators.processes.command_line",
        "batocera_gow.runtime.diagnostics.emulators.legacy.chords.command_line",
        "batocera_gow.runtime.diagnostics.emulators.observation.command_line",
    ),
    "duckstation_identity": (
        "batocera_gow.runtime.diagnostics.emulators.processes.duckstation_identity",
        "batocera_gow.runtime.diagnostics.emulators.metadata.identity.duckstation_identity",
    ),
    "execute_probe": (
        "batocera_gow.runtime.diagnostics.emulators.entrypoint.execute_probe",
    ),
    "input_permitted": (
        "batocera_gow.runtime.diagnostics.emulators.probe.input_permitted",
    ),
    "inspect_retroarch_timing": (
        "batocera_gow.runtime.diagnostics.emulators.display.inspect_retroarch_timing",
    ),
    "load_producer_mode": (
        "batocera_gow.runtime.diagnostics.emulators.display.load_producer_mode",
        "batocera_gow.runtime.diagnostics.emulators.capture.load_producer_mode",
    ),
    "native_request": (
        "batocera_gow.runtime.diagnostics.emulators.gamepad.session.native_request",
        "batocera_gow.runtime.diagnostics.emulators.input_route.native_request",
        "batocera_gow.runtime.diagnostics.emulators.chords.native_request",
        "batocera_gow.runtime.diagnostics.emulators.observation.native_request",
    ),
    "observe_legacy_daemon_reader": (
        "batocera_gow.runtime.diagnostics.emulators.legacy.default_context.observe_legacy_daemon_reader",
        "batocera_gow.runtime.diagnostics.emulators.legacy.reader.observe_legacy_daemon_reader",
    ),
    "process_stat": (
        "batocera_gow.runtime.diagnostics.emulators.legacy.reader.process_stat",
        "batocera_gow.runtime.diagnostics.emulators.source_logs.duckstation.process_stat",
        "batocera_gow.runtime.diagnostics.emulators.xenia.input.process_stat",
        "batocera_gow.runtime.diagnostics.emulators.launch.process_stat",
        "batocera_gow.runtime.diagnostics.emulators.processes.process_stat",
        "batocera_gow.runtime.diagnostics.emulators.input_route.process_stat",
        "batocera_gow.runtime.diagnostics.emulators.legacy.chords.process_stat",
        "batocera_gow.runtime.diagnostics.emulators.chords.process_stat",
        "batocera_gow.runtime.diagnostics.emulators.observation.process_stat",
        "batocera_gow.runtime.diagnostics.emulators.evidence.process_stat",
    ),
    "publish_json": (
        "batocera_gow.runtime.diagnostics.emulators.metadata.command.publish_json",
        "batocera_gow.runtime.diagnostics.emulators.xenia.first_use.publish_json",
        "batocera_gow.runtime.diagnostics.emulators.entrypoint.publish_json",
        "batocera_gow.runtime.diagnostics.emulators.source_logs.duckstation.publish_json",
        "batocera_gow.runtime.diagnostics.emulators.xenia.input.publish_json",
        "batocera_gow.runtime.diagnostics.emulators.launch.publish_json",
        "batocera_gow.runtime.diagnostics.emulators.processes.publish_json",
        "batocera_gow.runtime.diagnostics.emulators.capture.publish_json",
        "batocera_gow.runtime.diagnostics.emulators.evidence.publish_json",
        "batocera_gow.runtime.diagnostics.emulators.probe.publish_json",
    ),
    "read_ioctl_bits": (
        "batocera_gow.runtime.diagnostics.emulators.legacy.default_context.read_ioctl_bits",
        "batocera_gow.runtime.diagnostics.emulators.legacy.chords.read_ioctl_bits",
    ),
    "rendered_content": (
        "batocera_gow.runtime.diagnostics.emulators.observation.rendered_content",
        "batocera_gow.runtime.diagnostics.emulators.capture.rendered_content",
        "batocera_gow.runtime.diagnostics.emulators.pixels.rendered_content",
    ),
    "sdl3_gamepad": (
        "batocera_gow.runtime.diagnostics.emulators.backends.xemu.sdl3_gamepad",
        "batocera_gow.runtime.diagnostics.emulators.gamepad.sdl3.sdl3_gamepad",
    ),
    "select_stock_mrboom": (
        "batocera_gow.runtime.diagnostics.emulators.media.select_stock_mrboom",
        "batocera_gow.runtime.diagnostics.emulators.launch.select_stock_mrboom",
    ),
    "time": (
        "batocera_gow.runtime.diagnostics.emulators.metadata.command.time",
        "batocera_gow.runtime.diagnostics.emulators.xenia.first_use.time",
        "batocera_gow.runtime.diagnostics.emulators.lifecycle.clock.time",
        "batocera_gow.runtime.diagnostics.emulators.legacy.reader.time",
        "batocera_gow.runtime.diagnostics.emulators.source_logs.duckstation.time",
        "batocera_gow.runtime.diagnostics.emulators.xenia.input.time",
        "batocera_gow.runtime.diagnostics.emulators.launch.time",
        "batocera_gow.runtime.diagnostics.emulators.processes.time",
        "batocera_gow.runtime.diagnostics.emulators.legacy.default_context.time",
        "batocera_gow.runtime.diagnostics.emulators.legacy.chords.time",
        "batocera_gow.runtime.diagnostics.emulators.chords.time",
        "batocera_gow.runtime.diagnostics.emulators.observation.time",
        "batocera_gow.runtime.diagnostics.emulators.capture.time",
        "batocera_gow.runtime.diagnostics.emulators.evidence.time",
        "batocera_gow.runtime.diagnostics.emulators.xenia.session.time",
        "batocera_gow.runtime.diagnostics.emulators.probe.time",
    ),
    "transport_ready": (
        "batocera_gow.runtime.diagnostics.emulators.input_route.transport_ready",
    ),
    "validate_duckstation_logs": (
        "batocera_gow.runtime.diagnostics.emulators.source_logs.duckstation.validate_duckstation_logs",
        "batocera_gow.runtime.diagnostics.emulators.launch.validate_duckstation_logs",
    ),
    "xemu_identity": (
        "batocera_gow.runtime.diagnostics.emulators.probe.xemu_identity",
        "batocera_gow.runtime.diagnostics.emulators.metadata.identity.xemu_identity",
    ),
}


def patch_original_global(
    monkeypatch: "pytest.MonkeyPatch", name: str, value: object
) -> None:
    """Replace the one original global at every defining extracted borrower."""
    for target in GLOBAL_TARGETS[name]:
        monkeypatch.setattr(target, value)


class PatchOperation(Protocol):
    """Keep explicit replacements and generated mocks distinct at the fixture API."""

    @overload
    def __call__[Replacement](
        self, name: str, new: Replacement, /
    ) -> AbstractContextManager[Replacement]: ...

    @overload
    def __call__(
        self,
        name: str,
        /,
        *,
        return_value: object = DEFAULT,
        autospec: object | None = None,
    ) -> AbstractContextManager[MagicMock]: ...


@overload
def patched_original_global[Replacement](
    name: str, new: Replacement, /
) -> AbstractContextManager[Replacement]: ...


@overload
def patched_original_global(
    name: str,
    /,
    *,
    return_value: object = DEFAULT,
    autospec: object | None = None,
) -> AbstractContextManager[MagicMock]: ...


def patched_original_global(
    name: str,
    new: object = DEFAULT,
    /,
    *,
    return_value: object = DEFAULT,
    autospec: object | None = None,
) -> AbstractContextManager[object]:
    """Borrow all patches while sharing the original single replacement object."""
    targets = GLOBAL_TARGETS[name]

    @contextmanager
    def operation() -> Iterator[object]:
        with ExitStack() as patches:
            replacement: object
            if new is DEFAULT:
                replacement = patches.enter_context(
                    patch(targets[0], return_value=return_value, autospec=autospec)
                )
            else:
                replacement = patches.enter_context(patch(targets[0], new))
            for target in targets[1:]:
                patches.enter_context(patch(target, replacement))
            yield replacement

    return operation()


def set_original_global(name: str, value: object) -> None:
    """Set executable-fixture configuration at all original diagnostic borrowers."""
    for target in GLOBAL_TARGETS[name]:
        module_name, _, attribute = target.rpartition(".")
        setattr(import_module(module_name), attribute, value)
