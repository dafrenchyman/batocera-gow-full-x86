# 07: Native CLI, preparation and coordination

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use the extracted transport, delivery, observation and validation interfaces to separate configuration, CLI handlers, preparation, coordination and evidence acquisition. Preserve a single serial lifecycle owner. Migrate the `batocera-gow-native` target and matching live-fixture callers; use `test_integration_command.py`, `test_native_preparation.py` and the affected coordinator, timing and artifact cases.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: InspectionFixtureRepair. The bounded registration repair is complete. The coordinator inspected ticket 11's final moved-binding and authorized strict-consumer evidence; no 07 implementation, fixture-registration or shared consumer-proof remainder remains. Prior native CLI/lifecycle/artifact and current installed/checked evidence retains its recorded limits.

Bounded work: complete configuration, CLI assembly, preparation, coordination and evidence-acquisition ownership under `host/native/`. Preserve a single serial lifecycle and finalizer, ownership adoption before fallible evidence writes, original deadlines/leases/failure precedence, reservation protection and independent cleanup. Include directly owned artifact/context responsibilities and every real caller/resource/entry-point consumer. Give each resulting maintained owner at most 500 code lines without mixins, wrappers, compressed formatting or compatibility exports. Explicitly identify any genuine saved-report/composition/review remainder owned by ticket 08; do not defer unexplained coordinator or preparation code to the final audit.

Verification plan: preserve affected test/parameter identities and assertions while grouping the remaining coordinator/preparation/artifact fixtures by proved process. Exercise narrow CLI/read-only/auth refusal and modeled live lifecycle, ownership-before-write, deadline/lease, original-failure/finalization and independent cleanup cases, plus actual callers. The installed `batocera-gow-native` entry point must work from a current noneditable wheel outside the checkout. Reverify changed checked-source/fixture boundaries where applicable, direct caps and explicit new-path static/hooks, then the stable all-files gate. No image build/pull/transfer, Docker, registry, live target, Git or hook activation is authorized. Only the already authorized 50 private root-fixture identities may be repeated when actually affected; any new privileged scenario needs its own decision. Resume at references and a coherent lifetime/dependency plan.

Plan review: configuration and typed CLI assembly move independently of effectful execution. The serial coordinator keeps request dispatch, case lifetime, cleanup and original deadline enforcement. Acquisition, discovery, case construction and provider observation borrow that same mutable owner without another finalizer. Session preparation keeps one reservation and one finalization path; development and parent-input operations borrow the session. Artifact allocation, quota, publication and original reads retain their current descriptor lifetimes. Foreground context and typed failure capture get defining owners outside saved result reduction. Caller imports, literal paths and the installed target cut over together.

The saved review implementation and saved report/result/coverage assembly are genuine ticket 08 responsibilities. Any retained remainder will be named by actual owner and responsibility here, not described as completed lifecycle extraction. Existing tests are preservation seams, so this refactor changes no scenario or expectation. Independent artifact, session, CLI and coordinator-test slices have disjoint edit ownership; this ticket's owner integrates all external imports and final verification after those edits settle.

Reopened by the coordinator, 2026-12-22: ticket 11 exposed a ticket 07 fixture-registration regression, not original test drift. The original `test_native_integration.py` defined `@pytest.fixture runtime_files` at lines 1813–1822 in the same module as its inspection consumers. This cut moved it into `runtime/inspection/proc_fixtures.py` without registering it in the nine moved inspection test modules' scope. The observed focused selection has 177 missing-fixture setup errors. Original scenarios, fixture bodies and assertions must remain unchanged.

Repair disposition: complete. Inspection-scoped registration preserves the original fixture and all existing inspection inputs/assertions. The single 177-case execution supplied 175 passing outcomes; ticket 11 separately repaired and passed the moved timeout binding and passed all three exact authorized root consumers. The actual producer and strict host-boundary guarantees now have independent observed proof. The original direct host-isolation test's confirmed pre-spec setup/control-contract conflict remains unchanged and failed, not counted as passing. No 07 resume action remains.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Native CLI options, selectors, read-only commands, preparation and authorization retain their existing results and refusal points.
- [x] The serial lifecycle adopts ownership before fallible evidence writes and preserves deadlines, input leases, first failure, single finalization and independent cleanup.
- [x] Coordinator tests and their fixtures move by case, including startup, delivery handoff, frontend/input admission, Pulse, emulator evidence and replay.

## Blocked by

- [02: Native transport and checked loader cutover](02-native-transport-loaders.md)
- [04: Native image delivery and reception](04-native-image-delivery.md)
- [05: Target observation and evidence collection](05-target-observation.md)
- [06: Shared native evidence validation](06-native-validation.md)

## Progress

### 2026-12-22 10:47 UTC

Configuration, typed CLI assembly, serial coordination, session preparation and evidence/artifact/context acquisition have defining owners under `host/native/`. The old `native_integration.py`, `native_preparation.py` and `native_artifacts.py` paths are removed. The installed command target and actual import, subprocess and fixture consumers are migrated. Coordinator request dispatch and independent cleanup still use one mutable owner; session finalization remains singular. No compatibility export or alternate coordinator was added.

