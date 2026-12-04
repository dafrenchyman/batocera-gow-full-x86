# Research: disk retention and cleanup

Privacy note: `PROJECT_OWNER` is a redacted personal account namespace, not a real replacement account.

## Question

Which obsolete project artifacts can be removed without interrupting services, losing experiment evidence or losing a verified way to recover the previous published binary?

## Context

The user requests removing old disk-heavy artifacts, including the previous version if recoverable from GitHub, and keeping this workspace current. The user also reports restarting Wolf again. That report supersedes prior service/activity baselines, not historical failure evidence. See [exploration](../explore.md) and [local-first diagnostics](local-first-diagnostics.md).

Cleanup authorization covers exact obsolete project-owned files and unused images. It does not cover running or referenced containers/images, userdata, media, configuration, registry deletion, arbitrary host caches or broad Docker prune.

**Current disposition, 2026-11-28 20:28UTC:** The later aggressive obsolete-experiment authorization retires the remaining local5295777252-byte corrected stock-root research SAVE for old image `0cffe2e0…`. This supersedes its historical keep/reload instructions below, not the protected migration snapshots. Current normal D image/TAR/canonical manifest, both official compressed inputs and compact old research/stock inventories remain. Exact restoration of that old research binary from the removed SAVE is no longer available.

Actual retirement records a regular owned single-link file, four container-mount checks and440-process/12185-FD/15-mount-namespace scan with no hits/errors. Removal increases observed local availability by5295824896bytes to105776238592; current protected-file metadata and canonical manifest bytes remain equal. This is not future build admission. No Docker, remote, registry, service, source or userdata mutation ran. The separate cache inventory does not establish ownership of the large generic/other-project BuildKit caches; none was pruned.

## Method

Local and remote cleanup have separate mutation owners. Local cleanup inventories generated artifacts and Docker references, verifies binary recovery through GHCR, checks live process/mount/container use, removes exact candidates and compares protected state. Remote cleanup uses a fresh post-restart activity/resource baseline and applies the same ownership/reference limits. Each owner records exact commands and removal/retention reasons.

## Evidence

The cleanup compared complete candidate ownership and live references before exact removals, then independently compared protected image, container, configuration and recovery state. Immutable GHCR manifests and every referenced config/layer blob were available before historical published images were removed. The observations, command outcomes, preservation scope and expiry limits are summarized below; source availability alone did not establish recovery.

## Findings

### Local cleanup completed

Available filesystem space increased from 13,897,469,952 to 197,463,465,984 bytes across the cleanup, approximately 170.96 GiB. Ordinary concurrent host writes affect filesystem totals. Allocated `output/` usage fell by 133,467,136,000 bytes; Docker image removals also reclaimed space.

Removed 135 exact generated-file/extraction candidates and 12 unreferenced project image identities:

- Three old 43.1 assembly root archives and three packaging root archives.
- Rebuildable bridge archive and 124 generated synthetic fixture disks.
- Original failed v44 layer archives, redundant corrected secondary archive and duplicated extracted FAT tree.
- Three historical published project images, failed original v44 image, seven obsolete untagged project builders and one obsolete untagged SDL artifact image.

The live-reference scan checked 415 processes across 16 mount namespaces, all container binds including stopped containers, and loop devices. No candidate users were found. After cleanup, 2,399 protected file snapshots and all four existing container identities/configurations/mounts/states/start times were unchanged. No prune, forced image removal, volume removal, service interruption or registry mutation occurred.

### Previous published binary is recoverable

The previous publication manifest remains byte-for-byte unchanged. Before removing historical images, the worker retrieved each immutable GHCR manifest, verified its digest/config identity and received HTTP200 for every referenced config/layer blob. Source availability alone was not treated as binary recoverability.

The previous published image can be recovered without relying on mutable `latest`:

```sh
sudo docker pull ghcr.io/PROJECT_OWNER/batocera-gow-full-x86@sha256:8108835df8f5b54b89137051a6d261720f07a7f89a67d862904e2c867404a3b5
```

Its image/config identity is `sha256:762fb24866fd04329148c1f973d4d1df6c4e926b9170039ad492e9dae5762ff7`. Registry availability was verified at cleanup time, not guaranteed against future deletion.

### Current v44 inputs retained

- Corrected local image `sha256:0cffe2e0dfc212197d185fe72497c8e5184c05fa05cc8bc1de8dc7db04a7710f`.
- One canonical transfer SAVE, SHA256 `12dd42a72fddfe6f7a153990ff06fbc6dfdfa742b8a817aadbc33d937a3408b9`.
- Verified official compressed v44 source, SHA256 `6392fdd5f554113afdd96d81082f986dcc52272132cc0b33de1bac731d5e5106`.
- Official 43.1 compressed source, small inventories/manifests/reports, diagnostic helpers and current builder/SDL images.

The removed FAT tree and layer/root archives are no longer available at their historical paths. Existing research references describe observed artifacts at experiment time, not current cache availability. Recreate extracts from the retained verified source or recover corrected layers from the canonical SAVE. Loading that SAVE restores the exact image ID but no promised tag because its saved manifest has no RepoTags. Old assembly/bridge caches need regeneration and verification before reuse.

### Remote cleanup completed after the user restart

Removed six obsolete unreferenced project images: `b90087a9`, `b332ca10`, `3a00cff5`, `9b3bff48`, `a9c77547` and `a48b179f`. Exact IDs, labels, source/recovery evidence and repeated non-use checks are in the remote report. Deletion used exact non-force `docker image rm --no-prune` calls. The two historical published images had fresh immutable manifest/config/blob checks before removal.

Remote available space increased from 306,245,632 to 110,927,417,344 bytes, a measured increase of 103.02 GiB. Usage changed from 100% to 93%. All 77 container identities/configurations/mounts/states, 133 remaining image metadata records, live configuration/profile and captured home/socket metadata matched the fresh post-restart baseline.

Retained current configured production image `c0cf25d6` and beta image `762fb248`, plus the unregistered native-qualified rollback/reference images `1709a0f9`, `41925a2d` and `109c14e2`. Retained the approximately 371 MiB Xenia prefix-repair backup because it is a userdata recovery backup, not proven obsolete. No archives, volumes, unrelated images, shared caches, userdata or services were changed.

Wolf/Pulse were already healthy after the user's restart and remained healthy through cleanup. Parent independently verified zero sessions/lobbies, both services running, a real Unix pulse socket and successful server/sink/client queries. No audio repair, chown or restart was performed by cleanup. This establishes server-side baseline health, not heard/streamed client audio or a repaired teardown defect.

### After04: superseded verification copies removed

After actual118 acceptance and the final04 stable570-file gate, the coordinator removed only four obsolete owned `final-hooks-*` checkout copies from the117/118 preparation gates. Their measured pre-removal allocated size totals108,216,320 bytes. All four paths were independently verified absent and their compact failed/successful hook records retained. The final04 accepted source checkout `final-hooks-c07e0_a0`, current145/fullTAR, all image/media/userdata/recovery state and the actual source/index were retained. No Docker or remote operation occurred. The allocated size is not an isolated measurement of filesystem free-space gain. Exact paths and retained evidence.

Ticket01's implemented normal replacement policy is separate from this bounded diagnostic cleanup. Before the next new-source build, retain its unchanged expanded-space admission and use a fresh exact unused-image/reference audit plus scoped clearance if another obsolete experiment must be retired; never prune unknown output records or delete the last verified candidate to fit an unverified attempt.

