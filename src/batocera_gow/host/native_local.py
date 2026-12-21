"""Local delivery of the same checked native operations without SSH."""

import os
import re
import sys
from pathlib import Path
from typing import override

from batocera_gow.host.native_integration import DeliveredTransport
from batocera_gow.host.native_remote import NativeError, open_directory, read_at


def local_target_identity() -> dict[str, str]:
    """Read this OS machine identity without following redirected components."""
    directory = open_directory(Path("/etc"))
    try:
        machine = (
            read_at(
                directory=directory,
                name="machine-id",
                maximum=128,
            )
            .decode("ascii")
            .strip()
        )
    finally:
        os.close(directory)
    if re.fullmatch(r"[a-f0-9]{32}", machine) is None:
        message = "Actual local machine identity is unavailable"
        raise NativeError(message)
    return {"machine_id": machine}


class LocalTransport(DeliveredTransport):
    """Deliver maintained sources to a fixed sudo helper with bounded exchange.

    The lexical interpreter path preserves a qualified virtualenv. Request data
    stays on stdin and can select only the helper's structured operation set.
    """

    target_kind: str = "local"
    target: str = "local"

    def __init__(self, payload: str) -> None:
        """Bind actual caller/machine facts without allocating privileged state."""
        super().__init__()
        maintained = Path(__file__).with_name("native_remote.py")
        if payload != maintained.read_text(encoding="utf-8"):
            message = "Local delivery requires the maintained checked helper"
            raise NativeError(message)
        self.target_identity: dict[str, str] = local_target_identity()
        self.caller_identity: dict[str, object] = {
            "uid": os.getuid(),
            "gid": os.getgid(),
            "groups": sorted(os.getgroups()),
        }
        self.interpreter: str = str(Path(sys.executable).absolute())

    @override
    def observation_command(self) -> list[str]:
        """Use the checked loader file, never caller-supplied root commands."""
        helper = Path(__file__).with_name("native_payload.py").resolve(strict=True)
        return [
            "sudo",
            "-n",
            self.interpreter,
            "-I",
            "-B",
            str(helper),
            "--local-native",
        ]