The four disjoint test baselines contain 655 coordinator, 74 preparation/session, 34 command and 30 artifact identities. The current focused collection contains the same 793 test/parameter identities. Multiset comparison found no missing or duplicated identity. Test helpers now belong to the processes they model, including original runtime process/shortcut inspection and shared retention/reference fixtures.

The first focused command failed collection because two failure-limit consumers still imported `MAX_CAUSES` from the old result owner. Those imports now use its defining failure owner. The corrected command passed 56 cases in 11.45 seconds, covering CLI selection/refusals, artifact quotas/ownership/publication, preparation cause retention and the original absolute transfer deadline.

A separate lifecycle command expired at its finite 300-second deadline after 30 completed markers and no aggregate result. Retained collection order places the interruption at the `stop-query-malformed` absence parameter; 15 selected items remain without completed results. No selected pytest or maintained helper process remained in the post-command process snapshot. Do not repeat that batch. Finish the missing cases in smaller exact selections.

Whole-project mypy passes 902 files. Basedpyright still exposes the original saved-report/retention dependency cycle after removing coordinator-dependent imports. The coordinator authorized only the small defining retired-record/admission and explicit original-reader cut needed for this ticket's actual assembly and static gate. That cut is in progress, without suppressions or a broader saved/retirement rewrite. Existing typed private errors, record schemas and read/failure order remain the contract. The ordinary offline noneditable wheel has built, but its installed smoke and final current-source proof remain unverified.

Resume with the bounded dependency cut, then its affected saved/retirement callers, the missing focused lifecycle cases, installed-wheel proof, final caps, explicit new-path hooks, stable all-files gate and independent review. Genuine saved report/result/composition/coverage and effectful retention decomposition remain with tickets 08 and 10.

### 2026-12-22 11:30 UTC

#### Defining owners and clean cutover

The native CLI is `native/cli.py`, with typed argument/default assembly in `cli_arguments.py`, configuration in `cli_configuration.py` and `configuration.py`, and distinct execution/saved-command handlers. `pyproject.toml` now targets `batocera_gow.host.native.cli:main`; the wheel's console metadata differs from the prior wheel only at that target. The old three native monolith paths are absent, not compatibility modules.

`native/coordination.py` retains the one mutable serial coordinator, request dispatch, case lifetime and independent cleanup. `scenario.py`, `execution.py`, `discovery.py`, `case_setup.py`, `resource_context.py`, `request_evidence.py`, `request_ownership.py`, `case_results.py` and `acquisition/` borrow it. They do not copy state or finalize another coordinator. `native/session.py` retains the sole session finalizer and reservation; `preparation/` borrows that owner. `artifacts/` owns allocation, quotas, exclusive publication and private readers; `context.py` and `failures.py` no longer depend on saved result reduction.

All **170** fully extracted source/test/helper files pass the direct 500-code-line check. The exact owned paths and all **236** surviving changed/added Python paths are enumerated below. The additional caller/resource paths include import-only consumers whose complete saved/retention decomposition is not claimed here. Maintained app, layout, tooling and test recipes name the new owners; the old coordinator recipe expands to every moved scenario family, not only the coordination directory.

#### Exact owned and changed paths

These Bash brace groups enumerate exact filenames, not wildcard directories. The `owned` array contains all **170** capped owners/helpers/tests; `changed` adds **66** caller/resource Python paths, giving the observed **236**-path explicit-hook selection. These are equivalent argument expansions for the recorded checks, not a request to rerun them.

