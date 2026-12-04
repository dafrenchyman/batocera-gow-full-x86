# 14: Enforce causal media replay in the consuming context

**Status:** Blocked

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Implement maintained `--replay-from CASE_OR_RUN_PATH` and existing explicit per-case selection inputs through current private selection readers/preparation. Bind requested selection before guest launch/input and record it separately from what the app actually consumed.

Required inputs are ticket05's manifest/run context/adapters and explicit private saved selections or a clearly fresh request. Actual native proof needs authorized read-only media/BIOS roots; no download, stub or metadata rebind is added. Preserve exact changed-device/inode, companion/path, owner/mode and no-reroll behavior.

Paired DuckStation renderers retain the intended same-disc relationship. An early failed run with no published consumed selection must stay unobserved, not manufacture reproduction evidence. [Replay follow-up](../research/ticket10-followup-late.md) and the parent distinguish fresh additional content from matched causal comparison.

Owner: Unclaimed. Current blocker: the linked prerequisite outcomes are not implemented. Resume by inspecting their actual artifacts and evidence after delivery, then reassess eligibility before claiming this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Saved selection is validated in the actual consuming image/mount context before guest/test-input effects; requested and observed records remain distinct.
- [ ] Missing/ambiguous/unsafe/stale/changed replay records refuse with private-safe codes and specific private mismatch fields, never random eligible replacement.
- [ ] Paired DuckStation cases cannot silently consume different intended discs; a deliberately fresh selection is labeled additional-content evidence.
- [ ] An absent original consumed-selection report cannot become proof of past consumption; no automatic refresh/rebind or content-hash continuity claim is introduced.
- [ ] Actual reader/preparation/child and retained-report tests cover refusal and early failure through callers; authorized native replay verifies private selection without public media disclosure and operations document the interface.

## Blocked by

- [05: Cut over to the shared foreground integration command](05-shared-integration-runner.md)

## Progress
