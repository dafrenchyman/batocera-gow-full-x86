# Python source and test structure

Status: Completed  
Parent epic: None  
Decision record: [explore.md](explore.md)

[Completion and verification](completion.md)

## Problem Statement

Maintainers cannot find related behavior without searching crowded directories and reading modules that mix unrelated jobs. The exploration counted 62 direct Python files in `host/`, 60 in `runtime/` and 129 in `tests/integration/local/`. At that snapshot, 33 source files and 38 test files exceeded 1,000 physical lines. Those counts include documentation and blank lines; they describe the problem, not compliance with the new code-line limit.

The largest native coordinator, target helper, emulator probe and integration test each cover several different contracts. A directory rename alone would leave those contracts hard to follow. Source-only cleanup would leave the same problem in tests and fixtures.

## Solution

Reorganize maintained `src/` and the full `tests/` tree by responsibility while preserving application behavior. Keep host, builder and runtime as separate execution boundaries. Within each test tier, group cases and fixtures by the process they exercise, including areas where no source file moves. Split oversized files into cohesive owners, migrate consumers to those owners, and keep a single owner for each stateful lifecycle.

Finish with no maintained Python file in either tree over 500 code lines. Use `scripts/check_python_code_lines.py` to inventory the work, then enable the same checker as a blocking local pre-commit hook once both trees pass. A maintainer can run the checker directly during the refactor and gets the path and count when a staged file exceeds the limit afterward.

Existing CLI commands and options, stable launcher paths, report and protocol formats, applicable case selection, authorization, errors, deadlines, ownership and cleanup semantics stay the same. Internal module paths and test node paths may change. Move their imports, resource readers, launcher targets, fixtures and documented selectors with the owner, without compatibility re-exports.

## User Stories

1. As a maintainer, I can find the implementation, tests and fixtures for a process in predictable feature folders without reading an unrelated coordinator or a catch-all test file.
2. As an operator, I can use the same commands, settings, installed launchers and saved evidence after the move, with the same refusal, failure and cleanup behavior.
3. As a contributor, I get an actionable failure when a change pushes a maintained Python file past 500 code lines. Adding useful comments or docstrings does not use up that limit.

## Implementation Decisions

### Package and test ownership

