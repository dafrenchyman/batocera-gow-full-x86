# Research: patched stable Wolf with stock Batocera v44 LabWC

## Question

Can the narrow duplicate-`wl_drm` fix, applied to stable Wolf v2026.11, run stock Batocera v44 x86-64-v3 LabWC on the real NVIDIA host? Qualification requires the negotiated output size, native/X11 focus and stock semantic input, and healthy shared-Wolf teardown—not merely compositor startup.

## Context

Owner: [exploration](../explore.md). Prerequisites: [candidate provenance](labwc-candidate.md), [stable Wolf upgrade](proxmox-wolf-upgrade.md), and the earlier [shared graphics investigation](shared-graphics.md).

The operator deployed stable Wolf and personally verified Moonlight. They authorized temporary native experiments and requested separate beta app entries: preserve the existing image, runner and userdata under `Batocera v43.1`; add a separate v44 app only with a working launch path. The enclosing `beta` profile remains unchanged.

## Method

On 2026-11-21, transferred the already-built narrow-fix candidate directly through Docker SAVE/load without retaining another image archive. Verified its exact image ID, stable base layers and plugin SHA. A disposable systemd mount-namespace probe established that a runtime `BindReadOnlyPaths` drop-in could select a shadow Compose file without changing the Nix-backed host Compose declaration.

Temporarily selected the candidate on the existing shared stack, with an owned rollback timer. API and real embedded-PulseAudio queries passed. No second Wolf stack was created. Fresh activity checks found no Moonlight sessions or unrelated app containers before selection.

Loaded the previously verified corrected stock root from its canonical gzip SAVE, checking all 5,295,777,252 transferred bytes and SHA256. Removed that remote compressed archive immediately after the successful image load. Native trials used owned lobbies, disposable userdata and private input state; no production Batocera home was mounted. Display processes ran as UID/GID 1000 with render group 303, no capabilities and `NoNewPrivs=1`.

Saved native evidence before releasing each owned runner. Independent cleanup checks passed for attempts 02–06. Restored published stable Wolf and performed the approved title-only config edit while Wolf was stopped. An isolated mount-namespace smoke had first exercised the actual edit function on a private copy of the real config. A second temporary selection exercised the corrected output observer and terminal-session shutdown, then restored stable again.

Attempt 04 tested the actual stock resolution utility. A subsequent isolated stock-image fixture supplied the captured real `wlr-randr` output, with a valid writable log directory, to the unchanged utility. A separately labelled synthetic control added a 60 Hz suffix solely to identify its parsing requirement; no fabricated refresh rate was applied to a live compositor.

Attempts 05–06 retained the stock-resolution failure in the overall result but continued independently to a real SDL Wayland client. The client failed before creating its window; attempt 06 captured loader environment, credentials and EGL diagnostics. A networkless no-GPU library-load probe checked the actual versioned NVIDIA payload separately. All temporary app containers, owned input state and runtime selections were removed.

## Evidence

The records below preserve successful phases separately from the failed overall outcomes of attempts 03 and 06.

