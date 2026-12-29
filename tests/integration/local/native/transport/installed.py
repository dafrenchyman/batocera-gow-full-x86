"""Smoke installed transport resources from a noneditable wheel outside source."""

import base64
import json
import subprocess
import sys
from importlib import import_module
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

from batocera_gow.common import docker_storage, images, records
from batocera_gow.common import files as owned_files
from batocera_gow.common import storage as storage_owner
from batocera_gow.host.native import case as native_case
from batocera_gow.host.native.delivery import (
    admission,
    archive,
    capability,
    contracts,
    errors,
    preparation,
    producer,
    sender,
)
from batocera_gow.host.native.reports import admission as report_admission
from batocera_gow.host.native.reports import originals as report_originals
from batocera_gow.host.native.reports import provider as report_provider
from batocera_gow.host.native.transport import delivered, loader, local, sources, ssh
from batocera_gow.host.native.validation import (
    audio_contracts,
    captures,
    container,
    duckstation,
    emulator,
    frontend,
    keyboard,
    provider,
    pulse_discovery,
    pulse_preservation,
    pulse_routes,
    pulse_views,
    qualification,
    refusal,
    structured_preservation,
    transport,
    transport_consumers,
    transport_contracts,
    transport_kernel,
    transport_preparation,
    transport_proof,
    transport_terminal,
    xemu,
    xenia,
)
from batocera_gow.host.native.validation import contracts as validation_contracts
from batocera_gow.host.native.validation import (
    exit as emulator_exit,
)
from batocera_gow.host.native.validation import (
    input as input_evidence,
)
from batocera_gow.host.native_request import exchange
from batocera_gow.host.remote_payload.native import (
    cleanup as target_cleanup,
)
from batocera_gow.host.remote_payload.native import (
    context as target_context,
)
from batocera_gow.host.remote_payload.native import (
    development as target_development,
)
from batocera_gow.host.remote_payload.native import (
    diagnostics as target_diagnostics,
)
from batocera_gow.host.remote_payload.native import (
    image_receiver,
    namespace,
    state,
    target,
)
from batocera_gow.host.remote_payload.native import (
    images as target_images,
)
from batocera_gow.host.remote_payload.native import request as request_owner
from batocera_gow.host.remote_payload.native import (
    session as target_session,
)
from batocera_gow.host.remote_payload.native import (
    storage_probe as target_storage_probe,
)
from batocera_gow.host.remote_payload.native import (
    system as target_system,
)
from batocera_gow.host.remote_payload.native import (
    system_policy as target_system_policy,
)
from batocera_gow.host.remote_payload.native.observations import (
    contracts as observed_observations_contracts,
)
from batocera_gow.host.remote_payload.native.observations import (
    evidence as observed_observations_evidence,
)
from batocera_gow.host.remote_payload.native.observations import (
    failures as observed_observations_failures,
)
from batocera_gow.host.remote_payload.native.observations import (
    installed as observed_observations_installed,
)
from batocera_gow.host.remote_payload.native.observations import (
    legacy_process as observed_observations_legacy_process,
)
from batocera_gow.host.remote_payload.native.observations import (
    process as observed_observations_process,
)
from batocera_gow.host.remote_payload.native.observations import (
    process_identity as observed_observations_process_identity,
)
from batocera_gow.host.remote_payload.native.observations import (
    pulse as observed_observations_pulse,
)
from batocera_gow.host.remote_payload.native.observations import (
    pulse_pairs as observed_observations_pulse_pairs,
)
from batocera_gow.host.remote_payload.native.observations import (
    snapshot as observed_observations_snapshot,
)
from batocera_gow.host.remote_payload.native.observations import (
    startup as observed_observations_startup,
)
from batocera_gow.host.remote_payload.native.observations import (
    stock_receipts as observed_observations_stock_receipts,
)
from batocera_gow.host.remote_payload.native.observations import (
    terminal as observed_observations_terminal,
)
from batocera_gow.host.remote_payload.native.observations import (
    transport as observed_observations_transport,
)
from batocera_gow.host.remote_payload.native.retention import (
    bindings as observed_retention_bindings,
)
from batocera_gow.host.remote_payload.native.retention import (
    history as observed_retention_history,
)
from batocera_gow.host.remote_payload.native.retention import (
    inventory as observed_retention_inventory,
)
from batocera_gow.host.remote_payload.native.retention import (
    observer as observed_retention_observer,
)
from batocera_gow.host.remote_payload.native.retention import (
    presence as observed_retention_presence,
)
from batocera_gow.host.remote_payload.native.retention import (
    references as observed_retention_references,
)
from batocera_gow.host.ssh_config import SSHConfig


