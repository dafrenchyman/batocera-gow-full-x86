# 06: Shared native evidence validation

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Extract shared effect-free evidence validation from `native_integration.py` for live and saved consumers. Use the existing case contracts and observed record shapes. Exercise original refusal, release applicability and saved proof through relevant cases from `test_native_integration.py`, `test_native_reader_contracts.py` and `test_saved_proof_integrity.py`.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: NativeProofValidators. The remaining shared transport/audio validation cap obligation is complete. The earlier coordinator-validation and live/saved admission outcomes remain evidenced. Tickets 03 and 05 retain their unchanged prerequisite outcomes, with the three genuinely affected root validator consumers freshly verified below.

Bounded remaining work: split `host/native_transport.py` and `host/audio_health.py` into cohesive defining retained-fact validation owners at or below 500 code lines. Live, saved, checked-source and deployment consumers must use those same definitions without coordinator construction, compatibility exports or duplicated validation. Keep typed/private evidence, exact release/backend applicability, Pulse route/withdrawal guards and original refusal/error semantics. Preserve all test scenarios and assertions, including the precisely approved ticket 05 correction.

Verification plan: compare affected collection identities and use narrow existing pure transport/audio and actual live/saved/checked-source caller cases. Changed checked audio sources require fresh isolated loader/deployment ZIP and installed-wheel proof; a host-only import listing is insufficient. Include every extracted source/test/helper in direct cap/static and explicit new-path hooks, then the required stable all-files gate after code settles. Reuse unaffected root/state/builder/runtime evidence where inputs remain unchanged. No new privileged scenario, Docker, image build/pull/transfer, registry/live target, Git or hook activation is authorized; identify any genuinely invalidated root-boundary proof by exact existing scenario before repeating it.

Resume: none for ticket 06. Both original criteria and the reopened defining-owner/cap obligation are observed. The preserved original native44 discriminator parameter remains failed for its documented conflicting fixture producers; separate complete native44 reader cases supply positive admission and original-byte refusal proof. No expectation, runtime rule or ticket 05 exception was widened. Return whole-spec scheduling to the coordinator.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Live and retained readers use the same effect-free input, container, frontend and emulator validation owners without constructing a coordinator.
- [x] Focused caller tests retain release applicability, display-only versus full frontend evidence, backend-specific requirements, and refusals for malformed or missing original proof.

## Blocked by

None

## Progress

### 2026-12-22 04:59 UTC

The shared native validation cutover is complete. `host/native/validation/` defines input credentials and lineage, container isolation and mounts, frontend/display and keyboard evidence, emulator/backend/exit evidence, authenticated captures, transport proof, provider proof, refusal checks and qualification projection. `native/case.py` defines the shared case record. The read-only settings protocol borrows existing configuration rather than extracting CLI or lifecycle ownership.

`native/reports/{admission,provider,originals}.py` owns original private artifact reads and their admission ordering. Live coordination, retained probe readers and specialized guest review call those owners without constructing a coordinator for saved validation. Live acquisition, publication, ownership, deadlines and cleanup remain at their effectful owners. Effect-free means no external I/O; the original in-memory transport outcomes and typed provider diagnostic-failure updates are preserved.

Source callers migrated in `host/{native_integration,native_preparation,integration_evidence,integration_results,integration_recovery,integration_system}.py`. Test/helper consumers migrated under local native delivery/observations, local coordination/recovery/review/qualification and Wolf fixture assembly. The installed-resource fixture now imports every new defining owner before asserting that native coordination has not initialized.

Test ownership moved under `tests/integration/local/native/validation/`. This includes cohesive session, emulator, backend and frontend modeled producers, explicit clock/inventory inputs, evidence construction, and capture/input/frontend/DuckStation/xemu cases. The original reader-contract and saved-proof-integrity modules moved there intact. Their old files were removed, not retained as aliases. Fixture executable paths still resolve the original maintained local children. The reader-module LSP move timed out without moving it; the checked editor completed that move. The saved-proof module moved through LSP.

Collection used:

```sh
uv run --frozen --no-sync pytest --collect-only -q \
  tests/integration/local/test_native_integration.py \
  tests/integration/local/test_native_reader_contracts.py \
  tests/integration/local/test_saved_proof_integrity.py \
  tests/integration/local/test_saved_integration_results.py \
  tests/integration/local/test_mrboom_host.py \
  tests/integration/local/test_xenia_host_review.py \
  tests/integration/local/test_runtime_evidence_recovery.py
```

