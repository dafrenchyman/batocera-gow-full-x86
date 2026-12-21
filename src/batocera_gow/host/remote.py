"""Deliver ephemeral checked source for owned Wolf deployment operations."""

import argparse
import base64
import io
import json
import os
import re
import shlex
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.native_delivery import local_evidence_admission
from batocera_gow.host.output_retention import evidence_directory
from batocera_gow.host.publish import (
    CommandRunner,
    DeliveryError,
    SystemRunner,
    atomic_json,
    read_json,
    selected_output,
)
from batocera_gow.host.registration import (
    RegistrationError,
    copy_template_config,
    transform_config,
    without_experiment,
)
from batocera_gow.host.remote_payload.beta_activation import (
    BETA_PARENT,
    beta_failure,
    beta_image_identity,
)
from batocera_gow.host.remote_payload.contracts import (
    NATIVE_HOME,
    PROFILE,
    REPOSITORY,
    RUNNER,
    TITLE,
    UI_REVISION,
)
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from batocera_gow.host.remote_payload.privacy import sanitize
from batocera_gow.host.remote_payload.publication import validate_receipt
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.ssh_config import SettingsError, SSHConfig
from batocera_gow.provenance import BUILD_MANIFEST_SCHEMA
from batocera_gow.runtime.mounted_media import ContentRoots
from batocera_gow.runtime.selection import ImageSelection

if TYPE_CHECKING:
    import subprocess


class Transport(Protocol):
    """Borrowed JSON request boundary, independently replaceable in local tests."""

    def __call__(self, request: dict[str, Json]) -> dict[str, Json]:
        """Return a checked response without retaining private request bytes."""
        ...


def payload_archive() -> bytes:
    """Package only checked stdlib source, never settings, secrets or request data."""
    source = files("batocera_gow.host.remote_payload")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for package in (
            "batocera_gow",
            "batocera_gow/host",
            "batocera_gow/host/remote_payload",
            "batocera_gow/runtime",
            "batocera_gow/runtime/diagnostics",
        ):
            archive.writestr(package + "/__init__.py", "")
        for name in (
            "activation.py",
            "activity.py",
            "contracts.py",
            "json_data.py",
            "publication.py",
            "privacy.py",
            "operations.py",
            "beta_template.py",
            "beta_activation.py",
            "managed_wolf.py",
        ):
            archive.writestr(
                "batocera_gow/host/remote_payload/" + name,
                source.joinpath(name).read_bytes(),
            )
        runtime = files("batocera_gow.runtime")
        for name in ("selection.py", "integration_cases.py"):
            archive.writestr(
                "batocera_gow/runtime/" + name, runtime.joinpath(name).read_bytes()
            )
        host = files("batocera_gow.host")
        for name in (
            "native_remote.py",
            "native_image_archive.py",
            "qualification_process.py",
            "parent_input_remote.py",
            "development_remote.py",
            "audio_health.py",
            "cleanup_target.py",
            "output_references.py",
            "renderer_provider_remote.py",
        ):
            archive.writestr(
                "batocera_gow/host/" + name, host.joinpath(name).read_bytes()
            )
        diagnostics = files("batocera_gow.runtime.diagnostics")
        for name in ("renderer_provider.py", "renderer_provider_contract.py"):
            archive.writestr(
                "batocera_gow/runtime/diagnostics/" + name,
                diagnostics.joinpath(name).read_bytes(),
            )
        archive.writestr("__main__.py", source.joinpath("launcher.py").read_bytes())
    return buffer.getvalue()


