# Research: Xbox360/Xenia upgrade regression

## Question

Which existing Xenia checks and fixes must survive the v44 upgrade, and what is missing before Xbox360 rendering, controller input and exit can count toward upgrade acceptance?

A conclusive inventory separates maintained tests from historical observations. Neither an installed executable nor a passing Xbox/xemu case qualifies Xenia. This note does not establish that v44 Xenia runs or that a Wolf upgrade fixes it.

## Context

This supports [the v44 exploration](../explore.md). The user requires v44-v3 acceptance first, rebuilt43.1 regression second, and only then latest promotion. Both display paths must use the same runtime source. Current43.1 deployment and homes stay untouched; stock files must not be patched. Existing emulator-specific fixes and tests are part of that regression requirement, not optional historical background.

The owning account is [Xenia controller discovery](../../../../research/xenia-controller-discovery.md). [Current application state](../../../../current/app.md#xenia-winebus-readiness) distinguishes implemented readiness from the separately repaired beta prefix and operator-confirmed game input. That one-time repair is not authorization to migrate or repair another prefix.

## Method

Read the maintained wrapper, Xbox360 partial ES catalog, local guard process tests, Windows SDL observer source/interface documentation and opt-in Wine tests, testing guide, native matrix/catalog definitions and owning Xenia research. Consulted the retained merged v44 stock path inventory with bounded structured queries. No runtime experiment, build, test, formatter, remote mutation, download or extraction was performed for this note.

The parent separately exercised the no-effects `batocera-gow-native plan --tier regression` command. It exited0 and listed frontend, receivers, NES, SNES, Mega Drive, Atari, DuckStation OpenGL/Vulkan and Xbox/xemu, not Xenia or MrBoom. This is plan evidence only. Its uv interpreter warning does not establish a fresh test run under the requested interpreter.

## Evidence

### Reusable maintained checks

| Check or artifact                                                                                                                                                                                                                                       | What it establishes                                                                                                                                                                                                                                                    | What it does not establish                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| [Local guard process tests](../../../../../tests/integration/local/test_xenia_wrapper.py)                                                                                                                                                               | Real bounded child processes running checked Wine-like fixtures exercise readiness/refusal and launcher-blocking outcomes.                                                                                                                                             | These children are not stock Wine, Xenia or a rendered game.                                                                                  |
| [Shared catalog installation tests](../../../../../tests/integration/local/test_system_override.py) and mount-capable runtime checks described in [the testing guide](../../../../../tests/README.md#xenia-winebus-readiness)                           | Scoped installation, preservation of modified/conflicting catalogs, real root/app ownership and publication races.                                                                                                                                                     | They do not qualify Winebus discovery, guest input or v44 launcher compatibility.                                                             |
| [Windows SDL observer tests](../../../../../tests/integration/runtime/test_windows_sdl_probe.py)                                                                                                                                                        | Opt-in, independent networkless/read-only containers with no devices or persistent userdata. One test observes neutral, A plus left-X movement and release in raw/mapped SDL virtual-pad state. Another requires an empty observer to report no recognized controller. | In-process virtual input bypasses Winebus device publication and physical Moonlight delivery.                                                 |
| [Windows SDL observer](../../../../../tests/assets/windows-sdl-probe/probe.c) and [interface guide](../../../../../tests/README.md#windows-sdl-controller-diagnostic)                                                                                   | A separately built Windows console diagnostic, pinned to Canary's SDL2.32.2 source, reports discovery, mapping, open errors and sampled raw/mapped state.                                                                                                              | MinGW/CMake output is not Xenia's MSVC binary; it has no game window or Xenia event/slot trace. Exit0 means recognition, not working buttons. |
| [Native matrix](../../../../../src/batocera_gow/host/native_matrix.py), [implemented cases](../../../../../src/batocera_gow/runtime/media_catalog.py) and [regression guide](../../../../../tests/README.md#operator-sequence-and-current-verification) | Existing backend-specific ownership, evidence, selection and cleanup machinery can inform a new case.                                                                                                                                                                  | The implemented case list has no Xbox360/Xenia native scenario. Generic advertised catalog rows are not qualification.                        |

The local guard cases already cover:

- Healthy existing prefix checks without `wineboot --update`, preserving registry mtime and requiring no success marker or controller.
- Missing service/root/driver and incorrect live service, root-device and backing-class associations.
- Absent-prefix initialization once, borrowed-environment preservation and normal-policy checks after setup-only overrides.
- Failed, interrupted, slow or normal-policy-failing first use, preserved with an unfinished-setup receipt and refused on subsequent calls without retry.
- Slow, noisy and descendant-held output, bounded duration/output and caller-safe diagnostics.
- Existing empty directories and final-prefix symlinks refused without initialization; the ordinary parent userdata symlink remains supported.
- Concurrent first use serialized to one initialization, unreadable driver refusal before Wine, and missing/stale/malformed/oversized update-state refusal before any query.
- Main-entrypoint refusal before the stock-like launcher when readiness fails.

These are current implemented tests, not newly exercised results. The owning research also records that the fixture models deferred registry persistence until server completion and observed CRLF timestamps. Preserve those regressions, not just the broad happy path.

### Existing launch and prefix contract

The [partial Xbox360 catalog](../../../../../build-assets/runtime/es_systems_gow_xenia.cfg) calls `/usr/bin/python3 /opt/gow-full-x86/xenia_launcher.py` before the stock launcher. The [wrapper](../../../../../src/batocera_gow/runtime/xenia_wrapper.py) guards `/userdata/system/wine-bottles/xbox360`, uses `/usr/wine/wine-proton/bin/wine64`, then `execv`s `/usr/bin/emulatorlauncher` with original frontend arguments. The inherited launch environment is not replaced by its private Wine-query environment.

This placement is deliberate. The [owning preflight rationale](../../../../research/xenia-controller-discovery.md#repository-prevention-for-new-installations) records that v43.1 configgen creates/copies the bottle and invokes Wine/winetricks during generation. A final-executable interceptor would run too late and would miss the absolute Wine command. Stock still owns backend choice, controller generation and game launch.

The guard requires the actual unprivileged application identity, equal real/effective UID and application-owned final prefix/lock. First use alone gets process-local Mono/menu-builder skips, stock Wine library lookup and a wait for only the newly created prefix's server. Live checks then use normal DLL policy. Existing prefixes must first have readable regular saved registry/driver files and a compatible numeric Wine INF update timestamp. Timestamp admission prevents a query from implicitly updating stale state; it is not readiness proof. Live service/device/driver association remains required.

There is no automatic repair, reset, deletion, unconditional update or success marker. Existing incomplete, stale or failed-first-use state remains intact and launch is refused. Failure cleanup must stop only this invocation's children, never issue a global `wineserver -k` against an operator session. See [implementation](../../../../../src/batocera_gow/runtime/xenia_wrapper.py) and [prefix findings](../../../../research/xenia-controller-discovery.md#prefix-initialization-and-windows-backend-findings).

### Historical measured evidence, with limits

The [device-free implementation verification](../../../../research/xenia-controller-discovery.md#device-free-implementation-verification) used a disposable verification image staged over the fixed v43.1 stock base, not a normal release build or v44 image. It exercised real stock SHARE population, automatic catalog installation, absent-prefix initialization, repeated/cold healthy readiness, damaged-association/driver refusal and stale/missing-state refusal without repair. The packaged command reached actual stock launcher help and configgen imports after normal root loader-cache setup. It used no controller, display, media or operator home.

That experiment found and corrected two permanent guard issues: Wineboot returned before registry files flushed, and stock timestamps used CRLF. Waiting for the new prefix's own server and accepting valid numeric LF/CRLF forms are regression requirements. Omitting normal root loader-cache initialization also prevented SDL import in the first launcher-help attempt. Do not omit the prerequisite and then disguise the failure as launcher incompatibility.

The [repaired-prefix normal launch](../../../../research/xenia-controller-discovery.md#normal-frontend-launch-and-operator-input-check) is separate. The operator confirmed that the selected game accepted input in beta after an explicitly authorized, backed-up repair. Concurrent Windows SDL recognized/opened a controller but recorded zero button/axis transitions. Therefore the operator report supports that selected game's input recovery; the observer does not supply transition proof. It was not the newly maintained guard route, and it is not v44 evidence.

Earlier [graphics troubleshooting](../../gow-full-x86/research/runtime-troubleshooting.md#wine-loses-injected-nvidia-dependency-paths) records two Xenia-relevant fixes:

1. Stock Wine's replaced `LD_LIBRARY_PATH` hid transitive injected NVIDIA dependencies. Runtime `ldconfig -X` registration of the injected 64/32-bit directories restored driver discovery without changing stock symlinks.
2. Xenia then selected incompatible stock CUDA against the injected NVIDIA driver. Architecture-matched injected CUDA preload, preserving existing preloads and excluding the Nix bridge, fixed the measured device-creation boundary. An allocator-only preload did not.

Packaged historical Xenia Canary launches rendered a Start prompt at720p and1080p, including a fresh1080p session without manual cache repair. Those captures were not full graphics correctness, controller gameplay or heard-audio qualification. Preserve injected dependency/CUDA lookup and normal startup behavior in new acceptance, without assuming old version numbers or loader paths apply to v44.

The [supervisor finding](../../../../research/xenia-controller-discovery.md#separate-supervisor-crash-investigation) also matters during Xenia regression. Exited-child pidfds accumulated until session teardown. Maintained tracker/process-churn regressions now release them while preserving borrowed pins. This is a shared project-owned lifetime fix, not an established Winebus repair. Keep bounded process ownership and post-session frontend/controller health as separate assertions.

### Xbox/xemu is not Xbox360/Xenia

The maintained `xbox-smoke` selects only `xbox-xemu`. Its Xbox disc/XISO, MCPX/BIOS, stock QCOW2 seed, SDL3 mapping/device consumption and native Guide+Start exit contract are described in [the xemu guide](../../../../../tests/README.md#xemu-exit-smoke). Existing reports include display and observed exit on their recorded image/source. They do not qualify Xbox360 Wine, Windows SDL, Xenia Canary, Xenia Edge or Xenia guest input.

Even xemu's selected-disc metadata/open-FD and nonblank-window evidence does not alone prove gameplay. Do not rename its backend row to "Xbox360", count its pass toward a Xenia requirement or copy its firmware/media assumptions into Xenia. At intake, Xenia/Canary were unqualified gaps. The current [expanded exact-input guide](../../../../../tests/README.md#expanded-exact-input-selection) now includes selected Xenia proof; [completion](../completion.md) records that bounded acceptance, not qualification of every Xbox360 backend.

### v44 assumptions requiring deliberate adaptation

The retained merged stock inventory establishes path-level changes:

| Existing assumption                                               | Retained v44 observation                                                                                                                                                                    | Required planning consequence                                                                                                                                                                                                                  |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/usr/bin/emulatorlauncher`                                       | Absent; `/usr/bin/batocera-launch` is present. [Launcher research](frontend-resolution-consumers.md) records the replacement package and generated ES command.                              | Adapt the project-owned early guard and argument/lifecycle attribution to the actual stock launcher. Do not add a stock shim or bypass generation.                                                                                             |
| `/usr/wine/wine-proton/bin/wine64`                                | Absent; `bin/wine`, `bin/wineserver` and `share/wine/wine.inf` are present in the merged two-layer inventory.                                                                               | Wrapper default and observer runtime fixture cannot be assumed valid unchanged. Inspect the exact stock Xenia backend's selected Wine command and new prefix layout before choosing an adapter. File presence is not executable compatibility. |
| Python3.12/configgen imports and paths                            | The actual image packages Python3.14.5 and `batocera_launch`; see [packaged inspection](packaged-display.md). Native catalog inventory paths currently explicitly pin Python3.12/configgen. | Qualify project imports, packaged guard invocation and native validation under each actual interpreter/launcher. Preserve validation rather than deleting old checks to pass v44.                                                              |
| v43.1 generator's SDL/DLL policy and pre-generation Wine behavior | Established for the pinned old generator, not the retained v44 backends. Inventory includes `batocera-config-xenia`, `batocera-config-xenia-canary` and `batocera-config-xenia-edge`.       | Identify exact selected backend, executable/source, Windows SDL revision, prefix and generated environment. One route cannot silently qualify all variants.                                                                                    |

The path queries inspected metadata only, not Wine source, executables or game behavior. They do not prove that v44 Wine's update timestamp, architecture choice, service registration, query format, library layout or cold-session behavior matches the old guard. The v44 exact backend implementation and actual packaged Wine need bounded inspection and later authorized execution. Preserve both display paths in the same runtime source; any necessary version-dependent launch selection belongs in project-owned integration, not patches to protected payload files.

### Later retained-stock prerequisite inspection

Read-only research during ticket05 verification checks the retained
[stock Xbox360 catalog](../../../../../tests/assets/media/stock-es_systems-v44.cfg).
Lines5624–5651 explicitly default to `xenia-edge`, alongside `xenia` and
`xenia-canary`. Stable `xenia` excludes `.zar`. The default does not establish
the operator's effective backend selection or an executed launch.

The retained merged inventory distinguishes `/usr/xenia/xenia.exe`,
`/usr/xenia-canary/xenia_canary.exe` and `/usr/bin/xenia-edge/xenia_edge`.
The Edge payload is recorded as a 20,040,936-byte regular executable with SHA256
`d02d9530f933c6f0202f3e0bddf9f63c732bad6d3890e8a8aa72010f574dfd60`.
The later bounded inspection below establishes the Edge payload's ELF format
and obtains the small backend/Wine sources. It replaces the earlier
missing-source prerequisite, not executable or guest acceptance.
The four source members remain unchanged stock files.

The initial bounded-source intake is complete for the four modules. Remaining
inspection inputs include the three `batocera-config-xenia*` helpers, emulator
entry-point metadata and exact `HOME` definition, bound to the eventual candidate.
The native Edge finding requires keeping ticket07's Wine/Windows acceptance
explicitly attached to a selected stock Wine backend, not silently replacing
those requirements with native execution.

Some earlier audit descriptions predate ticket03/05 source. `StockContract` now
selects release-aware interpreter/launcher contracts and maintained MrBoom source
exists, although its new-image/native acceptance remains pending. Xenia is still
absent from maintained native cases. `EmulatorProbe.launch` directly uses the
stock launcher, so merely adding a case would bypass the required early guard.
Current NVIDIA environment policy also distinguishes legacy GLX from native-GLES;
do not restore a historical unconditional GLX preload.

Private selection/guest-response inputs and actual05 outcomes remain required.
No source change, binary execution, new stock extraction or remote action ran in
this inspection, and it does not unblock ticket07.

### Bounded actual stock-source and binary inspection

The archive reader refused the 16.3 GiB normal image TAR at its 256 MiB memory limit. A read-only streaming fallback used a 1 MiB buffer, read four regular Python members capped at 32768 bytes each and inspected the Edge payload header without executing stock code or extracting files. The sources agreed with the prior inventory. Edge is ELF64, little-endian x86-64. Its
`XeniaEdge.configure` directly returns `/usr/bin/xenia-edge/xenia_edge` with the
selected ROM, configures Vulkan/SDL/Linux settings, sets
`SDL_JOYSTICK_HIDAPI=0` and `XDG_DATA_HOME=CONFIGS`, and uses `CONFIGS/Xenia`.
Its declared exit context is `xenia-edge` with Alt+F4. This settles the packaged
native route; rendering, actual input and launcher completion remain untested.

The separate `Xenia.configure` handles stable and Canary Windows payloads.
It explicitly constructs `Runner('wine-proton', 'xbox360')`, sets
`WINEARCH=win64` before generation, copies both variants into the bottle and
calls `install_wine_trick('vcrun2022')` before returning the final command.
It selects Canary when `core == 'xenia-canary'`; the final argv is the runner's
`wine` followed by that selected Windows executable and applicable ROM.
This confirms the early-guard requirement for the Wine route.

`batocera_common.wine.Runner` selects Proton's `bin/wine`, falls back from
missing `wine64` to `wine`, and constructs `HOME/wine-bottles/<bottle_name>`.
The exact `HOME` definition was not inspected here. Its generated environment
includes `WINEPREFIX`, stock Wine library, SPA and PipeWire paths. Prefix
initialization, timestamp format, registry flush, NVIDIA/CUDA lookup and actual
Windows controller delivery still need real-image execution.

Ticket07's explicit Wine/Windows acceptance cannot be satisfied by native Edge
alone. Select and qualify the actual stock Wine backend for that contract,
preserving other stock choices and explicitly leaving untested backends
unqualified. This finding neither expands acceptance to every backend nor
unblocks ticket07 before actual05 outcomes.

## Ticket07 actual44 local mechanics

The authorized local tranche uses normal image
`sha256:34b363ae0b56723ebf04624b750bd536e4f30d28ebaec8b4bfcd0899bb1d90ec`,
build `08ced15e2bf84d14af97310bfeef3d32`. The following numeric observations summarize bounded local commands; private logs are not required inputs.
Host helpers and focused tests run with `.venv/bin/python`, Python3.14, in actual
systemd user services with `MemoryMax=8G` and `MemorySwapMax=0`. Docker workloads
are separately owned, networkless and disposable. No GPU, input device, media
or production home is mounted in these local Wine controls.

### Exact stock route and normal loader

Inspection of the actual image confirms `HOME=/userdata/system`,
`Runner('wine-proton', 'xbox360')`, the pre-generation `vcrun2022` call and
`WINEARCH=win64`. Stock `batocera-config-xenia-canary` selects
`-system xbox360 -emulator xenia-canary -core xenia-canary`; the plugin's
stock context is `xenia`, with Alt+F4 exit. Wine reports
`wine-11.0-g81d78e4f3ea (Proton)`. The real loader is
`/usr/wine/wine-proton/bin/wine`; `wine64` is absent, while `wineserver` and
the expected `share/wine/wine.inf` exist. The wrapper now derives its Wine and
launcher paths from the immutable packaged release selection, not file probing
or CPU/display inference. Generic43.1 retains `wine64` and `emulatorlauncher`.

The root prerequisite is the existing normal `/sbin/ldconfig -X`, followed by
UID/GID1000, supplementary group1000, zero effective capabilities and NoNewPrivs.
The first container import omitted `/opt/gow-full-x86` from `PYTHONPATH` and
failed before Wine; an earlier systemd call selected the wrong working directory.
Both are retained invocation failures, not Wine incompatibilities. Corrected
commands keep normal loader initialization rather than hiding either failure.

### Fresh, warm, cold and refusal observations

Actual stock Python3.14.5 invokes the maintained readiness class with the real
`bin/wine`. Fresh initialization and registry flush pass, followed by warm
readiness. Waiting only for the owned prefix's server and independently finding
no remaining process carrying that prefix establishes the cold boundary.
Cold readiness then passes in the same prefix. Actual Wine writes CRLF; both
valid LF and CRLF forms pass.

Stale, malformed/incompatible and missing update state refuse without replacing
the fault. An absent driver, a deliberately deleted live root-device service
association and an existing incomplete directory likewise refuse. The local
experiment restores only its own deliberately changed fixture fields between
independent controls; the guard itself never repairs them. A sentinel and
fault-specific bytes/absence establish preservation. No global wineserver stop
is issued. The prefix disappears only with its owned ephemeral container.

A separate actual SHARE/`StateInitializer` run proves the prefix initially
absent, drops to the app account and calls the installed `xenia_launcher.py`
shim. With read-only overlays of only the current wrapper and
`stock_contract.py`, the real early guard completes and unchanged
`batocera-launch --help` returns0. This is current-source integration proof on
the existing normal image, not a rebuilt-image or guest pass. It does not prove
v44 catalog installation: that normal image's packaged startup deliberately
omits the unqualified override. This early result cannot stand in for the later
catalog-installation proof below.

### Wine-only frontend routing and real startup installation

The actual stock44 Xbox360 catalog advertises Windows `xenia` and `xenia-canary`,
plus native `xenia-edge` whose core retains `default="true"`. Its system command
is stock `batocera-launch`; default selection must not initialize an unused
Wine prefix. The inspected
[frontend source](https://raw.githubusercontent.com/batocera-linux/batocera-emulationstation/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/SystemData.cpp)
merges partial-system children by replacing their whole tag, and selects
core-command, then emulator-command, then system-command precedence. Therefore
the44 asset retains the entire inspected stock emulator/core subtree, including
Edge's default and stable's `.zar` restriction, adding guard commands only to
the two Wine emulators. It neither adds a system command nor forces Canary.
The43.1 asset remains unchanged. The same existing catalog ownership mechanism
now also refuses an overlapping user `<emulators>` subtree when our asset would
replace that field; system/emulator/core command conflicts remain preserved.

With explicit shared-file handoff, current startup installs the release-selected
Xenia asset at the existing `es_systems_gow_xenia.cfg` destination. The settled
DuckStation44 asset selection and its destination remain unchanged. Focused
catalog tests pass41/41 before additional selected-core controls; startup
contracts pass40/40 using a uniquely owned `/tmp` pytest base. The first startup
test invocation used a repository-local base under `/home`; its existing
synthetic-root fixture confused that prefix with its fake `/home` and opened
the real nonexistent `/home/retro`. Logs retain that harness-path failure.
Changing only the owned pytest base removes the collision; no application code
or old temp tree was altered to hide it.

The actual normal44 image then ran current-source `StateInitializer.run()` and
installed both expected catalogs. The app subprocess is UID/GID1000,
supplementary group1000, CapEff0 and NoNewPrivs1. From the installed catalog,
selected `xenia-edge/xenia-edge` resolves stock `batocera-launch --help`, exits0
and leaves the Wine prefix absent. Selected `xenia-canary/xenia-canary` resolves
the installed shim, performs real fresh Wine initialization, then returns
unchanged stock help with exit0. Repeated normal startup preserves both a
deliberate user emulator subtree and a deliberately modified destination;
read-only launch validation refuses the overlapping subtree. These source-overlay controls prove installation and selected
command execution, not an actual ES-launched game, rebuilt image, GPU, controller
or guest acceptance.

### Actual Canary loader controls without a display

Two bounded local invocations additionally attempted the real packaged Windows
Canary executable, `/usr/xenia-canary/xenia_canary.exe --help`, as UID/GID1000
after actual readiness. Neither establishes a successful Canary launch.
The first omitted stock generation's Wine environment and exited127 with
`libdl.so.2: wrong ELF class: ELFCLASS64`. The second consumes actual
`batocera_common.wine.Runner.get_environment()`, substituting only its owned
prefix; the loader-class error disappears. With no display/GPU/device mounts,
Wine instead reports Vulkan physical-device enumeration failure and missing
window driver, then reaches the15-second owned-process bound. Only that
invocation's group is terminated before its ephemeral container is removed.
The outer helper's0 records completed observation/cleanup, not a passing child.

The pinned
[Canary option parser](https://raw.githubusercontent.com/xenia-canary/xenia-canary/aee0871/src/xenia/base/cvar.cc)
attaches a console for `--help` and otherwise creates a message-box window.
These observations do not justify changed flags, a guessed virtual-memory cap,
replacement runtime DLLs or additional headless retries. The next discriminating
experiment needs separately admitted actual display/GPU resources and the
unchanged stock-generated environment. Neither headless attempt establishes a working guest.

### Observer metadata and real device-free controls

The
[v44 release recipe](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulators/xenia-canary/xenia-canary.mk)
names Canary `aee0871`. Its
[SDL submodule record](https://api.github.com/repos/xenia-canary/xenia-canary/contents/third_party/SDL2?ref=aee0871)
still names `e11183ea6caa3ae4895f4bc54cad2bbb0e365417`, SDL2.32.2.
The recipe is provenance, not an invented exact stock binary build attestation.
The diagnostic retains its separate MinGW/CMake origin and this SDL pin.
SDL's
[DirectInput consumer](https://github.com/libsdl-org/SDL/blob/e11183ea6caa3ae4895f4bc54cad2bbb0e365417/src/joystick/windows/SDL_dinputjoystick.c#L409)
reads `SDL_HINT_DIRECTINPUT_ENABLED`, not `SDL_JOYSTICK_DIRECTINPUT`.
The corrected observer reports that actual constant. Unset hints still do not
prove backend availability, and compiled backends do not prove live discovery.

The maintained opted-in tests now read immutable image selection before choosing
Wine. They deliberately set `SDL_DIRECTINPUT_ENABLED=0` and require that exact
reported hint plus source/runtime SDL metadata. Both tests fail against the old
executable with the missing hint, then pass against the newly built diagnostic:
real virtual neutral/A-plus-left-X/release transitions and an empty controller
result. Containers remain read-only, no-devices and app-UID, with fresh private
Wine state and independently checked owned-container removal. This establishes
observer sampling and metadata, not Winebus publication, NVIDIA or guest input.

The wrapper's focused process suite passes35 tests. Its first run reached all
behavioral assertions but exited1 during pytest's cleanup of an unrelated old
root-owned temporary tree. A new invocation-owned `--basetemp` avoids touching
that tree and passes; no product behavior or warning policy was weakened.
Full-suite, coverage, statics and all-files gates remain coordinator-owned.

### Remaining native admission

Read-only bounded inspection of the eight operator ISO candidates finds Xenia
GDFX headers and root `default.xex` XEX2 signatures in all eight. The method uses
Xenia's documented
[disc-partition offsets](https://github.com/xenia-canary/xenia-canary/blob/f85f4c3ca/src/xenia/vfs/devices/disc_image_device.cc#L74).
Names and content metadata stay in the private selection record. These are
actual supported-format candidates, not eight successful guests, complete-media
validation, title-specific firmware acceptance or additional licensing claims.

The next discriminating scenario is one explicitly selected stock Canary title,
through the same maintained runner and early guard, with real guest capture and
defined controller-response observations. It must retain original Wine/Xenia
process and window identity, stock exit/neutral state, launcher0, applicable hook
receipt, both cleanup barriers and a verified cold Wine-session relaunch in the
same healthy owned prefix. Shared runner/native ownership is still held by
`DuckStation06`; neither local evidence nor predecessor status authorizes those
effects. NVIDIA dependencies/CUDA lookup, real Windows device transitions and
guest response remain unqualified.

## Findings

Reusable coverage is strongest at prefix admission, preservation, catalog ownership and diagnostic sampling. Native Xbox360 qualification is missing. Existing full regression cannot satisfy the user's explicit Xbox360 requirement unchanged.

Recommend this acceptance structure for later authorized implementation:

1. Preserve all guard/process and catalog-preservation checks for both stock contracts. Add explicit v44 Wine/launcher/interpreter cases after inspecting the selected stock route. Successful handoff must preserve frontend arguments, generated controller policy and inherited graphics environment, not replace stock generation with direct Xenia execution.
2. Make the historical real-Wine smoke reproducible against each candidate's immutable image in disposable userdata. Start with actual SHARE/catalog initialization and normal loader-cache setup, then exercise absent, warm healthy, verified cold healthy, broken association/driver, stale/missing update state and failed-first-use state. Assert refusal and unchanged damaged state; never fix a failure by deleting a prefix or timestamp. Run as the actual app UID/groups/environment, not root.
3. Reuse the observer's device-free virtual/empty checks as diagnostic tests. Record exact SDL provenance and update its version assertion only after inspecting the actual selected Xenia SDL pin. Fix the known diagnostic hint-label defect before treating backend metadata as reliable: it currently records `SDL_JOYSTICK_DIRECTINPUT`, while the inspected SDL consumes `SDL_DIRECTINPUT_ENABLED`. This defect is documented in [owning research](../../../../research/xenia-controller-discovery.md#diagnostic-assets-and-guest-tester-research), not evidence that a disabling override was present.
4. Add an explicit Xbox360/Xenia native case, separate from xemu. Bind accepted output to exact image/source, selected backend/executable, media identity, owned prefix, actual launcher chain and application identity/environment. Require genuine selected-content render evidence at requested geometry, not merely a process, BIOS/dashboard-like output or a Start prompt relabeled gameplay. Observe injected driver/CUDA resolution without a manual corrective command.
5. Establish controller discovery and delivery at their actual boundaries. A registered Linux pad/native SDL result is not Windows discovery. A recognized Windows SDL controller is not Xenia guest input. Require bounded recognizable raw/mapped held-input transitions where the observer is used, plus independent guest response to defined Start/menu/navigation or gameplay actions on an eligible selected title. Physical Moonlight acceptance, if claimed, needs separately authorized operator readiness and observation. Synthetic suite input must be labeled as such.
6. Add title-appropriate menu/exit acceptance using the actual stock Xenia hotkey context. Observe action effect, original pinned Xenia termination, stock launcher success, return to frontend, released input and independent owned cleanup. A signal, cleanup kill or forced launcher termination is failure, not successful exit. MrBoom's accepted gameStop same-device CHANGE hook is evidence for that route only; establish whether the actual Xenia route needs it before claiming equivalent lifecycle behavior.
7. Require fresh-prefix native success and a verified cold-session relaunch using the same owned initialized prefix. Preserve deliberate broken-prefix refusal as a separate negative case. Record reconnect/hotplug disposition explicitly rather than inheriting it from the repaired beta report. Retain supervisor lifetime/process ownership regression and post-run frontend/controller health independently.

Run these requirements for v44-v3 first, then rebuilt43.1 from the same runtime source, with separate disposable homes and evidence. Neither promotion nor deployment is authorized by this note. The current43.1 home must not become a test input or migration target.

## Dead ends / failures

- Repeating `wineboot --update` for an existing prefix or deleting its marker hides the preserved refusal contract and risks operator data. The historical copy-only intervention and explicitly authorized beta repair are not automatic runtime policy.
- The update marker alone is insufficient readiness evidence. Offline registry snapshots can lag live state, while querying a stale prefix can itself initialize it.
- Global Mono disable, fabricated service/device nodes, changing service Start policy or disabling working DuckStation/shared graphics corrections based on chronology are not accepted fixes.
- The XNA GamePad-360-Tester attempt never reached observed guest boot. Its runtime/component rights remain unresolved. Do not vendor it or call it a permanent qualified guest fixture.
- No physical/controller transition claim follows from the historical observers' zero-transition captures. Their discovery observations and the operator's separate game-input report must remain distinct.
- The exact v44 Wine64 path is absent. Replaying the current hardcoded command unchanged would not be a meaningful support qualification.

## Reusable artifacts

Use the linked maintained tests, catalog and wrapper rather than duplicate implementations. The owning research retains private evidence locators for device-free guard verification, copied-prefix experiments, the authorized prefix backup/repair and operator input check. It deliberately omits private environments, media names and registry dumps. Retained v44 merged inventory is local ignored evidence, not a new maintained runtime input.

## Decision impact

Include Xbox360-specific readiness/preservation regressions and a new native Xenia acceptance case in upgrade scope. Keep Xbox/xemu's existing case separately required. Retain historical Xenia graphics and shared process-lifetime fixes as explicit regression boundaries. Passing tests that currently exclude Xenia, an installed v44 backend or a working Wolf compositor cannot close this requirement.

## Follow-up questions

- Which exact stock v44 Xenia backend and Wine command/layout will be selected, and does its generation perform Wine work before final launch?
- Which eligible, rights-reviewed Xbox360 content can provide reproducible guest render, controller response and menu/exit assertions without adopting production userdata?
- What actual stock Xenia hotkey/context and launcher lifecycle evidence will qualify exit on each display path? MrBoom's measured workaround must not be generalized without observation.

The parent owns integration of these findings into exploration. This note adds no specification approval, product code, experiment authorization or deployment change.

### Ticket07 owned native mechanics (2026-11-28)

The current selected-backend case is `xbox360-xenia-canary` on44 only. It is
separate from the stock native Edge default and from original Xbox/xemu. Its
direct launcher consumes the same installed release-specific catalog command
and core/emulator/system precedence as the existing early guard; it does not
select a replacement backend or skip stock configuration generation.

Owned experiments use normal image
`sha256:34b363ae0b56723ebf04624b750bd536e4f30d28ebaec8b4bfcd0899bb1d90ec`,
build `08ced15e2bf84d14af97310bfeef3d32`, with explicitly nonqualifying,
build `08ced15e2bf84d14af97310bfeef3d32`, with explicitly nonqualifying owned read-only source/catalog overlays. Private selected-content identities are omitted; no title or content is distributed.
preserved; the latter is not reused as maintained Xenia source.

Actual Wine launch observations reject two earlier assumptions:

- Canary's real64-bit process uses the stock
  `/usr/wine/wine-proton/lib/wine/x86_64-unix/wine64-preloader`, and Wine reparents
  it to the owned container's PID1. It is not the stock launcher's direct
  `bin/wine` child. The maintained case/root callback bind that real pidfd,
  selected copied PE/ROM command, account, private prefix and launch epoch.
  This narrow Wine route does not weaken other backend ancestry checks.
- Copying the real guest's complete procfs environment to a new Wine helper
  initially fails `wine: Bad server socket 3 : Bad file descriptor`. Wine's
  [`server_init_process`](https://github.com/wine-mirror/wine/blob/master/dlls/ntdll/unix/server.c)
  consumes `WINESERVERSOCKET` as an inherited descriptor and unsets it.
  A separately spawned helper closes that private descriptor. The observer now
  removes only that one-shot token, preserving the actual generated Wine,
  graphics/display, SDL mapping and loader policy while reconnecting normally
  to the same owned prefix. It does not fall back to bare inherited environment.

The first actual display is Canary's first-use disclaimer/browser question,
not guest rendering. Upstream
[`Emulator::Emulator`](https://github.com/xenia-canary/xenia-canary/blob/canary_experimental/src/xenia/emulator.cc)
shows that it precedes emulator setup. The separate `xenia-first-use.exe`
diagnostic companion inspects the exact Canary executable, Xenia dialog class,
disclaimer text and No button before declining the quickstart browser question.
No registry acknowledgment or readiness marker is preseeded. This setup action
is explicitly not SDL/controller or guest-response evidence; the real observer
rejects its distinct output schema.

Failed attempts and private helper/launcher output remain retained. Full
protected comparison passes trials1/2. Trials3/4 retain a false comparison:
streaming both protected archives finds one Steam library-cache JSON with
identical bytes and only a changed mtime. Its private path/metadata are in
the private observation; the writer is not attributed and metadata is not
restored. Other protected API/audio/Docker resource groups and local selected
normal image/recovery TAR identities compare equal, and owned cleanup completes.
These findings do not establish guest rendering, controller response,
cold-session relaunch, final normal-image acceptance or physical-client input.

#### Measured trial6 result

The exact first-use companion and prefix-server reconnection succeed. The real
selected PE/disc, fullscreen nonmodal X11 window, generated mapping,
prefix-owned Winebus reader and live warm readiness are observed. Independent
inspection of the private before/action frames sees `press START` followed by
the guest's sign-in/profile screen. That is a bounded Start response, not
signed-in gameplay or broad renderer correctness.

The real Windows SDL observer reports one recognized controller but zero raw
and mapped button/axis transitions. The case correctly fails this distinction.
No successful ordinary Guide+Start exit, independent callback or cold relaunch
is claimed; forced owned teardown is recorded before successful host cleanup.
The cause of the missing observer samples is not yet established. Foreground
versus background acquisition is a next discriminant, not a finding or license
to silently override the selected guest's backend policy.

Trial6 preserves API/app/profile/session/lobby, Docker and Pulse observations
and the local selected normal image/TAR. Its broader raw protected comparison
remains false: streamed comparison isolates one unchanged-content Steam cache
JSON mtime. Trial5's raw comparison remains false despite equal streamed
protected records; no explanation is asserted. Ticket07 remains In progress; no normal-image or shared-gate acceptance follows.

#### Observer message-dispatch discriminant and two-session core proof

The trial6 private payload contains complete runtime/device/state/summary
records,1462 bytes and exit0, but no raw or mapped transitions. The device GUID
uses SDL's explicit RawInput driver marker. The single state is a changed-only
record, not evidence of one polling iteration;10ms and10000ms were requested
settings, not measured sampling or elapsed times.

Pinned SDL source identifies a missing dispatch path rather than establishing
foreground acquisition as the cause:

- The [focus suppression predicate](https://github.com/libsdl-org/SDL/blob/e11183ea6caa3ae4895f4bc54cad2bbb0e365417/src/joystick/SDL_joystick.c#L1689-L1701)
  requires an SDL window. This observer initializes joystick/gamecontroller/events
  without video or an SDL window.
- SDL's [Windows joystick notification window](https://github.com/libsdl-org/SDL/blob/e11183ea6caa3ae4895f4bc54cad2bbb0e365417/src/joystick/windows/SDL_windowsjoystick.c#L289-L345)
  belongs to the initializing thread when
  [SDL_JOYSTICK_THREAD is unset/default false](https://github.com/libsdl-org/SDL/blob/e11183ea6caa3ae4895f4bc54cad2bbb0e365417/src/joystick/windows/SDL_windowsjoystick.c#L497-L512).
  RawInput registers
  [RIDEV_INPUTSINK](https://github.com/libsdl-org/SDL/blob/e11183ea6caa3ae4895f4bc54cad2bbb0e365417/src/joystick/windows/SDL_rawinputjoystick.c#L2077-L2095)
  and updates state through
  [WM_INPUT dispatch](https://github.com/libsdl-org/SDL/blob/e11183ea6caa3ae4895f4bc54cad2bbb0e365417/src/joystick/windows/SDL_rawinputjoystick.c#L2153-L2167).
- [SDL_PumpEventsInternal](https://github.com/libsdl-org/SDL/blob/e11183ea6caa3ae4895f4bc54cad2bbb0e365417/src/events/SDL_events.c#L912-L928)
  invokes the platform message pump only with a video device. Repeated joystick
  updates alone do not dispatch that thread's queued Windows messages.
  Actual Proton revision81d78e4f3ea
  [routes background RawInput to INPUTSINK registrations](https://github.com/ValveSoftware/wine/blob/81d78e4f3ea/server/queue.c#L2192-L2245);
  no guest focus/backend override is justified by the retained neutral sample.

The corrected observer alone adds a bounded PeekMessage/TranslateMessage/
DispatchMessage drain, at most256 messages and2ms per sample. It records the
thread hint, changed-state ticks and Windows/RawInput dispatch counts without
creating a video window, changing foreground focus or overriding inherited SDL
policy. Diagnostic builds retain pinned source and licenses. Device-free
virtual/empty controls and current causal native helpers pass20 tests.

Trial7 preserves the same selected stock/Wine/prefix/controller policy and
observes actual ordered neutral, A-plus-left-X and neutral-release raw/mapped
samples. Fresh ordinary Guide+Start exit, original process/window disappearance,
launcher0 and the independent stock-dispatched root callback/default reset
succeed. The next independently cold launch reaches rendering, then honestly
fails because its fixed exclusive `emulator-before-chord.json` collides with
the first session's evidence. The correction gives each Xenia session its own
fixed exclusive boundary names; duplicate writes within one session still
refuse. Earlier files are not overwritten.

Trial8's maintained case passes both fresh and independently cold sessions in
the same owned prefix. Each observer dispatches8 Windows messages, including7
WM_INPUT packets, and measures4 raw/mapped button transitions and2 raw/mapped
axis transitions. Both include ordered held A/left-X and release samples.
Changed-state ticks are fresh85/495/1399/1954/2264ms and
cold68/493/1363/1933/2244ms. This discriminant supports the missing Win32
dispatch as the cause of this observer's neutral cache; it does not claim all
historical zero-input reports have the same cause.

Both real sessions verify stock-replaced Wine LD_LIBRARY_PATH, injected CUDA
preload, actual mapped injected CUDA and NVIDIA Vulkan driver plus six injected
NVIDIA dependencies. Fresh and live warm readiness, empty prefix-process cold
boundaries, distinct pinned guests/launchers, same prefix inode, original
unforced exit, launcher0, independent root callbacks, default reset and closed
process observers are retained. Shared production identity helpers now live
outside diagnostics. Host cleanup proves container/lobby absence and owned
state removal; no forced emulator teardown is used in trial8.

Independent inspection of all four trial8 frames sees the selected guest's
press START prompt before the sequence and its sign-in/profile overlay after
it in both sessions. Independent visual review establishes that bounded Start
response, not signed-in gameplay, broad visual correctness or physical
Moonlight input. The local maintained review command refuses the actual
source-overlay report despite this machine/visual evidence. Its first call
also correctly refused a nonprivate judgment file; the corrected mode0600
call fails specifically on source-overlay qualification. Neither failure is
rewritten or used to publish a qualification.

Trials7/8 preserve the scoped API/app/profile/session/lobby, Docker, Pulse and
local selected normal image/TAR observations. Their broader compressed
protected-file comparisons remain **false**. Streaming122479 records in each
pair finds the same one unchanged-content Steam cache JSON with only mtime
changes. Private paths/metadata remain in the private observation and the
compressed archives. The writer is not attributed; no unrelated state is
restored, deleted or waived. This is not a whole-protected-state pass.

The eighth source-overlay experiment supplies the settled core proof described above. It is not a normal-image result.
Ticket07 remains In progress pending the coordinator's combined06/07 normal
build, final baked/no-source-bind evidence, applicable shared gates and separate
physical-client sign-off.

#### Settled review and causal controls

The maintained local operation is now `review --review-case CASE`, preserving
MrBoom's explicit four-frame judgments and adding Xenia's independent fresh/cold
render/controller-response descriptions. The qualifier's repeatable
`--reviewed-native` inputs permit both cases to resume the same original
attempt without replaying local, packaged or native effects. Xenia's positive
publication, consumption, expanded reuse and mixed resumption are exercised
with synthetic owner-only retained files, not presented as normal-image guest
qualification. Explicit project-root authority flows through CLI, Coordinator
and session resumption; an owned subprocess proves foreign-working-directory
review, and missing Xenia root authority refuses instead of guessing.

Post-integration focused evidence reports374 passed/7 failed in47.14s; all
seven failures come from positional MrBoom fixture selection after Xenia was
appended. Explicit named MrBoom declarations restore those seven controls,
which pass in0.28s without weakening the stock inventory check. The earlier
two-file collection SyntaxError, old pytest-garbage cleanup problem and other
red/green records remain retained. The final source also requires raw button
and raw axis changes independently, not tuple inequality alone; both actual
trial8 streams pass the stronger reducer. Real process-mapping, pidfd race and
worker-thread completion controls are included.

Source/core and resources are released at07:07 UTC. Exact locators and
check/failure attribution are in the private observation. No full suite, normal
candidate, final shared gate or physical-client acceptance is claimed.

#### Production discovery and retained-selection correction (07:35 UTC)

The07:07 source/core release was premature. Critical review found that normal
`StockGameLifecycle.tick()` selected only direct RetroArch children, while the
maintained DuckStation/Canary probes registered their selected process through
the diagnostic `stock-pin` RPC. The earlier experimental trials therefore did
not establish the normal automatic-discovery path.

Normal discovery now validates the unique exact selected actor through the
already admitted launcher/backend/process rules. DuckStation and MrBoom retain
launcher ancestry; Canary retains the exact stock Wine preloader, selected
PE/ROM arguments, account, owned prefix and accepted launch epoch needed for
Wine's observed PID1 reparenting. Every candidate holds its pidfd through the
uniqueness decision. Ambiguity and wrong authority refuse permanently for that
launch; neither subsequent disappearance nor a replacement actor can turn the
original lifetime into a pass. No process-name or prefix-only admission is
introduced.

The public registration method, RPC branch and source/test callers are removed.
The maintained probe only observes the normal root service's retained actor,
checks the exact identity/arguments and refuses a different actor or discovery
failure. `stock-state` remains observational. Public lifecycle controls invoke
gameStart, an ordinary tick and gameStop without any diagnostic request.
Existing regular service polling drives the real route.

Owned source-overlay Canary trial9 passes fresh and cold normal discovery,
Windows sampled input, original-lifetime stock exit and independent root
Owned source-overlay Canary trial9 passes fresh and cold normal discovery, Windows sampled input, original-lifetime stock exit and independent callback/default-reset receipts.

Fresh actor2296/start149536760 and cold actor2974/start149541091 are distinct
stock Wine processes, both observed with PID1 ancestry. Their accepted launcher
identities are686/start149534189 and2605/start149540640 respectively. The
maintained probe records `diagnostic_registration: false` for both sessions.
The report and host outcome pass, including both cleanup barriers and the
complete protected comparison.

Owned DuckStation trial10 also passes production discovery, active native
Owned DuckStation trial10 passes production discovery, active native Qt/Wayland OpenGL rendering and ordinary stock exit.

Actor919/start149559304 is the exact child of admitted launcher686. Native
discovery, root callback/default reset, neutral input, original-window absence,
launcher0 and host container/lobby/state cleanup pass. The adapter nevertheless
exits1: its raw broader protected-file comparison is false. Remote bounded
streaming compares122479 records and finds one identical-content Steam
library-cache JSON with only mtime changes; the private observation retains
the private metadata. API/app/profile/session/lobby, Docker, Pulse and local
normal-image/TAR observations compare equal separately. Earlier false results
are not overwritten, attributed or waived.

Both trials are explicitly experimental and qualification-ineligible. They
exercise the changed production-discovery routes, not a new normal image.
Their overlays predate only the final lint/helper extractions; the coordinator
must use baked final source for acceptance. Independent actual-frame judgments
from trial8 are not silently transferred to trials9/10 or to the final image.

Host review preparation now requires the retained selection's schema1, system
and media identity to match the probe before publication. Stale identity, wrong
system and wrong schema refuse causally; valid owner-only publication then
round-trips through the reusable-proof consumer.

Final focused controls pass330 in7.08s. A preceding run exposed eight negative
fixtures whose extracted helper mutated copies without writing them back.
Correcting that helper restores all54 review controls and the final330 pass;
the original refusals remain strict. Ruff, mypy and basedpyright pass across19
scoped files. The reported high-entropy fixture value is the public SDL commit
already pinned by `tests/assets/windows-sdl-probe/Dockerfile`, with narrowly
explained inline annotations rather than a baseline change. Failed logs,
invocation/scope mistakes and prior causal reds are retained separately.

The production-discovery tranche records the checks and remaining gates above. Native resources are
released and the06 BIOS view remains untouched. The reserved combined normal
build, baked/no-source-bind proof, applicable full shared gates, independent
normal-image review/reusable qualification and physical-client sign-off remain
outstanding. Ticket07 stays In progress.

#### Process-teardown race correction (07:57 UTC)

The final runtime review found a separate production failure. A matching
executable could become a zombie between `samefile` and either command-line
read. Linux leaves its procfs entry present but returns an empty cmdline;
the strict decoder raises `ValueError`, which escaped the normal service tick
into LabWC supervision. Catching only missing-process/file errors was
insufficient. Wine's selected-process environment decoder has the same
teardown distinction.

Discovery now acquires the candidate's existing `OwnedProcess` pin before the
first argument/selection read. A small read/selection helper serves both
discovery stages. It translates a decoding `ValueError` to process departure
only after that borrowed pidfd/start identity becomes invalid, and checks
liveness again after successful reads. Malformed live data still raises.
Ancestry, application validation and receipt errors are outside that recovery
handler; no blanket `ValueError` catch surrounds discovery or admission.
Candidate ownership still unwinds through `finally`, including skipped and
refused actors. Exact executable/backend/ROM/account/prefix/launch epoch and
unique-actor authority are unchanged. Normal polling remains independent of
observational stock-state requests, with no registration endpoint restored.

The public gameStart/tick control fails causally on both old reads before the
repair. the private observation retains those two uncaught departed-actor failures
and the new first-read ownership assertion. The affected final run passes104
tests in4.82s, including13 new controls: first/second-read departure, reused
start identity and malformed-live data; actual unreaped zombie children with
empty procfs cmdline and real closed pidfds in both stages; Wine environment
teardown/live refusal; and a non-read `ValueError` that must still propagate.
The existing genuine MrBoom/Canary/Duck discovery/completion and43.1/44 wrapper
controls remain exercised. Scoped Ruff, strict mypy and Basedpyright error
checks pass. The unrestricted earlier Basedpyright log retains88 warnings;
these are not a warning-free or whole-project result.

Changed-source Canary trial12 passes both fresh and independently cold
same-prefix production discovery without diagnostic registration. It observes
actual Windows samples, original unforced stock exit, launcher0, root callback/
default reset, closed process observers and both host cleanup barriers. Fresh
actor2305/start149703191 and cold actor2989/start149707550 retain actual Wine
PID1 ancestry. DuckStation trial13 passes normal discovery for
actor921/start149721759, native Qt/Wayland active OpenGL and ordinary stock
exit with the independent root callback and cleanup barriers. Its complete
protected comparison passes.

Canary trial12's native case passes, but its adapter exits1 for the broader
protected-file comparison. Streaming122479 records finds one unchanged-content
Steam cache JSON with only changed mtime. The private path and metadata remain
in the private observation; the raw comparison remains false. API/app/profile/
session/lobby, Docker, Pulse and local selected normal image/TAR observations
compare equal separately. No writer attribution, unrelated-state restoration
or protection waiver follows. Earlier false comparisons remain false too.

Trial11 failed before native admission because the new remote systemd scope
did not inherit Docker's PATH. Its failed logs and partial protection capture
are retained. Read-only executable discovery supplies the actual path to the
corrected adapter. Local host checks/native adapters and remote streaming
helpers run in actual8GiB/no-swap systemd units with file-backed records.
Only completed owned pytest roots were removed. Native/input/observer/source
ownership is released; the06 read-only BIOS view and production prefixes are
preserved.

The exact checks, failed attempts and scoped cleanup outcomes are summarized above.
Both native smokes remain source-overlay, qualification-ineligible evidence.
No actual-frame judgments from earlier trials are transferred, and no baked
qualification or physical-client result is claimed. Final runtime review,
the reserved combined normal build, baked/no-source-bind evidence, stable
shared hooks/full checks, independent normal-image review/reusable proof and
separate physical-client sign-off remain coordinator-owned. Ticket07 stays
In progress with its original acceptance boxes unchecked.

### Normal replacement acceptance, 2026-11-28 11:39 UTC

The normal replacement image is
`sha256:f42c0e7719d4884d66d5ba4789202c594c5f8dbc37348c75b14a599e65797a02`,
build `a91824203d434c7cb303583080362ff5`. The diagnostic discovery repair is
baked in. No source bind, actor registration or admission override supplies
this evidence. Exact commands and original records are indexed in
the private handoff.

Actual installed local Wine/catalog checks pass fresh, warm, independently
cold, registry-flush, LF/CRLF and preserved-fault refusal scenarios. Stock
Edge remains default and bypasses Wine; selected Canary executes the early
guard and unchanged stock launcher. The modified catalog remains untouched
and refuses launch. This run uses a new disposable prefix, not a production
or previously qualified prefix.

After explicit transfer clearance, one maintained ordinary Canary invocation
passes fresh and independent same-prefix cold sessions. Both original
Wine64-preloader actors use actual UID1000 and GPU groups26/303/1000, injected
570.195.03 CUDA/Vulkan dependencies, normal unregistered discovery and closed
process observers. Real Windows samples separately show neutral, raw/mapped
A plus left-X−24000, then release. Direct review of all six new captures
shows the white `press START` prompt changing to the green sign-in/profile
menu after Start in both sessions. This is menu response, not correct artwork,
3D gameplay, in-game axis response or physical Moonlight acceptance.

Ordinary Guide+Start ends each original actor/window without forced teardown;
both stock launchers return0. Independent raw gameStop receipts match the
app receipts and prove neutral same-final input, effective stock callback and
default reset. Both cleanup barriers and Wolf/Pulse health pass. Exact-owner
console/events survive natural exit and auto-removal. Application exit is0,
OOMKilledfalse, Error empty, with no OOM event. The late shutdown
ConnectionResetError104 remains recorded and does not explain the old
unobserved exit1. Earlier failures and false preservation comparisons remain
unchanged historical evidence.

All ten streamed protection groups and local selected image/TAR observations
compare equal. The protected-file sample covers122479 selected configuration
files and1,659,128,125 content bytes, not every home/recovery metadata field.
Native/input ownership was released before review. The supported retained
review publication and independent read-only consumer report acceptance,
evidence and cleanup complete, preserving the raw pending-visual report.
Coordinator independent final review remains the ticket completion gate.
No shared suite/hooks, native retry, service restart, driver change, registry
publication or catalogue activation ran in this tranche.
