"""Write every page of a private emulator-sized shared-memory allocation."""

import json
import mmap
import os
import resource
import sys
import tempfile


def main() -> None:
    """Print allocation and checksum evidence for the size supplied in bytes."""
    size = int(sys.argv[1])
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryFile(dir="/dev/shm") as stream:
        stream.truncate(size)
        with mmap.mmap(stream.fileno(), size) as memory:
            for offset in range(0, size, mmap.PAGESIZE):
                memory[offset] = (offset // mmap.PAGESIZE) % 251
            info = os.fstat(stream.fileno())
            sys.stdout.write(
                json.dumps(
                    {
                        "allocated": info.st_blocks * 512,
                        "checksum": sum(memory[:: mmap.PAGESIZE]),
                        "pages": size // mmap.PAGESIZE,
                    }
                )
                + "\n"
            )


if __name__ == "__main__":
    main()
