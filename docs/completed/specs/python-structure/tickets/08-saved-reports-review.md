# 08: Saved reports, replay and review

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use 06’s validation interface to organize saved report origins, composition, replay and review, separate from live execution. Use original-format saved fixtures from `test_saved_integration_results.py`, `test_saved_proof_integrity.py` and `test_native_replay.py`; do not rewrite retained records to match the move.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: NativeSavedReports, assigned by the coordinator. Ticket 06 is Done with complete shared validator/case/admission inputs. Ticket 07 is also Done; current CLI/session/artifact/context owners and its minimal retired-record/read-review callback cut are present with 295-resource installed proof. No separate execution condition applies.

Bounded work: finish saved-origin validation/composition, saved case/result/session-summary reduction, coverage/regression accounting, replay and saved review resumption/publication under defining native report owners. Include the genuine remaining `integration_report.py`, `integration_results.py`, `integration_review_session.py`, `native_matrix.py` and specialized `native/reports/legacy_review.py` responsibilities as their actual dependencies require. Preserve original records, case/image/private-media bindings, report/public-private schemas, capture judgments, failure precedence and read-only refusal behavior. Every resulting owned source/test/helper must meet the cap without shims, mixins, numbered chunks or formatting compression.

Keep live sequencing/finalization at ticket 07's owners and effectful retention policy/locks/retirement at ticket 10's owner. Reuse the defining retired-record/admission callbacks rather than reintroduce report/retention cycles, duplicate validators or hidden reads inside pure validation.

Verification plan: compare affected collection identities and assertions, exercise narrow original-format saved composition/conflict/refusal, replay, capture review and public/private boundary scenarios plus actual CLI/qualification/retention callers. Never rewrite retained inputs to match the move or repair other original fixture drift. Use a current noneditable wheel outside the checkout for affected report/review/read-only command consumers. Check every owned remainder with the direct cap checker, explicit new-path static/hooks and the stable all-files gate after edits settle. No new privileged scenario, Docker, image build/pull/transfer, registry, live target, Git or hook activation is authorized.

Resume: none. Defining native report owners, caller cutover, caps and applicable proof are complete. The original expectation conflicts remain explicitly investigated below; no permission or criterion was widened.

Dependency reassessment, 2026-12-22: ticket 07's lost inspection fixture registration is repaired and its shared consumer proof is complete through ticket 11. Its actual CLI/session/artifact/context interfaces and 08's observed saved/replay/review inputs remain unchanged. Both prerequisite delivery and the separate inspection defect now have evidenced dispositions; 08 stays Done with its original limits.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Saved composition remains read-only, validates original case/image bindings and refuses missing, conflicting or unapproved evidence.
- [x] Replay and review preserve original records, required capture judgments, and the existing public/private output boundary.

## Blocked by

- [06: Shared native evidence validation](06-native-validation.md)

## Progress

### 2026-12-22 11:57 UTC

Recovered the approved spec, exploration, execution-boundary research, prerequisite records and current source interfaces. Ticket 08 is eligible against 06's shared validators and 07's explicit current-reader and retired-admission cut. The bounded implementation separates original context/bindings, structural admission, composition, shared proof, canonical review, case reduction, coverage and review publication. The existing lifecycle and finalizer remain at 07; effectful retention policy, locks and guarded removal remain at 10.

Before edits, `.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q` selected `tests/integration/local/test_{saved_integration_results,native_replay,mrboom_host,xenia_host_review,xemu_host_review,legacy_review_boundary}.py`. This preserves the baseline for comparison by function and parameter identity. LSP references cover the exported saved-reader, origin, composition and public-summary operations; the language server offers no extraction code action for composition.

The final proof will use bounded original-format composition/conflict/refusal, replay, review/capture/privacy and actual CLI/qualification/retention cases after edits settle. A fresh offline noneditable wheel will exercise affected readers and commands outside the checkout. Direct caps cover every owned source/test/helper, explicit new-path checks supplement tracked hooks, and the stable all-files gate and independent review precede acceptance. No root, Docker, image, network, target, Git, service or hook-activation operation is needed for this host-only cutover.

### 2026-12-22 12:19 UTC