```bash
owned=(
  src/batocera_gow/host/native/acquisition/{__init__,collection,inspection,provider,root}.py
  src/batocera_gow/host/native/artifacts/{__init__,allocation,contracts,creator,emergency,inventory,publication,publisher,quota,readers,registration,retention}.py
  src/batocera_gow/host/native/{case_results,case_setup,cli,cli_arguments,cli_configuration,cli_execution,cli_saved,configuration,context,contracts,coordination,discovery,execution,failures,inventory,request_evidence,request_ownership,resource_context,run_state,scenario,session}.py
  src/batocera_gow/host/native/preparation/{__init__,cases,configuration,contracts,development,opening,parent_input,publication,resources,retained_transport,summary}.py
  src/batocera_gow/host/native/reports/{legacy_review,limits,live,projection,qualified,retained,retired,retirement_records,review_admission,review_originals}.py
  tests/integration/local/native/artifacts/{__init__,unlink_fixture}.py
  tests/integration/local/native/artifacts/test_{context_publication,ownership,publication,quotas}.py
  tests/integration/local/native/cli/__init__.py
  tests/integration/local/native/cli/test_selection.py
  tests/integration/local/native/coordination/{__init__,cleanup_fixtures,completion_fixtures,executable_fixtures,startup_fixtures}.py
  tests/integration/local/native/coordination/test_{admission,cleanup_races,completed_lease,credentials,delivered_handoff,finalization,integrity_admission,lifecycle_cleanup,packaged_inspection_refusal,pulse,snapshot_discovery,startup_evidence,transport_failures}.py
  tests/integration/local/native/emulators/{__init__,capture_fixtures,collection_fixtures,libretro_fixtures,matrix_fixtures,provider_fixtures}.py
  tests/integration/local/native/emulators/test_{evidence_transfer,failure_captures,full_matrix,nes_lifecycle,private_media,provider_admission,regression_reducer,remaining_libretro,xenia_artifacts}.py
  tests/integration/local/native/frontend/{__init__,lifetime_fixtures,receiver_fixtures}.py
  tests/integration/local/native/frontend/test_{collection_refusal,lifetime,receiver_evidence}.py
  tests/integration/local/native/input/{__init__,keyboard_fixtures,receiver_fixtures,transport_consumer_faults,transport_fixtures,transport_kernel_faults}.py
  tests/integration/local/native/input/test_{keyboard_protocol,receiver_authorization,transport_artifacts,transport_gate}.py
  tests/integration/local/native/preparation/{__init__,conftest,image_fixtures,integrity_fixtures}.py
  tests/integration/local/native/preparation/test_{failure_publication,selected_image,settings_snapshot,stock_inventory}.py
  tests/integration/local/native/replay/{__init__,environment_fixtures,evidence_fixtures}.py
  tests/integration/local/native/replay/test_{publication,qualification_admission,retained_proof,selected_environment}.py
  tests/integration/local/native/reports/__init__.py
  tests/integration/local/native/reports/test_{artifact_safety,case_reduction,saved_evidence,transport_review}.py
  tests/integration/local/native/retention/refusal_fixtures.py
  tests/integration/local/native/session/{__init__,conftest,publication_fixtures,retention_fixtures,session_fixtures}.py
  tests/integration/local/native/session/test_{prepared_intent,publication,receivers,retention,review,selected_media}.py
  tests/integration/local/native/transport/test_exchange_settlement.py
  tests/integration/local/native_executable_fixtures/installed_native_transport.py
  tests/integration/local/output/reference_fixtures.py
  tests/integration/local/runtime/diagnostics/test_{private_output,session_bus}.py
  tests/integration/local/runtime/frontend/__init__.py
  tests/integration/local/runtime/frontend/test_ready_flag.py
  tests/integration/local/runtime/inspection/{__init__,native_fixtures,proc_fixtures,proc_read_fixtures,shortcut_fixtures,worker_fixtures}.py
  tests/integration/local/runtime/inspection/test_{actor_authority,inspected_input,native_init,package_integrity,proc_reads,process_lifetime,shortcut_role,source_binding,worker_inspection}.py
)
changed=(
  "${owned[@]}"
  src/batocera_gow/host/{cleanup,cleanup_errors,cleanup_images,integration_evidence,integration_recovery,integration_report,integration_results,integration_retention,integration_review_session,integration_system,native_replay,qualification,qualification_checks,qualify}.py
  src/batocera_gow/host/native/delivery/{contracts,preparation}.py
  src/batocera_gow/host/native/reports/{admission,originals,provider}.py
  src/batocera_gow/host/native/validation/provider.py
  tests/integration/local/development/retirement_fixtures.py
  tests/integration/local/development/test_{image_inspection,retirement,upload}.py
  tests/integration/local/native/delivery/{preparation_fixtures,receipt_fixtures}.py
  tests/integration/local/native/delivery/test_{capacity,preflight,preparation_admission,preparation_cleanup,private_receipts,reuse}.py
  tests/integration/local/native/system/test_{publication,recovery}.py
  tests/integration/local/native/transport/test_retained_transport.py
  tests/integration/local/native/validation/{coordination_fixtures,duckstation_fixtures,xemu_fixtures}.py
  tests/integration/local/native/validation/test_{duckstation,saved_proof_integrity}.py
  tests/integration/local/retention_process_fixture.py
  tests/integration/local/test_{cleanup_images,cleanup_staging,image_qualification,integration_recovery,integration_retention,manual_cleanup,mrboom_host,native_deadline,native_local,native_local_root_recovery,native_replay,native_retention_failures,output_cleanup,parent_input_gate,parent_input_remote,probe_behavior,renderer_provider,runtime_evidence_recovery,saved_integration_results,system_probe,xemu_host_review,xenia_bootstrap,xenia_host_review}.py
  tests/integration/wolf/conftest.py
  tests/integration/wolf/test_native_scenarios.py
)
```

Additional changed configuration/documentation paths:

```text
pyproject.toml
docs/current/{app,repo-layout,tooling}.md
tests/README.md
docs/active/specs/python-structure/tickets/07-native-coordination.md
```

Removed paths, without replacement shims:

```text
src/batocera_gow/host/native_{artifacts,integration,preparation}.py
tests/integration/local/test_{integration_artifact_failures,integration_command,native_integration,native_preparation,native_transfer}.py
```

The observed direct-cap and explicit-hook commands use that exact scope:

```bash
.venv/bin/python -B scripts/check_python_code_lines.py "${owned[@]}"
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/pre-commit run --files   "${changed[@]}" pyproject.toml tests/README.md   docs/current/{app,repo-layout,tooling}.md   docs/active/specs/python-structure/tickets/07-native-coordination.md
```

The recorded final collection selected the 65 owned test files, equivalently:

```bash
collection=()
for path in "${owned[@]}"; do
  if [[ ${path##*/} == test_*.py ]]; then
    collection+=("$path")
  fi
done
.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q "${collection[@]}"
```

