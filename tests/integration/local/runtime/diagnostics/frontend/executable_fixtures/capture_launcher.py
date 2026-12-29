"""Supply selected capture results at the configured runtime launcher seam."""

import json
import os
import sys
import time


def main() -> int:
    """Emit one configured response, failure, or deliberately stalled capture."""
    mode = os.environ["FIXTURE_CAPTURE_MODE"]
    if mode == "timeout":
        time.sleep(60)
    if mode == "failure":
        sys.stderr.write("private-native-detail")
        return 7
    if mode == "pair":
        assert sys.argv[1] == "capture-failure"
        assert sys.argv[3:] == ["123", "456", "77"]
        sys.stdout.write(json.dumps({"status": "partial", "stage": "selected"}) + "\n")
        return 0
    if mode == "malformed":
        sys.stdout.write("not json" + "\n")
    elif mode == "array":
        sys.stdout.write("[]" + "\n")
    else:
        sys.stdout.write(
            json.dumps({"path": "fixture.png", "width": 2, "height": 1}) + "\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
