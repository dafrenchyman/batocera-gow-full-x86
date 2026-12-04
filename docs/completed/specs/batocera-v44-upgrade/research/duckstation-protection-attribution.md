# Research: DuckStation protection attribution and provider capture

## Question

Can a notification-only observation identify the process responsible for the recurring private Steam cache-file modification, without interfering with sessions or rewriting the target? Separately, what is the smallest read-only observation that can join the actual DuckStation actor's mapped providers and render device around its normal active-output boundary?

A responsible-PID event joined to the exact file and live process identity would answer the prospective writer question. No event is inconclusive, not proof of no writes. A later attribution cannot retrospectively change an earlier failed protection comparison.

## Context

This is the remaining evidence tranche of [ticket06](../tickets/06-duckstation-qualification.md), under the [Ready specification](../spec.md) and its preservation contract. The retained normal image is `23058c62b405…`, build `51c10830d8d7415ba6a3e38d8de209ad`.

The normal OpenGL and Vulkan cases already pass their scoped render/input/stock-exit/raw-callback/cleanup checks. Vulkan's outer comparison is true. OpenGL's strict outer comparison remains false for one unchanged-content file with a different mtime. The same private path occurs in earlier retained failures. Exact target, account, content selection and process details remain in owner-only reports, not this note.

The earlier65second inotify observation records MODIFY/CLOSE_WRITE and timestamp advancement after06 cleanup but finds no writer FD. It demonstrates subsequent activity at that file while06's actors are absent. It does not identify the process or prove who caused the historical GL delta.

Ticket07 owns native/input resources. This tranche takes neither, changes no product source and launches no candidate application.

## Method

