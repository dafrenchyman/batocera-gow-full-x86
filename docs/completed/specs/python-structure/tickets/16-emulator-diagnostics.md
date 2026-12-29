# 16: Emulator diagnostics

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use the production operations and adapters from 11 and 15 to split `emulator_probe.py` into cohesive diagnostic owners. Keep stock orchestration, evidence publication and cleanup ordering explicit. Use focused cases from `test_emulator_probe_contracts.py`, `test_emulator_lifecycle.py`, `test_emulator_media.py` and `test_mrboom_lifecycle.py`, including direct subprocess and fixture consumers.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: EmulatorDiagnosticsFinish. The defining cutover, preservation, installed/staging proof, caps, independent reviews and stable configured gates are complete. The user-authorized eleven netlink metadata cases now pass. Current source, retained wheel and installed package have identical resource names and bytes; unchanged prior proof remains valid. No ticket 16 blocker or resume action remains. The coordinator owns ticket 17 scheduling and ticket 26's separate normal-image qualification.

Bounded work: split emulator diagnostic orchestration, backend identity/checks, gamepad/chords, display capture, evidence publication and owned cleanup into cohesive defining owners. Include diagnostic `emulator_lifecycle.py`, `source_log_supervisor.py`, Xenia bootstrap responsibilities, affected oversized tests and executable helpers, and all actual host/readers/argv/resource consumers. Keep one owner per mutable lifetime and deadline; borrow production operations rather than moving them under probes. Preserve stock-origin/media admission order, MrBoom resolution-before-launch, private evidence, actual source-log settlement and observed-exit distinctions. No shim, mixin, duplicate state, compressed split or unexplained over-cap remainder for 24.

Verification: retain original cases, parameters, assertions, markers and tiers. Inspect actual fixture effects before execution; new privileged or external effects need an exact grant. Ticket 15's eight stderr cases and earlier grants authorize only their recorded identities/effects, not a tier or new helper. Current noneditable installed/staging proof is reusable only for unchanged actual inputs; prove changed diagnostic entrypoints, resources and callers outside the checkout. No real Wine, media/userdata/prefix, GPU/device, Docker/image/build/transfer, network/registry, live target, service/system activation, Git or hook activation is authorized. Preserve the proven pre-spec fresh-pin and health-index failures without repairs or confirming reruns. Finish direct caps, explicit new-path checks, independent review and stable mandatory all-files verification after coherent edits. Matching normal43/44 qualification remains 26.

Exact additional authority: the main user answered `netlink_metadata_proof: allow_exact_eleven` for the four daemon-reader group values and seven fixed-metadata modes listed below. This permits only their owned non-root protocol15 sockets, group0/2 binding and membership2 change, metadata observation and existing cleanup. No send/receive, control connection/payload, root-dropping helper main or broader kernel/network/device effect is authorized.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Separate backend checks, gamepad/chords, display capture and evidence from probe orchestration. Existing DuckStation, xemu and Xenia cases retain their distinct evidence and failures.
- [x] Stock-origin and media admission order, MrBoom resolution-before-launch, and source-log settlement remain intact. Forced teardown never qualifies as observed exit.

## Blocked by

- [11: Production operations shared with diagnostics](11-runtime-shared-operations.md)
- [15: Production emulator adapters and media](15-emulator-adapters-media.md)

## Progress

### 2026-12-23 08:46 UTC

Recovered the Ready specification, complete exploration, execution-boundary
research and actual production interfaces from11 and15. There is no additional
eligibility condition. Retained the maintained source, tests, assets and
configuration before edits for complete AST and original collection comparison.
Copying unreadable root-owned bytecode failed; maintained Python inputs remain
readable and no privilege was used.

The defining split keeps one probe owning its original mutable launch, evidence,
input, display and cleanup lifetime. Concrete feature collaborators borrow that
owner without copying its state. Backend admission, native controller discovery,
stock chords, display/capture, process observations and publication get distinct
owners. Lifecycle classification and transition policy remain independent from
the integration-only adopted-child supervisor. Xenia bootstrap and renderer
evidence retain their original bounded observations and checked-source consumers.
All feature tests and executable helpers move within their original tiers.

