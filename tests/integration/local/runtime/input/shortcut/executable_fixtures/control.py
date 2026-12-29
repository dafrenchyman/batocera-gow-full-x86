"""Exercise real Unix peers and owned control transitions without input devices."""

import json
import os
import select
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator, Mapping
from contextlib import closing, contextmanager
from pathlib import Path

import pytest

import batocera_gow.runtime.input.shortcut.peers as input_shortcut_peers
import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
import batocera_gow.runtime.input.shortcut.service as input_shortcut_service
from batocera_gow.runtime.input.child_process import no_new_privileges
from batocera_gow.runtime.input.confinement import (
    clear_capability_sets,
    confine_service,
)
from batocera_gow.runtime.input.inspection import stock_shortcut_inspection
from batocera_gow.runtime.input.process_pins import OwnedProcess
from tests.integration.local.runtime.input.shortcut import fixtures as modeled
from tests.integration.local.runtime.input.shortcut import service as controlled

MODULE = "tests.integration.local.runtime.input.shortcut.executable_fixtures.control"


def child_request(path: Path, payload: bytes, mode: str) -> None:
    """Connect only after actual identity selection so SO_PEERCRED is meaningful."""
    if mode.startswith("disconnect-"):
        confine_service(uid=1000, gid=1000, groups=[1000])
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
            channel.connect(str(path))
            if mode != "disconnect-before-request":
                channel.send(payload)
            sys.stdout.write("ready\n")
            sys.stdout.flush()
            if mode != "disconnect-before-request":
                sys.stdin.buffer.read(1)
            channel.close()
            sys.stdout.write("closed\n")
            sys.stdout.flush()
            sys.stdin.buffer.read()
        return
    if mode == "confined":
        confine_service(uid=1000, gid=1000, groups=[1000])
    elif mode == "root-group":
        confine_service(uid=1000, gid=1000, groups=[0, 1000])
    elif mode == "bounding-ceiling":
        os.setgroups([1000])
        os.setgid(1000)
        os.setuid(1000)
        clear_capability_sets()
        no_new_privileges()
    elif mode == "unconfined":
        os.setgroups([1000])
        os.setgid(1000)
        os.setuid(1000)
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
        channel.settimeout(5)
        channel.connect(str(path))
        channel.send(payload)
        try:
            data = channel.recv(65536)
        except ConnectionResetError:
            data = b""
        if data:
            json.loads(data)


def credentials(mode: str, root: Path) -> dict[str, object]:
    """Admit the actual socket peer, not a claimed PID or credential dictionary."""
    path = root / "control"
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(path))
        path.chmod(0o666)
        listener.listen(1)
        listener.settimeout(5)
        child = modeled.run_client(path, b'{"command":"start"}', mode)
        try:
            connection, _address = listener.accept()
            with connection:
                connection.settimeout(5)
                request = input_shortcut_protocol.packet(connection)
                try:
                    peer = input_shortcut_peers.admit_client(connection, 1000, 1000)
                except PermissionError:
                    result: dict[str, object] = {"accepted": False, "request": request}
                else:
                    try:
                        result = {
                            "accepted": True,
                            "peer_pid": peer.pid,
                            "expected_pid": child.pid,
                            "request": request,
                            "live": peer.valid(),
                        }
                    finally:
                        peer.close()
                result["status"] = {
                    name: value.strip()
                    for line in Path(f"/proc/{child.pid}/status")
                    .read_text()
                    .splitlines()
                    if ":" in line
                    for name, value in [line.split(":", 1)]
                    if name in {"CapBnd", "Groups", "NoNewPrivs"}
                }
                input_shortcut_protocol.send_packet(connection, {"ack": True})
        finally:
            modeled.reap(child)
    path.unlink()
    return result


