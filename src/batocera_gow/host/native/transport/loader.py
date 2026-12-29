"""Load the checked native helper and its maintained stdlib process owner."""

import base64
import json
import runpy
import sys
import types
import zlib
from collections.abc import Mapping
from io import BufferedReader
from pathlib import Path


def _stdin_bundle() -> object:
    """Read checked source without buffered read-ahead into control/image bytes."""
    source_stream = sys.stdin.buffer
    raw = (
        source_stream.raw
        if isinstance(source_stream, BufferedReader)
        else source_stream
    )

    def exact(size: int) -> bytes:
        value = bytearray()
        while len(value) < size:
            chunk = raw.read(size - len(value))
            if not chunk:
                message = "Incomplete checked native source frame"
                raise ValueError(message)
            value.extend(chunk)
        return bytes(value)

    if exact(8) != b"GOWSRC1\n":
        message = "Invalid checked native source frame"
        raise ValueError(message)
    size = int.from_bytes(exact(4), "big")
    if not 0 < size <= 4 * 1024**2:
        message = "Invalid checked native source frame bound"
        raise ValueError(message)
    compressed = base64.b64decode(exact(size), validate=True)
    decoder = zlib.decompressobj()
    source = decoder.decompress(compressed, 16 * 1024**2 + 1)
    if len(source) > 16 * 1024**2 or not decoder.eof or decoder.unused_data:
        message = "Invalid bounded checked native module sources"
        raise ValueError(message)
    return json.loads(source)


def _local_bundle() -> dict[str, str]:
    """Read fixed source-relative membership without relying on installed imports."""
    namespace = runpy.run_path(
        str(Path(__file__).with_name("local_sources.py")), run_name="__main__"
    )
    raw: object = namespace["bundle"]
    if not isinstance(raw, dict):
        message = "Invalid fixed local source bundle"
        raise TypeError(message)
    result: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not isinstance(value, str):
            message = "Invalid fixed local source member"
            raise TypeError(message)
        result[key] = value
    return result


def _install_packages() -> None:
    """Create the fixed empty package namespaces for checked source imports."""
    for package_name in (
        "batocera_gow",
        "batocera_gow.host",
        "batocera_gow.host.output",
        "batocera_gow.host.native",
        "batocera_gow.host.native.delivery",
        "batocera_gow.host.native.validation",
        "batocera_gow.host.development",
        "batocera_gow.host.qualification",
        "batocera_gow.host.qualification.parent",
        "batocera_gow.common",
        "batocera_gow.host.remote_payload",
        "batocera_gow.host.remote_payload.native",
        "batocera_gow.host.remote_payload.native.observations",
        "batocera_gow.host.remote_payload.native.retention",
        "batocera_gow.runtime",
        "batocera_gow.runtime.diagnostics",
        "batocera_gow.runtime.diagnostics.emulators",
        "batocera_gow.runtime.diagnostics.emulators.renderer",
    ):
        if package_name not in sys.modules:
            package = types.ModuleType(package_name)
            package.__dict__["__path__"] = []
            package.__package__ = package_name
            sys.modules[package_name] = package


