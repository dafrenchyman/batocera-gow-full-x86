"""Exercise probe decisions with owned files/processes, not native acceptance."""

import base64
import ctypes
import errno
import importlib.machinery
import importlib.util
import json
import os
import select
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PosixPath
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from PIL import Image

from batocera_gow.runtime.diagnostics import emulator_probe as emulator
from batocera_gow.runtime.diagnostics import legacy_hotkey_metadata, transport_probe
from batocera_gow.runtime.diagnostics.transport_probe import ProbeError, object_record
from batocera_gow.runtime.emulator_lifecycle import (
    BlankCheckpointError,
    MrBoomCompletion,
    ProcessIdentity,
)
from batocera_gow.runtime.input_transport import OwnedProcess, process_stat
from batocera_gow.runtime.media_catalog import emulator_case
from batocera_gow.runtime.mounted_media import MediaSelection
from batocera_gow.runtime.native_diagnostics import Desktop
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.emulator_probe_helpers import (
    legacy_hotkey_metadata_smoke as metadata_fixture,
)

if TYPE_CHECKING:
    from _ctypes import CFuncPtr

    # Native callback pointers have no public generic ctypes annotation.
    from ctypes import _Pointer  # pyright: ignore[reportPrivateUsage]


HELPERS = Path(__file__).with_name("emulator_probe_helpers")


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        ("small-width", False),
        ("small-height", False),
        ("blank", False),
        ("border-only", False),
        ("bezel-only", False),
        ("dark-playfield", True),
        ("static-center", True),
        ("many-colors", True),
    ],
)
def test_render_evidence_requires_sufficient_nonblank_center_pixels(
    tmp_path: Path, scenario: str, *, expected: bool
) -> None:
    """A static image can qualify, but a border or undersized preview cannot."""
    size = {
        "small-width": (255, 224),
        "small-height": (256, 223),
    }.get(scenario, (256, 224))
    image = Image.new("RGB", size, "black")
    try:
        if scenario == "border-only":
            image.paste("white", (0, 0, size[0], 1))
            image.paste("white", (0, 0, 1, size[1]))
        elif scenario == "bezel-only":
            image.paste("yellow", (0, 0, 44, size[1]))
            image.paste("yellow", (212, 0, size[0], size[1]))
            image.paste("white", (0, 0, size[0], 18))
            image.paste("white", (0, 210, size[0], size[1]))
        elif scenario == "dark-playfield":
            # A static score and terrain leave the middle of the playfield black.
            image.paste("red", (108, 24, 120, 30))
            image.paste("orange", (62, 191, 194, 206))
        elif scenario != "blank":
            image.paste("white", (100, 90, 120, 110))
        if scenario == "many-colors":
            for offset in range(24):
                image.putpixel((110 + offset, 100), (offset, 30, 60))
        path = tmp_path / "capture.png"
        image.save(path)
    finally:
        image.close()
    before = path.read_bytes()
    assert emulator.rendered_content(path) is expected
    assert emulator.rendered_content(path) is expected
    assert path.read_bytes() == before


@pytest.mark.parametrize("blank", [False, True])
def test_exit_checkpoint_publishes_only_nonblank_capture_and_caches_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, blank: bool
) -> None:
    """A failed pixel barrier is not cached or counted as successful evidence."""
    captures: list[Path] = []

    def capture(path: Path) -> dict[str, object]:
        captures.append(path)
        with (
            Image.new("RGB", (256, 224), "black") as image,
            path.open("xb") as stream,
        ):
            if not blank or len(captures) > 1:
                image.paste("white", (100, 90, 120, 110))
            image.save(stream, format="PNG")
        return {
            "path": path.name,
        }

    monkeypatch.setattr(emulator, "capture_checkpoint", capture)
    probe = emulator.EmulatorProbe(tmp_path)
    if blank:
        with pytest.raises(BlankCheckpointError, match="output became blank"):
            probe.checkpoint("emulator-before-exit")
        assert probe.captures == {}
    observed = probe.checkpoint("emulator-before-exit")
    assert probe.checkpoint("emulator-before-exit") == observed
    assert len(captures) == (2 if blank else 1)
    assert observed["path"] == "emulator-before-exit.png"
    assert probe.captures == {"emulator-before-exit": observed}
    assert probe.result["status"] == "failed"


def test_duckstation_discovery_treats_same_name_zombie_as_departed(
    tmp_path: Path,
) -> None:
    """A retained short-lived metadata child must not abort the probe's scan."""
    command = shutil.which("true")
    assert command is not None
    executable = tmp_path / "duckstation-qt"
    shutil.copyfile(command, executable)
    executable.chmod(0o700)
    probe = emulator.EmulatorProbe(tmp_path, case="psx-duckstation")
    # This is the copied system fixture, not a path from test input.
    with subprocess.Popen([executable]) as child:  # noqa: S603
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        process = Path(f"/proc/{child.pid}")
        assert (process / "comm").read_text().strip() == "duckstation-qt"
        with pytest.raises(ProcessLookupError):
            probe.selected_process_candidate(process)


@pytest.mark.parametrize("release", ["43.1", "44"])
def test_duckstation_fixture_skips_bios_animation_only_for_native44(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, release: str
) -> None:
    """Only owned44 qualification state opts into the stock fast-boot setting."""
    configuration = tmp_path / "batocera.conf"
    configuration.write_text("operator.setting=preserved\n", encoding="utf-8")
    settings = tmp_path / "duckstation/settings.ini"
    probe = emulator.EmulatorProbe(
        tmp_path,
        case="psx-duckstation",
        image_selection=(
            ImageSelection("44", "v3", "stock-labwc")
            if release == "44"
            else ImageSelection("43.1", "generic", "xwayland-openbox")
        ),
    )
    monkeypatch.setattr(
        emulator,
        "Path",
        local_input_view(
            {"/userdata/system/batocera.conf": configuration}, {}, tmp_path / "unused"
        ),
    )
    monkeypatch.setattr(emulator, "DUCKSTATION_SETTINGS", settings)
    probe.prepare_duckstation_renderer()
    actual = configuration.read_text(encoding="utf-8")
    assert actual.startswith("operator.setting=preserved\n")
    assert "psx.bezel=none\n" in actual
    assert ("psx.duckstation_PatchFastBoot=true\n" in actual) is (release == "44")


@pytest.mark.parametrize("generated", ["true", "false", "missing"])
def test_duckstation_renderer_records_actual_generated_fastboot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generated: str
) -> None:
    """A requested fixture setting cannot replace its actual generated value."""
    settings = tmp_path / "settings.ini"
    settings.write_text(
        "[GPU]\nRenderer=OpenGL\n[BIOS]\n"
        + ("" if generated == "missing" else "PatchFastBoot=" + generated + "\n"),
        encoding="utf-8",
    )
    monkeypatch.setattr(emulator, "DUCKSTATION_SETTINGS", settings)
    probe = emulator.EmulatorProbe(
        tmp_path,
        case="psx-duckstation",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    actor = OwnedProcess(os.getpid())
    try:
        probe.emulator_identity = ProcessIdentity(actor.pid, actor.start)
        probe.emulator_fd = actor.fd
        probe.result["prerequisites"] = {"bios": {"status": "available"}}
        with settings.open("rb") as pinned_log:
            probe.duckstation_log_fd = pinned_log.fileno()
            if generated == "true":
                assert probe.duckstation_renderer() is True
                prerequisites = object_record(probe.result["prerequisites"])
                bios = object_record(prerequisites["bios"])
                assert bios["fast_boot"] is True
            else:
                with pytest.raises(ProbeError, match="fast-boot"):
                    probe.duckstation_renderer()
    finally:
        actor.close()


class MetadataChild(subprocess.Popen[bytes]):
    """Use a real local child while shortening only its external wait deadline."""

    def wait(self, timeout: float | None = None) -> int:
        """Exercise metadata timeout and escalation without a five-second sleep."""
        return super().wait(timeout=0.1 if timeout in (1, 5) else timeout)


@pytest.fixture
def metadata_children() -> Iterator[list[subprocess.Popen[bytes]]]:
    """Reap children even if metadata parsing or an ownership assertion fails."""
    children: list[subprocess.Popen[bytes]] = []
    try:
        yield children
    finally:
        for child in children:
            if child.stdin is not None:
                child.stdin.close()
            if child.poll() is None:
                child.kill()
            child.wait(timeout=3)
            if child.stdout is not None:
                child.stdout.close()


@pytest.mark.parametrize("mode", ["success", "failed", "timeout", "ignore-term"])
def test_xemu_metadata_uses_disposable_config_and_always_reaps_its_child(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    metadata_children: list[subprocess.Popen[bytes]],
    mode: str,
) -> None:
    """Metadata failures preserve private output without overwriting game state."""
    game_config = tmp_path / "xemu.toml"
    game_config.write_text("operator game configuration", encoding="utf-8")
    executable = tmp_path / "inventoried-xemu"
    executable.write_bytes(b"local synthetic executable identity")
    configurations: list[Path] = []
    monkeypatch.setenv("DISPLAY", ":fixture")
    monkeypatch.setenv("XAUTHORITY", str(tmp_path / "private-cookie"))

    def local_path(value: str | os.PathLike[str]) -> Path:
        path = Path(value)
        return executable if path == Path("/usr/bin/xemu") else path

    def spawn(
        arguments: Sequence[str],
        *,
        stdout: int,
        stderr: int,
        # Preserve Popen's keyword; the fixed helper ignores application metadata env.
        env: Mapping[str, str] | None = None,  # noqa: ARG001
    ) -> subprocess.Popen[bytes]:
        assert list(arguments[:2]) == ["/usr/bin/xemu", "-config_path"]
        assert list(arguments[3:]) == ["-version"]
        configuration = Path(arguments[2])
        configurations.append(configuration)
        assert configuration != game_config
        assert configuration.parent.parent == tmp_path
        assert configuration.parent.stat().st_mode & 0o777 == 0o700
        # This stdlib-only external producer can be forcibly killed. Do not let
        # interpreter site hooks create an unrelated, half-written coverage DB.
        child = MetadataChild(  # Fixed local metadata producer, no stock binary.
            [
                sys.executable,
                "-I",
                "-S",
                str(HELPERS / "xemu_metadata.py"),
                str(configuration),
                mode,
            ],
            stdout=stdout,
            stderr=stderr,
            bufsize=0,
        )
        metadata_children.append(child)
        deadline = time.monotonic() + 3
        while not configuration.exists() and time.monotonic() < deadline:
            time.sleep(0.005)
        assert (
            configuration.read_text(encoding="utf-8") == "private helper configuration"
        )
        return child

    monkeypatch.setattr(emulator, "Path", local_path)
    monkeypatch.setattr(subprocess, "Popen", spawn)
    if mode == "success":
        observed = emulator.xemu_identity(tmp_path)
        assert object_record(observed["reported_version"]) == {
            "argument": "-version",
            "exit_code": 0,
            "disposable_config": True,
            "version": "0.8.123",
            "revision": "a" * 40,
            "date": "Mon Jan 1 01:02:03 AM UTC 2024",
        }
        assert observed["executable"] == "/usr/bin/xemu"
        assert "private" not in json.dumps(observed)
        assert str(tmp_path) not in json.dumps(observed)
    elif mode == "failed":
        with pytest.raises(ProbeError, match="metadata helper failed"):
            emulator.xemu_identity(tmp_path)
    else:
        with pytest.raises(subprocess.TimeoutExpired):
            emulator.xemu_identity(tmp_path)
    assert len(metadata_children) == 1
    assert (
        metadata_children[0].poll()
        == {
            "success": 0,
            "failed": 4,
            "timeout": -signal.SIGTERM,
            "ignore-term": -signal.SIGKILL,
        }[mode]
    )
    assert len(configurations) == 1
    assert not configurations[0].parent.exists()
    assert game_config.read_text(encoding="utf-8") == "operator game configuration"
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "inventoried-xemu",
        "xemu-metadata-private.json",
        "xemu.toml",
    ]
    private = object_record(
        json.loads((tmp_path / "xemu-metadata-private.json").read_bytes())
    )
    assert base64.b64decode(str(private["stdout_base64"])).startswith(b"ready\n")
    assert private["stdout_eof"] is True
    assert private["stderr_eof"] is True
    assert private["exit_observed"] is True


