# Research: Ticket10 discarded kernel errors and unmatched child stderr

## Question

Would the planned shared integration/debug workflow have prevented the newly reported loss of the exact kernel-inspection exception and the SDL child's unmatched stderr? What additional requirements distinguish detecting a failure from retaining enough evidence to diagnose it?

## Context

[Exploration](../explore.md). The user rejects treating lost required screenshots/evidence as merely incomplete validation: it must fail. The previous ticket review ended at the03:31 entry. This review reads only subsequent ticket progress and its relevant causal/source records, not the historical ticket again. No code changes or current upgrade execution are authorized here.

## Method

Read ticket10 entries03:57–05:47, the05:36 causal review, the05:47 observability handoff, matching new cleanup research and selected changed source. No tests/checks/builds, fault reproduction, runtime/remote effects or Git actions ran. Reported timings/results are attributed ticket evidence, not measurements made here.

## Evidence

The cited line ranges identify earlier ticket and research snapshots. Those files now retain shorter delivery and research summaries.

- [Ticket10:1236–1547](../../batocera-v44-upgrade/tickets/10-v43-regression.md) records two normal builds and direct streams, then failed receiver checkpoints. At04:15 the main five-case report was absent and child stderr had been discarded; a later generic collection deadline could not establish the original cause. At05:36 all five ordinary assertions and main report cleanup passed, but combined receiver/host acceptance still failed. There was no mistaken whole-case pass.
- [Actual05:36 causal review](../../../../../output/diagnostics/legacy-terminal-core10-20261130/normal43/native-causal-review.json), root_collection and consumer, identifies the lost facts. Root collection read the bound terminal receipt and observed container absence, then failed in the kernel join. Its catch reduced that error to `transport_inspection_failure`, discarding exact class/errno/operation. The foreground child exited1 with complete attributed124-byte stderr; classification was unrecognized and raw bytes were cleared. Shared-console XIO was not evidence of those exact child bytes.
- [New cleanup research:1079–1181](../../batocera-v44-upgrade/research/native-cleanup.md#L1079) distinguishes failed kernel observation from later cleaned path absence. Captured operand validation did not reconstruct the historical syscall/identity failure. Unclassified stderr did not authorize widening the positive XIO acceptance rule.
- [Source-observability handoff05:47](../../../../../output/diagnostics/legacy-terminal-core10-20261130/source-observability/handoff.json) records a narrow source-only correction in `host/native_remote.py`, `host/native_integration.py` and `runtime/diagnostics/native_transport_probe.py`. It attributes47 focused behavior checks plus one fstat-failure check and stockPython3.12 source smoke, explicitly not installed/native success. The historical missing bytes/exception remain unknown.
- Current [`_legacy_terminal_kernel`](../../../../../src/batocera_gow/host/native_remote.py), lines2061–2112 at inspection, puts the reached operation into `terminal_kernel_inspection`, adds actual expected/observed directory identity when obtained, records exception class/OS errno and rethrows. The outer refusal and independent kernel join remain strict.
- Current [`ConsumerProcess.close`](../../../../../src/batocera_gow/runtime/diagnostics/native_transport_probe.py), lines336–410, uses the existing child stderr drain. Before clearing, unmatched nonempty raw output is privately published under a fixed role-specific filename, clipped at64KiB with explicit truncation and original PID/start/display/completeness facts. Positive XIO classification is not broadened.

## Findings

The earlier plan would have made the missing evidence easier to classify, but shared command naming, uniform report fields and a debug flag alone would not prevent these two losses. The error occurred partly in the host helper outside the integration CMD, and partly inside an existing child-output classifier. A collector cannot recover an exception/output discarded before publication.

| Planned mechanism                                | Effect on this failure                                                                                            | Required strengthening                                                                                                    |
| ------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| Shared integration CMD                           | Consistent in-container dispatch; cannot repair host kernel inspection                                            | Apply evidence rules across host runner, server helper and runtime collectors                                             |
| Common phase/test/diagnostic/cleanup report      | Keeps the receiver failure distinct from cleanup and identifies where evidence is missing                         | Validate required evidence for the actually reached phase, including failure paths, not only a successful final report    |
| Automatic project debug logging                  | Can explain wrapper decisions, but does not automatically preserve caught exceptions or unrecognized child output | Retain mandatory failure facts regardless of optional verbose logging; do not hide these behind debug-off                 |
| Durable bounded artifacts                        | Can preserve bytes after container exit only if written before discard/cleanup                                    | Preserve typed operation/error facts and existing bounded process-attributed raw output before classifying or clearing it |
| Coherent development staging/layered final image | Reduces repeated diagnostic-edit build cost                                                                       | Does not solve missing observations by itself; runtime changes still require final installed-image validation             |

Accepted aggregate policy: failure to capture, retain, transfer or read back explicitly required evidence is an integration failure, not merely an incomplete result or warning. Preserve separate observed behavioral and diagnostic outcomes so an evidence failure is not falsely described as an emulator failure. Missing ROM/BIOS remains blocked/incomplete; visual evidence awaiting review remains pending. These are different outcomes.

Accepted operational requirements for the future specification:

1. Each case declares required evidence for success, failure and actually reached lifecycle stages. No screenshot requirement for an action never started; no invented later-stage facts.
2. At existing exception boundaries retain reached operation, typed error/errno and bounded relevant operands actually observed. Preserve the original failure when observation or cleanup also fails; do not substitute a generic boolean or later timeout.
3. Retain bounded private original child stdout/stderr used to diagnose a failure or classification refusal, especially unrecognized output, with process/run/case attribution and completeness/truncation facts. Reuse existing drains rather than introducing competing readers or unbounded dumps.
4. Validate required evidence end to end through publication, remote collection, local admission and final result reduction. A reference to an unavailable file does not satisfy retention. Report missing evidence itself as failed diagnostics and failed integration acceptance.
5. Add focused real-boundary regressions for each observed evidence-loss bug: caught error facts survive public reduction; unmatched child bytes survive exact private publication/collection; unavailable required screenshots/logs cannot yield successful acceptance. These test consumer-visible failure behavior, not source strings, coverage percentages or every imaginable error combination.

## Dead ends / failures

Do not infer a fix to the original kernel/SDL cause from observability-only source changes. Do not use later filesystem absence or unrelated shared console output to fill historical gaps. Do not loosen process identity, strict classification, deadlines or kernel joins to make a failed report pass. Do not repeat the expensive native run merely to confirm the user-reported loss. No design can guarantee that every unforeseen future failure will already have a discriminating observation; bounded capture can also fail under hard process/host termination or disk/permission refusal. The enforceable promise is explicit failure when required evidence is missing, plus maintained failure-path capture/regressions rather than silent loss.

## Reusable artifacts

Existing typed kernel inspection, process-attributed stderr drain and role-specific private log publication, `Artifacts`, maintained remote collection/local reduction and focused filesystem/child-process tests from the source tranche. Reuse their contracts across scenarios; no new privileged observer/service or application Docker socket.

## Decision impact

Missing required evidence must fail integration acceptance. The user accepts cross-boundary evidence preservation, authoritative standards/documentation updates, inherited shared-runner enforcement for existing/new cases and focused behavior-based regressions. The recent ticket supplies concrete implementation patterns for typed exception preservation and unmatched-output retention. Source-only focused checks are evidence for those code paths, not proof that a new final image captures this failure on Wolf.

## Follow-up questions

- Resolved: require cross-boundary failure-evidence preservation, authoritative standards/documentation, shared-runner enforcement and focused behavioral regressions. Review still assesses whether each case declares adequate evidence.
- Resolved retention direction: automatic lifecycle-based cleanup, default three-day expiry for failed/unreviewed runs, early retirement of successful reviewed bulky artifacts when no active qualification/publication needs them, and protected active evidence. Full-disk failure behavior and byte budgets remain technical design; evidence loss must never silently pass.
