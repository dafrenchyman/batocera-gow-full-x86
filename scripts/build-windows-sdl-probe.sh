#!/usr/bin/env bash
# Export real Windows artifacts. --first-use-only packages Canary support alone.
set -euo pipefail
umask 077
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
# Ordinary packaging exports full observer and separate Canary first-use support.
# Install the complete export at /opt/gow-full-x86/windows-support, without binds.
docker_arguments=()
while [[ ${1:-} == --docker-arg ]]; do
    if [[ $# -lt 2 ]]; then
        printf '%s\n' 'Missing --docker-arg value' >&2
        exit 64
    fi
    docker_arguments+=("$2")
    shift 2
done
first_use_only=false
if [[ ${1:-} == --first-use-only ]]; then
    first_use_only=true
    shift
fi
if [[ $# -gt 1 || ${1:-} == --* ]]; then
    printf 'Usage: %s [--first-use-only] [new-output-directory]\n' "$0" >&2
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
if [[ ${#docker_arguments[@]} -gt 0 ]]; then
    docker_command=("${docker_arguments[@]}")
    "${docker_command[@]}" info >/dev/null
else
    docker_command=(docker --host "$socket")
    if ! "${docker_command[@]}" info >/dev/null 2>&1; then
        docker_command=(sudo -n docker --host "$socket")
        "${docker_command[@]}" info >/dev/null
    fi
fi
container=
cleanup() {
    if [[ -n "$container" ]]; then
        "${docker_command[@]}" rm "$container" >/dev/null
    fi
}
trap cleanup EXIT
target=()
tag=batocera-gow-windows-sdl-probe:artifacts
if "$first_use_only"; then
    target=(--target first-use-artifacts)
    tag=batocera-gow-xenia-first-use:artifacts
fi
"${docker_command[@]}" build "${target[@]}" --tag "$tag" \
    "$root/tests/assets/windows-sdl-probe"
container=$("${docker_command[@]}" create "$tag")
mkdir -p -- "$(dirname -- "$output")"
(umask 077; mkdir -- "$output")
# Extract as the invoking user even when the frozen Docker client uses sudo.
# Docker's direct local-copy destination otherwise inherits the root CLI owner.
"${docker_command[@]}" cp "$container:/probe/." - \
    | (umask 077; tar --extract --no-same-owner --no-same-permissions --directory "$output")
cp -- "$root/LICENSE" "$output/LICENSE"
# Keep all non-upstream build inputs beside the binary for direct compatibility
# comparison. The first-use target does not link SDL or need its source/license.
cp -- "$root/tests/assets/windows-sdl-probe/Dockerfile" "$output/Dockerfile"
cp -- "$root/scripts/build-windows-sdl-probe.sh" "$output/build-windows-sdl-probe.sh"
printf 'Diagnostic artifacts: %s\n' "$output"
