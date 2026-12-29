"""Bind derived verification evidence to actual saved config and added bytes."""

import json
import tarfile
from pathlib import Path

import pytest

from batocera_gow.builder.inventory.verification import verify_derived_archive
from tests.integration.local.builder.inventory.fixtures import (
    project_members,
    saved_image,
    write_tar,
)


def test_derived_save_reads_only_added_bodies_and_saves_actual_evidence(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """A non-TAR base body is never extracted or admitted again."""
    added = write_tar(tmp_path / "added.tar", project_members()).read_bytes()
    archive = tmp_path / "image.tar"
    image, identities = saved_image(archive, layers=[b"already proven base", added])
    output = tmp_path / "verification"
    output.mkdir()
    report = verify_derived_archive(
        archive=archive,
        output=output,
        expected_image=image,
        expected_layers=identities,
        base_layers=identities[:1],
        stock=protected[0],
        base_share_layer=protected[1],
    )
    assert report["image"] == image
    assert report["layers"] == identities
    assert report["layers_verified"] == 1
    assert report["protected_paths"] == 6
    assert report["archive_metadata"] == {
        "schema": 1,
        "path_grammar": "canonical-posix-4096-128-v1",
        "image": image,
        "diff_ids": identities[1:],
        "layers": [
            {
                "archive_bytes": 10240,
                "retained_name_bytes": 47,
                "retained_positions": 4,
                "charged_objects": 4,
                "max_path_bytes": 27,
                "max_path_parts": 3,
            },
        ],
    }
    assert json.loads((output / "inventory-verification.json").read_text()) == report
    assert (
        json.loads((output / "image-config.json").read_text())["rootfs"]["diff_ids"]
        == identities
    )
    assert sorted(path.name for path in output.glob("*.tar")) == [
        "filesystem-layer-001.tar"
    ]
    assert (output / "filesystem-layer-001.tar").read_bytes() == added


@pytest.mark.parametrize("prefix", [[], ["sha256:wrong"], ["all"]])
def test_derived_save_requires_exact_nonempty_base_prefix(
    tmp_path: Path, protected: tuple[Path, Path], prefix: list[str]
) -> None:
    """Base proof cannot be applied to a different or incomplete composition."""
    added = write_tar(tmp_path / "added.tar", project_members()).read_bytes()
    archive = tmp_path / "image.tar"
    image, identities = saved_image(archive, layers=[b"proven", added])
    output = tmp_path / "verification"
    output.mkdir()
    with pytest.raises(ValueError, match="prefix"):
        verify_derived_archive(
            archive=archive,
            output=output,
            expected_image=image,
            expected_layers=identities,
            base_layers=identities if prefix == ["all"] else prefix,
            stock=protected[0],
            base_share_layer=protected[1],
        )
    assert not list(output.iterdir())


@pytest.mark.parametrize(
    "change",
    [
        {"Entrypoint": []},
        {"Cmd": ["/bin/sh"]},
        {"User": "1000"},
        # Serialized abnormal config only; this creates no host temporary path.
        {"WorkingDir": "/tmp"},  # noqa: S108
        {"Volumes": {"/usr": {}}},
        {"Env": ["PATH=/untrusted"]},
    ],
)
def test_derived_save_refuses_abnormal_startup_config(
    tmp_path: Path, protected: tuple[Path, Path], change: dict[str, object]
) -> None:
    """An exact config digest alone does not establish normal application startup."""
    added = write_tar(tmp_path / "added.tar", project_members()).read_bytes()
    archive = tmp_path / "image.tar"
    image, identities = saved_image(
        archive, layers=[b"proven", added], config_changes=change
    )
    output = tmp_path / "verification"
    output.mkdir()
    with pytest.raises(ValueError, match="config"):
        verify_derived_archive(
            archive=archive,
            output=output,
            expected_image=image,
            expected_layers=identities,
            base_layers=identities[:1],
            stock=protected[0],
            base_share_layer=protected[1],
        )
    assert not (output / "inventory-verification.json").exists()


@pytest.mark.parametrize("mismatch", ["image", "order", "bytes", "physical-size"])
def test_actual_saved_config_order_added_bytes_and_physical_bounds_are_checked(
    tmp_path: Path, protected: tuple[Path, Path], mismatch: str
) -> None:
    """Intent cannot replace actual saved config, diff IDs or bounded layers."""
    added = write_tar(tmp_path / "added.tar", project_members()).read_bytes()
    archive = tmp_path / "image.tar"
    image, identities = saved_image(archive, layers=[b"proven", added])
    if mismatch == "image":
        image = "sha256:" + "f" * 64
    elif mismatch == "order":
        identities[1] = "sha256:" + "f" * 64
    else:
        with tarfile.open(archive, "r:") as saved:
            member = saved.getmember("layer-1/layer.tar")
        with archive.open("r+b") as stream:
            if mismatch == "bytes":
                stream.seek(member.offset_data)
                stream.write(b"X")
            else:
                # Only the header changes. The fixture stays a tiny real file.
                member.size = 9_000_000_001
                stream.seek(member.offset)
                stream.write(member.tobuf())
    output = tmp_path / "verification"
    output.mkdir()
    with pytest.raises(
        ValueError,
        match=(
            r"saved image configuration identity mismatch|"
            r"saved image ordered layer identity mismatch|"
            r"saved image ordered layer bytes mismatch|"
            r"saved physical layer is invalid or exceeds publication limit"
        ),
    ):
        verify_derived_archive(
            archive=archive,
            output=output,
            expected_image=image,
            expected_layers=identities,
            base_layers=identities[:1],
            stock=protected[0],
            base_share_layer=protected[1],
        )
    assert not (output / "inventory-verification.json").exists()
