# 02: Native transport and checked loader cutover

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Own the coordinated move of the `DeliveredTransport` contract, local and SSH adapters, checked source lookup and bundle assembly, both native loader paths, and ordinary deployment archive references. Use the installed resources and existing isolated local fixture consumers; live SSH is not an input to these checks. Migrate all resource readers and fixture callers in this cutover. Use focused cases from `test_native_delivery.py`, `test_native_deadline.py`, `test_native_local.py`, `test_native_local_storage.py`, `test_integration_system_protocol.py` and `test_remote_payload.py`.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: NativeTransportResume, reassigned by the coordinator after NativeTransportCutover released its claim. The user explicitly resumed spec execution after discussing hook sequencing. No prerequisite ticket or separate execution condition is declared. Ticket 01's checker exists and reports the current inventory, but its incomplete final hook gate is not a prerequisite for this ticket.

Bounded work: move the delivered transport contract and adapters into `host/native/transport/`, migrate checked loader/resource and ordinary deployment archive consumers together, and preserve all existing request/stream and fixed-sudo behavior. Do not split target state, image reception or coordinator responsibilities owned by later tickets. Preserve all user edits and perform no Git, build, registry or remote operations.

Verification plan: reuse the recorded unchanged case identities and valid completed transport cases. Finish only the interrupted recovery parameter and unrun saved-reader, cleanup-wrapper and SSH settlement cases in bounded selections. Check a noneditable wheel from outside the checkout using cached packaging tools without dependency installation. Run explicit-path hooks including added files after edits settle, then the required final all-files gate with an adequate finite deadline. The coordinator explicitly authorized that acceptance run; do not repeat either interrupted behavioral batch.

Plan review: extract the delivered exchange owner and SSH adapter without changing their methods, move the fixed local adapter and isolated loader with LSP file renames, then centralize checked resource lookup and bundle membership under transport. Migrate imports, literal loader paths and deployment ZIP membership together. Keep the loader stdlib-only and file-executable under `-I`; keep request framing, child settlement, target dispatch/state and image reception unchanged. Existing behavioral tests are the preservation contract, so no new behavior or assertion changes are planned.

Delivered: transport owners and every affected caller/resource consumer are cut over without compatibility shims. The recorded core-loader cases, remaining caller cases, noneditable installed-wheel smoke, explicit-path hooks and required all-files gate supply all three original acceptance outcomes. The producer-history fixture remains failed for its proven pre-cutover control-flow mismatch; it neither exercises delivered transport nor invalidates these outcomes. Its original assertion and preparation ordering are preserved. No implementation resume point remains for this ticket.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] `DeliveredTransport` and the local/SSH adapters no longer depend on coordinator initialization. Installed resource readers and the ordinary deployment archive resolve the moved sources.
- [x] The isolated SSH loader accepts the existing bounded `GOWSRC1` frame without reading ahead into control or image bytes; the large-frame real-child test preserves exit, EOF and settlement.
- [x] Fixed local-native and local-storage invocations still use checked sources; local tests cover both paths. The separate deployment ZIP still executes without an installed host package.

## Blocked by

None

## Progress

### 2026-12-21 08:19 UTC

The transport extraction is implemented in the shared checkout but is not accepted. The user paused execution during verification; application work stopped, and the existing commands were allowed to finish. Ownership is released for a fresh replacement worker. This entry records the results without resuming implementation.

Changes:

- Added `src/batocera_gow/host/native/__init__.py` and `src/batocera_gow/host/native/transport/{__init__,delivered,ssh,sources}.py`.
- Moved `src/batocera_gow/host/native_local.py` to `src/batocera_gow/host/native/transport/local.py` and `src/batocera_gow/host/native_payload.py` to `src/batocera_gow/host/native/transport/loader.py`.
- Updated `src/batocera_gow/host/{cleanup,integration_recovery,native_delivery,native_integration,native_preparation,remote}.py`.
- Updated `tests/integration/local/{test_integration_recovery,test_integration_system_protocol,test_native_integration,test_saved_integration_results,test_native_delivery,test_native_local,test_native_local_root_recovery,test_native_deadline,test_native_retention_failures,test_parent_input_remote,test_native_local_storage}.py`.
- Updated `docs/current/tooling.md`, `docs/standards/repo-layout.md` and this ticket. The later Prettier run modified `docs/current/tooling.md`; that hook-produced change has not been reviewed or rechecked.

