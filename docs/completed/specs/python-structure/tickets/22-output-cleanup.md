# 22: Build-output lifecycle and manual cleanup

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Separate output promotion, reference observation and guarded retention; preserve the documented `batocera_gow.host.cleanup` command and existing build, native and manual callers. Use `test_output_cleanup.py`, `test_output_references.py`, `test_manual_cleanup.py` and `test_cleanup_images.py` with disposable owned state.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: OutputLifecycle. Complete promotion/reference/retention/manual-cleanup ownership, actual callers and fixture paths, original preservation, all owned caps, current 668-resource noneditable proof, fresh checked boundaries, newly authorized Python3.12.8 import/record proof, independent reviews and stable explicit/all-files gates are observed below. No prerequisite, separate condition, missing implementation input or ticket22 action remains. Both builder container grants are consumed.

Bounded work: complete output promotion, interrupted reconciliation, reference observation, guarded payload/image retirement and manual cleanup, including every owned oversized source/test/helper in its existing tier. Preserve both protected selections, truthful availability, exact ownership/non-use/reference guards, refusal on incomplete visibility, original failures/deadlines and single mutation/cleanup lifetimes. Keep the documented `batocera_gow.host.cleanup` module as its actual defining CLI assembly, not a compatibility re-export. Migrate all actual build/native/publication/deployment/builder consumers, commands, bundles, fixtures and maintained selectors without shims, mixins, copied state, fingerprints or an unexplained over-cap remainder for 24.

Verification and resources: only inspected disposable owned files/processes, modeled proc/sys views and maintained Docker/sudo protocol models are permitted. Never preview/apply against real build output or the user's Docker resources. Exactly one additional cached-builder import/CLI/shared-record scenario was explicitly authorized, audited, executed and independently absent as recorded below. Both18's prior grant and22's additional grant are consumed. No further container, image/build/pull/load/save/removal, production deletion, real media/userdata/device, registry/target/service/system/Git/hook activation or privileged cleanup is authorized. The current installed command, all resources, retained runtime inputs and changed checked boundaries have actual proof. Normal stock43/44 qualification remains26.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Promotion and interrupted reconciliation preserve both protected selections and truthful availability.
- [x] The documented `batocera_gow.host.cleanup` command still previews without writes. Apply preserves existing reference, ownership and non-use guards, including refusal on incomplete visibility.

## Blocked by

None

## Progress

### 2026-12-23 21:52 UTC

The defining output cutover is implemented. `host/output/records.py` owns
the existing durable JSON/evidence interfaces used by builder, publication
and deployment. Read-only selections, promotion and interrupted reconciliation,
payload admission/inventory, reference visibility and image history each have
defining owners. `retention.py` retains the original build lock, intent,
exact removal, fresh absence reconciliation and outcome publication lifetime.
`images.py` retains the separate single image retirement operation. The root
`host/cleanup.py` remains the actual typed parser and CLI assembly.

The four original output/manual/image test owners and their subprocess helpers
now live under `tests/integration/local/{output,cleanup}/`. Build, native,
publication, deployment and builder imports, exact monkeypatch bindings,
checked namespaces, source membership and executable fixture paths migrate
with their defining owners. The language-server reference request failed with
the existing `this._token.cancel` error. AST imports and literal resource/argv
consumers supplied the inventory without a retry.

Before execution, inspected the selected private filesystem/proc/sys models,
actual maintained child argv, Docker/sudo transcript executables, target
callbacks, descriptor lifetimes and cleanup. The sudo model never changes
privilege. Real actor cases expose only their selected child/current process.
The collection-reconciliation image fixture exits its workflow retention
before any external observation. No fixture can fall through to Docker, SSH,
a compiler or production cleanup.

Both commands used `env -u GH_TOKEN -u GITHUB_TOKEN -u GH_ENTERPRISE_TOKEN
-u GITHUB_ENTERPRISE_TOKEN -u DOCKER_AUTH_CONFIG DOCKER=/bin/false
GOW_TEST_PUBLISH_SUDO=0 .venv/bin/python -B -m pytest -p no:cacheprovider -q`:

- `tests/integration/local/output tests/integration/local/cleanup --maxfail=3`
  passed all 208 cases in 20.81 seconds.
- `tests/integration/local/build/{test_promotion,test_failure_recovery,test_evidence_ownership,test_artifact_retention,test_selection_identity}.py
tests/integration/local/native/delivery/test_preflight.py
tests/integration/local/native/retention/{test_references,test_process_visibility}.py
--maxfail=3` passed all 104 cases in 83.18 seconds.