class SSHTransport:
    """Execute checked source ephemerally; stdin is the sole private request channel."""

    def __init__(
        self,
        config: SSHConfig,
        paths: ProjectPaths,
        deployment_root: str,
        runner: CommandRunner,
    ) -> None:
        """Borrow target/process settings and an explicitly owned remote root."""
        paths.assert_remote(deployment_root)
        paths.assert_remote(NATIVE_HOME, native_home=True)
        self.config: SSHConfig
        self.paths: ProjectPaths
        self.deployment_root: str
        self.runner: CommandRunner
        self.config, self.paths, self.deployment_root, self.runner = (
            config,
            paths,
            deployment_root,
            runner,
        )
        self.last_exchange: subprocess.CompletedProcess[str] | None = None

    def __call__(self, request: dict[str, Json]) -> dict[str, Json]:
        """Send one bounded-memory JSON request and discard arbitrary failure output."""
        self.paths.assert_remote(self.deployment_root)
        self.last_exchange = None
        bootstrap = (
            files("batocera_gow.host.remote_payload")
            .joinpath("bootstrap.py")
            .read_text(encoding="utf-8")
        )
        archive = base64.b64encode(payload_archive()).decode("ascii")
        command = "sudo -n python3 -I -c " + shlex.quote(bootstrap)
        result = self.runner(
            [*self.config.argv(), command],
            stdin=archive
            + "\n"
            + json.dumps(
                {**request, "deployment_root": self.deployment_root},
            ),
            check=False,
        )
        self.last_exchange = result
        if result.returncode:
            message = (
                "SSH or remote operation failed; check configured resources "
                "and prerequisites"
            )
            raise DeliveryError(message)
        try:
            response = record(decode(result.stdout))
            result_value = record(response.get("result"))
        except (TypeError, ValueError) as error:
            message = "invalid or unsuccessful remote response"
            raise DeliveryError(message) from error
        if response.get("ok") is not True:
            message = "remote operation refused"
            raise DeliveryError(message)
        return result_value


def build_artifact(output: Path) -> dict[str, Json]:
    """Require the verified immutable committed or worktree build manifest."""
    value = read_json(output / "build-manifest.json")
    revision = text(value.get("adapter_revision", ""))
    source_kind = value.get("source_kind", "git")
    try:
        selection = ImageSelection.from_record(value)
    except ValueError as error:
        message = "a verified experimental build manifest is required"
        raise DeliveryError(message) from error
    source_valid = (source_kind == "worktree" and revision == "worktree") or (
        source_kind == "git" and bool(re.fullmatch("[0-9a-f]{40}", revision))
    )
    build_id = text(value.get("build_id", ""))
    source_valid = source_valid and bool(re.fullmatch("[0-9a-f]{32}", build_id))
    expected_tag = selection.immutable_tag(build_id) if source_valid else ""
    if (
        value.get("schema") != BUILD_MANIFEST_SCHEMA
        or value.get("status") != "success"
        or value.get("inventory_verified") is not True
        or not source_valid
        or not re.fullmatch("sha256:[0-9a-f]{64}", text(value.get("image_id", "")))
        or value.get("local_image") != "batocera-gow-full-experiment:" + expected_tag
    ):
        message = (
            "a verified experimental build manifest is required for local deployment"
        )
        raise DeliveryError(message)
    return value


def publication(output: Path, *, project_root: Path) -> dict[str, Json]:
    """Require complete committed publication bound to the selected exact build."""
    try:
        build = build_artifact(output)
        evidence = evidence_directory(project_root, output / "build-manifest.json")
        value = validate_receipt(
            read_json(evidence / "publication-manifest.json"), committed_only=True
        )
        expected = {
            **ImageSelection.from_record(build).record(),
            "adapter_revision": build["adapter_revision"],
            "source_kind": build["source_kind"],
            "build_id": build["build_id"],
            "image_id": build["image_id"],
            "input_sha256": build["input_sha256"],
            "input_md5": build["input_md5"],
        }
    except (KeyError, TypeError, ValueError) as error:
        message = (
            "a verified complete publication manifest matching selected build "
            "is required"
        )
        raise DeliveryError(message) from error
    if any(value.get(key) != item for key, item in expected.items()):
        message = "Publication disagrees with selected exact build"
        raise DeliveryError(message)
    return value


def _beta_evidence(path: Path, value: dict[str, Json]) -> None:
    """Replace one private client receipt inside its fresh owner-only directory."""
    temporary = path.with_name(path.name + ".partial")
    descriptor = os.open(
        temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
    )
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


@dataclass(frozen=True)
class DeliverySelection:
    """Select delivery authority and optional exact retained build evidence."""

    local: bool = False
    build_manifest: Path | None = None


