"""Read bounded original private native report operands."""

import json
from pathlib import Path

from batocera_gow.common.records import record
from batocera_gow.host.native.artifacts.readers import read_private_artifact


def read_reproduction_record(path: Path) -> dict[str, object]:
    """Read a private bounded JSON replay record without following symlinks.

    Native mounted-media validation still rechecks its complete selected member
    identity immediately before use. This local reader never opens media itself.
    """
    return record(json.loads(read_private_artifact(path, 1024 * 1024)))
