"""Consumption fixtures."""

import errno
import json
import os
import select
import subprocess
import sys
from collections.abc import (
    Iterator,
)
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.emulators import stock as diagnostic_stock
from batocera_gow.runtime.diagnostics.emulators.gamepad import (
    api as diagnostic_gamepad_api,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    preparation as receiver_preparation,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    object_record,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)

from .consumption_files import (
    ConsumptionFiles,
    consumption_mapping,
    write_consumption_files,
)
from .consumption_observers import (
    Classifier,
    DuckstationDeclaration,
    LibretroDeclaration,
    UdevObserver,
    local_input_view,
)
from .global_patches import patch_original_global
from .resources import HELPERS


def install_consumption_observers(
    monkeypatch: pytest.MonkeyPatch, files: ConsumptionFiles, fault: str
) -> None:
    """Install synthetic external metadata, leaving consumer decisions intact."""
    pad_device, final_device = os.makedev(13, 101), os.makedev(13, 102)
    view = local_input_view(
        {
            "/run/gow-full-x86-input-transport.json": files.status,
            "/userdata/system/configs/retroarch/retroarchcustom.cfg": files.retroarch,
            "/var/run/hotkeygen.context": files.hotkeys,
        },
        {str(files.pad): pad_device, str(files.final): final_device},
        files.status,
    )
    patch_original_global(monkeypatch=monkeypatch, name="Path", value=view)
    patch_original_global(
        monkeypatch=monkeypatch,
        name="LEGACY_CONTEXT",
        value=view("/var/run/hotkeygen.context"),
    )
    patch_original_global(monkeypatch=monkeypatch, name="PROFILE", value=files.profile)
    patch_original_global(
        monkeypatch=monkeypatch, name="DUCKSTATION_SETTINGS", value=files.duckstation
    )
    monkeypatch.setattr(receiver_preparation, "STATUS", view(files.status))
    udev = UdevObserver(
        Classifier(final_device, pad_device, keyboard=fault != "not-keyboard")
    )

    def observe_udev() -> diagnostic_gamepad_api.UdevAPI:
        return udev

    def observe_generator() -> diagnostic_stock.LibretroGeneratorAPI:
        return LibretroDeclaration()

    def observe_duckstation_generator() -> diagnostic_stock.DuckstationGeneratorAPI:
        return DuckstationDeclaration()

    patch_original_global(
        monkeypatch=monkeypatch, name="_stock_udev", value=observe_udev
    )
    patch_original_global(
        monkeypatch=monkeypatch,
        name="_stock_libretro_generator",
        value=observe_generator,
    )
    patch_original_global(
        monkeypatch=monkeypatch,
        name="_stock_duckstation_generator",
        value=observe_duckstation_generator,
    )


def consumption_probe(
    root: Path, child: subprocess.Popen[bytes], backend: str, fault: str
) -> diagnostic_probe.EmulatorProbe:
    """Supply the suite-owned pad and process identities to the real consumer."""
    cases = {
        "libretro": "nes-fceumm",
        "duckstation": "psx-duckstation",
        "xemu": "xbox-xemu",
    }
    probe = diagnostic_probe.EmulatorProbe(root, case=cases[backend])
    probe.pad_device = os.makedev(13, 101)
    probe.pad_index = 1 if fault == "wrong-player" and backend == "duckstation" else 0
    # pragma: allowlist nextline secret
    probe.guid = "0123456789abcdef0123456789abcdef"
    probe.definition = {
        "name": "Suite fixture",
        "buttons": [304, 305, 314, 315, 316],
        "axes": [0, 1],
        "hat": [16, 17],
        "expected_sdl_counts": [5, 2, 1],
        "bus": 3,
        "vendor": 1,
        "product": 2,
        "version": 1,
        "guide_code": 316,
        "start_code": 315,
    }
    probe.bios_files = {"Uni": ("fixture-bios.bin", "fixture-firmware-identity")}
    probe.result["prerequisites"] = {"bios": {"stock_configured_route": False}}
    probe.result["pad_discovery"] = {
        "sdl": {"latest": {"joysticks": 2 if fault == "multiple-joysticks" else 1}},
    }
    probe.emulator_identity = ProcessIdentity(child.pid, process_stat(child.pid)[1])
    probe.result["profile"] = {"stock_controller_config_consumed": False}
    return probe


