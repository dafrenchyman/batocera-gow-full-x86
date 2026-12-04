# Research: stock input without a Wolf display lobby

## Question

Does the corrected disposable container admit owned input and deliver the unchanged stock pad-to-MENU-to-SPACE route without risking the known Wolf compositor teardown path?

## Context

See [local prerequisites](local-first-diagnostics.md), [disk cleanup and healthy baseline](disk-cleanup.md), [Wolf teardown review](wolf-teardown.md) and [exploration](../explore.md). Native input-only experimentation is authorized. No Wolf lobby/session, outer Wayland connection, graphics/driver mount, production userdata or local host input device is part of this probe.

## Method

Reuse the exact verified corrected stock image and canonical SAVE. Fresh remote baseline requires idle Wolf, real Pulse server/sink/client responses and unchanged configuration/profile/input/service identities. Use a private read-only-root container, explicit `dev` private input tmpfs, seven existing broker capabilities, only uinput and the existing dynamic input rule. Producers remain capability-free. Stock sources/maps/policy remain hash-pinned.

Two bounded remote attempts preserved the original failure, then added diagnostics without relaxing assertions. Parent subsequently inspected source and ran local networkless no-device tests of the newly identified monitor prerequisite. These used no input/GPU devices or capabilities. No product implementation or permanent test suite was added.

## Evidence

The two remote attempts tested real pad admission and private notification, then independent local controls isolated libudev subscription and bundled-daemon behavior. Subsequent remote attempts corrected stock action conversion and private-bus requested replies. Outcomes, failures and closure are summarized below; no saved helper is required to understand them.

## Findings

### Remote admission passes; notifications fail

The explicit `dev` mount permits actual owned-pad evdev admission, creator/device identity checks and unchanged stock joystick classification. All 34 stock source/map/policy hashes and seven writable-runtime prerequisites pass. The earlier event-node EACCES is not observed in these corrected attempts.

The first attempt stops at private udev notification; cleanup masks the original missed-add exception with missed-remove. The second preserves both errors separately. The real sender exits0 and reports `Message sent`, but the monitor sees no events. Its protocol15 listener reports multicast group mask0.

Semantic evmapy, hotkeygen and private D-Bus owner/client association are not reached. MENU/SPACE pairs, neutral final state and held-source/final behavior do not pass. No display/graphics assertion is made.

Both owned containers, transferred archive, loaded research image, root/helper copies and owned kernel input resources were removed. Worker comparisons preserve actual Pulse protocol health, infrastructure identity/PID/StartedAt/configuration/mounts, configuration metadata/xattrs, API profiles, nine host input identities and runtime socket identities. Parent independent verification is required separately from worker assertions.

### libudev subscription gate identified locally

