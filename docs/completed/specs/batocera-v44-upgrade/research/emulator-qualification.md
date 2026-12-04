# Research: emulator upgrade qualification

## Question

Which existing emulator regressions and compatibility fixes must be requalified for v44 x86-64-v3, and how should the successful MrBoom experiment become a maintained test? A complete answer distinguishes reusable code, image-bound historical results and missing native coverage. It does not claim every advertised Batocera emulator has a test.

## Context

The owner is [the upgrade exploration](../explore.md). The user requires the existing emulator-specific checks, explicitly including DuckStation and Xbox360, and a permanent MrBoom test. Qualify v44-v3 first, then rebuilt generic43.1 with the same shared runtime source. Keep current43.1 production state untouched. Both changed images require operator Moonlight sign-off before promotion.

## Method

Read [current application evidence](../../../../current/app.md), the [testing guide](../../../../../tests/README.md), maintained matrix declarations and stock-bound probe assumptions. Execute only the inert installed planning command:

```sh
uv run --frozen --no-sync batocera-gow-native plan --tier regression
```

It exits0 and reports the cases below. It explicitly states that planning does not establish qualification. UV warns that the existing environment does not satisfy its requested Python3.12.8 interpreter selection. No environment synchronization, package installation, Docker/native launch, maintained test suite or emulator was run for this inventory. The plan is coverage discovery, not interpreter or emulator qualification.

Read the retained final MrBoom result and [native research](upstream-native-labwc.md). Those are prior actual-image experiments, not checks rerun here.

## Evidence

### Existing native cases

The observed plan and [`media_catalog.py`](../../../../../src/batocera_gow/runtime/media_catalog.py) declare seven emulator variants:

| System        | Maintained native variant | Upgrade requirement                                                                                                              |
| ------------- | ------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| NES           | FCEUmm                    | Preserve actual output, stock input route and observed exit checks.                                                              |
| SNES          | Snes9x                    | Requalify independently on the new image.                                                                                        |
| Mega Drive    | GenesisPlusGX             | Retain the row; the historical no-media skip is not an emulator pass.                                                            |
| Atari2600     | Stella                    | Requalify independently; historical intermittent failure is not diagnosed by a later pass.                                       |
| PlayStation   | DuckStation OpenGL        | Prove actual OpenGL rendering and exit, with a controlled comparison to determine whether the visual workaround is still needed. |
| PlayStation   | DuckStation Vulkan        | Independent renderer proof; never count a Vulkan fallback as OpenGL success.                                                     |
| Original Xbox | xemu                      | Preserve actual stock launch, firmware/state preparation, input-consumption and observed exit checks. This is not Xbox360.       |

The plan additionally requests normal frontend readiness and all five independent input receivers. [`native_matrix.py`](../../../../../src/batocera_gow/host/native_matrix.py) requires their exact dispositions and tracks native cases, evidence and cleanup separately. The existing aggregator permits genuine no-media skips, even when its full gate passes. Therefore that flag alone cannot establish the user's requirement that the required emulators actually ran. Missing eligible media or firmware must remain explicit unqualified coverage, not be described as success or silently removed from the matrix.

The existing test guide and historical results bind rendering/shortcut-exit assertions to exact images and selected content. They do not prove physical Moonlight gameplay, heard audio, saves or universal emulator support.

### Xbox360 coverage gap

Xbox360/Xenia is absent from the observed native regression plan. Existing Winebus readiness fixtures, actual-Wine disposable-prefix verification and the Windows SDL observer are useful, but not a maintained native Xenia game-render/input/exit qualification. [The Xenia upgrade audit](xenia-upgrade-regression.md) owns those distinctions and the remaining case requirements. Reuse its structural tests and diagnostic rather than treating xemu success as Xenia coverage.

### V44 test-runner adaptation

The current catalog pins the43.1 stock digest/revision and Python3.12 configgen paths. [`emulator_probe.py`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py) imports stock `configgen.generators` contracts; [`emulator_lifecycle.py`](../../../../../src/batocera_gow/runtime/emulator_lifecycle.py) recognizes the old `emulatorlauncher` identity and records. Actual v44 uses Python3.14 and `/usr/bin/batocera-launch`. Running the unchanged old runner against an unrelated raw v44 root is not valid reuse.

Keep the existing qualification machinery and consumer-visible assertions, but select the actual verified release's stock interfaces, executables, mappings and identities. Do not remove stock provenance, process binding, input consumption, renderer identity or cleanup checks merely to accept changed packaging. Shared source must retain the original43.1 contract as well.

### New permanent MrBoom case

Accepted requirement: add the real stock-launched MrBoom flow to the maintained native suite. It supplements the existing matrix and Xenia work; it does not replace them. V44 ships the selected core and datainit title, so this case provides a baseline without copying private ROMs or firmware into public test assets.

The retained attempt10 demonstrates the behavior to preserve:

1. Launch through the actual stock launcher with its stock core/content and bind the real emulator identity.
2. Observe the rendered MrBoom title and active mapped core, not merely a live process.
3. Request the stock menu action through the final keyboard route, observe the actual RetroArch Quick Menu, then toggle back to the title.
4. Request stock exit, observe the original emulator and window disappear, the stock context reset, and launcher zero within the existing bound before forced cleanup.
5. Exercise the real stock-dispatched `gameStop` integration. Verify that the same final keyboard remains alive, that LabWC retains the expected input device, and that the accepted metadata refresh releases shutdown without an observer-generated wake, keyboard retirement or launcher signal.
6. Retain session-derived resolution/refresh checks and actual owned cleanup. Report numeric120 propagation separately from measured cadence.

The permanent assertions must identify actual visible/application-state transitions using existing capture and identity mechanisms. Screenshots alone with an unchecked pass flag are not an automated menu assertion; do not pin incidental pixel hashes or count any changed frame as a menu. Preserve the distinction between semantic action delivery and ordinary controller/game input. Required physical Moonlight sign-off remains separate.

The hook-assisted exit is an explicit compatibility success. The original stock launcher hang and `autonomous_launcher_exit=false` must not disappear from the contract. The original source-withdrawal/final-device-removal diagnostics remain required independent cases, not substitutes for an ordinary game exit.

Require negative acceptance for missing/skipped stock hook execution, a missing callback receipt and observer failure after initial render readiness. Attempt09's disqualification demonstrates a real false-green risk: `noexec` userdata skipped the hook, and a later observer exception retained an earlier passed flag. The permanent case must remain nonpassing when required post-launch observations fail, rather than accept readiness or an aggregate exit code as the complete result.

### Ticket09 ordinary-image matrix and xemu causal findings

On2026-11-28, the ordinary installed runner executes the complete720p60 matrix
on image `f42c0e7719d4…`, build `a91824203d434c7cb303583080362ff5`, without
source binds or admission overrides. Ten raw cases pass; xemu fails before
launch. The aggregate remains failed. NES, SNES, Mega Drive and Atari2600
captures show actual selected-content startup, rather than inferring media
compatibility from library counts. Both DuckStation renderers, shipped MrBoom
and fresh/same-prefix cold Xenia retain their separate evidence. All eleven
owned host cleanup barriers pass. These results do not establish physical
Moonlight use or a later replacement image's qualification.

The xemu metadata prerequisite still requires the legacy `XAUTHORITY` cookie,
although normal stock-LabWC startup intentionally removes it. Native X11
authentication instead verifies the root-receipt-pinned compositor and its
actual listener through the existing `Desktop` boundary. A display-free
execution of the unchanged stock informational command under UID/GID1000
prints version0.8.136 but returns1 because SDL cannot initialize either
Wayland or X11. Metadata is therefore not safely headless merely because it
prints version text.

The coordinator-approved correction borrows the existing authenticated native
display before the isolated metadata helper and reuses it for the launch;
legacy cookie refusal, private temporary configuration, bounded output and
child reaping remain required. A causal refusal control fails before this
change. One experimental read-only overlay then proves actual stock metadata0
and visible selected guest rendering, but fails render readiness and records
forced cleanup.

The existing render predicate also hardcodes `xemu | v0.8.134`. Its correction
requires the exact version observed from the successful stock metadata helper,
not an arbitrary version prefix. A real-Xlib0.8.136 control fails before the
change;17 focused metadata/version/lifecycle controls pass afterward, including
missing/mismatched versions, PID and dialog/modal refusals. A second changed
overlay still times out at readiness despite guest pixels and an open selected
disc. Thus the title defect is real but is not a sufficient explanation of
the remaining runtime failure. Further bounded actual-window/context evidence
is required before another implementation decision.

These source changes require new coordinator-owned coherent gates, normal
build, installed checks, exact transfer and final matrix/modes. Overlay results
remain explicitly experimental and qualification-ineligible; neither failed
case nor the original failed aggregate is relabeled.

The retained failure-boundary context resolves that remaining mismatch: the
unchanged stock44 xemu actor is live and unchanged around observation, the
authenticated X11 display has no client or active window, and stock `wlrctl`
reports the sole surface `app.xemu.xemu: xemu | v0.8.136`. No SDL display
override is present. The existing observer incorrectly asks the X11-only
window predicate to establish readiness for this actual native Wayland route.
Both context experiments remain failed; the first loses diagnostic stdout,
while the corrected transport retains it in the existing failure observation.

