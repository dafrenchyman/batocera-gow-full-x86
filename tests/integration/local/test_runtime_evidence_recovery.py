"""Exercise owned runtime evidence through real writers and report publication."""

import base64
import ctypes
import errno
import json
import os
import select
import signal
import subprocess
import sys
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import override

import pytest

from batocera_gow.host.integration_evidence import validate_retained_probe
from batocera_gow.host.integration_results import (
    admit_source_log_receipts,
    admit_source_log_settlement,
    reduce_case,
)
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_integration import (
    Coordinator,
    NativeCase,
    NativeConfig,
    selected_probe_evidence,
)
from batocera_gow.host.native_remote import NativeError, record, sequence, text
from batocera_gow.runtime import integration_logs
from batocera_gow.runtime.diagnostics import emulator_probe
from batocera_gow.runtime.diagnostics.emulator_probe import (
    Clock,
    EmulatorProbe,
    execute_probe,
)
from batocera_gow.runtime.diagnostics.transport_probe import ProbeError
from batocera_gow.runtime.emulator_lifecycle import (
    EmulatorLifecycle,
    ExitBudgets,
    PrivateOutput,
    ProcessIdentity,
)
from batocera_gow.runtime.input_transport import LIBC, OwnedProcess, process_stat
from batocera_gow.runtime.integration_cases import CaseDefinition, get_case
from batocera_gow.runtime.media_catalog import MRBOOM_CONTENT, load_catalog
from batocera_gow.runtime.mounted_media import select_stock_mrboom
from batocera_gow.runtime.resources import publish_json
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.source_log_supervisor import SourceLogLauncher
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.test_native_integration import (
    MISSING_OBSERVATION,
    FakeClock,
    World,
    alter_observations,
    config,
)

HELPERS = Path(__file__).with_name("emulator_probe_helpers")
EXECUTABLES = Path(__file__).with_name("input_executable_fixtures")


@contextmanager
def supervised_source(
    source: Path, mode: str
) -> Iterator[tuple[SourceLogLauncher, OwnedProcess, int, int]]:
    """Run a real launcher, emulator and optional orphan on private test pipes."""
    child_stdin, release = os.pipe()
    output, child_stdout = os.pipe()
    try:
        with os.fdopen(child_stdout, "wb") as stdout:
            launcher = SourceLogLauncher.start(
                command=[
                    sys.executable,
                    str(HELPERS / "runtime_evidence_child.py"),
                    "source-tree",
                    str(source),
                    mode,
                ],
                stdin=child_stdin,
                stdout=stdout,
                env=None,
            )
        try:
            assert select.select([output], [], [], 2)[0]
            ready = os.read(output, 128).split()
            assert ready[0] == b"ready"
            assert select.select([launcher.channel], [], [], 2)[0]
            launcher.poll()
            actor = OwnedProcess(int(ready[1]))
            try:
                assert process_stat(actor.pid)[0] == launcher.pid
                assert process_stat(launcher.pid)[0] == launcher.owner.pid
                yield launcher, actor, release, output
            finally:
                actor.close()
        finally:
            try:
                launcher.stop()
            finally:
                launcher.close()
    finally:
        for descriptor in (child_stdin, release, output):
            os.close(descriptor)


def sample_source(
    *,
    descriptor: int,
    launcher: SourceLogLauncher,
    actor: OwnedProcess,
    directory: Path,
) -> tuple[bytes, dict[str, object]]:
    """Feed both original writer pins and real supervisor observations to admission."""
    assert launcher.identity is not None
    assert launcher.pidfd is not None
    return integration_logs.settled_source_log(
        descriptor=descriptor,
        directory=directory,
        writers=(
            (ProcessIdentity(actor.pid, actor.start), actor.fd),
            (launcher.identity, launcher.pidfd),
        ),
        supervisor=launcher.observation(),
    )


def wait_for_stock_status(launcher: SourceLogLauncher) -> int:
    """Observe the child status independently of any live helper or EOF."""
    deadline = time.monotonic() + 2
    while (code := launcher.poll()) is None:
        assert time.monotonic() < deadline
        select.select([launcher.channel], [], [], 0.01)
    return code


def wait_for_adopted_exit_sample(launcher: SourceLogLauncher) -> None:
    """Keep the fixture child alive until the separate live sample arrives."""
    deadline = time.monotonic() + 2
    while launcher.exit_evidence()["at_exit"] is None:
        assert time.monotonic() < deadline
        select.select([launcher.channel], [], [], 0.01)


def test_reader_started_before_immediate_child_preserves_unmatched_bytes(
    tmp_path: Path,
) -> None:
    """A fast child cannot outrun the sole reader or lose its nontext output."""
    original = b"unmatched private failure\x00\xff\n"
    output, writer = PrivateOutput.open_pipe()
    try:
        try:
            # Qualified interpreter, maintained fixture argv, no shell.
            child = subprocess.Popen(  # noqa: S603
                [sys.executable, str(EXECUTABLES / "write_output.py"), original.hex()],
                stdout=writer,
                stderr=subprocess.STDOUT,
            )
        finally:
            os.close(writer)
        child.wait(timeout=2)
        assert output.read_complete(timeout=1) == original
        probe = EmulatorProbe(tmp_path)
        probe.launcher = child
        probe.launcher_output = output
        probe.observe_launch_failure(child.returncode)
        probe.retain_launcher_output()
        probe.retain_launcher_output(settled=True)
        first = record(
            json.loads((tmp_path / "launcher-output-private.json").read_bytes())
        )
        settled = record(
            json.loads((tmp_path / "launcher-output-settled-private.json").read_bytes())
        )
        assert base64.b64decode(str(first["stdout_base64"])) == original
        assert base64.b64decode(str(settled["stdout_base64"])) == original
        assert settled["exit_observed"] is True
        assert settled["stdout_eof"] is True
        assert settled["stderr_eof"] is True
        diagnostic = record(probe.result["launch_failure_diagnostic"])
        assert record(diagnostic["exception_observation"])["status"] != "classified"
        assert (
            tmp_path / "launcher-output-private.json"
        ).stat().st_mode & 0o777 == 0o600
    finally:
        output.close()


def test_oversize_stream_keeps_actual_tail_after_classification_refusal() -> None:
    """Bytes written beyond the classifier's memory bound still supply a tail."""
    output, writer = PrivateOutput.open_pipe()
    try:
        try:
            # Qualified interpreter, maintained fixture argv, no shell.
            child = subprocess.Popen(  # noqa: S603
                [
                    sys.executable,
                    str(HELPERS / "runtime_evidence_child.py"),
                    "overflow",
                ],
                stdout=writer,
                stderr=subprocess.DEVNULL,
            )
        finally:
            os.close(writer)
        child.wait(timeout=3)
        assert output.read_complete(timeout=1) is None
        payload, state = output.snapshot_original()
        assert payload.startswith(b"original-head\x00\xff\n")
        assert payload.endswith(b"original-tail\xff\x00\n")
        assert len(payload) == 65536
        assert state["overflow"] is True
        assert state["eof"] is True
        observed, retained, omitted = (
            state["observed_bytes"],
            state["retained_bytes"],
            state["omitted_bytes"],
        )
        assert isinstance(observed, int)
        assert isinstance(retained, int)
        assert isinstance(omitted, int)
        assert observed > 8 * 1024 * 1024
        assert retained <= 8 * 1024 * 1024
        assert omitted > 0
    finally:
        output.close()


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


class SelectionOnlyProbe(EmulatorProbe):
    """Enter the actual media boundary without requesting native allocation."""

    def run(self) -> None:
        """Exercise real catalog/reproduction admission before any guest exists."""
        self.boundary = "media-selection"
        self.select()

    # Keep the inherited keyword contract; no destination exists at this boundary.
    def capture_image(self, path: Path) -> dict[str, object]:  # noqa: ARG002
        """Represent an unavailable external display before native allocation."""
        message = "No authenticated display exists at the selection boundary"
        raise OSError(message)


