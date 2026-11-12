# Xenia controller discovery investigation

Status: Winebus readiness guard implemented and verified in disposable local prefixes; beta game input restored separately per operator report. Original initialization failure remains unexplained. Last updated: 2026-11-12.

This record owns the ongoing investigation, experiments, rejected explanations and remaining questions. It is standalone research, not a specification or an implementation authorization. [Current application state](../current/app.md#manual-beta-diagnosis) records deployed behavior; the [Batocera standard](../standards/batocera.md) owns integration policy and verified reusable lessons.

## Operator observations and regression boundary

The operator reports that Xbox 360 controller input previously worked and that other tested emulators still accept the controller. Preserve that previous-working report as evidence. The operator believes the last successful Xenia test was before the DuckStation fixes, but is uncertain about the timing. The exact working image, Wine prefix state and launch environment have not been identified.

That recollection makes the DuckStation period worth comparing; it does not establish a causal link. Archived title-screen rendering and automated suites that excluded Xenia cannot replace or contradict the operator's physical-input observation. A useful regression comparison needs both image contents and persistent prefix state, not an image rollback against an unknown changed home.

## DuckStation chronology and cross-emulator exposure

The archived work did demonstrate DuckStation corrections, but its scope needs separating from Xenia input:

| Historical boundary                                                   | Archived evidence                                                                                                                                                                                                                                                                                                                                                                                      | Xenia input implication                                                                                      |
| --------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------ |
| Original full-x86 launch corrections, before the DuckStation campaign | [Wine dependency lookup and injected CUDA](../completed/specs/gow-full-x86/research/runtime-troubleshooting.md#xenia-mixes-stock-cuda-with-the-injected-driver) allowed Xenia Canary to render its Start prompt at both tested resolutions; image `e0c179a04267`, source `fcffbfd04685`                                                                                                                | Rendering only; the record explicitly excludes controller gameplay                                           |
| Input-transport activation on 2026-10-27                              | [Deployment record](../completed/specs/gow-input-transport-deployment/completion.md#accepted-limits-and-operator-acceptance), image `c0cf25d69864`, source `4e09792ac70e`, qualified frontend/receivers and RetroArch; operator confirmed shortcuts in the emulators tried                                                                                                                             | Useful pre-DuckStation comparison candidate, not an image-bound Xenia input qualification                    |
| DuckStation investigation dated 2026-10-30 and its later continuation | [Shared GBM correction](../completed/specs/wolf-integration/research/duckstation-startup-failure.md#demonstrated-nvidia-gbm-selection-failure-and-correction), injected GLX preload and later [actual Qt-window visual correction](../completed/specs/wolf-integration/research/duckstation-startup-failure.md#actual-egl-config-and-qt-window-trace) addressed different measured graphics boundaries | Shared startup changes can affect other emulators; no archived Xenia controller A/B established a regression |
| Final DuckStation/native baseline                                     | [OpenGL and Vulkan qualification](../completed/specs/wolf-integration/research/duckstation-startup-failure.md#native-regression-invocation-and-fixture-correction) passed independently on image `109c14e2c097`, source `175676dc4cbb`                                                                                                                                                                 | Qualified the undecorated PSX routes, not Xenia or physical Moonlight forwarding                             |
| Repository modernization and epic completion                          | [Modernization limits](../completed/specs/repository-modernization/completion.md#deviations-and-limits) and [combined epic limits](../completed/epics/repository-maturation/completion.md#deviations-and-limits) explicitly retained Xenia as a nonblocking qualification gap                                                                                                                          | Their passing gates neither prove Xenia input worked afterward nor locate when it stopped                    |

These abbreviated image/source IDs are historical comparison locators, not immutable launch instructions or known-good controller baselines. The linked records retain full identities. Some older local/target payloads were retired; do not assume an archived manifest means its image or source tree is still available.

### What the DuckStation correction demonstrated

The isolated NVIDIA GBM comparison changed only allocator selection and got past EGL-X11 display acquisition. DuckStation still failed afterward. Later traces identified a different problem: the actual Qt window visual differed from the selected EGL config's native visual, and window-surface creation failed with `EGL_BAD_CONFIG`. Supplying the matching visual made the actual surface succeed while retaining stock library paths. That early black-output diagnostic was not full emulator acceptance.

The permanent wrapper discovers a screen-valid visual instead of hardcoding the observed ID. Subsequent ordinary native OpenGL and Vulkan runs separately passed rendered output, suite-pad consumption, native Guide+Start, pinned emulator exit, launcher zero and cleanup. Correcting forced NV12 producer caps and matching the supported PSX no-bezel fixture were separate test-input corrections. Neither is a global Xenia configuration change. See the [final qualification record](../completed/specs/wolf-integration/research/duckstation-startup-failure.md#native-regression-invocation-and-fixture-correction).

### Scoped wrapper versus shared startup

The shipped [partial system override](../../build-assets/runtime/es_systems_gow_duckstation.cfg) changes only `psx` and prepends the wrapper directory only for that frontend command. The [wrapper](../../src/batocera_gow/runtime/duckstation_wrapper.py) reads final generated renderer settings, adds `-visual` only for OpenGL and execs the absolute stock DuckStation with the existing environment. It does not rewrite SDL mappings, Wine registry state, Mono settings or `LD_LIBRARY_PATH`. The [pinned Xenia generator](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/core/batocera-configgen/configgen/configgen/generators/xenia/xeniaGenerator.py) invokes Wine/Xenia, not that PSX wrapper.

The wider campaign also changed shared graphics startup. Current [application environment assembly](../../src/batocera_gow/runtime/runtime.py) supplies NVIDIA GBM selectors to application children and preloads architecture-matched CUDA then NVIDIA GLX, preserving inherited preloads. The [common launcher](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/core/batocera-configgen/configgen/configgen/emulatorlauncher.py#L574-L602) merges generated values over its inherited environment. Xenia replaces `LD_LIBRARY_PATH`, but those shared GBM/preload selections can still reach Wine. Earlier loader-cache/CUDA corrections addressed demonstrated Xenia graphics problems and predate the later DuckStation GLX addition.

Shared startup also prepares DuckStation's own database link and installs its scoped override before the frontend. Those outputs are not Xenia's controller database or a Wine-prefix migration, but startup validation is shared. A PSX-only executable wrapper therefore does not prove that every change made during the DuckStation period is isolated from Xenia.

The [archived shared-graphics audit](../completed/specs/wolf-integration/research/duckstation-startup-failure.md#vulkan-comparison-and-shared-graphics-regression-audit) compared manifests for sources `baab3bf6` and `eae32ade`. It found eight changed paths including shared runtime; input-transport/controller assets had equal hashes for that pair. Historical fulltext was unavailable. This was not a comparison against the operator's unidentified last-working Xenia session. Equal mapping hashes do not exclude indirect effects, and shared graphics changes do not prove an input cause.

Remaining comparison candidates are shared GBM/preload behavior, loader/cache assumptions, startup state handling and Wine-prefix provenance. Do not disable those settings globally or remove working DuckStation corrections based on timing alone.

## Input layers and diagnostic boundary

The observed route is:

```text
Physical controller / Moonlight
  -> Wolf virtual Linux gamepad
  -> Winebus native SDL and Windows device publication
  -> Windows SDL joystick backend
  -> Xenia controller-added events and guest slot assignment
  -> guest input
```

The stock generator selects Xenia's SDL input driver and Wine Proton. Native Linux SDL, Winebus's native SDL backend and Xenia's statically linked Windows SDL are separate layers. Success at one does not qualify the next.

The retained Xenia launch identifies Canary `f85f4c3ca`. Its [SDL submodule pin](https://api.github.com/repos/xenia-canary/xenia-canary/contents/third_party/SDL2?ref=f85f4c3ca) is `e11183ea6caa3ae4895f4bc54cad2bbb0e365417`, SDL 2.32.2, built through [Xenia's static SDL project](https://github.com/xenia-canary/xenia-canary/blob/f85f4c3ca/third_party/SDL2-static.lua). Batocera source inspection uses `155c2d8d304cbb53db52e9479dcf683392821d5c`. Nearby Valve Wine source `b8fdff8e1f855b5276ec4ddca0f31b2792554322` explains candidate mechanisms but is not an exact-source attestation of the packaged Kron4ek Wine binary.

## Observed failing session

The operator launched an Xbox 360 game and reported that Start did nothing. In that same session:

- A passive Linux evdev capture received 14 Start presses and 14 releases in 20 seconds, with no `SYN_DROPPED`.
- Native Linux SDL recognized one game controller.
- The Windows SDL observer, alongside Xenia in the same prefix and generated environment, reported zero joysticks/controllers over 20 seconds and exited 2.
- A live registry query found no `HKLM\System\CurrentControlSet\Services\winebus` key. The observed Wine driver host mapped mountmgr but not winebus.

The captures used the application's effective UID 1000, supplementary groups 0,26,303,1000, zero effective capabilities and NoNewPrivs. A root-shell result would not be equivalent.

This localizes the observed discrepancy between working Linux delivery and failed Windows SDL discovery. It does not directly expose Xenia's internal SDL state. The observer uses the same SDL source revision but is not a byte-identical Xenia build. The persistent Xenia executables matched their packaged copies, so stale copied executables were not supported by that comparison.

A retained launcher log ended at 12,288 bytes inside its environment record. Later experiments reconstructed the frontend environment plus retained Xenia overrides; they did not recover an exact complete replay environment.

## Disposable-prefix experiments

Each live experiment required separate operator authorization. Temporary HOME, prefix, cache, configuration, data and temporary directories were independently owned. No experiment repaired the existing prefix or changed global Wine settings.

| Experiment                                                                                      | Actual result                                                                                                                                     | Limit                                                                                                            |
| ----------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| Fresh prefix with baseline overrides                                                            | Observer did not begin within 65 seconds                                                                                                          | Initialization timeout, not zero-controller evidence                                                             |
| Instrumented fresh initialization                                                               | INF installation and `control.exe appwiz.cpl install_mono` remained active at 20 seconds; bounded teardown followed                               | Does not distinguish local MSI work, modal prompt or another Mono delay                                          |
| Fresh prefix with only process-local `;mscoree=` added to the baseline DLL overrides            | Observer completed in 12.35 seconds, recognized/opened one Xbox controller, reported neutral state; subsequent query found Winebus service/policy | No physical transitions; not a production fix                                                                    |
| Another temporary prefix prepared through a registry query, then delayed before observer launch | Winebus query succeeded; later 30-second observer reported zero devices and exited 2                                                              | Intermediate Wine server/driver-host identities were not captured; restart or re-enumeration remained hypotheses |

The coordinated attempt coincided with operator-reported session exits and controller trouble. Those observations were not dismissed as accidental menu actions or assigned to Wine without evidence. Physical testing was paused. Exact-prefix cleanup removed live owned Wine processes and temporary state; defunct child records were not treated as active sessions or justification to restart the container.

### Three-phase comparison after the supervisor fix

The later authorized comparison used the deployed stability-fix image `sha256:b332ca10adecf82ec3f3a97d8863e136430c80d5c1ac0aeec05d2ca5e337ee2b`. It reconstructed the frontend environment plus the retained Xenia controller mapping and DLL overrides, selected Wine Proton, retained `SDL_JOYSTICK_HIDAPI=0`, and added `mscoree=` only for diagnostic processes. This differs from an unmodified production launch.

One disposable prefix was used across all phases. No registry executable or explicit wineboot command preceded the first observer. Wine process identities included Linux PID and start time, excluding zombies.

| Phase                                                                             | Observation interval | Result                                         |
| --------------------------------------------------------------------------------- | -------------------- | ---------------------------------------------- |
| Observer as first Windows executable                                              | 20 seconds           | One recognized controller, successful open     |
| Second observer overlapping the first                                             | 6 seconds            | Same result, verified same wineserver identity |
| Observer after verified natural Wine-session exit, in the same initialized prefix | 8 seconds            | Same result, verified new wineserver identity  |

Each observer exited 0 and reported an Xbox One S Controller with eleven raw buttons and six raw axes. Winebus and native SDL were mapped in the driver host in both Wine sessions. Startup traces contained native SDL initialization/mapping, a controller descriptor and non-hidraw device creation. No capture storage cap was exceeded. The experiment completed in 39.8 seconds.

All recorded raw/mapped button and axis transition counts were zero. No buttons were requested or input injected. The result establishes recognition/opening under these conditions, not physical Windows input, Xenia event handling or guest behavior. A Wine-session restart alone did not reproduce the earlier failure.

After cleanup, no live owned Wine process remained, the disposable tree was removed, the frontend remained running and the controller remained registered. Supervisor descriptors returned to the preceding snapshot of 15 descriptors/eight pidfds. This is narrow session evidence, not universal stability acceptance.

### Existing-prefix contrast

Read-only inspection after the successful comparison found no Winebus mention in the existing Xbox360 prefix's `system.reg` or `user.reg`, although `.update-timestamp` matched the packaged `wine.inf` timestamp. The successfully initialized disposable prefix contained Winebus sections after natural Wine exit.

The first mid-session disk-registry snapshot of that successful prefix had contained no Winebus sections yet. Offline registry files can lag live state; a mid-session file read is not interchangeable with a live registry query. The earlier failing-session live query and driver-host inspection remain separate evidence.

At that boundary incomplete initialization remained a hypothesis. The following write-isolated comparison tested the existing prefix contents rather than inferring their behavior from missing saved entries.

### Write-isolated copied-prefix reproduction and initialization update

The operator authorized continuation with the copy comparison. Beta had a new session on the same stability-fix image, with a registered controller and no live Wine process. The original prefix contained 1,361 regular files totaling 384,428,404 bytes and sixteen symlinks.

The helper entered beta's existing mount/PID/network/IPC/UTS context, then created a separate private mount namespace. Every forwarded mount was rebound and recursively marked read-only there. Even root's non-truncating write-open of the original registry failed with `EROFS`; beta's original namespace remained writable and unchanged. Copies preserved symlinks, while the read-only mounts protected their external userdata targets. Diagnostic prefix/HOME/cache/config/data/tmp state remained independently owned. Wine ran as the actual app UID/groups with zero effective capabilities and NoNewPrivs.

The first setup attempt failed while collecting PID-1 namespace metadata after privilege drop. No Wine executable had started. The exact failed-setup directory was verified using owner/mode, observer hash, copied registry hashes and absence of users, then removed. Namespace verification was moved before privilege drop; this was a diagnostic setup correction, not a Wine result.

Both completed comparisons used the same reconstructed environment, including process-local `mscoree=`, HIDAPI=0 and the current shared graphics environment. All observer windows were eight seconds. Each phase stopped only its own prefix's Wine server and verified no live owned process before continuing.

| Completed comparison                                                     | Phase                                                         | Windows controller result                | Winebus saved sections after exit |
| ------------------------------------------------------------------------ | ------------------------------------------------------------- | ---------------------------------------- | --------------------------------- |
| Initial comparison, 25.6 seconds total                                   | Unchanged copy of existing prefix                             | Zero devices, exit 2                     | Zero                              |
| Same comparison                                                          | Fresh-prefix control                                          | One recognized/opened controller, exit 0 | Twelve                            |
| Repeated comparison with initialization intervention, 40.4 seconds total | New unchanged copy                                            | Zero devices, exit 2                     | Zero                              |
| Same repeated comparison                                                 | Fresh-prefix control                                          | One recognized/opened controller, exit 0 | Twelve                            |
| Same repeated comparison                                                 | Stock `wine64 wineboot.exe --update` in the failing copy only | Update exited 0                          | Twelve                            |
| Same copy after that update                                              | Observer in a new Wine session                                | One recognized/opened controller, exit 0 | Twelve                            |

The updated-copy observer mapped Winebus/native SDL and opened the controller. Raw/mapped button and axis transition counts remained zero. No physical input was requested or injected, no game ran and no log cap was exceeded.

This demonstrates a reproducible prefix-state-dependent Windows discovery failure and a diagnostic initialization operation that restores discovery in a copy. The intervention refreshes multiple Wine components, so it does not isolate a single missing registry value. It does not establish why the original prefix became incomplete, that Mono alone caused it, or that Xenia guest input is repaired.

No DuckStation graphics correction was removed for these comparisons. Successful discovery with the current shared graphics environment argues against an unavoidable current-image controller failure, but does not settle whether historical shared changes contributed to the prefix's state.

The original `system.reg` and `user.reg` hashes matched before and after both experiments. All copied/fresh prefixes and live owned Wine processes were removed; no disposable copy directories remained. The original home mount remained writable in beta's namespace, EmulationStation stayed alive and the controller remained registered. Supervisor counts were again 15 descriptors/eight pidfds. No original-prefix update, global DLL override, stock modification, image change or service restart occurred.

## Authorized beta-prefix repair

After the copied-prefix comparison, the operator explicitly authorized the one-time repair of beta's actual Xbox360 prefix. The exact running container, stability-fix image and beta home ownership were revalidated. No Wine or Xenia process was running.

A root-private server backup retained the entire idle prefix in a 387,102,720-byte TAR, including numeric ownership, modes, ACLs, extended attributes, hardlinks and symlinks without following external targets. TAR comparison against the source passed, the full source inventory stayed unchanged during backup, and the archive digest was rechecked before mutation. Backup restoration was not needed or exercised; its location and digest remain in private evidence.

The repair helper used a separate private mount namespace. It recursively protected every forwarded mount read-only, verified a registry write-open failed with `EROFS`, then exposed only the original Xbox360 prefix through an independently cloned writable mount. Its parent and all other forwarded mounts remained read-only. Wine ran with the actual app UID/groups, zero effective capabilities and NoNewPrivs. The original namespace's mount flags were unchanged.

Only the initialization command received process-local `mscoree=`. Subsequent observers omitted that override, retained the generated DLL/controller policy and actual frontend HOME, and used private cache/tmp directories. These remain reconstructed diagnostic launches, not the stock frontend/configgen command.

| Phase                                                                             | Result                                   | Winebus saved sections after exit |
| --------------------------------------------------------------------------------- | ---------------------------------------- | --------------------------------- |
| Stock `wine64 wineboot.exe --update` in the backed-up actual prefix               | Exit 0                                   | Twelve                            |
| Eight-second observer in a cold Wine session, without the Mono override           | One recognized/opened controller, exit 0 | Twelve                            |
| Second eight-second observer after owned Wine teardown, without the Mono override | One recognized/opened controller, exit 0 | Twelve                            |

Both observers opened the controller without an open error and reported eleven raw buttons and six raw axes. Every raw/mapped button and axis transition count was zero. No physical buttons were requested or injected. All phases completed without timeout or capture truncation in 25.3 seconds total.

Only `system.reg` and `user.reg` changed content among pre-existing regular files. All 498 protected original non-Windows files/symlinks retained their recorded contents, ownership, modes and timestamps; all sixteen original symlink targets were preserved. Sixteen entries were added by Wine. External mounted userdata was read-only during the repair and observers. The verified backup remains on the server.

Independent postchecks found no live Wine process or disposable repair directory. The frontend stayed alive, the controller remained registered, and the original home/prefix mounts remained writable. No launcher wrapper, stock file, generated controller mapping, persistent DLL override, image selection or Wolf service was changed.

This repairs the demonstrated Windows discovery boundary in the actual prefix across cold Wine sessions, without requiring a permanent Mono override. The normal-launch check below adds operator-reported guest-input acceptance. It does not establish the original trigger or a repeatable fresh-prefix initialization policy.

## Normal frontend launch and operator input check

The operator launched a game normally in beta and confirmed readiness before any test presses were requested. Read-only inspection identified the live Xenia Canary process in the repaired Xbox360 prefix on the same stability-fix image. Its ancestor chain included stock `/usr/bin/emulatorlauncher` and EmulationStation. The generated environment contained no Mono override.

A sixty-second Windows SDL observer ran alongside that existing Xenia process, using its actual environment, UID and supplementary groups, zero effective capabilities and NoNewPrivs. It recognized and opened one controller and exited 0 without timeout or stderr capture loss. It reported zero raw/mapped button and axis transitions. This capture therefore establishes concurrent recognition/opening, not button delivery; the reason its sampled state did not change is unresolved.

Once capture was armed, the operator was asked to press/release Start once and move the left stick left/right without Guide or hotkey combinations. The operator then reported that the game was working. This is operator-confirmed guest-input recovery for the current beta image, repaired prefix, controller and selected game. It is not a direct Xenia event/slot trace or qualification of other games, reconnects or future prefix initialization.

Only the diagnostic observer was stopped. Its temporary files were removed, no Wine-server stop was requested, and an independent postcheck verified the same original Xenia PID/start identity still alive, the controller still registered and no disposable capture directory remaining.

## Prefix initialization and Windows backend findings

[Wineboot initialization](https://github.com/ValveSoftware/wine/blob/b8fdff8e1f855b5276ec4ddca0f31b2792554322/programs/wineboot/wineboot.c#L1683-L1743) writes the update marker before INF installation completes and installs root devices after the INF stages. `--update` passes a forced-update flag, bypassing the normal timestamp-based skip. It reruns the `wine.inf` PreInstall, native DefaultInstall and applicable Wow64Install stages, then registers root PnP devices, including Winebus through `winebus.inf`, and updates user-profile, Windows-version and certificate state. A matching timestamp is not an initialization receipt.

The same [boot path](https://github.com/ValveSoftware/wine/blob/b8fdff8e1f855b5276ec4ddca0f31b2792554322/programs/wineboot/wineboot.c#L1971-L2012) can process pending operations and Windows startup/RunOnce entries. Forced update is a prefix mutation, not a read-only readiness check or a download of a newer Wine/Xenia package. The inspected implementation also logs some installation errors without propagating them into the final exit code; exit 0 alone is not a complete initialization postcondition. These source details remain an explanation from nearby Valve Wine, not an exact-source attestation of the packaged Kron4ek binary.

The runtime comparisons establish that the update restored missing Winebus-related state and Windows discovery, followed by operator-confirmed game input. They do not isolate one repaired registry value or explain when/how the original state became incomplete. The successful initialization command also included process-local `mscoree=`; a bare unconditional `wineboot --update` on every fresh installation has not been qualified.

[SetupAPI DLL registration](https://github.com/ValveSoftware/wine/blob/b8fdff8e1f855b5276ec4ddca0f31b2792554322/dlls/setupapi/install.c) runs before later registry installation. [mscoree registration](https://github.com/ValveSoftware/wine/blob/b8fdff8e1f855b5276ec4ddca0f31b2792554322/dlls/mscoree/mscoree_main.c) can launch the Mono installer and wait. The [empty DLL override syntax](https://github.com/ValveSoftware/wine/blob/b8fdff8e1f855b5276ec4ddca0f31b2792554322/loader/wine.man.in) explains why the process-local contrast skips that component. Disabling it globally could break managed applications and is not an accepted fix.

[Batocera's Wine patch](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/wine/wine-proton/001-fix-non-steam-controller-input.patch) installs Winebus policy, including its SDL preference. Policy values do not establish service registration, ROOT-device association, successful driver startup or controller publication.

[Services startup](https://github.com/ValveSoftware/wine/blob/b8fdff8e1f855b5276ec4ddca0f31b2792554322/programs/services/services.c#L393-L475) normally starts ROOT-associated services even with Start=3. [ROOT enumeration](https://github.com/ValveSoftware/wine/blob/b8fdff8e1f855b5276ec4ddca0f31b2792554322/dlls/setupapi/devinst.c#L2541-L2601) needs the usable class/service association. Do not change Start, synthesize nodes or equate SERVICE_RUNNING with an initialized native SDL backend. The [Winebus bus-thread log](https://github.com/ValveSoftware/wine/blob/b8fdff8e1f855b5276ec4ddca0f31b2792554322/dlls/winebus.sys/main.c#L995-L1011) even emits its started message after an initialization failure; retain the accompanying status.

[Wine process accounting](https://github.com/ValveSoftware/wine/blob/b8fdff8e1f855b5276ec4ddca0f31b2792554322/server/process.c#L606-L617) distinguishes ordinary applications from system processes. Services/winedevice presence alone is not a keepalive guarantee. Compare actual server PID/start-time identities rather than assuming a fixed idle timeout.

Windows SDL backend selection is another unresolved boundary. [AddXInputDevice](https://github.com/libsdl-org/SDL/blob/e11183ea6caa3ae4895f4bc54cad2bbb0e365417/src/joystick/windows/SDL_xinputjoystick.c#L165-L180) suppresses XInput devices while RawInput is enabled. [RawInput acceptance](https://github.com/libsdl-org/SDL/blob/e11183ea6caa3ae4895f4bc54cad2bbb0e365417/src/joystick/windows/SDL_rawinputjoystick.c#L858-L905) separately requires an appropriate HID interface and successful open. Thus zero SDL joysticks does not alone prove zero Windows devices. Present HID interfaces, RawInput attributes and neutral XInput capabilities would distinguish those cases better than more button presses.

## Explanations not established by the evidence

- Missing `gamecontrollerdb.txt` is an optional-database warning, not proof of failed subsystem setup. See [Xenia's loader and SDL setup](https://github.com/xenia-canary/xenia-canary/blob/f85f4c3ca/src/xenia/hid/sdl/sdl_input_driver.cc).
- A generated mapping's `platform:Linux` field alone is not rejected by the pinned SDL environment-hint loading path. [SDL mapping code](https://github.com/libsdl-org/SDL/blob/e11183ea6caa3ae4895f4bc54cad2bbb0e365417/src/joystick/SDL_gamecontroller.c) distinguishes that path from mapping-file filtering. GUID/backend compatibility still needs observation.
- A visible `/dev/input` filename is not current controller registration. During a later idle inspection, controller nodes existed without kernel registrations. After the operator woke the sleeping controller, both registrations returned. That explains that inspection's absence, not the earlier captured Start/zero-Windows-device discrepancy.
- Successful native SDL or a rendered Xenia title prompt is not Windows controller or guest-input acceptance.
- A successful standalone observer does not prove Xenia received controller-added events, opened its pad, assigned the expected guest slot or kept pumping events. Its [event/slot handling](https://github.com/xenia-canary/xenia-canary/blob/f85f4c3ca/src/xenia/hid/sdl/sdl_input_driver.cc#L432-L553) differs from the observer's polling.

## Separate supervisor crash investigation

Retained host journal records established `gow-input-transport: [Errno 24] Too many open files` as the immediate error in two terminated test sessions. An exact-old-image process-churn smoke demonstrated that the project supervisor retained exited children's pidfds until session teardown. The failed process's final descriptor table was unavailable, so pidfds were not proved to be its only exhausted descriptor type.

The [tracker fix](../../src/batocera_gow/runtime/input_transport.py) retires exited handles while preserving source-borrowed pins until revocation. A real-process regression and packaged 200-child smoke verified bounded ownership. The published/pulled stability-fix image used above includes that change. It is a project-owned resource-lifetime fix, not a stock Batocera patch or an established Xenia controller repair.

Virtual-controller hotplug failures were also retained during an earlier session. They remain observations, not a proved Wine cause. Keep session exhaustion, controller sleep/hotplug and Windows discovery as separate findings unless a controlled comparison connects them.

## Diagnostic assets and guest-tester research

The maintained [Windows SDL observer](../../tests/assets/windows-sdl-probe/probe.c), [builder](../../scripts/build-windows-sdl-probe.sh) and [opt-in checks](../../tests/integration/runtime/test_windows_sdl_probe.py) are separate diagnostics, not runtime image assets. Follow the [testing guide](../../tests/README.md#windows-sdl-controller-diagnostic) for their contract. Its virtual-pad self-test qualifies the observer's sampling, not Winebus or Moonlight forwarding.

Known observer limits include CMake/MinGW versus Xenia premake/SDK backend differences, no direct Windows PnP/RawInput/XInput capability snapshot, and a diagnostic metadata defect: it records `SDL_JOYSTICK_DIRECTINPUT`, while SDL consumes `SDL_DIRECTINPUT_ENABLED`. No evidence establishes that a disabling override was present. Correct that metadata before relying on it; do not infer backend availability from an unset hint or successful SDL_Init.

[GamePad-360-Tester release v3.0.1](https://github.com/Mrsuss60/GamePad-360-Tester/releases/tag/release-v3.0.1) is an Xbox XNA/.NET guest, not a Windows controller utility. It polls guest player one. Its [XNA project](https://github.com/Mrsuss60/GamePad-360-Tester/blob/release-v3.0.1/GamePad_36ster/GamePad_36ster/Gamepad36ster.csproj) and [Xenia's XNA issue](https://github.com/xenia-project/xenia/issues/529) establish compatibility risk, not the exact release's observed failure. The wrapped XEX/runtime package cannot be rejected solely using Xenia's bare-MZ check.

A networkless, disposable, app-UID compatibility attempt without a host controller failed to reach an observed guest boot within 40 seconds. Earlier setup attempts hit HOME ownership and X authentication errors; the corrected attempt retained Wine initialization output but no Xenia log. This was inconclusive host/Wine startup, not a proved XNA crash or controller test. All owned containers/X server/state were removed. Null graphics or an unproved headless mode cannot qualify the tester UI.

The tester's source license does not establish rights to redistribute its bundled Microsoft/XDK/XNA components. Do not vendor the release into Git or an image without component-level review. No permanent guest fixture was qualified. The Windows observer was chosen to isolate the host-side input layer, not as a passing substitute for the requested guest test.

## Repository prevention for new installations

The operator authorized a maintained Winebus readiness checker for new installations, not just persistence of beta's repaired prefix. The accepted policy initializes only absent prefixes and checks healthy existing ones without a forced update. Existing incomplete prefixes are preserved and refused. No specification, commit, publication or deployment was requested for this implementation.

The pinned [Xenia generator](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/core/batocera-configgen/configgen/configgen/generators/xenia/xeniaGenerator.py) creates the Xbox360 bottle directory, copies the emulator assets and invokes `install_wine_trick('vcrun2022')` during generation, before returning the final absolute Wine64 executable command. A final-executable PATH interceptor like DuckStation's would not intercept that absolute command and would also run too late to guard the generator's earlier Wine activity.

The stock [Wine helper](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/core/batocera-configgen/configgen/configgen/utils/wine.py) uses the Xbox360-specific persistent bottle and logs subprocess output without checking its return code before writing the winetricks done file. This is not proof of the historical failure, but neither that done file nor `.update-timestamp` is sufficient readiness evidence.

The [startup adapter](../../src/batocera_gow/runtime/runtime.py) now installs the Xbox360-only [partial catalog](../../build-assets/runtime/es_systems_gow_xenia.cfg) through the shared [safe catalog installer](../../src/batocera_gow/runtime/system_override.py). Modified destinations and conflicting user commands remain preserved/reported. The catalog invokes the [packaged launcher](../../build-assets/runtime/xenia_launcher.py), which runs the [readiness wrapper](../../src/batocera_gow/runtime/xenia_wrapper.py) as the app user before execing absolute stock `emulatorlauncher` with unchanged arguments and inherited environment. This is earlier than DuckStation's post-configgen executable wrapper.

First use is serialized with a prefix lock. Only a genuinely absent prefix receives stock `wineboot.exe --update`, with process-local Mono/menu-builder skips and the stock Wine library lookup. The guard waits for that new prefix's server to finish, then checks readable saved registry/driver files and live Winebus registration under normal DLL policy. Failed or aborted setup retains the prefix and an unfinished-setup file; later launches refuse automatic retry. There is no success marker.

For existing prefixes, readable registry/driver files and current numeric Wine update state must be established before starting a query. Nearby [Valve Wineboot source](https://github.com/ValveSoftware/wine/blob/b8fdff8e1f855b5276ec4ddca0f31b2792554322/programs/wineboot/wineboot.c) shows why: a stale marker can trigger an implicit INF update even through a registry query. This is source-backed admission logic, not exact source attestation of the packaged Kron4ek binary. Redirected Wine build/data paths are rejected rather than guessing their INF. Admitted prefixes still require live service type/image/start policy, root System class/GUID/hardware/service association, derived backing driver-class `InfPath=winebus.inf`, and a readable regular Winebus driver. No controller has to be connected or awake.

### Device-free implementation verification

Canonical runtime staging was copied into a disposable verification image on the fixed stock base `b332ca10adecf`. This was not a normal release build or a new whole-image preservation qualification. The successful verification image was `ced9ffda5f16`; full identities, staged input hashes and results remain private.

The networkless smoke used disposable userdata and no input devices, display or media. It performed normal root loader-cache setup, dropped to app UID/GID1000, and exercised:

- Absent-prefix initialization followed by repeated and cold-session readiness without a controller.
- Refusal of missing service type, broken root-service association, missing backing-class INF registration and an absent driver, without restoring the damaged inputs.
- Refusal of stale/missing update state without rewriting it, plus preservation of an existing incomplete directory and its sentinel.
- The packaged frontend command prefix through the real shim and guard to actual stock launcher help, including its configgen imports.

A second successful run began with actual stock SHARE population through `StateInitializer.run()`, rather than a manually prepared userdata tree. It installed the Xbox360 partial catalog automatically, established the normal userdata link and confirmed the prefix was absent before application-UID first use. The complete readiness/refusal/stock-help sequence then passed again. The existing `PackagedChecks` operation also passed on the same verification image, importing all packaged runtime modules, resolving stock dependencies, checking the new resources and proving owned-container cleanup.

The smoke caught two first-use issues before acceptance. Wineboot could return before saved registry files appeared; waiting for only the newly created prefix's server fixed that. The stock initialization wrote a CRLF timestamp, so admission now accepts numeric LF/CRLF forms rather than rejecting valid native output. The earlier text-mode layout observation normalized line endings and did not establish raw bytes. The initial stock-help attempt also omitted normal root loader-cache setup and could not import SDL; repeating with that existing startup prerequisite succeeded. These failed attempts remain distinct in private evidence.

The maintained process fixture now defers registry-file persistence until server completion and uses the observed CRLF bytes. Separately, all 82 mount-capable startup/runtime fixture checks passed under stock-aligned Python3.12.8 with current runtime source bound over the installed package, including repeated installation, user changes, exclusive publication and root/app race protection. These checks do not relabel the builder image as a new source build.

Final host acceptance passed all 2,169 tests with 11 skips under Python3.12.12. The stable run retained its successful-pytest coverage receipt, and the independent coverage checker accepted 80.98% application line coverage (10,147/12,530; required 80%). All configured pre-commit hooks passed, including strict typing and secret detection; the new files were checked explicitly as well. An earlier passing suite withheld its receipt because the testing guide changed during measurement; that run is not the coverage acceptance.

Owned smoke containers, temporary verification images, staging trees and throwaway programs were removed after evidence capture. The original protected base image remains available. Private logs, image/resource hashes, canonical staging inputs, cleanup results and final acceptance remain under the diagnostic directory identified above.

No Xenia game or physical input was exercised on the new guard route. The earlier operator-confirmed beta game used the separately repaired prefix and published stability image, not this implementation. The original failure, other games and reconnect behavior remain unqualified. A normal current-source build, publication and beta deployment remain separate actions.

## Next comparison and conclusion criteria

The actual-prefix initialization repair is complete with a retained verified backup. Discovery succeeds across two cold observers without the experimental Mono override, and the operator confirms input works through the normal frontend/stock-launcher game path. No further physical test is currently requested. Do not add per-launch initialization or a permanent wrapper solely to repeat this one-time repair.

To narrow the regression boundary, recover a known-working image and prefix identity if available, compare shared startup/environment changes across the DuckStation period, and keep any old-prefix/new-image comparison distinct from a fresh-prefix comparison. Do not change renderers, controller mappings or global DLL policy to make the experiment pass.

The current beta game path has operator-confirmed input recovery, while the concurrent observer supplies discovery-only telemetry. Keep these evidence sources distinct. Broader game coverage, reconnect behavior and the original initialization failure remain unqualified. Any further physical-input experiment must pause for explicit readiness. The fresh-prefix guard is accepted and implemented; automatic existing-prefix migration is not.

## Publication and private evidence

This file is the public, commit-ready account. It deliberately omits SSH destinations/key locations, profile home identities, private media names/paths, raw environments, full registry dumps and input reports. Update this record as experiments resolve questions rather than publishing raw logs or relying on chat history.

Generated evidence remains ignored under `output/diagnostics/`. The three-phase comparison's local evidence directory is `wine-lifetime-43ae292312974b75a8d29e0144553960`, containing private result, provenance, existing-prefix read-only comparison and post-experiment state. Raw logs are mode 0600 within a mode-0700 directory and are not required to read this summary. Successful and failed experiments remain distinguishable; missing or truncated observations are not retroactively accepted.

The isolated-copy evidence directory is `wine-prefix-copy-9dcce6981f2144a2baa2f5e6a00638b3`. It retains the failed setup and verified cleanup, initial copy/control comparison, repeated comparison with the copy-only initialization update, source/probe/isolation provenance and unchanged-original/post-cleanup checks. Raw logs and copied registry hashes remain private; copied userdata and disposable orchestration code were removed.

The authorized actual-prefix repair evidence is `xenia-prefix-repair-d754e68c3a7641c69f26043ba547a942`, containing the verified backup locator/digest, initialization and two cold-observer results, preservation checks, source/probe provenance and independent postchecks. It also retains the normal-launch observer capture and the operator's separate guest-input report. Raw records remain private. Disposable orchestration code was removed; the complete pre-repair prefix archive remains root-private on the server for rollback.

The implementation evidence directory is `xenia-readiness-b605a5f35f6b4390b2fef539e1bfd76c`. It retains failed and successful stock-Wine smoke results, layout/timestamp observations, staging provenance and local verification evidence. Its Wine prefixes and loader-cache changes belonged only to disposable local containers. No operator profile, Wolf configuration or registry tag changed.
