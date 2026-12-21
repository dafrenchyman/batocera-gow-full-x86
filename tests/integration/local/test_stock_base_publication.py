"""Public stock-base plans and registry receipts through owned local processes."""

import gzip
import hashlib
import json
import os
import shlex
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from batocera_gow.host import publish, stock_resume
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.ghcr_inputs import LAYER_MEDIA_TYPE, Blob, ExactBase, admit_base
from batocera_gow.host.ghcr_resume import ResumeAttempt, ResumeError, UploadPolicy
from batocera_gow.host.ghcr_wire import Response, RunClock
from batocera_gow.host.publish import DeliveryError, Publisher, SystemRunner
from batocera_gow.host.registry_auth import anonymous_credentials
from batocera_gow.host.remote_payload.json_data import Json, decode, record, sequence
from batocera_gow.host.remote_payload.publication import (
    STOCK_BASE_REPOSITORY,
    validate_base_receipt,
    validate_receipt,
)
from batocera_gow.host.source_publish import base_preflight, source_preflight
from batocera_gow.host.stock_resume import COMMIT_SLOT_DIRECTORY, RESUMABLE_RECEIPT
from batocera_gow.runtime.selection import profile_selection


class ProcessRegistry:
    """Run the maintained remote model, never Docker, GitHub or a real registry."""

    def __init__(self, state: Path, config: Path | None = None) -> None:
        """Borrow one model and optional genuinely empty anonymous config directory."""
        self.state = state
        self.config = config

    def __call__(
        self,
        args: Sequence[str],
        *,
        stdin: str | None = None,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        """Exercise real argv/JSON/process boundaries with modeled remote state."""
        arguments = list(args) if args[0] == "gh" else list(args[1:])
        if self.config is not None and args[0] == "docker":
            arguments = ["--config", str(self.config), *arguments]
        fixture = Path(__file__).with_name("publication_process_fixture.py")
        result = subprocess.run(  # noqa: S603
            [sys.executable, str(fixture), str(self.state), *arguments],
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        if check and result.returncode:
            message = "Owned registry model refused operation"
            raise DeliveryError(message)
        return result


def save(path: Path, value: Json) -> None:
    """Write tiny independent producer/registry data for this fixture only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


@pytest.fixture(params=["batocera-v43.1-generic", "batocera-v44-v3"])
def base_input(
    tmp_path: Path, request: pytest.FixtureRequest
) -> tuple[ProjectPaths, Path, Path]:
    """Supply exact stock-only config, original proof and physical files."""
    (tmp_path / ".git").mkdir()
    selection = profile_selection(str(request.param))
    build_id = "8" * 32
    generation = (
        tmp_path
        / "output/gow-full-x86/stock-bases"
        / selection.profile
        / ("build-" + build_id)
    )
    layer = generation / "layers/stock.tar"
    layer.parent.mkdir(parents=True)
    layer.write_bytes(b"owned physical stock layer")
    diffid = "sha256:" + hashlib.sha256(layer.read_bytes()).hexdigest()
    labels: dict[str, Json] = {
        "org.opencontainers.image.source": "https://github.com/dafrenchyman/batocera-gow-full-x86",
        "io.gow.full-x86.role": "stock-base",
        "io.gow.full-x86.base-format": "2",
        "io.gow.full-x86.build-id": build_id,
        "org.opencontainers.image.version": selection.release,
        "io.gow.full-x86.input.sha256": "4" * 64,
        "io.gow.full-x86.input.md5": "5" * 32,
    }
    configuration: dict[str, Json] = {
        "architecture": "amd64",
        "os": "linux",
        "config": {
            "User": "0",
            "WorkingDir": "/",
            "Env": [
                "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
            ],
            "Entrypoint": [],
            "Cmd": [],
            "Labels": labels,
        },
        "rootfs": {"type": "layers", "diff_ids": [diffid]},
    }
    encoded = json.dumps(configuration, sort_keys=True, separators=(",", ":")).encode()
    image = "sha256:" + hashlib.sha256(encoded).hexdigest()
    verification = generation / "verification/inventory-verification.json"
    save(
        verification,
        {
            "image": image,
            "layers": [diffid],
            "share_verified": True,
            "verified_stock_paths": 1,
        },
    )
    verification.with_name("image-config.json").write_bytes(encoded)
    stock = generation / "stock-manifest.json"
    save(stock, {"schema": 2, "entries": {"/NOTICE": {"type": 32768, "size": 12}}})
    assembly = generation / "assembly-manifest.json"
    save(
        assembly,
        {
            **selection.record(),
            "input_sha256": "4" * 64,
            "input_md5": "5" * 32,
        },
    )
    share = generation / "share-manifest.json"
    save(share, {"schema": 2, "entries": {"/": {"type": 16384}}})
    base: dict[str, Json] = {
        "schema": 1,
        "role": "stock-base",
        "build_id": build_id,
        "assembly_format": 2,
        "inventory_schema": 2,
        "selection": record(selection.record()),
        "input_sha256": "4" * 64,
        "input_md5": "5" * 32,
        "image_id": image,
        "layers": [diffid],
        "local_image": "batocera-gow-stock-base:" + selection.immutable_tag(build_id),
        "verification": str(verification.relative_to(tmp_path)),
        "stock": str(stock.relative_to(tmp_path)),
        "assembly": str(assembly.relative_to(tmp_path)),
        "share": str(share.relative_to(tmp_path)),
        "physical_layers": [
            {"path": str(layer.relative_to(tmp_path)), "bytes": layer.stat().st_size}
        ],
        "physical_layer_limit_bytes": 9_000_000_000,
    }
    selected = generation / "base-verification.json"
    save(selected, base)
    release_file = (
        "release.json" if selection.release == "43.1" else "release-v44-v3.json"
    )
    save(
        tmp_path / "build-assets" / release_file,
        {
            **selection.record(),
            "compressed_sha256": "4" * 64,
            "compressed_md5": "5" * 32,
        },
    )
    (tmp_path / "SOURCE.md").write_text(
        "Recipient source and build directions.\n", encoding="utf-8"
    )
    save(
        tmp_path / "build-assets/publication-sources.json",
        {
            "schema": 1,
            "selections": {
                selection.profile: {
                    "input_sha256": "4" * 64,
                    "recipient_directions": "SOURCE.md",
                    "source_tree": "https://example.invalid/source",
                    "build_directions": "https://example.invalid/build",
                    "exact_binary_revision_known": False,
                    "preserved_notices": ["/NOTICE"],
                }
            },
        },
    )
    state = tmp_path / "remote-model.json"
    save(
        state,
        {
            "registry": {},
            "images": {image: image},
            "calls": [],
            "digest": "sha256:" + "c" * 64,
            "base_configuration": configuration,
            "base_registry_manifest": {
                "schemaVersion": 2,
                "config": {"digest": image},
                "layers": [{"digest": "sha256:" + "d" * 64, "size": 42}],
            },
            "allow_anonymous": True,
            "package_metadata": {
                "name": "batocera-gow-stock-base",
                "package_type": "container",
                "visibility": "public",
            },
        },
    )
    return ProjectPaths(tmp_path), selected, state


def test_base_plan_is_read_only_and_preserves_original_stock_provenance(
    base_input: tuple[ProjectPaths, Path, Path],
) -> None:
    """Original stock-only proof needs no invented application Git/worktree identity."""
    paths, selected, state = base_input
    before = {
        path: path.read_bytes() for path in paths.root.rglob("*") if path.is_file()
    }
    publisher = Publisher(
        paths=paths, output=selected.parent, runner=ProcessRegistry(state)
    )
    plan = publisher.publish_stock_base(selected=selected, dry_run=True)
    assert plan["consumer_route"] == "verified-stock-base-build-input"
    assert plan["producer_source_metadata"] == "unavailable-original-stock-producer"
    assert plan["registry"] == "not-contacted"
    assert plan["public_visibility"] == "unverified"
    assert {
        path: path.read_bytes() for path in paths.root.rglob("*") if path.is_file()
    } == before


@pytest.mark.parametrize(
    "damage",
    [
        "role",
        "schema",
        "layers",
        "source",
        "notice",
        "directions",
        "physical",
        "config",
        "partial-provenance",
    ],
)
def test_invalid_base_refuses_before_registry_or_receipt_mutation(
    base_input: tuple[ProjectPaths, Path, Path],
    damage: str,
) -> None:
    """Actual producer/source/config/ordered-layer faults fail early, without pulls."""
    paths, selected, state = base_input
    base = record(decode(selected.read_text(encoding="utf-8")))
    if damage in {"role", "schema", "layers", "partial-provenance"}:
        faults: dict[str, tuple[str, Json]] = {
            "role": ("role", "application"),
            "schema": ("schema", 99),
            "layers": ("layers", ["sha256:" + "e" * 64]),
            "partial-provenance": ("source_kind", "worktree"),
        }
        field, value = faults[damage]
        base[field] = value
        save(selected, base)
    elif damage == "notice":
        save(
            paths.root / str(base["stock"]),
            {"schema": 2, "entries": {"/OTHER": {"type": 32768, "size": 12}}},
        )
    elif damage == "directions":
        (paths.root / "SOURCE.md").unlink()
    elif damage == "source":
        (paths.root / "build-assets/publication-sources.json").unlink()
    elif damage == "physical":
        layer = record(sequence(base["physical_layers"])[0])
        (paths.root / str(layer["path"])).write_bytes(b"changed")
    else:
        (selected.parent / "verification/image-config.json").write_text(
            "{}", encoding="utf-8"
        )
    before = state.read_bytes()
    publisher = Publisher(
        paths=paths, output=selected.parent, runner=ProcessRegistry(state)
    )
    with pytest.raises((ValueError, TypeError, OSError)):
        publisher.publish_stock_base(selected=selected)
    assert state.read_bytes() == before
    assert not (selected.parent / "base-publication-manifest.json").exists()


def test_public_base_receipt_requires_distinct_visibility_and_anonymous_exact_pull(
    base_input: tuple[ProjectPaths, Path, Path],
) -> None:
    """Owned process proof models public reuse, not a real GHCR publication."""
    paths, selected, state = base_input
    publisher = Publisher(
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
    publisher = Publisher(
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


def test_installed_base_dry_run_cannot_authenticate_or_touch_registry(
    base_input: tuple[ProjectPaths, Path, Path],
) -> None:
    """The real CLI admits selected local records before any auth or remote effects."""
    paths, selected, state = base_input
    fixture = Path(__file__).with_name("publication_process_fixture.py")
    before = state.read_bytes()
    completed = subprocess.run(  # noqa: S603
        args=[
            sys.executable,
            "-m",
            "batocera_gow.host.publish",
            "--project-root",
            str(paths.root),
            "--stock-base-record",
            str(selected),
            "--github-auth",
            "--dry-run",
        ],
        env={
            **os.environ,
            "PATH": "",
            "DOCKER": shlex.join([sys.executable, str(fixture), str(state)]),
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert completed.returncode == 0, completed.stderr
    plan = record(decode(completed.stdout))
    assert str(plan["immutable_reference"]).startswith(
        STOCK_BASE_REPOSITORY + ":batocera-v"
    )
    assert plan["registry"] == "not-contacted"
    assert plan["upload_timeout_seconds"] == 600
    assert state.read_bytes() == before
    assert not (paths.root / "output/tmp").exists()


@pytest.mark.parametrize(
    ("selector", "error"),
    [
        ("--resumable-43", "only admits the pinned 43.1 stock base"),
        ("--resumable-44", "only admits the pinned 44/v3 stock base"),
    ],
)
def test_installed_resumable_refuses_other_build_before_credentials(
    base_input: tuple[ProjectPaths, Path, Path], selector: str, error: str
) -> None:
    """An opt-in dry run still rejects a different image before auth or allocation."""
    paths, selected, state = base_input
    before = state.read_bytes()
    completed = subprocess.run(  # noqa: S603
        args=[
            sys.executable,
            "-m",
            "batocera_gow.host.publish",
            "--project-root",
            str(paths.root),
            "--stock-base-record",
            str(selected),
            "--github-auth",
            "--dry-run",
            selector,
        ],
        env={**os.environ, "PATH": "", "DOCKER": "must-not-execute"},
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert completed.returncode == 1
    assert error in completed.stderr
    assert state.read_bytes() == before
    assert not (paths.root / "output/tmp").exists()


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
    """A read-only exact binding reaches the real Publisher's Docker proof gate."""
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
    publisher = Publisher(
        paths=paths, output=selected.parent, runner=ProcessRegistry(state_path)
    )
    v44 = directory == ".resumable-44"
    if v44:
        monkeypatch.setattr(stock_resume, "STOCK_44", exact)
        monkeypatch.setattr(publish, "STOCK_44", exact)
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

    publisher = Publisher(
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


@pytest.mark.parametrize("changed", [False, True])
def test_selected_dependency_recipe_must_match_its_declared_source_route(
    base_input: tuple[ProjectPaths, Path, Path],
    *,
    changed: bool,
) -> None:
    """Selected built recipe bytes, not today's checkout, identify dependency source."""
    paths, selected, _ = base_input
    base = record(decode(selected.read_text(encoding="utf-8")))
    selection = profile_selection(
        "batocera-v43.1-generic"
        if record(base["selection"])["release"] == "43.1"
        else "batocera-v44-v3"
    )
    policy_path = paths.root / "build-assets/publication-sources.json"
    policy = record(decode(policy_path.read_text(encoding="utf-8")))
    entries = record(policy["selections"])
    entry = record(entries[selection.profile])
    entry.update(
        dependency_directions="SOURCE.md",
        dependency_archive_url="https://example.invalid/selected-nixpkgs.tar.gz",
    )
    entries[selection.profile] = entry
    policy["selections"] = entries
    save(policy_path, policy)
    recipe = paths.root / "selected-bridge.nix"
    url = (
        "https://example.invalid/wrong-nixpkgs.tar.gz"
        if changed
        else "https://example.invalid/selected-nixpkgs.tar.gz"
    )
    recipe.write_text(
        'builtins.fetchTarball { url = "' + url + '"; }', encoding="utf-8"
    )
    stock = record(
        decode((paths.root / str(base["stock"])).read_text(encoding="utf-8"))
    )
    if changed:
        with pytest.raises(
            ValueError, match="Selected dependency source recipe disagrees"
        ):
            source_preflight(
                paths=paths,
                producer={**base, **record(selection.record()), "role": "application"},
                stock=stock,
                dependency_recipe=recipe,
            )
    else:
        result = source_preflight(
            paths=paths,
            producer={**base, **record(selection.record()), "role": "application"},
            stock=stock,
            dependency_recipe=recipe,
        )
        assert (
            result["dependency_archive_url"]
            == "https://example.invalid/selected-nixpkgs.tar.gz"
        )


def test_installed_base_upload_remains_nonpassing_without_public_verification(
    base_input: tuple[ProjectPaths, Path, Path],
) -> None:
    """Uploading an immutable version alone must not report public completion."""
    paths, selected, state = base_input
    fixture = Path(__file__).with_name("publication_process_fixture.py")
    completed = subprocess.run(  # noqa: S603
        args=[
            sys.executable,
            "-m",
            "batocera_gow.host.publish",
            "--project-root",
            str(paths.root),
            "--stock-base-record",
            str(selected),
            "--no-github-auth",
        ],
        env={
            **os.environ,
            "PATH": "",
            "DOCKER": shlex.join([sys.executable, str(fixture), str(state)]),
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert completed.returncode == 1, completed.stderr
    assert "awaiting-public-verification" in completed.stdout
    receipt = record(
        decode(
            (selected.parent / "base-publication-manifest.json").read_text(
                encoding="utf-8"
            )
        )
    )
    assert receipt["status"] == "awaiting-public-verification"
    with pytest.raises(ValueError, match="complete public"):
        validate_base_receipt(receipt)


@pytest.mark.parametrize(
    "launcher",
    [
        "direct",
        pytest.param(
            "sudo",
            marks=pytest.mark.skipif(
                os.environ.get("GOW_TEST_PUBLISH_SUDO") != "1" or os.geteuid() == 0,
                reason="Opt in as a nonroot user with existing passwordless sudo",
            ),
        ),
    ],
)
def test_push_deadline_settles_owned_clients_but_preserves_uncertain_receipt(
    base_input: tuple[ProjectPaths, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    launcher: str,
) -> None:
    """Only local client settlement is observed, even when the client ran as root."""
    paths, selected, state = base_input
    fixture = Path(__file__).with_name("publication_process_fixture.py")
    command = [sys.executable, str(fixture), str(state)]
    if launcher == "sudo":
        command[:0] = ["sudo", "-n"]
    model = record(decode(state.read_text(encoding="utf-8")))
    model["stall_push"] = True
    save(state, model)
    monkeypatch.setattr(publish, "PUSH_TIMEOUT_SECONDS", 6)
    runner = SystemRunner(paths, {**os.environ, "DOCKER": shlex.join(command)})
    publisher = Publisher(paths=paths, output=selected.parent, runner=runner)

    started = time.monotonic()
    with pytest.raises(DeliveryError, match=r"upload deadline.*effects unknown"):
        publisher.publish_stock_base(selected=selected, working_tree=False)
    assert time.monotonic() - started < 6
    model = record(decode(state.read_text(encoding="utf-8")))
    actors = record(model["stalled_push"])
    assert actors["uid"] == (0 if launcher == "sudo" else os.geteuid())
    for role in ("client", "descendant"):
        assert not Path(f"/proc/{actors[role]}").exists()
    calls = sequence(model["calls"])
    assert sequence(calls[-1])[0] == "push"
    assert sequence(calls[-1])[-1] in record(model["registry"])
    receipt = record(
        decode(
            (selected.parent / "base-publication-manifest.json").read_text(
                encoding="utf-8"
            )
        )
    )
    assert receipt["status"] == "failed"
    assert receipt["immutable_status"] == "push-unknown"
    assert receipt["digest"] is None
    failure = record(receipt["failure"])
    assert failure["client_cleanup_complete"] is True
    assert "upload deadline" in str(failure["detail"])
