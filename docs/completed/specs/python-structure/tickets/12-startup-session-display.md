# 12: Startup, state, session and display

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use 11’s production operations to split `runtime.py`, startup and LabWC session responsibilities from CLI assembly, and group production display timing and resolution. Use relevant `test_runtime_startup.py`, `test_runtime_boundaries.py`, `test_runtime_state_contracts.py`, LabWC and resolution fixtures. Keep staged entrypoint paths and update their module targets.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: RuntimeStartup. The complete defining-owner and caller cutover, preserved collection/assertion/tier contracts, focused behavior, current installed-wheel proof, owned caps, independent review and stable final gates are observed. No ticket 12 blocker or resume action remains. Normal matching stock images remain the separately authorized ticket 26 boundary, not a qualification claim for this source.

Bounded work: separate production startup/state/reentry, legacy and LabWC session supervision, privilege/environment handoff and display timing/resolution from CLI assembly. Keep one owner of each mutable session, process group, userdata/lock and teardown lifetime. Preserve image/release selection, original errors/deadlines and fixed installed commands; migrate module targets, resources, staging, literal child argv, producer validators and test bindings without shims. Cap each resulting owner and directly owned test/helper at 500 code lines; later input/probe owners remain only their approved responsibilities, not unexplained production remainders.

Verification: compare original collection identities and assertions; inspect and run focused existing startup/state/reentry/refusal, environment/privilege, session/process settlement and display/resolution fixtures plus actual callers. Use current noneditable installed launch/import/refusal proof outside the checkout where affected. Existing 350-resource wheel proof applies only to unchanged inputs; changed baked runtime still requires final ticket 26's matching normal stock images. Ordinary private process fixtures are not system activation, but inspect all endpoints and cleanup first. Only the exact root-fixture grants in 05 and 11 retain their specified identities/effects; no new root scenario, real device, Docker/image/build/transfer, network/registry, live target, production state, Git or hook activation is authorized. Direct caps, explicit new paths, review and stable mandatory all-files verification follow settled edits.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Legacy and LabWC startup preserve release selection, privilege and environment setup, state reentry, supervision and owned teardown.
- [x] Resolution and timing keep their existing application and refusal behavior. Fixed startup commands still target the correct implementations.

## Blocked by

- [11: Production operations shared with diagnostics](11-runtime-shared-operations.md)

## Progress

### 2026-12-22 18:22 UTC

The pre-code review recovered the full Ready contract, ticket 11's defining
production operations and ticket 07's repaired inspection fixture registration.
The checked-source loaders and recursive staging interface remain independent
inputs; builder assembly and host staging decomposition still belong to 18/19.
Current source and test text is retained for exact AST comparisons. LSP references
cover the state, legacy/frontend, identity, startup handoff and native-client
exports; the server offers no extraction action.

The cutover gives startup CLI, root handoff, userdata transaction, identity,
legacy supervision and native-client admission separate defining session owners.
The existing native frontend remains the owner of its children. Independent
LabWC environment/rules/privilege operations and display resolution/timing owners
are reviewed in parallel, with this ticket's owner integrating shared callers.
No copied state, alternate finalizer or changed deadline is planned. State
population keeps its marker-last transaction and descriptor walk intact.
LabWC's root resources, compositor and final input retain one supervision owner.

Existing tests are the approved preservation seams, not a feature change.
Verification will compare collection identities, decorators and all assertions;
exercise focused confined state/reentry/refusal, real owned-child/EOF/cleanup,
private environment/privilege and resolution/timing boundaries; then check a
current offline noneditable wheel outside the checkout and actual recursive
resource bytes. Test-only subprocess programs and fixture bindings move with
their consumers. Direct owned caps, explicit added-path hooks, independent
correctness/security/test review and the stable finite 900-second all-files gate
follow the coherent cutover. Normal matching stock images remain ticket 26's
separately authorized boundary. No image or live operation is authorized here.

### 2026-12-22 18:55 UTC

The startup/state/session/display cutover is complete. `session/cli.py` assembles
commands; `startup.py` retains complete backend selection; `entrypoint.py` owns
root preparation, original inode-bound transients and privilege handoff.
`state.py` retains the marker-last userdata transaction and no-follow generated
database walk. Identity, environment/cache preparation, legacy session,
legacy frontend and native-client admission have defining owners. The existing
native frontend still owns its normal command and optional observer.