class Remote:
    """Coordinate delivery with explicitly configured borrowed transport and runner."""

    def __init__(
        self,
        transport: Transport,
        paths: ProjectPaths,
        runner: CommandRunner,
        content_roots: ContentRoots | None,
        *,
        selection: DeliverySelection | None = None,
    ) -> None:
        """Borrow invocation collaborators without constructing hidden defaults."""
        selection = selection or DeliverySelection()
        self.transport: Transport
        self.paths: ProjectPaths
        self.run: CommandRunner
        self.content_roots: ContentRoots | None
        self.transport, self.paths, self.run, self.content_roots = (
            transport,
            paths,
            runner,
            content_roots,
        )
        self.output: Path = selected_output(paths, selection.build_manifest)
        self.local: bool = selection.local

    def build_artifact(self) -> dict[str, Json]:
        """Read this invocation's configured local build artifact."""
        return build_artifact(self.output)

    def image(self) -> str:
        """Resolve the exact selected local or published immutable image."""
        return (
            text(self.build_artifact()["image_id"])
            if self.local
            else f"{REPOSITORY}@{self.publication()['digest']}"
        )

    def publication(self) -> dict[str, Json]:
        """Read this invocation's configured publication artifact."""
        return publication(self.output, project_root=self.paths.root)

    def request(self, action: str, **fields: Json) -> dict[str, Json]:
        """Send selected immutable identity and already validated content roots."""
        artifact = self.build_artifact() if self.local else self.publication()
        fields.update(ImageSelection.from_record(artifact).record())
        fields["adapter_revision"] = artifact["adapter_revision"]
        fields["build_id"] = artifact["build_id"]
        roots: dict[str, Json] = {}
        if self.content_roots is not None:
            roots.update(
                roms_root=self.content_roots.roms, bios_root=self.content_roots.bios
            )
        elif action not in ("read-beta-registration", "activate-beta-copy"):
            message = "Ordinary registration requires explicit content roots"
            raise DeliveryError(message)
        if not self.local:
            fields["publication"] = artifact
        if self.local:
            fields["local"] = True
        return self.transport(
            {
                "action": action,
                "image": text(artifact["image_id"])
                if self.local
                else f"{REPOSITORY}@{artifact['digest']}",
                **roots,
                **fields,
            }
        )

    @staticmethod
    def confirm_ui(revision: str) -> None:
        """Require a reviewed native-home formula when the installed UI changes."""
        if revision == UI_REVISION:
            return
        if not re.fullmatch("[0-9a-f]{40}", revision):
            message = "unrecognized installed Wolf UI revision"
            raise DeliveryError(message)
        url = f"https://raw.githubusercontent.com/games-on-whales/wolf-ui/{revision}/src/Scenes/Main/Body/Apps/App.cs"
        with urllib.request.urlopen(url, timeout=20) as response:
            source = response.read().decode()
        if not re.search(
            r'RunnerStateFolder\s*=\s*\$"profile-data/'
            r'\{WolfApi\.ActiveProfile\.Id\}/\{Runner\.Name\}"',
            source,
        ):
            message = (
                "Wolf UI native-home formula changed; review required, "
                "no mount override permitted"
            )
            raise DeliveryError(message)

    def prepare(self) -> None:
        """Verify image prerequisites remotely and record only sanitized preparation."""
        artifact = self.build_artifact() if self.local else self.publication()
        size = int(
            self.run(
                [
                    "docker",
                    "image",
                    "inspect",
                    "--format",
                    "{{.Size}}",
                    text(artifact["image_id"]),
                ]
            ).stdout.strip()
        )
        result = self.request(
            "prepare",
            image_id=artifact["image_id"],
            required_bytes=2 * size + 1024**3,
        )
        self.confirm_ui(text(result["ui_revision"]))
        atomic_json(self.paths, self.output / "remote-preparation.json", result)
        sys.stdout.write(
            "Prepared verified image; native userdata initializes only through Wolf.\n"
        )

    def register(self) -> None:
        """Activate one owned app and verify unrelated config/API preservation."""
        if self.content_roots is None:
            message = "Ordinary registration requires explicit content roots"
            raise DeliveryError(message)
        prepared = self.request("read-registration")
        self.confirm_ui(text(prepared["ui_revision"]))
        image, before = self.image(), text(prepared["config"])
        transformed = transform_config(
            before,
            image,
            mounts=self.content_roots.wolf_mounts(),
            owned=prepared["owned"] is True,
            expected_config=before,
        )
        result = self.request(
            "activate",
            config=transformed,
            expected_config=before,
            ui_revision=prepared["ui_revision"],
            service=prepared["service"],
        )
        if tomllib.loads(text(result["config"])) != tomllib.loads(transformed):
            message = "remote configuration changed during activation"
            raise DeliveryError(message)
        profiles = result["profiles"]
        profiles = profiles.get("profiles") if isinstance(profiles, dict) else profiles
        baseline = prepared["profiles"]
        baseline = baseline.get("profiles") if isinstance(baseline, dict) else baseline
        if (
            not isinstance(profiles, list)
            or not isinstance(baseline, list)
            or without_experiment({"profiles": baseline})
            != without_experiment({"profiles": profiles})
        ):
            message = "Wolf API preexisting profiles/apps changed during restart"
            raise DeliveryError(message)
        users = [
            record(profile)
            for profile in profiles
            if record(profile).get("id") == PROFILE
        ]
        apps = [
            record(app)
            for profile in users
            for app in sequence(profile.get("apps", []))
            if record(app).get("title") == TITLE
        ]
        if len(users) != 1 or len(apps) != 1:
            message = "Wolf API does not expose exactly one experiment under user"
            raise DeliveryError(message)
        app, runner = apps[0], record(apps[0].get("runner", {}))
        if (
            not app.get("start_virtual_compositor")
            or app.get("start_audio_server", True) is not True
            or runner.get("image") != image
            or runner.get("name") != RUNNER
        ):
            message = "Wolf API experiment identity/compositor mismatch"
            raise DeliveryError(message)
        atomic_json(
            self.paths,
            self.output / "remote-registration.json",
            {
                "registered": True,
                "image": image,
                "native_home": NATIVE_HOME,
                "ui_revision": prepared["ui_revision"],
                "residual_race": (
                    "A new session may start between final idle check and restart."
                ),
            },
        )
        sys.stdout.write(
            "Registered Batocera full x86 experiment under User. "
            "Launch it through Wolf UI.\n"
            "Activation retains a concurrent-new-session race; "
            "no atomic idle reservation exists.\n"
        )

    def _template_identity(self) -> dict[str, Json]:
        inspected = sequence(
            decode(self.run(["docker", "image", "inspect", self.image()]).stdout)
        )
        if len(inspected) != 1:
            message = "Exact local beta image inspection is unavailable"
            raise DeliveryError(message)
        identity = beta_image_identity(record(inspected[0]))
        if identity["Id"] != self.build_artifact()["image_id"]:
            message = "Local beta identity differs from the selected build"
            raise DeliveryError(message)
        return identity

    def register_template(
        self,
        *,
        template_runner: str,
        runner_name: str,
        title: str,
        allow_session_interruption: bool = False,
    ) -> dict[str, Json]:
        """Copy the exact current beta runner and activate only through wolf.service.

        The selected normal image must already be resident. This operation never
        pulls, transfers, creates userdata or changes a generic user profile.
        Original config/transport bytes stay in fresh private temporary evidence.

        Args:
            template_runner: The exact current beta runner to copy.
            runner_name: The distinct name for the new runner and home.
            title: The distinct title for the new app.
            allow_session_interruption: Permit this managed restart while Wolf is
                busy. Activity observations are still required.

        Returns:
            Verified registration readback and the private client receipt path.

        Raises:
            DeliveryError: If the requested authorization or delivery is invalid.
        """
        if not isinstance(allow_session_interruption, bool):
            message = "Session interruption authorization must be a boolean"
            raise DeliveryError(message)
        if not self.local:
            message = "Current-template registration requires the delivered local image"
            raise DeliveryError(message)
        root = self.paths.deployment_root
        if (
            root is None
            or Path(root).parent != BETA_PARENT
            or re.fullmatch(r"gow-beta-[a-f0-9]{32}", Path(root).name) is None
        ):
            message = (
                "Template registration requires a fresh /tmp/gow-beta-<32hex> root"
            )
            raise DeliveryError(message)
        artifact = self.build_artifact()
        if ImageSelection.from_record(artifact).release != "44":
            message = (
                "Current beta template exposure requires the selected ordinary44 image"
            )
            raise DeliveryError(message)
        admission = record(local_evidence_admission(BETA_PARENT))
        evidence = Path(tempfile.mkdtemp(prefix="gow-beta-client-", dir=BETA_PARENT))
        receipt = evidence / "activation-private.json"
        result: dict[str, Json] = {}
        journal: dict[str, Json] = {
            "schema": 1,
            "status": "entered",
            "image": artifact["image_id"],
            "build_id": artifact["build_id"],
            "remote_root": root,
            "template_runner": template_runner,
            "runner_name": runner_name,
            "title": title,
            "allow_session_interruption": allow_session_interruption,
            "local_storage": admission,
        }
        try:
            _beta_evidence(receipt, journal)
            identity = self._template_identity()
            fields: dict[str, Json] = {
                "template_runner": template_runner,
                "runner_name": runner_name,
                "title": title,
                "image_identity": identity,
                "schema": 1,
                "role": "current-beta-template-copy",
                "transaction_id": Path(root).name.removeprefix("gow-beta-"),
                "allow_session_interruption": allow_session_interruption,
            }
            prepared = self.request("read-beta-registration", **fields)
            journal["preflight"] = prepared
            _beta_evidence(receipt, journal)
            before = text(prepared["config"])
            transformed = copy_template_config(
                text=before,
                image=self.image(),
                template_runner=template_runner,
                runner_name=runner_name,
                title=title,
                expected_config=before,
            )
            journal["stage"] = "activation-entered"
            _beta_evidence(receipt, journal)
            result = self.request(
                "activate-beta-copy",
                **fields,
                config=transformed,
                expected_config=before,
                config_pin=prepared["config_pin"],
                service=prepared["service"],
                expected_profiles=prepared["profiles"],
                image_references=prepared["image_references"],
            )
            if result.get("config") != transformed or result.get("changed") is not True:
                message = "Template registration returned a different configuration"
                raise DeliveryError(message)
            if result.get("normal_startup_observed") is not False:
                message = (
                    "Template activation cannot establish normal startup acceptance"
                )
                raise DeliveryError(message)
            journal.update(status="completed", result=result)
        except (OSError, ValueError, TypeError, RuntimeError) as error:
            journal.update(
                status="failed",
                original_failure=beta_failure(error),
            )
            try:
                self._template_evidence(receipt, journal)
            except (OSError, ValueError, TypeError) as secondary:
                error.add_note(
                    "Private beta client publication also failed: " + str(secondary)
                )
            raise
        else:
            self._template_evidence(receipt, journal)
            result["client_evidence"] = str(receipt)
            return result

    def _template_evidence(self, path: Path, journal: dict[str, Json]) -> None:
        if (
            isinstance(self.transport, SSHTransport)
            and self.transport.last_exchange is not None
        ):
            exchange = self.transport.last_exchange
            journal["last_transport"] = {
                "returncode": exchange.returncode,
                "stdout": exchange.stdout,
                "stderr": exchange.stderr,
            }
        _beta_evidence(path, journal)

    def inspect(self, *, logs: bool = False) -> None:
        """Persist recursively sanitized diagnostics at local and owned remote paths."""
        result = record(sanitize(self.request("logs" if logs else "inspect")))
        filename = "remote-logs.json" if logs else "remote-session.json"
        atomic_json(self.paths, self.output / filename, result)
        self.request("write-diagnostics", filename=filename, diagnostics=result)
        sys.stdout.write(json.dumps(result, indent=2) + "\n")


