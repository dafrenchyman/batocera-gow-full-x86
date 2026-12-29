#!/usr/bin/env bash
# Run local pytest with a retained transcript and JUnit report.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd -- "$root"

history="$root/output/test-runs"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
run_dir=$(umask 077; mkdir -p -- "$history" && mktemp -d -- "$history/$stamp-pytest.XXXXXX")
printf 'Test output: %s\n' "$run_dir"
export BATOCERA_GOW_TEST_DIAGNOSTICS="$run_dir/diagnostics/integration"
export BATOCERA_GOW_OUTPUT="$BATOCERA_GOW_TEST_DIAGNOSTICS"
uv run --frozen --no-sync pytest --junitxml="$run_dir/junit.xml" "$@" 2>&1 |
    tee -- "$run_dir/pytest.log"