`DeliveredTransport` and the SSH adapter were extracted from the coordinator. Checked installed source lookup and native bundle assembly now have a transport owner. Both fixed local loader consumers and the deployment ZIP's host source membership were migrated. Coordinator construction uses the new local transport module so the existing module-level fixture replacement still applies. `native_remote.py` remains flat and unchanged, as directed by the coordinator for the later target-state and image-receiver tickets.

LSP references were obtained for `DeliveredTransport`, `SSHTransport`, `LocalTransport` and loader `main` before the moves. The server offered no extraction code action. LSP file rename moved the local adapter and loader. Its local-adapter import rewrites incorrectly named `batocera_gow.host.local`; those generated imports were corrected to the actual transport owner. The combined rename command exceeded its 30-second bound after moving both files. The attempted loader-only repeat reported that its old source path no longer existed. Literal path/resource consumers were inspected separately from symbol references.

Collection comparison used this exact selection before and after the main cutover:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q \
  tests/integration/local/test_native_delivery.py \
  tests/integration/local/test_native_deadline.py \
  tests/integration/local/test_native_local.py \
  tests/integration/local/test_native_local_storage.py \
  tests/integration/local/test_integration_system_protocol.py \
  tests/integration/local/test_remote_payload.py \
  tests/integration/local/test_integration_recovery.py \
  tests/integration/local/test_native_retention_failures.py \
  tests/integration/local/test_native_local_root_recovery.py \
  tests/integration/local/test_parent_input_remote.py \
  tests/integration/local/test_saved_integration_results.py \
  tests/integration/local/test_manual_cleanup.py
```

The two stdout captures were filtered to lines beginning `tests/`, then compared with `diff -u`. All 341 node identities, including parameter IDs, were unchanged. A separate before/after collection comparison used the same command prefix with these two nodes and also had no differences:

```text
tests/integration/local/test_native_integration.py::test_ssh_process_timeout_reaps_only_owned_child
tests/integration/local/test_native_integration.py::test_unavailable_ssh_binary_is_a_bounded_transport_failure
```

That separate baseline was captured after their import-only migration and before final formatting. It does not establish a pristine pre-edit collection of the entire coordinator test module. No test declarations, cases, parameters or markers were intentionally changed. The local loader filename assertion was migrated from `native_payload.py` to `loader.py`, without removing the assertion.

The core behavioral command failed, with 33 passed and one failed in 12.02 seconds:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/test_native_delivery.py::test_ssh_stream_preserves_actual_docker_tar_and_every_terminal_boundary \
  tests/integration/local/test_native_delivery.py::test_checked_native_payload_keeps_standalone_read_only_protocol \
  tests/integration/local/test_native_delivery.py::test_large_checked_source_uses_stdin_for_control_and_provider_children \
  tests/integration/local/test_native_delivery.py::test_large_checked_source_frame_preserves_actual_image_stream_boundaries \
  tests/integration/local/test_native_delivery.py::test_workflow_commands_reclaim_only_admitted_local_output \
  tests/integration/local/test_native_deadline.py \
  tests/integration/local/test_native_local.py \
  tests/integration/local/test_native_local_storage.py \
  tests/integration/local/test_remote_payload.py
```

The failure was `test_native_local.py::test_original_failure_survives_an_unsafe_producer_history`. At its `pytest.raises(OSError, match="original-fixture-cause")` context, `NativeSession.prepare()` reached the coordinator's preflight call. The test's `UnusedTarget.request()` raised `AssertionError` before its patched `inspect_image_runtime` producer raised the expected error. The observed stack identified `native_preparation.py:1188`, `native_integration.py:1926` and `test_native_local.py:139,176`. Provenance is unresolved. No unchanged-control comparison was obtained, and neither the assertion nor preparation ordering was repaired. The other 33 items in that command passed, including both large-frame real-child tests, the fixed local loader case, deadline cases, storage cases and isolated deployment payload cases. Those passes do not make the complete local-native file pass.

