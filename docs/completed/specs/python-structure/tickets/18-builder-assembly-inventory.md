# 18: Builder assembly and inventory

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use 03’s shared storage/record primitives to split `builder/assemble.py` and `builder/inventory.py` by responsibility. Move direct `-m` callers and packaged invocation targets with their modules. In addition to selected archive and admission fixtures in `test_builder_operation_contracts.py` and `test_build_boundaries.py`, this needs the separately authorized networkless builder fixture environment and its own Python 3.12.8 interpreter. Absence of that input leaves installed verification blocked.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: BuilderAssemblyResume. Complete defining source/test/helper ownership and every actual import/module/entrypoint consumer are cut over. Original collection, parameters, assertions and tiers, focused behavior/callers, current noneditable wheel/resources/stages, exact installed Python3.12.8 proof, direct caps, independent review and stable configured gates are observed below. The proven pre-spec stale packaging fixture remains unchanged and explicitly failed, not repaired or counted as a pass. No ticket18 blocker or resume action remains. Coordinator owns ticket19 scheduling and ticket26's separate normal43/44 qualification.

Bounded work: complete stock geometry/extraction/layers, additive packaging/compiled support and snapshot/archive/saved-image inventory owners, every actual host and packaged `-m`/entrypoint consumer, affected oversized tests and feature-specific executables within their original tiers. Preserve stock/SHARE bytes and metadata, protected parents, layer order, no-follow admission, storage bounds, failures and exclusive cleanup lifetimes. Every owned source/test/helper must meet the cap; no old-path shim, mixin, copied state or unexplained remainder for 24.

Coordinator preflight: `assembly_fixtures.py --inside` reaches real 104MiB synthetic GPT/FAT/ext4/SquashFS products, private ownership/ACL/xattr changes and guestfish software-appliance SHARE export with forced TCG. Its default outer route additionally loads/saves/removes a Docker image. Neither route is covered by 03's tiny dispatch grant. The cached builder may retain an old module ENTRYPOINT: migrate actual Dockerfile and host/fixture invocation consumers together and prove the new installed route, without an old-path alias or an unauthorized builder rebuild. Select the smallest affected existing archive/admission scenarios; do not execute the broad default route to discover its effects.

Resources and verification: cached builder identity `sha256:4171acecca20a587c5ac0f5178a59e019c24b0ea648c7a3baca073626faa30fc` is a known input, not a new execution grant. Inspect exact mounts, interpreter/install method, tools, owner changes, child endpoints and cleanup before requesting bounded container authority. No pull/application-image build/load/save/removal, real stock/media/userdata/device, network/registry/target, system/Git/hook activation or privileged cleanup is authorized. Ordinary inspected private test fixtures remain eligible. Preserve original case/parameter/assertion/marker/tier contracts; use focused behavior/caller checks, actual noneditable installed boundary, direct caps, explicit new paths, independent review and stable mandatory all-files gates. Reuse unchanged proof only against actual inputs. Matching normal43/44 qualification remains 26.

Exact additional authority: the user answered `builder18_installed_proof: allow_one_bounded_container`. After settled edits and exact-command review, one uniquely owned cached-builder container may run with `--rm --pull=never --network=none`, a 120-second bound, read-only final wheel/selected fixtures and one fresh private output. Only the two recorded existing admission/derived-save cases plus installed import/help/refusals are allowed. No checkout source mount, guestfish/QEMU, compiler or image build/load/save/removal. The grant includes stopping/removing only that owned container on failure and proof-owned output cleanup inside it, then empty host-directory removal. No blanket root or Docker authority follows.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Stock geometry, extraction and layers, additive packaging and inventory have separate owners. Stock and SHARE bytes and metadata, protected parents and layer order are preserved.
- [x] Installed assembly and inventory run with the networkless builder’s own interpreter and pass the affected archive/admission fixtures.

## Blocked by

- [03: Owned target state and dispatch](03-owned-target-dispatch.md)

## Progress

### 2026-12-23 19:26 UTC