def transitions(root: Path) -> dict[str, object]:
    """Drive real control requests through start/stop/clear and failed allocation."""
    final = modeled.FinalFixture(root / "final")
    initial = final.summary()
    configuration = root / "configuration"
    configuration.write_text("139")
    with (
        pytest.MonkeyPatch.context() as patch,
        closing(OwnedProcess(os.getpid())) as compositor,
    ):
        patch.setattr(
            input_shortcut_service, "StockShortcutGeneration", modeled.GenerationFixture
        )
        service = input_shortcut_service.StockShortcutService(
            root=root,
            uid=1000,
            gid=1000,
            groups=[1000],
            env={},
            final=final,
            compositor=compositor,
            check=lambda: None,
        )
        service.path.chmod(0o666)
        states: list[dict[str, object]] = []
        try:
            for operation in ("start", "start", "stop", "clear"):
                if len(states) == 1:
                    configuration.write_text("139,114")
                child = modeled.run_client(
                    service.path,
                    json.dumps({"command": operation}).encode(),
                    "confined",
                )
                try:
                    readable, _, _ = select.select([service.listener], [], [], 5)
                    if not readable:
                        message = "control client did not connect"
                        raise TimeoutError(message)
                    service.tick()
                finally:
                    modeled.reap(child)
                state = json.loads((root / "shortcut-state.json").read_text())
                states.append(
                    {
                        "state": state,
                        "resources": sorted(
                            path.name for path in root.glob("owned-generation-*")
                        ),
                    }
                )
            configuration.write_bytes(b"fail-after-allocation")
            child = modeled.run_client(service.path, b'{"command":"start"}', "confined")
            try:
                select.select([service.listener], [], [], 5)
                try:
                    service.tick()
                except OSError:
                    failed = True
                else:
                    failed = False
            finally:
                modeled.reap(child)
            return {
                "states": states,
                "constructor_failure_refused": failed,
                "failed_resources": [
                    path.name for path in root.glob("owned-generation-*")
                ],
                "same_final": final.summary() == initial
                and final.path.read_bytes() == b"unchanged-final",
            }
        finally:
            service.close()


def prepared_refusal(root: Path, mode: str) -> dict[str, object]:
    """Reject unsafe real prepared state before the modeled stock constructor."""
    before_fds = len(list(Path("/proc/self/fd").iterdir()))
    with controlled.protocol_service(root, "parent-action-only") as (
        service,
        final,
        kernel,
        processes,
    ):
        directory = kernel.directory
        first = directory / "event1.json"
        if mode == "prepared-count":
            for number in range(2, 258):
                path = directory / f"event{number}.json"
                path.write_bytes(b"{}")
                os.chown(path, 1000, 1000)
        elif mode == "prepared-total":
            first.write_bytes(b" " * 524289)
            second = directory / "event2.json"
            second.write_bytes(b" " * 524288)
            os.chown(second, 1000, 1000)
        elif mode == "prepared-size":
            first.write_bytes(b" " * 1048577)
        elif mode == "prepared-owner":
            os.chown(first, 0, 0)
            # Keep it readable after confinement so the owner check, not DAC,
            # refuses it even when the fixture inherits a private creation mask.
            first.chmod(0o644)
        elif mode == "prepared-links":
            os.link(first, directory / "linked")
        else:
            raise ValueError(mode)
        before = {path.name: path.read_bytes() for path in directory.glob("*.json")}
        with pytest.raises(ExceptionGroup):
            controlled.drive(service, "start")
        failure = (directory / "outcome.failure").read_text().splitlines()
        result: dict[str, object] = {
            "unchanged": before
            == {path.name: path.read_bytes() for path in directory.glob("*.json")},
            "same_final": final.valid(),
            "actions": failure[1:],
            "error": failure[0],
            "error_type": failure[0].split(":", 1)[0],
            "inactive": service.active is None,
        }
    result.update(
        reaped=all(process.poll() is not None for process in processes.children),
        control_absent=not service.path.exists(),
        socket_absent=not (directory / "evmapy.socket").exists(),
        grants_absent=not list(root.glob("shortcut-grant-*")),
        fds_closed=len(list(Path("/proc/self/fd").iterdir())) == before_fds,
    )
    return result


