"""Causal Windows-sampling and selected-Wine process controls, not guest proof."""

import json
import os
import select
import subprocess
import sys
import time
from pathlib import Path

import pytest

import batocera_gow.runtime.input.processes as input_processes
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.emulators.xenia import observer as xenia
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.media.models import MediaSelection
from batocera_gow.runtime.emulators.xenia import process as xenia_process
from batocera_gow.runtime.emulators.xenia.install import selected_canary_command
from batocera_gow.runtime.input.process_pins import OwnedProcess, process_stat
from batocera_gow.runtime.input.processes import command_line, process_receipt
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.runtime.diagnostics.emulators.global_patches import (
    patch_original_global,
)
from tests.integration.local.runtime.emulators.xenia.fixtures import FIXTURES

V44 = ImageSelection("44", "v3", "stock-labwc")


@pytest.mark.parametrize(
    "guest",
    ["/userdata/roms/xbox360/private.iso", "z:/userdata/roms/xbox360/private.iso"],
)
def test_pe_process_command_matches_only_selected_guest(guest: str) -> None:
    """Service helpers and a different backend never become the pinned guest."""
    pe = "/userdata/system/wine-bottles/xbox360/xenia-canary/xenia_canary.exe"
    assert selected_canary_command(
        [pe, guest], "/userdata/roms/xbox360/private.iso", selection=V44
    )
    assert not selected_canary_command(
        [pe, "z:/userdata/roms/xbox360/other.iso"],
        "/userdata/roms/xbox360/private.iso",
        selection=V44,
    )
    assert not selected_canary_command(
        ["reg.exe", guest], "/userdata/roms/xbox360/private.iso", selection=V44
    )


@pytest.mark.parametrize(
    ("release", "frontend"),
    [("43.1", "wine64"), ("44", "wine")],
)
def test_selected_wine_frontend_rejects_the_other_release(
    release: str, frontend: str
) -> None:
    """Only the inspected selected frontend may carry the exact Canary guest."""
    selection = (
        ImageSelection("43.1", "generic", "xwayland-openbox")
        if release == "43.1"
        else ImageSelection("44", "v3", "stock-labwc")
    )
    pe = "/userdata/system/wine-bottles/xbox360/xenia-canary/xenia_canary.exe"
    rom = "/userdata/roms/xbox360/private.iso"
    assert selected_canary_command(
        ["/usr/wine/wine-proton/bin/" + frontend, pe, "z:" + rom],
        rom,
        selection=selection,
    )
    other = "wine" if frontend == "wine64" else "wine64"
    assert not selected_canary_command(
        ["/usr/wine/wine-proton/bin/" + other, pe, "z:" + rom],
        rom,
        selection=selection,
    )
    assert not selected_canary_command(
        ["/usr/bin/wine", pe, "z:" + rom], rom, selection=selection
    )
    assert not selected_canary_command(
        ["/usr/wine/wine-proton/bin/" + frontend, pe, "z:" + rom, "--other"],
        rom,
        selection=selection,
    )


@pytest.mark.parametrize(
    "stage",
    ["frontend", "final", "wrong-prefix", "wrong-pe", "wrong-rom", "malformed-live"],
)
def test_discovery_waits_for_final_wine_actor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    """Matching frontend argv cannot trigger a final-emulator admission failure."""
    process = tmp_path / "1234"
    process.mkdir()
    loader = tmp_path / "final-loader"
    frontend = tmp_path / "wine-frontend"
    loader.touch()
    frontend.touch()
    (process / "exe").symlink_to(frontend if stage == "frontend" else loader)
    rom = "/userdata/roms/xbox360/private.iso"
    command = [str(xenia_process.CANARY), rom]
    if stage == "frontend":
        command.insert(0, "/usr/wine/wine-proton/bin/wine")
    if stage == "wrong-pe":
        command[0] = "/userdata/system/wine-bottles/xbox360/xenia/xenia.exe"
    if stage == "wrong-rom":
        command[-1] = "/userdata/roms/xbox360/other.iso"
    (process / "cmdline").write_bytes(os.fsencode("\0".join(command) + "\0"))
    environment = b"WINEPREFIX=/userdata/system/wine-bottles/xbox360\0WINEARCH=win64\0"
    if stage == "wrong-prefix":
        environment = b"WINEPREFIX=/userdata/system/wine-bottles/other\0"
    if stage == "malformed-live":
        environment = environment.rstrip(b"\0")
    (process / "environ").write_bytes(environment)

    def proc_path(value: str) -> Path:
        return tmp_path / value.removeprefix("/proc").lstrip("/")

    monkeypatch.setattr(xenia_process, "Path", proc_path)
    monkeypatch.setattr(input_processes, "Path", proc_path)
    monkeypatch.setattr(
        StockContract, "wine_preloader", property(lambda _self: str(loader))
    )
    probe = EmulatorProbe(tmp_path, case="xbox360-xenia-canary", image_selection=V44)
    probe.selection = MediaSelection(
        "xbox360", "xbox360/private.iso", (), "owned-selection"
    )
    if stage == "malformed-live":
        with pytest.raises(ValueError, match="Missing or oversized"):
            probe.processes.selected_process_candidate(process)
    else:
        assert probe.processes.selected_process_candidate(process) is (stage == "final")
    assert probe.emulator_identity is None
    if stage == "frontend":
        for _ in range(10):
            assert probe.processes.selected_process_candidate(process) is False
        rows = probe.result["xenia_candidate_observations"]
        assert isinstance(rows, list)
        assert len(rows) == 8
        assert all(
            row["selected_command"] is True
            and row["application_uid"] is True
            and row["owned_prefix"] is True
            and row["wine64_preloader"] is False
            for row in rows
        )
        probe.publication.retain_boundary("failure")
        retained = (tmp_path / "xenia-fresh-emulator-failure.json").read_text()
        assert (
            json.loads(retained)["observations"]["xenia_candidate_observations"] == rows
        )
        assert "private.iso" not in retained