def _install_helper_dependencies(bundle: Mapping[str, object]) -> None:
    """Install checked manifest and observation modules in dependency order."""
    for module_name, bundle_key in (
        ("batocera_gow.host.output.visibility", "output_visibility"),
        ("batocera_gow.host.output.descriptor_pins", "output_descriptor_pins"),
        ("batocera_gow.host.output.reference_matches", "output_reference_matches"),
        ("batocera_gow.host.output.mounts", "output_mounts"),
        ("batocera_gow.host.output.retention_matches", "output_retention_matches"),
        ("batocera_gow.host.output.local_references", "output_local_references"),
        ("batocera_gow.host.output.output_references", "output_output_references"),
        ("batocera_gow.host.output.references", "output_references"),
        ("batocera_gow.host.output.image_target", "output_image_target"),
        ("batocera_gow.runtime.selection", "selection"),
        ("batocera_gow.runtime.integration_cases", "integration_cases"),
        (
            "batocera_gow.runtime.diagnostics.emulators.renderer.contract",
            "renderer_contract",
        ),
        (
            "batocera_gow.runtime.diagnostics.emulators.renderer.actor",
            "renderer_actor",
        ),
        (
            "batocera_gow.runtime.diagnostics.emulators.renderer.namespace",
            "renderer_namespace",
        ),
        (
            "batocera_gow.runtime.diagnostics.emulators.renderer.devices",
            "renderer_devices",
        ),
        (
            "batocera_gow.runtime.diagnostics.emulators.renderer.observation",
            "renderer_observation",
        ),
        ("batocera_gow.host.renderer_provider_remote", "renderer_provider_remote"),
        ("batocera_gow.common.records", "common_records"),
        ("batocera_gow.common.files", "common_files"),
        ("batocera_gow.common.storage", "common_storage"),
        ("batocera_gow.common.images", "common_images"),
        ("batocera_gow.common.docker_storage", "common_docker_storage"),
        ("batocera_gow.host.native.delivery.errors", "native_delivery_errors"),
        (
            "batocera_gow.host.remote_payload.native.state",
            "remote_payload_native_state",
        ),
        (
            "batocera_gow.host.remote_payload.native.namespace",
            "remote_payload_native_namespace",
        ),
        (
            "batocera_gow.host.remote_payload.native.image_receiver",
            "remote_payload_native_image_receiver",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.contracts",
            "remote_payload_native_observations_contracts",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.failures",
            "remote_payload_native_observations_failures",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.process_identity",
            "remote_payload_native_observations_process_identity",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.pulse_pairs",
            "remote_payload_native_observations_pulse_pairs",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.startup",
            "remote_payload_native_observations_startup",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.stock_receipts",
            "remote_payload_native_observations_stock_receipts",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.terminal",
            "remote_payload_native_observations_terminal",
        ),
        (
            "batocera_gow.host.remote_payload.native.retention.inventory",
            "remote_payload_native_retention_inventory",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.installed",
            "remote_payload_native_observations_installed",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.pulse",
            "remote_payload_native_observations_pulse",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.transport",
            "remote_payload_native_observations_transport",
        ),
        (
            "batocera_gow.host.remote_payload.native.retention.references",
            "remote_payload_native_retention_references",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.legacy_process",
            "remote_payload_native_observations_legacy_process",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.snapshot",
            "remote_payload_native_observations_snapshot",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.process",
            "remote_payload_native_observations_process",
        ),
        (
            "batocera_gow.host.remote_payload.native.retention.bindings",
            "remote_payload_native_retention_bindings",
        ),
        (
            "batocera_gow.host.remote_payload.native.observations.evidence",
            "remote_payload_native_observations_evidence",
        ),
        (
            "batocera_gow.host.remote_payload.native.retention.history",
            "remote_payload_native_retention_history",
        ),
        (
            "batocera_gow.host.remote_payload.native.retention.presence",
            "remote_payload_native_retention_presence",
        ),
        (
            "batocera_gow.host.remote_payload.native.retention.observer",
            "remote_payload_native_retention_observer",
        ),
        *(
            (
                "batocera_gow.host.remote_payload.native." + name,
                "remote_payload_native_" + name,
            )
            for name in (
                "context",
                "diagnostics",
                "images",
                "session",
                "system_policy",
                "system",
                "development",
                "cleanup",
                "storage_probe",
            )
        ),
        (
            "batocera_gow.host.remote_payload.native.target",
            "remote_payload_native_target",
        ),
    ):
        module_source = bundle[bundle_key]
        if not isinstance(module_source, str):
            message = "Invalid checked native dependency source"
            raise TypeError(message)
        module = types.ModuleType(module_name)
        module.__file__ = bundle_key + ".py"
        module.__package__ = module_name.rpartition(".")[0]
        sys.modules[module_name] = module
        exec(compile(module_source, module.__file__, "exec"), module.__dict__)  # noqa: S102 - checked helper dependencies, not request data.


