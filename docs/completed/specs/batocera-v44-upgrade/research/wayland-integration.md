# Research: x86-64-v3 Wayland integration

## Question

Does official Batocera v44 x86-64-v3 select a built-in Wayland, LabWC and Xwayland stack, and does that establish compatibility with this project's Wolf session?

A conclusive answer requires official release source that selects the packages and their startup path. Package selection does not establish that the published image has been inspected or that a Wolf session works. Those are separate questions.

## Context

This record belongs to the [batocera-v44-upgrade exploration](../explore.md). The clarified target is the official x86-64-v3 Wayland image, not merely the generic x86_64 image at a newer version.

The current application uses a separately packaged Nix Xwayland bridge. Its session presents X11 to Batocera applications while connecting Xwayland to Wolf's Wayland socket. See [current tooling](../../../../current/tooling.md), [`host/build.py`](../../../../../src/batocera_gow/host/build.py), and [`runtime/runtime.py`](../../../../../src/batocera_gow/runtime/runtime.py).

## Method

Research performed on 2026-11-19:

- Read the official download table, raw upstream changelog, release board configurations, package selections, compositor build options, and startup scripts.
- Used the GitHub tags API to identify `batocera-44` at commit `1d988bbdedc1d99609891b666badcd5bf18c6e64`. Used that commit's recursive tree API to locate display source files rather than guessing their paths.
- Read the local bridge launch and application environment code to distinguish today's integration from upstream's normal session.
- Performed source inspection only. No image download or extraction, product edit, build, test, formatter, Wolf session, remote command, or Git operation occurred in this investigation.

Release source citations below use the resolved commit so they do not silently follow later `master` changes. The live download table is a time-specific observation, not immutable provenance for image contents.

## Evidence

### Official image identity

