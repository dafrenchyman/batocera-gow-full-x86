"""Read-only host render-device and selected-source prerequisites."""

import os
import stat
from collections.abc import Sequence
from pathlib import Path

from .actor import clock_record, file_identity, read_proc
from .contract import ProviderError
from .namespace import SourceView


def render_device(device: int) -> dict[str, object] | None:
    """Join an actor character-device number to actual host DRM metadata."""
    major, minor = os.major(device), os.minor(device)
    node = Path(f"/sys/dev/char/{major}:{minor}")
    if not node.exists():
        return None
    subsystem = (node / "subsystem").resolve(strict=True).name
    if subsystem != "drm":
        return None
    uevent = dict(
        line.split("=", 1)
        for line in read_proc(node / "uevent", 4096).decode("ascii").splitlines()
        if "=" in line
    )
    if not uevent.get("DEVNAME", "").startswith("dri/renderD"):
        return None
    if uevent.get("MAJOR") != str(major) or uevent.get("MINOR") != str(minor):
        message = "Actor render FD differs from host sysfs dev_t"
        raise ProviderError(message)
    pci = (node / "device").resolve(strict=True)
    facts: dict[str, object] = {
        "major": major,
        "minor": minor,
        "subsystem": subsystem,
        "device_path": str(pci),
        "pci_slot": pci.name,
        "driver": (pci / "driver").resolve(strict=True).name,
    }
    for attribute in (
        "vendor",
        "device",
        "subsystem_vendor",
        "subsystem_device",
        "class",
    ):
        facts[attribute] = read_proc(pci / attribute, 4096).decode("ascii").strip()
    kernel: dict[str, object] = {"release": os.uname().release}
    if facts["driver"] == "nvidia":
        kernel["driver_version"] = read_proc(
            Path("/proc/driver/nvidia/version"), 8192
        ).decode("utf-8")
        kernel["firmware"] = read_proc(
            Path("/proc/driver/nvidia/gpus") / pci.name / "information", 8192
        ).decode("utf-8")
    return {"major": major, "minor": minor, "sysfs": facts, "kernel": kernel}


def provider_prerequisites(
    *,
    render_node: Path,
    sources: Sequence[SourceView],
) -> dict[str, object]:
    """Observe required host GPU, source and map_files access before actions."""
    info = render_node.stat()
    if not stat.S_ISCHR(info.st_mode):
        message = "Provider render prerequisite is not a character device"
        raise ProviderError(message)
    device = render_device(info.st_rdev)
    if device is None:
        message = "Provider render prerequisite is not a host DRM render node"
        raise ProviderError(message)
    mapped = next(Path("/proc/self/map_files").iterdir())
    if not stat.S_ISREG(mapped.stat().st_mode):
        message = "Provider mapped backing access is unavailable"
        raise ProviderError(message)
    source_records: list[dict[str, object]] = []
    for view in sources:
        source_info = view.source.stat()
        if not stat.S_ISDIR(source_info.st_mode):
            message = "Provider selected source is not a directory"
            raise ProviderError(message)
        with os.scandir(view.source) as entries:
            next(entries, None)
        source_records.append(
            {
                "source": str(view.source),
                "destination": view.destination,
                "identity": file_identity(source_info),
            }
        )
    if not source_records:
        message = "Provider selected injected source is unavailable"
        raise ProviderError(message)
    return {"device": device, "sources": source_records, "clock": clock_record()}
