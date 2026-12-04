#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
set -eu
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
output=${1:-"$source_dir/parent-pointer.so"}
compiler=${CC:-cc}
# Only public source headers are vendored. Wayland/pixman SDKs come from the
# compiler environment; build-info records their actual versions, not stock's.
"$compiler" -shared -fPIC -O2 -Wall -Wextra -Werror \
    -I"$source_dir/include" $(pkg-config --cflags wayland-server pixman-1) \
    "$source_dir/parent-pointer.c" -ldl -o "$output"
{
    printf 'library=parent-pointer\npublic_headers=wlroots-0.20.2\n'
    printf 'compiler='; "$compiler" --version
    printf 'compiler_target='; "$compiler" -dumpmachine
    printf 'wayland_server_sdk='; pkg-config --modversion wayland-server
    printf 'pixman_sdk='; pkg-config --modversion pixman-1
    printf 'flags=-shared -fPIC -O2 -Wall -Wextra -Werror -ldl\n'
} > "$(dirname -- "$output")/build-info.txt"