Keep the existing installed `batocera_gow` package. These destinations carry the ownership from the [accepted tree](explore.md#accepted-tree-preview); exact private module placement can follow the actual dependency graph.

| Area                 | Destination and ownership                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Host native          | `host/native/` owns case configuration, serial coordination and session preparation, transport, observations, shared validation, reports, review, recovery and retention. Give transport and saved-report validation owners independent of the coordinator.                                                                                                                                                                                                                  |
| Checked target code  | `host/remote_payload/native/` owns checked native target dispatch, owned state, collection and delivery reception. Keep ordinary deployment and activation operations separate under `host/remote_payload/deployment/`. Host and builder consumers of stdlib storage or record operations use focused common owners rather than importing a dispatcher.                                                                                                                      |
| Other host workflows | `host/build/` owns stock and derived builds and the single runtime-input manifest; `host/publication/` owns publish policy and GHCR operations; `host/deployment/` owns ordinary host-side remote commands and registration. Group output, development snapshots and qualification under `host/output/`, `host/development/` and `host/qualification/`. Preserve the documented `batocera_gow.host.cleanup` module command.                                                  |
| Builder              | `builder/stock/` owns geometry, extraction and stock layers; `builder/additions/` owns project packaging and compiled support; `builder/inventory/` owns snapshot, archive admission and saved-image verification. Preserve stock and SHARE bytes and metadata, layer order and the independent builder interpreter.                                                                                                                                                         |
| Production runtime   | `runtime/session/` owns startup, state and session supervision; `runtime/input/` owns legacy input and production stock shortcuts; `runtime/display/` owns resolution and timing; `runtime/emulators/` owns production adapters and media handling. Keep shared stock contracts and image selection independently importable.                                                                                                                                                |
| Runtime diagnostics  | `runtime/diagnostics/{frontend,input,emulators,parent_input,system}/` groups probes by observed behavior. Production-used operations live outside probe implementations. Diagnostic assembly may select the existing observers and controls without changing normal startup.                                                                                                                                                                                                 |
| Tests                | Keep `tests/unit/{host,builder,runtime}/` and all existing integration tiers. Under `tests/integration/local/`, organize native coordination, runtime, build, builder, publication, deployment, output, cleanup and qualification by contract. Review the builder, packaged-runtime and Wolf test tiers too. Put feature-specific helpers, test executables and fixtures with their consumers. Keep genuinely shared or packaging-bound assets with their appropriate owner. |

### Extraction and cutover boundaries

- Start with native transport and checked loaders. Extract the shared `DeliveredTransport` contract from `native_integration.py`, where `LocalTransport` currently inherits from the module that lazily imports it. Move resource lookup, bundle assembly, both native loader paths, ordinary deployment archive consumers and matching tests together. Preserve the bounded `GOWSRC1` source frame, isolated stdlib execution, no buffered read-ahead into control or image bytes, and fixed local sudo invocation. Keep the remote helper ephemeral. Do not merge distinct delivery paths merely because both execute checked Python.
- Split `native_integration.py`, `native_remote.py` and `native_preparation.py` by ownership. Separate CLI and configuration, input and container validation, target operations, evidence collection, image delivery and saved report/review. Reuse effect-free validation for live and retained results. Keep ownership adoption before evidence writes, original deadline and lease handling, process and pipe settlement, failure precedence, single finalization and independent absence proof. Keep the image receiver's stream and child lifetime intact; split at smaller responsibilities rather than dividing an operation into partial cleanup owners.
- Move production-used admission, input lease, lock, process and device operations out of `native_diagnostics.py` and keyboard diagnostics before splitting probes. Separate startup/state, session environment and supervision from CLI assembly. For `emulator_probe.py`, keep orchestration and result publication explicit; separate backend checks, display and capture, gamepad and chord operations, and source-log settlement. Reuse existing lifecycle code. Preserve stock-origin and media admission order, MrBoom's resolution-before-launch ordering and the distinction between observed exit and forced teardown.
- Refactor builder/build, publication/deployment, output/cleanup and remaining feature groups under the same rules. Preserve the recursive shared staging manifest, installed command names and the fixed paths under `/opt/gow-full-x86`. Update string-based `runpy`, `-m` and child invocations, package resources, producer/validator argv pairs and wheel entry-point targets with moves. Do not expand staged roots or introduce host dependencies to stock runtime or checked remote execution.
- Split `test_native_integration.py` by what it proves: coordination and cleanup, delivery, input and frontend admission, Pulse, emulator evidence, qualification and replay, and transport results. Direct probe/inspection cases belong with runtime diagnostics tests. Move shared modeled worlds and executable fixtures into focused feature owners instead of importing sibling test modules or growing a catch-all `conftest.py`. Apply the same review to the rest of `tests/`, independently of source moves.

Keep each cutover reviewable and usable without old-path shims. Do not compress formatting, delete useful documentation, create numbered chunks or add mixins to reach a size target. Update maintained layout, standards and usage documentation with the affected paths when delivered; do not rewrite historical evidence.

### Code-line checker

Use physical lines, counted once per line of code. Exclude blank lines, comment-only lines and actual module, class, function and async-function docstrings. A line with code and a trailing comment counts. If a line contains both a docstring and other syntax, the line counts for that syntax. Nonblank lines of ordinary multiline literals count even when their contents look like comments or prose. Use `tokenize` and `ast`, not regex-based comment or string stripping.

Place the stdlib-only checker at `scripts/check_python_code_lines.py`, outside the installed package. During the cleanup, use the direct checker against the maintained Python file inventory. After that inventory passes, register it under `repo: local` in `.pre-commit-config.yaml` after Ruff formatting, receiving selected Python filenames in `src/` and `tests/`. Ordinary commits do not rescan unrelated files. A count above 500 or an unreadable or unparsable input fails the check. Over-limit output names the path and count. Do not introduce baselines or grandfathered files. Retain the Python standard's responsibility review and document the distinct enforced code-line cap and invocation.

### Diagnostic-only investigation exception

Permit bounded ordinary local design/preparation of a temporary diagnostic-only
source snapshot in an isolated copy, using the existing development workflow.
This is not a maintained application change or a runtime bug fix. Maintained
source/tests, the installed wheel and both normal images remain unchanged.

Existing `host/native/preparation/development.py` admits image compatibility and
stages a coherent explicit source snapshot. There is no existing activation hook
for the missing transport phase-local observations. The retained failure already
establishes that the final SPACE event was absent; the producer/subscription cause
and exact held-state snapshot remain unknown. Design observations that distinguish
those explanations rather than merely recapture the known failed predicate.

Preserve normal assertions, comparisons, deadlines, refusals, ownership and cleanup.
Keep private observations bounded and explicitly diagnostic, including their
timing effects. Do not introduce debugger injection, a replacement supervisor,
fake argv/receipts or implicit source substitution. Review the literal activation,
output, writer settlement and owned removal before a separate exact resource
grant. This exception authorizes no Root/Docker/SSH/device/media effect, live retry,
delivery, runtime fix or completion waiver.

## Testing Decisions

| Outcome                                                      | Acceptance evidence                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| ------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Both trees meet the cap                                      | Run the checker across the complete maintained Python inventory, including newly added files not covered by tracked-only `pre-commit --all-files`. No file exceeds 500. Unit-test counting at 500 and 501 and cover actual docstrings, comment-looking string data, inline comments, ordinary multiline literals and code sharing a docstring line. Exercise the configured hook on a passing and failing selection, checking the exit status and offending path/count. |
| Tests remain discoverable and meaningful                     | Account for every test family and helper, including groups that stay in place. Compare affected collection by test and parameter identity, allowing node paths to change but not missing or duplicated cases. Preserve tested guarantees, assertions, markers, authorization and default local-safe collection, subject only to the narrowly approved fixture exceptions below. Exercise subprocess consumers of moved fixtures.                                        |
| Native transport still works across real delivery boundaries | Use focused cases from `test_native_delivery.py` including the large checked-source frame and settled real child, `test_native_deadline.py`, `test_native_local.py`, `test_native_local_storage.py`, `test_integration_system_protocol.py` and `test_remote_payload.py` as applicable. In coordinator slices exercise both live-fixture and saved-reader contracts, including original failure, report composition, recovery and retention refusals.                    |
| Runtime and builder still use the correct code               | Use existing startup/state, stock shortcut, emulator probe/lifecycle and device-free cases where affected. Use cases in `test_build_boundaries.py`, `test_development_snapshot.py` and `test_builder_operation_contracts.py` for staging, snapshot and archive admission. If builder imports or commands change, check installed assembly/inventory with the networkless builder on its own interpreter.                                                                |
| Packaging and externally invoked commands are preserved      | Exercise affected commands from a noneditable wheel outside the checkout, including read-only native selection and the cleanup entry point when affected. Exercise affected launch/import and behavior smoke in normal 43.1 and 44 images on their stock interpreters. An editable wheel, a manifest listing or a mounted source tree does not prove installed runtime behavior.                                                                                        |

The user approved ticket 05's fixture-only exception to unchanged assertions and inputs, recorded in [exploration](explore.md#approved-correction-of-stale-observation-fixtures). Correct only its documented stale boolean-versus-structured-error assertions, exact pending-response keys missing the existing `collection_failures` field, and obsolete legacy success argv. Assert the actual structured operation, exception and errno; retain lifecycle, unsafe-evidence, ownership, pin, descriptor and cleanup checks. Model the current canonical `integration.py run` success command without changing production admission. Preserve every scenario, parameter, substantive guarantee and prerequisite; do not add skips or weaken failures to truthiness. Rerun the same 50 authorized root-fixture parameters and require observed results from the corrected state. No other original test drift or application behavior change is authorized by that exception.

For ticket 13, the user separately approved the [ordinary wire fixture correction](explore.md#approved-ordinary-wire-fixture-correction): bind one ordinary-user `AF_UNIX/SOCK_DGRAM` socket at `tmp_path/completion-events`, retain it through generation cleanup, then close and unlink it in that fixture lifetime. Preserve every current case, parameter, request, expected exception and assertion so the real malformed JSON, oversized-packet and EOF checks execute. No production behavior, root operation, device or external endpoint changes.

The user also approved [retiring only the optional historical completion injection](explore.md#approved-retirement-of-historical-completion-injection): remove `GOW_COMPLETION_BASELINE` and its frozen-specific loader/field/liveness branches while retaining all five current completion cases, parameters, behavioral assertions and cleanup guarantees. Exactly two loader-availability checks retire with that mode. An explicitly supplied retired setting, including an empty value, must fail clearly before fixture allocation, not silently run current code as historical evidence. Preserve original snapshots and RED outcomes; do not reconstruct a producer, add compatibility aliases or claim a new historical replay. These exceptions authorize no other original-test repair or application behavior change.

For the diagnostic-only exception, use new focused ordinary fixtures for any
nontrivial bounded-record/filter logic and review source-snapshot isolation.
Do not repair or replay original tests under that permission. Instrumented or
development-mode evidence is diagnostic only: it cannot satisfy the required
unmodified packaged/runtime acceptance, change failed historical outcomes or
waive missing target and actual in-app proof. Existing prerequisites and separate
resource authorization still apply to any later experiment.

Select the narrow existing checks for each changed owner and its actual consumers. Run the applicable configured static checks and the [existing final hook gate](../../../current/tooling.md#local-hook-setup-and-executable-supply) once the relevant cutover is coherent; include new paths the tracked-only gate cannot discover. Preserve the shape and privacy of typed failure evidence. Genuine source locations can move; do not rewrite old reports or synthesize old line numbers.

Builds, stock-image checks and any affected live-Wolf checks use separately authorized resources and the existing prerequisites. Required artifact proof that cannot run remains missing, not replaced by local fixtures or old image results. Server-side evidence does not establish client video, heard audio or physical input.

## Out of Scope

- New features, unrelated bug fixes, protocol or report changes, changed selectors or defaults, and rewrites of stock Batocera, Wolf, GoW, mappings or configgen.
- Changing public command names, moving persistent userdata, migrating user state, changing dependencies to support a developer hook, or shipping the hook in the application.
- Registry publication, deployment, app registration, service interruption or Git operations. A Ready spec does not authorize those actions or start implementation. Live qualification is neither automatic nor a substitute for local and installed checks.
- The temporary diagnostic-only exception permits private observations in an isolated source copy, not changes to delivered application/test behavior, public protocols or normal acceptance requirements.

## Further Notes

[Execution-boundary research](research/execution-boundaries.md) records the current loaders, resources and test seams. The important path dependencies are the checked local/SSH source loaders, the ordinary deployment archive, source-relative executable fixtures and stock launcher targets. These are not all visible to import-reference searches. Use symbol references and inspect these string/path consumers before each move.

Original drafting note, before authorized ticket execution: no application changes or verification runs had occurred. Exact extraction boundaries inside stateful classes and availability of authorized builder, stock-image and live-target inputs were implementation prerequisites, not permission to waive the cap or claim behavior preservation without evidence. Current execution evidence remains in the tickets.
