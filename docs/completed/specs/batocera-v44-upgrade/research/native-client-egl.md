# Research: stock SDL Wayland EGL display acquisition

## Question

Why does the stock SDL2 receiver fail with `Could not get EGL display` under the NVIDIA-rendered nested stock LabWC session, and which next observation separates the plausible causes without changing Batocera files?

A conclusive diagnosis needs the actual EGL entry point, selected libraries/vendor, native Wayland display and the first failing device/protocol operation. Source research and subsequent driver-level controls establish a device-exposure mismatch. They do not yet attribute or repair the stock SDL call inside nested LabWC.

## Context

Owner: [v44 exploration](../explore.md). Previous runtime work: [patched native LabWC](patched-native-labwc.md), including failed attempt 06 and the separate loader probe. The receiver failure and protocol observations are summarized below.

The official input-image payload must remain unchanged. Project-owned launchers, diagnostic programs and middleman layers may be additive. Neither Batocera patches nor upstream submissions are proposed. The temporary corrected Wolf candidate was removed and published stable restored. Bounded runtime permission is recorded in the exploration; this note does not authorize permanent deployment.

## Method

The initial source investigation read the retained receiver, library-load and inner-registry evidence, experiment receiver source, packaged SDL inventory, and pinned primary SDL, NVIDIA egl-wayland, GLVND and libdrm sources. The parent then performed the separately described read-only host inspection and disposable driver-level controls. No Batocera files were modified.

Source pins:

- SDL release 2.32.10, commit `5d249570393f7a37e037abf22cd6012a4cc56a71`, resolved through the [upstream tag reference](https://api.github.com/repos/libsdl-org/SDL/git/ref/tags/release-2.32.10).
- NVIDIA egl-wayland 1.1.20, commit `91bca6e4b015330587f47400ad8d124fe0fe9927`, resolved through the [upstream release tree](https://api.github.com/repos/NVIDIA/egl-wayland/git/trees/1.1.20?recursive=1).
- GLVND 1.7.0, commit `faa23f21fc677af5792825dc30cb1ccef4bf33a6`. This is a source reference for dispatch behavior, not a measured stock GLVND version.
- libdrm 2.4.124 source tag. Its lookup code explains the filesystem dependencies to observe; the exact loaded stock libdrm build has not been attributed here.

The packaged SDL filename is `libSDL2-2.0.so.0.3200.10`. The packaged SONAME link was inspected with the library. This supports selecting SDL 2.32.10 upstream source. It does not establish that Batocera carries no downstream changes. The next recorder should capture `SDL_GetVersion`, the actual loaded path and binary identity.

## Evidence

### What the retained run establishes

These are observations from failed run `v44-labwc-04eb59563bca-06` and its separate loader probe, unless another path is given:

- The receiver selected SDL's `wayland` backend, then failed during window creation with `SDL window creation: Could not get EGL display`. It never created a working window, focused it or received the intended keys.
- UID and GID are 1000, supplementary group 303, effective/permitted/ambient/inheritable capabilities zero, `NoNewPrivs=1`.
- The receiver retained `LD_LIBRARY_PATH=/usr/nvidia/lib:/usr/nvidia/lib32`, the project-owned NVIDIA vendor JSON, four external-platform JSON selections, NVIDIA GBM backend settings, `WAYLAND_DISPLAY=wayland-0` and the private inner `XDG_RUNTIME_DIR`.
- The supplied experiment device inventory exposes `renderD128` and NVIDIA device nodes, but no primary DRM card. Group membership and a mounted node do not independently prove that this client successfully opened every required path.
- Inner `wayland-info` records `wl_drm` version 2 and `zwp_linux_dmabuf_v1` version 4. Default feedback reports main and tranche target device `0xE280`, Linux device number 226:128.
- Stock LabWC established NVIDIA EGL/GLES2 rendering on the RTX 3090 and allocated GBM buffers. This is compositor-side success, not client-side EGL initialization.
- In the separate no-GPU loader probe, `libEGL.so.1`, NVIDIA EGL and Wayland/GBM/XCB/Xlib platform libraries all loaded. Mapped filenames identify driver 570.195.03 and actual egl-wayland 1.1.20. This rules out a simple claim that those objects cannot load in that probe. It does not prove GLVND registered the same vendor, loaded the same platform through its JSON, enumerated a GPU or accepted the receiver's Wayland display.

The receiver captures `/proc/self/maps` only after window creation has failed. The saved maps contain Wayland libraries but no EGL/NVIDIA libraries. The receiver then separately opens `libEGL.so.1` and queries error/extensions. SDL can unload its EGL library on failure, so these maps cannot identify the library used at the failed call. The later `eglGetError=0x3000` cannot recover an earlier thread/library error. Even an immediate `EGL_SUCCESS` can accompany `EGL_NO_DISPLAY` in the source paths below.

### SDL's exact upstream path uses legacy display inference

In [SDL Wayland GLES loading](https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/wayland/SDL_waylandopengles.c#L39-L51), `Wayland_GLES_LoadLibrary` calls:

```c
SDL_EGL_LoadLibrary(_this, path, (NativeDisplayType) data->display, 0);
```

The last argument is zero, not `EGL_PLATFORM_WAYLAND_EXT`. The native pointer is SDL's existing `wl_display`, not `EGL_DEFAULT_DISPLAY`.

In [SDL EGL library loading and display acquisition](https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/SDL_egl.c#L300-L573):

1. SDL loads GLES first. `SDL_VIDEO_GL_DRIVER` can override that selection; otherwise ES2 requests use `libGLESv2.so.2`.
2. SDL opens EGL using an explicit supplied path if valid, otherwise `SDL_VIDEO_EGL_DRIVER`, otherwise `libEGL.so.1`. It resolves required EGL symbols from that handle.
3. The explicit platform-display branch runs only when the platform argument is nonzero. The upstream Wayland caller therefore skips it and calls `eglGetDisplay(data->display)`.
4. The exact error `Could not get EGL display` means SDL received `EGL_NO_DISPLAY`. A later `eglInitialize` failure has a different error, `Could not initialize EGL`.

[Deduction] If the packaged call path matches this upstream release, failure is at legacy display acquisition, before SDL's `eglInitialize`, config choice, GLES context, surface presentation or refresh pacing. The NVIDIA platform can still do device discovery and open devices inside display acquisition. The SDL message does not mean that those vendor-side operations were never attempted.

SDL's [extension-mask logic](https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/SDL_egl.c#L187-L266) reads environment variables named after EGL extensions. Bit 1 masks a display extension; bit 2 masks a client extension. Masking `EGL_EXT_platform_base` cannot select an explicit Wayland platform when the caller supplies platform zero. The [2.32.10 hints header](https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/include/SDL_hints.h) does not provide an applicable Wayland hint to turn that call into `eglGetPlatformDisplay`. `SDL_VIDEO_X11_FORCE_EGL` applies to X11, not this Wayland path. Do not import SDL3 hints as a proposed SDL2 fix.

### EGL_PLATFORM is a real discriminator, not an established fix

[GLVND `eglGetDisplay`](https://github.com/NVIDIA/libglvnd/blob/faa23f21fc677af5792825dc30cb1ccef4bf33a6/src/EGL/libegl.c#L199-L411) first reads `EGL_PLATFORM`. `wayland` selects the Wayland enum directly. Without an override, non-default native displays go through vendor recognition and pointer-based platform guessing. The generic Wayland fallback inspects the pointer's first interface and its dynamic-symbol identity, `wl_display_interface`.

NVIDIA's [Wayland native-display recognition](https://github.com/NVIDIA/egl-wayland/blob/91bca6e4b015330587f47400ad8d124fe0fe9927/src/wayland-egldisplay.c#L64-L83) likewise accepts `EGL_PLATFORM=wayland` or checks that the native object is a Wayland display.

[Deduction] A missing or wrong legacy-platform classification could explain successful GBM compositor initialization and failed SDL legacy display acquisition. The retained receiver environment does not include `EGL_PLATFORM`, `SDL_VIDEO_EGL_DRIVER`, `SDL_VIDEO_GL_DRIVER` or extension-mask variables. Their values are unknown, not established absent. A child-only comparison of legacy acquisition, `EGL_PLATFORM=wayland` and explicit Wayland platform acquisition can test this without patching SDL or any stock file. All variants can still fail later on the same device requirement.

### egl-wayland 1.1.20 requires more than a render node

The strongest source finding is in [1.1.20 display creation](https://github.com/NVIDIA/egl-wayland/blob/91bca6e4b015330587f47400ad8d124fe0fe9927/src/wayland-egldisplay.c#L941-L1243) and [internal device display creation](https://github.com/NVIDIA/egl-wayland/blob/91bca6e4b015330587f47400ad8d124fe0fe9927/src/wayland-egldevice.c#L37-L116). Before returning a Wayland EGL display, this release:

1. Reads compositor protocols and discovers a DRM path.
2. Opens that path read/write and identifies an NVIDIA device through libdrm PCI vendor data or `drmGetVersion`. Without offload or an explicit device request, failure to recognize NVIDIA declines the display.
3. Requires EGLStream support or linux-dmabuf version at least 3. The observed linux-dmabuf v4 satisfies the advertised protocol-version condition; EGLStream is not mandatory here.
4. Enumerates NVIDIA EGL devices through `eglQueryDevicesEXT`, then compares each device's `EGL_DRM_RENDER_NODE_FILE_EXT` string against the compositor-derived DRM path. Matching is textual, not merely a comparison of device numbers.
5. Calls `wlGetInternalDisplay`. That queries `EGL_DRM_DEVICE_FILE_EXT` and `EGL_DRM_RENDER_NODE_FILE_EXT`, and requires successful `stat` of both returned paths.
6. Queries `EGL_DRM_DEVICE_FILE_EXT` again and opens that path with `O_RDWR | O_CLOEXEC`. Failure returns `EGL_NO_DISPLAY`, before the application's `eglInitialize`.

[Deduction] If this driver's EGL device reports an absent `/dev/dri/card*` path for `EGL_DRM_DEVICE_FILE_EXT`, the retained render-only experiment cannot complete this source path. `renderD128` and `/dev/nvidia*` alone do not satisfy both the primary-path `stat` and subsequent read/write open. That is a concrete mismatch, not a generic recommendation to add permissions. The actual query result and failed syscall were not captured, so it remains a hypothesis about the observed run rather than an observed root cause.

Many failure branches leave local `err=EGL_SUCCESS`, including the internal-display and primary-open failures. GLVND's [vendor dispatch](https://github.com/NVIDIA/libglvnd/blob/faa23f21fc677af5792825dc30cb1ccef4bf33a6/src/EGL/libegl.c#L319-L362) also permits no display with success when a vendor declines without an EGL error. A zero EGL error does not make the display handle valid.

### Feedback and custom udev must be separated

The [1.1.20 discovery code](https://github.com/NVIDIA/egl-wayland/blob/91bca6e4b015330587f47400ad8d124fe0fe9927/src/wayland-egldisplay.c#L488-L644) binds `wl_drm` v2 and linux-dmabuf v4. The [`getServerProtocolsInfo` implementation](https://github.com/NVIDIA/egl-wayland/blob/91bca6e4b015330587f47400ad8d124fe0fe9927/src/wayland-egldisplay.c#L794-L938) performs separate roundtrips, finds `drmGetDeviceFromDevId` through `dlsym(RTLD_DEFAULT, ...)`, requests default feedback when available, and can replace the `wl_drm` path with libdrm's render-node path for the feedback main device. If feedback lookup fails, an already received `wl_drm` path can remain usable. Registry advertisement alone does not prove the SDL vendor connection received a usable path.

The [libdrm 2.4.124 implementation](https://gitlab.freedesktop.org/mesa/libdrm/-/blob/libdrm-2.4.124/xf86drm.c#L4542-4707) discovers devices from `/dev/dri` and sysfs, including `/sys/dev/char/<major>:<minor>/device`, subsystem and PCI metadata. These functions do not directly query the udev event monitor or `/run/udev/data`.

[Deduction] Private stopped-queue udev does not by itself explain this client failure. The trial's real private udev service and input records are not GPU discovery evidence either. Incomplete device/sysfs visibility can affect libdrm without any missing udev event. Observe libdrm results and actual filesystem accesses before changing the private input isolation or sharing the host udev database. The precise loaded libdrm implementation and NVIDIA driver's private enumeration dependencies remain unobserved.

### dlopen success does not prove vendor or platform registration

[GLVND vendor loading](https://github.com/NVIDIA/libglvnd/blob/faa23f21fc677af5792825dc30cb1ccef4bf33a6/src/EGL/libeglvendor.c#L36-L71) treats `__EGL_VENDOR_LIBRARY_FILENAMES` as the explicit list when real/effective UID and GID match. It returns after processing that list rather than falling back to ordinary vendor directories. The retained credentials satisfy that identity condition.

[Vendor registration](https://github.com/NVIDIA/libglvnd/blob/faa23f21fc677af5792825dc30cb1ccef4bf33a6/src/EGL/libeglvendor.c#L454-L610) includes JSON interpretation, `dlopen`, `__egl_Main`, entry-point registration and extension checks. A standalone `CDLL` of the NVIDIA object does not exercise all of them. NVIDIA's [egl-wayland README](https://github.com/NVIDIA/egl-wayland/blob/91bca6e4b015330587f47400ad8d124fe0fe9927/README.md#building-and-installing-the-library) separately requires external-platform JSON discovery. The EGL vendor JSON and Wayland external-platform JSON are two different loader layers.

[Deduction] Wrong file contents, unreadable JSON, stale SONAME resolution, a different GLES/EGL selection or an unsuccessful vendor/platform handshake remain possible. The retained load probe lowers the probability of missing dependencies, but does not eliminate loader selection as a cause. A no-display client extension string is not an initialized display's `EGL_VENDOR` or an enumerated NVIDIA GPU.

### The raw-root harness omits normal loader-cache preparation

The [current application loader setup](../../../../../src/batocera_gow/runtime/runtime.py#L565-L642) writes private NVIDIA vendor/platform JSON selectors and sets `LD_LIBRARY_PATH`. Its application environment also preloads architecture-selected `libcuda.so.1` and `libGLX_nvidia.so.0`. The stated purpose is to retain the injected driver when Wine or stock configgen later replaces `LD_LIBRARY_PATH`; it is not evidence that a native SDL Wayland client needs CUDA or GLX preloading.

The same runtime's [`initialize_library_cache`](../../../../../src/batocera_gow/runtime/runtime.py#L1147-L1159) runs `/sbin/ldconfig -X` with injected NVIDIA and stock library directories. `-X` preserves library symlinks. The function documents that stock boot normally prepares the cache before Python ctypes/PySDL2 discovery. The retained raw-root harness contains no equivalent cache initialization. Its `trial.py` constructs a restricted environment and copies `LD_PRELOAD` only if supplied by its caller; the receiver evidence did not capture that variable.

[Deduction] Cache or preload differences deserve a controlled loader comparison, particularly for internal bare-SONAME loads during vendor/GPU enumeration. They are not established causes. This receiver loads SDL by absolute path, retains NVIDIA `LD_LIBRARY_PATH`, and reaches display acquisition; the separate driver object loads also succeed. LabWC rendering further weakens a blanket "all NVIDIA libraries are undiscoverable" explanation. Record the actual dependency that resolves incorrectly before adding CUDA/GLX preloads to unrelated Wayland applications.

Cache generation can remain project-owned runtime preparation, with generated cache output in private disposable runtime state, leaving packaged cache bytes, libraries, symlinks and stock boot scripts untouched. A custom cache pathname alone does not make the dynamic loader use it; the experiment must explicitly arrange and record its private runtime cache selection. Do not run `ldconfig` against the official image tree or treat a changed stock boot script as the remedy.

## Findings

### Ranked hypotheses and missing observations

Ranking reflects source fit and existing evidence, not measured probabilities.

| Rank | Hypothesis                                                                                                                                     | Evidence and limitation                                                                                                                                                                                                                                                                                    | Missing discriminating observation                                                                                                                                                             |
| ---- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1    | Missing primary DRM path blocks NVIDIA Wayland display creation                                                                                | Exact egl-wayland 1.1.20 code requires both DRM paths to `stat`, then opens `EGL_DRM_DEVICE_FILE_EXT` read/write. The trial exposes no primary card. This is not required by the already successful compositor GBM path in the same way.                                                                   | Actual NVIDIA EGL device strings, successful selection of the Wayland platform, and `stat/open` result for the primary path in the failing client.                                             |
| 2    | DRM device/path discovery fails before that final primary open                                                                                 | Device feedback names 226:128, but vendor discovery also uses libdrm/sysfs, read/write render open, NVIDIA recognition and an exact render-path string match.                                                                                                                                              | Actual vendor-side `wl_drm.device` and feedback events, libdrm return codes/nodes, render-node open result and NVIDIA EGL enumeration/device strings under UID1000.                            |
| 3    | Legacy `eglGetDisplay` platform inference is wrong                                                                                             | Upstream SDL passes platform zero and a real `wl_display`. Explicit GBM success does not exercise this inference.                                                                                                                                                                                          | Full relevant environment and legacy versus explicit-Wayland display results on the same connection and libraries, preferably in separate fresh processes to avoid display caches.             |
| 4    | The failing SDL call selects/registers a different EGL/vendor/platform stack than the loader probe, possibly through omitted cache preparation | The probe proves object loading only. Post-failure maps cannot attribute SDL's handles. The current working integration prepares a cache and application preloads; this raw-root harness does not prepare that cache. Retained driver paths and compositor success weaken a generic missing-library claim. | Pre-failure `dlopen/dlsym` identities, JSON contents/readability, cache/preload state, vendor initialization and actual GPU enumeration. Then compare only the demonstrated loader dependency. |
| 5    | Remaining driver/platform ABI or protocol defect after all preceding gates pass                                                                | Possible, but no failing ABI call or protocol event has been observed. Actual 1.1.20 is newer than NVIDIA's documented minimum.                                                                                                                                                                            | A trace showing correct library registration, native-display classification, GPU matching and required node access, followed by a specific vendor failure or protocol error.                   |

NVIDIA's [570.195.03 GBM requirements](https://download.nvidia.com/XFree86/Linux-x86_64/570.195.03/README/gbm.html) require KMS, suitable GBM and egl-wayland at least 1.1.8, or 1.1.9 for clients using `wl_drm` GPU selection. Actual 1.1.20 exceeds those minima. That does not prove compatibility, but it gives no basis for a blind driver or platform-library upgrade. `__NV_GBM_TRACE_ENABLED` is documented for the GBM backend; it is not a general Wayland EGL display recorder.

## Subsequent runtime controls

The runtime controls below separate host layout, render-only enumeration and fresh-process Wayland acquisition.

### Actual device discovery and production comparison

The NVIDIA vendor enumerated one EGL device. Its primary path is `/dev/dri/card1`; its render path is `/dev/dri/renderD128`. Under the previous render-only device assembly, primary `stat` and read/write open both fail with ENOENT, while the render-node open succeeds. This observation is from the cached Wolf image, not from stock v44 SDL.

Host sysfs attributes both paths to the same GPU. The real working v43.1 container already exposes both nodes. The primary node is 226:1, group 26, mode 0660; the render node is 226:128, group 303. Normal project startup derives supplementary groups from actual supplied device metadata (`src/batocera_gow/runtime/runtime.py:1249-1260`). The old native harness's render-only/group303 setup did not match that assembly. Its narrower selection was an experimental setup, not a user prohibition on primary DRM access.

### EGL acquisition comparison

Four fresh, disposable client containers used the already-cached published Wolf image `sha256:51f60133f43a6f4e775ef1d20d2a630b0b0e23ebfcc340255e798fbeb5625199`, injected NVIDIA 570.195.03, and its egl-wayland 1.1.20. They connected to the existing Wolf parent for the running v43.1 session. This was not a second Wolf server, a LabWC session or a stock Batocera container.

The root setup stage connected only the selected socket, then dropped to UID/GID1000, the case's GPU groups, zero effective/permitted/inheritable/ambient capabilities and `NoNewPrivs=1`. Each case had a read-only root/driver mount, no network, finite timeout, memory/PID limits and no input devices. Only private platform JSON files lived in a disposable tmpfs. No windows, surfaces, contexts, lobbies or user-data mounts were requested.

| GPU setup                                       | EGL acquisition                     | Result                                                                     |
| ----------------------------------------------- | ----------------------------------- | -------------------------------------------------------------------------- |
| Render node and NVIDIA nodes; group303          | Legacy `eglGetDisplay(wl_display*)` | No display; immediate error `0x3000`                                       |
| Same render-only setup                          | Explicit `EGL_PLATFORM_WAYLAND_EXT` | No display; immediate error `0x3000`                                       |
| Same setup plus real same-GPU card1 and group26 | Legacy                              | Display acquired; initialized EGL1.5, vendor NVIDIA; termination succeeded |
| Same normal GPU setup                           | Explicit Wayland                    | Display acquired; initialized EGL1.5, vendor NVIDIA; termination succeeded |

The successful comparison selected injected external-platform JSON with absolute injected library paths, matching the existing project adapter. Protocol traces and held library maps include the real egl-wayland provider. This demonstrates that normal GPU-node/group assembly clears display acquisition and initialization in this controlled driver/client stack. It does not distinguish the card's presence from its group permission independently; both were restored as one normal-assembly condition.

An initial comparison omitted explicit external-platform selection: all four cases failed, maps lacked egl-wayland and no Wayland protocol trace appeared. That control did not exercise the intended Wayland provider and cannot refute the corrected comparison. An earlier device-query preparation also failed because Docker includes primary GID1000 in supplementary membership; the corrected identity check compared effective group membership without granting another group. Both failed preparations remain recorded.

Every owned container was removed. Stable Wolf identity/start time and config bytes were preserved; no service restart, image pull/build/load or production config edit occurred. The retained local diagnostic directory measures 188KiB (`du -sh`); no additional large image/archive was retained. Existing Steam and v43.1 sessions were present during discovery. This is display-acquisition/initialization proof only, not rendered frames, stock SDL, nested LabWC, focus, input or Moonlight acceptance.

## Proposed next additive diagnostic

This is an experiment specification only. Nothing below was executed or deployed.

Keep the stock root read-only and unchanged. Put the diagnostic and launcher under separately owned experiment state. Match the normal application's GPU assembly: both real same-GPU DRM nodes, the NVIDIA nodes and GPU groups derived from actual node metadata, not hard-coded host group numbers. Preserve the input boundary, capability drop, socket ownership, finite deadlines and independent cleanup. Published stable does not silently become the removed compositor candidate; any temporary selection must preserve unrelated live sessions.

### Capture under normal GPU assembly

1. Record full relevant environment before SDL initialization. Include EGL and SDL loader/platform controls, extension-name masks, `__NV_PRIME_RENDER_OFFLOAD`, `LD_PRELOAD`, Wayland socket settings and JSON selections. Capture JSON contents, cache presence/content identity and resolved library paths/build identities, not only environment names. Record actual SDL version and the runtime socket's peer/identity so an outer socket cannot masquerade as the inner LabWC connection.
2. Run an independent project-owned EGL probe under exactly the receiver credentials. Hold its library handles until evidence is written. Use `eglQueryDevicesEXT` and `eglQueryDeviceStringEXT` to record device enumeration results, device extensions and both DRM path strings for every returned device. Record each path's `stat` device number and read/write open result with errno. Do not initialize a device merely to report that its library loaded.
3. Use a real `wl_display_connect` connection to the private inner socket. Compare `eglGetDisplay(wl_display*)`, explicit `eglGetPlatformDisplayEXT(EGL_PLATFORM_WAYLAND_EXT, wl_display*, NULL)` and the core equivalent if available. In a separate fresh process compare legacy acquisition with child-only `EGL_PLATFORM=wayland`. Record every returned handle and immediate error before another EGL operation; initialize only valid handles and record the initialized `EGL_VENDOR`, version and extensions. Do not report an explicit-device EGL display as a successful Wayland client.
   The existing SDL path supplies its already connected display pointer. NVIDIA calls `wl_display_connect(NULL)` only when its native display argument is null. Therefore failure of a separate `EGL_DEFAULT_DISPLAY` control would not establish that SDL used default-display lookup. The retained `session.py` also removes the compositor's consumed outer `WAYLAND_SOCKET` before launching clients. Preserve that removal in the new project launcher.
4. Run the unchanged SDL receiver with passive syscall/loader and Wayland tracing limited to the owned child. Capture JSON reads, library loads, device/sysfs `stat/open/readlink/ioctl` results, `wl_drm.device`, default feedback and disconnect/protocol errors. `WAYLAND_DEBUG=client` is useful for protocol attribution, not GPU-open attribution. An EGL recorder must cover functions obtained through SDL's actual `dlsym` and `eglGetProcAddress` routes; a naive exported-symbol preload alone may miss them. It must forward every real call unchanged, not substitute success. If available, register `EGL_KHR_debug` before acquisition, while retaining syscall evidence because some failure branches emit no EGL error.

This first experiment answers whether the absent primary node is actually reached, whether earlier discovery fails, and whether explicit platform selection differs. It changes diagnostics, not the stock payload or device permissions.

### Only after the first failing gate is known

- The controlled comparison justifies matching normal application GPU assembly in the next stock-v44 probe under the recorded bounded-experiment permission. Derive the selected GPU groups from actual node metadata. Do not fabricate card paths, alias them to the render node, add `privileged` or expose unrelated devices.
- If explicit Wayland selection succeeds and the legacy call fails with otherwise identical device access, repeat only the SDL child with a project-owned `EGL_PLATFORM=wayland` launcher setting. That is an additive candidate workaround, not yet a qualified integration contract.
- If loader registration differs, correct project-owned JSON/launcher selection using the actual loaded paths. Do not overwrite Batocera's EGL libraries or vendor files.
- If a cache or dependency-selection difference is demonstrated, compare a private generated runtime cache with the original baseline, keeping both driver version and device access fixed. Test the current application's CUDA/GLX preload separately only if its actual loading behavior is relevant. Combining cache generation, preloads and device exposure in one run would conceal which gate changed.
- If direct Wayland EGL initializes but the actual SDL receiver still fails, attribute the receiver's call/handle/environment difference before testing more driver versions. Once Wayland rendering works, compare the existing real X11 receiver separately. Xwayland readiness alone is not successful X11 EGL/GL rendering.

A later product fix must also pass real client rendering and the original focus/input/teardown acceptance. Display acquisition alone does not close those gates.

## Dead ends / failures

- The initial source-only investigation ran no alternatives. Subsequent runtime controls are recorded above; the retained stock SDL run remains failed.
- Do not retry library loading and relabel it client initialization.
- Do not treat post-failure maps or the later `EGL_SUCCESS` as proof that the failing call had no vendor/device problem.
- Do not infer that a renderer identity from LabWC applies to a separately loaded SDL client stack.
- Do not require EGLStreams just because the platform project's historical description mentions them. This version accepts the observed linux-dmabuf protocol path.
- Do not share host udev/input state or fabricate GPU metadata before observing a discovery dependency.
- Do not patch stock SDL, `batocera-resolution`, LabWC or other official payload files. An upstream report or driver upgrade is not a prerequisite to the proposed diagnostic.

## Reusable artifacts

The [prior native trial](patched-native-labwc.md) preserves the failed stock SDL result; the device and API controls above preserve the later driver comparison without relabeling it stock-v44 acceptance. Recreate fresh-process acquisition controls with the stated device, library and credential boundaries rather than relying on saved receiver files. No executable scaffold or additional image was retained.

## Decision impact

The subsequent [normal-GPU native trial](normal-gpu-native.md) clears the original stock SDL EGL-acquisition blocker. Both direct APIs initialize NVIDIA EGL1.5 against inner LabWC, actual SDL2.32.10 renders through native Wayland and stock Xwayland, and the final diagnostic input/focus/removal sequence passes. There is no demonstrated need for an EGL shim, forced `EGL_PLATFORM=wayland` or driver upgrade. The complete trial remains failed on stock resolution parsing; normal frontend/emulator and Moonlight acceptance remain open. Preserve the earlier unexplained focus timeout.

The investigation is compatible with an unchanged official input image and additive project integration. No stock patch, upstream submission, permanent candidate deployment or operational change follows from this note.

The operator's middleman fallback remains distinct from this diagnosis. A project-owned EGL loader/protocol adapter would keep the native-client path and must solve a demonstrated loader or protocol mismatch. Forcing selected applications through stock LabWC-managed Xwayland avoids their native Wayland EGL path but still depends on that Xwayland server's rendering and stock app/backend selection. Reusing the separately supplied known-working rootful Xwayland/Openbox bridge is a different session architecture, not proof that either nested native EGL or stock LabWC-managed Xwayland works. The parent investigation owns that fallback assessment. None requires editing official Batocera files, and none is implemented or qualified by this note.

## Follow-up questions

1. Resolve additive nominal-refresh handling without changing Batocera or claiming unsupported mode changes.
2. Qualify the normal frontend/emulator launch contract and real Moonlight/client acceptance separately.
3. Revisit the recorded transient focus timeout during qualification; later instrumented success is not a causal repair.
