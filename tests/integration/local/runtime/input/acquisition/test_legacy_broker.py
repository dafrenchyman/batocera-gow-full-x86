"""Exercise owned input acquisition with real descriptors and confined metadata.

Kernel ioctl, pidfd_getfd, device creation and classifier execution are explicit
external boundaries. These tests do not qualify uinput or stock/native consumers.
"""

import errno
import os
import select
import shutil
import signal
import socket
import subprocess
import sys
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest

import batocera_gow.runtime.input.child_process as input_child_process
import batocera_gow.runtime.input.legacy as input_legacy
import batocera_gow.runtime.input.packets as input_packets
import batocera_gow.runtime.input.process_pins as input_process_pins
import batocera_gow.runtime.input.sources as input_sources
from batocera_gow.runtime.diagnostics.input.transport.diagnostic import (
    TransportDiagnostic,
)
from tests.integration.local.runtime.input.acquisition.fixtures import (
    AcquisitionEnvironment,
    acknowledged_final,
    assert_closed,
    legacy_fault_children,
)
from tests.integration.local.runtime.input.acquisition.process_fixtures import (
    bounded_child,
)


def test_legacy_broker_publishes_owned_shortcut_and_revokes_before_closing(
    acquisition: AcquisitionEnvironment,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep discovering admitted sources past an unreadable candidate."""
    acquisition.keyboard_codes = (139,)

    def application(
        process: input_process_pins.OwnedProcess, uid: int, gid: int
    ) -> None:
        """Model only the appliance credential boundary absent on this test host."""
        assert process.valid()
        assert uid == os.getuid()
        assert gid == os.getgid()

    monkeypatch.setattr(input_legacy, "verify_application", application)
    owner = input_legacy.Broker(
        ["fixture-legacy-session"],
        (os.getuid(), os.getgid()),
        input_child_process.start_process,
        lambda: 0.0,
        lambda _seconds: None,
    )
    directory = Path(f"/proc/{acquisition.process.pid}/fd")
    candidate = directory / str(acquisition.creator)
    denied = directory / "0"
    stat_path, list_directory = Path.stat, Path.iterdir

    def metadata(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == denied:
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), path)
        return stat_path(path, follow_symlinks=follow_symlinks)

    def entries(path: Path) -> Iterator[Path]:
        return iter((denied, candidate)) if path == directory else list_directory(path)

    monkeypatch.setattr(Path, "stat", metadata)
    monkeypatch.setattr(Path, "iterdir", entries)
    source: input_sources.Source | None = None
    try:
        owner.discover_process(acquisition.process, Path(os.devnull).stat().st_rdev)
        source = owner.sources["input7"]
        assert source.reader is not None
        assert source.creator is not None
        transferred = [source.reader, source.creator]
        record = acquisition.records / "c13:73"
        assert record.read_bytes() == b"E:ID_INPUT=1\nE:ID_INPUT_KEY=1\n"
        assert [event["ACTION"] for event in acquisition.notifications] == ["add"]
        assert source.summary()["role"] == "shortcut"
        assert source.summary()["udev_properties"] == {
            "ID_INPUT": "1",
            "ID_INPUT_KEY": "1",
        }
        boundaries: list[tuple[bool, bool]] = []

        def withdrawing(action: str) -> None:
            assert action == "remove"
            for descriptor in transferred:
                os.fstat(descriptor)
            boundaries.append((acquisition.nodes[0].path.exists(), record.exists()))

        acquisition.on_notification = withdrawing
        owner.revoke("input7")
        assert boundaries == [(True, False)]
        assert not owner.sources
        assert not record.exists()
        assert not acquisition.nodes[0].path.exists()
        assert_closed(transferred)
        assert acquisition.process.valid()
    finally:
        owner.close_sources()


@pytest.mark.parametrize(
    ("route", "actor"),
    [
        ("canonical", "direct"),
        ("canonical", "wrong-command"),
        ("canonical", "nested"),
        ("frontend/full", "direct"),
        ("duckstation/unknown", "direct"),
        ("mrboom/wayland", "direct"),
        ("wrong-version", "direct"),
        ("ordinary", "direct"),
        ("raw", "direct"),
    ],
)
def test_legacy_suite_classification_requires_exact_dispatch_and_owned_probe(
    acquisition: AcquisitionEnvironment,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
    actor: str,
) -> None:
    """Read the real creator's argv and ancestry before advertising the pad."""
    acquisition.label = b"suite controller"
    acquisition.classification = "ID_INPUT=1\nID_INPUT_JOYSTICK=1\n"
    runtime = acquisition.runtime
    entrypoint = str(runtime / "entrypoint.sh")
    probe = runtime / "emulator_probe.py"
    fixture = Path(__file__).parent / "executable_fixtures/acquisition_tree.py"
    shutil.copyfile(fixture, probe)
    case = "duckstation/opengl" if route in ("canonical", "wrong-version") else route
    command = [
        entrypoint,
        "/usr/bin/python3",
        str(runtime / "integration.py"),
        "run",
        case,
        "--manifest-version",
        "0" if route == "wrong-version" else "1",
    ]
    if route == "ordinary":
        command = [entrypoint, str(runtime / "frontend.sh")]
    elif route == "raw":
        command = [entrypoint, "/usr/bin/python3", str(probe)]
    monkeypatch.setattr(input_legacy, "RUNTIME_ROOT", runtime)
    # Appliance UID and capability checks are outside this local process fixture.
    monkeypatch.setattr(input_legacy, "verify_application", lambda *_args: None)
    # A valid case environment alone must never authorize joystick metadata.
    monkeypatch.setenv("GOW_EMULATOR_CASE", "psx-duckstation")
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "duckstation/opengl")
    owner = input_legacy.Broker(
        command=command,
        identity=(os.getuid(), os.getgid()),
        process_factory=input_child_process.start_process,
        monotonic=lambda: 0.0,
        sleep=lambda _seconds: None,
    )
    record = acquisition.records / "c13:73"
    with (
        bounded_child(
            [sys.executable, str(fixture), "suite-session", actor, str(probe)]
        ) as session,
        ExitStack() as cleanup,
    ):
        assert session.stdout is not None
        assert select.select([session.stdout], [], [], 5)[0], "probe did not start"
        pid, descriptor = map(int, session.stdout.readline().split())
        tree = input_process_pins.ProcessTree(session)
        owner.tree = tree
        cleanup.callback(tree.close)
        cleanup.callback(owner.close_sources)
        tree.scan()
        creator = tree.records[pid]
        owner.acquire_source(
            process=creator,
            descriptor=Path(f"/proc/{pid}/fd/{descriptor}"),
            uinput=Path(os.devnull).stat().st_rdev,
        )
        source = owner.sources["input7"]
        assert source.valid()
        if (route, actor) == ("canonical", "direct"):
            assert record.read_bytes() == b"E:ID_INPUT=1\nE:ID_INPUT_JOYSTICK=1\n"
            assert source.summary()["udev_properties"] == {
                "ID_INPUT": "1",
                "ID_INPUT_JOYSTICK": "1",
            }
        else:
            assert "udev_properties" not in source.summary()
            assert not record.exists()
    assert not record.exists()
    assert not acquisition.nodes[0].path.exists()


