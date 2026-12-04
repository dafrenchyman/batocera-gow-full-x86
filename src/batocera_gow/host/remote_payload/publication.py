"""Release alias policy and one receipt contract for host and shipped consumers."""

import re
from collections.abc import Mapping

from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json, record, sequence, text

PUBLICATION_SCHEMA = 2


def fingerprint(value: object, *, prefixed: bool = False) -> str:
    """Require a full SHA256, optionally with its image/manifest prefix."""
    result = text(value)
    if not re.fullmatch(("sha256:" if prefixed else "") + "[0-9a-f]{64}", result):
        message = "Missing or invalid publication fingerprint"
        raise ValueError(message)
    return result


def release_policy(value: object) -> dict[str, Json]:
    """Validate explicit ordered releases and each release's default variant.

    The last release is current. Ordering is operator policy, not a numeric or
    publication-time guess. Unknown published releases refuse stale policy.
    """
    policy = record(value)
    releases = sequence(policy.get("releases"))
    seen: set[str] = set()
    if not releases or not set(policy) <= {"releases", "published_defaults"}:
        message = "Publication policy requires ordered releases"
        raise ValueError(message)
    for raw in releases:
        entry = record(raw)
        release = text(entry.get("release"))
        variant = text(entry.get("default_variant"))
        if (
            set(entry) != {"release", "default_variant"}
            or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", release)
            or variant not in {"generic", "v3"}
            or release in seen
        ):
            message = "Ambiguous release/default-variant publication policy"
            raise ValueError(message)
        seen.add(release)
    digests: set[str] = set()
    for raw in sequence(policy.get("published_defaults", [])):
        baseline = record(raw)
        digest = fingerprint(baseline.get("digest"), prefixed=True)
        fingerprint(baseline.get("image_id"), prefixed=True)
        fingerprint(baseline.get("input_sha256"))
        if (
            digest in digests
            or baseline.get("release") != "43.1"
            or baseline.get("release") not in seen
            or baseline.get("cpu_variant") != "generic"
            or baseline.get("display_backend") != "xwayland-openbox"
            or set(baseline)
            != {
                "digest",
                "image_id",
                "input_sha256",
                "release",
                "cpu_variant",
                "display_backend",
            }
        ):
            message = "Ambiguous digest-bound published-default attestation"
            raise ValueError(message)
        digests.add(digest)
    return policy


def alias_plan(candidate: Mapping[str, Json], policy_value: object) -> list[str]:
    """Derive eligible aliases without enabling additional runtime selections."""
    policy = release_policy(policy_value)
    releases = [record(item) for item in sequence(policy["releases"])]
    release, variant = (
        text(candidate.get("release")),
        text(candidate.get("cpu_variant")),
    )
    matches = [entry for entry in releases if entry["release"] == release]
    if len(matches) != 1 or variant not in {"generic", "v3"}:
        message = "Candidate release/variant is not covered by publication policy"
        raise ValueError(message)
    prefix = REPOSITORY + ":batocera-v" + release
    aliases = [] if release == "43.1" else [prefix + "-" + variant]
    if variant == matches[0]["default_variant"]:
        aliases.append(prefix)
        # Historical43.1 maintenance never promotes the global default.
        if release != "43.1" and release == releases[-1]["release"]:
            aliases.append(REPOSITORY + ":latest")
    elif release == "43.1":
        message = "Historical43.1 has only its generic release alias"
        raise ValueError(message)
    return aliases


def _modern_source(labels: dict[str, Json], revision: str) -> None:
    """Require agreeing source labels and an immutable build identity."""
    kind = "worktree" if revision == "worktree" else "git"
    if labels.get("io.gow.full-x86.source.kind") != kind or not re.fullmatch(
        "[0-9a-f]{32}", text(labels.get("io.gow.full-x86.build-id"))
    ):
        message = "Published default source kind or build identity is invalid"
        raise ValueError(message)


def published_metadata(
    *, labels: dict[str, Json], image_id: str, digest: str, policy_value: object
) -> dict[str, Json]:
    """Bind observed config labels to explicit exact-image policy attestations.

    An exact digest/config-bound attestation can supply fields absent from the
    accepted historical seed. It never overrides a present conflicting label,
    admits an unknown image, converts old receipts or authorizes runtime support.
    """
    policy = release_policy(policy_value)
    fields = {
        "release": "org.opencontainers.image.version",
        "cpu_variant": "io.gow.full-x86.cpu-variant",
        "display_backend": "io.gow.full-x86.display-backend",
        "adapter_revision": "org.opencontainers.image.revision",
        "input_sha256": "io.gow.full-x86.input.sha256",
    }
    baselines = [
        record(item)
        for item in sequence(policy.get("published_defaults", []))
        if record(item).get("digest") == digest
    ]
    baseline = baselines[0] if baselines else {}
    if baseline and baseline.get("image_id") != image_id:
        message = "Published image config disagrees with exact policy attestation"
        raise ValueError(message)
    observed: dict[str, Json] = {"digest": digest, "image_id": image_id}
    for key, label in fields.items():
        if baseline and key == "adapter_revision":
            observed[key] = "worktree"
            continue
        actual = labels.get(label)
        expected = baseline.get(key)
        if label in labels and expected is not None and actual != expected:
            message = "Published image metadata disagrees with exact policy attestation"
            raise ValueError(message)
        observed[key] = actual if label in labels else expected
    if not baseline and any(labels.get(label) is None for label in fields.values()):
        message = "Published image source/input metadata is missing or disagrees"
        raise ValueError(message)
    fingerprint(observed["input_sha256"])
    if not baseline:
        _modern_source(labels, text(observed["adapter_revision"]))
    return validate_published_default(observed, policy)