def _install_parent_modules(bundle: Mapping[str, object]) -> None:
    """Install the defining parent owners in their stdlib dependency order."""
    for owner in (
        "contracts",
        "cases",
        "process",
        "files",
        "resources",
        "roots",
        "native",
        "recovery",
        "run",
        "remote",
    ):
        module_name = "batocera_gow.host.qualification.parent." + owner
        source = bundle["qualification_parent_" + owner]
        if not isinstance(source, str):
            message = "Invalid checked parent owner source"
            raise TypeError(message)
        module = types.ModuleType(module_name)
        module.__file__ = "qualification/parent/" + owner + ".py"
        module.__package__ = module_name.rpartition(".")[0]
        sys.modules[module_name] = module
        package = sys.modules[module.__package__]
        setattr(package, owner, module)
        exec(compile(source, module.__file__, "exec"), module.__dict__)  # noqa: S102 - checked stdlib parent owners, never request data.


def _install_process_modules(bundle: Mapping[str, object]) -> str:
    """Install checked stdlib process, archive, audio and staging dependencies."""
    helper, source = bundle["helper"], bundle["qualification_process"]
    if not isinstance(helper, str) or not isinstance(source, str):
        message = "Invalid checked native module source"
        raise TypeError(message)
    name = "batocera_gow.host.qualification.process"
    owner = types.ModuleType(name)
    owner.__file__ = "qualification/process.py"
    sys.modules[name] = owner
    exec(compile(source, owner.__file__, "exec"), owner.__dict__)  # noqa: S102 - checked module source bundled by the maintained SSH owner, not request data.
    owner.__dict__["_PACKAGED_SOURCE"] = source.encode("utf-8")
    archive_name = "batocera_gow.host.native.delivery.archive"
    archive = types.ModuleType(archive_name)
    archive.__file__ = "archive.py"
    archive_source = bundle["native_delivery_archive"]
    if not isinstance(archive_source, str):
        message = "Invalid checked image archive source"
        raise TypeError(message)
    sys.modules[archive_name] = archive
    exec(compile(archive_source, archive.__file__, "exec"), archive.__dict__)  # noqa: S102 - fixed maintained format admission, never request data.
    for module_name in (
        "audio_contracts",
        "structured_preservation",
        "pulse_discovery",
        "pulse_views",
        "pulse_routes",
        "pulse_preservation",
    ):
        audio_name = "batocera_gow.host.native.validation." + module_name
        audio = types.ModuleType(audio_name)
        audio.__file__ = "native/validation/" + module_name + ".py"
        audio.__package__ = audio_name.rpartition(".")[0]
        audio_source = bundle["native_validation_" + module_name]
        if not isinstance(audio_source, str):
            message = "Invalid checked audio health source"
            raise TypeError(message)
        sys.modules[audio_name] = audio
        exec(compile(audio_source, audio.__file__, "exec"), audio.__dict__)  # noqa: S102 - checked stdlib audio policy, never request data.
    staging_name = "batocera_gow.host.development.remote"
    staging = types.ModuleType(staging_name)
    staging.__file__ = "development/remote.py"
    staging_source = bundle["development_remote"]
    if not isinstance(staging_source, str):
        message = "Invalid checked development staging source"
        raise TypeError(message)
    sys.modules[staging_name] = staging
    exec(compile(staging_source, staging.__file__, "exec"), staging.__dict__)  # noqa: S102 - checked stdlib module, not request data.
    _install_parent_modules(bundle)
    return helper


