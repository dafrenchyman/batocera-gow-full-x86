"""Exercise native session dependency lifetimes and private udev ownership."""

import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import TextIO

import pytest

import batocera_gow.runtime.input.shortcut.service as input_shortcut_service
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session import labwc, labwc_processes, labwc_services
from batocera_gow.runtime.session.labwc import NativeSession
from batocera_gow.runtime.session.process import launch_process
from tests.integration.local.runtime.session.native_display_fixtures import (
    OwnedFinal,
    StockDisplayProcesses,
    assert_terminal_failure,
    display_tree,
    unchanged_hardware,
)


def test_failed_private_bus_prevents_application_and_reaps_owned_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real exited bus dependency refuses before daemon or compositor startup."""
    executable = shutil.which("false")
    assert executable is not None
    sleeper = shutil.which("sleep")
    assert sleeper is not None
    runtime = tmp_path / "application-runtime"
    runtime.mkdir()
    root_runtime = tmp_path / "root-runtime"
    observed: list[list[str]] = []
    children: list[subprocess.Popen[bytes]] = []

    def paths(value: str | Path) -> Path:
        if str(value) == "/run/gow-full-x86-native":
            return root_runtime
        return Path(value)

    def hardware_environment(
        env: Mapping[str, str], **_resources: object
    ) -> dict[str, str]:
        return dict(env)

    def processes(
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        observed.append(list(command))
        assert command[0] in ("dbus-daemon", sleeper)
        child = launch_process(
            [executable] if command[0] == "dbus-daemon" else command,
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )
        children.append(child)
        return child

    def private_udev(
        supervisor: NativeSession,
        *,
        executable: str,
        env: Mapping[str, str],
        log: TextIO,
        resources: ExitStack,
    ) -> subprocess.Popen[bytes]:
        del executable, resources
        # Host udev/GPU discovery are external boundaries. This owned live
        # stand-in must still be reaped when the real bus dependency fails.
        return supervisor.spawn([sleeper, "60"], env=env, stdout=log)

    monkeypatch.setattr(labwc, "Path", paths)
    monkeypatch.setattr(labwc_processes, "Path", paths)
    # GPU/audio hardware discovery is outside this host fixture.
    monkeypatch.setattr(labwc, "prepare_native_environment", hardware_environment)
    monkeypatch.setattr(NativeSession, "start_private_udev", private_udev)
    owner = NativeSession(processes, time.monotonic, time.sleep)
    parent, peer = socket.socketpair()
    with parent, peer:
        with pytest.raises(RuntimeError, match="required process exited"):
            owner.run(
                command=("/usr/bin/emulationstation-standalone",),
                env={"GOW_CHILD_RUNTIME": str(runtime), "GOW_SETPRIV": "/unused"},
                selection=ImageSelection("44", "v3", "stock-labwc"),
                uid=os.getuid(),
                gid=os.getgid(),
                groups=os.getgroups(),
                parent=parent,
            )
        parent.sendall(b"borrowed connection survives")
        assert peer.recv(64) == b"borrowed connection survives"
    assert len(observed) == 2
    assert observed[0] == [sleeper, "60"]
    assert observed[1][0] == "dbus-daemon"
    assert all(child.returncode is not None for child in children)
    assert children[-1].returncode == 1
    assert not owner.children
    assert not root_runtime.exists()


@pytest.mark.parametrize(
    "outcome",
    [
        "compositor-exit",
        "compositor-failure",
        "compositor-exit-during-scan",
        "compositor-failure-during-scan",
        "compositor-deadline-during-scan",
        "withdrawal",
        "primary-exit0",
        "primary-exit7",
        "primary-short-exit7",
        "primary-withdrawal",
        "primary-compositor-live",
    ],
)
def test_native_display_lifetime_reaps_dependencies_and_preserves_parent(  # noqa: C901, PLR0915 - exercise real dependency lifetimes with independent cleanup on every transition.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    outcome: str,
) -> None:
    """Exercise real child groups around external stock/device discovery boundaries."""
    sleeper = shutil.which("sleep") or pytest.fail("standalone sleep is required")
    runtime, root_runtime, home, rules = display_tree(tmp_path)
    children: dict[str, subprocess.Popen[bytes]] = {}
    finals: list[OwnedFinal] = []
    admitted: list[dict[str, object]] = []
    withdrawn = False
    transitioned = False
    resources = ExitStack()
    gate = tmp_path / "compositor-failure-gate"
    terminal_record = "owned-terminal-record-" + tmp_path.name

    def paths(value: str | Path) -> Path:
        return {
            "/run/gow-full-x86-native": root_runtime,
            "/home/retro": home,
            "/usr/share/labwc/rc.xml": rules,
        }.get(str(value), Path(value))

    def bus_identity(_env: Mapping[str, str], _name: str) -> tuple[int, int]:
        return children["daemon"].pid, os.getuid()

    def descriptors(_pid: int, _info: os.stat_result) -> list[int]:
        if outcome.startswith("primary") and gate.with_suffix(".withdrawn").exists():
            return []
        if admitted and outcome.endswith("-during-scan"):
            if outcome == "compositor-failure-during-scan":
                gate.touch()
            else:
                children["compositor"].terminate()
            children["compositor"].wait(timeout=5)
            if outcome == "compositor-deadline-during-scan":
                completed_wait = children["compositor"].wait

                def wait_at_deadline(timeout: float | None = None) -> int:
                    """Model exit becoming collectable just after timed wait expiry."""
                    if timeout == labwc_processes.DISPLAY_SHUTDOWN_GRACE:
                        command = "owned-compositor"
                        raise subprocess.TimeoutExpired(command, timeout)
                    return completed_wait(timeout=timeout)

                monkeypatch.setattr(children["compositor"], "wait", wait_at_deadline)
            return []
        return [] if withdrawn else [42]

    def step(_seconds: float) -> None:
        nonlocal withdrawn, transitioned
        if outcome.startswith("primary"):
            if admitted and gate.with_suffix(".ready").exists():
                if outcome == "primary-withdrawal":
                    gate.with_suffix(".withdrawn").touch()
                else:
                    gate.touch()
            time.sleep(0.005)
            return
        if outcome.endswith("-during-scan"):
            return
        if not admitted or transitioned:
            time.sleep(_seconds)
            return
        transitioned = True
        if outcome == "withdrawal":
            withdrawn = True
        elif outcome == "compositor-failure":
            # The owned descriptor, not a mutable pathname, is the log authority.
            (runtime / "labwc.log").unlink()
            (runtime / "labwc.log").write_text("untrusted-replacement\n")
            gate.touch()
            children["compositor"].wait(timeout=5)
        elif outcome == "compositor-exit":
            child = children["compositor"]
            child.terminate()
            child.wait(timeout=5)

    original_tick = input_shortcut_service.StockShortcutService.tick

    def shortcut_tick(service: input_shortcut_service.StockShortcutService) -> None:
        """No further shortcut dispatch is allowed after the real primary ended."""
        if (
            outcome.startswith("primary")
            and outcome != "primary-withdrawal"
            and gate.with_suffix(".withdrawn").exists()
        ):
            pytest.fail("Shortcut dispatch continued after owned primary exit")
        original_tick(service)

    monkeypatch.setattr(
        input_shortcut_service.StockShortcutService, "tick", shortcut_tick
    )
    monkeypatch.setattr(labwc, "Path", paths)
    monkeypatch.setattr(labwc_processes, "Path", paths)
    monkeypatch.setattr(labwc, "prepare_native_environment", unchanged_hardware)
    monkeypatch.setattr(labwc, "bus_connection_identity", bus_identity)
    monkeypatch.setattr(labwc, "final_input_descriptors", descriptors)
    monkeypatch.setattr(labwc, "write_status", admitted.append)
    assets = Path("build-assets/runtime").resolve()
    compositor_command: list[str] | None = None
    fixtures = Path(__file__).with_name("executable_fixtures")
    if outcome.startswith("primary"):
        assets = tmp_path / "assets"
        assets.mkdir()
        shutil.copyfile(fixtures / "compositor_primary.py", assets / "runtime.py")
        shutil.copyfile(
            Path("build-assets/runtime/stock_game_hook.py"),
            assets / "stock_game_hook.py",
        )
        compositor_command = [
            sys.executable,
            str(fixtures / "compositor_primary.py"),
            "compositor",
            str(assets / "runtime.py"),
        ]
    elif outcome in ("compositor-failure", "compositor-failure-during-scan"):
        compositor_command = [
            sys.executable,
            str(fixtures / "compositor_failure.py"),
            str(gate),
            terminal_record,
        ]
    stock = StockDisplayProcesses(
        runtime=root_runtime,
        sleeper=sleeper,
        children=children,
        finals=finals,
        resources=resources,
        compositor_command=compositor_command,
    )
    owner = NativeSession(stock, time.monotonic, step)
    stock.bind_boundaries(owner, monkeypatch)
    monkeypatch.setattr(labwc, "RUNTIME_ROOT", assets)
    monkeypatch.setattr(labwc_processes, "RUNTIME_ROOT", assets)
    parent, peer = socket.socketpair()
    with resources, parent, peer:

        def run() -> int:
            return owner.run(
                command=("/usr/bin/emulationstation-standalone",),
                env={
                    "GOW_CHILD_RUNTIME": str(runtime),
                    "GOW_SETPRIV": "/fixture/setpriv",
                    "GOW_TEST_PRIMARY_GATE": str(gate),
                    "GOW_TEST_PRIMARY_MODE": outcome,
                },
                selection=ImageSelection("44", "v3", "stock-labwc"),
                uid=os.getuid(),
                gid=os.getgid(),
                groups=os.getgroups(),
                parent=parent,
            )

        if outcome.startswith("primary") and outcome not in (
            "primary-withdrawal",
            "primary-compositor-live",
        ):
            assert run() == (7 if outcome.endswith("7") else 0)
        elif outcome in (
            "compositor-exit",
            "compositor-exit-during-scan",
            "compositor-deadline-during-scan",
        ):
            assert run() == -15
        elif outcome in ("compositor-failure", "compositor-failure-during-scan"):
            assert_terminal_failure(
                run=run, capture=capsys, terminal_record=terminal_record
            )
        else:
            with pytest.raises(
                RuntimeError, match=r"required process|admission|primary"
            ):
                run()
        parent.sendall(b"still borrowed")
        assert peer.recv(64) == b"still borrowed"
    assert admitted[0]["route"] == "stock-final-keyboard-to-LabWC-libinput"
    assert admitted[0]["input_fds"] == [42]
    stock.assert_closed(owner)
    if outcome.startswith("primary"):
        primary_pid = int(gate.with_suffix(".ready").read_text(encoding="ascii"))
        with pytest.raises(ProcessLookupError):
            os.kill(primary_pid, 0)
    assert (
        home / "userdata/system/.config/labwc/rc.xml"
    ).read_bytes() == rules.read_bytes()


@pytest.mark.parametrize(
    "state", ["safe", "existing-control", "unsafe-data", "symlink-data"]
)
def test_private_udev_tree_validates_owned_endpoints_without_repair(
    tmp_path: Path, state: str
) -> None:
    """Use actual root-owned directories; reject preexisting/unsafe state unchanged."""
    directory = tmp_path / "udev"
    directory.mkdir(mode=0o755)
    data = directory / "data"
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "sentinel").write_bytes(b"never change unrelated data")
    if state == "symlink-data":
        data.symlink_to(outside, target_is_directory=True)
    else:
        data.mkdir(mode=0o777 if state == "unsafe-data" else 0o755)
        if state == "unsafe-data":
            data.chmod(0o777)
    if state == "existing-control":
        (directory / "control").write_bytes(b"existing service endpoint")
    sudo = shutil.which("sudo")
    assert sudo is not None
    subprocess.run(  # noqa: S603 - exact owned directory and entry only, no target following.
        [sudo, "-n", "chown", "-h", "0:0", str(directory), str(data)],
        check=True,
        timeout=5,
    )
    try:
        before = {path.name: path.lstat() for path in directory.iterdir()}
        if state == "safe":
            labwc_services.prepare_private_udev_directory(directory)
        elif state == "symlink-data":
            with pytest.raises(OSError, match=r"Not a directory|Too many levels"):
                labwc_services.prepare_private_udev_directory(directory)
        else:
            error = (
                "existing udev control" if state == "existing-control" else "udev data"
            )
            with pytest.raises(RuntimeError, match=error):
                labwc_services.prepare_private_udev_directory(directory)
        assert {path.name: path.lstat() for path in directory.iterdir()} == before
        assert (outside / "sentinel").read_bytes() == b"never change unrelated data"
        if state == "existing-control":
            assert (directory / "control").read_bytes() == b"existing service endpoint"
    finally:
        subprocess.run(  # noqa: S603 - restore fixture ownership, never follow its symlink.
            [
                sudo,
                "-n",
                "chown",
                "-h",
                f"{os.getuid()}:{os.getgid()}",
                str(directory),
                str(data),
            ],
            check=True,
            timeout=5,
        )
