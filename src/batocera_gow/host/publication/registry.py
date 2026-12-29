"""Immutable registry binding and verified published-default observations."""

import re
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.commands import CommandRunner, DeliveryError
from batocera_gow.host.publication.policy import published_metadata
from batocera_gow.host.publication.records import save_receipt
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json, decode, record, text


def registry_digest(reference: str, runner: CommandRunner) -> str | None:
    """Resolve a manifest; only explicit absent-tag errors mean absence."""
    result = runner(
        ["docker", "manifest", "inspect", "--verbose", reference], check=False
    )
    if result.returncode:
        diagnostic = result.stderr.lower()
        absent = "manifest unknown" in diagnostic or "no such manifest" in diagnostic
        denied = any(
            marker in diagnostic
            for marker in (
                "unauthorized",
                "denied",
                "forbidden",
                "authentication",
                "authorization",
                "credential",
            )
        )
        if absent and not denied:
            return None
        message = (
            "cannot inspect registry manifest; check configured Docker credentials "
            "and registry access"
        )
        raise DeliveryError(message)
    try:
        digest = text(record(record(decode(result.stdout))["Descriptor"])["digest"])
    except (ValueError, KeyError, TypeError) as error:
        message = "registry returned no unambiguous manifest digest"
        raise DeliveryError(message) from error
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        message = "registry returned no unambiguous manifest digest"
        raise DeliveryError(message)
    return digest


def require_registry_digest(
    *, reference: str, expected: str, runner: CommandRunner
) -> None:
    """Refuse changed immutable selection through the shared registry reader."""
    if registry_digest(reference, runner) != expected:
        message = "Registry immutable manifest selection changed"
        raise DeliveryError(message)


def published_default(
    policy: dict[str, Json], runner: CommandRunner
) -> dict[str, Json]:
    """Inspect the config selected by latest's verified manifest before writes."""
    latest = REPOSITORY + ":latest"
    digest = registry_digest(latest, runner)
    if digest is None:
        message = "published latest is missing; explicit verified baseline required"
        raise DeliveryError(message)
    pinned = REPOSITORY + "@" + digest
    runner(["docker", "pull", pinned])
    image_id = runner(
        ["docker", "image", "inspect", "--format", "{{.Id}}", pinned]
    ).stdout.strip()
    labels = decode(
        runner(
            [
                "docker",
                "image",
                "inspect",
                "--format",
                "{{json .Config.Labels}}",
                pinned,
            ]
        ).stdout
    )
    published = published_metadata(
        labels={} if labels is None else record(labels),
        image_id=image_id,
        digest=digest,
        policy_value=policy,
    )
    if registry_digest(latest, runner) != digest:
        message = "published latest selection is missing or changed during inspection"
        raise DeliveryError(message)
    return published


def publish_immutable(
    *,
    paths: ProjectPaths,
    runner: CommandRunner,
    result: dict[str, Json],
    destinations: list[Path],
) -> None:
    """Reuse exact config or publish immutable, retaining uncertain stages."""
    immutable_ref, image_id = (
        text(result["immutable_reference"]),
        text(result["image_id"]),
    )
    existing = registry_digest(immutable_ref, runner)
    if existing:
        runner(["docker", "pull", immutable_ref])
        remote_id = runner(
            ["docker", "image", "inspect", "--format", "{{.Id}}", immutable_ref]
        ).stdout.strip()
        if remote_id != image_id or registry_digest(immutable_ref, runner) != existing:
            message = (
                "immutable source tag already contains a different image or changed"
            )
            raise DeliveryError(message)
        result.update(digest=existing, immutable_status="reused")
    else:
        runner(["docker", "tag", image_id, immutable_ref])
        result["immutable_status"] = "push-unknown"
        save_receipt(paths=paths, destinations=destinations, receipt=result)
        runner(["docker", "push", immutable_ref])
        result["immutable_status"] = "pushed"
        save_receipt(paths=paths, destinations=destinations, receipt=result)
        digest = registry_digest(immutable_ref, runner)
        if digest is None:
            message = "immutable push did not produce a readable registry manifest"
            raise DeliveryError(message)
        result.update(digest=digest, immutable_status="published")
    save_receipt(paths=paths, destinations=destinations, receipt=result)
