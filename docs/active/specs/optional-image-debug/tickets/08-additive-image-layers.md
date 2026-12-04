# 08: Build ordinary images from protected additive layers

**Status:** Blocked

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Replace repeated whole-root packaging in `host/build.py`, `builder/assemble.py`, inventory and `host/image.py` with actual ordered stock/dependency/compiled/project composition. Consume ticket07's retained exact verified bases and ticket06's authoritative staging/compatibility manifest.

Separate selected stable dependencies/compiled support from changing runtime/assets/integration code. Preserve explicit seed/generated/compiled placement even under mixed /opt paths. Validate actual loaded/saved composition and every added layer, allowing only declared additions and unchanged necessary stock-parent metadata. Preserve normal startup and application identities.

Retain durable per-image selection/provenance/preservation/base/dependency records, truthful artifact availability and one-current-final/last-good promotion. Bases are reusable build inputs, not permission for unlimited archives or image pruning. Reuse actual dependency inputs, not a project fingerprint/cache service. See [assembly constraints](../research/implementation-boundaries.md#metadata-preserving-layers-not-a-cosmetic-dockerfile-rewrite).

Owner: Unclaimed. Current blocker: the linked prerequisite outcomes are not implemented. Resume by inspecting their actual artifacts and evidence after delivery, then reassess eligibility before claiming this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Both selections produce ordinary self-contained application images with intended runtime/dispatcher and correct normal ENTRYPOINT from exact verified bases.
- [ ] A changed project-only build reuses unchanged base/dependencies without stock re-extraction, full stock comparison or stock re-export; dependency changes rebuild affected outputs.
- [ ] Actual composition rejects protected overwrite/delete/masking, whiteouts, unsafe paths/symlink/hardlink traversal and metadata drift; unchanged stock-parent metadata is preserved.
- [ ] Local unpushed bases remain usable; actual config/ordered-layer identity and physical layer bounds are verified, not inferred from intended source trees.
- [ ] Failed replacement/reporting cannot destroy the durably promoted last-good image/evidence; current availability and required per-image records remain truthful.
- [ ] Small real layer/archive fixtures and actual derived-image smoke on both selections prove composition/reuse; build/staging documentation describes the cutover without an unmeasured speedup claim.

## Blocked by

- [06: Stage coherent local and remote development snapshots](06-development-snapshots.md)
- [07: Produce reusable verified stock bases for both selections](07-verified-stock-bases.md)

## Progress