#### Minimum shared read-contract cut

The authorized dependency cut moves `process_identity` and `register_owner` from effectful retention to `native/artifacts/creator.py`. Original retirement receipt/completion/member-pin reads and their constants/errors now have `native/reports/retirement_records.py`; `admit_retired_report`, `admitted_shared_proof`, `admit_retired_case`, `refuse_new_review` and `DiagnosticEvidenceExpiredError` have `reports/retired.py`.

Read-review originals belong to `reports/review_originals.py`; `validate_retained_review`, `consume_native_review` and review preparation/admission belong to `reports/review_admission.py`. The original current-report reader is now an explicit required callback assembled by each actual caller. `GuestReviewInputs` bundles the original guest-review inputs without a new state or cleanup owner. This removes the report/retention cycles exposed by real native CLI/lifecycle assembly while preserving original read/failure order and byte/privacy rules. Every saved, retirement, review, CLI and qualification caller uses the defining contract; there is no duplicate validator, wrapper or suppression. The literal audit compared native coordinator/session/artifact members removed by the extraction with string arguments to `getattr`, `setattr`, `hasattr`, `delattr` and `patch.object` calls. It found only three `DockerImages.inspect` patches: one in `test_saved_integration_results.py` and two in `test_image_qualification.py`. LSP resolved every receiver to the retained `native_freshness.DockerImages` API, not a removed native coordinator method.

The final test review found two literal monkeypatches of removed `NativeSession.resume_review`. Both now patch the actual `qualification.apply_session_reviews` binding and receive `ReviewBuild`; their original snapshot/build/selection, path, input and publication assertions remain. The positive and pending review callers pass. This is a moved-owner fixture correction, not a changed expectation.

Genuine remaining [08](08-saved-reports-review.md) work is saved-origin validation/composition in `integration_report.py`, saved case/result/session-summary reduction in `integration_results.py`, saved review resumption in `integration_review_session.py`, coverage/regression reduction in `native_matrix.py`, and their saved/review/qualification test families. `native/reports/legacy_review.py` retains specialized saved-review publication, not native execution. [10](10-diagnostic-retention.md) retains `integration_retention.py` policy, locks, guarded retirement and effectful workflows. No coordinator/preparation lifetime or unowned over-cap 07 file is deferred to either ticket.

#### Focused proof

Final collection is **793 tests in 1.02 seconds**. The four baselines remain 655 coordinator, 74 preparation/session, 34 command and 30 artifact identities. Multiset comparison removes only node paths and finds no missing, added or duplicated identity. The baseline comprised the original `test_native_integration.py`, `test_native_preparation.py`, `test_native_transfer.py`, `test_integration_command.py` and `test_integration_artifact_failures.py` modules. The final selection is exactly the 65 `test_*.py` paths in the owned inventory below. Before/after node IDs were normalized by removing only the path before the first `::`, then compared as multisets, preserving function names, parameter IDs and multiplicities.

All behavioral commands used `.venv/bin/python -B -m pytest -p no:cacheprovider -q` without coverage, with exact nodes or small feature selections:

- Initial CLI/artifact/preparation/original-deadline selection: **56 passed in 11.45 seconds**.
- Only the missing lifecycle tail: **5 passed in 46.34 seconds**, **4 passed in 32.89 seconds**, and **6 passed in 54.10 seconds**. These cover malformed/foreign/duplicate/independent absence, original failure and finalization, evidence collisions, interruption, fresh finite cleanup budgets, renewed evidence-transfer leases and both Pulse withdrawal outcomes.
- Retirement-record callers: **7 passed in 15.55 seconds**. Original saved-producer retirement and specialized expired-review refusals: **4 passed in 12.20 seconds**.
- Final CLI/read-only/refusal/preparation-cause and actual project-root review caller: **19 passed in 6.62 seconds**.
- Session publication/replay/review and emulator collection selection: **5 passed, 2 failed in 54.43 seconds**. The two preserved failures are investigated below; this is not a passing module.
- Corrected qualification review bindings plus actual prepared-reservation and original-pipeline-failure cleanup callers: **4 passed in 8.63 seconds**.
- Existing unhealthy-service, frontend partial-collection, exact retained-input admission and missing-original-context callers: **4 passed in 15.72 seconds**.

The completed remaining lifecycle selectors were, under `tests/integration/local/`:

- `native/coordination/test_cleanup_races.py::test_failed_or_unknown_owned_absence_retains_state_and_stops_later_cases` with exact IDs `stop-query-malformed`, `stop-query-prefix`, `stop-query-foreign`, `stop-query-duplicate`, `none-global-inspect` (the five-case command).
- `native/coordination/test_finalization.py::test_saved_case_retains_primary_failure_before_late_collection` and `::test_crc_valid_invalid_compression_cannot_suppress_teardown_or_final_report`, plus `native/coordination/test_lifecycle_cleanup.py::test_independent_stop_failure_still_attempts_container_cleanup` and `::test_local_evidence_collision_cannot_suppress_owned_teardown` (the four-case command).
- `native/coordination/test_lifecycle_cleanup.py::test_late_allocation_response_retains_unknown_identity`, `::test_operator_interruption_revokes_input_and_still_cleans`, `::test_expired_scenario_has_fresh_finite_cleanup_budgets`; `native/emulators/test_evidence_transfer.py::test_live_emulator_renews_before_large_immutable_evidence_transfer`; and `native/coordination/test_pulse.py::test_live_pulse_withdrawal_shares_cleanup_deadline` with IDs `delayed`, `persistent` (the six-case command).

