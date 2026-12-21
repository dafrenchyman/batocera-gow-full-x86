# Research: Runtime mode, timing and provider proof contracts

## Question

Where should existing resolution, timing and renderer/provider checks live in the proposed shared case inventory, and what observations distinguish actual behavior from requested settings? A complete mapping must preserve the existing acceptance boundaries without converting every historical diagnostic into a new case.

## Context

[Exploration](../explore.md) owns accepted decisions and [the specification](../spec.md) remains Draft. [Completed-upgrade review](completed-upgrade-review.md#2-existing-useful-checks-need-explicit-ownership-not-more-ad-hoc-scripts) identifies the unresolved mapping. The completed upgrade is not being reopened. This note supplies engineering recommendations for parent integration, not implementation or new product policy.

Primary historical inputs are [ticket04](../../batocera-v44-upgrade/tickets/04-labwc-session.md), [resolution-adapter research](../../batocera-v44-upgrade/research/resolution-adapter-contract.md), [native-refresh consumers](../../batocera-v44-upgrade/research/native-refresh-consumers.md), [frontend resolution consumers](../../batocera-v44-upgrade/research/frontend-resolution-consumers.md), [ticket06](../../batocera-v44-upgrade/tickets/06-duckstation-qualification.md) and [provider attribution research](../../batocera-v44-upgrade/research/duckstation-protection-attribution.md).

## Method

Read the owning planning documents, completed review, cited contracts and maintained runtime modules. Used LSP symbols/references to locate startup synchronization, timing supplier/inspection consumers and DuckStation observations. No runtime experiment, remote action, build, test, lint or formatter ran. Historical results below belong to their cited records. Static inspection does not establish that a new image contains or passes the proposed adapters.

## Evidence

### Existing behavior and case placement

| Obligation                             | Existing behavior/evidence                                                                                                                                                                                                                                      | Recommended maintained placement                                                                                                                                                                                                                                                       |
| -------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Actual fresh mode agreement            | Ticket04 records720p60,1080p60 and fresh720p120. [Ticket10](../../batocera-v44-upgrade/tickets/10-v43-regression.md#final-same-source-delivery) records final43 frontend/MrBoom1080p60 and720p120.                                                              | Keep current default leaves and the Draft's `frontend/full@1080p60`, `frontend/full@720p120`, `mrboom/x11@1080p60`, `mrboom/x11@720p120` on both selections. Keep `mrboom/wayland` and its two mode recipes44-only. Groups are their feature group plus `timing`; `all` includes them. |
| Native command adapter                 | [ResolutionAdapter](../../../../../src/batocera_gow/runtime/resolution_adapter.py), especially `synchronize_startup`, `_execute` and `_selection`, performs real backend calls and writes separate outcomes.                                                    | One declared runtime adapter named `resolution-contract`, attached to44 mode recipes through the existing host coordinator. No equivalent `wlr-randr` requirement on43. Reuse43's authenticated X11 geometry/stock consumer checks instead.                                            |
| Timing ownership/restart/precedence    | [timing_default.py](../../../../../src/batocera_gow/runtime/timing_default.py), [session_timing.py](../../../../../src/batocera_gow/runtime/session_timing.py) and actual configure-only exercises distinguish persistent policy from argv-selected inspection. | The [system mapping](system-check-contracts.md) resolves this to `system/timing/ownership`, `system/timing/precedence` and `system/timing/refusals`, included in `system`, `timing` and `all`. Do not repeat the full matrix in native mode cases.                                     |
| Actual generated timing during a game  | `EmulatorProbe.native_display` reads the pinned actor's actual argv/cwd and calls `inspect_retroarch_timing`; disagreement refuses MrBoom readiness.                                                                                                            | Required evidence of each existing MrBoom mode case, not another independently passing timing test.                                                                                                                                                                                    |
| DuckStation provider/window provenance | Ticket06's final GL/Vulkan supplement obtains complete live brackets and joins actual mapped backing objects, source mounts and actor render FDs. The successful collector was private external machinery, not an existing maintained provider command.         | A maintained read-only `renderer-provider` host adapter on `duckstation/opengl` and `duckstation/vulkan`, sharing their actual actors and case outcomes. Preserve selected stock Qt platform and independent disposable states, rather than add a provider-only game rerun.            |

These are proposed names and ownership mappings, not claims that the dispatcher or adapters already exist. Group membership must be resolved in the single manifest, not a second inventory. Mode parameters are the fixed1280x720/60,1920x1080/60 and1280x720/120 recipes, not an arbitrary rate/resolution Cartesian product.

### Resolution acceptance must inspect operations and real state

[Runtime startup](../../../../../src/batocera_gow/runtime/runtime.py) calls native synchronization in `_native_client` before supplying timing defaults and launching stock consumers. Legacy startup separately selects the stock output before its timing supplier. Keep that early ordering. A late screenshot cannot prove that stock initialization saw correct geometry.

The native startup exception is deliberately narrower than ordinary modesetting. `ResolutionAdapter.synchronize_startup` accepts the supported single raw-refresh0 nested output, validates its scale/transform/adaptive-sync/position, and may issue one pixel-only `--custom-mode WxH` to establish actual producer geometry. Its independent readback must match producer pixels and preserve non-mode metadata. Ordinary `apply` does not gain permission to resize: it only forwards fixed-state current-mode/on/position/transform/scale selections and checks exact post-operation output equality. Unsupported output, size, rate, custom-mode or unrelated operations refuse before mutation. Producer metadata never changes.

Required `resolution-contract` suboperations should preserve this sequence and independently admit each reached result:

1. Retain immutable producer identity/dimensions/nominal rate and raw backend output before the operation. Current mode, resolution, refresh and concrete list entry must parse and agree. Distinguish raw native0 from command-facing nominal60/120. Querying must not mutate output.
2. Exercise concrete current selection and AUTO through unchanged stock utilities. Retain actual backend argv/status, adapter receipt stage/result, and raw independent readback. Raw0 nominal selection must translate to the actual existing inner mode without forwarding an invented nonzero backend mode.
3. Exercise supported refusal controls for wrong dimensions/rate and the existing absent-output AUTO-masking control. Require the intended validation/refusal, no mutation call for prevalidation refusal, unchanged actual output and unchanged producer. An unrelated timeout is not a passing refusal. Stock AUTO's exit0 can conceal backend failure, so it is never the sole acceptance predicate.
4. Exercise stock pixel-area cap and real `prepare_resolution` set/readback/restore through the installed unchanged launcher implementation. Retain original token/state, cap/target, observed state at the yielded preparation boundary, operation receipts and final restore/readback. The default1920x1080 cap compares area, not independent width/height limits. Cap entries in `listModes` are constraints, not extra advertised modes.

[Frontend consumers](../../batocera-v44-upgrade/research/frontend-resolution-consumers.md#launcher-default-current-maximum-and-explicit-modes) specifies the real branching. Within-cap `default` may perform no backend write and require no restore; exact-current token can also avoid switching. A `max-WxH` target can reach set/restore even when dimensions remain unchanged. An unequal explicit target can mark restore necessary after a refused setter. Restore starts only after the preparation context yields, and stock suppresses restore exceptions. Therefore entry/exit0 alone cannot prove restore. Assert the path actually reached and its state, not an unconditional invented resize cycle.

A lower cap that cannot fit the sole fixed session mode must fail honestly. Do not invent an alternate mode, silently shrink the producer or acknowledge a successful lower framebuffer. Use existing confined representative cap/refusal controls rather than add1440p/4K runtime acceptance. [Recorded real-tool supplements](../../batocera-v44-upgrade/research/emulator-qualification.md) already exercise caps and actual stock set/restore inside original scenario deadlines. Their existence does not justify replacing actual backend readback with a synthetic command recorder. A recorder remains useful only for status/parser failure regressions.

### Persistent timing policy is not a runtime timer

The three system timing leaves migrate the existing semantic controls, not the private driver's incidental test count:

- An absent global key is installed from a producer receipt. Unchanged project-owned assignment follows a later fresh producer; repeated same-rate startup is stable.
- Initially present user keys remain user-owned even when numerically equal. Edited or deleted owned keys relinquish ownership permanently. Identical-byte rewrites cannot be distinguished from unchanged assignments.
- Unsafe ownership/journal/filesystem state and unmanaged reused generated timing refuse before writes. Retain relevant before/after bytes and metadata privately, not whole-home dumps.
- Exercise actual installed stock configuration generation with explicit global/system/folder/game values, reused generated configuration, explicit configfile and ordered appendconfigs. Preserve user bytes and actual precedence. The historical117/115/113/99 values are discriminating fixture examples, not required product values.
- Preserve the current scoped-generation admission rule and its limits. Matching whole generated copy plus current explicit scoped policy is value-based attribution, not proof of human intent; changing both to a matching value cannot be detected as an edit. No new provenance service follows.

The supplier now runs on both startup routes despite its module's historical v44 description. Use the selected stock Python and generator for each release. The prior exact44 configure exercise does not establish an equivalent43 result by inference. Native mode cases establish actual current producer/configuration agreement; device-free generation establishes ownership/precedence only.

`inspect_retroarch_timing` reads actual main and ordered append files. It refuses agreement for ambiguity, unreadable files, includes, absent assignments or unsupported numbers. Its conclusion is limited to that selected stack, not final in-memory automatic runtime overrides, menu changes, measured cadence or game speed. A preserved user override may disagree with producer timing; report that observation, never overwrite user policy to make the check green. Existing generated-path qualification still requires agreement for its controlled fresh state.

Keep all execution limits separate from nominal display refresh and configuration ownership. Existing [host Budgets](../../../../../src/batocera_gow/host/native_integration.py) defaults are call15, create30, startup120, scenario180, evidence30 and cleanup90 seconds, with poll0.5 and renewable lease10. Preserve selected effective caps and per-call remaining-budget enforcement. [EmulatorLifecycle](../../../../../src/batocera_gow/runtime/emulator_lifecycle.py) defaults are render/startup40, live-before-chord2, exit15 and poll0.05 seconds; MrBoom retains exit10, including its completion facts. The resolution backend call itself remains bounded at8 seconds. Additional collection must fit the owning existing deadlines, not add grace or reset clocks.

[Approved selected-Xenia accounting](../../batocera-v44-upgrade/research/emulator-qualification.md#ticket10-approved-accounting-correction2026-11-30-1932utc) is exact: each fresh/cold phase has preparation60 seconds from phase entry including launch. The first fully validated original actor pin starts the unchanged40-second render deadline, before backend identity/first-use operations. First-use time consumes render budget; callback return/readiness/recovery/repeated pins cannot reset it. Missing/stale/future/nonfinite clocks and original actor loss/replacement/death refuse. No observation begins after expiry. The180-second host scenario, cleanup/input/lease bounds and other emulator rules stay unchanged. The qualification-only first-use helper retains its separate ten-second guard; later success does not explain the accepted UNKNOWN historical timeout.

### Renderer, provider and device evidence

[DuckStation wrapper](../../../../../src/batocera_gow/runtime/duckstation_wrapper.py) reads final generated renderer settings, applies live X11 visual discovery only for OpenGL on a non-Wayland route, then execs the absolute stock executable. Vulkan and native Wayland do not acquire the X11 correction or a renderer fallback. Proposed debug events can expose selected platform/renderer and correction applied/skipped/refused. They cannot prove active rendering.

[EmulatorProbe](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py) separately binds the live actor's owned backend-log inode and verifies the actor opened it. Buffered renderer records are read after ordinary emulator/launcher completion. Required final active backend is OpenGL/OpenGLES for the GL variant or Vulkan for Vulkan. Preserve the selected/active distinction and bounded pinned log bytes before cleanup closes the descriptor. On44, live Qt Wayland plugin/environment and active surface observations are required; foreign-toplevel provides no authenticated PID/window join. On X11 retain actual authenticated window/screen/visual and applicable live EGLConfig native visual/protocol evidence. A title or environment variable alone is insufficient.

The recommended provider adapter migrates ticket06's final method, not its failed early shortcuts:

| Source                            | Required observation and acquisition moment                                                                                                                                                                             | Limit                                                                                                                                                                 |
| --------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Owned actor                       | Pin selected stock `gameStart` ancestry/media/executable, kernel start/pidfd and namespace identities before sampling. Distinguish helper `-version` actors from the actual selected game.                              | Bare executable/name lookup can be ambiguous. Refuse, do not select the first match.                                                                                  |
| Actor mapped objects              | Join relevant maps device/inode to followed map_files and actor-root backing objects, preserving stock and injected objects separately.                                                                                 | Mapping establishes loaded objects, not which implementation executed each rendering operation or exclusive driver use.                                               |
| Actual image/injected source view | Resolve aliases component by component within the actor namespace, including absolute symlinks; match required regular provider objects to actual injected source objects and retain mount provenance.                  | A broken optional alias is not a missing required mapped implementation. A host-root ENOENT cannot identify a broken in-container provider. No custom content hashes. |
| Actor GPU device and host         | Inspect actor character-device render FD rdev and join major/minor through host sysfs to PCI/model/vendor/device/bound kernel driver; retain actual kernel/firmware observation and selected injection source identity. | A host render node existing is not proof the actor opened it. Multiple device/provider objects remain explicit ambiguity, not exclusive-use proof.                    |
| Active-output boundary            | Retain last complete live sample ending before normal before-chord publication and first complete live sample beginning afterward, correlated with the same actor's final renderer/input/exit report.                   | Passive brackets are not atomic barrier snapshots, cannot exclude transient changes, and must not hold actors or delay input waiting for observer ACK.                |

Ticket06's final observations join eight GL and seven Vulkan injected objects while stock615-named objects coexist with570-named injected objects and a570.195.03 kernel/firmware observation. Those counts are historical, not new gates. Filenames are not driver identities. The method supplies observed provenance plus real render-device correlation, not exclusive active-provider attribution. No stronger atomic/exclusive gate or invasive instrumentation is authorized.

Only reuse other provider evidence already required by the existing case: frontend actual hardware/device and native/X11 observations; libretro/MrBoom pinned core, actual GL context/backend/window and geometry; xemu's selected backend identity, authenticated compositor and documented native window limits; Canary's actual selected Windows actor/backend/guest observations. Their existing owners remain authoritative. Do not clone DuckStation's full provider bracket into every emulator or add a new standalone GPU survey. Host provider preflight does not replace actor observations. Neither source pins nor version-like filenames establish exact binary identities.

### Collection and failure semantics

Before actor/window disappearance retain live identity, original authenticated window, backend log descriptor association, adapter receipts/readbacks and reached failure operands. Start exact-owner bounded console/events observation before container creation when necessary to preserve early failures and terminal exit/OOM/Error facts. Do not depend on Docker's limited historical event replay or inspect an already removed actor to reconstruct proof. Finalize buffered renderer output after ordinary completion but before teardown discards handles. Preserve payload, child exit, pipe EOF and collector settlement as separate facts.

The integration baseline with verbose debug off must retain declared-required operation/stage/cause, expected/observed operands, original bounded attributed output, process/window/device facts and available failure screenshot. Debug-on adds bounded internal wrapper/startup/adapter decision detail through the shared policy; it does not activate required evidence, change modes/deadlines, hold actors or repair failures. Keep raw private outputs separate from public-safe events.

For every reached stage, missing required provider/readback/restore/log/capture evidence fails integration acceptance, even if observed behavior passed. Retain behavioral, diagnostic, cleanup and review outcomes separately. A collector acquisition failure is not an emulator/driver failure. Evidence not due because launch never began is not fabricated or required retroactively. A prerequisite missing before actions is blocked; unsupported release routes are inapplicable. Optional supplemental observations may be unavailable without failing behavior, but cannot support the claim they missed. Required screenshots awaiting content judgment remain visual review pending.

Preserve the exact [legacy terminal exception](../../batocera-v44-upgrade/explore.md#open-questions). Exact-once/focus/held-release assertions remain required while consumers are live. Deliberate destruction of the required legacy final creator instead requires associated creator death, final-device withdrawal, bounded ordinary application/consumer shutdown, authority revocation and independent absence/cleanup. `held_release: unobserved` is allowed only for that terminal shutdown with those independent predicates. Never claim delivered release, hold the runtime alive, require a receipt before SIGTERM or generalize this exception to native44/live withdrawals or ordinary game exit.

## Findings

Existing mode leaves own actual mode/renderer behavior while declared adapters supply shared observations. Timing ownership/precedence/refusals belong to the mapped system leaves, not another mode grid. The user selects required DuckStation provider evidence on both43.1 and44, acquired from actual GL/Vulkan actors before teardown. The retained method proves bounded provenance, not exclusive driver use.

No new mode, emulator, third-party service-change case, ES-navigation API, timing policy or runtime experiment is needed to close this mapping. Exact final adapter implementation and evidence declarations remain unverified.

## Dead ends / failures

- Query suffixes, requested dimensions/renderer and stock AUTO exit0 do not establish successful apply or framebuffer state.
- A within-cap default game launch does not exercise an actual setter/restore branch. Preserve separate confined stock-context coverage.
- After-exit PID/name/path sampling loses original ownership and backing-object facts. Later successful runs cannot diagnose destroyed historical actors.
- Early provider collection stopped at loader mappings, mistook host-root alias failures for missing sources and observed no actor render FD. The final bounded method corrected those acquisition errors without changing application behavior.
- No unrelated Steam/cache writer observation or service/infrastructure mutation becomes suite scope. Its historical inconclusive attribution is independent of provider acceptance.

## Reusable artifacts

Reuse the maintained resolution outcome publisher, `ResolutionAdapter`, startup ordering, timing supplier/journal and read-only selected-stack inspector. Reuse actual stock configure-only controls, existing emulator lifecycle/owned process pins, DuckStation pinned log handling, private artifact publication and strict case consumers. Ticket06's final actor/source/render-FD bracket is a collector migration recipe, not a supported private-script interface or permission to rerun it.

## Decision impact

Recommend the named case/adapters above and declare bounded required evidence with the existing shared runner. This closes engineering placement without broadening the supported mode matrix or promising exclusive GPU attribution. Parent owns changes to exploration/Draft.

Resolved by the user: mapped-source/actor-render-device brackets are mandatory for both DuckStation renderer leaves on both retained releases, alongside existing active renderer/window evidence. They share the same actual runs and unchanged deadlines, with no actor hold or privilege expansion. Known unavailable prerequisites block; required acquisition failure after the relevant stage fails diagnostics. The completed record establishes the stronger bracket on44, not historical43 success; implementation must prove43 acquisition. Do not substitute filenames or silently lower the requirement.

## Follow-up questions

No consequential product question remains. Required cross-release provider evidence is selected; fixed mode translation, ownership preservation, stage caps, the legacy terminal exception and selected-Xenia accounting retain their explicit owning contracts. New installed adapter execution and43 acquisition still need implementation evidence.

## Parent receiver exit before input

In Wolf development run `d4d83f8c34da4237b579d82328a52bd2`,
the retained LabWC log showed Python's `ModuleNotFoundError` and the
primary child exiting 1. LabWC itself exited 0. The error applies to
the shared [parent dispatcher](../../../../../src/batocera_gow/runtime/integration.py),
before either Wayland or X11 receiver starts; it does not implicate
either input protocol. Starting Python with `-m` from the session
directory did not put the installed package on its search path.
The [fixed installed script](../../../../../build-assets/runtime/parent_input_probe.py)
uses the same entrypoint convention as the emulator probe and does not
depend on cwd or an injected `PYTHONPATH`. Both real keyboard leaves
passed in development with that change.

## Missing libretro core does not force a stock launcher refusal

Packaged v44 Wolf run `be8cd33b3f944926a4267f3146ae8967` passed exact-image
preparation. It did not pass `mrboom/x11/refusal/launcher-error`. The pinned
launcher's private output records the requested nonexistent `-core`, then
the stock warning that it was falling back to `mrboom`, and finally
RetroArch loading `mrboom_libretro.so`. The in-image report timed out at
ordinary emulator discovery; it did not observe the expected refusal.
The source of the fallback is the installed
`batocera_launch_libretro/emulator.py`, which retries the stock default
before checking whether the core's info file is installed.

The host also observed an independent withdrawal race in that run. The
original PulseAudio reply named the owned lobby's default pair while the
endpoint and module replies already showed `auto_null`. The bounded second
snapshot was healthy and the owned container had stopped, but the lobby
was still listed. The existing gate did not admit it. Later owned cleanup
settled. Neither a healthy second read nor later cleanup proves a launcher
refusal.

Both exact installed stock interpreters were checked in separate
networkless, read-only containers. The 43.1 `configgen.generators`
lookup refused an unknown emulator with `BatoceraException` and no
generator. The v44 `batocera_launch.emulator.Emulator` class lookup
refused it with `UnknownEmulator`, declared exit code 203. Both installed
configuration readers honor an explicitly supplied `-emulator` argument.
These checks exercise lookup only, not the full launcher lifecycle or its
actual process exit status.

Follow-up: invoked both original stock launchers directly in networkless,
read-only containers with disposable configuration and the same unknown
`-emulator` and normal `-core mrboom`. Legacy initially stopped before
lookup because the fixture lacked `PYSDL2_DLL_PATH`. With the stock SDL
library directory set, 43.1 emitted `No generator found for emulator
gow-native-absent` and exited 250. v44 emitted the stock `UnknownEmulator`
exception and exited 203. These outcomes establish the launcher error and
exit at this fixture boundary. No Wolf session, emulator readiness,
runner admission or production startup was exercised.

The [approved contract](../spec.md#shared-case-inventory-and-command-interface)
uses the unknown `-emulator` for the existing libretro cases. Keep the
case IDs, selected media and core. A fallback, discovery timeout or
forced teardown is not refusal evidence.
