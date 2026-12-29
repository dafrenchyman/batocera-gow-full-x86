"""Exercise only root-owned keyboard request publication, never devices or Docker."""

import json
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import override
from unittest.mock import patch

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.remote_payload.native.diagnostics import seed_keyboard
from batocera_gow.host.remote_payload.native.observations import process_identity
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations


class SeedOperations(Operations):
    """Model Docker/source admission while retaining actual process and file seams."""

    def __init__(self, state: OwnedState, child: subprocess.Popen[bytes]) -> None:
        """Bind one real child and the exact closed diagnostic environment."""
        self.child = child
        request: dict[str, object] = {
            "timeout": 10,
            "wolf_container": "fixture-only",
            "api_socket": "/fixture-only",
            "keyboard_diagnostic": True,
            "display_backend": "stock-labwc",
            "case_id": state.run_id,
            "container_id": "b" * 64,
            "image": "sha256:" + "a" * 64,
            "build_id": "d" * 32,
        }
        super().__init__(request)
        self.container: dict[str, object] = {
            "State": {"Pid": child.pid},
            "Config": {
                "Env": [
                    "GOW_NATIVE_KEYBOARD=key-menu-once",
                    "GOW_NATIVE_KEYBOARD_RUN=" + state.run_id,
                    "GOW_NATIVE_KEYBOARD_IMAGE=sha256:" + "a" * 64,
                    "GOW_NATIVE_KEYBOARD_BUILD_ID=" + "d" * 32,
                    "GOW_NATIVE_KEYBOARD_OWNER=" + state.token,
                ]
            },
        }

    @override
    def owned_container(
        self, *, allow_absent: bool = False, completed_lease: bool = False
    ) -> dict[str, object]:
        """Supply Docker identity observations without contacting a daemon."""
        del allow_absent, completed_lease
        return self.container

    def observe_init(
        self, _context: ObservationContext, container: dict[str, object]
    ) -> dict[str, int]:
        """Keep kernel start/namespace/executable real; no image proof is claimed."""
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


def damage_seed(
    operations: SeedOperations, state: OwnedState, pin: dict[str, object], fault: str
) -> dict[str, object]:
    """Refuse mismatched actual control files or a dead pinned lifetime."""
    control = state.path / ".native-control"
    if fault == "duplicate-environment":
        environment = sequence(record(operations.container["Config"])["Env"])
        environment.append("GOW_NATIVE_KEYBOARD=key-menu-once")
        operations.container["Config"] = {"Env": environment}
    elif fault == "control-mode":
        control.chmod(0o777)
    elif fault == "control-pin":
        return dict(pin, control=[0, 0, 0, 0, 0])
    elif fault == "collision":
        (control / "keyboard-request.json").write_bytes(b"foreign fixture request")
    elif fault == "dead-init":
        operations.child.terminate()
        operations.child.wait(timeout=3)
    return pin


def exercise(root: Path, uid: int, gid: int, fault: str) -> dict[str, object]:
    """Run publication/refusal against actual root files and a real child pidfd."""
    state = OwnedState(root, "a" * 32 + "-frontend", "fixture-owner", uid, gid)
    original_pin = state.allocate()
    pin = original_pin
    control = state.path / ".native-control"
    request_file = control / "keyboard-request.json"
    child: subprocess.Popen[bytes] | None = None
    result: dict[str, object] = {"fault": fault, "scope": "filesystem/process only"}
    try:
        child = subprocess.Popen(  # noqa: S603 - fixed maintained fixture, no shell.
            [
                sys.executable,
                str(Path(__file__).parents[3] / "processes/sleep_child.py"),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        operations = SeedOperations(state, child)
        pin = damage_seed(operations, state, pin, fault)
        before = len(list(Path("/proc/self/fd").iterdir()))
        try:
            with patch.object(
                process_identity, "native_init_snapshot", operations.observe_init
            ):
                receipt = seed_keyboard(context=operations, state=state, pin=pin)
        except (NativeError, OSError) as error:
            result.update(
                {"refused": type(error).__name__, "published": request_file.exists()}
            )
        else:
            payload: object = json.loads(request_file.read_bytes())
            result.update(
                {
                    "seeded": receipt["seeded"],
                    "binding_matches": payload == receipt["binding"],
                    "owner": [request_file.stat().st_uid, request_file.stat().st_gid],
                    "mode": stat.S_IMODE(request_file.stat().st_mode),
                }
            )
        result["descriptor_delta"] = len(list(Path("/proc/self/fd").iterdir())) - before
        if fault == "collision":
            result["foreign_preserved"] = (
                request_file.read_bytes() == b"foreign fixture request"
            )
    finally:
        try:
            if child is not None:
                if child.poll() is None:
                    child.terminate()
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=3)
        finally:
            control.chmod(0o755)
            state.remove(original_pin)
    result["owned_absent"] = not state.path.exists()
    return result


if __name__ == "__main__":
    # OwnedState removes its case, not the root-owned test-runs parent. Keep
    # both inside the root fixture's lifetime, not unprivileged pytest cleanup.
    with tempfile.TemporaryDirectory(prefix="keyboard-seed-", dir=sys.argv[1]) as root:
        sys.stdout.write(
            json.dumps(
                exercise(Path(root), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
            )
            + "\n"
        )