The seven retirement-record callers in `test_integration_retention.py` were `test_completion_without_intent_requires_unchanged_originals` with IDs `none`, `missing`, `changed`; `test_failed_deletion_is_partial_and_never_becomes_completed_cleanup`; `test_interrupted_outcome_is_not_completion_and_reconciles_actual_absence`; `test_replaced_retirement_record_cannot_become_adjacent_annotation_authority`; and `test_copied_completion_cannot_adopt_original_approved_identity`. Its separate four-case command used `test_actual_saved_producer_retirement_retains_prior_case_not_new_review` and `test_specialized_review_refuses_expired_original_before_any_new_publication` with IDs `mrboom`, `xenia`, `xemu`.

The initial 56-case command selected `native/cli/test_selection.py`, `native/artifacts/test_{quotas,ownership,publication,context_publication}.py`, `native/preparation/test_failure_publication.py` and `native/delivery/test_preparation_cleanup.py::test_absolute_transfer_deadline_does_not_accept_late_success_or_replace_loss`. The final CLI caller selection was `native/cli/test_selection.py`, `native/preparation/test_failure_publication.py` and `test_xenia_host_review.py::test_xenia_review_cli_uses_explicit_project_root_from_another_directory`. The corrected review/cleanup command used `test_image_qualification.py::test_review_resumes_qualification_without_replaying_any_phase` and `::test_pending_resumption_component_never_promotes_full_qualification`, plus `native/delivery/test_preparation_cleanup.py::test_unresolved_cleanup_blocks_later_cases_and_retains_ownership_evidence` and `::test_primary_pipeline_error_survives_failed_owned_cleanup`.

The final four admission callers were `native/coordination/test_lifecycle_cleanup.py::test_unhealthy_native_service_prevents_all_allocation_and_input`, `native/frontend/test_collection_refusal.py::test_frontend_collection_retains_originals_when_live_keyboard_inspection_refuses[docker-absent-expected0]`, and `native/replay/test_qualification_admission.py::test_expanded_qualification_revalidates_retained_exact_inputs[none]` and `::test_current_qualification_requires_original_shared_proof_before_effects[context]`. The mixed session result used `native/session/test_publication.py::test_final_session_publication_indexes_large_owned_case_reports` and `::test_final_session_publication_refusal_survives_secondary_refusal`, `test_same_backend_replay_requests_survive_session_and_provenance`, `test_session_review_reopens_pinned_original_and_publishes_compact_result`, and the two preserved failed scenarios identified below; the Xenia collection function included both `True` and `False` parameters.

The completed commands therefore contain **114 passing case executions**, with some overlap, not an aggregate suite result. The earlier 300-second interruption still has only 30 completed pass markers and no aggregate result; it was not repeated. Its remaining 15 items now have the separate completed results above. Read-only independent lock acquisition observed all 35 interrupted-batch foreground locks and all 51 final focused-root locks released. No modeled retained reservation was deleted to manufacture absence.

#### Preserved assertion failures and private-evidence investigation

`native/session/test_selected_media.py::test_psx_selection_error_cannot_release_incomplete_cleanup_reservation` still expects the first OpenGL case to pass. The extraction comparison found the same expectation and inputs in the original transfer test; the maintained [selected-media test](../../../../../tests/integration/local/native/session/test_selected_media.py) still uses `SessionWorld(mismatch=True)`, Vulkan cleanup failure, `replace(matrix_config(), build_id=...)` and the session clock patch. The patch correctly moved to `native_session.SystemClock`; no defining-owner binding is missed. The test discards the delivery fixture's configuration in favor of `matrix_config()`.

The inherited `MatrixWorld.request()` explicitly routes `provider-preflight` to `missing_provider_fixture()`. The fixed unavailable reply and synthetic `/dev/dri/fixture-missing` filename are defined in [`matrix_fixtures.py`](../../../../../tests/integration/local/native/emulators/matrix_fixtures.py) and [`provider_fixtures.py`](../../../../../tests/integration/local/native/emulators/provider_fixtures.py). The original/current comparison found the same preallocation validation and refusal. Maintained [`provider.py`](../../../../../src/batocera_gow/host/native/acquisition/provider.py) and [`scenario.py`](../../../../../src/batocera_gow/host/native/scenario.py) preserve the order.

The actual retained report records `MediaError`, `render-device-missing`, blocked behavior and cleanup `allocation=not-started/status=passed`. It does not reach allocation, the second-disc mutation or configured Vulkan cleanup failure. This is a fixed modeled response, not an observed host-device failure. Static original source/fixture provenance establishes the conflicting expectation; it does not claim an original runtime pass/failure. The assertion and prerequisite were not changed or rerun. Independent prepared-state cleanup callers above supply the reservation/original-failure seam without rewriting this scenario.

