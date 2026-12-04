# Research: Shared Wolf graphics trial

## Question

Can the existing Wolf instance run stock Batocera v44 LabWC, deliver native and X11 input, and release the owned session without disrupting shared services?

## Context

The [exploration](../explore.md) selects nested stock LabWC as the first candidate. [Input-only research](native-input-isolation.md) already proves the stock virtual-pad, evmapy and hotkeygen route. It does not prove application delivery or graphics. This is compatibility research, not a security investigation. The user clarified that wording supplied by another agent must not be attributed to them.

## Method

Used the existing shared Wolf and the canonical stock-root SAVE, with disposable private runtime state. Unrelated sessions were permitted. The experiment did not deliberately stop unrelated sessions, change configuration or mount production userdata. It used the actual stock daemons and preserved the renderer, output, focus and exactly-once input checks.

Saved each failed attempt before correcting its identified preparation defect. After the third attempt caused a shared-service failure during teardown, no further graphics attempts ran. The parent then ran an independent read-only cleanup and health verifier.

## Evidence

Three bounded attempts and an independent cleanup/health inspection produced the observations below. LabWC startup failure and outer-Wolf teardown failure remain separate outcomes.

| Attempt | Observation                                                                                                                                                                                                                                           | Disposition                                                                                                                 |
| ------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| 01      | Owned pad open returned EACCES. The adapted container mount again omitted explicit `dev`, leaving `/dev/input` mounted `nodev`. LabWC never started.                                                                                                  | Restored the previously proven mount and added a prerequisite check. No authority widening.                                 |
| 02      | Stock input startup passed. The capability-free UID0 display proxy could not write its UID1000-owned evidence directory and exited during registry forwarding. LabWC reported absent `wl_compositor`.                                                 | Corrected the experimental proxy to UID1000 with render group303. This does not establish a missing Wolf compositor global. |
| 03      | Stock input startup passed. The proxy forwarded77 messages and excluded the parent seat. LabWC received `wl_compositor v6` and two `wl_drm v2` globals, then aborted in `legacy_drm_handle_device` with `wl->drm_render_name == NULL`, returncode -6. | No protocol suppression, renderer substitution or further graphics retry.                                                   |

There were three owned container starts and two LabWC launches. Neither launch created a renderer. Outer dimensions were1280x720. Inner output queries, native/X11 receivers, focus transitions, receiver shortcut cases and capture were not reached. Input startup in these trials is not a repeat of the eight passing input-only cases.

Each attempt released its owned runner once, after copying evidence. No API lobby-stop fallback ran. During attempt03 teardown, Wolf exited11 and automatically restarted. The stack enters NVIDIA570.195.03 `_glBindFramebuffer`, Smithay `make_current` and the outer compositor frame path. Wolf's restart replaced PulseAudio. The LabWC abort and Wolf teardown crash are separate observed failures; their exact causal relationship is unknown.

Twenty activity samples found no user sessions or unrelated active lobbies/apps. Concurrent use was allowed but actual family-use overlap was not exercised. Activity between samples is unknown.

### Source comparison

- The [installed plugin source](https://github.com/games-on-whales/gst-wayland-display/blob/67b1183997fd7aaf57398e4b01bd64c4d2433c45/wayland-display-core/src/comp/mod.rs) calls `renderer.bind_wl_display` and also calls `create_drm_global` in its hardware path.
- The [newer beta plugin source](https://github.com/games-on-whales/gst-wayland-display/blob/016b4fc66d62b6a34c37169ecf6d511eef140d7c/wayland-display-core/src/comp/mod.rs) retains both calls. A newer Wolf alone is not evidence that this compatibility failure is fixed.
- [wlroots0.20.2 Wayland backend](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/0.20.2/backend/wayland/backend.c) binds each advertised `wl_drm` without a duplicate-global guard. Its device callback asserts that `drm_render_name` is still null. This matches the observed abort boundary.

[INFERENCE] EGL registration plus the explicit global may explain the duplicate announcements. The exact producer of each global and its device event still needs attribution. This source comparison does not prove an NVIDIA defect, a Wolf repair or that the experimental proxy is innocent.

Subsequent [legacy DRM research](legacy-drm-compatibility.md) finds the exact matching upstream report and a merged producer-side correction. NVIDIA public source also predicts the observed announcement order. The local trial's lack of per-global wire attribution remains, but a cause-directed upstream fix is now available for a separately approved candidate. Current published Wolf stable/beta do not yet include that correction.

### What DRM means here

DRM here means Direct Rendering Manager, the Linux graphics subsystem, not digital rights management or copy protection. The [kernel graphics introduction](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/gpu/introduction.rst) describes its GPU acceleration and driver interfaces. The legacy Wayland `wl_drm` protocol is a related userspace graphics interface, not the kernel subsystem itself.

Both sides implement the relevant graphics functionality: LabWC's wlroots Wayland backend consumes `wl_drm`, and Wolf's display plugin advertises it. The observed failure is not simply missing DRM support. LabWC aborts while processing legacy DRM device discovery after duplicate global announcements. Attribution of those announcements remains open. This does not establish copy-protection restrictions, a requirement for direct physical-monitor ownership, or the cause of the separate Wolf teardown crash.

### Cleanup and current health

The parent independently confirmed all three owned containers, lobbies, runners, state roots, transfer archives and recorded kernel devices absent. Selected socket paths were absent. The temporary image was absent. The local SAVE was retained at that historical checkpoint; no duplicate large local archive was created.

Configuration and API profiles matched the original baseline. Wolf, PulseAudio and manager identities matched the recorded post-cleanup state, showing no additional restart between cleanup and verification. Wolf/Pulse identities did not match the original pre-trial state. Infrastructure preservation therefore failed.

Current Pulse `info`, sink and client queries succeeded, with sinks present. This proves current server-side protocol health, not heard audio or a repaired teardown. No explicit service restart or repair command ran. Remote free space at parent verification was110,986,657,792 bytes.

## Findings

The current setup fails the nested-stock graphics trial before renderer creation and fails shared-service lifecycle preservation during teardown. Native/X11 delivery and rendered output remain unqualified. Successful input-only evidence remains valid within its narrower scope.

## Dead ends / failures

Do not repeat the known `nodev` mount or proxy evidence-ownership mistakes. Do not treat the attempt02 missing-compositor message as a Wolf protocol limitation. Do not repeat the failed graphics run unchanged or suppress legacy DRM announcements merely to get past the assertion. A single orderly runner exit did not avoid the outer crash. Current healthy audio does not turn the failed lifecycle check into a pass.

## Reusable artifacts

The per-attempt causes, announcement sequence and service-identity comparison above preserve the failed graphics and infrastructure outcomes. A later experiment needs a cause-backed change and fresh ownership discovery, not the old trial helpers. Remote disposable resources were removed.

## Decision impact

Continue read-only attribution of the duplicate legacy DRM globals and the separate teardown failure before another native graphics attempt. Keep v44 stock preservation and the accepted nested candidate intact while researching causes. Do not silently revert to the old display bridge or claim that upgrading Wolf will repair either failure. No product code, registry tags, production configuration or userdata changed.

## Follow-up questions

Which component produces each legacy DRM global and device event? What cause-backed change allows stock LabWC to start? Can owned-session teardown be made reliable on the selected Wolf/NVIDIA combination? Any trial that changes Wolf itself needs its scope stated separately from this project's upgrade.
