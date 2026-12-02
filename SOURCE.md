# Source access for Batocera 44/v3

These directions accompany `ghcr.io/dafrenchyman/batocera-gow-full-x86`, build
`2e989c66fbe74d0c8a4310c89adbd660`, immutable tag
`batocera-v44-v3-build-2e989c66fbe74d0c8a4310c89adbd660`.
Its Docker image/config identity is
`sha256:f58012b517efb2a5e7e4a4d271689d2d7b7a49d3d448450884c9c911fac35410`.
That is not an OCI registry manifest digest. Release aliases are mutable.
The selected configuration is Batocera 44, x86-64-v3, stock LabWC.

Source downloads below are available independently of the binary at no additional
charge. Use the complete source trees, patches and build scripts, not just package
names or this document. Third-party licenses and notices remain applicable. This
is source-access guidance, not universal license clearance, a new source offer or
a license grant. The distributor remains responsible for applicable source access
and availability when distributing the binary.

## Unchanged official Batocera payload

The official input is
[`batocera-zen3-x86-64-v3-44-20261116.img.gz`](https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/last/batocera-zen3-x86-64-v3-44-20261116.img.gz),
compressed SHA256 `6392fdd5f554113afdd96d81082f986dcc52272132cc0b33de1bac731d5e5106`.
The project preserves its complete stock payload and notices without patching it.

