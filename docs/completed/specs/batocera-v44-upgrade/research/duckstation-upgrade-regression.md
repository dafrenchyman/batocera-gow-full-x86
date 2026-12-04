# Research: DuckStation upgrade regression

## Question

Does the v44 x86-64-v3 display and launcher stack still need the current DuckStation OpenGL Qt/X11 visual correction, and what evidence permits retaining or omitting it without losing the maintained OpenGL and Vulkan regression cases?

A conclusive answer requires the actual packaged stock launch route, selected Qt platform and active renderer, followed by rendered output and actual shortcut-exit acceptance. Package presence, source inspection, a created EGL context or Vulkan success cannot settle OpenGL acceptance. No v44 DuckStation execution occurred in this investigation.

## Context

The owner is the [v44 upgrade exploration](../explore.md). Its required order is v44-v3 first, rebuilt 43.1 regression second, then latest promotion only after both qualify. Both display paths must use the same runtime source. Existing 43.1 deployment and homes stay untouched; no stock patches are authorized.

The maintained behavior is described in [current application documentation](../../../../current/app.md#scoped-duckstation-opengl-correction), [completed ticket 05](../../wolf-integration/tickets/05-duckstation-regression.md) and its [startup investigation](../../wolf-integration/research/duckstation-startup-failure.md). The completed ticket establishes historical image-bound acceptance, not automatic acceptance of v44 or a rebuilt 43.1 image under new Wolf.

## Method

Read the current `duckstation_wrapper.py`, `duckstation_visual.py`, `duckstation_install.py` and `duckstation_backend.py` under `src/batocera_gow/runtime/`, plus `tests/integration/local/test_duckstation_wrapper.py`. Read the historical surface-failure, matching-window, corrected-Qt and final acceptance records, and the v44 [packaged-display](packaged-display.md), [Wayland integration](wayland-integration.md) and [official Wolf/LabWC](upstream-native-labwc.md) notes.

Inspected retained small stock source files and the existing v44 package listing without running stock code. Retrieved the immutable release DuckStation recipe and the release `python-src` directory listing. The old configgen generator URL at that release returns HTTP 404. No remote state was changed; no container, graphics experiment, test, build, formatter, large download or extraction was run.

## Evidence

### The prior correction repairs a specific window handoff

The historical [EGL config and Qt window trace](../../wolf-integration/research/duckstation-startup-failure.md#actual-egl-config-and-qt-window-trace) found valid selected EGLConfig ID4 with RGBA8 components and native visual `0x7d`. The real Qt window used visual `0x4d`, depth24, screen0. Fourteen context attempts returned handles, but both surface APIs returned `EGL_BAD_CONFIG`, `0x3005`. EGL depth-buffer size zero was not X11 pixel depth.

The same-provider matching-window control created an unmapped window with visual `0x7d`, depth32, screen0. Both surface APIs succeeded and released their resources. The [corrected Qt comparison](../../wolf-integration/research/duckstation-startup-failure.md#corrected-qt-visual-actual-surface-success), run `fba68044786647568349c2fbe28e5aa9`, then passed Qt's supported `-visual 0x7d` to the actual untouched DuckStation binary. Its real Qt window used that visual and its EXT surface succeeded. The unchanged comparison still used `0x4d` and failed. The stock shaderc/library path remained in place.

That is evidence for the visual correction at the observed surface boundary. It is not game-render proof: the diagnostic capture was black and the diagnostic child was deliberately terminated. The later maintained native cases, not this experiment, supplied shortcut acceptance. Neither numeric visual is reusable across X servers or screens.

The historical pinned source is DuckStation `v0.1-7294`, commit `3a08ad18406efc1ddc4927a59bea715961bb63fa`, with Qt 6.10.1 provenance. On that pin, Qt `xcb` gives DuckStation an X11 window and DuckStation explicitly creates EGL-X11, not GLX. Qt consumes `-visual` during QApplication construction before DuckStation parses its arguments. Source links and ordering are retained in the historical investigation.

### What the maintained adapter actually does

- [`duckstation_wrapper.py`](../../../../../src/batocera_gow/runtime/duckstation_wrapper.py) runs after stock launcher/configgen. A partial PSX command prefixes the dedicated wrapper directory in PATH; the wrapper then absolute-execs `/usr/bin/duckstation-qt`, preserving the stock process/exit chain. It reads final generated `/userdata/system/configs/duckstation/settings.ini`, not an earlier frontend preference. Settings must be a bounded regular nonsymlink file with an unambiguous renderer.
- Only exact `GPU/Renderer=OpenGL` invokes discovery and prepends `-visual <hex ID>`. Vulkan and other renderer strings pass through without EGL/X11 discovery or added arguments. It does not rewrite `LD_LIBRARY_PATH`, HUD settings or stock files. Discovery failure refuses the launch, with no uncorrected retry or renderer substitution.
- [`duckstation_visual.py`](../../../../../src/batocera_gow/runtime/duckstation_visual.py) opens a fresh authenticated Xlib connection and uses the current post-configgen environment. It reproduces the pinned EXT-X11 display gate and native-display fallback, ordered window-compatible RGBA8 config selection, first exact RGBA8 config or first driver config if no exact match, and pinned context-version order. Desktop 4.6 through 4.0, then 3.3 through 3.0 precede ES3.2/3.1/3.0 unless inherited `PREFER_GLES_CONTEXT=1` reverses the API groups. Context failure advances versions, not arbitrary configs. It reads the chosen config's `EGL_NATIVE_VISUAL_ID` and requires one positive TrueColor visual on Xlib's actual selected screen. It releases temporary contexts, EGL state and X connection and never caches an ID.
- [`duckstation_install.py`](../../../../../src/batocera_gow/runtime/duckstation_install.py) validates that the installed partial PSX command matches the packaged asset before direct native tests borrow its PATH prefix. A native pass cannot qualify a wrapper that ordinary frontend launch did not install. User-modified or conflicting commands remain preserved rather than replaced.
- [`duckstation_backend.py`](../../../../../src/batocera_gow/runtime/duckstation_backend.py) requires ordered device-attempt, matching OpenGL/OpenGLES context where applicable, and hardware-framebuffer records from the launch-owned bounded log. It rejects fallback, repeated device/context activation and incomplete or ambiguous transitions. A framebuffer resize is allowed. Preference, mapped library and device attempt are insufficient; actual rendered output remains a separate gate. These log literals are source-pinned and need comparison against the actual v44 package before reuse.

### Existing controls and historical acceptance

[`test_duckstation_wrapper.py`](../../../../../tests/integration/local/test_duckstation_wrapper.py) implements these local controls:

| Control                                                                                                                                                     | What it establishes                                                                                                                       | What it does not establish                                      |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| Owned partial override install, repeat no-op, unrelated catalog preservation, modified/full/backend/malformed/symlink conflicts, failed publication cleanup | Command ownership and conservative filesystem behavior                                                                                    | v44 frontend override syntax or execution                       |
| Real subprocess exec into a fixture consumer for OpenGL, Vulkan, Software and Automatic                                                                     | Parent/exec chain, preserved arguments/PATH/loader environment, OpenGL-only discovery and visual pair                                     | Stock DuckStation execution or real Qt parsing                  |
| Missing/duplicate renderer and discovery refusal                                                                                                            | No uncorrected launch or backend fallback                                                                                                 | A working GPU/display                                           |
| Controlled ordered EGL responses                                                                                                                            | Exact RGBA8 preference, driver-first fallback, version and GLES preference, wrong-screen/exhaustion refusal                               | Live v44 EGL selection                                          |
| Ordered backend-record cases                                                                                                                                | OpenGL/OpenGLES/Vulkan activation classification; reject preference-only, wrong ordering, fallback, recreation and relevant partial tails | Genuine rendered frames or authenticated application statements |
| Exact installed-command validation                                                                                                                          | Reject missing, altered, symlinked and conflicting install rather than silently injecting the wrapper in tests                            | v44 launcher compatibility                                      |

The historical record also retains authenticated two-screen live-selector controls. Their selector proof is not emulator rendering proof. No controls were rerun here.

[Ticket 05's final criteria](../../wolf-integration/tickets/05-duckstation-regression.md#acceptance-criteria) and [current full baseline](../../../../current/app.md#full-native-baseline-and-exact-input-replay) record separate OpenGL and Vulkan native passes on immutable image `sha256:109c14e2c097e3b53d8feef6afb65dfddae09c2e3cb3b7f5f3ce4423a7c76e9c`. The maintained regression seeds supported `psx.bezel=none` only in disposable PSX state. It does not disable the operator's HUD globally. Historical maintained invocations also stopped forcing the failing producer `format=NV12`.

These are rendered-launch/native-consumption/Guide+Start/launcher-zero/cleanup results, not general gameplay, audio, all BIOS/disc compatibility, physical-controller, received-client-cadence or all HUD/bezel configuration acceptance.

### What actual v44 evidence changes

The immutable [release recipe](https://github.com/batocera-linux/batocera.linux/blob/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/emulators/duckstation/duckstation.mk) still pins `v0.1-7294` from `duckstation/old-releases`, enables the Qt frontend, conditionally enables Wayland with `qt6wayland`, conditionally enables X11 with `BR2_PACKAGE_XORG7`, and conditionally enables Vulkan. It still removes the installed controller database. The unchanged emulator pin is not evidence for an upstream visual fix, and the conditional source alone does not prove the actual binary's compiled backends.

Packaged-image inspection identified `/usr/bin/duckstation-qt`, 7,722,632 bytes, and Qt Core, Gui and Wayland client filenames at `6.11.1`. These are inventory observations, not loaded-object measurements. [Packaged-display](packaged-display.md) also establishes Xwayland24.1.13, LabWC0.20.2, wlroots0.20.2 and Python3.14.5. A stock decoration rule names `duckstation-qt`; it does not prove native Wayland or renderer support.

The inspected retained stock source subset contains the actual new `batocera_launch` lifecycle and device modules but no DuckStation-specific emulator module. The old release configgen [generator URL](https://raw.githubusercontent.com/batocera-linux/batocera.linux/1d988bbdedc1d99609891b666badcd5bf18c6e64/package/batocera/core/batocera-configgen/configgen/configgen/generators/duckstation/duckstationGenerator.py) returns 404; the [release Python directory listing](https://github.com/batocera-linux/batocera.linux/tree/1d988bbdedc1d99609891b666badcd5bf18c6e64/python-src) instead shows the new launcher package organization. This does not prove DuckStation is absent. It means this inspection has not established its actual v44 command, settings generation, hook, environment, hotkey context or wrapper interception seam. No additional extraction was performed.

That older source subset is not the complete current workspace inventory. The later retained ticket03 capture below contains the actual v44 DuckStation plugin, and the maintained `StockContract`, catalog and probe now select release-aware source/interpreter/launcher contracts. The installed PSX override and several DuckStation-specific visual/readiness gates still need adaptation. Case discovery and source inspection remain distinct from actual v44 execution.

[Official Wolf/LabWC research](upstream-native-labwc.md) establishes actual stock native and X11 application diagnostics plus ES, RetroArch and MrBoom results on the new official Wolf. It contains no DuckStation pass. Its accepted stock-dispatched gameStop same-device metadata CHANGE compatibility hook is relevant to launcher completion, not evidence that DuckStation selects the same hotkey context or autonomously exits. Successful rendering in another application cannot settle Qt/EGLConfig compatibility.

### Later retained plugin inspection

Read-only prerequisite inspection during ticket05 verification obtained the actual v44 DuckStation plugin. It established the selection rule below, not fresh installed-image or runtime acceptance.

`Duckstation.configure`, lines560–580, writes settings before returning the bare
`duckstation-qt -batch -nogui -- <rom>` command. It explicitly requests `wayland`
when `WAYLAND_DISPLAY` exists for the nonlegacy core; legacy or absent Wayland
requests `xcb`. It sets `SDL_JOYSTICK_HIDAPI=0` and, for nonlegacy,
`LD_LIBRARY_PATH=/usr/stenzek-shaderc/lib:/usr/lib`. This settles the stock selection
rule, not actual Qt activation, renderer success or input/exit acceptance.

Current correction-policy seams are `duckstation_wrapper.launch`, probe command
and renderer validation, and the host's independent renderer reducer. They still
require an X11 visual for OpenGL. The installed PSX override/validator also still
requires the old launcher. Standalone readiness remains X11-specific. Ticket06
must align these boundaries with actual stock platform evidence without forcing
xcb or weakening generic43.1. No product change or native experiment ran here.

An equivalent X11 OpenGL comparison needs one explicit private media replay from
the outset: `NativeSession._retain_psx_selection` only retains automatic selection
after a passing case. A failed uncorrected arm must not permit another disc for
the corrected arm. Existing selection records and changed-companion refusal
provide the reuse seam. No private media availability is established here.

### Ticket06 installed-image observation: 2026-11-28

The fresh networkless inspection of normal image
`sha256:34b363ae0b56723ebf04624b750bd536e4f30d28ebaec8b4bfcd0899bb1d90ec`
(build `08ced15e2bf84d14af97310bfeef3d32`) confirms the retained plugin bytes and
selection rule above. The actual native Qt platform filename is
`/usr/lib/qt6/plugins/platforms/libqwayland.so`. This is available-package evidence,
not an assertion that DuckStation has loaded it. See the owner-only
inspection and local-control artifacts.

The maintained wrapper now omits X11 visual discovery only when the generated
Qt platform explicitly equals `wayland`. The generic43.1/xcb correction is
unchanged. A real subprocess control demonstrates the old implementation's
failure at this boundary and the updated exec path's preservation of arguments.
The44 command asset uses the installed stock `/usr/bin/batocera-launch`; the
direct probe requires the same installed command. Native readiness additionally
requires the actual process's Wayland environment/platform mapping and a single
active DuckStation toplevel. Stock callback eligibility now recognizes only the
exact PSX/DuckStation route alongside existing MrBoom, and independently pins
the actual `duckstation-qt -batch -nogui -- <selected-media>` process before exit.
These changes are local-tested mechanics, not demonstrated hook applicability.

One private read-only media selection passes stock catalog admission and actual
stock `chdman verify`. Firmware name/size/ROM-marker checks narrow candidates but
do not demonstrate BIOS recognition or guest boot. OpenGL and Vulkan rendered
launch, active backend, controller consumption, ordinary Guide+Start, original
process/window disappearance, launcher0 and independent cleanup remain unproved.
Do not mark either renderer qualified from these inspections or local tests.

Subsequent pre-guest admission compares actual operator-supplied read-only
firmware with the pinned emulator's own
[BIOS recognition table](https://raw.githubusercontent.com/duckstation/old-releases/v0.1-7294/src/core/bios.cpp).
Four candidates match recognized entries and cover NTSC-J/NTSC-U/PAL; private
records retain filesystem identities. No firmware or private names appear in
public summaries. Actual BIOS selection/guest boot remains a runtime gate.

The first maintained-runner experiment uses34b with exact allowlisted owned
read-only module/command-asset overlays, explicitly experimental and ineligible
for qualification. Its diagnostic-only adapter retains the complete actual
mount inventory, verifies the overlays, and leaves the remaining normal
mount/runtime/backend/input/exit/cleanup checks unchanged. No source-overlay
feature is added to the product runner. Complete protection archives stream to
storage and compare without loading the protected collections into memory.

The first native-session attempt refuses package permission/ownership admission
before emulator execution: the diagnostic archive's implicit directories were
root0700 and copied files retained host ownership. Normalize only the owned
overlay to root-owned0755 directories/0644 files; do not weaken installed-package
guards. Both cleanup barriers pass. Complete streamed comparison finds all
1,659,128,125 protected content bytes unchanged across122,479 files, with one
unrelated live Steam-profile JSON's mtime changed. Every Docker/API/session/Pulse
group is byte-identical. The strict overall protection result remains false,
not silently green; unrelated sessions remain running. The corrected same-disc
retry is a package-admission repair, not an emulator/platform workaround.

The next retry passes package admission and both cleanup barriers, but fails
before stock launcher creation with `FileNotFoundError`; complete protection
comparison is true for all groups. Networkless installed-image inspection then
finds the diagnostic import-target error: packaged modules live at
`/opt/gow-full-x86/batocera_gow`, not `/opt/gow-full-x86/src`. The first experiments
therefore did not execute the intended Python overlay and cannot test the new
native Qt mechanics. Correct the exact diagnostic mount, not the product
admission policy. With the real package destination, disposable networkless
inspection confirms the actual installed initializer installs the44 PSX command
from the44 asset successfully. No guest/rendering claim follows.

At the previous worker handoff, the next action was corrected OpenGL
experimental trial4 on the unchanged pinned media, followed by independent
Vulkan only after understanding the first real GPU result. Both final normal
baked/no-bind proofs remain outstanding. The timestamp-only protected-file
change in trial2 does not establish which process wrote it; trial3's full
unchanged result does not retrospectively turn trial2 green.

### Later game-frame observation: 2026-11-28 05:37 UTC

Trial4's actual native Qt Wayland path reaches desktop OpenGL and the ordinary
stock Guide+Start exit, launcher0 and independent root callback. Its original
host result remains failed because of a raw-versus-sanitized receipt comparison,
now corrected at the host boundary. Its reviewed capture is the BIOS splash,
not a selected-game title.

An experimental-only20second continuously observed pre-chord interval does not
complete within the unchanged40second startup budget. Trial6's bounded readiness
transition record shows the original process, active window, backend and input
route remain observed while nonblank-content readiness drops during intro fades.
Its native failure capture visibly shows the selected guest's publisher logo
at approximately40seconds. This is actual guest rendering, not successful
shortcut exit on that failed attempt. The default maintained2second observation
and15second exit budget are unchanged. A failed trial's forced cleanup never
counts as exit acceptance.

Trial6 retains a strict failed protection result. Complete comparison covers all
122,479 files and1,659,128,125 content bytes with no content difference; one
mtime differs. The writer is unknown. All other Docker/API/session/audio groups
compare equal. This does not become a protected-state pass.

The bounded source question is whether a stock-supported test-state setting can
avoid mistaking BIOS animation for guest output without changing the media,
renderer or exit contract. The actual44 plugin writes `BIOS/PatchFastBoot` from
`duckstation_PatchFastBoot`. Pinned
[System boot-mode selection](https://github.com/duckstation/old-releases/blob/v0.1-7294/src/core/system.cpp#L2406-L2433)
requires a PS1 disc and recognized patch-compatible firmware. Its
[intrinsic fast-boot implementation](https://github.com/duckstation/old-releases/blob/v0.1-7294/src/core/bios.cpp#L245-L256)
skips the BIOS intro in emulator memory. It does not modify the supplied
read-only firmware. The pinned boot/selection messages run before emulated BIOS
execution, so those messages alone are not a guest-ready predicate.

The supported disposable-state experiment subsequently runs with the same
pinned CHD and admitted firmware view, ordinary2second continuous observation
and unchanged40/15second startup/exit bounds. The actual frames, not elapsed
time or the fast-boot preference alone, establish selected guest output.

### Supported fixture result: 2026-11-28 05:46 UTC

GL7 and independent Vulkan1 each retain an original frame of the selected
guest's loading screen. This is neither BIOS animation nor a claim of title
screen or gameplay. Actual generated `BIOS/PatchFastBoot=true` is recorded in
both. Each passes actual Qt Wayland, active requested renderer, observed suite
pad consumption, ordinary stock Guide+Start press/release/neutral, original
process/window exit, launcher0, independent root callback and both owned
cleanup barriers. No xcb forcing, alternate renderer, GL discovery on Vulkan,
external-kill exit credit or expanded startup/exit budget was used.

GL7's complete protection comparison passes. Vulkan1 retains a failed outer
protection result:122,479 files and1,659,128,125 content bytes compare identical,
but one mtime differs; the writer is unknown. Other complete resource groups
and selected image/TAR preservation compare equal. This result was not retried
to erase the failure. These source/asset overlays remain experimental and
qualification-ineligible.

The smallest maintained adaptation uses the existing owned fixture to seed
fastboot only for v44 and requires the actual generated boolean in both the
runtime probe and host reducer. It changes neither ordinary user defaults nor
the43.1 fixture. Native failed-case capture now selects the existing compositor
capture seam rather than X11-only capture. Causal refusal/capture regressions
and the related cleanup/raw-receipt controls pass62 focused cases; shared final
gates are coordinator-owned.

The reviewed OpenGL and Vulkan frames both show the selected guest loading screen. Private media and firmware identities are omitted. Shared native resources were released for ticket07 before a combined normal build. At this checkpoint, baked/no-source-bind GL/Vulkan proof and integrated acceptance remained outstanding; ticket06 stayed In progress.

## Findings

The inspected44 stock path selects native Qt Wayland. Scoped experimental OpenGL and Vulkan now render selected guest output and complete the original stock exit path without an X11 visual correction. This does not demonstrate that v44 repaired the historical X11 defect, nor does it qualify a normal rebuilt image. The unchanged DuckStation recipe pin weighs against claiming an emulator-version fix; actual Qt/display/launcher changes require path-specific treatment.

Two cases need different treatment:

1. If actual stock v44 launches DuckStation through Qt `xcb` on stock Xwayland, the visual handoff still exists. Compare the actual binary, Qt parser, config/version-selection policy, generated environment and wrapper seam before retaining the live selector. LabWC's presence does not itself make an X11 window EGLConfig-compatible.
2. If actual stock v44 launches native Qt Wayland, X11 visuals and Qt's XCB `-visual` correction do not describe that route. Qualify native OpenGL and Vulkan without forcing xcb merely to preserve the old workaround. Retain X11-specific behavior only for the display path that actually uses it. A move to Wayland is not proof that its EGL surface, stock input or launcher teardown works.

One shared runtime source can select the evidenced stock launch/display contract. It must not apply an OpenGL-only X11 correction blindly to every v44 OpenGL launch or discard rebuilt43.1 coverage because v44 uses another platform.

## Dead Ends / Failures

The historical [startup investigation](../../wolf-integration/research/duckstation-startup-failure.md) retains these distinctions to prevent repeating exhausted recipes:

- Missing app NVIDIA GBM selectors were causally demonstrated and corrected, but actual DuckStation still failed. The shared GBM correction is not the Qt visual fix.
- Mixed stock/injected provider observations and injected GLX preload did not complete DuckStation acceptance. Qt xcb does not make DuckStation's explicit EGL-X11 renderer use GLX. Do not propose `__GLX_VENDOR_LIBRARY_NAME` or Qt GL integration as a proven EGL visual repair.
- Acquisition-only direct/GLAD/X11 controls acquired displays but never exercised the real Qt window surface. `EGL_PLATFORM=x11` was not justified as a correction.
- Direct OpenGL A/B with normal versus stock library paths aborted early in both arms. Post-configgen injected-library restoration also failed before output. These failed at different boundaries from the manual EGL_BAD_CONFIG failure and do not exclude every provider interaction, but they do reject claiming library-path restoration alone fixed the maintained route.
- Dev logging, scoped HUD0 and GLES-first were exhausted diagnostics, not successful fixes. HUD0 advanced to surface failure; GLES-first exhausted all fourteen versions with EGL_BAD_CONFIG. `PREFER_GLES_CONTEXT=1` changes preference, not guaranteed API selection.
- `EGL_BAD_CONFIG` alone did not prove the visual mismatch. Actual-call tracing, same-provider matching-window control and corrected real Qt window supplied that evidence. No consumer for `QT_XCB_DEFAULT_VISUAL_ID` was identified in the pinned sources; `QT_XCB_GL_INTEGRATION` is not a numeric visual selector. Hardcoding `0x7d`, choosing arbitrary depth32 or caching a visual is unsafe.
- Diagnostic wrapper identity races and altered argv failed maintained stock-process guards. Keep those guards; do not disguise a diagnostic child as native shortcut acceptance.
- The original missing `LANG`/`LC_ALL` and unwritable generated controller database were separate launch prerequisites. Their earlier fixes did not prove rendering. Recheck the actual v44 stock writer and locale contract rather than copying obsolete paths.
- Historical default-bezel MangoHUD insertion and forced producer NV12 affected fixture/invocation behavior. Preserve the supported bezel-none baseline and actual selected producer contract; do not silently suppress every HUD/renderer failure or rewrite user settings.

## Reusable Artifacts

Reuse the current runtime modules and local controls linked above. The durable findings are the X11 visual mismatch, v44 native-Wayland selection rule and loading-screen/stock-exit observations in this record. Private media, firmware and raw settings are not distributable fixtures. Packaging and launcher inspection do not qualify DuckStation rendering.

## Decision Impact

The future spec should require the following comparison and acceptance, not silently choose Vulkan or remove the correction on a package-version assumption.

### Comparison before retaining or omitting the correction

1. Bind the actual v44 package/image/source identity and inspect its DuckStation launcher plugin, executable argv, generated renderer/settings path, environment, Qt platform, context/config policy, Qt `-visual` support if xcb, actual hotkey context and final launcher lifecycle. Adapt existing validation to those stock contracts without editing stock files or bypassing normal launch. Record relevant actual executable/Qt/provider hashes and the driver/render-node identity.
2. In separately owned disposable state, compare uncorrected stock OpenGL against the scoped correction only where the actual route is X11. Keep immutable image, shared runtime source, supported media/BIOS, stock generated settings, renderer request, driver injection, display session, supported bezel-none baseline, input route and producer caps equivalent. Let only visual correction differ. Record final generated renderer, actual Qt platform, live window visual/screen, selected EGLConfig native visual and surface outcome where needed. Do not export private paths/settings or hardcode historical IDs. Each arm needs its own cleanup and retained result.
3. If uncorrected stock OpenGL passes the full contract on the intended display path, omission is supported for that qualified path, not proof of a universal upstream fix. If only the corrected arm passes, retain a source-revalidated live X11 selector for that path. If both fail or either route lacks trustworthy renderer/output evidence, the decision remains unresolved. An incompatible selector or a native-Wayland route is not permission to force Vulkan.
4. Independently qualify Vulkan on the same immutable image and supported selection with no OpenGL discovery, no added XCB visual pair and no renderer substitution. Check original arguments/environment and genuine active Vulkan hardware rendering. Then run the rebuilt43.1 OpenGL and Vulkan cases using the same runtime source before latest promotion. Existing deployed43.1 homes are not test state.

### Required runtime acceptance for each renderer and release

- Ordinary frontend stock launch and direct maintained regression must agree on the installed command contract. Preserve conflicting/modified user PSX commands and unsafe-path refusal. Never make the test secretly inject a wrapper absent from frontend startup. If the correction becomes unnecessary, remove only identifiable app-owned obsolete override state through an explicit migration, leaving user edits intact.
- Use authorized read-only supported PS1 media with multi-file relationships and operator-supplied BIOS. No firmware acquisition, custom ROM, production home or media export. Missing compatible media remains an explicit skip, not an emulator pass; eligible missing BIOS or failed launch remains nonpassing and cannot satisfy a required qualification.
- Record generated OpenGL or Vulkan and actual active hardware backend. If OpenGL negotiates OpenGLES under the existing preference contract, report that mode honestly rather than calling it desktop GL. Reject software fallback, backend substitution and ambiguous/recreated device evidence. Revalidate log protocols against stock v44 rather than relaxing the reducer to accept a preference line.
- Require pinned live stock emulator identity, selected-disc/render-window readiness, actual rendered output and a live/no-exit barrier before input. Then require actual native Guide+Start press/release through the intended stock semantic path, neutral/released input, the same emulator's termination and stock launcher completion with code zero within finite deadlines. A semantic `hotkeygen --send exit` diagnostic alone does not prove the suite's Guide+Start route. No forced emulator/launcher kill counts as shortcut success.
- If the accepted stock gameStop compatibility hook is required for launcher zero, bind its actual stock dispatch, correct emulator/hotkey/default-context transition and unchanged same-device CHANGE behavior for this case. Preserve its evidence separately from game exit. Do not claim autonomous stock teardown or replace it with device retirement/service cycling.
- Retain owner-only pre-exit and failure captures, sanitized backend/process/input evidence, immutable identities, stock-preservation checks and both native and host owned-resource absence/cleanup. Evidence-transfer or cleanup failure remains nonpassing even after emulator exit. No natural-exit classification, post-exit frontend image, physical gameplay, audio or client cadence is inferred from this narrowed contract.

The local controls should be carried forward and adapted to actual stock contracts. The main implementation owner should run the configured local DuckStation wrapper suite, applicable owned-X11/live selector controls and maintained renderer-specific native cases only after authorized implementation and experiment prerequisites exist. This research ran none of them.

## Follow-up questions

- What actual packaged v44 DuckStation launch plugin, settings/command contract and Qt platform does each intended display path use? The retained subset and release recipe do not settle that.
- Does uncorrected v44 OpenGL pass the complete renderer/output/Guide+Start/launcher-zero/cleanup comparison, and if not, does a policy-revalidated X11 visual correction pass? Neither outcome has been observed.
- Does the v44 DuckStation launcher require the accepted stock gameStop same-device CHANGE hook, and does its real Guide+Start route reset context and finish zero without retiring input?
- Do both rebuilt43.1 renderer cases still pass under the shared runtime source and official new Wolf after v44 qualifies? Historical image acceptance cannot answer this.
