# 02: Simplify catalog tests without removing real stock inputs

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Retain both full `tests/assets/media/stock-es_systems-v43.1.cfg` and `stock-es_systems-v44.cfg` for actual host consumers. Simplify redundant total assertions and research-JSON synchronization; remove `reconcile_inventory` and reconciliation-only helpers if no maintained consumer remains.

Use small representative inputs at appropriate XML/record-level seams for parsing and media rules. Do not make a small fixture pass by bypassing or weakening selected-stock admission. Keep compact per-release command/backend/format compatibility and installed-overlay protection. Preserve historical licensing and source research.

Required inputs are `runtime/media_catalog.py`, `stock_contract.py`, host preparation/media/report consumers and existing catalog/media tests. [The test audit](../research/behavior-based-test-audit.md) identifies actual consumers and useful failure contracts. No prerequisite ticket is required; coordinate shared catalog files with system-check work.

Completion: the coordinator reviewed the report-caller cleanup against the retained catalog and media checks. The final all-files gate passed; no new native run was required.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contract: [catalog test simplification](../spec.md#test-simplification-standards-and-migration).

- [x] The full 43.1 and 44 catalogs remain actual host selection, preparation and reporting inputs, including isolated `EmulatorProbe.select` subprocesses and compact release-specific command/backend/format checks.
- [x] Small XML fixtures reject malformed XML, duplicate IDs and missing required fields without bypassing selected-stock admission.
- [x] Representative records distinguish emulator/core shapes, non-ROM directories and both launcher forms without claiming stock-byte authentication.
- [x] Duplicated release totals and research-copy agreement no longer gate ordinary application acceptance. Unused reconciliation-only code is removed and historical rights/source research remains intact.
- [x] Private selection, exact replay, no-reroll, companion/read-only behavior and redaction remain covered.
- [x] The meaningful Xenia stock-subtree overlay protection remains covered.
- [x] Focused parser/media checks and real-catalog consumer checks pass.
- [x] Testing instructions explain why the full inputs remain and where small fixtures are appropriate.
- [x] The final all-files gate and independent review settle the remaining cleanup criterion in this ticket.

## Blocked by

None.

## Progress

### 2026-12-04 06:57 UTC

Separated representative XML decoding from selected-stock admission, replaced research-copy reconciliation and duplicated release-total assertions with parser/refusal and real consumer contracts, and moved media inspection fixtures to small records. Added both-release isolated `EmulatorProbe.select` selection, exact replay and changed-selection/no-reroll coverage. Existing companion, private-record, read-only and Xenia subtree checks remain in place; both full stock XML inputs and historical research are untouched.

These edits are not yet verified. Focused tests and CLI/process smoke await the coordinator's settled coverage configuration/root conftest handoff; catalog operations documentation awaits explicit `tests/README.md` release. The ticket remains In progress with all acceptance boxes unchecked until observed results and the shared integration gate/review.

### 2026-12-04 07:02 UTC

Focused catalog/media behavior and actual caller/process checks pass under host Python3.14 after CoverageCutover released the settled configuration/root conftest. The first run completed all154 test items successfully but failed during pytest session finalization while cleaning an unrelated historical temporary directory. No unrelated temporary data was removed. A fresh owned `--basetemp` isolated the final runs:

- `python -m pytest -q` with `test_media_catalog.py`, `test_mounted_media.py`, `test_media_qualification.py`, `test_xenia_install.py` and `test_host_artifact_contracts.py`:154 passed in2.62seconds. This covers representative parsing/refusals, complete selected-release reporting/case admission, exact private replay/companions and actual Xenia backend-subtree preservation.
- `test_emulator_media.py -k 'selected_release_catalog or reproduction or media_errors or eligible_bytes or absence or unsupported_packaged_case or packaged_selection'`:28 passed,299 deselected in8.27seconds. Both full catalogs reached the real isolated `EmulatorProbe.select` subprocess, preserving private exact replay, read-only metadata and changed-selection/no-reroll refusal.
- `test_image_qualification.py::test_session_configuration_revalidates_selected_stock_and_settings`:6 passed in0.31seconds, including real native configuration intake for both selected catalogs and invalid-setting refusal.
- The installed `batocera-gow-media` process passed catalog inspection, synthetic private selection, mode0600 record, exact replay, changed-selection refusal with an alternative present, and public filename redaction. An initial smoke assertion incorrectly used jq array-subsequence `index`; correcting the assertion to `any` required no application change. Synthetic bytes do not establish guest boot or native exit.

Updated `tests/README.md` after its explicit release to describe both retained host inputs, decoding/record-level seams, strict stock admission and focused checks. Historical licensing/source research links remain intact. Released the file to ImagePreparation.

Direct post-check review found no behavior or privacy regression in the parser extraction or representative-record cutover. Selected-stock admission remains unchanged; neither small records nor XML samples bypass it. All original acceptance behaviors above now have focused evidence, but this ticket remains In progress pending the coordinator's integrated static/all-files gate and integration review. No image, network, deployment or Git effects were exercised.

### 2026-12-04 09:15 UTC

Final contract review found no additional parser or consumer defect. `parse_systems` remains an XML decoding seam with exact record assertions and malformed/duplicate/missing-field refusals. Real consumers still use `load_catalog` and its unchanged selected-release admission; representative XML remains explicitly refused there. Both full inputs, launcher forms, extension/core semantics and real selection subprocess coverage are preserved. No source-text or wiring assertions, parser validation or regenerated assets were added.

Split only the two overlong representative XML lines between tags. After that edit, `.venv/bin/python -m pytest -q tests/integration/local/test_media_catalog.py --basetemp="$(mktemp -d /tmp/catalog-final-XXXXXX)"` passed all28 tests in0.13seconds. `.venv/bin/ruff check tests/integration/local/test_media_catalog.py` passed, and `.venv/bin/ruff format --check tests/integration/local/test_media_catalog.py` reported one file already formatted. The initial system `python -m pytest` invocation could not import pytest and ran no tests; the project environment supplied the successful proof.

Ticket remains In progress. The coordinator owns the integrated static/all-files gate and final review. This host-only fixture check establishes no installed-image or native runtime acceptance.

### 2026-12-04 09:27 UTC

Coordinator accepted the actual final fixture and prior consumer evidence:28 final catalog cases passed after the whitespace-only XML change; earlier154 parser/media/host-artifact cases,28 selected real-probe cases and6 native-config intake cases passed with isolated temporary roots. The real media CLI smoke demonstrated selection, private mode0600 replay, changed-selection refusal and public redaction. Neither full XML input was replaced.

All configured all-files hooks passed, including Ruff, mypy, Basedpyright, Prettier, Nix checks and secret detection. Explicit touched-file hooks also passed, including newly added files; full temporary output is `/tmp/ig-static-jfd34jke/hooks-final.log`. Read-only final correctness/security/maintainability review found no evidenced catalog/admission/replay/privacy defect. All ticket02 outcomes are verified; Done. These checks do not establish native emulator success.

### 2026-12-06 — additional runtime-report callers

The resolution-fixture caller sweep found remaining shared-runner assertions on
the253-system/477-mapping totals and removed `report["coverage"]` counters in
four local tests. This is the catalog/runtime-report cutover, not the separate
numerical pytest-coverage policy in01. Reopen only that direct-caller cleanup;
retain the prior source/catalog verification and meaningful runtime/ownership
assertions. The actual resolution fixture and its required evidence remain
unchanged.

### 2026-12-07 00:06 UTC

CatalogCallerCleanup removed the four stale ordinary-run catalog-report assertions in `tests/integration/local/test_native_integration.py`, including fixed253-system/477-mapping totals and removed qualified-definition counters. Renamed the first test to describe its retained explicit-selector and unknown-RPCS3 refusal contract after an LSP references lookup found only its declaration. Selector inputs, allocation/removal expectations, current-proof checks, failed-row status, cleanup barriers and qualification-file absence assertions are unchanged. Both full catalogs, production report code and the resolution fixture remain untouched.

The following configured static checks passed:

```sh
.venv/bin/ruff check tests/integration/local/test_native_integration.py
.venv/bin/ruff format --check tests/integration/local/test_native_integration.py
.venv/bin/mypy --strict tests/integration/local/test_native_integration.py tests/integration/local/resolution_fixtures.py tests/integration/local/audio_fixtures.py tests/integration/local/test_native_transfer.py src/batocera_gow/host/integration_report.py
```

Ruff reported all checks passed and one file already formatted; strict mypy reported no issues in five source files. No behavioral rerun was performed for this deletion-only assertion cleanup. Prior catalog and consumer proof above is preserved. Ticket02 remains In progress and criterion25 remains unchecked pending Main's independent review and whole-repository all-files gate. The owned test file is frozen for that review; no runtime, image, media, service or Git effects were performed.

### 2026-12-09 08:16 UTC

Reconciled the reopened report callers with the final files. The
obsolete inventory reconciler and fixed report counters are absent
from maintained application code and the affected caller tests. Both
full catalog inputs and the focused selected-release, exact replay
and rejection checks remain. The independent review and all nine
configured `pre-commit run --all-files` hooks passed, including Detect
Secrets. The earlier behavioral evidence remains applicable.
