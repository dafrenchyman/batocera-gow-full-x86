# 17: Device-free system diagnostics

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use 12’s production state and session owners rather than importing the runtime CLI. Separate device-free dispatch, setup and retained validation, grouping tests by process. Use `test_system_probe.py`, `test_runtime_evidence_recovery.py`, `test_system_timing.py`, `test_system_winebus.py`, `test_system_windows_sdl.py` and affected installed-script references.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: SystemDiagnostics. Complete system dispatch/setup/retained ownership, separate timing/Winebus/Windows SDL scenarios, actual callers and executable fixtures are cut over. Original collection, declarations, assertions and tiers, focused behavior, final noneditable installed resources/stages, direct caps, independent review and stable configured gates are observed. No ticket 17 blocker or resume action remains. The coordinator owns subsequent scheduling and ticket 26's separately authorized matching normal43/44 stock-image qualification.

Bounded work: complete system probe/support, timing, Winebus and Windows SDL scenario owners, their actual shared helpers, oversized system/recovery tests and executable fixtures within their original tiers. Preserve packaged-runtime, userdata/configuration refusal, original observations and deadlines, no-repair and empty-device controls. Borrow production operations rather than importing the runtime CLI. Every owned source/test/helper must meet the cap; migrate all literal commands, assets, resources, validators and readers without shims, mixins, copied state or unexplained remainder for 24.

Verification: inspect every selected fixture's actual child, compiler, file, endpoint, authority and cleanup effects before execution. Ordinary owned private files/processes/sockets and fully inspected tiny test-only compiler fixtures are local proof, not permission for application/image builds. Earlier root and real-netlink grants remain confined to their exact identities/effects and do not authorize new system scenarios. No actual Wine, media/userdata/prefix, input/GPU/device, Docker/image/build pipeline, network/registry/target, service/system activation, Git or hook activation is authorized. Preserve known pre-spec failures and existing prerequisite skips without repair or confirming reruns. Use focused existing behavior and caller checks, current noneditable installed producer/validator proof outside the checkout, direct caps, explicit new paths, independent review and stable mandatory all-files gates. Reuse only actual unchanged proof; normal matching stock43/44 qualification remains 26.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Packaged-runtime, userdata and configuration scenarios retain their observations and refused inputs without importing the runtime CLI for production operations.
- [x] Timing, Winebus and Windows SDL keep separate scenario owners and expected outcomes, including no-repair and empty-device controls.

## Blocked by

- [12: Startup, state, session and display](12-startup-session-display.md)

## Progress

### 2026-12-23 18:26 UTC

Recovered the Ready contract, execution-boundary research and actual12/15/16
production interfaces. State, identity, environment/cache and process supervision
are independent production owners; diagnostics borrow them without the CLI.
Retained maintained source, test, launcher and configuration inputs before edits.
The documented language-server reference-token failure remains in force; actual
AST and literal module/resource/argv consumers supply the cutover inventory.

The split keeps setup/admission, protected-state observations, operation evidence,
command capture and pipe census distinct. One command owner borrows the setup's
production supervisor and retains its original deadlines, sole drains, natural
wait and ordered failure cleanup. Packaged-stock observations, application
context, dispatch and retained validation get defining owners. Timing and
Winebus/Windows SDL retain independent scenario and validation owners. Tests
and executable fixtures move by process within their original tiers.

Verification follows coherent edits and inspection of every selected fixture's
actual effects. Compare complete original/current collections and declaration,
parameter, assertion, marker and tier contracts; exercise focused existing
private-file/process scenarios and actual callers; prove changed commands and
retained readers from a current offline noneditable wheel outside the checkout;
compare actual package resources, both staging operations and checked sources.
Finish owned caps, independent reviews, explicit new-path hooks and a stable
finite900-second all-files gate. Known pre-spec fresh-pin/health-index failures
are not repaired or rerun. Real Wine, Windows SDL devices, image/build/network,
privileged effects beyond exact earlier grants, system and Git activation remain
unauthorized. Matching normal43/44 stock-image qualification belongs to26.

### 2026-12-23 18:40 UTC

The defining cutover is implemented. `diagnostics/system/probe.py` owns dispatch
and final publication; `setup.py` owns admission and the borrowed production
supervisor. `commands.py` retains each complete leader/natural-waiter/capture
lifetime, and `census.py` supplies optional bounded pre-cleanup metadata without
another cleanup owner. Protected observations, operation evidence, application
identity/home execution, actual packaged-stock observations and retained
validation have separate definitions. State controls still use the independent
production transaction. Timing, Winebus and Windows SDL have separate scenario,
command and saved-admission owners. All eight old runtime system modules are
removed without compatibility exports.

