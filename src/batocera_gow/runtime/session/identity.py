"""Resolve application identity without changing an existing account."""

import grp
import pwd
import re
from collections.abc import Mapping
from pathlib import Path

from .configuration import fail

HOME = Path("/home/retro")
MAX_ID = 4_294_967_294


def numeric(value: str, name: str, *, positive: bool = False) -> int:
    """Parse an unsigned identity or positive session dimension.

    Values above the Linux usable UID/GID range are rejected.
    """
    if (
        not re.fullmatch(r"[0-9]+", value)
        or int(value) > MAX_ID
        or (positive and int(value) == 0)
    ):
        fail("invalid " + name)
    return int(value)


def identity(env: Mapping[str, str]) -> tuple[int, int]:
    """Resolve application UID/GID, preserving an explicitly configured zero."""
    return numeric(env.get("PUID", "1000"), "PUID"), numeric(
        env.get("PGID", "1000"), "PGID"
    )


def session_resolution(env: Mapping[str, str]) -> str:
    """Validate the negotiated legacy width and height without altering defaults."""
    width = numeric(
        env.get("GAMESCOPE_WIDTH", "1920"), "GAMESCOPE_WIDTH", positive=True
    )
    height = numeric(
        env.get("GAMESCOPE_HEIGHT", "1080"), "GAMESCOPE_HEIGHT", positive=True
    )
    return f"{width}x{height}"


def account(uid: int, gid: int) -> str:
    """Resolve or append runtime accounts without changing an existing identity."""
    try:
        grp.getgrgid(gid)
    except KeyError:
        name = "gowfull" + str(gid)
        try:
            grp.getgrnam(name)
            fail("runtime group name collision")
        except KeyError:
            with Path("/etc/group").open("a", encoding="utf-8") as stream:
                stream.write(f"{name}:x:{gid}:\n")
    try:
        user = pwd.getpwuid(uid)
    except KeyError:
        name = "gowfull" + str(uid)
        try:
            pwd.getpwnam(name)
            fail("runtime account name collision")
        except KeyError:
            with Path("/etc/passwd").open("a", encoding="utf-8") as stream:
                stream.write(
                    f"{name}:x:{uid}:{gid}:GoW full x86:/userdata/system:/bin/bash\n"
                )
        return name
    if user.pw_gid != gid:
        fail("existing UID has incompatible primary GID")
    return user.pw_name
