# Research: disposable nested LabWC trial

## Question

Can the verified stock v44 LabWC run nested on the configured Wolf compositor with GPU rendering, correct stream dimensions, native/X11 focus transitions and exactly-once final hotkey delivery?

A trial refused before launch is inconclusive about this architecture. It must not be recorded as a rendering/input failure or a successful qualification.

## Context

The [owning exploration](../explore.md) selects nested stock LabWC as the first design to investigate. The user explicitly authorized one bounded disposable trial, including local temporary image/harness preparation, transfer, owned scratch state and owned cleanup. Existing sessions, profiles, configuration, registry, services, userdata and libraries must remain untouched. Unrelated activity blocks native execution; stopping it to make room is not authorized.

Prerequisites and known constraints are in [packaged display](packaged-display.md), [host environment](host-environment.md) and [session contracts](session-contracts.md).

This record preserves the initial busy-host refusal. [Resumed execution and infrastructure incident](nested-trial-resumption.md) owns later findings after the operator restart; its recovery decision supersedes the idle-window resume point below.

## Method

Resolved explicit `.env` using the existing immutable settings/SSH configuration. Used the maintained `SSHTransport` and unmodified `native_remote.py` helper for the read-only `snapshot` operation. Its Docker/API discovery ran with finite deadlines and returned filtered discovery fields rather than raw configuration or environment.

The snapshot reported three sessions, one unrelated Steam lobby and running Steam/UI application containers. Refused native execution under the agreed isolation boundary. Did not create a lobby, connect to an existing application's display, transfer an image/harness, allocate remote scratch state, inject input or launch a remote process/container for the trial. Did not stop or alter unrelated resources.

Completed the independent local-only preparation while the host gate was blocked. This is not a trial execution:

- Revalidated the cached compressed image SHA256 and both extracted SquashFS hashes.
- Reused an existing builder image in a uniquely owned networkless, read-only-root container to export the two unchanged root layers as metadata-preserving tar streams. Only the layer input files were bound read-only, with the newly owned output directory writable. Rejected non-directory layer collisions and validated archive safety before exact-layer Docker loading.
- Constructed a uniquely tagged local stock-root image with inert Python entrypoint, no automatic stock startup and no project runtime adapter. This is an experimental root image, not a normal production image with complete boot/SHARE integration or full preservation qualification.
- Prepared a temporary bounded nested-LabWC display harness with fresh inner socket/home/config, actual stock output queries, real native/X11 SDL2 GLES2 receivers, focus observation, captures and process teardown. It bypasses stock physical-display launch/autostart. It does not implement or claim the final stock hotkey semantic chain.
- Exercised all four harness `--help` commands using the workstation interpreter. Each returned zero and printed usage without loading stock libraries or launching stock code. Independently inspected the image ID, root layer digests, entrypoint and empty Cmd, and queried the temporary builder's absence.
- Queried only this trial's exact remote container name, ownership label and image tag. All three absence queries returned zero with empty results. No remote cleanup operation was necessary because no trial resources had been created there.

No stock application or binary was executed, no native trial ran, and no application tests/linters/formatters were run for this research. Local builder execution, Docker image loading/inspection and stdlib CLI help were the exercised preparation paths.

## Evidence

### Isolation gate

Read-only discovery observed:

- `session_count: 3`.
- One unrelated Steam lobby with zero connected sessions. Zero connected sessions does not make a retained lobby safe to stop or ignore.
- One running Steam application container and three running Wolf UI containers, independently of the Wolf infrastructure.

The snapshot also includes historical exited containers. Those were not cleanup targets. No private profile/home route was used for trial execution.

### Prepared local stock-root image

| Field      | Observed value                                                            |
| ---------- | ------------------------------------------------------------------------- |
| Image ID   | `sha256:33bdb090e21bc64f8c6ec33ea66b32f7089f448a7ac711e4045f27d26ccc37f8` |
| Image size | `12882683813` bytes                                                       |
| Entrypoint | `["/usr/bin/python3"]`                                                    |
| Cmd        | `[]`                                                                      |

The exported image was inspected for version/architecture, layer layout and inert startup configuration. The temporary builder container is absent. The local image and its two root tar streams remain for the authorized pending trial; no unrelated local image or cache was removed.

### Harness preparation and limits

The display probe separates connection setup, trial coordination, compositor session and SDL receiver roles. CLI help succeeded for each role; runtime behavior remained untested.

The harness has a default 90-second runtime bound and requires an independent parent watchdog and ownership-checked cleanup. Its actual stock rendering path has not executed. Its NVIDIA runtime example is not a verified command for this NixOS/Wolf host; the existing Wolf driver-injection contract must be established before selecting mounts/loader variables. No production socket or guessed stream dimensions may be substituted.

The prepared harness can observe keys from an externally supplied parent seat, but that is not final hotkey proof. Actual v44 asynchronous hotkeygen/system-bus startup, the stock semantic producer, pinned final-device admission into the inner seat, held-release/removal behavior and duplication prevention remain separate input work before the promised trial can claim those checks.

Independent remote discovery established absence by exact trial container name, owner label and local-only image reference on the remote host. No remote trial state directory was allocated or transferred by this attempt.

## Findings

Initial-attempt outcome: **blocked before native launch by unrelated host activity**. The local image and display-harness preparation were observed; no nested runtime result was established in this attempt. [Resumed execution](nested-trial-resumption.md) subsequently reached an input-admission failure and infrastructure incident, still before LabWC rendering.

The agreed non-interruption boundary worked. The native attempt must resume only after fresh discovery establishes safe isolation. Existing authorization remains limited to the same bounded disposable experiment; this refusal does not authorize stopping other users' sessions, widening device exposure or production deployment.

## Dead ends / failures

The isolation refusal is not a LabWC or NVIDIA failure. No runtime fallback, renderer switch or repeated native attempt occurred. No retry loop is watching the host.

The local display harness is not a finished stock hotkey integration. Do not count its optional F9 observations or `passed-display-only` result as final keyboard success. Host activity prevents the actual rendering/input experiment, not just its acceptance report.

## Reusable artifacts

The reusable method is metadata-preserving stock-layer export followed by an inert experimental image and a bounded, ownership-scoped display probe. The local preparation did not execute stock graphics or final hotkey semantics. Reconstruct disposable controls from these requirements rather than depending on the historical image or harness.

## Decision impact

Keep the selected nested-LabWC design unqualified and the trial pending. No specification or ticket implementation contract should present this preparation as a working cutover.

The initial attempt required an idle host and completed reachable local image/display-harness preparation. The operator subsequently restarted Wolf and [resumed investigation](nested-trial-resumption.md) supersedes that prerequisite with an infrastructure-recovery decision. No permission to terminate unrelated activity is implied.

## Follow-up questions

- When can the configured Wolf host be made idle through normal operator/user actions? Resume with fresh discovery, never by automatically stopping current sessions.
- Which verified existing NVIDIA injection/loader arrangement will the disposable stock-root container use?
- Which owned final-device-to-inner-seat route will preserve stock v44 hotkey semantics exactly once, including held removal? This remains a required experiment contract, not permission to create a permanent input abstraction.
