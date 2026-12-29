"""Consumer admission of Windows SDL sampling, not physical input proof."""

import base64
import json
from copy import deepcopy
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.system.windows_sdl.contracts import (
    OBSERVER,
    PREFIX,
)
from batocera_gow.runtime.diagnostics.system.windows_sdl.protocol import validate_output
from batocera_gow.runtime.diagnostics.system.windows_sdl.validation import (
    validate_observation,
)
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.stock_contract import StockContract


def virtual_records() -> list[dict[str, object]]:
    """An independently specified neutral, press and release observation."""
    runtime: dict[str, object] = {
        "schema": 1,
        "event": "runtime",
        "mode": "self_test",
        "platform": "Windows",
        "sdl_version": {"major": 2, "minor": 32, "patch": 2},
        "source_revision": (
            "e11183ea6caa3ae4895f4bc54cad2bbb0e365417"  # pragma: allowlist secret
        ),
        "duration_ms": 15000,
        "sample_interval_ms": 10,
        "windows_message_pump": "PeekMessage-DispatchMessage",
        "compiled_backends": {"VIRTUAL": True},
        "backend_hints": {"SDL_DIRECTINPUT_ENABLED": "0", "SDL_JOYSTICK_THREAD": None},
    }
    records: list[dict[str, object]] = [
        runtime,
        {
            "schema": 1,
            "event": "device",
            "action": "added",
            "recognized": True,
            "instance_id": 7,
            "open_error": None,
            "mapping": "owned,a:b0,leftx:a0,",
            "raw_button_count": 21,
            "raw_axis_count": 6,
            "raw_hat_count": 0,
        },
    ]
    for button, axis in ((0, 0), (1, 16384), (0, 0)):
        records.append(
            {
                "schema": 1,
                "event": "state",
                "instance_id": 7,
                "buttons": [button, *([0] * 20)],
                "raw_buttons": [button, *([0] * 20)],
                "axes": [axis, 0, 0, 0, 0, 0],
                "raw_axes": [axis, 0, 0, 0, 0, 0],
                "raw_hats": [],
            }
        )
    records.extend(
        [
            {
                "schema": 1,
                "event": "summary",
                "devices_seen": 1,
                "recognized_devices_seen": 1,
                "raw_button_transitions": 2,
                "mapped_button_transitions": 2,
                "raw_axis_transitions": 2,
                "mapped_axis_transitions": 2,
                "windows_messages": 0,
                "rawinput_messages": 0,
            },
            {
                "schema": 1,
                "event": "self_test",
                "passed": True,
                "instance_id": 7,
                "scope": "executable_sdl_sampling_only",
            },
        ]
    )
    return records


def payload(records: list[dict[str, object]]) -> bytes:
    """Encode an observed stream, retaining its terminal newline."""
    return ("\n".join(json.dumps(row) for row in records) + "\n").encode()


def test_virtual_consumer_requires_actual_ordered_raw_and_mapped_samples() -> None:
    """Admit neutral, A/X press and release from one Windows SDL instance."""
    records = virtual_records()
    assert validate_output(payload(records), returncode=0, virtual=True) == records


@pytest.mark.parametrize(
    "damage",
    [
        "raw-release",
        "mapped-press",
        "order",
        "instance",
        "boolean-axis",
        "extra-device",
        "missing-summary",
        "false-self-test",
        "wrong-platform",
        "wrong-source",
        "wrong-sdl",
        "wrong-hint",
        "missing-pump",
        "missing-runtime",
        "duplicate-summary",
    ],
)
def test_plausible_wrong_virtual_observations_fail(damage: str) -> None:  # noqa: C901, PLR0912 - finite independent malformed consumer observations.
    """Self-reported success never hides missing or contradictory consumer facts."""
    records = deepcopy(virtual_records())
    if damage == "raw-release":
        records[4]["raw_axes"] = [16384, 0, 0, 0, 0, 0]
    elif damage == "mapped-press":
        records[3]["buttons"] = [0] * 21
    elif damage == "order":
        records[2], records[3] = records[3], records[2]
    elif damage == "instance":
        records[3]["instance_id"] = 8
    elif damage == "boolean-axis":
        records[2]["axes"] = [False, 0, 0, 0, 0, 0]
    elif damage == "extra-device":
        records.insert(
            2, {"schema": 1, "event": "device", "recognized": True, "instance_id": 8}
        )
    elif damage == "missing-summary":
        records.pop(-2)
    elif damage == "false-self-test":
        records[-1]["passed"] = False
    elif damage == "wrong-platform":
        records[0]["platform"] = "Linux"
    elif damage == "wrong-source":
        records[0]["source_revision"] = "unmatched"
    elif damage == "wrong-sdl":
        records[0]["sdl_version"] = {"major": 2, "minor": 30, "patch": 0}
    elif damage == "wrong-hint":
        records[0]["backend_hints"] = {"SDL_JOYSTICK_DIRECTINPUT": "0"}
    elif damage == "missing-pump":
        records[0].pop("windows_message_pump")
    elif damage == "missing-runtime":
        records.pop(0)
    else:
        records.insert(-1, records[-2])
    with pytest.raises(ValueError, match="Windows"):
        validate_output(payload(records), returncode=0, virtual=True)


@pytest.mark.parametrize("returncode", [1, 2, -15])
def test_success_records_without_successful_virtual_process_fail(
    returncode: int,
) -> None:
    """A payload is not an independently observed process completion."""
    with pytest.raises(ValueError, match="Windows"):
        validate_output(payload(virtual_records()), returncode=returncode, virtual=True)