The [official download table](https://batocera.org/download_table) lists x86-64-v3 images, including ROG Ally and AYANEO 2S, with stable label `zen3-x86-64-v3-44-20261116` and the [x86-64-v3 stable mirror](https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/last). This establishes the publisher's target naming and current stable selection. It does not itself prove which files are inside that image.

The [official tags API](https://api.github.com/repos/batocera-linux/batocera.linux/tags?per_page=15) resolved `batocera-44` to `1d988bbdedc1d99609891b666badcd5bf18c6e64`. The [release source tree API](https://api.github.com/repos/batocera-linux/batocera.linux/git/trees/1d988bbdedc1d99609891b666badcd5bf18c6e64?recursive=1) supplied the file paths used below. No relationship between this commit and a published image's exact build provenance was verified.

### Changelog establishes the intended Wayland variant

The [raw release changelog](https://raw.githubusercontent.com/batocera-linux/batocera.linux/1d988bbdedc1d99609891b666badcd5bf18c6e64/batocera-Changelog.md) says in the v43 special notes:

> x86_64 Handhelds with AMD and Intel graphics will be supported on the preferred x86_64-v3 image using Wayland and the LabWC compositor.

The same note calls included Nvidia drivers experimental and recommends the generic x86_64 Xorg image for desktop Nvidia stability. This is historical v43 guidance preserved in the v44 changelog, not a new v44 qualification result. It cannot establish current Nvidia behavior under Wolf.

The v44 section records fixes for Wayland/LabWC output modes, rotation, external displays and MelonDS OpenGL, and adds menu migration from x86_64 to x86-64-v3. It confirms ongoing support, but the historical wording alone would not prove v44 package selection. The board configuration does.

### Release configuration explicitly selects all three components

The release [`configs/batocera-zen3.board`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/configs/batocera-zen3.board) sets:

```text
BR2_x86_64=y
BR2_x86_x86_64_v3=y
BR2_PACKAGE_BATOCERA_TARGET_ZEN3=y
BR2_PACKAGE_BATOCERA_WAYLAND_LABWC=y
BR2_PACKAGE_BATOCERA_XWAYLAND=y
```

The release [`batocera-system/Config.in`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/core/batocera-system/Config.in#L2354-L2386) defines what those selections mean:

- `BATOCERA_WAYLAND_LABWC` selects `BATOCERA_WAYLAND`, `LABWC`, `SWAYBG` and `WLR_RANDR`.
- `BATOCERA_WAYLAND` selects Wayland, Wayland utilities and Wayland protocols.
- `BATOCERA_XWAYLAND` selects `XWAYLAND`, `WLROOTS_X11`, `WLROOTS_XWAYLAND` and X11 libraries and utilities.

The release [`labwc.mk`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/utils/labwc/labwc.mk) selects LabWC 0.20.2 and sets `-Dxwayland=enabled` when `BR2_PACKAGE_XWAYLAND=y`, with Xwayland as a dependency. Thus the release source selects LabWC with Xwayland support, not just unrelated X11 libraries alongside a Wayland compositor.

For contrast, [`configs/batocera-x86_64.board`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/configs/batocera-x86_64.board) sets `BATOCERA_TARGET_X86_64`, without the zen3 board's Wayland/LabWC and Xwayland selections. [`batocera-system/Config.in`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/core/batocera-system/Config.in#L538-L539) selects Batocera Xorg for that generic target. Moving to v44 generic x86_64 would not be the same source-level display-stack choice.

### Stock startup starts its own LabWC session

The release [`batocera-emulationstation.mk`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulationstation/batocera-emulationstation/batocera-emulationstation.mk#L182-L206) selects `labwc-launch` as its launch command when `BATOCERA_WAYLAND_LABWC=y` and installs LabWC startup assets.

Those assets show a specific normal-session contract:

- [`04-labwc.sh`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulationstation/batocera-emulationstation/wayland/labwc/04-labwc.sh) exports `WAYLAND_DISPLAY=wayland-0` and `XDG_RUNTIME_DIR=/var/run`.
- [`S14labwc`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulationstation/batocera-emulationstation/wayland/labwc/S14labwc) copies stock `rc.xml` and `autostart` into userdata.
- [`labwc-launch`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulationstation/batocera-emulationstation/wayland/labwc/labwc-launch) explicitly unsets `WAYLAND_DISPLAY`, inspects DRM cards and physical connector state, can export `WLR_DRM_DEVICES`, chooses renderer settings, calls `batocera-resolution setHdr`, and starts `/usr/bin/labwc`.
- [`autostart`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulationstation/batocera-emulationstation/wayland/labwc/autostart) waits for `wlr-randr`, handles a physical splash output, then launches `emulationstation-standalone`.

These scripts establish upstream's own compositor startup. They do not describe consuming Wolf's pre-existing compositor socket. In particular, the explicit `unset WAYLAND_DISPLAY` means the stock launcher is not evidence for a nested LabWC-on-Wolf path.

### Local bridge has a different session contract

[`runtime/runtime.py`](../../../../../src/batocera_gow/runtime/runtime.py), lines 898-925, launches `GOW_XWAYLAND` with `:0`, `-fullscreen`, `-geometry` and Xauthority. It sets `XDG_SESSION_TYPE=x11`, both SDL video-driver variables to `x11`, and `QT_QPA_PLATFORM=xcb`; it removes `WAYLAND_DISPLAY`, `WAYLAND_SOCKET` and `SWAYSOCK` from the application environment. Lines 952-954 start Openbox. Lines 1284-1288 pass a connected Wolf Wayland socket descriptor to the bridge before privilege drop.

[`host/build.py`](../../../../../src/batocera_gow/host/build.py), lines 249-253, selects Xwayland, xauth, privilege-drop and Mesa paths from the separately built Nix outputs. The presence of stock Xwayland in the new upstream target would not automatically redirect this launcher to it, replace Openbox with LabWC, or permit native Wayland applications.

## Findings

Official v44 release source conclusively selects built-in Wayland, LabWC and Xwayland for the zen3/x86-64-v3 target. The official download table identifies a stable v44 image for that target. This is sufficient to identify the intended Wayland image and reject the assumption that another Nix Xwayland package is required merely because upstream lacks Xwayland.

It is not sufficient to remove the existing bridge. Bundling answers which software upstream selects. Wolf compatibility requires a separate session design and qualification. Neither the cited release changelog nor the inspected startup source establishes native application compatibility with Wolf, nested LabWC compatibility, GPU-driver compatibility, equivalent resolution handling, authentication, socket permissions, or lifecycle behavior in this container.

The published v44 image's actual file inventory and exact source provenance remain unverified in this record. No runtime success or failure is claimed.

## Dead ends / failures

- The assignment reports an empty rendered changelog reader. Do not interpret an empty rendered page as absence of Wayland support. The raw official Markdown returned the relevant notes and release history.
- The GitHub API lookup for a tag named `44` returned HTTP 404. The actual tag is `batocera-44`; the tags API resolved it successfully.
- `master` already contains a v45 section. It is unsuitable as the sole record of v44 configuration. The release-tag commit provided bounded source evidence. Its v44 changelog heading still uses `2026/11/xx`; the live master changelog says `2026/11/17`, while the download label is dated `20261116`. These dates do not prove identical build inputs.
- Historical v43 Nvidia warnings are not v44 Wolf acceptance evidence. Likewise, stock `labwc-launch` is not a documented nested-compositor recipe.

## Reusable artifacts

The commit-pinned upstream configuration/startup sources and committed launcher links above are sufficient to reproduce this static comparison. No saved image inventory or private checkout is required.

## Decision impact

Treat x86-64-v3 as a display-stack migration as well as an upstream release upgrade. The source supports choosing it when the intended target is built-in Wayland/LabWC/Xwayland. It does not support promising a bridge-free Wolf cutover yet.

The next specification must choose the intended session arrangement explicitly: direct applications on Wolf, a nested LabWC session, or a controlled Xwayland session using qualified upstream executables. These are candidate designs, not accepted requirements. Upstream's normal physical-display startup must not be assumed suitable unchanged for any of them. The exploration owner should carry this distinction into the display architecture decision before approving removal of the current Nix bridge.

## Follow-up questions

- Which display arrangement preserves the required Batocera frontend, emulator, input and lifecycle behavior under Wolf? Resolve through a deliberate architecture choice backed by source inspection and separately authorized runtime qualification.
- Does the exact downloaded v44 x86-64-v3 artifact contain the required executables, libraries and scripts, with usable dependencies in the assembled container? Resolve by inventorying the selected artifact after download authorization.
- Can the selected arrangement satisfy Wolf socket ownership, GPU/EGL/Vulkan selection, mode queries, authentication and child-process cleanup without the current bridge's assumptions? Resolve on the intended host and GPU; package selection alone cannot answer it.
