# 11: Production operations shared with diagnostics

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Extract production-used operations from native diagnostics and keyboard code before relocating their probe consumers. Use the existing stock, input and release contracts and local process/device fixtures. Own changes to any affected bundled host readers, runtime producer commands and exact process validators in this move.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: RuntimeSharedResume. The defining cutover, moved timeout binding and three newly authorized private-root consumer scenarios are complete. Ticket 07's restored inspection-only registration supplied 175 unchanged passes; the repaired ordering case now passes separately. The preserved direct producer test has established pre-spec health-observation drift. The existing strict-host-boundary consumer supplies the required independent producer/consumer proof without changing that original test. No ticket 11 work remains.

Bounded work: give production-used admission, lease, inspection-lock, process, device and bus operations independent cohesive runtime owners, preserving single descriptor/lock/process lifetimes, authority, deadlines, release and failure precedence. Cut over every actual production and diagnostic caller, checked host reader, producer command, exact validator, resource and test binding together. Production must not import probe implementations. Preserve documented installed launcher paths and retained evidence admission; internal moves must not create compatibility shims. Cap every resulting production owner and directly owned test/helper at 500 code lines. Remaining diagnostic orchestration belongs to its approved later probe ticket, not to a new production remainder.

Verification: preserve original case/parameter, marker and assertion contracts. Use narrow existing real process/device-free and refused-device fixtures plus actual callers, current noneditable wheel command/import proof where applicable, and fresh checked-source proof if its actual bundled inputs change. Reuse earlier expensive proof only with demonstrated unchanged inputs. The precise 50 private root-fixture grants in ticket 05 retain their original identity/effect limits. The user has now additionally authorized only the three exact private-root consumer scenarios listed below; no other root scenario, real device/input, Docker/image/build/transfer, network/registry, live target, production mutation, Git or hook activation is authorized. Direct owned caps, explicit new-path hooks and the stable mandatory all-files gate follow settled edits.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries).

- [x] Production callers use independent admission, lease, inspection-lock, process, device and bus owners. Probe code no longer owns those operations.
- [x] Existing fixtures preserve ownership, refusal, lock and release behavior; bundled readers and exact process validators migrate with their producers.

## Blocked by

None. The restored registration and required bounded consumer outcomes are observed. The coordinator owns ticket 07's separate acceptance reassessment.

## Progress

### 2026-12-22 13:19–14:26 UTC

- Moved admission, lease, inspection locks, process receipts, requests, device observation, private bus
  and persisted context into [production input owners](../../../../../src/batocera_gow/runtime/input/).
  [X11](../../../../../src/batocera_gow/runtime/display/x11.py) owns the authenticated connection and native-width ABI.
  [Session frontend](../../../../../src/batocera_gow/runtime/session/frontend.py) owns frontend and optional observer supervision.
  Normal startup, LabWC, legacy input and stock shortcut no longer import probes on their ordinary paths.
- Preserved descriptor, lock, callback and child lifetimes. The shortcut lock still precedes the optional
  keyboard lock, with the same three-second deadline and inode checks. Cleanup does not need a lease
  guard. The bus producer and exact reader validators moved together to `batocera_gow.runtime.input.bus details`.
  Fixed installed launchers and holder, focus and frontend argv did not change.
- Keyboard, shortcut and transport fixture lifetimes moved to feature owners without changing executable
  argv. Early hook runs caught lint, implicit-export, fixture cycle and callable-protocol errors.
  Separating transport source lifetimes from device observations and using a typing-only fixture
  context removed the cycles. Lease patches target the defining clock and `fstat`.
  [12](12-startup-session-display.md) and [13](13-stock-shortcut-legacy-input.md) owned the remaining
  startup/display and stock lifecycle splits. Diagnostic orchestration stayed with
  [14](14-frontend-receiver-parent-diagnostics.md), [16](16-emulator-diagnostics.md) and [17](17-device-free-system-diagnostics.md).
