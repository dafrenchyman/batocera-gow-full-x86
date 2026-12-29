"""Lookup world fixtures."""

import base64
from pathlib import (
    Path,
)
from typing import (
    override,
)

from batocera_gow.common.records import (
    sequence,
)
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
)
from tests.integration.local.native.validation.session_world import (
    World,
)


class LookupEvidenceWorld(World):
    """Return only the real child's files at the host collection boundary."""

    def __init__(self, clock: FakeClock, producer: Path) -> None:
        """Return the evidence from the supplied owned fixture directory."""
        super().__init__(clock)
        self.producer: Path = producer

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Model collection transport without fabricating process evidence."""
        assert value["action"] == "collect"
        assert timeout > 0
        return {
            "files": {
                path.name: base64.b64encode(path.read_bytes()).decode("ascii")
                for path in (
                    self.producer / str(name) for name in sequence(value["files"])
                )
                if path.is_file()
            },
        }
