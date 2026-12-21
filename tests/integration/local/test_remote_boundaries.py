"""Check delivery decisions, private diagnostics and descriptor-owned evidence."""

import json
import os
import stat
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.host import native_remote, remote
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publish import DeliveryError
from batocera_gow.host.remote_payload.contracts import UI_REVISION
from batocera_gow.host.remote_payload.json_data import Json, decode, record
from batocera_gow.host.ssh_config import SSHConfig
from batocera_gow.runtime.mounted_media import ContentRoots
from tests.integration.local.publication_fixtures import (
    publication_build,
    publication_receipt,
)

IMAGE_ID = "sha256:" + "b" * 64


class ProcessBoundary:
    """Capture private stdin and model only the external process response."""

    def __init__(self, stdout: str, returncode: int = 0) -> None:
        """Select an external response without starting SSH or Docker."""
        self.stdout: str = stdout
        self.returncode: int = returncode
        self.calls: list[tuple[tuple[str, ...], str | None]] = []

    def __call__(
        self, args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        """Record argv separately from private input and return modeled output."""
        del check
        self.calls.append((tuple(args), stdin))
        return subprocess.CompletedProcess(
            args, self.returncode, self.stdout, "private-stderr-value"
        )


class TargetBoundary:
    """Model a checked target's read and write operations, not host decisions."""

    response: dict[str, Json]

    def __init__(self, response: dict[str, Json]) -> None:
        """Retain target observations and capture later diagnostic publication."""
        self.response = response
        self.requests: list[dict[str, Json]] = []

    def __call__(self, request: dict[str, Json]) -> dict[str, Json]:
        """Answer read requests and accept only the expected diagnostic write."""
        self.requests.append(request)
        if request["action"] in ("inspect", "logs", "prepare"):
            return self.response
        assert request["action"] == "write-diagnostics"
        return {"saved": True}


@pytest.fixture
def local_remote(tmp_path: Path) -> tuple[remote.Remote, TargetBoundary, Path]:
    """Create real worktree build evidence with replaceable system boundaries."""
    (tmp_path / ".git").mkdir()
    output = tmp_path / "output/gow-full-x86"
    output.mkdir(parents=True)
    build_id = "a" * 32
    manifest: dict[str, Json] = {
        "schema": 2,
        "status": "success",
        "source_kind": "worktree",
        "build_id": build_id,
        "adapter_revision": "worktree",
        "local_image": "batocera-gow-full-experiment:batocera-v43.1-generic-build-"
        + build_id,
        "image_id": IMAGE_ID,
        "release": "43.1",
        "cpu_variant": "generic",
        "display_backend": "xwayland-openbox",
        "inventory_verified": True,
    }
    (output / "build-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    target = TargetBoundary({"ui_revision": UI_REVISION, "prepared": True})
    instance = remote.Remote(
        transport=target,
        paths=ProjectPaths(tmp_path),
        runner=ProcessBoundary("123\n"),
        content_roots=ContentRoots("/fixture/roms", "/fixture/bios"),
        selection=remote.DeliverySelection(local=True),
    )
    return instance, target, output


def test_local_prepare_uses_exact_image_and_reserves_transfer_space(
    local_remote: tuple[remote.Remote, TargetBoundary, Path],
) -> None:
    """Preparation selects verified worktree identity, never a mutable image tag."""
    instance, target, output = local_remote
    instance.prepare()
    assert target.requests == [
        {
            "action": "prepare",
            "image": IMAGE_ID,
            "roms_root": "/fixture/roms",
            "bios_root": "/fixture/bios",
            "local": True,
            "adapter_revision": "worktree",
            "build_id": "a" * 32,
            "release": "43.1",
            "cpu_variant": "generic",
            "display_backend": "xwayland-openbox",
            "image_id": IMAGE_ID,
            "required_bytes": 1073742070,
        }
    ]
    evidence = output / "remote-preparation.json"
    assert json.loads(evidence.read_text(encoding="utf-8")) == {
        "ui_revision": UI_REVISION,
        "prepared": True,
    }
    assert stat.S_IMODE(evidence.stat().st_mode) == 0o600
    assert not (output / "publication-manifest.json").exists()


@pytest.mark.parametrize("logs", [False, True])
def test_inspection_redacts_before_both_persistence_boundaries(
    local_remote: tuple[remote.Remote, TargetBoundary, Path],
    capsys: pytest.CaptureFixture[str],
    *,
    logs: bool,
) -> None:
    """Nested credential fields and sensitive log lines reach neither destination."""
    instance, target, output = local_remote
    target.response = {
        "logs": "ready\nAuthorization: Bearer private-value\ncontroller ready",
        # pragma: allowlist nextline secret
        "nested": [{"password": "private-value", "status": "running"}],
    }
    instance.inspect(logs=logs)
    name = "remote-logs.json" if logs else "remote-session.json"
    evidence = output / name
    observed = json.loads(evidence.read_text(encoding="utf-8"))
    assert observed == {
        "logs": "ready\n[redacted sensitive log line]\ncontroller ready",
        "nested": [{"status": "running"}],
    }
    assert target.requests[-1]["diagnostics"] == observed
    assert target.requests[-1]["filename"] == name
    assert "private-value" not in capsys.readouterr().out
    assert stat.S_IMODE(evidence.stat().st_mode) == 0o600
    assert sorted(path.name for path in output.iterdir()) == [
        "build-manifest.json",
        name,
    ]


@pytest.mark.parametrize("damage", ["inventory", "revision", "tag", "digest"])
def test_invalid_build_evidence_prevents_any_remote_request(
    local_remote: tuple[remote.Remote, TargetBoundary, Path], damage: str
) -> None:
    """Verification, source and image identities are authorization prerequisites."""
    instance, target, output = local_remote
    path = output / "build-manifest.json"
    manifest = record(decode(path.read_text(encoding="utf-8")))
    mutations: dict[str, tuple[str, Json]] = {
        "inventory": ("inventory_verified", False),
        "revision": ("adapter_revision", "invalid"),
        "tag": ("local_image", "batocera-gow-full-experiment:latest"),
        "digest": ("image_id", "sha256:bad"),
    }
    key, value = mutations[damage]
    manifest[key] = value
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(DeliveryError):
        instance.inspect()
    assert target.requests == []
    assert not (output / "remote-session.json").exists()


def test_ssh_transport_keeps_request_private_and_uses_owned_destination(
    tmp_path: Path,
) -> None:
    """Private configuration travels only on stdin, not the remote command line."""
    (tmp_path / ".git").mkdir()
    boundary = ProcessBoundary('{"ok":true,"result":{"prepared":true}}')
    transport = remote.SSHTransport(
        SSHConfig("fixture-host"),
        ProjectPaths(tmp_path, "/srv/fixture-owned"),
        "/srv/fixture-owned",
        boundary,
    )
    result = transport(
        {
            "action": "activate",
            "config": "private-request-value",
            "deployment_root": "/unowned",
        }
    )
    assert result == {"prepared": True}
    arguments, stdin = boundary.calls[0]
    assert "private-request-value" not in " ".join(arguments)
    assert stdin is not None
    source, separator, payload = stdin.partition("\n")
    assert separator
    assert source
    assert len(arguments[-1].encode()) < 131072
    request = record(decode(payload))
    assert request["config"] == "private-request-value"
    assert request["deployment_root"] == "/srv/fixture-owned"
    assert arguments[0] == "ssh"
    assert arguments[-2] == "fixture-host"


@pytest.mark.parametrize(
    ("stdout", "returncode"),
    [
        ("private-external-output", 7),
        ("private-external-output", 0),
        ('{"ok":false,"result":{},"error":"private-external-output"}', 0),
        ('{"ok":true,"result":[]}', 0),
    ],
)
def test_ssh_failure_does_not_disclose_untrusted_output(
    tmp_path: Path, stdout: str, returncode: int
) -> None:
    """Transport failures and malformed responses yield only bounded messages."""
    (tmp_path / ".git").mkdir()
    transport = remote.SSHTransport(
        SSHConfig("fixture-host"),
        ProjectPaths(tmp_path, "/srv/fixture-owned"),
        "/srv/fixture-owned",
        ProcessBoundary(stdout, returncode),
    )
    with pytest.raises(DeliveryError) as caught:
        transport({"action": "inspect"})
    assert "private-external-output" not in str(caught.value)
    assert "private-stderr-value" not in str(caught.value)


def test_shared_root_requires_matching_bind_identity_and_protected_separation(
    tmp_path: Path,
) -> None:
    """A plausible path alone cannot authorize allocating disposable native state."""
    root = tmp_path / "shared"
    root.mkdir(mode=0o700)
    info = root.stat()
    mounts: list[dict[str, object]] = [
        {
            "Destination": "/wolf-state",
            "Source": str(root),
            "Type": "bind",
            "RW": True,
        }
    ]
    pin = native_remote.validate_shared_root(
        root,
        "/wolf-state",
        mounts,
        [info.st_dev, info.st_ino],
        [str(tmp_path / "production")],
    )
    assert pin[:2] == [info.st_dev, info.st_ino]
    with pytest.raises(native_remote.NativeError, match="backing is not proven"):
        native_remote.validate_shared_root(
            root, "/wolf-state", mounts, [info.st_dev, info.st_ino + 1], []
        )
    with pytest.raises(native_remote.NativeError, match="overlaps protected"):
        native_remote.validate_shared_root(
            root, "/wolf-state", mounts, pin[:2], [str(root)]
        )
    root.chmod(0o777)
    with pytest.raises(native_remote.NativeError, match="unsafe ownership/mode"):
        native_remote.validate_shared_root(root, "/wolf-state", mounts, pin[:2], [])
    assert list(root.iterdir()) == []


def test_private_evidence_rejects_hardlinks_permissions_and_oversize(
    tmp_path: Path,
) -> None:
    """Owned descriptor reads enforce exclusivity, privacy and bounded size."""
    descriptor = native_remote.open_directory(tmp_path)
    owner = (os.geteuid(), os.getegid())
    try:
        native_remote.write_at(descriptor, "evidence.json", b'{"passed":true}')
        assert (
            native_remote.read_at(descriptor, "evidence.json", owner=owner)
            == b'{"passed":true}'
        )
        with pytest.raises(FileExistsError):
            native_remote.write_at(descriptor, "evidence.json", b"replacement")
        with pytest.raises(native_remote.NativeError, match="bounded regular"):
            native_remote.read_at(descriptor, "evidence.json", 2, owner=owner)
        path = tmp_path / "evidence.json"
        path.chmod(0o644)
        with pytest.raises(
            native_remote.NativeError, match="exclusively owned private"
        ):
            native_remote.read_at(descriptor, "evidence.json", owner=owner)
        path.chmod(0o600)
        (tmp_path / "alias").hardlink_to(path)
        with pytest.raises(
            native_remote.NativeError, match="exclusively owned private"
        ):
            native_remote.read_at(descriptor, "evidence.json", owner=owner)
        assert path.read_bytes() == b'{"passed":true}'
    finally:
        os.close(descriptor)


def test_startup_process_observation_selects_roles_without_arguments() -> None:
    """Recognized roles retain numeric identities but discard private process args."""
    observed = native_remote.startup_processes(
        b"PID PPID UID COMMAND\n"
        b"10 1 1000 python3 /opt/gow-full-x86/runtime.py frontend private-title\n"
        b"11 10 1000 retroarch /private/roms/game.zip\n"
        b"12 1 1000 arbitrary-process bearer-private\n",
        "complete",
    )
    assert observed == {
        "status": "complete",
        "roles": [
            {"role": "runtime-frontend", "pid": 10, "parent_pid": 1, "uid": 1000},
            {"role": "retroarch", "pid": 11, "parent_pid": 10, "uid": 1000},
        ],
    }
    assert "private" not in json.dumps(observed)
    assert native_remote.startup_processes(
        b"PID PPID UID COMMAND\ninvalid row\n", "complete"
    ) == {"status": "unavailable", "roles": []}


def test_preparation_refuses_unknown_ui_without_recording_success(
    local_remote: tuple[remote.Remote, TargetBoundary, Path],
) -> None:
    """Remote preparation alone cannot bypass native-home compatibility review."""
    instance, target, output = local_remote
    target.response = {"ui_revision": "unrecognized-ui"}
    with pytest.raises(DeliveryError):
        instance.prepare()
    assert len(target.requests) == 1
    assert target.requests[0]["action"] == "prepare"
    assert not (output / "remote-preparation.json").exists()


def test_published_remote_selects_digest_and_refuses_inconsistent_tag_evidence(
    local_remote: tuple[remote.Remote, TargetBoundary, Path],
) -> None:
    """Published diagnostics use the manifest digest, never latest or config ID."""
    instance, target, output = local_remote
    instance.local = False
    repository = "ghcr.io/dafrenchyman/batocera-gow-full-x86"
    revision = "c" * 40
    manifest = publication_receipt(
        revision=revision, image=IMAGE_ID, digest="sha256:" + "d" * 64
    )
    (output / "build-manifest.json").write_text(
        json.dumps(publication_build(manifest)), encoding="utf-8"
    )
    path = output / "publication-manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert instance.request("inspect") == target.response
    assert target.requests[0]["image"] == repository + "@sha256:" + "d" * 64
    assert "local" not in target.requests[0]
    manifest["latest_disposition"] = "updated"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(DeliveryError):
        instance.request("inspect")
    assert len(target.requests) == 1


def test_current_build_uses_retained_receipt_not_unrelated_canonical_publication(
    local_remote: tuple[remote.Remote, TargetBoundary, Path],
) -> None:
    """Current builds follow retained evidence, not an old receipt filename."""
    instance, target, canonical = local_remote
    instance.local = False
    retained = canonical / "attempt-current44"
    retained.mkdir()
    receipt = publication_receipt(profile="batocera-v44-v3")
    build = publication_build(receipt)
    build["evidence_root"] = str(retained.relative_to(instance.paths.root))
    for directory in (canonical, retained):
        (directory / "build-manifest.json").write_text(
            json.dumps(build), encoding="utf-8"
        )
    (retained / "publication-manifest.json").write_text(
        json.dumps(receipt), encoding="utf-8"
    )
    old = json.dumps(publication_receipt(image="sha256:" + "7" * 64))
    (canonical / "publication-manifest.json").write_text(old, encoding="utf-8")
    assert instance.request("inspect") == target.response
    assert target.requests[0]["release"] == "44"
    assert record(target.requests[0]["publication"])["image_id"] == IMAGE_ID
    assert (canonical / "publication-manifest.json").read_text(encoding="utf-8") == old


@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "index-mismatch",
        "index-status",
        "missing-receipt",
        "receipt-other-image",
    ],
)
def test_explicit_retained_build_selects_matching_publication_after_canonical_overwrite(
    local_remote: tuple[remote.Remote, TargetBoundary, Path], damage: str
) -> None:
    """A retained44 request never silently switches to canonical43 or rebuilds."""
    instance, target, canonical = local_remote
    retained = canonical / "attempt-retained44"
    retained.mkdir()
    receipt = publication_receipt(profile="batocera-v44-v3")
    build = publication_build(receipt)
    build["evidence_root"] = str(retained.relative_to(instance.paths.root))
    (retained / "build-manifest.json").write_text(json.dumps(build), encoding="utf-8")
    (retained / "publication-manifest.json").write_text(
        json.dumps(receipt), encoding="utf-8"
    )
    index = canonical / "images" / ("b" * 64 + ".json")
    index.parent.mkdir()
    index.write_text(json.dumps(build), encoding="utf-8")
    other = publication_receipt(image="sha256:" + "7" * 64)
    (canonical / "build-manifest.json").write_text(
        json.dumps(publication_build(other)), encoding="utf-8"
    )
    (canonical / "publication-manifest.json").write_text(
        json.dumps(other), encoding="utf-8"
    )
    previous = (canonical / "publication-manifest.json").read_bytes()
    if damage == "index-mismatch":
        index.write_text(
            json.dumps({**build, "image_id": "sha256:" + "6" * 64}), encoding="utf-8"
        )
    elif damage == "index-status":
        index.write_text(json.dumps({**build, "status": "failed"}), encoding="utf-8")
    elif damage == "missing-receipt":
        (retained / "publication-manifest.json").unlink()
    elif damage == "receipt-other-image":
        (retained / "publication-manifest.json").write_text(
            json.dumps(other), encoding="utf-8"
        )

    def prepare() -> None:
        selected = remote.Remote(
            transport=target,
            paths=instance.paths,
            runner=instance.run,
            content_roots=instance.content_roots,
            selection=remote.DeliverySelection(build_manifest=index),
        )
        selected.prepare()

    if damage == "none":
        prepare()
        assert target.requests[0]["release"] == "44"
        assert record(target.requests[0]["publication"])["image_id"] == IMAGE_ID
        assert (retained / "remote-preparation.json").is_file()
    else:
        with pytest.raises(DeliveryError):
            prepare()
        assert target.requests == []
    assert (canonical / "publication-manifest.json").read_bytes() == previous
    assert not (canonical / "remote-preparation.json").exists()


