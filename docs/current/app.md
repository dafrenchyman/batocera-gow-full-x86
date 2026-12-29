# Current project state

This independent repository packages complete official x86 Batocera userspace with additive GoW startup and input integration. Separate native44/stock-LabWC and legacy43.1/Xwayland-Openbox integrations share one source tree. The v44 upgrade qualified and received operator acceptance for its two final builds. The later packaged integration results below do not change those release records. Original43.1, its userdata and unrelated services remain protected; no automatic cross-release userdata migration occurs.

The [Batocera v44 upgrade completion](../completed/specs/batocera-v44-upgrade/completion.md) records delivered outcomes and acceptance limits. Earlier image histories below explain particular fixes, not today's selected release or permission to repeat an operation.

The [Python structure completion](../completed/specs/python-structure/completion.md) records the installed and live checks of the reorganized code on both stock releases. The reorganization did not change release selection, Wolf configuration, or userdata policy.

## Published releases

The current v44-v3 image was published in chunks without rebuilding, redeploying or restarting Wolf. Anonymous GHCR readback verified the new immutable tag and all three aliases against the selected image configuration:

| GHCR reference                                                                                        | Verified manifest                                                         |
| ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `latest`, `batocera-v44`, `batocera-v44-v3`, `batocera-v44-v3-build-ebb7aead793a47f2b2a4b1b39ce3bf1c` | `sha256:5a9e25e9ec5cdf88f4b81fedbb47e6fc1f512f5d9670ebed11459d2dd29e16f9` |
| Protected original `batocera-v43.1`                                                                   | `sha256:8108835df8f5b54b89137051a6d261720f07a7f89a67d862904e2c867404a3b5` |

The repository is `ghcr.io/dafrenchyman/batocera-gow-full-x86`. The current v44 image configuration is `sha256:2a1b2e0dcbb05aadfebd9085f38a5db14d6430b35de7f096e0e59a0efc16c48d`. Original43 retains configuration `sha256:762fb24866fd04329148c1f973d4d1df6c4e926b9170039ad492e9dae5762ff7` and immutable tag `worktree-8016be444e1ef9f3164d70c28aeec2057e9f01cd9d055be390412c892e9abd79`. Rebuilt43.1 remains separately qualified and accepted but unpublished.

