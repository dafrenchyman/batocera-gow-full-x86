# 01: Remove mandatory coverage enforcement

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Remove the numerical coverage floor and compulsory measurement/report receipts as acceptance dependencies. Migrate `pyproject.toml`, `scripts/check_python_coverage.py`, root `conftest.py`, `qualification_checks.LocalChecks`, qualifier/retained-review consumers and affected assertions together. Delete gate-only code rather than retaining a zero-percent checker or renamed measurement gate.

Keep explicit optional pytest-cov reporting. Reconcile current standards, tooling/test operations and affected lifecycle/agent references through their owning policy; preserve historical completed results, not an active eighty-percent requirement. Reuse [the coverage-owner audit](../research/behavior-based-test-audit.md#directly-found-mandatory-coverage-owners).

Required inputs are the current coverage/qualification callers and their behavioral tests. No prerequisite ticket or new image is required for this policy cutover. Coordinate shared qualification and guidance edits with their current owners.

Owner: implement-spec coordinator; verified terminal handoff. Optional-coverage policy, current instructions and all directly affected qualification/retained-review callers have cut over. Real behavioral failures and unsettled cleanup remain refusals. Explicit reporting against the actual root configuration passed without making measurement part of ordinary acceptance. Integrated hooks, explicit additions and final review passed; no native or publication outcome is claimed.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contract: [test simplification, standards and migration](../spec.md#test-simplification-standards-and-migration). The [final acceptance record](#progress) covers these checks; it does not claim native or publication acceptance.

- [x] Default behavioral pytest runs without mandatory coverage instrumentation or a numerical floor.
- [x] Fresh qualification accepts successful behavioral checks without coverage JSON, measurement-completeness checks or percentage receipts.
- [x] Retained review accepts a settled successful behavioral phase without coverage artifacts, but refuses a missing behavioral outcome or unresolved local cleanup.
- [x] A real behavioral failure still blocks qualification.
- [x] Missing or failed optional measurement cannot change an otherwise successful behavioral verdict.
- [x] Explicit pytest-cov reporting produces a report with the actual root configuration without becoming a default acceptance gate.
- [x] The standalone checker, compulsory hooks, gate-only tests and active enforcement callers are removed or migrated; historical results keep their original meaning.
- [x] Focused qualifier, CLI and retained-reader checks prove the cutover, and the final all-files and independent-review gates passed.
- [x] Current standards, testing instructions and qualification commands describe the same optional-report policy.

## Blocked by

None.

## Progress

### 2026-12-04 07:04 UTC

Removed default pytest coverage instrumentation, the numerical configuration, standalone checker and root receipt/combination hooks. LocalChecks now executes only behavioral pytest; retained qualification review validates the successful pytest outcome rather than requiring measurement files. Retired gate-only tests/fixtures, retained explicit pytest-cov reporting and reconciled current standards, lifecycle/workflow guidance and command documentation. Completed historical contracts and recorded results remain unchanged.

Under the installed Python3.14.0 environment, the focused optional-report/qualification selection finished with98 passed and12 failed in56.76seconds using a fresh owned basetemp. Optional real pytest-cov reporting, behavioral local success without measurement, ignored failed optional artifacts/parent reporting settings, actual behavioral failure barriers and retained-reader cases passed. The twelve failures reached the concurrently changing native preparation boundary before owned case allocation; they do not establish caller integration success. Ticket04 owns the new complete image identity/storage interface and shared Images/SessionWorld fixture migration. Its worker received the failed case/artifact location; no assertion was weakened or failing caller test rerun.

The installed `batocera-gow-qualify --help` returned0; ordinary invocation without authorization returned1 with the expected refusal. Neither command performed authorized native execution. Coordinator all-files/static verification and post-verification review remain unrun for this ticket. Next: settle ticket04's shared boundary, rerun the affected qualifier callers, then apply those final gates before checking the remaining criteria or marking Done.

### 2026-12-04 08:08 UTC

Recovered the twelve failed native-preparation callers and reviewed the removal of mandatory measurement across configuration, local execution, retained review and current policy. The removed checker and receipt hooks have no remaining active enforcement callers. Retained local review still requires the successful behavioral pytest result. Review found that it did not independently refuse an unresolved local cleanup outcome; focused retained-phase damage cases now cover this and missing behavioral results. Their execution and any required correction await the stable preparation/shared-fixture handoff.

The independent explicit-report test passed with `.venv/bin/python -m pytest tests/integration/local/test_optional_coverage.py -q --basetemp="$base/c"`, with `base` created by `mktemp -d /tmp/gow-c01-opt-XXXXXX`: 1 passed in0.37seconds. No native/qualifier callers were rerun against ticket04's unfinished boundary. Next, receive ImagePreparation's explicit handoff, exercise the new retained-phase regressions, fix any01-owned failures, then run the focused optional-report and image-qualification selection including all twelve prior failures. Shared static/all-files verification and integration review remain the coordinator's gates.

### 2026-12-04 08:13 UTC

After ImagePreparation's stable source/shared-fixture handoff, the new retained-phase selection produced2 passes and1 failure in1.97seconds. Missing behavioral results were refused, but an unresolved local cleanup result was accepted. Corrected the retained reader to require settled cleanup alongside successful pytest before admitting a passed local phase.

The final focused command `.venv/bin/python -m pytest tests/integration/local/test_optional_coverage.py tests/integration/local/test_image_qualification.py -q --basetemp="$base/c"`, using a fresh `mktemp -d /tmp/gow-c01-final-XXXXXX` base, finished with109 passed and4 failed in61.47seconds. All three new retained-phase regressions passed. The twelve earlier preparation-boundary failures now reached their intended scenarios, but four existing qualification cases failed their privacy assertion because ticket04's new local-storage observation copied an absolute artifact-directory path into the aggregate. Routed this source-level reporting regression to ImagePreparation without weakening assertions. The other eight previously failing callers passed, including parent-input barriers, native44 receiver handling and actual qualifier CLI partial-failure handling.

The installed CLI help succeeded and ordinary invocation without authorization refused with exit1. No live native execution occurred. Next, receive the storage-report correction and rerun the four affected qualification cases with a fresh short owned basetemp. Keep this ticket In progress until the coordinator's shared static/all-files gate and final integration review pass.

### 2026-12-04 08:21 UTC

Handed remaining integration verification to the coordinator as directed. ImagePreparation confirmed the privacy root cause and is separating raw preparation facts into the existing owner-only artifact while allowlisting aggregate fields. That correction and its final caller proof are not yet observed here.

This worker changed `src/batocera_gow/host/qualification.py`, `tests/integration/local/test_image_qualification.py` and this ticket. The retained reader now refuses unresolved local cleanup; added damage cases also prove refusal of a missing pytest result and missing exit code. The exact red command selected `test_review_revalidates_original_qualification_phase_authorities` with `-k 'missing-behavior or local-cleanup'`; it produced2 passes and the expected cleanup failure before the fix. All eleven retained phase-authority cases passed in the subsequent109-pass/4-failure selection, including these three cases. No shared hooks, type checks or live native operations ran.

The source/configuration/documentation cutover from CoverageCutover remains in place: `pyproject.toml`, `qualification_checks.py`, retained qualification review, optional-report and qualification tests, root and testing READMEs, current tooling, shared/Python/layout standards and implementation/lifecycle guidance. Gate-only checker, root coverage hooks and receipt-only fixtures/tests were removed; completed historical evidence was preserved. Next, complete the shared01/04 caller proof after the privacy correction, then coordinator static/all-files and integration review. Remaining unchecked criteria are not waived.

### 2026-12-04 08:57 UTC

Removed `tests/integration/local/test_optional_coverage.py`, which made default behavioral selection depend on pytest-cov reporting from an independent synthetic project. Removed its unreferenced helpers `tests/integration/local/coverage_executable_fixtures/application.py`, `tests/integration/local/coverage_executable_fixtures/consumer.py` and `tests/integration/local/coverage_executable_fixtures/__init__.py`. Repository-wide literal-path inventory found no other consumer of that fixture directory; language-server references for its consumer test found only its definition, with indexing still incomplete. The maintained qualification tests use the separate `qualification_executable_fixtures` directory, which remains unchanged. No replacement marker, skip, hook or reporting utility was added.

Ran `.venv/bin/python -m pytest tests/integration/local/test_image_qualification.py::test_local_success_does_not_require_optional_measurement 'tests/integration/local/test_image_qualification.py::test_qualification_runs_real_local_gate_and_maintained_native_service[local]' tests/integration/local/test_image_qualification.py::test_review_revalidates_original_qualification_phase_authorities -q --basetemp="$base/c"` after creating `base` with `mktemp -d /tmp/g01-XXXXXX`. All14 cases passed in7.21seconds. These exercise actual LocalChecks behavioral children with absent/failed optional reports, a real failed behavioral gate, and strict retained pytest/cleanup authorities. The four coordinator-passed qualifier/privacy callers were not rerun.

The prior synthetic report-test passes above do not establish optional reporting against this project's configuration. The coordinator owns that explicit root-configuration smoke and the pending shared static/all-files and final review gates. Status remains In progress.

### 2026-12-04 09:27 UTC

Coordinator gate: the four preparation/privacy callers passed, and ticket04's final160-case selection covered them again after its standards refactor. The14 policy/retained-reader cases passed after removing the synthetic reporting test. The final `uv run --frozen --no-sync pre-commit run --all-files` passed every configured hook, including mypy and Basedpyright; explicit Ruff/check-format, Prettier and secret hooks also passed86 touched paths, covering additions omitted by Git-based discovery. The complete log is `/tmp/ig-static-jfd34jke/hooks-final.log`; this record retains the observed result independently of that temporary log.

Explicit root-configuration smoke used `COVERAGE_FILE` under an owned private temporary directory and `uv run --frozen --no-sync pytest -q tests/unit/runtime/test_project_debug.py::test_policy_defaults_off_and_accepts_only_explicit_selections --cov=batocera_gow.runtime.project_debug --cov-branch --cov-report=json:/tmp/ig-optional-kQ11vb/report.json` with an isolated basetemp and umask077. All3 cases passed; the report recorded23 of68 executable lines, without a numerical acceptance failure. This is deliberately requested optional measurement, not a default test or receipt dependency.

Read-only final correctness/security/maintainability review found no evidenced01 blocker. Current instructions have no links to the deleted coverage checker/test/helpers. Historical audit observations retain their meaning, with removed-source references linked to this retirement evidence. All ticket01 criteria are verified; Done. This supplies the policy prerequisite to ticket16, not its missing runner/preservation inputs.
