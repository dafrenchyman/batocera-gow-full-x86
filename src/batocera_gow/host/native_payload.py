"""Load the checked native helper and its maintained stdlib process owner."""

import base64
import json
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
    """Read the fixed maintained sources for either authorized local entry."""
    runtime = Path(__file__).parent.parent / "runtime"
    return {
        "helper": Path(__file__)
        .with_name("native_remote.py")
        .read_text(encoding="utf-8"),
        "qualification_process": Path(__file__)
        .with_name("qualification_process.py")
        .read_text(encoding="utf-8"),
        "parent_input_remote": Path(__file__)
        .with_name("parent_input_remote.py")
        .read_text(encoding="utf-8"),
        "development_remote": Path(__file__)
        .with_name("development_remote.py")
        .read_text(encoding="utf-8"),
        "audio_health": Path(__file__)
        .with_name("audio_health.py")
        .read_text(encoding="utf-8"),
        "native_image_archive": Path(__file__)
        .with_name("native_image_archive.py")
        .read_text(encoding="utf-8"),
        "output_references": Path(__file__)
        .with_name("output_references.py")
        .read_text(encoding="utf-8"),
        "cleanup_target": Path(__file__)
        .with_name("cleanup_target.py")
        .read_text(encoding="utf-8"),
        "selection": (runtime / "selection.py").read_text(encoding="utf-8"),
        "integration_cases": (runtime / "integration_cases.py").read_text(
            encoding="utf-8"
        ),
        "renderer_provider_contract": Path(__file__)
        .parent.parent.joinpath("runtime/diagnostics/renderer_provider_contract.py")
        .read_text(encoding="utf-8"),
        "renderer_provider": Path(__file__)
        .parent.parent.joinpath("runtime/diagnostics/renderer_provider.py")
        .read_text(encoding="utf-8"),
        "renderer_provider_remote": Path(__file__)
        .with_name("renderer_provider_remote.py")
        .read_text(encoding="utf-8"),
    }


def _install_helper_dependencies(bundle: Mapping[str, object]) -> None:
    """Install checked manifest and observation modules in dependency order."""
    for package_name in (
        "batocera_gow",
        "batocera_gow.host",
        "batocera_gow.runtime",
        "batocera_gow.runtime.diagnostics",
    ):
        if package_name not in sys.modules:
            package = types.ModuleType(package_name)
            package.__dict__["__path__"] = []
            package.__package__ = package_name
            sys.modules[package_name] = package
    for module_name, bundle_key in (
        ("batocera_gow.host.output_references", "output_references"),
        ("batocera_gow.host.cleanup_target", "cleanup_target"),
        ("batocera_gow.runtime.selection", "selection"),
        ("batocera_gow.runtime.integration_cases", "integration_cases"),
        (
            "batocera_gow.runtime.diagnostics.renderer_provider_contract",
            "renderer_provider_contract",
        ),
        ("batocera_gow.runtime.diagnostics.renderer_provider", "renderer_provider"),
        ("batocera_gow.host.renderer_provider_remote", "renderer_provider_remote"),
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


def _install_process_modules(bundle: Mapping[str, object]) -> str:
    """Install checked stdlib process, archive, audio and staging dependencies."""
    helper, source = bundle["helper"], bundle["qualification_process"]
    if not isinstance(helper, str) or not isinstance(source, str):
        message = "Invalid checked native module source"
        raise TypeError(message)
    name = "batocera_gow.host.qualification_process"
    owner = types.ModuleType(name)
    owner.__file__ = "qualification_process.py"
    sys.modules[name] = owner
    exec(compile(source, owner.__file__, "exec"), owner.__dict__)  # noqa: S102 - checked module source bundled by the maintained SSH owner, not request data.
    owner.__dict__["_PACKAGED_SOURCE"] = source.encode("utf-8")
    archive_name = "batocera_gow.host.native_image_archive"
    archive = types.ModuleType(archive_name)
    archive.__file__ = "native_image_archive.py"
    archive_source = bundle["native_image_archive"]
    if not isinstance(archive_source, str):
        message = "Invalid checked image archive source"
        raise TypeError(message)
    sys.modules[archive_name] = archive
    exec(compile(archive_source, archive.__file__, "exec"), archive.__dict__)  # noqa: S102 - fixed maintained format admission, never request data.
    audio_name = "batocera_gow.host.audio_health"
    audio = types.ModuleType(audio_name)
    audio.__file__ = "audio_health.py"
    audio_source = bundle["audio_health"]
    if not isinstance(audio_source, str):
        message = "Invalid checked audio health source"
        raise TypeError(message)
    sys.modules[audio_name] = audio
    exec(compile(audio_source, audio.__file__, "exec"), audio.__dict__)  # noqa: S102 - checked stdlib audio policy, never request data.
    staging_name = "batocera_gow.host.development_remote"
    staging = types.ModuleType(staging_name)
    staging.__file__ = "development_remote.py"
    staging_source = bundle["development_remote"]
    if not isinstance(staging_source, str):
        message = "Invalid checked development staging source"
        raise TypeError(message)
    sys.modules[staging_name] = staging
    exec(compile(staging_source, staging.__file__, "exec"), staging.__dict__)  # noqa: S102 - checked stdlib module, not request data.
    process_source = bundle["parent_input_remote"]
    if not isinstance(process_source, str):
        message = "Invalid checked process adapter source"
        raise TypeError(message)
    process_name = "batocera_gow.host.parent_input_remote"
    process_module = types.ModuleType(process_name)
    process_module.__file__ = "parent_input_remote.py"
    sys.modules[process_name] = process_module
    exec(  # noqa: S102 - maintained stdlib-only process adapter, never request data.
        compile(process_source, process_module.__file__, "exec"),
        process_module.__dict__,
    )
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
        "qualification_process",
        "parent_input_remote",
        "development_remote",
        "audio_health",
        "native_image_archive",
        "output_references",
        "cleanup_target",
        "selection",
        "integration_cases",
        "renderer_provider_contract",
        "renderer_provider",
        "renderer_provider_remote",
    }:
        message = "Invalid checked native payload bundle"
        raise ValueError(message)
    helper = _install_process_modules(bundle)
    _install_helper_dependencies(bundle)
    namespace: dict[str, object] = {
        "__name__": "native_local_storage"
        if local
        else "native_local"
        if local_native
        else "__main__",
        "__file__": "native_remote.py",
    }
    exec(compile(helper, "native_remote.py", "exec"), namespace)  # noqa: S102 - checked helper source bundled by the maintained SSH owner, not request data.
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
