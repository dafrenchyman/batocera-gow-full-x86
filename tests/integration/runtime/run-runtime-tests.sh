#!/bin/sh
# Run mounted fixture and ordinary host checks from the selected project.
set -eu
ROOT=${BATOCERA_GOW_PROJECT_ROOT:-$PWD}
exec uv run --frozen --no-sync --project "$ROOT" python \
    "$ROOT/tests/integration/runtime/run_runtime_tests.py" --project-root "$ROOT" "$@"
