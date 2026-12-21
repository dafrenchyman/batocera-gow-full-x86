"""Retain original resolution acquisition failures before any display effects."""

import base64
import copy
import json
import os
import stat
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TextIO

import pytest

from batocera_gow.host.runtime_inputs import stage_project_inputs
from batocera_gow.runtime import resolution_contract
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.resolution_contract import (
    collect_resolution_contract,
    validate_resolution_contract,
    validate_resolution_operation,
)
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.session_process import launch_process

from .resolution_fixtures import collect_fixture_resolution


def test_installed_resolution_preparation_imports_without_host_context(
    tmp_path: Path, pytestconfig: pytest.Config
) -> None:
    """Only the staged launcher directory can supply the package to this child."""
    installed = tmp_path / "installed"
    stage_project_inputs(
        root=pytestconfig.rootpath,
        destination=installed,
        selection=profile_selection("batocera-v44-v3"),
    )
    unused_cwd = tmp_path / "unrelated"
    unused_cwd.mkdir()
    result = subprocess.run(  # noqa: S603 - fixed interpreter and staged project launcher.
        [sys.executable, "-S", str(installed / "resolution_prepare.py"), "--help"],
        cwd=unused_cwd,
        env={},
        check=False,
        capture_output=True,
        text=True,
        timeout=3,
    )
    assert result.returncode == 0, result.stderr
    assert "{prepare} target" in result.stdout
    assert result.stderr == ""


def fixture_producer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Supply an isolated native producer mode without requiring root ownership."""
    mode_file = tmp_path / "mode.json"
    mode_file.write_text('{"width":1280,"height":720,"refresh":60}', encoding="utf-8")
    monkeypatch.setenv("GOW_SESSION_MODE_FILE", str(mode_file))
    monkeypatch.setattr(
        resolution_contract,
        "load_producer_mode",
        lambda _: ProducerMode(width=1280, height=720, refresh=60),
    )


def test_fast_unreaped_resolution_command_keeps_real_identity_exit_and_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A completed owned query is not mistaken for a missing live display actor."""
    fixture_producer(tmp_path, monkeypatch)

    def exited(  # noqa: PLR0913 - retain the actual ProcessFactory descriptor/ownership protocol.
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
        stdin: int | None = None,
    ) -> subprocess.Popen[bytes]:
        assert tuple(command) == ("/usr/bin/wlr-randr", "--json")
        child = launch_process(
            command=[
                sys.executable,
                str(Path(__file__).with_name("system_probe_fixture.py")),
                "23",
            ],
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
            stdin=stdin,
        )
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        return child

    monkeypatch.setattr(resolution_contract, "launch_process", exited)
    with pytest.raises(ValueError, match="Independent real backend query failed"):
        collect_resolution_contract(
            selection=profile_selection("batocera-v44-v3"),
            directory=tmp_path,
            deadline=time.monotonic() + 2,
        )
    report = json.loads((tmp_path / "resolution-contract.json").read_bytes())
    (observed,) = report["command_observations"]
    assert observed["status"] == "completed"
    assert observed["returncode"] == 23
    assert observed["parent"] == os.getpid()
    assert isinstance(observed["start"], int)
    assert observed["start"] > 0
    stdout, stderr = observed["stdout"], observed["stderr"]
    assert isinstance(stdout, dict)
    assert isinstance(stderr, dict)
    assert base64.b64decode(stdout["bytes_base64"]) == b"child stdout\x00\xff\n"
    assert (
        base64.b64decode(stderr["bytes_base64"]) == b"original child stderr\x00\xfe\n"
    )
    assert stdout["eof"] is True
    assert stderr["eof"] is True


def test_missing_immutable_producer_publishes_original_acquisition_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A reached collector cannot lose the cause before its first backend query."""
    missing = tmp_path / "absent-mode.json"
    monkeypatch.setenv("GOW_SESSION_MODE_FILE", str(missing))
    with pytest.raises(FileNotFoundError):
        collect_resolution_contract(
            selection=profile_selection("batocera-v44-v3"),
            directory=tmp_path,
            deadline=time.monotonic() + 5,
        )
    path = tmp_path / "resolution-contract.json"
    observed = json.loads(path.read_bytes())
    assert observed["status"] == "failed"
    assert observed["active_operation"] == "producer-acquisition"
    assert observed["original_failure"]["class"] == "FileNotFoundError"
    assert observed["command_observations"] == []
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_expired_original_deadline_still_publishes_its_unreached_boundary(
    tmp_path: Path,
) -> None:
    """No fresh timeout or backend command follows an expired owner deadline."""
    with pytest.raises(TimeoutError, match="Original resolution"):
        collect_resolution_contract(
            selection=profile_selection("batocera-v44-v3"),
            directory=tmp_path,
            deadline=0,
        )
    observed = json.loads((tmp_path / "resolution-contract.json").read_bytes())
    assert observed["original_failure"]["class"] == "TimeoutError"
    assert observed["command_observations"] == []


def test_publication_collision_preserves_original_producer_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A secondary evidence error neither replaces the cause nor old evidence."""
    path = tmp_path / "resolution-contract.json"
    path.write_bytes(b"prior owned evidence\n")
    monkeypatch.setenv("GOW_SESSION_MODE_FILE", str(tmp_path / "missing"))
    with pytest.raises(FileNotFoundError) as caught:
        collect_resolution_contract(
            selection=profile_selection("batocera-v44-v3"),
            directory=tmp_path,
            deadline=time.monotonic() + 5,
        )
    assert any("publication" in note for note in caught.value.__notes__)
    assert path.read_bytes() == b"prior owned evidence\n"


