"""Xemu consumption fixtures."""

import json
import os
import select
import subprocess
from collections.abc import (
    Iterator,
)
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.emulators import stock as diagnostic_stock
from batocera_gow.runtime.emulators.media.models import (
    MediaSelection,
)

from .consumption_files import write_consumption_files
from .consumption_fixtures import consumption_probe, install_consumption_observers
from .consumption_observers import local_input_view
from .global_patches import patch_original_global
from .xemu_consumption_files import (
    XboxConsumptionFiles,
    XboxGeneratorDeclaration,
    write_xbox_settings,
    xbox_consumer_child,
)


def install_xbox_metadata(
    monkeypatch: pytest.MonkeyPatch, files: XboxConsumptionFiles, fault: str
) -> None:
    """Model external node kinds and generator metadata, never a native SDL run."""
    install_consumption_observers(monkeypatch, files.inputs, fault)
    view = local_input_view(
        {
            "/run/gow-full-x86-input-transport.json": files.inputs.status,
            "/var/run/hotkeygen.context": files.inputs.hotkeys,
            "/userdata/roms": files.disc.parent,
            "/usr/lib/libSDL3.so.0.4.2": files.library,
        },
        {
            str(files.inputs.pad): os.makedev(13, 101),
            str(files.inputs.final): os.makedev(13, 102),
        },
        files.inputs.status,
    )
    patch_original_global(monkeypatch=monkeypatch, name="Path", value=view)
    patch_original_global(
        monkeypatch=monkeypatch,
        name="LEGACY_CONTEXT",
        value=view("/var/run/hotkeygen.context"),
    )
    patch_original_global(
        monkeypatch=monkeypatch, name="XEMU_CONFIG", value=files.config
    )

    def generator() -> diagnostic_stock.XemuGeneratorAPI:
        return XboxGeneratorDeclaration()

    patch_original_global(
        monkeypatch=monkeypatch, name="_stock_xemu_generator", value=generator
    )


@pytest.fixture
def xbox_consumption_scenario(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    metadata_children: list[subprocess.Popen[bytes]],
    fault: str,
) -> Iterator[
    tuple[diagnostic_probe.EmulatorProbe, XboxConsumptionFiles, subprocess.Popen[bytes]]
]:
    """Use real procfs observations with explicitly synthetic input classification."""
    inputs = write_consumption_files(tmp_path, "xemu", fault)
    files = XboxConsumptionFiles(
        inputs,
        tmp_path / "xemu.toml",
        tmp_path / "private-disc.iso",
        tmp_path / "sdl-object",
    )
    files.library.write_bytes(b"owned mmap input, not a shared library\n" * 256)
    files.disc.write_bytes(b"private selected disc bytes")
    write_xbox_settings(files.config, files.disc, fault)
    inputs.hotkeys.write_text(
        json.dumps(
            {
                "name": "wrong-emulator" if fault == "wrong-context" else "xemu",
                "keys": {
                    "exit": ["KEY_Q"]
                    if fault == "wrong-exit"
                    else ["KEY_LEFTALT", "KEY_F4"]
                },
            }
        ),
        encoding="utf-8",
    )
    child = xbox_consumer_child(files, fault)
    metadata_children.append(child)
    probe = consumption_probe(tmp_path, child, "xemu", fault)
    probe.selection = MediaSelection(
        "xbox", files.disc.name, (), "selected-disc-identity"
    )
    probe.xemu_topology = {
        # pragma: allowlist nextline secret
        "guid": "0123456789abcdef0123456789abcdef",
        "discovered_gamepads": 1,
        "matching_guid_gamepads": 1,
        "suite_device_matched": True,
    }
    try:
        assert child.stdout is not None
        assert select.select([child.stdout], [], [], 3)[0]
        assert child.stdout.readline() == b"ready\n"
        inputs.status.write_text(
            json.dumps(
                {
                    "sources": [] if fault == "no-evmapy" else [{"name": "evmapy"}],
                }
            ),
            encoding="utf-8",
        )
        inputs.status.chmod(0o600)
        install_xbox_metadata(monkeypatch, files, fault)
        yield probe, files, child
    finally:
        failures: list[str] = []
        probe.cleanup.close_process_observers(failures)
        assert failures == []
        if child.stdin is not None:
            child.stdin.close()