`native/emulators/test_xenia_artifacts.py::test_xenia_failure_pair_collection_is_private_and_legacy_only[True]` still fails its assertion that the retained sidecar lacks `environment`. Its original metadata fixture explicitly supplies that key. The original/current collector comparison found the same rule: project only the primary `emulator-probe.json`; publish non-primary JSON byte-for-byte, then parse it without replacing the published bytes. Maintained [`collection.py`](../../../../../src/batocera_gow/host/native/acquisition/collection.py) preserves that branch. No sanitizer or byte-preservation rule was broadened, and the failed assertion was not rerun.

An independent security reviewer read the actual retained sidecar and traced its consumers. Actual read-only `lstat` observations show UID **1001**, file mode **0600**, one hard link, and run/history directory modes **0700**, also UID 1001. This supplies permission evidence even though the test's later mode assertion was not reached. The observed sidecar was `xbox360-xenia-canary-xenia-failure-captures.json`, 126 bytes, GID 1000; its run/history parents also had GID 1000. The read-only method used `lstat` on the sidecar and both containing directories, checked current-UID ownership and no group/other permission bits, rejected symlinks, and confirmed a regular file with one hard link. The maintained producer and subsequent permission assertion are in [the Xenia artifact test](../../../../../tests/integration/local/native/emulators/test_xenia_artifacts.py); allocation/publication/read protection is in `native/artifacts/{allocation,publication,readers}.py`.

The sidecar populates `case.captures` as filename-to-filename references, not `case.report`. [`live.case_rows`](../../../../../src/batocera_gow/host/native/reports/live.py) does not load those capture contents. [`session_case_summary`](../../../../../src/batocera_gow/host/native/reports/session_summary.py) excludes reports, captures and source bytes. [`_execute_cli_session`](../../../../../src/batocera_gow/host/native/cli_execution.py) prints only run ID/status, or private failure-context paths. Saved [`public_summary`/export](../../../../../src/batocera_gow/host/native/reports/public_summary.py) uses its existing allowlist; review reads and republishes through private artifact owners. No public metadata exposure was observed or found in this source trace. The raw JSON and adjacent encoded private artifacts are not shareable merely because they are JSON; generic sanitization is not credited with changing these retained bytes.

#### Installed/current-source and tooling proof

A cached offline noneditable wheel was rebuilt/reinstalled without dependency downloads into an ordinary private environment outside the checkout. From a separate working directory outside the checkout, the then-current `installed_native_transport.py` fixture passed origins and coordinator-independent imports, both local modes, the SSH source frame and standalone archive, native selection/help, cleanup help and no-write cleanup preview. The actual installed `batocera-gow-native --help` and `list frontend/full --project-root ...` also exited zero there. The final added read-review owners separately pass installed-origin and pre-coordinator import checks.

The observed installed-boundary procedure used `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never` with `uv build --offline --wheel --out-dir "$proof/wheel"`, `uv venv --offline --python .venv/bin/python "$proof/venv"`, and `uv pip install --offline --no-deps --python "$proof/venv/bin/python" "$proof"/wheel/*.whl`. The final rebuild was installed with the additional `--reinstall --no-cache` flags. Here `$proof` denotes the owned private proof directory, not an evidence citation.

With the working directory outside the checkout, the installed Python ran `tests/integration/local/native_executable_fixtures/installed_native_transport.py` by absolute checkout path, receiving the private installed `site-packages` path. `PYTHONPATH` borrowed only the existing dependency directory `.venv/lib/python3.14/site-packages`; its editable `.pth` file was not processed, and every application origin was checked against the private installation. The fixture's `native_owners()` function separately checked the final added read-review origins before coordinator import. Actual console checks were the private environment's `batocera-gow-native --help` and `batocera-gow-native list frontend/full --project-root "$checkout"`.

Exact membership and byte comparison matches all **295** current package Python resources. All **53** resources named by the actual checked-source authority and **135** non-host/remote-payload package members are unchanged from ticket 06's wheel. No checked target, runtime or builder boundary changed; no image/builder run or root50 rerun was needed or performed. The comparison used ZIP member-set equality and byte equality against every current `src/batocera_gow/**/*.py` resource, not hashes or source-path fallbacks. The 53 checked resources came from `HOST_SOURCE_NAMES` and `COMMON_SOURCE_NAMES` in maintained `native/transport/sources.py`; their bytes and the protected non-host/remote-payload member sets/bytes were compared with the ticket06 wheel. Console `entry_points.txt` equality allowed only the native target replacement. The three removed resources are exactly the old native monoliths. After the all-files hook mutation, a fresh comparison found no current package byte drift, so this installed proof remains current.

Whole-project strict mypy passed **906** files; Basedpyright reported **0 errors, 0 warnings, 0 notes**. Direct caps passed all 170 owned files. Explicit hooks over all 236 changed/added Python paths plus current docs/config passed in **46.12 seconds**, including Ruff, mypy, Basedpyright, Prettier and secret detection. The first required all-files run took **170.59 seconds**: Ruff fixed one finding, making that run nonpassing; every other configured hook passed. No hook was activated. The stable all-files rerun remains the only completion gate.

