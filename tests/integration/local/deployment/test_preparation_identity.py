"""Test preparation identity."""

import json
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.deployment.operation import Remote
from batocera_gow.host.publication.commands import DeliveryError
from batocera_gow.host.remote_payload.deployment import operation, process
from batocera_gow.host.remote_payload.json_data import Json, decode, record
from batocera_gow.runtime.emulators.media.roots import ContentRoots
from tests.integration.local.deployment.operation_fixtures import local_size
from tests.integration.local.native.observations.protocol_fixtures import (
    IMAGE,
    ProcessTranscript,
)
from tests.integration.local.native.operations.image_fixtures import image_observation
from tests.integration.local.publication.receipts import (
    publication_build,
    publication_receipt,
)


@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "immutable-digest",
        "image-config",
        "receipt-release",
        "request-revision",
        "latest-disposition",
        "input-label",
        "worktree",
    ],
)
def test_actual_prepare_producer_consumes_matching_immutable_after_latest_advances(
    deployment: tuple[operation.Deployment, dict[str, Json], ProcessTranscript],
    tmp_path: Path,
    damage: str,
) -> None:
    """The real producer/consumer pair agrees without looking up mutable aliases."""
    service, _request, boundary = deployment
    repository = "ghcr.io/dafrenchyman/batocera-gow-full-x86"
    published = repository + "@sha256:" + "c" * 64
    immutable = repository + ":batocera-v43.1-generic-build-" + "6" * 32
    receipt = publication_receipt(
        revision="d" * 40, image=IMAGE, digest="sha256:" + "c" * 64
    )
    host = tmp_path / "host"
    (host / ".git").mkdir(parents=True)
    output = host / "output/gow-full-x86"
    output.mkdir(parents=True)
    (output / "build-manifest.json").write_text(
        json.dumps(publication_build(receipt)), encoding="utf-8"
    )
    (output / "publication-manifest.json").write_text(
        json.dumps(receipt), encoding="utf-8"
    )
    boundary.docker("pull", immutable, privileged=True)
    boundary.docker(
        "image",
        "inspect",
        immutable,
        output=[
            {
                "Id": IMAGE if damage != "image-config" else "sha256:" + "f" * 64,
                "RepoDigests": [
                    published
                    if damage != "immutable-digest"
                    else repository + "@sha256:" + "f" * 64
                ],
            }
        ],
        privileged=True,
    )
    boundary.docker("pull", published, privileged=True)
    observation = image_observation()
    labels = record(record(observation["Config"])["Labels"])
    labels.update(
        {
            "io.gow.full-x86.input.sha256": "4" * 64,
            "io.gow.full-x86.input.md5": "5" * 32,
            "io.gow.full-x86.build-id": "6" * 32,
        }
    )
    if damage == "input-label":
        labels["io.gow.full-x86.input.sha256"] = "f" * 64
    observation["Config"] = {**record(observation["Config"]), "Labels": labels}
    boundary.docker(
        "image", "inspect", published, output=[observation], privileged=True
    )
    boundary.docker(
        "run",
        "--rm",
        "--network",
        "none",
        "--entrypoint",
        "/opt/gow-full-x86/check-runtime.sh",
        published,
        privileged=True,
    )

    def transport(request: dict[str, Json]) -> dict[str, Json]:
        if damage == "receipt-release":
            request["publication"] = {**record(request["publication"]), "release": "44"}
        elif damage == "request-revision":
            request["adapter_revision"] = "e" * 40
        elif damage == "latest-disposition":
            request["publication"] = {
                **record(request["publication"]),
                "latest_disposition": "updated",
            }
        elif damage == "worktree":
            request["publication"] = {
                **record(request["publication"]),
                "source_kind": "worktree",
                "build_id": "6" * 32,
                "adapter_revision": "worktree",
            }
        return service.dispatch(request)

    producer = Remote(
        transport=transport,
        paths=ProjectPaths(host),
        runner=local_size,
        content_roots=ContentRoots("/fixture/roms", "/fixture/bios"),
    )
    if damage == "none":
        producer.prepare()
        marker = record(
            decode((service.root / "deployment.json").read_text(encoding="utf-8"))
        )
        assert marker["prepared_image"] == published
        assert marker["image_id"] == IMAGE
        assert (output / "remote-preparation.json").is_file()
    else:
        with pytest.raises((process.RemoteError, DeliveryError)):
            producer.prepare()
        assert not (output / "remote-preparation.json").exists()
        if service.root.exists():
            marker = record(
                decode((service.root / "deployment.json").read_text(encoding="utf-8"))
            )
            assert "prepared_image" not in marker
    assert not any(call[0][-1] == repository + ":latest" for call in boundary.calls)
    assert not service.home.exists()
