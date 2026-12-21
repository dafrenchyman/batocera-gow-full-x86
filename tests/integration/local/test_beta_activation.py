"""Current-beta transactions through real TOML, owned files and process fixtures.

External catalogue and daemon observations are finite local fixtures. These tests
never establish actual Wolf activation, image residency or client acceptance.
"""

import copy
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tomllib
import uuid
import zipfile
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Protocol

import pytest

from batocera_gow.host import remote
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publish import SystemRunner
from batocera_gow.host.registration import copy_template_config
from batocera_gow.host.remote_payload import beta_activation, operations
from batocera_gow.host.remote_payload.activity import ActivityError
from batocera_gow.host.remote_payload.beta_activation import (
    CURRENT_BETA_RUNNER,
    BetaActivationError,
    beta_image_identity,
)
from batocera_gow.host.remote_payload.json_data import Json, decode, record
from batocera_gow.host.remote_payload.managed_wolf import (
    ManagedServiceError,
    capture_fixed,
)
from tests.integration.local.publication_fixtures import (
    publication_build,
    publication_receipt,
)
from tests.integration.local.test_managed_wolf import ServiceFixture
from tests.integration.local.test_registration import (
    BETA_CONFIG,
    NEW_BETA_RUNNER,
    NEW_BETA_TITLE,
)

_IMAGE = "sha256:" + "c" * 64
_CONTAINER_ID = "b" * 64
_CONFIG = BETA_CONFIG.replace("WolfBatoceraCurrent44", CURRENT_BETA_RUNNER)