Final independent correctness/security/maintainability/spec review found no introduced defect. Test-quality review's two literal fixture bindings are fixed and re-reviewed clear. The separate assertion-provenance and private-evidence reviews support the limits above without widening ticket05's exception or claiming native/image qualification. Owner NativeCoordination continues through the stable gate; no code work or external authorization is outstanding.

### 2026-12-22 11:36 UTC

The stable required `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/pre-commit run --all-files` rerun passed every configured hook in **167.37 seconds** without modifying files. The preceding targeted Prettier check also passed. All three acceptance criteria are observed, with the two precisely investigated original source/fixture conflicts retained rather than repaired or counted as passing scenarios.

Ticket 07 is Done. No 07 implementation, cap, caller, proof or review obligation remains. The named saved report/result/review/coverage work belongs to 08 and effectful diagnostic retirement to 10; neither owns deferred native lifecycle code. Return scheduling to the coordinator, with the exact inventories, verification methods and maintained source/test pointers recorded above. No additional root, image, Docker, network, live-target, Git or hook-activation authority was used.

### 2026-12-22 11:52 UTC

Reordered the existing 10:47, 11:30 and 11:36 entries oldest-first without changing their timestamps or observed outcomes. Replaced session-local inventory/log/JSON citations and the history link with the exact path inventory, comparison methods, observed permissions, actual command forms and maintained source/test pointers above. This repair changes only this ticket; all executable evidence remains applicable.

The two successful all-files timings describe distinct observed runs: **167.37 seconds** was the acceptance-phase stable run recorded at 11:36; after the closure/literal-consumer note edits, the final post-closure run passed every configured hook without file changes in **165.87 seconds**. The handoff's 165.87 figure refers to that later final result, not a correction or replacement of the earlier 167.37 observation. No gate was repeated for this record repair.

Narrow record checks are `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/pre-commit run prettier --files docs/active/specs/python-structure/tickets/07-native-coordination.md` and the same command with hook ID `detect-secrets`. No source edit, code audit, application test, installed smoke or whole-gate rerun is part of this repair. Ticket 07 remains Done; return dependent scheduling to the coordinator.

### 2026-12-22 13:35 UTC

Coordinator reopened 07 after the active 11 worker observed missing `runtime_files` setup in 177 inspection cases. Static provenance confirms this ticket's extraction lost the original module-local fixture registration: the pre-07 `test_native_integration.py` fixture at lines 1813–1822 was in its consumers' scope, while the moved `runtime/inspection/proc_fixtures.py` is not registered by a conftest, plugin or consumer import. The earlier classification as original drift was rejected and corrected before any expectation changed.

Ticket 11's separate 45 introduced registration errors have already been corrected by its owner; its affected 51 focused lease/lock/reader cases pass. That does not repair this 07 defect. The coordinator will assign a fresh bounded 07 repair worker after 11's remaining reachable work settles. The 07 fixture-migration criterion is reopened; valid native CLI/lifecycle/artifact and installed evidence remains available, but does not replace the missing inspection execution proof.

### 2026-12-22 18:00 UTC

Restored `runtime_files` registration only within `tests/integration/local/runtime/inspection/conftest.py`, using the explicit self-alias fixture import already established in neighboring `runtime/input/conftest.py`. The fixture still has one defining body in `inspection/proc_fixtures.py`, function scope, fresh `tmp_path`/`monkeypatch` inputs and its original `finally: files.close()` cleanup. No parent conftest, plugin, duplicate fixture, wrapper, source binding, expectation or scenario changed.

Before execution, inspected the proc, native, worker, shortcut and proc-read fixture graph and both maintained child executables. Effects are private ordinary files, modeled ownership/device metadata, real owned pipes/pidfds/flocks, an idle Python child and the ordinary-file descriptor child. Shortcut details are intercepted with the existing exact protocol assertions, not a bus or daemon launch. Child cleanup terminates/reaps only owned children and closes their streams; fixture cleanup releases owned pipe peers. No new privilege, real device, service, network, image or production endpoint is required or was used.

The before/after command `.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q tests/integration/local/runtime/inspection` collected **177** cases before registration in **0.21 seconds**, and the same **177** afterward in **0.08 seconds**. Exact full node/parameter multisets match, including multiplicity. Direct bytes match all **15** existing inspection Python inputs; their **98** AST assertions and every original decorator, parameter, marker and prerequisite are unchanged.

The single authorized consumer command `.venv/bin/python -B -m pytest -p no:cacheprovider -q tests/integration/local/runtime/inspection`, bounded asynchronously at 900 seconds, completed with **175 passed, 2 failed in 77.80 seconds**, without setup errors or skips. The missing-fixture failure was not rerun before restoration.

