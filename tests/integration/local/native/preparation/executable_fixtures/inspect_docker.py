"""Record Docker's inspection request and report that no image is available."""

import json
import sys
from pathlib import Path


def main() -> None:
    """Keep the receipt path separate from the observed Docker arguments."""
    Path(sys.argv[1]).write_text(json.dumps(sys.argv[2:]), encoding="utf-8")
    sys.stdout.write("[]\n")


if __name__ == "__main__":
    main()