Verification follows settled edits and actual fixture-effect inspection. Compare
complete original/current test declarations, assertions, parameters, markers and
collection identities; run narrow existing local-safe behavior and actual-caller
cases; exercise changed diagnostic commands/refusals/output from a fresh offline
noneditable wheel outside the checkout; compare actual resources and both staging
operations. Reuse15's unchanged checked-loader proof only for identical actual
inputs. Finish direct owned caps, independent critical reviews, explicit new-path
hooks and the stable finite900-second all-files gate. No real media, userdata,
Wine, prefix, device/GPU, image, network, target, system, Git or hook activation
is authorized. The proven pre-spec fresh-pin and health-index failures remain
unchanged and will not be rerun to confirm them.

### 2026-12-23 09:34 UTC

The defining cutover is implemented. `diagnostics/emulators/probe.py` retains
the original mutable fields, orchestration and ordered cleanup. Concrete
backend, controller, chord, display, capture, process and publication owners
borrow that lifetime. Independent lifecycle, source-log supervisor, renderer
and Xenia bootstrap owners replace the old modules without shims. Fixed
`emulator_probe.py` now targets `emulators.entrypoint`; actual host readers,
checked source bundles/loaders, deployment ZIP, fixture subprocesses and
maintained selectors migrate with their definitions.

Original collection ran against the retained483-resource noneditable package,
with the retained original tests and `-S` disabling the editable source hook.
Both complete original and current local/unit collections contain **6,839**
identities with identical function/parameter multiplicity and original tiers,
in6.23 and5.49 seconds. The initial current collection failed on three stale
Xenia/legacy metadata imports; their defining fixture imports are fixed.
Full-tree AST comparison preserves all **2,082** original test declarations,
signatures and decorators. None of **11,883** original test/helper assertions
is missing. The34 added assertions belong to the new installed proof helper.
Normalization changes only moved defining qualifiers, collaborator method
routes and `_HELPER` to its defining `HELPER` fixture constant. Expected values,
operators, parameters and markers are retained.

All **125** original probe methods and **77** original top-level executable
definitions have identical normalized AST bodies. The constructor's18 borrowed
collaborator assignments and the immutable lifecycle callback assembly are
the explicit ownership changes. Later added public-operation docstrings and
type-only borrowed contracts do not change those algorithms. Independent source
and security reviews found and resolved an unmigrated final-boundary call and
Xenia stdio helper shadowing, including its returned private field. A separate
body-preservation review found no additional issue.

