"""Report a selected unsupported Docker writer through an actual CLI process."""

import json
import os
import sys
from pathlib import Path


def main() -> None:
    """Record controlled context and supply a rootless-daemon refusal input."""
    if sys.argv[1:] != ["info", "--format", "{{json .}}"]:
        message = "Unexpected fixture storage query"
        raise ValueError(message)
    Path("storage-query.json").write_text(
        json.dumps({"cwd": str(Path.cwd()), "docker_host": os.environ["DOCKER_HOST"]}),
        encoding="utf-8",
    )
    sys.stdout.write(json.dumps({"SecurityOptions": ["name=rootless"]}) + "\n")


if __name__ == "__main__":
    main()