- The initial selection had six passes and 222 setup errors. Explicit registration fixed 45 lease and
  keyboard fixture errors. The other 177 exposed [07's lost `runtime_files` registration](07-native-coordination.md#progress)
  after the move out of the original integration module. Ticket 11 stayed blocked on those consumers and
  three private-root cases after the 117-path hook selection and offline all-files gates passed.
- Focused passes included 51 lease/inspection/reader cases, six private-bus/stock-details cases,
  41 display cases, and all 16 real Xlib cases initially skipped for loader visibility. Those 16
  passed with `GOW_TEST_LIBX11` from the host Xvfb dependency closure, using owned Xvfb and a private
  cookie without TCP or real input. The D-Bus cases used private Unix addresses and no stock service activation.
  Twelve context/receipt/lock/release cases, five existing [05](05-target-observation.md) legacy-seed
  parameters (`success`, `host-command`, `changed-config-command`, `reader-command`, `wrong-selection`),
  the frontend reap case, 12 modeled native lifetime cases, and staging/snapshot controls also passed.
  Four private udev-tree parameters stayed unrun because their `sudo -n chown -h` prerequisite was outside scope.
- Final affected selection kept all 377 initial function/parameter identities and included one
  unchanged frontend test moved in from the unit selection (378 total). AST comparison preserved
  251 original test signatures and decorators, 1,504 original assertions and 44 moved production
  bodies after defining-binding and exact details-argv normalization. The cap passed all 93 bounded
  paths, including 60 defining-owner and direct-helper paths; maximums were 482 lines for a helper and
  473 for a new production owner. Existing monoliths belonged to their later tickets.
- The final offline noneditable Python 3.14.0 wheel replaced the 348-resource candidate with 350
  byte-matched resources. The [operations proof](../../../../../tests/integration/local/runtime/input/installed_operations.py)
  and installed native transport proof passed outside the checkout with isolated imports, real
  child/pidfd settlement, bounded refusal checks, checked-source frames, both fixed local modes,
  a standalone deployment archive, and read-only selection/help and cleanup preview.
  All 53 actual checked-source inputs still matched [10](10-diagnostic-retention.md). Of 135 protected
  resources, 118 matched and 17 changed; there were 15 new resources. The legacy/native manifests had
  126/151 entries, all new resources and fixed launchers, and no host package. Prior whole-runtime/image
  proof did not carry over. Matching 43/44 image qualification belonged to [26](26-integrated-preservation.md).

### 2026-12-22 17:57–18:18 UTC

- After 07 restored its inspection-only fixture registration, 175 of 177 cases passed; those passes
  were not replayed. The [ordering test](../../../../../tests/integration/local/runtime/input/inspection/test_shortcut_role.py)
  passed separately after binding its original `0.0` timeout to `runtime.input.inspection.KEYBOARD_LOCK_TIMEOUT`.
  The other original test, `test_actual_native_producer_reaches_maintained_host_isolation_gate`,
  stayed failed and unchanged: its November 24 setup lacks the health observation that the December 9
  change began indexing unconditionally. [07](07-native-coordination.md#progress) records that pre-spec drift.
- Three bounded root cases passed without skips. The [startup case](../../../../../tests/integration/local/native/transport/test_receiver_admission.py)
  `[43]` observed readiness before seeding and rechecked each grant. The [receiver lifecycle cases](../../../../../tests/integration/local/native/transport/test_receiver_lifecycle.py)
  exercised all eight phases in `[complete]` and the strict host boundary in
  `test_legacy_root_and_consumers_cross_strict_host_boundary`. Their maintained `transport_startup 43`,
  `transport_lifecycle complete` and `transport_lifecycle legacy-no-session` helpers used private root
  trees, numeric-UID Unix peers, modeled devices and 45-second bounds. The legacy case supplied
  independent producer/consumer proof by exercising the intended host refusal of missing terminal
  supervision, including after modeled container absence and missing held release. It did not prove
  terminal delivery, image qualification or real device behavior.
- Only the ordering test and ticket changed during resumption; 07 supplied its own scoped registration.
  Both paths passed the cap. No packaged or helper input changed, so installed and private-process
  proofs stood. Independent correctness/security and fixture reviews found no remaining issues.
  The 118-path hook selection and offline all-files gate passed. Both criteria were met.
