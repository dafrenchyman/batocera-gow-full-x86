"""Exact image cleanup policy against tiny retained records and target protocols."""

import copy
import errno
import json
import os
import stat
import uuid
from collections.abc import Mapping
from pathlib import Path

import pytest

from batocera_gow.host.cleanup_images import ImageCleanup
from batocera_gow.host.cleanup_target import (
    DockerResources,
    object_record,
    read_record,
    rows,
)
from batocera_gow.host.integration_recovery import reconcile_run
from batocera_gow.host.integration_results import RunContext
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_remote import NativeError
from batocera_gow.host.output_retention import OutputRetention, atomic_record
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json
from batocera_gow.host.remote_payload.json_data import record as json_record
from batocera_gow.host.remote_payload.publication import alias_plan, validate_receipt
from tests.integration.local.test_integration_recovery import FilesystemTransport
from tests.integration.local.test_output_references import scanner, synthetic_proc


class ImageStore:
    """A bounded daemon protocol fixture, not actual image qualification."""

    def __init__(self) -> None:
        """Start an empty isolated image/reference protocol."""
        self.images: dict[str, dict[str, object]] = {}
        self.containers: list[dict[str, object]] = []
        self.configured: dict[str, str] = {}
        self.complete = True
        self.failure = False
        self.intent: Path | None = None
        self.binding: dict[str, object] = {
            "docker_id": "isolated-daemon",
            "daemon_start": 1,
        }

    def observe(self) -> dict[str, object]:
        """Publish complete fixture observations, including a stable target lifetime."""
        return copy.deepcopy(
            {
                "complete": self.complete,
                "images": list(self.images.values()),
                "containers": self.containers,
                "configured_images": self.configured,
                "target_binding": self.binding,
            }
        )

    def remove(self, expected: Mapping[str, object]) -> dict[str, object]:
        """Require durable intent before simulating an ordinary daemon outcome."""
        assert self.intent is not None
        assert self.intent.is_file()
        identifier = str(expected["Id"])
        if self.failure:
            return {"status": "partial", "available": True}
        del self.images[identifier]
        return {"status": "retired", "available": False}


def image_build(
    root: Path, *, ordinal: str, selection: str = "44"
) -> dict[str, object]:
    """Make tiny original config/composition/preservation records, no fake pass run."""
    identifier = "sha256:" + ordinal * 64
    build_id = ordinal * 32
    directory = root / "output/gow-full-x86" / ("attempt-" + build_id)
    directory.mkdir(parents=True, mode=0o700)
    verification = directory / "verification-tiny"
    verification.mkdir(mode=0o700)
    layers = ["sha256:" + "e" * 64, "sha256:" + ordinal * 64]
    variant, backend = (
        ("v3", "stock-labwc") if selection == "44" else ("generic", "xwayland-openbox")
    )
    config: dict[str, object] = {
        "Cmd": ["/opt/gow-full-x86/frontend.sh"],
        "Entrypoint": [
            "/usr/bin/python3",
            "/opt/gow-full-x86/startup.py",
            "--",
            "/opt/gow-full-x86/entrypoint.sh",
        ],
        "Labels": {
            "org.opencontainers.image.source": "https://github.com/dafrenchyman/batocera-gow-full-x86",
            "org.opencontainers.image.revision": "worktree",
            "org.opencontainers.image.version": selection,
            "io.gow.full-x86.experimental": "true",
            "io.gow.full-x86.build-id": build_id,
            "io.gow.full-x86.source.kind": "worktree",
            "io.gow.full-x86.cpu-variant": variant,
            "io.gow.full-x86.display-backend": backend,
            "io.gow.full-x86.input.sha256": "1" * 64,
            "io.gow.full-x86.input.md5": "1" * 32,
        },
    }
    atomic_record(
        verification / "image-config.json",
        {
            "architecture": "amd64",
            "os": "linux",
            "config": config,
            "rootfs": {"type": "layers", "diff_ids": layers},
        },
    )
    proof = {
        "image": identifier,
        "configuration_verified": True,
        "protected_content_preserved": True,
        "layers": layers,
        "base_image": "sha256:" + "f" * 64,
    }
    atomic_record(verification / "inventory-verification.json", proof)
    manifest: dict[str, object] = {
        "schema": 2,
        "status": "success",
        "image_id": identifier,
        "build_id": build_id,
        "inventory_verified": True,
        "source_kind": "worktree",
        "adapter_revision": "worktree",
        "release": selection,
        "cpu_variant": variant,
        "display_backend": backend,
        "input_sha256": "1" * 64,
        "input_md5": "1" * 32,
        "local_image": "project:build-" + build_id,
        "evidence_root": str(directory.relative_to(root)),
        "preservation": {
            "image": identifier,
            "build_id": build_id,
            "report": "verification-tiny/inventory-verification.json",
            "result": proof,
        },
        "base": {"image_id": "sha256:" + "f" * 64, "layers": layers[:1]},
        "composition": {
            "layers": layers,
            "archives": [],
            "dependency_layer": str((directory / "dependency.tar").relative_to(root)),
            "compiled_layer": str((directory / "compiled.tar").relative_to(root)),
        },
    }
    atomic_record(directory / "build-manifest.json", manifest)
    indexes = root / "output/gow-full-x86/images"
    indexes.mkdir(exist_ok=True)
    atomic_record(indexes / (ordinal * 64 + ".json"), manifest)
    return manifest


