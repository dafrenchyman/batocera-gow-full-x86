# 20: Publication and GHCR

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Group host publication policy, command execution and GHCR transfer/checkpoint owners. Migrate ordinary deployment imports of shared caller interfaces while keeping publication and deployment operational paths separate. Preserve the original delivery, GHCR resume, stock-base publication and credential cases under `tests/integration/local/publication/`; use local protocol fixtures without live credentials or registry effects.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: PublicationGHCR. Complete defining ownership, callers, fixture executables, documentation, original preservation, focused behavior, current noneditable installed proof, direct caps, independent reviews, stable explicit new-path hooks and the mandatory all-files gate are observed below. No prerequisite, separate execution condition, missing implementation input or ticket20 action remains.

Bounded work: complete publication policy/CLI, immutable-first command execution, GHCR inputs/transfer/resume/checkpoint and stock-base publication owners, all their actual consumers and oversized tests/helpers in existing tiers. Preserve selected inputs, immutable tags before aliases, failure precedence, checkpoint/resume boundaries, original diagnostics/privacy and nonmutating dry-run. Keep publication and ordinary deployment separate; migrate shared defining interfaces and every actual command, fixture, resource and documented selector without shims, mixins, duplicated state, fingerprints or unexplained over-cap remainder for 24.

Verification: inspect each fixture's actual executable, endpoint, token source, filesystem and cleanup before execution. Only owned private protocol executables and inspected owned loopback HTTP servers with synthetic credentials are permitted; no inherited live credential or external registry request. No Docker/container, application/image/Nix build, real stock/media/userdata/device, live publish/deployment/target, service/system/Git/hook activation or privileged cleanup is authorized. Use narrow existing behavior/caller checks, current offline noneditable installed CLI/help/refusal/dry-run and resource proof outside the checkout, original collection/AST contracts, direct caps, explicit new paths, independent review and stable mandatory all-files verification. Reuse unchanged actual builder/runtime proof; prior single-container authority is consumed. Matching normal43/44 qualification remains 26.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries).

- [x] Publication policy, registry operations and GHCR checkpoints have explicit owners. Existing tests preserve immutable-first ordering, aliases, selected inputs and failure/resume behavior.
- [x] Dry-run remains nonmutating; no live registry operation is required for the local fixtures.

## Blocked by

None

## Progress

### 2026-12-23 20:34 UTC

Recovered ticket19's actual build, retained evidence and installed resource
interfaces before editing. Retained original publication source/test AST,
parameters and assertions. The language-server references request failed with
the documented `this._token.cancel` error; actual AST imports and literal
module/resource readers supply the migration inventory without retry.

The defining cutover separates frozen commands, exact application admission,
source directions, selected receipt destinations, immutable registry binding
and application alias sequencing under `host/publication/`. Stock-base
publication and scoped grant admission remain distinct from application
publication; GHCR inputs, bounded transfer and one durable resumable attempt
have focused owners. Ordinary deployment only borrows defining command and
selected-evidence interfaces.

After all edits settle, verify the original local publication/authentication,
stock-base and GHCR protocol cases and affected ordinary callers. Inspect all
actual executables, argv, credential defaults, endpoints, state and cleanup
before execution. Then require a new offline noneditable wheel outside the
checkout, actual CLI help/refusal/nonmutating dry-run, exact installed resources
and applicable staging/boundary proof, original AST/collection preservation,
direct owned caps, independent review, explicit new-path hooks and the stable
mandatory all-files gate bounded at900 seconds. No Docker, compiler, Git,
external endpoint or live publication is authorized.

### 2026-12-23 20:56 UTC

The complete defining cutover is implemented and independently reviewed.
`host/publication/` owns frozen process execution, selected evidence, source
directions, effect-free admission, registry binding and application alias
sequencing. `stock/` owns stock publication and its current grant/credential
lifetime. `ghcr/` separates exact inputs, private spooling, clock and transport
from the single resumable upload. `Checkpoint` owns the original progress
record and all atomic updates. Pure response admission does not own another
HTTP connection, process or checkpoint.

