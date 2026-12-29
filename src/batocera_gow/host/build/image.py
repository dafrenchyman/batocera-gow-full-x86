"""Load metadata-preserving filesystem layers with intrinsic OCI identities."""

import hashlib
import io
import json
import re
import subprocess
import tarfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.builder.inventory.saved import STOCK_LAYER_BYTES


@dataclass(frozen=True)
class LoadedImage:
    """Identify the loaded Docker configuration, independently of mutable files."""

    image_id: str
    layers: tuple[str, ...] = ()
    configuration: bytes = b""


class ImagePackager:
    """Stream exact archive bytes to an explicitly configured Docker command."""

    def __init__(self, docker: list[str], root: Path, env: dict[str, str]) -> None:
        """Borrow command configuration; own only the subprocess started by load."""
        self.docker: list[str]
        self.root: Path
        self.env: dict[str, str]
        self.docker, self.root, self.env = docker, root, env

    @staticmethod
    def encoded(value: object) -> bytes:
        """Encode deterministic Docker metadata without modifying layer content."""
        return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")

    @staticmethod
    def add(archive: tarfile.TarFile, name: str, data: bytes) -> None:
        """Write an owned metadata member; the caller retains archive ownership."""
        info = tarfile.TarInfo(name)
        info.mode, info.mtime, info.size = 0o644, 0, len(data)
        archive.addfile(info, io.BytesIO(data))

    @staticmethod
    def _layer_identities(
        layers: Sequence[Path], verified_prefix: Sequence[str]
    ) -> list[str]:
        """Validate physical layers and hash only bodies beyond the admitted base."""
        if not layers:
            message = "An image requires at least one filesystem layer"
            raise ValueError(message)
        if len(verified_prefix) > len(layers) or any(
            re.fullmatch(r"sha256:[0-9a-f]{64}", identity) is None
            for identity in verified_prefix
        ):
            message = "Invalid verified base layer prefix"
            raise ValueError(message)
        if any(
            layer.is_symlink()
            or not layer.is_file()
            or not 0 < layer.stat().st_size <= STOCK_LAYER_BYTES
            for layer in layers
        ):
            message = "Physical image layer is unavailable or exceeds its limit"
            raise ValueError(message)
        identities = list(verified_prefix)
        for layer in layers[len(verified_prefix) :]:
            digest = hashlib.sha256()
            with layer.open("rb") as stream:
                for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                    digest.update(block)
            identities.append("sha256:" + digest.hexdigest())
        return identities

    def load_layers(
        self,
        *,
        layers: Sequence[Path],
        tag: str,
        labels: dict[str, str],
        stock_base: bool = False,
        verified_prefix: Sequence[str] = (),
    ) -> LoadedImage:
        """Load ordered unchanged archives, without exporting a merged root.

        Stock bases have no project startup command. Hashes here are the
        required OCI config and rootfs identities, never archive receipts.
        ``verified_prefix`` comes only from unchanged admitted resident inputs.
        Their identities are reused; only new layer bodies are hashed.
        """
        identities = self._layer_identities(layers, verified_prefix)
        config = self.encoded(
            {
                "architecture": "amd64",
                "os": "linux",
                "config": {
                    "User": "0",
                    "WorkingDir": "/",
                    "Env": ([] if stock_base else ["GOW_FULL_X86_EXPERIMENT=1"])
                    + [
                        "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
                    ],
                    "Entrypoint": []
                    if stock_base
                    else [
                        "/usr/bin/python3",
                        "/opt/gow-full-x86/startup.py",
                        "--",
                        "/opt/gow-full-x86/entrypoint.sh",
                    ],
                    "Cmd": [] if stock_base else ["/opt/gow-full-x86/frontend.sh"],
                    "Labels": labels,
                },
                "rootfs": {
                    "type": "layers",
                    "diff_ids": identities,
                },
                "history": [
                    {
                        "created_by": (
                            "complete verified official Batocera stock base"
                            if stock_base
                            else "complete official Batocera userspace "
                            "plus isolated GoW startup adapter"
                        )
                    }
                    for _ in layers
                ],
            }
        )
        config_name = hashlib.sha256(config).hexdigest() + ".json"
        names = (
            ["layer/layer.tar"]
            if len(layers) == 1
            else [f"layer-{index}/layer.tar" for index in range(len(layers))]
        )
        manifest = self.encoded(
            [{"Config": config_name, "RepoTags": [tag], "Layers": names}]
        )
        # Docker receives only this invocation's argv and owned archive stream.
        process = subprocess.Popen(  # noqa: S603
            [*self.docker, "load"], cwd=self.root, env=self.env, stdin=subprocess.PIPE
        )
        try:
            if process.stdin is None:
                message = "Docker image load did not supply its input pipe"
                raise RuntimeError(message)
            with tarfile.open(
                fileobj=process.stdin, mode="w|", format=tarfile.PAX_FORMAT
            ) as archive:
                self.add(archive, config_name, config)
                self.add(archive, "manifest.json", manifest)
                for name, layer in zip(names, layers, strict=True):
                    info = tarfile.TarInfo(name)
                    info.mode, info.mtime, info.size = 0o644, 0, layer.stat().st_size
                    with layer.open("rb") as stream:
                        archive.addfile(info, stream)
            process.stdin.close()
            if process.wait():
                message = "Docker rejected the complete metadata-preserving layer"
                raise RuntimeError(message)
        finally:
            if process.stdin is not None and not process.stdin.closed:
                process.stdin.close()
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        return LoadedImage(
            image_id="sha256:" + config_name.removesuffix(".json"),
            layers=tuple(identities),
            configuration=config,
        )

    def verify_loaded(
        self, image: LoadedImage, labels: dict[str, str]
    ) -> dict[str, object]:
        """Admit the actual daemon configuration and ordered loaded composition.

        The config ID binds the exact metadata streamed by ``load_layers``.
        Reading daemon metadata does not export or rehash protected base bytes.
        """
        # Only configured Docker argv and the exact loaded image reach inspect.
        process = subprocess.run(  # noqa: S603
            [*self.docker, "image", "inspect", image.image_id],
            cwd=self.root,
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        )
        raw: object = json.loads(process.stdout)
        if not isinstance(raw, list) or len(raw) != 1 or not isinstance(raw[0], dict):
            message = "Loaded image inspection is incomplete"
            raise ValueError(message)
        actual = raw[0]
        rootfs = actual.get("RootFS")
        config = actual.get("Config")
        if (
            actual.get("Id") != image.image_id
            or not isinstance(rootfs, dict)
            or rootfs.get("Layers") != list(image.layers)
            or not isinstance(config, dict)
        ):
            message = "Loaded image configuration or ordered layers differ"
            raise ValueError(message)
        expected = {
            "User": "0",
            "WorkingDir": "/",
            "Entrypoint": [
                "/usr/bin/python3",
                "/opt/gow-full-x86/startup.py",
                "--",
                "/opt/gow-full-x86/entrypoint.sh",
            ],
            "Cmd": ["/opt/gow-full-x86/frontend.sh"],
            "Env": [
                "GOW_FULL_X86_EXPERIMENT=1",
                "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            ],
            "Labels": labels,
        }
        if any(config.get(key) != value for key, value in expected.items()):
            message = "Loaded image normal startup configuration differs"
            raise ValueError(message)
        return {
            "image": image.image_id,
            "layers": list(image.layers),
            "configuration_verified": True,
        }
