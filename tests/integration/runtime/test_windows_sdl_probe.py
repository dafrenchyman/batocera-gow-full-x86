"""Opt-in Wine sampling checks, not physical-controller forwarding tests."""

import json
import os
import re
import subprocess
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest

from batocera_gow.host.common import docker_command
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

pytestmark = pytest.mark.runtime

type ProbeRun = Callable[[list[str]], tuple[int, list[dict[str, object]]]]


def remove_owned_probe(docker: list[str], name: str) -> None:
    """Check exact-name absence, removing only this invocation's container."""
    __tracebackhide__ = True
    try:
        remaining = subprocess.run(  # noqa: S603  # Exact invocation-owned name only.
            [
                *docker,
                "container",
                "ls",
                "--all",
                "--filter",
                f"name=^{name}$",
                "--format={{.Names}}",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=120,
        )
        if remaining.returncode != 0:
            pytest.fail("Could not establish owned probe cleanup", pytrace=False)
        if not remaining.stdout.strip():
            return
        if remaining.stdout.strip() != name:
            pytest.fail("Unexpected owned-container lookup result", pytrace=False)
        removed = subprocess.run(  # noqa: S603  # Never remove other containers.
            [*docker, "rm", "--force", name],
            capture_output=True,
            check=False,
            timeout=120,
        )
        if removed.returncode != 0:
            pytest.fail("Could not remove owned probe container", pytrace=False)
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        pytest.fail("Owned probe cleanup failed", pytrace=False)


def read_probe_records(stdout: str) -> list[dict[str, object]]:
    """Reject malformed/incomplete diagnostic output without printing payloads."""
    __tracebackhide__ = True
    records: list[dict[str, object]] = []
    for line in stdout.splitlines():
        try:
            value: object = json.loads(line)
        except ValueError:
            pytest.fail("Probe stdout must contain complete JSON Lines", pytrace=False)
        if not isinstance(value, dict):
            pytest.fail("Probe record must be a JSON object", pytrace=False)
        record: dict[str, object] = {str(key): item for key, item in value.items()}
        if type(record.get("schema")) is not int or record["schema"] != 1:
            pytest.fail("Probe output must use schema 1", pytrace=False)
        if record.get("event") not in {
            "runtime",
            "device",
            "state",
            "summary",
            "self_test",
        }:
            pytest.fail("Unexpected probe output event", pytrace=False)
        records.append(record)
    if not records or records[0].get("event") != "runtime":
        pytest.fail("Probe output must begin with its runtime record", pytrace=False)
    return records


def selected_probe_stock(docker: list[str], image: str) -> StockContract:
    """Read the opted-in image's stock Wine layout without retaining a container."""
    __tracebackhide__ = True
    selection_name = f"gow-windows-sdl-selection-{uuid.uuid4().hex}"
    try:
        selected = subprocess.run(  # noqa: S603 - Read immutable image configuration only.
            [
                *docker,
                "run",
                "--rm",
                "--pull=never",
                "--name",
                selection_name,
                "--network=none",
                "--read-only",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--user=1000:1000",
                "--entrypoint=/bin/cat",
                image,
                "/opt/gow-full-x86/image-selection.json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=30,
        )
        if selected.returncode != 0:
            pytest.fail("Cannot read the selected image configuration", pytrace=False)
        value: object = json.loads(selected.stdout)
        if not isinstance(value, dict):
            pytest.fail("Invalid selected image configuration", pytrace=False)
        stock = StockContract(ImageSelection.from_record(value))
    except (OSError, subprocess.TimeoutExpired, UnicodeError, ValueError, TypeError):
        pytest.fail("Cannot establish the selected stock Wine layout", pytrace=False)
    finally:
        remove_owned_probe(docker, selection_name)
    return stock


@pytest.fixture
def windows_sdl_probe() -> ProbeRun:
    """Run the supplied executable with only disposable Wine state and no devices."""
    __tracebackhide__ = True
    image = os.environ.get("GOW_WINDOWS_SDL_IMAGE")
    executable = os.environ.get("GOW_WINDOWS_SDL_PROBE")
    if image is not None and re.fullmatch(r"sha256:[0-9a-f]{64}", image) is None:
        pytest.fail("GOW_WINDOWS_SDL_IMAGE must be an immutable sha256 Docker image ID")
    probe = Path(executable).resolve() if executable else None
    if executable is not None and (
        probe is None
        or not probe.is_file()
        or not os.access(probe, os.R_OK)
        or "," in str(probe)
        or "\n" in str(probe)
        or "\r" in str(probe)
    ):
        pytest.fail("GOW_WINDOWS_SDL_PROBE must name a readable built executable")
    if image is None or executable is None:
        pytest.skip("requires GOW_WINDOWS_SDL_IMAGE and GOW_WINDOWS_SDL_PROBE")
    assert probe is not None
    try:
        docker = docker_command(os.environ)
    except ValueError:
        pytest.fail("Invalid Docker command selection", pytrace=False)
    stock = selected_probe_stock(docker, image)

    def run(arguments: list[str]) -> tuple[int, list[dict[str, object]]]:
        """Capture JSON privately and remove only this invocation's container."""
        __tracebackhide__ = True
        name = f"gow-windows-sdl-{uuid.uuid4().hex}"
        command = [
            *docker,
            "run",
            "--rm",
            "--pull=never",
            "--name",
            name,
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=1000:1000",
            "--tmpfs",
            "/tmp:rw,exec,mode=1777",  # noqa: S108  # Container-private tmpfs.
            "--tmpfs",
            "/home/retro:rw,exec,uid=1000,gid=1000,mode=700",
            "--env=HOME=/home/retro",
            "--env=WINEPREFIX=/home/retro/prefix",
            "--env=WINEARCH=win64",
            "--env=LD_LIBRARY_PATH=/usr/lib:/lib32:/usr/wine/wine-proton/lib/wine",
            "--env=SDL_DIRECTINPUT_ENABLED=0",
            "--entrypoint=" + stock.wine,
            "--mount",
            f"type=bind,source={probe},target=/probe.exe,readonly",
            image,
            "/probe.exe",
            *arguments,
        ]
        try:
            result = subprocess.run(  # noqa: S603  # Explicit opt-in Docker argv, no shell.
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            pytest.fail(
                "Wine probe invocation failed or exceeded 120 seconds", pytrace=False
            )
        finally:
            remove_owned_probe(docker, name)
        records = read_probe_records(result.stdout)
        runtime = records[0]
        assert sum(record["event"] == "runtime" for record in records) == 1
        assert runtime["mode"] == (
            "self_test" if arguments == ["--self-test"] else "observe"
        )
        assert runtime["platform"] == "Windows"
        assert runtime["sdl_version"] == {"major": 2, "minor": 32, "patch": 2}
        assert isinstance(runtime["backend_hints"], dict)
        # Public SDL source commit, not a credential.
        assert runtime["source_revision"] == (
            "e11183ea6caa3ae4895f4bc54cad2bbb0e365417"  # pragma: allowlist secret
        )
        assert runtime["windows_message_pump"] == "PeekMessage-DispatchMessage"
        hints = runtime["backend_hints"]
        assert isinstance(hints, dict)
        assert hints["SDL_DIRECTINPUT_ENABLED"] == "0"
        assert "SDL_JOYSTICK_DIRECTINPUT" not in hints
        assert "SDL_JOYSTICK_THREAD" in hints
        return result.returncode, records

    return run


def test_virtual_pad_observes_raw_and_mapped_transitions(
    windows_sdl_probe: ProbeRun,
) -> None:
    """Require real SDL virtual sampling through press, axis movement and release."""
    status, records = windows_sdl_probe(["--self-test"])
    assert status == 0
    devices = [record for record in records if record["event"] == "device"]
    assert len(devices) == 1
    assert devices[0]["recognized"] is True
    assert isinstance(devices[0]["instance_id"], int)
    states = [record for record in records if record["event"] == "state"]
    assert len(states) == 3
    for state, button, axis in zip(states, (0, 1, 0), (0, 16384, 0), strict=True):
        assert state["instance_id"] == devices[0]["instance_id"]
        for field, expected, size in (
            ("buttons", button, 21),
            ("raw_buttons", button, 21),
            ("axes", axis, 6),
            ("raw_axes", axis, 6),
        ):
            values = state[field]
            assert isinstance(values, list)
            assert len(values) == size
            assert values == [expected, *([0] * (size - 1))]
        assert state["raw_hats"] == []
    summaries = [record for record in records if record["event"] == "summary"]
    assert len(summaries) == 1
    assert summaries[0]["devices_seen"] == 1
    assert summaries[0]["recognized_devices_seen"] == 1
    for field in (
        "raw_button_transitions",
        "mapped_button_transitions",
        "raw_axis_transitions",
        "mapped_axis_transitions",
    ):
        assert summaries[0][field] == 2
    assert records[-2]["event"] == "summary"
    assert records[-1]["event"] == "self_test"
    assert records[-1]["passed"] is True
    assert sum(record["event"] == "self_test" for record in records) == 1


def test_observer_without_devices_reports_no_recognized_controller(
    windows_sdl_probe: ProbeRun,
) -> None:
    """An empty isolated observer run must not claim controller success."""
    status, records = windows_sdl_probe(["--duration-ms", "50"])
    assert status == 2
    assert [record["event"] for record in records] == ["runtime", "summary"]
    assert records[0]["duration_ms"] == 50
    summary = records[-1]
    assert summary["devices_seen"] == 0
    assert summary["recognized_devices_seen"] == 0
    for field in (
        "raw_button_transitions",
        "mapped_button_transitions",
        "raw_axis_transitions",
        "mapped_axis_transitions",
    ):
        assert summary[field] == 0