def _configured_remote(
    settings: HostSettings,
    root: Path,
    *,
    local: bool,
    build_manifest: Path | None,
    template_copy: bool = False,
) -> Remote:
    """Assemble only remote operations, refusing missing explicit deployment roots."""
    deployment = settings.get("BATOCERA_GOW_DEPLOYMENT_ROOT")
    if not deployment:
        message = "BATOCERA_GOW_DEPLOYMENT_ROOT is required for remote operations"
        raise DeliveryError(message)
    paths = ProjectPaths(root, deployment_root=deployment)
    runner = SystemRunner(paths, settings.values)
    return Remote(
        transport=SSHTransport(
            config=settings.ssh(),
            paths=paths,
            deployment_root=deployment,
            runner=runner,
        ),
        paths=paths,
        runner=runner,
        content_roots=None
        if template_copy
        else ContentRoots.from_environment(settings.values),
        selection=DeliverySelection(local=local, build_manifest=build_manifest),
    )


_ALLOW_SESSION_INTERRUPTION = "--allow-session-interruption"


class Arguments(argparse.Namespace):
    """Typed remote command inputs, including explicit retained evidence."""

    prepare: bool = False
    register: bool = False
    inspect_session: bool = False
    collect_logs: bool = False
    local: bool = False
    dry_run: bool = False
    env_file: Path | None = None
    project_root: Path
    deployment_root: str | None = None
    ssh_target: str | None = None
    ssh_identity_file: str | None = None
    build_manifest: Path | None = None
    register_copy: bool = False
    allow_session_interruption: bool = False
    template_runner: str | None = None
    runner_name: str | None = None
    title: str | None = None

    def __init__(self) -> None:
        """Initialize the invocation-relative root without import-time I/O."""
        super().__init__()
        self.project_root = Path.cwd()


