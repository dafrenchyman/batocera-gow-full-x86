# 15: Discover logical audio endpoints and compare resource semantics

**Status:** Blocked

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Extend existing selected-Wolf `native_remote.Operations.service_health` and preservation consumers beyond endpoint counts. Discover expected sink/source by configured logical name/role/properties on the correct audio server; use current IDs only when an operation needs them.

Required inputs are ticket05's shared health/result contract and configured selected Wolf audio server with authorized observation. Compare explicitly unordered structured fields by complete content/multiplicity while preserving order for argv, chords and layers. Preserve raw observations and derived semantic assessments separately.

A numeric Pulse ID change alone is not failure; missing/ambiguous endpoints, failed queries and wrong required routing/properties still fail. Saved results need sufficient original proof and cannot infer missing facts. Unknown meaningful differences remain ineligible; no general waiver/reviewed-pass mechanism. See [completed review](../research/completed-upgrade-review.md#4-semantic-protection-checks-and-reviewed-exceptions-need-separate-contracts) and the parent's final specific Pulse policy.

Owner: Unclaimed. Current blocker: the linked prerequisite outcomes are not implemented. Resume by inspecting their actual artifacts and evidence after delivery, then reassess eligibility before claiming this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Correct logical endpoints are discovered on the selected server without fixed IDs or first-available selection; positive endpoint counts alone cannot pass health.
- [ ] Renumbering with unchanged required endpoint/routing/property/health facts is non-failure; missing/ambiguous/wrong/unhealthy observations refuse.
- [ ] Unordered comparisons preserve duplicate multiplicity and all meaningful fields; ordered process/input/layer contracts do not get normalized away.
- [ ] Original failed comparisons remain unchanged when a supported derived assessment is possible; absent original proof and unrelated preservation changes remain failed/ineligible.
- [ ] Focused real response/retained-consumer fixtures and authorized selected-server observations verify discovery/semantics; health and report documentation explains the limited exception.

## Blocked by

- [05: Cut over to the shared foreground integration command](05-shared-integration-runner.md)

## Progress
