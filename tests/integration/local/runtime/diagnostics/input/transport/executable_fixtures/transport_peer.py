"""Run real credentialed receiver requests from an app-readable installed tree."""

import json
import os
import signal
import socket
import struct
import subprocess
import sys
from collections.abc import Mapping
from contextlib import ExitStack, closing, suppress
from functools import partial
from pathlib import Path
from types import FrameType
from typing import NoReturn, override
from unittest.mock import patch

import batocera_gow.runtime.input.shortcut.client as input_shortcut_client
import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from batocera_gow.runtime import integration, resources
from batocera_gow.runtime.diagnostics.frontend.identity import confined_process
from batocera_gow.runtime.diagnostics.input.receiver import (
    consumer_process as receiver_consumer_process,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    consumers as receiver_consumers,
)
from batocera_gow.runtime.diagnostics.input.receiver import control as receiver_control
from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence as receiver_evidence,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    legacy_source as receiver_source,
)
from batocera_gow.runtime.diagnostics.input.receiver import probe as receiver_probe
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.input.confinement import (
    clear_capability_sets,
    confine_service,
)
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.selection import profile_selection


def exchange(path: Path, value: dict[str, object]) -> dict[str, object]:
    """Exchange one actual bounded packet over the production Unix endpoint."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
        channel.settimeout(12)
        channel.connect(str(path))
        input_shortcut_protocol.send_packet(channel, value)
        return input_shortcut_protocol.packet(channel)


def legacy_request(
    value: Mapping[str, object], *, path: Path, owner: OwnedProcess
) -> dict[str, object]:
    """Map only a live, kernel-authenticated fixture root owner to container PID1."""
    original = socket.socket.getsockopt

    def credentials(
        connection: socket.socket, level: int, option: int, length: int = 0
    ) -> bytes | int:
        observed = original(connection, level, option, length)
        if (level, option) != (socket.SOL_SOCKET, socket.SO_PEERCRED):
            return observed
        if not isinstance(observed, bytes):
            message = "Fixture endpoint credentials are not a kernel record"
            raise PermissionError(message)
        pid, uid, gid = struct.unpack("3i", observed)
        if (pid, uid) != (owner.pid, 0) or not owner.valid():
            message = "Fixture endpoint is not the pinned live root Broker"
            raise PermissionError(message)
        return struct.pack("3i", 1, uid, gid)

    with patch.object(socket.socket, "getsockopt", credentials):
        return input_shortcut_client.request(value, path=path)


def batch(path: Path, mode: str) -> None:
    """Drop root before exercising the fixed admission and preparation requests."""
    if mode != "legacy-wrong-credentials":
        confine_service(uid=1000, gid=1000, groups=[1000])
    requests: list[dict[str, object]] = [
        {"command": "suite-pad", "operation": "create"},
        {
            "command": "suite-pad",
            "operation": "edge",
            "type": 1,
            "code": 304,
            "value": 1,
        },
        {"command": "suite-pad", "operation": "close"},
    ]
    if mode.startswith("prepare-"):
        requests = [
            requests[0],
            {"command": "transport-diagnostic", "operation": "prepare"},
        ]
    if mode.startswith("legacy-"):
        requests = [{"command": "prepare-transport-diagnostic"}]
    if mode == "legacy-early-complete":
        requests = [{"command": "transport-diagnostic", "operation": "complete"}]
    if mode == "legacy-arbitrary-target":
        requests = [{"command": "prepare-transport-diagnostic", "pid": 1, "fd": 0}]
    replies: list[dict[str, object]] = []
    for value in requests:
        response = exchange(path, value)
        replies.append(response)
        if not response.get("ok"):
            break
    sys.stdout.write(json.dumps(replies))


def legacy_sources(
    resources: ExitStack,
) -> tuple[subprocess.Popen[bytes], dict[str, int]]:
    """Create the app's actual pad and stock-child creator in its own ancestry."""
    root = Path(os.environ["LEGACY_FIXTURE_ROOT"]) / "stock"
    pad = os.open(root / "app-pad.creator", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
    resources.callback(os.close, pad)
    source = os.open(
        root / "app-source.creator", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600
    )
    parent, channel = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        child = subprocess.Popen(  # noqa: S603 - fixed sibling fixture and real inherited creator descriptors.
            [
                sys.executable,
                str(Path(__file__)),
                "holder",
                str(channel.fileno()),
                str(source),
            ],
            pass_fds=(channel.fileno(), source),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
        )
        resources.callback(close_legacy_source, child)
        channel.close()
        parent.settimeout(5)
        if input_shortcut_protocol.packet(parent) != {"creator": source}:
            message = "App-owned shortcut creator did not become ready"
            raise RuntimeError(message)
        return child, {
            "pid": os.getpid(),
            "pad_fd": pad,
            "source_pid": child.pid,
            "source_fd": source,
        }
    finally:
        channel.close()
        parent.close()
        os.close(source)


def close_legacy_source(child: subprocess.Popen[bytes]) -> None:
    """Reap only the actual app-owned Popen after any socket failure."""
    if child.poll() is None:
        child.terminate()
    try:
        child.wait(timeout=3)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=3)