[systemd v251 device_monitor_new_full](https://github.com/systemd/systemd/blob/v251/src/libsystemd/sd-device/device-monitor.c#L122-L149) selects no multicast group when `/run/udev/control` is absent and `/dev` is not devtmpfs. It deliberately disables udev events in containers lacking supporting infrastructure.

The actual stock libudev251 local control observes group0 without that path and group2 with a private synthetic socket present. The socket is removed afterward. This proves the gate, not event delivery or a working udev service. It must not become a fake control/readiness endpoint in the integration.

### Actual bundled private service works without devices

The stock listing includes `/sbin/udevd`. An actual local foreground daemon starts in the read-only-root, networkless container with private `/run`, all capabilities dropped and no input/GPU devices. Its log identifies eudev3.2.14, while the Python consumer reports libudev251. Do not assume identical CLI/library versions.

The first control probe fails because bundled `udevadm control` does not support `--ping`. Its actual help lists `--stop-exec-queue`; a corrected run successfully sends that real control request, observes a live daemon and group2 monitor, then terminates/reaps only that daemon. Both disposable containers are absent. No input events or stock hotkey daemon ran locally.

### Remote real-private-service continuation

The separate bounded continuation starts the actual stock private udev daemon and completes a control request before monitor creation. The queue is stopped; the broker still owns initialized records and fake-udev notifications. No host udev socket, physical input directory or graphics device is exposed.

Actual pad add/remove notifications now arrive on the private monitor, with group2 and matching device/properties. The attempt then stops before semantic-producer readiness: evmapy rejects the experiment's directly copied template action metadata as `unknown action parameter 'description'`. This is another temporary configuration-generation defect, not a changed stock shortcut or proof of input-route success. Cleanup passes and preserves service/config/profile/input/socket identities and Pulse protocol health. The transferred archive, loaded image and owned root/container are removed.

The bundled generator's `_keys_action_to_evmapy_action` removes description metadata while converting template actions. Actual local invocation preserves hotkey+b-to-MENU and the other stock triggers/targets. The next experimental helper uses this stock conversion without patching maps or parser; the earlier failure remains a failure.

The stock-conversion attempt is preserved. It creates and admits the real semantic and final devices. Stock hotkeygen logs the frontend context and MENU-to-menu association, and the bus client resolves the actual service owner. GetDetails then times out because our private-bus policy rejects the daemon's requested method return to the client's unique name. This is an experiment-policy failure, not stock hotkeygen output acceptance. Cleanup and protected-state checks pass again.

A local no-device private-bus smoke proves narrow root-only requested method-return/error permissions. It uses a separately named diagnostic service, not a fake stock daemon, and receives an actual reply without rejection logs. The next copied experimental policy adds only these requested-reply permissions. Stock hotkey policy and client UID restrictions remain unchanged.

### Corrected stock input route passes

The corrected bounded attempt passes input-device acceptance and cleanup with the real private stock service, stock action conversion and narrow requested-reply permissions. GetDetails binds service owner `:1.0` to PID17/UID0, frontend menu code57 and the exact owned semantic device. The private-bus rejection log is empty.

Three normal cases each observe exactly one MENU139 press/release followed by one SPACE57 press/release and neutral final state. Held semantic-source removal yields one final release; stock-send held-final removal yields the expected release/removal transition. All eight cases pass with an owned virtual pad and real kernel/stock modules. Physical-controller and application-receiver acceptance remain unproved.

Cleanup removes the owned container, loaded image, transferred archive and remote helper/state root. Before/after comparisons preserve configuration/profile/input/socket and infrastructure identity, PID, StartedAt, configuration and mounts. Actual Pulse protocol health passes.

Independent parent closure checks all four experiment roots/tokens, research-image absence, nine original input identities, protected state, zero sessions/lobbies and actual Pulse health. Every check passes. No lobby, renderer, service restart, production home or media mount occurred.

## Dead ends / failures

Do not treat sender exit0 as observed monitor delivery. Do not suppress notification assertions, patch the stock libudev container gate or fabricate `/run/udev/control` service readiness. Do not infer actual daemon event processing from monitor subscription alone. Keep eudev CLI and libudev version distinctions explicit.

## Reusable artifacts

Reuse the demonstrated sequence: real private stock udev with a control roundtrip, stock template-action conversion, narrow requested-reply policy, exact owned-device notification and final-event observation. Use the selected image directly; do not require a historical saved archive or copied experimental helper.

## Decision impact

Actual input admission, private notifications, stock semantic/final delivery and bounded held-device removal pass in the no-graphics arrangement. The real private stock daemon and stock action conversion are demonstrated experimental choices, not approved production architecture. Private bus policy must support requested replies as well as name acquisition. The user selects existing Wolf with concurrent unrelated use permitted for the next graphics trial; application delivery, focus, resolution, streaming, physical controllers and gameplay remain unproven.

Ticket 04 now integrates the researched private stock udev lifetime into the normal source supervisor, with capabilities removed, a real `--stop-exec-queue` control roundtrip, refusal of any preexisting endpoint and finite owned cleanup. the historical diagnostic record preserves group 0 without the service; `current-stock-udev-01.json` observes group 2, all five capability sets zero, NNP, existing-endpoint refusal and two successful starts/cleanups under actual stock 3.14.5. No devices or display ran in those local probes. The broker remains initialized-record/notification authority; no host/global udev or shared fake-udev source changed. Separate current-source probes verify the stock hotkey daemon's app-UID confinement even with inherited/ambient/keepcaps state, and the nondumpable parent-seat relay's same-UID descriptor protection. Current packaged native input/focus/withdrawal acceptance remains unobserved; the historical UID-0 experimental hotkey owner above is not the current architecture's command authority.

## Follow-up questions

The user chooses the existing Wolf instance rather than a second temporary stack and removes the idle-only requirement. Do not deliberately stop unrelated family sessions/apps. Continue owned-resource and health checks, prove actual graphics/receiver delivery next, and preserve the known outer teardown risk as unresolved rather than asking for this target choice again.
