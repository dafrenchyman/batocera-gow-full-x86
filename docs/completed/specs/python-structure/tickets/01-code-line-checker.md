# 01: Code-line checker and inventory

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Add the stdlib-only `scripts/check_python_code_lines.py` as a direct checker for the supplied maintained Python file inventory. Use the existing project interpreter and local test environment. Keep hook activation in ticket 25.

Owner: CodeLineChecker, with coordinator review and final-gate reconciliation complete. The user's implement-spec invocation authorized this eligible local ticket with no prerequisite or conditional input. The checker, focused CLI tests and usage documentation are implemented. No hook activation, application moves, dependency installation, builds, remote actions or Git mutations ran for this ticket. The coordinator approved retaining the final hook's formatting-only change to the existing exploration inventory table; its cells are unchanged.

Verification used the approved supplied-file CLI seam with real temporary files and a stdlib-isolated subprocess on the existing Python 3.14.0 environment. Focused tests, targeted configured Python checks and the explicit added-path hook supplement passed. Installed, builder and remote proof are inapplicable to this repository-only checker. Ticket 25 still owns hook activation; ticket 26 owns installed/image evidence for later source changes.

Delivered: all original criteria and final verification are observed. The unchanged checker and its explicit added-path checks retain their recorded passing evidence. Ticket 02's subsequent stable all-files hook run supplies the missing shared final gate without repeating the checker tests or inventory. No implementation resume point remains. Hook activation stays blocked on the complete source/test refactor in ticket 25.

## Acceptance criteria

