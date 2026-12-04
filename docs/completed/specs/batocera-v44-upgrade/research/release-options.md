# Research: Batocera v44 x86-64-v3 release selection

## Question

Which exact official stable image corresponds to the requested Wayland-oriented "v3" target, which checksums does its mirror publish, and what CPU requirements does x86-64-v3 impose? A conclusive release identification requires agreement between the official download table, mirror filenames and release marker. Listing a checksum is separate from checking downloaded image bytes.

## Context

This record belongs to the [Batocera v44 upgrade workspace](../). The user's "v3 or something" means the Wayland image, not Batocera release 3. This is planning research only.

The current repository input is generic x86_64 release `43.1`, selected in [`build-assets/release.json`](../../../../../build-assets/release.json). Its configured compressed-image MD5 is `0c365dc3c17b05a4b276c579168b01da`. That file was inspected, not changed. Its old checksum URL uses the moving `stable/last` directory, which now advertises v44. This is a reason to preserve explicit filenames and digest values rather than treating `last` as an immutable release pin.

## Method

On 2026-11-19, read the official Batocera download table, the linked x86-64-v3 stable mirror directory, its image MD5 and SHA256 sidecars, and its `batocera.version` marker. Also read the generic x86_64 stable landing page, upstream Batocera changelog and build target, GCC documentation, and the x86-64 psABI architecture definition.

Only documentation and small metadata responses were fetched. The multi-gigabyte image was not downloaded, hashed, extracted or booted. No build, runtime, remote-host, CPU-feature, test, lint or formatter checks ran. Current upstream `master` source is identified as such below; it is not proof of the source revision used to build the published image.

## Evidence

### Exact stable image and checksums