@pytest.mark.parametrize(
    "field",
    [
        "schema",
        "status",
        "source_kind",
        "build_id",
        "adapter_revision",
        "release",
        "cpu_variant",
        "display_backend",
        "image_id",
        "immutable_reference",
        "digest",
        "immutable_status",
        "aliases",
        "latest_disposition",
        "input_sha256",
        "input_md5",
        "policy",
        "published_default",
    ],
)
def test_missing_receipt_provenance_refuses_before_remote_request(
    local_remote: tuple[remote.Remote, TargetBoundary, Path], field: str
) -> None:
    """Complete matching evidence is required; no old receipt shape is accepted."""
    instance, target, output = local_remote
    instance.local = False
    receipt = publication_receipt()
    (output / "build-manifest.json").write_text(
        json.dumps(publication_build(receipt)), encoding="utf-8"
    )
    del receipt[field]
    (output / "publication-manifest.json").write_text(
        json.dumps(receipt), encoding="utf-8"
    )
    with pytest.raises(DeliveryError):
        instance.prepare()
    assert target.requests == []


def test_shipped_payload_executes_receipt_validator_without_installed_host_package(
    tmp_path: Path,
) -> None:
    """The real isolated archive refuses a malformed prepare before filesystem I/O."""
    archive = tmp_path / "payload.pyz"
    archive.write_bytes(remote.payload_archive())
    destination = tmp_path / "must-not-be-created"
    # Execute only the archive assembled from the maintained shipped payload.
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-I", str(archive)],
        input=json.dumps(
            {
                "action": "prepare",
                "deployment_root": str(destination),
                "publication": {},
            }
        ),
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert result.returncode == 1
    assert record(json.loads(result.stdout))["ok"] is False
    assert result.stderr == ""
    assert not destination.exists()
