"""Legacy reset fixtures."""

import json
import os
import select
import subprocess
from collections.abc import (
    Iterator,
    Sequence,
)
from dataclasses import (
    dataclass,
)
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    object_record,
)

from .global_patches import patch_original_global
from .resources import HELPERS


@dataclass
class LegacyResetFixture:
    """Keep independent expected reset data beside the owned public probe."""

    probe: diagnostic_probe.EmulatorProbe
    marker: Path
    helper: Path
    expected: list[list[int]]
    original: tuple[int, int, str, str, int]


def _ready_reset_sender(
    child: subprocess.Popen[bytes], descriptor: int, fault: str
) -> subprocess.Popen[bytes]:
    """Wait for actual fixture exec publication and own failure cleanup."""
    if fault == "fast-exit":
        return child
    try:
        assert select.select([descriptor], [], [], 2)[0]
        assert os.read(descriptor, 1) == b"R"
    except BaseException:
        child.kill()
        child.wait(timeout=2)
        raise
    return child


@pytest.fixture
def legacy_reset_fixture(
    legacy_completion_processes: tuple[
        diagnostic_probe.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]
    ],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> Iterator[LegacyResetFixture]:
    """Own the real helper pipe and model only external final/context queries."""
    probe, game, launcher = legacy_completion_processes
    game.terminate()
    game.wait(timeout=2)
    (probe.directory / "launcher-return").touch()
    assert launcher.wait(timeout=2) == 0
    reader, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    ready_reader, ready_writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    marker = tmp_path / "helper-pid"
    helper = tmp_path / "stock-hotkeygen"
    expected = [[1, 57, 1], [1, 57, 0]]
    events = {
        "stale-daemon": [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]],
        "duplicate": [expected[0], expected[0], expected[1]],
        "missing-release": expected[:1],
    }.get(fault, expected)
    helper.write_bytes((HELPERS / "stock_hotkey_sender.py").read_bytes())
    helper.with_suffix(".json").write_text(
        json.dumps(
            {
                "marker": str(marker),
                "event_pipe": f"/proc/{os.getpid()}/fd/{writer}",
                "ready_pipe": f"/proc/{os.getpid()}/fd/{ready_writer}",
                "events": events,
                "fast_exit": fault == "fast-exit",
                "returncode": 3 if fault == "helper-error" else 0,
            }
        ),
        encoding="utf-8",
    )
    helper.chmod(0o700)
    original = (7, 8, "input9", "/owned/event9", 123)
    probe.final_identity = original
    patch_original_global(monkeypatch=monkeypatch, name="HOTKEYGEN", value=helper)
    monkeypatch.setattr(probe.input_route, "legacy_final_reader", lambda: reader)

    def sources() -> list[dict[str, object]]:
        if not marker.exists():
            return []
        return [
            {
                "source_pid": int(marker.read_text(encoding="utf-8")),
                "name": (
                    "foreign" if fault == "wrong-helper-source" else "virtual keyboard"
                ),
                "role": "shortcut",
                "sysname": "input10",
                "node": "/owned/event10",
            }
        ]

    def pin(_ready: object) -> int:
        if fault == "changed-final":
            probe.final_identity = (7, 8, "input11", "/owned/event11", 125)
        return 123

    def context() -> object:
        if fault == "changed-mapping" and marker.exists():
            return {
                "name": "emulationstation",
                "keys": {"menu": 57, "exit": 1, "files": 60},
            }
        return probe.legacy_default_context

    monkeypatch.setattr(probe.input_route, "shortcut_sources", sources)
    start_process = subprocess.Popen

    def ready_sender(
        argv: Sequence[str], *, stdout: int, stderr: int
    ) -> subprocess.Popen[bytes]:
        """Join the fixture's readiness channel, never a production delay."""
        return _ready_reset_sender(
            start_process(argv, stdout=stdout, stderr=stderr), ready_reader, fault
        )

    monkeypatch.setattr(subprocess, "Popen", ready_sender)
    monkeypatch.setattr(probe.input_route, "pin_final", pin)
    monkeypatch.setattr(probe.input_route, "input_status", dict)
    patch_original_global(
        monkeypatch=monkeypatch,
        name="read_ioctl_bits",
        value=lambda **_kwargs: [57] if fault == "held" and marker.exists() else [],
    )
    probe.legacy_context_reader = context
    try:
        yield LegacyResetFixture(probe, marker, helper, expected, original)
    finally:
        for descriptor in (reader, writer, ready_reader, ready_writer):
            os.close(descriptor)


def assert_unknown_daemon_reader_samples(partial: dict[str, object]) -> None:
    """Modeled native pins must never manufacture a daemon subscription fact."""
    samples = partial["daemon_reader_samples"]
    assert isinstance(samples, list)
    assert 1 <= len(samples) <= 3
    assert all(
        object_record(value)["readable_helper_descriptor"] is None for value in samples
    )
