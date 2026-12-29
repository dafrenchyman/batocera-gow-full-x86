"""Cross Broker startup before host seeding with actual children and Unix peers."""

import json
import os
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO

import pytest

import batocera_gow.runtime.input.child_process as input_child_process
import batocera_gow.runtime.input.legacy as input_legacy
import batocera_gow.runtime.input.legacy_control as input_legacy_control
import batocera_gow.runtime.input.packets as input_packets
import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from batocera_gow.runtime.diagnostics.input.transport import (
    evidence as transport_evidence,
)
from batocera_gow.runtime.input import requests
from batocera_gow.runtime.selection import LEGACY_SELECTION
from tests.integration.local.processes import sleep_child
from tests.integration.local.runtime.diagnostics.input.transport.admission import (
    install_peer,
    legacy_dispatch_command,
    stage_admission_binding,
)


def readable(stream: IO[bytes] | socket.socket) -> None:
    """Bound each actual readiness/response transition without sleeps or retries."""
    if not select.select([stream], [], [], 5)[0]:
        message = "Owned startup actor did not reach its next boundary"
        raise TimeoutError(message)


class StartupFixture:
    """Own the actual startup actors and host's independent grant transitions."""

    def __init__(self, root: Path, profile: str) -> None:
        """Stage immutable selection and remove the grant before any app readiness."""
        self.root, self.profile = root, profile
        root.chmod(0o755)
        self.home, control, self.env, self.init = stage_admission_binding(root, "valid")
        if profile == "invalid-mode":
            self.env["GOW_NATIVE_TRANSPORT"] = "unsupported"
        self.request = control / "transport-request.json"
        self.pending = self.request.read_bytes()
        self.request.unlink()
        self.lease = control / "lease"
        self.lease.unlink()
        installed, self.peer_env = install_peer(root)
        shutil.copyfile(installed, root / "integration.py")
        evidence = root / "evidence"
        evidence.mkdir(mode=0o700)
        os.chown(evidence, 1000, 1000)
        self.manifest = evidence / "integration-manifest.json"
        self.receiver = (
            "stock_context_pointer_button" if profile == "receiver" else None
        )
        self.case_id = (
            "transport/lifecycle"
            if self.receiver is None
            else "receivers/" + self.receiver
        )
        credentials = "inherited" if profile == "43-inherited" else "drop"
        self.peer_env.update(
            GOW_NATIVE_RESULTS="/home/retro/.native-evidence",
            GOW_INTEGRATION_MODE="packaged",
            GOW_INPUT_TRIAL_CASE="must-be-replaced",
            LEGACY_STARTUP_CREDENTIALS=credentials,
        )
        selection = LEGACY_SELECTION.record()
        if profile == "invalid-selection":
            selection["display_backend"] = "unsupported"
        selection_path = root / "image-selection.json"
        selection_path.write_text(json.dumps(selection), encoding="utf-8")
        selection_path.chmod(0o444)
        self.endpoint = root / "shortcut-control"
        self.children: list[subprocess.Popen[bytes]] = []
        self.replies: list[dict[str, object]] = []
        self.states = ["unseeded", "unsafe", "expired", "valid", "changed"]
        self.result: dict[str, object] = {}
        self.response_failed = False
        self.real_samefile = Path.samefile
        self.owner = input_legacy.Broker(
            command=legacy_dispatch_command(root, self.case_id),
            identity=(1000, 1000),
            process_factory=self.process_factory,
            monotonic=time.monotonic,
            sleep=self.advance,
        )

    def samefile(self, path: Path, other: str | os.PathLike[str]) -> bool:
        """Model the installed executable while observing the real child executable."""
        if (
            str(path).startswith("/proc/")
            and path.name == "exe"
            and str(other) == "/usr/bin/python3"
        ):
            return self.real_samefile(path, sys.executable)
        return self.real_samefile(path, other)

    def queue(self, child: subprocess.Popen[bytes]) -> None:
        """Queue one real request only when the selected owner retained its endpoint."""
        if child.stdin is None:
            message = "Owned receiver input missing"
            raise RuntimeError(message)
        command = {"command": "prepare-transport-diagnostic"}
        child.stdin.write(json.dumps(command).encode() + b"\n")
        child.stdin.flush()
        listener = self.owner.diagnostic.diagnostic_listener
        if listener is None:
            message = "Selected owner did not retain its endpoint"
            raise RuntimeError(message)
        readable(listener)

    def process_factory(
        self,
        command: list[str],
        *,
        pass_fds: tuple[int, ...] = (),
        preexec_fn: Callable[[], None] | None = None,
    ) -> subprocess.Popen[bytes]:
        """Substitute only installed external actors, retaining actual startup waits."""
        if pass_fds:
            child = input_child_process.start_process(
                [sys.executable, str(Path(sleep_child.__file__))],
                pass_fds=pass_fds,
            )
        else:
            child = subprocess.Popen(  # noqa: S603 - fixed installed fixture under the resolved owned interpreter.
                command[1:],
                executable=str(Path(sys.executable).resolve()),
                env=self.peer_env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                # The isolated fixture is single-threaded; preserve Broker confinement.
                preexec_fn=preexec_fn,  # noqa: PLW1509
            )
        self.children.append(child)
        if not pass_fds:
            if child.stdout is None:
                message = "Owned receiver output missing"
                raise RuntimeError(message)
            readable(child.stdout)
            announcement = child.stdout.readline()
            if not announcement:
                self.response_failed = True
                _, stderr = child.communicate(timeout=5)
                message = "Owned dispatcher did not reach readiness: "
                raise RuntimeError(message + stderr.decode("utf-8", "replace"))
            self.result["ready_before_seed"] = (
                json.loads(announcement)
                == {"ready": True, "case": self.case_id, "receiver": self.receiver}
                and self.manifest.is_file()
                and not self.request.exists()
                and not self.lease.exists()
            )
            self.result["app_alive_at_readiness"] = child.poll() is None
            self.result["app_status"] = {
                name: value.strip()
                for line in Path(f"/proc/{child.pid}/status").read_text().splitlines()
                if ":" in line
                for name, value in [line.split(":", 1)]
                if name
                in {
                    "Uid",
                    "Gid",
                    "Groups",
                    "CapInh",
                    "CapPrm",
                    "CapEff",
                    "CapBnd",
                    "CapAmb",
                    "NoNewPrivs",
                }
            }
            self.result["legacy_listener"] = (
                self.owner.diagnostic.diagnostic_listener is not None
            )
            self.queue(child)
        return child

    def advance(self, _seconds: float) -> None:
        """Observe real replies before independently supplying each host grant state."""
        if (
            self.response_failed
            or len(self.children) != 2
            or len(self.replies) == len(self.states)
        ):
            time.sleep(0.001)
            return
        child = self.children[1]
        if child.stdout is None:
            message = "Owned receiver output missing"
            raise RuntimeError(message)
        readable(child.stdout)
        response = child.stdout.readline()
        if not response:
            self.response_failed = True
            message = "Owned startup peer closed its response channel"
            raise RuntimeError(message)
        self.replies.append(json.loads(response))
        state = self.states[len(self.replies) - 1]
        if state == "valid":
            binding = requests.transport_binding(self.env)
            peer = (
                None
                if self.owner.tree is None
                else self.owner.tree.records.get(child.pid)
            )
            worker = self.owner.worker_identity
            self.result["valid_grant"] = bool(binding)
            self.result["receiver_pinned"] = peer is not None and peer.valid()
            self.result["worker_pinned"] = worker is not None and worker.valid()
            self.result["diagnostic_owner_absent"] = (
                self.owner.diagnostic.diagnostic_owner is None
            )
        if len(self.replies) == len(self.states):
            if child.stdin is not None:
                child.stdin.close()
            child.wait(timeout=5)
            return
        self.seed(self.states[len(self.replies)])
        self.queue(child)

    def seed(self, state: str) -> None:
        """Write the original unsafe, expired, valid and changed grant operands."""
        self.request.write_bytes(self.pending)
        self.request.chmod(0o644 if state == "unsafe" else 0o600)
        self.lease.write_text(
            json.dumps(
                {"expires": time.monotonic() + (-1 if state == "expired" else 30)}
            ),
            encoding="utf-8",
        )
        if state == "changed":
            binding = json.loads(self.pending)
            binding["build_id"] = "9" * 32
            self.request.write_text(json.dumps(binding), encoding="utf-8")

    def run(self) -> dict[str, object]:
        """Cross production startup and retain all original refusal/cleanup facts."""

        def samefile(path: Path, other: str | os.PathLike[str]) -> bool:
            return self.samefile(path, other)

        before = len(list(Path("/proc/self/fd").iterdir()))
        with pytest.MonkeyPatch.context() as patches:
            patches.setattr(requests, "native_init_identity", lambda: self.init)
            patches.setattr(transport_evidence, "HOME", self.home)
            patches.setattr(requests, "HOME", self.home)
            patches.setattr(input_legacy, "RUNTIME_ROOT", self.root)
            patches.setattr(input_legacy_control, "RUNTIME_ROOT", self.root)
            patches.setattr(input_packets, "STATUS", self.root / "broker-status.json")
            patches.setattr(input_shortcut_protocol, "ROOT", self.root)
            patches.setattr(Path, "samefile", samefile)
            for name, environment_value in self.env.items():
                patches.setenv(name, environment_value)
            # Only external device discovery is modeled; ancestry/auth remain real.
            patches.setattr(self.owner, "discover", lambda: None)
            try:
                if self.profile.startswith("invalid-"):
                    with pytest.raises((ValueError, PermissionError)) as refused:
                        self.owner.run()
                    self.result.update(
                        refused=str(refused.value),
                        application_not_started=len(self.children) == 1,
                        children_reaped=all(
                            child.returncode is not None for child in self.children
                        ),
                        socket_absent=not self.endpoint.exists(),
                    )
                    return self.result
                self.result["returncode"] = self.owner.run()
                self.result["replies"] = dict(
                    zip(self.states, self.replies, strict=True)
                )
                self.result["transport_absent"] = (
                    self.owner.diagnostic.transport is None
                )
                self.result["sources_absent"] = not self.owner.sources
                self.result["children_reaped"] = all(
                    child.returncode is not None for child in self.children
                )
                self.result["broker_socket_absent"] = not self.endpoint.exists()
            except Exception as error:
                error.add_note(json.dumps(self.result))
                raise
            finally:
                self.close_children()
        self.result["root_fds_closed"] = (
            len(list(Path("/proc/self/fd").iterdir())) == before
        )
        return self.result

    def close_children(self) -> None:
        """Reap every owned process and close every retained stream."""
        for child in self.children:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
            for stream in (child.stdin, child.stdout, child.stderr):
                if stream is not None:
                    stream.close()


def run(root: Path, profile: str) -> dict[str, object]:
    """Model installed paths/init and absent devices, not startup/authentication."""
    return StartupFixture(root, profile).run()


def main() -> None:
    """Keep root fixture effects in a disposable private runtime directory."""
    with tempfile.TemporaryDirectory(
        prefix="transport-startup-", dir="/run"
    ) as directory:
        sys.stdout.write(json.dumps(run(Path(directory), sys.argv[1])))


if __name__ == "__main__":
    main()
