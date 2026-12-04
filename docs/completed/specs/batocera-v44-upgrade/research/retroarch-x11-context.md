# Research: RetroArch stock X11 context selection

## Question

Why does ticket04's requested `x` RetroArch NoCore probe report `wayland`, and what is the smallest supported way to exercise a genuine stock X11 consumer without patching Batocera?

A conclusive cause must distinguish an unavailable preferred context from an attempted X11 context that fails to render. A proposed correction must use a context compiled into the actual image and retain proof of the selected renderer and real window backend. A requested environment value alone is not X11 evidence.

## Context

Owner: [ticket04](../tickets/04-labwc-session.md), under the Ready [specification](../spec.md) and its [accepted decisions](../explore.md). Related records are [packaged display provenance](packaged-display.md), [frontend resolution consumers](frontend-resolution-consumers.md), [native refresh consumers](native-refresh-consumers.md), [session alternatives](session-contracts.md) and [earlier native application research](upstream-native-labwc.md).

The selected design remains stock nested LabWC with native Wayland clients and stock Xwayland for X11 clients. Direct Wolf clients, a separate rootful Xwayland/Openbox arrangement, a different compositor and stock patches remain unselected. This research does not reopen those choices.

The failed candidate22 uses exact image `sha256:b83406817e584bc1207e635060f6d7405eebcc68c2b79a3a14cbf91e40a86b38`, declared source `8f8b1928c36437ef3b5277a470087ac221f2517790a96360bc377ed1e03d68c6` and runtime source `00caafb36200d9d95e4b987f6a6e637644d7e92d4294215c7df6e131e65119bb`. Its sole native grant is consumed. The case is `97136981e264406f826160ae65cfda3a`; the original failure remains a failure.

## Method

Read the full ticket, specification and exploration, the related research above, current application constraints and README isolation, the actual probe and host evidence validation, and the relevant synthetic regression fixtures. Followed the release recipe to its RetroArch source pin and inspected context registration, selection, identifiers, configuration precedence and feature reporting. Read the release's RetroArch patches, plus SDL2's explicit driver selection and the Batocera SDL priority patch.

Primary source inputs:

- Batocera research revision `1d988bbdedc1d99609891b666badcd5bf18c6e64`, previously resolved from `batocera-44`.
- Its [RetroArch recipe][ra-recipe] selects `4b74434a30c534c763b60ba4cc16f6a94a611c5f`, reporting version1.22.2. This is source provenance, not a proven build revision for the official image.
- SDL2 source `5d249570393f7a37e037abf22cd6012a4cc56a71`, version2.32.10, as identified in [native refresh research](native-refresh-consumers.md#source-identity-and-version-limits). The actual library filename agrees; filename/version agreement does not establish absence of downstream changes.

Reused the coordinator's existing exact-image `--features` receipt. Did not repeat that query.

Ran two narrowly CPU-only metadata queries against the exact existing local image. Both used `sudo -n docker run --rm`, unique owned names/labels, `--pull=never --network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges --user 1000:1000`, and stock Python with `-I -B`. There were no device, socket or volume binds. Python read ELF bytes as files; it did not load SDL/GL libraries, initialize a driver or connect to a display.

1. Read RetroArch and SDL2 SHA256, ELF dependencies, selected dynamic symbols and bounded string markers. Exit0 in0.495seconds.
2. Used the primary source's structure layouts to inspect static context/driver records and pointer arrays in those ELFs. Exit0 in2.462seconds.

Each container command and each independent exact-name absence query had a30-second limit. Both absence queries exited0 with no matching container. Exact commands, output and limits are retained in the private metadata receipt, static-table receipt and their first and second absence receipts. Public HTTP source reads had a30-second per-request limit and saved bytes/hashes in source receipts. No raw environment was captured.

No native or remote session, rendering, input, observer retry, build, test, linter or formatter ran. Production source, tests, dependencies, image, baseline and index were not changed.

## Evidence

### The failed probe requested a preference, not a strict upstream requirement

[`native_frontend.probe_menu`](../../../../../src/batocera_gow/runtime/native_frontend.py) accepts `wayland` or `x`. It writes one owned appendconfig containing `video_driver="gl"` and `video_context_driver="<context>"`, then runs:

```text
/usr/bin/retroarch --menu --verbose --config /etc/retroarch.cfg --appendconfig <owned-config>
```

It passes the existing application environment to the child. It does not set an SDL X11 selector for the second probe. `_wait_menu` requires the exact requested `[GL] Found GL context` value, an NVIDIA vendor/renderer line and an active RetroArch toplevel. The host's [`_validate_native_consumers`](../../../../../src/batocera_gow/host/native_integration.py) independently requires the two expected context identities and associated capture/log/cleanup records. That exact-context refusal is correct and must remain.

The actual second-consumer log reports RetroArch1.22.2, built Nov13 2026, registers Wayland interfaces, creates EGL1.5, then reports:

```text
[GL] Found GL context: "wayland".
[GL] Vendor: NVIDIA Corporation, Renderer: NVIDIA GeForce RTX 3090/PCIe/SSE2.
[GL] Version: 4.6.0 NVIDIA 570.195.03.
```

It does not show an attempted native GLX context or an X11 rendering failure. The producer report retains only the completed Wayland consumer and ends with `Stock menu context/rendering readiness deadline expired`. No X11 capture or returned-ES capture was reached.

The second appendconfig's bytes were not retained as a separate case artifact. Its requested value is established by the maintained probe source and frozen image/source binding, not by a recovered effective-config dump. Do not invent a live configuration readback for this failed process.

### Appendconfig precedence does not explain this as an ordinary base-config override

The pinned [configuration loader][ra-config] appends the CLI-selected files in `|` order before loading settings. The [parser][ra-parser] replaces old key-map entries with keys from the newly appended file. The [CLI help source][ra-cli] explicitly says appendconfigs take priority over `-c`. `video_context_driver` is an ordinary loaded array setting in [configuration.c][ra-setting]. Later override routes exist, so this is not a universal claim about every stock game configuration.

For this NoCore command there is one owned appendconfig and no explicit override argument. The expected source behavior is therefore that its `x` value wins over `/etc/retroarch.cfg`. More importantly, even a correctly loaded `x` cannot create an uncompiled context.

The decisive behavior is in [`video_context_driver_init_first`][ra-select]. It searches the compiled context list for a case-insensitive identifier match and tries it if present. If no match exists, or its initialization fails, it iterates the compiled list from the beginning and returns the first context that initializes. It does not turn an unsupported preferred identifier into an immediate fatal error. Native Wayland precedes the Linux X11/KMS/SDL choices in the [upstream registry][ra-registry].

The [GL driver][ra-gl-log] logs `ctx_driver->ident`, the selected context's identifier, rather than echoing the requested setting. Thus `Found GL context: "wayland"` is evidence of selected Wayland, not ambiguous wording for an X11 request.

### The exact stock build has an SDL GL route, not RetroArch's direct X11 contexts

The existing feature report says SDL2, Wayland, OpenGL and EGL are enabled and has no X11 line. That absence alone is not the conclusion. Its [reporting source][ra-features] emits the X11 line under `HAVE_X11`; the context [registry][ra-registry] independently gates direct GLX and X/EGL contexts on that same macro.

The release [recipe][ra-recipe] enables RetroArch X11 only when `BR2_PACKAGE_XSERVER_XORG_SERVER=y`; otherwise it passes `--disable-x11`. Selecting Xwayland is not this condition. The [Zen3 board][zen3] selects Wayland/LabWC and Xwayland and enables SDL X11 separately. This explains how the image can provide Xwayland and an X11-capable SDL library while RetroArch's own direct X11 code is unavailable. The recipe also enables desktop OpenGL for x86-64 and SDL2 when packaged. The downstream RetroArch patches inspected here do not replace the shared context-selection fallback or the feature-report X11 guard. Patch001 changes X11 keyboard/focus handling; it does not enable a missing driver.

Actual exact-image static evidence strengthens that source trace:

| File                                | Observed identity and relevant contents                                                                                                                                                  |
| ----------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/usr/bin/retroarch`                | 15345704bytes, SHA256 `30c5bad0b26f1a9ec7f22098bf40b9e60515c9b074b1c15fbe60fb3787472a9c`; links stock SDL2, Wayland, GL and EGL; imports SDL window/GL-context functions.                |
| `/usr/lib/libSDL2-2.0.so.0.3200.10` | 1720120bytes, SHA256 `f6109a2d68395efa891d03262fb55d05f52878855b99fd206edf2bf3f016f23f`; contains an X11 video bootstrap with a create callback pointing into an executable ELF section. |

The source-guided static-table reconstruction finds the null-terminated RetroArch pointer sequence at virtual address `0x10f0fa0`:

```text
wayland -> kms -> gl_sdl -> null -> NULL
```

Each pointed-to record has the source-layout identifier at byte200 and its initial callbacks point into executable sections. The scan also finds a suffix of this same sequence, not a second independent registry. It finds SDL's `x11` record at `0x1a29c0`, with description `SDL X11 video driver`, matching [the SDL source record][sdl-x11]. These are static, source-layout-guided interpretations, not recovered original symbol names or an executed driver enumeration. Together with the source guards, recipe and feature report, they support the compiled-context diagnosis without relying on a missing label or a stray string alone.

RetroArch has no selected `glX*` or `XOpenDisplay` dynamic imports in this metadata query. SDL's own direct dependencies do not list libX11 either. Neither absence is an X11 capability test by itself: [SDL dynamically loads X11 symbols][sdl-x11-create]. Its actual compiled X11 bootstrap is the positive evidence for the mediated route.

### Identifiers matter

The pinned source's actual context identifiers are:

| Purpose           | `video_context_driver` identifier | Required source guard                             |
| ----------------- | --------------------------------- | ------------------------------------------------- |
| Native Wayland GL | `wayland`                         | `HAVE_WAYLAND`                                    |
| Direct X11 GLX    | `x`                               | `HAVE_X11`, desktop OpenGL and no GLES-only build |
| Direct X11 EGL    | `egl_x`                           | `HAVE_X11`, `HAVE_OPENGL`, `HAVE_EGL`             |
| SDL-mediated GL   | `gl_sdl`                          | SDL/SDL2 plus desktop OpenGL, outside Cocoa       |

Sources: [registry][ra-registry], [GLX table][ra-x], [X/EGL table][ra-xegl], [SDL GL table][ra-sdl-table]. Neither `x-egl` nor `sdl2` is the identifier for these GL contexts. `video_driver="sdl2"` is a different video-driver selection, not the smallest correction to this existing GL diagnostic. Switching `x` to `egl_x` would still request a direct X11 context absent from the reconstructed stock GL list.

### SDL can select X11, but RetroArch can still fall back

The [SDL GL context][ra-sdl] initializes SDL video, creates an `SDL_WINDOW_OPENGL` window and calls `SDL_GL_CreateContext`. SDL's [hint definition][sdl-hint] names `SDL_VIDEODRIVER`; its [hint reader][sdl-hint-read] reads the environment. The [video initializer][sdl-select] handles an explicit single `x11` choice by looking up that backend alone. If it cannot create or initialize it, SDL returns failure rather than silently selecting Wayland. Its [X11 creator][sdl-x11-create] dynamically loads X11 symbols and opens the `DISPLAY` connection.

The Batocera [SDL priority patch][sdl-priority] moves Wayland ahead of X11 in automatic selection. Leaving SDL unselected is therefore not a reliable X11 probe even when RetroArch selects `gl_sdl`.

There are two distinct fallback boundaries:

1. SDL with the single explicit selector `SDL_VIDEODRIVER=x11` does not automatically try its Wayland backend.
2. If SDL initialization fails, RetroArch's `gl_sdl` initializer returns failure. RetroArch's shared context selector can then try its other compiled contexts, including native Wayland. The qualifier must reject that fallback by requiring actual `gl_sdl`, never accept whichever context succeeds.

There is also an evidence trap. In [the SDL GL window code][ra-sdl], RetroArch's `sdl2_set_handles(..., RARCH_DISPLAY_X11)` is itself guarded by RetroArch's `HAVE_X11`. An X11 window created by SDL does not imply that this build will report RetroArch's internal display server as `x11`. Conversely, a `gl_sdl` context alone does not prove which SDL window backend was used. Do not substitute either internal display-server text or the requested environment for an actual X11-window observation.

### Existing local regressions do not qualify these compiled choices

[`MenuProbe`](../../../../../tests/unit/runtime/test_native_frontend.py) replaces the stock executable with a real owned synthetic child, which prints the requested context. It tests private log publication, confinement/refusal, resource lifetimes and evidence handling. The [host fixtures](../../../../../tests/integration/local/test_native_integration.py) supply synthetic consumer records with `wayland` and `x`. Those useful checks do not establish that stock RetroArch compiles or selects `x`, nor that its fallback can satisfy an X11 requirement. No unchanged suite was rerun here.

### Exact stock launcher has no user environment-to-command setting

Source-only resumption116 asks a narrower question than the NoCore correction: can supported per-system userdata configuration put `SDL_VIDEODRIVER=x11` in **only the stock-launched MrBoom/RetroArch child**, leaving ES, the launcher and default/native application environments unchanged?

The answer for the retained exact44 payload is **no**. There is a child-local `Command.env` implementation, but no user-setting consumer on this libretro launch path populates it with arbitrary environment values. No supported minimal `batocera.conf` key/value was found. In particular, `mrboom.env.SDL_VIDEODRIVER=x11` would be an invented key, and `mrboom.retroarch.SDL_VIDEODRIVER=x11` would write a RetroArch configuration assignment, not set SDL's environment.

This finding uses the existing normal112 handoff, current113 handoff, actual115 handoff, original supplemental response and the parameter-only `current113/remaining.py` and `diagnostic.py`. No helper was executed. The archive reader refused the17.48GB TAR because of its memory limit. Python's stdlib `tarfile` then read only four selected regular members into memory from the same retained current112 TAR, without extraction or stock imports/execution. No endpoint, container, device, build, test, formatter or hook ran.

Selected stock members agreed with the normal112 stock inventory. This establishes the inspected source identity only; no fresh whole-TAR digest or saved-image preservation run was performed.

The inspected stock members were the configuration loader, base emulator, command executor and libretro generator below `/usr/lib/python3.14/site-packages/`. Their relevant call chain is recorded below.

The selected member bytes agreed with the historical stock inventory; no whole-archive requalification was performed.

The complete relevant call chain explains the negative result:

1. `SystemConfig.load`,233–256, reads `/userdata/system/batocera.conf`, resolves game/folder/system/global settings and stock defaults into a mapping. `Config.items`,157–164, merely strips a requested prefix. Loading arbitrary settings does not consume them as environment variables.
2. `Libretro.configure`,241–377, writes `retroarch.*` assignments to the generated configuration at303–308, constructs the normal absolute RetroArch command and preserves ordered appendconfigs. Its sole returned environment mapping at377 is `Command(args, {'XDG_CONFIG_HOME': CONFIGS})`. It does not enumerate an `env.*` prefix, consume `SDL_VIDEODRIVER`, or provide a user-selected executable.
3. `Emulator.run`,823–862, sets launcher's `SDL_RENDER_VSYNC`, obtains the generated command, adds `SDL_GAMECONTROLLERCONFIG` when required, prepares HUD/bezel state, waits for plugins, then calls `before_run(command)` and `command.run()`. Neither SDL setting selects the video backend. `before_run`,820–821, is an empty subclass/mixin hook, not a user-config callback.
4. Exact TAR `batocera_launch/command.py`,96–119, copies the supplied args/env into the `Command` object. `run`,116–134, constructs `env = os.environ | self.env` and supplies `env_to_fspath(env)` to `asyncio.create_subprocess_exec('nice', '-n', '-4', *self.args, ...)`. Thus a real `Command.env['SDL_VIDEODRIVER']='x11'` would override the inherited value for that command's process chain without mutating `os.environ`. The missing piece is a supported user-config path that writes that mapping.

The existing [public plugin/lifecycle inspection](native-refresh-consumers.md#public-plugin-and-lifecycle-extension-inspection) does not supply that missing piece. Plugins receive resolved config, not the generated `Command`; their start tasks run concurrently and readiness is only a completion barrier. A separate `gameStart` script cannot export into its parent. Registering a replacement libretro generator or monkeypatching command execution would change the stock launch path, not use a supported environment setting.

The original private policy,112–121, only adds `mrboom.gfxbackend=gl` and, for requested X11, `mrboom.retroarch.video_context_driver=gl_sdl`. The root consumer,89–104, requires `SDL_VIDEODRIVER` absent in RetroArch and accepts the `gl_sdl` log separately from the later window join. The app and inherited-frontend checks also require absence. These observations explain why a configuration-only correction cannot honestly be proposed from the inspected stock source. They do not establish which SDL backend actual115 used.

Keep115 failed. Its original app line202 is unchanged supplemental source line200 after the two-line root prefix. `Desktop.menu_window` returned None for pinned2381/start128605753; original active-window, WM_PID, focus, process-validity and listener/lifetime operands were not retained. The exact branch, backend and cause remain unknown. No unchanged retry or relaxed X11 guard follows from this static result.

## Findings

The supported cause is an unavailable preferred native-X11 context followed by RetroArch's normal context fallback. The current probe requests `x`, but the actual stock GL context list reconstructed from the exact binary contains `wayland`, `kms`, `gl_sdl` and `null`. The source explains why `x` is absent and why Wayland wins instead. Candidate22 is not evidence of a genuine GLX/X11 rendering failure. Raising its deadline cannot make that missing context appear.

The smallest supported candidate correction is to keep stock RetroArch and the existing GL NoCore diagnostic, request `video_context_driver="gl_sdl"` for the logical X11 case, and set only that child's `SDL_VIDEODRIVER=x11` while retaining its owned inner-Xwayland `DISPLAY`. Keep the native Wayland consumer's environment unchanged. This uses existing stock SDL2, not a Batocera patch or a new graphics layer.

This is a supported route to try, not a rendering pass. Its actual X11 connection, GL-context creation, NVIDIA output, window identity/focus, capture and finite cleanup remain unexercised. No GLX-versus-EGL choice inside SDL's X11 backend was established by this research, and no such override is recommended without evidence.

## Dead ends / failures

- Keep candidate22 failed. Its successful Wayland rendering cannot satisfy the X11 check, and no larger deadline or unchanged retry is justified.
- Do not rename observed `wayland` to `x`, loosen `_wait_menu` to accept any NVIDIA context, or treat `DISPLAY`/`SDL_VIDEODRIVER` as actual backend evidence.
- `x-egl` is not the source identifier. The actual `egl_x` alternative is compiled under the same missing RetroArch X11 guard and does not repair this build.
- Automatic SDL backend selection is not an X11 guarantee, especially with Batocera's Wayland-first priority patch.
- A NoCore menu is a direct diagnostic, not a stock-selected game, launcher completion, input-consumption or gameplay proof.
- The early ES capture and missing returned capture do not establish a persistent ES hang. The failed second probe consumes the shared observation deadline before the later returned-ES/input phases. The coordinator owns that separate readiness finding.
- The source tag, matching component versions, feature-output shape and static table layout do not establish the exact upstream build revision of this official image. That provenance remains unknown.

## Reusable artifacts

The reusable diagnosis combines package feature guards, source-guided static ELF registry reconstruction and actual selected-context logs. A future rendering qualification must add the independent authenticated X11 window/process join, NVIDIA renderer, focus/capture and finite owned cleanup. Static capability is not executed-driver acceptance.

## Decision impact

Recommend one bounded project-owned diagnostic correction, not a compositor or stock-payload change. Separate the logical protocol case `X11` from the real GL context identifier `gl_sdl` in evidence and validation. Preserve strict context identity, NVIDIA renderer, application credentials/ancestry, current input ownership, completed private logs, reviewed captures and finite owned cleanup. A Wayland fallback must still fail.

Before any new native grant, the coordinator should review and implement the matching producer, host evidence validation and regression changes. The meaningful negative case is a requested SDL X11 route that produces another real context or lacks an authenticated X11 window; it must refuse, not pass on plausible log text. Existing tests that synthesize `x` need a deliberate contract update, not a broader accepted-context set. This research changes no production or test file.

The minimal next native proof, under a new explicit bounded grant, is one ordinary720 session using the normal packaged startup. Observe all of the following for the stock NoCore X11 consumer:

1. Its completed log reports actual `gl_sdl` and the NVIDIA renderer. A selected `wayland`, `kms` or `null` is refusal.
2. An independent authenticated query against the owned stock Xwayland identifies the live RetroArch X11 window and ties it to the pinned consumer process. A generic active Wayland toplevel or a requested SDL hint is insufficient.
3. The live window is active and the inner-output capture visibly shows the expected menu at producer geometry, with identity/focus rechecked across capture.
4. Owned consumer groups are reaped, streams are closed and the same ES is observed after return. Existing actual-input and independent cleanup/protection checks remain separate requirements.

A no-media NoCore proof would resolve this diagnostic's X11-consumer boundary only. It would not check ticket04's compound stock-selected-game/input/mode criteria or unblock ticket05 by itself. Keep all six ticket04 criteria unchecked and ticket05 Blocked until their actual promised outcomes exist.

For stock-selected MrBoom after115, source-only116 rules out a supported `batocera.conf` environment key, not every supported userdata extension. Parent review expanded this research to the existing per-system ES command extension. That route is source-backed and preserves the normal stock launcher, but selects the environment for its entire MrBoom launch subtree rather than RetroArch alone.

### Supported MrBoom-only frontend command candidate

The [official customization documentation](https://wiki.batocera.org/emulationstation:customize_systems?do=export_raw) explicitly supports partial `/userdata/system/configs/emulationstation/es_systems_<custom_name>.cfg` files and replacing only an existing system's supplied fields. It recommends retaining the default command where possible because stale Python paths can break upgrades. This candidate keeps the current stock CLI and all current placeholders.

The primary ES source pin already used by72 is `2c29a330e487210a7d51ad2650bb7b280ea44c86`. [`SystemData.cpp`,784–854](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/SystemData.cpp#L784-L854) scans user and system ES directories for `es_systems_*.cfg`, finds an existing system by `<name>`, and replaces only supplied child tags. `loadConfig` invokes this merge before constructing systems. `getLaunchCommand`,1946–1961, prefers core/emulator command attributes over the system command, so these must be checked, not assumed absent.

The retained exact stock catalog,2853–2872, supplies MrBoom's system command and libretro/mrboom mapping, with no emulator/core custom command. Recomputed catalog SHA256 `9b6da442544c92381eb3f6a18c58bad4cd4d56e53374637a9af7ed33a09d68c5` matches current112's stock inventory. The inventory also records `/usr/bin/env` as the stock `coreutils` symlink and the executable `/usr/bin/batocera-launch`.

[`FileData.cpp`,548–589 and689–728](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/FileData.cpp#L548-L589) obtains that command, substitutes the usual ROM/system/controller/metadata placeholders and passes it to `ProcessStartInfo`. [`Platform.cpp`,159–180](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-core/src/utils/Platform.cpp#L159-L180) runs it through a child shell, not by changing ES's environment. A prefixed `/usr/bin/env` therefore selects only the spawned MrBoom stock-launcher subtree. The unchanged `Command.run` union described above carries the launcher's selector into RetroArch because libretro's command environment does not override it. No generator replacement or direct RetroArch launch is needed. These source semantics support ancestry under the same ES; actual runtime ancestry still requires independent observation. This ES source pin is research provenance, not an established exact binary build revision.

Proposed owned-case file, not installed:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<systemList>
  <system>
    <name>mrboom</name>
    <command>/usr/bin/env SDL_VIDEODRIVER=x11 batocera-launch %CONTROLLERSCONFIG% -system %SYSTEM% -rom %ROM% -gameinfoxml %GAMEINFOXML% -systemname %SYSTEMNAME%</command>
  </system>
</systemList>
```

Review correction: the authenticated stock catalog uses bare `batocera-launch`, not `/usr/bin/batocera-launch`. The proposal now retains that exact command and placeholder order after the environment prefix.117 must derive and hash-check the stock command rather than copy an approximate example. Actual consumer ancestry still resolves to the real stock executable.

Use an absent, uniquely owned filename such as `es_systems_native116_mrboom.cfg` inside the independently owned case userdata only. Do not modify stock catalog bytes or install a global application override. The existing 89 media fixture,34–105, owns `/etc/wolf/native89-media-<nonce>/roms/mrboom/MrBoom.libretro`, with the existing source-marker/hash and strict cleanup. It is read-only content mounted as the case ROM root, not the ES configuration directory. The proposed XML belongs in that case's disposable userdata, not in the read-only ROM fixture or production home.

The ordering prerequisite has a supported same-process reload route. [`GET /reloadgames`](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/services/HttpServerThread.cpp#L520-L535) posts `GuiMenu::updateGameLists(window, false)` to the UI thread. [`GuiMenu.cpp`,3078–3101](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/guis/GuiMenu.cpp#L3078-L3101) refuses into a dialog while scraping/hashing; otherwise it calls `ViewController::reloadAllGames(window,true,true)`. [`ViewController.cpp`,1336–1404](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/views/ViewController.cpp#L1336-L1404) rebuilds UI state and calls `SystemData::loadConfig(window)`, which rereads the system catalog and partial overlays. It does not restart ES. It can dispatch the stock pre-gamelists hook; that existing stock side effect must stay confined to disposable case state. Merely writing XML in the existing late `policy()` without reload is insufficient.

HTTP200 is not a reload-completion acknowledgment. [`Window.cpp`,1233–1264](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-core/src/Window.cpp#L1233-L1264) queues callbacks in order, but [`POST /launch`](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/services/HttpServerThread.cpp#L586-L631) resolves and captures a `FileData*` on the HTTP thread before its UI callback runs. Posting launch immediately after the reload response can therefore retain an old pointer that reload deletes. Do not use HTTP200, FIFO ordering or a sleep as the completion guard.

A single extra owned MrBoom metadata field supplies a source-backed generation observation without changing launcher arguments. Add `<manufacturer>Ports native116-<case nonce></manufacturer>` to the proposed private XML, leaving `fullname` unchanged. `SystemData::loadSystem`,1115–1119, reads that field, and [`HttpApi::getSystemDataJson`,20–30](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/services/HttpApi.cpp#L20-L30) serializes it as `manufacturer` in the existing `GET /systems/mrboom` response. Manufacturer is not among `FileData`'s launch substitutions, so all current placeholder arguments, including `%SYSTEMNAME%`, remain unchanged. This extra field is a proposed disposable test sentinel, not production metadata or a permanent integration.

The generation argument is necessary but insufficient. `loadConfig`,859–865, first calls `deleteSystems`;1291–1308 deletes every old system and its root tree before clearing the vector. Only afterward are overlays merged and new systems published. A safely obtained new manufacturer value would distinguish the new tree, and subsequent group creation retains the child MrBoom system. It does not make the preceding metadata polls safe.

Coordinator review rejects the proposed metadata-poll barrier before execution. [`HttpServerThread.cpp`,126–139 and503–519](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/services/HttpServerThread.cpp#L503-L519) directly looks up and serializes SystemData on the HTTP thread; its admission check supplies no reload synchronization. [`SystemData::getSystem`,1988–1994](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/SystemData.cpp#L1988-L1994) iterates the raw-pointer vector, while deletion clears that vector only after deleting its entries. A poll before the marker can therefore race deletion; polling during later publication also lacks a demonstrated synchronization boundary. This is a source-derived correctness risk, not an observed native crash or the cause of115. No reload request or candidate native run occurred. HTTP metadata may be reacquired only after an independently established safe completion boundary.

Original private reload proposal, withdrawn pending a safe initialization or completion seam:

1. Extend the existing app-UID `policy('x11')` operation to exclusively create the one absent regular XML file in owned case userdata, with only `name`, `command` and the unique `manufacturer` sentinel. Preserve every existing file and refuse another MrBoom command override rather than relying on enumeration order. Retain existing GL/gl_sdl settings.
2. The original proposal required initial metadata without the sentinel, parsed idle state, one reload request and bounded metadata polling. The polling step is rejected for the concurrency reason above. HTTP200, idle, FIFO ordering and a sleep do not replace a completion boundary. Preserve the original operation/scenario allowance; no new deadline or reload retry.
3. Only after independently established completion could the exact new catalog/system/path/MD5 and idle checks precede the normal POST. Recheck the same pinned ES PID/start/listener. Preserve all existing independent actor/core/stock launcher ancestry, credentials, GPU, timing, X11 join/capture and strict integrity checks. Change only requested-X11 MrBoom launcher-subtree/RetroArch SDL expectation to exact `x11`; frontend/app-helper/native/default absence checks stay.
4. Retain exact owned XML bytes/hash, original/new serialized MrBoom metadata and bounded reload response as evidence through existing supplement output. Existing whole owned-home cleanup must remove the XML with the rest of disposable userdata and independent absence must still pass. The read-only ROM fixture stays unchanged.

The partial XML remains a supported command-selection candidate, not an executed experiment. Bare pre-seeding is invalid: maintained `runtime.py:449–450` refuses uninitialized userdata entries other than `roms` and `bios`. The selected preparation uses actual stock-image `init-state`, not a bypass or fabricated initialized marker. A post-load script receipt remains rejected as a simpler alternative because unrelated or delayed events have not been excluded.

The unexecuted UI-queue proposal would place a log receipt before post-reload catalog access. [`POST /storage/event`,564–583](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/services/HttpServerThread.cpp#L564-L583) captures the body and queues a callback without looking up SystemData. [`Window.cpp`,1233–1264](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-core/src/Window.cpp#L1233-L1264) executes queued callbacks in order. [`processStorageRequest`,1460–1613](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-core/src/Window.cpp#L1460-L1613) logs the incoming body at Info. A one-piece private nonce enters neither merge nor format branches. However, [`Log::init`,259–276](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-core/src/Log.cpp#L259-L276) selects Error when Debug is false and LogLevel is absent. Info-enabled normal fresh startup is not established. The parent rejects this availability-dependent candidate before any request or native run, rather than changing logging or spending a native case waiting for a potentially suppressed receipt.

Current117 preparation uses actual stock-image `init-state` after the original owned-home allocation and before ordinary creation. The existing native flow assigns `case.pin` at `native_integration.py:2887–2889` before calling `Coordinator.call('create', ...)` at2892–2894. A small private coordinator override can initialize that same pinned home with one uniquely owned transient exact-image container, install the partial XML after real initialization, then delegate ordinary creation. No reallocation, fake state, ES restart, reload request or log barrier is needed. The initialization and original create must share the original supplied deadline, and the transient container needs independent cleanup on every outcome. Exact argv, allocation/initialization checks, loaded metadata and finalizer integration remain preparation-review requirements. No corrected native run has occurred.

The tiny recipe correction, if separately approved, is this one per-case XML plus the existing `mrboom.gfxbackend=gl` and `mrboom.retroarch.video_context_driver=gl_sdl` settings. Keep ES/native/default application selector-absence assertions. Change only the X11 MrBoom launch-subtree/RetroArch consumer expectation to exact `SDL_VIDEODRIVER=x11`; native MrBoom remains absent. Retain inherited DISPLAY/WAYLAND_DISPLAY/session-mode equality, full stock CLI/ES ancestry/core mapping, app UID/groups/capabilities, selected context/NVIDIA evidence, generated and selected timing, authenticated real X11 window/process/focus join, capture and independent cleanup. Do not weaken `menu_window` or accept Wayland fallback.

The [specification](../spec.md#session-resolution-and-refresh) requires a fresh120 producer and numeric timing propagation, not specifically an X11 backend at120. Its separate startup acceptance requires real stock-selected native and X11 consumers. Current private `remaining.py` deliberately combines fresh120 with X11 MrBoom, and115 fails that recipe's real window join. Moving120 to Wayland would not repair115 or erase the independent stock-X11 proof requirement. NoCore X11 success alone does not supply stock-selected-game proof.

The strict RetroArch-only environment route remains unavailable through inspected userdata settings. The supported launch-subtree candidate is the narrower existing extension the parent asked to assess, not application/global forcing. Retaining115's original failed join operands remains a separately reviewable diagnostic option, not a substitute for correcting selection. No private helper, application source, stock file, configuration, freeze or grant changes in116. Source109, integration110, normal112/resident145 and original failed720 remain unchanged. Await parent review before preparation or effects.

## Follow-up questions

- Does the supported `gl_sdl` plus explicit SDL X11 route render through the existing owned stock Xwayland with the current NVIDIA assembly? The next proof above answers this; static metadata cannot.
- What live X11 window/process identity can the existing authenticated observer obtain for this stock SDL route? Establish that before claiming actual X11, rather than adding a log-only exception.
- Which publisher build record binds the official compressed-image digest to its exact Batocera/RetroArch source revision? Until supplied, retain the research pins and actual binary hashes as different identities.

[ra-recipe]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulators/retroarch/retroarch/retroarch.mk#L66-L109
[zen3]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/configs/batocera-zen3.board
[ra-config]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/configuration.c#L3865-L3922
[ra-setting]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/configuration.c#L1562-L1563
[ra-parser]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/libretro-common/file/config_file.c#L778-L815
[ra-cli]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/retroarch.c#L6555-L6562
[ra-select]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/video_driver.c#L3145-L3196
[ra-registry]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/video_driver.c#L101-L170
[ra-features]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/retroarch.c#L6282-L6311
[ra-gl-log]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/drivers/gl2.c#L4204-L4209
[ra-x]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/drivers_context/x_ctx.c#L1180
[ra-xegl]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/drivers_context/xegl_ctx.c#L398-L440
[ra-sdl]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/drivers_context/sdl_gl_ctx.c#L96-L260
[ra-sdl-table]: https://github.com/libretro/RetroArch/blob/4b74434a30c534c763b60ba4cc16f6a94a611c5f/gfx/drivers_context/sdl_gl_ctx.c#L428-L463
[sdl-select]: https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/SDL_video.c#L490-L568
[sdl-hint]: https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/include/SDL_hints.h#L3026
[sdl-hint-read]: https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/SDL_hints.c#L159-L179
[sdl-x11]: https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/x11/SDL_x11video.c#L331-L335
[sdl-x11-create]: https://github.com/libsdl-org/SDL/blob/5d249570393f7a37e037abf22cd6012a4cc56a71/src/video/x11/SDL_x11video.c#L151-L173
[sdl-priority]: https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/board/batocera/patches/sdl2/003-video-priortiy.patch
