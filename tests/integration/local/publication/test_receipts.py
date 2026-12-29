"""Preserve selected application publication receipts behavior."""

import json
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication import commands, operation, records
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json, record
from tests.integration.local.publication.registry_fixtures import (
    DIGEST,
    LATEST,
    RegistryFixture,
    write_build,
)


@pytest.mark.parametrize("persistent", [False, True])
def test_receipt_write_failure_clears_both_selected_success_destinations(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
    monkeypatch: pytest.MonkeyPatch,
    *,
    persistent: bool,
) -> None:
    """A late write error cannot leave a success receipt authorizing delivery."""
    publisher, registry, output = publication
    retained = output / "attempt-selected44"
    retained.mkdir()
    manifest = write_build(
        root=publisher.paths.root,
        output=retained,
        registry=registry,
        profile="batocera-v44-v3",
    )
    manifest["evidence_root"] = str(retained.relative_to(publisher.paths.root))
    for directory in (output, retained):
        (directory / "build-manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
    selected = operation.Publisher(
        paths=publisher.paths, output=retained, runner=registry
    )
    assert selected.publish() is not None
    canonical_receipt = output / "publication-manifest.json"
    retained_receipt = retained / "publication-manifest.json"
    original = records.atomic_json
    failure_seen = False

    def failed_write(paths: ProjectPaths, path: Path, value: Json) -> None:
        nonlocal failure_seen
        if path == canonical_receipt and (
            record(value)["status"] == "success" or (persistent and failure_seen)
        ):
            failure_seen = True
            message = "owned receipt storage unavailable"
            raise OSError(message)
        original(paths, path, value)

    monkeypatch.setattr(records, "atomic_json", failed_write)
    with pytest.raises(commands.DeliveryError):
        selected.publish()
    assert failure_seen
    assert registry.registry[LATEST] == DIGEST
    for path in (canonical_receipt, retained_receipt):
        if persistent:
            assert not path.exists()
        else:
            receipt = records.read_json(path)
            assert receipt["status"] == "failed"
            assert receipt["failed_stage"] == "receipt"
            assert receipt["latest_disposition"] == "updated"


def test_retained_publication_survives_canonical_other_release_and_failure(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
) -> None:
    """An exact44 selection cannot mutate another release's canonical evidence."""
    publisher, registry, output = publication
    canonical_build = records.read_json(output / "build-manifest.json")
    canonical_build["image_id"] = "sha256:" + "7" * 64
    (output / "build-manifest.json").write_text(
        json.dumps(canonical_build), encoding="utf-8"
    )
    retained = output / "attempt-selected44"
    retained.mkdir()
    manifest = write_build(
        root=publisher.paths.root,
        output=retained,
        registry=registry,
        profile="batocera-v44-v3",
    )
    manifest["evidence_root"] = str(retained.relative_to(publisher.paths.root))
    (retained / "build-manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    canonical = output / "publication-manifest.json"
    canonical.write_text(
        '{"status":"success","image_id":"other-image"}', encoding="utf-8"
    )
    previous = canonical.read_bytes()
    publisher.output = retained
    first = publisher.publish()
    assert first is not None
    assert first["release"] == "44"
    assert canonical.read_bytes() == previous
    registry.fail_push = REPOSITORY + ":batocera-v44"
    with pytest.raises(commands.DeliveryError):
        publisher.publish()
    assert (
        records.read_json(retained / "publication-manifest.json")["status"] == "failed"
    )
    assert canonical.read_bytes() == previous