def actual_image(root: Path, manifest: Mapping[str, object]) -> dict[str, object]:
    """Read the original tiny producer payload, not an actual Docker image."""
    directory = (
        root / str(manifest["evidence_root"])
        if "evidence_root" in manifest
        else (root / str(manifest["verification"])).parent.parent
    )
    verification = (
        directory / "verification-tiny"
        if "evidence_root" in manifest
        else directory / "verification"
    )
    configuration = read_record(verification / "image-config.json")
    return {
        "Id": manifest["image_id"],
        "Config": configuration["config"],
        "RootFS": {
            "Type": "layers",
            "Layers": object_record(configuration["rootfs"])["diff_ids"],
        },
        "Architecture": "amd64",
        "Os": "linux",
        "RepoTags": [manifest["local_image"]],
        "RepoDigests": [],
        "logical_size": 17,
    }


def image_cleanup(
    root: Path,
    store: ImageStore,
    *,
    history_root: Path | None = None,
    upload_image_id: str | None = None,
) -> ImageCleanup:
    """Supply isolated process/container visibility to the real cleanup policy."""
    output = OutputRetention(root=root, docker=[], environment={})
    visibility = root / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    output.references = scanner(
        root=visibility, proc=proc, system=system, containers=[]
    )
    return ImageCleanup(
        output=output,
        endpoint=store,
        history_root=history_root,
        upload_image_id=upload_image_id,
    )


def test_preview_keeps_current_and_apply_only_retires_obsolete_exact_owned_image(
    tmp_path: Path,
) -> None:
    """Preview is read-only and apply retains current image and original evidence."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    cleanup = image_cleanup(tmp_path, store)
    before = sorted(str(path) for path in tmp_path.rglob("*"))
    plan = cleanup.preview()
    assert [row["status"] for row in rows(plan["resources"])] == [
        "eligible",
        "protected",
    ]
    assert sorted(str(path) for path in tmp_path.rglob("*")) == before
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    result = cleanup.apply()
    assert result["status"] == "complete"
    assert str(old["image_id"]) not in store.images
    assert str(current["image_id"]) in store.images
    assert (tmp_path / str(old["evidence_root"]) / "build-manifest.json").exists()
    assert result["allocated_bytes_reclaimed"] is None


@pytest.mark.parametrize(
    "protection",
    [
        "stopped",
        "configuration",
        "foreign-tag",
        "layers",
        "required-recovery",
        "incomplete",
    ],
)
def test_references_and_unknown_originals_survive(
    tmp_path: Path, protection: str
) -> None:
    """Every actual reference or identity uncertainty prevents retirement."""
    manifest = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    image = actual_image(tmp_path, manifest)
    store.images[str(current["image_id"])] = actual_image(tmp_path, current)
    identifier = str(manifest["image_id"])
    store.images[identifier] = image
    if protection == "stopped":
        store.containers = [{"Image": identifier, "State": {"Running": False}}]
    elif protection == "configuration":
        store.configured = {"production": identifier}
    elif protection == "foreign-tag":
        image["RepoTags"] = ["other:operator-owned"]
    elif protection == "layers":
        image["RootFS"] = {"Type": "layers", "Layers": ["sha256:" + "c" * 64]}
    elif protection == "required-recovery":
        del store.images[str(current["image_id"])]
    else:
        store.complete = False
    cleanup = image_cleanup(tmp_path, store)
    if protection == "incomplete":
        with pytest.raises(ValueError, match="incomplete"):
            cleanup.apply()
    else:
        result = cleanup.apply()
        protected = next(
            row for row in rows(result["resources"]) if row["image"] == identifier
        )
        assert protected["status"] == "protected"
        assert (
            protected["reason"]
            == {
                "stopped": "running-or-stopped-container",
                "configuration": "configuration-or-recovery",
                "foreign-tag": "foreign-or-recovery-reference",
                "layers": "configuration-or-ordered-layers-differ",
                "required-recovery": "missing-required-exact-recovery",
            }[protection]
        )
    assert identifier in store.images
    assert not (tmp_path / "output/gow-full-x86/image-retirement").exists()


def test_partial_deletion_keeps_truthful_intent_and_outcome(tmp_path: Path) -> None:
    """Partial daemon removal cannot be reported as complete cleanup."""
    manifest = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images[str(manifest["image_id"])] = actual_image(tmp_path, manifest)
    store.images[str(current["image_id"])] = actual_image(tmp_path, current)
    store.failure = True
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    result = cleanup.apply()
    assert result["status"] == "deferred"
    assert store.intent.exists()
    outcome = json.loads(
        store.intent.with_name("a" * 64 + ".outcome.json").read_bytes()
    )
    assert outcome["status"] == "partial"
    assert outcome["available"] is True


@pytest.mark.parametrize("consumer", ["configuration", "stopped"])
def test_target_nonforce_preserves_configured_and_stopped_consumers(
    tmp_path: Path, consumer: str
) -> None:
    """Ordinary target removal preserves configured and stopped consumers."""
    image = {
        "Id": "sha256:" + "a" * 64,
        "Config": {},
        "RootFS": {"Type": "layers", "Layers": ["sha256:" + "b" * 64]},
        "Architecture": "amd64",
        "Os": "linux",
        "RepoTags": [],
        "RepoDigests": [],
    }
    config = tmp_path / "cfg"
    config.mkdir()
    path = config / "config.toml"
    configuration = (
        '[runner]\nimage="production:current"\n' if consumer == "configuration" else ""
    )
    path.write_text(configuration, encoding="utf-8")
    calls: list[tuple[str, ...]] = []

    def docker(*args: str) -> str:
        calls.append(args)
        if args[:2] == ("container", "ls"):
            return "f" * 64 if consumer == "stopped" else ""
        if args[:2] == ("image", "ls"):
            return str(image["Id"])
        if args[:2] == ("image", "inspect"):
            return json.dumps([image])
        if args[:2] == ("container", "inspect"):
            return json.dumps(
                [
                    {
                        "Id": "f" * 64,
                        "Image": image["Id"],
                        "Name": "/foreign-stopped",
                        "State": {"Running": False},
                        "Config": {"Labels": {}},
                        "Mounts": [],
                    }
                ]
            )
        pytest.fail("Destructive command must not be reached")

    resources = DockerResources(
        docker=docker, api=lambda _endpoint: {}, config_directory=config
    )
    result = resources.remove(image)
    assert result["status"] == "protected"
    assert path.read_text(encoding="utf-8") == configuration
    assert not any(call[:2] == ("image", "rm") for call in calls)


def test_each_selection_keeps_its_actual_working_role_after_global_rollover(
    tmp_path: Path,
) -> None:
    """Successful producer promotion retains a separate role for each selection."""
    old = image_build(tmp_path, ordinal="a", selection="43.1")
    legacy = image_build(tmp_path, ordinal="c", selection="43.1")
    native = image_build(tmp_path, ordinal="b")
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, legacy, native)
    }
    cleanup = image_cleanup(tmp_path, store)
    with cleanup.output.locked():
        cleanup.output.promote(tmp_path / str(legacy["evidence_root"]), legacy)
        cleanup.output.promote(tmp_path / str(native["evidence_root"]), native)
    decisions = {row["image"]: row for row in rows(cleanup.preview()["resources"])}
    assert decisions[legacy["image_id"]]["reason"] == "current-selection"
    assert decisions[native["image_id"]]["reason"] == "current-selection"
    assert decisions[old["image_id"]]["status"] == "eligible"


def test_crash_intent_requires_fresh_explicit_absence_reconciliation(
    tmp_path: Path,
) -> None:
    """An absent image with unfinished intent stays pending until explicit apply."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    store.failure = True
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    assert cleanup.apply()["status"] == "deferred"
    intent = store.intent.read_bytes()
    outcome = store.intent.with_name("a" * 64 + ".outcome.json")
    outcome.unlink()
    del store.images[str(old["image_id"])]
    preview = cleanup.preview()
    pending = next(
        row for row in rows(preview["resources"]) if row["image"] == old["image_id"]
    )
    assert pending["status"] == "incomplete-retirement"
    assert not outcome.exists()
    assert cleanup.apply()["status"] == "complete"
    assert json.loads(outcome.read_bytes())["status"] == "absent"
    assert store.intent.read_bytes() == intent


