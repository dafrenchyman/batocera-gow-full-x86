# Native parent-pointer compatibility

This directory contains a small in-process compatibility library for stock
Batocera v44's LabWC/wlroots stack when nested under Wolf. It prevents duplicate
mouse movement without modifying stock Batocera, LabWC or Wolf files. It is not a
new compositor, an input-permission filter or a gamepad bridge.

## Why the mouse moved twice

Wolf sends an absolute pointer position and a relative-motion event for the same
movement. The [Wayland relative-pointer protocol](https://gitlab.freedesktop.org/wayland/wayland-protocols/-/raw/main/unstable/relative-pointer/relative-pointer-unstable-v1.xml)
explicitly permits sending both representations, independently and without a
guaranteed order. Emitting both is not, by itself, a Wolf protocol error.

In the tested LabWC 0.20.2 / wlroots 0.20.2 nested stack, both events update the
cursor. One requested relative movement of `(15, 10)` therefore moved the cursor
by `(30, 20)`. A locked-pointer client also received duplicate relative motion:
LabWC synthesized a relative notification while handling the absolute event,
then forwarded the actual relative event as well.

No supported configuration fix was found that preserved both ordinary absolute
positioning and locked relative input. This library is the demonstrated additive
workaround for that combination, not a claim that an upstream fix is impossible.
The precise upstream repair may belong in LabWC or its wlroots Wayland backend.

## What the library changes

[parent-pointer.c](parent-pointer.c) intercepts public wlroots/Wayland calls inside
LabWC and scopes its changes to parent-Wayland pointer motion:

- Keep the absolute position update, without applying the relative delta to the
  cursor a second time.
- Forward actual relative motion once, suppressing the extra notification
  synthesized from the parent absolute event.
- Preserve stock pointer locks and non-Wayland input from the existing owned final
  device. Do not mirror either input stream into the other.

The normal keyboard/mouse seat is allowed through. Gamepads retain Wolf's existing
virtual Linux controller route into SDL and stock hotkeys; this library neither
admits nor translates gamepads. The v43.1 display path does not load it.

The launcher preloads the library into LabWC only, after privilege helpers. Its
constructor restores the original loader environment before LabWC launches child
applications. The implementation uses complete public headers for the supported
release, not copied private struct layouts or time-window deduplication.

## Building, licensing and maintenance

[BUILDING](BUILDING) documents the supported versions, compiler requirements,
networkless build and replacement of the shared library. [NOTICE](NOTICE)
describes the narrow LGPL-2.1-or-later grant for this library and its build script.
Existing project code remains LGPL-3.0-only. Required upstream public headers are
kept complete and unmodified with their original notices and MIT license.

The [real parent-input regression](../../tests/integration/runtime/test_parent_input.py)
exercises the Wolf producer, stock LabWC and native/stock-Xwayland consumers.
[Research](../../docs/completed/specs/batocera-v44-upgrade/research/client-keyboard-pointer.md)
records the failure and workaround. Experimental overlay success is not normal
image qualification or physical Moonlight acceptance; [ticket09](../../docs/completed/specs/batocera-v44-upgrade/tickets/09-v44-qualification.md)
owns that status and the combined keyboard/mouse/gamepad checks.

Reassess this workaround when upgrading LabWC, wlroots or Wolf. Remove it when the
unmodified supported stack passes ordinary and locked-pointer input without
duplicate movement, while preserving keyboard, gamepad and stock-shortcut behavior.
