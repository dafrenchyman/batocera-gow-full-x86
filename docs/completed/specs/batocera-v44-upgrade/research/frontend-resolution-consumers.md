# Research: Stock frontend resolution consumers

## Question

Can unchanged stock EmulationStation and its game launcher use a fixed-session output through a narrow `PATH` adapter for `wlr-randr`, or do their mandatory mode operations require more than corrected query text?

A useful answer must distinguish command invocation from an actual mode change, and dimensions from refresh metadata. This note traces source behavior. It does not qualify EmulationStation, an emulator, a real output switch, or stream cadence.

## Context

Owner: [v44 exploration](../explore.md). Related evidence: [refresh propagation](moonlight-refresh-propagation.md), [normal-GPU native diagnostic](normal-gpu-native.md), and the retained stock resolution helper.

The accepted policy follows the actual active Wolf producer's nominal rate, fixed for the session. Qualification starts at 60 FPS; the implementation must not substitute a hard-coded 60 for session metadata. A reconnect or lobby join can reuse a producer. That ownership issue belongs to the refresh-propagation investigation.

The Batocera research pin is `1d988bbdedc1d99609891b666badcd5bf18c6e64`, resolved from `batocera-44`. It is not proven to identify the exact official image build. In particular, this pin no longer contains the old `configgen` package or `emulatorlauncher.py`. Its replacement is `python-src/batocera-launch`, version `44.0`, with the `batocera-launch` entry point. The generated default ES command invokes that entry point. Do not silently attach old configgen lifecycle claims to this source revision. Sources: [Batocera tree][btree], [launcher metadata][launchmeta], [generated ES command][escommand].

The ES recipe selects `batocera-linux/batocera-emulationstation` revision `04b2a9e6cee66e1b89434b8a2cfa23d952875e53`. This establishes the source input selected by the research pin, not the binary image's build provenance. Source: [recipe lines 6–11][recipe].