def command(
    argv: list[str], payload: bytes = b""
) -> subprocess.CompletedProcess[bytes]:
    """Run a fixed installed command with bounded ordinary-user pipes."""
    return subprocess.run(  # noqa: S603 - installed commands and checked loader source only.
        args=argv, input=payload, capture_output=True, timeout=10, check=False
    )


def native_owners(installed: Path) -> None:
    """Require all extracted defining owners to come from the installed wheel."""
    for name in (
        "batocera_gow.host.native.configuration",
        "batocera_gow.host.native.contracts",
        "batocera_gow.host.native.failures",
        "batocera_gow.host.native.context",
        "batocera_gow.host.native.reports.retained",
        "batocera_gow.host.native.reports.projection",
        "batocera_gow.host.native.reports.limits",
        "batocera_gow.host.native.artifacts.publisher",
        "batocera_gow.host.native.artifacts.retention",
        "batocera_gow.host.native.artifacts.emergency",
        "batocera_gow.host.native.artifacts.registration",
        "batocera_gow.host.native.artifacts.inventory",
        "batocera_gow.host.native.artifacts.publication",
        "batocera_gow.host.native.artifacts.contracts",
        "batocera_gow.host.native.artifacts.creator",
        "batocera_gow.host.native.reports.retirement_records",
        "batocera_gow.host.native.reports.retired",
        "batocera_gow.host.native.reports.review_originals",
        "batocera_gow.host.native.reports.review_admission",
        "batocera_gow.host.native.artifacts.allocation",
        "batocera_gow.host.native.artifacts.quota",
        "batocera_gow.host.native.artifacts.readers",
    ):
        module = import_module(name)
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(installed)
    assert "batocera_gow.host.native.coordination" not in sys.modules
    for name in (
        "batocera_gow.host.native.coordination",
        "batocera_gow.host.native.run_state",
        "batocera_gow.host.native.resource_context",
        "batocera_gow.host.native.request_evidence",
        "batocera_gow.host.native.request_ownership",
        "batocera_gow.host.native.discovery",
        "batocera_gow.host.native.case_setup",
        "batocera_gow.host.native.scenario",
        "batocera_gow.host.native.execution",
        "batocera_gow.host.native.case_results",
        "batocera_gow.host.native.inventory",
        "batocera_gow.host.native.cli_arguments",
        "batocera_gow.host.native.cli_configuration",
        "batocera_gow.host.native.cli_execution",
        "batocera_gow.host.native.cli_saved",
        "batocera_gow.host.native.cli",
        "batocera_gow.host.native.session",
        "batocera_gow.host.native.reports.live",
        "batocera_gow.host.native.reports.qualified",
        "batocera_gow.host.native.reports.legacy_review",
        "batocera_gow.host.native.acquisition.inspection",
        "batocera_gow.host.native.acquisition.collection",
        "batocera_gow.host.native.acquisition.root",
        "batocera_gow.host.native.acquisition.provider",
        "batocera_gow.host.native.preparation.development",
        "batocera_gow.host.native.preparation.retained_transport",
        "batocera_gow.host.native.preparation.resources",
        "batocera_gow.host.native.preparation.contracts",
        "batocera_gow.host.native.preparation.configuration",
        "batocera_gow.host.native.preparation.summary",
        "batocera_gow.host.native.preparation.cases",
        "batocera_gow.host.native.preparation.publication",
        "batocera_gow.host.native.preparation.opening",
        "batocera_gow.host.native.preparation.parent_input",
    ):
        module = import_module(name)
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(installed)


