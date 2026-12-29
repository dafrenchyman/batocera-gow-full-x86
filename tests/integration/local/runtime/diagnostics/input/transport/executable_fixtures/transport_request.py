"""Exercise the production request parser and pinned fixture credential adapter.

These wire-fault controls are not Broker/device or installed-image acceptance.
The separate lifecycle regression uses the real Broker and all eight phases.
"""

import json
import os
import select
import socket
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from batocera_gow.runtime.input.confinement import confine_service
from batocera_gow.runtime.input.process_pins import OwnedProcess

from .transport_peer import (
    legacy_request,
)


def server(path: Path, mode: str) -> None:
    """Serve one bounded literal wire response from an independently owned process."""
    if mode == "wrong-uid":
        confine_service(uid=1000, gid=1000, groups=[1000])
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(path))
        path.chmod(0o666)
        listener.listen(1)
        listener.settimeout(5)
        sys.stdout.write("ready\n")
        sys.stdout.flush()
        channel, _address = listener.accept()
        with channel:
            channel.settimeout(5)
            data = channel.recv(65536)
            if not data:
                return
            if json.loads(data) != {"command": "prepare-transport-diagnostic"}:
                message = "Client sent a different operation"
                raise ValueError(message)
            if mode == "malformed":
                channel.send(b"[]")
            elif mode == "missing-command":
                input_shortcut_protocol.send_packet(
                    channel, {"ok": True, "phase": "prepared"}
                )
            elif mode == "wrong-command":
                input_shortcut_protocol.send_packet(
                    channel, {"ok": True, "command": "transport-diagnostic"}
                )
            elif mode == "refused":
                input_shortcut_protocol.send_packet(
                    channel, {"ok": False, "error": "wire refusal"}
                )
            elif mode != "closed":
                input_shortcut_protocol.send_packet(
                    channel,
                    {
                        "ok": True,
                        "command": "prepare-transport-diagnostic",
                        "phase": "prepared",
                    },
                )


def client(path: Path, mode: str, owner_pid: int) -> None:
    """Drop privilege before production authentication, parsing and reply validation."""
    with closing(OwnedProcess(owner_pid)) as owner:
        if mode == "stale-owner":
            owner.start += 1
        confine_service(uid=1000, gid=1000, groups=[1000])
        try:
            response = legacy_request(
                {"command": "prepare-transport-diagnostic"}, path=path, owner=owner
            )
        except (OSError, ValueError, RuntimeError) as error:
            result: dict[str, object] = {
                "accepted": False,
                "error_type": type(error).__name__,
                "error": str(error),
            }
        else:
            result = {"accepted": True, "response": response}
        sys.stdout.write(json.dumps(result))


def run(root: Path, mode: str) -> dict[str, object]:
    """Own both socket processes and retain independent exit/socket cleanup facts."""
    root.chmod(0o755)
    if mode == "wrong-uid":
        os.chown(root, 1000, 1000)
    path = root / "control"
    command = [
        sys.executable,
        "-m",
        "tests.integration.local.runtime.diagnostics.input.transport.executable_fixtures.transport_request",
    ]
    server_child = subprocess.Popen(  # noqa: S603 - fixed fixture roles and exclusively owned socket path.
        [*command, "server", str(path), mode],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        if (
            server_child.stdout is None
            or not select.select([server_child.stdout], [], [], 5)[0]
        ):
            message = "Owned socket server did not become ready"
            raise TimeoutError(message)
        if server_child.stdout.readline() != b"ready\n":
            message = "Owned socket server exited before readiness"
            raise RuntimeError(message)
        owner_pid = os.getpid() if mode == "wrong-owner" else server_child.pid
        child = subprocess.run(  # noqa: S603 - fixed fixture client with real numeric credentials and pinned server PID.
            [*command, "client", str(path), mode, str(owner_pid)],
            capture_output=True,
            timeout=8,
            check=False,
        )
        if child.returncode or child.stderr:
            raise RuntimeError((child.returncode, child.stderr))
        value: object = json.loads(child.stdout)
        if not isinstance(value, dict):
            raise TypeError(value)
        result = {str(key): item for key, item in value.items()}
        stdout, stderr = server_child.communicate(timeout=5)
        if server_child.returncode or stdout or stderr:
            raise RuntimeError((server_child.returncode, stdout, stderr))
    finally:
        if server_child.poll() is None:
            server_child.kill()
        server_child.communicate(timeout=5)
        for stream in (server_child.stdout, server_child.stderr):
            if stream is not None:
                stream.close()
        path.unlink(missing_ok=True)
    result.update(
        server_reaped=server_child.returncode == 0, socket_absent=not path.exists()
    )
    return result


def main() -> None:
    """Run a fixed server/client role or all stock-interpreter wire controls."""
    role = sys.argv[1]
    if role == "server":
        server(Path(sys.argv[2]), sys.argv[3])
    elif role == "client":
        client(path=Path(sys.argv[2]), mode=sys.argv[3], owner_pid=int(sys.argv[4]))
    else:
        environment: dict[str, object] = {}
        if role == "all":
            environment = {
                "python": sys.version,
                "limits_before_cases": {
                    name: (Path("/sys/fs/cgroup") / name).read_text().strip()
                    for name in ("memory.max", "memory.swap.max", "cpu.max", "pids.max")
                },
            }
        modes = (
            (
                "valid",
                "missing-command",
                "wrong-command",
                "refused",
                "malformed",
                "closed",
                "wrong-owner",
                "wrong-uid",
                "stale-owner",
            )
            if role == "all"
            else (role,)
        )
        results = {}
        for mode in modes:
            with tempfile.TemporaryDirectory(
                prefix="transport-request-", dir="/run"
            ) as directory:
                results[mode] = run(Path(directory), mode)
        sys.stdout.write(
            json.dumps(
                {**environment, "cases": results} if role == "all" else results[role]
            )
        )


if __name__ == "__main__":
    main()