@pytest.mark.parametrize("missing", ["DISPLAY", "XAUTHORITY"])
def test_xemu_metadata_refuses_unauthenticated_session_before_allocating(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    """Require authenticated display context before allocating metadata files."""
    monkeypatch.setenv("DISPLAY", ":fixture")
    monkeypatch.setenv("XAUTHORITY", "private-cookie")
    monkeypatch.delenv(missing)
    with pytest.raises(ProbeError, match="Authenticated native X11 required"):
        emulator.xemu_identity(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_native_xemu_metadata_refuses_a_cookie_without_owned_listener(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Legacy display strings cannot authenticate a stock-LabWC metadata helper."""
    monkeypatch.setenv("DISPLAY", ":fixture")
    monkeypatch.setenv("XAUTHORITY", "untrusted-legacy-cookie")

    def spawn(
        arguments: Sequence[str], *, stdout: int, stderr: int
    ) -> subprocess.Popen[bytes]:
        del arguments, stdout, stderr
        pytest.fail("Unauthenticated native metadata allocated a child")

    monkeypatch.setattr(subprocess, "Popen", spawn)
    with pytest.raises(ProbeError, match="Authenticated native X11 listener required"):
        emulator.xemu_identity(
            tmp_path, selection=ImageSelection("44", "v3", "stock-labwc")
        )
    assert list(tmp_path.iterdir()) == []


class CoreLibrary:
    """Expose a local libretro information ABI without loading a stock core."""

    def __init__(self, name: bytes | None, version: bytes | None) -> None:
        """Keep the C callback and its backing byte strings alive during the query."""
        self.name: bytes | None
        self.version: bytes | None
        self.name, self.version = name, version

        def information(pointer: "_Pointer[emulator.CoreInfo]") -> None:
            pointer.contents.library_name = self.name
            pointer.contents.library_version = self.version

        self.retro_get_system_info: CFuncPtr = ctypes.CFUNCTYPE(
            None, ctypes.POINTER(emulator.CoreInfo)
        )(information)


@pytest.mark.parametrize(
    ("name", "version", "valid"),
    [
        (b"FCEUmm", b"1.2.3 abc+local", True),
        (b"other-core", b"1.2.3", False),
        (None, b"1.2.3", False),
        (b"FCEUmm", None, False),
        (b"FCEUmm", b"private\nfilename", False),
    ],
)
# Independent ABI case fields and lifecycle fixtures preserve every cleanup path.
def test_backend_version_query_requires_expected_core_and_safe_complete_metadata(  # noqa: PLR0913
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    metadata_children: list[subprocess.Popen[bytes]],
    name: bytes | None,
    version: bytes | None,
    *,
    valid: bool,
) -> None:
    """Exercise metadata consumption through a local pointer ABI and process."""
    native_spawn = subprocess.Popen
    library = CoreLibrary(name, version)
    loaded: list[str] = []

    def load(path: str) -> CoreLibrary:
        loaded.append(path)
        return library

    def metadata(
        arguments: Sequence[str],
        *,
        stdout: int,
        stderr: int,
        env: Mapping[str, str] | None = None,
    ) -> subprocess.Popen[bytes]:
        assert list(arguments) == ["/usr/bin/retroarch", "--version"]
        child = native_spawn(
            [sys.executable, "-I", str(HELPERS / "retroarch_metadata.py")],
            stdout=stdout,
            stderr=stderr,
            env=env,
        )
        metadata_children.append(child)
        return child

    monkeypatch.setattr(ctypes, "CDLL", load)
    monkeypatch.setattr(subprocess, "Popen", metadata)
    if valid:
        observed = emulator.backend_versions(
            emulator_case("nes-fceumm"), directory=tmp_path
        )
        assert observed == {
            "retroarch_version": "1.20.0",
            "core_library": "FCEUmm",
            "core_version": "1.2.3 abc+local",
        }
        assert "private" not in json.dumps(observed)
    else:
        with pytest.raises(
            ProbeError,
            match=r"core (library identity differs|version metadata missing)",
        ) as rejected:
            emulator.backend_versions(emulator_case("nes-fceumm"), directory=tmp_path)
        assert "private" not in str(rejected.value)
    assert loaded == ["/usr/lib/libretro/fceumm_libretro.so"]
    retained = object_record(
        json.loads((tmp_path / "retroarch-metadata-private.json").read_bytes())
    )
    assert b"private diagnostic" in base64.b64decode(str(retained["stdout_base64"]))
    assert retained["exit_observed"] is True
    assert retained["stdout_eof"] is True
    assert retained["stderr_eof"] is True


@pytest.mark.parametrize("release", ["43.1", "44"])
@pytest.mark.parametrize(
    "package", ["missing", "not-package", "ambiguous", "wrong-origin"]
)
def test_probe_run_refuses_untrusted_stock_package_before_selecting_media_or_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, package: str, release: str
) -> None:
    """Reject missing, ambiguous or shadowed selected stock before media/input."""
    selection = (
        ImageSelection("43.1", "generic", "xwayland-openbox")
        if release == "43.1"
        else ImageSelection("44", "v3", "stock-labwc")
    )
    module_name = "configgen" if release == "43.1" else "batocera_launch"
    package_root = tmp_path / module_name
    package_root.mkdir()
    launcher = package_root / (
        "emulatorlauncher.py" if release == "43.1" else "launch.py"
    )
    launcher.write_bytes(b"changed stock source with private path")
    specification = importlib.machinery.ModuleSpec(
        module_name, loader=None, is_package=True
    )
    specification.submodule_search_locations = {
        "missing": [],
        "not-package": None,
        "ambiguous": [str(package_root), str(tmp_path / "other")],
        "wrong-origin": [str(package_root)],
    }[package]
    lease_observations: list[str] = []

    def permit() -> None:
        lease_observations.append("valid")

    def find(name: str) -> importlib.machinery.ModuleSpec | None:
        assert name == module_name
        return None if package == "missing" else specification

    monkeypatch.setattr(emulator, "input_permitted", permit)
    monkeypatch.setattr(importlib.util, "find_spec", find)
    probe = emulator.EmulatorProbe(
        tmp_path,
        catalog_path=tmp_path / "absent-private-catalog",
        image_selection=selection,
    )
    expected = "Selected stock launcher package origin differs"
    with pytest.raises(ProbeError, match=expected) as rejected:
        probe.run()
    assert str(rejected.value) == expected
    assert lease_observations == ["valid"]
    assert probe.pad is None
    assert probe.launcher is None
    assert probe.desktop is None
    assert probe.result["native_device_consumption"] == {"status": "untested"}
    assert "media" not in probe.result
    assert not (tmp_path / "selection.json").exists()
    assert launcher.read_bytes() == b"changed stock source with private path"


@pytest.mark.parametrize(
    "fault",
    ["not-ready", "foreign-uid", "malformed-approval", "unapproved", "ordinary-file"],
)
def test_final_source_requires_owned_transport_approval_and_native_event_node(
    tmp_path: Path, fault: str
) -> None:
    """A real current PID or ordinary readable file does not grant native ownership."""
    ordinary = tmp_path / "private-file"
    ordinary.write_bytes(b"unrelated content")
    report: dict[str, object] = {
        "app_uid": os.getuid(),
        "approved_process_ids": [os.getpid()],
        "final": {
            "source_pid": os.getpid(),
            "node": str(ordinary),
            "sysname": "fixture",
        },
    }
    if fault == "foreign-uid":
        report["app_uid"] = os.getuid() + 1
    elif fault == "malformed-approval":
        report["approved_process_ids"] = "private approval text"
    elif fault == "unapproved":
        report["approved_process_ids"] = []
    probe = emulator.EmulatorProbe(tmp_path)
    with pytest.raises(ProbeError) as rejected:
        probe.pin_final(None if fault == "not-ready" else report)
    assert "private" not in str(rejected.value)
    assert probe.final_fd is None
    assert probe.final_identity is None
    assert ordinary.read_bytes() == b"unrelated content"


def test_changed_pinned_start_identity_records_numeric_failure_without_private_text(
    tmp_path: Path,
) -> None:
    """A live pidfd cannot excuse a different process-start identity."""
    probe = emulator.EmulatorProbe(tmp_path)
    start = process_stat(os.getpid())[1]
    probe.emulator_identity = ProcessIdentity(os.getpid(), start + 1)
    probe.emulator_fd = os.pidfd_open(os.getpid())
    descriptor = probe.emulator_fd
    try:
        with pytest.raises(ProbeError, match="start identity changed"):
            probe.observe_pinned_lifetime(probe.emulator_identity)
        failure = probe.process_observation_failure
        assert failure is not None
        assert failure["pid"] == os.getpid()
        assert failure["expected_start"] == start + 1
        assert failure["current_start"] == start
        assert failure["pidfd_live"] is True
        assert failure["errno"] is None
        assert set(failure) == {
            "role",
            "pid",
            "expected_start",
            "pidfd_live",
            "proc_state",
            "current_start",
            "errno",
        }
        assert "cmdline" not in failure
        assert "environment" not in failure
    finally:
        probe.close_process_observers([])
    with pytest.raises(OSError, match=r"\[Errno 9\] Bad file descriptor") as closed:
        os.fstat(descriptor)
    assert closed.value.errno == errno.EBADF


class ClassifiedDevice:
    """Supply only explicit external udev classifications to the consumer."""

    def __init__(self, properties: dict[str, str]) -> None:
        """Keep each observation independent of the synthetic event-node path."""
        self.properties: Mapping[str, str] = properties


class Classifier:
    """Model the read-only udev lookup, without native libraries or device access."""

    def __init__(self, final: int, pad: int, *, keyboard: bool) -> None:
        """Configure the independently expected final and gamepad classifications."""
        self.final: int
        self.pad: int
        self.keyboard: bool
        self.final, self.pad, self.keyboard = final, pad, keyboard

    def from_device_number(
        self, context: object, kind: str, number: int
    ) -> ClassifiedDevice:
        """Classify only the two declared synthetic event-device numbers."""
        assert context == "local-udev-context"
        assert kind == "char"
        if number == self.final:
            return ClassifiedDevice(
                {
                    "ID_INPUT_KEYBOARD": "1" if self.keyboard else "0",
                    "PRIVATE_SERIAL": "private classifier detail",
                }
            )
        assert number == self.pad
        return ClassifiedDevice({"ID_INPUT_JOYSTICK": "1"})


class UdevObserver:
    """Expose the typed external lookup expected by the probe."""

    def __init__(self, devices: Classifier) -> None:
        """Borrow the declared classification table."""
        self.Devices: emulator.UdevDevices = devices

    def Context(self) -> object:  # noqa: N802  # pyudev's external constructor name.
        """Return a distinct context token checked by the local lookup."""
        return "local-udev-context"


class ShortcutDeclaration:
    """Represent the external stock-generator shortcut declaration."""

    def getHotkeysContext(self) -> dict[str, object]:  # noqa: N802  # Stock API.
        """Declare an independently expected exit action, not observed JSON."""
        return {"name": "retroarch", "keys": {"exit": ["KEY_ESC"]}}


class LibretroDeclaration:
    """Expose only the external libretro-generator construction contract."""

    def LibretroGenerator(self) -> ShortcutDeclaration:  # noqa: N802  # Stock API.
        """Construct the immutable expected shortcut declaration."""
        return ShortcutDeclaration()


class StandaloneShortcutDeclaration:
    """Declare the unchanged standalone-emulator shortcut independently of JSON."""

    def getHotkeysContext(self) -> dict[str, object]:  # noqa: N802  # Stock API.
        """Require the ordinary standalone Alt+F4 exit context."""
        return {"name": "duckstation", "keys": {"exit": ["KEY_LEFTALT", "KEY_F4"]}}


class DuckstationDeclaration:
    """Represent stock firmware and shortcut declarations, not native behavior."""

    bios_lists: object = "fixture stock BIOS list"

    def find_bios(self, lists: object) -> Mapping[str, str]:
        """Declare recognized firmware without reading private BIOS files."""
        assert lists == self.bios_lists
        return {"Uni": "fixture-bios.bin"}

    def DuckstationGenerator(self) -> StandaloneShortcutDeclaration:  # noqa: N802  # Stock API.
        """Construct the independently expected standalone shortcut declaration."""
        return StandaloneShortcutDeclaration()


def local_input_view(
    routes: dict[str, Path], devices: dict[str, int], root_status: Path
) -> Callable[[str | os.PathLike[str]], PosixPath]:
    """Build an explicit synthetic procfs/device metadata view over real files.

    The child opens ordinary local files. Only their reported file kind/device
    and the status owner's UID are synthetic. These tests qualify consumer
    decisions, not kernel input, udev, stock configgen or native acceptance.
    """

    class LocalView(PosixPath):
        """Route selected external paths and model their declared metadata."""

        def stat(self, *, follow_symlinks: bool = True) -> os.stat_result:
            """Preserve real file metadata except declared synthetic event nodes."""
            info = super().stat(follow_symlinks=follow_symlinks)
            target = str(self)
            if str(self.parent).startswith("/proc/") and self.parent.name == "fd":
                target = str(self.readlink())
            if target not in devices:
                return info
            fields = list(info)
            fields[0] = stat.S_IFCHR | 0o600
            return os.stat_result(fields, {"st_rdev": devices[target]})

        def lstat(self) -> os.stat_result:
            """Supply root-controlled status metadata without requiring host chown."""
            info = super().lstat()
            if str(self) != str(root_status):
                return info
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)

    def view(value: str | os.PathLike[str]) -> PosixPath:
        path = Path(value)
        return LocalView(routes.get(str(path), path))

    return view


@dataclass(frozen=True)
class ConsumptionFiles:
    """Own ordinary files standing in for generated settings and input nodes."""

    pad: Path
    final: Path
    status: Path
    profile: Path
    retroarch: Path
    duckstation: Path
    hotkeys: Path


def write_consumption_files(root: Path, backend: str, fault: str) -> ConsumptionFiles:
    """Write independent consumer inputs, corrupting only the selected contract."""
    files = ConsumptionFiles(
        root / "pad-event",
        root / "final-event",
        root / "transport.json",
        root / "es-input.cfg",
        root / "retroarch.cfg",
        root / "duckstation.ini",
        root / "hotkeygen.context",
    )
    files.pad.write_bytes(b"local synthetic pad")
    files.final.write_bytes(b"local synthetic keyboard")
    files.profile.write_text(
        "<inputList><inputConfig>"
        '<input name="b" type="button" id="0"/>'
        '<input name="a" type="button" id="1"/>'
        '<input name="start" type="button" id="7"/>'
        '<input name="select" type="button" id="6"/>'
        "</inputConfig></inputList>",
        encoding="utf-8",
    )
    write_retroarch_settings(files.retroarch, fault)
    write_duckstation_settings(files.duckstation, fault)
    exit_keys = ["KEY_ESC"] if backend == "libretro" else ["KEY_LEFTALT", "KEY_F4"]
    files.hotkeys.write_text(
        json.dumps(
            {
                "name": "retroarch" if backend == "libretro" else "duckstation",
                "keys": {"exit": ["KEY_Q"] if fault == "wrong-exit" else exit_keys},
            }
        ),
        encoding="utf-8",
    )
    return files


def write_retroarch_settings(path: Path, fault: str) -> None:
    """Materialize generated libretro bindings with one optional bad setting."""
    configuration = {
        "input_driver": "udev",
        "input_joypad_driver": "udev",
        "input_player1_b_btn": "0",
        "input_player1_a_btn": "1",
        "input_player1_start_btn": "7",
        "input_player1_select_btn": "6",
        "input_player1_up_btn": "h0up",
        "input_player1_l_x_minus_axis": "-0",
        "input_player1_joypad_index": "0",
    }
    changed = {
        "wrong-driver": ("input_driver", "sdl2"),
        "wrong-button": ("input_player1_start_btn", "6"),
        "wrong-hat": ("input_player1_up_btn", "4"),
        "wrong-axis": ("input_player1_l_x_minus_axis", "+0"),
        "wrong-player": ("input_player1_joypad_index", "1"),
    }.get(fault)
    if changed is not None:
        configuration[changed[0]] = changed[1]
    path.write_text(
        'private_unused_option = "private media filename"\n'
        + "\n".join(f'{key} = "{value}"' for key, value in configuration.items()),
        encoding="utf-8",
    )


def write_duckstation_settings(path: Path, fault: str) -> None:
    """Materialize standalone input and BIOS declarations for the consumer."""
    path.write_text(
        "[InputSources]\nSDL="
        + ("false" if fault == "wrong-driver" else "true")
        + "\nEvdev=false\nXInput=false\nRawInput=false\n"
        "[Pad1]\nType=DigitalController\nCross=SDL-0/A\nStart="
        + ("SDL-0/Back" if fault == "wrong-button" else "SDL-0/Start")
        + "\n[BIOS]\nSearchDirectory=/userdata/bios\nPathNTSCU="
        + ("wrong-bios.bin" if fault == "wrong-firmware" else "fixture-bios.bin")
        + "\nPathPAL=fixture-bios.bin\nPathNTSCJ=fixture-bios.bin\n",
        encoding="utf-8",
    )


def consumption_mapping(backend: str, fault: str) -> str:
    """Declare an SDL mapping independently of the probe's parsed evidence."""
    mapping = (
        "0123456789abcdef0123456789abcdef,Suite fixture,a:b0,b:b1,start:b7,"
        "back:b6,leftx:a0,lefty:a1,dpup:h0.1,"
    )
    if fault == "wrong-name":
        mapping = mapping.replace("Suite fixture", "private wrong name")
    elif backend == "duckstation" and fault == "wrong-hat":
        mapping = mapping.replace("dpup:h0.1", "dpup:h0.4")
    elif backend == "duckstation" and fault == "wrong-axis":
        mapping = mapping.replace("leftx:a0", "leftx:a2")
    if fault == "no-mapping":
        return ""
    if fault == "duplicate-mapping":
        return mapping + "\n" + mapping
    return mapping


def install_consumption_observers(
    monkeypatch: pytest.MonkeyPatch, files: ConsumptionFiles, fault: str
) -> None:
    """Install synthetic external metadata, leaving consumer decisions intact."""
    pad_device, final_device = os.makedev(13, 101), os.makedev(13, 102)
    view = local_input_view(
        {
            "/run/gow-full-x86-input-transport.json": files.status,
            "/userdata/system/configs/retroarch/retroarchcustom.cfg": files.retroarch,
            "/var/run/hotkeygen.context": files.hotkeys,
        },
        {str(files.pad): pad_device, str(files.final): final_device},
        files.status,
    )
    monkeypatch.setattr(emulator, "Path", view)
    monkeypatch.setattr(emulator, "LEGACY_CONTEXT", view("/var/run/hotkeygen.context"))
    monkeypatch.setattr(emulator, "PROFILE", files.profile)
    monkeypatch.setattr(emulator, "DUCKSTATION_SETTINGS", files.duckstation)
    monkeypatch.setattr(transport_probe, "STATUS", view(files.status))
    udev = UdevObserver(
        Classifier(final_device, pad_device, keyboard=fault != "not-keyboard")
    )

    def observe_udev() -> emulator.UdevAPI:
        return udev

    def observe_generator() -> emulator.LibretroGeneratorAPI:
        return LibretroDeclaration()

    def observe_duckstation_generator() -> emulator.DuckstationGeneratorAPI:
        return DuckstationDeclaration()

    monkeypatch.setattr(emulator, "_stock_udev", observe_udev)
    monkeypatch.setattr(emulator, "_stock_libretro_generator", observe_generator)
    monkeypatch.setattr(
        emulator, "_stock_duckstation_generator", observe_duckstation_generator
    )


def consumption_probe(
    root: Path, child: subprocess.Popen[bytes], backend: str, fault: str
) -> emulator.EmulatorProbe:
    """Supply the suite-owned pad and process identities to the real consumer."""
    cases = {
        "libretro": "nes-fceumm",
        "duckstation": "psx-duckstation",
        "xemu": "xbox-xemu",
    }
    probe = emulator.EmulatorProbe(root, case=cases[backend])
    probe.pad_device = os.makedev(13, 101)
    probe.pad_index = 1 if fault == "wrong-player" and backend == "duckstation" else 0
    # pragma: allowlist nextline secret
    probe.guid = "0123456789abcdef0123456789abcdef"
    probe.definition = {
        "name": "Suite fixture",
        "buttons": [304, 305, 314, 315, 316],
        "axes": [0, 1],
        "hat": [16, 17],
        "expected_sdl_counts": [5, 2, 1],
        "bus": 3,
        "vendor": 1,
        "product": 2,
        "version": 1,
        "guide_code": 316,
        "start_code": 315,
    }
    probe.bios_files = {"Uni": ("fixture-bios.bin", "fixture-firmware-identity")}
    probe.result["prerequisites"] = {"bios": {"stock_configured_route": False}}
    probe.result["pad_discovery"] = {
        "sdl": {"latest": {"joysticks": 2 if fault == "multiple-joysticks" else 1}},
    }
    probe.emulator_identity = ProcessIdentity(child.pid, process_stat(child.pid)[1])
    probe.result["profile"] = {"stock_controller_config_consumed": False}
    return probe


@pytest.fixture
def consumption_scenario(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    metadata_children: list[subprocess.Popen[bytes]],
    backend: str,
    fault: str,
) -> Iterator[tuple[emulator.EmulatorProbe, ConsumptionFiles, subprocess.Popen[bytes]]]:
    """Own real child descriptors and files, with explicit synthetic metadata."""
    files = write_consumption_files(tmp_path, backend, fault)
    opened = [
        path
        for path in (files.pad, files.final)
        if fault != path.stem.split("-")[0] + "-unopened"
    ]
    # This descriptor-only child runs no application code and may be killed
    # immediately after stdin closes. Keep unrelated site/coverage hooks out.
    child = subprocess.Popen(  # noqa: S603  # Fixed local child, no native device.
        [
            sys.executable,
            "-I",
            "-S",
            str(HELPERS / "descriptor_consumer.py"),
            *(str(path) for path in opened),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={
            **os.environ,
            "SDL_GAMECONTROLLERCONFIG": consumption_mapping(backend, fault),
            "SDL_JOYSTICK_HIDAPI": "1" if fault == "wrong-environment" else "0",
            "XDG_CONFIG_HOME": "/userdata/system/configs",
            # pragma: allowlist nextline secret
            "PRIVATE_UNRELATED_SECRET": "private process environment detail",
        },
    )
    metadata_children.append(child)
    try:
        assert child.stdout is not None
        assert select.select([child.stdout], [], [], 3)[0]
        assert child.stdout.readline() == b"ready\n"
        files.status.write_text(
            json.dumps(
                {
                    "ready": True,
                    "worker_connected": True,
                    "app_uid": os.getuid(),
                    "approved_process_ids": [child.pid],
                    "sources": [
                        {
                            "name": "batocera hotkeys",
                            "role": "final",
                            "source_pid": child.pid,
                            "sysname": "input-final",
                            "node": str(files.final),
                        }
                    ]
                    + ([] if fault == "no-evmapy" else [{"name": "evmapy"}]),
                }
            ),
            encoding="utf-8",
        )
        files.status.chmod(0o600)
        install_consumption_observers(monkeypatch, files, fault)
        probe = consumption_probe(tmp_path, child, backend, fault)
        try:
            yield probe, files, child
        finally:
            descriptor = probe.final_fd
            failures: list[str] = []
            probe.close_process_observers(failures)
            assert failures == []
            assert probe.final_fd is None
            assert descriptor is not None
            with pytest.raises(
                OSError, match=r"\[Errno 9\] Bad file descriptor"
            ) as closed:
                os.fstat(descriptor)
            assert closed.value.errno == errno.EBADF
    finally:
        if child.stdin is not None:
            child.stdin.close()


def assert_consumption_evidence(
    probe: emulator.EmulatorProbe, child: subprocess.Popen[bytes], backend: str
) -> None:
    """Check independently expected mappings and live process ownership."""
    observed = object_record(probe.result["native_device_consumption"])
    assert observed["status"] == "passed"
    if backend == "libretro":
        assert observed["final_device"] == [13, 102]
        assert observed["generated_mapping"] == {
            "input_player1_b_btn": "0",
            "input_player1_a_btn": "1",
            "input_player1_start_btn": "7",
            "input_player1_select_btn": "6",
        }
        assert observed["final_source"] == {
            "pid": child.pid,
            "start": process_stat(child.pid)[1],
            "pinned_live": True,
        }
    else:
        assert observed["input_source"] == "SDL"
        assert observed["consumer_topology"] == {
            "discovered_joysticks": 1,
            "opened_joysticks": [[13, 101]],
            "configured_player_index": 0,
            "index_basis": "single-observed-suite-pad",
        }
        assert (
            object_record(observed["generated_mapping"])["Pad1.Start"] == "SDL-0/Start"
        )
        assert (
            object_record(object_record(probe.result["prerequisites"])["bios"])[
                "stock_configured_route"
            ]
            is True
        )
    assert observed["pad_device"] == [13, 101]
    assert observed["opened_devices"] in (
        [[13, 101], [13, 102]],
        [[13, 102], [13, 101]],
    )
    assert (
        object_record(probe.result["profile"])["stock_controller_config_consumed"]
        is True
    )


@pytest.mark.parametrize(
    ("backend", "fault"),
    [
        ("libretro", fault)
        for fault in (
            "none",
            "pad-unopened",
            "final-unopened",
            "not-keyboard",
            "wrong-driver",
            "wrong-button",
            "wrong-hat",
            "wrong-axis",
            "wrong-player",
            "wrong-exit",
            "no-evmapy",
        )
    ]
    + [
        ("duckstation", fault)
        for fault in (
            "none",
            "pad-unopened",
            "wrong-driver",
            "wrong-button",
            "wrong-hat",
            "wrong-axis",
            "wrong-player",
            "wrong-exit",
            "no-evmapy",
            "wrong-firmware",
            "wrong-environment",
            "no-mapping",
            "duplicate-mapping",
            "wrong-name",
            "multiple-joysticks",
        )
    ],
)
def test_consumption_requires_opened_devices_generated_mapping_and_exit_context(
    consumption_scenario: tuple[
        emulator.EmulatorProbe, ConsumptionFiles, subprocess.Popen[bytes]
    ],
    backend: str,
    fault: str,
) -> None:
    """Require opened devices, generated bindings and matching stock shortcuts."""
    probe, files, child = consumption_scenario
    original_config = files.retroarch.read_bytes()
    if fault == "none":
        assert probe.native_consumption()
        assert_consumption_evidence(probe, child, backend)
    else:
        if fault in ("pad-unopened", "final-unopened"):
            assert probe.native_consumption() is False
        else:
            with pytest.raises(ProbeError):
                probe.native_consumption()
        assert probe.result["native_device_consumption"] == {"status": "untested"}
        assert (
            object_record(probe.result["profile"])["stock_controller_config_consumed"]
            is False
        )
    assert probe.result["status"] == "failed"
    assert "private" not in json.dumps(probe.result)
    assert files.retroarch.read_bytes() == original_config
    assert child.poll() is None


class XboxShortcutDeclaration:
    """Declare the expected Xbox shortcut without consulting observed settings."""

    def getHotkeysContext(self) -> dict[str, object]:  # noqa: N802  # Stock API.
        """Require the standalone Alt+F4 exit action."""
        return {"name": "xemu", "keys": {"exit": ["KEY_LEFTALT", "KEY_F4"]}}


class XboxGeneratorDeclaration:
    """Expose external generator metadata, not an emulator implementation."""

    def XemuGenerator(self) -> XboxShortcutDeclaration:  # noqa: N802  # Stock API.
        """Construct the independent expected exit declaration."""
        return XboxShortcutDeclaration()


@dataclass(frozen=True)
class XboxConsumptionFiles:
    """Own a generated TOML, selected disc and mmap input beside shared files."""

    inputs: ConsumptionFiles
    config: Path
    disc: Path
    library: Path


def write_xbox_settings(path: Path, disc: Path, fault: str) -> None:
    """Declare ordinary stock routes, with one independently chosen fault."""
    routes = {
        "flashrom_path": "/userdata/bios/Complex_4627.bin",
        "bootrom_path": "/userdata/bios/mcpx_1.0.bin",
        "hdd_path": "/userdata/saves/xbox/xbox_hdd.qcow2",
        "eeprom_path": "/userdata/saves/xbox/xemu_eeprom.bin",
    }
    if fault in routes:
        routes[fault] = "/private/unapproved-state"
    port = (
        "11111111111111111111111111111111"
        if fault == "wrong-port"
        # pragma: allowlist nextline secret
        else "0123456789abcdef0123456789abcdef"
    )
    dvd: str | int = str(disc)
    if fault == "missing-disc":
        dvd = 42
    elif fault == "wrong-disc":
        dvd = str(disc.with_name("private-other.iso"))
    path.write_text(
        "[sys.files]\n"
        + "\n".join(f"{key} = {json.dumps(value)}" for key, value in routes.items())
        + f"\ndvd_path = {json.dumps(dvd)}\n[input.bindings]\n"
        + f"port1 = {json.dumps(port)}\n",
        encoding="utf-8",
    )


def xbox_mapping(fault: str) -> str:
    """Supply an effective mapping whose buttons remain independent of XML."""
    mapping = consumption_mapping("xemu", fault)
    if fault == "observed-guid":
        mapping += "\n" + mapping.replace(
            # pragma: allowlist nextline secret
            "0123456789abcdef0123456789abcdef",
            "11111111111111111111111111111111",
        )
    changed = {
        "wrong-button": ("start:b7", "start:b6"),
        "wrong-axis": ("lefty:a1", "lefty:a2"),
        "wrong-hat": ("dpup:h0.1", "dpup:h0.4"),
    }.get(fault)
    return mapping if changed is None else mapping.replace(*changed)


def xbox_consumer_child(
    files: XboxConsumptionFiles, fault: str
) -> subprocess.Popen[bytes]:
    """Start an owned child with real open files, memory mapping and environment."""
    opened = (
        [files.inputs.final]
        if fault == "pad-unopened"
        else [files.inputs.pad, files.inputs.final]
    )
    mapped = files.library
    if fault == "different-library":
        mapped = mapped.with_name("other-library")
        mapped.write_bytes(files.library.read_bytes())
    return subprocess.Popen(  # noqa: S603  # Fixed local child and owned files.
        [
            sys.executable,
            "-I",
            "-S",
            str(HELPERS / "xbox_consumer.py"),
            str(mapped),
            fault,
            *(str(path) for path in opened),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={
            **os.environ,
            "SDL_GAMECONTROLLERCONFIG": xbox_mapping(fault),
            "XDG_CONFIG_HOME": (
                "/private/wrong-config"
                if fault == "wrong-home"
                else "/userdata/system/configs"
            ),
            "LC_NUMERIC": "de_DE" if fault == "wrong-locale" else "C",
            # pragma: allowlist nextline secret
            "PRIVATE_UNRELATED_SECRET": "private process environment detail",
        },
    )


def install_xbox_metadata(
    monkeypatch: pytest.MonkeyPatch, files: XboxConsumptionFiles, fault: str
) -> None:
    """Model external node kinds and generator metadata, never a native SDL run."""
    install_consumption_observers(monkeypatch, files.inputs, fault)
    view = local_input_view(
        {
            "/run/gow-full-x86-input-transport.json": files.inputs.status,
            "/var/run/hotkeygen.context": files.inputs.hotkeys,
            "/userdata/roms": files.disc.parent,
            "/usr/lib/libSDL3.so.0.4.2": files.library,
        },
        {
            str(files.inputs.pad): os.makedev(13, 101),
            str(files.inputs.final): os.makedev(13, 102),
        },
        files.inputs.status,
    )
    monkeypatch.setattr(emulator, "Path", view)
    monkeypatch.setattr(emulator, "LEGACY_CONTEXT", view("/var/run/hotkeygen.context"))
    monkeypatch.setattr(emulator, "XEMU_CONFIG", files.config)

    def generator() -> emulator.XemuGeneratorAPI:
        return XboxGeneratorDeclaration()

    monkeypatch.setattr(emulator, "_stock_xemu_generator", generator)


@pytest.fixture
def xbox_consumption_scenario(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    metadata_children: list[subprocess.Popen[bytes]],
    fault: str,
) -> Iterator[
    tuple[emulator.EmulatorProbe, XboxConsumptionFiles, subprocess.Popen[bytes]]
]:
    """Use real procfs observations with explicitly synthetic input classification."""
    inputs = write_consumption_files(tmp_path, "xemu", fault)
    files = XboxConsumptionFiles(
        inputs,
        tmp_path / "xemu.toml",
        tmp_path / "private-disc.iso",
        tmp_path / "sdl-object",
    )
    files.library.write_bytes(b"owned mmap input, not a shared library\n" * 256)
    files.disc.write_bytes(b"private selected disc bytes")
    write_xbox_settings(files.config, files.disc, fault)
    inputs.hotkeys.write_text(
        json.dumps(
            {
                "name": "wrong-emulator" if fault == "wrong-context" else "xemu",
                "keys": {
                    "exit": ["KEY_Q"]
                    if fault == "wrong-exit"
                    else ["KEY_LEFTALT", "KEY_F4"]
                },
            }
        ),
        encoding="utf-8",
    )
    child = xbox_consumer_child(files, fault)
    metadata_children.append(child)
    probe = consumption_probe(tmp_path, child, "xemu", fault)
    probe.selection = MediaSelection(
        "xbox", files.disc.name, (), "selected-disc-identity"
    )
    probe.xemu_topology = {
        # pragma: allowlist nextline secret
        "guid": "0123456789abcdef0123456789abcdef",
        "discovered_gamepads": 1,
        "matching_guid_gamepads": 1,
        "suite_device_matched": True,
    }
    try:
        assert child.stdout is not None
        assert select.select([child.stdout], [], [], 3)[0]
        assert child.stdout.readline() == b"ready\n"
        inputs.status.write_text(
            json.dumps(
                {
                    "sources": [] if fault == "no-evmapy" else [{"name": "evmapy"}],
                }
            ),
            encoding="utf-8",
        )
        inputs.status.chmod(0o600)
        install_xbox_metadata(monkeypatch, files, fault)
        yield probe, files, child
    finally:
        failures: list[str] = []
        probe.close_process_observers(failures)
        assert failures == []
        if child.stdin is not None:
            child.stdin.close()


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "pad-unopened",
        "nonexecutable-map",
        "different-library",
        "wrong-home",
        "wrong-locale",
        "no-mapping",
        "duplicate-mapping",
        "wrong-button",
        "wrong-axis",
        "wrong-hat",
        "flashrom_path",
        "bootrom_path",
        "hdd_path",
        "eeprom_path",
        "missing-disc",
        "wrong-disc",
        "wrong-port",
        "wrong-context",
        "wrong-exit",
        "no-evmapy",
    ],
)
def test_xbox_consumption_binds_real_process_to_selected_disc_and_generated_routes(
    xbox_consumption_scenario: tuple[
        emulator.EmulatorProbe, XboxConsumptionFiles, subprocess.Popen[bytes]
    ],
    fault: str,
) -> None:
    """Reject incomplete consumption without changing disc, settings or pass state."""
    probe, files, child = xbox_consumption_scenario
    before = (files.config.read_bytes(), files.disc.read_bytes())
    if fault == "none":
        assert probe.xemu_consumption()
        observed = object_record(probe.result["native_device_consumption"])
        assert observed["status"] == "passed"
        assert observed["input_source"] == "SDL3"
        assert observed["pad_device"] == [13, 101]
        assert observed["opened_devices"] == [[13, 101], [13, 102]]
        assert observed["generated_mapping"] == {
            # pragma: allowlist nextline secret
            "input.bindings.port1": "0123456789abcdef0123456789abcdef"
        }
        assert observed["environment"] == {
            # pragma: allowlist nextline secret
            "sdl_mapping_guid": "0123456789abcdef0123456789abcdef",
            "suite_mapping_consumed": True,
            "XDG_CONFIG_HOME": "/userdata/system/configs",
            "LC_NUMERIC": "C",
        }
        configured = object_record(observed["configured_files"])
        assert configured["dvd_identity"] == "selected-disc-identity"
        assert "dvd_path" not in configured
        assert (
            object_record(observed["sdl_object"])["inventory_path"] == probe.stock.sdl3
        )
        assert (
            object_record(probe.result["profile"])["stock_controller_config_consumed"]
            is True
        )
    else:
        if fault == "pad-unopened":
            assert probe.xemu_consumption() is False
        else:
            with pytest.raises(ProbeError):
                probe.xemu_consumption()
        assert probe.result["native_device_consumption"] == {"status": "untested"}
        assert (
            object_record(probe.result["profile"])["stock_controller_config_consumed"]
            is False
        )
    assert "private" not in json.dumps(probe.result)
    assert probe.result["status"] == "failed"
    assert (files.config.read_bytes(), files.disc.read_bytes()) == before
    assert child.poll() is None


@pytest.mark.parametrize("fault", ["observed-guid"])
@pytest.mark.parametrize("port_matches", [False, True])
def test_xbox_port_must_match_observed_sdl_guid_not_only_environment_mapping(
    xbox_consumption_scenario: tuple[
        emulator.EmulatorProbe, XboxConsumptionFiles, subprocess.Popen[bytes]
    ],
    monkeypatch: pytest.MonkeyPatch,
    *,
    port_matches: bool,
) -> None:
    """Consume synthetic SDL metadata and cache it without claiming library proof."""
    probe, files, _child = xbox_consumption_scenario
    actual_guid = "11111111111111111111111111111111"
    if port_matches:
        write_xbox_settings(files.config, files.disc, "wrong-port")
    observations: list[int] = []

    def observe_gamepad(
        device: int, mapping: str, name: str, *, library_path: str
    ) -> dict[str, object]:
        assert library_path == probe.stock.sdl3
        assert device == os.makedev(13, 101)
        assert "start:b7" in mapping
        assert name == "Suite fixture"
        observations.append(device)
        return {
            "guid": actual_guid,
            "discovered_gamepads": 2,
            "matching_guid_gamepads": 1,
            "suite_device_matched": True,
        }

    monkeypatch.setattr(emulator, "sdl3_gamepad", observe_gamepad)
    probe.xemu_topology = None
    if port_matches:
        assert probe.xemu_consumption()
        assert probe.xemu_consumption()
        evidence = object_record(probe.result["native_device_consumption"])
        assert evidence["generated_mapping"] == {"input.bindings.port1": actual_guid}
        assert object_record(evidence["consumer_topology"])["discovered_gamepads"] == 2
    else:
        with pytest.raises(ProbeError):
            probe.xemu_consumption()
        assert probe.result["native_device_consumption"] == {"status": "untested"}
        assert (
            object_record(probe.result["profile"])["stock_controller_config_consumed"]
            is False
        )
    assert observations == [os.makedev(13, 101)]
    assert "private" not in json.dumps(probe.result)


def owned_xbox_disc_probe(root: Path, entry: str) -> emulator.EmulatorProbe:
    """Configure a selected owned file without allocating native resources."""
    probe = emulator.EmulatorProbe(root, case="xbox-xemu")
    probe.selection = MediaSelection("xbox", entry, (), "selected-disc-identity")
    return probe


@pytest.mark.parametrize(
    "settings",
    ["bounded", "oversized", "symlink", "directory", "malformed", "invalid-utf8"],
)
def test_xbox_disc_requires_bounded_nofollow_generated_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, settings: str
) -> None:
    """Consume the selected ISO without rewriting or following generated TOML."""
    disc, config = tmp_path / "private-disc.iso", tmp_path / "xemu.toml"
    target = tmp_path / "private-config"
    disc.write_bytes(b"private immutable ISO fixture")
    write_xbox_settings(config, disc, "none")
    original = config.read_bytes()
    if settings in ("bounded", "oversized"):
        size = 65536 if settings == "bounded" else 65537
        config.write_bytes(original + b"#" + b"x" * (size - len(original) - 1))
    elif settings == "symlink":
        config.rename(target)
        config.symlink_to(target)
    elif settings == "directory":
        config.unlink()
        config.mkdir()
    elif settings == "malformed":
        config.write_text("private invalid TOML [[[", encoding="utf-8")
    else:
        config.write_bytes(b"\xffprivate invalid encoding")
    monkeypatch.setattr(emulator, "XEMU_CONFIG", config)
    monkeypatch.setattr(
        emulator,
        "Path",
        local_input_view({"/userdata/roms": tmp_path}, {}, tmp_path / "unused-status"),
    )
    probe = owned_xbox_disc_probe(tmp_path, disc.name)
    if settings == "bounded":
        assert probe.xemu_disc() == disc
        assert config.stat().st_size == 65536
    elif settings == "symlink":
        with pytest.raises(OSError, match=r"\[Errno 40\]") as refused:
            probe.xemu_disc()
        assert refused.value.errno == errno.ELOOP
        assert target.read_bytes() == original
        assert config.is_symlink()
    elif settings == "directory":
        with pytest.raises(IsADirectoryError):
            probe.xemu_disc()
    elif settings == "malformed":
        with pytest.raises(tomllib.TOMLDecodeError):
            probe.xemu_disc()
    elif settings == "invalid-utf8":
        with pytest.raises(UnicodeDecodeError):
            probe.xemu_disc()
    else:
        with pytest.raises(ProbeError):
            probe.xemu_disc()
    assert disc.read_bytes() == b"private immutable ISO fixture"
    assert "private" not in json.dumps(probe.result)
    assert probe.result["native_device_consumption"] == {"status": "untested"}


@dataclass(frozen=True)
class XboxSquashfsFiles:
    """Own archive, extracted stand-in and observations, with no actual mounts."""

    archive: Path
    disc: Path
    mount: Path
    backing: Path
    mountinfo: Path
    config: Path


def write_xbox_squashfs_files(root: Path, fault: str) -> XboxSquashfsFiles:
    """Materialize a synthetic mount boundary over real independently owned files."""
    roms = root / "roms"
    roms.mkdir()
    mount = root / "mounted images" / "private-archive"
    mount.mkdir(parents=True)
    archive = roms / (
        "private-archive.zip" if fault == "unsupported" else "private-archive.squashfs"
    )
    archive.write_bytes(b"private selected archive")
    disc = mount / "private-disc.iso"
    disc.write_bytes(b"private disc in modeled mount")
    if fault == "escape":
        outside = root / "private-outside.iso"
        disc.rename(outside)
        disc.symlink_to(outside)
    elif fault == "not-regular":
        disc.unlink()
        disc.mkdir()
    alias = root / "private-backing-alias"
    if fault == "different-backing":
        alias.write_bytes(archive.read_bytes())
    else:
        alias.hardlink_to(archive)
    backing = root / "sys" / "loop7" / "loop" / "backing_file"
    backing.parent.mkdir(parents=True)
    backing.write_text(str(alias).lstrip("/") + "\n", encoding="utf-8")
    escaped_mount = str(mount).replace(" ", r"\040")
    device = "/dev/sda" if fault == "non-loop" else "/dev/loop7"
    filesystem = "ext4" if fault == "wrong-filesystem" else "squashfs"
    row = f"30 20 7:7 / {escaped_mount} ro - {filesystem} {device} ro\n"
    mountinfo = root / "mountinfo"
    mountinfo.write_text(
        row * (2 if fault == "ambiguous-mount" else 1), encoding="utf-8"
    )
    config = root / "xemu.toml"
    write_xbox_settings(config, disc, "none")
    return XboxSquashfsFiles(archive, disc, mount, backing, mountinfo, config)


def install_xbox_mount_observations(
    monkeypatch: pytest.MonkeyPatch, files: XboxSquashfsFiles, fault: str
) -> None:
    """Supply synthetic mountinfo/statvfs, not privileged or stock mount acceptance."""
    monkeypatch.setattr(emulator, "XEMU_CONFIG", files.config)
    monkeypatch.setattr(
        emulator,
        "Path",
        local_input_view(
            {
                "/userdata/roms": files.archive.parent,
                "/var/run/squashfs": files.mount.parent,
                "/proc/self/mountinfo": files.mountinfo,
                "/sys/class/block": files.backing.parents[2],
            },
            {},
            files.archive.parent / "unused-status",
        ),
    )
    original = os.statvfs

    def observed_statvfs(path: str | os.PathLike[str]) -> os.statvfs_result:
        if os.fspath(path) == str(files.disc):
            flags = 0 if fault == "writable" else os.ST_RDONLY
            return os.statvfs_result((4096, 4096, 1, 1, 1, 1, 1, 1, flags, 255))
        return original(path)

    monkeypatch.setattr(os, "statvfs", observed_statvfs)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "writable",
        "escape",
        "different-backing",
        "non-loop",
        "wrong-filesystem",
        "ambiguous-mount",
        "unsupported",
        "not-regular",
    ],
)
def test_xbox_squashfs_disc_requires_unique_readonly_selected_archive_backing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Bind the disc to the selected inode, rejecting writable or unrelated views."""
    files = write_xbox_squashfs_files(tmp_path, fault)
    before = (files.archive.read_bytes(), files.config.read_bytes())
    install_xbox_mount_observations(monkeypatch, files, fault)
    probe = owned_xbox_disc_probe(tmp_path, files.archive.name)
    if fault == "none":
        assert probe.xemu_disc() == files.disc
        assert files.disc.read_bytes() == b"private disc in modeled mount"
    else:
        with pytest.raises(ProbeError):
            probe.xemu_disc()
    assert (files.archive.read_bytes(), files.config.read_bytes()) == before
    assert "private" not in json.dumps(probe.result)
    assert probe.result["native_device_consumption"] == {"status": "untested"}


@pytest.mark.parametrize("persisted", [None, {"name": "stale", "keys": {"exit": 88}}])
def test_selected44_exit_context_uses_actual_live_state_not_optional_persistence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, persisted: object
) -> None:
    """A missing or stale persistence file cannot replace live stock bus state."""
    live: dict[str, object] = {"name": "retroarch", "keys": {"exit": [42, 1]}}
    response: dict[str, object] = {"context": live, "persisted_context": persisted}
    monkeypatch.setattr(emulator, "native_request", lambda _request: response)
    probe = emulator.EmulatorProbe(
        tmp_path, image_selection=ImageSelection("44", "v3", "stock-labwc")
    )
    assert probe.stock_context() == live
    observation = object_record(probe.result["stock_context_observation"])
    assert observation["live"] == live
    assert observation["persisted"] == persisted
    response["context"] = None
    with pytest.raises(ProbeError, match="Native observation object malformed"):
        probe.stock_context()


@pytest.mark.parametrize("private_read_alias", [False, True])
def test_mrboom_receipt_matches_exact_launch_path_not_private_media_view(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    private_read_alias: bool,
) -> None:
    """Real child identities do not excuse a different callback argument spelling."""
    probe = emulator.EmulatorProbe(
        tmp_path,
        case="mrboom-mrboom",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    probe.selection = MediaSelection("mrboom", "mrboom/MrBoom.libretro", (), "owned")
    probe.result["display_protocol"] = "wayland"
    monkeypatch.setattr(probe, "permission", lambda: None)
    monkeypatch.setattr(probe, "native_windows", lambda **_kwargs: [])
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        probe.launcher = child
        probe.launcher_start = process_stat(child.pid)[1]
        exited = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(.1)"])
        start = process_stat(exited.pid)[1]
        assert exited.wait(timeout=2) == 0
        probe.emulator_identity = ProcessIdentity(exited.pid, start)
        receipt: dict[str, object] = {
            "event": "gameStop",
            "emulator": {"pid": exited.pid, "start": start},
            "launcher": {"pid": child.pid, "start": probe.launcher_start},
            "arguments": [
                "gameStop",
                "mrboom",
                "libretro",
                "mrboom",
                str(
                    (probe.roms_view if private_read_alias else Path("/userdata/roms"))
                    / probe.selection.entry
                ),
            ],
        }
        response: dict[str, object] = {
            "default_context_reset": True,
            "receipt": receipt,
        }
        monkeypatch.setattr(emulator, "native_request", lambda _request: response)
        if private_read_alias:
            with pytest.raises(
                ProbeError, match="does not belong to this exact launch"
            ):
                probe.completion()
        else:
            completed = probe.completion()
            assert completed.window_absent
            assert completed.default_context_reset
            assert completed.hook_receipt == receipt
    finally:
        child.terminate()
        child.wait(timeout=2)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "xcb",
        "missing-plugin",
        "conflicting-plugin",
        "no-window",
        "two-windows",
        "foreign-window",
    ],
)
def test_duckstation_wayland_readiness_requires_platform_mapping_and_one_surface(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    metadata_children: list[subprocess.Popen[bytes]],
    fault: str,
) -> None:
    """Model external Qt maps/toplevels, not native rendering or PID-window joins."""
    probe = emulator.EmulatorProbe(
        tmp_path,
        case="psx-duckstation",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    child = subprocess.Popen(  # noqa: S603 - owned descriptor-only fixture, no guest or GPU.
        [sys.executable, "-I", "-S", str(HELPERS / "descriptor_consumer.py")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env={**os.environ, "QT_QPA_PLATFORM": "xcb" if fault == "xcb" else "wayland"},
    )
    metadata_children.append(child)
    assert child.stdout is not None
    assert select.select([child.stdout], [], [], 3)[0]
    assert child.stdout.readline() == b"ready\n"
    maps = tmp_path / "observed-maps"
    paths = (
        []
        if fault == "missing-plugin"
        else ["/usr/lib/qt6/plugins/platforms/libqwayland.so"]
    )
    if fault == "conflicting-plugin":
        paths.append("/usr/lib/qt6/plugins/platforms/libqxcb.so")
    maps.write_text("".join("0-1 r--p 0 00:00 0 " + path + "\n" for path in paths))
    view = local_input_view({f"/proc/{child.pid}/maps": maps}, {}, maps)
    monkeypatch.setattr(emulator, "Path", view)
    windows = {
        "no-window": "",
        "two-windows": "duckstation-qt: owned one\nduckstation-qt: owned two\n",
        "foreign-window": "foreign: unrelated\n",
    }.get(fault, "duckstation-qt: owned fixture\n")
    queries: list[list[str]] = []

    def toplevel_query(
        command: list[str], **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Supply only the external stock toplevel command's protocol reply."""
        queries.append(command)
        return subprocess.CompletedProcess(command, 0, windows, "")

    monkeypatch.setattr(subprocess, "run", toplevel_query)
    pinned = ProcessIdentity(child.pid, process_stat(child.pid)[1])
    if fault in ("xcb", "conflicting-plugin", "foreign-window"):
        with pytest.raises(ProbeError):
            probe.duckstation_display(pinned)
    else:
        expected = child.pid if fault == "none" else None
        assert probe.duckstation_display(pinned) == expected
    assert queries == (
        []
        if fault in ("xcb", "missing-plugin", "conflicting-plugin")
        else [
            [
                "/usr/bin/wlrctl",
                "toplevel",
                "list",
                "app_id:duckstation-qt",
                "state:active",
            ]
        ]
    )
    if fault == "none":
        assert probe.result["display_protocol"] == "wayland"
        assert probe.result["backend_display"] == {
            "protocol": "wayland",
            "qt_platform": "wayland",
            "qt_platform_plugin": "/usr/lib/qt6/plugins/platforms/libqwayland.so",
            "active_toplevel_count": 1,
            "pid_window_join": "not provided by foreign-toplevel protocol",
        }


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "ambiguous",
        "inactive",
        "wrong-app",
        "wrong-title",
        "wrong-version",
        "not-fullscreen",
        "changed-actor",
    ],
)
def test_xemu_native_readiness_requires_exact_unique_active_fullscreen_surface(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Foreign toplevels corroborate a live actor, never fabricate a PID join."""
    probe = emulator.EmulatorProbe(
        directory=tmp_path,
        case="xbox-xemu",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    pinned = ProcessIdentity(os.getpid(), process_stat(os.getpid())[1])
    probe.emulator_identity = pinned
    probe.result["backend_identity"] = {"reported_version": {"version": "0.8.136"}}
    compositor = OwnedProcess(os.getpid())
    probe.native_compositor = compositor
    desktop = object.__new__(Desktop)
    desktop.native_compositor = compositor
    probe.desktop = desktop
    surface = "app.xemu.xemu: xemu | v0.8.136\n"
    if fault == "wrong-app":
        surface = "other: xemu | v0.8.136\n"
    elif fault == "wrong-title":
        surface = "app.xemu.xemu: Error\n"
    elif fault == "wrong-version":
        surface = "app.xemu.xemu: xemu | v0.8.134\n"
    elif fault == "ambiguous":
        surface *= 2

    def toplevel_query(
        args: Sequence[str], **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        output = surface
        if (fault == "inactive" and "state:active" in args) or (
            fault == "not-fullscreen" and "state:fullscreen" in args
        ):
            output = ""
        if fault == "changed-actor":
            probe.emulator_identity = ProcessIdentity(pinned.pid, pinned.start + 1)
        return subprocess.CompletedProcess(args, 0, output, "")

    monkeypatch.setattr(subprocess, "run", toplevel_query)
    try:
        if fault in ("wrong-app", "changed-actor"):
            with pytest.raises(ProbeError):
                probe.xemu_display(pinned)
        else:
            assert probe.xemu_display(pinned) == (
                pinned.pid if fault == "none" else None
            )
        if fault == "none":
            display = object_record(probe.result["backend_display"])
            assert (
                display["pid_window_join"]
                == "not provided by foreign-toplevel protocol"
            )
            assert (
                display["modal_transient_ancestry"]
                == "not provided by foreign-toplevel protocol"
            )
            assert display["actor"] == {"pid": pinned.pid, "start": pinned.start}
            assert "non_dialog" not in display
    finally:
        compositor.close()


@pytest.mark.parametrize("remaining", ["absent", "surviving", "foreign-app"])
def test_native_xemu_completion_checks_all_surfaces_not_only_active(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, remaining: str
) -> None:
    """An inactive surviving game window cannot earn disappearance evidence."""
    probe = emulator.EmulatorProbe(
        directory=tmp_path,
        case="xbox-xemu",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    probe.emulator_identity = ProcessIdentity(os.getpid(), process_stat(os.getpid())[1])
    probe.result["display_protocol"] = "wayland"
    monkeypatch.setattr(emulator, "input_permitted", lambda *_args: None)
    monkeypatch.setattr(
        emulator,
        "native_request",
        lambda _request: {"default_context_reset": False, "receipt": None},
    )

    def query(
        args: Sequence[str], **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        assert "app_id:app.xemu.xemu" in args
        assert "state:active" not in args
        output = {
            "absent": "",
            "surviving": "app.xemu.xemu: xemu | v0.8.136\n",
            "foreign-app": "other: xemu | v0.8.136\n",
        }[remaining]
        return subprocess.CompletedProcess(args, 0, output, "")

    monkeypatch.setattr(subprocess, "run", query)
    if remaining == "foreign-app":
        with pytest.raises(ProbeError):
            probe.completion()
    else:
        completed = probe.completion()
        assert completed.window_absent is (remaining == "absent")
        assert completed.default_context_reset is False
        assert completed.hook_receipt is None


@pytest.mark.parametrize(
    ("fault", "frames", "gap"),
    [
        ("none", None, 0.1),
        ("none", 0, 1 / 60),
        ("none", 11, 0.2),
        ("duplicate", None, 0.1),
        ("missing-release", None, 0.1),
        ("held", None, 0.1),
        ("revoked", None, 0.1),
        ("too-long", 120, 0.0),
        ("exit", 120, 0.0),
    ],
)
def test_legacy_mrboom_menu_observes_ordinary_pad_final_events(  # noqa: C901, PLR0915 - keep source, permission and final-key assertions at the same input seam.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    frames: int | None,
    gap: float,
) -> None:
    """Prove source frames, the selected delay and independent final-key checks."""
    reader, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    packet = struct.Struct("llHHi")
    emitted: list[tuple[int, int, int]] = []
    syncs: list[tuple[float, int]] = []
    now = 0.0

    def sleep(seconds: float) -> None:
        nonlocal now
        now += seconds

    monkeypatch.setattr(
        emulator, "time", SimpleNamespace(monotonic=lambda: now, sleep=sleep)
    )
    guide = 316
    menu = 315 if fault == "exit" else 304

    class Pad:
        """Translate only the independently specified ordinary Guide/menu pair."""

        fd = writer

        def write(self, event_type: int, code: int, value: int) -> None:
            emitted.append((event_type, code, value))
            if code != menu or (not value and fault == "revoked"):
                return
            if not value and fault == "missing-release":
                return
            for key in (42, 59):
                os.write(writer, packet.pack(0, 0, 1, key, value))
            if value and fault == "duplicate":
                os.write(writer, packet.pack(0, 0, 1, 59, value))

        def syn(self) -> None:
            """The independent stream is complete at each synthetic frame."""
            syncs.append((now, len(emitted)))

        def close(self) -> None:
            """The test owns both descriptors outside this borrowed pad."""

    probe = emulator.EmulatorProbe(tmp_path, case="mrboom-mrboom", mrboom_display="x11")
    monkeypatch.setattr(type(probe.case), "executable", sys.executable)
    pid = os.getpid()
    probe.emulator_identity = ProcessIdentity(pid, process_stat(pid)[1])
    probe.emulator_fd = os.pidfd_open(pid)
    main = tmp_path / "retroarch.cfg"
    main.write_text('video_refresh_rate = "120"\n')
    command = [sys.executable, "--config", str(main)]
    if frames is not None:
        append = tmp_path / "append.cfg"
        append.write_text(f'input_hotkey_block_delay = "{frames}"\n')
        command.extend(["--appendconfig", str(append)])
    monkeypatch.setattr(emulator, "command_line", lambda _pid: command)
    probe.final_event_fd = reader
    probe.final_identity = (os.getpid(), 7, "input7", "/owned/event7", 123)
    module = ModuleType("evdev")
    codes = ModuleType("ecodes")
    codes.__dict__.update(EV_KEY=1, KEY_LEFTSHIFT=42, KEY_F1=59)
    module.__dict__["ecodes"] = codes
    probe.integrity.evdev = module
    monkeypatch.setattr(probe, "evdev", module, raising=False)
    action = "exit" if fault == "exit" else "menu"
    context = {"name": "retroarch", "keys": {action: ["KEY_LEFTSHIFT", "KEY_F1"]}}

    def permission() -> None:
        if fault == "revoked" and syncs:
            msg = "permission revoked after Guide-only SYN"
            raise InterruptedError(msg)

    monkeypatch.setattr(probe, "permission", permission)
    monkeypatch.setattr(probe, "stock_context", lambda: context)
    monkeypatch.setattr(StockContract, "hotkey_context", lambda *_args: context)
    monkeypatch.setattr(probe, "pin_final", lambda _ready: 123)
    monkeypatch.setattr(probe, "legacy_final_reader", lambda: reader)
    monkeypatch.setattr(probe, "input_status", lambda: {"final": {"source_pid": 7}})
    probe.pad = Pad()
    probe.definition = {
        "name": "owned test pad",
        "guide_code": guide,
        "start_code": 315,
        "buttons": [304, guide, 315],
        "axes": [],
        "hat": [],
        "expected_sdl_counts": [0, 0, 3],
        "bus": 3,
        "vendor": 1,
        "product": 2,
        "version": 1,
    }
    monkeypatch.setattr(
        emulator,
        "read_ioctl_bits",
        lambda **_kwargs: [59] if fault == "held" and emitted else [],
    )
    try:
        if fault in ("none", "exit"):
            if action == "menu":
                assert probe.menu() is True
                receipts = probe.result["menu_chords"]
                assert isinstance(receipts, list)
                receipt = object_record(receipts[0])
            else:
                receipt = probe.stock_chord(action)
            assert receipt["events"] == [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]]
            assert receipt["shortcut_api_used"] is False
            assert emitted[:2] == [(1, guide, 1), (1, menu, 1)]
            assert receipt["neutral"] is True
            if action == "menu":
                assert syncs[0] == (0.0, 1)
                assert syncs[1][0] == pytest.approx(gap)
                assert syncs[1][1] == 2
            else:
                assert syncs[0] == (0.0, 2)
        elif fault == "too-long":
            with pytest.raises(ProbeError, match="hotkey delay exceeds"):
                probe.menu()
            assert emitted == []
            return
        elif fault == "revoked":
            with pytest.raises(InterruptedError, match="revoked after Guide"):
                probe.menu()
            assert syncs[0] == (0.0, 1)
            assert (1, menu, 1) not in emitted
        else:
            with pytest.raises(ProbeError):
                probe.menu()
        assert (1, guide, 0) in emitted
        assert (1, menu, 0) in emitted
    finally:
        os.close(probe.emulator_fd)
        os.close(reader)
        os.close(writer)


@pytest.fixture
def legacy_completion_processes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[
    tuple[emulator.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]]
]:
    """Pin real original process lifetimes, borrowing only the X11 boundary."""
    probe = emulator.EmulatorProbe(tmp_path, case="mrboom-mrboom", mrboom_display="x11")
    program = str(HELPERS / "legacy_completion_process.py")
    game = subprocess.Popen(  # noqa: S603 - Maintained inert original lifetime fixture.
        [sys.executable, "-I", program, "game"]
    )
    launcher = subprocess.Popen(  # noqa: S603 - Maintained fixture and owned return path.
        [
            sys.executable,
            "-I",
            program,
            "launcher",
            str(tmp_path / "launcher-return"),
        ]
    )
    try:
        probe.launcher = launcher
        probe.launcher_start = process_stat(launcher.pid)[1]
        probe.emulator_identity = ProcessIdentity(game.pid, process_stat(game.pid)[1])
        probe.emulator_fd = os.pidfd_open(game.pid)
        probe.desktop = object.__new__(Desktop)
        probe.original_x11_window = 77
        probe.result["display_protocol"] = "x11"
        probe.legacy_default_context = {
            "name": "emulationstation",
            "keys": {"menu": 57, "exit": 1, "files": 59},
        }
        probe.legacy_context_reader = lambda: probe.legacy_default_context
        monkeypatch.setattr(emulator, "LEGACY_CONTEXT", tmp_path / "context")
        monkeypatch.setattr(probe, "permission", lambda: None)
        monkeypatch.setattr(probe, "require_original_emulator", lambda: None)
        monkeypatch.setattr(probe.desktop, "cardinal", lambda *_args: None)

        def no_native_request(_request: dict[str, object]) -> dict[str, object]:
            message = "43 cannot use a44 dispatched hook or native stock-state receipt"
            raise AssertionError(message)

        monkeypatch.setattr(emulator, "native_request", no_native_request)
        yield probe, game, launcher
    finally:
        for child in (game, launcher):
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=2)
        if probe.emulator_fd is not None:
            os.close(probe.emulator_fd)


@pytest.mark.parametrize("pending", ["window", "emulator", "launcher", "none"])
def test_legacy_completion_checks_live_default_only_after_original_return(
    legacy_completion_processes: tuple[
        emulator.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]
    ],
    monkeypatch: pytest.MonkeyPatch,
    pending: str,
) -> None:
    """A post-return check cannot wake or complete either original process."""
    probe, game, launcher = legacy_completion_processes
    checks: list[bool] = []
    if pending != "emulator":
        game.terminate()
        game.wait(timeout=2)
    if pending != "launcher":
        (probe.directory / "launcher-return").touch()
        assert launcher.wait(timeout=2) == 0
    if pending == "window":
        assert probe.desktop is not None
        monkeypatch.setattr(probe.desktop, "cardinal", lambda *_args: game.pid)

    def check() -> dict[str, object]:
        assert game.poll() is not None
        assert probe.active_launcher().poll() == 0
        checks.append(True)
        return {"status": "passed", "kind": "live default-context check"}

    monkeypatch.setattr(probe, "legacy_live_default_check", check)
    result = probe.completion()
    assert result.window_absent is (pending != "window")
    assert result.default_context_reset is (pending == "none")
    assert result.hook_receipt is None
    assert checks == ([True] if pending == "none" else [])


@dataclass
class LegacyResetFixture:
    """Keep independent expected reset data beside the owned public probe."""

    probe: emulator.EmulatorProbe
    marker: Path
    helper: Path
    expected: list[list[int]]
    original: tuple[int, int, str, str, int]


def _ready_reset_sender(
    child: subprocess.Popen[bytes], descriptor: int, fault: str
) -> subprocess.Popen[bytes]:
    """Wait for actual fixture exec publication and own failure cleanup."""
    if fault == "fast-exit":
        return child
    try:
        assert select.select([descriptor], [], [], 2)[0]
        assert os.read(descriptor, 1) == b"R"
    except BaseException:
        child.kill()
        child.wait(timeout=2)
        raise
    return child


@pytest.mark.parametrize("groups", [[], [0], [2], [0, 2]])
def test_legacy_daemon_reader_joins_only_its_unique_uevent_socket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, groups: list[int]
) -> None:
    """A real owned netlink inode, not other namespace sockets, supplies groups."""
    helper = tmp_path / "private-helper-node"
    helper.write_bytes(b"private bytes must never be read")
    descriptor = os.open(helper, os.O_RDONLY)
    pidfd = os.pidfd_open(os.getpid())
    sockets: list[socket.socket] = []
    try:
        for group in groups:
            owned = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 15)
            sockets.append(owned)
            owned.bind((0, group))
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as unrelated:
            table = metadata_fixture.owned_netlink_table(tmp_path, sockets)

            def bounded_table(value: str) -> Path:
                return (
                    table
                    if value == f"/proc/{os.getpid()}/net/netlink"
                    else Path(value)
                )

            monkeypatch.setattr(legacy_hotkey_metadata, "Path", bounded_table)
            observed = emulator.observe_legacy_daemon_reader(
                os.getpid(), process_stat(os.getpid())[1], pidfd, helper
            )
            assert observed["status"] == "complete"
            assert observed["readable_helper_descriptor"] is True
            netlink = object_record(observed["netlink"])
            if len(groups) == 1:
                assert netlink["status"] == "observed"
                assert netlink["protocol"] == 15
                assert netlink["groups"] == groups[0]
                assert netlink["socket_inode"] == os.fstat(sockets[0].fileno()).st_ino
            else:
                assert netlink["status"] == "unknown"
                assert "groups" not in netlink
            assert str(os.fstat(unrelated.fileno()).st_ino) not in json.dumps(netlink)
            assert "private bytes" not in json.dumps(observed)
            assert os.lseek(descriptor, 0, os.SEEK_CUR) == 0
    finally:
        for owned in sockets:
            owned.close()
        for value in (descriptor, pidfd):
            os.close(value)


@pytest.mark.parametrize(
    "mode", ["reader", "writer", "path-only", "unrelated", "stale", "overflow"]
)
def test_legacy_daemon_reader_observes_only_pinned_descriptor_metadata(
    tmp_path: Path, mode: str
) -> None:
    """Real descriptor identity/access, not sender success, supplies this snapshot."""
    helper = tmp_path / "private-helper-node"
    helper.write_bytes(b"private input bytes must never be read")
    other = tmp_path / "unrelated-node"
    other.write_bytes(b"unrelated private bytes")
    flags = os.O_WRONLY if mode == "writer" else os.O_RDONLY
    if mode == "path-only":
        flags = os.O_PATH
    descriptor = os.open(other if mode == "unrelated" else helper, flags)
    extra = [os.dup(descriptor) for _ in range(257)] if mode == "overflow" else []
    pidfd = os.pidfd_open(os.getpid())
    try:
        start = process_stat(os.getpid())[1] + (mode == "stale")
        observed = emulator.observe_legacy_daemon_reader(
            os.getpid(), start, pidfd, helper
        )
        if mode in ("stale", "overflow"):
            assert observed["status"] == "partial"
            assert observed["readable_helper_descriptor"] is None
        else:
            assert observed["status"] == "complete"
            assert observed["readable_helper_descriptor"] is (mode == "reader")
            assert (
                observed["matching_access_modes"]
                == {
                    "reader": ["read-only"],
                    "writer": ["write-only"],
                    "path-only": ["path-only"],
                    "unrelated": [],
                }[mode]
            )
        serialized = json.dumps(observed)
        assert "private input bytes" not in serialized
        assert "unrelated private bytes" not in serialized
        assert str(helper) not in serialized
        assert str(other) not in serialized
        assert "/proc/" not in serialized
        if mode != "path-only":
            assert os.lseek(descriptor, 0, os.SEEK_CUR) == 0
    finally:
        for value in [descriptor, pidfd, *extra]:
            os.close(value)


def test_legacy_daemon_reader_rejects_descriptor_reuse_during_fdinfo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real reused descriptor cannot turn another file's flags into reader proof."""
    helper = tmp_path / "helper"
    helper.write_bytes(b"private helper")
    unrelated = tmp_path / "unrelated"
    unrelated.write_bytes(b"private unrelated")
    descriptor = os.open(helper, os.O_RDONLY)
    other = os.open(unrelated, os.O_RDONLY)
    pidfd = os.pidfd_open(os.getpid())
    changed = False

    def reuse_on_fdinfo(path: str) -> Path:
        nonlocal changed
        if str(path) == f"/proc/{os.getpid()}/fdinfo/{descriptor}":
            os.dup2(other, descriptor)
            changed = True
        return Path(path)

    monkeypatch.setattr(emulator, "Path", reuse_on_fdinfo)
    try:
        observed = emulator.observe_legacy_daemon_reader(
            os.getpid(), process_stat(os.getpid())[1], pidfd, helper
        )
        assert changed
        assert os.fstat(descriptor).st_ino == unrelated.stat().st_ino
        assert observed["status"] == "partial"
        assert observed["readable_helper_descriptor"] is None
        assert "matching_access_modes" not in observed
    finally:
        for value in [descriptor, other, pidfd]:
            os.close(value)


@pytest.fixture
def legacy_reset_fixture(
    legacy_completion_processes: tuple[
        emulator.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]
    ],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> Iterator[LegacyResetFixture]:
    """Own the real helper pipe and model only external final/context queries."""
    probe, game, launcher = legacy_completion_processes
    game.terminate()
    game.wait(timeout=2)
    (probe.directory / "launcher-return").touch()
    assert launcher.wait(timeout=2) == 0
    reader, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    ready_reader, ready_writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    marker = tmp_path / "helper-pid"
    helper = tmp_path / "stock-hotkeygen"
    expected = [[1, 57, 1], [1, 57, 0]]
    events = {
        "stale-daemon": [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]],
        "duplicate": [expected[0], expected[0], expected[1]],
        "missing-release": expected[:1],
    }.get(fault, expected)
    helper.write_bytes((HELPERS / "stock_hotkey_sender.py").read_bytes())
    helper.with_suffix(".json").write_text(
        json.dumps(
            {
                "marker": str(marker),
                "event_pipe": f"/proc/{os.getpid()}/fd/{writer}",
                "ready_pipe": f"/proc/{os.getpid()}/fd/{ready_writer}",
                "events": events,
                "fast_exit": fault == "fast-exit",
                "returncode": 3 if fault == "helper-error" else 0,
            }
        ),
        encoding="utf-8",
    )
    helper.chmod(0o700)
    original = (7, 8, "input9", "/owned/event9", 123)
    probe.final_identity = original
    monkeypatch.setattr(emulator, "HOTKEYGEN", helper)
    monkeypatch.setattr(probe, "legacy_final_reader", lambda: reader)

    def sources() -> list[dict[str, object]]:
        if not marker.exists():
            return []
        return [
            {
                "source_pid": int(marker.read_text(encoding="utf-8")),
                "name": (
                    "foreign" if fault == "wrong-helper-source" else "virtual keyboard"
                ),
                "role": "shortcut",
                "sysname": "input10",
                "node": "/owned/event10",
            }
        ]

    def pin(_ready: object) -> int:
        if fault == "changed-final":
            probe.final_identity = (7, 8, "input11", "/owned/event11", 125)
        return 123

    def context() -> object:
        if fault == "changed-mapping" and marker.exists():
            return {
                "name": "emulationstation",
                "keys": {"menu": 57, "exit": 1, "files": 60},
            }
        return probe.legacy_default_context

    monkeypatch.setattr(probe, "shortcut_sources", sources)
    start_process = subprocess.Popen

    def ready_sender(
        argv: Sequence[str], *, stdout: int, stderr: int
    ) -> subprocess.Popen[bytes]:
        """Join the fixture's readiness channel, never a production delay."""
        return _ready_reset_sender(
            start_process(argv, stdout=stdout, stderr=stderr), ready_reader, fault
        )

    monkeypatch.setattr(subprocess, "Popen", ready_sender)
    monkeypatch.setattr(probe, "pin_final", pin)
    monkeypatch.setattr(probe, "input_status", dict)
    monkeypatch.setattr(
        emulator,
        "read_ioctl_bits",
        lambda **_kwargs: [57] if fault == "held" and marker.exists() else [],
    )
    probe.legacy_context_reader = context
    try:
        yield LegacyResetFixture(probe, marker, helper, expected, original)
    finally:
        for descriptor in (reader, writer, ready_reader, ready_writer):
            os.close(descriptor)


