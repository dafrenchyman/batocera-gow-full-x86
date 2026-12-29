"""Stock-base fixture and behavior contracts."""

import json
from pathlib import Path

import pytest

from batocera_gow.host.build import stock
from batocera_gow.host.build.contracts import BuildError
from batocera_gow.host.build.operation import Build
from batocera_gow.host.common import ProjectPaths


@pytest.mark.parametrize("changed", [None, "input", "format", "layers", "role"])
def test_verified_base_reuse_binds_official_input_format_and_actual_image(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    changed: str | None,
) -> None:
    """Unchanged proof reuses without extraction; changed assembly/input cannot."""
    (tmp_path / ".git").mkdir()
    build = Build(
        paths=ProjectPaths(tmp_path),
        docker=["unavailable-docker"],
        environment={},
        working_tree=True,
    )
    directory = tmp_path / "output/gow-full-x86/stock-bases/batocera-v43.1-generic"
    directory.mkdir(parents=True)
    proof = directory / "inventory-verification.json"
    image = "sha256:" + "a" * 64
    layers = ["sha256:" + "b" * 64, "sha256:" + "c" * 64]
    release: dict[str, object] = {
        "compressed_md5": "official-md5",
        "compressed_sha256": "official-sha256",
    }
    record: dict[str, object] = {
        "schema": 1,
        "role": "stock-base",
        "assembly_format": 2,
        "inventory_schema": 2,
        "selection": build.selection.record(),
        "input_md5": "official-md5",
        "input_sha256": "official-sha256",
        "image_id": image,
        "layers": layers,
        "verification": proof.relative_to(tmp_path).as_posix(),
    }
    proof.write_text(
        json.dumps(
            {
                "image": image,
                "layers": layers,
                "share_verified": True,
            }
        ),
        encoding="utf-8",
    )
    selected = directory / "base-selection.json"
    if changed == "input":
        release["compressed_sha256"] = "new-official-input"
    if changed == "format":
        record["assembly_format"] = 1
    selected.write_text(json.dumps(record), encoding="utf-8")
    inspected = [
        {
            "Id": image,
            "RootFS": {
                "Layers": list(reversed(layers)) if changed == "layers" else layers
            },
            "Config": {
                "Labels": {
                    "io.gow.full-x86.role": "application"
                    if changed == "role"
                    else "stock-base",
                    "io.gow.full-x86.base-format": "2",
                    "io.gow.full-x86.input.sha256": "official-sha256",
                }
            },
        }
    ]

    def inspect(arguments: object, *, capture: bool = False) -> str:
        del arguments
        assert capture
        return json.dumps(inspected)

    monkeypatch.setattr(build, "run", inspect)
    if changed in ("layers", "role"):
        with pytest.raises(BuildError, match="exact verified configuration/layers"):
            stock.verified_stock_base(build, release)
    elif changed in ("input", "format"):
        assert stock.verified_stock_base(build, release) is None
    else:
        assert stock.verified_stock_base(build, release) == record