The final command replaces the two moved filenames with `tests/integration/local/native/validation/` and retains the other five modules. Multiset comparison removes only node paths and preserves all **1,386 test/parameter identities**, without missing or doubled cases. A separate AST comparison preserves all decorators and **220 assertions across the 26 split test declarations**. No marker, parameter, assertion or prerequisite was weakened.

All behavioral commands used `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv run --frozen --no-sync pytest -p no:cacheprovider -q`, without coverage. The completed bounded selections passed **187 tests**:

- **92 passed in 13.19 seconds.** In `test_mrboom_host.py`, the exact functions were `test_duckstation_completion_compares_original_independent_receipts`, `test_native_xemu_requires_honest_surface_actor_and_independent_completion` and `test_collected_xemu_config_paths_survive_private_reduction`. In `test_xenia_host_review.py`, they were `test_artifact_review_replays_complete_native_proof_before_publication` and `test_selected43_xenia_review_replays_synchronous_fresh_and_cold`. In `test_runtime_evidence_recovery.py`, they were `test_live_and_saved_pre_chord_refusal_admit_only_original_partial_log` and `test_live_and_saved_launcher_refusal_reopen_original_evidence`. All original parameters ran for these seven functions.
- **34 passed in 45.66 seconds.** Under `native/validation/`, selected `test_frontend.py::test_native_frontend_uses_separate_identity_input_and_capture_contract[None]`, `test_frontend.py::test_display_scope_retains_independent_render_and_integrity_gates[None]` and its `[damage12]` parameter, all parameters of `test_duckstation.py::test_native_duckstation_renderer_requires_its_actual_wayland_contract`, and `test_captures.py`.
- **55 passed in 21.29 seconds.** Ran `native/validation/test_reader_contracts.py` and these exact functions in `test_saved_proof_integrity.py`: `test_direct_reader_refuses_unavailable_original_shared_proof`, `test_valid_direct_reader_and_composition_preserve_whole_case`, `test_review_entry_refuses_missing_shared_proof_before_recording_any_review`, `test_optional_evidence_escape_never_opens_outside_private_file` and `test_full_capture_comparison_refuses_same_geometry_same_size_replacement`. All original parameters ran for those functions.
- **Five passed in 29.89 seconds.** Under `native/validation/`, selected `test_input.py::test_invalid_proc_credentials_deny_input_and_preserve_cleanup[missing-Uid]`, `test_input.py::test_effective_native_gpu_devices_allow_inspected_input_gate[/dev/dri/renderD128]`, `test_input.py::test_effective_unknown_or_mismatched_device_denies_input_and_still_cleans[/dev/sda-/dev/sda-rwm]`, `test_xemu.py::test_xemu_xiso_structure_accepts_supported_extents_on_stock_media_routes[33-28-71680-.iso]` and `test_xemu.py::test_xemu_xiso_structure_missing_evidence_cannot_pass_or_be_media_absence[disc_format-.iso]`.
- **One passed in 14.99 seconds.** The distinct bounded diagnostic was `native/validation/test_frontend.py::test_native_frontend_uses_separate_identity_input_and_capture_contract[damage2]`, with `-o faulthandler_timeout=5`. Its stack showed the unchanged resolution fixture waiting for its original child; the original refusal and cleanup assertions passed.

Two earlier selections were too broad for their finite deadlines. The whole new validation directory expired after 360 seconds with 78 completed markers, and the input/reader/saved-proof/xemu selection expired after 180 seconds with 30 completed markers. Neither produced an aggregate result or was repeated. The completed smaller selections above establish the ticket's affected contracts; the interrupted commands are not passing-suite evidence. No known original ticket 02–05 failure was reconfirmed or repaired.

Initial collection exposed an eager result-reader import cycle. The final reader preserves the existing deferred assembly boundary, importing shared report admission instead of the coordinator. `retained_artifact_path` stays at its original defining owner and all its original callers remain direct. No configuration/lifecycle owner, compatibility wrapper, new suppression category or validation exception was introduced. The final keyword-only call spelling preserves argument expressions and evaluation order.

