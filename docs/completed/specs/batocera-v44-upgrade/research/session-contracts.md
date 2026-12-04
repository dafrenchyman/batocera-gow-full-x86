# Research: Wolf and Batocera display-session contracts

## Question

Which static contracts distinguish direct Batocera Wayland clients on Wolf, nested stock LabWC, and a stock rootful Xwayland session? What must replace the current display and input bridge before its separately packaged Nix closure can be removed?

A source-level incompatibility is a useful negative result. Protocol support, a bundled executable, or a successful dependency inventory is not runtime qualification. This record recommends the next experiment, not a production session architecture.

## Context

The [owning exploration](../explore.md) selects official Batocera 44 x86-64-v3 and asks whether its bundled stack can simplify the existing integration. [Release research](release-options.md) identifies the candidate image. [Earlier Wayland research](wayland-integration.md) establishes the stock physical-display startup mismatch.

This investigation owns source and local-code research only. The parent investigation owns host observations; the separate image investigation owns download, hashing and extraction. No host, image or runtime result is claimed here.

## Method

On 2026-11-19:

- Read the exploration, both existing research records, README isolation rules, current application/tooling records and relevant repository standards.
- Inspected local session startup, privilege separation, input-source admission, XTEST delivery, native-device advertisement, DuckStation visual selection and diagnostic consumers.
- Read Batocera source at the existing research pin `1d988bbdedc1d99609891b666badcd5bf18c6e64`, resolved previously from `batocera-44`. Used its recursive tree to locate the actual helper and package paths.
- Resolved Wolf's default `beta` branch through its public API to `ac2461f68feda41fdc7a7c8e812b9ab4b80520b7`. Its Dockerfile pins `gst-wayland-display` to `016b4fc`, resolved through the plugin repository API to `016b4fc66d62b6a34c37169ecf6d511eef140d7c`. Inspected that plugin's protocol initialization, surface mapping and input handling.
- Read first-party Wayland, LabWC and wlroots documentation for rootful/rootless ownership, nested backends and output management.

Only local source reads and public HTTP requests occurred. No image handling, executable launch from stock, container, build, test, formatter, Git operation, remote action, registry operation or userdata modification occurred. The requested research document is the only repository write from this investigation.

The Wolf pin describes the source researched, not the installed Wolf instance. The Batocera release-tag pin is also not proof of the published image's precise source revision. Any difference found by the image or host investigation must be reconciled before applying these findings to those exact binaries. Live LabWC/wlroots documentation describes the upstream mechanism, not proof that every option exists in the image's library version.

Later installed-source reconciliation: [Wolf teardown review](wolf-teardown.md) identifies the deployed recipe at Wolf `ee271038da2b81c9e54c28c9daa7558692d415d6`, plugin `67b1183997fd7aaf57398e4b01bd64c4d2433c45`. It precedes the beta plugin below by 41 commits. Its source does not initialize the newer single-pixel-buffer or conditional DRM-syncobj managers, and it ignores later output VideoInfo updates. Treat the protocol list below as scoped to the researched beta pin, not the installed binary. Actual outer/inner registry observation remains required.

## Evidence

### Wolf implements a focused Wayland compositor, not the whole LabWC desktop contract

