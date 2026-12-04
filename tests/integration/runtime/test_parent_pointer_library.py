"""Explicit networkless public-API/loader controls for the native44 library."""

import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

from batocera_gow.host.common import docker_command
from batocera_gow.runtime.selection import profile_selection

COMPILER_IMAGE = (
    "sha256:2baad5c315a7014abde52a4f0fbac18192254f4ee35df5d3156052131f63a9a5"
)
ROOT = Path(__file__).resolve().parents[3]
COMPILE = """set -eu
flags="-I/source/include $(pkg-config --cflags wayland-server pixman-1)"
fixture=/fixtures/parent_pointer_context.c
/bin/sh /source/build.sh /work/parent-pointer.so
gcc -shared -fPIC $flags "$fixture" -o /work/libcontext.so
gcc -shared -fPIC -DOMIT_RELATIVE $flags "$fixture" -o /work/libmissing.so
gcc -DDRIVER $flags "$fixture" -L/work -lcontext -Wl,-rpath,/work -o /work/context
"""


def container(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run one finite owned process without host devices or session mounts."""
    name = "gow-parent-library-" + uuid.uuid4().hex
    docker = docker_command(os.environ)
    source = ROOT / "build-assets/native-parent-input"
    fixtures = Path(__file__).with_name("executable_fixtures")
    try:
        return subprocess.run(  # noqa: S603 - authorized daemon and owned mounts.
            args=[
                *docker,
                "run",
                "--rm",
                "--name",
                name,
                "--network=none",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--user",
                f"{os.getuid()}:{os.getgid()}",
                "--mount",
                f"type=bind,src={root},dst=/work",
                "--mount",
                f"type=bind,src={source},dst=/source,readonly",
                "--mount",
                f"type=bind,src={fixtures},dst=/fixtures,readonly",
                "--mount",
                f"type=bind,src={ROOT / 'src'},dst=/project-source,readonly",
                "-e",
                "PYTHONPATH=/project-source",
                "--entrypoint",
                "/usr/bin/env",
                COMPILER_IMAGE,
                *arguments,
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    finally:
        query = [*docker, "ps", "-aq", "--filter", "name=^/" + name + "$"]
        remaining = subprocess.check_output(  # noqa: S603 - exact owned name.
            args=query,
            text=True,
            timeout=10,
        )
        if remaining.strip():
            subprocess.run(  # noqa: S603 - stop only this owned allocation.
                args=[*docker, "stop", "--time", "2", name],
                capture_output=True,
                timeout=10,
                check=True,
            )
        absent = not subprocess.check_output(  # noqa: S603 - exact owned name.
            args=query,
            text=True,
            timeout=10,
        ).strip()
        (root / (name + "-cleanup.json")).write_text(
            json.dumps({"name": name, "absent": absent}),
            encoding="utf-8",
        )
        assert absent


@pytest.fixture(scope="module")
def library(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Compile maintained source and independent public-API fixture, offline."""
    if os.environ.get("GOW_AUTHORIZE_PARENT_INPUT") != "1":
        pytest.skip("requires explicit GOW_AUTHORIZE_PARENT_INPUT=1")
    root = tmp_path_factory.mktemp("parent-library")
    compiled = container(root, "/bin/sh", "-c", COMPILE)
    assert compiled.returncode == 0, compiled.stderr
    return root


def test_native_packaging_compiles_and_retains_complete_rebuild_inputs(
    library: Path,
) -> None:
    """The actual builder function compiles offline from staged legal/source inputs."""
    staged = library / "staged"
    staged.mkdir()
    (staged / "image-selection.json").write_text(
        json.dumps(profile_selection("batocera-v44-v3").record()),
        encoding="utf-8",
    )
    source = ROOT / "build-assets/native-parent-input"
    shutil.copytree(source, staged / "native-parent-input")
    result = container(
        library,
        "/usr/bin/python3",
        "/fixtures/parent_pointer_package.py",
        "/work/staged",
    )
    assert result.returncode == 0, result.stderr
    installed = staged / "native-parent-input"
    assert (installed / "parent-pointer.so").read_bytes().startswith(b"\x7fELF")
    assert (installed / "parent-pointer.so").stat().st_mode & 0o777 == 0o644
    assert (installed / "build-info.txt").stat().st_mode & 0o777 == 0o644
    for header in (source / "include").rglob("*.h"):
        assert (
            installed / header.relative_to(source)
        ).read_bytes() == header.read_bytes()
    for name in (
        "parent-pointer.c",
        "build.sh",
        "NOTICE",
        "BUILDING",
        "COPYING.LGPL-2.1",
        "COPYING.GPL-2.0",
        "COPYING.wlroots",
    ):
        assert (installed / name).read_bytes() == (source / name).read_bytes()


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        ("relative", "moves=1 notifications=2"),
        ("absolute", "moves=2 notifications=1"),
        ("final-relative", "moves=2 notifications=2"),
        ("final-absolute", "moves=2 notifications=2"),
        ("outside", "moves=2 notifications=2"),
        ("other-cursor", "moves=2 notifications=2"),
        ("nested-unrelated", "moves=2 notifications=3"),
        ("nested-final", "moves=2 notifications=3"),
        ("nested-unrelated-absolute", "moves=3 notifications=2"),
        ("nested-final-absolute", "moves=3 notifications=2"),
    ],
)
def test_scoped_public_cursor_events_preserve_unrelated_movements(
    library: Path,
    scenario: str,
    expected: str,
) -> None:
    """Only parent-relative cursor movement and parent-absolute synthesis drop."""
    result = container(
        library,
        "LD_PRELOAD=/work/parent-pointer.so",
        "GOW_PARENT_POINTER_PREPARED=labwc-0.20.2/wlroots-0.20.2",
        "/work/context",
        scenario,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == expected


def test_library_refuses_missing_preparation(library: Path) -> None:
    """Accidental preload into another process fails before that process runs."""
    result = container(
        library,
        "LD_PRELOAD=/work/parent-pointer.so",
        "/work/context",
        "outside",
    )
    assert result.returncode == 78
    assert "preparation" in result.stderr


def test_library_refuses_missing_required_public_symbol(library: Path) -> None:
    """Supported version metadata cannot excuse an unavailable actual export."""
    result = container(
        library,
        "LD_PRELOAD=/work/parent-pointer.so:/work/libmissing.so",
        "GOW_PARENT_POINTER_PREPARED=labwc-0.20.2/wlroots-0.20.2",
        "/usr/bin/true",
    )
    assert result.returncode == 78
    assert (
        "required public symbol missing: "
        "wlr_relative_pointer_manager_v1_send_relative_motion"
    ) in result.stderr


@pytest.mark.parametrize("original", [None, "", "libm.so.6"])
def test_loader_environment_is_restored_before_real_descendant_exec(
    library: Path,
    original: str | None,
) -> None:
    """The execed descendant receives exactly the original preload or its absence."""
    assignments = (
        [] if original is None else ["GOW_PARENT_POINTER_ORIGINAL_PRELOAD=" + original]
    )
    result = container(
        library,
        "LD_PRELOAD=/work/parent-pointer.so",
        "GOW_PARENT_POINTER_PREPARED=labwc-0.20.2/wlroots-0.20.2",
        *assignments,
        "/work/context",
        "environment",
    )
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    assert lines[:3] == [
        "preload=" + ("<absent>" if original is None else original),
        "prepared=<absent>",
        "original=<absent>",
    ]
    child = dict(line.split("=", 1) for line in lines[3:] if "=" in line)
    assert child.get("LD_PRELOAD") == original
    assert "GOW_PARENT_POINTER_PREPARED" not in child
    assert "GOW_PARENT_POINTER_ORIGINAL_PRELOAD" not in child
