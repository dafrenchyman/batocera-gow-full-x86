"""Selected build trees, stock image declarations and owned fixture paths."""

import json
import shutil
from pathlib import Path
from typing import override

import batocera_gow.common.images as native_images
from batocera_gow.common.records import record
from batocera_gow.host.qualification.admission import BuildSnapshot
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.delivery.preparation_fixtures import Images, Target

ROOT = Path(__file__).resolve().parents[4]
EXECUTABLE_FIXTURES = Path(__file__).resolve().parent / "executable_fixtures"
REVIEW_SELECTION = ImageSelection("44", "v3", "stock-labwc")


def checkout_tree(tmp_path: Path) -> tuple[BuildSnapshot, Path, Path]:
    """Build small actual inputs with independently retained inventory evidence."""
    root = tmp_path / "checkout"
    for relative in (
        "src/batocera_gow/runtime",
        "build-assets/runtime",
        "tests/assets/input",
    ):
        (root / relative).mkdir(parents=True)
    media = root / "tests/assets/media"
    media.mkdir()
    for name in (
        "stock-es_systems-v43.1.cfg",
        "stock-es_systems-v44.cfg",
        "cases.json",
    ):
        shutil.copyfile(ROOT / "tests/assets/media" / name, media / name)
    (root / "uv.lock").write_text("fixture", encoding="utf-8")
    (root / "src/batocera_gow/__init__.py").touch()
    shutil.copyfile(
        EXECUTABLE_FIXTURES / "application.py", root / "src/batocera_gow/application.py"
    )
    (root / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\ntestpaths=["tests/safe"]\n'
        'filterwarnings=["error"]\n',
        encoding="utf-8",
    )
    (root / "tests/safe").mkdir()
    shutil.copyfile(
        EXECUTABLE_FIXTURES / "application_checks.py",
        root / "tests/safe/test_application.py",
    )
    stage = root / "output/runtime"
    stage.mkdir(parents=True)
    stock = root / "output/stock-manifest.json"
    stock.write_text(
        '{"schema":1,"entries":{"/stock":{"type":"file"}}}', encoding="utf-8"
    )
    report = root / "output/verification-fixture/inventory-verification.json"
    report.parent.mkdir()
    report.write_text(
        '{"verified_stock_paths":112729,"added_paths":21786}', encoding="utf-8"
    )
    build_id = "f" * 32
    image = "sha256:" + "a" * 64
    manifest = root / "output/build.json"
    manifest.write_text(
        json.dumps(
            {
                "schema": 2,
                "build_id": build_id,
                "source_kind": "worktree",
                "status": "success",
                "inventory_verified": True,
                "release": "43.1",
                "cpu_variant": "generic",
                "display_backend": "xwayland-openbox",
                "local_image": (
                    "batocera-gow-full-experiment:batocera-v43.1-generic-build-"
                    + build_id
                ),
                "image_id": image,
                "adapter_revision": "worktree",
                "input_sha256": "c" * 64,
                "preservation": {
                    "schema": 2,
                    "image": image,
                    "build_id": build_id,
                    "stock": "stock-manifest.json",
                    "report": "verification-fixture/inventory-verification.json",
                    "result": {"verified_stock_paths": 112729, "added_paths": 21786},
                },
            }
        ),
        encoding="utf-8",
    )
    return (
        BuildSnapshot.verify(root, manifest, stage, Images(build_id)),
        manifest,
        stock,
    )


def selected44_checkout(
    checkout: tuple[BuildSnapshot, Path, Path],
) -> tuple[BuildSnapshot, Path, Path]:
    """Keep local and remote fixture image labels consistent with selected44."""
    snapshot, manifest, stock = checkout
    build = json.loads(manifest.read_bytes())
    build.update(
        **REVIEW_SELECTION.record(),
        local_image=(
            "batocera-gow-full-experiment:"
            + REVIEW_SELECTION.immutable_tag(snapshot.build_id)
        ),
    )
    manifest.write_bytes(json.dumps(build).encode())
    return (
        BuildSnapshot.verify(
            snapshot.root, manifest, snapshot.runtime, ReviewImages(snapshot.build_id)
        ),
        manifest,
        stock,
    )


class ReviewImages(Images):
    """Declare the selected44 fixture image independently of requested settings."""

    @override
    def inspect(self, image: str) -> dict[str, object]:
        observed = super().inspect(image)
        labels = record(record(observed["Config"])["Labels"])
        labels.update(
            {
                "org.opencontainers.image.version": "44",
                "io.gow.full-x86.cpu-variant": "v3",
                "io.gow.full-x86.display-backend": "stock-labwc",
            }
        )
        observed["Config"] = {**record(observed["Config"]), "Labels": labels}
        return observed


class ReviewTarget(Target):
    """Keep selected44 image inspection separate from disposable session effects."""

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        if value["action"] == "image_status":
            self.actions.append("image_status")
            return {
                "present": True,
                "image": "sha256:" + "a" * 64,
                "identity": native_images.image_identity(
                    ReviewImages().inspect("sha256:" + "a" * 64)
                ),
            }
        return super().request(value, timeout)
