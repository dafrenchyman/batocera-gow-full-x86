# 12: Maintain timing policy and actual resolution checks

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Register `system/timing/{ownership,precedence,refusals}` and attach maintained actual resolution-contract observations to the existing frontend/MrBoom mode recipes. Reuse `timing_default.py`, `session_timing.py`, `resolution_adapter.py`, stock configure-only generation and real launcher preparation.

Required inputs are ticket09's system adapter/state setup and the shared runner it consumes. Policy checks use both selected stock interpreters/APIs; runtime mode proof needs the configured authorized display/input target, not operator ROMs for shipped MrBoom. Keep system policy controls separate from actual producer/game evidence and do not repeat the full ownership matrix in every game.

Preserve fixed default720p60 and accepted1080p60/720p120 applicability,44-only Wayland, early startup synchronization, raw0/nominal translation, AUTO masking, no-mutation refusal and1920x1080 pixel-area cap. Assert actually reached no-op/set/restore branches. See [runtime proof contracts](../research/runtime-proof-contracts.md) and [system mapping](../research/system-check-contracts.md).

Tickets 09 and 20 supplied the installed system adapter and authenticated
legacy collector. The exact packaged cases passed saved admission, the
focused local checks passed, and the final all-files gate passed after
the sibling fixture correction. No runtime work remains in this ticket.

The policy body keeps nominal fixtures separate from display observations. It supplies only absent or unchanged owned global timing, preserves equal-valued user settings, relinquishes edited/deleted keys and retains CRLF, bytes, ownership, modes and supported xattrs. Configure-only controls use the selected unchanged stock generator with shipped MrBoom. They distinguish global, system, immediate-folder and game policy, explicit-main bypass, first-entry priority and ordered system/game append files. Scoped reuse requires the actual full matching stock copy and current explicit policy.

Resolution evidence belongs to the existing frontend and positive MrBoom recipes. Default720p60 remains the ordinary leaf;1080p60 and720p120 remain the existing variants, with Wayland44-only. Native44 records raw and nominal queries, actual current/AUTO requests, no-mutation refusals, an honest unfittable cap, and yielded/final stock preparation state. Default and exact-current no-ops are not forced to set; reached setters and restores need verified operation receipts. Legacy43 uses authenticated X11 geometry and original stock query output. Effective generated MrBoom timing is still inspected through its pinned actor's argv/cwd. None of this measures cadence, FPS, gameplay speed or client delivery.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contracts: the system timing rows, fixed mode recipes and resolution branches under the [shared case inventory](../spec.md#shared-case-inventory-and-command-interface). The [final timing evidence below](#2026-12-13-2101-utc) covers the exact packaged originals and distinguishes the stock branches that actually ran.

