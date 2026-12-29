# 09: Interrupted-run recovery

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use 02's delivery interface and 03's owned namespace contract for explicit recovery and staging reconciliation. The defining cases now live under `tests/integration/local/native/recovery/`, grouped by saved authority, workspace admission/refusal, inventory checkpoints, deadline/CLI behavior, opt-in local-root recovery and settled staging.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: NativeRecovery, assigned by the coordinator. Tickets 02 and 03 are Done; actual checked transport, owned state/namespace and final target session/development/system contracts exist with current process/resource proof. Tickets 07 and 08 also supply current context/artifact, saved admission and explicit reader interfaces. No separate execution condition applies.

Bounded work: finish defining host recovery, explicit collect/cleanup and staging reconciliation owners under `host/native/`, including the remaining `integration_recovery.py` responsibilities and directly affected tests/helpers. Preserve fresh target/root authority, original namespace/workspace pins, original failures, stopped-writer/child settlement, publication ordering and protection of unknown/unsettled resources. Recovery must not create/resume/retry a run or promote its result. Keep each recovery lifetime and cleanup decision together and every resulting owned file at or below 500 code lines, without shims, mixins, numbered chunks or compression.

Verification disposition: complete. Affected collection, exact original assertions, focused owned-filesystem/protocol and actual-caller checks, current noneditable installed commands, direct caps, independent review, explicit new-path hooks and the stable mandatory all-files gate pass. No new privileged scenario, Docker, image build/pull/transfer, registry, live target, production mutation, Git or hook activation was authorized or run. Existing exact root-fixture grants were not reused. Resume: none for ticket 09.

Plan review at the actual interfaces: keep one explicit operation lifetime for authority, the shared recovery deadline, child-first resource settlement, remote checkpoint publication, local workspace/namespace decisions and final settlement publication. Extract defining original-context/authority, pinned operation-record admission, native/parent resource, local namespace, development workspace and settled-staging owners. Existing configuration, coordinator, session, checked target development, artifact publisher and retired-record readers remain their actual owners. No new finalizer, execution path, retry, lease grant or cleanup authority is added.

The pre-edit collection command is `.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q tests/integration/local/test_integration_recovery.py tests/integration/local/test_native_local_root_recovery.py tests/integration/local/test_cleanup_staging.py`. It collected 89 identities, including the two explicitly opt-in privileged root parameters. Compare their names, parameter IDs, decorators and exact assertions after grouping tests and helpers by authority, workspace, observation checkpoints, deadline, staging and local-root contracts. Use focused ordinary-user filesystem/protocol cases and actual manual-cleanup, image-retention, parent, session and device-free recovery callers after edits settle. A current offline noneditable wheel must prove installed owners and actual read-only/refusal/no-resource recovery CLI behavior outside the checkout without target dispatch.

Privilege review: `test_real_namespace_reply_survives_checkpoint_and_deadline_failure[checkpoint]` and `[deadline]` use `_root_session` and `_ReplyTransport` to invoke the fixed local helper, create a root-owned mode-0700 `/tmp/gow-native-<run>` namespace, inspect it and remove it through explicit recovery, with a scoped fallback cleanup in `finally`. Their `GOW_LOCAL_ROOT_CHECKPOINT_TEST=1` grant is not present in this ticket's authorization. Do not execute them or replace their proof with an ordinary-user namespace. Preserve their prerequisites and report any required fresh boundary proof to the coordinator.

Delivered: every 09 source/test/helper has a defining owner at or below 500 code lines. Fresh authority, original pins and failures, child settlement, bounded deadline and publication order retain their original contracts. No recovery implementation, cap, caller or proof remainder is deferred to another ticket. Return whole-spec scheduling to the coordinator.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Explicit collect/cleanup revalidates fresh authority and original namespace or workspace ownership, without replaying creation or promoting the original result.
- [x] Unknown ownership, an unsettled child or failed publication retains the original failure and leaves unproven resources protected.

