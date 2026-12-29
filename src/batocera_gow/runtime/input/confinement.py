"""Permanent application authority and retained input descriptor confinement."""

# The ctypes ABI annotations refer to types available only during type checking.
from __future__ import annotations

import ctypes
import os
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from .child_process import no_new_privileges
from .process_pins import LIBC

if TYPE_CHECKING:
    # Typeshed's inherited ctypes _fields_ contract uses this private alias.
    from _ctypes import _CDataType  # pyright: ignore[reportPrivateUsage]
    from collections.abc import Sequence


class _CapabilityHeader(ctypes.Structure):
    """Linux capability ABI version and calling process identifier."""

    _fields_: ClassVar[
        Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]
    ] = [
        ("version", ctypes.c_uint32),
        ("pid", ctypes.c_int),
    ]


class _CapabilityData(ctypes.Structure):
    """One 32-bit word of each independently cleared capability set."""

    _fields_: ClassVar[
        Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]
    ] = [
        ("effective", ctypes.c_uint32),
        ("permitted", ctypes.c_uint32),
        ("inheritable", ctypes.c_uint32),
    ]


def clear_capability_sets() -> None:
    """Clear effective, permitted, inheritable and ambient capabilities.

    Call after changing UID. The bounding set is unchanged; callers requiring
    full application confinement should use confine_service instead.
    """
    header = _CapabilityHeader(version=0x20080522, pid=0)
    data = (_CapabilityData * 2)()
    if LIBC.capset(ctypes.byref(header), ctypes.byref(data)):
        raise OSError(ctypes.get_errno(), "cannot clear service capability sets")
    if LIBC.prctl(47, 4, 0, 0, 0):  # PR_CAP_AMBIENT_CLEAR_ALL
        raise OSError(ctypes.get_errno(), "cannot clear service ambient capabilities")


def confine_service(*, uid: int, gid: int, groups: list[int]) -> None:
    """Irreversibly drop root and prevent same-UID access to the retained UIFD."""
    for descriptor in Path("/proc/self/fd").iterdir():
        number = int(descriptor.name)
        if number in (0, 1, 2):
            continue
        try:
            os.set_inheritable(number, False)  # noqa: FBT003 - this positional-only OS API explicitly clears FD inheritance.
        except OSError:
            # Listing /proc/self/fd includes the now-closed directory descriptor.
            if descriptor.exists():
                raise
    last_capability = int(Path("/proc/sys/kernel/cap_last_cap").read_text().strip())
    for capability in range(last_capability + 1):
        if LIBC.prctl(24, capability, 0, 0, 0):  # PR_CAPBSET_DROP
            raise OSError(ctypes.get_errno(), "cannot clear service capability bound")
    os.setgroups(groups)
    os.setgid(gid)
    os.setuid(uid)
    # UID changes alone do not clear inherited sets or inherited keepcaps state.
    clear_capability_sets()
    no_new_privileges()
    if LIBC.prctl(4, 0, 0, 0, 0):  # PR_SET_DUMPABLE
        raise OSError(ctypes.get_errno(), "cannot protect retained input descriptor")
    if os.getresuid() != (uid, uid, uid) or os.getresgid() != (gid, gid, gid):
        message = "Stock input service did not permanently surrender root"
        raise RuntimeError(message)


def attest_service_confinement(
    *, uid: int, gid: int, groups: list[int]
) -> dict[str, object]:
    """Return a receipt only if the process still has exactly the app's authority.

    Check all UID/GID slots, groups, capability sets, no-new-privileges, and
    dumpability. Raise RuntimeError before admitting any mismatched process.
    """
    fields = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text().splitlines()
        if ":" in line
    )
    if (
        os.getresuid() != (uid,) * 3
        or os.getresgid() != (gid,) * 3
        or sorted(os.getgroups()) != sorted(groups)
    ):
        message = "Shortcut child identity changed"
        raise RuntimeError(message)
    if (
        fields["Uid"].split() != [str(uid)] * 4
        or fields["Gid"].split() != [str(gid)] * 4
    ):
        message = "Shortcut child identity changed"
        raise RuntimeError(message)
    if any(
        int(fields[key].strip(), 16)
        for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
    ):
        message = "Shortcut child retained capabilities"
        raise RuntimeError(message)
    if fields["NoNewPrivs"].strip() != "1" or LIBC.prctl(3, 0, 0, 0, 0) != 0:
        message = "Shortcut child confinement changed"
        raise RuntimeError(message)
    return {
        "uid": uid,
        "gid": gid,
        "groups": sorted(groups),
        "capabilities": 0,
        "bounding": 0,
        "ambient": 0,
        "no_new_privs": 1,
        "dumpable": 0,
    }