class FocusConsumers(receiver_consumers.ConsumerDiagnostic):
    """Model only external focus ownership using the actual covering child pin."""

    @override
    def new_consumer(self, role: str) -> receiver_consumer_process.ConsumerProcess:
        """Launch the maintained consumer with selected producer provenance."""
        process = super().new_consumer(role)
        if role == "cover":
            if process.pin is None:
                message = "Cover consumer has no real pidfd"
                raise RuntimeError(message)
            marker = Path(os.environ["TRANSPORT_FIXTURE_PHASE"])
            marker.with_name("foreground-unfocus-while").write_text(
                json.dumps({"pid": process.pin.pid, "start": process.pin.start}),
                encoding="ascii",
            )
        return process


def legacy_consumers(
    path: Path,
    child: subprocess.Popen[bytes],
    final: dict[str, object],
) -> dict[str, object]:
    """Run the actual consumer algorithm against real Broker requests and children."""
    root = Path(os.environ["LEGACY_FIXTURE_ROOT"])
    owner = receiver_probe.Probe()
    owner.output = root / "stock/transport-probe.json"
    owner.evmapy = child
    owner.source_records.append(final)
    resources.RUNTIME_ROOT = root
    receiver_source.EVMAPY = root / "stock"
    os.environ["DISPLAY"] = ":0"
    driver = FocusConsumers(
        owner=owner,
        mode=ProducerMode(width=320, height=240, refresh=60),
        backend="x11",
        selection=profile_selection("batocera-v43.1-generic"),
    )
    driver.consumer_result["receiver"] = confined_process(
        pid=os.getpid(),
        uid=os.getuid(),
        gid=os.getgid(),
        ancestor=int(os.environ["LEGACY_FIXTURE_BROKER_PID"]),
        selection=profile_selection("batocera-v43.1-generic"),
    )
    driver.consumer_result["producer_observation"] = {
        "source": "gamescope-environment",
        "display": ":0",
        "dimensions": [320, 240],
        "producer": {"width": 320, "height": 240, "refresh": 60},
    }

    with (
        closing(OwnedProcess(int(os.environ["LEGACY_FIXTURE_BROKER_PID"]))) as broker,
        patch.object(
            receiver_control,
            "native_request",
            partial(legacy_request, path=path, owner=broker),
        ),
        suppress(receiver_evidence.ProbeError),
    ):
        driver.run_consumers()
    report: dict[str, object] = {"consumer_report": "native-transport-consumers.json"}
    for row in driver.consumer_cases:
        if "source_wait" in row:
            report["source_wait"] = row["source_wait"]
    return report


def legacy_interactive(path: Path) -> None:
    """Keep creator ownership and real source wait with the admitted application."""
    sys.executable = os.environ["LEGACY_FIXTURE_PYTHON"]
    os.environ["PYTHONPATH"] = str(Path(os.environ["LEGACY_FIXTURE_ROOT"]) / "python")
    with ExitStack() as resources:
        child, identity = legacy_sources(resources)
        sys.stdout.write(json.dumps({"owner": identity}) + "\n")
        sys.stdout.flush()
        for line in sys.stdin:
            reply: dict[str, object]
            value: object = json.loads(line)
            if not isinstance(value, dict):
                raise TypeError(value)
            if value == {"fixture": "wait-source"}:
                reply = {
                    "source_wait": {
                        "pid": child.pid,
                        "returncode": child.wait(timeout=2),
                        "forced_kill": False,
                    }
                }
            elif value.get("fixture") == "run-consumers":
                final = value.get("final")
                if not isinstance(final, dict):
                    raise TypeError(final)
                reply = legacy_consumers(path, child, final)
            else:
                reply = exchange(path, value)
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


def interactive(path: Path) -> None:
    """Keep the exact confined compositor descendant alive across all phases."""
    for line in sys.stdin:
        value: object = json.loads(line)
        if not isinstance(value, dict):
            raise TypeError(value)
        sys.stdout.write(json.dumps(exchange(path, value)) + "\n")
        sys.stdout.flush()


