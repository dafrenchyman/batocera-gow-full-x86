"""Prepare stock audio and injected GPU loaders for either display integration."""

import json
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, NoReturn

from batocera_gow.runtime.project_debug import debug_value
from batocera_gow.runtime.resources import RUNTIME_ROOT


def normalize_audio(env: dict[str, str]) -> dict[str, str]:
    """Route both SDL versions through ALSA to the required Wolf Pulse session.

    The supplied environment is updated in place and returned.
    """
    server = env.get("PULSE_SERVER")
    if not server or not env.get("PULSE_SINK") or not env.get("PULSE_SOURCE"):
        message = "Wolf session Pulse server, sink and source are required"
        raise RuntimeError(message)
    if server.startswith("/"):
        env["PULSE_SERVER"] = "unix:" + server
    # Stock SDL2 lacks a Pulse backend; route both SDL versions through the
    # session's ALSA Pulse plugin rather than the appliance's PipeWire server.
    for variable in ("SDL_AUDIODRIVER", "SDL_AUDIO_DRIVER"):
        env[variable] = "alsa"
    env["ALSA_CONFIG_PATH"] = str(RUNTIME_ROOT / "alsa.conf")
    return env


def require_alsa_pulse() -> None:
    """Refuse startup unless both stock ALSA Pulse plugins are present."""
    for module in ("pcm", "ctl"):
        if not any(
            Path("/usr").glob(f"lib*/alsa-lib/libasound_module_{module}_pulse.so")
        ) and not any(
            Path("/usr/lib").glob(f"*/alsa-lib/libasound_module_{module}_pulse.so")
        ):
            message = "stock ALSA Pulse " + module + " module is missing"
            raise RuntimeError(message)


def _reject_manifest(message: str) -> NoReturn:
    """Preserve runtime startup failure behavior for incompatible vendor JSON."""
    raise RuntimeError(message)


def _driver_manifest(path: Path) -> tuple[dict[str, object], dict[str, object]]:
    """Decode vendor JSON while retaining fields unrelated to the library path."""
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        message = "invalid NVIDIA driver manifest: " + str(path)
        _reject_manifest(message)
    document: dict[str, object] = {}
    for key, value in raw.items():
        if not isinstance(key, str):
            message = "invalid NVIDIA driver manifest key"
            _reject_manifest(message)
        document[key] = value
    raw_icd = document.get("ICD")
    if not isinstance(raw_icd, dict):
        message = "missing NVIDIA driver manifest ICD"
        _reject_manifest(message)
    icd: dict[str, object] = {}
    for key, value in raw_icd.items():
        if not isinstance(key, str):
            message = "invalid NVIDIA driver manifest ICD key"
            _reject_manifest(message)
        icd[key] = value
    if not isinstance(icd.get("library_path"), str):
        message = "missing NVIDIA driver manifest library_path"
        _reject_manifest(message)
    document["ICD"] = icd
    return document, icd


def _external_platforms(payload: Path, runtime: Path) -> list[str]:
    """Write private EGL platform selectors for the injected vendor libraries."""
    external = []
    for source in sorted(
        (payload / "share/egl/egl_external_platform.d").glob("*.json")
    ):
        data, icd = _driver_manifest(source)
        library_path = icd["library_path"]
        if not isinstance(library_path, str):
            message = "invalid NVIDIA EGL platform library path"
            _reject_manifest(message)
        library = payload / "lib" / Path(library_path).name
        if not library.is_file():
            message = "missing injected NVIDIA EGL platform library: " + str(library)
            raise RuntimeError(message)
        icd["library_path"] = str(library)
        destination = runtime / source.name
        destination.write_text(json.dumps(data), encoding="utf-8")
        external.append(str(destination))
    return external