- [x] `system/timing/ownership`, `system/timing/precedence` and `system/timing/refusals` are selectable individually and via `system`, `timing` and `all` on each release.
- [x] Ownership installs absent global timing, preserves same-rate state, updates only unchanged owned assignments after a nominal-rate change, and leaves initially equal user values user-owned.
- [x] User edit/deletion relinquishes owned state without overwrite or resurrection; unrelated bytes/metadata and CRLF semantics are preserved.
- [x] Actual stock configure-only generation on each release proves global/system/folder/game, explicit-config and ordered-append precedence plus scoped generated-output reuse without overriding user policy.
- [x] Pending/invalid journals, duplicate/unsafe paths, unmanaged/tampered generated outputs and removed explicit policy refuse before writes.
- [x] Unreadable/include/ambiguous/invalid-number/route-mismatch reader inputs refuse. An invalid producer never becomes a 60 Hz fallback.
- [x] In addition to default 720p60 leaves, both releases exercise `frontend/full@1080p60`, `frontend/full@720p120`, `mrboom/x11@1080p60` and `mrboom/x11@720p120`; v44 adds `mrboom/wayland@1080p60` and `mrboom/wayland@720p120`.
- [x] Every live mode proves producer/output geometry agreement. The 43.1 path authenticates X11, retains the active fixed modeline and original stock query output, and does not require `wlr-randr`.
- [x] For 43.1, the producer matches the requested dimensions and nominal rate exactly. A fixed Xwayland mode near 60 Hz may coexist with a separately verified 120 Hz producer.
- [x] The independently computed 43.1 fixed-mode rate accepts 59.86 Hz and the inclusive 59.75/60.25 Hz bounds. Rates outside the bound fail even when stock agrees with the modeline.
- [x] The 43.1 stock mode, geometry and refresh queries agree with the authenticated modeline at stock's two-decimal precision. Malformed or multiple stock tokens, wrong geometry and stock/modeline disagreement fail even when both reported rates are in the allowed band.
- [x] Applicable MrBoom runs prove pinned actor argv/cwd and effective generated RetroArch timing from the Wolf producer, not the fixed Xwayland rate. No case claims FPS or client delivery.
- [x] v44 synchronizes before timing/stock launch. Query does not mutate; raw refresh 0 stays distinct from nominal 60/120, and current/AUTO resolve to the existing inner mode with independent readback.
- [x] Wrong dimension/rate and absent-output AUTO controls prove intended refusal with no mutation. AUTO exit 0 alone cannot mask failure.
- [x] Unchanged stock preparation exercises the 1920×1080 pixel-area cap and actual reached no-op/set/yield/readback/restore branches. Suppressed restore errors cannot pass; an unfittable cap refuses without inventing a mode.
- [x] Transfer and saved admission retain required resolution receipts. Focused real timing/adapter checks and exact both-release installed policy and mode evidence support the contract within existing clocks, with documented proof limits.

## Blocked by

- [09: Expose system startup, userdata and configuration checks](09-system-startup-state.md)
- [20: Verify the 43.1 fixed Xwayland modeline](20-legacy-xwayland-modeline.md)

## Progress

### 2026-12-06 11:03 UTC

Implemented the installed timing policy body, selected-stock configure-only adapters and resolution evidence collector, with both frontend startup hooks. The policy validator checks original bytes, journals, metadata and named refusal causes rather than disposition strings alone. Native resolution checks retain actual command output, independent adapter receipts, raw readback and the yielded/final stock preparation boundary. Legacy collection uses authenticated X11 and original stock queries. Acquisition failures retain their original cause before any display operation; cleanup or publication errors do not replace it.

Final focused verification passed after the last source edit:

- `.venv/bin/python -m pytest -q --basetemp /tmp/g12-focused.djPtSd/policy-pytest -o cache_dir=/tmp/g12-focused.djPtSd/policy-cache tests/integration/local/test_system_timing.py tests/integration/local/test_resolution_contract.py tests/unit/runtime/test_timing_default.py tests/unit/runtime/test_session_timing.py tests/unit/runtime/test_resolution_adapter.py`:165 passed in5.52 seconds.
- `.venv/bin/python -m pytest -q --basetemp /tmp/g12-focused.djPtSd/caller-pytest -o cache_dir=/tmp/g12-focused.djPtSd/caller-cache tests/unit/runtime/test_native_frontend.py::test_integration_frontend_refuses_lost_producer_before_mode_operations 'tests/unit/runtime/test_native_frontend.py::test_observer_returns_to_original_candidate_only_after_both_menu_groups_close[none-None-4-2]' tests/integration/local/test_transport_diagnostic_contracts.py::test_frontend_failure_report_is_private_sanitized_and_closes_display`:7 passed in1.37 seconds. The new frontend control reaches genuine fixture readiness, then refuses a lost original producer file without issuing mode commands.
- `.venv/bin/ruff check --output-format concise` passed for `system_timing.py`, `resolution_contract.py`, `native_frontend.py`, `native_diagnostics.py` and the four changed test files.
- `.venv/bin/mypy --follow-imports=silent` passed for the two new runtime modules and their two new local test modules. This is a narrow source check, not whole-project typing.

