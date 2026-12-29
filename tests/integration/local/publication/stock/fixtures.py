"""Stock producer records and an explicit shared owned publication executable."""

import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.host.publication.commands import DeliveryError
from batocera_gow.host.remote_payload.json_data import Json
from tests.integration.local.publication import process_fixture

PUBLICATION_PROCESS_FIXTURE = Path(process_fixture.__file__)


class ProcessRegistry:
    """Run the maintained remote model, never Docker, GitHub or a real registry."""

    def __init__(self, state: Path, config: Path | None = None) -> None:
        """Borrow one model and optional genuinely empty anonymous config directory."""
        self.state = state
        self.config = config

    def __call__(
        self,
        args: Sequence[str],
        *,
        stdin: str | None = None,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        """Exercise real argv/JSON/process boundaries with modeled remote state."""
        arguments = list(args) if args[0] == "gh" else list(args[1:])
        if self.config is not None and args[0] == "docker":
            arguments = ["--config", str(self.config), *arguments]
        fixture = PUBLICATION_PROCESS_FIXTURE
        result = subprocess.run(  # noqa: S603
            [sys.executable, str(fixture), str(self.state), *arguments],
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        if check and result.returncode:
            message = "Owned registry model refused operation"
            raise DeliveryError(message)
        return result


def save(path: Path, value: Json) -> None:
    """Write tiny independent producer/registry data for this fixture only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