A fresh final noneditable wheel built with cached Hatchling 1.27.0 and existing trove-classifiers, without downloads. Offline installation used a new ordinary Python 3.14.0 environment and no dependency installation. Exact membership/byte comparison matched all **220 current package Python resources**. From outside the checkout, `native_executable_fixtures/installed_native_transport.py` passed installed origins and coordinator-independent imports for every new owner, checked-source framing, both fixed local modes without invoking sudo, the isolated deployment ZIP, read-only native selection/help and no-write cleanup preview in **3.81 seconds**. Only existing host dependencies were borrowed. This is installed host proof, not builder, stock-image or native-target qualification. Those execution boundaries did not change.

The direct cap checker passed all **38 extracted source/test/helper files**, including the installed smoke:

```sh
.venv/bin/python -B scripts/check_python_code_lines.py \
  src/batocera_gow/host/native/validation/*.py \
  src/batocera_gow/host/native/reports/*.py \
  src/batocera_gow/host/native/case.py \
  tests/integration/local/native/validation/*.py \
  tests/integration/local/native_executable_fixtures/installed_native_transport.py
```

Final explicit-path hooks included every added source/test/helper path, affected import consumer and maintained documentation. The required all-files command followed in the same finite 900-second operation, which completed successfully in **197.69 seconds**:

```sh
changed_python=(
  src/batocera_gow/host/native/case.py
  src/batocera_gow/host/native/reports/*.py
  src/batocera_gow/host/native/validation/*.py
  src/batocera_gow/host/{integration_evidence,integration_recovery,integration_report,integration_results,integration_review_session,integration_system,native_integration,native_preparation}.py
  tests/integration/local/native/delivery/{test_preparation_admission,test_preparation_cleanup}.py
  tests/integration/local/native/observations/{executable_fixtures/legacy_init_seed,test_process_identity}.py
  tests/integration/local/native/validation/*.py
  tests/integration/local/native_executable_fixtures/installed_native_transport.py
  tests/integration/local/{test_cleanup_staging,test_development_snapshot,test_image_qualification,test_integration_recovery,test_integration_system_protocol,test_mrboom_host,test_native_integration,test_native_local,test_native_local_root_recovery,test_native_transfer,test_parent_input_gate,test_renderer_provider,test_runtime_evidence_recovery,test_saved_integration_results,test_xemu_host_review,test_xenia_host_review}.py
  tests/integration/wolf/conftest.py
)
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never \
  uv run --frozen --no-sync pre-commit run --files "${changed_python[@]}" \
  docs/current/tooling.md docs/standards/repo-layout.md \
  docs/active/specs/python-structure/tickets/06-native-validation.md
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never \
  uv run --frozen --no-sync pre-commit run --all-files
```

Both final runs passed without modifying files. Ruff check/format, whole-project strict mypy, Basedpyright, Prettier and Detect secrets passed explicitly. The all-files run also passed Alejandra, Statix and deadnix; those Nix hooks had no inputs in the explicit selection. Earlier formatting/import diagnostics were fixed at their source. No hook was installed or activated.

An independent read-only reviewer compared the defining validation/admission owners and live, retained, review and qualification callers with the captured originals, then reviewed the final keyword calls against their actual signatures. No introduced correctness, security, maintainability or test-quality defect remained. Proof/privacy checks, original file-read/failure ordering and assertions are preserved. The final call-spelling/formatting changes do not invalidate the observed behavioral results.

No Docker, root fixture, image build/pull/transfer, registry or other network access, live target, service action, Git operation or hook activation ran. No full behavioral suite was run. Ticket 06 has no remaining blocker or resume action; the coordinator can reassess its dependents without changing ticket 05's unapproved fixture disposition.

### 2026-12-22 09:03 UTC

The complete maintained-file inventory still reports `native_transport.py` at 1,314 and `audio_health.py` at 1,086 code lines. Their pure retained-fact validation belongs to this ticket's shared-validation responsibility and is not a source exception for the final hook. The coordinator therefore returned this ticket to Pending for that bounded remainder. The previously delivered validator/case/report-admission interfaces, 187 focused passes and installed/static evidence retain their stated scope; they did not prove those untouched files met the full-spec cap. Resume with those two defining owners and their actual live/saved/checked-source consumers, not another coordinator lifecycle extraction.

### 2026-12-22 09:53 UTC

The reopened scope is eligible against ticket 03's final dispatcher and ticket 05's current 50 passing root outcomes. Reviewed the complete approved spec, exploration, execution-boundary research, current prerequisite records, source/resource readers and configured checks. The remaining transport and Pulse retained-fact checks will use defining owners under the existing `native/validation/` package. Acquisition and cleanup authority stay with their existing effectful owners.

