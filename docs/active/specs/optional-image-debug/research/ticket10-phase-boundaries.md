# Research: Ticket10 phase boundaries and reusable execution

## Question

Do the newer ticket10 notes expose further ways to reduce repeated test-driver work, diagnostic-only rebuilding and misleading failures beyond the already accepted shared command, development snapshots and layered packaging?

## Context

[Owning exploration](../explore.md). Follow-up to [the earlier ticket review](upgrade-ticket-stalls.md). The requested scope is read-only planning research, not changes to the running upgrade worker, tests, source, images or remote resources.

## Method

Read [ticket10](../../../../completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md) from its03:02 entry through the03:31 resumption entry present in the read snapshot. Read the corresponding [native-cleanup research](../../../../completed/specs/batocera-v44-upgrade/research/native-cleanup.md), sections646–776, and inspect current `legacy_input.py` and the acquisition-contract regression. No tests, builds, scheduling experiments or remote operations ran in this review. Test outcomes below are attributed to saved ticket evidence, not new execution.

## Evidence

### Startup collection ran before its prerequisite existed

Ticket10 lines1092–1120 and native-cleanup lines646–704 describe a real remote failure after a successful18.188GB stream taking434.394 seconds. Frontend passed, but receiver setup failed before seed/lease/input. The host collector requested root transport proof while its initial `transport_binding` was `None`; parsing it raised before filesystem access, then surfaced as a generic proof-unavailable error.

The correction was a narrow host-only condition, with no image/runtime change. Existing real-file lifecycle regressions now exercise startup before seed, a bound run, real init exit before passive collection and malformed-binding refusal. Recorded78 focused controls and twelve retained-request variants pass. This is evidence for phase-aware collection and real producer/consumer tests, not for automatically rebuilding when any repository file changes.

### Readiness deadline survived into intentional terminal shutdown

Ticket10 lines1122–1158 and native-cleanup lines707–750 distinguish a source-reachable interleaving from the earlier actual remote failure. After deliberate required-daemon withdrawal, the final-source ACK can be removed while application and Worker still poll live. The next check can report the old30-second startup deadline instead of preserving the terminal-fault phase. No new native occurrence of this race was claimed.

The current [`Broker.check_deadlines` code](../../../../../src/batocera_gow/runtime/legacy_input.py) at357–373 separates Worker closure from startup readiness and recognizes the existing armed-terminal status. The change admits `terminal-fault` only at that boundary, retaining failed/aborted/nonterminal refusal and the existing Worker closing bound. This is runtime correctness, not merely logging.

[`test_legacy_diagnostic_withdrawal_preserves_lifecycle_deadlines`](../../../../../tests/integration/local/test_input_acquisition_contracts.py), lines501–610, uses the real supervisor loop, real creator kill/pidfd invalidation, actual reader handoff/ACK and revocation, controlled clock/process scheduling and explicit external diagnostic/kernel boundaries. Eight variants distinguish terminal continuation, nonterminal refusal and Worker-closing failure. The ticket records a causal failing-before test and121 focused controls passing in1.51 seconds. They do not establish actual GPU/stock input or installed-image behavior.

### A completed source fix again requires adapting an old private driver

Ticket10 lines1159–1189 require a further ordinary image after the runtime fix. They explicitly say the retained `build-normal43.py` binds old images, proof and output paths and must be adapted before reuse. Lines1194–1234 hand the approved source correction to a fresh owner, which must repeat that preparation under fresh resource/ownership admission.

This is a concrete reusable-tooling gap. Image/build/output bindings should be data supplied to a maintained operation, not constants copied and edited inside another executable driver. A handoff should identify the saved run/selected image and completed phases, not require the next agent to reconstruct executable glue. Fresh authorization/ownership/resource checks remain necessary and cannot be inferred from historical receipts.

## Findings

The newer notes strengthen three recommendations:

1. Use lifecycle-aware observation/collection, not merely uniform log formatting. Collection must know which facts are valid before seeding, during running, during an intentional terminal fault and after exit. Retain missing prerequisites explicitly and keep malformed-present proof fatal. Do not make a missing early binding silently pass a running/final acceptance check.
2. Put focused contract checks at real phase boundaries before expensive remote attempts. Existing tests demonstrate that a deterministic schedule through the actual Broker loop can expose an interleaving without booting Batocera or relying on a long sleep. Extend existing clock/process seams; do not create a general simulator, exhaustive state-model framework or coverage-driven test matrix. These checks complement the focused development run on the real Wolf host and final packaged validation.
3. Make execution and handoff data-driven. One maintained prepare/stage/run/collect/cleanup implementation accepts selected image/profile, staged snapshot, scenario, owned target root, resource envelope and fresh output location. Give recurring operations consistent private-error details and unique run/case/phase artifact names. Supported status/collection/owned-cleanup operations should refer to saved run identity, not copied old-script globals. Exact command names and resumability policy remain proposals.

The shared command alone would not repair either bug. It should provide one place to enforce the phase/result contract and expose original failure facts; project runtime defects still need fixes. Development snapshots and layer reuse reduce the cost of testing those fixes, while final installed-image acceptance remains separate.

## Dead ends / failures

- Do not report the Broker schedule as a reproduced native failure. The actual470 case failed earlier, before diagnostic seeding.
- Do not suppress required-daemon shutdown, restart it, keep the Worker alive or extend startup/exit deadlines to make a destructive scenario pass.
- Do not respond with more giant suites or new test counts. The useful regression catches a specific wrong lifecycle transition through real code.
- Do not reuse stale authorization, ownership baselines, cleanup grants or old executable driver bindings when resuming. Saved data can identify work; actual effects still require current guards.
- No evidence here establishes how much wall-clock time the proposed runner would save, or removes hardware/licensed-content prerequisites.

## Reusable artifacts

Reuse current native session/SSH helper, case ownership, retained image evidence, real-file ResultOperations lifecycle tests, Broker controlled-clock/process fixtures, pre-stop capture, private publication and strict cleanup. Their consolidation is the work; another private runner is not.

## Decision impact

The next consequential design choice is a shared lifecycle/result contract, with a bounded checkpoint history spanning host preparation and guest startup/running/intentional-fault/cleanup. A log bundle alone cannot express whether a fact was unavailable yet, invalid, lost after exit or sufficient for acceptance.

Proposed minimum per-case record: current/last-completed phase, original failed operation and structured cause, observed relevant actor/status/deadline facts, test outcome, diagnostic collection outcome and cleanup outcome. Keep the original failure primary when a later operation fails, and preserve all required failures without treating cleanup success as test success. Explicit supported phase transitions should reuse current owners rather than add a generic workflow engine.

## Follow-up questions

- Accept phase-aware lifecycle/results as part of the shared runner, rather than only common log files and a single exit status?
- Which existing phase states and result fields can be reused, and where do host/container collectors currently disagree?
- What saved run data and supported operations are sufficient for a new agent to inspect/collect/clean up without editing driver code, while preserving fresh effect authorization?
