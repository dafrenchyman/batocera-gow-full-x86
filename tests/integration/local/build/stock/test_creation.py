"""Stock-base fixture and behavior contracts."""

import hashlib
import json

from batocera_gow.host.build import stock
from tests.integration.local.build.stock.fixtures import (
    TinyStockBuild,
)


def test_base_creation_and_reuse_keep_application_selection_untouched(
    stock_build: TinyStockBuild,
    local_base_storage: list[dict[str, object]],
) -> None:
    """Normal base orchestration verifies real saved bytes and reuses exact proof."""
    build = stock_build
    root = build.root
    image = root / "cache/official-fixture.img.gz"
    release = json.loads(
        (root / "build-assets/release.json").read_text(encoding="utf-8")
    )
    application = build.output / "build-manifest.json"
    builder = "sha256:" + "d" * 64
    first = stock.stock_base(build, builder=builder)
    selected = (
        root
        / "output/gow-full-x86/stock-bases/batocera-v43.1-generic/base-selection.json"
    )
    before = selected.read_bytes()
    producer = json.loads(before)
    assert producer["source_kind"] == "worktree"
    assert producer["adapter_revision"] == "worktree"
    assert stock.stock_base(build, builder=builder) == first
    assert build.assemblies == 1
    assert len(local_base_storage) == 3
    assert selected.read_bytes() == before
    assert application.read_bytes() == b"protected application selection"
    image.write_bytes(b"changed tiny official input fixture")
    release.update(
        compressed_md5=hashlib.md5(
            image.read_bytes(), usedforsecurity=False
        ).hexdigest(),
        compressed_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
    )
    (root / "build-assets/release.json").write_text(
        json.dumps(release), encoding="utf-8"
    )
    second = stock.stock_base(build, builder=builder)
    assert second != first
    assert build.assemblies == 2
    assert len(local_base_storage) == 6
    assert application.read_bytes() == b"protected application selection"