def test_identical_image_intent_must_be_recommitted_before_removal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A visible rename after failed directory fsync is not durable intent."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    output = tmp_path / "output/gow-full-x86"
    atomic_record(output / "build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    directory = output / "image-retirement"
    store.intent = directory / ("a" * 64 + ".intent.json")
    cleanup = image_cleanup(tmp_path, store)
    fsync = os.fsync

    def refuse_directory_sync(descriptor: int) -> None:
        info = os.fstat(descriptor)
        if (
            stat.S_ISDIR(info.st_mode)
            and directory.exists()
            and os.path.samestat(info, directory.stat())
        ):
            assert store.intent is not None
            assert store.intent.is_file()
            message = "fixture directory fsync"
            raise OSError(errno.EIO, message)
        fsync(descriptor)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", refuse_directory_sync)
        for _attempt in range(2):
            with pytest.raises(OSError, match="fixture directory fsync"):
                cleanup.apply()
            assert old["image_id"] in store.images
            assert not (directory / ("a" * 64 + ".outcome.json")).exists()
    assert cleanup.apply()["status"] == "complete"
    assert old["image_id"] not in store.images


@pytest.mark.parametrize(
    ("late_consumer", "dependent"), [(False, False), (True, False), (False, True)]
)
def test_target_fresh_references_preserve_new_stopped_consumer_before_nonforce_remove(
    tmp_path: Path, *, late_consumer: bool, dependent: bool
) -> None:
    """Fresh stopped consumers and daemon dependency refusal both preserve images."""
    image = {
        "Id": "sha256:" + "a" * 64,
        "Config": {},
        "RootFS": {"Type": "layers", "Layers": ["sha256:" + "b" * 64]},
        "Architecture": "amd64",
        "Os": "linux",
        "RepoTags": [],
        "RepoDigests": [],
    }
    present = True
    calls: list[tuple[str, ...]] = []
    observations = 0

    def docker(*args: str) -> str:
        nonlocal present, observations
        calls.append(args)
        if args[:2] == ("container", "ls"):
            observations += 1
            return "f" * 64 if late_consumer and observations > 2 else ""
        if args[:2] == ("image", "ls"):
            return str(image["Id"]) if present else ""
        if args[:2] == ("image", "inspect"):
            return json.dumps([image])
        if args[:2] == ("container", "inspect"):
            return json.dumps(
                [
                    {
                        "Id": "f" * 64,
                        "Image": image["Id"],
                        "Name": "/new-stopped",
                        "State": {"Running": False},
                        "Config": {"Labels": {}},
                        "Mounts": [],
                    }
                ]
            )
        if args == ("image", "rm", "--no-prune", image["Id"]):
            if dependent:
                message = "fixture Docker dependency refusal"
                raise NativeError(message)
            present = False
            return ""
        pytest.fail("Unexpected fixture Docker effect")

    target = DockerResources(
        docker=docker,
        api=lambda _endpoint: {},
        config_directory=tmp_path / "absent-cfg",
    )
    if dependent:
        with pytest.raises(NativeError, match="fixture Docker dependency refusal"):
            target.remove(image)
    else:
        assert target.remove(image)["status"] == (
            "protected" if late_consumer else "retired"
        )
    assert present is (late_consumer or dependent)
    assert [call for call in calls if call[:2] == ("image", "rm")] == (
        [] if late_consumer else [("image", "rm", "--no-prune", image["Id"])]
    )


def test_target_partial_container_visibility_refuses_without_delete(
    tmp_path: Path,
) -> None:
    """Missing container inspection is not evidence of non-use."""
    identifier = "f" * 64
    image = {
        "Id": "sha256:" + "a" * 64,
        "Config": {},
        "RootFS": {"Type": "layers", "Layers": ["sha256:" + "b" * 64]},
        "Architecture": "amd64",
        "Os": "linux",
        "RepoTags": [],
        "RepoDigests": [],
    }

    def docker(*args: str) -> str:
        if args[:2] == ("container", "ls"):
            return identifier
        if args[:2] == ("image", "ls"):
            return str(image["Id"])
        if args[:2] == ("container", "inspect"):
            return "[]"
        pytest.fail("Incomplete inspection must refuse before image effects")

    target = DockerResources(
        docker=docker,
        api=lambda _endpoint: {},
        config_directory=tmp_path / "absent-cfg",
    )
    with pytest.raises(ValueError, match="omitted"):
        target.remove(image)


def stock_base(root: Path, *, ordinal: str) -> dict[str, object]:
    """Retain format2 base producer payloads, without claiming stock qualification."""
    identifier = "sha256:" + ordinal * 64
    build_id = ordinal * 32
    profile = root / "output/gow-full-x86/stock-bases/batocera-v44-v3"
    directory = profile / ("build-" + build_id)
    verification = directory / "verification"
    verification.mkdir(parents=True, mode=0o700)
    layers = ["sha256:" + ordinal * 64, "sha256:" + "e" * 64]
    labels = {
        "org.opencontainers.image.source": "https://github.com/dafrenchyman/batocera-gow-full-x86",
        "org.opencontainers.image.version": "44",
        "io.gow.full-x86.role": "stock-base",
        "io.gow.full-x86.base-format": "2",
        "io.gow.full-x86.build-id": build_id,
        "io.gow.full-x86.input.sha256": "1" * 64,
        "io.gow.full-x86.input.md5": "1" * 32,
    }
    atomic_record(
        verification / "image-config.json",
        {
            "architecture": "amd64",
            "os": "linux",
            "config": {"Labels": labels},
            "rootfs": {"type": "layers", "diff_ids": layers},
        },
    )
    atomic_record(
        verification / "inventory-verification.json",
        {
            "verified_stock_paths": 1,
            "added_paths": 2,
            "image": identifier,
            "layers": layers,
            "share_verified": True,
        },
    )
    relative = directory.relative_to(root)
    manifest: dict[str, object] = {
        "schema": 1,
        "role": "stock-base",
        "build_id": build_id,
        "assembly_format": 2,
        "inventory_schema": 2,
        "selection": {
            "release": "44",
            "cpu_variant": "v3",
            "display_backend": "stock-labwc",
        },
        "input_sha256": "1" * 64,
        "input_md5": "1" * 32,
        "image_id": identifier,
        "layers": layers,
        "local_image": "batocera-gow-stock-base:batocera-v44-v3-build-" + build_id,
        "builder": "sha256:" + "d" * 64,
        "verification": str(relative / "verification/inventory-verification.json"),
        "assembly": str(relative / "assembly/assembly-manifest.json"),
        "stock": str(relative / "assembly/stock-manifest.json"),
        "share": str(relative / "assembly/share-manifest.json"),
        "physical_layers": [
            {"path": str(relative / "layers/stock-000.tar"), "bytes": 10240},
            {"path": str(relative / "layers/stock-share.tar"), "bytes": 10240},
        ],
        "physical_layer_limit_bytes": 9000000000,
    }
    atomic_record(directory / "base-verification.json", manifest)
    return manifest


def test_original_format2_base_retires_but_selected_base_and_compact_proof_survive(
    tmp_path: Path,
) -> None:
    """Historical bases need no project revision/source-kind labels."""
    obsolete = stock_base(tmp_path, ordinal="a")
    selected = stock_base(tmp_path, ordinal="b")
    profile = tmp_path / "output/gow-full-x86/stock-bases/batocera-v44-v3"
    atomic_record(profile / "base-selection.json", selected)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (obsolete, selected)
    }
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    preview = {row["image"]: row for row in rows(cleanup.preview()["resources"])}
    assert preview[obsolete["image_id"]]["status"] == "eligible"
    assert preview[selected["image_id"]]["reason"] == "required-selected-base"
    assert cleanup.apply()["status"] == "complete"
    assert str(obsolete["image_id"]) not in store.images
    assert str(selected["image_id"]) in store.images
    assert (
        read_record(
            (tmp_path / str(obsolete["verification"])).parent.parent
            / "base-verification.json"
        )
        == obsolete
    )
    assert read_record(profile / "base-selection.json") == selected


