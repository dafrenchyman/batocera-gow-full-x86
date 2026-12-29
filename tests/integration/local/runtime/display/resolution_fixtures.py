"""Controlled collector inputs for host tests, never stock or native mode proof.

The real collector owns commands, streams, adapter receipts and publication.
Only unavailable display/stock command boundaries are modeled here. In particular,
preparation below is a test model, not an import of selected stock launcher code.
"""

import base64
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import TextIO

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.display.resolution_adapter import ResolutionAdapter
from batocera_gow.runtime.resources import RUNTIME_ROOT, publish_json
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session.process import launch_process

_LEGACY_MODELINE = (
    "  1280x720 (0x39) 74.500MHz -HSync +VSync *current\n"
    "        h: width  1280 start 1344 end 1472 total 1664 skew 0 clock 44.77KHz\n"
    "        v: height  720 start  723 end  728 total  748        clock 59.86Hz\n"
)
_LEGACY_STOCK = {
    "currentMode": "1280x720.59.86",
    "currentResolution": "1280x720",
    "refreshRate": "59.86",
}


def collect_fixture_resolution(
    *, selection: ImageSelection, mode: ProducerMode, context: dict[str, object]
) -> tuple[dict[str, object], str]:
    """Feed bounded test-only display/command inputs to the maintained collector.

    Args:
        selection: Independently modeled installed release/backend.
        mode: This fixture's producer, not a mode copied from an expected result.
        context: The reached frontend owner and original request identities.

    Returns:
        The actual collector report and its exact privately published file bytes,
        base64 encoded for the modeled remote collection protocol.
    """
    # Command-model children do not need these host-only collector dependencies.
    import pytest  # noqa: PLC0415

    from batocera_gow.runtime.diagnostics.system.resolution import (  # noqa: PLC0415 - command-model children do not load collectors.
        collection as resolution_contract,
    )
    from batocera_gow.runtime.diagnostics.system.resolution import (  # noqa: PLC0415 - command-model children do not load collectors.
        commands as resolution_commands,
    )

    if context.get("display_backend") != selection.display_backend:
        message = "Resolution fixture backend differs from the reached owner"
        raise ValueError(message)
    with tempfile.TemporaryDirectory(prefix="gow-resolution-fixture-") as name:
        if (
            not str(context.get("case_id", "")).endswith("-frontend")
            or context.get("app_uid") != 1000
            or context.get("frontend_pid") != 22
            or record(context.get("source")).get("role") != "final"
        ):
            message = "Resolution model requires its reached frontend actor/source"
            raise ValueError(message)
        root = Path(name)
        state = [
            {
                "name": "WL-1",
                "enabled": True,
                "modes": [{**asdict(mode), "refresh": 0, "current": True}],
                "position": {"x": 0, "y": 0},
                "transform": "normal",
                "scale": 1.0,
                "adaptive_sync": True,
            }
        ]
        (root / "state.json").write_text(json.dumps(state), encoding="utf-8")
        (root / "state.txt").write_text(
            'WL-1 "Controlled test output"\n'
            f"    {mode.width}x{mode.height} px (current)\n",
            encoding="utf-8",
        )
        producer = root / "producer.json"
        producer.write_text(json.dumps(asdict(mode)), encoding="utf-8")
        producer.chmod(0o600)
        (root / "context.json").write_text(
            json.dumps({"selection": selection.record(), "owner": context}),
            encoding="utf-8",
        )
        backend = root / "wlr-randr"
        fixture = (
            Path(__file__).parents[4]
            / "unit/runtime/display/resolution_backend_fixture.py"
        )
        backend.write_text(
            f"#!/bin/sh\nexec {shlex.quote(sys.executable)} "
            f'{shlex.quote(str(fixture))} "$@"\n',
            encoding="utf-8",
        )
        backend.chmod(0o700)
        cap_log = root / "display.log"
        cap_log.touch(mode=0o600)
        output = root / "evidence"
        output.mkdir(mode=0o700)
        original_stat = os.fstat
        producer_identity = producer.stat()

        def publish_modeled(path: Path, report: dict[str, object]) -> None:
            report["test_fixture"] = {
                "kind": "controlled-command-display-preparation-model",
                "native_acceptance": False,
                "context": context,
            }
            publish_json(path, report)

        def producer_stat(descriptor: int) -> os.stat_result:
            info = original_stat(descriptor)
            # Model only unavailable root ownership of this exact producer inode.
            # Other descriptors retain their actual ownership and metadata.
            if (info.st_dev, info.st_ino) == (
                producer_identity.st_dev,
                producer_identity.st_ino,
            ):
                return os.stat_result((*info[:4], 0, *info[5:]))
            return info

        def child(
            command: Sequence[str],
            *,
            env: Mapping[str, str] | None,
            stdout: TextIO | int | None,
            stderr: int | None,
            pass_fds: Sequence[int],
        ) -> subprocess.Popen[bytes]:
            return launch_process(
                command=[
                    sys.executable,
                    str(Path(__file__)),
                    json.dumps(list(command)),
                ],
                env=env,
                stdout=stdout,
                stderr=stderr,
                pass_fds=pass_fds,
            )

        class Display:
            """Explicit X11 geometry model, never an authenticated connection."""

            screen: int = 0
            root: int = 1

            @staticmethod
            def dimensions() -> tuple[int, int]:
                """Read independent fixture output pixels at each observation."""
                output_state = record(json.loads((root / "state.json").read_bytes())[0])
                current = record(sequence(output_state["modes"])[0])
                return int(str(current["width"])), int(str(current["height"]))

            @staticmethod
            def close() -> None:
                """No display resource exists in this controlled model."""

        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("TEST_RESOLUTION_BACKEND", str(root))
            patch.setenv("GOW_SESSION_MODE_FILE", str(producer))
            patch.setenv("GOW_RESOLUTION_RECEIPT_DIR", str(root / "receipts"))
            patch.setenv("DISPLAY", ":controlled-test-only")
            for field in ("width", "height", "refresh"):
                patch.setenv("GAMESCOPE_" + field.upper(), str(getattr(mode, field)))
            patch.setattr(os, "fstat", producer_stat)
            patch.setattr(resolution_commands, "launch_process", child)
            patch.setattr(resolution_contract, "Desktop", Display)
            patch.setattr(resolution_contract, "CAP_LOG", cap_log)
            patch.setattr(resolution_contract, "publish_json", publish_modeled)
            observed = resolution_contract.collect_resolution_contract(
                selection=selection,
                directory=output,
                deadline=time.monotonic() + 15,
            )
        path = output / "resolution-contract.json"
        return observed, base64.b64encode(path.read_bytes()).decode("ascii")


