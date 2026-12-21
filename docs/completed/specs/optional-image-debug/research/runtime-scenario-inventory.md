# Research: Maintained runtime scenario inventory

## Question

Which maintained runtime scenarios can the planned focused/run-all interface reuse, how do they actually launch, and what evidence and prerequisites does each require? A conclusive inventory distinguishes implemented cases from advertised stock support, diagnostic observations from accepted behavior, and missing required inputs from passing coverage.

## Context

[Owning exploration](../explore.md), especially shared integration command, focused/run-all selection, failure policy and per-scenario isolation. The accepted future policy requires a missing ROM/BIOS for an applicable required case to produce blocked/incomplete acceptance while safe independent cases continue. This record describes current code separately from that planned policy. [Phase-boundary research](ticket10-phase-boundaries.md) already covers the recent collector/supervisor defects; this inventory does not repeat their history.

## Method

Static reads of the matrix/catalog declarations, selected `Coordinator` methods and their runtime implementations, with language-server symbol/definition navigation. Read existing fixture declarations and testing documentation to identify qualification limits and stale descriptions. No tests, checks, builds, commands that launch scenarios, remote operations or Git actions ran. All passing/failing criteria below are source contracts, not newly observed runtime results.

## Evidence

### Selection and actual launch boundaries

- Supported selections are exactly `43.1/generic/xwayland-openbox` and `44/v3/stock-labwc`, with stock Python 3.12 and 3.14 respectively. [`ImageSelection:18-35`](../../../../../src/batocera_gow/runtime/selection.py). `StockContract.launcher` selects `/usr/bin/emulatorlauncher` for43.1 and `/usr/bin/batocera-launch` for44, with release-specific generator, Wine and input-source paths. [`StockContract:23-71,122-174`](../../../../../src/batocera_gow/runtime/stock_contract.py).
- `SSHTransport.request` sends the maintained remote helper through configured SSH to isolated sudo Python with a structured JSON request. `Coordinator.run_case` allocates, creates once, observes and cleans up. This maintained orchestration already exists; it is not a separate handwritten driver per scenario. [`SSHTransport:222-273`, `run_case:3840-3884`](../../../../../src/batocera_gow/host/native_integration.py).
- `make_case` gives each case a unique ownership token and `test-runs/<run-case>` state. Frontend keeps default `CMD /opt/gow-full-x86/frontend.sh`; receivers select `python3 .../transport_probe.py`; emulators select `python3 .../emulator_probe.py`. The exact normal `ENTRYPOINT` remains `python3 startup.py -- entrypoint.sh`, and effective image/command are inspected. [`make_case:1359-1470`, `_validate_container_process:1472-1515`](../../../../../src/batocera_gow/host/native_integration.py).
- These installed scripts dispatch maintained modules. [`frontend.sh:1-7`](../../../../../build-assets/runtime/frontend.sh), [`emulator_probe.py:1-9`](../../../../../build-assets/runtime/emulator_probe.py), [`transport_probe.py:1-10`](../../../../../build-assets/runtime/transport_probe.py). The frontend action chooses `NativeFrontend` or legacy `Frontend`; it is not an emulator-launch menu driver. [`runtime._frontend:1276-1280`](../../../../../src/batocera_gow/runtime/runtime.py).
- `EmulatorProbe.launch` revalidates the saved media selection, then invokes the selected stock launcher with `-system`, `-rom`, `-emulator`, `-core` and discovered controller arguments. DuckStation uses the installed project override/environment; Canary uses the installed selected launcher prefix. It does not navigate EmulationStation to choose a game. [`EmulatorProbe.launch:3566-3655`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py).

### Scenario inventory

Both image selections implement the same nine emulator variants. Their executable paths and tier names come from `EmulatorCase`; `emulator_cases` does not filter by release. [`media_catalog.py:39-136`](../../../../../src/batocera_gow/runtime/media_catalog.py). "Both" below means an implemented selected-image path, not proof that either image currently passes.

