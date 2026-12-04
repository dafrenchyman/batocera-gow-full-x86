# 17: Retire private integration evidence with bounded expiry

**Status:** Blocked

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Implement automatic owned retention at authorized workflow start/finalization, between cases and review/cleanup operations. Retire successful reviewed bulky bytes when no active qualification/publication needs them; failed/unreviewed eligibility defaults to three days regardless of free space. No scheduled service.

Required inputs are ticket06's owned snapshot/non-use context and ticket16's strict retained-review/qualification/publication consumers. Migrate all affected consumers to supported durable completion/review/retirement records before enabling destructive retirement. Reuse the private artifact owner and applicable reference/resource checks, not build-output retention as a diagnostic policy.

Protect actual active operations, reconcile stale ownership, and keep only compact records required by retained consumers. Unclosed crashes use last durable activity only after safe actual reconciliation and keep unknown end time explicit. Commit required intent/completion records before deletion and observed outcome afterward. [Artifact lifetime research](../research/artifact-lifetime-and-limits.md) supplies existing seams.

Owner: Unclaimed. Current blocker: the linked prerequisite outcomes are not implemented. Resume by inspecting their actual artifacts and evidence after delivery, then reassess eligibility before claiming this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Reviewed successful bulky artifacts retire once safe; failed/unreviewed records become eligible after the configured positive finite default three-day interval even with abundant free space.
- [ ] Active evidence/snapshots/consumers remain protected; stale ownership, unknown timing/use, symlinks, foreign data and failed deletion yield truthful deferral rather than unsafe cleanup.
- [ ] Consumers distinguish valid already-completed exact-image retirement from unexpected loss; retired captures cannot support new review or changed-image acceptance.
- [ ] Interrupted deletion intent is not completed cleanup, and failed required record publication blocks associated deletion. Necessary compact records remain usable after canonical rollover without unlimited histories.
- [ ] Configured quotas remain enforced; protected leftovers that prevent capacity refuse new work rather than claim cleanup success. Report/list remain read-only even when expiry is due.
- [ ] Fake-clock rules plus tiny real owned-directory/process/consumer tests demonstrate expiry, crash recovery and privacy; lifecycle/test operations document triggers, limits and no idle-time deletion promise.

## Blocked by

- [06: Stage coherent local and remote development snapshots](06-development-snapshots.md)
- [16: Review and compose saved packaged integration results](16-saved-case-review.md)

## Progress
