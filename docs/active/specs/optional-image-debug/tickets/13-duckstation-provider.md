# 13: Require DuckStation actor, driver-source and GPU evidence

**Status:** Blocked

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Add a maintained read-only provider collector/consumer to both actual DuckStation GL/Vulkan cases on43.1 and44. Capture from the same game actors and preserve existing active-renderer/platform/window/backend-log proof; do not create provider-only launches.

Required inputs are ticket05's owned lifecycle/phase/evidence adapters, authorized target GPU/source views and selected private disc. Preserve paired selection and original actor identity. Pin actual gameStart/media/executable ancestry and kernel lifetime, join maps/map_files/actor-root backing identities to image/injected sources, and correlate actor render FDs with host sysfs/kernel-device facts.

Retain complete passive samples before/after normal before-chord publication using valid clock domains. No actor hold, observer-ACK delay, extra privilege, hash, filename/version/count gate or deadline extension. [Provider method and limits](../research/runtime-proof-contracts.md#renderer-provider-and-device-evidence) distinguish loaded-object provenance from exclusive execution;43 acquisition is proof owed, not historical success.

Owner: Unclaimed. Current blocker: the linked prerequisite outcomes are not implemented. Resume by inspecting their actual artifacts and evidence after delivery, then reassess eligibility before claiming this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Both renderer cases on both releases require actual active renderer/platform/window plus mapped-source/render-device correlation in development and packaged modes, including verbose debug off.
- [ ] Wrong-name/version helpers, replaced actors, misleading library filenames and wrong backing/source/device identities cannot satisfy the required game observations.
- [ ] Complete same-actor passive before/after samples and final renderer/input/exit report are admitted through actual private producer/transfer/retained consumers.
- [ ] Known unavailable prerequisites block before actions; missing/failed required acquisition after the relevant stage fails diagnostics even if rendering passed.
- [ ] Stock and injected objects remain distinct; no atomic snapshot, transient-exclusion or exclusive-driver-use guarantee is claimed.
- [ ] Focused real process/object/protocol regressions and installed GL/Vulkan evidence on both releases prove acquisition within unchanged lifecycle deadlines; documentation explains failures and limits.

## Blocked by

- [05: Cut over to the shared foreground integration command](05-shared-integration-runner.md)

## Progress
