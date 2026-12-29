# 21: Ordinary deployment and activation

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use the checked archive cutover from 02 and the extracted shared caller interfaces from 20. Move host deployment and ordinary target activation owners without combining them with native target dispatch. Use `test_remote_boundaries.py`, `test_remote_operation_contracts.py`, `test_remote_payload.py` and affected registration/activation fixtures.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: OrdinaryDeployment. Prerequisites 02 and 20 supplied the checked archive and shared publication interfaces. Complete ordinary host/target deployment, preparation, registration and activation ownership, actual isolated consumers, original preservation, all owned caps, current 647-resource noneditable proof, independent reviews and stable explicit/all-files gates are observed below. No ticket 21 implementation or verification action remains.

Coordinator ownership finding, 2026-12-23: ticket 19's complete changed-path inventory finds `host/remote.py` still at 765 code lines. Its current development imports and deployment ZIP namespace are migrated consumers, not completed deployment decomposition. This ticket owns the full ordinary deployment/activation body and its affected tests/helpers through the cap. Keep it separate from qualification's parent-suite driver assigned to 23; no oversized ordinary remote owner may be deferred to 24.

Bounded work: complete ordinary deployment host commands and checked target operations, exact-image preparation, registration/activation and their oversized tests/helpers within existing tiers. Preserve authorization, resource ownership, framing/privacy, failure precedence, deadlines, independent absence and cleanup. Do not combine native checked dispatch or qualification's parent driver with ordinary deployment. Migrate every actual console/module/argv, producer/validator, bundle/namespace, fixture and maintained selector without shims, mixins, duplicate state or an unexplained over-cap remainder for 24.

Verification: inspect every selected fixture's actual executables, endpoints, state, authority and cleanup before execution, including moved monkeypatch targets so a model cannot fall through to live SSH/Docker/system commands. Only owned local protocol fixtures and disposable files/processes are authorized. No actual deployment, registration, restart, service/system activation, Docker/container/image operation, remote target, production userdata, Git/hook activation or privileged cleanup is permitted. Use focused existing behavior/caller checks, isolated real payload/ZIP boundaries, current offline noneditable CLI/refusal/no-write proof outside the checkout, preservation, direct caps, explicit new paths, independent review and stable mandatory all-files gates. Reuse actual unchanged builder/runtime evidence; prior container authority is consumed. Matching normal43/44 qualification remains 26.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries).

- [x] Host deployment and its checked target operations are separate. Exact-image preparation, registration and activation keep existing authorization and refusal behavior.
- [x] Isolated payload and operation fixtures preserve framing, privacy and original failure evidence without live deployment or restart.

## Blocked by

- [02: Native transport and checked loader cutover](02-native-transport-loaders.md)
- [20: Publication and GHCR](20-publication-ghcr.md)

## Progress

### 2026-12-23 21:11 UTC

Recovered the actual 02 checked ZIP and 20 shared publication interfaces.
The host cutover now separates selected evidence, checked ZIP/SSH delivery,
ordinary orchestration, registration transforms and CLI assembly under
`host/deployment/`. Checked target preparation, image admission, process queries,
inspection, pinned records and managed beta activation have defining owners
under `remote_payload/deployment/`. Native checked dispatch and the qualification
parent driver are unchanged.

The reference request
`lsp references --file src/batocera_gow/host/remote.py --line 297 --symbol Remote --timeout 10`
failed with the previously documented `this._token.cancel` server error.
Actual AST definitions and literal import/module/resource consumers supply the
cutover inventory without a retry. Original source bodies are retained for
comparison, not rewritten as new historical evidence.

The independent test slice worker failed twice with provider
`invalid_request_error: Request blocked`, before any filesystem edits or
checks. A fresh scoped worker resumed that slice from preserved originals.
No permission or contract changed. No mid-flight build, test, lint or formatter
ran. One independent source review found no correctness, ownership, privacy or
stdlib ZIP closure blocker. Test integration, focused behavior, installed
artifact proof, preservation, caps and final gates remain pending.

### 2026-12-23 21:22 UTC

All defining source, tests, executable fixtures and maintained consumers are
cut over. No old production import, literal module command, entry point or
resource path remains in the maintained consumer inventory. The checked ZIP
ships thirteen deployment implementations and their empty namespace, shared
stdlib contracts and the exact publication policy. It does not ship host
registration, publication coordination or credentials.

#### Original preservation and focused behavior

An offline noneditable environment installed ticket 20's actual 635-resource
wheel and pytest 9.1.1 with its cached dependencies. From private copies of the
original sources, this collection command ran without executing test bodies:

```sh
python -B -m pytest -p no:cacheprovider --strict-markers \
  --import-mode=importlib --collect-only -q \
  tests/integration/local/test_remote_boundaries.py \
  tests/integration/local/test_remote_payload.py \
  tests/integration/local/test_registration.py \
  tests/integration/local/test_beta_activation.py \
  tests/integration/local/test_managed_wolf.py \
  tests/integration/local/deployment/test_preparation_identity.py \
  tests/integration/local/deployment/test_container_admission.py \
  tests/integration/local/deployment/test_transactions.py
```

It collected 276 original identities in 0.31s. Current
`.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q
tests/integration/local/deployment` collected the same 276 in 0.17s.
Comparison by test and parameter identity has no missing or duplicate case.
All 76 original test declarations, complete test bodies, signatures,
parameter/marker decorators and 325 assertion ASTs agree after defining-import,
fixture-constant and literal path normalization. Fixture lifetimes and
executable bodies retain their original behavior. The separate source AST
comparison finds 85 unchanged top-level definitions after moved public names,
constant names and added docstrings are normalized. The two remaining
definitions are the explicit ZIP membership cutover and the beta catalogue
method extracted with the same borrowed journal. Independent review confirms
the original poll deadline, first failure and sole transaction owner.

Before behavior ran, inspected the actual maintained executable helpers,
argv, endpoint models, files, ownership, xattrs and cleanup. Only disposable
files and finite Python helper children ran. The modeled process adapters
reject unknown argv and replace SSH, Docker, curl and systemctl before launch.
Fake unit, proc, wrapper and interpreter files are inspection inputs, not
executed host programs. Actual isolated payload requests write only temporary
owned diagnostics or refuse before effects. The restart helper raises instead
of restarting a service.

Behavioral commands used this prefix:

```sh
env -u GH_TOKEN -u GITHUB_TOKEN -u GH_ENTERPRISE_TOKEN \
  -u GITHUB_ENTERPRISE_TOKEN -u DOCKER_AUTH_CONFIG \
  HOME=/tmp/gow-deployment21.gb6wCfTL/home \
  XDG_CONFIG_HOME=/tmp/gow-deployment21.gb6wCfTL/config \
  DOCKER=/bin/false GOW_TEST_PUBLISH_SUDO=0 \
  .venv/bin/python -B -m pytest -p no:cacheprovider -q
```

The initial selection, `tests/integration/local/deployment
tests/integration/local/test_host_settings.py::test_local_remote_dry_run_needs_no_ssh_or_media
--maxfail=3`, stopped with 206 passes and three failures in 21.25s.
The moved `operation_fixtures.local_size` retained its runtime
`subprocess.CompletedProcess` call but had lost the defining import.
Restoring that original import fixes the cause without changing an assertion,
request or production behavior.

The remaining selection was
`tests/integration/local/deployment/{test_preparation_identity,test_private_boundaries,test_process_capture,test_publication_selection,test_registration,test_registration_client,test_transactions,test_transport}.py
tests/integration/local/test_host_settings.py::test_local_remote_dry_run_needs_no_ssh_or_media
--maxfail=3`. All 71 passed in 0.79s. Together these runs account for all 276
deployment identities and the affected local dry-run caller. An independent
`pgrep -af '[m]anaged_service_fixture.py|[r]emote_activation_fixture.py'`
observation found no remaining fixture child.

#### Unchanged historical settings fixture conflict

The three unchanged
`test_host_settings.py::test_ssh_boundary_never_echoes_untrusted_failure_output`
parameters remain unrun, not passing or repaired. Their modeled runner parses
all stdin as JSON, whereas the maintained transport sends a base64 archive,
newline and JSON request. This is established before this specification, not
merely before ticket 21: the coordinator read the actual 2026-11-24
15:01:41.659 UTC `V44Publication08` test source with that `json.loads(stdin)`
assertion and the actual 2026-12-07 05:38:41.033 UTC
`WolfAuthorizedBetaRestart` transport source with the archive/newline/request
framing. No historical execution result was found or claimed.

Current independent purpose coverage passed in the 71-case round:
`deployment/test_transport.py::test_ssh_transport_keeps_request_private_and_uses_owned_destination`
checks the real framed request and command-line privacy.
`test_ssh_failure_does_not_disclose_untrusted_output` retains all four original
exit, malformed-JSON, refused-response and invalid-result parameters.
`deployment/test_payload.py` supplies actual isolated malformed-request,
private refusal, receipt refusal and metadata-preserving failed-restart proof.
The coordinator explicitly directed preservation without repair or replay.

#### Static gate corrections