@pytest.mark.parametrize("case", ["nes-fceumm", "xbox360-xenia-canary"])
@pytest.mark.parametrize("log_collision", [False, True])
def test_early_media_refusal_survives_actual_producer_and_host_retention(
    tmp_path: Path,
    pytestconfig: pytest.Config,
    case: str,
    *,
    log_collision: bool,
) -> None:
    """A secondary log publication failure cannot replace the media refusal."""
    if log_collision:
        (tmp_path / "selected.log").mkdir()
    reproduction = tmp_path / "requested.json"
    reproduction.write_text(
        json.dumps(
            {
                "system": "nes" if case == "nes-fceumm" else "xbox360",
                "entry": "../private.iso",
            }
        ),
        encoding="utf-8",
    )
    reproduction.chmod(0o600)
    probe = SelectionOnlyProbe(
        directory=tmp_path,
        reproduction=reproduction,
        reproduce_required=True,
        case=case,
        catalog_path=pytestconfig.rootpath
        / "tests/assets/media/stock-es_systems-v43.1.cfg",
    )
    assert execute_probe(probe) == 1
    raw = record(json.loads((tmp_path / "emulator-probe.json").read_bytes()))
    assert raw["status"] == "failed"
    original = record(raw["original_failure"])
    assert original["class"] == "MediaError"
    assert original["message"] == "Recorded media containment or format changed"
    assert record(raw["failure_observation"])["category"] == "media"
    assert "Recorded media containment or format changed" in sequence(raw["errors"])
    assert ("Selected emulator log unavailable" in sequence(raw["errors"])) is (
        log_collision
    )
    assert "media" not in raw
    assert "xenia_sessions" not in raw
    retained = selected_probe_evidence(raw)
    assert retained["original_failure"] == raw["original_failure"]
    assert "private.iso" not in json.dumps(retained)
    assert "xenia_sessions" not in retained
    if case == "xbox360-xenia-canary":
        malformed_pass = {**raw, "status": "passed"}
        with pytest.raises(NativeError, match="array"):
            selected_probe_evidence(malformed_pass)


def test_timeout_preserves_pre_teardown_bytes_and_distinct_final_eof(
    tmp_path: Path,
) -> None:
    """Timeout cannot clear the original private sample or fabricate early EOF."""
    output, writer = PrivateOutput.open_pipe()
    child: subprocess.Popen[bytes] | None = None
    try:
        try:
            # Qualified interpreter, maintained fixture argv, no shell.
            child = subprocess.Popen(  # noqa: S603
                [sys.executable, str(EXECUTABLES / "private_output_sleeper.py")],
                stdout=writer,
                stderr=subprocess.STDOUT,
            )
        finally:
            os.close(writer)
        original = b"private game and environment bytes\n"
        deadline = time.monotonic() + 2
        while output.retained_bytes < len(original) and time.monotonic() < deadline:
            time.sleep(0.005)
        assert output.retained_bytes == len(original)
        with pytest.raises(subprocess.TimeoutExpired):
            child.wait(timeout=0.01)
        assert output.read_complete(timeout=0.01) is None
        probe = EmulatorProbe(tmp_path)
        probe.launcher = child
        probe.launcher_output = output
        probe.retain_launcher_output()
        first_path = tmp_path / "launcher-output-private.json"
        before = first_path.read_bytes()
        first = record(json.loads(before))
        assert first["stdout_eof"] is False
        assert first["exit_observed"] is False
        failures: list[str] = []
        probe.stop_owned_processes(failures)
        probe.close_process_observers(failures)
        assert failures == []
        settled = record(
            json.loads((tmp_path / "launcher-output-settled-private.json").read_bytes())
        )
        assert settled["stdout_eof"] is True
        assert settled["exit_observed"] is True
        assert base64.b64decode(str(first["stdout_base64"])) == original
        assert base64.b64decode(str(settled["stdout_base64"])) == original
        assert first_path.read_bytes() == before
    finally:
        if child is not None:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=2)
        output.close()


class RendererOnlyProbe(SelectionOnlyProbe):
    """Reach actual final renderer admission without a native emulator launch."""

    def run(self) -> None:
        """Exercise the consumer's source quota gate before renderer acceptance."""
        self.finalize_duckstation_renderer()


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

    monkeypatch.setattr(emulator_probe, "publish_json", publish_receipt)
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
        monkeypatch.setattr(emulator_probe, "DUCKSTATION_SETTINGS", settings)
        assert probe.duckstation_renderer() is writable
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


def assert_adopted_exit_evidence(
    *,
    launcher: SourceLogLauncher,
    orphan: ProcessIdentity,
    cleanup: bool,
    code: int,
) -> None:
    """Join the sampled real orphan to its original wait status and phase."""
    evidence = launcher.exit_evidence()
    observed = record(evidence["at_exit"])
    (candidate,) = map(record, sequence(observed["children"]))
    executable = Path(sys.executable).stat()
    assert candidate == {
        "pid": orphan.pid,
        "start": orphan.start,
        "executable": [executable.st_dev, executable.st_ino],
        "seen_ns": candidate["seen_ns"],
    }
    (reaped,) = map(record, sequence(evidence["reaped"]))
    assert (reaped["pid"], reaped["start"]) == (orphan.pid, orphan.start)
    assert reaped["during_cleanup"] is cleanup
    assert reaped["code"] == code
    if code == 0:
        assert evidence["abnormal_reaps"] is None
    else:
        (abnormal,) = map(record, sequence(evidence["abnormal_reaps"]))
        assert (abnormal["pid"], abnormal["start"]) == (orphan.pid, orphan.start)
        assert abnormal["code"] == code
        assert abnormal["phase"] == ("cleanup" if cleanup else "after-exit-report")
    wait_ns, seen_ns, reaped_ns = (
        observed["waitid_ns"],
        candidate["seen_ns"],
        reaped["observed_ns"],
    )
    assert isinstance(wait_ns, int)
    assert isinstance(seen_ns, int)
    assert isinstance(reaped_ns, int)
    assert wait_ns <= seen_ns <= reaped_ns
    assert evidence["report_eof"] is True
    assert evidence["malformed"] is False