The defining-owner cutover is implemented. `native/reports/` now owns saved context and pinned origins, bounded structural/shared-parent admission, read-only composition, shared Pulse originals, canonical review origins, case reduction/session summaries, replay, capture judgments, guest review, exact qualification identity and coverage/regression accounting. Pure source-log and stock/MrBoom validators have defining `native/validation/` owners. The retained typed-probe reader moved through the supported LSP file operation to `native/reports/probe.py`; its pure path containment operation belongs to `native/artifacts/paths.py`. The seven old report/result/review/matrix/replay/judgment/evidence module paths are removed without aliases or re-exports.

Actual CLI, qualification, retention, recovery, live reducer and test consumers use the defining imports. Bound-case readers require the explicit current-reader callback; the structural admission passes its own bounded reader, while independent composition/replay consumers use the complete current saved reader. Retired record/admission definitions remain those supplied by 07. No report-to-retention dependency or cycle suppression remains in the new readers. LSP references were inspected for exported changes. Extraction code actions were unavailable. The replay-test LSP move timed out without moving the file and the checked editor completed it. The probe LSP move applied, but incorrectly emitted five `host.probe` imports instead of the requested nested owner. Static checks and focused consumers exposed that error; all five bindings are repaired at their actual owners.

Test families now live in native report/replay and qualification feature groups. Real producer, selected build, packaged-process, parent-process and guest-observation helpers have defining fixture modules instead of sibling-test imports. The unchanged `test_parent_input_gate.py` and `test_xenia_native.py` test families retain their original bodies; only shared helper definitions/imports moved. No scenario, assertion, parameter, ID, marker or prerequisite changed.

#### Collection and assertion preservation

The six initial original modules collected **313 identities** before extraction. A separate original qualification/parent/Xenia-native collection overlapped the parallel source cutover and reported two import errors with only 37 collected items, so it is not a complete baseline. Recovered immutable original declarations for those three modules with defining-import-only cutover, without changing any test body, supplied **229 identities**. The recovery ran the same `.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q` command against those preserved original declarations. It did not execute scenarios or rewrite saved records.

The current collection command was:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q \
  tests/integration/local/native/reports \
  tests/integration/local/qualification \
  tests/integration/local/native/replay/test_saved_inputs.py \
  tests/integration/local/test_parent_input_gate.py \
  tests/integration/local/test_xenia_native.py
```

The current selection collected **551 identities**, including nine existing 07 report cases. Removing only the node path preserves all **542 original test/parameter identities**, including multiplicity, without missing or duplicated cases. AST comparison preserves all **148 test signatures and decorator lists** and the exact AST of all **569 assertions**, not only assertion counts.

#### Focused behavioral observations

All commands used `.venv/bin/python -B -m pytest -p no:cacheprovider -q`, without coverage. These are bounded selections, not a full behavioral-suite result.

- The initial composition/CLI/replay command had **1 failed, 17 passed and 19 setup errors in 30.07 seconds**, all failed/setup items attributable to the incorrect LSP probe import. The initial guest/capture review selection had **6 failed and 112 passed in 99.85 seconds**; its six failures had that same import cause. The initial reducer/regression/qualification/retention selection had **4 failed and 41 passed in 35.90 seconds**, again the same import cause. These are not passing command results.
- After repairing those imports, composition/CLI plus the failed case reducer, both original-transport-byte parameters and saved retirement caller had **1 failed and 26 passed in 95.98 seconds**. The remaining failure is the preserved `test_complete_case_from_failed_run_keeps_original_failure_and_origin`, investigated below. Its initial failed-run status and composed sibling's passed status were observed.
- The capture-review module, the affected MrBoom pending-review test and both live/saved source-log refusal functions had **1 failed and 34 passed in 106.52 seconds**. The remaining failure is the preserved MrBoom expectation investigated below. All five original capture review/loss cases and all parameters of the two source-log functions passed.
- `native/reports/test_saved_pulse.py`, `test_qualification_pinning.py::test_saved_qualification_pins_original_evidence_through_checks_and_publication` and `test_qualification_retired.py::test_resume_refuses_busy_original_before_use_without_writing_sources` passed **12 cases in 39.43 seconds**. This covers ordered original Pulse operands and ownership, final qualification publication pins, and busy-original refusal without source writes.

The exact initial and repaired selections were:

```bash
# Initial composition/CLI/replay selection.
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/native/reports/test_{composition,cli_privacy}.py \
  tests/integration/local/native/replay/test_saved_inputs.py
# Initial guest/capture selection. Only its failed items needed the import repair.
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/native/reports/xenia/test_{review_admission,publication_cli}.py \
  tests/integration/local/native/reports/xemu/test_guest_review.py \
  tests/integration/local/native/reports/mrboom/test_{review,legacy_evidence}.py \
  tests/integration/local/native/reports/test_capture_review.py