The direct owned-path code-line check passed. The first explicit-path hook
round safely fixed 34 import/style findings and formatted the selected files;
Prettier aligned the changed tooling row. Mypy rejected three fixture accesses
to another module's imported `subprocess` attribute. Those patches now use the
original directly imported shared `subprocess` module object, retaining the
same interception rather than adding a re-export. The final nonreturning
dispatch refusal now spells `return fail(...)`, preserving the same exception
while making the extracted `NoReturn` boundary explicit to Ruff.
One annotation-only import and an overlong helper docstring were corrected.
Final affected rechecks, stable explicit hooks, current installed proof and
the mandatory all-files gate remain.

### 2026-12-23 21:26 UTC

Final source and fixture corrections are verified. The 155 affected beta,
managed-service, operation, container, preparation, capture and isolated-payload
cases passed in 20.20s with the same private environment prefix above:

```sh
python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/deployment/{test_activation_backup,test_beta_activity,test_beta_admission,test_beta_client,test_beta_transaction,test_container_admission,test_managed_wolf,test_payload,test_preparation_identity,test_process_capture,test_transactions}.py \
  --maxfail=1
```

Ruff then exposed the additional return as a seventh return. The final branch
raises the same `RemoteError` and message directly, with no suppression,
fallback or effect. The added
`test_transactions.py::test_unknown_operation_preserves_owned_state_without_process_effects`
passed in 0.10s. It reaches that final branch through a prepared owned root and
injected temporary home/config, checking unchanged ownership bytes, no process
calls and no home creation. All 276 original identities remain; final collection
has 277 in 0.18s with exactly this one added regression. Original test bodies,
parameters, markers and assertions remain unchanged.

The stable explicit 61-path hook supplement passed without changes in 33.39s
including that final regression invocation. It covers all 56 owned Python
paths plus `pyproject.toml`, `tests/README.md`, `docs/current/tooling.md`,
`docs/standards/repo-layout.md` and this ticket. Ruff check/format,
whole-project strict mypy, Basedpyright, Prettier and secret scanning pass.
No selected Nix file applies. Direct caps pass all 56 paths; the largest defining
source is managed activation at 401 code lines, ordinary host orchestration 377
and target orchestration 337. The largest path including unchanged import-only
callers is the installed native helper at 420.

#### Current installed artifact

Built and installed the current wheel offline using only cached tools and the
locked host dependencies:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv build --offline --wheel \
  --out-dir /tmp/gow-deployment21.gb6wCfTL/final-wheel
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv venv --python .venv/bin/python \
  /tmp/gow-deployment21.gb6wCfTL/installed-venv
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv pip install --offline --no-deps \
  --python /tmp/gow-deployment21.gb6wCfTL/installed-venv/bin/python \
  /tmp/gow-deployment21.gb6wCfTL/final-wheel/batocera_gow-0.1.0-py3-none-any.whl \
  python-dotenv==1.2.1 tomlkit==0.13.3
```

The terminal-refusal syntax correction required rebuilding those wheel bytes
and reinstalling only `batocera-gow` in this new, not-yet-verified environment
using `uv pip install --offline --no-deps --reinstall-package batocera-gow`.
The first helper invocation correctly refused its mistakenly selected checkout
working directory before workspace allocation. No helper or application fix
was needed. The actual proof then ran from `/tmp`:

```sh
project=/home/mrsharky/dev/dafrenchyman/batocera-gow-full-x86
proof=/tmp/gow-deployment21.gb6wCfTL
"$proof/installed-venv/bin/python" -I -B \
  "$project/tests/integration/local/deployment/installed.py" \
  --project "$project" \
  --installed "$proof/installed-venv/lib/python3.14/site-packages" \
  --wheel "$proof/final-wheel/batocera_gow-0.1.0-py3-none-any.whl" \
  --prior-wheel /tmp/gow-publication20.qtvbga13/final-wheel/batocera_gow-0.1.0-py3-none-any.whl \
  --prior-staging /tmp/gow-host19.faG1Mm/installed-proof \
  --workspace "$proof/installed-proof"
