#!/bin/sh
# Compile the installed parent receiver with the declared builder SDK only.
set -eu
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
output=${1:-"$source_dir/native-receiver"}
compiler=${CC:-cc}
protocols=$(pkg-config --variable=pkgdatadir wayland-protocols)
for protocol in xdg-shell relative-pointer pointer-constraints; do
    case "$protocol" in
        xdg-shell) xml="$protocols/stable/xdg-shell/xdg-shell.xml" ;;
        *) xml="$protocols/unstable/$protocol/$protocol-unstable-v1.xml" ;;
    esac
    cp -- "$xml" "$source_dir/$protocol.xml"
    wayland-scanner client-header "$xml" "$source_dir/$protocol-client-protocol.h"
    wayland-scanner private-code "$xml" "$source_dir/$protocol-protocol.c"
done
cp -- /usr/share/doc/wayland-protocols/copyright "$source_dir/wayland-protocols-copyright.txt"
cp -- /usr/share/doc/libwayland-dev/copyright "$source_dir/wayland-client-copyright.txt"
cp -- "$source_dir/../LICENSE" "$source_dir/PROJECT-LICENSE"
"$compiler" -O2 -I"$source_dir" "$source_dir/receiver.c" \
    "$source_dir/xdg-shell-protocol.c" "$source_dir/relative-pointer-protocol.c" \
    "$source_dir/pointer-constraints-protocol.c" \
    $(pkg-config --cflags --libs wayland-client) -o "$output"
{
    printf 'artifact=native-receiver\ncompiler='
    "$compiler" --version
    printf 'compiler_target='
    "$compiler" -dumpmachine
    printf 'wayland_client_sdk='
    pkg-config --modversion wayland-client
    printf 'wayland_protocols='
    pkg-config --modversion wayland-protocols
} > "$source_dir/build-info.txt"
