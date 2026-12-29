"""Preserve authenticated legacy startup and partial-allocation cleanup."""

import errno
import json
import os
import shutil
import signal
import time
from pathlib import Path

import pytest

from batocera_gow.runtime.session import legacy as runtime
from batocera_gow.runtime.session import process as session_process

from .environment_fixtures import RootedPaths
from .executables import fixture_executable
from .legacy_fixtures import (
    SessionProcesses,
    stock_audio_fixture,
    stock_environment_fixture,
)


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


@pytest.mark.parametrize("stage", ["cookie", "xauth", "log"])
def test_session_partial_setup_revokes_owned_resources(
    stage: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Revoke transferred descriptors and cookies after each setup allocation fails."""
    monkeypatch.setattr(runtime, "nvidia_environments", stock_environment_fixture)
    monkeypatch.setattr(runtime, "require_alsa_pulse", stock_audio_fixture)
    cookie = tmp_path / "Xauthority"
    log = tmp_path / "xwayland.log"
    true = shutil.which("true")
    assert true is not None
    if stage == "cookie":
        cookie.write_bytes(b"foreign cookie")
    elif stage == "log":
        log.mkdir()
    descriptor = os.open(os.devnull, os.O_RDONLY)
    env = {
        "GOW_CHILD_RUNTIME": str(tmp_path),
        "WAYLAND_SOCKET": str(descriptor),
        "GOW_XAUTH": str(tmp_path / "missing-xauth") if stage == "xauth" else true,
        "PULSE_SERVER": "unix:/session-pulse",
        "PULSE_SINK": "session-sink",
        "PULSE_SOURCE": "session-sink.monitor",
        "GAMESCOPE_WIDTH": "1280",
        "GAMESCOPE_HEIGHT": "720",
        "GAMESCOPE_REFRESH": "60",
    }
    original = {
        number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGINT)
    }
    session = runtime.LegacySession(
        session_process.launch_process, time.monotonic, time.sleep
    )
    expected_error = {
        "cookie": FileExistsError,
        "xauth": FileNotFoundError,
        "log": IsADirectoryError,
    }[stage]
    try:
        with pytest.raises(expected_error):
            session.run([true], env)
        if stage == "cookie":
            assert cookie.read_bytes() == b"foreign cookie"
        else:
            assert not cookie.exists()
        if stage == "log":
            assert log.is_dir()
        assert session.children == []
        for number, handler in original.items():
            assert signal.getsignal(number) == handler
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)
    finally:
        session.close()
        try:
            os.close(descriptor)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
