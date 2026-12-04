# Research: native receiver cleanup observation

Privacy note: `/srv/roms` and `/srv/bios` replace observed host media roots.

## Question

Which sub-operation caused ticket10's original `stop_lobby: native/unclassified` failure? If the explicit stop endpoint was reached, what exception, curl exit, HTTP status and response did it produce?

A successful later cleanup cannot answer that historical question. Conclusive attribution requires the actual failing branch or response, not a Wolf stopping-event log or subsequent resource absence.

## Context

The owning [Ready specification](../spec.md), [exploration](../explore.md) and [ticket10](../tickets/10-v43-regression.md) require rebuilt43.1 regression qualification while protecting production43.1 and accepted v44 F. The exact rebuilt43 candidate is `sha256:83f529a2d7534f7351e44242669e84ea668102cb525d14a041ab296cda59a88c`, build `40d5314cfedd40909fd4ba544b7c844f`. Its ordinary build manifest and resident full Config/RootFS identity are retained.

The original ordinary receiver/session result remains failed. Its five receiver assertions passed, but cleanup did not. Prior cleanup research established that the discarded exception/HTTP response could not be recovered from the saved report. A separately authorized exact-pin manual removal cleared only its retained reservation; independent closure did not turn the original failure into success.

The coordinator then authorized one temporary cleanup-observer experiment, not a product fix or ordinary acceptance. No service, catalogue, Nix/Compose, registry, production-state or application-image change was authorized.

## Method

Read the maintained transport, remote ownership/API/cleanup and preparation lifecycle sources, their existing public cleanup contracts, and pinned upstream Wolf source. Used host Python3.14 with the existing exact resident stock-Python3.12 application image on the NVIDIA570.195.03/CUDA-NVENC host.

The temporary adapter observed only `stop_lobby` requests through the existing SSH helper delivery. It retained the unchanged helper response and a bounded private stderr envelope. In the transient helper only, two observation calls ran before original exception sanitization and after command completion. Wrappers recorded action, command/endpoint phase and exits without saving requests, owner tokens, PINs, environments or unrelated API payloads. Existing ownership validation, return schema, failure classification and deadlines remained in force. The consumer received no source/helper overlay.

If the exact owned `lobbies/stop` request were reached, the adapter would use one `curl --fail-with-body` request plus an HTTP-status trailer, stripping the trailer before the original stdout limit and caller handling. Retained body, stderr and traceback caps were64KiB,8KiB and16KiB with explicit truncation fields. No retry or second stop request was added. This HTTP/body path and exception-capture branch were not exercised by the actual successful request. Nonexecuting methods and observer admission retain the details and static preeffect admission.

The first fresh preeffect comparison stopped before native allocation because three directory mtimes differed from the historical selected-home snapshot. Read-only discrimination found only the selected home, `userdata` and `userdata/system` directory mtimes changed. All observed file fields/bytes, path sets and identities were unchanged. The actor remains unknown. Current activity recorded one unrelated session and lobby. The coordinator reviewed these facts and authorized a new immediate preeffect baseline, without repair, attribution or an idle-only gate. The original failed preflight remains intact. The reviewed preflight rechecked protection, exact-resident identity, health and free native ownership. Fresh before/after protection still compared every selected-home field, including directory mtimes.

Ran exactly one existing720p60 `session.run("receivers")` through `open_native_session`, using resident reuse and explicit read-only `/srv/roms` and `/srv/bios`. No frontend, transfer, rebuild, matrix, source/test edit or full gate ran. Independently collected terminal ownership/protection/health observations. Directly compared446 maintained source/test/build-asset files and modes,6,282,220bytes, without hashing. Compared six original failure artifacts byte-for-byte. Removed the uniquely owned transient driver/helper sources after evidence; no remote helper file had been created.

## Evidence