def test_upload_scope_only_retires_obsolete_test_images(tmp_path: Path) -> None:
    """Keep the incoming exact image, the working role and even obsolete stock bases."""
    retired = image_build(tmp_path, ordinal="a")
    incoming = image_build(tmp_path, ordinal="b")
    working = image_build(tmp_path, ordinal="c")
    obsolete_base = stock_base(tmp_path, ordinal="d")
    output = tmp_path / "output/gow-full-x86"
    atomic_record(output / "build-manifest.json", working)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (retired, incoming, working, obsolete_base)
    }
    store.intent = output / "image-retirement" / ("a" * 64 + ".intent.json")
    history = tmp_path / "output/diagnostics/integration"
    with Artifacts(history, uuid.uuid4().hex) as active:
        RunContext(active, {"image": incoming["image_id"]})
        cleanup = image_cleanup(
            tmp_path, store, upload_image_id=str(incoming["image_id"])
        )
        result = cleanup.apply()
    assert result["status"] == "complete"
    decisions = {row["image"]: row for row in rows(result["resources"])}
    assert decisions[retired["image_id"]]["status"] == "retired"
    assert decisions[incoming["image_id"]]["reason"] == "selected-upload-image"
    assert decisions[working["image_id"]]["reason"] == "current-selection"
    assert decisions[obsolete_base["image_id"]]["reason"] == "outside-upload-scope"
    assert set(store.images) == {
        incoming["image_id"],
        working["image_id"],
        obsolete_base["image_id"],
    }


