"""Model retained provider evidence using actual local identity and dev_t facts."""

import copy
import os
from pathlib import Path

from batocera_gow.runtime.diagnostics.emulators.renderer.actor import clock_record


def actor_receipt_fixture() -> dict[str, object]:
    """Describe independent retained actor authority without a live process."""
    clock = clock_record()
    pidns = [1, 100]
    mntns = [1, 200]
    return {
        "schema": 1,
        "clock": clock,
        "observed_ns": 1,
        "actor": {
            "pid": 20,
            "parent": 10,
            "start": 200,
            "pid_namespace": pidns,
            "mount_namespace": mntns,
            "executable": [2, 300],
        },
        "launcher": {
            "pid": 10,
            "parent": 1,
            "start": 100,
            "pid_namespace": pidns,
            "mount_namespace": mntns,
            "executable": [2, 301],
        },
        "media": "/userdata/roms/private.chd",
        "media_identity": "b" * 32,
        "argv": [
            "/usr/bin/duckstation-qt",
            "-batch",
            "-nogui",
            "--",
            "/userdata/roms/private.chd",
        ],
        "launcher_argv": [
            "/usr/bin/python3",
            "/usr/bin/emulatorlauncher",
            "-system",
            "psx",
            "-emulator",
            "duckstation",
            "-core",
            "duckstation",
            "-rom",
            "/userdata/roms/private.chd",
        ],
        "launch_route": "stock-configgen",
        "game_start": None,
        "renderer": "Vulkan",
    }


def structured_bracket(tmp_path: Path) -> tuple[dict[str, object], dict[str, object]]:
    """Model retained wire shape with real file/dev_t facts, not native GPU proof."""
    receipt = actor_receipt_fixture()
    provider = tmp_path / "libnvidia-misleading-615.so"
    provider.write_bytes(b"structured consumer fixture only")
    info = provider.stat()
    root_info = tmp_path.stat()
    obj = {
        "path": "/usr/nvidia/libnvidia-misleading-615.so",
        "maps_identity": [info.st_dev, info.st_ino],
        "map_files_identity": [info.st_dev, info.st_ino],
        "actor_root_identity": [info.st_dev, info.st_ino],
        "mount": {
            "id": 1,
            "root": "/",
            "point": "/usr/nvidia",
            "filesystem": "fixture",
            "source": "fixture-volume",
        },
        "source": {
            "kind": "injected",
            "identity": [info.st_dev, info.st_ino],
            "root_identity": [root_info.st_dev, root_info.st_ino],
            "path": str(provider),
        },
    }
    # The device number is from a real character device. The structured sysfs
    # fixture exercises retained joins only, not host GPU acquisition.
    devt = Path("/dev/null").stat().st_rdev
    major, minor = os.major(devt), os.minor(devt)
    device = {
        "major": major,
        "minor": minor,
        "fds": [3],
        "sysfs": {
            "major": major,
            "minor": minor,
            "subsystem": "drm",
            "pci_slot": "0000:01:00.0",
            "vendor": "0x10de",
            "device": "0x2204",
            "driver": "fixture",
            "device_path": "/sys/fixture",
        },
        "kernel": {"release": os.uname().release},
    }
    before = {
        "actor": receipt["actor"],
        "clock": receipt["clock"],
        "started_ns": 10,
        "ended_ns": 20,
        "live": True,
        "objects": [obj],
        "devices": [device],
        "publication_before": None,
        "publication_after": None,
    }
    after = copy.deepcopy(before)
    after.update(
        started_ns=30,
        ended_ns=40,
        publication_before=[1, 400],
        publication_after=[1, 400],
    )
    boundary = {
        "case": "psx-duckstation-vulkan",
        "boundary": "before-chord",
        "status": "incomplete",
        "clock": receipt["clock"],
        "emulator": {"pid": 20, "start": 200, "live": True},
        "launcher": {"pid": 10, "start": 100, "code": None},
    }
    proof: dict[str, object] = {
        "schema": 1,
        "status": "complete",
        "coverage": "observed",
        "receipt": receipt,
        "before": before,
        "after": after,
        "boundary": boundary,
        "boundary_identity": [1, 400],
        "selected_device": [major, minor],
        "source_roots": [
            {
                "source": str(tmp_path),
                "destination": "/usr/nvidia",
                "identity": [root_info.st_dev, root_info.st_ino],
            }
        ],
        "limits": [
            "non-atomic",
            "loaded-objects-not-exclusive-execution",
            "transients-not-excluded",
        ],
    }
    report: dict[str, object] = {
        "case": "psx-duckstation-vulkan",
        "media": {"identity": "b" * 32},
        "transition": {
            "emulator": {"pid": 20, "start": 200},
            "native_guide_start": True,
            "same_emulator_exited": True,
            "launcher_code": 0,
            "forced_teardown": False,
        },
        "renderer": {"pid": 20, "start": 200, "selected": "Vulkan", "active": "Vulkan"},
    }
    return proof, report