The original root system test is grouped by command, cancellation, natural
wait, inherited-pipe EOF, application context, protected state, preparation and
retained validation. Cancellation, pipe ownership, inherited writers, natural
wait ownership, natural writer/waiter and ordinary command roles have separate
maintained executables. The pipe sampler's existing emulator-located case moves
with that owner and its one-line stdin program becomes a maintained executable.
The actual current tree has no `test_runtime_evidence_recovery.py`; the original
recovery contracts already have bounded native and parent-input owners. No
oversized current system source or helper is deferred to24.

Before execution, inspected every selected system fixture. They use only owned
private files, exact symlinks, existing xattr/metadata controls, own process and
procfs/pidfd observations, private pipes, SIGTERM/SIGINT, forked descendants and
bounded original teardown. The denied-pipe control changes only its own child's
dumpable flag. The Wine executable is the maintained stdlib registry model,
never host Wine; SDL inputs are in-memory protocol records. Timing uses private
policy bytes and supplier/reader controls. No selected fixture compiles code,
loads a test shared library, opens a device or contacts an external endpoint.

Independent source review found a missing `Sequence` import in the extracted
stock observer. It is fixed before behavior checks, preserving Python3.12's
eager annotation evaluation. Source review otherwise found no algorithm,
ownership, deadline, privacy or refusal regression. Independent test review
found preserved bodies, paths, assertions, parameters, markers and tiers.

All 132 original system executable definitions have identical normalized AST
bodies. Normalization admits only moved imports/child/resource targets, explicit
public helper names, borrowed `self.setup` receivers and the single added
command-collaborator assignment. Complete test-tree comparison preserves
all 2,082 original declarations, signatures and decorators and all 11,917 original
test/helper assertions. The 42 added assertions belong to the new installed
proof. Both complete original and current collections contain 6,839 cases with
identical function/parameter multiplicity and tiers, 377 unit and 6,462 local.
The original collection used retained tests against 16's noneditable package
with `-I -B -S`, taking 5.83s; current collection took 6.43s including comparison.

After coherent edits, the focused system selection passed 151 cases in 16.59s:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q -x \
  tests/integration/local/runtime/diagnostics/system
```

Targeted Ruff safe fixes and formatting pass on all explicit changed Python
paths. Actual-caller, installed/artifact, direct cap and final hook results
follow; neither normal stock-image boundary is claimed.

### 2026-12-23 18:44 UTC

The inspected actual-caller selection passed 81 cases in 111.33s:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q -x \
  tests/integration/local/native/system \
  tests/integration/local/runtime/display/test_resolution_contract.py \
  tests/integration/local/runtime/session/test_state_population.py::test_system_initializer_binds_active_home_only_after_valid_selected_state \
  tests/integration/local/runtime/session/test_state_population.py::test_fresh_lifecycle_observations_survive_actual_reinitialization \
  tests/integration/local/runtime/diagnostics/emulators/test_first_use.py \
  tests/integration/local/runtime/diagnostics/emulators/test_private_output.py \
  --basetemp=/dev/shm/gow-system17-callers-t29vthyw
```

The native system cases use only the maintained private Docker/SSH protocol
executables, not Docker or SSH endpoints. Their lower-level requests retain
actual failed-probe evidence, original child streams, independent cleanup,
saved recovery, isolation refusals and protected sibling processes. Resolution
uses owned command/display models and the original partial-response timeout.
State fixtures confine appliance paths and ownership to disposable files;
external population is modeled. The Xenia first-use fixture is a stdlib
process under the selected host interpreter, not Wine, and retains its original
ten-second timeout. All selected executable bodies and cleanup were inspected
before execution. The owned tmpfs tree was removed after the cases settled.

The first new installed proof failed only on its own incorrect expected word
`timestamp`. The actual retained `ReadinessError` says incompatible Wine update
state and requires operator-managed setup, not repair. The new helper now
asserts that exact existing message; no original expectation or application
behavior changed. The next installed proof passed with 579 resources and both
354/379-entry stages, before the final type-only dependency correction below.

The first explicit-path hook gate failed in 35.74s. Strict mypy rejected a
fixture's access to an imported `entrypoint.ImageSelection`, and Basedpyright
reported the type-only setup/commands/census import cycle plus five uninitialized
namespace attributes in the new proof helper. The fixture now patches the same
class at its defining selection owner. The proof namespace initializes every
destination. `command_context.py` defines the borrowed structural contract,
removing reverse imports while preserving the same setup object, mutable state,
supervisor and complete command lifetime. Final source review finds no remaining
blocker; independent installed-helper review finds no effect or claim violation.

