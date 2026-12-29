"""Protocol fixtures."""

import base64
import json
import os
import shutil
import signal
import sys
import uuid
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from batocera_gow.common.files import identity
from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations
from batocera_gow.host.ssh_config import SSHConfig

if TYPE_CHECKING:
    from batocera_gow.host.native_request import Exchange


FIXTURE = Path(__file__).parent / "executable_fixtures/docker_protocol.py"


class ProtocolOperations(Operations):
    """Control absent image residency, not state, process drains or ownership."""

    def verified_image(self) -> dict[str, object]:
        """Return the independently selected fixture image identity."""
        return {"Id": self.request["image"]}

    def image_preflight(self) -> dict[str, object]:
        """Control unavailable Docker daemon admission, not the actual state pin."""
        return {"root_pin": identity(Path(str(self.request["host_root"])).stat())}

    def image_storage(self) -> dict[str, object]:
        """Leave actual daemon capacity outside this explicit protocol fixture."""
        return {
            "fixture_only": True,
            "requested_phases": self.request["storage_phases"],
        }


def configured(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[OwnedState, dict[str, object]]:
    """Qualify the child interpreter and use a persisted daemon model."""
    executable = tmp_path / "docker"
    shutil.copyfile(FIXTURE, executable)
    executable.chmod(0o700)
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_ROOT", str(tmp_path))
    monkeypatch.setenv(
        "PATH",
        str(Path(sys.executable).parent)
        + os.pathsep
        + str(tmp_path)
        + os.pathsep
        + os.environ.get("PATH", ""),
    )
    state = OwnedState(
        root=tmp_path,
        run_id=uuid.uuid4().hex + "-001",
        token=uuid.uuid4().hex,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    pin = state.allocate()
    return state, {
        "host_root": str(tmp_path),
        "case_id": state.run_id,
        "token": state.token,
        "uid": state.uid,
        "gid": state.gid,
        "pin": pin,
        "root_pin": identity(tmp_path.stat()),
        "timeout": 8,
        "image": "sha256:" + "a" * 64,
        "canonical_id": "system/packaged-runtime",
        "debug": "0",
        "target_kind": "ssh",
        "target": "test-target",
        "target_identity": None,
    }


class SystemProtocolTransport:
    """Use the maintained dispatcher with only external Docker protocol modeled."""

    target_kind: str = "ssh"
    target: str = "test-target"
    target_identity: dict[str, str] | None = None

    def __init__(self, *, interrupt: bool = False) -> None:
        """Select whether the real observation call receives SIGINT."""
        self.interrupt: bool = interrupt

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch the actual operation with its original finite timeout."""
        if self.interrupt and value["action"] == "image_system_observe":
            self.interrupt = False
            os.kill(os.getpid(), signal.SIGINT)
        return ProtocolOperations({**value, "timeout": timeout}).dispatch()


class DeliveredFailureTransport(SystemProtocolTransport):
    """Deliver failed actions unchanged; model only unavailable daemon admission."""

    def __init__(self, target: str, mode: str) -> None:
        """Deliver the selected failed action through the maintained SSH payload."""
        super().__init__()
        self.target = target
        self.mode = mode
        self.last_exchange: Exchange | None = None
        self.delivered = SSHTransport(
            SSHConfig("fixture-only"),
            files("batocera_gow.host")
            .joinpath("remote_payload/native/request.py")
            .read_text(encoding="utf-8"),
        )

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Retain the actual failed exchange while modeling only daemon admission."""
        action = (
            "image_system_create" if self.target == "start" else "image_system_collect"
        )
        if value["action"] != action:
            return super().request(value, timeout)
        try:
            return self.delivered.request(
                {**value, "timeout": 1.5 if self.mode == "timeout" else timeout},
                timeout + 5,
            )
        finally:
            self.last_exchange = self.delivered.last_exchange


def install_delivered_image(*, root: Path, image: str, build_id: str) -> None:
    """Supply explicit external daemon metadata, never a successful system body."""
    ssh = root / "ssh"
    shutil.copyfile(
        Path(__file__).parents[1] / "transport/executable_fixtures/ssh_payload.py", ssh
    )
    ssh.chmod(0o700)
    (root / "image.json").write_text(
        json.dumps(
            [
                {
                    "Id": image,
                    "Config": {
                        "Labels": {
                            "org.opencontainers.image.revision": "worktree",
                            "io.gow.full-x86.build-id": build_id,
                            "org.opencontainers.image.version": "43.1",
                            "io.gow.full-x86.cpu-variant": "generic",
                            "io.gow.full-x86.display-backend": "xwayland-openbox",
                            "io.gow.full-x86.experimental": "true",
                            "io.gow.full-x86.source.kind": "worktree",
                        },
                        "Entrypoint": [
                            "/usr/bin/python3",
                            "/opt/gow-full-x86/startup.py",
                            "--",
                            "/opt/gow-full-x86/entrypoint.sh",
                        ],
                        "Cmd": ["/opt/gow-full-x86/frontend.sh"],
                    },
                }
            ]
        ),
        encoding="utf-8",
    )


def assert_failed_system_streams(
    *,
    failure: dict[str, object],
    target: str,
    mode: str,
) -> None:
    """Check independent stream, lifetime and cause facts from the failed child."""
    receipts = sequence(failure["operations"])
    failed = record(receipts[-1])
    assert failed["operation"] == "system.docker." + target
    assert type(failed["stdout_eof"]) is bool
    assert type(failed["stderr_eof"]) is bool
    assert failed["exit_observed"] is True
    assert failed["settled"] is True
    deadline = failed["deadline"]
    started = failed["started"]
    assert isinstance(deadline, int | float)
    assert isinstance(started, int | float)
    assert deadline > started
    assert failed["deadline_owner"] == "system.docker." + target
    assert record(failed["settlement"])["cleanup_complete"] is True
    assert record(failed["settlement"])["supervisor_exit"] == 0
    assert (
        base64.b64decode(str(record(failed["private_output"])["stdout"]))
        == b"private-system-stdout\x00\xff\n" * 1000
    )
    assert (
        base64.b64decode(str(record(failed["private_output"])["stderr"]))
        == b"private-system-stderr\xff\n" * 1000
    )
    if mode == "nonzero":
        assert failed["stdout_eof"] is True
        assert failed["stderr_eof"] is True
        assert failed["returncode"] == 27
        cause = record(sequence(failure["causes"])[0])
        assert cause["class"] == "CalledProcessError"
        assert cause["returncode"] == 27
        assert (
            base64.b64decode(str(cause["stdout_base64"]))
            == b"private-system-stdout\x00\xff\n" * 1000
        )
        assert (
            base64.b64decode(str(cause["stderr_base64"]))
            == b"private-system-stderr\xff\n" * 1000
        )
    else:
        assert failed["remaining"] == 0
        cause = record(sequence(failure["causes"])[0])
        assert cause["class"] == "ParentOperationError"
        # Alarm interruption can end the drain before EOF is observed.
        # Settlement must not upgrade those original pipe facts to true.
        assert cause["process"] == failed
        assert record(sequence(failure["causes"])[1])["class"] in (
            "NativeError",
            "TimeoutError",
        )
