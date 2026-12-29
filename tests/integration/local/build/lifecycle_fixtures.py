"""Tiny stock inputs at expensive build boundaries, with real image verification."""

import io
import os
import shutil
import tarfile
from pathlib import Path

from batocera_gow.builder.inventory.records import read_object
from batocera_gow.builder.inventory.snapshot import Inventory
from batocera_gow.builder.inventory.verification import verify_base_archive
from batocera_gow.builder.stock.layers import stock_base_layers
from batocera_gow.builder.stock.process import require_space
from batocera_gow.host.build import dependencies
from batocera_gow.host.build.contracts import BuildSource
from batocera_gow.host.build.image import ImagePackager
from batocera_gow.host.build.operation import Build
from batocera_gow.host.output.records import atomic_record


def normalized(member: tarfile.TarInfo) -> tarfile.TarInfo:
    """Keep repeated fixture builds byte-identical despite staging timestamps."""
    member.mtime = 0
    member.uid = member.gid = 0
    return member


class TinyBuild(Build):
    """Replace downloads/Nix/disk extraction with small owned verified inputs."""

    failure: str = ""

    def bridge(self) -> int:
        """Supply an empty real closure with stable selected producer metadata."""
        with tarfile.open(self.output / "bridge.tar", "w"):
            pass
        (self.output / "bridge.env").write_text("export FIXTURE=1\n", encoding="utf-8")
        self.save(
            "bridge-manifest.json",
            {
                "outputs": {},
                "requisites": [],
                "closure_bytes": 0,
                "closure_inodes": 0,
            },
        )
        return 0

    def builder(self) -> tuple[str, str]:
        """Use the explicitly selected process fixture, not a real compiler."""
        self.save("builder-manifest.json", {"base": "fixture-base"})
        return "fixture-builder", "fixture-base"

    def storage_admission(self, phases: object, *, name: str) -> None:
        """Keep this device-free fixture bounded without probing a real daemon."""
        if self.failure == "capacity":
            require_space(self.output, 2**100)
        self.save(name, {"fixture": True, "phases": phases})

    def verified_stock_base(self, release: dict[str, object]) -> dict[str, object]:
        """Prove tiny stock once, then reuse its real intrinsic identity."""
        if self.failure == "assembly":
            message = "fixture base admission failed"
            raise RuntimeError(message)
        directory = self.paths.assert_local(
            "output/gow-full-x86/stock-bases/" + self.selection.profile
        )
        selected = directory / "base-selection.json"
        if selected.exists():
            return read_object(selected)
        directory.mkdir(parents=True)
        root = directory / "root"
        root.mkdir()
        (root / "opt").mkdir()
        (root / "stock-program").write_bytes(
            (self.root / "cache/release.img.gz").read_bytes()
        )
        for path in (root / "opt", root / "stock-program", root):
            os.utime(path, ns=(0, 0))
        stock = directory / "stock-manifest.json"
        atomic_record(stock, Inventory(root).capture())
        stock_tar = directory / "stock-root.tar"
        with tarfile.open(stock_tar, "w", format=tarfile.PAX_FORMAT) as archive:
            archive.add(root, arcname=".")
        seed_root = directory / "seed"
        seed_root.mkdir()
        os.utime(seed_root, ns=(0, 0))
        share = directory / "share-manifest.json"
        atomic_record(share, Inventory(seed_root).capture())
        seed = directory / "stock-share.tar"
        with tarfile.open(seed, "w", format=tarfile.PAX_FORMAT) as archive:
            archive.add(seed_root, arcname=".")
        layer_root = directory / "layers"
        layer_root.mkdir()
        layers = stock_base_layers(stock_root=stock_tar, seed=seed, output=layer_root)
        loaded = ImagePackager(
            docker=self.docker, root=self.root, env=self.env
        ).load_layers(
            layers=layers,
            tag="fixture-base:" + self.selection.profile,
            labels={},
            stock_base=True,
        )
        saved = directory / "saved.tar"
        saved.write_bytes(
            (self.root / "docker-store" / (loaded.image_id[7:] + ".tar")).read_bytes()
        )
        proof = directory / "verification"
        proof.mkdir()
        verify_base_archive(
            archive=saved,
            stock_root=stock_tar,
            stock_share=seed,
            reference=stock,
            share_reference=share,
            output=proof,
            expected_image=loaded.image_id,
            expected_layers=loaded.layers,
        )
        saved.unlink()
        shutil.rmtree(root)
        shutil.rmtree(seed_root)
        record = {
            "image_id": loaded.image_id,
            "layers": list(loaded.layers),
            "stock": stock.relative_to(self.root).as_posix(),
            "verification": (proof / "inventory-verification.json")
            .relative_to(self.root)
            .as_posix(),
            "input_sha256": release["compressed_sha256"],
            "physical_layer_limit_bytes": 9_000_000_000,
            "physical_layers": [
                {
                    "path": layer.relative_to(self.root).as_posix(),
                    "bytes": layer.stat().st_size,
                }
                for layer in layers
            ],
        }
        atomic_record(selected, record)
        return record

    def package(
        self, base_share_layer: Path, runtime: Path, builder: str, source: BuildSource
    ) -> Path:
        """Emit tiny real additions; all protection is the production admission."""
        del builder
        directory = self.output / ("packaging-" + source.tag)
        directory.mkdir()
        previous = dependencies.dependency_selection(self)
        layers: dict[str, str] = {"project_layer": "project.tar"}
        for field, filename in (
            ("dependency_layer", "dependency.tar"),
            ("compiled_layer", "compiled.tar"),
        ):
            selected = previous.get(field)
            if isinstance(selected, str):
                layers[field] = str(self.root / selected)
            else:
                with tarfile.open(directory / filename, "w"):
                    pass
                layers[field] = filename
        with tarfile.open(
            directory / "project.tar", "w", format=tarfile.PAX_FORMAT
        ) as archive:
            for child in sorted(runtime.iterdir()):
                archive.add(
                    child, arcname="opt/gow-full-x86/" + child.name, filter=normalized
                )
            if self.failure in ("stock-content", "stock-share"):
                target = (
                    "stock-program"
                    if self.failure == "stock-content"
                    else "opt/gow-full-x86/stock-share.tar"
                )
                entry = tarfile.TarInfo(target)
                entry.size = 6
                archive.addfile(entry, io.BytesIO(b"attack"))
            if self.failure == "different-image":
                archive.addfile(tarfile.TarInfo("opt/gow-full-x86/rebuild"))
            with tarfile.open(base_share_layer) as parents:
                for member in parents:
                    if member.isdir():
                        archive.addfile(member)
        atomic_record(directory / "package-manifest.json", layers)
        if self.failure == "packaging":
            message = "fixture packaging failed"
            raise RuntimeError(message)
        return directory