def nvidia_environments(
    *,
    env: Mapping[str, str],
    runtime: Path,
    role: Literal["legacy-x11", "native-gles"],
) -> tuple[dict[str, str], dict[str, str]]:
    """Write private vendor selectors and role-specific application preloads.

    Injected NVIDIA files and stock loader symlinks remain unchanged. The caller
    owns the private runtime directory and removes it after failed startup.
    Native EGL/GLES must resolve GL entry points through stock GLVND, not the
    GLX vendor's globally interposed symbols. Legacy X11/Wine retains its
    existing vendor preload; both roles keep injected CUDA lookup.
    """
    payload = Path("/usr/nvidia")
    glx = sorted(p for p in payload.glob("lib/libGLX_nvidia.so*") if p.is_file())
    egl = sorted(p for p in payload.glob("lib/libEGL_nvidia.so*") if p.is_file())
    if not glx or not egl or not Path("/dev/nvidiactl").exists():
        message = "NVIDIA device or injected /usr/nvidia/lib GLX/EGL payload is missing"
        raise RuntimeError(message)
    driver_dirs = [str(payload / "lib"), str(payload / "lib32")]
    # Preserve the injected ICD API version and point each vendor loader at the
    # injected implementation, not the appliance's potentially older driver.
    egl_data, egl_icd = _driver_manifest(
        payload / "share/glvnd/egl_vendor.d/10_nvidia.json"
    )
    vk_data, vk_icd = _driver_manifest(payload / "share/vulkan/icd.d/nvidia_icd.json")
    egl_icd["library_path"] = str(egl[0])
    vk_icd["library_path"] = str(glx[0])
    egl_json = runtime / "nvidia-egl.json"
    egl_json.write_text(json.dumps(egl_data), encoding="utf-8")
    vk_json = runtime / "nvidia-vulkan.json"
    vk_json.write_text(json.dumps(vk_data), encoding="utf-8")
    common = {
        "__GLX_VENDOR_LIBRARY_NAME": "nvidia",
        "__EGL_VENDOR_LIBRARY_FILENAMES": str(egl_json),
        "VK_ICD_FILENAMES": str(vk_json),
        "VK_DRIVER_FILES": str(vk_json),
        "GBM_BACKEND": "nvidia-drm",
        "GBM_BACKENDS_PATH": str(payload / "lib/gbm"),
    }
    external = _external_platforms(payload, runtime)
    if external:
        common["__EGL_EXTERNAL_PLATFORM_CONFIG_FILENAMES"] = ":".join(external)
    app = dict(env, **common)
    app["GOW_DEBUG"] = debug_value(env)
    app["LD_LIBRARY_PATH"] = ":".join(
        driver_dirs + ([env["LD_LIBRARY_PATH"]] if env.get("LD_LIBRARY_PATH") else [])
    )
    # Stock configgen and Wine can replace LD_LIBRARY_PATH. Keep CUDA lookup,
    # but preload the GLX vendor only for its existing legacy X11/Wine role.
    libraries = (
        (("libcuda.so.1", "CUDA"), ("libGLX_nvidia.so.0", "GLX"))
        if role == "legacy-x11"
        else (("libcuda.so.1", "CUDA"),)
    )
    cuda = runtime / "injected-cuda"
    for token, directory in (("lib64", "lib"), ("lib", "lib32")):
        destination = cuda / token
        destination.mkdir(mode=0o700, parents=True)
        for name, label in libraries:
            library = payload / directory / name
            if not library.is_file():
                message = f"missing injected NVIDIA {label} library: {library}"
                raise RuntimeError(message)
            (destination / name).symlink_to(library)
    preload = ":".join(str(cuda / "$LIB" / name) for name, _label in libraries)
    app["LD_PRELOAD"] = preload + (
        ":" + env["LD_PRELOAD"] if env.get("LD_PRELOAD") else ""
    )
    bridge = dict(env, **common)
    bridge["GOW_DEBUG"] = app["GOW_DEBUG"]
    bridge["LD_LIBRARY_PATH"] = ":".join(
        driver_dirs
        + (
            [env["GOW_BRIDGE_LIBRARY_PATH"]]
            if env.get("GOW_BRIDGE_LIBRARY_PATH")
            else []
        )
    )
    if env.get("GOW_MESA_DRIVERS"):
        bridge["LIBGL_DRIVERS_PATH"] = env["GOW_MESA_DRIVERS"]
    return bridge, app


def initialize_library_cache() -> None:
    """Refresh stock/injected loader discovery while preserving stock symlinks."""
    # S04populate normally builds this before Python's ctypes/PySDL2 discovery.
    # Wine replaces LD_LIBRARY_PATH, so injected driver dependencies need cache
    # entries too. Keep the stock symlinks, including other NVIDIA versions.
    directories = [
        path for path in ("/usr/nvidia/lib", "/usr/nvidia/lib32") if Path(path).is_dir()
    ]
    directories.extend(("/usr/lib", "/lib", "/lib32", "/usr/lib/mangohud"))
    # -X refreshes cache entries without modifying stock or injected symlinks.
    subprocess.run(  # noqa: S603
        ["/sbin/ldconfig", "-X", *directories], check=True, timeout=30
    )