The next command exceeded its 30-second process bound after eight completed items. It produced no final pytest summary:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/test_integration_system_protocol.py::test_delivered_create_policy_refusal_stays_failed_after_owned_cleanup \
  tests/integration/local/test_integration_system_protocol.py::test_delivered_system_failure_retains_prior_receipts_original_streams_and_siblings \
  tests/integration/local/test_integration_recovery.py::test_saved_ssh_cleanup_shares_explicit_deadline_across_real_exchanges \
  tests/integration/local/test_native_retention_failures.py \
  tests/integration/local/test_parent_input_remote.py::test_delivered_parent_payload_preserves_typed_private_refusal_through_ssh_transport \
  tests/integration/local/test_saved_integration_results.py::test_report_list_and_refused_review_cli_never_open_native_or_image_effects \
  tests/integration/local/test_manual_cleanup.py::test_actual_wrapper_fixture_preview_never_synchronizes_or_allocates_output \
  tests/integration/local/test_native_integration.py::test_ssh_process_timeout_reaps_only_owned_child \
  tests/integration/local/test_native_integration.py::test_unavailable_ssh_binary_is_a_bounded_transport_failure
```

This further command exceeded its 25-second process bound after seven completed items, again without a final pytest summary:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/test_native_retention_failures.py \
  tests/integration/local/test_parent_input_remote.py::test_delivered_parent_payload_preserves_typed_private_refusal_through_ssh_transport \
  tests/integration/local/test_saved_integration_results.py::test_report_list_and_refused_review_cli_never_open_native_or_image_effects \
  tests/integration/local/test_manual_cleanup.py::test_actual_wrapper_fixture_preview_never_synchronizes_or_allocates_output \
  tests/integration/local/test_native_integration.py::test_ssh_process_timeout_reaps_only_owned_child \
  tests/integration/local/test_native_integration.py::test_unavailable_ssh_binary_is_a_bounded_transport_failure
```

The dots from interrupted commands are not aggregate passing evidence. Determine which selected item was interrupted and which were never reached before choosing smaller remaining checks. Cleanup after the externally interrupted pytest processes was not independently verified before the pause.

Configured explicit-path hook commands used the following complete Python target set. This shell variable expresses the effective filenames supplied to each command:

```sh
changed_python=(
  src/batocera_gow/host/native/__init__.py
  src/batocera_gow/host/native/transport/{__init__,delivered,ssh,local,loader,sources}.py
  src/batocera_gow/host/{native_integration,native_preparation,native_delivery,integration_recovery,cleanup,remote}.py
  tests/integration/local/{test_integration_recovery,test_integration_system_protocol,test_native_integration,test_saved_integration_results,test_native_delivery,test_native_local,test_native_local_root_recovery,test_native_deadline,test_native_retention_failures,test_parent_input_remote,test_native_local_storage}.py
)
uv run --frozen --no-sync pre-commit run ruff-check --files "${changed_python[@]}"
uv run --frozen --no-sync pre-commit run ruff-format --files "${changed_python[@]}"
uv run --frozen --no-sync pre-commit run --files "${changed_python[@]}" \
  docs/current/tooling.md docs/standards/repo-layout.md \
  docs/active/specs/python-structure/tickets/02-native-transport-loaders.md
```

The first Ruff hook fixed 12 findings with none remaining. The formatter changed three files and left 21 unchanged. These initial commands returned nonzero because they modified files; relevant source changes were inspected before the behavioral checks above. The final explicit-path hook command finished in 30.67 seconds. Ruff check, Ruff format, strict mypy, Basedpyright and Detect secrets passed. Mypy and Basedpyright used their configured whole-project, filename-independent scopes. Prettier changed `docs/current/tooling.md`, so the combined command failed and has no stable clean rerun. Alejandra, Statix and deadnix skipped because no selected files applied.

