# 09: Final v44-v3 qualification and Moonlight acceptance

**Status:** Done

## Parent

[Batocera v44-v3 upgrade with shared runtime and release tags](../spec.md)

## What to build

Qualify a normal official v44-v3 image after tickets01-08, including complete stock/SHARE preservation, installed stock Python3.14 checks, native LabWC and stock-selected X11 startup, isolated state/refusals, input and emulator acceptance. Keep upstream binary revision unknown unless established; do not substitute project hashes or experimental overlays for exact-image evidence.

Use the maintained [qualification coordinator](../../../../../src/batocera_gow/host/qualification.py) and [emulator contracts](../research/emulator-qualification.md). Required coverage includes frontend, five receivers, eight diagnostics, all nine emulator variants, independent DuckStation OpenGL/Vulkan, selected Xenia fresh/warm/cold behavior and MrBoom stock menu/exit. Include 720p60, 1080p60, fresh numeric120, real adapter/cap/refusal and timing precedence.

Require a regression upstream of Moonlight keyboard/pointer ingress, through native and X11 consumers, alongside stock gamepad shortcuts, exact-once/disjoint routing, focus and held-input withdrawal. Add a separate beta v44 app/runner/home only with scoped authorization. Operator observations remain separate from machine evidence.

Preserve original43.1 deployment/home/image/alias, libraries, pairing material, independent root-only recovery snapshots and driver/audio recovery. Retain compact exact-image evidence and Docker recovery before43 rollover. Publication, service interruption and catalogue mutation require their own permissions.

## Acceptance criteria

- [x] All tickets01-08 changes are complete before the final normal build. Normal build preservation and exact-image provenance pass, and applicable complete local/static/coverage gates, packaged production checks and `pre-commit run --all-files` have actual retained evidence. Build IDs and intrinsic image identities bind results without project hashes or a source-freeze gate.
- [x] The exact final v44-v3 image passes normal packaged ES/native/X11 startup, state/account/ownership refusal and repeated owned-home checks without changing stock payload or production43.1 state.
- [x] Frontend, five receivers, eight diagnostics and every named emulator row have actual complete image-bound results, including renderer/input/original-exit/launcher/cleanup evidence and the specific DuckStation, Xenia and MrBoom contracts above. No missing-media, skipped, blocked or not-run row is counted as required coverage passed.
- [x] Actual720p60 and1080p60 acceptance plus fresh120 numeric propagation, effective timing precedence and real resolution-adapter/cap/refusal behavior are recorded without unsupported cadence or4K claims.
- [x] A separately authorized beta v44 entry exists only after real launch proof, with independent runner/home and preserved unrelated configuration. No existing43.1 app/home/image or release alias is replaced, and no broad profiles rewrite is used.
- [x] The operator signs off actual Moonlight video, heard audio, keyboard navigation/typing, mouse interaction, gamepad gameplay, stock menu/exit and reconnect on the exact repaired v44 image, or through the parent's explicitly approved E→F carry-forward exception after its unchanged-behavior condition is proved. Server evidence, actual tested image and carried-forward acceptance remain distinct; unreported client details are not fabricated.
- [x] Independent owned cleanup, protected configuration/app preservation and Wolf/API/audio health are recorded. Failures, media gaps, evidence-transfer/hook errors and explicit deferrals remain truthful; no family activity was stopped or infrastructure repaired without permission.
- [x] Compact private source/runtime/stock/qualification evidence and recoverable exact v44 Docker image remain available for tickets10/11 despite automatic single-output retention. Existing testing/operational docs record actual outcomes, recovery and any limitations without exporting private or unlicensed assets.
- [x] A maintained regression starts upstream of the formerly filtered parent keyboard/mouse boundary and observes real native/X11 consumer input. Failure-before/fix-after evidence covers keyboard press/release/modifiers, pointer movement/buttons/scrolling and supported modes, source disjointness/no duplicates, concurrent stock gamepad shortcuts, focus and held-input disconnect/release. Final-device-only injection or interface discovery cannot satisfy it.

