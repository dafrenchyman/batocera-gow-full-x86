"""Actual output and stock preparation observations for existing mode recipes.

Only explicit integration callers invoke these controls. Native observations
retain raw refresh zero separately from nominal command metadata. Legacy uses
its authenticated X11 connection, never wlr-randr. No result measures cadence,
FPS, gameplay speed or client video delivery.
"""

import argparse
import asyncio
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Protocol, cast

from batocera_gow.runtime.display.producer import load_producer_mode
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection

from .evidence import require_resolution


def _receipt_names(directory: Path) -> list[str]:
    return [path.name for path in directory.glob("outcome-*.json")]


async def _prepare(target: str) -> dict[str, object]:
    # Import actual44 stock lazily; host and legacy never import this API.
    video = importlib.import_module("batocera_launch.devices.video")
    origin = await asyncio.to_thread(Path(str(video.__file__)).resolve, strict=True)
    require_resolution(
        origin.is_relative_to(Path("/usr/lib/python3.14/site-packages")),
        "Resolution preparation is not actual selected stock",
    )
    receipt_dir = Path(os.environ["GOW_RESOLUTION_RECEIPT_DIR"])

    def raw() -> object:
        result = subprocess.run(
            ["/usr/bin/wlr-randr", "--json"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=8,
        )
        return json.loads(result.stdout)

    original = await video.get_current_mode()
    async with video.prepare_resolution(target == "default", target) as resolution:
        if isinstance(resolution, dict):
            pixels: object = {
                "width": resolution.get("width"),
                "height": resolution.get("height"),
            }
        else:
            pixels = {"width": resolution.width, "height": resolution.height}
        observed: dict[str, object] = {
            "original_token": original,
            "target": target,
            "yielded": True,
            "yielded_pixels": pixels,
            "yielded_raw": raw(),
            "receipts_at_yield": await asyncio.to_thread(_receipt_names, receipt_dir),
        }
    observed.update(final_token=await video.get_current_mode(), final_raw=raw())
    return observed


class Arguments(argparse.Namespace):
    """Fixed actual-stock preparation command, never an arbitrary program."""


class _ParsedArguments(Protocol):
    """Attributes populated by the fixed preparation parser."""

    action: str
    target: str


def main() -> int:
    """Enter the installed bounded stock preparation child under the app identity."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare",))
    parser.add_argument("target")
    # argparse populates the protocol fields only on the completed parse.
    parsed = parser.parse_args(namespace=Arguments())
    args = cast("_ParsedArguments", cast("object", parsed))
    selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
    require_resolution(
        os.geteuid() != 0 and selection.release == "44",
        "Actual native44 app context required",
    )
    producer = load_producer_mode(Path(os.environ["GOW_SESSION_MODE_FILE"]))
    allowed = {
        "default",
        "max-1920x1080",
        f"{producer.width}x{producer.height}",
        f"{producer.width}x{producer.height}.{producer.refresh * 1000}",
    }
    require_resolution(args.target in allowed, "Unsupported stock preparation target")
    sys.stdout.write(
        json.dumps(asyncio.run(_prepare(args.target)), sort_keys=True) + "\n"
    )
    return 0
