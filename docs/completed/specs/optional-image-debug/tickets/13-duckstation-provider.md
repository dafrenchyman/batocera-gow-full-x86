# 13: Require DuckStation actor, driver-source and GPU evidence

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Add a maintained read-only provider collector/consumer to both actual DuckStation GL/Vulkan cases on43.1 and44. Capture from the same game actors and preserve existing active-renderer/platform/window/backend-log proof; do not create provider-only launches.

Required inputs are ticket05's owned lifecycle/phase/evidence adapters, authorized target GPU/source views and selected private disc. Preserve paired selection and original actor identity. Pin actual gameStart/media/executable ancestry and kernel lifetime, join maps/map_files/actor-root backing identities to image/injected sources, and correlate actor render FDs with host sysfs/kernel-device facts.

Retain complete passive samples before/after normal before-chord publication using valid clock domains. No actor hold, observer-ACK delay, extra privilege, hash, filename/version/count gate or deadline extension. [Provider method and limits](../research/runtime-proof-contracts.md#renderer-provider-and-device-evidence) distinguish loaded-object provenance from exclusive execution.

Both positive renderers passed in packaged and SSH development mode,
with debug off, on the exact corrected 43.1 and 44 images. The original
packaged proof is retained and the development invocations independently
settled their snapshots, reservations and case resources. See
[Progress](#progress) for exact origins. The development passes do not
qualify packaged images or replace whole-matrix acceptance.

The [ticket 03 range correction](03-project-debug.md#2026-12-10-0235-utc)
retains the last discarded range failure. It discards an incomplete
sample only if the range disappeared and the original actor and ancestry
still match. Only a complete bracket inside the existing deadline can
pass. No installed witness here claims to have exercised that recovery.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contract: renderer and provider requirements in the [shared case inventory](../spec.md#shared-case-inventory-and-command-interface). Ticket05 owns the common collection path; this ticket owns the adequate provider declaration, real acquisition and validator. Exact image, authorized target GPU/device visibility and paired private disc intent from ticket14 are runtime inputs.

- [x] For 43.1/generic and 44/v3, `duckstation/opengl` proves selected versus active OpenGL, selected stock Qt platform/window and bounded pinned backend output.
- [x] For both selections, `duckstation/vulkan` proves selected versus active Vulkan with the same platform/window and backend-output requirements. Both renderer contracts apply in packaged and development modes, including debug off.
- [x] The owned actual game actor is bound to stock launch ancestry, executable, private media and kernel lifetime. Same-name or version helpers and replaced actors cannot provide proof.
- [x] Mapped backing objects join actor-root/image/injected-source and mount provenance, keeping stock and injected identities separate and rejecting misleading filenames or wrong backing.
- [x] The actor's render-device FD major/minor joins host sysfs GPU and kernel-driver facts; a host device or driver name alone is insufficient.
- [x] The last complete sample before and first complete sample after normal before-chord publication bracket the same actor and its renderer/input/exit report in valid clock domains. Missing or wrong brackets do not pass.
- [x] Known unavailable resources block before actions. Failed required acquisition after the reached stage fails diagnostics independently of rendering.
- [x] Actual producer, transfer and retained consumers admit the complete proof from the same game run without extra launch, actor hold, input delay, privilege increase or deadline extension.
- [x] Real process/object controls and exact four renderer/release packaged outcomes prove acquisition. Focused development proof also exercises the required path without treating it as packaged qualification. Docs state passive, non-atomic and non-exclusive proof limits.

## Blocked by

- [05: Cut over to the shared foreground integration command](05-shared-integration-runner.md)
- [06: Settle the original SSH development reservation and snapshot](06-development-snapshots.md#2026-12-13-2118-utc)

## Progress

### 2026-12-06 10:16 UTC

Implemented the read-only collector in `runtime/diagnostics/renderer_provider.py`
and strict private consumer in `renderer_provider_contract.py`. The probe
publishes its original game actor before metadata helpers. It retains actual
stock launcher/media argv, executable and namespace identities, start ticks and
clock domain. Native44 also binds the existing root gameStart receipt;43 uses
the actual configgen invocation and its direct stock child. Actual43 acquisition
remains unproved.

The collector joins maps, followed map_files, actor-root objects, selected
injected-source inodes and kernel mount records. It keeps image and injected
objects separate, resolves aliases inside the actor namespace and reports
unresolved optional aliases without inventing missing mapped implementations.
Actor DRM render FDs join actual host sysfs PCI/vendor/device/kernel-driver and
kernel/firmware records. Names, version strings and historical object counts
are not identities.

`host/renderer_provider_observation.py` owns one bounded foreground SSH child
after allocation and before ordinary creation. `renderer_provider_remote.py`
provides fixed read-only prerequisite/observation actions through the existing
authorized helper. No daemon, detached observer, extra privilege, actor hold,
observer acknowledgment, altered input ordering or deadline extension was added.
Complete passive samples bracket the normal before-chord publication. These
are not atomic snapshots, exclusive-use proof or transient-exclusion proof.

The live and retained admission hook requires the original transferred stdout
to equal the retained proof, independent exit/EOF/settlement facts, the selected
preflight GPU/source, the original actor artifact and the normal boundary bytes.
It then correlates the same actor with the existing final renderer/input/exit
report. Missing required acquisition fails diagnostics separately from observed
behavior. Required collection does not depend on verbose debug.

Focused evidence:

- After the final guest edit,47 process/object/protocol and command-caller
  checks passed in0.57seconds. The26 provider checks independently passed
  in0.47seconds. Narrow Ruff/check-format and strict mypy passed over the six
  new maintained source/test files. Evidence is retained under
  `/tmp/g13f.ICEAoc` and `/tmp/g13e.p8cjD5`; the final host prerequisite adapter
  also passed its focused Ruff/mypy check.
- The real local mapping fixture reached an actual followed-map_files
  permission refusal. Its JUnit property explicitly records acquisition as
  unavailable. This is failure-path evidence, not a positive mapped-source join
  or GPU observation. An earlier otherwise passing test invocation failed
  pytest's unrelated shared temporary-directory retirement; subsequent commands
  used their own temporary root, without suppressing that error or deleting
  another run's files.
- One separately authorized maintained remote `provider-preflight` completed
  in0.7513seconds with helper exit0, received payload, both pipe EOFs and settled
  owned descendants. It observed the selected running Wolf, socket metadata,
  injected volume, render226:128, PCI0000:01:00.0, NVIDIA vendor/device and actual
  kernel/firmware records. Socket metadata is not API-health proof. Existing root
  self-map_files access succeeded without new privilege. Original private facts
  and transport bytes are retained in
  `/tmp/g13-remote.8cCEGv/fb825b263b194a6397f20b0994e26179`;
  directory/file modes were0700/0600. The read-only window was returned to08.

No game, container allocation, input, operator-media access, image build, service change,
registry or Git operation ran for this ticket. No installed GL/Vulkan actor
bracket on either release has been observed. Both development and final
packaged/debug-off acquisition, normal frame/input/lifecycle completion, and
unchanged-deadline proof remain unchecked. Shared global checks and final review
remain with the coordinator.

Next, finish06's staged proof and obtain08's exact compatible ordinary images,
delivery admission and a fresh native case/resource grant. Run the four packaged
GL/Vulkan/debug-off leaves with the recovered original paired selection, preserve each
whole case's original evidence and inspect an acquisition failure before any
separately authorized continuation. The prerequisite receipt does not authorize
those actions or replace their required actor observations.

### 2026-12-06 10:52 UTC

Migrated the foreground producer and its actual settlement callback to
`observation_command()` and the checked `ProviderCommandTransport` interface.
SSH request/delivery/observation use the same checked loader command. This is an
interface for06's local transport, not a claim that the local backend is done.
The observer tightens to the original scenario deadline. Existing helper cleanup
remains a separate bounded settlement allowance, never acquisition time.

Unresolved settlement retains the original acquired stdout/stderr bytes,
independent exit/EOF/settlement facts and original exception before rethrowing.
These partial private artifacts cannot satisfy normal provider admission. A real
publisher-quota fixture exposed loss of the original interruption; publication
failure now stays separate and cannot replace the primary observer failure.
Uncertainty prevents safe continuation even if later cleanup settles the child.

The31 focused provider/callback checks passed in1.22seconds under
`/tmp/g13i.xN5Xxa`. After the final observer typing correction, five real
callback/owned-child/deadline checks passed in0.86seconds, and the four changed
source/fixture files passed strict mypy and Ruff under `/tmp/g13j.rFBjH4`.
The coordinator's host file also passed its narrow undefined-name check.
`native_integration.py` and `native_preparation.py` were handed exclusively to
06's LocalStagingCompletion owner. The remaining13-owned shared guest hooks are
the10 Wine raw-evidence callsites and12's original-deadline resolution callback;
their coherent closure and focused caller checks precede the next08 capture.

The coordinator queued native acceptance after06's exclusive staged window and
08's both-release ordinary-image/delivery admission. The four packaged/debug-off
DuckStation GL/Vulkan cases may jointly cover03's debug-off evidence. No additional
full development game matrix is authorized: use06's real development system
transport proof and the focused producer/consumer fixtures unless an actual
uncovered edge requires a new grant. No13 native allocation is currently authorized.

### 2026-12-06 11:10 UTC

Released13's runtime provider modules, emulator probe/lifecycle and host transport
for coherent capture after the corrected10 fast-child receipt freeze and12's
final module freeze. The two Canary callers use `checked_readiness` with
fresh-warm/cold-warm/settled-cold private labels and the unchanged command bound.
Positive MrBoom recipes attach `resolution_contract` through a callback receiving
the existing lifecycle startup deadline. Acquisition consumes that deadline;
expiry is rejected before another runtime observation. No new40-second interval,
actor hold or input acknowledgment was introduced.09 registered the required
resolution/Wine artifacts;16 consumes the existing pure resolution validator,
so no unused second transport wrapper was added.

Eight focused actual lifecycle/probe/collector caller checks passed in0.39seconds;
strict mypy passed on the five source/caller files (`/tmp/g13m.SGruQr`).
These include real absent-producer and expired-clock failures through the probe
and collector, with original private exception details. The preceding wider
caller run passed202 checks and exposed two obsolete05 fixture expectations:
classification-only `available` was not an original-stream fact, and pre/post
settlement publication failures are independent. The fixture now requires the
original complete byte/EOF/failure facts, both distinct receipts and both
publication failures; no runtime compatibility alias or weaker assertion was
added. The final four affected probe checks passed in0.23seconds and the changed
receipt's statement metric passed (`/tmp/g13n.BpL1oA`).

Source undefined-name/import checks and the two lifecycle caller files' Ruff
checks passed. The inherited first-use fixture's57-statement Ruff finding was
reported to the coordinator for final shared QA; its implicit-import mypy issue
was corrected by importing the canonical publisher. No native game observation
was added. All native acceptance criteria remain unchecked pending the queued
four packaged cases and their authorized resource handoff.

### 2026-12-07 00:20 UTC

Closed the assigned provider/transport test typing findings. Frontend tests now
import `load_producer_mode` from `resolution_adapter`; receiver tests import
`RECEIVER_CASES` from `integration_cases`. LSP definitions and references
confirmed both owners. No guest re-export or compatibility alias was restored.
The provider observer assertion requires the optional proof to exist before
access. Exception contexts retain the real filesystem failure and its translated
cause without a possibly unbound result. The unavailable-display override keeps
the inherited `capture_image(path)` keyword and unchanged `OSError`, with the
coordinator-approved local ARG002 exception.

Ruff ALL and format checks passed on the four assigned test files. Strict mypy
passed with `MYPYPATH=src` so the narrow invocation checked the actual source
imports rather than treating the installed package as untyped. Scoped
`basedpyright --level error` passed on those tests and ten actual source modules:
the frontend, resolution adapter, case inventory, three transport probe modules,
emulator probe, provider collector/contract and host provider observer.

This was static test cleanup only. No behavioral tests, native/image actions or
product changes ran, and no installed actor/provider acceptance was established.
The ticket remains Blocked with all original acceptance criteria unchanged.
Next, the coordinator integrates the shared all-files gate and resumes the
authorized installed evidence work after its existing prerequisites are met.

### 2026-12-13 21:42 UTC

Read-only saved admission accepted `duckstation/opengl` and
`duckstation/vulkan` separately in each original:

- `006e4957a280477eb9056cc24483ef83`, build
  `9332e146a3924a5196e7f4cd8e96c2d3`: 43.1/generic, debug on, both
  active renderers on Qt XCB.
- `972f5aa9b1da4969b10a66b5d9b237ce`, build
  `3da4cec65ab9415db521bf50a77561f5`: 44/v3, debug on, both active
  renderers on Qt Wayland.
- `a51aefb50b274881a23cba14f3495697`, the same v44 build, debug off,
  paired exact replay on Qt Wayland.

All six original cases passed behavior, diagnostics and cleanup. The
v43.1 original aggregate still shows visual review pending; the v44
debug-on aggregate still records two unrelated frontend failures. The
original observer stdout decoded to the retained proof, with child exit
zero, both EOFs and settlement. Each bracket matched the original
before-chord and actor receipts, joined image and injected mapped objects
and bound the actor's render FDs to the selected host device. The pinned
backend log settled untruncated. Both renderers in each run used the same
observed disc; the debug-off replay matched its private request as well.
The public projections contained neither media identity nor paths. These
samples are passive, non-atomic and do not prove exclusive driver use.

The old development runs `f2f0506f761f4e2e800d5959326a9a43`,
`3a62fe51a8844e3f91dd94f8236d3088` and
`811631630f3b4779b365e45fc6b55b6d` all failed the outer reservation
cleanup. Their inner 43.1 OpenGL, v44 OpenGL and v44 Vulkan pre-chord
refusal respectively passed behavior, diagnostics and case-owned cleanup.
They do not supply a passing whole development invocation or positive
development Vulkan evidence.

The local model now uses the provider preflight wire and real owned child
transport with a missed bracket. Both media fixtures passed: an empty library
blocks with no exit coverage; a selected disc with missing BIOS fails without
launching the stock actor. The real coordinator preserves a typed missing
render node or injected-source prerequisite before allocation. Proven
no-allocation cleanup settles that case without making it pass, and the
independent sibling still runs. Contradictory preflight replies fail; a
missing required actor sample still fails diagnostics after rendered behavior.
The modeled device is not GPU evidence.

The provider, Qt Wayland and stock-completion selection passed 74 tests.
Both media variants, both modeled OpenGL exit variants, a Vulkan
renderer/provider caller, renderer/backend refusals, and the five shared
allocation/paired-selection caller checks passed in focused runs. The
three preflight disposition controls passed, including continuation to
the independent sibling. Scoped Ruff, format, strict mypy and
Basedpyright passed. The whole modeled-owner matrix was not run. No
guest code changed, and no remote command or new runtime case ran.
The operations guide documents the verified host distinction.

Next, satisfy ticket 14's build storage admission, which was short by
8,158,302,720 bytes on the consuming ext4 filesystem, and ticket 06's
original-context settlement, where the helper hit its existing deadline
in `Path.read_bytes` during descriptor ancestry. The corrected packaged
replays and a complete development invocation are not run. The local
fixture and exact earlier packaged evidence do not close either gate.

### 2026-12-13 21:46 UTC

Final `uv run --frozen --no-sync pre-commit run --all-files` passed all
nine hooks on the settled replay, development and provider source.
This completes the source gate, not the corrected packaged and
development runtime checks. Those still need the build storage and
original SSH settlement described above.

### 2026-12-14 02:45 UTC

Corrected packaged provider proof passed for both renderers on both releases.
Read-only `report --require duckstation/opengl duckstation/vulkan` admitted
the corrected v44 run `44790bb1e0b3402fbf0a88afe09b5c2a`, build
`9525579a35b2486e800179291101ae2c`, without rerunning it. Both cases selected
and activated the requested renderer on Qt Wayland. The original observer
stdout decoded to the retained proof. Both samples matched the published
actor and before-chord receipts, including the same renderer, private disc
and original input/exit actor. Observer exit, both stream EOFs and owned
settlement were observed.

No exact corrected legacy candidate was found. Fresh grouped admission
checked the actual consuming ext4 filesystem: 147,039,588,352 bytes and
58,084,594 inodes were available, including room for the recorded
92,106,110,464-byte floor and the 4,294,967,296-byte reserve. The maintained
working-tree 43.1 build `efcc3601bb1c48d9b0c4ac757e0a0309` promoted
`sha256:bc8a2f2ec8652764d21e5060e713bfbf9aaecc33686c23be8d56c8d6a29bdcdf`.
The exact verified base and reusable dependency/compiled support supplied
the unchanged first five layers; only the project layer changed. The new
layer contains the corrected probe. The build admitted 21,907 additions
and retained proof for 112,729 stock paths and SHARE.

The maintained Wolf preparation `af748a0560074ffd9dfc908f5881c3b6` admitted
load and case storage on the actual ext4 filesystem with 239,396,237,312
bytes free. It loaded the absent image once. Sender and receiver agreed on
18,206,503,424 raw and 9,967,690,667 wire bytes; save, SSH and load returned
zero with EOF and descendant settlement. The loaded config and six ordered
layers matched. Transfer and reservation cleanup passed.

Only the two positive packaged cases ran in `98e13a6c149c45a283812ea2249b1667`.
They reused that resident legacy image with debug off, no development mounts,
read-only ROM/BIOS and independently owned disposable state. Each separate
request, prepared record and original actor's observed selection matched its
corresponding observation in `006e4957a280477eb9056cc24483ef83`, including the
actual member device/inode. Both selected and activated the requested
renderer on Qt XCB. OpenGL used live EGL/X11 visual discovery; Vulkan did
not take that route. The pinned source logs settled at EOF without truncation.
The live run and the read-only saved admission passed behavior, diagnostics
and owned cleanup for each case.

Both corrected legacy cases kept complete brackets around normal
before-chord publication in the same monotonic domain. Each used the same
stock-configgen game actor before and afterward, and the same actor appeared
in the final renderer, native input and unforced exit proof. Both releases
joined actual maps, map_files and actor-root identities to distinct image
and injected sources, and actor FDs to host render device 226:128 and
the bound NVIDIA kernel driver. These passive samples do not prove atomic
state, exclusive driver use, media-byte continuity or client behavior.

No full matrix, development invocation, deployment, restart, publication,
eviction or Git operation ran. The earlier full saved passes still identify
legacy `9332e146a3924a5196e7f4cd8e96c2d3` and v44
`3da4cec65ab9415db521bf50a77561f5`; they cannot qualify the changed images.
Ticket 06's exact original-context settlement still gates the focused
development proof.

### 2026-12-15 07:35 UTC

All four required SSH development cases passed, including the outer
cleanup of each invocation. Each reused the exact corrected resident
image with debug off and `--image-byte-limit 1`. The call limit was
85 seconds within the unchanged 90-second cleanup limit. No startup,
scenario, render, or exit deadline changed.

| Release      | Build                              | Development run                    | Original UTC start–end                    |
| ------------ | ---------------------------------- | ---------------------------------- | ----------------------------------------- |
| 43.1/generic | `efcc3601bb1c48d9b0c4ac757e0a0309` | `27a4b7304f52463a9c86792710f69e26` | `07:29:38.246622763`–`07:32:10.701611636` |
| 44/v3        | `9525579a35b2486e800179291101ae2c` | `ec7836315ff348b8917be1710efe82c9` | `07:32:19.197085633`–`07:35:10.787790962` |

Each invocation mounted its own frozen source snapshot using 36 read-only
binds and gave each renderer a separate container and disposable home.
The prepared and actor-observed records exactly matched the separate
requests and the original paired selection for each release. OpenGL and
Vulkan each activated the requested renderer and rendered in the stock
Qt route: XCB on 43.1, Wayland on 44. The complete provider samples
bracketed normal before-chord publication, joined distinct image and
injected objects and bound actual actor render FDs to device `226:128`
and the host NVIDIA driver. Original observer bytes, exit and both EOFs
matched the retained evidence.

All four original games completed Guide+Start and exited without forced
teardown. Each stock launcher exited zero. The pinned backend logs were
complete and untruncated. Both 43.1 cases admitted only the pinned stock
mapper's signed `-9` wait after the original chord. Both 44 supervisors
settled naturally. The Vulkan supervisor was initially `terminal-pending`;
the same supervisor exited zero before the existing deadline. The
retained reader admitted the final wait, not the interim observation.

Snapshot retirement and reservation removal each returned their payload,
exit zero, both EOFs and owned settlement. Independent readback confirmed
both invocations' case lobbies, containers, disposable state, uploaded
snapshots, reservations and local workspaces absent. Protected Docker
inventories and Wolf service, socket, configuration and lobby/session
inventories matched their opening observations.

Two earlier attempts launched no game. The 43.1 preflight
`1f1ce4da63d14548881d88ed433f93a4` refused a standalone short root because
session cases must use Wolf's exact configured shared-state bind.
After complete non-use observation, the original pinned empty sandbox
was removed. The next 43.1 invocation
`8a7b1f1221e84a47a530bfdb881a82f3` used the correct `/etc/wolf` anchor
and settled its snapshot, but both cases blocked before allocation
because the selected settings did not provide media roots. The passing
runs explicitly used the original read-only roots and exact paired media
records. Neither failed original was rewritten or credited.

Private commands, readbacks and the compact handoff are under
`/tmp/g13-development.DY7Sk9Nm`, including `handoff.json` with original
wall-clock and monotonic epochs. The prior packaged admissions
`98e13a6c149c45a283812ea2249b1667` and
`44790bb1e0b3402fbf0a88afe09b5c2a` remain the packaged witnesses. Final
review reused the focused process/object controls above and the nine
passing all-files hooks from the unchanged source state in
`/tmp/g06-ssh-development.bp7mw1ee/final-gate.*`. No source change,
image build or delivery, service restart, registry, Git, or unrelated
cleanup was needed. The provider samples remain passive and non-atomic;
they cannot establish exclusive driver use, exclude transient changes,
or prove client behavior.

### Whole-spec packaged verification follow-up

v44 build `9525579a35b2486e800179291101ae2c` passed strict
`report --require all`: 105 cases, 12 visual reviews, complete evidence and
cleanup. Runs: `a90fa844577f4acb937bdff2f0d8875a` and
`5ca7c1bbe19143e5a5520c22a16ee0f1`, using the same saved DuckStation selection.

43.1 build `efcc3601bb1c48d9b0c4ac757e0a0309` settled with complete cleanup,
but `duckstation/opengl/refusal/withhold-readiness` failed before actor
pinning when a live candidate returned empty argv. Strict reports admitted
82 applicable leaves across two subsets, not a unified pass: the old
positive pair used different media from the refusal group. Private
originals and replay inputs: `/tmp/gow-whole-packaged.bq7TBgzc/`.

The workspace probe now defers the discovery pass on typed empty argv.
Focused regression proof and packaged qualification of the repaired
image remain open. Preserve the failed original and use one saved
selection for both positive renderers and all DuckStation refusals.

### 2026-12-15 12:38 UTC

The local stock process regression passed. With two eligible live children
in a fixed scan order, an empty `cmdline` for the first child leaves both
unpinned, whether the empty read occurs at discovery or under the candidate
pidfd. A nonempty malformed command fails at either read. On a new pass,
the probe rejects a different disc at pidfd revalidation, then pins the
first child's original PID and start ticks once its exact stock command is
readable again. The fixture uses real child lifetimes and pidfds, with
controlled procfs reads. It does not exercise GPU or provider acquisition.

The prior discovery fix already deferred its empty read. The new control
also exposed an empty read that failed during pidfd revalidation and a
replacement disc argument that passed that gate. The DuckStation probe
now defers the second empty read using the same typed condition and
rechecks the selected disc before transferring the pidfd. No deadline,
provider receipt or other backend changed.

All 25 focused tests passed in 1.89 seconds, including the four live argv
controls, backend command admission, wrapper-to-ELF pinning and the
same-name zombie control. Ruff lint and format checks passed for the
probe and both changed fixtures. Local logs and JUnit:
`/tmp/g13-argv.VJp0Qzpa/`. The separate Xenia and keyboard fixture
failures were not rerun or changed.

The only installed source change in this tranche is
`runtime/diagnostics/emulator_probe.py`. Both release profiles stage it
in the ordinary image's project layer; these Python changes do not
require rebuilding compatible verified stock, SHARE, dependency or
compiled layers. Neither recorded image gained the fix. The existing
v44 pass still applies only to build `9525579a35b2486e800179291101ae2c`;
qualifying an image with the new source would require its own build and
packaged proof. The failed 43.1 original and its evidence remain intact.
Once separately authorized, build the repaired 43.1 project layer and
obtain strict packaged `report --require all` proof for the new image.
Use one saved selection for both positive renderers and all DuckStation
refusals. No build, remote or Git operation ran in this tranche.

### 2026-12-15 15:28 UTC

The 43.1 MrBoom menu chord was sending Guide and B in one source frame.
The probe now reads the original pinned RetroArch actor's argv-selected
configuration from its working directory. It sends Guide in its own SYN
and waits `(selected frames + 1) / 60` seconds before sending B in a second
SYN. This is the maintained service's policy, based on the MrBoom core's
60 Hz tick rather than producer refresh. An unestablished or oversized
delay cannot send the chord. Revocation during the wait releases Guide
without pressing B. Guide+Start, ordinary gameplay and the existing
chord and exit bounds are unchanged.

The prior and repaired 43.1 images showed the illustrated opening logo
before the menu and JOIN US after it, at all three X11 modes. The exact
repaired build `376a2b52ccc34f64a63071c631dd7296` proved two neutral,
same-final Shift+F1 chords and normal exit in those cases. It did not
prove return to the title. The same-frame chord could leak B to the core
before RetroArch blocks it. The
[older modifier-first experiment](../../batocera-v44-upgrade/research/stock-game-input.md#settled-current-source-smokes-2026-11-28-0057-utc)
supports that mechanism, but the saved 43.1 traces do not show whether B
reached the core. The original captures and reviews were left intact.

At the existing local pad/final-event seam, five controls failed against
the old behavior. With the fix, 42 focused checks passed, covering the
default, zero and appended frame policies, separate SYNs, over-budget
refusal, revocation, unchanged exit ordering, final-key checks and the
MrBoom lifecycle. Ruff lint and format checks passed on the two changed
Python files. These tests do not exercise stock RetroArch or review pixels.

Separately, the six saved v44 MrBoom cases on
`9525579a35b2486e800179291101ae2c`, X11 and Wayland at default,
1080p60 and 720p120, already show player join before the first menu and
again after it. The strict reader admitted their saved judgments, which
does not establish that the illustrated title was captured. The v44
modifier-first path was already present. Measure elapsed running-core
time at the first capture and first chord, and compare a matched no-input
sample before attributing the early transition to either the intro
countdown or input. No v44 fix or review change was made.

Next, after separate authorization, use the new ordinary 43.1 project
layer and isolated packaged X11 sessions at 720p60, 1080p60 and 720p120.
For each exact run, retain the pinned actor and selected delay, the source
Guide-only SYN gap and B SYN, and both neutral Shift+F1 press/release
transcripts on the same final keyboard. Independently review the four
original captures for the illustrated title, two actual Quick Menu
frames, and the illustrated title again after closing. Require the
original emulator/window to disappear after Guide+Start, live stock
default-context reset, launcher exit zero within the existing ten-second
bound, and normal cleanup without forced teardown. If the staged chord
still advances the intro, compare no-input at matched running-core time
before changing the chord or capture timing again. This focused installed
proof does not replace strict packaged `report --require all` for the new
image. No image, Wolf, Git or Xenia work ran here.

### 2026-12-15 16:03 UTC

For ordinary positive v44 MrBoom, the probe now runs the unchanged resolution
collector before launching stock RetroArch. Collection, launch and readiness
share one absolute 40-second deadline. A failed collector or an expired
deadline prevents launch. The 43.1 route, refusal cases and explicit
parent-input checkpoint keep their previous order. The collector still
retains its actual stock query and operation receipts in the same session.
After launch, the probe still pins the original actor and checks its actual
backend and generated RetroArch timing. The two-second live-output gate, both
staged menu chords, exit deadline and independent visual review are unchanged.

The six saved v44 receipts on `9525579a35b2486e800179291101ae2c` put
the earliest first capture 9.756 to 10.627 seconds after actor birth. All
six already show player join before the first menu chord. The older captures
with the illustrated logo show the same staged chord policy and neutral
Shift+F1 events. The old order spent time on resolution queries while the
intro could advance. Actor age is not core runtime, and these receipts do
not rule out every startup input. No saved capture, review or attestation
was changed. The six admitted review records do not establish the required
illustrated title before and after the menu.

Three v44 fixture rows failed before the fix because launch came first.
After the fix, 46 focused tests passed. The new deterministic rows cover
collection before launch and observation, one shared deadline, unchanged
legacy and checkpoint order, preserved stock lookup refusal, and no launch
on collector failure or expiry. The existing real acquisition tests still
preserve the original error and failure artifact. The project's pinned
Ruff 0.17.0 passed scoped lint and format on both changed Python files.

No installed or pixel proof ran for the new source. Once separately
authorized, prove one isolated v44 720p60 session with the changed ordering.
Record first nonblank output, title capture and chord times. Review the
illustrated logo, both Quick Menu captures and the logo after closing, then
require normal stock exit and cleanup. If the first frame still shows player
join, compare a no-input capture at matched actor age before changing the
chord. A focused pass is not packaged qualification. Fresh passing packaged
proof must cover both v44 display backends at all three modes and the strict
`report --require all` matrix on the exact changed image.

### 2026-12-15 16:24 UTC

The exact resident 43.1 build `4460bedb242f4c3b926db5370f4d5dcc`
passed strict selected-case reporting for nine cases: the three X11
MrBoom modes, three full frontend modes, Xenia Canary and both DuckStation
renderers. Private originals and the strict selected-case result are in
`/tmp/g13-final-43.cioT8oPV/`. This result does not yet qualify `all`.

I reviewed the four original MrBoom frames at each of 720p60, 1080p60
and 720p120. All show the illustrated opening logo before the menu, two
populated RetroArch Quick Menu frames over that illustration, and the
illustrated logo after closing. None of the post-close frames show
the earlier JOIN US player cards. The original three cases each recorded
two neutral Shift+F1 press/release sequences on the same final keyboard.
Guide+Start removed the original emulator and window, restored the live
stock frontend context and returned launcher code 0 without forced
teardown in 2.476, 2.492 and 2.468 seconds, respectively. The generated
RetroArch configuration selected 60, 60 and 120 Hz. Authenticated RandR
reported 59.86, 59.96 and 59.86 Hz. These receipts do not measure the
source Guide-only SYN gap, the selected hotkey-delay frame count or
delivered frame cadence.

The three EmulationStation captures show an initialized Atari 2600
carousel with navigation controls. The Xenia fresh and cold captures
both show the rendered press START screen and the in-guest Sign In
dialog after the Start challenge. The saved passing Xenia selection
matched preparation and the original actor's read-only media use.
Both DuckStation renderers used the same saved disc and both retained
complete live provider brackets on the selected render device.

The prior exact-image focused MrBoom and Xenia origins used a 1500-second
invocation budget, not the 3200-second budget shared by these bounded
serial groups. They were not mixed into the new proof. Their comparison
does not explain the older Xenia `emulator-startup` OS failure with null
errno. The old failure receipts and the previous image's unaccepted
MrBoom frames remain unchanged.

### 2026-12-15 16:41 UTC

In 43.1 run `221cdf82a2de49b0a37fdc9c60e79bdd`,
`nes/fceumm/refusal/early-native-exit` failed before the intended control.
The owned container appeared with the supervisor and input worker, then
exited before startup completed. The case never seeded the saved NES
selection or published a game probe. Late evidence collection reported
`Deadline expired before collect`, so the retained bytes cannot explain
why the container exited. The interruption in the outer report is the
Pulse preservation refusal, not a recorded operator signal. The child
retained the owned-absence witness but no original Pulse Docker inspection.

The original child's cleanup passed, but the aggregate has
`cleanup_complete=false` and cannot contribute a case to strict reporting.
An independent read-only inspection of the exact case and image
reservation completed with no protected resources. It does not change
the original aggregate. The retained failure summary and separate
absence receipt are
`/tmp/g13-final-43.cioT8oPV/nes-early-native-exit-original.json` and
`/tmp/g13-final-43.cioT8oPV/last-independent-cleanup.json`.
Only unattempted selectors resumed; the failed NES case was not retried.

### 2026-12-15 17:15 UTC

Strict `report --require all` on exact resident 43.1 build
`4460bedb242f4c3b926db5370f4d5dcc` returned 1 (`incomplete`). It accepted
82 of 83 applicable cases and marked 22 inapplicable. The sole missing
admissible case is `nes/fceumm/refusal/early-native-exit`. The composed
report calls it `not-run` because no valid origin can be supplied, not
because the original failure was erased. Cleanup and evidence are
complete for the admitted cases. The command, allowlisted report and
private origin map are `strict-all.command`, `strict-all.json` and
`originals.json` under `/tmp/g13-final-43.cioT8oPV/`.

The 29 admitted groups reused the exact resident image with debug off
and compared equal under the canonical saved reader. Each invocation
ran serially with at most four cases and no outer driver deadline.
Groups for the standalone system checks included a passing receiver
session case to retain the same canonical roots. Strict composition
counts that receiver once. The cleanup readback checked the 29 original
group receipts and 88 case receipts, including the repeated receivers.
The final group's reservation and both case pins independently showed
no protected resources. See `cleanup-readback.json` and
`final-independent-cleanup.json` in the same private root. The
interrupted group's separate no-residue observation remains on record.

All 12 DuckStation cases matched one saved read-only disc at preparation
and actor consumption, including the previously failing OpenGL
withhold-readiness control. Six Xenia cases matched the saved passing
selection and actor consumption. Six settled NES cases matched the
saved passing selection. Wrong-window reached its actual intentional
fault and refused at `active-window`; the failed early-native-exit
origin never reached selection seeding. The seven required visual
reviews are bound to the original case PNGs.

The remaining 43.1 blocker is the early container exit before the NES
control and before startup evidence was complete. Preserve the original
exit and missing Pulse inspection when investigating it; resource
absence does not prove the control ran. No failed case was retried.
No image build, delivery, restart or publication ran in this verification.

### 2026-12-15 17:37 UTC

Strict saved reporting accepted all six positive packaged MrBoom cases
with debug off on v44 build `a68fb9dc839e4e12b4e619fbf79b365f`.
The result covers 720p60, 1080p60, and 720p120 on both X11 and Wayland.
The private evidence is in `/tmp/g13-title-v44.I3rkYM3Z/`. The exact
origins are `967954c01de8483585212c789c422c02` for the initial X11
720p60 case, `8f3a5b8d88024465aa153b7f24559bef` for both other X11
modes, and `47a4793e55ad45bd9924450e5ebf2722` for the Wayland modes.
`reviews/strict-six.stdout` records the accepted six-case composition.

Preflight found the exact image absent and admitted the grouped local
and remote storage. One maintained transfer in
`d7556d033ae541aa887a818da908cce6` sent 17,498,264,576 raw bytes and
9,703,924,817 wire bytes in 286.367 seconds. Save, SSH, and load exited
zero with complete EOF and descendant settlement. Independent readback
matched the full configuration and six ordered layers. The original
device-free cleanup passed; its subsequent generic readback flagged an
ancestor container bind. A separate read-only check attributed that bind
to the pinned running Wolf and confirmed both owned upload paths absent,
without replacing the original readback. Each native invocation reused
the exact image. The three independent native cleanup receipts cover all
six cases and three reservations, with no protected resources remaining.

I reviewed all 24 retained frames. Every case showed the illustrated
wordmark before the menu, two populated RetroArch Quick Menu frames over
the illustration, and the illustrated title again after dismissal. None
showed the player-join cards. Both staged Guide+B chords emitted one
neutral Shift+F1 press/release sequence on the same pinned keyboard.
Guide+Start removed the original emulator and window, the matching stock
`gameStop` reset the default context, and the launcher returned zero
without forced teardown in 2.642 to 2.801 seconds.

All six cases retained the 12 resolution operations before stock launch,
and the pinned RetroArch actor selected the generated configuration at
60, 60, and 120 Hz for each backend. Raw nested output still reported
zero refresh; the stock adapter returned the nominal 60 or 120 Hz.
For default X11 the last resolution command started at 392258.951 and
the launcher started at 392258.976 on the guest monotonic clock, under
the same startup deadline at 392288.313. The before-exit barrier at
392270.407 showed the original live actor and nonblank output. The
ordinary case does not timestamp the first nonblank sample, title PNG,
or individual Guide+B events; it establishes their order, not exact
capture latencies, measured core ticks, or frame cadence.

No failed behavior was retried. No retirement, registry, registration,
restart, Git operation, or whole-matrix run took place. The six-case
result does not qualify the full v44 matrix.

### 2026-12-15 17:48 UTC

Strict `report --require all` for exact resident 43.1 build
`4460bedb242f4c3b926db5370f4d5dcc` returned 0 with 83 passing and 22
inapplicable cases. Cleanup, evidence and acceptance are complete in the
composition. The existing 82 original cases were joined to the new NES
case in run `0e2e884ef3b54f56aea5af46cfc9b9ea`. See `strict-all.json`,
`strict-all.command` and `proof.json` under
`/tmp/g13-final-resident.gcNBGtSb/nes-43/`.

The new `nes/fceumm/refusal/early-native-exit` case reused the exact
resident image, requested the earlier saved selection, and matched that
record during preparation with read-only content. It reached the
deliberate fault at `before-no-exit-barrier`: the report records that
the fault was applied to the pinned emulator and the expected refusal
was observed before the chord. Its original cleanup passed, and
`independent-cleanup.json` confirms the exact case and reservation were
absent without protected resources.

The independent capture did not start. The private wrapper stopped at the
initial run-context checkpoint before `owned_requests` was present. The
maintained run finished and published its passing original, but the
wrapper did not retain its numeric exit. No independent raw container
stdout/stderr or terminal Docker state was obtained. The first run
`221cdf82a2de49b0a37fdc9c60e79bdd` remains failed and excluded, and the
cause of its spontaneous startup exit is still unknown. No further 43.1
run followed.

### 2026-12-15 18:13 UTC

The v44 whole-matrix series on build `a68fb9dc839e4e12b4e619fbf79b365f`
uses one private context with validated read-only media roots and a
3200-second maintained invocation limit per batch. The previous six
reviewed MrBoom cases have no roots in their canonical context. They
remain valid as separate selected-case evidence but cannot contribute
to the common-root composition.

Fresh strict reporting accepted four frontend and six MrBoom reviews.
The frontend original is `8e91d8311dab4de0884cda2eb7f879f3`; the X11 and
Wayland title originals are `0aa76a75e2c34dcab4adcf0a508682e3` and
`5a763df2c2ed47d5bfbe9373028900e4`. I reviewed each title, both populated
RetroArch Quick Menu frames and the returned illustration on both
backends at 720p60, 1080p60 and 720p120. No returned frame showed JOIN US
cards. The original launches returned 0 without forced teardown in
2.688 to 2.823 seconds after Guide+Start. The reviewed captures do not
measure physical-client delivery or frame cadence.

In `2a912177002540ccbb6e77b718505493`, xemu showed the selected guest's
Vivendi Universal publisher splash past the BIOS. Both Xenia sessions
showed the Lost Odyssey title and the recorded Start challenge opened
the Sign In dialog. The maintained reader accepted both reviews. The two
DuckStation positives used the same saved read-only disc. They showed
the same PlayStation boot frame, not gameplay; the separate live actor
and provider receipts established Wayland OpenGL and Vulkan on render
device `226:128`. Both passive brackets completed. All four groups
reused the exact image and have original cleanup and independent
no-residue records.

The first five-case OpenGL refusal batch exceeded the maintained total
invocation allowance and was refused before any allocation or image
lookup. Its context is `ce811831a35444129d6312a26668a7ca`. The remaining
unattempted cases were split using the maintained budget formula without
changing the 3200-second setting or rerunning any completed case.
The private plan, original reports, visual judgments and cleanup are
under `/tmp/g13-final-resident.gcNBGtSb/v44/`. These selected passes do
not qualify the whole v44 matrix.

### 2026-12-15 18:41 UTC

All 12 v44 DuckStation originals now match the same saved disc at
preparation, retained observed selection and the actual actor's use.
Both renderer positives passed, and all ten refusal cases applied their
intended fault and observed the expected boundary. The exact five group
origins and cleanup receipts are in
`/tmp/g13-final-resident.gcNBGtSb/v44/duckstation-matched-12.json`.

Run `059a6239c249458d8e81e2b2b1db9d42` passed both receiver cases and
the device-free packaged-runtime case with original cleanup. Its generic
independent device-free readback flagged a container bind. The separate
`independent-bind-attribution.json` for this batch used the same run's
pinned Wolf reservation to attribute the shared-root bind and independently
confirmed the owned state and container absent. The original protected
readback remains unchanged. Only unattempted selectors resumed.

### 2026-12-15 19:58 UTC

Exact resident v44 build `a68fb9dc839e4e12b4e619fbf79b365f` is not
qualified. Strict saved `report --require all` exited 1: 71 of 105
passed, 34 have no admissible origin. Cleanup and evidence are complete
for the 71 admitted results, not for the interrupted run. The composition
reused 22 independently settled groups in the same canonical context,
including all 12 DuckStation cases. I checked the 12 retained visual
sheets against the saved reviews: frontend and RetroArch menus, the
MrBoom title before and after its Quick Menu, the xemu publisher splash,
and the Xenia Start challenge. No image transfer or new case ran.
See `strict-all.json`, `strict-all.command` and `qualification-summary.json`
under `/tmp/g13-final-resident.gcNBGtSb/v44/`.

In `14-xemu-part-1`, outer run `ff589864763f485d85a3314b1334ad3c`
registered only case context `32b14e61884b4e338c5a46cf9ff5dbaf`.
`xemu/stock/refusal/withhold-readiness` reached the xemu scenario after
container and lobby creation, then stopped at an entered `snapshot`
after a completed `lease`. Both original CLI streams are empty. There is
no original exit or terminal report, so the case was attempted but has
no verdict. `withhold-chord`, `wrong-window` and `pre-chord-death` in that
batch never started. `resume-selectors.json` separates the one attempted
case from the 33 unattempted selectors. The original controller cannot
settle this group by filling in a missing exit file.

The recorded creator PID was absent, the local boot ID differed from
the creator pin, and both original foreground locks could be acquired.
The initial cleanup command's 300-second limit was rejected by argument
validation before effects. Bounded original cleanup at the supported
120-second limit exited 1. Reconciliation report
`25d7456423c04d7ca222e3e91bfef4f5` records that neither the pinned
session nor the image reservation reached the SSH helper. Both original
transport logs say `No route to host` for `192.168.10.55:22`. The local
interface was up with an on-link route, but neighbor resolution failed
and two pings got no reply. The configured direct SSH route has no
known alternate or management channel. The original files still match
their saved checksums. Evidence is in `reconcile-14-xemu-part-1/`.

Once the same authorized SSH target is reachable, check ownership again
and reconcile the exact origin with fresh private output:

```sh
v=/tmp/g13-final-resident.gcNBGtSb/v44
recovery=$(mktemp -d "$v/reconcile-14-xemu-part-1/restored.XXXXXXXX")
.venv/bin/batocera-gow-native cleanup \
  --from-run "$v/14-xemu-part-1/native/ff589864763f485d85a3314b1334ad3c" \
  --target ssh --env-file .env --ssh-target ops@192.168.10.55 \
  --host-root /etc/wolf --authorize-native \
  --native-authorized-target ops@192.168.10.55 \
  --native-authorized-root /etc/wolf --recovery-timeout-seconds 120 \
  --output "$recovery"
```

Require independent absence of the pinned case and reservation before
opening a new batch. Resume first with the three untouched selectors
from `14-xemu-part-1`, then only the other unattempted cases in
`resume-selectors.json`. Keep the canonical roots, 3200-second invocation
limit and resident-only admission. Pair system cases with still-unattempted
session cases rather than repeating the receiver. Review new required
captures and compose into fresh strict receipts. A successful cleanup
would not supply a verdict for `withhold-readiness`; leave the original
excluded unless a compatible terminal original is found or a new attempt
is explicitly authorized.

### Final local typing follow-up

The all-files gate found four typing errors in the recent DuckStation and
MrBoom changes. The stock lifecycle module now exposes `ArgumentsPendingError`
under its public name. The probe handles the same condition with the same
message, inheritance, deadlines and verdicts. New raw failures can use the
new class name; no installed image or original receipt was changed.

The MrBoom fixtures now use the input protocol's parameter names, compare the
delay and count separately, and patch `importlib` at its actual owner.
Twenty affected tests passed, as did scoped Ruff lint and format, strict mypy
and Basedpyright. The broader two-file run timed out without a verdict.

### 2026-12-21 06:30 UTC

Strict saved `report --require all` exited 0 on exact resident v44
build `a68fb9dc839e4e12b4e619fbf79b365f`. All 105 packaged runtime
cases passed, with complete evidence, cleanup and runtime acceptance.
The composition changed only the `xenia/canary` origin, replacing its
pending original with the canonical review child
`25e1340bd3bb469f9447f78ea3b0e755` of case run
`372f28174bdf40c4858eecc9c19a8e39`.

Both exact before frames show the Microsoft Game Studios splash, not a
Start prompt. Both after frames show Sign In over the Gears of War 2
campaign menu. The operator reviewed the sheet and attested from
knowledge of the title that this Sign In panel would not open without
Start. In both launches, the retained Windows SDL stream records raw
and mapped Start down/up after A and left-X returned to neutral.
The accepted guest-response judgment is the operator's. The PNGs
bracket the whole input sequence and do not independently isolate
Start's effect. The earlier refused review and its 104-pass strict
report remain intact.

The private judgment, canonical child path, strict command, exit and
summary are under
`/tmp/g13-final-resident.gcNBGtSb/v44/restored-qa.ppuR1BqA/additional-media/xenia-operator-review.lIO7FntK/`.
No Wolf action, rerun, guard change or external publication occurred.
This saved runtime result does not waive separate qualification or
release gates.
