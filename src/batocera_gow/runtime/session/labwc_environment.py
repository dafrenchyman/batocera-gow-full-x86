"""Prepare native application loaders, GPU selection and compositor-only input."""

import json
import os
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.runtime.project_debug import debug_value
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.session.environment import (
    normalize_audio,
    nvidia_environments,
    require_alsa_pulse,
)


def native_environment(env: Mapping[str, str], runtime: Path) -> dict[str, str]:
    """Return stock-native defaults without legacy forced toolkit selections.

    The compositor will populate its children's actual inner DISPLAY and
    WAYLAND_DISPLAY. The parent's socket must never reach a native client.
    """
    result = dict(env)
    result["GOW_DEBUG"] = debug_value(env)
    for name in (
        "DISPLAY",
        "XAUTHORITY",
        "WAYLAND_SOCKET",
        "WAYLAND_DISPLAY",
        "SWAYSOCK",
        "SDL_VIDEODRIVER",
        "SDL_VIDEO_DRIVER",
        "QT_QPA_PLATFORM",
        "GOW_MESA_DRIVERS",
        "GOW_BRIDGE_LIBRARY_PATH",
        "LIBGL_DRIVERS_PATH",
    ):
        result.pop(name, None)
    result.update(
        XDG_RUNTIME_DIR=str(runtime),
        XDG_SESSION_TYPE="wayland",
        XDG_CURRENT_DESKTOP="labwc",
        HOME="/userdata/system",
        PATH=str(RUNTIME_ROOT / "resolution-bin")
        + ":"
        + str(RUNTIME_ROOT / "native-bin")
        + ":"
        + result.get("PATH", "/usr/bin:/bin"),
    )
    return result


def select_gpu(
    *,
    requested: str | None = None,
    devices: Path = Path("/dev/dri"),
    sysfs: Path = Path("/sys/class/drm"),
) -> tuple[Path, Path]:
    """Require the exposed primary/render pair to resolve to the same GPU."""
    renders = sorted(path for path in devices.glob("renderD*") if path.is_char_device())
    if requested is not None:
        render = Path(requested)
        if render not in renders:
            message = "Requested native render device is not exposed"
            raise RuntimeError(message)
    elif len(renders) == 1:
        render = renders[0]
    else:
        message = "Native display requires one explicit exposed render device"
        raise RuntimeError(message)
    render_device = (sysfs / render.name / "device").resolve(strict=True)
    primaries = [
        path
        for path in devices.glob("card[0-9]*")
        if path.is_char_device()
        and (sysfs / path.name / "device").resolve(strict=True) == render_device
    ]
    if len(primaries) != 1:
        message = "Native display requires the matching exposed primary GPU node"
        raise RuntimeError(message)
    return primaries[0], render


def prepare_parent_pointer(
    *,
    env: Mapping[str, str],
    library: Path = RUNTIME_ROOT / "native-parent-input/parent-pointer.so",
    executable: Path = Path("/usr/bin/labwc"),
) -> dict[str, str]:
    """Prepare the release-pinned library for the compositor process only.

    This checks public version metadata, not stock binary provenance or behavior.
    The constructor checks required exports and restores the original loader
    environment before LabWC can exec descendants. The returned values must go
    through stock_privilege_invocation, never into a privilege helper's loader.
    """
    if not library.is_file():
        message = "Native parent-input compatibility library is missing"
        raise RuntimeError(message)
    # Metadata inspection, not a startup behavioral exercise.
    result = subprocess.run(  # noqa: S603 - exact stock executable, no shell.
        args=[str(executable), "--version"],
        env=dict(env),
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    if not re.fullmatch(
        r"labwc 0\.20\.2(?: \([^\r\n]*\))? wlroots-0\.20\.2\n?",
        result.stdout,
    ):
        message = "Parent-input compatibility requires LabWC 0.20.2 with wlroots-0.20.2"
        raise RuntimeError(message)
    prepared = dict(env)
    prepared.pop("GOW_PARENT_POINTER_ORIGINAL_PRELOAD", None)
    original = prepared.get("LD_PRELOAD")
    if original is not None:
        prepared["GOW_PARENT_POINTER_ORIGINAL_PRELOAD"] = original
    prepared["GOW_PARENT_POINTER_PREPARED"] = "labwc-0.20.2/wlroots-0.20.2"
    prepared["LD_PRELOAD"] = str(library) + (":" + original if original else "")
    return prepared


def prepare_native_environment(
    env: Mapping[str, str],
    runtime: Path,
    root_runtime: Path,
    uid: int,
    gid: int,
) -> dict[str, str]:
    """Preserve real GPU/loader/audio assembly and publish its matched node pair."""
    _, injected = nvidia_environments(env=env, runtime=runtime, role="native-gles")
    require_alsa_pulse()
    normalize_audio(injected)
    app = native_environment(injected, runtime)
    primary, render = select_gpu(requested=env.get("WLR_RENDER_DRM_DEVICE"))
    app["WLR_RENDER_DRM_DEVICE"] = str(render)
    (root_runtime / "gpu.json").write_text(
        json.dumps({"primary": str(primary), "render": str(render)}) + "\n",
        encoding="utf-8",
    )
    for directory in runtime.rglob("*"):
        os.chown(directory, uid, gid, follow_symlinks=False)
    return app
