"""Test source containment."""

import errno
import json
import os
import select
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
    sequence,
)
from batocera_gow.host.native.reports.projection import (
    selected_probe_evidence,
)
from batocera_gow.runtime.diagnostics.emulators.entrypoint import execute_probe
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.emulators import (
    source_logs as integration_logs,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)
from batocera_gow.runtime.resources import (
    publish_json,
)

from .global_patches import patch_original_global
from .resources import HELPERS
from .selection_probe_fixtures import RendererOnlyProbe
from .source_supervision_fixtures import sample_source, supervised_source


def test_source_file_eof_requires_actual_writer_closure(tmp_path: Path) -> None:
    """A writable original pin prevents acceptance before natural exit."""
    source = tmp_path / "duckstation.log"
    with (
        supervised_source(source, "ordinary") as (launcher, actor, release, _),
        source.open("rb") as stream,
    ):
        payload, active = sample_source(
            descriptor=stream.fileno(),
            launcher=launcher,
            actor=actor,
            directory=tmp_path,
        )
        assert payload == b"early renderer evidence\n"
        assert active["status"] == "failed"
        assert active["read_eof"] is False
        assert any(
            record(row)["pid"] == actor.pid for row in sequence(active["writers"])
        )
        os.write(release, b"1")
        assert launcher.owner.wait(timeout=2) == 0
        payload, settled = sample_source(
            descriptor=stream.fileno(),
            launcher=launcher,
            actor=actor,
            directory=tmp_path,
        )
        assert payload == b"early renderer evidence\nsettled renderer evidence\n"
        assert settled["status"] == "passed"
        assert settled["writer_settled"] is True
        assert settled["read_eof"] is True
        assert settled["stream_kind"] == "regular-file"


def test_ordinary_directory_is_not_source_log_containment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A private directory on ordinary disk is not an enforced writer quota."""
    root = tmp_path / "source"
    root.mkdir(mode=0o700)
    monkeypatch.setattr(integration_logs, "SOURCE_LOG_ROOT", root)
    with pytest.raises(RuntimeError, match="mount is absent"):
        integration_logs.source_log_mount()
    assert list(root.iterdir()) == []


@pytest.mark.parametrize("escape", ["writer-directory", "rotated-file"])
def test_admitted_writer_paths_cannot_escape_after_preparation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    escape: str,
) -> None:
    """Real redirected directories and rotated-file links invalidate admission."""
    root = tmp_path / "source"
    destination = root / "duckstation"
    destination.mkdir(parents=True)
    writer = tmp_path / "settings"
    writer.symlink_to(destination, target_is_directory=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    protected = outside / "private.log"
    protected.write_bytes(b"protected bytes")
    mount: dict[str, object] = {"mount_id": "owned", "available_bytes": 4096}
    # Mount admission is an external boundary here. Paths and descriptor reads
    # remain real, and an ordinary-directory refusal is tested independently.
    monkeypatch.setattr(integration_logs, "SOURCE_LOG_ROOT", root)
    monkeypatch.setattr(integration_logs, "source_log_mount", lambda: mount)
    integration_logs.validate_duckstation_logs(writer, expected_mount=mount)
    if escape == "writer-directory":
        writer.unlink()
        writer.symlink_to(outside, target_is_directory=True)
    else:
        (destination / "duckstation.log.1").symlink_to(protected)
    with pytest.raises(RuntimeError, match="escap"):
        integration_logs.validate_duckstation_logs(writer, expected_mount=mount)
    assert protected.read_bytes() == b"protected bytes"


@pytest.mark.parametrize("publication_fails", [False, True])
def test_exhausted_source_quota_cannot_serialize_a_pass(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    publication_fails: bool,
) -> None:
    """An exhausted consuming filesystem remains the original report failure."""
    source = tmp_path / "duckstation.log"
    source.write_bytes(b"existing renderer output\n")
    probe = RendererOnlyProbe(directory=tmp_path, case="psx-duckstation")
    probe.emulator_identity = ProcessIdentity(os.getpid(), process_stat(os.getpid())[1])
    probe.duckstation_log_fd = os.open(source, os.O_RDONLY)
    probe.result["source_log_containment"] = {"mount_id": "owned"}

    def exhausted() -> dict[str, object]:
        message = "Source-log tmpfs capacity is exhausted"
        raise OSError(errno.ENOSPC, message)

    monkeypatch.setattr(integration_logs, "source_log_mount", exhausted)

    def publish_receipt(path: Path, value: dict[str, object]) -> None:
        if publication_fails and path.name == "duckstation-source-log-private.json":
            message = "Private source-log write denied"
            raise OSError(errno.EACCES, message)
        publish_json(path, value)

    patch_original_global(
        monkeypatch=monkeypatch, name="publish_json", value=publish_receipt
    )
    assert execute_probe(probe) == 1
    raw = record(json.loads((tmp_path / "emulator-probe.json").read_bytes()))
    assert raw["status"] == "failed"
    original = record(raw["original_failure"])
    assert original["errno"] == errno.ENOSPC
    assert "capacity is exhausted" in str(original["message"])
    if publication_fails:
        assert "errno=13" in str(original["notes"])
    assert record(raw["source_log_settlement"])["status"] == "failed"
    assert "renderer" not in raw
    assert selected_probe_evidence(raw)["original_failure"] == original


@pytest.mark.parametrize("writable", [False, True])
def test_renderer_admission_requires_the_pinned_actor_to_be_the_writer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    writable: bool,
) -> None:
    """An unrelated read-only file holder cannot supply writer attribution."""
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=OpenGL\n", encoding="utf-8")
    source = tmp_path / "duckstation.log"
    source.touch()
    command = (
        [
            sys.executable,
            str(HELPERS / "runtime_evidence_child.py"),
            "source-log",
            str(source),
        ]
        if writable
        else [sys.executable, str(HELPERS / "descriptor_consumer.py"), str(source)]
    )
    # Both branches select qualified interpreter/maintained fixture argv, no shell.
    child = subprocess.Popen(  # noqa: S603
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    probe = EmulatorProbe(tmp_path, case="psx-duckstation")
    try:
        assert child.stdout is not None
        probe.emulator_fd = os.pidfd_open(child.pid)
        assert select.select([child.stdout], [], [], 2)[0]
        assert child.stdout.readline() == b"ready\n"
        probe.emulator_identity = ProcessIdentity(child.pid, process_stat(child.pid)[1])
        patch_original_global(
            monkeypatch=monkeypatch, name="DUCKSTATION_SETTINGS", value=settings
        )
        assert probe.duckstation_logs.duckstation_renderer() is writable
        assert (probe.duckstation_log_fd is not None) is writable
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=2)
        if child.stdin is not None:
            child.stdin.close()
        if child.stdout is not None:
            child.stdout.close()
        if probe.duckstation_log_fd is not None:
            os.close(probe.duckstation_log_fd)
        if probe.emulator_fd is not None:
            os.close(probe.emulator_fd)
