# 10: Diagnostic evidence retention

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use 05's target non-use observations and 08's saved-result contracts to separate evidence retention policy, observation, guarded retirement and receipt handling. Host policy/preview, retirement, quota, saved admission, protection, descriptor, authority and refusal families now live under `tests/integration/local/native/retention/` beside the separate checked-target observer tests.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Dependency reassessment, 2026-12-22: tickets 05 and 08 are Done. Actual target non-use owners, saved admission/composition and retired-record admission exist with focused process, original-byte and installed-wheel proof. Ticket 09 supplies fresh-authority recovery and its single reconciliation lifetime. No separate execution condition applies. Observed non-use alone never grants removal authority.

Owner: NativeRetention, assigned by the coordinator after ticket 09 reached Done. Defining retention source, tests, executable, actual callers, current installed proof, owned caps, independent reviews and stable final gates are complete. No 10 implementation, verification or resume action remains. Return whole-spec scheduling to the coordinator.

Bounded work: cut over all remaining effectful diagnostic-retention responsibilities and directly owned tests/helpers into cohesive defining owners under `host/native/`, preserving original eligibility, fresh authority, original failures, member pins, lock lifetime, durable intent/receipt ordering, quotas and truthful partial deletion. Existing artifact allocation/publication and saved-report/retired-record admission remain their defining owners. Read-only observation is never deletion authority. Every resulting owned source/test/helper must meet the 500-code-line cap; no shim, mixin, compression or deferred oversized remainder.

Verification: preserve original collection identities and assertion contracts, exercise focused actual disposable-filesystem policy/preview/retirement/failed-publication/partial-deletion and caller boundaries, then current noneditable installed host-command proof where affected. Inspect fixtures before running for privileged or daemon effects. No Docker, image build/pull/transfer, network/registry, new privileged/root scenario, live target, production cleanup, Git or hook activation is authorized. Direct caps, explicit new-path hooks and the stable mandatory all-files gate follow coherent edits. Existing target/runtime/builder proof is reusable only while its actual inputs remain unchanged.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Preview preserves eligibility and recorded status without effects; missing proof, active consumers and unsettled resources still defer retirement.
- [x] Effectful retirement preserves original receipts, quotas, durable intent and truthful partial-deletion outcomes.

## Blocked by

- [05: Target observation and evidence collection](05-target-observation.md)
- [08: Saved reports, replay and review](08-saved-reports-review.md)

## Progress

### 2026-12-22 12:59 UTC

Recovered the complete approved spec, exploration, execution-boundary research, prerequisite 05/07/08/09 records and current artifact/saved/recovery interfaces. Plan review keeps artifact allocation, foreground publication, physical quota and retired-record admission at their existing defining owners. Pure policy/preview and original-selection admission separate from bounded discovery, evidence locks, review lifetime, fresh authorized observation, scheduling and the guarded retirement transaction. Original locks cover observation, receipt/intent publication, exact pinned removal and truthful outcome publication; no observer gains deletion authority.

The original focused collection contains 174 test/parameter identities, including the unchanged target-observer families and session scheduling parameters. Original source and complete test/helper ASTs were retained before editing for exact assertion/decorator comparison. Supported LSP references cover all exported moves; extraction code actions are unavailable and the file-move preview timed out without applying edits. Literal import/resource/argv/runpy/entry-point and monkeypatch consumers were inspected separately.

Verification will use only ordinary disposable user-owned filesystem/process/protocol fixtures and affected callers, then a current offline noneditable wheel outside the checkout. No existing privileged grant applies to retention effects on actual data. Checked-target, runtime and builder inputs remain unchanged; their existing proof will be reused only after exact byte comparison. Direct owned caps, explicit new-path hooks, independent final review and the stable finite-deadline all-files gate remain required.

### 2026-12-22 13:12 UTC

The defining retention cutover is implemented and all focused behavioral selections pass. `host/native/retention/` now owns finite policy, effect-free preview, original complete-selection admission, bounded evidence-owner discovery, consumer/publisher guards, review publication lifetime, fresh authorized visibility, workflow scheduling, pinned inventory/removal and the durable retirement operation. Artifact allocation/publication/physical quota and saved/retired admission remain their existing single owners. No compatibility module, re-export, mixin, duplicate cleanup owner or oversized retention remainder remains.

Original locks still cover both resource observations, physical quota transactions, completion and intent publication, exact pinned removal and truthful outcome publication. Missing or conflicting original proof, incomplete visibility, active consumers and failed required publication retain evidence. Original failures, permissions, durable ordering, first deletion failure and partial outcomes are unchanged.

#### Preservation and focused checks