Independent source review caught an incorrect defining import and a renamed
availability function shadowed by its original local result. Both were
corrected before the passing behavioral runs. Independent boundary review
found no reference, privacy, deadline, isolated-helper or fixture-safety blocker.
The first explicit hook run safely fixed imports and formatting; subsequent
typing corrections preserve actual observation bindings rather than adding
re-exports. The direct cap found the expanded checked loader at 515 code lines.
Its fixed local source reading now has a defining `local_sources.py` owner,
still executed source-relative under the same isolated local loader.

The user explicitly answered `builder22_import_proof=allow_one_bounded_container`.
This permits one exact cached-builder, pull-never, networkless container with
only the final wheel and maintained helper mounted read-only, no host output
mount, private scratch, contained deadlines and creation-ID/nonce-pinned
failure cleanup. Scope is actual Python 3.12.8 imports, CLI help/pre-effect
refusals and tiny durable JSON create/update/read/symlink-refusal behavior.
No disk/archive, guestfs, compiler, build/load/save/removal, network or target
operation is included. The earlier ticket18 grant remains consumed.
No ticket22 container has run. Final helper/command audit is still required;
the proposed command must explicitly set `TMPDIR=/tmp` because the cached
builder otherwise inherits the read-only `/work/tmp`.

Resume at stable explicit checks, focused final binding/loader rechecks,
original AST/collection preservation, current offline noneditable command,
resource/staging/checked-boundary proof and the final mandatory all-files gate.
Run the newly granted builder scenario only after the coordinator's exact
settled-helper/command audit. Unchanged archive/admission algorithms and
runtime staging retain their prior evidence only against actual unchanged
inputs. Normal stock43/44 qualification remains ticket26's unproved boundary.

### 2026-12-23 21:59 UTC

Final focused behavior, preservation and installed proof pass. Both independent
reviewers re-reviewed the corrected source, concrete CLI Namespace, native
workflow imports and fixed local-source reader. Neither reports a remaining
correctness, safety, lifecycle, privacy, fixture or dependency blocker.

The final affected recheck used the earlier sanitized environment, additionally
unset `BUILD_FIXTURE_ESCAPE_LOAD`, and added an independently owned tmpfs
`--basetemp`. These selections passed all 64 cases in 9.80 seconds:

```text
tests/integration/local/cleanup/test_manual.py
tests/integration/local/build/test_promotion.py::test_postpromotion_write_failure_reports_usable_selection
tests/integration/local/native/delivery/test_preflight.py
tests/integration/local/native/delivery/test_checked_source.py::test_checked_native_payload_keeps_standalone_read_only_protocol
tests/integration/local/native/delivery/test_checked_source.py::test_large_checked_source_uses_stdin_for_control_and_provider_children
tests/integration/local/native/retention/test_absence.py
tests/integration/local/native/retention/test_snapshots.py::test_native_snapshot_retirement_refuses_live_aliases_unknown_or_new_consumers
tests/integration/local/publication/test_receipts.py
tests/integration/local/development/test_retirement.py
```

The tests retained their original real children, byte framing, original failure,
fresh non-use and cleanup assertions. Initial removal of the private pytest
tree refused the deliberately readonly snapshot directories. Restoring owner
write permission only inside that exact disposable tree allowed its removal
without sudo. No application permission or fixture input changed.

#### Original preservation

An independent offline environment installed ticket21's actual wheel and
pytest9.1.1. It collected private copies of all four original test modules
without executing their bodies. The original fixture import closure was
provided with its original defining imports, not aliases or production shims.
The explicit original collection command was:

```sh
python -B -m pytest -p no:cacheprovider --strict-markers \
  --import-mode=importlib --collect-only -q -c /dev/null \
  tests/integration/local/test_output_cleanup.py \
  tests/integration/local/test_output_references.py \
  tests/integration/local/test_manual_cleanup.py \
  tests/integration/local/test_cleanup_images.py
```

Original collection produced208 identities in1.18 seconds. Current
`.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q
tests/integration/local/output tests/integration/local/cleanup` produced
the same208 in0.54 seconds. Comparison by test/parameter identity has no missing
or duplicate case. Direct AST comparison preserves all84 original complete
test bodies, signatures, parameter/marker decorators and298 assertion
expressions. All21 original helper/class declarations also agree after
defining-owner, moved fixture-path and equivalent receiver normalization.
The manual wrapper's source-relative parent depth changes with its file move.

