# 03: Add startup-selected bounded project diagnostics

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Implement `GOW_DEBUG=0|1` once at startup and deliberately propagate it through environment construction, privilege drop, launchers and wrappers. Ordinary gameplay defaults off. Emit bounded newline-delimited allowlisted project events through existing stderr for startup/refusal, DuckStation renderer/platform/correction decisions and Winebus stage/result.

Required inputs are existing startup/runtime and wrapper boundaries, including `runtime/duckstation_wrapper.py` and `runtime/xenia_wrapper.py`. Reuse current errors and safe collectors. Integration CLI default-on/off wiring lands with ticket05, which consumes this real runtime policy; this ticket must independently support ordinary startup-selected diagnostics.

Keep raw attributed child output separate and private. Do not dump environments/argv/media paths, add a logging service, change stock verbosity or introduce persistent/live-toggle configuration. [Exploration](../explore.md#shared-project-debug-policy) and the parent own policy.

Delivered. Both selected releases have matched packaged debug-on/off
DuckStation evidence on their verified ordinary builds. Reused
unaffected frontend, receiver and Canary evidence. The focused debug
contract is complete; ticket05 owns the shared command cutover and
ticket13 owns the full DuckStation provider matrix.

See the [range-lookup research](../research/ticket03-retained-smoke-blockers.md#431-duckstation-provider-range-lookup).

Resource prerequisite: serialize real Docker builds, Wolf image/configuration effects and native sessions with the coordinator. Neither an old release nor a source-only override or diagnostic-only image substitutes for the intended packaged runtime.

[Ticket18](18-manual-cleanup.md) owns the repeatable cleanup path. It is not a prerequisite for the smoke if Wolf headroom is established another authorized way. Do not use its unfinished apply path to unblock this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contract: [startup-selected project debug policy](../spec.md#startup-selected-project-debug-policy). Ticket05 owns integration CLI default/override selection and common evidence admission.

- [x] Missing `GOW_DEBUG` selects ordinary off; `0` and `1` resolve before startup.
- [x] A malformed value refuses before launch with an actionable error.
- [x] Ordinary startup, privilege drop and affected execs propagate the effective value to the actual selected launcher and wrapper.
- [x] Enabled startup/refusal, DuckStation renderer/platform/correction and Winebus stage/result events use bounded newline-delimited writers and allowlisted facts. Raw attributed child output stays separate and private; no private path, argv or environment dump escapes.
- [x] With debug off, optional events are absent while ordinary actionable errors and mandatory reached-stage failure evidence remain available.
- [x] Comparing otherwise equal fresh sessions proves the flag cannot change renderer, configuration, inputs, recovery, process lifetime, deadlines or success predicates.
- [x] Focused packaged 43.1 fresh-session smoke covers debug off and on through startup and affected wrapper/input paths, with the same predicates and deadlines.
- [x] Focused packaged v44 fresh-session smoke covers debug off and on through those paths. The loading-frame capture and missing receiver button are not passes; local capture tests are not packaged visual proof.
- [x] Focused parsing, exec/propagation and privacy checks exercise the real boundaries; activation and proof limits are documented.

## Blocked by

- [15: Discover logical audio endpoints and compare resource semantics](15-pulse-preservation.md) supplies the shared Pulse check needed to finish saved Canary review. Independent v44 diagnosis does not require this result.
- [20: Verify the 43.1 fixed Xwayland modeline](20-legacy-xwayland-modeline.md) supplies the collector and validator for the legacy frontend smoke, not the full timing matrix.

## Progress

### 2026-12-04 07:03 UTC

Implemented strict startup policy, deliberate environment propagation and a
cohesive `runtime/project_debug.py` event writer. It snapshots policy per
process, accepts fixed event fields and values, and attempts at most32
newline-delimited JSON events,512 bytes per line and8192 bytes per writer.
Startup selection/refusal, DuckStation renderer/platform/correction and
Winebus reached stages/results use the existing stderr channel. Namespace
inode and actor PID provide session/process association without trusting
private operator names. Optional sink failures disable events, not launch.
Existing ordinary errors remain outside debug gating; raw child output and
existing collectors are unchanged.

Focused tests exercised policy rejection/defaults, immutable writer policy,
output bounds/privacy, startup exec and descendant inheritance, both loader
environment routes, privilege-drop arguments/environment, DuckStation real
exec and correction/refusal/Wayland behavior, and Wine subprocess and stock
launcher propagation. The initial selected invocation reported223 passes,
five failures and one audio-prerequisite skip. Four failures exposed a test
fixture reading `sys.argv` after replacing it, not runtime behavior. The fifth
was an incorrect expected Winebus failure stage. Capturing fixture inputs
before replacement and asserting each fault's actual stage corrected both;
the complete affected DuckStation/Winebus rerun passed125 tests in5.45seconds.
The temporary fixture-created file was removed.

Actual `python -m batocera_gow.runtime.startup -- /not-launched` smoke with
absent,0,1 and invalid policy returned1 in each isolated host process before
launch. Absent/off retained the same root-PID1 error without project events;
on added three bounded safe events and retained that error. Invalid policy
reported the actionable policy error before identity checks. This host smoke
does not claim a successful container startup or native input proof.

The README, current application documentation and Batocera standard explain
activation, stderr/writer/privacy limits, observation-only behavior and the
unverified installed-image gate. Focused pytest used newly allocated owned
`--basetemp` directories, not historical pytest cleanup. No build, native or
remote smoke, full suite, lint/type/format checks or all-files hooks ran.
Shared checks/review remain with the coordinator. Both-selection native
acceptance stays unchecked and blocked by the authority/input named above.

### 2026-12-04 07:09 UTC

Corrected the coordinator's finding that finite byte caps did not prevent a
full inherited stderr pipe from blocking project-event write/flush. Each event
now reopens the borrowed pipe/FIFO through Linux `/proc/self/fd` with
`O_NONBLOCK|O_CLOEXEC`, makes one atomic write of at most512 bytes, and closes
that independent descriptor. It never changes the inherited open file
description, flushes the borrowed stream, polls for readiness, starts another
reader/thread/service, or retries a failed event. Full or broken pipes,
unavailable reopening and unsupported memory/file/device/socket sinks disable
optional events. Ordinary actionable errors retain their existing behavior.
Strict policy resolution, immutable policy, schema/privacy caps and actual
exec/environment propagation remain unchanged.

Added a deterministic maintained-fixture regression around the real
DuckStation wrapper and its stock exec consumer. An empty pipe is filled to
its kernel-reported capacity before the child starts, and nobody reads it
until the child exits. Debug off and on both reach the normal stock consumer
within the same3-second test limit. Parent and exec-consumer `F_GETFL` values
remain unchanged and blocking; full-pipe bytes remain exactly the original
filler. The available-pipe controls emit bounded safe events only with debug
on. Existing policy tests now use actual pipe sinks, including broken-pipe
handling; unsupported sinks remain untouched. Startup refusal checks use the
real CLI and captured pipe, retaining the same actionable identity error in
both modes rather than relying on a memory-stream fallback.

After the final executable edits, this exact focused command passed:

```sh
uv run --frozen --no-sync pytest -q tests/unit/runtime/test_project_debug.py tests/unit/runtime/test_labwc_session.py tests/integration/local/test_runtime_startup.py tests/integration/local/test_runtime_boundaries.py tests/integration/local/test_runtime_state_contracts.py tests/integration/local/test_duckstation_wrapper.py tests/integration/local/test_xenia_wrapper.py tests/integration/local/test_xenia_install.py --basetemp="$(mktemp -d /tmp/gow-ticket03-sink-tests-XXXXXX)"
```

Result:328 passed in13.77seconds. This retains the earlier125-pass wrapper
finding and additionally verifies the corrected sink and all selected local
startup, loader, privilege-drop, DuckStation and Wine callers. The README,
application and Batocera documentation now describe nonblocking pipe-only observation and
unsupported-sink limitations. No build, remote action, deployment, publication,
restart, Git effect, full suite, formatter, lint/type check or all-files hook
ran in this corrective tranche.

Acceptance remains partial. Coordinator all-files/static checks and review are
pending; fresh affected startup/wrapper/input smoke with debug off and on on
both retained selections still requires scoped authority and compatible
intended installed code. Local pipe/child fixtures do not establish native
rendering or input equivalence. Resume with those unchanged shared and native
gates, not a repeated local baseline or a deadline increase.

### 2026-12-04 07:20 UTC

Confirmed and corrected lost debug events after privilege drop. A maintained
executable fixture creates a root-owned0600 pipe, drops real/effective/saved
UID/GID to1000 with no supplementary groups or permitted/effective/ambient
capabilities, then enters the actual DuckStation wrapper and its exec consumer.
Reopening inherited stderr returns `EACCES`. The initial regression command
failed only the two available-pipe/debug-on cases:2 failed,6 passed in1.26seconds.
The wrapper still executed correctly, but emitted no events. Direct inheritance
and a stock-shaped `subprocess.Popen` route both failed; the latter independently
proved that stock's default `close_fds` discards an extra pre-opened descriptor.
The separate first fixture attempt stopped before application execution because
the dropped UID could not traverse the host's private interpreter path. Using
the resolved interpreter and copying the real wrapper's small stdlib-only import
closure into the owned temporary fixture corrected that fixture prerequisite.

The replacement writer puts one bounded event into a fresh
`O_NONBLOCK|O_CLOEXEC` pipe and calls `os.splice` into the borrowed stderr FIFO
with `SPLICE_F_NONBLOCK`. Both private descriptors close synchronously before
return. No stderr reopening, environment-selected FD, retained foreign writer,
permission/shared-flag change, root helper, service, thread or competing reader
is introduced. Unsupported, full or broken sinks disable optional events with
no blocking fallback or retry. Strict policy, allowlists/privacy, writer caps,
ordinary errors and all existing launcher/renderer/input/deadline policy remain
unchanged.

The [Linux splice manual](https://man7.org/linux/man-pages/man2/splice.2.html)
limits `SPLICE_F_NONBLOCK`'s I/O guarantee to pipe operations; therefore both
ends are pipes, never a file/device/socket fallback. The
[Linux6.12 implementation](https://github.com/torvalds/linux/blob/v6.12/fs/splice.c#L1745)
checks both pipe capacities under their locks and moves the complete single
source buffer or returns `EAGAIN`. A fresh pipe receives just one event of at
most512 bytes, so it contains one buffer, not a multi-buffer partial-transfer
case. [Python's interface](https://docs.python.org/3/library/os.html#os.splice)
exposes the per-call flag without changing inherited `F_GETFL`.

The actual privilege-drop regression now covers debug off/on, available/full
unread pipes and direct/stock-shaped launch routes. Both modes reach the same
exec consumer within the same3-second limit. It checks complete bounded JSON
events only when on with available capacity, exact original filler when full,
unchanged pipe owner/mode/identity and blocking flags, unchanged media arguments,
no regained privilege and no extra descriptors surviving exec. Additional
real-pipe tests distinguish a partially drained page from one freed buffer slot:
no partial line escapes, and a freed slot admits one complete event. An
unavailable-splice control proves single-attempt disablement, no blocking
fallback and no private-descriptor leak.

The red command selected only this boundary:

```sh
uv run --frozen --no-sync pytest -q tests/integration/local/test_duckstation_wrapper.py -k root_owned_stderr --basetemp="$(mktemp -d /tmp/gow-ticket03-drop-red-XXXXXX)"
```

After final executable edits, including full credential/capability assertions,
this affected-caller command passed339 tests in15.05seconds:

```sh
uv run --frozen --no-sync pytest -q tests/unit/runtime/test_project_debug.py tests/unit/runtime/test_labwc_session.py tests/integration/local/test_runtime_startup.py tests/integration/local/test_runtime_boundaries.py tests/integration/local/test_runtime_state_contracts.py tests/integration/local/test_duckstation_wrapper.py tests/integration/local/test_xenia_wrapper.py tests/integration/local/test_xenia_install.py --basetemp="$(mktemp -d /tmp/gow-ticket03-privilege-final-XXXXXX)"
```

An earlier run before the added full-credential assertions also passed339 tests
in15.05seconds. README activation, current application state and the Batocera
standard now describe inherited-channel splice and its limits. No Docker
mutation, native/big test, build, remote operation, publication, deployment,
restart, Git effect, full suite, formatter, lint/type check or all-files hook ran.
All created privileged fixture state was temporary and owned by the fixture.

Acceptance stays partial. Coordinator static/all-files checks and final review
remain pending. Fresh scoped target authority and compatible intended installed
code are still required for affected debug-off/on startup/wrapper/input smoke on
both retained selections. These local root/pipe/child fixtures settle the
privilege boundary, not installed native rendering/input equivalence. Resume
with those shared and native gates without rerunning the historical baseline.

### 2026-12-04 08:37 UTC

Corrected the existing direct startup refusal test to request `pytest.MonkeyPatch`
and set `GOW_DEBUG=0` before `startup.main()`. The fixture restores the prior
environment automatically, including when the flag was absent, and keeps an
inherited malformed flag from changing the PID1 refusal being tested. No
production code or additional behavior tests changed.

After the final test edit, the entire affected startup testfile passed once:

```sh
uv run --frozen --no-sync pytest -q tests/integration/local/test_runtime_startup.py --basetemp="$(mktemp -d /tmp/g03-iso-XXXXXX)"
```

Result:7 passed in0.54seconds. The command allocated a fresh short owned
temporary directory. No static checks, formatters, all-files hooks or native
smoke ran in this correction. Status remains In progress; coordinator shared
static/all-files gates and final review remain pending. Both-selection native
acceptance remains unchecked and requires the unchanged scoped authority and
compatible intended installed code. Resume with those shared and native gates.

### 2026-12-04 09:18 UTC

Corrected the observed ticket03 Ruff findings without suppressions. Startup
admission now has one cohesive helper, retaining identity-stage refusal labels
and the same guard order and messages. NVIDIA external-platform selector
generation has its own helper without changing driver inputs, environment
selection or failure behavior. DuckStation validates discovered visual IDs in
a helper and retains the `invalid-visual` refusal reason. The wrapper and both
controlled-discovery fixtures now use the defining `duckstation_visual` module,
not an implicit wrapper re-export. Actual stock exec and ordinary diagnostics
remain unchanged.

Optional namespace metadata uses `Path.stat()` under `suppress(OSError)`.
Structured fixture stdout uses explicit write/newline/flush, preserving the
pre-exec report before the stock consumer's report. Descriptor inventories use
`Path.iterdir()` and retain sorted descriptor-name strings, including transient
directory-enumeration descriptors. Boolean pytest inputs are keyword-only.
The already hook-formatted unit test remains formatted.

After the final executable edits, this affected command passed341 tests with
no skips in15.63seconds:

```sh
uv run --frozen --no-sync pytest -q tests/unit/runtime/test_project_debug.py tests/unit/runtime/test_labwc_session.py tests/integration/local/test_runtime_startup.py tests/integration/local/test_runtime_boundaries.py tests/integration/local/test_runtime_state_contracts.py tests/integration/local/test_duckstation_wrapper.py tests/integration/local/test_xenia_wrapper.py tests/integration/local/test_xenia_install.py tests/integration/local/test_emulator_media.py::test_actual_wrapper_refusal_reaches_startup_diagnostic --basetemp="$(mktemp -d /tmp/g03-static-finish-XXXXXX)"
```

This includes all eight actual root-owned-pipe credential-drop combinations:
debug off/on, available/full unread pipe and direct/stock-shaped launch. The
assertions retain denied stderr reopening, UID/GID1000 with no supplementary
groups or permitted/effective/ambient capabilities, unchanged pipe identity,
mode and flags, complete bounded optional events, exact full-pipe filler,
unchanged media arguments and descriptor inventory through stock exec. The
stock-shaped route retains ordinary `close_fds` behavior. The four ordinary
unread-pipe controls and affected startup/environment/DuckStation tests also
passed. These are local process fixtures, not installed native proof.

Narrow `uv run --frozen --no-sync ruff check` passed for the seven runtime
owners `startup.py`, `session_environment.py`, `duckstation_wrapper.py`,
`project_debug.py`, `runtime.py`, `labwc_session.py` and `xenia_wrapper.py`;
both selected unit files and all six selected local testfiles; every Python
fixture in `runtime_executable_fixtures` and `xenia_executable_fixtures`; and
`emulator_media_helpers/wrapper_refusal.py`. Narrow `ruff format --check`
passed for all ten edited Python files and all four Xenia executable fixtures.
No formatter rewrites, full-suite run, type gate or all-files hook ran in this
correction. The coordinator owns the integrated type/hooks gate and final
review. No build, Docker, SSH, registry, publication, deployment, restart or
Git action occurred.

Status remains In progress and native acceptance stays unchecked. Resume with
the coordinator's integrated static/all-files checks, then obtain the unchanged
scoped target authority and compatible intended installed code for fresh
affected off/on startup/wrapper/input smoke on both retained selections.

### 2026-12-04 09:27 UTC

Coordinator integration is clean: final341 affected local tests passed, including all8 real root-owned-pipe privilege-drop/full-pipe/stock-close_fds combinations. All configured all-files hooks and explicit touched-file Ruff/check-format, Prettier and secrets passed; complete temporary output is `/tmp/ig-static-jfd34jke/hooks-final.log`. Final read-only correctness/security/maintainability review found no evidenced source blocker and explicitly did not waive native acceptance.

Status is Blocked, not Done: both-selection intended-image off/on smoke remains unrun. Fresh compatible installed code, admitted build capacity and scoped target/resource authority are required. No native session, deployment, restart or publication occurred. Ticket05 still lacks the verified prerequisite outcome despite the locally available debug interface.

### 2026-12-06 02:56 UTC

The user confirms smoke-test setup/execution is permitted and asks that both-release checks run. Permission is no longer the blocker. The coordinator first reclaims eligible unused-image space and prepares real compatible images through the existing build/delivery owners, then assigns a fresh worker the native off/on proof. Do not rerun already passed local suites merely to recover confidence or replace packaged acceptance with individual source overrides.

### 2026-12-06 03:29 UTC

The host caller now exposes the existing strict startup policy without a second
grammar. `NativeConfig(debug="0"|"1")` is keyword-only and defaults to off
without reading ambient environment. `configured_native`, the existing native
CLI and public session preparation validate the resolved `GOW_DEBUG` snapshot
before Docker, SSH, evidence allocation or guest launch. The coordinator sends
exactly one selected value through the ordinary runner environment. Its existing
effective-environment admission rejects absent, opposite or duplicate policy
before input.

The maintained Wolf pytest adapter accepts `--native-debug 0|1` and repeatable
`--native-case-selection CASE=RECORD`. Explicit debug overrides selected-file
and exported settings. Saved records are parsed before preparation and attached
to the session configuration before guest cases start. The existing strict
reader and consuming-image replay validation remain authoritative. README
activation instructions and the testing guide describe the configuration and
the reusable frontend, receiver, DuckStation OpenGL/Vulkan and selected-Xenia
smoke command. This is not ticket05's default-on selector migration.

After the final executable edits,49 selected behavior/caller tests passed in
2.18seconds. Coverage includes malformed policy before effects at the direct
configuration and current CLI/session boundaries, absent/0/1 selected-file
configuration, independent effective-environment refusal before input, and
debug-off/on frontend success, isolation refusal and exhausted-scenario
deadline behavior for both stock contracts. The paired cases retain identical
effects, outcome, cleanup, request sequence and modeled elapsed time. Existing
`NativeSession` exact-record replay now passes with both debug values across
frontend and two emulator cases, retaining the selected media and owned cleanup.
The selected ordinary frontend/receiver and DuckStation callers also pass.

The first focused run had45 passes and four fixture failures. The fixture
changed the copied dictionary returned by `record` without replacing it in the
response, so missing/duplicate environment controls did not reach admission.
Replacing the copied response entries corrected the fixture. One Ruff
line-length finding and one optional pytest-result type were corrected without
suppressions. Final narrow Ruff lint and check-format passed over the seven
affected Python files. LSP reports no errors for the Wolf adapter. Explicit
collection admitted all five documented smoke nodes in0.01seconds without
reading the deliberately nonexistent selection record or contacting Wolf.

The explicit root dotenv snapshot lacks native build/root/render/media/observer
inputs beyond SSH configuration. Existing local captured target configuration
and four strict saved-selection records supply a bounded private handoff to
the coordinator, not fresh target admission. Current43/44 images predate this
runtime and remain excluded from new-runtime acceptance. The ticket04
absent-image capacity refusal and ticket07 local observation/capacity handoff
remain prerequisites; their reported failures were not repeated.

No Docker inspection/build, SSH, transfer, native session, configuration/service
mutation, registry or Git operation ran. The341-test runtime baseline was not
repeated. Full-source typing, integrated hooks/review and actual packaged
off/on startup/wrapper/input acceptance remain with their coordinator gates.
Status is Blocked, not Done. Next, batch any ticket05 consumer changes before
the expensive ordinary-image packaging, then perform the unchanged admitted
five-case smoke for both debug values on both releases.

### 2026-12-06 05:47 UTC

Crash recovery found the actual prior setup in `output/diagnostics/v44-labwc04/native04-checks/resolved-nonsensitive-native-settings.json`; `current113/run.py::context` identifies that source and its explicit CUDAMemory producer requirement. Fresh read-only selected-Wolf observations confirm an active managed service, the configured render node, a real generic user profile and1000/1000 run defaults. Both recovered ROM/BIOS roots exist as directories; no private media was enumerated/read. The four PSX/Canary inputs in `local://03-native-debug-resource-inputs.json` exist as private owner-only schema1 records. `saved_selection_candidates` is keyed by release and then family, not a path list. Actual app-principal access, consuming identities and negotiated producer facts still require native preflight.

Private fresh configuration/template facts and explicit reuse limits are in `local://native-crash-recovery-resource-facts-v2.json`; root observations are in `local://native-recovered-root-observations.json`. Do not reuse the historical output override or old image/run binding. The beta template's profile differs from the generic SDK user profile; bind each operation to its actual intended role rather than substituting API app IDs for TOML identities. No image/configuration/service/session/home/media changes or native smoke ran during this setup. Resume with the intended packaged image/resource handoff, retaining the original selection files unchanged.

### 2026-12-07 04:27 UTC

The exact packaged v44 debug-off frontend started with `GOW_DEBUG=0` and the canonical dispatcher command, then failed before input. The remote host's init binding still allowed only the pre-dispatcher commands and refused `native-init-binding`; collection also timed out separately. The owned lobby, container, disposable state and image reservation settled. The unrelated session was not stopped. The remaining debug-off cases and all debug-on cases were not run. Both saved media records passed local admission, not consumption; no reroll or rebind occurred. Next, fix and verify the host command binding, then resume the same pinned smoke without rebuilding the guest image.

### 2026-12-07 04:35 UTC

The host init check now binds the exact dispatcher argv and manifest version to the owned canonical case and verifies live argv without weakening image, entrypoint, namespace or process ownership checks. Sixty-eight focused tests passed, including the real-process binding and delivered helper callers. Scoped Ruff lint and format passed. No live operation ran. v44 can resume on the same image. Source review found that the 43.1 guest still checks the old raw transport command in two places; the host correction alone does not qualify 43.1.

### 2026-12-07 04:44 UTC

The resumed exact v44 run exercised all five scoped cases at debug off and on. All ten failed; all owned cleanup and shared Wolf health checks passed. The frontend passed the repaired init binding before failing on missing resolution receipts. The receiver timed out waiting for the stock-context button press. Both DuckStation modes hit a definite collector allowlist mismatch for the actor receipt. Canary refused the replay record's non-owner-only parent and did not supply the independent stock `gameStop` receipt. The prior collection timeout did not recur. No replay rebinding or image rebuild ran. Fix the confirmed collection contract first, then use the retained results to separate the other failures before another smoke.

### 2026-12-07 04:53 UTC

The collector now accepts the original DuckStation actor receipt only for the matching case and release, under private-file checks and the existing 64 KiB bound. Thirty-eight focused tests and scoped Ruff lint/format passed; an earlier broader selection with incomplete observer fixtures did not pass. The retained v44 evidence also identifies two guest-side causes: replay under the root-owned `.native-control` fails the app reader's private-parent check, and the resolution child cannot import the installed package. The receiver's F9 context canary arrived but the selected button case recorded no events; the pointer route remains undiagnosed. No live rerun ran.

### 2026-12-07 04:58 UTC

The unchanged replay record is now seeded into a pinned app-owned private directory and consumed from there without relaxing the strict reader or root-owned controls. The resolution subprocess uses the fixed installed adapter; a staged child imported it from an unrelated working directory with an empty environment. Forty-eight focused cases and scoped Ruff lint/format passed. No image or Wolf effects ran. Before packaging, fix the independently confirmed legacy transport command check so it can use the canonical dispatcher.

### 2026-12-07 05:06 UTC

The legacy guest opens diagnostic control for the exact canonical receiver/transport dispatcher and still checks the owned, live transport process after exec. Scoped Ruff lint and format passed. Seventeen behavioral cases passed before their outer runner timed out; the remaining real-exec case passed separately. No guest image was built.

Fresh read-only Wolf storage readback found 73,768,251,392 bytes available on the shared Docker store, daemon temporary and owned-state device. The prior v44 and 43.1 archive upper bounds were 17,506,478,592 and 18,214,723,072 bytes. At those envelopes, four times the archive bound plus the 4 GiB reserve alone would use at least 74,320,881,664 and 77,153,859,584 bytes, before metadata or state charges. These are conservative admission comparisons, not final projections for unbuilt images. No second upload, retirement or restart ran. The resident v44 remains a ticket04 input. Next, establish capacity for exact ordinary builds and their serial delivery; do not weaken admission or repeat the ten known failed cases on the old image.

### 2026-12-07 06:13 UTC

After the operator freed space, pinned Wolf storage showed 259.30 GB available against 88.08 GB required for the repaired ordinary v44 build. The maintained project-only build completed in 89.77 seconds, reusing the five stock/dependency/compiler layers and changing only the project layer. The new exact build is `a3749242535143b48faf8ee1ac60b0d6`. An installed networkless smoke on stock Python 3.14.5 verified the dispatcher, the resolution adapter refusal and debug-off/on event behavior, not live input or frontend acceptance. No Wolf write ran. Next, deliver the exact image once and exercise the focused live startup/input paths before expanding the matrix.

### 2026-12-07 06:20 UTC

The exact repaired v44 uploaded in 5 minutes 29 seconds, with all three exits zero, owned cleanup complete and independently verified full Config and six ordered layers. The focused two-case command refused locally before allocating resources because its 1,020-second outer budget was below the computed 1,935-second minimum. Neither case launched. Resume using the already resident image and a 2,000-second outer budget, with unchanged case deadlines.

### 2026-12-07 06:22 UTC

The corrected-budget invocation refused locally at `resolve-native-settings`: it passed dotenv quote characters in the exact authorization arguments. There was no SSH connection or allocation. Resume the same two-case smoke with exact target/root values; do not change the settings, image or effect scope.

### 2026-12-07 06:28 UTC

Both debug-off cases ran on the repaired resident v44 through disposable Wolf lobbies. Automated frontend and resolution checks passed, but the ready capture showed “Loading theme” rather than the menu; the later return capture showed the menu. The selected receiver recorded the F9 context canary, then no stock button events. The run exited 1, so debug-on was not run. Both owned lobbies, containers, state directories and the reservation settled. Twenty-six independent health checks observed the same Wolf process epoch and healthy Wolf/Pulse. No upload, restart or TOML change ran. Diagnose readiness capture and the pointer route before another attempt.

Read-only diagnosis found the early v44 image was the same initialization frame the archived run retained; that run reviewed the later returned menu. The current manifest instead requires a menu at the earlier checkpoint. Move the required ready capture after resolution preparation and before input, still requiring independent review. The receiver's old combined run captured real stock pointer reset motion before its passing button case; the isolated leaf skips that earlier action. That difference is not proof of cause because neither the stock menu key nor final button was observed. Do not change the pointer route on that evidence alone.

### 2026-12-07 07:02 UTC

The isolated stock-context pointer case still fails. In the retained v44
debug-off run on `6b3d75f0b7f7`, the first owned context delivered F9 down/up.
The stock action table binds Guide+B to `KEY_MENU`. The receiver got as far
as its original three-second button-press wait, so the fixed-pad edge and
sync requests returned. That is writer-side completion, not an independent
evdev sample. The first unobserved boundary is the fixed pad's kernel frame
for `BTN_MODE` plus `BTN_SOUTH`; the run also lacks a matching `KEY_MENU` on
the evmapy node, `BTN_LEFT` on the same final node, and pointer targeting at
the edge. Keyboard focus and the final node's mouse classification cannot
establish any of those facts. The earlier combined pass had real stock reset
motion before the button case. That establishes a difference in setup, not
the cause. No reset, shortcut, or production input change is justified.

The existing `stock-state` request can read live stock context and mappings
from the pinned daemon without emitting input. The existing transport tap
opens pinned read-only evdev nodes and detects `SYN_DROPPED`, but its
eight-phase recipe requires the default `menu=SPACE` context and drives its
own input. The emulator `stock-chord` transaction also emits its own chord
and requires a pinned emulator. Neither can observe the isolated `menu=BTN_LEFT`
cycle unchanged. The failed run's host report contains no transport sample
for this leaf. The coordinator did not admit a fresh coherent Wolf snapshot
or equivalent trace while original SSH reference visibility remains unresolved.

The v44 source still pins the frontend candidate before resolution preparation
and captures `frontend-ready.png` after preparation, before the keyboard
baseline, input or either NoCore launch. The recorded focused result was
19 observer tests in 7.81 seconds and 13 caller tests in 0.55 seconds, plus
scoped Ruff lint and format. Those checks were not repeated. Direct inspection
of the older run's later, still pre-input keyboard-baseline frame shows the
actual EmulationStation system carousel, not “Loading theme.” That frame was
taken after the keyboard setup checks and is not the required ready capture.
It supports the ordering change but cannot qualify the new checkpoint or
replace its packaged visual review.

Packaged progress is unchanged. The earlier v44 `d94b7d510cb8` off/on pair
failed all five cases in both modes with owned cleanup; the receiver hit the
same timeout in both. The later `6b3d75f0b7f7` debug-off run passed automated
frontend checks but not the ready-image review, and its receiver failed.
Debug-on and the wrapper cases were not run on that image. The networkless
v44 startup-refusal comparison covers installed event gating only. No
intended 43.1 packaged off/on session pair has run. Earlier stock releases
and local fixtures do not substitute for either pair. No source edits,
tests, image effects or live operations ran in this tranche.

Next, once the coordinator admits the owned stage, use the maintained
foreground runner for only `receivers/stock_context_pointer_button` on the
exact resident v44 image with debug off. Arm non-grabbing reads of the
pinned pad, evmapy and same final nodes before the unchanged chord. Retain
only the allowlisted input frames, coverage or read loss, live menu mapping,
and owned X11 pointer target around the existing warp and edge. Keep the
original press/release, hold, no-key-leak and deadline assertions. Read the
first missing boundary only with complete coverage of the preceding one.
If the final button arrives but the receiver does not, establish compositor
pointer targeting before proposing a case-owned change. Complete packaged
off/on proof only after the focused cause is resolved and the coordinator
admits the intended ordinary images.

### 2026-12-07 07:08 UTC

Read-only local admission found blockers before staging or session allocation. Docker
inspection confirms the exact repaired six-layer v44 `6b3d75f0b7f7…`, build
`a3749242535143b48faf8ee1ac60b0d6`, and the older ordinary `f58012b517ef…`
are both present. The running local Wolf uses the expected API revision. The
socket answered successfully for sessions, lobbies, apps and profiles, with
one `user` profile and no sessions or lobbies at the sample. `/dev/uinput` is
a character device readable/writable by root and mapped into Wolf. Neither
exact image residency nor a missing host uinput device is the blocker.

The live service selects `WOLF_RENDER_NODE=software`, `WOLF_USE_ZERO_COPY=FALSE`
and llvmpipe. Its logs select x264 and x265. The
[pinned Wolf loader](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/state/configTOML.cpp)
selects system-memory `video/x-raw` for this configuration. That is the
configured producer contract, not a live caps negotiation. Local DRM has only
the bochs `card0`, with no render node, `/dev/nvidiactl` or Wolf driver bind.
The maintained `preflight` requires a real render character device, and the
ordinary v44 `prepare_native_environment` requires injected NVIDIA GLX/EGL,
`/dev/nvidiactl` and the matching DRM pair before LabWC. There is also a
separate state-root contract: the local runner requires a fresh isolated
`/tmp/gow-native-*` root, but this Wolf's actual writable state bind is
`/etc/wolf`; session preflight requires the authorized root itself to be that
bind. The local ticket06 system pass exercised neither prerequisite. Do not
pass `card0` or `software` as a substitute, bypass startup, or repoint the
shared state to get a retry.

An ordinary build is not the first route to causal evidence. The retained
project layer of the exact Wolf image already includes the root
`suite-pad.json` node and creator receipt and `shortcut-ordinary.json`, which
binds the evmapy generation and the SAME final node to their creators and
kernel identities. Reuse the foreground `provider-observe` ownership pattern
for a new fixed host-side observer alongside the packaged runner, not the
renderer-specific action itself. Admit only the new case's original state pin,
owner label, full image/container ID, init start/pidfd and private namespaces.
Through that pinned container root, independently open only the three
published, revalidated evdev nodes read-only, nonblocking and without grabs.
Arm before the original Guide+B cycle. Keep only allowlisted pad, `KEY_MENU`
and `BTN_LEFT` frames including `SYN_REPORT`, with sequence, bounded coverage
and explicit late-open, drop or withdrawal facts. Do not borrow any writer
description, create an input node or gate the chord on observer readiness.

The already-installed `native_keyboard details` command queries the private
stock `GetDetails`. Use that fixed read against the same live final creator
to distinguish `menu=BTN_LEFT` from a persisted context alone. For the X11
hop, a fixed host query client can connect to the admitted case's pathname
X11 socket through its pinned root, authenticate the LabWC listener with
`SO_PEERCRED`, join the owned receiver window to its pinned client PID via
XRes if available, and bracket the kernel edge with bounded `QueryPointer`
samples. Neither keyboard focus nor a pointer sample taken after withdrawal
proves the target at the edge.
If the client, target identity or coverage cannot be admitted, report the hop
unobserved. The current host action set does not yet implement this observer;
the inspected interfaces make it a concrete no-override, no-upload route, not
a completed trace.

No case, source edit, test, build, remote operation or cleanup ran. No new
allocation requires settlement and the original SSH disposition is unchanged.
The coordinator must separately admit a fresh packaged allocation, with a
new private evidence history and the original cleanup/non-use guards, before
implementing or running this observer on Wolf. Keep the original chord, hold,
release, no-key-leak and deadlines unchanged. Only if no authorized host
observer or development stage can cover the complete edge should one ordinary
build be considered. It would buy receiver-owned `QueryPointer` brackets at
the original warp/edge and root-owned, prearmed frame taps tied to that same
cycle, not a blind replay or a workaround for unavailable target admission.
Packaged ready-capture review and both-release debug parity remain open.

### 2026-12-07 07:25 UTC

The selected v44 receiver now retains a passive trace of the original Guide+B
cycle. The installed dispatcher selects `NativeProbe`; the first existing
fixed-pad Guide write arms the three readers in the existing root
`StockShortcutService`, before writing that edge. The readers open the
case-owned pad, evmapy output, and same final event inode read-only and
nonblocking, without grabbing. No separate arm handshake, new process, host
device access, injected input, or debug flag condition was added. Legacy and
the unselected combined/eight-phase paths do not run this observation.

Read `cases[0].pointer_observation` in the private
`receivers-transport-probe.json`. `armed` identifies each independently opened
node. `before_release` drains while Guide+B is still held, including when the
original press wait timed out. `after_action` drains after the original case
body passes or unwinds, before device teardown, with no wait for a frame.
Each reader retains only SYN_REPORT-committed `BTN_MODE`/`BTN_SOUTH`, `KEY_MENU`,
or `BTN_LEFT` as applicable, at most 64 kernel records scanned per checkpoint.
Loss, withdrawal, EOF, partial reads, the scan limit and unavailable readers
are distinct from a drained queue. Frame timestamps use the evdev default
clock; open/read timestamps are monotonic and are not subtractable from them.
The existing pre-canary stock `GetDetails` receipt is narrowed to the live
menu association and `BTN_LEFT` mapping; it is not a mapping query at the
edge. A missing final collection reply leaves the earlier sample and the
original case error intact.

The original warp, press/release, hold, no-key-leak checks, and deadlines still
decide behavior. A complete sample before release can locate the first
missing kernel hop without consulting the writer acknowledgment. A timely
final `BTN_LEFT` with no receiver click puts the remaining fault downstream of
that node; it does not prove where LabWC or Xwayland sent the button. No
`XQueryPointer` round trip was added because the existing Xlib connection
does not expose a per-query deadline. Keyboard focus and post-cleanup pixels
do not fill that gap. Do not change pointer preparation from this evidence
alone.

The final focused tests passed: 13 in 12.51 seconds. They exercised the
credentialed service with three separate modeled evdev pipe readers and exact
press/release frames, the unchanged eight-phase completion, drop/withdrawal
and stream limits, selected receiver failure/publication, legacy click
assertions, and host retention of the private failed report. Ruff lint and
format checks passed for all nine touched Python files. An earlier root
fixture failed cleanup because its modeled pad identity still described a
regular file after emulating an event node; the fixture now pins the modeled
identity. An earlier targeted batch including the unrelated full-gate host
control hit its outer timeout and is not a passing check. No build, Docker,
SSH, live service, or live input action ran in this tranche.

Under the coordinator's build and native leases, reuse the verified v44 base,
dependencies and existing compatible compiled exports. Package this source
as the ordinary project layer (no diagnostic image or bind override):

```sh
uv run --frozen --no-sync batocera-gow-build \
  --working-tree --profile batocera-v44-v3 \
  --builder-image "$BUILDER_IMAGE_ID" \
  --windows-support "$WINDOWS_EXPORT" --parent-support "$PARENT_EXPORT"
```

Select the resulting exact retained manifest as `V44_BUILD_MANIFEST`. With
fresh authorized target/root and a new private evidence directory, run only
the original selected case. The maintained runner may reuse or deliver the
exact image under its existing admission:

```sh
uv run --frozen --no-sync batocera-gow-native run \
  receivers/stock_context_pointer_button --mode packaged --debug off \
  --image-profile batocera-v44-v3 --build-manifest "$V44_BUILD_MANIFEST" \
  --target ssh --env-file "$NATIVE_ENV_FILE" --ssh-target "$WOLF_SSH_TARGET" \
  --host-root "$WOLF_HOST_ROOT" --authorize-native \
  --native-authorized-target "$WOLF_SSH_TARGET" \
  --native-authorized-root "$WOLF_HOST_ROOT" \
  --output "$NEW_PRIVATE_EVIDENCE_ROOT" --invocation-seconds 2000
```

Keep the original SSH run untouched. Inspect the retained press window before
choosing any corrective experiment. Review the actual packaged
`frontend-ready.png` in the separately scoped frontend case. That review and
both-release fresh debug-off/on parity remain open.

### 2026-12-07 07:28 UTC

The ordinary v44 build completed in 79.97 seconds. Build
`24ef643790b24fbdbba16ee1ba364ce1`, image `sha256:c19b335ac1fa31c33f0051c5bd199f8f74e2067850c97d0bec09914e369484d7`,
reused the same first five stock/dependency/compiler layer identities and
changed only the project layer. The maintained build passed preservation and
promoted the selected image; output retention remained deferred.

The first foreground invocation refused at `allocate-private-context` before
contacting Wolf. The shell had put its stdout log inside the evidence root, so
the private evidence admission correctly refused the foreign file. The
corrected launch uses a fresh private evidence directory with shell output
beside it. It selects only the original pointer-button case with debug off.
No earlier failed case or ready-menu checkpoint gains acceptance from the build.

### 2026-12-07 07:36 UTC

The corrected output path passed evidence admission but preparation refused
because the inherited resident-only byte allowance was 1 byte and the new
archive upper bound was 17,506,497,024 bytes. No case or transfer began. The
admitted invocation selected the existing 18 GiB transfer allowance explicitly;
the actual capacity, hard ceilings and stage deadlines remained unchanged.

The maintained workflow delivered the image, verified its exact configuration
and six ordered layers, and ran only the packaged pointer-button case with debug
off. The transfer pipeline completed in 352.70 seconds. The case failed again
at the original three-second X11 button-press wait, with no receiver events.
This time all three independently pinned evdev readers were armed before input
and drained without loss. Before release they recorded the pad's `BTN_MODE`
and `BTN_SOUTH`, evmapy's `KEY_MENU`, and same-final `BTN_LEFT` in that order.
The final press followed the pad frame by 2.693 ms in the common evdev clock.
All three releases were also retained. The original case and diagnostics
remain failed. Owned lobby, container, disposable state and transfer resources
settled. No restart or catalogue change was needed.

The failure is downstream of the final event node, not a missing Guide+B
mapping. The trace cannot locate the X11 pointer or which compositor/Xwayland
target received it. The earlier combined pass had a real stock pointer reset
before the click. Next, test whether the isolated v44 case needs that same
stock motion precondition. Do not send the button by another route.

### 2026-12-07 07:45 UTC

The direct stock reset is not admitted. The pinned [v44 CLI][pointer-reset-cli]
calls `ResetMousePosition`; the [stock bus policy][pointer-reset-policy]
permits root, and our [private bus](../../../../../src/batocera_gow/runtime/labwc_session.py)
adds only `SetContext` and `SetDefaultContext` for the app. The
[stock reset implementation][pointer-reset-stock] moves the final device
and also clicks if the daemon has `WAYLAND_DISPLAY`. Our stock daemon starts
without that variable, but the approved app route still cannot call reset.
The root stock-send helper belongs to the separate eight-phase diagnostic.
This change adds no grant, privileged operation, exit action or reset.

Readback of the original failure confirms complete passive coverage of the pad,
`KEY_MENU` and the same final `BTN_LEFT` down/up, with no X11 events. The
retained v44 combined pass shows the real stock movement to `(0, 0)` before
its exit chord, then one button 1 down/up with a 365 ms X11 hold in the shared
button case. That pass does not isolate movement as the cause.

Only the isolated native pointer-button case now records
`cases[0].pointer_observation.x11_after_warp`. After the original `XWarpPointer`
and sync, it spends part of the original 50 ms drain budget on one
`QueryPointer` against the root window. The bounded local connection reuses
the exact authenticated LabWC listener address and checks its peer against
the original pinned connection. A positive result requires the root's
reported child to be the receiver's own window. No event, focus flag or
coordinate is accepted as a proxy; any motion caused by the warp remains
drain noise, not stock motion evidence. A foreign, unknown or unavailable
target stops before Guide+B. A positive result allows the original chord,
passive three-node sampling and exact press, release, hold and no-leak checks,
with their original deadlines. Legacy and combined paths keep their existing
behavior. The sample is Xwayland's logical target after the warp, not an
observation of LabWC's seat at the button edge.

The selected receiver regression failed before the change because there was
no target receipt or refusal. After the final source edit, 18 focused tests
passed in 7.77 seconds. On a private Xvfb, the actual protocol distinguished
the focused receiver from a covering window without changing keyboard focus.
Stopping that same pinned X server made the query time out, rather than
returning an owned target. The selected-case controls kept the original press
failure and frame evidence when the target was owned, and sent no Guide+B
when it was foreign, unknown or timed out. The shared click/exit assertion,
frame reader, managed receiver and host failure-report callers also passed.
Ruff lint and format checks passed for the six changed Python files.

No Docker, build, SSH or live Wolf action ran. Under the coordinator's leases,
use the project-only v44 build and the single debug-off `receivers/stock_context_pointer_button`
packaged command above. Use the new exact manifest, a fresh private evidence
root with shell output beside it, and the existing 2,000-second invocation
envelope. If delivery is needed, explicitly select `--image-byte-limit 19327352832`
instead of inheriting the resident-only allowance; capacity admission still
applies. Check `x11_after_warp.status` alongside the original outcome and frame
coverage. A foreign or root target is a pre-input finding, not a click run.
An owned target followed by the same failure narrows the problem but does not
prove LabWC seat focus or justify alternate injection. A click pass would not
prove that stock movement was needed because no reset was added. Keep this
ticket in progress pending live proof and the remaining acceptance gates.

[pointer-reset-cli]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/utils/hotkeygen/hotkeygen/hotkeygen.py
[pointer-reset-policy]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/utils/hotkeygen/resources/dbus/hotkeygen.conf
[pointer-reset-stock]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/utils/hotkeygen/hotkeygen/utils.py

### 2026-12-07 07:57 UTC

The normal v44 project-only build completed in 82.02 seconds, with the verified
stock base and existing dependency/compiler layers. Exact build
`3922fe999474452397098cece9c8df6a` loaded on Wolf with matching configuration
and ordered layers. The transfer pipeline finished in 338.88 seconds.

`frontend/full` passed its automated checks and cleanup with debug off. Direct
inspection of the actual post-resolution, pre-input ready image showed the
EmulationStation system carousel with Atari 2600 selected, not the loading
screen. Canonical visual review returned exit 2 with a `NativeError` and no
accepted child report. The captured frame was visually inspected, but retained
review and full frontend qualification remain incomplete.

The receiver's pre-input X11 query identified the owned receiver window. Its
three pinned taps again drained complete Guide+B, `KEY_MENU` and same-final
`BTN_LEFT` press and release frames, but the receiver recorded zero events and
its own press wait timed out. The outer case also retained an independent
interruption: Wolf/Pulse health validation raised `AudioObservationError:
Audio observation is not an array`. That does not explain the missing X11
event. Both cases and the transfer report settled their owned resources.
No service restart, TOML change, publication or original SSH cleanup ran.

The next discriminating input is the LabWC seat's actual target at the stock
button edge, not another X11 target sample before input. Scope that observation
to the disposable case without changing production input or adding privilege.
Local Wolf cannot run the stock NVIDIA path, and remote development stage
settlement remains blocked. The prior passes cannot qualify this image's
wrappers or establish debug parity on either selection.

### 2026-12-07 16:47 UTC

The maintained `transport/lifecycle` combined control passed on the same
resident v44 image and debug-off setting as the failed isolated click. It
recorded stock reset motion before the exit keys, then exactly one X11 button
1 press and release held for 368 ms. Diagnostics and owned cleanup passed.
No build, transfer, restart or catalogue change ran.

The [source and run comparison](../research/v44-pointer-case-order.md) shows
that `main` also skips the reset body when given the isolated selector. The
old combined pass and the new isolated failure are therefore not a before/after
test of the debug implementation. Separate real pointer preparation from the
earlier case's other effects before choosing a fix. Do not mark the isolated
case passed from this combined result.

### 2026-12-07 17:04 UTC

The isolated v44 pointer case now replaces its X11 warp with motion on the
case's existing private LabWC Wayland socket. It authenticates the listener
against the same compositor pin as the receiver and requires the advertised
virtual pointer manager. It sends two interior absolute motions and frames,
then destroys the temporary pointer. There is no click or scroll request,
stock reset, earlier exit assertion, privilege change or new service.

Within the original 50 ms preparation window, the receiver requires a
non-synthetic motion event at the intended final position and an X11 target
query identifying its own window. A Wayland sync alone does not pass. The
unchanged Guide+B is the only click source; its press, hold, release,
no-leak and deadline checks stay in the shared assertion. Legacy and
combined cases keep their existing setup.

Read `cases[0].pointer_observation.preparation` and `x11_after_motion` in
`receivers-transport-probe.json`. The existing context, pad, shortcut and
same-final-device evidence remains private and available with debug off.
A refusal before the chord leaves the taps unarmed. If preparation succeeds
but the receiver still times out, retain the original case error and three
kernel hops. Preparation motion does not prove where the later button went.

The selected regression failed before implementation because the report
lacked a preparation receipt. After the last executable edit, 28 selected
tests passed in 11.07 seconds with no skips. The selected public case used
a real private AF_UNIX connection with a protocol fixture and separate X11
and controller observations. The fixture checked exact motion-only requests
and pre-input refusal for a missing manager, wrong peer, missing sync, motion
at the wrong position or an unexpected button. The selected checks also
covered real private Xvfb pointer targeting and its timeout, receiver
management, bounded passive frames, and host retention of the failed report.
They did not run the stock compositor-and-controller path together.

Scoped Ruff lint and check-format passed for all six changed Python files.
Scoped mypy passed; Basedpyright reported no errors on those six files, with
366 warnings and none in the new Wayland client. No Docker build, Wolf or SSH
operation, full suite or all-files hook ran.

Next, under the coordinator lease, use the [ordinary build and selected
packaged command](#2026-12-07-0725-utc) with the new exact v44 manifest, a
fresh private evidence root, debug off and the unchanged 2,000-second
invocation envelope. Use the existing explicit 18 GiB transfer allowance
only if delivery is required and admitted. Require real owned receiver
motion, the original stock click, complete evidence and owned cleanup on
that image. If preparation passes and the click does not, inspect the LabWC
button target rather than sending another click. Otherwise, after a clean
debug-off pass, run the same fresh case with debug on. The rest of the
both-release smoke, retained frontend review and final gates remain open.

### 2026-12-07 17:15 UTC

The v44 ordinary image `fdb140972d5e29b2…`, build
`e4530ab9954d43108de33fe4febd0262`, passed the fresh isolated pointer case
twice on Wolf. With debug off and on, the same receiver observed LabWC
preparation motion at `(853, 360)` and exactly one original stock button
press and release. Holds were 369 ms and 416 ms. Both passed the unchanged
behavior, diagnostics and owned cleanup checks. The debug-on run reused the
image already delivered for debug off. No catalogue edit or restart ran.

The isolated case no longer depends on the earlier exit/reset case. The
two passes do not establish LabWC's internal target at the historical failing
edge or qualify physical-controller input. Standalone frontend and retained
review, wrapper smoke on both selections and final gates remain open.

### 2026-12-07 17:31 UTC

Both standalone v44 frontend runs passed automation and cleanup and retained
the actual Atari 2600 carousel at the pre-input checkpoint. Both remained
`visual review pending`: canonical review refused the original shared health
comparison. Each run's 13 observations showed the same running Wolf epoch
and healthy Pulse queries. The stock session's lifetime also coincided with
an additional sink, source, module and route, all gone by final observation.
The retained comparator refused `Original shared service health meaningfully
changed`. Do not waive the comparison or repeat the frontend to get a
different sample; first distinguish owned endpoint lifetime from protected
shared state and retain the original observations.

The v44 debug-off DuckStation OpenGL/Vulkan and Canary cases all stopped
before guest launch. The private guest report retained `Recorded media
identity changed`; the host also reported the later missing `gameStop`
receipt. All three case resources settled. The old selections stay unchanged,
and the debug-on wrappers were not run. A new explicit matched comparison
needs current admitted private selections, not a fallback in the failed replay.

The ordinary 43.1 build `0c8e96a826384b4580b1c3071bce5236` completed, and the
maintained transfer settled on Wolf in 444.69 seconds. The debug-off receiver
passed in the two-case run; the fresh debug-on receiver then passed on the
resident image. Both observed exactly one stock click, held for 256 and 259 ms
respectively, and passed their original diagnostic and cleanup checks.

The 43.1 debug-off frontend failed separately. The private resolution report
retained `Authenticated legacy producer/output/stock agreement absent`.
Authenticated X11 geometry and stock `currentResolution` were both 1280×720;
stock `currentMode` and `refreshRate` returned `1280x720.59.86` and `59.86`,
against the 60 Hz producer declaration. The legacy frontend's debug-on run
and wrappers remain unrun. Inspect the nominal-versus-stock comparison under
the existing timing contract before another frontend attempt. All actual
sessions settled without restarting Wolf or changing its catalogue.

### 2026-12-07 18:10 UTC

Corrected two host evidence defects found by the fresh v44 Canary case. Its
guest reported both phases passed, but the host required a live-sample field
that the final Windows output snapshot does not emit. Admission now requires
exact decoded, observed, retained and snapshot byte counts, completed EOF,
a settled drain and unchanged loss checks. It still parses the original
bytes and compares the result to the guest summary. The collector also
requests and privately retains the three existing manifest-required Winebus
receipts only for the positive Canary recipe on its admitted release. No
guest, launcher, stock action, deadline or evidence requirement changed.
The earlier failed Canary case remains failed and lacks those transferred
receipts.

Before the fix, four focused controls failed at the Windows evidence
admission, host receipt request, and both release-specific remote collection
boundaries. After the last executable edit, 95 focused tests passed in
11.79 seconds. They exercised the real Canary publication method with two
local child streams, retained review and refusal of incomplete or changed
evidence, the host request and private preservation, and remote collection
from a real owned fixture directory. An earlier verification batch passed
95 and failed one unchanged legacy failure-capture test that expected a
private metadata field to be sanitized. That separate branch did not use
either corrected path and was not changed or rerun.

The maintained [remote-payload protocol check](../../../../../tests/integration/local/test_native_delivery.py#L774-L794)
also passed. An older neighboring fixture passed the complete helper source
as a single `python -c` argument and hit Linux `E2BIG` before the helper
started. The maintained path does not put the raw helper in one argument.
That older fixture was not rerun.

The [retained smoke investigation](../research/ticket03-retained-smoke-blockers.md)
records the separate blockers. The 43.1 frontend's authenticated geometry and
all three stock queries were sound; an exact comparison of the reported
59.86 against producer nominal 60 rejected the case. The pinned fullscreen
bridge always generates a fixed CVT mode from 60 Hz, even for a 120 producer.
The exact build's local libxcvt generated the 59.86 stock value from its
74.5 MHz, 1664×748 modeline. That is not a live modeline capture. Ticket 12
owns the token guard and any approved separation of producer-rate and fixed
RandR proofs. Both v44 frontends passed automation, but
every adjacent saved Pulse comparison still refused. The first hop already
differs in query-client index and sink latency, before the owned lobby's
sink, monitor, module and route appear. Tickets 15 and 16 own the comparison
and saved review. Neither refusal is eligible for a waiver or unchanged run.

The later fresh wrapper run used new input, not a rebind. Its two DuckStation
cases admitted the same prepared record but failed before stock launch with
`EACCES` on `/proc/1/ns/pid` in the app-owned source-log acquisition path;
the missing `gameStop` follows that refusal. Tickets 05 and 13 need to place
complete writer/adoption observation with an already authorized, pinned
observer, not remove the namespace check. Canary's independently observed
selection is available for replay from run `d00af59f998f4a62ae973f52642b6323`.
The four prior packaged pointer passes on their exact images are unchanged
and establish only their isolated receiver boundaries.

Next, the coordinator can run only `xenia/canary` on the same resident v44
image using the corrected host code, the maintained replay command in the
investigation and fresh off/on evidence roots. Require both Windows samples,
all three Winebus receipts, original launcher/exit, cleanup and required
visual review. Do not repeat the earlier failed scope or use the new run to
fill old evidence. No native case, media read, build, SSH, publication,
deployment or whole-project checks ran in this tranche. Status remains
In progress; no acceptance box changed.

### 2026-12-07 18:14 UTC

Matched v44 Canary runs with debug off and on reused the resident image and
the same newly observed private media selection. Both passed behavior,
diagnostics and cleanup. The unchanged installed guest supplied both complete
Windows observer streams and all three Winebus receipts, now admitted by the
corrected host consumer. Both invocations returned `visual review pending`.
Read-only validation of each original case report refused `Original shared
service health meaningfully changed`. No visual review was admitted, and
neither run is full acceptance. No rebuild, upload, restart or catalogue
change was needed.

The approved legacy output contract needs reconciliation with the pinned
bridge's fixed 60 Hz CVT input. The [open proposal](../explore.md#resolved-delivery-questions-and-retained-limits)
separates producer, stock RandR and generated timing evidence without a
refresh tolerance. The Pulse and DuckStation boundaries remain unresolved.
Ticket05 remains blocked on ticket03's incomplete acceptance and ticket04's
final gate. Do not rerun the four pointer cases or change saved reports.

### 2026-12-07 21:19 UTC

DuckStation remains blocked before stock launch. The authorized host observer
can reach the original container with host-root visibility, but nothing in
that path proves that all post-launch writers ended before teardown. The
[observer](../../../../../src/batocera_gow/host/renderer_provider_remote.py#L282-L328)
starts before creation, waits for the game actor receipt, and
[returns after the live chord bracket](../../../../../src/batocera_gow/runtime/diagnostics/renderer_provider.py#L695-L724).
It does not acquire a pre-launch task baseline or retain independent
launcher and emulator pins through source-log settlement. Moving the guest's
`task/*/children` walk to root would remove the access error but not the
[kernel's documented omission of live children during a racing exit](https://man7.org/linux/man-pages/man5/proc_tid_children.5.html).

The required window ends before guest teardown, not at container removal.
The [guest publishes its final report after closing its observers](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py#L7002-L7013).
On v44 the [session also begins shutdown when the primary probe ends](../../../../../src/batocera_gow/runtime/labwc_session.py#L900-L927),
independently of coordinator cleanup. The original PID1 pidfd can still be
live during shutdown, and [PID namespace init exit kills remaining processes](https://man7.org/linux/man-pages/man7/pid_namespaces.7.html).
Neither a whole-container empty cgroup after shutdown nor bounded bytes
collected from a previously pinned tmpfs inode can then distinguish natural
writer exit from an adopted writer ended by teardown. The private evidence
bind can retain original bytes; it is not the disposable source mount.

A read-only candidate is the exact container's cgroup-v2 `pids.current`.
Linux [reads the hierarchical task charge atomically, but moves charges
during migration and drops them at task release](https://github.com/torvalds/linux/blob/v6.12/kernel/cgroup/pids.c);
[a zombie can still be charged until reap](https://github.com/torvalds/linux/blob/v6.12/kernel/exit.c#L244-L258).
Equal counts alone do not prove identity. An equality proof needs every
excluded pre-launch task, including individual threads, positively pinned
with continuous membership across the decisive count in the same
non-migrating cgroup. A new or uncredited charge must refuse settlement.
Local read-only discovery found cgroup v2 and verified that the local kernel
accepts [`PIDFD_THREAD`](https://man7.org/linux/man-pages/man2/pidfd_open.2.html).
It did not prove those membership and timing conditions for an owned Wolf
case. A dedicated per-launch cgroup with `populated=0` is a separate,
unapproved option: placing the stock launcher there at creation, before
any descendant can escape, requires authority and lifecycle work not
present in the read-only observer.

Next, establish the exact case cgroup's confinement and task accounting
before using any count. In the
[existing real process/FD fixture](../../../../../tests/integration/local/test_runtime_evidence_recovery.py#L491-L563),
separate app and observer credentials and require a pre-launch baseline,
original launcher and emulator pidfds, and a settlement observation before
`cleanup-start`. Join it to the original mount, pinned read-only log inode,
rotation identity and bounded private bytes; refuse a live adopted writer,
a substituted actor and incomplete visibility. Do not add an observer
acknowledgment to launch or input. If the existing read-only boundary
cannot supply that proof, return the dedicated-scope option for explicit
review. No source, tests, acceptance boxes or earlier evidence changed.
No packaged retry, build, Docker, SSH or service action ran.

### 2026-12-07 22:34 UTC

The disposable local fixture passed the dedicated-cgroup mechanics and
showed why the original process group is not a settlement boundary. It did
not prove a non-migrating writer boundary under separate credentials or
qualify a packaged DuckStation run.

`systemd-run --user --wait --pipe --collect` started the unique
`gow-ticket03-scope.NwmkHhh2.service` with `Delegate=yes`, a 14-second
runtime limit and a 3-second stop limit. The observer made one child
cgroup in that delegation and stayed outside it, in the service cgroup.
The writer scope started with `populated=0` and an empty `cgroup.procs`.
A temporary C stub used `clone3(CLONE_INTO_CGROUP | CLONE_PIDFD)` to
create the launcher in that scope and keep its kernel pidfd. The syscall
succeeded; the pre-exec migration fallback did not run. The stub did not
fork in the child or pass a cgroup FD to the stock stand-in. The stand-in
checked its actual membership before its first fork. The launcher and
emulator used `pidfd_open` while each new child waited on its own parent,
then passed the pidfds to the observer over a private socket. No PID 1
inspection ran.

- Launcher `2290217` and emulator `2290218` both reached pidfd exit and
  reaped with status 0. Writer `2290219` was reparented to the fixture
  observer/subreaper `2290216` and called `setsid`, making its own PGID
  and SID. Signal 0 against the original launcher PGID returned `ESRCH`.
  The observer matched the live writer's append FD to its read-only pin
  of device/inode `2049:152640`. That pin read `early renderer evidence\n`
  and then EOF. `cgroup.events` still reported `populated=1` and
  `cgroup.procs` contained only the adopted writer, so settlement refused.
- The same read FD later returned `late original inode evidence\n`.
  The old inode now had the rotated name, and the original path held
  a distinct replacement inode `2049:152641`, matched to the helper's
  new append FD. It contained `rotated target evidence\n`. The old read FD
  was again at EOF, but the cgroup still reported `populated=1` with the
  same live writer, so settlement still refused.
- The helper wrote and exited on its own fixed fixture schedule, independent
  of observation. Its pidfd became readable and it reaped with status 0.
  Then `populated=0` and `cgroup.procs` was empty, before any cleanup.
  The two read pins retained exactly 53 bytes on the original inode and
  24 on the replacement. No termination signal was sent. Removal of the empty
  child cgroup succeeded, the service exited 0 after 3.115 seconds and the
  manager reported `not-found`/`inactive`. The shell trap removed the sandbox.

Both observer and writer ran as UID 1001/GID 1000 with supplementary
groups 1 and 1000 and no effective or permitted capabilities. They were
separate roles, not separate security identities. The writer successfully
opened both the child and delegated parent `cgroup.procs` write-only; it
never wrote to either. This fixture cannot rule out migration by the writer.
The source logs were on an owner-only ext4 sandbox, with a 4 KiB per-file
limit and bounded reads, not a private tmpfs or aggregate quota. The fixture
subreaper does not establish production init parity. No maintained runtime
changed, and no Docker, image build, Wolf action or native retry ran. Keep prior pointer
and Canary evidence unchanged. Before a packaged retry, establish whether
the authorized Wolf boundary can exclude migration under separate writer
credentials and bind the required bounded mount through pre-teardown
settlement without changing ordinary startup or app privileges.

### 2026-12-07 22:39 UTC

The second disposable Linux fixture proved the missing local boundaries:
the subordinate writer could not open the exact cgroup migration controls,
and its log files were on an enforced private tmpfs. This does not qualify
DuckStation or establish that the authorized Wolf observer can do the same.

Util-linux 2.41.1 accepted two explicit one-ID mappings for both UID and
GID. Namespace UID/GID 0 mapped to the actual outer observer UID 1001 and
GID 1000; namespace UID/GID 1 mapped to subordinate 165536. The mapping
preflight also cleared supplementary groups successfully. No mapping or
read-only mount fallback was needed. The final fixture ran once in
`gow-ticket03-confinement.ZvgKerBV.service`, using
`systemd-run --user --wait --pipe --collect` with `Delegate=yes`, a 12-second
runtime limit and a 3-second stop limit. The unprivileged outer process had
no effective capabilities. The observer had capabilities inside the new
user namespace, not in the original one.

- The observer stayed in the delegated service cgroup. It could open the
  exact parent and child `cgroup.procs` and `cgroup.threads` write-only;
  all four controls were owner-writable `0644`. The trusted bootstrap
  entered the child cgroup and closed its migration FD before dropping
  privileges and forking the stand-ins. This run used a pre-fork placement
  step; the preceding run owns the atomic `clone3` evidence. The writer
  had subordinate real, effective, saved and filesystem IDs, no groups,
  zero inheritable, permitted, effective, bounding and ambient capability
  sets, and `NoNewPrivs=1`. Before opening its logs it held only stdio and a
  report socket. All four write-only opens returned `EACCES`. No denied
  open was followed by a write or an attempt to bypass the denial.
- The source was an actual `nosuid,nodev,noexec` tmpfs mounted inside the
  private mount namespace with 64 KiB capacity, 32 inodes and a subordinate
  `0700` root. The outer process saw its original directory and no mount
  there while the private mount was active. Two subordinate-owned files
  filled the combined 64 KiB and the next page write returned `ENOSPC`;
  the fixture removed those files before writing the logs.
- The launcher and emulator exited normally. The subreaper observed the
  adopted writer as the only child-cgroup member. Its pidfd was still live
  and `cgroup.events` reported `populated=1` both at EOF on the original
  pin and after rotation. The writer independently reopened its own
  `0600` files read-only and verified the same inodes and exact bytes as
  the observer's pins. It did not receive the observer's pin FDs. After the
  writer exited on its own schedule and reaped with status 0,
  `populated=0` and `cgroup.procs` was empty before cleanup. The two exact
  read pins still held 53 and 24 bytes, respectively.

The child cgroup was removed, the private mount unmounted and the outer
scratch directory removed. The service exited 0 in 2.395 seconds; the
manager reported `not-found`/`inactive`. The [Linux cgroup v2
documentation](https://docs.kernel.org/admin-guide/cgroup-v2.html) describes
the migration permission and population semantics; the [user namespace
manual](https://man7.org/linux/man-pages/man7/user_namespaces.7.html) explains
why the observer's private mount capability does not confer host privilege.
These are checks of the owned controls, identities and mount in this
fixture, not proof against all migration paths or of production init
parity. No runtime code, acceptance boxes, host policy, Docker, SSH or Wolf
state changed. Before any packaged retry, establish that the authorized
Wolf boundary can supply the equivalent pre-teardown confinement and
bounded source observation without changing ordinary startup or app
privileges. A product cgroup or privilege change still needs review.

### 2026-12-08 00:23 UTC

The single authorized disposable Wolf lobby passed the cgroup prototype.
This was a real Wolf allocation, not a direct Docker fixture. The maintained
runner proved the shared-root ownership and allocated, discovered and cleaned
the new lobby and container. The exact resident v44 image
`sha256:fdb140972d5e29b2776e756bb2fee4cf46d9809a46962609402d3a37b38ec751`
kept its normal `ENTRYPOINT`; only this case's primary `CMD` was replaced
with a benign stand-in. No stock emulator, media or synthetic input ran,
and no input lease was granted.

Read-only preflight bound the local Docker socket to root `dockerd` in
`docker.service`. Docker 27.5.1 used the systemd driver, a unified cgroup v2
hierarchy and builtin seccomp. The host helper was root with a writable
cgroup2 mount. Native preflight also admitted the installed Wolf revision,
exact image, existing profile, shared-root pin, Wolf/Pulse health and
bounded-log storage.

- In case `43792e95c50e458a81eecbefaa6e4ebe-001-frontend`, the host helper
  verified the original container start, private namespaces and the exact
  stopped stand-in's parent, executable, credentials and pidfd. It placed
  that single-threaded child in an initially empty child cgroup under the
  owned Docker scope, then resumed it via pidfd. The stand-in checked its
  membership before forking. A focused local control with the same fixture
  code resumed the stopped child without placement and observed refusal
  before the writer could start.
- The stand-in ran as UID/GID 1000 with the normal supplementary groups,
  all capability sets zero, seccomp filter mode and `NoNewPrivs=1`. It
  inherited only stdio and saw cgroup2 mounted read-only. Write-only opens
  of both `cgroup.procs` and `cgroup.threads` in both the parent and child
  returned `EACCES`. No migration handle was passed to it.
- The original launcher exited with status 0 and the container's actual
  PID 1 adopted the writer. The observer matched its append FDs to the
  pinned originals on the actual case-owned 64 MiB `0700` tmpfs. At EOF,
  and again after the old inode rotated and a distinct replacement opened,
  the writer was live and `populated=1` refused settlement. On its own
  schedule the writer exited, its pidfd became readable and the child
  scope reported `populated=0` with no members. The original init and
  fixture driver were still live, and cleanup had not started. The two pins
  still held exactly 53 and 24 bytes. The remote case verified the actual
  mount limit; the earlier local fixture owns the `ENOSPC` proof.

The observer removed the empty child cgroup. Maintained teardown confirmed
the exact lobby and container absent, removed the pinned disposable state,
and confirmed the same Wolf start epoch and healthy Pulse service. An independent
post-cleanup check found the experimental cgroup absent. The foreground
prototype exited 0 and removed its temporary local files. There was no
second case, no change to normal startup, security policy or capabilities,
and no repeat of the installed DuckStation pre-launch refusal.

This establishes that the target can place and observe the benign stand-in
under the existing case ownership boundary. It does not qualify actual
DuckStation pre-launch placement, log collection or packaged debug behavior.
Next, review the integration-only placement and settlement design with
tickets 05 and 13 before changing the runner or retrying DuckStation.

### 2026-12-08 00:32 UTC

The local review stopped the DuckStation cutover before any product or test
edits. The Wolf prototype proved confinement and pre-teardown log settlement
once the stand-in was placed. It did not prove that the root helper could
move only that stand-in if the guest child or its parent died during setup.

Linux resolves the number written to `cgroup.procs` at write time. A pidfd
still identifies the original child after reap, but does not reserve its
numeric PID. The host helper is not the bootstrap's creator or reaper, so
stopping the bootstrap and pinning it and its parent do not close the gap
between authentication and migration. A child killed and reaped in that gap
can leave a number that now selects an unrelated task. Reading membership
back detects a bad move too late. The [kernel and runner review](../research/ticket03-retained-smoke-blockers.md#does-duckstation-need-to-inspect-pid-1)
found no existing placement operation with an identity-bound write or an
enforced no-reuse guarantee. The local `CLONE_INTO_CGROUP` fixture did not
supply that operation to the guest's actual stock-launch parent on Wolf.

Verification was read-only source review against Linux 6.12, the maintained
readiness and provider paths, and the retained Wolf evidence. No executable
tests, new cgroup effects, build or Wolf action ran. No acceptance box or
earlier evidence changed.

Next, review an identity-bound placement operation for the fixed bootstrap
with tickets 05 and 13 before touching the runner or retrying DuckStation.
If it needs different launch or security authority, return that choice to
exploration and spec approval first. Prove in an owned fixture that loss of
the original child or parent cannot move a replacement. Then require the
same read-only `cgroup.events` file on both sides before the first lease and
natural emptiness with the original exits and bounded log pins at the
guest's normal pre-teardown checkpoint. A late observation must refuse, not
hold the actors, delay input or extend teardown.

### 2026-12-08 07:49 UTC

The local FIFO captured the original file bytes without changing what the
parent saw on stdout or stderr. It is not a replacement for the Ready pinned
file: it can block the writer, and EOF is not final for a pathname that can
be reopened or replaced.

The final six-control fixture exited 0 in 1.844 seconds on local Python
3.12.12. Each control had the same 1.6-second absolute deadline from
before spawn; the invocation had a six-second outer cap. A stock-shaped
`Popen` kept separate stdout and stderr pipes and normal `close_fds`.
The actual [project wrapper `launch` and `execv`](../../../../../src/batocera_gow/runtime/duckstation_wrapper.py#L102-L171)
read disposable Vulkan settings and exec'd the temporary Python fixture.
Only its executable target was substituted in the disposable process.
The fixture used buffered binary `wb` on `duckstation.log` outside the
packaged source-log admission path. Neither an installed DuckStation nor
stock configgen, graphics, media or input ran.

- The owner-only FIFO reader opened nonblocking before spawn, with no
  dummy writer. A pre-writer zero-byte read did not count as EOF. The
  collector verified the created child's pidfd, parent and kernel start
  across exec, checked the interpreter inode and fixture exec arguments,
  then matched its actual write-only FD 3 through `/proc` to the reader's
  device and inode. A matching filename was not enough.
- Both the FIFO and regular-file control retained exactly 140 bytes,
  including the original synthetic renderer and fallback records.
  The parent observed byte-identical stdout and stderr, 69 and 75 bytes,
  with the same blocking write-only pipe flags. Its deliberately lossy
  relay kept 33 and 41 bytes, omitting both records. The actual wrapper
  child exited 0 in both cases. Its inherited log FD 3 stayed open in a
  live helper adopted by the fixture subreaper. The regular file was
  readable at current EOF while that helper still held the FD; the
  drained FIFO returned `EAGAIN`. The helper wrote its tail on its own
  schedule, exited 0, and the FIFO then returned natural EOF.
- Overflow observed 65,624 bytes while retaining exactly 192. The
  reader kept draining, the writer exited 0, and raw EOF still failed
  admission. In the cancellation control, the reader marked cancellation
  before signaling the live inherited writer by pidfd. Its exit status
  was -15. The resulting raw EOF after 88 bytes was not admitted as
  normal completion.
- A live adopted helper closed its inherited FD before reopening. After
  the first raw EOF, the same inode delivered 32 more bytes. After the
  fixture rotated the pathname, a new regular inode took 41 bytes while
  the old reader still saw EOF. This was a deliberate replacement
  control, not a claim that the stock emulator rotates that way. A
  continuously open writer prevents EOF, but a zero read proves only
  that the pinned FIFO had no open writers then. It cannot rule out
  unrelated later opens. Unlinking the pathname changes reopen semantics.
- With the reader armed but idle, the blocking writer filled the
  observed 65,536-byte pipe and could not finish its oversized write.
  Losing the reader gave the Python fixture `EPIPE` (32). Linux
  [FIFO open](https://man7.org/linux/man-pages/man7/fifo.7.html) can also
  block with no reader; a keeper write descriptor would mask EOF.
  The [pinned DuckStation callback](https://github.com/stenzek/duckstation/blob/3a08ad18406efc1ddc4927a59bea715961bb63fa/src/common/log.cpp#L414-L446)
  opens `wb` under the logging mutex and ignores `fwrite`'s return.
  Its [writes invoke callbacks under that mutex](https://github.com/stenzek/duckstation/blob/3a08ad18406efc1ddc4927a59bea715961bb63fa/src/common/log.cpp#L487-L527).
  A slow reader can therefore stall stock logging, while reader loss
  can cause `SIGPIPE` or failed writes depending on signal handling.
  The fixture's `EPIPE` does not establish the installed builds' signal
  behavior.

No fixture children remained and the private temporary tree was removed.
No maintained runtime, acceptance criteria, privileges, image or remote
state changed. The [probe rejects a preexisting backend log and later
requires a regular inode](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py#L3375-L3378).
The [bounded mount validator rejects FIFO entries](../../../../../src/batocera_gow/runtime/integration_logs.py#L117-L148)
and the [settled read uses `pread` on a regular file](../../../../../src/batocera_gow/runtime/integration_logs.py#L330-L344).
The FIFO's kernel buffering does not prove bounded regular-file or
rotation containment. Keep those gates and do not retry packaged
DuckStation unchanged. Review an identity-bound creation/settlement
operation with tickets 05 and 13 that preserves the bounded original
file, stock launch and existing deadlines without numeric PID moves.

### 2026-12-08 07:50 UTC

A disposable local subreaper check retained the regular log without a PID 1
query or a cgroup move. After the original launcher exited, a live adopted
helper closed its file, leaving the observer at EOF. Nonblocking `waitid`
reported no exit yet, not `ECHILD`. The helper reopened the file, appended a
second record and exited naturally. Only after reap did `waitid` return
`ECHILD`, and the same file retained both records. No product code or
packaged run was involved. Review whether only the DuckStation integration
case may change adoption before building the maintained path.

### 2026-12-08 08:29 UTC

The OpenGL and Vulkan integration probes now launch stock through a dedicated
unprivileged child subreaper. The private socket transfers the actual stock
launcher pidfd, its start identity and wait status, separately from the
supervisor. It closes on the stock side. The probe and provider still pin the
emulator under the original stock launcher. Ordinary gameplay and other
integration cases do not use this path.

Only nonblocking `waitid(P_ALL, WEXITED | WNOHANG | __WALL)` returning
`ECHILD` proves the isolated tree empty. The original stock exit observation
freezes the receipt before optional console collection. A still-live or
unproved adopted child at that checkpoint cannot earn a pass by finishing
later. If that observation already has `ECHILD`, the existing exit loop can
observe the supervisor itself return; it gets no extra time. The probe checks
the original regular file, its mount and rotations within the existing
deadline. Teardown may stop owned children but cannot replace the frozen
proof. The app no longer reads container PID 1's namespace for this check.

The runtime evidence, emulator lifecycle and renderer provider local suites
passed 200 tests under Python 3.14.0. The real process fixture observed both
regular-file and console EOF with a live adopted child. It withheld
settlement, preserved the later append and rotation in their original files,
and refused signaled, forced, lost, malformed, replaced, partial and late
evidence. Direct versus supervised stock fixtures agreed on argv, kernel
environment, credentials, working directory, inherited descriptors and wait
status. Targeted strict mypy passed for nine source and fixture files. Ruff
check and format passed for eight; the broader native fixture file has
unrelated existing Canary lint findings. Four targeted coordinator fixture
cases stop before this path because their fake transport does not implement
the existing `provider-preflight` operation.

Still owed: verify the installed helper and complete original stock
launch/provider/input/exit/log joins on fresh packaged 43.1/generic and v44/v3
OpenGL and Vulkan sessions. Reuse the four matching debug-off cases for the
provider gate once they pass; retain the paired debug-on proof required here.
No packaged image, Wolf session, deployment or final all-files gate was run
in this tranche.

### 2026-12-08 08:46 UTC

Packaged v44 `duckstation/opengl` with debug off failed at launcher exit.
No unchanged retry, Vulkan case, debug-on comparison or 43.1 build ran.
All owned state settled: input was revoked, the lobby and container were
absent, and the disposable state was removed. No restart, registration,
publication or pre-existing-resource cleanup ran.

The ordinary build `9f1379f15cd141aa8fddec2100738b53`, image
`sha256:684579455ed77a63d357e2c6698b7372e4c6f29916df6e8ce73400f1ab5f8792`,
took 87.55 seconds. Local project, dependency and import capacity passed.
The first five ordered layers match the previous build exactly; only the
project layer changed. A 1.05-second networkless, read-only smoke under the
app UID and installed stock Python 3.14.5 exercised the actual supervisor
module, child argv, original pidfd, exit code 23, natural settlement and
EOF. The local smoke container was removed. The maintained direct upload
admitted local and Wolf capacity, sent 17,498,164,224 raw bytes and
9,703,792,321 wire bytes, and verified the exact loaded config and ordered
layers. The transfer and its cleanup passed in 328.15 seconds.

Wolf reused that image with no second upload. The 59.75-second native
invocation used the original paired-but-unobserved disc request and observed
actual disc use by the pinned actor. Stock launched DuckStation and rendered
on Wayland. Guide+Start pressed and released through the stock input route,
the original emulator exited without forced teardown, the stock launcher
returned zero, and an independent stock `gameStop` receipt passed.

The guest raised `ProbeError: DuckStation source-log writer did not settle`
at `launcher-exit`. It retained 17,592 bytes from the original regular-file
inode on the admitted 64 MiB tmpfs, with no reported change or truncation.
The frozen supervisor sample at monotonic `641034.797085623` had launcher
code zero but neither `ECHILD` nor report EOF. The exit boundary was recorded
at `641034.798065377`; log collection completed at `641034.813968997`, before
the existing `641048.830954051` deadline. The supervisor publishes its
nonterminal launcher exit only after a `waitid` call finds a live child
with no waitable exit. The receipt does not identify that child, establish
that it could write the log, or say when it ended. Console EOF and successful
cleanup cannot supply that missing proof.

The independent provider observer also refused before container discovery
with `ProviderError: Provider evidence allocation changed`. This is a
source defect, not evidence of replacement. The [provider check](../../../../../src/batocera_gow/host/renderer_provider_remote.py#L304-L308)
compares device and inode alone against the [five-field allocation pin](../../../../../src/batocera_gow/host/native_remote.py#L728-L736).
The prior complete allocation check passed. Neither this mismatch nor the
writer-tree failure is the separate saved Pulse visual-review gate.

Private evidence keys: delivery run `7207bbd3dc7c4b0eb0cc7a29fa32ea79`;
native run `445a30560b5d481686253c386de5ed85`, coordinator report
`096a6a325b9240a3b3cc420d7bc41dc5`, case `19380970d1764a788d2eb52caaad21d9`.
Use the case's `duckstation-source-log-private.json` and
`emulator-launcher-exit.json` evidence entries for the originals.

Next, fix the provider's complete pin comparison and identify the live
stock descendant at the exit checkpoint before deciding how to prove
natural settlement. Preserve the original deadlines and failure rules.
Return to one fresh packaged v44 OpenGL case only after those boundaries
are addressed. The original acceptance boxes are unchanged.

### 2026-12-08 08:59 UTC

Fixed the provider's refusal of a valid native allocation. Both the allocator
and observer now use the same five-field filesystem identity. The observer
keeps the checked home open, opens evidence relative to it without following a
symlink, and reads both provider publications through the same evidence
directory descriptor. The SSH payload import graph did not change.

The [original evidence analysis](../research/ticket03-retained-smoke-blockers.md#what-the-first-supervised-v44-exit-establishes)
does not identify the surviving child. In the supervisor, an ordinary
`waitid` with no waitable exit after the original stock status now triggers
one bounded sample, after stock status has been sent. It checks only this
reaper's direct child locators, retaining up to four kernel PID/start and
executable device/inode observations. A separate bounded receipt records
matching reaps, their monotonic times and whether cleanup had started, after
the original terminal receipt. Supplemental sends are nonblocking and never
retried. The existing private source-log report retains the initial evidence;
the guest result retains the later disposition. Neither accepts a live walk
as complete, records names/argv/paths, changes launch or teardown, or changes
the first ordinary exit freeze, its verdict or its deadline.

Focused checks after the final code edit:

```sh
files=(
  src/batocera_gow/host/native_remote.py
  src/batocera_gow/host/renderer_provider_remote.py
  src/batocera_gow/runtime/source_log_supervisor.py
  src/batocera_gow/runtime/diagnostics/emulator_probe.py
  tests/integration/local/test_renderer_provider.py
  tests/integration/local/test_runtime_evidence_recovery.py
  tests/integration/local/emulator_probe_helpers/runtime_evidence_child.py
)
uv run --frozen --no-sync ruff check "${files[@]}"
uv run --frozen --no-sync ruff format --check "${files[@]}"
uv run --frozen --no-sync mypy --follow-imports=silent "${files[@]}"
uv run --frozen --no-sync pytest -q \
  tests/integration/local/test_renderer_provider.py \
  tests/integration/local/test_runtime_evidence_recovery.py \
  tests/integration/local/test_native_delivery.py::test_checked_native_payload_keeps_standalone_read_only_protocol \
  tests/integration/local/test_emulator_lifecycle.py::test_chord_follows_live_output_barrier_and_observes_same_emulator_exit \
  tests/integration/local/test_emulator_lifecycle.py::test_incomplete_same_process_exit_fails \
  -k 'renderer_provider or live_adopted_writer or unsettled_exit or lost_completion or host_refuses_invalid_settlement or preserves_stock_argv or checked_native_payload or chord_follows_live_output or incomplete_same_process_exit' \
  --basetemp="$(mktemp -d /tmp/g03-exit-XXXXXX)"
```

Ruff, format check and mypy passed for all seven affected Python files.
Pytest passed 61 cases in 3.92 seconds. A real allocation reached the provider
source query; substituted evidence, changed owner in the pin and a file at
the evidence name could not reach it. Renaming the previously validated
home proved the consumer uses its descriptor. Real launcher and orphan tests
distinguished natural and cleanup reaps, a lost terminal receipt and
locator overflow, and retained the original failed freeze. The checked
standalone payload also ran through the local transport fixture.

Next, with separate authority and a compatible packaged build, use the
maintained native entry point once. Use a fresh private evidence root and the
same admitted request and existing invocation budget:

```sh
uv run --frozen --no-sync batocera-gow-native run duckstation/opengl \
  --target ssh --mode packaged --debug off --image-profile batocera-v44-v3 \
  --build-manifest "$V44_BUILD_MANIFEST" --env-file "$NATIVE_ENV_FILE" \
  --ssh-target "$WOLF_SSH_TARGET" --host-root "$WOLF_HOST_ROOT" \
  --authorize-native --native-authorized-target "$WOLF_SSH_TARGET" \
  --native-authorized-root "$WOLF_HOST_ROOT" \
  --case-selection "duckstation/opengl=$ORIGINAL_PSX_REQUEST" \
  --output "$NEW_PRIVATE_EVIDENCE_ROOT" \
  --invocation-seconds "$ORIGINAL_INVOCATION_SECONDS"
```

Check that the provider reaches the original actor/source/bracket proof. If
exit still freezes unsettled, compare the original exit timestamp with
the bounded candidate sample and matched reap phase to distinguish a
persistent helper, quick unaided exit, or unknown/lost evidence. A later
natural result cannot upgrade a failed case. No native session, Git action,
build, upload, source overlay, Docker command or all-files gate ran in this
tranche. The original case and all acceptance boxes are unchanged.

### 2026-12-08 09:16 UTC

The single packaged v44 `duckstation/opengl` case with debug off failed at
`launcher-exit`. The provider fix worked on Wolf: the observer pinned the
original actor and launcher, joined image and injected objects to their
sources and the actor's render FD to the selected host device, and retained
both live samples around publication of the original before-chord receipt.
The original SSH payload, exit 0, both EOFs and settlement were retained.
This proves passive provider acquisition, not final case acceptance.

The unchanged request from run `d00af59f998f4a62ae973f52642b6323` matched the
prior request and this run's independently observed selection. The original
actor opened the selected disc, rendered on Wayland and exited after
Guide+Start pressed and released through the stock route. The stock launcher
returned zero without forced emulator teardown, and the independent
`gameStop` receipt passed. The bounded original log also reported OpenGL
activation. The guest failed because the launch tree was still unsettled at
the original exit observation, not because the renderer or shortcut failed.

The subreaper's original `waitid` saw no waitable exit and had not reached
`ECHILD`. Its bounded supplement sampled two adopted PID/start pairs with
different executable identities. Both pairs joined to zero-status reaps
122.46 and 142.81 ms after the launcher-exit checkpoint. Both reaps occurred
after cleanup started. Neither candidate matched the original emulator,
stock launcher or `gameStop` caller pins. The report cannot name the helpers,
prove that either wrote to the log, or say whether cleanup caused either
exit. The 17,592 retained bytes came from the original untruncated,
unchanged log on the admitted 64 MiB tmpfs. Collection completed within the
existing deadline. Later report EOF and cleanup settlement do not change
the frozen failure.

The ordinary worktree build `4ce695bc28e84c668b693c196976529b`, image
`sha256:6ab1f49da02620e20d7dc62f033ad1574037b4ad3aecf218fa698b7e988a16bd`,
passed in 79.13 seconds. It reused the immediate prior build's exact verified
base, stable archives and first five ordered layers. Only the project layer
changed. The maintained uploader admitted local and Wolf capacity, sent
17,498,172,928 raw bytes and 9,703,874,858 wire bytes, verified the configuration,
build label and all six layers, and settled in 309.58 seconds end to end.
The byte ceiling was 18 GiB, with 600 seconds per save/load stage and 900
seconds overall. Normal local output retention retired the superseded
generated project TAR; the prior Docker image is still present locally.
No manual or remote older-resource cleanup ran.

The 54.64-second case reused the exact Wolf image under the one-byte
resident-only allowance. It kept the 2,500-second invocation cap, the existing
15/30/120/180/30/90-second call/create/startup/scenario/evidence/cleanup
limits, 0.5-second polls, 10-second lease and 40/15-second render/exit
limits. Child evidence stayed within four candidates, a 64-byte locator
limit, 512-byte packets and a 64 KiB retained source-log sample. Input was
revoked, the owned lobby and container were absent, and disposable state
was removed. All 16 original live health samples validated individually
with unchanged Wolf identity and start. This is not saved Pulse-equivalence
or visual-review proof.

Private evidence keys: delivery run `d6b242bb538f4e1b891ead9614c38c1d`
and its `image-preparation-private.json`; native run
`7df29aa16f0c4f5db486407afcc411aa`, coordinator
`00cc5ad27e974410b3d7b051813ce758`, case
`91ea08b521b74785bcc908abd925b921`. Use the case's `duckstation-provider.json`,
`provider-observer-private.json`, `emulator-launcher-exit.json`,
`duckstation-source-log-private.json` and `emulator-probe.json` evidence
entries for the original provider, freeze and reap records.

The locally verified exact image and its Wolf resident copy can be reused
for separately authorized host-only work. A change to the packaged launcher
or probe still needs a new image. Identify the adopted roles or obtain the
missing writer proof before proposing a change. Do not rerun unchanged or
expand the matrix. No runtime source, acceptance boxes or status changed.

### 2026-12-08 09:35 UTC

The DuckStation probe retains original exit and `gameStop` evidence before
checking for natural writer settlement in the time remaining on the existing
exit deadline. The terminal check uses the original supervisor receipt and
keeps the first exit observation separate. The host validates the role
identity and ordering of both observations against the same deadline. The
late, lost, cancelled and forced paths still fail. The earlier packaged
failures remain failures.

The final focused batch passed 22 cases, including real adopted-child and
deadline controls and saved-proof substitution. Scoped Ruff lint/format,
mypy and Basedpyright passed. The older unrelated mock coordinator refusal
at `provider-preflight` was not repeated. Next, use one ordinary candidate
and repeat only the affected packaged v44 OpenGL case.

### 2026-12-08 09:47 UTC

The one packaged v44 `duckstation/opengl` case with debug off failed in
72.52 seconds. The original guest `ProbeError` at `launcher-exit` was
`DuckStation source-log writer did not settle`. The first stock exit
receipt recorded launcher status 0, the original emulator dead and the
launcher's console at EOF. The independent `gameStop` receipt matched the
probe's copy and passed the stock completion check. The terminal-only wait
used that same supervisor and the unchanged 15-second exit deadline. At
the first exit the supervisor was unsettled, without `ECHILD` or report EOF.
It still had no natural terminal receipt when the deadline expired,
14.190 seconds after the first exit. Bounded log collection recorded failure
1.35 ms after the deadline and before cleanup. A regular-file read did not
stand in for kernel-empty proof.

The source-log receipt preserved 17,592 unchanged, untruncated bytes on the
admitted 64 MiB tmpfs, including actual OpenGL activation. Two adopted
PID/start pairs sampled at first exit joined to zero-status reaps only after
cleanup began, 118.10 and 138.44 ms into cleanup. The first private log
publication retained an unsettled supervisor without EOF. The final probe
retained a forced cleanup phase and report EOF. Neither later fact changes
the failure. The same two executable device/inode pairs, `2097302/29752323`
and `2097302/29750881`, appeared in the preceding run. Neither matches the
original emulator, launcher or `gameStop` caller, the retained provider
objects, or another path-bearing record in this case. The stock inventory
does not record those target inode numbers. The observations do not name
either helper, prove it wrote to the log or establish what caused its exit.

The request from `d00af59f998f4a62ae973f52642b6323` matched this run's
requested, prepared and independently observed records. The original actor
opened the selected disc on Wayland, and Guide+Start pressed and released
through the ordinary route before the first stock exit. Both provider samples
bracketed the original before-chord publication on the same clock and tied
the same actor's objects and render FD to their observed sources and selected
host device. The original provider SSH response, exit 0 and both EOFs survived.
No project debug events appeared in the retained container and launcher samples.

Ordinary build `9aca9bd4030d400ca5009775549c996a` passed in 84.22 seconds.
The resulting image was
`sha256:33cc6eab7321112da46a18348742d8a2a155cb1c323709b75a97c661a1eec01a`.
The exact verified base, dependency and compiled archives, and first five
ordered layers matched the previous candidate. Only the 2,164,736-byte
project TAR changed. The guarded uploader admitted capacity, sent
17,498,176,512 raw bytes and 9,703,848,422 wire bytes in 301.61 seconds of
streaming, and returned in 309.61 seconds overall. It verified the loaded
configuration, build label and all six layers. Save and load remained bound
by the 18 GiB byte limit, 600-second stage caps and 900-second total ceiling.
Transfer cleanup settled. The ordinary build retired the superseded owned
project TAR and deferred outputs whose ownership was unproven.

The native invocation reused the exact resident image with a one-byte
transfer limit and no development mounts. It retained the 2,500-second
invocation cap, standard 15/30/120/180/30/90-second phase limits, 0.5-second
host polls, 10-second lease and 40/15-second render/exit limits. The guest did
not force the original emulator's exit. The host revoked input, confirmed
the owned lobby and container absent and removed disposable state. All 20
original live health samples passed individually with unchanged Wolf identity
and start. That is not saved Pulse-equivalence or visual-review proof.

Private lookup keys: delivery `27cc0183a28846c8805338f5d3fc9719`, native
`1106e843ecaa4518bc625fe0310282d1`, coordinator
`2b310797f4414d3fa7f093a6d9baa946`, case `9ed81851d3034e2fa2e43c4d3a212a83`.
Keep the exact candidate available only for coordinator-authorized scope.
Identify the adopted executables or obtain discriminating writer evidence
before any further attempt. No unchanged rerun, broader matrix, 43.1 run,
product edit or manual cleanup took place.

### 2026-12-08 10:07 UTC

Both retained v44 failures identified the adopted executables as
`dbus-launch` and `dbus-daemon`; the evidence does not identify the caller
that started them. After publishing the admitted case manifest, the dispatcher
now runs only v44 DuckStation probes under stock `dbus-run-session` with the
absolute stock daemon path. The bus lives outside the stock launch supervisor.
The existing native-client, provider ancestry, and stock settlement checks
are unchanged.

The [local dispatcher fixture](../../../../../tests/integration/local/test_integration_command.py)
observed the same live bus ID in the probe and its stock child, unchanged
system bus and credentials, launcher exit 23, console and report EOF, and
natural `ECHILD`. Missing runner and daemon refused before the probe. The
43.1 DuckStation, v44 non-DuckStation, and frontend controls did not use the
new bus. The focused command, Docker-top classification and stock settlement
checks passed 32 cases in 7.72 seconds. Scoped Ruff and mypy passed;
Basedpyright reported no errors and 12 pre-existing warnings.

Next, qualify the change on one ordinary packaged v44 `duckstation/opengl`
case with debug off and unchanged deadlines. No image build or Wolf run was
performed for this change.

### 2026-12-08 10:22 UTC

All four scoped packaged v44 DuckStation runs passed live automation and
owned cleanup. OpenGL debug off was the gate; Vulkan off, OpenGL on and
Vulkan on then ran once each on the same resident image. Each case used the
same original request from `d00af59f998f4a62ae973f52642b6323`; the requested,
prepared and independently observed media records matched exactly. There
were no development mounts or changes to the phase budgets.

The first OpenGL case's complete Docker-top sample showed a nonroot stock
`dbus-daemon` and the probe as siblings under the same parent, separate
from the other bus. The packaged dispatcher ran the probe through stock
`dbus-run-session`. The stock-launch supervisor therefore did not own the
private bus. The other three cases did not retain a comparable live bus
process sample.

Both stock renderers activated on Wayland, as verified from the original
bounded regular-file logs and rendered-output checks. All cases used the
ordinary Guide+Start path, observed the original emulator exit without
force, recorded original launcher status 0 and console EOF, and admitted
the independent original `gameStop` receipt. The provider samples bracketed
the original before-chord publication on the same clock and joined the
original actor's mapped sources and render FD to the selected device. The
original provider payload, exit status and both EOFs passed.

| v44 case          | Invocation |   Source log | First exit to log completion | Exit budget left |
| ----------------- | ---------: | -----------: | ---------------------------: | ---------------: |
| OpenGL, debug off |    60.84 s | 17,599 bytes |                      0.182 s |         13.904 s |
| Vulkan, debug off |    60.17 s | 18,371 bytes |                      0.161 s |         13.928 s |
| OpenGL, debug on  |    56.68 s | 17,599 bytes |                      0.193 s |         13.842 s |
| Vulkan, debug on  |    53.31 s | 18,251 bytes |                      0.168 s |         13.916 s |

The first three cases already had natural kernel-empty `ECHILD` and report
EOF proof at the first stock exit. Vulkan debug on retained the first
`terminal-pending` observation with `ECHILD` and report EOF; the same
supervisor reached natural terminal settlement 0.167 seconds after the
first stock exit, on the original 15-second deadline. This exercised the
later terminal join without overwriting the first receipt. All four logs
read to EOF without change or truncation on the admitted 64 MiB tmpfs,
before cleanup started. Input was revoked, each owned lobby and container
were absent, and disposable state was removed.

All 59 original live health samples validated individually with one Wolf
identity and start time across the four runs. The separate canonical saved
reader refused `Original shared service health meaningfully changed` for
all four. All 55 adjacent Pulse comparisons refused; the 55 non-Pulse
comparisons passed. Each first refusal already changed the query-client
index and persistent sink latency, with unchanged endpoint counts. No
saved-health waiver was applied. The live DuckStation recipes do not require
visual review, but the four retained pre-exit captures remain unreviewed.
They do not establish game-screen content. No optional project events were
found in the retained selected and launcher samples in either mode. The
debug-on runs establish admitted policy and unchanged live behavior, not
optional wrapper emission.

Ordinary build `1d6bd05f7d134d5fb39630e916af4fc8` passed in 84.27 seconds.
It reused the exact verified base, stable archives and first five ordered
layers. The changed 2,164,736-byte project TAR contained the new dispatcher.
The guarded delivery `876f8d4323394c9d87a42eb556fc0a7c` passed in 337.05
seconds. It streamed 17,498,176,512 raw and 9,703,853,343 wire bytes in
328.98 seconds under the existing limits, matched the loaded configuration,
build label and all six layers, and settled transfer cleanup. All four cases
reused image
`sha256:d69f151d0cd523b6d1426b628212b86c24c713673faec117ac35a808a0ec2b23`
with a one-byte transfer limit.

Private native run keys, in table order: `dd19b72e0bfb43b9bc265d9dc7f5d62f`,
`b968b7045db64ee5b5f618797114337c`, `a0fd66462b654c54a83590f2ac969dca`
and `6c6e94c8ece14232bb1f04f21ed92aa3`. The v44 settlement smoke is complete.
Saved health, visual content and optional wrapper emission remain separate
unresolved proof. No unchanged retry, 43.1 run, source edit, Wolf restart,
registry action or manual old-resource removal took place.

### 2026-12-08 10:36 UTC

The single packaged 43.1 `duckstation/opengl` run with debug off failed at
guest `emulator-startup`. The original `ProbeError`, with no OS errno, was
`Suite gamepad lacks stock classifier publication`. The probe opened the
forwarded event node and verified its device identity, but both classifier
publication fields were null and the matching udev record was missing. SDL
initialization did not run. The host's later `Native probe did not pass`
does not replace the guest refusal.

The retained Docker command selects the installed `integration.py run`
dispatcher for this case. The [legacy broker](../../../../../src/batocera_gow/runtime/legacy_input.py#L199-L236)
still enables suite joystick publication only when its startup command is
the old direct `emulator_probe.py` command, even though the
[dispatcher](../../../../../src/batocera_gow/runtime/integration.py#L82-L86)
execs that probe after startup. The broker's startup command cannot match
that old predicate on this route. This explains how the legacy broker can
forward the node without publishing the suite classifier; it does not show
that the classifier or SDL would succeed after fixing admission.

No compatible independently observed 43.1 disc record was available. The
run deliberately selected new content on the existing approved read-only
roots. It retained the prepared record as additional content, but no
original emulator opened the disc. Source-log containment was admitted at
64 MiB; no stock launcher, renderer, chord, original `gameStop` or
source-log settlement was reached. The provider preflight passed, but its
original exchange reported `ProcessLookupError` at `observe-provider`:
`Provider owned init exited before actor publication`. Coverage was
`missed`. The provider exchange's zero exit and both EOFs are transport
proof, not provider proof.

The invocation took 47.78 seconds, with no development mounts and a one-byte
transfer limit that admitted only the exact resident image. It used the
unchanged phase limits, 0.5-second polling, and 10-second lease. Input was
revoked, the owned lobby and container were absent, and disposable state
was removed. All 13 original live health observations validated individually
with one Wolf identity and start time. The canonical reader returned the
original failed result, not saved acceptance. Separately, all 12 adjacent
Pulse comparisons refused, while all 12 non-Pulse comparisons passed.
The first pair already changed the query client index and sink latency
with unchanged endpoint counts. The selected debug-off summary contained
no project event; there was no launcher stream or debug-on wrapper case to
establish emission. The failure capture was not reviewed.

Ordinary 43.1 build `1d2196b523484d0cbf16b479ae2c4ba8` passed in 91.87
seconds. It reused the exact verified base and first five ordered layers
and archives. Only the 2,163,200-byte project TAR changed. It contains the
current supervisor. A 0.89-second networkless, read-only app-UID smoke under
installed stock Python 3.12.8 verified distinct original child pidfd, argv,
exit 23, natural kernel-empty settlement, and report and console EOF. The
smoke container was absent afterward. Ordinary build retention retired one
superseded owned payload and deferred unproven historical outputs.

The one guarded delivery, `0569cffb427f447994029d61a380c9ee`, passed in
322.10 seconds. Local and Wolf capacity passed under the 18 GiB byte limit,
600-second stage caps and 900-second total limit. It sent 18,206,420,480
raw bytes and 9,967,715,988 wire bytes in 313.84 seconds, matched the loaded
configuration, build label and all six ordered layers, and settled transfer
cleanup. The resident image is
`sha256:5b61a7c5852c84492f7bad4e8321e6047a9d728338582a50d6fe00b83e6dcb1e`.

Private lookup keys: native `6f73552af1c2499f872b7807fb387130`,
coordinator `3671436f597c47e3afc2210d6a9b50d2`, case
`5d5cfdc23eb046d2895792626e093dd1`. The first failure stopped the matrix.
No Vulkan, debug-on, unchanged retry, source edit, Wolf restart,
registration, publication or manual removal ran. Before another authorized
attempt, verify that the legacy suite-pad admission binds the canonical
emulator request to the actual live probe and publishes the stock joystick
classification without granting it to unrelated descendants. The failed
case's prepared record is not observed consumption and must not be treated
as such.

### 2026-12-08 10:43 UTC

The legacy broker now authorizes suite joystick metadata for the exact
`integration.py run duckstation/opengl --manifest-version 1` startup command
and other applicable emulator session leaves. Its command check uses the same
builder and manifest as the host. The creator must be the live, owned direct
child of the legacy session, with the installed interpreter and exact probe
arguments after exec. `Source` continues to recheck the probe command, creator
and device identity. The full suite gamepad identity and the required stock
`ID_INPUT_JOYSTICK` classifier result remain unchanged. No maintained legacy
emulator startup caller uses the obsolete direct probe command, so it does
not grant suite metadata.

The [local acquisition regression](../../../../../tests/integration/local/test_input_acquisition_contracts.py)
reproduced the missing udev record before the fix. Afterward the canonical
command and direct producer published and withdrew the record. Unknown,
non-emulator and legacy-inapplicable cases, a wrong manifest version, ordinary
and obsolete direct startup, extra probe arguments, and an unrelated nested
actor with the same probe command all withheld joystick metadata. The fixture
used real process argv, pidfds, ancestry and files, with modeled uinput and
classifier boundaries. The focused acquisition, dispatcher, transport and
host init binding checks passed 69 cases in 8.46 seconds. Scoped Ruff lint,
format and mypy passed across the ten changed Python files.

No image or remote session was run. Next, under the coordinator's lease, build
and deliver the ordinary 43.1 image, then run only `duckstation/opengl` with
debug off and the unchanged budgets. Confirm actual classifier publication
and SDL initialization before assessing stock launch, rendering and normal
exit. Do not count the previous prepared disc as observed consumption.

### 2026-12-08 10:53 UTC

The single packaged 43.1 `duckstation/opengl` case with debug off failed
at `launcher-exit` after 50.40 seconds. The guest reported `ProbeError:
DuckStation source-log writer did not settle`, with no OS errno. The
first exit receipt had the original emulator gone without forced
teardown, stock launcher status 0 and console EOF. The same supervisor
had already proved `ECHILD` and report EOF and returned 0 itself, but
classified the launch tree as `abnormal-descendant`. This was not a
deadline expiry: 13.567 seconds remained at the failed collection.
The private 64 MiB tmpfs receipt retained 17,555 untruncated bytes, but
did not admit terminal log EOF or writer settlement.

The legacy suite-pad fix reached its intended live boundary. Stock
`udevadm` published `ID_INPUT_JOYSTICK=1`; the same event device and its
udev record validated before and after initialization. Mapped stock
SDL 2.32.8 initialized through mapped libudev, and the probe qualified
the suite controls before stock configgen consumed the controller.
Strict replay accepted the earlier prepared request as
`saved-request-unobserved`, not prior consumption. This run's prepared
and independently observed records matched that request: the pinned
original actor opened the selected disc by member device and inode.

The original DuckStation actor reached rendered output on authenticated
X11 with the OpenGL visual correction and completed Guide+Start press
and release via stock evmapy/hotkeygen. The provider returned complete
before/after samples bracketing the before-chord publication on the
same clock, with mapped objects and one render-device FD per sample.
Its original exchange returned zero with both EOFs. The 43.1 route
does not claim the native44 independent `gameStop` receipt. The
retained capture was not reviewed, and the debug-off selected and
launcher samples contained no optional project event.

Ordinary build `9874be5efc3b45b3921b3b3352c2eb1c` passed in 90.88
seconds. The exact verified 43.1 base, dependency and compiled archives,
and first five ordered layers matched `1d2196b523484d0cbf16b479ae2c4ba8`.
Only the 2,164,224-byte project TAR changed; its broker matched the
current source. The single guarded upload `0b1276cb27dd438293c3a91ecbfc8eac`
passed in 323.90 seconds with admitted capacity and settled transfer
cleanup. It sent 18,206,421,504 raw bytes and 9,967,736,397 wire bytes
in 316.04 seconds under the existing 18 GiB and 600/900-second limits.
The loaded configuration, build label and all six layers matched
`sha256:46d8914182e777bd64df9dc8eeeae3e91df39e60456111a57a8e16642b3b3ef4`.

The case reused that exact image with the one-byte transfer limit,
without development mounts or revised phase limits. Cleanup revoked
input, found the owned lobby and container absent, and removed disposable
state. All 13 live health observations validated individually with one
Wolf identity and start time. Twelve adjacent Pulse comparisons refused;
all twelve non-Pulse comparisons passed. The canonical reader returned
the failed original result with cleanup complete, not saved acceptance.
Private lookup keys: native `dbc6289d89274705b85b2a96884586ea`, coordinator
`b8a35daaab8743dca2f8aedf0151f9a6`, case `ea28d67011914f009cf52b5f295b1e39`.

The retained supervisor receipt has no descendant wait code, PID/start
or executable identity. The [reaper](../../../../../src/batocera_gow/runtime/source_log_supervisor.py#L498-L534)
can report terminal non-natural completion before its separate exit
sample when a nonzero descendant has already been reaped. The retained
terminal flag does not identify that descendant or its disposition, so
there was no executable inode to compare. Next, preserve bounded
descendant wait evidence on the direct terminal path and join a role
only where its original identity was acquired. Do not relax the
settlement predicate or attribute this to the v44 lingering-bus failure.
No unchanged repeat, Vulkan, debug-on, source edit, Wolf restart,
registration, registry action or manual removal ran.

### 2026-12-08 11:02 UTC

The supervisor now retains up to four original nonzero descendant wait
results even when `ECHILD` leads straight to `complete`, with no earlier
`exit` packet. Each result records PID, signed exit or signal code, and
whether the reap preceded the exit report, followed it, or ran during
cleanup. The sole waiter takes a bounded numeric identity sample before
consuming the same waitable child. An unavailable start tick or executable
is null. A separate live sample, when present, remains distinct from
identity acquired at reap. No argv, path, or inferred helper role is
recorded. The nonblocking supplement appears in the private source-log
receipt and the retained probe as `source_log_exit_evidence`; the frozen
exit receipt, original deadlines, artifact caps and reducer are unchanged.

Two real adopted zombies first reproduced missing evidence, then preserved
exit 17 and SIGTERM separately. Both retained the actual start tick and
an unknown executable, preserved the launcher exit 0 and terminal
`ECHILD`, and still refused writer settlement. The focused local run also
covered the prior live sample, natural exit, cleanup, overflow and saved
receipt controls.

```sh
uv run --frozen --no-sync pytest -q tests/integration/local/test_runtime_evidence_recovery.py -k 'source or settlement or completion or supervisor or stock_wait or direct_abnormal' --basetemp="$(mktemp -d /tmp/gow-ticket03-descendant-XXXXXX)"
files=(src/batocera_gow/runtime/source_log_supervisor.py src/batocera_gow/runtime/diagnostics/emulator_probe.py tests/integration/local/test_runtime_evidence_recovery.py tests/integration/local/emulator_probe_helpers/runtime_evidence_child.py)
uv run --frozen --no-sync ruff check "${files[@]}" && uv run --frozen --no-sync ruff format --check "${files[@]}" && uv run --frozen --no-sync mypy "${files[@]}"
```

Result: 27 passed, 13 deselected in 4.72 seconds; all scoped static
checks passed. No packaged or remote verification ran. Next, the
coordinator decides whether to package this change and run the single
43.1 `duckstation/opengl` debug-off case against the saved request and
unchanged budgets. Inspect its original signed disposition before
considering any lifecycle change. Join a stock role only if the same
child's executable identity was actually observed.

### 2026-12-08 11:13 UTC

The single packaged 43.1 `duckstation/opengl` debug-off replay failed at
`launcher-exit` after 47.173 seconds. The guest's original `ProbeError`
was `DuckStation source-log writer did not settle`, with no OS errno.
The host's subsequent `Native probe did not pass` was a separate
admission failure. The first exit receipt records the original emulator
gone without forced teardown, stock launcher status 0 and console EOF.
The supervisor returned 0 with `ECHILD` and report EOF, but classified
the tree as `abnormal-descendant`. The 64 MiB source-log tmpfs retained
17,555 untruncated bytes. Writer settlement and terminal log EOF were
not admitted. The original deadline still had 13.560 seconds left.

The new `source_log_exit_evidence` survived in both private receipts.
Both copies record the same original nonzero wait:
guest PID `796`, start tick `64989335`, signed code `-9` (`SIGKILL`),
phase `before-exit-report`, not cleanup. No live exit sample or
executable device/inode was available. The PID/start matches none of
the retained launcher, emulator, reaper or uinput actor pins. Neither
the handled evmapy syslog warning nor the
[stock 43.1 stop script's `killall -9 evmapy`](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/utils/evmapy/batocera-evmapy)
ties that role or the signal sender to this wait.

Strict replay admitted case `ea28d67011914f009cf52b5f295b1e39` as
`prior-consumption-recorded`. The prior request and prior observed
selection equaled the new prepared and independently observed
selections. The original actor opened the selected member by device
and inode. Stock joystick classification, mapped SDL 2.32.8/libudev,
19 qualified suite controls and stock configgen controller consumption
passed. The OpenGL-selected actor rendered on authenticated X11 with
the visual correction and exited after the stock Guide+Start press
and release. Same-clock provider samples bracketed the before-chord
publication and each observed one render-device FD. The provider
exchange returned 0 with both EOFs. These observations do not admit
the final backend log or the native44 `gameStop` receipt on 43.1. The
retained frame was not reviewed. The debug-off selected and launcher
samples contained no optional project events.

Ordinary build `e45c05db33814228b0f4f4347f3e2758` passed in 95.387
seconds. The verified base, dependency and compiled archives, and first
five ordered layers matched `9874be5efc3b45b3921b3b3352c2eb1c`.
Only the 2,170,880-byte project layer changed. The TAR contained the
exact current supervisor, probe and legacy broker. Guarded delivery
`83d9a6658f83450cba5789a674a79b5d` passed in 323.720 seconds, with
admitted capacity and completed transfer cleanup. It streamed
18,206,428,160 raw and 9,967,721,157 wire bytes in 315.579 seconds
under the unchanged 18 GiB and 600/900-second limits. The loaded
configuration, build label and all six ordered layers matched
`sha256:23bc90d2c4cc230c06ba28290b955dbbc8ee07a300417c78589a4a9149003521`.

The case used the exact resident image with a one-byte transfer limit,
no development mounts and unchanged budgets. Input revoke and
disposable-state removal passed, with the owned lobby and container
absent. All 12 live health samples validated individually with one
Wolf identity and start time. All 11 adjacent Pulse comparisons
refused; all 11 non-Pulse comparisons passed. The canonical reader
returned the failed original result with cleanup complete, not saved
acceptance. Private lookup keys: native
`f64986f678754080b013ebd7a24d6b3a`, coordinator
`dcffac59c62b4dabb7e26c1e5e416e9c`, case
`08889c6cfe594711ad5c57cb2d6daf1f`.

No repeat or matrix expansion ran. Next, validate a passive live
observer locally before authorizing any further Wolf effect. The
[legacy broker](../../../../../src/batocera_gow/runtime/legacy_input.py#L130-L154)
already publishes source PIDs. Use the stock source as a locator before
the chord, verify its live executable and exact stock script identity
without retaining argv, and join its namespace/PID/start to the original
wait. A shared Python interpreter or a source name alone is not a role
match. If the candidate is too short-lived, an authorized case-filtered
kernel exec/fork observation on the same resident image can capture
identity before zombie conversion. If attribution needs the sender,
observe the matching signal and preserve the original wait separately.
Do not hold actors, change the deadline or weaken settlement. No source
or media edits, Wolf restart or configuration change, or registry action ran.

### 2026-12-08 17:03 UTC

The [installed mapper control](../research/ticket03-retained-smoke-blockers.md#431-stock-mapper-shutdown)
reproduced the failed shutdown class with unchanged Batocera 43.1
`batocera-evmapy` scripts. The new before-chord observer uses the
broker's published PID as a locator, checks it against the owned
subreaper, and retains the same live process's start tick, interpreter
and script identities. With stock Python at app UID 1000, it rejected
duplicate locators and the wrong actor, then matched the stock mapper
to the original `SIGKILL` wait. Settlement still refused. No saved
Wolf run identified the signal sender.

The focused `test_runtime_evidence_recovery.py` selection passed
27 tests with 13 deselected. Ruff, Ruff format and mypy passed for
`runtime/diagnostics/emulator_probe.py`.

The single Wolf development replay, `f6eade4a7d9940a8b5beccb220c0bd9c`,
failed during preparation with clean settlement and no allocated case.
Wolf was running and all four Pulse queries returned zero. The only
sink was `auto_null`; its module supplied `sink_name` and
`sink_properties` but no explicit `rate`, `channels` or `channel_map`.
The native audio guard refused `Configured audio format is unavailable`.
The prior accepted baseline had two configured virtual sinks, not
`auto_null`. No image rebuilt, no upload ran and no service restarted.
The next equivalent test uses the same resident image and coherent
snapshot after the required audio admission can pass.

### 2026-12-08 17:18 UTC

Fixed the idle Wolf refusal without restarting or changing its audio
config. The [PulseAudio source and retained observations](../research/ticket03-retained-smoke-blockers.md#431-stock-mapper-shutdown)
show why the automatic null sink has no format arguments. The runner
now validates the actual default sink and monitor in that idle state.
Configured session routes retain their explicit format requirements.
The original query bytes admitted `s16le 2ch 48000Hz`, even though the
server-wide default was 44100 Hz. 21 focused tests passed; Ruff,
Ruff format and mypy passed for both changed Python files.

Development replay `c438333450c74dd3a11c6f2324d6cb9e` passed preparation,
reused the resident image and created its disposable case with the
verified idle pair. The original game probe refused `members[0].inode`
at `media-selection`, before the game launched. Case cleanup passed.
The initial snapshot retirement reached its operation deadline during
the host process-reference scan. The maintained cleanup operation with
the absolute original run path completed separately; no outcome was
rewritten. Use fresh selected media only to test the shutdown mechanism,
not to restore proof for the earlier disc.

### 2026-12-08 17:22 UTC

Fresh 43.1 OpenGL development run `4a37af4bbac54d7682da7adc5fb67974`
passed idle audio admission, device consumption and the Guide+Start
path. It was not a matched replay. The same live stock evmapy interpreter
and script admitted before the chord matched the sole adopted wait by
guest PID and kernel start tick. The wait was `SIGKILL`, before the exit
report rather than during runner cleanup. The original emulator was
gone, stock launcher and integration supervisor returned zero, and the
kernel reported `ECHILD` and report EOF with 13.57 seconds left. The case
still refused writer settlement. This matches the separately reproduced
stock stop mechanism without observing the signal sender on Wolf.

Case cleanup passed. The snapshot retirement timed out again; explicit
cleanup of the original run with its absolute path completed. Both
remote cases reused the resident image, used development snapshots, and
required no rebuild, image upload or service restart.

### 2026-12-08 17:37 UTC

Implemented the approved stock mapper exception. It retains the original
abnormal wait and matches the mapper's live PID/start and
script against the sole non-cleanup `SIGKILL` wait observed after
Guide+Start starts. It still requires the original emulator and launcher
exits, kernel-empty proof, EOF and complete bounded log before the
original deadline. Retained result admission rechecks those facts and
joins the original pre-exit and private source-log receipts.

Matched Wolf development run `f73fe59ffa544f5f91279114c010a79e` retained
the mapped stock wait 0.482 seconds after the chord started. It failed
after terminal report EOF because the probe reopened the supervisor's
numeric PID as it was exiting (`ESRCH`). The first report had kernel
emptiness, EOF and launcher zero but still lacked the supervisor's wait
status. The probe now samples the original child handle after EOF at
the existing bounded poll interval instead of reopening the PID.
Explicit recovery settled the timed-out snapshot retirement. No
image upload or service restart ran.

### 2026-12-08 17:39 UTC

Matched Wolf development run `f2f0506f761f4e2e800d5959326a9a43` passed
the 43.1 OpenGL debug-off case. The original `SIGKILL` wait remained
visible as `abnormal-descendant`; the owning reaper and stock launcher
returned zero, both original writers were gone, and the complete
17,474-byte backend log settled with 13.628 seconds left. The host
admitted the original saved settlement receipts and refused modified
controls for v44, a different start tick, a changed private wait and
forced cleanup. This is development proof, not packaged qualification.

After the last code edit, 33 focused tests passed; Ruff, Ruff format
and mypy passed for the six affected files. Case cleanup passed.
Automatic retirement of the development reservation did not complete
within its operation budget; the original invocation is not a full pass.
Explicit cleanup completed in 22.93 seconds without changing that
original result. Both attempts used the resident image and a
development snapshot; neither built, uploaded or restarted anything.

### 2026-12-08 18:09 UTC

All four packaged 43.1 DuckStation live cases passed with the same
independently observed disc selection. Normal build
`e0c1c232aecf4955a62bbe5e13e0e91b` took 77.54 seconds. The first five
ordered layers matched the previous verified candidate; only the
project layer changed. The installed supervisor and validator loaded
under stock Python 3.12.8. Guarded delivery
`236a319520524c49bda278785a6cecdf` verified the exact image and
completed cleanup in a 312.57-second invocation. No source mounts,
second upload, profile change or Wolf restart ran.

| Renderer and debug | Native run                         | Exit time left |
| ------------------ | ---------------------------------- | -------------- |
| OpenGL off         | `68e9b3c6b0694b51b14ee96178ba0333` | 13.565 s       |
| Vulkan off         | `8bed7eebdbe4451e9705eda40792fed9` | 13.523 s       |
| OpenGL on          | `af2e2e7f59c14929bcbda6edc6103ef8` | 13.523 s       |
| Vulkan on          | `c4589f38b7624c7f8eaa4dd272460153` | 13.573 s       |

All four kept the claimed stock mapper's original wait and completed
case and outer cleanup. Both off launcher streams had no optional
wrapper event. The two on streams retained the selected renderer,
correction applied for X11 OpenGL or skipped for Vulkan, and entry to
the stock exec. A device-free installed configgen/wrapper control also
emitted those Vulkan events only when on; it did not test rendering.

The earlier combined debug-on invocation was interrupted, not replaced
by the later successes. Its four Pulse queries returned zero but mixed
the outgoing game sink with the idle monitor; Vulkan did not run.
Explicit recovery completed. The [snapshot evidence](../research/ticket03-retained-smoke-blockers.md#pulse-snapshots-across-session-shutdown)
keeps that race distinct from audio admission and code behavior. The
canonical saved reducer refused the two off runs for meaningful shared
health changes. Neither result is a saved-proof pass.

### 2026-12-08 18:14 UTC

43.1 Canary with debug off (`04177cfc98274015b1b8c67ad60fd4e4`)
passed live automated checks and clean teardown, with visual review pending.
Both fresh and cold frames show the selected title with Press START before
input and the Sign In dialog after START. The review command could not
admit the retained report: `Original shared service health meaningfully
changed`. No accepted review was published.

Canary with debug on (`b486caa96f4d4b08a7737812e9813eec`) passed the
guest probe but the live coordinator interrupted on `Configured audio
endpoint is missing or ambiguous`. Both lobby and outer cleanup passed.
The original Windows launcher samples retained Winebus initialization
and cold readiness events with debug on and none with debug off. They
prove emission on these paths, not parity acceptance or a successful
canonical review. No additional build, upload or restart is needed to
continue from this candidate. Do not repeat the live matrix unchanged
to work around shared audio observation.

### 2026-12-08 19:54 UTC

Added one bounded, read-only Pulse reobservation for an exact owned
route disappearing during teardown, including when Wolf removes the
case container before it removes the lobby sink. The discarded split
sample remains available privately. Nine focused snapshot and
logical-health tests passed; Ruff and format checks passed on the two
production modules, and mypy passed on those modules and the changed
test file.

The exact resident 43.1 Canary debug-on replay
(`3e04757abe3e4a369dadbc6d17e93be7`) passed live automation and cleanup.
Fresh and cold captures both show Press START followed by Sign In.
Visual review remains pending in the canonical report because saved
admission still rejects `Original shared service health meaningfully
changed`. No accepted review was written.

The resident v44 debug-on OpenGL replay
(`017ed29c3df649e8a034bad6eb4998f6`) passed packaged live automation and
cleanup; it reused a previously observed disc selection. Neither
successful replay entered the reobservation branch. The v44 retained
launcher stream reached EOF without truncation but contained no project
events. An installed control at the app UID through stock `Command.run()`
and the installed wrapper PATH emitted settings, correction and exec with
debug on and none with debug off. This distinguishes a live-route gap from
an unconditional stock relay failure. See [the research record](../research/ticket03-retained-smoke-blockers.md#v44-project-event-relay).
No new image was built or uploaded and Wolf was not restarted.

### 2026-12-09 06:49 UTC

The resident 43.1 Canary replays passed on the exact same packaged image
and explicit media selection with the same case declaration and deadlines.
Debug on (`368e933812894a398e7a63f0ca2a2ba8`) and debug off
(`fb166ad7007345ee8042704e96fb1c5e`) both passed behavior, diagnostics and
owned cleanup. The shared Pulse comparison admitted both saved origins.

I inspected the fresh and cold before/after captures from each run.
START opened the Sign In dialog from the game title in all four pairs.
Canonical review recorded each judgment against its original case report.
`batocera-gow-native report --require xenia/canary` passed on both reviewed
children. Original records remained unchanged. Debug on retained 11
fresh and nine cold Winebus project events; debug off retained none.
This verifies Canary parity, not signed-in gameplay or full ticket03
acceptance. No rebuild, transfer or service restart ran.

Resume with the v44 DuckStation debug event boundary and the separate
43.1 frontend timing contract. The all-files gate now passes Detect
Secrets but still reports existing Canary lint and transport typing
findings. Do not repeat Canary to resolve those checks.

### 2026-12-09 06:58 UTC

Fixed the Canary review fixture's lint findings without dropping
its original output or artifact refusal checks. The Windows observer
fixture uses a fixed checked-in child and still publishes through
the same production writer. Fixed the transport fixture annotations
and patched `os.execv` at its defining module. All nine configured
hooks passed. Ticket15 is Done. Remaining ticket03 work is the
v44 DuckStation event path and the separate 43.1 frontend timing proof.

### 2026-12-09 07:04 UTC

Reproduced the v44 event gap on the exact resident image in a 1.70-second
read-only, networkless container at the app UID. Stock `Command.run()`
under asyncio gave the installed wrapper a FIFO and relayed its one
intentional refusal event only with debug on. Under stock's actual
uvloop, the wrapper got Unix stream stderr and neither setting emitted
an event. Both routes received the selected flag and reached the exact
installed wrapper. The same ordinary refusal, original stock exit 1
and complete output EOF survived all four controls. This explains how
the retained OpenGL replay captured stock stderr but missed project
events. See the [research](../research/ticket03-retained-smoke-blockers.md#v44-project-event-relay).

The writer now supports that Unix stream with one nonblocking send per
bounded line. The existing pipe splice, field/byte limits and ordinary
errors are unchanged. Regression cases use the actual wrapper's exec
path with blocking socketpair stderr, available or full, on and off.
An additional local control exercises a Python-wide default socket
timeout and refuses a datagram sink without changing descriptor flags.

Coordinator verification, not run by the worker:

```sh
uv run --frozen --no-sync pytest -q -p no:cacheprovider \
  tests/unit/runtime/test_project_debug.py \
  tests/integration/local/test_duckstation_wrapper.py -k \
  'test_project_debug or unread_stderr or root_owned_stderr'
```

Next, verify the corrected source with one coordinator-owned v44 OpenGL
debug-on development run using the same admitted observed disc and
existing deadlines. Require the `settings`, `correction` and `exec`
events in complete private launcher output, alongside the unchanged
behavior and cleanup predicates. This device-free experiment did not
exercise rendering/input or qualify any new packaged image. No build,
upload, Wolf action, restart or Git mutation was performed.

### 2026-12-09 07:10 UTC

Fixed the root-owned stderr fixture's staging, not the runtime writer.
The coordinator's fresh local run passed 163 tests and failed all eight
privilege-drop cases. The four available-pipe controls reported a missing
`batocera_gow.runtime.integration_logs` import. The four saturated-pipe
controls timed out while Python tried to write the traceback to unread
stderr. Neither failure reached the wrapper's event writer.

The fixture now stages the real runtime package and its transitive imports
outside the checkout with modes readable by the dropped app UID. It omits
host/build code and bytecode caches, and clears inherited
`GOW_NATIVE_RESULTS` so these controls stay on the ordinary wrapper path.
The direct and stock-shaped routes, credential and descriptor assertions,
pipe capacity, deadlines, and read-after-exit proof are unchanged.

Next, the coordinator verifies the focused `root_owned_stderr` controls
with a fresh `--basetemp` and the affected socket/pipe checks above before
the v44 run. No checks or Wolf actions ran in this fixture correction.

### 2026-12-09 07:17 UTC

The event writer, startup, DuckStation and Xenia checks passed: 171 tests
with an isolated pytest base directory. All nine all-files hooks passed
on the final formatted files, including Detect Secrets.

The v44 debug-on development case in `3a62fe51a8844e3f91dd94f8236d3088`
passed behavior, diagnostics and case cleanup with the previously
observed disc. Both launcher streams reached EOF without truncation.
The retained stock relay output contained the `settings` event
(OpenGL/Wayland), the `correction` event (native Wayland skip) and the
`exec` event. The outer run failed on unresolved development reservation
cleanup. Maintained `cleanup --from-run` completed without resuming the
test or changing its original result. This proves the real Wolf event
path with development staging, not packaged acceptance.

The current saved reducer also refused all four retained 43.1
DuckStation runs: their original Pulse Docker inspection or owned
absence proof was unavailable. Their recorded live passes still stand;
the newer Canary proof cannot replace missing observations in those
older runs.

### 2026-12-09 07:32 UTC

Normal build `969a857215944ddb8912f6ac691468fd` completed using the
verified v44 stock base. The first packaged preparation refused before
streaming because the resident-only settings set a one-byte archive
envelope. The corrected invocation used the standard 32 GiB cold
envelope for the first run and required exact resident reuse for the
second. No beta registration or restart ran.

The new image passed packaged v44 OpenGL debug on
(`c712d89ad8fb4a2bbbfe449c939ab548`) and debug off
(`c7c9b85787694940baf5028b3bfad084`). Both original live and canonical
saved outcomes passed; both kept their exact image, declaration and
observed media selection equal. Behavior, required diagnostics,
launcher EOF without truncation, and owned cleanup passed in both.
The on capture contains `settings`, `correction` and `exec`; off
contains zero project events. This covers the affected v44 OpenGL
path, not every v44 startup/input scenario.

### 2026-12-09 07:33 UTC

The targeted 43.1 OpenGL debug-on replay `a12d513048074762bea5186c31a1aa57`
reused the resident image and prior disc. Behavior and owned cleanup
passed, but required provider diagnostics failed. The host summary says
the original actor/boundary differs. The actual actor receipt is
identical; the original provider payload says `coverage=unavailable`
and has no boundary. It reports `ENOENT` for a range in the original
actor's `/proc/<actor>/map_files` during the mapping join, consistent with
a mapping changing between observations. This is missing provider proof,
not a different actor, audio admission failure or logging regression.
Debug off was not run. The original failed report stays failed.

Ticket13 owns provider acquisition. Resume this comparison only after
that boundary can retain a complete passive bracket when mappings change.
Do not accept a partial sample or delay the stock actor/input to acquire it.

### 2026-12-09 07:51 UTC

The v44 `frontend/full` cases passed behavior, mandatory diagnostics and
owned cleanup with debug on (`0d36a30fe3884b35aa9a1f550a1ca013`) and
off (`f41e18cda30148d4bfe66b3e33ea8d15`). I inspected all seven frontend
captures for each run: both ready frames show the Atari 2600 carousel;
both keyboard interactions show the real EmulationStation main menu;
both RetroArch backends show the No Core menu before returning to
EmulationStation. The canonical reviewer published separate accepted
children `7ab76d7dcb704b249edbe272475aeedd` and
`32d3116e809c43a0bfde4bef19d83a4b`. Both passed saved admission.

The same debug-off invocation also passed the focused stock-context
pointer receiver, including saved admission. Debug on uses the same
resident build for the matching receiver check. No new upload, beta
write or restart ran for the frontend or receiver checks.

### 2026-12-09 07:52 UTC

The v44 debug-on receiver run `d3155e9bed5048588e0398487620aac5`
interrupted in the scenario. Diagnostics and owned cleanup passed, not
the case. The outer error `Audio observation is not an array` came from
validating an already failed health record. All four original `pactl`
queries returned zero. The inner error was `Configured audio endpoint
is missing or ambiguous`: `info` still named the exact test lobby's
default sink and monitor, while both lists showed only the idle pair.
The current transition recognizer expects the outgoing sink to remain
in the list while its monitor is gone. It never reobserved this earlier
withdrawal. Keep ordinary missing endpoints and unrelated routes strict.

### 2026-12-09 07:54 UTC

The snapshot recognizer can now request its one bounded reobservation
when both owned endpoints are already absent from the first listings.
Those listings must show the singleton reciprocal PulseAudio
`auto_null` pair from `module-always-sink`. The exact owned route may
still appear in the earlier Docker inspection, but no other configured
application route may be present on that server. The existing owner and
fresh-snapshot checks still decide whether to accept the second
observation. The discarded sample keeps the original query bytes and
exits. Nothing changed in the receiver deadline or saved comparison.

The local subprocess-transcript fixture uses the retained wire topology
and tests unowned defaults, missing, broken and duplicate fallback
endpoints, unrelated or duplicate configured routes, failed queries
and a lobby still present on the second observation. Next, run the
snapshot and logical audio fixtures in `test_remote_operation_contracts.py`,
then repeat only the matching v44 receiver debug-on case on the exact
resident build. No checks or target operations ran in this tranche.

### 2026-12-09 08:04 UTC

The coordinator's combined check passed the focused Pulse helper tests, but
all 23 Docker snapshot disappearance cases stopped before their intended
assertions. The owned container inspection named a different server from the
delivered helper's Pulse snapshot, and the Docker model had no mounted app
route to that server.

The fixture now uses one selected socket for preflight, the Wolf runtime
mount and the owned container's inspection. Its successful Pulse queries
show the protected pair throughout and the exact lobby pair while the
owned app runs. The Docker model supplies the inspection, and the local
Wolf API reports the same lobby until teardown. The assertions, production
helper and ticket15 gates are unchanged.

Next, the coordinator reruns the two affected witness selectors with a
fresh pytest base directory:

```sh
uv run --frozen --no-sync pytest -q -p no:cacheprovider \
  --basetemp="$(mktemp -d /tmp/gow03-audio-witness.XXXXXX)" \
  tests/integration/local/test_native_integration.py::test_bound_owned_disappearance_during_snapshot_preserves_normal_completion \
  tests/integration/local/test_native_integration.py::test_snapshot_disappearance_never_hides_unknown_or_incomplete_observations
```

No verification or target actions ran in this fixture correction.

### 2026-12-09 08:06 UTC

The v44 debug-on receiver `343e21c36d6341c9b6a626d5bcbbd04b`
passed behavior, diagnostics, cleanup and canonical saved admission
on the same packaged build as the debug-off receiver. The live run did
not enter the new Pulse withdrawal branch. The focused retained-wire
fixture proves that branch; the live run proves the receiver comparison.

The v44 Canary replay `efdddc4902b140bf902b3a252e1049d7` refused the
previous private selection for a changed inode before launch. The missing
`gameStop` is secondary. A separate fresh selection
(`79645dee6c33488fa0ebe30d701eb131`) passed the actual guest Canary
probe. The outer run still interrupted on the previously supported
split Pulse shape (old sink, missing monitor). It retained a fresh,
healthy idle-only observation with the same Wolf epoch, but did not
admit withdrawal. The retained second observation contains only health,
not the fresh lobby/container operands needed to tell which admission
predicate refused. Do not widen that guard or repeat the fresh
selection. Any next live comparison must use this run's observed
selection and independently prove withdrawal of its exact new lobby.
Both launcher streams reached EOF. The fresh capture retained 11
allowlisted Winebus events but was truncated; the cold capture retained
nine without truncation. Neither changes the original interrupted status.

### 2026-12-09 08:12 UTC

The isolated checkout verification passed 34 focused Pulse, Docker
disappearance, and proof-reconciliation cases. The corrected fixture
lets the real helper reach its intended observation. With settled cleanup,
an interrupted case produces an interrupted aggregate; an unverifiable
cleanup remains failed. The tests still require no later case or input
after the interruption. These checks do not supply the missing live
legacy bracket or v44 Canary withdrawal evidence.

The final scoped run after lint fixes passed 192 tests across the debug
writer, startup, wrapper, remote snapshot and caller boundaries. All
nine `pre-commit run --all-files` hooks then passed, including typing
and Detect Secrets. The ticket remains blocked only on the live proof
and timing decisions named above, not a staged baseline or a local
lint/typing failure.

### 2026-12-09 22:40 UTC

Ticket20 supplied the locally verified legacy modeline collector and
validator. On Wolf, 43.1 development run `f8607937927a4b57bfd4e424bf43ea26`
verified the actual 1280×720 frontend. The independently checked Wolf
producer was 60 Hz. The active RandR mode retained a 74.500 MHz clock
and totals 1664 by 748, which agree with stock's 59.86 Hz answer.
All four original queries exited zero. The case passed behavior,
diagnostics and cleanup; visual review remained pending. The outer
invocation failed on development reservation cleanup. Maintained
recovery settled it without changing the original result.

Reuse the verified base to build one ordinary image for matched
packaged frontend smoke. The development result does not establish
packaged acceptance and does not require repeating the old failed
frontend invocation.

### 2026-12-09 22:59 UTC

The ordinary 43.1 build `f35d316b131a40f795b938218bc1ca17` passed the
packaged 720p `frontend/full` comparison with debug off
(`ca16a3d5a6004accbf9bf742de5ea175`) and on
(`e5b955941cdf4862a3be541bc1adde01`). The first case used one maintained
cold transfer. The second reused the exact image with no transfer.
Both passed behavior, diagnostics, owned cleanup and the revised mode
check: Wolf 1280×720 at nominal 60 Hz and stock 59.86 Hz matching the
authenticated fixed modeline.

Both ready frames show EmulationStation's Atari 2600 carousel, with
Favorites and Atari 800 flanking the selected system. The canonical
review published `babcccab3a884dfe9b7ff2568f974ed8` and
`2490724ce2684439878e8af8dea32537`; the saved frontend reducer admitted
both. No restart or beta registration ran. This closes the 43.1
frontend timing blocker, not the separate 43.1 provider proof,
v44 Canary withdrawal, or ticket12's full mode matrix.

### 2026-12-10 02:17 UTC

The resident v44 build `969a857215944ddb8912f6ac691468fd` passed
packaged Canary with debug on (`a90ab63ca7af405ca327f8f467a89aba`)
and off (`62e4ea75365a42eab62ede357fa22f6a`). Both replayed the
same observed media and passed behavior, diagnostics and owned
cleanup. In both fresh and cold phases, the actual title screen
advanced to the in-game Sign In prompt after controller input.
Saved reviews `2837bbdde4484b18bd69dea45f5ac6b6` and
`dcec17a55297479a917187007cd5d0d1` passed independent admission for
the two debug settings. No restart or rebuild was needed.

The failed withdrawal resample now retains the exact lobby-presence
and container-running facts without changing admission or retrying.
The 15 focused transition and caller checks passed, as did Ruff lint
and format. Neither successful Canary run needed the resample, so the
older refusal's missing operands remain unknown. No historical failure
was promoted.

### 2026-12-10 02:35 UTC

The provider collector now discards an incomplete sample only when the
failed map range disappeared and the original pinned actor and ancestry
still match. It retains the last discarded range failure and still
requires a complete bracket inside the original deadline.

43.1 OpenGL passed with debug on (`6055cd01e2584d6ebe8074aacd88d128`)
on `f35d316b131a40f795b938218bc1ca17`: both provider samples and
owned cleanup passed, without a withdrawn range on that run. The
matched off run `f3b0857201da407c8d236e3882b5616a` failed before
actor publication: `Missing or oversized process arguments` under
`emulator-startup`. Cleanup passed. A real same-name zombie reproduced
the exact discovery exception locally without entering Wolf or PID 1.
The exact cause of the remote instance remains unconfirmed.

The discovery fix keeps malformed live reads strict, but classifies an
exited candidate as gone to the existing scanner. The fast-boot
fixture now holds an actual pidfd for the asserted live renderer
barrier. The final focused selector passed 37 tests; Ruff lint and
format and mypy passed. An earlier all-files hook pass reached Detect
Secrets, which updated the baseline and needs a final stable rerun.

The replacement 43.1 build `fb3e8dfafc2542d09f3c4361b082f214` reused
verified stock preservation. The first transfer was refused before
streaming by the resident-only image byte limit. An explicit standard
32 GiB envelope admitted one cold transfer; debug on then reused that
exact image.

OpenGL off (`664d61d38b05420bad3408d76c341870`) and on
(`bee4c7fca9e841cda24f376487c4114d`) passed live and saved admission.
Both consumed the same observed disc and admitted a complete provider
bracket. Both launcher streams settled without truncation. Off emitted
no project events; on emitted settings, both correction events, and
exec. Neither run exercised the map-withdrawal recovery branch.
The stable all-files rerun passed all nine hooks, including Detect
Secrets. Only v44 OpenGL needs renewed evidence after the shared
candidate-lifetime change; the previous Canary and frontend cases do
not execute that code.

The rebuilt v44 image `b5b3044b285642a6ba491165ac33c4b5` reused
verified stock preservation and needed one cold delivery. Off
(`95d294642f5a449782a8a3a2a59b128a`) and on
(`14cfd1897915476aa354911ad18833f8`) passed live and saved acceptance
with identical observed disc selection and scenario assertions. Both
selected and used OpenGL, proved the provider bracket, exited without
forced teardown and retained complete untruncated output. Off emitted
no project events; on emitted settings, correction and exec.

Final review confirmed that map recovery drops entire incomplete
samples without moving the deadline, process discovery keeps the live
argument gate, and Pulse evidence adds no admission path. The focused
local control reproduced withdrawn mappings and the same-name zombie,
not their occurrence in these successful runs. No Wolf restart,
registration, production-state edit or release publication was needed.
