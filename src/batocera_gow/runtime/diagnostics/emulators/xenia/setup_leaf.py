"""Private operand brackets for a unique admitted winetricks setup leaf."""

import base64
import contextlib
import os
import stat
from pathlib import Path

from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.resources import publish_json

from .tree import (
    MAX_OPERAND_BYTES,
    children,
    operand_error,
    process_uids,
    read_operand,
    stdio,
    validate_pin,
)


class _ChangedTreeError(RuntimeError):
    """A private leaf bracket no longer shares the originally observed tree."""


def _setup_chains(
    pins: list[OwnedProcess], rows: list[dict[str, object]]
) -> list[list[OwnedProcess]]:
    """Select observed leaves below winetricks, never by a global process search."""
    by_pid = {pin.pid: pin for pin in pins}
    by_row = {pin.pid: row for pin, row in zip(pins, rows, strict=True)}
    parents = {pin.parent for pin in pins}
    chains: list[list[OwnedProcess]] = []
    for pin in pins:
        if pin.pid in parents:
            continue
        chain = [pin]
        while chain[-1].parent in by_pid:
            chain.append(by_pid[chain[-1].parent])
        if any(
            isinstance(tokens := by_row[parent.pid].get("tokens"), list)
            and "winetricks" in tokens
            for parent in chain[1:]
        ):
            chains.append(list(reversed(chain)))
    return chains


def _identity(pin: OwnedProcess) -> dict[str, object]:
    """Bracket a pinned actor's numeric identity without exporting operand paths."""
    validate_pin(pin)
    root = Path(f"/proc/{pin.pid}")
    executable = (root / "exe").stat()
    namespaces = {
        name: {"device": value.st_dev, "inode": value.st_ino}
        for name in ("pid", "mnt")
        for value in [(root / "ns" / name).stat()]
    }
    validate_pin(pin)
    return {
        "pid": pin.pid,
        "start": pin.start,
        "parent": pin.parent,
        "uids": [int(value) for value in process_uids(root)],
        "pidfd_live": True,
        "executable": {"device": executable.st_dev, "inode": executable.st_ino},
        "namespaces": namespaces,
    }


def _leaf_identity(pin: OwnedProcess) -> dict[str, object]:
    """Keep tree identity failures distinct from unavailable private operands."""
    try:
        return _identity(pin)
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        raise _ChangedTreeError from error


def _same_tree(pins: list[OwnedProcess], handles: contextlib.ExitStack) -> None:
    """Refuse newly observed descendants as well as stale original pins."""
    observed = list(pins)
    try:
        for pin in pins:
            children(pin=pin, pins=observed, handles=handles)
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        raise _ChangedTreeError from error
    if len(observed) != len(pins):
        msg = "Bootstrap descendants changed during leaf observation"
        raise _ChangedTreeError(msg)


def _private_leaf_bytes(root: Path) -> tuple[bytes, bytes]:
    """Treat a vanished proc operand as tree change, never retained stale argv."""
    try:
        return os.fsencode((root / "exe").readlink()), read_operand(root / "cmdline")
    except (FileNotFoundError, ProcessLookupError) as error:
        raise _ChangedTreeError from error