Before collection selected the original two root test modules, the checked-target retention directory and session scheduling module. After collection selects `native/retention/` and the same session module. `.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q` preserves all **174** function/parameter identities with multiplicity after removing only node paths. All **41** original test signatures and decorator lists, and the exact AST multiset of all **223** original test/helper assertions, match. All **43** original defining function/method bodies match after explicit defining-name, borrowed guard-clock and local-import/docstring normalization. No scenario, parameter ID, marker, assertion, prerequisite or original failure was repaired or weakened.

All behavioral commands used `.venv/bin/python -B -m pytest -p no:cacheprovider -q`, without coverage:

```bash
# 35 passed in 38.72 seconds.
tests/integration/local/native/retention/test_{policy_preview,retirement,quota,authorized_observation}.py
# 21 passed in 26.33 seconds.
tests/integration/local/native/retention/test_{saved_admission,protection,descriptors,refusal_failures}.py
# 15 passed in 45.33 seconds.
tests/integration/local/native/session/test_retention.py
tests/integration/local/test_manual_cleanup.py::test_diagnostics_preview_is_read_only_and_selected_apply_uses_original_owner
tests/integration/local/test_manual_cleanup.py::test_default_all_category_preview_leaves_original_tree_and_locks_unchanged
tests/integration/local/native/recovery/test_saved_authority.py::test_explicit_cleanup_reconciles_real_owned_state_without_replaying_creation
tests/integration/local/native/artifacts/test_context_publication.py::test_nested_publishers_share_case_and_run_limits
tests/integration/local/native/artifacts/test_quotas.py::test_failed_unlink_keeps_partial_stream_charged_to_consuming_publishers
tests/integration/local/native/cli/test_selection.py::test_cli_group_union_and_unsupported_refusal_are_read_only
# 8 passed in 88.83 seconds.
tests/integration/local/native/reports/test_capture_review.py::test_saved_review_uses_shared_pulse_measurements
tests/integration/local/native/reports/test_capture_review.py::test_missing_current_resolution_proof_cannot_be_approved_as_visual_review
tests/integration/local/native/reports/test_qualification_retired.py
tests/integration/local/qualification/test_review_resumption.py::test_review_resumes_qualification_without_replaying_any_phase
```

These are **79 passing case executions**, not a whole-suite result. Actual disposable filesystem/process/protocol fixtures cover finite expiry, effect-free due/recorded previews, missing proof, live consumers, exact descriptor exemptions, original shared quotas, required-publication refusal, completion-without-intent, partial deletion and reconciliation. Actual session start/between/finalization/recovery scheduling, manual cleanup, artifact, CLI, canonical review, saved admission and qualification callers pass. Unchanged checked-target observer inputs retain 05's existing evidence; no privileged parameter was executed.

#### Current installed proof

A fresh noneditable wheel built offline using `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv build --offline --wheel --out-dir "$proof/wheel"`. `uv venv --offline --python .venv/bin/python "$proof/venv"` created ordinary Python 3.14.0, and `uv pip install --offline --no-deps --python "$proof/venv/bin/python"` installed the wheel plus cached locked `tomlkit==0.13.3` and `python-dotenv==1.2.1`. No dependency download occurred. Exact ZIP membership and byte comparison matches all **335** current package Python resources. All **53** actual checked-source authority inputs and all **135** protected non-host/checked-package resources are byte-identical to ticket 09's verified 325-resource wheel. Runtime, builder, checked-loader/archive and exact privileged-fixture inputs did not change; their applicable earlier proof remains reusable.

From outside the checkout, the installed Python executed:

```bash
"$proof/venv/bin/python" -I -B \
  "$checkout/tests/integration/local/native/retention/installed_retention.py" \
  --installed-site-packages "$proof/venv/lib/python3.14/site-packages" \
  --checkout-root "$checkout" --workspace "$proof/evidence"
```

This passed in **1.70 seconds**. All retention modules and public definitions resolve from the wheel. Real installed list/report preserve due and recorded status without locks or writes. Fresh-authority refusal, consumer locks, physical quota-blocked publication, partial deletion, reconciliation, unchanged original failures and new-review refusal pass. Audit/profile guards observed no external process, socket, signal or target-request effect. Only independently owned disposable histories and modeled visibility were created or retired.

The maintained `native_executable_fixtures/saved_report_inputs.py` published actual modeled transport/frontend originals through the foreground producer once. Installed Python then ran `native_executable_fixtures/installed_saved_reports.py` under `-I -B`, receiving the installed site-packages, exact originals and a separate workspace. It passed in **7.66 seconds**, including actual installed console report/list/export, canonical positive review, held-original protection, guarded retirement of the review and original captures, preserved approved composition and refusal of another review. Only the original publisher's quota membership ledger may change during child review publication; every original report/capture byte remains unchanged until intentional retirement. No target or Docker operation ran.