Earlier119's read-only local audit observes87,333,240,832 available bytes against the unchanged103,718,148,719-byte build floor. The configured `sudo -n docker` engine has53 images and4 containers; current145 remains present. Exact older experiments3c06 and65b each have17,382,908,247 logical bytes, no current container references and one layer unshared with the other images. This is historical observation, not current deletion authorization, a complete protection/source audit or a guarantee of reclaimed space. Any proposed minimum3c06 retirement still needs fresh exact guards and separate release, retaining current145/fullTAR,65b and native31/legacy183 recovery. No image was removed by that audit. Actual119 capacity/reference audit.

### During05: retired local test fixtures removed

The coordinator removes only the exact old120/121/122/124 pytest basetemp trees
recorded by their retained command and numeric terminal receipts. The four
directories total1,647,931,392 allocated bytes by `du`; older83/110 targets are
already absent and are not reported as removed in this action.

Admission checks root ownership, unchanged top inode/device, nonsymlink roots,
same-device subtree and known root-owned simulated JSON receipts. A privileged
read-only audit checks286 live userspace processes' arguments, environment,
cwd/root/descriptors, mappings, mounts and Unix socket paths: no uses or
unreadable processes. Kernel threads/zombies are excluded explicitly. The
auditor's own argv/environment provenance is not counted as application use;
its filesystem handles remain inspected. No signals or service effects occur.

Plain exact-path `rm`, without sudo or a glob, removes all four trees; independent
checks observe them absent and current125/interrupted123 temporary state intact.
Available bytes rise84,998,225,920→86,649,663,488, a net1,651,437,568-byte increase
while125 continues writing. This is not isolated physical attribution or a
future capacity promise. Images, the sole full145 TAR, maintained source and all
retained suite/coverage/failure reports are outside the selected paths.
Exact admission
and observed outcome.

## Automatic output retention requirement

Planning-time intake, retained historically: the user requires only the most recent built image under local `output/`, rather than accumulated historical payloads. Ticket01 now implements the recognized-output normal replacement policy; this intake did not authorize pruning unknown Docker/cache/remote storage. The manual cleanup results above remain distinct observed actions.

The pre-cutover source inventory explained the accumulation:

- `src/batocera_gow/host/build.py:331-367,392-423` creates the historical observation and `packaging-<source tag>` generations without retiring completed older generations.
- `src/batocera_gow/builder/assemble.py:210-230,548-564,753-785` retains stock root/SHARE archives and a final root TAR after removing successful extraction trees. Cached assembly validation expects those archives; intentional retirement must be distinguished from corrupt cache, with rebuild from the verified compressed input instead of a broken reuse attempt.
- `src/batocera_gow/host/build.py:425-532` verifies stock/image/source/runtime evidence before image promotion and writes a successful build receipt. It currently unlinks canonical build/publication receipts at build start, so preserving a usable last-good artifact/evidence during replacement needs staged promotion, not deletion based on newest directory name or mtime.
- `src/batocera_gow/host/image.py:33-118` streams `final-root.tar` into Docker rather than retaining a necessary second Docker-save file. Retention must not introduce a duplicate multi-gigabyte archive.
- `tests/integration/local/test_build_boundaries.py:225-252` already checks fresh failed-assembly cleanup with preservation of an unrelated sentinel. It does not cover cross-generation retention, failure after assembly, last-good preservation or active-reference refusal.

Apply a single global latest-successful-image policy across local build variants, not one payload per release/source. Retain compact evidence and the current usable final image artifact; retire obsolete intermediates once no longer needed, and remove owned partial payloads after failed attempts. Keep the previous usable image/evidence until the replacement passes verification. Protected active references are explicit cleanup deferrals, not permission to stop users or pretend the single-image bound was met.

Replacement may temporarily require old plus new payload space. Preserve existing expanded-space admission checks and report insufficient space; this requirement cannot guarantee that builds never exhaust disk or authorize deleting the last good image to make an unverified attempt fit. No build, cleanup, test or remote action was run for this source inventory.

## Dead ends / failures

The first read-only local process scan timed out before mutation. A revised scan completed. Docker mount-array ordering caused an initial comparison difference; canonical comparison established unchanged mounts. Neither is an application/runtime failure. No application tests, builds, linters, formatters or native trial ran as part of cleanup.

## Reusable artifacts

The reusable cleanup contract is exact ownership, complete live-reference visibility, a separately authorized finite action and independent post-action preservation. Immutable registry manifest/config/layer availability, not source availability, established historical binary recovery. Availability and free-space observations expire; refresh them before another action.

## Decision impact

Local and remote disk pressure is relieved without deleting the current experiment inputs or failed-attempt evidence. Follow the same retention policy after subsequent experiments. The reported user restart and independent protocol check establish a healthy idle baseline for a bounded input-only diagnostic, not rendering/lifecycle acceptance.

## Follow-up questions

Earlier execution130 recovered128 after an editor restart. Full125/audit,126 statics and retained129585-file stable all-files proof passed for the pre-loader-fix source. The first protection capture127 found86,222,098,432 available bytes,17,496,050,287 below the unchanged build floor. That was a real blocker, not native failure. Current133/138 progress follows at the end of this section.

Parent separately audited and removed only the completed125 pytest fixture tree. Admission bound its completed command/exit0, unchanged filesystem identity, user ownership and mode0700,39,487 entries/1,973 unfollowed symlinks, no cross-device entry and no unexpected non-user ownership beyond root-owned regular test JSON. Privileged read-only audit checked289 live userspace processes plus149 kernel/zombie classifications, with no argv/environment/cwd/root/fd/maps/mount/network-socket use or unreadable-process errors. Exact non-sudo removal returned0; target absent, interrupted123 and retained125 coverage/report evidence still present. Measured net available-byte increase was428,036,096, not a promise about unrelated concurrent writes.

Separately authorized retirement128 removed only unused old3c06 and its two aliases once, without force/prune/fallback/retry. All45 before/immediate/after observation statuses, independent finalizers and terminal checks pass. Actual104,317,599,744 bytes/57,728,534 inodes passes the unchanged103,718,148,719-byte/1,000,000-inode floor on all four paths; all52 other full image records remain unchanged. Parent retirement review.

Ordinary build128 then succeeds as new imageef71, preserving stock121713 paths/metadata. Maintained durable verified replacement retires the old145 TAR only after verified replacement;145Docker/65b/native31/legacy183/production43/unrelated state remain preserved. New full TAR is17,477,806,080 bytes/SHA0c0c4fbd. Installed stockPython3.14.5 and both supported hook/adapter smokes pass with independent cleanup. Global retention still reports `deferred` and `one_current_output=false` for historical protected/unknown payloads; this is not a global one-payload claim. Actual post-build capacity86,413,316,096 bytes is not a fresh future admission. Build review, installed result. Next is separately admitted transfer/native qualification using its distinct actual-TAR-derived capacity floors, not another normal build or broad cleanup.

The latest user permission covers more aggressive removal of unused older project-created images on both machines. Local130 audits every image and all four running/stopped containers, checks actual project/configuration references, and proves ownership of obsolete builders from their exact project entrypoint and Docker history. One non-force `docker image rm --no-prune` returns0 and removes exactly31 image identities:23 older untagged builders, seven tiny labelled test images and the superseded local Wolf backport trial. Every other full image record is unchanged. Full container records compare equal after sorting only Docker's unordered `Mounts` list. Currentef71, last qualified145, named65b recovery, current builder, selected official Wolf image and unrelated resources remain. Admission, command, final independent comparison.

