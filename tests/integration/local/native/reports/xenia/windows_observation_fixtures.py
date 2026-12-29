"""Independent Windows wire records and their real private publication."""

import json
import subprocess
import sys
from pathlib import Path

from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.emulators.output import PrivateOutput
from tests.integration.local.native.validation.xenia_review_fixtures import CASE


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


def publish_windows_observation(*, root: Path, payload: bytes, phase: str) -> Path:
    """Record a real local child's fixture bytes through the Canary publisher."""
    probe = EmulatorProbe(root, case=CASE)
    probe.xenia_phase = phase
    echo = (
        Path(__file__).parents[2]
        / "transport/executable_fixtures/native_request_child.py"
    )
    with subprocess.Popen(  # noqa: S603 - fixed in-tree fixture, payload on stdin.
        [
            sys.executable,
            str(echo),
            "echo-result",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as child:
        assert child.stdin is not None
        assert child.stdout is not None
        assert child.stderr is not None
        output = PrivateOutput(child.stdout)
        errors = PrivateOutput(child.stderr)
        child.stdin.write(payload)
        child.stdin.close()
        child.wait(timeout=3)
        complete = output.read_complete(timeout=1)
        assert complete == payload
        assert errors.read_complete(timeout=1) == b""
        probe.xenia_input.finish_windows_observer(
            observer=child, output=output, errors=errors, complete_payload=complete
        )
    return root / f"xenia-{phase}-windows-observer.json"