Missing proof includes resolution of the retained assertion failure, completion and settlement evidence for interrupted selections, noneditable installed-resource smoke, final implementation review, the stable explicit-path hook rerun and the required full all-files gate. No wheel smoke, image build, actual privileged/root operation, live SSH, publishing, deployment or Git operation was performed. All original acceptance criteria remain unchecked pending their complete proof.

Next action is the replacement worker's review of the hook-produced Markdown change and investigation of the local producer-history failure's provenance. Keep the existing assertion, preserve current edits and choose bounded remaining cases from the interrupted selections rather than repeating either timed-out batch unchanged.

### 2026-12-21 08:26 UTC

Static review resolved the producer-history failure's relationship to this cutover without rerunning it. Before transport edits, the 06:53 UTC source inspection of `native_preparation.py:1148-1248` already showed `prepare()` calling target preflight and image status before `_stage_development()`. The current ordering is unchanged. `Coordinator.call()` invokes the injected transport directly, and this test injects `UnusedTarget`, not a delivered transport. Its unconditional `AssertionError` therefore prevents the patched `inspect_image_runtime` producer from running. The cutover's preparation edits affect imports and checked-source lookup only. This establishes a pre-existing fixture/control-flow mismatch, not a delivered-transport regression or a passing producer-history case. No assertion or preparation ordering was changed.

Reviewed the Prettier-produced alignment of the native-delivery row in `docs/current/tooling.md`. The table still describes ephemeral checked delivery and the two separate fixed local modes. LSP references and literal path inspection found the current transport owners in all affected callers, with no old loader/local-module imports in maintained source, tests or current standards/docs. Target dispatch, state and image reception remain unchanged.

Retained collection order locates the first interruption at the `[3.0]` recovery-deadline parameter, after seven system-protocol cases and the `[None]` recovery parameter completed. The second interruption occurred during the saved-reader test's module-scoped producer setup, after six retention-refusal cases and the delivered parent-payload case completed. Those dots establish completed items in the recorded deterministic order, not aggregate passing commands. The remaining selections are that recovery parameter, the saved-reader case, the cleanup-wrapper preview and the two SSH settlement/refusal callers.

The original interrupted pytest creator is absent, no matching fixture/helper child remains, and all 16 discovered foreground-owner locks in those two pytest fixture roots can be acquired independently. The saved-reader interruption left only modeled filesystem evidence. The recovery fixture retained its deliberately incomplete reservation and unrelated reservation as its assertions require; its temporary development workspace still matches the recorded device, inode, type, UID and GID. Inspect and settle only that fixture-owned temporary workspace, preserving the saved original evidence and unrelated state.

### 2026-12-21 08:31 UTC

The remaining behavioral selections passed without repeating either interrupted batch:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider \
  --basetemp /tmp/gow-native-transport.G7Xapk/remaining-callers -q \
  'tests/integration/local/test_integration_recovery.py::test_saved_ssh_cleanup_shares_explicit_deadline_across_real_exchanges[3.0]' \
  tests/integration/local/test_manual_cleanup.py::test_actual_wrapper_fixture_preview_never_synchronizes_or_allocates_output \
  tests/integration/local/test_native_integration.py::test_ssh_process_timeout_reaps_only_owned_child \
  tests/integration/local/test_native_integration.py::test_unavailable_ssh_binary_is_a_bounded_transport_failure

.venv/bin/python -B -m pytest -p no:cacheprovider \
  --basetemp /tmp/gow-native-transport.G7Xapk/saved-reader -q \
  tests/integration/local/test_saved_integration_results.py::test_report_list_and_refused_review_cli_never_open_native_or_image_effects