## Blocked by

- [02: Native transport and checked loader cutover](02-native-transport-loaders.md)
- [03: Owned target state and dispatch](03-owned-target-dispatch.md)

## Progress

### 2026-12-22 12:47 UTC

The defining recovery cutover and focused ordinary-user checks pass. Fresh authority and original foreground locks remain in `native/recovery/operation.py`; `reconciliation.py` keeps the complete child-first resource lifetime, shared deadline, publication failures, resource checkpoint, local cleanup decisions and final settlement together. Original authority, pinned operation-record admission, native/parent resources, local namespace, workspace and settled staging have separate defining owners. The old source path is removed, not a shim.

Supported LSP file moves cut over the source and original test modules. The source move generated invalid `host.operation` imports; every actual CLI, manual-cleanup, image-retention, parent, session, development and device-free caller now imports its defining owner. Extraction code actions were unavailable. A source-name collision found during integration was corrected with supported symbol renames to `context_paths` and `original_history_root`, followed by correction of the shadowed call expressions.

The initial post-format direct count found the combined operation owner at 525 code lines. It was not waived. Moving its intact `Recovery` lifetime and evidence context manager into `reconciliation.py` leaves the public admission/locking owner at 137 and the lifecycle owner at 395. The same original synthetic clock is now bound at both actual clock owners; no assertion or input changed. All 22 resulting source/test/helper files pass the direct cap check. The largest test is saved authority at 423 code lines; workspace is 378, staging 301 and operation-record admission 217.

Collection before and after preserves exactly 89 test/parameter identities, allowing only node paths to change. AST comparison preserves all 25 original test signatures/decorator lists and all 158 assertion expressions. All 51 original defining source declarations match after defining-name, unchanged keyword-call and docstring normalization. No scenario, parameter ID, marker, prerequisite, expectation or original failure was removed or repaired.

All behavioral commands used `.venv/bin/python -B -m pytest -p no:cacheprovider -q`:

- `native/recovery/test_saved_authority.py`, `test_workspace_admission.py` and `test_workspace_refusal.py`, under `tests/integration/local/`: **56 passed in 17.20 seconds**.
- `native/recovery/test_deadline_contracts.py` and `test_staging.py`: **18 passed in 14.03 seconds**. The real helper exchanges retain decreasing bounded deadlines, original settlement and protected incomplete reservations.
- The exact checkpoint parameters `empty-view`, `inventory-changed` and `inventory-stable`; manual cleanup's wrapper preview and both nested-private-staging parameters; image cleanup's completed-collection, both actual-use previews, four replaced-member parameters, unowned operation and unfinished settlement; the parent finalizer-recovery caller; and both saved device-free policy-failure recovery parameters: **18 passed in 23.30 seconds**.
- After the intact lifecycle move, only its affected deadline/CLI cases and representative successful cleanup, failed publication, unresolved local namespace and settled staging cases reran: **9 passed in 6.64 seconds**.
- `native/session/test_retention.py::test_native_workflow_retires_due_owned_evidence_at_each_boundary[cleanup]` and `development/test_retirement.py::test_generated_snapshot_first_and_repeated_cleanup_preserve_original_epochs`: **2 passed in 1.67 seconds**.

The exact 18-case caller selection was:

```bash
tests/integration/local/native/recovery/test_inventory_checkpoints.py::test_recovery_checkpoints_original_observation_before_local_cleanup[empty-view]
tests/integration/local/native/recovery/test_inventory_checkpoints.py::test_recovery_checkpoints_original_observation_before_local_cleanup[inventory-changed]
tests/integration/local/native/recovery/test_inventory_checkpoints.py::test_recovery_checkpoints_original_observation_before_local_cleanup[inventory-stable]
tests/integration/local/test_manual_cleanup.py::test_actual_wrapper_fixture_preview_never_synchronizes_or_allocates_output
tests/integration/local/test_manual_cleanup.py::test_nested_staging_failures_are_private_at_the_cleanup_boundary
tests/integration/local/test_cleanup_images.py::test_completed_collection_does_not_settle_an_interrupted_original
tests/integration/local/test_cleanup_images.py::test_image_preview_admits_maintained_reconciliation_and_checks_actual_use
tests/integration/local/test_cleanup_images.py::test_image_discovery_refuses_replaced_reconciliation_and_original_members
tests/integration/local/test_cleanup_images.py::test_unowned_reconciliation_cannot_be_skipped_as_history
tests/integration/local/test_cleanup_images.py::test_unfinished_reconciliation_still_protects_its_original_image
tests/integration/local/test_parent_input_remote.py::test_foreground_cleanup_reconciles_retained_root_after_child_cleanup
tests/integration/local/native/system/test_recovery.py::test_saved_system_cleanup_reconciles_original_after_policy_failure_without_replay
```

The nine-case rerun selected `test_deadline_contracts.py`, saved authority's `test_explicit_cleanup_reconciles_real_owned_state_without_replaying_creation[False-False]` and `[False-True]`, `test_local_cleanup_preserves_unresolved_original_namespace_plan[cleanup]`, and staging's `test_settled_staging_removes_only_original_unused_state_and_never_stops_consumers[none]`. This is 103 passing case executions with overlap, not an aggregate suite result. The two privileged local-root parameters remain unrun and unchanged. Their fixed helper/checked target inputs did not change; ordinary-user lost-pin refusals do not claim successful root namespace cleanup.

Built a fresh noneditable wheel with `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv build --offline --wheel --out-dir "$proof/wheel"`, created an ordinary Python 3.14.0 environment with `uv venv --offline --python .venv/bin/python "$proof/venv"`, then installed only that wheel and the existing cached locked `tomlkit==0.13.3` and `python-dotenv==1.2.1` with `uv pip install --offline --no-deps --python "$proof/venv/bin/python"`. Exact ZIP membership and byte comparison matches all 325 current package Python resources. The 53 actual checked-source authority paths do not intersect any changed package input. No checked loader, archive, runtime, builder or image proof was repeated.

Installed recovery command execution, independent final review, explicit new-path hooks and the mandatory stable all-files gate remain pending. No privileged fixture, Docker, image, network, live target, production, service, policy, Git or hook-activation operation ran.

### 2026-12-22 12:50 UTC

The current installed recovery smoke passed in 2.44 seconds outside the checkout with Python 3.14.0 under `-I -B`. Every defining recovery owner resolves from the noneditable wheel. The actual installed native launcher, executed through `runpy`, passes help and read-only listing for both normal profiles, missing/partial/mismatched/fresh-but-different authority refusals, active-original refusal, no-resource collect/cleanup and bounded cleanup. Original interruption, typed EINTR failure and original bytes remain unchanged; separate reconciliation admission and staging settlement work. An audit hook rejects external process/socket effects, and profiling observed no target request dispatch. This is installed host-command proof, not privileged or resource-bearing target cleanup.

The command was:

```bash
"$proof/venv/bin/python" -I -B \
  "$checkout/tests/integration/local/native/recovery/installed_recovery.py" \
  --installed-site-packages "$proof/venv/lib/python3.14/site-packages" \
  --checkout-root "$checkout" --workspace "$proof/evidence"
```

Two independent read-only reviewers found no introduced correctness, security, maintainability, test-quality or spec defect in the defining owners, actual callers and tests. They confirmed the same synthetic clock at both moved bindings and preserved root opt-in prerequisites. The source reviewer found no new privileged execution boundary in this host-only move. Successful root-owned namespace cleanup remains unclaimed.

The first explicit-path hook command failed only Basedpyright's three uninitialized fields in the new installed fixture's typed argparse namespace. Ruff check/format, strict mypy, Prettier and Detect secrets passed; selected Nix hooks had no inputs. The fixture now initializes those fields in `__init__`, retaining all three required parser options and their original successful values. Its affected installed rerun and follow-on review are pending. No application or wheel input changed in that correction.

