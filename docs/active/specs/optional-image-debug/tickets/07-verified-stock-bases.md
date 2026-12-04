# 07: Produce reusable verified stock bases for both selections

**Status:** Pending

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Produce usable local immutable OCI stock bases for43.1 generic and44 x86-64-v3 through existing build/assembly/inventory owners. Include complete stock userspace/boot/SHARE seed and metadata, not a reduced emulator image. Bind base verification to official input identity, assembly format/version and intrinsic config/ordered layers.

Required inputs are the supported official selection metadata/checksums, actual official inputs and existing builder/inventory tooling. Recheck their availability and build authority before execution. Local build/verification does not require registry publication. Ticket08 consumes the actual base image plus its verification/selection records, not a terminal status alone.

Reuse stock extraction and metadata-rich archive handling. Preserve ownership, modes, links, ACL/xattrs and parent entries. Respect actual physical layer-size constraints without discarding stock. No custom source/report/archive hashes. [Layering research](../research/development-mounts-and-image-layers.md) and [implementation boundaries](../research/implementation-boundaries.md#metadata-preserving-layers-not-a-cosmetic-dockerfile-rewrite) explain why ordinary COPY ordering is insufficient.

Owner: Unclaimed. No prerequisite ticket blocks this slice. Before claiming it, verify the required inputs and applicable resource authority; missing inputs block the affected work rather than becoming a passing skip.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Both official selections yield usable local base images and exact base verification/selection/assembly records without a registry push.
- [ ] Official input checksum, extraction, complete stock bytes/metadata and SHARE are verified for base creation.
- [ ] Unchanged exact verified bases reuse that proof; changed official input or base assembly invalidates it rather than inheriting success.
- [ ] Actual base layout preserves metadata and respects applicable physical-layer publication constraints; mutable tags do not identify reproducibility.
- [ ] Metadata-rich small archive/image fixtures and actual selected-base evidence exercise preservation and invalidation; build/base documentation identifies artifact recovery and verification limits.

## Blocked by

None.

## Progress
