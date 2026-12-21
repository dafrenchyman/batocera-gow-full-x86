# 16: Review and compose saved packaged integration results

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Implement maintained visual `review`, explicit read-only `report --from-run PATH --from-run PATH --require all` or a declared subset, and explicit safe summary export through current native/qualification/publication readers.

Required inputs are ticket01's optional-coverage acceptance, ticket05's actual versioned manifest/reached-stage evidence/cleanup records and ticket15's supported preservation semantics. Accept explicit origins only, with exact immutable image/build/selection, packaged/no-override mode, case contract, target/dependency/parameter/private-media context. Do not scan for the newest green result.

Whole complete compatible cases may contribute from otherwise failed runs only when their shared prerequisite/ownership/health/cleanup context is valid. Never splice lifecycle stages or repair failed cases. Visual review needs retained required captures and meaningful content judgments by operator or agent. This ticket owns consumer compatibility that retirement subsequently needs. The parent and [saved-result follow-up](../research/ticket10-followup-late.md) define strict limits.

[Ticket15](15-pulse-preservation.md) wires the shared Pulse comparison into
the existing `report` and `review` readers and exercises the retained Canary
case. This ticket uses that result for broader saved-result acceptance
without adding a second rule or requiring ticket16 to finish first.

Both exact packaged matrices passed saved composition. The saved
reader, visual review, qualification consumer and public export
have verified inputs for ticket 17. The older ineligible Canary
record remains unchanged.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contracts: [validation of saved packaged cases](../spec.md#validation-of-saved-packaged-cases) and [review/private evidence](../spec.md#review-private-storage-and-automatic-retention). Required inputs include the current manifest/report producers from05, logical audio proof from15 and actual compatible packaged cases with settled original context.

- [x] Explicit sources establish compatible selected or full inventory coverage through the same manifest as fresh execution; missing, blocked, failed, not-run and review-pending entries do not pass.
- [x] Exact image/build/selection, case version, target/dependency/parameter/private-media context and packaged no-override attribution are checked. Unknown or incompatible records refuse.
- [x] Compatible whole cases from failed groups contribute only with validated original shared prerequisites, ownership, health and cleanup. A green case row cannot override an unresolved shared failure.
- [x] Saved `report` and `review` use ticket15's shared Pulse rule. Complete original evidence is still required and cannot be replaced with an annotation, new target observations or a rewrite of the original result.
- [x] Conflicting origins and partial/failed lifecycle splices refuse. Exact original origins and unrelated failures are retained without a newest-pass scan or rewrite.
- [x] Operator or agent records exact image/case/capture identity and actual required content judgment. A valid PNG alone is not review.
- [x] Required available captures remain review pending until judged. Missing/retired or different captures and an automated behavioral failure cannot be repaired by approval.
- [x] Saved composition refuses unexpectedly missing evidence and does not turn missing original bytes or changed inputs into new acceptance. Ticket17 owns verification of the supported prior-completion retirement path after this ticket's consumer handoff, not a prerequisite for this ticket.
- [x] Report/list/composition are read-only, with no new container, media read, write, deletion, retry or authorization. `run all` remains fresh.
- [x] Explicit safe summary export exposes only approved shareable fields, not raw private captures, media paths, environment or errors.
- [x] Actual producer/retention/reducer/qualification fixtures and real compatible packaged cases exercise the path without mandatory coverage artifacts. Docs distinguish reuse from independent publication/operator gates.

## Blocked by

- [01: Remove mandatory coverage enforcement](01-optional-coverage.md)
- [05: Cut over to the shared foreground integration command](05-shared-integration-runner.md)
- [15: Discover logical audio endpoints and compare resource semantics](15-pulse-preservation.md)

## Progress

- 2026-12-06 11:31 UTC — Implemented explicit saved-origin validation/composition, canonical content-review records and public-summary export in the maintained report/evidence/reducer/review readers. `report --from-run PATH` is repeatable; `--require` uses the current manifest and contributes whole originally passed cases only. Original failures, raw health operands, private origins and unsettled/missing/pending evidence remain authoritative. Current report/context schemas are3/2; exact target, selection, dependency, packaged/no-override and private-media bindings are checked without a live query or media browse. Explicit saved qualification retains its separate independent phase effects; report/list/composition do not start qualification.
- Corrected two retained-consumer defects exposed by actual producer artifacts: report dictionaries serialized with sorted keys are joined by canonical case ID rather than mapping iteration order, and a selected receiver's typed replay reconstructs its manifest-declared receiver selector rather than claiming the full five-receiver recipe. Source fixtures now model actual create environment in inspection instead of reconstructing stale flags or duplicating a selected receiver key. Consumer refusals cover unknown/lost evidence, strict scalar types, incompatible/multiple origins, assessment forgery, incomplete original audio facts, failed sibling cases and pending/missing visual proof.
- Observed source/orchestration checks: `uv run --frozen --no-sync pytest -xq -p no:cacheprovider tests/integration/local/test_legacy_review_boundary.py tests/integration/local/test_image_qualification.py -k 'review' --basetemp /tmp/g16-resume.OzZB59/t` exited0:20 passed,91 deselected in29.10s. Raw proof: `/tmp/g16-resume.OzZB59/stdout` and `/tmp/g16-resume.OzZB59/stderr`. The resumption fixture explicitly models the existing native component boundaries with schema0/fixture_only outcomes; strict current readers refuse those outcomes. This proves no-phase-replay/promotion/origin orchestration, not native renderer acceptance. The legacy-schema refusal starts with a real retained Coordinator/control-child/filesystem case, not a handwritten passing session.
- Focused F/E9 and `mypy --follow-imports=silent` passed for the six saved-consumer/qualification modules and three owned test modules: `/tmp/g16-sourcefreeze.WYvucj/{ruff,mypy}.{stdout,stderr}`; mypy reported9 source files without issues. Earlier `/tmp/g16-final.3W77pt`24-pass proof preceded the schema2/new12 cutover and is historical, not current visual acceptance. Intermediate refusals and fixture corrections remain observable at `/tmp/g16-strictfinal.Pyn5Tc` and `/tmp/g16-finaltail.Q2SWFx`; no failed command is represented as a clean pass.
- Final strict saved-consumer command: `uv run --frozen --no-sync pytest -q -p no:cacheprovider tests/integration/local/test_saved_integration_results.py --basetemp /tmp/g16-saved-final.slavvn/t` exited0:30 passed in21.47s. Raw proof: `/tmp/g16-saved-final.slavvn/stdout` and `/tmp/g16-saved-final.slavvn/stderr`. This covers actual retained producer/reducer/composition trees, failed-run compatible siblings, strict original Pulse recomputation, context/origin refusals, explicit saved qualification, public export and no-effect CLI paths. It is source/fixture acceptance only; the native visual/package gates below remain unmet.
- Remaining acceptance gates are explicit: actual compatible packaged producer origins and successful current visual review await08/06/09 and12's retained native resolution evidence; source fixtures are not those gates. No Docker, SSH, build, native, private-media browse, publication or deletion effects were performed by16. Ticket17's compact retirement receipt is not yet understood by these consumers; missing original bytes still refuse, and no destructive enablement follows from this source proof. Interface and ownership handoff: `local://ticket16-saved-consumer-interface.md`. README and tests/README documentation were updated, then released to06; ticket remains In progress pending actual packaged/native and parent verification.

### 2026-12-06 11:59 UTC

Corrected the five saved-proof defects without new target/media queries or original-artifact writes. Every direct saved report now validates applicable original shared prerequisites, ownership and full service/Pulse operands. One bounded admission context separates structural report DFS from shared-parent DFS, rejects self/cyclic/excessive parents and admits legitimate children sharing the same original parent. Optional evidence references use the same containment helper before native consumers open them. Canonical review schema2 uses explicit operator/agent content attestations and the existing shared Xenia fresh/cold rendering/controller-response and xemu selected-guest-versus-BIOS rules. Canonical review pins its exact original source report and compares full bounded retained PNG bytes; applying a review also compares against the actual original session case before copying. Child publication excludes another owner's retirement/registration metadata.

Observed final integrity command: `uv run --frozen --no-sync pytest -q -p no:cacheprovider tests/integration/local/test_saved_proof_integrity.py --basetemp /tmp/g16-integrity-final.El6ojQ/t` exited0 with19 passed in32.32s. Raw stdout/stderr are `/tmp/g16-integrity-final.El6ojQ/{stdout,stderr}`. The actual Coordinator/control-child/filesystem fixtures prove direct-reader, direct Qualifier and review-entry refusal of missing/invalid shared proof, no outside-private-file open for absolute/traversing optional references, controlled parent-cycle/depth refusal, valid shared-parent DAG admission, reducer refusal of nonattested review and full-byte refusal of a different valid same-dimension/same-size PNG. The adversarial review child remains derived from an actually failed frontend original; this test does not promote that original or claim native visual acceptance.

Observed affected-caller command: `uv run --frozen --no-sync pytest -q -p no:cacheprovider tests/integration/local/test_saved_integration_results.py tests/integration/local/test_xenia_host_review.py::test_review_requires_independent_fresh_and_cold_render_and_response tests/integration/local/test_xemu_host_review.py::test_xemu_review_requires_selected_guest_and_all_machine_gates --basetemp /tmp/g16-integrity-callers.fmSNCL/t` exited0 with53 passed in28.57s. Raw stdout/stderr are `/tmp/g16-integrity-callers.fmSNCL/{stdout,stderr}`. Existing complete valid cases still compose, failed siblings and exact origins remain unchanged, and specialized judgment rules remain enforced.

Observed final source commands: `uv run --frozen --no-sync ruff check --select F,E9 src/batocera_gow/host/integration_report.py src/batocera_gow/host/integration_evidence.py src/batocera_gow/host/integration_results.py src/batocera_gow/host/integration_review_session.py src/batocera_gow/host/native_review_judgments.py src/batocera_gow/host/native_matrix.py src/batocera_gow/host/qualification.py tests/integration/local/test_saved_proof_integrity.py tests/integration/local/test_saved_integration_results.py` and the identical path list under `uv run --frozen --no-sync mypy --follow-imports=silent` both exited0. Mypy reported9 source files without issues. Raw results are `/tmp/g16-integrity-final-types.Z3aVtq/{ruff,mypy}.{stdout,stderr}`. No global formatter, whole-project check or all-files hook ran against other workers.

Earlier regression attempts failed honestly: the first parent fixture supplied incompatible legacy integrity inputs, and its next attempt invoked cases outside canonical manifest order. Correcting the actual fixture configuration/order produced the valid shared-parent result. The optional-reference test initially mutated a detached decoded-record copy rather than the retained row; binding the changed reference into that row exposed the intended production refusal. Their raw failures remain at `/tmp/g16-integrity.ifbniO`, `/tmp/g16-integrity-next.LcTUOB` and `/tmp/g16-integrity-tail.YOs348`; no failed command is counted as a clean pass.

The current modeled frontend still lacks genuine required resolution proof and remains failed. Fully valid canonical review/apply success and actual packaged/native visual acceptance await12/08/06 origins; no GPU, helper, resolution or content approval was fabricated. No Docker, SSH, build, registry, private-media browse or production deletion effects were performed by16.17's source receipt hooks remain preserved, but its complete consumer/mutation proof and additional direct qualified-input hook are separate pending gates before destructive enablement.06 merged the structured canonical-review documentation and04 merged the CLI's structured judgment preservation. API handoff: `local://ticket16-saved-consumer-interface.md`.

### 2026-12-06 23:21 UTC

SavedFixtureStatic completed the static-only cleanup of `test_saved_integration_results.py`, `test_saved_proof_integrity.py`, `test_image_qualification.py` and `test_legacy_review_boundary.py` under `tests/integration/local/`. Imports, formatting, docstrings, keyword-only boolean test parameters and split assertions now satisfy configured Ruff ALL. A cohesive partial-inventory assertion retains every original backend check; explicit context mutations retain every refusal variant. The parent-input fixture's finite inventory and explicit manifest injection remain unchanged. Shared-proof admission, contained optional references, parent traversal bounds, case-specific attestations, complete original capture bytes and exact-image/development-mode assertions remain intact. Main approved narrow annotations for pytest fixture registration, direct private-reader refusal and callbacks matching the actual seven-keyword resumption contract. No product source or other fixture was edited.

Final checks after the last test edit all exited0: configured `ruff check` and `ruff format --check` on all four complete owned files, plus strict `mypy --follow-imports=silent` on those files and the seven read-only host modules `integration_report.py`, `integration_evidence.py`, `integration_results.py`, `integration_review_session.py`, `native_preparation.py`, `qualification.py` and `qualify.py`. Ruff reported no findings, formatting reported four already formatted files and mypy reported eleven files without issues. Final raw proof is `/tmp/g16-saved-static-proof.I0Xxx2a8/{ruff,format,mypy}.{stdout,stderr}`. Earlier final-check attempts exposed a long docstring and misplaced fixture annotation, then an import-group ordering issue; both were corrected before this clean result. Their failed outputs remain at `/tmp/g16-saved-static.hvGu0ZCg` and `/tmp/g16-saved-static-final.HrlGwVNo`.

No behavioral tests, native execution, Docker, SSH, builds, services, registry operations or Git operations ran in this tranche. Frontend fixtures without genuine `resolution-contract.json` remain failed and unreviewable; no receipt or approval was fabricated. Ticket status remains In progress. Ownership of the four fixtures returns to Main for integrated verification and the remaining actual packaged/native/visual acceptance gates.

### 2026-12-06 23:30 UTC

SavedConsumerStatic completed behavior-preserving static cleanup in `native_review_judgments.py`, `qualification_checks.py` and `qualify.py`. Exception text now uses local message variables; long expressions/help text and existing formatting follow Ruff. Main approved three local TRY301 annotations in remote parent artifact retention. They preserve per-file refusal collection, cumulative byte accounting, the original first exception and secondary notes, and publication of the runner receipt before refusal. No exported API, caller, test, attestation requirement, capture-byte comparison, manifest selection, mandatory parent pytest invocation or partial-report behavior changed.

Final configured Ruff ALL and format checks passed on all three complete owned source files. Strict `mypy --follow-imports=silent` passed on nineteen files: those sources, six read-only direct host consumers and ten read-only qualification, native-preparation, execution-context, parent-input, saved-result and specialized review test modules. Final raw proof is `/tmp/g16-saved-consumer-static-final.dZHGN7jG/{ruff,format,mypy}.{stdout,stderr}`. The initial final-check attempt found one formatter-produced overlong exception string; splitting its unchanged text resolved it before the final passing checks.

No behavioral tests, native execution, Docker, SSH, builds, compiler/image/registry/service actions, Git operations or user-output cleanup ran. Source ownership returns to Main. Status remains In progress; integrated acceptance and actual packaged/native/visual gates remain Main's next actions.

The [ticket 05 final compositions](05-shared-integration-runner.md#progress)
passed `report --require all` on both exact images. v44 joined
whole cases from a failed aggregate with three separately reviewed
whole replays and their own context. The private reader matched every
original path, including the twelve parent-input case paths through
their owning session. The earlier failed rows remain unchanged.

An explicit `report --export-summary` from the actual reviewed
v43.1 Canary case passed and wrote the same allowlisted JSON as
stdout, without private capture, media, origin or error fields.
The scoped saved-result, proof and qualification check passed 35
cases and found one stale Pulse-review fixture: it attested only
the first image of the now seven-image v44 frontend contract.
The corrected fixture passes both the healthy measured-latency
case and the protected-route refusal. The reader and its evidence
requirements did not change to make the tests pass.

Final Ruff lint and format passed on the changed fixture. Final
`pre-commit run --all-files` passed all nine hooks. No target query
or image rebuild was needed.
