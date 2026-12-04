# 06: DuckStation compatibility and renderer qualification

**Status:** Done

## Parent

[Batocera v44-v3 upgrade with shared runtime and release tags](../spec.md)

## What to build

Investigate, integrate and demonstrate the actual selected v44 DuckStation OpenGL and Vulkan paths under normal packaged startup. This is mandatory work. Whether a scoped visual correction is retained or omitted on a qualified path is an internal evidence-based disposition, not a condition making the whole ticket optional. Use the [DuckStation audit](../research/duckstation-upgrade-regression.md) and existing [duckstation_wrapper.py](../../../../../src/batocera_gow/runtime/duckstation_wrapper.py), `duckstation_visual.py`, `duckstation_install.py`, `duckstation_backend.py`, scoped PSX command asset and `tests/integration/local/test_duckstation_wrapper.py`. Integrate through ticket03's runner and ticket05's normal input/lifecycle path, not a second runner.

Bind the exact candidate build and Docker image, verified stock selection, selected package and executable/Qt/provider identities from actual loaded paths, stock launcher plugin, generated settings, final argv, actual Qt platform, renderer protocol, GPU/render node and driver. Use the parent's authorized development simplification, not custom project hashes. The release recipe's retained emulator pin and changed Qt packaging do not decide whether the old defect persists. Inspect the actual platform first. If stock selects native Qt Wayland, an XCB visual correction does not describe that path; do not force xcb to preserve old code.

For an actual X11 route, compare uncorrected OpenGL and the scoped corrected route in independently owned disposable state with equivalent immutable image, media/BIOS, generated settings, renderer, GPU/driver/library injection, environment, producer, input route and supported bezel-none baseline. Only visual correction differs. Record live window/screen/visual, selected EGLConfig native visual and actual active OpenGL/OpenGLES protocol as applicable, plus rendered output. If uncorrected passes the complete contract, omit the correction only for that demonstrated path. If only corrected passes, retain the revalidated live screen-compatible selector and Qt `-visual`. If neither passes, retain failure; do not substitute Vulkan or alter stock/libraries. Preserve generic43.1's correction where still required and shared-source behavior.

Independently qualify Vulkan with no OpenGL discovery, visual argument or renderer substitution. For both required renderer cases, prove actual active backend and render readiness, input consumption with actual stock standalone bindings, Guide+Start press/release and neutral input, pinned original process/window exit, stock launcher0 and both independent cleanup barriers. Reject fallback, ambiguous/repeated backend activation or incomplete observations rather than treating a requested renderer, mapped library or successful context creation as output proof. Verify normal frontend command installation agrees with the maintained direct case and preserve user-modified/conflicting PSX commands. Establish ticket05 hook applicability for the actual route rather than assuming MrBoom's context.

Required inputs are ticket05's actual packaged input/launcher path, exact candidate and provenance, eligible licensed PSX media/BIOS mounted read-only, matching GPU/driver/producer and separately authorized native access. These are not asserted available. Missing media remains blocked/skipped-no-media, never green acceptance or permission to choose different content to erase failure. Use isolated owned homes and preserve production43.1 state and unrelated sessions. Serialize shared native ownership and stop on collision or infrastructure failure; this does not authorize restart, renderer-policy changes or stock patches.

Extend wrapper/selector/backend/ownership and native evidence tests with refusal controls, update operational documentation, exercise actual scoped A/B and independent Vulkan smoke plus applicable existing gates. Complete all source/test/asset changes before ticket09's final packaged qualification; this scoped demonstration does not replace its final image-bound matrix or ticket10's rebuilt43.1 regression. Any later affected change requires rebuild/requalification, not relabeled historical evidence or a source-freeze mechanism.

## Acceptance criteria

