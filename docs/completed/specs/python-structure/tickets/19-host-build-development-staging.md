# 19: Host build and development staging

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use 18’s builder interfaces to organize host build and development staging. Keep `runtime_inputs()` a single owner for ordinary assembly and coherent snapshots. Use `test_build_boundaries.py`, `test_stock_bases.py`, `test_development_snapshot.py` and affected builder-operation cases. Preserve the fixed launcher destinations and their runtime resource lookup.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: HostBuildDevelopment. Complete defining source/test/helper ownership and every actual command, import, resource and fixture consumer are cut over. Preservation, focused behavior/callers, current noneditable resources and separate normal/snapshot staging, owned caps, independent review and stable configured gates are observed below. Ten unchanged original fixture parameters remain explicitly unrun for the documented pre-spec prerequisite conflicts; no test repair or passing result is implied. There is no remaining ticket19 implementation or verification action.

Bounded work: complete stock-base/derived build orchestration, image packaging, runtime-input/staging ownership, development snapshots and actual build-support consumers, including their oversized source/tests/helpers within existing tiers. Keep one manifest and each original selection, promotion, locking, failure and cleanup lifetime. Coordinate genuine output lifecycle responsibilities with 22 through explicit defining inputs, not a deferred over-cap build owner. Preserve fixed launchers, staged membership/exclusions, read-only snapshots, metadata and artifact identities; no source/runtime fingerprint or receipt service, shim, mixin, copied state or compressed split.

Verification: inspect each selected fixture's actual tools, child processes, filesystem, authority and cleanup before execution. Use existing tiny modeled build/development/archive/caller cases, actual current noneditable commands outside the checkout, recursive normal/snapshot staging comparisons, complete preservation, direct owned caps, explicit new paths, independent review and stable mandatory all-files gates. Ticket 18's sole builder container grant is consumed; reuse its still-valid installed Python3.12.8 proof only against unchanged actual inputs. No new Docker/container, application/image build/pull/load/save/removal, Nix build, real media/userdata/device/Wine, network/registry/target, service/system/Git/hook activation or privileged cleanup is authorized. Request exact new resources only if required. Normal matching stock43/44 qualification remains 26, not a host-fixture claim.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Stock-base and derived builds retain their selection and staging boundaries.
- [x] Normal builds and development snapshots still share one recursive runtime-input manifest. Fixed launcher paths, staged membership, exclusions and read-only snapshot behavior are verified separately.

## Blocked by

- [18: Builder assembly and inventory](18-builder-assembly-inventory.md)

## Progress

### 2026-12-23 19:57 UTC

Recovered 03's shared storage/record interfaces and 18's actual
`builder/{stock,additions,inventory}` owners. Retained the current maintained
Python sources and affected collection before editing. The baseline selection
contains build, development, mixed stock-base and Windows-support cases.

The cutover gives official inputs, Nix dependencies, toolchain dispatch,
staging, stock-base creation, storage admission and image verification defining
owners under `host/build/`. One `Build` still owns normal selection, attempt,
failure, promotion and settlement. Development owners move together under
`host/development/`; normal capture and snapshots consume only
`build/inputs.py::runtime_inputs`. Mixed stock tests and feature-specific
executables move with their contracts, without changing assertions or tiers.

Before execution, inspect the selected fixture bodies and every actual child,
mount, tool, endpoint and cleanup route. After edits settle, use focused
ordinary-user build/development/process checks and actual callers, preserved
collection and AST declarations, current offline noneditable command/resource
and normal/snapshot staging proof, direct caps, independent review, explicit
new-path hooks and the mandatory finite900-second all-files gate.

The installed builder command imports `builder/additions/commands.py`, which
loads `host/output_retention.py`, `host/output_references.py` and `provenance.py`.
Those host modules load no build, image or development owner. Direct comparison
with 18's final wheel finds every builder/common module, both package markers
and that loaded host closure unchanged. Reuse 18's Python3.12.8 proof only if
the same defining paths and bytes remain unchanged at final review. A changed
closure requires new exact authority, not an automatic container replay.

### 2026-12-23 20:22 UTC

The complete defining cutover is implemented and independently reviewed.
`host/build/` separates official compressed inputs, dependency realization,
toolchain dispatch, runtime staging, stock-base creation, storage admission,
image packaging and verification. `operation.py` retains one normal build
selection, attempt, failure, promotion and settlement lifetime. Its borrowed
`BuildContext` protocol contains no state or alternate implementation.
Development snapshot, inspection, dependency, upload and consumer owners live
under `host/development/`. The only recursive runtime manifest remains
`build/inputs.py::runtime_inputs`.

