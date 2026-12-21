"""Observe native environment, privilege and producer ownership contracts."""

import json
import os
import select
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from batocera_gow.runtime import labwc_session
from batocera_gow.runtime.input_transport import OwnedProcess
from batocera_gow.runtime.labwc_session import (
    native_environment,
    prepare_config,
    prepare_private_udev_directory,
    privilege_command,
    reject_raw_input_access,
    select_gpu,
)
from batocera_gow.runtime.native_diagnostics import DiagnosticError
from batocera_gow.runtime.native_frontend import KeyboardClient, parse_phase
from batocera_gow.runtime.native_keyboard import (
    KeyboardControl,
    load_keyboard_request,
    prepare_keyboard_inspection,
    process_receipt,
)


@pytest.mark.parametrize("debug", ["0", "1"])
def test_native_clients_do_not_inherit_legacy_toolkit_or_parent_socket(
    tmp_path: Path, debug: str
) -> None:
    """Native children use the inner socket and unchanged explicit loader/audio."""
    parent = {
        "GOW_DEBUG": debug,
        "WAYLAND_SOCKET": "17",
        "WAYLAND_DISPLAY": "wolf-outer",
        "DISPLAY": ":0",
        "XAUTHORITY": "/old/cookie",
        "SDL_VIDEODRIVER": "x11",
        "SDL_VIDEO_DRIVER": "x11",
        "QT_QPA_PLATFORM": "xcb",
        "LD_LIBRARY_PATH": "/usr/nvidia/lib:/usr/lib",
        "PULSE_SINK": "owned-session",
        "PATH": "/usr/bin:/bin",
    }
    result = native_environment(parent, tmp_path)
    assert result["XDG_RUNTIME_DIR"] == str(tmp_path)
    assert result["GOW_DEBUG"] == debug
    assert result["XDG_SESSION_TYPE"] == "wayland"
    assert result["XDG_CURRENT_DESKTOP"] == "labwc"
    assert result["LD_LIBRARY_PATH"] == "/usr/nvidia/lib:/usr/lib"
    assert result["PULSE_SINK"] == "owned-session"
    assert result["PATH"].startswith("/opt/gow-full-x86/resolution-bin:")
    assert (
        not {
            "WAYLAND_SOCKET",
            "WAYLAND_DISPLAY",
            "DISPLAY",
            "XAUTHORITY",
            "SDL_VIDEODRIVER",
            "SDL_VIDEO_DRIVER",
            "QT_QPA_PLATFORM",
        }
        & result.keys()
    )
    assert parent["WAYLAND_SOCKET"] == "17"