Original stdout/stderr and command outcomes are retained under `/tmp/g12-focused.djPtSd/`. Earlier wider attempts are not passing evidence: `/tmp/g12-final.nuXYGk/` exposed a test that edited a copied JSON object and also hit unrelated shared pytest temporary-directory cleanup; the test now replaces the retained object correctly. `/tmp/g12-freeze.EWNYyJ/` reached the broader caller checks but exceeded its40-second command ceiling. The final focused command used separate owned pytest/cache roots and did not repeat that slow batch.

Guest source was frozen and released to tickets08,09,06 and13 after these checks. Ticket09 retains shared registration/setup ownership; ticket13 retains MrBoom/lifecycle integration; ticket16 retains strict saved-result admission. No Docker, SSH, compiler, stock generation, native display, cap/set/restore or installed-release acceptance ran in this worker. Both releases' actual installed timing leaves and authorized real frontend/MrBoom mode proofs remain unchecked. Next, obtain the coherent ordinary images and actual setup/resource handoff, run those installed cases through the maintained runner, and retain the real operation receipts before changing any acceptance box or marking Done.

### 2026-12-06 11:11 UTC

Ticket09 reports the three timing bodies registered in the shared dispatcher/inventory and required `resolution-contract.json` evidence declared on both releases' frontend and positive MrBoom recipes, including their existing mode variants. Frontend/MrBoom contract version2 carries the new requirement. Its final shared-source check passed69 tests in1.95 seconds, Ruff and seven-file mypy; these are ticket09's reported source results, not this worker's installed proof. Ticket13 also froze the MrBoom/lifecycle hooks, and ticket16 owns the strict retained validator call.

Registration handoff is complete; current owner must first resolve the four review defects before a new guest freeze or runtime proof. No acceptance box changes.

### 2026-12-06 11:26 UTC

Corrected all four reviewed evidence defects. Native query admission now derives answers from the retained fixed command argv and complete original stdout/status/EOF for all five queries. Good copied answers cannot conceal `unknown.0`, an incorrect resolution/rate, changed list/JSON output or a different command. The unfittable cap now requires independently successful current/list queries, the sole complete advertised mode, successful actual adapter/backend query receipts, unchanged output and no mutation. It also retains the bounded appended stock log bytes establishing the intended1x1 no-fit refusal. Backend failure, arbitrary nonzero, incomplete/clipped evidence and log I/O error do not satisfy that control.

Resolution command failure now settles its owned child before receipt admission and preserves its original exception and available binary stdout/stderr. Settlement borrows the original remaining stage deadline; it does not restart the stage or add grace. A partial receipt produces a separate retained parse failure rather than replacing the timeout. The real child regression retained its original binary output, primary timeout and secondary `JSONDecodeError`, and independently observed the child gone.

Timing refusal controls construct their original expected refusal and before/after operands before raising or deleting their disposable fixture. The child publishes a failed observation before temporary-directory cleanup. The parent acquires and privately retains that observation even when the child exits nonzero, and carries bounded changed operands plus the expected refusal through the existing shared failure serializer. Real child controls proved both an unexpected protected-file append and a file exceeding the comparison bound remain failed, with original before bytes and after bytes or explicit acquisition failure retained after the fixture is gone.

Final checks after the last source edit passed:

- `.venv/bin/python -m pytest -q --basetemp "$root/pytest" -o cache_dir="$root/cache" tests/integration/local/test_resolution_contract.py tests/integration/local/test_system_timing.py tests/unit/runtime/test_resolution_adapter.py tests/unit/runtime/test_timing_default.py tests/unit/runtime/test_session_timing.py`:183 passed in6.14 seconds.
- The narrow caller command retained in `$root/commands` exercised the existing shared original-exception, owned-timeout, large-preservation-operand and frontend integration/failure seams:10 passed in1.49 seconds.
- Ruff check and check-only formatting passed all six changed Python files. Narrow mypy passed the two runtime modules, their two focused test modules and the maintained child fixture.

