# Research: native display dependency responsibilities

## Question

Which optional Nix display roots can the existing ticket04 native-only cutover remove after their responsibilities are demonstrated, without losing common support or the legacy/non-v3 path?

## Context

[Ready spec](../spec.md) · [ticket04](../tickets/04-labwc-session.md). Historical normal36/native39 retains the old183-path closure/21844 additions. Native39 fails the independent frontend join, but its actual captures/logs separately demonstrate native Wayland and SDL/X11 NoCore rendering. [Identity investigation](frontend-identity-snapshot.md) owns that host validation defect and the bounded local40 correction. Worker42 removes redundant native selected roots/exports; subsequent normal45 and passed ordinary native49 now exercise those changed inputs. This does not qualify stock-generated game startup or the remaining mode/timing outcomes.

## Method

Coordinator LSP and worker source review cover `Build.bridge`, its normal build caller and existing artifact consumers; both `nvidia_environments` roles; `native_environment` and its production GPU-assembly caller; and `_check_runtime` with both ordinary dispatch callers. Environment names are string keys, not LSP symbols. The source responsibility review uses actual39 logs, independently reviewed PNGs and authenticated X11 evidence, not aggregate producer status. Permanent tests use the existing command-consuming `Build.bridge`/tar seam with modeled Nix transcripts. The separate owned smoke uses real selected pinned Nix outputs, real archive consumers and the exported executable.

## Evidence

- [bridge.nix](../../../../../build-assets/bridge.nix) now selects common `util-linux` only for `stock-labwc`. The existing immutable `xwayland-openbox` selection still adds Xwayland, xauth and Mesa. The revision URL, target system and package selections are unchanged.
- [host build](../../../../../src/batocera_gow/host/build.py) passes that selection through both evaluation and realization. Native configuration publishes only `GOW_SETPRIV`; legacy retains its four exports. Missing common or selected legacy output refuses configuration publication through the existing metadata refusal.
- [runtime dependency gate](../../../../../src/batocera_gow/runtime/runtime.py) is `_check_runtime`, declaration1174, entrypoint caller1269 and ordinary check caller1276 at review. It requires selected `GOW_SETPRIV` for both paths, selected Xwayland/xauth only for legacy, and stock LabWC/Xwayland on native. The actual legacy launcher uses selected xauth/Xwayland at594/613. No runtime change is needed.
- [native environment](../../../../../src/batocera_gow/runtime/labwc_session.py) removes inherited `GOW_MESA_DRIVERS`, `GOW_BRIDGE_LIBRARY_PATH` and `LIBGL_DRIVERS_PATH`, outer display and legacy toolkit selectors. `prepare_native_environment` calls `nvidia_environments(..., role="native-gles")` and discards the separate legacy bridge result. LSP confirms `native_environment` declaration43, production caller344 and its unit consumer.
- [driver assembly](../../../../../src/batocera_gow/runtime/session_environment.py) uses stock GLVND and injected NVIDIA vendor/platform libraries for `native-gles`, keeping CUDA lookup without legacy GLX vendor preload. Mesa/bridge-library overrides affect only the discarded native bridge result or the retained legacy bridge environment. Shared runtime, injected NVIDIA assembly, stock Xwayland and common X11 helpers remain untouched.
- native39 actual observations plus both actual logs/PNGs establish NVIDIA RTX3090/OpenGL4.6 rendering through `wayland` and `gl_sdl` at1280x720. The X11 case binds active window4194314 to consumer1376/start119613881 and an authenticated `/usr/bin/labwc` listener. Both are NoCore menus, not stock-selected games or complete frontend qualification.
- Normal36's retained full image configuration contains only the ordinary system `PATH`, no Nix display bin directory. This supports the source-reviewed stock executable selection, not a claim that Docker defaults alone describe every session variable. Exact normal36 identity.
- Before the host correction, both native archive shapes with genuinely absent optional outputs fail at unconditional `outputs["xwayland"]`. After correction, the retained byte/mode/hash tests pass on both selections; five missing-required-output cases refuse, and invalid-size/archive integrity cases remain. The exact export assignment-list/order assertion was deleted, not repinned.
- All nine local40 lifetime cases remain. The eight message-fragment expectations and `reason` parameter are removed. Behavioral failure, valid producer/returned identities where available, initial/current membership, gate/lifetime facts, child reap and FD restoration remain asserted.
- Actual selected metadata retains every output, requisite, NAR hash/size and reference. Both selections evaluate and realize using cached outputs only, with `NIX_CONFIG` setting `substitute = false`, `max-jobs = 0` and no builders. No activation or package update ran.