@pytest.mark.parametrize(
    "loader_values",
    [
        {
            "LD_PRELOAD": "libm.so.6",
            "LD_LIBRARY_PATH": "/operator/application libs/$LIB:/another-path",
        },
        {},
        {"LD_PRELOAD": "", "LD_LIBRARY_PATH": ""},
        {"LD_PRELOAD": ""},
        {"LD_LIBRARY_PATH": "/operator/application libs/$LIB:/another-path"},
    ],
    ids=[
        "known-loader-values",
        "both-absent",
        "both-empty",
        "preload-only-empty",
        "library-path-only",
    ],
)
def test_stock_privilege_boundary_preserves_real_child_environment_and_exit(
    tmp_path: Path,
    loader_values: dict[str, str],
) -> None:
    """Only the stock child receives app loader values, including literal tokens."""
    bridge = tmp_path / "privilege-utility"
    bridge.write_text(
        f"#!{sys.executable}\n"
        "import os, sys\n"
        "if any(key in os.environ for key in ('LD_PRELOAD', 'LD_LIBRARY_PATH')):\n"
        "    sys.stderr.write('application loader reached privilege utility\\n')\n"
        "    sys.exit(89)\n"
        "command = sys.argv[sys.argv.index('--') + 1:]\n"
        "os.execv(command[0], command)\n",
        encoding="utf-8",
    )
    bridge.chmod(0o755)
    child = (
        "import json, os, sys\n"
        "print(json.dumps({key: os.environ[key] for key in "
        "('LD_PRELOAD', 'LD_LIBRARY_PATH', 'GOW_BOUNDARY_VALUE') "
        "if key in os.environ}))\n"
        "sys.stderr.write('stock-child-stderr\\n')\n"
        "sys.exit(23)\n"
    )
    original = {
        **loader_values,
        "GOW_BOUNDARY_VALUE": "literal $value; 'quoted' \"data\"",
        "LANG": "C.UTF-8",
    }
    unchanged = dict(original)
    command, utility_env = labwc_session.stock_privilege_invocation(
        privilege_prefix=privilege_command(
            executable=str(bridge),
            uid=1002,
            gid=1003,
            groups=(26, 303, 1003),
            command=[],
        ),
        command=[sys.executable, "-c", child],
        env=original,
    )
    completed = subprocess.run(  # noqa: S603 - fixed owned fixture/child argv.
        command,
        env=utility_env,
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert completed.returncode == 23
    assert completed.stderr == b"stock-child-stderr\n"
    assert json.loads(completed.stdout) == {
        **loader_values,
        "GOW_BOUNDARY_VALUE": "literal $value; 'quoted' \"data\"",
    }
    assert original == unchanged


@pytest.mark.parametrize("name", ["LD_PRELOAD", "LD_LIBRARY_PATH"])
def test_stock_privilege_boundary_rejects_embedded_nul_loader_value(name: str) -> None:
    """Cleaning the utility env must not silently discard an invalid child value."""
    command, utility_env = labwc_session.stock_privilege_invocation(
        privilege_prefix=privilege_command(
            executable=sys.executable,
            uid=1002,
            gid=1003,
            groups=(1003,),
            command=[],
        ),
        command=[sys.executable, "-c", "raise SystemExit(23)"],
        env={name: "/invalid\0library"},
    )
    with pytest.raises(ValueError, match="embedded null"):
        subprocess.run(  # noqa: S603 - fixed Python test argv; no shell.
            command,
            env=utility_env,
            capture_output=True,
            timeout=5,
            check=False,
        )


@pytest.mark.parametrize("original", [None, "", "libm.so.6"])
def test_parent_pointer_preparation_scopes_loader_after_privilege(
    tmp_path: Path,
    original: str | None,
) -> None:
    """Required metadata prepares only LabWC; the utility never loads the helper."""
    binary = tmp_path / "labwc"
    binary.write_text(
        "#!/bin/sh\nprintf 'labwc 0.20.2 (+xwayland) wlroots-0.20.2\\n'\n",
        encoding="utf-8",
    )
    binary.chmod(0o755)
    helper = tmp_path / "parent-pointer.so"
    helper.write_bytes(b"fixture library path")
    environment = {} if original is None else {"LD_PRELOAD": original}
    prepared = labwc_session.prepare_parent_pointer(
        env=environment,
        library=helper,
        executable=binary,
    )
    command, utility = labwc_session.stock_privilege_invocation(
        privilege_prefix=["/privilege", "--"],
        command=[str(binary)],
        env=prepared,
    )
    assert "LD_PRELOAD" not in utility
    assert command[-1] == str(binary)
    assert "LD_PRELOAD=" + str(helper) + (":" + original if original else "") in command
    assert prepared.get("GOW_PARENT_POINTER_ORIGINAL_PRELOAD") == original
    assert environment == ({} if original is None else {"LD_PRELOAD": original})


@pytest.mark.parametrize(
    "version",
    [
        "labwc 0.20.3 (+xwayland) wlroots-0.20.2",
        "labwc 0.20.2 (+xwayland) wlroots-0.20.3",
        "labwc 0.20.2",
        "unknown",
    ],
)
def test_parent_pointer_preparation_refuses_unsupported_metadata(
    tmp_path: Path,
    version: str,
) -> None:
    """An unknown public API pairing refuses without claiming binary provenance."""
    binary = tmp_path / "labwc"
    binary.write_text("#!/bin/sh\nprintf '%s\\n' '" + version + "'\n", encoding="utf-8")
    binary.chmod(0o755)
    helper = tmp_path / "parent-pointer.so"
    helper.write_bytes(b"fixture library path")
    environment = {"LD_PRELOAD": "libm.so.6", "UNRELATED": "preserved"}
    original = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    with pytest.raises(RuntimeError):
        labwc_session.prepare_parent_pointer(
            env=environment, library=helper, executable=binary
        )
    assert environment == {"LD_PRELOAD": "libm.so.6", "UNRELATED": "preserved"}
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == original


def test_parent_pointer_preparation_refuses_missing_library(tmp_path: Path) -> None:
    """Missing compilation/staging cannot silently restore duplicate pointer motion."""
    with pytest.raises(RuntimeError, match="library"):
        labwc_session.prepare_parent_pointer(
            env={},
            library=tmp_path / "missing",
            executable=tmp_path / "not-run",
        )


def test_privilege_drop_preserves_exact_identity_and_excludes_root_group() -> None:
    """The setpriv command does not give native actors input-producer authority."""
    result = privilege_command(
        executable="/nix/store/common/bin/setpriv",
        uid=1002,
        gid=1003,
        groups=(26, 303, 1003),
        command=("/usr/bin/labwc", "-d"),
    )
    assert result == [
        "/nix/store/common/bin/setpriv",
        "--reuid",
        "1002",
        "--regid",
        "1003",
        "--groups",
        "26,303,1003",
        "--inh-caps=-all",
        "--ambient-caps=-all",
        "--bounding-set=-all",
        "--no-new-privs",
        "--",
        "/usr/bin/labwc",
        "-d",
    ]
    with pytest.raises(ValueError, match="unprivileged"):
        privilege_command(
            executable="/common/setpriv",
            uid=1002,
            gid=1003,
            groups=(0, 1003),
            command=("/usr/bin/labwc",),
        )


def gpu_node(devices: Path, sysfs: Path, name: str, gpu: Path) -> Path:
    """Use a real character device and a separate simulated sysfs identity."""
    devices.mkdir(exist_ok=True)
    node = devices / name
    node.symlink_to("/dev/null")
    (sysfs / name).mkdir(parents=True)
    (sysfs / name / "device").symlink_to(gpu)
    return node


def test_gpu_selection_requires_matching_primary_not_merely_any_card(
    tmp_path: Path,
) -> None:
    """A mismatched exposed primary cannot authorize rendering on another GPU."""
    devices, sysfs = tmp_path / "dev", tmp_path / "sys"
    first, second = tmp_path / "gpu-first", tmp_path / "gpu-second"
    first.mkdir()
    second.mkdir()
    render = gpu_node(devices, sysfs, "renderD128", first)
    gpu_node(devices, sysfs, "card0", second)
    with pytest.raises(RuntimeError, match="matching exposed primary"):
        select_gpu(devices=devices, sysfs=sysfs)
    primary = gpu_node(devices, sysfs, "card1", first)
    assert select_gpu(devices=devices, sysfs=sysfs) == (primary, render)


def test_multiple_exposed_render_nodes_require_explicit_selection(
    tmp_path: Path,
) -> None:
    """Enumeration order is not a GPU policy or a fallback."""
    devices, sysfs = tmp_path / "dev", tmp_path / "sys"
    first, second = tmp_path / "gpu-first", tmp_path / "gpu-second"
    first.mkdir()
    second.mkdir()
    render = gpu_node(devices, sysfs, "renderD128", first)
    gpu_node(devices, sysfs, "renderD129", second)
    primary = gpu_node(devices, sysfs, "card1", first)
    with pytest.raises(RuntimeError, match="explicit exposed render"):
        select_gpu(devices=devices, sysfs=sysfs)
    assert select_gpu(requested=str(render), devices=devices, sysfs=sysfs) == (
        primary,
        render,
    )


def test_explicit_raw_input_diagnostic_refuses_actual_open_authority(
    tmp_path: Path,
) -> None:
    """An explicitly diagnosed openable node must not be reported confined."""
    node = tmp_path / "raw-input"
    node.touch()
    with pytest.raises(RuntimeError, match="raw UInput access"):
        reject_raw_input_access(node)
    node.unlink()
    with pytest.raises(FileNotFoundError):
        reject_raw_input_access(node)


def test_labwc_startup_installs_absent_rules_and_preserves_existing_user_rules(
    tmp_path: Path,
) -> None:
    """Stock bootstrap never rewrites existing rules, mode, ownership or bytes."""
    home = tmp_path / "home"
    system = home / "userdata/system"
    system.mkdir(parents=True)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    stock = tmp_path / "stock-rc.xml"
    stock.write_bytes(b"<labwc_config/>\n")
    config = prepare_config(
        runtime=runtime, uid=os.getuid(), gid=os.getgid(), home=home, stock_rules=stock
    )
    rules = system / ".config/labwc/rc.xml"
    assert rules.read_bytes() == b"<labwc_config/>\n"
    assert (config / "rc.xml").resolve() == rules
    assert [
        (config / name).read_bytes()
        for name in ("autostart", "shutdown", "environment")
    ] == [b"", b"", b""]
    rules.write_bytes(b"<user_rules/>\n")
    rules.chmod(0o640)
    before = rules.stat()
    second = tmp_path / "runtime-second"
    second.mkdir()

    prepare_config(
        runtime=second, uid=os.getuid(), gid=os.getgid(), home=home, stock_rules=stock
    )

    assert rules.read_bytes() == b"<user_rules/>\n"
    after = rules.stat()
    assert (
        after.st_ino,
        after.st_mode,
        after.st_uid,
        after.st_gid,
        after.st_mtime_ns,
    ) == (
        before.st_ino,
        before.st_mode,
        before.st_uid,
        before.st_gid,
        before.st_mtime_ns,
    )


@pytest.mark.parametrize(
    "transport_mode", [None, "stock-eight", "key-menu-once", "stock-eight-extra"]
)
def test_original_transport_repeat_policy_is_private_and_explicit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, transport_mode: str | None
) -> None:
    """Only the exact diagnostic opt-in replaces transient rules, never userdata."""
    home = tmp_path / "home"
    rules = home / "userdata/system/.config/labwc/rc.xml"
    rules.parent.mkdir(parents=True)
    original = (
        b"<labwc_config><keyboard><repeatRate>37</repeatRate>"
        b'</keyboard><mouse><context name="Root"/></mouse></labwc_config>'
    )
    rules.write_bytes(original)
    before = rules.stat()
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    stock = tmp_path / "stock.xml"
    stock.write_bytes(b"<labwc_config/>")
    monkeypatch.setenv("GOW_NATIVE_TRANSPORT", "stock-eight")
    if transport_mode not in (None, "stock-eight"):
        with pytest.raises(ValueError, match="Unsupported native transport diagnostic"):
            prepare_config(
                runtime,
                os.getuid(),
                os.getgid(),
                home=home,
                stock_rules=stock,
                transport_mode=transport_mode,
            )
        assert not (runtime / "labwc").exists()
    else:
        config = prepare_config(
            runtime,
            os.getuid(),
            os.getgid(),
            home=home,
            stock_rules=stock,
            transport_mode=transport_mode,
        )
        selected = config / "rc.xml"
        if transport_mode is None:
            assert selected.is_symlink()
            assert selected.read_bytes() == original
        else:
            assert not selected.is_symlink()
            assert b"<repeatRate>0</repeatRate>" in selected.read_bytes()
            assert b'name="Root"' in selected.read_bytes()
            assert selected.stat().st_uid == os.getuid()
    assert rules.read_bytes() == original
    after = rules.stat()
    assert (
        after.st_ino,
        after.st_mode,
        after.st_uid,
        after.st_gid,
        after.st_mtime_ns,
    ) == (
        before.st_ino,
        before.st_mode,
        before.st_uid,
        before.st_gid,
        before.st_mtime_ns,
    )


