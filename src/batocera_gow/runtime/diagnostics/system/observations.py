"""Protected-state operands and bounded original failure records."""

import base64
import os
import stat
from collections.abc import Callable, Sequence
from pathlib import Path

from .contracts import (
    ERROR_NOTE_CHARACTERS,
    ERROR_TEXT_CHARACTERS,
    MAX_CAUSES,
    MAX_CHANGED_PATHS,
    MAX_ERROR_NOTES,
    MAX_FILE_BYTES,
    MAX_REFUSAL_PATHS,
    RECORD_TEXT_CHARACTERS,
)


def _bounded_changed_record(value: object) -> dict[str, object]:
    """Retain flat file/link metadata and explicit bounded original byte samples."""
    if not isinstance(value, dict):
        return {"kind": "unavailable"}
    result: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            continue
        if isinstance(item, str):
            clipped = len(item) > RECORD_TEXT_CHARACTERS
            if key == "bytes_base64":
                result["bytes_base64_truncated"] = clipped
            if clipped:
                half = RECORD_TEXT_CHARACTERS // 2
                result[key + "_sample"] = item[:half] + item[-half:]
                result[key + "_original_characters"] = len(item)
                result[key + "_omitted_characters"] = len(item) - RECORD_TEXT_CHARACTERS
                result[key + "_sample_scope"] = "head-tail"
            else:
                result[key] = item
        elif isinstance(item, int) or item is None:
            result[key] = item
    return result


class StateComparisonError(RuntimeError):
    """A failed preservation predicate with bounded actual changed operands."""

    def __init__(self, before: dict[str, object], after: dict[str, object]) -> None:
        """Keep actual changed paths/records rather than an oversized text note."""
        super().__init__("Protected system fixture changed")
        changed = [
            name
            for name in sorted(before.keys() | after.keys())
            if before.get(name) != after.get(name)
        ]
        selected = changed[:MAX_CHANGED_PATHS]
        self.operands: dict[str, object] = {
            "changed_paths": selected,
            "changed_path_count": len(changed),
            "changed_paths_truncated": len(changed) > MAX_CHANGED_PATHS,
            "changes": {
                name: {
                    "before": _bounded_changed_record(before.get(name)),
                    "after": _bounded_changed_record(after.get(name)),
                }
                for name in selected
            },
        }


class StateRefusalError(RuntimeError):
    """Keep the intended refusal and both actual state operands before cleanup."""

    def __init__(  # noqa: PLR0913 - keep both operands, actual outcome and post-observation failure together.
        self,
        message: str,
        *,
        expected: str,
        before: dict[str, object],
        after: dict[str, object],
        actual: BaseException | None,
        observation_error: BaseException | None = None,
    ) -> None:
        """Retain bounded records; clipping remains explicit failed diagnostics."""
        super().__init__(message)
        names = sorted(before.keys() | after.keys())
        selected = names[:MAX_REFUSAL_PATHS]
        snapshots = {
            phase: {
                name: _bounded_changed_record(source.get(name)) for name in selected
            }
            for phase, source in (("before", before), ("after", after))
        }
        clipped = (
            len(names) > MAX_REFUSAL_PATHS
            or len(expected) > RECORD_TEXT_CHARACTERS
            or any(
                record.get(key) is True
                for snapshot in snapshots.values()
                for record in snapshot.values()
                for key in record
                if key.endswith("_truncated")
            )
            or any(
                key.endswith("_omitted_characters")
                for snapshot in snapshots.values()
                for record in snapshot.values()
                for key in record
            )
        )
        self.operands: dict[str, object] = {
            "expected": expected[:RECORD_TEXT_CHARACTERS],
            "actual": (
                failure(actual) if actual is not None else {"outcome": "accepted"}
            ),
            **snapshots,
            "equal": before == after if observation_error is None else None,
            "path_count": len(names),
            "paths_truncated": len(names) > MAX_REFUSAL_PATHS,
            "diagnostic_truncated": clipped,
        }
        if observation_error is not None:
            self.operands["observation_failure"] = failure(observation_error)