LabWC environment, rules, privilege/service preparation and exact compositor/
primary-child admission now borrow the single `NativeSession` owner. Its
original children, admission deadline and ordered teardown remain together.
Production display owns immutable producer modes, resolution application,
session timing and timing-default installation. Diagnostic resolution commands,
collection, retained validation and preparation have separate bounded owners.
Normal startup still checks configuration prerequisites, not diagnostic behavior.

All nine old internal runtime modules below are absent, with no shim or
re-export. Fixed `/opt/gow-full-x86` command names and producer/validator argv
remain unchanged. The four changed launcher targets select the defining
session/display or diagnostic-resolution modules. System diagnostics import
state, identity and environment operations directly, not the runtime CLI.

#### Preservation and focused results

The actual retained ticket 11 wheel contains 350 Python resources, each exactly
matching the captured pre-12 source bytes. Original affected test text was
collected against that noneditable package in an ordinary private workspace
outside the checkout. The baseline contains 417 cases. Final collection also
contains 417, with identical function/parameter identities, multiplicities and
tiers: 182 local integration, 201 unit and 34 packaged-runtime cases.
AST comparison retains all 324 original test signatures, decorators and
parameter/marker contracts, and all 1,925 original test/helper assertions.
Only defining-owner names, moved resource references and the concrete
`self.fixture` receiver changed. The new installed helper adds 24 assertions.
Thirty-eight runtime executable declarations have identical normalized bodies;
the remaining entrypoint declaration differs only in its deferred import target.

Commands below use `.venv/bin/python -B -m pytest -p no:cacheprovider`, without
coverage. The first coherent behavior command was:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/runtime/session \
  tests/integration/local/runtime/input/test_legacy_hotkeys.py \
  tests/integration/local/runtime/diagnostics/test_keyboard_admission.py \
  tests/integration/local/runtime/diagnostics/test_keyboard_control.py \
  tests/integration/local/runtime/display/test_resolution_contract.py \
  tests/unit/runtime/session tests/unit/runtime/display \
  -k 'not private_udev_tree_validates_owned_endpoints_without_repair'
```

It passed 378 cases, skipped one unavailable host-ALSA prerequisite and
deselected the four unchanged privileged udev parameters in 26.03 seconds.
This command records its then-current paths, not a maintained selector.
The ALSA case subsequently passed alone in 0.07 seconds using the existing
`pactl` dependency closure's `alsa-lib-1.2.13`, with explicit
`GOW_TEST_LIBASOUND` and `GOW_TEST_ALSA_CONFIG`. It evaluates configuration
without opening an audio device.

The final dependency cut moved the unchanged loader-cache operation from
entrypoint into environment preparation. Its affected confined startup,
privilege handoff, isolated preparation and staging/snapshot checks passed
29 cases in 0.94 seconds:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/runtime/session/test_entrypoint.py \
  tests/integration/local/runtime/session/test_labwc_privilege.py \
  tests/integration/local/runtime/display/test_installed_preparation.py \
  tests/integration/local/test_build_boundaries.py::test_runtime_staging_replaces_stale_output_and_excludes_host_code \
  tests/integration/local/development/test_snapshots.py::test_snapshot_is_fresh_frozen_complete_and_preserves_mixed_image_assets
```

Final tier review caught unit LabWC privilege and keyboard cases temporarily
placed under local integration, which would also have lost the packaged
runner's original recursive unit selection. Supported LSP file moves restored
those families and children under `tests/unit/runtime/{session,diagnostics}`.
Their first collection exposed a stale helper import. Review also caught the
shallower process-fixture path. Both extraction defects were corrected without
changing an assertion or prerequisite. The settled current paths passed
47 cases in 2.32 seconds:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/unit/runtime/session/test_labwc_privilege.py \
  tests/unit/runtime/diagnostics
.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q \
  tests/integration/local/runtime/session \
  tests/integration/local/runtime/input/test_legacy_hotkeys.py \
  tests/integration/local/runtime/display/test_resolution_contract.py \
  tests/integration/local/runtime/display/test_installed_preparation.py \
  tests/unit/runtime/session tests/unit/runtime/diagnostics \
  tests/unit/runtime/display tests/integration/runtime/userdata \
  tests/integration/runtime/session