@pytest.mark.parametrize("malformation", ["dtd", "encoded-dtd", "oversized"])
def test_diagnostic_projection_refuses_unsafe_xml_before_parsing(
    tmp_path: Path, malformation: str
) -> None:
    """User-owned XML cannot add entity declarations or unbounded parser input."""
    home = tmp_path / "home"
    rules = home / "userdata/system/.config/labwc/rc.xml"
    rules.parent.mkdir(parents=True)
    declaration = (
        '<!DOCTYPE labwc_config [<!ENTITY name "Root">]>'
        '<labwc_config><mouse><context name="&name;"/></mouse></labwc_config>'
    )
    original = (
        b" " * (2 * 1024 * 1024 + 1)
        if malformation == "oversized"
        else declaration.encode("utf-16" if malformation == "encoded-dtd" else "utf-8")
    )
    rules.write_bytes(original)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    stock = tmp_path / "stock.xml"
    stock.write_bytes(b"<labwc_config/>")
    with pytest.raises(RuntimeError, match="LabWC diagnostic rules"):
        prepare_config(
            runtime,
            os.getuid(),
            os.getgid(),
            home=home,
            stock_rules=stock,
            transport_mode="stock-eight",
        )
    assert rules.read_bytes() == original
    assert not (runtime / "labwc/rc.xml").exists()