def checked_loaders(installed: Path) -> None:
    """Exercise installed resources without initializing native coordination."""
    for module in (
        delivered,
        loader,
        local,
        sources,
        ssh,
        owned_files,
        images,
        records,
        storage_owner,
        docker_storage,
        admission,
        archive,
        capability,
        contracts,
        errors,
        preparation,
        producer,
        sender,
        native_case,
        report_admission,
        report_originals,
        report_provider,
        validation_contracts,
        audio_contracts,
        captures,
        container,
        duckstation,
        emulator,
        emulator_exit,
        frontend,
        input_evidence,
        keyboard,
        provider,
        pulse_discovery,
        pulse_preservation,
        pulse_routes,
        pulse_views,
        qualification,
        refusal,
        structured_preservation,
        transport,
        transport_consumers,
        transport_contracts,
        transport_kernel,
        transport_preparation,
        transport_proof,
        transport_terminal,
        xemu,
        xenia,
        image_receiver,
        namespace,
        request_owner,
        state,
        target,
        target_cleanup,
        target_context,
        target_development,
        target_diagnostics,
        target_images,
        target_session,
        target_storage_probe,
        target_system,
        target_system_policy,
        observed_observations_contracts,
        observed_observations_failures,
        observed_observations_process_identity,
        observed_observations_pulse_pairs,
        observed_observations_startup,
        observed_observations_stock_receipts,
        observed_observations_terminal,
        observed_retention_inventory,
        observed_observations_installed,
        observed_observations_pulse,
        observed_observations_transport,
        observed_retention_references,
        observed_observations_legacy_process,
        observed_observations_snapshot,
        observed_observations_process,
        observed_retention_bindings,
        observed_observations_evidence,
        observed_retention_history,
        observed_retention_presence,
        observed_retention_observer,
    ):
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(installed)
    assert "batocera_gow.host.native.coordination" not in sys.modules
    native_owners(installed)
    payload = sources.checked_source("remote_payload/native/request.py")
    adapter = ssh.SSHTransport(SSHConfig("fixture-only"), payload)
    request = json.dumps({"action": "image_local_root_create", "timeout": 2}).encode()
    framed = exchange(
        command=[
            sys.executable,
            "-I",
            "-B",
            "-c",
            sources.checked_loader(),
            "--stdin-bundle",
        ],
        payload=adapter.control_prefix() + request,
        timeout=5,
    )
    assert json.loads(framed.stdout)["ok"] is False
    assert framed.facts["returncode"] == 1
    assert framed.facts["stdout_eof"] is True
    assert framed.facts["stderr_eof"] is True
    assert framed.facts["settled"] is True
    local_command = local.LocalTransport(payload).observation_command()
    assert local_command[:2] == ["sudo", "-n"]
    assert Path(local_command[5]).is_relative_to(installed)
    native = command(local_command[2:], request)
    assert native.returncode == 1
    assert json.loads(native.stdout)["ok"] is False
    storage = command(
        [sys.executable, "-I", "-B", str(sources.local_loader()), "--local-storage"],
        b'{"timeout": 2, "command": ["/bin/false"]}',
    )
    assert storage.returncode == 0
    assert json.loads(storage.stdout)["failure"]["message"] == (
        "Invalid local storage probe request"
    )
    assert storage.stderr == b""
    sys.stdout.write(
        "Installed origins, independent imports and both local modes passed\n"
    )


def deployment_archive() -> None:
    """Require the distinct source archive to execute without installed imports."""
    # Import deployment assembly only after checking independent transport imports.
    from batocera_gow.host.deployment.transport import payload_archive  # noqa: PLC0415

    bootstrap = (
        files("batocera_gow.host.remote_payload")
        .joinpath("bootstrap.py")
        .read_text(encoding="utf-8")
    )
    deployed = command(
        [sys.executable, "-I", "-S", "-B", "-c", bootstrap],
        base64.b64encode(payload_archive()) + b"\n{}",
    )
    assert deployed.returncode == 1
    assert json.loads(deployed.stdout)["ok"] is False
    assert deployed.stderr == b""
    sys.stdout.write(
        "Installed SSH source frame and standalone deployment archive passed\n"
    )


def installed_commands() -> None:
    """Exercise installed selection and cleanup without allocating target state."""
    native_cli = Path(sys.executable).with_name("batocera-gow-native")
    selected = command(
        [str(native_cli), "list", "all", "--image-profile", "batocera-v44-v3"]
    )
    assert selected.returncode == 0, selected.stderr
    assert json.loads(selected.stdout)["native_effects"] is False
    assert command([str(native_cli), "--help"]).returncode == 0
    assert (
        command(
            [sys.executable, "-B", "-m", "batocera_gow.host.cleanup", "--help"]
        ).returncode
        == 0
    )
    sys.stdout.write("Installed native selection/help and cleanup help passed\n")


def cleanup_preview() -> None:
    """Require a no-write preview against an independent empty fixture root."""
    with TemporaryDirectory(prefix="gow-installed-cleanup-") as temporary:
        root = Path(temporary)
        metadata = root / ".git"
        metadata.mkdir()
        preview = command(
            [
                sys.executable,
                "-B",
                "-m",
                "batocera_gow.host.cleanup",
                "--project-root",
                str(root),
                "--category",
                "build-outputs",
            ]
        )
        assert preview.returncode == 0, preview.stderr
        assert list(root.iterdir()) == [metadata]
        assert list(metadata.iterdir()) == []
    sys.stdout.write("Installed cleanup no-write preview passed\n")


def main() -> None:
    """Require installed origins, checked loader refusals and read-only commands."""
    if sys.argv[1:] == ["--cleanup-only"]:
        cleanup_preview()
        return
    checked_loaders(Path(sys.argv[1]).resolve(strict=True))
    deployment_archive()
    installed_commands()
    cleanup_preview()


if __name__ == "__main__":
    main()
