"""Call the owned application's public function only after dropping root forever."""

import json
import os
import runpy
import sys


def main() -> None:
    """Import as root, then execute as UID1000 without access to pytest evidence."""
    function = runpy.run_path("src/batocera_gow/application.py")["result"]
    os.setgroups([1000])
    os.setresgid(1000, 1000, 1000)
    os.setresuid(1000, 1000, 1000)
    denied = False
    try:
        os.setuid(0)
    except PermissionError:
        denied = True
    sys.stdout.write(
        json.dumps(
            {"result": function(), "uids": os.getresuid(), "restore_denied": denied}
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