Local logical image sizes do not measure physical reclaim. The initial image removal changes observed available space by only5,165,056 bytes. Docker reports86.02GB of build cache, much of it unrelated. A read-only exact-ID filter selects38 immutable, reclaimable, unshared records with the project's unique environment-install command; the one bounded filtered cleanup returns0 but reports0B and removes no cache records. Why remains unknown. No broad prune or retry follows, and no cache-space recovery is claimed. Final local observed availability is86,395,891,712 bytes, not a fresh future build admission. Cache selection, actual cache command.

Wolf130 audits all139 images,79 running/stopped containers,18 effective app image references and69 on-disk resource files. It finds eight full-x86-owned images and no remote project builders. Only obsolete failed22 image `sha256:b83406817e584bc1207e635060f6d7405eebcc68c2b79a3a14cbf91e40a86b38` is eligible; its project labels match retained ownership/failed-run evidence, with no container, effective/on-disk or child-image references. Exact separately released `docker image rm --no-prune` returns0 once in4.16seconds. Independent comparison confirms only that image disappears, all138 remaining full image/hash bindings and79 normalized container/hash bindings remain equal,106 volumes and all69 resource files/profiles are unchanged, and Wolf/API/Pulse remain healthy. Existing session/lobby counts remain2/2. Current local source/image/archive snapshots match before and after. Observed available bytes rise by19,109,793,792 to54,980,640,768; concurrent writes prevent exact reclaim attribution. Plan, actual outcome, independent parent review.

Both operational cleanup grants are consumed. The separately released130 read-only admission returns1 after59.09seconds at `native/admission121.py:187`, the whole resolved-settings digest comparison. All15 original resource groups and all five source/DAG/maintained-copy finalizers pass and retain exact hash-bound evidence; resident inspection/topology/transfer were not reached. `HostSettings.resolve` merges the whole process environment, and the retained historical hash has no saved per-key baseline. The differing keys/cause remain unknown; no application setting change or LabWC failure is established. Parent independently authenticates the completed prefix without making the failed admission pass. Actual failed admission, prefix review.

Continuation131 passes0 with all five source finalizers and actual missing-image/capacity/topology checks. It consumes authenticated historical130 data without recollecting it. The distinct finite transfer then passes0, loading exactEF with matching full ID/Config/orderedRootFS, all45 before/immediate/after group results and five terminal finalizers. Wolf's observed available space after loading is37,261,332,480bytes; the earlier55GB measurement belongs to post-cleanup/pre-transfer, not current loaded capacity. Actual continuation, actual transfer.

The owned frontend131 run fails during early startup before diagnostics/receivers; cleanup and all eight non-machine finalizers preserve protected resources/source/health. The targeted133 passive Docker event/log diagnostic captures application exit1 and a project hook-admission rejection before LabWC starts, with all45 fresh groups/eight inner non-machine/six outer finalizers and reader cleanup passing. No disk-space failure is established. The precise inner hook-output/stat mismatch remains unresolved. Next inspect the actual versioned NVIDIA source volume read-only and prepare an isolated CPU-only/networkless/no-gaming-device loader control on Wolf with the volume read-only, avoiding bulk driver copies and another image build. Missing full historical app environment/groups remain explicit; this is not whole native reproduction/acceptance. No further cleanup, build or full test replay is inferred. Current candidate/archive, production/profile/container references, unrelated resources and required recovery inputs remain protected.

The isolated135 CPU loader control completes using existingEF and the actual driver volume read-only, with no bulk driver copy or image build. It reproduces a Nix64 `$LIB`/32-bit CUDA warning defeating strict hook admission; removing only the two loader keys clears that warning. All45 group statuses/six finalizers, exact owned-container removal and independent absence pass; driver metadata/headers remain unchanged. This is mechanism evidence, not native qualification. A scoped helper/stock-child environment fix and cheap code control come before any further normal build/capacity decision. No additional image deletion is inferred. Actual135 outcome.

Current owner133 has implemented the bounded loader split. Cheap control139 observes actual strict hook/application success in existingEF with the exact new module, but its compound service-reporter empty-stderr assumption fails and remains recorded. No current-source image/native pass is claimed. Full137 fails under the coordinator's inherited relative PYTHONPATH; corrected public packaging/qualifier specimens pass unchanged code, and full138 is running after corrected preflight. No further cleanup or new normal build has run.

Retained139 records show exact image145 already exists on Wolf with matching full ID, complete Config and ordered RootFS. Local65b is not in Wolf's complete inventory and remains a unique protected recovery copy. A possible local145 duplicate retirement must first migrate its explicit recovery protection to the preserved exact Wolf copy and freshly clear actual145-specific references. It is not yet authorized or executed. Observed85,843,505,152 available bytes remain below the unchanged103,718,148,719 build floor.145's logical17,382,908,376-byte size does not establish physical reclaim or sufficient post-removal capacity.

The earlier cache filter uses the documented anchored `id~=` selector. Docker's [primary buildx prune reference](https://docs.docker.com/reference/cli/docker/buildx/prune/) confirms that syntax and says `--all` includes internal/frontend images; it does not justify broadening cleanup of the selected project records. The0B outcome remains unexplained. No unchanged retry, `--all` or broad prune follows this documentation check.

At the full138 checkpoint, corrected source passes3,323 tests/one capability skip and its own-run canonical80.05% application-line audit, with all six source bindings unchanged. The failed137 context stays failed. Maintained142 subsequently passes585 files/four clean rounds, stable twice with unchanged index. The following recovery-preserving cleanup changes resources, not product code or native qualification. Current-source review.

### Recovery-preserving capacity restored (143–145)

Readonly143 authenticates actual145-specific references, complete resources, exact already-present Wolf145 recovery, unique local65b and historicalEF image/archive/ownership. All30 raw before/after statuses and five finalizers pass. Its outer tool exposes completion but no numeric exit; no numeric0 is invented. After separate source review and fresh before/immediate/last reference/alias/remote checks, actual144 `docker image rm --no-prune` returns numeric0 once. Only the two local145 aliases, image and unique layer disappear. All45 raw statuses/six finalizers/20 checks pass; all22 other local images and139 remote images remain unchanged. Observed available bytes rise17,707,884,544 to102,648,442,880, still1,069,705,839 short. The parent review records actual local absence and preserved remote recovery; no future review or local presence is fabricated. Actual retirement review.

Parent145 removes only the two completed137/138 pytest basetemp trees and one older project pytest tree. The first two bind actual completed commands/returns; the older tree has no locks, synthetic project fixtures and no current protected-input overlap. Privileged read-only inspection covers436 processes/12,939 descriptors/15 mount namespaces/seven network namespaces, with no holders/errors; all entries remain on the admitted filesystem. The only non-user ownership is84 root0644 regular JSON test outputs in each completed-run base; all directories are user-owned. Each base has one known empty0600 test directory, removed by exact nonsudo `rmdir`0 rather than chmod or repair. Exact nonsudo one-filesystem `rm`0 removes the three trees without following symlinks. Seven original failed137 reports are first preserved byte-for-byte,34,867 bytes, with their original-path mapping and integrity comparison retained.

Observed net availability rises1,199,120,384 bytes. Fresh observations on project/Docker/TMPDIR/Nix-store paths all report103,867,183,104 bytes/57,736,079 inodes, above unchanged103,718,148,719/1,000,000 floors by149,034,385 bytes. Full Source142/585 actual-copy/index authentication returns0 afterward; canonical build/retention/coverage, currentEF archive identity/size/times/ownership, required recovery and interrupted123 remain intact. No Docker/remote/cache/extra-image action accompanies fixture cleanup. This narrow snapshot is not future admission: settle the maintained notes, refresh all-files/full freeze, then require actual ordinary new-source build/installed/exact transfer/native proof. No unique65b/currentEF/archive/remote145 deletion or lower floor is authorized to force the build. Admission, actual commands, independent post-verification.

