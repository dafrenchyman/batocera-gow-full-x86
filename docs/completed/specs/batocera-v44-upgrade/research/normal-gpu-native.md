# Research: normal GPU assembly with stock v44 LabWC

## Question

Does the working application's same-GPU primary/render-node assembly clear the actual stock SDL Wayland EGL failure under nested stock LabWC? Keep acquisition, rendering, focus/input and resolution outcomes separate.

## Context

Owner: [exploration](../explore.md). Preceding [driver controls](native-client-egl.md) passed EGL acquisition and initialization with the normal GPU assembly, but not under stock v44 or nested LabWC. The user now explicitly permits temporary shared-Wolf restarts despite active sessions. Preserve official Batocera files, application configuration and production homes.

## Method

Reused the canonical stock SAVE after independently matching. Streamed it directly into remote Docker without a duplicate archive. Temporarily selected the previously verified narrow Wolf compositor candidate through an owned runtime-only Compose view and a 15-minute stable rollback timer. Candidate API and PulseAudio readiness passed.

Copied the previous generated harness into this owned run. Display actors derive groups from the actual card1/renderD128 metadata. Host sysfs verifies both nodes belong to the same GPU. NVIDIA nodes retain their prior exposure; their ownership does not add supplementary GID0. Root input producers still receive no supplementary groups. Added fresh-process legacy and explicit inner-Wayland EGL recorders before actual unchanged SDL receivers. All 17 copied/generated Python controls compiled before the first execution.

## Evidence

- Observed: stable API/audio healthy, one session immediately before the authorized transition; earlier discovery saw two.
- Observed: exact candidate/plugin verification, original Compose unchanged, candidate ready.
- Observed: first attempt `v44-gpu-31ebb8ae97154ace8a776c9541abf1c1`, 16.87 seconds, failed before compositor/receiver acceptance.
- Observed: owned runner/lobby/container/input/socket/state removal passed; candidate infrastructure and protected configuration preserved.
- Actual owned runner metadata includes `GAMESCOPE_REFRESH=60`; this synthetic lobby is not a captured Moonlight launch or measured FPS.
- Observed: corrected proxy run reaches actual native EGL/SDL rendering; overall failure and owned cleanup remain recorded separately.

## Findings

The first attempt did not reach EGL. LabWC reported that the remote compositor lacked `wl_compositor`, but the actual cause is the project experiment proxy exiting on its obsolete group303-only assertion. the recorded observation records that exact exception. The new display actors correctly had groups26/303; the proxy was missed during credential migration.

After correcting the proxy, the second independent attempt initializes NVIDIA EGL1.5 through both legacy and explicit APIs against inner LabWC. The actual unchanged SDL Wayland receiver creates a focused1280×720 NVIDIA OpenGL ES3.2 window and reads back RGBA26/179/51/255. These observations clear the original client EGL-acquisition blocker for this arrangement, not Moonlight video or full application acceptance.

The run then fails `expected exactly one live owned LabWC` in the experiment's input-admission observer, before injecting test keys. The observer identifies roles solely by executable inode across descendants. That does not distinguish the actual launched compositor from helpers using the same executable. The precise candidate count was not captured in that failed run, so a helper explanation remains unproven.

The third attempt records two same-executable processes, launched PID23 and child PID25. It selects the exact launched PID/start/executable within verified ancestry, then passes real sole-final-input FD admission. Native initial SPACE delivery passes exactly once through the unchanged stock semantic route. Stock grim captures the expected green1280×720 window, inspected as an actual image. The X11 SDL receiver also renders with NVIDIA OpenGL ES3.2 and the expected magenta pixel readback.

The third run then fails native-to-X11 focus handoff: both receiver records remain focused. This is not enough to distinguish compositor focus behavior from a stale native observer blocked in buffer swapping. SDL's [pinned Wayland swap implementation](https://raw.githubusercontent.com/libsdl-org/SDL/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/wayland/SDL_waylandopengles.c) discusses hidden/occluded callback stalls and calls real `eglSwapBuffers`; its own callback wait has a timeout, which does not prove the driver call cannot block.

The fourth attempt adds before/after-swap progress markers without changing rendering policy. It passes native-to-X11 focus, X11 exact-once input, return-to-native focus/input, held semantic-source removal and held final-device release. Both receivers continue submitting frames. The previous focus timeout is not reproduced, but instrumentation changes timing; no causal focus repair or stall diagnosis is established.

