"""Model empty-mapping stock consumption using real confined Unix peer identity."""

import json
import socket
import sys
from pathlib import Path

import batocera_gow.runtime.input.confinement as input_confinement
import batocera_gow.runtime.input.stock.hotkeys as input_stock_hotkeys


def main() -> None:
    """Consume only fixture marker events; never execute or synthesize commands."""
    input_confinement.confine_service(uid=1000, gid=1000, groups=[1000])
    path = Path(sys.argv[1]) / "completion-events"
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as events:
        events.settimeout(3)
        events.bind(str(path))
        try:
            sys.stdout.write("ready\n")
            sys.stdout.flush()
            for line in sys.stdin:
                route = json.loads(line)
                input_stock_hotkeys.__dict__["ROOT"] = Path(route["root"])
                completion = input_stock_hotkeys.connect_completion(route["route"])
                with completion.channel as channel:
                    sys.stdout.write("connected\n")
                    sys.stdout.flush()
                    token = int(events.recv(64))
                    assert token == completion.token
                    completion.acknowledge(token)
                    # Stay pinned until the root has received the ACK and closes
                    # this generation's connection after producer retirement.
                    assert channel.recv(64) == b""
        finally:
            path.unlink()


if __name__ == "__main__":
    main()
