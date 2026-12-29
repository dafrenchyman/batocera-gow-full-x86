"""Snapshot fixtures."""

import json
import shutil
from pathlib import Path

import pytest

from batocera_gow.host.build.inputs import stage_project_inputs
from batocera_gow.host.development.snapshot import (
    DevelopmentSnapshot,
    admit_image_runtime,
)
from batocera_gow.runtime.selection import profile_selection


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """Independent source tree, never a worker's partially written module."""
    root = tmp_path / "source"
    for name, text in {
        "src/batocera_gow/__init__.py": "",
        "src/batocera_gow/runtime/__init__.py": "",
        "src/batocera_gow/runtime/scenario.py": "CHANGED = True\n",
        "src/batocera_gow/runtime/__pycache__/ignored.pyc": "private bytecode",
        "src/batocera_gow/host/private.py": "private host source",
        "build-assets/runtime/entrypoint.sh": "#!/bin/sh\n",
        "build-assets/runtime/emulator-wrappers/game": "#!/bin/sh\n",
        "build-assets/runtime/parent-input/receiver.c": "receiver source\n",
        "build-assets/runtime/parent-input/build.sh": "receiver build\n",
        "build-assets/bridge.nix": "dependency declaration\n",
        "build-assets/builder.Dockerfile": "compiler declaration\n",
        "build-assets/runtime/.env.local": "PRIVATE=secret\n",
        "build-assets/runtime/old-image.tar": "archive not runtime\n",
        "tests/assets/input/.env": "PRIVATE=secret\n",
        "tests/assets/input/controller.json": "{}\n",
        "LICENSE": "legal notice\n",
        ".env": "PRIVATE=secret\n",
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def installed(source: Path, tmp_path: Path) -> Path:
    """Controlled image view with independent seed and dependency receipts."""
    root = tmp_path / "image"
    selection = profile_selection("batocera-v43.1-generic")
    stage_project_inputs(root=source, destination=root, selection=selection)
    (root / "image-selection.json").write_text(
        json.dumps(selection.record()), encoding="utf-8"
    )
    (root / "bridge.env").write_text(
        "export TOOL=/nix/store/selected/tool\n", encoding="utf-8"
    )
    (root / "seed-presence.json").write_text(
        '{"regular":true,"size":1234}', encoding="utf-8"
    )
    (root / "dependency-interface.json").write_text(
        json.dumps(
            {
                "selection": selection.record(),
                "bridge_env": "export TOOL=/nix/store/selected/tool\n",
            }
        ),
        encoding="utf-8",
    )
    captured = root / ".source-inputs/build-assets/bridge.nix"
    captured.parent.mkdir(parents=True)
    captured.write_bytes((source / "build-assets/bridge.nix").read_bytes())
    return root


def snapshot(source: Path, installed: Path, parent: Path) -> DevelopmentSnapshot:
    """Freeze independent fixture source after exact image-interface admission."""
    selection = profile_selection("batocera-v43.1-generic")
    compatibility = admit_image_runtime(
        root=source, installed=installed, selection=selection, cases=("mrboom/x11",)
    )
    return DevelopmentSnapshot.create(
        root=source,
        parent=parent,
        selection=selection,
        image="sha256:" + "a" * 64,
        build_id="b" * 32,
        compatibility=compatibility,
    )


@pytest.fixture
def native_installed(source: Path, installed: Path, tmp_path: Path) -> Path:
    """Package an independent native input footprint and compatible support view."""
    native = source / "build-assets/native-parent-input"
    (native / "include").mkdir(parents=True)
    for name, content in {
        "include/pointer.h": "original ABI declaration\n",
        "parent-pointer.c": "original implementation\n",
        "build.sh": "original compiler command\n",
    }.items():
        (native / name).write_text(content, encoding="utf-8")
    selection = profile_selection("batocera-v44-v3")
    image = tmp_path / "native-image"
    stage_project_inputs(root=source, destination=image, selection=selection)
    (image / "image-selection.json").write_text(
        json.dumps(selection.record()), encoding="utf-8"
    )
    for name in ("bridge.env", "seed-presence.json"):
        shutil.copyfile(installed / name, image / name)
    (image / "dependency-interface.json").write_text(
        json.dumps(
            {
                "selection": selection.record(),
                "bridge_env": "export TOOL=/nix/store/selected/tool\n",
            }
        ),
        encoding="utf-8",
    )
    captured = image / ".source-inputs/build-assets/bridge.nix"
    captured.parent.mkdir(parents=True)
    shutil.copyfile(source / "build-assets/bridge.nix", captured)
    (image / "native-parent-input/parent-pointer.so").write_bytes(
        b"\x7fELF\x02\x01" + b"\0" * 12 + b"\x3e\0"
    )
    (image / "native-parent-input/build-info.txt").write_text(
        "fixture", encoding="utf-8"
    )
    for name in ("startup.py", "runtime.py"):
        (image / name).write_text("fixture image entry point\n", encoding="utf-8")
    return image
