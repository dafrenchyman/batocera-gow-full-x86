"""Consumption files."""

import json
from dataclasses import (
    dataclass,
)
from pathlib import (
    Path,
)


@dataclass(frozen=True)
class ConsumptionFiles:
    """Own ordinary files standing in for generated settings and input nodes."""

    pad: Path
    final: Path
    status: Path
    profile: Path
    retroarch: Path
    duckstation: Path
    hotkeys: Path


def write_consumption_files(root: Path, backend: str, fault: str) -> ConsumptionFiles:
    """Write independent consumer inputs, corrupting only the selected contract."""
    files = ConsumptionFiles(
        root / "pad-event",
        root / "final-event",
        root / "transport.json",
        root / "es-input.cfg",
        root / "retroarch.cfg",
        root / "duckstation.ini",
        root / "hotkeygen.context",
    )
    files.pad.write_bytes(b"local synthetic pad")
    files.final.write_bytes(b"local synthetic keyboard")
    files.profile.write_text(
        "<inputList><inputConfig>"
        '<input name="b" type="button" id="0"/>'
        '<input name="a" type="button" id="1"/>'
        '<input name="start" type="button" id="7"/>'
        '<input name="select" type="button" id="6"/>'
        "</inputConfig></inputList>",
        encoding="utf-8",
    )
    write_retroarch_settings(files.retroarch, fault)
    write_duckstation_settings(files.duckstation, fault)
    exit_keys = ["KEY_ESC"] if backend == "libretro" else ["KEY_LEFTALT", "KEY_F4"]
    files.hotkeys.write_text(
        json.dumps(
            {
                "name": "retroarch" if backend == "libretro" else "duckstation",
                "keys": {"exit": ["KEY_Q"] if fault == "wrong-exit" else exit_keys},
            }
        ),
        encoding="utf-8",
    )
    return files


def write_retroarch_settings(path: Path, fault: str) -> None:
    """Materialize generated libretro bindings with one optional bad setting."""
    configuration = {
        "input_driver": "udev",
        "input_joypad_driver": "udev",
        "input_player1_b_btn": "0",
        "input_player1_a_btn": "1",
        "input_player1_start_btn": "7",
        "input_player1_select_btn": "6",
        "input_player1_up_btn": "h0up",
        "input_player1_l_x_minus_axis": "-0",
        "input_player1_joypad_index": "0",
    }
    changed = {
        "wrong-driver": ("input_driver", "sdl2"),
        "wrong-button": ("input_player1_start_btn", "6"),
        "wrong-hat": ("input_player1_up_btn", "4"),
        "wrong-axis": ("input_player1_l_x_minus_axis", "+0"),
        "wrong-player": ("input_player1_joypad_index", "1"),
    }.get(fault)
    if changed is not None:
        configuration[changed[0]] = changed[1]
    path.write_text(
        'private_unused_option = "private media filename"\n'
        + "\n".join(f'{key} = "{value}"' for key, value in configuration.items()),
        encoding="utf-8",
    )


def write_duckstation_settings(path: Path, fault: str) -> None:
    """Materialize standalone input and BIOS declarations for the consumer."""
    path.write_text(
        "[InputSources]\nSDL="
        + ("false" if fault == "wrong-driver" else "true")
        + "\nEvdev=false\nXInput=false\nRawInput=false\n"
        "[Pad1]\nType=DigitalController\nCross=SDL-0/A\nStart="
        + ("SDL-0/Back" if fault == "wrong-button" else "SDL-0/Start")
        + "\n[BIOS]\nSearchDirectory=/userdata/bios\nPathNTSCU="
        + ("wrong-bios.bin" if fault == "wrong-firmware" else "fixture-bios.bin")
        + "\nPathPAL=fixture-bios.bin\nPathNTSCJ=fixture-bios.bin\n",
        encoding="utf-8",
    )


def consumption_mapping(backend: str, fault: str) -> str:
    """Declare an SDL mapping independently of the probe's parsed evidence."""
    mapping = (
        "0123456789abcdef0123456789abcdef,Suite fixture,a:b0,b:b1,start:b7,"
        "back:b6,leftx:a0,lefty:a1,dpup:h0.1,"
    )
    if fault == "wrong-name":
        mapping = mapping.replace("Suite fixture", "private wrong name")
    elif backend == "duckstation" and fault == "wrong-hat":
        mapping = mapping.replace("dpup:h0.1", "dpup:h0.4")
    elif backend == "duckstation" and fault == "wrong-axis":
        mapping = mapping.replace("leftx:a0", "leftx:a2")
    if fault == "no-mapping":
        return ""
    if fault == "duplicate-mapping":
        return mapping + "\n" + mapping
    return mapping