def validate_published_default(value: object, policy_value: object) -> dict[str, Json]:
    """Refuse unknown releases, nondefault latest variants and stale local policy."""
    published = record(value)
    fingerprint(published.get("digest"), prefixed=True)
    fingerprint(published.get("image_id"), prefixed=True)
    fingerprint(published.get("input_sha256"))
    if not text(published.get("display_backend")) or not re.fullmatch(
        r"(?:[0-9a-f]{40}|worktree)",
        text(published.get("adapter_revision")),
    ):
        message = "Published default source/display metadata is missing or invalid"
        raise ValueError(message)
    releases = [
        record(item) for item in sequence(release_policy(policy_value)["releases"])
    ]
    matches = [
        entry for entry in releases if entry["release"] == published.get("release")
    ]
    if len(matches) != 1 or matches[0]["default_variant"] != published.get(
        "cpu_variant"
    ):
        message = (
            "Published latest metadata is ambiguous or publication policy is stale"
        )
        raise ValueError(message)
    return published


def provenance(value: Mapping[str, Json]) -> None:
    """Validate source metadata, immutable build identity and official stock input."""
    kind, revision = value.get("source_kind"), text(value.get("adapter_revision"))
    valid = (kind == "git" and bool(re.fullmatch("[0-9a-f]{40}", revision))) or (
        kind == "worktree" and revision == "worktree"
    )
    if not valid or not re.fullmatch("[0-9a-f]{32}", text(value.get("build_id"))):
        message = "Publication source provenance disagrees"
        raise ValueError(message)
    fingerprint(value.get("input_sha256"))
    if not re.fullmatch("[0-9a-f]{32}", text(value.get("input_md5"))):
        message = "Missing or invalid stock input MD5"
        raise ValueError(message)
    fingerprint(value.get("image_id"), prefixed=True)


def validate_receipt(value: object, *, committed_only: bool = False) -> dict[str, Json]:
    """Require a complete, internally agreeing publication without mutable lookups.

    Failed/in-progress receipts retain recovery evidence but never authorize
    preparation. Worktree publication does not authorize committed-only delivery.
    """
    receipt = record(value)
    required = {
        "schema",
        "status",
        "release",
        "cpu_variant",
        "display_backend",
        "adapter_revision",
        "source_kind",
        "build_id",
        "input_sha256",
        "input_md5",
        "image_id",
        "immutable_reference",
        "digest",
        "immutable_status",
        "policy",
        "published_default",
        "aliases",
        "latest_disposition",
        "failed_stage",
    }
    if set(receipt) != required:
        message = "Publication receipt has missing or obsolete fields"
        raise ValueError(message)
    provenance(receipt)
    if committed_only and receipt.get("source_kind") != "git":
        message = "Published deployment requires committed source"
        raise ValueError(message)
    release, variant = text(receipt.get("release")), text(receipt.get("cpu_variant"))
    backend = text(receipt.get("display_backend"))
    if not backend:
        message = "Missing publication display selection"
        raise ValueError(message)
    immutable = (
        f"{REPOSITORY}:batocera-v{release}-{variant}-build-{receipt['build_id']}"
    )
    digest = fingerprint(receipt.get("digest"), prefixed=True)
    policy = release_policy(receipt.get("policy"))
    validate_published_default(receipt.get("published_default"), policy)
    aliases = alias_plan(receipt, policy)
    stages = sequence(receipt.get("aliases"))
    expected: list[Json] = [
        {"reference": reference, "status": "verified", "digest": digest}
        for reference in aliases
    ]
    latest = "updated" if REPOSITORY + ":latest" in aliases else "untouched"
    if (
        receipt.get("schema") != PUBLICATION_SCHEMA
        or type(receipt.get("schema")) is not int
        or receipt.get("status") != "success"
        or receipt.get("immutable_reference") != immutable
        or receipt.get("immutable_status") not in {"published", "reused"}
        or stages != expected
        or receipt.get("latest_disposition") != latest
        or receipt.get("failed_stage") is not None
    ):
        message = "A verified complete publication manifest is required"
        raise ValueError(message)
    return receipt