def test_legacy_loop_withdraws_publication_after_original_creator_exit(
    acquisition: AcquisitionEnvironment, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real creator exit drives production revoke before borrowed pins close."""
    acquisition.keyboard_codes = (139,)
    child = subprocess.Popen(  # noqa: S603 - fixed maintained private-process fixture argv.
        [
            sys.executable,
            str(Path(__file__).parents[1] / "executable_fixtures/wait_for_byte.py"),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    application = subprocess.Popen(  # noqa: S603 - fixed maintained private-process fixture argv.
        [
            sys.executable,
            str(Path(__file__).parents[1] / "executable_fixtures/sleep.py"),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    acquisition.process.close()
    acquisition.process = input_process_pins.OwnedProcess(child.pid)
    owner = input_legacy.Broker(
        ["fixture-legacy-session"],
        (os.getuid(), os.getgid()),
        input_child_process.start_process,
        lambda: 0.0,
        lambda _seconds: setattr(owner, "stopping", True),
    )
    tree = input_process_pins.ProcessTree(application)
    owner.tree = tree
    owner.closing_deadline = 1.0
    monkeypatch.setattr(
        input_packets, "STATUS", acquisition.root / "transport-status.json"
    )
    try:
        source = acquisition.source(publish_shortcuts=True)
        owner.sources[source.sysname] = source
        assert (acquisition.records / "c13:73").is_file()
        assert child.stdin is not None
        child.stdin.close()
        assert child.wait(timeout=3) == 0
        assert not source.valid()
        parent, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with parent, peer:
            assert owner.supervise_loop(application, application, parent) == (
                128 + signal.SIGTERM
            )
        assert not owner.sources
        assert not list(acquisition.records.iterdir())
        assert not acquisition.nodes[0].path.exists()
        assert [event["ACTION"] for event in acquisition.notifications] == [
            "add",
            "remove",
        ]
        assert not input_process_pins.live(acquisition.process.fd)
    finally:
        owner.close_sources()
        tree.close()
        for process in (child, application):
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=3)


@pytest.mark.parametrize(
    ("phase_status", "terminal", "expected_error"),
    [
        pytest.param("terminal-fault", True, None, id="legacy-fault"),
        pytest.param("running", True, None, id="running-terminal"),
        pytest.param("passed", True, None, id="passed-terminal"),
        pytest.param(
            "terminal-fault",
            False,
            "input transport readiness timed out",
            id="nonterminal-fault",
        ),
        pytest.param(
            "failed", True, "input transport readiness timed out", id="failed-terminal"
        ),
        pytest.param(
            "aborted",
            True,
            "input transport readiness timed out",
            id="aborted-terminal",
        ),
        pytest.param(
            "passed",
            False,
            "input transport readiness timed out",
            id="nonterminal-passed",
        ),
        pytest.param(
            "terminal-fault",
            True,
            "input worker closed while application remained running",
            id="worker-closing-bound",
        ),
    ],
)
def test_legacy_diagnostic_withdrawal_preserves_lifecycle_deadlines(
    acquisition: AcquisitionEnvironment,
    monkeypatch: pytest.MonkeyPatch,
    phase_status: str,
    expected_error: str | None,
    *,
    terminal: bool,
) -> None:
    """A real final-creator exit must not restart startup after successful handoff."""
    acquisition.label = b"batocera hotkeys"
    with legacy_fault_children(acquisition) as (creator, application):
        elapsed = 0.0
        phase_calls = 0
        closing_failure = expected_error == (
            "input worker closed while application remained running"
        )

        def sleep(seconds: float) -> None:
            nonlocal elapsed
            elapsed += seconds
            if phase_calls == 2 and not closing_failure:
                application.terminate()
                application.wait(timeout=3)

        owner = input_legacy.Broker(
            ["fixture-legacy-session"],
            (os.getuid(), os.getgid()),
            input_child_process.start_process,
            lambda: elapsed,
            sleep,
        )
        tree = input_process_pins.ProcessTree(application)
        owner.tree = tree
        monkeypatch.setattr(
            input_packets, "STATUS", acquisition.root / "transport-status.json"
        )
        monkeypatch.setattr(owner, "discover", lambda: None)
        try:
            source = acquisition.source(publish_shortcuts=True)
            with acknowledged_final(owner, source, acquisition) as (parent, peer):
                diagnostic = TransportDiagnostic.__new__(TransportDiagnostic)
                diagnostic.status, diagnostic.terminal = "running", False
                owner.diagnostic.transport = diagnostic

                def complete_phase() -> None:
                    """Supply the diagnostic result, retaining real revoke/poll/IPC."""
                    nonlocal elapsed, phase_calls
                    phase_calls += 1
                    if phase_calls == 1:
                        elapsed = 31.0
                        creator.kill()
                        assert creator.wait(timeout=3) == -signal.SIGKILL
                        assert not source.valid()
                        diagnostic.status, diagnostic.terminal = phase_status, terminal
                        if closing_failure:
                            peer.shutdown(socket.SHUT_WR)
                    elif closing_failure and phase_calls == 3:
                        closing_deadline = owner.closing_deadline
                        assert closing_deadline is not None
                        assert closing_deadline == pytest.approx(35.05)
                        elapsed = closing_deadline

                monkeypatch.setattr(owner.diagnostic, "tick", complete_phase)
                # Both real poll targets remain live through the post-revoke
                # deadline check; neither exit shortcut can hide a false timeout.
                if expected_error is None:
                    assert owner.supervise_loop(application, application, parent) == (
                        -signal.SIGTERM
                    )
                else:
                    with pytest.raises(RuntimeError, match=expected_error):
                        owner.supervise_loop(application, application, parent)
                    assert application.poll() is None
        finally:
            tree.close()