- The actual experiment ran07:22:30.953943 to07:22:55.093233UTC on2026-11-29,24.139270seconds. Preparation reports exact resident reuse. The receiver report passes with evidence and cleanup complete. This is diagnostic-only, nonqualifying evidence.
- The single observed request exits0 and retains exactly `{"ok":true,"result":{"already_absent":true}}`. Its snapshot's `sessions` and `lobbies` curl commands and five Docker operations all exit0. No exception is captured. `lobbies/stop` is not dispatched, so there is no stop HTTP status/body to report. The final observer phase label follows snapshot completion; it does not establish that the later identity-validation branch ran.
- The maintained receiver report records five passed receiver checks and a passed `stop_lobby` attempt marked `already_absent`, about0.465980seconds under its unchanged15-second call ceiling. Owned lobby/container absence and state removal pass.
- The maintained session report has cleanup complete, no session error and no retained reservation. Its aggregate remains failed because the full required matrix was not run. No new manual reservation cleanup was needed.
- Independent closure passes every recorded check. Test-runs is empty; owned case containers, API resources, homes and collectors are absent; no save/load process remains. Configuration bytes/metadata, profiles/apps, selected homes, recovery metadata, volumes/images and all preexisting container records are preserved. The preexisting session and exact lobby identity remain. Wolf retains its actual ID/image/start and is Running; four APIs and nonempty Pulse queries succeed; driver remains570.195.03. Candidate full Id/Config/RootFS, local43/F, canonical43 and F's recovery manifest/index remain valid. Direct source/file-set and original-failure comparisons pass. This is not a recursive production-home audit, heard-audio observation or client acceptance.
- Maintained [`stop_lobby`](../../../../../src/batocera_gow/host/native_remote.py#L2107-L2130) first validates owned state through dispatch, then takes a snapshot. It already returns `already_absent` when that snapshot lacks the exact lobby. Otherwise it validates name/profile/runner before posting the PIN-bound stop. [`main`](../../../../../src/batocera_gow/host/native_remote.py#L2232-L2286) and [`SSHTransport.request`](../../../../../src/batocera_gow/host/native_integration.py#L229-L271) discard the underlying exception in ordinary operation, explaining the original evidence gap without identifying its cause.
- At deployed Wolf revision `2438f657400a304fd4d3ac485399d568a99d9975`, the [stop endpoint](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/api/endpoints.cpp#L465-L537) returns HTTP500 for `Invalid lobby ID` or `Invalid PIN`, and HTTP200 after firing the event. [Runner completion](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/sessions/lobbies.cpp#L130-L155) independently fires the same stop event. The [event handler](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/sessions/lobbies.cpp#L275-L302) logs stopping and removes the lobby. That log is not proof of explicit HTTP dispatch.
- Official [curl documentation](https://curl.se/docs/manpage.html#--fail-with-body) distinguishes retaining an HTTP error body while still returning22 from ordinary `--fail`, which discards the body. It does not establish that any HTTP error occurred in this experiment.

## Findings

Honest nonreproduction. This run reached the existing successful snapshot-absence branch. It did not reproduce the original `native/unclassified` failure and did not execute the explicit stop endpoint or exception observer.

The original failure's exact sub-operation remains unknown. A snapshot-to-stop disappearance followed by HTTP500 is consistent with maintained/upstream source, but it is still an inference. Snapshot/API/Docker/Pulse failure, ownership or lobby-identity refusal and another NativeError remain unresolved alternatives. The new observed absence does not distinguish those historical explanations.

No evidence-backed permanent fix follows. Do not suppress arbitrary stop errors, widen deadlines, add retries or promote the original failed receipts. The instrumented pass is not ordinary frontend/receiver acceptance.

## Dead ends / failures

The historical selected-home comparison initially refused before allocation. Its result remains failed; only the coordinator-reviewed directory-mtime disposition permitted a fresh baseline. No home content was reverted or repaired.

The one authorized case did not enter the failing branch. No second case, stop request, body-recovery request or native rerun followed. The unused diagnostic branches are methods, not observed failure-path verification. Earlier transfer failures and the original receiver cleanup failure remain unchanged.

## Reusable artifacts

The diagnostic-only observations above cover preflight drift, observer admission, the exact successful request, session cleanup and independent closure. They do not exercise the unused exception or HTTP-body capture branches. No owner token, PIN, private title or ROM/BIOS payload is copied into this record. Transient executable helpers are removed; the application/source trees are unchanged. Historical private records are not required to interpret these findings and are not public proof.

## Decision impact

Release native/input/diagnostic ownership to the coordinator with no retained reservation or owned runtime resource. Ticket10 stays In progress. Legacy MrBoom/Xenia/eight-diagnostic coverage, full local/static/coverage/hooks and rebuilt43 operator sign-off remain separate required work.

The smallest next discriminating evidence is a genuinely failed `stop_lobby` request retaining this bounded pre-sanitization branch and, if reached, its exact HTTP result. Obtain it only within a separately authorized subsequent scenario, not an automatic repeat-until-failure loop. A deterministic public `Operations.dispatch` transcript can test the hypothesized snapshot-to-HTTP disappearance at the [existing lobby-stop contract](../../../../../tests/integration/local/test_remote_operation_contracts.py#L1302-L1348), but a synthetic failure cannot establish the historical cause. Any proposed fix must preserve the [independent-stop-failure contract](../../../../../tests/integration/local/test_native_integration.py#L4802-L4813), ownership/refusal behavior and original failures, with a focused failing-before regression and separately reviewed ordinary changed-path smoke.

## Follow-up questions

Which exact operation failed in the original ordinary cleanup, and was `lobbies/stop` dispatched at all? No retained evidence answers that yet. No permanent product change is authorized by this nonreproduction.

## Selected43 receiver pre-app seed ordering,2026-11-29 10:19UTC

### Question and method

Why does the new normal43 receiver container disappear about three seconds after starting, before any receiver or eight-phase evidence is published? The earlier unknown83f `stop_lobby` failure above is a different failure and is not attributed by this experiment.

The new exact image is `bf541b81fa763b2f7c4768f983a66abedb15414e78bf9529938013308c4f217d`, build071e12a4021f4df38228e85efcf8eac6. Maintained resident reuse and ordinary720p60 frontend pass. The single ordinary receiver attempt then reaches `Discovery phase deadline expired` at its unchanged120-second startup boundary. Retained startup observes the owned container first running with supervisor/input-worker roles, then absent about3.75seconds later. Five receiver rows and eight diagnostic rows are all not-run. Cleanup succeeds, including `stop_lobby`'s already-absent branch; no reservation remains. The failed report has no consumer/root receipt or receiver capture.

Bounded original Wolf logs establish start10:09:27.276985 and stop10:09:30.631079, not the application's exception or exit code. Auto-removal leaves no original console. After fresh independent protected-state and absence checks, the coordinator explicitly authorizes one diagnostic-only unchanged-image/runner/deadline receivers attempt. Existing exact-owner read-only Docker console and event observers start before creation. Their original240-second,4MiB console and262144-byte event bounds remain. There is no source/helper overlay, input substitution, extra application command or later emulator case.

### Actual evidence

- Original ordinary failure remains interrupted and evidence-incomplete. Frontend capture review is separate limited server rendering evidence.
- The diagnostic console retains the actual10:14:59.369967 failure: `gow-input-transport: [Errno 2] No such file or directory: '/proc/self/fd/6/transport-request.json'`. No Python traceback is printed by the supervisor's ordinary error handler, so none is invented.
- Exact-owner events independently verify the container/image/owner and retain Docker die exitCode1, no observed OOM event and destroy. The130-byte console is untruncated, follower exit0; both SSH observer clients exit0. This diagnostic also fails startup, rather than becoming a replacement ordinary pass.
- Neither actual timing stream dispatches `seed_transport`. No receiver action or eight-phase invariant is exercised. No MrBoom/Xenia review or emulator variant is run.

### Source-owned causal chain

Source coordinates in this checkpoint describe the then-current layout. The current-file links omit obsolete line fragments after the complete runtime split; the historical method names, coordinates and causal finding remain unchanged.

[`Broker.run`, historical line835](../../../../../src/batocera_gow/runtime/input_transport.py) calls `open_diagnostic_control` before spawning the application. [`open_diagnostic_control`, historical line1031](../../../../../src/batocera_gow/runtime/input_transport.py) admits the selected43 diagnostic command and immediately calls `transport_binding` at1046. [`transport_binding`](../../../../../src/batocera_gow/runtime/native_transport_diagnostic.py#L238) requires the actual root-seeded `transport-request.json` and renewable lease.

The host [`Coordinator._ready_case`](../../../../../src/batocera_gow/host/native_integration.py#L3667) first waits for startup collection and inspection at3672-3676, then dispatches `seed_transport` at3688-3693. The unchanged remote [`_seed_diagnostic`](../../../../../src/batocera_gow/host/native_remote.py#L1301) binds the live exact container init, pidfd, immutable environment and pinned root control directory before writing that request. Thus the legacy pre-app consumer demands a request whose producer is only reached after application readiness. The observed missing request and absence of any seed call establish this startup ordering conflict. It is not a stock/NVIDIA/Wolf/audio failure, failed eight-phase behavior or evidence for relaxing credential/lease guards.

### Closure and decision impact

Final independent closure passes all recorded checks. Both ordinary cases and the diagnostic container/lobby/state/reservation are absent. Followers are settled; complete privileged process observations find no save/load/gzip/owned observer actor or visibility error. All139 post-arrival full images, normalized containers, volumes, scoped protected configuration/homes/recovery, effective profiles/apps, same Wolf identity/start/Running, successful Pulse queries and driver are preserved. Local83f and new image remain exact; current canonical manifest and settlement-to-final TAR stat remain unchanged. This is not a recursive production-home audit, per-sysname kernel absence proof, physical input/audio acceptance or recovery of missing pre-transfer TAR bytes.

Release native ownership with no owned reservation. A fresh source-fix worker must correct this actual producer/consumer readiness ordering through maintained lifecycle seams while preserving exact root-owned request/init/pidfd/lease authority and44 behavior. The regression must begin before the host seed exists and cross the real ordering boundary, rather than pre-seeding a passing fixture. Packaged changes require a fresh normal43 image and affected44 rebuild/requalification; do not retry this image, inflate startup limits, fabricate a request or promote diagnostic evidence. Original transfer receipt failure and original ordinary receiver failure remain failed. Full suites/hooks and physical gates remain later coordinator work.

### Additional source-only44 exposure

Coordinator review identifies a second owning-boundary issue, not an observed44 failure. The host emits the same exact receiver command and `GOW_NATIVE_TRANSPORT` on44; [`open_diagnostic_control`, historical line1043](../../../../../src/batocera_gow/runtime/input_transport.py) then unconditionally raises `PermissionError` for every non43 selection. Selected44 must leave that control to its existing stock-shortcut service rather than enter the legacy control path.

The existing [`tick_diagnostic`, historical line1109](../../../../../src/batocera_gow/runtime/input_transport.py) already performs the same real `transport_binding` check before granting any legacy diagnostic authority, followed by pinned admitted-child/start/executable checks. Preserve that authority-time barrier. The next worker should exercise both profile startup paths and actual pre-seed ordering without new host waits, retries or a protocol redesign. No44 runtime failure, fix or regression-test success is claimed by this source-only observation.

## Source fix and local startup proof,2026-11-29 10:35UTC

The fix is confined to `Broker.open_diagnostic_control`. It still requires the exact receiver command and an immutable supported packaged selection, and rejects unsupported diagnostic modes before app spawn. Selected43 creates its root-owned legacy socket without reading a request that cannot exist until host readiness. Selected44 returns without creating, rebinding or closing the stock shortcut service's endpoint. Ordinary commands without diagnostic opt-in keep their existing path. The host's readiness inspection and exact live-container/init seeding remain unchanged.

This does not defer authority validation beyond its existing boundary. `tick_diagnostic` still checks the real request/lease on every command, then admits only the actual credential-pinned installed receiver in the Broker's live process tree. `TransportDiagnostic.guard` still checks the pinned binding, receiver, Worker, same final/admission and context through each operation and terminal withdrawal. The44 shortcut service retains its own per-request receiver binding, ancestry, executable, credentials and lifetime checks. No Worker message, startup wait/retry, dummy seed, stock patch or alternate runner was added.

The new regression calls public `Broker.run` through its existing process factory. It starts a real Worker stand-in and an actual UID/GID1000 capability-free receiver, waits for that child's readiness with both request and lease absent, then supplies grants from the separate host observer. Real credentialed Unix requests are refused while unseeded, with unsafe file mode, with an expired lease and after changing the grant. A valid post-ready43 grant reaches the exact-owned-source preparation barrier, which correctly refuses absent uinput resources. A valid44 grant creates the modeled kernel pad through the unchanged stock shortcut service, whose exact socket inode survives Broker shutdown. Both children exit/reap; listeners, pins and owned sockets close. Static invalid-mode/profile controls still refuse before app creation.

The startup fixture models installed runtime/executable paths, the unavailable PID1 namespace identity and device discovery. Its44 pad is an exclusively owned file/FD at the kernel creation boundary, not a real input device or compositor. Its Worker is a harmless real child, not an XTEST or GPU claim. Existing authority-only fixtures intentionally begin preseeded and do not establish startup ordering. Their complete43 consumer/root eight-phase flow and strict host receipt reductions remain separate coverage, now run alongside the new preseed startup regression.

Observed hostPython3.14.0 proof is retained privately:

- The two startup cases fail before the product fix at the actual missing request on43 and unconditional non43 rejection on44, before app creation. They pass after the fix.
- The final focused run passes137 controls, with coverage disabled, including complete legacy eight-phase/root/consumer receipts, real credential/ancestry/executable/FD/refusal controls, ordinary Broker shutdown and selected44 retained-parent requirements. Separate actual child/socket smoke exits0 on both profiles with empty stderr and closed root FDs.
- Two intermediate commands remain failed. The first reaches116 executed items but fails during pytest's historical numbered-directory garbage collection. A uniquely owned but long repository-local base then passes136 and fails one existing Unix-socket fixture at Linux's pathname limit, followed by an unclosed-socket warning. A fresh short owned `/tmp` base fixes only invocation isolation/path length; no warning suppression, old-state deletion or product/test guard change is used.

Review of the actual startup, host producer and both authority consumers finds no removed authority boundary. This is source/local proof only. The earlier ordinary native failure and causal diagnostic stay failed. Current `bf541…` and accepted F predate this change, so normal43 and affected44 rebuilds, preservation/installed checks and real native requalification remain required before promotion. Full suites, coverage, statics, formatters, hooks, GPU/input/client acceptance and any further native effects were not run in this tranche.

## Reachability correction,2026-11-29 10:44UTC

The earlier "Additional source-only44 exposure" finding and the44 claims in the10:35 proof above were wrong. Actual `input_transport.main()` loads the packaged selection and directly execs the application for `stock-labwc`, without constructing Broker. The44 fixture directly constructed a legacy Broker and started a modeled Worker, an unsupported production construction. Its failure-before/pass-after observations and the137-pass snapshot remain historical evidence, not proof of a44 production regression or repair.

The bounded correction removes that44 fixture branch and the unnecessary44 no-op from `Broker.open_diagnostic_control`. The method retains applicable legacy selection and static-mode refusal. Its only startup change is deferring the post-ready binding read to the existing per-command `tick_diagnostic` validation. The actual44 main and stock shortcut service are unchanged. No duplicate test for unchanged44 dispatch is added.

The retained startup regression observes real application readiness before either request or lease exists. Its valid post-ready request crosses the actual Unix credential boundary with a live pidfd-backed admitted receiver and Worker. The fixture independently reads the real binding and observes those owned process pins. Preparation still fails with no diagnostic owner, transport or sources when actual input devices are absent. It no longer asserts incidental exception wording. Existing complete43 root/consumer eight-phase controls supply the positive device-backed modeled flow; startup does not claim native device allocation or compositor operation.

This remains source/local proof only. Normal43 and affected44 installed/native qualification are still required for the wider shared-source changes. Currentbf43 and accepted F predate these edits; the earlier ordinary/native/transfer failures remain failed. Currentbf43 on both hosts and its local TAR remain previous-source recovery, old83 is retired, and accepted F/E/original43 are untouched.

## Actual held-cookie inspection defect,2026-11-29 11:30UTC

Normal build01929b6 supplies exact43 image `fddcf88c05183…` on both hosts with the current local TAR. Its actual ordinary frontend passes with cleanup/evidence complete. Receivers fail initial packaged inspection with `unknown-diagnostic`; five receivers, eight phases and nine emulator variants have not thereby passed. The pre-app seed defect is no longer the observed blocker. Original failures remain failed.

One finite unchanged-image observer retains the actual installed exception: `Legacy transport Worker display is unauthenticated`. At that same observation, root status is ready/connected and has exactly one actual final source and a pinned live Worker. The proposed missing-source/bootstrap-order explanation is disproved. The installed inspector incorrectly requires startup `DISPLAY`/`XAUTHORITY`; actual `Worker.run` opens the root-selected authority, gives XTestSink `/proc/self/fd/<fd>`, then sends ready while retaining that FD until final cleanup.

A separate finite positive-predicate observation uses actual installed `open_authority` on unchanged fdd, not patched source. The pinned Worker's PID, parent and start agree before/after; the validated uid1000/mode0600 cookie has exactly one live matching Worker descriptor, identified by device and inode. No cookie bytes are read or exported. This distinguishes the authenticated contract but does not turn the original case into acceptance. Original case still fails; cleanup passes and independent owned-absence/health closure passes for all four cases observed so far.

The narrow diagnostic correction validates the same root-selected private cookie through existing `open_authority`, holds the opened descriptor and requires exactly one matching device/inode FD on the pinned ready Worker. It does not set environment variables, change Worker/host protocol or defer full inspection. Existing final-reader/creator, lifetime, selected release, geometry and final process/node identity guards remain. The existing foreign-input helper refusal is translated to the bounded legacy final-reader category. All eight legacy DiagnosticError categories now have stable privacy-safe inspection codes.

The causal no-environment case fails before the correction. Final filesystem/process-boundary cases pass19 controls, including unsafe/missing/foreign/duplicate cookie, wrong metadata/display, unready Worker, missing final/creator, lifetime, final node/reader, bounded environment and changed snapshot. Each legacy failure category is checked through public `native_checks.inspection`. The broader causal/real socket and owned-process smoke passes129 controls in14.94seconds with coverage disabled. Two intermediate fixture/classification failures remain retained. Exact commands, direct review, installed positive evidence and limits.

Before another costly build, coordinator authorizes the nine independent ordinary emulator cases on exactfdd because those requests do not enable `transport_diagnostic`. This is previous-source consumer research only; it cannot satisfy current-source/final-image acceptance. Required normal43 and affected44 builds, all final-image receiver/eight/emulator/mode/input qualification, final local gates and physical43 acceptance remain outstanding.

## Exactfdd consumer experiment and settlement,2026-11-29 11:43UTC

The separately authorized maintained ordinary consumer experiment passes seven variants with complete case evidence and cleanup: NES, SNES, MegaDrive, Atari2600, DuckStation OpenGL, DuckStation Vulkan and xemu. MrBoom fails the unchanged startup transition deadline; retained failure capture renders its stock title/player-selection frame. Native consumption remains untested; actual probe reports `TransitionError` and forced emulator teardown. The independent gameStop receipt is unavailable after this failure; that is not evidence of its root cause. The serial method stops, so Xenia is not-run. No unchanged retry occurs, and no exactfdd result is relabeled current-source acceptance. Private outcomes and concrete resume.

Independent closure observes all twelve experiment/receiver/frontend cases absent, no owned test-run/reservation and unchanged protected config/APIs/Wolf/Pulse. All remote image records remain exact. Maintained reference scanning, actual namespace attribution, direct firmware-source bytes/metadata and no-container-mount proof permit removal of only the six owned firmware copies and scratch view. Original licensed sources remain unchanged. Exactfdd is still local+remote+current TAR; oldbf remains local-only. The initial wrong scanner context and unsudoed local Docker observer failure remain retained, with distinct corrected observations, not an infrastructure change or erased failure.

Coordinator direct source review approves the narrow cookie diagnostic correction for a subsequent build only. No changed-image proof or physical43 acceptance follows. The next source/runtime investigation must use the actual retained MrBoom transition evidence before any finite distinguishing diagnostic, rather than assuming a hook or stop-receipt root cause. Batch an actual justified fix with the approved inspector change before the next normal43 image, then requalify both affected profiles and all original gates.

## Current3dc native and exact recovery settlement,2026-11-29 15:30UTC

Ordinary normal43 image `3dc2668daf4c…` passes actual frontend rendering and
five individual receiver event cases, but the later eight-consumer diagnostic
fails its reused44 capability-bound predicate. Separate MrBoom and Xenia
cases remain failed. Each independent native closure observes no owned
container/home/reservation/route. Six exclusively owned firmware copies and
their view are removed only after privileged reference scanning and direct
original-source byte/metadata comparison. Full protected image/state and
selected config/API/Wolf/Pulse preservation pass. No unrelated family session,
licensed source, profile, catalogue or service is changed.
Actual case closures.

An initial remote capacity refusal stays failed. Explicit authorization then
admits only superseded REMOTE4a retirement, nonforce/no-prune, retaining LOCAL4a
until the later separate grant. The raw Wolf closure remains false for Mounts
array order only; a fresh full-record/multiplicity normalization preserves every
mount field and establishes unchanged protected state. One900-second/32GiB
bounded continuous save/gzip/load transfers current3dc, with all stages0 and
full Id/Config/orderedRootFS equality in both stores.

At the later settled native boundary, explicit additional authorization admits
only LOCAL51f and LOCAL4a retirement after fresh privileged
process/thread/mount/FD/maps/loop/reference/layer guards. Remote51f is complete
exact recovery before local retirement. Current3dc has exact full
Id/Config/orderedRootFS in both stores and its preserved current TAR/manifest;
the original official input is preserved. This deliberately relinquishes the
last old4a binary, not its compact failed evidence, and does not qualify3dc.
Both exact nonforce/no-prune removals exit0. Optional20builder cleanup is
deferred and no builder/cache branch is removed.

Independent closure preserves all other complete local images, four containers
and eleven volumes, plus all139remote images/79containers/107volumes,
including F/E/original43/remote51f, original local rollback/Pulse/backup/current
Wolf, recovery and selected config/API/audio state. The local4a raw aggregate
remains false solely because the protected builder's human-readable
`CreatedSince` advances44→45minutes. Its exact before/after full rows are
retained; authoritative complete image/container/volume records pass without
field exclusions or rewriting the raw failure.

Measured available space is113220136960bytes and56176744inodes on project,
`/docker/daemon`, `/tmp` and `/nix/store`, each above unchanged floors. They
share one filesystem, so the observed21777166336-byte/185030-inode increase is
not additive or exclusively attributed. A subsequent build still needs its
own fresh admission. Initial preeffect PATH/collection/shorthand-identity
refusals remain failed. No force/prune, protected deletion, remote deletion
under this later grant, restart or infrastructure repair occurs.
Compact independent cleanup proofs
and full-row classification
retain the exact scope and limits.

## Bounded3dc causal invocation closure,2026-11-29 16:04UTC

The initial driver refuses before preparation allocation; no native actor or
observer runs. Its corrected ordering admits exactly one old3dc Xenia case.
The coordinator explicitly retains existing native bridge/namespace/caps for
this one observation; only its owned request adds4GiB memory, equal memory-plus-
swap, two CPUs and512PIDs. Independent effective Docker and early kernel reads
confirm those bounds. Earlier native cases do not acquire retrospective bounds.

The observer fails admission before acquiring a pin/authenticated capture.
Original capped startup separately expires with no selected Canary. Both
failures remain failed. Observer process/SSH closure is complete; independent
inspection finds the known container, lobby, state and all integration-labelled
resources absent. Full bounded image/container rows, protected images, selected
config/API/homes/recovery, Wolf/Pulse and current3dc/TAR/manifest all compare
unchanged. No project-payload deletion grant is used, no firmware copies are needed, and no
profile/catalogue/network default, service, host, production or unrelated
family resource is changed. Terminal Docker `OOMKilled=false` does not supply
missing late cgroup peak/throttling measurements.
Separate setup and actual-native closures
retain evidence and the still-unresolved causal question.

## Private observation refusals and local proof closure,2026-11-29 16:34UTC

The8CPU/16CPU-prerequisite attempt refuses fresh actual `nproc=8` before
allocation. A separately cleared4CPU attempt starts one owned original probe
but withholds its lease when the private effective-admission helper returns
empty output. No borrowed observer, original launcher/helper or Canary starts.
Effective guest limits and late kernel statistics are not observed. Original
failed records remain; terminal Docker exit143/OOMKilledfalse and all17
independent protected-closure predicates are retained. All owned resources
are absent, current3dc/TAR and protected families unchanged.

Local method correction uses only read-only remote CLI image/negative
inspection and the existing authenticated GPU-free private-Xvfb fixture.
Complete admission controls distinguish modelled container data from actual
CLI inheritance, structured real error status and real selected/root pixels.
Private authority, server, pins and connection close; no platform guard,
application/source, service or host repair is involved.
Exact proof and closure limits
precede any newly cleared observation and do not establish game acceptance.

## Reviewed native observation closure,2026-11-29 16:42UTC

The separately cleared direct3dc observation independently admits actual
4CPU/4GiB/equal memory-plus-swap/512PIDs with maintained native bridge,
namespaces and caps. Original startup identity and inherited-cookie Desktop
join pass, but an original actor bracket becomes invalid during the
external paired-capture phase. No valid pair survives; the original failed
case and forced-teardown classification remain failed.

Actual root before/failure-boundary/after resource reads retain zero CPU
throttling, zero memory/OOM/PID limit events, zero swap and2009444352-byte
after-observer peak. They are not claimed as full-lifetime or prior-case
statistics. A separate argv-bound failure supplies no prefix wait cause.
Observer SSH/child and app Desktop/pins/scratch/host pin close. Independent
inspection finds all owned resources absent, and all17 complete protected
closure predicates pass at16:37:43UTC. Current3dc/TAR/manifest, F/E/original43/
remote51f, full image/container rows, selected config/API/homes/recovery and
Wolf/Pulse remain unchanged. No project-payload deletion, service repair,
restart or unrelated family effects occur.
Primary closure and actual causal limits
do not authorize a retry or build.

## Pre-stop diagnostic source controls,2026-11-29 17:07UTC

The authorized source change reuses the existing single bounded screenshot
child while its owner is still before owned stop. No external observer,
acknowledgment, extra application authority, lifecycle hold, lease extension,
namespace/capability/network change or new native allocation is introduced.
Root and selected captures retain original pin/window/focus/geometry guards;
partial errors preserve the original failure. Root admission failure retains
the original root diagnostic once, marked unjoined, without a second capture
attempt after a failed root read.

The64 focused controls pass under4GiB max/2GiB high/no swap/twoCPU, including
actual authenticated private-Xvfb selected/root reads and BadWindow cleanup,
owned failure→capture→stop ordering, lost-pin/error preservation and unchanged
native44 collection. Actual fixture server and child waits, cookie removal,
Desktop/error-handler restoration and pidfd closure are exercised. No native
health or protected closure is inferred from these local controls: the latest
independent native closure remains the failed16:37:43 observation above.
No image replacement, cleanup grant expansion or build follows from local
checks alone. Exact check receipt.

## Exact remote3dc capacity retirement,2026-11-29 17:45UTC

The specific grant A permits only the obsolete remote3dc copy. Fresh complete
Docker image/container observations establish no container, ancestor or shared
RootFS-layer reference. Protected configuration and four API responses contain
no old selector. The privileged maintained reference scanner observes
processes/threads, mount namespaces, open descriptors, mappings and loop devices
without unknown visibility or protected hits. A separate actual active Docker
command scan finds no use. Full old Id/Config/orderedRootFS agrees with the
retained LOCAL3dc recovery, and current6e47/local TAR plus F/E/original43/remote51f
remain protected.

The sole exact old build alias is independently pinned to3dc and removed
nonforce with `--no-prune`, retiring that remote ID. No second image removal is
needed. Independent after-collection preserves all other complete image and
container records, protected configuration/homes/recovery/volumes, full Wolf
identity/start, four APIs and Pulse. Every raw closure predicate passes.
Existing Steam/Wolf-UI activity remains untouched and is not an idle-only gate.
Available remote capacity is42,090,942,464bytes and90,989,308inodes. This is
admission for the unchanged finite stream, not proof that6e47 has arrived.
Actual guarded operation and independent closure.

The first local systemd command failed before opening the private method
because the manager used its home directory. Explicit WorkingDirectory corrects
only that invocation. No product, service, host, Docker policy or default guard
changes. Grant B is not consumed; LOCAL3dc still exists. Its later retirement
requires actual6e47 recovery in both stores and usable native
frontend/receiver/MrBoom proof with independent cleanup.

## Exact6e47 stream and family-reconnect admission,2026-11-29 17:52UTC

The existing finite continuous stream passes400.779seconds, all three stage
exits0,18,188,412,416raw bytes and9,978,397,804compressed bytes. Actual full
Id/Config/orderedRootFS agrees with LOCAL6e47. Fresh independent complete
image collection adds only6e47 and preserves every other image record.
Actual stream receipt.

The first private native admission nevertheless fails before allocation.
Its historical raw-equality comparator accidentally freezes transient family
rows across the transfer. Actual complete differences show one Steam
container replaced by the same image under its new lobby ID, the Steam lobby
changing only its ID, and one same-client session changing only transport
credentials. Corresponding Pulse sink/source rows43 become44. Every other
container/session/lobby row, protected config/profiles/apps/homes/recovery/
volumes and full Wolf identity/start agree; all APIs and Pulse remain healthy.
The stream's independent raw aggregate remainsfalse. Separate complete-field
classification
retains that failure and its exact private differences without rewriting it.

A distinct core1 invocation uses a fresh actual baseline, not a claim that the
family rows never changed. It retains protected-state/image/current-health and
owned-absence guards without requiring family byte equality. No product code,
default guard, stock, lifetime or native security contract changes. At this
record's timestamp the ordinary exact-image core cases are running, not passed.

## Exact6e47 ordinary core closure,2026-11-29 18:19UTC

Core1's frontend passes; its receiver continuation fails only the private
exclusive receipt filename. Core2 corrects that receipt writer and passes all
five ordinary receivers, then the eight diagnostic fails before preparation
at legacy Unix peer admission. Core3 proves usable MrBoom title/menu/return
and original stock exit0, but fails its separate live-default/logging gates.
Core4 Xenia fails before selected Canary startup and correctly retains an
invalid root-only capture, not a rendering pass or valid pair.

Each settled batch independently passes every15 closure predicates:
core1,
core2,
core3,
core4.
Owned cases, lobbies, state and reservation are absent before the next
admission. Protected images, configuration, homes/recovery, volumes,
containers, Wolf identity/start, all four APIs and Pulse remain unchanged.
Request plus effective Docker/kernel4CPU/4GiB/equal-swap/512PIDs, maintained
bridge/private namespaces and existing capabilities are checked before leases.
No family process is stopped or required idle.

Parent reviews the actual MrBoom mechanics separately from its failed full
row. Together with frontend/five and closure, those mechanics satisfy only
grant B's usable-native prerequisite. LOCAL3dc is NOT retired: any later
capacity-driven retirement still requires fresh exact nonuse, both-store6e47
full recovery/current TAR and every protected-state guard, followed by its
own independent closure. No other deletion is authorized.

One exact6e47 never-started, bounded local container copies four stock source
files for causal reading. It is independently absent afterward and full image
Id/Config/orderedRootFS remain equal. Source-only peer/default diagnostics and
fixture readiness changes do not modify, rebuild or relabel either resident
image. Raw historical failures and the separate earlier family-growth
classification are preserved.

## Exact33c2 first real legacy withdrawal failure,2026-11-30 00:57UTC

The new complete-runtime-split image `33c2ed11a53e…`, build `0ef14957336441a8998d7de193e06281`, passes the ONE bounded stream and exact resident reuse. Maintained720p60 frontend passes with a visibly rendered EmulationStation carousel and independent owned absence. Receivers do not complete qualification. The private before-lease envelope observer eventually raises Docker `No such object`, after the receiver container has already exited; it must not be described as initial allocation failure. Initial plus nine receiver envelope observations pass. Five ordinary receiver captures are retained, and the consumer receipt marks the first six diagnostic phases passed, `remove-final` failed and `complete` not run. No independently validated final receiver report exists. MrBoom is not reached.

Actual console at00:53:07.762925 reports `gow-input-worker: unsupported synchronization event 0:1`. X11 teardown follows; stock hotkeys is reported as a required process that exited. The retained consumer reports signal15 interruption, an SDL consumer normal-reap failure and input-service request7 refusal. Docker events independently record exit1 and destruction. These outcomes stay failed; absence is not successful diagnostic teardown. Original native outcome, console and retained consumer.

### Kernel frame, not a native private wake

The diagnostic message formats synchronization **code:value**, not type:code. Thus `0:1` is SYN_REPORT with value1, not SYN_CONFIG. Actual remote `uname -r` is6.12.63. Exact primary Linux6.12.63 [`input_disconnect_device`](https://github.com/gregkh/linux/blob/v6.12.63/drivers/input/input.c#L700-L748) calls `input_dev_release_keys` to emit real key-up events, then `input_handle_event(dev, EV_SYN, SYN_REPORT, 1)` when pressed keys existed. [`uinput_release`](https://github.com/gregkh/linux/blob/v6.12.63/drivers/input/misc/uinput.c#L754-L761) invokes [`uinput_destroy_device`](https://github.com/gregkh/linux/blob/v6.12.63/drivers/input/misc/uinput.c#L286-L307), which unregisters the input device. This establishes a legitimate kernel disconnect frame. It is not evidence that the native SYN_CONFIG completion protocol leaked into legacy.

Current [`Worker.drain`](../../../../../src/batocera_gow/runtime/input_worker.py) feeds actual evdev type/code/value unchanged to InputState, handling ENODEV only after queued records. Current [`InputState._synchronize`](../../../../../src/batocera_gow/runtime/x11_input.py) rejects every nonzero synchronization value. Read-only committed `main` has the same drain/remove/event-loop and the same zero-only synchronization predicate. Therefore this predicate is not newly introduced by the split, though the real held-final removal now exposes it. The consumer's held-final observation and subsequent SIGKILL/device withdrawal match the kernel release mechanism; no syscall-level trace was collected to attribute each actual frame beyond this matched-source explanation.

### Separate legacy lifetime question

[`TransportDiagnostic._remove_final` and `_kill_final_creator`](../../../../../src/batocera_gow/runtime/native_transport_diagnostic.py) deliberately SIGKILL the pinned final creator and close every duplicated uinput creator descriptor. Both backends use that operation. Native owns `final_child` and waits/reaps it; legacy borrows the application-owned permanent stock hotkey daemon, records `root_wait=not-child` and cannot reap it. Legacy then calls Broker.revoke and requires the original Worker to remain alive with its final reader withdrawn. No native/LabWC-only log receipt is demanded on that branch.

However, [`LegacySession._run`](../../../../../src/batocera_gow/runtime/runtime.py) treats that stock hotkey daemon as required and checks it every50ms while the probe frontend lives. Killing the real permanent daemon can therefore also initiate ordinary legacy session teardown while the diagnostic expects its consumers/Worker to survive final withdrawal. The actual required-process-exit console is consistent with this second boundary, but this run does not isolate its contribution from the earlier Worker synchronization exception. A synchronization fix alone is not demonstrated sufficient.

The next source review must preserve genuine kernel release, final disappearance, XTEST owned-held neutrality and independent FD withdrawal. Do not pre-neutralize or bypass real destruction, generically ignore unknown synchronization events, suppress required-child failures, or impose native-only final-child ownership on legacy. First specify the narrow supported SYN_REPORT contract with meaningful invalid-event/drop controls and separately resolve how the legacy diagnostic observes actual supervised teardown without inventing a surviving ordinary session.

### Independent closure and stopped scope

All13 final remote protection/health/image/manifest/TAR checks and all8 local checks pass. A separate existing absence survey binds the interrupted receiver's actual container, lobby and owned home from its effective Docker record; both cases, all owned labels, lobbies, homes and parent resources are absent. Receiver-bound terminal absence. Protected household rows need no raw-difference classification. No retry, source edit, second native run, MrBoom continuation, Xenia, Wine cycle, build, service/catalogue/publication mutation or full gate follows. Parent owns the next contract-preserving source decision.

Envelope-count correction: successful receiver records1–9 establish nine total observations including the initial check. Frontend owns index0; receiver index10 fails after destruction. The earlier "initial plus nine" wording overcounts one renewal.

## MrBoom retained bytes and bounded source continuation,2026-11-30 01:05UTC

The parent separately authorized the previously-unrun exact33 MrBoom case after complete independent receiver absence/full health. Menu-open/menu-close chords, readable helper subscription, unchanged two-second default reset, post-launcher default, original window/emulator exit and autonomous launcher0 in2.506096406seconds all pass. Parent reviewed title, Quick Menu and resumed JOIN US PNGs; no physical/gameplay claim follows. OverallFAIL and unchanged logging rejection remain. Independent remote13/local9 protection/health/recovery checks and exact case absence pass. The earlier private output-directory collision occurred before allocation; retain its failed wrapper result separately.

### GL marker is present; reducer schema is wrong

The original private launcher snapshot retains62552bytes with EOF, availability, no clipping/overflow/read failure. Decoded line570 is `[INFO] [GLCore] Found GL context: "gl_sdl".`; subsequent lines identify NVIDIA RTX3090 and actual1280x720. This proves the marker exists in the retained original stream, not a separately successful graphics gate.

`runtime/diagnostics/emulator_probe.py:4954–4955` and `5098–5101` instead match only `\[GL\] Found GL context: "([^"]+)"`. Thus live null and buffered mismatch do not show the wrong route: the maintained parser misses the stock GLCore spelling. Minimal next source action, requiring parent approval, is a single shared exact GL/GLCore marker reducer used at both seams, preserving route allowlisting, ambiguity refusal, complete-output/original-exit guards and negative controls. No broad substring acceptance, synthesized marker or graphics pass follows. The existing failed report is immutable.

### Real stock logging failure has a different operand

Original decoded lines34–64 show `/usr/bin/evmapy:8` → `evmapy/__main__.py:122`, initialization `logger.info`, then stdlib `logging/handlers.py:1004` sendEBADF and reconnect at872/883 ENOENT. Further logging records at main123/124 and multiplexer139 repeat this. Existing exact-stock source investigation in [emulator-qualification.md, stock logging prerequisite](emulator-qualification.md#ticket10-stock-logging-prerequisite-and-x11-capture-discriminator2026-11-29-1552utc) establishes the non-TTY destination `SysLogHandler('/dev/log')`, the normal stock syslog-ng boot provider and its omission in application-only startup. The traceback does not identify invalid stdout. Do not add the previously rejected logging service, PTY, capabilities, custom receiver, suppression or stock edits.

The same retained stream also contains a handled `FileNotFoundError` at `evmapy/config.py:223`, opening `/var/run/evmapy/event11.json`, wrapped by `config.load:208` and logged from `multiplexer._add_device:177`. This is the final keyboard's missing evmapy mapping, not the syslog address or evidence the emulator crashed. Pad event12 mapping loads, the daemon reports handling1device, and original launcher subsequently exits0. Keep these operands and the unchanged classifier rejection separate. No logging-cause explanation for earlier missing input follows.

### Authorized EV_SYN decoder correction

`x11_input.InputState._synchronize` now dispatches supported codes independently of undefined EV_SYN values. Integer bounds, unknown-code refusal and source-local SYN_DROPPED release/error/discard behavior remain. Linux6.12.63 [`input_disconnect_device`](https://github.com/gregkh/linux/blob/v6.12.63/drivers/input/input.c#L700-L748) explicitly releases held keys then emits SYN_REPORT1; [`uinput_release` and `uinput_destroy_device`](https://github.com/gregkh/linux/blob/v6.12.63/drivers/input/misc/uinput.c#L286-L307) lead through unregister/disconnect. The [official EV_SYN contract](https://www.kernel.org/doc/html/v6.12/input/event-codes.html#ev-syn) says values are undefined. No value1 special case or generic unknown-event suppression was added.

Consumer-visible worker regressions now exercise framed key/button/relative output with nonzero report values, actual disconnect-report1, and owned held-key neutralization on broker removal. Drop tests exercise nonzero values with affected/shared-source ownership and ignore-through-report semantics. Red8failed/1passed; corrected private-basetemp green57passed0.30seconds. Scoped Ruff/format/strict mypy pass three affected files. First all-tests-executed result remains exit1 because unrelated preexisting pytest garbage-directory final collection failed; no unknown `/tmp` deletion or warning suppression. This edit is later than33's build snapshot; no installed/image acceptance is claimed for it.

### Legacy terminal qualification plan submitted; not implemented

Preserve the first six live phases and exact consumer held/release/focus/admission assertions. Split legacy's terminal action from native's live-compositor continuation: pin the same app-owned required hotkey PID/start, creator/kernel and Worker; perform the real destructive withdrawal; observe actual required-process failure and ordinary LegacySession/X11/Worker shutdown. Do not call a surviving-Worker terminal predicate, issue a later complete request to a dead peer, renew a destroyed Docker object, reap a borrowed child, recreate the creator or delay production shutdown.

Use the existing root diagnostic's owned receipt and existing host collection/reducer to join actual terminal kernel/process/FD absence and ordinary session exit. Retain any consumer-visible final release actually observed during teardown. Process absence is not delivery proof: an unobserved final release stays missing/failed even when closure passes. Live remove-source release and decoder tests do not replace that missing terminal assertion. Whether truthful shutdown qualification with that explicit limitation satisfies the intended acceptance is a parent-review decision, not permission to mark the case passed.

Bounded implementation surface would be existing `native_transport_diagnostic.py`, `diagnostics/native_transport_probe.py`, existing host transport/lifecycle reduction and their focused tests; no production LegacySession behavior change. Keep native semantics unchanged. Reject separate private final creators or diagnostic keepalive because they test the wrong ownership model; reject swallowing required-child failure or keeping X11 alive because they change production. No plan implementation, parser edit, image build, native retry, Xenia, Wine or full gates is authorized.

## Source-only GL, terminal-fault and handled-logging correction,2026-11-30 01:42UTC

### Evidence and baseline limits

Parent authorized the reviewed bounded source tranche and then a narrow handled
logging interpretation; no endpoint/service/PTY/stock patch was authorized.
The completed main/published43 full-chain comparison establishes Broker on both baselines. Committed main's application
session does not start stock's syslog-ng boot provider; unchanged stock non-TTY
evmapy selects `/dev/log`. That source continuity does **not** establish actual
historical accepted-published stderr equivalence: no such receipt was recovered.
The original normal33 native FAIL and original62552-byte EOF stream remain
unchanged, not reclassified historical acceptance.

Exact current stock sources were read selectively from the current final TAR,
not executed through a host venv or loaded as a whole archive. Stock `logging/__init__.py:1066–1105` defines `handleError`: marker at1081,
exception traceback1082, `Call stack:`1083, caller frames outside logging,
then `Message: %r`/`Arguments: %s`1098–1100. Formatting failure is a different
block, not accepted by the new parser.

All eight retained envelopes match stock startup call sites:
main122/123/124, controller136, multiplexer148, config209, multiplexer177 and
multiplexer139. Their stdlib chain is handlers1004 sendEBADF9 → reconnect872
ENOENT2 → emit1007/reconnect883 ENOENT2. Controller129/76 catches a separate
stale-control request failure. The config201/223 FileNotFound becomes
ConfigError208 and is caught at `_add_device:175–178`; only that block's exact
pinned final `/var/run/evmapy/event11.json` operand is recognized. Pad event12
config actually loads at209. Missing final config and absent `/dev/log` are
different failures; neither is a blanket errno2 exception.

### Implemented boundaries

Both GL reducers recognize stock `[GL]` and `[GLCore]` markers and retain the
existing supported-route/unambiguous-value checks. Legacy buffered completion
still requires the actual gl_sdl route after original exit/launcher0.

`stock_termination` strips only complete, bounded, exact source-call-graph
`handleError` envelopes from its classification view for the selected legacy
contract. Original private bytes and first-envelope attribution are retained;
the public warning is `handled-stock-evmapy-syslog-unavailable`. Foreign operands,
unknown frames, malformed boundaries, additional fatal/unhandled output and
native selection still reject. Renderer/menu/owned input/default/original
emulator/window/launcher-zero requirements remain independent and mandatory.
The sanitized local fixture retains the actual eight envelope structures but
replaces private Arguments values with `()`.

Legacy final withdrawal now writes the same pinned required hotkeys PID/start,
creator copies, kernel device, Worker and publication-directory identity before
the actual SIGKILL. The durable root receipt is extended by ordinary owned
diagnostic cleanup; intent alone is not completion. It never waits/reaps the
borrowed hotkeys child or demands a surviving Worker. Root closes its own helper
reader with the existing Source close operation, without a later reset to the
dead Worker. Native's compositor/FD/log continuation is unchanged.

Unchanged `LegacySession._run:699–703` polls foreground before checking required
roles. Exiting immediately after remove-final could therefore hide the required
role's failure. After a pinned root terminal-fault response, the consumer must
actually observe final held release, then observe ordinary parent SIGTERM
within the remaining original two-second consumer budget. A phase-scoped signal
handler accepts that signal only after both proofs; early signals fail and the
original handler is restored. These two waits are passive: `input_permitted`
raises InterruptedError on absent/expired lease, so they use existing
`check_permission=False` after the destructive authority is consumed. They send
no further input or lifecycle command and do not extend teardown.

The host joins exact required-hotkeys failure logging with actual stopped/absent
owned namespace, same source sysfs absence, and metadata absence through the
same no-follow-opened publication directory identity. It does not renew a
terminal case. First six live consumer/focus/held/admission assertions remain;
actual final consumer release remains compulsory. The app explicitly does not
run a later complete request. The original eighth `complete` outcome is
host-qualified terminal completion only after all these facts and helper cleanup
pass; missing/interrupted release or exit proof keeps the eight-obligation gate
FAILED. Unchanged supervisor close signals Xwayland before foreground: absence
cannot establish XTEST delivery, and no new live success is claimed.

### Exercised source evidence and exact resume

Host Python3.14 scoped regression passes272,1181deselected in125.95seconds;
initial267pass/1failed stale aggregate-model status is retained. The later
owned-helper close passes its actual root/consumer regression separately
(1pass6.63seconds). Ruff/check-format/strict mypy pass16 changed Python files,
with the later helper close independently checked. All finite commands retain
4GiBMax/2GiBHigh/noSwap/twoCPU limits and owned short basetemps; coverage/full
suite/hooks were not run. Existing fixtures explicitly model unavailable
SDL/kernel boundaries, not live NVIDIA/uinput qualification.

Actual retained62552-byte stream smoke through a real pipe passes:
`live_gl_context=gl_sdl`, legacy termination `exited`, reasonnull and the handled
SysLog warning. No raw native result is rewritten.

This coherent batch is source-only, not installed or native-qualified.
Resume with parent integrated review, then separately scoped fresh capacity,
recovery and exact-image authorization before any normal build/runtime effect.
No Docker/SSH mutation, image retirement, Wine/Xenia, catalogue/publication or
production LegacySession/native-policy change occurred. Current33 and accepted
F/E/original43 evidence keep their original identities and outcomes.

## Source-review corrections and next build boundary,2026-11-30 02:06UTC

Independent review found two real source holes in the01:42 tranche. Formal
handled-block reduction could leave an unknown prefixed logging-error marker
while stock completion still classified exited. The generic wait helper checks
a truthy predicate before its timeout, allowing a slow positive terminal
snapshot and then a late parent SIGTERM to pass the intended deadline.

The classifier now rejects any marker remaining after exact handled-block
reduction. The finite stock call contexts and final-event operand binding are
unchanged; native remains rejecting. Terminal observation no longer uses the
generic wait helper. It binds release sampling and ordinary parent SIGTERM to
one absolute two-second nanosecond deadline, recomputes remaining time before
both IPC send and receive, rejects late positive returns and checks the captured
signal timestamp. The host checks actual start/deadline/release/stop fields,
their exact two-second separation, every sample and the prior registration set.

The final observation iterates all currently registered consumers, preserving
the original generic foreground/unfocused assertions. Normal-native-return
already stops and unregisters cover before final withdrawal. Thus the actual
ordinary terminal stage has only foreground; the extra-consumer regression is
an invariant-preservation guard, not proof of a second-window bug in33.
No roles or registration count were added.

Final scoped source checks pass272 full lifecycle/transport-probe controls,
Ruff/check-format and strict mypy on six changed Python files. Earlier295
selected and164 post-extraction controls remain retained. Deterministic clock
crossings use real child-channel bytes and SIGTERM, covering timely/late release,
late parent stop and exhausted send budget. Existing real-child cases cover
early signal, missing release, refused root, foreign interruption and passive
lease revocation; registered unfocused release/hold/focus faults fail. The actual
retained62552-byte stream still passes legacy GLCore gl_sdl and handled-warning
classification through a real pipe, while native rejects. Original private
bytes and raw native failures remain unchanged.

Parent reviewed the production classifier, snapshot/terminal and host joins and
found no further blocker. Its conditional next grant is ONE ordinary43 build
and actual installed-stock checkpoint after fresh protection/reference/recovery
and unchanged110GB/one-million-inode admission. Only exact unused LOCALa69dc
build88cea287's two generated aliases/image may be retired if required, with
explicit last-binary loss and independent closure. Current33 both stores/current
TAR and all other protected resources remain. The old private build adapters
have stale current/prerequisite bindings and must not be executed unchanged.
Reuse their actual existing guards, ordinary command and resource limits with
fresh identities and this source proof. No source/image acceptance follows from
the local checks, and no transfer/native/new44/full-gate operation is granted.

## Reviewed normal43 build and installed checkpoint,2026-11-30 02:35UTC

The parent-reviewed conditional effects now have actual results. Exact unused
LOCALa69dc build88cea287's two known generated aliases/image are removed
nonforce/no-prune after complete nonuse/reference/configuration/recovery guards.
That explicitly loses its last binary, retaining compact failed evidence.
All21 independent retirement checks pass; actual111,725,400,064bytes and
56,107,021inodes exceed the unchanged next-build admission. No other image,
cache, unproven extraction tree or remote resource is retired.

One ordinary working-tree generic43 build then exits0 in1296.698seconds,
producing image
`470079d099e29615055b9be9c84c736c3c75386869526cba2f888eb499cb5fd6`,
build `6a663ceae2af418e9b70c570510c535b`. Normal stock preservation verifies
112729paths,21864additions and SHARE. Actual host cgroup is4GiB max/2GiB high,
swap0/twoCPU; peak2,148,270,080bytes with max/OOM/OOM-kill0. Production sources
remain unchanged during the build.

Actual new-image stockPython3.12.8 passes51production imports and packaged
resources/check-runtime. Direct bounded bytes prove84current/staged and
86staged/installed files equal. Generated selection/bridge configuration is
read separately. Actual Config entrypoint/cmd and the corrected installed-chain
reader confirm the legacy startup/Broker/forwarded entrypoint/frontend chain.
This observes installed code, not actual local graphical startup. Independent
fresh/repeated state preserves3971entries/128,378,651regular bytes and recorded
metadata; all nine release/account/owner/symlink refusals and owned cleanup pass.
Repeat ACL/xattrs are not compared. No repeated Wine/capture/metadata loops or
known local GPU/uinput refusal run is used.

All21 build and21 installed independent closures pass. Additional complete
saved-image field reduction finds only the normal builder tag moving from
retained oldf65438 to new2d7944, with new470 normal image also added. Every
prior local image ID remains. Current33's complete local image record is
unchanged; its Id/Config/orderedRootFS match the unchanged remote copy.
All complete remote image records, protected configuration/API/health/resources
and official-input/saved-F metadata are preserved. The new image has not been
transferred.

Maintained verified promotion records only previous33TAR retired; actual
observation finds it absent. Both33 Docker copies remain. New current TAR is
18,188,472,320bytes and available. One registered final archive is available,
but retention remains `deferred` / `one_current_output=false` for52pre-existing
unproven extraction paths. No global-retention claim follows. Actual final local
space93,147,242,496bytes/55,972,496inodes is below the unchanged110GB next-build
floor.

The completed build and installed checks establish the checkpoint described above. Parent reviews this bounded completed checkpoint
before any transfer/native/new44/full-gate effect. Source and installed controls
do not qualify new native input/render/consumer lifecycle behavior or affected44;
original raw failures remain unchanged and all outstanding acceptance remains.

## Actual470 pre-seed collection failure and host-only fix,2026-11-30 03:02UTC

Exact REMOTE33 is actually untagged after stream-by-ID, not tagged with the two
known generated aliases. An overstrict first admission refuses before effects
and remains failed. Parent explicitly clarifies empty aliases/digests are
permitted for this exact target. A distinct fresh full guarded ID retirement
passes22closure checks, preserves full LOCAL33 recovery and restores remote
capacity41,419,489,280bytes above unchanged37,238,330,494-byte admission.
The ONE exact470 stream passes in434.394seconds with18,188,484,096raw and
9,978,503,472compressed bytes. Save/gzip/load all exit0, intrinsic
Id/Config/orderedRootFS/build equality and all15stream closures pass.

The maintained native checkpoint then passes frontend, retaining its actual
1280x720 stock Ataritheme capture, but fails receivers before seed/lease/input:
`Independent root transport proof unavailable`. All five ordinary assertions and
eight combined phases are not-run; no final-release or deadline failure is
established. MrBoom is not-run because the driver stops at the first unexpected
failure. Both exact owned cases settle absent;13remote/protected and9local
closure checks pass. The original raw failure, console, events and frontend
capture remain historical observations, not receiver acceptance.

The cause is deterministic host collection order, not stock transport or new
terminal behavior. `Coordinator._ready_case` calls collection before runtime
inspection and `seed_transport`; `Coordinator.base` supplies initial
`transport_binding=None`. The new legacy no-app-report collection clause then
calls `_transport_observation`, whose `record(None)` raises
`NativeError("Expected an object")` before filesystem access. The collector
turns that into its generic inspection-failure flag. Actual failed binding/root/
isolation are null and only frontend reached the effective-container lease
guard. A read-only source call with the actual case/build/backend reproduces the
exact exception and flag, without allocating files or making Docker/API/input
calls. This isolates host collection order without testing native transport.

Parent authorizes the three-line host-only condition in
`native_remote.py:2032–2035`: require non-None binding only for early legacy
collection without an app report. The app-report branch still refuses absent
or malformed binding, malformed non-None binding still fails early legacy
collection, native policy is unchanged and bound legacy durable facts remain
collectible after real init exit without an app report. No status-reader guard,
production runtime edit, image rebuild or overlay is added. This host file is
absent from the staged84runtime-file mapping.

Existing real-file ResultOperations regressions exercise that whole ordering,
not just a mocked forwarded Boolean: actual startup bytes before seed, actual
seed/root bytes, real init death, bound no-app collection and malformed-binding/
report refusals. RED is one legacy failure/one native pass; final focused proof
passes78controls/843deselected in7.34seconds, plus four-file Ruff/check-format/
strict mypy. The actual retained-request read-only smoke passes twelve variants.
Two prior cutover caller mismatches are corrected without production weakening:
fake World's legacy reference uses its actual terminal-fault consumer status;
malformed root bytes are retained and both actual public host reducers reject
them, without pinning incidental backend flags. Initial mypy and test failures
remain separate, unchanged receipts.

The focused regressions and twelve read-only retained-request variants supply
the final source proof described above. Original470 receiver failure remains
failed; five/eight/MrBoom coverage remains pending. Parent reviews this source-only host correction before
any separately authorized receiver/MrBoom continuation. No new image/native
acceptance, new44, full gates or other resource effect follows automatically.

## Legacy terminal withdrawal and Broker readiness,2026-11-30 03:17UTC

The host-only pre-seed fix above does not remove an adjacent legacy startup
deadline race. Parent requests a read-only ownership/order review before native
continuation. `TransportDiagnostic.perform` synchronously completes the final
fault with `status="terminal-fault"` and `terminal=True`; Broker's immediate
deadline check still sees the final source ACK. That protects only this
iteration. In the next iteration application and Worker may both still poll
live; `Source.valid` then rejects the killed creator, and production `revoke`
withdraws the source/metadata/ACK before `check_deadlines`. Worker removal
returns true and does not guarantee EOF. LegacySession's independent required-
role poll supplies no synchronous ordering barrier.

The unchanged public Broker loop/revoke/deadline methods, with controlled
external admission/process/phase collaborators, reproduce startup readiness
timeout at31.05after the original30second deadline. Already-exited application
returns70, while already-exited Worker starts the original4second closing
window. These three controlled traces prove a reachable source interleaving,
not an actual native failure: new470's only receiver attempt stopped before
diagnostic seeding/input.

Parent explicitly authorizes the minimal legacy-only correction at
`legacy_input.py:358,369`: the existing armed-terminal readiness exemption now
also admits `terminal-fault`. It does not admit failed/aborted/nonterminal
diagnostics, change required-process lifetime or suppress the earlier worker-
closing branch. No new grace, timeout, keepalive, helper reload or native policy
is introduced. Existing consumer/host original2second final-release/SIGTERM
proof remains strict.

The existing acquisition suite adds a public Broker-loop lifecycle with real
creator SIGKILL/pidfd invalidation, real SCM_RIGHTS reader handoff and
source-ready ACK, live process poll targets, real source/metadata/FD withdrawal
and application termination. Only kernel metadata/classification and completed
diagnostic phase status are supplied at external boundaries. Eight variants
cover terminal-fault/running/passed continuation, nonterminal fault/passed,
failed/aborted rejection and the unchanged4second EOF closing failure.
Causal RED retains the exact readiness timeout. Coherent scoped proof passes
121controls in1.51seconds, including worker and native-exec startup controls;
two-file Ruff/check-format/strict mypy pass. Initial lint/typing attempts remain
unaltered records. Same-source-call schedules all return70 after the correction.
No physical/native input or installed image acceptance follows.

The causal RED,121-control focused run and three corrected schedules establish
source behavior only. Current470 BOTH Docker copies/current TAR still lack
this newest Broker code; no overlay or relabeling may qualify it. Parent's new conditional ONE ordinary43
rebuild/installed grant, exact possible LOCAL33 LAST-binary retirement and
unchanged fresh admission/protection/resource requirements are recorded in
ticket10's03:17Progress. Existing normal driver still hardcodes prior image,
closure and output bindings and must be adapted into fresh owned output before
use; prior470/raw failures must not be overwritten. No new effect under that
grant has run. Parent holds effects while clarifying the worker-local user
wrap-up interjection. All five/eight/MrBoom and affected44 acceptance remain
pending.

### Confirmed source-checkpoint handoff,2026-11-30 03:20UTC

Parent independently approves the readiness-only source change and actual
121controls/statics/three GREEN schedules. A worker-local top-level user-role
interjection explicitly requests, “Wrap up now: finish the current step and
yield your final report.” Its message has no supplied wall-clock timestamp.
Parent subsequently confirms honoring it. `LegacyReviewFix10` releases the
completed source checkpoint; no new effect guard/LOCAL33 retirement/build/
native action runs. The conditional ONE ordinary43 rebuild/installed grant is
preserved for a fresh claimed owner, not revoked or exercised. Current470
BOTH Docker/current TAR, LOCAL33 sole binary until authorized retirement,
F/E/original43/stable51f and all other protected resources remain protected.
The handoff preserves that unexercised grant and the recovery requirements above.
All original failures, pending native coverage and affected44 requalification
remain distinct from the approved source proof.

### New ordinary image and installed checkpoint,2026-11-30 03:57UTC

The renewed implementation request resumes the retained conditional grant in a fresh disposable workspace. Fresh
capacity is below the unchanged110GB floor. Complete references, privileged
process/mount/FD nonuse, exact470 both-store Id/Config/orderedRootFS/current TAR,
official inputs and protected recovery admit only LOCAL33 removal, nonforce and
without pruning. Independent closure passes21 checks and observes111550103552
available bytes afterward. This deliberately loses the last33 binary; its remote
copy and old TAR were already absent. Compact historical evidence remains.

The one ordinary43 build succeeds in1332.001seconds as build
`b764acf514b34d759cbec2ecd92cba7b`, image
`sha256:96d7b016251f366a885272926c078247ca63662665b7ec47d64deeadee46bb98`.
Normal saved-image preservation verifies112729 stock paths,21864 additions and
SHARE. Host memory peaks at2148384768bytes with no OOM/max events, under the
unchanged4GiBmax/2GiBhigh/no-swap/twoCPU envelope. Docker create/run retain the
existing4GiB/equal-swap/twoCPU/512PIDs/network-none wrapper; only dependency
building keeps its existing host-network exception.

The build driver exits1 at its independent closure, not at the ordinary build.
Its complete raw API comparison is false: exactly the existing unrelated Wolf UI
session's `rtsp_fake_ip`, `aes_iv` and `aes_key` differ. All other API fields,
including complete profiles/apps/lobbies and all session application/client/
mode/settings identities, agree. Every other raw protection check passes.
The private original snapshots retain the values; the classification names
fields without copying session credentials. Parent accepts this scoped protection
finding. The actor and cause of that session-field replacement remain unknown;
the raw false result is not rewritten or normalized.

Actual installed stockPython3.12.8 production imports/resources/check-runtime,
the corrected default `startup.py` chain and84 current/staged plus86 installed/
staged direct-byte comparisons pass. Fresh/repeated state preserves3971 entries
and128378651 regular-file bytes with selected metadata; all nine release/account/
owner/path refusals preserve protected bytes. Repeat ACLs/xattrs are not compared.
Installed independent closure passes21 checks, including owned absence,
all images, scoped protected state/APIs and shared Wolf/Pulse health.

A private adaptation syntax error occurred before any guard or build statement.
Correcting that method did not rerun the ordinary build.

Normal durable promotion retires only470's superseded final TAR, preserving
both470 Docker copies and compact evidence. Current96d7 TAR is available.
Maintained retention remains deferred with `one_current_output=false`; unknown
legacy output paths are not a global one-output success. No receiver/input/
MrBoom/native/physical-client acceptance follows from this installed checkpoint.
Parent review is required before any remote image retirement, transfer or native
allocation. No new44, Wine/capture replay or full-suite/coverage/hooks run occurs.

### Exact96d7 transfer checkpoint,2026-11-30 04:08UTC

Parent accepts the actual installed result and separately grants only the
conditional unused untagged REMOTE470 retirement plus one bounded96d7 stream.
Fresh remote space22971662336bytes is below original37238330534-byte admission.
Complete references and privileged nonuse, immediate target reinspection,
LOCAL470 Id/Config/orderedRootFS and current96d7/TAR/input protection pass.
The nonforce/no-prune REMOTE470 removal independently closes22 checks; remote
space41409601536bytes/90985919inodes then passes the unchanged floor.
LOCAL470 remains exact recovery; only its remote duplicate is relinquished.

The one Docker-save/gzip/SSH-load stream passes441.235seconds with all three
stage exits0. Actual counts18188484096raw and9978504194compressed stay within
the original900-second/32GiB-each bounds. No compressed archive is saved and no
custom project hash is introduced. Actual remote Id/complete Config/orderedRootFS
and build identity match local96d7.

Independent stream closure passes23 checks: only96d7 is added, all prior complete
remote images and scoped protected config/API/homes/recovery/Wolf/Pulse state
agree, and complete local resources, LOCAL470/new96d7 and current TAR metadata
are unchanged. Exact96d7 is now in both stores with current TAR. Global output
retention remains deferred. Transfer success and its independent closure do not
rewrite the original raw build API discrepancy.

Parent reviews this stream before separately authorizing the maintained
frontend/five receivers/eight diagnostics/MrBoom checkpoint. Transfer does not
qualify rendering, input, terminal withdrawal, MrBoom or physical-client behavior.

### Current96d7 native failure and terminal contract,2026-11-30 04:15UTC

The one maintained core checkpoint passes frontend, then stops at failed
receivers; MrBoom is not-run. Root and consumer phases0–5 pass. Remove-final
records `terminal-fault`, observed held release0.897ms and parent SIGTERM15.592ms
after observation starts, within the original2seconds. Foreground cleanup
records exit1/no forced kill in63.627ms; cover exits0. Consumer aggregate becomes
failed and the main five-case report is absent. All host five-case rows remain
not-run: reaching consumer preparation implies the source's five-passed guard,
but does not replace missing accepted evidence. Remote13-check and local9-check
independent closure pass. These observed outcomes do not supply the missing
main receiver report or qualify the aggregate.

The extra collect error is the original30-second failure-evidence poll waiting
for the main report. Terminal reduction already fails about17seconds into the
180-second scenario; its scenario deadline has not expired. No increased
deadline or repeated native experiment follows.

The contract disagreement is specific. Runtime diagnostic `stop_consumer`
requires normal zero for every role; `finish_consumers` changes a terminal-fault
aggregate to failed when foreground returns1. Host legacy terminal validation
already checks normal zero only for cover, while the separate native validator
requires both roles zero. Legacy intentionally stops the entire required-role
session; native final removal permits continued session life. These are not
interchangeable cleanup contracts.

Primary-source review explains a possible mechanism, not actual attribution:

- [Selected SDL2.32.8 X11 implementation](https://github.com/libsdl-org/SDL/blob/release-2.32.8/src/video/x11/SDL_x11video.c)
  closes X displays during device teardown and installs a protocol-error
  handler, not a recoverable fatal-I/O handler. This matches the selected
  stock library's versioned path, not a proved stock binary/source equivalence.
  The cached Xenia SDL2.32.2 revision is not that stock library.
- [X.Org I/O error contract](https://www.x.org/releases/current/doc/man/man3/XSetErrorHandler.3.xhtml)
  treats a lost server connection as fatal. The default
  [libX11 implementation](https://github.com/mirror/libX11/blob/master/src/XlibInt.c#L1271-L1317)
  prints XIO and calls C `exit(1)`.
  [XCloseDisplay](https://github.com/mirror/libX11/blob/master/src/ClDisplay.c#L38-L75)
  performs XSync before disconnecting; it is not a local-descriptor-only close.
  These current upstream references do not identify the installed libX11 build.
- [CPython3.12.8 ctypes](https://github.com/python/cpython/blob/v3.12.8/Modules/_ctypes/callproc.c#L930-L967)
  invokes native code through `ffi_call`; Python catches/finally cannot contain
  a native C exit that never returns.

Actual SDL-child stderr is DEVNULL. Shared console XIO lines cannot be attributed
to that child, and returncode1 can also be a normal Python failure path. Main
probe retains its geometry-only `Desktop` until `Probe.close`; that reaches
XCloseDisplay after required-session loss and before main publication.
**[INFERENCE]** Fatal Xlib exit here could explain missing main evidence, but
neither the exact finalization call nor the child's fatal cause is established.

The smallest proposed lifecycle correction releases the geometry-only connection
while its display is healthy. Any legacy terminal consumer distinction also
needs positive process-attributed typed display-loss evidence, exact identity,
unforced bounded reap, original held-release/parent-stop and independent
authority/container/device/metadata cleanup joins. Arbitrary exit1 remains
failure; native and normal cover retain strict zero. Do not install a global
suppressing handler or synthesize successful cleanup.

Proposed regressions extend the existing terminal seam through
`finish_consumers` and publication, distinguishing positively attributed
display loss from unexplained1, forced kill, missing release, late parent stop
and authority cleanup failure, while retaining all raw outcomes and independent
cleanup attempts. No production correction or new regression has run yet.
Parent requires a separately bounded local causal experiment or equivalent
real evidence before production changes; no remote replay is authorized.

Parent subsequently authorizes one bounded local causal experiment against an
owned private-auth Xvfb, preferring actual96d7 stock Python/SDL/Desktop, before
production changes. The first setup creates the owned Xvfb, but Docker rejects
the exact socket bind source as nonexistent in its daemon namespace. No stock
child or disposable container starts; there are no healthy/server-loss outcomes.
This is local capability unavailability, not proof of the proposed mechanism.

Independent closure proves owned Xvfb reaped, socket/auth removed and exact named
container absent; images/volumes/current manifest and TAR metadata are equal.
Raw container/network equality remains false: full mount-array order and
Go-map label-string order changed. Separate complete-field classification finds
equality of every complete mount record and label component, with all other
fields equal; no protected field is discarded. No source edit or remote
replay follows. A host-library-only local alternative requires parent review
and cannot be represented as actual stock2.32.8 proof.

Parent separately authorizes the host-only alternative, without retrying Docker
or changing daemon visibility. Actual host Python3.14/libX11 1.8.12 and available
SDL2-compat2.32.56 complete the experiment in0.301seconds. Both healthy
Desktop/plain-SDL-window closes return0, execute Python finally and publish their
post-close marker. After independent owned-Xvfb termination, both closes exit1
with separate process-attributed XIO stderr; neither Python finally nor the
publication marker executes. The real current `Desktop.close` is exercised,
without a custom error handler. This establishes the fatal native-close and
publication-loss mechanism, not the exact remote stack or stockSDL2.32.8 behavior.

The45-second deadline remains unchanged. Host scope enforces4GiBmax/2GiBhigh/
swap0/twoCPU/512tasks; each child stderr has a real65536-byte file-size ceiling
and stdout is discarded. Per-process stderr, identity and before-close markers
bind each observed outcome to its child. All five owned-closure checks pass:
children and Xvfb reaped, auth/socket absent, no forced cleanup.
No Docker retry, native replay, production source edit or remote effect occurs.
Parent receives this finding before reviewing any proposed correction.

### Diagnostic source correction,2026-11-30 04:50UTC

After reviewing the actual host experiment, parent authorizes the narrow
diagnostic correction, not another build or native replay. The geometry-only
`Desktop` closes immediately after healthy legacy observation, before deliberate
session withdrawal. The obsolete retained connection/late close is removed;
ancestor-pin cleanup remains independent.

The existing SDL process now owns its stderr drain through `PrivateOutput`.
Only complete, EOF-terminated, process/pid-start/display-bound default XIO
evidence within65536bytes can explain legacy foreground exit1. Truncation,
overflow, ambiguous/unattributed content, arbitrary1 and forced kill fail.
The exception is conditional on the real terminal root acknowledgement,
held-release and parent-stop evidence within the original two seconds and
unforced reap within the original three seconds. The host independently joins
that typed exit with existing session/app/kernel/device/metadata/authority
cleanup. Ordinary/native/cover exit-zero contracts and all deadlines remain.
Raw exit1 is retained rather than rewritten to zero.

Correction to an intermediate inference: `capture_checkpoint` already performs
Xlib work in an owned finite subprocess. Its native fatal exit becomes a
diagnostic error and cannot terminate the main Python process. No additional
capture suppression was applied; existing failure capture/error translation
remains. The demonstrated unsafe lifetime was the main geometry connection.
The original remote SDL stderr was discarded, so its exact cause remains
unproven despite the separately demonstrated host mechanism.

The terminal-XIO regression first fails before the change at real finalization/
publication. The two affected test files later pass202 tests in41.27seconds.
Subsequent scoped helper extraction exposes four test-only overconstraints:
early negative phases can signal a child before its handler is installed,
producing an actual unforced-15 cleanup failure. Those tests now require the
failed verdict and durable report without falsely requiring cleanup success.
Production behavior is not relaxed. That intermediate run records57pass/4fail;
the final affected run records61pass/141deselected in22.42seconds.
Controls cover finalization/publication, typed/untyped/truncated/ambiguous exits,
forced kill, missing/late release or parent stop, failed authority cleanup,
native/cover strict zero and actual healthy-versus-lost owned-Xvfb close.
Scoped Ruff passes; strict mypy reports no issues in8 files; Basedpyright reports
zero errors/warnings/notes. No full-suite/coverage/hooks gate is claimed.

Actual stockPython3.12.8 compiles all four current production sources and imports
the three diagnostic modules in memory against immutable96d7 dependencies,
without overwriting product files. This is source smoke, not a source-overlay
runtime qualification or proof of a new installed image. The first raw closure
retains image-record outer ordering differences, classified by complete records
and Id multiplicity. The final-source smoke raw closure retains `volumes=false`:
one unrelated existing volume's Go-map label string changes order; every other
full volume field and every complete label component agrees. No blanket field
normalization or retry hides either original false result.

The actual96d7 receiver failure and not-run MrBoom remain unchanged. LOCAL470,
new96d7 both stores/currentTAR and protected remote resources remain; no further
image retirement, build, runtime replay or remote mutation occurs. Parent reviews
this source handoff before any further ordinary43 image tranche.

### Terminal diagnostic installation checkpoint,2026-11-30 05:20UTC

The corrected diagnostic source is now packaged and installed in an ordinary
generic43.1 image, not qualified by an overlay. ONE unchanged normal build
succeeds in1301.142seconds as build `8f74e878c2a04570ac3dc3bda0283477`, image
`sha256:640cfdd7fa630c63629575ae5e10bda087fb705a2b9ba0fa98851529f831fb3d`.
Official compressed-input checks and complete saved-image preservation verify
112729 stock paths,21864 additions and SHARE. Host scope peaks at2148257792bytes
with69407 soft-high events and zero max/OOM/OOM-kill events. The unchanged
4GiBmax/2GiBhigh/swap0/twoCPU and bounded Docker wrapper remain in force.

Actual stockPython3.12.8 imports51 production runtime modules and six stock
dependencies, reads production resources and passes `check-runtime`. The
corrected image-default chain selects the installed legacy Broker. Direct bounded
comparisons match84current/staged and86staged/installed files. Fresh and repeated
owned initialization preserves3971entries and128378651 regular-file bytes plus
mode/uid/gid/size/mtime/ctime. Nine release/account/foreign-owner/symlink refusals
preserve protected bytes and the external owned sentinel. Repeat ACL/xattrs are
not measured. All installed-check containers are independently absent.

Fresh capacity first requires the authorized exact LOCAL470 retirement. Complete
privileged process/thread/mount/FD/maps/loop, Docker/bind/config/API and exact alias
guards pass; only its two known build aliases are removed nonforce/no-prune.
This deliberately loses the last470 binary because its remote copy and TAR were
already absent. It does not erase compact failures. The21-check retirement
closure passes, and actual111330541568bytes/56096835inodes permits fresh normal
admission. No other image/builder/cache cleanup occurs.

Normal promotion retires only superseded96d7 TAR after durable verified new
selection. Both96d7 Docker copies and its exact per-image manifest remain.
Official input-cache and saved-F-manifest metadata remain identical. The new
18188472320-byte0644 TAR is current and available. Retention stays deferred for
40legacy-ownership-unknown and12unproven extraction paths, with
`one_current_output=false`; no global convergence is claimed.

Both build and installed independent closures pass21 checks. Supplemental raw
complete comparisons remain false for container Mounts-array order. Separate
classification compares every field, every complete mount record and
multiplicity; all other container fields agree. The only changed prior image
field is the ordinary builder's `RepoTags`, moving to the newly built builder
while its predecessor remains. Complete APIs and volumes agree. No Go-map label
or private API-field difference is encountered in this checkpoint.

The supplemental checkpoint passes20 predicates across build, installed-state,
direct-byte and complete-field comparisons. The original96d7 frontend pass,
receiver failure and not-run MrBoom remain unchanged.
This proves installation and state behavior, not real XIO attribution, successful
terminal withdrawal, graphics/input, a new44 image or physical-client acceptance.
No unchanged source checks, known GPU/uinput refusal, Wine/capture/metadata loop,
full suite/coverage/hooks or remote effect is repeated. Parent reviews this
installed result before any separate remote retirement/transfer/native grant.

### Corrected640c native checkpoint,2026-11-30 05:33UTC

The one exact-image stream succeeds in431.402seconds with all three stages
zero,18188484096raw/9978499510compressed bytes, full remote Id/Config/orderedRootFS
and build agreement. Fresh capacity requires only unused untagged REMOTE96d7
retirement, nonforce/no-prune. Its22-check independent closure and the stream's
23-check closure pass. LOCAL96d7 remains exact recovery; new640c is now in both
Docker stores with its current TAR. Protected images and scoped state remain.

The maintained core checkpoint fails receivers after the frontend passes.
MrBoom is not-run. Unlike96d7, the main receiver report is now durably published:
all five ordinary assertions pass and its main cleanup passes. The combined
consumer report still fails cleanup, and independent host reduction fails.
Neither partial success qualifies the whole receiver case.

The root-proof error is post-terminal, not the old pre-seed null-binding error.
The final retained root receipt is bound to640c/build8f74 and reports
`terminal-fault`. The host observation contains that receipt and
`terminal_lifecycle.container=absent`, but no `terminal_kernel`.
[`_collect_transport_evidence`](../../../../../src/batocera_gow/host/native_remote.py)
assigns the lifecycle observation at2046 before calling `_legacy_terminal_kernel`
at2047. The latter failure is caught at2048–2053 and reduced to
`transport_inspection_failure`; the host reports
`Independent root transport proof unavailable`. The caught exception's class,
message, errno and failing operation are not retained. This identifies the
kernel-join boundary, not its exact failed syscall or identity predicate.

Offline captured-operand validation rules out the recorded shape and bind-path
construction as explanations. Preparation/final/source/removals are objects;
the source sysname and strict integer device number pass their actual predicates.
The root metadata-directory pin has the same five-field root-directory shape
used by host and runtime helpers. Actual `/run/udev` binds exactly to the owned
home's `udev` directory, so the host's expected `udev/data` path agrees with the
mount construction. Historical directory traversal/open/fstat, inode equality
and metadata stat outcomes remain missing. The later cleaned path's absence
cannot reconstruct those earlier observations.

There is a separate retained consumer failure. Foreground exits1 without forced
kill in66.237ms; cover exits0. Its process-attributed stderr drain is complete,
EOF-terminated, untruncated and124bytes, but the exact classifier reports
`unclassified` with no display. Raw child bytes are cleared and not published.
Thus the new positive typed-XIO exception correctly refuses it. Shared console
XIO lines cannot supply the missing process attribution or justify widening the
regular expression. Actual held release takes0.798ms and parent SIGTERM39.242ms,
within the original two seconds. Six live phases and terminal release are
partial observations; complete remains not-run and no eight-phase pass follows.

Independent remote13-check and local9-check closure pass. Both cases'
containers/lobbies/homes and reservation are absent, passive observers settle,
and protected image/configuration/API/selected-home/recovery/Wolf/Pulse/local
state is preserved. Raw complete container equality remains false only for
Mounts-array ordering. Separate classification retains every other field and
every complete mount record/multiplicity; no raw receipt is rewritten.

The next discriminating proposal is evidence retention, not a product fix:
retain the bounded typed kernel-join caught operation/error/errno and expected/
observed directory pin, plus the exact bounded unmatched child stderr privately
under its existing PID/start/display binding before clearing. Preserve every
kernel join, strict exit classification and deadline. Parent review and a new
explicit effect grant are required before source changes or runtime work.
No retry, source/helper overlay, new reader, service/catalogue change, rebuild,
full suite/coverage/hooks or operator acceptance occurs.

The checkpoint and offline operand validation distinguish the reached kernel
join from its missing historical error. The original96d7 failure remains
unchanged; ticket10 is In progress with no newly checked acceptance criterion.

### Approved observability-only source tranche,2026-11-30 05:47UTC

Parent approved the bounded evidence proposal after reviewing the captured
operand and bind shapes. Current source records terminal kernel inspection's
reached operation, caught exception class/OS errno, and directory identities only
when actually read. Invalid pins, directory open/no-follow failures, identity
mismatch, descriptor-fstat failure and entry-stat failure remain distinct.
`transport_inspection_failure` and the strict independent join still refuse the
case. No observation can identify the historical640c exception retrospectively.

The existing bounded exact-child stderr drain now publishes unmatched raw bytes
privately before clearing. Fixed allowlisted role-specific `.log` evidence is
atomic0600, capped at64KiB during publication and remote/local admission, and
retained without decoding or sanitization. The consumer receipt binds the file
to the original PID/start/expected display and capture completeness/overflow
facts; private clipping is explicit. There is no new reader or diagnostic mode.
Ambiguous, incomplete, oversized and wrong-display diagnostics remain rejected;
the positive XIO grammar, terminal deadline and required-role lifecycle do not
change.

HostPython3.14 passes47 focused behavior cases plus the added fstat-failure case.
These exercise public collection/reduction, actual owned filesystem failures,
real child stderr and cleanup; no source-text assertions supply acceptance.
The stockPython3.12.8 source smoke compiles all three changed production modules
and imports the changed runtime module against immutable640c's dependencies.
Its owned container is absent; complete image records/multiplicity and other
protected local snapshots agree. The raw image-list ordering difference remains
retained with separate exact complete-record classification.

The source proof includes intermediate red/fixture failures, not only the final
passing cases. This source has not been built into an image or native-replayed. Parent review
and another explicit effect grant remain necessary. Actual frontendPASS/
receiversFAIL/MrBoomNOTRUN, original96d7 failure and unchecked ticket criteria
are unchanged.

### Installed observability image and guarded checkpoint,2026-11-30 06:23UTC

The newly authorized normal43 build includes the reviewed source-only tranche:
image`sha256:5df37580f6c20b3ecdf72412ce81e00bf8078233f50c725eb1d6f6361eab66d5`,
build`db8674ea98ba40b6addeae43015f0443`. The ONE working-tree public build
succeeds in1300.410seconds against the actual official43.1 input. Actual
installed stockPython3.12.8 imports51 runtime modules, checks six dependencies
and packaged resources/check-runtime/default chain;84 current-to-staged and86
installed-to-staged direct byte comparisons agree. Fresh/repeated3971-entry
state snapshots contain128378651 regular-file bytes and nine destructive
refusals preserve state/external sentinel. Repeated ACL/xattr identity is not
measured. All21 build,21 installed and20 supplemental checkpoint predicates
pass; no unchanged focused tests, known local GPU/uinput refusal, full suite,
coverage or hooks are replayed.

Fresh complete reference/privileged nonuse/protection/API/audio/resource guards
permit only exact unused LOCAL96d7 retirement for unchanged110GB/1Minode build
admission, followed by only exact unused untagged REMOTE640c retirement for
unchanged stream capacity. Each is nonforce/no-prune with immediate exact
reinspection and independent closure.96d7's last binary is now gone; LOCAL640c
remains full-identity recovery. Normal verified promotion retires only640c's
superseded TAR; the current5df3 TAR is retained. F/E/original43/stable51f and
original failure evidence remain protected.52 tiny unknown40+12 retention
paths remain deferred; there is no global one-output claim.

The ONE continuous save/gzip/SSH-load succeeds in406.233seconds, with
18188484096 raw and9978497821 compressed bytes, below original900-second/
32GiB-each bounds and without an archive or custom hash. Full image Id/Config/
orderedRootFS/build match; all23 independent stream closure predicates pass.
All original complete remote images are unchanged; only5df3 is added.

The conditional ONE maintained1280x720/60 checkpoint then reports
**frontendPASS, receiversFAIL, MrBoomNOTRUN** and stops. All five ordinary
receiver assertions pass, but the combined eight-phase case fails earlier than
the previous640c terminal failure:

- Root and consumer internally report the first four phases passed:
  normal-native-initial, normal-x11-active, normal-native-return, hold-source.
  Whole-case reduction does not promote these to a combined-case pass.
- At remove-source, exact root phase error is
  `Legacy diagnostic final creator changed`; final root error is`7`.
  The shortcut removal receipt records signal9, creator absence, closed creator
  duplicates, and absent shortcut node/sysfs/metadata. Its prior final Worker
  descriptor remains in the removal receipt. The subsequent final source
  validity guard fails.
- Source`LegacyTransportService.check` rejects `not self.final.valid()`.
  `Source.valid()` combines pinned process liveness, optional command match,
  duplicated creator character-device identity, both creator sysnames and
  sysfs device identity, with several handled OS errors returning false.
  The retained receipt does **not** distinguish which condition failed.
  The error text alone therefore does not prove a changed creator process.
- hold-final/remove-final/complete are NOTRUN. There is no
  `terminal_kernel_inspection`, `terminal_kernel`, or
  `transport_inspection_failure` field in the actual receiver report.
  Terminal kernel inspection was not reached; no new terminal exception class,
  errno or actual/expected directory pins can truthfully be reported.
- The foreground exact-child stderr is now retained privately as124 exact
  bytes, mode0600, complete EOF, no overflow/truncation/read failure; it remains
  unclassified by the unchanged positive grammar. The bytes have CRLF line
  endings and report XIO fatal IO error0(Success), display`:0`,355 requests,
  zero remaining events. This is an observation, not permission to widen the
  grammar or a proven cause of the earlier root guard failure.
- Consumer cleanup records failed SDL exit/display-loss provenance and input
  service refusal7; these are not hidden by successful outer cleanup.
  Outer case cleanup and independently observed owned absence pass. Complete
  remote13/local9 protection/health/resource closure predicates pass.

Before either lease/input grant, actual Docker **and kernel** observations
verify4GiB/equalMemorySwap/swap0/CPU4/512PIDs/bridge/privateIPC and the three
required capabilities. Host scopes retain4GiB max/2GiB high/swap0/CPU2.
Original default2s input/deadlines/assertions/role lifetime remain unchanged.
No overlays, extra readers, helper replacements, reloads, delays, retries,
new deadline/grace or service cycle are introduced. After failure, only retained
facts/source are inspected read-only; no production fix or runtime retry occurs.

Ticket10 remains In progress with
no new acceptance checkmarks; the authorized runtime tranche has stopped.

### Retained CRLF correction and source-validity discriminator,2026-11-30 06:28UTC

Parent explicitly authorizes only a source-level correction for the proven
CRLF rejection and further read-only first-failure analysis. The exact124-byte
retained stream equals the new external-child fixture output byte-for-byte.
The existing public terminal publication seam fails RED (`failed` instead of
`terminal-fault`), then passes after changing **only** the two anchored XIO
line terminators from`\n` to`\r?\n`. No other grammar token or attribution/
completeness/required-role/native/ordinary/cover/root guard changes. Raw
private-byte retention is unchanged. The focused terminal fault matrix plus
native/ordinary-cover rejection cases pass21/21 on hostPython3.14; compile and
runtime import of the changed module pass. No stock-container smoke, image
build or native retry follows this source correction.

An initial default pytest temporary-root run encountered unrelated stale-directory
cleanup; isolated fresh basetemp captures the actual RED assertion. Initial RED
runs inherited project coverage configuration; the focused GREEN uses
`--no-cov`. No coverage gate or whole-suite result is claimed.

Further actual first-failure discrimination:

- Preparation and phase receipts pin final hotkeygen PID664/start166444141,
  creatorFD4, input1303/event11/devt3403; the killed shortcut is evmapy
  PID698/start166445290, input1310/event13/devt3405. Both are Python processes
  with executable inode53357620 and PID namespace4026533222, not the same
  creator or device. Shared executable/namespace does not imply shared lifetime.
- `_remove_source()` completes: its returned removal is present in the failed
  case, including post-removal final WorkerFD6/node identity[179,27,3403].
  Failure occurs in the following0.3-second `_collect` loop, whose
  `service.check()` first requires Worker liveness then rejects
  `not self.final.valid()`. Phase begins1664457301398411ns, shortcut disappears
  at1664457364224251ns(+62.826ms), phase ends1664457432095590ns(+130.697ms).
  Foreground shutdown begins1664457420850281ns and completes1664457495686319ns.
  These are observation boundaries, not the exact instant of final invalidity.
- `Source.valid()` can fail because node/creator is unset; pinned pidfd/start
  identity is invalid; optional suite command changes; remote creatorFD
  duplication fails; its character-device/rdev differs; duplicated or retained
  creator sysname differs; or sysfs device identity differs. Handled
  ENOENT/ENODEV/EBADF/ESRCH/EINVAL also return false. No metadata identity is
  tested by this method. The returned final-state receipt is a prior successful
  observation, not a sampling of these operands at first failure.
- The current official stock daemon is read from actual5df3 TAR member
  `./usr/bin/hotkeygen`,21921bytes. It constructs its target once at393–398.
  Source removal at420–430 unregisters/deletes input maps; SIGHUP reload at460–470 reloads
  configurations/adds unknown inputs, not target recreation. The sole
  `self.target.close()` at538 is after the infinite event loop. This primary
  code does not support automatic target replacement on source removal.
  Actual daemon death is established by the full console below, not inferred
  from the generic validity error.
- Prior640c root2 reports remove-sourcePASS with no error; its final pin is a
  separate process lifetime (PID664/start166147371/input1293). Thus current
  failure does not establish deterministic failure of every source withdrawal.
- The root top-level`error:"7"` is **not** the first phase error. `perform`
  retains the first phase string, whereas later `fail(error)` can replace
  top-level status/error. `process_receipt` explicitly raises
  `ProcessLookupError(process.pid)` on dead/changed pins; post-failure abort
  admission calls `guard`, including WorkerPID7 receipt collection before the
  abort branch. [INFERENCE] This is a concrete compatible source of string`7`
  during shutdown. The receipt serializes no exception class/stack/request
  identity, so a PID lookup versus numeric KeyError/FD error cannot be
  conclusively distinguished. It is not evidence of errno7 and must not be
  substituted for the original source-validity failure.
- The **full** retained console, unlike the selected six-line case log, supplies
  the required-role first cause. Console lines143–193 record stock hotkeygen506
  `read_one()` raising ENODEV19 at06:23:00.912–.914UTC. During handling, stock531
  `del self.input_devices[input_device.path]` raises
  `KeyError: '/dev/input/event13'` at06:23:00.922790UTC. The stack is
  `runtime.run_hotkeys1197 -> daemon.run`, the permanent required hotkeys role,
  **not** the transient send helper or evmapy. X connection break follows at
  00.987370, other console XIO at01.053455; buffered console finally records
  `required process exited: [...runtime.py,hotkeys]` at01.338976.
- `run_hotkeys` loads the actual stock class, wraps only absent-node **add**
  refusal and calls `factory(permanent=True).run()` in the same process.
  Unhandled stock exception therefore ends the pinned permanent daemon.
  Required-role shutdown and foreground close can precede final phase receipt
  publication; the receipt end is not the moment the cause first occurred.
  The original validity failure is consistent with the demonstrated daemon
  death, not evidence that killing evmapy directly killed the same creator.
  The exact first false `Source.valid()` operand remains unsampled, but daemon
  death is now known; automatic target reconfiguration is rejected by inspected
  primary code. No daemon lifetime change or exception suppression is made.
- Stock source-removal callback427–430 and ENODEV cleanup529–534 mutate maps
  indexed differently: fd-keyed maps versus path-keyed `input_devices`.
  Actual traceback proves fd lookup524/525 succeeded while deleting the path
  at531 failed. It does not retain the prior map mutations/order that produced
  that inconsistency. A specific compatible mechanism is stale fd-backed
  generation versus reused event13 path across remove/add processing;
  this remains a hypothesis, not a proven ordering or permission to patch stock.

**Remaining discriminator / minimal local experiment proposal, not executed:**
extend the existing `run_hotkeys` production seam in
`test_runtime_state_contracts.py` into an owned subprocess with real process
lifetime. Drive the exact stock poll/remove/ENODEV boundary with two controlled
source generations sharing `/dev/input/event13` but different fd keys; record
the literal callback order and fd/path maps before the failing delete. Exercise
both monitor-remove-before-read and read-before-monitor-remove ordering.
This can prove whether path reuse leaves a stale fd and reproduce the actual
unhandled KeyError without any Wolf/lease/input observer or helper replacement.
Use adapters only for pyudev/evdev kernel boundaries; do not claim synthetic
devices prove real uinput behavior. Separately use a real pinned Worker child
that exits between failed-phase publication and abort admission to establish
whether `process_receipt(worker)` supplies the later numeric error, retaining
exception type/cause in the test assertion rather than new production logging.
An eligible real uinput experiment would require separate authorization.
No such experiment, creator fix, image build or native retry has been performed.

### Additive hotplug remedy proposal,2026-11-30 06:34UTC

No production hotplug/creator correction is authorized or implemented.
The stock loop is single-threaded; `poll()` supplies a readiness snapshot.
A normal single-registration remove callback followed by an old readiness item
does **not** alone explain the crash: the missing fd lookup is caught and the
`if fd in input_devices_by_fd` cleanup guard is false. The observed failure
instead proves an fd-to-device entry survived while its path-to-device entry
was absent. Stock add416–419 overwrites a path entry but does not retire an
existing fd registration for that same path; remove427–430 removes only the
path-selected latest device, allowing an older alias to remain.

A concrete source-supported ordering is:

1. Broker acquires an app shortcut and `UdevPublisher` publishes app-local add.
2. Broker schedules its existing pinned-daemon SIGHUP reload.
3. Stock deferred configuration reload enumerates an unknown path and adds it.
4. The queued monitor add adds the same path again, leaving two fd entries but
   one path entry.
5. Remove deletes the latest entry; pending ENODEV on the older fd reaches
   stock531 with its path already absent.

This ordering reproduces the required map inconsistency by inspection; actual
callback ordering is not retained, so it remains a discriminating hypothesis
rather than a claimed native trace. The actual crash itself is proven above.

**Preferred additive candidate, pending approval:** extend the existing
`run_hotkeys` callback adapter, not stock bytes or daemon supervision. Make a
repeated add idempotent only when the existing live open device and current
event node have the same pinned device identity and consistent registrations.
For a genuinely replaced node, retire only the stale same-path registrations
before normal stock add. On fully removed source, converge fd/path/mapping/poll
registrations for that source, preserving independent devices and allowing
already-returned stale readiness to follow stock's existing absent-fd path.
Do not treat matching path strings alone as proof of the same generation.
Normal stock mapping/context/input processing remains delegated unchanged.

The required deterministic regression must execute actual stock callback/loop
logic in an owned subprocess through the existing `run_hotkeys` seam, using
controlled pyudev/evdev boundary inputs and real fd lifetime. First drive two
adds for one node, remove, then pending ENODEV and observe the actual KeyError/
required-daemon exit RED. After an approved adapter change, require one retained
registration on duplicate add, complete removed-device convergence, no daemon
exit, normal input after legitimate remove/re-add with a new identity, and
propagation of unrelated mapping/context/KeyError/unregister failures. Keep
stock-file bytes identical and all required-role checks. Such a local model
does not qualify real uinput/native hotplug.

**Rejected alternatives:** blanket top-level KeyError catching hides unrelated
faults and preserves inconsistent maps; daemon restart violates required-role
lifetime; delaying/retrying reload/add changes timing rather than repairing
ownership; suppressing fake-udev add or reload globally can break legitimate
hotplug and normal stock configurations. A remove-only orphan cleanup leaves
duplicate delivery possible before removal and is therefore insufficient as
the complete remedy.

The prior [published/main comparison](emulator-qualification.md#ticket10-complete-legacynative-baseline-before-cutover2026-11-29-2351utc)
establishes the same legacy Broker/direct stock daemon topology, source
publication/owned revocation and required supervision, and records that the
helper-publication gap was already in main. Current `publish_shortcuts=True`
plus normal publication/reload ordering is inspected, not a newly repeated
baseline execution. These records do not prove this stock map race was newly
introduced or absent from accepted published43. The adapter remedy must preserve
the same publication and hotplug responsibilities rather than disable them.

### Approved additive source correction,2026-11-30 06:45UTC

Parent subsequently authorizes and reviews the narrow legacy-only callback
correction, with no further image/native effect grant. `run_hotkeys` now admits
one registration per positively identified live node generation before calling
the unchanged stock add handler. It checks exact fd-map ownership/mapping,
character-device fstat/current-node device/inode/rdev, successful capabilities
and post-ioctl node identity. A matching duplicate add is idempotent; a genuine
replacement unregisters/deletes only the old registration/maps, closes the old
owned device, then delegates normal stock add. Unexpected registration,
permission, mapping, context and unregister errors still propagate.
No remove override, orphan scan, blanket KeyError catch, delay/retry/restart,
required-role extension or stock-file change is introduced. Fresh stock maps
are per-instance empty dictionaries, so preventing duplicates from the first
callback avoids needing speculative all-alias repair.

The private controlled smoke executes the actual unmodified21921-byte stock
module with external pyudev/evdev/poll boundaries and real character-device
FD lifetimes. Two adds, removal and pending ENODEV produce RED's exact stock531
KeyError `/dev/input/event13`, after normal SPACE press/release forwarding.
After correction, the same actual stock module opens once and completes the
same schedule without crashing, preserving forwarded output. This controlled
schedule is proven; its ordering in the original native run remains unproven.

Permanent public `run_hotkeys` seam tests use owned real subprocesses and
independently read forwarded chords. They require no duplicate output, no
output after removal, working remove/re-add and distinct-generation replacement,
closure of the superseded owned descriptor, and required process failure for
unrelated ioctl/mapping/context/remove/unregister errors. They do not depend
on private extracted stock artifacts. The seven new cases, three existing
vanished-node refusal cases and21 terminal/ordinary/native controls pass
**31 tests,201 deselected in13.09seconds**, coverage disabled. Focused Ruff
passes runtime, permanent hotplug tests and both changed executable fixtures.
Earlier broader Ruff diagnostics in prior observability code/tests remain
recorded for coherent parent-owned final gates, not silently repaired.

Actual immutable5df3 stockPython3.12.8 additionally compiles/imports both changed
runtime modules in memory and executes the same actual installed stock-module
controlled schedule successfully. Product files are not overwritten; all
independent local image/container/volume/current manifest/TAR and owned-absence
checks pass. The first private delivery attempt has a retained driver string
SyntaxError and no source success; its raw volume-label ordering false is
separately classified with every complete field and label-token multiplicity
equal. Corrected fresh delivery succeeds; neither result is installed-image
or native qualification.

Affected production caller is only the legacy `run_hotkeys` dispatch and its
existing stock callback seam. NativeSession/StockShortcutService remain
unchanged. Parent reviews the source contract and requests no further edit.
5df3 remains the failed native image and contains neither subsequent source
correction; no new build or native retry follows.

### Corrected-image frontend snapshot interruption,2026-11-30 07:26UTC

**Question.** Why does the first frontend scenario discovery fail on the new
corrected-source image, before receivers or MrBoom can run?

**Actual evidence.** Normal build, corrected host-interpreter installed proof,
exact transfer and independent protection closure pass. The maintained frontend
case fails with incomplete evidence. Its first scenario `snapshot` consumes
15.017683seconds against the unchanged15second call bound. Startup inspection
and installed integrity have already returned. The last retained startup state
has a running, nonpaused, non-OOM container and live supervisor, Worker, session,
Xwayland, bus, window manager, hotkeys, frontend observer and EmulationStation
roles. No input lease is reached, so no effective prelease kernel envelope
measurement or input assertion follows.

**Primary implementation.** `SSHTransport.request` in
`src/batocera_gow/host/native_integration.py` runs the verified-host SSH argv and
`sudo -n python3 -I -B -c` maintained helper with the whole15second timeout.
It converts `OSError` or `TimeoutExpired` to the same public error without
retaining child stderr/stdout or exit. `_observe_case` begins with `discover`,
whose first remote action is `snapshot`. The retained call timing supports a
deadline interruption, but no per-suboperation receipt identifies its cause.

`Operations.snapshot` in `src/batocera_gow/host/native_remote.py` serially reads
sessions and lobbies through curl, lists and inspects Docker containers, then
inspects the configured NVIDIA driver volume and queries pinned Wolf Pulse
sinks and sources. External subprocesses use the remaining shared remote deadline;
curl also uses that remaining max-time.
Each Pulse command is `docker exec` followed by inner `timeout 5 pactl`.
The host bound includes SSH and interpreter startup before that remote budget.
None of these source facts identifies the historical blocking subcommand.

**Relevant comparison and negative findings.** The immediately prior successful
frontend uses the same720p60 mode, backend, render node, video caps, frontend
scope and all original budgets. Its first scenario snapshot takes1.378142seconds.
Both reports reach ordinary legacy startup with healthy last container state;
process identities and allocated Wayland socket differ normally. The new
console contains EmulationStation startup and later teardown XIO, not a
hotkeygen traceback. Absence of a traceback neither proves nor disproves a
callback stall. No historical remote process stage or resource sample survives
the failed call.

**Closure and decision.** Later collectors and independent remote/local closure
pass. Passive console/events followers settle with SSH exit0. Docker events
show start, then cleanup kill/stop/die143/destroy, not an earlier OOM event.
Owned container, lobby, home and reservation are absent; protected apps,
configuration, images, Wolf identity/start and Pulse are preserved. Original
frontend stays failed; receivers, eight diagnostics and MrBoom stay not-run.
No retry, production change, deadline increase or service cycle is performed.

**Next discriminating proposal, not executed.** One separately authorized
read-only snapshot diagnostic could observe stage timing around the existing
`_command_result` calls under the original15second total bound, retaining only
operation labels, timings, exit/timeout and bounded failure information, never
API payloads. It would allocate no native session or input authority and would
not replace production code. This distinguishes persistent snapshot
infrastructure failure from a nonreproduced active-run transient; it cannot
retroactively recover the lost historical stage.

**Subsequent authorized read-only discriminator,07:37UTC.** The first complete
protection guard fails before dispatch, with actual `docker inspect` timeout
after25seconds for a container identified from the last complete inventory as
an unrelated, historically exited ComfyUI instance. No stage trace is created
and no snapshot runs in that attempt.

Finite infrastructure observations find a responding Docker socket ping and
successful NVIDIA query, sleeping sampled dockerd/containerd threads and no
sampled uninterruptible process. Retained kernel records show actual global
OOMs at07:25:26,07:25:35and07:25:44UTC against unrelated Kubernetes node and
next-server workloads, after the07:24owned-case absence/closure. Sustained
memory/IO pressure and later shared Wolf audio/Wayland warnings are observed,
not attributed to the earlier frontend timeout. A finite current process
sample finds containerd CPU and writeback/kswapd activity, with the owned
case's former init and exact cgroup absent. Free disk and current available
memory do not reconstruct resource conditions inside the earlier failed call.
No workload is killed or stopped; no specific restart or repair is justified.

Coordinator narrows the unused read-only trace admission to the affected
Wolf identity/socket/request rather than unrelated complete inventory.
That scoped guard passes, and one actual current-state existing snapshot
returns in0.653397seconds under the original15second bound. Ordered
sessions,lobbies,Docker-list,Docker-inspect,one uncategorized command,
Pulse-sinks andPulse-sources stages all exit0. Primary `_runtime_mounts` code
performs the additional configured driver-volume inspect; the trace deliberately
did not retain private argv. The observation includes78containers and zero lobbies.
It allocates no application, session, input authority or resource and does
not reenact the historical active case. Persistent snapshot failure is not
reproduced; the original frontend cause remains unresolved.

The full remote unchanged closure remains the actual07:24result, not a
postfailure guarantee. Later local independent closure passes, but the failed
global guard and scoped snapshot do not prove all remote protected resources
unchanged afterward. Further runtime admission needs fresh complete
ownership/protection/health evidence and coordinator authorization, not an
idle-household rule or arbitrary cooldown. The failed complete guard, finite
infrastructure samples and successful scoped snapshot establish different
scopes; none restores missing historical per-stage evidence.

### Terminal publication directory lifetime,2026-11-30 07:51UTC

**Question.** Does terminal metadata-directory ENOENT prove lost cleanup
observability, or does the diagnostic impose a lifetime the real publisher does
not promise? Preserve both ec78 failures; do not turn generic FileNotFound into
cleanup success.

**Actual new checkpoint.** After the separately authorized scoped snapshot
recovered and fresh full action guards passed, the same ec78/build9a77 image
passes the complete frontend and five ordinary receivers. The frontend ready
capture actually shows the Atari2600 system view at1280×720. The combined
receiver case fails overall: root and consumer each pass six live phases, then
terminal collection records `FileNotFoundError`, errno2, operation
`metadata-directory-open`. Container lifecycle is actually absent; consumer
cleanup passes without errors. Eight-diagnostic completion is not-run and
MrBoom is not-run. Ten actual prelease envelope checks and independent two-case
owned absence plus remote13/local9 protection closure pass. This later full
closure does not rewrite the historical unrelated failed Docker guard or infer
the earlier frontend timeout's internal stage.

**Primary ownership/lifetime.** Installed Wolf source revision
`2438f657400a304fd4d3ac485399d568a99d9975`
[`RunDocker::run`](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/runners/docker.cpp)
creates `app_state_folder/udev/data`, processes device publication, and after
container exit/optional removal executes `std::filesystem::remove_all` on
`app_state_folder/udev`. Project `UdevPublisher.close` instead closes its
`OwnedRecord`, removing only the exact pinned owned record and notifying
withdrawal. It does not own directory persistence. Actual effective binds map
the exact owned receivers home to `/home/retro` and that home's `udev` to
`/run/udev`; retained preterminal DATA has its original five-field identity.
This is not evidence of a different publication path.

**Causal limit.** The failed open retained no component-specific probe. It cannot
say whether `udev` or only `data` was absent, nor identify the historical deleting
actor. Normal Wolf whole-tree retirement is a source-proven compatible
explanation, not a reconstructed delete trace. No stock/hotkey failure occurs
at this new observed stage; that does not qualify full input acceptance.

**Accepted evidence model.** Ready requires actual owned cleanup, not an
unchanged metadata-directory lifetime after required-role/container death.
Coordinator approves only a HOST-side correction at public collection and
strict host-reduction seams:

- Reuse the existing `state.checked(pin)` root/parent/home/control/evidence and
  ownership-marker proof; open literal `udev` relative to that home FD with
  directory/no-follow flags.
- Only whole-`udev` ENOENT under that unchanged home can prove the named
  publication path absent. Recheck home and marker afterward, independently
  confirm the literal path remains absent and record original home identity,
  explicit `retired-udev` provenance and the reached recheck.
- If `udev` exists, open DATA without following links, require its original
  five-field identity and independently observe the exact metadata entry absent.
  DATA-only ENOENT remains refused: there is no previously captured `udev`
  parent pin, and current owner/mode is not a substitute.
- Recreated/replaced DATA, symlinks, changed/unobserved home, reappeared
  publication and non-ENOENT errors remain refusals. Independently lstat the
  original sysname; only actual ENOENT means sysfs absence. Keep every root,
  release, process, display-authority and cleanup join.

This is a lifetime-correct named-path absence proof, not a claim that an original
directory was never renamed elsewhere. It adds no persistent keeper, observer,
daemon, source overlay, stock patch, timeout, retry or production teardown.

**Local proof and retained limits.** Actual-filesystem public collect first
fails RED at obsolete metadata-directory-open for whole-tree retirement.
Focused hostPython3.14 tests subsequently pass38 with explicit no-coverage,
including real retired-path collection fed into the unchanged strict host
reducer. DATA-only missing/link/replacement/stat/fstat failures, `udev` link,
changed home owner, reappeared publication and sysfs permission error are
negative controls. A separate throwaway real-filesystem/public-collect smoke
exits0, blank stderr, explicit unchanged-home retirement provenance and empty
owned root. It models Docker identity and creates no input devices; it is not
native acceptance. Initial unrelated pytest temporary-garbage cleanup and
accidental default-coverage invocation are retained; explicit `--no-cov` and an
owned base isolate later runs. Existing Ruff diagnostics remain a separate
final-gate issue, not a claimed clean static result.

The original timeout, failed full guard and OOM timeline remain failed; the current scoped snapshot succeeds. Source review precedes any next
runtime grant; no native replay or rebuild occurs in this correction.

**Actual correction checkpoint,08:01UTC.** Coordinator accepts the HOST-only
source proof and authorizes one fresh same-ec78/build9a77 checkpoint with current
host collection. Frontend and all five ordinary receivers pass. Actual terminal
kernel collection now completes with original/current home identities equal,
post-marker/home recheck, explicit `retired-udev` provenance and both metadata
and sysfs absent. This independently demonstrates the corrected lifetime branch;
it does not turn the combined case green. Root and consumer retain six passed
live phases plus terminal-fault; cleanup passes, aggregate fails, MrBoom not-run.

The immediate public strict reducer exception is `_preparation` line593. Actual
predicate evaluation finds only receiver groups versus expected groups differ:
receiver668 `[0,26,303,1000]`, expected `[1000]`. Same-case independent
packaged-integrity credentials for receiver668 agree with its groups. The failed
checkpoint's `_transport_expected` selects legacy Worker7's credential instead;
that Worker reports `[1000]`. An initial HOST correction selected
`legacy_input.pid`, assuming that it identified the receiver. Bounded actual
producer inspection later disproves that assumption: it is supervisorPID1.
The subsequently approved correction joins the authenticated root peer to the
transferred receiver and independent inspected actor/credentials instead.
Worker identity remains separate and native selection is unchanged. See the
later actual-producer regression below; neither initial helper proof nor its
first public fixture qualifies the superseded assumption.

A separate later strict join lacks attached required-hotkeys failure. The
existing bounded console contains the exact configured line at
07:58:29.435991UTC. Its owner/image/container binding is retained,13388bytes,
no truncation/deadline, follower exit0, no requested stop. This is not a grammar
mismatch. Primary `observe_startup` returns container-absent before log reading;
`_store_transport_observation` attaches only complete exact observed failure
codes or a previous attached record. The private passive observer declares
itself experimental/non-authentication-authority, so its complete line is causal
evidence, not automatically admissible strict lifecycle proof. Safe reuse
requires coordinator review; no new observer/framework, synthesized shutdown,
source fix or replay follows from this finding.

Independent two-case absence and complete remote13/local9 protection close.
Earlier ec78 and5df3
failures stay unchanged; full input acceptance remains unqualified.

### Required-hotkeys role association and public principal proof,2026-11-30 08:12UTC

**Question and result.** Can existing independently owned process facts prove
the legacy required-hotkeys terminal lifecycle without exact log wording?
They prove final-creator withdrawal, actual consumer held release, timely
parent stop and independent cleanup. They do not retain the complete independent
command-to-creator and required-session identity association. The coordinator
chooses explicit live association, not pidfile plus ancestry inference alone.
The old combined receiver case remains failed. No terminal model is changed.

**Initial principal refinement and its limit.** Private-helper calls were
replaced by public `Coordinator.run` outcome tests, with no `noqa` suppression
or copied private artifact. The first16 public cases plus one native control
pass, but their fixture sets `legacy_input.pid=22` as the receiver. Subsequent
actual producer inspection proves that field is supervisorPID1, so this passing
batch does not qualify the correction. The prior42 controls share the same
assumption. Both remain historical evidence, not current-source acceptance.
The first attempt also retains two fixture failures caused by removing a
credential from a copied list without assigning it back. The unchanged
initial bounded receipt
preserves those commands and observations. The actual-producer RED/GREEN and
explicit required-role implementation below supersede its source claims.

**Primary source chain.**

- [`LegacySession`](../../../../../src/batocera_gow/runtime/runtime.py),
  lines689–703, spawns the installed Python/runtime `hotkeys` action, then
  checks that same child alongside display/session services while the
  foreground lives. `run_hotkeys`, lines1245–1275, constructs the permanent
  stock daemon and runs it in that process. This distinguishes the permanent
  role from the transient send helper.
- [`ProcessSupervisor`](../../../../../src/batocera_gow/runtime/session_process.py),
  lines76–145, owns child registration, required-child failure and ordinary
  group cleanup. `LegacySession.run`, lines574–582, always closes its owned
  groups. Foreground-first polling means source alone cannot prove every
  schedule emitted the required-child exception before foreground exit.
- [`LegacyDiagnosticOwner`](../../../../../src/batocera_gow/runtime/native_transport_diagnostic.py),
  lines431–500, selects the sole final, its actual creator and safely read
  hotkeygen PID, with Worker acknowledgement. The command check there is for
  evmapy, not final hotkeys. Lines1172–1299 retain the actual same-creator
  signal/death/descriptor proof. [`process_receipt`](../../../../../src/batocera_gow/runtime/native_keyboard.py),
  lines109–130, records live PID/parent/start/namespace/executable identities,
  but neither command nor required-role membership. Python executable identity
  alone cannot distinguish its installed actions.
- [`observe_startup`](../../../../../src/batocera_gow/host/native_remote.py),
  lines997–1044, returns absent before reading logs. This is the actual method,
  not `observe_result`. `_store_transport_observation` in
  [`native_integration.py`](../../../../../src/batocera_gow/host/native_integration.py),
  lines2115–2150, currently attaches only complete exact classified failure
  codes or an earlier attachment. The strict
  [`legacy reducer`](../../../../../src/batocera_gow/host/native_transport.py),
  lines1043–1167, still requires that attachment. No regex mismatch is shown.

The retained evidence exposes this gap:

- The root preparation's `.preparation.final.creator` and final-removal record
  pin creator namespace PID662/start167016750/parent8, the actual namespace and
  Python executable inode, signal9, creator absence and zero remaining creator
  descriptors.
  Borrowed-child `root_wait=not-child` and `root_reaped=false` are correct.
- The case's independently inspected uinput actor agrees on PID/start/parent
  and application root8. Startup process-role observations identify
  `runtime-hotkeys` hostPID1348585 under `runtime-session` hostPID1347698.
  Those records lack start and host-to-namespace PID mapping. Do not equate
  hostPID1348585 with namespacePID662 or infer their equality from ordering.
- The consumer's `remove-final` phase retains actual held release about1.021ms
  after observation start and parent
  stop about1.446ms after start, in that order within the original two seconds.
  Consumer cleanup passes with no errors. Independent kernel/publication proof
  and complete owned cleanup also pass. None supplies the missing command join.

**Concrete HOST-only proposal for review.** Reuse
`Coordinator.inspect -> integrity -> Operations.inspect_integrity ->
docker_inspect_runtime -> _inspect_installed`. The legacy branch currently
returns the installed read-only inspector's result directly. It already supplies
the sole source PID, creator start, application actor ancestry, receiver and
Worker pins. The HOST root helper can add independent live role observations
without changing that installed inspector, runtime payload or image.

Pin the owned container init with its existing pidfd and legacy-capable
`_native_init_snapshot`. Use bounded Docker-top host PIDs only to locate
candidates, never as identity authority. Root-read `/proc` must bind creator
and session host PIDs to namespace PIDs through `NSpid`, match the pinned init's
PID namespace, retain live pidfds and exact start/parent/executable identity,
and compare exact installed command roles. Require the creator's
`runtime.py hotkeys` action and its actual parent's `runtime.py session` action
plus the immutable configured receiver command. Compare the Python executable
with the installed executable through the pinned init's root. Join the creator
namespace PID/start to the independently inspected final source and actor;
join the session namespace PID/start to the actual parent/application root.
Recheck init/container and both process pins/commands/namespaces before and
after the observation. Missing visibility, ambiguous candidates, replacement,
dead processes, wrong action/parent or mixed namespaces must refuse before
the lease. A safe pidfile can locate, but cannot authenticate, the role.

Retain allowlisted numeric identities, fixed command-role classifications,
init binding and the maintained `LegacySession-required-hotkeys` relation,
not arbitrary argv. Its required-child meaning comes from the exact maintained
startup above, not a self-reported boolean. Producer changes would be confined
to `host/native_remote.py`; `native_integration.py` would carry and join the
role identity; `native_transport.py` would replace only the exact-log premise
with positively bound required-role plus same-creator death semantics. Existing
public Operations/process fixtures, public coordinator outcomes and strict
transport validation are the test seams. Real `/proc`/pidfd observation with a
modeled external Docker boundary must cover wrong command/session/namespace,
PID reuse/start changes, missing observations and a valid role association.
The native path must remain unchanged.

Keep all existing root/app authentication, six live phase/focus/admission
assertions, same-creator positive SIGKILL/death and copy closure, final held
release, original two-second release-before-parent-stop order, bounded unforced
consumer reap and typed display-loss, helper cleanup, same-device
kernel/publication/home recheck, authority and independent owned cleanup joins.
Do not infer required failure from container absence, require a surviving
Worker, or reap the application's child from root.

At this research checkpoint the proposal is feasible at the existing root HOST
inspection seam, subject to actual `/proc` visibility and fail-closed tests,
but not yet implemented or runtime-qualified. The old records lack the explicit
mapping and cannot
retroactively pass this chosen contract. No different contract or weakened
Ready behavior is requested. The experimental bounded console may corroborate
outcome after independent ownership and capture completeness are established,
but cannot authenticate creator/session identity or fill the missing mapping.
No build, native replay, stream, new observer, daemon, service or registry
effect occurs in this work. Parent review is the next action.

### Approved HOST role model and actual-principal correction,2026-11-30 08:29UTC

**Disposition.** The coordinator approves the explicit live role association
above, rather than inferring it from the pidfile and ancestry. It also approves
the necessary actual-principal correction after bounded retained/source
inspection shows `legacy_input.pid=1`. That field is the root supervisor,
not receiver668. The installed producer returns the original status plus
Worker/final observations; it never supplied a receiver PID in that field.
This corrects both the initial42-helper proof and first17 public controls,
whose fixtures encoded the wrong assumption.

The corrected public fixture preserves supervisor1, a separate session,
receiver, final creator and confined Worker, with independently modeled
credentials and actor starts/parents. Both valid receiver group selections
differ from the Worker. With that actual producer shape, the two positive
public cases first fail with
`Legacy transport has no independent receiver credential pin`. The approved
HOST correction replaces that source mistake, not runtime credentials.

**Implemented producer and consumer contract.**

- Initial legacy diagnostic integrity now adds `legacy_required_hotkeys` at
  the existing `Operations.inspect_integrity` seam. The exact schema contains
  fixed `source=root-host-proc-inspection`, the existing five-field init
  snapshot, creator/session process identities, fixed `runtime-hotkeys` and
  `runtime-session` roles, and the maintained
  `LegacySession-required-hotkeys` relation.
- Each creator/session record has exactly namespace `pid`, namespace `parent`,
  `start`, PID namespace device/inode, executable device/inode and `host_pid`.
  Bounded Docker-top PIDs locate candidates only. Root proc command/start,
  actual host parent, `NSpid`, namespace and installed Python executable
  identity authenticate roles. The exact session command includes the
  immutable configured receiver command. Actual pidfds and first/last role
  observations bracket one installed inspection. The existing init snapshot
  retains init command/start/namespace/executable authority; only its extra PID
  mapping is separately read. No second installed inspection, role observer,
  daemon or image modification is introduced.
- The host principal join requires the authenticated owner-bound root
  `receipt.peer` PID/start, the transferred consumer receiver PID/start, a sole
  independently inspected actor with matching start/parent/application root,
  and a sole inspected credential. Required creator/session facts independently
  join the inspected final source and their actors. Missing, ambiguous,
  malformed, Worker-associated, foreign or changed evidence refuses.
  `legacy_input.pid` stays supervisor1. Native compositor group selection is
  unchanged.
- `expected.required_hotkeys` carries the initial independent role proof into
  strict reduction. Creator identity must equal the prepared final creator;
  its parent must be the exact required session, whose parent is init1.
  Namespaces match the exact seed/init binding. The reducer removes obsolete
  log-only `terminal_required_failure` attachment and requirement, without a
  compatibility fallback. Positive same-creator SIGKILL/death and every
  root/app/live-phase/held-release/deadline/parent-stop/consumer/helper/kernel/
  publication/home/authority/cleanup join remain. An absent container still
  cannot establish the required role or its failure.

**Observed proof and failed methods.** Final hostPython3.14 focused execution
passes232 controls in16.26seconds with explicit no-coverage and an owned base.
It includes public coordinator acceptance/refusals, role/process schema
mutations, same-creator signal/death, original terminal deadline and cleanup
refusals, aggregate/replay consumers,14 public integrity cases with actual
processes/pidfds, and one unchanged native positive control. The old42 batch
is not rerun. The first integrated batch retains six fixture failures and196
passes because a copied final-removal creator retained the old parent1.
Correcting only that copied fixture produces the subsequent187-pass affected
batch before final verification; no production predicate is relaxed.

Separate throwaway success and death-during-inspection process smokes both
exit0, invoke the installed inspection once, leave zero descriptor delta and
reap direct children and descendants. The death case is refused with the
actual `FileNotFoundError`. Docker, installed command paths and container PID
numbering are modeled; host parent/start, pidfds, executable/namespace facts
and owned cleanup are real. This is not actual container namespace, GPU,
input-device or installed-image acceptance.

Targeted changed-contract typing passes all seven Python files. Its imported
modules are silent, so this is not whole-project typing. A missing fixture
callback annotation is corrected without an ignore. A later fixture-only
invocation reports installed-package typing context errors; the proper
explicit source context passes. New-code Ruff diagnostics are fixed without
suppressions and the new fixture plus terminal reducer pass Ruff. The full
changed-file check still reports12 older untouched diagnostics across five
files, not a clean static gate. Only newly owned blocks are formatted.

The exact source contract, commands, smoke outcomes and limits
supersede the initial group handoff's source claims without rewriting its
receipt. All original image failures remain. Existing ec78/build9a77 still has
frontend/five ordinary passes, six live diagnostic passes, combined aggregate
FAIL and MrBoom NOTRUN. No old record acquires missing role mapping
retroactively. No build, transfer, native case, service, catalogue, registry,
source overlay, full suite, coverage or all-files hook occurs. Ticket10 remains
In progress for coordinator source/proof review and any separately granted
guarded same-image checkpoint.

### Same-image role-proof checkpoint stops at initial integrity,2026-11-30 08:38UTC

The one authorized checkpoint after parent review of the HOST role/principal
correction fails before receiver input authority. Frontend passes and its
1280×720 capture shows EmulationStation's Atari2600 carousel. The receiver
case fails at its initial `integrity` call after0.330905seconds, following a
successful separate `inspect` call in0.281306seconds. No `seed_transport` or
receiver `lease` call is dispatched. All five ordinary receiver assertions
and all eight diagnostic phases are not-run in this attempt. MrBoom remains
not-run after the first unexpected failure.

Bounded retained-record research reads the original report, startup
observations and existing exact-owner passive console, then traces the
authoritative HOST dispatch. `docker_inspect_runtime` selects
`_legacy_required_hotkeys` for this backend and diagnostic mode. That path
checks owned init, namespace mapping, exact command roles, parent/executable
identity and installed-source association around one installed inspection.
The helper serializes this failure as `native/unclassified`. This establishes
a `NativeError`, not an OS exception or subprocess timeout, but does not
identify which binding or role predicate refused. The report does not prove
how far that integrity call progressed or that its installed inspection ran.
The later evidence-collection deadline is secondary to the original refusal.
Console XIO lines during owned cleanup do not establish an earlier input fault.

No new runtime query, replay, source fix, timeout change or extra observer
occurs during this research. The role/principal correction is not qualified
by this failed attempt. Earlier frontend/five-receiver/six-live-phase results
retain their original image/run bindings and are not copied into this report.

Both cases independently leave their owned containers, lobbies and homes
absent. The maintained session releases its reservation. All13remote and
9local protection/health predicates pass, including complete image/container
comparisons, protected configuration/effective APIs, selected homes/recovery,
Wolf/Pulse, exact current image and current TAR. Only frontend reaches an input
lease, with its effective Docker/kernel envelope verified first.

The initial integrity refusal remains unexplained at this checkpoint. Parent
review must choose a separately authorized discriminator. No unchanged retry
or product change is authorized by this result.

The retained startup table does contain all expected coarse roles. Its last
complete observation has supervisor1359593, session1359730 under that
supervisor, hotkeys1360673 under that session, and receiver1360769 under the
same session. `startup_processes` accepts only the same fixed Docker-top header
expected by the new locator. This proves header compatibility at those startup
observations, not the later integrity call's actual top/proc contents. The
request's immutable diagnostic command is the expected installed
`transport_probe.py`; the selected image's entrypoint is the unchanged
`startup.py -- entrypoint.sh` chain. The frontend's earlier successful
integrity follows the nondiagnostic legacy branch and does not qualify the
new diagnostic init/role checks.

Source comparison identifies a specific command-spelling incompatibility.
`runtime._entrypoint` executes the privilege-drop tool with `session.sh`.
The exact ec78 staged `runtime/session.sh`, like the maintained wrapper,
executes `python3 "$HERE/runtime.py" session "$@"`. The new
`_legacy_pin_roles` expects session argv0 to be the absolute
`/usr/bin/python3`. Shell command lookup does not itself replace the command
word used as argv0. The creator instead comes from `LegacySession.spawn`
using `sys.executable`; it need not have the session's argv0 spelling.
This is a source-level incompatibility, not an observed raw-proc command or
proof of this run's exact throwing predicate. The retained allowlisted role
table deliberately discards argv0 spelling. No current dead-process query
could recover those missing bytes.

The smallest proposed discriminator is HOST-only fixed error classification,
not a production behavior repair. Add the existing fixed init-binding and
required-hotkeys visibility, binding, ambiguity, change and installed-binding
messages to `OPERATION_FAILURES`, using its existing category/code/errno
envelope and validator. Do not serialize messages, arbitrary argv, logs or
private payloads. Distinguishing command-match from other binding checks
would additionally require a fixed command-role failure code at that existing
branch, not another observer. Parent review owns any such source change and
any later case grant. The original failure stays `native/unclassified`.

### Approved exact session command correction,2026-11-30 08:47UTC

Parent authorizes the bounded HOST correction and fixed failure categories,
not a runtime change or another installed case. The role matcher now accepts
only the two legitimate session argv0 forms, `python3` and
`/usr/bin/python3`, followed by the exact installed `runtime.py session`
and immutable configured command tail. Creator matching remains absolute.
Installed Python executable identity, actual host parent, namespace/start
mapping, pidfds, one installed inspection and all source/receiver/terminal
joins remain unchanged. Five fixed legacy role error codes join the existing
init codes in `OPERATION_FAILURES`; the existing failure envelope and validator
carry only category/code/errno, never raw messages, argv or private logs.

The regression starts a real owned shell executing `exec python3`, using the
selected hostPython3.14 environment. The fixture reads actual `/proc` argv0
and preserves those bytes when modeling only unavailable installed paths
and container numbering. Public integrity first refuses before inspection,
giving the expected RED, one failed case. After the correction, initial15
role cases pass. The fixture then crosses actual `native_remote.main`
serialization, with public fixed-category assertions for real role refusals.
That16-case batch passes. Final affected proof passes24 controls, including
the existing seed/init guards, bare-command wrong-tail and wrong-executable
refusals, unauthorized interpreter spelling, wrong roles/root/source/start/
parent/namespace, visibility/ambiguity and process death/change. All owned
direct children and descendants are reaped with zero descriptor delta.

Targeted three-file mypy and fixture Ruff pass. Changed-file Ruff retains
three older untouched diagnostics, not a clean static gate. New shell-path
and line-length diagnostics are corrected without suppression; only owned
blocks and the fixture are formatted. Direct review finds no relaxed
executable/lifetime/role association or added payload field.

Commands, RED/GREEN results, limits and source contract
are ready for parent review. Docker, installed paths and container PID
numbering remain modeled in these process tests. The original installed case
stays failed with an unobserved exact root predicate; attribution to this
proven source incompatibility remains inference. No native replay, build,
transfer, image/runtime change or full gate follows from these checks.

### Same-image checkpoint reaches terminal request interruption,2026-11-30 08:52UTC

**Question and method.** After parent review of the HOST role/principal and
exact shell-argv correction, execute one guarded resident ec78/build9a77
frontend, five ordinary plus combined eight, then MrBoom720p60 checkpoint.
The fresh owned checkpoint uses the maintained native coordinator and existing
collectors, isolated transient app/runner/homes,
read-only eligible media and renewable root input authority. No image build,
transfer, retirement, new reader or production change occurs. HostPython3.14
runs inside4GiB max/2GiB high/swap0/CPU2. All ten prelease observations pass
the actual Docker and kernel4GiB/equal MemorySwap/CPU4/512PIDs, bridge/private
IPC and exact three-capability bounds.

**Actual outcome.** The08:51:50–08:52:37 checkpoint takes46.354seconds.
Frontend passes with complete evidence and cleanup; its reviewed1280x720
capture shows the stock ES carousel. All five ordinary receiver assertions
pass. Six live root/consumer phases have passing internal rows, not aggregate
acceptance. Root final removal records a required-daemon terminal fault;
consumer final removal fails, completion remains not-run and MrBoom is
not-run. The coordinator stops at this first failed receiver case.

Initial installed integrity now actually succeeds: HOST independently joins
the same hotkey creator664 to required session8, parent1, using live
start/namespace/executable identities and the installed inspection.
Authenticated receiver principal supplementary groups are exactly
`[0,26,303,1000]`, matching the independently derived expectation rather than
Worker groups. Seed and input leases follow this successful initial join.
This qualifies those initial observations, not the failed terminal proof.
Read-only reduction of the retained aggregate refusal finds exactly three
true terms: failed consumer status, nonempty consumer errors and failed
consumer cleanup. It does not identify a remaining role/principal mismatch.

**Failure localization.** Consumer `remove-final` has no `root_phase`,
`terminal_observation` or snapshots and says `held_release: missing`.
Its error is `Legacy terminal parent stop exceeded original absolute deadline`.
In the exact staged/current consumer source, the SIGTERM handler raises
through the destructive request before root-reply assignment. The exception
guard uses the same error for `deadline is None` and an elapsed deadline.
The retained phase lasts256.043435ms, not an observed two-second expiry.
This is a pre-root-reply-publication interruption race. Exact interrupted
instruction, response consumption and kernel signal-sender provenance are
not retained.

Root creator disappearance is1673427692972807ns; root phase ends
1673427693412117ns; consumer finally runs at1673427693871674ns. Thus the
root phase finishes about0.460ms before consumer finally. Root has SIGKILL9,
same creator death, closed duplicates, ENODEV and sysfs disappearance;
independent HOST observes whole-udev retirement, metadata/sysfs absence and
ordinary container absence. Root `events.final` is empty and explicitly
requires consumer release observation. These facts prove neither a
root-emitted SPACE release nor actual SDL consumption. The foreground exits
without forced kill, with pinned complete typed Xlib display-loss stderr;
cleanup correctly refuses because terminal release/parent timing is absent.

**Ordering contract and rejected shortcuts.** Existing HOST
`_legacy_terminal_observation` and runtime `stop_consumer` demand
`root.end <= observation.before <= release_observed <= parent_stopped <=
deadline`, with exactly two seconds from observation start. Here
`release_observed` is the diagnostic parent's completed validated snapshot,
not the child's event timestamp. SDL `event.monotonic_ns` is set after
`SDL_PollEvent` consumes the event; it is not root emission or Xserver
generation time. A record-only SIGTERM handler could preserve the already
in-flight reply and passive evidence, but any snapshot validated after the
first stop still fails this current contract. Never replace that stop time,
relabel late receipt as earlier release, mask signals, delay required-parent
shutdown or manufacture release from device disappearance.

The smallest unchanged-contract evidence repair proposed for parent review
is a separate pre-request entry/first-stop record, retention of partial
reply/snapshots and distinct pre-ack/pre-release/elapsed-timeout dispositions.
The existing bounded request and post-reply two-second window must remain.
Moving the same observation start before the request contradicts the current
`root.end <= observation.before` join; even a tighter request-inclusive
window needs an explicit timing-schema decision. Arming alone also leaves
the handler's destructive raise. Accepting child-consumed release before
SIGTERM despite parent receipt afterward would change the implementation's
current ordering requirement; parent must decide whether that is an
overconstraint relative to approved no-stuck-key behavior. No such source
change, weakened assertion or further experiment is made here.

**Closure and limits.** Both cases independently leave their owned container,
lobby and home absent; the maintained reservation and native ownership are
released. All13remote and9local terminal predicates pass for complete
images/containers, protected config/API, selected home/recovery bytes and
metadata, Wolf/Pulse and exact ec78/current TAR. LOCAL5df3 and protected
F/E/original43/stable51f/official inputs remain. This is the established
selected-home guard, not a recursive audit of every production-home file.
No tests, build, transfer, retry, retirement or service/catalogue action
follows failure. An analysis-only predicate projection first fails with a
Python generator-scope NameError; the corrected read-only projection passes.
Both analysis attempts remain recorded and do not replace the native failure.

The checkpoint preserves the native failure separately from both read-only
analysis attempts. Ticket10 remains In progress, all acceptance criteria
unchanged. Parent reviews the observation-order contract before any new
implementation or separately authorized case.

### Approved legacy final-shutdown diagnostics,2026-11-30 17:14UTC

The narrowly approved Ready amendment supersedes only the old requirement to
observe final delivery before ordinary legacy parent shutdown. Production
`LegacySession`, `ProcessSupervisor`, input routing and their lifetimes are
unchanged. The first six live phases retain exact held-release/focus/sequence
proof; native continuation retains its existing contract.

The app diagnostic now starts the same two-second observation budget before
the destructive request and records the first SIGTERM without raising through
the request. A received reply is validated normally. A shutdown-interrupted
reply retains its actual error and no copied root phase. HOST requires the
independent durable root phase in either case; it still joins the same prepared
required creator/role, actual SIGKILL/death, final withdrawal, kernel metadata,
revoked authority, stopped application/session and independent owned cleanup.
No observer, grace interval, reload or service cycle is added.

After SIGTERM the app requests no further snapshots, discards a snapshot that
completed after stop, and never promotes late data to an observed release.
Only actual complete pre-stop consumer release can be `observed`; otherwise
the terminal and completion checks explicitly retain `held_release:
unobserved`. Partial pre-stop samples still undergo identity, event, sequence
and focus checks. Terminal qualification is not a final delivery pass.
Consumer close retains its three-second bound and rejects forced/late cleanup
or arbitrary nonzero exits; the existing exact pinned Xlib-I/O exception is
still required for its typed return-one disposition.

**Source evidence.** Real process/socket SIGTERM regression first produced
two failures and one passing post-release control. The corrected ordering
controls passed, then all16 ordering/EOF and normal/typed-XIO/forced/unexplained
exit combinations passed. The public reducer's28 independent-root/cleanup
controls cover missing or late stop/close, forced exit, foreign child/creator,
missing death/root/withdrawal, kernel metadata, authority cleanup, invented
release and post-stop sample. The affected focused selection passed623 tests;
six unchanged public root lifecycle controls also passed. Strict mypy passed
all seven affected Python files. Scoped Ruff still reports seven pre-existing
findings in those files; the earlier broader12-finding gate is not reopened
or claimed clean.

Source handoff and exact commands
retain RED/GREEN, final socket smoke and scope. These local model/process seams
do not establish an installed shutdown, root/kernel authority, GPU input or
physical delivery. Existing failed ec78 reports remain failed. No build,
transfer, native case, retirement, catalogue or service action occurred.
Parent source review precedes any ordinary new image; ticket10 remains
In progress.

### New43 diagnostic receipt lifecycle,2026-11-30 18:03UTC

The first new60de runtime checkpoint passes frontend and stops in the HOST
receiver reducer. It does not fail production shutdown: the app retains six
live phases, terminal-fault with no consumer error, actual release before
parent stop, and clean bounded cleanup. All13 remote and9 local independent
closures pass. The original failed report remains failed.

The removed HOST shortcut-metadata exception required absence both before
and after source destruction. Actual `/run/udev/data/c13:75` has an initialized
record before removal and is absent afterwards. Applying that lifecycle to
the existing legacy fixture first fails the public reducer. Reusing the
ordinary pinned identity/after-absence check fixes it;430 focused tests pass,
including missing, retained and wrong-path shortcut metadata refusals.

A separate retained replay reaches a helper identity mismatch: pid752,
parent1, start170591442 and namespace inode4026532638 agree, while the initial
executable inode53635764 differs from the ready creator's53638183.
The matched stock script's `/usr/bin/env python3` shebang makes an interpreter
exec plausible, not yet proven by those numbers alone. A new public-receiver
fixture preserves a real inherited creator across a gated Python-to-sleep
exec. It reproduces the same early/ready receipt mismatch. The diagnostic now
checks the helper's original live process pin and source readiness before
independently reading its process and creator receipts. The controlled test
passes; HOST executable equality remains strict. The initial fixture's
unavailable `/bin/sleep` attempt and corrected-path RED are both retained
in tool evidence, not counted as runtime qualification.

The subsequent read-only, device-free inspection of exact60de resolves that
inference: actual `/usr/bin/env` is device65/inode53635764 and actual
`/usr/bin/python3.12` is device65/inode53638183, matching both retained
process receipts exactly. It uses stock3.12, network none, no mounts and
the4GiB/equal-swap/CPU2/512-PID envelope, then removes its owned container.
All20 independent closure/protection checks pass.
Actual stock metadata and comparison.

The three-file focused diagnostic run records476 passes and one failed
incidental internal exception-type assertion: invalid unfocused release
expires via socket TimeoutError rather than ProbeError. Public orchestration
already catches OSError and finalizes. The test now checks the actual failed
publication, unobserved release and passed unforced child cleanup, not an
internal exception subtype; runtime handling and original deadlines do not
change. The20 terminal/real-exec controls pass,19 public legacy evidence
controls pass including wrong helper executable device/inode, and mypy
passes all seven affected files. These source/process checks still do not
qualify a rebuilt image or retroactively pass new60de.

### Legacy terminal private-node snapshot,2026-11-30 18:41UTC

Actual d7e3 proves the prior metadata and helper-exec fixes, but its first
core run remains failed at HOST terminal-node validation. Root records
`/dev/input/event9` before and after as `[93,27,3401,8192,0,1000]` while
the actual reader reports ENODEV19 and original sysfs is absent. Required
creator death, empty creator descriptors and root duplicate closure are
observed. HOST later independently proves container absence and exact
sysfs/whole metadata retirement. The app preserves six live passes,
terminal-fault with no error, clean bounded consumer cleanup and explicitly
unobserved release; parent stops221.633ms into the original two seconds.
All13 remote and9 local independent closures pass.

Parent reviewed these facts against Ready115/243 and confirmed that kernel
withdrawal does not require inventing a private-path unlink before ordinary
namespace teardown. The HOST-only legacy final branch now permits explicit
null or the exact same complete six-field integer node identity. It still
requires actual ENODEV, absent original sysfs, exact creator/descriptors/
duplicate closure, original bounds and independent ordinary lifecycle/
kernel/authority/resource absence. Different, truncated, missing or coerced
identity fails. Metadata/publication and ordinary/native removal do not
change. The stale node remains recorded as present.

The new public-seam positive first fails RED.94 targeted controls and
three-file mypy pass after the correction, including every changed identity
field, malformed proof, surviving kernel/session, wrong death/cleanup,
late observation, ordinary source and native retained-node negatives.
The first new native-control fixture mutated a detached record; its
39-pass/one-failure run is retained, and only that fixture assignment was
corrected. A separate retained actual reduction passes eight checks without
rewriting the original failed report. Fresh changed-HOST acceptance still
must run; this source-only correction does not itself qualify d7e3.

Exact failed operands, RED/GREEN and scope

### Corrected43 private Wine visibility closure,2026-11-30 19:52UTC

Actual new85 normal/stock-installed verification passes independently.
The separate headless Wine guard fails on proc-environment visibility;
its wrong dumpable0 no-Wine assertion also fails. Same-actor exec control
passes with dumpable2→1 and denied-before/readable-after at unchanged
UID/GID/groups1000/NoNewPrivs1. One changed guard proves that for app622 but
fails on a different actor626, whose state/start/pidfd were not retained.
Do not classify historical626 as live/dead/Wine or turn the fixture green.

Every one of these experiments independently passes all19 protection
predicates and exact owned-container absence. There is no observed leak to
hide and no authority/prefix guard is relaxed. Failed records, successful
discriminator and missing causal operands.
The authorized extra missing-operand observation is unstarted and deferred
behind actual native mechanics; this headless fixture is not a stream/
native prerequisite. New85 core/ordinary/Xenia acceptance is still unrun.
Prior d7 core/seven-case13remote/9local closures remain only d7 evidence.

### Observed private Wine PID1 lifecycle,2026-11-30 20:28UTC

The authorized observational continuation fails on new actor625. Application
and independent root observations retain matching kernel start171489690,
stateZ, PPid1, commwineserver, UID/GID/groups1000, one thread, empty argv,
root-owned0400 environ and ready pidfd. That actor has exited and remains an
unreaped adopted child of this fixture's PID1. It does not establish the
destroyed historical626's state. Actual application credentials and readable
own proc remain unchanged after exec. All19 protection predicates and exact
owned-container absence pass.

The private root fixture blocks `waitpid(direct_app,0)` while that application
executes its prefix-specific `wineserver -w` and unchanged same-UID proc scan.
It never reaps the Wine children adopted by PID1. Existing production lifecycle
patterns reap adopted exited children with `waitpid(-1,WNOHANG)` during
teardown; this is a fixture lifecycle defect, not permission to suppress a
live or unknown proc failure. The diagnostic observation does not fix it.

Coordinator authorizes one explicit bounded fixture-only barrier: after the
original prefix-specific Wine wait, the application requests reaping over one
owned socket. Root records actual PID/start/state/wait status, reaps exited
adopted children and ACKs only the completed operation. Unexpected direct-app
exit remains its actual failure. The original proc scan remains unchanged and
every live/unknown EACCES is fatal. No async signal-handler race, extra ptrace/
capability, permission suppression, production guard change or deadline
extension is admitted.

Failed actual two-observer record and causal disposition
remain separate from the prepared, not-yet-run changed fixture.

The one changed fixture then PASSES: real installed Wine fresh/warm/cold
readiness, registry flush, LF/CRLF timestamp compatibility and all retained
bad-prefix/catalogue preservation/refusal checks complete. Three request/ACK
barriers retain actual exited-adopted PID/start/state/wait statuses before
unchanged proc scans. The app's own status remains separate; no permission
exception is swallowed. The actual command exits0 in31.936seconds, its owned
container is absent and all19 independent protection predicates pass.
Changed private-fixture result and reaped identities.
This closes the device-free fixture's lifecycle defect; native Wine/guest and
physical-client evidence remain their separate gates.

### Maintained parent-input resource admission,2026-11-30

Preparing affected44 requalification exposed missing explicit resource limits
on the remote pytest driver and its producer, consumer and held-source
consumer. Coordinator authorizes resource-only maintained HOST/test changes:
driver4GiB/equal total swap/two CPUs/512PIDs; every child4GiB/equal total
swap/four CPUs/512PIDs. Existing capabilities, mounts, renderer, input,
assertions and deadlines remain unchanged. This changes no baked runtime
bytes, application guards or native-parent-input helper.

The driver inspects its own exact owned Docker configuration and kernel
cgroup-v2 limits before exec of pytest. Each child initially waits behind a
single existing-stdin shell gate; only successful exact image/owner/container/
PID, Docker and kernel admission releases its original command. Remaining
readiness time is measured from before launch. Held-source controls use the
same admission, not an unbounded alternate fixture. Original resource proof
files join their independent cleanup receipts during retained review.

The real gated-child local seam first fails for missing resource API, then
all18 role/limit cases pass. A separate acceptance test first demonstrates
that twelve passing pytest cases wrongly pass without resource proofs; the
reducer now requires those proofs, including the driver and held-source.
These tests use independently modeled Docker/kernel observations, not native
Docker enforcement evidence. An initial default pytest cleanup warning is
retained; subsequent runs use owned basetemps, without removing unrelated
pytest garbage. A long owned basetemp then causes an actual AF_UNIX path-limit
failure after48 passing checks; the method changes only to a fresh short
owned basetemp. Actual focused/native results remain separately recorded.
The completed focused tranche then PASSES all74 tests in20.19seconds, using
the fresh short owned basetemp. This includes actual
gated-child refusal/admission for all three resource roles, complete twelve-
item gate/review flows, and refusal of missing, kernel-drifted or unreleased
resource proof despite passing pytest cases. No broad suite, static/coverage/
hook gate or actual44 native enforcement is inferred from those model tests.
Commands, failures, scope and exact next gate.

### HOST lease after ordinary container withdrawal,2026-11-30 22:51UTC

The saved current44 MrBoom application probe passes title/menu/exit and the
independent stock hook receipt, but the whole HOST case fails
`native/docker-command`. The next failed Docker argv/result was not retained.
A natural exit between collection and renewal remains an inference for that
historical case, not an established attribution.

The existing public coordinator and delivered SSH helper reproduce a concrete
defect. A real owned child returns zero, the external Docker fixture withdraws
its complete owned ID after the previous collection, and the next lease
inspection returns Docker's exact missing-object response. Before correction,
the public regression fails with `native/docker-command` despite a complete
final report and clean independent cleanup. The retained prior-worker RED is
one failure in1.94seconds; its original report remains unchanged.

[Docker CLI's inspector](https://github.com/docker/cli/blob/master/cli/command/inspect/inspector.go)
flushes an empty JSON array when no objects were inspected and returns status1
for an inspection error. Empty output alone does not identify absence. The
correction requires exactly status1, stdout `[]`, one exact complete-ID
`Error: No such object` stderr line, a successful independent all-state query
proving that same complete ID absent, resolved prior startup and the unchanged
owned state pin. Any unknown/authentication/extra/malformed error remains fatal.
No generic Docker-error catch, retry or added deadline is introduced.

The remote operation deletes the old lease through its pinned root control
directory and returns `confirmed=false,completed=true`. This is withdrawal,
not successful application completion. Within the original scenario deadline,
the host repeats independent discovery/collection, requires a final report and
applies all existing report, normal original-emulator/window/launcher and
stock-hook checks before ordinary independent cleanup. Missing/failed reports
or ambiguous completion cannot qualify. Required native frontend live-actor
inspection remains strict.

The strengthened fixture observes the child's live PID/start, readiness,
ordinary completion request, zero wait status and reaped absence. Its external
Docker/probe observations remain modeled; it does not qualify stock, GPU or
native behavior. A pre-completion37-control tranche passes in16.01seconds.
The added-control command records64 passes and one failed fixture mutation:
the copied file mapping was not republished. Correcting that fixture only
produces18 passing completion controls in20.77seconds, including invalid
completion/authority, missing/failed reports, startup/pin/presence and strict
Docker-error cases. Exact focused results
remain separate from the failed command and its unchanged report.

The one changed-HOST real44 MrBoom scenario PASSES in35.348seconds with actual
normal stock completion, independent hook receipt and owned absence.
Its own four captures show MrBoom title, both actual Quick Menus and returned
title; the supported independent review publishes a separate reviewed report.
No completed-lease response occurs in this run. It is a successful changed-HOST
scenario, not proof of the historical failure's cause. No runtime/native-helper
bytes or original deadlines change and no rebuild is needed.

All nine local protection checks pass. The raw13-field remote closure remains
false only on Pulse auto_null/monitor object0→2 and rate44100→48000; names,
module, sample format/channels and IDLE state agree. Both actual queries succeed
on the same pinned Wolf and every other protection/absence predicate passes.
This exact dynamic difference is classified separately, not silently
normalized or claimed byte-identical/heard-audio proof.
Actual result, classification and own supported review.

## HOST lobby-stop disappearance contract,2026-12-01 00:02UTC

### Result and causal limits

The public `Operations.dispatch` seam reproduces a real cleanup defect: an
independently observed owned child exits normally after the original live
lobby snapshot, then the exact documented missing-ID HTTP response fails
the old helper as `External operation failed: curl`. The saved RED is
1failure/0.27seconds; the first minimal GREEN is1pass/0.18seconds.
This proves that interleaving is mishandled, not that it caused either
historical `native/unclassified` cleanup failure.

The deployed Wolf [stop endpoint](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/api/endpoints.cpp#L514-L527)
returns500 for the missing lobby. Its [response definition](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/api/api.hpp#L32-L35)
defines literal boolean `success=false` plus `error`. No HTTP failure body
was retained by the original ordinary cleanup; its exact failed subphase
and historical cause remain **UNKNOWN**.

### Narrow HOST correction and proof

Only `lobbies/stop` uses one `curl --fail-with-body` request and a status
trailer. A bounded response with curl22,HTTP500 and exactly
`{"success":false,"error":"Invalid lobby ID"}` permits a new independent
proof, not immediate acceptance. That proof requires the same live Wolf
identity/start and successful Pulse health, no resource referencing the
owned home/owner/lobby, successful all-state absence of the complete original
container ID, all original path/marker pins and no input lease. It grants or
extends no authority. Normal200success remains normal success; every other
HTTP, PIN, authorization, malformed, ownership and infrastructure error
remains fatal. Original deadlines and the single POST are unchanged.

The final focused public-contract run passes52tests/1.05seconds, including
42real-child response/state/health controls, existing stop identity and state
removal contracts. The preceding expanded run retains70passes/1fixture
failure/21.86seconds: a replaced-Wolf-ID test had not registered the new
ID's modeled Pulse command. The fixture now uses the actual inspected ID;
no product failure was suppressed. That expanded run also passed the
18delivered completion/missing/failed-report controls and independent stop
failure control. All original failed reports and check logs remain unchanged.
Actual focused logs
and first RED
are retained separately.

The prepared asynchronous GPU-race adapter was **not run**: no allocation,
actor, lobby, POST or input grant occurred. The coordinator superseded it
with this deterministic seam proof and one traced changed-path ordinary
MegaDrive smoke; unused executable adapters were removed. The retained
static-admission record explicitly says NOT RUN.

### Next

Complete the one approved traced MegaDrive smoke and its independent closure.
It remains diagnostic changed-HOST evidence on old4dda, not final-source
image qualification. The neutral runtime publisher relocation still requires
final normal44/43 builds and affected installed/native acceptance after final
HOST/source checks. Both physical operator acceptances, shared full
pytest/canonical80%coverage/hooks and historical intermittent-risk disposition
remain separate unfinished gates.

### Actual changed-HOST MegaDrive smoke,2026-12-01 00:04UTC

The one approved smoke passes42.441seconds through the maintained qualifier
on old4dda, with normal pinned-emulator exit, stock launcher0, no forced
teardown, real Guide+Start edges and stock integrity unchanged. The actual
single stop POST returns curl0/HTTP200/`{"success":true}`. The trace reads
the functional helper's existing trailer without changing argv/stdout/body
or adding another marker. This exercises the normal200path, **not** the
500missing-ID confirmation branch. Its causal proof remains the deterministic
public seam above, and the original historical failures remain UNKNOWN.

All12non-Pulse raw remote and11local closure predicates pass. Raw Pulse
equality remains false solely for auto_null/monitor IDs8→10; all other
fields are identical, successful queries use the same pinned Wolf/start,
and owned actor/reservation absence plus six-file BIOS cleanup pass.
The exact separate classification
does not normalize endpoints globally or claim heard audio. Original failed
ordinary receipts are directly byte-preserved. No extra native retry, stop,
manual reservation cleanup, repair, image effect or runtime overlay occurred.

Actual trace, maintained case, nonexecuting method and closures
remain; the temporary executable driver is removed and resources released.
Source/tests stay frozen for the coordinator's final measurement/hooks.
Final runtime-image rebuild/qualification and both operator acceptance gates
remain separate required work.

### Honest no-session caller contract,2026-12-01 00:58UTC

The third configured full invocation retains1,561 passes, two explicit
capability skips and one failure: an old `test_input_transport.py` helper
still demands a passed eight-row legacy receipt and continuing Worker.
The actual fixture directly owns Broker/app peers but no LegacySession
supervisor or required parent-stop sender. Its two-second missing-parent-stop
refusal is correct, not an established coverage-overhead or production fault.
The separate strict HOST-boundary caller already documents that same absence.

All lifecycle callers now select `legacy-no-session`, without a stale alias.
The test retains six passed live phases, source release and real app wait,
stock helper identity, actual final SIGKILL/death/absent descriptors/ENODEV,
neutral root state, explicit terminal-fault and independently closed children,
owned input FDs, metadata and sockets. Its app observation must fail with no
parent-stop timestamp, using the original absolute two-second accounting;
strict HOST qualification still refuses. Native complete-eight continuation
and all earlier source-loss/replay/refusal controls remain strict.

The first complete covered selection retains452 passes/two failures:
an introduced assertion used the wrong nested phase-boundary key, and a
pre-existing slow-send test charged first covered child startup against its
synthetic100ms remaining reply budget. The former now reads the actual
`phase_boundary.after_ns`. The latter obtains normal readiness through the
same existing bounded snapshot before beginning that independent slow-send
operation. It changes no production code, two-second/remaining100ms/three-second
deadline, child coverage, consumer, reader or exhausted-budget negative.
Other normal cold-child startup tests remain unchanged; there is no fixture-wide
warm-up. Original failure and causal disposition
remain intact.

All three complete affected files then pass454 tests in204.14seconds under
configured branch/subprocess coverage, ordinary0022, known libraries and the
unchanged4GiBMax/2GiBHigh/swap0/two-CPU host scope. The actual contribution audit
validates all262 fragments in one complete lossless combination. Scoped Ruff
and format checks pass all four changed Python files, without formatter writes.
This focused measurement is not the full canonical80% gate.
Passed checks and exact source freeze
are separate from coordinator's next whole all-failures invocation.

Positive real-parent controls remain, not a negative-only replacement:
[`test_legacy_terminal_signal_keeps_real_socket_reply_without_late_release`](../../../../../tests/integration/local/test_native_transport_probe.py)
passes all16 actual SIGTERM/Unix-socket before-reply/EOF/after-reply/after-release
and ordinary/typed-XIO/forced/unexplained combinations. Other terminal positive
and refusal controls are included in the complete passed file. The unchanged
cold-child privilege/ancestry and normal-phase tests retain their actual first
snapshot and original startup boundaries.

Historical actual85 receiver qualification
separately proves real installed required-session shutdown: machinePASS,
root/app terminal-fault, creator death, no duplicates, parent stop within
the original two seconds and clean owned teardown. Its final release is
explicitly **unobserved**, never a delivery pass. Old85 is not final-source
acceptance after publisher relocation. Both final images still require their
own actual-stock/native/client gates. No build, native, retirement, transfer,
production or service effect occurs in this caller tranche.

### Selected init-reader fixture prerequisite,2026-12-01 01:25UTC

The complete all-failures invocation retains4 failures,4,792 passes and two
explicit capability skips in999.69seconds; all four whole statics pass.
Every failure is one actual-PID1 keyboard reader test's parameterization.
Its fixture omitted the now-required selected immutable configuration, so
the actual file read failed before the intended strict init-identity refusal.
The configured full run remains failed, and its printed coverage is not
canonical gate acceptance.
Original complete run
is retained unchanged; it is not rerun to confirm.

All root-init callers were inventoried. Native and legacy actor/shortcut/
keyboard observations require their selected allowed init command. Other
fixtures already stage that configuration or explicitly model their admitted
init boundary. The public runtime inspector documents `OSError` when required
runtime files or kernel observations are unavailable. No wider production
catch, default profile, fabricated init identity or relaxed command guard is
appropriate for this host-only fixture.

The owned keyboard fixture now redirects only its runtime resource directory
and extends its existing root-owner metadata model to the real selection file.
Selected43/44 cases write actual read-only profile records, retain real PID1
procfs/credentials/command, and must still fail strict identity authentication.
A separate explicit missing-selection case retains `FileNotFoundError`, never
an assumed backend. All active/pending and distinct build-binding variants
require one real kernel pidfd and actual `EBADF` after its cleanup; present
selection bytes remain unchanged and missing selection remains absent.

Complete reader and release-selection files pass52 tests in4.57seconds under
configured branch/subprocess coverage, the same known libraries, ordinary0022,
private0700 evidence and unchanged4GiBMax/2GiBHigh/swap0/two-CPU scope. The
one-fragment lossless contribution audit completes. Scoped Ruff/format pass
both files without formatter writes; only the reader test file changed.
Causal disposition
and covered result/source freeze
preserve the distinction. Coordinator owns the next complete measurement,
canonical80%, statics and stable hooks. No runtime, image, SSH, Docker, native,
build, retirement, transfer or protected production effect occurs.
