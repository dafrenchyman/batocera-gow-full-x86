# Research: verified v44 packaged display stack

## Question

Does the exact official `batocera-zen3-x86-64-v3-44-20261116.img.gz` contain the display components needed to simplify this project's Wolf integration, what versions and launch assumptions does it actually package, and can its build revision be recovered without executing stock code?

A successful inventory establishes actual packaged files and static capabilities. It does not establish that any candidate session works under Wolf. Failure to find a source commit leaves that provenance question open rather than assigning the release-tag commit to the image.

## Context

This record belongs to the [v44 upgrade exploration](../explore.md), following [release identification](release-options.md) and [release-source display research](wayland-integration.md). The user authorized a local stock-image download, digest verification and userspace extraction for inspection. No stock executable, application, container, build, test, formatter, mount, privilege escalation, remote operation or userdata modification was authorized or performed by this investigation.

The existing [runtime adapter](../../../../../src/batocera_gow/runtime/runtime.py) launches authenticated rootful Xwayland and Openbox, removes application Wayland variables and invokes stock resolution commands. [The Nix input](../../../../../build-assets/bridge.nix) supplies Xwayland, xauth, util-linux and Mesa. Actual stock inventory must answer whether those responsibilities have replacements. Package names alone cannot answer it.

## Method

Read the existing builder's disk and layer assembly before selecting extraction tools, specifically [`builder/assemble.py`](../../../../../src/batocera_gow/builder/assemble.py), its GPT/FAT validation and two-root-layer handling. The normal builder uses `sfdisk`, `mcopy` and `unsquashfs`. This workstation had local Python 3.12.12, curl, p7zip 17.05 and SquashFS tools, but no `mcopy`/`mdir` on PATH. Used Python's gzip reader and bounded GPT parsing, local p7zip for FAT data and local `unsquashfs` for selected files instead. No package installation was needed.

All generated files were placed in newly allocated mode-0700 directories. The compressed download used exclusive owned partial paths under `cache/`, not a shared builder partial. No matching cached v44 file existed. Existing cached 43.1 data and prior output were left untouched.

1. Fetched the exact [official mirror image](https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/last/batocera-zen3-x86-64-v3-44-20261116.img.gz). A response HEAD advertised 4,371,000,334 bytes and byte ranges. The original single transfer was too slow for its first bounded wait and was interrupted. Downloaded eight disjoint ranges with finite 3,500-second per-attempt limits and retries, checked every range length, joined them in order, then calculated SHA256 and MD5 over the complete compressed bytes. Promoted the joined partial only after both matched.
2. Decompressed the verified gzip through EOF, which also validates gzip CRC/trailer checks. Parsed the primary GPT, checked its header CRC and entry-array CRC, and checked partition bounds against the decompressed disk. Copied only the first partition into a private FAT file.
3. Listed the FAT and extracted only `boot/batocera`, `boot/rufomaculata` and `boot/batocera.board`. Listed both complete SquashFS root layers, including numeric ownership and UTC timestamps. Selected only regular files needed for this investigation, disabled xattr extraction and used two extraction workers. Selected extraction created no symlinks, devices, FIFOs or sockets. Absolute stock symlinks were not followed into the workstation.
4. Read extracted text files as data. Used workstation `strings`, `readelf` and `objdump` on copied ELF files. Never used `ldd`, a stock loader, a stock `--version`/`--help` invocation, a chroot or a stock Python import.
5. Compared static listings and ELF output. Removed only this investigation's redundant range chunks, interrupted partial and disk/FAT copies after recording their paths and sizes. Retained inspection inputs at that checkpoint; their continued availability is not required by this record.

The image and inspection artifacts are private, ignored local evidence, not new maintained build inputs. The linked paths below are relative to the repository root unless otherwise stated.

## Evidence

### Verified release input

| Field                     | Observed value                               |
| ------------------------- | -------------------------------------------- |
| Exact compressed filename | `batocera-zen3-x86-64-v3-44-20261116.img.gz` |
| Compressed bytes          | `4371000334`                                 |
| Calculated SHA256         | byte-identical across compared revisions     |
| Calculated MD5            | `2f4516055e82a37c92876d885e5c512e`           |

Both calculated digests equal the advertised [SHA256 sidecar](https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/last/batocera-zen3-x86-64-v3-44-20261116.img.gz.sha256) and [MD5 sidecar](https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/last/batocera-zen3-x86-64-v3-44-20261116.img.gz.md5) values recorded in the earlier release research. These same-mirror checksums establish correspondence to the advertised image, not independent cryptographic signature verification.

