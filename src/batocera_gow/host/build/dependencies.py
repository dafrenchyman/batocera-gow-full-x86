"""Selected Nix producer realization and dependency archive reuse."""

import json
import os
import shlex
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.builder.inventory.records import read_object
from batocera_gow.host.build.contracts import (
    BuildContext,
    BuildError,
    build_record,
    build_text,
)


def bridge(build: BuildContext) -> int:
    """Build and inventory the selected pinned x86_64 Nix runtime closure."""
    expression = (
        "{ bridgePath, displayBackend }: "
        "let b = import (builtins.toPath bridgePath) "
        "{ inherit displayBackend; }; "
        "in builtins.mapAttrs (_: p: p.outPath) b"
    )
    raw: object = json.loads(
        build.run(
            [
                "nix-instantiate",
                "--eval",
                "--strict",
                "--json",
                "--expr",
                expression,
                "--argstr",
                "bridgePath",
                build.assets / "bridge.nix",
                "--argstr",
                "displayBackend",
                build.selection.display_backend,
            ],
            capture=True,
        )
    )
    outputs = {name: build_text(value) for name, value in build_record(raw).items()}
    for attribute in outputs:
        build.run(
            [
                "nix-build",
                build.assets / "bridge.nix",
                "-A",
                attribute,
                "--no-out-link",
                "--argstr",
                "displayBackend",
                build.selection.display_backend,
            ]
        )
    requisites = sorted(
        set(
            build.run(
                ["nix-store", "--query", "--requisites", *outputs.values()],
                capture=True,
            ).splitlines()
        )
    )
    sizes: object = json.loads(
        build.run(
            [
                "nix",
                "--extra-experimental-features",
                "nix-command",
                "path-info",
                "--json",
                *requisites,
            ],
            capture=True,
        )
    )
    values = list(build_record(sizes).values()) if isinstance(sizes, dict) else sizes
    if not isinstance(values, list):
        message = "Nix closure size inventory is invalid"
        raise BuildError(message)
    closure_bytes = 0
    for value in values:
        size = build_record(value).get("narSize")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            message = "Nix closure size is invalid"
            raise ValueError(message)
        closure_bytes += size
    # Nix output/requisite paths are actual producer identities. A project
    # edit cannot invalidate this closure, and no project fingerprint exists.
    previous = dependency_selection(build)
    reusable = (
        previous.get("outputs") == outputs and previous.get("requisites") == requisites
    )
    dependency = previous.get("dependency_layer")
    closure_inodes = previous.get("closure_inodes") if reusable else None
    if type(closure_inodes) is not int or closure_inodes < 0:
        closure_inodes = count_closure_inodes(requisites)
    allocation = (closure_bytes + closure_inodes * 8192) * 6 + 1024**3
    build.storage_admission(
        {
            "dependency-export": {
                "state": {
                    "bytes": 1024**3 if reusable else allocation,
                    "inodes": closure_inodes * 4 + 10000,
                },
            }
        },
        name="dependency-storage-admission.json",
    )
    if reusable and isinstance(dependency, str):
        layer = build.paths.assert_local(dependency)
        if layer.is_symlink() or not layer.is_file():
            message = "Selected dependency archive is unavailable"
            raise BuildError(message)
        build.save("dependency-reuse.json", {"dependency_layer": dependency})
    else:
        archive = build.output / "bridge.tar"
        build.run(
            [
                "tar",
                "--numeric-owner",
                "--acls",
                "--xattrs",
                "-cpf",
                archive,
                "-C",
                "/",
                *[path.lstrip("/") for path in requisites],
            ]
        )
    bridge_env = {
        "GOW_SETPRIV": build_text(outputs.get("util-linux")) + "/bin/setpriv",
    }
    if build.selection.display_backend == "xwayland-openbox":
        bridge_env.update(
            GOW_XWAYLAND=build_text(outputs.get("xwayland")) + "/bin/Xwayland",
            GOW_XAUTH=build_text(outputs.get("xauth")) + "/bin/xauth",
            GOW_MESA_DRIVERS=build_text(outputs.get("mesa")) + "/lib/dri",
        )
    build.save("image-selection.json", build.selection.record())
    (build.output / "bridge.env").write_text(
        "".join(
            f"export {key}={shlex.quote(value)}\n" for key, value in bridge_env.items()
        ),
        encoding="utf-8",
    )
    build.save(
        "bridge-manifest.json",
        {
            "outputs": outputs,
            "closure_bytes": closure_bytes,
            "requisites": requisites,
            "closure_inodes": closure_inodes,
            "selection": build.selection.record(),
        },
    )
    return closure_bytes


def count_closure_inodes(requisites: Sequence[str]) -> int:
    """Count selected dependency nodes only when prior facts cannot apply."""

    def failed_walk(error: OSError) -> None:
        raise error

    inodes = 0
    for requisite in requisites:
        path = Path(requisite)
        path.lstat()
        inodes += 1
        if path.is_dir() and not path.is_symlink():
            for _directory, directories, files in os.walk(path, onerror=failed_walk):
                inodes += len(directories) + len(files)
    return inodes


def dependency_selection(build: BuildContext) -> dict[str, object]:
    """Read the selected producer outputs, never search for a newest cache."""
    path = build.paths.assert_local(
        "output/gow-full-x86/dependencies/" + build.selection.profile + ".json"
    )
    if not path.exists():
        return {}
    record = read_object(path)
    if record.get("selection") != build.selection.record() or record.get("schema") != 1:
        message = "Dependency selection is incompatible"
        raise BuildError(message)
    return record
