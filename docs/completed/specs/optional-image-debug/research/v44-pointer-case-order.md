# Research: v44 pointer click in combined and isolated runs

## Question

Did the debug work break the stock Guide+B click, or does the focused receiver case start without a prerequisite that the older combined run supplied?

## Context

[Ticket 03](../tickets/03-project-debug.md#progress) records an isolated v44 timeout with a complete pad → evmapy → same-final `BTN_LEFT` trace and no X11 button events. Xwayland's pre-click query identified the receiver window, but did not observe the LabWC seat at the edge. The [accepted upgrade](../../batocera-v44-upgrade/tickets/10-v43-regression.md#progress) had a passing combined receiver run.

## Method

Compared the tracked receiver, launcher, and LabWC paths to local `main` and `origin/main`, both at `9a1bb21547ed7f1d1d8a656fafa3b9ddbbdf93a1`. This was a read-only comparison, without a fetch or checkout. Ran `batocera-gow-native run transport/lifecycle --mode packaged --debug off` on the exact v44 image from the failed isolated run, using fresh disposable state and a one-byte upload allowance so an absent image could not trigger a full transfer.

## Evidence

- [`Probe.run_receiver_cases` and `Probe.case`](../../../../../src/batocera_gow/runtime/diagnostics/transport_probe.py) already had their current ordering and skip logic on `main`. They set the first context to `exit=Ctrl+F12` and `menu=BTN_LEFT`. Combined execution runs the exit/reset body before the click. An exact-case selection skips that preceding body. `main` had the selector, so the evidence does not establish that this change first introduced the isolated failure. The [installed dispatcher](../../../../../src/batocera_gow/runtime/integration.py) now selects an isolated receiver for the exact leaf and clears that selection for `transport/lifecycle`.
- On image `75a5e0be8fe30c54…`, the combined run exited 0 in 57.19 seconds and reused the resident image. The first row recorded real motion to `(0, 0)` before the exit keys. The next row recorded exactly button 1 press and release, held for 368 ms, with no shortcut key leakage. The later transport phases, diagnostic admission and owned cleanup passed. No build, transfer, service restart, or catalogue change was needed.
- The earlier isolated run on the same image, target and debug setting observed the full kernel chord and final click edges but recorded no X11 button events. Its outer run also retained a separate audio health parsing failure. The receiver's own timeout predates acceptance reduction and cannot be written off as an audio result.
- [LabWC's version-matched seat source](https://github.com/labwc/labwc/blob/97f28877a343e062f3178d201f0248cd9c2610cf/src/seat.c) creates a virtual-pointer manager and attaches its input devices to the compositor seat. Its [cursor source](https://github.com/labwc/labwc/blob/97f28877a343e062f3178d201f0248cd9c2610cf/src/input/cursor.c) routes absolute motion through compositor cursor processing. Button delivery separately uses the seat's pointer-focused client. A motion-only request on the authenticated private LabWC socket is a candidate to reach the right boundary without a stock bus change; upstream source does not prove that the installed fixture can bind the global or that its click then passes.
- The retained frontend review refused at shared-parent admission. The unchanged parent report has `session_error: Native control interrupted after cleanup`. The source explicitly rejects that field in [`_validate_saved_context`](../../../../../src/batocera_gow/host/integration_report.py). The visible menu is not the reason the review refused. Keep the invalid parent intact; use a standalone frontend run when collecting new acceptance.

## Findings

The packaged v44 image can deliver the stock click to X11. The tested difference is combined history versus a fresh focused case, not the debug setting or image identity. The reset motion is the strongest known difference, but the preceding case also changes other input and focus history. This comparison does not prove which specific transition LabWC needs. It also does not establish client-controller behavior or debug-on parity.

## Motion-only preparation

Batocera's [pinned LabWC package][stock-labwc] selects 0.20.2. LabWC
[creates the virtual pointer manager and attaches its pointers to the seat][labwc-seat].
Its [global filter][labwc-filter] honors `privilegedInterfaces` and security
contexts. The [default][labwc-default] allows privileged interfaces for regular
clients, and the [stock rules][stock-rules] do not override it. The
[ordinary launcher](../../../../../src/batocera_gow/runtime/labwc_session.py)
uses those rules in fresh state and hands the app a separate owner-only runtime
directory for the inner LabWC display. It does not hand the app the parent
Wayland connection. The selected receiver still requires the manager to be
advertised by its actual pinned LabWC; source defaults are not a runtime receipt.

[wlroots handles `motion_absolute` separately from `button`][virtual-pointer].
LabWC's [absolute-motion handler][labwc-motion] moves the cursor and processes
seat focus. Batocera's [absolute-motion patch][stock-motion] changes its locked
branch, not the unlocked route. The existing [parent-pointer library](../../../../../build-assets/native-parent-input/README.md)
does not suppress that absolute move. Xwayland [handles pointer entry and
motion separately][xwayland-motion], so the selected case sends two distinct
interior positions. The second gives the receiver a motion event even if the
first only establishes entry.

The [case adapter](../../../../../src/batocera_gow/runtime/diagnostics/labwc_pointer.py)
checks `SO_PEERCRED` against the already pinned LabWC before sending any request.
It binds version 1, creates one virtual pointer, sends two absolute motions
with frames, destroys the pointer and waits for `wl_display.sync`. No button
or scroll request is sent. The [receiver case](../../../../../src/batocera_gow/runtime/diagnostics/native_transport_probe.py)
requires non-synthetic `MotionNotify` in its own X11 window at the intended
final position, followed by the existing owned-target query. A sync reply
alone does not prove delivery, and the X11 query alone does not prove seat
focus. Both steps stay inside the original 50 ms preparation window. Only
then does the case send the unchanged stock Guide+B.

## Dead Ends / Failures

A new EmulationStation controller profile cannot explain a missing X11 event after the original `BTN_LEFT` was generated. Stock `ResetMousePosition` is not admitted on the app's private bus. Do not widen that policy, send a replacement click, substitute pre-click X11 focus for seat delivery, or repeat the same cold transfer for this comparison.

The [stock reset implementation][stock-reset] sends `BTN_LEFT` if the daemon,
not the caller, has a nonempty `WAYLAND_DISPLAY`. The current launcher builds
the daemon's environment without it, but the app cannot call the reset on
its existing bus grant. The separate root transport diagnostic is not a
selected-receiver reset endpoint. It remains unchanged; the new case needs
neither it nor another permission.

## Reusable Artifacts

Use `transport/lifecycle` as the existing combined control on a compatible resident image. Keep the isolated pointer case and its private frame trace as the failing comparison. The combined pass does not replace the isolated selector's acceptance result.

## Decision Impact

Keep the same-image combined and isolated results as the historical
comparison. The new case tests motion preparation without inheriting another
case's exit or result. The coordinator must build and run the intended ordinary
v44 image as described in [ticket 03](../tickets/03-project-debug.md#progress).
Start with only `receivers/stock_context_pointer_button --mode packaged --debug off`.
Read `pointer_observation.preparation`, `x11_after_motion`, and the existing
three-node press and release trace. A preparation failure sends no Guide+B.
If preparation passes and the original button still fails, preserve the
failure and inspect LabWC's button target at the edge. Do not add alternate
input. Only a clean isolated pass permits the matching fresh debug-on check.

The ordinary v44 build `e4530ab9954d43108de33fe4febd0262` answered that
experiment. In fresh packaged sessions with debug off and on, the owned
receiver saw compositor motion at `(853, 360)`, was the reported X11 target,
and received exactly one stock button press and release. The hold, no-leak,
diagnostics and cleanup checks passed. The earlier exit case did not run.
This proves the isolated fixture correction on that image. It does not
recover the historical click's actual LabWC seat state.

Keep the bounded pad, shortcut, final-device and receiver facts in baseline private integration evidence, including with `GOW_DEBUG=0`. If a new observation is needed to decide acceptance, it belongs there too. Use `GOW_DEBUG=1` only for supplemental allowlisted project decisions, such as which target-preparation route was selected or refused. Do not log general input, change stock verbosity or use debug to change case behavior.

## Follow-up

Use the isolated case as the regression gate. The remaining frontend review
and wrapper checks are separate [ticket 03 inputs](../tickets/03-project-debug.md#progress).
Follow the [common input regression standard](../../../../standards/batocera.md#common-input-regression-checks).

[stock-labwc]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/utils/labwc/labwc.mk
[stock-rules]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulationstation/batocera-emulationstation/wayland/labwc/rc.xml
[stock-motion]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/utils/labwc/002-fix-abs-pointer-xwayland.patch
[stock-reset]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/utils/hotkeygen/hotkeygen/utils.py
[labwc-seat]: https://github.com/labwc/labwc/blob/0.20.2/src/seat.c
[labwc-filter]: https://github.com/labwc/labwc/blob/0.20.2/src/server.c#L320-L376
[labwc-default]: https://github.com/labwc/labwc/blob/0.20.2/src/config/rcxml.c#L1539-L1548
[labwc-motion]: https://github.com/labwc/labwc/blob/0.20.2/src/input/cursor.c
[virtual-pointer]: https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/0.20.2/types/wlr_virtual_pointer_v1.c
[xwayland-motion]: https://gitlab.freedesktop.org/xorg/xserver/-/blob/xwayland-24.1.13/hw/xwayland/xwayland-input.c