@pytest.mark.parametrize("selected", [False, True])
def test_discovery_does_not_inspect_unselected_process_executable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, selected: bool
) -> None:
    """Unrelated same-account proc metadata is not selected-emulator authority."""
    process = tmp_path / "1234"
    process.mkdir()
    hidden = tmp_path / "unreadable-executable"
    hidden.mkdir()
    target = hidden / "other-helper"
    target.touch()
    (process / "exe").symlink_to(target)
    command = (
        [str(xenia_process.CANARY), "/userdata/roms/xbox360/private.iso"]
        if selected
        else ["unrelated-helper"]
    )
    (process / "cmdline").write_bytes(os.fsencode("\0".join(command) + "\0"))
    loader = tmp_path / "final-loader"
    loader.touch()
    monkeypatch.setattr(
        xenia_process,
        "Path",
        lambda value: tmp_path / value.removeprefix("/proc").lstrip("/"),
    )
    monkeypatch.setattr(
        StockContract, "wine_preloader", property(lambda _self: str(loader))
    )
    probe = EmulatorProbe(tmp_path, case="xbox360-xenia-canary", image_selection=V44)
    probe.selection = MediaSelection(
        "xbox360", "xbox360/private.iso", (), "owned-selection"
    )
    hidden.chmod(0)
    try:
        if selected:
            with pytest.raises(PermissionError):
                probe.processes.selected_process_candidate(process)
            rows = probe.result["xenia_candidate_observations"]
            assert isinstance(rows, list)
            assert rows[-1]["wine64_preloader"] == {
                "error": "PermissionError",
                "errno": 13,
            }
        else:
            assert probe.processes.selected_process_candidate(process) is False
        assert probe.emulator_identity is None
    finally:
        hidden.chmod(0o700)


def test_fresh_and_cold_boundaries_remain_exclusive_per_session(tmp_path: Path) -> None:
    """A second actual session cannot collide with or overwrite first evidence."""
    probe = EmulatorProbe(tmp_path, case="xbox360-xenia-canary")
    for phase in ("fresh", "cold"):
        probe.xenia_phase = phase
        timing = {
            "preparation_started": time.monotonic(),
            "preparation_deadline": time.monotonic() + 60,
        }
        probe.result["xenia_startup_timing"] = timing
        for name in (
            "before-chord",
            "chord-released",
            "launcher-exit",
            "failure",
            "cleanup-start",
            "cleanup-returned",
        ):
            probe.publication.retain_boundary(name)
            path = tmp_path / f"xenia-{phase}-emulator-{name}.json"
            value = path.read_bytes()
            assert json.loads(value)["boundary"] == name
            assert json.loads(value)["observations"]["xenia_startup_timing"] == timing
            with pytest.raises(FileExistsError):
                probe.publication.retain_boundary(name)
            assert path.read_bytes() == value
    assert len(list(tmp_path.glob("*.json"))) == 12


@pytest.mark.parametrize("fault", ["none", "different-actor", "refused"])
def test_acceptance_observes_production_identity_without_registering_a_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """A real pidfd must agree with independently observed ordinary service state."""
    probe = EmulatorProbe(tmp_path, case="xbox360-xenia-canary")
    probe.emulator_identity = ProcessIdentity(os.getpid(), process_stat(os.getpid())[1])
    probe.result["native_device_consumption"] = {}
    process = OwnedProcess(os.getpid())
    try:
        observed = {**process_receipt(process), "argv": command_line(process.pid)}
    finally:
        process.close()
    if fault == "different-actor":
        observed["start"] = 1
    states: list[dict[str, object]] = [
        {"emulator": None, "pin_refusal": None},
        {
            "emulator": observed,
            "pin_refusal": "ambiguous" if fault == "refused" else None,
        },
    ]
    observations = iter(states)

    def state(request: dict[str, object]) -> dict[str, object]:
        assert request == {"command": "stock-state"}
        return next(observations)

    patch_original_global(monkeypatch, "native_request", state)
    monkeypatch.setattr(probe, "permission", lambda: None)
    if fault == "none":
        probe.observation.observe_production_emulator()
        consumption = probe.result["native_device_consumption"]
        assert isinstance(consumption, dict)
        discovery = consumption["production_discovery"]
        assert isinstance(discovery, dict)
        assert discovery["status"] == "passed"
        assert discovery["diagnostic_registration"] is False
        assert discovery["emulator"] == observed
    else:
        with pytest.raises(ProbeError, match=r"Production.*(different|refused)"):
            probe.observation.observe_production_emulator()
        assert probe.result["native_device_consumption"] == {}