@pytest.fixture
def consumption_scenario(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    metadata_children: list[subprocess.Popen[bytes]],
    backend: str,
    fault: str,
) -> Iterator[
    tuple[diagnostic_probe.EmulatorProbe, ConsumptionFiles, subprocess.Popen[bytes]]
]:
    """Own real child descriptors and files, with explicit synthetic metadata."""
    files = write_consumption_files(tmp_path, backend, fault)
    opened = [
        path
        for path in (files.pad, files.final)
        if fault != path.stem.split("-")[0] + "-unopened"
    ]
    # This descriptor-only child runs no application code and may be killed
    # immediately after stdin closes. Keep unrelated site/coverage hooks out.
    child = subprocess.Popen(  # noqa: S603  # Fixed local child, no native device.
        [
            sys.executable,
            "-I",
            "-S",
            str(HELPERS / "descriptor_consumer.py"),
            *(str(path) for path in opened),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={
            **os.environ,
            "SDL_GAMECONTROLLERCONFIG": consumption_mapping(backend, fault),
            "SDL_JOYSTICK_HIDAPI": "1" if fault == "wrong-environment" else "0",
            "XDG_CONFIG_HOME": "/userdata/system/configs",
            # pragma: allowlist nextline secret
            "PRIVATE_UNRELATED_SECRET": "private process environment detail",
        },
    )
    metadata_children.append(child)
    try:
        assert child.stdout is not None
        assert select.select([child.stdout], [], [], 3)[0]
        assert child.stdout.readline() == b"ready\n"
        files.status.write_text(
            json.dumps(
                {
                    "ready": True,
                    "worker_connected": True,
                    "app_uid": os.getuid(),
                    "approved_process_ids": [child.pid],
                    "sources": [
                        {
                            "name": "batocera hotkeys",
                            "role": "final",
                            "source_pid": child.pid,
                            "sysname": "input-final",
                            "node": str(files.final),
                        }
                    ]
                    + ([] if fault == "no-evmapy" else [{"name": "evmapy"}]),
                }
            ),
            encoding="utf-8",
        )
        files.status.chmod(0o600)
        install_consumption_observers(monkeypatch, files, fault)
        probe = consumption_probe(tmp_path, child, backend, fault)
        try:
            yield probe, files, child
        finally:
            descriptor = probe.final_fd
            failures: list[str] = []
            probe.cleanup.close_process_observers(failures)
            assert failures == []
            assert probe.final_fd is None
            assert descriptor is not None
            with pytest.raises(
                OSError, match=r"\[Errno 9\] Bad file descriptor"
            ) as closed:
                os.fstat(descriptor)
            assert closed.value.errno == errno.EBADF
    finally:
        if child.stdin is not None:
            child.stdin.close()


def assert_consumption_evidence(
    probe: diagnostic_probe.EmulatorProbe, child: subprocess.Popen[bytes], backend: str
) -> None:
    """Check independently expected mappings and live process ownership."""
    observed = object_record(probe.result["native_device_consumption"])
    assert observed["status"] == "passed"
    if backend == "libretro":
        assert observed["final_device"] == [13, 102]
        assert observed["generated_mapping"] == {
            "input_player1_b_btn": "0",
            "input_player1_a_btn": "1",
            "input_player1_start_btn": "7",
            "input_player1_select_btn": "6",
        }
        assert observed["final_source"] == {
            "pid": child.pid,
            "start": process_stat(child.pid)[1],
            "pinned_live": True,
        }
    else:
        assert observed["input_source"] == "SDL"
        assert observed["consumer_topology"] == {
            "discovered_joysticks": 1,
            "opened_joysticks": [[13, 101]],
            "configured_player_index": 0,
            "index_basis": "single-observed-suite-pad",
        }
        assert (
            object_record(observed["generated_mapping"])["Pad1.Start"] == "SDL-0/Start"
        )
        assert (
            object_record(object_record(probe.result["prerequisites"])["bios"])[
                "stock_configured_route"
            ]
            is True
        )
    assert observed["pad_device"] == [13, 101]
    assert observed["opened_devices"] in (
        [[13, 101], [13, 102]],
        [[13, 102], [13, 101]],
    )
    assert (
        object_record(probe.result["profile"])["stock_controller_config_consumed"]
        is True
    )
