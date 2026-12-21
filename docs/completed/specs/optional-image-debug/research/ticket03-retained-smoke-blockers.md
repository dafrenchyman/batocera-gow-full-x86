# Research: Ticket 03 packaged smoke blockers

## Question

Which refusals come from the debug policy, which are evidence defects, and what can move without relaxing the Ready contract or repeating the failed runs?

## Context and method

Read [ticket 03](../tickets/03-project-debug.md#progress), the [Ready spec](../spec.md), [mode proof mapping](runtime-proof-contracts.md), pinned stock sources, and the maintained producer and consumer code. Correlated the private 43.1 debug-off frontend resolution receipt, the two standalone v44 frontend runs, the stale v44 replay, and the later fresh v44 wrapper run. Recomputed the existing Pulse assessment per saved hop and decoded the original Windows observer payloads through the maintained parser. These inspections opened evidence records, not media or mount roots. They did not reconnect to Wolf or rerun a failed case.

## Evidence

### 43.1: producer metadata and RandR mode are different measurements

Legacy [startup](../../../../../src/batocera_gow/runtime/runtime.py#L615-L689) reads the Wolf producer's positive integer `GAMESCOPE_*` settings. It gives Xwayland actual pixel geometry with `-geometry`, authenticates the display, asks stock to select the output, and supplies producer nominal Hz to the timing default. It does not send a refresh argument to Xwayland. These observations do not establish playback cadence or the original RandR dot clock.

The failed case's exact build manifest and bridge binding select Xwayland
24.1.14 and libxcvt 0.1.3 from the [pinned Nix bridge][bridge-pin].
In the [24.1.14 release source][xwayland-source], `xwayland-screen.c` makes
both `-geometry` and `-fullscreen` set `use_fixed_size`, which selects
`xwl_screen_init_randr_fixed`. In `xwayland-output.c`, that function builds
the fixed output's modes via `xwl_randr_add_modes_fixed`, which feeds an
unconditional 60 Hz into `xwayland_cvt` for both the standard list and an
otherwise unlisted current size. It sets the matching-size mode on the
fixed CRTC. The distinct path that follows `wl_output.mode` would instead
feed the parent's refresh divided by 1000 into CVT; it is not the selected
fixed route. The fixed path has no input for Wolf's nominal rate.

The bridge's locally available [libxcvt 0.1.3][libxcvt-source] produced
74,500 kHz, horizontal total 1664 and vertical total 748 for the selected
1280×720@60 non-reduced, non-interlaced request. Its 250 kHz pixel-clock
quantization and modeline totals give `74,500,000 / (1664 × 748)` =
59.8551264912 Hz, which stock formats as `59.86`. The same fixed model at
1920×1080 gives 59.96. A library-only 1280×720@120 control gives 119.86,
but the selected Xwayland branch still requests 60 and cannot use that
120 model. These are local library results and a source-backed match to the
retained stock query, not live RandR totals, a parent `wl_output.mode`
receipt, or installed 1080p/120 behavior.

The [stock package recipe][stock-package] selects the Xorg query implementation for the Xorg configuration. Its [patched `xrandr`][stock-xrandr] reads the active output's RandR mode, formats the token `widthxheight.%.2f`, and marks the line for the current mode. In the [stock Xorg helper][stock-resolution], `currentMode` returns the first token on the starred line; `refreshRate` extracts the second and third dot-separated fields from that same token. `currentResolution` independently queries the active output geometry. Thus `1280x720.59.86` and `59.86` are mutually consistent stock observations of the same reported mode rate, not independent confirmation of Wolf's integer 60. The helper rounds in one `minTomaxResolution` preference for a current mode near 60, but not in any of these three queries. That local stock preference does not authorize a comparison band for this proof or supply a 120 Hz rule.

The 43.1 receipt shows schema 1 and the expected producer and image selection. It reached authenticated X11, with screen 0, root 897, and 1280×720 geometry both before and after the commands. The three exact `/usr/bin/batocera-resolution` calls returned zero with complete stdout/stderr EOF, no overflow and no read failure. `currentResolution` was `1280x720`. In the [collector and shared validator](../../../../../src/batocera_gow/runtime/resolution_contract.py#L590-L653), the outer `status` was internally set to `passed` at validation entry and later stored as `failed` with the original cause. The first compound guard rejected only its exact `Decimal('59.86') == 60` condition, a difference of 0.14 Hz. The later checks did not cause the refusal. Reading the retained operands shows the exact argv, completed statuses, return codes, field-to-original stdout equality and stream flags would meet those checks. The query child used the original remaining stage deadline, with its eight-second cap. The [host reducer](../../../../../src/batocera_gow/host/integration_results.py#L551-L567) checks the same contract against the expected recipe rather than admitting an arbitrary producer.

There is no legacy token parser in that validator. Its token guard is only truthiness plus integer screen/root and equality to original stdout. Consequently a nonempty malformed token or a syntactically valid token with the wrong dimensions or rate can pass that guard when the other operands and command receipt agree with themselves. Stock can have multiple starred results or fail to identify a primary; do not normalize either into one successful token. The owner should separately validate one stock-shaped token with positive dimensions/rate, cross-check those components against the original resolution/refresh answers and authenticated geometry, and reject malformed, multiline and inconsistent operands. That tightens proof without adopting a rate tolerance. It would not make this particular run pass.

The Ready [mode contract](../spec.md#shared-case-inventory-and-command-interface)
requires actual producer/output agreement, authenticated legacy X11 geometry
and stock-consumer facts. It specifies nominal translation for native44 raw
zero only. Neither it nor the [mode proof mapping](runtime-proof-contracts.md#resolution-acceptance-must-inspect-operations-and-real-state)
authorizes approximate equality, a legacy 59.86 alias, or replacing real
producer-120 proof with a 60 Hz X11 mode. [Ticket 12](../tickets/12-timing-resolution.md)
owns the proof and token guards. The [accepted exploration revision](../explore.md#legacy-431-producer-and-stock-display-timing)
requires two linked proofs: exact producer geometry and nominal rate, plus a
separate authenticated current fixed-size RandR modeline at the same geometry.
Cross-check the original stock query values against that modeline, and keep
MrBoom's actual generated timing tied to the producer. A 60 Hz CVT modeline
cannot prove producer 120. The approved spec still needs the corresponding
revision before changing shared acceptance or rerunning the legacy frontend.

### v44: individually healthy snapshots are not an admitted saved comparison

Both standalone `frontend/full` runs retain the real pre-input carousel and passed behavior, diagnostics and owned cleanup. There are 13 original health observations in each run. The last original exactly matches each report's health summary; every original revalidates through `require_service_health`. The Wolf container ID/start epoch, running status and Pulse socket presence are unchanged at every adjacent hop. The Pulse server and default route stay the same, as do the logical identities and indices of the persistent default and other pre-existing sink/monitor pairs. The three pre-existing raw routes include the default twice; the original multiplicity matters.

Comparing each original pair as the [saved validator](../../../../../src/batocera_gow/host/integration_report.py#L804-L865) does, the first refusal is hop 1→2, shared preflight to case preflight. In both debug modes `pactl info.client_index` and persistent sink latency already differ, with no owned endpoint present yet. All 12 hops fail the Pulse-specific assessment, independently of non-Pulse Wolf state. The changes are in these roles:

- At 2→3, the first startup sample adds a `module-null-sink`, the null sink and reciprocal monitor source it owns, the running application's configured route on that socket, and the corresponding required logical pair. The new sink exactly equals `virtual_sink_` plus the original owned lobby ID in each case. That matches [Wolf's lobby allocation][wolf-lobby], its [prefix][wolf-prefix] and [runner routing and deletion][wolf-runner], not a name-only guess. The existing [service collector](../../../../../src/batocera_gow/host/native_remote.py#L2376-L2417) derives the route only for a running inspected container whose configured socket reaches the selected server. The new pair is present in snapshots 3–11 and absent at the first post-withdrawal cleanup observation, hop 11→12. Both independent runs show the same lifecycle.
- At 5→6, the case sink changes IDLE to RUNNING and its module `usage_counter` goes from 1 to 2 in both runs. The debug-on run also shows that module's use count 2→3 at 9→10 and 3→2 at 10→11. Sink latency and the querying Pulse client's index vary throughout. Persistent sink/source index and their logical links do not renumber.

The live [runner](../../../../../src/batocera_gow/host/native_integration.py#L2024-L2056) requires each snapshot to be healthy and its Wolf ID/epoch stable. The saved reader additionally compares original adjacent observations; it uses the [audio comparator](../../../../../src/batocera_gow/host/audio_health.py#L375-L431) to normalize only endpoint indices and monitor links, keeping client metadata, latency, modules, route content and multiplicity. The [approved policy](../spec.md#pulse-endpoint-discovery-and-health) authorizes endpoint rekeying only. [Ticket 15](../tickets/15-pulse-preservation.md) explicitly preserves module/client/latency changes as differing content; [ticket 16](../tickets/16-saved-case-review.md) owns the saved admission. Even a fully proven owned lobby route does not make all changes a renumbering. Keep both visual judgments and original evidence pending. If a policy change is requested, define which observations and ownership/cleanup checkpoints count, which exact query-generated fields have no preservation meaning, and how to retain protection for unrelated routes, failed health and unknown changes. Do not skip live samples, compare only endpoints before/after, or waive the result.

### Media selection: stale requests and newly admitted records

The stale debug-off run's three guest `original_failure` objects named `media-selection`, `replay-selection-changed` and `members[0].inode`. No guest launched from those requests. The later missing `gameStop` is not the media refusal. The [strict guest reader](../../../../../src/batocera_gow/runtime/mounted_media.py#L783-L825) requires an owner-only regular record, safe path and single link. Its [consuming validation](../../../../../src/batocera_gow/runtime/mounted_media.py#L890-L941) resolves the original entry and rebuilds the exact ordered members, then compares path, device, inode, mtime, ctime and size, schema and identity. It never rerolls a saved request or refreshes its metadata.

The [host media CLI](../../../../../src/batocera_gow/host/media.py#L43-L53) has local `select --system psx|xbox360 --roms-view VIEW --record NEW_RECORD` and `reproduce --roms-view VIEW --record RECORD`. Both inspect the supplied view and use the retained 43.1 catalog; neither proves admission on Wolf or in a v44 app namespace. Do not run them as a remote substitute or during this read-only handoff. The maintained native workflow selects inside the actual image through [the dispatcher](../../../../../src/batocera_gow/runtime/integration.py#L82-L86) and [EmulatorProbe.select](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py#L2726-L2779); explicit selection is revalidated [before stock launch](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py#L4125-L4143).

With coordinator authorization, the deliberate first-selection command has **no** `--replay-from`, `--case-selection`, or `--reproduce-selection`. See [testing operations](../../../../../tests/README.md#full-release-selected-native-regression). The fresh v44 debug-off run already executed this choice. For a new profile/family without an admitted record, use only its needed selectors:

```sh
uv run --frozen --no-sync batocera-gow-native run \
  duckstation/opengl duckstation/vulkan xenia/canary \
  --target ssh --mode packaged --debug off \
  --image-profile "$IMAGE_PROFILE" --build-manifest "$BUILD_MANIFEST" \
  --env-file "$NATIVE_ENV_FILE" --ssh-target "$WOLF_SSH_TARGET" \
  --host-root "$WOLF_HOST_ROOT" --authorize-native \
  --native-authorized-target "$WOLF_SSH_TARGET" \
  --native-authorized-root "$WOLF_HOST_ROOT" \
  --output "$NEW_PRIVATE_EVIDENCE_ROOT" --invocation-seconds 2500
```

The guest `media.private_record` names the prepared `selection.json`. The host case's `evidence.files["selection.json"]` maps it to the owner-only leaf `<legacy-case>-selection.json` under the case's `artifact_directory`, scoped by its original report. The original actor's disc-open proof is `media_consumption.method = "original-actor-open-member-device-inode"` with PID/start association and `observed-selection.json`; it is distinct from `selection.json` and `*-requested-selection.json`. The [host reducer](../../../../../src/batocera_gow/host/native_integration.py#L6172-L6198) keeps the first renderer's prepared record as Vulkan's request. The [replay reader](../../../../../src/batocera_gow/host/native_replay.py#L44-L77) never credits a prepared file as prior consumption.

Read-only `load_replay` admitted the explicit fresh v44 aggregate run `d00af59f998f4a62ae973f52642b6323`. OpenGL's new `psx-duckstation-selection.json`, Vulkan's requested file and Vulkan's prepared file compare exactly equal as private records. Both are `saved-request-unobserved`. The Canary prepared record equals the independently emitted observed record and loads as `prior-consumption-recorded`. The original first-selection disposition is `additional-content`, not replay of the old stale run. No matching newly admitted 43.1 selection was found in the ticket's retained 43.1 run evidence. Local admission does not guarantee a later mount still has the same identities.

For a fresh matched pair, use that exact image, settings and authorized target/root, independent private output roots, and run the same selected cases once with `--debug off` and once with `--debug on`. Append `--replay-from "$ORIGINAL_FRESH_SESSION_REPORT"` to each. Alternatively append `--case-selection "duckstation/opengl=$PSX_RECORD" --case-selection "duckstation/vulkan=$PSX_RECORD" --case-selection "xenia/canary=$CANARY_RECORD"` instead, never together with `--replay-from`. Use just `xenia/canary` and its same saved origin for the next selected v44 pair; the DuckStation rows should not repeat until their separate pre-launch failure changes. The coordinator should use fresh owned evidence histories and retain original reports, independent stock exit, diagnostic completeness, and required visual judgments for each variant. The exact private input/report locators are furnished to the coordinator separately, not copied with private contents into this record.

### Fresh wrapper results: separate owner boundaries

Both DuckStation recipes admitted the fresh prepared media and then failed at `emulator-startup` with `PermissionError` errno 13 on `/proc/1/ns/pid`, before stock launch. The [app-side setup](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py#L4145-L4185) pins the reported root session role and calls [SourceLogScope](../../../../../src/batocera_gow/runtime/integration_logs.py#L219-L241); its namespace `samefile` check is the matching first access. The subsequent implementation also requires complete rooted `/proc/<pid>/task/*/children` coverage and later writable FD/rotation and ended writer proofs. Removing one `stat` or catching EACCES will not establish these. Missing `gameStop` is secondary because the launcher was not reached.

[Tickets 05](../tickets/05-shared-integration-runner.md) and [13](../tickets/13-duckstation-provider.md) own source-log coverage and the DuckStation caller respectively. The existing [foreground provider owner](../../../../../src/batocera_gow/host/renderer_provider_remote.py#L182-L324) already obtains read-only host-root visibility after binding the exact allocation owner, image, current container, private namespace/start/owned init pidfd and private evidence directory. It is an admissible ownership pattern, not a sufficient source-log collector unchanged: the provider waits for an actor receipt produced after launch. Before any new native run, 05/13 should move only the owned pre-launch and post-exit source-log observation to an existing authorized role with that visibility, and prove it with the app UID separated from root in a real local process/FD fixture. Require the original pre-creation baseline, exact writer pidfds/backing objects/rotations, complete adopted-child sample and unchanged post-settlement EOF, without unrelated UID scanning, new privileges, observation ACK delays, process hold or deadline changes. Existing phase cleanup and raw-source caps remain required. If the existing role cannot observe both boundaries, keep the case blocked; do not pass on a shorter check.

Canary reached genuine selected media access and both guest phases. The guest report and both sampled summaries say passed, but host validation and evidence still failed; owned cleanup passed. The original Windows observer JSONs retained 2732 and 2508 bytes, exact decoded, retained, observed and snapshot lengths, return code zero, true EOF and false error/truncation/cancellation flags. Each decoded result parses back to its original guest summary. The [producer](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py#L3991-L4035) uses `PrivateOutput.snapshot_original`, whose [state](../../../../../src/batocera_gow/runtime/emulator_lifecycle.py#L692-L712) has no live-sample `available` field. The old host condition checked that missing field. Also, the guest [Winebus guard](../../../../../src/batocera_gow/runtime/system_winebus.py#L214-L235) publishes its aggregate receipt on return, but the host selected-file request and remote allowlist omitted the three reached-stage names already in the [manifest](../../../../../src/batocera_gow/runtime/integration_cases.py#L202-L210). Their original bytes are not present in the settled host run. A direct host fix can admit the actual Windows completion operands and collect the exact three declared Winebus files in a new run, without changing the installed image, wrapper, guest predicates, deadlines or requiring a waiver. It cannot fill missing evidence retrospectively or turn the original failed run into a pass.

### Does DuckStation need to inspect PID 1?

No. The stock-launch wrapper is not the process doing this inspection. The
[probe's `launch`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py#L4196-L4259)
calls `_prepare_source_log_scope` while constructing launcher settings, before
`Popen` starts stock. The failing `samefile` follows the namespace link of
root-owned init from the dropped app UID. Linux
[documents the ptrace read-credential check](https://man7.org/linux/man-pages/man7/namespaces.7.html)
for dereferencing that link. Switching to a name, using a non-following stat,
or accepting EACCES would not prove the original namespace or make the later
task and FD reads available.

The test does need an **owned adoption boundary**. It must show that the
original launcher and emulator exited and that a helper did not keep writing
the log, including to a rotated file. The [adopted-writer regression](../../../../../tests/integration/local/test_runtime_evidence_recovery.py#L491-L547)
already uses a real orphan: the original writer has exited, its adopted child
can still write, and the old log bytes are not accepted as terminal output.
Neither the original pidfds, a file read at current EOF, nor an unchanged
inode across two samples alone closes that gap. The current live
[`task/*/children` walk](https://man7.org/linux/man-pages/man5/proc_tid_children.5.html)
is not an atomic inventory either: a child exit during a read can omit
another child. Moving the same walk to root fixes access, not that race.

Prefer keeping production init/adoption unchanged and binding the proof to
the **existing authorized host observer for the exact disposable container**.
Use the original allocation, container ID/start, private PID namespace,
role-specific pidfds and admitted log mount. The existing
[`provider-observe` command](../../../../../src/batocera_gow/host/renderer_provider_remote.py#L231-L324)
already pins that boundary; it currently waits for the game actor receipt,
so it does not yet prove the necessary pre-launch baseline or post-exit
settlement. Acquire both within the owned case windows without making launch
or input wait for an observer acknowledgment. If the boundary cannot be
acquired under the existing lease, retain that failure; do not weaken
settlement or add guest capabilities. A [case-local subreaper](https://man7.org/linux/man-pages/man2/PR_SET_CHILD_SUBREAPER.2const.html)
could avoid a PID 1 query, but it would change who adopts and reaps the actual
stock descendants. The existing fixture proves the subreaper mechanism, not
parity with the normal installed session. Do not choose that route just to
make the permission error disappear.

First verify against the existing process/FD fixture with a distinct app UID
that cannot dereference init's namespace. Require the observation to reject a
live adopted writer, a replacement actor and incomplete visibility; accept
only the settled owned path with retained bounded bytes and mount/rotation
identity. Then run one packaged v44 DuckStation renderer on Wolf. Only expand
to the other renderer, debug value and release after that boundary passes.

The existing observer cannot provide that proof unchanged. It [opens the actor receipt after launch](../../../../../src/batocera_gow/host/renderer_provider_remote.py#L306-L328) and [finishes on the after-chord sample](../../../../../src/batocera_gow/runtime/diagnostics/renderer_provider.py#L715-L724), not on a writer-exit checkpoint. The [normal session](../../../../../src/batocera_gow/runtime/labwc_session.py#L900-L927) starts shutting down when its primary probe exits, independently of the host's later `cleanup_case`. The source tmpfs is not a durable outbox. An empty whole-container scope after teardown cannot distinguish natural writer exit from a helper killed during cleanup.

A possible boundary is a dedicated process scope for the integration launcher, not a change to the container's init. In [cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html#un-populated-notification), descendants inherit their parent's cgroup and `cgroup.events` reports whether any live process remains in the subtree. This is a candidate, not an available Wolf interface: placement must occur before stock code can fork, descendants must not migrate out, and the observer must bind the original log and verify natural emptiness before cleanup. Existing cgroup memory admission does not supply those guarantees. The choice trades a narrow test-only lifecycle change for kernel-backed completeness; ordinary launches and app privileges must remain unchanged.

The [first local test](../tickets/03-project-debug.md#2026-12-07-2234-utc) used a delegated cgroup and `clone3(CLONE_INTO_CGROUP | CLONE_PIDFD)` to place the stand-in launcher at birth. The adopted writer called `setsid`, leaving the original POSIX process group. The old group no longer existed, but `cgroup.events` remained populated across the first EOF and a log rotation. Both pinned log inodes retained their original bytes when the last writer exited unaided and the cgroup became empty. The shared UID could open both migration controls, so this run proves settlement mechanics, not writer confinement. It used per-file bounds on ext4, not the packaged tmpfs.

A successful host-side `clone3` does not show the syscall is available to the stock launch path inside Docker. The [upstream Moby default profile](https://github.com/moby/profiles/blob/main/seccomp/default.json) returns `ENOSYS` for `clone3` without `CAP_SYS_ADMIN`; the [maintained case admission](../../../../../src/batocera_gow/host/native_integration.py#L2358-L2371) requires a nonprivileged container and does not add that capability. The profile is a source constraint, not a measurement of Wolf's effective filter. Do not carry the fixture's launch method into the image by enabling the syscall or adjusting container privileges.

The [separated-credential follow-up](../tickets/03-project-debug.md#2026-12-07-2239-utc) instead placed a trusted bootstrap before dropping privileges and before either stand-in could fork. The writer held no migration FD, supplementary groups or capabilities, and all four attempted write-only opens of the parent and child migration controls failed with `EACCES`. An actual private 64 KiB tmpfs returned `ENOSPC` at its aggregate bound. The observer rejected settlement through EOF and rotation while the adopted helper lived, then preserved both pinned byte sequences after unaided exit. This establishes a workable local boundary without relying on `clone3` inside a container. The experiment used a private user/mount namespace and a fixture subreaper. It does not establish Wolf's pre-fork placement, natural-exit checkpoint, or production init parity.

The [single disposable Wolf lobby](../tickets/03-project-debug.md#2026-12-08-0023-utc) used the exact resident v44 image and its normal entrypoint, but a benign experimental CMD. A trusted host helper pinned a stopped, single-threaded app child and placed it before it forked. Docker's existing read-only guest cgroup mount, unchanged credentials and missing migration FD kept it confined in the tested case. The actual init adopted the final writer; the scope stayed populated through EOF and rotation, then emptied naturally while init and the fixture driver were still live. The observer retained both exact originals from the admitted 64 MiB tmpfs. This closes the target feasibility question, not the maintained-path implementation proof.

**Proposed handoff:** separate one pre-stock placement operation from the existing read-only renderer sampling. The setup operation may admit only the fixed disposable DuckStation recipe and a pinned, single-threaded bootstrap that cannot run stock code before placement. It must authenticate the original allocation, container/start, expected parent, executable, app credentials and target scope, and transfer no cgroup write handle to the guest. A pre-stock bootstrap is not a running renderer actor. Keep both live provider samples passive and do not hold the actual emulator or delay input for them. Use the normal dispatcher, stock launcher, original input and completion gates, and existing budgets. Join the original exit evidence and admitted log pins with natural emptiness before teardown; fail closed on a missed checkpoint rather than delay teardown or accept shutdown as proof. Verify refusal on unplaced or substituted bootstrap, live adopted writer, wrong log inode/rotation and lost or late observation before a packaged retry. The probe placement and settlement interface with tickets 05 and 13 still requires review.

The placement review found one target input still unobserved: the dropped app UID must be able to open and read that exact child scope's `cgroup.events` through the existing guest mount. Read-only mount status and denied writes do not establish that read. Prepare the fixed bootstrap during the runner's [existing readiness gate](../../../../../src/batocera_gow/host/native_integration.py#L5088-L5103), before the first lease. Join the guest's read of `populated=1` to the host's scope/file identity. Keep the same read-only handle outside the writer scope and require `populated=0` at the normal end, before cleanup, together with the original launcher, emulator and log pins. Refuse if the read or identity join is unavailable; no remount, delayed chord, extended timeout or extra teardown wait. This route needs a maintained host-side placement operation with narrowly scoped mutation authority; adding cgroup writes to the read-only provider would violate the existing contract.

Do not promote the prototype's numeric move to the maintained runner. On [Linux 6.12](https://github.com/torvalds/linux/blob/v6.12/kernel/cgroup/cgroup.c#L2917-L2963), `cgroup.procs` looks the numeric PID up at write time. A pidfd pins the old process identity, not the namespace's numeric allocation: [`free_pid`](https://github.com/torvalds/linux/blob/v6.12/kernel/pid.c#L122-L155) removes that number from its allocator before all references to the old object are gone. The helper is not the bootstrap's parent or reaper. SIGKILL or parent failure between identity check and write can therefore leave the number free for another task. A later check can detect a bad move but cannot make it safe. No existing runner operation proves an unreapable child across that write. The requirements for the next design are placement at creation or trusted self-placement using a confined handle that no application code can inherit; neither route is provided by the existing Wolf launch interface.

The existing launcher console capture is not a drop-in replacement for the file. The [pinned DuckStation console callback](https://github.com/stenzek/duckstation/blob/3a08ad18406efc1ddc4927a59bea715961bb63fa/src/common/log.cpp#L247-L274) emits formatted records to stdout and stderr, but the [v44 stock command relay](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/command.py) reads both streams, rewrites their records and suppresses lines above its per-stream rate limit. EOF on the outer launcher pipe cannot prove it retained the original backend transcript. A dedicated original stream would be a separate design, not a substitute already available in the runner.

#### Spike: placement at creation or direct output

The comparison asks which boundary can prove the selected renderer without inspecting container init, moving a process by a reusable number, or pretending teardown was normal exit. This is a source review plus reuse of the recorded fixtures, not a new packaged run.

- **Place the launcher at creation.** [`clone3(CLONE_INTO_CGROUP)`](https://man7.org/linux/man-pages/man2/clone.2.html#DESCRIPTION) takes a cgroup FD and creates the child in that scope. It eliminates the numeric move and preserves the existing file and writer proof. The local fixture demonstrated the primitive, but not from the actual guest launch parent. The project's [normal runner](../../../../../src/batocera_gow/host/native_integration.py#L2337-L2371) does not provide that parent with the cgroup authority or syscall admission. Docker's [cgroup parent](https://docs.docker.com/reference/cli/docker/container/run/#specify-custom-cgroups) applies to the container, not a single later child; waiting for that scope to empty is too late. Do not change Docker's security profile or give app code a writable handle for this diagnostic.
- **Capture the original backend stream.** On the inspected DuckStation pin, the console and file callbacks format the same logging callbacks, but the console adds ANSI escapes and splits by severity. The existing [project wrapper](../../../../../src/batocera_gow/runtime/duckstation_wrapper.py#L160-L171) already owns the final exec boundary, before v44 reads and rate-limits the emulator pipes. A case-only channel at that boundary could bind a real writer to the existing emulator identity and use the maintained [bounded pipe reader](../../../../../src/batocera_gow/runtime/emulator_lifecycle.py#L585-L635) for original bytes and actual EOF. EOF would cover inherited **pipe** writers, not arbitrary writers of a regular file. Diverting the existing stdout/stderr would change what stock sees; forwarding can introduce a second process and backpressure. Neither is approved or proven. The source pin and v44 relay do not prove console behavior on the installed releases.

The [six-control wrapper spike](../tickets/03-project-debug.md#2026-12-08-0749-utc) tested a named pipe at the file callback path without redirecting stdout or stderr. It preserved the 140 original backend bytes, including fallback lines lost by the simulated stock relay, and left both console streams byte-identical to the regular-file control. But a live orphan reopened the same FIFO after a zero read, rotation wrote to a new inode unseen by the reader, and a slow reader stalled the writer until reader loss produced `EPIPE`. The current probe and mount validator require a regular log inode. Do not ship this transport or substitute outer launcher EOF. The experiment was local with an actual project wrapper and synthetic writer, not either installed DuckStation binary.

**Next candidate: keep the bounded regular file and use an integration-only reaper.** A [Linux child subreaper](https://man7.org/linux/man-pages/man2/PR_SET_CHILD_SUBREAPER.2const.html) receives orphaned descendants without inspecting container init, and the kernel can distinguish no exited child yet from [no children left](https://man7.org/linux/man-pages/man2/wait.2.html). In a disposable one-launcher Python fixture, `waitid(P_ALL, WEXITED | WNOHANG | __WALL)` found a live adopted child that had closed its only log FD. That child later reopened and appended to the same file. Only after its natural exit and reap did `waitid` return `ECHILD`; the final read retained both writes. This doesn't prove packaged parity. The approach requires an isolated reaper for only the stock launcher tree and joins with the original actor, exit, mount and rotation proof. Case-owned code must retain actual launcher wait status and must not signal writers or extend the normal deadline to get an empty result. The tradeoff is explicit: a qualification-only reaper changes who adopts the case's orphaned helpers, even though it leaves container PID 1, application credentials and ordinary gameplay unchanged. Review that change before implementation. If actual init adoption is required in the renderer case, keep it blocked until an identity-bound placement interface can preserve it.

Repeated PID/name lookup does not solve placement. Names are hints for discovery, not unique evidence of the original actor. The child can die after even the last successful lookup and before the kernel interprets the number. Use the original pidfd for identity-aware observation or signaling; no number lookup can turn a numeric-only write into a pidfd operation.

### What the first supervised v44 exit establishes

The [08:46 case](../tickets/03-project-debug.md#2026-12-08-0846-utc)
failed. Read only the owner-only session report and its case-owned exit,
source-log and provider records with per-file byte limits and allowlisted
fields. The independent launcher-exit record shows launcher code zero, the
original emulator no longer live and console EOF. The source-log record
matches the guest's frozen `unsettled` sample: no `ECHILD`, report EOF or
writer identity at that sample. Its 17,592 retained bytes were not truncated,
and collection finished within the original deadline. The later cleanup
settled, but cannot explain whether the child seen by `waitid` was still
alive at cleanup or exited unaided just after the checkpoint. Nor does
console EOF cover helpers that closed or redirected their console FDs.

The [pinned v44 launcher lifecycle][stock-emulator-life] awaits the
[emulator command][stock-command-relay] and unwinds the stock
[gameStop dispatcher][stock-script-dispatch]. One plausible descendant is
the optional input mapper. Its [start script][stock-evmapy-command] runs it
with stdin/stdout/stderr redirected and its stop branch sends SIGKILL
without waiting for the detached daemon. The [manager][stock-evmapy-manager]
only starts it when preparation selects that path. The retained console
establishes that the controller monitor started, not that the detached
mapper ran or that it was the child. The pinned sources and saved records
therefore supply no deterministic cause or basis for a lifecycle fix.

The settled provider exchange returned a failed payload independently:
the allocator pins device, inode, type, UID and GID, while the old provider
guard compared only device and inode before it could run its first source
query. This guard rejected the correct shape, not a proven replacement.
The provider now opens evidence relative to the checked home, uses the
allocator's full comparison, and reads both provider publications through
the resulting evidence descriptor.

For the next authorized packaged v44 OpenGL debug-off case, join the
private exit sample's PID/start and executable device/inode with the
matching reap phase and monotonic times. A candidate sampled live at or
after the frozen checkpoint, then reaped during cleanup, is distinct from
a quick unaided reap and terminal receipt. No initial candidate plus a
later natural receipt can indicate a race, but cannot identify the
omitted child. A lost terminal receipt, inaccessible sample or locator
overflow stays unknown. Linux's live `children` list is not a completeness
claim. None of these observations replaces the original frozen `waitid`
proof or proves that a sampled helper wrote to the log.

### v44 direct sessions lack the stock session bus

The [09:47 run](../tickets/03-project-debug.md#2026-12-08-0947-utc) kept both adopted children until the original deadline and reaped them only after cleanup began. The same executable identifiers recurred in both failures. Read-only inspection of the exact resident image joined them to stock `/usr/bin/dbus-daemon` and `/usr/bin/dbus-launch`. Both known controls, the launcher interpreter and DuckStation, preserved their inodes across the backing-device to overlay-device translation; see [OverlayFS inode properties](https://docs.kernel.org/filesystems/overlayfs.html#inode-properties). This rules out the earlier evmapy hypothesis for those two samples. It does not identify the initiating client or show that either process held a log FD.

The direct v44 diagnostic path supplies the separate [hotkey system bus](../../../../../src/batocera_gow/runtime/labwc_session.py#L759-L793), not a session bus. Stock EmulationStation normally starts inside [`dbus-run-session`](../../batocera-v44-upgrade/research/native-frontend-startup.md#evidence). [D-Bus autolaunch](https://dbus.freedesktop.org/doc/dbus-launch.1.html) explains the observed executables when a client has no session address. A disposable local test using actual D-Bus utilities reached a private session bus through the existing launch supervisor and preserved original stock-shaped output, exit 23 and kernel-empty proof while that bus was still running outside the launch tree. Match stock v44 session setup before the existing integration probe starts; do not change the settlement rule or wrap ordinary gameplay. Confirm the hypothesis in one fresh packaged v44 OpenGL case before extending the matrix.

### 43.1 stock mapper shutdown

On the exact resident 43.1 image, a disposable networkless container ran
the installed [stock mapper start and stop script](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/utils/evmapy/batocera-evmapy)
under the installed integration subreaper. No uinput device was mounted.
The mapper ran without key injection, and stock stop sent `SIGKILL`.
The launch command returned zero and the reaper proved `ECHILD`, but it
correctly retained its existing `abnormal-descendant` classification.

A second local control used the same image and stock Python at app UID
1000 with only the updated observer mounted read-only. The test supplied
locators directly in place of the device broker. The observer rejected
duplicate locators and the stock launcher PID, then authenticated the
live mapper's interpreter and script in the reaper's namespace. The
original wait matched the observed PID and start tick, with `-9` before
the exit report and `ECHILD` at completion. The test did not change the
stock script or the refusal. This reproduces the mechanism, but does not
identify the child from the earlier Wolf run or prove that it held the
backend log open.

The first coherent Wolf development replay stopped before case allocation.
The Pulse socket and all four `pactl` queries worked, but the restarted
Wolf had only the default `auto_null` sink and its monitor. The module
reported no explicit format arguments; the observed endpoints showed
48 kHz while `pactl info` reported a 44.1 kHz server default.
[Native admission](../../../../../src/batocera_gow/host/audio_health.py#L75-L110)
requires explicit rate, channels and channel map and refused. The earlier
baseline contained two configured virtual sinks with those arguments.
This is not endpoint renumbering or evidence that another service restart
would help. Do not substitute the global default for the endpoint's
measured format or use a live family session as a test prerequisite.

[PulseAudio 17 `module-always-sink`](https://github.com/pulseaudio/pulseaudio/blob/v17.0/src/modules/module-always-sink.c)
creates `auto_null` when no other sink exists. It passes the sink name and
description, not a format. It unloads the fallback when a real sink
appears. The [null sink](https://github.com/pulseaudio/pulseaudio/blob/v17.0/src/modules/module-null-sink.c)
itself supports reconfiguration, so the server-wide default is not proof
of the endpoint's current format. The correction is limited to the one
observed default pair with `module-always-sink` loaded and no independently
configured app route. The sink and monitor must have the same module
owner, agree on live sample specification and layout, and still pass the
muting, volume, role, driver, and link checks. Session routes continue to
require the original explicit arguments.

The [fresh development case](../tickets/03-project-debug.md#2026-12-08-1722-utc)
then matched the only abnormal wait to its own stock evmapy instance.
It confirmed the role, not the signal sender. The original launcher still
returned zero and the tree was empty before the runner cleaned up.
The decision is whether to admit this one attributed stock shutdown case
while retaining the real signal, refusing unknown or additional abnormal
waits, and still requiring complete tree settlement and original writer
EOF within the existing deadline. Neither changing stock `killall` nor
treating arbitrary nonzero descendant exits as success is justified.

### Pulse snapshots across session shutdown

The first packaged 43.1 debug-on comparison failed on a mixed Pulse
snapshot. [`_pulse_health`](../../../../../src/batocera_gow/host/native_remote.py#L2318-L2372)
issues four separate queries. In the failed sample, `info` named the
session sink and its monitor, the sinks query still found that sink,
and the sources query saw only `auto_null.monitor`. The surrounding
samples admitted healthy session and idle pairs. All four command
statuses were zero; the endpoint mismatch was real within the captured
sample. See the [fallback module source](https://github.com/pulseaudio/pulseaudio/blob/v17.0/src/modules/module-always-sink.c)
for the removal hook that can restore the idle null sink.

Do not pass a mixed observation or use another case's snapshot to
complete it. A durable fix needs to distinguish a case-owned route
transition from loss of an expected route. A fresh passing case would
not repair this failed sample or prove that the runner handles the race.

The Canary interruption shows the same split without an idle fallback:
the old sink was present in the sinks reply, its monitor was absent
from the sources reply, and other paired virtual routes remained.
The native snapshot now permits one new read-only discovery within
the same call deadline. It requires either the exact owned container,
image, token, home and route, or an already absent container and the exact
sink name derived from the pinned lobby UUID. Wolf constructs that name
in [lobby creation][wolf-lobby] using [the shared sink prefix][wolf-prefix].
The new snapshot must show the container no longer running, the pinned
lobby and old sink absent, the same Wolf health, and every remaining
route passing the original health checks. The rejected sample remains
private. This does not retry the case, excuse a failed query, or waive a
missing active route. The focused tests exercised the transition;
the subsequent resident v44 run passed without taking that branch.

A later packaged v44 standalone receiver exposed a different split. The
`info`, sinks and sources replies still showed only the test-owned default
pair. The following modules reply listed the module for `auto_null`,
but no module for the test sink. Docker's inspected application-route
list was already empty. The prior snapshots were healthy with the test
route, and later snapshots were healthy after withdrawal. See
[the receiver retry](../tickets/05-shared-integration-runner.md#progress).

The [existing split detector](../../../../../src/batocera_gow/host/native_remote.py)
requires an endpoint to be missing and cannot identify this ordering.
The [audio observer](../../../../../src/batocera_gow/host/audio_health.py)
correctly rejects the internally inconsistent sample. A bounded regression
should replay this query order at the snapshot boundary and compare it
with a still-live owned route losing its module, an unrelated route,
and a replacement or duplicate module. The failed sample must stay
private; a new read would only count if it proves withdrawal of the same
owned lobby and route and preserves all shared health checks.

The original saved comparison only normalized endpoint IDs and monitor
links. The [approved shared revision](../spec.md#shared-pulseaudio-preservation)
adds verified query bookkeeping and an independently proven test-owned
lobby route transition. In [PulseAudio 17 `pactl`][pulse-pactl], `info.client_index`
comes from the querying process's own `pa_context`. It is not the identity
of an endpoint or other running client.

The first two saved Canary samples both show the same idle `auto_null`
sink and monitor, before the test route appears. Sink, monitor and module
IDs and configured latency are identical. The sink's actual latency
changes from 555256 to 1759649 microseconds. This is a separate difference
from the later owned route lifetime or recreation of the idle fallback.
The run retains matching lobby/container ownership and cleanup IDs, with
both resources absent and disposable state removed after the test.

[The PulseAudio 17 null sink][pulse-null-sink] answers `GET_LATENCY` with
its render timestamp minus the current clock. The monitor gets the
inverse signed sink reading, clamped at zero by [the source core][pulse-source].
The [native protocol][pulse-protocol] gets `configured_latency` from the
endpoint's requested-latency getter, not a module setting. The null sink's
request callback then sizes its render block from that negotiated value.
The protocol also exports the module's use count from `pa__get_n_used`,
which the null sink implements with `pa_sink_linked_by` (playback and
recording links). [Pactl][pulse-pactl-measurements] reports both latencies
as JSON numbers and module use as decimal text for the null module.
`RUNNING` and `IDLE` follow current stream use in the sink/source core;
`SUSPENDED` stays distinct.

Comparing all adjacent samples that retain the same default shows that
actual latency is not the only changing field. Configured latency, sink
or source state, and module usage also vary across parts of the run.
The before/after idle observations agree on the configured latency but
not the actual latency or the fallback module index. A change limited to
the first mismatch would not establish that the entire saved run passes.

The retained v44 OpenGL samples show the same topology: one default sink
and monitor, alternating between the owned route and `auto_null`. Both
captures contain `IDLE` and `RUNNING` endpoint states, numeric actual and
configured latency, and null-sink module use counts `"0"`, `"1"` and `"2"`.
Full `pactl` module records omit the module index in both captures.
These observations support testing that specific fallback lifecycle and
the exact wire types; they do not supply the missing original owner join
or evidence of heard audio.

A fresh resident v44 `transport/lifecycle` run passed behavior and owned
cleanup, but did not qualify. Live preservation rejected one of 19
adjacent pairs, at removal of the owned route and return of `auto_null`.
The restored stereo sink and monitor reported 48000 Hz; both had reported
44100 Hz before startup. The server default remained `s16le 2ch 44100Hz`.
The fallback module's arguments remained `sink_name` and `sink_properties`,
with no `rate` argument. The fallback module index also changed as expected
on recreation. Neither observation contained a configured application
route. Saved admission refused the failed run without rewriting it.

[PulseAudio's null-sink reconfigure callback](https://github.com/pulseaudio/pulseaudio/blob/v17.0/src/modules/module-null-sink.c#L177-L180)
accepts an updated sample specification. The retained observations prove
the rate change and absence of an explicit rate, not its exact trigger.
Unlike latency, the effective sample specification is a route property
under the current comparison. Do not normalize it for stable shared
routes or owned lobby routes to pass this one result.

The [always-sink loader][pulse-always-sink] creates this default only in
the absence of another sink and unloads it when the new sink appears.
The comparison can distinguish that lifecycle from loss of a protected
configured route using the original singleton pair, exact loader and null
module arguments, reciprocal module ownership, no other app route, and
independently proven lobby inspection and settled withdrawal. The fallback
must return with the same stable configuration; only its recreated identities
may differ across the observed absence. The Pulse samples contain no
module-to-module loader handle, so this conclusion is limited to the exact
observed topology and module configuration, not a general ownership rule.

### v44 project event relay

The resident v44 OpenGL replay passed packaged behavior and cleanup with
debug on in the pinned runner. Its private outer launcher capture retained
all 46,402 observed bytes with both EOF flags set and no truncation. It had
256 stock emulator logger records, including 173 from child stderr, no
stock suppression notice and no project event marker. Outer EOF alone
does not establish that the wrapper wrote to its own stderr.

The [LabWC session](../../../../../src/batocera_gow/runtime/labwc_session.py#L56-L89)
copies the policy into the app environment and preserves it across the
privilege handoff. The [dispatcher](../../../../../src/batocera_gow/runtime/integration.py#L99-L126)
normalizes the inherited selection before exec through `dbus-run-session`.
The [probe](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py#L4286-L4305)
copies that environment and adds the installed PSX PATH prefix; the
[supervisor](../../../../../src/batocera_gow/runtime/source_log_supervisor.py#L68-L114)
passes the resulting mapping unchanged to stock. Stock `Command` merges
that environment with the generated command's settings. The original
stock DuckStation command selects bare `duckstation-qt`. The outer
supervisor capture pipe and the emulator's fd 2 are different channels.

The installed `batocera_launch.launch` calls [`uvloop.run`][stock-launch].
Stock [`Command.run()`][stock-command-relay] requests `stderr=PIPE` and
relays child stderr as error records. Unlike standard `asyncio`, uvloop
backs this `PIPE` with an [AF_UNIX `SOCK_STREAM` socketpair][uvloop-stdio].
The old project writer rejected that fd before its first write because
it accepted only FIFOs.

The device-free control used the exact resident v44 image's
`SourceLogLauncher`, stock `Command`, and wrapper at app UID 1000.
A pre-exec witness recorded only fd kind and whether the selected debug
state and installed wrapper matched. With no settings file, all four
intentional refusals kept the same ordinary error, stock exit 1 and
complete outer EOF.
The `asyncio.run` FIFO relayed one `settings/refused` event on and none
off; `uvloop.run` used a Unix stream and relayed none either way. Only
the event loop and debug selection varied. This reproduces the live
transport difference without a game, media, or PID 1 observation.

The source fix adds a nonblocking send only for inherited `AF_UNIX`
streams and leaves the FIFO splice unchanged. [Linux stream send][unix-send]
copies one full buffer before enqueueing it. The normal and configured
[minimum send-buffer size][unix-sndbuf] keeps our at-most-512-byte line
in one chunk, even with the smallest supported `SO_SNDBUF`. A full or
closed peer refuses that buffer without a blocking fallback. On
[stock CPython][python-socket], `SOCK_NONBLOCK` on an existing fd selects
the wrapper's timeout mode without changing the fd flags. The send
still uses `MSG_DONTWAIT | MSG_NOSIGNAL`; detach leaves stderr open.
No stock or supervisor change is needed.

### 43.1 DuckStation provider range lookup

The retained legacy run `a12d513048074762bea5186c31a1aa57` has a
matching actor receipt but an `ENOENT` from an individual `map_files`
lookup. It retained neither side of the bracket. The collector reads
`maps` and then resolves each range separately. Linux
[`proc_map_files_lookup`](https://github.com/torvalds/linux/blob/v6.12/fs/proc/base.c#L2340-L2377)
resolves the exact start/end pair against the task's current VMAs.
Unmapping, splitting, or merging that range between those reads can
return `ENOENT` without replacing the process. Losing the original
task or its memory map can also return `ENOENT`; the saved failure
does not distinguish these cases.

A device-free control mapped an owned temporary file, recorded its
live range, and closed the mapping while keeping the process and pidfd
alive. The old `map_files` range then returned `ENOENT` and no longer
appeared in `maps`. This establishes the mechanism, not that it was
the cause of the saved Wolf sample.

Looking up the process by name again cannot repair the observation.
Keep the original pidfd and identity checks. A safe next check is to
confirm that the original actor is live and that the exact mapping is
no longer present. Only then discard the whole incomplete sample and
let the existing passive loop try another complete sample within its
original deadline. If the range still matches, permission is denied,
the actor changed, or either side of the bracket was missed, keep the
failure. Do not extend the scenario or change normal gameplay.

## Decision impact

Repeat neither failed frontend nor the DuckStation pre-launch refusal
unchanged. Continue Canary only on the exact compatible resident image after
the focused host changes, with the already observed explicit record and
genuinely new off/on sessions. Reuse the four already passing packaged
pointer cases on their exact images, not their input events as evidence for
another case. Keep ticket 03 open until the outstanding approved proof and
final gates pass.

[bridge-pin]: https://github.com/NixOS/nixpkgs/blob/1f607aa79b6356ed45d3cd3c8079c196e79efa2c/pkgs/by-name/xw/xwayland/package.nix
[xwayland-source]: https://www.x.org/releases/individual/xserver/xwayland-24.1.14.tar.xz
[libxcvt-source]: https://www.x.org/releases/individual/lib/libxcvt-0.1.3.tar.xz
[stock-package]: https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/core/batocera-resolution/batocera-resolution.mk
[stock-xrandr]: https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/board/batocera/patches/xapp_xrandr/xapp_xrandr-outputs-resolutions-rotations.patch
[stock-resolution]: https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/core/batocera-resolution/scripts/resolution/batocera-resolution.xorg#L296-L309
[wolf-lobby]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/sessions/lobbies.cpp
[wolf-prefix]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/sessions/common.hpp
[wolf-runner]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/sessions/common.cpp
[stock-emulator-life]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/emulator.py#L823-L862
[stock-command-relay]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/command.py
[stock-script-dispatch]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/asyncio.py#L43-L72
[stock-evmapy-command]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/utils/evmapy/batocera-evmapy
[stock-evmapy-manager]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/devices/evmapy.py
[pulse-pactl]: https://github.com/pulseaudio/pulseaudio/blob/v17.0/src/utils/pactl.c#L260-L295
[pulse-null-sink]: https://github.com/pulseaudio/pulseaudio/blob/v17.0/src/modules/module-null-sink.c#L94-L109
[pulse-always-sink]: https://github.com/pulseaudio/pulseaudio/blob/v17.0/src/modules/module-always-sink.c#L61-L132
[pulse-pactl-measurements]: https://github.com/pulseaudio/pulseaudio/blob/v17.0/src/utils/pactl.c#L622
[pulse-protocol]: https://github.com/pulseaudio/pulseaudio/blob/v17.0/src/pulsecore/protocol-native.c#L3170-L3399
[pulse-source]: https://github.com/pulseaudio/pulseaudio/blob/v17.0/src/pulsecore/source.c#L2307-L2314
[stock-launch]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/launch.py#L55-L66
[uvloop-stdio]: https://github.com/MagicStack/uvloop/blob/v0.22.1/uvloop/handles/process.pyx
[unix-send]: https://github.com/torvalds/linux/blob/v6.12/net/unix/af_unix.c#L2247-L2353
[unix-sndbuf]: https://github.com/torvalds/linux/blob/v6.12/include/net/sock.h#L2464-L2479
[python-socket]: https://github.com/python/cpython/blob/v3.14.5/Modules/socketmodule.c#L1096-L1135