The decompressed disk was `11275358208` bytes. The first GPT partition starts at byte `1048576` and occupies `10737418240` bytes; the second starts at `10738466816` and occupies `536870912` bytes. The FAT reports FAT32, label `BATOCERA` and an 8,192-byte cluster size. This was inspection, not full SHARE preservation validation.

Both expected complete stock root layers are present:

| Layer               | File bytes   | SquashFS bytes used | Inodes   | Superblock time, UTC  |
| ------------------- | ------------ | ------------------- | -------- | --------------------- |
| `boot/batocera`     | `3362144256` | `3362142728`        | `105701` | `2026-11-16 19:00:51` |
| `boot/rufomaculata` | `990453760`  | `990451455`         | `15257`  | `2026-11-16 18:58:00` |

Both use SquashFS 4.0 with zstd and 131,072-byte blocks. Sources are the recorded observation in the private evidence root. These timestamps are filesystem metadata, not source revisions.

### Actual packaged components and versions

The following files are in the main `batocera` root layer. The second root layer's complete listing was also inspected when checking helper absence.

| Component         | Actual packaged evidence                                                                 | Statically recovered version or limit                                                             |
| ----------------- | ---------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| Xwayland          | `/usr/bin/Xwayland`, 2,302,400 bytes                                                     | Embedded `Version 24.1.13`                                                                        |
| LabWC             | `/usr/bin/labwc`, 504,616 bytes                                                          | Embedded `0.20.2`                                                                                 |
| wlroots           | `/usr/lib/libwlroots-0.20.so`, 1,438,008 bytes                                           | `0.20.2`; version getters disassemble to return 0, 20 and 2                                       |
| Python            | `/usr/bin/python3 -> python3.14`, `/usr/bin/python3.14`, `/usr/lib/libpython3.14.so.1.0` | Embedded CPython `3.14.5`; Python 3.14 stdlib and `cpython-314` modules also present              |
| Output query tool | `/usr/bin/wlr-randr`                                                                     | Present; exact release version not recovered in this inspection                                   |
| Background client | `/usr/bin/swaybg`                                                                        | Present; exact release version not recovered                                                      |
| Wayland libraries | `libwayland-client.so.0.24.0`, `libwayland-server.so.0.24.0`, cursor and EGL libraries   | File/ABI names observed, not a claim that SONAME alone proves a release version                   |
| EGL/GBM           | `libEGL.so.1.1.0`, `libEGL_mesa.so.0.0.0`, `libgbm.so.1.0.0`                             | Present, with NVIDIA EGL variants also listed; no GPU-driver execution or injection qualification |
| EmulationStation  | `/usr/bin/emulationstation`, `/usr/bin/emulationstation-standalone`                      | Frontend ELF links SDL2, GL, PulseAudio and ALSA among other libraries; no frontend launch        |
| Openbox           | `/etc/openbox/rc.xml` only                                                               | No executable with basename `openbox` in either root layer                                        |
| xauth             | No basename `xauth` in either root layer                                                 | Existing adapter's external xauth call has no stock executable replacement established            |

Static inventory, ELF symbols and version inspection establish the following. LabWC's external `wlr_xwayland_*` imports and Xwayland startup/error strings establish compiled Xwayland integration. They do not prove successful Xwayland startup.

The Python change is consequential. The repository's [Python standard](../../../../standards/python.md) and [tooling record](../../../../current/tooling.md) assume stock Python 3.12.8 and host Python 3.12.x. This v44 image instead packages Python 3.14.5. No project interpreter requirement, dependency lock, staged extension or import compatibility was changed or qualified here.

### Rootful Xwayland options are compiled into the actual executable

The actual Xwayland binary contains these help/error strings:

```text
Version 24.1.13
-rootless              run rootless, requires wm support
-fullscreen            run fullscreen when rootful
-geometry WxH          set Xwayland window size when rootful
-hidpi                 adjust to output scale when rootful
-host-grab             disable host keyboard shortcuts when rootful
-output                specify which output to use for fullscreen when rootful
-decorate              add decorations to Xwayland when rootful
-auth file             select authorization file
-displayfd fd          file descriptor to write display number to when ready to connect
-nolisten string       don't listen on protocol
```

The binary also contains `-noreset`, argument handling for geometry/fullscreen, and explicit errors rejecting geometry or fullscreen while rootless. This is actual packaged static evidence for rootful option handling, not a version-number-only inference. Neither help nor version was executed.

The current runtime's `:0 -noreset -fullscreen -geometry ... -nolisten tcp -auth ...` arrangement therefore has corresponding compiled stock-Xwayland options. That does not qualify its Wolf socket handoff, viewport/fullscreen protocol support, EGL/GBM selection, Xauthority handling, input behavior or process cleanup. The embedded warning about missing viewport support also shows that a compiled flag is not a compositor capability guarantee.

