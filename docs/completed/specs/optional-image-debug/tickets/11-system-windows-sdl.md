# 11: Package and validate the Windows SDL observer

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Package the existing Windows SDL observer PE, matching build information and legal/source companions in stable compiled support. Reuse `scripts/build-windows-sdl-probe.sh` and declared Dockerfile/CMake/probe/SDL inputs; do not ship MinGW/CMake/pytest or inherit the cross-builder. Register `system/windows-sdl/virtual` and `system/windows-sdl/empty` as actual installed leaves.

Required inputs are ticket08's compiled-support packaging/compatibility path and ticket09's real lower-level Wine/loader/home/reaping adapter. Changes to declared compiled inputs invalidate binary reuse. The observer must be installed, not supplied as a development executable mount during packaged acceptance.

Virtual control is in-process SDL, not uinput/evdev/Wolf/physical input. Empty attaches none. These two leaves do not themselves require the separate Xenia first-use executable. [System contracts](../research/system-check-contracts.md#common-adapter-contract) identify exact builder inputs and proof limits.

Owner: InstalledSDL. The four device-free packaged cases passed on both
corrected ordinary images. The existing observer and shared adapter needed
no code changes or rebuild. See [Progress](#progress) for the invocation,
exact build and run IDs, and the observed results.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

Ticket 09 supplied the installed system adapter. Ticket 08 verified the
corrected images' stable compiled support, including the expected PE and
build, source and legal companions. No compiler, external PE mount,
image build, delivery or Wolf session is needed.

## Acceptance criteria

Contract: the `system/windows-sdl/virtual` and `system/windows-sdl/empty` rows in the [system matrix](../spec.md#shared-case-inventory-and-command-interface). [Progress](#progress) distinguishes the corrected-image passes from the [historical v44 failure](09-system-startup-state.md#2026-12-07-0101-utc).

- [x] Both ordinary selections ship the expected observer PE, build data and declared legal/source companions in stable compiled support. No host compiler, pytest, foreign builder inheritance or external PE mount supplies installed acceptance.
- [x] Both leaves are individually selectable and included in `system` and `all` on both actual stock Wine versions without Wolf or external input devices.
- [x] Virtual SDL observes Windows/pinned SDL/build identity, one recognized instance, the ordered neutral/press/release raw and mapped samples, a consistent summary and exit 0.
- [x] Empty SDL emits its runtime/summary but no device/state records, reports zero discovered/recognized/transitions and intentionally exits 2.
- [x] Malformed, missing or out-of-order observations, unexpected exits and incomplete EOF fail. A successful JSON payload cannot stand in for process/pipe completion.
- [x] Actual app identity, executable home/prefix and owned adoption/reaping hold without claiming Winebus discovery or physical-controller forwarding.
- [x] Protocol/export fixtures and exact packaged results distinguish both controls on both releases. Build, legal and system-test instructions describe their different proof limits.

## Blocked by

- [08: Build ordinary images from protected additive layers](08-additive-image-layers.md)
- [09: Expose system startup, userdata and configuration checks](09-system-startup-state.md)

## Progress

### 2026-12-06 12:52 UTC

Recovered the full observer build, protocol, compiled-support admission and installed System adapter contracts. The existing observer statically links pinned SDL2.32.2. No SDL DLL cutover is needed. Full support must retain the observer, separate Canary first-use helper, upstream source archive, matching project build/source inputs, build information and notices.

Added unrun focused tests for ordered raw/mapped observations, intentional empty results, malformed/truncated output, wrong process exits and case-relevant compiled compatibility. These are source-local consumer tests, not Windows execution or image acceptance. Production integration is held at ticket06's immutable local/SSH capture barrier; after release, integrate the maintained exporter, installed observer and shared evidence consumer before requesting the compiler lease.

### 2026-12-06 13:15 UTC

Integrated the full observer export into stable compiled support and migrated Canary away from host-provided observer paths and uploads. SDL virtual/empty admission does not require Canary's separate first-use executable. Development compatibility compares actual selected-consumer source/build/legal inputs, preserving unrelated System cases on compatible older images. Both leaves use the existing application identity, stock Wine, executable prefix and PID1 settlement owner, with strict ordered raw/mapped protocol and retained child/EOF admission.

The maintained full exporter completed successfully in51.69seconds after fresh filesystem, inode, quota, memory and coexistence admission. Its real AMD64 PE32+ observer is3,265,148bytes. Full export admission passed matching project inputs, pinned SDL source/version/license and compiler metadata. Canary first-use C bytes are unchanged, but the rebuilt helper PE is not byte-identical to the earlier export. New installed execution remains required. The exporter removed its temporary container, and independent inspection found no remaining artifact-image containers. The admitted export and build cache remain available for ordinary packaging.

Final focused SDL protocol/export tests passed56 checks in0.13seconds; Ruff/check-format and strict mypy passed for the four owned modules/test files. Broader scoped caller execution observed180 passes and two Canary retained-report failures, assigned to the evidence owner. A separate owned-temp run confirmed the SDL/build/development/Wine callers apart from one subsequently corrected test-message expectation. No broader pass is claimed. An initial run also hit pytest's shared temporary-directory cleanup race; subsequent checks used exclusive owned temporary roots.

Both-release installed virtual/empty controls, new first-use execution, full ordinary-image preservation/composition, native game/input acceptance and the shared final gates remain unverified. The next action is one coordinated ordinary-image rebuild per release, followed by packaged installed controls without development or executable mounts.

### 2026-12-07 00:45 UTC

Main's ordinary43.1 packaged `system` group passed both installed SDL leaves
without an external PE or development mount. Image:
`sha256:6793599561ede1503ffb2056a06534d941dfedc7de9e990a6c5ef2d2ebaf1c7d`.
The virtual leaf's original probe records the installed3,265,148-byte AMD64
observer, static SDL2.32.2, stock Proton Wine, actual1000/1000 command,
executable disposable prefix, one recognized device and neutral/press/release
samples. Its summary records two raw/mapped button and axis transitions;
exit0 and both streams reached EOF. Owned Wine settlement records ECHILD.
The empty leaf also passed its independent required control contract.

Evidence:
`/tmp/gow-system43-packaged.iFXhxJgp/evidence/58952dccca8346eb849f44789cf73ee0/`.
The virtual raw probe is beneath `a00fd6f6d15b4d61b8b8f2cf6b2808d9/83d30a3187dd4551beb3583d7aced0ab/`.
44's packaged group is running. No physical forwarding, Winebus discovery,
Canary first-use or whole-spec qualification follows from these SDL controls.

### 2026-12-14 04:18 UTC

Both leaves passed on each exact corrected ordinary image using the local
packaged runner with debug off. The runner reused the images already in the
local Docker store. It did not build, transfer, evict, start Wolf, mount host
media, or use source or executable overrides.

| Selection    | Build ID                           | Original run ID                    |
| ------------ | ---------------------------------- | ---------------------------------- |
| 43.1/generic | `efcc3601bb1c48d9b0c4ac757e0a0309` | `8af01f4926334cdb860f7b73b95ca9a0` |
| 44/v3        | `9525579a35b2486e800179291101ae2c` | `4ec0bee82590459cae2ab0de53db6548` |

These are the two [corrected builds admitted by ticket 08](08-additive-image-layers.md#2026-12-14-0411-utc). Select `batocera-v43.1-generic` with attempt
`694c1323ad884d2d91a2dd1df2505797` or `batocera-v44-v3` with attempt
`00ae797c40a543b0a6f20ef42a9b5c34`. From the project root, substitute the
matching values for `PROFILE` and `ATTEMPT`. Use a fresh private evidence
directory and a previously absent authorized root for each release:

```sh
MANIFEST_DIR="output/gow-full-x86/attempt-$ATTEMPT"
PROOF=$(mktemp -d /tmp/g11-sdl.XXXXXXXX)
OWNED_ROOT="/tmp/gow-native-$(.venv/bin/python -c 'import uuid; print(uuid.uuid4().hex)')"
unset DOCKER_HOST DOCKER_CONTEXT BATOCERA_GOW_ROMS_ROOT BATOCERA_GOW_BIOS_ROOT
export DOCKER='sudo -n docker --host unix:///var/run/docker.sock'
.venv/bin/batocera-gow-native run system/windows-sdl/virtual system/windows-sdl/empty \
  --target local --host-root "$OWNED_ROOT" --mode packaged --debug off \
  --project-root "$PWD" --image-profile "$PROFILE" \
  --build-manifest "$MANIFEST_DIR/build-manifest.json" \
  --stock-manifest "$MANIFEST_DIR/stock-manifest.json" --output "$PROOF/evidence" \
  --authorize-native --native-authorized-target local \
  --native-authorized-root "$OWNED_ROOT"
```

The installed support records identify the 3,265,148-byte AMD64 PE32+
observer, static SDL 2.32.2 and protected build, source and legal companions.
The probe ran through stock `wine64` on 43.1 and stock `wine` on 44, both
from `/usr/wine/wine-proton/bin`. Stock Python 3.12.8 and 3.14.5,
respectively, ran the installed PID 1 dispatcher. Each case recorded app
UID/GID 1000, groups `[1000]`, NoNewPrivs, a directly executed disposable
home control and an executable Wine prefix. The observations identify
Windows with `SDL_DIRECTINPUT_ENABLED=0`.

- Virtual emitted one recognized instance and ordered neutral, press and
  release records. Raw and mapped A were `0, 1, 0`; raw and mapped left X
  were `0, 16384, 0`. The device had 21 buttons, six axes and no hats.
  The summary reported two transitions in each raw/mapped button/axis
  counter, followed by the successful self-test record. The original
  Wine child exited 0.
- Empty emitted only runtime and summary. Device, recognized-device
  and transition counts were all zero. The original Wine child exited 2,
  the intended control outcome. The installed dispatcher and host runner
  exited 0 for the successful invocation.

The `system-operations.json` originals retain child identity/start ticks,
untruncated bytes, exit and both EOF decisions. The independent
`wineserver -w` waiter also exited 0 with both EOFs; the PID 1 settlement
record reported `waitpid` returning `ECHILD`. The final case reports
confirmed state retirement and container removal. Read-only inspection
independently found all four exact container IDs and both disposable roots
absent. `report --from-run SESSION_REPORT --require system/windows-sdl/virtual
system/windows-sdl/empty` admitted the originals independently for each
image and exited 0 with behavior, evidence and cleanup complete.

Read-only `list` confirmed both applicable leaves individually and in
`system` and `all` for both profiles. The focused pytest batch passed
82 controls across `test_system_windows_sdl.py`, `test_windows_support.py`,
and the natural-wait and inherited-writer cases in `test_system_probe.py`.
These controls reject malformed, missing or reordered records, wrong
exits, stale companions and false EOF even after later cleanup.
[Testing operations](../../../../../tests/README.md#windows-sdl-controller-diagnostic)
and [current tooling](../../../../current/tooling.md) explain the difference
between the installed virtual and empty controls. Neither qualifies
Winebus discovery, physical forwarding, Canary first use or the full matrix.

Final `uv run --frozen --no-sync pre-commit run --all-files` passed all
nine hooks with no reported changes. The first invocation's wrapper
timed out during the secret scan; the completed invocation passed that
hook as well. Review checked the installed-output admission, case
registration and saved consumer against the original evidence. The
waiter cannot substitute for the observer's exit or EOF, and later
cleanup does not amend those observations. No executable changes or
remaining ticket blockers were found.