def prepared_clear(root: Path, mode: str) -> dict[str, object]:
    """Clear real prepared receipts after stop, preserving later foreign state."""
    before_fds = len(list(Path("/proc/self/fd").iterdir()))
    with controlled.protocol_service(root, "parent-action-only") as (
        service,
        final,
        kernel,
        processes,
    ):
        directory = kernel.directory
        for number in range(2, 7):
            path = directory / f"event{number}.json"
            path.write_bytes(b'{"actions":[]}')
            os.chown(path, 1000, 1000)
        controlled.drive(service, "start")
        active = service.active
        assert active is not None
        records = list(active.configuration)
        controlled.drive(service, "stop")
        stopped_records = list(service.configuration)
        if mode == "clear-preserve":
            (directory / "event2.json").write_bytes(b'{"actions":["new"]}')
            (directory / "event3.json").rename(directory / "saved")
            (directory / "event3.json").write_bytes(b'{"actions":[]}')
            os.chown(directory / "event3.json", 1000, 1000)
            (directory / "event4.json").unlink()
            (directory / "event4.json").symlink_to(directory / "saved")
            os.link(directory / "event5.json", directory / "linked")
            os.chown(directory / "event6.json", 0, 0)
            (directory / "unknown.json").write_bytes(b"unknown")
        controlled.drive(service, "clear")
        result: dict[str, object] = {
            "records": records,
            "stopped_records": stopped_records,
            "remaining": sorted(path.name for path in directory.glob("*.json")),
            "cleared_records": service.configuration,
            "clear_children": len(processes.children),
            "same_final": final.valid(),
            "saved": (directory / "saved").read_bytes().decode()
            if mode == "clear-preserve"
            else None,
            "changed": (directory / "event2.json").read_bytes().decode()
            if mode == "clear-preserve"
            else None,
            "symlink": (directory / "event4.json").is_symlink(),
            "unknown": (directory / "unknown.json").read_bytes().decode()
            if mode == "clear-preserve"
            else None,
        }
    result.update(
        reaped=all(process.poll() == 0 for process in processes.children),
        control_absent=not service.path.exists(),
        socket_absent=not (directory / "evmapy.socket").exists(),
        grants_absent=not list(root.glob("shortcut-grant-*")),
        fds_closed=len(list(Path("/proc/self/fd").iterdir())) == before_fds,
    )
    return result


def protocol(root: Path, mode: str) -> dict[str, object]:
    """Observe actual producer receipts consumed by parent start/state/stop/clear."""
    with controlled.protocol_service(root, mode) as (service, final, kernel, processes):
        initial = final.summary()
        controlled.drive(service, "start")
        state = json.loads((root / "shortcut-state.json").read_text())
        active = service.active
        assert active is not None
        assert active.child is not None
        deadline = time.monotonic() + 5
        while not (kernel.directory / "outcome.running").exists():
            if time.monotonic() >= deadline or active.child.poll() is not None:
                message = "stock processing"
                raise TimeoutError(message)
            time.sleep(0.01)
        running_notifications = list(kernel.notifications)
        controlled.drive(service, "stop")
        stopped = json.loads((root / "shortcut-state.json").read_text())
        controlled.drive(service, "clear")
        return {
            "state": state,
            "stopped": stopped,
            "notifications": kernel.notifications,
            "running_notifications": running_notifications,
            "actions": (kernel.directory / "outcome").read_text().splitlines(),
            "prepared_absent": not (kernel.directory / "event1.json").exists(),
            "socket_absent": not (kernel.directory / "evmapy.socket").exists(),
            "grant_absent": not list(root.glob("shortcut-grant-*")),
            "reaped": all(child.poll() == 0 for child in processes.children),
            "same_final": final.valid() and final.summary() == initial,
        }


