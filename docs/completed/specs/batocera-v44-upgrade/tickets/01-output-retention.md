# 01: Automatic build-output retention

**Status:** Done

## Parent

[Batocera v44-v3 upgrade with shared runtime and release tags](../spec.md)

## What to build

Retain one current verified final image archive globally across releases, CPU variants and source identities. Select the last successfully verified and promoted build, never the newest directory or attempted build. Replace receipts durably without erasing the previous usable image or its matching verification and provenance.

Retire only proven-owned, unused obsolete payloads and failed-attempt partials. Preserve compact stock, source/runtime, build, publication and qualification evidence, and report retired archive availability truthfully. Reconstruct intentionally retired intermediates from verified compressed inputs.

Protect active references, running and stopped container binds, unknown/operator files and symlink boundaries. Incomplete visibility or deletion failure must defer cleanup. Preserve peak-space admission and exclude Docker images, caches, Nix storage, registries, remote resources, userdata and rollback backups from automatic retention.

Support later release builds and publication through exact retained images and matching per-image evidence, without early publication or hidden rebuilds. Implementation is in [build.py](../../../../../src/batocera_gow/host/build.py) and [output_retention.py](../../../../../src/batocera_gow/host/output_retention.py); the [retention research](../research/disk-cleanup.md#automatic-output-retention-requirement) records the ownership rationale.

## Acceptance criteria

- [x] Successful generation A followed by successful B leaves B as the durable current image and removes obsolete unused large output payloads. Compact A evidence remains available and does not claim retired files still exist. Selection ignores misleading directory names/mtimes and unverified candidates.
- [x] Failure during assembly, packaging, image verification or promotion preserves the previous usable image and its matching last-good metadata; owned partial payloads are removed or explicitly reported as protected/failed cleanup. Failed attempts cannot become current.
- [x] A repeated normal build reconstructs intentionally retired intermediates from verified input rather than failing cache validation or unnecessarily retaining historical bulky generations.
- [x] Active references, stopped-container binds, unknown files, symlink escapes and operator sentinels are preserved. Repeated cleanup is safe. Protected/deletion-failure outcomes distinguish a valid build from incomplete retention and never falsely assert the bound was met.
- [x] Insufficient peak capacity refuses the attempt without deleting the only good image. No Docker prune/image removal, compressed-input/cache deletion, service action, registry mutation, remote cleanup or userdata operation is added.
- [x] Existing normal build/receipt consumers can use the current artifact. Per-image compact evidence and surviving exact Docker images remain identifiable after later generations replace canonical output, supporting09/10/11 without premature publication or a hidden rebuild.
- [x] Owned tiny filesystem/process fixtures exercise actual completion/failure behavior, not source text or mock cleanup echoes. The authorized normal build path is smoke-tested with existing preservation checks; report actual scope/prerequisites and retain relevant evidence.
- [x] Affected documentation and configured applicable tests/static/coverage/lifecycle checks pass. No automatic-retention success is claimed solely from these ticket criteria.

## Blocked by

None. Capacity prerequisites were resolved through separately authorized, exact unused experimental-image cleanup, not automatic Docker cleanup. Unknown legacy ownership remains a deferred retention outcome.

## Progress

### Delivered behavior

- Each build owns a fresh marked attempt under one nonblocking lock. Complete stock/package/saved-image checks precede durable promotion; pre-promotion failures preserve last-good selection and matching evidence.
- Exact-reference Docker queries distinguish successful absence from inspection failure. Immutable collisions refuse mutation even when another source is current.
- Atomic selection and rollback replace mtime pruning. Real process, mount, loop and running/stopped-container references protect payloads; uncertainty never authorizes deletion.
- Per-image evidence remains selectable after canonical replacement. Archive availability is explicit, so a retained descriptor does not promise retained bytes. Consumers must use the selected manifest's evidence, not last-written top-level records.
- Post-promotion metadata or cleanup failure returns a distinct error while preserving the usable promoted image. Availability is written before a complete retention report; failure cannot advertise fresh cleanup success or enter failed-attempt cleanup.

### Verification and lessons

The normal installed build completed with stock preservation and saved-image verification, followed by real stock Python 3.12.8 imports/resources and supported runtime checks. Later host-only corrections used real networkless tiny-image load/save, promotion, immutable-collision and destination-write-failure smoke. They did not pretend to be a new full-stock build or runtime qualification.

The final fixture repair passed 154 lifecycle/reference/assembly/transport cases and three causal controls. Integrated Python 3.14 verification passed 3,580 tests with one CAP_SETPCAP permission skip and 80.79% independent application-line coverage. Configured static and stable all-files gates passed.

An earlier failed replacement test depended on unrelated workstation visibility. The corrected fixture isolates owned proc/sys inputs while retaining the real scanner, open-reader deferral, incomplete-visibility refusal, last-good bytes and operator-file protection. The original failure does not identify which subprocess timed out. An interrupted OOM measurement supplies neither a pass nor a behavioral failure.

### Accepted limits

Retention remains deferred, not globally converged. One current generated final archive was retained, but 52 unproven tiny paths, comprising 40 unknown legacy extraction paths and 12 other unproven paths, were preserved. `one_current_output=false` remains truthful; no unknown or protected resource was forced away.

Capacity admission failures preserved last-good records. Default Docker bridge networking was not repaired: authorized smoke used an explicit build-only host-network dependency override, while assembly and packaged checks stayed networkless. Future builds still require adequate peak capacity and working configured dependencies.

Automatic retention never removes Docker images. Historical unavailable images or absent archives are not claimed recoverable merely because compact evidence survives. [02](02-release-aware-builds.md) owns actual cross-profile builds, and [08](08-versioned-publication.md) owns publication consumers. No native, client, registry, service or activation acceptance is claimed here.
