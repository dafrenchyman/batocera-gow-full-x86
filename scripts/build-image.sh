#!/usr/bin/env bash
# Build an image without publishing or changing Wolf.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd -- "$root"
exec uv run --locked batocera-gow-build --project-root "$root" "$@"