Before editing the directly affected tests, collected `test_audio_health.py`, `test_native_transport_probe.py` and `test_native_transport_diagnostic.py` with `.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q`. All 524 test/parameter identities were retained for final comparison. This is collection evidence, not behavioral proof.

The final bounded checks will cover the moved pure cases and actual live/saved readers, both large checked-source settlement cases, isolated local loading, the separate deployment ZIP and a fresh offline noneditable wheel. Final direct caps include replacement roots and every extracted owner, test and helper. Explicit new-path hooks precede the required stable all-files gate. No builder/runtime/image input is changing; their unchanged proof does not need a redundant run.

The coordinator owns the disposition for the existing durable transport and terminal root cases' changed host validator import. No privileged test, Docker operation, image build/pull/transfer, registry/network/live-target action, service/policy change, Git operation or hook activation has run. Continue integration and unprivileged proof while that narrow disposition is resolved.

### 2026-12-22 10:08 UTC

The initial pure transport/audio selection had **one failed and 328 passed in 0.87 seconds**. The failed original parameter is now `native/transport/test_retained_transport.py::test_transport_reducer_requires_supported_release_backend_pair[44-wayland]`. Its unchanged `legacy_transport_receipts()` supplies an expected producer of `1x1@120`, while its unchanged `transport_consumers_fixture()` supplies `1280x720@60` and matching dimensions. The test changes only release/backend/compositor before demanding success. The original consumer validator already required equal producers and dimensions. The moved validator retains that requirement.

Static provenance includes the original test body, decorators, helper dispatch and defining imports, both unchanged fixture defaults, all 30 transport executable declarations and 24 constants. No monkeypatch applies in this parameter. This conflict is not being represented as a previously observed ticket 02–04 failure, repaired under ticket 05's exception or relabeled a pass. The coordinator required preserving it and obtaining independent positive proof.

Both existing `test_image_qualification.py::test_retained_native_transport_reopens_original_independent_bytes` parameters pass. Each first admits the complete original native44 receiver run, then corrupts original root or consumer bytes and requires refusal without rewriting the report. They supply the required coherent positive native44 admission and original-proof refusal independently of the conflicting parameter.

`host/native_transport.py` and `host/audio_health.py` are removed. Retained numeric/phase contracts, kernel withdrawal, consumer/frame/focus evidence, preparation joins, terminal shutdown and final transport reduction now have defining owners under `native/validation/transport_*.py`. The provider error translation moved into the existing `native/validation/provider.py`, not a second wrapper owner. Pulse contracts, complete structured comparison, discovery, protected views, owned routes and ordered service preservation use six stdlib defining owners in the same package. No acquisition, filesystem read, coordinator construction or cleanup authority moved into validation.

Actual host/live/saved/review/qualification and target readers use those definitions. Both checked source inventories, dependency order and admitted keys include the six Pulse modules. The local loader creates their empty package namespace before evaluating dependencies; ordinary deployment ZIP assembly includes the same sources and namespace. The installed fixture checks every new defining owner before coordinator initialization.

The two oversized transport tests and the audio test now have cohesive feature groups. The directly affected request/lifecycle section also moved out of `test_input_transport.py`, whose retained process/node/pidfile boundary remains intact and below the cap. Credentialed admission helpers, SDL/consumer fixtures, context/terminal/stock fixtures and legacy corruption controls have focused defining owners. Shared `legacy_receiver_row`, Xenia judgments and original review operands no longer come from sibling test modules. Fixture executable paths still resolve the original maintained children.

Collection before/after preserves all **556 test/parameter identities**, comprising the original 524 transport/audio identities and 32 affected input-transport identities. Node paths alone changed. AST comparison preserves all 112 original test signatures/decorators and all **792 assertions**, including helpers. All 78 original transport/audio executable declarations and 30 constants match after defining-name, docstring and signature-backed keyword normalization. No scenario, parameter, ID, marker, assertion or prerequisite changed. An intermediate observation collection attempted before `transport_proof.py` existed reported two import errors; final collection passes.

Observed bounded commands use `.venv/bin/python -B -m pytest -p no:cacheprovider -q`, without coverage:

