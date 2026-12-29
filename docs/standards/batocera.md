# Batocera integration and overrides

## Applicability

Read this standard when planning or changing Batocera startup, display/input integration, EmulationStation system commands, configgen integration, emulator wrappers or persistent userdata setup. It governs new and changed work alongside [shared standards](general.md). Policy and agreed designs are not claims of installed behavior; [current application state](../current/app.md) owns those claims.

## Preserve stock Batocera for upgrades

Do not modify the supplied stock Batocera payload to make our integration work. Keep its emulator binaries, configgen, libraries, system catalogs and controller/hotkey definitions intact. Do not carry a downstream Batocera source patch or replace a stock file with a project version. Supported userdata configuration and separate project-owned wrappers are additive integration, not permission to patch the upstream implementation.

This boundary is deliberate: a new official Batocera release should not require rebasing a collection of local source and binary patches. Keep compatibility fixes in our own startup/runtime assets and scoped userdata overrides so they can be reviewed, tested and removed independently.

This does not promise zero-work upgrades. Pin the upstream input, inspect changed setting/command consumers and wrapper assumptions, verify stock inventory preservation, and rerun affected native paths before qualifying a replacement image. If a solution requires modifying stock Batocera, stop and raise that conflict instead of silently weakening this constraint.

## Preserve keyboard, mouse and gamepad input

Preserve all three client input classes across image upgrades, display-backend changes and input adapters. Keyboard support includes frontend navigation and typing where stock applications support it. Mouse support includes movement, buttons and scrolling in mouse-capable applications, including emulator setup dialogs. Gamepad support includes navigation, gameplay and stock menu/exit shortcuts. Verify relative and absolute pointer modes when the affected transport supports both.

Before approving an input design, map each class from Moonlight/Wolf ingress through every compositor/adapter to its actual consumer. Record the replacement and its verification for any route being removed or filtered. Require explicit user approval for lost behavior; an internal device-count, isolation or duplicate-prevention rule is not permission to drop an input class. Preserve one delivery per source event without unnecessarily requiring unrelated input sources to share one device.

Regression tests must begin upstream of the changed boundary and observe application behavior downstream. A test that injects into the final device cannot prove that client input reaches that device. Cover keyboard press/release and modifiers, pointer movement/buttons/scrolling, gamepad actions, concurrent sources, focus transitions, held-input disconnect/release and duplicate prevention. Exercise affected native Wayland and stock-selected X11 consumers independently. Reuse existing test seams; keep failure-before/fix-after evidence for the reported regression.

Report evidence separately for keyboard, mouse and gamepad. Device discovery, a rendered frame, a synthetic shortcut or passing controller gameplay is not proof of the other input classes. Local/owned-compositor tests establish their stated boundary; real Moonlight video/audio/input and reconnect require client observations. Get the affected mechanics working first, then apply the lifecycle's full-suite and final-hook gates. Current compliance gaps belong in the owning ticket, not weakened assertions or claims that every emulator was tested.

### Common input regression checks

When a focused input case fails after a combined run passed, compare them on
the same exact resident image, with the same debug setting and fresh disposable
state. Check whether an earlier case moved the pointer, established focus or
changed the stock context. A combined pass does not qualify the isolated case.
Make any necessary setup explicit and prove the consumer still receives the
original input sequence with that setup alone.

When the stock shortcut reaches the final input device but the app sees
nothing, inspect the compositor's target at the event boundary before changing
controller mappings. Keyboard focus and an X11 pointer query before the click
do not prove LabWC delivered the click. Keep the decisive boundary evidence
in baseline private integration reports, even with debug off. Use verbose
debug events for supplemental project decisions, not raw input capture.

## Preferred override mechanisms

Use the narrowest mechanism that reaches the demonstrated failure while preserving stock behavior:

1. Prefer a supported Batocera setting or emulator-native setting that the pinned generator preserves. Check the actual consumer and precedence; a key accepted by one generator is not a universal configgen option.
2. Prefer a documented userdata customization over replacing a stock file. For frontend command changes, use a partial `es_systems_<project_name>.cfg` with only the affected system and fields. Retain the normal stock launcher and its frontend placeholders.
3. If generation overwrites the needed value or only a final executable argument can fix the failure, consider a narrowly scoped post-generation executable wrapper. Establish the actual generated command, environment merge and executable lookup before adopting it.

Do not bypass configgen to fix a graphics problem. It also owns controller configuration, emulator settings and the normal hotkey path. Do not replace stock generators, emulator binaries or vendor libraries as an incidental workaround. Keep project changes additive under the project-owned runtime and scoped userdata files.