def image_observation() -> dict[str, Json]:
    """Provide an independently declared ordinary44 loaded image observation."""
    return {
        "Id": _IMAGE,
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
                "ID": _IMAGE,
                "Repository": "protected",
                "Tag": "rollback",
                "Digest": "<none>",
            }
        ]
        self.catalogue_fault = ""
        self.image_fault = False
        self.output = path / "process-output.txt"
        self.root = beta_activation.BETA_PARENT / ("gow-beta-" + uuid.uuid4().hex)
        self.deployment = operations.Deployment(self.root, config=self.config)
        self.request: dict[str, Json] = {
            "schema": 1,
            "role": "current-beta-template-copy",
            "transaction_id": self.root.name.removeprefix("gow-beta-"),
            "local": True,
            "allow_session_interruption": False,
            "image": _IMAGE,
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
        if argv == ["docker", "image", "inspect", _IMAGE]:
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
        if argv == ["docker", "inspect", _CONTAINER_ID]:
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
        self.config.write_text(_CONFIG, encoding="utf-8")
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
        self.container_ids = _CONTAINER_ID + "\n"
        self.containers = [
            {
                "Id": _CONTAINER_ID,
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
                text=_CONFIG,
                image=_IMAGE,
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


@pytest.mark.parametrize("busy", [False, True], ids=["idle", "authorized-busy"])
def test_current_beta_copy_routes_without_generic_prepare_and_preserves_backup(
    beta: BetaFixture, *, busy: bool
) -> None:
    """Append one real TOML app, restart the managed unit once and read back."""
    if busy:
        beta.busy()
        beta.request["allow_session_interruption"] = True
    prepared = beta.prepare()
    assert not beta.root.exists()
    assert prepared["home_created"] is False
    original = beta.config.stat()
    result = beta.deployment.dispatch(beta.request)
    assert result["changed"] is True
    assert result["normal_startup_observed"] is False
    assert result["app_id"] == "1001"
    assert not Path(str(result["native_home"])).exists()
    assert (beta.root / "config.toml.before").read_text(encoding="utf-8") == _CONFIG
    assert beta.config.stat().st_ino != original.st_ino
    assert stat.S_IMODE(beta.config.stat().st_mode) == 0o640
    assert result["image_references_unchanged"] is True
    assert result["metadata_unchanged"] is True
    assert result["config"] == beta.config.read_text(encoding="utf-8")
    assert os.getxattr(beta.config, "user.gow-beta-test") == b"preserved"
    journal = record(
        decode((beta.root / "activation-private.json").read_text(encoding="utf-8"))
    )
    assert journal["status"] == "completed"
    assert journal["restart"] == "completed"
    assert journal["rollback"] == "not-attempted"
    assert [
        call for call in beta.calls if call[0] == "systemctl" and call[1] == "restart"
    ] == [["systemctl", "restart", "wolf.service"]]
    assert not any(
        call[:2] in [["docker", "restart"], ["docker", "pull"], ["docker", "run"]]
        for call in beta.calls
    )


@pytest.mark.parametrize("activity", ["session", "lobby", "paused-runner"])
@pytest.mark.parametrize("phase", ["preflight", "activation"])
def test_beta_busy_without_authorization_defers_without_effects(
    beta: BetaFixture, activity: str, phase: str
) -> None:
    """Both preflight and activation refuse busy Wolf without authorization."""
    if phase == "activation":
        beta.prepare()
    beta.busy()
    if activity != "session":
        beta.sessions = []
    if activity != "lobby":
        beta.lobbies = []
    if activity != "paused-runner":
        beta.container_ids = ""
    with pytest.raises(ActivityError, match="activation deferred"):
        beta.deployment.dispatch(beta.request)
    assert beta.config.read_text(encoding="utf-8") == _CONFIG
    assert not beta.root.exists()
    assert not any(call[:2] == ["systemctl", "restart"] for call in beta.calls)


@pytest.mark.parametrize(
    "fault",
    [
        "api-failed",
        "api-invalid",
        "api-row-invalid",
        "id-invalid",
        "inspect-missing",
        "state-invalid",
    ],
)
@pytest.mark.parametrize("phase", ["preflight", "activation"])
def test_beta_interruption_authorization_does_not_waive_activity_observation(
    beta: BetaFixture, fault: str, phase: str
) -> None:
    """Valid busy data must not mask an unavailable or malformed observation."""
    beta.request["allow_session_interruption"] = True
    if phase == "activation":
        beta.prepare()
    beta.busy()
    if fault == "api-failed":
        beta.lobbies = {"success": False, "lobbies": []}
    elif fault == "api-invalid":
        beta.lobbies = {"success": "true", "lobbies": []}
    elif fault == "api-row-invalid":
        beta.lobbies = {"success": True, "lobbies": [None]}
    elif fault == "id-invalid":
        beta.container_ids = "not-a-container-id"
    elif fault == "inspect-missing":
        beta.containers = []
    else:
        beta.containers = [{"Id": _CONTAINER_ID, "Name": "/Batocera_123456789"}]
    with pytest.raises((ActivityError, BetaActivationError), match=r"(?i)activity"):
        beta.deployment.dispatch(beta.request)
    assert beta.config.read_text(encoding="utf-8") == _CONFIG
    assert not beta.root.exists()
    assert not any(call[:2] == ["systemctl", "restart"] for call in beta.calls)


def test_beta_lost_activity_query_before_replace_preserves_original_error(
    beta: BetaFixture,
) -> None:
    """Even after admission, a failed activity query cannot be treated as busy."""
    beta.request["allow_session_interruption"] = True
    beta.busy()
    beta.prepare()
    beta.fail_lobby_query_before_replace = True
    with pytest.raises(ManagedServiceError) as caught:
        beta.deployment.dispatch(beta.request)
    assert caught.value.facts["status"] == 7
    assert beta.config.read_text(encoding="utf-8") == _CONFIG
    assert not (beta.root / "config.toml.before").exists()
    journal = record(
        decode((beta.root / "activation-private.json").read_text(encoding="utf-8"))
    )
    assert journal["status"] == "failed"
    assert journal["config_replaced"] is False
    assert journal["restart"] == "not-entered"
    assert record(record(journal["original_failure"])["facts"])["status"] == 7
    assert not any(call[:2] == ["systemctl", "restart"] for call in beta.calls)


@pytest.mark.parametrize("authorization", [None, "true", 1, 0, [], {}])
@pytest.mark.parametrize("phase", ["preflight", "activation"])
def test_beta_payload_requires_strict_boolean_authorization(
    beta: BetaFixture, authorization: Json, phase: str
) -> None:
    """Reject non-boolean authorization before reading any effect prerequisites."""
    if phase == "activation":
        beta.prepare()
    beta.request["allow_session_interruption"] = authorization
    beta.calls.clear()
    with pytest.raises(BetaActivationError, match="boolean"):
        beta.deployment.dispatch(beta.request)
    assert beta.calls == []
    assert not beta.root.exists()


def test_beta_payload_requires_authorization_field(beta: BetaFixture) -> None:
    """Omission on the checked request is distinct from the client's default false."""
    del beta.request["allow_session_interruption"]
    with pytest.raises(BetaActivationError, match="boolean"):
        beta.deployment.dispatch(beta.request)
    assert beta.calls == []
    assert not beta.root.exists()


@pytest.mark.parametrize(
    "fault",
    [
        "schema",
        "role",
        "token",
        "template",
        "local",
        "path",
        "home",
        "image-changed",
        "inactive",
        "image",
        "changed-config",
        "config-mode",
        "service-changed",
        "references",
        "capacity",
    ],
)
def test_beta_preflight_and_freshness_refuse_without_effects(
    beta: BetaFixture, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Refused authority and source changes precede replacement or restart."""
    if fault in {
        "changed-config",
        "config-mode",
        "service-changed",
        "image-changed",
        "references",
        "capacity",
    }:
        beta.prepare()
    beta.request["allow_session_interruption"] = True
    beta.busy()
    changes: dict[str, dict[str, Json]] = {
        "schema": {"schema": True},
        "role": {"role": "arbitrary-command"},
        "token": {"transaction_id": "f" * 32},
        "template": {"template_runner": "WolfExperimental"},
        "local": {"local": False},
    }
    if fault in changes:
        beta.request.update(changes[fault])
    elif fault == "path":
        beta.deployment.root = beta.root.with_name("foreign")
    elif fault == "home":
        home = beta.service.root / "profile-data/beta" / NEW_BETA_RUNNER
        home.mkdir(parents=True)
        (home / "keep").write_text("protected", encoding="utf-8")
    elif fault == "inactive":
        beta.service.properties["ActiveState"] = "inactive"
    elif fault in {"image", "image-changed"}:
        beta.image_fault = True
    elif fault == "capacity":

        def unavailable(path: Path) -> dict[str, object]:
            raise OSError(5, "private capacity observation unavailable", str(path))

        monkeypatch.setattr(beta_activation, "storage_observation", unavailable)
    else:
        changes_after_preflight: dict[str, Callable[[], object]] = {
            "changed-config": lambda: beta.config.write_text(
                _CONFIG + "\n# operator edit\n", encoding="utf-8"
            ),
            "config-mode": lambda: beta.config.chmod(0o600),
            "service-changed": lambda: beta.service.unit.chmod(0o600),
            "references": lambda: beta.references[0].update(Tag="changed"),
        }
        changes_after_preflight[fault]()
    before = beta.config.read_bytes()
    with pytest.raises(
        (BetaActivationError, ManagedServiceError, ValueError, RuntimeError, OSError)
    ):
        beta.deployment.dispatch(beta.request)
    assert beta.config.read_bytes() == before
    assert not beta.root.exists()
    assert not any(call[:2] == ["systemctl", "restart"] for call in beta.calls)


@pytest.mark.parametrize("fault", ["restart", "catalogue", "publication"])
def test_beta_partial_effects_keep_original_failure_backup_and_no_retry(
    beta: BetaFixture, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Post-replace failure retains the backup without rollback or restart retry."""
    beta.prepare()
    beta.request["allow_session_interruption"] = True
    beta.busy()
    if fault == "restart":
        beta.service.restart_status = 7
    elif fault == "catalogue":
        beta.catalogue_fault = "protected"
    else:
        real_sync = os.fsync

        def fail_after_restart(descriptor: int) -> None:
            if beta.service.properties["MainPID"] == "346":
                raise OSError(5, "private publication failure")
            real_sync(descriptor)

        monkeypatch.setattr(os, "fsync", fail_after_restart)
    with pytest.raises((ManagedServiceError, BetaActivationError, OSError)) as caught:
        beta.deployment.dispatch(beta.request)
    assert beta.config.read_text(encoding="utf-8") == beta.request["config"]
    assert (beta.root / "config.toml.before").read_text(encoding="utf-8") == _CONFIG
    journal = record(
        decode((beta.root / "activation-private.json").read_text(encoding="utf-8"))
    )
    assert journal["status"] == ("entered" if fault == "publication" else "failed")
    assert journal["config_replaced"] is True
    assert journal["rollback"] == "not-attempted"
    if fault == "restart":
        assert record(record(journal["original_failure"])["facts"])["status"] == 7
    if fault == "publication":
        assert any("publication also failed" in note for note in caught.value.__notes__)
    assert sum(call[:2] == ["systemctl", "restart"] for call in beta.calls) == 1


@pytest.mark.parametrize("entry", ["sdk", "cli"])
def test_remote_client_uses_real_beta_transaction_and_private_receipt(
    beta: BetaFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    entry: str,
) -> None:
    """The maintained client sends the exact image and copy through real dispatch."""
    (tmp_path / ".git").mkdir()
    output = tmp_path / "output/gow-full-x86"
    output.mkdir(parents=True)
    receipt = publication_receipt(revision="a" * 40, digest="sha256:" + "a" * 64)
    artifact = publication_build(receipt)
    artifact.update(
        image_id=_IMAGE,
        adapter_revision="worktree",
        source_kind="worktree",
        build_id="6" * 32,
        local_image="batocera-gow-full-experiment:batocera-v44-v3-build-" + "6" * 32,
        release="44",
        cpu_variant="v3",
        display_backend="stock-labwc",
    )
    (output / "build-manifest.json").write_text(json.dumps(artifact), encoding="utf-8")
    paths = ProjectPaths(tmp_path, deployment_root=str(beta.root))

    def runner(
        args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        assert args == ["docker", "image", "inspect", _IMAGE]
        assert stdin is None
        assert check
        observed = capture_fixed(args, timeout=10)
        return subprocess.CompletedProcess(
            args=args, returncode=0, stdout=observed, stderr=""
        )

    client = remote.Remote(
        transport=beta.deployment.dispatch,
        paths=paths,
        runner=runner,
        content_roots=None,
        selection=remote.DeliverySelection(local=True),
    )
    if entry == "cli":
        beta.busy()

        def transport(
            owner: remote.SSHTransport,
            request: dict[str, Json],
        ) -> dict[str, Json]:
            assert owner.deployment_root == str(beta.root)
            return beta.deployment.dispatch(request)

        def command(
            _owner: SystemRunner,
            args: Sequence[str],
            *,
            stdin: str | None = None,
            check: bool = True,
        ) -> subprocess.CompletedProcess[str]:
            return runner(args, stdin=stdin, check=check)

        monkeypatch.setattr(remote.SSHTransport, "__call__", transport)
        monkeypatch.setattr(SystemRunner, "__call__", command)
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "batocera-gow-remote",
                "--register-copy",
                "--allow-session-interruption",
                "--local",
                "--project-root",
                str(tmp_path),
                "--deployment-root",
                str(beta.root),
                "--ssh-target",
                "fixture-host",
                "--template-runner",
                CURRENT_BETA_RUNNER,
                "--runner-name",
                NEW_BETA_RUNNER,
                "--title",
                NEW_BETA_TITLE,
            ],
        )
        assert remote.main() == 0
        summary = record(decode(capsys.readouterr().out))
        assert summary["registered"] is True
        assert summary["normal_startup_observed"] is False
        evidence = Path(str(summary["private_evidence"]))
    else:
        result = client.register_template(
            template_runner=CURRENT_BETA_RUNNER,
            runner_name=NEW_BETA_RUNNER,
            title=NEW_BETA_TITLE,
        )
        evidence = Path(str(result["client_evidence"]))
    try:
        journal = record(decode(evidence.read_text(encoding="utf-8")))
        assert journal["status"] == "completed"
        assert journal["allow_session_interruption"] is (entry == "cli")
        assert [
            call for call in beta.calls if call[:2] == ["systemctl", "restart"]
        ] == [["systemctl", "restart", "wolf.service"]]
        assert stat.S_IMODE(evidence.stat().st_mode) == 0o600
        assert stat.S_IMODE(evidence.parent.stat().st_mode) == 0o700
    finally:
        shutil.rmtree(evidence.parent)


def test_payload_zip_has_unique_members_and_installed_cli_help(tmp_path: Path) -> None:
    """Installed help and the stdlib payload have no duplicate package initializer."""
    with zipfile.ZipFile(io.BytesIO(remote.payload_archive())) as archive:
        names = archive.namelist()
        assert len(names) == len(set(names))
        assert "batocera_gow/host/remote_payload/beta_activation.py" in names
    result = subprocess.run(
        [sys.executable, "-m", "batocera_gow.host.remote", "--help"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--register-copy" in result.stdout
    assert "--template-runner" in result.stdout
    assert "--allow-session-interruption" in result.stdout


@pytest.mark.parametrize(
    "arguments",
    [
        ["--register-copy"],
        ["--register-copy", "--local"],
        ["--prepare", "--template-runner", CURRENT_BETA_RUNNER],
        ["--prepare", "--allow-session-interruption"],
        [
            "--register-copy",
            "--local",
            "--template-runner",
            CURRENT_BETA_RUNNER,
            "--runner-name",
            NEW_BETA_RUNNER,
            "--title",
            NEW_BETA_TITLE,
            "--allow-session-interruptio",
        ],
        ["--register", "--allow-session-interruption"],
        ["--inspect-session", "--allow-session-interruption"],
        ["--collect-logs", "--allow-session-interruption"],
    ],
)
def test_cli_refuses_incomplete_or_cross_action_copy_before_ssh(
    tmp_path: Path, arguments: list[str]
) -> None:
    """Public parser cannot expose an incomplete or accidentally generic copy route."""
    result = subprocess.run(  # noqa: S603  # Only declared parser-refusal arguments.
        [sys.executable, "-m", "batocera_gow.host.remote", *arguments],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2
    assert "--register-copy" in result.stderr
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "mutation",
    [
        {"release": "43.1"},
        {"cpu_variant": "generic"},
        {"display_backend": "xwayland-openbox"},
        {"argv": ["untrusted-executable"]},
        {"deployment_root": "/untrusted"},
    ],
)
def test_beta_rejects_other_selection_or_executable_request(
    beta: BetaFixture,
    mutation: dict[str, Json],
) -> None:
    """Request metadata cannot broaden the current44 copy into a root endpoint."""
    beta.request.update(mutation)
    with pytest.raises(BetaActivationError, match="transaction identity"):
        beta.deployment.dispatch(beta.request)
    assert not beta.root.exists()
    assert beta.config.read_text(encoding="utf-8") == _CONFIG
    assert beta.calls == []


@pytest.mark.parametrize(
    "fault", ["source", "candidate", "unicode", "symlink", "writable"]
)
def test_beta_toml_bounds_and_source_policy_precede_effects(
    beta: BetaFixture,
    fault: str,
) -> None:
    """Oversize or unsafe documents refuse before allocation or service mutation."""
    if fault in {"candidate", "unicode"}:
        beta.prepare()
        beta.request["config"] = (
            "é" * (2 * 1024**2 + 1) if fault == "unicode" else "x" * (4 * 1024**2 + 1)
        )
    elif fault == "source":
        beta.config.write_bytes(b"x" * (4 * 1024**2 + 1))
    elif fault == "symlink":
        target = beta.config.with_name("protected.toml")
        beta.config.rename(target)
        beta.config.symlink_to(target)
    else:
        beta.config.chmod(0o666)
    before = beta.config.read_bytes()
    with pytest.raises(BetaActivationError):
        beta.deployment.dispatch(beta.request)
    assert beta.config.read_bytes() == before
    assert not beta.root.exists()
    assert not any(call[:2] == ["systemctl", "restart"] for call in beta.calls)
