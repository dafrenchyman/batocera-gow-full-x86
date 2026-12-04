# Research: remaining v44 native qualification failures

## Question

Two independent ticket09 questions remain after the repaired input path passes:

1. Which operation caused the packaged inspector's original unhandled FileNotFoundError, and can ordinary optional-process exit incorrectly abort inspection?
2. Which predicate or timing condition prevented Xenia's original startup barrier from completing despite a later valid guest?

A deterministic local reproduction can establish a source defect without proving that it caused a historical native failure. An instrumented pass cannot replace failed normal-image acceptance. Missing historical observations remain unknown.

## Context

The [Ready spec](../spec.md), [exploration](../explore.md#next-discussion-queue) and [ticket09](../tickets/09-v44-qualification.md#progress) own the contract. Ordinary image `a2a928c2fd4c…`, build `e2191dfae14e…`, passes installed checks, SDK replacement and all twelve native/X11 parent-input cases without source/helper overlays. Final host Python3.14 gates pass3920 tests, one capability skip and80.01% against80%. These passing checks do not identify the remaining failure causes.

The repaired image is active in the existing beta after its separately approved single restart. The operator can test physical input while bounded local inspector work continues. One later isolated Xenia observation runs under the existing native-research permission and is now fully cleaned up. Further service restart or release promotion is not authorized.

## Method

- Read original failed results, source call chains, existing real-child/filesystem regression seams and relevant earlier Xenia research.
- Split read-only investigation between `InspectMissingPath09` and `XeniaReadiness09`; neither edited files, ran tests/software or used remote resources.
- Both attempted language-server navigation; the device reported unavailable. Their source navigation used bounded reads and literal searches instead.
- Reviewed the actual inspector creator loop/final lifetime policy and authoritative emulator lifecycle startup loop directly. No new failure was reproduced by this reading pass.
- Subsequently, `InspectExitRace09` runs the actual inspector through existing `RuntimeFiles` metadata and real owned-child pidfds under Python3.14. No-loss and two precisely timed optional-child exits complete in0.40seconds. All owned children/writers are cleaned. The worker stops on a provider error before maintained edits; the coordinator recovers actual results without repeating the failing run.

## Evidence

### Packaged inspection

- [`native_checks.py`](../../../../../src/batocera_gow/runtime/native_checks.py), lines192–207 and237–282: `inspection` translates DiagnosticError; `_Envelope.__exit__` handles other exceptions and emits only category, allowlisted class and errno. Original pathname/message/stack are discarded.
- [`native_remote.py`](../../../../../src/batocera_gow/host/native_remote.py), lines228–244 and1434–1460: the host preserves the packaged failure category; this is distinct from its own operation-error response.
- [`native_diagnostics.py`](../../../../../src/batocera_gow/runtime/native_diagnostics.py), lines1271–1297: `_native_creator` catches a vanished individual descriptor, but not disappearance of the enclosing `/proc/<pid>/fd` directory.
- The same file, lines1928–1999: every selected credential enters that creator check before optional exited children are filtered during final lifetime verification. Required daemon/compositor and active shortcut identities must remain live. Final select followed by `process_identity` also leaves a disappearance window.
- [`test_native_integration.py`](../../../../../tests/integration/local/test_native_integration.py), lines2355–2417 and2553–2690: existing `RuntimeFiles`, modeled proc metadata and real owned-child pidfds already distinguish permitted optional exits from mandatory actor loss, unknown metadata and permission failures.
- Original full1080 failure and original traced120 failure retain sanitized ENOENT before isolation, not its filename.
- Actual local failing-before result and executed smoke: no-loss returns credentials22/23/24/71 and actor22. Child71 is positively exited on the same pinned pidfd at each injected lifetime boundary. Original `_native_creator` directory enumeration raises ENOENT at1290; final select/stat raises ENOENT at929 through1983. These are two demonstrated local defects, not reconstructed native filenames.
- Corrected original smoke passes all three cases in0.244seconds with owned child/writer cleanup. Worker handoff records72 focused passes including22 new lifetime controls; post-review affected cases pass10 after incidental bad-fd message matching is replaced with errno.EBADF.

### Xenia startup

- [`emulator_lifecycle.py`](../../../../../src/batocera_gow/runtime/emulator_lifecycle.py), lines578–660: startup budget40seconds, continuous output interval2seconds, poll0.05seconds. Output requires one pinned live process, matching active PID, core/output, rendered content and transport. A false sample resets the interval.
- [`emulator_probe.py`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py), lines3673–3805: valid fresh pinning synchronously runs first-use handling. Its own ten-second subprocess limit shares the lifecycle startup deadline. Process scan, native checks and rendering also consume that deadline.
- The same file, lines4263–4317 and4474–4534: final result fields are not an atomic Observation or continuous-readiness history. Pixel evaluation can be skipped when earlier requirements fail; a false output pixel field alone does not prove a blank frame.
- Original failed probe and original fresh failure snapshot retain a valid selected x64 guest, successful first-use, selected-disc/render-window/native consumption and a live pinned actor at the startup exception. No chord or normal gameStop follows that failed boundary.
- [Historical Xenia research](xenia-upgrade-regression.md), lines402–425,476–503 and609–614: preserve actual final-Wine-actor identity, prefix isolation and Windows message/input dispatch. Discovery or a visible guest screen alone is insufficient.

## Findings

### Inspector result

The original exception escaped the installed inspector. Its exact operation and path cannot be reconstructed from the retained public response. Corrected tracing covers propagation into the actual envelope, but no later failing envelope was captured. The twenty successful startup snapshots and handled `/proc` exceptions do not establish the original cause.

The local discriminator now reproduces both gaps. An optional application child can exit after snapshot pinning and before `_native_creator` enumerates its fd directory, although the final policy explicitly permits that exited child. It can also exit between the final pidfd-ready check and `process_identity`. A pidfd pins identity, not continued procfs-path existence. The no-loss control passes, while each positive-exit control raises ENOENT in the original source. The minimum repair must use the same pinned pidfd to distinguish an allowed optional exit from mandatory or uncertain loss.

The source repair catches only FileNotFoundError at those two operations. It omits a credential only when the original snapshot pidfd positively reports that an optional child ended. Required roots/active shortcut, live missing metadata, permission and malformed/changed identity still refuse in actual local controls. Independent creator and final-input checks remain. This closes the two reproduced defects; a normal rebuild/exact-image qualification is still required and historical attribution remains unknown.

Other possible sources remain, including required actor loss, shortcut publication, device/status files and context-manager exit. Those cannot become successful absence merely because an OSError occurs. Permission, malformed metadata, changed/live identities and mandatory actor loss must still refuse.

### Xenia result

The original exception is the40-second startup output barrier. The rejected early i386 launcher is not the cause of failing to find a guest: a valid selected64-bit actor was subsequently pinned. Missing normal callbacks are downstream of failing before the chord, not evidence that callbacks caused startup failure.

The original false or late predicate is unrecoverable. Neither returned Observation rows nor `ready_since`, entry/deadline, observation duration or temporary render samples were retained. A last sample can be entirely true yet arrive too late to accumulate two seconds.

Timing pressure is supported, not proved causal. Original stock logs contain vcrun2022 installation and late graphics initialization. Inferring elapsed time from process start ticks also requires confirming the runtime tick rate. Do not enlarge deadlines, alter Wine/pinning or add retries on this evidence.

The newly scheduled exact-a2 diagnostic now retains a complete first-fresh history. Actual findings and independent closure show474 records, no overflow/error, full output30.290816seconds and barrier return32.739699seconds,2.448882seconds continuously ready and7.260301seconds left before the unchanged deadline. First-use consumes0.462625seconds in this run, not the local model's hypothetical nine seconds. The machine case passes, but no original failure recurs, so historical attribution remains inconclusive. It is explicitly experimental/ineligible and does not replace the normal failed report.

Tracing accumulates1.847261seconds inside3,327,746 callbacks; dispatch outside those measurements adds overhead too. No native timing correction is applied. Complete capture does not mean zero perturbation. Owned container/lobby/state/wrapper/empty BIOS view are independently absent. Same Wolf/start, configuration, effective profiles/apps, scoped homes and APIs/audio agree. Raw container equality is false only from61 reordered mount arrays; exact canonical records/configuration/image/state agree. Scoped preservation is not an all-userdata audit.

## Dead Ends / Failures

- The first exact-image parent harness lacked CHOWN/DAC permissions. That separate host-only defect is repaired and actual normal12 passes; it is not a remaining application failure.
- Initial inner-stderr tracing was swallowed by the remote command boundary. The corrected observer passes; missing old trace is not proof of no exception.
- Generic last32 exception events retain handled races and cannot identify the original unhandled filename. Capture the actual envelope input instead.
- The Xenia observation-only overlay passes fresh/cold, but its last32 rows are all cold or post-chord. It loses fresh startup history and is explicitly ineligible as normal acceptance.
- The startup-only twenty-inspection diagnostic deliberately stops and later times out collecting evidence. Preserve both failures; do not call it fullfrontend acceptance.
- A failed aggregate prevents supported MrBoom/xemu visual publication. Do not split or edit its status to manufacture completion.

## Reusable Artifacts

- Existing `RuntimeFiles` and real pidfd tests in `test_native_integration.py`.
- Existing deterministic Clock/Runtime seam in [`test_emulator_lifecycle.py`](../../../../../tests/integration/local/test_emulator_lifecycle.py), lines85–299.
- Executable packaged-inspection failure/privacy fixture in `test_native_integration.py`, lines4843 onward, and `native_executable_fixtures/inspection_diagnostics.py`. It raises an actual FileNotFoundError with a private filename, so a disposable observer can prove correct attribution without changing public responses.

- Validated startup observer and methods, actual local model results and newly collected native startup capture remain under that private workspace. Original disabled invocation stays distinct from the separately granted executed invocation.

## Decision Impact

The bounded source repair and subsequent normal-image verification are complete:

1. Both optional-child windows are reproduced and corrected locally. Original smoke and72focused controls pass, followed by3942full-suite passes/one capability skip,80.05% canonical coverage and stable shared hooks. Ordinary F `9ba6abee1c4f…`, build `1b111828c8af4c6992899405b3d57511`, now passes normal preservation, installed/SDK and independently reviewed native acceptance. Actual F review retains earlier failed reports and the separate failed supplemental GL cleanup. No historical native-cause attribution is inferred.
2. The startup observer is locally validated and the one scheduled native capture is complete. It demonstrates a passing first-fresh interval within the original40-second budget, not the historical cause. No additional unchanged diagnostic retry, timeout/pinning/Wine patch or normal acceptance is justified by that pass.

These results do not authorize another Wolf restart or erase earlier failures. F server acceptance is recorded separately from the experimental startup capture. Physical-client acceptance remains independent.

## Follow-Up Questions

- The inspector-repair question is resolved by actual same-pidfd controls and subsequent ordinary F qualification. Do not repeat the failing-before reproduction.
- Startup observation is resolved as a usable diagnostic with complete actual native history. Historical Xenia failure remains inconclusive; do not retry until a failure or claim its cause is repaired.
- Corrected-source gates and ordinary exact-image native acceptance are complete. F activation needs fresh scoped permission; exact-F physical operator observations remain missing.
- Actual Moonlight operator acceptance remains independent and pending.
