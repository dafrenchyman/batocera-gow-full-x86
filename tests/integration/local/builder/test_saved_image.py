"""Verify real saved layers through an explicitly synthetic Docker transport."""

import io
import json
import shutil
import subprocess
import sys
import tarfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import pytest

from batocera_gow.builder.inventory import cli as inventory_cli
from batocera_gow.builder.inventory import invocation, records, saved
from tests.integration.local.builder.archive_fixtures import (
    AvailableStorage,
    PackageCase,
    create_tar,
    write_members,
)


def test_saved_layer_refuses_nonregular_member_before_creating_copy(
    tmp_path: Path,
) -> None:
    """A Docker manifest cannot select a symlink as its flattened layer."""
    archive = tmp_path / "saved.tar"
    with tarfile.open(archive, "w") as stream:
        data = b'[{"Layers":["layer.tar"]}]'
        manifest = tarfile.TarInfo("manifest.json")
        manifest.size = len(data)
        stream.addfile(manifest, io.BytesIO(data))
        layer = tarfile.TarInfo("layer.tar")
        layer.type, layer.linkname = tarfile.SYMTYPE, "other.tar"
        stream.addfile(layer)
    with pytest.raises(ValueError, match="not a regular file"):
        saved.saved_image_layer(archive, tmp_path)
    assert not (tmp_path / "filesystem-layer.tar").exists()


