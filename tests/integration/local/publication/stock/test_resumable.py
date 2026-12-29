"""Guarded immutable binding without replacing historical stock receipts."""

import gzip
import hashlib
import shlex
from collections.abc import Mapping
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.authentication import anonymous_credentials
from batocera_gow.host.publication.ghcr.clock import RunClock
from batocera_gow.host.publication.ghcr.inputs import (
    LAYER_MEDIA_TYPE,
    Blob,
    ExactBase,
    admit_base,
)
from batocera_gow.host.publication.ghcr.protocol import ResumeError, UploadPolicy
from batocera_gow.host.publication.ghcr.responses import Response
from batocera_gow.host.publication.ghcr.resume import ResumeAttempt
from batocera_gow.host.publication.policy import (
    STOCK_BASE_REPOSITORY,
    validate_base_receipt,
)
from batocera_gow.host.publication.source import base_preflight
from batocera_gow.host.publication.stock import grant as stock_grant
from batocera_gow.host.publication.stock import operation as stock_operation
from batocera_gow.host.publication.stock import records as stock_records
from batocera_gow.host.publication.stock.operation import StockPublisher
from batocera_gow.host.publication.stock.records import (
    COMMIT_SLOT_DIRECTORY,
    RESUMABLE_RECEIPT,
)
from batocera_gow.host.remote_payload.json_data import decode, record, sequence

from .fixtures import ProcessRegistry, save


@pytest.mark.parametrize(
    ("directory", "receipt_name"),
    [
        ("private", RESUMABLE_RECEIPT),
        (COMMIT_SLOT_DIRECTORY, "base-resumable-commit-slot-manifest.json"),
        (".resumable-44", "base-resumable-44-publication-manifest.json"),
    ],
)
def test_resumable_publisher_keeps_historical_receipt_and_requires_digest_pull(
    base_input: tuple[ProjectPaths, Path, Path],
    directory: str,
    receipt_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A read-only exact binding reaches the real StockPublisher's Docker proof gate."""
    paths, selected, state_path = base_input
    plan = base_preflight(paths=paths, selected=selected)
    producer = record(plan["producer"])
    reference = str(plan["immutable_reference"])
    image = str(producer["image_id"])
    layer = paths.root / str(record(sequence(producer["physical_layers"])[0])["path"])
    gzip_bytes = gzip.compress(layer.read_bytes(), mtime=0)
    blob = Blob(
        digest="sha256:" + hashlib.sha256(gzip_bytes).hexdigest(),
        size=len(gzip_bytes),
        media_type=LAYER_MEDIA_TYPE,
    )
    exact = ExactBase(
        reference=reference, image=image, layers=(blob,), tar_names=(layer.name,)
    )
    prepared = admit_base(paths=paths, producer=producer, exact=exact)
    scratch = selected.parent / directory
    scratch.mkdir(mode=0o700)
    historical = selected.parent / "base-publication-manifest.json"
    historical.write_bytes(b"retained historical push-unknown receipt")
    pinned = STOCK_BASE_REPOSITORY + "@" + prepared.digest
    model = record(decode(state_path.read_text(encoding="utf-8")))
    model.update(
        registry={reference: prepared.digest},
        images={image: image, pinned: image, str(producer["local_image"]): image},
        base_registry_manifest=decode(prepared.manifest.decode()),
    )
    save(state_path, model)
    publisher = StockPublisher(
        paths=paths, output=selected.parent, runner=ProcessRegistry(state_path)
    )
    v44 = directory == ".resumable-44"
    if v44:
        for owner in (stock_records, stock_operation, stock_grant):
            monkeypatch.setattr(owner, "STOCK_44", exact)
        with pytest.raises(ResumeError, match="no verified immutable binding"):
            publisher.publish_stock_base(
                selected=selected, anonymous_runner=ProcessRegistry(state_path)
            )
        assert record(decode(state_path.read_text(encoding="utf-8")))["calls"] == []

    class ReadOnlyRegistry:
        """Supply exact target bytes but fail any write at the wire boundary."""

        def request(
            self,
            method: str,
            target: str,
            *,
            headers: Mapping[str, str],
            body: bytes,
            timeout: float,
        ) -> Response:
            assert not body
            assert headers["Authorization"] == "Bearer test"
            assert 0 < timeout <= 30
            name = target.rsplit("/", 1)[-1]
            if method == "HEAD":
                entry = {item.digest: item for item in prepared.descriptors}[name]
                return Response(
                    status=200,
                    headers={
                        "Docker-Content-Digest": entry.digest,
                        "Content-Length": str(entry.size),
                    },
                )
            assert method == "GET"
            if name in {reference.rsplit(":", 1)[-1], prepared.digest}:
                return Response(
                    status=200,
                    headers={"Docker-Content-Digest": prepared.digest},
                    body=prepared.manifest,
                )
            return Response(404, {})

    def no_sleep(_delay: float) -> None:
        pytest.fail("These read-only checks fit in their first window")

    attempt = ResumeAttempt(
        directory=scratch,
        reference=reference,
        prepared=prepared,
        clock=RunClock(started=1, now=lambda: 1, sleep=no_sleep),
        boot="fixture-boot",
        policy=UploadPolicy(
            range_bytes=8,
            ranged_commit=False,
            status_read=False,
            cancel=False,
            expected_missing=frozenset() if v44 else None,
        ),
        encoder=None,
        wire=ReadOnlyRegistry(),
        authorize=lambda _operation, _timeout: "test",
    )
    result = publisher.publish_stock_base(selected=selected, resumable=attempt)
    assert result["status"] == "awaiting-public-verification"
    assert result["immutable_status"] == "reused"
    assert result["digest"] == prepared.digest
    assert result["anonymous_exact_digest"] is None
    with pytest.raises(ValueError, match="complete public"):
        validate_base_receipt(result)
    assert historical.read_bytes() == b"retained historical push-unknown receipt"
    assert (selected.parent / receipt_name).is_file()
    if directory == COMMIT_SLOT_DIRECTORY:
        assert not (selected.parent / RESUMABLE_RECEIPT).exists()
    if v44:
        with anonymous_credentials(paths, {"DOCKER": "docker"}) as anonymous:
            config = Path(shlex.split(anonymous["DOCKER"])[-1])
            result = publisher.publish_stock_base(
                selected=selected, anonymous_runner=ProcessRegistry(state_path, config)
            )
        assert validate_base_receipt(result)["anonymous_exact_digest"] == pinned
    calls = sequence(record(decode(state_path.read_text()))["calls"])
    assert ["pull", pinned] in calls
    assert not any(sequence(call)[0] in {"push", "tag"} for call in calls)