def assert_unknown_daemon_reader_samples(partial: dict[str, object]) -> None:
    """Modeled native pins must never manufacture a daemon subscription fact."""
    samples = partial["daemon_reader_samples"]
    assert isinstance(samples, list)
    assert 1 <= len(samples) <= 3
    assert all(
        object_record(value)["readable_helper_descriptor"] is None for value in samples
    )


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "stale-daemon",
        "duplicate",
        "missing-release",
        "held",
        "changed-mapping",
        "wrong-helper-source",
        "helper-error",
        "changed-final",
        "fast-exit",
    ],
)
def test_legacy_live_default_check_observes_helper_and_exact_final_release(
    legacy_reset_fixture: LegacyResetFixture, fault: str
) -> None:
    """A real helper process/event pipe distinguishes live reset from file reset."""
    probe = legacy_reset_fixture.probe
    if fault != "none":
        errors = (
            (ProbeError, ProcessLookupError, FileNotFoundError)
            if fault == "fast-exit"
            else (ProbeError,)
        )
        with pytest.raises(errors):
            probe.legacy_live_default_check()
        helper = object_record(probe.result["legacy_reset_helper"])
        assert helper["status"] == "failed"
        if fault == "missing-release":
            partial = object_record(probe.result["legacy_live_default_observation"])
            assert partial["status"] == "incomplete"
            assert partial["events"] == legacy_reset_fixture.expected[:1]
            assert partial["expected_events"] == legacy_reset_fixture.expected
            assert_unknown_daemon_reader_samples(partial)
            assert partial["helper_returncode"] == 0
            assert partial["final_removed"] is False
            assert (
                object_record(partial["helper_source"])["source_pid"] == helper["pid"]
            )
            assert partial["device_before"] == list(legacy_reset_fixture.original)
            last = partial["last_observed_monotonic"]
            started = partial["started_monotonic"]
            assert isinstance(last, float)
            assert isinstance(started, float)
            assert last >= started
        return
    receipt = probe.legacy_live_default_check()
    partial = object_record(probe.result["legacy_live_default_observation"])
    assert_unknown_daemon_reader_samples(partial)
    assert receipt["kind"] == "live default-context check"
    assert receipt["events"] == legacy_reset_fixture.expected
    assert receipt["baseline_context"] == receipt["reset_context"]
    assert receipt["device_before"] == receipt["device_after"]
    assert receipt["device_before"] == list(legacy_reset_fixture.original)
    helper = object_record(receipt["helper"])
    assert helper["pid"] == int(legacy_reset_fixture.marker.read_text(encoding="utf-8"))
    argv = [sys.executable, str(legacy_reset_fixture.helper), "--send", "menu"]
    assert helper["requested_argv"] == argv
    assert helper["observed_argv"] == argv
    assert helper["parent"] == os.getpid()
    assert helper["uid"] == os.getuid()
    assert Path(str(helper["executable"])).samefile(sys.executable)
    assert helper["returncode"] == 0
    assert object_record(receipt["helper_source"])["source_pid"] == helper["pid"]
    returned_at = receipt["original_return_observed_monotonic"]
    started_at = receipt["started_monotonic"]
    assert isinstance(returned_at, float)
    assert isinstance(started_at, float)
    assert returned_at <= started_at
    assert receipt["service_retired"] is False


