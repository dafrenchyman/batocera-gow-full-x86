"""Report actual confinement after the original private child exec."""

import json
import os
import sys
from pathlib import Path


def main() -> None:
    """Observe numeric identities and capsets without acquiring new authority."""
    fields = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text().splitlines()
        if ":" in line
    )
    denied = False
    try:
        os.setuid(0)
    except PermissionError:
        denied = True
    value = {
        "uids": list(os.getresuid()),
        "gids": list(os.getresgid()),
        "groups": os.getgroups(),
        "caps": {
            key: int(fields[key], 16)
            for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
        },
        "nnp": int(fields["NoNewPrivs"]),
        "root_restore_denied": denied,
    }
    sys.stdout.write(json.dumps(value) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