The shared stdlib policy moved from `remote_payload/publication.py` to
`publication/policy.py`. Ordinary deployment ships that exact resource and an
empty publication namespace, not authentication, host dependencies or either
publication coordinator. Console, literal module commands, imports, producer
readers, fixture paths and maintained selectors use defining owners. A final
literal/import inventory found no maintained old path. There are no old-module
shims, re-exports, mixins, source fingerprints or deferred publication overcaps.

#### Original preservation

All eight original defining modules exactly match the previous611-resource
wheel before this cutover. A separate offline noneditable environment installed
that wheel and the actual locked pytest9.1.1 dependencies. It collected the four
unchanged original test modules from private copies, without running their
bodies:

```sh
python -B -m pytest -p no:cacheprovider --strict-markers \
  --import-mode=importlib --collect-only -q \
  tests/integration/local/test_delivery.py \
  tests/integration/local/test_ghcr_resume.py \
  tests/integration/local/test_stock_base_publication.py \
  tests/integration/local/test_registry_auth.py
```

Original collection produced276 identities in0.28s. Current collection used
`.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q
tests/integration/local/publication`. Comparing test/parameter identities
without node paths finds exactly the same276, including the two unchanged
optional sudo cases. All72 original test declarations, signature annotations,
parameter/marker decorators and342 assertion ASTs agree after defining-owner,
equivalent keyword and literal path normalization. Private fixture constants
retain their original values under public defining names.

Source directions, credential handling and shared policy retain identical AST
bodies apart from moved imports. All four original process/error/runner classes
and exact build/image admission bodies also agree. Both independent reviews
compared the stateful publication, grant, transfer and checkpoint extractions
with their original bodies. `_PushError` keeps its original serialized name;
the public bounded-evidence accessor does not convert historical failures.
Seven import-only caller bodies are unchanged. The ordinary host archive and
checked dispatch import have the required policy namespace migration.

#### Focused behavior and safety

Before execution, inspected the maintained subprocess model, exact argv,
synthetic token/credential source, private files, actual loopback TLS listener,
gzip encoder and cleanup. The TLS peer binds only127.0.0.1 and joins its thread.
Curl's origin and trust source are replaced before any permitted request.
Grant-only cases cannot authenticate; actual token exchange cases replace the
wire at its defining owner. The encoder only transforms inherited tiny fixture
bytes. The deadline model owns one detached child and retains original absence
assertions. Optional sudo remains disabled.

Every behavioral invocation used this prefix, with the private home/config
directories created beforehand:

```sh
env -u GH_TOKEN -u GITHUB_TOKEN -u GH_ENTERPRISE_TOKEN \
  -u GITHUB_ENTERPRISE_TOKEN -u DOCKER_AUTH_CONFIG \
  HOME=/tmp/gow-publication20.qtvbga13/home \
  XDG_CONFIG_HOME=/tmp/gow-publication20.qtvbga13/config \
  GH_CONFIG_DIR=/tmp/gow-publication20.qtvbga13/config/gh \
  DOCKER_CONFIG=/tmp/gow-publication20.qtvbga13/config/docker \
  DOCKER=/bin/false GOW_TEST_PUBLISH_SUDO=0 \
  .venv/bin/python -B -m pytest -p no:cacheprovider -q
```

Observed commands and outcomes:

- Initial selection was `tests/integration/local/publication
tests/integration/local/test_remote_boundaries.py
tests/integration/local/test_host_settings.py::test_publish_cli_can_select_dotenv_without_ssh
tests/integration/local/test_host_settings.py::test_local_remote_dry_run_needs_no_ssh_or_media
--maxfail=5`. It stopped at five setup errors in0.50s. Extraction had changed
  the defining `open_directory` call into an undefined name. Restoring the
  original descriptor operation fixed the root cause. The exact `head`
  parameter then passed alone in0.08s.
- The same selection then produced196 passes, five failures and two unchanged
  sudo skips in33.01s. Two failures exposed an unmigrated stock-grant override.
  The original one-module override now reaches its three actual defining
  consumers. Three GitHub subprocess failures exposed the new fixture
  launcher's lost virtualenv origin. The maintained launcher now execs the
  exact original interpreter from private data, without generated Python source.