```

The final collection took 0.42 seconds and supplies the 417-case/tier comparison
above. The packaged runner now selects its two concrete fixture directories and
the exact original local `TestRuntimeValues`, `TestProcessOwnership` and
partial-session-setup nodes. It still selects the unit tree recursively.
Packaged guards precede every mount, account or process allocation. No packaged
container case ran here.

Only affected, identical previously authorized root scenarios were repeated.
After inspecting their actual temporary trees, synthetic device boundaries,
numeric-UID peers and cleanup, these three ticket 11 nodes plus the two ordinary
private-bus cases passed five cases in 14.93 seconds:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  'tests/integration/local/native/transport/test_receiver_admission.py::test_receiver_starts_before_seed_and_rechecks_each_real_grant[43]' \
  'tests/integration/local/native/transport/test_receiver_lifecycle.py::test_public_receiver_completes_exact_eight_with_owned_kernel_boundary_lifetimes[complete]' \
  tests/integration/local/native/transport/test_receiver_lifecycle.py::test_legacy_root_and_consumers_cross_strict_host_boundary \
  tests/integration/local/runtime/input/test_bus.py
```

Only the maintained `transport_startup 43`, `transport_lifecycle complete` and
`transport_lifecycle legacy-no-session` helpers received `sudo -n`, with their
original 45-second bounds and private `/run` trees. Exact grant/readiness,
all eight phases, the intended strict-host terminal refusal, independent child/
FD cleanup and foreign-input preservation passed. The private bus uses its
explicit Unix-only configuration without service directories and reaps its
owned daemon. No system daemon or endpoint was selected.

The changed producer import also affected the existing seed consumer. Only
ticket 05's exact five legacy-seed parameters ran, passing in 1.09 seconds:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/native/operations/test_seed_publication.py::test_legacy_transport_seed_binds_supervisor_command_and_packaged_init
```

Their identities remain `success`, `host-command`, `changed-config-command`,
`reader-command` and `wrong-selection`. Root effects stayed with the same
private seed/state files, idle child and pinned cleanup. No broader privileged
selection ran. The four udev parameters `safe`, `existing-control`,
`unsafe-data` and `symlink-data` retain their original prerequisites and remain
unrun. The known direct producer test with the pre-spec missing health snapshot
was neither replayed nor amended. The unchanged 175 inspection outcomes and
unchanged authenticated X11 owner/protocol proof were not needlessly replayed.

#### Current installed and resource proof

A fresh offline noneditable final wheel and ordinary Python 3.14.0 environment
outside the checkout passed the maintained installed operations helper and new
session launcher/refusal helper. The latter loads actual installed defining
owners without diagnostics, rejects old internal module names, executes
byte-identical launcher copies, checks debug-off/on startup refusal, keeps
invalid debug values private and verifies the resolution adapter's exact
missing-mode/configuration receipt without backend calls.

Two proof-command errors remain recorded, not relabeled passes. The first
operations invocation supplied an already-created workspace; the helper
correctly refused its exclusive allocation. The first new session helper
incorrectly expected resolution `--help`, which is not an adapter help role.
The corrected helper uses supported `--json`, an explicitly private receipt
directory and absent mode authority, asserting return 2 and the original
configuration refusal. No original test expectation changed.

The final successful commands were:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv build --offline --wheel --out-dir "$PROOF/final-wheel"
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv pip install --offline --no-deps --reinstall-package batocera-gow --python "$PROOF/current-venv/bin/python" "$PROOF/final-wheel/batocera_gow-0.1.0-py3-none-any.whl"
"$PROOF/current-venv/bin/python" -I -B "$ROOT/tests/integration/local/runtime/input/installed_operations.py" --installed-site-packages "$SITE" --workspace "$PROOF/final-operations"
"$PROOF/current-venv/bin/python" -I -B "$ROOT/tests/integration/local/runtime/session/installed_session.py" --installed "$SITE" --assets "$ROOT/build-assets/runtime" --workspace "$PROOF/final-session"
"$PROOF/current-venv/bin/batocera-gow-native" list all
"$PROOF/current-venv/bin/batocera-gow-native" --help
"$PROOF/current-venv/bin/python" -I -B -m batocera_gow.host.cleanup --help
```

`$ROOT` is the checkout, `$PROOF` an ordinary private outside workspace, and
`$SITE` that environment's installed site-packages. Installed commands ran with
the outside workspace as cwd. Both helpers and all three read-only command
invocations passed; the aggregate took 2.30 seconds.

Exact membership and direct bytes match all 370 current source, wheel and
installed Python resources. Relative to 11's actual 350-resource wheel, 319
common resources are unchanged, 22 changed, 29 were added and nine removed.
All 53 actual checked-source inputs remain byte-identical, so their existing
loader/frame/deployment proof is reused, not replayed. The actual single
recursive manifest has 146 legacy and 171 native entries, includes all 29 new
runtime resources and unchanged fixed launcher names, and stages no host package.
No project/runtime/source hash was introduced.

