# 24: Remaining test-tree organization and collection audit

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use the final locations, test moves and affected collection comparisons from 02–23 to account for the full maintained `tests/` tree. Review unit, local, isolated builder, packaged runtime and Wolf tiers, including areas with no corresponding source move. Keep feature-specific helpers and executables with their tests and preserve packaging-bound assets. Exercise the remaining moved subprocess callers and documented selectors in their existing environments; selecting a prerequisite tier grants no authorization.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: TestTreeAudit. Complete family/tier/helper and packaging-bound asset accounting, remaining cohesive regrouping, actual caller/resource migration, preserved case/parameter/assertion/marker contracts, focused ordinary-user consumers, current installed/staging proof, direct caps, independent reviews and stable explicit/all-files gates are observed below. Final maintained inventory is 684 source plus 1,120 test Python files, all 1,804 within the cap. No ticket24 implementation or verification action remains. The cap hook stays unregistered for25; matching normal43/44 image proof remains26. Known original failures, unrun cases, optional prerequisite skips and consumed resource grants remain unchanged.

Bounded work: reconcile every maintained test family, helper, executable, fixture and documented selector against the accepted feature ownership and its original tier, including intentionally retained packaging-bound/shared assets. Complete remaining cohesive test regrouping without manufacturing production work or changing original guarantees. Migrate actual literal child/runpy/module/resource/argv consumers and all callers with any move. Use the per-ticket original collection/AST records plus actual retained inputs to account for every identity/parameter without losses or duplicates; document final inventory and any justified unchanged locations in this ticket, not a competing ledger.

Verification and permissions: preserve assertions, parameters, markers, default local-safe selection and explicit opt-in tiers, with only the already approved 05/13 exceptions. Earlier known failures, static-conflicting/unrun cases and optional skips remain limitations, not repaired tests or passing outcomes. Inspect actual fixture effects before focused moved-consumer execution; collection or tier selection grants no root, kernel endpoint, Docker, image/build, live credential/registry/SSH/target, device/userdata or activation authority. Both builder-container grants are consumed. Reuse unchanged installed/remote proof only against actual unchanged inputs; refresh affected fixture/staging/installed consumers when moves invalidate it. Finish direct full inventories, focused collection/consumer proof, explicit new-path hooks, independent review and stable mandatory all-files gates. Do not register or enable the cap hook; that remains 25 after this audit is Done. Normal matching stock43/44 proof remains 26.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Account for every test family and fixture, including areas where no source moved and groups intentionally kept in place. Split or regroup the remaining tests by process within their existing tiers.
- [x] Before/after collection evidence accounts for every affected case and parameter without losses or duplicates. Markers, assertions, default local-safe selection and explicit opt-in tiers stay intact. Moved executable fixtures and documented selectors work at their new paths.

## Blocked by

- [02: Native transport and checked loader cutover](02-native-transport-loaders.md)
- [03: Owned target state and dispatch](03-owned-target-dispatch.md)
- [04: Native image delivery and reception](04-native-image-delivery.md)
- [05: Target observation and evidence collection](05-target-observation.md)
- [06: Shared native evidence validation](06-native-validation.md)
- [07: Native CLI, preparation and coordination](07-native-coordination.md)
- [08: Saved reports, replay and review](08-saved-reports-review.md)
- [09: Interrupted-run recovery](09-interrupted-run-recovery.md)
- [10: Diagnostic evidence retention](10-diagnostic-retention.md)
- [11: Production operations shared with diagnostics](11-runtime-shared-operations.md)
- [12: Startup, state, session and display](12-startup-session-display.md)
- [13: Stock shortcut and legacy input lifecycles](13-stock-shortcut-legacy-input.md)
- [14: Frontend, receiver and parent-input diagnostics](14-frontend-receiver-parent-diagnostics.md)
- [15: Production emulator adapters and media](15-emulator-adapters-media.md)
- [16: Emulator diagnostics](16-emulator-diagnostics.md)
- [17: Device-free system diagnostics](17-device-free-system-diagnostics.md)
- [18: Builder assembly and inventory](18-builder-assembly-inventory.md)
- [19: Host build and development staging](19-host-build-development-staging.md)
- [20: Publication and GHCR](20-publication-ghcr.md)
- [21: Ordinary deployment and activation](21-deployment-activation.md)
- [22: Build-output lifecycle and manual cleanup](22-output-cleanup.md)
- [23: Qualification workflow](23-qualification-workflow.md)

## Progress

### 2026-12-23 22:46 UTC

- The pre-24 snapshot contained 684 source and 1,091 test Python files. Default collection found
  6,653 identities (377 unit, 6,276 local); a separate `local/build` selection found the missing 187.
  Ticket 19 had introduced that directory, but pytest 9.1.1 excludes `build` by default.
  [Configuration](../../../../../pyproject.toml) now preserves every other default recursion exclusion.

### 2026-12-23 23:06 UTC