def _validate_copy_args(
    *, args: Arguments, parser: argparse.ArgumentParser, argv: list[str]
) -> None:
    if args.allow_session_interruption and (
        not args.register_copy or _ALLOW_SESSION_INTERRUPTION not in argv
    ):
        parser.error(
            f"Spell out {_ALLOW_SESSION_INTERRUPTION} "
            "and use it only with --register-copy"
        )
    if args.register_copy and (
        not args.local
        or not args.template_runner
        or not args.runner_name
        or not args.title
    ):
        parser.error(
            "--register-copy requires --local, --template-runner, "
            "--runner-name and --title"
        )
    if not args.register_copy and any(
        (args.template_runner, args.runner_name, args.title)
    ):
        parser.error("Template identity arguments belong only to --register-copy")


def _register_copy_cli(args: Arguments, remote: Remote) -> None:
    if args.template_runner is None or args.runner_name is None or args.title is None:
        message = "Explicit beta template and new runner identity required"
        raise DeliveryError(message)
    result = remote.register_template(
        template_runner=args.template_runner,
        runner_name=args.runner_name,
        title=args.title,
        allow_session_interruption=args.allow_session_interruption,
    )
    sys.stdout.write(
        json.dumps(
            {
                "registered": True,
                "profile": "beta",
                "app_id": result["app_id"],
                "normal_startup_observed": False,
                "private_evidence": result["client_evidence"],
            }
        )
        + "\n"
    )


