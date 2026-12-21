"""Exercise installed DuckStation policy, owned overrides and real exec behavior."""

import errno
import fcntl
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.duckstation_backend import active_backend
from batocera_gow.runtime.duckstation_install import launcher_environment
from batocera_gow.runtime.duckstation_visual import (
    VisualError,
    select_visual,
)
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.system_override import install_override

EXECUTABLE_FIXTURES = Path(__file__).with_name("runtime_executable_fixtures")


@pytest.fixture
def override_asset(pytestconfig: pytest.Config) -> Path:
    """Provide the declared build input, not a Python-module-adjacent resource."""
    return pytestconfig.rootpath / "build-assets/runtime/es_systems_gow_duckstation.cfg"


@pytest.fixture(params=("legacy", "v44"))
def installation_asset(override_asset: Path, request: pytest.FixtureRequest) -> Path:
    """Exercise identical conservative ownership for both shipped PSX commands."""
    if request.param == "v44":
        return override_asset.with_name("es_systems_gow_duckstation_v44.cfg")
    return override_asset


def invoke(program: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run installed modules with a finite lifetime and inherited stock environment."""
    return subprocess.run(  # noqa: S603 - The interpreter and test program are controlled fixtures.
        [sys.executable, str(program), *arguments],
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )


@pytest.fixture
def profile(tmp_path: Path) -> tuple[Path, Path]:
    """Create owned userdata containing an unrelated catalog to preserve."""
    home = tmp_path / "home"
    destination = home / "userdata/system/configs/emulationstation"
    destination.mkdir(parents=True)
    (destination / "es_systems_other.cfg").write_text(
        "<systemList><system><name>nes</name><command>user-nes</command></system></systemList>",
        encoding="utf-8",
    )
    return home, destination


def test_startup_installs_only_partial_command_and_repeated_install_is_noop(
    profile: tuple[Path, Path],
    installation_asset: Path,
) -> None:
    """Install once without replacing unrelated bytes or an existing inode."""
    override_asset = installation_asset
    home, directory = profile
    before = (directory / "es_systems_other.cfg").read_bytes()
    assert (
        install_override(
            home,
            os.getuid(),
            os.getgid(),
            override_asset,
            system_name="psx",
            override_name="es_systems_gow_duckstation.cfg",
        )
        == "installed"
    )
    destination = directory / "es_systems_gow_duckstation.cfg"
    identity = destination.stat()
    assert destination.read_bytes() == override_asset.read_bytes()
    assert (
        install_override(
            home,
            os.getuid(),
            os.getgid(),
            override_asset,
            system_name="psx",
            override_name="es_systems_gow_duckstation.cfg",
        )
        == "already-installed"
    )
    current = destination.stat()
    assert (current.st_ino, current.st_mtime_ns) == (
        identity.st_ino,
        identity.st_mtime_ns,
    )
    assert (directory / "es_systems_other.cfg").read_bytes() == before
    (directory / "es_systems_conflict.cfg").write_text(
        "<systemList><system><name>psx</name><command>user-psx</command></system></systemList>",
        encoding="utf-8",
    )
    assert (
        install_override(
            home,
            os.getuid(),
            os.getgid(),
            override_asset,
            system_name="psx",
            override_name="es_systems_gow_duckstation.cfg",
        )
        == "preserved-conflicting-psx-command"
    )
    assert destination.stat().st_ino == identity.st_ino


@pytest.mark.parametrize(
    "conflict",
    [
        "destination",
        "partial",
        "full",
        "backend",
        "malformed",
        "symlink",
        "directory-symlink",
    ],
)
def test_startup_preserves_modified_or_conflicting_user_commands(
    tmp_path: Path,
    profile: tuple[Path, Path],
    installation_asset: Path,
    conflict: str,
) -> None:
    """Refuse unsafe directories and leave foreign commands and targets untouched."""
    override_asset = installation_asset
    home, directory = profile
    destination = directory / "es_systems_gow_duckstation.cfg"
    outside = tmp_path / "foreign"
    outside.mkdir()
    sentinel = outside / "sentinel"
    sentinel.write_text("never modify", encoding="utf-8")
    if conflict == "destination":
        destination.write_text("user-owned command", encoding="utf-8")
    elif conflict == "symlink":
        destination.symlink_to(sentinel)
    elif conflict == "directory-symlink":
        directory.rename(directory.with_name("displaced"))
        directory.symlink_to(outside, target_is_directory=True)
    else:
        name = "es_systems.cfg" if conflict == "full" else "es_systems_user.cfg"
        contents = "<command>custom-psx</command>"
        if conflict == "backend":
            contents = (
                '<emulators><emulator name="duckstation" command="custom"/></emulators>'
            )
        text = (
            "<systemList><system><name>psx</name>" + contents + "</system></systemList>"
        )
        (directory / name).write_text(
            "invalid XML" if conflict == "malformed" else text,
            encoding="utf-8",
        )
    if conflict == "directory-symlink":
        with pytest.raises((OSError, ValueError)):
            install_override(
                home,
                os.getuid(),
                os.getgid(),
                override_asset,
                system_name="psx",
                override_name="es_systems_gow_duckstation.cfg",
            )
    else:
        result = install_override(
            home,
            os.getuid(),
            os.getgid(),
            override_asset,
            system_name="psx",
            override_name="es_systems_gow_duckstation.cfg",
        )
        assert result.startswith("preserved-")
    assert sentinel.read_text(encoding="utf-8") == "never modify"
    if conflict == "destination":
        assert destination.read_text(encoding="utf-8") == "user-owned command"
    elif conflict == "symlink":
        assert destination.is_symlink()
    else:
        assert not destination.exists()


@pytest.mark.parametrize("renderer", ["OpenGL", "Vulkan", "Software", "Automatic"])
@pytest.mark.parametrize("debug", ["0", "1"])
def test_wrapper_exec_preserves_pid_environment_and_non_qt_arguments(
    tmp_path: Path,
    renderer: str,
    debug: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exec the stock consumer without changing its parent, loader or media argv."""
    monkeypatch.setenv("GOW_DEBUG", debug)
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=" + renderer + "\n", encoding="utf-8")
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    witness = tmp_path / "discovery"
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(witness),
        "success",
    )
    assert result.returncode == 0, result.stderr
    observed = json.loads(result.stdout)
    assert observed["parent"] == os.getpid(), "wrapper must exec rather than spawn"
    suffix = ["-batch", "-nogui", "--", "private disc.chd"]
    assert observed["argv"] == (
        ["-visual", "0x125", *suffix] if renderer == "OpenGL" else suffix
    )
    assert observed["path"] == os.environ["PATH"]
    assert observed["loader"] == os.environ.get("LD_LIBRARY_PATH")
    assert witness.exists() is (renderer == "OpenGL")
    assert observed["debug"] == debug
    events = [json.loads(line) for line in result.stderr.splitlines()]
    assert bool(events) is (debug == "1")
    if events:
        assert events[0]["facts"] == {"renderer": renderer, "platform": "unset"}
        assert events[1]["operation"] == "correction"
        assert events[1]["outcome"] == (
            "entered" if renderer == "OpenGL" else "skipped"
        )
        assert events[-1]["operation"] == "exec"
    assert "private disc" not in result.stderr