## Blocked by

- [06: DuckStation compatibility and renderer qualification](06-duckstation-qualification.md)
- [07: Xenia compatibility and native acceptance](07-xenia-acceptance.md)
- [08: Versioned publication and matching delivery receipts](08-versioned-publication.md)

## Progress

### Delivered qualification

- Normal no-overlay v44 qualification passed all11 machine cases, five receivers, eight diagnostics and twelve upstream-to-consumer parent-input cases with zero required skips. Supported independent MrBoom/Xenia/xemu visual reviews and strict retained-proof consumers completed acceptance; original raw CLI1/unreviewed reports were not rewritten.
- Full frontend and MrBoom passed1080p60 and fresh720p120. Adapter query/apply/state, concrete/AUTO refusals, stock cap/set/restore and effective timing precedence passed. Numeric120 and native refresh0 do not establish120FPS, tear-free presentation or4K.
- Installed stock Python3.14.5 checks, fresh/repeated owned state and nine release/account/foreign-owner/symlink refusals passed. Repeated selected file bytes/metadata were compared; ACL/xattr equality and recursive production-home integrity were not established.
- DuckStation provider observations are bracketed actor/provider evidence, not atomic or exclusive GPU-use proof. Reviewed xemu pixels show a selected guest publisher intro; Xenia shows START-to-sign-in transitions. Neither establishes3D gameplay or physical-client delivery.

### Repair and client acceptance

- The first operator attempt found working gamepad but broken keyboard/mouse. The former seat filter removed parent ingress, which final-device-only diagnostics had not tested. The repair keeps native parent keyboard/pointer disjoint from stock-final evdev input and adds a narrowly scoped pointer library. [Client-input research](../research/client-keyboard-pointer.md) records the cause and accepted design.
- Real native/X11 controls cover press/release/modifiers, absolute/relative pointer, buttons/scrolling, exact-once/no-reflection routing, concurrent Guide actions, focus, abrupt source loss and final withdrawal. Parent-display destruction fails closed; it is not successful stock completion or Moonlight reconnect.
- Installed library source, public headers, notices/licenses, offline rebuild and modified replacement loading were verified. The owner approved LGPL-2.1-or-later only for that library; image-wide redistribution clearance remained a separate publication gate.
- The operator physically tested the repaired predecessor and reported working keyboard, mouse and the handful of emulators tried. Titles/modes, heard audio, typing and reconnect were not enumerated. An installed comparison proved no material behavior change to the final ticket09 candidate beyond optional-inspector exit handling, satisfying the explicitly approved carry-forward exception. This was not a second physical test.
- Separate scoped activation preserved beta v44 runner/home and original43 selection. Authorized restarts had real interruption/recreation effects; later settled Wolf/API/Pulse checks passed. No unchanged lifetime, audio-rate or heard-audio claim follows.

### Verification and retained limits

- The final ticket09 source gate passed3942 tests with one capability-dependent skip and80.05% application-line coverage, plus whole-project types and stable all-files/maintained-additions hooks. Normal build, stock/SHARE preservation, installed checks, transfer and exact Docker recovery passed.
- Earlier overlay experiments, missing-receipt/driver failures, readiness failures and cleanup failures remain failures, not final acceptance. Optional-actor inspection races were corrected with pinned-lifetime controls; original historical missing-path attribution remains unknown. [Readiness research](../research/native-readiness-failures.md) retains those limits.
- A supplemental DuckStation cleanup failed unclassified; later independent absence/health did not rewrite it. Scoped raw mount-order/Pulse-number differences were classified separately. Selected protection surveys are not comprehensive home/recovery audits.
- Exact Docker image and compact per-image records survived archive rollover. Unproven historical retention remained deferred. Ticket10 later rebuilt/requalified affected44 shared sources and obtained fresh direct44 operator approval; this ticket's earlier carry-forward is not that later evidence.
- Done after independent review and stable closure. Publication and further interruption were not authorized by this completion.
