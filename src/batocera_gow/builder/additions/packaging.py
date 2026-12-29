"""Single additive packaging and private staging lifetime."""

import json
import shutil
import tarfile
from pathlib import Path

from batocera_gow.builder.additions.archives import additive_tar
from batocera_gow.builder.additions.compiler import (
    compile_parent_pointer,
    compile_parent_receiver,
    reuse_parent_receiver,
)
from batocera_gow.builder.stock.layers import extract_archive
from batocera_gow.builder.stock.process import run


def _package_dependency(
    *, bridge: Path | None, work: Path, output: Path, base_share_layer: Path
) -> None:
    """Validate and package the declared closure without touching stock bodies."""
    if bridge is None:
        message = "bridge is required without dependency_layer"
        raise ValueError(message)
    with tarfile.open(bridge, "r:*") as archive:
        for member in archive:
            name = member.name.rstrip("/").removeprefix("./")
            if name not in ("nix", "nix/store") and not name.startswith("nix/store/"):
                message = f"closure path outside /nix/store: {name}"
                raise ValueError(message)
            if ".." in Path(name).parts or name.startswith("/"):
                message = f"unsafe closure path: {name}"
                raise ValueError(message)
            if any(part in ("", ".", "..") for part in name.split("/")):
                message = f"closure path outside /nix/store: {name}"
                raise ValueError(message)
    dependency = work / "dependency"
    dependency.mkdir()
    extract_archive(bridge, dependency)
    additive_tar(
        root=dependency, destination=output / "dependency.tar", parents=base_share_layer
    )


def package_additions(  # noqa: PLR0913
    *,
    runtime: Path,
    bridge: Path | None = None,
    base_share_layer: Path,
    output: Path,
    compiled_layer: Path | None = None,
    dependency_layer: Path | None = None,
    parent_support: Path | None = None,
) -> dict[str, object]:
    """Package only additions, reusing exact stable archives when supplied.

    Inputs are a coherent runtime stage, a declared Nix closure and the tiny
    retained SHARE layer. No complete stock archive is consumed or extracted.
    Output must be fresh. Returned counts describe staged runtime input inodes
    and regular-file bytes, not stock or expanded closure sizes.
    """
    if any(output.iterdir()):
        message = "packaging output must be fresh"
        raise ValueError(message)
    stable = ("windows-support", "native-parent-input", "parent-input")
    paths = [runtime, *runtime.rglob("*")]
    result: dict[str, object] = {
        "dependency_layer": "dependency.tar",
        "compiled_layer": "compiled.tar",
        "project_layer": "project.tar",
        "input_inodes": len(paths),
        "input_bytes": sum(
            path.lstat().st_size
            for path in paths
            if path.is_file() and not path.is_symlink()
        ),
    }
    work = output / "staging"
    work.mkdir()
    try:
        if dependency_layer is not None:
            result["dependency_layer"] = str(dependency_layer.resolve())
        else:
            _package_dependency(
                bridge=bridge,
                work=work,
                output=output,
                base_share_layer=base_share_layer,
            )
        owned = work / "owned"
        destination = owned / "opt/gow-full-x86"
        destination.mkdir(parents=True)
        run(
            [
                "rsync",
                "-aHAX",
                "--numeric-ids",
                "--chown=0:0",
                "--chmod=a+rX,go-w",
                str(runtime) + "/",
                str(destination) + "/",
            ]
        )
        if (destination / "stock-share.tar").exists():
            message = "runtime stage must not duplicate the stock SHARE seed"
            raise ValueError(message)
        if compiled_layer is None:
            compile_parent_pointer(destination)
            if parent_support is None:
                compile_parent_receiver(destination)
            else:
                reuse_parent_receiver(source=parent_support, destination=destination)
        run(["setfacl", "--recursive", "--remove-all", "--remove-default", destination])
        # Parent headers come only from the retained base, never the staging FS.
        compiled = work / "compiled"
        compiled_destination = compiled / "opt/gow-full-x86"
        compiled_destination.mkdir(parents=True)
        for name in stable:
            source = destination / name
            if source.exists() or source.is_symlink():
                source.rename(compiled_destination / name)
        if compiled_layer is None:
            additive_tar(
                root=compiled,
                destination=output / "compiled.tar",
                parents=base_share_layer,
            )
        else:
            result["compiled_layer"] = str(compiled_layer.resolve())
        additive_tar(
            root=owned, destination=output / "project.tar", parents=base_share_layer
        )
        (output / "package-manifest.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
    finally:
        shutil.rmtree(work)
    return result
