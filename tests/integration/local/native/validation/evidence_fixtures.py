"""Modeled native evidence fixtures; never target acceptance evidence."""

import struct
import zlib

from batocera_gow.common.records import record

MISSING_OBSERVATION = object()


def fixture_png(
    *, invalid_compression: bool = False, width: int = 1, height: int = 1
) -> bytes:
    """Encode real tiny PNG pixels for transfer validation, not native proof."""

    def chunk(kind: bytes, value: bytes) -> bytes:
        return (
            struct.pack(">I", len(value))
            + kind
            + value
            + struct.pack(">I", zlib.crc32(kind + value) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(
            b"IDAT",
            b"invalid zlib stream"
            if invalid_compression
            else zlib.compress((b"\x00" + b"\x12\x34\x56" * width) * height),
        )
        + chunk(b"IEND", b"")
    )


def alter_observations(
    report: dict[str, object],
    changes: dict[tuple[str, ...], object],
) -> None:
    """Apply explicitly declared fixture damage to independently modeled evidence.

    Args:
        report: Mutable synthetic report, never a native observation.
        changes: Field paths and replacement values. MISSING_OBSERVATION deletes
            a field so absence is distinct from a null or malformed value.
    """
    for path, value in changes.items():
        parent = report
        for key in path[:-1]:
            child = record(parent[key])
            parent[key] = child
            parent = child
        if value is MISSING_OBSERVATION:
            del parent[path[-1]]
        else:
            parent[path[-1]] = value