The retained stock image inventory contains `/usr/bin/batocera-launch` and Python 3.14 `batocera_launch` files, with no `/usr/bin/emulatorlauncher` entry. The parent also inspected the retained image through [disposable read-only readers](resolution-adapter-contract.md#method), reading actual `devices/video.py` and fingerprinting it, `launch.py` and the CLI without launching applications.

Independent hashes of the public source fetched for this note match the retained image's `batocera_launch/devices/video.py`, `batocera_launch/launch.py` and `batocera_launch/emulator.py`. The first two match the parent's direct image reads and the inventory; `emulator.py` matches the inventory entry. This binds the shared resolution lifecycle and its base caller to the actual retained image. It does not establish the whole build revision or ES binary provenance.

## Method

Used GitHub tree APIs to locate the pinned Batocera packages and ES source files. Read the retained helper and corresponding pinned source, the stock standalone launcher and LabWC autostart, launcher configuration and resolution lifecycle, and ES's command enumeration, mode menus, game launch return path and SDL renderer. Searched the ES C++ source and Batocera launch Python packages for direct resolution commands and mode/refresh helpers. Source locations came from the [Batocera tree][btree] and [ES tree][etree], not guessed historical paths.

No experiment was performed by this worker. The parent separately supplied a [networkless shell replay](resolution-adapter-contract.md#evidence) and the [read-only image inspection](resolution-adapter-contract.md#method). The replay is discussed only as shell argument/error evidence. It used synthetic nominal-rate query text and a backend that refused every write, not a compositor or Wolf producer. Source hashing here establishes file identity, not executed application behavior.

## Evidence

### Startup is not query-only

The stock LabWC [autostart][autostart] polls `wlr-randr` for success, with a five-second timeout, before starting `/usr/bin/emulationstation-standalone`. The standalone script has its own five-second readiness loop, then waits and retries if that loop fails. This is a real readiness dependency, not an optional menu feature. The helper also rejects most actions when its own `wlr-randr` query produces no text. Sources: autostart lines 4–15 and 32–34, [standalone lines 27–42 and 65–84][standalone], [helper lines 456–480][helper].

The normal single-output startup path does the following on every standalone configuration loop:

| Operation              | Source behavior                                                                                                                                               | Consequence for a fixed-session adapter                                                                                                           |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| Discover output        | Calls `listOutputs`, `currentOutput`, output settings and optional `outputModel`; screen-checker `--init` also records `listOutputs`.                         | Must preserve real connected output names and enabled state. A fabricated empty display or success-only readiness answer is not enough.           |
| Enable selected output | Unconditionally calls `batocera-resolution setOutput ...` at lines 238–248.                                                                                   | The helper generates `--output NAME --on --mode MODE` when a mode is available, even if the output is already enabled and already has that mode.  |
| Select boot resolution | Missing `es.resolution` calls `minTomaxResolution-secure`; a nonempty value calls `setMode VALUE`.                                                            | The missing-setting branch is not a general promise to leave the mode alone. It applies the default pixel cap. `auto` is also a real setter path. |
| Rotation               | Queries/reset rotation if no rotation is configured; otherwise applies supported system rotation.                                                             | Usually query-only for an already normal output, but transform writes remain possible.                                                            |
| Position               | Calls `repositionOutputs` when `display.position` is set and docked mode is inactive.                                                                         | A resolution-only adapter cannot swallow unrelated position writes.                                                                               |
| Size ES                | For LabWC, queries `currentResolution` and accepts only `^[0-9]+x[0-9]+$`. Valid output adds `--resolution W H --fullscreen-borderless` through `EXTRA_OPTS`. | Valid dimensions avoid relying solely on SDL's first-output size. Invalid dimensions omit these options rather than stop the shell script.        |

Sources: [standalone lines 44–67, 95–113, 166–289, 295–368 and 438–448][standalone]; [screen-checker lines 35–43][checker]; [helper `_get_enable_args`, lines 294–303, and `setOutput`, lines 611–670][helper]. The recipe inserts `EXTRA_OPTS` into the non-Xorg launch arguments; its Xorg branch differs. Source: [recipe lines 150–178 and install substitutions][recipe]. Exact image configuration remains unproven.

`setOutput` is more than a call to the mode tool. When the user's LabWC `rc.xml` exists, the unchanged helper also sets HDR configuration and invokes `batocera-labwc-config --reconfigure` with primary/secondary selections. A `wlr-randr` adapter leaves those stock side effects intact. Docking, multiple outputs and configured rotation take additional branches. Sources: [helper lines 615–626][helper], [standalone lines 98–118, 240–258 and 324–355][standalone].

### What ES itself consumes

ES `ApiSystem::getVideoModes` executes `batocera-resolution listModes`, optionally with `--screen`. `executeEnumerationScript` reads stdout lines and discards the status returned by `pclose`. Mode menu code splits each line at `:`, stores the first field as the configuration value, and displays the rest. It adds `AUTO` with value `auto`, separately from helper-provided entries. Sources: [ApiSystem lines 740–745 and 2141–2160][api], [GuiMenu lines 5511–5547][menu].

These are enumeration and settings operations, not immediate `setMode` calls inside ES. Global/system mode selections write `global.videomode` or the relevant system/game configuration key. The boot/ES resolution is a separate setting consumed by the standalone script. Sources: [GuiMenu lines 2954–2958, 5075–5079 and 5511–5547][menu], [standalone lines 260–289][standalone].

ES's renderer initializes SDL video, obtains desktop dimensions when no window size was supplied, and uses the selected window/fullscreen flags. The inspected startup and reactivation code uses display width/height, not a command-based refresh query. This does not prove that SDL itself ignores native refresh metadata. Source: [Renderer lines 147–168, 180–219 and 435–454][renderer].

On game return, `FileData::launchGame` fires `game-end` and reinitializes the ES window. It does not issue an additional `batocera-resolution setMode` there. The game launcher owns the restore described below. A restart of the standalone loop is different and repeats its output/mode configuration. Source: [FileData lines 713–778][filedata], [standalone lines 509–527][standalone].

### Launcher default, current, maximum and explicit modes

Configuration loading removes user section values equal to `auto`, `default` or an empty string before inheritance. The launcher then merges game/folder/system/global settings with packaged defaults. Generic packaged `videomode` is `default`, but x86-64 N64/N64DD defaults are `max-1920x1080`. Therefore the ES menu label `AUTO`, the literal helper `setMode auto`, and the launcher's effective `default` are not interchangeable operations. Sources: [key-value section filtering lines 118–129][keyvalue], [configuration lines 233–255][config], [generic defaults lines 1–8][defaults], [x86-64 defaults lines 17–22][xdefaults].

The shared `Emulator` preparation calls:

```python
prepare_resolution(self.config.video_mode == "default", self.target_video_mode)
```

`target_video_mode` normally returns the effective configured mode. The inspected Moonlight launcher overrides it to `default`; no universal claim about every emulator override follows from the base class alone. Sources: [Emulator lines 167–172 and 258–260][emulator], [Moonlight lines 59–61][moonlight].

The shared [resolution context manager, lines 285–331][video], has this exact lifecycle:

1. Read `original_mode` using `currentMode`.
2. If the configured mode is `default`, always invoke `minTomaxResolution`. Query the mode again afterward. With a default target, also query dimensions at this point.
3. Mark restore necessary if that post-cap mode string differs from the original.
4. If target is not `default` and differs from the current mode string, call `setMode TARGET` and mark restore necessary, even if the setter only logged a failure.
5. Obtain `currentResolution` before yielding to emulator preparation.
6. On context exit, restore `original_mode` only when the restore flag is set. Suppress exceptions from that restore attempt.

The `finally` containing restore starts around the `yield`, after the preparation queries. A failure before that `yield`, including an invalid dimension parse after an attempted switch, does not enter this restore block. Source: [video lines 312–331][video].

| Effective choice                             | Does shared game preparation call a setter?                                                                      | Does shared exit always restore?                                                  |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| `default`, current area within cap           | Calls `minTomaxResolution`, whose helper can exit without a `wlr-randr` write.                                   | No, provided the mode token remains identical.                                    |
| `default`, area above cap                    | Helper searches available modes and attempts a smaller one if found.                                             | Only if the subsequent current-mode token changed.                                |
| Exact current token such as `1280x720.60000` | No `setMode` when string-equal, and no default cap in the base path.                                             | No restore from this path.                                                        |
| `max-WxH`                                    | Usually differs from the canonical current token, so calls `setMode max-WxH`; the helper runs its cap algorithm. | Yes after reaching the yielded context, even when the cap made no change.         |
| Explicit unequal token                       | Calls `setMode TOKEN`.                                                                                           | Yes after reaching the yielded context, including when the setter logged refusal. |

Sources: [video lines 285–331][video] and [helper lines 305–387 and 532–560][helper].

There is no special literal `current` branch in the helper. Its current-mode interface returns a concrete token. Passing `current` as a setting would reach ordinary mode conversion, not select a documented keep-current operation. Source: [helper lines 265–276 and 538–559][helper].

### The helper's cap and mode formats

`minTomaxResolution` and `minTomaxResolution-secure` dispatch to the same function. Without a valid `WxH` parameter, the cap is `1920x1080`. It compares pixel area, not separate width and height limits, and exits zero before any write when the current area is already within the cap. Above the cap, it selects the available mode with the largest area that fits. No suitable listed mode means failure, not permission to invent a lower mode. If a refresh-bearing write fails, this path can retry dimensions alone. Sources: [helper lines 305–387 and 607–609][helper].

`setMode auto` and an empty mode use `_get_enable_args`. Its `_best_mode` favors a rate within 1 Hz of 60, then preferred resolution, then area and distance from 60. That is stock selection policy, not the accepted Wolf session-rate policy. With exactly one real session mode there is no alternative rate to choose; advertising several synthetic rates would expose them to this policy. Sources: [helper lines 278–303 and 538–546][helper].

The text interfaces are different:

| Interface                | Successful form for nominal 60 and 1280×720 | Parsing dependency                                                                                                                                                                |
| ------------------------ | ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `wlr-randr` mode text    | `1280x720 px, 60.000000 Hz (current)`       | Stock current parser requires a decimal Hz suffix and a recognized current flag.                                                                                                  |
| `currentMode`            | `1280x720.60000`                            | Rate converted to rounded integer mHz. Missing current parse emits `unknown.0`.                                                                                                   |
| `currentResolution`      | `1280x720`                                  | Still depends on the refresh-bearing current parser, then swaps dimensions for 90/270 rotation. Missing parse emits `unknown` and exits 1.                                        |
| `refreshRate`            | `60.000000`                                 | Decimal Hz, with no units suffix. Missing parse exits 1 without a rate.                                                                                                           |
| `listModes`              | `1280x720.60000:1280x720 60.000000 Hz`      | Also includes two maximum entries. An available mode without refresh is listed as `.0`, even though current-mode parsing rejects it.                                              |
| Explicit `setMode` input | `1280x720.60000`                            | Converts listed mHz or legacy Hz forms into `1280x720@60.000000Hz`; nearest listed refresh must be within 0.0015 Hz. A bare `WxH` passes through without that listing validation. |

Sources: [helper lines 149–180, 240–276, 487–589 and 830–849][helper]. `currentMode` is an identity token as well as a query result: string changes affect restore decisions. Keep precision and formatting stable for a fixed session.

### Error handling can hide a failed switch

Launcher `get_current_resolution` splits stdout at `x` and converts both fields to integers, without checking the command's status first. `unknown` or empty output therefore fails preparation. `get_current_mode` and `get_refresh_rate` return the first stdout line and do not check exit status. `change_mode` logs nonzero status but does not raise. The shared subprocess helper defaults `check=False`. Sources: [video lines 47–89][video], [async helper lines 153–196][async].

The stock helper explicitly exits 1 when an ordinary explicit `setMode` backend call fails, but the `auto` branch falls through to the script's final `exit 0`. Some other write branches also log failure and then reach that final success status. A successful shell exit is not sufficient evidence that the requested mode was applied. Source: [helper lines 538–560, 659–670 and 865–867][helper].

The parent's [shell replay](resolution-adapter-contract.md#evidence) confirms this distinction for synthetic 60 and 120 query text. Queries parsed the supplied dimensions and nominal rate. Both `auto` and the explicit same-mode request emitted a refresh-bearing backend write. The recorder refused both with status 73; `auto` nevertheless returned 0, while explicit mode returned 1. These are shell semantics only. The replay proves neither rate, successful mode application, nor emulator startup.

### Refresh is not just an extra dimension field

Most shared startup work needs dimensions, but its helper refuses to produce even those dimensions when the nested output has no refresh suffix. Corrected command text can repair that particular dependency without changing native Wayland metadata. Source: [helper current parser and currentResolution][helper]; actual zero-refresh output is retained in [refresh propagation](moonlight-refresh-propagation.md).

There are also direct refresh consumers. BigPEmu's launch configuration calls `get_refresh_rate`, parses a float and rounds it into `DisplayFrequency`. That is not merely a window-size query. Source: [BigPEmu lines 280–286][bigpemu]. The pinned RetroArch launcher sets fullscreen dimensions and `video_fullscreen=True`; those assignments do not establish native refresh discovery or a positive generated refresh override. Source: [RetroArch launch configuration lines 731–752][ralaunch]. Native consumers are a separate research boundary, not covered by a `PATH` adapter.

## Findings

A query-only `wlr-randr` wrapper is insufficient for unchanged stock startup. Even with default settings and one already-correct output, `setOutput` generates an enable-and-mode write. An explicit boot setting of `auto` also generates a mode write. Fixed-session policy can avoid an actual change, but it cannot promise that stock code will never request one.

The shared game lifecycle is narrower than an unconditional set/restore cycle. A genuine effective `default` at an unchanged output within the area cap avoids game-specific backend switching and restore. Exact current-token selection can avoid that part too. Maximum and unequal explicit settings still take setter/restore paths. Frontend restarts repeat mandatory output configuration. The launcher lifecycle files match the retained stock image as recorded above; ES source selection still rests on the recipe rather than a binary provenance match.

[INFERENCE] A narrowly reusable command adapter contract remains plausible for this command boundary, provided it does all of the following:

- Preserve real output names, connectivity, dimensions, transform, position and existing nonzero mode metadata. Supply the verified active producer's nominal rate only for the deliberately unspecified session mode, in the decimal format stock parsing requires.
- Keep queries stable and readiness truthful. All stock callers must inherit the intended `PATH`; the unchanged helper assigns the name `wlr-randr`, not a configurable executable environment variable.
- Handle mandatory selection of the already-current virtual mode as an actual validated selection of that mode, including `--on --mode` combinations. Do not forward an invented nonzero custom refresh to a backend that rejects it, and do not acknowledge arbitrary requested modes as successful no-ops.
- Preserve unrelated supported operations and errors. Unsupported real resize/refresh changes need a clear failure, not success text or silently pinned dimensions. An unchanged stock caller may still ignore that failure, so result qualification must inspect applied state rather than only caller exit status.
- Treat max-mode requests and restore tokens as part of the reachable command contract. A sole session mode above the requested cap does not magically satisfy the cap; a sole mode below it can satisfy it without changing dimensions.

This is a candidate boundary, not an accepted architecture. The parent's adapter-contract note owns implementation choices. Nothing here proves that native SDL, EGL, Qt, Vulkan or Xwayland clients need no protocol-layer work.

## Dead ends / failures

- Do not equate AUTO in an ES game menu with directly executing helper `setMode auto`.
- Do not call `default` a blanket keep-current setting. It invokes the stock cap operation, and startup independently enables/selects an output mode.
- Do not infer successful startup from corrected `currentResolution` text, or successful mode application from `auto` returning zero.
- Do not advertise several rates simply to make the helper's current parser happy. Stock `_best_mode` has its own near-60 preference.
- The initial bulk source read encountered a non-UTF-8 ES source file. Re-reading source with replacement decoding completed the text search; this was not a runtime failure.

## Reusable artifacts

The pinned public sources below and [shell replay findings](resolution-adapter-contract.md#evidence) preserve the interfaces and failure behavior. Image inspection established correspondence for the listed launcher files, not whole-image or ES binary provenance. No new runtime artifact was created.

## Decision impact

Prioritize the smaller command boundary for a separately authorized qualification, but include mode requests from the first trial. A successful query-only trial would leave a known startup dependency untested. Preserve the official Batocera files and do not interpret this source investigation as permission to patch them or launch remote workloads.

The v43.1 project integration cannot be assumed to work unchanged with the new launcher identity. The current [DuckStation ES override](../../../../../build-assets/runtime/es_systems_gow_duckstation.cfg), line 24, directly names `/usr/bin/emulatorlauncher`, while [Xenia's wrapper](../../../../../src/batocera_gow/runtime/xenia_wrapper.py), lines 34 and 415–417, executes that same absolute path after preflight. [DuckStation installation validation](../../../../../src/batocera_gow/runtime/duckstation_install.py), line 41, requires that older path. [Lifecycle classification](../../../../../src/batocera_gow/runtime/emulator_lifecycle.py), lines 33–35 and 256–287, also binds to Python 3.12 configgen paths and logger records. These are migration dependencies for later authorized implementation, not reasons to add an obsolete alias or modify the working v43.1 integration during research. No product files were changed.

## Follow-up questions

1. Does the shipped ES binary match the recipe-selected revision, and do its installed standalone script and build arguments match this source trace? The shared launcher lifecycle files are now identified; that does not identify every frontend component.
2. Can the candidate command boundary truthfully complete stock's mandatory same-mode enable/select requests against nested LabWC, then report unchanged dimensions and the producer's nominal rate? This requires applied-state evidence, not only exit status.
3. Which native consumers require nonzero protocol metadata beyond these shell interfaces? That decides whether a command adapter suffices for the intended client set.

[btree]: https://api.github.com/repos/batocera-linux/batocera.linux/git/trees/1d988bbdedc1d99609891b666badcd5bf18c6e64?recursive=1
[etree]: https://api.github.com/repos/batocera-linux/batocera-emulationstation/git/trees/04b2a9e6cee66e1b89434b8a2cfa23d952875e53?recursive=1
[recipe]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulationstation/batocera-emulationstation/batocera-emulationstation.mk#L6-L11
[launchmeta]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/pyproject.toml#L1-L22
[escommand]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-es-system/batocera_es_system/es_systems.py#L50-L50
[standalone]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulationstation/batocera-emulationstation/emulationstation-standalone
[autostart]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulationstation/batocera-emulationstation/wayland/labwc/autostart#L4-L34
[checker]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/core/batocera-scripts/scripts/batocera-switch-screen-checker#L35-L43
[helper]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/core/batocera-resolution/scripts/resolution/batocera-resolution.wayland-labwc
[api]: https://github.com/batocera-linux/batocera-emulationstation/blob/04b2a9e6cee66e1b89434b8a2cfa23d952875e53/es-app/src/ApiSystem.cpp
[menu]: https://github.com/batocera-linux/batocera-emulationstation/blob/04b2a9e6cee66e1b89434b8a2cfa23d952875e53/es-app/src/guis/GuiMenu.cpp
[renderer]: https://github.com/batocera-linux/batocera-emulationstation/blob/04b2a9e6cee66e1b89434b8a2cfa23d952875e53/es-core/src/renderers/Renderer.cpp
[filedata]: https://github.com/batocera-linux/batocera-emulationstation/blob/04b2a9e6cee66e1b89434b8a2cfa23d952875e53/es-app/src/FileData.cpp#L713-L778
[keyvalue]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/python-batocera-common/batocera_common/key_value_config.py#L118-L129
[config]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/config/config.py#L210-L255
[defaults]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/resources/defaults/config.yml#L1-L8
[xdefaults]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/resources/defaults/config-x86_64.yml#L17-L22
[emulator]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/emulator.py
[moonlight]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/emulators/moonlight.py#L59-L61
[video]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/devices/video.py
[async]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/python-batocera-common/batocera_common/asyncio.py#L153-L196
[bigpemu]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/emulators/bigpemu.py#L280-L286
[ralaunch]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch-libretro/batocera_launch_libretro/emulator.py#L731-L752