Source obligations: [Code-line checker](../spec.md#code-line-checker), [Testing Decisions](../spec.md#testing-decisions).

- [x] `scripts/check_python_code_lines.py` audits explicitly supplied files and reports each offending path and count.
- [x] Counting tests distinguish 500 from 501, exclude actual docstrings, comments and blank lines, and count inline code and ordinary multiline literals. Include comment-looking string data and code sharing a docstring line.
- [x] Unreadable or unparsable input fails. The checker is usable directly without enabling the hook.

## Blocked by

None.

## Progress

### 2026-12-21 08:04 UTC

Implemented the stdlib-only supplied-file checker and documented direct selected-file and filesystem-inventory usage in `docs/current/tooling.md`. The checker parses actual docstring owners with `ast`, excludes comments with `tokenize`, converts AST UTF-8 byte columns to character columns and counts remaining nonblank physical lines once. Parenthesized/concatenated docstrings, ordinary multiline literal data and explicit continuation syntax retain the specified distinctions. It reports every selected over-limit path/count and continues after input failures. No hook was enabled.

Observed verification after implementation:

- `uv run --frozen --no-sync pytest -q tests/integration/local/test_python_code_lines.py`: **36 passed**, 1.43 seconds. Real subprocesses use `-I -S -B`, run outside the checkout and need only stdlib. Cases cover 500/501, nested module/class/function/async docstrings, Unicode byte/character offsets including short trailing syntax, mixed docstring/code boundaries, comment-looking multiline data, blank literal lines, explicit continuation lines, selected-file isolation, multiple failures, syntax/tokenization/encoding/NUL errors, missing paths/directories, source encoding cookies and missing CLI arguments.
- `uv run --frozen --no-sync ruff check scripts/check_python_code_lines.py tests/integration/local/test_python_code_lines.py`: passed.
- `uv run --frozen --no-sync ruff format --check scripts/check_python_code_lines.py tests/integration/local/test_python_code_lines.py`: passed, both files already formatted.
- `uv run --frozen --no-sync mypy scripts/check_python_code_lines.py tests/integration/local/test_python_code_lines.py`: passed, no issues in two files.
- `uv run --frozen --no-sync basedpyright --level error scripts/check_python_code_lines.py tests/integration/local/test_python_code_lines.py`: passed, zero errors.
- Initial focused checks exposed CLI `print` diagnostics, one long test-data literal and an uninitialized typed argparse attribute. These were corrected without suppressing rules. The final format-only quote correction does not invalidate the passing behavioral result.
- `uv run --frozen --no-sync pre-commit run --all-files`: **incomplete**, terminated at the 60-second command deadline during Detect secrets. Ruff check/format, whole-project mypy/Basedpyright and the applicable Nix hooks passed before termination. Prettier reported a formatting-only change to `explore.md`'s existing four-row inventory table; direct comparison confirmed identical cells and the coordinator authorized retaining it. Detect secrets has no observed pass/fail result for this run.
- `uv run --frozen --no-sync pre-commit run --files scripts/check_python_code_lines.py tests/integration/local/test_python_code_lines.py docs/current/tooling.md docs/active/specs/python-structure/tickets/01-code-line-checker.md`: **passed**, exit 0 in 18.64 seconds. Ruff check/format, mypy, Prettier, Basedpyright and Detect secrets passed; Nix-only hooks correctly skipped. This explicitly covered both added Python paths but does not replace the incomplete all-files gate.

The complete filesystem inventory selected every regular `*.py` found with `Path.rglob` under `src/` and `tests/` and supplied the resulting 498 paths to the checker's `main`. Selection did not consult Git, so untracked additions, including the new test file, were included. The checker returned 1 for existing over-cap files and reported **zero input errors**. These counts are refactor inputs, not passing cap compliance:

| Tree     | Python files | Within 500 | Over 500 | Largest code-line count |
| -------- | -----------: | ---------: | -------: | ----------------------: |
| `src/`   |          154 |         99 |       55 |                   8,107 |
| `tests/` |          344 |        280 |       64 |                  11,242 |
| Total    |          498 |        379 |      119 |                  11,242 |

Every over-cap file and its observed code-line count:

```text
src/batocera_gow/builder/assemble.py: 1251
src/batocera_gow/builder/inventory.py: 1182
src/batocera_gow/host/audio_health.py: 1086
src/batocera_gow/host/build.py: 1711
src/batocera_gow/host/cleanup.py: 601
src/batocera_gow/host/cleanup_images.py: 811
src/batocera_gow/host/ghcr_resume.py: 1030
src/batocera_gow/host/ghcr_wire.py: 690
src/batocera_gow/host/integration_recovery.py: 1765
src/batocera_gow/host/integration_report.py: 1343
src/batocera_gow/host/integration_results.py: 1430
src/batocera_gow/host/integration_retention.py: 1705
src/batocera_gow/host/integration_review_session.py: 589
src/batocera_gow/host/native_artifacts.py: 1426
src/batocera_gow/host/native_delivery.py: 761
src/batocera_gow/host/native_image_archive.py: 594
src/batocera_gow/host/native_integration.py: 8107
src/batocera_gow/host/native_matrix.py: 1125
src/batocera_gow/host/native_preparation.py: 2191
src/batocera_gow/host/native_remote.py: 7150
src/batocera_gow/host/native_transport.py: 1314
src/batocera_gow/host/output_references.py: 1349
src/batocera_gow/host/output_retention.py: 1083
src/batocera_gow/host/parent_input_remote.py: 1705
src/batocera_gow/host/publish.py: 1319
src/batocera_gow/host/qualification_checks.py: 1457
src/batocera_gow/host/remote.py: 756
src/batocera_gow/host/remote_payload/beta_activation.py: 589
src/batocera_gow/host/remote_payload/operations.py: 610
src/batocera_gow/host/stock_resume.py: 641
src/batocera_gow/runtime/diagnostics/emulator_probe.py: 6697
src/batocera_gow/runtime/diagnostics/native_transport_probe.py: 1648
src/batocera_gow/runtime/diagnostics/renderer_provider.py: 679
src/batocera_gow/runtime/diagnostics/transport_probe.py: 1758
src/batocera_gow/runtime/diagnostics/xenia_bootstrap.py: 612
src/batocera_gow/runtime/emulator_lifecycle.py: 1065
src/batocera_gow/runtime/labwc_session.py: 1042
src/batocera_gow/runtime/legacy_input.py: 607
src/batocera_gow/runtime/mounted_media.py: 787
src/batocera_gow/runtime/native_diagnostics.py: 3266
src/batocera_gow/runtime/native_frontend.py: 1129
src/batocera_gow/runtime/native_keyboard.py: 1520
src/batocera_gow/runtime/native_stock_lifecycle.py: 672
src/batocera_gow/runtime/native_transport_diagnostic.py: 1621
src/batocera_gow/runtime/resolution_adapter.py: 508
src/batocera_gow/runtime/resolution_contract.py: 952
src/batocera_gow/runtime/runtime.py: 1263
src/batocera_gow/runtime/source_log_supervisor.py: 674
src/batocera_gow/runtime/stock_shortcut_service.py: 1787
src/batocera_gow/runtime/stock_shortcut_worker.py: 680
src/batocera_gow/runtime/system_probe.py: 758
src/batocera_gow/runtime/system_support.py: 1042
src/batocera_gow/runtime/system_timing.py: 887
src/batocera_gow/runtime/system_winebus.py: 815
src/batocera_gow/runtime/xenia_wrapper.py: 517
tests/integration/builder/assembly_fixtures.py: 568
tests/integration/local/native_executable_fixtures/desktop_observation.py: 814
tests/integration/local/native_executable_fixtures/keyboard_lifecycle.py: 696
tests/integration/local/native_executable_fixtures/shortcut_control.py: 823
tests/integration/local/native_executable_fixtures/transport_lifecycle.py: 1973
tests/integration/local/test_additive_inventory.py: 773
tests/integration/local/test_audio_health.py: 779
tests/integration/local/test_beta_activation.py: 690
tests/integration/local/test_build_boundaries.py: 1412
tests/integration/local/test_builder_operation_contracts.py: 1038
tests/integration/local/test_cleanup_images.py: 1160
tests/integration/local/test_delivery.py: 1334
tests/integration/local/test_development_snapshot.py: 1108
tests/integration/local/test_duckstation_wrapper.py: 757
tests/integration/local/test_emulator_lifecycle.py: 1297
tests/integration/local/test_emulator_media.py: 2675
tests/integration/local/test_emulator_probe_contracts.py: 2388
tests/integration/local/test_ghcr_resume.py: 1502
tests/integration/local/test_image_qualification.py: 1890
tests/integration/local/test_input_acquisition_contracts.py: 1206
tests/integration/local/test_input_transport.py: 589
tests/integration/local/test_integration_command.py: 668
tests/integration/local/test_integration_recovery.py: 1607
tests/integration/local/test_integration_retention.py: 1131
tests/integration/local/test_integration_system_protocol.py: 981
tests/integration/local/test_managed_wolf.py: 517
tests/integration/local/test_mounted_media.py: 653
tests/integration/local/test_mrboom_host.py: 1919
tests/integration/local/test_native_bus.py: 591
tests/integration/local/test_native_delivery.py: 1991
tests/integration/local/test_native_integration.py: 11242
tests/integration/local/test_native_retention_observer.py: 1569
tests/integration/local/test_native_state.py: 937
tests/integration/local/test_native_stock_lifecycle.py: 1051
tests/integration/local/test_native_transfer.py: 1962
tests/integration/local/test_native_transport_diagnostic.py: 727
tests/integration/local/test_native_transport_probe.py: 3259
tests/integration/local/test_output_cleanup.py: 555
tests/integration/local/test_output_references.py: 879
tests/integration/local/test_parent_input_gate.py: 849
tests/integration/local/test_parent_input_remote.py: 589
tests/integration/local/test_probe_behavior.py: 956
tests/integration/local/test_registration.py: 569
tests/integration/local/test_remote_operation_contracts.py: 2917
tests/integration/local/test_renderer_provider.py: 892
tests/integration/local/test_runtime_boundaries.py: 807
tests/integration/local/test_runtime_evidence_recovery.py: 1873
tests/integration/local/test_runtime_state_contracts.py: 1128
tests/integration/local/test_saved_integration_results.py: 1035
tests/integration/local/test_stock_base_publication.py: 770
tests/integration/local/test_stock_bases.py: 1154
tests/integration/local/test_stock_shortcut_worker.py: 597
tests/integration/local/test_system_probe.py: 1197
tests/integration/local/test_transport_diagnostic_contracts.py: 1231
tests/integration/local/test_transport_probe_behavior.py: 1101
tests/integration/local/test_visual_session_contracts.py: 536
tests/integration/local/test_xenia_bootstrap.py: 625
tests/integration/local/test_xenia_host_review.py: 1288
tests/integration/local/test_xenia_native.py: 567
tests/integration/runtime/runtime_container_tests.py: 1087
tests/integration/runtime/test_parent_input.py: 953
tests/unit/runtime/test_labwc_session.py: 971
tests/unit/runtime/test_native_frontend.py: 1627
tests/unit/runtime/test_resolution_adapter.py: 670
```

Direct correctness, security, maintainability and test-quality review found no remaining implementation blocker. All three original behavior criteria have observed evidence. The final all-files gate remains missing, so this ticket is Blocked rather than Done. Next action is the coordinator-owned final-gate command recorded under What to build.

### 2026-12-21 08:36 UTC

The missing final gate is resolved. [Ticket 02](02-native-transport-loaders.md#progress) records `uv run --frozen --no-sync pre-commit run --all-files` passing unchanged in 152.96 seconds, including Detect secrets. The checker, counting tests and their dependencies are unchanged, and the original explicit added-path supplement already passed. Coordinator inspection found the AST/tokenizer accounting and real supplied-file CLI evidence applicable. Reused that valid shared result under the lifecycle evidence rules; no checker test or complete inventory was repeated. All original criteria and required verification are now satisfied, so this ticket is Done. Ticket 25 still cannot activate the hook until the full maintained inventory passes.