@pytest.mark.parametrize("original", [True, False])
def test_active_original_context_is_protected_with_explicit_history_union(
    tmp_path: Path, *, original: bool
) -> None:
    """Real registered foreground producers protect both history roots."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    explicit = tmp_path / "private-history"
    history = tmp_path / "output/diagnostics/integration" if original else explicit
    with Artifacts(history, uuid.uuid4().hex) as artifacts:
        RunContext(
            artifacts,
            {
                "image": old["image_id"],
                "build_id": old["build_id"],
                "target_kind": "local",
                "target": "isolated",
                "host_root": None,
            },
        )
        cleanup = image_cleanup(tmp_path, store, history_root=explicit)
        before = sorted(str(path) for path in tmp_path.rglob("*"))
        preview = cleanup.preview()
        assert sorted(str(path) for path in tmp_path.rglob("*")) == before
        protected = next(
            row for row in rows(preview["resources"]) if row["image"] == old["image_id"]
        )
        assert protected["reason"] == "unsettled-native-operation"
        result = cleanup.apply()
        assert result["status"] == "deferred"
        assert str(old["image_id"]) in store.images
        assert not (tmp_path / "output/gow-full-x86/image-retirement").exists()


@pytest.mark.parametrize(
    "unknown",
    ["foreign-image", "unknown-profile", "redirected-history", "foreign-history"],
)
def test_unknown_ownership_or_history_never_authorizes_removal(
    tmp_path: Path, unknown: str
) -> None:
    """Unproven roles and redirected or unregistered contexts preserve images."""
    old = image_build(
        tmp_path,
        ordinal="a",
        selection="43.1" if unknown == "unknown-profile" else "44",
    )
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    identifier = str(old["image_id"])
    if unknown == "foreign-image":
        (tmp_path / "output/gow-full-x86/images" / ("a" * 64 + ".json")).unlink()
    history = tmp_path / "output/diagnostics/integration"
    if unknown in ("redirected-history", "foreign-history"):
        history.mkdir(parents=True)
        foreign = tmp_path / "operator-context"
        foreign.mkdir()
        atomic_record(foreign / "run-context.json", {"image": identifier})
        if unknown == "redirected-history":
            (history / "run").symlink_to(foreign, target_is_directory=True)
        else:
            foreign.rename(history / "run")
    cleanup = image_cleanup(tmp_path, store)
    if unknown in ("redirected-history", "foreign-history"):
        with pytest.raises(ValueError, match="history"):
            cleanup.apply()
    else:
        decisions = {row["image"]: row for row in rows(cleanup.apply()["resources"])}
        assert decisions[identifier]["reason"] == (
            "foreign-or-unproven-ownership"
            if unknown == "foreign-image"
            else "unknown-current-selection-role"
        )
    assert identifier in store.images
    assert not (tmp_path / "output/gow-full-x86/image-retirement").exists()


def _publish_fixture_reconciliation(
    tmp_path: Path, *, operation: str
) -> tuple[Path, Path, Path, ImageStore]:
    """Use the maintained reconciliation producer over an isolated target."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    host = tmp_path / "host"
    host.mkdir(mode=0o700)
    history = tmp_path / "reconciliations"
    transport = FilesystemTransport()
    with Artifacts(tmp_path / "original-history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "image": old["image_id"],
                "build_id": old["build_id"],
                "target": transport.target,
                "target_kind": "ssh",
                "target_identity": None,
                "host_root": str(host),
            },
        )
        context.settled("interrupted", cleanup_complete=False)
        original = artifacts.path / "run-context.json"
        before = original.read_bytes()
    result = reconcile_run(
        directory=original.parent,
        operation=operation,
        transport=transport,
        target=transport.target,
        authorized_target=transport.target,
        host_root=str(host),
        authorized_root=str(host),
        enabled=True,
        output_root=history,
        recovery_timeout_seconds=3 if operation == "cleanup" else None,
    )
    assert result["status"] == "completed"
    assert original.read_bytes() == before
    return history, Path(str(result["artifact_directory"])), original, store


