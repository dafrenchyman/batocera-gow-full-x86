"""Independent public visibility, exact pull and recoverable failure proof."""

import shlex
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.authentication import anonymous_credentials
from batocera_gow.host.publication.commands import DeliveryError
from batocera_gow.host.publication.policy import (
    STOCK_BASE_REPOSITORY,
    validate_base_receipt,
    validate_receipt,
)
from batocera_gow.host.publication.source import base_preflight
from batocera_gow.host.publication.stock.operation import StockPublisher
from batocera_gow.host.remote_payload.json_data import decode, record, sequence
from batocera_gow.runtime.selection import profile_selection

from .fixtures import ProcessRegistry, save


def test_public_base_receipt_requires_distinct_visibility_and_anonymous_exact_pull(
    base_input: tuple[ProjectPaths, Path, Path],
) -> None:
    """Owned process proof models public reuse, not a real GHCR publication."""
    paths, selected, state = base_input
    publisher = StockPublisher(
        paths=paths, output=selected.parent, runner=ProcessRegistry(state)
    )
    uploaded = publisher.publish_stock_base(selected=selected)
    assert uploaded["status"] == "awaiting-public-verification"
    with pytest.raises(ValueError, match="complete public"):
        validate_base_receipt(uploaded)
    environment = {"DOCKER": "docker", "DOCKER_AUTH_CONFIG": "must-not-propagate"}
    with anonymous_credentials(paths, environment) as anonymous:
        assert "DOCKER_AUTH_CONFIG" not in anonymous
        directory = Path(shlex.split(anonymous["DOCKER"])[-1])
        assert not (directory / "config.json").exists()
        receipt = publisher.publish_stock_base(
            selected=selected,
            anonymous_runner=ProcessRegistry(state, directory),
        )
        assert validate_base_receipt(receipt) == receipt
        source = record(receipt["source"])
        assert source["exact_binary_revision_known"] is False
        assert source["availability"] == "directions-only-not-downloaded"
        for availability in (None, "downloaded"):
            claimed = {
                **receipt,
                "source": {**source, "availability": availability},
            }
            with pytest.raises(ValueError, match="complete public"):
                validate_base_receipt(claimed)
        with pytest.raises(ValueError, match="missing or obsolete"):
            validate_receipt(receipt, committed_only=True)
    assert not directory.exists()
    model = record(decode(state.read_text(encoding="utf-8")))
    pushes = [
        sequence(call)[-1]
        for call in sequence(model["calls"])
        if sequence(call)[0] == "push"
    ]
    assert len(pushes) == 1
    assert str(pushes[0]).startswith(STOCK_BASE_REPOSITORY + ":batocera-v")
    assert receipt["aliases"] == []
    assert model["anonymous_paths"]
    assert environment["DOCKER_AUTH_CONFIG"] == "must-not-propagate"


@pytest.mark.parametrize(
    "damage",
    ["private", "collision", "oversized-remote", "lost-push", "inspection-config"],
)
def test_publication_failures_keep_recovery_without_public_success(
    base_input: tuple[ProjectPaths, Path, Path],
    damage: str,
) -> None:
    """Private visibility, immutable collisions and uncertain writes cannot pass."""
    paths, selected, state = base_input
    plan = base_preflight(paths=paths, selected=selected)
    base = record(plan["producer"])
    selection = profile_selection(
        "batocera-v43.1-generic"
        if record(base["selection"])["release"] == "43.1"
        else "batocera-v44-v3"
    )
    immutable = (
        STOCK_BASE_REPOSITORY + ":" + selection.immutable_tag(str(base["build_id"]))
    )
    model = record(decode(state.read_text(encoding="utf-8")))
    if damage == "private":
        model["package_metadata"] = {
            **record(model["package_metadata"]),
            "visibility": "private",
        }
    elif damage == "collision":
        model["registry"] = {immutable: "sha256:" + "f" * 64}
        model["images"] = {**record(model["images"]), immutable: "sha256:" + "e" * 64}
    elif damage == "oversized-remote":
        model["base_registry_manifest"] = {
            **record(model["base_registry_manifest"]),
            "layers": [{"digest": "sha256:" + "d" * 64, "size": 9_000_000_001}],
        }
    elif damage == "inspection-config":
        configuration = record(model["base_configuration"])
        configuration["config"] = {**record(configuration["config"]), "User": "1000"}
        model["base_configuration"] = configuration
    else:
        model["fail_push"] = immutable
        model["mutate_failed_push"] = True
    save(state, model)
    publisher = StockPublisher(
        paths=paths, output=selected.parent, runner=ProcessRegistry(state)
    )
    with pytest.raises(DeliveryError):
        publisher.publish_stock_base(
            selected=selected, anonymous_runner=ProcessRegistry(state)
        )
    receipt = record(
        decode(
            (selected.parent / "base-publication-manifest.json").read_text(
                encoding="utf-8"
            )
        )
    )
    assert receipt["status"] == "failed"
    expected_stage = {
        "private": "public-visibility",
        "collision": immutable,
        "oversized-remote": "registry-binding",
        "lost-push": immutable,
        "inspection-config": "selected-base",
    }[damage]
    assert receipt["failed_stage"] == expected_stage
    assert receipt["immutable_reference"] == immutable
    with pytest.raises(ValueError, match="missing or obsolete"):
        validate_base_receipt(receipt)
    if damage == "lost-push":
        settled = record(decode(state.read_text(encoding="utf-8")))
        assert immutable in record(settled["registry"])
        assert receipt["immutable_status"] == "push-unknown"


def test_source_freshness_change_after_push_refuses_before_registry_pull(
    base_input: tuple[ProjectPaths, Path, Path],
) -> None:
    """A successful immutable upload cannot bypass fresh source admission."""
    paths, selected, state = base_input
    process = ProcessRegistry(state)

    def changed_directions(
        args: Sequence[str],
        *,
        stdin: str | None = None,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        completed = process(args=args, stdin=stdin, check=check)
        if list(args[:2]) == ["docker", "push"]:
            (paths.root / "SOURCE.md").write_text(
                "Changed recipient directions.\n", encoding="utf-8"
            )
        return completed

    publisher = StockPublisher(
        paths=paths, output=selected.parent, runner=changed_directions
    )
    with pytest.raises(DeliveryError, match="registry-binding"):
        publisher.publish_stock_base(selected=selected)
    model = record(decode(state.read_text(encoding="utf-8")))
    calls = [sequence(call) for call in sequence(model["calls"])]
    assert any(call[0] == "push" for call in calls)
    assert not any(call[0] == "pull" for call in calls)
    receipt = record(
        decode(
            (selected.parent / "base-publication-manifest.json").read_text(
                encoding="utf-8"
            )
        )
    )
    assert receipt["failed_stage"] == "registry-binding"
    assert receipt["digest"] == "sha256:" + "c" * 64
    assert receipt["status"] == "failed"