| Family and existing selector                                                    | Applicability and launch                                                                                                                                                                                                                                  | Required inputs                                                                                                                                                                                                                                                                                               | Observable pass or refusal                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Frontend, `frontend-smoke`; also `frontend-receivers`, `regression`, `expanded` | Both, normal frontend `CMD`.43.1 observes the active ES window/stock ready flag and final input source.44 additionally runs NoCore RetroArch menus on Wayland and X11, then observes the same frontend returned.                                          | Exact prepared image/build and stock inventory; admitted Wolf/display/input resources, requested producer mode, disposable home and renewed lease. No game selection needed. Legacy configuration still requires external media roots except shipped MrBoom smoke.                                            | 43 requires initialized active ES, pinned final source and `frontend-ready.png`.44 requires confined app ancestry, active ES app-ID, ready flag, matching geometry/refresh, consumers and ordered captures. Native ES is explicitly an initialization candidate with visual review pending, not a protocol-proven PID/window join. [F]                                                                                                          |
| 44 frontend keyboard, default `--frontend-scope full`                           | Only stock LabWC frontend. Root-authenticated raw `KEY_MENU` challenge, stock keyboard mapping to Space, phases live/down/up/withdrawn; not Guide/controller gameplay.                                                                                    | Root seed bound to run/image/build/owner, actual source/final identities, stock/user keyboard configuration and same focused ES.                                                                                                                                                                              | Seven frontend captures total, exact source edges/mapping, three live phases and independently neutral/absent source after withdrawal. Before/two-after UI snapshots remain pending review; machine acceptance is not automatic MAIN MENU recognition. `--frontend-scope display` omits keyboard and retains only four display/return captures; it cannot satisfy full gates. [F, K]                                                            |
| Five stock receiver assertions, `receiver-smoke` or combined tiers              | Both. Shared bodies use an owned X11 receiver and stock contexts/producers.44 uses `NativeProbe` and root-owned pad/generation operations;43 uses legacy app-owned resources. A configured `receiver_case` selects one body and reports the rest not-run. | Disposable receiver, actual stock hotkey/evmapy path, suite pad, authenticated display, lease and tracked context ownership. No ROM/BIOS behavior required.                                                                                                                                                   | Exact held chord/pointer reset, pointer-button press/release without keys, changed-context chord without leakage, graceful source-removal release and recreation, command once per stock release. Each selected body needs its named capture. Final stock integrity and probe cleanup must pass. Single-body selection does not run full destruction acceptance. [R]                                                                            |
| Bound input destruction diagnostic, `stock-eight`, after unfiltered receivers   | Both with different semantics.44 native foreground plus X11 cover.43 two actual X11 roles, foreground/cover, not a Wayland consumer. Eight report identities listed below.                                                                                | All five receiver assertions passed and their context/resources restored; fresh bound diagnostic, root proof and independently pinned consumers.                                                                                                                                                              | Independent kernel, creator, reader, focus, held/release, capture and ownership joins.44 completes live removal sequence.43 final required-daemon destruction must cause ordinary terminal session failure; host verifies release, kernel absence and shutdown. A generic timeout or continued session is not equivalent. [T]                                                                                                                   |
| `nes-smoke` → `nes-fceumm`                                                      | Both, stock RetroArch/FCEUmm                                                                                                                                                                                                                              | Eligible authorized NES content and packaged exact core/info. Ordinary cartridge route has no external BIOS.                                                                                                                                                                                                  | Shared stock launch/output/device/Guide+Start/exit contract below, not gameplay qualification. [E, P]                                                                                                                                                                                                                                                                                                                                           |
| `snes-smoke` → `snes-snes9x`                                                    | Both, stock RetroArch/Snes9x                                                                                                                                                                                                                              | Eligible SNES content and exact core/info; ordinary cartridge route needs no external BIOS. Special-chip/add-on variants are not implicitly covered.                                                                                                                                                          | Same shared exit contract. [E, P]                                                                                                                                                                                                                                                                                                                                                                                                               |
| `megadrive-smoke` → `megadrive-genesisplusgx`                                   | Both, stock RetroArch/Genesis Plus GX                                                                                                                                                                                                                     | Eligible Mega Drive content and exact core/info; no Sega CD BIOS for this ordinary cartridge case.                                                                                                                                                                                                            | Same contract, not Sega CD/add-on or wide-core coverage. Historical no-media rows are not exits. [E, P]                                                                                                                                                                                                                                                                                                                                         |
| `atari2600-smoke` → `atari2600-stella`                                          | Both, stock RetroArch/Stella                                                                                                                                                                                                                              | Eligible Atari2600 content and exact core/info; ordinary route needs no external BIOS.                                                                                                                                                                                                                        | Same shared exit contract. [E, P]                                                                                                                                                                                                                                                                                                                                                                                                               |
| `psx-smoke` → `psx-duckstation`; `psx-vulkan-smoke` → `psx-duckstation-vulkan`  | Both, installed Qt wrapper through stock launcher. Separate OpenGL and Vulkan cases, not two backends.44 requires actual Qt Wayland plugin/surface;43 OpenGL observes its live EGL/X11 visual route.                                                      | Supported PS1 disc/set preserving track/playlist references, stock-recognized operator BIOS on read-only mount, actual selected renderer/GPU. Full matrix replays the same disc across separate states. Fixture sets bezel none;44 fast boot and selected renderer; creates disposable logging configuration. | Actual backend activation bound to pinned process, supported BIOS/config/controller consumption, rendered content and shared exit proof.44 also requires independent stock `gameStop`, original window absence/default-context reset and ordinary Alt+F4 forwarding. Not default-bezel/MangoHUD qualification. [D]                                                                                                                              |
| `xbox-smoke` → `xbox-xemu`                                                      | Both, stock xemu. Selected disc comes from generated TOML rather than assuming an emulator argv disc.                                                                                                                                                     | Valid supported `.iso`/`.squashfs` XISO, read-only `mcpx_1.0.bin` and `Complex_4627.bin`, stock SDL3, protected stock HDD seed copied only into owned userdata. Fresh EEPROM/config/save/cache, not production copies.                                                                                        | Actual backend/version, selected-disc access and XDVDFS descriptor/root extent, SDL3 mapping/port/device access, rendering and shared exit.44 additionally requires stock callback/reset/window evidence and selected-guest visual review, not BIOS animation. Raw XBE/shifted full redump images are outside the declared route; structural XISO validity alone does not prove bootability. [X]                                                |
| `mrboom-smoke` → `mrboom-mrboom`, `--mrboom-display`                            | Both.43 requires X11;44 defaults Wayland and also permits explicit X11. Uses exact stock datainit MrBoom marker/core through stock launcher.                                                                                                              | Shipped content/core/info, no external ROM/BIOS mount. Actual selected display and producer timing.                                                                                                                                                                                                           | Title, first Quick Menu, second Quick Menu, title returned; native menu/exit chords; same-emulator completion without forced teardown. Four explicit human content judgments required.44 requires independent stock callback/metadata refresh;43 synchronous stock completion/reset-helper evidence. Not arbitrary libretro menu or gameplay coverage. [M]                                                                                      |
| `xbox360-smoke` → `xbox360-xenia-canary`                                        | Both, selected stock Canary under release-specific Wine/project launcher. Fresh then cold launch in the same disposable prefix.                                                                                                                           | Eligible authorized360 content, admitted Windows SDL observer supplied through host configuration, stock Wine/Canary/GPU dependencies; no general system-firmware requirement inferred. Prefix begins absent, not copied from production.                                                                     | Actual Winebus/Windows raw-and-mapped button/axis/release sampling, selected-disc non-dialog render window, defined A/left-X/neutral/Start sequence, fresh/cold captures, same-prefix cold boundary with no live prefix processes, stock completion and shared exit. Separate human descriptions must establish selected guest rendering and controller response in each launch. Linux enumeration or changed pixels alone is insufficient. [C] |
| Parent keyboard/pointer ingress, `ParentInputChecks`                            | Automatically before44 `regression`; separate maintained pytest/process fixture, not one of the nine guest emulator cases. Twelve exact rows, six behaviors × Wayland/X11.                                                                                | Exact normal candidate image/build, authorized SSH or fixture Docker context, maintained native receiver/producer/compiler support and required GPU/runtime inputs. No application source overlay accepted.                                                                                                   | Press/release/modifiers; pointer buttons/scroll; absolute/relative coordinates; held key neutral after focus return; locked-relative motion/absolute return; combined parent plus stock-gamepad menu/exit without reflection. Requires exact row set, actual candidate evidence and independent cleanup, not pytest exit code alone. [I]                                                                                                        |
| Owned cleanup and health barrier                                                | Every case, not a ROM-dependent optional test. Same resource owner as launch.                                                                                                                                                                             | Retained allocation/ownership identity and independently observable absence; separate finite cleanup budgets.                                                                                                                                                                                                 | Revoke lease, collect before destruction, recover owned resources, stop lobby/container, confirm absence, then remove only pinned disposable state. Unresolved startup/absence retains state and makes cleanup incomplete. No next case after interruption/incomplete cleanup. [L]                                                                                                                                                              |

