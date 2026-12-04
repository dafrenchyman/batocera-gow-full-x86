# Source access for Batocera 44/v3

This guide covers the published Batocera44 x86-64-v3/stock-LabWC image,
build `2e989c66fbe74d0c8a4310c89adbd660`, immutable tag
`batocera-v44-v3-build-2e989c66fbe74d0c8a4310c89adbd660`.

## Official Batocera source

The image preserves the official
[`batocera-zen3-x86-64-v3-44-20261116.img.gz`](https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/last/batocera-zen3-x86-64-v3-44-20261116.img.gz)
payload and notices without patching them.

Obtain the [release source tree](https://github.com/batocera-linux/batocera.linux/tree/1d988bbdedc1d99609891b666badcd5bf18c6e64)
and its [pinned Buildroot submodule](https://github.com/batocera-linux/buildroot/tree/5054e58c3592fc8147335bd3f48a52cba5ebd9f4):

```sh
git clone https://github.com/batocera-linux/batocera.linux.git
cd batocera.linux
git checkout 1d988bbdedc1d99609891b666badcd5bf18c6e64
git submodule update --init --recursive
make zen3-source
```

`zen3-source` downloads package sources; it does not build an image.
Follow the [official compilation guide](https://wiki.batocera.org/compile_batocera.linux)
for the build environment. The official binary's exact build revision remains
unknown; this source reference is not a claim of bit-identical reproduction.

## Project additions

The exact image includes its Python source under
`/opt/gow-full-x86/batocera_gow/runtime`, with launchers and scripts under
`/opt/gow-full-x86`. Use these installed sources for this worktree build,
not an assumption that today's public `main` is identical.

The native input library's source, headers, licenses and build/replacement
instructions are included under `/opt/gow-full-x86/native-parent-input`.
See its [build instructions](build-assets/native-parent-input/BUILDING) and
[notice](build-assets/native-parent-input/NOTICE). Existing project code is
LGPL-3.0-only; this library and its build script are LGPL-2.1-or-later,
and vendored headers retain their MIT notices.

## Nix dependencies

The [release's bridge definition](https://github.com/dafrenchyman/batocera-gow-full-x86/blob/96626b5af3b3745c577fcffe9c87587e7992c116/build-assets/bridge.nix)
selects `util-linux` and its runtime dependencies from
[nixpkgs revision `1f607aa79b6356ed45d3cd3c8079c196e79efa2c`](https://github.com/NixOS/nixpkgs/tree/1f607aa79b6356ed45d3cd3c8079c196e79efa2c).
The additional legacy Xwayland/xauth/Mesa packages are not added to this image.

The [published release source record](https://github.com/dafrenchyman/batocera-gow-full-x86/blob/aef041e5959cfc6cabd5f4f3d0e5b289e28956fa/SOURCE.md#added-nix-runtime-closure)
retains dependency source downloads, patches, pinned recipes, actual build
configuration and bootstrap/provenance limits. Use it with the
[complete pinned nixpkgs tree](https://github.com/NixOS/nixpkgs/archive/1f607aa79b6356ed45d3cd3c8079c196e79efa2c.tar.gz),
including recipe imports and shared build scripts, rather than package names
or upstream tarballs alone.

## Availability and licenses

Sources are available separately from the binary at no additional charge.
Third-party licenses and notices still apply. This guide is not a new written
source offer or a guarantee of license compliance, source availability or
bit-identical rebuilding. No full source collection or rebuild was performed.
Report unavailable sources through the
[issue tracker](https://github.com/dafrenchyman/batocera-gow-full-x86/issues)
so the distributor can address access.
