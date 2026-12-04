# 04: Production LabWC startup and session display modes

**Status:** Done

## Parent

[Batocera v44-v3 upgrade with shared runtime and release tags](../spec.md)

## What to build

Integrate normal packaged v44 startup as `Wolf producer -> stock nested LabWC -> native Wayland / stock Xwayland clients`. Extend [runtime.py](../../../../../src/batocera_gow/runtime/runtime.py) and the existing runtime staging/startup/dependency boundaries using ticket02's build-selected configuration and ticket03's exact-image preparation. Retain generic43.1's authenticated project Xwayland/Openbox path in the same runtime source. Keep the complete stock payload and metadata unchanged, including stock resolution utilities. Do not substitute a raw research root, debug launcher, compositor fork or patched Wolf.

Preserve socket preconnection/handoff, unprivileged application identity, matching GPU nodes, graphics libraries, audio and finite resource lifetime. Keep native client environments free of legacy forced-X11 settings and fail on missing dependencies without fallback. Remove only demonstrated redundant v44 display dependencies; retain common support and the43.1 closure. Controller-generated shortcuts use the owned final keyboard. The later [ticket09 input repair](09-v44-qualification.md#progress) also admits native parent keyboard/pointer input through a separate, source-disjoint route. The earlier parent-seat exclusion is not the final input design.

Implement the additive PATH-selected `wlr-randr` command adapter using the [adapter contract](../research/resolution-adapter-contract.md), [frontend consumers](../research/frontend-resolution-consumers.md), [native timing consumers](../research/native-refresh-consumers.md) and [official Wolf trial](../research/upstream-native-labwc.md). Read `GAMESCOPE_WIDTH`, `GAMESCOPE_HEIGHT` and `GAMESCOPE_REFRESH` from the actual accepted producer/runner. Geometry and nominal rate stay fixed for that producer's lifetime; reconnect/lobby reuse does not imply renegotiation.

Queries must report the verified current geometry and producer nominal rate in stock-parseable mode/resolution/rate/list units. Selecting that current virtual mode must submit a real operation against the actual nested output and verify resulting state, translating to the existing inner mode even when native refresh is0. Do not advertise arbitrary alternates, forward nonexistent nonzero custom modes, fake lower-mode success or change the producer. Unsupported dimensions/rates fail without state change. Stock AUTO can return0 after backend failure, so inspect the adapter result and real state independently. Cover actual startup selection and stock launcher cap/set/restore, including the1920×1080 pixel-area cap, without silently clamping the session.

Derive the supported generated RetroArch timing default through stock configuration extension points, including `global.retroarch.video_refresh_rate=<producer rate>`. Inspect effective game/system overrides, explicit configfiles and later appendconfigs. Preserve user files and stock precedence; report disagreement or unsupported override routes. A need to override user policy returns to exploration, not an unapproved rewrite.

Required inputs are actual selected packaged images, ticket03 preparation, separately authorized shared-host native access and the existing deployed official Wolf/NVIDIA570.195.03/CUDA NVENC environment. Its deployment is not work to repeat. Use owned isolated state, preserve protected43.1 app/home and independent v7/v8 recovery material, and stop on real collision or infrastructure failure, not mere family activity. No restart permission follows from this ticket.

Add behavioral startup/refusal, adapter and timing-precedence tests in existing seams, scoped normal packaged ES/native/X11 smoke and documentation. Exercise actual720p60 and1080p60 paths plus fresh120 numeric propagation. These scoped checks precede ticket09's final frozen-image qualification. Finish all code before that freeze and requalify after affected source changes.

## Acceptance criteria

- [x] Normal packaged v44 startup runs ES and stock-selected native/X11 consumers as the actual app identity with correct GPU/library assembly, display boundaries and finite cleanup. Missing selections/dependencies fail without fallback;43.1 retains its required bridge behavior.
- [x] V44 dependency removal follows demonstrated replacement of each responsibility and does not remove common support or43.1 dependencies. Complete stock bytes/metadata remain unchanged and runtime source remains shared.
- [x] Real adapter query/apply/state checks demonstrate current-mode selection and unsupported-mode refusal, including AUTO-masked backend errors, startup selection and launcher cap/set/restore. Refusals leave actual output and producer state unchanged; pixel-area limits do not cause fake success or silent clamping.
- [x] Actual producer metadata drives fixed geometry/rate across fresh720p60,1080p60 and a fresh120 session. Effective generated RetroArch timing contains numeric120 for that session, with overrides/configfiles/appendconfigs inspected and user precedence preserved.
- [x] Behavioral tests, scoped packaged/native smoke, captures, cleanup/health evidence, documentation and applicable existing gates are recorded honestly. Numeric mode/timing evidence is not claimed as measured120FPS, tear-free delivery, physical gameplay or operator video/audio acceptance.
- [x] Production43.1 app/home, unrelated sessions, protected configuration and rollback inputs remain preserved. Required native authorization and unavailable inputs are explicit, with no implicit restart or infrastructure redesign.

## Blocked by

- [03: Release-aware qualification and preparation](03-release-aware-qualification.md)

The predecessor supplied verified packaging, installed checks and exact-image reuse preparation. Its cold raw transfer exceeded900 seconds and remains unqualified; a separate bounded compressed transfer passed. This ticket used its own current candidate and fresh native admission.

## Progress

### Delivered behavior

- Normal packaged ES and native Wayland/X11 RetroArch consumers ran under UID/GID1000, supplementary groups26/303/1000, zero capabilities and NoNewPrivs. Stock preservation and installed Python3.14.5 checks passed. The shared43.1 bridge and common privilege-drop support remain; only redundant v44 display roots were removed after their replacements were demonstrated.
- Native startup synchronizes actual nested geometry before stock queries. Raw refresh0 remains distinct from producer nominal60/120. The adapter performs real current-mode apply/readback, rejects unsupported dimensions/rates without state change, detects AUTO-masked backend failure and covers launcher cap/set/restore.
- Actual720p60 and1080p60 sessions passed. Stock1080 MrBoom rendered through NVIDIA Wayland with generated refresh60. Its maintained report and ten supplements passed; the outer numeric tool exit was not exposed.
- Fresh1280×720/120 stock-X11 acceptance exited0 with complete evidence and automatic cleanup. Supported MrBoom-only userdata XML preserved the stock command/placeholders and selected SDL X11 only in its launcher/RetroArch subtree. An authenticated X11 window joined the original mapped core actor.
- Generated numeric120 passed with fixed producer geometry/rate. System/folder/game overrides resolved117/115/113; explicit config plus ordered appends resolved99 while preserving user settings.
- Direct review saw the real stock title, complete returned ES and both NoCore menus. Initial ready captures were partial/Loading-theme frames, not complete theme-readiness proof.

### Verification and retained lessons

- Final applicable source verification recorded3,080 passes, one CAP_SETPCAP skip and80.84% independently audited application-line coverage. Whole-project statics and final570-file hooks passed without changes.
- An equivalent real EGL pair established that global GLX preload broke native GLES resolution. Native loader assembly no longer adds that preload; legacy assembly stays unchanged.
- Independent inspection now pins current owned-session actors and authenticated container init without treating init as an app credential. Late-created frontend membership is inspected at acceptance, not inferred from an earlier snapshot.
- Empty semantic targets retain ownership without claiming delivery readiness. Explicit zero force-feedback capacity avoids implicit kernel EV_FF; exact stock-extension/kernel controls demonstrated that mechanism.
- One earlier720 case failed independent keyboard inspection despite passing app captures. A later unchanged case passed, but original failing operands and cause remain unknown. An earlier120 `gl_sdl` log did not establish an X11 window; that failed join remains failed.
- One successful stock-X11 run failed automatic cleanup because exclusive diagnostic receipts reused a filename. Separate guarded recovery proved absence but did not make it pass. The final fresh run used action-specific receipts and completed original cleanup automatically.
- Final independent barriers proved owned input/container/lobby/home/reservation/fixture/initializer absence. Protected resources, configuration, recovery and unrelated activity compared equal, normalizing only unordered Mounts. Legacy artifact retention remained deferred.

All six scoped criteria were accepted. See [startup findings](../research/native-frontend-startup.md), [X11 selection](../research/retroarch-x11-context.md) and [dependency findings](../research/native-display-dependencies.md). These results do not establish measured120FPS, cadence, tear-free delivery, full MrBoom lifecycle, physical Moonlight input/video or heard audio. Ticket05 owns full input/menu/exit behavior; ticket09 owns final-image qualification.
