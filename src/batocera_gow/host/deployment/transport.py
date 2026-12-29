"""Deliver the isolated ordinary deployment archive over a borrowed SSH runner."""

import base64
import io
import json
import shlex
import zipfile
from importlib.resources import files
from typing import TYPE_CHECKING, Protocol

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.native.transport.sources import (
    COMMON_SOURCE_NAMES,
    HOST_SOURCE_NAMES,
)
from batocera_gow.host.publication.commands import CommandRunner, DeliveryError
from batocera_gow.host.remote_payload.contracts import NATIVE_HOME
from batocera_gow.host.remote_payload.json_data import Json, decode, record
from batocera_gow.host.ssh_config import SSHConfig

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
            "batocera_gow/common",
            "batocera_gow/host",
            "batocera_gow/host/output",
            "batocera_gow/host/development",
            "batocera_gow/host/publication",
            "batocera_gow/host/qualification",
            "batocera_gow/host/qualification/parent",
            "batocera_gow/host/native",
            "batocera_gow/host/native/delivery",
            "batocera_gow/host/native/validation",
            "batocera_gow/host/remote_payload",
            "batocera_gow/host/remote_payload/deployment",
            "batocera_gow/host/remote_payload/native",
            "batocera_gow/host/remote_payload/native/observations",
            "batocera_gow/host/remote_payload/native/retention",
            "batocera_gow/runtime",
            "batocera_gow/runtime/diagnostics",
            "batocera_gow/runtime/diagnostics/emulators",
            "batocera_gow/runtime/diagnostics/emulators/renderer",
        ):
            archive.writestr(package + "/__init__.py", "")
        for name in (
            "contracts.py",
            "json_data.py",
            "privacy.py",
            "deployment/operation.py",
            "deployment/entrypoint.py",
            "deployment/process.py",
            "deployment/state.py",
            "deployment/images.py",
            "deployment/inspection.py",
            "deployment/activation.py",
            "deployment/activity.py",
            "deployment/beta_activation.py",
            "deployment/beta_observation.py",
            "deployment/beta_config.py",
            "deployment/beta_template.py",
            "deployment/managed_wolf.py",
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
        archive.writestr(
            "batocera_gow/host/publication/policy.py",
            host.joinpath("publication/policy.py").read_bytes(),
        )
        common = files("batocera_gow.common")
        for name in COMMON_SOURCE_NAMES:
            archive.writestr(
                "batocera_gow/common/" + name, common.joinpath(name).read_bytes()
            )
        for name in HOST_SOURCE_NAMES:
            archive.writestr(
                "batocera_gow/host/" + name, host.joinpath(name).read_bytes()
            )
        diagnostics = files("batocera_gow.runtime.diagnostics")
        for name in ("contract", "actor", "namespace", "devices", "observation"):
            archive.writestr(
                "batocera_gow/runtime/diagnostics/emulators/renderer/" + name + ".py",
                diagnostics.joinpath("emulators/renderer/" + name + ".py").read_bytes(),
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