@pytest.fixture
def recovered_image_history(
    tmp_path: Path,
) -> tuple[Path, Path, Path, ImageStore]:
    """Return the independent cleanup and its unchanged original context."""
    return _publish_fixture_reconciliation(tmp_path, operation="cleanup")


def test_completed_collection_does_not_settle_an_interrupted_original(
    tmp_path: Path,
) -> None:
    """A collection receipt does not prove its original no longer uses its image."""
    history, _operation, _original, store = _publish_fixture_reconciliation(
        tmp_path, operation="collect"
    )
    cleanup = image_cleanup(tmp_path, store, history_root=history)
    decisions = {row["image"]: row for row in rows(cleanup.apply()["resources"])}
    assert decisions["sha256:" + "a" * 64]["reason"] == "unsettled-native-operation"
    assert len(store.images) == 2


@pytest.mark.parametrize("used", [False, True])
def test_image_preview_admits_maintained_reconciliation_and_checks_actual_use(
    tmp_path: Path,
    recovered_image_history: tuple[Path, Path, Path, ImageStore],
    *,
    used: bool,
) -> None:
    """A genuine separate operation is neither a forged run nor a permanent role."""
    history, operation, original, store = recovered_image_history
    cleanup = image_cleanup(tmp_path, store, history_root=history)
    if used:
        visibility = tmp_path / "operation-consumer"
        visibility.mkdir()
        proc, system = synthetic_proc(visibility, cwd=operation)
        cleanup.output.references = scanner(
            root=visibility, proc=proc, system=system, containers=[]
        )
    before = sorted(tmp_path.rglob("*"))
    original_bytes = original.read_bytes()
    decisions = {row["image"]: row for row in rows(cleanup.preview()["resources"])}
    old = decisions["sha256:" + "a" * 64]
    assert old["status"] == ("protected" if used else "eligible")
    assert sorted(tmp_path.rglob("*")) == before
    assert original.read_bytes() == original_bytes


@pytest.mark.parametrize(
    "filename",
    [
        ".foreground-owner",
        "reconciliation-report.json",
        "reconciliation-resources.json",
        "run-context.json",
    ],
)
def test_image_discovery_refuses_replaced_reconciliation_and_original_members(
    tmp_path: Path,
    recovered_image_history: tuple[Path, Path, Path, ImageStore],
    filename: str,
) -> None:
    """Identical bytes at a replacement inode cannot supply original operation proof."""
    history, operation, original, store = recovered_image_history
    path = original if filename == "run-context.json" else operation / filename
    replaced = path.with_suffix(".replaced")
    path.rename(replaced)
    path.touch(mode=0o600)
    path.write_bytes(replaced.read_bytes())
    cleanup = image_cleanup(tmp_path, store, history_root=history)
    with pytest.raises(NativeError, match=r"[Oo]riginal|[Rr]econciliation"):
        cleanup.apply()
    assert len(store.images) == 2
    assert not (cleanup.output.output / "image-retirement").exists()


def test_unowned_reconciliation_cannot_be_skipped_as_history(
    tmp_path: Path,
    recovered_image_history: tuple[Path, Path, Path, ImageStore],
) -> None:
    """Report-shaped files do not make an unregistered history member safe to skip."""
    history, operation, _original, store = recovered_image_history
    (operation / "reconciliation-owner.json").unlink()
    cleanup = image_cleanup(tmp_path, store, history_root=history)
    with pytest.raises((NativeError, ValueError), match=r"history|[Rr]econciliation"):
        cleanup.preview()
    assert len(store.images) == 2