- The four new audio modules plus the three live Pulse functions, two saved Pulse functions, the two native44 original-transport byte cases and `native/validation/test_saved_proof_integrity.py::test_direct_qualifier_refuses_missing_full_original_pulse_proof` passed **116 cases in 114.17 seconds**. The live functions are `test_live_pulse_preservation_keeps_cleanup_and_private_evidence`, `test_live_selected_session_restores_idle_pulse_fallback` and `test_live_pulse_withdrawal_shares_cleanup_deadline`. Saved functions are `test_saved_audio_assessment_recomputes_complete_original_operands` and `test_saved_pulse_lifecycle_refuses_unbound_case_proof`. This bounded command is not being repeated.
- `native/delivery/test_checked_source.py`, the fixed local-native execution test, `test_native_local_storage.py` and observation `test_pulse_{queries,endpoints,modules,nondefault}.py` plus `test_snapshot.py` passed **52 cases in 3.77 seconds**. Both large checked frames retained real control/provider and image-stream settlement.
- Moved graphics, SDL events, real-child phase parameters, four existing terminal-signal orderings, context controls, retained input process/node/pidfile tests and the existing Xenia independent-review controls passed **76 cases in 10.07 seconds**. The terminal parameters were `pre-reply-normal`, `pre-reply-eof-xio`, `post-reply-forced` and `post-release-normal`.

The coordinator narrowed the existing root grant to the actual changed validator consumers, resolved from collection rather than guessed IDs:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  'tests/integration/local/native/observations/test_transport_collection.py::test_durable_transport_collection_retains_actual_root_bytes_after_init_exit[malformed-stock-labwc]' \
  'tests/integration/local/native/observations/test_transport_collection.py::test_durable_transport_collection_retains_actual_root_bytes_after_init_exit[malformed-xwayland-openbox]' \
  'tests/integration/local/native/observations/test_terminal_collection.py::test_terminal_collection_retains_exact_failed_operation_and_observed_pins[terminal-retired-complete-None-None]'
