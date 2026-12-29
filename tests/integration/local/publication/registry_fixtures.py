"""Owned selected application evidence and registry process observations."""

import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.host.publication import commands
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json
from batocera_gow.runtime.selection import profile_selection

SHA = "a" * 40
IMAGE_ID = "sha256:" + "b" * 64
DIGEST = "sha256:" + "c" * 64
BUILD_ID = "6" * 32
IMMUTABLE_REF = REPOSITORY + ":batocera-v43.1-generic-build-" + BUILD_ID
LATEST = REPOSITORY + ":latest"
RELEASE43 = REPOSITORY + ":batocera-v43.1"
POLICY: dict[str, Json] = {
    "releases": [
        {"release": "43.1", "default_variant": "generic"},
        {"release": "44", "default_variant": "v3"},
    ]
}


class RegistryFixture:
    """Stateful registry/config observations, with failure at each process stage."""

    def __init__(self) -> None:
        """Keep an independently published default and an unpushed local candidate."""
        self.calls: list[tuple[str, ...]] = []
        self.tags: dict[str, str] = {}
        self.registry: dict[str, str] = {LATEST: "sha256:" + "0" * 64}
        self.configs: dict[str, str] = {"sha256:" + "0" * 64: "sha256:" + "9" * 64}
        self.labels: dict[str, dict[str, Json]] = {
            "sha256:" + "9" * 64: {
                "org.opencontainers.image.version": "43.1",
                "io.gow.full-x86.cpu-variant": "generic",
                "io.gow.full-x86.display-backend": "xwayland-openbox",
                "org.opencontainers.image.revision": "d" * 40,
                "io.gow.full-x86.input.sha256": "4" * 64,
                "io.gow.full-x86.source.kind": "git",
                "io.gow.full-x86.build-id": BUILD_ID,
            }
        }
        self.image_labels: dict[str, Json] = {}
        self.null_labels: set[str] = set()
        self.dirty: bool = False
        self.fail_push: str | None = None
        self.fail_tag: str | None = None
        self.fail_verify: str | None = None
        self.wrong_digest: str | None = None
        self.mutate_failed_push: bool = False
        self.inspect_errors: dict[str, str] = {}
        self.push_digest: str = DIGEST

    def _image(self, command: list[str]) -> str:
        reference = command[-1]
        image = self.configs.get(
            reference.split("@")[-1], self.tags.get(reference, IMAGE_ID)
        )
        if command[4] == "{{json .Config.Labels}}":
            return (
                "null"
                if image in self.null_labels
                else json.dumps(self.labels.get(image, self.image_labels))
            )
        return image

    def __call__(
        self, args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        """Model only external process data; all publisher decisions run unchanged."""
        assert stdin is None
        del check
        self.calls.append(tuple(args))
        command = list(args)
        value = ""
        if command[:2] == ["git", "rev-parse"]:
            value = SHA
        elif command[:2] == ["git", "status"]:
            value = " M source.py" if self.dirty else ""
        elif command[:3] == ["docker", "image", "inspect"]:
            value = self._image(command)
        elif command[:3] == ["docker", "manifest", "inspect"]:
            return self._manifest(command)
        elif command[:2] == ["docker", "tag"]:
            if command[-1] == self.fail_tag:
                message = "tag failed"
                raise commands.DeliveryError(message)
            self.tags[command[-1]] = command[-2]
        elif command[:2] == ["docker", "push"]:
            self._push(command[-1])
        elif command[:2] == ["docker", "pull"]:
            reference = command[-1]
            if reference in self.registry:
                self.tags.setdefault(reference, self.configs[self.registry[reference]])
        else:
            raise AssertionError(command)
        return subprocess.CompletedProcess(command, 0, value, "")

    def _manifest(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        reference = command[-1]
        if reference in self.inspect_errors:
            return subprocess.CompletedProcess(
                command, 1, "", self.inspect_errors[reference]
            )
        if reference == self.fail_verify and reference in self.pushed():
            return subprocess.CompletedProcess(command, 1, "", "unauthorized")
        if reference not in self.registry:
            return subprocess.CompletedProcess(command, 1, "", "manifest unknown")
        value = json.dumps({"Descriptor": {"digest": self.registry[reference]}})
        return subprocess.CompletedProcess(command, 0, value, "")

    def _push(self, reference: str) -> None:
        if reference == self.fail_push and not self.mutate_failed_push:
            message = "push failed"
            raise commands.DeliveryError(message)
        digest = (
            "sha256:" + "d" * 64 if reference == self.wrong_digest else self.push_digest
        )
        self.registry[reference] = digest
        self.configs[digest] = self.tags[reference]
        if reference == self.fail_push:
            message = "reply lost after mutation"
            raise commands.DeliveryError(message)

    def pushed(self) -> list[str]:
        """Return actual attempted registry writes, in process order."""
        return [call[-1] for call in self.calls if call[:2] == ("docker", "push")]


def write_build(
    *,
    root: Path,
    output: Path,
    registry: RegistryFixture,
    profile: str = "batocera-v43.1-generic",
    worktree: bool = False,
) -> dict[str, Json]:
    """Supply real source/staged trees and independently labelled candidate metadata."""
    selection = profile_selection(profile)
    runtime = output / "runtime"
    (runtime / "batocera_gow/runtime").mkdir(parents=True, exist_ok=True)
    (runtime / "batocera_gow/runtime/app.py").write_text(
        '"""Staged application."""\n', encoding="utf-8"
    )
    (runtime / "image-selection.json").write_text(
        json.dumps(selection.record()), encoding="utf-8"
    )
    source_runtime = root / "src/batocera_gow/runtime"
    source_runtime.mkdir(parents=True, exist_ok=True)
    (source_runtime / "app.py").write_text(
        '"""Staged application."""\n', encoding="utf-8"
    )
    kind = "worktree" if worktree else "git"
    revision = "worktree" if worktree else SHA
    manifest: dict[str, Json] = {
        "schema": 2,
        "status": "success",
        "inventory_verified": True,
        **selection.record(),
        "source_kind": kind,
        "build_id": BUILD_ID,
        "adapter_revision": revision,
        "local_image": "batocera-gow-full-experiment:"
        + selection.immutable_tag(BUILD_ID),
        "image_id": IMAGE_ID,
        "input_sha256": "4" * 64,
        "input_md5": "5" * 32,
    }
    registry.image_labels = {
        "org.opencontainers.image.version": selection.release,
        "io.gow.full-x86.cpu-variant": selection.cpu_variant,
        "io.gow.full-x86.display-backend": selection.display_backend,
        "org.opencontainers.image.revision": revision,
        "io.gow.full-x86.source.kind": kind,
        "io.gow.full-x86.input.sha256": "4" * 64,
        "io.gow.full-x86.input.md5": "5" * 32,
        "io.gow.full-x86.build-id": BUILD_ID,
        "io.gow.full-x86.experimental": "true",
    }
    (output / "build-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (root / "SOURCE.md").write_text(
        "Recipient source and build directions.\n", encoding="utf-8"
    )
    sources: dict[str, Json] = {
        "schema": 1,
        "selections": {
            profile: {
                "input_sha256": "4" * 64,
                "recipient_directions": "SOURCE.md",
                "source_tree": "https://example.invalid/source",
                "build_directions": "https://example.invalid/build",
                "exact_binary_revision_known": False,
                "preserved_notices": ["/NOTICE"],
                "dependency_directions": "SOURCE.md",
            }
        },
    }
    (root / "build-assets/publication-sources.json").write_text(
        json.dumps(sources), encoding="utf-8"
    )
    (output / "stock-manifest.json").write_text(
        json.dumps(
            {
                "schema": 2,
                "entries": {"/NOTICE": {"type": 32768, "size": 12}},
            }
        ),
        encoding="utf-8",
    )
    return manifest