### ELF dependencies and nested-backend evidence

The Xwayland and LabWC ELFs request `/lib64/ld-linux-x86-64.so.2`. The stock listing has `/lib64 -> lib`. No stock interpreter was invoked.

Xwayland's direct `DT_NEEDED` entries include Wayland client, libdecor, GBM, DRM, epoxy, GL, pixman, Xfont2, Xdmcp, Xau, tirpc, xcvt, xshmfence, bsd, md, libm and libc. It does not link wlroots. Its own rootful Wayland client is distinct from starting LabWC.

LabWC directly needs `libwlroots-0.20.so`, Wayland server, xkbcommon, xcb/ewmh, libinput, pixman, XML2, GLib/GObject, Cairo/Pango, png, librsvg and libsfdo libraries. wlroots directly needs both Wayland client and server, EGL, GLESv2, GBM, Vulkan, DRM, libinput, libudev, libseat, lcms2, display-info and multiple XCB libraries.

For every direct dependency name recorded for Xwayland, LabWC, wlroots, Python and EmulationStation, a matching stock filename exists in the expected top-level stock library directories. This is not recursive symbol/version resolution, loader execution or an assembled-container dependency check. Runtime driver injection and environment paths can still change resolution.

The actual wlroots library exports `wlr_wl_backend_create`, `wlr_wl_output_create` and related Wayland backend functions. It contains `WLR_BACKENDS`, `WLR_WL_OUTPUTS`, `WAYLAND_DISPLAY`, `WAYLAND_SOCKET`, `Creating wayland backend`, `Starting Wayland backend`, headless backend messages, GLES2/Vulkan/pixman renderer functions and Xwayland server integration. This establishes that the packaged library includes a nested Wayland backend. It does not establish that the stock Batocera launcher selects it or that Wolf supplies all protocols needed by the session and applications.

### Packaged launch scripts assume a Batocera-owned compositor

The following static inspection results describe the packaged files, not files required from a private extraction.

- `/etc/profile.d/04-labwc.sh` exports `WAYLAND_DISPLAY=wayland-0` and `XDG_RUNTIME_DIR=/var/run`.
- `/etc/init.d/S14labwc` creates `/userdata/system/.config/labwc` and copies stock `rc.xml` and `autostart` there. Inspection did not execute this or write userdata.
- `/usr/bin/labwc-launch` writes keyboard environment configuration under userdata, explicitly unsets `WAYLAND_DISPLAY`, examines physical DRM cards/connectors and PRIME markers, and can set `WLR_DRM_DEVICES`. It probes `vulkaninfo` when run normally, selects Vulkan only after checking extensions, calls `batocera-resolution setHdr`, then starts `WLR_LIBINPUT_NO_DEVICES=1 /usr/bin/labwc ... -C /userdata/system/.config/labwc`. None of those commands was run here.
- `/usr/share/labwc/autostart` polls `wlr-randr` for up to five seconds, can write `detect` to a physical DRM connector status path to restore a splash output, runs model quirks, hides the mouse and starts `emulationstation-standalone`. It is not safe to treat this script as an inert nested-session wrapper.
- `/usr/bin/emulationstation-standalone` waits for `wlr-randr` when `WAYLAND_DISPLAY` exists, queries/configures outputs through `batocera-resolution`, and has a frontend restart/display-configuration loop. It does not simply execute the frontend binary.

The actual packaged `/usr/bin/batocera-resolution` is especially important:

```text
getDisplayComp -> labwc
getDisplayMode -> wayland
```

These are unconditional action results at lines 430-436. Other normal commands first require `wlr-randr` output at lines 456-459, then use Wayland output queries and LabWC configuration. The script's LabWC reconfigure path invokes `batocera-labwc-config`, and its primary-screen configuration reads LabWC `rc.xml`. It is not the earlier X11/RandR consumer with a different executable path.

The existing project adapter removes application `WAYLAND_DISPLAY` and `WAYLAND_SOCKET` before calling `batocera-resolution setOutput auto`. Therefore a change that only points `GOW_XWAYLAND` at stock Xwayland does not address the packaged resolution contract. This is a concrete static mismatch, not an observed runtime failure. A session design must preserve the needed Wayland access and LabWC/output semantics or establish a separately approved additive alternative while keeping stock payload intact.

### Image identity is established; exact source revision remains unknown

Observed packaged metadata:

```text
boot/batocera.board: x86-64-v3
/usr/share/batocera/batocera.arch: x86-64-v3
/usr/share/batocera/batocera.version: 44 2026/11/16 19:17
/usr/lib/os-release:
  NAME=Batocera.linux
  PRETTY_NAME="Batocera.linux 44"
  VERSION=44
  ID=buildroot
  VERSION_ID=2026.05-git
```

