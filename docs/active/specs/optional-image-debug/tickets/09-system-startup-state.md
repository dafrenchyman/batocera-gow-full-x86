# 09: Expose system startup, userdata and configuration checks

**Status:** Blocked

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Install reusable owned system probes instead of injecting host checker source. Migrate the four leaves `system/packaged-runtime`, `system/userdata-lifecycle`, `system/userdata-refusals` and `system/configuration-refusals` into the shared dispatcher/system/all inventory, reusing `host/packaged_check.py`, `runtime.py::StateInitializer` and selected stock contracts.

Required inputs are ticket05's manifest, lower-level adapter, common evidence/ownership/cleanup and actual selected stock image/interpreter. This ticket supplies reusable real loader/home/identity/mount/adoption setup for following system checks. Deliberate faults affect only private disposable container layers/homes. Do not require Wolf/GPU/audio/uinput/media or claim normal game acceptance.

Preserve rich selected userdata comparisons beyond the old marker-only check, including user configs/saves/controller/catalog content, machine identity, preexisting libraries and exact links. Distinguish legitimately maintained generated files from protected user state. [System contracts](../research/system-check-contracts.md) define concrete controls and narrower proof boundaries.

Owner: Unclaimed. Current blocker: the linked prerequisite outcomes are not implemented. Resume by inspecting their actual artifacts and evidence after delivery, then reassess eligibility before claiming this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] All four actual installed leaves are individually selectable, belong to system/all and run on both selections; only the specified legacy-session mismatch substep is44-only.
- [ ] Real stock interpreter/import/loader/ABI/asset/catalog/shortcut and help/check/launcher outcomes are validated without host implementation injection or duplicate catalog-count gates.
- [ ] Fresh SHARE initialization and repeated entry preserve declared user bytes/metadata/identities/links and final-only success marker publication; marker equality alone cannot pass preservation.
- [ ] Release/account/owner/symlink/partial-state/identity/config faults reach their named production refusals before relabel/population/repair and leave protected/outside state unchanged.
- [ ] Actual fixture privilege drop, mount execution policy and child adoption/reaping match their declared narrower boundary; arbitrary nonzero/timeout is not a successful refusal.
- [ ] Installed-image checks and focused real state/protocol fixtures on both releases establish behavior; system operations document setup, comparisons and non-recursive integrity limits.

## Blocked by

- [05: Cut over to the shared foreground integration command](05-shared-integration-runner.md)

## Progress
