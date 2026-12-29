"""Model Docker's external store for tiny normal-build lifecycle tests."""

import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
from pathlib import Path

from batocera_gow.builder.inventory.cli import verify_base_command
from batocera_gow.builder.inventory.records import read_snapshot
from batocera_gow.builder.inventory.saved import saved_image_layer
from batocera_gow.builder.inventory.snapshot import Inventory, compare_file
from batocera_gow.builder.stock.layers import extract_archive
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)


class DockerFixture:
    """Keep the fake daemon's storage separate from normal generated output."""

    def __init__(self) -> None:
        """Open an owned tiny-image store selected explicitly by the test."""
        self.store: Path = Path(os.environ["BUILD_FIXTURE_STORE"])
        self.store.mkdir(exist_ok=True)
        self.path: Path = self.store / "state.json"
        self.state: dict[str, Json] = (
            record(decode(self.path.read_text(encoding="utf-8")))
            if self.path.exists()
            else {"tags": {}, "images": {}}
        )
        self.tags: dict[str, Json] = record(self.state["tags"])
        self.images: dict[str, Json] = record(self.state["images"])

    def save(self) -> None:
        """Persist fake daemon metadata after a mutating Docker command."""
        self.state.update(tags=self.tags, images=self.images)
        self.path.write_text(json.dumps(self.state), encoding="utf-8")

    def load(self) -> int:
        """Store exact streamed Docker-save bytes and their actual config ID."""
        data = sys.stdin.buffer.read()
        if os.environ.get("BUILD_FIXTURE_FAILURE") == "image-load":
            return 6
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            manifest_file = archive.extractfile("manifest.json")
            assert manifest_file is not None
            manifest = record(sequence(decode(manifest_file.read().decode("utf-8")))[0])
            config_file = archive.extractfile(text(manifest["Config"]))
            assert config_file is not None
            config = config_file.read()
        image = "sha256:" + hashlib.sha256(config).hexdigest()
        (self.store / (image.removeprefix("sha256:") + ".tar")).write_bytes(data)
        self.images[image] = decode(config.decode("utf-8"))
        self.state["latest_loaded"] = image
        for tag in sequence(manifest["RepoTags"]):
            self.tags[text(tag)] = image
        self.save()
        return 0

    def image(self, args: list[str]) -> int:
        """Inspect or save an existing image without inventing verification results."""
        if (
            os.environ.get("BUILD_FIXTURE_FAILURE") == "verification"
            and args[-1] == self.state.get("latest_loaded")
            and "--format" not in args
        ):
            return 11
        failure = os.environ.get("BUILD_FIXTURE_FAILURE")
        if args[1] == "ls":
            if failure == "tag-list":
                return 9
            reference = args[-1].removeprefix("reference=")
            if reference in self.tags:
                sys.stdout.write(text(self.tags[reference]) + "\n")
            return 0
        if failure == "tag-inspect" and "--format" in args:
            return 10
        image = text(self.tags.get(args[-1], args[-1]))
        if args[1] == "save":
            saved = self.store / (image.removeprefix("sha256:") + ".tar")
            sys.stdout.buffer.write(saved.read_bytes())
        elif image not in self.images:
            return 1
        elif "--format" in args:
            if args[args.index("--format") + 1] == "{{json .Config.Labels}}":
                config = record(record(self.images[image])["config"])
                sys.stdout.write(json.dumps(config["Labels"]) + "\n")
            else:
                sys.stdout.write(image + "\n")
        else:
            self._inspect_image(image=image, failure=failure)
        return 0

    def _inspect_image(self, *, image: str, failure: str | None) -> None:
        """Report actual stored configuration with the selected refusal fault."""
        image_config = record(self.images[image])
        config = record(image_config["config"])
        rootfs = record(image_config["rootfs"])
        if failure == "loaded-order":
            rootfs["diff_ids"] = list(reversed(sequence(rootfs["diff_ids"])))
        if failure == "loaded-startup":
            config["Entrypoint"] = ["/bin/sh"]
        sys.stdout.write(
            json.dumps(
                [
                    {
                        "Id": image,
                        "Config": config,
                        "RootFS": {"Layers": rootfs["diff_ids"]},
                    }
                ]
            )
            + "\n"
        )

    def tag(self, args: list[str]) -> int:
        """Fail promotion on request, otherwise retain the exact config identity."""
        if os.environ.get("BUILD_FIXTURE_FAILURE") == "promotion":
            return 7
        self.tags[args[2]] = args[1]
        self.save()
        return 0


def verify(mounts: dict[str, str]) -> int:
    """Compare the actual saved layer using real extraction and stock inventory."""
    if os.environ.get("BUILD_FIXTURE_FAILURE") == "verification":
        return 8
    output = Path(mounts["/work"])
    layer = saved_image_layer(output / "image-save.tar", output)
    unpacked = output / "unpacked"
    unpacked.mkdir()
    extract_archive(layer, unpacked)
    result = Inventory.compare_archive(
        archive=Path(mounts["/inputs/stock-root.tar"]),
        reference=read_snapshot(Path(mounts["/inputs/reference.json"])),
        root=unpacked,
    )
    if "/inputs/stock-share.tar" in mounts:
        compare_file(
            Path(mounts["/inputs/stock-share.tar"]),
            unpacked / "opt/gow-full-x86/stock-share.tar",
        )
        result["share_verified"] = True
    (output / "inventory-verification.json").write_text(
        json.dumps(result), encoding="utf-8"
    )
    shutil.rmtree(unpacked)
    layer.unlink()
    (output / "image-save.tar").unlink()
    return 0


def mounted_argument(value: str, mounts: dict[str, str]) -> str:
    """Translate only paths actually supplied by this fixture's bind mounts."""
    for destination, source in mounts.items():
        if value.startswith(destination + "/"):
            return str(Path(source) / value.removeprefix(destination + "/"))
    return value


def container(args: list[str]) -> int:
    """Translate explicit Docker binds into host-safe fixture inputs."""
    mounts: dict[str, str] = {}
    for index, value in enumerate(args):
        if value == "--mount":
            fields = dict(
                field.split("=", 1)
                for field in args[index + 1].split(",")
                if "=" in field
            )
            mounts[fields["dst"]] = fields["src"]
    if "verify-base" in args:
        arguments = args[args.index("verify-base") + 1 :]
        translated = [mounted_argument(value, mounts) for value in arguments]
        verify_base_command(translated)
        return 0
    if "unpack-verify" in args:
        return verify(mounts)
    if "cleanup" in args:
        for path in Path(mounts["/work"]).iterdir():
            if path.name in ("stock-root.tar", "stock-share.tar"):
                path.unlink()
        return 0
    message = "Unexpected fixture container operation"
    raise ValueError(message)


def main() -> int:
    """Execute only the Docker operations required by normal tiny builds."""
    args = sys.argv[1:]
    fixture = DockerFixture()
    if args == ["container", "ls", "--all", "--quiet", "--no-trunc"]:
        return 0
    if args == ["info", "--format", "{{json .}}"]:
        sys.stdout.write(
            json.dumps(
                {
                    "Driver": "overlay2",
                    "DockerRootDir": str(fixture.store),
                }
            )
            + "\n"
        )
        return 0
    if args == ["load"]:
        result = fixture.load()
    elif args[0] == "image":
        result = fixture.image(args)
    elif args[0] == "tag":
        result = fixture.tag(args)
    elif args[0] == "run":
        result = container(args)
    else:
        message = "Unexpected fixture Docker operation"
        raise ValueError(message)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