def main() -> int:
    """Resolve one invocation; local plans never require remote settings."""
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for action in (
        "prepare",
        "register",
        "register-copy",
        "inspect-session",
        "collect-logs",
    ):
        group.add_argument("--" + action, action="store_true")
    parser.add_argument(
        "--local",
        action="store_true",
        help="Use an already loaded verified image, without GHCR.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate local image evidence only, without SSH.",
    )
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--build-manifest",
        type=Path,
        help="Select exact retained build and its matching publication evidence.",
    )
    parser.add_argument("--deployment-root")
    parser.add_argument("--ssh-target")
    parser.add_argument("--ssh-identity-file")
    parser.add_argument("--template-runner")
    parser.add_argument("--runner-name")
    parser.add_argument("--title")
    parser.add_argument(
        _ALLOW_SESSION_INTERRUPTION,
        action="store_true",
        help="With --register-copy only, allow the managed restart to disconnect "
        "active Wolf sessions.",
    )
    args = Arguments()
    argv = sys.argv[1:]
    _ = parser.parse_args(args=argv, namespace=args)
    overrides = {
        key: value
        for key, value in {
            "BATOCERA_GOW_SSH_TARGET": args.ssh_target,
            "BATOCERA_GOW_SSH_IDENTITY_FILE": args.ssh_identity_file,
            "BATOCERA_GOW_DEPLOYMENT_ROOT": args.deployment_root,
        }.items()
        if value is not None
    }
    try:
        _validate_copy_args(args=args, parser=parser, argv=argv)
        settings = HostSettings.resolve(env_file=args.env_file, overrides=overrides)
        paths = ProjectPaths(args.project_root)
        # Local planning reads only public artifacts; it never resolves SSH or media.
        if args.dry_run:
            output = selected_output(paths, args.build_manifest)
            if args.local:
                build_artifact(output)
            else:
                publication(output, project_root=paths.root)
            sys.stdout.write(
                "Local delivery plan only; no SSH or remote mutation performed.\n"
            )
            return 0
        remote = _configured_remote(
            settings=settings,
            root=args.project_root,
            local=args.local,
            build_manifest=args.build_manifest,
            template_copy=args.register_copy,
        )
        if args.prepare:
            remote.prepare()
        elif args.register:
            remote.register()
        elif args.register_copy:
            _register_copy_cli(args, remote)
        else:
            remote.inspect(logs=args.collect_logs)
    except (DeliveryError, RegistrationError, SettingsError) as error:
        sys.stderr.write(f"remote operation refused: {error}\n")
        return 1
    except (OSError, TypeError, ValueError):
        sys.stderr.write(
            "remote operation refused: check configuration, owned paths "
            "and image evidence\n"
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
