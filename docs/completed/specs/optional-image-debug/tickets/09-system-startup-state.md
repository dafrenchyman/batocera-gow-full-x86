# 09: Expose system startup, userdata and configuration checks

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Install reusable owned system probes instead of injecting host checker source. Migrate the four leaves `system/packaged-runtime`, `system/userdata-lifecycle`, `system/userdata-refusals` and `system/configuration-refusals` into the shared dispatcher/system/all inventory, reusing `host/packaged_check.py`, `runtime.py::StateInitializer` and selected stock contracts.

Required inputs are ticket05's manifest, lower-level adapter, common evidence/ownership/cleanup and actual selected stock image/interpreter. This ticket supplies reusable real loader/home/identity/mount/adoption setup for following system checks. Deliberate faults affect only private disposable container layers/homes. Do not require Wolf/GPU/audio/uinput/media or claim normal game acceptance.

Preserve rich selected userdata comparisons beyond the old marker-only check, including user configs/saves/controller/catalog content, machine identity, preexisting libraries and exact links. Distinguish legitimately maintained generated files from protected user state. [System contracts](../research/system-check-contracts.md) define concrete controls and narrower proof boundaries.

Both exact ordinary selections passed the four installed checks,
including original command evidence and settled owned cleanup.
The common setup is available to ticket 10 and ticket 11.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contract: the first four system leaves in the [system matrix](../spec.md#shared-case-inventory-and-command-interface), [fixture parity](../spec.md#host-execution-context-and-fixture-parity) and [required evidence](../spec.md#common-report-and-required-evidence).

The exact packaged originals on both final images passed all four
leaves with owned cleanup; [Progress](#progress) names the runs.

- [x] `system/packaged-runtime`, `system/userdata-lifecycle`, `system/userdata-refusals` and `system/configuration-refusals` each resolve on both selections and appear in `system` and `all`.
- [x] `system/packaged-runtime` proves actual stock Python 3.12/3.14, installed-only imports, real loader, dependency/SDL ABI calls and protected assets.
- [x] `system/packaged-runtime` retains real help/check/launcher outcomes plus selected catalog and stock shortcut declarations, without a duplicate catalog-count gate or a gameplay claim.
- [x] `system/userdata-lifecycle` initializes fresh SHARE, retains exact links and publishes success only after population settles.
- [x] Reentry preserves marker/machine identity, declared config/save/controller/catalog bytes, metadata and links, and existing ROM/BIOS identities and selected contents. Legitimately maintained generated files remain distinguished from user changes.
- [x] `system/userdata-refusals` starts each wrong-release/account, foreign-owner, redirected marker/home/generated path, partial-state and conflicting-identity fault from an independent baseline. The intended refusal precedes population/relabel/repair and preserves protected and outside state.
- [x] `system/configuration-refusals` refuses missing, malformed, nonobject, unsupported and wrong-stock selections in real installed initialization, without altering populated home. Disposable faults are restored between checks.
- [x] Real installed `check` refuses missing prerequisites. Only v44 exercises the legacy-session refusal for its actual LabWC mismatch.
- [x] Each lower-level case records actual stock interpreter, loader, executable mount, HOME, identity/groups, privilege drop and owned child adoption/reaping. An arbitrary timeout or nonzero exit is not proof of the intended refusal.
- [x] Original per-command exit/EOF, operation, timing and bounded bytes survive retention separately from later cleanup observations; a cleanup EOF cannot repair the original stream decision.
- [x] Focused real state/protocol controls and exact compatible packaged results cover both releases. System operations describe the lower-level boundary and limits of selected-path preservation.

## Blocked by

- [05: Cut over to the shared foreground integration command](05-shared-integration-runner.md)

## Progress

### 2026-12-06 05:14 UTC

Coordinator pre-code inventory: `host/packaged_check.py` already runs real selected stock imports/APIs, installed runtime help/check commands, userdata initialization and configuration refusals. Its `_state_checks` currently compares only marker bytes/inode, and `check` discards subprocess stdout/stderr. Reuse the actual production operations, not those narrower preservation or diagnostic limits: install the probe, compare declared user content/metadata and retain bounded original child output/exceptions through ticket05's common owner before publishing sanitized results. `Build.stage_runtime` deliberately excludes host modules, so importing this host checker from an installed image is not a cutover. Static findings only; installed execution, privilege/mount/reaping and both-release acceptance remain owed.

### 2026-12-06 10:18 UTC

The four actual source bodies now enter through the shared installed dispatcher:
`system/packaged-runtime`, `system/userdata-lifecycle`,
`system/userdata-refusals` and `system/configuration-refusals`. Both selections
admit each leaf; only the legacy-session mismatch substep is44-only. They are
registered in `runtime/integration_cases.py` under `system` and `all`, with
required `system-probe.json`, `system-operations.json` and
`system-progress.jsonl`. No placeholder passing case was added. Guest files
`runtime/{system_probe,system_state,system_support,integration,integration_cases,runtime}.py`
are frozen and handed to08; no Docker, SSH, image build, compiler, registry or
Git operation was performed by this worker.

Reusable source interfaces for10/12 are:

- `runtime/system_support.py::ProbeEvidence(directory).run(name, action)` owns
  bounded original stdout/stderr through the existing sole `PrivateOutput`
  drains, durable operation entry/completion, private publication and bounded
  typed exception/OS cause chains. It preserves binary bytes on nonzero exit
  and timeout rather than replacing them with a generic failed flag.
- `runtime/system_support.py::SystemSetup(selection, evidence).prepare()` is the
  fixed root-PID1 lower adapter. It calls production `account` and
  `initialize_library_cache`, reads installed `bridge.env`, admits only a fresh
  home plus no-follow root-owned `.native-owner`/`.native-control`, checks real
  home/tmp execution policy and records the narrower setup. Host controls are
  excluded from userdata fixture copies; their token is never relabeled for the
  app. `command(argv, app=True, environment=..., timeout=...)` uses selected
  production setpriv, explicit app UID/GID/groups, NoNewPrivs and0022 creation
  semantics. `close()` uses production `ProcessSupervisor` and requires the
  isolated child set empty.
- `runtime/system_state.py::initialize(setup, home=HOME)` calls the real
  `StateInitializer`, observing the production population/final catalog
  boundary without substituting their behavior. `system_probe.verify_application`
  executes an installed app-context observer, a real executable in the owned
  home and an orphan control. These loader/privilege/mount/adoption operations
  are implemented source, not yet verified under either actual stock image.
- `runtime/system_probe.py::run_case` supplies the four bodies and
  `validate_system_probe` supplies read-only retained admission for05. The
  latter requires named substeps, original streams, actual setup context and
  direct before/after state records, not only a passing JSON flag.

`StateInitializer.run` now refuses conflicting machine-identity destinations
and interrupted partial-marker publication before population/relabeling. Exact
healthy userdata/machine-ID links are no-ops, preserving their metadata on
reentry. Fixtures compare representative valid user configuration, binary saves,
controller mapping and modified real catalog declarations, identity, library
inodes, bytes/UID/GID/mode/mtime and exact links. The actual SHARE TAR comparison
checks files and lexical symlink text. This is selected-path evidence, not
recursive home, ACL or xattr equality. Actual stock population, selected ABI/API
calls and app privilege/adoption still require the installed runs below.

The old `host/packaged_check.py` is now a thin installed-command adapter.
`qualification_checks.PackagedChecks` creates a fresh device-free container per
leaf, retains original binary command streams and fixed TAR evidence without
injecting host Python or extracting privileged files onto the host. Missing
artifacts fail. Higher orchestration tests explicitly replace only the packaged
component result and label it fixture-only; they do not fabricate Docker/system
producer success. Parent development requests and retained reconstruction carry
mode/snapshot/full mount set; packaged qualification remains strict.

Observed checks and limits:

- `/tmp/g09a.yufn2v/{ruff,types,tests}.stdout` records the first combined command:
  Ruff and targeted strict mypy passed; pytest failed with114 passing and10
  failing caller cases in70.07seconds. All system/source-state/runtime-boundary
  and strict missing-artifact consumer cases passed. The failures were an
  obsolete Docker-start assertion after component isolation, owned pytest
  `*current` symlinks rejected by the private publisher, and the newly required
  provider-preflight missing from higher native flow fixtures. The assertion
  and contained-alias handling were corrected. Provider flow/review reconciliation
  is handed through05 to16, without inventing a GPU/provider pass.
- `/tmp/g09b.ASLGg3/{ruff,types,tests}.stdout` records the final guest/source
  check: Ruff passed for the six new/migrated probe/test modules; targeted strict
  mypy passed seven source files, including the host qualification owner;
  **30 tests passed in4.93seconds**. The pytest command selects
  `tests/integration/local/test_system_probe.py`, the real StateInitializer
  fresh/reentry, absent/preexisting libraries, identity-conflict, partial-marker,
  ownership/release and generated-path refusal cases in
  `test_runtime_state_contracts.py`, and
  `test_parent_input_gate.py::test_parent_gate_consumes_real_pytest_outcomes_and_observed_candidate`.
  It establishes owned filesystem/child/protocol behavior and the corrected
  parent caller, not actual stock Python3.12/3.14, loader, privilege drop,
  executable mount or adopted-child acceptance. Host-only lint cleanup following
  this command changes no frozen guest behavior.

Next, after06 mechanics and08 fresh ordinary image handoff, use
`open_native_session(..., session_required=False)` and the same installed
`session.run(CASE_ID)` route for each of the four IDs on43.1/generic and44/v3.
Allocate eight independent serial case homes/containers, each within the
existing4GiB/2CPU/512-PID envelope, with a writable disposable selection layer
and executable owned home plus bounded32MiB tmpfs mounts at `/tmp` and `/run`.
Require only exact compatible image, Docker target and owned state. Do not add
Wolf, GPU, audio, uinput or media prerequisites. Retain actual selected stock
interpreter/import/ABI/catalog/help outcomes, all named refusal diagnostics and
protected comparisons, original streams, exit/EOF and owned cleanup. Development
mount results can establish iteration only. Final installed acceptance still
requires the final ordinary images without development overrides, plus the
coordinator's coherent caller/static/global-hook and review gates.

### 2026-12-06 11:08 UTC — actual43 refusal, settled lease, corrected source freeze

Owner: InstalledSystemChecks delivered this source batch; coordinator owns the
next ordinary-image proof and shared-source registration handoff after this run.
Ticket stays **In progress** and all original acceptance boxes remain unchecked.

- The renewed bounded changed-operands diagnostic fix passed16 focused tests in
  0.62s; raw `/tmp/g09c.kgvmNm/{ruff,types,tests}.stdout`. It retains actual
  mismatched byte samples/metadata, explicit gaps and truncation, not a clipped
  marker-only assertion note. The earlier30-pass and114-pass/10-caller-failure
  records above remain distinct evidence, not final installed acceptance.
- Actual normal43 image
  `sha256:38fabf58a15ca4a9fc25faf677488b1dcdf8072c2231a6a0c9d26f68f091def7`
  was exercised unchanged through `PackagedChecks.run`, `SystemProcesses`,
  `Artifacts` and the actual installed dispatcher, with maintained
  `host.common.docker_command()` selecting `sudo -n docker` and an explicit
  local Unix endpoint. Four separate owned containers settled in6.63s. Allfour
  **failed adapter-setup** with the original named `RuntimeError: Invalid
installed bridge assignment`; no intended leaf substep ran. Root private
  evidence: `/tmp/g09installed43.YI54QQ/ce77a901d7d440d6b12fe4b7d1b6b99c/`,
  aggregate `packaged-check.json`; sibling `driver.stdout`/`driver.stderr` retain
  the invocation outcome. Each case retains original binary Docker streams,
  setup failure and progress, not a manufactured nonzero acceptance.
- Allfour host cleanup results were true and each guest reported
  `children_reaped=true`. This proves this failed attempt's settled cleanup,
  not successful app execution or natural cold adoption. The local Docker lease
  was explicitly returned to08; no09 job, container or build/load is held. An
  earlier unprivileged create/inspect failure was kept separately in
  `/tmp/g09installed43.WaCIjp/`; its unique name was independently confirmed
  absent through the maintained privileged boundary in
  `/tmp/g09absence43.MyuJMX/inspect.stderr`. No successful allocation occurred
  in that failed client-access attempt.
- Root cause came from the actual immutable image capture,
  `output/gow-full-x86/attempt-07f6529cc5204a1ab3f972cf43e4b4d9/runtime/bridge.env`:
  `Build.bridge` generates shell `export GOW_*=shlex.quote(value)` lines.
  `runtime.system_support.bridge_environment(text)` now consumes exactly that
  export grammar as data without a shell, refuses duplicate/malformed
  assignments with their original line/cause, and requires GOW_SETPRIV.
  `SystemSetup.prepare()` retains the actual regular bridge file record/bytes
  before parsing. The old frozen image was not patched or source-mounted.
- Legacy installed adapter now requests and reads back the fixed root capability
  set including KILL, required to signal app-UID children, plus root user, NNP,
  private IPC and4GiB/2CPU/512PID bounds. Policy admission remains separate from
  positive cleanup ownership; a policy fault does not forbid owned cleanup.
  Actual43 readback reached guest setup; app privilege/drop, loader, exec and
  adoption success remain unverified because setup stopped earlier.
- Shared actual-body registration now includes the four `system_winebus.LEAVES`
  and three `system/timing/` leaves through `system_probe.expected_steps`,
  `_run_body`, per-observation validators and the same system/all inventory;
  timing also joins the existing timing group. Wine retained admission checks
  selected Wine/server origin and stable compound prefix identity.
  MAX_OPERATIONS128 admits the finite live controls without deleting command
  events; existing stream and per-artifact byte limits remain strict.10's
  body/hook freeze and12's explicit final module/frontend freeze were received.
  Their actual installed eight Wine/six timing cases are still owed.
- `integration_cases` now declares real rendered resolution-contract evidence
  for frontend and normal MrBoom (both releases, existing modes only), and the
  three real Canary Wine aggregates. Frontend/MrBoom/Canary contracts are2;
  DuckStation remains2.13 owns collectors and16 owns retained host validation.
  06 confirmed coherent staging recursively includes the entire runtime package,
  including system_winebus/system_timing/resolution_contract and dependencies;
  there is no hand-maintained module allowlist to patch.

Final corrected-source checks: `/tmp/g09-final.IhcdyH/{ruff,types,tests}.stdout`.
Ruff passed on system_support/system_probe/host packaged_check/test_system_probe;
targeted strict mypy passed seven owned source/caller files, including the case
inventory and qualification_checks. The exact focused behavior/caller command
`.venv/bin/pytest -q --basetemp /tmp/g09-final.IhcdyH/p tests/integration/local/test_system_probe.py tests/integration/local/test_runtime_state_contracts.py`
passed **69 tests in1.95s**, including actual filesystem identity-preflight and
healthy-state metadata preservation, binary process/EOF/error retention and the
production-generated export grammar regression. An earlier default pytest temp
cleanup collided with unrelated shared garbage; its nonzero process result and
initial static errors remain in `/tmp/g09-final.u46mgi/`. The final command used
its own short private basetemp; no unrelated garbage was deleted or suppressed.

Source freeze handed to coordinator/06/08: system_support.py, system_probe.py,
integration_cases.py and test_system_probe.py from this batch; existing
system_state.py, runtime.py StateInitializer preflight and integration.py system
dispatch remain the previously delivered source. No further09 guest writes are
planned before a new coordinator handoff. Public setup/evidence APIs above remain
the real adapter seams for10/12. Next: coherent ordinary project-layer captures
with this fix, then all four installed09 leaves on fresh43 and44. A coherent
development mount can prove iteration only, never final packaged acceptance.
No current successful stock43/44 loader/home/app/drop/exec/adoption or full09Done
claim is made. Higher qualification/review caller migration remains16; global
hooks and final installed acceptance remain coordinator gates.

### 2026-12-06 11:41 UTC

The four reviewed source defects are corrected. Final focused behavior/caller
checks passed **196 tests in13.43seconds**; Ruff passed the nine owned
source/test files and strict mypy passed ten, including the metadata helper's
actual shared-helper caller. These are local process/filesystem/protocol
results, not installed stock acceptance.

- `system_probe.stock_api` now supplies the existing private metadata directory.
  Its bounded no-follow reader embeds the complete DuckStation helper record
  inside mandatory `system-operations.json`, including on version parsing or
  helper failure. Original binary stdout/stderr, requested command, owned
  PID/parent/start, exit/status, EOF, stream bounds and helper failure survive
  cleanup. Retained admission rejects missing or clipped required records.
  The real child regression forces an exited, unreaped helper with malformed
  output and nonzero23, transfers the fixed TAR through
  `PackagedChecks._retain_archive`, deletes guest evidence, and admits the
  retained failure through `validate_system_probe`. Removing the raw record,
  or claiming a passed stock-API operation without entering metadata, refuses.
  No extra remote filename channel or archive allowlist was needed.
- `ProcessSupervisor.wait_child(child, timeout=...)` owns one original wait
  deadline and checks cancellation before polling and after completion.
  `run_child` delegates to it; `SystemSetup.command` uses it without resetting
  the timeout. Entry/completion checks prevent cancelled body operations from
  passing or starting their successors, while explicit owned cleanup remains
  permitted. Cleanup settles original groups and retains their original bytes,
  exit/EOF and first signal. A real foreground observer receives SIGTERM from
  its child, returns143, retains both binary streams and child exit-15, and
  never writes its post-action marker. Real TERM then INT also preserves the
  first signal and refuses an action that would otherwise mutate state.
- Failed userdata refusal checks now retain bounded before/after records,
  exact expected refusal and actual exception or unexpected acceptance together
  in `StateRefusalError`, before fixture cleanup. Independent post-state paths
  are collected even when one observation fails. Wrong RuntimeError,
  unexpected ValueError, unexpected acceptance and expected refusal after a
  protected-file mutation all retain the changed bytes through the real
  archive/consumer boundary after the protected file is removed. Explicit
  clipping fails retained diagnostics rather than pretending complete evidence.
- The existing Wine-owned unreaped-child identity implementation moved into
  `session_process.unreaped_child_identity(Popen)`, with generic wording and no
  compatibility shim. SystemSetup, Wine, the metadata helper and the narrowly
  handed-off `resolution_contract._Commands.run` now use it before their sole
  poll/wait. Deterministic `waitid(WNOWAIT)` fixtures establish that fast
  completed children retain identity/status/binary output while live-only
  `input_transport.process_stat` still rejects zombies. Other provider,
  emulator, ancestry and lifetime admission remains live-only.

06 briefly captured the pre-correction baseline under an explicit atomic hold,
then released it before this coherent source batch. Its actual44 development
userdata case passed fresh/repeated population, user preservation and
preexisting libraries, but the case **failed** application-context because the
stock image has no `/usr/bin/true`.06 reported complete owned cleanup; this
worker did not rerun that observation. The owned home execution control now
copies the existing installed Python launcher with a shebang selecting the
actual interpreter and directly execs that fresh home file with `--help`.
It does not invoke `python script.py`, copy a large ELF, or bypass noexec
policy. The real local direct-exec/exit/EOF regression passes. Actual selected
UID/groups, mounts, privilege drop and adopted-child proof still need the
corrected snapshot and final images.

Exact final commands, with raw output in
`/tmp/g09-freeze.Udb5nC/{ruff,types,tests}.stdout`:

```sh
.venv/bin/ruff check src/batocera_gow/runtime/{session_process,xenia_wrapper,system_support,system_state,system_probe,resolution_contract}.py tests/integration/local/{test_system_probe,system_probe_fixture,test_resolution_contract}.py
.venv/bin/mypy src/batocera_gow/runtime/{session_process,xenia_wrapper,system_support,system_state,system_probe,resolution_contract}.py src/batocera_gow/runtime/diagnostics/emulator_probe.py tests/integration/local/{test_system_probe,system_probe_fixture,test_resolution_contract}.py
.venv/bin/pytest -q --basetemp /tmp/g09-freeze.Udb5nC/p tests/integration/local/test_system_probe.py tests/integration/local/test_runtime_state_contracts.py tests/integration/local/test_xenia_wrapper.py tests/integration/local/test_system_winebus.py tests/integration/local/test_system_timing.py tests/integration/local/test_resolution_contract.py tests/integration/local/test_runtime.py::TestProcessOwnership tests/integration/local/test_emulator_media.py::test_duckstation_identity_keeps_stream_boundaries_and_only_safe_metadata
```

Earlier correction attempts remain separate evidence:
`/tmp/g09-recovery.Jq8KPU/{ruff,types,tests}.stdout` recorded195 passing tests
and one failed assertion expecting the wrong JSON-object refusal wording,
plus three owned type errors and local lint findings. The assertion and types
were corrected without weakening admission.
`/tmp/g09-renewed.Kp5Sjj/{ruff,types,tests}.stdout` recorded196 passing tests
in13.38seconds and strict typing success, with one remaining long test line;
the final batch above corrected that line and added the missing-metadata
operation refusal assertion.

Renewed source freeze covers
`runtime/{session_process,xenia_wrapper,system_support,system_state,system_probe,resolution_contract}.py`
and the metadata identity import/read in `runtime/diagnostics/emulator_probe.py`,
plus the three focused test/fixture files.06/08/16 may consume this coherent
batch. No Docker, SSH, native case, build, compiler, media, registry, sudo or Git
effect ran here. The prior four bridge-parser failures remain failed.
Next,06 captures a fresh immutable snapshot for its actual iteration;08
packages the intended final source; the coordinator exercises all four09
installed leaves on both stock selections and performs the parent-wide/static
and all-files gates. All original acceptance boxes remain unchecked.

### 2026-12-06 11:56 UTC

The copied-launcher relocation defect is corrected and the final focused batch
passed **83 tests in3.79seconds**. The previous actual unchanged44 development
case remains failed. Its fresh/repeated userdata and app privilege checks passed,
then the copied launcher raised `ModuleNotFoundError: batocera_gow`. No actual
case was rerun by this worker.

`runtime/system_exec_probe.py` is now the maintained stdlib-only observer,
not an unreferenced file. `write_home_execution_probe` reads that installed
module, creates its owned-home copy exclusively and writes the selected stock
interpreter shebang. `verify_application` directly execs the file without
`python script.py`, `--help`, package bootstrap or a PYTHONPATH workaround.
It requires exit0 and parses the actual UID/GID/groups, HOME/cwd, interpreter
path, full Python version and minor version against the independently checked
app context. Existing privilege, capability, NoNewPrivs, umask and adoption
checks remain. The copy is removed on execution, metadata or ownership failure,
and the real home-exec metadata is retained in setup observations.

The regression resolves the bare system interpreter and launches from a fresh
owned cwd with only HOME/PATH. In that context the old relocated launcher
actually fails to import the package, while the directly executed observer
returns matching actual metadata and complete streams. Altered metadata,
malformed/nonobject JSON and an actual nonexecutable file refuse. Through
`verify_application`, real wrong-HOME and denied-exec children cannot reach
adoption or publish successful app context. Those two local caller controls
substitute only the prior privilege receipt; they do not claim stock setpriv
or adoption acceptance.

After the last source edit, these commands passed with raw output in
`/tmp/g09-exec-freeze.YWzTMD/{ruff,format,types,tests}.stdout`:

```sh
.venv/bin/ruff check src/batocera_gow/runtime/system_probe.py src/batocera_gow/runtime/system_exec_probe.py tests/integration/local/test_system_probe.py
.venv/bin/ruff format --check --range 294-388 src/batocera_gow/runtime/system_probe.py
.venv/bin/ruff format --check src/batocera_gow/runtime/system_exec_probe.py
.venv/bin/ruff format --check --range 411-547 tests/integration/local/test_system_probe.py
.venv/bin/mypy src/batocera_gow/runtime/system_probe.py src/batocera_gow/runtime/system_exec_probe.py tests/integration/local/test_system_probe.py
.venv/bin/pytest -q --basetemp /tmp/g09-exec-freeze.YWzTMD/p tests/integration/local/test_system_probe.py tests/integration/local/test_runtime_state_contracts.py
```

The initial check in `/tmp/g09-exec-fixture.rdoMLw/` passed83 tests and strict
typing but found four lint issues and whole-file formatting differences.
The owned lint/style issues were fixed; the final formatting check covers the
changed blocks and the whole standalone observer. Older unrelated formatting
differences were not rewritten. Whole-project formatting/types/hooks remain
coordinator gates. The earlier196-test proof is historical, not a new result.

06 explicitly granted the atomic source-write barrier after complete settlement
of its third case. Renewed frozen guest files are
`runtime/{system_probe,system_exec_probe}.py`; the owned regression file is
`tests/integration/local/test_system_probe.py`. No Docker, SSH, sudo, native case,
build, registry, media or Git effect ran here. Next,06 captures this coherent
batch for its authorized development iteration;08 packages the intended source,
then both stock selections and the parent gates still require acceptance.

### 2026-12-06 13:04 UTC

The trusted fixture-context correction passed **169 focused behavior/caller
tests in9.96seconds**, Ruff on six files, strict mypy on six files and
format checks on the changed blocks. These are isolated local
filesystem/process/protocol results, not installed stock acceptance.

`SystemSetup.active_home` starts unset. Only a successful production
`StateInitializer` run, output validation and final marker admission bind it to
the selected input's resolved `userdata/system`. A later successful lifecycle
initializer replaces that fact, so the preexisting-library fixture becomes the
active home without guessing another fixture path. A rejected initialization
does not publish a new active home.

`validate_application_paths` records distinct lexical account home,
configured environment HOME, authorized active userdata home and installed cwd.
The real child must report the configured lexical HOME and installed cwd.
Its complete mount observation must agree with the trusted parent observation,
and both configured HOME and the active-home path must resolve to that same
initialized app-owned directory on an executable mount. An account home,
another owned directory, a foreign symlink or a redirected active path cannot
substitute for it. The direct-exec file is created exclusively in that active
home, not in `/home/retro`. The stdlib observer, selected shebang, direct kernel
execution, privilege/interpreter checks and owned reaping checks remain.
Both observer and adoption module commands still use the installed package and
cwd. No alternate guessed path or PYTHONPATH fallback was introduced.

The new real observer controls use a copied installed runtime with the bare
interpreter and HOME/PATH-only child environment. An unrelated parent HOME
cannot supply expectations. Both a canonical symlink and the selected direct
alias execute the observer successfully from the authorized active home.
Wrong child HOME, wrong actual cwd, a canonical link to another owned directory,
an active-home symlink, mismatched expected ownership and missing initialized
state refuse. Original complete JSON bytes and EOF remain in the operation
record, and foreign sentinel bytes/metadata remain unchanged. These controls
exercise the public path-validation seam; they do not claim the host has the
stock app's supplementary groups, privilege drop or container-PID1 adoption.
Existing real wrong-HOME/nonexecutable direct-exec consumer controls still
refuse before adoption. The state fixture also exercises rebinding from the
first initialized home to an independently selected preexisting home.

11 retained the whole-file writer for `system_probe.py`, integrated the
context helper and its four SDL hooks, then returned the frozen file.
The final small dispatcher lookup uses the existing finite allowlists and
retains unknown-ID refusal. No concurrent method edits occurred.

Exact final commands, with raw output under
`/tmp/g09-context-final.5YuyBP/{ruff,types,tests,format}.stdout` and UTC bounds
13:04:10–13:04:23:

```sh
.venv/bin/ruff check src/batocera_gow/runtime/{system_support,system_state,system_probe,system_exec_probe}.py tests/integration/local/{test_system_probe,test_runtime_state_contracts}.py
.venv/bin/mypy src/batocera_gow/runtime/{system_support,system_state,system_probe,system_exec_probe}.py tests/integration/local/{test_system_probe,test_runtime_state_contracts}.py
.venv/bin/pytest -q --basetemp /tmp/g09-context-final.5YuyBP/p tests/integration/local/test_system_probe.py tests/integration/local/test_runtime_state_contracts.py tests/integration/local/test_system_winebus.py tests/integration/local/test_system_timing.py tests/integration/local/test_system_windows_sdl.py
.venv/bin/ruff format --check --range 104-128 src/batocera_gow/runtime/system_probe.py
.venv/bin/ruff format --check --range 325-421 src/batocera_gow/runtime/system_probe.py
.venv/bin/ruff format --check --range 411-544 tests/integration/local/test_system_probe.py
.venv/bin/ruff format --check --range 291-322 tests/integration/local/test_runtime_state_contracts.py
```

Earlier checks remain separate evidence.
`/tmp/g09-context.z78v2W/` passed169 tests and strict typing but reported
three dispatcher/helper lint findings.
`/tmp/g09-context-freeze.PthDnA/` passed169 tests, strict typing and changed-block
format checks but reported one dispatcher lookup lint finding. The final batch
above corrected it without suppressing a rule. Prior83/196-test records retain
their historical meaning. The actual fourth unchanged44 run
`f782547319984279a07f5add742bb0db` under
`/tmp/g06-local-positive.S65xqc` remains failed at its original home comparison
with complete original825-byte context output and reported settled cleanup.
It was not rerun here.

Renewed09 guest freeze covers `runtime/{system_support,system_state,system_probe}.py`
and unchanged `system_exec_probe.py`; associated tests are
`test_system_probe.py` and `test_runtime_state_contracts.py`.
06/11/08 and the coordinator may capture this coherent context batch.
Next, a fresh06 owner exercises the authorized actual development stage after
11's resource handback,08 packages the intended final source, and the
coordinator verifies all four09 leaves on both stock selections plus parent
static/hooks/review gates. Ticket remains In progress with all original
acceptance boxes unchecked.

### 2026-12-06 19:09 UTC

The actual development case `da16aeee606f4982b5be5e826957fcc2` remains failed
at retained typed admission with `ValueError: Fresh stock population/final-marker
observations absent`. Its guest scenario passed the trusted HOME/cwd,
direct-exec, adoption and reaping checks. Original evidence remains under
`/tmp/g06-local-live.UFHT4o`; no failed report was rewritten or rerun here.

`system_state.lifecycle` now copies the fresh phase list when publishing its
observation. The phase dictionaries are only appended, never mutated, and their
values are immutable strings and booleans, so a shallow list copy is sufficient.
Repeated production initialization can append marker-present maintenance phases
without changing the original fresh record. The strict fresh-marker reducer and
the previously verified trusted-context checks are unchanged.

The new producer-to-reducer regression runs actual confined filesystem
initialization through the existing population/control fixture, publishes the
fresh lifecycle observation, performs actual marked-state reentry and then
admits the original record through `validate_state_observation`. It also rejects
a marker-present fresh observation. The lifecycle fixture stops after the
repeated-preservation step, before unrelated preexisting-library controls.

Focused checks passed with raw proof in
`/tmp/g09-phase-freeze.4wORjC/{ruff,types,tests}.stdout`: Ruff and strict mypy
on `runtime/system_state.py` and `test_runtime_state_contracts.py`, then
`pytest -q --basetemp /tmp/g09-phase-freeze.4wORjC/p
tests/integration/local/test_runtime_state_contracts.py
tests/integration/local/test_system_probe.py` passed **93 tests in6.44seconds**.
The earlier169-test context proof remains `/tmp/g09-context-final.5YuyBP`.
No Docker, SSH, build, registry, service, media or Git effects ran.

The corrected guest source is frozen and handed to06 for its next authorized
development proof. After that proof, rebuild the ordinary project layers for
both selections, rather than a one-off diagnostic image, before installed
acceptance. The existing final ordinary43 and44 captures predate this reporting
fix. Parent-wide hooks and installed acceptance remain coordinator gates; this
ticket stays In progress with all original acceptance boxes unchecked.

### 2026-12-07 00:45 UTC

Main ran the maintained `run system --target local --mode packaged` on the
ordinary43.1 image `sha256:6793599561ede1503ffb2056a06534d941dfedc7de9e990a6c5ef2d2ebaf1c7d`.
Invocation `58952dccca8346eb849f44789cf73ee0` exited0. All13 selected leaves
passed, including this ticket's four startup/userdata/configuration leaves.
The aggregate records packaged acceptance, complete evidence and cleanup;
every case records actor settlement, container absence and disposable-state
removal. No development snapshot or external executable supplied this proof.

Original evidence is `/tmp/gow-system43-packaged.iFXhxJgp/evidence/58952dccca8346eb849f44789cf73ee0/`;
raw command output and exit are in its private parent. The separate44 packaged
group is running. Both-release acceptance and shared final checks remain open;
this device-free group does not prove normal Wolf/frontend/game behavior.

### 2026-12-07 01:01 UTC

The ordinary44 packaged group exited1 with eleven passed leaves and two
behavior failures. Diagnostics, evidence and owned cleanup were complete.
All four09 leaves passed on both ordinary releases; these shared command
failures do not erase that proof. The failed leaves were Winebus live-service
at `disabled-service` after its healthy baseline, and SDL virtual at
`windows-observation` after installed-support admission. Wine lifecycle,
incomplete-prefix, update-state and SDL empty passed in this same44 group.

Original44 evidence remains under
`/tmp/gow-system44-packaged.O0Egfmi9/evidence/f3fca558e38543cba1a5d709a65aba25/`.
The failed leaf directories are
`0f2c71d1aa9d4a808c4407ffc64e8197/7bc1894cce8b4f9995a4d7c501c2635a/`
and `1096147b92904e6d8ffffd6df7682ba1/1840227f1d2c428bb3e09d0386f46651/`.
Their journals retain the original unfiltered349/3101 stderr bytes and
493/1992 stdout bytes respectively, without clipping. SDL emitted the ordered
virtual-device observations and successful self-test payload. Those bytes do
not establish pipe completion or successful scenario acceptance.

Source inspection found a concrete evidence defect, not a proved Wine
lifecycle defect. `SystemSetup.command` refuses missing complete output,
then cleans up owned groups and only afterward appends child status/EOF.
Those entries cannot be labeled prior commands: they lack argv/operation
association and may describe the failed command after cleanup changed EOF.
The original journals do not retain each stream's EOF decision, reader state,
command timing or pre-cleanup status. They cannot distinguish inherited
writers from overflow/read failure or identify an actual writer lifetime.

The capture correction associates every command with its operation before
execution. It preserves observed PID/parent/start, actual wait inputs and
monotonic call interval, each one-second stream completion decision, original
bounded binary samples/counts/reader flags and typed failure before cleanup.
The wait deadline is explicitly a lower bound from call entry, not an invented
exact supervisor timestamp. Separate settled observations preserve later
status/EOF and bytes without rewriting the original refusal. Commands still
require complete bounded output; limits, polling, privilege drop, home/cwd,
umask and process ownership are unchanged. No session-process policy change
is justified by the retained inputs.

Next, Main stages this coherent capture source and runs only SDL virtual in
development mode on the same unchanged44 ordinary image. Inspect the new
command record before choosing any lifecycle correction or second-leaf run.
No failed baseline was rerun, image rebuilt, runtime lease taken or original
artifact changed by this worker. Final packaged acceptance needs the eventual
intended ordinary images, not this development proof.

Focused verification in `/tmp/g09-eof-freeze.yyQBib/` passed Ruff and
**97 tests in10.00seconds**, covering09 support and10/11 direct callers.
The real process regression independently leaves stdout or stderr open in an
owned descendant after leader exit23, observes the unchanged EOF refusal,
then verifies cleanup EOF cannot overwrite its original false EOF. Original
binary bytes and command facts survive the actual archive/retained consumer.
The maintained isolated subreaper settles the test descendants.
Strict mypy found one test-only object-index narrowing error; the assertion
now narrows the retained settlement record explicitly before indexing it.

Main subsequently paused new implementation to audit ticket eligibility and
restore single eligible-ticket execution. No runtime or other-ticket work is
authorized by this handback. Leave Status and acceptance boxes unchanged.
Main must resolve09's actual prerequisites before scheduling the proposed
single-leaf development observation or any further implementation.

Final Ruff and strict mypy passed for the three changed Python files after
that test-only narrowing fix, recorded in the same proof directory as
`ruff-final.stdout` and `types-final.stdout`. The97 passing behavioral tests
were not repeated after this assertion-only type correction. Source is frozen
in `runtime/system_support.py`, `test_system_probe.py` and
`system_probe_fixture.py`; this ticket contains the matching handback.
No process, runtime lease, container, image build or other external resource
is held. Whole-project checks, review and actual runtime remain Main's gates.

Ticket 05's packaged v43.1 run `006e4957a280477eb9056cc24483ef83`
and v44 run `972f5aa9b1da4969b10a66b5d9b237ce` supplied all
eight original case reports. The saved reader independently admitted
these four exact leaves on each image with complete cleanup. The
installed `system-probe.json` identifies stock Python 3.12.8 and
3.14.5 respectively, with PID 1 adoption and child reaping on every
case. No expected substep was unreached. The retained results
cover the seven runtime/import/stock checks, three userdata lifecycle
checks and 13 isolated userdata faults on both releases. The
configuration leaf covers six substeps on v43.1 and additionally
refuses the legacy backend on v44. Each original retains
`system-operations.json` separately from the probe and cleanup.

Focused pytest verification passed 34 controls across
`test_system_probe.py`, `test_integration_system_protocol.py` and
`test_runtime_state_contracts.py`. These exercise binary retention,
child exit and EOF, owned executable HOME, real state reentry and
failure cleanup. [Tooling](../../../../current/tooling.md) now describes
the four exact check names and their selected-path proof limits.

Final `pre-commit run --all-files` passed all nine hooks. The
originals and process controls cover the selected protected paths
and system checks, not general gameplay or every userdata file.
