# 06: Stage coherent local and remote development snapshots

**Status:** Blocked

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Extract one maintained runtime/assets/scenario input manifest from `Build.stage_runtime` for both development staging and packaging. Stage once into a fresh owner-only run directory, freeze it and mount read-only locally or upload through existing structured SSH operations before remote creation.

Required inputs are ticket05's manifest, owned run context, dispatcher, case adapters and failure/cleanup contract, plus an exact compatible ordinary image. Preserve stock-share.tar, image-selection.json, bridge.env, compiled native-parent/support artifacts and dependency closure; never cover the complete mixed installation root with today's incomplete source stage.

Validate explicit selection/interpreter/layout/dependency interfaces and directly compare the bounded compiled source/header/build inputs before reusing image binaries. Describe source/build/revision without project hashes. Changed/unknown compiled inputs require an explicitly built compatible artifact; no implicit build. Exclude private settings, Git, venvs/caches, archives, unrelated diagnostics and media. See [staging constraints](../research/implementation-boundaries.md#coherent-staging-must-not-hide-image-provided-runtime-data).

Owner: Unclaimed. Current blocker: the linked prerequisite outcomes are not implemented. Resume by inspecting their actual artifacts and evidence after delivery, then reassess eligibility before claiming this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] One selected invocation stages/uploads/runs/collects/settles a coherent immutable source set through maintained code, not individual overrides or continuous repository sync.
- [ ] An actual changed wrapper/scenario runs on a compatible unchanged image locally and on an authorized remote target without image build, full-image delivery or registry effects.
- [ ] Seed/generated/compiled dependencies remain visible and compatible; changed/unavailable compiled inputs, wrong selection/interpreter/layout and mixed snapshot mounts refuse before launch.
- [ ] Packaged mode rejects actual development-code mounts; development attribution cannot be used as final image acceptance.
- [ ] Stage paths and upload use safe ownership/containment; active/stopped bind consumers protect snapshots until settled non-use is verified.
- [ ] Focused staging/compatibility/process fixtures and local/remote mechanics prove the workflow; input-manifest and operator documentation identify preserved assets and limitations.

## Blocked by

- [05: Cut over to the shared foreground integration command](05-shared-integration-runner.md)

## Progress