- Reran the two failed `.resumable-44` stock parameters for both original
  profiles, all four `success`/`alias-failure` GitHub-auth CLI parameters,
  `publication/test_ordering.py`, `test_policy.py`, `test_receipts.py`, the full
  `test_remote_boundaries.py` and the two settings cases above. All121 passed
  in16.36s. The last GitHub-auth parameter had not run before the bounded stop.
  Together these rounds account for317 distinct passing publication/caller
  identities and the two unchanged opt-in skips.
- Direct caps then exposed519 code lines in the new resume owner. Pure session
  response checks moved to `protocol.py`; admitted acknowledgment/commit record
  updates moved to their existing checkpoint owner. After these final changes,
  `tests/integration/local/publication/ghcr
tests/integration/local/publication/stock/test_resumable.py --maxfail=1`
  passed all94 affected cases in12.48s.

No assertion, parameter, expected exception, default tier, original deadline or
authorization prerequisite was repaired or weakened. No Docker, Git, compiler,
application/image/Nix build, external registry, live credential, target,
service, device, real media/userdata or privileged operation ran.

#### Current installed artifact

Built and installed the current wheel offline, without editing an existing
evidence environment:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv build --offline --wheel \
  --out-dir /tmp/gow-publication20.qtvbga13/final-wheel
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv venv --python .venv/bin/python \
  /tmp/gow-publication20.qtvbga13/installed-venv
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv pip install --offline --no-deps \
  --python /tmp/gow-publication20.qtvbga13/installed-venv/bin/python \
  /tmp/gow-publication20.qtvbga13/final-wheel/batocera_gow-0.1.0-py3-none-any.whl \
  python-dotenv==1.2.1 tomlkit==0.13.3
