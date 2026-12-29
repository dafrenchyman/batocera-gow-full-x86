"""Additive TAR writes restoring exact retained stock parent records."""

import tarfile
from pathlib import Path

from batocera_gow.builder.stock.layers import member_bytes
from batocera_gow.builder.stock.process import run


def additive_tar(*, root: Path, destination: Path, parents: Path) -> None:
    """Write GNU metadata records and restore exact retained parent headers."""
    payload = destination.with_suffix(".payload.tar")
    retained = {".", "opt", "opt/gow-full-x86"}
    paths = sorted(
        str(path.relative_to(root))
        for path in root.rglob("*")
        if str(path.relative_to(root)) not in retained
    )
    run(
        [
            "tar",
            "--create",
            "--file",
            payload,
            "--directory",
            root,
            "--format=posix",
            "--numeric-owner",
            "--acls",
            "--xattrs",
            "--xattrs-include=*",
            "--pax-option=delete=atime,delete=ctime",
            "--no-recursion",
            "--null",
            "--files-from=-",
        ],
        stdin_text="\0".join(paths) + ("\0" if paths else ""),
    )
    with tarfile.open(parents) as archive:
        headers = {
            str(Path(member.name)): member for member in archive if member.isdir()
        }
    required = [".", "opt", "opt/gow-full-x86"] if (root / "opt").exists() else ["."]
    if any(name not in headers for name in required):
        message = "base SHARE layer lacks required stock parent metadata"
        raise ValueError(message)
    with payload.open("rb") as source, destination.open("wb") as target:
        # GNU tar defers directory restoration and traversal-bearing symlinks.
        # Emit retained parents first, matching the verified format2 stock rule.
        with parents.open("rb") as parent_stream:
            for name in required:
                member = headers[name]
                parent_stream.seek(member.offset)
                target.write(parent_stream.read(member_bytes(member)))
        with tarfile.open(payload) as archive:
            end = max(
                (member.offset + member_bytes(member) for member in archive),
                default=0,
            )
        remaining = end
        while remaining:
            block = source.read(min(remaining, 1024 * 1024))
            if not block:
                message = "additive archive changed during packaging"
                raise ValueError(message)
            target.write(block)
            remaining -= len(block)
        target.write(b"\0" * 1024)
    payload.unlink()
