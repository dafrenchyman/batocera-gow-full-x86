# 02: Release-aware builds and shared runtime configuration

**Status:** Done

## Parent

[Batocera v44-v3 upgrade with shared runtime and release tags](../spec.md)

## What to build

Build official Batocera 43.1 generic and 44 x86-64-v3 from one maintained runtime source tree. Select release, CPU variant and display integration explicitly in build-selected metadata, validate configuration once at startup, and pass resolved configuration to consumers. Do not infer the backend from CPU level or executable guessing, fork runtime source, rewrite shared scripts per image or use mutable global selection.

Preserve the retained input in [release.json](../../../../../build-assets/release.json) and the [approved official-input contract](../spec.md#official-inputs-and-image-identity). Verify compressed inputs, complete stock userspace/metadata, SHARE initialization and final saved-image inventory. Preserve licenses/notices and the explicitly unknown v44 binary upstream revision.

Migrate build, provenance, runtime, publisher parsing, native freshness and remote identity consumers together. Distinguish release/variant/source in immutable identities while preserving existing deployed references. [08](08-versioned-publication.md) owns moving aliases and receipt cutover.

Keep the legacy 43.1 Xwayland/Openbox profile and intended v44 stock-LabWC profile explicit. Preserve required common privilege/GPU/audio/lifecycle support. [04](04-labwc-session.md) owns actual normal LabWC startup and proven obsolete-dependency retirement.

Exercise stock Python 3.12 and 3.14.5 imports, resources, configuration and release/account-bound state without host development bindings. Invalid configuration or unsafe/foreign homes must refuse or preserve state, never fall back or relabel it.

Demonstrate global cross-profile retention with exact images and matching compact per-image evidence after canonical replacement. Packaging proof is not final frontend/controller qualification or [10](10-v43-regression.md)'s rebuilt-43.1 regression.

## Acceptance criteria

- [x] Both official inputs remain explicitly selectable and byte-verified. Complete stock files/metadata, SHARE inputs and final saved-image inventories pass existing preservation gates; mismatched bytes, changed source or incomplete evidence refuse promotion.
- [x] Two builds from identical project source but different supported release/variant selections have distinct correct local/immutable identities and consistent build/image/runtime metadata. Actual packaged project runtime source bytes match; no stock patches or per-image source forks are introduced.
- [x] All affected current identity producers and validators are migrated together across build, runtime, publisher parsing, native freshness and remote requests/payloads. Source-kind freshness/collision checks remain intact; old deployed immutable references remain recoverable and are not overwritten.
- [x] Real stock3.12/3.14 production imports/resources and supported configuration/state checks pass without host/dev bindings. Missing/invalid selection, unavailable prerequisites or wrong release/account state never silently select a different integration or mutate/relabel a protected home.
- [x] Dependency configuration supports the retained43.1 path and intended v44 stock path without globally removing the old closure or prematurely claiming04's display replacement. All still-required common privilege/GPU/audio/lifecycle support remains present.
- [x] Cross-profile builds apply01's single-global-output policy while retaining accurate compact per-image evidence and both exact recoverable Docker identities for later qualification/publication. Normal consumers do not confuse a previous image with the last-written canonical record or a retired archive.
- [x] Authorized actual build/packaged smoke demonstrates the promised packaging/configuration behavior, not claimed full ES/controller qualification. Relevant behavior tests cover identity collisions, unsupported selections, provenance drift and state preservation; tests, source-defined static/coverage/lifecycle checks and affected documentation are updated and pass.
- [x] Required licenses/notices and applicable packaging redistribution checks are retained. Generic44 runtime qualification, Batocera/Wolf patches, production userdata migration and live registry/host activation are not added.

## Blocked by

- [01: Automatic build-output retention](01-output-retention.md)

The retention lifecycle and evidence-selection helper were delivered. Capacity admission and configured builder dependencies remain prerequisites for future builds; default Docker bridge repair was not part of this work.

## Progress

### Delivered behavior

Both normal profiles built from the same frozen source under restrictive umask 0077. Actual installed runtime source bytes matched. Saved-image preservation verified 112,729 stock paths for 43.1 and 121,713 for v44, with 21,820 additive paths each.

Canonical promotion to v44 retired the older archive through guarded retention, while both exact Docker identities and matching evidence remained usable at handoff. Real freshness/preservation consumers selected both records after canonical overwrite. Later separately authorized development-image retirement does not rewrite that historical cross-profile result.

Real stock Python 3.12.8 and 3.14.5 checks passed production imports, packaged resources, supported commands, fresh/repeat state and foreign release/account refusal. Actual UID/GID 1000 containers could traverse the runtime, import installed modules, read configuration and inspect the project license without host/dev bindings.

Restrictive-umask regressions exposed unreadable configuration and public runtime traversal. Generated configuration is now 0644, private provenance remains 0600, and public permissions apply only to the root-owned additive runtime with ACL removal. Stock permissions are unchanged.

### Verification and lessons

Final fresh verification passed 2,307 tests with 11 prerequisite skips and 81.38% canonical application-line coverage. All 1,005 contribution fragments validated. Ruff, strict mypy, Basedpyright and stable all-files plus owned-addition hooks passed.

An earlier otherwise passing measurement was refused for an empty subprocess coverage fragment. The isolated stdlib fixture was corrected using the existing `python3 -S` convention, then a separate complete measurement passed. Refused and focused data were not merged into acceptance.

Initial builds correctly refused insufficient capacity, and a source-changed candidate correctly refused promotion. Last-good evidence and verified compressed inputs survived. Separately authorized exact experimental-image removal was not pruning or a new automatic retention policy.

### Boundaries and handoff

[03](03-release-aware-qualification.md) receives selected stock/runtime/preservation evidence and the actual `batocera_launch.launch` API. [08](08-versioned-publication.md) receives the common profile/source identity. The [release research](../research/release-tags.md) explains consumer migration.

At this ticket's completion, normal v44 startup still explicitly refused pending ticket 04. These results do not qualify LabWC, frontend, controllers or final rebuilt 43.1. The v44 binary's upstream revision remains unknown; preserved notices are not legal redistribution clearance or publication permission. No live registry, deployment, production-home migration, service activation or actual-checkout Git mutation occurred.
