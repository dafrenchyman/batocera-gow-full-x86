#!/usr/bin/env bash
# Deliver one exact build to Wolf without registering or restarting it.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd -- "$root"
exec uv run --locked batocera-gow-native prepare-image --project-root "$root" "$@"
