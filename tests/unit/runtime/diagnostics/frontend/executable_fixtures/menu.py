"""Emit synthetic client readiness while retaining ordinary host credentials."""

import sys
import time


def main() -> None:
    """Keep a real owned process live so renderer text cannot hide its credentials."""
    context = sys.argv[1]
    sys.stdout.write(
        f'[GL] Found GL context: "{context}"\n'
        "[GL] Vendor: NVIDIA Corporation, Renderer: synthetic fixture\n"
    )
    sys.stdout.flush()
    time.sleep(60)


if __name__ == "__main__":
    main()
