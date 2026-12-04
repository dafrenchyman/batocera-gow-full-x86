# Research: Moonlight keyboard and pointer boundary

## Question

Why does the operator's normal v44 beta session accept gamepad input but neither keyboard nor mouse, while the prior43.1 path did not have this problem? Does an existing same-final raw route already cover real client input, and can the smallest correction preserve the Ready input contract?

The operator's failure is ground truth. This investigation does not replay it or record private input. A source-proven missing route is a useful diagnosis even without proof that particular client packets arrived. Claiming an end-to-end repair would require an independently owned runtime experiment and actual operator acceptance.

## Context

Owner: [ticket09](../tickets/09-v44-qualification.md), [Ready input contract](../spec.md#v44-display-gpu-and-input-integration), and [display exploration](../explore.md#primary-session-candidate). Spec line122 requires only the owned final keyboard, explicitly excluding duplicate parent-seat/final-device input. The existing [stock input research](stock-game-input.md#limits) and [official native trial](upstream-native-labwc.md#resumed-exact-image-nativeapplication-baseline) deliberately qualify that final route, not Moonlight keyboard/mouse delivery.

Selected normal D is image `sha256:158172b9a8ec1eb7e9a7d97559c9c375eb760b9d9302af7ef5eff51008a3d7fa`, build `5dbd10c7b16745f4992f6553a91ad380`. Selected Wolf source is `2438f657400a304fd4d3ac485399d568a99d9975`, with compositor `1c274e9b09d20487e2ba20c66d0bf1f1b75f9992`. Existing43.1 home/image remain protected. The v44 home is initialized operator state, not disposable research state.

## Method

On2026-11-28, read the source contract, lifecycle, relevant retained input/display research and current runtime. Two read-only source investigations separately traced the exact Wolf client backend and project stock/legacy routes. Primary-source links below pin upstream behavior.

Read-only SSH observed the running selected Wolf image and selected v44 disk policy, without saving unrelated configuration or paired-client data. No v44 runner was running in the inspected `docker ps` snapshot. Therefore no live v44 process/socket/device metadata or operator input was observed. No app was launched to obtain it.

Under host `.venv/bin/python`, observed Python3.14.0, ran one bounded local subprocess/socket experiment against the actual `parent_display.py` entrypoint. Two owned socketpairs carried synthetic Wayland registry frames. No compositor, client input or evdev event was generated. Also compared three installed routing modules directly with repository bytes in an independently owned, read-only, networkless exact-D container, with no mounts or devices. Successful comparison and independent container absence were recorded. No custom hashes, builds, suites, hooks or permanent tests were introduced.

The observations below distinguish source inspection, executable protocol controls, experimental overlays and normal-image acceptance.

## Evidence

### Wolf chooses native input, not an additional evdev copy

[Wolf session creation][session] has mutually exclusive branches. `start_virtual_compositor=true` starts the producer/compositor and installs `WaylandMouse` and `WaylandKeyboard`. False creates inputtino mouse/keyboard devices and queues their udev metadata instead. The [loader defaults the option to true][loader]. Current selected beta v44 disk configuration explicitly sets true, and runner env is empty. Selected app observation is disk policy, not current packet delivery.

[Joining a lobby][lobby] explicitly replaces the session keyboard/mouse with native objects bound to the lobby compositor. Joypads migrate separately through device plug/unplug events. There is no setting here that simultaneously keeps this native display and adds a keyboard/mouse evdev copy into the app's owned final.

The source-defined route is:

```text
Moonlight encrypted INPUT_DATA
  -> Wolf session input handler
  -> selected WaylandKeyboard / WaylandMouse
  -> GStreamer custom event -> compositor command
  -> parent compositor seat keyboard / pointer -> focused Wayland client
```

[Control ingress][control] decrypts and dispatches session INPUT_DATA. The [input handler][handler] separately handles relative/absolute motion, buttons, vertical/horizontal wheel and key press/release. [Native display methods][native] translate those operations to compositor messages. The [plugin][plugin] converts them to commands; the [compositor keyboard][keyboard] forwards through its seat, while its [pointer implementation][pointer] handles focused motion/buttons/axes and relative-motion delivery. These are conditional source facts, not observation of the operator's packets.

The compositor can also consume explicitly announced evdev devices through [path-based libinput admission][path-input]. That capability does not mean native session keyboard/mouse are automatically materialized as evdev devices or that every application-created final keyboard is consumed by Wolf. Parent admission must be checked in the eventual exact-once experiment before treating the streams as proven disjoint.

### The project removes the only native client endpoint

Historical D source `src/batocera_gow/runtime/parent_display.py:126-175` (no longer a maintained path) suppressed every `wl_seat` global, its removal and binds to excluded IDs. A Wayland seat owns both keyboard and pointer; this was not a keyboard-only exclusion.

[`labwc_session.py:662-731`](../../../../../src/batocera_gow/runtime/labwc_session.py) puts this relay between Wolf and stock LabWC, then sets `WLR_BACKENDS=wayland,libinput`. Its status at lines938-955 explicitly declares `parent_keyboard_route="wl_seat globals excluded"` and the stock-final-to-libinput route.

Actual local subprocess evidence shows two advertised seats, versions7 and9, become zero downstream seats, while output/sync frames pass unchanged. An attempted excluded bind terminates the relay with the intended refusal. The outer experiment exits0 and reaps its child. This proves executable filtering, not actual Moonlight receipt, application focus or repaired keyboard/pointer behavior.

Exact-D source comparison directly finds `parent_display.py`, `labwc_session.py` and `stock_hotkeys.py` byte-equal at the discovered `/opt/gow-full-x86/batocera_gow/runtime` package path. The owned container is independently absent afterward. The selected image configuration retains its normal input-transport entrypoint/frontend command, without input/display overrides. No source overlay is involved.

### Existing raw forwarding starts at a different source

[`native_ordinary.py:100-164,225-270`](../../../../../src/batocera_gow/runtime/native_ordinary.py) already forwards raw unmapped EV_KEY and configured EV_REL into the same stock final, preserving mapped hotkey ownership and release ordering. But it authorizes precisely one root-published event node named `evmapy`, with exact node/sysfs identity. It is not a Wayland seat reader or general keyboard pass-through.

[`stock_hotkeys.py:223-355`](../../../../../src/batocera_gow/runtime/stock_hotkeys.py) binds that node to the daemon's exact final creator, FD and capabilities. Other nodes retain stock admission. [`stock_shortcut_service.py:630-715`](../../../../../src/batocera_gow/runtime/stock_shortcut_service.py) publishes the evmapy-only route and keeps the intermediate source off LabWC's seat. The final supports relative X/Y/wheel; this does not imply an arbitrary native pointer protocol can be fed to it unchanged.

The extracted unchanged stock daemon, lines197-236 and323-357, ignores EV_REL and unmapped keys and normally admits only mapped associations. The project adapter fixes that specific evmapy output boundary. No parent-Wayland-to-final bridge exists at that seam. The [retained real stock-loop control](stock-game-input.md#ticket05-source-interpretation-and-maintained-route) already distinguishes these behaviors; another full input matrix would not answer client ingress.

### Why43.1 and server tests differ

[`runtime.py:1066-1102,620-650`](../../../../../src/batocera_gow/runtime/runtime.py) sends the connected Wolf socket directly to rootful Xwayland for the retained43.1 branch. It hides Wayland variables from applications after the Xwayland bridge, not the parent seat from Xwayland. The v44 branch instead inserts the seat-filtering relay before LabWC. This is a source-backed explanation consistent with the operator's43.1 comparison, not a fresh launch of protected43.1 or proof of its historical source revision.

The native keyboard challenge begins at an owned final keyboard. Controller/receiver diagnostics begin with owned evdev sources, pass through stock evmapy/hotkeygen and test final delivery, focus, releases and withdrawal. They bypass Moonlight packet ingress and Wolf's native parent seat entirely. Their historical passes remain valid within those narrower scopes. Gamepad success does not contradict the missing keyboard/pointer boundary because gamepads use independently exposed kernel devices.

## Findings

The best-supported cause is a definite integration omission: normal native Wolf keyboard/pointer input terminates at the parent seat that v44 deliberately removes, while the sole admitted final has no client-seat producer. This independently suffices to explain loss of both devices, including frontend keyboard navigation. It is not an Xbox360-only mapping or prefix problem.

Actual operator packet receipt and focus were not observed. The diagnosis therefore does not exclude an additional client-side forwarding issue, but such an issue is unnecessary to explain this architecture's missing route. No successful correction or end-to-end input claim is made.

## Dead ends / failures

- The initial SSH `docker ps --format` lost quoting and failed before observation. A correctly quoted call succeeded. No remote mutation occurred.
- Unprivileged local Docker access was denied. Passwordless sudo accessed the already selected image; permissions were not changed.
- The first read-only installed-source comparison wrongly assumed every helper lived directly under `/opt/gow-full-x86`. It failed on `labwc_session.py`; the second assumed a globally importable package and also failed. Both records and independent container absences remain retained. A bounded image directory inspection discovered the package path, and the third direct comparison succeeded. These are inspection mistakes, not product failures.
- `start_virtual_compositor=false` is not an additive fix. It changes producer/display startup, and lobby joining selects native input anyway. It cannot silently replace the accepted Wolf-to-LabWC design.
- The protocol/process control alone cannot qualify Moonlight delivery. Do not repeat the full suite or synthesize server-final keys to claim that missing boundary repaired.

## Reusable artifacts

The reusable method is the two-socket protocol control, direct installed-module comparison and independently owned parent-input fixture described above. These controls never read or write production userdata.

## Decision impact

Recommend the smallest architectural correction: let stock nested LabWC consume Wolf's native parent keyboard/pointer while retaining the existing owned final exclusively for stock controller shortcuts and evmapy output. Do not mirror either stream into the other. This reuses wlroots' native keymap, modifiers, pointer coordinate/relative/axis and lifecycle handling instead of writing another input translator.

This requires explicit amendment of Ready spec line122 and the corresponding input acceptance wording. Replace universal sole-final delivery with two source-disjoint ingress routes, one delivery per source event, unchanged stock shortcuts and final-device restrictions. The final-only evdev FD invariant remains useful but cannot prove absence of a Wayland parent route. Update status/diagnostic assertions to describe both routes and qualify duplicate prevention rather than expecting zero seats. Coordinator owns exploration/spec review and the user decision; this record does not approve the amendment.

If universal sole-final input must remain, implement a new confined parent-seat-to-existing-final bridge instead. Existing raw forwarding can supply downstream mechanics but does not supply that bridge. It needs explicit authority, keymap/modifier/focus/held-release ownership and pointer relative/absolute/buttons/wheel handling, including capability gaps. It must remain additive to stock and must not expose root/uinput to applications. That is materially wider than admitting native parent input and needs its own approved seam and core proof.

After approval, the next core experiment should use only independently owned state: show the parent seat is available to LabWC, demonstrate one known keyboard press/release and pointer motion/button/axis reaching native and stock-Xwayland consumers, and prove stock Guide menu/exit still produces one final action. Inspect exact parent device admission to exclude reflection of the application final, then exercise simultaneous sources, focus handoff, held-source disconnect and final withdrawal. No operator input capture is needed. Only after core mechanics work should changed-image qualification and actual operator retry occur. Tickets10/11 remain gated.

## Follow-up questions

- Resolved: the user explicitly approves correcting the sole-final spec mistake, preserving native keyboard/mouse plus source-disjoint stock shortcuts, regression coverage and a Batocera input-preservation standard. [Accepted correction](../explore.md#client-keyboard-and-mouse-ingress-accepted-correction). This approval is not evidence of repaired runtime behavior.
- The remaining runtime discriminator is the independently owned two-source delivery/focus/release experiment after that decision. Actual Moonlight acceptance remains the operator's observation, not an inference from a protocol fixture.

## Authorized repair core, 2026-11-28

The accepted amendment removes the obsolete parent-seat filter, not the sole
owned final **evdev** admission. Current source passes the borrowed connected
socket directly to stock LabWC and retains app UID/groups, compositor/final
lifetime and controller paths. Status consumers now distinguish configured
native parent keyboard/pointer routes from independently inspected final evdev.
Neither a route label nor a final descriptor proves parent input delivery.

The maintained opt-in `test_parent_input.py` uses the exact cached Wolf producer
image and real GStreamer upstream input events, stock D LabWC, a real native
Wayland shm receiver and stock SDL/Xwayland. It mounts no host session or evdev
nodes. D is only a carrier with explicitly experimental project overlays, not a
repaired normal image. Original filtered-route input fails at both actual
receivers. After filter removal, keyboard press/release/modifiers and full-detent
wheel/buttons pass four cases; relative motion still fails both receivers:
one `(15,10)` delta moves the unlocked cursor by `(30,20)`.
Wheel commands use v120 units:15 is a subdetent,120 is one full detent.

Pinned [Wolf pointer code][pointer] emits ordinary absolute position and raw
relative motion for the same movement. The stock nested backend exposes those
as separate events, while LabWC applies both to its cursor. Bounded checks of
[current official Wolf](https://github.com/games-on-whales/wolf/commit/54a43b7b312203fb7d3dd00626160797b9bf1dee),
[current wlroots](https://gitlab.freedesktop.org/wlroots/wlroots/-/commit/b79e7f2c27f13df3354d1448f1c451ace7414713)
and [current LabWC](https://github.com/labwc/labwc/commit/2c6ec328f6226f2c8a7be724b91352260991e34d)
find no supported configuration correcting that combination while preserving
absolute and locked relative clients. Suppressing an entire protocol class is
not an acceptable repair.

The official [relative-pointer protocol](https://gitlab.freedesktop.org/wayland/wayland-protocols/-/raw/main/unstable/relative-pointer/relative-pointer-unstable-v1.xml)
explicitly says: "Relative motions are not coupled to wl_pointer.motion events,
and can be sent in combination with such events, but also independently." It
also states: "The order of an absolute and relative motion event originating
from the same physical motion is not guaranteed." Wolf sending both is not a
demonstrated protocol violation. The observed duplicate displacement is in this
receiving LabWC/wlroots nested combination; exact upstream ownership between
LabWC and its backend is not established. The compatibility library addresses the
selected pinned-Wolf stream, not arbitrary future parents. Pairing by event order
or a time window, or dropping the whole relative protocol, would contradict this
contract and risk locked or independently delivered motion.

The coordinator then authorizes a release-pinned public-API compatibility-shim
experiment. Complete official wlroots0.20.2 headers and MIT notice are extracted
from the archive selected by Batocera's pinned Buildroot recipe; its upstream
SHA256 matches `80c567d2ed4efb2cfa6b077f22c7a710d9c78ba4e185a75e8694001114af0733`.
No manually declared struct layouts, offsets, return-address checks, stock
patches, package installation or parent-to-uinput translation are used.
The existing cached compiler supplies Wayland-server1.26 and pixman0.46 headers.

The shim scopes context around public cursor motion signals. It suppresses only
the redundant parent-Wayland relative cursor displacement, preserving stock
relative-client notification and child locks. A real locked native receiver
exposes a further duplicate: the actual selected binary also synthesizes a
relative notification inside its parent absolute-event callback. Public-call
and native protocol traces distinguish that callback from the real raw-relative
callback, without time-based deduplication. Suppressing only that synthesized
notification yields ten passing real native/X11 cases, including unlocked
absolute/relative motion once, actual child locks, absolute return and held-key
focus/release. The shim's loader environment is applied after the privilege
helper and restored before descendant exec.

These results are private experimental mechanics, not completed input repair
or final qualification. The helper is not staged by the normal builder yet.
LabWC's pinned cursor source is explicitly
[GPL-2.0-only](https://github.com/labwc/labwc/blob/0.20.2/src/input/cursor.c#L1),
whereas original project contributions are LGPL-3.0-only. The in-process helper
therefore needs an explicit narrow licensing decision before distribution;
no existing license is changed by this experiment.

Retained core evidence
includes original reds, fixture failures, strict pointer reds, public/protocol
traces, actual consumer snapshots and the reusable pinned SDK/helper experiment.
Existing stock behavior tests remain modeled evidence; concurrent actual
gamepad/Guide/menu/exit/final-pointer behavior, no reflection, held Moonlight
disconnect, normal-image packaging and automatic qualification-gate consumption
remain unexercised. The maintained fixture now defaults to installed candidate
modules; source/helper overlays require explicit experimental variables.
Qualification must execute the no-overlay finite command in `tests/README.md`
against the exact next normal candidate and reject skips. Client sign-off and
ticket09's regression criterion remain unchecked.

## Maintained library and scoped license integration

The owner's2026-11-28 grant resolves only the new-library license choice.
`build-assets/native-parent-input/parent-pointer.c` and its build script use
LGPL-2.1-or-later. Existing original code remains LGPL-3.0-only. Sixteen complete
official wlroots0.20.2 public headers form the compiler-derived transitive source
closure and remain unmodified with their MIT notice. An initial124-file include
tree was trimmed after the actual dependency inspection; unused headers/templates
are not packaged. The original upstream archive, not project work, is verified
against its recorded upstream checksum.

Maintained native44 staging includes source, public headers, complete LGPL2.1/GPL2
texts, upstream notice, build script and replacement instructions. Packaging
compiles it without networking and records the actual builder compiler/SDK
versions. The focused compiler experiment uses cached GCC16.2.1, Wayland-server
SDK1.26.0 and pixman SDK0.46.2. These are experimental compiler/SDK observations,
not normal Debian-builder or stock binary provenance. The normal builder now
declares its required C compiler/development packages; a normal rebuilt image is
still required.43.1 staging omits the entire native-library addition.
A second maintained-source compilation uses the complete available public
Wayland1.23.1 SDK headers with the same cached GCC/Pixman environment and succeeds.
That checks the older public-header surface, not the normal builder's compiler,
libc or installed-image provenance.

Production preparation accepts actual `labwc --version` metadata only for the
reviewed LabWC0.20.2/wlroots0.20.2 pairing. The library refuses missing preparation
and required public exports. Loader insertion occurs after the privilege helper;
the constructor restores the original preload or its absence and removes private
preparation state before descendant exec. No startup input exercise, source hash
or invented stock binary identity is used.

The actual compiled public-API controls expose a retained prototype defect:
a nested unrelated signal inherited an outer relative-motion suppression context.
The maintained library clears context for every nested dispatch and restores it
afterward. Five original controls fail before the correction;13 pass after.
The final focused16-case run also exercises nested absolute contexts, the trimmed
header closure, the real builder compilation function and retained rebuild/legal
artifacts, with independent exact-container cleanup. These tests model public
wlroots event callers, not real final-device or physical-client delivery.

The coordinator's independent read-only legal review finds no demonstrated
combination incompatibility or source-artifact blocker under
[LGPL2.1 sections0–6/13](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html)
and GNU's [compatibility matrix](https://www.gnu.org/licenses/gpl-faq.html#AllCompatibility).
This is source/obligation review, not image-wide redistribution clearance.
A dated user-modified compatible library is independently rebuilt and bind-mounted
at the ordinary installed path. Two real stock-LabWC native/Xwayland pointer
cases pass; both LabWC logs report that modified library loaded. This proves
ordinary replacement works in the explicit-overlay experiment without a signature
or project-hash gate. It does not qualify a future normal image's installed
artifacts or waive other bundled-component obligations. Focused evidence and
replacement source
retain the commands, actual results and source.

## Combined stock proof and remaining source-loss controls

The actual local full-native attempt correctly refuses missing NVIDIA admission
before stock device creation. Actual final/gamepad work therefore uses the
authorized headless remote target, never the operator desktop. The private
producer needs the selected Wolf image's installed30-nvidia initialization,
the real matching card1/renderD128 pair and ordinary default multi-vendor GLVND.
An NVIDIA-only manifest enumerates the GPU but omits extension aliases required
by pinned Smithay. Failed software-parent allocation and forced-vendor attempts
remain failed evidence; no stock, loader or native guard is weakened.

Owned remote combined19 passes the native combined case: real installed MrBoom
title, actual parent key press/release and15/10 movement exactly once, no events
mirrored into the final, producer inputFDs empty, final raw7/-4 observed exactly,
one consumer movement retaining libinput acceleration, both Guide+B menu
toggles and Guide+Start same-emulator exit with stock launcher0. The coordinator
independently sees title artwork, QuickMenu Resume and the later PLAYER-JOIN
screen; the closed-menu image is not mislabeled identical title artwork.
This remains explicit source/helper overlays on historical D, not normal-image
qualification. Actual case and cleanup
and the coordinator's review remain retained.

Mandatory parent-input consumption is implemented in existing qualification,
native-session/matrix and retained review. It requires all12 exact normal-image
cases, no source/helper overlay, zero required skips and complete combined/loss
receipts. Actual pytest failure/skip/wrong-candidate and strict-review process
controls pass; missing source-loss receipts must not become green. The subsequent
held-Guide/source-owner-loss and terminal parent-display controls are implemented
but remain unpassed at the host-directed handoff. The first actual run reaches
the second receiver, then fails because its new test sends button1 rather than
Linux BTN_LEFT272; that correction is not rerun. They reuse a second owned
installed EmulatorProbe, not a new emulator implementation. Killing that peer
must trigger production
automatic neutralization/removal while parent input remains held; destroying
the private parent then tests whole-display teardown, never surviving Moonlight
disconnect/reconnect. Actual operator reconnect remains a separate criterion.

## Abrupt source loss and terminal backend teardown

The first resumed held control establishes that stock Guide alone has no
evmapy action. Direct inspection of the unchanged exact-D
`/usr/share/evmapy/hotkeys.keys` shows Guide+B maps to `KEY_MENU`, which the
active stock context translates to Shift/F1. The control now holds that actual
chord through the authenticated fixed-pad route. It never writes either release.

SIGTERM is not an abrupt owner-loss control here: installed EmulatorProbe catches
it and runs its cleanup. The corrected fixture uses SIGKILL only on its exact
owned Popen probe, retaining actual returncode-9. Production source-owner-loss
cleanup then releases the real final Shift/F1 and removes the original source.
Combined26 observes source ENODEV, absent node/sysfs and unchanged held parent
key30/button state. It then destroys only the private parent display and observes
the original final's ENODEV and node/sysfs absence. NativeSession's actual
terminal admission refusal remains recorded as exit1, not suppressed or relabeled
stock success. The separate first stock lifecycle still proves both menu toggles,
Guide+Start, same-emulator exit and original launcher0.

New actual-process gate controls fail before the strict reducer repair: missing
automatic release, fixture-generated release, unheld terminal parent and forced
backend cleanup had been accepted. The reducer now reads the held session's
independent final events, abrupt-peer result, actual session exit and unforced
container cleanup alongside both withdrawal receipts. The focused gate passes36
controls. This is not a normal-image qualification result.

The first X11 combined attempt reaches parent/final movement but its fixture
requests the native-only app ID when returning focus. The actual retained X11
stock window is titled `RetroArch`; the fixture now uses that observed title.
The original failed attempt and all preceding controls remain retained under
integration evidence.
Combined28 passes the real X11 lifecycle and both loss controls in46.48seconds.
Combined29 then passes all twelve exact maintained native/X11 cases in121.78seconds,
with zero skips. Both backends retain the real abrupt-peer result, automatic final
Shift/F1 release, parent-held state, source/final ENODEV and unforced owned cleanup.
Independent closure observes all57 exact allocated container identities, eight
remote roots and five local test bases absent. These experiments use historical
D with explicit current-source and helper overlays in all twelve candidate
receipts. They do not qualify surviving Moonlight disconnect/reconnect, normal
installed artifacts or physical-client input. The automatic normal gate must
remain nonpassing until a freshly built selected image supplies no-overlay proof.

[session]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/sessions/moonlight.cpp#L88-L198
[loader]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/state/configTOML.cpp#L236-L245
[lobby]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/sessions/lobbies.cpp#L178-L244
[control]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/control/control.cpp#L169-L253
[handler]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/control/input_handler.cpp#L275-L490
[native]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/core/src/platforms/linux/virtual-display/gst-wayland-display.cpp#L45-L245
[plugin]: https://github.com/games-on-whales/gst-wayland-display/blob/1c274e9b09d20487e2ba20c66d0bf1f1b75f9992/gst-plugin-wayland-display/src/waylandsrc/imp.rs#L300-L390
[keyboard]: https://github.com/games-on-whales/gst-wayland-display/blob/1c274e9b09d20487e2ba20c66d0bf1f1b75f9992/wayland-display-core/src/comp/input.rs#L174-L235
[pointer]: https://github.com/games-on-whales/gst-wayland-display/blob/1c274e9b09d20487e2ba20c66d0bf1f1b75f9992/wayland-display-core/src/comp/input.rs#L380-L559
[path-input]: https://github.com/games-on-whales/gst-wayland-display/blob/1c274e9b09d20487e2ba20c66d0bf1f1b75f9992/wayland-display-core/src/comp/input.rs#L690-L710

## Normal-image proof and remaining limits

On2026-11-29, ordinary44/v3/stock-labwc image `a2a928c2fd4c…`, build `e2191dfae14e…`, passes all twelve maintained upstream-parent-to-native/X11 consumer cases without source/helper overlays or skips. Actual parent report retains keyboard/modifier/release, pointer/button/scroll/coordinate/locked-motion, focus and stock-gamepad coexistence evidence. Four strict original stock callback receipts and independent cleanup are retained with it. This establishes the built-image input repair, not physical Moonlight video/audio/input/reconnect acceptance.

The first exact-image harness run failed private evidence `chown`/`fchown` under a drop-ALL diagnostic container. A finite actual retention-function probe proves the required ownership and private traversal, then the repaired maintained suite passes. Only the host diagnostic driver adds CHOWN/DAC_OVERRIDE, retaining drop-ALL and NoNewPrivs. `Build.stage_runtime` excludes that module, so the completed driver repair does not change or rebuild the candidate application image.

Actual installed SDK proof retains the shipped explanation/source/build instructions, sixteen public headers and full license texts. Rebuilding installed source and loading a meaningful modified replacement into actual stock LabWC pass. A missing preparation refuses78; stock version/constructor proof is not native-event acceptance. Final image has no observed compiler or Wayland/pixman development headers.

The final source batch passes3920 tests/one capability skip, stable hooks and80.01% application-Python line coverage against80%, without another application change. Overall qualification is still incomplete: original Xenia readiness and fullfrontend inspect failures remain causally unresolved, and observation-only diagnostic passes cannot erase them. All owned diagnostic resources are absent; unowned remote43/UI/settings changes prevent a global equality claim. Beta remained D at this proof boundary. The subsequently approved activation selects repaireda2 at01:48UTC, preserving its existing runner/home and43.1 entry/home/image; physical-client acceptance remains pending. See [ticket09 progress](../tickets/09-v44-qualification.md#progress) for exact original failures, diagnostic limits and the operator resume point.