```

It passed in 1.85s on actual Python 3.14.0:

- All 647 Python resource names and bytes match source, wheel and installation.
  Every imported application origin is inside the noneditable installation.
- Actual console and literal-module help, authorization/parser and missing-root
  refusals pass. Local exact-image dry-run succeeds without changing any
  application file. Published preparation dry-run refuses missing committed
  evidence. Host tools and inherited settings/credentials are unavailable;
  no home or credential/config directory is allocated.
- The actual 96-member deployment ZIP executes under `-I -S`, without an
  installed host package. Malformed committed evidence and unsafe-root
  requests preserve generic private-safe JSON refusals before destination
  creation. The archive excludes host registration, publication coordination,
  authentication and settings.
- All 355 legacy and 380 native runtime/compiled/dependency inputs and modes
  still match ticket 19's actual captured ordinary staging. All build,
  development, runtime, builder, common and loaded output/provenance source
  inputs remain identical to ticket 20's wheel. Ticket 19's separate normal/
  readonly snapshot proof and the unchanged 34-input chain to ticket 18's
  actual Python 3.12.8 builder result remain applicable without replaying either.
- All 64 directly enumerated native frame/loader/local-entry inputs are
  unchanged, including the source-membership owner itself. This retains the
  prior 63-input execution-boundary proof and adds that membership-module
  comparison; no fresh native container or live target was used.

These are installed host and local stdlib protocol results, not stock43/44
qualification, registry publication or service activation. Matching normal
image qualification remains unproved and separately owned by26. No image,
Docker/container, Nix, compiler, real SSH, target, production-userdata,
registration, restart, privileged cleanup, Git or hook activation ran.

#### Final inventory and review

Defining source paths:

- `host/deployment/{__init__,cli,evidence,operation,registration,transport}.py`.
- `host/remote_payload/deployment/{__init__,activation,activity,beta_activation,beta_config,beta_observation,beta_template,entrypoint,images,inspection,managed_wolf,operation,process,state}.py`.
- Root `host/remote_payload/launcher.py` and the remote console entry target.

All test destinations remain in the local tier:

- `deployment/{beta_fixtures,boundary_fixtures,conftest,installed,managed_service_fixture,operation_fixtures,registration_fixtures,remote_activation_fixture,service_fixtures}.py`.
- `deployment/{test_activation,test_activation_backup,test_activity,test_beta_activity,test_beta_admission,test_beta_cli,test_beta_client,test_beta_template,test_beta_transaction,test_container_admission,test_delivery_evidence,test_diagnostics,test_managed_wolf,test_payload,test_preparation_identity,test_private_boundaries,test_process_capture,test_publication_selection,test_registration,test_registration_client,test_transactions,test_transport}.py`.
- Import-only callers `test_host_settings.py`,
  `publication/installed.py` and
  `native_executable_fixtures/installed_native_transport.py`.

Removed old `host/{remote,registration}.py`, the six old ordinary target
source paths, five root test owners and the two old root executable paths.
No shim, re-export, mixin, copied mutable state, numbered split, fingerprint
or deferred ordinary over-cap owner remains. The test package marker is
unchanged but included in the complete 56-path cap/hook inventory.
The documentation consumers are `tests/README.md`, `docs/current/tooling.md`,
`docs/standards/repo-layout.md`, `pyproject.toml` and this ticket.

Both independent critical reviews found no source, ownership, security,
privacy, test-preservation or stdlib closure blocker. They reviewed the final
fixture interception and terminal-refusal corrections without running checks.
The historical settings-fixture conflict has the explicit disposition above.
Resume only at the mandatory all-files gate with its finite 900-second bound,
then record the actual final result and Markdown-only handoff checks.

### 2026-12-23 21:30 UTC

Ticket 21 is Done. The final mandatory gate passed unchanged in 138.77s within
its explicit 900-second bound:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never \
  uv run --frozen --no-sync pre-commit run --all-files
```

Ruff check/format, whole-project strict mypy, Prettier, Alejandra, Basedpyright,
Statix, deadnix and secret scanning all pass. The stable explicit 61-path
supplement covers all new files omitted by tracked-only selection. Final
independent observation after the 155-case recheck again found no maintained
fixture child remaining. Both critical reviewers accepted the final direct
refusal and original shared-module process interception without running checks.

The current wheel is
`/tmp/gow-deployment21.gb6wCfTL/final-wheel/batocera_gow-0.1.0-py3-none-any.whl`;
its sibling `installed-venv` is the observed noneditable environment.
The maintained `deployment/installed.py` records the reproducible actual
resource, CLI, isolated ZIP and unchanged-input comparisons. No host or old
image result is claimed as current stock43/44 qualification.

Ticket 22 receives the actual output/evidence consumers at
`deployment/evidence.py` and `deployment/operation.py`, borrowing
`output_retention.evidence_directory` and the defining
`publication.records::{read_json,selected_output,atomic_json}` interfaces.
Ticket 23 retains the complete unchanged `host/parent_input_remote.py`
qualification driver. Its checked resource membership remains declared by
`native/transport/sources.py::HOST_SOURCE_NAMES` and consumed by
`deployment/transport.py::payload_archive`; future driver moves must migrate
those actual resources without combining native dispatch and ordinary ZIP
delivery. No ordinary deployment over-cap is deferred to 24.

The three historical settings privacy parameters remain explicitly unrun and
unchanged for their proven pre-spec framing conflict. The separately known
fresh-pin, health-index and ticket 18 stale fixture failures remain untouched
and unrun here. This final record changes Markdown only; ticket-only Prettier
and secret scanning supply its final handoff checks without rerunning the
completed all-files gate.
