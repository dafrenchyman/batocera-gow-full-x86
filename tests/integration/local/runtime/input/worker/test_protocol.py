"""Exercise complete modeled stock lifecycle without creating real input devices."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

import batocera_gow.runtime.input.confinement as input_confinement
import batocera_gow.runtime.input.worker.lifecycle as input_worker_lifecycle
import batocera_gow.runtime.input.worker.protocol as input_worker_protocol
import tests.integration.local.runtime.input.worker.stock_fixtures as stock_model


def test_grant_copies_revoked_and_all_retained_descriptors_close_on_exec(
    tmp_path: Path,
) -> None:
    """Actual exec observes no ordinary modeled creator/source descriptors."""
    fixture = Path(__file__).parent / "executable_fixtures/descriptors.py"
    result = subprocess.run(  # noqa: S603 - fixed local executable fixture only.
        [sys.executable, str(fixture), "seal", str(tmp_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(result.stdout) == {
        "alias_absent": True,
        "directory_copies_closed": 2,
        "creator_deleted": True,
        "creator_cloexec": True,
        "source_cloexec": True,
        "exec": {"leaks": []},
    }


def test_wire_refuses_oversized_and_non_object_commands(
    generation: tuple[
        input_worker_lifecycle.StockLifecycle,
        stock_model.Evdev,
        stock_model.Stock,
        socket.socket,
        list[str],
    ],
) -> None:
    """Ambiguous or truncated packets cannot authorize retirement."""
    owner, _, _, parent, _ = generation
    owner.construct()
    target = owner.target
    assert target is not None
    parent.send(b"[]")
    with pytest.raises(ValueError, match="Invalid shortcut"):
        input_worker_protocol.drain_target(
            channel=owner.channel, target=target, token=1
        )
    parent.send(b'{"extra":"' + b"x" * 65536 + b'"}')
    with pytest.raises((ValueError, json.JSONDecodeError)):
        input_worker_protocol.drain_target(
            channel=owner.channel, target=target, token=1
        )
    parent.shutdown(socket.SHUT_WR)
    with pytest.raises(EOFError):
        input_worker_protocol.drain_target(
            channel=owner.channel, target=target, token=1
        )


@pytest.mark.parametrize("stop", ["term", "eof"])
def test_confined_child_protocol_revokes_grant_before_run_and_handles_stop(  # noqa: PLR0915 - actual child, FD, grant and cleanup observations.
    tmp_path: Path, stop: str
) -> None:
    """Real process/channel lifecycle; stock and credential effects are modeled."""
    stock_model.prepare(tmp_path)
    (tmp_path / "event1.json").write_text('{"actions":[]}', encoding="utf-8")
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    duplicate = os.dup(directory)
    parent, connection = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    parent.settimeout(5)
    outcome = tmp_path / "outcome.txt"
    command = [
        sys.executable,
        "-m",
        "tests.integration.local.runtime.input.worker.executable_fixtures.stock_service",
        str(connection.fileno()),
        str(directory),
        str(tmp_path),
        str(outcome),
    ]
    process = subprocess.Popen(  # noqa: S603 - immutable local protocol fixture with numeric descriptors only.
        command,
        cwd=Path(__file__).resolve().parents[6],
        pass_fds=(connection.fileno(), directory, duplicate),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    connection.close()
    try:
        assert stock_model.receive(parent) == {"phase": "constructing"}
        assert stock_model.receive(parent) == {
            "phase": "creating",
            "events": {"1": [], "2": []},
            "name": "evmapy",
        }
        receipt = stock_model.receive(parent)
        assert receipt["phase"] == "constructed"
        assert receipt["output"] == "action-only"
        assert receipt["creator"] is None
        assert receipt["grant_absent"] is True
        assert receipt["all_cloexec"] is True
        assert not (tmp_path / "uinput").exists()
        configuration = receipt["configuration"]
        assert isinstance(configuration, list)
        assert len(configuration) == 1
        parent.send(b'{"command":"run"}')
        assert stock_model.receive(parent) == {"phase": "running"}
        deadline = time.monotonic() + 5
        while not outcome.with_suffix(".running").exists():
            if time.monotonic() >= deadline or process.poll() is not None:
                pytest.fail("modeled stock loop did not start")
            time.sleep(0.01)
        if stop == "term":
            process.send_signal(signal.SIGTERM)
            assert stock_model.receive(parent) == {"phase": "stopped"}
        else:
            parent.close()
        stdout, stderr = process.communicate(timeout=5)
        assert process.returncode == 0, (stdout, stderr)
        actions = outcome.read_text(encoding="utf-8").splitlines()
        assert actions[:3] == ["confine", "import:evdev", "import:evmapy.multiplexer"]
        assert "stock-run" in actions
        assert actions[-2:] == ["controller-close", "source-close"]
        assert not (tmp_path / "evmapy.socket").exists()
    finally:
        parent.close()
        os.close(directory)
        os.close(duplicate)
        if process.poll() is None:
            process.kill()
        try:
            process.communicate(timeout=5)
        finally:
            if process.stdout is not None:
                process.stdout.close()
            if process.stderr is not None:
                process.stderr.close()


@pytest.mark.parametrize("mode", ["partial", "mutate"])
def test_child_partial_or_mutated_configuration_never_reports_constructed(
    tmp_path: Path, mode: str
) -> None:
    """Constructor/configuration failures revoke the grant and actual socket."""
    stock_model.prepare(tmp_path)
    (tmp_path / "event1.json").write_text('{"actions":[]}', encoding="utf-8")
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    parent, connection = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    parent.settimeout(5)
    outcome = tmp_path / "outcome.txt"
    process = subprocess.Popen(  # noqa: S603 - immutable local protocol fixture and closed fault modes.
        [
            sys.executable,
            "-m",
            "tests.integration.local.runtime.input.worker.executable_fixtures.stock_service",
            str(connection.fileno()),
            str(directory),
            str(tmp_path),
            str(outcome),
            mode,
        ],
        cwd=Path(__file__).resolve().parents[6],
        pass_fds=(connection.fileno(), directory),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    connection.close()
    try:
        assert stock_model.receive(parent)["phase"] == "constructing"
        assert stock_model.receive(parent)["phase"] == "creating"
        stdout, stderr = process.communicate(timeout=5)
        assert process.returncode != 0, (stdout, stderr)
        assert (
            "partial stock constructor"
            if mode == "partial"
            else "mutated during construction"
        ) in stderr
        assert not (tmp_path / "uinput").exists()
        assert not (tmp_path / "evmapy.socket").exists()
        assert parent.recv(65536) == b""
    finally:
        parent.close()
        os.close(directory)
        if process.poll() is None:
            process.kill()
        try:
            process.communicate(timeout=5)
        finally:
            if process.stdout is not None:
                process.stdout.close()
            if process.stderr is not None:
                process.stderr.close()


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "filesystem-uid",
        "filesystem-gid",
        "groups",
        "CapInh",
        "CapPrm",
        "CapEff",
        "CapBnd",
        "CapAmb",
        "NoNewPrivs",
        "dumpable",
    ],
)
def test_credential_attestation_rejects_every_retained_authority(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Exercise the real validator with modeled Linux status/prctl boundaries."""
    fields = {
        "Uid": "1000 1000 1000 1000",
        "Gid": "1000 1000 1000 1000",
        "CapInh": "0",
        "CapPrm": "0",
        "CapEff": "0",
        "CapBnd": "0",
        "CapAmb": "0",
        "NoNewPrivs": "1",
    }
    if fault.startswith("Cap"):
        fields[fault] = "1"
    if fault == "filesystem-uid":
        fields["Uid"] = "1000 1000 1000 0"
    if fault == "filesystem-gid":
        fields["Gid"] = "1000 1000 1000 0"
    if fault == "NoNewPrivs":
        fields["NoNewPrivs"] = "0"

    class StatusPath:
        def __init__(self, path: str) -> None:
            assert path == "/proc/self/status"

        def read_text(self) -> str:
            return "\n".join(key + ":\t" + value for key, value in fields.items())

    class Prctl:
        def prctl(self, *arguments: int) -> int:
            assert arguments == (3, 0, 0, 0, 0)
            return int(fault == "dumpable")

    monkeypatch.setattr(input_confinement, "Path", StatusPath)
    monkeypatch.setattr(input_confinement, "LIBC", Prctl())
    monkeypatch.setattr(os, "getresuid", lambda: (1000, 1000, 1000))
    monkeypatch.setattr(os, "getresgid", lambda: (1000, 1000, 1000))
    monkeypatch.setattr(os, "getgroups", lambda: [0] if fault == "groups" else [1000])
    if fault == "none":
        receipt = input_confinement.attest_service_confinement(
            uid=1000, gid=1000, groups=[1000]
        )
        assert receipt["capabilities"] == 0
        assert receipt["bounding"] == 0
        assert receipt["dumpable"] == 0
    else:
        with pytest.raises(RuntimeError):
            input_confinement.attest_service_confinement(
                uid=1000, gid=1000, groups=[1000]
            )
