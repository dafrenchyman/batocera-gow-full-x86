"""Fixed transport fixture command, input-event ABI and operation order."""

import os
import struct

MODULE = (
    "tests.integration.local.runtime.diagnostics.input.transport."
    "executable_fixtures.transport_lifecycle"
)
EVENT = struct.Struct("llHHi")
CASES = [
    "normal-native-initial",
    "normal-x11-active",
    "normal-native-return",
    "hold-source",
    "remove-source",
    "hold-final",
    "remove-final",
    "complete",
]

type FilePath = str | bytes | os.PathLike[str] | os.PathLike[bytes]
