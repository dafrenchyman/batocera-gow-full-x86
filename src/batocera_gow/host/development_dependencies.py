"""Read-only offline Nix dependency selection for source-only image reuse."""

import json
import os
import re
import shlex
import shutil
from pathlib import Path

from batocera_gow.host.native_request import Exchange, RequestError, exchange
from batocera_gow.host.runtime_inputs import read_input
from batocera_gow.runtime.selection import ImageSelection

MAX_INTERFACE_BYTES = 65536
_EXPRESSION = (
    'let b = import (builtins.toPath (builtins.getEnv "GOW_BRIDGE_PATH")) '
    '{ displayBackend = builtins.getEnv "GOW_DISPLAY_BACKEND"; }; '
    "in builtins.mapAttrs (_: p: p.outPath) b"
)


class DependencyInterfaceError(ValueError):
    """Private original bounded Nix failure, not a generic compatibility flag."""

    def __init__(self, result: Exchange) -> None:
        """Preserve original eval exit and output independently of later cleanup."""
        super().__init__("Offline selected Nix dependency interface is unavailable")
        self.facts: dict[str, object] = {
            **result.facts,
            "stdout": result.stdout.decode(errors="replace"),
            "stderr": result.stderr.decode(errors="replace"),
        }


def dependency_interface(root: Path, selection: ImageSelection) -> dict[str, object]:
    """Evaluate selected output identities offline; never realize or fetch them."""
    source = root / "build-assets/bridge.nix"
    if source.resolve() != source.absolute():
        message = "Dependency declaration must not be redirected"
        raise ValueError(message)
    before = read_input(source)
    executable = shutil.which("nix")
    if executable is None:
        message = "Offline Nix interface evaluation requires the configured Nix"
        raise ValueError(message)
    environment = {
        **os.environ,
        "GOW_BRIDGE_PATH": str(source.absolute()),
        "GOW_DISPLAY_BACKEND": selection.display_backend,
    }
    try:
        result = exchange(
            [
                executable,
                "--extra-experimental-features",
                "nix-command",
                "eval",
                "--offline",
                "--impure",
                "--json",
                "--option",
                "allow-import-from-derivation",
                "false",
                "--option",
                "allow-unsafe-native-code-during-evaluation",
                "false",
                "--expr",
                _EXPRESSION,
            ],
            b"",
            timeout=20,
            max_response_bytes=MAX_INTERFACE_BYTES,
            environment=environment,
        )
    except RequestError as error:
        raise DependencyInterfaceError(error.exchange) from error
    if result.facts.get("returncode") != 0:
        raise DependencyInterfaceError(result)
    if read_input(source) != before:
        message = "Dependency declaration changed during evaluation"
        raise ValueError(message)
    value: object = json.loads(result.stdout)
    if (
        not isinstance(value, dict)
        or not value
        or any(
            not isinstance(key, str)
            or not isinstance(item, str)
            or re.fullmatch(r"/nix/store/[a-z0-9]{32}-[a-zA-Z0-9+._?=-]+", item) is None
            for key, item in value.items()
        )
    ):
        message = "Invalid selected Nix output interface"
        raise ValueError(message)
    outputs = {str(key): str(item) for key, item in value.items()}
    expected = {"util-linux"}
    if selection.display_backend == "xwayland-openbox":
        expected.update(("xwayland", "xauth", "mesa"))
    if set(outputs) != expected:
        message = "Selected Nix runtime dependencies changed"
        raise ValueError(message)
    bindings = {"GOW_SETPRIV": outputs["util-linux"] + "/bin/setpriv"}
    if selection.display_backend == "xwayland-openbox":
        bindings.update(
            GOW_XWAYLAND=outputs["xwayland"] + "/bin/Xwayland",
            GOW_XAUTH=outputs["xauth"] + "/bin/xauth",
            GOW_MESA_DRIVERS=outputs["mesa"] + "/lib/dri",
        )
    return {
        "outputs": outputs,
        "bindings": bindings,
        "bridge_env": "".join(
            f"export {key}={shlex.quote(item)}\n" for key, item in bindings.items()
        ),
        "selection": selection.record(),
        "declaration": before.decode("utf-8"),
    }
