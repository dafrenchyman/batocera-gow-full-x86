"""Run real retention refusals over tiny owned filesystem/proc fixture inputs."""

import errno
import json
import os
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

import batocera_gow.common.files as native_files
import batocera_gow.common.records as native_records
import batocera_gow.host.remote_payload.native.request as target_request
import batocera_gow.host.remote_payload.native.state as native_state
from batocera_gow.host.output.local_references import scan_local
from batocera_gow.host.output.reference_matches import ReferenceMatches
from batocera_gow.host.remote_payload.native import target
from batocera_gow.host.remote_payload.native.retention import (
    observer as retention_observer,
)
from tests.integration.local.output.output_reference_fixture import (
    owned_nested_proc_reference,
)


def fixture_mounts(mode: str) -> object:
    """Return complete opening or closing mounts for one inventory control."""
    left = {
        "Type": "volume",
        "Name": "secret fixture volume",
        "Source": "/secret fixture data",
        "Destination": "/data",
        "Driver": "local",
        "Mode": "ro",
        "RW": False,
        "Propagation": "",
    }
    right = {**left, "Name": "other", "Destination": "/other"}
    mounts: list[object]
    match mode:
        case "inventory-mounts-reordered":
            mounts = [right, left, left]
        case "inventory-mount-field":
            mounts = [right, left, {**left, "Mode": "rw"}]
        case "inventory-mount-duplicate":
            mounts = [right, right, left]
        case "inventory-mount-added":
            mounts = [right, left, left, left]
        case "inventory-mount-removed":
            mounts = [right, left]
        case "inventory-mount-malformed":
            mounts = [right, left, "not a mount object"]
        case "inventory-mounts-malformed":
            return left
        case _:
            mounts = [left, left, right]
    return mounts


class FixtureOperations(target.Operations):
    """Supply controlled opening and closing Docker inventories."""

    def inspect_all(self) -> list[dict[str, object]]:
        """Change inventory only after the real fixture scan completes."""
        mode = sys.argv[2]
        if not mode.startswith("inventory-"):
            return []
        closing = (Path(sys.argv[1]) / "scan-complete").exists()
        changed = closing and mode == "inventory-changed"
        configured_mounts = [{"Type": "volume", "Target": "/data"}, {"Type": "tmpfs"}]
        if closing and mode == "inventory-host-mounts-reordered":
            configured_mounts.reverse()
        first: dict[str, object] = {
            "Id": "a" * 64,
            "LogPath": "/secret closing/log" if changed else "/secret opening/log",
            "Name": "/fixture-shared",
            "State": {
                "Health": {
                    "Log": [
                        {
                            "Output": "secret closing output"
                            if changed
                            else "secret opening output"
                        }
                    ]
                }
            },
            "Config": {
                "Env": [
                    "TOKEN=secret closing token"
                    if changed
                    else "TOKEN=secret opening token"
                ]
            },
            "HostConfig": {"Binds": None, "Mounts": configured_mounts},
        }
        if not (closing and mode == "inventory-mounts-missing"):
            first["Mounts"] = fixture_mounts(mode if closing else "inventory-stable")
        inventory: list[dict[str, object]] = [
            first,
            {
                "Id": ("c" if changed else "b") * 64,
                "Name": "/fixture-foreign",
                "Config": {},
                "HostConfig": {"Binds": None},
                "Mounts": [],
            },
        ]
        if closing and mode == "inventory-rows-reordered":
            inventory.reverse()
        return inventory

    def image_preflight(self) -> dict[str, object]:
        """Observe the actual fixture root without contacting a Docker daemon."""
        root = Path(native_records.text(self.request["host_root"]))
        return {
            "root_pin": native_files.identity(root.stat()),
            "retention_target_identity": native_state.retention_target_identity(),
        }


def scan_empty_view(matches: ReferenceMatches, root: Path) -> None:
    """Limit the empty view and pathname tripwire to one owned Linux process."""
    proc = root / "proc"
    # The helper must own the holder to read its actual proc links under Yama.
    with owned_nested_proc_reference(
        proc=proc, data=root / "nested-input", kind="proc-cwd"
    ) as (child, process, reference, _descriptor):
        assert (process / "cwd").readlink() == reference
        proc_dir = process.stat()
        fields = (process / "stat").read_text(encoding="ascii").rpartition(")")[2]
        (root / "actor.json").write_text(
            json.dumps(
                {
                    "process": str(process),
                    "path": str(process / "mountinfo"),
                    "original_identity": [
                        proc_dir.st_dev,
                        proc_dir.st_ino,
                        int(fields.split()[19]),
                    ],
                }
            ),
            encoding="utf-8",
        )
        read_bytes, original_stat = Path.read_bytes, Path.stat
        synthetic = process / "root" / reference.relative_to("/")

        def read_view(path: Path) -> bytes:
            return b"" if path == process / "mountinfo" else read_bytes(path)

        def guard_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
            if path == synthetic:
                message = "Empty view triggered a synthetic proc ancestry lookup"
                raise AssertionError(message)
            return original_stat(path, follow_symlinks=follow_symlinks)

        try:
            with (
                patch.object(Path, "read_bytes", read_view),
                patch.object(Path, "stat", guard_stat),
            ):
                scan_local(matches, proc, root / "sys")
        finally:
            assert child.poll() is None


def scan_fixture(matches: ReferenceMatches, _proc: Path, _system: Path) -> None:
    """Use the maintained scanner against explicit, bounded proc/sys fixtures."""
    root = Path(sys.argv[1])
    if sys.argv[2] == "empty-view":
        scan_empty_view(matches, root)
        return
    scan_local(matches, root / "proc", root / "sys")
    (root / "scan-complete").touch()


def main() -> int:
    """Keep native dispatch, refusal formatting, timers and actual pipes intact."""
    root = Path(sys.argv[1])
    original_stat = Path.stat

    def disappearing_stat(
        path: Path, *, follow_symlinks: bool = True
    ) -> os.stat_result:
        if (
            sys.argv[2] == "disappear"
            and path.name == "cwd"
            and path.parent.parent == root / "proc"
        ):
            shutil.rmtree(path.parent)
            raise ProcessLookupError(
                errno.ESRCH, "private disappearing actor " + "x" * 2048, str(path)
            )
        return original_stat(path, follow_symlinks=follow_symlinks)

    with (
        patch.object(target_request, "Operations", FixtureOperations),
        patch.object(retention_observer, "scan_local", scan_fixture),
        patch.object(Path, "stat", disappearing_stat),
    ):
        return target_request.main()


if __name__ == "__main__":
    raise SystemExit(main())