The actual installed command targets `host/build/cli.py`. Imports, literal
module commands, checked local/SSH resource readers, synthetic package
installation, deployment ZIP namespaces, fixtures and maintained documentation
use defining owners. The checked bundle key `development_remote` is unchanged.
Fixed launchers and Docker argv, artifact identities, stock metadata and layer
ordering are unchanged. No compatibility exports, fingerprints, receipts,
copied lifecycle state or owned build remainder were introduced.

#### Preservation and focused behavior

Before execution, inspected the actual private filesystem fixtures, HTTP
loopback server, TAR/ACL/xattr tools, modeled Docker/Nix/SSH executables, child
argv, supplied mounts, observation bindings and cleanup. No fixture was
permitted to fall through to real Docker, Nix, Git, compilation or an external
endpoint. The checked-source cases use ordinary owned state and maintained
Python children, with modeled Docker archive consumption.

The retained baseline and current collection preserve all198 original selected
test/parameter identities with no missing or duplicated case. Current
collection has220 identities because the unchanged image transport,
source-identity, dependency-producer and dependency-inventory families now
share the build group. AST comparison preserves all95 original test
signatures/decorators and all457 assertion expressions after defining-owner,
literal module-path and equivalent keyword normalization. Both independent
reviews preserve the seven development/input/support owners and eight moved
executable fixtures. Final source review preserves all33 original `Build`
method bodies after the same receiver/owner/keyword normalization.

All behavioral commands use
`.venv/bin/python -B -m pytest -p no:cacheprovider -q`:

- The initial `tests/integration/local/build
tests/integration/local/development
--ignore=tests/integration/local/build/test_dependency_inventory.py
--deselect='tests/integration/local/build/stock/test_recovery.py::test_stock_base_cli_explicit_recovery_admits_only_complete_owned_same_input[None]'`
  produced146 passes,48 failures,12 setup errors and one deselection in65.65s.
  Extraction-induced module/local-name collisions and missed stock-fixture
  observation/extraction bindings caused those failures. No original assertion,
  parameter, admission guard or fixture input was repaired.
- A one-failure-bounded discriminating selection used normal promotion, stock
  creation/capacity and the `missing` recovery refusal. Normal promotion passed;
  stock creation exposed the remaining verification module/local-name
  collision. That defining import was corrected.
- The exact60 failed/error identities then passed in67.57s. They comprise all
  original affected failure, promotion, immutable-selection, retention,
  stock-capacity, stock-creation and eleven safe recovery-refusal outcomes.
  The146 already passing outcomes were not broadly replayed.
- The affected frozen-argv packaging, actual dependency producer, four invalid
  closure-size refusals, three checked-source framing/stream cases, installed
  resolution-preparation caller, both normal profile declarations and stock
  creation passed16 cases in6.45s.
- After the staged manifest reader moved to its defining staging owner, the
  four frozen-argv packaging cases and both normal profile cases passed again,
  six cases in2.44s. The original staged child argv, environment, cwd, deadline
  and result handling remain intact.

Independent review found a transient wrongly renamed builder module literal.
It was restored to `batocera_gow.builder.stock.commands` before the passing
packaging checks. Final re-review found no remaining correctness, security,
lifecycle, dependency or preservation blocker.

#### Existing fixture limits

Nine unchanged dependency-inventory parameters remain unrun, not failed or
passing. The original `closure_build` creates plain `Build` with
`docker=["must-not-contact-docker"]`, fake Nix/tar on PATH and no storage
admission override. Its positive inventory and missing-output cases reach the
unconditionally required daemon storage admission. Pre-spec static evidence
from2026-11-27 20:21:28.320UTC preserves that fixture; actual build reads
from2026-12-06 21:21:15.144UTC and22:20:31.527UTC preserve admission before
archive creation and the unconditional configured Docker discovery. No
historical failing run was recovered or claimed.

Existing purpose coverage combines unchanged dependency-body AST with the
passing real producer/reuse/archive/manifests case and passing stock archive
byte, executable-mode, hardlink, symlink and metadata cases. This does not
relabel the four unrun positive inventory parameters as passing or claim
their exact combined archive-member-count scenario was observed.

