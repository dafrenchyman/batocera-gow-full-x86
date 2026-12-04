"""Causal Windows-sampling and selected-Wine process controls, not guest proof."""

import json
import os
import select
import subprocess
import sys
import time
from pathlib import Path

import pytest

from batocera_gow.runtime import native_stock_lifecycle, xenia_process
from batocera_gow.runtime.diagnostics import emulator_probe, xenia
from batocera_gow.runtime.diagnostics.emulator_probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.transport_probe import ProbeError
from batocera_gow.runtime.diagnostics.xenia import (
    gpu_libraries,
    observed_input,
    observer_environment,
)
from batocera_gow.runtime.emulator_lifecycle import ProcessIdentity
from batocera_gow.runtime.input_transport import OwnedProcess, process_stat
from batocera_gow.runtime.mounted_media import MediaSelection
from batocera_gow.runtime.native_keyboard import process_receipt
from batocera_gow.runtime.native_stock_lifecycle import command_line
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from batocera_gow.runtime.xenia_install import selected_canary_command
from batocera_gow.runtime.xenia_process import selected_process

V44 = ImageSelection("44", "v3", "stock-labwc")


def samples() -> list[dict[str, object]]:
    """Return independently specified wire records for one real observed pad."""
    return [
        {
            "schema": 1,
            "event": "runtime",
            "mode": "observe",
            # Public SDL source commit, not a credential.
            "source_revision": (
                "e11183ea6caa3ae4895f4bc54cad2bbb0e365417"  # pragma: allowlist secret
            ),
            "sdl_version": {"major": 2, "minor": 32, "patch": 2},
            "backend_hints": {"SDL_DIRECTINPUT_ENABLED": None},
        },
        {"schema": 1, "event": "device", "recognized": True, "instance_id": 7},
        {
            "schema": 1,
            "event": "state",
            "instance_id": 7,
            "buttons": [0, 0],
            "axes": [0, 0],
            "raw_buttons": [0, 0],
            "raw_axes": [0, 0],
        },
        {
            "schema": 1,
            "event": "state",
            "instance_id": 7,
            "buttons": [1, 0],
            "axes": [-32768, 0],
            "raw_buttons": [0, 1],
            "raw_axes": [-32768, 0],
        },
        {
            "schema": 1,
            "event": "state",
            "instance_id": 7,
            "buttons": [0, 0],
            "axes": [0, 0],
            "raw_buttons": [0, 0],
            "raw_axes": [0, 0],
        },
        {
            "schema": 1,
            "event": "summary",
            "raw_button_transitions": 2,
            "mapped_button_transitions": 2,
            "raw_axis_transitions": 2,
            "mapped_axis_transitions": 2,
        },
    ]


def encode(rows: list[dict[str, object]]) -> bytes:
    """Encode only fixture data, not executable source."""
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def observer_fault_rows(fault: str) -> list[dict[str, object]]:
    """Damage one independent observation while retaining unrelated wire records."""
    rows = samples()
    if fault == "discovery-only":
        rows = rows[:2] + rows[-1:]
    elif fault == "missing-release":
        del rows[-2]
    elif fault == "virtual":
        rows[0]["mode"] = "self_test"
    elif fault == "old-hint":
        rows[0]["backend_hints"] = {"SDL_JOYSTICK_DIRECTINPUT": None}
    elif fault == "observer-error":
        rows.insert(-1, {"schema": 1, "event": "error", "message": "private error"})
    elif fault == "other-device":
        rows[3]["instance_id"] = 9
    elif fault == "raw-unchanged":
        rows[3]["raw_buttons"] = [0, 0]
        rows[3]["raw_axes"] = [0, 0]
    elif fault == "raw-button-unchanged":
        rows[3]["raw_buttons"] = [0, 0]
    elif fault == "raw-axis-unchanged":
        rows[3]["raw_axes"] = [0, 0]
    return rows


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "discovery-only",
        "missing-release",
        "virtual",
        "old-hint",
        "observer-error",
        "other-device",
        "nonzero",
        "raw-unchanged",
        "raw-button-unchanged",
        "raw-axis-unchanged",
    ],
)
def test_real_observer_requires_independent_ordered_samples(fault: str) -> None:
    """A recognized controller or counters cannot substitute for sampled input."""
    rows = observer_fault_rows(fault)
    if fault == "none":
        result = observed_input(encode(rows), 0)
        assert result["status"] == "passed"
        assert result["guest_response"] == "not-established-by-observer"
    else:
        with pytest.raises(ValueError, match="Windows observer") as error:
            observed_input(encode(rows), 3 if fault == "nonzero" else 0)
        assert "private error" not in str(error.value)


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
    monkeypatch.setattr(native_stock_lifecycle, "Path", proc_path)
    monkeypatch.setattr(
        StockContract, "wine_preloader", property(lambda _self: str(loader))
    )
    probe = EmulatorProbe(tmp_path, case="xbox360-xenia-canary", image_selection=V44)
    probe.selection = MediaSelection(
        "xbox360", "xbox360/private.iso", (), "owned-selection"
    )
    if stage == "malformed-live":
        with pytest.raises(ValueError, match="Missing or oversized"):
            probe.selected_process_candidate(process)
    else:
        assert probe.selected_process_candidate(process) is (stage == "final")
    assert probe.emulator_identity is None
    if stage == "frontend":
        for _ in range(10):
            assert probe.selected_process_candidate(process) is False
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
        probe.retain_boundary("failure")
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
                probe.selected_process_candidate(process)
            rows = probe.result["xenia_candidate_observations"]
            assert isinstance(rows, list)
            assert rows[-1]["wine64_preloader"] == {
                "error": "PermissionError",
                "errno": 13,
            }
        else:
            assert probe.selected_process_candidate(process) is False
        assert probe.emulator_identity is None
    finally:
        hidden.chmod(0o700)


