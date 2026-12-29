"""Current-beta transaction state and allowlisted local executable observations."""

import copy
import json
import os
import shutil
import subprocess
import sys
import tomllib
import uuid
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Protocol

import pytest

from batocera_gow.host.deployment.registration import copy_template_config
from batocera_gow.host.remote_payload.deployment import (
    beta_activation,
    operation,
)
from batocera_gow.host.remote_payload.deployment.beta_activation import (
    CURRENT_BETA_RUNNER,
)
from batocera_gow.host.remote_payload.deployment.beta_observation import (
    beta_image_identity,
)
from batocera_gow.host.remote_payload.json_data import Json, record
from tests.integration.local.deployment.registration_fixtures import (
    BETA_CONFIG,
    NEW_BETA_RUNNER,
    NEW_BETA_TITLE,
)
from tests.integration.local.deployment.service_fixtures import ServiceFixture

IMAGE = "sha256:" + "c" * 64
CONTAINER_ID = "b" * 64
CONFIG = BETA_CONFIG.replace("WolfBatoceraCurrent44", CURRENT_BETA_RUNNER)


def image_observation() -> dict[str, Json]:
    """Provide an independently declared ordinary44 loaded image observation."""
    return {
        "Id": IMAGE,
        "Architecture": "amd64",
        "Os": "linux",
        "RootFS": {"Type": "layers", "Layers": ["sha256:" + "d" * 64]},
        "Config": {
            "Entrypoint": [
                "/usr/bin/python3",
                "/opt/gow-full-x86/startup.py",
                "--",
                "/opt/gow-full-x86/entrypoint.sh",
            ],
            "Cmd": ["/opt/gow-full-x86/frontend.sh"],
            "Env": ["PATH=/usr/bin"],
            "Labels": {
                "org.opencontainers.image.version": "44",
                "io.gow.full-x86.cpu-variant": "v3",
                "io.gow.full-x86.display-backend": "stock-labwc",
                "io.gow.full-x86.experimental": "true",
                "org.opencontainers.image.revision": "worktree",
                "io.gow.full-x86.build-id": "6" * 32,
            },
        },
    }


