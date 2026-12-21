# 07: Produce reusable verified stock bases for both selections

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Produce usable local immutable OCI stock bases for43.1 generic and44 x86-64-v3 through existing build/assembly/inventory owners. Include complete stock userspace/boot/SHARE seed and metadata, not a reduced emulator image. Bind base verification to official input identity, assembly format/version and intrinsic config/ordered layers.

Required inputs are the supported official selection metadata/checksums, actual official inputs and existing builder/inventory tooling. Recheck their availability and build authority before execution. Local build/verification does not require registry publication. Ticket08 consumes the actual base image plus its verification/selection records, not a terminal status alone.

Reuse stock extraction and metadata-rich archive handling. Preserve ownership, modes, links, ACL/xattrs and parent entries. Respect actual physical layer-size constraints without discarding stock. No custom source/report/archive hashes. [Layering research](../research/development-mounts-and-image-layers.md) and [implementation boundaries](../research/implementation-boundaries.md#metadata-preserving-layers-not-a-cosmetic-dockerfile-rewrite) explain why ordinary COPY ordering is insufficient.

Completion: both verified format2 bases and their proof artifacts remain available. The independent review and final all-files gate passed; neither base needed rebuilding.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contract: [reusable stock bases and additive layers](../spec.md#reusable-stock-bases-and-additive-image-layers). The [recorded both-selection proof](#progress) applies to the verified local bases, not public registry availability.

- [x] 43.1/generic and 44/v3 each produce a usable exact local verified base without a prior registry push.
- [x] Official compressed input checksums and extraction are verified for base creation.
- [x] Complete stock bytes, ownership, modes, links, applicable ACL/xattrs and parent metadata survive actual assembly/load/save.
- [x] SHARE content and metadata remain present and verified for each selected base.
- [x] Verification binds the official selection and assembly format to exact image configuration and ordered layers. A mutable tag alone cannot identify a reproducible base.
- [x] The actual physical base layers meet their size bounds; this does not prove a live registry push or upload duration.
- [x] Unchanged exact bases reuse retained proof without repeating extraction/full stock comparison; changed official input or assembly invalidates reuse.
- [x] Metadata-rich focused fixtures and actual selected-base proof support preservation and invalidation; docs explain recovery and proof limits.
- [x] The recorded final all-files gate passes without rebuilding either verified base.

## Blocked by

None.

## Progress

### 2026-12-04 07:17 UTC

Implemented base-only creation and exact proof reuse in the existing host build,
image packager, assembler and inventory owners. Bases contain complete stock and
boot archives plus complete SHARE, with no project startup/dependency binaries.
Physical layers retain original PAX records and restore original stock directory
metadata. Saved-image verification binds the actual config and ordered layer
identities, compares original stock bytes/metadata and SHARE metadata, and
refuses protected overwrites, unsafe links/paths and non-stock additions.
Official input or assembly-format changes invalidate reuse. Application build
selection remains untouched.

The focused own/caller batch initially passed173 cases and failed one negative
control that had not modified the canonical hardlink payload. Correcting that
control produced a passing changed-byte refusal. The final focused run passed
all10 stock-base tests plus the existing normal-build promotion/retention caller
in2.54seconds. The installed build command's help exposed the base-only options.

The maintained `tests/integration/builder/stock_base_fixtures.py` process passed
an actual local Docker load/save and saved-image comparison in1.81seconds.
Three physical layers of65,024,64,000 and20,480 bytes preserved generated stock
and boot files, numeric ownership, modes, hardlinks, exact symlink text,
nanosecond parent times, binary xattrs, ACLs and the complete metadata-rich SHARE
seed. The fixture's exact uniquely labelled image was removed nonforce after
ownership revalidation. No protected image, archive or existing selection was
changed. These are fixture mechanics, not either official selected-base proof.

The local daemon reported overlay2 at `/docker/daemon` on the same filesystem as
the project and temporary storage. Using the retained exact-input assembly
measurements, the existing conservative assembly envelope is90,428,217,037
bytes for43.1 and93,861,452,827 for44. These correct the worker's earlier
arithmetic transcription. Available space was81,170,857,984 bytes, short by at
least9,257,359,053 and12,690,594,843 bytes respectively before later phases.
After layer export, the new guard additionally requires five complete physical
payloads plus1GiB for load/save/layer-copy/unpack coexistence and usable inodes
on each consuming filesystem. Final large-build admission must establish the
complete actual envelope, including any retained base and applicable quota.

README base operations and the layout standard describe placement, recovery,
reuse and proof limits. No official base build, registry action or remote effect
ran. Both actual bases remain absent and all acceptance boxes remain unchecked.
The next step is additional storage and fresh coordinator admission, followed
by both selected-base builds and coordinator review/static/all-files gates.

### 2026-12-04 07:43 UTC

Corrected the root admission guard. Base-only builds now consume ticket04's
shared local daemon discovery and storage admission rather than trusting
`--docker-tmp-directory` or a filesystem-type label. The obsolete flag and its
callers are removed. Discovery authenticates the selected endpoint, daemon
writers, data root, actual daemon temporary path and any separate image store.
Unknown paths, quota policy or writer allowances refuse.

The load phase groups real filesystem identities, includes block/xattr and
physical-layer inode overhead, and retains the previous five-payload plus1GiB
floor independently on each distinct consumer. After load, saved-image
verification rechecks its remaining archive/copy/unpack growth without charging
the already allocated image again. Retained recovery allocations remain in the
observed used space.

The assembler preserves its existing disk/FAT/expanded byte bounds and checks
its actual output mount at each allocation boundary. FAT path ancestry,
SquashFS inode counts and allocated ext4 SHARE inodes establish conservative
coexisting inode demand. Actual builder commands now receive the same frozen
environment used by host discovery. Physical-layer creation also checks its
actual byte/inode/quota allowance.

Absent cache inputs use a base-only bounded branch of the existing download
owner. A finite positive HEAD length is only the admission input; the writer
separately enforces the ceiling. Cache/report filesystems are observed and
grouped before payload writes. Unknown length, quota, bytes or inodes refuse.
Existing partial files are never overwritten; explicit complete `--input-image`
recovery and ordinary application-download behavior remain available.

Final-code local checks exercised108 passing cases in the stock-base,
assembler, archive/load and selected normal-build caller batch. Its remaining
AF_UNIX fixture failed because the project-local temporary path was too long;
the same fixture passed in0.04seconds with a short uniquely owned temporary
root. An earlier default-temp invocation reached all109 cases but failed during
pytest's unrelated shared garbage-directory cleanup. The initial broader
five-file batch timed out at60seconds without a completion result. These
session/fixture failures are not recorded as green batch results.

The actual networkless local builder process passed the maintained tiny
GPT/FAT/ext4/SquashFS admission fixture in1.42seconds. It refused an unknown
quota before allocating the decompressed disk, refused insufficient inodes
before root/SHARE extraction, then admitted the measured phase bounds. The
first smoke exposed omitted ancestor rows in recursive `mdir`; admission now
counts path ancestry, and the passing fixture includes nested empty directories
and a hidden-name FAT file. The
[mtools listing contract](https://manpages.debian.org/testing/mtools/mdir.1.en.html)
documents recursive, hidden and bare pathname output. Disposable smoke state
and its container were removed; no complete image was built or loaded.

Tiny loopback HTTP fixtures additionally passed finite download, unknown
length/quota/bytes/inodes, short response, overproduction and prior-partial
preservation cases. The actual installed command refused a false temporary-path
claim before effects. Shared/distinct image-store observations and failed
admission preserved official inputs and the ordinary application selection.
Earlier actual metadata-rich Docker load/save evidence above remains valid
within its original fixture-only limits and was not repeated.

Both official selected bases and their acceptance records remain absent.
All acceptance boxes stay unchecked. Coordinator correctness/static/all-files
gates were not run by this worker. Additional admitted storage and fresh build
authority are still required before actual selected-base proof.

### 2026-12-04 08:59 UTC

Completed the source standards repair for coordinator integration. The builder
uses the fixed installed `mdir` path and named ext4 geometry/magic constants.
Exception messages, resource contexts, imports and owned fixtures now meet the
existing Ruff rules. The eight independent base-verification inputs remain
explicit under a documented function-local argument-count exception. Exact
symlink-text proof retains `os.readlink`, because `Path.readlink` normalizes
separators and dot segments.

The stock-only download opener now rejects non-HTTP(S) protocols before every
protocol dispatch, including redirected requests. An initial URL check alone
was insufficient: Python's
[urllib redirect implementation](https://github.com/python/cpython/blob/v3.12.8/Lib/urllib/request.py#L691-L743)
also permits FTP. Both HEAD and payload requests use the restricted opener.
Rejected HTTP responses are explicitly closed without replacing their original
errors. Ordinary application downloads are unchanged.

Tiny loopback fixtures prove FTP/file/data redirect refusal at both request
phases, initial forbidden-protocol refusal, and successful relative/absolute
HTTP redirects through checksum verification. They retain finite byte writes,
cache/report byte/inode/quota admission, prior-partial preservation and the
ordinary application selection. No external input download ran.

The first redirect run failed six cases: four exposed unclosed `HTTPError`
response ownership, and two incorrectly assumed that this host's urllib changes
redirected HEAD requests to GET. Closing rejected responses and asserting the
actual redirected destination instead of interpreter-specific method behavior
resolved those failures. Final observed commands used uniquely owned short
temporary roots:

- `uv run --frozen --no-sync pytest -q tests/integration/local/test_stock_bases.py`:
  38 passed in11.28seconds.
- The same pytest prefix with `test_builder_operation_contracts.py` and
  `test_assembly.py`:75 passed in2.70seconds.
- The same prefix with `test_inventory.py`, `test_image_transport.py` and six
  `test_build_boundaries.py` callers:31 passed in2.13seconds. Those callers cover
  verified-cache reuse, ordinary partial download promotion, metadata-preserving
  extraction, nonflat-save refusal, exact saved-layer copying and normal-build
  promotion/retention.
- `uv run --frozen --no-sync ruff check` and `ruff format --check` passed all15
  selected ticket07 source/test/fixture paths. A broader fixture-directory check
  also saw ticket04 findings; that was not a shared passing gate.

No Docker preservation fixture, official base build or whole-project typing/hooks
ran in this repair. Editor LSP reported `reportUninitializedInstanceVariable`
errors for annotation-only CLI Namespace fields; the documented parser contract
remains unchanged for the coordinator's configured integrated type gate.
Earlier actual metadata-rich stock/boot/SHARE Docker evidence is not repeated
or promoted to official-base acceptance. Source work is complete, but both
official bases and all original acceptance criteria remain unverified and
unchecked. Capacity and renewed build authority remain blockers; coordinator
static/all-files verification and correctness review are pending.

### 2026-12-04 09:19 UTC

Fixed the20 uninitialized Namespace fields reported as errors by the actual
configured integrated Basedpyright gate. This corrects the earlier note's
implication that editor diagnostics could be left to integration without a fix.
No diagnostic rule, gate or standard changed.

Required base-verification paths/identities and fixture builder/output now start
as `None`. Small grouped checks call `parser.error` after required-argument
parsing and narrow the real values before use. Optional fields and booleans have
their actual defaults. Project roots resolve from the invocation's current
directory at the consumer, not module import. Removed duplicate parser defaults
that argparse would otherwise skip because the namespace already has attributes.

The focused command used `uv run --frozen --no-sync pytest -q` with
`test_stock_bases.py` and the normal-build promotion/retention caller, selecting
`cli or inside_route or exact_saved_base or base_creation_and_reuse or
false_daemon or normal_build_promotes`. It passed23 cases in2.77seconds with
35 unrelated cases deselected and a uniquely owned short temporary root.
It exercises repeated invocation-time cwd defaults, explicit root/profile/input/
environment/builder settings, flag rejection, every required base-verification
input, the fixture's inside/outside dispatch and default/explicit Docker argv,
actual tiny saved-base verification, base-proof reuse and normal build promotion.
Expensive build/Docker boundaries remain controlled; this is not Docker proof.

The first focused run passed21 cases and failed two fixture-consumer cases
because their synthetic project roots lacked required declared mount inputs.
Adding those real tiny inputs made the intended Docker-dispatch boundary
reachable. Four new-test line-length findings were also corrected.
Final `ruff check` and `ruff format --check` passed the three changed adapters
and `test_stock_bases.py`.

Whole-project typing/hooks and integration review remain with the coordinator.
No Docker process, official base build, external download or remote/registry
effect ran. Both selected official bases remain absent; all runtime acceptance
boxes stay unchecked. Resume with integrated gates/review, then obtain additional
admitted storage and renewed build authority before selected-base acceptance.

### 2026-12-04 09:27 UTC

Coordinator gate passed all configured all-files hooks, including both type checkers and secrets, plus explicit touched-file hooks; complete temporary output is `/tmp/ig-static-jfd34jke/hooks-final.log`. Final144 base/assembler/archive/build cases and23 CLI-adapter cases passed after their respective last edits. The configured gate's20 Namespace errors are corrected without casts, fake required paths or diagnostic downgrades. Final read-only correctness/security/maintainability review found no evidenced source blocker.

The earlier actual tiny Docker stock/boot/SHARE metadata-preservation proof remains narrower than official-base acceptance. Neither selected official base was built. Observed available storage was81,170,857,984 bytes, below the initial43.1/44 envelopes of90,428,217,037/93,861,452,827 bytes before subsequent OCI coexistence/reserves. Those observations are not a new admission decision. Both cached official inputs exist; obtain more capacity and re-admit every actual consuming phase before building either base. No pruning, protected-data deletion, large build, remote or registry effects occurred. Status is Blocked; ticket08 still lacks actual verified bases and ticket06's staging/compatibility input.

### 2026-12-06 02:56 UTC

The user explicitly authorizes purging old local images not being worked on and obsolete remote test images no longer in use. Local cleanup and both official-base builds are within this resume; do not request another per-image grant for a proven eligible image. Existing ownership/reference/recovery guards and complete capacity admission remain. The coordinator observed65 local image references and4 running/stopped containers, with84,668,571,648 project-writer bytes free before cleanup; that is not complete build admission. StockBaseLive owns local Docker/capacity until its handoff.

### 2026-12-06 03:02 UTC

Both official-base builds remain blocked after exhausting eligible local image
cleanup. Fresh inspection covered every image configuration, labels/history and
build records, all four running/stopped containers, local Wolf's on-disk and
effective app references, managed-service configuration and active operations.
The existing exact builder ran Python3.12.8 and imported the current assembly
and inventory modules from the read-only source mount. Required extraction tools
were present. No new builder or application image was built.

Removed43 superseded project builder/SDL-artifact configurations through exact
nonforce `docker image rm --no-prune` operations with fresh identity/reference
checks. The actual filesystem's net available-byte increase over that interval
was270,336 bytes, not the sum of logical image sizes. Docker build-cache records
still retain shared layers. The16 remaining configurations have current
application, builder/tooling, container, official-source or unrelated-resource
roles. Current43.1/44, original43.1 recovery, the last-good application TAR and
both official compressed inputs remain protected. No cache, volume, Nix,
container, userdata or media cleanup ran.

Maintained privileged read-only discovery authenticated overlay2's actual data
and temporary paths. They share the project's ext4 filesystem, with quota not
enabled,84,606,152,704 available bytes and56,587,942 available inodes.
Effective host/daemon memory allowance was about17.5GB; no modeled allocation
uses tmpfs. Existing required recovery allocations remain charged in used space.

Recalculation from the retained same-input assembly measurements and current
assembly formula gives complete initial bounds of89,890,277,069 bytes for43.1
and93,323,512,859 for44, before the maintained4GiB reserve. These supersede the
earlier initial-envelope figures, not the reserve or guard. Both refuse for
bytes, even though conservative inode demand fits. Complete original archive,
physical-layer, import, save/copy and verification coexistence models also
refuse at153,199,932,174 and159,668,981,217 bytes before reserve. These are
conservative upper-bound models, not measurements of new base layers or a
promise that adding only the initial shortfall will suffice. The second build
must additionally charge the first base's actual retained allocations.

The normal-user maintained discovery route separately failed before observation
with `PermissionError` reading `/proc/1/exe`; configured sudo Docker does not
grant host process inspection. Ticket04 owns that shared-operation repair.
Privileged read-only observation established capacity facts without changing
writer/namespace guards or claiming an ordinary-user build succeeded.

No official-base allocation, base verification/reuse, registry or remote effect
ran. Previously passed checks were not repeated; no source code changed.
All acceptance boxes remain unchecked. Local Docker/capacity ownership is
released for coordinator scheduling. Next, provide sufficient permitted capacity,
finish ticket04's ordinary-user discovery repair, re-admit both complete build
plans and run the maintained base CLI with the exact existing builder and reused
official input paths. Do not prune caches or delete protected recovery to fit.

### 2026-12-06 03:13 UTC

Scoped project-cache retirement reclaimed useful space, but neither complete
official-base build is admitted. The coordinator clarified that the latest user
grant includes obsolete project BuildKit records backing unused history. This
supersedes the earlier cache exclusion for this finite operation only, not
ticket18's permanent categories or protection of unrelated/general/Nix caches.

Inspected all700 actual cache records, parents, mutability, reclaimability,
sharing and descriptions against retained image histories and actual BuildKit
build records. Preserved the exact current builder and its input ancestry.
Two standalone SDL/editor images had no current consumer and were not inputs to
either selected-base or debug-image build. Their maintained commands explicitly
rebuild; the verified exported PE and editor SDK remain available. Removed those
two images nonforce with `--no-prune`, rather than retaining speculative copies.

The installed Buildx0.23.0 [prune client](https://github.com/docker/buildx/blob/v0.23.0/commands/prune.go)
accepts an anchored positive-ID regex. BuildKit0.18.2's
[cache manager](https://github.com/moby/buildkit/blob/v0.18.2/cache/manager.go#L1103-L1330)
requires actual reference-free records, unlike recursively reported
reclaimability. The earlier0B historical attempt omitted zero-byte descendant
records; its later successful closure repair is documented in the existing
[cleanup research](../../batocera-v44-upgrade/research/disk-cleanup.md#exact-project-cache-closure-retired-151).
Fresh read-only filtered previews matched each complete eligible descendant
closure before effects.

Three bounded exact-ID filtered prunes, each explicitly confirmed without
`--all` or force, removed exactly219 proven obsolete project cache records.
Independent poststates found no unexpected cache deletion or unselected
identity/parent/description/state change. All14 remaining complete image records,
all four containers and11 volumes matched the expected protected poststate.
Current images, canonical metadata, last-good TAR, official inputs, verified PE
and exported SDK remain. No source, registry, remote or service effect ran.

Across the cache-cleanup interval, net writer-available space increased by
13,189,423,104 bytes to97,767,010,304, with57,031,209 usable inodes.
This is measured filesystem change, not isolated attribution or logical-size
addition. Fresh maintained privileged read-only admission now admits both
initial assembly models, but still refuses complete load/save coexistence at
153,199,932,174/159,668,981,217 bytes before the4GiB reserve. The first base's
future retained allocation must also be charged to the second build. Remaining
private cache is unrelated, insufficiently attributable or protected current
builder/input material; no broader deletion is justified.

No full failed build was attempted and no guard was weakened. Both official
bases, their actual layout/preservation proof and unchanged-base reuse remain
unverified; all original acceptance boxes remain unchecked. StockBaseLive has
no active local operation. Next, provide sufficient permitted capacity, finish
the shared ordinary-user discovery repair, re-admit every phase and build both
selections through the existing CLI. The coordinator owns reassignment and
release of local capacity.

### 2026-12-06 03:16 UTC

Final residual assessment finds eight provably project-owned cache records,
all shared with the retained exact current builder and its input ancestry.
No materially large unused project cache is proven eligible. The remaining
large private entries describe unrelated Python/AI/Node application builds or
generic contexts without sufficient ownership evidence; they remain untouched.
Independent complete image/container/volume poststate already passed with only
the declared SDL image retirements, and all unselected cache identities and
states were preserved at each prune.

Read-only mounted-filesystem inventory found no larger already-available
consumer. The sole persistent local ext4 filesystem has about97.76GB available;
the existing CIFS mount has about28.93GB, and tmpfs mounts are smaller and
memory-backed. No unrelated files were scanned and no mount or daemon-storage
setting changed. StockBaseLive's local operations are settled and ownership is
handed back explicitly. Any next ticket07 execution belongs to a fresh worker
and fresh complete admission, not another cleanup/build in this resumed context.

### 2026-12-06 03:32 UTC

The user explicitly approved the expanded one-time cache scope through `cache_scope=allow_inactive_unshared`: inactive, unshared local Docker build-cache records may be removed even when they belong to other projects or have unknown origin. Active/current-builder records, all existing images/containers/volumes, Nix storage and userdata remain protected. Cache loss may slow other projects' rebuilds; no application/service data or global prune is authorized. The previous finite cleanup has settled and its poststate is the new baseline; do not replay it.

The ordinary-user storage bridge is implemented and its real local read-only success/refusal proof passed. Continue with fresh exact cache eligibility, actual reclaim measurement and complete resource admission. Neither selected base has been built; upper-bound models are not actual successful allocations.

### 2026-12-06 03:58 UTC

Recovered the consumed broader cache cleanup without replaying it. Exactly468
of469 selected records are absent; the supported prune retained one inactive,
unshared, zero-byte Dockerfile frontend record. All13 remaining cache records
retain their recorded identities, ancestry, descriptions, size and use/sharing
state, including all eight protected current-builder records. All14 complete
image records, four containers and11 volumes match the saved baseline after
sorting only complete `Mounts` items. No fields or multiplicities were dropped.

The recovered pre-prune measurement was97,459,228,672 available bytes. Fresh
reconciliation observed201,885,093,888 bytes, a net interval increase rather
than isolated cache-reclaim attribution. Ordinary-user maintained storage
admission now succeeds for both complete conservative phase models, including
153,199,932,174/159,668,981,217-byte load/save coexistence and the unchanged4GiB
reserve. This is first-base admission, not simultaneous two-base admission.
The second build will charge actual first-base retained allocations and obtain
fresh admission after the coordinator's output cleanup.

The exact existing builder remains compatible. Its lockfile, interpreter pin
and license match; package/dependency provisioning declarations match, with
only host test/coverage/type-check configuration differences. Current mounted
assembly/inventory commands run under its Python3.12.8 and required extraction
tools are present. No replacement builder was built.

Saved-base verification previously discarded the exact saved configuration
after validating its intrinsic identity. It now retains those original bytes
beside the verification record. The existing public saved-base command case
passed in0.19seconds, including exact configuration-byte preservation and
ordered-layer refusal before configuration publication. Ruff check and format
check passed the two affected Python files. Prior source checks were not rerun.

Both official bases remain unbuilt at this checkpoint. The current application
TAR and official inputs remain present; old cleanup receipts establish prior
metadata equality but do not contain recoverable per-file stat baselines.
Fresh private stat observations were saved without inventing TAR-byte
continuity. Wait for the coordinator's measured output/resource handoff before
large allocation, then build both bases through the maintained CLI and retain
complete stock/boot/SHARE proof, exact saved configuration and ordered layers.

### 2026-12-06 04:22 UTC

The coordinator completed the separately authorized output cleanup and released
the build lock. It removed18,177 positively generated obsolete objects,
reclaiming5,521,694,720 allocated output bytes. Independent filesystem free
space rose by5,391,478,784 bytes to207,229,927,424. Its existing reference
scanner found no active or unknown-use candidate group; current archive
identity and canonical/current-index bytes were unchanged. This is a finite
authorized operation, not delivery of ticket18's cleanup tooling.

Fresh ordinary-user admission observed207,210,954,752 available bytes and
57,947,147 usable inodes. Both complete first-base phase models still admit
with the existing reserves. Two-base coexistence remains conditional on actual
first-base allocation and retirement of genuinely consumed reference archives.
The current canonical application TAR independently matched its stored sole
OCI layer identity. No repeated archive hashing or protected-image retirement
is needed.

All four shared source files are released to05 for its bounded app-only Canary
packaging integration. Local Docker/base capacity remains exclusive to07.
Neither official base CLI has started; next obtain05's settled source freeze,
then execute43.1 and measure its actual retained roles before44 admission.

### 2026-12-06 05:24 UTC

The first actual43.1 stock-base CLI failed after complete extraction and local
layer load. Saved-image verification correctly refused directory-mtime drift;
no base success or selection was published. The failure affected parents of
traversal-bearing stock symlinks. GNU tar defers creating those links, so
placing original directory records after layer children allowed that deferred
work to change restored parent times.

A tiny real saved-image regression reproduced the same parent-mtime failure.
Physical layers now place original directories before their children.
Assembly format2 invalidates format1 packaging proof. Exact saved configuration
bytes remain retained, and stock ownership, link text, ACL/xattrs and byte
comparison remain unchanged. No field or comparison was weakened.

The actual invocation also exposed a separate source-dispatch fault: mounting
current source did not select it for imports. Initial extraction therefore used
the exact builder's baked assembler, not current phase admission. All maintained
assembly/package/inventory/failed-cleanup and assembly-fixture routes with
declared current-source mounts now select that source. Complete comparison of
the baked/current Assembler shows unchanged extraction/export/metadata methods;
differences add storage guards, FAT inode counting and admission reporting.
The retained schema2 extraction is compatible, but is not relabeled as a
current-code extraction or given invented storage receipts.

Added the explicitly authorized `--stock-base-assembly` recovery option. It
admits only an explicit canonical owned complete generation with matching
selection, upstream/input binding, extraction/inventory contract and complete
stock/SHARE references. Missing, foreign, unfinished, mismatched, symlinked or
malformed references refuse before new layers. Recovery still creates format2
layers and performs the full loaded/saved-image preservation gate.

The final focused batch passed29 CLI/recovery/metadata/reuse and affected
assembly/normal-build caller cases in3.82seconds. All six affected Python
paths passed Ruff and format checks after formatting-only follow-up. A
maintained actual dispatcher fixture used the same exact existing builder and
tiny GPT/FAT/ext4/SquashFS input through `assemble_in_builder`. It observed the
current disk, boot and expanded-stock admission receipts, not just a
`PYTHONPATH` argument. That invocation plus narrow checks took20.82seconds,
removed its owned temporary products and created no image or copied checkout.
It is dispatch mechanics evidence, not official-base acceptance.

After durable intent and a fresh empty reference guard, retired only failed
verification's duplicate save/copies/unpacked tree. Complete original
extraction, physical layers, exact loaded format1 candidate and saved config
remain. Fresh ordinary-user recovery admission observed156,431,208,448 bytes
available and admitted133,974,203,916 bytes of complete additional coexistence
plus unchanged reserves/floors. Already allocated original references and the
failed candidate remain charged in observed used space. The actual43 recovery
CLI is now running; neither selected base is accepted at this checkpoint.

### 2026-12-06 05:38 UTC

The actual43.1 retained-extraction recovery CLI returned0. Complete comparison
verified112,729 stock/boot paths, original file bytes and metadata, and complete
SHARE. Exact saved configuration and all three ordered layer identities bind
that proof. Physical layers are8,998,787,072,7,720,856,576 and20,480 bytes,
each below the9,000,000,000-byte limit. A read-only networkless container runs
the stock Python3.12.8. This is actual selected-base proof, not a tiny fixture
or ordinary application/native qualification.

After fresh process/file/container and both on-disk/effective local application
reference guards, removed only the superseded new format1 candidate through
nonforce `image rm --no-prune`. Its complete physical layers and saved config
were still retained at image removal. The verified format2 base then supplied
current recovery, allowing retirement of the obsolete format1 physical copies
and successfully consumed original stock/SHARE archive references. Current
format2 layers/config/proof, original official compressed input, inventories
and compact original failure facts remain.

Actual allocated-block measurements cover16,745,689,088 bytes of retained
output/inventories and16,978,599,936 bytes in the exact new daemon layer
directories, totaling33,724,289,024 bytes. Those directories are not shared
with the original14 protected images. Daemon metadata outside those measured
directories and unrelated writes remain charged in observed used space.
Filesystem availability was173,092,675,584 bytes. This is not subtraction of
Docker logical Size.

The first base remains resident; no temporary retirement or reload of a verified
base replica was needed.44 and unchanged43 proof reuse are still pending.
A bounded native_remote.py source-edit window is now with05. Resume after its
settled source freeze, then consume that source for fresh complete44 admission
and run the maintained normal44 stock-base CLI.

### 2026-12-06 06:09 UTC

Both actual selected-base scenarios now pass. After05 returned its coherent
storage-helper source freeze, fresh ordinary-user admission observed
173,136,568,320 available bytes and admitted44's complete159,668,981,217-byte
phase model plus the existing4GiB reserve. The first base's actual33.72GB of
retained output/store roles, and remaining daemon metadata, were already charged
in observed used space. No logical image-size credit or lowered floor was used.

The normal44 stock-base CLI returned0 in692.96seconds. Its current assembler
recorded actual disk, boot and expanded-stock byte/inode/quota admission.
Complete saved-image comparison verified121,713 stock/boot paths, original
bytes/metadata and complete SHARE. Three physical layers are8,999,874,560,
8,376,861,184 and20,480 bytes, all below9GB. Exact saved configuration and
ordered layer identities bind the proof. A read-only networkless container
runs stock Python3.14.5. The upstream binary revision remains explicitly
unknown for44; no replacement revision was invented.

Fresh guarded retirement consumed only44's original comparison archives after
success; current image, complete physical layers/configuration, inventories and
proof remain. Both normal unchanged-base CLI invocations returned0,43 in
9.32seconds and44 in8.54seconds. Selection/proof bytes, proof mtime, attempt
directories and physical-layer inode/mtime/size stayed unchanged despite the
original comparison archives being deliberately absent. No stock extraction,
layer export, save/load or new attempt occurred during those reuse checks.

Final complete protected poststate passed before resource handoff. All original
14 image configurations, four containers and11 volume records matched their
saved baseline. Only top-level Docker ContainerInspect `Mounts` arrays were
sorted by complete items; nested mount declarations, argv/environment, layer
order, every field and item multiplicity remained intact. The16 actual images
were exactly the original14 plus both new verified bases. All13 complete cache
records, including all eight protected current-builder records, were unchanged.
Canonical application-manifest bytes and current application TAR/official-input
device/inode/size/mtime/ctime/mode/ownership matched the protected observations.
No repeated TAR hash or source-confirmation suite ran.

Actual retained output/inventories allocate34,150,567,936 bytes and unique new
daemon layer directories34,632,314,880 bytes. Other daemon metadata remains
charged in filesystem used space. Final measured availability was
138,002,505,728 bytes with57,682,889 usable inodes. Both verified bases stayed
resident throughout their coexistence; no temporary verified-base eviction,
restore or protected-image removal was needed.

The coordinator independently consumed43's actual selection, proof, saved config
and regular physical-layer files without repeating stock work. Source and
Docker/base-capacity ownership are now explicitly released. All original
behavioral acceptance criteria are observed and checked. Final shared
hooks/typing and independent whole-ticket review remain with the coordinator,
so status is not yet Done. Ordinary application derivation, native/runtime
qualification, activation, registry publication and remote acceptance remain
separate and unchecked by this ticket.

### 2026-12-06 06:17 UTC

Coordinator consumed44's actual format2 selection,121,713-path/SHARE proof, saved configuration and three bounded regular layer files, alongside the earlier43 inputs. Both selected immutable identities and ordered layers agree with their saved configurations/proofs and `both-bases-handoff-private.json`; no stock comparison, hash, save or CLI reuse was repeated by the coordinator.

Independent read-only `BaseArchiveReview` and `BaseRecoveryReview` found no evidence-backed correctness/security blockers in the scoped07 producer/consumer and recovery/dispatch/lifecycle paths. They inspected both actual retained selections/configurations/proofs and relevant tests without effects or large-archive reads. Lack of direct tests for every malformed-archive branch is not evidence of a defect or a reason to add count/wiring tests. Final shared hooks/typing remain pending while ticket05's source batch is open; no new application/native/publication acceptance is claimed.

### 2026-12-09 08:16 UTC

Rechecked the actual base selections. Docker inspected both local
images and returned the exact configuration and ordered layers from
their build records. Both retain their inventory verification,
assembly, stock and SHARE manifests, and all declared layer files.
The new ordinary v44 build reused the verified base. The prior
metadata review still applies and all nine all-files hooks passed.
Neither stock base was rebuilt or published.
