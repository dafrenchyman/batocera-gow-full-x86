# Source access for Batocera images and stock bases

This guide covers the published Batocera44 x86-64-v3/stock-LabWC image,
build `2e989c66fbe74d0c8a4310c89adbd660`, immutable tag
`batocera-v44-v3-build-2e989c66fbe74d0c8a4310c89adbd660`.

Verified stock bases use a separate package,
`ghcr.io/dafrenchyman/batocera-gow-stock-base`. They contain the complete official
stock and SHARE seed, without the application's Nix closure or project runtime.
The historical application build identified above remains unchanged.

## Stock-base recipients and operators

Both selections in the [public stock-base package](https://github.com/users/dafrenchyman/packages/container/package/batocera-gow-stock-base)
were verified with anonymous pulls pinned to the following manifest digests.
Use these references for exact versions, not as Wolf application images:

| Selection    | Digest for `ghcr.io/dafrenchyman/batocera-gow-stock-base@DIGEST`          |
| ------------ | ------------------------------------------------------------------------- |
| 43.1/generic | `sha256:35c637c45c21c912b5cf874fdb1c8d2fb73a4a6f61433a15ff456ff37059cefe` |
| 44/v3        | `sha256:ce7fe1d59464408be37d814dbe4a802a22db3a9a25259a5245cf510164a24459` |

The [verification record](docs/completed/specs/optional-image-debug/tickets/19-public-base-publication.md#2026-12-21-0125-utc)
also binds the original configuration and layers in order. The daemon already
held the exact images; the pulls prove public access and identity, not a cold
transfer of every layer.

The selected input and source directions are declared in
[`publication-sources.json`](build-assets/publication-sources.json). For43.1,
start with the [recorded source tree](https://github.com/batocera-linux/batocera.linux/tree/155c2d8d304cbb53db52e9479dcf683392821d5c),
initialize its Buildroot submodule and use `make x86_64-source`. For44/v3 use
the release tree and `make zen3-source` below. These targets download sources;
neither establishes the official binary's exact build revision or a
bit-identical rebuild. Preserve all stock notices. The firmware license
inventory check is a concrete selected notice check, not universal license
clearance for every component.

Inspect one exact local base without registry access or authentication:

```sh
scripts/publish-ghcr.sh --stock-base-record \
  output/gow-full-x86/stock-bases/PROFILE/base-selection.json --dry-run
```

Local verified bases remain usable for builds without publication. Preflight
checks original producer records, official input, saved configuration and
ordered layers, stock preservation, selected source directions and actual
physical layer sizes. Original stock-only producers can lack project-source
revision fields; this is reported, not converted into application provenance.
When modern producer fields exist they must agree with the image labels.
Application worktree and legacy published-preparation refusals remain unchanged.

Only after separate publication permission and credentials, omit `--dry-run`
to upload the immutable `PROFILE-build-BUILD_ID` version. This changes no
application alias. A successful upload is still `awaiting-public-verification`.
The upload-only command exits nonzero while that public proof is pending. This
is not a claim that the immutable push failed; inspect its retained receipt.
GitHub creates new packages private. An authorized operator must use the
package's Settings, Change visibility, Public action if needed. GitHub documents
no REST visibility setter; making a package public cannot be reversed.
See GitHub's [personal-package visibility procedure](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility#configuring-visibility-of-packages-for-your-personal-account).
The [package REST API](https://docs.github.com/en/rest/packages/packages#get-a-package-for-a-user)
reports package visibility separately from its linked repository.

For a future authorized verification, use the same selected record with
`--verify-public`. It checks the explicit package visibility and performs an
isolated anonymous exact-digest pull, comparing configuration and ordered
layers. A partial failure keeps immutable recovery facts without implying
rollback. The recorded public proofs need no repeat.

GitHub documents a [10GB per-layer limit and ten-minute upload timeout](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#troubleshooting).
The project conservatively caps each actual uncompressed physical stock layer
at 9,000,000,000 bytes and bounds the default Docker push to 600 seconds.
GitHub does not specify the size unit's byte interpretation or compression
basis, or what operation its timeout measures. A size pass and a successful
resumable upload do not establish compliance with a provider-defined
ten-minute interval.

### Previously authorized resumable uploads

The separate `--resumable-43` and `--resumable-44` routes applied only to
the exact verified builds in [ticket 19](docs/completed/specs/optional-image-debug/tickets/19-public-base-publication.md).
The single-use grants are spent. Keep the private journals and receipts;
do not relaunch, replay uncertain writes, start replacement sessions or
discard scratch to force a repeat. Local settlement does not establish
remote cleanup. Inspect historical outcomes in the ticket.

Both routes shared a 7,200-second hard stop across consecutive five-minute
windows. Ordinary requests could take at most 30 seconds. Only an empty
whole-digest commit could take 240 seconds in one window, with five seconds
reserved for settlement and checkpointing. Clean window boundaries continued
the same session. An uncertain commit could only be reconciled by exact HEAD.
The 44/v3 route verified each blob before starting the next, using the same
scoped bearer without renewal. These are client limits for the two guarded
invocations, not a measured or guaranteed provider upload interval.

The selectors still accept `--dry-run` for their pinned records. A dry run
does not contact GHCR, inspect credentials, stage bytes or grant authority.
Application publication and ordinary Docker pushes cannot use these routes.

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
The declared43.1 bridge additionally selects Xwayland, xauth and Mesa from that
same pinned nixpkgs tree. Use their pinned recipes, patches and shared build
scripts from the complete tree below. Stock bases contain none of this added
closure; their source route is the official selected Batocera tree above.
For modern layered application records, preflight reads the retained selected
bridge recipe and checks its source archive URL against the declared directions.
It does not substitute today's checkout for an older image's dependency inputs.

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
