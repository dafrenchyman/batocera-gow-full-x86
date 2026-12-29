"""Pinned Windows SDL support, protocol and scenario identities."""

from pathlib import Path

from batocera_gow.runtime.resources import RUNTIME_ROOT

SDL_REVISION = "e11183ea6caa3ae4895f4bc54cad2bbb0e365417"  # pragma: allowlist secret
DOS_HEADER_BYTES = 64
PE_MACHINE_AMD64 = 0x8664
PE_OPTIONAL_64 = 0x20B
SUPPORT = RUNTIME_ROOT / "windows-support"
OBSERVER = SUPPORT / "windows-sdl-probe.exe"
PREFIX = Path("/userdata/system/.system-windows-sdl/prefix")
LEAVES = ("system/windows-sdl/virtual", "system/windows-sdl/empty")
STEPS = ("installed-support", "windows-observation", "owned-wine-settlement")
TRANSITIONS = (
    "raw_button_transitions",
    "mapped_button_transitions",
    "raw_axis_transitions",
    "mapped_axis_transitions",
)
COMPANIONS = (
    "probe.c",
    "CMakeLists.txt",
    "Dockerfile",
    "build-windows-sdl-probe.sh",
    "LICENSE",
    "SDL-LICENSE.txt",
    "BUILD-INFO.txt",
    "SDL-source.tar.gz",
)
