"""Stay live for bounded parent-side proc/pidfd identity inspection."""

import os
import sys
import time
from pathlib import Path

os.write(1, b"ready\n")
if len(sys.argv) == 2 and os.read(0, 1) == b"m":
    directory = Path(sys.argv[1])
    (directory / "fixture-prepared.png").replace(directory / "fixture-frontend.png")
    os.write(1, b"menu\n")
time.sleep(30)
