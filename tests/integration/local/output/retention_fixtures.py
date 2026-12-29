"""Tiny owned payload producers and actual retention report readers."""

from pathlib import Path

from batocera_gow.host.output.retention import OutputRetention
from tests.integration.local.output.reference_fixtures import scanner, synthetic_proc


def retention(root: Path) -> OutputRetention:
    """Use real reference policy with an isolated proc/sys/container inventory."""
    visibility = root / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    owner = OutputRetention(root=root, docker=[], environment={})
    owner.references = scanner(root=visibility, proc=proc, system=system, containers=[])
    owner.output.mkdir(parents=True)
    return owner


def attempt(owner: OutputRetention, *, release: str) -> tuple[Path, dict[str, object]]:
    """Produce tiny allowlisted payloads for the output-owner boundary only."""
    directory = owner.attempt()
    payload = directory / "packaging-tiny"
    payload.mkdir()
    for name in ("dependency.tar", "compiled.tar", "project.tar"):
        (payload / name).write_bytes(b"tiny owned payload")
    manifest: dict[str, object] = {
        "schema": 2,
        "status": "success",
        "image_id": "sha256:" + directory.name[-32:] * 2,
        "release": release,
        "cpu_variant": "generic" if release == "43.1" else "v3",
        "artifact": {"path": str((payload / "project.tar").relative_to(owner.root))},
        "composition": {
            "dependency_layer": str(
                (payload / "dependency.tar").relative_to(owner.root)
            ),
            "compiled_layer": str((payload / "compiled.tar").relative_to(owner.root)),
            "archives": [
                str((payload / name).relative_to(owner.root))
                for name in ("dependency.tar", "compiled.tar", "project.tar")
            ],
        },
    }
    return directory, manifest


def record(value: object) -> dict[str, object]:
    """Narrow an observed JSON object without hiding malformed fixture output."""
    assert isinstance(value, dict)
    assert all(isinstance(key, str) for key in value)
    return {str(key): item for key, item in value.items()}


def payloads(report: dict[str, object]) -> dict[str, dict[str, object]]:
    """Read observed payload decisions through their actual report schema."""
    return {name: record(value) for name, value in record(report["payloads"]).items()}