Evidence keys:

- [F] [`Coordinator._validate_native_frontend:2799-2901`, `_validate_frontend:2903-2939`, `NativeConfig:424-449,509-524`](../../../../../src/batocera_gow/host/native_integration.py); [`native_frontend.probe_menu:856-940`, `observe_frontend:1049-1151`](../../../../../src/batocera_gow/runtime/native_frontend.py). NoCore runs `/usr/bin/retroarch --menu` directly, bypasses game generation intentionally, and terminates its owned diagnostic group. It is display evidence, not natural game-exit proof.
- [K] [`probe_keyboard:960-1046`](../../../../../src/batocera_gow/runtime/native_frontend.py); [`Coordinator._validate_native_keyboard:2697-2797`, `_assemble_report:4379-4383`](../../../../../src/batocera_gow/host/native_integration.py).
- [R] [`Probe.run_receiver_cases:1727-1809`, `case:1406-1444`, `held_chord:1457-1523`, `pointer_button:1525-1556`](../../../../../src/batocera_gow/runtime/diagnostics/transport_probe.py); [`transport_probe_entrypoint.main:64-133`](../../../../../src/batocera_gow/runtime/diagnostics/transport_probe_entrypoint.py); [`NativeProbe.run:1360-1383`](../../../../../src/batocera_gow/runtime/diagnostics/native_transport_probe.py); [`Coordinator._validate_receivers:3566-3599`](../../../../../src/batocera_gow/host/native_integration.py).
- [T] [`TRANSPORT_CASES:54-64`, `TransportDiagnostic.perform:1628-1690`, `_remove_source:1071-1112`, `_remove_final:1172-1215`](../../../../../src/batocera_gow/runtime/native_transport_diagnostic.py); [`ConsumerDiagnostic.run_consumers:421-451`, `consumer_roles:516-534`](../../../../../src/batocera_gow/runtime/diagnostics/native_transport_probe.py); [`_validate_legacy_terminal:998-1115`, `validate_native_transport:1118-1172`](../../../../../src/batocera_gow/host/native_transport.py).
- [E] [`Coordinator._validate_native_exit:2965-3094`, `_validate_native_input:3097-3137`, `_validate_emulator:3361-3454`](../../../../../src/batocera_gow/host/native_integration.py); [`EmulatorLifecycle.run:928-953`](../../../../../src/batocera_gow/runtime/emulator_lifecycle.py).
- [P] [`cases.json:41-143`](../../../../../tests/assets/media/cases.json), ordinary content/firmware routes and limits. Historical results in this file are attributed records, not reusable-image qualification.
- [D] [`duckstation_firmware:2907-2942`, `prepare_duckstation_renderer:2944-2975`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py); [`validate_duckstation:2217-2348`, `_validate_native_exit:3052-3094`, `_validate_matrix_selection:418-421`, `_execute_cases:4120-4129`](../../../../../src/batocera_gow/host/native_integration.py); [`cases.json:144-204`](../../../../../tests/assets/media/cases.json).
- [x] [`xemu_prerequisites:2725-2772`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py); [`validate_xemu:2406-2541`](../../../../../src/batocera_gow/host/native_integration.py); [`cases.json:205-227`](../../../../../tests/assets/media/cases.json).
- [M] [`MrBoomLifecycle.run:1093-1139`](../../../../../src/batocera_gow/runtime/emulator_lifecycle.py); [`visual_cases:86-92`, `review_mrboom_report:615-642`, `review_xemu_report:709-736`](../../../../../src/batocera_gow/host/native_matrix.py); [`EmulatorProbe.select:2321-2385`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py).
- [C] [`_validate_case_requirements:1341-1357`, `validate_xenia:2188-2215`, `_validate_emulator:3370-3433`](../../../../../src/batocera_gow/host/native_integration.py); [`xenia_input_sequence:3462-3485`, `xenia_guest_input:3487-3564`, `run_xenia:5665-5783`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py); [`review_xenia_report:645-706`](../../../../../src/batocera_gow/host/native_matrix.py).
- [I] [`PARENT_INPUT_CASES:34-45`, `parent_input_complete:923-948`](../../../../../src/batocera_gow/host/native_matrix.py); [`_check_cli_parent_input:5385-5424`](../../../../../src/batocera_gow/host/native_integration.py); [`ParentInputChecks:594-681,683-790`](../../../../../src/batocera_gow/host/qualification_checks.py); [`test_parent_input.py:22-40,94-165`](../../../../../tests/integration/runtime/test_parent_input.py).
- [L] [`cleanup_case:3965-4033`, `_execute_cases:4092-4131`, `_case_rows:4170-4243`](../../../../../src/batocera_gow/host/native_integration.py).