```

The maintained `publication/installed.py --prepare` produced three private
models using existing test producers. From `/tmp`, the new environment's
`python -I -B` then ran that helper with explicit `--project`, `--workspace`,
`--installed`, `--wheel`, ticket19's `--prior-wheel` and its captured
`--prior-staging`. It passed in5.75s on actual Python3.14.0:

- All635 package Python resource names/bytes match source, wheel and installed
  files. Every loaded application origin is inside the noneditable installation.
- Actual console and module help and pre-effect refusals pass. The installed
  module exercises retained exact-image selection, nonmutating authenticated
  dry-run, immutable-first successful aliases and stopped alias failure through
  inspected owned processes. Host tool, token, home and credential-config
  defaults are explicitly replaced. Dry-run creates no application file,
  credential directory, checkpoint or registry mutation. Only the synthetic
  command observer records its permitted image reads.
- The installed standalone deployment ZIP executes its original malformed
  publication refusal before destination creation. No installed host package
  is supplied inside that isolated archive.
- Every actual355 legacy and380 native runtime/compiled/dependency input,
  mode and build/development/runtime implementation matches ticket19's
  captured inputs and wheel. Its separate ordinary-stage, readonly snapshot,
  fixed launcher and exclusion proof remains valid without replaying staging.
  All builder/common/package markers and loaded output-retention/reference/
  provenance inputs remain unchanged, preserving18's actual Python3.12.8
  builder result through19's documented34-input comparison.
- A separate direct comparison finds all63 native source-frame, loader and
  fixed local-entry inputs unchanged from19. Its current checked-frame and both
  local-refusal results remain applicable. No container was requested or run.

These are local protocol/installed-host results, not registry publication,
Docker reclaim or normal43/44 image qualification. The separately owned
ticket26 stock-image boundary remains unproved and unauthorized here.

#### Caps, reviews and gates

The direct checker and its actual counting API pass all67 defining
source/test/helper/executable paths. The largest is `ghcr/resume.py` at495 code
lines; transport is392 and stock publication355. No owned publication remainder
is deferred. Ordinary deployment's existing defining remainder belongs21;
output/image cleanup's import-only callers belong22.

The first explicit81-path hook run safely fixed173 import/unused-import
findings and formatted affected code. Public helper documentation, optional
source-only fixture imports, type-only imports and explicit pytest adapters
were corrected at their owners. The final explicit81-path supplement passed
unchanged in35.23s. Ruff/check-format, whole-project strict mypy, Basedpyright,
Prettier and secret scanning pass; no selected Nix input applies.

Both independent critical reviews found no blocker, then re-reviewed the final
checkpoint ownership and interpreter/fixture corrections without executing
checks. Final disposition preserves ordering, failure precedence, original
state ownership, privacy, cleanup and all original assertions.

Resume at the final mandatory `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
uv run --frozen --no-sync pre-commit run --all-files`, with900 seconds as its
finite command bound. No implementation or execution input is missing.

Changed Python paths:

- `src/batocera_gow/host/publication/{__init__,admission,authentication,cli,commands,operation,policy,records,registry,source}.py`
- `src/batocera_gow/host/publication/ghcr/{__init__,admission,binding,checkpoint,clock,files,inputs,protocol,reader,registry,responses,resume,spool,staging,targets,transport}.py`
- `src/batocera_gow/host/publication/stock/{__init__,attempt,credentials,grant,operation,records}.py`
- `src/batocera_gow/host/{cleanup_images,remote}.py`
- `src/batocera_gow/host/remote_payload/operations.py`
- `tests/integration/local/publication/{__init__,cli_fixtures,conftest,github_command,installed,process_fixture,receipts,registry_fixtures,test_admission,test_authentication,test_cli,test_ordering,test_policy,test_receipts}.py`
- `tests/integration/local/publication/ghcr/{__init__,conftest,encoder_fixture,fixtures,registry_fixture,test_admission,test_authority,test_deadlines,test_transfer,test_transport,test_v44_authority,tls_fixture,values}.py`
- `tests/integration/local/publication/stock/{__init__,conftest,fixtures,test_admission,test_cli,test_deadline,test_public_receipts,test_resumable}.py`
- `tests/integration/local/{test_beta_activation,test_cleanup_images,test_host_settings,test_registration,test_remote_boundaries}.py`
- `tests/integration/local/deployment/test_preparation_identity.py`

Removed the eight old source owners and six old test/helper paths.
Also changed `pyproject.toml`, `tests/README.md`,
`docs/current/tooling.md`, `docs/standards/repo-layout.md` and this ticket.

### 2026-12-23 21:00 UTC

Ticket20 is Done. The final mandatory command passed unchanged in142.39s
within its explicit900-second bound:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never \
  uv run --frozen --no-sync pre-commit run --all-files
```

Ruff check/format, whole-project strict mypy, Prettier, Alejandra, Basedpyright,
Statix, deadnix and secret scanning all pass. The stable explicit81-path
supplement covers every new path omitted by tracked-only selection. This final
record is Markdown-only and does not invalidate the current635-resource wheel,
completed behavior, unchanged-input staging/builder/native evidence or reviews.
Ticket-only Prettier and secret scanning are checked separately at handoff.

The current wheel is
`/tmp/gow-publication20.qtvbga13/final-wheel/batocera_gow-0.1.0-py3-none-any.whl`;
its sibling `installed-venv` is the actual noneditable proof environment.
No publication credential or live registry permission was needed.

Ticket21 receives the actual defining shared interfaces:

- `publication.commands::{CommandRunner,DeliveryError,SystemRunner}`.
  The runner keeps one frozen environment/Docker argv and the original
  independently settled child boundary.
- `publication.records::{read_json,selected_output,atomic_json}`.
  Exact retained selection, containment and durable private records are
  unchanged; no canonical fallback or source rebuild is added.
- `publication.policy::validate_receipt`, also delivered as checked stdlib
  source beneath the explicit publication ZIP namespace. Committed-only
  preparation and the original receipt schema remain strict.

`host/remote.py` imports those owners directly and owns only its existing
ordinary deployment path. It does not import the application or stock
publication lifecycle. Its further defining decomposition belongs21, not an
unfinished publication remainder. Output/image cleanup's genuine owner remains22.
Normal43/44 stock-image acceptance remains26's separately authorized boundary.
The ten unchanged19 fixture conflicts and earlier recorded incidents were
neither rerun nor repaired. No build or live-operation permission is implied.