def output_state() -> list[dict[str, object]]:
    """Supply explicit backend data, not positive native display evidence."""
    return [
        {
            "name": "WL-1",
            "enabled": True,
            "modes": [{"width": 1280, "height": 720, "refresh": 0, "current": True}],
        }
    ]


def command_record(argv: list[str], text: str, status: int = 0) -> dict[str, object]:
    """Represent complete original protocol operands for strict consumer controls."""
    return {
        "argv": argv,
        "status": "completed",
        "returncode": status,
        **{
            channel: {
                "bytes_base64": base64.b64encode(payload).decode(),
                "eof": True,
                "overflow": False,
                "read_failed": False,
                "truncated": False,
                "omitted_bytes": 0,
            }
            for channel, payload in (("stdout", text.encode()), ("stderr", b""))
        },
    }


def test_legacy_collector_publishes_stock_and_modeline_evidence() -> None:
    """Exercise the owned child and retained report with a modeled X11 server."""
    selection = profile_selection("batocera-v43.1-generic")
    producer = ProducerMode(width=1280, height=720, refresh=120)
    _, encoded = collect_fixture_resolution(
        selection=selection,
        mode=producer,
        context={
            "display_backend": selection.display_backend,
            "case_id": "timing-test-frontend",
            "app_uid": 1000,
            "frontend_pid": 22,
            "source": {"role": "final"},
        },
    )
    observed = json.loads(base64.b64decode(encoded))
    assert observed["producer"]["refresh"] == 120
    assert observed["x11"]["nominal_refresh"] == "59.86"
    validate_resolution_contract(
        observed=observed, producer=producer, selection=selection
    )
    observed["x11"]["commands"].pop()
    with pytest.raises(ValueError, match="modeline and stock queries"):
        validate_resolution_contract(
            observed=observed, producer=producer, selection=selection
        )


@pytest.mark.parametrize(
    ("clock", "totals", "stock_rate", "producer_rate", "error"),
    [
        ("74.500", (1664, 748), "59.86", 60, ""),
        ("74.500", (1664, 748), "59.86", 120, ""),
        ("76.480", (1600, 800), "59.75", 60, ""),
        ("77.120", (1600, 800), "60.25", 60, ""),
        ("76.464", (1600, 800), "59.74", 60, "outside"),
        ("77.136", (1600, 800), "60.26", 60, "outside"),
        ("74.500", (1664, 748), "60.00", 60, "differs from the active modeline"),
        ("74.500", (1664, 748), "59.86\n59.86", 60, "differs from the active modeline"),
        ("missing", (1664, 748), "59.86", 60, "missing or ambiguous"),
        ("multiple", (1664, 748), "59.86", 60, "missing or ambiguous"),
        ("geometry", (1664, 748), "59.86", 60, "geometry or scan flags differ"),
    ],
)
def test_legacy_admission_uses_original_active_modeline(
    clock: str, totals: tuple[int, int], stock_rate: str, producer_rate: int, error: str
) -> None:
    """The fixed X11 mode and Wolf producer each supply distinct evidence."""
    producer = ProducerMode(width=1280, height=720, refresh=producer_rate)
    selection = profile_selection("batocera-v43.1-generic")
    token = f"1280x720.{stock_rate}"
    htotal, vtotal = totals
    pixel_clock = clock if clock[0].isdigit() else "74.500"
    modeline = (
        f"  1280x720 (0x39) {pixel_clock}MHz -HSync +VSync *current\n"
        f"        h: width  1280 start 1344 end 1472 total {htotal} skew 0\n"
        f"        v: height  720 start  723 end  728 total {vtotal} clock 59.86Hz\n"
    )
    if clock == "missing":
        modeline = modeline.replace("*current", "+preferred")
    elif clock == "multiple":
        modeline += modeline
    elif clock == "geometry":
        modeline = modeline.replace("width  1280", "width  1366")
    commands = [
        command_record(["/usr/bin/batocera-resolution", "currentMode"], token),
        command_record(
            ["/usr/bin/batocera-resolution", "currentResolution"], "1280x720"
        ),
        command_record(["/usr/bin/batocera-resolution", "refreshRate"], stock_rate),
        command_record(
            ["/usr/bin/xrandr", "--screen", "0", "--current", "--verbose"], modeline
        ),
    ]
    observed: dict[str, object] = {
        "schema": 1,
        "status": "passed",
        "protocol": "authenticated-x11",
        "selection": selection.record(),
        "producer": {"width": 1280, "height": 720, "refresh": producer_rate},
        "x11": {
            "authenticated": True,
            "screen": 0,
            "root": 897,
            "before": [1280, 720],
            "after": [1280, 720],
            "current_token": token,
            "stock_resolution": "1280x720",
            "nominal_refresh": stock_rate,
            "commands": commands,
        },
    }
    if error:
        with pytest.raises(ValueError, match=error):
            validate_resolution_contract(
                observed=observed, producer=producer, selection=selection
            )
        return
    validate_resolution_contract(
        observed=observed, producer=producer, selection=selection
    )
    mismatch = ProducerMode(
        width=1280, height=720, refresh=120 if producer_rate == 60 else 60
    )
    with pytest.raises(ValueError, match="origin/completion"):
        validate_resolution_contract(
            observed=observed, producer=mismatch, selection=selection
        )