@pytest.mark.parametrize("linked", [".config", ".config/labwc", ".config/labwc/rc.xml"])
def test_labwc_startup_refuses_redirected_userdata_without_chowning_target(
    tmp_path: Path,
    linked: str,
) -> None:
    """No root write/chown can follow a user-supplied configuration redirection."""
    home = tmp_path / "home"
    system = home / "userdata/system"
    system.mkdir(parents=True)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    stock = tmp_path / "stock-rc.xml"
    stock.write_bytes(b"<labwc_config/>\n")
    outside = tmp_path / "unrelated"
    outside.mkdir()
    before = outside.stat()
    link = system / linked
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside)

    with pytest.raises((OSError, RuntimeError)):
        prepare_config(
            runtime=runtime,
            uid=os.getuid(),
            gid=os.getgid(),
            home=home,
            stock_rules=stock,
        )

    after = outside.stat()
    assert (after.st_ino, after.st_mode, after.st_uid, after.st_gid) == (
        before.st_ino,
        before.st_mode,
        before.st_uid,
        before.st_gid,
    )
    assert list(outside.iterdir()) == []


def test_private_udev_refuses_redirected_directory_without_touching_target(
    tmp_path: Path,
) -> None:
    """The real no-follow boundary never creates metadata in a redirected tree."""
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "udev"
    link.symlink_to(outside, target_is_directory=True)
    before = outside.stat()

    with pytest.raises(NotADirectoryError):
        prepare_private_udev_directory(link)

    after = outside.stat()
    assert (before.st_ino, before.st_mode, before.st_uid, before.st_gid) == (
        after.st_ino,
        after.st_mode,
        after.st_uid,
        after.st_gid,
    )
    assert list(outside.iterdir()) == []