- Split unit geometry and layer cases and put menu and process children with their diagnostic consumers.
  Shared runtime debug stayed at the runtime unit root. Local settings/paths, release selection, media,
  checker, native transport/root and stock receipt tests moved to their feature owners. Native delivery,
  coordination, observation, preparation, saved readers and transport own their executable children;
  validation owns the shared audio model. Existing application, native and runtime groups from 02–23
  retain their tiers. The shared local process installer, sleeper and privileged adapter, runtime
  sleeper, diagnostic evidence publication and session-bus tests stay with their common consumers.
- Isolated builder assembly, installed and stock tests keep separate owners. Packaged userdata,
  session, stock input/libraries, parent-pointer and parent-input keep their own fixtures and selectors.
  The packaged copier stays stateless, and the suite runner and tier shell launchers stay at their
  invocation boundaries. Wolf keeps its shared session conftest. Nonstandard stock and Wolf filenames
  still require explicit selection. See [the maintained tiers and selectors](../../../../../tests/README.md).
- All 11 shared non-Python assets stayed at their packaging or shared-consumer paths: input JSON/CFG,
  stock/case/media catalogs and Windows SDL build/source inputs. The parent-input C fixture stayed
  fixed. The parent-pointer C fixture and `stock-S12populateshare` moved beside their consumers with
  unchanged bytes and modes. No production Python or installed runtime roots changed.
- The ordinary-user host/unit/CLI/checker selection passed 148 cases. Four cases were deliberately
  deselected: three JSON-only SSH cases and [02](02-native-transport-loaders.md)'s producer-history conflict.
  A separate process selection recorded 65 passes, two existing X11 prerequisite
  skips and one failure across child, pidfd, stream, wrapper, compositor and
  private-bus controls. Tests used owned tmpfs, disabled publish sudo and
  no Docker endpoint overrides; selected tiny C fixtures used host `cc`.
- The failure exposed [a packaged-inspection refusal test](../../../../../tests/integration/local/native/coordination/test_packaged_inspection_refusal.py)
  still using removed resource paths from 14. It now stages the actual current package, replaces only
  `inspection/package.py` with the equivalent noisy fixture and guards private-package import origins.
  All 22 cases passed after the fix, without replaying the 65 prior passes. Independent review also caught
  executable/proc/ELF path precedence errors and a missed compositor fixture caller, all corrected.
- All 684 production Python names and bytes matched [23's noneditable wheel](23-qualification-workflow.md).
  From outside the checkout, isolated Python 3.14.0 passed the relocated
  [native transport](../../../../../tests/integration/local/native/transport/installed.py),
  [output](../../../../../tests/integration/local/output/installed.py) and
  [builder record](../../../../../tests/integration/builder/installed/output_records.py) helpers and builder help.
  Proof included checked frames, both refusal modes, read-only selection, no-write cleanup, the isolated
  114-member ZIP and exact 355/380 staged inputs and modes. Host proof did not replace [18](18-builder-assembly-inventory.md)
  and [22](22-output-cleanup.md)'s Python 3.12.8 builder proof, retained against unchanged inputs.
  Both builder-container grants were consumed. Four relocated packaged helpers and stock-details smoke
  passed in private scratch; no packaged userdata, linker-cache, Wine/device, mount or Wolf test bodies ran.

### 2026-12-23 23:14 UTC

- Final default collection found 6,840 identities (377 unit, 6,463 local). The original 6,653 plus
  187 matched exactly by function, parameter and tier. The independent pre-17 baseline had 6,839;
  the sole addition was [21](21-deployment-activation.md)'s unknown-operation case. Separate opt-in
  directory and explicit-only selections found 168 and seven identities, unchanged: one builder,
  69 packaged runtime and 105 Wolf in total. Parent input retained 12. No collection ran test bodies.
  AST comparison preserved all 2,083 signatures/decorators, 12,165 assertion expressions and
  effective module, class and test markers.
- The complete inventory was 684 source plus 1,120 test Python files. All 1,804 passed the direct cap;
  the filesystem inventory included new paths. Of the test paths, 214 changed, including 115 new,
  and 86 were removed. Hooks found a missing runtime `Path` import and a long import. After repair,
  four affected consumers passed and the explicit selection and all-files gate passed in 33.89 and
  136.65 seconds respectively. Final ticket-only Markdown and secret checks passed. No cap hook was registered.
- Original failures in [07](07-native-coordination.md), [15](15-emulator-adapters-media.md),
  [18](18-builder-assembly-inventory.md), [19](19-host-build-development-staging.md),
  [21](21-deployment-activation.md) and [23](23-qualification-workflow.md) stayed failed, without
  replay or repair. The four same-pin parameters, partial-native `backend_counts` CLI case and actual
  Docker-version case stayed unrun; original prerequisite skips stayed skips. See the
  [qualification fixture provenance](../research/execution-boundaries.md#ticket-23-original-qualification-fixture-conflicts).
  No new privileged, Docker, image or live-target proof was claimed. Normal matching 43/44 images
  remained [26's work](26-integrated-preservation.md#progress).