# Initial actual reducer, regression, qualification and retention callers.
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/native/reports/test_case_reduction.py \
  tests/integration/local/native/emulators/test_regression_reducer.py \
  tests/integration/local/qualification/test_review_resumption.py::test_review_resumes_qualification_without_replaying_any_phase \
  tests/integration/local/qualification/test_review_resumption.py::test_pending_resumption_component_never_promotes_full_qualification \
  tests/integration/local/qualification/test_review_resumption.py::test_installed_qualification_cli_resumes_review_without_phase_replay \
  tests/integration/local/qualification/test_retained_native.py::test_retained_native_transport_reopens_original_independent_bytes \
  tests/integration/local/test_integration_retention.py::test_actual_saved_producer_retirement_retains_prior_case_not_new_review \
  tests/integration/local/test_integration_retention.py::test_specialized_review_refuses_expired_original_before_any_new_publication
# Failed import consumers after the defining-binding repair.
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/native/reports/test_{composition,cli_privacy}.py \
  tests/integration/local/native/reports/test_case_reduction.py::test_lost_reached_capture_and_unsettled_helper_cannot_pass \
  tests/integration/local/qualification/test_retained_native.py::test_retained_native_transport_reopens_original_independent_bytes \
  tests/integration/local/test_integration_retention.py::test_actual_saved_producer_retirement_retains_prior_case_not_new_review
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/native/reports/test_capture_review.py \
  tests/integration/local/native/reports/mrboom/test_review.py::test_full_request_pending_review_can_only_change_visual_acceptance \
  tests/integration/local/test_runtime_evidence_recovery.py::test_live_and_saved_pre_chord_refusal_admit_only_original_partial_log \
  tests/integration/local/test_runtime_evidence_recovery.py::test_live_and_saved_launcher_refusal_reopen_original_evidence