### Actual loader-fixed replacement, transfer and native limit

After147's585-file/four-round/stable-twice source gate, one original normal145 build passes numeric0 in932.03seconds. Fresh four-path103,806,296,064-byte admission exceeds the unchanged floor by88,147,345 bytes; no optimistic reclaim assumption is used. New68864/source67b078e1 preserves121713 stock paths/5531 additions, exact current loader module, full Config/orderedRootFS and17,477,806,080-byte root0:0 TAR/d4f38894. All20 terminal checks/30 recorded before-after statuses/five finalizers/full local comparison pass. The original immediate source/release/capacity assertion has no separate full immediate15-group receipt. Maintained durable verified replacement actually retires EF's predecessor TAR; EF Docker images, exact remote145 and unique local65b remain intact. Only the new app/builder and ordinary builder-tag move change local image records; all139 remote images/79 containers/106 volumes/profiles/config/health/protected inputs remain. Observed after-build availability is85,912,199,168 bytes, not new normal-build admission. Global retention remains deferred/one_current_output=false for protected/unknown payloads. Actual normal145 review.

Installed145 then passes actual stock Python3.14.5 packaged qualification and both supported hook/adapter smokes on68864 in19.34seconds. Five Docker commands return numeric0/empty stderr; all45 fresh group statuses/six finalizers and independent owned-container absence pass, preserving current image/stock/recovery/source/canonical data. No image deletion, bulk driver copy, transfer or gaming-device operation accompanies installed smoke. Normal/installed outer actor numeric exits remain unexposed; the numeric0 claims belong to the recorded CLI/Docker commands. No native/controller/MrBoom or global retention acceptance is inferred. This installed snapshot precedes the actual transfer below; local space being below the build-start floor is not a reason to repeat its successful build. Actual installed145 review.

Actual transfer145 passes all three pipeline exits, full loaded68864 ID/Config/orderedRootFS and45 fresh protection groups/five finalizers. The pipeline streams save/gzip directly into remote Docker rather than writing a separate remote transfer archive. Only688 is added among remote images; other image/container/volume/profile/config/session/recovery state remains unchanged. Actual after-transfer availability is85,836,976,128 bytes locally and19,499,630,592 on Wolf, not the earlier55GB or37GB snapshots and not admission for another normal build or transfer. Future replacement requires fresh capacity and verified-unused cleanup without deleting the current usable image/archive. Independent transfer review.

Native150 then starts LabWC and passes its frontend rendering subset, but the combined run fails at the legacy receiver environment guard with all five scenarios not-run. Parent verifies all45 fresh groups, complete local/remote resource comparisons, independent owned cleanup and healthy services. No additional image removal or transfer occurs; neither controller/MrBoom acceptance nor the global one-payload retention bound passes. The remaining diagnostic/receiver port will require its own changed-source gates and normal replacement; repeated unchanged builds are not a repair. Actual native/visual review.

### Exact project-cache closure retired (151)