def hold_creator(channel_fd: int, descriptor: int) -> None:
    """Retain a real inherited creator until the actual root diagnostic kills it."""
    with socket.socket(fileno=channel_fd) as channel:
        input_shortcut_protocol.send_packet(channel, {"creator": descriptor})
        while True:
            signal.pause()


def send_helper(channel_fd: int, writers: list[int]) -> None:
    """Write to the real helper creator, forwarding only through a live final."""
    event = struct.Struct("llHHi")
    creator = int(os.environ["LEGACY_FIXTURE_HELPER_FD"])

    def stop(_number: int, _frame: FrameType | None) -> None:
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    if executable := os.environ.get("LEGACY_FIXTURE_HELPER_EXEC"):

        def replace_executable(_number: int, _frame: FrameType | None) -> None:
            inherit_creator = True
            os.set_inheritable(creator, inherit_creator)
            os.execv(executable, [executable, "30"])  # noqa: S606 - selected owned test executable; argv-only same-PID exec.

        signal.signal(signal.SIGUSR1, replace_executable)
    with (
        closing(OwnedProcess(int(os.environ["LEGACY_FIXTURE_FINAL_PID"]))) as final,
        socket.socket(fileno=channel_fd) as channel,
    ):

        def write(value: int) -> None:
            os.write(creator, event.pack(0, 0, 1, 139, value))
            # Stock evmapy has gone after remove-final. Releasing the independent
            # helper source still succeeds, but cannot reach its destroyed final.
            if final.valid():
                for descriptor in writers:
                    os.write(descriptor, event.pack(0, 0, 1, 57, value))

        try:
            write(1)
            input_shortcut_protocol.send_packet(channel, {"written": True})
            while True:
                signal.pause()
        finally:
            write(0)


def dispatch(root: Path) -> int:
    """Enter the actual dispatcher as the app, then exec the staged receiver."""
    executable = Path("/proc/self/exe").readlink()
    if os.environ["LEGACY_STARTUP_CREDENTIALS"] == "inherited":
        os.setgroups([0, 1000])
        os.setgid(1000)
        os.setuid(1000)
        clear_capability_sets()
    else:
        confine_service(uid=1000, gid=1000, groups=[1000])
    real_exec = os.execv

    def image_exec(path: str, argv: list[str]) -> NoReturn:
        if path != "/usr/bin/python3":
            raise ValueError(path)
        real_exec(executable, argv)

    def image_publish(path: Path, value: dict[str, object]) -> None:
        resources.publish_json(root / "evidence" / path.name, value)

    with (
        patch.object(integration, "RUNTIME_ROOT", root),
        patch.object(integration, "publish_json", image_publish),
        patch.object(os, "execv", image_exec),
    ):
        return integration.main()


def startup(path: Path) -> None:
    """Announce real confined readiness before the host supplies any grant."""
    sys.stdout.write(
        json.dumps(
            {
                "ready": True,
                "case": os.environ["GOW_INTEGRATION_CASE"],
                "receiver": os.environ.get("GOW_INPUT_TRIAL_CASE"),
            }
        )
        + "\n"
    )
    sys.stdout.flush()
    interactive(path)


def main() -> None:
    """Use the same literal installed command line checked by root admission."""
    installed = Path(__file__)
    endpoint = installed.with_name("shortcut-control")
    if installed.name == "integration.py":
        raise SystemExit(dispatch(installed.parent))
    mode = os.environ.get("LEGACY_FIXTURE_BATCH")
    if mode is not None:
        batch(endpoint, mode)
        return
    if len(sys.argv) == 1:
        if "LEGACY_STARTUP_CREDENTIALS" in os.environ:
            startup(endpoint)
        elif os.environ.get("LEGACY_FIXTURE_OWNER") == "1":
            legacy_interactive(endpoint)
        else:
            interactive(endpoint)
        return
    if sys.argv[1] == "holder":
        hold_creator(int(sys.argv[2]), int(sys.argv[3]))
        return
    if sys.argv[1] == "api":
        confine_service(uid=1000, gid=1000, groups=[1000])
        send_helper(int(sys.argv[2]), [int(value) for value in sys.argv[3:]])
        return
    if sys.argv[1] != "peer":
        raise ValueError(sys.argv[1])
    path = Path(sys.argv[2])
    if len(sys.argv) == 4:
        batch(path, sys.argv[3])
    else:
        interactive(path)


if __name__ == "__main__":
    main()
