# Research: Duplicate legacy DRM registration and Wolf versions

## Question

What explains stock v44 LabWC's duplicate-`wl_drm` startup abort? Is there an upstream correction, and would updating the older installed Wolf include it? Keep Wolf's later NVIDIA teardown crash separate.

## Context

The [exploration](../explore.md) selects stock nested LabWC first. The [shared graphics trial](shared-graphics.md) reaches its Wayland backend but aborts before renderer creation. Stock preservation excludes replacing Batocera's wlroots as an incidental workaround. The user specifically asks whether running an older Wolf could explain the failure.

DRM means Linux graphics infrastructure here, not copy protection. `wl_drm` is a legacy Wayland graphics protocol. Both endpoints implement it; the failure is not a simple absence of support.

## Method

Reviewed the saved LabWC log and experimental registry proxy. Traced installed gst-wayland-display and its exact Smithay dependency through EGL binding. Compared NVIDIA's public egl-wayland producers, official protocol definitions, matching upstream issues and correction diffs. Independently checked GitHub release/commit ancestry and public GHCR stable/beta manifests and image configuration JSON. No image layers were downloaded, and no remote commands, service changes, builds, tests or native reruns occurred.

Two read-only research tracks covered producer attribution and upstream corrections. The parent checked the matching report, merged patch, Wolf integration status, stable recipe and registry metadata directly.

## Evidence

### Observed local failure and limits

The retained LabWC log records this order:

```text
zwp_linux_dmabuf_v1 v5
wl_eglstream_display v1
wl_drm v2
wl_drm v2
wl_output v4
legacy_drm_handle_device: Assertion `wl->drm_render_name == NULL' failed
```

This is wlroots debug output, not a full `WAYLAND_DEBUG` wire trace. It contains neither global IDs nor device-event payloads. The saved proxy implementation suppresses parent `wl_seat` announcements and otherwise forwards parsed messages. It contains no global-synthesis or duplicate-advertisement path. Static inspection narrows that alternative; it does not identify the actual vendor registration calls at runtime.

### Two source-backed registration paths

1. Installed plugin [hardware initialization](https://github.com/games-on-whales/gst-wayland-display/blob/67b1183997fd7aaf57398e4b01bd64c4d2433c45/wayland-display-core/src/comp/mod.rs) creates linux-dmabuf, calls `renderer.bind_wl_display`, then explicitly calls `create_drm_global` regardless of the bind's outcome.
2. Its [explicit legacy DRM implementation](https://github.com/games-on-whales/gst-wayland-display/blob/67b1183997fd7aaf57398e4b01bd64c4d2433c45/wayland-display-core/src/wayland/protocols/wl_drm.rs) creates a v2 global and emits a device event for each binding. It also implements PRIME-buffer import, so it is not equivalent to a discovery-only advertisement.
3. Matching [Smithay EGL binding](https://github.com/games-on-whales/smithay/blob/a166cf4c94b5aedc332a65aa1dd753e8148829c3/src/backend/egl/display.rs) checks `EGL_WL_bind_wayland_display` and delegates to `eglBindWaylandDisplayWL`. The [Khronos extension](https://registry.khronos.org/EGL/extensions/WL/EGL_WL_bind_wayland_display.txt) allows the implementation to register buffer-sharing Wayland interfaces. It does not mandate `wl_drm` on every driver.
4. NVIDIA's public [egl-wayland1.1.16 stream registration](https://github.com/NVIDIA/egl-wayland/blob/5c5a93cd8e24651c95bb97a77908470b21c9fce4/src/wayland-eglstream-server.c#L287-L363) creates `wl_eglstream_display v1`, then calls its [DRM registration](https://github.com/NVIDIA/egl-wayland/blob/5c5a93cd8e24651c95bb97a77908470b21c9fce4/src/wayland-drm.c#L125-L199), which creates `wl_drm v2` and emits a device event when bound. The same relevant chain exists in [egl-wayland1.1.24](https://github.com/NVIDIA/egl-wayland/blob/f6ea5d33eddb37812d3d2b0b246c32946b1a88de/src/wayland-drm.c#L125-L199). These are mechanism comparisons, not identified installed library revisions.

[INFERENCE] NVIDIA's EGL registration followed by the plugin's explicit registration strongly explains the exact local announcement order. Source and the matching upstream report support this diagnosis. Our log alone cannot conclusively assign ownership to either observed global or recover its device path.

### Why wlroots aborts despite modern dmabuf support

In [wlroots0.20.2](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/0.20.2/backend/wayland/backend.c), registry handling binds every `wl_drm` advertisement at version1 and attaches the same backend state to each listener. The device callback asserts that its render-node field is unset, then populates it. A second successful device discovery therefore aborts even if both devices have the same path.

The initial legacy event roundtrip precedes modern linux-dmabuf default-feedback selection and legacy-state clearing. The modern global already being advertised cannot avoid this earlier assertion. The checked [later master revision](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/7b200fc35230db3136f9f21eb277051ad98cb169/backend/wayland/backend.c) retains this behavior.

The [core registry protocol](https://gitlab.freedesktop.org/wayland/wayland/-/blob/main/protocol/wayland.xml) identifies globals by numeric name, not interface-string uniqueness. The [legacy DRM XML](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/0.20.2/protocol/drm.xml) provides no explicit singleton rule found in this research. Do not call two same-interface globals a categorical core-protocol violation. The supported diagnosis is redundant producer registration exposing a client's single-device assumption.

### Exact upstream match and merged correction

[Plugin issue77](https://github.com/games-on-whales/gst-wayland-display/issues/77) reports the same duplicate globals and `legacy_drm_handle_device` assertion with nested Sway/wlroots. Its wire trace includes distinct global IDs and two renderD128 device events. This is a matching upstream reproduction, not a fresh Batocera result.

[Plugin PR55](https://github.com/games-on-whales/gst-wayland-display/pull/55), merged as [f1ee637](https://github.com/games-on-whales/gst-wayland-display/commit/f1ee637a178d64d599e4d519f0d76d50ac547f8a), removes the unused EGL display bind and retains the compositor's own dmabuf-backed legacy DRM implementation. It does not disable GPU rendering or filter announcements downstream. Its explanation traces client buffers through dmabuf/SHM/single-pixel paths rather than the unused EGLBufferReader. Existing tests used a software target and did not exercise this hardware branch.

The patch initially merged into a feature branch. Its old merge date does not mean Wolf's pinned plugin already includes it. Current plugin stable [1c274e9](https://github.com/games-on-whales/gst-wayland-display/blob/1c274e9b09d20487e2ba20c66d0bf1f1b75f9992/wayland-display-core/src/comp/mod.rs) contains the correction, but published Wolf images still pin older plugin code.

A [2026-11-19 upstream comment](https://github.com/games-on-whales/gst-wayland-display/issues/77#issuecomment-7024059846) reports current Wolf stable producing two globals and aborting once, versus PR567 image `sha-f545ac9` producing one global and no assertion in three NVIDIA runs. Their setup used driver620.70.06, Podman and Sway1.12, not our driver570.195.03, Docker and stock LabWC0.20.2. That candidate also upgrades GStreamer, so the report does not isolate the single patch or qualify our teardown path.

### Installed versus current published Wolf

Public registry queries established the identities below. These are checked tag identities, not images pulled or deployed. Mutable tags may change later.

| Wolf target                        | Wolf revision             | Plugin revision                    | Duplicate-registration correction                 |
| ---------------------------------- | ------------------------- | ---------------------------------- | ------------------------------------------------- |
| Installed                          | `ee271038`                | `67b1183`                          | Absent                                            |
| Current stable, release `v2026.11` | `db709cf`                 | `016b4fc`                          | Absent                                            |
| Current beta                       | `ac2461f`                 | `016b4fc`                          | Absent                                            |
| Open integration PR567             | Moving development branch | Current Docker diff pins `1c274e9` | Present in selected plugin source; no local trial |

The [latest release](https://github.com/games-on-whales/wolf/releases/tag/v2026.11) and observed stable image label agree on full revision `db709cfd3f0f49dfd7d00495940119309692b535`. Its [recipe](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/docker/wolf.Dockerfile) pins GStreamer1.26.7/plugin016b4fc. The observed beta label is `ac2461f68feda41fdc7a7c8e812b9ab4b80520b7`; its recipe retains the same pins.

GitHub comparison confirms the installed revision is an ancestor, with [stable188 commits ahead](https://github.com/games-on-whales/wolf/compare/ee271038da2b81c9e54c28c9daa7558692d415d6...db709cfd3f0f49dfd7d00495940119309692b535) and [beta207 ahead](https://github.com/games-on-whales/wolf/compare/ee271038da2b81c9e54c28c9daa7558692d415d6...ac2461f68feda41fdc7a7c8e812b9ab4b80520b7). The user is genuinely on an older build. Release notes define `stable` as monthly releases and `beta` as development; the literal registry tag `latest` returned404.

Observed linux/amd64 manifest digests:

- Stable: `sha256:944dcff8039ba905db0c9db86bc9b049abe06a2d1d88acb1dd70665c5c31d659`.
- Beta: `sha256:46bf3be090e007593d37f3eb3c4e7c5b3e30f67665b486cf85ff5882b94dc337`.

[Wolf PR567](https://github.com/games-on-whales/wolf/pull/567) is open, not merged. It incorporates the fixed plugin alongside GStreamer1.28.4, Vulkan encoding and automatic configuration-v8 migration. It is not a small stable maintenance update. Do not activate it against the existing production configuration as an incidental experiment.

### Separate teardown crash and newer fixes

The [teardown research](wolf-teardown.md) records later CUDA context-reference and pool-pointer corrections. Commit-ancestry checks establish that the installed plugin67b1183 lacks both [ce354c1](https://github.com/games-on-whales/gst-wayland-display/commit/ce354c1985d66eecaa548db5048437a984f2afba) and [01027ba](https://github.com/games-on-whales/gst-wayland-display/commit/01027baddc7b7e6f52612719555205bed9d295fd), while current Wolf's plugin016b4fc includes both. An ordinary Wolf update therefore includes relevant ownership fixes worth evaluating. Their presence does not prove that either repairs our `_glBindFramebuffer` teardown crash. Conversely the legacy-global correction does not qualify teardown safety.

## Findings

There is an exact upstream symptom match, a source-backed producer mechanism and a merged cause-directed correction. The strongest startup diagnosis is redundant EGL/plugin legacy DRM registration, not missing graphics support or a Batocera-specific copy-protection feature.

The older installed Wolf matters. Current published stable/beta include newer CUDA ownership fixes, but neither includes the identified startup correction. Updating blindly to either cannot be presented as a complete solution. Current plugin stable and an open Wolf integration supply concrete corrected-source candidates.

## Dead ends / failures

- Generic web assertion searches were less useful than official repository issue searches, which found the exact report. Official wlroots searches for the assertion/function names found no matching corrective issue; broader searches and later source checks also found no accepted client-side fix. This is searched-no-match, not proof none exists.
- Headlines about LabWC/wlroots removing their own server-side legacy DRM globals do not fix this nested client backend's earlier discovery failure.
- The existence of a modern dmabuf global, a renderer environment change, disabling assertions or downstream protocol filtering does not repair redundant upstream registration.
- A newer Wolf version number alone does not establish its plugin contains the correction. Check the exact dependency revision.
- Skipping the explicit global whenever EGL binding succeeds is weaker than the merged correction: an EGL-generated discovery-only global does not necessarily provide the plugin's PRIME import contract.

## Reusable artifacts

The merged upstream patch and commit-pinned sources define a narrow candidate without modifying Batocera. The observed assertion sequence and missing per-global wire attribution remain the limits of the diagnosis. No new image, checkout or bulky archive was created.

## Decision impact

This source-only review recommended a disposable Wolf candidate based on a published baseline with the narrow upstream EGL-bind removal, rather than adopting the full Vulkan-development PR merely to fix legacy discovery. The user subsequently authorized the local build and smoke, now completed in [candidate research](labwc-candidate.md). Native activation remains unapproved. Stock v44 is unchanged, and no permanent protocol-filtering intermediary was introduced.

[Candidate research](labwc-candidate.md) confirms the source context and successful local library/plugin loading. It also records the broader server-transition constraint: current published stable changes the installed Ubuntu/external-Pulse environment to Fedora/embedded PulseAudio. The correction is narrow relative to the selected stable baseline, not an otherwise identical replacement for the running server. The user retains LabWC as the primary investigation; native activation remains a separate decision.

The next candidate must prove one legacy DRM announcement, successful stock LabWC startup, actual GPU rendering, native/X11 behavior, input/focus and owned-session teardown. The current shared-server failure stops further unchanged graphics trials. Preparing a candidate does not authorize replacing running Wolf, migrating production configuration or interrupting family sessions.

## Follow-up questions

Should we prepare a disposable Wolf test image with the narrow upstream correction, keeping Batocera stock, instead of selecting the broader experimental Vulkan build? Any native activation requires an explicit rollback/configuration-preservation plan and permission for the service transition. Whether newer ownership fixes repair our separate teardown crash remains an experiment question, not a source-only conclusion.
