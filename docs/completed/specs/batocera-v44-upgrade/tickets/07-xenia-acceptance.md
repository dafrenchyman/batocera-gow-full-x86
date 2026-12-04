# 07: Xenia compatibility and native acceptance

**Status:** Done

## Parent

[Batocera v44-v3 upgrade with shared runtime and release tags](../spec.md)

## What to build

Investigate, integrate and demonstrate the actual selected stock v44 Xbox360/Xenia backend, including a complete maintained native case and Windows observer integration. This ticket is mandatory. Evidence may change a particular workaround's disposition, but does not make the investigation, compatible integration or native acceptance optional. Use the [Xenia audit](../research/xenia-upgrade-regression.md), [xenia_wrapper.py](../../../../../src/batocera_gow/runtime/xenia_wrapper.py), existing partial Xbox360 ES catalog, `system_override.py`, local wrapper/catalog tests and `tests/integration/runtime/test_windows_sdl_probe.py`. Extend ticket03's runner, media catalog, probe/lifecycle, host matrix/preparation and reducers rather than create a second runner or count Xbox/xemu as Xbox360.

Inspect the actual selected stock backend, launcher generation, executable/Wine layout, initialization and input/exit context. V44 lacks both the old `/usr/bin/emulatorlauncher` and `/usr/wine/wine-proton/bin/wine64`; its inventory includes `batocera-launch`, Wine `bin/wine`, `wineserver` and `wine.inf`. Select and execute the real route, not merely rename a constant or prove files exist. Keep the Winebus guard early enough to precede stock generation that can invoke Wine. Preserve stock backend/controller generation and original frontend arguments, partial-catalog ownership and modified/conflicting user commands.

Use real selected stock Wine under the actual app UID, supplementary groups, inherited graphics environment and normal loader initialization. Preserve fresh-prefix initialization, live registry readiness and registry-flush handling, LF/CRLF timestamp parsing, healthy warm and cold-prefix admission and broken/stale/incomplete/incompatible existing-prefix refusal without repair, reset or deletion. A marker or root-shell success is not readiness. Failure cleanup stops only this invocation's children, never global wineserver termination. Revalidate injected NVIDIA dependency/CUDA lookup and shared child/pidfd lifetime fixes, retaining43.1 behavior in the same runtime source.

Integrate the opted-in Windows SDL observer and correct known metadata assumptions before reducers trust them. Preserve device-free virtual and empty-controller controls and actual Winebus discovery/transitions. Distinguish Linux pad state, Windows discovery, sampled press/axis/release transitions and actual selected guest response. Recognition/exit0 alone, virtual observer input or a successful build of the diagnostic does not establish Xenia guest input. Do not add an unlicensed guest tester or distribute private content/firmware/registry dumps.

Implement and register the complete selected-content native Xenia case through the installed runner. Bind exact source/runtime/image/stock/backend/media identities, original process and window, real guest rendering, controller consumption/guest response, stock Guide+Start press/release and neutral input, original emulator/window exit, launcher0 and both independent cleanup barriers. Prove cold-session relaunch in the same healthy owned initialized prefix, with warm and fresh initialization observations retained separately. Establish ticket05 hook applicability for this actual stock launch route, not by assuming MrBoom's lifecycle. One selected backend does not qualify every Canary/Edge variant.

Required inputs are ticket05's actual packaged input/launcher path, ticket03 preparation and exact candidate evidence, licensed eligible selected Xbox360 content and applicable firmware, read-only media access, actual GPU/driver/producer resources and separately authorized native/input/Windows-observer execution. Do not pretend these inputs exist. Missing media or inaccessible native evidence remains blocked/skipped-no-media and cannot satisfy acceptance. Never use production Wine prefixes as disposable state. Preserve production43.1 homes, unrelated sessions and protected recovery inputs; serialize shared native ownership and stop on real collision or infrastructure failure without an idle-only requirement or implicit restart permission.

Extend behavioral wrapper/catalog/observer/probe/matrix tests, real-Wine packaged fresh/warm/cold/refusal smoke, actual selected-guest native demonstration, docs and existing gates. Finish all source/test/asset changes before ticket09's final packaged qualification. These demonstrations are not final-image qualification or rebuilt43.1 acceptance; later affected changes require rebuild/requalification. Follow the parent's authorized development simplification: build IDs and intrinsic Docker identities, no custom project hashes or source-freeze gate.

## Acceptance criteria

- [x] Actual selected v44 Wine/backend/launcher paths execute under the real app identity before stock generation, preserving stock choice/arguments, complete stock bytes/metadata and modified/conflicting catalogs. Generic43.1's required route remains supported by shared source.
- [x] Real-Wine fresh, warm and cold-prefix checks verify readiness, registry flush and LF/CRLF handling. Broken, stale, incomplete or incompatible existing state refuses without repair/deletion; markers, root-only success or global wineserver cleanup cannot satisfy the contract.
- [x] Actual UID/groups/loader, NVIDIA dependency/CUDA lookup and child/pidfd lifetime behavior are exercised with applicable regression/refusal controls and bounded invocation-owned cleanup.
- [x] Windows observer metadata assumptions are corrected and tested; device-free virtual/empty controls and actual discovery/press-axis-release observations are distinguished from Linux state and real Xenia guest response. No unlicensed guest tester or private fixture is introduced.
- [x] A complete maintained selected-backend case is registered through the existing runner and reducers, proving licensed selected guest rendering and controller response, stock exit with neutral input, original process/window disappearance, launcher0, cold-session relaunch in the same owned healthy prefix and both independent cleanup barriers.
- [x] Hook applicability and completion are established on the actual route. Missing required media/case/receipt, observer failure, renderer failure, failed cleanup/health or inaccessible native evidence cannot become a green case or be substituted by xemu/another backend. A proven hook-inapplicable route records that disposition rather than inventing a callback requirement.
- [x] Behavioral tests, actual-Wine packaged smoke, scoped native evidence, documentation and existing gates are recorded against exact inputs with honest limits. No production prefix/home, unrelated session or protected recovery state is altered; final qualification and physical Moonlight sign-off remain separate.

