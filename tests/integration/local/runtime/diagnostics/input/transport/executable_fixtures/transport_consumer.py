"""Model the external SDL snapshot socket with real child identity and reaping.

This fixture supplies independent observations, not native input acceptance.
"""

import argparse
import json
import os
import select
import signal
import socket
import sys
import time
from pathlib import Path
from types import FrameType

from batocera_gow.runtime.input.process_pins import process_stat
from batocera_gow.runtime.input.shortcut.protocol import packet, send_packet


class Arguments(argparse.Namespace):
    """Use the same closed read-only consumer invocation boundary."""

    # Required parser options overwrite these initialized namespace fields.
    backend: str = ""
    channel: int = -1
    role: str | None = None


def backend_focused(marker: Path, backend: str, fault: str) -> bool:
    """Observe the retained peer's real process start before reporting focus."""
    focused = fault != "unfocused"
    owner = marker.with_name(backend + "-unfocus-while")
    if owner.exists():
        identity = json.loads(owner.read_text(encoding="ascii"))
        try:
            _, start = process_stat(identity["pid"])
            focused = start != identity["start"]
        except (FileNotFoundError, ProcessLookupError):
            focused = True
    return focused


def pixel_readback(color: list[int], fault: str) -> list[int]:
    """Apply only the requested readback fault to an independent pixel copy."""
    readback = list(color)
    if fault == "bad-readback":
        readback[0] += 4
    elif fault == "rgb-boundary":
        readback[0] += 3
        readback[1] -= 3
        readback[2] += 3
    elif fault == "alpha-not-255":
        readback[3] = 17
    return readback


def phase_actions(phase: str, backend: str, fault: str) -> list[str]:
    """Decode the external phase and apply the requested repeat transcript fault."""
    try:
        actions: list[str] = json.loads(phase)["actions"].get(backend, [])
    except json.JSONDecodeError:
        actions = ["press", "release"]
    if actions and fault == "repeat":
        actions = ["press", "press", "release"]
    if actions and fault == "duplicate":
        actions = ["press", "release", "press", "release"]
    elif actions and fault == "action":
        actions = ["release", "press"]
    return actions


def terminal_exit(marker: Path, role: str | None) -> int:
    """Model only the external process output/status boundary after TERM."""
    path = marker.with_name("terminal-exit")
    if not path.exists():
        return 0
    mode = path.read_text(encoding="ascii")
    if role != "foreground" and mode != "all-xio":
        return 0
    message = (
        'XIO:  fatal IO error 0 (Success) on X server ":0"\n'
        "      after 8 requests (8 known processed) with 0 events remaining.\n"
    )
    if mode == "retained-crlf":
        message = (
            'XIO:  fatal IO error 0 (Success) on X server ":0"\r\n'
            "      after 355 requests (355 known processed)"
            " with 0 events remaining.\r\n"
        )
    if mode == "foreign-display":
        message = message.replace('":0"', '":9"')
    if mode == "ambiguous":
        message += "unrelated consumer exception\n"
    if mode == "truncated":
        message = message[:-1]
    if mode == "bounded":
        message = "x" * (64 * 1024 + 1)
    if mode == "overflow":
        message = "x" * (8 * 1024 * 1024 + 1) + message
    if mode != "unexplained":
        sys.stderr.write(message)
    return 1


