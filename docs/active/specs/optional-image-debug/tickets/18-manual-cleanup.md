# 18: Provide guarded manual cleanup for outputs and images

**Status:** Blocked

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Add thin `scripts/cleanup.sh` forwarding to maintained host cleanup. Default read-only preview covers diagnostics, staging, build-outputs and images; repeated --category selects a subset and --apply requests effects. Preview creates no locks/receipts. Apply rediscovers under appropriate existing ownership/build locks; a saved preview is not authority.

Required inputs are ticket08's exact base/dependency/image/preservation/availability records and ticket17's diagnostic/staging eligibility plus migrated retained consumers. Reuse `OutputRetention` and `ReferenceScanner` for their real build/path responsibilities; exact image retirement belongs to host resource cleanup, not an invented OutputRetention image owner.

Preserve current/last-good, per-selection current images, rollback/recovery copies, required reusable bases, active inputs and necessary release records. Inspect all running/stopped container/config/role/reference identities freshly before ordinary nonforce removal. No age/tag/prefix-only adoption, global prune, force, tag reassignment or stopping containers to manufacture eligibility. Remote effects need explicit target/root authority; caches/Nix/registry/production state/media remain excluded.

Owner: Unclaimed. Current blocker: the linked prerequisite outcomes are not implemented. Resume by inspecting their actual artifacts and evidence after delivery, then reassess eligibility before claiming this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Default and selected-category preview change no files, locks, records, images or remote state; explicit apply targets only selected eligible owned resources.
- [ ] Diagnostic/staging and build-output categories use their established eligibility, marker/allowlist/lock/non-use contracts rather than recursive output deletion.
- [ ] Exact image/config/layer/build-label records plus complete fresh container/config/current/rollback/recovery/base checks establish removal eligibility; unknown/foreign/referenced resources survive.
- [ ] Current archives/images, last required recovery bytes and necessary per-image selection/build/preservation/qualification/publication/recovery records remain usable after publication and canonical rollover.
- [ ] Destructive steps revalidate identities, honor ordinary Docker dependency/reference refusal and durable intent/outcome records; partial/deferred/failed deletion is never complete cleanup.
- [ ] Actual allocated-byte observations are distinguished from logical shared image Size; local defaults cannot silently resolve to remote cleanup and no implicit target authority exists.
- [ ] Tiny owned filesystem/image fixtures and real reference/retained-consumer seams verify safety and usability; script usage documents categories, exclusions and safe interrupted-run reconciliation.

## Blocked by

- [08: Build ordinary images from protected additive layers](08-additive-image-layers.md)
- [17: Retire private integration evidence with bounded expiry](17-diagnostic-retention.md)

## Progress