def test_unfinished_reconciliation_still_protects_its_original_image(
    tmp_path: Path,
    recovered_image_history: tuple[Path, Path, Path, ImageStore],
) -> None:
    """Visible report bytes without the final original binding do not settle use."""
    history, operation, _original, store = recovered_image_history
    (operation / "reconciliation-settlement.json").unlink()
    cleanup = image_cleanup(tmp_path, store, history_root=history)
    decisions = {row["image"]: row for row in rows(cleanup.apply()["resources"])}
    assert decisions["sha256:" + "a" * 64]["reason"] == "unsettled-native-operation"
    assert len(store.images) == 2


def test_uploader_exact_publisher_handles_do_not_hide_an_independent_reader(
    tmp_path: Path,
    recovered_image_history: tuple[Path, Path, Path, ImageStore],
) -> None:
    """Exempt the publisher's own shared history descriptor, not another open."""
    history, _operation, _original, store = recovered_image_history
    output = image_cleanup(tmp_path, store, history_root=history).output
    (output.references.proc_root / str(os.getpid())).symlink_to(
        Path("/proc") / str(os.getpid()), target_is_directory=True
    )
    intent = output.output / "image-retirement" / ("a" * 64 + ".intent.json")
    store.intent = intent
    old = "sha256:" + "a" * 64
    incoming = "sha256:" + "b" * 64
    with Artifacts(history, uuid.uuid4().hex) as active:
        RunContext(active, {"image": incoming})
        cleanup = ImageCleanup(
            output=output,
            endpoint=store,
            history_root=history,
            upload_image_id=incoming,
            active_artifacts=active,
        )
        reader = os.open(history, os.O_RDONLY | os.O_DIRECTORY)
        try:
            result = cleanup.apply()
            decisions = {row["image"]: row for row in rows(result["resources"])}
            assert decisions[old]["reason"] == "actual-or-unknown-native-consumer"
            assert old in store.images
            assert not intent.exists()
        finally:
            os.close(reader)
        assert cleanup.apply()["status"] == "complete"
        assert set(store.images) == {incoming}


@pytest.mark.parametrize("mismatch", ["schema", "image", "identity", "target"])
def test_absent_retirement_requires_exact_original_outcome_and_target(
    tmp_path: Path, mismatch: str
) -> None:
    """A mismatched durable outcome cannot certify absence as completed cleanup."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    assert cleanup.apply()["status"] == "complete"
    outcome_path = store.intent.with_name("a" * 64 + ".outcome.json")
    outcome = read_record(outcome_path)
    if mismatch == "schema":
        outcome["schema"] = 2
    elif mismatch == "image":
        outcome["image"] = current["image_id"]
    elif mismatch == "identity":
        identity = object_record(outcome["identity"])
        identity["Config"] = {}
        outcome["identity"] = identity
    else:
        store.binding["daemon_start"] = 2
    atomic_record(outcome_path, outcome)
    before = outcome_path.read_bytes()
    with pytest.raises(ValueError, match=r"outcome|target lifetime"):
        cleanup.apply()
    assert outcome_path.read_bytes() == before


def publication_metadata(manifest: Mapping[str, object]) -> dict[str, Json]:
    """Construct internally valid protocol metadata, not registry qualification."""
    original = json_record(manifest)
    policy: dict[str, Json] = {
        "releases": [
            {"release": "43.1", "default_variant": "generic"},
            {"release": "44", "default_variant": "v3"},
        ],
    }
    digest = "sha256:" + "d" * 64
    receipt: dict[str, Json] = {
        **{
            key: original[key]
            for key in (
                "release",
                "cpu_variant",
                "display_backend",
                "adapter_revision",
                "source_kind",
                "build_id",
                "input_sha256",
                "input_md5",
                "image_id",
            )
        },
        "schema": 2,
        "status": "success",
        "immutable_reference": REPOSITORY
        + ":batocera-v"
        + str(original["release"])
        + "-"
        + str(original["cpu_variant"])
        + "-build-"
        + str(original["build_id"]),
        "digest": digest,
        "immutable_status": "published",
        "policy": policy,
        "published_default": {
            **{
                key: original[key]
                for key in (
                    "release",
                    "cpu_variant",
                    "display_backend",
                    "adapter_revision",
                    "input_sha256",
                    "image_id",
                )
            },
            "digest": digest,
        },
        "aliases": [
            {"reference": reference, "status": "verified", "digest": digest}
            for reference in alias_plan(original, policy)
        ],
        "latest_disposition": "updated",
        "failed_stage": None,
    }
    return validate_receipt(receipt)


def test_historical_publication_is_metadata_not_a_perpetual_local_image_role(
    tmp_path: Path,
) -> None:
    """Retire an obsolete image without erasing its valid retained consumer records."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    directory = tmp_path / str(old["evidence_root"])
    receipt = publication_metadata(old)
    atomic_record(directory / "publication-manifest.json", receipt)
    records = {
        path: path.read_bytes()
        for path in (
            directory / "build-manifest.json",
            directory / "publication-manifest.json",
            directory / "verification-tiny/inventory-verification.json",
            directory / "verification-tiny/image-config.json",
        )
    }
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    assert cleanup.apply()["status"] == "complete"
    assert str(old["image_id"]) not in store.images
    assert str(current["image_id"]) in store.images
    assert all(path.read_bytes() == content for path, content in records.items())
    assert (
        validate_receipt(read_record(directory / "publication-manifest.json"))
        == receipt
    )


