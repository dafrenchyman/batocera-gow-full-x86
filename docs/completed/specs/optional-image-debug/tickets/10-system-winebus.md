# 10: Expose actual-Wine readiness and refusal checks

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Implement `system/winebus-lifecycle` and `system/winebus/refusal/{incomplete-prefix,update-state,live-service}` using installed `WinebusReadiness` under each selection's actual stock app Wine. Register real leaves in the shared manifest and use common evidence/cleanup.

Required inputs are ticket09's selected-image system adapter and real loader/home/identity/reaping setup. Prefixes belong to the individual case. Fresh/warm/cold are one same-prefix compound with an independently empty owned-process boundary, not separately credited launches. Damage controls begin from separate healthy settled baselines.

Use real stock registry mutation/query/flush, not the host fake-Wine fixtures as installed proof. Preserve damaged structural/update inputs and no-repair semantics; live queries may legitimately persist ordinary Wine state. No global wineserver termination, resets, media or controller requirement. See [Wine system contracts](../research/system-check-contracts.md#concrete-selectable-leaves).

Both exact ordinary selections passed the four installed Winebus
checks. The saved originals retain the same-prefix lifecycle,
actual registry mutations, refusal operands and owned settlement.
Native Canary remains a separate route.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contract: the four Winebus rows in the [system matrix](../spec.md#shared-case-inventory-and-command-interface). [Progress](#progress) records the final exact-image evidence.

- [x] The installed dispatcher selects `system/winebus-lifecycle` and the `incomplete-prefix`, `update-state` and `live-service` refusal leaves on both releases, individually and via `system`/`all` under the selected actual app Wine and identity.
- [x] The lifecycle initializes an absent prefix once and preserves the same identity through warm readiness and independently flushed, empty and reaped cold readiness.
- [x] Lifecycle proof retains real service/root/class queries, current LF/CRLF epoch admission, successful flush and the pending-receipt lifecycle. A current timestamp alone does not prove live readiness.
- [x] `incomplete-prefix` refuses empty/partial prefixes, missing registry/driver and a pending receipt at the structural boundary, with the damaged input and identity unchanged and no setup, repair, reset or global Wine termination.
- [x] `update-state` refuses missing/stale/malformed/oversized timestamps before live queries can trigger update. Timestamp and registry evidence stay protected.
- [x] `live-service` starts from healthy actual Wine, mutates service/root/class policy through stock registry tools, settles those actors, then proves real refusal without guard repair. Ordinary query persistence is not proof of registry corruption.
- [x] Owned Wine actors, including adopted descendants, settle and reap without global termination. Original refusal/output and protected baseline evidence survive cleanup.
- [x] Focused guard controls and exact packaged real-Wine evidence cover the named outcomes on both releases. Operator docs distinguish this proof from native Canary and gameplay.

## Blocked by

- [09: Expose system startup, userdata and configuration checks](09-system-startup-state.md)

## Progress

### 2026-12-06 10:49 UTC

Implemented `runtime/system_winebus.py` against the real production
`WinebusReadiness` and selected `StockContract.wine`. The module supplies the
same-prefix fresh/warm/independently settled cold compound, current LF/CRLF epoch
admission, independent structural/update controls, and real registry
mutation/query/flush controls for disabled service, wrong service type/image,
root service/class/driver and installed class association. Structural/update
controls retain selected direct bytes and metadata without repair or query
actors. Live controls retain the actual damaged policy, while permitting
ordinary Wine query persistence.

The cold boundary runs the selected prefix's actual `wineserver -w`, then reaps
only this owned container's children and independently requires `ECHILD`.
It does not use cleanup signaling, global server termination, prefix reset,
media, controllers or Wolf. Command and settlement bounds remain60seconds.
Large registry comparisons are bounded direct-byte comparisons rather than
custom hashes or repeated full registry dumps.

The approved narrow `xenia_wrapper.py` change adds a private command observer.
The production command, stdout limit, readiness decisions and owned failure
cleanup remain authoritative. The existing stdout reader and sole bounded
stderr drain retain actual PID/start, exit, EOF, original bytes and typed causes
before cleanup. Callback/publication failure cannot authorize readiness.
`checked_readiness` publishes exclusive private command records and a required
aggregate even on refusal. An unexpected app action's aggregate is retained once
in the common report's private setup record before container removal. This
works independently of `GOW_DEBUG`.

Readiness/source references were inspected with LSP before the production
change. Both direct normal Canary calls are handed to the sole
`diagnostics/emulator_probe.py` writer, DuckStationProvenance, using labels
`fresh-warm`, `cold-warm` and `settled-cold`. InstalledSystemChecks owns the
corresponding required artifacts, four-leaf registration, bounded shared
operation admission and retained selection/same-prefix correlation. Those
shared edits are not claimed verified by this worker's check.

Observed focused verification:

- The initial check at `/tmp/g10-source.qA52CF` found lint/type issues and three
  new fixture failures. Pytest also encountered an unrelated shared temporary
  directory retirement warning before it could print its failure summaries.
  No unrelated temporary files were removed.
- `/tmp/g10-failures.zPhrVe/tests.stdout` records the three isolated failures.
  They exposed an ambient `FileNotFoundError` being mistaken for a current
  reader failure during first initialization, an incorrect expected fixture
  stderr literal, and the existing guard's typed wrapping of publication
  `FileExistsError`. These were corrected without changing ordinary guard
  admission or narrowing its controls.
- `/tmp/g10-final.U6QlCy/{format,ruff,types,tests}.stdout` records the final
  coherent source check. Ruff passed, strict mypy passed three files, and
  **53 tests passed in5.61seconds**. Commands were:

  ```sh
  .venv/bin/ruff format src/batocera_gow/runtime/system_winebus.py src/batocera_gow/runtime/xenia_wrapper.py tests/integration/local/test_system_winebus.py
  .venv/bin/ruff check src/batocera_gow/runtime/system_winebus.py src/batocera_gow/runtime/xenia_wrapper.py tests/integration/local/test_system_winebus.py
  .venv/bin/mypy --follow-imports=silent src/batocera_gow/runtime/system_winebus.py src/batocera_gow/runtime/xenia_wrapper.py tests/integration/local/test_system_winebus.py
  .venv/bin/pytest -q --basetemp /tmp/g10-final.U6QlCy/cases tests/integration/local/test_system_winebus.py tests/integration/local/test_xenia_wrapper.py
  ```

These are real child/filesystem controls using the existing fake-Wine process
fixture, not installed actual-Wine acceptance. They exercise original stream
retention, exact typed refusal, protected update inputs with no queries,
current LF/CRLF including epoch0, publication failure and the existing production
caller contracts. No Docker, SSH, build, compiler, registry, Git or service effect
was performed by this worker.

AdditiveComposition explicitly released the guest-write barrier after its43
source capture receipt, then retained the next capture hold. This worker's guest
files are now frozen. Next, finish the09/13 shared writer handoffs and coherent
caller checks, obtain09's actual setup proof and08's fresh ordinary images, then
run all four leaves on43.1/generic and44/v3 through the maintained image-only
adapter. Retain exact image/build/resource identities and original private
artifacts for all eight cases. Real Wine, selected stock Python, loader,
privilege drop, executable mounts, adoption, installed guards and the parent's
review/global gates remain unverified here. Wine readiness does not establish
Canary rendering, controller delivery or guest gameplay.

### 2026-12-06 11:00 UTC

Corrected the optional command observer's exited-child race in
`runtime/xenia_wrapper.py`. Receipt acquisition reads the original owned,
unreaped Popen child's parent and kernel start tick. That child may already be
a zombie, but its PID cannot recycle before its owned wait. The general
`input_transport.process_stat` live-only contract is unchanged. The existing
private emulator leader reader is specific to pinned emulator/group diagnostics
and does not supply this child-parent contract, so it is not imported into the
production wrapper.

Identity acquisition failure now retains the typed private identity failure
and still lets the original stdout reader drain, observe status and reap.
A successful command with unreadable identity refuses diagnostics with the
original OS cause. A genuinely failed command keeps its original readiness
refusal and bytes. Callback publication failure is secondary to an existing
command refusal and is retained in that refusal's notes. A publication failure
after command success still refuses launch. No timeout, deadline, sleep, poll
or actor-hold policy changed.

Five new real-process cases use `waitid(WEXITED | WNOWAIT)` at the procfs read
boundary to force child exit before identity capture without reaping. They
exercise fresh setup, the actual production `wineserver -w` command path and
registry response parser, plus a failed query with original stdout/stderr.
The public `checked_readiness` consumer retains the same original actor's
PID/start, exit and complete streams. The barrier independently confirms that
the unchanged live-only helper still rejects each zombie. Other cases cover
genuine procfs permission failure after successful/failed children and a
publication collision that cannot replace the original command refusal.
These are Wine-like process fixtures, not installed actual Wine.

The first focused check passed58 tests and strict typing but failed lint and
format checks. The reported local style issues were corrected. After the last
source/test edit, `/tmp/g10-fast-final.9OvJaQ/{ruff,format,types,tests}.stdout`
records Ruff check, format check and strict mypy passing, and **58 tests passed
in6.38seconds**. The private case directories retain the original per-command
and aggregate receipts. Exact commands were:

```sh
.venv/bin/ruff check src/batocera_gow/runtime/xenia_wrapper.py tests/integration/local/test_system_winebus.py tests/integration/local/xenia_executable_fixtures/wine64.py
.venv/bin/ruff format --check src/batocera_gow/runtime/xenia_wrapper.py tests/integration/local/test_system_winebus.py tests/integration/local/xenia_executable_fixtures/wine64.py
.venv/bin/mypy --follow-imports=silent src/batocera_gow/runtime/xenia_wrapper.py tests/integration/local/test_system_winebus.py tests/integration/local/xenia_executable_fixtures/wine64.py
.venv/bin/pytest -q --basetemp /tmp/g10-fast-final.9OvJaQ/cases tests/integration/local/test_system_winebus.py tests/integration/local/test_xenia_wrapper.py
```

Source is frozen and explicitly handed back to09,13 and08 with unchanged
constructor/callback signatures. All eight installed actual-Wine cases remain
pending09's real setup and fresh ordinary43.1/generic and44/v3 images. The
earlier installed43 setup failures do not become passes. No Docker, SSH, build,
compiler, registry, Git or service effect ran here. Installed interpreters,
loader/app identity, executable mounts, adoption/reaping and native Canary
behavior remain separate unverified gates, as do the parent's coherent caller,
review, whole-project and all-files checks. Ticket10 remains In progress.

### 2026-12-07 00:45 UTC

Main's maintained packaged43.1 `system` group passed all13 leaves on ordinary
image `sha256:6793599561ede1503ffb2056a06534d941dfedc7de9e990a6c5ef2d2ebaf1c7d`.
This includes `system/winebus-lifecycle` and the incomplete-prefix,
update-state and live-service refusal leaves under actual installed stock Wine.
Each retained case reports complete diagnostics and owned cleanup.

Original aggregate and child reports:
`/tmp/gow-system43-packaged.iFXhxJgp/evidence/58952dccca8346eb849f44789cf73ee0/`.
Exit0; packaged acceptance and evidence/cleanup completeness are true.44's
separate packaged group is running. This is not native Canary, physical input
or the separately rebuilt first-use helper's execution proof. Ticket remains
In progress pending both-release and final gates.

The saved reader admitted all four exact Winebus leaves on both
final packaged builds from ticket 05, in runs
`006e4957a280477eb9056cc24483ef83` and
`972f5aa9b1da4969b10a66b5d9b237ce`. Each case passed behavior,
diagnostics and owned cleanup. The lifecycle retained the same
prefix identity for fresh, warm and cold, and a separately observed
empty cold boundary. Both LF and CRLF controls passed. The actual
refusal leaves started from healthy settled baselines and recorded
the structural, timestamp and live-service substeps without
unreached rows. The old v44 `disabled-service` failure remains in
its original run; both final images passed that exact substep.

`.venv/bin/pytest -q tests/integration/local/test_system_winebus.py
tests/integration/local/test_xenia_wrapper.py` passed all 58 tests.
No code, image rebuild or target execution was needed for this
verification. [Tooling](../../../../current/tooling.md) distinguishes
these installed guards from native Canary behavior.

Final `pre-commit run --all-files` passed all nine hooks.
