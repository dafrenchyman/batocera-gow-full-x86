"""Synthetic proc and sysfs inputs shared by read-only reference inspectors."""

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from batocera_gow.host.output.references import ReferenceScanner

FIXTURE = Path(__file__).with_name("output_reference_fixture.py")


def synthetic_proc(root: Path, *, cwd: Path | None = None) -> tuple[Path, Path]:
    """Create a visible synthetic process and an empty loop-device inventory."""
    proc = root / "proc"
    process = proc / "123"
    (process / "fd").mkdir(parents=True)
    (process / "task").mkdir()
    (process / "cwd").symlink_to(cwd or root, target_is_directory=True)
    (process / "exe").symlink_to(sys.executable)
    (process / "root").symlink_to("/", target_is_directory=True)
    (process / "maps").write_text("", encoding="utf-8")
    (process / "cmdline").write_bytes(b"fixture\0")
    (process / "stat").write_text(
        "123 (fixture) S " + "0 " * 18 + "1\n", encoding="ascii"
    )
    (process / "mountinfo").write_text(
        "1 0 8:1 / / rw - ext4 /dev/root rw\n", encoding="utf-8"
    )
    host_view = proc / "scanner"
    host_view.mkdir()
    shutil.copyfile(process / "mountinfo", host_view / "mountinfo")
    (proc / "self").symlink_to("scanner", target_is_directory=True)
    system = root / "sys"
    (system / "block").mkdir(parents=True)
    return proc, system


def scanner(
    root: Path,
    proc: Path,
    system: Path,
    containers: list[dict[str, object]],
    *,
    timeout: float = 5.0,
    **environment: str,
) -> ReferenceScanner:
    """Run a maintained Docker transcript executable, not a live daemon."""
    transcript = root / "containers.json"
    transcript.write_text(json.dumps(containers), encoding="utf-8")
    return ReferenceScanner(
        root,
        [sys.executable, "-S", str(FIXTURE), "docker"],
        {**os.environ, "REFERENCE_CONTAINERS": str(transcript), **environment},
        proc_root=proc,
        sys_root=system,
        timeout=timeout,
    )


def container(
    *, mounts: list[dict[str, str]], binds: list[str] | None
) -> dict[str, object]:
    """Describe a stopped container using Docker's inspect fields."""
    return {
        "Id": "a" * 64,
        "State": {"Running": False},
        "Mounts": mounts,
        "HostConfig": {"Binds": binds},
    }


def install_sudo(root: Path) -> None:
    """Install the maintained sudo fixture with this interpreter on PATH."""
    executable = root / "sudo"
    shutil.copyfile(FIXTURE, executable)
    executable.chmod(0o700)
    (root / "python3").symlink_to(sys.executable)


def deny_parent_maps(monkeypatch: pytest.MonkeyPatch, maps: Path) -> None:
    """Inject a permission fault at the proc read boundary, not scanner internals."""
    original = Path.read_text

    def read_text(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == maps:
            raise PermissionError(13, "fixture private denial")
        return original(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(Path, "read_text", read_text)
