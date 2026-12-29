# 15: Production emulator adapters and media

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Separate the production DuckStation and Xenia adapters and media selection under `runtime/emulators/`, rather than putting production behavior under probes. Use the existing wrapper, mounted-media, stock command and Xenia fixtures. Keep packaged launcher paths and migrate their implementation targets.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: EmulatorAdapters. Production adapters, shared emulator/media owners, every actual caller, feature-grouped fixtures, maintained selectors and fixed launcher targets are cut over. Original behavior and test contracts, focused execution, exact current noneditable resources/stages, direct caps, independent reviews and stable configured gates are observed. The preserved pre-spec fresh-pin failure is not repaired or relabeled. No ticket15 blocker or resume action remains; the coordinator owns ticket16 scheduling and ticket26's separate matching-image boundary.

Bounded work: organize production DuckStation and Xenia adapters, their stock configuration/command/no-repair boundaries, media selection and actual shared production emulator responsibilities under cohesive defining owners. Include directly affected host media consumers without leaking host dependencies into runtime. Keep one owner for each prefix/update, process/pidfd, descriptor, environment and cleanup lifetime. Preserve admission order, release selection, media privacy, immutable selections, errors and no-repair behavior. Every resulting owned source/test/helper must meet the cap; retain only explicitly identified ticket 16 diagnostic responsibilities, with no shim, mixin, duplicated state or compression.

Verification: preserve original cases, parameters, assertions, markers and tiers. Inspect all fixture effects before focused existing wrapper, mounted-media, stock command, lifecycle and no-repair checks plus actual callers. Use current noneditable wheel outside the checkout for affected public media/launcher/import/refusal paths and actual recursive staging/resource bytes. No real media, userdata/prefix, Wine/GPU/device, Docker/image/build/transfer, network/registry, target, system activation, Git or hook activation is authorized. Existing root grants cover only their exact recorded identities/effects and affected reruns; new effects require a precise decision first. Direct caps, explicit new paths, independent review and stable mandatory all-files gates follow settled edits. Normal stock43/44 image proof remains with 26.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries).

- [x] DuckStation and Xenia production adapters, stock configuration boundaries and mounted-media selection keep their existing behavior.
- [x] Launcher paths stay fixed; media and adapter fixtures preserve selection, refusal and no-repair cases.

## Blocked by

None

## Progress

### 2026-12-23 08:26 UTC

- Cut over [production adapters and media](../../../../../src/batocera_gow/runtime/emulators/) and their host, runtime and diagnostic callers.
  The fixed launchers kept their packaged paths; the four stock configuration assets and DuckStation shell wrapper retained their exact bytes.
  Removed 11 old modules without shims. Diagnostic lifecycle work remained with [16](16-emulator-diagnostics.md) and [17](17-device-free-system-diagnostics.md).
- The first focused run had 414 passes, two failures and eight deselections.
  One failure was the Xenia command-reader fixture left patching `input.lifecycle` after [13](13-stock-shortcut-legacy-input.md).
  Pointing it at `input.processes` restored the original binding. The failed frontend parameter and 47 stock-command, inventory and private-replay caller cases passed.
- The other failure was the [Xenia fresh-pin parameter](../../../../../tests/integration/local/runtime/emulators/xenia/test_discovery.py),
  `test_original_selected_pin_precedes_identity_and_first_use_clock_work[fresh]`.
  It saw only `identity` where the fixture expected `identity` then `first-use`.

### 2026-12-23 08:33 UTC

- A recorded pre-spec run on December 15 observed the exact fresh-pin failure, with 36 other cases passing.
  Retained pre-extraction and current implementations agree: first-use runs at the owned-window step, not during pinning.
  The assertion remains a known failure; it was neither repaired nor rerun.
- All eight narrowly authorized [DuckStation stderr parameters](../../../../../tests/integration/local/runtime/emulators/duckstation/test_stderr.py) passed:
  direct and stock routes, available and full pipes, debug off and on.
  The [helper](../../../../../tests/integration/local/runtime/emulators/duckstation/executable_fixtures/restricted_debug_pipe.py) uses copied fixtures, UID/GID 1000 and empty groups.
  Assertions observe zero permitted, effective and ambient capabilities. They do not prove changes to bounding or inheritable capabilities or `no_new_privs`.
  No other privileged checks ran.
- The [source media CLI smoke](../../../../../tests/integration/local/runtime/emulators/media/cli_smoke.py) passed through real local child commands.
  It covered catalog reconciliation, no implicit dotenv, no-media disposition, private selection and reproduction, and overwrite and changed-input refusals.
  It did not exercise native execution.
- The [installed emulator proof](../../../../../tests/integration/local/runtime/emulators/installed_emulators.py) passed outside the checkout with an isolated noneditable Python 3.14.0 wheel:
  - Production imports avoided host, builder and probe packages, and the old modules were absent.
    Both fixed launchers exercised debug-policy refusals before settings or prefix access.
  - The installed media CLI reproduced a record made by the prior installed CLI and refused changed members without modifying the record's bytes or metadata.
    DuckStation exec and visual refusal and Xenia fresh, warm and no-repair cases used harmless stand-ins.
  - All 483 Python resources matched source, wheel and installation by path and byte.
    Actual recursive staging matched all 258 legacy and 283 native entries, including fixed launchers and no host package.
    The 59 unchanged checked inputs let prior checked-frame, local-mode and deployment-ZIP evidence stand without replay.
- Static preservation matched 1,906 affected collection identities and tiers, 2,082 original test declarations, and all 11,835 original test/helper assertions after move normalization.
  Of 121 production bodies, 120 matched after binding normalization; `WinebusReadiness.__init__` now creates the command owner while readiness retains the environment.
  All 80 owned paths met the cap, with a maximum of 392 code lines.

### 2026-12-23 08:42 UTC

- Early explicit gates surfaced import, formatting, typing and proof-helper findings.
  After corrections, the final 200-path supplement and all nine mandatory all-files hooks passed unchanged.
  Independent fixture and security reviews found no actionable issue, including in executable lifetimes and private-record handling.
- Accepted the production cutover and focused evidence, not a passing full suite. The [07 health-index drift](07-native-coordination.md) also remains unchanged.
  The [execution boundaries](../research/execution-boundaries.md) still apply: no real Wine, GPU, media, device or live target ran, and no application image was built.
  Matching normal 43/44 qualification remains separate in [26](26-integrated-preservation.md).