The coordinator approves adapting xemu through the existing authenticated
native surface seam, with a closed app ID, exact metadata-derived title, one
unambiguous active/fullscreen surface, independently unchanged pinned stock
actor, opened selected disc and real pixels. The foreign-toplevel protocol
does not expose a PID-window join or modal/transient ancestry
([existing protocol findings](session-contracts.md#stock44-read-only-frontend-inspection)).
Those properties must not be emitted as independently proven true. Native
reducer validation and actual stock original-process/surface disappearance
must accompany this adaptation; legacy X11 PID/nonmodal checks remain.
At that predecessor boundary, this further implementation is approved but not
yet started. The fresh ticket09 continuation below owns its implementation.

The native tranche is released after independent absence of all fifteen
case container/lobby/home identities, the reader and owned copy directories.
Wolf is running; actual API and Pulse queries work, with no Docker healthcheck
configured. Broad protection remains false because one existing Steam cache
file's mtime changes; streaming comparison finds all selected file contents
equal. This is a suffix-selected survey, not a comprehensive home/recovery
audit.720p60 remains a failed aggregate,1080/fresh120/adapter runs remain
unexecuted, and beta/operator acceptance remains outstanding.

### Ticket09 native-xemu and mode core continuation

The fresh owner implements the approved native surface path and strict reducer,
without reporting native PID-window or nonmodal proof. The unchanged stock44
command is exactly `/usr/bin/xemu -config_path /userdata/system/configs/xemu/xemu.toml`;
the production lifecycle's closed actor admission now includes that command
under the original stock launcher, excluding the metadata `-version` child.
Independent actual `gameStop` receipt collection and retained native completion
proof include xemu. Legacy X11 and existing backend routes remain.

The first owned read-only source-overlay core proves native observation,
selected-disc/SDL3/mapping consumption and genuine unchanged Guide+Start exit,
launcher0, surface disappearance, independent stock default reset and both
cleanup barriers. Its capture is Xbox firmware animation, so it does not prove
selected guest rendering despite the raw machine pass.

The authorized selected-guest experiment uses only the supported owned
`xbox.xemu_bootanim=true` setting. The unchanged stock generator produces
`general.skip_boot_anim=true`; no renderer/backend/deadline changes. Its actual
before-exit capture shows the selected guest's EA Games publisher intro rather
than firmware startup. It repeats genuine stock exit/completion and cleanups.
This is selected guest startup evidence, not title-menu response,3D gameplay or
physical Moonlight acceptance. Both source overlays remain experimental/nonfinal.

Maintained native44 xemu machine success now remains unreviewed with
`acceptance_complete=false` and no reusable qualification until independent
retained capture review describes selected guest content and explicitly refuses
BIOS-only evidence. The existing review publisher/consumer replays all machine,
stock callback and cleanup gates and exact retained bytes. The shared selected
probe projection now preserves xemu's original private completion receipt and
final route, like the existing native standalone paths. This corrects a replay
gap discovered by the new filesystem review controls; it never reconstructs the
missing original receipt from the independent collector. The already-retained
experimental runs are not rewritten or upgraded to reviewed qualification.
The selected44 session requires all three independent MrBoom/Xenia/xemu reviews;
legacy43.1 xemu keeps its existing policy.

Four serial current-C mode cores also complete:1920x1080p60 frontend/MrBoom and
fresh1280x720p120 frontend/MrBoom. The confined real-tool supplements verify
query/apply/state, concrete and AUTO success receipts, unsupported geometry/rate
refusal, unchanged state, the stock AUTO-masked absent-output validation refusal,
pixel-area caps, actual stock prepare-resolution set/restore and generated/
user/ordered-append timing precedence. All remain inside the original scenario
deadlines. Numeric120 is not measured120FPS; the native backend reports refresh0
while the producer contract carries120. MrBoom's retained title/Quick Menu/title
images pass supported review and replay; horizontal transition displacement is
visible in the second menu frame, with no pristine-raster claim.

The private continuation evidence
retains exact invocations, passive console/events, raw/derived outcomes and
focused controls. Shared complete gates, the replacement normal image and final
exact-image qualification remain coordinator-owned; current-C mode passes and
experimental xemu evidence do not close ticket09.

### Ticket10: inspected43 contracts and local implementation limits

The retained43 image `83f529a2d7534f7351e44242669e84ea668102cb525d14a041ab296cda59a88c`
belongs to build `40d5314cfedd40909fd4ba544b7c844f`. Its original stock source,
not the44 generator, establishes these boundaries:

- Libretro's ordinary menu is Shift+F1 and exit is Shift+Esc. The launcher waits
  for the original emulator, leaves `set_hotkeygen_context` through its
  `finally` reset, then continues stock game-stop handling and returns normally.
  It does not dispatch44's owned metadata-refresh hook.
- Stock43 `--default-context` removes the persisted context and signals the
  daemon; `get_context` and `--list` read files rather than acknowledge live
  daemon state. Therefore file absence alone cannot prove live reset.
  A coordinator-approved diagnostic-only **live default-context check** may run
  only after independently observed original window/process disappearance and
  original launcher0. Stock `--send menu` creates its own `virtual keyboard`,
  emits logical KEY_MENU139, and never reads the active context to synthesize
  SPACE. The daemon resolves that logical action. Exactly one SPACE57 down/up,
  neutral state on the same pinned final, unchanged full default mapping and
  truthful helper/source identity can distinguish live reset from stale
  RetroArch Shift+F1. This is not gameplay, physical forwarding or ordinary
  Guide-menu proof, and cannot wake or satisfy a pending original launcher.
- Canary selects stock `Runner("wine-proton", "xbox360")`, the copied
  `xenia-canary/xenia_canary.exe`, selected ROM argv and
  `/usr/wine/wine-proton/bin/wine64`. Its actual loader is
  `bin/wine64-preloader`, not44's `lib/wine/x86_64-unix/wine64-preloader`.
  Selection must remain explicit at command/process admission; arbitrary Wine
  frontends, arguments, accounts and prefixes remain refused.

All eight diagnostic obligations map to43's actual Xwayland/Openbox topology:
three exact-once focus/action phases use distinct pinned X11 foreground/cover
roles and normal return; held-source and abrupt source-withdrawal phases retain
independent shortcut/final/kernel/receiver state; held-final and abrupt
final-withdrawal phases retain the real stock helper source and final ENODEV;
completion requires both destructive observations and independent cleanup.
The real final-input consumer is the XTEST Worker, not Openbox or Xwayland.
Worker admission is sampled at prepare, honestly labelled as retained between
boundaries, and sampled again for requested final removal. No Worker messages,
always-on descriptor scans or LabWC receipts are added. Wayland, LabWC
admission and LabWC removal-log subfacts are explicitly inapplicable, never
passed. An XTEST reset without actual final-kernel release/neutrality cannot
satisfy abrupt source withdrawal; the stock removal handler does not itself
provide an explicit held-key release.

A bounded installed-image probe
observes actual Python3.12.8, UID/GID1000, supplementary groups28/29,
zero effective/permitted/ambient capabilities and NoNewPrivs1. Actual stock
generator imports confirm both contexts and the Runner paths above; both Wine
loaders are regular ELF64 files. `retroarch --features` returns0 and reports
SDL2, X11 and OpenGL support. The disposable container has no network,
GPU/input/media/persistent mounts and is bounded to4GiB with no swap,128PIDs,
two CPUs and115seconds overall.

Fresh Winebus setup times out at this probe's explicit15-second command limit.
The cause remains unknown; this is not evidence that the normal60-second
product limit fails. Warm/cold readiness, bad-prefix refusal and actual Canary
PE ancestry were not reached and remain unqualified. No retry, stock patch or
repair follows. Owned wineserver stop/wait both return0, no prefix processes
remain, both owned prefixes are absent, and independent Docker inspection
finds the container absent. The initial Docker socket refusal and separate
pre-app private-directory ordering failure remain recorded alongside the
corrected probe; neither was a Wine/native observation.

A separately granted contract-discriminating probe uses the unchanged actual
60-second command policy, normal root loader-cache setup and the same exact83f
stock image. It again runs headless without input, GPU, media, networking or
persistent binds, under application UID/GID1000, zero capabilities and
NoNewPrivs1. A private observer wraps only the existing command boundary and
preserves its behavior. The first `wineboot.exe --update` command fails after
60.064seconds with `ReadinessError`; stock server-wait and registry-query
commands are not reached. This is an observed actual60-second-deadline failure
under that diagnostic bootstrap, not an inference from the old15-second limit
or evidence of a GPU/guest failure. Later bootstrap limitations are below.

The failure sample retains saved registry files and a12-byte update timestamp.
Seven owned-prefix Wine actors remain immediately after the guard's failed
command cleanup, including wineserver and Windows services using the inspected
43 `bin/wine64-preloader`. Their observed parent is PID1. None is Canary, so
these service observations do not qualify Canary ancestry or permit the
generic PID1 process-admission route on43. The observer queried an incorrectly
named `.gow-winebus-pending` path, not the real `.gow-winebus-initializing`
marker; its absence field proves nothing about the actual unfinished marker.

Owned wineserver stop/wait return0, no owned-prefix process remains, both
disposable prefixes are absent and independent Docker inspection reports the
owned container absent. The original15-second failure remains unchanged.
The separate default60 result and bounded method
retain the actual failure and cleanup. Warm/cold readiness, no-repair refusal
and conditional copied-Canary observation were not reached. No automatic
retry, repair or ancestry broadening follows.

The remaining causal alternatives are failure to finish the Wineboot command
itself versus a finished command whose descendants retain its stdout pipe.
The existing response reader waits for EOF as well as child status. A next
separately authorized experiment should observe the original child pidfd,
status, bounded stdout byte count and exact owned-prefix pipe holders at the
unchanged60-second boundary, with bounded private stderr if available. That
would discriminate those alternatives without replacing the normal command
contract. Earlier successful headless43 first-use proof remains recorded in
[the Winebus research](../../../../research/xenia-controller-discovery.md#device-free-implementation-verification);
absence of X11 alone is not an established cause.

One further separately authorized first-command observation retains the
unmodified60-second parser/deadline and captures its boundary before original
command cleanup. The original child remains live through its pidfd and
non-reaping `waitid(WNOWAIT)` reports no exit. Its actual selected Wine loader
runs `start.exe /exec wineboot.exe`. The same stdout pipe is still held by that
child, wineserver, `wineboot.exe --update` and `rundll32.exe` installing
`wine.inf`. Zero stdout bytes and no EOF were observed. This rules out an
already-completed original child with only descendant-held stdout as the
sufficient explanation for this attempt.

The promptly drained stderr contains112bytes, including missing
`/etc/machine-id`; it is neither truncated nor allowed to backpressure the
command. That message is a possible prerequisite clue, not a demonstrated
cause. Actual account lookup finds `batocera`, UID/GID1000 and existing
`/userdata/system`. Streaming immutable passwd/group inspection corroborates
the account without another container. The actual module-named
`.gow-winebus-initializing` marker exists before cleanup. Observed memory peak
is1.276GB, memory/PID limit-event counters remain zero,48PIDs are present and
both observed filesystems have free space. No sampled resource-limit failure
explains this timeout. The experiment manually prepares disposable paths; it
does not perform complete SHARE/StateInitializer startup and must not be
presented as ordinary initialized-launch acceptance.

The first-command pipe result and method
retain original failure, command lifetime, exact owned-prefix pipe holders,
bounded stderr and resource/account observations. Owned server stop/wait
return0, no prefix actors remain, the prefix is absent and independent
container inspection reports absence. No warm/cold/Canary launch, repair or
further unchanged execution follows. Compare normal initialization and stock
Wine startup prerequisites before proposing another causal experiment.

Immutable83f source inspection then establishes an actual setup difference:
its unchanged `S12populateshare` invokes `dbus-uuidgen --ensure` and installs
both identity links, while the packaged `StateInitializer` requires the
nonempty output before publishing state. The separately authorized normal
initializer completes with that stock population, generated identity/link
assertions and marker; identity values are never retained. The first attempt
then refuses before any Wine command because the diagnostic bootstrap itself
created the wine-bottles parent as root. Its `commands: []` failure remains
separate; it is not a Wine runtime failure.

The one authorized correction removes that bootstrap mkdir entirely, leaving
unchanged `ensure_ready` to create the parent as the real UID1000 application.
Normal initialization again passes. Fresh `wineboot.exe --update` still times
out at its actual60-second deadline. The missing-machine-id stderr message is
gone; only the47-byte server-synchronization message remains. Thus normal
identity initialization removes a demonstrated setup inequivalence but does
not eliminate this observed timeout. Server wait, registry queries, warm/cold,
incomplete-prefix refusal and conditional Canary observation are not reached.
Service/explorer processes are not Canary ancestry evidence.

Normal-state result
and corrected app-ownership result
retain both outcomes and separately named methods. Both owned homes,
prefixes and containers are absent afterward; the corrected attempt records
server stop/wait0 and no remaining prefix actors. A preceding unprivileged
Docker-daemon denial is retained separately and is not an executed-container
result or an absence proof. No automatic retry, readiness/parser change,
headless-regression attribution or43 PID1-PE admission follows these probes.

The separately authorized X11-present comparison uses an already installed
host Xvfb in a512MiB/no-swap user scope, numeric `-displayfd`, private MIT
cookie, no TCP listener and only its exact owned UNIX socket mounted into83f.
Before Wine, actual Xlib refuses absent credentials and accepts the owned
cookie. Normal stock initialization passes; the first Wineboot command still
times out at60seconds. Bounded stderr now additionally reports `Can't allocate
handle for display fd` and `Can't store handle for display fd`. This is not a
bare missing-display or authentication-refusal observation. No later readiness
stage or Canary process is reached. Server stop/wait0, no remaining prefix
actors, absent home/container, dead Xvfb pidfd, wait0 and absent owned
socket/auth directory are retained in the
separate X11 result.
The retained method replaces credential bytes with an explicit placeholder;
neither cookie nor generated machine identity is exported.

A complete bootstrap comparison then identifies a further artificial limit
in every hand-written probe: `RLIMIT_NOFILE=(256,256)`. Maintained runtime
does not set it. Current native creation also leaves `Ulimits` unspecified;
the retained original43 application's Docker inspection has `Ulimits:null`.
Unrelated Steam containers'10240 limits are not evidence for this application.
Other effective rlimits and per-process total FD counts were not retained,
so descriptor exhaustion is not proved. No larger arbitrary cutoff or
maintained readiness/parser change follows.

The hand-written app bootstrap also differs from normal startup in HOME
(`/home/retro` rather than `/userdata/system`), missing USER/LOGNAME account
normalization, named audio/video supplementary groups rather than actual
device-derived groups including primary GID, and extra Runner
LIBGL/PipeWire, `WINEDEBUG` and SDL diagnostic environment settings.
Readiness itself always replaces its private Wine library path; the normal
pre-configgen wrapper otherwise inherits session environment rather than
calling Runner. The resource-safety bounds remain explicit, not product
defaults:4GiB/no-swap,128PIDs,2CPUs,2GiB home tmpfs and default Docker shared
memory instead of native2GiB. Networking/GPU/input/audio and an ordinary
Xwayland/Openbox session are absent or substituted. Account, stock state,
generated identity and capability-free/NNP application credentials are now
observed; unmeasured inherited limits must remain unmeasured.

Nearby upstream Wine
[X11 queue setup](https://github.com/wine-mirror/wine/blob/master/dlls/winex11.drv/x11drv_main.c)
prints those messages on failed server-handle allocation and failed queue-FD
storage. Its
[Unix server conversion](https://github.com/wine-mirror/wine/blob/master/dlls/ntdll/unix/server.c)
sends the descriptor and returns the `alloc_file_handle` server status.
These are generic failure branches, not unique EMFILE evidence, and this is
nearby source rather than attestation of the packaged Kron4ek binary. The
probe retained neither the numeric server status nor a full FD count.
Further execution requires a reviewed bootstrap matching the actual intended
contract; no unchanged headless retry, guessed deadline or PE ancestry
allowance is justified.

The final authorized normal-compatible comparison corrects all identified
bootstrap differences together: inherited limits, canonical HOME/account,
actual no-device supplementary groups, inherited environment into readiness,
private D-Bus/Openbox,2GiB shared memory and authenticated owned X11.
Measured nofile limits are1024soft/524288hard, not a chosen larger cutoff.
Fresh Wineboot passes in7.921seconds, followed by server wait and live queries;
fresh reports `initialized` and warm reports `ready`. This does not establish
which previous difference caused the hangs, particularly not NOFILE alone.

The scenario then stops at its diagnostic cold-server-stop assertion:
`wineserver -k` returns1 because this bootstrap passes inherited environment
to the stop command without the owned prefix that readiness sets privately.
This is a demonstrated experiment-method mismatch, not a cold-readiness
product failure. Cold/no-repair/Canary are not reached. The
normal-compatible result
retains six prefix actors still present after that same incorrect graceful
cleanup; it must not claim successful prefix-server shutdown. The enclosing
owned container is independently absent, its PID namespace gone, home absent,
private bus/WM pidfds dead with wait0, and Xvfb/socket/auth cleanup succeeds.
All prior failures remain separate. No repeat, product fix or PE ancestry
allowance follows without another explicit experiment grant.

One subsequent explicit grant corrects both owned server-control callsites
(cold stop and final cleanup) to the actual checker's private Wine
environment, while conditional Canary uses the inspected stock
Runner/generator environment instead. The
prefix-bound normal sequence
exits0 in21.493seconds: fresh `initialized`, warm `ready`, cold stop/wait0,
an independently observed empty prefix-process boundary, cold `ready`, and
incomplete-prefix sentinel refusal without repair. The same inherited
nofile1024/524288 limits remain measured. These bootstrap corrections are
not maintained-source fixes or proof of a single earlier timeout cause.

Only then does the separately allowed eight-second metadata observation
launch the actual copied Canary with an owned nonexistent ROM and inspected
stock generator/Runner environment. One real pidfd-bound actor uses43's
`bin/wine64-preloader`; its argv transitions from frontend+copied PE+ROM to
copied PE+ROM while retaining the actual launcher's PPID and same start.
Sampling continues after the original child exits53. No reparented/PID1
Canary is observed. This is executable/argv/prefix/UID/lifetime evidence, not
Vulkan availability, licensed-guest startup, rendering, Windows input or
normal stock-launcher acceptance. It cannot justify a generic43 PID1
ancestry allowance;44's separately evidenced route remains unchanged.

Retained stderr includes `map_file_into_view` PROT_EXEC failures and a
`noexec filesystem?` diagnostic. The disposable home tmpfs did not request
explicit executable mounts, but actual mount flags were not captured.
Neither that message nor child53 establishes a unique cause. The observed
loader actor/argv is real, not proof that the PE initialized or remained a
long-lived guest. Do not change mount policy or infer successful rendering
from this bounded metadata experiment.

Final cleanup retains server `-k:1/-w:0` honestly, but independently observes
no remaining prefix actors before container removal, absent owned prefixes
and home, dead/reaped private bus and WM, absent container, dead/reaped Xvfb
and absent owned socket/auth directory. Earlier methods with partial cleanup
or failures remain unmodified. No further local setup experiment follows.
The coordinator's independent review
confirms the separate readiness/metadata/cleanup facts and their limits.

Local integration now connects the five-receiver Probe to the existing
credentialed eight-phase root/ConsumerDiagnostic flow, with real owned
process/FD socket fixtures and separate authenticated43 X11 roles. Selected
MrBoom/Xenia completion, review, projection and replay retain original stock
exit, post-return defaults, exact final-reader and selected Wine identities.
Both selections require all nine variants and all eight diagnostics; replay
re-reads private root/consumer bytes rather than trusting green summaries.
The final changed-behavior run passes133 controls, including full successful43
socket flow, actual source-release refusal, selected review/replay,
private-evidence mutations and retained native44 callback/FD barriers.
This is not the full suite, coverage/statics/hooks or image/native acceptance.
The stock83f experiments do not qualify these changed packaged sources.
New normal43 and affected44 builds, actual native cases and operator
acceptance remain required; accepted F and original production43 are not
replaced by this local integration.

The2026-11-29 pre-runtime review found four producer/consumer mismatches in
that integration despite its local green checks. Actual legacy preparation
omitted shortcut identity/phase/account/kernel-path fields, and its numeric
menu57 was rejected as symbolic. Retained43 review tried to require absent
44-only parent-input proof, while omitted MrBoom display selected Wayland.
The bounded fixes now derive borrowed generation evidence from actual pinned
source/process/node observations, use numeric57/[57] at both context boundaries,
pass no parent proof only for43, and resolve omitted display from immutable
selection. Explicit43 Wayland refuses before effects;44 choices and parent/hook
barriers remain required.

New regression evidence crosses actual root orchestration and complete
ConsumerDiagnostic receipts into the strict host validator, actual private
MrBoom/Xenia publications into both retained reviews/final aggregate, and
configured-native intake into emitted environment/selected completion review.
The transport fixture retains real child/pidfd/descriptor/app-reap observations
while explicitly modeling kernel/SDL/GPU and installed PID1 namespace.
It does not establish hardware rendering or native input acceptance.
Final focused runs pass58 and34 related controls with coverage disabled;
affected/caller imports pass on hostPython3.14. Red failures and intermediate
fixture corrections are retained in the
boundary handoff.
These source fixes still require independent review, new normal43/affected44
images and actual native core before full final gates. They do not qualify
this tree using old83f stock experiments.

### Ticket10: buffered43 MrBoom startup evidence,2026-11-29 11:52UTC

**Question.** Did the retained exactfdd startup timeout reflect a stock game
failure, an impossible diagnostic observation order, or a later shutdown defect?

**Method.** Read the original failed probe, cleanup and retained frame; inspect
the actual retained43 configgen source, shared readiness conjunction and each
backend branch. Compare the accepted43 synchronous launcher contract with44's
live-output/native-display and post-exit callback contracts. Two independent
read-only source investigations reached the same ordering finding.

**Primary evidence.** Stock43
`runCommand`
starts the child with separate stdout/stderr pipes, blocks in `communicate()`,
then logs those bytes at589-596. Its libretro generator requests `--verbose`.
The maintained [`native_display`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py)
previously required a GL-context line in that outer launcher's live output.
`observe` applies that path specifically to legacy MrBoom. With no context line,
it returns no active PID, so `observe_launch_output` never reaches native-device
consumption or pixel readiness. The live-child requirement and the buffered-log
requirement cannot both be satisfied through that stock launch boundary.

The original
probe
fails at startup with no interaction captures, no backend/timing record and
untested native consumption. Its frame shows the stock title/player-selection
view, not Quick Menu. Original per-poll conjunction values were not retained;
the source establishes a sufficient causal mechanism, not a reconstructed
historical trace. Forced teardown and later launcher0 do not qualify exit.

**Negative findings.** Missing `gameStop` is downstream of startup and cannot
explain this blocked pre-menu observation.43 completion is synchronous and does
not require44's metadata-refresh receipt. Neither absent verbosity, a blank
game, failed controller discovery nor a wrong GL context is established by the
retained failure. No timeout increase, stock modification, output interception
or unchanged native retry is justified.

**Decision impact.** Keep the existing authenticated original X11 window/PID,
live core mapping, effective timing, geometry, final-device consumption and
rendered-content barriers for43 readiness. Do not claim a live GL context.
After genuine original emulator/window exit and launcher0 without forced
teardown, require the actual complete buffered output to report exactly
`gl_sdl`; explicitly label that observation `after-original-launcher-exit`.
44 retains its live-context guard unchanged. The same title/menu/title/exit,
ten-second completion and strict host GL-context requirements remain.

**Local causal evidence.** The existing public probe observation seam first
fails with legacy readiness false while the44 no-live-log refusal passes.
After the narrow ordering correction, five controls pass under hostPython3.14
with coverage disabled. A checked two-process fixture reproduces stock
`communicate()` ordering with actual pipes: no context reaches the probe while
the child lives, then the real emitted context is validated after launcher0.
Wrong context, forced teardown and a retained live window remain failures.
X11/GPU and generated timing are modeled external boundaries, not native
acceptance. Actual new-image smoke, normal43/affected44 qualification and final
gates remain required. Private methods and cleanup evidence are under
`v43-mechanics10`.

### Ticket10: first corrected43 image exposes later barriers,2026-11-29 12:46UTC

**Question.** Which actual release43 operands explain the next receiver binding,
MrBoom timing and Xenia startup failures on exact `4a344bc12699…`? Are they
diagnostic assumptions, missing approved runtime behavior or unavailable stock
dependency setup? A later barrier is not proof that the earlier case now passes.

**Method.** Run the maintained receiver case, then independently admitted
ordinary MrBoom and Xenia cases after complete owned-absence/protected-health
closure. Read actual private receipts using title-free reductions; extract
bounded primary stock sources from the exact local image through never-started
owned containers and remove them. Preserve all original failures. Compare the
strict host/root init predicates with immutable release selection and actual
startup roles, and compare timing requirements with the existing installer.
One separately labeled read-only operand experiment observes facts absent
from the first receipts; no project/stock overlay or changed deadline is used.

**Observed failures.** Receivers reach installed cookie inspection0 but refuse
`native/native-init-binding`. Actual43 startup has a root supervisor and
UID1000 Worker/application descendants; both seed-side and packaged init
predicates still require44 direct-entrypoint argv. Exact failed operands were
not captured, so this is a source-proven mismatch candidate, not a complete
reconstruction. A later36ms collection budget explains the raw deadline error;
it does not establish broken SSH infrastructure.

Ordinary MrBoom reaches `Selected MrBoom refresh differs from its fresh
producer`; the real original emulator and launcher are alive, but stock input,
menu and exit remain unproved and teardown is forced. Its actual timing
operands are absent because assignment followed the assertion. Moving that
existing assignment before the unchanged guard has a public causal red and
seven passing release-specific output-order controls. No value, tolerance,
config-selection or user-override policy changes.

Xenia reaches stock dependency setup, not a pinned guest. The private launcher
last logs `winetricks -q vcrun2022` before startup40s expires.
Exact-image `wine.py`
uses buffered `communicate()` without a timeout; its completion marker is not
legitimate evidence until the real helper completes.
`xeniaGenerator.py`
invokes that installation before final Canary execution. Successful early
Winebus readiness does not prove this separate runtime installation.

**Primary policy.** Exact stock43
`Emulator.py`
merges global, system, folder then game settings at133-151.
`libretroConfig.py`
applies `retroarch.*` settings at854-855, establishing support for the already
approved generated-default route without patching stock. Current legacy
`Session._run` does not call the existing timing-default installer;44's
`_native_client` does. This is not yet evidence that the failed actual43
generated value is absent rather than overridden.
Stock `winetricks`
resolves its ordinary cache at4744-4759 and defines the Microsoft download and
installer steps for `vcrun2022` at13036-13090. Actual child/pipe/cache/installer
operands, not the outer buffered log alone, must locate any setup wait.

**Negative findings and decision impact.** Missing gameStop, `/dev/log` and
evmapy warnings are not established causes. No timing tolerance, generated-file
overwrite, hardcoded60, synthesized dependency marker, stock modification,
timeout increase, broad process admission or infrastructure change is
justified. Preserve strict44 init/live-output behavior and all existing real
authority/process/device/lifetime guards. Any43 correction needs actual
operands and a faithful43 supervisor/namespace causal regression, not a fixture
that changes only its display backend while retaining44 process facts.
All attempts remain failures with independent cleanup/health and exact recovery
in `normal43`.
None supplies final current-source/shared43/44 or physical acceptance.

### Ticket10: reset exec race and retained Xenia readiness limits,2026-11-29 13:42UTC

**Question.** Can the reset-helper failure be proved without inventing its
discarded historical operands? Does the original Xenia helper timeout mean its
unchanged helper remains blocked, or has a later startup predicate become the
next barrier?

**Method.** Preserve the original failures. Exercise the public reset method
with owned real children and exact stock `#!/usr/bin/env python3` admission.
Reuse only the existing borrowed transport for two bounded, read-only
observations on exact `4a344bc12699…`; neither modifies source, stock bytes,
helper invocation, prefix markers, deadlines or guards. Independently close
each attempt. Extract exact stock logging sources through a never-started
bounded owned container, then remove it with the selected image unchanged.
Evidence is under
`v43-completion10`.

**Reset facts and correction.** The new public causal red captures a real
owned child's actual argv beginning `/usr/bin/env`, `python3`, then the copied
unchanged shebang script and `--send menu`, while the immediate same-Python-exe
guard refuses it. This proves the intermediate exec race in the method; it
does not reconstruct the previous native failure's missing argv or exit state.
The corrected invocation runs the unchanged stock script and arguments through
the probe's already-selected stock `sys.executable`. Parent, UID, executable,
process lifetime, helper exit, final keyboard/reader/device and exact released
default-menu-event guards are unchanged. Fast exit, a real wrong executable
and altered forwarding/reset facts still refuse. The host requires exactly
`/usr/bin/python3 /usr/bin/hotkeygen --send menu`; the old env-style alias is
not retained. Failure receipts now precede the ownership assertion and retain
actual process/argv/UID/executable/return and cleanup facts.

**Late MrBoom logging remains unresolved.** The installed-helper experiment's
stream reached EOF with62494retained bytes and no overflow/read/cancel failure.
Its `complete=false` is the rejected termination classification, not evidence
of an incomplete pipe. Actual unknown frames/additional markers were not
retained; launcher0 does not override that refusal. Exact-image
`logger.py`
uses tolerant stdout/stderr stream handlers; it does not install a syslog
handler. The stock launcher still forwards child stderr after `communicate()`.
No `/dev/log` diagnosis, unknown-frame suppression or infrastructure change
follows. Failed MrBoom now retains its bounded owner-only launcher snapshot
before clearing the owned observer, with EOF, availability and clipping facts
kept separate from classification. Retention failure fails evidence without
skipping process/descriptor cleanup. Unknown logging and post-exit GL/reset
acceptance still need actual corrected-image evidence.

**Xenia observations and failures.** Both newly observed ordinary cases return
the exact first-use decline response, helper0 and empty helper stderr, then
fail later at the unchanged40-second startup deadline. These later results do
not repair the earlier retained `TimeoutExpired`. Observer1 authenticates the
original helper but fails its conservative descriptor-scan bound before JSON
publication. Observer2 exits137 without publishing JSON; its death during
ordinary owned teardown is a candidate, not an established cause. Neither
supplies usable0/5/9-second liveness or pipe-writer operands. Both independent
closures are all true, with owned absence and protected images/configuration/
recovery/Wolf/Pulse preserved. No third unchanged first-use attempt is run.

The latest
`probe`
has an authenticated active original X11 window, selected-disc/render facts
and real Winebus pad-reader consumption. Guest SDL samples, guest response,
cold launch and exit/reset are not accepted. Its single failure frame passes
the unchanged nonblank-pixel predicate; it does not establish a title, gameplay,
changing pixels or an input response.

Actual remote `CLK_TCK` is100. Original launcher start160320611, Canary
start160324079 and failure monotonic1603246.169576097 give34.68seconds between
launcher/Canary starts,40.0596seconds launcher age and5.3796seconds Canary age
at failure. These are same-host process/clock operands, not subtraction of
local-host report clocks. They do not attribute the34.68seconds to one
dependency or helper. The
`reduction`
retains these operands and limits.

**Remaining ready predicate.** The lifecycle starts its40-second budget before
`observe`; synchronous stock startup, pinning and first-use therefore consume
that same budget. Readiness still requires the same live pinned actor, its
active PID, loaded selected disc/render window, nonblank pixels and ready
transport continuously for two seconds. Unlike legacy MrBoom, Xenia does not
require a live GL line from43's buffered `communicate()` output. Final positive
disc/window/device facts and a later nonblank failure frame cannot reconstruct
the last conjunction or its continuous-ready interval. No timeout increase,
helper bypass or relaxed readiness guard is justified.

**Source evidence and decision impact.** Diagnostics now retain the latest
actual `Observation`, helper requested argv, original ten-second bound and
monotonic start/return times. An actual helper timeout retains bounded private
partial stdout/stderr and rethrows the original `TimeoutExpired`, even if
private publication fails. None of those observations manufactures process,
input or acceptance facts. Real owned process/pipe causal reds are preserved.
The coherent focused command passes48controls with658deselected in29.38seconds
under hostPython3.14, coverage disabled
(receipt).
It covers reset identity/fast-exit/forwarding refusal, actual ten-second
partial-output retention, private-write failure cleanup, readiness-loss
operands and exact selected-file collection. Native X11/GPU/event devices are
modeled boundaries in these controls. This source is ready for coordinator
review/shared verification, not final image acceptance. The next unchanged
normal image can supply both causal and qualification evidence where its own
receipts pass; no redundant causal-versus-final rebuild is required.

### Ticket10: shared-source ownership repair,2026-11-29 14:21UTC

**Question and method.** Does the accumulated corrected source satisfy the
maintained static boundaries while preserving actual process/input refusals?
Coordinator's shared attempt01 fails hooks before pytest, so it is not a
successful source gate. Preserve
that attempt
and converge only the affected source, with the separately authorized targeted
Ruff and whole type checks. No new normal build, native case, full hooks or
independent full suite runs in this tranche.

**Actual source ownership.** The Broker/CLI now lives in
`runtime/input_transport_supervisor.py`; its installed launcher path and argv
are unchanged. The original module owns process/device/socket primitives,
and `transport_input_events.py` owns the bounded drain. Borrowed diagnostics
use a Broker protocol without a reverse supervisor dependency. Explicit
consumer composition replaces unsafe multiple inheritance; legacy consumer
orchestration remains after successful five-case cleanup. All callers use the
actual owners, with no compatibility exports. Reset lifetime/cleanup,
selected-disc and original-window observations, timing retention, phase order,
deadlines and strict host refusal predicates are preserved through cohesive
helper extraction.

**Failures retained.** The first affected transport command reports30failed
and320passed. Twenty-four failures reach genuine `EventNode` construction:
the modeled source node's backing file has the intentionally UID1000-owned
stock directory as its parent. The fixture now creates an actual root-owned
0755 node directory and hard-links the same stock reader inode into it.
Production ownership guards and genuine Source/EventNode/UdevPublisher
initialization remain in force. Six other failures result from this worker's
overlong temporary Unix-socket base, corrected by using a short owned base.
The affected emulator/host command passes660 then stops on an unregistered
retained-review fixture. Ordinary checkout/review constructors now have direct
consumers at their actual owner; no pytest-fixture alias or re-export is added.

**Observed result and limits.** The final affected transport command passes350
in125.78seconds, including its independent closure assertions. A final process
lookup finds no matching lifecycle fixture actors. The subsequent retained
review command passes3 with108deselected in1.59seconds. Final targeted Ruff
passes40affected paths; whole mypy checks399files without errors; Basedpyright
reports0errors and0warnings.
Failed and successful commands
retain their exact arguments and separate outputs. These are host/process/model
proofs with coverage disabled, not a substitute for coordinator's shared gate
or final43/44 image, GPU, guest, frontend, physical-input or display-mode proof.
The unresolved Xenia readiness and rejected unknown logging remain unchanged.
Source and local/runtime job ownership are released for coordinator review.

### Ticket10: complete-scope repair and next image,2026-11-29 14:44UTC

The shared attempt02 result exposes40 Ruff diagnostics in six paths after
the earlier hand-picked scope passed. Credential roots, final reader,
worker mode and pinned cookie authority now have separate helpers.
The original hotkey startup barrier also has one helper. Predicates,
resource lifetime, failure messages, phase ordering and budgets are unchanged.
Ordinary fixture helpers preserve the existing legacy faults and assertions.
The partial-setup fixture now supplies the producer dimensions already required
by the selected timing contract.

The complete maintained Ruff scope passes. The focused command passes47
with985deselected under hostPython3.14, and targeted mypy passes seven paths.
The earlier focused run's socket children inherited a private0077 evidence
umask, unlike normal test invocation. The successful command uses0022 for
children while retaining owner-only evidence. `[INFERENCE]` The umask explains
the synthetic child-read refusal; it was corrected in the same batch as the
missing producer dimensions, without an isolated causal rerun. Both original
failures remain retained.
Actual commands and outputs
are local process/model evidence, not native or complete-suite acceptance.

One ordinary corrected-source43 image is building after fresh unchanged
capacity and protected-recovery admission. Its installed receipts may supply
acceptance directly where they pass. Its retained latest readiness observation,
first-use command timing and bounded failed-MrBoom output must answer the
remaining causal questions before another fix. No third unchanged observer,
longer deadline, logging-classifier relaxation or syslog repair is justified.

### Ticket10: corrected normal43 causal operands,2026-11-29 15:25UTC

**Method and image limits.** The ordinary working-tree generic43 build produces
`3dc2668daf4c…`, build `77db903c0d414ec78d4a5801e1ffff08`. Installed stock3.12.8,
direct staged/installed bytes, repeated state preparation and real fresh/warm/cold
Wine checks pass. Native uses that exact resident image without source overlays.
The actual EmulationStation carousel passes; all five receiver event cases pass,
but their following eight-consumer orchestration fails and the overall receiver
case remains failed. Separate ordinary MrBoom and Xenia cases also remain failed.
All three native sessions independently close; no owned prefix, container,
reservation, input route or temporary BIOS view remains.
Actual case and independent closure receipts.

**Legacy diagnostic credential boundary.** The receiver consumer reports
`Native frontend retains capabilities or privilege gains`. An isolated installed
child reproduces the selected legacy `setpriv` result: matching UID/GID1000,
CapInh/Prm/Eff/Amb0, NoNewPrivs1, but CapBnd `00000000a80425fb`. Existing
`legacy-approved` application inspection accepts this non-granting bounding
ceiling; only `native-live` requires CapBnd0. Reusing the native44-only frontend
consumer predicate therefore contradicts the existing43 profile contract.
The authorized correction is diagnostic profile selection, not changing legacy
production privilege setup or weakening44 confinement. This control is not the
original failed native consumer PID's missing status fields.

**MrBoom phase and actual logging operands.** Actual title→Quick Menu→title,
neutral final chord and core unload/reset are retained. After the final exit
chord, the live thread-group observer re-runs startup command/config inspection;
the late inspection reports no explicit config/refresh and rejects timing.
The retained original launcher actually selected its explicit config and wrote
`video_refresh_rate=60`. The coherent correction extends the existing
launch-only observation phase to libretro: retain live timing without inventing
replacement values, while continuing original PID/start/pidfd, lease, source,
window-disappearance, context and launcher/completion guards. Intermediate
MrBoom menu actions do not finish that phase. Paired real-child regressions
cover pre-final-chord output refusal and post-chord thread-group completion;
these model native I/O, not real GPU or gamepad qualification.

Unlike the earlier unretained logging failure, the new owner-only launcher
snapshot contains the actual `evmapy` logging traceback. Exact stock
`evmapy/__main__.py` selects `SysLogHandler('/dev/log')` when stdout is not a
TTY; its send fails EBADF, then reconnect fails FileNotFoundError. This is
primary evidence for that specific logging operand, not permission for a
syslog service, stock patch or classifier suppression. No logging fix has been
selected, and no complete post-exit logging pass is claimed.

**Xenia remaining discriminator.** The unchanged40-second readiness deadline
fails with the original Canary PID/start still live, selected disc open,
non-dialog render window and transport ready, but `rendered_content=false`.
The retained failure image is genuinely black. The original launcher is about
40.093seconds old and selected Canary about4.333seconds old at the latest
observation. The first-use decline helper actually returns0 in0.841seconds,
about36.687seconds after launcher start, under its unchanged10-second bound.
Neither a helper timeout nor a missing selected process explains this attempt.
Whether rendering is absent or root XGetImage misses Wine/Vulkan presentation
remains unresolved. Inspect the selected stock/Wine/Xenia logs and existing
authenticated capture path first; if still insufficient, one bounded comparison
of the original authenticated selected XID and root pixels, retaining these
same process/helper ages, is the next discriminating observation. Do not
increase deadlines, accept black pixels, substitute a title or repeat the
unchanged observer.

**Bounded source verification.** Complete maintained Ruff and affected formatting
pass. The coherent hostPython3.14 batch passes200 controls, with2privileged
actual bounding-drop cases skipped and1195deselected; targeted mypy passes all
ten affected files. The original launcher-working-directory failure and first
executed197pass/3fail/2skip batch remain retained. Ordinary fixture correction
clears inherited/ambient caller grants without dropping the retained ceiling
and distinguishes legacy NES's active-window check from MrBoom's explicit
display/config helper. These are host process/model checks, not new native or
same-source image acceptance.
Actual commands and outputs.

### Ticket10: stock logging prerequisite and X11 capture discriminator,2026-11-29 15:52UTC

**Question and method.** Recover the failed3dc receipts before another correction
or image build. Two read-only investigations inspect the retained selected
launcher/helper bytes, process clocks, exact stock logging implementation and
authenticated capture boundary. Two bounded streaming scans of the current
normal43 TAR retain only selected stock setup text and logger metadata. No
container or service starts for those scans.

**Logging cause and scope.** The actual evmapy traceback fails
`SysLogHandler.socket.send` with EBADF, then reconnect with ENOENT. Its selected
destination is `/dev/log`; this is not proof that stdout is an invalid descriptor.
The exact stdlib constructor ignores a failed initial UNIX connect after closing
the socket object, explaining the later send/reconnect sequence. The actual stock
`batocera-evmapy` helper invokes `nohup evmapy`; configgen does not override its
descriptors. Evmapy selects syslog whenever stdout is not a terminal. The
diagnostic's stock launcher explicitly has a pipe, while the ordinary project
session supplies no terminal or stock logging service.

The actual packaged provider is **syslog-ng**, not the upstream comparison's
conditional BusyBox logger. Stock `S01syslog-ng` starts `/usr/sbin/syslog-ng`.
Its exact config reads `/proc/kmsg`, listens on UNIX stream `/dev/log`, receives
internal messages and writes `/var/log/messages`. Application-only startup omits
that stock boot service. The current evidence therefore establishes a missing
stock logging endpoint, not an emulator crash or a required PTY.
Exact-image setup and config
remain bound to3dc/build77db903c0d414ec78d4a5801e1ffff08.

The coordinator explicitly rejects adding full stock boot/syslog-ng,
`/proc/kmsg` access or capabilities, a replacement receiver, PTY, logging
suppression or stock edits in this ticket. No Ready acceptance requires that
new logging service. Existing observed-exit validation independently requires
the original emulator/window to end, launcher0, buffered actual GL context and
live default reset; diagnostic termination classification remains rejected.
That unchanged diagnostic cannot explain or repair the separately proven
post-chord argv/config reread. Original MrBoom remains failed until a new normal
image supplies its own actual completion proof. Missing stock noninteractive
logging is a retained operational limitation, not a passing skip.

**Xenia limits.** The retained bounded launcher tail stops after final selected
command dispatch. Stock `runCommand` buffers guest stdout/stderr until that
guest ends, so no guest GPU fatal/presentation result can be inferred from this
live outer stream. No separate Xenia/DXVK/VKD3D log was retained. The first-use
helper completes0 in0.841seconds. Same-host clock operands give launcher40.093
seconds and selected Canary4.333seconds at failure, with helper completion at
launcher36.687seconds. These facts do not establish that a longer budget would
render.

The correct focused original fullscreen XID is independently joined to the
selected PID/start, but capture reads the X root only. The failure PNG is black;
its existence does not prove that the selected drawable has the same pixels.
[Xlib's XGetImage contract](https://www.x.org/releases/current/doc/libX11/libX11/libX11.html#XGetImage)
requires a valid viewable window and valid onscreen bounds, with undefined
contents for some obscured/inferior regions. It does not establish a known
Wine/Vulkan capture defect in this run.

The coordinator clears exactly one distinct old3dc causal invocation: preserve
the original case/helper deadlines and all acceptance predicates; at the
original before-chord or failure boundary, pin its actual process/start/XID,
validate InputOutput/viewability/translated bounds, compare authenticated
selected-drawable and root pixels, bracket focus/identity/lease and retain at
most64KiB of actual selected own log tails. The observer is not application
authority and must close within owned absence. Invalid pins/auth/capture stop
this discrimination, without another observer. Two valid black reads remain
unresolved; selected nonblank/root black proves only a capture discrepancy.
No invocation or build has run in this tranche. Native allocation's required
bridge network versus the global networkless envelope is being resolved before
effects; the maintained guard is not weakened.

### Ticket10: capped causal invocation and failed observer admission,2026-11-29 16:04UTC

The coordinator resolves the envelope before effects: this one Wolf-native
observation retains the existing bridge/private-namespace/capability contract;
ordinary local check containers remain networkless. Only the owned request
adds4GiB memory, equal memory-plus-swap, two CPUs and512PIDs. No default,
product validator, ports, profile or network policy changes. This does not
retroactively establish bounds for older native cases.

The first private driver refuses before allocation because its selected-case
hook also intercepts preparation's frontend reservation. Its failed receipt
and complete protected closure remain separate. Correcting hook installation
order allows exactly one native invocation. Fresh resident/protection/health
admission and independent effective numeric-limit inspection pass.

The borrowed observer exits0 but records `discrimination_complete=false` and
`AssertionError` in its initial `find-original-probe` phase. It acquires no
original process pin, authentication, selected drawable, pair or own log tail.
There is no second observer or unchanged retry. Original Probe668/start161250023
already has3.939seconds of lifetime when the observer starts at1612504.169311,
using the unchanged host's previously observed100-Hz tick conversion. This is
not evidence that the probe had yet to start.

The private finder incorrectly matches a probe-path substring anywhere in argv.
Immutable `session.sh` passes the original command through
`runtime.py session`, so that UID1000 parent also contains the probe argument.
Retained startup roles independently contain both runtime-session and its
emulator-probe child. A local four-phase exercise of existing production
`startup_processes` distinguishes absent, parent-only, real child and argument
decoy by exact script position; the failed substring design instead matches
two and three candidates. This proves a method defect. **The historical exact
assertion and candidate count were not retained** and cannot be reconstructed
after cleanup. Duplicate-candidate rejection remains a strong inference, not
an invented historical operand. No native authentication defect is established.

This capped original case has a different failure from the prior black guest:
at the unchanged startup boundary the original launcher remains pending,
selected emulator is null, core is false and transport is ready. Latest
readiness is1612544.399486 against launcher start161250442, about39.979seconds.
No first-use operation is reached. The incomplete, clipped65472-byte retained
tail contains actual winetricks/vcrun setup and no selected Canary dispatch.
The actual waiting child, setup return status and sufficient cause remain
unknown. Do not attribute the difference to CPU throttling or diagnose the
earlier black pixels from this pre-guest result.

Early kernel reads corroborate memory4GiB, swap0, CPU200000/100000 and512PIDs,
with388681728-byte memory peak,10PIDs and zero memory/PID limit events at that
early moment. Terminal Docker state has `OOMKilled=false`, exit1. The observer
does not retain later peak/events or `cpu.stat`; those absent measurements
cannot be recovered after complete container absence.

Both attempts independently preserve all complete image/container rows,
protected F/E/original43/remote51f, selected config/API/home/recovery,
Wolf/Pulse and current3dc/TAR/manifest. Observer SSH/process closure and native
owned absence pass. No image build or application source change follows.
Compact findings, original failures and local method proof
record the exact limits. A proposed next method borrows the already observed
original probe identity instead of scanning names, verifies namespace/NSpid/
UID/executable/start and retains original setup/resource operands at the
ordinary final boundary. It awaits a new coordinator decision before effects.

### Ticket10: reviewed direct observation method,2026-11-29 16:34UTC

Fresh `nproc` reports8, so the proposed8CPU experiment refuses its required
16CPU prerequisite before allocation. The coordinator separately authorizes
4CPU, retaining half the host, with unchanged4GiB memory/equal memory-plus-swap,
512PIDs and maintained native bridge/namespaces/caps. This is an experimental
envelope difference, not proof that2CPU caused the earlier pre-guest failure.

That first4CPU case fails in the private method's effective-admission path:
the root helper returns empty stdout with exit0 before observer launch or
lease grant. Original startup roles are present, but no original launcher,
helper or Canary starts. Root effective-limit/final-boundary measurements are
not reached. All owned absence/protected closure checks pass; terminal Docker
reports `OOMKilled=false`, exit143. Do not reinterpret this withheld-lease
failure as a guest-rendering or four-CPU result.

The private helper's256MiB address-space bound also reaches Docker's Go
client. A distinct read-only `docker --version` under that bound fails2 before
daemon access with `failed to reserve page summary memory`. Its `admit_only`
branch also suppresses the caught failure receipt. This establishes concrete
method defects; the discarded historical inspect return/check stays unknown.
The coordinator requires local protocol and real capture proof before another
native invocation.

One direct private method now keeps Python's256MiB soft/4GiB hard AS,15CPU-
second and16MiB file limits. Safe `prlimit` exec gives only Docker CLI4GiB AS,
without a multithreaded preexec hook. Every admission failure emits structured
phase/check/actual error and nonzero status. Four complete admission subprocess
controls pass: success, CLI17, wrong envelope and wrong owner. Their external
Docker container reply is explicitly modelled, not native qualification.
Separate real remote image inspection pins3dc under the actual child4GiB
limit while Python stays256MiB; a complete real missing-object admission emits
structured CLI1/OS1 rather than empty successful output.

The existing private-cookie Xvfb fixture is reachable. The exact selected/root
`XGetImage` operation captures four real colors in both64x64 PNGs. Actual
BadWindow after a valid guard is contained; prior error handler and usable
connection survive. Fixture server, cookie, Desktop and pins close. All three
controls pass, while unchanged `rendered_content` remains false below its
native minimum dimensions. No NVIDIA/context/lease/stock/Canary or client
qualification follows. Actual borrowed-app payload factory and direct driver
parse before any allocation.

Coherent local proof, retained failures and exact limits
bind these observations. The coordinator reviews them and clears exactly one
fresh original-role-borrowed3dc observation under4CPU after fresh admission.
Actual native namespace/NSpid/UID/executable/start/authentication/window/lease
joins remain mandatory; invalid join, both black or no guest stays inconclusive.
No retry, image build, source/stock/input/title/config/deadline/lifetime change
or broader quota/default is inferred.

### Ticket10: actual reviewed observation and owner-cleanup race,2026-11-29 16:42UTC

The single reviewed3dc invocation passes fresh admission and independent actual
4CPU/4GiB/equal swap-bound/512PID/bridge inspection. Original host878038 maps
to Probe668/start161488641 in the owned PID namespace; UID/GID1000, actual
stock Python inode, exact script position, parent and start join pass.
NNP1/effective-permitted-ambient caps0 and inherited-cookie Desktop are real;
legacy nonzero CapBnd is retained, not silently made a native44 credential.

The original40-second startup still fails. Its actual original receipt has
live Canary2240/start161492702, XID25165828, selected disc/non-dialog render
window/core/transport true and content false. First-use helper returns0 in
0.836685seconds. Borrowed observation reaches launcher40.009971seconds and
Canary3.489971seconds. The original1280x720 failure PNG has every RGB channel
uniformly zero. No selected guest renderer error is identified in the clipped
65522-byte launcher tail; actual Canary dispatch tokens are present, while
the child output remains draining/non-EOF. Absence of a renderer log is not
proof of a missing renderer/dependency.

The app observer refuses `original-actors-still-live` in its paired-capture
phase. **No valid selected/root pair is retained.** The method does not retain
the exact initial/inter-shot/final guard site or per-pin validity. Its local
capture result is assigned only after all guards succeed; any partial PNGs
are discarded at scratch cleanup. Therefore it is incorrect to claim the
first guard failed, that no XGetImage executed, or that both draws were black.
No retry follows this invalid actor bracket.

Immutable owner source publishes failure, immediately publishes cleanup-start,
then `close()` releases input, takes its failure root screenshot, retains
launcher bytes and stops owned emulator/launcher. Cleanup-start is4.159ms
after failure; observer latches ages8.519ms after failure and finishes195.401ms
after it. There is no external-observer acknowledgment or lifetime guarantee.
The source proves an ordinary teardown race exists; attributing this particular
unidentified dead pin/read stage to it remains an inference. Subsequent
launcher0 follows explicitly forced emulator teardown and is not stock-exit
success.

Root before/boundary/after counters are retained: CPU400000/100000,
`nr_throttled=0`, `throttled_usec=0`, memory/OOM/PID limit events0 and swap0.
After-observer memory peak is2009444352bytes, PID count165 versus194 at the
boundary. These actual bounds do not retrospectively qualify earlier cases
or explain the older black pixels. The separate process snapshot fails its
4096-byte argv bound at4097. The borrowed UID1000 observer itself carries a
10811-byte `-c` payload, a source-proven design conflict with that collector;
the historical offending PID was not retained. No Wine-prefix wait cause
is established by this failed reduction.

The observer is reaped; app Desktop/pins/scratch and host pin close. Independent
owned absence and all17 full protected-closure checks pass at16:37:43UTC.
Wolf/API/Pulse, every image/container row, selected config/homes/recovery,
F/E/original43/remote51f and current3dc/TAR/manifest remain unchanged.
Exact causal finding and measurements
preserve this failure. The proposed next causal boundary is the existing
owner's pre-stop failure screenshot, not another post-failure external
observer. A source/image diagnostic decision is required before implementing
that proposal; no source, stock, input, deadline, lifetime or build change
is inferred from this record. Ticket10 is still In progress.

### Ticket10: owner pre-stop diagnostic correction,2026-11-29 17:07UTC

The coordinator authorizes only the legacy Xenia failure-capture seam, not
another external observer, a startup deadline change or a rendering fix.
`EmulatorProbe.close()` now gives its existing bounded screenshot child the
original PID/start/XID before stopping the original actors. The same child,
same ten-second bound and inherited authenticated Desktop retain the existing
root screenshot and the selected full-screen drawable. Original pidfd/start,
focused window and geometry are bracketed; no replacement finder, observer,
application actor, lifecycle hold or input is introduced. Native44 retains
its original capture path and collection list.

`xenia-failure-captures.json` distinguishes complete, partial and invalid
diagnostics. A rejected original-actor join can retain the existing root
once with `root_unjoined=true`; it does not retry a failed root capture or
claim that those pixels belong to a valid selected actor. Real X errors and
fixed error class/errno remain bounded. Capture errors do not replace the
original case error, change acceptance or turn a failed case green.
The legacy-only collector and existing private remote allowlist retain the
new `emulator-failure-selected.png` and sanitized sidecar.

Coherent affected checks
pass affected Ruff, mypy on ten files and64 focused tests. Actual private,
MIT-cookie Xvfb exercises the maintained selected/root XGetImage path,
viewable64x64 two-color images, real BadWindow with retained root/restored
handler and stale-start root-only failure. These are nonqualification
controls, not native or game rendering evidence. Owned failure→capture→stop,
lost-pin/error/no-pin preservation, unchanged44 and private collection/
sanitization controls pass. Resource-capped checks peak135.3MiB, with zero
swap. This is not the final shared suite or coverage gate.

The broader affected attempt remains failed:1074 passed/11 failed.
Its long private basetemp exceeds the real evmapy Unix-socket path bound;
the corrected short owned invocation passes. Matrix tests now select the
intended backend by identifier, inspect actual unallocated rows rather than
repinning incidental counts, and exercise NES publication/durability through
NES selection rather than unrelated required Xenia/MrBoom prerequisites.
Individual frontend/five-receiver passes still do not assert the independent
eight-diagnostic gate. Earlier13 passing tests with process2 lacked explicit
`--no-cov`: maintained conftest correctly rejected incomplete coverage
combination. None of these failed receipts is relabelled.

Source and receipts are submitted for coordinator review before any new
normal43 build. Current3dc still predates all credential/final-chord and
pre-stop corrections. All retained native failures, operational syslog
limits and short actual Canary lifetime remain unresolved by local tests.

### Ticket10: exact6e47 installed local proof,2026-11-29 17:36UTC

The existing completed ordinary build selects exact6e47, build
`2003fe933f054b7d944a0548a9941cdc`; no rebuild runs. Maintained
`PackagedChecks` passes under untouched stockPython3.12.8 with48 installed
runtime modules, six stock dependencies, production resources/check-runtime
and selected stock APIs. Independent bounded1MiB direct comparisons match81
current/staged shared files and83 installed/staged files. Generated43.1
selection/bridge configuration is recorded separately, without project hashes.
Fresh/repeated state preserves3971 entries and128378651 regular-file bytes
with mode/uid/gid/size/mtime/ctime; nine release/account/owner/symlink refusals
preserve protected data. Repeat ACL/xattrs are not compared.

Actual authenticated private-X11 Wine passes fresh, warm, stopped-and-empty
prefix cold readiness and incomplete-prefix refusal without repair. Original
Wine actors, private bus/Openbox and credentials are retained. Effective,
permitted, inheritable and ambient capabilities are zero withNoNewPrivs1;
legacy43's bounding ceiling is not incorrectly treated as native44's strict
all-zero contract. Container/home/prefix/server/socket/auth cleanup passes.

The existing real-Xlib fixture also exercises the NEW installed
`capture_checkpoint` launcher and `capture-failure` CLI under stockPython3.12,
from a separate private fixture path. Complete64x64 two-color selected/root
PNGs and actual stale-start root-only partial/error behavior pass, with
private Xvfb/socket/auth/container cleanup. Initial host library discovery
skips before allocation; selecting the already recorded libX11 path resolves
only that invocation prerequisite. This is device-free ABI/pixel/pin proof,
not Canary/NVIDIA/native acceptance or a rendering fix.

Independent closure retains its rawfalse aggregate. All complete local
containers/volumes and prior image fields except the permitted builder-tag
move are preserved; only current6e47 and builderf5a8 are added. Remote
config/profiles/apps, protected image identities, selected homes/recovery,
volumes and full Wolf record agree. An old exited Wolf-UI container disappears,
the same client's running Wolf-UI and a new Steam lobby appear, and corresponding
session/lobby/Pulse rows grow. Every other preexisting container and old
session/lobby/audio row is preserved. Both remote operations were read-only;
all four APIs and Pulse queries succeed. Family activity is not frozen or
described as byte-identical. Full raw differences and classification remain
separate.

Normal promotion actually retired old3dc's TAR, not either Docker recovery
copy. Current6e47 TAR/canonical and independent exact F recovery remain
available. Global retention staysdeferred/one_current_outputfalse for40 unknown
legacy extractions and12 unproven paths. Local capacity is94465798144bytes;
remote23700291584bytes cannot meet the previous37238179858-byte transfer
floor. Exact remote3dc retirement is only proposed, pending parent grant and
fresh reference/nonuse/recovery guards. No transfer or retirement runs.

Private exact-image receipts, methods and closure classification
retain these local outcomes. Next is capacity authorization and exact-image
native frontend/five/eight/MrBoom/Xenia with owner-bound pre-stop capture,
then the remaining seven variants. Affected44 requalification, parent final
gates and separate physical acceptance remain required.

### Ticket10: exact6e47 ordinary core findings,2026-11-29 18:10UTC

The same image is now resident remotely after one bounded continuous stream.
Ordinary frontend and all five individual receiver scenarios pass. The eight
diagnostic never enters its first phase: its actual Unix peer has the legacy
contract's zero active capsets/NoNewPrivs1, retained bounding ceiling and group0,
but two reachable checks incorrectly apply native-only bounding/group policy.
The bounded source-policy inventory
separates those checks from native-only labwc/keyboard/shortcut-worker guards.
The default native contract is not changed.

Actual MrBoom
shows the title, RetroArch Quick Menu and returned game screen. The original
window/emulator disappear, the original stock launcher returns0 and no forced
teardown completes the game. Parent also visually reviews the three retained
screens. The row still fails the two-second post-return live-default helper
check and stock logging classification. The helper is the exact app child,
stockPython executable/argv/start, returns0 and is not killed. Original
partial source/event operands were not retained; neither file absence nor
launcher0 proves the required logicalKEY_MENU139→SPACE57down/up on the SAME
final. A44 stock callback is not a replacement for this43 observation.

Actual Xenia
expires its original40-second startup bound with no selected Canary actor or
window. The owner-before-stop capture remains invalid: the1280x720 root is
black, no selected PNG exists and there is no qualified pair. The original
unclipped19,789-byte launcher output stops after Vulkan1.4.303 discovery at
stock `winetricks -q vcrun2022`. Fourteen existing process-shape records
retain launcher688→winetricks1078→winetricks1809→wine-preloader1988 plus later
Wine actors; every selected-command predicate is false. This is pre-guest
setup, not the earlier3dc's short-lived selected Canary/rendering observation.
The buffered stock log alone cannot identify the waiting installer.

Stock43's `Runner.__run_wine_process` buffers both pipes in `communicate()`;
`install_wine_trick` writes its done marker only after that call returns.
Unchanged stock winetricks derives its cache at4744–4759 and runs the x86/x64
download, extraction and installer sequence at13036–13090. The earlier exact
stock copies remain primary references. A bounded direct6e47 stopped-container
copy also retains the unchanged hotkeygen send implementation: create a
`virtual keyboard`, wait0.1seconds, emit press, wait0.3seconds, emit release.
It does not itself observe forwarding. Extraction receipt
records exact image continuity and independent owned-container absence.

All three actual core batches independently close every15 protected-state,
owned-absence, image, Wolf/API/Pulse predicate. No family activity is stopped.
The source repair is not image acceptance. Real local startup and native-only
credential controls pass after the fixture clears its actual inherited active
capset while preserving ceiling/groups; same-loop partial default observations
are retained without relaxing any event/source/release condition. The latest
focused batch remains16passed/1failed because one successful local helper
observation sees a transient parent command line immediately after creation.
That local race is not attributed as the actual MrBoom cause; raw failures
remain. No new normal build, source overlay, guest observer, stock change,
unchanged retry or deadline increase is authorized.

Parent approves necessary failure-only child/wait/pipe/cache operands in the
SAME existing owner-before-stop bounded child. It may use only the original
launcher pin and owned descendants, no global finder or pipe consumption;
missing, changed, permission and overflow operands stay explicit unknown or
partial. Coherent causal tests and stockPython3.12 changed-path smoke precede
the next parent build checkpoint. Remaining seven variants, affected44,
integration and separate physical acceptance remain unqualified.

### Ticket10: settled source-only peer/default step,2026-11-29 18:24UTC

Final affected verification
passes18 tests in16.49seconds; affected12-file Ruff/format/strict mypy also
pass. The helper-test exec race is resolved by its own readiness pipe before
identity inspection, not a production delay or relaxed helper check. Actual
legacy inherited credentials and separate strict-native refusals are exercised.
Same-loop incomplete source/event/helper-return/final/clock operands survive
failure; the existing host sanitizer already retains them without arbitrary
environment, so host code is unchanged.

Two earlier failures remain unresolved and retained: the legacy eight→host
aggregate model check and prepared-owner's missing failure receipt. No unchanged
test or native retry confirms them. The approved bootstrap child/pipe/cache
diagnostic is not yet implemented, and no source-only result is relabeled as
6e47 image acceptance. New normal43/affected44 evidence still requires the
parent checkpoint; full-suite, coverage and physical gates remain outstanding.

### Ticket10: bounded bootstrap facts and fixture-model resolution,2026-11-29 18:45UTC

The retained aggregate failure is now localized to its modeled root journal:
the private0077 runner makes both the initial file and atomic replacement0600,
which the confined SDL reader cannot read. A normal022 capture passes, while
the discriminating private-mask capture retains the original abort and absent
first-focus snapshot. Explicit0644 publication within its existing private
directory fixes the model; the regression now exercises0077 and keeps exact
consumer bytes and independent cleanup checks. Prepared-owner likewise used a
foreign-owned0600 fixture, producing a DAC refusal before its intended owner
policy check. Explicit0644 reaches that unchanged refusal. Neither result
establishes an actual6e47 eight pass or a production-policy defect.
Retained causal receipts.

The failure-only capture child now reads the original launcher's bounded,
pidfd/start/parent/UID/executable-checked descendant tree. It exports only fixed
stock installer tokens, kernel state/wchan, fd0/1/2 numeric metadata and safe
readlink classification, plus two fixed-default vcrun2022 cache-file metadata
records. It never consumes stdout/stderr pipes, exports arbitrary argv/env/path,
finds unrelated processes, diagnoses an inferred wait, changes a stock command
or extends the existing ten-second child bound. Missing, permission, exit,
pin-change and overflow facts remain partial/unknown. Default-cache metadata
does not establish that an environment override is absent. The same private
failure sidecar retains available facts even if selected/root capture fails.

The changed focused batch passes23 tests, including real dumpability denial,
pin/missing/exit-race/overflow/privacy and partial-cache controls; all11 affected
files pass Ruff check/format check and strict mypy.
Focused result.
Separate network-disabled, resource-bounded containers execute unchanged6e47's
actual stockPython3.12 against changed source mounted only under`/fixture`.
Actual Xlib selected/root and stale-selected partial/root cases both pass and
retain the launcher tree; owned containers/Xvfb/socket/cookie are absent
afterward and local image/container/volume inventory is unchanged.
Actual3.12 smoke and closure.
This is interpreter/changed-path proof, not a product overlay or Canary/native
acceptance. Parent review precedes another normal build; actual bootstrap
cause, new-image core, remaining variants and affected44 acceptance are pending.

Parent review catches a cache-path privacy gap before any build: leaf-only
`lstat` does not prevent intermediate symlink traversal. Both real symlink
controls fail before repair. The fixed path now starts at the already admitted
real`/home/retro/userdata` directory and opens every directory component with
`O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC`, retaining descriptors through the no-follow
leaf stat. This respects the intentional admitted`/userdata` link without
following user cache links. All11 bootstrap controls and affected two-file
lint/format/strict types pass. Actual stockPython3.12.8 separately observes
positive fixed-file metadata, then rejects both parent and cache-directory
symlinks as partial/unknown without outside device/inode/size fields; complete
tree facts remain available. Owned launcher/container closure and unchanged
local inventory pass.
Original red controls,
green controls,
actual3.12 repaired walk.
At18:51UTC the parent grants one guarded ordinary normal43 build and subsequent
installed proof, not remote retirement/transfer/native or physical acceptance.

### Ticket10: serial-session exact replay,2026-11-29 19:30UTC

Preserving the original6e47 Xenia selection on new22eee exposes a host-only
session defect. `NativeSession.run` changes a regression configuration to a
single-case tier without resolving its `case_selections`. The unchanged
`NativeConfig` validator rejects the leftover matrix-only mapping even for
frontend execution. The public regression first fails at that exact boundary,
before native effects. Earlier implicit PSX sharing did not exercise this input.

The minimal host correction resolves only the requested case's record into the
existing single-case `selection` input and removes the matrix-only mapping from
that child configuration. PSX keeps explicit counterpart and first-renderer
sharing. Initial full configuration validation, selected stock/profile/media
validation, wrong-case rejection and serial ownership remain unchanged.
No packaged runtime source or selected image changes.

The consumer regression reads a real owner-only reproduction file, runs
frontend and another emulator without consuming it, then observes the original
record and its media reference in the selected emulator's retained private
evidence. Normal coordinator validation, reproduction-before-input ordering
and every owned case/reservation cleanup remain exercised. External native
devices/media are modeled, so this is not actual Xenia guest proof.
The coherent bundle passes87 session/preparation and10 replay/refusal controls,
affected Ruff/strict types and corrected formatting.
Original red and complete command receipts.
The actual22eee native attempt must separately retain the exact original6e47
Xenia record, not choose another disc or transfer another image's acceptance.

### Ticket10: actual22eee core and receipt applicability,2026-11-29 19:41UTC

The new normal image passes frontend and all five receiver assertions, then
refuses the later eight-phase owner preparation. Its compound guard checks
final acknowledgment, the pinned hotkeygen pidfile and stock evmapy argv. The
saved failure does not distinguish those operands. Actual stockPython3.12.8
inspection establishes evmapy's shebang is`#!/usr/bin/python`; the guard's
bare-script and`/usr/bin/python3` spellings do not describe that kernel argv.
This is a sufficient source-contract defect, not proof that the other two
operands were true in the already-destroyed case.

MrBoom's title, actual Quick Menu and resumed guest are visible. The original
window/process disappear and the stock launcher returns0 without forced
teardown. The new partial now rules out missing helper identity or nonzero
helper return: the exact owned helper and source are observed, SAME final stays
live, and no expected SPACE edge arrives during the unchanged two seconds.
The saved stock daemon rescans outside its SIGHUP handler and polls for1000ms;
the stock helper waits100ms before emitting and releases after another300ms.
That exposes a possible subscription-order race, but there is no retained
daemon-reader timing or effective live mapping to establish it as this cause.
No sleep, retry, replacement helper, deadline change or stock patch follows.

The collector has a separate, proved applicability bug. Its unconditional
MrBoom branch requests the44 independent root gameStop receipt on43, although
the runtime only installs that lifecycle for stock LabWC. The smallest
host-only repair uses the same display-and-case predicate as the consumer.
Real root-owned filesystem controls fail three legacy cases before repair and
pass all12 complete/missing/wrong-owner combinations afterward. The coherent
receipt/MrBoom bundle passes196 tests and affected static checks; actual
stockPython3.12.8 also executes all12 changed-source fixture cases. This is not
an image overlay or a native MrBoom pass. The earlier raw local closure stays
false for Mounts ordering; complete-record normalization independently proves
that sole difference and owned absence.
Commands and results,
stock smoke
andclosure classification.

Original-selected Xenia progresses beyond the old dependency boundary. Its
actual stock actor is pinned and the first-use helper returns0. The earlier
preloader-false resample is transient, not a terminal admission failure.
Readiness instead retains a live original render window with
`selected_disc_open=false`,`core_loaded=false`and no rendered content until
the original40-second deadline. Exact metadata reproduction does not prove
guest boot compatibility. The selected capture is a black guest canvas below
the menu bar. Other historical43 selections observed an open disc, but they
cannot replace this required original record. No guest-input, observer
gameplay, cold-relaunch or exit pass follows.
Actual core and exact replay.

All four cases independently close, and the session's final complete protected
scope passes13 predicates against its fresh post-stream baseline. This does
not erase the preceding stream's rawfalse family changes or identify the
unproven production-home root-mtime origin. Core still fails, so shared full
suite, coverage and all-files gates stay held.

### Ticket10: causal operand batch,2026-11-29 20:11UTC

Actual stock43 source and a real kernel-argv smoke establish
`["/usr/bin/python", "/usr/bin/evmapy"]` for the selected daemon. The transport
admission now requires that exact shape, the existing parent/app/namespace
guards, a still-valid process pin and the executable's same-file identity with
stockPython3.12. This does not loosen44 admission or prove the two other
operands of the old compound failure. Its actual consumer regression exercises
the real root-owned eight-phase flow and strict host aggregate.

The stock43 lifetime/default contract is applicable, not a44 hook assumption:
the project's unchanged daemon runs `Daemon(permanent=True)`, configgen's
context manager finally invokes `hotkeygen --default-context` without stopping
it, and the failed case independently observed that SAME final daemon alive
after original launcher0. Stock `--send` creates its virtual keyboard and
holds the mapped key for0.3seconds after a0.1second setup wait. The daemon's
SIGHUP marks reconfiguration for its next poll loop. Those source facts make a
subscription/timing hypothesis plausible, but do not establish why the actual
two-second challenge saw zero final SPACE57 events. No timing change, reload,
replacement helper, synthetic wake or daemon service was added.

The existing loop now captures at most three bounded observations of ONLY
the already-pinned daemon's descriptor metadata/read mode for the observed
helper-source device identity. It rechecks PID/start/pidfd and node identity
before/after, bounds descriptor and fdinfo work, and never reads input/pipe
bytes or exports descriptor paths. Missing, stale or overflowing facts are
partial; one missed instant is not evidence of no subscription. The
actual stock3.12 fixture receipt
records seven descriptor scenarios and0.334ms for three real metadata samples.
That measures fixture overhead, not native subscription or successful delivery.
The raw local closure remains false for Mounts-array order only; its separate
full-record classification
retains that raw false rather than rewriting it.

Xenia's terminal readiness flags and black selected canvas still identify no
cause. The current private launcher console is clipped, and no separate Canary
log survived that case's cleanup. Stock43's retained
`xeniaGenerator.py`
copies the PE tree and portable marker into the xbox360 bottle's
`xenia-canary` directory and sets `Logging.log_level=1` without an explicit
`log_file`. Upstream Canary's
[logging initialization](https://raw.githubusercontent.com/xenia-canary/xenia-canary/f85f4c3ca/src/xenia/base/logging.cc)
defaults an empty log path to the executable folder plus app name, and
[its application constructor](https://raw.githubusercontent.com/xenia-canary/xenia-canary/f85f4c3ca/src/xenia/app/xenia_main.cc)
uses `xenia`. This establishes a bounded candidate default
`/home/retro/userdata/system/wine-bottles/xbox360/xenia-canary/xenia.log`,
NOT an exact source-to-installed-fork binding. Missing must remain unknown;
there is no alternate-path or filesystem search.

The approved diagnostic remains in the SAME existing pre-stop capture child,
after original launcher ownership admission, with that pin revalidated after
collection. Component nofollow and held directory/file descriptors protect the
fixed path; regular type, current UID, single link and non-group/world-writable
mode precede any read. Before/after metadata and named-inode comparison retain
concurrent growth/replacement as partial. The total byte cap is64KiB: whole
small file, or32KiB head plus32KiB tail with explicit clipping/gap/offsets.
Actual unknown errors and private titles remain investigable in the
owner-only selected `xenia-failure-log-private.json` artifact; public capture
and probe responses contain metadata/status only. The initially overrestricted
fixed-token parser was removed after the coordinator corrected the privacy
boundary to the Ready specification. No lossy token classifier or Xenia
policy/compatibility fix is claimed.

The final coherent bundle passes224 runtime controls plus three actual
host/state artifact consumers. After correcting lint/import layout and deleting
the old fixture's incidental scheduler-state/wchan assertions, the
final25 log/capture controls and11-file static receipt
pass. Actual stockPython3.12.8
passes eleven real owned-process/file/privacy cases under verified local
kernel caps; this is changed-source smoke beneath`/fixture`, not an installed
normal-image/native pass. Initial fixture permission and scheduler failures
remain retained. Full-record independent closure is true after ONLY
Mounts-array sorting; the raw aggregate remains false. The
20:15UTC handoff
releases ownership without inherited resources; core, remaining seven cases,
affected44 and operator gates are not complete.

### Ticket10: metadata race review corrections,2026-11-29 20:29UTC

Parent review finds four concrete diagnostic defects before any new image:
O_PATH's access bits look read-only despite no read authority; a descriptor can
close/reuse between initial stat and fdinfo; named-log unlink after pread loses
already-read bytes; and final descendant revalidation can abort fixed log
collection even while the original launcher remains valid.

The reader now reports path-only separately and re-reads the same proc FD's
identity after fdinfo without using DirEntry's cached stat. Changed identity
becomes partial/unknown. The log keeps already-opened bounded bytes with
changed/named-missing or named-unknown metadata. Descendant validation errors
remain in partial tree evidence, while explicit original-root revalidation
still precedes and follows the independent fixed log. Wrong/dead root admission
continues to refuse all log collection. No input/timing/helper/stock behavior
changes.

Twenty-six focused controls pass, including real O_PATH, deterministic
dup2 reuse between stat/flags, unlink after actual pread and a real admitted
child's signaled exit. All five affected source/test/helper files pass Ruff,
format check and strict mypy. A separate network-disabled stockPython3.12.8
UID1000 fixture exercises those four real OS boundaries with actual4GiB,
zero-swap,2CPU,512PID kernel limits. It passes without native devices or an
installed-source qualification claim. Independent full-record closure passes
after only Mounts-array sorting; raw container equality remains false.
Actual receipts.
The original native failures remain failed; new image/core evidence is pending.

### Ticket10: prepared43 same-owner provider method,2026-11-29 20:35UTC

The actual retained predecessor's`helper_source` and its exact-owner lifecycle
wrapper are read before reuse. The prepared43 acquisition requires the private
PSX selection's exact entry/member/identity, original stock43 launcher/controller
argv, original DuckStation executable and UID1000, and the owned init/parent/
actor namespace/cgroup/lifetime joins. The actual maintained stock wrapper
(`duckstation_wrapper.py:74–109`) adds exactly one positive uint32 hexadecimal
`-visual` pair only for final OpenGL on the non-Wayland route. Vulkan does not
gain that pair; the provider's43 argv admission follows that source, not the
earlier44 shape.

Fifty-five syntax, consumer/refusal, pin-recheck and lifecycle controls pass.
Their process/file/Docker/SSH boundaries are explicitly modeled, not actual
provider or GPU acceptance. A minimal private context reuses the prior wrapper's
exact case-owner label, chaining the already-installed numeric resource hook
after the ordinary preparer and leaving the native case/request unchanged.
The inherited observer retains the before-chord XCB and observed GLX/EGL or
Vulkan NVIDIA maps/map_files/renderFD joins with original pin rechecks; mapping
does not prove successful/exclusive API use or rendered guest output. No44
method, global finder, Xenia observer, hold or new input is added.
Parent reviews the complete method and accepts it for ordinary corrected43 GL
and Vulkan only, after actual installed proof and an independent native grant.
GL acquisition requires the visual pair: it cannot assess an off/no-visual
comparison or turn its refusal into negative renderer evidence. Preparation
itself performs no native allocation or provider observation.

### Ticket10: actual ecafd installed causal bundle,2026-11-29 20:56UTC

One ordinary normal43 build produces exact`ecafd1e6343177651f93e63c816fa95fb9f6437b862e5fd40083fb27b9e00faf`/
build`06ce4d58616a4d39802f6b76666f5357`, preserving112729stock paths,
21862additions and SHARE. Actual stockPython3.12.8 executes installed imports,
resources/check-runtime, fresh/repeated state/nine refusals and private-X11 Wine
fresh/warm/stopped-empty cold/incomplete-prefix refusal. Direct bounded
comparisons find82current/staged and84installed/staged shared files equal,
without project hashes or a source overlay.

Three existing installed capture/bootstrap modes pass. The old cache fixture
then raises TypeError before snapshot because its call omitted the new required
output directory. Preserve that failed checkpoint and rawfalse closure:
protected fields all pass; only no-failure is false. The parent-authorized
private fixture adaptation supplies its own directory and bounded owned log,
then runs only failed cache-positive/two-directory-symlink controls and the
not-yet-run installed metadata/private-CLI groups. No production source changes,
settled Wine/state/capture repeats or guard suppression are needed.

Installed real O_PATH/FD-reuse/unlink/descendant-churn boundaries pass. Actual
stable installed capture-failure child/CLI retains whole, bounded head/tail and
empty fixture-log bytes privately0600 within0700, while public results contain
metadata only. Actual missing/leaf-symlink/permission/wrong-original-start cases
do not publish private bytes; original launcher/descendants and owned container
settle. The no-display capture error is intentional error-path evidence, not
native rendering. A separate20-predicate supplemental closure passes. These
are inert fixture logs, not an actual Xenia failure explanation or successful
native guest/input/cold acceptance.

Actual receipts and preserved inherited-label classification
bind this new image to the reviewed source. Original22eee native failures remain
failed; newecafd core and affected44 qualification remain separate work.

### Ticket10: actualecafd native and protocol cause,2026-11-29 21:20UTC

The exact ordinaryecafd/build06ce image completes frontend and all seven normal
emulator variants at720p60 with maintained case evidence and cleanup. The actual
surfaces include boot/title views, both DuckStation PS BIOS splashes, xemu Xbox
boot animation and Atari rendered game; they are not physical gameplay proof.
All11 case absences and final13 protected closure predicates pass. Both corrected
43Duck collectors observe bracketed provider provenance with equal endpoints,
closed pidfds and collector0, using54GL/57VKsamples. Their required positive
`-visual` pair makes the GL method unsuitable for a no-visual/off comparison.

Five receivers pass, but the eight-phase extension refuses its first preparation
reply. A concrete source contract explains that exact `missing result` refusal:
`input_transport_supervisor.tick_diagnostic` returns successful prepared fields
plus`ok`, without`command`; `stock_shortcut_service.request` requires both true
`ok` and the exact requested command. The positive lifecycle fixture replaces
the real request consumer with an ok-only exchange and therefore misses this
defect. Parent approves a bounded causal red/green envelope fix and real-client
fixture, with only strictly checked host-PID-to-container-PID1 credential
adaptation. At worker release this source tranche is not started. Root error
`670` equals the receiver PID, but no actual traceback survives; dead-peer
validation after client refusal is inference, not the primary recorded error.

MrBoom reaches title/menu/resumed play and original launcher0, but fails its
unchanged two-second default-context observation and retained logger policy.
The first-helper and helper-return metadata snapshots each inspect9FDs of the
SAME pinned live daemon without a readable helper-device match. The final sample
is partial after source disappearance. This is not all-time subscription proof.
Actual retained stock `hotkeygen` source creates the helper, waits100ms, emits
the key, holds300ms and releases. Its daemon SIGHUP handler updates context and
sets`require_reconfig`; the outer loop performs reload before`poll(1000)`.
Device admission requires mapped EV_KEY capabilities, not a keyboard udev-class
predicate. The broker already discovers an owned source and requests pinned
SIGHUP on its normal loop. Actual signal delivery/poll/rescan ordering is not
retained, so subscription timing remains an unproved explanation. No timing
repair, artificial wakeup, changed helper, suppressed logger or stock patch.

This Xenia run consumes the original selected record but never admits a Canary
actor. Its bounded private launcher output ends at stock
`winetricks -q vcrun2022`; the owner-before snapshot retains launcher and two
winetricks descendants plus one running leaf of unknown command. Both fixed
redistributable cache files exist. Stock `wine.py` starts that subprocess with
private stdout/stderr pipes and logs their bytes only after`communicate()`
returns. Stock winetricks can initialize the prefix before its vcrun installer;
the retained operands do not establish which internal command is running.
There are no default Xenia log bytes because the fixed path is missing, and no
guest/API/input/cold acceptance follows. Missing pre-guest log is not a new
explanation for the earlier22eee live-Canary black window. A future separately
admitted discriminator must join the already-owned setup leaf's actual identity
and bounded existing installer-stage operands; an unchanged timed retry or
guessed dependency/network/guest incompatibility is not evidence.

Actual result and per-case receipt locations,
independent closure
and private causal resume handoff
preserve the remaining failed and not-run boundaries.

### Ticket10: real legacy consumer regression and next discriminators,2026-11-29 21:35UTC

**Protocol method and result.** Removing the fixture's permissive request
replacement reproduces the actual `Native input-service request refused:
missing result` before phase0. This is the existing credentialed
Broker/LegacyDiagnosticOwner/TransportDiagnostic/ConsumerDiagnostic flow with
real application children, process pins and Unix packets, not an echo test.
The sole production edit adds the already-admitted request command to successful
legacy replies. Failed replies remain exactly `ok`/`error`; command admission,
binding, lease, authorization, timing and cleanup are unchanged. Production44
does not enter this Broker.

The fixture retains both production request functions. Its only credential
translation first obtains real kernel SO_PEERCRED, requires the expected pinned
Broker PID and UID0, and revalidates that process before mapping its host PID to
container PID1. Wrong PID, wrong UID and stale-pin controls refuse. Four
wire-corruption controls alter the actual successful Broker reply only after
real preparation. Missing/wrong command, refusal and malformed reply cannot
start a diagnostic phase.

The first coherent command passes99 controls and fails10. The full successful
eight-phase flow and four corruption controls already pass in that command.
One failure exposes the real consumer's error prefix, formerly stripped by
the bypass. Nine new wire controls fail before server readiness under direct
file-path child invocation. Module-qualified dispatch fixes their import
context; the original server exception was not retained. The affected13
controls then pass, and four strengthened failed-envelope controls pass.
Six-file Ruff, unchanged-format check and strict mypy pass. This is not a joint
full-suite/coverage/hook result.

Actual stockPython3.12.8 separately passes nine real process/socket
authentication/parser controls with observed4GiB memory, zero swap,2CPU and
512PID kernel limits. These use changed source beneath `/fixture`, no pytest
or host environment in the image. Their literal wire server is deliberately
separate from the real Broker regression; this smoke is not installed-image,
device or native acceptance. Independent closure preserves all45 full local
images and11volumes. Four container records agree after only Mounts-array
sorting; the original raw inequality remains. The owned container, server
children and socket are absent. Commands, red, failures, review and stock
closure
retain exact scopes. No image rebuild, stream/native invocation or remote
mutation occurs.

**MrBoom source discriminator.** The retained stock hotkeygen source's
`get_mapping(None)` for the send helper is not necessarily the daemon's
`get_mapping(input_device)`: an exact per-device user mapping takes precedence
over its system mapping, otherwise system/user defaults merge. Admission
intersects mapping codes with actual EV_KEY capabilities. Thus unchanged file
defaults alone cannot prove helper admission or the daemon's live context.
See decoded source lines158-216,259-280,400-430,456-515 in the retained
`/usr/bin/hotkeygen` source.

The source timing hypothesis now has a specific interpreter mechanism.
[CPython3.12.8 `select_poll_poll_impl`,620-704](https://github.com/python/cpython/blob/v3.12.8/Modules/selectmodule.c#L620-L704)
handles EINTR by running signal handlers, recomputing the remaining deadline,
then retrying the same poll when the handler returns normally. Setting the
stock reconfiguration flag therefore need not return to hotkeygen's outer
reload loop immediately. This is upstream version-matched source, not direct
binary/patch verification or the failed run's actual scheduling trace.
[pyudev0.24.3 enumeration](https://github.com/pyudev/pyudev/blob/v0.24.3/src/pyudev/core.py)
adds only requested filters and delegates iteration to
`udev_enumerate_scan_devices`; it does not implicitly call its
`match_is_initialized` method. Its
[monitor](https://github.com/pyudev/pyudev/blob/v0.24.3/src/pyudev/monitor.py)
defaults to udev events, starts nonblocking receiving and supplies an independent
add-event route. Neither source proves that this helper was enumerated, opened
or rejected during its actual short lifetime.

The next bounded source batch is the packaged libudev version's enumeration/
initialization and udev-event behavior, plus the helper's exact observed
name/vendor/product, EV_KEY menu code and selected per-device/default mapping
operands if retained. No directory sweep or unrelated mapping dump. Missing
live operands remain unknown. Before another native effect, approve a passive
mechanism capable of joining only the existing broker/daemon/helper pins:
broker acquisition and normal SIGHUP send, actual delivery and poll restart/
return, exact-node enumeration/open, helper keydown/up and broker unlink.
Cap any chronology at256 reduced records within the existing two-second
challenge, retaining the existing three256-FD/4096-byte reader samples rather
than adding an event consumer. Availability of a suitable non-stopping observer
is not established. No ptrace pause, injected signal, wake, reload, helper
change or longer wait is approved.

A rescan only after unlink supports delayed rescan/lifetime ordering; an open
during visibility with empty mapping/capability intersection supports mapping
rejection. An admitted/read helper with qualifying events but no final SPACE
moves the question to live context/dispatch. Two negative FD samples still
cannot rule out a shorter subscription. The actual ecafd zero-events/default
failure and separate logger rejection remain failed, with no logger-policy
change.

**Xenia source discriminator.** This ecafd run remains pre-Canary, distinct
from22eee's live-Canary black window. The retained stock
`winetricks`
can run early Wine and shell filters before a verb, then verify existing cache
checksums before x86 extraction/install followed by x64 extraction/install.
Relevant windows are2633-2720,2962-2969,3073-3093,4359-4390 and13036-13114.
An unknown running leaf could therefore be an early Wine, checksum/filter,
download, extraction or installer actor; cache existence and stateR/wchan0 do
not select among them. Stock `wine.py:79-85` drains private child pipes through
`communicate()` before logging their bytes. Silence does not establish an
undrained pipe or a network/dependency/guest incompatibility.

These primary copies were extracted from6e47, not newly fromecafd. Their
extraction receipt is not an ecafd file-equality measurement. The next proposed
source change, requiring coordinator approval, stays in existing
`xenia_bootstrap._operands/snapshot` and the same ten-second pre-stop capture
child. Retain executable readlink and ordered NUL-delimited argv for only a
unique already-admitted setup leaf, within4096bytes, privately0600. Public
summaries retain numeric identity and honest source-matched stage labels only.
Keep original launcher/ancestor/leaf pid/start/parent, all UIDs, namespace,
pidfd and executable identities bracketed; ambiguity/overflow/exit is partial,
not a fallback finder. Preserve fd0/1/2 metadata. A regular fd0 matching one
of the two fixed cache inodes can identify a checksum operand without reading
pipe contents.

Fixed metadata candidates derived from that source, under only the already-owned
xbox360 prefix, are `vcrun2022.done`,
`windows/temp/_vcrun2022/win32/a10`,
`windows/temp/_vcrun2022/win64/a11`,
`windows/syswow64/msvcp140.dll`, `windows/system32/msvcp140.dll` and
`windows/syswow64/vcruntime140.dll`. Use pinned nofollow components, not a search.
Temporary files are cleared before/after a verb; absence cannot exclude a
completed stage, and preexisting DLLs need a baseline before attribution.
The source specifies no fixed vcrun installer log. Its randomized
`early_wine.err.txt` is eligible only if an already-owned leaf directly supplies
that open regular-file identity; do not guess or sweep temporary paths.

Historical leaf2225's actual command and randomized early-output path were
discarded and cannot be reconstructed from its inode/tokens/cache metadata.
A later admitted observation describes a new run, not recovered old facts.
Missing default Xenia log before guest admission remains an absence observation,
not a diagnosis of this setup failure or the older black window. No new
bootstrap diagnostics, native attempt, build or behavior fix is implemented
by this research batch.

### Ticket10: exact setup leaf and matched eudev monitor evidence,2026-11-29 22:23UTC

**Source binding before diagnosis.** An owned, device-free, network-none fixture
reads actual ecafd stock files directly in bounded chunks. Its hotkeygen,
`configgen/utils/wine.py`, `xeniaGenerator.py` and winetricks match the retained
6e47 primary copies byte for byte. The retained configgen hotkey utility also
matches. This closes the earlier source-copy attribution gap, not the actual
failed leaf's missing command. No project/source/report/archive hash is added.
Fixed-source findings
retain all five comparisons and their paths.

Actual `/sbin/udevd` contains the eudev3.2.14 package token; `udevadm --version`
returns251 and `/lib/libudev.so.1.6.3` is present. The actual upstream revision's
[Buildroot gitlink](https://api.github.com/repos/batocera-linux/batocera.linux/contents/buildroot?ref=155c2d8d304cbb53db52e9479dcf683392821d5c)
selects2ef23189ecd626c334e071230e5cbe102b8c41f5, whose
[eudev recipe](https://github.com/batocera-linux/buildroot/blob/2ef23189ecd626c334e071230e5cbe102b8c41f5/package/eudev/eudev.mk#L7-L19)
selects3.2.14. This binds the package/version, not identical library instructions
or an exhaustive absence of external patches.
Matched primary URL/excerpts and recipe binding
were retained before the metadata extension.

**A simpler MrBoom discriminator than tracing.** Matched
[eudev monitor construction](https://github.com/eudev-project/eudev/blob/v3.2.14/src/libudev/libudev-monitor.c#L166-L223)
chooses no multicast group when `access(UDEV_ROOT_RUN "/udev/control", F_OK)`
fails; otherwise the udev source chooses group2. Successful creation/start of
the monitor FD therefore does not prove subscription. An owned local fixture
exercises actual ecafd pyudev under stockPython3.12.8/UID1000: absent control
produces protocol15/group0; a fixed owned UNIX control socket produces group2.
Creating that socket later does not resubscribe the old group0 monitor. Removing
it later does not unsubscribe the old group2 monitor; a new constructor returns
to group0. Kernel socket names and matching inode rows agree. No udev daemon,
event send/receive, input device or native session is used.
Five actual observations
prove library behavior, not the failed native daemon's construction-time path.

Matched enumeration
[construction](https://github.com/eudev-project/eudev/blob/v3.2.14/src/libudev/libudev-enumerate.c#L85-L104),
[explicit initialized filter](https://github.com/eudev-project/eudev/blob/v3.2.14/src/libudev/libudev-enumerate.c#L510-L544)
and [conditional scan check](https://github.com/eudev-project/eudev/blob/v3.2.14/src/libudev/libudev-enumerate.c#L689-L717)
support the earlier conclusion: subsystem-only enumeration does not implicitly
request initialized-only filtering. This does not establish whether the actual
short-lived helper was enumerated or opened.

The retained native helper name is `virtual keyboard`. Installed evdev source
defaults vendor/product to1/1, giving source-derived
`virtual_keyboard-01-01.mapping`; those IDs are not historical EVIOCGID facts.
The stock image default mapping uses KEY_MENU139 for menu input, distinct from
the final daemon's expected SPACE57 output. A per-device user mapping wins over
the system mapping; otherwise system/user defaults merge. Stock-fixture missing
user files say nothing about the discarded failed native userdata. The CPython
EINTR retry/outer-poll versus100ms setup/300ms hold ordering remains a
source-supported hypothesis, not a measured native schedule.

The approved source extension stays inside the existing three snapshots and
two-second challenge. The existing256-FD scan supplies owned socket inodes.
Two4096byte-capped pinned-netns table reads must agree on one owned protocol15
socket/groups, with unchanged FD, pid/start/pidfd, helper node and net/mount
namespace identities. Zero/multiple matches, change or overflow remain unknown;
unrelated rows are never exported. Fixed control metadata is current-only.
Only the admitted helper's fixed sysfs name, vendor/product, EV_KEY, KEY_MENU
and exact event-device identity are read; no additional `/dev/input` FD opens.
Only exact selected per-device/default mapping files are read, component
nofollow and bounded, retaining KEY_MENU presence/menu/other/absent, not private
action strings or raw dumps. The intentional `/userdata` alias initially
produces a real refusal; three causal reds lead to the already-admitted
`/home/retro/userdata` anchor, not a symlink-following exception. Unknown fields
do not invent the daemon's in-memory mapping.

**Xenia remains an unidentified setup failure.** The same existing ten-second
pre-stop child now retains only one unique admitted leaf below winetricks:
ordered NUL argv plus executable readlink,4096bytes combined, in private0600
`xenia-failure-setup-leaf-private.json` through the existing collection allowlist.
Original root/ancestry/leaf pid/start/parent/all-UID/pidfd/executable and namespace
identities bracket the read; tree churn or operand changes refuse retention.
Existing stdio numeric metadata can join regular fd0 to an already-fixed cache
inode without reading its content. Public raw-retention fields are truthful.
No environment, registry, pipes, per-tree raw argv, stage classifier or six
speculative stage-path probes are added.

Known tree observations remain independent from private leaf applicability.
Zero/multiple eligible leaves and a publication collision keep a complete
unchanged tree useful, while aggregate/leaf status stays partial/unknown.
Actual identity/tree changes still mark it partial. Real same-PID/start/UID/
executable exec with changed argv refuses retention; descendant exit,
permission, overflow, real symlink/collision and fixed-cache controls also
preserve the independent log where the original root remains valid.

**Verification and limits.** Original REDs and intermediate failures remain.
The monitor/tree tranche records6failed/2passed before implementation, then
4failed/66passed because the real host netlink table exceeds4096bytes. The bound
is not raised: host consumer fixtures use bounded rows derived from actual
owned kernel sockets, while stock network-none smoke reads actual proc tables.
A real group-membership change has its own RED before the second bracket read.
The coherent focused command passes82 in10.28seconds; fixture-only ownership
refinement passes its seven affected controls. The canonical-userdata correction
then passes all13 affected filesystem/privacy/refusal controls. Strict mypy and
affected Ruff/format commands settle their recorded diagnostics. No joint
109-case replay, full suite, coverage, hooks or LSP run is claimed.

Actual stockPython3.12.8/UID1000 passes seven real-proc netlink controls,
13 fixed helper/mapping controls and ten private-leaf controls, including the
same-pin exec. Only the13 mapping controls repeat after the canonical anchor
correction; all pass with the intentional alias present. These are changed-source
fixtures under `/fixture`, not installed-image or native qualification.
Coherent stock smoke
and affected canonical smoke
retain that distinction. All fixtures use actual4GiB/zero-swap/2CPU/512PID
kernel limits, fixed ownership labels and network none.

All four owned containers, children and sockets are closed. Independent complete
local comparisons preserve45 unique image records, four container records after
only Mounts-array sorting and all11 volume records, including ecafd and LOCAL22eee.
The47 image-list rows include alias multiplicity, not47 unique images.
Final full protection
extends the earlier batch closure; earlier raw Mounts inequalities remain false.
No fresh remote full-state or archive-byte comparison is claimed.

A read-only availability survey checks only fixed remote tracepoint metadata,
BTF presence and system-profile tool paths. Sched/signal/poll/open/close/pidfd/
unlink tracepoint formats are readable; `input/input_event` is absent, and
perf/bpftrace/bpftool are absent at those fixed paths only. No tracing flag,
instance, attach/install, trace stream or service changes. Existing exact-owner
passive Docker console/events seams do not expose Python handler/rescan/mapping
chronology. A complete non-stopping chronology method is still unestablished.

Resume with parent source/evidence review before any expensive effect. A later
separately admitted normal image can supply these exact original-owner operands,
not an unchanged ecafd retry or special logging-only image. Group0 can establish
no udev multicast subscription at that sample, not why/when construction chose
it; group2 alone cannot establish delivery or opening. Consume actual helper/
mapping/leaf data before selecting any further observation. Ecafd's current
pre-Canary failure remains distinct from22eee's live-Canary readiness failure.
The guest-input observer starts only after a live pinned guest and warm
readiness; a pre-bootstrap observer deadlock is not supported by that order.
Original native failures, logger rejection, corrected43/affected44 image gates
and separate physical/operator acceptance all remain open.

### Ticket10: existing Wolf regular control marker,2026-11-29 22:38UTC

The absent-versus-socket constructor fixture omits an important existing operand.
Wolf creates an empty regular root-owned0777 `/run/udev/control` marker. The
legacy startup does not start the native private udev service, but matched
eudev uses `access(F_OK)`, not socket communication, at monitor construction.
The controlled actual stockPython3.12.8/UID1000 countercase selects protocol15/
group2 with that exact regular marker shape. The original absent0/socket2 and
later-path-change observations still hold. Marker metadata is independently
checked before privilege drop; owned path identities, monitor objects and
container close afterward. No udev service, event traffic, input reader or
product/stock change is introduced.

Actual constructor result
and independent owned closure
establish library behavior only. Missing a real daemon therefore cannot establish
group0 on the failed native run. Its construction-time path and actual historical
group remain unknown. The reviewed metadata extension can supply current control
and group facts in the next ordinary image; it still cannot reconstruct earlier
in-memory mapping or signal/poll chronology. No private service or retry follows
from this countercase.

### Ticket10: ordinary corrected43 installed checkpoint,2026-11-29 23:01UTC

The ordinary generic43.1 image `a69dc438`, build
`88cea28794024a86a5474a1948d7d4d0`, now contains the reviewed protocol,
private-leaf and fixed hotkey metadata changes. Actual installed stockPython3.12.8
production imports/resources/check-runtime, bounded current/staged/installed
continuity, complete stock/SHARE preservation, fresh/repeated state with nine
refusals, real private-X11 Wine fresh/warm/cold/incomplete-prefix behavior and
four installed capture/cache controls pass.

The first new-metadata method has a retained fixture error: executable-retention
metadata is nested under `setup_leaf`, not repeated at the snapshot top level.
Its raw failure remains; all protection/cleanup fields pass. Only the unfinished
controls resume after the fixture-only correction. Seven actual installed
capture-failure child-CLI cases, ten private-leaf cases, seven real-proc netlink
cases,13 fixed-helper/mapping cases and one absent-control case pass. Production
modules are installed, not overlaid; inert owned process/socket/file fixtures
and explicit race/path substitutions do not prove actual native helper
construction, stock mapping selection, guest error cause or physical input.

Coherent installed receipt
links the preserved failure and independently closed38-control supplement.
The earlier source-only smoke remains source-only evidence. No new-image native
case has run. In particular the regular-marker result does not classify the
historical failed group's value. Parent review and a separate remote checkpoint
are required before exact-image transfer/native effects. Current remote ecafd
nonuse and complete local recovery are known, but actual remote space is below
the exact new stream requirement; no retirement or stream is performed.

### Ticket10: actual a69dc four-case checkpoint,2026-11-29 23:15UTC

Fresh complete privileged nonuse/reference/capacity checks admit only the exact
untagged REMOTEecafd retirement, nonforce/no-prune; FULL LOCALecafd and the
current a69dc TAR remain. Independent retirement closure passes22 predicates.
One unchanged900-second/32GiB save/gzip/load stream then transfers18,188,463,616
raw and9,978,489,292compressed bytes in431.31seconds, all three stages0.
Full remote Id/Config/orderedRootFS and build88cea agree, with15-field independent
protection closure. These are new a69dc receipts, not relabeled ecafd evidence.
Arrival
andclosure.

Maintained ordinary720p60 resident reuse runs only frontend, receivers, MrBoom
and the exact original-selected Xenia, serially. Each actual Docker/kernel
envelope is checked before lease after normal preparation:4CPU/4GiB/no extra
swap/512PIDs/bridge/privateIPC and unchanged capabilities. Frontend passes.
All four independent case cleanups pass, with final13 remote and nine local
protection predicates true; no unchanged seven-variant rerun or full gate follows.
Actual result.

All five ordinary receiver scenarios pass. The repaired ordinary reply now
reaches `normal-native-initial`: actual shortcut MENU139 press/release is
present, final events are empty, and both pending queues are empty. The actual
root refuses `Transport stock events or exact held state differ`; the consumer
retains that same refusal, returns0 without forced kill and closes with no
cleanup errors. Seven later phases are not-run. No secondary cleanup traceback
is observed; the held-state operand is not retained before this guard.

MrBoom's retained title, Quick Menu and resumed game surfaces were reviewed;
they are not physical gameplay proof and do not rewrite raw visual acceptance.
Original emulator/window exit and stock launcher0 are observed without forced
teardown. The unchanged two-second default challenge still gets no SPACE57 pair.
Two complete nine-FD samples bind SAME daemon662/start163871125 to protocol15,
group2, stable socket153801264 and the regular root-owned0777 control marker.
The actual helper is an eligible virtual keyboard, vendor/product1/1,
EV_KEY/KEY_MENU, with system KEY_MENU-to-menu default selected and no selected
user/device override. Neither sample sees a readable helper FD; the deadline
sample is partial because its node has gone. These facts exclude a current
group0 or sampled mapping-ineligibility explanation, not all-time subscription
absence, earlier in-memory mapping, monitor delivery or signal/poll chronology.
The separate stock SysLogHandler missing-endpoint tracebacks remain failures,
not an established cause of missing input.

Xenia consumes exactly the required original selection but is before Canary.
The unique stable owned winetricks leaf now identifies the quiet x64 Visual C++
redistributable installer. Its ancestry, executable, argv, all UIDs, namespaces
and pidfd are bracketed; raw evidence remains a regular owner-only0600 file.
Its fd0 is character, fd1/2 are pipes and current wait channel is `pipe_read`;
this does not prove stdin deadlock or a particular internal Wine wait. Both
cache files exist, but no selected Canary actor/window, first-use operation,
core/disc/render or default Xenia log is observed. This is distinct from22eee's
live selected Canary and successful first-use helper followed by black guest
canvas/readiness failure.

Direct retained22eee/current source comparison finds identical Xenia install,
wrapper/process, session environment/process, runtime and legacy display setup.
Every existing EmulatorProbe function is unchanged except MrBoom's default
challenge; new functions there only sample MrBoom metadata. The complete
requested Xenia Docker options differ only in owner label, not command,
environment, stdio flags or working directory. Catalog filename and
post-failure metadata changes do not establish a pre-installer cause.
Transient full native environment, cache/download chronology and the installer's
internal wait remain unknown; do not infer guest incompatibility or a changed
launch/prefix/stdio regression.
Bounded actual/source findings.

### Ticket10: legacy publication gap and stopped private controls,2026-11-29 23:37UTC

The concrete shared-source finding is narrower than another metadata proposal.
`Source.acquire` creates nodes/readers for admitted evmapy and stock `--send`
sources, but only final or exact suite-pad sources receive an owned udev
database record and fake-udev add. The legacy Broker then sends SIGHUP.
Matched stock hotkeygen instead subscribes to processed `udev` group2/input
events; its SIGHUP handler defers device enumeration until the next outer loop,
whose poll is1000ms. The unchanged helper initializes for100ms and holds300ms.
Thus these sources lack the event-driven add route and rely on deferred rescan.
This is a demonstrated route-contract gap consistent with the actual failures,
not proof of their precise historical scheduling or that publication alone
will resolve them.

[Matched pyudev monitor](https://raw.githubusercontent.com/pyudev/pyudev/v0.24.3/src/pyudev/monitor.py)
defaults to processed udev; its fresh
[enumerator](https://raw.githubusercontent.com/pyudev/pyudev/v0.24.3/src/pyudev/core.py)
adds only the requested subsystem filter. Version-matched
[eudev receive/filter](https://raw.githubusercontent.com/eudev-project/eudev/v3.2.14/src/libudev/libudev-monitor.c)
requires the proper group/header/subsystem and root sender credentials.
[Enumeration](https://raw.githubusercontent.com/eudev-project/eudev/v3.2.14/src/libudev/libudev-enumerate.c)
does not implicitly require initialized-only records. Missing metadata is
therefore not itself proof that a timely rescan could not work. Host kernel
group1 traffic is not the private bridge-netns processed group2 add path.
Existing real private udev is not shown necessary by current group2.

Two explicitly private current-image publication controls stop before the
helper intervention, not at a negative notification result. The first raw
image method asserts a canonical `/userdata` link that normal root preparation
has not created. Parent admits one corrected setup using the exact installed
account/library-cache/StateInitializer. That preparation returns0 and passes
mapping/default/context preflight. The normal daemon creates its final source,
then exits1 before readiness; the existing compound capability-free identity
guard refuses. Per-field credentials and daemon stderr are not retained, so
identity versus liveness cause is unknown. No helper, helper add, two-second
challenge or extra reader runs in either attempt. Both raw failures remain.
Their independent remote11/local8 plus two owned-absence closures pass with no
cleanup errors. Parent stops this bespoke startup route: no third retry,
collector or acceptance inference.
First control,
corrected control
andfinal closure.

The proposed maintained fix opts into genuine keyboard-source publication at
the existing legacy Broker caller only. A single explicit Source policy is
needed because existing suite/session-owned flags describe provenance, not
this route. Keep final/suite-pad semantics and native44/native-gamepad callers
unchanged; use the already-owned reader's keyboard capability bits and stock
ID_INPUT_KEY corroboration, not names, release-number tests or a global setting.
Reuse Source.close's existing owned-record/remove-before-node/reader/creator
cleanup for revoke, original-child exit and constructor failures. Target actual
Source/OwnedRecord/UdevPublisher dispatch and Broker teardown behavior, including
opt-out, gamepad-only capabilities, wrong class, borrowed node and all failure
unwinds. No product patch or new image is made in this tranche.

For Xenia, the proposed next discriminator is one separately granted local,
device-free authenticated private-X11 dependency experiment on current a69dc:
actual installed `Runner('wine-proton','xbox360').install_wine_trick('vcrun2022')`,
not another native Xenia run. Reuse the existing successful prefix harness and
normal stock environment merge/stdio. Fresh cache files are not supplied by the
complete112729-entry stock inventory, and the old native cache bytes were not
retained; bridge egress for unchanged stock Microsoft downloads/fallback is a
required grant unless exact installer inputs are separately admitted. Preserve
bounded private original stdout/stderr and actual subprocess returncode:
stock wine.py discards that code and writes its done marker regardless.
A purpose-specific finite dependency deadline cannot change native40-second
readiness or become guest acceptance. No local install experiment runs here.
Exact route, focused tests, invocation/cache/network/limits/cleanup proposal.

Current a69dc remains LOCAL/REMOTE with its one current TAR; ecafd recovery is
LOCAL only. F/E/original43/stable51f and household state remain protected.
Final remote capacity is23,007,473,664bytes/90,855,066inodes, a historical
observation below the unchanged stream floor, not future admission. All owned
jobs/containers/case homes and passive collectors have closed. Parent review
precedes any maintained source fix or local Wine experiment; corrected43,
affected44, whole-matrix/full gates and separate operator acceptance remain open.

### Ticket10: complete legacy/native baseline before cutover,2026-11-29 23:51UTC

The committed `main` packager already sets the ordinary image entrypoint to
Python `input_transport.py -- entrypoint.sh`; the module's disposable-diagnostic
docstring does not make it absent from production. Actual retained remote full
Config for original published43 `762fb248…` and current `a69dc438…` has the same
entrypoint, frontend command, root user and working directory. The missing
helper-publication branch also already exists in main. It is not established
as a newly introduced regression.

- **Legacy43, main and current:** packaged outer supervisor/Broker and
  capability-free input worker → unchanged root `entrypoint.sh` preparation →
  privilege drop/`session.sh` → authenticated Xwayland/Openbox/private app bus →
  stock hotkeygen permanent daemon and unchanged stock contexts → original
  frontend/emulator. Wolf-created client keyboard/mouse/controllers use Wolf's
  target-app node/database/add route. Broker separately discovers descendant
  uinput creators, retains their descriptors, owns its exact synthetic nodes
  and final publication, and forwards final keyboard/pointer events through
  XTEST. Revocation releases transport-owned held state, metadata, nodes,
  readers and creator pins before the owned session is reaped.
- **Native44, current:** same packaged outer launcher explicitly bypasses
  legacy Broker/worker → root ordinary entrypoint → NativeSession owns private
  stock udev, system D-Bus/confined stock hotkeygen and final publication →
  LabWC/libinput plus parent Wayland keyboard/mouse forwarding →
  StockShortcutService, stock controller/hook/context lifecycle and original
  frontend/emulator. Native owns final-seat admission and paired source/service/
  compositor cleanup; it must not run the legacy XTEST worker.
- **Actual Wolf policy:** protected full-x8643 runner has no entrypoint override,
  only explicit `/dev/uinput`, private IPC/bridge,2GiB shared memory and
  NET_ADMIN/SYS_NICE/SYS_PTRACE. Do not confuse the unrelated older
  `batocera-gow` app's hostIPC/`/dev/input` policy with this baseline. Normal
  automatic per-app home/udev and installed fake-udev bindings remain present.
- **Diagnostics:** the four maintained cases use owned transient Wolf API
  apps/runners, not bespoke direct Docker. Receivers/emulator probes intentionally
  replace frontend Cmd, retaining image entrypoint/ordinary integration and
  actual mount/effective-resource guards. Only the two stopped publication
  experiments reconstructed input-only Docker startup; neither reached helper
  publication or a challenge. No physical forwarding pass follows.

Matched paths are main/current `host/image.py`, installed image Config,
`runtime/runtime.py` Session/entrypoint/run_hotkeys,
`runtime/input_transport_supervisor.py:650-677`, `input_worker.py`,
`labwc_session.py:765-887`, and `host/native_integration.py:1387-1452,1541-1563`.
[Wolf protocol](https://games-on-whales.github.io/wolf/stable/dev/fake-udev.html)
describes node-before-group2-add and paired removal; it is not a new installed
binary/source-equivalence measurement.
Compact side-by-side proof and limits.

Parent/user now authorize an explicit complete-runtime selection in the shared
codebase, not merely a display split: clearly owned legacy supervisor/session
and existing native owners, sharing neutral state/identity/node/publication
utilities. No duplicated product trees, global release environment or silent
native seat change. Partial legacy-only publication work is source-only:
focused checks report368passed/6failed, including one unmigrated required-policy
test call and five consumer-fixture selection keyword mismatches. No green,
stock-interpreter smoke, rebuilt-image or native fix is claimed. Complete the
coherent cutover/caller/tests before targeted checks; no build, stream, native
repeat or deferred Wine isolation runs before the next parent review.

### Ticket10: independent ec78 MrBoom reaches HOST protocol mismatch,2026-11-30 09:01UTC

**Question and method.** After complete closure of the failed receiver
checkpoint, parent separately authorizes one maintained MrBoom-only720p60
case on same ec78/build9a77/current HOST. This is independent required
coverage, not an eight-phase retry or acceptance bypass. Fresh ownership,
complete protected-state/API/Pulse/image/TAR/recovery/resource guards precede
resident reuse. HostPython3.14 uses4GiB max/2GiB high/swap0/CPU2; all seven
prelease observations verify actual Docker/kernel4GiB/equal MemorySwap/
CPU4/512PIDs/bridge/privateIPC/exact capabilities. No production source,
image, helper, observer, deadline, classification or service is changed.

**Actual observations.** The09:00:44–09:01:10 case takes26.094seconds.
Its runtime probe passes with no errors, but the maintained HOST case fails
`MrBoom actual display protocol differs from the selected route`.
Four independently viewed1280x720 captures show the stock title, two
RetroArch Quick Menu frames and resumed JOIN US player-selection view.
This establishes rendered title/menu/resume, not gameplay or physical input.
The original report remains failed with visual acceptance unreviewed;
separate frame review does not rewrite its acceptance.

The original selected emulator exits, its window disappears, and the
unchanged synchronous stock launcher exits autonomously0 in2.530445seconds,
without forced emulator teardown. Stock exit forwarding records the exact
press/release chord and neutral state. The default-context check uses its
original2.0-second deadline and observes the exact SPACE press/release in
0.653300seconds, no extras, helper0, same daemon/final identity and no final
retirement. The foreground's authenticated X11 window is1280x720;
producer/generated refresh agree at60. Complete62545-byte output yields
`gl_sdl` after original launcher exit, explicitly not a live GL-log claim.
The recognized stock evmapy syslog warning remains retained and unchanged.
The legacy route reports unchanged synchronous stock completion and no
native gameStop hook receipt; no v44 hook applicability is invented.

**Bounded causal finding.** Actual top-level `display_protocol` and
`transition.stock_launch_display.protocol` are `x11`, and the preceding
authenticated-window/GL reducer succeeds. However,
`native_device_consumption` has no `display_protocol` field.
`emulator_probe.native_consumption:4553-4624` serializes the legacy record
without that field. Only the native route's `record_native_final_route`
adds it at4637–4638. HOST `validate_mrboom_evidence:326-330` unconditionally
requires the nested field to equal the selected display. Thus missing data
is compared with `x11`; this failure is not observed accidental Wayland
routing. Later HOST predicates are not reached, so the runtime's successful
interaction/exit/default-input observations are not a whole-case pass.
No source fix, field fabrication, validator relaxation, experiment or
unchanged retry follows the finding.

**Closure and decision.** Maintained cleanup and independent container,
lobby, home and reservation absence pass. All13remote and9local protection/
health predicates pass; ec78 BOTH/current TAR, LOCAL5df3 and protected
F/E/original43/stable51f/official inputs/config/API/Wolf/Pulse/selected homes
remain. Native ownership is released. Parent reviews the actual producer/
consumer contract before authorizing any implementation or further effects.
The failed eight-phase proof and broader ticket10 gates remain mandatory.
Actual receipts and four-frame review
and finite causal projection
retain this failed case independently of the earlier serial checkpoint.

### Ticket10: source-only MrBoom route correction,2026-11-30 17:14UTC

The actual legacy producer records `display_protocol: x11` at top level and
authenticates that route through `transition.stock_launch_display`: the
original X11 window, inherited XAUTHORITY cookie, owner PID/start, geometry and
`gl_sdl` observation. It does not populate native consumption's protocol or a
LabWC final route. HOST now explicitly selects that legacy contract after the
existing authenticated display checks. Native selection still requires its
native consumption protocol; no missing-field fallback crosses the branches.
Case identity uses the same selected producer field.

The actual-shape legacy regression was RED at the old nested-field predicate;
native remained a passing control. New public negatives reject missing/wrong
top-level protocol, a legacy record carrying the native-only field, wrong or
unauthenticated launch display, and native records with only a top-level
fallback. These and maintained retained-review controls passed in the623-test
affected focused selection.

At17:14:45UTC the unmodified private MrBoom probe from
`legacy-shell-mrboom10-20261130` reduced through every remaining machine
predicate with four captures using the retained image-bound stock inventory.
No later predicate failed. The maintained public review with no supplied new
visual judgments correctly refused: `Native review requires successful
machine evidence and all judgments`. Its original machine report remains
`failed`; byte comparisons confirm both original report and probe unchanged.
No report was relabelled, no qualification was published and no native
transport was supplied. This reduction is diagnostic evidence, not a new
native/visual/physical acceptance.

Exact retained operands, results and source handoff
record the source-only boundary. Current ec78 remains unchanged; the new HOST
and terminal diagnostic bytes require parent review and an ordinary new image
before installed requalification. Existing failed aggregates and the complete
ticket10/emulator gates remain outstanding.

### Ticket10: legacy protocol review correction,2026-11-30 17:22UTC

Parent review removed the incidental requirement that legacy consumption
omit a nested `display_protocol` field. Legacy proof still requires the actual
top-level X11 observation and authenticated stock launch. Native proof still
requires its own nested observation, without a top-level fallback. The matching
absence assertion and mutation parameter are removed, without adding a new
producer-shape requirement. All140 MrBoom tests and two-file mypy pass.

The ordinary rebuild stops at fresh capacity admission,8,292,043,776bytes
below the unchanged110GB floor. No image or runtime effect occurred.
The first retained-reducer command failed on a nonexistent import before
evaluating operands; parent permission is required before retry. Existing
successful retained reduction is historical, not a new result.

Parent subsequently authorized the corrected retained-only import. The actual
operands pass with four captures; public review still refuses the failed
machine report. Both methods remain recorded in the
current handoff.
No original report or probe was rewritten.

### Ticket10: stock dependency isolation and executable-mount control,2026-11-30 18:56UTC

The original d7e3 device-free stock `Runner.install_wine_trick('vcrun2022')`
experiment failed. Its actual child and stock helper returned0 and the stock
helper wrote `.done`, but retained stderr reports executable mapping failures.
Final `wineserver -k` returned1, so neither the marker nor the helper result
qualifies installed native dependencies. The original report stays failed.
Independent root prefix actors, home, container, private bus/window manager,
Xvfb socket/authentication directory and authentication-bound actors are absent.
All19 independent protection/cleanup predicates pass separately.
Original result
and independent closure.

A separate no-Wine control used the same image, credentials, initializer and
owned `/home` tmpfs options. Actual resolved prefix mount flags are
`rw,nosuid,nodev,noexec,relatime`; an owned regular file's executable mapping
fails with EPERM. Probe/home/container cleanup and all19 independent protection
checks pass. This proves an actual mount-policy prerequisite, rather than
inferring noexec from Wine's diagnostic text.
Control operands and closure.

The next separately authorized discriminating experiment changes only the
owned `/home` tmpfs to explicit `exec`. Original stock argv/environment/stdio,
`communicate`, dependency URLs/checksums/policy and90/210/240/270-second bounds
stay unchanged. Observations must include actual mount flags and native DLL
files beyond marker/return0. It cannot qualify native Xenia, Windows input or
guest response. Unexpected failure requires causal investigation, not an
unchanged retry.

### Ticket10: explicit-exec causal result,2026-11-30 18:59UTC

The separately granted explicit-exec isolation still has overall exit2.
Preserve that failed aggregate. The original assertion requires
`wineserver -k` to return0, but the independent post-install prefix actor
inventory is already empty before `-k:1/-w:0`. All owned actors, prefix/home,
container, Xvfb socket and authentication state are absent afterward. All19
independent protection predicates pass. No retry or prefix repair occurred.

The dependency installation itself is now observed beyond a marker.
Unchanged stock `Runner.install_wine_trick('vcrun2022')` and its original
`communicate` child return0 in8.825seconds. Before installation, both x86 and
x64 `msvcp140.dll` and `vcruntime140.dll` have Wine builtin headers. Afterward,
the same regular owned paths contain valid x86/x64 PE files without builtin
or placeholder headers and with changed sizes. The x64 `vcruntime140_1.dll`
likewise changes. The actual home mount has no `noexec`, and statvfs agrees.
No DLL version/signature, Windows controller, Xenia render or guest-response
claim follows from those file observations.

The nested bounded stderr copy clips75222 bytes to65536. Stock Runner's
unchanged logger separately emits the complete original stderr into the
retained outer75480-byte stderr record, below its original1MiB guard.
That complete record has no `map_file_into_view`, `PROT_EXEC`,
`noexec filesystem` or `failed to map segment` occurrence. Other stock
Wine Bluetooth/version-info warnings remain visible, not suppressed.
Actual causal disposition
and complete-output analysis.

Wine's reported commit [server main](https://github.com/wine-mirror/wine/blob/b8fdff8e1f8/server/main.c)
implements `-k` as `exit(!kill_lock_owner(...))`; its
[lock implementation](https://github.com/wine-mirror/wine/blob/b8fdff8e1f8/server/request.c)
returns0 when the server directory is absent or the lock is not held.
Thus an already absent server can produce `-k:1`; `-w` exits0 after waiting.
This primary source supports the method-assertion explanation alongside the
actual empty pre-k actor inventory. It does not independently attest every
packaged patch or establish the cause of any earlier remote Xenia failure.
The experimental script remains unchanged and failed. Actual successful
dependency findings may supply a dependent input separately from its aggregate.

### Ticket10: seven current-d7 ordinary cases,2026-11-30 19:03UTC

All seven independently unrun ordinary43 cases pass on exact d7e3/buildbe7c
through maintained native preparation and Coordinator: NES/FCEUmm,
SNES/Snes9x, Mega Drive/GenesisPlusGX, Atari2600/Stella, DuckStation OpenGL,
independent DuckStation Vulkan and Xbox/xemu. Each retains complete machine
evidence and stock exit/cleanup, followed by independent whole-resource absence.
This does not transfer earlier images' results or qualify physical gameplay.
No correction-disabled DuckStation comparison is claimed.

Every original prelease Docker/kernel4GiB/equal-swap/CPU4/512-PID/bridge/
private-IPC/three-capability check passes. The existing input lease,
two-second input/three-second consumer/40-second render bounds remain.
Final13remote/nine-local protection and current-image/TAR predicates pass.
The bounded six-file licensed firmware view uses new regular root-owned0444
copies in a0555 private directory, mounted read-only. Original source metadata
and direct bytes remain unchanged. Fresh privileged process/mount/FD scanning
has no protected references or unknown visibility; fresh complete-container
mount guards permit only those exact copies and directory to be removed.
Actual results and independent closure
retain per-case reports, original captures, effective bounds and firmware
preparation/retirement. Full Xenia, affected44 and final shared gates remain
separate mandatory work.

### Ticket10: current-d7 Xenia phase accounting,2026-11-30 19:10UTC

The new current-d7 selected-Xenia native case fails. Its original selected
Wine process is live, parented to the stock launcher, and owns an active
authenticated non-dialog X11 window. The selected disc is not observed open
and rendered content remains false at the original40-second deadline.
First-use decline returns0 in0.942seconds. The actual selected frame has the
Xenia menubar and a black render area. The1466-byte stable selected Xenia log
contains config and warnings, not observed guest load. Windows input, guest
response, ordinary exit and cold relaunch are not reached. Forced diagnostic
teardown remains explicit; both independent13remote/nine-local closures pass.

Read-only remote `os.sysconf('SC_CLK_TCK')` returns100. Retained original
launcher start171014337 and selected-actor start171018090 therefore differ
by37.53seconds. Last readiness at1710183.32427644 observes that actor only
2.424276seconds after its start,39.954276seconds after launcher start.
Process tick precision is0.01seconds; these are process-lifetime intervals,
not invented exact lifecycle timer-entry receipts.

Source confirms combined phase accounting. Probe `launch:3566-3655` starts
the early stock-wrapper subprocess and returns after pipe/display setup,
not after Wine or generator preparation. `run_xenia:5665-5678` immediately
enters `EmulatorLifecycle.run`. `_wait_for_output:839-872` creates one
`now + startup40` deadline before the first observation can discover any
emulator. The early prefix guard and stock generator's copies, Vulkan query,
original `install_wine_trick('vcrun2022')` and actual guest loading all consume
that same interval. Stock Wine buffers dependency output until communicate
returns. Native retained output is clipped, so precise substage attribution
is not available. A live actor waiting in `pipe_read` does not prove a
particular Wine/SDL/graphics deadlock or that more rendering time would pass.

The reviewed question is phase ownership, not a larger timeout. A proposed
selected-Xenia-only finite preparation interval would end at the first
fully validated original actor pin; unchanged40-second render time would run
from that instant, including first-use observer time. Original overall180-second
host scenario, renewable lease and independent cleanup caps would remain.
Missing actors must expire in preparation; replacement, death or repeated pins
must never reset rendering time. Other emulator paths remain unchanged.
The proposal is not implemented or exercised pending parent causal review.
No actual guest pass, earlier remote cause or local-noexec attribution follows.
Exact operands/source/proposal.

### Ticket10: approved accounting correction,2026-11-30 19:32UTC

Parent reviews the actual tick/source proof and authorizes the bounded
diagnostic correction. Selected Xenia alone now has preparation60seconds
from fresh/cold phase entry, including launch work. Its first fully validated
original process pin is timestamped before backend identity and first-use
operations. That immutable instant starts the unchanged40-second render
deadline; callback completion, first readiness, recovery or another pin
cannot reset it. An already expired phase never starts another observation.
Missing/stale/future/nonfinite pin clocks and original actor loss/replacement/
death refuse. Existing other-emulator/default behavior and180-second outer,
independent cleanup, input and renewable lease limits remain unchanged.
Failure boundaries retain numeric phase/pin/deadline evidence separately
from successful output; no stock, prefix or generated-policy repair is added.

The causal regression first actually fails at the old absolute40.0 deadline
when the original actor appears37.5seconds into preparation and output
arrives45seconds after entry. Settled targeted local verification passes175
tests, including boundary expiry, first-use consumption, immutable actor/
pin receipts, fresh/cold evidence retention and actual owned child/pidfd/
production-clock readiness→input→exit seams. Selected Wine identity,
graphics and native input remain modeled at these local boundaries.
Original RED and final targeted commands/results.

An ordinary43 normal rebuild is dispatched with existing protected recovery,
exclusive-build,110GB/inode and4GiB/2CPU guards. No native result or affected44
qualification follows from local tests. New actual stock/default/installed,
current TAR, exact stream and fresh affected current-image cases are required.
Original d7 passed core/seven-case and failed Xenia records remain original;
there is no overlay, relabeling or unchanged replay. Exact preparation
subcause and eventual guest/render response still await actual new-image
observation. Both local Wine dependency-isolation aggregate reports remain
failed for their original recorded reasons.

### Actual corrected43 build and private Wine visibility,2026-11-30 19:52UTC

Corrected normal43 is actual `sha256:85f03a9958c12a86ece64b85cf319ee6464cb9f785c17d929869705ef6dbf3d4`,
build`0106cc8346a14cf091d4728be5321d08`. Normal build0, actual installed
stockPython3.12.8/default chain,84 current/staged and86 installed/staged
direct comparisons, repeated state and independent protections pass.
It is not an emulator pass. Actual build/installed records.

The separate headless real-Wine regression fixture fails after selected
stock help0 and catalog fresh/warm readiness, at an app-side proc-environment
read. A no-Wine control establishes that this kernel's setuid dumpability
reset is2, not0; its incorrect0 assertion remains a failed control. A second
same-PID ordinary-exec control passes: app UID/GID/groups1000 andNoNewPrivs1
are unchanged; dumpable2→1, proc-environment owner0→1000 and EACCES→readable.
These are actual Linux credential/exec effects, not a Wine/prefix diagnosis.
The [dumpable reset](https://man7.org/linux/man-pages/man2/PR_SET_DUMPABLE.2const.html),
[proc ownership](https://man7.org/linux/man-pages/man5/proc_pid.5.html) and
[ordinary exec reset](https://man7.org/linux/man-pages/man2/execve.2.html)
primary references explain this boundary.

The one authorized production-equivalent drop+exec fixture continuation
proves the same transition for app622, then **still fails** reading a
different actor626's environment. Historical626 state/start/pidfd/ownership
were not captured before successful bounded container cleanup. Its cause
and live/dead/Wine identity remain unknown; do not infer zombie status from
an unrelated control. All19 independent protection predicates pass for
every experiment. Cold and refusal stages remain unrun. No EACCES is
suppressed, no unknown actor skipped, no ptrace/capability granted, and no
production prefix/process guard changed.
Exact failed records and causal resume.

Parent explicitly prioritizes actual core mechanics: this separate fixture
is not a transfer/native85 prerequisite. Its missing-operand observation
continuation is authorized but not started, and its full regression work
remains mandatory later. After exact stream admission/closure, run actual
selected Xenia **first** before replaying core/seven cases. This changes
order, not final current-image acceptance, and does not inherit any old d7
qualification as an85 pass.

Source-only follow-up while transfer runs: maintained
`xenia_wrapper.WinebusReadiness._command`330–337 starts the actual stock Wine
command with inherited caller credentials and`start_new_session=True`;
it adds no in-process UID transition. The private guard's outer PID1 waits
only for its direct app child. Maintained`legacy_input`478–485 and
`session_process`155–164 have explicit bounded adopted-child reaping during
teardown. None of this classifies historical626. Also,
`xenia_process.prefix_processes`15–34 already catchesPermissionError in its
bounded proc enumeration; this existing production behavior was not changed
or copied to suppress the private fixture failure. Any future fixture fix
must establish the actual missing process lifetime/identity operands first.

### Ticket10: matched-content causal comparisons,2026-11-30 20:19UTC

Independent capture inspection finds three distinct private selections across
the original d7 timing failure, original85 HOST failure and fresh corrected-HOST85
PASS. Both85 drivers omitted reproduction. Maintained `Probe.select` calls
`select_media(eligible, secrets.randbelow)` when no replay record is present.
That explains independent selection; it does not establish deliberate media
substitution. The fresh PASS's own dark title-to-sign-in response is honest
additional-content evidence, not a matched-original causal comparison.

Existing `NativeSession.run` selects `config.case_selections[name]`, passes it
through the supported reproduction route and validates the mounted members.
No selector implementation change is required. Coordinator authorizes two
finite explicit replay targets: original85 HOST-failure content, then original
d7 timing-failure content. Actual retained selection equality is required for
each; no random retry loop or inference of all-title coverage is permitted.

The first pinned85 case passes machine evidence, fresh/cold Windows sampling,
ordinary exit/launcher0, owned absence and13remote/nine-local closures.
Its actual selection record equals the original85 record. Independent review
of its own four input captures observes white-background press START changing
to the Sign In UI in both sessions. This does not establish artwork correctness,
3D gameplay or physical-client delivery. The original HOST-failed85 report
remains failed. The second pinned timing-failure target is separately dispatched;
no result follows from its admission.

Private selection disposition,
actual first matched record
and first matched supported review
retain exact private operands without exporting licensed content or titles.

The second explicitly pinned timing-failure target settles FAILED on85. Its
actual selection equals the historical d7 entry. Actor2236 was validated before
first-use; the first-use operation then times out after10.011seconds, retaining
110bytes of complete successful disclaimer-decline JSON and637bytes stderr.
The failure capture shows Loading. Guest response, ordinary exit and cold
relaunch are not reached. Cleanup, owned absence and13remote/nine-local closure
pass. Actual failed result
does not establish whether the helper remained alive or another actor retained
an output writer.

`Probe._pin_emulator_descriptor` records `emulator_pinned_at` before first-use;
the lifecycle receives it only after observation returns. Missing lifecycle
pin fields when first-use raises are therefore missing evidence, not evidence
of no pin. The first-use C source prints success after the disclaimer vanishes,
then returns; printing is not observed process-group completion. Python's
[subprocess contract](https://docs.python.org/3.12/library/subprocess.html#subprocess.Popen.communicate)
and [actual stock3.12.8 implementation](https://github.com/python/cpython/blob/v3.12.8/Lib/subprocess.py)
show `communicate` draining registered output descriptors before its final
child wait. Thus neither a complete stdout JSON nor `TimeoutExpired` alone
distinguishes helper teardown from inherited open writers. One finite external
read-only helper/pidfd/pipe-holder observation is authorized; no unchanged
acceptance retry or timeout extension is justified.

Existing `emulator_lifecycle.PrivateOutput` owns a bounded background drain,
retains at most8MiB, offers a64KiB incomplete snapshot with explicit
EOF/failure/overflow/cancellation metadata, and closes within one second.
Its `read_complete` requires EOF. It is a possible existing mechanism only
after actual lifetime/pipe evidence identifies the failed contract; incomplete
output cannot itself become child-exit proof.

The single authorized exact-entry observational replay settles machinePASS.
It retains actual original-selection equality and all13remote/nine-local
closures. The external observer pins the helper at PID1693899/start171533179
under the exact original probe parent, sees its argv change from Wine loader
to the helper, and tracks the same process/pidfd and its output writer FDs.
The callback actually returns0 in1.051seconds with110stdout/zero stderr.
At the final observation the pidfd is ready, the actor is absent and no pipe
holders remain. No separate inherited writer is observed in this case.

Own six captures show title/Press START changing to Sign In in fresh and cold
sessions; supported review records that limited guest/UI response. This was
an observation, not an acceptance retry. The earlier exact-entry10-second
failure did not recur, its missing lifetime facts remain unavailable and its
cause remainsUNKNOWN. No runtime/image/bound change or demonstrated repair
follows. Coordinator permits independent affected44 build/requalification on
unchanged settled source, with the same external observation on its FIRST
Xenia attempt. Full-ticket acceptance still needs explicit risk disposition;
there is no further unchanged43 replay or silent waiver.

Actual helper/pipe disposition
and own supported observational capture review
remain separate from the retained historical failed result.

## Ticket10 public declaration cutover,2026-12-01 00:31UTC

The complete affected caller run finds a real remaining inventory defect:
`media_catalog.emulator_cases` already requires nine variants on both supported
selections, but `media_qualification.load_cases` and `tests/assets/media/cases.json`
still omit legacy MrBoom and call Canary optional. A new public legacy MrBoom
declaration control fails with no matching case. This is not release
inapplicability, a native execution result or a reason to narrow the matrix.

The declaration now requires shipped MrBoom and selected Wine Canary on both
profiles. Its strict backend-set validator derives the requirement from the
existing runtime inventory. Separate DuckStation renderer validation and every
media-agnostic declaration's unqualified status remain. Legacy MrBoom requires
autonomous synchronous launcher completion and live default-context proof;
native44 retains its independent gameStop hook, LabWC and parent-input evidence.
Generic Xenia and RPCS3 remain separate optional expanded declarations.

Two other observed failures are stale fixtures, not production fixes. The
missing-combined parent case formerly returned before independently required
held-source cleanup/resource receipts. It now withholds only the combined
observation after preserving those independent receipts. Missing resource or
cleanup evidence is still refused. The absent-final-report test no longer
requires extra leases and full scenario expiry after strict root-evidence
collection refuses. Its failed outcome, original bounded attribution, no extra
input authority, not-run receivers, private evidence and owned cleanup checks
remain.

The original complete nine-file run remains1,436passed/3failed/237.92seconds.
After the coherent repair, all nine complete files pass1,439 in234.53seconds.
The complete additional declaration and parent-input files pass117 in16.38seconds,
including missing MrBoom/Canary controls on both selections. Scoped Ruff and
format checks pass all eight changed Python files without formatter writes.
These are local hostPython3.14 results around their documented external models,
not a full suite, canonical coverage or native/client acceptance.
Actual logs, causal disposition, complete caller inventory and source freeze
retain exact paths and limits.

No native, Docker, build, retirement, transfer or protected production effect
occurs in this tranche. Coordinator full measurement and stable hooks precede
fresh concrete A/B admission. The earlier runtime publisher relocation still
requires final normal44/43 builds and affected installed/native qualification.
Both physical operator gates and the historical first-use risk remain unresolved.

## Ticket10 final44 pre-selection failure,2026-12-01

The actual final44 selected-Xenia attempt fails before launcher/Wine/input with
`MediaError`, not the historical43 first-use timeout. Its private-safe app report
has no `xenia_sessions`. HOST `selected_probe_evidence` then passed that absent
field (`NoneType`) through `_xenia_session_evidence` to strict `sequence`,
producing the secondary `Expected an array`. The private driver's subsequent
missing-selection lookup is another aftermath, not a source diagnosis.
Retained failed attempt and exact HOST traceback
preserve all original failures. The HOST-only retention correction preserves
failed missing/malformed session fields without inventing proof; successful
session retention and consumers remain strict.
[Maintained HOST source](../../../../../src/batocera_gow/host/native_integration.py)
and [collection/refusal controls](../../../../../tests/integration/local/test_xenia_host_review.py)
own this boundary; installed image bytes are unchanged.

Granted metadata-only observation finds the original member present, regular
and stable, with different device/inode but equal size/mtime/ctime. No ROM bytes,
Wine, emulator, input or lease is read/run. Exact current image/boot/config/
ordered RootFS and protected LOCAL/TAR observations pass. The original selection
is unchanged. A full Docker object versus a historical projected object is not
evidence of mutation; the first overbroad guard and lexical-symlink method
failures remain retained separately.
Actual named metadata/protection evidence.
This is not permission to refresh identity or substitute content implicitly.
The separately authorized installed-selector observation returns the exact fixed
`Recorded media identity changed` at installed `read_selection:831`, with only
device/inode different in the actual app bind context.
Actual selector-only diagnostic
has complete owned/protected closure and no ROM-byte/Wine/input actions.

The coordinator explicitly authorizes a new operational metadata epoch for that
same semantic entry/member set. Actual installed production capture derives the
current metadata, retaining the original opaque semantic reference; full JSON
equality differs only at member device/inode. Installed `read_selection` accepts
the separate new record, while original bytes/metadata and failed receipts remain
unchanged.
Actual positive epoch/allowed-delta proof.
No old ROM-byte snapshot exists, so this is not stronger byte-identity proof or
an original frozen-record pass. No packaged policy patch or unchanged native retry follows from this diagnostic.

HOST preservation controls pass in the normal invocation context. The first
scoped run's inherited0077 conflicts with fixture publication's existing exact
public-mode contract; it retains seven failures and a separate foreign/default
temporary-garbage cleanup warning. With normal0022 and owned0700 SHORT basetemp,
the same seven controls pass, then all1132 complete affected caller tests pass.
Actual pytest child Umask0022 is measured. No fixture, observer guard, timeout or
helper is changed; scoped static gates pass.
Invocation evidence and corrected complete callers.
At the final subprocess boundary, set0022 immediately before executing pytest;
private evidence directories/logs retain0700/0600 independently. Earlier full
suite/hook evidence is prior HOST source until parent revalidation.

## Ticket10 final44 operational-epoch Xenia,2026-12-01 04:03UTC

The separately granted changed-input case passes on exact final44f580/build2e989:
fresh/live-warm/same-prefix stopped-empty cold, two pinned original unforced
exits/launcher0/default reset, real Windows/SDL held/released observations and
mapped CUDA/NVIDIA Vulkan dependencies. Actual selection equals the admitted
NEW operational record; original stale-record failure/refusal remains unchanged.
Raw case and all-true independent closure
retain the evidence. The supported child review observes press START changing
to a sign-in/profile overlay in both sessions, not signed-in gameplay, physical
delivery or performance.

The normal producer first-use receipt is0/not timed out. The readonly passive
observer settles in131.578seconds with no pipe reads and zero helper pins, so
no actual helper lifetime is available or inferred. Its collectors close0.
Historical43 timeout/cause remains UNKNOWN; one new44 pass is not its repair.
The native route includes fresh/warm/cold, not deliberate bad-prefix/no-repair
refusal. That fixture, both display modes, full reduction/external gate, final43
and both physical acceptances remain required.

## Ticket10 final43 standalone visual limits,2026-12-01

The new43 ordinary matrix passes all seven machine cases, but its three
standalone captures show Sony BIOS screens for independent DuckStation
OpenGL/Vulkan and the Xbox green boot animation for xemu. They are not the
selected guest publisher frames seen in final44. Original captures and direct
viewing notes
retain that distinction. No supported xemu guest review is attempted.

The current xemu report separately proves the selected XDVDFS disc open through
the pinned actor, actual SDL3 suite-pad mapping/descriptor consumption, a live
non-dialog render window, original unforced exit and launcher0. It has no
`guest_response` observation. `standalone_output` combines disc-FD access with
the backend window; `rendered_content` rejects blank pixels and explicitly does
not identify gameplay or a title. [Maintained observation source](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py)
therefore does not turn a BIOS image into selected guest-content proof.

The [Ready contract](../spec.md#emulator-matrix-and-permanent-mrboom-test) requires
selected-content identity, actual rendering/input and original stock completion,
and distinguishes these from gameplay. Its explicit fresh/cold guest-response
requirement is attached to Xenia. Earlier legacy evidence already identifies PS
BIOS/Xbox boot rather than gameplay; that history does not grant a new waiver.

Coordinator resolves this against the existing selected-backend contract.
[`visual_cases`](../../../../../src/batocera_gow/host/native_matrix.py) selects
the legacy visual-case set for43; selected-guest xemu review applies only to
native44. The [review admission](../../../../../src/batocera_gow/host/native_integration.py)
explicitly rejects legacy xemu rather than accepting a BIOS-only guest claim.
The bounded selected-disc/BIOS-render/input/exit result therefore meets the
existing43 machine contract with its boot-only limit. No stronger guest review
is attempted, no new waiver or product/reducer change is needed, and44's
selected-guest requirement remains intact. Final43 integration must select the
actual43.1/generic/Xwayland-Openbox contract and require applicable MrBoom/Xenia
reviews. Physical43 gamepad gameplay remains a separate operator gate.

## Ticket10 final43 first-use observation,2026-12-01 09:23UTC

The first NEW43 selected-Xenia run passes fresh/live-warm/stopped-empty
same-prefix cold behavior in141.960seconds. Its actual selection equals the
admitted current operational record. Own before/action frames show Press START
changing to the sign-in/profile UI independently in both sessions; supported
review accepts that bounded response, not signed-in gameplay or physical input.
Original case and supported review
remain bound to6587/buildddb6, not the retired85.

The bounded passive observer now pins the actual Wine64 helper before argv
rewrite under the exact installed probe parent. The original subprocess returns0
in0.915019seconds with110 stdout bytes and empty stderr, without changing its
ten-second timeout. Seven retained pipe-holder samples show the helper's writers
and temporary writer descriptors in the same namespace's wineserver. The last
sample has a ready helper pidfd, absent numeric actor and no same-namespace pipe
holders. Exact identities, writer descriptors and limits
retain the original operands and197,102-byte bounded observation.

This demonstrates temporary Wine-server writer sharing in a successful current
operation. Samples are not continuous or all-host holder proof. It does not
establish a persistent writer after helper exit, reconstruct the historical
timeout's missing identities, or demonstrate a repair. The original43 ten-second
failure remains FAILED/cause UNKNOWN and still needs its explicit risk
disposition. No unchanged replay, extra pipe/input reader, timeout extension,
product change or helper substitution occurs.

## Findings

There is reusable maintained qualification code, but not complete v44 or Xbox360 coverage. The upgrade must include the seven existing native variants, frontend/five-receiver checks, emulator-specific local/packaged checks, new MrBoom case and explicit Xenia native acceptance. [DuckStation research](duckstation-upgrade-regression.md) owns the controlled OpenGL-workaround comparison. Neither a newer Batocera version nor upgraded Wolf establishes that an old emulator-specific defect is fixed.

## Dead ends and limits

Do not substitute the successful MrBoom title/menu smoke for the existing emulator matrix. Do not relabel historical43.1 passes as v44 proof, count xemu as Xenia, interpret a no-media skip as emulator acceptance, or remove a workaround merely because its original cause might have changed. The old runner's stock identity checks need deliberate release-aware adaptation, not suppression.

This inventory creates no permanent test code and runs no emulator. Product implementation still requires the specification lifecycle.

## Decision impact

The user has expanded the acceptance contract to include emulator regressions and the permanent MrBoom case. The subsequently accepted display-mode gate requires actual720p60/1080p60 checks plus fresh120-session numeric propagation; it does not narrow the emulator matrix or claim measured120-FPS delivery. Determine each workaround's need on the exact v44 image and selected official Wolf, preserving equivalent controls and renderer/input proof. Retain required behavior in the generic43.1 branch and requalify it after v44-v3.

## Follow-up questions

No additional user preference is needed before specification drafting. Remaining evidence work includes exact-image DuckStation comparisons, v44 Xenia/Winebus/native validation,1080p runtime qualification, media eligibility and semantic/physical input distinctions. Missing media or failed required cases must be resolved or explicitly deferred by the user before claiming the requested coverage. These are investigation/acceptance gates, not evidence that emulator qualification has already passed.