The earlier130 action remains a0B outcome. Saved and fresh cache graphs show that each of its38 selected project UV-install records has one omitted zero-byte `[9/9] WORKDIR /work` child. All76 records are immutable, reclaimable, unshared regular cache. The live default Docker builder reports Buildx0.23.0 and BuildKit0.18.2. Their [versioned prune client](https://github.com/docker/buildx/blob/v0.23.0/commands/prune.go) and [cache manager](https://github.com/moby/buildkit/blob/v0.18.2/cache/manager.go#L1103-L1205) distinguish actual reference-free prune eligibility from disk usage's recursive reclaimability reporting. This establishes a mechanism and a different bounded selection, not direct instrumentation of130's internal decision.

Parent151 freshly checks the complete76-record closure and preserves all24 full image records, four normalized full container records, ten full volume records and11 protected file identities. Compact files retain their hashes; large stock/recovery/current archives retain exact metadata, not a newly claimed full-byte checksum. One exact-ID filtered prune with explicit confirmation, no `--all`, force flag, image deletion or remote operation, returns numeric0 in6.60seconds. All76 selected records disappear, all562 unselected cache IDs and their identity/parent/description/state remain, and every protected resource comparison passes. Last-used/usage counters are not claimed byte-identical after parent references release. Admission, actual command, independent post-comparison.

Docker reports3.007GB logical cache retirement; observed available space rises3,496,812,544 bytes to89,276,952,576. Concurrent writes prevent exact physical attribution. This is still below the unchanged103,718,148,719-byte build floor and is not a new build admission. No image/recovery role changes, remote cleanup, source qualification or future cleanup grant follow.133's separately authorized source/test port runs against mutable product files; the cache-only operation neither freezes nor qualifies them.

### Unused failed EF images retired on both hosts (152)

The current688 normal/installed/transfer evidence and actual LabWC startup replace EF's recovery role; EF failed before display startup and supplies no unique controller or MrBoom qualification. Parent explicitly approves retiring both unused EF copies, not pretending an identical fallback survives. Historical143 contracts, EF provenance and failed outcomes remain unchanged. Current688 on both hosts and its TAR, unique local65b and exact remote145 remain required. Future effects must bind the actual152 retirement and retained inputs rather than replay historical EF-present actors.

Fresh local and Wolf inspections find no configured, container, shared-layer, mount, process-map or descriptor references to EF. Local removal of its two exact aliases returns0 in4.14seconds; separate Wolf removal of its exact untagged ID returns0 in4.80seconds. Both use `docker image rm --no-prune`, without force, fallback or broad pruning. Independent post-removal scans confirm only EF disappears. The recorded bindings for23 other local images/four normalized containers/ten volumes/11 protected files and139 other Wolf images/79 containers/106 volumes/69 resource files match. Current688/remote145 retain full records; Wolf health, profiles and two sessions/two lobbies remain unchanged. Large archives are checked by exact metadata, not a newly invented full-byte hash.

The remote container comparison binds exactly `Id`, `Image`, `Config`, `HostConfig`, `State`, `Mounts`, `Name` and `Created`. It does not independently bind the other15 full-inspect fields, including `NetworkSettings` and `RestartCount`. Historical150 full records remain expected inputs, not fresh152 observations of those omitted fields. The saved-input coverage analysis records the exact coverage and image-environment representation limit. No complete fresh15-group admission is inferred from this retirement.

Observed available space rises17,717,194,752 bytes locally to106,987,679,744, and17,717,415,936 on Wolf to37,208,485,888. These are measured net changes, not isolated physical attribution or fresh build/transfer admission. No controller acceptance, source qualification, service change or further deletion authority follows. Recovery-role decision, local settlement, Wolf settlement, actual combined baseline.

### Unused688 images retired; preserved22f5 recovery adopted

Normal169, installed169 and transfer171 establish22f5/source4f38dc87 as the preserved predecessor for the new receiver correction, not as current-source/native qualification. Parent authenticates their actual artifacts and both host-specific full image records, copies the original manifest/retention metadata without duplicating the TAR, and streams the17,477,928,960-byte retained TAR through `sha256sum`: actual exit0, SHA279bfa174e96e8578101429d6f1322686f7df74d0ce2114155350c49a0031ea9. Its device/inode/size/mode/mtime/root ownership match. Historical159/152 records stay unchanged. Old688's TAR was already retired by169; no additional TAR deletion is claimed.

Fresh scanners bind exact688 labels/aliases or untagged ID, all images/running and stopped containers/volumes, graph/shared-layer/config references, and positive process/namespace/descriptor visibility without hits or errors. Remote configuration discovery follows current Compose labels and Nix files rather than freezing an old path list; reference checks and hashes use the same file bytes. After source review and pure keeper-drift rejection controls, separate one-use dispatches run `docker image rm --no-prune`: local two aliases return0 in4.75seconds; Wolf exact full ID returns0 in4.56seconds. No force, broad prune, service restart, container/volume removal or production profile change occurs.

Independent post-scans authenticate all remaining complete image/container/volume records, normalizing only Mounts-array order: local24 images/four containers/ten volumes; Wolf139 images/78 containers/106 volumes.22f5, local65b and remote145 remain intact. Subsequent read-only health audit returns0: Wolf identity/start time, running state, Pulse socket/queries, effective profiles, all configuration-file records and protected-root metadata match. Session/lobby counts remain2/1; session identities are not claimed. Source six, canonical169 metadata hashes and retained TAR metadata remain unchanged.

Observed net available space rises17,717,309,440 bytes locally to104,173,162,496 and17,717,403,648 on Wolf to37,161,738,240. These are net filesystem observations, not isolated physical attribution. Local space only narrowly exceeds the original103,718,148,719-byte floor; fresh byte/inode/topology checks are still required before building. Future actors must use reviewed22f5 recovery bindings, never a live688 requirement or consumed grant. Deliberate adoption/dispatch scope, actual receipts and independent settlement.

### Closed168 fixture retirement and normal180 replacement

Fresh capture180 passes all30 before/after groups and five finalizers, but its actual capacity falls below the unchanged103,718,148,719-byte build floor. No build is admitted on that snapshot. The completed168 suite's actual CLI0/1266.97seconds identifies its single owned pytest basetemp as the only retirement target; current179 measurement and its four protected evidence-directory identities stay outside that target.

Parent reuses the full process/FD/mount-namespace/network-socket scanner: initial437 processes/13,106 FDs/15 mount namespaces/seven network namespaces, no references or errors. A fresh repeated scan matches the entire42,466-entry tree and its identity, with482,361,344 allocated bytes. All four running/stopped container records and ten volumes have no equal/ancestor/descendant source overlap. All17,887 directories belong to the application developer;84 root-owned regular test fixtures are removable through their owned parents. The only nontraversable directory is an empty cookie-validation fixture. Exact `rmdir` returns0, then user-only recursive removal with `--one-file-system --preserve-root=all` against the single admitted basetemp returns0. No privileged deletion, chmod, symlink following, Docker/remote removal or extra target is used. Source records, canonical manifests and all protected directory identities remain unchanged.

Observed local availability rises from103,650,418,688 to104,132,771,840 bytes, a net482,353,152-byte increase, with57,732,864 inodes available. This is a snapshot, not optimistic reclaim credit or future admission; normal180 repeats the original capacity checks. Actual scan, admission, commands and settlement.

Normal180 subsequently exits0, verifies new image90cd/sourcea161 and records durable replacement before retiring22f5's old final TAR. Its new current TAR is17,477,939,200 bytes/SHA `d5f7661a28e8f5a08de8eda068a7e289aa317ca10a4f2517e7f94d8907d48fb2`; independent parent streaming confirms the bytes. Both22f5 Docker copies, local65b, remote145, production43 and unrelated resources remain protected. Normal before/after resource verification permits only the actual new app/builder and exact builder/base tag moves. Retention still reports `deferred` and `one_current_output=false`; a valid replacement is not evidence that protected/unknown historical leftovers disappeared. Actual normal180 outcome, independent review.

### Superseded8407 retired after verified200 replacement

Normal/installed2009605 and its existing verified current TAR replace superseded failed1938407's live recovery role. Actual frontend/NoCore proof is retained; receiver204 still fails on a separate writer ABI now corrected locally. This adoption does not qualify changed source207 or claim all native input works. Historical193 contracts and compact evidence remain unchanged; after deliberate two-host retirement no exact8407 restore is promised. Remote145 and every production43/published/rollback/historical03 image remain protected.

Fresh candidate-specific scanners pass on both hosts with positive process/mount/FD visibility, no reference/errors and full9605 equality. Complete local3/remote69 static configurations and actual API responses contain no8407 full/raw ID or either local source alias. The local old API's profiles/lobbies22 stay unsupported, not green endpoints. One separately authorized exact `docker image rm --no-prune` per host returns0 through the unchanged proven payload. Parent independently verifies exact absence and all other complete image/container/volume records, normalizing only unordered Mounts, full static/API equality and retained current TAR device/inode/size/mode/mtime/root ownership. Local images27→26/four containers/ten volumes; Wolf140→139/79/106. No broad prune, container/volume removal, userdata/catalogue/service change or registry mutation occurs.

Observed available-byte gains are17,717,747,712 local and17,717,571,584 Wolf, leaving119,381,049,344 and37,143,838,720 respectively. Concurrent local full-suite tmp/cache writes prevent isolated physical attribution. Fresh byte/inode/topology and all original source/normal/installed/native guards remain required before another build or native experiment. Five older shared-layer builders are only inventory candidates, with no useful physical reclaim established; they are not silently pruned. Explicit authority and retained recovery, actual original receipts and independent settlement.

### Superseded9605 retired after verified208 replacement

Actual218 retires only historical failed9605 on both hosts. Current9d4 has complete normal208, installed213, transfer215 and full TAR proof. Its216 frontend/menu/NoCore result passes, but receivers remain failed and MrBoom unqualified. The replacement supports retiring an obsolete recovery payload, not claiming working gameplay. Old9605's TAR was already retired by ordinary208. Its source/provenance/failure evidence remains; no exact9605 restore is promised.

Fresh read-only scans find no container, shared-layer, bind, volume, process, mount, descriptor, configuration or cached API references. Local visibility covers448 processes/13,542 descriptors/16 mount namespaces; Wolf337/6,000/30, with no hits or errors. Candidate-specific static needles include the full/raw9605 ID and both exact local source aliases. Parent independently verifies all six adapted program bodies outside documented substitutions and the unchanged original removal payload.

Each original bounded `docker image rm --no-prune` action returns0 without force. Parent independently confirms exact absence and all other complete image/container/volume records equal, normalizing only unordered Mounts. Live cached API/static observations and final source six match. Local images28→27/four containers/ten volumes; Wolf140→139/79/106. Current9d4 full images and17,477,939,200-byte TAR remain, with exact device/inode/mode/mtime/root ownership. Its previously streamed f5abe4 hash is retained, not recomputed or relabeled as a new read. Production43, remote145, profiles, sessions and unrelated resources remain protected. No builder, unknown legacy folder, container, volume or service is removed.

Observed available space changes100,650,807,296→118,365,368,320 bytes locally and19,408,187,392→37,125,734,400 on Wolf. These are net observations, not isolated reclaim attribution. Fresh byte/inode/topology/settings/health and complete15-group admission remain required before building.

Full221 source verification passed: 3,503 tests, one host-permission skip, and 81.23% application line coverage against the unchanged 80% floor. Normal222 preparation identified that `recovery208.py` still pins9605/normal200 shapes; new metadata alone cannot execute it after retirement. Private223 now consumes the actual9d4/208/213/215/216 and retired9605/218 records. Parent independently authenticates all ten mechanical successor bodies and the unchanged live-observer/candidate bodies outside explicit namespace and retired-role additions. Its two positive and 37 refusal controls pass without live effects. No corrected-source image, live receiver or MrBoom success is claimed. Final maintained-file verification, current-source freeze and fresh live admission remain parent-owned.

Explicit transition and scope, actual receipts and independent settlement.

### Current225 archive retention remains deferred

Actual225 creates source7399 image275 and a new17,477,939,200-byte final TAR. Ordinary CLI0 preserves121,713 stock paths/5,535 additions. Its automatic report retains the previous9d4 TAR with `unknown use: read-only subprocess failed`; it does not retire that payload. Global `one_current_output` remains false. Original outer225 also fails because the parent mistakenly sealed generated canonical `build-manifest.json` as immutable method source; that is the sole changed method row. The same seal is a possible cause of the detector's subprocess failure, not yet an attributed cause.

Independent read-only225b corrects only that output/source classification and passes the original20 replacement/preservation/resource checks, five finalizers, complete fresh15 groups and39 settings/full026 without rebuilding. Both actual archive records/root ownership and9d4 full images remain preserved. Do not describe the old TAR as reclaimed. Diagnose the actual use-detector command and rerun maintained cleanup with correct context after current-image verification; do not suppress unknown-use refusal, unlink an assumed-unused archive or weaken ownership/reference guards. Actual normal and separate settlement.

### Maintained230 retires the previous9d4 archive

The actual ordinary `sudo -n docker` reference detector returns0/no live references for the old9d4 and current275 archives in5.54seconds. The original225 Docker wrapper instead validates its immutable method map before every call, including cleanup scans. That map incorrectly sealed the canonical manifest which promotion replaces. The original failed detector discards subprocess stderr, so its underlying stderr is not reconstructed.

Maintained `OutputRetention.locked`/`settle` runs once with ordinary Docker and the exact existing builder ID. It retires old9d4's17,477,939,200-byte final TAR and owned current verification scratch in8.46seconds. The outer command returns0. All complete local image/container/volume records match before/after; full9d4 and275 Docker recovery remain. Current275 canonical hash17253cf3, TAR identity/root ownership and availability remain unchanged. No remote operation, image pruning, production configuration/userdata change or source fix occurs.

Exactly one recognized owned final archive remains, current275. Global retention stays deferred/one_current_output=false because unproven legacy verification leftovers are preserved. Observed local available99,720,503,296 bytes remains3,997,645,423 below the unchanged103,718,148,719-byte build floor. Do not claim a build is admitted or both-host free space was freshly measured. Next: fresh exact9d4 non-use observations and verified275 recovery-role transition before retiring obsolete full images if unused. Refresh the whole actual baseline and next recovery consumer for the now-retired9d4 TAR; do not weaken a guard or keep requiring the unavailable archive.

Actual230 review, original maintained use-detector result, maintained retention report.

### Obsolete9d4 images retired on both hosts231

Fresh exact-target read-only scans return0 on both hosts with positive process visibility and no image/container/mount/descriptor/volume references or scan errors. All3 local and69 Wolf static configuration records and live cached APIs contain no target reference. The actual current275 full image records match the retained whole native228 baseline. Local optional profiles/lobbies endpoints remain unsupported; they are not relabeled as successful. Coordinator separately approves the recovery-role transition to actual275, then binds one exact nonforce/no-prune effect per host through the unchanged original payload.

Both effects return numeric0, in5.576seconds locally and4.611seconds on Wolf. Exact old9d4 is absent. Independent coordinator comparison confirms every other full image/container/volume record is unchanged, normalizing only unordered Mounts; current275 full images/TAR identity/root ownership, source221, live APIs and static records remain preserved. Local image count29→28; Wolf140→139. All four local containers/ten volumes and79 Wolf containers/106 volumes remain. No service restart, catalogue/userdata change, builder deletion or global prune occurs.

Observed availability rises17,714,724,864 bytes locally to117,422,428,160, and17,717,538,816 bytes on Wolf to37,108,588,544. These changes are observations, not isolated physical reclaim attribution. They exceed the unchanged normal-build103,718,148,719-byte and transfer36,163,837,952-byte floors at this checkpoint; fresh admission is still required before either action. Retain source/stock/normal225b/installed226b/transfer227/native228 compact evidence and current275 complete archive. Exact old9d4 images and its already-retired230 archive are deliberately unavailable and must not remain future guard prerequisites. Remote145, production43 and unrelated resources stay protected. Current275's fifth receiver/eight diagnostics/both MrBoom backends remain unqualified; this cleanup adds no runtime acceptance.

Independent231 review, local actual final, Wolf actual final, separate parent recovery transition.

### Verified normal257 rolls the archive keeper to05f

Actual ordinary normal257 succeeds with CLI0/outer0 and all20 settlement checks/five independent finalizers. Maintained verified rollover retires old275's17,477,939,200-byte TAR and retains new05f's17,477,949,440-byte TAR, actual UID/GID0:0/mode0644. Both old275 full Docker images remain for recovery; neither is claimed retired. Two local image identities are added, the new application and builder; only the exact managed builder tag moves off the old builder. Every other old full image field and all local containers/volumes remain unchanged. Wolf images/containers/volumes and protected configuration remain unchanged. No manual prune, service restart, catalogue change or production userdata mutation occurs.

Installed258 subsequently passes stock Python3.14.5/two supported entrypoint smokes,45 protection groups and six finalizers. It does not qualify native receivers or gameplay. Global retention still reports deferred/one_current_output=false because unproven legacy verification leftovers are preserved. Do not describe this as complete output cleanup or attribute observed free-space changes solely to reclaimed blocks. After exact-image transfer/native qualification, reassess proven-unused275/old-builder payloads and remaining legacy dispositions through fresh references and recovery guards; preserve compact evidence and actual current05f payload.

Independent normal257 outcome, actual retained-output report, installed258 outcome.

## Failed replacement fixture visibility, 2026-11-28

### Question and method

Why did the complete Python3.14 suite leave the failed candidate TAR in `test_failed_normal_replacement_preserves_matching_last_good[True-verification]`? Inspect the original failed state before another test, distinguish a cleanup defect from legitimate protection, then reproduce the boundary deterministically.

The original failed-replacement fixture remained intact for read-only diagnosis. The complete run failed only this case, with 3,576 passes and one CAP_SETPCAP skip in 1,371.02 seconds. The findings below combine its original receipts, filesystem metadata, read-only experiments and red/green controls. No source freeze or archive copy was made.

Primary implementation inputs were [Build.execute](../../../../../src/batocera_gow/host/build.py), [OutputRetention.settle](../../../../../src/batocera_gow/host/output_retention.py), [ReferenceScanner](../../../../../src/batocera_gow/host/output_references.py), [saved-image verification](../../../../../src/batocera_gow/builder/inventory.py) and the [normal build executable fixture](../../../../../tests/integration/local/build_executable_fixtures/normal_build_docker.py). These establish the actual failure, cleanup and reference-inspection boundaries without inferring them from the final TAR count.

### Original evidence and finding

Last-good attempt `5cf41d957f5b42b48da7a5b1e1e3ac1b`, build `efe6963dd056414d81d3cefa85ab37c1`, remained canonical. Failed attempt `57c1c0bcacdc4df9b50ed54a225dd75f`, build `2e24256faf634dbcac6af0671a9302bb`, recorded `verification` and `CalledProcessError`. The original test reached the extra-TAR assertion only after its canonical-manifest, last-good-TAR, stock-manifest and exact-image preservation assertions passed.

The retention report enumerated the candidate TAR and every other present failed-attempt payload. Each had `unknown use: read-only subprocess unavailable or timed out`, with `status=deferred` and `one_current_output=false`. Candidate ownership or enumeration was not missed. `ReferenceScanner._run` deliberately translates either subprocess launch failure or timeout into this reason; `settle` must preserve those bytes. The report was written approximately 15.28 seconds after the failure receipt, consistent with the configured 15-second child bound.

The generic original receipt does not identify the failed command, underlying errno or whether it timed out. No evidence establishes an owned verifier descriptor/process leak. Later read-only differentiation returned zero for the fixture's empty Docker container listing in 0.058 seconds and for the privileged local scan in 5.047 seconds, with no protected references or incomplete visibility in that later snapshot. A profile using the original six present candidates completed in 13.255 profiled seconds and inspected 473 process families, 3,644 process/thread instances and 378,510 readlinks. These observations demonstrate the fixture's dependence on unrelated workstation inventory. They do not retroactively identify the original failing child or justify a timeout increase.

The demonstrated defect was in test isolation: the tiny build used a model Docker store and independently owned files but still scanned the entire workstation's proc/sys inventories and depended on sudo availability. Its unconditional candidate-removal assertion therefore assumed complete visibility over inputs the fixture did not control. Production's fail-closed deferral obeyed the accepted contract.

### Deterministic regression and correction

The new normal CLI regression first creates a verified last-good tiny image. For the failed verification attempt it denies unrelated host mount visibility and supplies an invocation PATH without sudo. Before the fixture correction, this deterministically reproduced the extra candidate TAR and the same unknown-use retention reason. The actual CLI still returned failure, and prior manifest/TAR/stock/image assertions passed. This red control reported one test failure in 9.18 seconds.

The correction uses the real scanner's existing explicit `proc_root` and `sys_root` inputs at fixture assembly. Proc exposes the actual owning test process, including its real descriptors, mappings, arguments, mount view and threads. Sys exposes an owned empty loop inventory because these tiny fixtures allocate no loop devices. The maintained Docker store still runs in real child interpreters; normal build orchestration, TAR creation/extraction, stock-byte comparison, durable selection and payload retirement remain real. No cleanup-result stub, production scanner exemption, broader deletion authority or timeout change was added.

The same normal CLI case then passed in 1.27 seconds. The final regression additionally verifies that the selected last-good preservation consumer still passes. Meaningful negative controls hold the failed candidate through a real open reader or deny visibility of the controlled owned proc input. Both require explicit deferral and retained candidate bytes. A fresh cleanup after only the owned reader/fault is released removes the candidate, preserves unknown operator TAR bytes and leaves the last-good manifest/TAR/stock bytes unchanged.

The final bounded selection used Python3.14.0. This equivalent reproduction command allocates a fresh basetemp instead of reusing the historical run's directory:

```sh
.venv/bin/python -m pytest --no-cov -q -rs \
  tests/integration/local/test_build_boundaries.py \
  tests/integration/local/test_output_references.py \
  tests/integration/local/test_assembly.py \
  tests/integration/local/test_image_transport.py \
  --basetemp="$(mktemp -d)"
```

It returned0 with all 154 tests passing without skips in 48.84 seconds, including all 20 same/different-source replacement-failure rows, real current-process/open-reader protection, stopped binds, mounts/loops/threads, visibility failures, symlink/operator preservation and actual filesystem deletion failures. The red control above failed as expected; the corrected individual CLI case and this bounded selection passed. This selection is not a full-suite or coverage result.

### Decision impact and remaining gates

Do not repeat an unchanged full suite to diagnose the original failure, remove a protected candidate manually, inflate scan deadlines or change product cleanup to satisfy an uncontrolled test. Production code and packaged runtime are unchanged. No real Docker mutation, Wolf/remote operation, full image build, service action, global temporary cleanup or Git operation occurred.

Ticket01 stays In progress for the coordinator's complete Python3.14 suite, independent coverage and final all-files/static gates. The delivered 02/03/08 image-selection, evidence, identity and publication/preparation inputs remain applicable. Current34b/build08's independently passed normal stock/installed/native acceptance and05's completed frontend/five receivers/eight diagnostics/both MrBoom outcomes are not invalidated by this host-fixture correction. Their remaining integrated gates still belong to the coordinator.

After keyword-only call-site normalization, a separate final selection of the three new CLI/protection regressions returned0 with all three passing in 3.82 seconds using a fresh owned pytest basetemp. This settled-core result is distinct from the earlier 154-case run.

## Current output size and duplicate local B retirement, 2026-11-28 12:04 UTC

The ordinary current C build (`f42c0e7719d4…`, build `a91824203d434c7cb303583080362ff5`) retires the previous B output TAR after verified promotion. Its retention report still truthfully says `deferred`, current available and one-current-output false because52 legacy extraction directories have unknown/unproven ownership. Bounded `du -cs --one-file-system` measures4KiB each,208KiB total; this is not another retained multi-GB image archive or proof that the directories are empty/owned. No unknown directory was deleted and no report was changed to green. Size observation.

After09 explicitly confirmed a safe local-only cleanup window, the coordinator retired superseded duplicate local B (`23058c62b405…`, build `51c10830d8d7415ba6a3e38d8de209ad`) through its two exact owned aliases, without force/prune. Fresh checks found no container ancestor or configured/live API reference and verified identical B Id/Config/RootFS on Wolf. Current C/image/TAR and manifest, exact remote B and all other image/tag/digest records remain. Available local bytes increased from89,443,590,144 to107,161,780,224, an observed17,718,190,080-byte increase. This is not future build admission. Preflight and actual result.

The original broad container comparison is false and remains recorded: Docker returned the same seven Wolf mount records in a different display order. The retained delta shows no added/removed container or selected state change. A separate comparison of those already captured records, preserving duplicate mount entries but ignoring list order, passes complete mount-record and selected identity/state equality. Other original checks pass: volume names, protected config bytes/stat, mounted config bytes, profiles/lobbies/sessions, current image/config/rootfs/tags, manifest bytes/stat, current TAR stat and exact remote B recovery. This is not a comprehensive home/recovery metadata or volume-content audit. Supplemental comparison.

No remote/registry/cache/service mutation occurred in this retirement.09 retains remote/native ownership for the xemu causal experiment; no remote image cleanup overlaps that protection baseline. Current source changes still require working core proof before batched gates and a replacement build. The earlier ticket01 In-progress statements above are historical;01 is now Done.

## Superseded remote A retirement, 2026-11-28 12:38 UTC

Before the fresh09 worker takes a remote protection baseline, it explicitly reserves a coordinator image-only cleanup window while local source/control work continues. Fresh read-only checks identify untagged owned A (`34b363ae0b56…`, build `08ced15e2bf84d14af97310bfeef3d32`), with no container ancestor or current/configuration-backup/API reference. Current C's normal frontend/receiver/diagnostic/MrBoom outcomes supersede A's source05 purpose; B and C remain as recoverable exact images.99 protected configuration/migration-backup file observations include the documented independent migration directory.

One exact `docker image rm` without force/prune succeeds. All other138 image/tag/digest records,79 selected container identity/state/canonical mount records,106 volume names, four live API responses and99 protected file observations compare unchanged. Exact B/C Id/Config/RootFS/tags also compare unchanged. Available target bytes increase from26,583,896,064 to44,301,484,032, an observed17,717,587,968-byte increase; this is not future transfer admission. Fresh preflight and actual result.

This deliberately removes A's sole remaining exact Docker copy after its earlier local retirement; it is no longer the retained recovery copy described by that earlier evidence. Compact A provenance/results and verified official input remain. Production43.1, B/C, other images, source, registry, caches, service selection and protected recovery files are not changed. Scope is selected stable container fields, complete mount records, volume names and protected configuration bytes/lstat, not a comprehensive home/volume/recovery-content audit. The coordinator closes the window at12:38UTC;09 may then take a fresh baseline against138 images rather than reuse historical139-image observations.

## Superseded B/C retirement after normal D transfer, 2026-11-28 14:36 UTC

Normal D (`158172b9a8ec…`, build `5dbd10c7b16745f4992f6553a91ad380`) succeeds with stock/SHARE preservation, installed stock-Python3.14.5 checks and exact local/remote Id/Config/RootFS transfer. Its remote build-ID-only tag retains recovery without registry/configuration mutation. The ordinary replacement already retires C's output TAR; D's TAR remains current.

With no active native/input owner, fresh exact provenance, reference and container-ancestor checks admit retirement of C (`f42c0e7719d4…`, build `a91824203d434c7cb303583080362ff5`) locally and B (`23058c62b405…`, build `51c10830d8d7415ba6a3e38d8de209ad`) plus C on Wolf. One no-force command per host succeeds. All targeted images are absent. Every other image/tag/digest record, selected container identity/state/canonical mount record, volume name, four API responses, mounted configuration and scoped protected file observation compares unchanged. D and production43.1 full selected image records remain; current manifest bytes and TAR identity/size/mtime remain.

Observed available bytes rise locally from88,230,322,176 to105,934,217,216 (17,703,895,040) and remotely from26,198,990,848 to61,634,314,240 (35,435,323,392). These are observations, not future admission. Fresh preflight, raw operations and actual after-comparisons retain the exact scope and commands.

This deliberately retires the remaining exact B/C binaries after their source/core outcomes were superseded by normal D; old compact evidence remains. Scope is selected stable container state, duplicate-preserving canonical mount records, volume names and protected config content/lstat excluding access time, not comprehensive home/volume/recovery-content proof. No global prune, cache/source/registry/service mutation or unknown-directory deletion occurs. Fresh native baselines must use39local/137remote images and11local/106remote volumes. The final09 worker now exclusively owns native/input protection; no further image operation overlaps it.

## Duplicate local F and obsolete hotkey import retirement,2026-11-29 09:19UTC

Ticket10's changed qualification sources need new normal images. Fresh local availability is91,454,177,280bytes; the shared Docker builder has unrelated old project caches, so its83.93GB reported cache is not a deletion plan. Assembly's maintained expanded-space and packaging/archive-copy checks stay unchanged. No build is launched into inadequate capacity.

The coordinator deliberately changes F recovery from two Docker stores to the independently verified exact remote store. Local F `9ba6abee1c4f…` is unused; remote F's full Id/Config/ordered RootFS/Size match, and remote F remains the active beta44 selection. Remote E and original published43.1 remain protected. Old unused local `batocera-gow:local-hotkey-fixed` (`5cc338689003…`,2026-09-22 import) is also retired. The intentionally retained `local-hotkey-test` image/container is not touched.

Fresh full local inventories identify no container or shared-layer image references. Explicit local configuration, Compose and owning-Nix searches find no target references. All four live local API queries succeed without target references. The existing maintained privileged read-only proc/mount/loop scanner checks six exact Docker layer paths with `protected=[]` and `unknown=null`; no new cleanup scanner is introduced.

One exact local `docker image rm --no-prune` through the three observed aliases returns0 with empty stderr. Independent post-observations confirm both target identities absent, every other full image unchanged, all four full container records equal after only Mounts-order normalization, all11 full volume records equal, all four local API JSON responses equal, current rebuilt83f full image unchanged and remote F/E/original43 full image records unchanged. Local image count40→38. No remote, registry, cache, service, catalogue, source, archive, container or volume deletion occurs.

Observed availability rises20,482,347,008bytes to111,936,524,288. This is a net filesystem observation, not isolated physical attribution or fresh admission for a later build. Scope does not include a comprehensive protected-home/volume-content/file-metadata audit. Current83f TAR/canonical evidence and both official inputs remain outside the deletion command. Actual admission and settled outcome preserve exact IDs, aliases, checks and limits. The first remote Go-template inspection failed on SSH quoting before inspection; ordinary image inspection corrected that read-only command.

## Superseded remote83f retirement and new resident input,2026-11-29 10:08UTC

Fresh ticket10 admission finds23,642,005,504remote available bytes, below the unchanged37,238,145,158-byte new-image transfer requirement. The separately authorized obsolete remote83f image is observed untagged. Its full Id/Config/orderedRootFS matches retained local83f; ownership labels bind build40d5314c. Complete containers, config/effective APIs, all139 full image records and the maintained privileged proc/mount/FD scanner find no target use, other-image layer reference or unknown visibility. Remote Python3.13 runs the current scanner. An initial missing `--scan` invocation exits2 before scanning and is retained separately.

One exact non-force `docker image rm --no-prune` removes only remote83f. Independent closure proves target absence, all138 other full images unchanged, normalized containers/volumes and scoped protected config/homes/recovery/API unchanged, same running Wolf and successful Pulse queries with the matching driver. Local83f stays recoverable. Available space is42,079,772,672bytes afterward. Actual retirement and independent closure.

The subsequent authorized continuous new-image stream has a private receipt-path failure, not a passing transfer record. Its imported historical collector refuses exclusive creation over an existing historical receipt. Outer exit1/FileExistsError is preserved; individual stage exits, byte counts and wait/join outcomes remain unknown. No archive or project hash is created and no retransmission follows. Independent read-only settlement establishes stable exact new resident `bf541b81fa763…`/build071e, matching local full Id/Config/orderedRootFS. All138 prior images and scoped protected state remain unchanged; only the new image is added. Save/load/gzip/owned-stream processes are absent on both hosts with no visibility error. Current normal TAR remains present with pre-admission timestamps, not retroactive byte-equality proof.

Coordinator clearance accepts that independently observed resident image as alternate native input. It does not relabel the stream passed. Fresh maintained preparation must independently reuse the exact image; there is no cold-transfer retry, source change, service/catalogue action or physical acceptance. Remote old83f is gone, local83f remains, new normal43 image/TAR and remote F/E/original43 remain protected. Fresh native baseline starts after those deliberate image changes.

## Superseded local83f retirement,2026-11-29 10:28UTC

The new normal43 image `bf541b81fa763…` and its current final TAR supersede old83f's local recovery role. Exact bf43 is independently present on both hosts; active F, physically tested E and original published43 remain remotely protected. This deliberately ends old83f binary recovery after its earlier remote-image and TAR retirements. Compact historical83f evidence remains, not a recoverable image.

Fresh local inventories find no target container or other-image layer reference. Explicit active local config, Compose and owning-Nix searches find no old image/build/layer/path reference. All four live local APIs succeed without target references. The maintained privileged proc/mount/FD/loop scanner checks the four exact target layer paths with no protected reference or unknown visibility. Immediately refreshed full local inventories, APIs and selected remote recovery records agree with admission.

One `docker image rm --no-prune` through exactly the two observed old83f aliases returns0 and deletes only that image and its unique layer. Independent closure confirms target and layer paths absent; all39 remaining full image records, four normalized full container records,11 full volumes and four local API responses remain equal. Full selected remote F/E/original43/bf43 records and current local bf43 remain equal. Current TAR selected inode/owner/mode/size/timestamps remain equal; no archive hash or retroactive byte-equality claim is made.

Observed local availability rises from93,288,935,424 to111,727,579,136bytes, a net18,438,643,712-byte increase. Other filesystem activity may affect the delta. This is not future build/native admission or a recursive home/volume-content audit. No source, archive, official input, remote resource, registry, service, container, volume or shared builder cache is removed. Exact preflight, single removal and independent closure retain the scope and results.