```

The first command passed all four cases in 4.20 seconds. The saved-reader case passed in 22.05 seconds. Its first attempted invocation used an unset shell variable across asynchronous commands and resolved the temporary root to `/saved-reader`; fixture setup refused that unwritable path before any producer ran. The explicit owned path corrected the invocation, not application behavior.

Settled the old interrupted recovery fixture's temporary workspace only after matching its recorded directory pins, ordinary-user ownership, exact expected member set, absent original creator and independently released foreground lock. The original saved context bytes and both intentionally retained fixture reservations remain unchanged. No global cleanup or target cleanup ran.

Added `tests/integration/local/native_executable_fixtures/installed_native_transport.py` as the maintained installed-resource smoke. Existing cached Hatchling 1.27.0 and trove-classifiers supplied the declared wheel backend; no dependencies were installed or downloaded. Built a noneditable wheel into the owned temporary root, created a disposable Python 3.14.0 environment and installed only that wheel with `uv pip install --offline --no-deps`. Ran the fixture from an outside working directory, borrowing existing host dependencies through `PYTHONPATH` without processing the developer environment's editable-install `.pth` file.

Installed-origin assertions passed for every transport module. Transport imports did not initialize the coordinator. The wheel's actual checked SSH source frame and both fixed local loader modes produced their expected ordinary-user refusals. The separate deployment ZIP executed under `-I -S` with no installed host package. Native CLI help and read-only v44 `list all`, plus cleanup module help, passed. The first smoke then failed only at its empty project-root setup: cleanup correctly refused missing private `.git` metadata. The fixture now supplies the same empty metadata-directory input as the existing wrapper test; a cleanup-only rerun passed and proved the preview created no files. No Git command or real repository-metadata mutation occurred.

The installed smoke commands were:

```sh
PYTHONPATH="$existing_host_site_packages" "$proof/venv/bin/python" -B \
  "$checkout/tests/integration/local/native_executable_fixtures/installed_native_transport.py" \
  "$proof/venv/lib/python3.14/site-packages"
PYTHONPATH="$existing_host_site_packages" "$proof/venv/bin/python" -B \
  "$checkout/tests/integration/local/native_executable_fixtures/installed_native_transport.py" \
  --cleanup-only
```

The first explicit-path hook pass after resumption passed strict mypy, Basedpyright, Prettier and Detect secrets but Ruff reported two overlong lines in the new smoke fixture. Reviewed the formatter's signature wrapping and shortened only the fixture's status message. The installed fixture setup fix is test-only; no runtime source changed during resumption, so the recorded 33 completed core cases and unchanged collection identities remain valid.

Direct final review found the transport contract independent of coordinator construction, fixed bundle membership shared with deployment, correct relocated local source roots and unchanged loader framing, byte limits, module order, sudo argv, error projection and process settlement. Both large-frame real-child cases retain their original passing evidence. No assertion, test case identity, protocol, deadline or application behavior was changed. Final explicit-path and all-files hooks remain to run.

### 2026-12-21 08:35 UTC

Ticket 02 is complete. The final explicit-path hook command covered the Python target set recorded above plus `tests/integration/local/native_executable_fixtures/installed_native_transport.py`, both changed documentation files and this ticket. It passed unchanged in 24.86 seconds: Ruff check/format, whole-project strict mypy and Basedpyright, Prettier and Detect secrets all passed; the Nix hooks had no applicable selected files.

The separately authorized required final gate also passed unchanged:

```sh
uv run --frozen --no-sync pre-commit run --all-files
```

It completed in 152.96 seconds. Ruff check/format, strict mypy, Prettier, Alejandra, Basedpyright, Statix, deadnix and Detect secrets all passed. The earlier 60-second command limit was not an inherent environment blocker. No hook was weakened or activated, and the explicit-path supplement includes new files the tracked-only command cannot discover.

All original acceptance items now have direct evidence. The installed smoke proves resource lookup and coordinator-independent imports from the noneditable wheel, both fixed local loader entry modes and the separate isolated deployment ZIP. The retained passing large-frame real-child cases prove framing, untouched control/image boundaries, exits, EOF and settlement; no runtime source changed after those results. The four remaining caller cases and saved-reader case passed as recorded above. Final review found no transport correctness, ownership or behavior-preservation issue.

The producer-history test's earlier failure remains a failed test, not a passing batch or a repaired behavior. Static pre-cutover evidence identifies its unrelated fixture mismatch, so it does not leave any of this ticket's three promised transport outcomes unverified. No full behavioral suite, privileged/root operation, image build, stock-image run, live target, Git operation, publication or deployment ran. Stock/runtime source and builder invocation paths were not moved in this ticket.