def _leaf_operands(
    *,
    chain: list[OwnedProcess],
    pins: list[OwnedProcess],
    rows: list[dict[str, object]],
    cache: dict[str, dict[str, object]],
    handles: contextlib.ExitStack,
) -> tuple[dict[str, object], bytes, bytes]:
    """Read one admitted leaf between unchanged tree and identity observations."""
    leaf = chain[-1]
    _same_tree(pins, handles)
    before = [_leaf_identity(pin) for pin in chain]
    original = {pin.pid: row for pin, row in zip(pins, rows, strict=True)}
    if any(
        identity["executable"] != original[pin.pid]["executable"]
        for pin, identity in zip(chain, before, strict=True)
    ):
        msg = "Bootstrap executable changed since tree admission"
        raise _ChangedTreeError(msg)
    root = Path(f"/proc/{leaf.pid}")
    executable, argv = _private_leaf_bytes(root)
    if not argv or not argv.endswith(b"\0"):
        msg = "Bootstrap leaf command is incomplete"
        raise ValueError(msg)
    if len(executable) + len(argv) > MAX_OPERAND_BYTES:
        msg = "Bootstrap private leaf operands overflow"
        raise OverflowError(msg)
    stdio_rows = stdio(root)
    if any(row["status"] != "observed" for row in stdio_rows):
        _leaf_identity(leaf)
        msg = "Bootstrap leaf descriptors are inaccessible"
        raise RuntimeError(msg)
    after = [_leaf_identity(pin) for pin in chain]
    after_executable, after_argv = _private_leaf_bytes(root)
    if (
        before != after
        or executable != after_executable
        or argv != after_argv
        or stdio_rows != stdio(root)
    ):
        msg = "Bootstrap leaf operands changed"
        raise _ChangedTreeError(msg)
    _same_tree(pins, handles)
    try:
        for pin in pins:
            validate_pin(pin)
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        raise _ChangedTreeError from error
    stdin = stdio_rows[0]
    matches = [
        name
        for name, value in cache.items()
        if stdin.get("kind") == "regular"
        and value.get("status") == "observed"
        and isinstance(mode := value.get("mode"), int)
        and stat.S_ISREG(mode)
        and (stdin["device"], stdin["inode"]) == (value["device"], value["inode"])
    ]
    return (
        {
            "status": "observed",
            "pid": leaf.pid,
            "before": before,
            "after": after,
            "argv_bytes": len(argv),
            "executable_bytes": len(executable),
            "stdio": stdio_rows,
            "stdin_cache_matches": matches,
        },
        argv,
        executable,
    )


def retain_setup_leaf(
    *,
    pins: list[OwnedProcess],
    rows: list[dict[str, object]],
    cache: dict[str, dict[str, object]],
    directory: Path,
    handles: contextlib.ExitStack,
) -> dict[str, object]:
    """Publish only a unique, unchanged setup leaf's bounded raw operands."""
    result: dict[str, object] = {
        "status": "unknown",
        "raw_argv_retained": False,
        "raw_executable_retained": False,
        "private_bytes_in_summary": False,
    }
    chains = _setup_chains(pins, rows)
    result["candidate_count"] = len(chains)
    if len(chains) != 1:
        return result
    try:
        metadata, argv, executable = _leaf_operands(
            chain=chains[0], pins=pins, rows=rows, cache=cache, handles=handles
        )
        name = "xenia-failure-setup-leaf-private.json"
        publish_json(
            directory / name,
            {
                "schema": 1,
                "metadata": metadata,
                "argv_nul_base64": base64.b64encode(argv).decode("ascii"),
                "executable_base64": base64.b64encode(executable).decode("ascii"),
            },
        )
        result.update(metadata)
        result.update(
            raw_argv_retained=True, raw_executable_retained=True, private_artifact=name
        )
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        if isinstance(error, _ChangedTreeError):
            result["tree_changed"] = True
        else:
            try:
                _same_tree(pins, handles)
                for pin in pins:
                    _leaf_identity(pin)
            except (OSError, ValueError, RuntimeError, OverflowError):
                result["tree_changed"] = True
        result["error"] = operand_error(error)
    return result


def finish_snapshot(
    result: dict[str, object],
    leaf: dict[str, object],
    log: dict[str, object],
    errors: list[dict[str, object]],
    root: OwnedProcess,
) -> None:
    """Keep known tree observations independent of an inapplicable private leaf."""
    result["setup_leaf"] = leaf
    result["raw_argv_retained"] = leaf["raw_argv_retained"]
    if leaf["status"] != "observed":
        errors.append({"operand": "setup-leaf", "status": "unknown"})
    if leaf.get("tree_changed") is True:
        result["tree_status"] = "partial"
    result["xenia_log"] = log
    try:
        validate_pin(root)
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        raise _ChangedTreeError from error
    if log["status"] != "observed":
        errors.append({"operand": "xenia-log", "status": log["status"]})
    result["status"] = "complete" if not errors else "partial"


def snapshot_tree_changed(error: BaseException) -> bool:
    """Distinguish changed tree brackets from unavailable private operands."""
    return isinstance(error, _ChangedTreeError)