These are current host installed and local fixture results, not either stock
interpreter's image acceptance. Per the user's boundary, ticket 26 owns normal
matching 43/44 images after the coherent candidate. No image build, Docker,
network/registry, target, real device, production userdata, service activation,
Git mutation or hook installation occurred.

#### Exact implementation inventory and caps

These Bash brace groups enumerate the exact 108 defining-owner/test/helper
paths. Every one passes the direct 500-code-line checker; the maximum is
495 in `session/labwc.py`. The direct checker also passes all 151 bounded
affected paths, including existing small callers and the installed helper.
The initial diagnostic-resolution test had 501 code lines; its independently
meaningful isolated-launcher case now has its own owner, without compressed
formatting or weakened assertions.

```bash
owned=(
  src/batocera_gow/runtime/diagnostics/system/__init__.py
  src/batocera_gow/runtime/diagnostics/system/resolution/{__init__,collection,commands,evidence,native_validation,preparation,validation}.py
  src/batocera_gow/runtime/display/{producer,resolution_adapter,session_timing,timing_default}.py
  src/batocera_gow/runtime/input/legacy_hotkeys.py
  src/batocera_gow/runtime/session/{cli,configuration,entrypoint,environment,frontend,identity,labwc,labwc_environment,labwc_processes,labwc_rules,labwc_services,legacy,legacy_frontend,native_client,process,startup,state}.py
  tests/integration/local/runtime/display/{resolution_fixtures,test_installed_preparation,test_resolution_contract}.py
  tests/integration/local/runtime/input/{broker_fixtures,test_legacy_hotkeys}.py
  tests/integration/local/runtime/input/executable_fixtures/{__init__,legacy_hotkeys}.py
  tests/integration/local/runtime/session/{conftest,environment_fixtures,executables,installed_session,legacy_fixtures,native_client_fixtures,native_display_fixtures,process_fixtures,startup_fixtures,state_fixtures,test_connections,test_entrypoint,test_environment,test_frontend,test_frontend_flags,test_identity,test_legacy_session,test_native_client,test_native_lifetime,test_process,test_startup,test_state_population,test_state_refusals}.py
  tests/integration/local/runtime/session/executable_fixtures/{__init__,appliance_tool,frontend_flag,native_output_consumer,native_stdin_consumer,native_stdin_driver,required_exit,selected_startup,session_bus,session_daemon,session_frontend,stream_output}.py
  tests/integration/runtime/fixture_files.py
  tests/integration/runtime/session/{__init__,conftest,fixture_state,test_frontend,test_legacy}.py
  tests/integration/runtime/userdata/{__init__,conftest,fixture_state,test_catalog,test_controller_database,test_initialization,test_refusals}.py
  tests/unit/runtime/diagnostics/{__init__,keyboard_client,keyboard_control_fixtures,test_keyboard_admission,test_keyboard_control}.py
  tests/unit/runtime/display/{__init__,backend,conftest,resolution_backend_fixture,test_producer,test_resolution_adapter,test_resolution_receipts,test_resolution_startup,test_session_timing,test_timing_default}.py
  tests/unit/runtime/session/{__init__,test_labwc_environment,test_labwc_privilege,test_labwc_rules}.py
  tests/unit/runtime/session/executable_fixtures/{__init__,exit_status,loader_observer,privilege_utility}.py
)
changed=(
  "${owned[@]}"
  build-assets/runtime/{resolution_adapter,resolution_prepare,runtime,startup}.py
  src/batocera_gow/host/native/{configuration,execution}.py
  src/batocera_gow/host/native/reports/{case_reduction,probe,review_admission}.py
  src/batocera_gow/host/native/validation/contracts.py
  src/batocera_gow/runtime/{integration_parent,native_diagnostics,native_frontend,native_stock_lifecycle,native_transport_consumer,system_probe,system_state,system_support,system_timing,xenia_wrapper}.py
  src/batocera_gow/runtime/diagnostics/{emulator_probe,labwc_pointer,native_transport_probe,parent_input_stock,transport_probe_entrypoint}.py
  tests/integration/local/{resolution_evidence_fixture,test_input_worker_behavior,test_probe_behavior,test_system_probe,test_transport_probe_behavior,test_wolf_udev}.py
  tests/integration/local/emulator_media_helpers/observe_mrboom_toplevel.py
  tests/integration/local/native/frontend/{lifetime_fixtures,test_collection_refusal,test_receiver_evidence}.py
  tests/integration/local/native/input/{test_keyboard_protocol,test_transport_gate}.py
  tests/integration/local/native/reports/test_transport_review.py
  tests/integration/local/native/session/session_fixtures.py
  tests/integration/local/native/transport/{consumer_fixtures,loss_fixtures,test_focus,test_legacy_focus,test_phases,test_sdl_events,test_terminal_lifecycle}.py
  tests/integration/local/native/validation/{session_world,test_frontend}.py
  tests/integration/local/native_executable_fixtures/transport_peer.py
  tests/integration/local/runtime/input/{bus_fixtures,installed_operations}.py
  tests/integration/local/runtime/input/transport/scenarios.py
  tests/integration/runtime/{run_runtime_tests,stock_runtime_tests}.py
  tests/integration/runtime/executable_fixtures/process_driver.py
  tests/unit/runtime/test_native_frontend.py
)
.venv/bin/python -B scripts/check_python_code_lines.py "${owned[@]}"
```

