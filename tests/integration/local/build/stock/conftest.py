"""Stock-base fixture and behavior contracts."""

import hashlib
import http.server
import json
import os
import sys
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from batocera_gow.builder.inventory.snapshot import Inventory
from batocera_gow.builder.stock.process import run
from batocera_gow.common.storage import admit_storage, storage_observation
from batocera_gow.host.build import official, toolchain
from batocera_gow.host.build import operation as storage_module
from batocera_gow.host.common import ProjectPaths
from tests.integration.local.build.executable_fixtures import FIXTURES
from tests.integration.local.build.stock.fixtures import (
    StockInputServer,
    TinyStockBuild,
)


@pytest.fixture
def stock_archives(tmp_path: Path) -> Path:
    """Create actual ACL/xattr/hardlink/symlink stock and complete SHARE archives."""
    stock = tmp_path / "stock"
    (stock / "usr/share").mkdir(parents=True)
    (stock / "boot/EFI").mkdir(parents=True)
    (stock / "opt").mkdir()
    program = stock / "usr/share/program"
    program.write_bytes(bytes(range(256)) * 192)
    program.chmod(0o751)
    os.link(program, stock / "usr/share/program-link")
    (stock / "absolute-link").symlink_to("/usr//share/./program")
    # GNU tar defers traversal-bearing symlinks until ordinary members settle.
    (stock / "usr/share/relative-link").symlink_to("../share/program")
    (stock / "boot/EFI/boot.bin").write_bytes(b"official boot" * 4096)
    os.setxattr(program, "user.stock", b"binary\x00metadata\xff")
    run(["setfacl", "-m", "u:234:r--", str(program)])
    share = tmp_path / "share"
    share.mkdir()
    (share / "defaults").write_bytes(b"complete seed")
    os.setxattr(share / "defaults", "user.seed", b"seed-metadata")
    for name, root in (("stock", stock), ("share", share)):
        (tmp_path / (name + "-manifest.json")).write_text(
            json.dumps(Inventory(root).capture()), encoding="utf-8"
        )
        run(
            [
                "tar",
                "--format=posix",
                "--numeric-owner",
                "--acls",
                "--xattrs",
                "--xattrs-include=*",
                "--pax-option=delete=atime,delete=ctime",
                "-cpf",
                str(
                    tmp_path
                    / ("stock-" + ("root" if name == "stock" else "share") + ".tar")
                ),
                "-C",
                str(root),
                ".",
            ],
        )
    return tmp_path


@pytest.fixture
def stock_build(
    stock_archives: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> TinyStockBuild:
    """Use real files and processes, replacing only external daemon discovery."""

    def assemble_fixture(
        build: TinyStockBuild, image: Path, builder: str, closure_bytes: int
    ) -> Path:
        return build.assemble(image=image, builder=builder, closure_bytes=closure_bytes)

    monkeypatch.setattr(toolchain, "assemble", assemble_fixture)
    root = stock_archives / "project"
    for name in (".git", "src", "build-assets", "tests/assets", "cache"):
        (root / name).mkdir(parents=True)
    for name in (
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        ".dockerignore",
        "LICENSE",
    ):
        (root / name).write_text("", encoding="utf-8")
    image = root / "cache/official-fixture.img.gz"
    image.write_bytes(b"tiny official input fixture")
    environment = {**os.environ, "BUILD_FIXTURE_STORE": str(root / "docker-store")}
    build = TinyStockBuild(
        archives=stock_archives,
        paths=ProjectPaths(root),
        docker=[sys.executable, str(FIXTURES / "normal_build_docker.py")],
        environment=environment,
        input_image=image,
    )
    release = {
        **build.selection.record(),
        "image_url": "https://example.invalid/official-fixture.img.gz",
        "compressed_md5": hashlib.md5(
            image.read_bytes(), usedforsecurity=False
        ).hexdigest(),
        "compressed_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
    }
    (root / "build-assets/release.json").write_text(
        json.dumps(release), encoding="utf-8"
    )
    build.output.mkdir(parents=True)
    application = build.output / "build-manifest.json"
    application.write_bytes(b"protected application selection")
    return build


@pytest.fixture
def local_base_storage(
    monkeypatch: pytest.MonkeyPatch,
) -> list[dict[str, object]]:
    """Observe a real filesystem while isolating the external Docker authority."""
    calls: list[dict[str, object]] = []

    def admission(
        *,
        command: object,
        state_root: Path,
        phases: dict[str, object],
        environment: object,
        cwd: Path,
    ) -> dict[str, object]:
        del command, environment, cwd
        observed = storage_observation(state_root)
        observations = {
            role: dict(observed)
            for role in ("state", "docker", "image_store", "docker_tmp")
        }
        calls.append({"observations": observations, "phases": phases})
        return {
            "observations": observations,
            "admission": admit_storage(observations, phases),
        }

    monkeypatch.setattr(storage_module, "local_storage_admission", admission)
    return calls


@pytest.fixture
def retained_stock_assembly(stock_build: TinyStockBuild) -> Path:
    """Retain real archive references under the completed base-output contract."""
    build = stock_build
    generation = (
        build.output / "stock-bases" / build.selection.profile / ("build-" + "e" * 32)
    )
    generation.mkdir(parents=True)
    (generation / "image-selection.json").write_text(
        json.dumps(build.selection.record()), encoding="utf-8"
    )
    previous = build.output
    build.output = generation
    assert build.input_image is not None
    try:
        assembly = toolchain.assemble(
            build=build, image=build.input_image, builder="fixture", closure_bytes=0
        )
    finally:
        build.output = previous
    assembly = assembly.rename(generation / ("assembly-" + "f" * 32))
    release = official.release_input(build)
    manifest = json.loads((assembly / "assembly-manifest.json").read_text())
    manifest.update(
        schema=2,
        input_md5=release["compressed_md5"],
        input_sha256=release["compressed_sha256"],
        upstream_revision=release.get("upstream_revision"),
        release=build.selection.release,
        cpu_variant=build.selection.cpu_variant,
        display_backend=build.selection.display_backend,
        squashfs={
            name: {"bytes_used": 1, "inode_count": 1, "estimated_expanded_bytes": 1}
            for name in ("batocera", "rufomaculata")
        },
    )
    (assembly / "assembly-manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    return assembly


@pytest.fixture
def stock_input_server() -> Iterator[tuple[str, type[StockInputServer]]]:
    """Own a loopback-only HTTP response process boundary and settle its thread."""

    class Response(StockInputServer):
        reads: int = 0

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Response)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/official.img.gz", Response
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        assert not thread.is_alive()