#### Current noneditable artifact

The current wheel was built and installed offline using cached tools and only
the locked host dependencies:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv build --offline --wheel \
  --out-dir /tmp/gow-output22.RuNwqb5f/final-wheel
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv venv --python .venv/bin/python \
  /tmp/gow-output22.RuNwqb5f/installed-venv
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv pip install --offline --no-deps \
  --python /tmp/gow-output22.RuNwqb5f/installed-venv/bin/python \
  /tmp/gow-output22.RuNwqb5f/final-wheel/batocera_gow-0.1.0-py3-none-any.whl \
  python-dotenv==1.2.1 tomlkit==0.13.3
```

From `/tmp`, that interpreter's `python -I -B` ran the maintained
`tests/integration/local/output/installed.py` with explicit `--project`,
`--installed`, `--wheel`, ticket21's `--prior-wheel`, ticket19's actual
`--prior-staging` and an empty private `--workspace`. It passed in2.14 seconds
on Python3.14.0:

- All668 package Python resource names/bytes match source, wheel and installed
  files. Every loaded application origin is inside the noneditable installation.
- The actual public cleanup module passes help, a no-write build-output preview
  and an unauthorized SSH apply refusal. Preview preserves exact fixture bytes,
  inode, mode, ownership and modification metadata, including directory metadata.
  Home and credential/config directories remain absent. Native console selection
  remains read-only.
- The actual updated104-member deployment ZIP executes under `-I -S -B`,
  without installed-package imports. It refuses malformed committed evidence
  before destination creation. Its output namespace contains only the checked
  reference/target owners, not host retention or image retirement coordinators.
- Every355 legacy and380 native runtime/compiled/dependency input and mode
  matches ticket19's captured inputs. The actual staging, snapshot and runtime
  implementations remain unchanged, so their separate ordinary staging,
  readonly snapshot, fixed-launcher and exclusion proof remains applicable.

The current installed `native_executable_fixtures/installed_native_transport.py`
then passed in2.50 seconds from `/tmp`. Installed origins, the real SSH
checked-source frame, the fixed source-relative local reader, both isolated
local refusal modes, standalone deployment archive, native console/help and
no-write cleanup preview all pass on the new wheel. These fresh results cover
the changed checked sources and membership rather than relabeling21's old
64-input comparison.

#### Newly authorized Python3.12.8 proof

After the coordinator audited the final helper and command, exactly one
newly granted container ran. The full executed command is retained below.
The only mounts are the current wheel and maintained helper, both read-only.
There is no host output mount or source overlay.

```sh
#!/usr/bin/env bash
set -u
project=/home/mrsharky/dev/dafrenchyman/batocera-gow-full-x86
proof=/tmp/gow-output22.RuNwqb5f
cidfile="$proof/created-container.id"
nonce=OutputLifecycle-RuNwqb5f
if [ -e "$cidfile" ]; then
  printf '%s\n' 'Refusing a preexisting creation record' >&2
  exit 2
fi
timeout --signal=TERM --kill-after=5 75 sudo -n docker run \
  --rm --pull=never --network=none --read-only \
  --tmpfs /tmp:rw,mode=1777,size=256m --stop-timeout 5 \
  --env TMPDIR=/tmp --env UV_OFFLINE=1 --env UV_PYTHON_DOWNLOADS=never \
  --name gow-output22-runwqb5f-records \
  --label "io.gow.output22-proof=$nonce" --cidfile "$cidfile" \
  --mount "type=bind,src=$proof/final-wheel/batocera_gow-0.1.0-py3-none-any.whl,dst=/inputs/batocera_gow-0.1.0-py3-none-any.whl,readonly" \
  --mount "type=bind,src=$project/tests/integration/builder/output_records.py,dst=/inputs/output_records.py,readonly" \
  --entrypoint /bin/sh \
  sha256:4171acecca20a587c5ac0f5178a59e019c24b0ea648c7a3baca073626faa30fc \
  -eu -c 'mkdir /tmp/proof
  timeout --signal=TERM --kill-after=3 60 /bin/sh -eu -c '\''
  uv pip install --offline --no-deps --no-cache \
    --python /opt/batocera-gow-tests/bin/python --target /tmp/current-wheel \
    /inputs/batocera_gow-0.1.0-py3-none-any.whl
  /opt/batocera-gow-tests/bin/python -I -B /inputs/output_records.py \
    --installed /tmp/current-wheel --workspace /tmp/proof --python-version 3.12.8
  '\'''
