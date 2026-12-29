"""Test snapshots."""

import json
from pathlib import Path

import pytest

from batocera_gow.host.build.inputs import stage_project_inputs
from batocera_gow.host.development.snapshot import admit_image_runtime
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.development.snapshot_fixtures import snapshot


def test_snapshot_is_fresh_frozen_complete_and_preserves_mixed_image_assets(
    source: Path, installed: Path, tmp_path: Path
) -> None:
    """Freeze fresh code without shadowing protected stock assets."""
    parent = tmp_path / "runs"
    parent.mkdir(mode=0o700)
    first = snapshot(source, installed, parent)
    (source / "src/batocera_gow/runtime/scenario.py").write_text(
        "CHANGED = False\n", encoding="utf-8"
    )
    second = snapshot(source, installed, parent)
    assert first.path != second.path
    assert first.path.stat().st_mode & 0o777 == 0o700
    assert (first.path / "runtime/batocera_gow/runtime/scenario.py").read_text(
        encoding="utf-8"
    ) == "CHANGED = True\n"
    assert (
        first.path / "runtime/batocera_gow/runtime/scenario.py"
    ).stat().st_mode & 0o222 == 0
    destinations = {mount["destination"] for mount in first.mounts()}
    assert "/opt/gow-full-x86/batocera_gow" in destinations
    assert "/opt/gow-full-x86/entrypoint.sh" in destinations
    assert not (first.path / "runtime/.env.local").exists()
    assert not (first.path / "runtime/old-image.tar").exists()
    assert "/opt/gow-full-x86" not in destinations
    for name in (
        "stock-share.tar",
        "bridge.env",
        "image-selection.json",
        "parent-input",
        "native-parent-input",
        "windows-support",
    ):
        assert "/opt/gow-full-x86/" + name not in destinations
    assert not (first.path / "runtime/.env").exists()
    assert not (first.path / "runtime/batocera_gow/host").exists()
    assert not list(first.path.rglob("*.pyc"))
    first.retire(consumers=[], visibility_complete=True)
    second.retire(consumers=[], visibility_complete=True)


@pytest.mark.parametrize(
    "damage", ["dependency", "layout", "selection", "seed", "bridge"]
)
def test_unknown_or_changed_image_interface_refuses_before_stage(
    source: Path, installed: Path, damage: str
) -> None:
    """Refuse each changed or unknown image compatibility input."""
    if damage == "dependency":
        (source / "build-assets/bridge.nix").write_text(
            "changed dependency\n", encoding="utf-8"
        )
    elif damage == "layout":
        (installed / "runtime-inputs.json").unlink()
    elif damage == "selection":
        (installed / "image-selection.json").write_text(
            json.dumps(profile_selection("batocera-v44-v3").record()), encoding="utf-8"
        )
    elif damage == "seed":
        (installed / "seed-presence.json").write_text(
            '{"regular":false,"size":0}', encoding="utf-8"
        )
    else:
        (installed / "bridge.env").write_text("unknown", encoding="utf-8")
    with pytest.raises((ValueError, FileNotFoundError)):
        admit_image_runtime(
            root=source,
            installed=installed,
            selection=profile_selection("batocera-v43.1-generic"),
            cases=("mrboom/x11",),
        )


def test_symlink_source_refuses_without_reading_outside_payload(
    source: Path, tmp_path: Path
) -> None:
    """Refuse source symlinks without reading the external target."""
    outside = tmp_path / "secret"
    outside.write_text("secret", encoding="utf-8")
    (source / "src/batocera_gow/runtime/escape.py").symlink_to(outside)
    with pytest.raises(ValueError, match="links"):
        stage_project_inputs(
            root=source,
            destination=tmp_path / "stage",
            selection=profile_selection("batocera-v43.1-generic"),
        )


def test_stopped_bind_consumer_and_unknown_visibility_protect_snapshot(
    source: Path, installed: Path, tmp_path: Path
) -> None:
    """Keep frozen source while bind consumers or visibility are unresolved."""
    parent = tmp_path / "runs"
    parent.mkdir(mode=0o700)
    owned = snapshot(source, installed, parent)
    with pytest.raises(ValueError, match="visibility"):
        owned.retire(consumers=[], visibility_complete=False)
    with pytest.raises(ValueError, match="stopped"):
        owned.retire(
            consumers=[
                {
                    "State": {"Running": False},
                    "Mounts": [
                        {
                            "Type": "bind",
                            "Source": str(owned.path / "runtime/batocera_gow"),
                        }
                    ],
                }
            ],
            visibility_complete=True,
        )
    assert owned.path.is_dir()
    owned.retire(consumers=[], visibility_complete=True)
    assert not owned.path.exists()


def test_bind_alias_and_unavailable_sources_protect_snapshot(
    source: Path, installed: Path, tmp_path: Path
) -> None:
    """Retain source for aliases and unresolved bind-source paths."""
    parent = tmp_path / "runs"
    parent.mkdir(mode=0o700)
    owned = snapshot(source, installed, parent)
    alias = tmp_path / "alias"
    alias.symlink_to(owned.path / "runtime/batocera_gow", target_is_directory=True)
    with pytest.raises(ValueError, match="stopped"):
        owned.retire(
            consumers=[{"Mounts": [{"Type": "bind", "Source": str(alias)}]}],
            visibility_complete=True,
        )
    alias.unlink()
    with pytest.raises(FileNotFoundError):
        owned.retire(
            consumers=[{"Mounts": [{"Type": "bind", "Source": str(alias)}]}],
            visibility_complete=True,
        )
    assert owned.path.exists()
    owned.retire(consumers=[], visibility_complete=True)