def disconnected(root: Path, mode: str) -> dict[str, object]:  # noqa: C901, PLR0915 - synchronize real peer exit at each boundary while owning all processes.
    """Keep actual parent/helper/final resources alive across an abandoned CLI."""
    operation = mode.removeprefix("disconnect-after-") if "-after-" in mode else "start"
    with controlled.protocol_service(root, "parent-action-only") as (
        service,
        final,
        kernel,
        processes,
    ):
        controlled.drive(service, "start")
        if operation == "clear":
            controlled.drive(service, "stop")
        before = json.loads((root / "shortcut-state.json").read_text())
        initial = final.summary()
        child = subprocess.Popen(  # noqa: S603 - maintained confined CLI fixture with a synchronization pipe.
            [
                sys.executable,
                "-m",
                MODULE,
                "client",
                str(service.path),
                json.dumps({"command": operation}).encode().hex(),
                mode,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        assert child.stdin is not None
        assert child.stdout is not None

        def exit_client() -> None:
            assert child.stdin is not None
            assert child.stdout is not None
            child.stdin.write(b"x")
            child.stdin.flush()
            assert child.stdout.readline() == b"closed\n"
            child.stdin.close()
            child.stdin = None
            child.wait(timeout=5)

        original_inspection = stock_shortcut_inspection
        original_send = input_shortcut_protocol.send_packet

        @contextmanager
        def inspection(*, root: Path) -> Iterator[None]:
            with original_inspection(root=root):
                exit_client()
                yield

        def reply(channel: socket.socket, value: Mapping[str, object]) -> None:
            if value.get("ok") is True:
                exit_client()
            original_send(channel, value)

        try:
            assert child.stdout.readline() == b"ready\n"
            if mode == "disconnect-before-request":
                assert child.stdout.readline() == b"closed\n"
            elif mode == "disconnect-peer-gone":
                exit_client()
            with pytest.MonkeyPatch.context() as patch:
                if mode == "disconnect-before-dispatch":
                    patch.setattr(
                        input_shortcut_service, "stock_shortcut_inspection", inspection
                    )
                elif "-after-" in mode:
                    patch.setattr(input_shortcut_service, "send_packet", reply)
                service.tick()
            after = json.loads((root / "shortcut-state.json").read_text())
            service.tick()
            result: dict[str, object] = {
                "before": before,
                "after": after,
                "same_final": final.valid() and final.summary() == initial,
                "prepared_exists": (kernel.directory / "event1.json").exists(),
                "running_children": sum(
                    child.poll() is None for child in processes.children
                ),
            }
        finally:
            if child.stdin is not None:
                child.stdin.close()
                child.stdin = None
            modeled.reap(child)
    result["cleanup_reaped"] = all(child.poll() == 0 for child in processes.children)
    result["cleanup_grants_absent"] = not list(root.glob("shortcut-grant-*"))
    result["cleanup_socket_absent"] = not (kernel.directory / "evmapy.socket").exists()
    result["cleanup_control_absent"] = not service.path.exists()
    return result


def command_credentials() -> dict[str, object]:
    """Exec a genuine descendant after the production confinement helper."""
    result = subprocess.run(  # noqa: S603 - fixed fixture interpreter and script only.
        [sys.executable, "-m", MODULE, "command-parent"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        timeout=5,
        check=True,
    )
    value: object = json.loads(result.stdout)
    if not isinstance(value, dict):
        message = "command credential fixture returned no object"
        raise TypeError(message)
    return {str(key): item for key, item in value.items()}


def main() -> None:
    """Run one bounded fixture mode and publish its actual process observations."""
    if len(sys.argv) > 1 and sys.argv[1] == "client":
        child_request(Path(sys.argv[2]), bytes.fromhex(sys.argv[3]), sys.argv[4])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "command-parent":
        command = (
            Path(__file__).with_name("command_status.py").read_text(encoding="utf-8")
        )
        executable = str(Path(sys.executable).resolve())
        confine_service(uid=1000, gid=1000, groups=[1000])
        response = subprocess.run(  # noqa: S603 - fixed fixture exec inherits the confined app identity.
            [executable, "-c", command],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            timeout=5,
            check=True,
            close_fds=False,
        )
        sys.stdout.write(response.stdout.decode())
        sys.stdout.flush()
        return
    if os.geteuid() != 0:
        message = "numeric credential fixture requires bounded sudo"
        raise PermissionError(message)
    with tempfile.TemporaryDirectory(
        prefix="gow-shortcut-control-", dir="/run"
    ) as temporary:
        root = Path(temporary)
        root.chmod(0o755)
        result = (
            transitions(root)
            if sys.argv[1] == "transitions"
            else command_credentials()
            if sys.argv[1] == "command"
            else prepared_clear(root, sys.argv[1])
            if sys.argv[1].startswith("clear-")
            else prepared_refusal(root, sys.argv[1])
            if sys.argv[1].startswith("prepared-")
            else protocol(root, sys.argv[1])
            if sys.argv[1].startswith("parent-")
            else disconnected(root, sys.argv[1])
            if sys.argv[1].startswith("disconnect-")
            else credentials(sys.argv[1], root)
        )
        sys.stdout.write(json.dumps(result) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
