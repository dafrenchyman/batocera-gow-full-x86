"""Validate ordinary startup values and required stock configuration."""

import os
import shutil
import subprocess
from collections.abc import Mapping
from typing import Never

from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session.environment import require_alsa_pulse

HERE = RUNTIME_ROOT


def fail(message: str) -> Never:
    """Refuse an unsafe runtime operation with a caller-facing explanation."""
    raise RuntimeError(message)


def executable(name: str) -> str:
    """Resolve a stock command through the existing runtime PATH selection."""
    path = shutil.which(name)
    if path is None:
        fail("missing runtime executable: " + name)
    return path


def check_runtime(env: Mapping[str, str], selection: ImageSelection) -> None:
    """Check stock executables, the configured bridge and staged seed support."""
    for binary in (
        "python3",
        "bash",
        "tar",
        "dbus-daemon",
        "dbus-uuidgen",
        *(
            ("xset", "openbox")
            if selection.display_backend == "xwayland-openbox"
            else ("labwc", "Xwayland", "wlr-randr", "batocera-launch", "dbus-send")
        ),
        "hotkeygen",
        "emulationstation",
        "batocera-settings-get",
    ):
        executable(binary)
    names: tuple[str, ...] = ("GOW_SETPRIV",)
    if selection.display_backend == "xwayland-openbox":
        names += ("GOW_XWAYLAND", "GOW_XAUTH")
    for name in names:
        if not os.access(env.get(name, ""), os.X_OK):
            fail("missing bridge executable: " + name)
    require_alsa_pulse()
    if not (HERE / "stock-share.tar").is_file():
        fail("missing SHARE seed")
    # Request only feature/version output from the selected stock tar.
    subprocess.run(  # noqa: S603
        [executable("tar"), "--acls", "--xattrs", "--version"],
        check=True,
        stdout=subprocess.DEVNULL,
    )