def _fill_stderr_socket(sender: socket.socket) -> bytes:
    """Fill the small kernel send buffer before the wrapper is started."""
    block = b"F" * 512
    for queued in range(64):
        try:
            assert sender.send(block, socket.MSG_DONTWAIT) == len(block)
        except BlockingIOError:
            assert queued > 0
            return block * queued
    pytest.fail("Unix stream stderr did not reach backpressure")


@pytest.mark.parametrize("debug", ["0", "1"])
@pytest.mark.parametrize("full", [False, True], ids=["available", "full"])
@pytest.mark.parametrize("transport", ["pipe", "unix-stream"])
def test_unread_stderr_preserves_exec(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    debug: str,
    transport: str,
    *,
    full: bool,
) -> None:
    """Inherited pipe and uvloop-style stderr keep the same stock exec behavior."""
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=Vulkan\n", encoding="utf-8")
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    filler = b""
    if transport == "pipe":
        read_fd, write_fd = os.pipe()
    else:
        sender, receiver = socket.socketpair()
        with sender, receiver:
            sender.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1)
            if full:
                filler = _fill_stderr_socket(sender)
            read_fd, write_fd = receiver.detach(), sender.detach()
    with (
        os.fdopen(read_fd, "rb") as reader,
        os.fdopen(write_fd, "wb", buffering=0) as inherited,
    ):
        before_flags = fcntl.fcntl(inherited, fcntl.F_GETFL)
        assert not before_flags & os.O_NONBLOCK
        if full and transport == "pipe":
            filler = b"F" * fcntl.fcntl(inherited, fcntl.F_GETPIPE_SZ)
            assert inherited.write(filler) == len(filler)
        result = subprocess.run(  # noqa: S603 - maintained wrapper and exec consumer.
            [
                sys.executable,
                str(EXECUTABLE_FIXTURES / "duckstation_launch.py"),
                str(settings),
                str(child),
                str(tmp_path / "discovery"),
                "success",
            ],
            env={**os.environ, "GOW_DEBUG": debug},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=inherited,
            text=True,
            timeout=3,
            check=False,
        )
        assert result.returncode == 0
        observed = json.loads(result.stdout)
        assert observed["debug"] == debug
        assert observed["stderr_flags"] == before_flags
        assert fcntl.fcntl(inherited, fcntl.F_GETFL) == before_flags
        inherited.close()
        output = reader.read()
    if full:
        assert output == filler
    else:
        lines = output.splitlines(keepends=True)
        assert len(lines) <= 32
        assert len(output) <= 8192
        assert all(len(line) <= 512 and line.endswith(b"\n") for line in lines)
        operations = [json.loads(line)["operation"] for line in lines]
        assert operations == (
            ["settings", "correction", "exec"] if debug == "1" else []
        )
    assert b"private disc" not in output


