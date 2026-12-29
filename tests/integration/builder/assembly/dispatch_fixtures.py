"""Exercise current stock assembly dispatch using an explicit private input."""

import hashlib
import json
import tempfile
from pathlib import Path

import pytest

from batocera_gow.builder.inventory.invocation import checked_local
from batocera_gow.builder.inventory.records import read_object
from batocera_gow.builder.stock import commands
from batocera_gow.builder.stock.process import run
from batocera_gow.provenance import project_mounts


def exercise_current_source_dispatch(
    *, project_root: Path, builder: str, docker: list[str]
) -> dict[str, object]:
    """Reach current storage admission through the real host assembly dispatcher.

    Only the synthetic official input and its read-only release descriptor are
    substituted. Source mounts and the actual already-provisioned builder stay
    real. No copied checkout, new image or production selection is involved.
    """
    original_checked = checked_local
    original_read = read_object
    original_mounts = project_mounts
    fixture = project_root / "tests/integration/builder/assembly"
    with tempfile.TemporaryDirectory(prefix="gow-admit-") as temporary:
        base = Path(temporary)
        work = base / "tmp"
        work.mkdir()
        (work / "tmp").mkdir()
        common = [
            *docker,
            "run",
            "--rm",
            "--network=none",
            *project_mounts(project_root),
            "--env",
            "PYTHONPATH=/project/src:/fixtures",
        ]
        try:
            run(
                [
                    *common,
                    "--mount",
                    f"type=bind,src={work},dst=/work",
                    "--mount",
                    f"type=bind,src={fixture},dst=/fixtures/assembly,readonly",
                    "--entrypoint",
                    "/opt/batocera-gow-tests/bin/python",
                    builder,
                    "-m",
                    "assembly.cli",
                    "--inside",
                    "--prepare-dispatch",
                ]
            )
            image = work / "input/tiny.img.gz"
            release_path = project_root / "build-assets/release.json"
            release = original_read(release_path)
            payload = image.read_bytes()
            release.update(
                compressed_md5=hashlib.md5(payload, usedforsecurity=False).hexdigest(),
                compressed_sha256=hashlib.sha256(payload).hexdigest(),
            )
            descriptor = work / "release.json"
            descriptor.write_text(json.dumps(release), encoding="utf-8")

            def checked_fixture(path: Path, root: Path) -> Path:
                resolved = path.resolve()
                if resolved.is_relative_to(work):
                    return resolved
                return original_checked(path, root)

            def read_fixture(path: Path) -> dict[str, object]:
                return release if path == release_path else original_read(path)

            def fixture_mounts(root: Path) -> list[str]:
                return [
                    *original_mounts(root),
                    "--mount",
                    f"type=bind,src={descriptor},dst=/project/build-assets/release.json,readonly",
                ]

            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(commands, "checked_local", checked_fixture)
                patch.setattr(commands, "read_object", read_fixture)
                patch.setattr(commands, "project_mounts", fixture_mounts)
                result = commands.assemble_in_builder(
                    image=image,
                    output=work / "assembly",
                    builder=builder,
                    closure_bytes=0,
                    project_root=project_root,
                    docker=docker,
                )
            admissions = result["storage_admissions"]
            assert isinstance(admissions, list)
            assert len(admissions) == 3
            assert result["input_sha256"] == release["compressed_sha256"]
            return {
                "current_source_admissions": len(admissions),
                "official_base_proof": False,
                "source": "real assemble_in_builder and mounted current assembler",
            }
        finally:
            run(
                [
                    *common,
                    "--mount",
                    f"type=bind,src={base},dst=/work",
                    "--entrypoint",
                    "/opt/batocera-gow/bin/python",
                    builder,
                    "-m",
                    "batocera_gow.builder.stock.commands",
                    "retire",
                    "--output",
                    "/work",
                    "--name",
                    "tmp",
                    "--inside",
                ]
            )