def test_observer_reconnects_without_replacing_generated_policy() -> None:
    """A new child cannot reuse the original Wine process's private server FD."""
    generated = {
        "WINESERVERSOCKET": "3",
        "WINEPREFIX": "/userdata/system/wine-bottles/xbox360",
        "WINEARCH": "win64",
        "SDL_GAMECONTROLLERCONFIG": "actual-generated-mapping",
        "LD_LIBRARY_PATH": "/actual/stock/generated/library/path",
        "DISPLAY": ":17",
    }
    child = subprocess.Popen(  # noqa: S603 - Current interpreter and maintained helper, no shell.
        [
            sys.executable,
            str(
                Path(__file__).with_name("emulator_probe_helpers")
                / "descriptor_consumer.py"
            ),
        ],
        env=generated,
        stdout=subprocess.PIPE,
        stdin=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    try:
        assert child.stdout is not None
        assert select.select([child.stdout], [], [], 5)[0]
        assert child.stdout.readline(6) == b"ready\n"
        actual = observer_environment(child.pid)
        assert "WINESERVERSOCKET" not in actual
        assert actual == {
            key: value for key, value in generated.items() if key != "WINESERVERSOCKET"
        }
        assert not selected_process(
            child.pid,
            "/userdata/roms/xbox360/private.iso",
            selection=V44,
            uid=os.getuid() + 1,
        )
    finally:
        child.terminate()
        if child.stdin is not None:
            child.stdin.close()
        child.wait(timeout=5)
        if child.stdout is not None:
            child.stdout.close()


def test_first_use_question_is_not_controller_evidence() -> None:
    """Declining a browser question never becomes a real Windows SDL pass."""
    with pytest.raises(ValueError, match="unexpected record"):
        observed_input(
            encode(
                [
                    {
                        "schema": 1,
                        "event": "first_use",
                        "status": "passed",
                        "action": "decline-quickstart-browser",
                        "guest_input": False,
                    }
                ]
            ),
            0,
        )


@pytest.mark.parametrize(
    "fault", ["none", "stock-cuda", "missing-driver", "missing-dependency"]
)
def test_gpu_observation_binds_actual_mappings_to_injected_libraries(
    tmp_path: Path, fault: str
) -> None:
    """Real proc mappings distinguish injected CUDA/driver from stock lookalikes."""
    injected = tmp_path / "nvidia"
    injected.mkdir()
    paths = []
    for name in ("libcuda.so.1", "libGLX_nvidia.so.0", "libnvidia-glcore.so.570"):
        path = injected / name
        path.write_bytes(b"owned-mapping" * 4096)
        if fault == "missing-driver" and name == "libGLX_nvidia.so.0":
            continue
        if fault == "missing-dependency" and name.startswith("libnvidia-"):
            continue
        paths.append(path)
    if fault == "stock-cuda":
        stock = tmp_path / "stock" / "libcuda.so.1"
        stock.parent.mkdir()
        stock.write_bytes(b"wrong-driver" * 4096)
        paths.append(stock)
    child = subprocess.Popen(  # noqa: S603 - Current interpreter and maintained mapping helper, no shell.
        [
            sys.executable,
            str(Path(__file__).with_name("emulator_probe_helpers") / "mapped_files.py"),
            *map(str, paths),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    try:
        assert child.stdout is not None
        assert select.select([child.stdout], [], [], 5)[0]
        assert child.stdout.readline(6) == b"ready\n"
        if fault == "none":
            actual = gpu_libraries(child.pid, injected=injected)
            assert actual["status"] == "passed"
            assert actual["cuda"] == "libcuda.so.1"
            assert actual["vulkan_driver"] == "libGLX_nvidia.so.0"
            assert actual["injected_dependencies"] == ["libnvidia-glcore.so.570"]
        else:
            with pytest.raises(ValueError, match="did not map only injected"):
                gpu_libraries(child.pid, injected=injected)
    finally:
        assert child.stdin is not None
        child.stdin.close()
        child.wait(timeout=5)
        child.stdin = None
        if child.stdout is not None:
            child.stdout.close()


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
            probe.retain_boundary(name)
            path = tmp_path / f"xenia-{phase}-emulator-{name}.json"
            value = path.read_bytes()
            assert json.loads(value)["boundary"] == name
            assert json.loads(value)["observations"]["xenia_startup_timing"] == timing
            with pytest.raises(FileExistsError):
                probe.retain_boundary(name)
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

    monkeypatch.setattr(emulator_probe, "native_request", state)
    monkeypatch.setattr(probe, "permission", lambda: None)
    if fault == "none":
        probe.observe_production_emulator()
        consumption = probe.result["native_device_consumption"]
        assert isinstance(consumption, dict)
        discovery = consumption["production_discovery"]
        assert isinstance(discovery, dict)
        assert discovery["status"] == "passed"
        assert discovery["diagnostic_registration"] is False
        assert discovery["emulator"] == observed
    else:
        with pytest.raises(ProbeError, match=r"Production.*(different|refused)"):
            probe.observe_production_emulator()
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
    launcher = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    process = tmp_path / "9876"
    process.mkdir()
    admitted: list[int] = []
    try:
        probe.launcher = launcher
        launcher_start = process_stat(launcher.pid)[1]
        probe.launcher_start = launcher_start
        monkeypatch.setattr(Path, "iterdir", lambda _path: iter([process]))
        monkeypatch.setattr(probe, "selected_process_candidate", lambda _path: True)
        monkeypatch.setattr(
            emulator_probe,
            "process_stat",
            lambda _pid: (1, launcher_start + 1),
        )
        monkeypatch.setattr(
            xenia,
            "process_observations",
            lambda *_args, **_kwargs: [],
        )
        monkeypatch.setattr(
            probe,
            "_pin_emulator_descriptor",
            lambda _path, pid, _parent, _start: admitted.append(pid),
        )
        probe.pin_emulator()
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
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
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
            probe,
            "selected_process_candidate",
            lambda path: path.name == str(child.pid),
        )
        monkeypatch.setattr(probe, "validate_emulator_command", lambda _path: None)
        monkeypatch.setattr(
            xenia_process,
            "selected_process",
            lambda pid, *_args, **_kwargs: pid == child.pid,
        )
        monkeypatch.setattr(xenia, "process_observations", lambda *_args, **_kwargs: [])
        monkeypatch.setattr(probe, "record_backend_identity", identity)
        monkeypatch.setattr(probe, "xenia_first_use", first_use)
        before = time.monotonic()
        probe.pin_emulator()
        after = time.monotonic()
        pinned_at = probe.emulator_pinned_at
        assert pinned_at is not None
        assert before <= pinned_at <= effects[0][1] < after
        assert probe.emulator_identity == ProcessIdentity(
            child.pid, process_stat(child.pid)[1]
        )
        assert probe.emulator_fd is not None
        assert select.select([probe.emulator_fd], [], [], 0)[0] == []
        assert [name for name, _when in effects] == (
            ["identity", "first-use"] if phase == "fresh" else ["identity"]
        )
        probe.pin_emulator()
        assert probe.emulator_pinned_at == pinned_at
        assert len(effects) == (2 if phase == "fresh" else 1)
    finally:
        if probe.emulator_fd is not None:
            os.close(probe.emulator_fd)
        parent.close()
        child.terminate()
        child.wait(timeout=2)