| Selected backend | Actual roots                                                  | Requisites | NAR bytes  | Owned TAR bytes |
| ---------------- | ------------------------------------------------------------- | ---------- | ---------- | --------------- |
| stock-labwc      | util-linux2.42.3-bin                                          | 31         | 104480752  | 112691200       |
| xwayland-openbox | util-linux2.42.3-bin, Xwayland24.1.14, xauth1.1.5, Mesa26.1.8 | 183        | 1456490168 | 1489428480      |

Actual closure smoke calls production `Build.bridge` for both profiles, sources actual `bridge.env` in a clean shell, runs exported setpriv2.42.3 and a real `--no-new-privs` command, checks every archived requisite root and compares executable archive bytes/modes with the actual selected files. Setpriv is136416bytes, mode0555; legacy xauth/Xwayland bytes/modes are also checked. Native; legacy is `ff40e54f2ab35b0c54669ba9b3e6dc476526a059dd2aada44e8f2dd930d74d07`. Both owned TARs, smoke trees and the executable scratch script are removed after compact metadata/method retention. Existing caches are not deletion targets.

Final affected verification passes33 tests in3.10seconds with `--no-cov`, including the artifact, closed release-selection and nine lifetime cases. Three-file Ruff check/format-check and strict mypy pass; Alejandra, Statix and deadnix pass the changed Nix expression. This is not full-suite, coverage, all-files, saved-stock or native proof.

Actual current-input normal45 preserves121713 complete stock paths/metadata with5526 additions, passes maintained stockPython3.14.5 installed checks and independently removes its exact check container. Native49 then passes its sole ordinary720p60 case on exact `eb48e908e0be…`/source `d3f1607f`, without another source change or rebuild. Coordinator independently views actual ES carousel, keyboard-opened MAIN MENU, returned same frontend and both NoCore menus. Wayland consumer1309/start120708124 and X11 consumer1373/start120708200 render through NVIDIA RTX3090/OpenGL4.6/570.195.03; active X11 window4194314 joins1373 through authenticated stock `/usr/bin/labwc`653/start120707098. ES1107/start120707534 remains UID/GID1000, capability-free and NoNewPrivs. Complete source-shared native31/legacy183 closure evidence above plus normal45 stock preservation and actual49 rendering demonstrate the native-only optional dependency replacement, not deletion of common/legacy support. Actual49 report · Independent visual review.

The actual native report has one passed case, no errors, complete evidence and owned cleanup; full receiver/full regression gates remain false. Both RetroArch consumers are explicitly selected NoCore diagnostics. Their timing records lack an explicit selected refresh default and do not agree with the selected-stack check. Do not relabel this as stock-generated backend/config selection, generated120, gameplay/input/exit, measured cadence or physical Moonlight acceptance.

## Findings

The native display responsibilities now have concrete diagnostic replacement evidence: stock LabWC/native GLVND handles the native route; its stock X11 compatibility handles the SDL/X11 diagnostic. Project-selected Nix Xwayland/xauth and Nix Mesa overrides are not the native execution path. Removing their native top-level roots is not removing stock Xwayland, X11 application support, common Python helpers or the shared legacy implementation.

`util-linux` remains common: native startup uses the selected `setpriv` for irreversible confinement and private service/application launches. Retain it. Keep all four roots and exports for `xwayland-openbox`. Shared runtime source and complete stock bytes/metadata remain unchanged. Actual native transitive requisites/counts must be measured; do not promise removal of every X-related library or delete cached legacy requisites merely because they are no longer native roots.