def main() -> None:
    """Decode fixed module sources; structured operation data stays on stdin."""
    local = sys.argv[1:] == ["--local-storage"]
    local_native = sys.argv[1:] == ["--local-native"]
    if not local and not local_native and sys.argv[1:] != ["--stdin-bundle"]:
        message = "Unknown checked native loader invocation"
        raise ValueError(message)
    bundle = _local_bundle() if local or local_native else _stdin_bundle()
    if not isinstance(bundle, dict) or set(bundle) != {
        "helper",
        "common_records",
        "common_files",
        "common_storage",
        "common_images",
        "common_docker_storage",
        "remote_payload_native_state",
        "remote_payload_native_namespace",
        "remote_payload_native_target",
        "remote_payload_native_context",
        "remote_payload_native_diagnostics",
        "remote_payload_native_images",
        "remote_payload_native_session",
        "remote_payload_native_system_policy",
        "remote_payload_native_system",
        "remote_payload_native_development",
        "remote_payload_native_cleanup",
        "remote_payload_native_storage_probe",
        "remote_payload_native_image_receiver",
        "remote_payload_native_observations_contracts",
        "remote_payload_native_observations_failures",
        "remote_payload_native_observations_process_identity",
        "remote_payload_native_observations_pulse_pairs",
        "remote_payload_native_observations_startup",
        "remote_payload_native_observations_stock_receipts",
        "remote_payload_native_observations_terminal",
        "remote_payload_native_retention_inventory",
        "remote_payload_native_observations_installed",
        "remote_payload_native_observations_pulse",
        "remote_payload_native_observations_transport",
        "remote_payload_native_retention_references",
        "remote_payload_native_observations_legacy_process",
        "remote_payload_native_observations_snapshot",
        "remote_payload_native_observations_process",
        "remote_payload_native_retention_bindings",
        "remote_payload_native_observations_evidence",
        "remote_payload_native_retention_history",
        "remote_payload_native_retention_presence",
        "remote_payload_native_retention_observer",
        "qualification_process",
        "qualification_parent_contracts",
        "qualification_parent_cases",
        "qualification_parent_process",
        "qualification_parent_files",
        "qualification_parent_resources",
        "qualification_parent_roots",
        "qualification_parent_native",
        "qualification_parent_recovery",
        "qualification_parent_run",
        "qualification_parent_remote",
        "development_remote",
        "native_validation_audio_contracts",
        "native_validation_structured_preservation",
        "native_validation_pulse_discovery",
        "native_validation_pulse_views",
        "native_validation_pulse_routes",
        "native_validation_pulse_preservation",
        "native_delivery_archive",
        "native_delivery_errors",
        "output_visibility",
        "output_descriptor_pins",
        "output_reference_matches",
        "output_mounts",
        "output_retention_matches",
        "output_local_references",
        "output_output_references",
        "output_references",
        "output_image_target",
        "selection",
        "integration_cases",
        "renderer_contract",
        "renderer_actor",
        "renderer_namespace",
        "renderer_devices",
        "renderer_observation",
        "renderer_provider_remote",
    }:
        message = "Invalid checked native payload bundle"
        raise ValueError(message)
    _install_packages()
    helper = _install_process_modules(bundle)
    _install_helper_dependencies(bundle)
    namespace: dict[str, object] = {
        "__name__": "native_local_storage"
        if local
        else "native_local"
        if local_native
        else "__main__",
        "__file__": "request.py",
    }
    exec(compile(helper, "request.py", "exec"), namespace)  # noqa: S102 - checked helper source bundled by the maintained SSH owner, not request data.
    if local:
        entry = namespace["local_storage_main"]
        if not callable(entry):
            message = "Invalid checked local storage entry point"
            raise TypeError(message)
        entry()
    elif local_native:
        entry = namespace["main"]
        if not callable(entry):
            message = "Invalid checked local native entry point"
            raise TypeError(message)
        raise SystemExit(entry(local_only=True))


if __name__ == "__main__":
    main()
