"""Test mount admission."""

import json
from functools import partial
from pathlib import Path

import pytest

from batocera_gow.host.build.inputs import (
    required_compiled_artifacts,
    required_compiled_inputs,
)
from batocera_gow.host.development.snapshot import (
    admit_image_runtime,
    validate_development_mounts,
)
from batocera_gow.host.qualification.parent.native import (
    parent_development_arguments,
    validate_parent_development,
)
from batocera_gow.runtime.development import validate_execution_mode
from batocera_gow.runtime.selection import profile_selection


def test_effective_mounts_refuse_packaged_writable_mixed_and_extra_shadows() -> None:
    """Reject packaged, writable, mixed and extra effective code mounts."""
    expected = [
        {
            "source": "/owned/one/runtime/batocera_gow",
            "destination": "/opt/gow-full-x86/batocera_gow",
            "mode": "ro",
        }
    ]
    mount: dict[str, object] = {
        "Source": "/owned/one/runtime/batocera_gow",
        "Destination": "/opt/gow-full-x86/batocera_gow",
        "Type": "bind",
        "RW": False,
    }
    validate_development_mounts(mounts=[mount], expected=expected, mode="development")
    for mode, actual in (
        ("packaged", [mount]),
        ("development", [{**mount, "RW": True}]),
        ("development", [{**mount, "Source": "/owned/two/runtime/batocera_gow"}]),
        ("development", [mount, {**mount, "Destination": "/opt"}]),
    ):
        with pytest.raises(ValueError, match="mount"):
            validate_development_mounts(
                mounts=actual,
                expected=expected if mode == "development" else [],
                mode=mode,
            )


def test_installed_guard_rejects_real_code_shadow_regardless_of_mode_label(
    tmp_path: Path,
) -> None:
    """Check actual code mounts rather than trusting the mode label."""
    mounts = tmp_path / "mountinfo"
    mounts.write_text(
        "1 0 0:1 / / rw - overlay overlay rw\n"
        "2 1 0:2 /source /opt/gow-full-x86/batocera_gow ro"
        " - ext4 /dev/disk ro\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Packaged mode"):
        validate_execution_mode(
            environment={"GOW_INTEGRATION_MODE": "packaged"}, mountinfo=mounts
        )
    mounts.write_text("1 0 0:1 / / rw - overlay overlay rw\n", encoding="utf-8")
    assert validate_execution_mode(environment={}, mountinfo=mounts) == {
        "mode": "packaged",
        "development_mounts": False,
    }


@pytest.mark.parametrize("damage", ["changed", "missing", "added"])
def test_compiled_inputs_refuse_image_source_mismatches(
    source: Path, native_installed: Path, damage: str
) -> None:
    """Require equal native compiler inputs, not only equal retained bytes."""
    admit = partial(
        admit_image_runtime,
        root=source,
        installed=native_installed,
        selection=profile_selection("batocera-v44-v3"),
        cases=("mrboom/x11",),
    )
    compared = admit()["compared_inputs"]
    assert isinstance(compared, list)
    assert "native-parent-input/include/pointer.h" in compared
    header = source / "build-assets/native-parent-input/include/pointer.h"
    if damage == "changed":
        header.write_text("changed ABI declaration\n", encoding="utf-8")
    elif damage == "missing":
        header.unlink()
    else:
        header.with_name("new.h").write_text("added header\n", encoding="utf-8")
    with pytest.raises(ValueError, match="explicit compatible artifact"):
        admit()


def test_parent_attribution_rejects_mixed_mounts() -> None:
    """Keep parent development attribution bound to actual readonly mounts."""
    mount = {
        "source": "/etc/wolf/test-runs/owned/.native-control/development-"
        + "e" * 32
        + "/runtime/batocera_gow",
        "destination": "/opt/gow-full-x86/batocera_gow",
        "mode": "ro",
    }
    environment = {
        "GOW_PARENT_INPUT_MODE": "development",
        "GOW_PARENT_INPUT_DEVELOPMENT_SNAPSHOT": "e" * 32,
        "GOW_PARENT_INPUT_DEVELOPMENT_MOUNTS": json.dumps([mount]),
    }
    arguments = parent_development_arguments(environment)
    assert "GOW_INTEGRATION_MODE=development" in arguments
    assert "GOW_DEVELOPMENT_SNAPSHOT=" + "e" * 32 in arguments
    actual = {
        "Type": "bind",
        "Source": mount["source"],
        "Destination": mount["destination"],
        "RW": False,
    }
    validate_parent_development({"Mounts": [actual]}, environment)
    with pytest.raises(ValueError, match="code mounts"):
        validate_parent_development({"Mounts": [{**actual, "RW": True}]}, environment)
    with pytest.raises(ValueError, match="code mounts"):
        validate_parent_development({"Mounts": [actual]}, {})
    with pytest.raises(ValueError, match="Packaged"):
        parent_development_arguments(
            {**environment, "GOW_PARENT_INPUT_MODE": "packaged"}
        )


def test_x11_parent_does_not_require_wayland_receiver(source: Path) -> None:
    """Keep X11 compiled inputs independent of the Wayland receiver."""
    native = source / "build-assets/native-parent-input"
    native.mkdir()
    (native / "parent-pointer.c").write_text("pointer source", encoding="utf-8")
    (native / "build.sh").write_text("pointer build", encoding="utf-8")
    selection = profile_selection("batocera-v44-v3")
    x11 = ("parent-input/test_parent_pointer_button_and_scroll_once[x11]",)
    wayland = ("parent-input/test_parent_pointer_button_and_scroll_once[wayland]",)
    x11_inputs = required_compiled_inputs(root=source, selection=selection, cases=x11)
    wayland_inputs = required_compiled_inputs(
        root=source, selection=selection, cases=wayland
    )
    assert all(entry.destination.parts[0] != "parent-input" for entry in x11_inputs)
    assert {
        entry.destination.as_posix()
        for entry in wayland_inputs
        if entry.destination.parts[0] == "parent-input"
    } == {
        "parent-input/receiver.c",
        "parent-input/build.sh",
        "parent-input/PROJECT-LICENSE",
    }
    assert "parent-input/native-receiver" not in required_compiled_artifacts(
        selection, x11
    )
    assert "parent-input/native-receiver" in required_compiled_artifacts(
        selection, wayland
    )