class CommandModel:
    """Execute the selected modeled utility using genuine adapter/backend effects."""

    def __init__(self) -> None:
        """Read only this owned child's explicit fixture directory/context."""
        self.root = Path(os.environ["TEST_RESOLUTION_BACKEND"])
        self.mode: ProducerMode = ProducerMode.from_environment(os.environ)
        if json.loads((self.root / "producer.json").read_bytes()) != asdict(self.mode):
            message = "Controlled producer file differs from original source mode"
            raise ValueError(message)
        context = record(json.loads((self.root / "context.json").read_bytes()))
        self.selection = ImageSelection.from_record(record(context["selection"]))
        self.owner = record(context["owner"])
        self.adapter = ResolutionAdapter(
            mode=self.mode,
            backend=self.root / "wlr-randr",
            environment=os.environ,
        )

    def raw(self) -> object:
        """Run independent backend readback without adapter translation."""
        result = subprocess.run(  # noqa: S603 - exact owned test backend, never an operator command.
            args=[str(self.root / "wlr-randr"), "--json"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=2,
        )
        return json.loads(result.stdout)

    def token(self) -> str:
        """Read current adapter pixels/rate before deriving the utility token."""
        result = self.adapter.query(json_output=True)
        if result.returncode:
            message = result.stderr
            raise ValueError(message)
        outputs = json.loads(result.stdout)
        current = record(sequence(record(outputs[0])["modes"])[0])
        refresh = int(str(current["refresh"])) * 1000
        return f"{current['width']}x{current['height']}.{refresh}"

    def set_mode(self, target: str, screen: str = "WL-1") -> int:
        """Select only the adapter's fixed current output and retain real refusal."""
        token = self.token()
        pixels, _, rate = token.partition(".")
        selected = f"{pixels}@{int(rate) / 1000:g}Hz" if target == "auto" else target
        if "." in selected:
            size, _, refresh = selected.partition(".")
            selected = f"{size}@{int(refresh) / 1000:g}Hz"
        result = self.adapter.apply(["--output", screen, "--mode", selected])
        return result.returncode

    def stock(self, args: list[str]) -> int:
        """Model finite utility parsing, caps and AUTO's masked failure semantics."""
        screen = "WL-1"
        if args[:1] == ["--screen"]:
            screen, args = args[1], args[2:]
        action = args[0]
        token = self.token()
        pixels, _, refresh = token.partition(".")
        if action == "currentMode":
            sys.stdout.write(token + "\n")
        elif action == "currentResolution":
            sys.stdout.write(pixels + "\n")
        elif action == "refreshRate":
            sys.stdout.write(f"{int(refresh) / 1000:.6f}\n")
        elif action == "listModes":
            sys.stdout.write(f"{token}:{pixels} {int(refresh) / 1000:.6f} Hz\n")
        elif action == "setMode":
            result = self.set_mode(args[1], screen)
            return 0 if args[1] == "auto" else result
        elif action == "minTomaxResolution":
            cap = args[1] if len(args) == 2 else "1920x1080"
            width, height = (int(value) for value in cap.split("x"))
            if self.mode.width * self.mode.height > width * height:
                with (self.root / "display.log").open("a", encoding="utf-8") as stream:
                    stream.write(
                        "f_minTomaxResolution: No suitable resolution found within "
                        f"max pixels {width * height}.\n"
                    )
                return 1
        else:
            message = "Unsupported controlled stock command"
            raise ValueError(message)
        return 0

    def prepare(self, target: str) -> dict[str, object]:
        """Model reached set/yield/restore without claiming actual stock execution."""
        original = self.token()
        supported = {
            "default",
            original,
            "max-1920x1080",
            f"{self.mode.width}x{self.mode.height}",
        }
        if target not in supported:
            message = "Unsupported controlled preparation target"
            raise ValueError(message)
        changed = target not in ("default", original)
        if changed and not target.startswith("max-") and self.set_mode(target):
            message = "Controlled preparation setter failed"
            raise ValueError(message)
        receipts = Path(os.environ["GOW_RESOLUTION_RECEIPT_DIR"])
        observed: dict[str, object] = {
            "test_only_preparation": True,
            "original_token": original,
            "target": target,
            "yielded": True,
            "yielded_pixels": {"width": self.mode.width, "height": self.mode.height},
            "yielded_raw": self.raw(),
            "receipts_at_yield": [
                path.name for path in receipts.glob("outcome-*.json")
            ],
        }
        if changed and self.set_mode(original):
            message = "Controlled preparation restore failed"
            raise ValueError(message)
        observed.update(final_token=self.token(), final_raw=self.raw())
        return observed

    def run(self, argv: list[str]) -> int:
        """Refuse commands outside this collector's selected modeled protocol."""
        if self.owner.get("display_backend") != self.selection.display_backend:
            message = "Controlled command backend/context mismatch"
            raise ValueError(message)
        if argv == ["/usr/bin/wlr-randr", "--json"] and self.selection.release == "44":
            sys.stdout.write(json.dumps(self.raw()) + "\n")
            return 0
        if self.selection.release == "43.1":
            return self.legacy_query(argv)
        if argv[0] == "/usr/bin/batocera-resolution":
            return self.stock(argv[1:])
        if (
            argv[:3]
            == [
                "/usr/bin/python3",
                str(RUNTIME_ROOT / "resolution_prepare.py"),
                "prepare",
            ]
            and len(argv) == 4
        ):
            sys.stdout.write(json.dumps(self.prepare(argv[3])) + "\n")
            return 0
        if argv[0] in (sys.executable, "/usr/bin/python3") and argv[1:2] == [
            str(RUNTIME_ROOT / "resolution_adapter.py")
        ]:
            result = self.adapter.execute(argv[2:])
            sys.stdout.write(result.stdout)
            sys.stderr.write(result.stderr)
            return result.returncode
        message = "Unexpected controlled resolution command"
        raise ValueError(message)

    def legacy_query(self, argv: list[str]) -> int:
        """Serve the fixed 720p X11 model independently of the producer rate."""
        if (self.mode.width, self.mode.height) != (1280, 720):
            message = "The controlled legacy mode is fixed at 1280x720"
            raise ValueError(message)
        if argv == ["/usr/bin/xrandr", "--screen", "0", "--current", "--verbose"]:
            sys.stdout.write(_LEGACY_MODELINE)
            return 0
        if (
            len(argv) == 2
            and argv[0] == "/usr/bin/batocera-resolution"
            and argv[1] in _LEGACY_STOCK
        ):
            sys.stdout.write(_LEGACY_STOCK[argv[1]] + "\n")
            return 0
        message = "Unsupported controlled legacy operation"
        raise ValueError(message)


def main() -> int:
    """Serve one actual bounded collector child, not arbitrary executable input."""
    argv = json.loads(sys.argv[1])
    if not isinstance(argv, list) or not all(isinstance(item, str) for item in argv):
        message = "Controlled collector argv must be a string array"
        raise TypeError(message)
    return CommandModel().run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