- Observed: transfer, mount-namespace selection and actual candidate startup. Candidate image: `sha256:2c4554f473f6ffc8f358715f1b90bc3844421a737adeaa4c4be4515344fb3c32`;.
- Observed: canonical root loaded and the 5.30 GB compressed transfer removed.
- Observed: one parent `wl_drm` global, numeric name 13; bind object 12; one observed device event naming `/dev/dri/renderD128`. It also records the unprivileged proxy credentials. Its overall status is failed because the later connection reset during bounded shutdown; do not label the entire proxy/session passing.
- Observed: stock LabWC established NVIDIA EGL, NVIDIA GLES2 and `NVIDIA GeForce RTX 3090/PCIe/SSE2`; inner socket, `wayland-info` and `wlr-randr` commands passed.
- Observed: nested Wayland backend imported DMA-BUFs into the parent and allocated a 1280×720 GBM buffer; stock Xwayland became ready.
- `native-evidence-03/evidence/wlr-randr.stdout`: exactly one output, `WL-1`, with `1280x720 px (current)`. No refresh-rate/comma suffix is printed for this nested output.
- Attempt 03, `v44-labwc-04eb59563bca-03`, fails with `Expected one current nested output matching negotiated dimensions, observed []` despite that actual1280×720 output. The proxy observes a global advertised at version2, bound at version1, then `wl_drm.device`; its final error is `ConnectionResetError: [Errno 104] Connection reset by peer`.
- Observed: owned container, lobby, processes, input devices, socket identity and state removed; candidate service, API, audio and protected config retained their identities during the trial and teardown. This run did not reproduce the older outer-Wolf crash.
- Observed: actual edit changes only the title to `Batocera v43.1`; image, runner and every other parsed config value remain unchanged, including AV overrides. File identity/ownership/mode/xattrs are preserved. Stable image `sha256:51f60133f43a6f4e775ef1d20d2a630b0b0e23ebfcc340255e798fbeb5625199` is restored; API and audio pass. Root-only config backup retained beside the config.
- Observed: unchanged stock `batocera-resolution` returns exit 1 and `unknown` for the captured zero-refresh nested mode, even with its log directory present. The synthetic refresh-bearing control returns exit 0 and `1280x720`.
- Observed: actual stock SDL selects the Wayland backend but fails with `SDL window creation: Could not get EGL display`. Expected GPU-loader environment is present; the client is UID/GID 1000, group 303, capability-free. This does not identify the failing underlying EGL/vendor call.
- Final attempt 06, `v44-labwc-04eb59563bca-06`, retains negotiated1280×720 and a matching current `WL-1` mode, but `/usr/bin/batocera-resolution --screen WL-1 currentResolution` exits1 with `unknown`; mode changes are not attempted. Diagnostic followthrough then fails at the SDL receiver. `final_keyboard_proof` remains `unproven`, the stock semantic chain remains `untested`, and the whole trial remains failed. Inner clients have the consumed outer `WAYLAND_SOCKET` removed. No GLES readback or inner capture here would by itself prove received Moonlight video.
- Observed: GLVND EGL, NVIDIA EGL and all four selected external-platform libraries load in the stock image with the real driver volume and no GPU devices. The payload includes egl-wayland 1.1.20 and driver 570.195.03. Library-load success is not successful Wayland display initialization.
- `native-evidence-04` through `native-evidence-06`: completed inner-session evidence triggers orderly termination of the owned LabWC child; LabWC returns 0, broker cleanup passes and the trial no longer consumes its whole deadline. Independent host verification passes after each run.
- Observed: published stable restored with healthy API/audio, host Compose unchanged, renamed config byte-for-byte unchanged, all three owned runtime-selection directories removed, and remote stock-root/candidate images removed without pruning shared layers. Available filesystem space increased from 48,684,249,088 to 61,900,496,896 bytes during image cleanup. The remote compressed transfer had already been removed. No local duplicate stock image was present; the compressed SAVE was retained at that checkpoint and later retired as recorded in [resumed trial history](nested-trial-resumption.md#context).

## Findings

**The duplicate-DRM blocker is cleared in this bounded patched-candidate trial.** Stock LabWC reaches hardware NVIDIA rendering, a nested 1280×720 output and stock Xwayland startup. This is not evidence that published unpatched stable Wolf supports LabWC.

Full qualification remains incomplete. The initial output-observer regex bug is corrected and reproduced failing-before/passing-after against the actual captured output. The real stock `batocera-resolution` utility has a separate compatibility defect: `_get_current_mode_string` requires both resolution and a decimal `Hz` value before returning anything. A nested mode with no refresh suffix therefore becomes `unknown`, even when only `currentResolution` is requested. The missing scratch log directory seen in attempt 04 is not the cause of this parser failure; the isolated fixture supplies it and still fails.

The next independent blocker is native client EGL initialization. LabWC's own NVIDIA GBM/GLES renderer succeeds, but the actual SDL Wayland/GLES client cannot obtain an EGL display. The selected libraries load and its loader environment survives; that rules out simple missing-library claims, not ABI, protocol or EGL-device selection issues. Its post-failure `eglGetError` is `0x3000`; do not use that late observation to claim the failed call succeeded. Native/X11 focus, semantic keyboard delivery, held-device acceptance and screenshots remain unproven because the native receiver cannot create a window. No Moonlight video or frontend/emulator acceptance is claimed.

The shared stack survives these bounded compositor runs and owned-lobby releases. Attempt 03's broker pad-release deadline error is retained as a failure; corrected terminal-session shutdown in later attempts yields LabWC exit 0, passing broker cleanup and passing independent host cleanup. The older outer-Wolf crash was not reproduced; broader lifecycle qualification remains open.

## Dead Ends / Failures

- First binary transfer accidentally executed the imported native helper's command-line entrypoint. It rejected the gzip bytes as JSON before allocating a transfer file. Corrected by loading the helper under a non-main module identity; the next bounded binary transfer and digest verification passed. Do not repeat the command-line entrypoint mistake.
- First owned lobby stopped before any app container was started: the host harness compared the Wayland peer PID with Docker's init PID. Live attribution showed `/wolf/wolf` is a child of the pinned `supervisord` init. Corrected the check to require the root peer, matching PID/mount namespaces, direct supervisor ancestry and the exact immutable Wolf executable. Released the original runner once; cleanup and candidate health passed.
- Attempt 02 stopped before LabWC: a readiness-report field still referenced removed constant `SENDER_SHA256`. Corrected it to the owner-discovered value already validated against the actual sender binary. Owned cleanup passed.
- Attempt 03 reached LabWC but hit the output-format observer bug above. Its inner session failure did not itself stop LabWC, so the bounded supervisor deadline eventually terminated the trial. Preserve both the successful renderer evidence and the failed overall status.
- Attempt 04 exposed the stock resolution parser defect rather than another compositor-start failure. Do not merely create its missing log directory, invent a refresh rate or change the negotiated mode and call the contract satisfied.
- Attempts 05–06 deliberately continued past the recorded resolution failure to isolate client behavior. They remain failed overall. They establish an SDL Wayland EGL-display failure, not working focus/input or a reason to update the shared host driver blindly.
- A continuation selector initially used a suffix outside the controller's strict owner-name format. It failed before installing a drop-in or selecting an image. A fresh valid identity was used instead; the unused prepared directory was also removed.

## Reusable Artifacts

The reusable proxy controls exercised split/coalesced frames, parent-seat exclusion, numeric DRM attribution, bound-ID reuse and ancillary-FD payload forwarding. The wire fixture was removed after its real-process smoke. Failed phases and successful observations are recorded above; historical harness files are not needed to interpret them. Remote images, archive, native state and runtime selectors were removed. Scratch LabWC configuration is not stock frontend/window-rule qualification.

## Decision Impact

Continue investigating stock LabWC rather than replacing it with Sway. The output observer and bounded session shutdown are corrected and exercised. The user rejects a stock-resolution patch and upstream submissions. Preserve official Batocera payload bytes and metadata in the image-in/image-out workflow. An additive project-owned middleman is allowed, so investigate real Moonlight/Wolf refresh propagation and client EGL initialization without changing stock files.

Primary NVIDIA documentation distinguishes compositor GBM initialization from Wayland client support: [installed-driver GBM requirements](https://download.nvidia.com/XFree86/Linux-x86_64/570.195.03/README/gbm.html). The [egl-wayland 1.1.20 release](https://github.com/NVIDIA/egl-wayland/releases/tag/1.1.20) and [1.1.24 release](https://github.com/NVIDIA/egl-wayland/releases/tag/1.1.24) do not establish a fix for this observed client failure. No host driver/platform-library upgrade is justified by release recency alone.

Subsequent [refresh research](moonlight-refresh-propagation.md) finds that Wolf exports nominal refresh while nested wlroots deliberately publishes zero. The [normal-GPU native trial](normal-gpu-native.md) corrects this older experiment's render-only/group303 mismatch by supplying the actual same-GPU primary node and metadata-derived GPU groups. It passes real stock SDL native/X11 rendering and the final diagnostic input/focus/held-device sequence. This supersedes the current EGL blocker without relabeling this older trial's failed result. Stock resolution remains failed; a prior focus timeout remains a timing risk.

The existing beta app has been renamed without changing image/runner/home. Do not register the raw research root as a working v44 app. A separate launchable frontend still depends on resolution integration, normal application-launch qualification and the persistent Wolf selection decision.

## Follow-Up Questions

1. Can an additive project-owned layer expose the session's actual nominal producer rate to unchanged stock consumers? Wolf's normal runner exports it, but nested wlroots deliberately publishes unspecified refresh; rate reporting and actual mode changes are distinct contracts.
2. Qualify the normal frontend/emulator launch contract and revisit the recorded transient focus timeout; diagnostic client success is not full application or Moonlight acceptance.
3. Decide the persistent Wolf compositor fix and separate beta v44 application only after that qualification.
