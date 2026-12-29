"""Selected publication evidence and owned CLI process inputs."""

import json
import shutil
import sys
from pathlib import Path

from batocera_gow.host.publication.operation import Publisher
from batocera_gow.host.publication.records import read_json
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json, record
from tests.integration.local.publication.receipts import publication_receipt
from tests.integration.local.publication.registry_fixtures import (
    DIGEST,
    IMAGE_ID,
    RegistryFixture,
    write_build,
)


def smoke_selection(
    *,
    publisher: Publisher,
    registry: RegistryFixture,
    output: Path,
    retained: bool,
) -> tuple[dict[str, Json], Path, Path | None]:
    """Create an exact44 CLI selection, optionally behind a canonical43 overwrite."""
    selected = output / "attempt-cli44" if retained else output
    selected.mkdir(exist_ok=True)
    manifest = write_build(
        root=publisher.paths.root,
        output=selected,
        registry=registry,
        profile="batocera-v44-v3",
        worktree=True,
    )
    if not retained:
        return manifest, selected, None
    manifest["evidence_root"] = str(selected.relative_to(publisher.paths.root))
    (selected / "build-manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    index = output / "images" / ("b" * 64 + ".json")
    index.parent.mkdir()
    index.write_text(json.dumps(manifest), encoding="utf-8")
    canonical = read_json(output / "build-manifest.json")
    canonical["image_id"] = "sha256:" + "7" * 64
    (output / "build-manifest.json").write_text(json.dumps(canonical), encoding="utf-8")
    (output / "publication-manifest.json").write_text(
        json.dumps(publication_receipt(image="sha256:" + "7" * 64)), encoding="utf-8"
    )
    return manifest, selected, index


def owned_github_command(*, directory: Path, fixture: Path, state: Path) -> None:
    """Fence the real CLI's GitHub argv inside a synthetic local process."""
    directory.mkdir()
    executable = directory / "gh"
    shutil.copyfile(Path(__file__).with_name("github_command.py"), executable)
    executable.chmod(0o700)
    (directory / "python3").symlink_to(sys.executable)
    (directory / "process_fixture.py").symlink_to(fixture)
    (directory / "state.json").symlink_to(state)
    (directory / "python-path").write_text(sys.executable, encoding="utf-8")


def registry_process_state(
    *, registry: RegistryFixture, manifest: dict[str, Json], output: Path, mode: str
) -> Path:
    """Stage the selected image and registry records for the owned CLI process."""
    state_path = output / "registry-process-state.json"
    state: dict[str, Json] = {
        "registry": record(registry.registry),
        "images": {
            str(manifest["local_image"]): IMAGE_ID,
            REPOSITORY + "@sha256:" + "0" * 64: "sha256:" + "9" * 64,
        },
        "labels": record(
            {
                IMAGE_ID: registry.image_labels,
                "sha256:" + "9" * 64: registry.labels["sha256:" + "9" * 64],
            }
        ),
        "digest": DIGEST,
        "fail_push": REPOSITORY + ":batocera-v44" if mode == "alias-failure" else None,
        "calls": [],
    }
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return state_path
