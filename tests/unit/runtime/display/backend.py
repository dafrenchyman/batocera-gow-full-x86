"""Real private backend state and command assembly for resolution tests."""

import json
import os
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.display.resolution_adapter import ResolutionAdapter


@dataclass
class Backend:
    """Own independent command state, environment and evidence for one test."""

    root: Path
    command: Path
    environment: dict[str, str]

    def adapter(self, refresh: int = 60) -> ResolutionAdapter:
        """Assemble the public adapter against the real fixture executable."""
        return ResolutionAdapter(
            mode=ProducerMode(width=1280, height=720, refresh=refresh),
            backend=self.command,
            environment=self.environment,
        )

    def commands(self) -> list[object]:
        """Read actual subprocess requests rather than mock call wiring."""
        path = self.root / "commands.jsonl"
        if not path.exists():
            return []
        return [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]

    def receipts(self) -> list[dict[str, object]]:
        """Read independent outcomes that survive a stock caller masking errors."""
        return [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((self.root / "receipts").glob("*.json"))
        ]


def create_backend(tmp_path: Path) -> Backend:
    """Use real process and filesystem boundaries, without a compositor."""
    output = {
        "name": "WL-1",
        "description": "Wayland output 1",
        "make": None,
        "model": None,
        "serial": None,
        "physical_size": {"width": 0, "height": 0},
        "enabled": True,
        "modes": [
            {
                "width": 1280,
                "height": 720,
                "refresh": 0.0,
                "preferred": False,
                "current": True,
            },
            {
                "width": 640,
                "height": 480,
                "refresh": 59.94,
                "preferred": False,
                "current": False,
            },
        ],
        "position": {"x": 0, "y": 0},
        "transform": "normal",
        "scale": 1.0,
        "adaptive_sync": True,
    }
    (tmp_path / "state.json").write_text(json.dumps([output]), encoding="utf-8")
    (tmp_path / "state.txt").write_text(
        'WL-1 "Wayland output 1"\n'
        "  Enabled: yes\n"
        "  Modes:\n"
        "    1280x720 px (current)\n"
        "    640x480 px, 59.940000 Hz\n"
        "  Position: 0,0\n"
        "  Transform: normal\n"
        "  Scale: 1.000000\n"
        "  Adaptive Sync: enabled\n",
        encoding="utf-8",
    )
    executable = tmp_path / "wlr-randr"
    fixture = Path(__file__).with_name("resolution_backend_fixture.py")
    executable.write_text(
        f"#!/bin/sh\nexec {shlex.quote(sys.executable)} "
        f'{shlex.quote(str(fixture))} "$@"\n',
        encoding="utf-8",
    )
    executable.chmod(0o700)
    environment = dict(os.environ)
    environment.update(
        TEST_RESOLUTION_BACKEND=str(tmp_path),
        GOW_RESOLUTION_RECEIPT_DIR=str(tmp_path / "receipts"),
        PRIVATE_TEST_SECRET="must-not-appear-in-evidence",  # noqa: S106 - synthetic privacy marker, not a credential.
    )
    return Backend(root=tmp_path, command=executable, environment=environment)
