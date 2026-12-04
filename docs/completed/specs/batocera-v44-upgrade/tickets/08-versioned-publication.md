# 08: Versioned publication and matching delivery receipts

**Status:** Done

## Parent

[Batocera v44-v3 upgrade with shared runtime and release tags](../spec.md)

## What to build

Deliver the publisher and preparation-consumer cutover without live publication. Reuse ticket 02's release/variant/source identity and derive aliases from agreeing verified build/image/runtime metadata. Explicit current-release/default-variant policy and verified published-release metadata must establish eligibility before mutable writes; reject stale, inconsistent or ambiguous policy.

Preserve the exact alias policy:

- Historical accepted 43.1 seed reuses its verified manifest for `batocera-v43.1` only. The seed was already complete, not repeated implementation work.
- Qualified v44-v3 while 44 is newest/default updates `batocera-v44-v3`, `batocera-v44` and `latest`.
- Simulated future generic 44 updates its immutable reference and `batocera-v44-generic` only. Generic-44 runtime is not implemented or qualified.
- V44-v3 maintenance after 45 updates `batocera-v44-v3` and `batocera-v44`, leaving `latest` and 45 aliases untouched.
- Older 43.1 maintenance updates `batocera-v43.1` only.

Publish or verify/reuse immutable first, eligible variant/release aliases next, and eligible `latest` last. Stop on failure and verify each intended updated reference against the immutable manifest. Preserve collision/configuration and source-freshness checks, absence versus authentication failure, effect-free dry-run and temporary credential cleanup.

Use one strict receipt contract for actual source/image/input/release/variant, immutable recovery identity, updated aliases and explicit latest-updated or deliberately-untouched disposition. Record partial mutation truthfully, never stale success or implied atomic rollback.

Migrate `Remote.prepare`, local publication/request validators and remote `_pull_publication` together. Pin older preparation to exact immutable evidence without requiring today's `latest` to match. Select requested retained per-image evidence after canonical overwrite; preserve committed/worktree authorization.

Implementation is in [publish.py](../../../../../src/batocera_gow/host/publish.py), [remote.py](../../../../../src/batocera_gow/host/remote.py) and [remote operations](../../../../../src/batocera_gow/host/remote_payload/operations.py). [Release research](../research/release-tags.md) explains eligibility. No concurrent publisher service, broad retries or registry rollback is added.

## Acceptance criteria

- [x] Behavioral tests exercise43.1 ->44-v3 -> generic44 simulation ->44 update ->45 ->44 maintenance, proving exact allowed alias updates, variant separation and refusal of stale/inconsistent eligibility before mutable writes.
- [x] Tests cover immutable reuse/collision, source drift, metadata disagreement/missing provenance, authentication versus absence, dry-run, temporary credential cleanup and failure at every alias stage. Receipts truthfully preserve partial mutation and recovery identity without stale success.
- [x] The actual `Remote.prepare` fields, both publication/request validators and `_pull_publication` consume the new contract end to end. Older immutable preparation works after `latest` advances; malformed/mismatched receipts refuse, and existing committed/worktree authorization is unchanged.
- [x] Publisher and preparation select the requested exact retained image/evidence after another release's build overwrites canonical output selections, without silent rebuild or early alias movement.
- [x] Relevant delivery/auth/remote integration tests, scoped local publisher/consumer smoke through existing process seams, configured local coverage/static gates and `pre-commit run --all-files` pass with actual evidence. Simulated registry success is not reported as live GHCR qualification.
- [x] Existing publication/delivery documentation describes aliases, eligibility, receipts, non-atomic failure recovery and authorization boundaries. No live registry, deployment or service action is performed by this ticket.

## Blocked by

- [02: Release-aware builds and shared runtime configuration](02-release-aware-builds.md)

The common identity and retained-image contract is delivered. Ticket 03 additionally supplies preparation/runtime-source bindings; it is not a new prerequisite cycle. Final frozen-image qualification and live promotion are separate work.

## Progress

### Delivered and exercised locally

Stateful registry/process simulations and real request/payload consumers exercised all six acceptance outcomes, including the complete release-transition sequence, stale-policy refusal and immutable preparation after `latest` advances. Retained v44 evidence was selected behind a canonical 43.1 record without rebuild or early alias movement.

Installed CLI smoke used explicit synthetic GitHub authentication. It observed actual private credential files and their directory removal without exposing tokens. Success verified `latest` last. Release-alias failure stopped later writes, preserved `latest` and retained immutable recovery evidence; unrelated canonical receipt bytes were unchanged.

Strict receipt validation rejects malformed/mismatched identity and failure records rather than treating partial publication as successful preparation. Actual request producers, both validators and remote immutable pulling consume the same contract. Existing deployment authorization remains unchanged.

### Verification and lessons

Final integrated local verification passed 3,020 tests with one CAP_SETPCAP permission skip and 80.66% independent application-line coverage. All 1,539 contribution fragments were audited with zero exclusions. Ruff/format, strict mypy, Basedpyright and stable all-files plus maintained-addition hooks passed. Direct contract review found no blocking issue.

An earlier selected run failed four installed-auth smoke cases because fixtures omitted explicit `--github-auth`, which deliberately defaults false. Fixtures were corrected rather than changing authentication policy. Observed typing and lint defects were repaired before the fresh successful integrated run; the failed checkpoint is not acceptance evidence.

### Publication boundary

This ticket delivered implementation and simulation, not live GHCR qualification. No live registry mutation, publication credentials, deployment or service action occurred here. Generic 44 and future 45 transitions are policy simulations, not qualified runtime releases.

[09](09-v44-qualification.md) owns frozen-v44 acceptance, [10](10-v43-regression.md) owns rebuilt-43.1 regression, and [11](11-v44-promotion.md) owns authorized live publication/promotion. Old development-source bindings are not final image acceptance. Non-atomic partial failure requires explicit recovery from the recorded immutable identity, not an assumed rollback.