The initial behavior command was:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q -x tests/integration/local/runtime/diagnostics/emulators -k 'not test_legacy_daemon_reader_joins_only_its_unique_uevent_socket and not test_fixed_netlink_metadata_preserves_privacy_and_refuses_churn'
```

After each genuine extraction failure, the next invocation used the unchanged
ordered collection from the failed identity onward. Already valid passing cases
were not replayed. The successive results were one failed/191 passed in1.75s,
one failed/98 passed in5.35s, one failed/39 passed in3.49s, one failed/39 passed
in1.15s, one failed/169 passed in9.92s, then **372 passed and one skipped
in77.74s**. Together they exercise908 passing original cases. The skip is
`test_native_library.py::test_stock_discovery_log_observer_is_bounded_private_and_restores_logger`,
whose existing prerequisite reports unavailable host SDL. No skip was added.

The repaired seams were the renderer's moved selected-disc operation, the
metadata emitter's actual `subprocess.Popen` target, command admission's defining
`input.processes.Path`, consumption's actual `receiver.preparation.STATUS`,
renamed stock-helper fault borrowers, a missing `os` import in the extracted
standalone process helper, and two moved first-use fixture paths. Every original
assertion remains. Independent fixture review cleared the corrected consumers.
Observed process/file cases retain their original children, pidfds, pipes,
fork/adoption, signals, zombies, no-follow metadata, private publication and
cleanup. No native Wine, media, GPU, real input, target or service was used.

Inspection-timing correction: seven original
`test_duckstation_native.py::test_native_pin_waits_for_stock_elf_and_keeps_exact_qt_argument_gate`
parameters passed before I inspected their precise compiler body. They resolve
host `cc`, compile a tiny consumer in the pytest-owned directory and exercise
the wrapper/ELF pin. No image, Docker, privilege, network, device or production
path is involved. The fixture effect summary omitted that compiler detail;
this record does not claim it was inspected beforehand or grant broader builds.
The coordinator has this correction.

Eleven original netlink parameters remain unrun pending the coordinator's exact
authorization audit. They are the four `groups` parameters of
`test_daemon_reader.py::test_legacy_daemon_reader_joins_only_its_unique_uevent_socket`
and seven `mode` parameters of
`legacy/test_metadata.py::test_fixed_netlink_metadata_preserves_privacy_and_refuses_churn`.
Their maintained helper opens protocol15 `AF_NETLINK/SOCK_RAW` sockets, binds
group0/2 and, for group-change, adds membership2; it sends nothing and reads only
bounded metadata. Own sockets, files and pidfds close in their existing finally.
The separate cgroup-checking, UID/GID-dropping smoke entrypoint has not run.
Ordinary private-socket permission is not treated as multicast permission.

The first explicit279-path configured supplement failed in42.71s. The second
283-path supplement also failed. These are extraction/style/typing findings,
not original-test drift. Safe Ruff import/format fixes are applied. Concrete
back-imports in typing annotations now use acyclic borrowed operation/context
contracts; the probe still owns all54 original declared fields. A named
Checkpoint protocol preserves its keyword contract. Direct-loaded fixture
modules use checked structural namespaces rather than fake initialized values
or type ignores. Further focused static, affected-caller and installed proof
remain in progress, followed by explicit owned caps and the stable finite
900-second all-files gate. No privileged scenario, image, network, target,
system, Git or hook activation has run.

### 2026-12-23T01:55-08:00: final owned verification

All four independent read-only review slices cleared their findings after the
repairs recorded above. The final fixture review also cleared the structural
module validators, shared patch registry and nullable handle declarations.
No reviewer executed checks.

The fourth explicit 283-path configured check passed unchanged in 37.79s,
including whole-project mypy (1,528 files) and Basedpyright. A subsequent
affected-fixture run exposed one stale registry target: `probe.PrivateOutput`
had become a typing-only import. An AST audit found no other absent target;
only that obsolete borrower was removed, without `create=True` or a fallback.
The remaining 74 affected fixture/caller cases then passed in 22.87s. The four
preceding cases had already passed. The external caller selection below passed
56 cases in 46.69s, with the known original fresh-pin failure deselected rather
than executed or repaired:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q -x \
  tests/integration/local/runtime/emulators/xenia/test_discovery.py \
  tests/integration/local/runtime/emulators/xenia/test_observation.py \
  tests/integration/local/native/validation/test_reader_contracts.py::test_emulator_startup_retains_private_safe_input_lease_cause \
  tests/integration/local/native/emulators/test_failure_captures.py \
  tests/integration/local/runtime/diagnostics/test_session_bus.py \
  --deselect='tests/integration/local/runtime/emulators/xenia/test_discovery.py::test_original_selected_pin_precedes_identity_and_first_use_clock_work[fresh]'
```

These cases use inspected private files and maintained stdlib child processes,
synthetic lease metadata, and owned session D-Bus instances whose sole request
is the bus's own `GetId`. No real Wine, prefix, media, GPU, input device, Docker,
network endpoint, target or system service is exercised. The supervisor retains
its original child status, EOF and cleanup observations.

The current noneditable wheel is
`/tmp/gow-diagnostics16-XFMsGJ/current-wheel/batocera_gow-0.1.0-py3-none-any.whl`,
with sibling `installed-venv`. Offline build and installation used the existing
Python 3.14.0 and cached dependencies, with no dependency changes or downloads.
Outside the checkout, the installed diagnostic proof passed in 1.41s:

```sh
/tmp/gow-diagnostics16-XFMsGJ/installed-venv/bin/python -I -B \
  "$PROJECT/tests/integration/local/runtime/diagnostics/emulators/installed_diagnostics.py" \
  --installed /tmp/gow-diagnostics16-XFMsGJ/installed-venv/lib/python3.14/site-packages \
  --project "$PROJECT" \
  --wheel /tmp/gow-diagnostics16-XFMsGJ/current-wheel/batocera_gow-0.1.0-py3-none-any.whl \
  --workspace /tmp/gow-diagnostics16-XFMsGJ/diagnostic-evidence
```

The helper verified all 548 source/wheel/installed resource names and bytes,
both actual recursive staging operations (323 legacy and 348 native entries),
the fixed launcher and `-m` diagnostic refusal, metadata output, defining import
origins and the actual installed source-log supervisor's natural exit/EOF
settlement. It used only owned files, pipes, socketpairs, memfds and maintained
stdlib children. It does not qualify native or stock-image success. The current
installed transport proof also passed in 2.50s:

```sh
/tmp/gow-diagnostics16-XFMsGJ/installed-venv/bin/python -I -B \
  "$PROJECT/tests/integration/local/native_executable_fixtures/installed_native_transport.py" \
  /tmp/gow-diagnostics16-XFMsGJ/installed-venv/lib/python3.14/site-packages
```

That proof exercised current checked source frames, both local modes without
executing sudo, the standalone deployment archive, native selection/help and
cleanup help/no-write preview. It performed no activation or live operation.

Final complete collection: 6,839 cases in 5.77s; original function/parameter
multiplicity and unit/local tiers match exactly. Whole-test AST comparison
preserves all 2,082 original test declarations and 11,883 assertions; the only
34 added assertions belong to the requested installed diagnostic proof. All
125 original probe methods and 77 other bindings match after explicit moved
name/borrowed receiver/lifecycle callback-binding normalization and omission
of added public docstrings and constructor collaborator wiring. No original
assertion, parameter, marker or expected value was weakened.

The explicit complete owned/new-path cap inventory has 237 Python files, all
at most 500 code lines; its maximum is the source-log launcher at 436. The
checker passed with every path supplied explicitly:

```sh
mapfile -t paths < output/python-structure/ticket16/cap-complete-paths.txt
.venv/bin/python scripts/check_python_code_lines.py "${paths[@]}"
```

The existing over-cap callers are not new diagnostic owners: system probe
764 and its 1,197-line tests belong to 17; host deployment `remote.py`764
belongs to 21. Their changed import/resource boundaries are migrated, not
shimmed. No owned emulator diagnostic remainder is deferred to 24. Full path
and count inventories and final preservation output are retained under
`output/python-structure/ticket16/`; this chronological record carries the
results independently of those ignored files.

The 11 real netlink cases remain unrun pending the coordinator's exact grant.
The existing SDL-library-dependent skip remains visible. The pre-spec
fresh-pin and health-index failures have not been rerun. Stable explicit and
mandatory finite 900-second all-files verification follow this entry.

### 2026-12-23 10:01 UTC: stable gates; authorization hold

The final explicit supplement passed all applicable hooks unchanged in
37.916s. The mandatory all-files gate then passed every configured hook
unchanged in 137.988s. Each command had its own finite 900-second deadline:

```sh
mapfile -t paths < output/python-structure/ticket16/changed-existing-paths.txt
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never timeout 900 \
  .venv/bin/pre-commit run --files "${paths[@]}"
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never timeout 900 \
  .venv/bin/pre-commit run --all-files
```

Actual wheel comparison, rather than an inventory fingerprint, confirms all
27 production emulator resources have identical names and bytes to 15. The
current checked transport has 62 inputs including its loader, versus 59 before
16: 53 shared inputs are byte-identical, four changed shared inputs were
freshly proved (loader, native diagnostics/state and renderer remote reader),
and five defining renderer files replace the former two. The fresh installed
source-frame/local/deployment proofs above cover these changed inputs; the
unchanged expensive production/media proof from 15 is not repeated.

The remaining system source inventory belongs to 17, not emulator diagnostics:
`system_probe.py`764, `system_support.py`1043, `system_timing.py`894,
`system_winebus.py`816 and `system_windows_sdl.py`377. Their orchestration is not
claimed complete here. The deployment caller's unrelated body remains 21's
responsibility. All maintained 16 owners and new Python paths meet the cap.

Implementation, defining callers, original collection/AST preservation,
independent critical review, installed proof, direct caps and stable hooks are
complete. Ticket closure remains blocked solely on explicit permission for
the 11 previously listed real netlink cases. Owner of the missing decision:
coordinator, who is auditing the membership effects and obtaining the exact
grant. No general private-socket permission is substituted. After that grant,
resume only these inspected cases, record their actual results, and close 16
if they pass; do not rerun the expensive unchanged proofs or known original
failures:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/runtime/diagnostics/emulators/test_daemon_reader.py::test_legacy_daemon_reader_joins_only_its_unique_uevent_socket \
  tests/integration/local/runtime/diagnostics/emulators/legacy/test_metadata.py::test_fixed_netlink_metadata_preserves_privacy_and_refuses_churn
