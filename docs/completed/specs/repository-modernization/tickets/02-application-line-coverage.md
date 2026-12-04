# 02: Enforce fresh, complete application line coverage

**Status:** Done

## Parent

[Repository modernization](../spec.md)

## What to build

Deliver the independent application line-coverage gate for the installed project from ticket 01. Include every applicable maintained host, builder, runtime, remote and integration-coordinator module, including unexecuted modules. Tests and coverage-tool regressions cannot supply the application's denominator.

Reuse/adapt the selected `scripts/check_python_coverage.py` behavior and meaningful regression tests retained by the [parent specification](../spec.md#standards-tests-and-independent-coverage). Require at least 80% application line coverage independently of branch results. Keep branch reporting enabled and inspect uncovered decisions without imposing a numerical branch floor. Do not inherit a no-source/not-applicable success or use Coverage.py's branch-enabled combined percentage as the line gate.

Consume a fresh report tied to the contributing test run or deliberately combined environment runs. Reject missing, stale, invalid or incomplete measurements, impossible counts and nonfinite thresholds. Preserve distinct failed-floor and invalid-report outcomes. Include unexecuted modules rather than making the denominator depend on imports or selected tests.

Where builder or stock subprocess execution contributes measurement, use the appropriate authorized environment and correct source-path mapping. Record contributing runs and retain the full denominator. Do not change stock Python or stage development tools in the final runtime for coverage. Host-injected logic tests do not establish actual stock-library/native behavior, and reaching the floor does not waive required environment-specific acceptance.

Document actual root commands, using `uv run pytest` followed by `uv run python scripts/check_python_coverage.py`, or the exercised equivalent for an explicitly combined report. Add permanent regressions only for meaningful gate failures or uncertain consumer-visible application behavior; do not pad coverage with forwarding/copy/source-spelling tests. Coordinate shared manifest edits with ticket 03's owner rather than add a false blocker between independent outcomes.

Keep default measurement local-safe under the parent's unit/integration organization. Do not contact Wolf, require remote credentials, upload or build an image to produce the ordinary pytest report. Native measurements contribute only through explicitly authorized opt-in runs with the parent's explicit-build/freshness gate; preserve the complete source denominator whether those runs contribute or not. Document local-safe versus deliberately combined commands without turning the coverage floor into authorization for remote effects.

Coordinator integrated acceptance used maintained `LocalChecks` and the kernel-owned `SystemProcesses` supervisor: 2,067 passed, 57 skipped, 2,124 collected, exit zero in 490.137 seconds. The independent CLI passed in 0.554 seconds at 10,046/12,509 application lines, 80.31017667279559%, all 53 modules and zero exclusions. Branches remained separate at 2,941/3,878, without a floor. Schema2 recorded one real completed combination and all 2,524 fragments audited. No historical/native/stock/builder measurements were merged. Whole-source Ruff/format/strict mypy, all-files hooks and the 239-file supplement passed; the supplement passed unchanged twice. All 43 reviewed secret classifications and 501 historical measurements stayed unchanged. Later final integrated measurements belong to [ticket04](04-whole-outcome-verification.md).

The [coverage adapter](../../../../../conftest.py), [independent checker](../../../../../scripts/check_python_coverage.py) and [consumer regressions](../../../../../tests/integration/local/test_python_coverage.py) include the complete application tree, including unexecuted modules. Tests/tooling do not supply the denominator. The CLI reconciles executable statements with current source and gates covered statements divided by total statements. Missing/stale/empty/malformed/incomplete evidence exits two; valid below-floor evidence exits one. Successful nonempty pytest binds invocation role, collection, audited combination counts, contributing inputs and report/data bytes. Failed, collection-only, append and `--no-cov` runs cannot reuse an earlier receipt.

Historical failed floors were 7,376/11,616 lines, 63.50%, after 1,479 passed/11 skipped, then 9,076/11,616, 78.13%. Substantive tests covered archive/filesystem publication/refusal, remote protocol/cleanup, runtime initialization/resource ownership, input descriptors/ancestry/rollback, display/EGL authentication, emulator metadata/configuration, real PNG content and bounded child teardown. Review of 181 earlier cases and 446 added cases rejected forwarding/copy/source-spelling/mock-echo padding. Synthetic collaborators did not qualify stock, GPU or native behavior. Development-only Pillow 11.0.0 was not staged. Oversized `10**400` counts/thresholds now exit two rather than raising uncaught `OverflowError`. The earlier 78 Ruff findings, nine format failures and 16 mypy failures were corrected without broad suppression.

A historical numerical pass, 9,486/11,705 at 81.04229% after 2,009 passed/11 skipped, was not complete measurement proof. An empty-schema SQLite fragment caused CoverageWarning while pytest and the old gate returned zero. Its 53,248-byte database passed SQLite quick-check but had no schema-version, metadata, files, contexts, lines or arcs. Initialization can create tables before inserting version/metadata, consistent with interruption but not a unique producer. Two bounded startup-family diagnostics passed 2 and 8 tests across 519 executions without reproduction. Fixture timestamps narrowed timing but did not identify the historical PID/test/executable owner. That attribution remains unknown; deletion, warning suppression, source exclusion and receipt resealing were not accepted.

Read-only investigation found 500 healthy diagnostic shards: 337 with arcs and 163 with zero execution/context rows, each with schema7, five metadata rows and the same 48 application files. All joined unique kernel lifecycle records, 430 directly and 70 through ancestry. Zero-execution snapshot tools were valid, not corrupt or grounds to discard others. The protected inventory contained those 500 fragments plus the root JSON report, not 501 fragments or a missing default data file.

The disposable attribution observer initially failed because a test monkeypatched shared `json.dump`; launcher and pytest exited two in 106.03 seconds with no tracer failures or owned tasks remaining. Capturing the original serializer before fixtures repaired that observer only. Both real parametrizations passed; concurrent readers accepted 19,950 complete contexts across 64 generations, replacements changed inode and failed serialization preserved prior bytes. A bounded lifecycle smoke exited zero with all 11 tasks exited; intentional failures left no tasks. Six traced child/grandchild shards appeared despite parent `data_file=None`. They remained separate diagnostic evidence, never acceptance inputs. Dynamic JSON helpers and shared Path operations remained coupled.

Pinned Coverage 7.17.0 and pytest-cov 7.1.0 review exposed an independent completeness defect: Coverage can warn/skip unreadable fragments, deduplicate by filename hash or initialize missing schema. Fresh hashes and a complete denominator did not prove contribution survival. The adapter now audits each candidate through a private immutable read-only SQLite snapshot and observes actual upstream combine. Only explicit audited snapshot filenames reach combine, never original directories or an empty list that falls back to re-enumeration. Validation cannot initialize/discard original bytes. File/line/arc/context survival, positive completed combination counts, freshness and original hash stability are required before removal/publication.

Actual callbacks reproduced late-arrival and changed-original gaps between audit and combine. Old gates incorrectly passed 4/5 lines after zero-byte arrival or mutation; instrumented children could also write shards after receipt publication. The corrected adapter retains snapshots through combine, leaves changed/arriving originals untouched and refuses success. The independent CLI rejects uncombined files beside selected data in default and external-private modes. Final isolated proof passed 63 tests in 17.73 seconds, including four race regressions; invalid late data exited two despite numerical reports. Valid zero-execution plus unimported source retained 5/6 lines, combination 1/1, fragments 2/2 and complete true. Scoped static checks passed. No source admission, branch reporting or 80% floor changed; the historical producer was not identified. An initial callback installed too early tested audit rejection rather than the race, and remained a harness error.

Canonical external-private measurement uses:

```sh
COVERAGE_FILE=DIR/.coverage python -m pytest \
  --coverage-evidence-dir=DIR --cov-report=json:DIR/coverage.json
```

It writes `DIR/coverage-run.json`; omitting the option preserves root defaults. Use attached `--coverage-evidence-dir=DIR` for an existing external directory. A separated unknown custom-option value was preparsed as a discovery path before conftest registration. The diagnostic confirmed exit four; corrected console/module consumers passed 59 tests in 16.86 seconds without a selection/bootstrap/gate workaround. Independent `--report`, `--receipt` and `--data` flags select those files. Private files use mode 0600 and directories 0700; receipts retain fixed invocation roles and relative inputs, not raw argv/environment/private paths. Root tooling is loaded without executing its main guard or changing `sys.path`.

Independent source analysis once mutated measured bytes after validation by using Coverage's default file. A real-CLI regression failed before repair; `Coverage(..., data_file=None)` now keeps analysis in memory, and repeated passing gates preserve measured bytes. A forcibly killed stdlib-only metadata helper received `-S` to avoid unrelated site hooks, without changing application subprocess instrumentation. Later synthetic-helper initialization findings belong to ticket04.

An unwritten FIFO digest test could hang if nonblocking open regressed. It now runs in an owned child with a three-second timeout. Fourteen focused tests passed; an in-memory mutation removing `O_NONBLOCK` made the actual test fail with `TimeoutExpired` after 3.13 seconds rather than hang. Regular/writable/empty/symlink/mutating-file refusals remain. No application source, denominator or exclusion changed.

Earlier snapshots remain historical: 1,925 passed/11 skipped and 9,379/11,616 lines at 80.74207988980716%; after FIFO safety repair, 9,382/11,616 at 80.76790633608816%. Separate branch scores were 2,762/3,610 and 2,763/3,610 while combined coverage stayed below 80%, demonstrating the independent line gate. Unexecuted remote bootstrap and launcher remained included. A managed-Python diagnostic lacking `os.pidfd_open` was not acceptance; explicit Nix synchronization restored the supported interpreter without an application workaround.

Recorded versions were Nix Python 3.12.12, pytest 9.1.1, pytest-cov 7.1.0, Coverage 7.17.0, Ruff 0.17.0 and mypy 2.4.0. Commands selected that interpreter with `UV_PYTHON`, disabled downloads with `UV_PYTHON_DOWNLOADS=never`, and ran:

```sh
uv run --frozen --no-sync pytest
uv run --frozen --no-sync python scripts/check_python_coverage.py
```

This acceptance covers local application coverage, not image/native/stock qualification. Any later measured source/test/tool/configuration change requires fresh complete measurement and the independent gate. Historical reports and terminal status cannot supply current attribution. Remaining uncovered decisions, chiefly emulator/transport probes, privileged diagnostics and native orchestration/transport, were inspected and not excluded.

## Acceptance criteria

- [x] A fresh report includes all applicable installed application modules, including unexecuted host, builder, runtime, remote and coordinator source. The source denominator is independent of tooling tests and optional test selection.
- [x] The standalone gate passes only at application line coverage of at least 80%. Branch reporting remains enabled, with no separate branch floor and no substitution of the combined percentage.
- [x] Regression tests distinguish sufficient line coverage from branch results and reject missing/stale/incomplete reports, malformed or impossible counts, empty application measurements and nonfinite thresholds. Invalid-report and below-floor outcomes remain distinguishable.
- [x] Real application tests produce a valid report meeting the floor without excluding meaningful or environment-dependent application code. Any justified exclusions are narrowly explained and reviewed.
- [x] Any combined environment measurement records its contributing runs and correct path mappings without double counting or dropping unexecuted modules. Unperformed native or stock-library checks are not reported as performed.
- [x] The documented root measurement/gate commands are exercised in their stated environments, with exact versions, source identity and verification limits recorded. Default pytest measurement remains local-safe without image builds, uploads or remote credentials/contact. Native contributions are explicitly opted in with current-build provenance; unexecuted native modules remain in the denominator. Coverage stays outside commit-time hooks and no development environment is copied into Batocera.
- [x] Actual changed-path smoke checks, applicable contract checks and `pre-commit run --all-files` pass after reviewed fixes stabilize; correctness review blockers are resolved. The standalone coverage run is retained as application evidence, not evidence of the final native gate.

## Blocked by

- [01: Deliver the installed application cutover and maintainability cleanup](01-installed-cutover-and-cleanup.md). Its installed source boundary, synchronized environment, migrated tests and executable commands must actually exist; a terminal ticket status without those inputs is insufficient.
- Required authorized test environments and any prerequisites for contributing builder/stock measurements must be available. A missing environment cannot silently remove source from the denominator or become passing coverage.