class OwnedExitProbe(EmulatorProbe):
    """Run the real exit lifecycle against a local launcher and pidfd-pinned actor."""

    def __init__(self, directory: Path, release: int, *, mode: str) -> None:
        """Borrow the fixture pipe for the action and the independent stock receipt."""
        super().__init__(
            directory,
            case="psx-duckstation",
            image_selection=ImageSelection("44", "v3", "stock-labwc"),
        )
        self.release = release
        self.mode = mode

    @override
    def permission(self) -> None:
        """Model a lease revoked only when a terminal proof is now observable."""
        if self.mode == "cancelled" and "stock_completion" in self.result:
            launcher = self.active_launcher()
            assert isinstance(launcher, SourceLogLauncher)
            if launcher.owner.poll() is not None:
                message = "Fixture input lease revoked"
                raise InterruptedError(message)

    @override
    def input_status(self) -> dict[str, object]:
        """Model the input-ready observation without real device access."""
        return {}

    @override
    def observe_launch_output(
        self, pinned: ProcessIdentity, active: int | None, *, ready: bool
    ) -> tuple[bool, bool, int | None]:
        """Model the already-admitted live compositor/output boundary."""
        return ready, ready, active if active is not None else pinned.pid

    @override
    def duckstation_display(self, pinned: ProcessIdentity) -> int:
        """The real synthetic child stands in for an admitted Qt window."""
        return pinned.pid

    @override
    def checkpoint(self, name: str) -> dict[str, object]:
        """Record the live capture boundary without a real compositor."""
        return {"name": name}

    @override
    def guide_start(self) -> bool:
        """Release the real pinned actor only when the shared lifecycle requests it."""
        self.result["chord"] = {"pressed": True, "released": True}
        os.write(self.release, b"1")
        return True

    @override
    def stock_completion_receipt(self) -> dict[str, object]:
        """Read the exact original stock status before releasing a blocked orphan."""
        launcher = self.active_launcher()
        assert isinstance(launcher, SourceLogLauncher)
        assert launcher.poll() == 0
        if self.mode.startswith("direct-"):
            assert launcher.owner.wait(timeout=1) == 0
            return {"event": "gameStop", "launcher": launcher.pid}
        assert launcher.owner.poll() is None
        if self.mode == "late":
            deadline = float(str(record(self.result["transition"])["exit_deadline"]))
            select.select([], [], [], max(0, deadline - time.monotonic()))
        if self.mode != "forced":
            os.write(self.release, b"2")
        if self.mode == "late":
            # The real reaper exits before the join begins, but after its deadline.
            assert launcher.owner.wait(timeout=1) == 0
        return {"event": "gameStop", "launcher": launcher.pid}

    def borrow_stock(
        self,
        *,
        launcher: SourceLogLauncher,
        actor: OwnedProcess,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Bind real process and log descriptors with an isolated mount boundary."""
        self.launcher = launcher
        self.result["launcher_operation"] = {
            "supervisor": {"pid": launcher.owner.pid, "start": launcher.owner_start}
        }
        self.emulator_identity = ProcessIdentity(actor.pid, actor.start)
        self.emulator_fd = os.dup(actor.fd)
        self.duckstation_log_fd = os.open(
            self.directory / "duckstation.log", os.O_RDONLY
        )
        fdinfo = Path(f"/proc/self/fdinfo/{self.duckstation_log_fd}")
        mount_id = next(
            line.split()[1]
            for line in fdinfo.read_text(encoding="ascii").splitlines()
            if line.startswith("mnt_id:")
        )
        mount = {
            "mount_id": mount_id,
            "capacity_bytes": 4096,
            "available_bytes": 2048,
            "rotated_logs": "same-filesystem",
        }
        monkeypatch.setattr(
            emulator_probe, "validate_duckstation_logs", lambda *_a, **_kw: mount
        )
        monkeypatch.setattr(
            emulator_probe, "DUCKSTATION_SETTINGS", self.directory / "settings"
        )
        self.result["source_log_containment"] = mount
        self.launcher_output, writer_fd = PrivateOutput.open_pipe()
        os.close(writer_fd)


def assert_natural_exit_receipts(
    probe: OwnedExitProbe, *, boundary: dict[str, object], private: dict[str, object]
) -> None:
    """Prove a later natural observation and refuse a spliced retained checkpoint."""
    admit_source_log_settlement(probe.result)
    admit_source_log_receipts(probe=probe.result, boundary=boundary, source=private)
    observations = record(boundary["observations"])
    first = record(observations["termination_observation"])
    settlement = record(probe.result["source_log_settlement"])
    proof = record(settlement["supervision"])
    assert record(probe.result["renderer"])["active"] == "OpenGL"
    assert proof["status"] == "natural"
    assert float(str(first["observed_monotonic"])) < float(
        str(proof["observed_monotonic"])
    )
    assert base64.b64decode(str(private["stdout_base64"])).endswith(
        b"settled renderer evidence\n"
    )
    first["observed_monotonic"] = proof["observed_monotonic"]
    observations["termination_observation"] = first
    boundary["observations"] = observations
    with pytest.raises(NativeError, match="timeline differs"):
        admit_source_log_receipts(probe=probe.result, boundary=boundary, source=private)


@pytest.mark.parametrize("control", ["pre-chord-death", "withhold-chord"])
@pytest.mark.parametrize("damage", ["none", "mount-replaced", "exhausted"])
def test_pre_chord_partial_log_retains_only_checked_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str, control: str
) -> None:
    """Retain pinned bytes without entering ordinary renderer or exit admission."""
    with supervised_source(tmp_path / "duckstation.log", "ordinary") as (
        launcher,
        actor,
        release,
        _,
    ):
        probe = OwnedExitProbe(tmp_path, release, mode="forced")
        probe.borrow_stock(launcher=launcher, actor=actor, monkeypatch=monkeypatch)
        probe.control = control
        probe.forced = control == "pre-chord-death"
        if not probe.forced:
            probe.result["expected_refusal"] = {
                "control": control,
                "boundary": "native-chord",
                "condition": "Native Guide+Start press/release incomplete",
                "status": "observed",
            }
        mount = record(probe.result["source_log_containment"])

        def recheck(*_args: object, **_kwargs: object) -> dict[str, object]:
            if damage == "exhausted":
                raise OSError(errno.ENOSPC, "Source-log tmpfs capacity is exhausted")
            if damage == "mount-replaced":
                return {**mount, "mount_id": "0"}
            return mount

        monkeypatch.setattr(emulator_probe, "validate_duckstation_logs", recheck)
        try:
            if damage == "none":
                probe.finalize_duckstation_renderer()
            else:
                with pytest.raises((OSError, ProbeError)):
                    probe.finalize_duckstation_renderer()
            source = record(
                json.loads(
                    (tmp_path / "duckstation-source-log-private.json").read_bytes()
                )
            )
            assert base64.b64decode(str(source["stdout_base64"])) == (
                b"early renderer evidence\n"
            )
            assert (source["pid"], source["start"]) == (actor.pid, actor.start)
            settlement = record(source["settlement"])
            assert settlement == probe.result["source_log_settlement"]
            assert settlement["status"] == "failed"
            assert settlement["writer_settled"] is settlement["read_eof"] is False
            assert settlement["exit_deadline"] is None
            assert settlement.get("partial_containment") == (
                mount if damage == "none" else None
            )
            assert "renderer" not in probe.result
        finally:
            probe.close_process_observers([])


@pytest.mark.parametrize(
    "mode", ["orphan", "forced", "late", "signaled", "nonzero", "cancelled"]
)
def test_duckstation_exit_joins_only_timely_natural_settlement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """The stock exit survives a later natural proof, timeout or writer failure."""
    source = tmp_path / "duckstation.log"
    source.write_bytes(
        b"[    0.0100] I/Host: Trying to create a OpenGL GPU device...\n"
        b"[    0.0200] I/OpenGLContext: Created an OpenGL context\n"
        b"[    0.0300] I/GPU_HW: Created HW framebuffer of 1024x512\n"
    )
    fixture = mode if mode in ("signaled", "nonzero") else "orphan"
    with supervised_source(source, fixture) as (launcher, actor, release, output):
        probe = OwnedExitProbe(tmp_path, release, mode=mode)
        probe.borrow_stock(launcher=launcher, actor=actor, monkeypatch=monkeypatch)
        lifecycle = EmulatorLifecycle(
            runtime=probe,
            clock=Clock(),
            budgets=ExitBudgets(exit=0.5, before_chord=0.01, poll=0.01),
        )
        # Only the fixture owns the pipe and sends either release byte.
        try:
            if mode == "orphan":
                probe.run_emulator_lifecycle(lifecycle)
            elif mode == "cancelled":
                with pytest.raises(
                    InterruptedError, match="Fixture input lease revoked"
                ):
                    probe.run_emulator_lifecycle(lifecycle)
            else:
                with pytest.raises(
                    ProbeError, match="source-log writer did not settle"
                ):
                    probe.run_emulator_lifecycle(lifecycle)
            frozen_path = tmp_path / "emulator-launcher-exit.json"
            frozen_bytes = frozen_path.read_bytes()
            boundary = record(json.loads(frozen_bytes))
            first = record(record(boundary["observations"])["termination_observation"])
            log = record(probe.result["source_log_settlement"])
            private = record(
                json.loads(
                    (tmp_path / "duckstation-source-log-private.json").read_bytes()
                )
            )
            assert private["settlement"] == log
            assert first == probe.result["termination_observation"]
            assert record(first["launcher"])["code"] == 0
            assert record(log["initial_supervision"])["status"] == "unsettled"
            assert log["initial_supervision"] == first["source_log_supervision"]
            assert probe.result["stock_completion"] == {
                "event": "gameStop",
                "launcher": launcher.pid,
            }
            assert select.select([output], [], [], 0)[0]
            assert os.read(output, 128).startswith(b"orphan ")
            if mode == "orphan":
                assert_natural_exit_receipts(
                    probe=probe, boundary=boundary, private=private
                )
            else:
                assert "renderer" not in probe.result
                assert log["status"] == "failed"
                assert "supervision" not in log
                if mode in ("late", "cancelled"):
                    assert launcher.owner.returncode == 0
                    assert launcher.observation()["status"] == "natural"
                elif mode == "forced":
                    assert launcher.owner.poll() is None
                    assert launcher.stop()
                    assert launcher.observation()["status"] == "forced"
                else:
                    assert launcher.observation()["status"] == "abnormal-descendant"
                assert frozen_path.read_bytes() == frozen_bytes
        finally:
            probe.close_process_observers([])


@pytest.mark.parametrize(
    ("mode", "code"), [("direct-signaled", -signal.SIGTERM), ("direct-nonzero", 17)]
)
def test_duckstation_direct_abnormal_exit_retains_wait_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, code: int
) -> None:
    """Keep the original descendant disposition when no unsettled exit was sent."""
    with supervised_source(tmp_path / "duckstation.log", mode) as (
        launcher,
        actor,
        release,
        output,
    ):
        probe = OwnedExitProbe(tmp_path, release, mode=mode)
        probe.borrow_stock(launcher=launcher, actor=actor, monkeypatch=monkeypatch)
        lifecycle = EmulatorLifecycle(
            runtime=probe,
            clock=Clock(),
            budgets=ExitBudgets(exit=0.5, before_chord=0.01, poll=0.01),
        )
        try:
            with pytest.raises(ProbeError, match="source-log writer did not settle"):
                probe.run_emulator_lifecycle(lifecycle)
            frozen_path = tmp_path / "emulator-launcher-exit.json"
            frozen_bytes = frozen_path.read_bytes()
            boundary = record(json.loads(frozen_bytes))
            first = record(record(boundary["observations"])["termination_observation"])
            assert first == probe.result["termination_observation"]
            assert record(first["launcher"])["code"] == 0
            supervision = record(first["source_log_supervision"])
            assert supervision["status"] == "abnormal-descendant"
            private = record(
                json.loads(
                    (tmp_path / "duckstation-source-log-private.json").read_bytes()
                )
            )
            log = record(probe.result["source_log_settlement"])
            assert private["settlement"] == log
            assert log["initial_supervision"] == supervision
            assert "renderer" not in probe.result
            assert select.select([output], [], [], 0)[0]
            marker = os.read(output, 128)
            assert marker.startswith(b"orphan ")
            assert os.read(output, 128) == b""
            evidence = assert_direct_abnormal_exit(
                private=private, log=log, marker=marker, code=code
            )
        finally:
            probe.close_process_observers([])
        assert frozen_path.read_bytes() == frozen_bytes
        assert probe.result["source_log_exit_evidence"] == evidence
        retained = selected_probe_evidence(probe.result)
        assert retained["source_log_exit_evidence"] == evidence


@pytest.mark.parametrize(
    "fault", [None, "wrong-child", "extra-child", "pre-chord", "cleanup", "v44"]
)
def test_stock_mapper_exit_is_one_post_chord_wait(fault: str | None) -> None:
    """No wildcard signals, pre-chord reaps, other releases or forced cleanup."""
    proof = {
        "status": "abnormal-descendant",
        "kernel_empty": True,
        "report_eof": True,
        "observed_monotonic": 4.0,
        "supervisor": {"pid": 10, "code": 0},
        "launcher": {"pid": 11, "code": 0},
    }
    reap = {
        "pid": 13,
        "start": 20,
        "observed_ns": 3_000_000_000,
        "phase": "before-exit-report",
        "code": -signal.SIGKILL,
    }
    reaps = [reap]
    evidence = {
        "report_eof": True,
        "latest_status": "abnormal-descendant",
        "malformed": False,
        "abnormal_reaps_limited": False,
        "abnormal_reaps": reaps,
        "chord_started_ns": 2_000_000_000,
        "legacy_mapper_before_chord": {
            "status": "observed",
            "pid": 13,
            "start": 20,
            "script": [1, 2],
            "executable": [1, 3],
        },
    }
    if fault == "wrong-child":
        reap["start"] = 21
    elif fault == "extra-child":
        reaps.append({**reap, "pid": 14})
    elif fault == "pre-chord":
        reap["observed_ns"] = 1_000_000_000
    elif fault == "cleanup":
        reap["phase"] = "cleanup"
    assert integration_logs.source_log_exit_admitted(
        proof, mapper_exit=evidence if fault != "v44" else None, emulator_pid=12
    ) is (fault is None)


def assert_direct_abnormal_exit(
    *, private: dict[str, object], log: dict[str, object], marker: bytes, code: int
) -> dict[str, object]:
    """Check the real reap without claiming writer settlement."""
    _, pid, start = marker.split()
    first = record(log["initial_supervision"])
    assert first["kernel_empty"] is True
    assert log["status"] == "failed"
    assert "supervision" not in log
    assert log["writer_settled"] is False
    assert log["read_eof"] is False
    evidence = record(private["source_log_exit_evidence"])
    assert evidence["at_exit"] is None
    assert evidence["reaped"] is None
    assert evidence["latest_status"] == "abnormal-descendant"
    assert evidence["report_eof"] is True
    assert evidence["malformed"] is False
    assert evidence["abnormal_reaps_limited"] is False
    (reaped,) = map(record, sequence(evidence["abnormal_reaps"]))
    assert type(reaped.get("observed_ns")) is int
    assert reaped == {
        "pid": int(pid),
        "start": int(start),
        "executable": None,
        "code": code,
        "phase": "before-exit-report",
        "observed_ns": reaped["observed_ns"],
    }
    return evidence


@pytest.mark.parametrize("mode", ["orphan", "rotate", "signaled", "forced"])
def test_stock_wait_status_does_not_hide_a_live_adopted_writer(
    tmp_path: Path, mode: str
) -> None:
    """EOF and actor exit precede a live orphan's later append or failure."""
    source = tmp_path / "duckstation.log"
    fixture = "orphan" if mode == "forced" else mode
    with (
        supervised_source(source, fixture) as (launcher, actor, release, output),
        source.open("rb") as pinned,
    ):
        os.write(release, b"1")
        assert select.select([output], [], [], 2)[0]
        marker, orphan_pid = os.read(output, 128).split()
        assert marker == b"orphan"
        assert wait_for_stock_status(launcher) == 0
        child = int(orphan_pid)
        parent, start = process_stat(child)
        assert parent == launcher.owner.pid
        assert select.select([output], [], [], 2)[0]
        assert os.read(output, 128) == b""
        payload, active = sample_source(
            descriptor=pinned.fileno(),
            launcher=launcher,
            actor=actor,
            directory=tmp_path,
        )
        assert payload == b"early renderer evidence\n"
        assert active["status"] == "failed"
        assert active["read_eof"] is False
        assert active["writers"] == []
        frozen = record(active["supervision"])
        assert frozen["status"] == "unsettled"
        assert frozen["kernel_empty"] is False

        wait_for_adopted_exit_sample(launcher)
        if mode == "forced":
            assert launcher.stop()
        else:
            os.write(release, b"2")
            assert launcher.owner.wait(timeout=2) == 0
        payload, complete = sample_source(
            descriptor=pinned.fileno(),
            launcher=launcher,
            actor=actor,
            directory=tmp_path,
        )
        assert launcher.poll() == 0
        proof = record(complete["supervision"])
        assert proof["kernel_empty"] is True
        assert proof["report_eof"] is True
        assert_adopted_exit_evidence(
            launcher=launcher,
            orphan=ProcessIdentity(child, start),
            cleanup=mode == "forced",
            code=-signal.SIGTERM if mode in ("signaled", "forced") else 0,
        )
        assert frozen["kernel_empty"] is False
        if mode in {"signaled", "forced"}:
            assert proof["status"] == (
                "forced" if mode == "forced" else "abnormal-descendant"
            )
            assert complete["read_eof"] is False
        elif mode == "rotate":
            assert complete["status"] == "passed"
            assert complete["writer_files_observed"] == 2
            assert payload == b"early renderer evidence\n"
            assert source.read_bytes() == b"rotated renderer evidence\n"
        else:
            assert complete["status"] == "passed"
            assert payload == b"early renderer evidence\nsettled renderer evidence\n"


def test_unsettled_exit_evidence_refuses_candidate_overflow(tmp_path: Path) -> None:
    """A bounded locator sample never promotes a partial list to settlement."""
    with supervised_source(tmp_path / "log", "crowded") as (launcher, _, release, _):
        os.write(release, b"1")
        assert wait_for_stock_status(launcher) == 0
        frozen = launcher.observation()
        assert frozen["status"] == "unsettled"
        assert launcher.stop()
        evidence = launcher.exit_evidence()
        observed = record(evidence["at_exit"])
        assert observed["coverage"] == "limited"
        assert observed["children"] == []
        assert evidence["reaped"] == []
        assert evidence["abnormal_reaps_limited"] is True
        reaps = tuple(map(record, sequence(evidence["abnormal_reaps"])))
        assert len(reaps) == 4
        assert all(
            reap["phase"] == "cleanup" and reap["code"] == -signal.SIGTERM
            for reap in reaps
        )
        assert frozen["kernel_empty"] is False
        probe = EmulatorProbe(tmp_path, case="psx-duckstation", roms_view=tmp_path)
        probe.launcher = launcher
        failures: list[str] = []
        probe.close_process_observers(failures)
        assert failures == []
        assert probe.result["source_log_exit_evidence"] == evidence


def test_unreadable_original_writer_retains_sample_and_acquisition_failure(
    tmp_path: Path,
) -> None:
    """A real nondumpable admitted emulator is not treated as finished."""
    source = tmp_path / "duckstation.log"
    with supervised_source(source, "private") as (launcher, actor, release, _):
        with source.open("rb") as stream:
            payload, state = sample_source(
                descriptor=stream.fileno(),
                launcher=launcher,
                actor=actor,
                directory=tmp_path,
            )
        assert payload == b"early renderer evidence\n"
        assert state["status"] == "failed"
        assert state["coverage"] == "unavailable"
        failure = record(state["acquisition_error"])
        assert failure["class"] == "PermissionError"
        assert failure["errno"] == errno.EACCES
        os.write(release, b"1")


@pytest.mark.parametrize("code", [0, 37, -signal.SIGTERM])
def test_supervisor_preserves_stock_argv_environment_identity_and_wait_status(
    tmp_path: Path, code: int
) -> None:
    """Kernel env, credentials, cwd and argv are unaffected by the extra parent."""
    command = [
        sys.executable,
        str(HELPERS / "runtime_evidence_child.py"),
        "stock-identity",
        str(code),
        "--opaque",
        "spaces stay",
    ]
    environment = {"LC_ALL": "C", "TEST_OPAQUE": "space stays", "PYTHONUTF8": "0"}
    with (
        (tmp_path / "stock").open("w+b") as direct,
        (tmp_path / "supervised").open("w+b") as nested,
    ):
        stock = subprocess.run(  # noqa: S603 - maintained fixture argv.
            command, env=environment, stdout=direct, check=False
        )
        launcher = SourceLogLauncher.start(
            command=command, stdout=nested, env=environment
        )
        try:
            assert launcher.owner.wait(timeout=2) == 0
            direct.seek(0)
            nested.seek(0)
            original = direct.read()
            assert nested.read() == original
            # The interpreter may open its own files. Neither private
            # supervisor descriptor should be among the identical FD lists.
            assert b"memfd:stock-launch-environment" not in original
            assert b"socket:[" not in original
            assert launcher.poll() == stock.returncode == code
            proof = launcher.observation()
            assert (
                record(proof["launcher"])["pid"] != record(proof["supervisor"])["pid"]
            )
        finally:
            launcher.stop()
            launcher.close()


def test_failed_exec_and_lost_supervisor_are_not_natural_settlement(
    tmp_path: Path,
) -> None:
    """Exec failure keeps its errno, and supervisor death is not the stock status."""
    launcher = SourceLogLauncher.start(
        command=[str(tmp_path / "absent")], stdout=subprocess.DEVNULL, env=None
    )
    try:
        assert launcher.owner.wait(timeout=2) != 0
        proof = launcher.observation()
        assert proof["status"] == "failed"
        assert proof["errno"] == errno.ENOENT
        assert launcher.poll() is None
    finally:
        launcher.close()

    previous = ctypes.c_int()
    assert LIBC.prctl(37, ctypes.byref(previous), 0, 0, 0) == 0
    assert LIBC.prctl(36, 1, 0, 0, 0) == 0
    try:
        with supervised_source(tmp_path / "duckstation.log", "ordinary") as (
            launcher,
            actor,
            release,
            _,
        ):
            launcher.owner.kill()
            assert launcher.owner.wait(timeout=2) == -signal.SIGKILL
            try:
                proof = launcher.observation()
                assert proof["status"] == "lost"
                assert launcher.poll() is None
            finally:
                os.write(release, b"1")
                assert launcher.pidfd is not None
                assert select.select([actor.fd, launcher.pidfd], [], [], 2)[0]
                assert select.select([launcher.pidfd], [], [], 2)[0]
                os.waitpid(launcher.pid, 0)
    finally:
        assert LIBC.prctl(36, previous.value, 0, 0, 0) == 0


def test_lost_completion_keeps_original_unsettled_exit(tmp_path: Path) -> None:
    """Losing the original reaper after stock exit is not a transient helper exit."""
    previous = ctypes.c_int()
    assert LIBC.prctl(37, ctypes.byref(previous), 0, 0, 0) == 0
    assert LIBC.prctl(36, 1, 0, 0, 0) == 0
    try:
        with supervised_source(tmp_path / "log", "orphan") as (
            launcher,
            _,
            release,
            output,
        ):
            os.write(release, b"1")
            assert select.select([output], [], [], 2)[0]
            marker, pid = os.read(output, 128).split()
            assert marker == b"orphan"
            orphan = OwnedProcess(int(pid))
            try:
                assert wait_for_stock_status(launcher) == 0
                wait_for_adopted_exit_sample(launcher)
                launcher.owner.kill()
                assert launcher.owner.wait(timeout=2) == -signal.SIGKILL
                evidence = launcher.exit_evidence()
                assert evidence["latest_status"] == "lost"
                assert evidence["report_eof"] is True
                assert evidence["reaped"] is None
                assert evidence["at_exit"] is not None
                assert launcher.poll() == 0
                assert launcher.observation()["kernel_empty"] is False
            finally:
                os.write(release, b"2")
                assert select.select([orphan.fd], [], [], 2)[0]
                os.waitpid(orphan.pid, 0)
                orphan.close()
    finally:
        assert LIBC.prctl(36, previous.value, 0, 0, 0) == 0


@pytest.mark.parametrize(
    "damage", ["none", "replaced", "malformed", "partial", "late", "time-splice"]
)
def test_host_refuses_invalid_settlement_from_a_real_stock_launch(
    tmp_path: Path, damage: str
) -> None:
    """Retention rechecks actors, receipt completeness, types and deadline."""
    source = tmp_path / "duckstation.log"
    with supervised_source(source, "ordinary") as (launcher, actor, release, _):
        with source.open("rb") as stream:
            os.write(release, b"1")
            assert launcher.owner.wait(timeout=2) == 0
            _, log = sample_source(
                descriptor=stream.fileno(),
                launcher=launcher,
                actor=actor,
                directory=tmp_path,
            )
        assert log["status"] == "passed"
        proof = record(log["supervision"])
        log["supervision"] = proof
        first = dict(proof)
        assert launcher.identity is not None
        now = time.monotonic()
        mount = {"mount_id": "1", "capacity_bytes": 4096, "available_bytes": 2048}
        log.update(mount)
        log.update(
            rotated_logs="same-filesystem",
            completed_monotonic=now,
            initial_supervision=first,
            exit_deadline=now + 1,
        )
        report: dict[str, object] = {
            "source_log_settlement": log,
            "source_log_containment": mount,
            "source_log_supervision": first,
            "termination_observation": {
                "observed_monotonic": now,
                "source_log_supervision": first,
                "emulator": {"pid": actor.pid, "start": actor.start, "live": False},
                "launcher": {
                    "pid": launcher.pid,
                    "start": launcher.identity.start,
                    "code": 0,
                },
            },
            "launcher_operation": {
                "status": "returned",
                "process_coverage": "observed",
                "pid": launcher.pid,
                "start": launcher.identity.start,
                "supervisor": {
                    "pid": launcher.owner.pid,
                    "start": launcher.owner_start,
                },
            },
            "transition": {
                "emulator": {"pid": actor.pid, "start": actor.start},
                "exit_deadline": now + 1,
            },
        }
        if damage == "none":
            admit_source_log_settlement(report)
            return
        if damage == "replaced":
            proof["launcher"] = {**record(proof["launcher"]), "pid": launcher.owner.pid}
        elif damage == "malformed":
            proof["kernel_empty"] = 1
        elif damage == "partial":
            del proof["report_eof"]
        elif damage == "time-splice":
            first.update(status="unsettled", kernel_empty=False, report_eof=False)
        else:
            log["exit_deadline"] = now
        with pytest.raises(NativeError, match="lacks timely proof"):
            admit_source_log_settlement(report)


def test_actual_launch_retains_early_child_refusal_and_precreation_operation(
    tmp_path: Path,
    pytestconfig: pytest.Config,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real launch owner retains an exec-time refusal without native actors."""
    roms = tmp_path / "roms"
    (roms / "nes").mkdir(parents=True)
    (roms / "nes/case.nes").write_bytes(b"synthetic local fixture")
    probe = EmulatorProbe(
        directory=tmp_path,
        roms_view=roms,
        reproduction=tmp_path / "absent-request.json",
        catalog_path=pytestconfig.rootpath
        / "tests/assets/media/stock-es_systems-v44.cfg",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    # Python rejects the real stock launcher's options immediately. This
    # exercises the owned launch/reader boundary, not stock launch acceptance.
    monkeypatch.setattr(
        StockContract, "launcher", property(lambda _self: sys.executable)
    )
    assert probe.select()
    failures: list[str] = []
    try:
        probe.launch(())
        child = probe.active_launcher()
        assert isinstance(child, subprocess.Popen)
        assert child.wait(timeout=2) != 0
        assert probe.launcher_output is not None
        payload = probe.launcher_output.read_complete(timeout=1)
        assert payload is not None
        assert b"Unknown option" in payload
        entered = record(
            json.loads((tmp_path / "stock-launcher-operation.json").read_bytes())
        )
        assert entered["status"] == "entered"
        assert "pid" not in entered
        operation = record(probe.result["launcher_operation"])
        assert operation["pid"] == child.pid
        assert operation["process_coverage"] in ("observed", "missed")
        state = probe.launcher_output.observation()
        reader_started = state["reader_started_monotonic"]
        operation_started = entered["started_monotonic"]
        assert isinstance(reader_started, float)
        assert isinstance(operation_started, float)
        assert reader_started <= operation_started
        probe.observe_launch_failure(child.returncode)
        probe.retain_launcher_output()
    finally:
        probe.stop_owned_processes(failures)
        probe.close_process_observers(failures)
    assert failures == []
    retained = record(
        json.loads((tmp_path / "launcher-output-private.json").read_bytes())
    )
    assert retained["launcher"] == {
        "pid": child.pid,
        "start": probe.launcher_start,
        "returncode": child.returncode,
    }
    assert base64.b64decode(str(retained["stdout_base64"])) == payload


class LauncherOnlyProbe(SelectionOnlyProbe):
    """Use the real media and launch path without a native display or device."""

    @override
    def permission(self) -> None:
        """A local fixture owns its child and cannot generate native input."""

    @override
    def run(self) -> None:
        """Execute the actual launch operation with one local stock-shaped child."""
        assert self.select()
        fixture = HELPERS / "runtime_evidence_child.py"
        self.integrity.stock_paths = [fixture]
        self.integrity.stock_baseline = {str(fixture): fixture.read_bytes()}
        self.integrity.stock_evidence = {"unchanged": False}
        self.integrity.result["stock_integrity"] = self.integrity.stock_evidence
        self.launch(())


def run_lookup_child(
    *,
    directory: Path,
    selection: ImageSelection,
    mode: str,
    monkeypatch: pytest.MonkeyPatch,
    case: str = "nes-fceumm",
) -> dict[str, object]:
    """Collect real process evidence while replacing only native prerequisites."""
    directory.mkdir(mode=0o700)
    roms = directory / "roms"
    relative = "nes/case.nes" if case == "nes-fceumm" else "mrboom/MrBoom.libretro"
    media = roms / relative
    media.parent.mkdir(parents=True)
    media.write_bytes(b"synthetic local fixture")
    if case == "mrboom-mrboom":
        stock_root = directory / "stock"
        stock_media = stock_root / MRBOOM_CONTENT.lstrip("/")
        stock_media.parent.mkdir(parents=True)
        stock_media.write_bytes(media.read_bytes())
        monkeypatch.setattr(
            emulator_probe,
            "select_stock_mrboom",
            partial(select_stock_mrboom, stock_root=stock_root),
        )
    spawn = subprocess.Popen

    def launcher(
        arguments: Sequence[str],
        *,
        stdout: int,
        stderr: int,
        env: Mapping[str, str] | None,
    ) -> subprocess.Popen[bytes]:
        return spawn(
            [
                sys.executable,
                str(HELPERS / "runtime_evidence_child.py"),
                "lookup-refusal",
                selection.release,
                mode,
                "/userdata/roms/" + relative,
                *arguments,
            ],
            stdout=stdout,
            stderr=stderr,
            env=env,
        )

    with monkeypatch.context() as sandbox:
        sandbox.setattr(subprocess, "Popen", launcher)
        if mode == "cleanup":
            sandbox.setattr(
                emulator_probe, "ExitBudgets", partial(ExitBudgets, startup=1)
            )
        probe = LauncherOnlyProbe(
            directory=directory,
            control="launcher-error",
            roms_view=roms,
            reproduction=directory / "absent-request.json",
            catalog_path=Path("tests/assets/media")
            / StockContract(selection).catalog_asset,
            case=case,
            image_selection=selection,
        )
        assert execute_probe(probe) == 1
    return record(json.loads((directory / "emulator-probe.json").read_bytes()))


@pytest.mark.parametrize(
    ("mode", "release", "code"),
    [
        ("refused", "43.1", 250),
        ("refused", "44", 203),
        ("zero", "44", 0),
        ("signal", "44", -signal.SIGTERM),
        ("unrelated", "44", 203),
        ("echo", "44", 203),
        ("wrong-code", "44", 17),
        ("clipped", "44", 203),
        ("fallback", "44", 0),
        ("cleanup", "44", None),
    ],
)
def test_launcher_refusal_needs_original_exit_and_complete_output_before_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    release: str,
    code: int | None,
) -> None:
    """Neither a matching line nor the exit code alone proves a stock refusal."""
    selection = (
        ImageSelection("43.1", "generic", "xwayland-openbox")
        if release == "43.1"
        else ImageSelection("44", "v3", "stock-labwc")
    )
    directory = tmp_path / "producer"
    report = run_lookup_child(
        directory=directory, selection=selection, mode=mode, monkeypatch=monkeypatch
    )
    retained = record(
        json.loads((directory / "launcher-output-private.json").read_bytes())
    )
    launcher = record(retained["launcher"])
    assert launcher["returncode"] == code
    assert launcher["start"] == record(report["launcher_operation"])["start"]
    output = base64.b64decode(str(retained["stdout_base64"]), validate=True)
    if mode == "fallback":
        assert output == b"Fallback game ran\n"
    else:
        assert output.startswith(b"unclassified stdout \x00\xff\n")
    assert ("expected_refusal" in report) is (mode == "refused")
    assert "transition" not in report
    if mode == "refused":
        assert retained["stdout_eof"] is retained["stderr_eof"] is True
        assert (directory / "emulator-launcher-exit.json").is_file()
        assert record(report["cleanup"])["status"] == "passed"
    elif mode == "cleanup":
        after = record(
            json.loads(
                (directory / "launcher-output-settled-private.json").read_bytes()
            )
        )
        assert record(after["launcher"])["returncode"] == 203
        assert retained["stdout_eof"] is False


class LookupEvidenceWorld(World):
    """Return only the real child's files at the host collection boundary."""

    def __init__(self, clock: FakeClock, producer: Path) -> None:
        """Return the evidence from the supplied owned fixture directory."""
        super().__init__(clock)
        self.producer: Path = producer

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Model collection transport without fabricating process evidence."""
        assert value["action"] == "collect"
        assert timeout > 0
        return {
            "files": {
                path.name: base64.b64encode(path.read_bytes()).decode("ascii")
                for path in (
                    self.producer / str(name) for name in sequence(value["files"])
                )
                if path.is_file()
            },
        }


@pytest.mark.parametrize("foreign_report", [False, True])
def test_host_keeps_only_the_selected_early_replay_refusal_as_primary(
    tmp_path: Path, *, foreign_report: bool
) -> None:
    """Prefer the producer's cause and retain the host diagnostic separately."""
    producer = tmp_path / "producer"
    producer.mkdir(mode=0o700)
    request: dict[str, object] = {
        "schema": 1,
        "system": "nes",
        "entry": "../private.nes",
    }
    reproduction = producer / "requested.json"
    publish_json(reproduction, request)
    definition = get_case("nes/fceumm")
    probe = SelectionOnlyProbe(
        directory=producer,
        reproduction=reproduction,
        reproduce_required=True,
        case=definition.legacy_name,
        catalog_path=Path("tests/assets/media/stock-es_systems-v43.1.cfg"),
    )
    assert execute_probe(probe) == 1
    report_path = producer / "emulator-probe.json"
    report = record(json.loads(report_path.read_bytes()))
    if foreign_report:
        report["case"] = "snes-snes9x"
        report_path.write_text(json.dumps(report), encoding="utf-8")
    settings = replace(
        config(),
        selectors=(definition.id,),
        case_selections={definition.id: request},
    )
    clock = FakeClock()
    run_id = "3" * 32
    host_failure: dict[str, object] = {"operation": "collect", "class": "NativeError"}
    with Artifacts(tmp_path / "evidence", run_id) as artifacts:
        coordinator = Coordinator(
            settings, LookupEvidenceWorld(clock, producer), clock, artifacts, run_id
        )
        case = NativeCase(
            name=definition.legacy_name,
            case_id="fixture",
            canonical_id=definition.id,
            token=run_id,
            payload={},
            runner={},
            original_failure=host_failure,
        )
        assert coordinator.collect(case, clock.now() + 2)
        # Re-collection must not append the same host cause again.
        assert coordinator.collect(case, clock.now() + 2)
        retained = record(
            json.loads(
                (artifacts.path / (case.name + "-emulator-probe.json")).read_bytes()
            )
        )
        assert retained["original_failure"] == report["original_failure"]
        if foreign_report:
            assert case.original_failure == host_failure
            assert case.diagnostic_failures == []
        else:
            assert case.original_failure == retained["original_failure"]
            assert case.diagnostic_failures == [host_failure]


def publish_pre_chord_fixture(
    producer: Path, definition: CaseDefinition, selection: ImageSelection
) -> None:
    """Model the exact retained refuse-before-chord route with private source bytes."""
    producer.mkdir(mode=0o700)
    actor = {"pid": 19, "start": 200}
    pre_chord = definition.control == "pre-chord-death"
    boundary = "before-chord" if pre_chord else "readiness"
    condition = (
        "Launcher exited before native chord"
        if pre_chord
        else "Emulator transition deadline expired"
    )
    mount: dict[str, object] = {
        "filesystem": "tmpfs",
        "capacity_bytes": 64 * 1024**2,
        "available_bytes": 64 * 1024**2,
        "mount_id": "50",
        "uid": 1000,
        "gid": 1000,
        "writer_directory": "/userdata/system/configs/duckstation",
        "resolved_directory": "/home/retro/.native-source-logs/duckstation",
        "rotated_logs": "same-filesystem",
    }
    rechecked = {**mount, "available_bytes": 64 * 1024**2 - 4096}
    sample = b"Original private DuckStation bytes\xff\n"
    source_settlement = {
        "status": "failed",
        "writer_settled": False,
        "read_eof": False,
        "exit_deadline": None,
        "initial_supervision": None,
        "partial_containment": rechecked,
    }
    probe: dict[str, object] = {
        "case": definition.legacy_name,
        "image_selection": selection.record(),
        "backend": "duckstation",
        "status": "failed",
        "negative_control": definition.control,
        "intentional_fault": {
            "boundary": boundary,
            "control": definition.control,
            "applied": True,
            **actor,
        },
        "expected_refusal": {
            "boundary": boundary,
            "control": definition.control,
            "status": "observed",
            "condition": condition,
        },
        "original_failure": {
            "class": "TransitionError",
            "message": condition,
            "operation": "emulator-startup",
        },
        "readiness_observation": {
            "emulator": actor,
            "core_loaded": True,
            "forced_teardown": pre_chord,
        },
        "source_log_containment": mount,
        "source_log_settlement": source_settlement,
        "cleanup": {"status": "passed", "forced_emulator_teardown": True, "errors": []},
        "stock_integrity": {"unchanged": True},
    }
    source: dict[str, object] = {
        "schema": 1,
        **actor,
        "sample_bytes": len(sample),
        "sample_truncated": False,
        "stdout_base64": base64.b64encode(sample).decode(),
        "settlement": source_settlement,
    }
    publish_json(producer / "emulator-probe.json", probe)
    publish_json(producer / "duckstation-source-log-private.json", source)
    publish_json(producer / "source-log-containment.json", mount)
    publish_json(producer / "duckstation-provider-actor.json", {"actor": actor})
    publish_json(producer / "stock-launcher-operation.json", {"status": "entered"})
    (producer / "selected.log").write_bytes(b"Expected pre-chord refusal\n")


def pre_chord_case_row(
    directory: Path,
    case: NativeCase,
    native_config: NativeConfig,
    definition: CaseDefinition,
) -> dict[str, object]:
    """Bind the transferred originals to the common reducer's owned case context."""
    selection = native_config.image_selection
    declaration = definition.record(selection)
    origin = {
        "case_id": definition.id,
        "image": native_config.image,
        "build_id": native_config.build_id,
    }
    declared_context: dict[str, object] = {
        **origin,
        "contract_version": definition.contract_version,
        "selection": selection.record(),
        "declaration": declaration,
        "debug": native_config.debug,
    }
    publish_json(directory / "case-context.json", declared_context)
    publish_json(
        directory / "case-observations.json",
        {
            **origin,
            "schema": 1,
            "resource_case_id": case.case_id,
            "token": case.token,
            "configuration": native_config.context_record(),
            "payload": {},
            "runner": {},
            "pin": {},
            "container_id": "fixture",
            "lobby_id": "fixture",
        },
    )
    publish_json(
        directory / "integration-manifest.json",
        {"version": 1, "selection": selection.record(), "cases": [declaration]},
    )
    files = {
        key.removeprefix(case.name + "-"): filename
        for key, filename in case.captures.items()
    }
    files.update(
        {
            "case-context.json": "case-context.json",
            "case-observations.json": "case-observations.json",
            "integration-manifest.json": "integration-manifest.json",
        }
    )
    return {
        **declared_context,
        "behavior": "passed",
        "cleanup": {
            "status": "passed",
            "errors": [],
            "state_removed": True,
            "container_absent": True,
            "lobby_absent": True,
            "startup_resolved": True,
        },
        "reached_stages": list(definition.successful_stages()),
        "process_settlement": dict.fromkeys(
            (
                "payload_received",
                "exit_observed",
                "stdout_eof",
                "stderr_eof",
                "settled",
            ),
            True,
        ),
        "evidence": {"files": files},
    }


def damage_pre_chord_receipts(private: Path, probe: Path, damage: str) -> None:
    """Change the selected observation without changing unrelated prerequisites."""
    mount_changes: dict[str, tuple[tuple[str, ...], object]] = {
        "missing-recheck": (("partial_containment",), MISSING_OBSERVATION),
        "different-mount": (("partial_containment", "mount_id"), "51"),
        "exhausted": (("partial_containment", "available_bytes"), 0),
    }
    mount_change = mount_changes.get(damage)
    if mount_change is not None:
        path, value = mount_change
        for receipt, log in ((private, "settlement"), (probe, "source_log_settlement")):
            facts = record(json.loads(receipt.read_bytes()))
            alter_observations(facts, {(log, *path): value})
            receipt.write_bytes(json.dumps(facts).encode())
        return
    receipt_changes: dict[str, tuple[Path, str, object]] = {
        "wrong-actor": (private, "pid", 20),
        "bad-sample": (private, "stdout_base64", "AAAA"),
        "unobserved": (probe, "expected_refusal", MISSING_OBSERVATION),
        "terminal": (probe, "transition", {"same_emulator_exited": True}),
    }
    receipt, name, value = receipt_changes[damage]
    facts = record(json.loads(receipt.read_bytes()))
    alter_observations(facts, {(name,): value})
    receipt.write_bytes(json.dumps(facts).encode())


@pytest.mark.parametrize("control", ["pre-chord-death", "withhold-readiness"])
@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "missing-partial",
        "missing-recheck",
        "different-mount",
        "exhausted",
        "wrong-actor",
        "bad-sample",
        "unobserved",
        "terminal",
        "bad-cleanup",
        "outside",
    ],
)
def test_live_and_saved_pre_chord_refusal_admit_only_original_partial_log(
    tmp_path: Path, damage: str, control: str
) -> None:
    """The common reducer accepts a checked partial sample, not a terminal pass."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    definition = get_case(f"duckstation/vulkan/refusal/{control}")
    native_config = replace(
        config(),
        selectors=(definition.id,),
        image_selection=selection,
        negative_control=definition.control,
        debug="0",
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
    )
    producer = tmp_path / "producer"
    publish_pre_chord_fixture(producer, definition, selection)
    clock = FakeClock()
    artifacts = Artifacts(tmp_path / "evidence", "2" * 32)
    try:
        coordinator = Coordinator(
            native_config,
            LookupEvidenceWorld(clock, producer),
            clock,
            artifacts,
            "2" * 32,
        )
        coordinator.active_definition = definition
        case = NativeCase(
            name=definition.legacy_name,
            canonical_id=definition.id,
            case_id="fixture",
            token=coordinator.run_id,
            payload={},
            runner={},
        )
        assert not coordinator.collect(case, clock.now() + 2)
        coordinator.validate_report(case)
        row = pre_chord_case_row(artifacts.path, case, native_config, definition)
        reduced = reduce_case(
            definition, row, selection=selection, directory=artifacts.path
        )
        assert reduced["status"] == reduced["diagnostics"] == "passed", reduced
        evidence = record(reduced["evidence"])
        files = record(evidence["files"])
        partial_name = "duckstation-source-log-private.json"
        private = artifacts.path / text(files[partial_name])
        raw = private.read_bytes()
        assert raw == (producer / partial_name).read_bytes()
        encoded_sample = text(record(json.loads(raw))["stdout_base64"])
        assert encoded_sample not in json.dumps(reduced)
        if damage == "none":
            return
        if damage == "missing-partial":
            private.unlink()
        elif damage == "outside":
            files[partial_name] = str(producer / partial_name)
            reduced["evidence"] = {**evidence, "files": files}
        elif damage == "bad-cleanup":
            reduced["cleanup"] = {**record(reduced["cleanup"]), "state_removed": False}
        else:
            damage_pre_chord_receipts(
                private, artifacts.path / text(files["emulator-probe.json"]), damage
            )
        reopened = reduce_case(
            definition, reduced, selection=selection, directory=artifacts.path
        )
        assert reopened["status"] == reopened["diagnostics"] == "failed"
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    ("damage_file", "field", "replacement"),
    [
        ("launcher-output-private.json", "stdout_eof", False),
        ("launcher-output-private.json", "settlement_observation", True),
        ("launcher-output-private.json", "stdout_base64", "AAAA"),
        (
            "emulator-launcher-exit.json",
            "launcher",
            {"pid": 1, "start": 1, "code": 203},
        ),
        ("emulator-launcher-exit.json", "emulator", {"pid": 9, "start": 1}),
        ("emulator-cleanup-start.json", "observed", 1),
        ("selection.json", "identity", "0" * 32),
    ],
)
def test_live_and_saved_launcher_refusal_reopen_original_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    damage_file: str,
    field: str,
    replacement: object,
) -> None:
    """Accept pre-game MrBoom without a gameStop; reject spliced original proof."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    definition = get_case("mrboom/wayland/refusal/launcher-error")
    producer = tmp_path / "producer"
    run_lookup_child(
        directory=producer,
        selection=selection,
        mode="refused",
        monkeypatch=monkeypatch,
        case=definition.legacy_name,
    )
    native_config = replace(
        config(),
        roots=None,
        selectors=(definition.id,),
        image_selection=selection,
        negative_control=definition.control,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
    )
    clock = FakeClock()
    artifacts = Artifacts(tmp_path / "evidence", "2" * 32)
    try:
        coordinator = Coordinator(
            config=native_config,
            transport=LookupEvidenceWorld(clock, producer),
            clock=clock,
            artifacts=artifacts,
            run_id="2" * 32,
        )
        case = NativeCase(
            name=definition.legacy_name,
            case_id="fixture",
            token=coordinator.run_id,
            payload={},
            runner={},
            pin={},
            container_id="fixture",
            lobby_id="fixture",
            canonical_id=definition.id,
            evidence_directory=artifacts.path,
        )
        assert coordinator.collect(case, deadline=clock.now() + 2)
        coordinator.validate_report(case)
        probe_name = case.captures[case.name + "-emulator-probe.json"]
        probe = record(json.loads((artifacts.path / probe_name).read_bytes()))
        publish_json(
            artifacts.path / "case-observations.json",
            {
                "schema": 1,
                "case_id": definition.id,
                "resource_case_id": "fixture",
                "token": case.token,
                "configuration": native_config.context_record(),
                "payload": {},
                "runner": {},
                "pin": {},
                "container_id": "fixture",
                "lobby_id": "fixture",
            },
        )
        row = {
            "image": native_config.image,
            "build_id": native_config.build_id,
            "selection": selection.record(),
            "cleanup": {"status": "passed"},
            "evidence": {
                "files": {
                    key.removeprefix(case.name + "-"): name
                    for key, name in case.captures.items()
                },
            },
        }
        validate_retained_probe(
            definition=definition, row=row, probe=probe, directory=artifacts.path
        )
        damaged = artifacts.path / case.captures[case.name + "-" + damage_file]
        changed = record(json.loads(damaged.read_bytes()))
        changed[field] = replacement
        damaged.write_text(json.dumps(changed), encoding="utf-8")
        with pytest.raises(NativeError, match="Stock launcher refusal"):
            coordinator.validate_report(case)
        with pytest.raises(NativeError, match="Stock launcher refusal"):
            validate_retained_probe(
                definition=definition, row=row, probe=probe, directory=artifacts.path
            )
    finally:
        artifacts.close()