- [x] Actual v44 stock plugin, generated settings/argv, Qt platform, executable/provider and renderer contracts are inspected and bound to exact image/source/stock/GPU/driver identities before wrapper adaptation. Native Wayland is not forced to xcb for an old workaround.
- [x] When the selected OpenGL route is X11, it receives an equivalent uncorrected/corrected comparison with complete render/input/stock-exit/launcher/cleanup evidence. The correction disposition follows those results, uses a live compatible visual if needed and leaves a failed comparison failed. A selected native Wayland route is qualified directly, not forced to X11 for this comparison.
- [x] OpenGL/OpenGLES protocol is reported truthfully where applicable; Vulkan independently proves actual active rendering/input/exit/cleanup without GL discovery, correction arguments or fallback. Neither renderer's pass substitutes for the other.
- [x] Normal frontend and maintained-case commands agree, modified/conflicting user commands are preserved, stock payload/metadata remain unchanged and generic43.1's required correction remains intact in shared source.
- [x] Both renderer cases preserve stock standalone bindings, Guide+Start down/up and neutral input, original pinned process/window exit, launcher0 and independent cleanup barriers, with actual-route hook applicability established rather than inferred from MrBoom.
- [x] Behavioral/refusal tests, actual scoped native demonstrations, captures and cleanup/health evidence, documentation and existing gates are recorded honestly. Missing media/access or incomplete observations cannot count as qualification; physical-client claims and final-image qualification remain separate.

## Blocked by

- [05: Stock input, launcher completion and permanent MrBoom coverage](05-stock-input-mrboom.md)

Require its real packaged input/launcher contract and the usable release-aware runner. Licensed selected media/BIOS, exact equivalent comparison inputs and separately authorized native access remain required regardless of predecessor status.

## Progress

### Delivered behavior

- Actual stock selection uses native Qt Wayland and `/usr/lib/qt6/plugins/platforms/libqwayland.so`, with `duckstation-qt -batch -nogui -- <media>`. V44 bypasses X11 visual discovery; shared43.1 retains its required correction. This native route required no X11 A/B comparison.
- Stock-preferred universal firmware was not recognized by the pinned emulator. An owned read-only regional view through `BATOCERA_GOW_BIOS_ROOT` selected recognized firmware without copying or changing the operator library.
- Disposable v44 userdata uses stock-supported fastboot and requires actual generated `BIOS/PatchFastBoot=true`. Legacy43.1 receives no new setting. A permanent20second delay was rejected against the unchanged startup budget.
- Separate ordinary baked/no-source-bind `psx-smoke` and `psx-vulkan-smoke` cases passed. Final GL/Vulkan CLI supplements exited0 in31.68/33.45seconds, proving active desktop OpenGL and independent Vulkan on native Qt Wayland without discovery/visual arguments/fallback.
- Both retained stock standalone bindings, Guide+Start down/up/neutral, original pinned process/window exit, no forced teardown and launcher0. Original stock-dispatched gameStop receipts matched raw app receipts before redaction and proved default reset plus same-device metadata CHANGE.
- Normal production discovery uses no diagnostic registration. Frontend/direct commands agree and user conflicts remain preserved. Independent cleanup proved owned container/lobby/state absence with healthy services and unrelated activity preserved.
- Directly reviewed1280×720 frames show guest Loading output, not BIOS animation, title screen or gameplay.

### Verification and retained limits

- Applicable integrated verification recorded3,767 passes, one CAP_SETPCAP skip and80.27% independently audited application-line coverage, zero exclusions, with stable hooks/types. Overlay experiments remained qualification-ineligible, not relabeled baked evidence.
- Final provider sampling bracketed normal before-chord publication for each pinned actor. Maps/map_files/actor-root/injected-source identities agreed, matching eight GL and seven Vulkan injected objects. RenderD128 joined RTX3090 and NVIDIA570.195.03 kernel/firmware.
- Stock615-named mappings coexist with injected570 objects. Names alone do not prove mismatch; endpoint sampling is neither atomic nor exclusive provider-use proof. Actual binary version remained `DuckStation Version  ()`, not replaced by a recipe version.
- Earlier observers failed on selected/helper ambiguity and host-source aliases. Corrected collection uses admitted media/launcher ancestry and namespace-root regular-object identities. Observation failure was not renderer failure.
- One normal GL supplement lost its actor before readiness and exited1. Missing contemporaneous console/final operands leave its cause unknown. Later passes do not repair it; their shutdown consoles still contain parent-display connection-reset tracebacks despite complete core cleanup.
- Historical broad protection comparisons remain false where one unrelated unchanged-content cache file's mtime changed. Bounded attribution was inconclusive; no writer was identified, state restored or failure waived. Final sampled comparisons passed.
- Recorded preservation is not a comprehensive production-account/home/recovery metadata audit. Physical-client behavior, heard audio, gameplay and cadence were not measured.

Coordinator accepted all six scoped criteria. [Provider/preservation research](../research/duckstation-protection-attribution.md) retains the causal limits. Tickets09/10 retain final replacement-image matrix and rebuilt43.1 acceptance.