result=$?
if [ "$result" -ne 0 ] && [ -s "$cidfile" ]; then
  created=$(<"$cidfile")
  if [[ "$created" =~ ^[0-9a-f]{64}$ ]]; then
    binding=$(timeout 10 sudo -n docker container inspect \
      --format '{{.Id}} {{ index .Config.Labels "io.gow.output22-proof" }}' \
      "$created" 2>/dev/null) || binding=
    if [ "$binding" = "$created $nonce" ]; then
      timeout 10 sudo -n docker container stop --time 5 "$created"
      timeout 10 sudo -n docker container rm "$created"
    fi
  fi
fi
if [ -f "$cidfile" ]; then
  rm -- "$cidfile"
fi
exit "$result"
```

The outer tool deadline was120 seconds. The command returned0. Offline uv
installed exactly the current noneditable wheel into container-private scratch.
Actual Python3.12.8 imported32 project modules, all originating in that target.
The actual stock and inventory CLI help/required-input refusals and tiny JSON
create/update/read,0600 mode, atomic inode replacement, symlink refusal and
unchanged operator bytes passed. The original atomic owner performs its real
file and directory fsyncs. No reference scanner is loaded by the builder's
new focused record import.

`--rm` removed the owned container and its tmpfs. A separate bounded exact-name
`docker container inspect` returned1 with `No such container`. Failure cleanup
was not needed. The new grant is consumed; no second container is authorized.
No image build/pull/load/save/removal, disk/archive fixture, guestfs, compiler,
external network or target operation ran.

Direct comparison with21's actual wheel finds28 builder/common resources
unchanged. The sole changed builder module is `additions/commands.py`; its full
AST agrees after the defining record-import path is normalized. This preserves
18's unchanged archive/admission evidence while the fresh3.12.8 scenario proves
the changed installed import/shared-record boundary. Host results are not used
as a substitute.

#### Caps and final gates

The direct checker passes all96 defining, helper and actual caller paths,
including new files. The largest is the import-only normal build owner at484
code lines. Defining output maxima are target observation403, image
retirement354 and payload retention341. No owned over-cap remainder is
deferred to24.

The stable explicit100-path supplement passed unchanged in42.07 seconds.
It includes all96 Python paths and the testing guide, tooling/layout documents
and this ticket. Ruff check/format, whole-project strict mypy, Basedpyright,
Prettier and secret scanning pass; no selected Nix file applies. Final literal
consumer inventory finds no maintained old output/cleanup source or test path.
Resume at the mandatory finite900-second all-files gate, then final ticket-only
Markdown checks and Done recording. Matching normal stock43/44 qualification
remains separately owned by26, unproved and unauthorized here.

### 2026-12-23 22:03 UTC

Ticket22 is Done. The final mandatory command passed unchanged in143.33 seconds,
within its explicit900-second bound:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never \
  uv run --frozen --no-sync pre-commit run --all-files
```

Ruff check/format, whole-project strict mypy, Prettier, Alejandra, Basedpyright,
Statix, deadnix and secret scanning all pass. The stable explicit supplement
covers every new path omitted by tracked-only selection. The final record is
Markdown-only, so the current668-resource wheel, completed installed/builder
proof, original preservation and executable evidence remain valid.

The separately inspected existing large-source/image-stream boundary case
`native/delivery/test_checked_source.py::test_large_checked_source_frame_preserves_actual_image_stream_boundaries`
also passed in0.74 seconds. It used only the maintained Docker transcript,
selected tiny archive, original owned target state and settled real Python
children, not Docker image operations. Source framing, exact producer/receiver
bytes, metadata, identity, EOF and original process exits agree. Its private
tmpfs tree was removed after settlement.

#### Final inventory and interfaces

The complete96-path Python cap/static inventory is:

- `src/batocera_gow/builder/additions/commands.py`
- `src/batocera_gow/host/build/{operation,stock,toolchain,verification}.py`
- `src/batocera_gow/host/{cleanup,qualification,qualify}.py`
- `src/batocera_gow/host/deployment/{evidence,transport}.py`
- `src/batocera_gow/host/native/{cli_configuration,cli_execution}.py`
- `src/batocera_gow/host/native/preparation/{contracts,opening}.py`
- `src/batocera_gow/host/native/recovery/staging.py`
- `src/batocera_gow/host/native/retention/{observation,operation,workflow}.py`
- `src/batocera_gow/host/native/transport/{loader,local_sources,sources}.py`
- `src/batocera_gow/host/output/{__init__,descriptor_pins,docker_endpoint,errors,image_endpoints,image_inventory,image_origins,image_target,images,local_references,manual,mounts,output_references,payload_contracts,payload_records,payloads,promotion,records,reference_matches,references,retention,retention_matches,selections,visibility,workflow}.py`
- `src/batocera_gow/host/publication/{admission,records}.py`
- `src/batocera_gow/host/publication/ghcr/checkpoint.py`
- `src/batocera_gow/host/remote_payload/native/cleanup.py`
- `src/batocera_gow/host/remote_payload/native/retention/{observer,references}.py`
- `tests/integration/builder/output_records.py`
- `tests/integration/local/build/{conftest,lifecycle_fixtures,selection,test_artifact_retention,test_dependency_producer,test_evidence_ownership,test_failure_recovery,test_promotion,test_selection_identity}.py`
- `tests/integration/local/cleanup/{__init__,image_fixtures,image_history_fixtures,manual_fixtures,test_image_history,test_image_publication,test_image_retirement,test_image_target,test_manual}.py`
- `tests/integration/local/deployment/installed.py`
- `tests/integration/local/development/retirement_fixtures.py`
- `tests/integration/local/native/delivery/{target_fixtures,test_preflight}.py`
- `tests/integration/local/native/recovery/test_staging.py`
- `tests/integration/local/native/retention/{allocation_fixtures,installed_retention,test_absence,test_process_visibility,test_references,test_snapshots}.py`
- `tests/integration/local/native/retention/executable_fixtures/native_retention_refusal.py`
- `tests/integration/local/native_executable_fixtures/installed_saved_reports.py`
- `tests/integration/local/output/{__init__,installed,output_reference_fixture,reference_fixtures,retention_fixtures,test_promotion,test_reference_visibility,test_references,test_retention_references,test_retirement,test_standalone_retirement}.py`
- `tests/integration/local/publication/installed.py`

Also updated `tests/README.md`, `docs/current/tooling.md`,
`docs/standards/repo-layout.md` and this ticket. Removed the old root
`host/{output_retention,output_references,cleanup_images,cleanup_target,cleanup_errors}.py`
and root local test/fixture paths
`{test_output_cleanup,test_output_references,test_manual_cleanup,test_cleanup_images,output_reference_fixture}.py`.
The documented root cleanup module and wrapper remain real entry points.
There are no old-path shims, re-exports, mixins, copied mutable lifecycle state,
fingerprints, alternate record conventions or owned over-cap leftovers.

Ticket23 receives the actual defining interfaces:

- `output.records::{atomic_record,read_record,evidence_directory}` for durable
  compact JSON and explicit contained evidence selection. Builder additions,
  publication and deployment already import this owner directly.
- `output.retention::OutputRetention` for the existing output lock and guarded
  retirement. Its `promotion` collaborator is the defining
  `output.promotion::OutputPromotion`; `selections` is the read-only
  `output.selections::OutputSelections`. Both protected roles and pending
  originals remain visible without adopting staged pointers.
- `output.references::ReferenceScanner` for complete bounded non-use discovery,
  with the exact isolated helper in `output/output_references.py`.
- `output.workflow::WorkflowCleanup` for admitted selected-build preflight,
  and `output.images::ImageCleanup` for the separate exact-image operation.
- Root `host.cleanup::{Arguments,parse_arguments,main}` remains the documented
  manual CLI, with category policy at `output.manual` and target effects at
  `output.image_target`.

The current wheel is
`/tmp/gow-output22.RuNwqb5f/final-wheel/batocera_gow-0.1.0-py3-none-any.whl`;
its sibling `installed-venv` is the noneditable proof environment. The
new3.12.8 container grant is consumed and the exact owned container is absent.
No production output, userdata, Docker image or unrelated container was removed.
No application-image build, compiler, registry, target, service, Git or hook activation occurred.
Other tickets' recorded prerequisite conflicts, optional skips and known
pre-spec failures were neither repaired nor relabeled. Normal43/44 qualification
remains26's separate unproved and unauthorized boundary. No ticket22 action or
required input remains missing. Ticket-only Markdown checks follow this note.