def test_private_udev_refuses_writable_existing_tree_without_repair(
    tmp_path: Path,
) -> None:
    """Untrusted existing directories are neither chmodded nor populated."""
    directory = tmp_path / "udev"
    directory.mkdir()
    directory.chmod(0o777)
    before = directory.stat()

    with pytest.raises(RuntimeError, match="root-controlled"):
        prepare_private_udev_directory(directory)

    after = directory.stat()
    assert (before.st_ino, before.st_mode, before.st_uid, before.st_gid) == (
        after.st_ino,
        after.st_mode,
        after.st_uid,
        after.st_gid,
    )
    assert list(directory.iterdir()) == []


class PhaseResources:
    """A real file/FD lifetime, deliberately not a simulated kernel keyboard."""

    def __init__(self, path: Path) -> None:
        """Keep test resource facts independent of the production source owner."""
        self.path = path
        self.descriptor: int | None = None
        self.identity: tuple[int, int] | None = None
        self.performed: list[str] = []
        self.admitted: list[dict[str, object]] = []
        self.aborts = 0
        self.fail_phase: str | None = None
        self.fail_cleanup = False

    def admit(self, process: OwnedProcess) -> None:
        """Record the actual SO_PEERCRED-selected process, not a supplied PID."""
        self.admitted.append(process_receipt(process))

    def perform(self, phase: str) -> dict[str, object]:
        """Acquire a real descriptor on idle and expose completed operations."""
        self.performed.append(phase)
        if phase == "idle":
            self.descriptor = os.open(
                self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
            )
            info = os.fstat(self.descriptor)
            self.identity = info.st_dev, info.st_ino
        if self.descriptor is not None:
            os.write(self.descriptor, (phase + "\n").encode())
        if phase == self.fail_phase:
            message = "Observed fixture operation failure"
            raise RuntimeError(message)
        return {
            "schema": 1,
            "phase": {"idle": "live", "withdraw": "withdrawn"}.get(phase, phase),
        }

    def abort(self) -> None:
        """Release the real FD and preserve a foreign replacement file."""
        self.aborts += 1
        if self.descriptor is not None:
            os.close(self.descriptor)
            self.descriptor = None
        if self.path.exists():
            info = self.path.lstat()
            if (info.st_dev, info.st_ino) == self.identity:
                self.path.unlink()
        if self.fail_cleanup:
            message = "Observed cleanup proof failure"
            raise RuntimeError(message)


@contextmanager
def phase_control(
    tmp_path: Path, *, guard: Callable[[], None] | None = None, wrong_uid: bool = False
) -> Iterator[tuple[KeyboardControl, PhaseResources]]:
    """Own a real Unix endpoint without device, privilege or stock dependencies."""
    resources = PhaseResources(tmp_path / "leased-file")
    control = KeyboardControl(
        path=tmp_path / "keyboard.sock",
        uid=os.getuid() + int(wrong_uid),
        gid=os.getgid(),
        admit=resources.admit,
        guard=(lambda: None) if guard is None else guard,
        perform=resources.perform,
        abort=resources.abort,
    )
    try:
        yield control, resources
    finally:
        control.close()


