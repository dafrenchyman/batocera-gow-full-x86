"""Require CUDA initialization to use the injected stock driver object."""

import ctypes
from pathlib import Path


def main() -> None:
    """Check initialization and the exact mapped CUDA library after dropping UID."""
    cuda = ctypes.CDLL("libcuda.so.1")
    assert cuda.cuInit(0) == 0
    loaded = {
        line.split()[-1]
        for line in Path("/proc/self/maps").read_text(encoding="utf-8").splitlines()
        if "/libcuda.so." in line
    }
    assert loaded == {str(Path("/usr/nvidia/lib/libcuda.so.1").resolve())}, loaded


if __name__ == "__main__":
    main()