def query_operation() -> dict[str, object]:
    """Build a typed retained protocol fixture with independently literal answers."""
    state = output_state()
    adapted = copy.deepcopy(state)
    adapted[0]["modes"] = [
        {"width": 1280, "height": 720, "refresh": 60, "current": True}
    ]
    answers = {
        "currentMode": "1280x720.60000",
        "currentResolution": "1280x720",
        "refreshRate": "60.000000",
        "listModes": "1280x720.60000:1280x720 60.000000 Hz",
        "adapter_json": json.dumps(adapted),
    }
    return {
        "before": state,
        "after": state,
        "answers": answers,
        "receipts": [
            {
                "producer": {"width": 1280, "height": 720, "refresh": 60},
                "stage": "query",
                "requested": [],
                "returncode": 0,
                "before": state,
                "backend_calls": [{"args": ["--json"], "returncode": 0}],
            }
        ],
        "commands": [
            command_record(["/usr/bin/batocera-resolution", action], answers[action])
            for action in (
                "currentMode",
                "currentResolution",
                "refreshRate",
                "listModes",
            )
        ]
        + [
            command_record(
                [
                    "/usr/bin/python3",
                    "/opt/gow-full-x86/resolution_adapter.py",
                    "--json",
                ],
                answers["adapter_json"],
            )
        ],
    }


@pytest.mark.parametrize(
    ("index", "field", "replacement"),
    [
        (0, "stdout", "unknown.0"),
        (1, "stdout", "unknown"),
        (2, "stdout", "0"),
        (3, "stdout", "640x480.60000:substitute"),
        (4, "stdout", "[]"),
        (0, "argv", ["/usr/bin/batocera-resolution", "listModes"]),
        (1, "argv", ["/usr/bin/batocera-resolution", "currentMode"]),
        (2, "argv", ["/usr/bin/batocera-resolution", "currentResolution"]),
    ],
)
def test_good_derived_answers_cannot_hide_changed_original_query(
    index: int,
    field: str,
    replacement: object,
) -> None:
    """Retained stdout and fixed argv, not copied answers, govern admission."""
    observed = query_operation()
    producer = ProducerMode(width=1280, height=720, refresh=60)
    validate_resolution_operation(name="query", observed=observed, producer=producer)
    commands = observed["commands"]
    assert isinstance(commands, list)
    if field == "stdout":
        commands[index]["stdout"]["bytes_base64"] = base64.b64encode(
            str(replacement).encode()
        ).decode()
    else:
        commands[index][field] = replacement
    with pytest.raises(ValueError, match="query"):
        validate_resolution_operation(
            name="query", observed=observed, producer=producer
        )