## Dead Ends / Failures

Do not remove the whole bridge closure or common privilege helper, infer native success from static environment inspection alone, or alter43.1. Do not retain empty exports/aliases or add a global switch. Native39 remains failed. The first red invocation selected an incorrectly ordered pytest parameter ID and ran no test; the corrected native selection then reproduced both actual missing-output failures. The first final invocation unnecessarily included the lengthy existing build-lifecycle suite and exceeded the worker's300-second subprocess limit, so it has no accepted aggregate result or retained stdout. Its owned-root process inventory is empty afterward; the genuinely affected33-case selection then passes. Ruff's broad-raises warning is narrowly explained because refusal, not diagnostic text, is the contract. A single-file mypy invocation lacked source context and refused installed untyped imports; the corrected three-file source-context invocation passes without suppressions or configuration changes. These failed commands remain in private42 evidence.

## Reusable Artifacts

The responsibility comparison and actual closure smoke above distinguish modeled Nix transcripts from real selected package contents. Keep legacy183 caches, current45 image/archive, LOCAL923 Docker recovery and accepted43/fallbacks protected. Normal45 retired the old923 TAR only after verified replacement; resource50 separately removed only its unreferenced remote copy. No old923 TAR or remote restoration availability is promised.

## Decision Impact

The approved native-only cutover is locally demonstrated. Final bindings, unchanged across the corrected settled checks, are:

- Declared inputs `d3f1607f1e6ec48800ccbe45396235da91ff4d1ff9f82b51af0fe09b59b476fa`.
- Runtime `97683b0911030f75a8364f493693a99b5b46cd27e086060f3df891395588482c`.
- Tests `154322f42a69b3e03a45fecc346f855643f776e12c976965d46f953f3d2f45ea`.
- Assets `8b40c5fe7f0bf858263399f97388395ec4631f75c4d03e1d78b4f06ed71cd609`.
- Actual index `61890d2619803be61f79ecd35284c43f461590ea3db279d85ba3ab1879b5c9f8`.
- Baseline `d30c09821264f9de69d0794f9056d8b923b1a818dbddb44bb9ccc198c74ca067`.

Only declared inputs, tests and build assets change from the42 baseline. Runtime/index/baseline are unchanged; manifest/lock and stock inputs are untouched. Old923/normal36 is historical/fallback evidence, not a current-input image. No image relabeling occurred. At this42 checkpoint no native acceptance was claimed; actual later45/49 provide their own current-input evidence above.

## Follow-Up Questions

Combined local integration47 passes3038 tests/one actual CAP_SETPCAP skip, independent15750/19520 application lines/80.69%, zero exclusions and1547/1547 contributions in one completed combination. The adjacent43 test-quality correction changes only the tests binding to `2388daab`; declared/runtime/assets/index/baseline remain the42 values above. Whole-project statics and568-file twice-stable gates pass for those inputs. Failed42's coordinator-mask mistake and corrected38-case proof remain distinct, not merged. Normal45 builds exact `eb48e908e0be…`/source `d3f1607f`; actual final TAR is17,477,672,960bytes versus normal36's18,844,579,840bytes. Complete legacy183 cache metadata survives. Native49 ordinary720 now passes on this current native-only assembly, with truthful NoCore limitations above. Stock-selected native/X11 startup, fresh1080p60/120, generated timing/precedence and real supplemental adapter/launcher-cap/set/restore checks remain open before04 completion; later input/gameplay/Moonlight acceptance belongs to its own tickets. Current integrated result · Actual normal45.

Subsequent51's first ordinary1080p60 case fails before any stock/adapter/timing supplement, with an unresolved independent startup identity code and frontend readiness timeout. It provides no new display or stock-consumer acceptance and does not invalidate49's separate720 dependency-replacement observations. Its isolated shipped-MrBoom media fixture is removed with exact owned-case cleanup; protected images/source/common/legacy support remain equal. The120 case is not attempted. Actual outcome · Exact missing branch/gate evidence. Further diagnosis must retain those facts before attributing a cause or editing product source.
