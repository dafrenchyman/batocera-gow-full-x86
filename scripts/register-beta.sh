#!/usr/bin/env bash
# Register an already resident image through the guarded beta-template operation.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd -- "$root"
exec uv run --locked batocera-gow-remote --project-root "$root" --local --register-copy "$@"