@contextmanager
def phase_peer(path: Path, *, raw: bool = False) -> Iterator[subprocess.Popen[str]]:
    """Launch maintained executable client code with ordinary real credentials."""
    with subprocess.Popen(  # noqa: S603 - maintained fixture executable with one owned socket path and fixed mode.
        [
            sys.executable,
            str(Path(__file__).with_name("native_keyboard_fixture.py")),
            str(path),
            "raw" if raw else "client",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as process:
        try:
            assert process.stdout is not None
            assert select.select([process.stdout], [], [], 5)[0], (
                "Unix client did not connect"
            )
            assert process.stdout.readline() == "ready\n"
            yield process
        finally:
            if process.stdin is not None:
                process.stdin.close()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)


def submit_phase(
    control: KeyboardControl, process: subprocess.Popen[str], value: object
) -> None:
    """Queue a real peer request before the supervisor checks cancellation."""
    assert process.stdin is not None
    process.stdin.write(json.dumps(value) + "\n")
    process.stdin.flush()
    assert control.connection is not None
    assert select.select([control.connection], [], [], 5)[0], (
        "Peer did not submit request"
    )


def exchange_phase(
    control: KeyboardControl, process: subprocess.Popen[str], phase: str
) -> dict[str, object]:
    """Exercise the public client and server, including their actual wire reply."""
    submit_phase(control, process, phase)
    control.tick()
    assert process.stdout is not None
    assert select.select([process.stdout], [], [], 5)[0], (
        "Root reply did not reach client"
    )
    value: object = json.loads(process.stdout.readline())
    assert isinstance(value, dict)
    return {str(key): item for key, item in value.items()}


def test_keyboard_control_observes_exact_real_peer_and_one_complete_cycle(
    tmp_path: Path,
) -> None:
    """The credential-pinned client drives exactly one ordered public lifecycle."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        assert len(resources.admitted) == 1
        admitted = resources.admitted[0]
        assert admitted["pid"] == peer.pid
        assert admitted["parent"] == os.getpid()
        executable = Path(f"/proc/{peer.pid}/exe").stat()
        assert (admitted["executable_device"], admitted["executable_inode"]) == (
            executable.st_dev,
            executable.st_ino,
        )
        assert exchange_phase(control, peer, "idle") == {"schema": 1, "phase": "live"}
        descriptor = resources.descriptor
        assert descriptor is not None
        assert resources.path.exists()
        assert exchange_phase(control, peer, "down")["phase"] == "down"
        assert exchange_phase(control, peer, "up")["phase"] == "up"
        assert exchange_phase(control, peer, "withdraw")["phase"] == "withdrawn"
        assert resources.performed == ["idle", "down", "up", "withdraw"]
        assert resources.aborts == 1
        assert not resources.path.exists()
        assert not control.path.exists()
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)


@pytest.mark.parametrize("phase", ["down", "up", "withdraw"])
def test_keyboard_control_refuses_skipped_phase_before_allocation(
    tmp_path: Path, phase: str
) -> None:
    """No input/allocation callback runs for an out-of-order first request."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        submit_phase(control, peer, phase)
        with pytest.raises(DiagnosticError, match="sequence"):
            control.tick()
        assert resources.performed == []
        assert resources.aborts == 1
        assert not resources.path.exists()


@pytest.mark.parametrize("phase", ["idle", "up", "down"])
def test_keyboard_control_rejects_repeated_or_skipped_cycle_and_closes_real_fd(
    tmp_path: Path, phase: str
) -> None:
    """A second allocation/edge is not a new cycle or an implicit release."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        if phase == "down":
            exchange_phase(control, peer, "down")
        descriptor = resources.descriptor
        assert descriptor is not None
        submit_phase(control, peer, phase)
        with pytest.raises(DiagnosticError, match="sequence"):
            control.tick()
        assert not resources.path.exists()
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)


def test_keyboard_abort_remains_available_after_real_permission_revocation(
    tmp_path: Path,
) -> None:
    """Revoking a real filesystem permission token cannot prevent neutral cleanup."""
    permission = tmp_path / "permission"
    permission.write_bytes(b"allowed")

    def guard() -> None:
        if not permission.exists():
            message = "Observed permission revocation"
            raise InterruptedError(message)

    with (
        phase_control(tmp_path, guard=guard) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        permission.unlink()
        assert exchange_phase(control, peer, "abort") == {
            "schema": 1,
            "phase": "withdrawn",
        }
        assert resources.performed == ["idle"]
        assert resources.aborts == 1
        assert resources.descriptor is None
        assert not resources.path.exists()


def test_keyboard_idle_connection_revocation_closes_resource_without_another_request(
    tmp_path: Path,
) -> None:
    """A silent live peer cannot retain an allocation after lease revocation."""
    permission = tmp_path / "permission"
    permission.touch()

    def guard() -> None:
        if not permission.exists():
            message = "Observed permission revocation"
            raise InterruptedError(message)

    with (
        phase_control(tmp_path, guard=guard) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        permission.unlink()
        with pytest.raises(InterruptedError, match="revocation"):
            control.tick()
        assert resources.descriptor is None
        assert not resources.path.exists()
        assert not control.path.exists()


def test_keyboard_real_client_death_releases_fd_and_endpoint(tmp_path: Path) -> None:
    """An actual peer exit, not a synthetic PID result, revokes the resource."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        peer.kill()
        peer.wait(timeout=3)
        with pytest.raises(ProcessLookupError):
            control.tick()
        assert resources.descriptor is None
        assert not resources.path.exists()
        assert not control.path.exists()


def test_keyboard_actual_eof_releases_resource_while_peer_stays_live(
    tmp_path: Path,
) -> None:
    """Socket ownership, rather than PID lifetime alone, grants the lease."""
    with phase_control(tmp_path) as (control, resources):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.connect(str(control.path))
            control.tick()
            connection.sendall(b'{"phase":"idle"}\n')
            control.tick()
            assert connection.recv(4096) == b'{"schema": 1, "phase": "live"}\n'
            assert resources.path.exists()
        control.tick()
        assert resources.descriptor is None
        assert not resources.path.exists()


def test_keyboard_operation_failure_cleans_real_resource_before_returning(
    tmp_path: Path,
) -> None:
    """A callback error cannot defer cleanup until a later daemon shutdown."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        resources.fail_phase = "down"
        submit_phase(control, peer, "down")
        with pytest.raises(RuntimeError, match="operation failure"):
            control.tick()
        assert resources.performed == ["idle", "down"]
        assert resources.descriptor is None
        assert not resources.path.exists()
        assert not control.path.exists()


def test_keyboard_cleanup_preserves_replaced_files_and_endpoint(tmp_path: Path) -> None:
    """Cleanup closes its FD but never unlinks a later foreign inode."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        resources.path.unlink()
        resources.path.write_bytes(b"foreign resource")
        control.path.unlink()
        control.path.write_bytes(b"foreign endpoint")
        control.close()
        assert resources.descriptor is None
        assert resources.path.read_bytes() == b"foreign resource"
        assert control.path.read_bytes() == b"foreign endpoint"


def test_keyboard_wrong_real_peer_credentials_refuse_before_admission(
    tmp_path: Path,
) -> None:
    """SO_PEERCRED is checked before any caller-provided process fact or allocation."""
    with (
        phase_control(tmp_path, wrong_uid=True) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        assert peer.poll() is None
        with pytest.raises(DiagnosticError, match="credentials"):
            control.tick()
        assert resources.admitted == []
        assert resources.performed == []
        assert not resources.path.exists()


@pytest.mark.parametrize(
    "wire",
    [
        '{"phase":"idle","key":139}\n',
        '{"phase":"idle","path":"/dev/uinput"}\n',
        '{"phase":"idle"}\n{"phase":"down"}\n',
        '{"phase":"down","phase":"idle"}\n',
        '{"phase":"send-hotkey"}\n',
        '{"phase":true}\n',
        '["idle"]\n',
        "x" * 4097 + "\n",
    ],
)
def test_keyboard_closed_wire_grammar_refuses_arbitrary_operations(
    tmp_path: Path, wire: str
) -> None:
    """Real socket bytes cannot add a key, path, second request or open operation."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path, raw=True) as peer,
    ):
        control.tick()
        submit_phase(control, peer, {"wire": wire})
        with pytest.raises((DiagnosticError, json.JSONDecodeError)):
            control.tick()
        assert resources.performed == []
        assert not resources.path.exists()


def test_keyboard_partial_request_cannot_allocate_and_eof_cleans_control(
    tmp_path: Path,
) -> None:
    """A truncated stream does not become a default idle request."""
    with phase_control(tmp_path) as (control, resources):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.connect(str(control.path))
            control.tick()
            connection.sendall(b'{"phase":"idle"}')
            control.tick()
            assert resources.performed == []
        control.tick()
        assert resources.aborts == 1
        assert not control.path.exists()


def test_keyboard_client_original_deadline_expires_before_connection(
    tmp_path: Path,
) -> None:
    """A fresh phase does not reset the observer's original monotonic deadline."""
    path = tmp_path / "absent.sock"
    with (
        pytest.raises(TimeoutError, match="Original"),
        KeyboardClient(path, deadline=time.monotonic() - 1),
    ):
        pytest.fail("Expired client connected")
    assert not path.exists()


def test_keyboard_client_refuses_unknown_phase_without_sending_bytes(
    tmp_path: Path,
) -> None:
    """The public client does not expose an arbitrary command/key service."""
    with pytest.raises(DiagnosticError, match="phase"):
        KeyboardClient(tmp_path / "absent.sock").request("KEY_MENU")
    assert parse_phase(b'{"phase":"abort"}\n') == "abort"


def test_keyboard_process_receipt_rejects_actual_reaped_identity() -> None:
    """Pinned process receipts cannot outlive the real pidfd they describe."""
    with subprocess.Popen(  # noqa: S603 - maintained inert process fixture, no source/device role.
        [sys.executable, str(Path(__file__).with_name("native_process_fixture.py"))],
        stdout=subprocess.PIPE,
    ) as child:
        try:
            assert child.stdout is not None
            assert child.stdout.readline() == b"ready\n"
            process = OwnedProcess(child.pid)
            try:
                receipt = process_receipt(process)
                assert receipt["pid"] == child.pid
                child.terminate()
                child.wait(timeout=3)
                with pytest.raises((ProcessLookupError, FileNotFoundError)):
                    process_receipt(process)
            finally:
                process.close()
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=3)


def test_keyboard_cleanup_failure_still_closes_peer_pin_and_endpoint(
    tmp_path: Path,
) -> None:
    """A negative cleanup proof cannot strand the Unix lease or process pin."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        assert control.peer is not None
        descriptor = control.peer.fd
        resources.fail_cleanup = True
        with pytest.raises(RuntimeError, match="cleanup proof"):
            control.close()
        assert resources.descriptor is None
        assert not control.path.exists()
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)


def test_keyboard_inspection_lock_creation_is_exclusive_and_preserves_foreign_file(
    tmp_path: Path,
) -> None:
    """Only the opt-in owner creates the lock, never replacing an existing inode."""
    prepare_keyboard_inspection(tmp_path)
    path = tmp_path / "keyboard-inspection.lock"
    original = path.stat()
    assert original.st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        prepare_keyboard_inspection(tmp_path)
    assert path.stat().st_ino == original.st_ino
    path.write_bytes(b"foreign")
    with pytest.raises(FileExistsError):
        prepare_keyboard_inspection(tmp_path)
    assert path.read_bytes() == b"foreign"


def test_keyboard_request_symlink_refuses_without_following_or_mutating_target(
    tmp_path: Path,
) -> None:
    """A redirected root request cannot authorize any source or alter its target."""
    home = tmp_path / "home"
    control = home / ".native-control"
    control.mkdir(parents=True)
    target = tmp_path / "outside"
    target.write_bytes(b'{"schema":1}')
    target.chmod(0o600)
    (control / "keyboard-request.json").symlink_to(target)
    before = target.stat()
    with pytest.raises((OSError, DiagnosticError)):
        load_keyboard_request({}, home)
    after = target.stat()
    assert (after.st_dev, after.st_ino, after.st_mode, after.st_uid) == (
        before.st_dev,
        before.st_ino,
        before.st_mode,
        before.st_uid,
    )
    assert target.read_bytes() == b'{"schema":1}'
    assert sorted(path.name for path in control.iterdir()) == ["keyboard-request.json"]


@pytest.mark.skipif(
    os.geteuid() == 0,
    reason="Refusal-only executable check must never reach UInput as root",
)
@pytest.mark.parametrize(
    ("seed", "reason"),
    [
        (b'{"run_id":"../unvalidated"}\n', b"Invalid fixed holder seed"),
        (b'{"run_id":"owned-test"}\n', b"Keyboard holder requires root identity"),
    ],
)
def test_fixed_holder_refuses_unvalidated_or_unprivileged_seed_before_uinput(
    seed: bytes, reason: bytes
) -> None:
    """Exercise real executable refusals without attempting a kernel allocation."""
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        with subprocess.Popen(  # noqa: S603 - fixed negative holder executable, malformed/unprivileged seed only.
            [
                sys.executable,
                "-m",
                "batocera_gow.runtime.native_keyboard",
                "holder",
                str(child.fileno()),
            ],
            pass_fds=(child.fileno(),),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as holder:
            child.close()
            parent.sendall(seed)
            _, error = holder.communicate(timeout=5)
            assert holder.returncode != 0
            assert reason in error
    finally:
        parent.close()
        child.close()
