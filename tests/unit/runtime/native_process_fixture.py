"""Stay live for bounded parent-side proc/pidfd identity inspection."""

import os
import time

os.write(1, b"ready\n")
time.sleep(30)