def failure(error: BaseException) -> dict[str, object]:
    """Keep a bounded cycle-safe original private exception/OS cause chain."""

    def entry(original: BaseException) -> dict[str, object]:
        message = str(original)
        value: dict[str, object] = {
            "class": type(original).__name__,
            "message": message[:ERROR_TEXT_CHARACTERS],
            "message_truncated": len(message) > ERROR_TEXT_CHARACTERS,
            "errno": original.errno if isinstance(original, OSError) else None,
        }
        if isinstance(original, (StateComparisonError, StateRefusalError)):
            value["operands"] = original.operands
        if isinstance(original, OSError):
            value["filename"] = (
                str(original.filename)[:4096] if original.filename is not None else None
            )
        notes = getattr(original, "__notes__", None)
        if isinstance(notes, list):
            selected_notes = [str(note) for note in notes[:MAX_ERROR_NOTES]]
            value["notes"] = [note[:ERROR_NOTE_CHARACTERS] for note in selected_notes]
            value["notes_truncated"] = len(notes) > MAX_ERROR_NOTES or any(
                len(note) > ERROR_NOTE_CHARACTERS for note in selected_notes
            )
        return value

    result = entry(error)
    seen = {id(error)}
    current = error.__cause__ or error.__context__
    causes: list[dict[str, object]] = []
    while current is not None and id(current) not in seen and len(causes) < MAX_CAUSES:
        seen.add(id(current))
        causes.append(entry(current))
        current = current.__cause__ or current.__context__
    if causes:
        result["cause"] = causes[0]
        result["causes"] = causes
    result["cause_chain_truncated"] = current is not None
    return result


def file_record(path: Path) -> dict[str, object]:
    """Compare declared bytes and stable metadata without following links.

    This is a selected-path comparison, not recursive home/ACL/xattr integrity.
    Atime and ctime are deliberately excluded: reading changes atime, and an
    allowed link replacement can change ctime without changing protected state.
    """
    try:
        info = path.lstat()
    except FileNotFoundError:
        return {"kind": "absent"}
    result: dict[str, object] = {
        "mode": stat.S_IMODE(info.st_mode),
        "uid": info.st_uid,
        "gid": info.st_gid,
        "device": info.st_dev,
        "inode": info.st_ino,
        "mtime_ns": info.st_mtime_ns,
        "links": info.st_nlink,
    }
    if stat.S_ISLNK(info.st_mode):
        result.update(kind="symlink", target=os.readlink(path))  # noqa: PTH115 - preserve exact lexical link text.
    elif stat.S_ISREG(info.st_mode):
        with path.open("rb") as stream:
            payload = stream.read(MAX_FILE_BYTES + 1)
        if len(payload) > MAX_FILE_BYTES:
            message = "Declared system fixture file exceeds comparison bound"
            raise RuntimeError(message)
        result.update(
            kind="file", bytes_base64=base64.b64encode(payload).decode("ascii")
        )
    elif stat.S_ISDIR(info.st_mode):
        result["kind"] = "directory"
    else:
        result["kind"] = "other"
    return result


def records(paths: Sequence[Path]) -> dict[str, object]:
    """Retain direct records of a finite declared protected set."""
    return {str(path): file_record(path) for path in paths}


def require_unchanged(
    before: dict[str, object], paths: Sequence[Path]
) -> dict[str, object]:
    """Refuse any selected byte, owner, metadata or exact-link change."""
    after = records(paths)
    if before != after:
        raise StateComparisonError(before, after)
    return {"before": before, "after": after, "equal": True}


def observe_state_refusal(
    *, run: Callable[[], None], expected: str, paths: Sequence[Path]
) -> dict[str, object]:
    """Run one state control and require the intended refusal and unchanged paths.

    A failed control retains the actual outcome and before/after operands in
    StateRefusalError so they remain available after fixture cleanup.
    """
    before = records(paths)
    actual: Exception | None = None
    try:
        run()
    except Exception as error:  # noqa: BLE001 - retain every refusal outcome before fixture cleanup.
        actual = error
    observation_error: Exception | None = None
    after: dict[str, object] = {}
    for path in paths:
        try:
            after[str(path)] = file_record(path)
        except Exception as error:  # noqa: BLE001 - collect independent paths despite a failed observation.
            after[str(path)] = {
                "kind": "unavailable",
                "error_class": type(error).__name__,
                "error_message": str(error),
            }
            if observation_error is None:
                observation_error = error
    if actual is None:
        message = "Production accepted deliberate system fixture fault"
    elif not isinstance(actual, RuntimeError) or expected not in str(actual):
        message = "System fixture reached the wrong production refusal"
    elif observation_error is not None:
        message = "System refusal post-state observation failed"
    elif before != after:
        message = "Protected system fixture changed"
    else:
        return {
            "expected": expected,
            "refusal": failure(actual),
            "before": before,
            "after": after,
            "equal": True,
        }
    retained = StateRefusalError(
        message,
        expected=expected,
        before=before,
        after=after,
        actual=actual,
        observation_error=observation_error,
    )
    raise retained from actual
