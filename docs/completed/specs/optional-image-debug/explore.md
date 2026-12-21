# Explore: Testing workflow and optional image diagnostics

Parent epic: None

Related work: [Batocera v44 upgrade](../batocera-v44-upgrade/spec.md). This specification does not amend that delivered contract. [Completion](completion.md) records the delivered workflow and its verification; the discussion below preserves the decisions that led to it.

## Initial direction

### User intake and authorization

The user reported that temporary logging helpers and repeated image rebuilds waste time. The initial request was to discuss diagnostic capabilities shipped in the ordinary image and enabled only as needed. That discussion did not authorize implementation, builds, deployment, Wolf configuration changes or Git operations.

A shipped collector can be activated without rebuilding. A new observation that needs code absent from the installed image can still require a rebuild. The real v43.1 evmapy correction recorded during the upgrade was a product change, not a logging-only change.

### Revised goal: improve test development, not just add a flag

The user clarifies that debug mode enables selected logging/collection while tests retain their existing launch methods; frontend-navigation coverage is not the requested change. The goal is fewer one-off tests and diagnostic-only images, less code modification merely to observe results, and removal of useless tests. Shared project debug logging is accepted alongside fast development-code iteration. Separately supplied code is for development; the user requires the final image to contain the intended runtime and integration scenario code for its last validation.

The user specifically questions `tests/assets/media/stock-es_systems-v43.1.cfg` and `stock-es_systems-v44.cfg`, repeated distribution/file checks after official-image hashing, and whether the 80% coverage floor encourages low-value tests. The user has accepted removing the numerical coverage requirement in favor of behavior and regression risk, with optional coverage reporting retained. [Testing workflow intake](research/testing-workflow-intake.md) records the inspected consumers and separates useful behavior checks from snapshot/count reconciliation, input integrity and output preservation.

### Existing implementation and reuse

