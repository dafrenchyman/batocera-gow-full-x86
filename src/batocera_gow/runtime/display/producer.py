"""Immutable Wolf producer dimensions and root-owned startup mode admission."""

import json
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

MAX_MODE_BYTES = 4096


@dataclass(frozen=True)
class ProducerMode:
    """Immutable producer dimensions in pixels and nominal integer Hz."""

    width: int
    height: int
    refresh: int

    def __post_init__(self) -> None:
        """Refuse noninteger and nonpositive producer metadata."""
        for name, value in asdict(self).items():
            if type(value) is not int or value <= 0:
                message = f"Producer {name} must be a positive integer"
                raise ValueError(message)

    @classmethod
    def from_environment(cls, env: Mapping[str, str]) -> "ProducerMode":
        """Read every actual GAMESCOPE value without defaults.

        Raises:
            ValueError: If a required value is absent or not positive integer text.
        """
        values: list[int] = []
        for key in ("GAMESCOPE_WIDTH", "GAMESCOPE_HEIGHT", "GAMESCOPE_REFRESH"):
            raw = env.get(key, "")
            if not re.fullmatch(r"[0-9]+", raw) or int(raw) <= 0:
                message = f"{key} must contain an actual positive producer integer"
                raise ValueError(message)
            values.append(int(raw))
        return cls(width=values[0], height=values[1], refresh=values[2])


def load_producer_mode(path: Path) -> ProducerMode:
    """Read startup's immutable root-owned producer JSON, never mutable env data.

    The regular file must be root-owned, not group/world writable, and contain
    positive integer width, height and refresh. Symlinks and oversized files are
    rejected. The startup owner writes it outside application-writable state.

    Raises:
        OSError: If the file cannot be opened securely or read.
        ValueError: If ownership, permissions, shape or producer values are invalid.
    """
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or info.st_size > MAX_MODE_BYTES
        ):
            message = (
                "Producer mode file must be a small root-owned nonwritable regular file"
            )
            raise ValueError(message)
        value: object = json.load(stream)
        if not isinstance(value, dict) or any(
            not isinstance(key, str) for key in value
        ):
            message = "Expected a JSON object with string keys"
            raise ValueError(message)
        raw = {str(key): item for key, item in value.items()}
    values: list[int] = []
    for key in ("width", "height", "refresh"):
        value = raw.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            message = f"Producer mode file {key} must be a positive integer"
            raise ValueError(message)
        values.append(value)
    return ProducerMode(width=values[0], height=values[1], refresh=values[2])
