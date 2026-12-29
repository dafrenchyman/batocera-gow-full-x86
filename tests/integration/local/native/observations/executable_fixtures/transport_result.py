"""Exercise durable root transport collection using owned files, never devices."""

import base64
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import override
from unittest.mock import patch

import batocera_gow.common.files as native_files
from batocera_gow.common.records import record
from batocera_gow.host.remote_payload.native.diagnostics import seed_transport
from batocera_gow.host.remote_payload.native.observations import (
    process_identity,
    startup,
    transport,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.observations.evidence import (
    collect_evidence,
)
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations


class ResultOperations(Operations):
    """Model only installed Docker/image metadata; retain real proc/file effects."""

    def __init__(self, state: OwnedState, child: subprocess.Popen[bytes]) -> None:
        """Bind a real owned child to literal immutable diagnostic metadata."""
        self.child = child
        super().__init__(
            {
                "timeout": 10,
                "wolf_container": "fixture-only",
                "api_socket": "/fixture-only",
                "transport_diagnostic": True,
                "transport_full": True,
                "display_backend": "stock-labwc",
                "case_id": state.run_id,
                "container_id": "b" * 64,
                "image": "sha256:" + "a" * 64,
                "build_id": "d" * 32,
                "files": ["transport-probe.json"],
            }
        )
        self.container: dict[str, object] = {
            "State": {"Pid": child.pid},
            "Config": {
                "Env": [
                    "GOW_NATIVE_TRANSPORT=stock-eight",
                    "GOW_NATIVE_TRANSPORT_RUN=" + state.run_id,
                    "GOW_NATIVE_TRANSPORT_IMAGE=sha256:" + "a" * 64,
                    "GOW_NATIVE_TRANSPORT_BUILD_ID=" + "d" * 32,
                    "GOW_NATIVE_TRANSPORT_OWNER=" + state.token,
                ]
            },
        }

    @override
    def owned_container(
        self, *, allow_absent: bool = False, completed_lease: bool = False
    ) -> dict[str, object]:
        """Supply the selected fixture's Docker metadata without a daemon."""
        del allow_absent, completed_lease
        return self.container

    def observe_init(
        self, _context: ObservationContext, container: dict[str, object]
    ) -> dict[str, int]:
        """Observe the actual child start, namespace and executable identities."""
        del container
        process = Path(f"/proc/{self.child.pid}")
        fields = (process / "stat").read_text().rsplit(") ", 1)[1].split()
        namespace, executable = (process / "ns/pid").stat(), (process / "exe").stat()
        return {
            "start_time_ticks": int(fields[19]),
            "pid_namespace_device": namespace.st_dev,
            "pid_namespace_inode": namespace.st_ino,
            "executable_device": executable.st_dev,
            "executable_inode": executable.st_ino,
        }

    def observe_startup(self, _context: ObservationContext) -> dict[str, object]:
        """Model Docker absence only after the actual owned init has reaped."""
        assert self.child.poll() is not None
        return {"container": "absent"}


def result_fault(control: Path, uid: int, gid: int, fault: str) -> None:
    """Apply actual filesystem ownership/link/mode faults before collection."""
    result = control / "transport-result.json"
    if fault == "result-mode":
        result.chmod(0o644)
    elif fault == "result-owner":
        os.chown(result, uid if uid != 0 else 65534, gid if gid != 0 else 65534)
    elif fault == "result-link":
        result.rename(control / "actual-result.json")
        result.symlink_to("actual-result.json")
    elif fault == "result-hardlink":
        os.link(result, control / "duplicate-result.json")
    elif fault == "changed-seed":
        (control / "transport-request.json").write_bytes(b"{}")


def collection_result(
    *,
    collected: dict[str, object],
    raw: bytes,
    fault: str,
    init_reaped: bool,
    descriptors_before: int,
) -> dict[str, object]:
    """Summarize retained raw receipts and descriptor ownership after collection."""
    observed = (
        record(collected["transport_root"]) if "transport_root" in collected else None
    )
    result: dict[str, object] = {
        "fault": fault,
        "init_reaped": init_reaped,
        "app_retained": "transport-probe.json" in record(collected["files"]),
        "refused": collected.get("transport_inspection_failure") is True,
        "collection": collected,
        "root_retained": "transport_root" in collected,
        "observation_retained": observed is not None and "observation" in observed,
        "raw_retained": observed is not None and "bytes_base64" in observed,
        "malformed_retained": observed is not None
        and "receipt" in observed
        and observed["receipt"] is None,
        "descriptor_delta": (
            len(list(Path("/proc/self/fd").iterdir())) - descriptors_before
        ),
    }
    if observed is not None:
        result["raw_matches"] = base64.b64decode(str(observed["bytes_base64"])) == raw
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = None
        result["receipt_matches"] = observed.get("receipt") == parsed
        if "observation" in observed:
            result["current_compositor"] = record(observed["observation"]).get(
                "current_compositor"
            )
    return result


def collection_lifecycle(
    operations: ResultOperations,
    state: OwnedState,
    pin: dict[str, object],
    descriptors_before: int,
) -> dict[str, object]:
    """Collect real startup bytes before seeding and durable proof after init exit."""
    evidence = state.path / ".native-evidence"
    startup = evidence / "startup.json"
    startup.write_bytes(b'{"phase":"ready"}')
    startup.chmod(0o600)
    os.chown(startup, state.uid, state.gid)
    operations.request["files"] = ["startup.json", "transport-probe.json"]
    operations.request["transport_binding"] = None
    pending = collect_evidence(context=operations, state=state, pin=pin)
    seed = seed_transport(context=operations, state=state, pin=pin)
    operations.request["transport_binding"] = seed["binding"]
    raw = json.dumps(
        {"schema": 1, "status": "failed", "binding": seed["binding"], "cases": []}
    ).encode()
    result_file = state.path / ".native-control" / "transport-result.json"
    result_file.write_bytes(raw)
    result_file.chmod(0o600)
    operations.child.terminate()
    operations.child.wait(timeout=3)
    early = collect_evidence(context=operations, state=state, pin=pin)
    invalid_early = []
    binding: object
    for binding in ({}, "changed-binding"):
        operations.request["transport_binding"] = binding
        invalid_early.append(collect_evidence(context=operations, state=state, pin=pin))
    app = evidence / "transport-probe.json"
    app.write_bytes(b'{"status":"failed"}')
    app.chmod(0o600)
    os.chown(app, state.uid, state.gid)
    invalid_report = []
    for binding in (None, {}, "changed-binding"):
        operations.request["transport_binding"] = binding
        invalid_report.append(
            collect_evidence(context=operations, state=state, pin=pin)
        )
    operations.request["transport_binding"] = seed["binding"]
    collected = collect_evidence(context=operations, state=state, pin=pin)
    result = collection_result(
        collected=collected,
        raw=raw,
        fault="preseed",
        init_reaped=operations.child.poll() is not None,
        descriptors_before=descriptors_before,
    )
    result["lifecycle"] = {
        "pending": pending,
        "bound_without_app": early,
        "invalid_non_none_without_app": invalid_early,
        "invalid_with_app": invalid_report,
    }
    return result


def terminal_filesystem_fault(
    directory: Path, receipt: dict[str, object], fault: str
) -> None:
    """Model publication retirement or one actual unsafe filesystem state."""
    if fault == "terminal-pin":
        receipt["preparation"] = {
            "final": {"source": {"sysname": "invalid"}, "devt": 3403}
        }
    elif fault == "terminal-missing":
        directory.rmdir()
    elif fault.startswith("terminal-retired"):
        directory.rmdir()
        directory.parent.rmdir()
        receipt["preparation"] = {
            "final": {"source": {"sysname": "input103"}, "devt": os.makedev(13, 77)}
        }
    elif fault == "terminal-udev-link":
        directory.parent.rename(directory.parent.with_name("retained-udev"))
        directory.parent.symlink_to("retained-udev", target_is_directory=True)
    elif fault == "terminal-link":
        directory.rename(directory.with_name("retained"))
        directory.symlink_to("retained", target_is_directory=True)
    elif fault == "terminal-identity":
        directory.rename(directory.with_name("retained"))
        directory.mkdir()


def terminal_collection(
    operations: ResultOperations,
    state: OwnedState,
    pin: dict[str, object],
    fault: str,
) -> dict[str, object]:
    """Collect a terminal receipt against actual owned udev directory faults."""
    seed = seed_transport(context=operations, state=state, pin=pin)
    operations.request["transport_binding"] = seed["binding"]
    directory = state.path / "udev" / "data"
    directory.mkdir(parents=True)
    expected = native_files.identity(directory.stat())
    receipt = {
        "schema": 1,
        "status": "terminal-fault",
        "binding": seed["binding"],
        "preparation": {
            "final": {"source": {"sysname": "input999999999"}, "devt": 3403}
        },
        "removals": {"final": {"metadata_directory": expected}},
    }
    terminal_filesystem_fault(directory, receipt, fault)
    result_file = state.path / ".native-control" / "transport-result.json"
    result_file.write_text(json.dumps(receipt), encoding="utf-8")
    result_file.chmod(0o600)
    app = state.path / ".native-evidence" / "transport-probe.json"
    app.write_bytes(b'{"status":"failed"}')
    app.chmod(0o600)
    os.chown(app, state.uid, state.gid)
    operations.child.terminate()
    operations.child.wait(timeout=3)
    original_stat = os.stat
    original_fstat = os.fstat
    original_lstat = os.lstat

    def metadata_fstat(descriptor: int) -> os.stat_result:
        if fault == "terminal-fstat" and str(
            Path(f"/proc/self/fd/{descriptor}").readlink()
        ) == str(directory):
            raise PermissionError(13, "fixture directory fstat refused")
        return original_fstat(descriptor)

    def metadata_stat(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes] | int,
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        if fault == "terminal-stat" and path == "c13:75" and dir_fd is not None:
            raise PermissionError(13, "fixture metadata stat refused")
        if fault == "terminal-retired-reappeared" and path == "udev":
            directory.parent.mkdir()
        return original_stat(path, dir_fd=dir_fd, follow_symlinks=follow_symlinks)

    def sysfs_lstat(
        path: str | os.PathLike[str], *, dir_fd: int | None = None
    ) -> os.stat_result:
        if fault == "terminal-retired-sysfs" and str(path).startswith(
            "/sys/devices/virtual/input/"
        ):
            raise PermissionError(13, "fixture sysfs inspection refused")
        return original_lstat(path, dir_fd=dir_fd)

    def terminal_lifecycle(_context: ObservationContext) -> dict[str, object]:
        if fault == "terminal-retired-home":
            os.chown(state.path, 0, 0)
        return {"container": "absent"}

    try:
        with (
            patch.object(os, "stat", metadata_stat),
            patch.object(os, "fstat", metadata_fstat),
            patch.object(os, "lstat", sysfs_lstat),
            patch.object(startup, "observe_startup", terminal_lifecycle),
        ):
            return collect_evidence(context=operations, state=state, pin=pin)
    finally:
        os.chown(state.path, state.uid, state.gid)


def exercise(root: Path, uid: int, gid: int, fault: str) -> dict[str, object]:
    """Collect after real init death without treating durable facts as a live probe."""
    backend, fault = fault.split(":", 1)
    state = OwnedState(root, "a" * 32 + "-receivers", "fixture-owner", uid, gid)
    pin = state.allocate()
    control = state.path / ".native-control"
    parked = state.path / ".fixture-parked-control"
    result_file = control / "transport-result.json"
    child: subprocess.Popen[bytes] | None = None
    before = len(list(Path("/proc/self/fd").iterdir()))
    try:
        child = subprocess.Popen(  # noqa: S603 - fixed maintained owned child; no shell.
            [
                sys.executable,
                str(Path(__file__).parents[3] / "processes/sleep_child.py"),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        operations = ResultOperations(state, child)
        with (
            patch.object(
                process_identity, "native_init_snapshot", operations.observe_init
            ),
            patch.object(startup, "observe_startup", operations.observe_startup),
        ):
            operations.request["display_backend"] = backend
            if fault == "preseed":
                return collection_lifecycle(operations, state, pin, before)
            if fault.startswith("terminal-"):
                return terminal_collection(operations, state, pin, fault)
            seed = seed_transport(context=operations, state=state, pin=pin)
            operations.request["transport_binding"] = seed["binding"]
            raw = (
                b"not-json"
                if fault == "malformed"
                else json.dumps(
                    {
                        "schema": 1,
                        "status": "failed",
                        "binding": seed["binding"],
                        "cases": [],
                    }
                ).encode()
            )
            result_file.write_bytes(raw)
            result_file.chmod(0o600)
            app = state.path / ".native-evidence" / "transport-probe.json"
            app.write_bytes(b'{"status":"failed"}')
            app.chmod(0o600)
            os.chown(app, uid, gid)
            result_fault(control, uid, gid, fault)
            child.terminate()
            child.wait(timeout=3)
            original_read = native_files.read_at

            def read_and_replace(
                directory: int,
                name: str,
                maximum: int = 16 * 1024 * 1024,
                *,
                owner: tuple[int, int] | None = None,
            ) -> bytes:
                data = original_read(directory, name, maximum, owner=owner)
                if fault == "control-race" and name == "transport-result.json":
                    control.rename(parked)
                    control.mkdir(mode=0o755)
                return data

            with patch.object(transport, "read_at", read_and_replace):
                collected = collect_evidence(context=operations, state=state, pin=pin)
            return collection_result(
                collected=collected,
                raw=raw,
                fault=fault,
                init_reaped=child.poll() is not None,
                descriptors_before=before,
            )
    finally:
        try:
            if child is not None and child.poll() is None:
                child.kill()
                child.wait(timeout=3)
        finally:
            if parked.exists():
                control.rmdir()
                parked.rename(control)
            state.remove(pin)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(
        prefix="transport-result-", dir=sys.argv[1]
    ) as owned:
        observed = exercise(
            Path(owned), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
        )
    sys.stdout.write(json.dumps(dict(observed, owned_absent=True)) + "\n")
