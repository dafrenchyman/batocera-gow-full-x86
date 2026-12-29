"""Sequence ordinary image preparation, registration and private activation evidence."""

import json
import os
import re
import sys
import tempfile
import tomllib
import urllib.request
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.deployment.evidence import (
    DeliverySelection,
    build_artifact,
    publication,
)
from batocera_gow.host.deployment.registration import (
    copy_template_config,
    transform_config,
    without_experiment,
)
from batocera_gow.host.deployment.transport import SSHTransport, Transport
from batocera_gow.host.native.delivery.admission import local_evidence_admission
from batocera_gow.host.publication.commands import CommandRunner, DeliveryError
from batocera_gow.host.publication.records import atomic_json, selected_output
from batocera_gow.host.remote_payload.contracts import (
    NATIVE_HOME,
    PROFILE,
    REPOSITORY,
    RUNNER,
    TITLE,
    UI_REVISION,
)
from batocera_gow.host.remote_payload.deployment.beta_activation import BETA_PARENT
from batocera_gow.host.remote_payload.deployment.beta_observation import (
    beta_failure,
    beta_image_identity,
)
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from batocera_gow.host.remote_payload.privacy import sanitize
from batocera_gow.runtime.emulators.media.roots import ContentRoots
from batocera_gow.runtime.selection import ImageSelection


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
