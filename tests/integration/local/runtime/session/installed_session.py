"""Exercise current noneditable session launchers outside the checkout.

This helper proves host installed origins and refusal boundaries only. It does
not establish stock-image startup, display, devices or privileged handoff.
"""

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from importlib import import_module
from pathlib import Path


class Arguments(argparse.Namespace):
    """Name the installed package and only owned launcher workspace."""

    def __init__(self) -> None:
        """Initialize each CLI-populated path without inspecting it."""
        super().__init__()
        self.installed: Path = Path()
        self.assets: Path = Path()
        self.workspace: Path = Path()


def command(argv: list[str], debug: str) -> subprocess.CompletedProcess[str]:
    """Run only an installed command with isolated imports and bounded pipes."""
    return subprocess.run(  # noqa: S603 - fixed installed entry points and refusal argv.
        args=[sys.executable, "-I", "-B", *argv],
        env={**os.environ, "GOW_DEBUG": debug},
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )


def main() -> None:
    """Observe defining imports, real launcher targets and unchanged early refusal."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args(namespace=Arguments())
    installed = args.installed.resolve(strict=True)
    workspace = args.workspace.resolve(strict=True)
    os.environ.pop("GOW_SESSION_MODE_FILE", None)
    os.environ["GOW_RESOLUTION_RECEIPT_DIR"] = str(workspace / "receipts")
    for name in (
        "session.cli",
        "session.startup",
        "session.entrypoint",
        "session.state",
        "session.labwc",
        "session.labwc_environment",
        "session.labwc_services",
        "session.labwc_rules",
        "session.labwc_processes",
        "display.resolution_adapter",
        "display.producer",
        "display.session_timing",
        "display.timing_default",
    ):
        module = import_module("batocera_gow.runtime." + name)
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(installed)
    assert not any(
        name.startswith("batocera_gow.runtime.diagnostics.") for name in sys.modules
    )
    for name in (
        "runtime",
        "startup",
        "labwc_session",
        "session_environment",
        "session_process",
        "resolution_adapter",
        "resolution_contract",
        "session_timing",
        "timing_default",
    ):
        assert importlib.util.find_spec("batocera_gow.runtime." + name) is None
    launchers = workspace / "launchers"
    launchers.mkdir(mode=0o700)
    for name in ("runtime.py", "startup.py", "resolution_adapter.py"):
        target = launchers / name
        source = args.assets / name
        shutil.copyfile(source, target)
        assert target.read_bytes() == source.read_bytes()
    for debug in ("0", "1"):
        help_result = command([str(launchers / "runtime.py"), "--help"], debug)
        assert help_result.returncode == 0, help_result.stderr
        assert "native-client" in help_result.stdout
        assert help_result.stderr == ""
        refused = command([str(launchers / "startup.py"), "--", "/not-launched"], debug)
        assert refused.returncode == 1
        assert (
            "runtime startup must be root PID 1 in a private container"
            in refused.stderr
        )
        assert not Path("/not-launched").exists()
        policy = command([str(launchers / "runtime.py"), "check"], "PRIVATE-POLICY")
        assert policy.returncode == 1
        assert "GOW_DEBUG must be exactly 0 or 1" in policy.stderr
        assert "PRIVATE-POLICY" not in policy.stderr
    resolution = command([str(launchers / "resolution_adapter.py"), "--json"], "0")
    assert resolution.returncode == 2
    assert resolution.stdout == ""
    assert resolution.stderr == (
        "resolution adapter: GOW_SESSION_MODE_FILE is required; "
        "inherited producer values are not authority\n"
    )
    receipts = list((workspace / "receipts").glob("outcome-*.json"))
    assert len(receipts) == 1
    receipt = json.loads(receipts[0].read_text(encoding="utf-8"))
    assert receipt["requested"] == ["--json"]
    assert receipt["stage"] == "configuration"
    assert receipt["backend_calls"] == []
    assert receipt["producer"] is None
    assert receipt["verified"] is False
    assert receipt["returncode"] == 2
    sys.stdout.write("Installed session launchers and refusal boundaries passed\n")


if __name__ == "__main__":
    main()
