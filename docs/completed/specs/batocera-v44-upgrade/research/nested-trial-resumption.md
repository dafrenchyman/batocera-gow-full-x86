# Research: resumed nested trial and infrastructure incident

## Question

After the operator restarted Wolf, can the authorized disposable nested LabWC trial reach actual NVIDIA rendering, correct output dimensions, native/X11 focus and exactly-once stock shortcut delivery while preserving existing infrastructure?

## Context

This resumes [the initial busy-host refusal](nested-trial.md) under the same [owning exploration](../explore.md). The operator's restart is reported fact. Fresh discovery established safe isolation for the authorized attempt; it was not a request to restart services ourselves. Product implementation, publication, persistent state migration and unrelated service changes remain unauthorized.

Subsequent status: the user has since authorized scoped Wolf/PulseAudio recovery and necessary bounded native continuation. [Local-first diagnostics](local-first-diagnostics.md) records the later local successes/failures, actual failed Pulse startup evidence and current active-use blocker. The observations below retain the original attempt's results; its permission questions are not still awaiting an answer.

**Later payload disposition, 2026-11-28:** The corrected `0cffe2e0…` SAVE described below is now deliberately retired under expanded obsolete-experiment cleanup permission. Observed removal and limits retain its identity and method without promising exact binary restoration. Do not execute the historical reload instructions as though that archive still exists. Current normal D, official inputs, compact research and protected migration/production recoveries are unaffected.

## Method

Parent-owned maintained discovery after the reported restart returned zero sessions, zero lobbies and only Wolf, Wolf manager and PulseAudio infrastructure. Preparation and execution then used exclusive remote mutation ownership, private per-attempt labels/state, finite transfer/runtime deadlines and independent post-cleanup verification. No production home, ROM/BIOS library or persistent profile/configuration was mounted or edited.

### Image export prerequisite and correction

The original local test image passed metadata inspection, but its first actual Docker SAVE failed with `could not verify layer data` for secondary layer `sha256:f755b6e45a21cba4f1cb9825b10cf0a6f183f349c9c36cb4d3e1b9f85f90c314`. No image was transferred or native rendering attempted at that stage. Allocated remote scratch state was ownership-cleaned; the failed save and owned cleanup did not establish a rendering result.

Investigation found eight GNU PAX sparse 1.0 members in the secondary root tar. Docker 27.5.1 uses tar-split 0.11.5, whose sparse reader cannot reconstruct the original sparse encoding byte-for-byte for layer DiffID verification. Archive/member comparison and the pinned tar reader explain the serialization mismatch. This is not evidence that stock file data was corrupt or that the Docker store was manually altered.

Regenerated only that secondary archive from the verified stock SquashFS, preserving metadata-capable PAX settings but omitting `--sparse`. Reused the original main tar unchanged and retained layer order. Actual corrected Docker SAVE passed. Full stock-vs-saved inventory compared 121,657 paths with zero stock changes/additions, including contents, types, modes, owners, nanosecond mtimes, symlink spellings, hardlink groups and xattrs/ACLs where present. Original failed image and evidence were preserved, not relabelled as passing.

Corrected experimental root image:

- ID `sha256:0cffe2e0dfc212197d185fe72497c8e5184c05fa05cc8bc1de8dc7db04a7710f`.
- Content-addressed gzip SAVE, 5,295,777,252 bytes.
- Exact saved archive transferred, remote full hash verified before Docker load, then exact image/config/layer identities verified. This remains an experimental stock-root image, not production-image qualification.

### Stock input arrangement preparation

Actual stock v44 files established asynchronous hotkeygen, root-only system-bus policy and the normal stock controller `hotkey+b -> KEY_MENU -> emulationstation menu -> KEY_SPACE` route. The original F9-only observer was insufficient.

A local no-device sandbox probe proved the actual bundled libseat can open/enable/close an embedded non-VT seat as UID1000 with zero capabilities. It did not prove event-device admission or a compositor/input path. Detailed static results are in `input-contract/` and `seat-arrangement/`.

Prepared a complete temporary stock-input experiment using the existing project's disclosed root-broker authority, private system bus, creator/process/sysfs pins, private initialized udev data, final-only seat0 and mixed Wayland/libinput. Stock maps remain unchanged. The intended receiver observes SPACE, not a substituted shortcut. Parent compositor seat globals are filtered from the borrowed outer protocol so parent input cannot masquerade as final-device delivery. These are prepared mechanisms, not passed runtime contracts.

Selected broker authority was exactly CHOWN, DAC_OVERRIDE, SETGID, SETUID, NET_ADMIN, SYS_PTRACE and MKNOD, with only `/dev/uinput` and the existing-pattern `c 13:* rwm` dynamic rule. App/display roles are intended cap-free UID1000. No broad host `/dev/input`, physical DRM card, global seat, host bus, SYS_ADMIN or privileged container was introduced. The trusted broker's wildcard/minor-reuse risk remains explicit.

### Disposable envelope correction

The first recovered-image container exited during our broker's private runtime setup with `OSError: [Errno 30] Read-only file system: '/var/run'`. No input device or LabWC had started. Its envelope incorrectly assumed stock `/var/run` resolves to `/run`. This setup failure is preserved under `native-recovered/`, not counted as a compositor/input rejection.

A read-only launch review also identified cap-free root producers could not traverse UID1000-owned mode0700 `/trial-scratch`. The revised disposable envelope explicitly mounted private writable `/var/run`, kept producer work beneath root-owned `/run`, and asserted seven actual writable tmpfs prerequisites while retaining the read-only stock root. No stock path or payload was patched. The correction changed the disposable envelope, not stock code.

