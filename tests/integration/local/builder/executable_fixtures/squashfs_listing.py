"""Emit a controlled unsquashfs listing with a selected process exit status."""

import sys


def main() -> None:
    """Report both regular and directory entries through the listing pipe."""
    sys.stdout.write("Parallel unsquashfs\n")
    sys.stdout.write("-rw-r--r-- 0/0 37 2026-01-01 00:00 squashfs-root/core\n")
    sys.stdout.write("drwxr-xr-x 0/0 0 2026-01-01 00:00 squashfs-root\n")
    raise SystemExit(int(sys.argv[1]))


if __name__ == "__main__":
    main()