- `tests/integration/local/runtime/inspection/test_shortcut_role.py::test_shortcut_transition_lock_precedes_the_complete_inspection_snapshot` fails at line 178 because it still patches `native_diagnostics._KEYBOARD_LOCK_TIMEOUT`. Ticket 11 moved the defining value to `runtime/input/inspection.py::KEYBOARD_LOCK_TIMEOUT`; the old attribute is absent. The fixture/production patch repair belongs to ticket 11, not this registration-only repair.
- `tests/integration/local/runtime/inspection/test_inspected_input.py::test_actual_native_producer_reaches_maintained_host_isolation_gate` fails in `host/native/acquisition/inspection.py::capture_pulse_inspection` at the `service_health_observations[-1]` read. Its direct coordinator setup calls preflight, allocate and create, but supplies no service-health observation before inspection. This is an observed failure, not an original-drift exemption. Pre-spec provenance remains required before any classification or contract-preserving owner repair.

The coordinator received both exact nodes and causes. The actual registered input was retained for owner resumption. Neither failure was suppressed, its assertions changed, nor its scenario rerun. The third acceptance criterion remains unchecked and this ticket is **Blocked** on their owner disposition and missing passing consumer outcomes.

The direct cap command `.venv/bin/python -B scripts/check_python_code_lines.py tests/integration/local/runtime/inspection/*.py` passed all **16** inspection Python files, including the new conftest. Registration alone changes no package bytes, checked input, launcher or runtime helper, so ticket 11's current **350**-resource installed proof, **53** unchanged actual checked inputs, private bus/Xvfb, settled-child and already authorized root-seed results remain applicable. No wheel, build, image, root or unrelated suite was repeated.

### 2026-12-22 18:05 UTC

The final registration review inspected pytest's actual collected fixture definitions. Each of the **177** consumers resolves exactly one `runtime_files` definition from `inspection/proc_fixtures.py`, with function scope and base ID `tests/integration/local/runtime/inspection`. Registration does not extend to parent or sibling test groups. Existing test assertions still distinguish refusal, authority, metadata, process exit and teardown outcomes rather than merely exercising fixture setup. A post-run exact command-argument scan found no surviving maintained `sleep_child.py` or `shortcut_descriptor.py` child.

The explicit new-path/configured check `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/pre-commit run --files tests/integration/local/runtime/inspection/conftest.py docs/active/specs/python-structure/tickets/07-native-coordination.md` passed unchanged in **30.98 seconds**. The mandatory `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/pre-commit run --all-files` then passed every configured hook unchanged in **152.36 seconds**, under the finite asynchronous 900-second deadline. These checks include whole-project mypy and Basedpyright; no hooks were installed or activated.

Complete pre-07 source inspection confirms that the direct host-isolation failure was not introduced by the registration or 07 acquisition cut. The original coordinator initialized `service_health_observations` empty; only `_snapshot_rows` appended health origins. Its `call` did not append them. Original `inspect` called `_capture_pulse_inspection` before integrity and the latter indexed `[-1]`. The original direct test already omitted snapshot/discovery and called preflight, allocate, create and inspect in that order. Its original/current assertions are exactly identical. This establishes pre-07 causality only; pre-spec provenance is being resolved by the coordinator before any original-drift exemption.

Reachable registration work, caps, collection comparison, execution and final gates are complete. Keep the original two failures and third acceptance criterion unchecked until their recorded owner disposition. No full inspection selection or other completed proof was repeated for handoff.

### 2026-12-22 18:06 UTC

The coordinator recovered the complete pre-spec chronology for the failed direct host-isolation fixture. The original test was added on **2026-11-24** with coordinator construction, allocation, create and direct inspect, followed by the credential PID and `CapBnd` assertions, without a service-health sample. The **2026-12-09** Pulse-preservation source change later added the `case.pulse_inspection is None` capture during inspect and the unconditional `service_health_observations[-1]` read. The pre-spec constructor initialized that list empty. Complete pre-07 source/test inspection above confirms the same conflicting setup/order remains after extraction. This is genuine pre-spec fixture/control-contract drift, not a 07 or 11 state/ordering regression. No assertion or input is exempted from preservation, and the failed execution is not counted as passing.

The missing actual producer-to-host isolation outcome still needs independent observed proof. Ticket 11's separately authorized strict-boundary consumer can supply it only after execution succeeds; its new root grants were not used by this repair. Ticket 07 therefore remains **Blocked**, with criterion three unchecked, on ticket 11's moved timeout binding and actual consumer proof. The restored registered input is available now, so 11 can resume without another status cycle or replay of the 175 passing cases. The only changed files in this repair are `tests/integration/local/runtime/inspection/conftest.py` and this ticket. Source, fixture bodies, assertions, parameters, markers and prerequisites remain untouched.

### 2026-12-22 18:18 UTC

Coordinator reassessment: ticket 11 is Done. Its moved-owner ordering case passed in 0.06 seconds with the original timeout and ordering assertions. All three separately authorized root consumers passed in 14.45 seconds, including actual producer/consumer phases and the strict host validator's required terminal-supervision refusals. These are the missing shared consumer outcomes, not an assertion waiver or a claim that the unchanged direct host-isolation test passes.

The registration's 175 unchanged passing outcomes, exact fixture scope/multiplicity, preserved assertions, owned caps and explicit new-path gate remain valid. Ticket 11's final explicit selection includes this new conftest, and its stable all-files gate passes without code changes. Current package/checked inputs did not change during either repair. The reopened third criterion is satisfied; 07 returns to Done with no remaining action. The pre-spec direct-test failure and normal-image/native proof limits remain explicit.
