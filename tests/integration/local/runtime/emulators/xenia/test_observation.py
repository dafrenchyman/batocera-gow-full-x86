"""Validate causal Windows observations against local process and wire fixtures."""

import os
import select
import subprocess
import sys
from importlib.resources import files
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.emulators.xenia.observer import (
    gpu_libraries,
    observed_input,
    observer_environment,
)
from batocera_gow.runtime.emulators.xenia.process import selected_process
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.reports.xenia.windows_observation_fixtures import (
    encode,
    samples,
)

V44 = ImageSelection("44", "v3", "stock-labwc")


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
                files(
                    "tests.integration.local.runtime.diagnostics.emulators.probe_helpers"
                )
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
            str(
                files(
                    "tests.integration.local.runtime.diagnostics.emulators.probe_helpers"
                )
                / "mapped_files.py"
            ),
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