## Blocked by

- [05: Stock input, launcher completion and permanent MrBoom coverage](05-stock-input-mrboom.md)

Require its usable normal packaged input/launcher path and ticket03's runner. Exact image/evidence, licensed selected content/firmware and native/input/observer authorization remain independently required inputs, not implied by predecessor completion.

## Progress

### Delivered behavior

- Real v44 uses `batocera-launch` and stock Wine `bin/wine`, not removed emulatorlauncher/wine64 frontend paths. Edge retains native default and bypasses Wine; only selected `xenia`/`xenia-canary` commands receive the early guard. Modified catalog bytes/inode/mtime and user subtrees remain preserved and conflicting launches refuse.
- Normal baked stock Python3.14.5/Wine smoke passed after loader initialization under application UID/GID1000, zero effective capabilities and NoNewPrivs. Fresh initialization, flushed registry, live warm readiness, independently empty process boundary, cold readiness and LF/CRLF timestamps passed.
- Deliberately stale/malformed/missing timestamps, absent Winebus driver, broken service association and incomplete state refused without guard repair, prefix reset/deletion or global wineserver termination.
- Selected Wine Canary uses the existing runner and stock generated environment. Actual64-bit PE actors use `lib/wine/x86_64-unix/wine64-preloader` and may reparent to owned PID1. Admission retains exact executable/PE/ROM/account/prefix/epoch and immutable pidfd authority.
- Final ordinary baked `xbox360-smoke` exited0 in127.34seconds without source binds, subclass, diagnostic registration or fallback. Fresh and independent cold actors used the same owned prefix inode with live warm and cold-after-exit observations.
- Native actors retained supplementary groups26/303/1000, zero capabilities and NoNewPrivs, mapping injected570.195.03 Vulkan/CUDA and six dependencies despite stock library-path replacement.
- Both real Windows observers discovered one pad and sampled raw/mapped neutral, A-button plus left-X−24000, then release. Mapped neutral axes were zero; raw triggers correctly remained−32768. Windows samples are distinct from guest-response proof.
- All six original captures were reviewed. Fresh/cold START prompts changed to Sign In/Slot0/Create Profile menus after Start, then prompts appeared before exit. This establishes selected-title menu response, not correct artwork,3D gameplay or in-game axis response.
- Both original actors/windows disappeared after ordinary Guide+Start without forced teardown. Stock launchers returned0; independent raw gameStop receipts matched app receipts and proved neutral same-final input, root completion and default reset. Both cleanup barriers and Wolf/Pulse health passed.

### Verification and retained lessons

- Corrected observer metadata uses SDL's actual DirectInput hint. Device-free virtual/empty controls passed separately. A no-video observer initially recognized the pad but saw no transitions because it lacked its own RawInput queue pump. Bounded own-thread dispatch produced actual samples without changing guest focus/backend policy.
- Copied process-local `WINESERVERSOCKET` caused `Bad server socket 3`; removing only that token allowed stock reconnection. First-use browser dismissal stayed an exact-dialog operation, never controller input or guest readiness.
- Shared production discovery initially handled only direct RetroArch children. It now authenticates actual selected standalone/Wine actors; diagnostic `stock-pin` and callers were removed. Departed candidates can be skipped, but malformed live reads, ambiguity, wrong identity and stale/reused actors remain fatal.
- Diagnostic discovery initially pinned a Wine frontend before final exec. The repair keeps exact argv filtering then waits for the full selected-process predicate within the original bound. Unrelated inaccessible executables are ignored before selection; matching permission failures refuse. Bounded private resamples are not authentication.
- Earlier black-frame/startup/observer failures remain failed. One container ended during stock winetricks without causal stderr; later console retention cannot recover that cause. Final console retains a late parent-display ConnectionResetError despite application exit0 and passing cleanup.
- Final exact-owner events retained create/start/die/destroy through automatic removal, exit0 and no OOM. Bounded protection/resource/configuration/API/Pulse comparisons passed with local artifacts unchanged. Earlier unchanged-content cache-mtime deltas remain false and unattributed.
- Applicable shared verification recorded3,767 passes, one CAP_SETPCAP skip and80.27% independently audited application-line coverage, zero exclusions, plus stable hooks/types. Supported review publication and independent consumption produced complete acceptance/evidence/cleanup without changing the raw pre-review report.

Coordinator accepted all seven original criteria. Preservation is sampled, not a comprehensive home/recovery metadata audit. No production-prefix repair, unrelated-session termination, service restart or global cleanup manufactured success. Selected Canary coverage does not qualify all Edge/Canary variants; final-image matrix, rebuilt43.1 and physical Moonlight acceptance remain separate.
