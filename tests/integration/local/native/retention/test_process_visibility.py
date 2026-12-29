"""Observe original resource process visibility."""

import errno
import json
import os
import select
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.native.state import OwnedState
from tests.integration.local.native.retention.allocation_fixtures import (
    DockerObservation,
)


def _actor_probe(
    process: Path, data: Path, ready: str, actor: str
) -> tuple[Path, Path]:
    """Locate the actual ready actor's owned descriptor before releasing it."""
    if actor == "thread":
        task = json.loads(ready)
        subject = process / "task" / str(task["tid"])
        probe = subject / "fd" / str(task["fd"])
    else:
        assert ready == "ready\n"
        subject = process
        descriptors = tuple((process / "fd").iterdir())
        probe = next(path for path in descriptors if path.readlink() == data)
    return subject, probe


@pytest.mark.parametrize("actor", ["process", "thread"])
def test_proc_esrch_is_discharged_only_after_actual_actor_disappearance(
    original: tuple[dict[str, object], OwnedState],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    actor: str,
) -> None:
    """A bounded real actor exits at the inode probe, not an invented empty scan."""
    request, state = original
    data = tmp_path / "unrelated-data"
    data.write_bytes(b"held by the original actor")
    fixture = Path(__file__).parents[2] / "output/output_reference_fixture.py"
    # Qualified interpreter and maintained fixture argv; no shell is involved.
    with subprocess.Popen(  # noqa: S603
        [sys.executable, "-S", str(fixture), "hold"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdin is not None
        assert child.stdout is not None
        stdin, stdout = child.stdin, child.stdout
        child.stdin.write(
            json.dumps(
                {"path": str(data), "kind": "thread" if actor == "thread" else "open"}
            )
            + "\n"
        )
        child.stdin.flush()
        assert select.select([child.stdout], [], [], 5)[0]
        ready = child.stdout.readline()
        proc = tmp_path / "proc"
        process = proc / str(child.pid)
        process.symlink_to(Path("/proc") / str(child.pid), target_is_directory=True)
        subject, probe = _actor_probe(
            process=process, data=data, ready=ready, actor=actor
        )
        stat_path = Path.stat
        faults: list[str] = []

        def vanished_stat(
            path: Path, *, follow_symlinks: bool = True
        ) -> os.stat_result:
            if path == probe and not faults:
                stdin.write("\n")
                stdin.flush()
                if actor == "thread":
                    assert select.select([stdout], [], [], 5)[0]
                    assert stdout.readline() == "thread-exited\n"
                    assert child.poll() is None
                else:
                    assert child.wait(timeout=5) == 0
                assert not subject.exists()
                faults.append(str(path))
                raise ProcessLookupError(
                    errno.ESRCH, "private vanished proc actor", str(path)
                )
            return stat_path(path, follow_symlinks=follow_symlinks)

        monkeypatch.setattr(Path, "stat", vanished_stat)
        try:
            observed = DockerObservation(request).dispatch()
            assert faults == [str(probe)]
            assert observed["complete"] is True, observed
            assert observed["protected"] == []
            events = native_records.sequence(observed["visibility_events"])
            assert any(
                native_records.record(event).get("error_class") == "ProcessLookupError"
                and native_records.record(event).get("errno") == errno.ESRCH
                and native_records.record(event).get("path") == str(probe)
                and native_records.record(event).get("disposition") == "disappeared"
                for event in events
            )
            assert not state.path.exists()
        finally:
            if child.poll() is None:
                child.stdin.write("\n")
                child.stdin.flush()
                child.wait(timeout=5)


@pytest.mark.parametrize("probe_kind", ["link-inode", "actor-root", "descriptor"])
@pytest.mark.parametrize(
    "lifetime", ["gone", "live", "replacement", "permission", "io-error"]
)
def test_proc_inode_failures_keep_live_replaced_and_unreadable_actors_unknown(
    original: tuple[dict[str, object], OwnedState],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    probe_kind: str,
    lifetime: str,
) -> None:
    """Only this observed actor's disappearance can discharge its failed probe."""
    request, state = original
    process = tmp_path / "proc/123"
    if probe_kind == "link-inode":
        probe = process / "cwd"
    elif probe_kind == "actor-root":
        probe = process / "root" / tmp_path.relative_to("/")
    else:
        data = tmp_path / "unrelated-data"
        data.write_bytes(b"an actual descriptor target")
        probe = process / "fd/8"
        probe.symlink_to(data)
    stat_path = Path.stat
    faults: list[str] = []
    error_number = {"permission": errno.EACCES, "io-error": errno.EIO}.get(
        lifetime, errno.ESRCH
    )

    def failed_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == probe and not faults:
            faults.append(str(path))
            if lifetime in {"gone", "permission"}:
                shutil.rmtree(process)
            elif lifetime == "replacement":
                previous = tmp_path / "previous-process"
                process.rename(previous)
                shutil.copytree(previous, process, symlinks=True)
                (process / "stat").write_text(
                    "123 (replacement) S " + "0 " * 18 + "2\n", encoding="ascii"
                )
            raise OSError(error_number, "private actual inode failure", str(path))
        return stat_path(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", failed_stat)
    observed = DockerObservation(request).dispatch()
    assert faults == [str(probe)]
    assert observed["complete"] is (lifetime == "gone"), observed
    if lifetime == "gone":
        assert observed["protected"] == []
        facts = native_records.record(
            native_records.sequence(observed["visibility_events"])[0]
        )
    else:
        assert observed["protected"]
        facts = native_records.record(observed["visibility_error"])
    assert facts["operation"] == f"reference inode visibility (errno {error_number})"
    assert facts["error_class"] == {
        "permission": "PermissionError",
        "io-error": "OSError",
    }.get(lifetime, "ProcessLookupError")
    assert facts["errno"] == error_number
    assert facts["filename"] == str(probe)
    assert facts["path"] == str(probe)
    assert facts["strerror"] == "private actual inode failure"
    assert facts["process"] == str(process)
    assert facts["original_identity"] is not None
    assert not state.path.exists()
    assert str(probe) not in str(observed["protected"])


def test_nonproc_inode_esrch_remains_unknown_with_original_private_facts(
    original: tuple[dict[str, object], OwnedState],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ESRCH on a container bind's host filesystem is not process disappearance."""
    request, _state = original
    source = tmp_path / "unrelated-bind"
    source.mkdir()
    monkeypatch.setattr(
        DockerObservation,
        "containers",
        [
            {
                "Id": "d" * 64,
                "Name": "/unrelated",
                "Config": {"Labels": {}},
                "Mounts": [{"Type": "bind", "Source": str(source)}],
                "HostConfig": {"Binds": []},
            }
        ],
    )
    stat_path = Path.stat

    def failed_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == source:
            raise ProcessLookupError(
                errno.ESRCH, "private backing filesystem failure", str(path)
            )
        return stat_path(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", failed_stat)
    observed = DockerObservation(request).dispatch()
    assert observed["complete"] is False
    assert observed["protected"]
    facts = native_records.record(observed["visibility_error"])
    assert facts["path"] == str(source)
    assert facts["filename"] == str(source)
    assert facts["error_class"] == "ProcessLookupError"
    assert facts["errno"] == errno.ESRCH
    assert "process" not in facts
    assert str(source) not in str(observed["protected"])


@pytest.mark.parametrize("lifetime", ["gone", "live", "replacement", "permission"])
def test_shared_process_namespace_failure_uses_the_same_guarded_proc_lifetime(
    original: tuple[dict[str, object], OwnedState],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    lifetime: str,
) -> None:
    """A qualified shared binding does not exempt unknown or replaced actors."""
    request, state = original
    request["api_socket"] = "/unqueried-fixture-api.sock"
    shared_id = "e" * 64
    resources = native_records.record(request["retention_resources"])
    resources["shared_container"] = shared_id
    request["retention_resources"] = resources
    monkeypatch.setattr(
        DockerObservation,
        "containers",
        [
            {
                "Id": shared_id,
                "Name": "/shared",
                "Config": {"Labels": {}},
                "State": {"Pid": os.getpid(), "Running": True},
                "Mounts": [
                    {
                        "Type": "bind",
                        "Source": str(state.root),
                        "Destination": str(state.root),
                        "RW": True,
                    }
                ],
                "HostConfig": {"Binds": []},
            }
        ],
    )
    process = tmp_path / "proc/123"
    (process / "ns").mkdir()
    (process / "ns/mnt").symlink_to(Path("/proc/self/ns/mnt").readlink())
    probe = process / "ns/mnt"
    original_text = Path.read_text
    original_link = os.readlink
    faults: list[str] = []
    number = errno.EACCES if lifetime == "permission" else errno.ESRCH

    def read_text(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == Path("/proc/self/mountinfo"):
            return "1 0 8:1 / / rw - ext4 /dev/root rw\n"
        if path == Path("/proc") / str(os.getpid()) / "mountinfo":
            return f"2 1 8:1 {state.root} {state.root} rw - ext4 /dev/root rw\n"
        return original_text(path, encoding=encoding, errors=errors)

    def readlink(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        dir_fd: int | None = None,
    ) -> str | bytes:
        if path == probe and not faults:
            faults.append(str(probe))
            if lifetime in {"gone", "permission"}:
                shutil.rmtree(process)
            elif lifetime == "replacement":
                (process / "stat").write_text(
                    "123 (replacement) S " + "0 " * 18 + "2\n", encoding="ascii"
                )
            raise OSError(number, "private namespace query failure", str(probe))
        value = os.fspath(path)
        if isinstance(value, bytes):
            return original_link(value, dir_fd=dir_fd)
        return original_link(value, dir_fd=dir_fd)

    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(os, "readlink", readlink)
    observed = DockerObservation(request).dispatch()
    assert faults == [str(probe)]
    assert observed["complete"] is (lifetime == "gone"), observed
    if lifetime == "gone":
        facts = native_records.record(
            native_records.sequence(observed["visibility_events"])[0]
        )
    else:
        assert observed["protected"]
        facts = native_records.record(observed["visibility_error"])
    assert facts["operation"] == f"shared process visibility (errno {number})"
    assert facts["path"] == str(probe)
    assert facts["errno"] == number
    assert facts["process"] == str(process)