class StatReader(Protocol):
    """The genuine unbound Path.stat seam retained before fixture remapping."""

    def __call__(
        self,
        path: Path,
        /,
        *,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        """Observe actual fixture-writer metadata without a privileged owner."""
        ...


class BetaFixture:
    """Route only external executables to finite real local child processes."""

    def __init__(self, path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Create a real temporary config and finite service/executable observations."""
        real_popen = subprocess.Popen
        real_stat = Path.stat
        self.service = ServiceFixture(path, monkeypatch)
        self._configuration(monkeypatch, real_stat)
        service_launch = subprocess.Popen
        self.calls: list[list[str]] = []
        self.sessions: Json = {"success": True, "sessions": []}
        self.lobbies: Json = {"success": True, "lobbies": []}
        self.fail_lobby_query_before_replace = False
        self.container_ids = ""
        self.containers: list[Json] = []
        self.image = image_observation()
        self.references = [
            {
                "ID": IMAGE,
                "Repository": "protected",
                "Tag": "rollback",
                "Digest": "<none>",
            }
        ]
        self.catalogue_fault = ""
        self.image_fault = False
        self.output = path / "process-output.txt"
        self.root = beta_activation.BETA_PARENT / ("gow-beta-" + uuid.uuid4().hex)
        self.deployment = operation.Deployment(self.root, config=self.config)
        self.request: dict[str, Json] = {
            "schema": 1,
            "role": "current-beta-template-copy",
            "transaction_id": self.root.name.removeprefix("gow-beta-"),
            "local": True,
            "allow_session_interruption": False,
            "image": IMAGE,
            "release": "44",
            "cpu_variant": "v3",
            "display_backend": "stock-labwc",
            "adapter_revision": "worktree",
            "build_id": "6" * 32,
            "template_runner": CURRENT_BETA_RUNNER,
            "runner_name": NEW_BETA_RUNNER,
            "title": NEW_BETA_TITLE,
            "image_identity": beta_image_identity(self.image),
            "action": "read-beta-registration",
        }

        fixture_program = str(Path(__file__).with_name("managed_service_fixture.py"))

        def launch(
            args: Sequence[str], *, stdout: int, stderr: int
        ) -> subprocess.Popen[bytes]:
            argv = list(args)
            self.calls.append(argv)
            if argv[0] == "systemctl":
                return service_launch(args, stdout=stdout, stderr=stderr)
            if (
                self.fail_lobby_query_before_replace
                and self.root.exists()
                and argv[-1] == "http://localhost/api/v1/lobbies"
            ):
                child_args = ["restart", "7"]
            else:
                self.output.write_text(self._observation(argv), encoding="utf-8")
                child_args = ["show", str(self.output)]
            command = [
                sys.executable,
                fixture_program,
                "child",
                *child_args,
            ]
            return real_popen(command, stdout=stdout, stderr=stderr)

        monkeypatch.setattr(subprocess, "Popen", launch)

    def _observation(self, argv: list[str]) -> str:
        if argv == ["docker", "image", "inspect", IMAGE]:
            observed = copy.deepcopy(self.image)
            if self.image_fault:
                observed["Architecture"] = "arm64"
            return json.dumps([observed])
        if argv == [
            "docker",
            "image",
            "ls",
            "--all",
            "--no-trunc",
            "--digests",
            "--format",
            "{{json .}}",
        ]:
            return "\n".join(json.dumps(value) for value in self.references)
        if argv == ["docker", "ps", "-aq", "--no-trunc"]:
            return self.container_ids
        if argv == ["docker", "inspect", CONTAINER_ID]:
            return json.dumps(self.containers)
        if argv[0] == "curl" and argv[-1].startswith("http://localhost/api/v1/"):
            endpoint = argv[-1].rsplit("/", 1)[-1]
            if endpoint == "sessions":
                payload = self.sessions
            elif endpoint == "lobbies":
                payload = self.lobbies
            else:
                assert endpoint == "profiles"
                payload = self.profiles()
            return json.dumps(payload)
        raise AssertionError(argv)

    def _configuration(
        self,
        monkeypatch: pytest.MonkeyPatch,
        real_stat: "StatReader",
    ) -> None:
        self.config = self.service.root / "cfg/config.toml"
        self.config.parent.mkdir()
        self.config.write_text(CONFIG, encoding="utf-8")
        self.config.chmod(0o640)
        os.setxattr(self.config, "user.gow-beta-test", b"preserved")
        mapped_stat = Path.stat

        def file_stat(value: Path, *, follow_symlinks: bool = True) -> os.stat_result:
            # Service files model root-owned /etc and /nix; the config remains
            # actually owned by this fixture's ordinary writer for real chown.
            selected = real_stat if value == self.config else mapped_stat
            return selected(value, follow_symlinks=follow_symlinks)

        monkeypatch.setattr(Path, "stat", file_stat)

    def profiles(self) -> dict[str, Json]:
        """Expose only the catalogue bytes this process fixture would reload."""
        value = record(tomllib.loads(self.config.read_text(encoding="utf-8")))
        profiles = value["profiles"]
        assert isinstance(profiles, list)
        for profile in profiles:
            assert isinstance(profile, dict)
            apps = profile.get("apps", [])
            assert isinstance(apps, list)
            for index, app in enumerate(apps):
                assert isinstance(app, dict)
                app["id"] = str(1000 + index)
                if (
                    self.service.properties["MainPID"] == "346"
                    and self.catalogue_fault == "protected"
                ):
                    app["title"] = "unexpected protected mutation"
        return {"success": True, "profiles": profiles}

    def busy(self) -> None:
        """Report a session, lobby and paused runner through external adapters."""
        self.sessions = {"success": True, "sessions": [{"id": "stream"}]}
        self.lobbies = {"success": True, "lobbies": [{"id": "active"}]}
        self.container_ids = CONTAINER_ID + "\n"
        self.containers = [
            {
                "Id": CONTAINER_ID,
                "Name": "/Batocera_123456789",
                "State": {"Running": True, "Paused": True},
            }
        ]

    def prepare(self) -> dict[str, Json]:
        """Read actual dispatch and build the formatting-preserved template copy."""
        prepared = self.deployment.dispatch(self.request)
        self.request.update(
            action="activate-beta-copy",
            expected_config=prepared["config"],
            config_pin=prepared["config_pin"],
            service=prepared["service"],
            expected_profiles=prepared["profiles"],
            image_references=prepared["image_references"],
            config=copy_template_config(
                text=CONFIG,
                image=IMAGE,
                template_runner=CURRENT_BETA_RUNNER,
                runner_name=NEW_BETA_RUNNER,
                title=NEW_BETA_TITLE,
            ),
        )
        return prepared


@pytest.fixture
def beta(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[BetaFixture]:
    """Keep every mutation in fresh disposable owned filesystem state."""
    fixture = BetaFixture(tmp_path, monkeypatch)
    try:
        yield fixture
    finally:
        if fixture.root.exists():
            shutil.rmtree(fixture.root)