Read the Linux man-pages for [fanotify event semantics](https://man7.org/linux/man-pages/man7/fanotify.7.html), [initialization flags](https://man7.org/linux/man-pages/man2/fanotify_init.2.html) and [mark flags](https://man7.org/linux/man-pages/man2/fanotify_mark.2.html). Read the retained actual GL/Vulkan probe reports, before-chord boundary, provider observer and hardware report before preparing any future provider method.

The actual notification experiment runs through explicit-key, strict-host-key SSH and `sudo -n` on the Wolf host. Observed runtime is Linux6.12.63 and the host's existing Python3.12.12. It is not an application-interpreter or Python3.14 test. A temporary ctypes helper calls libc directly, with no installation:

```text
fanotify_init(
  FAN_CLASS_NOTIF | FAN_CLOEXEC | FAN_NONBLOCK | FAN_REPORT_PIDFD,
  O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOATIME)
fanotify_mark(group,
  FAN_MARK_ADD | FAN_MARK_DONT_FOLLOW,
  FAN_MODIFY | FAN_CLOSE_WRITE, AT_FDCWD, exact_regular_file)
```

There are no permission-event masks, mount/filesystem/global marks or parent-directory marks. The helper checks that the target is a regular nonsymlink file, uses4096byte queue reads, checks metadata version3, parses returned pidfd records and compares event-file dev/inode with the exact target. It reads no target content or process environment. Process metadata is limited to a responsible event PID's stat/starttime, executable, cgroup, mount namespace and returned pidfd information. A container mount join is conditional on an actual event and matching live process identity. That branch is not exercised in the retained target sample.

Each target attempt has an absolute180second observation deadline,64event and128read-batch caps. Two requested windows total at most360seconds before scheduler overhead. Both stop early on a same-PID MODIFY/CLOSE_WRITE pair or inode replacement. The second measured loop is180.000371seconds. Every delivered event FD and pidfd is closed; the group closes in `finally`.

Before target observation, a small owned fixture and separate child prove the mechanism. The child writes, flushes and closes the fixture before reporting completion to the listener, which has not yet read the notification queue. The listener checks the responsible PID against the child PID and records the live process identity. The owned fixture is removed afterward.

The first target attempt has an evidence-transport failure. After that failure, the helper is changed to create an exclusive root0600 report and fsync it after descriptor cleanup, before emitting stdout. The revised fixture and target calls run synchronously. This is a corrected retention method, not an attempt to erase an inconvenient result.

## Evidence

### Chronological observations

- **2026-11-28 09:48 UTC:** the first fixture receives the expected writer PID and combined MODIFY/CLOSE_WRITE mask. The child has already closed the file, returns0, and the event FD, pidfd, group and fixture are cleaned up. The initial empty queue returns EAGAIN.
- The first target observer is launched with an180second maximum. The local Eval kernel then exits with code0 while the report exists only behind a subprocess-owned SSH stdout pipe. The exact owned SSH process is found orphaned; its stdout duplicate disappears before a replacement reader can open it. An exact remote owned-helper-marker lookup returns no process. The target result is unavailable, not a quiet observation. No writer, event count or duration is reconstructed. Retained transport failure.
- **2026-11-28 09:52 UTC:** the revised durable-report fixture independently succeeds. Its combined event PID equals the known writer PID; returned pidfd metadata agrees, starttime is stable and the pidfd is not exited at observation. The file is closed before the first event read. Child exit0, EAGAIN, one event FD closed, one pidfd closed, group EBADF after close and fixture removal are observed. Fixture receipt.
- **2026-11-28 09:52:22–09:55:22 UTC:** the retained exact-file observation reaches its180second deadline with zero events. Target dev/inode and endpoint mode/owner/size/mtime/ctime/atime agree. The group closes and its old FD returns EBADF. SSH exits0 with no stderr. There is no responsible PID or container join to report. Retained passive result.
- The two revised remote reports are observed root-owned0600, copied into owner-only local evidence and removed remotely. Both fixture directories are removed. The temporary helper source is deleted. No native case, input action, source change, test suite, build, hook, restart, activation or publication occurs.

### What the primary sources permit us to conclude

`FAN_CLASS_NOTIF` receives informative events and cannot make permission decisions. `FAN_NONBLOCK` makes an empty group read return EAGAIN. Notification events require no allow/deny response; valid returned descriptors must still be closed. The fixture demonstrates that this configuration does not wait for listener approval before the writer closes its file. It does not establish zero monitoring overhead. [fanotify_init](https://man7.org/linux/man-pages/man2/fanotify_init.2.html#DESCRIPTION), [fanotify](https://man7.org/linux/man-pages/man7/fanotify.7.html#DESCRIPTION).

Without `FAN_REPORT_TID`, `metadata.pid` identifies the process causing the reported event. `FAN_REPORT_PIDFD` adds a process reference, but it is created when the event is read and can be unavailable for an already exited process. Neither feature recovers historical process identity. The ordinary descriptor-reporting mode and other-process PIDs also require privileges beyond the restricted unprivileged interface. [fanotify](https://man7.org/linux/man-pages/man7/fanotify.7.html#DESCRIPTION), [fanotify_init](https://man7.org/linux/man-pages/man2/fanotify_init.2.html#VERSIONS).

`FAN_MODIFY` reports modification; `FAN_CLOSE_WRITE` reports closure of a writable file and alone does not prove changed bytes. Consecutive events may merge. Inode marks do not automatically migrate to a replacement inode at the same pathname. Queue overflow loses events; mmap/msync/munmap changes and remote network-filesystem changes are outside the documented notification coverage. A quiet capture cannot prove all state untouched. [fanotify_mark](https://man7.org/linux/man-pages/man2/fanotify_mark.2.html#DESCRIPTION), [fanotify limitations](https://man7.org/linux/man-pages/man7/fanotify.7.html#NOTES).

`O_RDONLY` is not a timestamp-preservation guarantee. The actual experiment adds `O_NOATIME` to event descriptors and never reads target content. Its equal endpoint metadata is reported only for that interval, not as a complete preservation comparison. [open flags](https://man7.org/linux/man-pages/man2/open.2.html#DESCRIPTION).

## Findings

Notification-only fanotify is supported here, and the owned fixture proves responsible-process attribution for an observed write and close. The retained real-file window is **inconclusive** because no event arrives. No actual external writer PID/executable/container has been identified for the target, and no historical attribution is made.

The older after-cleanup inotify events remain genuine evidence of later file activity. Steam processes were context, not writer proof. The new quiet sample neither contradicts those events nor turns the original GL protection result true. Equal historical bytes never erase its unequal metadata.

### Preservation scope, reviewed 2026-11-28 10:04 UTC

The coordinator's contract review distinguishes the required protected targets from the diagnostic's broader cache survey. The [specification](../spec.md#host-dependency-state-and-rollout-boundaries) permits unrelated family activity; its [shared-host acceptance](../spec.md#required-observable-acceptance) requires unchanged protected configuration/app selection and owned-resource cleanup. It does not require immutable timestamps for every unrelated live cache.

The original comparator still reports `protected_equal=false`. A separate summary records `global_cache_metadata_unchanged=false`, alongside these narrower observed facts:

- All122,479 sampled file contents, totaling1,659,128,125bytes, agree. Exactly one metadata record differs, only in mtime. Therefore every other sampled record's path, mode, UID, GID, size and mtime agrees.
- That private cache path is outside the protected Batocera profile/runner subtree, live configuration root, candidate-owned test state, media/BIOS sources and independent recovery root. The retained catalogue identifies the protected43.1 profile/runner. Its documented derived home root is an inference, not a newly observed live bind.
- Original apps/profiles, container/image/volume, sessions/lobbies and Pulse comparisons all remain true. These establish unchanged recorded app/resource selections without requiring unrelated sessions to be empty.
- The actual Duck case has an independently owned writable home/udev tree and read-only media/BIOS binds. No effective mount exposes the unrelated cache, protected43.1 home, live config or independent recovery root to that candidate. Socket, fake-udev and NVIDIA mounts are recorded writable; this is not a claim that every shared path is read-only or that host-coordinator/service effects are impossible.

The survey is not a complete protected-filesystem inventory. It samples only regular TOML/JSON/CONF/CFG/XML/INI files under the Wolf root, excluding test-runs, and compares only the fields listed above. It does not compare directory/symlink metadata, atime/ctime, inodes or xattrs. Independent recovery snapshots are outside that root; the reference-switch `.bak` also has an excluded suffix. Comprehensive account/home/recovery metadata equality is therefore **not observed** and is not asserted. Historical recovery receipts are not relabeled as new GL-interval proof. Exact scope and limits, survey implementation, bounded comparator.

This is evidence scoping, not a renamed false result, a new policy, a weakened maintained gate or a waiver of a required-target mutation. Stop further unrelated Steam observation and retain unknown attribution.

The provider gap is also unchanged. The retained actual renderer reports identify OpenGL and Vulkan through `pinned-open-file-device-context-hw-framebuffer`, native Qt Wayland and the same actors as the early supplemental observer. The early observer stops when Qt Wayland and an NVIDIA mapping appear. It stats current actor-root paths, not mapped backing files, and records the host render node rather than an actor render FD. Its615-named paths do not establish an active mismatch against the retained570.195.03/RTX3090 preflight and kernel observations.

## Dead ends / failures

- Proc-FD sampling misses short-lived writes; the prior empty FD search is not attribution.
- The first fanotify target report is lost through the local output lifetime failure. It is retained as missing evidence, not assumed successful or empty. Remote report-before-stdout persistence fixes this failure in the revised attempt.
- The retained180second capture is quiet. Do not repeat the same quiet observation unchanged or broaden it into unrelated processes, filenames or contents.
- Early loader mappings and current pathname stats cannot establish barrier-time mapped-provider identity. Do not infer an active driver version from a filename.
- A passive boundary notification is not a synchronization barrier. The current normal path does not wait for observer acknowledgement. No process attachment, stop or permission interception is proposed to close that gap.

## Reusable artifacts

Reuse notification-only exact-file monitoring with a known-writer fixture and report persistence before stdout. For providers, pin the stock-selected actor and join mapped-file, namespace-source and render-FD identities across the normal publication boundary. The bounded outcomes and acquisition failures are recorded above; private target names and process details are intentionally omitted.

## Decision impact

Keep ticket06 **In progress**, with original criteria1 and6 unchecked while active-provider identity evidence remains incomplete. Preserve every historical raw false comparison, including the earlier baked GL false. Record the narrower content/protected-record/resource equalities separately. No criterion is waived, no file is restored, and no product defect or historical writer is inferred.

At the10:04UTC preparation checkpoint, no rerun was justified while07's source repair remained unsettled. The coordinator later authorized the same two normal-image provider attempts after that Xenia-only repair settled. The executed result below supersedes the unexecuted status, not the retained original preparation.

## Follow-up questions

### Writer investigation disposition

The coordinator stops further unrelated Steam observation, tracing and retries after the bounded result. Attribution remains inconclusive. The earlier proposal to watch another normal GL interval is superseded, not a pending task or qualification prerequisite. Preserve the original global false and the separately scoped preservation facts above. The provider observation is independent of writer attribution; its subsequent authorized execution is recorded below.

### Prepared provider experiment, 2026-11-28 10:04 UTC

1. Before a future normal launch, arm one bounded read-only observer for that owned case. Pin the actual Duck actor's host/namespace PID, starttime, pidfd, executable and namespaces. Never reuse historical PIDs or rediscover a replacement actor by name.
2. Repeatedly take small snapshots of only Qt-platform/Wayland, GLVND/EGL/GL, NVIDIA and Vulkan candidate mappings. Join each maps device/inode to followed `map_files` stat, followed actor-root pathname stat and the relevant injected provider source file in its actual namespace. Preserve stock and injected identities separately. Names alone are not provider provenance. [maps](https://man7.org/linux/man-pages/man5/proc_pid_maps.5.html), [map_files](https://man7.org/linux/man-pages/man5/proc_pid_map_files.5.html), [mountinfo](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html).
3. Identify the pinned actor's actual DRM render FD by character-device `st_rdev`, then join that major/minor through sysfs to PCI BDF, vendor/device/subsystem, model and bound kernel driver. Multiple providers or device FDs remain ambiguity, not proof of exclusive use. [inode identity](https://man7.org/linux/man-pages/man7/inode.7.html), [PCI sysfs](https://www.kernel.org/doc/html/latest/PCI/sysfs-pci.html).
4. Check the exact final before-chord filename before and after each sample. Retain the last complete sample ending before final publication and the first complete sample beginning afterward while the same actor remains live. The normal publisher writes/fsyncs/closes a0600 `.partial`, hard-links the final name and removes the temporary name. It does not rename. [Publisher](../../../../../src/batocera_gow/runtime/native_diagnostics.py), [boundary and chord ordering](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py).
5. Validate the small boundary's normal case, `before-chord`, incomplete status, live matching emulator and null launcher exit. Compare the two samples' mapped-file/source and render-device identities; correlate the final normal report's same-actor active backend, readiness, exit and cleanup. Close all observer descriptors. Bounds and refusal cases are in the prepared report.

This can establish observed mapped-provider provenance in complete samples bracketing a meaningful active-output publication. It is not an atomic exact-barrier snapshot or proof which of several loaded implementations executed rendering. There is no passive acknowledgement before chord dispatch, so a missing live postpublication sample or shutdown overlap remains inconclusive. Endpoint stability cannot exclude transient unload/reload. If the original acceptance requires stronger exclusive/atomic proof, that criterion remains unmet; do not add forbidden instrumentation or silently weaken it.

### Executed provider attempts, 2026-11-28 10:44 UTC

The coordinator authorizes one normal OpenGL and one normal Vulkan case on retained image `23058c62b405…`, build `51c10830…`. The07 change affects Xenia-only diagnostics and creates no06 graph dependency. No replacement image, source bind, subclass admission bypass, forced xcb, renderer fallback, stock edit or runtime instrumentation change is used. The passive helper runs separately through strict-key SSH and sudo, without a permission event, process attachment, signal or input-timing acknowledgement.

Both normal maintained cases pass their actual renderer/input/stock-exit/launcher/raw-callback/reset/neutral/cleanup checks and exit0 in32.88/32.67seconds. The newly reviewed captures show selected guest loading output, not title screen or gameplay. The provider supplement does not succeed:

- **OpenGL:** exact executable discovery observes multiple DuckStation actors and refuses with `Ambiguous DuckStation actors` at10:40:19UTC. It retains no identities for those candidates, so neither their roles nor the cause of overlap is established. No actor pidfd is acquired and no provider sample is taken. This is not evidence of ambiguous active rendering or a native core failure.
- **Vulkan:** the observer pins the same actor later accepted by the maintained report, including host/namespace PID, starttime, executable device/inode and namespace identities. It records the real injected volume and mountinfo. Before sampling, its source-file index follows `lib32/gbm/nvidia-drm_gbm.so` through the host source view and receives ENOENT at10:41:30UTC. The observer does not distinguish an invalid source-view symlink resolution from missing injected content. It must not label the active provider broken. Its pidfd closes.

Both records report `samples_taken=0`. There is no maps/map_files/root/injected-source identity join, actor render-FD/sysfs join, or complete before/after-chord-publication bracket. The observed Vulkan executable and mount identities do not fill those gaps. No615/570 mismatch is asserted. The intended passive endpoint method's non-atomic and non-exclusive limits remain honest method limits, not extra acceptance requirements. These attempts fail earlier, at acquisition, so neither stronger instrumentation nor a contract waiver is justified.

The new GL broad protection comparison is true; the new Vulkan comparison is false for the same unrelated cache's mtime alone. Its bounded streaming comparator checks122,479 records and1,659,128,125 content bytes, all equal in content. Every other sampled metadata record and all Docker/app/profile/session/lobby/Pulse groups agree. Selected local image/TAR remain unchanged across both cases. The original historical GL false remains false, and the new Vulkan false is retained separately. No further Steam observation or attribution occurs. Candidate mount isolation is recorded independently of that survey, including read-only content and honestly writable shared mounts; complete home/account/recovery metadata equality is still unobserved.

The worker removes both exact temporary local/target image-protection containers and closes its local artifact FD at10:42:10UTC. Independent case barriers find both owned containers, lobbies and state absent. Exclusive native/input ownership is released immediately. Both remote root0600 observer reports are removed after owner-only local retention; diagnostic directories are0700 and files0600. The recognized regional BIOS view and original media selection remain available.

The coordinator receives both exact failures and guard release before any additional native retry or source change. No such retry or change follows. The worker updates only ticket06, this existing research record and private diagnostics. It runs no build, suite, coverage, hooks, formatter, publication, activation or restart. Current hooks/types are supplied as passing by the coordinator; current full-suite/audit/final review remain unsupplied at this checkpoint. Criteria1/6 stay unchecked and the ticket is not Done.

Private factual handoff and original-criterion mapping includes exact normal reports, raw receipts, new captures, protection comparisons, executed observer source, bounded driver and resource-release receipts. The next owner must review the two acquisition failures before proposing any separately authorized new native attempt. The missing fact remains the original active-provider identity observation, not immutable timestamps for unrelated caches.

### Collector repair and bounded continuation, 2026-11-28 10:58 UTC

The next authorized tranche repairs only private acquisition code. The canonical selection contract is in `native_stock_lifecycle.py`: the accepted normal `gameStart` receipt names the selected media and admitted stock launcher; `_selected_emulator` requires the exact DuckStation executable and batch/nogui/media argv, and `_emulator_arguments` checks launcher ancestry. `EmulatorProbe.pin_emulator` additionally pins its direct stock child, while `observe_production_emulator` verifies ordinary production discovery. The external observer reads the existing pending receipt and compares that selected argv plus launcher PID/start against bounded candidate metadata. It does not call a production pin/registration API.

The provider collector indexes regular objects with `lstat`. Symlink records distinguish relative versus absolute targets and resolve them component by component beneath the actor's explicit namespace root, including absolute targets and `..`. Broken namespace targets remain explicit alias observations; they are not treated as required missing regular providers. Actual required mapped objects still need maps/map_files/root identity agreement and, for injected paths, a regular injected-source identity match. Missing required objects fail rather than being suppressed. No library content or computed digest is used.

Before native execution, Python3.14 controls exercise these actual stages with two temporary same-executable native children. The selected stock-shaped child and helper coexist; absent/not-ready/stale selection refuses correctly. A real file mapping joins maps, map_files, actor-root and source metadata. Actual regular and character FDs are observed. Relative/absolute aliases resolve in the fixture namespace, a broken alias is retained, and deletion of a required object refuses acquisition. Both children exit0 and are reaped; the pidfd observes exit and returns EBADF after close; the temporary tree is removed. These are throwaway local diagnostics, not maintained tests or GPU proof.

The sole conditional normal B OpenGL case then fails. The repair correctly selects the actual stock child while retaining a simultaneous `-version` helper's distinct argv/parent/start identity. It indexes188 injected-source entries and resolves all77 aliases in the actor namespace, avoiding the earlier host-root ENOENT. Four complete live prepublication samples are acquired. The last has15 mapped objects with matching maps/map_files/root identities, including native Qt Wayland and candidate-root615-named NVIDIA objects. None matches an injected-source regular identity, and no actor render FD is observed. The kernel text reads570.195.03. The actor becomes nonlive before normal before-chord publication.

The normal CLI exits1 after51.47seconds. Its retained report names `native/docker-command` and evidence-collection unavailability, retaining selection/startup files but no final emulator probe, callback or runtime cleanup receipt. This sanitized failure does not identify why the actor became nonlive. No active-provider bracket, GPU identity, accepted render/input/stock exit, version incompatibility or collector causality is inferred. Vulkan is not attempted because GL is incomplete; no additional native retry is authorized in this tranche.

Independent host cleanup confirms owned container/lobby/state absence. Observer pidfd and artifact FD close; both image guards and the remote observer report are removed. Native/input ownership is released to the coordinator at10:56:26UTC. All current sampled protection groups and the selected local image/TAR agree. The122,479-file/1,659,128,125-byte suffix-limited survey remains separate from comprehensive account/home/recovery metadata, which is not observed. Historical false comparisons remain false; no unrelated Steam observation occurs.

The coordinator now supplies passing current-source suite/audit and stable hook/type gates. These do not fill the failed native supplement or final review. Ticket06 remains In progress with criteria1/6 unchecked. Compact private handoff records the shared acquisition stages, real controls, selected/helper identities, exact command/report pointers, failure limits and guard release. Any further actual attempt requires separately scoped authorization after review of this retained failure.

### Owned console and complete provider bracket, 2026-11-28 11:10 UTC

The authorized continuation reuses the unchanged selected-actor/source collector
and ticket07's actual-smoke-tested `owned-log-follower.py`. An observation-only
host hook calls the original `Coordinator.make_case`, starts exact-owner
console/events readers before creation, and returns the same unmodified case.
It changes no runner, mount, admission, application source or input timing.
The new event reader first passes a real local networkless auto-remove process
control: known exit17, exact create/start/die/destroy, verified image/owner and
independent absence. Unchanged provider/follower controls are read, not rerun.
Actual controls and invocation.

Docker documents exact label/type event filtering, JSON Lines formatting,
create/die/destroy/oom events and `die` exitCode. Its historical replay is limited
to256 events, so the reader starts before this case rather than trying to recover
the old failed container later.
[Primary event contract](https://docs.docker.com/reference/cli/docker/system/events/).
Both current streams retain94 exact-owner events from creation through removal,
including die exitCode0 and an exited-state inspection with ExitCode0,
OOMKilled=false and empty Error. Neither records oom or kill. Each console
retains3844bytes without truncation or deadline expiry. The events client's
`context canceled`/exit1 comes from our terminating that read-only client after
destroy, not from the application.

One normal B OpenGL case passes in31.68seconds, including its provider supplement.
Only then does the allowed independent Vulkan case run; it also passes, in33.45
seconds. Both remain on image `23058c62b405…`, build `51c10830…`, with no source
overlay, diagnostic registration, forced xcb, fallback or admission override.
The same selected actors match final active-renderer/input/exit reports, ordinary
stock Guide+Start down/up/neutral, launcher0 and original independent raw
gameStop receipts. Both runtime and host cleanup barriers pass. Newly reviewed
1280×720 frames show the selected guest's Loading screen, with a partly filled
GL bar and empty Vulkan bar, not title/gameplay or physical-client acceptance.

The unchanged collector takes90 GL and94 Vulkan samples, indexing188 source
entries and resolving77 namespace aliases in each case. Complete live endpoints
bracket normal before-chord publication and retain equal mapped-provider/render
identities. GL joins26 mapped objects, eight to injected sources; Vulkan joins24,
seven to injected sources. All selected maps/map_files/actor-root identities
agree. Actual570-named injected EGL or Vulkan implementation objects coexist
with separately recorded stock615-named mappings. Actor renderD128 FDs join
rdev226:128 to PCI0000:01:00.0, RTX3090/nvidia and570.195.03 kernel/firmware.
This supplies the missing active-boundary provenance observations. It is not an
atomic snapshot or an exclusive-provider-use claim, and those stronger claims
are not added as acceptance gates.

The preceding early actor loss is **not reproduced or explained**. Both current
consoles retain initialization warnings and a parent-display recvmsg connection
reset in their shutdown output, yet core/runtime cleanup and container exit0
complete. Those messages cannot identify the earlier failure. Its missing
contemporaneous console/exit/OOM/Error/final-probe record remains the precise
causal gap. No product defect, collector causality or source repair is established.
The original CLI1, four early samples and every historical false comparison
remain unchanged.

Both current protection comparisons pass all sampled files/resource/API/Pulse
groups and local selected-image/TAR equality. The survey's comprehensive-metadata
limits above remain. Both image guards and artifact FD release at11:08:11UTC;
native/input ownership is handed to the coordinator immediately, before this
read-only documentation. Both observer pidfds close and root0600 remote observer
reports are removed. Owned containers/lobbies/state are absent. Private methods,
captures/logs and remote protection archives remain intentionally retained; this
is not a claim of blanket remote cleanup. No global gates are rerun.
Private handoff and original-criterion mapping.
Ticket06 stays In progress for coordinator review of criteria1/6, not for another
unchanged native retry. Final replacement-image and operator qualification remain
separate.
