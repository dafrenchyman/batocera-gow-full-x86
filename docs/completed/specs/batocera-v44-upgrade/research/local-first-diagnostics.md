# Research: local prerequisites and scoped audio recovery

## Question

Which v44 experiment prerequisites can be proven in local Docker without Wolf or host input/GPU devices, and is the remote baseline healthy enough for a native continuation? Local success must not stand in for evdev, compositor, NVIDIA or streamed-session acceptance.

## Context

See [exploration](../explore.md), [resumed native trial](nested-trial-resumption.md) and [session contracts](session-contracts.md). The user authorizes scoped Wolf/PulseAudio recovery and subsequent bounded native experiments when necessary. Product implementation, publication, configuration/profile changes and persistent-userdata migration remain unapproved.

Subsequent status: the user restarted Wolf again and authorized obsolete project-artifact cleanup. [Disk cleanup](disk-cleanup.md) records reclaimed local/remote space and independently verified healthy idle audio after that restart. The active-use refusal and failed audio below describe the earlier investigation, not the current baseline. The restart did not establish a repaired compositor teardown path.

The outcomes below describe the historical prerequisite and audio investigation, not current service admission.

## Method

Two independent tracks: read-only remote diagnosis gated recovery on fresh activity/ownership checks; local disposable Docker probes exercised the corrected stock image `sha256:0cffe2e0dfc212197d185fe72497c8e5184c05fa05cc8bc1de8dc7db04a7710f`. Local containers used a read-only stock root, private writable state, no network, no host input/uinput/GPU binds and no privileged mode. Device controls used permitted null character nodes, not real input devices. No permanent application tests or product edits were made.

The parent independently ran the remote read-only health probe and checked absence of the exact local probe container after the workers released ownership.

## Evidence

Local probes exercised actual stock imports, writable-runtime permissions, private-bus policy and null-device admission. Independent closure found the owned local container absent. Remote reads found Wolf running with one session and lobby, Pulse stopped, an invalid socket-path directory and failed protocol health. Recovery therefore did not proceed.

## Findings

### Useful local proof

- Stock Python 3.14.5 loads actual evdev native extensions, pyudev, uvloop, dbus_fast, stock hotkeygen/evmapy and Pillow. The actual asyncio loop and libudev context work.
- Corrected private writable-runtime layout works for the broker and capability-free UID0/UID1000 roles while writes to the stock root fail read-only.
- The original input tmpfs option string produces a `nodev` mount locally. With the unchanged EventNode helper and a permitted null character node, open fails EACCES. Adding `dev` to that private tmpfs permits the same open. This is a demonstrated experiment-envelope defect and a candidate explanation for the remote event9 failure; the earlier remote mount flags were not captured, so that causal attribution is not proven.
- Stock dbus-daemon rejects the original private bus XML because `<allow user="root"/>` is inside a per-user policy although it is a bus-global connection rule. Moving that rule to the default policy makes the diagnostic private bus start. Capability-free UID0 can acquire the stock name; UID1000 authentication is rejected with unchanged stock hotkey policy.
- Actual stock context/GetDetails ABI serialization works. The real hotkey daemon was not instantiated or exported: its constructor requires UInput. There was no fake daemon/readiness substitution.
- Optional Python `sdl2` import fails to discover SDL2 with its environment unset. The experiment receiver's actual absolute-path ctypes SDL2 load succeeds. These are distinct paths; neither proves a window renders.

### Recovery is blocked, not complete

Fresh and final observations find an active session, Steam lobby and unrelated Steam/UI containers. No service was restarted and no ownership changed.

The failed Pulse replacement's retained startup stderr says `mkdir: cannot create directory '/root/.config': No space left on device`; failure occurred before PulseAudio launched. Current root filesystem reports 100% usage, approximately 345 MiB available, with 8% inode usage. That does not reconstruct exact capacity at the failure or authorize broad deletion.

The shared runtime directory belongs to UID/GID1000 while Wolf runs UID0. Installed Pulse initialization recursively chowns its runtime subtree to its configured UID/GID1000. This demonstrates a current mechanism, not the first actor responsible for ownership. A blind chown/restart would not be a verified repair. The basename intended for `pulse-socket` is currently a directory of unestablished ownership provenance, not a Unix socket. Real `pactl` protocol checks fail. The NVIDIA/Smithay teardown crash remains unattributed.

Remote baseline/final comparisons preserve configuration bytes/metadata/xattrs, API profile hash, container state/configuration/mounts and runtime-directory metadata. Production userdata/library contents were not inventoried or frozen; none were written or newly mounted by this investigation.

## Dead Ends / Failures

Do not replay the known invalid bus policy or nodev input mount. Do not treat successful imports, bus-name acquisition, ABI serialization or null-device opens as input delivery or stock daemon acceptance. Do not restart Wolf around active sessions, remove the unknown socket-path directory, recursively chown the shared runtime tree or prune Docker to make room.

## Reusable Artifacts

Recreate the finite health method from actual service state, activity APIs and explicit Pulse protocol queries. Use independently owned disposable containers for stock imports, bus-policy and mount-permission controls. Remove those containers and nodes afterward; these controls are not a permanent application test suite or proof of input delivery.

## Decision Impact

Local-first checks are useful and exposed additional defects in our temporary setup independently of Wolf. Resolve these prerequisites before another native attempt. Native continuation is authorized but currently blocked by active remote use and unhealthy audio. A safe recovery still needs an idle baseline, sufficient capacity, and an ownership-proven narrow treatment of the shared runtime/socket path. No broad cleanup is authorized.

## Follow-Up Questions

1. Obtain an idle Wolf interval without terminating unrelated activity; re-evaluate capacity and exact recovery authority then.
2. Establish a narrow recovery for the failed Pulse startup and invalid socket path without recursive shared-runtime ownership changes.
3. After baseline recovery, use corrected private tmpfs and bus configuration in a bounded input-device probe before rendering/focus acceptance. Real cgroup admission, UInput, stock daemon delivery, libinput seat admission, native/X11 rendering, streamed audio and teardown remain unproven.
