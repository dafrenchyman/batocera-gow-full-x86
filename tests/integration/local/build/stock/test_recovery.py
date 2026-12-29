"""Stock-base fixture and behavior contracts."""

import json
import shlex
from pathlib import Path

import pytest

from batocera_gow.host.build import cli as build_module
from tests.integration.local.build.stock.fixtures import TinyStockBuild


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "missing",
        "foreign",
        "partial",
        "unfinished",
        "selection",
        "input",
        "contract",
        "symlink",
        "inventory",
        "archive",
        "missing-reference",
    ],
)
def test_stock_base_cli_explicit_recovery_admits_only_complete_owned_same_input(
    stock_build: TinyStockBuild,
    retained_stock_assembly: Path,
    local_base_storage: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    fault: str | None,
) -> None:
    """Explicit recovery reuses extraction, never failed proof or an implicit path."""
    build = stock_build
    assembly = retained_stock_assembly
    original = (assembly / "stock-root.tar").read_bytes()
    manifest_path = assembly / "assembly-manifest.json"
    if fault == "missing":
        assembly = assembly / "missing"
    elif fault == "foreign":
        assembly = assembly.rename(build.root / "foreign-assembly")
    elif fault in ("partial", "missing-reference"):
        name = "assembly-manifest.json" if fault == "partial" else "stock-share.tar"
        (assembly / name).unlink()
    elif fault in ("unfinished", "archive"):
        name = "release.img" if fault == "unfinished" else "stock-share.tar"
        (assembly / name).write_bytes(b"interrupted generated product")
    elif fault == "selection":
        (assembly.parent / "image-selection.json").write_text("{}", encoding="utf-8")
    elif fault in ("input", "contract"):
        manifest = json.loads(manifest_path.read_text())
        manifest["input_sha256" if fault == "input" else "schema"] = (
            "different-input" if fault == "input" else 1
        )
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    elif fault == "symlink":
        link = assembly.with_name("assembly-" + "a" * 32)
        link.symlink_to(assembly, target_is_directory=True)
        assembly = link
    elif fault == "inventory":
        (assembly / "share-manifest.json").write_text(
            '{"schema":2,"entries":{}}', encoding="utf-8"
        )
    monkeypatch.setenv("DOCKER", shlex.join(build.docker))
    monkeypatch.setenv("BUILD_FIXTURE_STORE", build.env["BUILD_FIXTURE_STORE"])
    result = build_module.main(
        [
            "--project-root",
            str(build.root),
            "--stock-base",
            "--working-tree",
            "--builder-image",
            "sha256:" + "d" * 64,
            "--input-image",
            str(build.input_image),
            "--stock-base-assembly",
            str(assembly),
        ]
    )
    selected = (
        build.output / "stock-bases" / build.selection.profile / "base-selection.json"
    )
    assert build.assemblies == 1
    assert (build.output / "build-manifest.json").read_bytes() == (
        b"protected application selection"
    )
    if fault is None:
        assert result == 0
        record = json.loads(selected.read_text())
        assert (
            record["assembly"]
            == (retained_stock_assembly / "assembly-manifest.json")
            .relative_to(build.root)
            .as_posix()
        )
        assert record["assembly_format"] == 2
        assert (build.root / record["verification"]).is_file()
        assert (retained_stock_assembly / "stock-root.tar").read_bytes() == original
        assert len(local_base_storage) == 3
    else:
        assert result == 1
        assert not selected.exists()
        assert not list((build.root / "docker-store").glob("*.tar"))
        assert not local_base_storage