For those commands, `root=/tmp/g12-proof.FTExUu`; exact commands and original stdout/stderr are retained there. The earlier `/tmp/g12-evidence.dxyjA4` attempt had181 passes and one test assertion selecting the nested prerequisite operation rather than its failed parent; that assertion was corrected. `/tmp/g12-final.Dy2XPE` passed182 tests and mypy but still had six lint findings. Neither earlier attempt is the final source gate.

Bounds remain explicit: original stream samples and the cap log delta retain at most64KiB; clipped original command operands or cap evidence cannot pass. Adapter receipt admission retains the existing64-file/1MiB-per-file bounds. Timing selected-file comparison is bounded at1MiB, child responses at16MiB, and the existing shared failure serializer bounds changed-path and head/tail byte operands with explicit clipping indicators. Overflow remains diagnostic failure, not a complete observation.

No actual selected-stock generation, authenticated display, native cap/set/restore, installed43/44 timing case, Docker/SSH/build/media/registry action or whole-project gate ran in this tranche. The43 authenticated-X11 contract,44 raw0/nominal distinction, fixed mode recipes,1920x1080 cap and no-FPS boundary remain unchanged.06 and08 may now capture corrected coherent guest source;13 requires no API migration, and16 was given the unchanged read-only validator contract. Main still owes the actual both-release release proofs and final parent gate before any acceptance box or Done status changes.

### 2026-12-06 23:49 UTC

The first affected transfer caller still failed after the shared frontend fixture produced resolution evidence through the maintained collector. This exposed a collection migration defect: the case manifest requires `resolution-contract.json`, but the remote selected-file allowlist and coordinator request did not include it. The coordinator rejected the newly produced file as unrequested. This failed caller is not passing delivery or native evidence.

The controlled fixture now uses the actual resolution collector, command ownership, bounded streams, adapter and existing file-backed backend executable. Its display, stock-command parsing and preparation boundaries are explicitly test-only models. Native collection still executes all twelve collector operations and validates their structured output. Legacy uses its separate modeled X11 boundary. Each allocated frontend owner retains one original report and file, rather than regenerating process identities and clocks during later collection. Unleased and withheld reports publish no resolution proof; receiver owners do not acquire frontend proof.

The remote allowlist now admits the already-required filename. The coordinator request-list migration is assigned to its current whole-file writer. Saved review, capture-loss, expiry and retention controls now deliberately omit the transferred resolution file through `produced(..., missing_resolution=True)`, instead of relying on a broken shared success fixture. Their refusal expectations remain unchanged.

Full Ruff ALL and check-only formatting passed the six owned Python files, including the shared large fixture without restyling it. Strict mypy with `MYPYPATH=src` passed those files and the two direct transfer/delivery test consumers. The first mypy invocation lacked that source discovery and reported untyped installed imports; the source-aware invocation passed without suppressions.

Next, wait for the coordinator collection migration to freeze, then run the three affected frontend caller cases and the focused missing-proof, expiry, capture and retention controls once. No selected-stock launcher, authenticated display, installed timing leaf, real native acceptance, Docker, SSH, image, media or registry action ran. Actual both-release timing and mode acceptance remains unmet; Status stays In progress.

### 2026-12-07 00:01 UTC

The three affected transfer callers now complete their corrected frontend flow. Their retained frontend rows have passed behavior and diagnostics, required resolution evidence and pending visual review. The combined transport case retains its independent eight-phase proof and full frontend/receiver gate; the single and five-independent receiver selections correctly leave that full gate false. All three retain complete evidence and owned cleanup, without claiming full regression acceptance.

The host coordinator writer migrated the existing required filename into its selected collection request, complementing this worker's remote allowlist addition. A subsequent caller reached all intended behavior but failed on an obsolete `coverage.selected_definition_count == 0` assertion. With Main's file handoff, that removed mandatory-coverage counter assertion was deleted; all eight-phase, capture, gate, allocation and owned-state assertions remain.

Final source checks passed after the last Python edit:

- `.venv/bin/ruff check --output-format concise` and `.venv/bin/ruff format --check` covered `native_remote.py`, `resolution_fixtures.py`, `test_native_integration.py`, `test_native_transfer.py`, `test_saved_integration_results.py`, `test_saved_proof_integrity.py` and `test_integration_retention.py`. All seven files passed without formatter changes.
- `MYPYPATH=src .venv/bin/mypy --strict --follow-imports=silent` covered those seven files plus the direct `test_native_delivery.py` consumer. All eight passed.

Behavioral verification deliberately did not rerun completed items. This ordered command completed its first nine items successfully, then reached its 180-second outer command limit during the next capture-comparison item. Its nine success markers cover the three priority callers, legacy frontend, early withheld-report guard, missing-resolution review refusal, both capture-loss variants and failed-original expiry. The timeout is not a passing whole-batch result.

```sh
.venv/bin/python -m pytest -x -q --basetemp "$root/pytest-final" -o cache_dir="$root/cache-final" \
  tests/integration/local/test_native_transfer.py::test_native_session_combined_receivers_retains_independent_eight_phase_proof \
  'tests/integration/local/test_native_transfer.py::test_native_selected_receivers_do_not_supply_same_context_eight_proof[single]' \
  'tests/integration/local/test_native_transfer.py::test_native_selected_receivers_do_not_supply_same_context_eight_proof[five-independent]' \
  tests/integration/local/test_native_integration.py::test_normal_frontend_then_five_receiver_checks_wait_for_cleanup \
  tests/integration/local/test_native_integration.py::test_expired_scenario_has_fresh_finite_cleanup_budgets \
  tests/integration/local/test_saved_integration_results.py::test_missing_current_resolution_proof_cannot_be_approved_as_visual_review \
  tests/integration/local/test_saved_integration_results.py::test_reducer_reports_each_required_capture_loss_without_erasing_behavior \
  tests/integration/local/test_saved_integration_results.py::test_expired_failed_original_cannot_be_promoted_by_qualification \
  tests/integration/local/test_saved_proof_integrity.py::test_full_capture_comparison_refuses_same_geometry_same_size_replacement \
  tests/integration/local/test_saved_proof_integrity.py::test_real_frontend_reducer_rejects_nonattested_review_without_repairing_failure \
  tests/integration/local/test_integration_retention.py::test_preview_admits_only_complete_original_selection_without_effects \
  tests/integration/local/test_resolution_contract.py::test_missing_immutable_producer_publishes_original_acquisition_failure \
  tests/integration/local/test_resolution_contract.py::test_expired_original_deadline_still_publishes_its_unreached_boundary
```

Only the six remaining items were then executed, passing in 42.11 seconds:

```sh
.venv/bin/python -m pytest -x -vv --basetemp "$root/pytest-remainder" -o cache_dir="$root/cache-remainder" \
  tests/integration/local/test_saved_proof_integrity.py::test_full_capture_comparison_refuses_same_geometry_same_size_replacement \
  tests/integration/local/test_saved_proof_integrity.py::test_real_frontend_reducer_rejects_nonattested_review_without_repairing_failure \
  tests/integration/local/test_integration_retention.py::test_preview_admits_only_complete_original_selection_without_effects \
  tests/integration/local/test_resolution_contract.py::test_missing_immutable_producer_publishes_original_acquisition_failure \
  tests/integration/local/test_resolution_contract.py::test_expired_original_deadline_still_publishes_its_unreached_boundary
```

These controls still reject missing resolution transfer, lost captures, nonattested review, expired failed originals, missing producer input and an expired original collector deadline. The early withheld-report control also observes that no resolution artifact was generated. The retained native fixture report contains all twelve actual collector operation results, real bounded child output and adapter receipts, with explicit `test_only_preparation` and `native_acceptance: false` model labels. This is controlled host protocol proof, not stock launcher or authenticated native display proof.

No whole-suite, whole-project hook, installed policy/mode acceptance or actual native effect ran. The unrelated old catalog/coverage-count callers identified by Main remain Main's separate cutover sweep after this file handoff. Main can now take the shared fixture and transfer test writer windows, run integrated gates, and obtain actual both-release policy and display observations. All original acceptance boxes remain unchecked and Status remains In progress.