def test_disagreeing_publication_metadata_refuses_before_retirement(
    tmp_path: Path,
) -> None:
    """Do not turn an inconsistent retained publication into deletion authority."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    receipt = publication_metadata(old)
    receipt["build_id"] = str(current["build_id"])
    atomic_record(
        tmp_path / str(old["evidence_root"]) / "publication-manifest.json", receipt
    )
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    cleanup = image_cleanup(tmp_path, store)
    with pytest.raises(ValueError, match="publication metadata disagrees"):
        cleanup.preview()
    assert str(old["image_id"]) in store.images
    assert not (cleanup.output.output / "image-retirement").exists()


def test_failed_image_retirement_keeps_private_cause_and_safe_console(
    tmp_path: Path,
) -> None:
    """Retain full original failure privately while publishing only safe cause facts."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    private_marker = "private-operator-error-fixture"

    class FailedRemoval(ImageStore):
        """Report a bounded endpoint refusal after checking the genuine host intent."""

        def remove(self, expected: Mapping[str, object]) -> dict[str, object]:
            """Preserve the original OS failure without deleting its fixture image."""
            assert self.intent is not None
            assert self.intent.is_file()
            assert expected["Id"] in self.images
            try:
                raise PermissionError(errno.EACCES, private_marker, private_marker)
            except OSError as error:
                raise RuntimeError(private_marker) from error

    store = FailedRemoval()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    result = cleanup.apply()
    assert result["status"] == "deferred"
    assert private_marker not in json.dumps(result)
    assert str(old["image_id"]) in store.images
    outcome = store.intent.with_name("a" * 64 + ".outcome.json")
    private = read_record(outcome)
    original = object_record(private["failure"])
    assert private_marker in str(original["message"])
    assert rows(original["causes"])[0]["errno"] == errno.EACCES
    assert outcome.stat().st_mode & 0o777 == 0o600
    public = next(
        row for row in rows(result["resources"]) if row["image"] == old["image_id"]
    )
    assert rows(object_record(public["failure"])["causes"])[0]["errno"] == errno.EACCES
    assert Path(str(public["artifact_directory"])) == outcome.parent


@pytest.mark.parametrize(
    "mode",
    [
        "custom",
        "known",
        "wolf-parent",
        "subpath",
        "volume",
        "etc-ancestor",
        "root-ancestor",
    ],
)
def test_target_configuration_identity_is_complete_or_explicitly_unknown(
    tmp_path: Path, mode: str
) -> None:
    """Unknown Wolf config consumers refuse; known effective apps preserve images."""
    identifier = "sha256:" + "a" * 64
    image: dict[str, object] = {
        "Id": identifier,
        "Config": {},
        "RootFS": {"Type": "layers", "Layers": ["sha256:" + "b" * 64]},
        "Architecture": "amd64",
        "Os": "linux",
        "RepoTags": [],
        "RepoDigests": [],
    }
    wolf_image = {**image, "Id": "sha256:" + "f" * 64}
    images = {identifier: image, str(wolf_image["Id"]): wolf_image}
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "config.toml").write_text("[metadata]\nfixture=true\n", encoding="utf-8")
    destination = {
        "wolf-parent": "/etc/wolf",
        "subpath": "/etc/wolf/cfg/config.toml",
        "etc-ancestor": "/etc",
        "root-ancestor": "/",
    }.get(mode, "/etc/wolf/cfg")
    container: dict[str, object] = {
        "Id": "c" * 64,
        "Image": wolf_image["Id"],
        "Name": "/wolf" if mode in ("known", "wolf-parent", "volume") else "/custom",
        "Config": {"Labels": {}},
        "State": {"Running": True},
        "Mounts": [
            {
                "Type": "volume" if mode == "volume" else "bind",
                "Source": str(cfg.parent if mode == "wolf-parent" else cfg),
                "Destination": destination,
            }
        ],
    }

    def docker(*args: str) -> str:
        if args[:2] == ("container", "ls"):
            return str(container["Id"])
        if args[:2] == ("container", "inspect"):
            return json.dumps([container])
        if args[:2] == ("image", "ls"):
            return " ".join(images)
        if args[:2] == ("image", "inspect"):
            return json.dumps([images[value] for value in args[2:]])
        pytest.fail("Referenced or unknown configuration must not reach image removal")

    def api(endpoint: str) -> dict[str, object]:
        return {
            "success": True,
            endpoint: [{"runner": {"type": "docker", "image": identifier}}]
            if endpoint == "apps"
            else [],
        }

    resources = DockerResources(
        docker=docker, api=api, config_directory=tmp_path / "absent-default"
    )
    if mode in ("known", "wolf-parent"):
        assert resources.remove(image)["status"] == "protected"
    else:
        reason = {
            "custom": "unproven service identity",
            "subpath": "subpath mount",
            "volume": "uninspectable",
            "etc-ancestor": "ancestor mount",
            "root-ancestor": "ancestor mount",
        }[mode]
        with pytest.raises(ValueError, match=reason):
            resources.remove(image)
    assert identifier in images