@pytest.mark.parametrize("legacy", [False, True])
def test_selected_wine_pid1_ancestry_is_not_inferred_for43(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    legacy: bool,
) -> None:
    """A selected PE and later start do not corroborate43 server ancestry."""
    selection = ImageSelection("43.1", "generic", "xwayland-openbox") if legacy else V44
    probe = EmulatorProbe(
        directory=tmp_path,
        case="xbox360-xenia-canary",
        image_selection=selection,
    )
    probe.selection = MediaSelection("xbox360", "xbox360/private.iso", (), "owned")
    launcher = subprocess.Popen(  # noqa: S603 - maintained finite actor fixture.
        [sys.executable, str(FIXTURES / "idle.py")]
    )
    process = tmp_path / "9876"
    process.mkdir()
    admitted: list[int] = []
    try:
        probe.launcher = launcher
        launcher_start = process_stat(launcher.pid)[1]
        probe.launcher_start = launcher_start
        monkeypatch.setattr(Path, "iterdir", lambda _path: iter([process]))
        monkeypatch.setattr(
            probe.processes, "selected_process_candidate", lambda _path: True
        )
        patch_original_global(
            monkeypatch,
            "process_stat",
            lambda _pid: (1, launcher_start + 1),
        )
        monkeypatch.setattr(
            xenia,
            "process_observations",
            lambda *_args, **_kwargs: [],
        )
        monkeypatch.setattr(
            probe.processes,
            "pin_emulator_descriptor",
            lambda _path, pid, _parent, _start: admitted.append(pid),
        )
        probe.processes.pin_emulator()
        assert admitted == ([] if legacy else [9876])
    finally:
        launcher.terminate()
        launcher.wait(timeout=2)


@pytest.mark.parametrize("phase", ["fresh", "cold"])
def test_original_selected_pin_precedes_identity_and_first_use_clock_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    """Use an actual child/pidfd/clock; selected Wine admission remains modeled."""
    probe = EmulatorProbe(tmp_path, case="xbox360-xenia-canary", image_selection=V44)
    probe.selection = MediaSelection("xbox360", "xbox360/private.iso", (), "owned")
    probe.xenia_phase = phase
    parent = OwnedProcess(os.getpid())
    child = subprocess.Popen(  # noqa: S603 - maintained finite actor fixture.
        [sys.executable, str(FIXTURES / "idle.py")]
    )
    effects: list[tuple[str, float]] = []

    def identity() -> None:
        assert probe.emulator_pinned_at is not None
        effects.append(("identity", time.monotonic()))
        time.sleep(0.01)

    def first_use() -> None:
        assert probe.emulator_pinned_at is not None
        effects.append(("first-use", time.monotonic()))
        time.sleep(0.01)

    try:
        monkeypatch.setattr(probe, "active_launcher", lambda: parent)
        monkeypatch.setattr(
            probe.processes,
            "selected_process_candidate",
            lambda path: path.name == str(child.pid),
        )
        monkeypatch.setattr(
            probe.launcher_runtime, "validate_emulator_command", lambda _path: None
        )
        monkeypatch.setattr(
            xenia_process,
            "selected_process",
            lambda pid, *_args, **_kwargs: pid == child.pid,
        )
        monkeypatch.setattr(xenia, "process_observations", lambda *_args, **_kwargs: [])
        monkeypatch.setattr(probe.processes, "record_backend_identity", identity)
        monkeypatch.setattr(probe.xenia_run, "xenia_first_use", first_use)
        before = time.monotonic()
        probe.processes.pin_emulator()
        after = time.monotonic()
        pinned_at = probe.emulator_pinned_at
        assert pinned_at is not None
        assert before <= pinned_at <= effects[0][1] < after
        pinned = ProcessIdentity(child.pid, process_stat(child.pid)[1])
        assert probe.emulator_identity == pinned
        assert probe.emulator_fd is not None
        assert select.select([probe.emulator_fd], [], [], 0)[0] == []
        assert [name for name, _when in effects] == ["identity"]
        probe.observation.first_use_at_owned_window(pinned, None)
        assert [name for name, _when in effects] == ["identity"]
        probe.observation.first_use_at_owned_window(pinned, child.pid)
        if phase == "fresh":
            assert effects[1][0] == "first-use"
            assert after <= effects[1][1]
        probe.processes.pin_emulator()
        assert probe.emulator_pinned_at == pinned_at
        assert len(effects) == (2 if phase == "fresh" else 1)
    finally:
        if probe.emulator_fd is not None:
            os.close(probe.emulator_fd)
        parent.close()
        child.terminate()
        child.wait(timeout=2)