`VERSION_ID=2026.05-git` identifies Buildroot version metadata. It is not a Batocera commit. The complete FAT and both root-layer listings were available; searches for named build, revision, commit and Batocera Git metadata, plus inspection of the top-level Batocera metadata, `os-release`, `batocera-version` and `batocera-info`, did not yield the exact upstream build commit. No whole-image content scan or source-reproducibility proof was performed.

The earlier release-source study resolved the `batocera-44` tag to `1d988bbdedc1d99609891b666badcd5bf18c6e64`. This inspection does not establish that commit as the published image's exact source revision. Keep the commit unknown until a publisher build record, source manifest or other exact artifact-to-commit evidence supplies it. Matching script/component versions are corroboration, not an image-wide source identity proof.

## Findings

The exact official image was downloaded and verified against both requested digests. Actual packaged evidence confirms Xwayland 24.1.13 with rootful options, LabWC 0.20.2 with Xwayland integration, wlroots 0.20.2 with a Wayland backend, and the supporting stock libraries. Upstream does not lack the basic display components.

The current bridge cannot be declared redundant from this inventory. The stock image has no discovered xauth or Openbox executable, packages Python 3.14.5 rather than 3.12, and replaces the resolution consumer with a Wayland/LabWC-specific implementation. Stock physical-display launch scripts also require deliberate adaptation rather than direct reuse under Wolf. No candidate session has been executed or qualified.

Exact compressed-image identity is conclusive. Exact upstream build revision remains inconclusive. Runtime compatibility remains untested by design.

## Dead ends / failures

- A single large transfer did not finish during the original 3,400-second wait. Its curl configuration allowed retries, so a later observed partial represented an incomplete retry, not a resumable verified image. Terminated it and recorded a final 113,995,776-byte partial before deleting only that owned partial. Eight bounded disjoint ranges succeeded and the joined complete-image digests matched.
- `mcopy` and `mdir` were unavailable locally. Used existing p7zip's FAT reader instead of installing tools, launching a builder container or mounting the image.
- p7zip reported `There are data after the end of archive` for the bounded FAT partition. It identified a FAT physical size of 10,737,409,536 bytes and 8,704 trailing bytes within the GPT partition, then returned success extracting all three selected files. Both extracted root layers subsequently had valid SquashFS superblocks and successful full listings. This extraction warning does not establish full-disk validation.
- The generic grep tool searches only the first 4 MB of a large file. The main SquashFS listing exceeds that limit. Later inventory searches read and filtered the complete saved listing with local Python, so absence claims do not depend on that truncated grep window.
- Repeated `objdump --disassemble` options show only the last requested symbol. Repeated the data inspection as separate invocations for all three wlroots version functions and saved their combined disassembly.
- A release tag, a release date, an ELF library ABI name and a filesystem timestamp are not substitutes for an exact image-build commit. None was treated as one.

## Reusable artifacts

Use the official compressed image identified above and inspect its partition table, FAT boot files, both SquashFS layers, ELF dependencies, exported symbols and version strings without executing stock code. The inventory and provenance limits in this record are the durable result; historical extracted files and cache locations are not required inputs. Verify the official input digest before repeating inspection. No product file, release pin, dependency configuration or original Batocera checkout changed.

## Decision impact

The image inspection removes uncertainty about actual bundled Xwayland, LabWC and wlroots presence, versions and basic compiled capabilities. It supports investigating a nested LabWC session or another arrangement using those stock components. It does not select that architecture.

Do not specify a path-only stock-Xwayland replacement for the current Nix bridge. The design must cover authentication/tool replacements, window management, stock Wayland resolution and LabWC reconfiguration, socket ownership/handoff, renderer/driver selection and the Python 3.14 compatibility boundary. Preserve the [stock-payload standard](../../../../standards/batocera.md), rather than patching the stock resolution script to hide a mismatched session.

No runtime or GPU acceptance transfers from 43.1 or from static ELF analysis. Main exploration should combine this record with the separately owned host and protocol research before choosing a session experiment. Any container/session execution still needs explicit authorization and disposable owned state.

## Follow-up questions

- Which design provides stock Wayland output-management and LabWC expectations while remaining within Wolf's socket/protocol and permission contract?
- What authorized experiment will qualify stock Xwayland or nested LabWC, actual GPU/driver injection, resolution, frontend/emulator/input behavior and lifecycle without touching production userdata?
- How should host/build/runtime Python assumptions move from 3.12 to the actual stock 3.14.5, including native extension and staged package compatibility?
- Which official build record or manifest binds this exact verified image digest to an upstream source commit?
