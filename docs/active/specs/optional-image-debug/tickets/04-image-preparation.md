# 04: Maintain direct image delivery and consuming-storage admission

**Status:** Pending

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Extend `NativeSession.prepare`, existing SSH transport and `native_remote.py` with resident exact-image reuse or one maintained Docker-save/compress/SSH-load path. Preserve complete config/ordered-layer verification, every pipeline exit, original errors and owned transfer cleanup. Replace private transfer drivers, not the orchestration framework.

Resolve actual local export/evidence/staging and remote image-store/backend/daemon temporary filesystems. Admit available effective-writer bytes/inodes, quota, applicable reserve and phase coexistence; group allocations sharing storage. Include source-log/tmpfs/collection allocations when requested by consuming callers. Preserve900-second/32GiB stream ceilings and stricter effective bounds. Wire size or Wolf-root free space is not capacity proof.

Required inputs are an exact selected image/build record, configured Docker/SSH settings and fresh scoped authority for live delivery. Separate session-specific preparation from device-free image preparation, including allocation/discovery currently derived from frontend cases. [Implementation boundaries](../research/implementation-boundaries.md#direct-final-image-delivery-is-a-maintained-operation) describe the existing owners. Recheck actual input availability before execution.

Owner: Unclaimed. No prerequisite ticket blocks this slice. Before claiming it, verify the required inputs and applicable resource authority; missing inputs block the affected work rather than becoming a passing skip.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] An exact resident image is reused without save/transfer; an absent image uses the maintained bounded pipeline and validates loaded config and ordered layers.
- [ ] Pipeline failure, timeout, identity mismatch and partial cleanup retain their distinct original/secondary facts without retry or candidate GHCR publication.
- [ ] Device-free preparation requires Docker/image/owned state, not Wolf/render/audio/uinput/media; session preparation retains its real requirements.
- [ ] Sufficient wire allowance with insufficient actual Docker/tmp bytes or inodes refuses before streaming; inaccessible observations never mean available capacity.
- [ ] Resident reuse, shared/distinct filesystems, load/archive coexistence and collection/tmpfs allocation use conservative existing floors; capacity failure grants no eviction authority.
- [ ] Focused process/remote fixtures and one authorized absent-image delivery establish the behavior without repeated full transfers for tuning; operations documentation records limits.

## Blocked by

None.

## Progress