```

All **three passed in 0.60 seconds**, without skips. Parent pytest stayed unprivileged; only the unchanged maintained `transport_result.py` helper received its original `sudo -n` invocation. Existing real bytes, metadata/owner pins, retired publication, malformed refusal, application retention and cleanup assertions ran unchanged. Coverage bootstrap variables and `PYTEST_ADDOPTS` were absent. Ticket 05's other 47 root outcomes remain valid for unchanged inputs; no other root scenario ran.

The first explicit cap found only the directly affected `test_input_transport.py` at 584 code lines. Its cohesive request/lifecycle move fixes that owned remainder without compression. Direct focused caps then pass, including retained replacements, helpers and the checked loader. Explicit-path Ruff initially fixed import/format extraction diagnostics; a subsequent complete 73-Python-path static/hook selection passed unchanged in 40.62 seconds. Final review folded the tiny provider translator into its existing owner, reducing the final supplement to 72 paths. Final wheel/cap/static/all-files evidence follows below.

### 2026-12-22 10:12 UTC

Ticket 06 is Done. Both original criteria and the reopened cap obligation are observed. The one conflicting original producer parameter recorded above remains failed and untouched; its own positive assertion is not being claimed as verified. Existing complete native44 reader cases independently establish the required positive admission and refusal outcome. No new test or identity was added to conceal or replace that parameter.

The final direct checker passed all **96 focused files**, including every earlier and newly extracted validator/report/case owner, retained validation replacements, both checked loader/resource owners, feature tests and helpers, shared fixtures, the retained input boundary and installed smoke:

```sh
.venv/bin/python -B scripts/check_python_code_lines.py \
  src/batocera_gow/host/native/validation/*.py \
  src/batocera_gow/host/native/reports/*.py \
  src/batocera_gow/host/native/case.py \
  src/batocera_gow/host/native/transport/{loader,sources}.py \
  tests/integration/local/native/transport/*.py \
  tests/integration/local/native/validation/*.py \
  tests/integration/local/native/validation/audio/*.py \
  tests/integration/local/native/observations/{legacy_transport_fixtures,transport_fixtures,test_terminal_collection}.py \
  tests/integration/local/{audio_fixtures,test_input_transport}.py \
  tests/integration/local/native_executable_fixtures/installed_native_transport.py
```

The six transport defining owners have 75, 336, 318, 235, 390 and 92 code lines for contracts, kernel, consumers, preparation, terminal and proof respectively. The existing provider replacement has 104. Pulse contracts, structured comparison, discovery, views, routes and preservation have 23, 65, 323, 329, 136 and 307. The checked loader has 452 and the retained input test has 368. The removed 1,314/1,086-code-line roots have no compatibility path or oversized replacement. No ticket 06-owned source/test/helper remainder exceeds 500.

A fresh final noneditable wheel built offline using the existing cached build tools, then reinstalled with `--offline --reinstall --no-cache --no-deps` into the owned ordinary Python 3.14.0 environment. Exact archive membership and byte comparison matched all **239 current package Python resources**. From outside the checkout, the maintained installed transport fixture passed in **2.98 seconds**. Every defining owner resolved under the installed environment. Coordinator-independent imports, the bounded checked frame, both fixed local modes without invoking sudo, the isolated separate deployment ZIP, read-only native selection/help and no-write cleanup preview all passed. Only existing host dependencies were borrowed; the developer editable `.pth` was not processed. This is installed host/resource proof, not builder, stock-image, native-tar or live-target qualification.

The final 72-Python-path explicit hook supplement passed unchanged in **42.10 seconds**. Ruff check/format, whole-project strict mypy, Basedpyright, Prettier and Detect secrets passed; selected Nix hooks had no inputs. The mandatory final command then passed unchanged in **175.34 seconds** with its finite 900-second deadline:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never \
  uv run --frozen --no-sync pre-commit run --all-files
```

All configured hooks passed, including Alejandra, Statix and deadnix. No hook was installed or activated. These final unchanged gates cover the folded provider owner and final resources, not an earlier wheel or intermediate source state.

Final correctness, security, maintainability, test-quality and spec review preserves the original 78 executable declarations, 30 constants, 556 collection identities, 112 test signatures/decorators and 792 assertions. New public helper names identify their focused contracts; package initializers do not re-export old paths. No second coordinator, generic utility package, numbered split, mixin, formatting compression, hidden external read or widened removal authority was introduced. Original private errors, release/backend applicability, Pulse discovery/withdrawal/preservation, exact container/process identity and terminal budgets remain intact.

Final added/changed Python paths, with brace expansion only for repeated prefixes:

```text
src/batocera_gow/host/native/validation/{audio_contracts,structured_preservation,pulse_discovery,pulse_views,pulse_routes,pulse_preservation,transport_contracts,transport_kernel,transport_consumers,transport_preparation,transport_terminal,transport_proof,transport,provider}.py
src/batocera_gow/host/native/transport/{loader,sources}.py
src/batocera_gow/host/{integration_report,integration_results,integration_retention,native_integration,native_matrix,remote}.py
src/batocera_gow/host/remote_payload/native/{session,observations/pulse,observations/snapshot}.py
tests/integration/local/native/transport/{__init__,conftest,admission_fixtures,consumer_fixtures,context_fixtures,legacy_corruption_fixtures,loss_fixtures,sdl_fixtures,stock_fixtures,terminal_fixtures,test_consumer_admission,test_context,test_entrypoint,test_focus,test_graphics,test_kernel_destruction,test_legacy_focus,test_legacy_requests,test_loss,test_phases,test_receiver_admission,test_receiver_failures,test_receiver_lifecycle,test_retained_kernel,test_retained_roles,test_retained_terminal,test_retained_transport,test_root_context,test_sdl_events,test_terminal_lifecycle,test_terminal_signal}.py
tests/integration/local/native/validation/audio/{__init__,conftest,service_fixtures,test_discovery,test_lifetime,test_retained_proof,test_structured_preservation}.py
tests/integration/local/native/validation/xenia_review_fixtures.py
tests/integration/local/native/observations/{legacy_transport_fixtures,transport_fixtures,test_terminal_collection}.py
tests/integration/local/{audio_fixtures,test_input_transport,test_native_integration,test_xenia_host_review}.py
tests/integration/local/native_executable_fixtures/installed_native_transport.py
```

Removed `src/batocera_gow/host/{audio_health,native_transport}.py` and `tests/integration/local/{test_audio_health,test_native_transport_probe,test_native_transport_diagnostic}.py`. Updated current tooling, repository layout, the maintained test selector and this ticket with the cutover.

No full behavioral suite, slow-batch repeat, additional privileged parameter, namespace prerequisite, builder/runtime/image check, Docker operation, image build/pull/transfer, registry/network/live-target action, production/service/policy change, Git operation or hook activation ran. Builder/runtime/image inputs remain unchanged. Ticket 05 retains its 47 unchanged root outcomes plus the three fresh affected outcomes above; the grant did not become general root authority. No blocker or resume action remains. A final ticket-only Markdown/secret check follows this evidence-only update and does not invalidate executable proof.