class MetadataOnlyProbe(SelectionOnlyProbe):
    """Exercise the installed metadata producer without allocating a game."""

    def run(self) -> None:
        """Reach backend classification through the real probe producer."""
        self.boundary = "backend-metadata"
        self.record_backend_identity()


def test_unclassified_metadata_bytes_survive_actual_failed_probe_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A parser refusal cannot erase nontext bytes from either owned stream."""
    stdout_bytes = b"unrecognized version record\x00\xff\n"
    stderr_bytes = b"unmatched loader diagnosis\xff\x00\n"
    native_spawn = subprocess.Popen

    def spawn(
        _arguments: Sequence[str],
        *,
        stdout: int,
        stderr: int,
        env: Mapping[str, str] | None = None,
    ) -> subprocess.Popen[bytes]:
        return native_spawn(
            [
                sys.executable,
                str(HELPERS / "runtime_evidence_child.py"),
                "metadata",
                stdout_bytes.hex(),
                stderr_bytes.hex(),
                "1",
            ],
            stdout=stdout,
            stderr=stderr,
            env=env,
        )

    monkeypatch.setattr(subprocess, "Popen", spawn)
    probe = MetadataOnlyProbe(directory=tmp_path, case="psx-duckstation")
    assert execute_probe(probe) == 1
    raw = record(json.loads((tmp_path / "emulator-probe.json").read_bytes()))
    assert raw["status"] == "failed"
    assert record(raw["original_failure"])["class"] == "ProbeError"
    assert "backend_identity" not in raw
    retained = record(
        json.loads((tmp_path / "duckstation-metadata-private.json").read_bytes())
    )
    assert base64.b64decode(str(retained["stdout_base64"])) == stdout_bytes
    assert base64.b64decode(str(retained["stderr_base64"])) == stderr_bytes
    assert retained["returncode"] == 1
    assert retained["exit_observed"] is True
    assert retained["stdout_eof"] is True
    assert retained["stderr_eof"] is True
    assert selected_probe_evidence(raw)["original_failure"] == raw["original_failure"]