The final removal observer then rejects the libinput message `Removing batocera hotkeys [1:1]` because it searches for `removed`. This wording check is incidental, not a consumer contract. Replace it with the observable requirements: no compositor input FD remains and the exact owned kernel device is absent. Preserve real held-key release, initial admission, process pinning and all input-delivery checks. Keep the original log as evidence rather than repinning another verb.

The fifth attempt, `v44-gpu-7469b8aceb9f4036878861f640987009`, passes the entire diagnostic native/X11 rendering, exact-once input, both focus handoffs, held-source/final release and state-based final-input withdrawal sequence. `final_keyboard_proof` is `passed`; the compositor holds no remaining input FDs and the exact owned kernel device is absent. The complete trial still fails explicitly because stock resolution returns `unknown` for the unspecified-refresh nested mode. Runtime was19.38 seconds. Native initial, X11-active and native-return captures were inspected. Actual SDL reports2.32.10; both receivers identify `NVIDIA GeForce RTX 3090/PCIe/SSE2` at1280×720. X11 pixel readback is RGBA179/26/153/255, separate from native RGBA26/179/51/255.

Display actors use UID/GID1000 with metadata-derived groups26/303, zero capabilities and `NoNewPrivs=1`; root input producers have no supplementary groups. The passing input route uses unchanged stock evmapy and hotkeygen. These credential and semantic-route checks do not establish normal frontend/emulator, physical-controller or Moonlight video/audio acceptance.

Published stable is restored again with healthy API/audio. All five native owned cleanups and independent verifications passed. Both temporary images were removed without force/pruning after checking every container and configured app image. Both owned selector roots/drop-ins are absent. Rollback timer/service units are inactive and unloaded. Original configuration bytes, inode/ownership/mode/xattrs and Compose bytes are preserved. Final discovery reports zero sessions/lobbies and healthy audio; remote free space is61,843,804,160 bytes.

## Dead ends / failures

The first candidate transfer failed because the local Docker socket requires sudo. The corrected `sudo -n docker image save | gzip -1 | SSH sudo -n docker load` stream succeeded in52.19 seconds. No candidate source/build change was needed. Stock-root streaming succeeded in112.62 seconds. No archive was retained remotely.

The proxy assertion failure is an experimental credential integration defect, not evidence that Wolf lacks `wl_compositor`, a new Batocera defect or a native EGL result.

The first selector-retirement script expected an already-stopped transient rollback unit to remain loaded; `systemctl stop` returned5. Image deletion had already completed. A separate ownership-checked cleanup established that both rollback timer/service pairs were `not-found` and inactive, removed only the two owned selector roots and independently confirmed both image IDs absent. This did not cause another Wolf restart.

## Reusable artifacts

Actual native green and X11 magenta captures were inspected. The API, pixel, input/focus and state-withdrawal observations above preserve the result without those images or generated controls. Remote trial images, state, input devices, lobbies, containers and selectors were removed. No product or stock files changed. The later retirement of the experimental SAVE is recorded in [resumed trial history](nested-trial-resumption.md#context).

## Decision impact

Normal GPU assembly clears the original native SDL EGL blocker without an EGL shim, forced platform override, driver upgrade or stock patch. The final diagnostic qualifies the exercised native/X11 rendering and input/focus/removal sequence, not normal EmulationStation, emulators, physical controllers, Moonlight video/heard audio or persistence. Preserve the unexplained third-run focus timeout as a timing risk despite two later passing sequences. The remaining complete-trial failure is the unchanged stock resolution consumer's refresh parsing.

Historical trial status: stock v44 LabWC and actual SDL native/X11 diagnostic windows worked using the temporary corrected Wolf compositor candidate, but that experiment did not demonstrate EmulationStation or RetroArch; stock resolution parsing still failed and the adapter remained a proposal. Published stable Wolf was restored afterward. The subsequent [native adapter experiment](native-resolution-adapter.md) adds real query/apply/state checks and demonstrates unchanged ES standalone, native RetroArch menu and shipped MrBoom rendering through the stock launcher. These later results do not retroactively change this trial's recorded failure or establish full v44 acceptance.

## Follow-up questions

The user accepts following the active Wolf session's dimensions and nominal refresh, fixed for that session, with60 FPS as the initial qualification baseline rather than a hard-coded limit. [Consumer traces and shell replay](resolution-adapter-contract.md) motivated the narrow command adapter; [local](local-resolution-adapter.md) and [native](native-resolution-adapter.md) trials now exercise its real apply/state contract and initial frontend/emulator rendering. Effective timing at other rates, larger modes, controller gameplay and Moonlight acceptance remain open. Reporting a different number must never masquerade as an actual producer mode change.
