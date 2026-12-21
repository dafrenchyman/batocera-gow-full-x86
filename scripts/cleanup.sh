#!/usr/bin/env bash
# Preview by default. The prepared environment is never synchronized here.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd -- "$root"
exec "$root/.venv/bin/python" -B -m batocera_gow.host.cleanup --project-root "$root" "$@"
