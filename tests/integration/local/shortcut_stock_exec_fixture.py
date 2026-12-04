"""Exercise grant revocation and exec using real ordinary descriptors only."""

import errno
import json
import os
import subprocess
import sys
from pathlib import Path

from batocera_gow.runtime import stock_shortcut_worker as child


def main() -> None:
    """Keep descriptor mutations outside the pytest process."""
    if sys.argv[1] == "inspect":
        leaks: list[int] = []
        for raw in sys.argv[2:]:
            descriptor = int(raw)
            try:
                os.fstat(descriptor)
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
            else:
                leaks.append(descriptor)
        sys.stdout.write(json.dumps({"leaks": leaks}) + "\n")
        return
    directory = Path(sys.argv[2])
    alias = directory / "uinput"
    alias.write_bytes(b"ordinary modeled grant")
    grant_directory = os.open(directory, os.O_DIRECTORY | os.O_RDONLY)
    duplicate = os.dup(grant_directory)
    creator = os.open(alias, os.O_RDWR)
    source = os.open(directory / "source", os.O_RDWR | os.O_CREAT, 0o600)
    for descriptor in (grant_directory, duplicate, creator, source):
        os.set_inheritable(descriptor, True)  # noqa: FBT003 - intentionally model inherited authority.
    info = os.fstat(creator)
    # Exercise the private grant boundary in an isolated subprocess.
    child._seal_grant(  # noqa: SLF001 - grant sealing is the boundary under test.
        grant_directory, (info.st_dev, info.st_ino, info.st_rdev)
    )
    closed_directories: list[int] = []
    for descriptor in (grant_directory, duplicate):
        try:
            os.fstat(descriptor)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
            closed_directories.append(descriptor)
    result = subprocess.run(  # noqa: S603 - fixed Python executable and this fixture's resolved path; remaining arguments are numeric descriptors.
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "inspect",
            str(creator),
            str(source),
        ],
        check=True,
        capture_output=True,
        text=True,
        close_fds=False,
    )
    sys.stdout.write(
        json.dumps(
            {
                "alias_absent": not alias.exists(),
                "directory_copies_closed": len(closed_directories),
                "creator_deleted": os.fstat(creator).st_nlink == 0,
                "creator_cloexec": not os.get_inheritable(creator),
                "source_cloexec": not os.get_inheritable(source),
                "exec": json.loads(result.stdout),
            }
        )
        + "\n"
    )
    os.close(creator)
    os.close(source)


if __name__ == "__main__":
    main()