`changed` contains 164 current Python paths, including all 104 additions.
It includes import-only callers, not a claim that their feature decomposition
is delivered or their existing size exempted. No startup, state, session or
production display responsibility remains in an oversized assembly module.
Actual later work remains with its approved owners: 13 owns shortcut service,
worker, generation, stock lifecycle and legacy broker; 14 owns native/frontend/
keyboard/receiver/parent diagnostic orchestration; 16 owns emulator-probe
orchestration; 17 owns device-free setup/dispatch/state/timing/Winebus/SDL
scenarios and their broad tests. This ticket leaves no new production remainder.

The exact 34 removed paths are:

```text
src/batocera_gow/runtime/{labwc_session,resolution_adapter,resolution_contract,runtime,session_environment,session_process,session_timing,startup,timing_default}.py
tests/integration/local/{resolution_fixtures,test_resolution_contract,test_runtime,test_runtime_boundaries,test_runtime_startup,test_runtime_state_contracts}.py
tests/integration/local/runtime_executable_fixtures/{appliance_tool,frontend_flag,legacy_hotkeys,native_output_consumer,native_stdin_consumer,native_stdin_driver,required_exit,selected_startup,session_bus,session_daemon,session_frontend,stream_output}.py
tests/integration/runtime/runtime_container_tests.py
tests/unit/runtime/{native_keyboard_fixture,resolution_backend_fixture,test_labwc_session,test_resolution_adapter,test_session_timing,test_timing_default}.py
```

Maintained documentation changes are `README.md`, `tests/README.md`,
`docs/current/app.md`, `docs/current/tooling.md`,
`docs/standards/repo-layout.md` and this ticket.

#### Review and remaining final gates

The first explicit gate failed on extracted helper formatting/import issues and
a resolution helper/local-variable collision. Its next full configured run
failed on the extracted observer's `print` and a genuine dependency cycle through
`system_support` and entrypoint. The observer now emits identical bytes through
`stdout.write`; cache preparation has its defining environment owner, eliminating
that cycle without suppressions. Mypy passed even in that failed run.
The subsequent explicit 162-path gate passed every configured hook unchanged in
36.20 seconds before the final tier-path repair.

Independent source correctness/security/spec review found no remaining
regression, including the final cache dependency cut. Independent test review
confirmed the corrected tier selection, fixture registration and child cleanup,
and verified its two final import/path findings resolved. Original assertions
and failures were not amended. Whole-project Ruff/check-format now passes all
1,136 Python files unchanged.

Resume only with the current 164-path explicit hook supplement, then the stable
mandatory `pre-commit run --all-files`, both offline and with a finite
900-second asynchronous deadline. After those results, record acceptance.

### 2026-12-22 19:01 UTC

Ticket 12 is Done. The final explicit supplement covered all 164 current Python
paths plus the six maintained documents and passed every applicable configured
hook unchanged in 37.11 seconds. The mandatory whole-project gate then passed
every configured hook unchanged in 149.40 seconds, with its finite 900-second
asynchronous deadline:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PIP_NO_INDEX=1 \
  HTTP_PROXY=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 \
  ALL_PROXY=http://127.0.0.1:9 NO_PROXY= \
  uv run --frozen --no-sync pre-commit run --all-files
```

Ruff/check-format, whole-project strict mypy and Basedpyright, Prettier,
Alejandra, Statix, deadnix and Detect secrets all passed. Added paths were covered
explicitly rather than relying on tracked-only discovery. No source, test helper
or packaged input changed after these results. This acceptance/status record
does not invalidate the completed runtime or artifact proof; its final
Markdown/secret checks run separately. No ticket 12 work remains.