- Installed proof was limited to filesystem admission and derived-save
  verification. SHARE export through guestfish/QEMU and outer Docker image
  operations stayed out of scope.
  See [execution boundaries](../research/execution-boundaries.md).

### 2026-12-23 19:43 UTC

- Split [stock assembly](../../../../../src/batocera_gow/builder/stock/), [additive packaging](../../../../../src/batocera_gow/builder/additions/) and [inventory](../../../../../src/batocera_gow/builder/inventory/) without shims or changes to the assembly and cleanup lifetime.
  Review found two host cleanup routes relying on the cached builder's obsolete entrypoint and a stock-base fixture calling the old inventory module.
  The host routes now select `builder.stock.commands` explicitly, as does the [Dockerfile](../../../../../build-assets/builder.Dockerfile); the fixture selects `builder.inventory.cli`.
  Independent re-review found no remaining issue.
- Static comparison matched all 251 collection identities and tiers, 117 test declarations and 454 test/helper assertions after move normalization.
  All 64 non-dispatch source bodies matched; the five changed dispatch bodies covered module cutover and parser changes.
  All 68 owned paths met the cap, with a maximum of 383 code lines.
- The first focused run had 184 passes and one failure.
  [The stale packaging case](../../../../../tests/integration/local/builder/test_assembly.py), `test_packaging_refuses_previous_output_without_touching_it`, supplies retired flags and omits `--base-share-layer`.
  Parsing raises `SystemExit(2)` before the expected freshness `ValueError`.
  The November 27 test and December 6 parser establish **pre-spec drift by static evidence**, not a recorded pre-spec failing run.
  The case was neither repaired nor rerun.
- The separate [nonfresh output refusal case](../../../../../tests/integration/local/builder/test_packaging.py) passed and kept the operator marker unchanged.
  After parser and caller corrections, the affected selection had 67 passes with only the observed stale case deselected.
  It used owned local filesystem fixtures and Docker transcripts, not a daemon or stock image.
- The [installed builder helper](../../../../../tests/integration/builder/installed/builder.py) first refused a checkout working directory as intended.
  Only that step was repeated outside the checkout, where the isolated noneditable Python 3.14.0 wheel passed origin, module-help and missing-input checks.
  All 600 Python resources matched source, wheel and installation by path and byte; actual recursive staging matched 355 legacy and 380 native entries.
  All 62 checked inputs were unchanged from [17](17-device-free-system-diagnostics.md), so its checked-frame, fixed-local-mode and deployment-ZIP results still applied.

### 2026-12-23 19:49 UTC

- The proposed Docker-client-only timeout was rejected before execution.
  The single authorized cached-builder run used an in-container deadline as well as the outer bound, no network or pull, an offline wheel install, read-only inputs and one private writable output.
  It passed in 3.78 seconds including cleanup, using the builder's own Python 3.12.8.
  No checkout or host environment supplied application imports; installed origins, module help and missing-input refusals passed.
- Exactly two existing fixture cases ran in the container:
  - [Filesystem admission](../../../../../tests/integration/builder/assembly/test_admission.py) exercised real 104 MiB synthetic GPT/FAT/ext4/SquashFS products, private ownership, ACL and xattr, quota refusal before disk allocation, expanded inode refusal and three admissions.
    It verified unchanged synthetic input and stopped before root extraction and SHARE export.
  - [Derived-save verification](../../../../../tests/integration/local/builder/inventory/test_derived_archive.py) checked ordered config/layer identities, read only added bodies and recorded exact evidence without extraction or Docker save.
    The protected-parent metadata assertions ran unchanged.
- The first explicit gate fixed imports and formatting and surfaced typing and command-output findings.
  After corrections, the 79-path supplement and mandatory all-files gate passed unchanged.
  A ticket-only Prettier check also passed before the all-files run.
- The two acceptance criteria are met. The stale test is still a failure, not a pass.
  The container grant is spent; no broader fixture, compiler, guestfish/QEMU, application image build, image pull/load/save/removal, real stock/media/userdata/device, registry or live target was exercised.
  Matching normal 43/44 qualification remains unproved here and belongs to [26](26-integrated-preservation.md).
