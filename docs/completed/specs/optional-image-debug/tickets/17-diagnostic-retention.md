# 17: Retire private integration evidence with bounded expiry

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Implement automatic owned retention at authorized workflow start/finalization, between cases and review/cleanup operations. Retire successful reviewed bulky bytes when no active qualification/publication needs them; failed/unreviewed eligibility defaults to three days regardless of free space. No scheduled service.

Required inputs are ticket06's owned snapshot/non-use context and ticket16's strict retained-review/qualification/publication consumers. Migrate all affected consumers to supported durable completion/review/retirement records before enabling destructive retirement. Reuse the private artifact owner and applicable reference/resource checks, not build-output retention as a diagnostic policy.

Protect actual active operations, reconcile stale ownership, and keep only compact records required by retained consumers. Unclosed crashes use last durable activity only after safe actual reconciliation and keep unknown end time explicit. Commit required intent/completion records before deletion and observed outcome afterward. [Artifact lifetime research](../research/artifact-lifetime-and-limits.md) supplies existing seams.

Tickets [06](06-development-snapshots.md) and [16](16-saved-case-review.md)
supplied the original resource and exact-image consumer inputs. The original
SSH recovery and the fresh whole development run
`5df0e6965410469e867a86f46966dcb0` establish actual settlement and non-use.
Ticket 17 exercised retirement only on owned disposable evidence. It does not
authorize sweeping an existing diagnostic history.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contract: [review, private storage and automatic retention](../spec.md#review-private-storage-and-automatic-retention). Verification and operational limits are recorded in [Progress](#progress).

- [x] Reviewed successful bulky evidence retires only once no active qualification/publication operation requires it.
- [x] Failed and unreviewed runs become eligible at the positive finite interval, three days by default, including when disk space is ample.
- [x] Unclosed runs preserve unknown end time. Last durable activity is used only after actual stale-owner/resource reconciliation; incomplete timing/use visibility protects the resources.
- [x] Actual active owners, snapshots and consumers stay protected. Foreign data, symlink escapes and unknown references are not adopted, and failed deletion stays explicit.
- [x] Valid exact-image prior-completion records preserve their established meaning through qualifier, review and publication consumers. Unexpected loss or unknown/corrupt records refuse; retired captures cannot approve unfinished review or a changed image.
- [x] Required completion/retirement records are durable before deleting bytes. A failed publication blocks deletion; interrupted intent and observed deletion outcome are reconciled distinctly.
- [x] Necessary compact records remain usable after rollover without unlimited histories. Protected leftovers that prevent a quota being met refuse new work.
- [x] Authorized workflow start/finalization, between-case settlement and effectful review/cleanup trigger the supported pass. Read-only report/list show eligibility without mutation; no idle scheduler is added.
- [x] Fake-clock and small owned-directory/process/consumer checks establish expiry, privacy and interrupted recovery. Operations docs distinguish eligibility, delayed cleanup and actual retirement.

## Blocked by

- [06: Stage coherent local and remote development snapshots](06-development-snapshots.md)
- [16: Review and compose saved packaged integration results](16-saved-case-review.md)

## Progress

### 2026-12-06 12:20 UTC

The private publisher now supports original owner registration, current known-publication inode records and effectful reopening without resetting actual quotas. The isolated retention owner implements the finite three-day policy, completed-review receipts, durable pre-delete intent, truthful partial/interrupted outcomes and actual-reference protection. Required retirement records must also match the original publisher's inode inventory; an adjacent annotation is not authority. Existing report/reducer/family consumers have initial exact-image prior-completion hooks, but the coordinated consumer cutover is not complete.

`uv run --frozen --no-sync pytest -q -p no:cacheprovider tests/integration/local/test_integration_artifact_failures.py --basetemp /tmp/g17-publisher.ZoxyQk/t` passed30 tests in0.76seconds. The publisher baseline covers stream/quota peaks, failed publication/deletion, path replacement and exclusive original bytes. New owned retention fixtures passed16 cases before a test-only FIFO barrier incorrectly waited on the scanner's second snapshot. After making that barrier single-use, the affected FD-reuse case and three remaining process/ownership cases passed in2.00seconds. Raw outputs are `/tmp/g17-publisher.ZoxyQk`, `/tmp/g17-owned-core.jL61H7` and `/tmp/g17-owned-tail.wuaUDB`.

These are source/isolated-filesystem/process results, not native retention authority or completed ticket acceptance. Successful-case retirement proof was deliberately excluded while16's five integrity defects were corrected. Remaining work is the full consumer and copy-origin cutover, original-resource observer/hook integration after06's staging freeze, final focused consumer checks and the18 handoff. Global/native acceptance and existing-output deletion remain unperformed.

### 2026-12-06 14:20 UTC

The frozen publisher checkpoint now records schema2 original parent/run quota owner identities, case budget keys, random owner tokens, immutable control pins and original limits. Reopening a nested publisher restores actual shared run/sibling/case usage instead of resetting to the leaf. Schema1 effectful reopening refuses; existing records remain unchanged. Current constructors and ordinary publication/close APIs remain compatible.

Retention now locks the original shared run as well as the leaf, visits nested owners in postorder and refuses unexpected missing originals. Scanner exemptions verify the actual exclusive lock on each exact open file description, not just a PID/inode entry. Other descriptors, stopped binds, changed controls and unknown visibility remain protected. A current unrelated publisher shares the already-held quota descriptor for its bounded exemption; its unheld quota FD is not misrepresented as locked.

The maintained Coordinator transport producer now passed exact-image prior-completion retirement, strict report/reducer admission and read-only composition after16's integrity corrections. All30 retention cases passed across the final two tranches:25 successful cases in `/tmp/g17-schema2-final.zAp5iV`, then the remaining5 after correcting missing-member error classification in `/tmp/g17-schema2-rest.isixru`. The latter also passed the30 original publisher tests and62 default scanner tests:97 passed in6.71seconds. Ruff F/E9 passed9 scoped files; strict mypy passed7 source files and then both subsequently changed files.

The final successful focused command was:

```bash
uv run --frozen --no-sync pytest -xq -p no:cacheprovider \
  tests/integration/local/test_integration_retention.py::test_missing_parent_context_refuses_effectful_reopen \
  tests/integration/local/test_integration_retention.py::test_schema1_registration_is_not_new_quota_authority \
  tests/integration/local/test_integration_retention.py::test_only_the_held_open_description_can_be_exempted \
  tests/integration/local/test_integration_retention.py::test_unexpected_missing_original_bytes_are_not_called_expired \
  tests/integration/local/test_integration_retention.py::test_partial_nested_deletion_reopens_with_all_actual_remaining_bytes \
  tests/integration/local/test_integration_artifact_failures.py \
  tests/integration/local/test_output_references.py \
  --basetemp /tmp/g17-schema2-rest.isixru/t
```

This is source and isolated filesystem/process proof only. The complete current API, raw proof paths and remaining integration gates are recorded in `local://ticket17-retention-interface.md`. Remaining work is all specialized/apply-review/qualification consumer lifetimes and origins, fresh-authority readonly original-resource inspection with compact necessary original pins, actual authorized hooks, final caller checks and the18 handoff.11 also reported a failed Xenia collection leaking `ENV_VALUE=must-not-be-retained`; its raw failure is `/tmp/g11-sdl.sGpw2Y/focused-tests-owned.log:4-198` and remains unresolved. Its legacy review fixture must migrate to genuine current producer records rather than weaken the schema3/cleanup gate. Native image/visual acceptance, Docker/SSH effects, existing-output deletion and global verification remain unperformed by17.

### 2026-12-06 20:09 UTC — host consumer and native-resource integration

The remaining host source cutover is implemented: specialized/current review and effectful qualified-input/qualification consumers hold original owner locks; current qualified inputs are revalidated inside those guards. Saved review/copy paths preserve external exact approved origins and exclude owner/retirement metadata. Read-only report/list/composition and public loaders still create no locks, owners, state or target/media queries. No new review, changed-image result or failed-case promotion can use prior retirement.

Native start/finalization, between-case and explicit review/cleanup hooks now use the maintained fresh-authority resource observer. Original case/token/state/root/target-machine identities, settled resource IDs, frozen snapshots and parent-input pins are durably retained before mutable claims disappear. Missing historical authority or incomplete Docker/kernel/process/bind/mount visibility defers. The exact-snapshot callback repeats non-use immediately before unlink; it preserves the strict default and rejects matching deleted aliases. The original publisher/quota/scanner schema2 ABI stayed frozen for ordinary image builds.

The failed Xenia structured-report privacy bug is fixed entirely on the host. Unsupported environment/config dictionaries are projected away even for failed/opaque reports, without replacing original causes, errors or required raw stdio. The Xenia/Xemu focused family tranche passed within the131 successful cases in `/tmp/g17-family-tail.SZweEI/pytest.log`. Historical review fixtures are explicit schema1 component tests, not fabricated current native/visual qualification. MrBoom's stale flat-report fixture and top-level failure expectation were migrated to that explicit historical seam/current per-case failure shape.

The actual06 SSH `E2BIG` was fixed through the maintained checked stdin source-frame precedent, not larger argv/compression/private launchers. Control, provider-observation and image-stream paths all use `control_prefix()` while preserving their subsequent JSON/GOWIMG1 framing, deadlines, exit/EOF proof and sole pipe ownership. Successful focused tranches are `/tmp/g17-framed-final.OGWn74` (24 before an unrelated recovery fixture failure), `/tmp/g17-framed-callers.wH9fwJ` (29 before a stale provider fixture failure) and `/tmp/g17-framed-tail.CPnkZd` (remaining3). These are56 successful cases across tranches, not one combined run.

Original recovery now carries the exact persisted `retention_original` envelope. Development allocation and post-upload owner/freeze records remain separate original epochs; they are never relabeled as a newly observed original. Already-absent state requires actual repeated pinned absence and full resource non-use, not blanket ENOENT success. `reconciliation-resources.json` records actual remote outcomes before local workspace/namespace cleanup; checkpoint publication failure blocks subsequent local mutation and yields incomplete status. The parent supplied06's frozen51-case nsfs recovery proof, preserving strict malformed/matching-device refusal.

Focused source/isolated filesystem proof:

- `/tmp/g17-observer-final.sPCArN/pytest.log`:38 passed,3 actual-root skips in1.35s after correcting canonical mount backing-path probing.
- `/tmp/g17-upload-epoch-final.BBocfT/pytest.log`:64 passed,3 actual-root skips in2.22s for original allocation/post-upload absence reconciliation.
- `/tmp/g17-absent-host.ER7meN/pytest.log`:56 recovery callers passed in10.86s, including original-envelope identity mismatches and durable pre-local cleanup checkpoint.
- `/tmp/g17-mutation-final.pLbJ8i/pytest.log`:10 passed in26.48s for actual retained producer behavior/cleanup/contract/probe corruption, host two-epoch projection and original cleanup-envelope guards.
- `/tmp/g17-final-lifecycle.wHhs9h/pytest.log`:8 passed in15.15s for three-day expiry with abundant space, actual prior-completion admission, failed required publication/deletion, separate original upload projection and failed/chained qualification refusal.

The final mutation checks exposed a missing independent root-raw read, now corrected in the central host transport consumer; the root-missing and consumer-changed controls then passed in `/tmp/g17-root-guard.JxS7SE/pytest.log` before a separate fixture-copy mutation bug was corrected. That fixture now writes changed rows/cleanup back into the report instead of mutating `record()` copies. No product gate was weakened.

The final successful lifecycle command was:

```bash
uv run --frozen --no-sync pytest -xq -p no:cacheprovider \
  tests/integration/local/test_integration_retention.py::test_three_days_expires_with_abundant_capacity_and_preserves_original_failure \
  tests/integration/local/test_integration_retention.py::test_actual_saved_producer_retirement_retains_prior_case_not_new_review \
  tests/integration/local/test_integration_retention.py::test_failed_required_publication_never_deletes_associated_bytes \
  tests/integration/local/test_integration_retention.py::test_failed_deletion_is_partial_and_never_becomes_completed_cleanup \
  tests/integration/local/test_integration_retention.py::test_resource_observer_keeps_original_allocation_and_saved_upload_separate \
  tests/integration/local/test_image_qualification.py::test_review_keeps_unrelated_component_or_local_failures_blocking \
  tests/integration/local/test_image_qualification.py::test_review_rejects_chained_derived_qualification \
  --basetemp /tmp/g17-final-lifecycle.wHhs9h/t
```

Broader batches were stopped rather than repeated as slow checks: `/tmp/g17-qualified-recovery.u0s165`, `/tmp/g17-remaining-callers.DL9QoG` and `/tmp/g17-retained-final.7YjdAE` reached their deadlines without a final suite result. Their progress markers are not claimed as complete passes. A check launched before the shared runtime handback hit14's transient mounted-media indentation error (`/tmp/g17-qualified-tail.blzbn7`);14 subsequently returned a coherent frozen module.05's unused selection-argument cutover and all real host callers were migrated together; no compatibility shim remains. The three supplied strict caller typing errors in parent-input/native-transfer tests are corrected at their real defining/sequence/dictionary boundaries.

README and tests/README now document triggers, finite expiry, original-origin reuse, quotas, truthful deferral and no idle-time deletion guarantee. `local://ticket17-retention-interface.md` is the source/API handoff18. These results authorize no actual output retirement, visual/native acceptance, Git/registry/publication or production effects; Main retains independent final review and any explicit operational grant.

The public native observer's final two-epoch proof passed78 cases with3 actual-root skips in3.14s (`/tmp/g17-public-epoch-final.fV7GHD/pytest.log`); after test-only typing corrections, the11 affected cases passed in0.46s (`/tmp/g17-public-epoch-typefix.GLSpwq/pytest.log`). Full public namespace/global protection and exact original-machine binding remain intact; neither intentional SSH identity channel nor the no-shared-container readonly root projection is mistaken for new original authority. The source acceptance boxes above describe isolated behavioral proof. Status is **In review** for Main's independent final review; it is not an operational deletion grant.

### 2026-12-06 20:15 UTC — coherent handoff

After the last source edit and05/14/04 handbacks, scoped Ruff F/E9 passed14 host files; strict mypy passed those14 plus the two migrated caller test files. The final actual filesystem/recovery and host observer batch passed57 tests in10.91s. Raw logs are `/tmp/g17-handoff-final.1I8XwR/{ruff,mypy,pytest}.log`; no global suite result is claimed.

```bash
uv run --frozen --no-sync ruff check --select F,E9 \
  src/batocera_gow/host/{native_integration,native_preparation,integration_retention,integration_recovery,integration_review_session,qualification,native_payload,native_delivery,renderer_provider_observation,native_remote,development_remote,integration_evidence,integration_results,integration_report}.py
uv run --frozen --no-sync mypy --strict \
  src/batocera_gow/host/{native_integration,native_preparation,integration_retention,integration_recovery,integration_review_session,qualification,native_payload,native_delivery,renderer_provider_observation,native_remote,development_remote,integration_evidence,integration_results,integration_report}.py \
  tests/integration/local/{test_parent_input_gate,test_native_transfer}.py
uv run --frozen --no-sync pytest -xq -p no:cacheprovider \
  tests/integration/local/test_integration_recovery.py \
  tests/integration/local/test_integration_retention.py::test_resource_observer_keeps_original_allocation_and_saved_upload_separate \
  --basetemp /tmp/g17-handoff-final.1I8XwR/t
```

06 received the coherent whole native/payload/development/recovery/preparation freeze for Main's original independent-cleanup lease only. No new native case, actual user-output pruning or production effect is implied. All source windows are returned to Main after that coordinated freeze; the remaining gate is independent review/operational authorization, not an unfinished source hook.

### 2026-12-06 20:29 UTC

RetirementReviewFixes owns the source-only correction of four review findings. The scanner wrongly extends a leader descriptor exemption to independently opened thread descriptors; interrupted completion without intent can publish a new intent after unexpected original loss; a closed SDK workflow remains pinned solely by its live creator; and nonretired qualified-input loading bypasses full saved shared-health admission. These findings are accepted defects, not successful prior verification. Criteria24–26 remain unchecked and Status remains In progress.

The original06 SSH case passed, but its outer cleanup failed. Independent cleanup subsequently removed the original remote reservation and frozen snapshot; repeated cleanup still rejects the allocation epoch's matching supplementary freeze pin while its development snapshot remains null. Existing unit tests manually removed state instead of exercising the complete maintained first-retirement/repeated-cleanup sequence. Before Main releases06, add that public producer/consumer regression using actual generated DevelopmentSnapshot mounts, immutable allocation and post-upload records, and exact matching freeze pins. Replaced, foreign and unknown references must still refuse. Original failed reports remain failed; independent cleanup owns its own report. No Docker, SSH, registry, production, Git or actual user-output deletion effects are authorized for this worker.

Next, implement all four corrections and the public repeated-cleanup proof, then run one focused affected batch plus full owned Ruff/check-format and strict mypy. Main owns independent review, global integration and any06 operational grant. Ticket18 dispatch remains held.

### 2026-12-06 20:41 UTC

All four reported source defects are corrected. Thread descriptors no longer inherit leader exemptions without proof of their own open description. A completion with no intent must re-admit every unchanged original before publishing its first intent. Closed unended SDK owners use actual released locks and fresh resource/reference reconciliation instead of an indefinite creator-PID pin, preserving unknown end time. Qualified inputs now undergo full current saved-run/shared-health admission on both retired and nonretired routes, repeated under lifetime guards before effects.

The public regression now creates a real `DevelopmentSnapshot`, generates its complete mount set, uploads and freezes through maintained dispatch, retires the actual snapshot, and invokes `reconcile_run` twice against the same saved post-upload context. First cleanup removes the original reservation; second cleanup proves pinned absence with both resources gone and the allocation's identical supplementary freeze pin. The allocation's snapshot stays null and mounts stay empty. The original failed context remains byte-identical; each independent cleanup publishes its own resource checkpoint and report. A changed supplementary pin refuses. This closes the missing public sequence proof for the existing equality correction, without another operational SSH retry.

The initial qualified-producer regression exposed two fixture defects, not product refusals to weaken: `EmulatorWorld` duplicated environment keys already retained from creation, and `FixtureTransport` omitted actual decoded-payload receipt while retaining real child exits and EOFs. Fixture defaults now fill only absent keys and receipt is recorded only after the real child payload decodes. Healthy current input loads, missing/invalid original health and missing context refuse, under-lock revalidation stops before effects, and a complete NES case from an otherwise behavior-failed run remains reusable without changing its failed report. Historical Xenia review still cannot become current qualification.

Observed final focused command:

```bash
uv run --frozen --no-sync pytest -xq -p no:cacheprovider \
  tests/integration/local/test_integration_retention.py \
  tests/integration/local/test_output_references.py \
  tests/integration/local/test_native_retention_observer.py \
  tests/integration/local/test_integration_recovery.py \
  tests/integration/local/test_development_snapshot.py::test_generated_snapshot_first_and_repeated_cleanup_preserve_original_epochs \
  tests/integration/local/test_native_integration.py::test_current_qualification_requires_original_shared_proof_before_effects \
  tests/integration/local/test_native_integration.py::test_qualified_complete_case_from_behavior_failed_run_keeps_valid_shared_proof \
  'tests/integration/local/test_native_integration.py::test_expanded_qualification_revalidates_retained_exact_inputs[none]' \
  tests/integration/local/test_xenia_host_review.py::test_historical_xenia_review_cannot_be_promoted_to_current_qualification \
  --basetemp /tmp/g17-review-final.00REIA/t
```

Result:256 passed,3 actual-root skips in95.60seconds. Earlier core results were6 passes before the fixture defect,4 qualified-consumer passes after correction, and the highest public recovery case passed separately in1.03seconds. Logs are `/tmp/g17-review-core.T58fYS`, `/tmp/g17-qualified-core.jM4JuR`, `/tmp/g17-public-recovery-final.i4uMFu` and `/tmp/g17-review-final.00REIA`. After final review noticed an extra temporary directory FD could conceal the thread regression, that fixture now closes the temporary FD before scanning and retains only its independently opened same-number handle. This precise affected case passed in0.48seconds at `/tmp/g17-thread-precise.9yA4Xj`; format/fatal lint and strict mypy passed afterward. The first test-only mypy invocation lacked source-root discovery and reported98 import-untyped/cascade errors; the unchanged test passed with `MYPYPATH=src`. No ignore or typing-policy change was made.

The final static command selected16 host sources and4 affected tests: `uv run --frozen --no-sync ruff check --output-format json`, `ruff check --select F,E9`, and `mypy --strict` over `src/batocera_gow/host/{output_references,native_artifacts,native_integration,native_preparation,integration_retention,integration_recovery,integration_review_session,qualification,native_payload,native_delivery,renderer_provider_observation,native_remote,development_remote,integration_evidence,integration_results,integration_report}.py` plus `tests/integration/local/{test_integration_retention,test_native_integration,test_development_snapshot,test_xenia_host_review}.py`. Fatal Ruff and strict mypy passed all20 files. Ruff format/check passed the7 changed Python files after scoped safe fixes and formatting.

Full Ruff ALL remains **failed**, not waived:1,756 diagnostics across the20-file selection, including504 E501,449 EM101,447 TRY003 and40 C901 findings. Exact diagnostics and per-file/per-rule grouping are `/tmp/g17-review-final.00REIA/{ruff-all,ruff-by-file}.json`. Largest source counts are native_remote492, integration_report244, native_artifacts227, native_integration175 and integration_retention168. Main explicitly reserved broad static remediation for separate fresh tranches after these safety corrections; no blanket suppressions or exclusions were added. Whole-suite, Basedpyright and all-files hooks were not run by this worker. Status remains In progress, not Done or In review.

Handoff18 and06: Main must independently review these source fixes and the public sequence before granting a fresh06 worker effects. The original remote reservation/upload are already absent; the protected SSH admin root and local workspace listed in06's20:29UTC Progress remain Main-owned. Any new independent cleanup must preserve original failures, write `reconciliation-resources.json` before local mutation and stop on checkpoint failure. Source-frame `GOWSRC1`, original `GOWIMG1`, quota schema2, exact-image retirement,16's strict DFS/PNG/structured attestations and51-case nsfs recovery contract remain intact. This worker ran no actual Docker/SSH/native/registry/Git or user-output deletion effects.

### 2026-12-06 21:06 UTC

The actual06 original cleanup failed before this correction. Its epoch guards passed, but `image_remove_state` refused incomplete original-resource visibility; the separate maintained readonly inspection reported `ProcessLookupError errno=3`. No traceback identified the original actor or failing syscall. No SSH confirmation, cleanup retry or other remote effect was performed here.

Source inspection found that original-inode and shared-process metadata probes let raw `OSError` escape the maintained scanner's `_VisibilityError` handling. A public observer regression released a real bounded child at its descriptor inode probe and reproduced the same incomplete `ProcessLookupError errno=3` result. A second case releases an actual thread while its leader stays alive. Both now pass through the maintained observer without treating ESRCH generally as absence.

The scanner captures each observed process/thread directory identity and kernel start epoch and rechecks it after observation. Scoped ENOENT/ESRCH is discharged only after fresh directory absence. Existing EINVAL mount handling still requires the unchanged original lifetime and an observed dead task. Live actors, same-number replacements, permission failures, other I/O errors and non-proc bind failures remain unknown/protected. The inode/shared-process probes now preserve their operation and exception chain at that boundary. No privilege, process hold, shell query or deadline was added.

Private observer responses add bounded `visibility_error` and `visibility_events` facts when obtained: operation, exception class, errno, syscall filename/strerror, known proc path and original observed lifetime. Handled disappearance retains its original failure facts. No historical actor/path is invented; shareable protection reasons retain only allowlisted operations and numeric errno. At most64 handled events are retained; further uncertainty refuses instead of dropping facts and claiming completion.

Observed focused proof:

- The test-first real-child case failed for the expected incomplete observation in0.20s; the corrected real child/thread pair passed in0.23s.
- Both complete affected scanner/observer files passed184 tests with3 actual-root skips in8.94s.
- Those files plus recovery callers, the generated upload/first-retirement/twice-reconciliation case and original held-descriptor/resource-observer controls passed247 tests with3 actual-root skips in21.27s.
- After the last source correction and scoped formatting, the complete native observer, affected scanner ESRCH/EINVAL controls and generated upload/repeated-cleanup caller passed133 tests with3 actual-root skips in5.68s.
- A final test-only `os.readlink` overload correction preserved bytes/string behavior; its4 shared-namespace cases passed in0.14s afterward. Fatal Ruff F/E9 and strict mypy passed8 scoped source/test files. Formatting passed the complete scanner, scanner tests and executable fixture, plus only changed native-helper/observer-test ranges. Whole native-helper formatting was not claimed or applied.

Final raw evidence is `/tmp/g17-proc-final.Mcj9kC`, `/tmp/g17-proc-last-edit.eyIGbR` and `/tmp/g17-proc-handoff.szCAo9`; the initial causal failure is `/tmp/g17-proc-core-red.30b9Kh`. The shared-binding fixture initially omitted its required API-socket input; a subsequent narrow typing check exposed a test callable overload error. Both fixture defects were corrected without weakening product admission.

The four earlier independent safeguards, allocation/post-upload epochs, quota/receipt policy, qualified shared-health admission and `GOWSRC1`/`GOWIMG1` framing remain unchanged. ProcRaceClosure returns source/API/test ownership to Main for independent review, then at most one separately authorized original06 cleanup preserving original failures. Actual operational success after this correction remains unobserved. Ruff ALL remains the previously observed1,756-diagnostic open global gate; no whole suite, Basedpyright, all-files hooks, native acceptance, Docker/SSH/registry/Git operation or user-output deletion was performed. Ticket17 is not Done;18 shared wiring remains Main-controlled.

### 2026-12-06 21:24 UTC

The report/publisher static tranche is complete. Configured Ruff ALL and format
checks passed six owned sources; strict mypy passed those six and the migrated
native-preparation caller. The frozen `ReviewBuild` context retains the original
snapshot, build ID and selection as separate authorities; the sole external
caller migrated with no compatibility shim.

The cleanup preserves the existing report schemas, bounded fact/evidence
admission, shared-proof and origin checks, private publication/quota behavior
and original errors. No behavior suite or operational effect ran for this
behavior-preserving tranche. Exact scope and commands are in
`local://ticket17-retained-reports-static-handoff.md`; raw final results are
`/tmp/g17-retained-static.lzRTHF`.

The remaining static work includes the policy/reference owners and native
operations.18 also identified a real preview mismatch: reviewed successes were
always evaluated with `reviewed=False`. The next worker must reuse the existing
read-only saved-run/composition admission, distinguish incomplete retirement,
and preserve preview's no-write/no-lock/no-new-target-query contract.

### 2026-12-06 21:51 UTC

Read-only preview now admits the complete original selection through the existing
saved-run validator/composer before treating a success as reviewed. Interrupted
retirement has an explicit incomplete status, not a retired claim; corrupt or
replaced records still refuse. Preview performs no publication, lock acquisition
or new target query. The report/retention import cycle has one documented deferred
admission boundary rather than a wider import-graph refactor.

The clean public cutover uses `scan_local`, `check_artifact_path`,
`replace_retention_outcome`, `DiagnosticEvidenceExpiredError` and
`RetirementIncompleteError`, with no old-name aliases. The fixed-name outcome
publisher preserves the original member/path/quota/durability guards. Historical
recorded exception facts remain unchanged.

After the last edit,119 focused cases passed in29.94seconds. They cover preview,
receipt corruption/interruption, the complete scanner file, process-lifetime
consumers and generated snapshot/repeated cleanup. Ruff ALL and format-check
passed eight files; strict mypy passed13 owned/coordinated sources and callers.
Exact command and raw results are
`/tmp/g17-preview-static.sn6awf6l/{pytest-closure-command.log,pytest-closure.log,ruff-closure.json,format-closure.log,mypy-closure.log}`.
The earlier frontend fixture failure remains recorded: its required resolution
evidence was absent. The final regression uses genuine maintained producers,
without inventing a successful native receipt or weakening admission.

Main inspected the shared original-report admission and preview branches and
read the final behavioral/typing results. No Docker, SSH, image build, registry,
Git operation or user-output deletion ran. NativeRemote's18-owned handoff,
whole-source gates and actual06 reconciliation/whole-SSH acceptance remain
outstanding; this source proof does not make ticket17 Done or qualify an image.

### 2026-12-06 — nested proc visibility follow-up

The next independently owned06 cleanup again refused safely, exit1, without
running another guest case. Exact evidence is
`/tmp/g06-original-cleanup-procrace.3k7gds16`, reconciliation report
`871d53adcb684ccaa088a4df7be9622e`. Read-only acquisition now preserves the exact
`ProcessLookupError` errno3 and filename
`/proc/678586/root/proc/507/fdinfo`, attributed to outer scanning process
`/proc/678586` with original identity `[23,20346305,42481925]`.
Neither outer disappearance nor the nested task lifetime was established.
Unknown use therefore remained protected; no workspace or root was deleted.

The original reservation/upload were independently absent, original root and
parent pins matched, and32 bounded original records remained byte-identical.
All helpers settled.06 returned its source/resource barrier; whole SSH success
remains unmet. Its ticket records the exact command and remaining resource pins.

NestedProcVisibility has the bounded NativeRemote write window as well as the
scanner/regression files. Initial source investigation locates the failure in
`_RetentionMatches.add` ancestor inspection for an open canonical proc reference.
The worker must establish filesystem/reference provenance, preserve direct inode
and ordinary ancestor/alias protection, and prove the correction before any new
cleanup grant. A textual proc-path exception or guessed nested PID disappearance
is not accepted.18's cleanup/recovery/role/CLI files remain separately owned.

### 2026-12-06 — verified nested-proc correction

The real isolated regression retained a proc fdinfo directory after its owned
nested child exited while the outer holder remained alive. The old ancestor
inspection produced the kernel ESRCH; the corrected provenance path passed.
Historical06 evidence still does not identify FD versus cwd and was not relabeled.

The correction always probes the actual handle inode. Duplicate proc pathname
ancestry is avoided only with a complete original inode/device inventory, a
current uniquely covering proc mount matching that actual device, and a device
distinct from every protected original. Ordinary mountpoint parents/ancestors
and lexical/mount/alias matching remain. Root and mount tables are revalidated;
missing, ambiguous or changed provenance does not authorize the avoidance.
Direct cwd/exe/root handles use the same proof; mappings/binds without it retain
the strict existing behavior.

ProcReferenceClosure recovered the interrupted handoff and finished only the
typed test parameterization and ordinary handle/ancestor controls. After the
last edit,220 cases passed with3 actual-root opt-in skips in10.38seconds.
Configured Ruff ALL and format-check passed four files; strict mypy passed13
owned/direct-consumer files. Exact commands and results are
`/tmp/g17-proc-reference-final.eRYNiLX4/{commands.log,pytest.log,ruff.log,format.log,mypy.log}`.
The earlier202-case run preceded later edits and is not the final proof.

Main read the direct-handle/proc provenance guard, repeated root/mount checks
and original allocation/upload inode indexing, plus the final behavioral and
typing results. No actual SSH cleanup, image, container, build, registry, Git or
user-output deletion occurred in this tranche. Original06 resources remain
protected pending a fresh independently owned operational attempt; no whole SSH,
packaged-image or global acceptance is claimed.

### 2026-12-06 — bounded scanner cost and deadline evidence

The next original06 cleanup failed at its existing15-second helper SIGALRM,
not a host transport timeout. Exact records are
`/tmp/g06-original-cleanup-current.wcrv8m9m`, report
`0d82682e3f414e96974981c65c6ef5fb`; elapsed15.671888seconds.
The helper exited1 with both EOFs,877 stdout bytes, no stderr bytes and settled
supervisor0. Its original absent-reservation errno2 remained chained.
The interrupted inner operation was not recorded and remains unknown.
No new case, scan repetition or deletion occurred;32 original records and all
remaining resource pins stayed unchanged.06 returned its runtime barrier.

ReferenceScanBudget identified avoidable repeated parsing in a controlled
microbenchmark, not a measured historical timeout location. With one synthetic
actor,128 actual null-device references,257 mount rows and three scans, median
time changed from0.262783 to0.014894seconds; protected results stayed empty.
Protected inode/device facts are precomputed. Only the identical actor may reuse
parsed mount rows after fresh root and complete table equality; malformed or
changed tables still refuse. Direct inode, deepest-overmount, ordinary ancestor
and before/after proc provenance checks remain.

Actual future SIGALRM interruptions preserve at most eight function/file/line
frames and explicit truncation privately, without locals or source text.
The existing exception, message and deadlines remain unchanged. A real child
fixture proves these facts survive DeliveredTransport, RequestError and the
final failure record; no historical stack was invented.

After the final edit,281 affected cases passed with3 actual-root opt-in skips
in19.97seconds. Ruff ALL and format-check passed six files; strict mypy passed17
owned/direct-consumer files. Commands, before/after measurements and final logs
are `/tmp/g17-reference-budget.1oEGd7TY/`. Main read the actor-scoped cache,
fresh table/root guard, deepest-proc selection and private deadline publication.
No live SSH/full-host scan, operational retry, container/image/build/registry,
Git or user-output deletion occurred. Full-host budget compliance and whole SSH
acceptance remain unobserved; only the next authorized real invocation can
establish them.

### 2026-12-06 — retain the original refusal observation

The next authorized06 cleanup returned a generic protected/unknown-use refusal
in14.35seconds, not SIGALRM. Evidence is
`/tmp/g06-original-cleanup-budget.gl2rexuu`, report
`619f9ef611aa4b7ebf384ea6880d7cfd`. The helper settled with exit1,
both EOFs,913 stdout bytes, no stderr bytes and supervisor0.
All44 bounded originals remained unchanged; local cleanup did not begin.
No second full scan, guest, root removal or retry ran.

Source shows `_already_absent_image_state` obtains `_inspect_retention`'s
structured observation but discards it when raising the generic refusal.
The actual inner reason is therefore unobserved in this saved result, not
proven to be the previous deadline or proc error. RetirementFailureFacts must
retain the already-obtained bounded private observation through the existing
transport/failure-record consumer before another operational grant.

### 2026-12-06 — verified refusal evidence handoff

Both the absent-state and settled-staging guards now append their already-obtained
inspection result to the existing private operation journal before testing it.
Original errors, errno2 chain, ownership/non-use guards and deadlines remain
unchanged. No extra scan is used to reconstruct a missing result.

Direct child/transport/reconciliation regressions demonstrate private publication,
unchanged public summary, explicit64-event overflow refusal and omission of an
unobserved stage. After the final edit,189 affected cases passed with3 actual-root
opt-in skips in19.16seconds. Ruff ALL and format-check passed all three owned
files; strict mypy passed19 owned/direct-consumer files. Exact commands and logs:
`/tmp/g17-retirement-facts.WXFQGIOZ/final-{commands,ruff,format,mypy,pytest}.log`.

Main read the original guard's journal append and final behavioral/typing
receipts. The historical protection reason remains unknown; this is future
evidence preservation, not proof that the original resources are unused.
No operational effect or global check ran. Await18's fresh target-source freeze
before a new independently owned06 acceptance attempt.

### 2026-12-06 23:24 UTC

RetentionFixtureStatic completed the behavior-preserving static cleanup of
`test_native_retention_observer.py`, `test_integration_artifact_failures.py`,
`test_runtime_evidence_recovery.py`, `retention_process_fixture.py`,
`emulator_probe_helpers/runtime_evidence_child.py` and
`test_integration_recovery.py`, all under `tests/integration/local/`.
Actual fixture preparation and actor-descriptor discovery now have small owned
helpers. Existing assertions, original errors, generated epoch identities,
private context, descriptor/process lifetimes, byte limits and deadlines remain.
Main approved only the documented call-specific exemptions for intentional
fixture process launches, actor-scoped scanner inspection, inherited writer
flags, namespace refusal inputs and the unavailable-display override.

After the last edit, configured Ruff ALL and format-check passed all six owned
files. `MYPYPATH=src uv run --frozen --no-sync mypy --strict` passed those files
and their direct `test_development_snapshot.py` caller, seven files total.
Exact commands and final results are
`/tmp/g17-retention-fixture-static.DS07kPij/final-{commands,status,format,mypy}.log`
and `final-ruff.json` in that directory. Initial static failures were corrected;
no rule configuration or product/runtime API changed.

No behavioral tests, global checks, native/remote operations, builds or cleanup
effects ran. These static results do not replace the earlier behavioral proof
or establish operational acceptance. Status remains In progress. Main resumes
whole-change integration, review and separately authorized effects.

### 2026-12-07 00:20 UTC

RetainedTyping corrected the integrated static findings without changing
retirement policy or evidence values. Artifact constructors now own their real
path, quota and history state; allocation returns the actual pinned directory
stat after the existing guarded opens. The case reducer initializes its original
image/build values during construction. Collection failures belong to each
collection call, the final proc-view guard uses the already obtained tuple, and
the original-failure filename is explicitly narrowed before path use. The
qualification fixture now declares its existing result dictionary contract.

Configured Ruff ALL and format-check passed the seven owned source/test files.
Strict mypy passed those files and six direct retention consumers, thirteen files
total. Scoped Basedpyright still failed. Its owned findings are genuine runtime
import cycles, not uninitialized state or mismatched values. Existing deferred
imports construct RunContext and invoke saved-report/native validation; replacing
them with annotation-only imports would break execution. No suppression or
speculative ownership extraction was added. The same scoped run observed
foreign CLI namespace findings, returned to their owners. Raw results are
`/tmp/g17-retained-typing.WaYx833x/{ruff,format,mypy,basedpyright}.log`.

No behavioral suite, Docker, SSH, image/build/compiler, registry, service, Git
or output-cleanup operation ran. Existing safety fixes, original epochs, quota
schema2, source/image framing and failure journaling remain unchanged. Ticket17
remains In progress. Main owns the runtime-cycle disposition, independent
integration gate and any separate operational authorization.

### 2026-12-07 00:23 UTC

Main approved exact-module `reportImportCycles` exceptions for the evidenced
invocation-only boundaries after the host lifecycle owner demonstrated that
per-import and first-line ignore comments cannot address range-less cycle
diagnostics. That bounded checker fixture also retained an independent return
type error, so the exception does not disable unrelated checking.

The three actually reported owned modules now document their safe deferred
edges: retained evidence invokes native consumers after initialization, result
reduction invokes native validators and retention callbacks after initialization,
and NativeSession imports the review module only when applying a saved review.
Runtime imports and ownership remain unchanged; the global cycle rule remains
enabled. No unreviewed top-level cycle was hidden.

Final configured Ruff ALL and format-check passed seven owned files; strict
mypy passed thirteen owned/direct-consumer files. The same thirteen-file scoped
Basedpyright run reported no owned errors and one remaining foreign
`integration_recovery`/`native_integration` cycle, returned to the recovery owner.
Exact commands and final results are
`/tmp/g17-retained-typing.WaYx833x/final-{commands,ruff,format,mypy,basedpyright}.log`.
No behavioral or operational checks ran. Main retains the final integrated gate;
Ticket17 remains In progress, not Done.

### 2026-12-07 00:24 UTC

Main granted the returned recovery file's minimal exception after the final
scoped run isolated that remaining cycle. Its comment identifies the existing
function-local `_recovery_cli` import of `reconcile_run`; no namespace, root guard
or runtime operation changed.

The final expanded ownership check passed configured Ruff ALL and format-check
for eight source/test files, and strict mypy plus scoped Basedpyright for thirteen
owned/direct-consumer files. Basedpyright reported zero errors. Exact commands
and results are
`/tmp/g17-retained-typing.WaYx833x/closure-{commands,ruff,format,mypy,basedpyright}.log`.
No behavior tests or effects ran. Main owns independent whole-change review and
the integrated all-files gate. Ticket17 remains In progress, not Done.

### 2026-12-07 00:45 UTC

ExactProcDiagnosis completed the bounded read-only investigation; the original06
cleanup remains incomplete. The exact retained outer lifetime matched before
and after observation. Its current cwd and root both refer to the same proc
fdinfo directory, while its root-relative mountinfo is empty and unchanged.
Complete original allocation/upload inode coverage is present and device-disjoint.
The unique-proc-mount guard therefore obtains no proof, and strict fallback
appends the canonical path beneath a root already pointing to that object.
One exact lookup returned the retained ESRCH3. Historical reference kind,
root and table were not recorded and were not invented.

[Chrooted proc-reference research](../research/chrooted-proc-reference-visibility.md)
records the original-only candidate shapes, kernel/libc primary sources,
bounded facts and reviewed correction scope. Private evidence is
`/tmp/g17-exact-proc-diagnosis.qHMZhx2E`: one0.336-second read-only SSH probe,
12 FD entries,82 reads and21,924 bytes, with settled exit0 and no stderr.
Evidence is0700/0600. No source/test changes, tests, cleanup, full scan,
process hold/privilege change, image, container or service operation occurred.

The proposed fallback is not implemented. Review must restrict it to an exact
direct-reference object equal to the actor root, an empty unchanged table,
real owned-descriptor procfs proof, complete disjoint original pins and final
FD/root/table/process-lifetime revalidation. A typed supported Linux64 fstatfs
ABI is required, not guessed raw storage. Real controlled-chroot/dead-fdinfo
proof and the recorded ordinary-FD, missing-pin, changed-reference, non-proc,
permission and unknown-ABI negatives are mandatory. Outside-root mount ancestry
is not waived.

This tranche returns all file/resource leases. Status remains In progress,
not Done. Main resumes with a fresh17 source worker only after the active
shared-system source lease is returned, then reviews the narrow algorithm and
focused proof before considering any separate operational grant. No further
actor probe, full retention scan or original06 cleanup is authorized here.

### 2026-12-07 01:04 UTC

Dependency and acceptance correction: this ticket is Blocked, not completed.
Its fully checked acceptance list overstated the integrated outcome. Focused
fixture passes and partial prerequisite code were incorrectly treated as
permission to continue dependent implementation.06's complete SSH snapshot
proof and16's retained-review/qualification/publication consumer acceptance
remain unmet. All criteria are reopened; historical observed results above
remain evidence of their stated narrower scope, not final acceptance.

The latest source tranche failed three existing observer controls and scoped
static checks. The worker restored its five source/test files to their
pre-tranche contents; Ruff lint and format checks passed on those files
after restoration. The [ownership and mount-visibility investigation](../research/chrooted-proc-reference-visibility.md)
remains useful evidence, not a verified fix. No further cleanup or full-host
scan ran.

### 2026-12-15 07:56 UTC

The prerequisite gap closed. Ticket 06's original recovery checkpoint proved
snapshot retirement and local workspace non-use. Its separate whole SSH run in
`/tmp/g06-ssh-development.bp7mw1ee` passed without image delivery and confirmed
the fresh reservation, uploaded snapshot, local workspace and case absent.
Those records were read only. Ticket 16's reviewed packaged sources establish
the current saved-case contracts. Neither prerequisite authorizes a history sweep.

Three defects surfaced in the new disposable proof. Passed development runs
went through the packaged-only validator and could not age out. Unclosed
preview called last activity expired without actual reconciliation. The native
finalization pass released its foreground claim too soon, so the current
process's own history descriptor protected an otherwise eligible sibling.
Age expiry for development now confers no packaged approval; the unclosed
preview reports `deferred-unreconciled`; finalization keeps the actual owner
lock through its pass. Exact descriptor admission is unchanged.

Both `list --from-run` and `report --from-run` show the disposition of explicit
origins without starting a container, querying a target, locking, writing or
deleting. Ordinary `list` does not look for a history. A durable retirement
reason remains visible even if a later clock or policy would no longer make
that owner eligible. The explicit public export format is unchanged.

- `/tmp/g17-lifecycle-live-final.ye4667yZ/pytest.log`: four passes at SDK
  start, after the settled transport case, at finalization, and through
  explicit saved cleanup. The actual state inspector ran over controlled
  target and host views; the host scanner included the current process and
  its real descriptors. Only the fixture's separately registered bytes were
  removed. Review retained the existing protected publication lifetime; it
  did not replay the original target grant.
- `/tmp/g17-safety-final.kXjZgIhP/{command,pytest.log}`: 25 core cases passed
  for expiry, current processes, stopped binds, stale ownership, the freeze
  epoch, privacy, failed publication/deletion and interrupted intent.
  `/tmp/g17-receipts-quota.ix3tkbnS/pytest.log` passed the four affected
  receipt/CLI controls and proved protected bytes still charge the history
  quota until a fresh non-use observation allows retirement.
- `/tmp/g17-consumer-final.n9y3gIgr/pytest.log`: both visual-review cases
  passed before a stale qualifier fixture expected raw rows in the compact
  composition. The reviewed child remained valid after the leaf's copied
  captures and its unreviewed ancestor's captures were both retired. The
  corrected assertion checks the original case path and exact compact
  disposition. `/tmp/g17-qualification-final.hwCsfxLv/{command,pytest.log}`
  passed both exact/changed-image qualification cases, the live publication
  lifetime guard and the independent publication reader's exact build
  selection using its modeled registry. No real registry was contacted.
- `/tmp/g17-installed-final.7Hqi58mH`: installed `batocera-gow-native list`
  exited 0, and `report` exited 1 because the original fixture had no
  passing report. Both showed `expired`/`retired` for the explicitly
  supplied owner.

This work did not touch Wolf, the registry or existing diagnostic roots.
The final all-files gate and independent review follow these scoped checks.

### 2026-12-15 08:01 UTC

All nine hooks passed without changes on the final `pre-commit run --all-files`.
The command, stdout, stderr, timestamps and exit 0 are in
`/tmp/g17-all-files-final.quuBue0m`. The previous gate in
`/tmp/g17-all-files.KcpVNhLH` found a Basedpyright type inference error in
the native report; the final change was a local type annotation. The first
gate also formatted ticket 13's Markdown without changing source.

The final review checked that the foreground claim is released even if the
retention pass fails, that read-only previews never take it, and that an
approved visual result depends on its exact original completion rather than
retired PNGs. The installed `list` read the fresh ticket 06 SSH owner as
`retained` and did not query the target. Plain `list` left an absent history
absent (`/tmp/g17-readonly-actual.v1zOreQx`). No historical diagnostic bytes
were withdrawn, and no effects against Wolf or the registry were performed.