#### Exact final inventory and pending gate

The direct checker passes all **23** owned source/test/helper files. The largest owner is the installed fixture at **476 code lines**; the guarded operation has **474**. The removed source had 1,400 code lines under the same checker. Exact Bash inventories are:

```bash
owned=(
  src/batocera_gow/host/native/retention/{__init__,discovery,inventory,observation,operation,originals,policy,preview,protection,review,workflow}.py
  tests/integration/local/native/retention/{ownership_fixtures,test_policy_preview,test_retirement,test_saved_admission,test_quota,test_protection,test_descriptors,test_authorized_observation,test_refusal_failures,installed_retention}.py
  tests/integration/local/native/retention/executable_fixtures/retention_process.py
  tests/integration/local/native_executable_fixtures/installed_saved_reports.py
)
changed=(
  "${owned[@]}"
  src/batocera_gow/host/{cleanup,qualification}.py
  src/batocera_gow/host/native/{cli_saved,coordination,resource_context}.py
  src/batocera_gow/host/native/preparation/resources.py
  src/batocera_gow/host/native/recovery/operation.py
  src/batocera_gow/host/native/reports/{case_review,legacy_review,session_review}.py
  tests/integration/local/native/reports/{test_capture_review,test_qualification_retired}.py
  tests/integration/local/native/session/test_retention.py
  tests/integration/local/test_manual_cleanup.py
)
.venv/bin/python -B scripts/check_python_code_lines.py "${owned[@]}"
```

There are **37** surviving changed/added Python paths. Additional changed documents are this ticket, `docs/current/tooling.md`, `docs/standards/repo-layout.md` and `tests/README.md`. Removed paths are `src/batocera_gow/host/integration_retention.py` and `tests/integration/local/{test_integration_retention,test_native_retention_failures,retention_process_fixture}.py`. Literal import, executable/resource, argv/runpy/entry-point and maintained selector audits find no obsolete consumer. Session monkeypatches bind the scanner at `retention/workflow.py` and the operation class at `retention/operation.py`, preserving the same inputs.

Initial focused Ruff checks fixed import order/formatting and exposed missing public documentation and new executable-fixture style diagnostics. Those were fixed without suppressions or new installed dependencies; both final fixture lint/format and direct caps pass. A first installed invocation used the wrong command working directory and did not reach the fixture; the correctly addressed isolated run above passes. These tooling attempts are not behavioral failures or passing gates.

Independent final source and test-quality reviewers found no introduced correctness, security, maintainability or spec blocker. Follow-on review covers the installed review-to-retirement proof, namespace initialization and explicit exception assertions. No acceptance gate or original expectation was waived. Next, run explicit new-path hooks and the stable mandatory all-files gate under a finite 900-second deadline. No whole behavioral suite, known failure replay, privileged/root scenario, image build/pull/transfer, Docker, network/registry/live target, production cleanup, service/policy mutation, Git operation or hook activation ran.

### 2026-12-22 13:16 UTC

Ticket 10 is Done. Both original acceptance criteria have focused actual disposable-filesystem/process/protocol, real-caller and current noneditable installed host-command evidence. All 174 collection identities and original 41 test contracts/223 assertions remain preserved. Every one of the 23 owned source/test/helper files meets the cap. No retention implementation or oversized remainder is deferred.

The final explicit-path gate over all 37 changed/added Python paths and the four maintained documents passed unchanged in **33 seconds**. The mandatory all-files gate then passed unchanged in **146 seconds**, under one finite 900-second async command deadline, **178.93 seconds total**:

```bash
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/pre-commit run \
  --files "${changed[@]}" docs/current/tooling.md \
  docs/standards/repo-layout.md tests/README.md \
  docs/active/specs/python-structure/tickets/10-diagnostic-retention.md
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never \
  .venv/bin/pre-commit run --all-files
```

Ruff check/format, whole-project strict mypy, Basedpyright, Prettier and Detect secrets passed both selections. The all-files run also passed Alejandra, Statix and deadnix; the explicit selection had no Nix inputs. Neither run modified a file or activated a hook. Independent source and test-quality reviews, including the final installed-review extension, found no introduced correctness, security, maintainability or spec blocker.

The current 335-resource wheel, unchanged 53 checked inputs/135 protected resources, 79 focused passing case executions and both installed smokes remain applicable. No whole behavioral-suite pass, actual target deletion, successful privileged cleanup, builder/image/runtime qualification or physical client proof is claimed. None of those inputs or boundaries changed. No further permission, missing input, blocker or ticket 10 resume action remains.

This final edit changes only ticket status and evidence. It does not invalidate executable proof or require another whole gate; a narrow Markdown/secret check follows. Exact surviving and removed path inventories and all observed command scopes remain above.
