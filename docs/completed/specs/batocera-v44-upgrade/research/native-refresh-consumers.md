# Research: native clients with unspecified nested refresh

## Question

Does stock SDL2, EmulationStation or RetroArch require a nonzero native Wayland mode refresh to initialize and present under stock nested LabWC? Does the observed zero force a client-facing Wayland protocol adapter, or can a narrower command adapter leave native presentation alone?

The bounded answer is that zero does not force a global protocol adapter for these inspected paths. SDL2 explicitly handles unspecified refresh, and RetroArch has configured-rate fallbacks. A command adapter plus unchanged native presentation is a plausible qualification candidate at the initial 60 FPS producer rate. It is not yet proof of frontend/emulator success, and it does not by itself make RetroArch's timing settings follow a different producer rate. A query-only text correction is also not a complete command adapter. Mode-request semantics remain a separate requirement.

## Context

Owner: [v44 exploration](../explore.md). Read with [refresh propagation](moonlight-refresh-propagation.md), [native EGL investigation](native-client-egl.md) and [normal GPU trial](normal-gpu-native.md).

The accepted policy is to follow the active Wolf producer's nominal rate, fixed for that producer/session, using `GAMESCOPE_REFRESH` only with the correct producer identity. Start qualification at 60 FPS, not with an independent hard-coded 60. Reconnects and lobby joins can reuse an older producer. Nothing here changes that policy or accepts an architecture.

The earlier normal-GPU trial establishes actual unchanged native SDL and X11 SDL rendering/input success while the inner output still has unspecified refresh. Its whole-trial failure was the stock resolution helper's `unknown` result. The source investigation below did not execute ES or RetroArch; subsequent runtime evidence is linked separately. Neither trace reopens the resolved EGL device-exposure issue.

Subsequent [native adapter research](native-resolution-adapter.md) demonstrates unchanged EmulationStation standalone, an actual native RetroArch menu and the shipped MrBoom core through unchanged `/usr/bin/batocera-launch` under Wolf at1280×720 with a nominal60 producer. Parent visual inspection confirms all three screens. The disposable RetroArch menu configuration saves `video_refresh_rate=60.000000`, `crt_video_refresh_rate=60.000000`, Wayland/GL, VSync enabled, swap interval1, threading disabled and PulseAudio. The probe supplies no refresh override. The game's separately generated custom configuration selects GL, fullscreen1280×720, threading disabled, udev and PulseAudio, but contains no explicit refresh, CRT refresh, context, VSync or audio-sync assignment. Its actual runtime log proves native Wayland/NVIDIA GL, a60 FPS core and initialized PulseAudio; absent assignments are not measured effective defaults. This baseline does not establish general session-rate propagation, measured cadence, heard audio or persisted-userdata behavior.

## Method

This was background source research only. Read retained local evidence, the captured stock resolution helper, pinned Batocera package definitions and their selected SDL, EmulationStation and RetroArch sources over public HTTP. Inspected relevant fullscreen, output-mode, swap and timing-default functions. No tests, builds, formatters, emulator execution, remote actions, image downloads or stock changes occurred.

The survey stops at SDL2, the native frontend renderer and RetroArch's Wayland EGL/Vulkan context paths. It does not claim compatibility for every emulator or Xwayland refresh consumer.

### Source identity and version limits

| Component | Inspected identity | Evidence and limit |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Batocera source | `1d988bbdedc1d99609891b666badcd5bf18c6e64`, resolved from `batocera-44` for this research | This is a source reference, not a proven exact source/build match for the official image binaries exercised in the trial. |
| Buildroot submodule | `5054e58c3592fc8147335bd3f48a52cba5ebd9f4` | The pinned Batocera [submodule entry][buildroot-pin] identifies this source. |
| SDL2 | `2.32.10`, upstream `5d249570393f7a37e037abf22cd6012a4cc56a71` | The [Buildroot package][sdl-package] selects 2.32.10. The existing EGL note records the actual packaged `libSDL2-2.0.so.0.3200.10` hash. Version agreement does not establish absence of downstream changes. |
| EmulationStation | `04b2a9e6cee66e1b89434b8a2cfa23d952875e53` | The [Batocera package][es-package] selects this commit and depends on SDL2. Its x86 GL branch enables desktop OpenGL. The exact exercised image's ES binary was not attributed here. |
| RetroArch | `4b74434a30c534c763b60ba4cc16f6a94a611c5f`, reporting `1.22.2` in source | The [Batocera package][ra-package] selects this commit; [`version.all`][ra-version] supplies the version. The package conditionally enables Wayland/EGL/Vulkan and enables desktop OpenGL for x86-64. This is not a captured executable version/build identity. |

Batocera's [RetroArch patch 019][ra-input-patch] changes both Wayland context input-driver callbacks to return no Wayland input driver. It does not remove the shared output-mode listener or change the refresh/swap functions described below. This note does not assume unmodified upstream RetroArch wholesale, and does not qualify its separate input integration.

## Evidence

### SDL2 preserves zero as a valid unspecified mode

SDL2 2.32.10's [`SDL_DisplayMode` declaration][sdl-api] documents `refresh_rate` as the refresh rate "or zero for unspecified". Zero is not an API-level display-query error.

In [`display_handle_mode` and `display_handle_done`][sdl-modes], SDL's native Wayland backend:

- Accepts the current `wl_output.mode`, retaining width, height and refresh without rejecting zero.
- Converts mHz to integer Hz with `round(refresh / 1000.0)`. A zero remains zero.
- Adds a desktop display mode and assigns both the current and desktop mode using that value. It does not discard otherwise valid dimensions for lack of refresh.
- Can add smaller emulated fullscreen modes when `wp_viewporter` is available and mode emulation is enabled. [`AddEmulatedModes`][sdl-emulated-modes] copies the existing mode, including its refresh, then changes dimensions. This does not manufacture nonzero timing or a hardware mode list.

SDL's [`GetFullScreenDimensions`, `ConfigureWindowGeometry` and `Wayland_SetWindowFullscreen`][sdl-fullscreen] select buffer/window dimensions, use viewporter scaling where appropriate, and request shell fullscreen on an output. These are not requests to switch the nested backend's physical or producer refresh. The inspected native fullscreen path does not require a nonzero refresh before choosing dimensions.

[INFERENCE] The stock helper's refusal to return dimensions when its text parser cannot find Hz is narrower than SDL's display-mode contract. Fixing the helper's command input need not also rewrite SDL's native output events merely to obtain a usable window size.

### SDL2 swap timing does not divide by zero

In [`Wayland_GLES_SetSwapInterval` and `Wayland_GLES_SwapWindow`][sdl-swap], SDL stores the requested swap interval but sets real EGL swap interval to zero. SDL performs its own compositor frame-callback wait for nonzero intervals. The maximum callback wait is:

```text
current_mode.refresh_rate != 0 ? 3000 / refresh_rate milliseconds : 50 milliseconds
```

For an unspecified rate, the code uses 50 ms, not division by zero and not a refusal to swap. For a reported 60 Hz rate the same expression is also 50 ms. This is a stall timeout, not a 20 FPS target. A timely callback can release the wait before the deadline. [`gles_swap_frame_done`][sdl-frame-callback] marks the window ready and rearms a `wl_surface.frame` callback. The double-buffer branch changes whether SDL swaps before or after that wait.

The backend still calls real `eglSwapBuffers`. Hidden windows skip swaps; callback deadlines do not prove the driver call itself cannot stall. The previously recorded focus timeout remains unexplained, even though later instrumented trials passed. Numeric mode metadata is not a demonstrated repair for that event.

[INFERENCE] SDL's native presentation can follow compositor callback cadence even when its mode rate is zero. This fits the already observed rendered SDL trial. Neither source nor that diagnostic measures sustained producer, encoder or Moonlight presentation cadence.

### EmulationStation's inspected renderer needs dimensions, not positive Hz

In the pinned frontend [`Renderer::createWindow`][es-renderer], SDL initializes video, `SDL_GetDesktopDisplayMode` supplies default dimensions, and the renderer uses `dispMode.w` and `dispMode.h`. Settings or monitor bounds can override dimensions. It does not test `dispMode.refresh_rate` or derive a frame period from it before `SDL_CreateWindow`.

The x86-relevant [`OpenGL21Renderer`][es-gl] creates an SDL GL context. With VSync enabled it tries `SDL_GL_SetSwapInterval(1)`, then `-1` on failure; presentation uses `SDL_GL_SwapWindow`. The [main loop][es-main] derives elapsed time from `SDL_GetTicks`, applies an optional configured FPS limit, and swaps. The inspected renderer/main-loop code has no positive-mode-refresh prerequisite.

[INFERENCE] ES's native window/render path therefore gives no source reason to insert a protocol-wide nominal refresh just to initialize. This is not frontend acceptance. Its stock startup, output selection, launch/restore commands and user configuration can fail separately, and the existing SDL diagnostic did not launch real ES.

### RetroArch discovers zero directly, then has configured-rate fallbacks

RetroArch's shared [`wl_output_handle_mode`][ra-output] stores the received width, height and refresh. [`gfx_ctx_wl_get_refresh_rate`][ra-common-refresh] returns the current output refresh divided by 1000, or zero if no current output is selected. Both [EGL][ra-wayland-egl] and [Vulkan][ra-wayland-vk] context-driver tables use this function. A `wlr-randr` command adapter will not change this value.

For the ordinary GL driver, [`gl2_get_refresh_rate`][ra-gl-refresh] forwards the context value, including zero. [`video_driver_get_refresh_rate`][ra-video-refresh] returns the driver query result or zero when no query exists. The [runloop][ra-runloop-refresh] then explicitly uses configured `video_refresh_rate` when the polled rate is zero for:

- The `RETRO_ENVIRONMENT_GET_TARGET_REFRESH_RATE` value exposed to cores.
- Its reported VSync-limited throttle rate.

The configuration is a separate timing input. [`configuration.c`][ra-config] registers `video_refresh_rate` with `DEFAULT_REFRESH_RATE`. On ordinary Linux that [default][ra-defaults] is 60, not a measurement, not `GAMESCOPE_REFRESH`, and not 59.94. Other relevant upstream defaults are VSync enabled, swap interval 1, windowed fullscreen enabled and maximum swapchain images 3. Autoswitch defaults to exclusive fullscreen only. Batocera-generated configuration and existing userdata can override them.