[Publication ticket11](../completed/specs/batocera-v44-upgrade/tickets/11-v44-promotion.md#live-publication) records the earlier v44 publication, build `2e989c66fbe74d0c8a4310c89adbd660`, and independent anonymous manifest/configuration recovery for that build and original43. The earlier Publisher's numeric exit is unobserved after its timed wrapper was retired. The genuine success receipt and actual registry state establish that publication, not the wrapper's143 exit. The raw network-protection comparison remains false only for enumeration order of identical label items; it was classified, not rewritten as a pass. Publisher/controller/authentication resources were independently absent.

The public [source guide](https://github.com/dafrenchyman/batocera-gow-full-x86/blob/aef041e5959cfc6cabd5f4f3d0e5b289e28956fa/SOURCE.md) supplies available source/patch/build routes and preserves the unknown upstream binary-build revision. Its isolated publication pushed only that guide, not local implementation/planning history. Archive-body validation, indefinite upstream availability and universal licensing clearance are not established.

**Automated preparation exception:** both v44 publications declare worktree provenance; original43 has a legacy receipt. These records do not authorize committed-only `batocera-gow-remote --prepare`. Do not relabel provenance, convert receipts or infer automated preparation success from registry readback. Existing deployed profiles/homes remain unchanged.

Finished composed builds use [chunked GHCR publication](../../README.md#commands)
by default. `--no-chunked` selects Docker push instead.
The [application publisher](../../src/batocera_gow/host/publication/application_chunks.py)
verifies the exact immutable manifest before advancing the existing aliases.
This route does not qualify or deploy the selected image.

### Public stock bases

The separate `ghcr.io/dafrenchyman/batocera-gow-stock-base` package holds
the verified 43.1/generic and 44/v3 stock bases. Independent package metadata
and anonymous exact-digest pulls proved public access and matched each
base's original configuration and ordered layers. Neither publication
changed application aliases. These are build inputs, not qualified
application releases. [Source directions and digest references](../../SOURCE.md#stock-base-recipients-and-operators)
identify the versions; [ticket 19](../completed/specs/optional-image-debug/tickets/19-public-base-publication.md#2026-12-21-0125-utc)
records the proof and its limits.

## Runtime and deployment background

Maintained Python lives in `src/batocera_gow/{host,builder,runtime}`, non-Python inputs in `build-assets/`, and tests in root `tests/`. Installed host commands accept explicit project/build-input roots through `--project-root`, defaulting to the invocation's working directory. Containment, symlink-escape and independent Git-metadata protections remain; no fixed checkout path or original Batocera checkout is required. See [repository layout](../standards/repo-layout.md) and [tooling](tooling.md) for interfaces and interpreter boundaries.

The official [source repository](https://github.com/dafrenchyman/batocera-gow-full-x86) and public [container package](https://github.com/users/dafrenchyman/packages/container/package/batocera-gow-full-x86) own future publications. New builds record that GitHub URL in `org.opencontainers.image.source`. Local Docker tag prefixes, deployment ownership markers and Wolf profile/runner/home identities remain unchanged. The earlier namespace migration copied an accepted image without rebuilding; its then-current `latest` is historical. The table above owns current registry state.

Wolf UI derives persistent state from profile and runner identity, so renaming `WolfExperimental` changes home selection. Rejoining a lobby does not prove a new session or preference persistence. Native diagnostics must use the frontend's actual UID, supplementary device groups and application environment. Root shells and the Nix bridge's loader environment are not equivalent. Portable tooling does not authorize remote execution, restarts, cleanup or state migration.

The [Wolf investigation](../completed/specs/batocera-v44-upgrade/research/upstream-wolf-image.md) records the operator-deployed immutable official development image, config-v8 migration and preservation of existing profiles and the43.1 app. Its default Vulkan HEVC encoder failed because NVIDIA570.195.03 exposed Vulkan1.4.303 below GStreamer1.28.4's1.4.306 gate. Finite CUDA/NVENC H.264 and HEVC encode/decode passed. A separately authorized encoder-preference change and managed restart selected nvcodec with NVIDIA zero-copy; the operator then confirmed Moonlight connected and ran. This was not a driver rebuild or a measured-cadence test. Independent root-only pre-migration v7 and pre-correction v8 backups remain recovery inputs. The observed upstream PulseAudio startup race remains unresolved.

## V44-v3 server qualification

The **Batocera v44** Wolf beta selects the earlier `sha256:f58012b517efb2a5e7e4a4d271689d2d7b7a49d3d448450884c9c911fac35410` image. The GHCR alias update did not change that deployment. [Ticket10](../completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md#progress) and the [upgrade completion](../completed/specs/batocera-v44-upgrade/completion.md#verification) record its final same-source qualification with rebuilt43, beyond ticket09's earlier D/E/F checkpoints.

The normal build preserves121713 stock paths and SHARE. Actual stockPython3.14.5 checks cover installed imports/resources, root PID1, private writers, repeated initialization and nine state/configuration refusals. Exact transfer joins both hosts' image configuration, ordered RootFS and build identity. The final native matrix passes all11 cases/eight backend groups: frontend, five receivers/eight diagnostics, MrBoom, seven ordinary emulator variants and selected Xenia. Native44 also passes all twelve parent keyboard/pointer/resource cases without source/helper overlays. Full frontend/MrBoom mode checks include1080p60 and fresh720p120; real-Wine readiness and negative/no-repair checks pass.

Independent capture review shows the frontend menu, MrBoom title/Quick Menu/returned title, both DuckStation renderers and native xemu's selected guest publisher output. Xenia shows fresh/cold START-to-profile UI response with real Windows input and unforced original exits. These are not signed-in or3D gameplay results. Numeric120 does not establish120FPS, tear-free delivery or4K acceptance. Foreign-toplevel supplies no PID-window/modal-ancestry proof; passive provider brackets are not atomic or exclusive-use proof. Server observations do not establish physical Moonlight video, heard audio or input.

The beta app ID is `523853240`, runner `WolfBatoceraV44Beta5dbd10c7_20261128`, home `/etc/wolf/profile-data/beta/WolfBatoceraV44Beta5dbd10c7_20261128`. It uses default image startup, empty runner environment and read-only ROM/BIOS mounts, without source binds, diagnostic entrypoints or fixed mode. No43.1 state was copied or adopted.

Earlier v44 activations were separately authorized and interrupted real sessions.
The initial addition interrupted three sessions. Later direct Docker restarts
ended the supervisor's `docker container wait` and triggered its existing
Compose teardown/recreation, including Steam/UI interruption. No second restart
or infrastructure repair was commanded. The final rebuilt43 exposure used the
discovered managed-service restart contract instead. Activation health is not
client acceptance.

F remains a separate remote rollback under `batocera-gow-full-experiment:batocera-v44-v3-build-1b111828c8af4c6992899405b3d57511`; its local duplicate and TAR were retired. Current f580 remains in both Docker stores with immutable GHCR recovery. Rebuilt43 owns the current output TAR. Specifically authorized older binaries were deliberately retired; compact historical findings do not restore them.

### Client keyboard and mouse failure

The earlier D beta passed injected server diagnostics but failed operator keyboard and mouse input, including keyboard in EmulationStation. Gamepad worked. This was a real client failure, not evidence that the previous43.1 path had the same defect.

Native44 now admits Wolf's parent keyboard/pointer and includes a narrow public-API library preventing duplicate pointer updates in the tested LabWC/wlroots stack. The twelve real native/X11 cases cover modifiers/releases, movement/buttons/scrolling, locked motion, focus/held-input cleanup, source disjointness and stock gamepad menu/exit coexistence. The operator tested repaired E through Moonlight and reported working keyboard, mouse and the emulators tried. E→F changed only an inspector; that comparison did not invent a second F client test. Final f580 has its own operator acceptance below.

[Input research](../completed/specs/batocera-v44-upgrade/research/client-keyboard-pointer.md), the [library README](../../build-assets/native-parent-input/README.md) and the [input-preservation standard](../standards/batocera.md#preserve-keyboard-mouse-and-gamepad-input) preserve causal findings and forwarding limits. Only the new library and build script use the approved LGPL-2.1-or-later exception. Existing project code remains LGPL-3.0-only; upstream headers retain MIT notices. Source, full license texts and replacement instructions ship with the library.

[Stock-worker shutdown research](../completed/specs/batocera-v44-upgrade/research/stock-worker-stop.md) corrected an inaccurate active-mouse fixture wait. Actual unchanged idle stop/EOF completed, so it did not justify a production shutdown change. Earlier qualifier process-exit races received focused regressions; their later success does not explain every historical Xenia failure.

### Moonlight operator check

On2026-12-01 06:51UTC the operator accepted activated f580 and continuation to rebuilt43. The form described fresh720p60/1080p60 video, heard audio, keyboard navigation/typing, mouse, gamepad, menu/exit and reconnect. Its observations field was empty. This is direct current-image acceptance, without invented per-mode measurements, titles or individual observations. [Ticket10](../completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md#progress) records both final sign-offs.

For a future changed image:

1. Open **beta → Batocera v44**, not43.1, and start a fresh1280×720,60Hz session.
2. Check visible frontend and heard audio. Record keyboard navigation/typing, mouse movement/buttons/scrolling and physical-gamepad navigation/gameplay separately. Open/close the stock menu and use Guide+Start to return from a game.
3. Disconnect/reconnect and check each class again, including stuck keys/buttons and duplicate actions.
4. Stop the lobby through Wolf UI before starting a fresh1920×1080,60Hz session. Rejoining the same producer does not renegotiate mode. Optional nominal120 does not demonstrate120FPS.
5. Record actual failures and observations. Changed images need affected machine qualification and separate operator acceptance; publication needs separate authorization.

### Rebuilt43.1 regression

Final rebuilt43 `6587e01747c5…`, build `ddb6b616697a45959967977d9fd88778`, remains on both hosts, owns the current output TAR and is active in separate beta app `376996562`. It is not published and does not replace original43. [Ticket10](../completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md#progress) owns final build, installed, native, exposure and client acceptance.

Normal stock/SHARE preservation, actual stockPython3.12.8 installed imports/resources/state/refusals and same-source comparisons with f580 pass. All11 machine cases/eight backend groups, both requested modes and real-Wine negative/no-repair checks pass. Independent review covers frontend/MrBoom, DuckStation OpenGL/Vulkan, xemu, Xenia fresh/cold START-to-sign-in and mode menus/frontends. Legacy PS/Xbox frames are BIOS/boot-only, not selected-guest gameplay. Native44's selected xemu output must not be attributed to43.

Five earlier raw Pulse protection closures remain false for separately
classified endpoint-number differences. Ordering differences in complete
container Mounts records were also retained, not hidden by dropping fields.
Selected-file/home observations and repeated-state checks are not recursive
production-home integrity or a repeated xattr/ACL audit.

Its independent0700 UID/GID1000 home is `/etc/wolf/profile-data/beta/WolfBatoceraV431RebuiltDdb6b616_20261201`. Startup uses image defaults, empty environment and read-only ROM/BIOS mounts. Original43's preexisting writable ROM mount remains untouched. A separately authorized managed `wolf.service` restart recreated the known Wolf/manager/network stack and returned0. Settled APIs/Pulse/manager/unit passed. Two early manager connection resets remain failures; the observed Pulse48000→44100Hz change is not heard-audio proof.

The operator accepted this exact entry on2026-12-01 17:21UTC, including the documented UNKNOWN and unrepaired historical qualification-helper timeout risk. The selected answer attested720p60/1080p60 video, heard audio, keyboard navigation/typing, mouse, gamepad gameplay, menu/exit and reconnect. No titles or free-text details were supplied.

The final qualification-only first-launch-dialog helper succeeded within its original ten-second bound. Passive metadata showed temporary helper/wineserver output writers and later no same-namespace holders. That is a possible mechanism, not the historical timeout's cause, repair or a production Wine guarantee. The helper belongs to `runtime/diagnostics/emulators/xenia/first_use.py`, not normal-startup behavioral admission.

Historical checkpoints in [cleanup research](../completed/specs/batocera-v44-upgrade/research/native-cleanup.md) and [emulator qualification research](../completed/specs/batocera-v44-upgrade/research/emulator-qualification.md) remain failed where recorded:

- Frontend/five ordinary receiver passes did not replace missing combined root proof. Repairs addressed command-echo omission, legacy publication, early null-binding collection, disconnect decoding and required-daemon terminal semantics.
- Legacy shutdown must join actual release, parent stop, creator death and independent removal. An armed terminal fault no longer restarts an expired startup deadline; the four-second Worker-close bound and failed/aborted/nonterminal refusals remain.
- Typed attributed XIO can explain only the bounded legacy terminal foreground exit after the required joins. Arbitrary exit1, forced teardown, late release and missing parent proof still fail. CRLF support and registration-lifecycle fixes did not relabel earlier failures.
- MrBoom's earlier title/menu/exit observations still failed default-input or logging/context gates. Only formally bounded source-pinned handled legacy SysLogHandler envelopes are warnings; unexplained markers and native44 remain strict.
- A black pre-Canary capture and a stock winetricks dependency tree were not guest-render results. Trimmed trailing empty Wine argv elements affect only selected-command validation, not raw retained observations or actor/media/prefix joins.

Historical installed checks, local controls and later successful images do not retroactively qualify an older failed run. The final same-source builds and separate client sign-offs above replaced intermediate pending gates, not their recorded failures.

Ticket09 also retains an additional focused GL cleanup failure despite later
independently verified absence/health. It does not replace the complete
matrix's original passing GL cleanup or turn that focused run green.

## Source and verification interfaces

Builds use unique build IDs and actual Docker image identities, not custom project/runtime/report/archive hashes. Only original official input artifacts receive custom integrity hashing; stock byte/metadata preservation remains a build-time check. Probe implementations live in `runtime/diagnostics/`; production shortcut forwarding lives under `runtime/input/shortcut/` and `runtime/input/worker/`. Normal startup retains required configuration/device/state/lifecycle checks, not behavioral admission exercises. [Verification simplification](../completed/specs/batocera-v44-upgrade/research/development-verification-simplification.md) explains that boundary.

Thin `startup.py` selects a complete integration. Legacy owns `input.legacy.Broker`, `LegacySession`, stock hotkeygen and XTEST; native owns LabWC, private services, parent keyboard/mouse and stock-final handling without the legacy Worker. Shared utilities do not implicitly select a backend. Native44 preserves the stock context's complete key/command mappings and its root-owned `gameStop` receipt. The independent host collector reads that receipt after normal container exit; an application copy or prolonged application lifetime cannot substitute.

Current source accepts startup-only `GOW_DEBUG=0|1`, default off, and deliberately
preserves the selected value through loader environments, privilege-drop
handoff and project wrappers. Bounded allowlisted stderr events expose startup,
DuckStation correction decisions and Winebus stages/results without raw
arguments, environment values or media paths. The writer uses nonblocking
splice for pipes, including after privilege drop, and nonblocking send for
the Unix stream socket created by the v44 stock launcher. It does not
reopen stderr, change its flags or permissions, or pass extra descriptors.
Full, broken and unsupported sinks disable optional events.
Ordinary errors keep their existing stderr behavior. [Activation and limits](../../README.md#startup-selected-project-diagnostics)
describe the operator interface. Focused [packaged debug-off/on checks](../completed/specs/optional-image-debug/tickets/03-project-debug.md)
passed on both selections with unchanged scenario requirements. That evidence
does not establish installation in the published images above.

Per-invocation `HostSettings` uses CLI > exported environment > explicitly selected `--env-file` > defaults. There is no dotenv discovery or environment mutation. Shared `BATOCERA_GOW_ROMS_ROOT` and `BATOCERA_GOW_BIOS_ROOT` select Docker-host sources for fixed read-only native destinations. Local views remain explicit; effective mounts must be independently validated.

The [userdata initializer](../../src/batocera_gow/runtime/session/state.py) permits ordinary libraries in persistent userdata, separate mounts or a mix. It no longer requires separate read-only mounts or a BIOS source nested under ROMs. First initialization seeds only absent destinations and preserves existing libraries. Generated registrations and native verification remain read-only. This runtime flexibility does not weaken native content-mount checks.

Installed native pytest preparation requires deliberate authorization, a stock-verified selected build manifest and the exact local image. It never builds or falls back. Authorized preparation reuses the exact remote image or performs one bounded upload/load. Cases own independent state, evidence and cleanup; disagreement, contention or incomplete cleanup blocks later cases. Worktree edits do not invalidate an existing image experiment, but qualifying changed baked code requires a new image. See the [testing guide](../../tests/README.md#opt-in-pytest-preparation-and-image-selection).

`NativeConfig.frontend_scope` and `--frontend-scope full|display` default to `full`. Stock-LabWC full mode retains seven captures and authenticated one-cycle keyboard evidence. Display mode requires four ordered frontend/Wayland/X11/returned-frontend captures, rejects keyboard evidence, reports keyboard `not-run` and cannot satisfy full frontend/receiver or regression gates. Legacy rejects display scope; receiver/emulator contracts remain unchanged.

`batocera-gow-qualify` is the final full-image gate, not a prerequisite for each experiment. With exact target/root authorization and normal-build evidence it runs fresh local behavioral tests outside the image, ephemeral packaged checks in owned networkless containers, then the serial native matrix. Local behavior needs no coverage instrumentation or measurement receipt. [Python test policy](../standards/python.md#optional-application-coverage) owns explicitly requested optional reporting. Local/packaged failure prevents native launch. There is no implicit build, deployment, registration, config change, restart or retry. The [procedure](../../tests/README.md#full-image-qualification) defines retained reports and independent review.

[Modernization completion](../completed/specs/repository-modernization/completion.md) records the historical installed qualifier, application subprocess coverage and complete contribution auditing, and separately authorized ordinary native retry. Mega Drive lacked media; the retry selected different Atari media, so it explains neither the original failure nor a repair. Temporary startup-cause recorder/relay paths are removed. Maintained captures, fixed startup observations, status/privacy and owned cleanup remain. Synthetic stdlib descriptor/mmap and Docker-transcript helpers alone used site-hook isolation for that measurement. Interrupted historical measurements remain failed; the current optional-reporting policy does not rewrite them.

## Historical LabWC development observations

The completed [LabWC ticket04](../completed/specs/batocera-v44-upgrade/tickets/04-labwc-session.md) and [stock-input ticket05](../completed/specs/batocera-v44-upgrade/tickets/05-stock-input-mrboom.md) own these earlier observations. They are not current pending gates or recovery instructions.

- [Startup research](../completed/specs/batocera-v44-upgrade/research/native-frontend-startup.md) established a real1080 blockade: Wolf produced1920×1080 while LabWC exposed1280×720/refresh0. Applying a real custom mode removed that blockade; native-only automatic bootstrap followed. Generated60/120 timing and rendered menus do not measure FPS. Earlier readiness timeouts lacked decisive actor or prelaunch observations and remain unexplained.
- [X11 context research](../completed/specs/batocera-v44-upgrade/research/retroarch-x11-context.md) found no supported direct `x` context in this stock RetroArch. `gl_sdl` with child-local SDL X11 selection supplies the diagnostic route, without globally forcing SDL or patching stock.
- Actual stock uinput constructors added EV_FF even for mappings without requested force feedback. Explicit `max_effects=0` preserved the requested key/relative union. Exact capability checks stayed strict.
- [Frontend identity research](../completed/specs/batocera-v44-upgrade/research/frontend-identity-snapshot.md) reproduced rejection of a child created after the initial approved snapshot. A current independent inspection now complements the initial gate; PID order alone did not prove delayed creation in the original failed session.
- [Lease research](../completed/specs/batocera-v44-upgrade/research/keyboard-holder-lease.md) reproduced a confined holder unable to reread a renewable lease through the app home. Pinning root-controlled ancestry before confinement fixed that mechanism without privileges. The original missing-child traceback remained unavailable.
- Native helper/stock-child loader environments are separate. Nix setpriv's `$LIB` resolution selected a32-bit CUDA preload and emitted wrong-ELFCLASS32; the helper now clears only loader keys and restores exact stock-child values after confinement. A capability reporter still emitted a warning in an otherwise useful boundary control, so that compound diagnostic remained failed.
- Native ownership authenticates adopted descendants through pinned init/namespace/entrypoint provenance, not PID1, UID or orphan status alone. Empty stock output may honestly retain an empty target, but cannot advertise a usable mouse or waive nonempty association/admission.
- Earlier full720/1080/menu results coexisted with failed independent inspection, X11-window joins, missing stock-launch observations and private exclusive-receipt collisions. Independent later absence did not turn failed cleanup green. Corrected runs received their own image-bound acceptance.

The native [dependency record](../completed/specs/batocera-v44-upgrade/research/native-display-dependencies.md) assigns common util-linux/setpriv to native44 and retains legacy Xwayland/xauth/Mesa dependencies. The [capacity](../completed/specs/batocera-v44-upgrade/research/normal-build-capacity.md) and [cleanup](../completed/specs/batocera-v44-upgrade/research/disk-cleanup.md) records explain bounded retirements. Historical free-space/resource counts are not new admission. Some binaries and archives were deliberately retired; none is promised by a retained summary.

## Automatic local output retention

Normal builds stage each attempt separately. The canonical record changes only after exact base-proof reuse, actual added-layer/configuration admission and durable promotion. Failure preserves the prior selection and available payload. Consumed intermediates, failed-attempt payloads and superseded project archives retire only with proven ownership/non-use; selected reusable dependency/compiled archives remain protected. Deliberately retired historical archives are not reconstructed as caches.

`build-manifest.json` selects a project-relative `evidence_root`. Matching stock/runtime/report inputs remain indexed by exact image configuration under `output/gow-full-x86/images/`. Publication, qualification and preparation follow that selected record rather than mutable top-level paths. Archive availability is separate. Automatic retention never removes Docker images, compressed official inputs, Nix storage, remote resources or compact evidence.

Actual immutable-tag identity is checked before retagging. A post-promotion retention/metadata-write error is nonzero but preserves the usable verified selection; stale availability reports do not establish cleanup. [Retention ticket01](../completed/specs/batocera-v44-upgrade/tickets/01-output-retention.md) records normal-build/installed checks, real filesystem/image fixtures and publication dry-run results, not native or registry acceptance.

The canonical record identifies one final artifact. Rollover protects the
other profile's current recovery artifact, and an unresolved promotion protects
both candidates until reconciliation. Unknown legacy paths can still defer
cleanup. Separately authorized Docker retirement is manual and nonforce;
automatic archive retention does not authorize image removal or pruning.

Build selection independently declares release, CPU variant and display integration. `batocera-v43.1-generic` and `batocera-v44-v3` use separately pinned official inputs and shared runtime source. Root-owned `image-selection.json` binds startup/state expectations; missing or unsupported selections refuse. New immutable names include profile and unique build ID. Historical deployed references remain untouched.

Both backends install only absent or unchanged project-owned RetroArch refresh defaults before applications, using actual producer timing. Existing user keys are never adopted, even when equal; unsafe generated conflicts refuse. Disposable stock configure tests verify60/120 and scope/configfile/append precedence, not presentation rate or production-userdata migration.

Native private stock udev is capability-free with verified control readiness and stopped execution queue. Native ancestry, confinement, raw-input denial, sole final admission and post-snapshot lifetime checks are independent. The [stock shortcut owner](../../src/batocera_gow/runtime/input/shortcut/service.py) accepts only literal stock `start|stop|clear`, authenticates live peers and commits complete requests under its inspection lock. Reply loss or subsequent CLI exit does not roll back a committed operation; dead-before-dispatch peers cannot authorize it. Device, generation and cleanup failures remain fatal.

## Recorded build and tooling evidence

The [original full-x86 completion](../completed/specs/gow-full-x86/completion.md), [transport deployment](../completed/specs/gow-input-transport-deployment/completion.md) and [modernization completion](../completed/specs/repository-modernization/completion.md) preserve historical methods/results rather than current image qualification:

- Official input verification, isolated pinned Nix closure realization and real GPT/FAT/ext4/zstd fixtures exercised stock metadata, SHARE ACLs, additive ownership and exact Docker-load/save preservation.
- Mounted runtime/state/process fixtures and real libasound evaluation exercised stock population and session routing without claiming heard client audio.
- Publication ordering/immutability, credential lifetime and profile-aware idle/activation refusals received local fixtures. Both numeric session and UUID lobby runners block unsafe activation.
- Accepted historical images were published unchanged, without treating worktree provenance as committed provenance. Their former `latest` values do not override the published-release table.

[Tooling](tooling.md) owns configured checks, historical measurement exceptions and later complete-source results. No application checks were rerun to consolidate this documentation.

## Local mounted-media tooling

The [testing guide](../../tests/README.md#stock-catalog-and-local-selection) documents `batocera-gow-media` catalog, selection and reproduction. Host settings resolve once before calling the stock-safe mounted-media library. Selection uses declared stock directories/extensions, retains companions and writes an exclusive owner-only record without printing selected paths or media bytes. Shareable reports carry an opaque reference; replay directly compares private member metadata without content hashing.

[Mounted-media ticket01](../completed/specs/wolf-integration/tickets/01-mounted-media-and-catalog.md) records local CLI/filesystem tests. Early native subset passes and genuine no-media skips did not complete the baseline; [Wolf integration completion](../completed/specs/wolf-integration/completion.md) owns the later combined result. Eligibility, compatible firmware and actual launch/exit remain separate facts.

## Maintained native frontend/receiver runner

`batocera_gow.host.native.cli` provides opt-in normal frontend and five stock receiver tiers, ephemeral stdlib SSH helpers, isolated `test-runs` state, actual packaged/input inspection, ongoing discovery, authenticated private captures and bounded teardown. [The testing guide](../../tests/README.md#maintained-native-frontend-and-receivers) owns commands and current release-selected contracts.

[Frontend/receiver ticket02](../completed/specs/wolf-integration/tickets/02-native-frontend-and-receivers.md) records the historical combined pass, separate smoke passes and a genuine unclassified-activity refusal before allocation/input. Earlier receiver startup failures lacked decisive evidence and remain unexplained. Added observation latency may hide a timing-sensitive defect; a later pass is not causal repair. Unresolved asynchronous creation retains possibly used state and blocks later cases. Stop success or an empty lobby list alone does not prove cancellation.

## Maintained NES exit path: acceptance revision

The [approved observed-exit contract](../completed/specs/wolf-integration/spec.md#shared-emulator-exit-contract-and-ticket-boundaries) requires actual output/native consumption, Guide+Start press/release, the same pinned emulator ending and stock launcher zero, plus evidence/released input/owned cleanup. `stock-native-observed-exit-v3` does not require natural-exit log classification or a replacement frontend. Launcher zero alone is insufficient because stock can normalize a signaled child status.

[NES ticket03](../completed/specs/wolf-integration/tickets/03-nes-guide-start-regression.md) records an original-selection packaged pass and separate same-image frontend/five-receiver acceptance. Earlier SDL discovery, version parsing, missing-final evidence, destroyed-window and stricter natural-exit failures retain their original results. Black failure captures are not emulator output; unavailable private bytes cannot be reclassified.

Bounded private diagnostic draining remains at8MiB,250ms post-launcher EOF wait and one-second consumer closure. Diagnostic unavailable/rejected logs alone do not veto complete observed exit; reader-close, required evidence, input release and cleanup errors do. Selected-run qualifications are private0600 records within0700 directories, not reusable public case declarations.

Historical below-floor coverage and inherited-file hook waivers applied only to their bounded Wolf-integration work. They do not waive modernization's80% line floor or qualify current code. Graceful shutdown, saves, frontend recovery, every shortcut and physical-client forwarding remain outside this observed-exit result.

## Scoped DuckStation OpenGL correction

The adapter installs a release-selected partial PSX command before ES, preserving modified/conflicting user commands. Stock launcher/configgen selects the shared post-configgen wrapper. On43.1's Qt XCB route, final OpenGL settings trigger live EGL/X11 visual discovery and screen validation before Qt `-visual`; Vulkan keeps its original arguments/environment. Discovery failure refuses without retry or renderer substitution. Native44's stock Qt Wayland route skips X11 discovery and visual arguments. Stock files, ordinary HUD policy and `LD_LIBRARY_PATH` are not rewritten. See the [Batocera standard](../standards/batocera.md#duckstation-visual-selection-example).

[Historical DuckStation research](../completed/specs/wolf-integration/research/duckstation-startup-failure.md) distinguishes acquisition failure, mixed provider observations and the operator's later EGL_BAD_CONFIG surface failure. A direct loader-path comparison and post-configgen path restoration did not solve the automated route or prove the manual failure's cause. Live matching visual selection and a supported no-bezel fixture subsequently passed OpenGL and Vulkan independently. MangoHUD-enabled decorations remain unqualified.

[V44 ticket06](../completed/specs/batocera-v44-upgrade/tickets/06-duckstation-qualification.md) records normal no-overlay native Qt Wayland guest-loading, suite input, original stock exit, callback and independent cleanup for both renderers. Passive before/after joins bind mapped providers to injected driver files and GPU, while stock-named mappings coexist. They are not atomic/exclusive-use or gameplay proof. Final images received their own matrix review above.

## Full native baseline and exact-input replay

The [Wolf-integration delivery](../completed/specs/wolf-integration/completion.md) records the old-layout six-backend baseline and explicit expanded replay. Normal frontend, all five receivers, NES, SNES, Atari2600, DuckStation OpenGL/Vulkan and xemu passed. Mega Drive was a genuine permitted no-media skip, not exit coverage. Expanded replay passed all six exact qualifications but correctly did not set `full_regression_gate`.

Earlier successful behavior with lossy standalone proof could not authorize replay. A separate installed-catalog error failed before input and was repaired in the host's read-only pre-lease check. Neither failure was overwritten or repaired by changing Batocera. The baseline's six selected definitions covered five of477 advertised mappings;472 remained unqualified at that historical checkpoint.

[Modernization](../completed/specs/repository-modernization/completion.md) repeated its own installed-layout gate. Neither older baseline qualifies later source or current44/43 images. RPCS3 and unselected routes remain gaps; the current selected Wine Canary result is recorded separately below. The [testing guide](../../tests/README.md#operator-sequence-and-current-verification) explains explicit selection, report consumption and privacy. Server shortcut-exit evidence does not establish physical Moonlight delivery, heard audio, gameplay, graceful shutdown, saves or frontend recovery.

## Xenia Winebus readiness

The source includes a [43.1 command](../../build-assets/runtime/es_systems_gow_xenia.cfg), [v44 Wine-only commands](../../build-assets/runtime/es_systems_gow_xenia_v44.cfg) and shared [readiness wrapper](../../src/batocera_gow/runtime/emulators/xenia/readiness.py). Before ES reads its catalog, startup installs the release-selected partial declaration while preserving modified destinations and conflicting commands/subtrees. Native44 keeps stock emulator/core declarations and Edge default; only selected Wine `xenia`/`xenia-canary` routes invoke the guard.

The app-user guard precedes stock configgen's Wine use. Immutable selection chooses43.1 `wine64`/`emulatorlauncher` or44 `wine`/`batocera-launch`, without guessing from display backend. Stock generation receives original frontend arguments/environment.

Absent prefixes get one controlled stock initialization update, process-local Mono/menu-builder skips and normal stock library lookup. The new prefix's server must flush registry files before live Winebus verification under ordinary DLL policy. Healthy existing prefixes are checked without forced updates. Missing registry/driver files, incompatible update state, failed setup or broken associations refuse without repairing existing data. No connected controller is required. The [prefix standard](../standards/batocera.md#wine-prefix-initialization-and-controller-readiness) owns repair/migration boundaries.

[Device-free43 research](../research/xenia-controller-discovery.md#device-free-implementation-verification) proves real stock population, installed commands and fresh/cold/no-repair mechanics, not controller discovery. [V44 Xenia research](../completed/specs/batocera-v44-upgrade/research/xenia-upgrade-regression.md) separates source-overlay experiments from normal-image fresh/cold guest-response acceptance. The observer needed its own Win32 message dispatch to see RawInput changes; enumeration alone did not prove working buttons.

Production polling discovers a unique validated stock-selected actor without a diagnostic registration API. Departed candidates are skipped while malformed live actors still fail; exact selected guest/PE, account, prefix, launch epoch and original pidfd remain required. Legitimate Wine frontend stages wait rather than masquerade as final actors. Passive diagnostic resamples grant no authority.

Final normal-image selected Canary has fresh/live-warm/stopped-empty same-prefix cold readiness, real Windows raw/mapped transitions, injected GPU/CUDA, START-to-profile UI response, unforced original exit, launcher zero, root callback/default reset and owned cleanup. This does not qualify Edge, stable Xenia, correct artwork or3D gameplay. A stale original media dev/inode record correctly refused before Wine launch; a separately captured same-entry operational record passed without rewriting the old record or claiming historical ROM-byte identity.

## Manual beta diagnosis

The persistent `beta` profile's original **Batocera v43.1**, formerly **Batocera beta**, keeps runner `WolfExperimentalBeta` and release-pinned `ghcr.io/dafrenchyman/batocera-gow-full-x86:batocera-v43.1`. Disk and running API selection agree. Its manifest/configuration and original immutable tag are listed above; registry `latest` now selects44, not this protected43 image.

[Release-tag research](../completed/specs/batocera-v44-upgrade/research/release-tags.md#protected431-configuration-reference) records the bounded reference edit and separate authorized activation. Initial profile creation and later image-only updates preserved unrelated bytes/parsed values, ownership, permissions, xattrs and runner/home selection, with root-private rollback backups. Restart was separate permission; activation interrupted real sessions.

The historical [manual DuckStation diagnosis](../completed/specs/wolf-integration/research/duckstation-startup-failure.md#manual-beta-startup-and-missing-logs) initially had no useful file logs or captured exception. A subsequent normal ES launch reached OpenGL context creation but failed window-surface creation with EGL_BAD_CONFIG. That later boundary did not establish a visual mismatch or diagnose every earlier EGL-display failure. The eventual supported visual/no-bezel correction is described above.

Historical library-storage checks exercised actual stock population and repeated startup with ordinary home libraries and all four read-only/writable library-mount combinations, preserving operator files. These packaged checks did not exercise a scraper or client session. The [userdata initializer](../../src/batocera_gow/runtime/session/state.py) implements the current library-preservation behavior.

The separately built [Windows SDL diagnostic](../../tests/README.md#windows-sdl-controller-diagnostic) uses Canary-pinned SDL source without replacing runtime libraries. Virtual-pad/empty-device controls prove the observer, not live Winebus or guest response. It reads `SDL_DIRECTINPUT_ENABLED`; an earlier obsolete hint name produced failed diagnostic controls. Correcting metadata did not itself qualify Xenia.

An [authorized backed-up stock Wine update](../research/xenia-controller-discovery.md#authorized-beta-prefix-repair) restored controller discovery in beta's actual prefix. Two cold observers opened the controller. The operator confirmed game input through normal frontend/stock launcher; a concurrent observer saw recognition but no transitions, so guest acceptance rests on the operator's observation. Original files/symlink targets survived; private backup remains. No permanent DLL/launcher override, image change or Wolf restart followed. Other games/reconnects and the original cause remained unqualified.

Two older beta sessions exhausted supervisor file descriptors. The [real-process regression](../../tests/integration/local/runtime/input/test_transport.py) and packaged churn smoke exercise retirement of exited-process pidfds except while a source borrows a pin, preserving live ancestry/PID-reuse guards. The correction is included in the historical published43 image. Bounded churn proof is not universal live-session stability.

The preceding pidfd-lifecycle image was removed from local and Wolf Docker stores only after immutable registry recovery was checked. Its recovery reference is `ghcr.io/dafrenchyman/batocera-gow-full-x86@sha256:ba080ad72cc85fe2f8b3a11116d888ee3f8e2f4d51a1219c243642e7a7666eb7`. [Disk-cleanup research](../completed/specs/batocera-v44-upgrade/research/disk-cleanup.md) records that scope. It is not current `latest` or permission to remove referenced beta images.

## Packaging decision

Docker BuildKit ADD dropped a stock file's xattr and directory timestamp precision in a fixture, so image construction uses unchanged metadata-preserving TAR bytes rather than ADD unpack/repack. The [original build record](../completed/specs/gow-full-x86/completion.md) retains that historical finding. Ordinary builds compose verified stock, dependencies, stable compiled support and a fresh project layer. [Ticket 08](../completed/specs/optional-image-debug/tickets/08-additive-image-layers.md) records the loaded configuration, exact layer reuse and focused packaged smoke for both selections. It does not measure build speed.

The [integration and diagnostics delivery](../completed/specs/optional-image-debug/completion.md)
records a separate full packaged runtime pass for both later ordinary builds.
The checks used the installed case inventory, no development-code mounts and
completed required visual review. They did not release or deploy either build,
and they do not replace exact-image qualification or physical Moonlight acceptance.

## Remote deployment and acceptance

The original **User → Batocera full x86 experiment**, runner `WolfExperimental`, remains a separate deployment selecting local immutable image `sha256:c0cf25d69864b56890011039336d207854578329c5adf33e53b933789a38aa19` and home `/etc/wolf/profile-data/user/WolfExperimental`. It is not the original43 beta or either new release app. The accepted transport image's registry recovery is `ghcr.io/dafrenchyman/batocera-gow-full-experiment@sha256:f52be2d9c6a8150cd7066f7504da8fa86550069c991bc7f83752f31e87e675a5`.

The [completed deployment](../completed/specs/gow-input-transport-deployment/completion.md) records exact transfer, local preparation and separately authorized stopped-service activation. Only that app changed; the two approved Steam/UI containers were interrupted and persistent state/unrelated profiles were preserved. The runner retains NET_ADMIN/SYS_NICE, adds SYS_PTRACE and uses private bridge networking and2GiB shared memory. No host helper, source mount or manual home bind was installed.

Historical startup preserved stock population, preconnected the Wayland bridge before privilege drop, prepared private X11/runtime state, used bridge NVIDIA GBM, filtered only absent forwarded hotkeys and waited for stock readiness. Session-scoped ALSA/Pulse and `ldconfig -X` kept stock links; architecture-selected CUDA preload survived Wine library-path replacement. Session sizing changed only disposable boot configuration and selected authenticated RandR output.

The [full-x86 history](../completed/specs/gow-full-x86/tasks.md#remaining-emulator-failures-and-session-sizing) and [troubleshooting](../completed/specs/gow-full-x86/research/runtime-troubleshooting.md) record rendered Dolphin, PCSX2, Xenia, RPCS3, RetroArch and xemu samples,720p/1080p observations and uncorked emulator audio streams. Those server streams are not heard client audio. Blood Stone's per-game color-buffer fix was not a global PS3 change. Blue Dragon reached Start against a mostly white background; graphics correctness remained unverified.

Launch **Moonlight → Wolf UI → User → Batocera full x86 experiment → Start**. Do not choose **Update** for this locally selected image. The operator accepted the emulator/shortcut paths tried, not every combination, controller hotplug, dialog readability, frontend quit or preference persistence. Historical cleanup preserved current/recovery images, inputs, all containers/volumes, unrelated cache and services; its free-space observations are not current admission or global-prune permission.

## Deployed stock shortcut transport

This older deployed image's default root PID1 supervisor wraps the entrypoint; frontend remains Cmd. It discovers application-descendant uinput through pidfds/creator descriptors, exposes exact event nodes and uses stock hotkeygen reloads. Only final stock output reaches the capability-free app-UID XTEST worker. Stock classification and Wolf fake-udev make the final keyboard discoverable; stock combinations, contexts, command actions and launch/cleanup remain unchanged.

Actual-image and native app-UID inspection verified root-owned nonwritable additive source/ancestors, no access/default ACLs and rejected application writes/creation. Native lobbies retained private PID/IPC/network namespaces, default seccomp and inspected capabilities. SYS_PTRACE and stale event-node/device-number reuse remain accepted experimental risks, not strict device-lifetime isolation.

The default frontend rendered the completed ES menu with NVIDIA RTX3090. All five stock receiver cases passed held input, pointer/button ordering, context switching, graceful source removal/recreation and command-on-release. Stock configgen launched FCEUmm with unchanged profile/mappings. Guide plus ES logical `b`, Xbox A for that mapping, visibly opened Quick Menu; Guide+Start ended the pinned emulator and launcher zero.

The first combined run timed out at receiver readiness. Isolated cases passed; requiring ready transport and complete container removal between cases preceded a full serialized pass on the unchanged image. The exact transient cause remained unknown. Owned lobbies/containers/diagnostic state were removed with Wolf and configured image unchanged.

Synthetic controllers and real X11 applications establish those scoped automated results. The separate operator report accepts the emulators tried, not universal shortcuts/hotplug. [Deployment completion](../completed/specs/gow-input-transport-deployment/completion.md) and the [original trial](../completed/specs/gow-input-transport-trial/completion.md) preserve these limits. [README flows](../../README.md#runtime-flow-on-wolf) were source-reviewed/rendered, and its app TOML was parsed against the deployed app without copying credentials or unrelated settings.
