"""Failure-only stock installer operands from the original launcher's tree.

Never read pipes or environments, or search outside admitted children. Only a
unique setup leaf's bounded argv/executable may cross the private-file boundary.
This runs inside the existing ten-second screenshot child, before owned teardown.
"""

import contextlib
import time
from pathlib import Path

from .files import cache_metadata, retain_default_log
from .setup_leaf import finish_snapshot, retain_setup_leaf, snapshot_tree_changed
from .tree import actor_operands, children, launcher_pin, operand_error, validate_pin

# Native admission already pins /userdata to this real disposable-home directory.
_USERDATA = Path("/home/retro/userdata")
_CACHE_RELATIVE = Path("system/.cache/winetricks/vcrun2022")
# Stock43 copies the portable Canary PE here; upstream's default app name is xenia.
# A missing file does not prove that this fork uses the upstream default.
_XENIA_LOG_RELATIVE = Path("system/wine-bottles/xbox360/xenia-canary/xenia.log")


def snapshot(
    launcher: tuple[int, int],
    *,
    owner_pid: int,
    directory: Path,
    userdata: Path = _USERDATA,
) -> dict[str, object]:
    """Read bounded original-launcher descendants, preserving partial unknowns.

    Only direct children of each live admitted pin are considered. Each row is
    bracketed by parent/start/pidfd/executable/UID checks. Missing, inaccessible,
    changed and overflowing operands never become an inferred wait diagnosis.

    Only the fixed cache and Canary log paths under the admitted userdata root
    are checked. The caller supplies an absolute userdata path when using
    a separately owned root.
    """
    rows: list[dict[str, object]] = []
    errors: list[dict[str, object]] = []
    result: dict[str, object] = {
        "status": "partial",
        "tree_status": "unknown",
        "started": time.monotonic(),
        "actors": rows,
        "errors": errors,
        "cache": {},
        "raw_argv_retained": False,
        "pipe_bytes_read": False,
    }
    with contextlib.ExitStack() as handles:
        try:
            root = launcher_pin(identity=launcher, owner_pid=owner_pid, handles=handles)
            pins = [root]
            for pin in pins:
                try:
                    row = actor_operands(pin)
                    rows.append(row)
                    if row["status"] != "complete":
                        errors.append(
                            {"pid": pin.pid, "operand": "stdio", "status": "unknown"}
                        )
                    children(pin=pin, pins=pins, handles=handles)
                except (OSError, ValueError, RuntimeError, OverflowError) as error:
                    errors.append({"pid": pin.pid, "error": operand_error(error)})
            for pin in pins[1:]:
                try:
                    validate_pin(pin)
                except (OSError, ValueError, RuntimeError, OverflowError) as error:
                    errors.append({"pid": pin.pid, "error": operand_error(error)})
            validate_pin(root)
            result["tree_status"] = "complete" if not errors else "partial"
            cache_path = userdata / _CACHE_RELATIVE
            cache = {
                name: cache_metadata(cache_path / name)
                for name in ("vc_redist.x86.exe", "vc_redist.x64.exe")
            }
            result["cache"] = {"fixed_default_only": True, "files": cache}
            if any(value["status"] != "observed" for value in cache.values()):
                errors.append({"operand": "cache", "status": "unknown"})
            validate_pin(root)
            log = retain_default_log(
                directory=directory, path=userdata / _XENIA_LOG_RELATIVE
            )
            leaf: dict[str, object] = (
                retain_setup_leaf(
                    pins=pins,
                    rows=rows,
                    cache=cache,
                    directory=directory,
                    handles=handles,
                )
                if result["tree_status"] == "complete"
                else {
                    "status": "unknown",
                    "raw_argv_retained": False,
                    "raw_executable_retained": False,
                    "private_bytes_in_summary": False,
                }
            )
            finish_snapshot(result, leaf, log, errors, root)
        except (OSError, ValueError, RuntimeError, OverflowError) as error:
            if snapshot_tree_changed(error):
                result["tree_status"] = "partial"
            errors.append({"error": operand_error(error)})
    result["finished"] = time.monotonic()
    return result