```

#### Preserved original expectation conflicts

`native/reports/test_composition.py::test_complete_case_from_failed_run_keeps_original_failure_and_origin` still indexes `original_runs`. The original composition return already supplied `case_origins`, not `original_runs`; the new `native/reports/saved.py::compose_saved_runs` preserves those same fields. An independent reviewer compared both original definitions and the unchanged assertion and found no introduced schema loss. No field or expectation was added. Existing `test_explicit_complete_case_union_preserves_origins_and_is_read_only` passes its whole-case origin and original-byte guarantees, and the failed test's earlier original-failure and composed-status assertions pass. Its assertions after the absent field remain unobserved.

`native/reports/mrboom/test_review.py::test_full_request_pending_review_can_only_change_visual_acceptance` still expects its canonical subset report to be `failed`; the actual status is `visual review pending`. Its original inputs pass `NativeTransportWorld("none")`, selected44 and `1x1@120`. The unchanged `native/execution.py::run_session_definition` chooses each selected recipe's dimensions, including the frontend recipe's `1280x720@60`, rather than using that configured geometry as an override. The defining modeled world remains `native/input/transport_fixtures.py::NativeTransportWorld`. Original case reduction already returns pending review for successful unreviewed frontend evidence, and original aggregate status preserves it. Full matrix failure is not this canonical subset's disposition. Independent original/current review found an original expectation mismatch, not an introduced change. No input or assertion was repaired; later specialized-review assertions remain unobserved. Other original specialized admission, canonical review and refusal cases supply those boundaries independently.

Neither preserved failure was repeated after its cause was established, counted as a pass, hidden with a skip or repaired under ticket 05's unrelated exception.

#### Installed and unchanged-boundary proof

A fresh noneditable wheel built with cached tools using `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv build --offline --wheel`. It was installed into a new ordinary Python 3.14.0 environment outside the checkout with `uv venv --offline --python .venv/bin/python` and `uv pip install --offline --no-deps`; the final rebuild used `--reinstall --no-cache --no-deps`. No dependency downloads occurred. Exact archive membership and byte comparison match all **317 current package Python resources**. The **53** resources named by the checked source authority and all **135** non-host/remote-payload resources are byte-identical to the prior verified 295-resource wheel. Checked-target, runtime, builder and root-fixture inputs did not change. Their existing proof remains applicable; no target, root, image or builder repeat was needed.

`native_executable_fixtures/saved_report_inputs.py` published the two modeled original-format inputs through the maintained foreground producer once. From outside the checkout, installed Python ran `native_executable_fixtures/installed_saved_reports.py` with the installed site-packages directory, exact original transport/frontend reports and an independent private workspace. `PYTHONPATH` borrowed only existing host dependencies; the developer editable `.pth` was not processed, and all 34 defining application origins were checked under the private installation before coordinator import.

The first installed smoke reached successful original admission, read-only report/list/export and positive canonical review, then failed its new overly broad whole-tree equality assertion. Effectful child review publication updates only the original owner's `retention-members.json` ledger through the unchanged artifact publisher. The fixture now retains whole-tree equality for read-only commands and permits only that exact ledger to change after review, still requiring every original report/capture byte unchanged and the original report pending. Independent test-quality review found that boundary correct. The affected smoke passed in **4.97 seconds**, including installed replay, original admission/composition, real console report/list/export, required per-capture canonical review and qualification help. The installed review creates a distinct private child; original evidence was never rewritten to fit the new code. This is modeled host installed proof, not native or stock-image qualification.

#### Exact focused inventory and remaining gates

The direct cap checker passes all **102** owned sources/tests/helpers. The largest is `native/reports/case_reduction.py` at **476 code lines**. `session_review.py` has 372, the retained typed-probe owner 307, and the largest moved test has 371. No owned 08 remainder exceeds 500. The exact Bash argument inventory is:

```bash
owned=(
  src/batocera_gow/host/native/artifacts/paths.py
  src/batocera_gow/host/native/reports/{__init__,admission,case_reduction,case_review,composition,coverage,guest_review,launcher_refusal,legacy_review,limits,live,matrix_contracts,originals,probe,projection,provider,public_summary,pulse_preservation,qualification_identity,qualified,regression,replay,retained,retired,retirement_records,review_admission,review_copy,review_judgments,review_originals,review_origins,saved,saved_cases,saved_context,saved_contracts,saved_origins,session_review,session_summary,shared_proof}.py
  src/batocera_gow/host/native/validation/{mrboom_evidence,partial_source_logs,source_logs,stock_completion}.py
  tests/integration/local/native/replay/test_saved_inputs.py
  tests/integration/local/native/reports/{__init__,conftest,producer_fixtures,test_artifact_safety,test_capture_review,test_case_reduction,test_cli_privacy,test_composition,test_legacy_boundary,test_qualification_pinning,test_qualification_retired,test_saved_evidence,test_saved_pulse,test_transport_review}.py
  tests/integration/local/native/reports/duckstation/{__init__,test_stock_completion}.py
  tests/integration/local/native/reports/mrboom/{__init__,legacy_fixtures,observation_fixtures,publication_fixtures,test_collection,test_legacy_evidence,test_native_evidence,test_planning,test_review}.py
  tests/integration/local/native/reports/xemu/{__init__,guest_publication_fixtures,native_fixtures,test_guest_review,test_native_admission}.py
  tests/integration/local/native/reports/xenia/{__init__,fault_fixtures,publication_fixtures,session_fixtures,test_historical_admission,test_probe_collection,test_publication_cli,test_review_admission,windows_observation_fixtures}.py
  tests/integration/local/native_executable_fixtures/{installed_saved_reports,saved_report_inputs}.py
  tests/integration/local/qualification/{__init__,build_fixtures,conftest,native_fixtures,packaged_fixtures,parent_fixtures,review_fixtures,test_build_preservation,test_cli_authorization,test_local_packaged,test_native_prerequisites,test_parent_proof,test_phase_barriers,test_process_supervision,test_retained_native,test_review_resumption,test_session_configuration}.py
)
changed=(
  "${owned[@]}"
  src/batocera_gow/host/{integration_recovery,integration_retention,integration_system,qualification,qualification_checks}.py
  src/batocera_gow/host/native/acquisition/{collection,root}.py
  src/batocera_gow/host/native/{case_results,cli,cli_configuration,cli_saved,configuration,execution,scenario,session}.py
  src/batocera_gow/host/native/preparation/{parent_input,publication,retained_transport}.py
  src/batocera_gow/host/native/validation/{contracts,emulator,xemu,xenia}.py
  tests/integration/local/native/coordination/{test_finalization,test_packaged_inspection_refusal,test_pulse}.py
  tests/integration/local/native/delivery/test_preflight.py
  tests/integration/local/native/emulators/{test_failure_captures,test_full_matrix,test_nes_lifecycle,test_private_media,test_regression_reducer,test_remaining_libretro}.py
  tests/integration/local/native/replay/test_selected_environment.py
  tests/integration/local/native/session/{publication_fixtures,test_prepared_intent,test_publication,test_review}.py
  tests/integration/local/native/system/test_publication.py
  tests/integration/local/native/transport/test_retained_transport.py
  tests/integration/local/native/validation/audio/test_retained_proof.py
  tests/integration/local/native/validation/{test_duckstation,test_saved_proof_integrity,test_xemu}.py
  tests/integration/local/{test_integration_retention,test_media_catalog,test_native_local,test_parent_input_gate,test_runtime_evidence_recovery,test_xenia_native}.py
  tests/unit/runtime/test_native_frontend.py
)
.venv/bin/python -B scripts/check_python_code_lines.py "${owned[@]}"
```

The `changed` array contains **152** current Python paths, including import-only callers. In addition to this ticket, maintained changes are `docs/current/tooling.md`, `docs/standards/repo-layout.md` and `tests/README.md`. Removed source paths are `host/{integration_report,integration_results,integration_review_session,integration_evidence,native_matrix,native_replay,native_review_judgments}.py`; removed test paths are `tests/integration/local/test_{saved_integration_results,native_replay,mrboom_host,xenia_host_review,xemu_host_review,legacy_review_boundary,image_qualification}.py`.

Final source statics pass whole-project strict mypy over **975 files** and Basedpyright with **0 errors, 0 warnings and 0 notes**. Ruff import/format extraction diagnostics were corrected without suppressions; final explicit new-path hooks and the mandatory stable all-files gate remain to run. Independent correctness/security/maintainability and test-quality reviewers found no introduced defect; their focused follow-on reviews confirmed both original expectation conflicts and the installed fixture's exact quota-ledger boundary.

The genuine retained 10 remainder is `integration_retention.py`'s `RetentionPolicy`/preview eligibility, bounded owner/reference discovery, `protect_evidence`/`hold_publisher` locks, `review_artifacts` physical quota transaction, `AuthorizedUseObserver` fresh authorized resource visibility, `workflow_retention` scheduling and `DiagnosticRetention` guarded receipt publication/retirement/removal. Existing artifact publication/quota lifetimes remain at 07's defining owners. No saved admission, case reduction, composition, replay, coverage or review judgment responsibility is deferred to 10. Large import-only recovery/retention/runtime diagnostic callers retain their unrelated owner obligations, not an 08 cap exception.

No full behavioral suite, known slow-batch repeat, privileged parameter, Docker operation, image build/pull/transfer, registry/network/live target, production/service/policy change, Git operation or hook activation ran. Continue with explicit-path hooks and the stable all-files gate; do not rerun the preserved expectation failures.

### 2026-12-22 12:25 UTC

Ticket 08 is Done. Both original acceptance criteria are observed through the original-format composition/conflict/refusal, capture/review, replay, privacy, qualification and retention callers plus the current installed commands. The two investigated original assertion conflicts above remain failed and unchanged, not repaired or included in a passing suite claim. They do not indicate an introduced schema, disposition or privacy change; independent passing cases establish the promised boundaries.

The final explicit-path supplement over all 152 changed/added Python paths and maintained documents, followed by the mandatory all-files gate, passed unchanged in **188.70 seconds combined**, under a finite 900-second deadline:

```bash
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/pre-commit run \
  --files "${changed[@]}" docs/current/tooling.md \
  docs/standards/repo-layout.md tests/README.md \
  docs/active/specs/python-structure/tickets/08-saved-reports-review.md
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/pre-commit run --all-files
```

Ruff check/format, strict mypy, Basedpyright, Prettier and Detect secrets passed both selections. The all-files run also passed Alejandra, Statix and deadnix; the explicit selection had no Nix inputs. No hook changed a file or was activated. All 102 owned source/test/helper files remain directly capped, the final wheel matches all 317 current Python resources, and the affected installed smoke passes. Final independent correctness/security/maintainability and test-quality review found no introduced defect, including review of the original failure dispositions and quota-ledger smoke correction.

This final update changes only maintained Markdown status, command layout and evidence. It does not invalidate executable proof or require another whole gate. A narrow final Markdown/secret check follows. No 08 implementation, cap, caller or verification obligation remains. Resume is none. Return whole-spec scheduling and ticket 23's path-only dependent note to the coordinator; ticket 10 retains only the precise effectful retirement remainder above.
