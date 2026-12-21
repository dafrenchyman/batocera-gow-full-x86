"""Exercise local runtime decisions without stock services, mounts or a GPU."""

import errno
import grp
import json
import os
import pwd
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import TextIO

import pytest

from batocera_gow.runtime import (
    labwc_session,
    runtime,
    session_environment,
    session_process,
)
from batocera_gow.runtime.resolution_adapter import (
    ProducerMode,
    ResolutionAdapter,
    load_producer_mode,
)
from batocera_gow.runtime.selection import ImageSelection, profile_selection

EXECUTABLE_FIXTURES = Path(__file__).with_name("runtime_executable_fixtures")


class RootedPaths:
    """Redirect absolute appliance paths into one independently owned directory."""

    def __init__(self, root: Path) -> None:
        """Borrow the directory containing this test's appliance filesystem."""
        self.root: Path = root

    def __call__(self, value: str | Path) -> Path:
        """Keep fixture paths intact and redirect other absolute paths."""
        path = Path(value)
        if path.is_absolute() and not path.is_relative_to(self.root):
            return self.root / path.relative_to("/")
        return path

    def file(self, name: str, content: str = "fixture\n") -> Path:
        """Create one appliance file and its owned parent directories."""
        path = self(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path


@pytest.fixture
def appliance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> RootedPaths:
    """Confine runtime pathname access without replacing its filesystem decisions."""
    paths = RootedPaths(tmp_path)
    monkeypatch.setattr(runtime, "Path", paths)
    monkeypatch.setattr(session_environment, "Path", paths)
    return paths


@pytest.fixture
def nvidia_payload(appliance: RootedPaths) -> RootedPaths:
    """Create inert driver names and manifests, never load their dummy bytes."""
    for directory in ("lib", "lib32"):
        for library in ("libcuda.so.1", "libGLX_nvidia.so.0", "libEGL_nvidia.so.0"):
            appliance.file(f"/usr/nvidia/{directory}/{library}")
    appliance.file("/usr/nvidia/lib/libnvidia-egl-wayland.so.1")
    appliance.file("/dev/nvidiactl")
    for name in (
        "glvnd/egl_vendor.d/10_nvidia.json",
        "vulkan/icd.d/nvidia_icd.json",
        "egl/egl_external_platform.d/10_wayland.json",
    ):
        appliance.file(
            "/usr/nvidia/share/" + name,
            json.dumps(
                {
                    "file_format_version": "1.0.0",
                    "ICD": {
                        "library_path": "libnvidia-egl-wayland.so.1",
                        "api_version": "1.3.275",
                    },
                    "vendor_extension": {"keep": True},
                }
            ),
        )
    return appliance


@pytest.mark.parametrize("debug", ["0", "1"])
def test_nvidia_selectors_separate_loaders_and_preserve_vendor_inputs(
    nvidia_payload: RootedPaths,
    debug: str,
) -> None:
    """Publish private selectors and architecture links without rewriting drivers."""
    paths = nvidia_payload
    directory = paths.root / "session"
    directory.mkdir()
    inputs = {
        path: path.read_bytes() for path in paths("/usr/nvidia/share").rglob("*.json")
    }
    env = {
        "GOW_DEBUG": debug,
        "LD_LIBRARY_PATH": "/stock/application",
        "LD_PRELOAD": "/stock/interposer.so",
        "GOW_BRIDGE_LIBRARY_PATH": "/bridge/lib",
        "GOW_MESA_DRIVERS": "/bridge/dri",
        "GOW_FIXTURE_LABEL": "fixture-session",
    }
    bridge, application = session_environment.nvidia_environments(
        env=env, runtime=directory, role="legacy-x11"
    )
    assert env["LD_LIBRARY_PATH"] == "/stock/application"
    assert bridge["LD_LIBRARY_PATH"] == (
        f"{paths('/usr/nvidia/lib')}:{paths('/usr/nvidia/lib32')}:/bridge/lib"
    )
    assert application["LD_LIBRARY_PATH"].endswith(":/stock/application")
    assert bridge["LIBGL_DRIVERS_PATH"] == "/bridge/dri"
    assert "LIBGL_DRIVERS_PATH" not in application
    assert bridge["LD_PRELOAD"] == "/stock/interposer.so"
    assert application["LD_PRELOAD"] == (
        f"{directory}/injected-cuda/$LIB/libcuda.so.1:"
        f"{directory}/injected-cuda/$LIB/libGLX_nvidia.so.0:/stock/interposer.so"
    )
    for environment in (bridge, application):
        assert environment["GOW_DEBUG"] == debug
        assert environment["GOW_FIXTURE_LABEL"] == "fixture-session"
        assert environment["__GLX_VENDOR_LIBRARY_NAME"] == "nvidia"
        assert environment["VK_DRIVER_FILES"] == str(directory / "nvidia-vulkan.json")
    for name, library in (
        ("nvidia-egl.json", "libEGL_nvidia.so.0"),
        ("nvidia-vulkan.json", "libGLX_nvidia.so.0"),
        ("10_wayland.json", "libnvidia-egl-wayland.so.1"),
    ):
        assert json.loads((directory / name).read_text(encoding="utf-8")) == {
            "file_format_version": "1.0.0",
            "ICD": {
                "library_path": str(paths("/usr/nvidia/lib") / library),
                "api_version": "1.3.275",
            },
            "vendor_extension": {"keep": True},
        }
    for token, architecture in (("lib64", "lib"), ("lib", "lib32")):
        for library in ("libcuda.so.1", "libGLX_nvidia.so.0"):
            link = directory / "injected-cuda" / token / library
            assert link.is_symlink()
            assert link.readlink() == paths(f"/usr/nvidia/{architecture}/{library}")
    assert {path: path.read_bytes() for path in inputs} == inputs


@pytest.mark.parametrize("debug", ["0", "1"])
def test_native_gpu_environment_keeps_cuda_without_global_glx_interposition(
    nvidia_payload: RootedPaths, monkeypatch: pytest.MonkeyPatch, debug: str
) -> None:
    """Native GLES keeps real vendor selection without shadowing GLVND symbols."""
    paths = nvidia_payload
    directory = paths.root / "native-session"
    directory.mkdir()
    root_runtime = paths.root / "native-control"
    root_runtime.mkdir()
    for module in ("pcm", "ctl"):
        paths.file(f"/usr/lib/alsa-lib/libasound_module_{module}_pulse.so")

    def gpu_pair(*, requested: str | None) -> tuple[Path, Path]:
        assert requested == "/dev/dri/renderD128"
        return Path("/dev/dri/card1"), Path("/dev/dri/renderD128")

    monkeypatch.setattr(labwc_session, "select_gpu", gpu_pair)
    original = {
        "GOW_DEBUG": debug,
        "LD_PRELOAD": "/operator/interposer.so",
        "LD_LIBRARY_PATH": "/stock/application",
        "WLR_RENDER_DRM_DEVICE": "/dev/dri/renderD128",
        "PULSE_SERVER": "/owned/pulse-socket",
        "PULSE_SINK": "owned-sink",
        "PULSE_SOURCE": "owned-source",
    }
    application = labwc_session.prepare_native_environment(
        env=original,
        runtime=directory,
        root_runtime=root_runtime,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    assert application["LD_PRELOAD"] == (
        f"{directory}/injected-cuda/$LIB/libcuda.so.1:/operator/interposer.so"
    )
    assert application["__GLX_VENDOR_LIBRARY_NAME"] == "nvidia"
    assert application["GOW_DEBUG"] == debug
    assert application["LD_LIBRARY_PATH"].endswith(":/stock/application")
    assert application["WLR_RENDER_DRM_DEVICE"] == "/dev/dri/renderD128"
    assert original["LD_PRELOAD"] == "/operator/interposer.so"
    assert json.loads((root_runtime / "gpu.json").read_text()) == {
        "primary": "/dev/dri/card1",
        "render": "/dev/dri/renderD128",
    }


@pytest.mark.parametrize(
    ("damage", "reason"),
    [
        ("device", "NVIDIA device"),
        ("manifest", "invalid NVIDIA driver manifest"),
        ("platform", "missing injected NVIDIA EGL platform library"),
        ("cuda32", "missing injected NVIDIA CUDA library"),
    ],
)
def test_nvidia_startup_refuses_incomplete_injection(
    damage: str, reason: str, nvidia_payload: RootedPaths
) -> None:
    """Reject incomplete payloads instead of silently selecting appliance drivers."""
    paths = nvidia_payload
    directory = paths.root / "session"
    directory.mkdir()
    if damage == "manifest":
        paths.file("/usr/nvidia/share/vulkan/icd.d/nvidia_icd.json", "[]")
    else:
        names = {
            "device": "/dev/nvidiactl",
            "platform": "/usr/nvidia/lib/libnvidia-egl-wayland.so.1",
            "cuda32": "/usr/nvidia/lib32/libcuda.so.1",
        }
        paths(names[damage]).unlink()
    with pytest.raises(RuntimeError, match=reason):
        session_environment.nvidia_environments(
            env={}, runtime=directory, role="legacy-x11"
        )


def prepared_state(paths: RootedPaths) -> runtime.StateInitializer:
    """Create valid local state for refusal scenarios.

    Args:
        paths: Isolated filesystem receiving all appliance file accesses.

    Returns:
        An initializer using the test process's existing UID and GID.
    """
    home = paths.root / "home/retro"
    state = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    for name in ("roms", "bios", "system"):
        (state.final / name).mkdir(parents=True, exist_ok=True)
    for name, text in (
        ("data.version", "43.1\n"),
        ("batocera.conf", "system.language=en_US\n"),
        ("machine-id", "fixture-machine-identity\n"),
    ):
        (state.final / "system" / name).write_text(text, encoding="utf-8")
    paths.file("/usr/share/batocera/batocera.version", "43.1\n")
    return state


@pytest.mark.parametrize("damage", ["release", "empty", "symlink", "escape"])
def test_state_outputs_refuse_stale_missing_or_aliased_identity(
    damage: str, appliance: RootedPaths
) -> None:
    """Require nonempty contained regular outputs matching the packaged release."""
    state = prepared_state(appliance)
    state.validate_outputs()
    output = state.final / "system/machine-id"
    if damage == "release":
        (state.final / "system/data.version").write_text("42\n", encoding="utf-8")
    elif damage == "empty":
        output.write_bytes(b"")
    else:
        destination = (
            state.final / "system/batocera.conf"
            if damage == "symlink"
            else appliance.file("/outside/identity")
        )
        output.unlink()
        output.symlink_to(destination)
    with pytest.raises(RuntimeError, match="initialized"):
        state.validate_outputs()


@pytest.mark.parametrize("damage", ["identity", "marker-link", "work", "content"])
def test_state_startup_refusal_preserves_foreign_and_interrupted_content(
    damage: str, appliance: RootedPaths
) -> None:
    """Refuse incompatible or interrupted homes before stock mutation begins."""
    state = prepared_state(appliance)
    if damage in {"identity", "marker-link"}:
        marker = json.dumps(
            {"release": "43.1", "puid": os.getuid() + 1, "pgid": os.getgid()}
        )
        if damage == "identity":
            state.marker.write_text(marker, encoding="utf-8")
        else:
            foreign = appliance.file("/foreign-marker", marker)
            state.marker.symlink_to(foreign)
        reason = "state release/identity mismatch"
    elif damage == "work":
        state.work.mkdir()
        (state.work / "evidence").write_bytes(b"interrupted population")
        reason = "interrupted or unrelated"
    else:
        reason = "unrecognized contents"
    configuration = state.final / "system/batocera.conf"
    with pytest.raises(RuntimeError, match=reason):
        state.run()
    assert configuration.read_text(encoding="utf-8") == "system.language=en_US\n"
    if damage == "work":
        assert (state.work / "evidence").read_bytes() == b"interrupted population"
    if damage == "marker-link":
        assert state.marker.is_symlink()
    assert not state.seed.exists()


def test_account_creation_is_confined_and_existing_identity_is_not_rewritten(
    appliance: RootedPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Append absent identities once and refuse an incompatible existing user."""
    group_file = appliance.file("/etc/group", "stock:x:12:\n")
    passwd_file = appliance.file("/etc/passwd", "stock:x:12:12::/:/bin/false\n")

    def missing_number(number: int) -> None:
        raise KeyError(number)

    def missing_name(name: str) -> None:
        raise KeyError(name)

    monkeypatch.setattr(grp, "getgrgid", missing_number)
    monkeypatch.setattr(grp, "getgrnam", missing_name)
    monkeypatch.setattr(pwd, "getpwuid", missing_number)
    monkeypatch.setattr(pwd, "getpwnam", missing_name)
    assert runtime.account(1234, 2345) == "gowfull1234"
    assert (
        group_file.read_text(encoding="utf-8") == "stock:x:12:\ngowfull2345:x:2345:\n"
    )
    assert passwd_file.read_text(encoding="utf-8") == (
        "stock:x:12:12::/:/bin/false\n"
        "gowfull1234:x:1234:2345:GoW full x86:/userdata/system:/bin/bash\n"
    )

    def existing_group(number: int) -> grp.struct_group:
        return grp.struct_group(("existing", "x", number, []))

    def incompatible_user(number: int) -> pwd.struct_passwd:
        return pwd.struct_passwd(("existing", "x", number, 99, "", "/", "/bin/false"))

    monkeypatch.setattr(grp, "getgrgid", existing_group)
    monkeypatch.setattr(pwd, "getpwuid", incompatible_user)
    before = passwd_file.read_bytes(), group_file.read_bytes()
    with pytest.raises(RuntimeError, match="incompatible primary GID"):
        runtime.account(1234, 2345)
    assert (passwd_file.read_bytes(), group_file.read_bytes()) == before


def test_wayland_connection_borrows_socket_permissions_and_owns_only_connection(
    tmp_path: Path,
) -> None:
    """Connect locally without relaxing the server's directory or socket mode."""
    path = tmp_path / "wayland-fixture"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind(str(path))
        server.listen(1)
        path.chmod(0o600)
        before = path.stat().st_mode, tmp_path.stat().st_mode
        with runtime.connect_wayland(
            {"XDG_RUNTIME_DIR": str(tmp_path), "WAYLAND_DISPLAY": path.name}
        ) as connection:
            accepted, _ = server.accept()
            with accepted:
                connection.sendall(b"owned-session")
                assert accepted.recv(32) == b"owned-session"
                assert connection.gettimeout() is None
        assert path.exists()
        assert (path.stat().st_mode, tmp_path.stat().st_mode) == before
    with pytest.raises(RuntimeError, match="WAYLAND_DISPLAY is missing"):
        runtime.connect_wayland({})


class FrontendProcesses:
    """Replace stock executables with owned Python processes and literal results."""

    def __init__(self, directory: Path, stop_flag: str) -> None:
        """Select which stock flag the first frontend process creates."""
        self.directory: Path = directory
        self.stop_flag: str = stop_flag
        self.calls: list[tuple[list[str], dict[str, str]]] = []

    def __call__(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        """Record selected frontend inputs and run an independently specified child."""
        assert env is not None
        self.calls.append((list(command), dict(env)))
        flag = self.stop_flag if len(self.calls) == 1 else ""
        return session_process.launch_process(
            [
                sys.executable,
                str(EXECUTABLE_FIXTURES / "frontend_flag.py"),
                flag,
                str(self.directory),
            ],
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )


@pytest.mark.parametrize(
    "flag", ["restart.please", "reboot.please", "shutdown.please", ""]
)
def test_frontend_flags_control_restarts_and_restore_caller_resources(
    flag: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Honor stock restart/quit decisions without changing the caller's cwd or env."""
    userdata = tmp_path / "userdata"
    userdata.mkdir()
    executable = tmp_path / "batocera-settings-get"
    fixture_executable(executable)
    monkeypatch.setenv("PATH", str(tmp_path))
    original_chdir = os.chdir

    def enter_userdata(path: str | Path) -> None:
        original_chdir(userdata if str(path) == "/userdata" else path)

    monkeypatch.setattr(os, "chdir", enter_userdata)
    cwd = Path.cwd()
    handlers = {
        number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)
    }
    process_factory = FrontendProcesses(tmp_path, flag)
    frontend = runtime.Frontend(process_factory, time.monotonic, time.sleep)
    env = dict(os.environ, LANG="caller-language")
    result = frontend.run(env, tmp_path, ["fixture-frontend", "--windowed"])
    assert result == (0 if flag in {"reboot.please", "shutdown.please"} else 7)
    assert len(process_factory.calls) == (2 if flag == "restart.please" else 1)
    assert process_factory.calls[0][0] == ["fixture-frontend", "--windowed"]
    if flag == "restart.please":
        assert process_factory.calls[1][0] == [
            "fixture-frontend",
            "--windowed",
            "--no-startup-game",
        ]
    assert all(
        environment["LANG"] == "fr_FR.UTF-8" for _, environment in process_factory.calls
    )
    assert env["LANG"] == "caller-language"
    assert Path.cwd() == cwd
    assert all(
        signal.getsignal(number) == handler for number, handler in handlers.items()
    )
    assert not any((tmp_path / name).exists() for name in runtime.Frontend.FLAGS)
    assert frontend.children == []


class SessionProcesses:
    """Supply real local children for display, bus, daemon and frontend roles."""

    def __init__(self, directory: Path, configuration: Path) -> None:
        """Borrow the private session directory used for readiness effects."""
        self.directory: Path = directory
        self.children: list[subprocess.Popen[bytes]] = []
        self.environments: list[dict[str, str]] = []
        self.configuration: Path = configuration
        self.timing_at_frontend: bytes | None = None

    def __call__(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        """Allocate processes whose readiness is visible through files and procfs."""
        assert env is not None
        self.environments.append(dict(env))
        if command[0] == "dbus-daemon":
            program = EXECUTABLE_FIXTURES / "session_bus.py"
            arguments = [str(self.directory / "bus")]
        elif command[0] == "fixture-frontend":
            self.timing_at_frontend = self.configuration.read_bytes()
            program = EXECUTABLE_FIXTURES / "session_frontend.py"
            arguments = [str(self.directory / "frontend.json")]
        else:
            program = EXECUTABLE_FIXTURES / "session_daemon.py"
            arguments = []
        child = session_process.launch_process(
            [sys.executable, str(program), *arguments],
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )
        self.children.append(child)
        return child


def fixture_executable(path: Path) -> None:
    """Copy the maintained appliance-tool fixture under its required stock name."""
    shutil.copyfile(EXECUTABLE_FIXTURES / "appliance_tool.py", path)
    path.chmod(0o700)


@pytest.mark.parametrize(
    "existing",
    [b"# initialized private profile\n", b"global.retroarch.video_refresh_rate=75\n"],
)
def test_session_startup_authenticates_before_frontend_and_revokes_resources(
    nvidia_payload: RootedPaths, monkeypatch: pytest.MonkeyPatch, existing: bytes
) -> None:
    """Exercise normal startup ordering and cleanup with no native display claims."""
    paths = nvidia_payload
    directory = paths.root / "session"
    directory.mkdir()
    tools = paths.root / "tools"
    home = paths.root / "profile"
    system = home / "userdata/system"
    system.mkdir(parents=True)
    configuration = system / "batocera.conf"
    configuration.write_bytes(existing)
    monkeypatch.setattr(runtime, "HOME", home)
    tools.mkdir()
    for name in ("xauth", "xset", "batocera-resolution", "hotkeygen"):
        fixture_executable(tools / name)
    for name in ("pcm", "ctl"):
        paths.file(f"/usr/lib/alsa-lib/libasound_module_{name}_pulse.so")

    def session_paths(value: str | Path) -> Path:
        """Expose only real child status records alongside the appliance fixture."""
        path = Path(value)
        if len(path.parts) == 4 and path.parts[1] == "proc" and path.parts[2].isdigit():
            return path
        return paths(value)

    monkeypatch.setattr(runtime, "Path", session_paths)
    monkeypatch.setenv("PATH", str(tools))
    descriptor = os.open(os.devnull, os.O_RDONLY)
    env = {
        "PATH": str(tools),
        "GOW_CHILD_RUNTIME": str(directory),
        "GOW_XAUTH": str(tools / "xauth"),
        "GOW_XWAYLAND": "fixture-xwayland",
        "WAYLAND_SOCKET": str(descriptor),
        "WAYLAND_DISPLAY": "wolf-display",
        "SWAYSOCK": "wolf-control",
        "PULSE_SERVER": "/fixture/pulse",
        "PULSE_SINK": "fixture-sink",
        "PULSE_SOURCE": "fixture-sink.monitor",
        "GAMESCOPE_WIDTH": "1280",
        "GAMESCOPE_HEIGHT": "720",
        "GAMESCOPE_REFRESH": "120",
    }
    processes = SessionProcesses(directory, configuration)
    session = runtime.LegacySession(processes, time.monotonic, time.sleep)
    assert session.run(["fixture-frontend"], env) == 17
    expected = (
        existing
        if b"global.retroarch.video_refresh_rate" in existing
        else existing + b"global.retroarch.video_refresh_rate=120\n"
    )
    assert processes.timing_at_frontend == expected
    assert configuration.read_bytes() == expected
    app_env = json.loads((directory / "frontend.json").read_text(encoding="utf-8"))
    assert app_env["DISPLAY"] == ":0"
    assert app_env["HOME"] == "/userdata/system"
    assert app_env["XDG_RUNTIME_DIR"] == str(directory)
    assert app_env["SDL_VIDEODRIVER"] == "x11"
    assert app_env["QT_QPA_PLATFORM"] == "xcb"
    assert app_env["PULSE_SERVER"] == "unix:/fixture/pulse"
    assert app_env["DBUS_SESSION_BUS_ADDRESS"] == f"unix:path={directory}/bus"
    assert not {"WAYLAND_DISPLAY", "WAYLAND_SOCKET", "SWAYSOCK"} & app_env.keys()
    assert (directory / "resolution.json").read_text(encoding="utf-8") == (
        "['setOutput', 'auto']"
    )
    assert (directory / "context.txt").read_text(encoding="utf-8") == (
        "['--default-context']"
    )
    assert env["WAYLAND_DISPLAY"] == "wolf-display"
    assert env["PULSE_SERVER"] == "/fixture/pulse"
    assert processes.environments[0]["WAYLAND_SOCKET"] == str(descriptor)
    assert len(processes.children) == 5
    assert all(child.poll() is not None for child in processes.children)
    assert not (directory / "Xauthority").exists()
    assert (directory / "xwayland.log").is_file()
    with pytest.raises(OSError, match=r"\[Errno 9\]") as error:
        os.fstat(descriptor)
    assert error.value.errno == errno.EBADF


@pytest.fixture
def native_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pytestconfig: pytest.Config
) -> dict[str, str]:
    """Model only input confinement and root ownership, not backend or child I/O."""
    (tmp_path / "home/userdata/system").mkdir(parents=True)
    (tmp_path / "home/userdata/system/batocera.conf").write_text(
        "# initialized private profile\n", encoding="utf-8"
    )
    modes: list[dict[str, object]] = [
        {"width": 1280, "height": 720, "refresh": 0, "current": True}
    ]
    output: dict[str, object] = {
        "name": "inner-discovered",
        "enabled": True,
        "modes": modes,
        "adaptive_sync": True,
        "transform": "normal",
        "scale": 1,
        "position": {"x": 0, "y": 0},
    }
    (tmp_path / "state.json").write_text(json.dumps([output]), encoding="utf-8")
    modes[0].update(width=1920, height=1080)
    (tmp_path / "next-state.json").write_text(json.dumps([output]), encoding="utf-8")
    producer = tmp_path / "producer.json"
    producer.write_text('{"width":1920,"height":1080,"refresh":120}', encoding="utf-8")
    producer.chmod(0o600)
    backend = tmp_path / "wlr-randr"
    fixture = pytestconfig.rootpath / "tests/unit/runtime/resolution_backend_fixture.py"
    backend.write_text(
        f"#!/bin/sh\nexec {shlex.quote(sys.executable)} "
        f'{shlex.quote(str(fixture))} "$@"\n',
        encoding="utf-8",
    )
    backend.chmod(0o700)
    real_load = load_producer_mode
    real_stat = os.fstat

    def load_owned_mode(path: Path) -> ProducerMode:
        def root_stat(descriptor: int) -> os.stat_result:
            info = list(real_stat(descriptor))
            info[4] = 0
            return os.stat_result(info)

        with monkeypatch.context() as ownership:
            ownership.setattr(os, "fstat", root_stat)
            return real_load(path)

    original_open = os.open

    def no_startup_capability_exercise(
        path: str | bytes | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        if os.fspath(path) in ("/dev/uinput", b"/dev/uinput"):
            message = "Ordinary native startup attempted a raw-input capability test"
            raise AssertionError(message)
        return original_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", no_startup_capability_exercise)
    monkeypatch.setattr(runtime, "load_producer_mode", load_owned_mode)
    monkeypatch.setattr(runtime, "HOME", tmp_path / "home")
    monkeypatch.setattr(
        runtime, "ResolutionAdapter", partial(ResolutionAdapter, backend=backend)
    )
    environment = dict(
        os.environ,
        WAYLAND_DISPLAY="owned-inner",
        TEST_RESOLUTION_BACKEND=str(tmp_path),
        GOW_SESSION_MODE_FILE=str(producer),
        GOW_RESOLUTION_RECEIPT_DIR=str(tmp_path / "receipts"),
        GAMESCOPE_WIDTH="640",
        GAMESCOPE_HEIGHT="480",
        GAMESCOPE_REFRESH="30",
    )
    environment.pop("WAYLAND_SOCKET", None)
    return environment


def test_native_client_synchronizes_before_timing_and_stock_exec(
    native_client: dict[str, str], tmp_path: Path
) -> None:
    """A real child sees producer pixels and nominal120, not inherited requests."""
    selection = profile_selection("batocera-v44-v3")
    command = [sys.executable, str(EXECUTABLE_FIXTURES / "native_output_consumer.py")]
    # Exercise the native startup boundary without entering the privileged launcher.
    status = runtime.run_native_client(
        command=command, env=native_client, selection=selection
    )
    assert status == 0
    observed = json.loads((tmp_path / "consumer.json").read_text(encoding="utf-8"))
    current = observed["outputs"][0]["modes"][0]
    assert (current["width"], current["height"], current["refresh"]) == (1920, 1080, 0)
    assert "global.retroarch.video_refresh_rate=120" in observed["timing"]


@pytest.mark.parametrize(("stdin_state", "status"), [("closed", 0), ("cloexec", 23)])
def test_native_client_supplies_eof_without_changing_parent_stdin(
    native_client: dict[str, str], tmp_path: Path, stdin_state: str, status: int
) -> None:
    """Both exec generations get /dev/null; an owned CLOEXEC dirfd stays usable."""
    result = subprocess.run(  # noqa: S603 - fixed isolated driver, no shell.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "native_stdin_driver.py"),
            stdin_state,
            str(tmp_path),
            str(status),
        ],
        env=native_client,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == status, result.stderr.decode()
    for role in ("application", "descendant"):
        observed = json.loads((tmp_path / f"{role}.json").read_text(encoding="utf-8"))
        assert "stat_errno" not in observed, observed
        assert observed["stat"][0] & 0o170000 == 0o020000, observed
        assert observed["stat"][-1] == observed["null_rdev"], observed
        assert observed["flags"] == 0, observed
        assert observed["read"] == "", observed
        if role == "application":
            assert observed["descendant_status"] == 0
    driver = json.loads((tmp_path / "driver.json").read_text(encoding="utf-8"))
    assert driver["status"] == status
    if stdin_state == "closed":
        assert driver["before"] == driver["after"] == {"errno": 9}
    else:
        assert driver["after"].pop("usable_directory") is True
        assert driver["before"] == driver["after"]
        assert driver["before"]["flags"] == 1


def test_default_process_factory_still_inherits_stdin(
    tmp_path: Path,
) -> None:
    """The unchanged supervisor composition passes an inherited pipe sentinel."""
    result = subprocess.run(  # noqa: S603 - fixed isolated driver, no shell.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "native_stdin_driver.py"),
            "inherited",
            str(tmp_path),
            "0",
        ],
        input=b"legacy stdin sentinel",
        capture_output=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode()
    application = json.loads(
        (tmp_path / "application.json").read_text(encoding="utf-8")
    )
    assert application["read"] == b"legacy stdin sentinel".hex()
    assert application["stat"][0] & 0o170000 == 0o010000
    assert application["descendant_status"] == 0
    descendant = json.loads((tmp_path / "descendant.json").read_text(encoding="utf-8"))
    assert descendant["stat"][0] & 0o170000 == 0o010000
    assert descendant["read"] == ""


@pytest.mark.parametrize(
    "failure",
    [
        "malformed-initial",
        "ambiguous-output",
        "ambiguous-current",
        "unsupported-refresh",
        "unsupported-scale",
        "unsupported-transform",
        "unsupported-adaptive-sync",
        "unsupported-position",
        "invalid-dimensions",
        "failed-apply",
        "failed-initial-query",
        "failed-readback",
        "malformed-readback",
        "wrong-readback",
        "changed-metadata",
    ],
)
def test_native_client_refuses_bad_output_before_timing_or_child(
    native_client: dict[str, str], tmp_path: Path, failure: str
) -> None:
    """A zero apply status alone never admits a consumer or timing mutation."""
    state_path = tmp_path / "state.json"
    next_path = tmp_path / "next-state.json"
    initial = json.loads(state_path.read_text(encoding="utf-8"))
    after = json.loads(next_path.read_text(encoding="utf-8"))
    config = tmp_path / "home/userdata/system/batocera.conf"
    before_config = config.read_bytes()
    if failure == "malformed-initial":
        state_path.write_text("not-json", encoding="utf-8")
    elif failure == "ambiguous-output":
        state_path.write_text(json.dumps(initial * 2), encoding="utf-8")
    elif failure == "ambiguous-current":
        initial[0]["modes"] *= 2
        state_path.write_text(json.dumps(initial), encoding="utf-8")
    elif failure == "invalid-dimensions":
        initial[0]["modes"][0]["width"] = True
        state_path.write_text(json.dumps(initial), encoding="utf-8")
    elif failure.startswith("unsupported-"):
        key = failure.removeprefix("unsupported-").replace("-", "_")
        if key == "refresh":
            initial[0]["modes"][0]["refresh"] = 60
        else:
            initial[0][key] = {
                "scale": 2,
                "transform": "90",
                "adaptive_sync": False,
                "position": {"x": "0", "y": 0},
            }[key]
        state_path.write_text(json.dumps(initial), encoding="utf-8")
    elif failure.startswith("failed-"):
        key = {
            "failed-apply": "TEST_APPLY_EXIT",
            "failed-initial-query": "TEST_QUERY_EXIT",
            "failed-readback": "TEST_AFTER_QUERY_EXIT",
        }[failure]
        native_client[key] = "73"
    elif failure == "malformed-readback":
        next_path.write_text("{broken", encoding="utf-8")
    elif failure == "wrong-readback":
        after[0]["modes"][0]["height"] = 720
        next_path.write_text(json.dumps(after), encoding="utf-8")
    else:
        after[0]["position"]["x"] = 9
        next_path.write_text(json.dumps(after), encoding="utf-8")
    with pytest.raises(RuntimeError):
        runtime.run_native_client(
            command=[
                sys.executable,
                str(EXECUTABLE_FIXTURES / "native_output_consumer.py"),
            ],
            env=native_client,
            selection=profile_selection("batocera-v44-v3"),
        )
    assert not (tmp_path / "consumer.json").exists()
    assert config.read_bytes() == before_config
    outcomes = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (tmp_path / "receipts").glob("*.json")
    ]
    assert len(outcomes) == 1
    assert outcomes[0]["verified"] is False
    commands = [
        json.loads(line)
        for line in (tmp_path / "commands.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    applies = [args for args in commands if args != ["--json"]]
    assert len(applies) == (
        1
        if failure
        in {
            "failed-apply",
            "failed-readback",
            "malformed-readback",
            "wrong-readback",
            "changed-metadata",
        }
        else 0
    )


@pytest.mark.parametrize(
    "failure",
    [
        "missing-inner",
        "outer-socket",
        "missing-mode",
        "bad-mode",
        "legacy",
    ],
)
def test_native_client_admission_failure_never_queries_or_launches(
    native_client: dict[str, str],
    tmp_path: Path,
    failure: str,
) -> None:
    """Existing connection, immutable mode and backend prerequisite gates remain."""
    selection = profile_selection("batocera-v44-v3")
    if failure == "missing-inner":
        native_client.pop("WAYLAND_DISPLAY")
    elif failure == "outer-socket":
        native_client["WAYLAND_SOCKET"] = "3"
    elif failure == "missing-mode":
        native_client.pop("GOW_SESSION_MODE_FILE")
    elif failure == "bad-mode":
        (tmp_path / "producer.json").write_text("{}", encoding="utf-8")
    else:
        selection = profile_selection("batocera-v43.1-generic")
    config = tmp_path / "home/userdata/system/batocera.conf"
    before = config.read_bytes()
    with pytest.raises((RuntimeError, ValueError)):
        runtime.run_native_client(
            command=[
                sys.executable,
                str(EXECUTABLE_FIXTURES / "native_output_consumer.py"),
            ],
            env=native_client,
            selection=selection,
        )
    assert not (tmp_path / "consumer.json").exists()
    assert not (tmp_path / "commands.jsonl").exists()
    assert config.read_bytes() == before
