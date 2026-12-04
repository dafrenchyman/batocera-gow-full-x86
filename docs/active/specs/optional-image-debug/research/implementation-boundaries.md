# Research: Packaging, development staging and direct-delivery boundaries

## Question

What existing code must change to make the accepted iteration workflow real, and which constraints must specification generation preserve rather than rediscover during implementation?

## Context

[Exploration](../explore.md) accepts public separately published stock bases, one ordinary layered application image, coherent disposable development snapshots, direct pre-publication Wolf delivery and final validation without development-code mounts. It rejects candidate GHCR packages, runtime sidecars and a bespoke SSH layer-delta protocol. No implementation or experiments are authorized here.

## Method

Static inspection of current build/staging, packaging/image configuration, native preparation, remote deployment/publication readers, output retention/reference discovery and prior completed-ticket evidence. No checks, builds, container/remote actions, measurements or registry operations ran. Recommendations are engineering designs, not installed behavior or performance proof.

## Evidence

- [`Build.stage_runtime`](../../../../../src/batocera_gow/host/build.py#L397), lines397–429, stages runtime asset scripts, the package initializer/runtime modules, input assets and license;44 also stages native-parent sources. It adds generated `bridge.env` and `image-selection.json`. Its output is the shared `output/runtime` directory, which it removes first. Calling this method unchanged for concurrent/frozen development runs would violate per-run ownership/immutability.
- [`Build.package` and build sequence](../../../../../src/batocera_gow/host/build.py#L431), lines431–462 and539–584, pass stock root, reference inventory, bridge closure, staged runtime and stock SHARE to packaging. Every current build assembles and packages before loading one complete final root. Current local `*-candidate` tags are internal unverified build tags, not the rejected GHCR candidate package.
- [`package_root`](../../../../../src/batocera_gow/builder/assemble.py#L644), lines644–738, extracts stock, validates bytes/metadata, admits only `/nix/store` closure members, copies runtime into `/opt/gow-full-x86`, compiles native-parent artifacts, copies `stock-share.tar` there, restores stock parent-directory metadata and exports the whole tree as one POSIX/ACL/xattr-preserving tar. It then removes owned unpacked products.
- [`ImagePackager.load`](../../../../../src/batocera_gow/host/image.py#L41) creates one manifest layer and one `rootfs.diff_ids` entry. Current intrinsic OCI identities do not provide multi-layer reuse without changing packaging. Its configuration retains normal `startup.py -- entrypoint.sh` and frontend CMD.
- [`NativeSession.prepare`, `_transfer_image`, `_upload_image`](../../../../../src/batocera_gow/host/native_preparation.py#L307), lines307–449, reuse an exact resident image or save a temporary compressed archive, transfer bounded base64 chunks through maintained remote requests, load once and verify immutable identity. Reservation, ownership, protection, deadlines and finalization are already present.
- [Ticket10's newer transfer records](../../../../completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md#L1295) record direct Docker-save/gzip/SSH-load completing in441.235seconds and a later stream in431.402seconds, each moving about9.98GB compressed. These are attributed historical results, not new measurements or proof that every direct transfer is faster than GHCR. Both streams still moved full image payloads.
- Current `native_remote.Operations.preflight` validates Wolf/root/render/input setup but supplies no consuming Docker/tmp capacity observation; `NativeSession.prepare` and its transfer use frontend-derived discovery/reservation. System-only admission must separate these session prerequisites without adding another runner.
- [`Remote.prepare`](../../../../../src/batocera_gow/host/remote.py) derives a logical `2*Size+1GiB` requirement; [`Deployment.prepare`](../../../../../src/batocera_gow/host/remote_payload/operations.py) checks `statvfs` at its owned root. That does not establish actual image-store/tmp bytes/inodes or cross-filesystem phase peaks.
- [`OutputRetention`](../../../../../src/batocera_gow/host/output_retention.py) owns build markers, locked promotion, allowlisted payloads and availability, explicitly not images. [`ReferenceScanner`](../../../../../src/batocera_gow/host/output_references.py) scans local process/thread/mount/loop and all running/stopped Docker bind references; incomplete visibility protects candidates. Image retirement needs its own exact-image/container/config/recovery checks within maintained host cleanup.
- [`Publisher`](../../../../../src/batocera_gow/host/publish.py) and Remote select retained per-image evidence. Some publication discovery pulls images; a genuinely read-only early preflight must reuse/extract validation rather than call effectful methods.

## Findings

### Metadata-preserving layers, not a cosmetic Dockerfile rewrite

Reuse existing exact stock extraction/inventory work to produce a verified base selected by official input and base-assembly version. Keep the complete stock payload and SHARE seed available. Retain exact intrinsic base identity and base evidence rather than hashing project directories. Reuse a base while those inputs/assembly rules are unchanged; changing base assembly requires fresh base verification.

Separate stable dependency/compiled artifacts from changing Python/scripts/scenario data. Native-parent compilation currently happens inside packaging; merely moving Python COPY later would leave that work coupled to every package attempt. Generated dependency bindings and selected-image metadata are not arbitrary editable source files.

Emit metadata-preserving additive layers instead of unpacking/re-tarring all stock bytes for each project revision. Existing whole-root tar handling deliberately avoids metadata loss: ordinary COPY/import must not silently replace its ownership, links, ACL/xattr or parent-directory preservation guarantees. Preserve exact stock parent metadata when introducing permitted children. Registry layer-size/upload limits apply to the actual exported layout, not an assumed single giant layer.

Derived composition admission must bind the verified base, allow only declared additions and unchanged necessary parent-directory metadata, and reject protected-path overwrite/deletion/masking, whiteouts, unsafe paths and link traversal. Verify the actual loaded/saved composition, not only an intended source directory. Base byte/extraction verification can then be reused; changed project behavior and final installed-image acceptance cannot.

### Coherent staging must not hide image-provided runtime data

A naive directory bind over all of `/opt/gow-full-x86` using today's `stage_runtime` output is incorrect: packaging adds `stock-share.tar` and compiled native-parent artifacts after staging. Such a bind could hide files needed by initialization or test a new source beside a stale compiled product.

Use one authoritative runtime-input manifest and a fresh per-run staging destination, shared conceptually by development staging and final packaging. Stage mutable project Python/scripts/input/scenario assets together; preserve the selected image's SHARE seed, generated selection/dependency bindings and compatible compiled artifacts. Generate the bounded mount set from that one snapshot/manifest instead of accumulating operator-selected file overrides. Coherence means one immutable source set, not necessarily one bind covering the entire installation directory.

Keep stable image-provided files visible without copying/uploading the large SHARE seed every development iteration. Restrict directory mounts to wholly project-owned mutable subtrees and use explicitly generated asset mounts where the installed layout mixes stable and changing files. Do not remount stock directories or source production userdata. All mounted project files originate from the same frozen run snapshot.

Validate release/CPU/display/interpreter and required dependency/interface compatibility against selected image records before startup. A changed dependency, generated binding or compiled artifact requires compatible build/staging evidence, not an automatic attempt to run against whatever image happens to exist. Do not add project hashes or trust a Git revision as runtime proof. If a stable/mutable layout cutover changes bootstrap expectations, a new compatible normal image is necessary once; older unadapted images cannot be treated as compatible without evidence.

### Direct final-image delivery is a maintained operation

Consolidate the observed bounded continuous save/compress/SSH-load operation into the existing preparation/transport owner, parameterized by current exact image/run/output and target. Reuse resident-image inspection, reservation/ownership guards, capacity admission, return-code checks, deadline/byte ceilings and exact Config/ordered-layer identity checks. Preserve failed original evidence; no automatic retry, service restart, forced image retirement or global prune.

Source-only iteration stages small code snapshots and reuses the resident image; it does not trigger this full transfer. Final packaged validation may still transfer the complete image once when absent remotely. The user has chosen direct delivery, not incremental archive semantics; record that cost honestly rather than invent a second custom layer protocol or silently route pre-publication tests through GHCR. Publishing later uses the same qualified image, not a rebuild.

### Foreground progress and consuming storage

Use existing bounded foreground supervision and private publication. Persist inventory/context before effects, bounded entered/completed checkpoints and original failure before cleanup. Keep current progress atomically readable without a per-poll history or overwriting original observation artifacts. Incomplete progress cannot pass. Control/SSH loss is interrupted/unknown until real facts settle it; hard death can prevent publication/cleanup. Later authorized collection/cleanup reconciles resources, never resumes tests or replays grants.

Resolve actual local/remote staging, Docker storage-backend/image-store and daemon temporary allocations plus logs/collection. Admit effective-writer bytes, inode allowance, filesystem identity/quota and tmpfs memory against actual phase growth/coexistence, grouping shared storage. Preserve established floors/reserves and stream ceilings. Unknown storage refuses, resident exact reuse avoids new-load allocation, and concurrent exhaustion remains failure rather than pruning authority.

### Manual categories and retained-image consumers

The thin manual wrapper defaults to read-only preview, explicit category selection and apply. Apply rediscovers ownership/use under applicable locks. Diagnostics use accepted completion/three-day rules; staging requires no remaining consumer; build payloads reuse OutputRetention and ReferenceScanner; images require fresh complete exact-image/container/config/current/rollback/recovery/base checks. Prefix/age/tag alone never proves ownership or obsolescence. No force/prune or stopping containers to create eligibility.

Preserve canonical current/last-good output, current per-selection images, required exact recovery/rollback copies, reusable bases required by retained builds and active inputs. Keep build/selection/provenance, base/layer/stock preservation, qualification/review/retirement, genuine publication and recovery records consumed by retained selectors, qualifiers, Publisher and Remote after canonical rollover. GHCR is not a copy of host receipts. Obsolete compact records can retire when no retained consumer needs them, not as unlimited history.

Required retirement/completion intent must be durable before associated deletion; actual availability/deletion outcome follows. An interrupted intent is not completed cleanup. Missing/corrupt records or incomplete visibility preserve/refuse; partial cleanup reports deferral. Unclosed crashes use last durable activity for expiry only after actual reconciliation, without invented end times.

### Early publication consumer and source checks

Read-only preflight checks actual selected role/provenance/schema and intended consumer route before expensive separately authorized publication. Repeat freshness at effects. Preserve incompatible legacy/worktree/committed-only refusals and historically deferred positive preparation paths. Do not convert receipts or infer published preparation from resident native reuse. Check selected source/notices/recipient directions early, preserving unknown exact official binary revision/availability and avoiding speculative source-archive or universal license-clearance requirements.

### Evidence/report implementation

Reuse the concrete [scenario inventory](runtime-scenario-inventory.md), current phase-aware raw/root/app evidence and [known failure-path corrections](ticket10-missing-failure-evidence.md). A case manifest should enumerate applicable individual variants and group membership; all/multiple/group/individual selectors resolve the same ordered deduplicated case set. Per-stage evidence requirements distinguish never-started actions, required absent evidence, optional unavailable observations and visual judgment pending. Shared enforcement owns overall failure, not a test's self-reported success alone.

Use explicit startup-selected project debug configuration, separate from active scenario actions or stock-emulator verbosity. Existing scenarios may retain their own explicit disposable settings/actions; debug on/off cannot change success predicates, deadlines or production recovery. Exact flag/schema names and byte budgets are routine specification design within these invariants, not unresolved product preferences.

## Dead ends / failures

No experiment ran. Ruled out by source: calling the shared destructive stager concurrently; hiding the complete installed runtime with an incomplete source directory; treating compiled/generated assets as ordinary live Python edits; assuming one-layer imports become incremental because a Dockerfile says FROM; and expecting Docker-save to omit already resident remote layers automatically. Do not claim layout compatibility, metadata preservation or speedups until implemented checks establish them.

## Reusable artifacts

`Build.stage_runtime` input inventory, `package_root` metadata/closure admission, stock archive and inventory, `ImagePackager`, `NativeSession` and SSH transport, existing bounded direct-stream evidence, scenario/case identity and private artifact machinery. Refactor these owners rather than adding another build, registry, remote or result framework.

## Decision impact

No additional user preference is needed for these constraints. Specification generation must include the real packaging/staging/delivery cutover, compatibility refusal and installed validation rather than promising caching from superficial Dockerfile ordering. These are evidence-backed recommended designs under accepted workflow requirements, not permission to implement or bypass existing gates. Numeric budgets, exact CLI/result schema and final layer-entry layout remain specification work with observable acceptance.

## Follow-up questions

No external research prerequisite blocks the conceptual design. During specification generation, make the additive-layer/parent-metadata checks, compatibility inputs, complete runtime manifest, quota/expiry behavior and direct-stream limits concrete. Implementation must prove them with focused boundary checks and final installed-image runs on both supported selections; this static record establishes no runtime result.
