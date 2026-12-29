"""Xemu consumption files."""

import json
import os
import subprocess
import sys
from dataclasses import (
    dataclass,
)
from pathlib import (
    Path,
)

from .consumption_files import ConsumptionFiles, consumption_mapping
from .resources import HELPERS


class XboxShortcutDeclaration:
    """Declare the expected Xbox shortcut without consulting observed settings."""

    def getHotkeysContext(self) -> dict[str, object]:  # noqa: N802  # Stock API.
        """Require the standalone Alt+F4 exit action."""
        return {"name": "xemu", "keys": {"exit": ["KEY_LEFTALT", "KEY_F4"]}}


class XboxGeneratorDeclaration:
    """Expose external generator metadata, not an emulator implementation."""

    def XemuGenerator(self) -> XboxShortcutDeclaration:  # noqa: N802  # Stock API.
        """Construct the independent expected exit declaration."""
        return XboxShortcutDeclaration()


@dataclass(frozen=True)
class XboxConsumptionFiles:
    """Own a generated TOML, selected disc and mmap input beside shared files."""

    inputs: ConsumptionFiles
    config: Path
    disc: Path
    library: Path


def write_xbox_settings(path: Path, disc: Path, fault: str) -> None:
    """Declare ordinary stock routes, with one independently chosen fault."""
    routes = {
        "flashrom_path": "/userdata/bios/Complex_4627.bin",
        "bootrom_path": "/userdata/bios/mcpx_1.0.bin",
        "hdd_path": "/userdata/saves/xbox/xbox_hdd.qcow2",
        "eeprom_path": "/userdata/saves/xbox/xemu_eeprom.bin",
    }
    if fault in routes:
        routes[fault] = "/private/unapproved-state"
    port = (
        "11111111111111111111111111111111"
        if fault == "wrong-port"
        # pragma: allowlist nextline secret
        else "0123456789abcdef0123456789abcdef"
    )
    dvd: str | int = str(disc)
    if fault == "missing-disc":
        dvd = 42
    elif fault == "wrong-disc":
        dvd = str(disc.with_name("private-other.iso"))
    path.write_text(
        "[sys.files]\n"
        + "\n".join(f"{key} = {json.dumps(value)}" for key, value in routes.items())
        + f"\ndvd_path = {json.dumps(dvd)}\n[input.bindings]\n"
        + f"port1 = {json.dumps(port)}\n",
        encoding="utf-8",
    )


def xbox_mapping(fault: str) -> str:
    """Supply an effective mapping whose buttons remain independent of XML."""
    mapping = consumption_mapping("xemu", fault)
    if fault == "observed-guid":
        mapping += "\n" + mapping.replace(
            # pragma: allowlist nextline secret
            "0123456789abcdef0123456789abcdef",
            "11111111111111111111111111111111",
        )
    changed = {
        "wrong-button": ("start:b7", "start:b6"),
        "wrong-axis": ("lefty:a1", "lefty:a2"),
        "wrong-hat": ("dpup:h0.1", "dpup:h0.4"),
    }.get(fault)
    return mapping if changed is None else mapping.replace(*changed)


def xbox_consumer_child(
    files: XboxConsumptionFiles, fault: str
) -> subprocess.Popen[bytes]:
    """Start an owned child with real open files, memory mapping and environment."""
    opened = (
        [files.inputs.final]
        if fault == "pad-unopened"
        else [files.inputs.pad, files.inputs.final]
    )
    mapped = files.library
    if fault == "different-library":
        mapped = mapped.with_name("other-library")
        mapped.write_bytes(files.library.read_bytes())
    return subprocess.Popen(  # noqa: S603  # Fixed local child and owned files.
        [
            sys.executable,
            "-I",
            "-S",
            str(HELPERS / "xbox_consumer.py"),
            str(mapped),
            fault,
            *(str(path) for path in opened),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={
            **os.environ,
            "SDL_GAMECONTROLLERCONFIG": xbox_mapping(fault),
            "XDG_CONFIG_HOME": (
                "/private/wrong-config"
                if fault == "wrong-home"
                else "/userdata/system/configs"
            ),
            "LC_NUMERIC": "de_DE" if fault == "wrong-locale" else "C",
            # pragma: allowlist nextline secret
            "PRIVATE_UNRELATED_SECRET": "private process environment detail",
        },
    )