@pytest.mark.parametrize("raw", [b"", b"{}\n", b"[]\n", b"not-json\n", b'{"schema":1,'])
def test_missing_or_malformed_output_fails(raw: bytes) -> None:
    """Missing and partial output are failures, never opt-in skips."""
    with pytest.raises(ValueError, match=r"missing|schema|JSON object|Expecting"):
        validate_output(raw, returncode=0, virtual=True)


def test_unterminated_successful_stream_fails() -> None:
    """An unexpected EOF cannot silently complete the final protocol record."""
    with pytest.raises(ValueError, match="Windows"):
        validate_output(
            payload(virtual_records()).rstrip(b"\n"), returncode=0, virtual=True
        )


def empty_records() -> list[dict[str, object]]:
    """No attached device gives only Windows runtime and zero summary."""
    records = virtual_records()
    records[0].update(mode="observe", duration_ms=50)
    summary = records[-2]
    summary.update(
        devices_seen=0,
        recognized_devices_seen=0,
        raw_button_transitions=0,
        mapped_button_transitions=0,
        raw_axis_transitions=0,
        mapped_axis_transitions=0,
    )
    return [records[0], summary]


def test_intentional_empty_control_admits_only_exit_two_and_zero_observations() -> None:
    """Intentional empty exit2 proves no device or state observations."""
    records = empty_records()
    assert validate_output(payload(records), returncode=2, virtual=False) == records


@pytest.mark.parametrize(
    "damage", ["exit-zero", "transition", "device", "recognized", "state"]
)
def test_empty_control_rejects_success_exit_and_hidden_controller_activity(
    damage: str,
) -> None:
    """Unexpected success or controller activity fails the empty control."""
    records = empty_records()
    status = 2
    if damage == "exit-zero":
        status = 0
    elif damage == "transition":
        records[-1]["mapped_axis_transitions"] = 1
    elif damage == "device":
        records[-1]["devices_seen"] = 1
    elif damage == "recognized":
        records[-1]["recognized_devices_seen"] = 1
    else:
        records.insert(1, virtual_records()[2])
    with pytest.raises(ValueError, match="Windows"):
        validate_output(payload(records), returncode=status, virtual=False)


@pytest.mark.parametrize("mode", ["virtual", "empty"])
@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "waiter-child",
        "missing-pid",
        "missing-eof",
        "late-eof",
        "wrong-exit",
        "external-pe",
        "wrong-wine",
        "missing-child",
        "raw-disagrees",
        "wrong-stderr",
        "noexec",
    ],
)
def test_retained_consumer_requires_original_child_and_output_facts(
    damage: str,
    mode: str,
) -> None:
    """A green decoded summary cannot replace process, source and EOF observations."""
    selection = profile_selection("batocera-v43.1-generic")
    wine = StockContract(selection).wine
    virtual = mode == "virtual"
    arguments = ["--self-test"] if virtual else ["--duration-ms", "50"]
    argv = [wine, str(OBSERVER), *arguments]
    privilege_drop = [
        "/usr/bin/setpriv",
        "--reuid",
        "1000",
        "--regid",
        "1000",
        "--groups",
        "1000",
        "--no-new-privs",
        "--",
    ]
    command = [*privilege_drop, *argv]
    status = 0 if virtual else 2
    records = virtual_records() if virtual else empty_records()
    stdout = base64.b64encode(payload(records)).decode()
    stderr = base64.b64encode(b"Wine diagnostic: \xff\n").decode()
    child: dict[str, object] = {
        "pid": 42,
        "start": 123,
        "argv": command.copy(),
        "app": True,
        "exit": status,
        "stdout_eof": True,
        "stderr_eof": True,
        "stdout": {"bytes_base64": stdout, "truncated": False},
        "stderr": {"bytes_base64": stderr, "truncated": False},
        "stdout_completion": {"complete": True},
        "stderr_completion": {"complete": True},
    }
    observed: dict[str, object] = {
        "wine": wine,
        "argv": argv,
        "command": command,
        "prefix": str(PREFIX),
        "observer": str(OBSERVER),
        "installed": True,
        "returncode": status,
        "stdout_base64": stdout,
        "stderr_base64": stderr,
        "records": records,
        "prefix_mount": {"executable": True},
        "child": child,
    }
    child_changes: dict[str, dict[str, object]] = {
        "waiter-child": {
            "pid": 43,
            "start": 125,
            "argv": [*privilege_drop, str(Path(wine).with_name("wineserver")), "-w"],
            "exit": 0,
            "stdout": {"bytes_base64": "", "truncated": False},
            "stderr": {"bytes_base64": "", "truncated": False},
            "natural_wait_for_pid": 42,
        },
        "missing-pid": {"pid": None},
        "missing-eof": {"stderr_eof": False},
        "late-eof": {"stderr_completion": {"complete": False}},
    }
    child.update(child_changes.get(damage, {}))
    if damage == "wrong-exit":
        observed["returncode"] = 7
    elif damage == "external-pe":
        observed["argv"] = [
            wine,
            "/home/retro/.native-control/probe.exe",
            "--self-test",
        ]
    elif damage == "wrong-wine":
        observed["wine"] = "/bin/false"
    elif damage == "missing-child":
        observed.pop("child")
    elif damage == "raw-disagrees":
        observed["records"] = empty_records() if virtual else virtual_records()
    elif damage == "wrong-stderr":
        observed["stderr_base64"] = ""
    elif damage == "noexec":
        observed["prefix_mount"] = {"executable": False}
    if damage == "none":
        validate_observation(
            identifier=f"system/windows-sdl/{mode}",
            name="windows-observation",
            observed=observed,
            selection=selection,
        )
    else:
        expected = "Expected a JSON object" if damage == "missing-child" else "Windows"
        with pytest.raises(ValueError, match=expected):
            validate_observation(
                identifier=f"system/windows-sdl/{mode}",
                name="windows-observation",
                observed=observed,
                selection=selection,
            )