@pytest.mark.parametrize("debug", ["0", "1"])
@pytest.mark.parametrize("full", [False, True], ids=["available-pipe", "full-pipe"])
@pytest.mark.parametrize("route", ["direct", "stock"])
def test_root_owned_stderr_survives_actual_privilege_drop(
    debug: str, route: str, *, full: bool
) -> None:
    """The app emits despite denied reopening and stock's close_fds boundary."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("authorized local root subprocess requires sudo")
    result = subprocess.run(  # noqa: S603 - authorized maintained isolated root fixture.
        [
            sudo,
            "-n",
            sys.executable,
            str(EXECUTABLE_FIXTURES / "restricted_debug_pipe.py"),
            "root",
            debug,
            "full" if full else "available",
            route,
        ],
        capture_output=True,
        text=True,
        timeout=8,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    observed = json.loads(result.stdout)
    assert observed["returncode"] == 0, observed
    before, consumer = map(json.loads, observed["stdout"].splitlines())
    assert before["uid"] == before["gid"] == 1000
    assert before["groups"] == []
    assert before["uids"] == before["gids"] == [1000, 1000, 1000]
    assert before["capabilities"] == {"CapPrm": 0, "CapEff": 0, "CapAmb": 0}
    assert before["reopen_errno"] == errno.EACCES
    assert before["capability_present"] is (route == "direct")
    assert observed["pipe_uid"] == 0
    assert observed["pipe_mode"] == 0o600
    assert observed["unchanged_identity"]
    assert not observed["before_flags"] & os.O_NONBLOCK
    assert (
        observed["after_flags"]
        == before["stderr_flags"]
        == consumer["stderr_flags"]
        == observed["before_flags"]
    )
    assert consumer["uid"] == consumer["gid"] == 1000
    assert consumer["groups"] == []
    assert consumer["descriptors"] == before["descriptors"]
    assert consumer["debug"] == debug
    assert consumer["argv"] == ["-batch", "-nogui", "--", "private disc.chd"]
    output = observed["stderr"]
    if full:
        assert observed["full_bytes"] > 0
        assert output == "F" * observed["full_bytes"]
    else:
        lines = output.splitlines(keepends=True)
        assert bool(lines) is (debug == "1")
        assert len(lines) <= 32
        assert len(output.encode()) <= 8192
        assert all(len(line.encode()) <= 512 and line.endswith("\n") for line in lines)
        if lines:
            events = list(map(json.loads, lines))
            assert events[0]["operation"] == "settings"
            assert events[-1]["operation"] == "exec"
            assert all(event["component"] == "duckstation" for event in events)
    assert "private disc" not in output


@pytest.mark.parametrize("debug", ["0", "1"])
def test_native_wayland_opengl_never_discovers_an_x11_visual(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, debug: str
) -> None:
    """Preserve the stock native Qt route and its generated OpenGL arguments."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "wayland")
    monkeypatch.setenv("GOW_DEBUG", debug)
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=OpenGL\n", encoding="utf-8")
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    witness = tmp_path / "discovery"
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(witness),
        "failure",
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["argv"] == [
        "-batch",
        "-nogui",
        "--",
        "private disc.chd",
    ]
    assert not witness.exists()
    assert bool(result.stderr) is (debug == "1")
    if debug == "1":
        events = [json.loads(line) for line in result.stderr.splitlines()]
        assert events[1]["facts"] == {"reason": "native-wayland"}


