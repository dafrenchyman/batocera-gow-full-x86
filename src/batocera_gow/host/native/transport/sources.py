"""Installed checked sources shared by native and deployment delivery."""

from importlib.resources import files
from pathlib import Path

HOST_SOURCE_NAMES = (
    "remote_payload/native/request.py",
    "remote_payload/native/target.py",
    "remote_payload/native/state.py",
    "remote_payload/native/namespace.py",
    "remote_payload/native/context.py",
    "remote_payload/native/diagnostics.py",
    "remote_payload/native/images.py",
    "remote_payload/native/session.py",
    "remote_payload/native/system_policy.py",
    "remote_payload/native/system.py",
    "remote_payload/native/development.py",
    "remote_payload/native/cleanup.py",
    "remote_payload/native/storage_probe.py",
    "native/delivery/archive.py",
    "native/delivery/errors.py",
    "remote_payload/native/image_receiver.py",
    "remote_payload/native/observations/contracts.py",
    "remote_payload/native/observations/failures.py",
    "remote_payload/native/observations/process_identity.py",
    "remote_payload/native/observations/pulse_pairs.py",
    "remote_payload/native/observations/startup.py",
    "remote_payload/native/observations/stock_receipts.py",
    "remote_payload/native/observations/terminal.py",
    "remote_payload/native/retention/inventory.py",
    "remote_payload/native/observations/installed.py",
    "remote_payload/native/observations/pulse.py",
    "remote_payload/native/observations/transport.py",
    "remote_payload/native/retention/references.py",
    "remote_payload/native/observations/legacy_process.py",
    "remote_payload/native/observations/snapshot.py",
    "remote_payload/native/observations/process.py",
    "remote_payload/native/retention/bindings.py",
    "remote_payload/native/observations/evidence.py",
    "remote_payload/native/retention/history.py",
    "remote_payload/native/retention/presence.py",
    "remote_payload/native/retention/observer.py",
    "qualification/process.py",
    "qualification/parent/contracts.py",
    "qualification/parent/cases.py",
    "qualification/parent/process.py",
    "qualification/parent/files.py",
    "qualification/parent/resources.py",
    "qualification/parent/roots.py",
    "qualification/parent/native.py",
    "qualification/parent/recovery.py",
    "qualification/parent/run.py",
    "qualification/parent/remote.py",
    "development/remote.py",
    "native/validation/audio_contracts.py",
    "native/validation/structured_preservation.py",
    "native/validation/pulse_discovery.py",
    "native/validation/pulse_views.py",
    "native/validation/pulse_routes.py",
    "native/validation/pulse_preservation.py",
    "output/image_target.py",
    "output/visibility.py",
    "output/descriptor_pins.py",
    "output/reference_matches.py",
    "output/mounts.py",
    "output/retention_matches.py",
    "output/local_references.py",
    "output/output_references.py",
    "output/references.py",
    "renderer_provider_remote.py",
)

COMMON_SOURCE_NAMES = (
    "records.py",
    "files.py",
    "storage.py",
    "images.py",
    "docker_storage.py",
)


def checked_source(name: str) -> str:
    """Read a maintained host helper from the installed package resources."""
    return files("batocera_gow.host").joinpath(name).read_text(encoding="utf-8")


def checked_loader() -> str:
    """Read the isolated native loader shipped with the transport owner."""
    return (
        files("batocera_gow.host.native.transport")
        .joinpath("loader.py")
        .read_text(encoding="utf-8")
    )


def local_loader() -> Path:
    """Resolve the fixed file executable used by both local sudo entry modes."""
    return Path(__file__).with_name("loader.py").resolve(strict=True)


def native_bundle(payload: str) -> dict[str, str]:
    """Assemble the fixed checked dependencies without private request data."""
    runtime = files("batocera_gow.runtime")
    diagnostics = files("batocera_gow.runtime.diagnostics")
    return {
        "helper": payload,
        **{
            name.removesuffix(".py").replace("/", "_"): checked_source(name)
            for name in HOST_SOURCE_NAMES
            if name != "remote_payload/native/request.py"
        },
        **{
            "common_" + name.removesuffix(".py"): files("batocera_gow.common")
            .joinpath(name)
            .read_text(encoding="utf-8")
            for name in COMMON_SOURCE_NAMES
        },
        "selection": runtime.joinpath("selection.py").read_text(encoding="utf-8"),
        "integration_cases": runtime.joinpath("integration_cases.py").read_text(
            encoding="utf-8"
        ),
        **{
            "renderer_" + name: diagnostics.joinpath(
                "emulators/renderer/" + name + ".py"
            ).read_text(encoding="utf-8")
            for name in ("contract", "actor", "namespace", "devices", "observation")
        },
    }