## Evidence

### First real input-admission failure

The corrected-envelope attempt used one temporary lobby and one stock-container start, with no container restart, renderer switch or fallback. Negotiated outer dimensions were 1280x720. Writable-runtime assertions and all 34 pinned stock source/map/policy hashes passed.

The first actual owned-pad admission then failed:

```text
PermissionError: [Errno 13] Permission denied: '/dev/input/event9'
```

No device registration completed, and LabWC did not start. The exact permission failure's cause remains unresolved; it must not be suppressed or treated as proof that all nested input designs fail. NVIDIA rendering, native/X11 surfaces/focus, output queries, SPACE delivery and held-source/final-removal assertions were not reached. No screenshot was possible because no compositor surface existed.

### Infrastructure-preservation failure

During normal ownership-scoped lobby teardown, Wolf emitted an NVIDIA EGL/GLES/Smithay stack trace and exited with code11. Docker events record lobby stop at `03:08:51.063` UTC followed by Wolf die at `03:08:51.399964` and automatic restart at `03:08:51.503139`. The existing Wolf container ID stayed the same, but PID and StartedAt changed. Image/config/HostConfig and canonical mounts remained unchanged. The exact causal defect has not been established; this timing and stack trace are not a repaired-cause claim.

Restarted Wolf then logged PulseAudio access denial and replaced the previously running `WolfPulseAudio` container. The replacement exited1 and `pulse-socket` was absent. Retained Wolf logs include:

```text
XDG_RUNTIME_DIR (/tmp/sockets) is not owned by us (uid 0), but by uid 1000!
[PULSE] Unable to connect, Access denied
Starting PulseAudio docker container
Container WolfPulseAudio already present, removing first
```

These logs identify an ownership-related connection failure, not proof of which earlier actor set the directory owner or the minimal safe repair. No service restart/repair was issued by the experiment scripts. The infrastructure lifecycle side effect still violates the preservation goal and cannot be waived merely because our direct commands targeted owned resources.

### Cleanup and preserved state

The runtime owner removed the exact owned trial container, lobby, pinned runner, socket, image, remote archive/state and private tmpfs. Parent independently reran a read-only owned-resource absence verifier after remote mutation ownership was released. It returned zero and confirmed:

- Trial container/lobby/image/state/socket absent, no container bind still using the owned state.
- Private container scratch gone and host input sysfs identities unchanged.
- Zero sessions and lobbies; only Wolf and Wolf manager running.

Config bytes/inode/mode/ownership/xattrs and API profile hashes matched the recorded baseline. No persistent userdata or library was mounted or modified. Infrastructure preservation did not pass because of the Wolf restart and failed audio replacement.

An earlier outer-lobby preparation guard had also rejected a reused stale socket basename before a stock container started. That refusal was preserved and replaced with inode/peer-credential ownership checks, not a rendering retry. Wolf's normal owned-lobby cleanup removed reused `wayland-7`; initial name-only records cannot establish the previous inode/listener identity. Other socket basenames remained unchanged. An apparent mount-hash change was list ordering; canonical full mount comparison matched.

Independent parent verification confirmed owned-resource absence.

## Findings

The resumed investigation produced a conclusive negative result for the tested input-admission arrangement and a separate infrastructure-preservation failure. It did not test LabWC rendering or establish that the nested architecture works or is impossible.

The packaging/export prerequisite is repaired and stock-root preservation/export is observed. The ephemeral runtime mount prerequisite is also repaired. Neither repair grants display/input acceptance.

At the end of this attempt, further native experimentation paused pending a scoped recovery decision. The user subsequently authorized recovery and necessary bounded native continuation. [The follow-up investigation](local-first-diagnostics.md) made no remote changes because sessions/apps were active and audio was unhealthy. Broad input permissions, compositor fallbacks, unrelated service changes and product implementation remain unauthorized.

## Dead ends / failures

- Do not repeat the original sparse archive export or interpret metadata inspection as export-integrity proof. The corrected actual SAVE plus full stock inventory is the useful result.
- Do not infer stock `/var/run` topology from generic Linux expectations, or place cap-free root producers beneath another user's private mode0700 parent.
- Do not catch the event-node PermissionError and skip the required owned device to make startup pass.
- Do not count readiness/source hashes as actual hotkey delivery, or parent input as stock-final-keyboard proof.
- A normal owned Wolf lobby stop was not infrastructure-safe in this attempt. More trial execution is unsafe until the incident is understood and services are restored under explicit authorization.

## Reusable artifacts

The reusable findings are the stock-root reconstruction correction, input-admission and mount prerequisites, pre-render failure and separately observed infrastructure incident documented above. The corrected experimental SAVE was deliberately retired on 2026-11-28. Reconstruct from official inputs if a new authorized experiment needs it; no exact historical binary restoration is promised.

## Decision impact

The attempt required infrastructure recovery before another native experiment, not a production architecture decision or specification. Recovery is now authorized; [follow-up diagnosis](local-first-diagnostics.md) records its current blockers. Preserve configuration, profiles, persistent userdata and unrelated services, and re-establish baseline health before further native tests.

## Follow-up questions

- Recovery and necessary native continuation are authorized. When can an idle baseline be established, and which narrowly owned actions resolve Pulse startup, shared runtime identity and the invalid socket-path directory?
- Local controls demonstrate nodev on the experiment's private input tmpfs and an invalid bus connection rule. Carry the corrected setup forward without claiming remote event-device acceptance. What uncertainty remains after a bounded real-device probe?
- Why did owned lobby teardown crash the installed Wolf/NVIDIA path, and what trial design can avoid risking infrastructure again?
