# 11: Package and validate the Windows SDL observer

**Status:** Blocked

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Package the existing Windows SDL observer PE, matching build information and legal/source companions in stable compiled support. Reuse `scripts/build-windows-sdl-probe.sh` and declared Dockerfile/CMake/probe/SDL inputs; do not ship MinGW/CMake/pytest or inherit the cross-builder. Register `system/windows-sdl/virtual` and `system/windows-sdl/empty` as actual installed leaves.

Required inputs are ticket08's compiled-support packaging/compatibility path and ticket09's real lower-level Wine/loader/home/reaping adapter. Changes to declared compiled inputs invalidate binary reuse. The observer must be installed, not supplied as a development executable mount during packaged acceptance.

Virtual control is in-process SDL, not uinput/evdev/Wolf/physical input. Empty attaches none. These two leaves do not themselves require the separate Xenia first-use executable. [System contracts](../research/system-check-contracts.md#common-adapter-contract) identify exact builder inputs and proof limits.

Owner: Unclaimed. Current blocker: the linked prerequisite outcomes are not implemented. Resume by inspecting their actual artifacts and evidence after delivery, then reassess eligibility before claiming this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Ordinary images contain the observer and required build/legal companions, with compiled-input compatibility and no host toolchain or external PE mount.
- [ ] Virtual self-test on both stock Wine versions observes Windows/pinned SDL/build identity and exactly one instance with existing ordered neutral/press/release raw/mapped values, summary and exit0.
- [ ] Empty control produces runtime/summary, no device/state records, zero discovered/recognized/transitions and intentional exit2 on both versions.
- [ ] No external device is needed; malformed/missing observations or unexpected process/EOF outcome fail rather than becoming opt-in skips.
- [ ] Actual app identity, executable mount/prefix and owned adopted-child cleanup are established; virtual SDL is never labeled Winebus or physical-forwarding proof.
- [ ] Existing observer/protocol tests plus packaged installed controls establish behavior; build/staging/legal and system-test documentation describe inputs and limits.

## Blocked by

- [08: Build ordinary images from protected additive layers](08-additive-image-layers.md)
- [09: Expose system startup, userdata and configuration checks](09-system-startup-state.md)

## Progress
