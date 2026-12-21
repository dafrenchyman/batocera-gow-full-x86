"""Exercise installed receiver admission over real credentialed Unix packets."""

import base64
import json
import os
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack, closing
from pathlib import Path
from typing import override

import pytest

from batocera_gow.runtime import input_transport as broker_module
from batocera_gow.runtime import legacy_input as supervision
from batocera_gow.runtime import native_keyboard as keyboard
from batocera_gow.runtime import native_transport_diagnostic as diagnostic
from batocera_gow.runtime import stock_shortcut_service as shortcut
from batocera_gow.runtime.input_transport import OwnedProcess, node_identity
from batocera_gow.runtime.integration_cases import native_session_command
from batocera_gow.runtime.native_gamepad import PadEdges, SessionGamepad
from batocera_gow.runtime.native_stock_lifecycle import StockGameLifecycle
from batocera_gow.runtime.selection import LEGACY_SELECTION
from tests.integration.local.native_executable_fixtures.shortcut_control import (
    FinalFixture,
)


class KernelPad(SessionGamepad):
    """Model only kernel creation with a real exclusively owned file and FD."""

    def __init__(self, *, gid: int, root: Path) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Create observable kernel-boundary resources, never an echo response."""
        del gid
        self.path = root / "modeled-pad"
        self.descriptor = os.open(
            self.path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600
        )
        self.identity = node_identity(os.fstat(self.descriptor))
        self.definition = {"guide_code": 316, "start_code": 315}
        self.edges = PadEdges(writer=self, buttons=[304, 315, 316], axes=[], hats=[])

    def write(self, etype: int, code: int, value: int, /) -> None:
        """Record the actual accepted fixed-pad edge in an owned file."""
        os.write(self.descriptor, json.dumps([etype, code, value]).encode() + b"\n")

    def syn(self) -> None:
        """Record the actual frame boundary."""
        os.write(self.descriptor, b"syn\n")

    @override
    def state(self) -> dict[str, object]:
        return {
            "identity": list(node_identity(os.fstat(self.descriptor))),
            "size": os.fstat(self.descriptor).st_size,
        }

    @override
    def close(self) -> None:
        if self.descriptor >= 0:
            self.edges.neutral()
            os.close(self.descriptor)
            self.descriptor = -1
            if node_identity(self.path.stat()) == self.identity:
                self.path.unlink()


class StockBoundary(StockGameLifecycle):
    """Model only stock bus/kernel admission around actual root file ownership."""

    @override
    def final_state(self) -> tuple[dict[str, object], list[dict[str, object]]]:
        return self.final.summary(), [{"fd": 91, "node_identity": [1, 2, 3]}]

    @override
    def state(self) -> dict[str, object]:
        return {"numeric_context": ["emulationstation", {"menu": 57}]}


def install_peer(
    root: Path, *, name: str = "transport_probe.py"
) -> tuple[Path, dict[str, str]]:
    """Stage installed package bytes where the actual app UID can read them."""
    library = root / "python"
    library.mkdir(mode=0o755)
    library.chmod(0o755)
    shutil.copytree(
        Path(shortcut.__file__).resolve().parents[1],
        library / "batocera_gow",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    installed = root / name
    shutil.copyfile(Path(__file__).with_name("transport_peer.py"), installed)
    installed.chmod(0o644)
    return installed, dict(os.environ, PYTHONPATH=str(library))


def legacy_dispatch_command(
    root: Path, case_id: str = "transport/lifecycle"
) -> list[str]:
    """Keep the maintained host CMD and substitute only the staged asset path."""
    return [
        str(root / "entrypoint.sh"),
        *native_session_command(case_id, root=root),
    ]


def stage_admission_binding(
    root: Path,
    mode: str,
) -> tuple[Path, Path, dict[str, str], dict[str, int]]:
    """Seed the local request and return home, control and identity inputs."""
    home = root / "home"
    home.mkdir()
    control = home / ".native-control"
    control.mkdir(mode=0o700)
    owner_marker = "owned-receiver"
    (home / ".native-owner").write_text(owner_marker, encoding="utf-8")
    init = {"start_time_ticks": 987}
    env = {
        "GOW_NATIVE_TRANSPORT": "stock-eight",
        "GOW_NATIVE_TRANSPORT_RUN": "receiver-test",
        "GOW_NATIVE_TRANSPORT_IMAGE": "sha256:" + "1" * 64,
        "GOW_NATIVE_TRANSPORT_BUILD_ID": "3" * 32,
        "GOW_NATIVE_TRANSPORT_OWNER": owner_marker,
    }
    binding = {
        "schema": 1,
        "run_id": "receiver-test",
        "image": env["GOW_NATIVE_TRANSPORT_IMAGE"],
        "build_id": env["GOW_NATIVE_TRANSPORT_BUILD_ID"],
        "container_id": "4" * 64,
        "token": owner_marker,
        "home": keyboard.filesystem_identity(home.stat()),
        "control": keyboard.filesystem_identity(control.stat()),
        "init": init,
    }
    request = control / "transport-request.json"
    request.write_text(json.dumps(binding), encoding="utf-8")
    request.chmod(0o644 if mode == "unsafe-mode" else 0o600)
    (control / "lease").write_text(
        json.dumps({"expires": time.monotonic() + (-1 if mode == "expired" else 30)}),
        encoding="utf-8",
    )
    if mode == "unbound":
        env = {}
    return home, control, env, init


def _receiver_result(
    service: shortcut.StockShortcutService,
    child: subprocess.Popen[bytes],
    root: Path,
    mode: str,
) -> dict[str, object]:
    control = root / "home/.native-control"
    final = service.final
    steps = 3 if mode == "valid" else 2 if mode.startswith("prepare-") else 1
    for _step in range(steps):
        if not select.select([service.listener], [], [], 5)[0]:
            if child.poll() is None:
                child.kill()
            _stdout, stderr = child.communicate(timeout=5)
            message = "Receiver fixture did not connect: " + stderr.decode(
                "utf-8", "replace"
            )
            raise TimeoutError(message)
        service.tick()
    stdout, stderr = child.communicate(timeout=5)
    if child.returncode or stderr:
        raise RuntimeError((child.returncode, stderr))
    result: dict[str, object] = {
        "responses": json.loads(stdout),
        "pad_absent": not (root / "modeled-pad").exists(),
        "same_final": final.valid(),
        "receiver_pid": service.receiver_owner.pid if service.receiver_owner else None,
        "actual_peer_pid": child.pid,
    }
    if mode.startswith("prepare-"):
        durable = control / "transport-result.json"
        info = durable.stat()
        result.update(
            durable=base64.b64encode(durable.read_bytes()).decode(),
            runtime=base64.b64encode(
                (root / diagnostic.RECEIPT_NAME).read_bytes()
            ).decode(),
            owner=[info.st_uid, info.st_gid],
            mode=info.st_mode & 0o777,
            nlink=info.st_nlink,
        )
    return result


def _close_receiver(
    service: shortcut.StockShortcutService,
    child: subprocess.Popen[bytes],
    primary: BaseException | None,
) -> None:
    failures: list[BaseException] = []
    try:
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=5)
    except Exception as error:  # noqa: BLE001 - retain every independent owned cleanup failure alongside the primary.
        failures.append(error)
    try:
        service.close()
    except Exception as error:  # noqa: BLE001 - retain every independent owned cleanup failure alongside the primary.
        failures.append(error)
    if failures:
        if primary is not None:
            failures.insert(0, primary)
        message = "Receiver fixture and independent cleanup failures"
        raise BaseExceptionGroup(message, failures) from None


def run(root: Path, mode: str) -> dict[str, object]:
    """Drive the production service, replacing only installed/kernel/init seams."""
    home, control, env, init = stage_admission_binding(root, mode)
    installed, peer_env = install_peer(
        root,
        name="arbitrary_probe.py" if mode == "wrong-command" else "transport_probe.py",
    )
    root.chmod(0o755)
    actual_samefile = Path.samefile

    def samefile(path: Path, other: str | os.PathLike[str]) -> bool:
        if (
            str(path).startswith("/proc/")
            and path.name == "exe"
            and str(other) == "/usr/bin/python3"
        ):
            return actual_samefile(path, sys.executable)
        return actual_samefile(path, other)

    with ExitStack() as resources, pytest.MonkeyPatch.context() as patches:
        ancestor = (
            resources.enter_context(
                subprocess.Popen(  # noqa: S603 - fixed owned sleep fixture under the current interpreter.
                    [sys.executable, str(Path(__file__).with_name("sleep_child.py"))],
                )
            )
            if mode == "wrong-ancestor"
            else None
        )
        if ancestor is not None:
            resources.callback(ancestor.terminate)
        compositor = resources.enter_context(
            closing(OwnedProcess(ancestor.pid if ancestor is not None else os.getpid()))
        )
        patches.setattr(keyboard, "native_init_identity", lambda: init)
        patches.setattr(diagnostic, "HOME", home)
        patches.setattr(shortcut, "RUNTIME_ROOT", root)
        patches.setattr(shortcut, "SessionGamepad", KernelPad)
        patches.setattr(Path, "samefile", samefile)
        final = FinalFixture(root / "final")
        service = shortcut.StockShortcutService(
            root=root,
            uid=1000,
            gid=1000,
            groups=[1000],
            env={},
            final=final,
            compositor=compositor,
            check=lambda: None,
            diagnostic_env=env,
        )
        if mode.startswith("prepare-"):
            service.stock = StockBoundary(
                root=root,
                uid=1000,
                gid=1000,
                env={},
                final=final,
                compositor=compositor,
                check=lambda: None,
            )
        if mode == "prepare-foreign":
            (control / "transport-result.json").write_bytes(b"foreign root receipt\n")
            (control / "transport-result.json").chmod(0o600)
        child = subprocess.Popen(  # noqa: S603 - installed owned receiver bytes under the explicitly resolved fixture interpreter.
            ["/usr/bin/python3", str(installed), "peer", str(service.path), mode],
            executable=str(Path(sys.executable).resolve()),
            env=peer_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        primary: BaseException | None = None
        try:
            result = _receiver_result(service, child, root, mode)
        except BaseException as error:
            primary = error
            raise
        else:
            return result
        finally:
            _close_receiver(service, child, primary)


def legacy_peer_replies(
    owner: supervision.Broker,
    listener: socket.socket,
    child: subprocess.Popen[bytes],
    mode: str,
) -> object:
    """Wait for the real peer and preserve its credential-dependent refusal."""
    if not select.select([listener], [], [], 5)[0]:
        message = "Actual legacy peer never connected"
        raise TimeoutError(message)
    owner.tick_diagnostic()
    stdout, stderr = child.communicate(timeout=5)
    if mode == "legacy-wrong-credentials":
        if child.returncode == 0:
            message = "Wrong-credential legacy peer received a reply"
            raise RuntimeError(message)
        return []
    if child.returncode != 0 or stderr:
        raise RuntimeError(stderr.decode("utf-8", "replace"))
    return json.loads(stdout)


def prepare_legacy_peer(root: Path, mode: str) -> tuple[Path, dict[str, str]]:
    """Stage the selected peer command and immutable profile before admission."""
    installed, peer_env = install_peer(
        root,
        name="arbitrary_probe.py"
        if mode == "legacy-wrong-command"
        else "transport_probe.py",
    )
    root.chmod(0o755)
    selection = root / "image-selection.json"
    selection.write_text(json.dumps(LEGACY_SELECTION.record()), encoding="utf-8")
    selection.chmod(0o444)
    return installed, peer_env


def legacy_control_command(installed: Path, mode: str) -> tuple[list[str], bool]:
    """Select an exact host command or a known negative startup control."""
    root = installed.parent
    wrong_cases = {
        "legacy-frontend-dispatch": "frontend/full",
        "legacy-unknown-receiver": "receivers/unknown",
    }
    command = legacy_dispatch_command(
        root, wrong_cases.get(mode, "transport/lifecycle")
    )
    if mode == "legacy-old-manifest":
        command[-1] = "0"
        return command, False
    if mode == "legacy-raw-command":
        return [str(root / "entrypoint.sh"), "/usr/bin/python3", str(installed)], False
    return command, mode not in wrong_cases


def run_legacy_packet(
    *, owner: supervision.Broker, installed: Path, peer_env: dict[str, str], mode: str
) -> dict[str, object]:
    """Use a real child, admission tree and Unix exchange on the opened endpoint."""
    listener, path = owner.diagnostic_listener, owner.diagnostic_path
    if listener is None or path is None:
        message = "Owned legacy diagnostic endpoint was not created"
        raise RuntimeError(message)
    listener_fd = listener.fileno()
    argv = ["/usr/bin/python3", str(installed)]
    if mode == "legacy-extra-argv":
        argv.append("unexpected")
    with subprocess.Popen(  # noqa: S603 - exact installed fixture peer, fixed numeric confinement in the child.
        argv,
        executable=str(Path(sys.executable).resolve()),
        env=dict(peer_env, LEGACY_FIXTURE_BATCH=mode),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as child:
        try:
            owner.tree = broker_module.ProcessTree(child)
            with closing(owner.tree):
                replies = legacy_peer_replies(
                    owner=owner, listener=listener, child=child, mode=mode
                )
            result = {
                "responses": replies,
                "transport_absent": owner.transport is None,
                "sources_absent": not owner.sources,
                "child_returncode": child.returncode,
            }
            owner.close_diagnostic_control()
            result["socket_absent"] = not path.exists()
            try:
                os.fstat(listener_fd)
            except OSError:
                result["listener_closed"] = True
            else:
                result["listener_closed"] = False
        finally:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
    return result


def run_legacy(root: Path, mode: str) -> dict[str, object]:
    """Refuse real legacy Unix actors before any source or destruction authority."""
    home, _control, env, init = stage_admission_binding(root, "valid")
    installed, peer_env = prepare_legacy_peer(root, mode)
    real_samefile = Path.samefile

    def samefile(path: Path, other: str | os.PathLike[str]) -> bool:
        if (
            str(path).startswith("/proc/")
            and path.name == "exe"
            and str(other) == "/usr/bin/python3"
        ):
            return real_samefile(path, sys.executable)
        return real_samefile(path, other)

    command, admitted = legacy_control_command(installed, mode)
    owner = supervision.Broker(
        command=command,
        identity=(1000, 1000),
        process_factory=broker_module.start_process,
        monotonic=time.monotonic,
        sleep=time.sleep,
    )
    before = len(list(Path("/proc/self/fd").iterdir()))
    with ExitStack() as resources, pytest.MonkeyPatch.context() as patches:
        patches.setattr(keyboard, "native_init_identity", lambda: init)
        patches.setattr(diagnostic, "HOME", home)
        patches.setattr(supervision, "RUNTIME_ROOT", root)
        patches.setattr(shortcut, "ROOT", root)
        patches.setattr(Path, "samefile", samefile)
        for name, value in env.items():
            patches.setenv(name, value)
        owner.worker_identity = resources.enter_context(
            closing(OwnedProcess(os.getpid()))
        )
        resources.callback(owner.close_diagnostic_control)
        owner.open_diagnostic_control()
        if not admitted:
            return {
                "listener_absent": owner.diagnostic_listener is None,
                "socket_absent": not (root / "shortcut-control").exists(),
            }
        result = run_legacy_packet(
            owner=owner, installed=installed, peer_env=peer_env, mode=mode
        )
    result["root_fds_closed"] = len(list(Path("/proc/self/fd").iterdir())) == before
    return result


def main() -> None:
    """Keep all file and process effects in a disposable owned directory."""
    with tempfile.TemporaryDirectory(
        prefix="native-receiver-admission-", dir="/run"
    ) as directory:
        mode = sys.argv[1]
        result = (
            run_legacy(Path(directory), mode)
            if mode.startswith("legacy-")
            else run(Path(directory), mode)
        )
        sys.stdout.write(json.dumps(result))


if __name__ == "__main__":
    main()
