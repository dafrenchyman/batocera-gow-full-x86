#!/usr/bin/env bash
# Build a standalone Windows probe, never a replacement Batocera image.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
if [[ $# -gt 1 ]]; then
    printf 'Usage: %s [new-output-directory]\n' "$0" >&2
    exit 64
fi
output=${1:-"$root/output/windows-sdl-probe/$(date -u +%Y%m%dT%H%M%S)-$$"}
if [[ -e "$output" ]]; then
    printf 'Refusing existing output: %s\n' "$output" >&2
    exit 1
fi
socket=${DOCKER_HOST:-unix:///var/run/docker.sock}
if [[ "$socket" != unix://* ]]; then
    printf 'This build requires a local Unix Docker socket.\n' >&2
    exit 1
fi
docker_command=(docker --host "$socket")
if ! "${docker_command[@]}" info >/dev/null 2>&1; then
    docker_command=(sudo -n docker --host "$socket")
    "${docker_command[@]}" info >/dev/null
fi
container=
cleanup() {
    if [[ -n "$container" ]]; then
        "${docker_command[@]}" rm "$container" >/dev/null
    fi
}
trap cleanup EXIT
"${docker_command[@]}" build --tag batocera-gow-windows-sdl-probe:artifacts \
    "$root/tests/assets/windows-sdl-probe"
container=$("${docker_command[@]}" create batocera-gow-windows-sdl-probe:artifacts)
mkdir -p -- "$(dirname -- "$output")"
(umask 077; mkdir -- "$output")
"${docker_command[@]}" cp "$container:/probe/." "$output/"
cp -- "$root/LICENSE" "$output/LICENSE"
(cd -- "$output" && sha256sum windows-sdl-probe.exe > SHA256SUMS)
printf 'Diagnostic artifacts: %s\n' "$output"