Batocera [documents partial frontend overrides](https://wiki.batocera.org/emulationstation:customize_systems), not a universal post-configgen wrapper API. A wrapper selected through `PATH` depends on the generator emitting a bare executable name and the launcher preserving that path. An absolute generated executable path does not use this lookup. Record the source pin and recheck both assumptions on upgrades. The [pinned launcher audit](../completed/specs/wolf-integration/research/launcher-configuration-options.md#official-support-versus-executable-interception) contains the inspected consumers and source links.

## Process and configuration boundaries

Read the final generated configuration when deciding whether an override applies. Do not infer the renderer from a frontend preference that configgen may resolve or replace. Leave unrelated renderers and emulators unchanged; avoid global graphics flags or blanket library-path changes for a single-emulator issue.

A hook running as a separate child cannot change the launcher's environment by exporting variables. The inspected stock `gameStart` hooks run before generation and through a child process, not a sourced shell. Use such hooks for their documented lifecycle effects, not as an assumed late environment override. A service has the same parent/child limitation. See the [script documentation](https://wiki.batocera.org/launch_a_script) and [actual hook/configuration ordering](../completed/specs/wolf-integration/research/launcher-configuration-options.md#hooks-and-custom-configuration-are-not-interchangeable).

A wrapper must retain generated arguments and environment except for its explicitly justified correction, then `exec` the absolute stock binary. The absolute path prevents recursive lookup of the wrapper; `exec` preserves the final process and exit chain needed by supervision and native-exit checks. Do not reconstruct or discard stock launch arguments to simplify interception.

## Startup installation and ownership

For project-managed automatic installation, run setup in the additive container startup adapter after userdata is available and before EmulationStation reads its system catalog. Do not depend on Batocera's boot/service sequence when the container launches only the application.

Keep executable assets in the image's project-owned runtime. Keep only the scoped persistent configuration in the profile's userdata. Follow the existing `/userdata` to mounted-home arrangement; Wolf owns the home mount, so do not add another explicit home bind. Profile/runner identity selects persistent state, and a renamed runner is not a harmless display-name change. See [runtime operations](../../README.md#runtime-flow-on-wolf) and [profile boundaries](../current/app.md).

An install-if-missing setup must:

- Create its own absent override automatically, without requiring manual installation in each profile.
- Leave the expected installed file untouched on subsequent starts.
- Preserve and report a different file at its destination or a conflicting user command override instead of silently overwriting either.
- Leave other system definitions and profiles unchanged.

Install-if-missing is not an automatic update or migration policy. Define any later replacement policy explicitly before changing existing persistent files. Do not rely on unspecified ordering between conflicting partial system overlays.

## DuckStation visual-selection example

The implemented DuckStation adapter illustrates these rules. [Its exploration topic](../completed/specs/wolf-integration/explore.md#configgen-preserving-emulator-wrappers) owns the case-specific decisions; [current application state](../current/app.md#scoped-duckstation-opengl-correction) records image-bound qualification and deployment limits.

| Piece                                   | Agreed location                                                                   | Reason                                                                                                                        |
| --------------------------------------- | --------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Maintained installer and wrapper source | `src/batocera_gow/runtime/`, with non-Python launchers in `build-assets/runtime/` | Keep the compatibility code with the additive startup adapter.                                                                |
| Packaged wrapper                        | `/opt/gow-full-x86/emulator-wrappers/duckstation-qt`                              | A dedicated lookup directory intercepts only the explicitly provided executable, without replacing `/usr/bin/duckstation-qt`. |
| Partial PSX frontend override           | `/userdata/system/configs/emulationstation/es_systems_gow_duckstation.cfg`        | Use the documented persistent customization directory instead of editing the stock system catalog.                            |
| Final generated settings to inspect     | `/userdata/system/configs/duckstation/settings.ini`                               | The wrapper reads configgen's actual `GPU/Renderer` decision, not an earlier preference.                                      |

The partial command prepends the dedicated wrapper directory to `PATH` and invokes the release's stock launcher with the normal placeholders:43.1 uses `/usr/bin/emulatorlauncher`;44 uses `/usr/bin/batocera-launch`. The generated bare `duckstation-qt` command selects the wrapper after generation. On Qt XCB, only generated `OpenGL` receives Qt's `-visual <id>` correction; Vulkan and other renderer values pass through unchanged. Stock-selected native Qt Wayland skips X11 discovery and `-visual` for both renderers. Every route execs absolute stock `/usr/bin/duckstation-qt`, preserving configgen's platform choice rather than forcing xcb.

The [observed failure](../completed/specs/wolf-integration/research/duckstation-startup-failure.md#actual-egl-config-and-qt-window-trace) was a difference between the EGL config's native visual and Qt's actual X11 window visual, with `EGL_BAD_CONFIG` during surface creation. A [bounded corrected-visual comparison](../completed/specs/wolf-integration/research/duckstation-startup-failure.md#corrected-qt-visual-actual-surface-success) created the actual surface while retaining stock `LD_LIBRARY_PATH`. Library-path restoration alone had not solved the launch failure. The correction therefore targets the Qt window rather than imposing a global library override.

For the XCB route, X11 visual IDs are server- and screen-specific. The diagnostic `0x7d` is not a portable default. Select the visual automatically from the live EGL/X11 configuration and validate it on the actual screen; the Qt XCB consumer makes a stale or wrong-screen value unsafe. Do not require manual IDs or reuse a discovered ID across sessions. Discovery or validation failure stops that OpenGL launch with a clear diagnostic. Do not retry without the correction or switch to Vulkan to turn an OpenGL failure into a pass. An X11 visual does not describe a native Wayland surface; qualify explicitly selected OpenGL and Vulkan independently on the actual platform.

Surface creation is not game acceptance. Qualify actual rendered output and the approved native-exit/evidence/cleanup contract separately for each renderer; retain diagnostic failures as failures. The maintained PSX fixture uses supported `psx.bezel=none`, matching the working beta profile and avoiding the extra MangoHUD interposer that stock configgen adds for default bezels. This is a disposable test setting, not a global HUD policy or qualification of MangoHUD-enabled bezels. Consult the [testing guide](../../tests/README.md#duckstation-exit-smoke) and [fixture comparison](../completed/specs/wolf-integration/research/duckstation-startup-failure.md#native-regression-invocation-and-fixture-correction) for image-bound evidence and limits.

## Wine prefix initialization and controller readiness

A Wine `.update-timestamp` matching packaged `wine.inf` is not an initialization receipt. The [Xenia prefix comparison](../research/xenia-controller-discovery.md#write-isolated-copied-prefix-reproduction-and-initialization-update) reproduced zero Windows controllers in a preserved prefix copy despite that marker; a stock Wine initialization update restored discovery in the copy. The later actual-prefix repair restored operator-reported game input, but the original initialization failure remains unexplained.

Distinguish prefix initialization, Winebus registration/root-device startup, Windows controller recognition/opening and emulator guest input. A service key, mapped driver or successful Linux SDL probe does not qualify the complete path. Saved registry files can lag live Wine state, so bind offline observations to process lifetime rather than interpreting a mid-session file as the live registry.

Treat a production-prefix repair as an explicit persistent-state operation, not an incidental image upgrade or install-if-missing action. Preserve profile identity, settings and saves; establish backup, rollback, ownership, repeat-run behavior and affected native verification before adopting a migration. Protect external symlink targets when testing copies. A directory copy alone does not isolate writes.

The diagnostic initialization update retained a process-local Mono override. The [authorized beta-prefix repair](../research/xenia-controller-discovery.md#authorized-beta-prefix-repair) subsequently restored discovery across two cold observers without that override, followed by [operator-confirmed input through the normal launcher](../research/xenia-controller-discovery.md#normal-frontend-launch-and-operator-input-check). Keep that guest-input report distinct from the concurrent observer, which opened the controller but recorded no state transitions. This does not authorize globally disabling Mono, resetting prefixes or modifying stock Winebus/controller configuration.

Unlike DuckStation's session-specific visual correction, the observed Wine initialization repair persists in the prefix. Do not introduce an emulator wrapper merely to repeat a successful one-time repair before every launch. Establish a recurring failure and an accepted migration policy before automating persistent-state updates.

The maintained [Xbox360 preflight](../../src/batocera_gow/runtime/emulators/xenia/readiness.py) checks readiness before the release's stock launcher, not by intercepting Xenia's final executable: the Wine generator already invokes Wine during config generation. The [43.1 partial catalog](../../build-assets/runtime/es_systems_gow_xenia.cfg) wraps that release's Xbox360 command. The [44 partial catalog](../../build-assets/runtime/es_systems_gow_xenia_v44.cfg) retains the complete stock backend declarations and attaches the wrapper only to Wine-backed emulator/core commands; native Edge retains stock command/default selection without entering Wine setup. Preserve stock core-over-emulator-over-system command precedence, frontend arguments, configgen, controller mappings and hotkeys; do not add a second backend resolver.

Initialize only an absent prefix, as the application user, under the prefix's readiness lock. Keep Mono/menu-builder skips and Wine library lookup private to the check/setup processes; do not export them into the stock launcher. Wait for the newly created prefix's Wine server to finish before relying on saved registry files. A failed first-use setup remains preserved with an unfinished-setup file and refuses automatic retry. That file records failure, not successful readiness.

Before querying an existing prefix, require readable registry/driver files and a numeric `.update-timestamp` matching the packaged `wine.inf` modification time. This only admits the live query: a stale or missing marker can cause even `reg.exe` to initialize Wine implicitly. Reject redirected Wine build/data paths when their update compatibility cannot be established. Every admitted prefix still needs live service type/image/start policy, root-device class/hardware/service association, backing driver-class registration and readable Winebus driver checks. Ordinary Wine queries can perform session/registry bookkeeping; this is not a zero-write inspection.

Healthy prefixes launch without `wineboot --update`. Incomplete or incompatible existing prefixes stop with a diagnostic and require separately authorized operator-managed repair or migration. Do not remove the guard, write a success marker or reset the prefix to turn a failed check into a pass. [Disposable real-Wine verification](../research/xenia-controller-discovery.md#device-free-implementation-verification) establishes structural readiness and refusal behavior without a controller; it does not establish Windows device recognition or Xenia guest input.

## Startup-selected project diagnostics

Resolve strict `GOW_DEBUG=0|1` before startup effects, defaulting absence to off.
Carry the selected value through explicit bridge/application environments,
privilege-drop exec and project wrappers. Keep it fixed for the application
session, with no persistent userdata setting or live toggle. [Runtime activation](../../README.md#startup-selected-project-diagnostics)
owns the operator instructions and writer limits.

Project events use the existing stderr channel with fixed allowlisted fields
and values, bounded lines and bounded total output. Exclude raw argv,
environments, configurations, credentials, private media paths and child bytes.
Keep raw attributed diagnostics in separately protected evidence. Optional
events must not block on stderr, change its shared open-file-description flags
or permissions, or depend on reopening a restricted pipe after privilege drop.
Use a private single-buffer pipe and per-call nonblocking Linux splice for
inherited pipes. For the v44 stock launcher's Unix stream socket, use one
per-call nonblocking send of the whole bounded line. Do not enable network
socket output.
Disable events for full, unavailable or unsupported sinks without a blocking
fallback, retry, helper service or descriptor propagation through stock launchers.
Ordinary actionable errors and required failure evidence remain available off.

The flag must not change stock verbosity, selected renderer/platform,
configuration, input, recovery, owned handles, process lifetime, deadlines or
success predicates. Test parsing, real exec/environment propagation, refusal
and privacy locally, then fresh affected startup/wrapper/input behavior with
debug off and on for each supported stock selection. One selection or a local
fixture cannot qualify the other selection's installed behavior.

## Test-only emulator launch supervision

Consider a test-only supervisor (Linux child subreaper) when the stock
launcher can exit while an orphaned helper can still write to a required
log. Use it only for cases that need to prove the whole launch tree has
exited. Do not use it for ordinary gameplay, enable it with `GOW_DEBUG`, or
use it in a test meant to prove that container PID 1 adopts and reaps
orphans. The supervisor would take over that role.

Keep the stock launcher, generated arguments and environment unchanged.
Retain the original launcher's exit status and prove natural settlement
before teardown, within the existing deadline. The supervisor reports
process settlement; the collector reads the bounded private log separately.
Do not accept file EOF or forced cleanup as proof that the writers exited.
Test with a real orphan that can still write after the launcher exits.

The [DuckStation experiment](../completed/specs/optional-image-debug/research/ticket03-retained-smoke-blockers.md#spike-placement-at-creation-or-direct-output)
shows when this option helps and why a named pipe was not an equivalent
replacement. It is local evidence, not packaged qualification or a global
runner option.

## Comments and verification

Put non-obvious reasons beside the code that enforces them. Installer comments should explain pre-ES timing, idempotence and ownership protection. Wrapper comments should explain generated-setting precedence, renderer-specific pass-through, the pinned executable-lookup assumption, the correction's observed failure mechanism and the absolute final exec. Link the issue/research record rather than copying its experiment history. Do not add comments that merely restate commands.

Exercise first installation, repeated startup and conflicting existing configuration in disposable userdata before touching operator profiles. Exercise the correction and its unchanged renderer path through the normal stock launcher. A direct root-shell launch or isolated EGL probe does not establish frontend behavior: use the actual application UID, groups, environment and native session resources.

Preserve stock shortcut definitions and generated mappings; the additive adapter transports their output rather than replacing their policy. Verify affected previously working emulator paths when a shared startup or graphics change could affect them. Bind results to the actual packaged image and exercised selection; do not transfer another image's or emulator's success to the changed route. Native execution, profile installation and restarts still require their applicable authorization.