The unchanged positive CLI recovery parameter
`stock/test_recovery.py::test_stock_base_cli_explicit_recovery_admits_only_complete_owned_same_input[None]`
also remains unrun. Its fixture creates empty `.git` metadata and uses a
working-tree `TinyStockBuild`, but its separate actual CLI invocation omits
`--working-tree`. The original CLI therefore reaches Git source admission.
Pre-spec static evidence from2026-12-06 06:14:13.674UTC preserves the same
argv, constructor and expected result. No Git command or fixture repair ran.
The existing ordinary base creation/reuse success, eleven safe recovery
refusals and unchanged complete recovery/source-identity bodies provide the
applicable joint boundary evidence; successful positive CLI recovery itself
is not claimed.

#### Current installed artifact

Built and installed the final noneditable wheel offline:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv build --offline --wheel \
  --out-dir /tmp/gow-host19.faG1Mm/final-wheel
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv venv \
  --python .venv/bin/python /tmp/gow-host19.faG1Mm/installed-venv
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv pip install --offline --no-deps \
  --python /tmp/gow-host19.faG1Mm/installed-venv/bin/python \
  /tmp/gow-host19.faG1Mm/final-wheel/batocera_gow-0.1.0-py3-none-any.whl \
  python-dotenv==1.2.1 tomlkit==0.13.3
```

Only the already locked host dependencies accompany the wheel. No editable
installation, source overlay or developer `.pth` supplies application imports.
From `/tmp`, the maintained `tests/integration/local/build/installed.py`
ran with that environment's `python -I -B`, explicit `--project`, installed
site-packages, `--wheel` and an empty private `--workspace`. It passed in1.76s:

- All611 package Python resources have exactly matching source, wheel and
  installed names/bytes. Every defining build/development import originates in
  the noneditable installation.
- The actual console script and module command both pass help and supported
  missing-companion/input/root refusals before any external build operation.
- Actual ordinary staging independently matches every355 legacy and380 native
  input, exact generated membership, fixed launcher bytes and exclusions.
- The actual snapshot owner independently matches both recursive input sets,
  frozen file modes, precise readonly mounts, protected mixed-root exclusions,
  an ordinary-user write refusal and guarded private retirement.

The compatibility view is explicitly a synthetic test model, including only
a bounded native ELF header fixture. It is neither a compiled support result
nor packaged stock-image acceptance.

The current installed native transport helper then passed in2.23s from
outside the checkout. Installed origins, checked SSH source framing, both fixed
local refusal modes, the standalone deployment ZIP, readonly native
selection/help and no-write cleanup preview all passed. These fresh checks
cover the changed checked resource names instead of reusing18's old loader
comparison.

Final direct names/bytes comparison still finds all34 builder/common/package
marker and loaded `output_retention`/`output_references`/`provenance` inputs
identical to18's final wheel. Their unchanged Python3.12.8 installed assembly
and inventory result remains applicable. No new container ran.

#### Caps and gates

The direct checker passes all94 affected defining/caller/helper paths within
this ticket's cap inventory. `build/operation.py` is486 code lines;
`development/snapshot.py` is392. The largest affected import-only caller is
native session at493. No owned build/development source or helper is over-cap.
Two import-only consumers remain separately owned: ordinary deployment's
`host/remote.py` belongs21, and qualification's `host/parent_input_remote.py`
belongs23. Their actual development imports/ZIP readers are migrated here;
their defining decomposition and caps are not claimed here.

The first explicit hook pass safely fixed329 import/unused-import findings and
formatted23 files. Remaining public docs, borrowed-context reverse typing
imports, helper Namespace initialization and argument formatting were corrected
at their owners. The stable96-Python-path supplement plus project/test/current
documentation and this ticket passed unchanged in35.03s. Ruff/check-format,
whole-project strict mypy, Basedpyright, Prettier and secret scanning passed;
the selected Nix hooks had no inputs.

Resume at the final mandatory finite900-second all-files gate. No execution
resource or implementation input remains missing for19. Matching normal43/44
stock-image qualification remains26's separately authorized and unproved
boundary. No application/image build, Docker/Nix/compiler operation,
real Wine/media/userdata/device, network/registry/target, service/system/Git
mutation or hook activation ran.

### 2026-12-23 20:26 UTC

Ticket19 is Done. The final mandatory command passed unchanged in141.46s,
within its explicit900-second bound:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never \
  uv run --frozen --no-sync pre-commit run --all-files
```

Ruff check/format, whole-project strict mypy, Prettier, Alejandra, Basedpyright,
Statix, deadnix and secret scanning all passed. The earlier stable explicit
supplement covers every new path omitted by the tracked-only gate. This final
record changes only Markdown and does not invalidate the current wheel or
completed executable evidence. The ticket-only Prettier/secret result is
reported at handoff.