The [Wolf Dockerfile at the inspected commit](https://github.com/games-on-whales/wolf/blob/ac2461f68feda41fdc7a7c8e812b9ab4b80520b7/docker/wolf.Dockerfile) selects the plugin pin above. The [plugin's compositor initialization](https://github.com/games-on-whales/gst-wayland-display/blob/016b4fc66d62b6a34c37169ecf6d511eef140d7c/wayland-display-core/src/comp/mod.rs#L152-L305) constructs:

- Core compositor/subsurface and shared-memory support, `xdg-shell`, a seat with keyboard, pointer and touch, data-device support and `xdg-output`.
- Relative-pointer and pointer-constraints managers, presentation timing, viewporter and single-pixel-buffer support.
- Linux DMA-BUF support on the hardware render path. The render node, supported formats and renderer initialization still matter.
- Linux DRM syncobj explicit synchronization only when the hardware/render-node checks succeed. A source branch that can enable explicit sync does not establish that an installed compositor advertises it.

The initialization and handler set do not register wlr output management, wlr screencopy, layer shell, foreign-toplevel management, virtual-keyboard or virtual-pointer managers. `OutputManagerState::new_with_xdg_output` supplies ordinary output metadata; it is not the `zwlr_output_manager_v1` control protocol used by `wlr-randr`. The complete [handler directory](https://github.com/games-on-whales/gst-wayland-display/tree/016b4fc66d62b6a34c37169ecf6d511eef140d7c/wayland-display-core/src/wayland/handlers) and initialization delimit this negative source finding. It is not a live protocol inventory of the configured host.

The plugin's [surface-commit policy](https://github.com/games-on-whales/gst-wayland-display/blob/016b4fc66d62b6a34c37169ecf6d511eef140d7c/wayland-display-core/src/wayland/handlers/compositor.rs) initially configures unconstrained toplevels to the output size and fullscreen state, activates them, maps them at the origin and gives the new window keyboard focus. Its [xdg handler](https://github.com/games-on-whales/gst-wayland-display/blob/016b4fc66d62b6a34c37169ecf6d511eef140d7c/wayland-display-core/src/wayland/handlers/xdg.rs) handles popups and grabs. Its [keyboard policy](https://github.com/games-on-whales/gst-wayland-display/blob/016b4fc66d62b6a34c37169ecf6d511eef140d7c/wayland-display-core/src/comp/input.rs) intercepts Ctrl+Shift+Tab for window cycling and Ctrl+Shift+Q for close.

Those are concrete window-management rules, not an implementation of Batocera's LabWC rules. Frontend-to-emulator focus transfer, auxiliary windows, popup behavior and focus restoration after emulator exit require their own evidence. The plugin source also contains a pointer-enter race correction specifically discussing rootful Xwayland and nested gamescope. That correction explains why compositor identity matters; it does not prove the deployed plugin contains it or that another client is qualified.

### Stock v44 helpers expect LabWC services beyond basic Wayland rendering

At the Batocera pin, [`batocera-resolution.mk`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/core/batocera-resolution/batocera-resolution.mk) selects `wayland-labwc` whenever `BR2_PACKAGE_BATOCERA_WAYLAND_LABWC=y` and installs that variant as `/usr/bin/batocera-resolution`. It does not select the Xorg helper dynamically because an application has `DISPLAY`.

The selected [resolution helper](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/core/batocera-resolution/scripts/resolution/batocera-resolution.wayland-labwc):

- Uses `wlr-randr` to list outputs/modes, determine current resolution/refresh, select an output, change modes and rotate outputs.
- Uses `batocera-labwc-config --reconfigure` for window configuration and output-related changes.
- Contains physical DRM/EDID/HDR/VRR probes. Those are not evidence that Wolf exposes a physical-output contract to the application container.

[`wlr-randr`'s own source](https://gitlab.freedesktop.org/emersion/wlr-randr/-/blob/master/main.c) uses `zwlr_output_manager_v1`, rather than deriving a controllable output from core `wl_output`. [LabWC's integration documentation](https://labwc.github.io/integration.html#5-output-management) explicitly describes its use for LabWC output configuration.

The stock [LabWC configuration](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulationstation/batocera-emulationstation/wayland/labwc/rc.xml) includes output/focus rules, fullscreen rules for selected applications, per-application decorations, Alt+Tab switching and Alt+F4 closing. The stock [`batocera-labwc-config` implementation](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-labwc/batocera_labwc/cli.py) edits LabWC rules and requests reconfiguration. Openbox cannot consume those commands, and Wolf does not interpret that XML.

The selected [stock screenshot helper](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/core/batocera-resolution/scripts/screenshot/batocera-screenshot.wayland-labwc) invokes `grim`, normally against `batocera-resolution currentOutput`. [LabWC's documentation](https://labwc.github.io/integration.html#6-screenshots) identifies wlr screencopy as that capture mechanism. Neither the stock mode helper nor this screenshot path is satisfied merely by an application successfully drawing on Wolf's `xdg-shell`.

[INFERENCE] With the inspected Wolf plugin, direct applications using these stock helpers unchanged lack required compositor services. This is a bounded source-level mismatch, not a claim that every Batocera Wayland client fails to map a window. A direct route would require an explicit resolution/window/capture adaptation contract or a compositor providing the missing protocols. Do not hide the mismatch with fabricated resolutions or successful no-op commands.

### Nested LabWC supplies a different inner display server

[LabWC's manual](https://labwc.github.io/labwc.1.html) documents nested operation, a private listening socket, an explicit config directory and session-command lifetime ownership. Its [FAQ](https://labwc.github.io/faq.html#6-environment-variables) gives nested Wayland examples. [wlroots' environment documentation](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/master/docs/env_vars.md) defines `WLR_BACKENDS=wayland`, `WLR_WL_OUTPUTS`, `WLR_XWAYLAND`, and the difference between Wayland and libinput backends.

A nested design has two independent connections:

```text
Wolf socket -> LabWC Wayland backend -> LabWC's private Wayland socket -> native clients
                                            |
                                            +-> LabWC-managed Xwayland -> X11 clients
```

The outer compositor need not implement wlr output management for LabWC to offer it to inner clients. Inner outputs are virtual outputs, however. It remains unverified which modes the exact nested backend exposes, whether changing one resizes the outer toplevel as required, and whether it tracks the Moonlight-negotiated resolution rather than an unrelated default.

The prior research already established that stock `labwc-launch` unsets `WAYLAND_DISPLAY` and probes physical DRM. A nested experiment must bypass that physical launcher with an explicitly owned startup arrangement. It must also avoid starting the stock autostart and the project frontend twice. It cannot assume ordinary appliance init services run inside the application container.

Native clients would connect to the inner socket, not inherit the outer Wolf connection. LabWC owns its rootless Xwayland window manager, so Openbox must not also claim that rootless X server. [The official Wayland Xwayland architecture](https://wayland.freedesktop.org/docs/book/Xwayland.html#two-modes-for-foreign-windows) distinguishes this from rootful Xwayland, where a separate X11 window manager is valid.

### XTEST is a hard local dependency, not a generic Wayland input path

Local [`input_transport.py`](../../../../../src/batocera_gow/runtime/input_transport.py), especially `Source.acquire`, `handoff_sources` and shutdown handling, has responsibilities separate from drawing:

- Admit only pinned application-descendant uinput sources, track their creator descriptors/process identities and expose their exact event nodes.
- Recognize the final stock `batocera hotkeys` device and advertise stock-classified input metadata through [`udev_input.py`](../../../../../src/batocera_gow/runtime/udev_input.py).
- Forward only the final source's event descriptors to a restricted worker, revoke sources and preserve release/cleanup behavior.

[`input_worker.py`](../../../../../src/batocera_gow/runtime/input_worker.py) validates root-controlled session metadata, requires display `:0` and a private app-owned Xauthority file, opens an authenticated sink, then declares readiness. It has a bounded startup failure if that display never appears. Removing Xwayland without changing this contract does not leave an idle optional helper.

[`x11_input.py`](../../../../../src/batocera_gow/runtime/x11_input.py), `XTestSink`, loads libX11 and libXtst, opens the authenticated X connection, requires XTEST 2.1 or newer and emits fake key, button and relative-motion events. It does not submit events to a Wayland seat. The same module retains per-source holds and releases transport-owned state on removal.

[INFERENCE] XTEST injection into an Xwayland server cannot deliver shortcuts to a different native Wayland client. The [official Xwayland documentation](https://wayland.freedesktop.org/docs/book/Xwayland.html#architecture) explicitly distinguishes X11 clients from isolated native Wayland clients. Keeping an otherwise unused Xwayland alive does not make this worker a native-Wayland shortcut solution.

Wolf has its own input routes, but they are not automatically connected to application-created devices:

- [Wolf's display wrapper](https://github.com/games-on-whales/wolf/blob/ac2461f68feda41fdc7a7c8e812b9ab4b80520b7/src/core/src/platforms/linux/virtual-display/gst-wayland-display.cpp) submits keyboard/mouse messages to the compositor plugin and separately exposes an `add_input_device` path.
- The [plugin event loop](https://github.com/games-on-whales/gst-wayland-display/blob/016b4fc66d62b6a34c37169ecf6d511eef140d7c/wayland-display-core/src/comp/mod.rs#L445-L490) constructs a path-based libinput context and adds a device in response to an explicit `Command::InputDevice(path)`.
- The local publisher invokes fake-udev in the application container. It does not send that plugin command to Wolf or establish parent-compositor access to a newly created application-local event node.

Thus a fake-udev record or a readable final keyboard in the application container proves neither that Wolf's seat receives it nor that nested LabWC receives it. A Wayland-only nested backend normally gets keyboard input from its parent, not arbitrary local evdev nodes. A possible nested investigation can explicitly qualify an inner libinput route for admitted final devices, but must demonstrate exact device visibility and permissions, correct seat attachment, hotplug/removal and no duplicate delivery. Do not add a broad host `/dev/input` mount or a general privileged input interface to make the experiment appear successful.

In a mixed native/Xwayland session, compositor-side evdev delivery may also reach Xwayland clients. Leaving XTEST enabled for the same transitions could duplicate shortcuts. The experiment must identify one effective delivery path per receiver before proposing worker removal. Preserve stock evmapy/hotkeygen mapping semantics; replacing those mappings is not part of display simplification.

### The inspected release source changes hotkeygen's startup API too

The pinned release's [hotkeygen CLI](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/utils/hotkeygen/hotkeygen/hotkeygen.py) imports `Daemon` inside an asynchronous function and runs it through uvloop. Its [daemon](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/utils/hotkeygen/hotkeygen/daemon.py) requires `permanent` and `debug`, has asynchronous `run()`, exports a D-Bus service and still creates a final uinput device. [`paths.py`](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/utils/hotkeygen/hotkeygen/paths.py) retains the name `batocera hotkeys`. The shared [`Bus` implementation](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/python-batocera-common/batocera_common/dbus/bus.py) defaults to the system bus.

Local [`runtime.py:run_hotkeys`](../../../../../src/batocera_gow/runtime/runtime.py) instead expects `runpy.run_path(hotkeygen)` to expose a `Daemon` class with `_Daemon__handle_actions`, constructs it with only `permanent=True`, and calls `run()` synchronously. Its session startup creates a session bus. Source inspection therefore does not support reusing that adapter unchanged with the inspected release implementation. The actual image's wrapper/package layout and system-bus requirements must be compared before naming an exact repair. This is independent of which display architecture wins; it is not evidence of an observed image startup failure.

### What the existing bridge actually owns

| Responsibility                                           | Current local implementation                                                                                                    | Consequence of removal                                                                                                                                                                                                        |
| -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Connect to Wolf without loosening its socket permissions | `runtime.py:connect_wayland` and `_entrypoint` connect before dropping privilege and pass one `WAYLAND_SOCKET` FD to Xwayland   | Direct clients need safe individual connections. One connected Wayland FD cannot be shared as multiple independent client connections. Nested LabWC can be the single outer client and create its own app-owned inner socket. |
| Authenticated X server and readiness                     | `Session._run` creates a private cookie, starts rootful Xwayland with `-fullscreen -geometry`, then checks `xset q`             | A stock-binary substitution must support those flags, auth and geometry. A native design needs replacement readiness and worker metadata rather than pretending X11 still exists.                                             |
| Window manager and session ownership                     | `Session` starts Openbox, private D-Bus, hotkey process and frontend, supervises them and closes owned process groups           | Rootful Xwayland still needs an X11 WM. Nested LabWC replaces that WM, not the surrounding shutdown and stock frontend-restart contract.                                                                                      |
| Application backend selection                            | `Session` forces SDL X11, Qt `xcb`, `XDG_SESSION_TYPE=x11` and removes Wayland variables                                        | A native or mixed design must define toolkit selection per consumer. An environment-variable change does not establish that every stock emulator has or uses a Wayland backend.                                               |
| GPU-loader separation                                    | `runtime.py:nvidia_environments` builds different bridge/application library environments and private injected-driver selectors | Stock Xwayland/LabWC must use a deliberate stock/injected-driver loader arrangement. Removing Nix Mesa is not evidence of working EGL, Vulkan or DMA-BUF interoperability.                                                    |
| Runtime closure                                          | `host/build.py` selects Nix Xwayland, xauth, util-linux/setpriv and Mesa from `build-assets/bridge.nix`                         | Remove the closure only after every dependency has a qualified replacement. Dropping a display executable does not remove the privilege-drop requirement.                                                                     |
| Input and native keyboard discovery                      | Input supervisor, worker, XTEST sink and fake-udev publisher                                                                    | Removing XTEST is narrower than deleting the broker. Retain or replace device admission, hotplug, release and metadata responsibilities explicitly.                                                                           |

Sources are [`runtime.py`](../../../../../src/batocera_gow/runtime/runtime.py), [`host/build.py`](../../../../../src/batocera_gow/host/build.py) and [`bridge.nix`](../../../../../build-assets/bridge.nix). These are present implementation contracts, not proposed new abstractions.

### X11 assumptions extend into emulator adaptation and evidence

- [`duckstation_wrapper.py`](../../../../../src/batocera_gow/runtime/duckstation_wrapper.py) and [`duckstation_visual.py`](../../../../../src/batocera_gow/runtime/duckstation_visual.py) select a live X11 EGL visual and supply Qt's `-visual` argument for the maintained OpenGL route. That correction cannot be assumed applicable to Qt Wayland. A native route needs a deliberate disposition; do not carry X11 visual arguments across blindly.
- [`native_diagnostics.py`](../../../../../src/batocera_gow/runtime/native_diagnostics.py) opens authenticated libX11, inspects windows and captures with XGetImage. It does not observe native Wayland windows outside Xwayland.
- [`transport_probe.py`](../../../../../src/batocera_gow/runtime/diagnostics/transport_probe.py) requires authenticated `:0`, rejects application Wayland variables and uses an X11 receiver. A pass only covers its X11 receiver.
- [`emulator_probe.py`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py), [`host/native_integration.py`](../../../../../src/batocera_gow/host/native_integration.py) and [`host/native_remote.py`](../../../../../src/batocera_gow/host/native_remote.py) encode X11 visual/capture evidence and Xwayland/Openbox process identities. Architecture changes require matching acceptance/evidence changes, not deleting failing assertions or relabeling an old report.

## Findings

| Candidate                                   | Static advantage                                                                                                                                                 | Unresolved or incompatible contract                                                                                                                                                                                                                                        |
| ------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Direct native clients on Wolf               | Fewest display processes; inspected Wolf supports common xdg-shell, relative input and GPU-buffer mechanisms                                                     | Stock wlr output/mode helper, LabWC rule control and grim capture do not match the inspected Wolf globals. Native hotkey output is not delivered by XTEST. X11-only consumers still need an X server. Focus/lifecycle behavior differs.                                    |
| Nested stock LabWC on Wolf                  | Closest to the selected stock helper/window-management contract; can host native and LabWC-managed Xwayland clients behind one outer connection                  | Needs an explicitly nested launcher, owned inner socket/state, negotiated-mode behavior and a proven final-uinput-to-inner-seat path. Rootless Xwayland auth/lazy startup and mixed input must be reconciled with the worker or replace it. GPU compatibility is unproved. |
| Stock rootful Xwayland on Wolf with Openbox | Closest to current authenticated XTEST, X11 diagnostics and application assumptions; removes a separately supplied X server if stock binary/dependencies qualify | Does not adopt stock native Wayland semantics. The zen3 resolution/screenshot/window helpers still expect LabWC. Stock flags, dependency closure, xauth, setpriv and injected GPU behavior need evidence. It is not a drop-in `GOW_XWAYLAND` path change.                  |

The source-level conclusion is firm: no candidate justifies deleting the bridge and input transport wholesale. The source establishes concrete replacement work, not an unavoidable requirement to retain the Nix package forever. Actual stock file inventory, exact source correspondence, installed Wolf protocol globals and runtime behavior remain separate evidence gates.

## Dead ends / failures

- An initial raw URL treating `batocera-resolution` as an executable directly beneath its package directory returned HTTP 404. The release tree located `scripts/resolution/batocera-resolution.wayland-labwc`; use the package recipe to determine what gets installed.
- Do not equate Smithay's `OutputManagerState` with the wlr output-management protocol merely because both names contain "output manager".
- Do not reuse stock `labwc-launch` unchanged as a nesting recipe. Its physical-display setup was already disproved as that contract in the earlier research.
- Do not treat fake-udev publication in an app container as admission into Wolf's path-based compositor input context.
- Do not keep an invisible Xwayland server and count its XTEST events as native-client delivery. The receiver must demonstrate delivery through the chosen compositor seat.
- A stock Xwayland executable does not turn the zen3-installed Wayland mode helper back into the old Xorg helper.
- No runtime alternatives were tried or failed in this investigation. The failures above are source lookup failures or statically unsupported assumptions.

## Reusable artifacts

Use the commit-pinned public protocol, launcher and compositor sources plus committed consumer links above to repeat the static comparison. Host/image observations require their own scoped evidence and cannot be inferred from this source-only record.

## Decision impact

Recommend investigating nested stock LabWC first, while retaining stock Xwayland for X11 applications. It best matches the selected stock image's resolution and window-management contracts. The goal should be removal of the redundant Nix display closure when its remaining executable/library responsibilities are accounted for, not an unsupported promise of "no Xwayland" or "no input adapter".

Keep stock rootful Xwayland as a bounded comparison, not a silently accepted fallback. It preserves more local X11/input assumptions but needs a real disposition for the new stock Wayland helpers. Direct Wolf clients are useful as a narrow baseline; making them the complete Batocera session currently requires more explicit adaptations than nesting does.

This recommendation is [INFERENCE] from the inspected contracts. It is not an accepted architecture decision, implementation authorization or runtime success claim. The exploration owner must carry these constraints into the next design choice.

### Next bounded experiment alternatives

None of these runtime experiments is authorized by this research assignment. After the exact-image and host prerequisites are recorded, request separate authorization for one explicitly owned disposable session. Use independent scratch userdata, read-only content if any, no production-home reuse, no registry/deployment/config changes, named cleanup ownership and a short deadline. Do not execute stock clients merely because extraction was authorized.

1. **Recommended, nested LabWC contract trial.** Authorize one temporary Wolf session or equivalently isolated session on its compositor, with exact image and compositor identities recorded. Start the stock LabWC binary directly with one explicitly selected Wayland output, a scratch config directory and distinct inner socket, bypassing physical `labwc-launch` and its autostart. First enumerate outer and inner protocol globals and capture the inner `wlr-randr`/`batocera-resolution` query results. Then map one native receiver and one LabWC-managed X11 receiver, prove focus transfer and return, and compare inner dimensions against a single negotiated stream size. Exercise only a temporary final keyboard through the existing stock semantic chain, recording which seat/receiver gets each press and release, including removal while held. Start without a second injection path; any explicit inner libinput backend/device selection must remain limited to owned admitted nodes. Record Xwayland display/auth/lifetime separately instead of assuming `:0`. Stop and retain failure evidence on missing protocol, mode, auth, input or cleanup. Passing this trial establishes only the tested compositor/input contract, not frontend/emulator or human-controller acceptance.
2. **Comparison, stock rootful Xwayland trial.** Authorize one scratch session using only the stock Xwayland/xauth/privilege-drop dependencies confirmed by static inspection, the existing rootful launch flags, private cookie and Openbox. Prove authenticated readiness, reported XTEST version, one X11 receiver and release-on-source-removal at one negotiated size. Separately capture the stock resolution helper's actual behavior and its missing LabWC dependencies. Do not bypass that failure with a successful no-op or present receiver success as full stock integration. A later design must explicitly adapt or replace the affected helper calls before this route can be accepted.
3. **Narrow baseline, direct native client trial.** Authorize only outer protocol enumeration and one stock native-capable receiver on Wolf using an individual app-UID connection. Record actual toolkit backend, configured dimensions, focus and parent-delivered keyboard/pointer events. Check the stock mode helper as an explicit compatibility probe and record missing globals. Do not claim local hotkeygen delivery unless an independently scoped final-uinput-to-Wolf-seat route is authorized and demonstrated. This trial can establish basic native rendering/input, or reject it for the exact pair of binaries; it cannot qualify the full Batocera session or justify bridge deletion.

For each alternative, preserve actual return codes, bounded logs, protocol names/versions, process identities, backend selection and cleanup evidence under `output/`. Exclude cookies, environment secrets and private media paths. A single resolution/receiver pass must not become a claim about all stream sizes, emulators, GPU APIs, physical controllers, reconnects, audio or persistent-state migration.

## Follow-up questions

- Do the exact image files match the inspected release source, especially the installed resolution helper and hotkeygen startup API?
- Which protocol globals and plugin revision does the actual configured Wolf session provide? Parent-owned host inspection may identify binaries, but source identity alone does not replace a session registry observation.
- Does nested LabWC expose the required virtual modes and preserve focus between frontend, native emulator and X11 emulator at the negotiated stream size?
- Can an owned final hotkeygen uinput device reach the selected compositor seat exactly once, with correct removal releases, without broader device exposure?
- What container-local system-bus and stock hotkey service contract is actually required by the selected image? The existing session bus is not evidence of it.
- Which existing emulator corrections and diagnostic evidence contracts must change for native consumers? Keep X11 checks for remaining X11 applications rather than claiming they cover both display systems.

## Stock44 read-only frontend inspection

Read-only, network-disabled local inspection of image `sha256:046acc789298684e9378ebad8b1aa37340539121d36073274c21124b1ee5b44d` observed `/usr/bin/wlrctl` reporting `wlrctl v0.2.2`. `--version` and `--help` return 0. Help lists only the global help/version options; `toplevel --help` returns 1 with `Unknown toplevel action: '--help'`. Installed strings confirm `find`, `list`, `app_id`, `app-id`, `active`, `activated`, `focused` and the text format `%s: %s`. These observations agree with the [upstream v0.2.2 client][inspect-main] and [manual][inspect-man]; they do not establish an unmodified-source build. Stock LabWC reports `0.20.2`, wlroots `0.20.2`. Commands used `sudo -n docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges` with explicit inspection entrypoints, no mounts, compositor startup, service startup or device creation.

Run these as the app identity against the owned **inner** LabWC socket, with its `XDG_RUNTIME_DIR` and `WAYLAND_DISPLAY`, not Wolf's outer socket or a reused `WAYLAND_SOCKET` connection:

```sh
/usr/bin/wlrctl toplevel find app_id:emulationstation state:active
/usr/bin/wlrctl toplevel list app_id:emulationstation state:active
```

- `find` is silent. After a normal completed protocol exchange it returns 0 for at least one matching toplevel, 1 for none. It sends no activate/focus request. `list` prints matching `app_id: title` lines, without PID, state fields, geometry, native/X11 discriminator or JSON. Its normal exit is 0 even with no matches, so inspect the text rather than using its return code as an existence test. See [toplevel.c lines 271–320 and 433–469][inspect-toplevel].
- Matches are separate argv tokens, split at the first colon. Keys are `app_id` or `app-id`, `title`, `state`; a bare token means app ID. App IDs and titles use exact case-sensitive string equality, not regex/glob/substring matching. Different attributes are ANDed; repeated app IDs or titles are alternatives, while the last selector for a given state wins. States are `maximized`, `minimized`, `activated`, `active`, `focused`, `fullscreen`; the three activation names are aliases. Prefix `-`, `in` or `un` negates the corresponding recognized state. Unknown attributes/states are errors. See [parser and matcher, lines 37–220][inspect-toplevel].
- `waitfor` waits for a match indefinitely; it supplies no deadline. Missing foreign-toplevel support produces an error and exit 1. Do not equate every failure with absence, or every exit 0 with a healthy exchange: [main.c lines 175–218][inspect-main] breaks on dispatch failure without setting `failed`. [INFERENCE] A connection failure before normal completion can therefore leave a false-success status. Preserve stderr and an independently bounded command outcome; this research sets no timing policy.

The [foreign-toplevel protocol][inspect-protocol] exports app ID, title, state and handles, but **no PID** or authenticated process/window association. It also covers multiple windows per application. LabWC 0.20.2 initializes activation from `view == server.active_view` and forwards later activation changes, [wlr-foreign.c lines 170–224][inspect-labwc]. Thus `state:active` is a useful LabWC active-view observation, not proof that the named process owns it, that the client is native, that keyboard events reach it, or that pixels have been presented. The underlying [xdg-shell activated state][inspect-xdg] explicitly does not guarantee keyboard or pointer focus.

[INFERENCE] Minimal honest frontend readiness combines the stock `/tmp/emulationstation.ready` flag as an app-owned regular file in fresh session state; an independently pinned live ES executable identity, start identity, approved ancestry and non-root/capability-free credentials; the exact active app-ID observation above; and stock `grim -o "$owned_inner_output" "$owned_capture"` on the same inner display, with actual dimensions/content accepted. Recheck process liveness, flag identity and active app ID around capture. ES [creates its flag after preload/input/start-view and splash closure][inspect-es-main], through [ApiSystem's file helper][inspect-es-api]. Existing local identity and flag checks are in `src/batocera_gow/runtime/native_diagnostics.py:680–722,1004–1017`; they must remain independent of app-ID text. The [stock screenshot helper][inspect-capture] uses `grim -o` too. This recipe records separate process, initialization, active-view and rendered-output evidence, not a protocol-proven PID-to-window join, native-backend proof or Moonlight delivery. No live frontend query or capture was performed here.

[inspect-main]: https://git.sr.ht/~brocellous/wlrctl/blob/v0.2.2/main.c
[inspect-man]: https://git.sr.ht/~brocellous/wlrctl/blob/v0.2.2/wlrctl.1.scd
[inspect-toplevel]: https://git.sr.ht/~brocellous/wlrctl/blob/v0.2.2/toplevel.c
[inspect-protocol]: https://gitlab.freedesktop.org/wlroots/wlr-protocols/-/raw/master/unstable/wlr-foreign-toplevel-management-unstable-v1.xml
[inspect-labwc]: https://github.com/labwc/labwc/blob/0.20.2/src/foreign-toplevel/wlr-foreign.c#L170-L224
[inspect-xdg]: https://gitlab.freedesktop.org/wayland/wayland-protocols/-/blob/main/stable/xdg-shell/xdg-shell.xml
[inspect-es-main]: https://github.com/batocera-linux/batocera-emulationstation/blob/04b2a9e6cee66e1b89434b8a2cfa23d952875e53/es-app/src/main.cpp#L629-L657
[inspect-es-api]: https://github.com/batocera-linux/batocera-emulationstation/blob/04b2a9e6cee66e1b89434b8a2cfa23d952875e53/es-app/src/ApiSystem.cpp#L2325-L2335
[inspect-capture]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/core/batocera-resolution/scripts/screenshot/batocera-screenshot.wayland-labwc