def test_unfittable_cap_rejects_actual_query_failure_receipt() -> None:
    """An unchanged output and nonzero cap status cannot hide backend failure."""
    observed = query_operation()
    observed["commands"] = [
        command_record(
            ["/usr/bin/batocera-resolution", "minTomaxResolution", "1x1"], "", 1
        )
    ]
    observed["receipts"] = [
        {
            "producer": {"width": 1280, "height": 720, "refresh": 60},
            "stage": "query-state",
            "returncode": 73,
            "backend_calls": [{"args": ["--json"], "returncode": 73}],
            "error": "Real wlr-randr failed with exit 73",
        }
    ]
    with pytest.raises(ValueError, match="cap"):
        validate_resolution_operation(
            name="unfittable-cap",
            observed=observed,
            producer=ProducerMode(width=1280, height=720, refresh=60),
        )


def cap_operation() -> dict[str, object]:
    """Retain an explicit no-fit protocol trace, not actual display acceptance."""
    observed = query_operation()
    observed["commands"] = [
        command_record(
            ["/usr/bin/batocera-resolution", "currentMode"], "1280x720.60000"
        ),
        command_record(
            ["/usr/bin/batocera-resolution", "listModes"],
            "1280x720.60000:1280x720 60.000000 Hz",
        ),
        command_record(
            ["/usr/bin/batocera-resolution", "minTomaxResolution", "1x1"], "", 1
        ),
    ]
    payload = (
        b"f_minTomaxResolution: No suitable resolution found within max pixels 1.\n"
    )
    observed["cap_log"] = {
        "offset": 0,
        "end": len(payload),
        "truncated": False,
        "bytes_base64": base64.b64encode(payload).decode(),
    }
    return observed


@pytest.mark.parametrize("damage", ["receipt", "modes", "trace", "clipped", "io-error"])
def test_cap_needs_successful_queries_complete_modes_and_intended_refusal(
    damage: str,
) -> None:
    """The intended no-fit boundary is distinct from parser, backend and I/O faults."""
    observed = cap_operation()
    producer = ProducerMode(width=1280, height=720, refresh=60)
    validate_resolution_operation(
        name="unfittable-cap", observed=observed, producer=producer
    )
    commands = observed["commands"]
    receipts = observed["receipts"]
    trace = observed["cap_log"]
    assert isinstance(commands, list)
    assert isinstance(receipts, list)
    assert isinstance(trace, dict)
    if damage == "receipt":
        receipts[0]["returncode"] = 73
    elif damage == "modes":
        commands[1]["stdout"]["bytes_base64"] = base64.b64encode(
            b"1x1.60000:substitute"
        ).decode()
    elif damage == "trace":
        trace["bytes_base64"] = base64.b64encode(b"Could not get current mode").decode()
    elif damage == "clipped":
        trace["truncated"] = True
    else:
        commands[2]["stderr"]["bytes_base64"] = base64.b64encode(
            b"log: I/O error"
        ).decode()
    with pytest.raises(ValueError, match="cap"):
        validate_resolution_operation(
            name="unfittable-cap", observed=observed, producer=producer
        )


def test_owned_timeout_retains_primary_bytes_and_secondary_partial_receipt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real hung writer is settled before its bad receipt is diagnosed."""
    fixture_producer(tmp_path, monkeypatch)
    fixture = Path(__file__).with_name("resolution_evidence_fixture.py")

    def fixture_process(  # noqa: PLR0913 - retain the actual ProcessFactory descriptor/ownership protocol.
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
        stdin: int | None = None,
    ) -> subprocess.Popen[bytes]:
        if tuple(command) == ("/usr/bin/wlr-randr", "--json"):
            args = ["outputs", json.dumps(output_state())]
        else:
            assert command[0] == "/usr/bin/batocera-resolution"
            args = ["timeout"]
        return launch_process(
            command=[sys.executable, "-S", str(fixture), *args],
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
            stdin=stdin,
        )

    monkeypatch.setattr(resolution_contract, "launch_process", fixture_process)
    deadline = time.monotonic() + 0.5
    with pytest.raises(subprocess.TimeoutExpired):
        collect_resolution_contract(
            selection=profile_selection("batocera-v44-v3"),
            directory=tmp_path,
            deadline=deadline,
        )
    report = json.loads((tmp_path / "resolution-contract.json").read_bytes())
    assert report["original_failure"]["class"] == "TimeoutExpired"
    operation = report["operations"][0]
    assert operation["receipt_failure"]["class"] == "JSONDecodeError"
    command = operation["commands"][0]
    assert command["original_failure"]["class"] == "TimeoutExpired"
    assert command["settled"] is True
    assert command["deadline"] == deadline
    assert base64.b64decode(command["stdout"]["bytes_base64"]) == (
        b"original partial stdout\x00\xff\n"
    )
    assert base64.b64decode(command["stderr"]["bytes_base64"]) == (
        b"original partial stderr\x00\xfe\n"
    )
    with pytest.raises(ProcessLookupError):
        os.kill(command["pid"], 0)
