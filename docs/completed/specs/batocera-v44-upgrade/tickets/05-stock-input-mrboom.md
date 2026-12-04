# 05: Stock input, launcher completion and permanent MrBoom coverage

**Status:** Done

## Parent

[Batocera v44-v3 upgrade with shared runtime and release tags](../spec.md)

## What to build

Complete the normal v44 controller-to-stock-shortcut path and integrate the accepted compatibility-assisted launcher completion. Reuse the runtime input/udev service, final-device admission, stock context and lifecycle boundaries, plus ticket03's installed runner. The [stock input research](../research/stock-game-input.md), [official native trial](../research/upstream-native-labwc.md) and [qualification inventory](../research/emulator-qualification.md) establish reusable evidence and its limits. Preserve stock `/usr/bin/batocera-launch`, mappings/configuration generation and all stock payload/metadata. Retain generic43.1 behavior in the shared runtime.

Normal Guide combinations must reach intended native/Xwayland consumers exactly once. Preserve eight diagnostics, five receivers, focus, press/release order, neutral state, held-source removal, recreation and final-device admission/withdrawal. Controller-generated shortcuts retain the same owned final-keyboard route; [ticket09](09-v44-qualification.md#progress) separately repairs native parent keyboard/pointer forwarding without reflection or duplicate delivery. Calling the shortcut API directly does not qualify ordinary controller forwarding. No application root or raw input-creation authority is added.

Install a project-owned script through stock `/userdata/system/scripts` with existing ownership/preservation rules. Keep other user scripts and modified/conflicting project files intact. The recursive stock dispatcher directly executes executable files for both events as `[script, event, system, emulator, core, rom]`, awaits without its own timeout and ignores nonzero exits. Validate effective execution admission, mount policy and shebang, not mode bits alone. Distinguish gameStart/gameStop and validate arguments against the actual owned active launch.

At the demonstrated lifecycle point after genuine emulator exit and stock default-context reset, request classification refresh and a metadata `CHANGE` for the same live final keyboard through the existing privileged input-service boundary. Bind caller/application identity, stock-launcher ancestry and launch identity, expected device identity and unchanged LabWC admission. Keep creator, device and sole final-input FD stable. Bound the hook/request and retain an independent receipt. Never retire/recreate the keyboard, wake it from an observer, cycle services, kill/restart the launcher or signal the emulator to manufacture completion. Report the result as compatibility-assisted completion, and establish applicability separately for other actual emulator routes.

Implement the complete maintained MrBoom case, registration, selection, evidence reducers and negative tests in [media_catalog.py](../../../../../src/batocera_gow/runtime/media_catalog.py), the existing probe/lifecycle modules and host `native_matrix.py`/`native_integration.py`/preparation boundaries. Use the shipped stock core/content without private media dependencies. Observe the real core mapping, requested geometry and rendered title, then stock shortcut menu open with reviewed Quick Menu captures, close back to title, stock exit, original pinned emulator/window disappearance, default-context reset and launcher0 within the unchanged ten-second bound before forced cleanup. A changed frame alone is not menu proof. Preserve separate captures, hook evidence, fresh session timing and independently verified cleanup barriers. Add this case alongside, not instead of, the existing matrix and ticket07's Xenia case.

Required inputs are ticket04's actual normal packaged session, ticket03's runner, exact-image/source/stock evidence and separately authorized native/input access. The shipped title does not waive unavailable access or other matrix media prerequisites. Use serial owned state, preserve unrelated activity and production homes, and stop on collision/infrastructure failure without assuming idle-only access or restart authority.

Extend applicable runtime/input/lifecycle/matrix tests and docs, scoped actual packaged native smoke and existing gates. This owns complete MrBoom implementation, not an output-only research script. Demonstrate core mechanics before the final shared suites/hooks; repeat affected behavioral verification after a relevant change without making current-worktree hashes a prerequisite for running the selected image.

## Acceptance criteria

- [x] Normal Guide combinations reach native/X11 emulator consumers exactly once, with all eight diagnostics and five receivers retained across focus, held release, source/final withdrawal and re-admission. The live sole-final-keyboard route remains stable without additional app privilege.
- [x] A real stock-dispatched, effectively executable hook validates event/arguments, caller/launcher/launch and device/admission identity, bounds the request and records independent metadata-CHANGE evidence after actual emulator exit/default-context reset. User scripts/conflicts are preserved.
- [x] Maintained MrBoom selection and reducers cover real shipped core/title rendering, reviewed Quick Menu open, return to title, stock exit, original process/window disappearance, default-context reset and launcher0 within ten seconds before forced cleanup, with fresh geometry/timing and both independent cleanup barriers.
- [x] Skipped/nonexecutable hook, refused request, missing callback receipt and observer failure after initial readiness fail the appropriate required gate. A stale readiness/pass flag, stock ignoring hook failure or forced cleanup cannot turn those outcomes into success. Verified by the113 passing cases in `test_mrboom_host.py`, `test_mrboom_lifecycle.py` and `test_stock_game_hook.py`, including successful full-suite verification. This checkbox claims the negative-gate behavior, not native qualification.
- [x] No observer wake, keyboard retirement/recreation, service cycle, launcher/emulator signal or timeout inflation is used for ordinary completion. Evidence calls the pass compatibility-assisted and does not infer hook applicability for untested routes.
- [x] Behavioral and negative tests, actual scoped normal packaged/native input smoke, captures/review, cleanup/health, documentation and existing gates are recorded against exact inputs. Direct shortcut-action requests are not claimed as physical Moonlight gameplay/video/audio or final whole-image qualification. The reopened renewed-lease fixture gate now passes its actual causal controls, all68 native-state cases and the complete3,759-pass integrated suite; prior normal-image evidence keeps its original scope.
- [x] Complete stock preservation, shared43.1 behavior and protected production/unrelated state are maintained; required native/input permission and any unavailable inputs remain explicit.

## Blocked by

- [04: Production LabWC startup and session display modes](04-labwc-session.md)

Require the demonstrated normal packaged session and ticket03 runner, not just terminal labels. Actual native/input authorization and exact-image evidence remain required inputs.

## Progress

### Delivered behavior

- Packaged no-source-bind frontend, all five real receivers and all eight ordered diagnostics passed. The original fifth receiver retained its three-second counter2 assertion: initial0, release1, second hold1, graceful source removal2.
- Source removal now waits for original handler/subprocess-creation completion before destruction. ACK proves creation completion, not command exit. Cancellation/disconnect cannot invent commands; no fixed sleep or unconditional ACK replaces the bound.
- Stock conversion preserves mapped actions and forwards otherwise discarded unmapped keys/relative frames only through the owned sole-final route. Application creation authority and raw `/dev/uinput` access remain absent.
- Native parent-library/loader handling stays scoped. Actual stock LabWC closes stdin before the primary client; native-only DEVNULL prevents the demonstrated stock uvloop abort while default inherited stdin and legacy startup remain intact.
- The stock-dispatched executable hook validates launch/event/device authority and requests bounded same-device metadata refresh after real exit/default reset. Creator, device, final FD and LabWC admission remain stable. Completion is compatibility-assisted, not keyboard recreation or observer wake.
- Independent root receipts use pinned root-owned storage, exclusive0600 publication and post-exit collection. Natural container exit needs neither an app copy nor a lifetime extension. Complete baseline/reset comparison accepts legitimate stock command-string mappings.
- Both packaged Wayland/X11 MrBoom cases passed with original core/content/process/window and no forced teardown. Launchers returned0 in3.166/2.937seconds; independent callbacks completed in0.181/0.155seconds, within unchanged limits.
- All eight original captures were individually reviewed: literal logo, genuine Quick Menu twice, literal logo return on each backend. Supported review publication and independent consumption reported acceptance/evidence/cleanup complete.

### Verification and retained lessons

- Normal packaging preserved121,713 stock paths, SHARE and metadata with5,538 additions. Installed stock Python3.14.5 no-bind checks and exact-image transfer passed before native acceptance.
- Independent barriers proved all four owned containers/state absent. Complete resource/configuration/API/Wolf/Pulse comparisons passed; production/unrelated activity was preserved. Service health is not audible-audio evidence.
- Mutable X11 window text is not core/render identity. A scalar-sized title read was fixed, while mapped core/content and authenticated original-window checks remain required.
- Simultaneous modifiers overlapped RetroArch's five-frame input suppression and returned Hall of Fame instead of title. Scoped modifier-first menu input derived from the selected policy restored literal title return without changing ordinary mappings/exit chords.
- Final-FD withdrawal can precede autonomous compositor exit. Supervision retains the admitted original primary pidfd and existing six-second shutdown grace, stops dispatch after primary completion and preserves nonzero/signal statuses. A50ms grace was rejected as unreliable.
- Optional stock-log termination classification remains `malformed-launcher-record`, rejected/incomplete. Required exit authority comes from original pidfd death, launcher0, original-window absence, live reset and independent hook; the optional failure was not suppressed.
- A later renewed-lease failure reopened only regression verification. The fixture signaled after open but before validation, then poisoned an inode still being read. Corrected positives observe completed validation and inode replacement; the separate real in-flight expiry control still refuses. All68 native-state cases passed without production changes.
- Final applicable Python3.14 integration recorded3,759 passes, one CAP_SETPCAP skip and80.21% independently audited application-line coverage, zero exclusions, plus stable hooks/whole-project typing. Earlier interrupted, umask and overlong AF_UNIX-path runs were not passing evidence.

All original criteria returned to Done after fixture review. Shared43.1 support here means integrated source tests and protected-state preservation, not ticket10's rebuilt qualification. Server/synthetic shortcut evidence does not establish physical Moonlight gameplay/video/audio, cadence, final whole-image qualification or hook applicability to untested routes.
