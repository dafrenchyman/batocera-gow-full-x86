# 12: Maintain timing policy and actual resolution checks

**Status:** Blocked

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Register `system/timing/{ownership,precedence,refusals}` and attach maintained actual resolution-contract observations to the existing frontend/MrBoom mode recipes. Reuse `timing_default.py`, `session_timing.py`, `resolution_adapter.py`, stock configure-only generation and real launcher preparation.

Required inputs are ticket09's system adapter/state setup and the shared runner it consumes. Policy checks use both selected stock interpreters/APIs; runtime mode proof needs the configured authorized display/input target, not operator ROMs for shipped MrBoom. Keep system policy controls separate from actual producer/game evidence and do not repeat the full ownership matrix in every game.

Preserve fixed default720p60 and accepted1080p60/720p120 applicability,44-only Wayland, early startup synchronization, raw0/nominal translation, AUTO masking, no-mutation refusal and1920x1080 pixel-area cap. Assert actually reached no-op/set/restore branches. See [runtime proof contracts](../research/runtime-proof-contracts.md) and [system mapping](../research/system-check-contracts.md).

Owner: Unclaimed. Current blocker: the linked prerequisite outcomes are not implemented. Resume by inspecting their actual artifacts and evidence after delivery, then reassess eligibility before claiming this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Three actual system timing leaves are selectable in system/timing/all on both releases; absent/owned/equal-user/edited/deleted/CRLF policy transitions preserve protected data.
- [ ] Actual stock generation establishes global/system/folder/game, explicit-main and ordered-append precedence, supported scoped reuse and reader refusals; stock43 proof is observed, not inferred from44.
- [ ] Each declared frontend/MrBoom recipe retains actual producer/output agreement and applicable effective generated RetroArch timing, with no added mode Cartesian product.
- [ ] 44 query/current/AUTO preserve raw0 semantics and independent actual readback; unsupported modes refuse without mutation and AUTO exit0 cannot mask backend failure.
- [ ] Actual cap/set/yielded readback/restore branches retain receipts and final state; legitimate no-op branches are not forced to resize, and an unfittable cap fails honestly.
- [ ] 43 retains real authenticated X11 checks rather than wlr-randr; no cadence/FPS or client-delivery claim follows from nominal rates.
- [ ] Focused real adapter/timing fixtures and affected installed mode/system cases cover both releases within unchanged stage bounds; documentation records precedence, mode recipes and proof limits.

## Blocked by

- [09: Expose system startup, userdata and configuration checks](09-system-startup-state.md)

## Progress
