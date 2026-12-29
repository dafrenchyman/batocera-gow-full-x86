"""Own synthetic appliance paths and inert injected GPU metadata."""

import json
from pathlib import Path

import pytest

from batocera_gow.runtime.session import environment as session_environment
from batocera_gow.runtime.session import identity, legacy, state


class RootedPaths:
    """Redirect absolute appliance paths into one independently owned directory."""

    def __init__(self, root: Path) -> None:
        """Borrow the directory containing this test's appliance filesystem."""
        self.root: Path = root

    def __call__(self, value: str | Path) -> Path:
        """Keep fixture paths intact and redirect other absolute paths."""
        path = Path(value)
        if path.is_absolute() and not path.is_relative_to(self.root):
            return self.root / path.relative_to("/")
        return path

    def file(self, name: str, content: str = "fixture\n") -> Path:
        """Create one appliance file and its owned parent directories."""
        path = self(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path


@pytest.fixture
def appliance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> RootedPaths:
    """Confine runtime pathname access without replacing its filesystem decisions."""
    paths = RootedPaths(tmp_path)
    monkeypatch.setattr(state, "Path", paths)
    monkeypatch.setattr(identity, "Path", paths)
    monkeypatch.setattr(legacy, "Path", paths)
    monkeypatch.setattr(session_environment, "Path", paths)
    return paths


@pytest.fixture
def nvidia_payload(appliance: RootedPaths) -> RootedPaths:
    """Create inert driver names and manifests, never load their dummy bytes."""
    for directory in ("lib", "lib32"):
        for library in ("libcuda.so.1", "libGLX_nvidia.so.0", "libEGL_nvidia.so.0"):
            appliance.file(f"/usr/nvidia/{directory}/{library}")
    appliance.file("/usr/nvidia/lib/libnvidia-egl-wayland.so.1")
    appliance.file("/dev/nvidiactl")
    for name in (
        "glvnd/egl_vendor.d/10_nvidia.json",
        "vulkan/icd.d/nvidia_icd.json",
        "egl/egl_external_platform.d/10_wayland.json",
    ):
        appliance.file(
            "/usr/nvidia/share/" + name,
            json.dumps(
                {
                    "file_format_version": "1.0.0",
                    "ICD": {
                        "library_path": "libnvidia-egl-wayland.so.1",
                        "api_version": "1.3.275",
                    },
                    "vendor_extension": {"keep": True},
                }
            ),
        )
    return appliance
