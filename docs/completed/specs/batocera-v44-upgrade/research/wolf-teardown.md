# Research: installed Wolf display-lobby teardown

## Question

What does the saved crash establish about the installed Wolf/NVIDIA lifecycle, and which next experiment avoids repeating that shared-service failure path?

## Context

See [resumed trial](nested-trial-resumption.md), [session contracts](session-contracts.md), [local prerequisites](local-first-diagnostics.md) and [post-restart cleanup](disk-cleanup.md). The user authorizes necessary bounded native experiments. Preserve shared services/configuration/userdata and do not treat another lobby on the same Wolf daemon as fault isolation.

## Method

Read saved incident commands, Docker events and Wolf stack/log output. Compare the source revision recorded on the installed image with upstream version-pinned Wolf, gst-wayland-display, Smithay and GStreamer source. This review performed no remote commands, builds, installations, service changes or new sessions. Source recipe pins are evidence of declared dependencies, not binary reproducibility proof.

## Evidence

Docker events and Wolf stdout/stderr established the incident ordering below. The ownership-scoped runner teardown followed an input-admission failure before LabWC startup.

Installed Wolf revision is `ee271038da2b81c9e54c28c9daa7558692d415d6`. Its [Docker recipe](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/docker/wolf.Dockerfile#L1-L49) selects GStreamer1.26.7 and gst-wayland-display `67b1183997fd7aaf57398e4b01bd64c4d2433c45`. The plugin [pins Smithay](https://github.com/games-on-whales/gst-wayland-display/blob/67b1183997fd7aaf57398e4b01bd64c4d2433c45/wayland-display-core/Cargo.toml#L41-L55) at `a166cf4c94b5aedc332a65aa1dd753e8148829c3`.

### Observed boundary

- Stock evdev admission failed before LabWC started. No nested compositor rendering/focus acceptance occurred.
- Wolf logged invalid `g_object_ref`, `g_object_get` and `gst_cuda_stream_new` object/context assertions just after lobby creation, before teardown.
- Runner exit, EOS, explicit lobby stop, a second EOS and a lobby-not-found warning overlap in the retained timestamps. This does not prove a double free.
- The fault stack enters NVIDIA EGL570.195.03 through Smithay `GlesTargetInternal::make_current`, renderer/output damage tracking and the plugin compositor's create_frame/calloop path. This is an active outer render stack, not an observed LabWC or EGL-destruction stack.
- Wolf died with exit11 and automatically restarted. The subsequent failed Pulse startup reported ENOSPC. That later audio failure does not explain the earlier EGL fault.
- The latest user restart restored observable idle/audio health, independently verified after cleanup. It did not exercise or repair lobby teardown.

### Matching lifecycle source

[Wolf lobbies.cpp](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/src/moonlight-server/sessions/lobbies.cpp#L90-L143) starts detached video/runner threads. Runner return clears the display pointer and fires StopLobbyEvent. [Process runner handling](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/src/moonlight-server/runners/process.cpp#L56-L77) terminates its process group on that event. [Video producer handling](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/src/moonlight-server/streaming/streaming.cpp#L87-L137) sends EOS; [pipeline cleanup](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/src/moonlight-server/streaming/streaming.hpp#L62-L114) changes state through PAUSED, READY and NULL.

[Plugin stop](https://github.com/games-on-whales/gst-wayland-display/blob/67b1183997fd7aaf57398e4b01bd64c4d2433c45/gst-plugin-wayland-display/src/waylandsrc/imp.rs#L783-L789) drops the display. [Display Drop](https://github.com/games-on-whales/gst-wayland-display/blob/67b1183997fd7aaf57398e4b01bd64c4d2433c45/wayland-display-core/src/lib.rs#L288-L297) sends Quit and joins the compositor thread. The [compositor loop](https://github.com/games-on-whales/gst-wayland-display/blob/67b1183997fd7aaf57398e4b01bd64c4d2433c45/wayland-display-core/src/comp/mod.rs#L429-L550) handles frame requests/timers and Quit separately. The [renderer](https://github.com/games-on-whales/gst-wayland-display/blob/67b1183997fd7aaf57398e4b01bd64c4d2433c45/wayland-display-core/src/comp/rendering.rs#L28-L98) can render even without a nested client surface.

[INFERENCE] In-flight render and stop/EOS lifetime boundaries are relevant. The invalid object, first corrupting operation and exact driver fault remain unknown.

### Concrete upstream leads, not a diagnosed fix

The installed recipe lacks later ownership fixes in the plugin version used for earlier beta-source research:

- [ce354c1](https://github.com/games-on-whales/gst-wayland-display/commit/ce354c1985d66eecaa548db5048437a984f2afba) acquires references where CUDA context wrappers previously unrefed a context without owning a reference. [GStreamer1.26.7 helper behavior](https://github.com/GStreamer/gstreamer/blob/1.26.7/subprojects/gst-plugins-bad/gst-libs/gst/cuda/gstcudautils.cpp#L201-L310) supports the ownership concern. The upstream report describes a disposal/type-check fault, not this captured active-render EGL stack; a host-held context can mask the defect.
- [01027ba](https://github.com/games-on-whales/gst-wayland-display/commit/01027baddc7b7e6f52612719555205bed9d295fd) removes an incorrect GstObject pointer cast while clearing a query-owned pool. The relevant branch was not observed in this trial.

These are incident-report leads, not authorization to upgrade Wolf, patch dependencies, disable CUDA or substitute a software renderer.

Subsequent [Wolf-version research](legacy-drm-compatibility.md) checks live registry labels and commit ancestry: current published stable `db709cf` and beta `ac2461f` both pin plugin `016b4fc`, which includes both ownership corrections; the installed `67b1183` lacks them. Direct source review also confirms the corrected code remains present. This makes the old Wolf version relevant, without establishing that an update repairs this active-render fault. Current stable/beta separately retain the duplicate legacy-DRM startup bug.

## Findings

An input-only container that creates no Wolf lobby/session, outer Wayland connection, NVIDIA driver mount or GPU device excludes this identified video-producer lifecycle path. It still needs real device ownership/admission/event-count and cleanup proof; isolation from graphics does not prove all host-input risk absent.

Earlier [protocol research](session-contracts.md) used beta Wolf/plugin sources. The [plugin comparison](https://github.com/games-on-whales/gst-wayland-display/compare/67b1183997fd7aaf57398e4b01bd64c4d2433c45...016b4fc66d62b6a34c37169ecf6d511eef140d7c) contains 41 later commits, including protocol and resolution changes. Do not attribute that newer protocol inventory to the installed binary. Nested stock LabWC remains a candidate, not a qualified architecture.

## Dead ends / failures

Adding a sleep or avoiding one duplicate API stop does not establish crash-safe teardown. Even orderly runner exit reaches StopLobbyEvent/EOS and the same plugin drop path. Do not suppress CUDA assertions, change stock acceptance, claim restart repaired the defect or count a successful input probe as rendering acceptance.

## Reusable artifacts

The incident sequence and pinned lifecycle sources above preserve the useful diagnosis. A new investigation must independently record runner/EOS/stop ordering, the active render stack and post-cleanup service identities. No additional large image or extraction was created.

## Decision impact

Input-only proof subsequently passed. This review recommended a fault-contained graphics target, but the user explicitly chooses the existing Wolf instance and permits concurrent family use rather than waiting for idle. Do not introduce a second stack or deliberately stop unrelated sessions/apps. The known shared-service failure risk was disclosed; resource ownership and actual service-health checks remain required.

A future trial should persist evidence before ending its single owned runner, avoid simultaneous runner termination and repeated API stops, and independently compare Wolf/Pulse identities and protocol health afterward. That sequence removes avoidable overlapping requests but is not a demonstrated repair. Stop on shared-service changes rather than automatically restarting infrastructure.

## Follow-up questions

The target decision is resolved in [exploration](../explore.md): existing shared Wolf, concurrent use permitted. The subsequent [shared graphics trial](shared-graphics.md) used one orderly runner release with no API stop fallback and again triggered Wolf exit11/automatic restart and Pulse replacement. Current Pulse health is verified, not teardown safety. The next decision is a cause-directed Wolf candidate as described in [legacy DRM research](legacy-drm-compatibility.md); no additional unchanged graphics retry or deployed upgrade is authorized by these findings.