def main() -> int:
    """Reply to actual socket packets and exit normally when the owner sends TERM."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", required=True)
    parser.add_argument("--channel", type=int, required=True)
    parser.add_argument("--role", choices=("foreground", "cover"))
    args = Arguments()
    parser.parse_args(namespace=args)
    running = True

    def stop(_number: int, _frame: FrameType | None) -> None:
        nonlocal running
        exit_mode = Path(os.environ["TRANSPORT_FIXTURE_PHASE"]).with_name(
            "terminal-exit"
        )
        running = (
            exit_mode.exists() and exit_mode.read_text(encoding="ascii") == "forced"
        )

    signal.signal(signal.SIGTERM, stop)
    fault = os.environ.get("TRANSPORT_FIXTURE_FAULT", "none")
    marker = Path(os.environ["TRANSPORT_FIXTURE_PHASE"])
    events: list[dict[str, object]] = []
    previous_phase = ""
    role = args.role or args.backend
    window = 37 if role in ("wayland", "foreground") else 38
    color = (
        [26, 179, 51, 255] if role in ("wayland", "foreground") else [179, 26, 153, 255]
    )
    with socket.socket(fileno=args.channel) as channel:
        while running:
            if not select.select([channel], [], [], 0.01)[0]:
                continue
            if packet(channel) != {"command": "snapshot"}:
                return 2
            fault_path = marker.with_name("fault")
            if fault_path.exists():
                fault = fault_path.read_text(encoding="ascii")
            focused = backend_focused(marker, role, fault)
            journal = os.environ.get("TRANSPORT_FIXTURE_EVENTS")
            if journal is not None:
                observed = json.loads(Path(journal).read_text(encoding="utf-8"))
                events = [
                    {
                        "kind": "key",
                        "key": "SPACE",
                        "window_id": window,
                        "action": event["action"],
                        "repeat": False,
                        "focused": True,
                        "index": index,
                        "monotonic_ns": event["monotonic_ns"],
                        "server_ms": 101 + index,
                    }
                    for index, event in enumerate(
                        event for event in observed if event["role"] == role
                    )
                ]
            elif marker.exists():
                phase = marker.read_text(encoding="ascii")
                if phase != previous_phase:
                    previous_phase = phase
                    actions = phase_actions(phase, role, fault)
                    for action in actions:
                        index = len(events)
                        events.append(
                            {
                                "kind": "key",
                                "key": "SPACE",
                                "window_id": window,
                                "action": action,
                                "repeat": fault == "repeat"
                                and action == "press"
                                and index % 3 == 1,
                                "focused": focused,
                                "index": index,
                                "monotonic_ns": time.monotonic_ns(),
                                "server_ms": 101 + index,
                            }
                        )
            readback = pixel_readback(color, fault)
            send_packet(
                channel,
                {
                    "schema": 1,
                    "status": "ready",
                    **(
                        {
                            "role": args.role,
                            "producer_source": "gamescope-environment",
                            "display": os.environ.get("DISPLAY"),
                        }
                        if args.role is not None
                        else {}
                    ),
                    "pid": os.getpid(),
                    "start": process_stat(os.getpid())[1]
                    + (1 if fault == "stale-start" else 0),
                    "backend_actual": (
                        "x11" if args.backend == "wayland" else "wayland"
                    )
                    if fault == "wrong-backend"
                    else args.backend,
                    "window_id": window,
                    "events": events,
                    "focused": focused,
                    "space_held": (
                        bool(events) and events[-1]["action"] == "press"
                        if journal is not None
                        else fault == "stuck" and marker.exists()
                    ),
                    "producer": {
                        "width": 321 if fault == "bad-producer" else 320,
                        "height": 240,
                        "refresh": 60,
                    },
                    "window_dimensions": [
                        321 if fault == "bad-window-geometry" else 320,
                        240,
                    ],
                    "drawable_dimensions": [
                        320,
                        241 if fault == "bad-drawable-geometry" else 240,
                    ],
                    "gpu": {
                        "render": "/dev/dri/renderD128",
                        "devt": 226 * 256 + 128,
                        "opened": [226 * 256 + 128],
                    },
                    "gl": {
                        "vendor": "Fixture GPU vendor",
                        "renderer": "SwiftShader"
                        if fault == "software"
                        else "Fixture hardware renderer",
                        "version": "OpenGL ES 2 fixture",
                    },
                    "color_rgba": color,
                    "readback_rgba": readback,
                    "readback_gl_error": 1282 if fault == "gl-error" else 0,
                    "frames_submitted": 0
                    if fault == "no-frame"
                    else True
                    if fault == "boolean-frame"
                    else 1
                    if fault == "frame-regressed"
                    else 2,
                    "sampled_ns": time.monotonic_ns(),
                    "credentials": {
                        "uid": list(os.getresuid()),
                        "gid": list(os.getresgid()),
                        "groups": sorted(os.getgroups()),
                    },
                },
            )
    return terminal_exit(marker, args.role)


if __name__ == "__main__":
    raise SystemExit(main())