### 2026-12-07 00:23 UTC

Closed the integrated guest typing findings without changing parser defaults,
collector operations, command models, stage bounds or observation contracts.
The three CLI namespaces retain their concrete runtime classes. Private
protocols describe parser-populated fields, with the approved object-to-protocol
cast only after parsing. Timing metadata now passes an explicit fixed two-item
nanosecond tuple. Direct fixtures explicitly narrow the initialized home and
declare their heterogeneous SDL record list.

The resolution fixture imports pytest and the collector only inside its
host-side collection function. Its standalone command-model children still
avoid those heavyweight imports. The annotation-only shortcut-service import
uses `TYPE_CHECKING`. Existing invocation-only imports remain deferred rather
than moving stock/session initialization or introducing another framework.
Main approved module-local `reportImportCycles` exceptions in the four modules
actually reported by the integrated gate: `parent_input_stock.py`,
`integration_parent.py`, `labwc_session.py` and `native_diagnostics.py`. Their
comments identify the deferred initialization edges. The global cycle rule and
all other diagnostics remain enabled. The host lifecycle worker reported that
its bounded checker fixture rejected per-import and first-line ignores, while
the module-local rule preserved an independent return-type error.

Final owned static checks passed after the last Python edit. Ruff ALL and
check-only formatting passed all eleven changed Python files. Source-aware
strict mypy with `--follow-imports=silent` passed the same eleven files.
Scoped Basedpyright `--level error` passed the entire runtime package, the
three assigned direct fixtures and the resolution/timing contract test context
with zero errors. This is source typing evidence, not behavioral, whole-project
or installed-image acceptance.

Guest source bytes changed in eight runtime modules. The previously captured
ordinary images were not rebuilt or requalified. No behavioral tests, actual
stock generation, display/input effect, Docker, SSH, build, compiler, registry,
media or user-output cleanup ran. Main must integrate the final whole-project
gate and decide final packaging before the still-unobserved both-release policy
and mode acceptance. All acceptance boxes remain unchecked and Status remains
In progress.

### 2026-12-07 00:45 UTC

Main captured the final typed guest bytes in both ordinary images; the
88-Python/11-support installed comparisons passed as recorded in
`/tmp/g08-typed-ordinary.a1pw4n8u/handoff.json`. The first five layers remained
unchanged; neither stock nor compiled support was rebuilt.

The maintained43.1 packaged `system` group then passed all13 leaves, including
`system/timing/ownership`, `system/timing/precedence` and
`system/timing/refusals`. Exact image:
`sha256:6793599561ede1503ffb2056a06534d941dfedc7de9e990a6c5ef2d2ebaf1c7d`.
Original aggregate and child reports:
`/tmp/gow-system43-packaged.iFXhxJgp/evidence/58952dccca8346eb849f44789cf73ee0/`.
Exit0; packaged acceptance and evidence/cleanup completeness are true.
44's separate group is running. Actual native frontend/MrBoom output modes,
both-release policy acceptance and shared final gates remain open.

### 2026-12-13 21:01 UTC