Ticket23 receives the actual `build/operation.py::Build`, `build/cli.py::main`,
`build/stock.py::stock_base`, `build/staging.py::stage_runtime`, the single
`build/inputs.py` manifest and the complete `development/snapshot.py` lifetime.
Normal manifests retain schema2, exact image/build identity, `evidence_root`,
artifact and composition, stock and preservation inputs. The unchanged
`native_freshness.BuildSnapshot.verify` and
`qualification.preservation_evidence` consume those actual outputs in the
passing normal-promotion and failed-replacement cases. No image preparation
or qualification run is implied. Ticket23 separately owns the parent-suite
driver's defining remainder; ticket21 owns ordinary deployment, and ticket22
owns output promotion/reference/retention decomposition. None receives an
unfinished over-cap build owner from19.

Changed Python paths are listed below. Also changed `pyproject.toml`,
`tests/README.md`, `docs/current/tooling.md`,
`docs/standards/{repo-layout,nix-nixos}.md` and this ticket.

- `src/batocera_gow/host/{parent_input_remote,remote}.py`
- `src/batocera_gow/host/build/{__init__,cli,contracts,dependencies,image,inputs,official,operation,staging,stock,storage,toolchain,verification,windows_support}.py`
- `src/batocera_gow/host/development/{__init__,consumers,dependencies,image,remote,snapshot}.py`
- `src/batocera_gow/host/native/session.py`
- `src/batocera_gow/host/native/preparation/{contracts,development}.py`
- `src/batocera_gow/host/native/recovery/workspace.py`
- `src/batocera_gow/host/native/transport/{loader,sources}.py`
- `src/batocera_gow/host/native/validation/container.py`
- `src/batocera_gow/host/remote_payload/native/{context,development,namespace}.py`
- `src/batocera_gow/host/remote_payload/native/retention/references.py`
- `tests/integration/builder/{installed_builder,stock_base_fixtures}.py`
- `tests/integration/builder/assembly/cli.py`
- `tests/integration/local/test_host_artifact_contracts.py`
- `tests/integration/local/build/{conftest,installed,lifecycle_fixtures,selection,test_artifact_retention,test_dependency_inventory,test_dependency_producer,test_evidence_ownership,test_failure_recovery,test_image_transport,test_input_staging,test_packaging,test_promotion,test_selection_identity,test_source_identity,test_stock_archives,test_windows_support,windows_support_fixtures}.py`
- `tests/integration/local/build/executable_fixtures/{__init__,assembly_docker,builder_docker,curl_append,dependency_producer,image_loader,nix_commands,normal_build_docker,package_docker}.py`
- `tests/integration/local/build/stock/{__init__,conftest,fixtures,test_builder_fixture,test_capacity,test_cli,test_creation,test_download,test_layers,test_recovery,test_selection}.py`
- `tests/integration/local/build_executable_fixtures/__init__.py`
- `tests/integration/local/development/{retirement_fixtures,snapshot_fixtures,test_image_inspection,test_mount_admission,test_retirement,test_snapshots,test_upload}.py`
- `tests/integration/local/native/delivery/stream_fixtures.py`
- `tests/integration/local/native/recovery/{test_inventory_checkpoints,test_staging,test_workspace_refusal,workspace_fixtures}.py`
- `tests/integration/local/native/retention/{snapshot_fixtures,test_snapshots,test_upload_epochs,upload_fixtures}.py`
- `tests/integration/local/runtime/diagnostics/emulators/installed_diagnostics.py`
- `tests/integration/local/runtime/diagnostics/system/installed_system.py`
- `tests/integration/local/runtime/display/test_installed_preparation.py`
- `tests/integration/local/runtime/emulators/installed_emulators.py`

Removed source paths are the former host `build.py`, `image.py`,
`runtime_inputs.py`, `windows_support.py` and five `development_*.py` owners.
Removed test paths are the former root build lifecycle, stock-base,
Windows-support, image-transport, working-tree and dependency-producer modules,
plus the eight relocated build-specific executable children. There are no
old-path aliases or compatibility files.

Both original acceptance criteria are supported by the combined evidence
above, with the ten unrun original fixture parameters and stock43/44 boundary
stated separately. No blocker or resume action remains for19. No external
network, Docker/container, application/image or Nix build, compiler, real Wine,
media/userdata/device, registry/target/service/system/Git mutation, privileged
cleanup or hook activation ran.