The [official download table](https://batocera.org/download_table) labels its x86-64-v3 entries, including ASUS ROG Ally and ROG Ally X, with stable `zen3-x86-64-v3-44-20261116`. It links to the [x86-64-v3 stable mirror directory](https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/last/).

That mirror directly lists the following files:

| Purpose                       | Exact filename                                      | Observed directory metadata                  |
| ----------------------------- | --------------------------------------------------- | -------------------------------------------- |
| Complete compressed image     | `batocera-zen3-x86-64-v3-44-20261116.img.gz`        | 16-Nov-2026 20:07, displayed size `4G`       |
| Image MD5                     | `batocera-zen3-x86-64-v3-44-20261116.img.gz.md5`    | 16-Nov-2026 20:11, 33 bytes                  |
| Image SHA256                  | `batocera-zen3-x86-64-v3-44-20261116.img.gz.sha256` | 16-Nov-2026 20:12, 65 bytes                  |
| Version marker                | `batocera.version`                                  | 16-Nov-2026 20:10, 20 bytes                  |
| Versioned boot update archive | `boot-x86-64-v3-44.tar.xz`                          | 16-Nov-2026 20:02, displayed size `4G`       |
| Boot update alias             | `boot.tar.xz`                                       | 16-Nov-2026 20:02, displayed size `4G`       |
| Boot update checksums         | `boot.tar.xz.md5`, `boot.tar.xz.sha256`             | Both listed; their contents were not fetched |

The directory also lists `boot-x86-64-v3-44.tar.xz.torrent`. Displayed `4G` sizes are rounded mirror labels, not exact byte counts. Directory times have no stated timezone.

Exact image URL:

<https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/last/batocera-zen3-x86-64-v3-44-20261116.img.gz>

The fetched [SHA256 sidecar](https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/last/batocera-zen3-x86-64-v3-44-20261116.img.gz.sha256) contains:

```text
6392fdd5f554113afdd96d81082f986dcc52272132cc0b33de1bac731d5e5106
```

The fetched [MD5 sidecar](https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/last/batocera-zen3-x86-64-v3-44-20261116.img.gz.md5) contains:

```text
2f4516055e82a37c92876d885e5c512e
```

Both responses contain the digest alone, without a filename. The fetched [version marker](https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/last/batocera.version) contains:

```text
44 2026/11/16 19:17
```

These observations establish the published release identity and advertised image checksums. They do not establish that downloaded image bytes match either digest, nor do same-mirror checksum sidecars constitute independent signature verification.

### Architecture level is not a Batocera release number

[GCC's x86 options documentation](https://gcc.gnu.org/onlinedocs/gcc/x86-Options.html) defines `x86-64-v2`, `x86-64-v3` and `x86-64-v4` as x86-64 psABI microarchitecture levels. The [psABI specification](https://gitlab.com/x86-psABIs/x86-64-ABI/-/blob/master/x86-64-ABI/low-level-sys-info.tex) defines these levels as cumulative CPU-feature sets.

In this filename, `x86-64-v3` identifies the architecture target, `44` identifies the Batocera release, and `20261116` identifies the image date. The official table explicitly pairs the v3 image target with release 44. The [upstream changelog](https://github.com/batocera-linux/batocera.linux/blob/master/batocera-Changelog.md) separately names release 44 "Malachite" under `2026/11/17`; its release-note date is not the image filename's build date.

`zen3` is part of Batocera's target naming. It is not evidence that this image requires an AMD Zen 3 processor specifically. The inspected [current `configs/batocera-zen3.board`](https://github.com/batocera-linux/batocera.linux/blob/master/configs/batocera-zen3.board) sets `BR2_x86_64=y`, `BR2_x86_x86_64_v3=y` and `BR2_PACKAGE_BATOCERA_TARGET_ZEN3=y`. It enables `BR2_PACKAGE_BATOCERA_WAYLAND_LABWC=y` and `BR2_PACKAGE_BATOCERA_XWAYLAND=y`.

The upstream changelog's v43 special notes explicitly describe the preferred x86_64-v3 image as using Wayland and the LabWC compositor for AMD/Intel x86 handheld graphics. Those notes call its NVIDIA drivers experimental and advise desktop NVIDIA users to retain generic x86_64/Xorg for stability. These are v43 notes, not a freshly verified v44 NVIDIA support guarantee. The v44 notes separately announce migration from x86_64 to x86-64-v3 through the upgrade menu for eligible systems.

The [generic x86_64 stable landing page](https://mirrors.o2switch.fr/batocera/x86_64/stable/last/) independently advertises `batocera-x86_64-44-20261116.img.gz` and version `44 2026/11/16 12:25`. Therefore "upgrade to v44" alone does not select the intended architecture/display variant. Generic image checksums were not investigated in this assignment.

### CPU requirements

The [psABI source](https://gitlab.com/x86-psABIs/x86-64-ABI/-/raw/master/x86-64-ABI/low-level-sys-info.tex), under "Micro-Architecture Levels", requires all lower levels plus these v3 additions:

- AVX, AVX2, BMI1, BMI2, F16C, FMA, LZCNT, MOVBE and OSXSAVE.
- The inherited v2 additions are CMPXCHG16B, LAHF-SAHF, POPCNT, SSE3, SSE4.1, SSE4.2 and SSSE3.
- The baseline includes CMOV, CX8, FPU, FXSR, MMX, OSFXSR, SCE, SSE and SSE2.

The specification requires the v3 features to be fully enabled, including the XCR0 state checks obtained through `xgetbv`. A CPU brand, 64-bit capability, or AVX2 flag alone is not sufficient evidence. The effective execution environment must expose and enable the whole level. AVX-512 belongs to v4, not the v3 minimum.

GCC also warns that `-march` can generate code that will not run on processors lacking the selected target features. Its documented Haswell feature set includes the v3 additions, but processor-family shorthand is not a replacement for checking the actual target and any virtualized CPU masking. No target-host CPU identity or effective feature inventory was collected here. The exact published image's per-package compiler flags and any emulator-specific requirements were not audited.

## Findings

The requested candidate is conclusively identified as official stable Batocera 44, x86-64-v3, image `batocera-zen3-x86-64-v3-44-20261116.img.gz`. Its image MD5 and SHA256 sidecars are present and their advertised values are recorded above. `v3` is a CPU architecture level, not a competing release number. Upstream documentation and current source associate Batocera's v3 target with Wayland/LabWC and bundled XWayland.

The mirror evidence is sufficient for release planning. It is not runtime qualification. Actual CPU compatibility, container/Wolf display integration, image integrity, and emulator behavior remain unverified. Selecting a Wayland-oriented stock image does not by itself establish that project-specific display integration can be deleted.

## Dead Ends / Failures

Initial wiki-focused searches did not locate an explicit Batocera v44 CPU-feature requirement page. The primary psABI specification supplies the architecture definition instead. Current upstream source corroborates target selection, but it has already advanced beyond the release image and cannot establish an exact source-to-image mapping.

This investigation created only the requested research record; it made no implementation or runtime changes.

## Reusable Artifacts

The exact URLs, metadata responses and digest values above are the reusable research record. No image, screenshots, transient scripts or separate artifact files were saved.

## Decision Impact

Plan the upgrade as two explicit selections, release `44` and architecture `x86-64-v3`. Use the complete image, not the boot-only update archive, when proposing a replacement for the current complete-image input. Prefer SHA256 for a new integrity pin if the existing consumer can support it; checksum-consumer changes require separate implementation authorization. Retain the exact filename and digest even though the mirror directory is named `last`.

Before approving runtime execution, establish the target's effective v3 compatibility and the stock image's source revision, then decide display integration using the separate display research. The release finding does not authorize editing release configuration, building, deploying or interrupting services.

## Follow-Up Questions

- Does the actual execution host expose the entire v3 feature set with the required OS state enabled? Evidence must come from an authorized target-host inspection, not this workstation or a CPU marketing name.
- What exact upstream revision produced this published image? The mirror marker gives a release and time but no commit; source/image metadata or an upstream build record is needed before replacing the repository's existing revision pin.
- Do the downloaded compressed-image bytes match the recorded SHA256? This requires a separately authorized download and hash check.
- Does v44 change the earlier NVIDIA/Wayland qualification, and does the intended Wolf execution path work with the stock Wayland/XWayland stack? Release naming cannot answer either question.
