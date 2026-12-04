#!/usr/bin/env bash
# Export the Windows probe's editor context without changing either image build.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd -- "$root"
exec uv run --locked python -m scripts.setup_windows_sdl_probe_editor --project-root "$root" "$@"