Obtain the [official release source tree](https://github.com/batocera-linux/batocera.linux/tree/1d988bbdedc1d99609891b666badcd5bf18c6e64)
or its [complete archive](https://github.com/batocera-linux/batocera.linux/archive/1d988bbdedc1d99609891b666badcd5bf18c6e64.tar.gz).
It contains package recipes, in-tree patches, platform configuration and build
scripts. Also obtain the [Buildroot submodule](https://github.com/batocera-linux/buildroot/tree/5054e58c3592fc8147335bd3f48a52cba5ebd9f4)
at `5054e58c3592fc8147335bd3f48a52cba5ebd9f4`.
A Git checkout initializes that submodule through the tree's `.gitmodules`.
An archive alone does not include submodule contents.

```sh
git clone https://github.com/batocera-linux/batocera.linux.git
cd batocera.linux
git checkout 1d988bbdedc1d99609891b666badcd5bf18c6e64
git submodule update --init --recursive
make zen3-source
```

The last command is the official Makefile's source-download target for
`configs/batocera-zen3.board`, not an instruction to build an image. Follow the
[official compilation guide](https://wiki.batocera.org/compile_batocera.linux)
for its supported build environment and subsequent rebuild steps. Source
collection and a full rebuild can require substantial disk/network resources.
They have not been run as part of publishing this guide.

The currently observed `batocera-44` tag points to
`a3638a92778e8c4a7d2e69fc329ca77e6c901e90`.
Its [one-commit difference](https://github.com/batocera-linux/batocera.linux/compare/1d988bbdedc1d99609891b666badcd5bf18c6e64...a3638a92778e8c4a7d2e69fc329ca77e6c901e90)
changes only the Qualcomm sdm845 `S05user` script, not the selected zen3 board.
Neither commit is asserted to be the official binary's build revision.
That revision remains unknown, recorded as `upstream_revision: null`.
The release-source/rebuild route is not proof of bit-identical reproduction.

## Project additions supplied inside the image

The preferred Python source is installed under
`/opt/gow-full-x86/batocera_gow/runtime`. Thin launchers and shared scripts live
under `/opt/gow-full-x86`; they are source, not a host virtual environment.
Existing project code remains LGPL-3.0-only, with its license installed there.
The exact worktree build does not claim to equal the current public `main`.
Use the source installed in this exact image for its project additions.

`/opt/gow-full-x86/native-parent-input` supplies `parent-pointer.c`, `build.sh`,
`BUILDING`, `README.md`, `NOTICE`, `COPYING.GPL-2.0`, `COPYING.LGPL-2.1`,
`COPYING.wlroots` and all sixteen public headers under `include/wlr`.
Follow `BUILDING` for compilation and library replacement. The library and build
script are LGPL-2.1-or-later; the vendored headers retain their upstream MIT
notices. This narrow library license does not relicense Batocera or the rest of
the project. Installed-byte checks covered all 25 selected project/library
source and legal files. No private games, BIOS or user data are source inputs
for these additions.

## Added Nix runtime closure

The [public bridge definition](https://github.com/dafrenchyman/batocera-gow-full-x86/blob/96626b5af3b3745c577fcffe9c87587e7992c116/build-assets/bridge.nix)
imports nixpkgs at `1f607aa79b6356ed45d3cd3c8079c196e79efa2c` for
`x86_64-linux`. This exact image's stock-LabWC packaging selects only
`util-linux`. The public expression also lists Xwayland/xauth/Mesa; those
additional legacy display packages are not added to this image.
The selected root is
`/nix/store/0bmapmnznzaxgx76jhzbznhlwq738g03-util-linux-2.42.3-bin`.
Its runtime closure has 31 paths, 24 package derivations and 22 distinct upstream
source trees, totaling 104,480,752 recorded bytes.

Download the [whole pinned nixpkgs tree](https://github.com/NixOS/nixpkgs/archive/1f607aa79b6356ed45d3cd3c8079c196e79efa2c.tar.gz).
It supplies the preferred editable recipes, local patches, substitutions,
configure/install hooks and shared builder scripts. The links below refer to
that exact tree, not today's nixpkgs defaults. The upstream downloads and the
whole tree together provide the source route. Keep the recipes' fixed-output
hash checks when fetching sources or normalized patches.

### Upstream source downloads and recipes

| Runtime package source               | Existing public upstream download                                                                                                                                     | Pinned preferred recipe                                                                                                                                                                      | Applied patches |
| ------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------: |
| GCC and xgcc15.3.0 runtime libraries | [gcc-15.3.0.tar.xz](https://mirror.koddos.net/gcc/releases/gcc-15.3.0/gcc-15.3.0.tar.xz)                                                                              | [pkgs/development/compilers/gcc/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/compilers/gcc/default.nix)                      |               6 |
| libunistring1.4.2                    | [libunistring-1.4.2.tar.gz](https://ftpmirror.gnu.org/libunistring/libunistring-1.4.2.tar.gz)                                                                         | [pkgs/development/libraries/libunistring/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/libunistring/default.nix)    |               0 |
| libidn2 2.3.8                        | [libidn2-2.3.8.tar.gz](https://ftp.gnu.org/gnu/libidn/libidn2-2.3.8.tar.gz)                                                                                           | [pkgs/development/libraries/libidn2/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/libidn2/default.nix)              |               0 |
| glibc2.42-100, library and bin       | [glibc-2.42.tar.xz](https://ftpmirror.gnu.org/glibc/glibc-2.42.tar.xz)                                                                                                | [pkgs/development/libraries/glibc/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/default.nix) and `common.nix` |              11 |
| zlib1.3.2                            | [zlib-1.3.2.tar.gz](https://github.com/madler/zlib/releases/download/v1.3.2/zlib-1.3.2.tar.gz)                                                                        | [pkgs/development/libraries/zlib/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/zlib/default.nix)                    |               1 |
| SQLite3.51.2                         | [sqlite-src-3510200.zip](https://sqlite.org/2026/sqlite-src-3510200.zip)                                                                                              | [pkgs/development/libraries/sqlite/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/sqlite/default.nix)                |               0 |
| libxcrypt4.5.2                       | [libxcrypt-4.5.2.tar.xz](https://github.com/besser82/libxcrypt/releases/download/v4.5.2/libxcrypt-4.5.2.tar.xz)                                                       | [pkgs/development/libraries/libxcrypt/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/libxcrypt/default.nix)          |               1 |
| util-linux2.42.3 and minimal login   | [util-linux-2.42.3.tar.xz](https://cdn.kernel.org/pub/linux/utils/util-linux/v2.42/util-linux-2.42.3.tar.xz)                                                          | [pkgs/by-name/ut/util-linux/package.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/ut/util-linux/package.nix)                              |               3 |
| systemd-minimal-libs260.5            | [v260.5 source](https://github.com/systemd/systemd/archive/v260.5.tar.gz)                                                                                             | [pkgs/os-specific/linux/systemd/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/os-specific/linux/systemd/default.nix)                      |               6 |
| libcap-ng0.9.3                       | [v0.9.3 source](https://github.com/stevegrubb/libcap-ng/archive/refs/tags/v0.9.3.tar.gz)                                                                              | [pkgs/by-name/li/libcap_ng/package.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/li/libcap_ng/package.nix)                                |               0 |
| audit4.2.1 library                   | [v4.2.1 source](https://github.com/linux-audit/audit-userspace/archive/refs/tags/v4.2.1.tar.gz)                                                                       | [pkgs/by-name/au/audit/package.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/au/audit/package.nix)                                        |               0 |
| Berkeley DB4.8.30                    | [db-4.8.30.tar.gz](https://download.oracle.com/berkeley-db/db-4.8.30.tar.gz)                                                                                          | [pkgs/development/libraries/db/db-4.8.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/db/db-4.8.nix) and `generic.nix`        |               4 |
| Linux-PAM1.7.2                       | [v1.7.2 source](https://github.com/linux-pam/linux-pam/archive/refs/tags/v1.7.2.tar.gz)                                                                               | [pkgs/by-name/li/linux-pam/package.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/li/linux-pam/package.nix)                                |               1 |
| tcb1.2                               | [070cf4aa784de13c52788ac22ff611d7cbca0854 source](https://github.com/openwall/tcb/archive/070cf4aa784de13c52788ac22ff611d7cbca0854.tar.gz)                            | [pkgs/by-name/tc/tcb/package.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/tc/tcb/package.nix)                                            |               1 |
| libmd1.1.0                           | [libmd-1.1.0.tar.xz](https://archive.hadrons.org/software/libmd/libmd-1.1.0.tar.xz), [alternate](https://libbsd.freedesktop.org/releases/libmd-1.1.0.tar.xz)          | [pkgs/by-name/li/libmd/package.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/li/libmd/package.nix)                                        |               0 |
| libbsd0.12.2                         | [libbsd-0.12.2.tar.xz](https://libbsd.freedesktop.org/releases/libbsd-0.12.2.tar.xz)                                                                                  | [pkgs/by-name/li/libbsd/package.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/li/libbsd/package.nix)                                      |               1 |
| shadow4.19.4                         | [4.19.4 source](https://github.com/shadow-maint/shadow/archive/refs/tags/4.19.4.tar.gz)                                                                               | [pkgs/by-name/sh/shadow/package.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/sh/shadow/package.nix)                                      |               3 |
| ACL2.4.0                             | [acl-2.4.0.tar.gz](https://download.savannah.gnu.org/releases/acl/acl-2.4.0.tar.gz)                                                                                   | [pkgs/development/libraries/acl/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/acl/default.nix)                      |               0 |
| GMP with C++6.3.0                    | [gmp-6.3.0.tar.bz2](https://ftpmirror.gnu.org/gmp/gmp-6.3.0.tar.bz2)                                                                                                  | [pkgs/development/libraries/gmp/6.x.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/gmp/6.x.nix)                              |               0 |
| attr2.6.0                            | [attr-2.6.0.tar.gz](https://download.savannah.gnu.org/releases/attr/attr-2.6.0.tar.gz)                                                                                | [pkgs/development/libraries/attr/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/attr/default.nix)                    |               0 |
| coreutils9.11                        | [coreutils-9.11.tar.xz](https://ftpmirror.gnu.org/coreutils/coreutils-9.11.tar.xz)                                                                                    | [pkgs/tools/misc/coreutils/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/tools/misc/coreutils/default.nix)                                |               2 |
| ncurses6.6                           | [ncurses-6.6.tar.gz](https://invisible-island.net/archives/ncurses/ncurses-6.6.tar.gz), [alternate](https://invisible-mirror.net/archives/ncurses/ncurses-6.6.tar.gz) | [pkgs/development/libraries/ncurses/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/ncurses/default.nix)              |               0 |

These are actual runtime dependencies, including permissive components. GCC
entries are runtime libraries, not a shipped compiler. Build-only tools and
unrelated host/Wolf dependencies are not an extra distributed closure.

### Applied patches

All 38 in-tree patch inputs are in the pinned tree:

- [pkgs/by-name/li/libbsd/darwin-enable-strtonum.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/li/libbsd/darwin-enable-strtonum.patch)
- [pkgs/by-name/sh/shadow/fix-install-with-tcb.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/sh/shadow/fix-install-with-tcb.patch)
- [pkgs/by-name/sh/shadow/keep-path.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/sh/shadow/keep-path.patch)
- [pkgs/by-name/sh/shadow/respect-xml-catalog-files-var.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/sh/shadow/respect-xml-catalog-files-var.patch)
- [pkgs/by-name/tc/tcb/fix-makefiles.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/tc/tcb/fix-makefiles.patch)
- [pkgs/by-name/ut/util-linux/CVE-2026-78408.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/ut/util-linux/CVE-2026-78408.patch)
- [pkgs/by-name/ut/util-linux/libmount-build-fix.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/ut/util-linux/libmount-build-fix.patch)
- [pkgs/by-name/ut/util-linux/rtcwake-search-PATH-for-shutdown.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/ut/util-linux/rtcwake-search-PATH-for-shutdown.patch)
- [pkgs/development/compilers/gcc/patches/13/mangle-NIX_STORE-in-**FILE**.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/compilers/gcc/patches/13/mangle-NIX_STORE-in-__FILE__.patch)
- [pkgs/development/compilers/gcc/patches/13/no-sys-dirs-riscv.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/compilers/gcc/patches/13/no-sys-dirs-riscv.patch)
- [pkgs/development/compilers/gcc/patches/c++tools-dont-check-enable-default-pie.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/compilers/gcc/patches/c++tools-dont-check-enable-default-pie.patch)
- [pkgs/development/compilers/gcc/patches/cfi_startproc-reorder-label-14-1.diff](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/compilers/gcc/patches/cfi_startproc-reorder-label-14-1.diff)
- [pkgs/development/compilers/gcc/patches/gcc-12-no-sys-dirs.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/compilers/gcc/patches/gcc-12-no-sys-dirs.patch)
- [pkgs/development/compilers/gcc/patches/ppc-musl.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/compilers/gcc/patches/ppc-musl.patch)
- [pkgs/development/libraries/db/CVE-2017-10140-4.8-cwd-db_config.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/db/CVE-2017-10140-4.8-cwd-db_config.patch)
- [pkgs/development/libraries/db/clang-4.8.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/db/clang-4.8.patch)
- [pkgs/development/libraries/db/darwin-mutexes-4.8.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/db/darwin-mutexes-4.8.patch)
- [pkgs/development/libraries/glibc/0001-Revert-Remove-all-usage-of-BASH-or-BASH-in-installed.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/0001-Revert-Remove-all-usage-of-BASH-or-BASH-in-installed.patch)
- [pkgs/development/libraries/glibc/0001-localedata-allow-reproducible-parallel-install-of-lo.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/0001-localedata-allow-reproducible-parallel-install-of-lo.patch)
- [pkgs/development/libraries/glibc/0002-Makeconfig-make-inst_complocaledir-overridable.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/0002-Makeconfig-make-inst_complocaledir-overridable.patch)
- [pkgs/development/libraries/glibc/2.42-master.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/2.42-master.patch)
- [pkgs/development/libraries/glibc/dont-use-system-ld-so-cache.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/dont-use-system-ld-so-cache.patch)
- [pkgs/development/libraries/glibc/dont-use-system-ld-so-preload.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/dont-use-system-ld-so-preload.patch)
- [pkgs/development/libraries/glibc/fix-x64-abi.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/fix-x64-abi.patch)
- [pkgs/development/libraries/glibc/fix_path_attribute_in_getconf.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/fix_path_attribute_in_getconf.patch)
- [pkgs/development/libraries/glibc/nix-locale-archive.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/nix-locale-archive.patch)
- [pkgs/development/libraries/glibc/nix-nss-open-files.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/nix-nss-open-files.patch)
- [pkgs/development/libraries/glibc/reenable_DT_HASH.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/reenable_DT_HASH.patch)
- [pkgs/development/libraries/libxcrypt/fix-symver-on-non-elf.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/libxcrypt/fix-symver-on-non-elf.patch)
- [pkgs/development/libraries/zlib/export-variable.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/zlib/export-variable.patch)
- [pkgs/os-specific/linux/systemd/0001-Don-t-try-to-unmount-nix-or-nix-store.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/os-specific/linux/systemd/0001-Don-t-try-to-unmount-nix-or-nix-store.patch)
- [pkgs/os-specific/linux/systemd/0002-Change-usr-share-zoneinfo-to-etc-zoneinfo.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/os-specific/linux/systemd/0002-Change-usr-share-zoneinfo-to-etc-zoneinfo.patch)
- [pkgs/os-specific/linux/systemd/0003-add-rootprefix-to-lookup-dir-paths.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/os-specific/linux/systemd/0003-add-rootprefix-to-lookup-dir-paths.patch)
- [pkgs/os-specific/linux/systemd/0004-path-util.h-add-placeholder-for-DEFAULT_PATH_NORMAL.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/os-specific/linux/systemd/0004-path-util.h-add-placeholder-for-DEFAULT_PATH_NORMAL.patch)
- [pkgs/os-specific/linux/systemd/0005-core-don-t-taint-on-unmerged-usr.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/os-specific/linux/systemd/0005-core-don-t-taint-on-unmerged-usr.patch)
- [pkgs/os-specific/linux/systemd/0006-timesyncd-disable-NSCD-when-DNSSEC-validation-is-dis.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/os-specific/linux/systemd/0006-timesyncd-disable-NSCD-when-DNSSEC-validation-is-dis.patch)
- [pkgs/tools/misc/coreutils/CVE-2026-56391.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/tools/misc/coreutils/CVE-2026-56391.patch)
- [pkgs/tools/misc/coreutils/CVE-2026-56392.patch](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/tools/misc/coreutils/CVE-2026-56392.patch)

The other two applied patches are fetched by the pinned recipes:

- Berkeley DB `gcc15.patch`: [Gentoo pinned patch](https://gitweb.gentoo.org/repo/gentoo.git/plain/sys-libs/db/files/db-4.8.30-tls-configure.patch?id=1ae36006c79ef705252f5f7009e79f6add7dc353).
- Linux-PAM `secure-opendir-fix-error-handling.patch`: [upstream commit patch](https://github.com/linux-pam/linux-pam/commit/dd62bac17221911106de165607c6925ea54b18d1.patch?full_index=1).

Use the recipes' `fetchpatch` normalization and recorded expected hashes, not an
assumption that raw patch bytes equal normalized Nix inputs. glibc's `-100`
suffix includes `2.42-master.patch` and ten other patches. It is not plain,
unmodified glibc 2.42. The util-linux tarball alone omits its three patches and
shell substitutions.

### Preferred shared build scripts and actual variants

- [pkgs/build-support/fetchurl/mirrors.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/build-support/fetchurl/mirrors.nix)
- [pkgs/build-support/setup-hooks/separate-debug-info.sh](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/build-support/setup-hooks/separate-debug-info.sh)
- [pkgs/development/compilers/gcc/common/builder.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/compilers/gcc/common/builder.nix)
- [pkgs/development/compilers/gcc/common/libgcc-buildstuff.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/compilers/gcc/common/libgcc-buildstuff.nix)
- [pkgs/development/compilers/gcc/patches/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/compilers/gcc/patches/default.nix)
- [pkgs/development/compilers/gcc/versions.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/compilers/gcc/versions.nix)
- [pkgs/development/libraries/db/db-4.8.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/db/db-4.8.nix)
- [pkgs/development/libraries/glibc/common.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/common.nix)
- [pkgs/development/libraries/glibc/info.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/development/libraries/glibc/info.nix)
- [pkgs/stdenv/generic/default-builder.sh](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/stdenv/generic/default-builder.sh)
- [pkgs/stdenv/generic/source-stdenv.sh](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/stdenv/generic/source-stdenv.sh)
- [pkgs/stdenv/linux/default.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/stdenv/linux/default.nix)
- [pkgs/top-level/all-packages.nix](https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/top-level/all-packages.nix)

These include the generic builder and stdenv shell, split-debug hook, GCC
builder/libgcc logic/versions/patch selection, glibc common/info expressions,
DB 4.8 settings, top-level aliases and fetchurl mirror configuration. Read the
whole recipe and its imports, not just the `src` line. For example, `systemdLibs`
is `systemdMinimal` with `buildLibsOnly = true`.

The actual configured variants below use the recorded runtime package inputs.
Paths in flags are rendered as `$package-output` or `$output-placeholder` names
for readability, not exported host paths or directly executable shell. Full
substitution and install programs are in the linked preferred recipes.

#### xgcc-15.3.0

```text
configureFlags = --with-gmp-include=$gmp-6.3.0-dev/include --with-gmp-lib=$gmp-6.3.0/lib --with-mpfr-include=$mpfr-4.2.2-dev/include --with-mpfr-lib=$mpfr-4.2.2/lib --with-mpc=$libmpc-1.4.0 --with-native-system-header-dir=$bootstrap-stage0-glibc-minimal-bootstrap/include --with-build-sysroot=/ --with-gxx-include-dir=$output-placeholder/include/c++/15.3.0/ --program-prefix= --disable-lto --disable-libstdcxx-pch --without-included-gettext --with-system-zlib --enable-static --enable-languages=c,c++ --disable-multilib --enable-plugin --disable-libcc1 --with-isl=$isl-0.20 --disable-bootstrap --with-native-system-header-dir=/include --with-build-sysroot=$bootstrap-stage0-glibc-minimal-bootstrap --disable-nls --build=x86_64-unknown-linux-gnu --host=x86_64-unknown-linux-gnu --target=x86_64-unknown-linux-gnu
```

Installed outputs: `l1n6wi2lyzglvgzbwzw9n9w2pzkcj41i-xgcc-15.3.0-libgcc`.

#### libunistring-1.4.2

```text
configureFlags = --with-libiconv-prefix=$bootstrap-stage0-glibc-iconv-minimal-bootstrap
```

Installed outputs: `g6mvl9ns7k52zfv9pcfw3dbh65z3j7id-libunistring-1.4.2`.

#### libidn2-2.3.8

```text
No additional configure/meson flags recorded.
```

Installed outputs: `l5y42bimjvvn8h3v5y40w13vv7y2p3k5-libidn2-2.3.8`.

#### glibc-2.42-100

```text
configureFlags = -C --enable-add-ons --sysconfdir=/etc --enable-stack-protector=strong --enable-bind-now --with-headers=$linux-headers-6.18.7/include --disable-profile --enable-fortify-source --enable-static-pie --enable-cet=permissive --enable-kernel=3.10.0
```

Installed outputs: `fsd4vbp9zjd9iaicq2fb9lpc1h5j973y-glibc-2.42-100`, `kgd806ssw99qaxwiislhfx5dwnc8k893-glibc-2.42-100-bin`.

#### zlib-1.3.2

```text
configureFlags = --includedir=$output-placeholder/include --sharedlibdir=$output-placeholder/lib --libdir=$output-placeholder/lib --enable-shared
```

Installed outputs: `6s4wm3zl2y0v5g998n2g88k1zh3vf2pr-zlib-1.3.2`.

#### sqlite-3.51.2

```text
configureFlags = --bindir=$output-placeholder/bin --includedir=$output-placeholder/include --libdir=$output-placeholder/lib --with-tcl=$tcl-8.6.16/lib --enable-update-limit --disable-readline
```

Installed outputs: `mm22hz4w37ndx2hvczd9qrrfg8i17cvy-sqlite-3.51.2`.

#### libxcrypt-4.5.2

```text
configureFlags = --enable-hashes=strong --enable-obsolete-api=glibc --disable-failure-tokens --disable-werror
```

Installed outputs: `cb53sk2xsxfwsjbfkrdyz2kbi4p0f49n-libxcrypt-4.5.2`.

#### util-linux-minimal-2.42.3

```text
configureFlags = --localstatedir=/var --sysconfdir=/etc --disable-use-tty-group --enable-fs-paths-default=/run/wrappers/bin:/run/current-system/sw/bin:/sbin --disable-makeinstall-setuid --disable-makeinstall-chown --disable-su --enable-write --disable-nls --without-cryptsetup --without-ncursesw --without-systemd --without-systemdsystemunitdir --without-tmpfilesdir --without-sysusersdir --disable-poman SYSCONFSTATICDIR=$output-placeholder/lib --disable-liblastlog2
```

Installed outputs: `1mf5zg36hyq1rp89ml8sr276ch34z4qa-util-linux-minimal-2.42.3-login`.

#### systemd-minimal-libs-260.5

```text
mesonFlags = -Dtime-epoch=1773777352 -Dversion-tag=260.5 -Dmode=release -Dtty-gid=3 -Dpamconfdir=$output-placeholder/etc/pam.d -Dshellprofiledir=$output-placeholder/etc/profile.d -Dntp-servers=0.nixos.pool.ntp.org 1.nixos.pool.ntp.org 2.nixos.pool.ntp.org 3.nixos.pool.ntp.org -Ddebug-shell=/bin/sh -Ddefault-user-shell=/run/current-system/sw/bin/bash -Dsplit-bin=false -Ddbuspolicydir=$output-placeholder/share/dbus-1/system.d -Ddbussessionservicedir=$output-placeholder/share/dbus-1/services -Ddbussystemservicedir=$output-placeholder/share/dbus-1/system-services -Dpkgconfiglibdir=$output-placeholder/lib/pkgconfig -Dpkgconfigdatadir=$output-placeholder/share/pkgconfig -Dsbat-distro=nixos -Dsbat-distro-summary=NixOS -Dsbat-distro-url=https://nixos.org/ -Dsbat-distro-pkgname=systemd-minimal-libs -Dsbat-distro-version=260.5 -Dsystem-uid-max=999 -Dsystem-gid-max=999 -Dsulogin-path=$util-linux-minimal-2.42.3-login/bin/sulogin -Dnologin-path=$util-linux-minimal-2.42.3-login/bin/nologin -Dmount-path=$util-linux-minimal-2.42.3-mount/bin/mount -Dumount-path=$util-linux-minimal-2.42.3-mount/bin/umount -Dswapon-path=$util-linux-minimal-2.42.3-swap/sbin/swapon -Dswapoff-path=$util-linux-minimal-2.42.3-swap/sbin/swapoff -Dsshconfdir= -Dsshdconfdir=no -Drpmmacrosdir=no -Dtests=false -Dglib=disabled -Ddbus=disabled -Dbzip2=disabled -Dlz4=disabled -Dxz=disabled -Dzstd=disabled -Dzlib=disabled -Dnss-mymachines=disabled -Dnss-resolve=disabled -Dnss-myhostname=false -Dnss-systemd=false -Dlibcryptsetup=disabled -Dlibcryptsetup-plugins=disabled -Dp11kit=disabled -Dlibfido2=disabled -Dopenssl=disabled -Dpwquality=disabled -Dpasswdqc=disabled -Dremote=disabled -Dmicrohttpd=disabled -Dpam=disabled -Dacl=disabled -Daudit=disabled -Dapparmor=disabled -Dgcrypt=disabled -Dimportd=disabled -Dhomed=disabled -Dpolkit=disabled -Delfutils=disabled -Dlibcurl=disabled -Dlibidn2=disabled -Drepart=disabled -Dsysupdate=disabled -Dsysupdated=disabled -Dseccomp=disabled -Dselinux=disabled -Dtpm2=disabled -Dpcre2=disabled -Dbpf-framework=disabled -Dbootloader=disabled -Dukify=disabled -Dkmod=enabled -Dqrencode=disabled -Dvmspawn=disabled -Dlibarchive=disabled -Dxenctrl=disabled -Dgnutls=disabled -Dxkbcommon=disabled -Dman=enabled -Dnspawn=disabled -Dvconsole=false -Danalyze=false -Dlogind=false -Dlocaled=false -Dhostnamed=false -Dmachined=false -Dnetworkd=false -Doomd=false -Dportabled=false -Dhwdb=false -Dtimedated=false -Dtimesyncd=false -Duserdb=false -Dcoredump=false -Dfirstboot=false -Dresolve=false -Dsysusers=false -Defi=false -Dutmp=true -Dlog-trace=false -Dkernel-install=false -Dquotacheck=false -Dldconfig=false -Dinstall-sysconfdir=false -Dcreate-log-dirs=false -Dsmack=true -Db_pie=true -Dkmod-path=$kmod-31/bin/kmod -Dbashcompletiondir=no -Dzshcompletiondir=no
```

Installed outputs: `srcx149smw6dsqj2ymsh2dxdx82nv9bj-systemd-minimal-libs-260.5`.

#### util-linux-2.42.3

```text
configureFlags = --localstatedir=/var --sysconfdir=/etc --disable-use-tty-group --enable-fs-paths-default=/run/wrappers/bin:/run/current-system/sw/bin:/sbin --disable-makeinstall-setuid --disable-makeinstall-chown --disable-su --enable-write --enable-nls --without-cryptsetup --with-ncursesw --with-systemd --with-systemdsystemunitdir=$output-placeholder/lib/systemd/system/ --with-tmpfilesdir=$output-placeholder/lib/tmpfiles.d --with-sysusersdir=$output-placeholder/lib/sysusers.d --enable-poman SYSCONFSTATICDIR=$output-placeholder/lib
```

Installed outputs: `2ia9n7cgjin9n8qi42hjpr1v2hca9v42-util-linux-2.42.3-lib`, `fvxwz94g9mnjmsnx9hpj24r9jng5znzl-util-linux-2.42.3-lastlog`, `hgglaf4cbx7galrhgwi505d8n1yp7cwl-util-linux-2.42.3-login`, `q56b8kxfni1n102chjw8d9j2dp4v5f8n-util-linux-2.42.3-mount`, `rrcqqdq8kb21mafnljmccqlygbm2w56v-util-linux-2.42.3-swap`, `0bmapmnznzaxgx76jhzbznhlwq738g03-util-linux-2.42.3-bin`.

#### libcap-ng-0.9.3

```text
configureFlags = --without-python
```

Installed outputs: `8y2f7dpxzwf43jswz9j6198z9s4md6f2-libcap-ng-0.9.3`.

#### audit-4.2.1

```text
configureFlags = --disable-zos-remote --disable-legacy-actions --with-arm --with-aarch64 --with-riscv --with-io_uring --runstatedir=/run --with-libcap-ng=yes --with-python3
```

Installed outputs: `pdhhq7bk4i1qyspahiy1v618qrmhplxj-audit-4.2.1-lib`.

#### gcc-15.3.0

```text
configureFlags = --with-gmp-include=$gmp-6.3.0-dev/include --with-gmp-lib=$gmp-6.3.0/lib --with-mpfr-include=$mpfr-4.2.2-dev/include --with-mpfr-lib=$mpfr-4.2.2/lib --with-mpc=$libmpc-1.4.0 --with-native-system-header-dir=$glibc-2.42-100-dev/include --with-build-sysroot=/ --with-gxx-include-dir=$output-placeholder/include/c++/15.3.0/ --program-prefix= --enable-lto --disable-libstdcxx-pch --without-included-gettext --with-system-zlib --enable-static --enable-languages=c,c++ --disable-multilib --enable-plugin --disable-libcc1 --with-isl=$isl-0.20 --disable-bootstrap --enable-default-pie --build=x86_64-unknown-linux-gnu --host=x86_64-unknown-linux-gnu --target=x86_64-unknown-linux-gnu
```

Installed outputs: `0vw7gvcazcjqc762x7vg3l31cpx65l7i-gcc-15.3.0-libgcc`, `dqj57l1prad38vjrad4bs9d977i4q5zm-gcc-15.3.0-lib`.

#### db-4.8.30

```text
configureFlags = --enable-cxx --enable-compat185
```

Installed outputs: `shnzdlh3h2brh0c755yp0n9bglb0np1j-db-4.8.30`.

#### linux-pam-1.7.2

```text
mesonFlags = -Dlogind=enabled -Daudit=enabled -Dpam_lastlog=enabled -Dpam_unix=enabled -Dsysconfdir=etc -Delogind=disabled -Deconf=disabled -Dselinux=disabled -Dnis=disabled -Dxtests=false -Dexamples=false -Dvendordir=$output-placeholder/etc
```

Installed outputs: `9qqk0zxph7qihzs9hjy1hfgacb6ndmj1-linux-pam-1.7.2`.

#### tcb-1.2

```text
No additional configure/meson flags recorded.
```

Installed outputs: `7yz68k5c03sl374xp8v4f2d704capm4w-tcb-1.2`.

#### libmd-1.1.0

```text
No additional configure/meson flags recorded.
```

Installed outputs: `rzmwg6zl9r86cad67v54zp5518sz0j5s-libmd-1.1.0`.

#### libbsd-0.12.2

```text
No additional configure/meson flags recorded.
```

Installed outputs: `rnlcsqs0kcp2h8d7z3298pm9938mrg66-libbsd-0.12.2`.

#### shadow-4.19.4

```text
configureFlags = --enable-man --with-group-name-max-length=32 --with-bcrypt --with-yescrypt --disable-logind --with-libbsd --with-tcb
```

Installed outputs: `4i0fh2wxrp23043ml54bb0fd63ipc5cn-shadow-4.19.4`.

#### acl-2.4.0

```text
No additional configure/meson flags recorded.
```

Installed outputs: `j7gw09i8msa13fvpv20j98hp6id9k2ql-acl-2.4.0`.

#### gmp-with-cxx-6.3.0

```text
configureFlags = --with-pic CFLAGS=-std=c99 --enable-cxx --enable-fat --build=x86_64-unknown-linux-gnu
```

Installed outputs: `xj8g46bl0ps12qw46gi9gacm493m3pff-gmp-with-cxx-6.3.0`.

#### attr-2.6.0

```text
No additional configure/meson flags recorded.
```

Installed outputs: `zfsvnb0vxwck1hq55j4900f7rrpm5y9y-attr-2.6.0`.

#### coreutils-9.11

```text
configureFlags = --with-packager=https://nixos.org --with-selinux --enable-install-program=kill,uptime --enable-single-binary=symlinks gl_cv_have_proc_uptime=yes
```

Installed outputs: `bhv6xyvqw6gjs3j488gi1z6wdv18bdpa-coreutils-9.11`.

#### ncurses-6.6

```text
configureFlags = --with-shared --enable-pc-files --enable-symlinks --with-manpage-format=normal --disable-stripping --with-versioned-syms --without-debug cf_cv_type_of_bool=bool --build=x86_64-unknown-linux-gnu --host=x86_64-unknown-linux-gnu
```

Installed outputs: `wpyc0r4d4idaq96y0dc1375ziabl4b38-ncurses-6.6`.

Bootstrap qualification matters. The current pinned top-level aliases reproduce
29 of the 31 output selections. The xgcc `libgcc` and bootstrap GMP outputs use
a different bootstrap stdenv. xgcc disables LTO and default PIE, has bootstrap
sysroot/header settings and a pre-fixup phase defined by `pkgs/stdenv/linux` and
the GCC shared builder. Final GCC enables LTO and default PIE. GMP enables C++,
PIC and the fat binary variant. Importing today's default attribute is not a
claim to reproduce every bootstrap output. The final `libidn2` alias has no
`src` attribute; its installed output's derivation supplies the tarball above.

util-linux uses NLS, ncurses and systemd integration, splits bin/lib/login/
mount/swap/lastlog outputs, rewrites eject's umount path and mount completion's
module path, and selects shadow's login. Its minimal login dependency disables
NLS/ncurses/systemd and liblastlog2. systemd is minimal libraries, not a running
system service. Other recipe hooks include glibc loader/cache/locale changes,
GCC dynamic-linker paths, zlib tool substitutions, libxcrypt's uname path, PAM
module/output changes, shadow's tcb/shell/install changes, and split-output or
reference-removal hooks. All are part of the linked recipes, not additional
unpublished patches.

Seven original recorded derivation files were no longer present locally:
SQLite, util-linux-minimal, libcap-ng, Berkeley DB, libmd, libbsd and ncurses.
Existing valid derivations select the exact same distributed output paths, but
are not asserted to have been the historical builders. Original util-linux and
bootstrap GCC/GMP derivations were present. This metadata limit is not hidden
by assigning alternate historical identities.

## Access observations and limits

On 2026-12-02, all 26 upstream source/external-patch HEAD requests returned 200.
All 73 GET requests for pinned recipes, in-tree patches and shared build scripts
returned 200 and matched local input bytes. HEAD results do not verify complete
archive bodies or archive hashes. No bulk source archive collection, package
rebuild or bit-identical reproduction was performed. These are observed public
source routes, not a guarantee of indefinite third-party server availability.
If a referenced source becomes unavailable, report the specific URL through the
[project issue tracker](https://github.com/dafrenchyman/batocera-gow-full-x86/issues)
so the distributor can address source access.
