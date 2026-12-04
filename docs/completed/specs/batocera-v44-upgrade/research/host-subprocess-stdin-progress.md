# Research: Host subprocess stdin progress

## Question

Why do the covered host suite's remote-parent transport cases time out while the first case passes alone without coverage? Can input delivery be repaired without weakening coverage, deadlines or owned-descendant cleanup?

A conclusive repair needs a bounded real-process failure before the change, complete structured-input consumption afterward and preserved cleanup/error behavior. Source inspection alone does not establish the original blocked stack or coverage timing.

## Context

This supports [ticket09](../tickets/09-v44-qualification.md) and the [current exploration resume](../explore.md#open-questions). The actual native/X11 twelve-case input repair and both strict combined callback consumers pass with declared source/helper overlays. No repaired normal image exists. This investigation concerns host qualification transport, not another LabWC input change.

The shared batch passes hooks/types/statics, then its full suite records failures and reaches the3600-second overall deadline without final suite/coverage reporting. No unchanged full-suite retry is authorized during diagnosis. Host tests use Python3.14; parallel diagnostics are each capped at4GiB with swap disabled.

## Method

The coordinator mapped the interrupted progress stream to the unchanged3903-node collection rather than replaying the suite. Two bounded isolated cases established an immediate missing-library failure in a modeled display-lifetime fixture and a passing first remote-parent transport case without coverage. Their diagnostic exit2 is not a passing full coverage gate.

Read-only `CoverageStall09` inspected the production communication loop, supervisor, external adapter, installed Python3.14 implementation and coverage startup. It launched no experiments. The coordinator independently read the communication loop, installed stdin retry implementation and three small original failure reports. Fresh `V44HostFixtureRepair09` owns the bounded fail-before/pass-after regression and any justified minimal transport correction. It must preserve fail-fast control-channel cleanup reporting and the original deadline.

## Evidence

- Interrupted node mapping: eleven display-lifetime failures, one producer-loss/recreation failure and three remote-parent failures; the fourth transport case was pending at interruption.
- Isolated lifetime failure: the modeled runtime lacks the newly required parent-input compatibility library, before the intended lifetime assertion executes.
- Isolated transport observation: the first transport case passes without coverage in0.79seconds; this does not rule out a timing threshold under coverage.
- Retained timeout projection: all three directly read original reports contain `TimeoutExpired`, failed status and incomplete evidence/cleanup. Their image/build values are modeled fixture identities, not normal-image evidence. The projection preserves exact original paths before temporary-state cleanup.
- [`qualification_checks.py`](../../../../../src/batocera_gow/host/qualification_checks.py), original `_communicate`: polls `Popen.communicate` at intervals of at most100ms, supplies encoded input once, then supplies `None` after a timeout. `SystemProcesses` separately supervises descendants and requires cleanup acknowledgement.
- Installed `/run/current-system/sw/lib/python3.14/subprocess.py`, inspected lines1194,2109 and2178-2188: nonempty input cannot be resubmitted once communication starts; saved input remains internal, but stdin selector registration depends on the current input argument being truthy.
- [`qualification_process.py`](../../../../../src/batocera_gow/host/qualification_process.py): the private subreaper owns target descendants and reports cleanup on its control socket.
- [`test_parent_input_gate.py`](../../../../../tests/integration/local/test_parent_input_gate.py), `ParentProcessTransport`: the outer adapter receives the complete request through `SystemProcesses` stdin with the host environment.
- [`parent_transport.py`](../../../../../tests/integration/local/qualification_executable_fixtures/parent_transport.py): begins with `json.load(sys.stdin)`. Coverage-environment isolation and the inner pytest60-second deadline occur only after that input read.
- Installed coverage startup uses `a1_coverage.pth`, `coverage.process_startup` and `COVERAGE_PROCESS_CONFIG`; supervisor/adapter startup can therefore precede request consumption.
- Real failing-before regression: oversized UTF-8 JSON is independently observed readable, then its reader is held behind a SEQPACKET barrier across the first communication interval. Releasing the reader still produces the actual three-second `TimeoutExpired`.
- Covered repair controls and actual results: seventeen pass, including the new regression, all six remote-parent faults and existing normal/timeout/interruption/ignored-SIGCHLD ownership behavior. All32 coverage fragments combine; this is not the independent full-source line-floor gate.
- Released host repair: finite input uses an anonymous `TemporaryFile` only when input exists, closes through `ExitStack`, and retains the original control polling, deadline and cleanup acknowledgement.
- Interrupted-root classification: only three277-byte read-only report descriptors held by Zed match; no matching worker/writer, mapping, cwd, mount or configured Docker bind is observed. The tree remains; no editor handle is forcibly closed.

## Findings

The retained failures occur at the outer transport boundary, not as returned inner pytest failures. The remote request permits900seconds, explaining why three failed attempts consume most of the overall batch deadline.

The communication algorithm has a concrete progress defect: if its first short call times out before all input and EOF are delivered, a retry with `None` does not register stdin again on the inspected interpreter. An adapter waiting for a complete JSON request can then wait until the outer deadline despite the saved input buffer.

The bounded real-process regression now establishes failure before and success after the correction. Input is supplied through a private anonymous file descriptor, so repeated stdout/stderr communication polls cannot strand a partially written stdin pipe. Commands without input retain `DEVNULL` and gain no temporary-file dependency. Direct review and covered ownership controls preserve the original100ms control checks, deadline and cleanup acknowledgement.

Coverage startup exposing that threshold in the original run remains an inference. The original blocked stack and exact startup timings were not captured; the independent deterministic regression, not a reconstructed original stack, establishes the corrected defect.

### Normal-driver packaging follow-through

The pre-build actual normal bundle smoke separately fails collection: only two host modules are staged, but the real suite now invokes the strict validator and its eager import closure. Hand-maintaining another transitive filename list would leave the same failure mode.

The bounded staging repair copies maintained package Python files into the existing diagnostic-driver source tree, not application containers. Actual575-file staging collects all twelve cases under isolated host3.14.0 and cached stock3.14.5; the cached Wolf compiler also builds both actual receiver fixtures. A separate exact-D consumer observes installed `/opt/gow-full-x86` runtime, no driver source/host support and no new helper. Driver support therefore cannot silently repair historical D. Existing36 gate controls still reject explicit overlays and missing strict proof. No native input, C, builder or consumer-launch change is made.

## Dead Ends / Failures

Do not repeat the full suite to rediscover the900-second failure. Do not raise the timeout, disable inherited coverage to hide it, resend nonempty input after communication starts, edit private `Popen` state or abandon fail-fast cleanup observation. The inner pytest timeout cannot protect a process blocked before inner pytest starts.

This is not the historical4096-byte holder-control packet issue described in [verification simplification](development-verification-simplification.md). Do not enlarge that protocol or restore project-source attestations/hashes.

The interrupted run has no final full-suite resource measurement or independent owned-process absence receipt. Hook-phase peak/zero-OOM measurements are not evidence for the entire timed-out suite. A failed report's incomplete cleanup flag must not be relabeled successful.

## Reusable Artifacts

Reuse the existing `SystemProcesses` real-command IO and descendant-cleanup tests, the actual remote-parent fault cases, existing supervisor/control protocol and private artifact conventions. Retain the failed batch, collection mapping and small timeout projection; do not add another application scaffold or source fingerprint.

## Decision Impact

The coordinator authorized the minimal host transport correction after its bounded real-process failure. The correction and seventeen covered controls now pass; existing production input architecture, library, stock configuration and both release paths remain unchanged. No coverage or cleanup predicate was relaxed.

The normal-driver package boundary is resolved by actual no-fallback host/stock collection, compiler and image-only import smokes. The final complete Python3.14 batch passes3920 tests with one capability-dependent skip, both shared hook batches and the unchanged80% application-line gate at80.02%. Meaningful tests-only proof/retention regressions close the earlier79.86% shortfall without production changes or measurement aggregation. Source gates are complete. The ordinary replacement build/qualification remains required; staging and overlay smokes are not new-image or physical-client qualification.

## Follow-Up Questions

- The stdin-progress question is resolved by actual red/green behavior and covered ownership controls; exact original coverage-trigger timing remains an explicit historical limit.
- The separate normal-driver helper-staging question and complete source gates are resolved. New-image qualification remains an execution gate, not an open research decision.
- The interrupted base now retains only three report subtrees for Zed's read-only handles. A fresh scan finds no other process/mount/socket/container reference;2931 unused sibling fixture children are removed. The retirement receipt records actual holders, footprint and bounded-scan limits. Do not close the editor or remove the retained reports.
