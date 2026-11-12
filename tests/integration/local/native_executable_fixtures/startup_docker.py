#!/usr/bin/env -S python3 -S
"""Provide selected Docker startup observations without a daemon or site hooks."""

import json
import os
import sys
from pathlib import Path


# Preserve the complete ordered Docker transcript.
def main() -> None:  # noqa: C901, PLR0912
    """Emit only the selected transcript, including private and oversized data."""
    model = json.loads(
        Path(os.environ["STARTUP_DOCKER_STATE"]).read_text(encoding="utf-8")
    )
    action, *args = sys.argv[1:]
    expected = model["container"]["Id"]
    finding = model["finding"]
    # pragma: allowlist nextline secret
    secret = "synthetic-private-startup-marker"  # noqa: S105  # Privacy-test marker.
    if action == "ps":
        if args != ["-aq", "--no-trunc", "--filter", "id=" + expected]:
            raise SystemExit(2)
        if finding == "unknown-container":
            sys.stdout.write(secret + "\n")
            raise SystemExit(1)
        if finding != "absent":
            sys.stdout.write(expected + "\n")
    elif action == "inspect":
        if args != [expected]:
            raise SystemExit(2)
        sys.stdout.write(json.dumps([model["container"]]) + "\n")
    elif action == "top":
        if args != [expected, "-eo", "pid,ppid,uid,args"]:
            raise SystemExit(2)
        sys.stdout.write("PID PPID UID COMMAND" + "\n")
        sys.stdout.write(
            "4100 4000 0 python3 /opt/gow-full-x86/input_transport.py -- "
            + secret
            + "\n"
        )
        sys.stdout.write(
            "4107 4100 1000 python3 /opt/gow-full-x86/input_worker.py " + secret + "\n"
        )
        sys.stdout.write(
            "4108 4100 1000 python3 /opt/gow-full-x86/runtime.py session "
            + secret
            + "\n"
        )
        sys.stdout.write(
            "4150 4108 1000 /nix/store/fixture/bin/Xwayland :0 " + secret + "\n"
        )
        sys.stdout.write("4160 4108 1000 /private/" + secret + "\n")
    elif action == "logs":
        if args != ["--tail", "64", expected]:
            raise SystemExit(2)
        if finding == "oversize":
            try:
                sys.stdout.write(secret + "x" * 100000)
                sys.stdout.write(
                    "\ngow-full-x86: Wolf session Pulse server, "
                    "sink and source are required\n"
                )
            except BrokenPipeError:
                pass
        elif finding == "many-lines":
            sys.stdout.write(("RuntimeError: " + secret + "\n") * 64)
            sys.stdout.write(
                "gow-full-x86: Wolf session Pulse server, "
                "sink and source are required\n"
            )
        else:
            sys.stdout.write("RuntimeError: " + secret + "\n")
            if finding == "audio":
                sys.stdout.write(
                    "gow-full-x86: Wolf session Pulse server, "
                    "sink and source are required" + "\n"
                )
            elif finding == "lookalike":
                sys.stdout.write(
                    "gow-full-x86: Wolf session Pulse server, "
                    "sink and source are required " + secret + "\n"
                )
    else:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