Exact final owned and changed Python inventories:

```bash
owned=(
  src/batocera_gow/host/native/recovery/{__init__,namespace,operation,origins,reconciliation,records,resources,staging,workspace}.py
  tests/integration/local/native/recovery/{__init__,conftest,installed_recovery,staging_fixtures,state_fixtures,test_deadline_contracts,test_inventory_checkpoints,test_local_root,test_saved_authority,test_staging,test_workspace_admission,test_workspace_refusal,workspace_fixtures}.py
)
changed=(
  "${owned[@]}"
  src/batocera_gow/host/{cleanup,cleanup_images}.py
  src/batocera_gow/host/native/cli_saved.py
  tests/integration/local/{test_cleanup_images,test_parent_input_remote}.py
  tests/integration/local/development/retirement_fixtures.py
  tests/integration/local/native/session/test_retention.py
  tests/integration/local/native/system/test_recovery.py
)
.venv/bin/python -B scripts/check_python_code_lines.py "${owned[@]}"
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/pre-commit run \
  --files "${changed[@]}" docs/current/tooling.md \
  docs/standards/repo-layout.md tests/README.md \
  docs/active/specs/python-structure/tickets/09-interrupted-run-recovery.md
```

There are 22 owned files and 30 changed/added Python paths. Additional changed documents are this ticket, current tooling, repository layout and the testing guide. Removed paths are `src/batocera_gow/host/integration_recovery.py` and `tests/integration/local/test_{integration_recovery,native_local_root_recovery,cleanup_staging}.py`. No retained 09 source/test/helper exceeds the cap or belongs to a later ticket.

Final collection after the intact lifetime move remains 89 identities in 0.16 seconds. The literal-consumer audit found no obsolete module/test paths in maintained source, tests, scripts, build assets, current docs or standards. The next steps are the corrected explicit-path gate, required `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/pre-commit run --all-files` gate with a finite 900-second bound, then the observed final disposition.

### 2026-12-22 12:54 UTC

Ticket 09 is Done. Both original acceptance criteria have direct focused and installed host-command evidence. The final installed-fixture rerun passed in 2.52 seconds with no target requests or external effects. Independent follow-on review found its namespace initialization correct; required options still overwrite every initialized value before use. The existing current wheel remains exact because only the test helper changed.

The corrected explicit-path gate passed unchanged in 39.821 seconds, covering all 30 changed/added Python paths and maintained documents. The required all-files gate then passed unchanged in 161.801 seconds under the recorded finite 900-second combined command bound:

```bash
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never \
  .venv/bin/pre-commit run --all-files
```

Ruff check/format, whole-project strict mypy, Basedpyright, Prettier and Detect secrets passed both gates. The all-files gate also passed Alejandra, Statix and deadnix; the explicit selection had no Nix inputs. Neither gate modified files or activated a hook. The direct checker passed all 22 owned files immediately before those gates.

The earlier 158-assertion figure counted assertions inside the 25 test declarations only. The complete original inventory, including every moved helper, has **219 assertion expressions**. Their exact AST multiset, including multiplicity, is preserved. The opt-in root module marker also matches exactly. This clarifies the evidence count without changing any test. The final 89 collection identities, 51 preserved defining source declarations, 103 focused passing case executions, 325-resource current wheel and independent reviews remain applicable.

There is no blocker, missing implementation input or 09 resume action. The privileged checkpoint/deadline parameters remain unrun; no successful root-owned namespace cleanup, actual target cleanup, image/builder/runtime qualification or whole behavioral-suite pass is claimed. The host-only inputs introduce no new privileged boundary, and the fixed helper/checked target resources are unchanged. No original failure outside ticket 05 was repaired or relabeled. The remaining final action is a narrow Markdown/secret check of this status/evidence update, not another runtime or whole-gate run.
