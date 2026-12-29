"""Observe original resource allocation fixtures."""

import json
import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
import batocera_gow.host.remote_payload.native.state as native_state
from batocera_gow.host.output.local_references import scan_local
from batocera_gow.host.output.reference_matches import ReferenceMatches
from batocera_gow.host.remote_payload.native.retention import (
    observer as retention_observer,
)
from batocera_gow.host.remote_payload.native.retention import (
    references as retention_references,
)
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations
from tests.integration.local.output.reference_fixtures import synthetic_proc


def scan_owned_process(
    *, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, pid: int
) -> None:
    """Run the public scanner over a proc view exposing only the owned actor."""
    proc = tmp_path / "owned-proc"
    system = tmp_path / "owned-sys"
    proc.mkdir()
    (proc / "self").symlink_to("/proc/self", target_is_directory=True)
    (proc / str(pid)).symlink_to(Path("/proc") / str(pid), target_is_directory=True)
    (system / "block").mkdir(parents=True)

    def scan(matches: ReferenceMatches, _proc: Path, _sys: Path) -> None:
        scan_local(matches=matches, proc_root=proc, sys_root=system)

    monkeypatch.setattr(retention_observer, "scan_local", scan)
    monkeypatch.setattr(retention_references, "scan_local", scan)


class DockerObservation(Operations):
    """Replace only the external Docker/API boundary with structured observations."""

    containers: Sequence[dict[str, object]] = ()
    lobbies: Sequence[dict[str, object]] = ()

    def docker(self, *args: str) -> str:
        """Return the declared complete external container inventory."""
        if args != ("ps", "-aq", "--no-trunc"):
            raise AssertionError(args)
        return "\n".join(str(row["Id"]) for row in self.containers)

    def command_result(
        self, argv: list[str], data: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Supply the declared complete raw Docker inventory response."""
        assert data is None
        assert argv == ["docker", "inspect", *[row["Id"] for row in self.containers]]
        return subprocess.CompletedProcess(argv, 0, json.dumps(self.containers), "")

    def api(
        self, endpoint: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        """Return only the external lobbies observation used by the guard."""
        assert endpoint == "lobbies"
        assert payload is None
        return {"success": True, "lobbies": self.lobbies}


@pytest.fixture
def original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[dict[str, object], OwnedState]:
    """Obtain allocation pins from the actual producer, then remove only that home."""
    root = tmp_path / "state"
    root.mkdir()
    case_id = "0123456789abcdef-0001-system"
    state = OwnedState(
        root=root,
        run_id=case_id,
        token="a" * 64,
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    pin = state.allocate()
    request: dict[str, object] = {
        "action": "retention_inspect",
        "timeout": 5,
        "host_root": str(root),
        "local_root": str(root),
        "root_pin": pin["root"],
        "pin": pin,
        "case_id": case_id,
        "run_id": case_id,
        "token": state.token,
        "uid": state.uid,
        "gid": state.gid,
        "image": "sha256:" + "b" * 64,
        "build_id": "c" * 32,
        "target_kind": "ssh",
        "target": "fixture",
        "target_identity": native_state.retention_target_identity(),
        "retention_resources": {
            "containers": [],
            "lobbies": [],
            "development_snapshot": None,
            "shared_container": None,
        },
    }
    shutil.rmtree(state.path)
    proc, system = synthetic_proc(tmp_path)
    original_scan = scan_local

    def scan(matches: ReferenceMatches, _proc: Path, _sys: Path) -> None:
        original_scan(matches, proc, system)

    monkeypatch.setattr(retention_observer, "scan_local", scan)
    monkeypatch.setattr(retention_references, "scan_local", scan)
    monkeypatch.setattr(DockerObservation, "containers", [])
    monkeypatch.setattr(DockerObservation, "lobbies", [])
    return request, state


def absent_cleanup_request(request: dict[str, object]) -> dict[str, object]:
    """Serialize the actual producer envelope before making an ordinary retry."""
    original = native_records.record(json.loads(json.dumps(request)))
    return {
        **request,
        "action": "image_remove_state",
        "retention_original": original,
        "target_identity": None
        if request["target_kind"] == "ssh"
        else request["target_identity"],
    }