The affected final command/cancellation/natural-wait/pipe/census cases and both
timing-fault parameters passed 20 cases in 12.60s after those corrections:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider -q -x \
  tests/integration/local/runtime/diagnostics/system/test_commands.py \
  tests/integration/local/runtime/diagnostics/system/test_cancellation.py \
  tests/integration/local/runtime/diagnostics/system/test_natural_wait.py \
  tests/integration/local/runtime/diagnostics/system/test_pipe_eof.py \
  tests/integration/local/runtime/diagnostics/system/test_census.py \
  tests/integration/local/runtime/diagnostics/system/timing/test_policy.py::test_mutated_refusal_operands_survive_failed_child_and_fixture_cleanup
```

The source addition invalidated the earlier wheel/resource result. A fresh
offline final wheel and installation are complete; final installed/resource,
cap/preservation and stable hook observations follow. No original pre-spec
fresh-pin or health-index failure has been repaired or rerun.

### 2026-12-23 18:48 UTC

Ticket 17 is Done. Final source and independent dependency/test reviews have no
remaining blocker. The defining split retains all 132 original executable
bodies, all 2,082 test declarations and all 11,917 original test/helper assertions.
All 42 added assertions are in the requested installed proof. Final complete
collection still has exactly 6,839 identities with the original parameters,
multiplicities and unit/local tiers. The final collection/cap/artifact comparison
finished in 6.94s. No original case, assertion, marker, prerequisite or tier was
removed or weakened.

#### Final installed and artifact proof

The current noneditable wheel is
`/tmp/gow-system17-t29vthyw/final-wheel/batocera_gow-0.1.0-py3-none-any.whl`,
with sibling `installed-venv`. It was rebuilt offline after the command-contract
addition and installed without dependency changes or downloads. From `/tmp`,
the final maintained proof passed in 1.45s:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv build --offline --wheel \
  --out-dir "$PROOF/final-wheel"
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv pip install --offline --no-deps \
  --reinstall-package batocera-gow --python "$PROOF/installed-venv/bin/python" \
  "$PROOF/final-wheel/batocera_gow-0.1.0-py3-none-any.whl"
"$PROOF/installed-venv/bin/python" -I -B \
  "$PROJECT/tests/integration/local/runtime/diagnostics/system/installed_system.py" \
  --installed "$PROOF/installed-venv/lib/python3.14/site-packages" \
  --project "$PROJECT" \
  --wheel "$PROOF/final-wheel/batocera_gow-0.1.0-py3-none-any.whl" \
  --previous-wheel /tmp/gow-diagnostics16-XFMsGJ/current-wheel/batocera_gow-0.1.0-py3-none-any.whl \
  --workspace "$PROOF/settled-system-evidence"
```

`$PROJECT` is the checkout and `$PROOF` the ordinary private outside workspace
above. The helper observes installed defining origins, the actual `-m` context
producer, supported no-argument refusals, genuine non-PID1 system admission
failure and retained original operations. It also joins real private timing
supplier/refusal operands to installed validators, runs the inspected stdlib
Wine model through installed readiness/no-repair admission, and retains the
intentional empty-device SDL protocol control.

All 580 current Python resource names and direct bytes match source, wheel and
installation. Relative to 16's actual 548-resource wheel, 532 common resources
are unchanged, eight changed, 40 were added and eight removed. Both actual
recursive staging operations pass every direct byte comparison, with 355 legacy
and 380 native entries, fixed launcher names and no host package. All 62 actual
checked bundle/loader inputs remain byte-identical to 16. Its current checked
frame, both local modes and deployment ZIP results therefore remain applicable;
they were not needlessly replayed. No source or report fingerprint was added.

These are current host installed/local observations, not successful packaged
stock execution. Normal matching 43/44 stock interpreters remain the explicitly
separate ticket 26 boundary. No actual Wine, Windows SDL device, media,
production userdata/prefix, image/application build, Docker daemon, remote
endpoint, service activation, Git operation or hook installation ran. The
existing host SDL prerequisite skip remains unchanged, not replaced by a new
dependency or download. Known original fresh-pin/health-index failures remain
untouched and were not rerun.

#### Exact defining and caller inventory

The following Bash groups enumerate all 69 added Python paths:

```bash
added=(
  src/batocera_gow/runtime/diagnostics/system/{application,cases,census,child,command_context,commands,contracts,evidence,home_exec,observations,pipe_scan,preparation,probe,setup,state,stock,validation}.py
  src/batocera_gow/runtime/diagnostics/system/timing/{__init__,contracts,entrypoint,evidence,policy,precedence,scenarios,validation}.py
  src/batocera_gow/runtime/diagnostics/system/winebus/{__init__,actions,commands,contracts,entrypoint,prefix,scenarios,settlement,validation}.py
  src/batocera_gow/runtime/diagnostics/system/windows_sdl/{__init__,contracts,installed,protocol,scenarios,validation}.py
  tests/integration/local/runtime/diagnostics/system/{__init__,archive,fixtures,installed_refusal,installed_system,test_application,test_cancellation,test_census,test_commands,test_natural_wait,test_pipe_eof,test_preparation,test_state_observations,test_validation}.py
  tests/integration/local/runtime/diagnostics/system/executable_fixtures/{__init__,cancellation,command,natural_child,natural_wait,pipe_child,pipe_owner,stdin_wait}.py
  tests/integration/local/runtime/diagnostics/system/timing/{__init__,refusal_fixture,test_policy}.py
  tests/integration/local/runtime/diagnostics/system/winebus/{__init__,test_readiness}.py
  tests/integration/local/runtime/diagnostics/system/windows_sdl/{__init__,test_observations}.py
)
```

All 13 existing Python caller/helper changes are:

```bash
callers=(
  src/batocera_gow/host/native/reports/probe.py
  src/batocera_gow/host/qualification_checks.py
  src/batocera_gow/runtime/integration.py
  src/batocera_gow/runtime/diagnostics/emulators/xenia/{first_use,input,session}.py
  src/batocera_gow/runtime/diagnostics/system/resolution/{collection,commands}.py
  tests/integration/local/native_executable_fixtures/system_docker_protocol.py
  tests/integration/local/resolution_evidence_fixture.py
  tests/integration/local/runtime/diagnostics/emulators/test_private_output.py
  tests/integration/local/runtime/display/test_resolution_contract.py
  tests/integration/local/runtime/session/test_state_population.py
)
```

All 13 removed Python paths are:

```bash
removed=(
  src/batocera_gow/runtime/system_{exec_probe,pipe_scan,probe,state,support,timing,windows_sdl,winebus}.py
  tests/integration/local/{system_probe_fixture,test_system_probe,test_system_timing,test_system_windows_sdl,test_system_winebus}.py
)
```

Maintained documentation changes are this ticket, `tests/README.md`,
`docs/current/tooling.md` and `docs/standards/repo-layout.md`.
The complete owned cap inventory includes the 69 additions plus the existing
system package initializer and seven resolution owners. All 77 pass the checker;
the maximum is 489 code lines in `diagnostics/system/state.py`. Existing
unrelated bodies in host qualification/caller files are not new system owners.
No oversized owned test, source or executable helper remains for 24.

#### Stable final gates

After correcting the recorded first explicit failure, the full 92-path
supplement passed unchanged in 35.87s. The mandatory all-files command then
passed every configured hook unchanged in 142.49s. Each had its own finite
900-second deadline:

```sh
mapfile -t paths < output/python-structure/ticket17/cap-complete-paths.txt
.venv/bin/python -B scripts/check_python_code_lines.py "${paths[@]}"
mapfile -t paths < output/python-structure/ticket17/changed-existing-paths.txt
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never timeout 900 \
  .venv/bin/pre-commit run --files "${paths[@]}"
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never timeout 900 \
  .venv/bin/pre-commit run --all-files
```

The supplement includes all new paths, callers and maintained Markdown.
Ruff/check-format, configured whole-project strict mypy, complete
Basedpyright, Prettier and ordinary secret scanning pass. All-files also passes
the existing Nix formatting/Statix/deadnix checks; no Nix or frontend application
changed, so no Nix build, activation or TypeScript application check applies.
Generated inventories retain detailed path/count/AST comparisons, while this
record carries the commands, observations, corrections and limits independently.
Final status/evidence updates are Markdown-only. The narrow commands below
passed unchanged in 1.04s and run again after this final entry. Unchanged source,
artifact and all-files evidence remains valid.

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never timeout 90 \
  .venv/bin/pre-commit run prettier --files \
  docs/active/specs/python-structure/tickets/17-device-free-system-diagnostics.md
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never timeout 90 \
  .venv/bin/pre-commit run detect-secrets --files \
  docs/active/specs/python-structure/tickets/17-device-free-system-diagnostics.md
```