```

The earlier compiler-effect inventory omission remains an incident record,
not authorization. Matching normal 43/44 image qualification remains 26.
No 16 implementation is deferred to 24, and no acceptance condition is waived.

### 2026-12-23 18:20 UTC: exact grant and fresh resumption

The coordinator inspected both test bodies, `netlink_case`,
`_bind_netlink_sockets`, `owned_netlink_table` and the defining reader/metadata
operations. The tests use private synthetic netlink tables, own socket
identity and bounded own-process metadata; the fixed udev-control path is
stat-only. They do not send or receive messages, connect to control, read
input/device payloads or execute the helper's separate root-dropping main.

The user explicitly answered `allow_exact_eleven` for precisely the four group
values `[]`, `[0]`, `[2]`, `[0,2]` and seven modes `zero`, `group-zero`,
`group-two`, `multiple`, `overflow`, `reuse`, `group-change` of the two
functions in the resume command above. This resolves the permission blocker,
not the still-unobserved test result. No case ran under an inferred grant.

The previous worker ended on that concrete hold. Fresh owner
EmulatorDiagnosticsFinish must validate the current recorded inputs, run only
the exact eleven authorized cases and record their actual outcome before
checking the original criteria. All unchanged installed, preservation, cap,
review and stable all-files results remain reusable. The compiler inspection
timing incident remains recorded, not retrospectively inspected or authorized.

### 2026-12-23 18:22 UTC

The exact authorized netlink selection passed **11 cases in 0.06s**:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q \
  tests/integration/local/runtime/diagnostics/emulators/test_daemon_reader.py::test_legacy_daemon_reader_joins_only_its_unique_uevent_socket \
  tests/integration/local/runtime/diagnostics/emulators/legacy/test_metadata.py::test_fixed_netlink_metadata_preserves_privacy_and_refuses_churn
```

Before execution, inspected both defining tests, `netlink_case`,
`_bind_netlink_sockets`, `owned_netlink_table`, the legacy reader and its
metadata operations. The four group values and seven modes match the grant
exactly. Only owned non-root protocol15 sockets were bound to group0/2, with
membership2 changed in the specified case. Synthetic private tables and
own-process descriptor, namespace and process metadata supplied the observations.
Control metadata is stat-only, and the absent helper sysname refuses device
inspection before any sysfs access. The cases retain their privacy, unchanged
input-offset, unique-socket and churn-refusal assertions and finally cleanup.
No send/receive, control connection, device/input read, root-dropping helper,
privileged scenario or external target ran.

Fresh read-only comparison of every package resource found **548 identical
names and bytes** across current source, the retained current wheel and its
noneditable installation. All **283** recorded owned/caller paths retain
pre-gate non-Markdown modification times. `pyproject.toml`, `uv.lock` and hook
configuration also predate the stable gate. No source, test, dependency,
configuration or artifact changed in this resumption. These observations
preserve applicability of the actual installed/staging, 62-input transport,
collection/AST, cap, caller, review and stable all-files results above.

Both original acceptance criteria are now checked against the defining split,
preserved 202 executable bodies, original 6,839 collected identities and 11,883
assertions, 908 prior passing emulator cases, 74 affected cases, 56 external
callers and these eleven newly observed cases. Existing installed supervisor
proof observes natural exit and EOF settlement, not forced teardown as exit.
The existing SDL prerequisite skip remains visible. The pre-spec fresh-pin and
health-index failures remain failed and untouched, without confirming reruns.
The seven compiler inspection-timing incidents remain recorded, not
retroactively authorized or replayed.

Only ticket evidence changed. The narrow documentation commands are:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never timeout 90 \
  .venv/bin/pre-commit run prettier --files \
  docs/active/specs/python-structure/tickets/16-emulator-diagnostics.md
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never timeout 90 \
  .venv/bin/pre-commit run detect-secrets --files \
  docs/active/specs/python-structure/tickets/16-emulator-diagnostics.md
```

Both passed unchanged before this final evidence entry; the same narrow checks
run again after the edit. The unchanged 137.988-second all-files result remains
valid under the planning-note evidence rule; no full matrix was replayed.

Ticket 16 is Done with no remaining permission hold. Ticket 17 still owns system
dispatch/setup/retained scenarios, timing, Winebus and Windows SDL. Its current
inputs are the independent production state/session owners from 12, the current
548-resource package and installed proof, and the existing system source
inventory recorded above. Ticket 17 must inspect its actual callers and
permissions rather than inherit this exact netlink grant. Normal 43/44
stock-interpreter qualification remains unproved here and belongs to 26.
No implementation is deferred to 24; no Git, activation or publication occurred.