The eight transport identities are `normal-native-initial`, `normal-x11-active`, `normal-native-return`, `hold-source`, `remove-source`, `hold-final`, `remove-final`, `complete`. The legacy validator reports these identities as satisfied only after six live phases plus actual terminal-fault proof. It does not claim the application survived to execute a normal eighth phase. [T]

#### Legacy `hold-final` rejects the intended held key

The failed packaged 43.1 run `181a4aca76854ab785b461dac6ea7077`
passed the five receiver assertions and the first five destructive
diagnostic phases. Its last raw root receipt records one final SPACE down
and no event from the removed shortcut at `hold-final`. There is no
successful `api.helper_source` receipt, but teardown records the launched
helper's PID/start, the broker-discovered `input543` and device number,
and a `-15` wait with the reader closed. Source discovery happened.
The initial executable observation differs from the stock interpreter's
observed inode, but the [process pin](../../../../../src/batocera_gow/runtime/input_transport.py#L80)
spans exec and the [phase guard](../../../../../src/batocera_gow/runtime/native_transport_diagnostic.py#L1423)
does not compare that first executable observation. The event proves delivery
to the final evdev device, not X11 consumer delivery or terminal shutdown.
`remove-final` and `complete` never ran.

The earlier [packaged pass](../tickets/05-shared-integration-runner.md#2026-12-10-0235-utc),
run `74ac978b62d74b869eb4e06672a4d483`, recorded the same event shape,
the final `[57]` held state, and matching live helper and creator receipts.
Both build manifests bind the same verified stock base. The passing build
`7ad4490d8e5b40949c5d5e72b66bb02b` runtime stage rejects the helper
unless its `EVIOCGKEY` result equals `[KEY_MENU]`. The failed build
`8cdef7bc505c429e9dd46875b84d4fc3` project-layer member and current
source instead use the returned list directly in the rejection condition.
That accepts an empty held-key list at this predicate and rejects exactly
`[KEY_MENU]`. The separate capability comparison still requires
`[KEY_MENU]`. This is a concrete predicate regression, sufficient to
explain the refusal. The failed receipt did not preserve the live ioctl
operands, so it cannot independently identify the first false requirement
inside the compound guard.

The pinned [stock sender](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/utils/hotkeygen/hotkeygen.py#L257-L279)
uses the [stock MENU mapping](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/utils/hotkeygen/conf/default_mapping.conf).
It creates `virtual keyboard`, gives it 100 ms to initialize, writes MENU
down, holds for `--send-delay 5`, and writes MENU up. The daemon separately
maps the source event to SPACE on its permanent output. `EVIOCGKEY` reads
device key state, not the other reader's event queue. See the
[Linux evdev implementation](https://github.com/torvalds/linux/blob/v6.12/drivers/input/evdev.c).
Neither a discovery workaround nor a longer delay can make the inverted
predicate accept the correct state.

Next, run only the existing
[`test_legacy_helper_receipt_observes_bound_executable_after_real_exec`](../../../../../tests/integration/local/test_native_transport_diagnostic.py#L648)
with its noninteractive sudo prerequisite. Its owned helper execs for real;
the [fixture](../../../../../tests/integration/local/native_executable_fixtures/transport_lifecycle.py#L1309)
supplies `[139]` through the modeled evdev boundary. Expect the current
root receipt to refuse at `hold-final`. Restore the exact `!= [KEY_MENU]`
comparison and require the same fixture to publish the live joined helper
receipt. Add a neutral-helper refusal control with final SPACE down held
constant so output alone cannot satisfy the helper check. Keep all other
predicates, the 300 ms collection and the stock hold unchanged. When
authorized after local proof, the smallest Wolf discriminator is only
`transport/lifecycle` in development mode on the compatible resident
43.1 build. Compare its joined `hold-final` receipt and independent
terminal shutdown proof, not a repeat of `all`. No tests, builds or
target operations ran for this research.

### Shared emulator and visual evidence

A common emulator pass requires actual stock launch and nonblank rendered output, the same pinned emulator live for at least two seconds before the chord, real native Guide+Start press/release, that emulator ended, launcher returned zero, applicable device consumption, unmodified stock evidence, retained authenticated captures and both probe/host cleanup. Forced termination in cleanup cannot supply successful shortcut-exit evidence. Libretro consumption differs by selection: legacy requires final input device opened by the emulator;44 requires the actual sole-final route admitted by LabWC, not an invented direct keyboard FD in every consumer. [E]

Capture existence, valid PNGs and geometry are separate from content judgment. `visual_cases` requires MrBoom and Canary on both selections, plus xemu on44. Raw machine reports retain unreviewed visual acceptance; retained-artifact review revalidates evidence rather than repairing a failed run. Frontend keyboard snapshots also remain pending, but are not members of this emulator visual-review list. [`visual_cases:86-92`, `review_*:615-736`](../../../../../src/batocera_gow/host/native_matrix.py); [`Coordinator._validate_captures:3601-3618`, `_case_rows:4209-4213`, `_assemble_report:4369-4383`](../../../../../src/batocera_gow/host/native_integration.py).

### Current tiers, no-media and aggregate behavior

`Coordinator.run` currently selects:

- `frontend-smoke` or `receiver-smoke`, one top-level case.
- An emulator-specific smoke tier, only its selected emulator.
- `frontend-receivers`, both top-level cases.
- `regression`, frontend plus receivers plus all nine implemented emulator variants.44 also runs the independent parent-input prerequisite first.
- `expanded`, frontend plus receivers plus explicitly qualified implemented cases. Qualification/selection is not an instruction to run every advertised mapping.

[`Coordinator.run:4531-4568`, CLI tier choices:5602-5613](../../../../../src/batocera_gow/host/native_integration.py). Negative controls such as withholding readiness/chord, wrong window, pre-chord death, launcher error and early native exit are supported explicit emulator-smoke controls. Normal acceptance rejects them; they are refusal tests, not additional passing emulator families. [`EMULATOR_CONTROLS:132-140`, `_validate_selection:435-439`, `validate_report:3626-3639`](../../../../../src/batocera_gow/host/native_integration.py).

Current missing-content semantics are not the accepted future policy:

1. `EmulatorProbe.select` reports `skipped-no-media`, untested consumption, and returns without launching when no eligible mounted candidate exists. An explicit invalid reproduction is not silently rerolled. Shipped MrBoom cannot become a media skip; previously qualified exact-input replay cannot become one either. [`select:2321-2385`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py); [`validate_report:3644-3664`](../../../../../src/batocera_gow/host/native_integration.py).
2. Missing BIOS after a disc was selected is currently a failed prerequisite, not this no-media skip. DuckStation requires a stock-recognized BIOS; xemu opens and validates exact firmware paths. A missing host root/observer can fail before a case is created. [D, X, C]
3. Current smoke execution can report overall `status=passed` for a valid no-media disposition with successful cleanup. It reports no emulator exit coverage. Full regression does not accept that skip as a passed backend. `OUTCOMES` already includes blocked/not-run, but that does not mean missing-media classification has migrated. [`_case_rows:4185-4201`, `_assemble_report:4249-4265,4296-4302`](../../../../../src/batocera_gow/host/native_integration.py); [`OUTCOMES:46-54`, `aggregate_regression:1036-1088`](../../../../../src/batocera_gow/host/native_matrix.py).
4. Serial execution already continues after a cleaned-up behavioral failure and stops after interruption or incomplete cleanup; fresh discovery guards each next case. A `make_case` prerequisite refusal escapes the serial loop, so current code does not guarantee continuing past every independent missing prerequisite. [`_execute_cases:4092-4131`, `run_case:3840-3884`, `run:4555-4568`](../../../../../src/batocera_gow/host/native_integration.py).
5. The future accepted contract changes required missing ROM/BIOS/input to blocked, aggregate incomplete, while continuing safe independent cases. It distinguishes intentionally inapplicable cases and must not reinterpret old skip reports as new passes. [Exploration, run-all failure policy](../explore.md#run-all-failure-policy).

The full source matrix groups nine variants into eight system/backend/core rows because DuckStation's two renderers share one backend. Every variant, frontend/receiver proof, capture/evidence transfer, cleanup and required visual judgment must pass.44 checks the exact parent-input report. `full_regression_gate` is separate from focused/expanded success. [`aggregate_regression:1010-1103`](../../../../../src/batocera_gow/host/native_matrix.py).

## Findings

The reusable scope is concrete: normal frontend/display observations, a44 keyboard challenge, five receiver bodies, release-aware destructive transport proof, nine emulator variants, a separately driven44 parent-input suite, and owned cleanup/health barriers. Most launch and ownership machinery already exists. The planned single integration `CMD` consolidates the current two probe commands and frontend observation path; it does not require new game-selection automation.

"Run all applicable scenarios" must not mean all stock emulators. `advertised_coverage` deliberately distinguishes catalog mappings from executable definitions and exact-input qualification. Current stock declarations contain477 mappings on43.1 and487 on44; the implemented list is nine variants, not either catalog. RPCS3 and non-Canary Xenia have named research records but no `EmulatorCase`, executable tier or qualified scenario in this coordinator. [`advertised_coverage:1195-1294`](../../../../../src/batocera_gow/host/native_matrix.py); [`StockContract.catalog_counts:78-81`](../../../../../src/batocera_gow/runtime/stock_contract.py); [`cases.json:229-285`](../../../../../tests/assets/media/cases.json); [`emulator_case:139-149`](../../../../../src/batocera_gow/runtime/media_catalog.py).

The declaration sources need reconciliation before becoming the dispatcher manifest. `cases.json` restricts its MrBoom record to44 and labels Canary non-required/unrun, while current `EMULATOR_CASES` requires both on both image selections. Some old comments/documentation still call the matrix six-case. These are source/document disagreements, not reasons to drop implemented current cases. [Catalog:113-136](../../../../../src/batocera_gow/runtime/media_catalog.py), [fixture declarations:21-39,267-285](../../../../../tests/assets/media/cases.json), [matrix docstring:1006-1008](../../../../../src/batocera_gow/host/native_matrix.py). Historical fixture qualification flags remain unqualified templates; past selected-input successes do not qualify changed images or arbitrary media.

Unsupported claims remain unsupported: physical Moonlight forwarding, decoded client video/heard audio, general gameplay, arbitrary media/core compatibility, other shortcuts, graceful saves/shutdown and general frontend recovery after game exit. The44 NoCore frontend return is a narrower observed return, not recovery from every stock game. Graceful receiver source removal is not abrupt crash recovery; the separate destructive diagnostic must retain its release-specific terminal semantics. [`LIMITS:147-177`](../../../../../src/batocera_gow/host/native_integration.py), [F, T].

Other maintained runtime fixture suites are not substitutes for native image acceptance. For example, `run_runtime_tests.fixture_command` uses a networkless builder, read-only tests/assets/stock-root archive and mount capability to exercise runtime fixtures. It overrides the fixture entrypoint and is not a Wolf/frontend/game scenario using the final application's startup path. [`run_runtime_tests.py:45-122`](../../../../../tests/integration/runtime/run_runtime_tests.py). The parent suite also has real external producer/compiler machinery today; shipping scenario code does not imply shipping pytest, compilers or this host orchestration inside the application image. [I]

## Dead ends / failures

No runtime experiment ran or failed in this investigation. Do not repeat these interpretation errors:

- Treating frontend NoCore output as stock game launch/input/exit proof.
- Treating Linux pad discovery, XISO structure, firmware availability or raster changes as selected guest/controller acceptance.
- Treating a no-media smoke success, missing row or expanded pass as full regression acceptance.
- Treating legacy final-daemon destruction as a daemon-restart/recovery test, or forcing the application to survive so all eight labels look like ordinary live phases.
- Inferring current installed-image success from source implementations or historical selected-input records. The current application/ticket evidence remains authoritative for actual image results.

## Reusable artifacts

Reuse `EMULATOR_CASES`/`EmulatorCase`, `RECEIVER_CASES`, `TRANSPORT_CASES`, `PARENT_INPUT_CASES`, the shared receiver bodies, `EmulatorLifecycle`/`MrBoomLifecycle`, selected `StockContract`, `Coordinator` ownership/serial cleanup and existing raw root/app validators. Preserve their distinction between machine observations and human content judgment.

`Coordinator._case_rows` already separates report, captures, ownership and cleanup; `NativeCase` retains startup observations, transport bindings and errors. `SSHTransport`, pre-gate inspection/seeding, private capture/publication and retained review are existing integration points, not a new runner framework. [`NativeCase:824-857`, `_ready_case:3722-3770`, `_case_rows:4170-4243`](../../../../../src/batocera_gow/host/native_integration.py). No new executable fixtures or test helpers were created.

## Decision impact

Use this maintained inventory as the baseline for selected-image focused/run-all planning. Retain direct stock-launcher game tests, ordinary initialization and per-case disposable state. Keep the44 parent suite and destructive transport release semantics explicit rather than hiding them behind a generic emulator result.

The required policy work is classification and consolidation: one authoritative scenario declaration, explicit applicability/prerequisites, blocked/incomplete required inputs, safe serial continuation, and common phase-aware test/diagnostic/cleanup results. Existing code is useful but does not yet implement the accepted full policy. Final image acceptance remains an installed-code run without development-code mounts; ROM/BIOS inputs are a separate read-only prerequisite, not forbidden development mounts.

## Follow-up questions

- Resolved: the user requires run-all to include every applicable defined runtime test/variant, including DuckStation OpenGL/Vulkan and all applicable MrBoom variants; the old required subset is not sufficient. Support all cases in a feature group, individual-case selection and multiple selectors in one invocation, resolving a deduplicated union in stable catalog order through the same definitions. Enumerate existing supported routes/producer test variants and selected-image applicability rather than silently excluding focused-only cases. Exact manifest/selector spelling remains technical design.
- Resolved: keep machine outcomes separate from `visual review pending`; either an operator or an agent may review retained required captures. Pending required review prevents claiming complete successful validation. Do not turn capture existence/geometry into content acceptance or allow visual approval to repair failed machine checks. Exact review-record schema remains technical design.
- How should the existing separately driven parent-input acceptance join the shared invocation without shipping host pytest/compiler orchestration into the application image?
- What exact prerequisite preflight and phase/result fields preserve missing versus malformed input, original test failure, diagnostic collection failure and unsafe cleanup? Existing skip/prerequisite control flow needs an explicit migration, not renamed labels.

### NES pre-chord capture and Pulse withdrawal

The v43.1 Wolf `all` run `77d71b30002f4e2f8e7a6c1ae22b10e9` and
exact-media packaged replay `0b703b1397e04370b1cf2fe86f39f1ce`
both reached live NES readiness and then captured a black game area
with the peripheral bezel intact. Neither reached the intentional
chord refusal. [`EmulatorProbe.observe`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py)
samples readiness separately from the retained pre-chord capture.
The accepted proof remains a nonblank capture and a live recheck of
the same process. A blank capture is not a screenshot transport error.

The original aggregate frame's central crop was uniformly black.
The passing development refusal's crop contained 60 non-black pixels
out of 230,400. This meets the existing rendered-pixel predicate;
it does not show recognizable gameplay or establish why the first
frame was black.

The first candidate's packaged replay failed on the second capture,
not on pixel admission. [`Desktop.screenshot`](../../../../../src/batocera_gow/runtime/native_diagnostics.py)
publishes its temporary image with a link that refuses an existing
destination. Keeping the rejected frame therefore blocked a fresh
capture. The regression fixture now requires exclusive publication
and exercises a blank frame followed by a separately captured frame.

For the aggregate failure, the 23 retained health origins match the
23 completed snapshot operations in order.
[`Coordinator._snapshot_rows`](../../../../../src/batocera_gow/host/native_integration.py)
appends one health origin per snapshot. The startup witness identifies
the exact owned app's route. In the last scenario sample the app route
was absent but the healthy reciprocal pair and its module remained.
Final cleanup independently proved the owned app, lobby and route absent.
The scenario journal pins the app ID but does not preserve its running
state at that sample. The focused replay did not reproduce the Pulse
interruption. Do not admit the route-less pair based on phase,
absence of a route, or later cleanup alone. A future occurrence needs
the exact app state from the same discovery sample.