- [Repository layout](../../../standards/repo-layout.md#final-batocera-image) establishes that the whole maintained runtime package and runtime assets are staged under `/opt/gow-full-x86`. Reusable collectors can therefore ship with ordinary images without a second diagnostic source tree.
- [`runtime/diagnostics/`](../../../../src/batocera_gow/runtime/diagnostics/) already contains maintained explicit emulator and transport probes. Their availability does not make every probe passive or suitable for automatic activation.
- [`native_diagnostics.py`](../../../../src/batocera_gow/runtime/native_diagnostics.py) exposes authenticated capture, inspection and frontend observation. Its `capture-failure` path calls the maintained Xenia bootstrap collector when original-launcher identity arguments are supplied. Existing private publication is a reuse candidate, not proof of a production retention policy.
- [`diagnostics/xenia_bootstrap.py`](../../../../src/batocera_gow/runtime/diagnostics/xenia_bootstrap.py) samples at most 64 KiB of the fixed default Canary log. Larger files retain the head and tail, with an explicit gap. The collector checks ownership/type, refuses unsafe path traversal, distinguishes missing/inaccessible/changed observations, and separates `xenia-failure-log-private.json` bytes from the summary. It reads an existing log; it does not enable emulator logging.
- [`test_xenia_bootstrap.py`](../../../../tests/integration/local/test_xenia_bootstrap.py) contains real process/filesystem cases for original-launcher pins, bounded private samples, missing/unsafe paths, concurrent append/replace/unlink and the actual failure-capture child. These tests were inspected, not run in this discussion.
- A targeted search of maintained source, runtime assets and README found no shared `GOW_*DEBUG`, `debug_mode`, `debug-mode` or `GOW_*LOG` switch. No unified debug policy is established by the inspected implementation.
- Host-side transfer, ownership, recovery and evidence collection remain separate responsibilities. An in-image switch cannot replace them.
- [Current application state](../../../current/app.md#rebuilt431-regression) and [upgrade ticket10](../batocera-v44-upgrade/tickets/10-v43-regression.md) own current image/native evidence. Source inspection here does not establish installation or native behavior in a newly built image. Do not copy a transient build status into the proposed feature contract.
- The current implementation already uses the same image with different container commands. [`image.py`](../../../../src/batocera_gow/host/image.py) configures `ENTRYPOINT` as stock-environment project startup via `startup.py -- entrypoint.sh`, with default `CMD` selecting `frontend.sh`. [`Coordinator.make_case`](../../../../src/batocera_gow/host/native_integration.py) overrides `Cmd` for receiver/emulator probes while preserving `Entrypoint`; `_validate_container_process` checks both. This supports extending the existing command-selection convention rather than inventing alternate container initialization.
- [`duckstation_wrapper.py`](../../../../src/batocera_gow/runtime/duckstation_wrapper.py) reads final generated renderer settings, applies its scoped correction where applicable and execs the stock emulator. [`xenia_wrapper.py`](../../../../src/batocera_gow/runtime/xenia_wrapper.py) checks Winebus before execing the selected stock launcher. These project-owned processes can emit internal decision facts an external collector cannot reconstruct reliably; they do not remain as emulator supervisors.
- [`ImagePackager.load`](../../../../src/batocera_gow/host/image.py) currently packages the complete preassembled root as one layer. [Development mounts and image layers](research/development-mounts-and-image-layers.md) distinguishes development overrides, a layered final image and a separate running sidecar. Docker can share immutable image layers, but this project's packaging/delivery would need changes to benefit; no speedup has been measured.
- [`NativeSession.prepare`](../../../../src/batocera_gow/host/native_preparation.py) already checks remote image presence, reuses the selected exact image or performs a bounded archive upload/load. `open_native_session` assembles configuration, SSH transport, reservation, artifacts and finalization. The current archive transfer is not layer-aware and ticket history records separate private continuous-stream drivers. Existing machinery is partial and must be consolidated/extended, not replaced with a second orchestration framework.

### Concrete scenario, fixture and artifact research

The [runtime scenario inventory](research/runtime-scenario-inventory.md) identifies the reusable current baseline: frontend/display checks, v44 keyboard challenge, five receiver bodies, release-specific destructive transport proof, nine emulator variants and owned cleanup/health barriers. The emulator variants cover NES, SNES, Mega Drive, Atari2600, DuckStation OpenGL/Vulkan, xemu, MrBoom and Canary. The v44 parent keyboard/pointer suite remains separately orchestrated today; consolidation must preserve actual producer/consumer proof without shipping host pytest/compiler machinery inside the app. Run-all includes every applicable defined runtime integration case and test variant, not every advertised stock catalog mapping.

Current media absence and prerequisite control flow do not fully implement the accepted blocked/incomplete policy: focused smoke can succeed with `skipped-no-media`, while some pre-case refusals abort the serial loop. Migrate behavior and callers deliberately rather than renaming a report status. Existing visual acceptance includes content judgments for MrBoom/Canary and v44 xemu; frontend UI snapshots also require explicit disposition rather than automatically recognized menus. Source inventory establishes these requirements, not current installed success. The user requires all applicable defined variants in run-all, including routes previously treated as optional focused tests. Accepted: report successful automated checks separately from `visual review pending`; an operator or agent may review the retained captures. Required pending review prevents claiming complete successful validation.

Accepted catalog-source/test-simplification approach: retain both full stock catalogs for their live host consumers and compact per-release compatibility checks. Use small representative fixtures for isolated parser/selection rules, remove redundant count assertions and research-JSON synchronization gates, and retain meaningful private-selection, no-reroll, companion/read-only and stock-overlay regressions. The [behavior-based test audit](research/behavior-based-test-audit.md) identifies these consumers and boundaries. Migrating host declarations to the selected image first is not selected for this effort; deleting real inputs as test-only fixtures would break consumers. Do not weaken stock admission merely to make small fixtures load.

The [artifact lifetime review](research/artifact-lifetime-and-limits.md) identifies existing owner-only, exclusive, durable per-run publication. Its reader bound and individual Xenia sample bound are not aggregate run/history limits; closing the artifact publisher does not retire evidence. Define bounded private retention, original-source log growth and full-disk behavior separately from container/staging/build-cache cleanup. Accepted correction: losing explicitly required evidence fails integration acceptance, not merely incomplete validation. Preserve separate behavioral/diagnostic outcomes; conditional or optional absence must not become a fictitious emulator failure.

### Upgrade-ticket review: where repeated work comes from

The [ticket-stall review](research/upgrade-ticket-stalls.md) covers tickets01–11 and separates four causes:

- Missing original failure facts. Ticket10 assigned timing after the failing assertion and lost Xenia actors before an external observer could inspect them. Ticket05 lost root proof with container exit. Preserve bounded original operands and pre-stop evidence, not only a generic refusal followed by a later snapshot.
- Diagnostic correctness coupled to image replacement. Legacy/native credential assumptions, buffered-log readiness and optional-process inspection races changed shipped diagnostic modules, requiring normal rebuilds under the existing design. A flag alone cannot repair or update those algorithms.
- Repeated private host-driver failures. Receipt collisions, long socket paths, stale image/output globals, Mounts ordering and unrelated-family-state assumptions are host problems. More in-image logging will not fix them.
- Genuine product changes. Output bootstrap, stdin handling, production actor discovery, legacy seed ordering and keyboard/mouse ingress fixes still require installed-image proof. Not every experiment number denotes a new image, and no exact avoidable-build count is established.

Existing successful counterexamples matter: ticket06 added provider/console/event observation on the same normal image; ticket05 used focused mounted-source mechanics before packaging; ticket09 separated an external startup trace from installed modules. Reuse their useful behavior through maintained entrypoints rather than another parallel runner.

### How existing tests launch games

[`EmulatorProbe.launch`](../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py) validates saved media selection and starts the selected stock launcher with system, ROM, emulator, core and discovered controller arguments. It does not navigate EmulationStation to select a game. The user wants this launch method retained. Native cases exercise rendering and stock shortcut exit with an owned synthetic controller, not the frontend's game-selection path or physical Moonlight delivery. An EmulationStation command API is not needed to address the revised request and has not been investigated.

### Canary evidence gap on the exact resident v44 build

Strict saved `report --require all` on build `a68fb9dc839e4e12b4e619fbf79b365f` exited 1 with 104 passed and only `xenia/canary` pending visual review. The original passed automation, evidence retention and cleanup under the existing contract. The fresh and cold captures each show a publisher splash before input and the campaign menu with Sign In open after input. The retained review correctly declined to attest a controller response. This is not a rendering failure or evidence that Start was dropped.

The private evidence root is `/tmp/g13-final-resident.gcNBGtSb/v44/restored-qa.ppuR1BqA/additional-media/`. `strict-composition/summary.json` records the verdict; `visual/xenia_canary.{sources,judgments,refusal}.json` identifies the exact original captures, both judgments and the refusal; `fresh-selections.json` resolves the private selection and original reports. The raw Windows SDL observer streams contain mapped Start and its raw button down/up on the recognized controller after A/left-X had returned to neutral. The PNGs bracket the whole mixed sequence. The raw records answer whether the observer saw Start, not whether Start opened Sign In. The [earlier reviewed case](tickets/13-duckstation-provider.md#2026-12-15-1813-utc) showed a settled Press START title before and a Sign In dialog after for a different selection. It cannot establish the response for the pending selection. The matching additional-content refusal runs retain their own results and prove only their declared refusal boundaries.

[`EmulatorProbe.xenia_guest_input`](../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py#L4274) waits 15 seconds, captures, discovers Windows SDL, runs A/left-X then Start with releases, and captures again. Live, active, nonblank rendering is not an actionable guest screen. The [Windows reducer](../../../../src/batocera_gow/runtime/diagnostics/xenia.py#L187) establishes A/left-X/release, not isolated Start plus guest response. Exact replay supplies the same media to this same recipe; it does not expose a new observation or input boundary. [Ticket 05](tickets/05-shared-integration-runner.md) owns the installed producer and [ticket 16](tickets/16-saved-case-review.md) owns admission of whole cases and review of exact original bytes. Re-parsing Start, appending or replacing PNGs, or transplanting a different title's review cannot complete this original. An unmodified run could satisfy the existing contract if its own original frames unambiguously showed the response, but replay does not guarantee that and cannot produce the proposed isolated evidence. No reroll or repeat-until-good run is proposed.

The [later operator review and strict report](tickets/13-duckstation-provider.md#2026-12-21-0630-utc)
accepted the original case under the unchanged contract. The operator identified
Sign In as a title-specific response to Start, alongside the retained raw and
mapped SDL edges. The captures alone do not isolate Start's effect. The earlier
refusal remains unchanged.

### Historical approach and constraints

The [completed modernization exploration](../repository-modernization/explore.md) records a temporary fixed-schema startup recorder and a private application-to-root relay. A local exec/privilege-drop experiment exposed a capture blind spot: the dropped application could not write the root-only artifact. The recorder/relay were subsequently removed; the diagnostic run did not identify the intermittent cause. This is evidence that privilege transitions and container lifetime matter, not authorization to restore that recorder or relax ownership.

The intake carries these boundaries forward for design discussion, without treating agent recommendations as new user approvals:

- One maintained codebase for retained v43.1 and v44-v3, with each stock interpreter and display path supported.
- Official image in, additive project image out. Preserve complete stock payload, stock mappings/configgen and production userdata.
- No custom hashes/fingerprints of project code, logs or generated artifacts. Official input checksums and intrinsic OCI identities are distinct.
- No mandatory startup behavioral self-test. Ordinary launch validation and actionable errors remain.
- No unbounded retention, raw key/input recording, raw environment dumps or automatic public upload.
- Merely enabling diagnostics must not inject input, change renderer, hold processes, restart or recover a session.

## Decisions

Only planning is authorized. Accepted product choices are recorded below. The Draft supplies technical names, interfaces and bounded defaults for review; these are proposed implementation contracts, not claims of installed behavior or additional product-preference questions.

### Startup-only activation

The user accepts restarting Batocera to enable or disable debug mode and rejects live activation as unnecessary complexity. Read the selected policy at application-session startup and keep it fixed for that session. No live toggle or next-emulator-launch control is required. A restart means a fresh Batocera application session/container, not merely reconnecting Moonlight or restarting only EmulationStation. This choice does not require restarting the shared Wolf service.

The Draft selects startup `GOW_DEBUG=0|1`, environment propagation and malformed-value refusal as the technical mechanism, with no competing persistent setting.

### Test-development direction

Accepted user requirement: preserve current test launch methods and investigate a simpler repeatable development workflow. Do not expand the work into frontend-navigation automation. Debug mode must not become a prerequisite for choosing a new launch path.

The user reports excessive one-off tests/images and questions coverage-driven tests. Coverage-policy removal, retention of real catalog inputs with simpler tests, and the layered packaging/development distinction are resolved below. None is implemented by this planning work.

### Stock launcher refusal control

For the existing libretro `launcher-error` cases, pass an unknown
`-emulator` to the unchanged stock launcher. Keep the existing case IDs,
media selection and applicability. Require evidence of the stock lookup
refusal and the original launcher's nonzero exit before emulator readiness.
A timeout or forced teardown is not refusal evidence.

The [packaged v44 result](research/runtime-proof-contracts.md#missing-libretro-core-does-not-force-a-stock-launcher-refusal)
rules out an invalid `-core`: stock resolves a replacement core and launches
it. Installed lookup checks rejected the unknown emulator on both releases;
the full launcher path still needs installed verification.

### Behavior-based tests without a numerical coverage gate

Accepted policy for the planned change: remove the mandatory 80% application-line floor and do not replace it with another numerical coverage requirement. Retain coverage reports as optional diagnostic information, not an acceptance gate or a reason to create tests solely to execute lines.

Judge tests by observable behavior, plausible consumer-visible failures and regression risk. Retain useful regression tests and real integration acceptance; removing the percentage does not authorize deleting tests indiscriminately or replacing runtime proof with input checksums. Historical author motivation need not be established to adopt this policy.

Implementation must reconcile the configured floor in `pyproject.toml`, coverage-gate consumers and applicable standards/qualification instructions so no hidden percentage gate remains. This answer authorizes recording the decision in exploration only, not changing current tooling, the Ready upgrade contract or its worker's gates.

The [coverage owner audit](research/behavior-based-test-audit.md#directly-found-mandatory-coverage-owners) identifies configuration, standalone checker, root pytest instrumentation/receipt hooks, qualifier execution and retained-review consumers, contract tests, active standards/lifecycle and current instructions. Removing one number would leave mandatory reporting/failure paths behind. Optional coverage reporting must not remain a renamed qualification gate; reconcile the existing approved upgrade contract through its owner rather than silently relaxing current worker requirements.

### Development iteration and final installed-image validation

Accepted direction, clarified by the user's final-packaging requirement: reuse an existing ordinary image during development and supply changed test/project code separately for disposable runs, avoiding a full rebuild for each iteration. Before final acceptance, package the intended project runtime, integration command and scenario code into the ordinary image and run the last validation without development-code mounts.

This supersedes the earlier interpretation that final qualification would depend on separately supplied scenario code. The separation is a development/repository testing workflow, not a permanent requirement to deliver test code outside the shipped image. Exact final scenario inventory does not imply shipping host orchestration, pytest, compiler tooling, private settings or licensed media.

Retain stock-launcher/input behavior and existing observation/root-receipt mechanisms. Explicit development overrides may shadow scoped project code without writing into the underlying image; exact mount scope and admission remain open. Do not replace stock Batocera files, expand application privilege or use production userdata. Mounted development results are mechanics evidence, not final installed-image acceptance.

### Coherent local and remote development snapshots

Accepted: the maintained development runner stages a coherent allowlisted snapshot of project runtime, scripts/assets and integration scenario code for each disposable run. Local runs mount their local snapshot read-only. Remote Wolf runs automatically upload the selected snapshot through the configured SSH transport to a uniquely owned server staging directory, establish appropriate ownership/permissions and mount it read-only before normal container startup.

Do not change a snapshot while it is in use. Each new iteration uses a new run-specific snapshot, not a continuously synchronized checkout. Exclude `.git`, private environment/credentials, virtualenvs, caches, generated image archives, unrelated diagnostics and operator media. Preserve selected image metadata, stock inputs/dependency closure and separate disposable userdata.

Stage/upload/mount/cleanup belong to the supported development runner rather than one-off scripts. Remove only proven-owned unused staging after settlement under applicable authorization. Final validation has no development-code mounts. The Draft specifies the coherent allowlist/layout/compatibility and bounded artifact/storage contracts; this does not authorize upload or execution now.

### Maintained host-side remote development runner

Accepted user requirement: streamline recurring code/image delivery and Wolf test execution into maintained reusable repository code. Agents should not have to recreate upload, image-transfer, launch, diagnostics or cleanup drivers for each feature. The ticket review supports recurring private-driver work, but some maintained image preparation/session operations already exist.

Extend the existing host runner/session/transport rather than adding a parallel runner. It should own selected-image reuse or required delivery, coherent development staging/upload, case/container/userdata allocation, focused/all scenario execution, bounded console/events and in-image diagnostic collection, local result/report paths, and owned cleanup/health checks. Use the same supported operations for agents and human operators.

Source-only development changes should upload only staged project code to reuse a compatible resident image. Image delivery must be one maintained path that supports the layered design, not copied private save/gzip/SSH scripts. Fix recurring transport, artifact-naming, resource-envelope and lifecycle defects in their maintained owners, with real producer/consumer regression coverage.

Accepted operator contract: one explicitly authorized development invocation performs prepare/stage/run/collect/cleanup for its selected target and owned resources. It does not permit builds, publication, deployment, service restarts, unrelated cleanup or global pruning. GHCR distributes published bases/qualified images; pre-publication tests use direct delivery. Invocation, failure and retention details are specified in the Draft, not a new runtime authorization.

### Reusable server helper and scenario invocation

The user asks whether code running on the Wolf host must select and invoke the desired integration test with its arguments, rather than agents generating that machinery repeatedly. Some of this exists: `SSHTransport.request` serializes a request as JSON and delivers maintained `native_remote.py` helper code through SSH; `Coordinator.make_case` supplies the case command, selected scenario/environment, mounts and isolated state through Wolf's runner. Do not describe all current invocation as ad hoc.

Consolidate this into the maintained host workflow: host CLI/settings select the target, image/profile, scenario and supported parameters; the constrained server helper performs owned staging/container/Wolf operations; the shared in-container integration command dispatches the selected scenario against actual project/stock launch paths and returns common results/artifacts. Scenario-specific test logic remains necessary, but transfer, argument forwarding, execution supervision and result collection must not be rewritten per scenario.

Use validated structured requests and argument vectors, not generated per-run programs or unrestricted root execution. Reuse existing SSH transport, native session, server helper and scenario entrypoints. The Draft defines the common selector/dispatcher/report contract; no second agent or network service is selected.

### Reusable stock bases and layered final images

Accepted design direction: produce a reusable stock base for each supported official selection, currently generic43.1 and44 x86-64-v3, then add stable required dependencies and changing project runtime/integration scenario code in separate layers. Keep one application container with the normal startup path; a runtime sidecar is not selected for this separation.

Create bases from verified official inputs while preserving stock files/metadata. Project edits reuse the corresponding immutable base rather than re-extracting stock. Recreate it when official input/base assembly changes. The Draft specifies base naming and stock/dependency/project boundaries under the accepted separate-publication/direct-test-delivery policy.

The large stable base is expected to dominate payload size, but no layer-size or speedup measurement has been made. Initial base availability on each test host still has a transfer/storage cost; changed dependencies may also be large, and integration execution time is unaffected by avoiding a build. Shipping only changed layers requires delivery that reuses existing base layers rather than serializing a full save archive on every run.

### GHCR delivery and separately published stock bases

Accepted package separation: GHCR distributes verified stock bases and, through separate release work, qualified final application images. Stock bases have their own package, not a set of tags in the application package. Pre-publication testing does not require GHCR.

The stock-base package is `ghcr.io/dafrenchyman/batocera-gow-stock-base`, with immutable build versions for 43.1/generic and 44/v3. Keep the existing application package, release identities and alias policies. For registry-based derivation, pin the exact verified base manifest digest rather than trusting a mutable selection tag. Bases are build inputs, not Wolf application entries.

Rejected: a third GHCR candidate package or mandatory upload-to-GHCR/download-to-Wolf round trip before testing. Development iterations upload coherent staged project code directly over SSH. For final installed-image validation, deliver the complete built image directly through maintained Wolf preparation and test it without development-code mounts.

Public stock bases remain subject to redistribution, source and publication checks and explicit authorization. Neither package may contain operator-supplied media/BIOS, credentials or personal userdata. Direct packaged-image delivery belongs to the maintained workflow, not private scripts. Rejecting a registry round trip establishes neither a transfer speedup nor incremental SSH layer delivery.

[GHCR research](research/ghcr-image-separation.md) explains package separation, digest pinning, visibility and provider limits. The [later live evidence](tickets/19-public-base-publication.md#2026-12-21-0125-utc) establishes public reuse for the two exact stock bases, within the limits below.

#### Ticket 19: Existing link and five-minute transfer windows

Accepted direction: use the existing connection; a faster uplink or another sender is not available. Keep the exact admitted 43.1/generic base and its immutable tag. A five-minute window is a client work interval, not a new GHCR upload session. Reopening the upload for each window would discard the offset; committing the pieces as separate blobs would change the image.

The [exact descriptor check](research/ticket19-ghcr-upload-paths.md#2026-12-19-exact-descriptor-reconciliation) found the 6,074,506,817-byte encoded `stock-000.tar` absent by digest. At the observed rate it needs about 20 minutes of payload transfer alone. In the [short no-commit probe](research/ticket19-ghcr-upload-paths.md#2026-12-19-live-resume-probe), the status read redirected and `DELETE` returned `405`. The [next no-commit probe](research/ticket19-ghcr-upload-paths.md#2026-12-19-five-minute-window-lifetime-probe) got the exact cumulative acknowledgment on the same session for the request sent at age 602.000 seconds. It used 64 KiB ranges about once a minute, fresh TLS connections and the same bearer. It did not prove survival through a long idle gap or the full attempt, larger ranges, credential renewal, recovery from an ambiguous response or commit. Cancellation again returned `405`. Neither probe committed a blob or manifest, and neither session may be reused.

<a name="ticket-19-proposed-publication-revision-not-approved"></a>

#### Ticket 19: Approved resumable publication revision

On 2026-12-19 the user approved five-minute work windows and originally capped the one expressly selected, maintained 43.1/generic stock-base attempt at 45 minutes. The user then raised only that total cap to two hours (7,200 seconds) on the existing link and target. Approval does not waive admission. Keep the documented GHCR limits, the local physical-layer cap, exact build/source/consumer admission and the default 600-second Docker publication route for all other attempts. The absolute registry deadline counts authentication, pauses, reconnects, blob and manifest writes, and readback or settlement. Use at most 24 consecutive five-minute windows. Limit each request to 30 seconds or remaining work time, whichever is less, with five seconds per window reserved for client settlement and a durable checkpoint. Do not start an effect that cannot fit or deliberately cut a range. The clock never resets on continuation. An expired or unverifiable deadline, including after reboot, refuses. The new budget is not a throughput or lifetime guarantee.

1. Use the existing Publisher, authentication, source/preflight and receipt owners under exclusive publication authority for this immutable reference. Pin the original config bytes and ordered DiffIDs, the exact encoded blob digests, sizes and media types, and the expected Docker schema 2 manifest bytes and digest before writing. Verify the seekable encoding against the admitted exact descriptor and retained TAR identity. Preflight remains read-only; re-admit source/image, tag and owned scratch before effects and reconcile the old attempts and registry descriptors first. Reuse only target blobs with matching digest and length. Admit at most one private seekable layer spool at a time, at most 10,000,000,000 bytes plus at most 16 MiB for config, manifest and checkpoint data; check the actual scratch filesystem's free bytes, inodes and quota before local preparation. The total permitted registry data-body bytes are the sum of the exact missing config and layer lengths plus one manifest length, charged before sending regardless of outcome. No repeated upload bodies, alternate encoding, mount, new session as fallback or image rebuild.
2. For each missing blob, open one empty `POST` and keep that session until verified commit or terminal stop. Send sequential `PATCH` bodies from the immutable local bytes with explicit inclusive `Content-Range` and matching `Content-Length`, using a target-proven chunk size that meets any advertised minimum. Require `202`, an exact cumulative `Range` through the requested last byte and a usable `Location` for the same session. Keep the latest validated HTTPS GHCR location and its opaque query unchanged. Never follow an off-origin redirect or send credentials to it. Atomically record a pending request before sending and then the acknowledged offset and location before sending another. The owner-only checkpoint binds repository, build, digest, size, deadlines and byte consumption; closing and reopening a client at a clean boundary resumes exactly at the last acknowledged byte plus one. Do not store a bearer or expose session locations in receipts or logs.
3. A timeout, `416`, contradictory range or crash with an in-flight record is not an acknowledged checkpoint. Stop writes. Within the original bounds, an authorized status read would have to independently prove the same session, exact accepted range and current location; only proof that the entire pending range was accepted permits continuation without replay. The observed redirect does not qualify. If the session expired, disappeared, or its offset or identity remains uncertain, stop without guessing, replaying or starting over. Settle the local client separately; attempt cancellation of only the exact session if granted and time remains. Unsupported or unconfirmed cancellation is remote cleanup unknown, not rollback. Preserve both historical `push-unknown` receipts and record the new attempt's original failure, acknowledged progress, local settlement, uncertain remote state and any independently verified commits separately. Do not delete committed blobs. Retire only owned local scratch after non-use is established; keep bounded private state while reconciliation requires it.
4. Send the whole-blob digest in one final `PUT`, with a nonempty final range only if verified for GHCR, and verify the commit by exact target `HEAD` digest and length. A lost final response requires read-only digest reconciliation; do not resend the commit. Before the single immutable manifest write, recheck every descriptor and freshly reconcile the tag under exclusive authority. Bind an existing exact manifest without writing; refuse a different manifest without overwriting. For a new write, read back the tag and digest-pinned manifest, verify exact bytes/digest, config and ordered encoded descriptors, and reconcile an uncertain result by reads only. Keep maintained exact-digest pull and config/DiffID binding, independent public visibility, and separately authorized anonymous exact-digest pull as distinct subsequent acceptance stages. A committed blob or manifest alone is not public acceptance. No 44/v3 push, candidate or application publication, alias, visibility change or deployment is part of this revision.

The user authorized one guarded production attempt on the existing link using the [observed 45-minute same-session and same-bearer result](research/ticket19-ghcr-upload-paths.md#2026-12-19-45-minute-exact-prefix-lifetime-probe), the [exact 4 MiB acknowledgment](research/ticket19-ghcr-upload-paths.md#2026-12-19-corrected-4-mib-range-and-timing) and the [empty whole-digest config commit](research/ticket19-ghcr-upload-paths.md#2026-12-19-live-range-and-exact-config-commit). Do not run a two-hour advance qualification or a deliberate idle test. Use the retained exact-path timing estimate with margin as a planning check, not as proof of sustained transfer. The 7,200-second hard stop is not a promise that the session or bearer will survive that long. Use one scoped bearer without relying on renewal, and stop before it cannot cover a bounded request or if GHCR reports expiry. Require fresh evidence that the config and the two smaller layers are already committed; only `stock-000.tar` may be sent if missing. No new probe, reuse of an old session, replacement session, blind retry or additional publication authority follows.

The [follow-up stopped while waiting for headers from the empty digest `PUT`](tickets/19-public-base-publication.md#2026-12-19-2308-utc), after exact acknowledgment of every range. The user approved a local-only revision: give only the empty whole-blob digest `PUT` a full 240-second slot, with five seconds reserved in the same five-minute window. Wait for the next original window if needed; refuse if no full slot fits or the bearer cannot cover it. Require timing evidence with room for the 240-second request inside the observed session and bearer lifetimes. Keep `PATCH`, any body-bearing final range, all other requests, and the hard 7,200-second cap unchanged. A longer wait does not prove that GHCR will finalize the blob. Reconcile uncertain commit by exact digest and length through HEAD only. Both live grants are spent; this change permits no live write, session request or replay.

Verify the revision through the existing [Publisher process/receipt seam](../../../../tests/integration/local/test_stock_base_publication.py), a small registry protocol fixture and controlled-clock logic tests. Distinguish no upload on failed admission; same-session continuation across a clean window; refusal after lost acknowledgment without independent reconciliation; clock and byte exhaustion; local settlement versus unsupported remote cancellation; ambiguous commit or manifest response with exact readback; descriptor mismatch; and tag collision. Local fixtures, live lifetime evidence and actual public reuse prove different things. Carry only the approved behavior into the Ready spec's stock-base and publication testing provisions and ticket 19's scoped resume and acceptance criteria.

#### Ticket 19: Approved exact 44/v3 extension

On 2026-12-20 the user approved extending the maintained route to stock-base build `0a54d6bd7e0b4e84a813a4ab53de5895` only. The ordinary Docker path cannot send the missing 9,366,742,223 encoded bytes in 600 seconds at the observed rate. Use the same five-minute windows, 4 MiB ranges, 240-second empty commit slot and 7,200-second hard stop. Do not reopen 43.1 or extend authorization to another build or to the application package.

Allow one guarded invocation only after fresh pull-scoped reads and exact-path timing for the actual missing descriptors. The user approved admitting and checking one blob at a time without advance proof that one bearer will last for the whole image. The 45-minute observations support each blob's projection, not credential expiry or sustained throughput. Keep the whole path, including staging, commits, binding and settlement, inside the original 7,200-second clock with margin. Stage and verify only the current blob, freshly check the registry with the same scoped bearer and honor any advertised expiry. A successful read does not prove future write authorization. Do not exchange or renew the bearer. Verify and durably record the exact commit before starting the next blob; stop on auth refusal or an unresolved write. The manifest still requires fresh verification of every descriptor. No extra probe, old session, status query, cancellation or blind retry is approved. Keep the separate single-use grant, journal and receipt. Public visibility and anonymous pulls remain distinct proofs. Use only a controllable exact stock-base Settings page without touching the user's tabs. Otherwise the package owner must act.

#### Ticket 19: Accepted stock-base-only closeout scope

The user accepted narrowing ticket 19 to the stock-base outcome. Keep the two exact immutable publications, matching manifest/config/ordered-layer bindings, independent public visibility, and anonymous digest-pinned pulls. Reuse the [recorded public proof](tickets/19-public-base-publication.md#2026-12-21-0125-utc). The daemon already held the exact images, so this proves anonymous access and identity, not a cold download of every layer. Keep local source and consumer preflight, provenance/role refusals, modeled alias-policy checks, recovery records and retained-consumer rollover proof. The [recipient directions](../../../../SOURCE.md#stock-base-recipients-and-operators) do not establish an exact official binary revision, source download or blanket license clearance.

The [recorded size and deadline checks](tickets/19-public-base-publication.md#2026-12-21-0145-utc) establish that the actual physical layers meet the 9,000,000,000-byte cap, the observed physical and encoded sizes are numerically below GHCR's published 10 GB per-layer limit, the ordinary Docker path retains its 600-second whole-push cap, and the exact guarded uploads stayed within their approved 7,200-second client bounds. GitHub's published ten-minute timeout does not say which interval it measures. Neither the client clocks nor successful uploads establish compliance with that provider interval or a general exception to it. Carry its scope as unknown, not as a failed stock-base outcome or a prerequisite to close ticket 19 under the revised contract. Preserve the old unchecked criterion and uncertainty; do not run another session to settle it.

Live application publication moved to separate release work. Local early preflight and modeled alias behavior stayed in scope; they do not prove live release behavior. The release owner must select the exact fully packaged and qualified image, satisfy independent operator gates, and obtain authorization for that image and its eligible aliases before publishing it unchanged. The spent base grants, composed records, resident runs and the completed v44 upgrade's publication do not supply that proof. When this scope was agreed, the [v44 Canary review](#canary-evidence-gap-on-the-exact-resident-v44-build) still blocked full packaged acceptance. Ticket 19 did not waive that gate.

In that review the user explicitly approved the [revised specification](spec.md) as Ready and authorized closeout of the existing ticket 19 on retained evidence. The original two unchecked criteria remain as history, with their separate dispositions. That approval added no tickets or new operational effects and did not authorize whole-spec completion.

### Technical feasibility and cutover constraints

[Implementation-boundary research](research/implementation-boundaries.md) identifies concrete packaging/staging work rather than a cosmetic Dockerfile reorder. Current packaging re-extracts/verifies stock and exports the whole root as one layer; it also adds SHARE seed and compiled artifacts after source staging. A complete-directory bind of today's source stage over `/opt/gow-full-x86` would hide those required image-provided files. The shared `output/runtime` stager also deletes its destination and is not safe unchanged for immutable concurrent run snapshots.

Recommended technical design: derive build/development input manifests from existing staging inputs, stage source once into a fresh owned per-run directory, preserve compatible image-provided seed/generated bindings/compiled artifacts, and generate the coherent scoped mount set rather than mounting an incomplete installation root. Validate selected release/CPU/display/interpreter/dependency interfaces; refuse incompatible snapshots instead of silently testing mixed code. Final validation still uses the complete installed image without code overrides.

Separate immutable stock, stable dependency/compiled content and changing runtime/scenario layers with metadata-preserving archive construction. Bind base verification to exact intrinsic identity; admit only permitted additions and unchanged necessary stock parent metadata. Reject protected overwrites/deletions/masking, whiteouts and unsafe traversal/links. Verify actual image composition. Preserve stock metadata guarantees rather than replacing them with ordinary COPY assumptions or project hashes.

Consolidate the observed bounded direct save/compress/SSH-load operation into maintained preparation/transport, preserving resident reuse, capacity/ownership guards, deadlines/byte bounds and exact loaded identity. Development code snapshots avoid this full transfer; an absent final image may still require it once. No speedup is measured and no custom incremental transfer is selected. Source/case/evidence inventories provide concrete inputs for specification design; exact schema/flags/byte budgets are technical decisions, not additional user preference questions.

The [cold v44 delivery investigation](research/ticket04-v44-delivery-deadline.md) found that capacity admission passed and a short Wolf SSH sample exceeded the required rate by a wide margin. The 300-second sender limit still expired before source EOF at 54.17 MB/s over the combined path. This limit covers Docker export, synchronous validation/compression and downstream backpressure. It is not a Docker-only deadline. Accepted revision: allow up to 600 seconds per concurrent save/compression and remote-load stage for cold full-image delivery, still under the 900-second whole-operation ceiling. Keep byte, capacity, exact identity, settlement and no-retry rules. This gives one instrumented qualifying attempt room to complete; it neither speeds delivery up nor identifies the slow stage.

### Base-specific verification reuse

Accepted policy for the layered design: official-input checksum, extraction and stock-file/metadata preservation checks belong to base creation or changes to that base/assembly process. Do not rerun these same base-only checks on every derived project image when its exact verified immutable base is unchanged.

Derived validation still confirms exact base identity and rejects added-layer overwrite/deletion/masking of protected content. Project changes retain affected behavior tests and final installed acceptance. The Draft specifies ordered-composition admission; reusing base proof does not reuse runtime success across changed project code. Current implemented gates remain unchanged.

### Shared integration command through normal initialization

Accepted invocation contract: use the same ordinary image and preserve its normal container `ENTRYPOINT` and application-session initialization. Override only `CMD` with one shared integration command plus scenario-selection arguments. Common diagnostic publication, result handling and cleanup are shared; scenario logic can change independently during development and is included in the final tested image.

Do not replace production initialization or use `docker exec` as the primary session-test launch. Separate top-level commands per test are not selected. The shared installed dispatcher still permits the accepted explicit lower-level system adapter, which declares its narrower proof and does not replace normal frontend/game cases.

### Automatic baseline integration evidence

Accepted: every explicit integration-command run automatically retains bounded startup/launcher logs, the failed condition and its observed values, relevant process/exit facts, and a failure screenshot when the display is available. Capture failure observations before cleanup destroys the owned actors, and preserve collected artifacts after test-container removal. No separate debug enablement or diagnostic-only rerun is required for this baseline.

This applies to integration, not ordinary gameplay. The Draft defines bounds, startup-failure host observation, private storage/export and collector-error handling. Unavailable facts stay explicit, not fabricated; collection cannot make failed behavior pass.

### Common phase-aware reports linked to project debug output

Accepted: every integration scenario produces a common stage-and-outcome report alongside its logs. Report the selected scenario, last-completed/failing stage, whether test actions actually began, original operation/cause and relevant observed values. Keep test outcome, diagnostic collection outcome and cleanup outcome distinct. A later cleanup/collection failure must not erase the original failure or turn a setup failure into failed input/gameplay evidence.

The user reiterates that invoking project code such as the DuckStation wrapper should enable its extra relevant output through the shared debug policy. The host runner selects that policy before startup and carries it into project subprocesses; wrappers emit internal facts, while the integration scenario evaluates those observations and actual behavior. Merely capturing stdout does not add missing observations, and a log message alone is not proof of successful rendering/input/exit.

Correlate the common report with bounded per-run/case project logs and artifacts using ordinary run/case identity, not custom code/log hashes. Reuse existing result/publication structures where practical rather than creating a general workflow service. Exact schema, event fields and debug variable spelling remain implementation-contract details to settle.

### Visual review and completion

Accepted: when a scenario requires visual content judgment, successful machine checks are reported as automated checks passed with `visual review pending`, not as complete scenario/full-validation success. Either an operator or an agent may review the retained captures and record the outcome against that run/case. Review evaluates the actual required game/menu content, not merely PNG existence or changed pixels. A failed automated check is not repairable by approving screenshots; missing required captures are unavailable evidence, not a completed visual review. This is a report/review workflow, not authorization to add automatic screenshot-comparison machinery or to require the user personally to perform every review.

### Missing required evidence is a failure

Accepted: failure to capture, retain, transfer or admit explicitly required evidence, including a required screenshot, is an integration failure even when the independently observed test behavior passed. Preserve the observed behavioral outcome and failed diagnostics separately; do not describe evidence loss as an emulator failure. Missing ROM/BIOS remains blocked/incomplete; an available required screenshot awaiting review remains `visual review pending`. Neither is equivalent to losing required evidence. This supersedes the proposed incomplete-only disposition for missing required evidence.

The [new ticket10 review](research/ticket10-missing-failure-evidence.md) covers only notes after the previous03:31 boundary. The05:36 checkpoint already failed correctly, but its host kernel-join catch discarded the exact exception/operation and its SDL stderr classifier cleared124 attributed unmatched bytes. A shared CMD/debug flag would not by itself prevent either loss; part of collection occurs in the host helper outside the application command. Historical missing facts cannot be reconstructed. The05:47 source-only correction retains typed kernel inspection and bounded private unmatched child bytes; no installed/native success is established by that handoff.

Accepted strengthening: every maintained failure boundary preserves original reached operation/typed error and relevant observed operands; bounded process-attributed original output survives classification refusal and cleanup; scenario evidence requirements cover actually reached success/failure stages and are checked through remote collection/local publication/final reduction. Required failure facts remain available with optional verbose debug off. Reuse existing drains, private artifact publication and real-boundary regression tests; no competing readers, broad dumps, new privileged service, classifier weakening or timing changes.

No design guarantees a discriminating observation for every unforeseen failure or survives every hard host/process termination. The enforceable guarantee is no silent success when declared required evidence is absent, plus focused regressions that preserve known failure facts end to end. Collection limits, truncation and full-disk refusal must be explicit rather than inventing complete evidence.

### Standards, documentation and future-test enforcement

The user asks whether standards/documentation must change and whether a future test could omit the new evidence rules. Current `docs/standards/general.md` already requires preserving original causes, protecting private data and behavior-based boundary tests; `docs/standards/python.md` already distinguishes run-level evidence/cleanup failures from passing test items. Ticket10 demonstrates that these broad statements do not automatically preserve collector-specific exception/output facts. Its mandatory80% coverage language also still conflicts with the accepted future policy.

Accepted: implement the evidence rules as both authoritative standards and shared runner behavior, not prose alone. Update the owning standards and test operations documentation together, including `tests/README.md`, root/current tooling instructions and affected lifecycle/workflow references identified by the coverage audit. Keep one authority per rule; agent/workflow instructions should link to it rather than copy another policy. Describe the new behavior as current only after it exists and has been verified. Reconcile existing approved upgrade gates through their owner.

Accepted: every maintained runtime integration case uses the shared definitions/runner and inherits baseline capture, attribution, private publication, evidence admission and result reduction. Case-specific requirements declare relevant success/failure-stage evidence; new cases must not manufacture an independent passing result while bypassing these checks. Migrate existing cases as well as new ones. This rule does not force unit/host tests into the Wolf runtime suite.

Accepted: focused public-boundary regressions demonstrate that dropped required captures/logs and discarded exception/unmatched-output facts cannot yield passing acceptance. Do not test standards prose, scan source for particular wording, add a coverage floor or build a large mock matrix as a substitute. Review must also assess whether declarations cover the case's actual failure modes: the runner can enforce declared evidence but cannot infer every fact a future implementation forgot to declare.

### Automatic evidence retention and expiry

Accepted: automatically remove successful reviewed bulky artifacts once no active qualification/publication needs them. Failed/unreviewed runs become eligible after a configurable default three days regardless of free space. Protect actual active operations, keep only necessary compact current reports and distinguish intentional retirement from lost evidence. Expired unreviewed material cannot support later acceptance. Automatic diagnostic retention is distinct from the separately accepted manual build-output/image categories below. No deletion is authorized during planning.

Accepted: no scheduled cleanup. Provide a manually invoked script under `scripts/` so the operator can clean old material without starting another test run. Use a thin `scripts/cleanup.sh` wrapper around maintained cleanup owners, following the existing shell-wrapper convention rather than creating a parallel deletion implementation. The user explicitly includes obsolete project build outputs and Docker images as well as owned diagnostics and unused test staging. Expose distinct categories and a preview before application; determine obsolescence from ownership, references and recovery roles, not age or name alone. Preserve current images/outputs, required rollback/reusable bases and release evidence, active resources, production userdata, licensed media and unrelated files. No global Docker prune, automatic image eviction, cache/Nix-store/registry cleanup or implicit remote authority follows. This selects manual invocation instead of scheduling and does not revoke cleanup already performed during explicit runner operations. Three days is diagnostic cleanup eligibility, not a promise of deletion while idle or a universal image-expiry rule. No script implementation or deletion is authorized during planning.

The user further requires keeping only images with a present working role, rather than accumulating unused historical test images. Retire proven obsolete local project images during authorized work; remote obsolete-image retirement requires target authority. Current deployments, active inputs, required reusable bases and actual required recovery remain uses, not obsolete history. The [image lifecycle standard](../../../standards/general.md#image-lifecycle) owns this rule; it does not add a scheduler or weaken the accepted reference/nonforce guards.

Accepted cleanup revision: reclaim eligible local output before explicit upload and local integration runs. Keep the manual preview/apply command and no scheduler. `scripts/upload-image.sh --retire-obsolete-images` is the explicit remote-deletion opt-in, scoped to the same separately authorized target and root. Reuse the guarded cleanup owners. On Wolf remove only exact project test images with freshly verified non-use, then recheck actual consuming capacity and refuse if it still does not fit. Without the flag, upload never deletes remote images. Preserve active inputs, current and recovery images, reusable bases, selection and qualification records, and unknown resources. A stale tag or capacity failure grants no deletion authority.

The uploader already streams gzip over SSH without a retained project gzip file. Docker may allocate its own temporary archives; the project does not own those paths. Use exclusive per-run directories for project-owned scratch and retire them when their owners settle. Reconcile interrupted or unknown runs before removal; never wipe shared `/tmp`, the Docker daemon's temporary root, or the checkout's `output/` as a unit.

The user asks whether all generated output can be deleted now that44 is released. Read-only inspection found required per-image build, qualification, recovery and publication records still stored locally. Retention remained deferred at that observation; this was not a fresh non-use scan. Publication does not relocate these local records into GHCR. A blanket wipe would discard required image-selection metadata and evidence. Preserve the necessary per-image records and prove unused resource references before retiring bulky data. The safety question does not authorize deletion or establish current mount/process/container absence.

### Wolf restart during authorized work

The operator permits necessary managed Wolf restarts during separately authorized work, even if sessions are active. This is operational policy, not an acceptance requirement for this testing spec. Native smoke already uses Wolf's Unix-socket API to start disposable lobbies on the selected resident image. It needs no persistent beta entry, TOML edit or service restart. Persistent catalogue registration is separate. Its prior failure while checking resolved service ancestry under `/nix/store` is not relevant to the socket-based launch path; stop the proposed validator change.

### Shared command does not replace runtime lifecycle correctness

The user reports another worker finding a legacy supervisor race: after a test deliberately kills the required hotkey daemon, teardown can be misreported as a startup-readiness timeout. Treat this as the reported runtime finding, not a newly reproduced result in this exploration. Ticket10 also records a distinct host-only pre-seed collector fix that does not require an image rebuild; these are different failure classes.

A unified integration command and uniform logs can retain original phase, required actor/exit cause, readiness status and cleanup outcome, but cannot automatically fix supervisor code or prevent every race. Production startup/supervision begins before the selected integration `CMD`, so an application-command dispatcher alone is insufficient.

Required design consideration: share explicit lifecycle/diagnostic boundaries and preserve the original failure without replacing it with a later generic timeout. A deliberate required-process withdrawal can still cause ordinary production shutdown; tests must observe the actual release/shutdown contract rather than disable supervision or treat every daemon death as expected success.

The planned development workflow should permit the changed project supervisor and diagnostics to be staged before creating a disposable container, then exercised on an existing verified base without a full-image rebuild per revision. Final acceptance still packages the corrected code and runs without development overrides. Layered packaging makes that final project-code build incremental only when assembly/verification/delivery reuse is implemented. Uniform command naming alone provides none of those savings.

### Post-Draft ticket10 review: new gaps versus repeated costs

The user requests another review before approving the Draft. [Early follow-up](research/ticket10-followup-early.md) covers the new06:45–20:28 history; [late follow-up](research/ticket10-followup-late.md) continues through the recorded next-day08:36 local85 retirement. These fixed review boundaries do not monitor or qualify the active worker. Primary receipts confirm that later successful runs do not explain destroyed historical failure facts.

Repeated private drivers, full-root builds/streams, discarded exceptions and coarse failure categories reinforce the existing maintained-runner, staging/layering and required-evidence decisions. They do not justify another framework or a claim that every build was avoidable. Real hotplug corrections, exact-image/runtime acceptance, ownership checks and actual operator sign-off are necessary work. The large focused test counts that missed an actual producer shape demonstrate why coverage and fixture counts are not substitutes for real producer/consumer contracts; they do not establish authors' motives.

The user accepts adding the five reported improvements to the Draft: maintained host execution context, nested-operation/lifetime evidence, reliable partial failed-report handling, pinned causal replay with consuming-context preflight, and maintained validation of compatible saved results. This authorizes revising the Draft, not implementation or Ready status.

- Make host execution context part of the maintained invocation: actual qualified interpreter/package import context, working directory, short owned temporary paths, effective child umask, identity, mount execution policy and PID1/adopted-child reaping where relevant. Explicit0700/0600 evidence permissions must not imply a global0077 application/test environment. A device-free fixture that changes those conditions cannot stand in for normal initialization.
- Name nested suboperations and preserve last entered/completed operations, already obtained actor pins, deadline owner/start/remaining budget, partial output, actor exit and pipe EOF before later fallible work. Successful helper JSON, helper exit, EOF, observer readiness, target actually observed and observer settlement are different facts. No competing pipe reader, extra privilege, lifetime hold or automatic deadline increase follows.
- Failed reports must survive legitimately absent later-stage fields such as selection or `xenia_sessions`. Preserve a private-safe original refusal reason and reached-stage facts; do not replace a `MediaError` with a serializer's `Expected an array`. Passed reports remain strict. This is a concrete additional regression for the accepted evidence rules.
- Causal replay must bind the original private selection before actions. One private driver omitted reproduction and tested different eligible content; that was additional-content evidence, not a matched comparison. Preflight must validate the saved record in the actual consuming mount context. Stale identities remain refused unless an explicitly approved new-input operation is selected.
- Further research recommendation, not additional accepted scope: use transactional ownership/rollback for any run-created BIOS view, preserve source and rollback errors separately, and record packaged-runtime versus host-only/fixture-only source disposition. A real packaged import relocation invalidates old final-source proof; a later host serializer change does not change the baked image.
- Further research recommendation, not automatic cleanup authority: explain capacity with exact replica, last-binary, rollback and historical-evidence roles through read-only preparation reporting. Logical Docker Size is not measured reclaim and compact records are not binary recovery. Diagnostic expiry does not grant image eviction. The shared supervisor's restart blast radius belongs to the activation owner.

Accepted saved-result validation: maintained read-only validation/composition of explicitly named complete settled cases for the same immutable packaged image and compatible declared context may satisfy the selected runtime inventory for final acceptance. Require complete inventory, original case/report/review origins and cleanup proof. Do not combine render from one attempt with exit from another, repair a failed case by copying pass fields, erase original failures, mix images/development snapshots or authorize retries. A whole valid case from an otherwise failed multi-case run can remain valid; unrelated failed cases stay failed. `run all` remains fresh execution, not automatic cache reuse. Physical acceptance, unresolved-risk disposition and separately owned preservation/publication gates remain required.

Saved-case reuse also depends on the original shared run's valid prerequisites, ownership, health and settled cleanup. A green per-case row cannot override a contradictory or unresolved shared-run failure. An unrelated behavioral failure elsewhere does not by itself invalidate a complete case.

Second, distinguish frozen selection history from an explicitly admitted same-entry operational metadata epoch. In the new Xenia case the installed reader correctly rejected changed device/inode values. The approved separate record preserved the semantic entry and observed all other metadata equality, but no old ROM-byte snapshot existed. That one two-field exception is not a universal permission to refresh records or claim byte continuity. A maintained explicit rebind operation would need a separate decision; the current default remains strict refusal.

Also resolve inventory ownership for installed device-free Wine fresh/warm/cold and damaged-prefix/no-repair checks. Successful native guest launch does not cover those refusals. The updated upgrade owner explicitly permits legacy destructive-final `held_release: unobserved` under independently proved terminal shutdown and defines selected-Xenia phase timing separately from ordinary/native bounds. Reconcile those actual contracts rather than preserving old diagnostic overconstraints or silently generalizing exceptions.

### PID1 responsibility versus process identification

The user asks whether the PID1 issue means matching running processes by numeric PID, and suggests names instead. These are different concerns. Container PID1 is the kernel-assigned init/adoption role. The observed Wine fixture waited for its direct app but did not reap exited adopted children; changing lookup names would not reap those zombies. A separate earlier diagnostic mistook the supervisor's PID field for the receiver's identity. Both findings are described in the early follow-up.

The current code already has safer ownership mechanisms: [`OwnedProcess`](../../../../src/batocera_gow/runtime/input_transport.py) holds a pidfd and kernel start identity, [`ProcessSupervisor`](../../../../src/batocera_gow/runtime/session_process.py) owns its launched children, and [`qualification_process.py`](../../../../src/batocera_gow/host/qualification_process.py) uses an isolated subreaper. A PID/name may locate a candidate but does not by itself identify an authorized actor. Multiple sessions can run identical Python/Wine/emulator names; names and argv labels do not prove ownership, and numeric PIDs can be reused or differ across namespaces.

Safety clarification for the Draft: refer to semantic roles such as this case's emulator, launcher, receiver or session supervisor and retain the existing owned child/pidfd plus applicable ancestry/container/credential/executable checks. Prefer known handles from the actual creator; scope discovery to the owned run/container and reject ambiguity. Never substitute global name matching, hardcoded runtime PIDs or stale recorded PID numbers for ownership. Legitimate PID1 checks, wait/reap APIs and kernel-owned unreaped-child operations are not forbidden numeric matching. This is not a new process registry or a request to rewrite safe existing handles.

Name-only replacement is not authorized or selected. The user's preference for avoiding brittle numeric matching is addressed by owned role associations; their question remains an explanation of the existing mechanism, not approval to weaken process isolation.

### Completed-upgrade review and remaining coverage ownership

The [completed-ticket review](research/completed-upgrade-review.md) covers all eleven tickets, including final43 qualification and ticket11 publication after the previous cutoff. Most private-driver, fixture, evidence-loss and rebuild problems reinforce the five accepted additions rather than require another framework. The completed upgrade retains explicit preparation, historical-timeout, raw-comparison, client/cadence and retention limits. This review does not reopen it or establish fresh runtime acceptance.

Factual reconciliation under the already accepted all-variants requirement: final43 also exercised fresh `frontend/full@720p120` and `mrboom/x11@720p120`. The Draft's44-only applicability was an omission. Include these two recipes on both selections, keeping Wayland44-only and nominal-rate proof distinct from measured FPS. This preserves existing supported coverage rather than adding a new mode grid or requesting a deferral.

Existing real Wine refusals, Windows SDL virtual/empty controls, populated-state preservation/refusals, timing ownership/precedence and actual adapter behavior need maintained invocations and strict consumers. Successful game launch, fresh timing or marker equality cannot substitute. Historical ES navigation remains excluded.

Accepted: name the group `system`, with members called system checks. Include individual leaves/group in `all`, using actual images and common manifest/admission/evidence/retention/cleanup. Lower-level adapters explicitly differ from normal frontend/emulator initialization. `installed` was rejected because both kinds use installed code; `headless` describes style, and `environment` understates preservation/refusals.

The [system mapping](research/system-check-contracts.md) supplies thirteen concrete leaves for packaged runtime, userdata lifecycle/refusals, configuration refusals, Wine lifecycle and structural/update/live-service refusals, Windows virtual/empty and timing ownership/precedence/refusals. The Draft preserves meaningful compound substeps rather than one container per assertion. All apply to both selections, with the44-only wrong-backend substep explicit. Timing leaves also belong to `timing`. This is an engineering mapping of accepted coverage, not new product scope.

Packaged probes and Windows PE/build/legal companions must be installed in the ordinary image; no host pytest/toolchain/source injection/external executable mount. Windows virtual SDL is in-process and needs no uinput/physical device. System-only admission and absent-image transfer require only their own Docker/image/owned-state/probe prerequisites, not unconditional Wolf/GPU/audio/media setup. Explicit fixture identity/loader/mount/privilege/adoption/reaping must be real.43 configure-only precedence remains implementation proof owed, not inferred from44 history.

The [runtime mapping](research/runtime-proof-contracts.md) places actual output/adapter evidence in existing mode cases and policy ownership/precedence in system checks. Preserve startup synchronization, raw0/nominal translation, independent query/apply readback, unsupported no-mutation refusal, AUTO masking,1920x1080 area-cap and reached stock set/restore/no-op branches.43 retains real X11 checks, not native backend commands. No additional resolution grid, emulator or ES command API follows.

Accepted: require mapped-provider/source/actor-render-device evidence for DuckStation GL and Vulkan on both43.1 and44. Capture within the same actual game run, before teardown, without another launch, actor hold, extra privilege or deadline extension. Preserve actual game versus helper ownership, backing-object/source/mount identities, render-FD/host-device facts and complete passive brackets around normal before-chord publication. These establish bounded correlation, not atomic snapshots or exclusive driver use. Required missing acquisition fails diagnostics, independently of observed rendering; known unavailable prerequisites block before actions. Verbose debug off does not disable required evidence.44 has historical successful brackets;43 acquisition remains explicit implementation proof owed. Supplemental-only evidence was not selected.

Accepted: a Pulse audio endpoint's numeric ID changing is not a failure by itself. Discover the intended sink/source on the selected Wolf audio server from its expected name/role and relevant properties; use a discovered current ID only when an operation needs it. Do not assume a fixed ID, select the first available endpoint or require before/after numeric equality. Validate the actual required endpoint, routing and health independently, and fail on missing/ambiguous discovery, failed queries or unmet required properties. Keep raw observations without labeling renumbering alone as failed preservation. This is specific to transient audio endpoint IDs, not permission to ignore process lifetime, container/image identity or ownership changes.

The inspected `host/native_remote.py::service_health` already queries live sink/source lists through the selected Wolf socket, but only counts results. That is discovery evidence, not yet the required endpoint identity/property validation. For saved evidence, the new rule requires sufficient original endpoint/server/property/health facts; it cannot fill missing proof or rewrite an original failed report. The five historical raw Pulse failures remain recorded with their original separate classifications.

Keep full multiplicity/content for explicitly unordered structured comparisons; retain order for argv, chords and layers. No general preservation-waiver mechanism is selected. Unknown/meaningful changes and unresolved shared-run contradictions remain failures/ineligible saved proof. Pulse's specific renumbering rule cannot become an arbitrary reviewed-pass annotation.

Accepted revision: make the narrower saved Pulse comparison part of the
shared integration runner and saved-result reader, not a per-emulator
helper, debug option, or review override. Cases using Wolf audio inherit
the rule for individual, group, and `all` runs. Device-free cases and
ordinary unit tests do not gain a Wolf or Pulse prerequisite.

Validate every required original audio observation. Compare existing
shared routes separately from the temporary route of the exact test
lobby. Treat the temporary route's presence during the test and absence
after teardown as expected only when original observations and ownership
and cleanup records prove that lifecycle. Keep raw observations unchanged.
Only exempt specific fields when evidence shows they are bookkeeping from
the query itself, such as the status command's client number. Do not exempt
health measurements as a class. Changed shared routing, an unhealthy or
unproven route, missing evidence, and failed queries remain failures. See
the [Canary finding](research/ticket03-retained-smoke-blockers.md#pulse-snapshots-across-session-shutdown).

Accepted follow-up: live and saved checks compare stable routing and
configuration instead of requiring confirmed null-sink runtime readings to
match between samples. Retain and validate the original readings; a difference
in an explicitly supported field is diagnostic evidence, not a preservation
failure on its own. Missing or failed queries, invalid readings, changed
protected configuration or routing, unhealthy endpoints, missing ownership,
and leaked test routes still fail. The old Canary report lacks the new
ownership and teardown observations, so this choice does not admit it.

Accepted: a recreated, verified singleton idle fallback without an
explicit rate or application route may return at a different effective
rate. The restored sink and monitor must be healthy and agree. Keep
sample encoding, channels, module configuration, routing and every
configured or app-routed rate strict. This addresses the observed
44100-to-48000 Hz restoration without changing any old result.

### Long-running test ownership versus observer lifetime

The system-case/runtime map is specified above and in the Draft. Preserve actual proof boundaries rather than asking the user to choose implementation filenames.

Accepted: use ordinary foreground execution with bounded supervision and durable progress/failure evidence. Do not add detached/background execution, observer reconnection, a persistent job service or a promise that a run survives terminal closure. The user chooses this simpler approach over the proposed observer-independent worker. Persist bounded reached-stage facts and available output as execution proceeds, not only at successful completion. An unexpected test crash is a failed case; actual runner/control/SSH loss leaves an interrupted or unknown result until verified. Attempt bounded owned cleanup while control remains available, but never assume cleanup after process/host death. Existing explicitly authorized `report`, `collect` and `cleanup` operations may inspect or settle retained state; they do not resume tests, retry effects or replay old grants.

Accepted for explicit `cleanup --from-run` on interrupted SSH runs: give
original-context recovery its own finite time budget. The 15-second
ordinary call limit stopped the helper during reference acquisition twice.
Measure the unchanged, read-only scan on Wolf under a 120-second
experimental cap before selecting the recovery limit. The SSH caller must
leave bounded time for the helper's result and exit. Keep existing
ownership and non-use checks, preserve unresolved resources on failure,
and leave foreground test, launch and transfer deadlines unchanged.

The read-only measurement stopped after 37.643 seconds at an empty
mount view, not at the experimental cap. It did not measure a complete
scan. Do not choose a longer default on that evidence. Accepted revision:
allow an explicit, positive recovery-only timeout of at most 120 seconds
for `cleanup --from-run` on SSH, leaving the saved limit in force when
omitted. Apply one absolute limit to the recovery operation rather than
renewing it for each request. Reserve time for helper exit and result
collection within the limit. Expiry and incomplete visibility still
protect resources. Reject the override for ordinary runs, collection and
local cleanup. The proposed ceiling limits operator exposure; it does
not assert that a complete scan fits. It does not authorize another
cleanup before the non-use proof is available.

The Draft fits foreground invocation admission to declared serial work without changing scenario budgets, retains bounded current progress and original immutable artifacts, and leaves hard-loss settlement explicit. It specifies actual consuming Docker/tmp/staging/log/evidence filesystems, available bytes/inodes and phase coexistence rather than treating wire size or Wolf-root free space as capacity proof.

Early publication preflight checks actual planned source/provenance/receipt/consumer roles through existing read-only validation, with freshness checks at effects. It preserves incompatible legacy/worktree refusals, the two deferred positive preparation routes, source-direction obligations and unknown exact official binary revision. No job service, arbitrary privileged endpoint, automatic retry, speculative source archive or deployment permission is added.

The cleanup mapping uses guarded categories rather than treating `output/` as disposable. Diagnostics follow accepted completion/expiry; staging requires settled consumers; build outputs retain `OutputRetention` markers/lock/allowlists/reference checks; exact image removal belongs to host resource cleanup with complete current/container/rollback/recovery/base checks and no force/prune. Default preview is read-only; explicit apply rediscovers under applicable locks/authority. Preserve required per-image selection/build/preservation/qualification/publication/recovery records and last exact recovery bytes after canonical rollover or publication. Unknown ownership/use/recovery remains deferred. Only unneeded compact histories retire.

An unclosed crashed run may use last durable activity for three-day eligibility only after actual owner/resource reconciliation; never invent its end time. Required retirement intent/completion records precede associated deletion, actual outcomes follow, and unfinished intent is not completed cleanup. These contracts close engineering details under accepted manual cleanup/foreground requirements, not authorization for current effects.

### Individual and run-all selection

Accepted user requirement: the same integration interface supports three selection levels: all runtime integration tests, all tests in a feature/emulator group, and one individual test variant. A single invocation also accepts multiple selectors, for example `integration run duckstation mrboom`, to run both groups. Groups and individual cases may be combined. Resolve the union of applicable cases, deduplicate overlapping selections and execute in stable catalog order under the same serial failure/cleanup policy. All selectors use the same maintained case definitions, implementations and diagnostic/result handling; groups are selections, not separately implemented suites.

Accepted scope, explicitly clarified by the user: run-all means every applicable runtime integration test and defined variant for the selected image, including frontend, input/transport, wrappers/emulators and cleanup. Do not restrict it to the old required subset while leaving supported test variants out as optional focused-only cases. DuckStation OpenGL and Vulkan both belong; all applicable MrBoom variants belong. Host-only unit tests, image-build checks and publication tests remain separate. Invoking run-all does not implicitly build or publish.

Accepted workflow: while developing a feature, run its group or one individual case rather than unrelated features. For example, select all DuckStation tests or only DuckStation OpenGL; select all MrBoom tests or one MrBoom display variant. Required startup and case-owned cleanup still apply. Run-all is the complete combined runtime check, using the packaged image without development-code mounts for final acceptance. The user rejects the proposed smaller run-all baseline that would exclude extra defined display/producer test variants.

Illustrative names only: `integration run all`, `integration run duckstation`, `integration run duckstation mrboom`, `integration run duckstation-opengl`, `integration run duckstation-vulkan`, `integration run mrboom`, `integration run mrboom-wayland`, and `integration run mrboom-x11`. Group membership covers all applicable individual cases; selecting a group and one of its cases does not execute that case twice. A selected subset pass is not full-image qualification. Unsupported image routes are explicitly inapplicable, whereas a missing required ROM/BIOS is blocked/incomplete. Exact names and manifest shape remain technical design details. Run-all does not waive authorization, licensed-content prerequisites or resource ownership.

### Run-all failure policy

Accepted: execute cases serially and continue independent tests after a behavioral failure only when owned cleanup succeeds and the shared environment remains healthy. Stop on unsafe or unresolved cleanup, resource collision or infrastructure failure. Any failed required test makes the aggregate unsuccessful; cases not run must not be reported as passing. An applicable required case missing its ROM/BIOS or another prerequisite is blocked, and the overall run is incomplete rather than successful final validation. Continue other independent cases when safe. Intentionally inapplicable cases are distinct from blocked required cases; do not silently download licensed content or substitute weaker coverage.

### Per-scenario container and userdata isolation

The user prefers fresh disposable containers/userdata per independent scenario, conditional on practicality. Source inspection establishes an existing reuse path: `Coordinator.make_case` creates a run-plus-case identifier, ownership token and distinct `runner_state_folder = test-runs/<case_id>` while selecting the same immutable image. This is already case-level home isolation, not a requirement to build or copy the full Batocera image per test.

Adopt independent case state for focused and run-all execution. The outer host runner provisions each Wolf case, invokes the shared in-container integration command for that scenario, retains diagnostics, cleans up owned runtime/state and verifies the barrier before the next serial case. Do not give the application container a Docker socket or authority to create sibling containers merely to implement run-all.

ROM/BIOS inputs may be shared read-only; writable configs, Wine prefixes, caches and saves belong to the case's disposable home. Preserve state only within scenarios explicitly exercising persistence or warm/cold relaunch, then discard their owned state after settlement. Fresh-state seeding and startup still cost time, but image layers and read-only code snapshots can be reused without a new image build. No runtime verification of the proposed consolidated interface was performed here.

### Shared project debug policy

Accepted: one startup-selected project debug policy is deliberately propagated to project startup, launchers and wrappers. Ordinary gameplay defaults off. Integration runs enable it automatically, with an explicit debug-off integration option available to exercise normal logging behavior. Set the effective policy before normal container initialization so early startup processes receive it, not only after the shared integration command begins.

Project code emits bounded private internal diagnostics, such as detected renderer/platform, correction applied or skipped with its reason, refusal operands and Winebus readiness stage/result. Preserve ordinary actionable errors with debug off. Do not dump raw argv, environments, credentials, configurations or private media paths.

The same installed paths, launcher arguments, success criteria, deadlines and cleanup apply with debug on/off. The flag cannot authorize recovery, renderer changes or input. The Draft selects the technical spelling/precedence/events/bounds. Debug-on success alone is not debug-off equivalence.

Stock emulator verbosity is a separate supported per-emulator decision; stock processes do not automatically interpret the project flag. Adding new observation code absent from the image may still require a build.

### Stock filesystem and userdata boundaries

The user's proposed development loop reuses Batocera's root and supplies changing project folders, then builds the self-contained final image. Current packaging preserves complete stock userspace/boot files and adds project code under `/opt/gow-full-x86` plus dependencies under `/nix/store`. It does not generally take over stock directories.

Persistent `/userdata` points to `/home/retro/userdata`. Initial state comes from the stock SHARE archive and stock population/default inputs, with scoped project additions; it is not a fresh copy of all project-root folders at every launch. Preserve user-modified configuration, saves and caches. Development experiments require independently owned disposable userdata.

### Legacy 43.1 producer and stock display timing

Accepted: allow a small refresh tolerance for the 43.1 fixed Xwayland mode. Keep Wolf's admitted producer dimensions and nominal rate exact and verify the authenticated current X11 geometry and RandR modeline separately. Cross-check the unchanged stock mode, geometry and refresh queries against that modeline at stock's reported precision. MrBoom's actual generated timing must still match the producer.

Accept the independently computed fixed RandR rate within 0.25 Hz of Xwayland's 60 Hz target. This includes the investigated 59.86 Hz at 720p and 59.96 Hz at 1080p without treating the legacy display rate as the Wolf producer rate. Do not apply the bound to v44, geometry, stock/modeline disagreements or RetroArch timing.

The [installed refusal and pinned bridge analysis](research/ticket03-retained-smoke-blockers.md#431-producer-metadata-and-randr-mode-are-different-measurements) explain why: rootful fixed-size Xwayland generates the RandR modeline from a 60 Hz CVT input even when Wolf declares 120. A stock 59.86 Hz query does not redefine the producer, and neither rate establishes measured cadence. The approved rule does not change historical results.

### DuckStation integration launcher supervision

Accepted: use a test-only supervisor for the stock launch tree in `duckstation/opengl` and `duckstation/vulkan`, not in ordinary gameplay or when `GOW_DEBUG` is enabled on its own. The same stock launcher still starts DuckStation. Keep the pinned bounded regular-file log, original actor and launcher exit evidence, provider observations and existing deadlines. The supervisor proves that its owned descendants exited naturally; the collector still reads the log. These cases no longer prove that container init adopts DuckStation's orphans. Dedicated PID 1 tests retain their original boundary. The [local fixture](tickets/03-project-debug.md#2026-12-08-0750-utc) proves the mechanism, not packaged behavior.

Keep this revision limited to the two DuckStation cases. Use one supervisor for both renderers, with no global mode or retrofit of other tests. A later case can reuse it if it needs proof that the entire launch tree has exited and is not testing who adopts orphans.

Accepted for the 43.1 DuckStation cases only: normal stock shutdown may
include one `SIGKILL` wait for the case's identified `evmapy` mapper.
Retain the real wait and require the original Guide+Start, original
emulator and launcher exit, empty owned tree and complete bounded log
within the existing deadline. The runner must not have intervened.
This accommodates the [stock stop script](research/ticket03-retained-smoke-blockers.md#431-stock-mapper-shutdown);
it does not claim to have observed the sender of the signal on Wolf.

## Options considered

### Canary controller-response evidence revision (declined)

The user declined this revision and kept the existing Xenia implementation and
acceptance contract. At that decision, the v44 review was pending at 104 of 105
accepted cases. The [later review](tickets/13-duckstation-provider.md#2026-12-21-0630-utc)
passed under the unchanged contract. The proposal below is retained for context,
not implementation.

Prefer a bounded neutral/Start capture sequence with independent review after settlement. A live reviewer rendezvous could withhold Start until someone identifies a visible affordance and its expected response. That helps avoid mistiming the pulse when a screen is available, but adds live capture delivery, bounded acknowledgment and stale-frame/focus handling. It still needs an immediate before frame and independent final review because the UI can advance after acknowledgment. It makes a running matrix depend on a reviewer meeting the existing deadline. Retrospective review is smaller: one pulse per phase, no live approval path, and no extra actor hold. Its tradeoff is an unproven case when the timed sample misses an actionable screen. It does not turn a clock, stable pixels or a nonblank window into a readiness decision.

Proposed acceptance for the existing positive `xenia/canary` leaf only:

1. Replay the exact saved additional-content selection through the maintained consuming-context reader, from disposable state. Require matching requested and observed selection and read-only media. Fresh then cold are one atomic case on the same owned prefix, with the original stock launcher and the original guest pinned separately for each phase. No prefix reset, title substitution, retry or fallback input.
2. In each phase, after the same recognized real Windows SDL instance has reported a full neutral baseline, capture a neutral witness and then the canonical immediately-before frame. Separate them with a bounded no-input observation interval that covers the selected post-action observation interval. Check the same live process/start identity and authenticated active X11 window around the captures and input. The runner does not classify the pixels or pick a frame because it changed. Then issue exactly one Start press on the owned pad, require the corresponding raw and mapped down observations, release even on failure, and require the matching up and return to the full neutral baseline. No other input or device change is admissible from the neutral witness through the canonical after frame. Capture the same guest after the verified release within the bounded post-action window, before any other input. Only then run the existing A/left-X/release machine check and the unchanged stock Guide+Start exit, as distinct steps.
3. Keep the four canonical before/after PNG names; add one required neutral PNG per phase and a versioned receipt in the phase report. Bind the exact original capture references, owned pad and recognized SDL instance, raw and mapped edges and complete neutral states, guest actor/start and window, and capture/injection/release/receipt order to the same run, case and phase. Use guest monotonic time for operation ordering and the retained SDL record ordinals for observer ordering. Do not subtract SDL ticks from the guest clock. The existing PE already reports the needed edges; reuse its original bounded stream. Stay within the existing 15-second pre-input and 2-second post-input observation allowances, absolute phase/scenario and observer limits, lease and stock exit deadlines. Capture, pipe reads and cleanup must stay within their existing bounds, without a new grace period or blocking on a reviewer.
4. Independently review both phases against their exact retained originals. Both neutral frames must show the same actionable guest state with an explicit Start affordance and no Sign In or other blocking modal. The after frame must show the specific response indicated by that affordance, absent in the neutral frames, on the same guest. For example, an actual "Press START to Sign In" prompt followed by a newly opened Sign In panel over the same recognizable view can qualify. Do not assume that this prompt exists on the pending title. Reject a splash-to-menu transition, an already-open panel, a generic or changed frame, or any result still plausibly explained by normal progression instead of Start. The neutral bracket is a control for this observed interaction, not a claim to have instrumented guest input or proved physical client delivery. If either phase is ambiguous, there is no pass.
5. Preserve all existing media, Winebus, GPU, original launcher/guest exit, shared health and cleanup checks. Validate the added evidence at the producer, collector/allowlist, live result and saved review/composition boundaries. Missing, changed or inadmissible required evidence fails diagnostics; frames that are intact and awaiting judgment are review pending. A refusal of the visual judgment cannot be repaired by another origin or a passing intermediate SDL check. Machine failures preserve original reached-stage facts and still take bounded release/cleanup. Keep refusal case recipes and their original evidence unchanged.

Focused proof should exercise the maintained producer/consumer and exact-byte review seams. Reject splash-only and already-open Sign In baselines, ambiguous progress after Start, wrong/replaced device or window, mixed input, missing release, invalid capture order, expired budget and absent or substituted original evidence. Show that both fresh and cold must pass separately within the one case. An authorized development run could test mechanics but cannot qualify the resident image. Packaged acceptance needs the revised in-image case and a compatible versioned reader on a new exact build, then whole-case review and strict inventory coverage for that build. The 104 accepted originals and matched refusals remain evidence for their original build, not coverage for its replacement. Do not amend the Ready spec or tickets, or authorize a build, Wolf run, Git action or evidence rewrite, through this proposal.

### Diagnostic operations

Distinguish passive existing-evidence collection, explicit active tests and stock-emulator logging configuration. The shared debug policy only adds bounded project observations; existing scenarios retain their explicit actions/settings. No persistent stock-verbosity mutation is selected.

### Activation boundary

- Accepted: startup-only activation, requiring a fresh Batocera session. The Draft uses `GOW_DEBUG=0|1` as the technical mechanism.
- Rejected for this scope: mutable session control and next-launch activation within a running session. The user prefers restarting Batocera over the added control and policy-read complexity.

### Shipped machinery versus separately delivered test logic

The accepted development/final distinction and Draft assign the following responsibilities. In-image code may be supplied separately during development but must be packaged for final validation.

In-image responsibilities are named startup/readiness operands, pinned process/window/display/input metadata, bounded existing-log reads, child exit facts and pre-stop failure checkpoints through existing capture/receipt mechanisms. No general privileged command API, mandatory behavioral self-test or actor-registration shortcut.

Host responsibilities are sequencing cases/containers, exact-owned console/events/provider collection, reports/review, resource limits, unique artifacts and transfer/reuse. App-side code uses actual app identity/environment. Development overrides remain experimental; final runs have no code overrides.

Superseded direction: require every intermediate diagnostic/test edit to be baked into a full image, or require external scenario code for final validation. Development should iterate independently, then final packaging should include the agreed in-image code. No new daemon, HTTP API or generic plugin framework has been selected.

Accepted: baseline integration collection is automatic, integration debug defaults on and ordinary gameplay defaults off. The Draft resolves collector/flag/storage contracts without adding stock-emulator verbosity control.

### Debug logging inside production wrappers

Accepted policy is recorded in Decisions above. The distinction is collecting existing process output versus making project code emit useful internal decisions. Rejected: treating a project flag as automatic control over stock-emulator verbosity or as a substitute for separately supplied test logic.

### One test command through normal container initialization

Accepted: the same image retains normal `ENTRYPOINT` startup and selects one shared integration `CMD` with scenario arguments. Production initialization and diagnostic/result handling stay common. Development may use supplied code; final validation uses packaged scenario code.

Not selected for frontend/emulator sessions: separate top-level commands per test, replacement ENTRYPOINT or primary `docker exec` launch. Accepted system adapters are explicit narrower controls, not substitutes for normal session proof.

### Sidecar containers versus image layers

Accepted: keep Batocera and project integration in the same application container, with scoped development mounts followed by a layered self-contained final image. The user selects reusable stock bases for43.1 and44-v3 with changing project code above them. [Filesystem/layer research](research/development-mounts-and-image-layers.md) records current single-layer packaging and the unmeasured expected reuse benefit.

Not selected for this separation: a runtime sidecar. A sidecar is a separate running container and does not automatically supply in-process wrappers/libraries to Batocera. Development mounts and layered images do not require special Wolf sidecar support. Such Wolf support remains uninvestigated, not claimed absent.

### Remote development staging on the Wolf host

The user asks whether bind-mounted development code can work on the real Wolf server by syncing a folder there. Docker's [bind-mount constraints](https://docs.docker.com/engine/storage/bind-mounts/#considerations-and-constraints) establish that mount sources belong to the Docker daemon host, not the client workstation. Remote development therefore needs selected files available on the server before the case container is created; it does not inherently require a full repository checkout or a sidecar.

Accepted workflow is recorded under coherent snapshots. Docker requires source on the server, so stage selected files there before case creation rather than syncing the repository/live source. The Draft defines paths, bounds and compatibility admission.

Do not synchronize the entire repository: exclude `.git`, private environment/credentials, virtualenvs, caches, generated image archives, unrelated diagnostics and operator media. Keep selected image configuration, stock inputs/dependency closure and disposable userdata separate. Reuse an already resident compatible image; changed dependencies still need appropriate packaging.

This would be an explicit supported development mode with truthful override attribution, not bypassing existing no-overlay admission or qualifying the final image. Final installed-image validation has no development code mounts. Upload/mount/cleanup require scoped remote authorization and ownership checks; this discussion has performed none. Expected reduction is source-only delivery rather than a full image transfer, not a measured timing claim.

### Ticket10 follow-up: phase-aware results and parameterized drivers

The [updated review](research/ticket10-phase-boundaries.md) examines the newer03:02–03:31 notes. The real470 receiver attempt failed before seeding because host collection treated an absent-yet binding as malformed proof; its narrow fix was host-only. A distinct Broker terminal/startup deadline race was then caught through a controlled real-loop schedule before another native attempt. Neither fix is evidence of new installed/native success. The already accepted shared command alone would not correct these lifecycle bugs.

Phase/report/debug linkage is accepted. The Draft specifies the following ownership and testing details:

- The maintained runner/collectors share explicit lifecycle context: preparation, startup, running, intentional fault/termination and cleanup. Collection knows whether a prerequisite does not exist yet, is malformed when required or is available only as durable post-exit evidence. Preserve the original phase/cause when a later collector or cleanup also fails.
- Common results separate test outcome, diagnostic collection outcome and cleanup outcome, with bounded relevant actor/deadline facts and last-completed phase. Clean removal is not proof of successful input delivery; expected fault injection is not permission to suppress production supervision.
- Reuse controlled-clock/process and real-file/wire regressions through actual production loops and producer/consumer boundaries. The recorded121-control Broker batch took1.51seconds and caught a specific wrong transition; this is not a reason for a new giant mock matrix or coverage target. Real Wolf focused mechanics and final installed-image acceptance remain necessary.
- Maintained operations accept current image/profile, scenario, snapshot, output/run identity and resource settings as data. The new ticket still requires adapting a private driver containing old image/proof/output bindings. Replace that recurring edit with parameterized operations and saved run context. Fresh effect authorization/ownership guards remain mandatory; saved context must not silently replay old grants or retry failed effects.

The contract adds no workflow engine or automatic recovery service. The Draft defines saved context, report/collection/cleanup and foreground interruption; none resumes tests or replays effect grants.

## Resolved delivery questions and retained limits

- [Completion](completion.md#verification) links the installed system, legacy timing and provider, build-layer, resource/evidence and full packaged results. Planning and source inspection alone did not establish those outcomes.
- [Ticket 18](tickets/18-manual-cleanup.md) verified the guarded cleanup design. Persistent beta registration was never a delivery or smoke prerequisite.
- Strict replay and fail-closed unknown preservation remain selected. No metadata rebind, global prune, forced image removal or general waiver was approved.
- The [DuckStation-only launch supervisor](tickets/13-duckstation-provider.md) replaced the experimental approach. The disposable case's [numeric PID move](research/ticket03-retained-smoke-blockers.md#does-duckstation-need-to-inspect-pid-1) was not safe for maintained use because the original task could be reaped before the kernel resolved the write.
- The user declined the [Canary evidence revision](#canary-controller-response-evidence-revision-declined). The [later operator judgment and strict report](tickets/13-duckstation-provider.md#2026-12-21-0630-utc) resolved the missing visual acceptance without changing input or capture timing.
- The scope of GHCR's published ten-minute timeout remains unknown. The [approved ticket 19 revision](#ticket-19-accepted-stock-base-only-closeout-scope) did not make clarification a prerequisite to stock-base acceptance.

### Readiness review after the publishing decisions

The user approved the stock-base-only contract as Ready. Ticket 19's [deliverable review and stable all-files gate](tickets/19-public-base-publication.md#2026-12-21-0624-utc) were separate from approval. The whole-spec [completion review](completion.md) accounts separately for packaged runtime acceptance and the independent release gates.

Accepted prerequisite policy: distinguish an intentionally inapplicable scenario from an applicable required case that cannot run because operator media/BIOS or another prerequisite is absent. Report the latter as blocked/incomplete, continue independent runnable cases when safe, and never classify the aggregate as a complete successful final validation. Do not download licensed content or substitute a weaker scenario silently. The inventory must enumerate every defined test variant and group, not use the old required subset as a smaller meaning of run-all.

The test audit must explain concrete project bugs each retained test can catch and separate those from count/snapshot synchronization. Official input identity cannot replace derived-layer stock protection or runtime behavior. Keep the proposed work focused on existing maintained scenarios and observed gaps, not exhaustive stock-emulator coverage or a new coverage target.

## Disposition of the pre-delivery queue

[Direct delivery](tickets/04-image-preparation.md), [guarded cleanup](tickets/18-manual-cleanup.md), the [DuckStation debug and launch boundary](tickets/03-project-debug.md), [43.1 timing](tickets/20-legacy-xwayland-modeline.md) and [Pulse fallback preservation](tickets/15-pulse-preservation.md) have verified ticket outcomes. The earlier named-pipe, Pulse and Canary failures remain in their original records. The [public stock-base proof](tickets/19-public-base-publication.md#2026-12-21-0125-utc) was separate from the v44 Canary review. Route any live application release through separate release planning and approval.

## Assumptions

- The runtime source can carry a small reusable collector set in normal images using the existing staging mechanism. This does not establish its storage policy, trigger availability or runtime cost.
- The user wants to avoid diagnostic-only rebuilds, not to waive rebuilds for real compatibility fixes or new collector code.
- The Draft budgets were proposed contracts, not implementation evidence. [Current tooling](../../../current/tooling.md) describes the implemented workflow.

## Risks

- Logging volume and observation can change timing. Debug-enabled success cannot establish that a debug-disabled failure is fixed.
- Captures and emulator logs can expose private content. Owner-only local collection and explicit export need separate contracts.
- Reusing privileged qualification machinery indiscriminately could turn a passive switch into an active test or expand application authority. Preserve existing privilege boundaries and classify reuse explicitly.
- A process failure can destroy ephemeral evidence before host collection. Artifact lifetime and privilege-drop handling must cover the selected failure scenarios.
- Persistent emulator configuration and shared Wine prefixes can outlive a debug session. Restoration cannot assume normal exit or exclusive ownership.
- A broad debug framework could reproduce the current coupling with more code. Keep the shipped interface small, reuse existing lifecycle/control boundaries and justify each observation from a recorded failure.
- External collectors do not inherit the owner's actor lifetime. Required failure evidence must be captured inside a bounded owner checkpoint before cleanup, without indefinite holds or reclassifying forced exit as normal.

## Notes

The user previously accepted adding host execution context, nested lifetime and operation evidence, partial-report safety, exact causal replay and preflight, and compatible saved-case validation to the specification. PID1 reaping and process identity are distinct. Preserve owned role associations rather than name-only or bare-PID matching. Optional media rebind and expanded preparation policies were not approved by implication.
