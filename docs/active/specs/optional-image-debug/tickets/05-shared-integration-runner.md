# 05: Cut over to the shared foreground integration command

**Status:** Blocked

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Own the coordinated host/runtime/caller cutover to `batocera-gow-native run SELECTOR...`, read-only `list`/basic `report`, one authoritative case manifest and installed `/opt/gow-full-x86/integration.py`. Reuse `Coordinator`, `NativeSession`, native probes and `native_matrix.py`. Migrate old --tier launch callers, pytest/qualification adapters and validators together; remove obsolete launch forms.

Deliver existing frontend, receiver, transport, parent-input and emulator/refusal/mode routes through their real bodies. Later system/provider tickets register actual implementations and requirements in this same inventory; never add placeholder passing cases or claim final all coverage before the whole specified inventory exists. Normal session ENTRYPOINT remains unchanged; explicit lower-level system adapters are distinct, with capability-specific admission.

Implement common phase/nested-operation outcomes, bounded original error/stdout/stderr preservation, required reached-stage evidence admission, source-log containment and per-artifact/case/run/history bounds from the parent. Start owned early observation before creation where needed. Qualify host interpreter/import/cwd, short paths, child umask, identity and actual fixture lifecycle. Preserve owned role/pidfd/reaping guarantees, exact legacy terminal semantics and selected-Xenia clocks.

Required inputs are ticket03's real debug policy and ticket04's admitted preparation/delivery/storage operations. Persist bounded foreground progress/context before effects; explicit collect/cleanup reconcile saved owned state with fresh authority, never resume/retry. See [failure evidence](../research/ticket10-missing-failure-evidence.md), [runtime inventory](../research/runtime-scenario-inventory.md) and [implementation boundaries](../research/implementation-boundaries.md). This ticket is integration owner for shared command/report callers; serialize overlapping edits.

Owner: Unclaimed. Current blocker: the linked prerequisite outcomes are not implemented. Resume by inspecting their actual artifacts and evidence after delivery, then reassess eligibility before claiming this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Individual/group/multiple/all selectors resolve a stable deduplicated applicable inventory; unknown/unsupported selections refuse before effects, and host/image manifests must agree.
- [ ] Actual session routes retain normal ENTRYPOINT, stock launch/input/exit behavior and installed scenario code; native parent-input uses its maintained host adapter without shipping pytest/compiler.
- [ ] Case-local failures or absent media continue only after safe cleanup/health; missing required prerequisites are blocked, inapplicable differs from pass, and unsafe infrastructure/ownership/cleanup stops with not-run rows.
- [ ] Original operation/error/errno/operands, acquired role pins, deadline facts and unmatched child bytes survive actual producer/remote/publication/reducer boundaries, including early failed reports with absent later arrays.
- [ ] Payload, child exit, pipe EOF and observation coverage are distinct; lost required artifacts fail diagnostics/acceptance even when behavior passed, including with verbose debug off.
- [ ] Private0700/0600 evidence, declared source-log containment and configured quotas are enforced during generation/transfer; unbounded writers, escaping paths, full disk and publication collisions cannot yield success or prevent cleanup dispatch.
- [ ] Foreground progress is atomically readable and nonterminal; unexpected crashes fail and control loss remains interrupted/unknown. Cancellation attempts bounded owned cleanup; no detached worker, reconnection, resume or deadline extension exists.
- [ ] Actual process/filesystem/protocol fixtures exercise same-name/replaced roles, adopted-child reaping, fixture parity and failed reduction; focused installed-session proof and current command/standards documentation cover the cutover.

## Blocked by

- [03: Add startup-selected bounded project diagnostics](03-project-debug.md)
- [04: Maintain direct image delivery and consuming-storage admission](04-image-preparation.md)

## Progress
