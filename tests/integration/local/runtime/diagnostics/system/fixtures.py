"""Immutable selections and maintained executable paths for system diagnostics."""

from pathlib import Path

from batocera_gow.runtime.selection import ImageSelection

V43 = ImageSelection("43.1", "generic", "xwayland-openbox")
V44 = ImageSelection("44", "v3", "stock-labwc")
EXECUTABLES = Path(__file__).with_name("executable_fixtures")
FIXTURE = EXECUTABLES / "command.py"
CANCEL_OWNER = EXECUTABLES / "cancellation.py"
PIPE_OWNER = EXECUTABLES / "pipe_owner.py"
NATURAL_OWNER = EXECUTABLES / "natural_wait.py"
