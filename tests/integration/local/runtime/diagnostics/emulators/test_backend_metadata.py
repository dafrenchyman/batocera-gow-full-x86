"""Test backend metadata."""

import base64
import ctypes
import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import (
    Mapping,
    Sequence,
)
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators.metadata import (
    identity as diagnostic_metadata_identity,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
    object_record,
)
from batocera_gow.runtime.emulators.media.catalog import (
    emulator_case,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)

from .global_patches import patch_original_global
from .metadata_fixtures import CoreLibrary, MetadataChild
from .resources import HELPERS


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

    patch_original_global(monkeypatch=monkeypatch, name="Path", value=local_path)
    monkeypatch.setattr(subprocess, "Popen", spawn)
    if mode == "success":
        observed = diagnostic_metadata_identity.xemu_identity(tmp_path)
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
            diagnostic_metadata_identity.xemu_identity(tmp_path)
    else:
        with pytest.raises(subprocess.TimeoutExpired):
            diagnostic_metadata_identity.xemu_identity(tmp_path)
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
        diagnostic_metadata_identity.xemu_identity(tmp_path)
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
        diagnostic_metadata_identity.xemu_identity(
            tmp_path, selection=ImageSelection("44", "v3", "stock-labwc")
        )
    assert list(tmp_path.iterdir()) == []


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
        observed = diagnostic_metadata_identity.backend_versions(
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
            diagnostic_metadata_identity.backend_versions(
                emulator_case("nes-fceumm"), directory=tmp_path
            )
        assert "private" not in str(rejected.value)
    assert loaded == ["/usr/lib/libretro/fceumm_libretro.so"]
    retained = object_record(
        json.loads((tmp_path / "retroarch-metadata-private.json").read_bytes())
    )
    assert b"private diagnostic" in base64.b64decode(str(retained["stdout_base64"]))
    assert retained["exit_observed"] is True
    assert retained["stdout_eof"] is True
    assert retained["stderr_eof"] is True
