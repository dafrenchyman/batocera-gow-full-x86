#!/usr/bin/env bash
# Publish a verified image. The Publisher admits optional pinned stock-base routes.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd -- "$root"
exec uv run --locked batocera-gow-publish --project-root "$root" --github-auth "$@"