The pinned Batocera [`Libretro.get_custom_config` and `set_config`][batocera-ra-config] create or reuse `retroarchcustom.cfg`, set fullscreen dimensions from the selected resolution, set `video_fullscreen = True`, and read the VRR runloop setting. This file contains no `video_refresh_rate`, `video_windowed_fullscreen` or `video_autoswitch_refresh_rate` assignment. It does not establish the effective settings of an existing userdata configuration or every generic override route.

The inspected source already provides a possible configuration route without stock patches. [Libretro command generation](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch-libretro/batocera_launch_libretro/emulator.py#L278-L344) applies `retroarch.*` settings after `set_config` and writes the generated custom configuration. [Config.items](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/config/config.py#L153-L160) removes that prefix. Thus `global.retroarch.video_refresh_rate` derived from the actual producer is a candidate timing input, not a need to modify Batocera or rewrite Wayland metadata.

This route has precedence limits. [Configuration loading](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/config/config.py#L233-L255) prefers game/folder/system settings over global settings. A user-specified `configfile` bypasses this generated-config branch, and later system/game/overlay append configurations can override its values. A global setting is therefore not universal enforcement. Fresh native experiments must establish the actual selected configuration and rate; source support and numeric configuration alone do not prove cadence or unchanged gameplay speed.

The resumed official-image experiment now exercises this difference. In fresh nominal120 control07, native nested refresh remains0 and the unmodified standalone RetroArch menu saves `video_refresh_rate=60.000000` and `crt_video_refresh_rate=60.000000`. The actual stock-launched game custom configuration contains no refresh assignment. In metadata-derived override08, the real runner environment reports1280×720/120 and the unchanged stock generator emits `video_refresh_rate="120"` after the disposable configuration supplies the supported setting. Actual MrBoom rendering passes and its capture was visually inspected. This proves the configuration route, not measured120-FPS delivery, correct gameplay speed or universal handling of custom configs.

The distinction matters beyond a query. [`video_driver_build_info`][ra-frame-time] copies configured `video_refresh_rate` and calculates its frame-time target from that setting. [`driver_adjust_system_rates`][ra-system-rates] also starts from the configured value for video/audio timing calculations. [INFERENCE] Compositor callbacks can pace presentation without making all of RetroArch's timing and core-facing assumptions match a 75 or 120 FPS producer. A passing 60 FPS baseline would not qualify those rates by extension. Even a core-output metadata rewrite alone would need evidence that effective timing settings also agree.

### Ticket04 exact-stock configuration extension finding

Read-only inspection on2026-11-23 resolves an important gap in the candidate above. The supported `global.retroarch.video_refresh_rate` key exists, but the inspected stock launcher has no supported separate project-default file, include directory, environment selector or generic CLI setting override that feeds this key into normal generation. Supplying it automatically without changing either stock or `/userdata/system/batocera.conf` is therefore blocked under the current preservation boundary. This is a source-backed negative finding for the selected44 artifact, not a rejection of the supported setting itself.

The inspected bytes came directly from the retained ticket03 final root archive, image `sha256:046acc789298684e9378ebad8b1aa37340539121d36073274c21124b1ee5b44d`. Its build manifest records archive SHA256 `37413bd7160b9b60362812f806b9e811164b3062fe90d83da2e0ea0c192d0d72`. Member contents were read as data with Python's `tarfile`, without extracting or executing stock code. The normal archive reader refused the17.6GB archive, so the bounded member reader was used. No image build, native action, test, formatter, lint or check ran during this inspection.

All paths in this table are below `/usr/lib/python3.14/site-packages/` in that archive. Line numbers refer to those exact member bytes, not an assumed matching release-tag commit.

| Stock member                           | Relevant lines and observed contract                                                                                                                                                                                                                                                 |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `batocera_launch/config/config.py`     | 47-54 selects game, immediate parent folder, then system.233-256 loads only `KeyValueConfig(BATOCERA_CONF)`, resolves those scopes above global, then fixed system defaults.319-332 adds only named netplay/state CLI inputs.157-164 strips `retroarch.` for the generator.          |
| `batocera_common/key_value_config.py`  | 59-78 initializes a case-sensitive noninterpolating ConfigParser and reads only the selected file's text with `read_string`. No include/drop-in expansion.118-129 omits empty, `default` and `auto` values from ordinary scope loading.                                              |
| `batocera_common/configparser.py`      | 23-31 only changes key case handling. It does not add include semantics.                                                                                                                                                                                                             |
| `batocera_common/paths.py`             | 31-44 fixes `BATOCERA_CONF` at `/userdata/system/batocera.conf`.49 names `SYSCONFIG`, but the audited `SystemConfig.load` does not read it as another launch-policy layer.                                                                                                           |
| `batocera_launch/config/defaults.py`   | 35-71 reads only stock `config.yml` and optional `config-arch.yml`; merges generic default, architecture default, generic system and architecture system, then flattens options. No user/project defaults directory or environment substitution.                                     |
| `batocera_launch/paths.py`             | 36-38 fixes launch defaults below `/usr/share/batocera/launch/defaults`.                                                                                                                                                                                                             |
| `batocera_launch/cli/arguments.py`     | 94-131 declares stock launcher options. No alternate batocera.conf path, defaults-file selector or arbitrary setting argument.                                                                                                                                                       |
| `batocera_launch_libretro/emulator.py` | 278-308 uses explicit resolved `configfile` unchanged or generates `retroarchcustom.cfg` and applies resolved `retroarch.*` keys.315-322 emits actual `--config`.331-348 appends existing system, ROM-source-name, ROM-id, overlay-source-name and overlay-id configs in that order. |

The selected configuration-loader and generator members agreed with the archive inspection. Public upstream defaults corroborate the fixed YAML paths; the artifact finding rests on inspected stock members, not an assumed release-tag match.

`GAMESCOPE_REFRESH` is not consumed by these setting loaders. Passing it through startup's environment does not supply a RetroArch setting. A separate generated batocera.conf-style file is ignored unless something changes the fixed input route. Adding `include=...` merely creates an unrelated key; `#include` is a comment to this loader. RetroArch's own `#include` support is a different parser and does not make Batocera include a global setting. Choosing an explicit RetroArch configfile or injecting an appendconfig is not an equivalent default route: the former skips normal generation, and a later appended project value would override user policy.

The existing project [scoped installer](../../../../../src/batocera_gow/runtime/system_override.py) installs absent `es_systems_*.cfg` catalog files and preserves modified/conflicting commands. It does not mutate `batocera.conf` or provide launch defaults. [State initialization](../../../../../src/batocera_gow/runtime/runtime.py) uses stock `S12populateshare` to seed the absent owned home, validates `system/batocera.conf` and records whole-home ownership. That marker does not establish ownership of an individual timing key. The [DuckStation probe fixture](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py) explicitly appends disposable PSX settings to its isolated test batocera.conf; it is not a production default installer or authorization to edit operator policy.

The policy distinction matters across sessions:

| Existing state before fresh producer                 | Source-derived result without a new policy write                                                                                                                                                                                                                                                                                                                                                |
| ---------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| No refresh setting, producer60                       | Ordinary RetroArch Linux default happens to be60. The generated file need not contain an explicit setting, so numeric generation acceptance is not established.                                                                                                                                                                                                                                 |
| Same absent setting, next fresh producer120          | Neither loader derives120 from the environment. The existing research control already records the menu remaining60 and no generated refresh assignment.                                                                                                                                                                                                                                         |
| Preexisting global refresh60, next fresh producer120 | Global60 remains normal user policy and reaches generation unless a higher scope wins. Replacing it with120 would overwrite policy.                                                                                                                                                                                                                                                             |
| System, immediate-folder or game refresh override    | Game > immediate folder > system > global. An `auto`/`default`/empty higher-scope value is filtered, not an instruction to erase all lower-scope settings. Inspect actual generated output rather than assume global wins.                                                                                                                                                                      |
| Explicit `configfile` at any resolved scope          | The generated branch and its `retroarch.*` application are bypassed. Inspect actual selected file and argv; do not describe it as receiving a generated default.                                                                                                                                                                                                                                |
| Later stock appendconfig defines refresh             | Later selected files win over the main generated or explicit file. A matching main file alone is insufficient.                                                                                                                                                                                                                                                                                  |
| Accepted startup absent-key supplier                 | The user approved this policy after the initial extension survey. The implemented journal admits an absent key, updates only an unchanged owned assignment, preserves user ownership even for equal values, and refuses unsafe reused generated timing before global writes. See the later implementation and exact-stock exercise below; actual fresh-120 native acceptance remains unchecked. |

RetroArch's pinned [config parser][timing-ra-parser] gives the first occurrence within each file priority at lines489-494/706-709 and lets a later appended file replace old keys at783-808. Its [configuration loader][timing-ra-config-load] processes `|` append paths in order at3868-3892, then runtime override paths at3895-3922. Core/content-directory/game automatic overrides have additional precedence at4563-4580 and4642-4715. Their live selection must be inspected separately; command argv alone does not prove the final in-memory value.

The read-only `inspect_retroarch_timing` API in [session_timing.py](../../../../../src/batocera_gow/runtime/session_timing.py), with [configuration/argv tests](../../../../../tests/unit/runtime/test_session_timing.py), reads the actual generated or explicit main configuration and ordered appendconfigs. It reports source/rate/agreement and refuses an agreement claim for unreadable files, includes, ambiguous argv, absent assignments or unsupported numeric values. It consumes stock's resolved output rather than implementing another game/folder/system/global resolver. Its agreement result is limited to the argv-selected configuration stack, not automatic runtime overrides, menu changes or measured cadence.

At the initial extension finding, no default supplier or persistent write was implemented. The later accepted policy and implementation below supersede that execution blocker, not the exact-stock negative API finding. Ticket04's fresh120 native criterion remains unchecked.

After reviewing the public plugin/lifecycle findings and actual configure-only precedence exercises, the user selected startup-time userdata configuration modification. [Exploration question9](../explore.md) records that choice. [timing_default.py](../../../../../src/batocera_gow/runtime/timing_default.py) now installs only an absent global key and updates only an unchanged project-owned assignment from the immutable actual producer receipt, before applications start and as the app identity. Initial existing keys remain user-owned even when equal to the producer. Edited or deleted owned keys permanently relinquish ownership; identical-byte rewrites are inherently indistinguishable from unchanged values and are not claimed detectable. The per-key journal records admitted ownership and the last installed assignment, with interrupted transactions refusing automatic repair. Atomic replacement preserves all unrelated bytes, mode, ownership and xattrs; already-correct files are not rewritten. Unmanaged direct generated timing, includes, duplicate timing assignments or values differing from the prior admitted owned rate refuse before any global-policy update. This conservatively refuses ambiguous reused output instead of inferring which game or human wrote it. No stock file, production43 home or user override is rewritten.

#### Public plugin and lifecycle extension inspection

The user's follow-up asks whether the existing middleman can supply the default in memory instead of writing persistent configuration. The project owns additive startup, the resolution command adapter and scoped emulator wrappers, not Batocera's configuration generator. The DuckStation wrapper runs after stock generation; the Xenia guard runs before the stock launcher but has no handle to its future resolved configuration. Neither is a general default-injection API.

Read-only inspection of the same exact03 archive found a real public plugin API that the earlier configuration-loader survey did not cover. Exact extracted members and their hashes are retained in the historical observation. Relevant member paths are relative to `/usr/lib/python3.14/site-packages/`.

| Exact stock member                                | Observed extension contract                                                                                                                                                                                                                                                                                                                            |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `batocera_launch/plugin_manager.py`               | 35-49 defines only `start` and `stop` hooks with `HookContext.config`.65-72 discovers additive `batocera_launch.plugins` entry points and calls each constructor without arguments.74-85 schedules each start hook through `asyncio.create_task(asyncio.to_thread(...))`; `ready()` is the completion barrier.52-56 logs and swallows hook exceptions. |
| `batocera_launch-44.0.dist-info/entry_points.txt` | 102-105 registers stock devfreq, power-mode and TDP plugins. This is a real extension group, not permission to replace a stock emulator registration.                                                                                                                                                                                                  |
| `batocera_launch/emulator.py`                     | 135 constructs `PluginManager(HookContext(self.config))`;143 schedules start.840 awaits actual emulator `configure()`, but854 waits for plugin readiness only afterward.879-883 loads `SystemConfig` before selecting and constructing the unchanged emulator.                                                                                         |
| `batocera_launch/asyncio.py`                      | 43-52 recursively runs executable userdata scripts.55-72 passes event and supplied positional arguments, not a configuration object or return value.                                                                                                                                                                                                   |
| `batocera_launch/cli/main.py`                     | 34-41 parses arguments and invokes stock `launch`; no project callback receives resolved settings here.                                                                                                                                                                                                                                                |

`HookContext` is frozen, but its actual `SystemConfig` exposes the mutable mapping API at `config/config.py:79-94`. Thus a start plugin can receive and mutate the real resolved settings. The missing guarantee is ordering, not access. Plugin start runs concurrently with preparation and configuration; the stock launcher does not await it before generation. A fast plugin might appear to work, but a slower admitted plugin can finish only after the generator consumes `retroarch.*`. Waiting inside that background hook cannot move the launcher's existing barrier. Hook exceptions also do not refuse launch. This API is unsuitable as a guaranteed pre-generation default supplier without a different supported synchronization point. No such additional plugin hook is defined in this exact manager.

The actual `gameStart` script occurs **before**, not after, generation: `emulator.py:828` enters `script_caller`, and840 calls `configure()`. However, `SystemConfig.load` has already completed at880 during emulator creation. The script receives only `event, system, emulator, core, rom` and executes in another process. It cannot mutate that existing Python configuration object, and changing the persistent file then would neither supply an in-memory default nor alter the settings already loaded. This corrects the tempting but unsupported claim that `gameStart` itself is a configgen callback.

The emulator entry-point registry is a separate extension group. Registering another `libretro` target or subclassing/replacing its stock generator would change emulator selection, not add a lifecycle default. The stock `before_run(command)` method at820-821 is explicitly for emulator subclasses or mixins and runs at861, after generation; it is not an additional public plugin hook. RetroArch is selected through absolute `/usr/bin/retroarch` in the actual Libretro generator at72/315, so a PATH wrapper alone does not intercept that stock launch.

The later `ready()` call does not offer an awaited post-generation callback. It merely waits for the already-running start tasks. A plugin that waited for a generated-file change and then edited the file would need a new filesystem synchronization scheme, not an existing lifecycle notification. `HookContext` has only resolved configuration, no emulator object, selected `Command`, generated-file handle, generation token or actual appendconfig argv. The plugin cannot obtain `Libretro.custom_config_path` through that context.

Editing generated output is narrower than editing `batocera.conf`, but it is not automatically transient or precedence-safe. The actual generator uses `/userdata/system/configs/retroarch/retroarchcustom.cfg` through `config_dir/custom_config_path` at223-228. `get_custom_config` at412-415 reuses an existing file; it is not an invocation-exclusive temporary file. Configure applies resolved `retroarch.*` settings at303-306, writes308 and copies the result to `common.rmp`313, before constructing argv315-348. A later edit would diverge from the copied result and could alter an existing user's generated-file assignment. An old unchanged project value would also survive the next producer unless ownership/update behavior were added. Explicit configfiles skip this generated branch entirely, and later appendconfigs still win. Inferring completion by a file existing admits stale prior output. Polling a file, watching close events or relying on thread speed is not the supported generation callback the user asked about.

The bounded comparison is therefore unfavorable to this particular output-hook route: there is no public post-generation callback to use, and filesystem interception adds ordering, ownership and preservation obligations absent from a true in-memory default. A private launch wrapper could explicitly load settings, fill an absent value, and invoke stock library code, but that would replace the normal stock CLI/control path and requires a contract decision. It is not already implemented, not equivalent to the current middlemen and not adopted here. These findings do not authorize either that alternative or persistent timing-key writes.

These are exact-source findings, not an exercised plugin or generated-configuration result. No stock module, registry, launcher, global import behavior or persistent configuration was changed. The public plugin API narrows the negative finding: there is real resolved-config access, but no deterministic pre-generation barrier. The coordinator must assess this finding before proposing another integration route or returning to the unaccepted persistent-key ownership policy.

#### Actual installed generation and precedence exercise

the historical observation records a configure-only exercise against installed, unchanged stock Python3.14.5 and Libretro generator in retained03 image `sha256:046acc789298684e9378ebad8b1aa37340539121d36073274c21124b1ee5b44d`. Docker used `--network none --read-only`, UID/GID1000, a read-only current-source bind and a newly owned tmpfs `/userdata`. There was no host virtualenv, native display, producer, `Command.run`, game execution, stock patch or plugin. Fixture geometry was supplied explicitly to the generator; it is not native mode evidence. All listed refresh numbers are deliberately different explicit fixture user values, not a proposed default or producer selection.

The probe used the actual argument parser, `Emulator.create`/`SystemConfig.load`, shipped `MrBoom.libretro` marker and core metadata, `Rom.prepare`, controller/wheel preparation and unchanged `Libretro.configure()`. It did not reproduce the generator's configuration-writing loop.

| Fixture state                                                         | Observed actual stock output                                                                                                                                 |
| --------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| No refresh assignment                                                 | Generated custom configuration has no active `video_refresh_rate`.                                                                                           |
| Global119                                                             | Generated119.                                                                                                                                                |
| Global119 and system117                                               | Generated117.                                                                                                                                                |
| Add immediate-folder115                                               | Generated115.                                                                                                                                                |
| Add game113                                                           | Generated113.                                                                                                                                                |
| No resolved assignment; directly edited reused custom file107         | Stock generation preserves107.                                                                                                                               |
| Explicit configfile103, global119, system append101 and game append99 | Actual argv selects the explicit main file, then system and game append files in that order. Generated, explicit and append file bytes all remain unchanged. |

Each generation also leaves the fixture's `batocera.conf` bytes unchanged. Initial absent custom/core-options files produce retained stock read-error diagnostics before their normal creation; the exercise exits0 and asserts each result. The earlier baseline-only run is retained as `stock-generation-01.json`.

The direct-edit result matters to any later default proposal: a global `retroarch.video_refresh_rate` would be applied after reading that reused custom file and would replace its otherwise preserved timing assignment. Preserving resolved scope precedence alone therefore does not preserve every existing direct user edit. Such a conflict needs detection/reporting under an approved policy, not an assumed ownership claim. These exercises establish stock generation and argument selection only; they do not implement a default supplier, establish RetroArch's final in-memory timing or satisfy fresh120 native acceptance.

The subsequent the historical observation runs the current supplier and unchanged installed stock generator together. A uniquely owned Docker local-driver tmpfs volume is mounted at both actual `/userdata` and `/home/retro/userdata`; the image root and current-source bind are read-only, networking is disabled, the process is UID/GID1000 with all Docker capabilities dropped and NoNewPrivs. The recorded method uses the actual argument parser, `Emulator.create`, `Rom.prepare`, controller/wheel preparation and `Libretro.configure`, never `Command.run`. The supplier installs fixture-producer60, stock generates numeric60, then the next fixture-producer120 updates the unchanged owned key and stock generates numeric120. A repeated120 startup preserves the settings inode/mtime. Mode0640 and a user xattr survive both writes. A later direct generated107 edit refuses a144 update with settings, journal and generated bytes unchanged. Independent system117, folder115 and game113 precedence still wins above the owned global120; explicit main103 and ordered append101/99 retain their actual argv selection and all file bytes. Initial missing stock custom/core-option diagnostics are retained before their ordinary generation. Container exit and exact tmpfs-volume removal both return0. These are real supplier/configure boundaries with fixture producer metadata, not a current packaged build, native120 session, final in-memory timing or presentation evidence.

The review restart matrix is retained in the historical observation. The unchanged installed stock3.14.5 generator writes system117, folder115 or game113 from explicit current policy, then copies the full generated file to `configs/retroarch/config/remaps/common/common.rmp`. The supplier admits that value on the next same120 startup and on a fresh144 startup only when the global assignment remains project-owned and unchanged, a supported explicit scoped policy still contains that value and the pinned, owned, bounded copy matches all bytes. Both generated files retain the scoped value; only the owned global default moves to144, and the disagreement is reported. A subsequent raw107 edit diverging from the stock copy is refused before writes. The probe used a uniquely owned Docker tmpfs volume, read-only image/source, UID/GID1000, no network, no capabilities and NoNewPrivs; its volume removal passed.

The readonly policy reader follows the stock case-sensitive, interpolation-free, duplicate-last Latin1 key/value semantics for supported explicit timing keys. It does not resolve a second selected-game configuration or identify the last game. Exact retained stock parser bytes and their hash accompany the probe. Attribution is value-based, not cryptographic provenance or human intent. A copy alone cannot admit unmanagedraw107, because stock preserves and copies that too. Missing/tampered copies, unmatched values and policy removal refuse conservatively before writes. Matching edits to both generated files that also match current explicit policy cannot be distinguished from stock generation; the accepted limitation is not hidden by a new receipt or observer.

the historical observation repeats that unchanged-stock configure exercise against frozen supplier source `3f8341d3494b17c075be1a52764abc5913ad2d68b3006118fb6dea665bc791cf`, including its Python3.12-compatible case-sensitive parser subclass. The same three scoped restarts and direct107 no-write refusal passed under actual stock3.14.5; the independently owned tmpfs volume was removed. This remains configure-only proof, not an actual120 producer or game run.

### RetroArch native fullscreen is not producer mode switching

[`gfx_ctx_wl_set_video_mode_common_size` and `_fullscreen`][ra-common-fullscreen] set window/buffer size, scaling and the fullscreen output, then issue libdecor or `xdg_toplevel_set_fullscreen`. They do not send a wlr output-management mode request or control Wolf's producer rate.

The inspected [display-server selection][ra-display-server] has Win32, X11 and KMS cases. Ordinary Linux native Wayland uses the null display server. It has no `set_resolution` or resolution-list callbacks. The setter returns false when no implementation exists. Startup [refresh autoswitch][ra-startup-switch] requires `video_display_server_has_resolution_list`, so it has no native Wayland mode list to use here. This is distinct from Batocera shell-level mode requests made before launching RetroArch.

[INFERENCE] Adding an Hz value to native `wl_output` would improve discovery but would not create a missing native Wayland modesetting implementation, change LabWC's accepted custom refresh, or retune the producer. There is no source-backed reason to implement a global modesetting proxy merely because RetroArch fullscreen is used.

### RetroArch presentation also has paths independent of mode Hz

The [EGL context][ra-egl-swap] forwards swap interval to the actual EGL implementation. When configured maximum swapchain images is at most two, it additionally requests `wl_surface.frame` and waits with a fixed 50 ms deadline after the EGL swap. That wait does not derive a period from mode refresh. With the upstream default of three images, this explicit extra callback wait is not taken. [`egl_common.c`][ra-egl-forward] forwards actual `eglSwapInterval` and `eglSwapBuffers`, so SDL's self-managed EGL-zero-interval policy must not be attributed to RetroArch.

The [Vulkan context][ra-vk-swap] presents/acquires swapchain images and recreates the swapchain when its swap interval changes. It uses the same output refresh discovery helper, but does not calculate its own swap deadline by dividing by that zero mode value in the inspected context. Actual Vulkan WSI, driver behavior and end-to-end cadence remain unqualified.

## Findings

| Question | Source-backed result | Remaining boundary |
| ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| Must native SDL2 publish positive Hz to initialize? | No positive-rate prerequisite in the inspected mode-registration/window paths; unspecified refresh is part of SDL2's API. | Exact binary differences and real application initialization still matter. |
| Does zero disable native SDL callback pacing? | No. Nonzero swap intervals use callbacks, with a 50 ms timeout when refresh is unknown. | Healthy callbacks and sustained delivery need runtime evidence; EGL can still stall. |
| Does ES's native renderer require positive Hz? | Not in the pinned renderer/main loop. It uses dimensions and SDL swaps. | Stock startup and launcher operations are separate consumers. |
| Does RetroArch need a global protocol adapter merely to avoid zero discovery? | Its inspected paths tolerate zero and have configured-rate fallback. Native fullscreen does not require a refresh modeset. | Effective configured timing must match the producer; fallback 60 is not general rate propagation. |
| Is a query-only `wlr-randr` suffix fix enough? | No conclusion of completeness follows from native-client tolerance. The captured stock helper has both query and mode/output operations. | The command contract must cover actual frontend launch/restore requests, not claim success for unsupported rate changes. |

The evidence supports investigating the narrower command adapter before taking on a global client-facing protocol adapter. Preserve actual native geometry and callback delivery. Use the active producer rate for command-facing nominal mode metadata. At 60 FPS, RetroArch's ordinary default happens to agree numerically, but that coincidence is not an integration contract.

For other session rates, a command adapter alone cannot update native RetroArch discovery. A supported per-client timing configuration may be narrower than a protocol adapter, but this note does not authorize or select such a configuration. Conversely, a protocol adapter is not automatically sufficient, since RetroArch also uses its configured timing value. The next design decision needs the effective stock launch configuration and observable client cadence, not merely a nonzero `wayland-info` line.

## Dead ends / failures

- Do not reopen the old missing-primary-GPU EGL failure as a refresh problem. The normal-GPU trial already clears that diagnostic gate.
- Do not change the parent-facing `wl_output.mode` and expect nested wlroots to copy it. The existing refresh research establishes that the backend does not bind parent output globals and deliberately publishes unspecified nested refresh.
- Do not call SDL's 50 ms timeout its target refresh or a measured 20 FPS cap.
- Do not assume RetroArch's Wayland renderer is SDL's Wayland renderer because the executable also links SDL2. The inspected native EGL/Vulkan context code has its own output and swap handling.
- Do not treat upstream default 60 as proof that all native clients follow Wolf metadata, or infer a fractional rate from an integer producer setting.
- Do not advertise rate switching that neither unchanged LabWC nor the producer performs. Metadata, fullscreen scaling and producer timing are different operations.
- The initial broad GitHub recursive-tree responses were too large for useful targeted reading. Narrow directory/subtree queries supplied the package/source paths. No unavailable source or runtime result was replaced with a guessed binary identity.

## Reusable artifacts

This note and its immutable primary-source links are the new artifact. Existing runtime evidence remains in the linked research records and captured helper. No new fixture, executable, image or runtime capture was created.

## Decision impact

A global native-client protocol adapter is not a demonstrated prerequisite for the bounded SDL2/ES/RetroArch paths. Prefer a bounded evaluation of complete command behavior with untouched native presentation, while retaining an explicit way to establish effective client timing for the actual producer rate. This is a recommendation for investigation, not acceptance of a command adapter or permission to implement it.

A subsequent qualification must distinguish numeric queries, harmless selection of the already active session mode, actual resizing, unsupported refresh changes, native startup and actual presentation. It must not pass on a synthetic suffix or successful no-op acknowledgement alone.

## Follow-up questions

1. Which exact SDL, ES and RetroArch build identities and downstream changes are present in the official image being qualified? Package pins and SONAME agreement are insufficient for exact attribution.
2. The bounded fresh-menu and real stock-launcher configuration observations are recorded above. How do effective runtime timing, persisted userdata and separately qualified non-60 sessions interact? Do not substitute saved menu defaults for explicit game configuration or measured presentation.
3. Initial ES, native RetroArch menu and stock MrBoom rendering now pass. Application-level focus/input, hotkey exit and sustained presentation remain unqualified; the separate SDL diagnostic does not establish them.
4. At a separately qualified non-60 producer rate, do both core-facing timing and actual presentation follow that rate without rewriting native output protocols? If not, identify the failing client and setting/query before expanding to a global adapter.

[buildroot-pin]: https://api.github.com/repos/batocera-linux/batocera.linux/contents/buildroot?ref=1d988bbdedc1d99609891b666badcd5bf18c6e64
[sdl-package]: https://github.com/batocera-linux/buildroot/blob/5054e58c3592fc8147335bd3f48a52cba5ebd9f4/package/sdl2/sdl2.mk
[sdl-api]: https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/include/SDL_video.h#L43-L62
[sdl-modes]: https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/wayland/SDL_waylandvideo.c#L533-L680
[sdl-emulated-modes]: https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/wayland/SDL_waylandvideo.c#L394-L478
[sdl-fullscreen]: https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/wayland/SDL_waylandwindow.c
[sdl-swap]: https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/wayland/SDL_waylandopengles.c#L63-L204
[sdl-frame-callback]: https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/wayland/SDL_waylandwindow.c#L472-L484
[es-package]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulationstation/batocera-emulationstation/batocera-emulationstation.mk
[es-renderer]: https://github.com/batocera-linux/batocera-emulationstation/blob/04b2a9e6cee66e1b89434b8a2cfa23d952875e53/es-core/src/renderers/Renderer.cpp#L151-L269
[es-gl]: https://github.com/batocera-linux/batocera-emulationstation/blob/04b2a9e6cee66e1b89434b8a2cfa23d952875e53/es-core/src/renderers/Renderer_GL21.cpp#L295-L329
[es-main]: https://github.com/batocera-linux/batocera-emulationstation/blob/04b2a9e6cee66e1b89434b8a2cfa23d952875e53/es-app/src/main.cpp#L825-L849
[ra-package]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulators/retroarch/retroarch/retroarch.mk
[ra-version]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/version.all
[ra-input-patch]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulators/retroarch/retroarch/019-disable-wayland-events-by-wayland.patch
[ra-output]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/input/common/wayland_common.c#L693-L704
[ra-common-refresh]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/common/wayland_common.c#L1105-L1111
[ra-wayland-egl]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/drivers_context/wayland_ctx.c#L624-L661
[ra-wayland-vk]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/drivers_context/wayland_vk_ctx.c#L288-L323
[ra-gl-refresh]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/drivers/gl2.c#L5194-L5200
[ra-video-refresh]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/video_driver.c#L3408-L3415
[ra-runloop-refresh]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/runloop.c#L3287-L3359
[ra-config]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/configuration.c#L2352
[ra-defaults]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/config.def.h
[batocera-ra-config]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch-libretro/batocera_launch_libretro/emulator.py
[ra-frame-time]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/video_driver.c#L2995-L3110
[ra-system-rates]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/retroarch.c#L1380-L1438
[ra-common-fullscreen]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/common/wayland_common.c#L969-L1074
[ra-display-server]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/video_driver.c#L1117-L1226
[ra-startup-switch]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/retroarch.c#L1578-L1607
[ra-egl-swap]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/drivers_context/wayland_ctx.c#L494-L558
[ra-egl-forward]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/common/egl_common.c#L382-L410
[ra-vk-swap]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/drivers_context/wayland_vk_ctx.c#L167-L177
[timing-stock-defaults]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src/batocera-launch/batocera_launch/config/defaults.py
[timing-ra-parser]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/libretro-common/file/config_file.c
[timing-ra-config-load]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/configuration.c