@pytest.mark.parametrize(
    "contents",
    [
        "[GPU]\nRenderer=OpenGL\n",
        "[GPU]\n",
        "[GPU]\nRenderer=OpenGL\nRenderer=Vulkan\n",
    ],
)
@pytest.mark.parametrize("debug", ["0", "1"])
def test_wrapper_failure_never_executes_uncorrected_or_falls_back(
    tmp_path: Path,
    contents: str,
    debug: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid settings or failed discovery never reach the stock executable."""
    monkeypatch.setenv("GOW_DEBUG", debug)
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    settings = tmp_path / "settings.ini"
    settings.write_text(contents, encoding="utf-8")
    child = tmp_path / "stock-consumer"
    marker = tmp_path / "launched"
    shutil.copyfile(EXECUTABLE_FIXTURES / "mark_launch.py", child)
    child.chmod(0o755)
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(tmp_path / "discovery"),
        "failure",
    )
    assert result.returncode != 0
    assert not marker.exists()
    assert (
        "No fallback was attempted" in result.stderr
        or "No uncorrected" in result.stderr
    )
    assert "private disc" not in result.stderr
    assert str(settings) not in result.stderr
    events = [
        json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")
    ]
    assert bool(events) is (debug == "1")
    if events:
        assert events[-1]["outcome"] == "refused"
        assert events[-1]["facts"]["reason"] in {"settings", "visual-discovery"}


@pytest.mark.parametrize("debug", [None, "PRIVATE-POLICY"])
def test_wrapper_default_and_malformed_policy_at_real_exec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, debug: str | None
) -> None:
    """Missing policy reaches stock with off; malformed policy never launches."""
    if debug is None:
        monkeypatch.delenv("GOW_DEBUG", raising=False)
    else:
        monkeypatch.setenv("GOW_DEBUG", debug)
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=Vulkan\n", encoding="utf-8")
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    witness = tmp_path / "discovery"
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(witness),
        "failure",
    )
    if debug is None:
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["debug"] == "0"
        assert result.stderr == ""
    else:
        assert result.returncode == 1
        assert result.stdout == ""
        assert "GOW_DEBUG must be exactly 0 or 1" in result.stderr
        assert "PRIVATE" not in result.stderr
    assert not witness.exists()


def test_wrapper_events_never_echo_unknown_stock_settings_or_platform(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unrecognized selections retain stock behavior but become safe categories."""
    monkeypatch.setenv("GOW_DEBUG", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "PRIVATE-PLATFORM")
    monkeypatch.setenv("PRIVATE-ENVIRONMENT", "PRIVATE-VALUE")
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=PRIVATE-RENDERER\n", encoding="utf-8")
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    witness = tmp_path / "discovery"
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(witness),
        "failure",
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["argv"] == [
        "-batch",
        "-nogui",
        "--",
        "private disc.chd",
    ]
    events = [json.loads(line) for line in result.stderr.splitlines()]
    assert events[0]["facts"] == {"renderer": "other", "platform": "other"}
    assert events[1]["facts"] == {"reason": "not-opengl"}
    assert not witness.exists()
    assert "PRIVATE" not in result.stderr
    assert "private disc" not in result.stderr


class DriverDisplay:
    """Supply ordered driver responses without opening a native display."""

    def __init__(self, scenario: str = "normal") -> None:
        """Select one controlled driver outcome and retain attempted contexts."""
        self.scenario: str = scenario
        self.tried: list[tuple[int, bool, int, int]] = []
        self.closed: bool = False

    def initialize(self) -> None:
        """Leave the synthetic driver ready without allocating EGL resources."""

    def configs(self, *, es: bool) -> list[int]:
        """Return driver order with an oversized first candidate."""
        if self.scenario == "no-exact":
            return [90]
        return [40] if es else [90, 20, 30]

    def attribute(self, config: int, key: int) -> int:
        """Return native visual IDs or the candidate's component depth."""
        native_visual_attribute = 0x302E
        oversized_config = 90
        if key == native_visual_attribute:
            return {90: 0x925, 20: 0x125, 30: 0x325, 40: 0x425}[config]
        return 10 if config == oversized_config else 8

    def context_supported(
        self, config: int, *, es: bool, major: int, minor: int
    ) -> bool:
        """Record each attempt and accept desktop 4.5 or ES unless exhausted."""
        self.tried.append((config, es, major, minor))
        supported_minor = 5
        return (es or minor == supported_minor) and self.scenario != "exhausted"

    def validate(self, visual: int) -> None:
        """Reject a selected visual only for the foreign-screen scenario."""
        if self.scenario == "wrong-screen":
            message = f"Visual {visual} belongs to a different screen"
            raise VisualError(message)

    def close(self) -> None:
        """Record accidental disposal of the caller-owned driver session."""
        self.closed = True


def test_live_policy_selects_first_exact_config_not_first_or_arbitrary_depth32() -> (
    None
):
    """Prefer the first exact RGBA8 configuration and preserve version order."""
    display = DriverDisplay()
    expected_visual = 0x125
    assert select_visual(display, prefer_es=False) == expected_visual
    assert display.tried == [(20, False, 4, 6), (20, False, 4, 5)]
    assert display.closed is False


def test_live_policy_retains_existing_es_preference_and_validates_selected_screen() -> (
    None
):
    """Retain ES preference while rejecting wrong screens and exhausted contexts."""
    preferred = DriverDisplay("prefer-es")
    expected_visual = 0x425
    assert select_visual(preferred, prefer_es=True) == expected_visual
    assert preferred.tried == [(40, True, 3, 2)]
    refused = DriverDisplay("wrong-screen")
    with pytest.raises(VisualError):
        select_visual(refused, prefer_es=False)
    assert refused.closed is False
    exhausted = DriverDisplay("exhausted")
    with pytest.raises(VisualError):
        select_visual(exhausted, prefer_es=False)
    expected_attempts = 14
    assert len(exhausted.tried) == expected_attempts
    assert preferred.closed is False
    assert exhausted.closed is False


@pytest.mark.parametrize("mode", ["OpenGL", "OpenGLES", "Vulkan"])
@pytest.mark.parametrize(
    "defect",
    [
        "none",
        "resize",
        "preference-only",
        "framebuffer-first",
        "context-first",
        "fallback",
        "recreated",
        "partial",
        "unrelated-tail",
        "device-tail",
        "context-tail",
        "fallback-tail",
        "header-tail",
    ],
)
def test_active_backend_requires_ordered_real_consumer_records(
    mode: str, defect: str
) -> None:
    """Classify only complete active-device evidence, never a preference or fallback."""
    api = "OpenGL" if mode == "OpenGLES" else mode
    attempt = "[    0.0100] I/Host: Trying to create a " + api + " GPU device...\n"
    context = ""
    if mode != "Vulkan":
        context = (
            "[    0.0200] I/OpenGLContext: Created an OpenGL"
            + (" ES" if mode == "OpenGLES" else "")
            + " context\n"
        )
    framebuffer = "[    0.0300] I/GPU_HW: Created HW framebuffer of 1024x512\n"
    complete = attempt + context + framebuffer
    records = {
        "none": complete,
        "preference-only": attempt,
        "framebuffer-first": framebuffer + attempt + context,
        "context-first": (
            (context or "[    0.0050] I/OpenGLContext: Created an OpenGL context\n")
            + attempt
            + framebuffer
        ),
        "resize": (
            complete + "[    0.0400] I/GPU_HW: Created HW framebuffer of 2048x1024\n"
        ),
        "fallback": (
            complete
            + "[    0.0400] E(CreateGPU): Failed to initialize OpenGL renderer, "
            "falling back to software renderer\n"
        ),
        "recreated": complete + attempt,
        "partial": complete.rstrip("\n"),
        "unrelated-tail": (
            complete + "[    0.0400] I/System: incomplete unrelated diagnostic"
        ),
        "device-tail": complete + attempt.rstrip("\n"),
        "context-tail": (complete + "[    0.0400] I/OpenGLContext: Created an OpenGL"),
        "fallback-tail": complete + "[    0.0400] E(CreateGPU): Failed to initialize",
        "header-tail": complete + "[    0.",
    }
    data = records[defect]
    assert active_backend(data.encode("utf-8")) == (
        mode if defect in ("none", "resize", "unrelated-tail") else None
    )


def test_live_policy_uses_driver_first_config_only_when_no_exact_rgba8_exists() -> None:
    """Fall back to driver order only when no exact RGBA8 configuration exists."""
    display = DriverDisplay("no-exact")
    expected_visual = 0x925
    assert select_visual(display, prefer_es=False) == expected_visual
    assert display.tried == [(90, False, 4, 6), (90, False, 4, 5)]


@pytest.mark.parametrize(
    "state", ["installed", "modified", "symlink", "missing", "conflicting"]
)
def test_native_launch_prefix_comes_from_the_exact_installed_es_override(
    tmp_path: Path,
    override_asset: Path,
    state: str,
) -> None:
    """Expose the wrapper only for an unchanged, unambiguous installed command."""
    installed = tmp_path / "es_systems_gow_duckstation.cfg"
    if state in ("installed", "conflicting"):
        installed.write_bytes(override_asset.read_bytes())
        if state == "conflicting":
            (tmp_path / "es_systems_custom.cfg").write_text(
                "<systemList><system><name>psx</name><command>user-psx</command></system></systemList>",
                encoding="utf-8",
            )
    elif state == "modified":
        installed.write_text(
            "<systemList><system><name>psx</name><command>custom</command></system></systemList>",
            encoding="utf-8",
        )
    elif state == "symlink":
        installed.symlink_to(override_asset)
    original = {
        "PATH": "/stock/bin:/usr/bin",
        "LD_LIBRARY_PATH": "/stock/libraries",
        "sentinel": "preserved",
    }
    environment = dict(original)
    if state != "installed":
        with pytest.raises((OSError, ValueError, RuntimeError)):
            launcher_environment(installed, override_asset, environment)
        assert environment == original
        return
    result = launcher_environment(installed, override_asset, environment)
    assert environment == original
    assert result == {
        "PATH": "/opt/gow-full-x86/emulator-wrappers:/stock/bin:/usr/bin",
        "LD_LIBRARY_PATH": "/stock/libraries",
        "sentinel": "preserved",
    }


def test_v44_native_command_matches_the_stock_launcher_and_preserves_environment(
    tmp_path: Path, pytestconfig: pytest.Config
) -> None:
    """Direct cases validate the same installed44 PSX command as the frontend."""
    asset = (
        pytestconfig.rootpath
        / "build-assets/runtime/es_systems_gow_duckstation_v44.cfg"
    )
    installed = tmp_path / "es_systems_gow_duckstation.cfg"
    installed.write_bytes(asset.read_bytes())
    original = {"PATH": "/usr/bin", "QT_QPA_PLATFORM": "wayland"}
    result = launcher_environment(
        installed=installed,
        asset=asset,
        environment=original,
        selection=profile_selection("batocera-v44-v3"),
    )
    assert result == {
        "PATH": "/opt/gow-full-x86/emulator-wrappers:/usr/bin",
        "QT_QPA_PLATFORM": "wayland",
    }
    assert original == {"PATH": "/usr/bin", "QT_QPA_PLATFORM": "wayland"}
    with pytest.raises(RuntimeError, match="command contract"):
        launcher_environment(installed, asset, original)


def test_failed_publication_open_removes_only_owned_staging(
    profile: tuple[Path, Path],
    override_asset: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unwind staging after an OS open failure without touching user catalogs."""
    home, directory = profile
    before = {path.name: path.read_bytes() for path in directory.iterdir()}
    original_open = os.open

    def refuse_creation(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        """Fail at exclusive file creation while retaining actual directory I/O."""
        if flags & os.O_CREAT:
            raise PermissionError(errno.EACCES, "Controlled publication failure")
        return original_open(path, flags, mode, dir_fd=dir_fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", refuse_creation)
        with pytest.raises(PermissionError):
            install_override(
                home,
                os.getuid(),
                os.getgid(),
                override_asset,
                system_name="psx",
                override_name="es_systems_gow_duckstation.cfg",
            )
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == before


@pytest.mark.parametrize("debug", ["0", "1"])
@pytest.mark.parametrize("integration", [False, True])
def test_post_configgen_wrapper_refuses_uncontained_writer_before_real_exec(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    debug: str,
    *,
    integration: bool,
) -> None:
    """Only integration refuses an ordinary-disk writer before stock can start."""
    monkeypatch.setenv("GOW_DEBUG", debug)
    if integration:
        monkeypatch.setenv("GOW_NATIVE_RESULTS", "/home/retro/.native-evidence")
    else:
        monkeypatch.delenv("GOW_NATIVE_RESULTS", raising=False)
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=Vulkan\n", encoding="utf-8")
    (tmp_path / "source-root").mkdir(mode=0o700)
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(tmp_path / "discovery"),
        "source-quota",
    )
    if integration:
        assert result.returncode != 0
        assert result.stdout == ""
        assert "Source-log containment mount is absent" in result.stderr
        assert list((tmp_path / "source-root").iterdir()) == []
    else:
        assert result.returncode == 0, result.stderr
        observed = json.loads(result.stdout)
        assert observed["parent"] == os.getpid()
        assert observed["argv"] == ["-batch", "-nogui", "--", "private disc.chd"]
        assert observed["debug"] == debug
