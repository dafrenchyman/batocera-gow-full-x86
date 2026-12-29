"""Validated stock partition geometry and SquashFS sizing."""

import struct
from pathlib import Path
from typing import TypedDict

from batocera_gow.builder.inventory.records import mapping, string

EFI_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
BASIC_TYPE = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"
LINUX_TYPE = "0fc63daf-8483-4772-8e79-3d69d8477de4"
STOCK_PARTITION_COUNT = 2
SQUASHFS_SUPERBLOCK_BYTES = 96
SQUASHFS_MAJOR_VERSION = 4
EXT4_SUPERBLOCK_OFFSET = 1024
EXT4_SUPERBLOCK_BYTES = 1024
EXT4_MAGIC = 0xEF53


class Partition(TypedDict):
    """Validated partition geometry, with offsets and lengths in bytes."""

    number: int
    start: int
    sectors: int
    offset: int
    bytes: int
    type: str
    name: str


def positive_integer(value: object, field: str) -> int:
    """Require a positive JSON integer, excluding booleans."""
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        msg = f"{field} must be a positive integer"
        raise ValueError(msg)
    return value


def validate_partitions(table: object, disk_size: int) -> list[Partition]:
    """Validate two GPT partitions using reported sector geometry and bounds."""
    positive_integer(disk_size, "disk size")
    table = mapping(mapping(table).get("partitiontable"))
    if table.get("label") != "gpt" or table.get("unit") != "sectors":
        msg = "expected a GPT table measured in sectors"
        raise ValueError(msg)
    sector = positive_integer(table.get("sectorsize"), "sector size")
    if sector not in (512, 1024, 2048, 4096):
        msg = "unsupported sector size"
        raise ValueError(msg)
    first = positive_integer(table.get("firstlba"), "first usable GPT sector")
    last = positive_integer(table.get("lastlba"), "last usable GPT sector")
    if first > last or (last + 1) * sector > disk_size:
        msg = "GPT usable bounds exceed disk"
        raise ValueError(msg)
    partitions = table.get("partitions")
    if not isinstance(partitions, list) or len(partitions) != STOCK_PARTITION_COUNT:
        msg = "expected exactly FAT boot and ext4 SHARE partitions"
        raise ValueError(msg)
    result: list[Partition] = []
    for index, raw_partition in enumerate(partitions, 1):
        partition = mapping(raw_partition)
        start = positive_integer(partition.get("start"), "partition start")
        size = positive_integer(partition.get("size"), "partition size")
        end = start + size
        if start < first or end - 1 > last or end * sector > disk_size:
            msg = "partition exceeds GPT/disk bounds"
            raise ValueError(msg)
        result.append(
            {
                "number": index,
                "start": start,
                "sectors": size,
                "offset": start * sector,
                "bytes": size * sector,
                "type": str(partition.get("type", "")).lower(),
                "name": string(partition.get("name", "")),
            }
        )
    ordered = sorted(result, key=lambda part: part["offset"])
    if ordered[0]["offset"] + ordered[0]["bytes"] > ordered[1]["offset"]:
        msg = "overlapping partitions"
        raise ValueError(msg)
    if result[0]["type"] not in (EFI_TYPE, BASIC_TYPE) or result[1]["type"] not in (
        LINUX_TYPE,
        BASIC_TYPE,
    ):
        msg = "unexpected boot/SHARE GPT partition types"
        raise ValueError(msg)
    return result


def squashfs_superblock(path: Path) -> dict[str, int]:
    """Read SquashFS v4 sizing without extraction or stock code execution."""
    with path.open("rb") as stream:
        block = stream.read(SQUASHFS_SUPERBLOCK_BYTES)
    if len(block) != SQUASHFS_SUPERBLOCK_BYTES or block[:4] != b"hsqs":
        msg = f"not a SquashFS image: {path}"
        raise ValueError(msg)
    inode_count = struct.unpack_from("<I", block, 4)[0]
    major = struct.unpack_from("<H", block, 28)[0]
    used = struct.unpack_from("<Q", block, 40)[0]
    if (
        major != SQUASHFS_MAJOR_VERSION
        or inode_count == 0
        or used < SQUASHFS_SUPERBLOCK_BYTES
        or used > path.stat().st_size
    ):
        msg = f"invalid SquashFS superblock: {path}"
        raise ValueError(msg)
    return {"bytes_used": used, "inode_count": inode_count}