def test_saved_layer_storage_refusal_cannot_leave_a_partial_copy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The space bound is checked before opening the sole layer destination."""
    archive = tmp_path / "saved.tar"
    write_members(
        archive,
        [
            ("manifest.json", b'[{"Layers":["layer.tar"]}]'),
            ("layer.tar", b"complete layer stream"),
        ],
    )
    original = archive.read_bytes()

    def constrained(_path: Path) -> AvailableStorage:
        return AvailableStorage()

    monkeypatch.setattr(shutil, "disk_usage", constrained)
    with pytest.raises(ValueError, match="at least 42 additional bytes"):
        saved.saved_image_layer(archive, tmp_path)
    assert not (tmp_path / "filesystem-layer.tar").exists()
    assert archive.read_bytes() == original


@dataclass
class ImageTransport:
    """Supply a synthetic Docker-save transport, never a real daemon or image."""

    saved: Path
    output: Path
    reference: Path
    monkeypatch: pytest.MonkeyPatch
    stock_root: Path

    def install(self) -> None:
        """Run installed verification using real host tar at the process boundary.

        The builder uses /usr/bin/tar. Resolving the host tar here deliberately
        establishes host archive behavior only, not a provisioned builder claim.
        """
        original = subprocess.run
        host_tar = shutil.which("tar")
        assert host_tar is not None

        def run(
            command: Sequence[str],
            *,
            stdout: BinaryIO | None = None,
            check: bool = False,
        ) -> subprocess.CompletedProcess[str]:
            argv = list(command)
            if argv[0] == "/usr/bin/tar":
                return original(
                    [host_tar, *argv[1:]], stdout=stdout, check=check, text=True
                )
            assert argv[0] == "synthetic-docker"
            if argv[1:3] == ["image", "save"]:
                assert stdout is not None
                with self.saved.open("rb") as source:
                    shutil.copyfileobj(source, stdout)
                return subprocess.CompletedProcess(argv, 0)
            assert argv[1] == "run"
            # Translation is confined to this external container boundary.
            with self.monkeypatch.context() as context:
                context.setattr(
                    sys,
                    "argv",
                    [
                        "inventory",
                        "unpack-verify",
                        "--archive",
                        str(self.output / "image-save.tar"),
                        "--saved-image",
                        "--reference",
                        str(self.reference),
                        "--stock-root",
                        str(self.stock_root),
                        "--output",
                        str(self.output),
                    ],
                )
                inventory_cli.main()
            return subprocess.CompletedProcess(argv, 0)

        self.monkeypatch.setattr(subprocess, "run", run)


@pytest.mark.parametrize("changed", [False, True])
def test_image_verification_compares_real_layer_and_cleans_only_after_success(
    package_case: PackageCase,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    changed: bool,
) -> None:
    """The save boundary must compare bytes and metadata, not trust its manifest."""
    case = package_case
    if changed:
        (case.source / "usr/lib/core.so").write_bytes(b"unexpected stock replacement")
        create_tar(case.source, case.stock)
    saved = case.project / "saved-fixture.tar"
    write_members(
        saved,
        [
            ("manifest.json", b'[{"Layers":["layer.tar"]}]'),
            ("layer.tar", case.stock.read_bytes()),
        ],
    )
    output = case.project / "verification"
    transport = ImageTransport(saved, output, case.reference, monkeypatch, case.stock)
    transport.install()
    if changed:
        with pytest.raises(ValueError, match="changed stock path: /usr/lib/core"):
            invocation.verify_image(
                case.reference,
                "fixture-image",
                "fixture-builder",
                output,
                project_root=case.project,
                docker=["synthetic-docker"],
                stock_root=case.stock,
            )
        assert not (output / "inventory-verification.json").exists()
        assert (output / "image-save.tar").is_file()
        assert (output / "filesystem-layer.tar").is_file()
        assert (
            output / "unpacked/usr/lib/core.so"
        ).read_bytes() == b"unexpected stock replacement"
    else:
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "inventory",
                "--project-root",
                str(case.project),
                "verify",
                "--reference",
                str(case.reference),
                "--stock-root",
                str(case.stock),
                "--image",
                "fixture-image",
                "--builder",
                "fixture-builder",
                "--output",
                str(output),
                "--docker",
                "synthetic-docker",
            ],
        )
        inventory_cli.main()
        result = json.loads(capsys.readouterr().out)
        assert result == {
            "verified_stock_paths": 8,
            "added_paths": 0,
            "image": "fixture-image",
        }
        assert records.read_object(output / "inventory-verification.json") == {
            "verified_stock_paths": 8,
            "added_paths": 0,
        }
        assert not (output / "unpacked").exists()
        assert not (output / "filesystem-layer.tar").exists()
        assert not (output / "image-save.tar").exists()
    assert saved.is_file()
    assert case.reference.is_file()
    assert (case.source / "core-link").is_symlink()


def test_image_save_process_failure_preserves_partial_evidence_without_success(
    project: Path,
) -> None:
    """A failing external save cannot advance to image extraction or comparison."""
    reference = project / "reference.json"
    reference.write_text('{"schema":1,"entries":{}}', encoding="utf-8")
    output = project / "failed-verification"
    with pytest.raises(subprocess.CalledProcessError) as error:
        invocation.verify_image(
            reference,
            "fixture-image",
            "must-not-run",
            output,
            project_root=project,
            stock_root=project / "stock.tar",
            docker=[
                sys.executable,
                str(Path(__file__).parent / "executable_fixtures/partial_save.py"),
            ],
        )
    assert error.value.returncode == 9
    assert (output / "image-save.tar").read_bytes() == b"partial save"
    assert not (output / "unpacked").exists()
    assert not (output / "inventory-verification.json").exists()


def test_image_verification_refuses_nonfresh_output_before_saving(
    project: Path,
) -> None:
    """Verification will not overwrite prior evidence or contact an external tool."""
    reference = project / "reference.json"
    reference.write_text("{}", encoding="utf-8")
    output = project / "verification"
    output.mkdir()
    sentinel = output / "inventory-verification.json"
    sentinel.write_bytes(b"previous evidence")
    with pytest.raises(ValueError, match="verification output must be fresh"):
        invocation.verify_image(
            reference,
            "fixture-image",
            "fixture-builder",
            output,
            project_root=project,
            docker=["must-not-execute"],
            stock_root=project / "stock.tar",
        )
    assert list(output.iterdir()) == [sentinel]
    assert sentinel.read_bytes() == b"previous evidence"


@pytest.mark.parametrize("escape", ["root", "outside", "symlink"])
def test_image_verification_refuses_unowned_destinations(
    project: Path,
    tmp_path: Path,
    escape: str,
) -> None:
    """Canonical containment is required before any archive or directory write."""
    reference = project / "reference.json"
    reference.write_text("{}", encoding="utf-8")
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    if escape == "root":
        output = project
    elif escape == "outside":
        output = foreign / "verification"
    else:
        output = project / "escape"
        output.symlink_to(foreign, target_is_directory=True)
    with pytest.raises(ValueError, match="path escapes independent project"):
        invocation.verify_image(
            reference,
            "fixture-image",
            "fixture-builder",
            output,
            project_root=project,
            docker=["must-not-execute"],
            stock_root=project / "stock.tar",
        )
    assert list(foreign.iterdir()) == []
    assert not (project / "image-save.tar").exists()
