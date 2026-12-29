# Research: Execution boundaries in the Python refactor

Which consumers depend on module names and paths, and what proves they still work after a move? Static tracing covered imports, string-based commands, resource readers and subprocess fixtures. Later experiments exercised boundaries that local tests could not.

This is a findings summary, not a runbook. Old ticket links land on the relevant finding, not a replayable copy of the temporary command or its approval. [Ticket 26](../tickets/26-integrated-preservation.md) owns current acceptance and next actions.

## Boundaries to preserve

- **Host commands.** The six entry points in [`pyproject.toml`](../../../../../pyproject.toml) and the module invocation in [`scripts/cleanup.sh`](../../../../../scripts/cleanup.sh) are public. A noneditable wheel exercised outside the checkout detects omitted resources and stale entry points. Native read-only selection and the cleanup no-write preview cover different paths than help.
- **Checked source.** [Native transport](../../../../../src/batocera_gow/host/native/transport/) sends a bounded `GOWSRC1` frame and has separate isolated local modes. The [ordinary deployment ZIP](../../../../../src/batocera_gow/host/deployment/transport.py) is a different consumer. Trace resource membership, import order, fixed launcher arguments and the stream handoff as well as symbol references.
- **Builder and runtime.** The [builder image](../../../../../build-assets/builder.Dockerfile) installs its own package. [Runtime staging](../../../../../src/batocera_gow/host/build/inputs.py) serves normal and development paths. Staged paths, [fixed launcher](../../../../../build-assets/runtime/runtime.py) targets and subprocess module strings must agree. Verify the networkless builder separately from installed behavior on both normal stock interpreters. A development overlay does not qualify the packaged runtime.
- **Tests and saved evidence.** Compare cases and parameter IDs across moves, exercise subprocess consumers of moved fixtures, and include added paths in the [configured gate](../../../../current/tooling.md#local-hook-setup-and-executable-supply). The [saved reader](../../../../../src/batocera_gow/host/native/reports/saved.py) requires original error, ownership, cleanup and evidence records. A source line can move; a current pass cannot replace a historical failure.

## Ticket 14 Coordinator publication diagnosis

[Context commits](../../../../../src/batocera_gow/host/native/context.py) and [publication](../../../../../src/batocera_gow/host/native/artifacts/publication.py) retained the same fsync and inventory operations. A small real-publication experiment was faster on tmpfs, showing storage sensitivity but not explaining the interruption. Moving only pytest's private temporary directory to tmpfs let all ten interrupted cases pass without changing tests or quota/ownership checks. See [ticket 14](../tickets/14-frontend-receiver-parent-diagnostics.md#progress).

## Ticket 23 original qualification fixture conflicts

Historical review found four mismatches. The transfer collision raised `FileExistsError` where the fixture expected `NativeError`; the phase barrier observed eight allocations instead of ten; parent failure/skip fixtures lacked the original root pin needed to settle cleanup; and the unrun partial-native CLI test indexed `backend_counts` outside the [published schema](../../../../../src/batocera_gow/host/qualification/workflow.py). The first three were observed on then-current runs; the fourth was static. No old producer was reconstructed or rerun. See [ticket 23](../tickets/23-qualification-workflow.md#progress).

## Ticket26 substitute-only acquisition bounds

The [Nix 2.28 settings](https://nix.dev/manual/nix/2.28/command-ref/conf-file.html) allow `preferLocalBuild` despite `max-jobs = 0`. A client timeout does not prove daemon settlement, and an origin URL does not constrain redirects. The later authorized [explicit cache copy](../tickets/26-integrated-preservation.md#2026-12-24-0124-utc) imported 183 paths and made four known outputs available. It did not verify current producer equality or image behavior.

<a name="settled-source-and-conditional-resource-request"></a>

The normal-build proposal followed [actual selected-output behavior](https://github.com/NixOS/nix/blob/2.28.5/src/nix-build/nix-build.cc#L685-L710) and retained real evaluation, inventory, packaging, load and startup checks. Ordinary helper tests did not establish those effects.

## Normal-image verification

<a name="canary-failure-and-read-only-evidence-request"></a>
<a name="observed-proc-fd-mount-failure"></a>
<a name="matching-installed-runtime-and-kernel-source-diagnosis"></a>

The first Docker canary stopped before copies or builds. Retained stderr showed runc rejecting an external proc-FD bind with `EINVAL`. [Linux's mount-namespace check](https://github.com/gregkh/linux/blob/v6.12.63/fs/namespace.c#L2773-L2794) explains a matching mechanism, not a traced kernel return site. Client settlement alone did not establish container absence. The replacement used root-controlled mount aliases and required both actor absence and matching mount identity before release.

<a name="replacement-batch-outcome-and-normal-build-path-diagnosis"></a>
<a name="retained-ownership-and-minimum-exact-stderr-read-request"></a>
<a name="settled-remaining-build-source-and-grant-boundary"></a>

The replacement passed canary, protected-copy and daemon prerequisites, then 43.1 failed privileged storage inspection. The supervisor PATH omitted `/run/wrappers/bin`; storage admission passed after correcting it. The proposed generic-stderr read was not run because it could not recover the discarded underlying error. No application guard changed.

<a name="remaining-build-execution-and-missing-declared-input"></a>
<a name="ordinary-normal-read-closure-audit"></a>
<a name="admitted-retained-support-and-native-pointer-rebuild-proposal"></a>

The next build lacked `scripts/build-windows-sdl-probe.sh`; native 44 also differed in stable compiled inputs. Reuse required the complete input closure, not just copying the missing script. The corrected route retained current documentation, reused admitted 43.1 support and the native receiver, and built a fresh 44 pointer/compiled layer. See [staging admission](../../../../../src/batocera_gow/host/build/staging.py) and [parent-input build notes](../../../../../build-assets/native-parent-input/BUILDING).

<a name="capacity-provided-retained-support-continuation-proposal"></a>
<a name="capacity-continuation-result-and-remaining-system-proposal"></a>
<a name="remaining-device-free-applicability-after-startup-proof"></a>
<a name="local-system-result-and-remaining-live-decision"></a>

Packaging succeeded before a separate image-load capacity refusal. The continuation with enough space passed both normal builds without lowering the [storage floors](../../../../../src/batocera_gow/host/build/storage.py). Four installed startup cases and nine further device-free cases per image passed, 26 total, with complete evidence and cleanup. The [local system adapter](../../../../../src/batocera_gow/host/qualification/system.py) supplied the latter checks without Wolf or SSH. Neither result establishes live app behavior.

## Wolf admission and applicability

<a name="private-discovery-failure-and-next-decision"></a>
<a name="proposed-corrected-private-metadata-entry-not-authorized"></a>
<a name="proposed-daemon-and-candidate-status-entry-not-authorized"></a>
<a name="daemoncandidate-execution-and-mapped-config-boundary"></a>
<a name="mapped-config-result-and-next-input-boundary"></a>
<a name="proposed-project-only-media-mapping-projection-not-authorized"></a>
<a name="project-media-result-and-conditional-liveapp-admission-boundary"></a>

An early metadata failure did not establish executable, image or Wolf absence. Later discovery found a running Wolf candidate and derived config/media candidates from observed mounts. Desired config or a mapping alone does not prove an effective bind, readable media or image readiness. The pinned [Wolf API serializer](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/events/reflectors.hpp) omits `video_producer_buffer_caps`; a requested value is not an observed one. Discovery refuses owned collisions, not all foreign activity.

### Current actual-app applicability correction

The standalone Wolf fixture requires `emulatorlauncher`; 44 uses `batocera-launch`. The proposed four standalone executions were not a spec requirement. Retained 43.1 MrBoom output showed the [stock maximum-mode branch](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/core/batocera-configgen/configgen/configgen/emulatorlauncher.py#L123-L147) and negotiated dimensions in all three modes, not a separate child exit or pytest pass. The optional shared-memory workload remains unrun; manually setting capacity in a standalone container would not test the runner's configuration.

<a name="literal58-entry-actual-parent-driver-effects-and-ordinary-preparation"></a>
<a name="literal58-live-execution-failure-and-ordinary-diagnosis"></a>

The selected live scope was 21 legacy and 37 native cases. Parent-input driver cases are distinct from standalone app tests. The first attempt completed the legacy selection: 13 passed, seven needed capture review and transport failed. The native selection did not start. Reviewing the seven captures left the original transport failure intact. A pending-visual exit is continuable only with otherwise complete machine evidence and cleanup; a real failure takes precedence.

## Transport diagnostic and recovery

<a name="ordinary-root-receipt-recovery-and-exact-boundary-observation-options"></a>
<a name="isolated-diagnostic-source-preparation-and-asymmetric-log-coverage"></a>
<a name="corrected-isolated-diagnostic-proposal-after-independent-review"></a>
<a name="metadata-only-helper-lifetime-and-finite-remote-header-proposal"></a>
<a name="single-authorized-final-diagnostic-execution"></a>

The original root receipt showed no final event where SPACE-down was required. It did not establish the historical active-key comparison or stock subscription timing. A separate development diagnostic passed five receiver prerequisites and eight transport phases and positively observed subscription, MENU dispatch and SPACE-send return before collection ended. Missing callbacks do not prove an action did not occur; a separate [evdev reader](https://github.com/torvalds/linux/blob/v6.12/drivers/input/evdev.c#L289-L309) cannot reconstruct the original reader's queue. The diagnostic neither explains the historical failure nor counts as packaged acceptance. Case cleanup passed, but snapshot retirement did not.

<a name="retained-development-recovery-ordering-blocker"></a>
<a name="guarded-retirement-before-explicit-recovery-composition"></a>
<a name="original-bound-read-only-visibility-composition-review"></a>
<a name="frozen-remote-only-visibility-proposal"></a>
<a name="single-read-only-visibility-outcome"></a>
<a name="one-unmodified-normal431-transport-proposal-and-reservation-conflict"></a>

The retained development snapshot needed guarded non-use proof before reservation reconciliation. The guarded attempt stopped at `ReferenceVisibilityError`; a later read-only exchange settled locally but returned incomplete process-mountinfo visibility. Neither was permission to remove the snapshot or reuse the reservation. The fixed reservation blocked a same-root normal transport replay at that point. See the [non-use guard](../../../../../src/batocera_gow/host/output/retention_matches.py) and [recovery findings](diagnostic-visibility-recovery.md).

<a name="frozen-exact-process-metadata-proposal"></a>
<a name="corrected-exact-process-proposal-before-resource-review"></a>
<a name="corrected-process-invocation-stopped-before-exchange"></a>
<a name="producer-coupled-private-intent-admission"></a>

The first pinned-process read never reached SSH: its 64 KiB consumer limit rejected an intent within the producer's 2 MiB contract. The corrected reader used the producer's bound without changing ownership checks or the target observer. A local admission failure says nothing about the target.

### Producer-coupled process observation outcome

The corrected observation matched the pinned identity and found a sleeping leader, one task, 12 descriptors and empty mountinfo views. It ruled out a zombie leader for that snapshot, not live references or opaque mounts. Local SSH settlement was not independent remote helper absence. The later [visibility recovery](diagnostic-visibility-recovery.md) identified Steam through fresh ancestry; authorized shutdown allowed the unchanged guard to retire the snapshot and confirm reconciliation. Recovery did not explain the original missing event or qualify either image.

## Use the current record

For remaining live proof and final gates, use [ticket 26](../tickets/26-integrated-preservation.md#acceptance-criteria) and the [testing guide](../../../../../tests/README.md). Keep per-case results, saved-report admission, resource cleanup and physical client checks distinct. The [later Pulse investigation](wolf-pulse-duplicate-default.md) covers a separate service-health failure.