def test_legacy_reset_failure_retains_original_child_identity_before_refusal(
    legacy_completion_processes: tuple[
        emulator.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real wrong interpreter stays refused with its actual operands retained."""
    probe, game, launcher = legacy_completion_processes
    game.terminate()
    game.wait(timeout=2)
    (probe.directory / "launcher-return").touch()
    assert launcher.wait(timeout=2) == 0
    reader, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    child = subprocess.Popen(["sleep", "30"])  # noqa: S607 - owned inert process, never stock or acceptance evidence.
    try:
        pin = OwnedProcess(child.pid)
        try:
            original = {
                "pid": child.pid,
                "parent": pin.parent,
                "start": pin.start,
                "uid": Path(f"/proc/{child.pid}").stat().st_uid,
                "executable": str(Path(f"/proc/{child.pid}/exe").resolve(strict=True)),
            }
        finally:
            pin.close()
        monkeypatch.setattr(probe, "legacy_final_reader", lambda: reader)
        monkeypatch.setattr(emulator, "read_ioctl_bits", lambda **_kwargs: [])
        monkeypatch.setattr(subprocess, "Popen", lambda *_args, **_kwargs: child)
        with pytest.raises(ProbeError):
            probe.legacy_live_default_check()
        observation = object_record(probe.result["legacy_reset_helper"])
        assert {key: observation[key] for key in original} == original
        assert observation["observed_argv"] == ["sleep", "30"]
        assert observation["requested_argv"] == [
            sys.executable,
            str(emulator.HOTKEYGEN),
            "--send",
            "menu",
        ]
        assert observation["returncode_before_identity_check"] is None
        assert observation["returncode"] == -signal.SIGTERM
        assert observation["terminated_for_cleanup"] is True
        assert "legacy_stock_completion" not in probe.result
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=2)
        os.close(reader)
        os.close(writer)


def test_legacy_xenia_completion_does_not_require_or_fabricate_native_callback(
    legacy_completion_processes: tuple[
        emulator.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A synchronous original stock return has no independently dispatched hook."""
    probe, game, launcher = legacy_completion_processes
    game.terminate()
    game.wait(timeout=2)
    (probe.directory / "launcher-return").touch()
    assert launcher.wait(timeout=2) == 0
    monkeypatch.setattr(
        probe,
        "legacy_live_default_check",
        lambda: {"status": "passed", "kind": "live default-context check"},
    )
    completed = probe.stock_completion_receipt()
    assert completed["autonomous_launcher_exit"] is True
    assert completed["hook_receipt"] is None
    assert completed["window_absent"] is True
    assert completed["default_context_reset"] is True


def test_native_completion_still_refuses_missing_independent_callback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Default reset alone cannot replace44's actual callback."""
    probe = emulator.EmulatorProbe(
        directory=tmp_path,
        case="xbox360-xenia-canary",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    monkeypatch.setattr(
        probe,
        "completion",
        lambda: MrBoomCompletion(
            window_absent=True,
            default_context_reset=True,
            hook_receipt=None,
        ),
    )
    with pytest.raises(ProbeError):
        probe.stock_completion_receipt()


@pytest.mark.parametrize(
    "outcome",
    ["complete", "partial", "invalid", "error", "after-lost", "no-pin", "native"],
)
def test_legacy_xenia_failure_capture_is_diagnostic_before_owned_stop(
    legacy_completion_processes: tuple[
        emulator.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]
    ],
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    """Capture under the original live pin, preserving failure through teardown."""
    probe, game, _launcher = legacy_completion_processes
    probe.case = emulator_case("xbox360-xenia-canary")
    if outcome == "native":
        probe.stock = StockContract(ImageSelection("44", "v3", "stock-labwc"))
    if outcome == "no-pin":
        probe.original_x11_window = None
    probe.result.update(status="failed", errors=["original transition failure"])
    events: list[str] = []
    root: dict[str, object] = {
        "path": "emulator-failure.png",
        "width": 1280,
        "height": 720,
    }
    diagnostic: dict[str, object] = {
        "status": "complete" if outcome == "after-lost" else outcome,
        "stage": "complete" if outcome == "complete" else "selected",
        "captures": {"root": root} if outcome != "invalid" else {},
    }

    def capture(
        path: Path,
        timeout: float = 10,
        *,
        selected: tuple[int, int, int] | None = None,
        **_bootstrap: object,
    ) -> dict[str, object]:
        assert path.parent == probe.directory
        assert probe.emulator_fd is not None
        assert not select.select([probe.emulator_fd], [], [], 0)[0]
        assert selected == (
            None
            if outcome in ("no-pin", "native")
            else (game.pid, process_stat(game.pid)[1], 77)
        )
        assert timeout == 10
        events.append("capture")
        if outcome == "error":
            msg = "private detail must not escape"
            raise RuntimeError(msg)
        if outcome == "after-lost":
            game.terminate()
            game.wait(timeout=2)
        if outcome == "native":
            return root
        return diagnostic

    monkeypatch.setattr(emulator, "capture_checkpoint", capture)
    if outcome == "native":
        monkeypatch.setattr(probe, "capture_image", capture)
    monkeypatch.setattr(probe, "legacy_xenia_window", lambda: {"window": 77})
    monkeypatch.setattr(probe, "release_input", lambda: events.append("release"))
    monkeypatch.setattr(probe, "retain_launcher_output", lambda: None)
    monkeypatch.setattr(
        probe, "stop_owned_processes", lambda _errors: events.append("stop")
    )
    monkeypatch.setattr(probe, "close_process_observers", lambda _errors: None)
    monkeypatch.setattr(probe, "close_native_input", lambda _errors: None)
    monkeypatch.setattr(probe, "record_final_integrity", lambda _errors: None)
    assert probe.desktop is not None
    monkeypatch.setattr(probe.desktop, "close", lambda: None)
    probe.close()
    assert events == ["release", "capture", "stop"]
    assert probe.result["status"] == "failed"
    assert probe.result["errors"] == ["original transition failure"]
    if outcome == "native":
        assert "failure_capture_pair" not in probe.result
        assert not (probe.directory / "xenia-failure-captures.json").exists()
        return
    retained = object_record(probe.result["failure_capture_pair"])
    assert retained["status"] == (
        "invalid"
        if outcome in ("error", "no-pin")
        else "partial"
        if outcome == "after-lost"
        else outcome
    )
    assert "private detail" not in json.dumps(retained)
    sidecar = probe.directory / "xenia-failure-captures.json"
    assert json.loads(sidecar.read_text()) == retained
    assert sidecar.stat().st_mode & 0o777 == 0o600