All six installed policy cases and 16 live display cases passed read-only
saved admission with original evidence and settled cleanup. Resolved the
private `report_evidence` bindings and their canonical reviews, then matched
the timing subset against [ticket 05's admitted compositions](05-shared-integration-runner.md#progress):

- 43.1 build `9332e146a3924a5196e7f4cd8e96c2d3` took all nine cases
  from `006e4957a280477eb9056cc24483ef83`.
- v44 build `3da4cec65ab9415db521bf50a77561f5` took the system timing,
  display-only frontend and MrBoom cases from
  `972f5aa9b1da4969b10a66b5d9b237ce` and all three full-frontend cases
  from `251729f48bef45ebb12a8f0aefed162c`.

Both releases used installed code without development mounts. The two failed v44
explicit frontend cases remain failed; neither contributed to timing
acceptance. The three system timing leaves resolve individually and through
`system`, `timing` and `all` on both releases. Each installed release reached
all five ownership, nine precedence and 19 refusal substeps under its own
stock Python, 3.12.8 or 3.14.5. The ownership probes preserved protected
bytes, metadata and supported xattrs, including the CRLF control. Both actual
stock configure-only generators distinguished global, system, folder and game
policy, explicit-main and ordered append precedence, and full-copy scoped
reuse. They launched no game. Refusals kept the protected inputs unchanged
and did not turn invalid producer metadata into a 60 Hz default.

On 43.1, all six frontend/MrBoom mode receipts retained authenticated X11
geometry and the original RandR and stock queries. The active modelines
compute to about 59.855 Hz at 720p and 59.963 Hz at 1080p. Stock reported
59.86 and 59.96 respectively. The 720p120 cases separately proved a nominal
120 Hz producer at that same resolution. Across both releases, the nine
MrBoom runs joined the before-chord pin to the same live actor used for the
timing inspection. The inspector reads that actor's argv and cwd and retains
the selected config stack and effective generated rate, not a separate raw
argv/cwd snapshot. Generated timing agreed with the producer at 60 or
120 Hz, independently of the legacy modeline rate.

The v44 startup caller check proves synchronization precedes the timing
supplier and stock exec. All ten installed v44 display receipts show raw
refresh 0 with nominal 60/120 answers. Current and AUTO sent the existing
size-only mode and independently read it back. Wrong dimensions and rate
refused before mutation. Absent-output AUTO returned stock zero, but the
adapter refused and the output stayed unchanged. Within the 1920×1080
pixel-area cap, stock default and exact-current preparation yielded without a
setter or restore. `prepare-maximum` reached only the verified restore after
yield. The explicit-size control reached a verified setter before yield and
a verified restore afterward. Neither changed geometry. The 1×1 cap refused
with its stock no-fit trace and no mutation or substitute mode. Rechecking
copies of the live receipts in memory refused all 20 injected post-yield
restore failures despite unchanged stock success. No live restore failure
or startup resize is claimed by those receipts.

Focused pytest passed 228 tests covering the timing policy and reader,
resolution collector and adapter, startup order, pinned MrBoom proof and
required transfer/saved-admission boundaries. The legacy fixture exercised
inclusive 59.75/60.25 Hz endpoints, out-of-band refusal, malformed or multiple
tokens, wrong geometry and in-band stock/modeline disagreement. The
maintained reader independently admitted nine v43.1 and 13 v44 timing cases
from the exact inputs above, and all 16 original resolution files passed the
reducer at their requested modes and existing deadlines.

This is timing evidence for those exact historical images. The later
[DuckStation and replay changes](14-causal-replay.md#2026-12-13-2052-utc) do not
invalidate it or make either image the final whole-spec candidate. The cases
do not measure cadence, FPS, gameplay speed or client delivery. No build,
target operation or runtime code change ran in this tranche.

### 2026-12-13 21:04 UTC

Seven additional checks changed the in-memory copies of original legacy
stock queries without changing the authenticated modeline. Malformed and
repeated tokens, wrong geometry and in-band disagreement all refused.

The mandatory all-files gate did not pass. Basedpyright found that
`test_runtime_evidence_recovery.py:1563` passes an inferred
`dict[str, int | str]` to `publish_json`, which requires `dict[str, object]`.
That fixture is outside timing ownership. Ruff lint/format, mypy, Prettier,
Alejandra, Statix and deadnix passed. The 120-second command envelope
elapsed during detect-secrets; its outcome remains unverified. Resolve
the sibling type error, then rerun the gate. The timing acceptance
evidence itself is complete.

### 2026-12-13 21:07 UTC

The coordinator corrected the sibling fixture's mapping annotation without
changing runtime code. A fresh `uv run --frozen --no-sync pre-commit run --all-files`
passed all nine hooks, including Basedpyright and detect-secrets, with no
hook rewrites. The correction does not change the packaged timing evidence
or the focused test results above.
