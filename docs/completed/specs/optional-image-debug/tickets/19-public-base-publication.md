# 19: Publish separate public stock bases with early preflight

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Publish the exact 43.1/generic and 44/v3 verified stock bases as immutable build versions in `ghcr.io/dafrenchyman/batocera-gow-stock-base`, separate from the existing application package. Bind their manifests to the original configurations and ordered layers. Observe package visibility independently and require an anonymous digest-pinned pull for each exact base. Unpublished verified local bases remain valid build inputs.

Use the existing Publisher, source, authentication and receipt owners. Keep early role, provenance, receipt, consumer and source preflight read-only and recheck freshness before effects. Retain the strict legacy and worktree preparation refusals, local application alias-policy coverage, original recovery records and consumers across canonical rollover. No candidate package, speculative source archive, blanket license clearance or new source-hosting service. See [GHCR roles](../research/ghcr-image-separation.md) and [preflight constraints](../research/implementation-boundaries.md#early-publication-consumer-and-source-checks).

The stock-base-only scope is [approved](../explore.md#ticket-19-accepted-stock-base-only-closeout-scope). Ticket 08 supplied the original composed-image and preservation records using ticket 07's exact verified bases. The two guarded publications, authenticated checks and [separate public verification](#2026-12-21-0125-utc) are already recorded. Both grants are spent. Preserve the original spool, private journals, historical uncertain receipts and exact verified local bases. Do not repeat either publication or pull or use the old sessions.

The retained verification used `scripts/publish-ghcr.sh --stock-base-record RECORD --verify-public`, with `DOCKER='sudo -n docker --host unix:///run/docker.sock'` under `flock -n output/tmp/g19-stock-base-publication.lock`. `RECORD` was the original 43.1/generic `build-aee4dcfff8304c5b9965489b7513b486/base-verification.json` or the original 44/v3 `base-selection.json` under its respective `output/gow-full-x86/stock-bases/` profile. This is the historical command, not a new grant.

The recorded sizes and client deadlines do not settle GHCR's provider timeout. Live application publication is separate release work and was not authorized here. Local preflight, modeled application alias rules and retained consumers still apply. The [later v44 Canary review and strict report](13-duckstation-provider.md#2026-12-21-0630-utc) completed packaged runtime acceptance independently of stock-base publication.

Stock-base closeout is complete. The [final review and stable all-files gate](#2026-12-21-0624-utc) passed on the approved scope. Preserve the evidence. No further ticket 19 operation is authorized.

## Acceptance criteria

Contracts: [stock-base identity and package separation](../spec.md#reusable-stock-bases-and-additive-image-layers), [bounded resumable upload](../spec.md#ticket-19-bounded-resumable-upload-on-the-existing-link), [publication preflight](../spec.md#direct-delivery-and-resource-authority), and [observable publication acceptance](../spec.md#observable-acceptance-and-existing-seams).

- [x] Each exact verified selection publishes under `ghcr.io/dafrenchyman/batocera-gow-stock-base` with a selection-specific immutable build version. Base publication does not modify normal application aliases.
- [x] The actual registry manifest digest identifies the verified base configuration and ordered layers. Mutable tags do not substitute for exact identity.
- [x] Public package visibility is independently observed for both selections. Upload or repository association alone is insufficient.
- [x] An authorized anonymous exact-digest pull of each base proves public reuse. An upload without that proof is not complete public acceptance.
- [x] All six actual stock layers meet the 9,000,000,000-byte physical cap. Both the physical and encoded sizes are numerically below GHCR's published 10 GB layer limit. See the [size evidence](#2026-12-21-0145-utc).
- [x] The ordinary Docker route retains its 600-second whole-push limit and settles the client at expiry. Only the two pinned guarded selectors use the revised client deadline; their settled invocations remained inside the original 7,200-second bounds. See the [actual Docker refusal](#2026-12-16-0558-utc) and [timing evidence](#2026-12-21-0145-utc).
- [x] With fresh exact repository/build/source/image/tag and consuming-scratch admission, pin the original config bytes, ordered DiffIDs, exact encoded blob descriptors and expected Docker schema 2 manifest. Reuse only blobs verified by fresh HEAD digest and length. Failed admission or mismatched encoded bytes causes no upload.
- [x] A controlled clock shows at most 24 consecutive five-minute windows on the original 7,200-second clock, including auth, reconnects, readback and settlement. Ordinary requests obey the 30-second and remaining-work limits and leave five seconds per window for settlement and checkpoint. Expiry or unverifiable timing refuses without a reset or deliberate range cut. The earlier nine-window result does not prove the revised boundary.
- [x] Only the empty digest commit can use a full 240-second slot within one original window, with five seconds reserved. An unfittable slot or short bearer refuses without sending the commit.
- [x] Capacity refusal precedes staging or upload when knowable. At most one private seekable layer spool fits the 10,000,000,000-byte cap, with at most 16 MiB for config, manifest and checkpoint data. Charge request bodies before send against the exact missing blob lengths plus one manifest length, including uncertain sends, and do not replay bodies.
- [x] A fresh connection at a clean boundary continues the same blob session exactly at the durable acknowledged offset. Pending and acknowledged states bracket real inclusive range writes with the correct lengths; only an exact `202` cumulative acknowledgment and matching session location advance the state. No credential or opaque session location leaks.
- [x] Timeout, `416`, contradictory range or an in-flight checkpoint stops writes. Only an independent exact same-session proof of the entire pending range and current location permits continuation within the original deadline. A redirected, missing, expired, partial or otherwise uncertain result never leads to replay, fallback or a new session.
- [x] Local client settlement is proved separately from remote cleanup. Report unsupported or unconfirmed exact-session cancellation as unknown, not rollback. Keep the two historical uncertain receipts intact; preserve the new attempt's original failure, durable progress and independently verified commits without deleting committed blobs or unrelated scratch.
- [x] A blob counts as committed only after one whole-digest final `PUT` and exact target HEAD digest and length, or equivalent exact HEAD reconciliation if that response is lost. Do not resend an uncertain final commit.
- [x] No manifest write occurs before every config and layer descriptor is reverified and the tag freshly reconciled under exclusive authority. Bind an existing exact manifest without writing; a different or unverified manifest refuses without replacement.
- [x] For a new tag, make one manifest write and verify exact manifest bytes and digest at both tag and digest reference, with the exact config and ordered encoded descriptors. Reconcile an uncertain write by reads only, then use maintained exact-digest pull and config/DiffID binding without crediting public acceptance early.
- [x] Before the one guarded attempt, retain the observed 45-minute same-session and scoped bearer evidence, supported 4 MiB range and empty whole-digest commit, and the exact-path timing estimate with margin. Do not claim sustained timing, two-hour lifetime or bearer renewal. Under authority covering all 7,200 seconds, require fresh exact HEADs for the config and two smaller layers before sending any large range; only the pinned large layer may be missing.
- [x] For the one exact 44/v3 attempt, allow the whole projection to exceed 45 minutes only if every individual blob fits the observed interval, the whole projection fits the original cap with margin, and a fresh independent check admits each blob. Honor advertised expiry without renewal and stop on auth refusal. Verify each commit durably before opening the next blob and all descriptors before binding the manifest.
- [x] Missing provenance, source/notices or recipient directions refuse while preserving unknown official revision/availability limits.
- [x] Incompatible role, schema, committed-only, legacy and worktree routes keep their strict refusal and documented deferred positive paths. Native resident reuse is not published-route proof.
- [x] Early preflight checks the intended role, source and consumer without pulls, registry writes, credential mutation or deployment; freshness is checked again at effects.
- [x] Local application preflight and modeled application alias rules preserve the existing variant, release and default policies. This is not live application publication.
- [x] Partial/uncertain publication preserves original failure and recovery records. Retained base/application/publication consumers remain usable after rollover.
- [x] Focused process/receipt/authentication proof, separately authorized live visibility/pull proof and current source/publication docs establish their distinct outcomes.
  - The earlier lack of live permission blocked stock-base visibility and pulls;
    it was not an optional skip. The owner granted and exercised that scope
    for the exact receipts above. No grant remains for new registry effects
    or application publication.

### Superseded criteria from the prior contract

The user approved the dispositions below. These original criteria remain unchecked as historical proof limits, not active closeout gates.

- [ ] Actual layers respect the maintained 9,000,000,000-byte physical cap and GHCR's documented 10 GB layer and ten-minute upload constraints. The default Docker route still refuses at the 600-second whole-push limit. Only the separately granted exact 43.1 and 44/v3 invocations use the revised local deadline.
  - The size and client-clock parts have observed proof above. The provider's ten-minute interval and its applicability to these attempts are unknown. The local clocks and successful uploads establish neither provider timing compliance nor an exception. Do not start another session to infer it.
- [ ] Existing application publication preserves variant/release/default policies and uses the same exact qualified image without rebuilding. Composed build records alone do not supply application qualification.
  - No live application publication was selected or authorized here. Separate release work requires the exact fully packaged and qualified image, independent operator acceptance, and publication authority for that image and its eligible aliases. Verify the immutable binding and retained receipt without rebuilding. Do not substitute a fixture, resident reuse or the completed v44 upgrade's publication for that proof.

## Blocked by

- [08: Build ordinary images from protected additive layers](08-additive-image-layers.md)

Ticket08 supplied the composed-image inputs from the verified ticket07
bases. The [prior qualification](../research/ticket19-ghcr-upload-paths.md#2026-12-19-admission-after-the-two-hour-cap-revision)
did not prove two-hour session or bearer lifetime. The 43.1 trial completed
within the observed 45-minute interval; do not generalize that result.
44/v3 has its own verified per-blob route and immutable binding. The
[public verification](#2026-12-21-0125-utc) covers both retained selections
and no longer blocks the ticket.

## Progress

### 2026-12-06 13:12 UTC

The source/read-only tranche is complete. Live public-base acceptance remains
blocked, not skipped. No registry query, push, pull, credential inspection,
visibility change, Git operation, live Docker/SSH action or build ran.

Extended the existing Publisher and its authentication/receipt owners rather
than adding another publisher. Stock bases use only immutable profile/build
versions in the separate package. They never enter application alias policy
or the application's strict publication receipt. An upload alone remains
`awaiting-public-verification`. Success additionally requires observed top-level
public package visibility and an isolated anonymous exact-digest pull matching
the actual configuration and ordered layers. GitHub's supported visibility
change is an independently authorized operator UI action, not an invented REST
setter. [Source directions](../../../../../SOURCE.md#stock-base-recipients-and-operators)
and [primary-source findings](../research/ghcr-image-separation.md#publication-preflight-implementation-findings)
describe those limits.

Read-only preflight now checks original role/schema/input/assembly/SHARE records,
saved intrinsic configuration identity, ordered composition and preservation,
actual physical layer sizes, selected preserved notices and bounded recipient
and dependency directions. It performs no pull or authentication. Effectful
stages re-admit fresh inputs. Tiny maintained process fixtures model a registry,
not a real public service. They reject collisions, private visibility, oversized
remote descriptors, missing legal inputs and incompatible receipts, retain
uncertain-write recovery and refuse changed source directions after upload
before a pull.

The actual supplied43.1 and44 bases passed. Their largest physical layers are
8,998,787,072 and8,999,874,560 bytes, below the existing9,000,000,000-byte cap.
Both actual normal-image records also passed file-only configuration, exact
base and six-layer preservation/source admission. Both applications honestly
declare worktree provenance and retain `worktree-published-preparation-refused`.
This is neither native qualification nor positive published preparation.

Original07 stock-only records lack project-producer revision fields. Their
actual stock role, official input, assembly format, preservation and intrinsic
configuration/layers establish the existing stock-input contract; no maintained
base consumer requires application-only provenance fields. Preflight reports
the unavailable producer metadata rather than inventing a new gate or relabeling
history. Modern fields, when present, must agree with image labels. Future fresh
base production now records truthful committed/worktree source identity through
the existing build owner. Existing base records/configurations/proofs and
unpushed local-input reuse remain unchanged.

Selected source routes and notices are checked locally. New recipient
documentation was not published through Git, and remote source/archive bodies
were not fetched. Exact official binary-build revisions and continued upstream
availability remain unproved. Neither the firmware-notice checkpoint nor these
directions claim universal license clearance or require a speculative source
archive/hosting service.

Observed narrow checks:

- `uv run --frozen --no-sync pytest -q` over
  `test_stock_base_publication.py`, `test_delivery.py` and
  `test_registry_auth.py` passed163 cases in24.62seconds.
- The subsequently added source-freshness regression passed both selections
  in0.48seconds. It retains the known immutable digest and refuses the intended
  `registry-binding` stage before any pull.
- The actual tiny base-creation/reuse caller passed in1.00second after the
  future-producer metadata hook.
- Scoped Ruff/check-format, strict mypy and Basedpyright passed the seven
  publication/source/auth/receipt/test/fixture paths. The final test addition
  also passed its focused Ruff/Basedpyright checks and the seven-path mypy
  context. A test-only mypy invocation initially lacked source-package context;
  the explicit seven-path invocation passed without suppressions.
- Installed `batocera-gow-publish --stock-base-record ... --dry-run
--github-auth` returned0 for each actual base without authentication or
  registry effects.

The first process-model run failed two positive cases because the model resolved
tags but not exact digest references. The model was corrected, and negative
cases now assert their intended failure stage rather than passing on that
unrelated refusal. Original failed output remains private.

Exact expanded check commands and final raw logs are under
`/tmp/g19-source-final.YzRZko/commands.log`. Final saved-record proof with a
hard-refusing external-command boundary is
`/tmp/g19-final-records.R43epD/preflight.json`; it observed zero external commands.
The two later freshness cases and final typing proof are under
`/tmp/g19-freshness.H8cqTl/` and
`/tmp/g19-final-type-context.WWCZ1S/`. Export/caller LSP results are retained at
`/tmp/g19-lsp-references.log`. Whole-project hooks/typing and final integration
review remain with the coordinator after the shared source batch, and were
not run by this worker.

Next, resolve explicit authority and credentials for the two immutable base
publications, required package visibility action and anonymous exact-digest
pulls. Recheck selected source directions at that boundary. Do not infer this
grant from source approval, local native reuse or source-repository association.

### 2026-12-06 13:24 UTC

Completed two final source/CLI refinements. Modern composed-image admission now
checks the dependency archive URL in that selected image's retained bridge recipe,
not today's checkout. Both supplied normal images matched the declared pinned
nixpkgs source route. Their original worktree preparation refusals remain
unchanged. Earlier noncomposed records retain their existing source-direction
contract rather than acquire invented producer fields or a rebuild prerequisite.

An upload-only base CLI invocation now prints `awaiting-public-verification`
and exits1. It cannot look like completed public publication merely because the
immutable push succeeded. The recovery receipt remains pending public proof,
not a fabricated failure/rollback or accepted public receipt.

The final seven-path Ruff/check-format, strict mypy and Basedpyright checks all
passed. The three publication/auth/source test files passed169 cases
in26.80seconds after selected-dependency admission. The subsequent CLI-only
change passed16 affected installed base/application/public-receipt cases
in16.70seconds, with passing seven-path static checks. Exact commands
and raw outputs are under `/tmp/g19-selected-source.EF6nh9/` and
`/tmp/g19-cli-completion.FeEhkV/`. Final zero-external-command proof of both
actual bases and both normal images, including their selected dependency recipe
paths and source archive URL, is
`/tmp/g19-selected-records.f7Ouy5/preflight.json`.

Live authorization/credentials remain missing. No registry or Git effects
occurred. Coordinate retention of the tiny selected bridge source and compact
base-publication receipt with ticket17, then the coordinator owns final shared
checks and separately authorized live public acceptance.

### 2026-12-06 13:32 UTC

Final source freeze passed173 publication/source/auth/process cases
in26.90seconds, plus scoped Ruff/check-format, strict mypy and Basedpyright on
all seven changed publication/test paths. Commands and raw output are retained
under `/tmp/g19-config-projection.Ch2mYL/`.

The process model now includes complete stock producer configuration and an
additional daemon-default inspection field. Base verification binds the full
original configuration through its intrinsic image ID and checks every supplied
configuration key, without equating a daemon's projected JSON with original
config bytes. A changed supplied User still refuses at `selected-base` before
registry effects. This is fixture/protocol evidence, not a live Docker or public
registry observation.

Ticket17's owner confirmed that selected build/runtime source inputs and both
application/base publication manifests are outside its destructive targets.
No retirement path migration or competing edit is needed. The selected bridge
recipe and compact base receipt remain retained consumers.

Source ownership is released to the coordinator. Ticket19 remains Blocked on
scoped live publication/public-visibility/anonymous-pull authorization and
credentials, with the earlier source availability limits unchanged. No Git,
registry, deployment or live Docker effects occurred. Final shared hooks,
whole-project checks and live public acceptance remain unrun by this worker.

### 2026-12-16 01:38 UTC

The user supplied the scoped live grant. Fresh `scripts/publish-ghcr.sh --dry-run` admitted the two exact stock-only roles and their selection-specific immutable references. Both resident images matched their original config IDs, supplied config keys, and ordered DiffIDs. The largest physical layers were 8,998,787,072 bytes for 43.1/generic and 8,999,874,560 bytes for 44/v3, both below the maintained 9,000,000,000-byte cap. Selected source admission found `/lib/firmware/LICENSE` and both pinned upstream source trees returned HTTP 200 to HEAD. No source archives were retrieved or exact official binary revisions established. The enhanced recipient section is local; it was not on the public default branch and no Git operation changed it.

The publishing account authenticated as `dafrenchyman` with `write:packages`. The normal Docker socket refused the unprivileged client; the project's existing `sudo -n docker` selection could inspect both exact images without changing host permissions. The authenticated package GET returned 404 and the account's package list had no matching package before the attempt.

The 43.1/generic maintained invocation ran from 01:28:43 to 01:38:47 UTC and stopped at its immutable publication stage. Its receipt records `push-unknown`, no manifest digest, and no rollback; the receipt does not retain the underlying reason. The elapsed time and the maintained runner's 600-second push ceiling indicate a timeout, but the evidence does not distinguish layer compression, upload throughput, or a registry-side stall. The daemon journal search returned no matching diagnostics. Fresh authenticated lookups through the maintained manifest reader explicitly found both tags absent, and the package GET still returned 404. This proves no observed immutable manifest, not the absence of staged blobs or other incomplete effects.

Evidence is under `output/tmp/g19-live.QlnRUu/`: both preflight JSONs, `resident.ndjson`, `batocera-v43.1-generic.upload.log` and `.upload.json`, and the `post-upload-immutables.log` and `post-upload-package.log` reconciliation outputs. The canonical receipt remains beside the selected 43.1 base artifacts. No 44/v3 upload, visibility change, anonymous pull, application publication, alias change, deployment, or Git change followed the failed stage. Public acceptance and final integration checks remain open.

### 2026-12-16 04:47 UTC

43.1/generic has two reusable blobs in the target repository even though the
failed run did not establish an immutable manifest. The workstation runs
Docker 27.5.1 with classic `overlay2`. Read-only inspection of
[Moby's DiffID metadata](https://github.com/moby/moby/blob/v27.5.1/distribution/metadata/v2_metadata_service.go#L75-L95)
found two compressed digests scoped to `ghcr.io/dafrenchyman/batocera-gow-stock-base`.
The SHARE mapping was last written at 01:28:49 UTC, during the original attempt.
The `stock-001.tar` mapping was last written at 01:51:36 UTC, after the failure
receipt. That timestamp does not establish which invocation observed or
committed the blob. No compressed-DiffID mapping was present for `stock-000.tar`;
this does not prove the registry lacks that blob.

The [OCI blob HEAD](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#checking-if-content-exists-in-the-registry)
confirmed the two exact digests below. The probe used verified TLS, the
[existing GitHub CLI credential source](../../../../../src/batocera_gow/host/registry_auth.py#L48-L56)
and a [pull-only token](https://distribution.github.io/distribution/spec/auth/token/#requesting-a-token)
for this repository. It retained no tokens, credentials or response bodies.

| 43.1/generic layer | Compressed SHA-256                                                 | HEAD                |         Bytes |
| ------------------ | ------------------------------------------------------------------ | ------------------- | ------------: |
| `stock-001.tar`    | `2ab4c80ac18555f2458ddac977babc2c2c65723d5f0b5dac129c4256da310cd8` | 200, digest matched | 3,116,606,349 |
| `stock-share.tar`  | `3635cc834f71f6c9bc7381279f9b555ccdc110265d2c8d08ec0606537ffbcc56` | 200, digest matched |           339 |

[Moby checks cached digests in the target repository before uploading](https://github.com/moby/moby/blob/v27.5.1/distribution/push_v2.go#L328-L345).
If a later push can reuse both blobs, `stock-000.tar` is the only large layer
without confirmed reuse. A local read-only probe used Go 1.24.10, the daemon's
Go version, and [Moby's default gzip compressor](https://github.com/moby/moby/blob/v27.5.1/distribution/push.go#L95-L121).
It read eight 8 MiB windows centered at successive odd sixteenths of each large
43.1 TAR, with offsets rounded down to 512 bytes. Compression to a byte counter
took 0.81 seconds for `stock-000.tar` and 1.23 seconds for `stock-001.tar`.
The probe read 128 MiB total and did not rebuild, save or transfer an image.
Raw counters are in `/tmp/g19-compress.6V7YbR/measurement.tsv`.

The `stock-000.tar` sample extrapolates to about 109 seconds of standalone
compression and 5.66 GB of compressed data. That estimate needs at least
75.5 Mb/s of sustained payload throughput over 600 seconds, or about 84 Mb/s
with 60 seconds reserved for other work. The probe excludes Docker TAR reads,
TCP backpressure, registry retries and manifest commit. It overestimated the
known `stock-001.tar` blob by about 0.55 GB, so the remaining byte estimate is
not a bound. The evidence does not identify the original transport bottleneck.

Keep `push-unknown` for the original attempt. The
[runner's timeout](../../../../../src/batocera_gow/host/publish.py#L70-L92)
waits for the subprocess it launches; the original used a `sudo` wrapper.
[Python kills that child](https://docs.python.org/3/library/subprocess.html#subprocess.run),
and [sudo cannot relay SIGKILL](https://www.sudo.ws/docs/man/sudo.man/#Process_model).
The late mapping is consistent with activity after the runner returned, but
does not prove an orphaned child. No matching Docker push client was observed
at diagnosis time. Fresh authenticated
[manifest GETs](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#pulling-manifests)
for both immutable tags returned HTTP 404 `MANIFEST_UNKNOWN`.

A no-TTY fixture ran the same `subprocess.run` capture and timeout pattern
against a benign local client and its child. At the 0.45-second deadline the
direct launcher killed the client but left its child live. With `sudo -n`,
both were still live when the deadline returned. Both fixtures self-settled
within 1.4 seconds. The fixture proves the privileged runner can return
without stopping its client. It did not exercise the Docker daemon or prove
that the original client survived. Even a confirmed Docker client exit
would not prove rollback of in-flight or committed registry effects.

Do not retry with the current cancellation path. First prove settlement of
the privileged Docker client without changing the 600-second ceiling.
Reconcile possible daemon and registry effects independently. For a later
authorized push, retain a sanitized timeout reason, layer phase and progress.
Docker [reports uncompressed progress bytes](https://docs.docker.com/reference/cli/docker/image/push/);
compare them with daemon CPU and scoped TCP acknowledgment deltas to
distinguish local production from slow egress or finalization.

The blob HEADs prove neither immutable manifest identity nor public visibility
or anonymous pull. No upload, visibility change, credential mutation, application
publication, alias change, deployment or Git operation ran in this diagnosis.

### 2026-12-16 04:51 UTC

No existing helper established a safe privileged retry. In a focused local
fixture, [the maintained subreaper](../../../../../src/batocera_gow/host/qualification_process.py#L46-L61)
reported `cleanup_complete=true` for a direct user-owned client and detached
child that ignored `SIGTERM`. Both were gone in 2.18 seconds. Under `sudo -n`
the same helper reported `cleanup_complete=false`; the root-run fixture
self-exited in 2.74 seconds, not proof that the helper stopped it. Adoption
does not grant [permission to signal a privileged child](https://man7.org/linux/man-pages/man2/kill.2.html).
The local sudo policy refused `sudo -T`. Privileged
[GNU `timeout`](https://www.gnu.org/software/coreutils/manual/html_node/timeout-invocation.html)
killed the fixture client in 0.58 seconds but left its detached child running
until the child's own deadline. No publisher code, sudo policy, Docker
permissions or services changed.

Use an already authorized uploader with direct socket access, for example an
existing [rootless Docker endpoint](https://docs.docker.com/engine/security/rootless/tips/#client).
This workstation has neither the default rootless socket nor a context named
`rootless`. Do not install or activate one as part of this ticket. On an
approved uploader with that socket, use the same endpoint for read-only
identity admission and any later authorized publication. To check 43.1:

```sh
socket=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/docker.sock
env -u DOCKER_CONTEXT DOCKER_HOST="unix://$socket" docker image inspect \
  --format '{{.Id}} {{json .RootFS.Layers}}' \
  sha256:c06be8269a0a61a00d027e4a347581123bf11d307fae5af546b8a20e40ee6dcf
```

Match the config ID and ordered DiffIDs to the retained selection. Before
using `env -u DOCKER_CONTEXT DOCKER=docker DOCKER_HOST="unix://$socket"` with
the maintained publisher, wire the direct route to the proven owned-process
helper with cleanup inside the existing 600-second ceiling. Prove that path
with a short local fixture, then rerun source and registry admission. Client
settlement cannot establish daemon-side or registry rollback; preserve
`push-unknown` until exact reconciliation. No real push ran.

### 2026-12-16 05:44 UTC

The Publisher now uses the existing Linux child subreaper for Docker pushes.
It reserves five seconds of the existing 600-second budget for client cleanup.
Under `sudo -n`, the supervisor starts before Docker at the same privilege and
uses a private socket for cancellation and exit evidence. The workstation's
existing sudo authority and no-TTY fd handling supported this route. A policy
that grants only Docker or replaces the supervisor's control socket cannot use
it. No permissions, endpoints or daemons changed. The
[cancellation findings](../research/ghcr-image-separation.md#local-upload-cancellation)
explain why the earlier direct-only recommendation no longer applies here.

The local regression first failed on the old publisher, which omitted the
deadline diagnosis. The completed fixture modeled a registry write before
stalling a client and its detached TERM-resistant child. Both actors were
gone before the short deadline for both selections, as the current user and
as UID 0 through real noninteractive sudo. The modeled registry write remained,
and the receipt kept `push-unknown`, no digest and a sanitized deadline reason.
The test exercised no Docker daemon or registry, and proves no daemon settlement,
manifest rollback or throughput improvement.

The targeted stock-publication run with `GOW_TEST_PUBLISH_SUDO=1` passed 18
cases, including both launch routes, normal modeled uploads and failure recovery.
Two existing natural-wait cases also passed for the shared process owner.
Scoped Ruff lint/format and strict mypy passed. Basedpyright reported zero errors
and 11 warnings on existing patterns. No live push, pull, visibility change, Git
operation or all-files hooks ran.

Next, coordinate fresh read-only admission and reconciliation before any live
attempt. Keep the original 43.1 receipt uncertain. Local client exit cannot
answer what the daemon or GHCR did after the original timeout.

### 2026-12-16 05:58 UTC

The single coordinated 43.1/generic attempt reached the unchanged upload
deadline without an observed immutable manifest. Both retained selections
passed fresh maintained preflight, and the actual resident images matched the
saved configuration and ordered DiffIDs. Authenticated manifest inspection
found both exact tags absent before the attempt. The guarded `sudo -n docker`
route returned the actual Docker 27.5.1 server version and a settled client on
a read-only probe. Under the publication lock, the opening snapshot found no
active local Docker push client or established daemon TCP connection.

The maintained command ran 05:47:21–05:57:21 UTC and exited 1. The new receipt
records `push-unknown`, no digest, `Registry upload deadline reached`, and
`client_cleanup_complete: true`. The original uncertain receipt was copied
before the publisher replaced its canonical receipt. The closing snapshot
showed no matching local client or established daemon TCP connection. The
client settlement did not prove daemon or registry rollback.

Both exact authenticated manifest reads still reported absence immediately
after the deadline and at 05:58:15 UTC. The package API returned HTTP 404. The two
previously known 43.1 blobs again returned HTTP 200 with matching digests and
lengths. `stock-000.tar` still had no local compressed digest mapping, so its
remote blob or partial upload state is unknown.

One daemon TLS connection to GHCR acknowledged 2.82 GB by 05:56:47 UTC. Its
acknowledged-byte rate averaged 39.98 Mb/s over the preceding 269 seconds while
the socket still had queued send data. That is below the earlier estimated
minimum of 75.5 Mb/s for the unconfirmed layer. TCP acknowledgments show
transport progress, not a committed blob, and do not identify the underlying
network limit.

The required `uv run --frozen --no-sync pre-commit run --all-files` first
reported that Prettier reformatted this ticket. The 90-second command deadline
interrupted the run at Detect secrets. The stable run exited 0 in 133.58
seconds with all nine hooks passing: Ruff lint and format, mypy, Prettier,
Alejandra, Basedpyright, Statix, deadnix, and Detect secrets.

No further push ran. The missing 43.1 registry binding blocked the v44 push.
There was no package available for an authorized visibility change or
anonymous exact-digest pulls. No application, alias, Git state, or deployment
changed. Resume with exact reconciliation and a measured egress decision, not
another attempt on the same evidence.

### 2026-12-19 08:53 UTC

The faster-route experiment stopped before sending a test body. The
workstation had one default IPv4 route via `eth0`, no default IPv6 route,
no daemon HTTP/HTTPS proxy, and only the local Docker context. No approved
alternate sender or HTTPS discard endpoint was found in the grant or project
configuration. The [prior Wolf measurement](../research/ticket04-v44-delivery-deadline.md#authorized-route-and-disk-checks)
was SSH into Wolf, not egress from it; that authority did not cover publishing
from Wolf. There is no new goodput measurement to qualify an upload.

An authenticated, pull-scoped [registry read](../../../../../output/tmp/g19-egress.qVlQvE/registry-reconciliation.json)
returned HTTP 404 `MANIFEST_UNKNOWN` for both exact immutable tags. The
package API returned HTTP 404. Blob HEADs returned HTTP 200 with the expected
compressed digest and byte length for `stock-001.tar` (3,116,606,349 bytes)
and `stock-share.tar` (339 bytes). `stock-000.tar` still had no local
compressed-digest mapping. Its registry state remains unknown.

The [maintained 43.1 dry run](../../../../../output/tmp/g19-egress.qVlQvE/batocera-v43.1-generic.preflight.json)
admitted the saved base and source inputs. The [local snapshot](../../../../../output/tmp/g19-egress.qVlQvE/local-admission.log)
matched both resident config IDs, ordered DiffIDs and layer sizes and observed
no matching Docker push client or established daemon HTTPS connection. No
probe, push, pull, credential change, visibility action, alias change, Git
operation or deployment ran. Both uncertain receipts remain untouched.
Resume with an explicitly approved sender or uplink and discard endpoint,
not another push on the measured slow route.

### 2026-12-19 09:37 UTC

The user approved the bounded 43.1/generic route on the existing link.
The [no-commit probe](../research/ticket19-ghcr-upload-paths.md#2026-12-19-five-minute-window-lifetime-probe)
advanced one acknowledged session on consecutive ranges at 602.437 seconds
of session age, after sending the third-window request at 602.000 seconds.
It used the same bearer on fresh verified TLS connections and committed no
blob or tag. Cancellation returned `405`; remote cleanup is unconfirmed.
The [exact descriptor read](../research/ticket19-ghcr-upload-paths.md#2026-12-19-exact-descriptor-reconciliation)
also supersedes the older unknown committed state for `stock-000.tar` at the
time of that read only. Both `push-unknown` receipts remain unchanged.

The faster-sender plan above is historical. Implement and verify the local
route without registry effects first. The full lifetime, range, commit and
timing evidence and live authority are still required before bulk. No code
or registry changes occurred in this planning update.

### 2026-12-19 10:07 UTC

Implemented the opt-in `--resumable-43` route in the maintained Publisher.
Ordinary Docker publication retains its 600-second limit. The new route pins
the original configuration, ordered encoded descriptors and Docker schema 2
manifest. It admits one private seekable layer spool, charges each data body
before send and persists pending and acknowledged offsets separately. It
reconciles uncertain ranges, commits and manifest writes by reads only. It
does not fall back to Docker push. Authenticated binding still requires the
existing exact-digest pull, and public visibility and the anonymous pull
remain separate. Operator directions originally described the grant,
offline encoder and explicit selection. The [current guide](../../../../../SOURCE.md#previously-authorized-resumable-uploads)
records those grants as spent.

The focused protocol, clock, installed CLI, Publisher and authentication
selection passed 40 tests. The existing base refusal, recovery and default
push-deadline selection passed 30 tests; two privileged sudo cases were
skipped. The protocol fixture covered clean-window continuation,
crash recovery with exact status, refusal after ambiguous status, byte and
capacity refusal, unconfirmed cancellation, immutable collision and exact
readback after a lost commit or manifest response.

The actual installed dry run admitted the pinned 43.1 producer with the
2,700-second route and `registry: not-contacted`. An isolated loopback TLS
check exercised the real curl transport with a 262,144-byte body and an
unchanged opaque query. Curl did not follow a redirect and its bounded
timeout settled the local client. The offline Go encoder round-tripped a
tiny input at its exact encoded length and refused a one-byte-short bound.
These checks did not transfer an image, verify any real GHCR session or
establish that the exact 6.07 GB layer fits the live deadline.

The final `uv run --frozen --no-sync pre-commit run --all-files` passed all
nine configured hooks. Ruff check and format and Detect secrets also passed
with the new source, test and encoder paths supplied explicitly.

Both historical `push-unknown` receipts remain intact. No GHCR request,
credential lookup, real image-layer staging, visibility change or
deployment ran. Resume with separately authorized lifetime, range, commit,
credential and timing evidence, then obtain current scoped publication
authority. Public reuse for both bases remains unverified.

### 2026-12-19 18:54 UTC

The 4 MiB range check stopped after GHCR opened the session. No body was
sent. The maintained uploader rejected GHCR's singular session path even
though the plural path for creating the session was correct. The journal
and HTTPS transport now accept either form only for the exact repository;
origin, opaque query and no-redirect checks remain in place. The new
singular-path cases failed before the fix, then all 29 focused protocol
tests passed. No replacement session was opened for the range check and
its remote cleanup remains unknown.

A separate session committed the exact 1,079-byte saved 43.1 config with
one empty digest `PUT` and verified its digest and length by HEAD. The
[qualification record](../research/ticket19-ghcr-upload-paths.md#2026-12-19-live-range-and-exact-config-commit)
retains the fresh tag, daemon, descriptor, history and scratch observations.
No synthetic blob, bulk layer, manifest or tag was written. The
noncommitting 45-minute lifetime check is underway. The 4 MiB range, timing
margin and current bulk authority remain unsatisfied.

### 2026-12-19 19:33 UTC

The separate [noncommitting lifetime check](../research/ticket19-ghcr-upload-paths.md#2026-12-19-45-minute-exact-prefix-lifetime-probe)
passed. GHCR acknowledged 46 consecutive 16 KiB ranges from the exact missing
layer prefix, 753,664 bytes total. The final request was sent at session age
2,700.024 seconds and acknowledged at 2,700.422 seconds. Total time including
authentication and settlement was 2,700.950 seconds. Four scoped exchanges
at clean boundaries returned the same bearer. The probe did not establish
continuation with a different bearer or after expiry.

Local settlement was observed separately from remote cleanup, which remains
unknown for both uncommitted sessions. No manifest or tag, application blob
or bulk layer was written. Both historical uncertain receipts remain intact.
The resume path still needs target-supported 4 MiB range evidence, timing
with margin for the exact layer and current bulk authority. The four
focused installed CLI and Publisher checks also passed. No final all-files
gate or public acceptance check ran in this tranche.

### 2026-12-19 19:39 UTC

GHCR acknowledged the one authorized 4,194,304-byte `PATCH` with HTTP 202,
exact cumulative range `0-4194303`, and the same session. The corrected
validator accepted GHCR's singular session path. The request took 1.310
seconds; admission through local settlement took 4.913 seconds. The
[private receipt](../../../../../output/tmp/g19-corrected-range.25qgqV/receipt.json)
also records both immutable tags absent, the config and two smaller layer
descriptors present and exact, and the large descriptor absent. Both
historical receipts remain intact. No final `PUT`, manifest or tag write
or cancellation ran. Remote cleanup is unknown; do not reuse the session.

The final `uv run --frozen --no-sync pre-commit run --all-files` passed
all nine hooks. Explicit Ruff lint and format checks passed for both
validators and their protocol fixture. The
[gate log](../../../../../output/tmp/g19-corrected-range.25qgqV/code-gate.log)
records the results.

The [timing assessment](../research/ticket19-ghcr-upload-paths.md#2026-12-19-corrected-4-mib-range-and-timing)
uses the retained exact replay, bounded samples and the measured request.
Its point model is 2,434 seconds for 6,074,506,817 bytes against the
2,700-second ceiling. That leaves 266 seconds, short of the required 300,
and one live range cannot bound sustained transfer. No full local replay
or bulk upload ran. Resume only with qualifying timing and the current
bulk grant and admission listed above.

### 2026-12-19 21:20 UTC

The Publisher now uses one 7,200-second deadline for the opted-in exact
43.1 attempt. The 300-second windows, 30-second request ceiling, five-second
window reserve and 300-second timing margin are unchanged. The dry run, live
grant validation and attempt clock use the same cap. A checkpoint from the
old cap refuses rather than inheriting the longer deadline. The default
Docker push still uses 600 seconds.

The focused clock, protocol and stock-Publisher selection passed 45 tests;
two privileged cases were skipped. The installed 43.1 dry run admitted the
saved selection and reported `upload_timeout_seconds: 7200`,
`bulk_authority: not-checked` and `registry: not-contacted`. Both historical
receipts are still present with mode `0600`. No production attempt directory
was present. No credentials, GHCR registry requests, new upload session,
bulk staging, publication, visibility change or deployment followed.

The [revised admission assessment](../research/ticket19-ghcr-upload-paths.md#2026-12-19-admission-after-the-two-hour-cap-revision)
retains the range and commit-form proof, but the 45-minute session and
same-bearer evidence does not qualify two hours. The timing model has
nominal margin under the new cap, but is not qualifying timing evidence
within 6,900 seconds. Obtain applicable provider or separately authorized
probe evidence and measured or provider-supported exact-path timing.
Then establish exclusive authority through settlement, re-admit both
receipts and the actual source, image and consuming scratch, and freshly
reconcile daemon activity, both immutable tags and all exact descriptors.
No bulk grant was written and the single authorized attempt is unspent.

### 2026-12-19 21:39 UTC

The prior requirement to qualify two hours in advance is superseded for this
single exact attempt. The [guarded admission assessment](../research/ticket19-ghcr-upload-paths.md#2026-12-19-guarded-production-admission)
retains the 45-minute same-session and same-bearer observations, exact 4 MiB
acknowledgment, empty config commit and 2,434-second timing estimate. The
estimate leaves 4,766 seconds under the hard cap, but does not bound runtime.

The maintained grant now uses that evidence without claiming proof of
sustained timing or renewal. It refuses relaunch, a short credential,
inadequate owner authority or a newly missing previously committed
descriptor. The new admission regression first failed against the old
grant check. The focused protocol and installed Publisher selection then
passed 41 tests. Scoped Ruff and format checks passed; the installed dry run
reported `registry: not-contacted` and the unchanged 7,200-second cap.

The production preflight acquired the owner lock. The configured
`dafrenchyman` credential had `write:packages`, neither a Docker push client
nor an established daemon HTTPS connection was observed, and both
historical uncertain receipts were admitted. The resident tag and image
ID matched the selected ordered DiffIDs. The actual private consuming
scratch on ext4 admitted 6,091,284,033 bytes including metadata, with
116,815,568,896 bytes and 59,106,538 inodes available and no quota enabled.

At 21:39:22 UTC one maintained resumable invocation started. Under its lock,
the fresh immutable reads allowed staging; only `stock-000.tar` was
missing. Exact HEADs admitted the config and both smaller layers. The
expected immutable manifest is
`sha256:35c637c45c21c912b5cf874fdb1c8d2fb73a4a6f61433a15ff456ff37059cefe`.
The checkpoint capped total body charges at 6,074,507,575 bytes including the 758-byte
manifest. No upload body had been charged at the staging milestone. The
[sanitized milestone log](../../../../../output/tmp/g19-production.NkexUg/milestones.log)
and [admitted exact descriptors](../../../../../output/tmp/g19-production.NkexUg/admitted-exact.json)
retain the bounded facts. The next proof is acknowledgment, commit, exact
immutable readback, and authenticated pull or a terminal stop.

### 2026-12-19 21:58 UTC

The one authorized 43.1 attempt stopped on a per-request deadline, not the
7,200-second hard stop. The maintained encoder and spool verifier admitted
the exact encoded layer, and GHCR acknowledged 643 ranges on the same
session. The client continued over three clean five-minute boundaries.
It last proved an offset of 2,696,937,472 bytes. The next `PATCH` for
inclusive bytes 2,696,937,472 through 2,701,131,775 timed out. Its body
was charged, but the checkpoint still says `patch-pending`, not acknowledged.

At 21:57:41 UTC the Publisher exited 1 with `push-unknown`,
`The GHCR request deadline expired.`, and no manifest digest. The owned
client settled, no Docker push client or established daemon HTTPS socket
was observed after exit, and remote session cleanup is unknown. No
session status or cancellation was authorized or attempted. No final
blob `PUT`, manifest write or authenticated exact-digest pull ran. The
private checkpoint and spool remain in place, and the two historical
receipts were left alone.

A pull-only reconciliation under the owner lock finished 1,153.595 seconds
into the original clock. Both the exact tag and the expected digest
reference returned `404 MANIFEST_UNKNOWN`; the large layer HEAD returned 404. The config and two smaller layers still returned 200 with the exact
digest and length. These reads do not prove the partial session was
removed or disclose whether GHCR accepted the timed-out range. The
[sanitized settlement](../../../../../output/tmp/g19-production.NkexUg/settlement.json)
and [fresh readback](../../../../../output/tmp/g19-production.NkexUg/post-stop-readback.json)
record the distinct outcomes.

Strict mypy also passed on the three changed Python paths. No all-files
gate, second attempt, 44/v3 publication, application publication, alias
change, visibility mutation, anonymous pull, deployment or Git operation
ran. The single grant is spent. Immutable binding, authenticated exact pull,
and subsequent public proof remain unverified.

### 2026-12-19 22:04 UTC

Under the publication lock, the owner-only checkpoint matched the exact
43.1 descriptors, terminal receipt and sanitized settlement. Both historical
`push-unknown` receipts passed the maintained identity checks. The private
spool is still 6,074,506,817 bytes. The last proven next offset is
2,696,937,472; the charged `PATCH` through inclusive byte 2,701,131,775
remains pending. No checkpoint, spool or receipt changed.

One bodyless status `GET` used the exact saved location and the maintained
[GHCR transport](../../../../../src/batocera_gow/host/ghcr_wire.py#L513).
At 1,504.591 seconds on the original boot clock, GHCR returned `303 See Other`
to `github.com`, with no `Range` or authentication challenge. The request
stopped at GHCR. It did not follow the redirect or disclose the session
location or credentials. [OCI upload status](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#pushing-a-blob-in-chunks)
requires a `204`, cumulative `Range` and usable session `Location`.
[RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.4.4)
defines the `303` destination as a different resource, not an equivalent
session endpoint. The result matches the [earlier GHCR probe](../research/ticket19-ghcr-upload-paths.md#2026-12-19-live-resume-probe).

The current configured `dafrenchyman` identity obtained a bearer from the
same-repository `pull,push` exchange. No issue time or expiry was advertised,
and that bearer passed an exact config HEAD. This proves current repository
read access. The original bearer was not retained, so it cannot be compared
or tested. The redirect proves neither that the original session and bearer
remain usable for append nor that they expired. The server's current offset
and remote cleanup remain unknown.

An independent exchange requesting only `pull` found the exact 43.1 tag and
expected manifest digest both `404 MANIFEST_UNKNOWN`. The 44/v3 immutable
tag was also absent. The `stock-000.tar` digest HEAD returned `404`; the
config, `stock-001.tar` and `stock-share.tar` returned `200` with their exact
digests and lengths. This is committed-content evidence, not partial-session
evidence. No registry write, cancellation or pull ran.

There is no safe continuation. Only a provider-supported read proving
`Range: 0-2701131775` and a current location for the same session could
establish 2,701,131,776 as the next byte without replay. Writes would still
need separate authorization and a proven usable bearer within the original
unexpired clock. The [maintained entry point](../../../../../src/batocera_gow/host/stock_resume.py#L305)
refuses relaunch and the guarded grant is spent. Keep the terminal state;
do not replay the pending body, open a replacement session, commit or write
a manifest on this evidence.

### 2026-12-19 23:06 UTC

The one separately authorized 43.1/generic follow-up acknowledged all
6,074,506,817 bytes in 1,449 ranges on one new session. It stopped at the
single empty whole-digest `PUT` at 23:06:03 UTC, about 2,100 seconds into the
unchanged 7,200-second clock. The client timed out waiting for response
headers. The sanitized transfer record shows zero request-body bytes, as
expected for this commit, and no final header timing. This does not show
whether GHCR received or acted on the commit. The owned client settled.
The checkpoint remains `commit-pending`, with no verified new blob commit,
no manifest write, and remote cleanup unknown. No range recovery, commit
replay, cancellation or session status query ran.

The follow-up used the same owner lock and a separate single-use schema `3`
grant and journal. Before effects, the installed dry run and live admission
matched the resident image ID, supplied config and ordered DiffIDs, the
publishing credential and actual scratch filesystem. Fresh readback admitted
the config and two smaller blobs and found only `stock-000.tar` missing.
The Publisher verified the existing spool's exact encoded bytes and TAR
DiffID in place. The earlier spool, checkpoint and receipt and both older
receipts remained unchanged; no second spool was allocated.

At 23:06:05 UTC an independent pull-scoped read under the lock found the
43.1 immutable tag and expected manifest digest both `404 MANIFEST_UNKNOWN`.
The large blob was still `404`; the config and two smaller blobs still
matched exact digest and length. Those reads do not exclude later
finalization. The 44/v3 tag was also absent. No authenticated Docker pull,
public proof, 44/v3 or application publication, alias or visibility change,
deployment, or Git state change ran. Both guarded grants are spent.

All nine [all-files hooks](../../../../../output/tmp/g19-resilient.7B3Amu/final-all-files.log)
passed before live effects. The focused GHCR, Publisher and authentication
checks passed 107 cases with two skipped. See the
[settlement](../../../../../output/tmp/g19-resilient.7B3Amu/settlement.json),
[post-stop registry reads](../../../../../output/tmp/g19-resilient.7B3Amu/post-attempt-registry.json)
and [preserved original evidence](../../../../../output/tmp/g19-resilient.7B3Amu/original-after.json).
Resume only with separate authority for read-only reconciliation; do not
resend the commit or begin a new session.

### 2026-12-19 23:08 UTC

A [fresh pull-only reconciliation](../../../../../output/tmp/g19-resilient.7B3Amu/commit-reconciliation.json)
under the same owner lock finished at 23:08:25.975 UTC. The exact
`stock-000.tar` HEAD still returned 404. The config and two smaller
layers returned 200 with the expected digests and lengths. Both the
43.1 immutable tag and the expected manifest digest returned
`404 MANIFEST_UNKNOWN`. No write, session request or Docker pull ran.

The empty commit had a full **30.000-second request budget** and a
zero-byte body. The [work clock](../../../../../src/batocera_gow/host/ghcr_wire.py#L220-L249)
waits for a full 30 seconds plus five seconds of checkpoint reserve.
It does not shorten an ordinary [commit request](../../../../../src/batocera_gow/host/ghcr_resume.py#L671-L709)
to the window remainder. The [milestones](../../../../../output/tmp/g19-resilient.7B3Amu/milestones.ndjson#L33-L35)
already show `commit-pending` at +2,038.667 seconds, with 61.333 seconds
left in window seven and 56.333 seconds before the reserve. Settlement
at +2,100.391 seconds is not the commit timeout timestamp. The
[transport](../../../../../src/batocera_gow/host/ghcr_wire.py#L611-L663)
allows curl at most about 29.800 seconds inside the request budget after
the reap and diagnostic reserves, less setup and rounding. The
[settlement](../../../../../output/tmp/g19-resilient.7B3Amu/settlement.json)
records a request deadline in `response-headers`, zero body bytes and
no complete final headers. It does not retain the exact curl timer or
prove what GHCR did. Neither the five-minute remainder nor the
7,200-second cap cut the request short. The body budget was 6,074,507,575
bytes; 6,074,506,817 were already charged to acknowledged ranges, with
only the unwritten 758-byte manifest allowance left.

Keep `commit-pending`, both receipts and the original spool. No replay,
session probe, replacement upload or manifest write is authorized. The
404s do not prove remote cleanup or exclude later finalization. If
another authorized exact HEAD returns 200 with the pinned digest and
length, reuse that blob as committed evidence in a new authorization
decision. That would not establish a manifest binding or renew either
spent grant.

### 2026-12-20 03:48 UTC

Only the empty whole-digest `PUT` now gets a full 240-second request slot.
The client waits for the next original five-minute window if needed and
refuses if the slot, pending checkpoint and five-second reserve cannot fit.
The scoped bearer must cover the whole request. The 30-second range and
other request limits, 7,200-second hard cap, exact acknowledgment and
read-only commit reconciliation are unchanged.

The focused red run exposed the old 30-second cap and the missing boundary
refusal. The final local checks exercised a real curl exchange over loopback
TLS, early refusal of long timeouts on other request forms, rollover and
last-window refusal, short bearer and consumed checkpoint slot, and no
replay after an inconclusive exact HEAD. The GHCR, Publisher and registry
authentication files passed 121 cases with two skipped. The GHCR file then
passed all 66 cases after the fixture cleanup, and the final focused
commit/grant selection passed 23. Scoped Ruff lint and format passed.
`uv run --frozen --no-sync pre-commit run --all-files` passed all nine hooks.
The installed dry run on the retained 43.1 selection reported
`upload_timeout_seconds: 7200`, `registry: not-contacted` and
`bulk_authority: not-checked`.

No live credential lookup, registry request, session query, replay or new
upload ran. Both attempts remain terminal. This does not qualify a live
commit or establish an immutable binding. Resume only with separate
authority for exact read-only blob and manifest reconciliation.

### 2026-12-20 04:54 UTC

Authorized [pull-only reconciliation](../../../../../output/tmp/g19-commit-slot.466rwg/commit-reconciliation.json)
under the owner lock found the exact large-blob HEAD at `404` and both 43.1
manifest references at `404 MANIFEST_UNKNOWN`. The config and two smaller
blobs returned exact digest and length. These reads did not contact an old
session or prove remote cleanup.

The maintained CLI now admits a separate, single-use schema `4` grant. It
requires both terminal checkpoints and receipts, and re-verifies the
original spool in place. If the target blob or either manifest reference
becomes present during admission, it sends no new request body or session
creation. The 240-second empty commit slot, 30-second ordinary request
limit and 7,200-second hard cap are unchanged. The local red run exposed
the absent isolation; the final focused tests passed 48 cases. Scoped
Ruff lint and format and strict mypy passed on five files.

At 04:54:35 UTC, the one maintained invocation launched after fresh
pull-only registry, historical evidence, configured identity, resident
image, Docker idleness and consuming scratch admission. The ext4
filesystem reported 110,563,336,192 available bytes, 59,103,530 usable
inodes and no enabled quota. The [invocation](../../../../../output/tmp/g19-commit-slot.466rwg/invocation.json)
uses the same owner lock and separate private journal and receipt. Its
terminal settlement and exact manifest and authenticated pull outcomes are
not yet established by this entry.

### 2026-12-20 05:33 UTC

The single guarded 43.1 attempt published the exact immutable manifest
`sha256:35c637c45c21c912b5cf874fdb1c8d2fb73a4a6f61433a15ff456ff37059cefe`.
GHCR acknowledged the full 6,074,506,817-byte layer on one new session,
then the Publisher sent one empty whole-digest commit using the 240-second
slot and verified exact blob HEAD. Checkpoint samples show the commit
pending for at least 180 seconds; they do not time the HTTP response.
After fresh HEADs for all four descriptors and a fresh exact tag read
under the same lock, the Publisher sent one 758-byte manifest. The total
charged body bytes equaled the 6,074,507,575-byte budget.

The Publisher matched the exact manifest bytes at both tag and digest and
completed the maintained authenticated digest-pinned Docker pull. The
pulled reference matched the verified image ID, supplied configuration
and all three ordered DiffIDs. It settled at 2,320.246 seconds on the
original 7,200-second clock with no recorded failure. CLI exit 1 denotes
`awaiting-public-verification`, not failed immutable publication.
Independent pull-only reads under the owner lock returned exact `200`
for all four descriptors and both manifest references.

See the [settlement](../../../../../output/tmp/g19-commit-slot.466rwg/settlement.json),
[registry readback](../../../../../output/tmp/g19-commit-slot.466rwg/post-attempt-registry.json),
[authenticated pull](../../../../../output/tmp/g19-commit-slot.466rwg/authenticated-pull.json)
and [before/after preservation proof](../../../../../output/tmp/g19-commit-slot.466rwg/original-after.json).
The old checkpoints, receipts and original spool did not change. No old
session request, commit replay, retry, 44/v3 or application publication,
alias or visibility change, anonymous pull, deploy or Git operation ran.

This closes the guarded commit, manifest-write/readback and authenticated
pull criteria for 43.1. The combined-selection criteria remain open:
separately authorize 44/v3 publication and authenticated binding, observe
Public visibility independently, and run maintained anonymous pulls of
both exact digests. This run did not close the broader physical/provider
limit, source/provenance and incompatible-route, unchanged application
publication, rollover-consumer or final public proof criteria. The
all-files gate was not rerun for this tranche.

### 2026-12-20 08:06 UTC

43.1/generic remains published at
`sha256:35c637c45c21c912b5cf874fdb1c8d2fb73a4a6f61433a15ff456ff37059cefe`.
A fresh pull-scoped [readback](../../../../../output/tmp/g19-public-acceptance.e81uDD/43-binding-and-v44-tag.json)
under the publication lock returned byte-identical 758-byte manifests at
the immutable tag and digest, with the exact config and all three ordered
encoded layers. All four blob HEADs returned `200` with the expected
digest and length. The [resident digest reference](../../../../../output/tmp/g19-public-acceptance.e81uDD/43-resident-pinned.json)
matched the saved image ID, supplied config and ordered DiffIDs. That
local inspection is not a new pull. The GitHub package API still reported
`private`. The managed browser was not signed in, and neither relay nor CDP
was available. The desktop window that first showed the stock-base
package switched to the application package before it could be safely
controlled. No settings action ran. The owner must change the stock-base package to Public
before `--verify-public` can prove anonymous reuse of this digest.

44/v3 build `0a54d6bd7e0b4e84a813a4ab53de5895` passed [maintained dry run](../../../../../output/tmp/g19-public-acceptance.e81uDD/v44-preflight.json)
and [resident tag identity](../../../../../output/tmp/g19-public-acceptance.e81uDD/v44-tag-identity.json).
Its largest physical layer is 8,999,874,560 bytes, below the local
9,000,000,000-byte cap. None of its three DiffIDs had a Docker compressed
digest mapping. A local stream through the maintained Go 1.24.10 encoder
matched all three raw DiffIDs and reproduced the known 43.1 SHARE encoding
as a control. No compressed archive was kept. The [fresh exact reads](../../../../../output/tmp/g19-public-acceptance.e81uDD/v44-reuse-and-timing.json)
returned `404 MANIFEST_UNKNOWN` for the immutable tag and `404` for each
exact encoded blob. Target reuse was zero:

| Missing blob      | Encoded bytes |
| ----------------- | ------------: |
| Config            |         1,077 |
| `stock-000.tar`   | 6,010,622,153 |
| `stock-001.tar`   | 3,356,118,653 |
| `stock-share.tar` |           340 |
| Total             | 9,366,742,223 |

The [observed Docker rate](#2026-12-16-0558-utc) of 39.98 Mb/s implies
1,874 seconds for payload alone. The 595-second work interval after
reserving five seconds for settlement could carry at most about 2.97 GB
at that rate. Either large blob alone exceeds that allowance. With
zero reuse, the route needs at least 125.94 Mb/s of sustained payload
throughput before compression, registry and manifest overhead. The
observed rate is not an uplink ceiling; there is no evidence of enough
throughput to admit this push. No push, mount, session request, visibility
change, pull, application or alias operation, deployment or Git change ran.

### 2026-12-20 08:37 UTC

The exact 44/v3 bounded route is implemented, but no attempt was admitted
or launched. The installed dry run reported the expected
`sha256:ce7fe1d59464408be37d814dbe4a802a22db3a9a25259a5245cf510164a24459`
manifest without registry access or an authority check. Under the owner
lock, pull-only reads returned `404` for the immutable tag, expected
manifest digest and all four exact descriptors. Local inspection confirmed
the resident image ID, supplied config and three ordered DiffIDs. There
were no reusable target blobs and no authenticated 44/v3 digest pull.

The [timing and auth evidence](../research/ticket19-ghcr-upload-paths.md#2026-12-20-exact-44v3-timing-and-bearer-admission)
shows 2,929 seconds of projected ranges alone, beyond the observed
2,700-second single-bearer interval. The largest blob individually projects
to 2,118 seconds including the full commit slot, before other work.
Two read-only scoped exchanges returned the same bearer and no
issue time or expiry, so they did not establish a fresh usable lifetime.
No session, checkpoint, live grant, registry write or retry ran. Reconcile
new exact reuse or obtain separate approval and independent credential
evidence for a between-blob contract; do not reset authorization on exchange.

The stock-base package API still reported `private`. The separate
managed tab was signed out, and there was no browser relay. No user tab,
application setting or package setting changed. Public verification
remains blocked until the owner changes the exact stock-base package to
Public. Then verify anonymous access to the already-bound 43.1 digest and,
once it is independently published and authenticated, the exact 44/v3 digest.

### 2026-12-20 08:43 UTC

Final local checks passed. The GHCR protocol, stock Publisher and registry
authentication files passed 140 tests; two opt-in sudo cases were skipped.
The local controls rejected a stale missing set before writes, used separate
sessions and one exact manifest for multiple missing descriptors, and refused
relaunch through the 44/v3 grant. The modeled public verifier refused an
unbound v44 attempt without falling back to a push. Actual installed dry runs
admitted the pinned 44/v3 and 43.1 bases at 7,200 seconds and kept the ordinary
44/v3 route at 600 seconds, with no authentication or registry access.

`uv run --frozen --no-sync pre-commit run --all-files` passed all nine hooks.
No live 44/v3 attempt journal or receipt exists. The timing and public proof
blockers recorded above are unchanged.

### 2026-12-20 09:12 UTC

After the host reboot, the owner lock was free and there was no 44/v3 grant,
invocation marker, journal or receipt. Fresh pull-only reads under that
lock returned `404` for both immutable manifest references and all four
exact descriptors. The installed dry run selected the expected 758-byte
manifest without registry access. The retained three-file check passed
149 tests with two opt-in sudo skips; after the test fixture's typing
correction, all 15 selected v44 cases passed. All nine hooks passed
before launch with `pre-commit run --all-files`.

Live admission rechecked the same missing set, owner credentials, resident
config and ordered DiffIDs, Docker idleness and consuming scratch. The
ext4 filesystem reported 111,407,534,080 available bytes, 59,098,379 usable
inodes and no enabled quota. The retained Go 1.24.10 encoder reproduced the
exact 340-byte SHARE layer and original DiffID. The four projections were
550, 2,700, 1,750 and 550 seconds; staging, auth, binding, pull and
settlement brought the total to 6,500 seconds. These estimates are not
sustained-throughput or bearer-lifetime proof.

The one maintained invocation launched at 09:12:01 UTC and created its
exclusive checkpoint at 09:12:03 UTC. At 09:12:12 UTC it recorded exact
HEAD proof of the 1,077-byte config commit. The grant is spent. This entry
does not establish a layer commit, manifest binding or authenticated pull.

### 2026-12-20 10:22 UTC

The one guarded invocation published the exact immutable 44/v3 manifest
and completed its authenticated digest-pinned Docker pull. The Publisher
used the same scoped bearer and original five-minute windows throughout.
Each blob had its own session and one empty whole-digest commit with the
240-second slot. It recorded exact digest and length from HEAD before
opening the next session. The two large commits were verified at
09:55:08 and 10:19:32 UTC; the final SHARE commit followed at 10:22:05.

After fresh checks of all four descriptors and the immutable tag, the
Publisher sent one 758-byte manifest. The charged body bytes matched
the 9,366,742,981-byte budget exactly. It settled in 4,210.827 seconds
on the original 7,200-second clock with no failure. Exit 1 means
`awaiting-public-verification`, not an immutable publication failure.

Independent pull-only reads under the owner lock returned `200` for the
immutable tag and expected digest, both with byte-identical pinned
manifests. All four blobs matched exact HEAD digest and length. The
authenticated pull matched the image ID, supplied config and all three
ordered DiffIDs. The prior 43.1 checkpoints, receipts and original spool
were unchanged. No old session request, retry, application or alias
change, visibility change, deployment, user-tab action or Git mutation ran.

Public proof is still blocked: the package API reported `private`, and
neither anonymous pull ran. The package owner must set the stock-base
package to Public; then observe that visibility independently and run the
authorized anonymous verifiers for both existing digests. This attempt
does not close the broader physical/provider limits, source/provenance
refusals, incompatible routes, unchanged application publication or
rollover-consumer criteria.

### 2026-12-21 01:21 UTC

The maintained package metadata GET returned package `18178237`,
`dafrenchyman/batocera-gow-stock-base`, type `container`, two versions and
visibility `private`. Under the owner lock, the maintained stock-base
admission and GHCR transport used pull-only scope to verify the retained
43.1/generic digest
`sha256:35c637c45c21c912b5cf874fdb1c8d2fb73a4a6f61433a15ff456ff37059cefe`
and 44/v3 digest
`sha256:ce7fe1d59464408be37d814dbe4a802a22db3a9a25259a5245cf510164a24459`.
Both immutable tags and both digest references returned `200` with their
exact 758-byte manifests. All eight config/layer HEADs returned `200`
with the expected digests and lengths. This was registry readback, not a
Docker pull or anonymous proof.

The browser tool found no Chrome relay, no Tern pane and no configured
CDP target. The isolated managed Chromium tab opened the exact stock-base
URL but showed GitHub's signed-out 404 and a Sign in link. No controllable
signed-in stock-base tab was available. No borrowed tab, desktop focus or
application page was used. No visibility change, anonymous pull, upload
session, application or alias change, deployment or Git operation ran.

Public visibility and anonymous-pull acceptance remain unchecked. The
package owner must make this stock-base package Public. Then read its
visibility independently and run the two `--verify-public` commands
above against the existing bindings. Neither upload grant may be reused.

### 2026-12-21 01:25 UTC

GitHub's package API independently reported `visibility: public` at
01:24:16 UTC for container package `18178237`,
`dafrenchyman/batocera-gow-stock-base`, with two versions. Both maintained
`--verify-public` runs then exited `0` using the original stock-base
records and the existing publication lock.

| Exact selection                                        | Anonymous manifest digest                                                 | Original config digest                                                    |
| ------------------------------------------------------ | ------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| 43.1/generic, build `aee4dcfff8304c5b9965489b7513b486` | `sha256:35c637c45c21c912b5cf874fdb1c8d2fb73a4a6f61433a15ff456ff37059cefe` | `sha256:c06be8269a0a61a00d027e4a347581123bf11d307fae5af546b8a20e40ee6dcf` |
| 44/v3, build `0a54d6bd7e0b4e84a813a4ab53de5895`        | `sha256:ce7fe1d59464408be37d814dbe4a802a22db3a9a25259a5245cf510164a24459` | `sha256:b227f1bdb59e76fa24d30804089378147e92149a26db7825536cec512a8a2ccb` |

With an empty Docker credential configuration, the verifier resolved
and pulled each `ghcr.io/dafrenchyman/batocera-gow-stock-base@sha256:…`
reference. It matched each pulled image ID, every supplied config key
and all three ordered DiffIDs. A local receipt comparison matched the
original saved config bytes by digest, the original DiffID order and
the previously bound registry descriptors. Each canonical receipt
matches its updated resumable receipt and records `success`, `reused`,
`public`, the exact anonymous reference and no aliases. The prior
login-verified receipts remain distinct from the subsequent public bindings.
The daemon already had the exact images; this proves anonymous pull
and identity, not a cold download of every blob.

This closes public visibility and anonymous exact-digest pull acceptance
for both selections. The ticket remains Blocked. These pulls did not
establish provider upload timing, negative source and incompatible-route
coverage, application publication, rollover for all retained consumers,
or final documentation and review. The source receipts still say the exact
official binary revisions are unknown and availability is directions only.
No upload session, manifest or alias write, application action, deployment,
Git operation or new all-files check ran.

### 2026-12-21 01:45 UTC

Closed the local provenance, source, route, retained-consumer and documentation
checks. Reused both public verification receipts. No pull, credential
lookup, registry write, application publication, deployment, Git mutation
or runtime/Xenia change ran.

- **Size and timing.** File-only preflight checked all six actual stock layer
  lengths without reading the layer bodies. The largest physical and encoded
  layers respectively were 8,998,787,072 and 6,074,506,817 bytes for 43.1,
  and 8,999,874,560 and 6,010,622,153 bytes for 44/v3. All meet the local
  physical cap and are numerically below the published 10 GB limit. The
  ordinary dry runs retained 600 seconds. The [actual ordinary push](#2026-12-16-0558-utc)
  reached that deadline and retained `push-unknown` with local settlement.
  Installed dry runs for both pinned resumable selectors reported 7,200
  seconds and no registry or authority check. The focused clock, commit-slot
  and checked-range selection passed 16 cases.
  The separately bounded attempts completed in 2,320.246 and 4,210.827
  seconds including non-upload work. Neither the eventual registry success,
  the client windows nor these total times establish which operation the
  provider's ten-minute limit measures. The combined size/provider timing
  criterion stays unchecked.
- **Negative checks.** Application preflight used to let a contradictory
  stock-only role select source checks that omit application dependency
  directions. It now refuses that manifest before invoking Docker. The
  strict public receipt reader also rejects missing or overstated source
  availability; both real receipts already record `directions-only-not-downloaded`
  and unknown exact official binary revisions. Focused tests refused missing
  provenance, selected source/notices/directions, incompatible role/schema
  and committed-only/worktree cases. Neither prior deferred positive route
  was reopened.
- **Rollover and recovery.** The actual per-selection records for builds
  `4460bedb242f4c3b926db5370f4d5dcc` and `a68fb9dc839e4e12b4e619fbf79b365f`
  resolved to their own retained evidence after the global selection moved
  to 44/v3. File-only application preflight matched both saved configurations,
  six ordered layers, original bases, preservation and selected source;
  both refused default committed mode. The actual historical v44 build index
  still selected its matching modern worktree publication receipt, and
  published preparation refused at the committed-source guard. The retained
  original 43.1 receipt still matches the historical canonical receipt and
  refuses modern schema admission. Both base public receipts still validate
  against the original base records and public bindings. No registry fallback
  or rebuild ran. The earlier `push-unknown` records and guarded recovery
  boundaries are preserved; the local client-failure fixture does not prove
  daemon or provider rollback.
- **Focused verification and review.** The stock-source/deadline selection
  passed 38 cases with two opt-in sudo cases skipped. The selected Remote,
  publication, authentication, build, and cleanup cases passed 63. The
  application policy and publication selection passed 59; after both fixes,
  the affected Publisher, receipt, remote payload and rollover selection
  passed 33. Scoped Ruff lint/format and strict mypy passed. Review confirmed
  the role check applies to early preflight and its effect-boundary
  revalidation, and that the strict availability check leaves historical
  successful base receipts usable. The [recipient guide](../../../../../SOURCE.md#stock-base-recipients-and-operators)
  and [current release status](../../../../current/app.md#public-stock-bases)
  now point to the observed versions and limits.

Application alias behavior passed modeled tests only. No exact application was
selected and authorized for publication in this tranche. The [43.1 matrix
report](13-duckstation-provider.md#2026-12-15-1748-utc) does not replace full image qualification
or operator acceptance. The retained [v44 composition](../explore.md#canary-evidence-gap-on-the-exact-resident-v44-build)
is not complete. Resume only with the provider and application inputs identified
above. The first `uv run --frozen --no-sync pre-commit run --all-files`
passed eight hooks; Prettier reformatted only this ticket. The required
stable gate runs after the closeout edits.

### 2026-12-21 06:24 UTC

The user approved the revised specification as Ready and authorized this ticket's stock-base closeout. All active criteria passed. The prior provider timing and live application publication criteria remain unchecked as historical proof limits.

- **Exact public bases.** The maintained receipt reader admitted both canonical public receipts. Each matched its guarded-run receipt and the [retained public proof](#2026-12-21-0125-utc): package `18178237` observed as Public, a separate anonymous exact-digest pull, the original configuration and all three ordered DiffIDs, and no application aliases. The two 758-byte manifest records matched the published digests and ordered encoded descriptors. The authenticated pull and readback receipts bound the same identities. The anonymous pulls reused already resident images; they do not prove a cold download.
- **Size and client timing.** The six actual physical file lengths matched the producer records. Maximum physical and encoded lengths were 8,998,787,072 and 6,074,506,817 bytes for 43.1/generic and 8,999,874,560 and 6,010,622,153 bytes for 44/v3. Retained dry runs showed 600 seconds on the ordinary route and 7,200 seconds only for the pinned guarded selectors. The ordinary push timed out with client settlement and `push-unknown`. The guarded runs settled in 2,320.246 and 4,210.827 seconds. Earlier pending range and commit receipts still record remote cleanup as unknown. Neither result establishes GHCR's provider-side ten-minute interval.
- **Local admission and recovery.** Read-only preflight selected the original stock bases and resolved both retained application builds after rollover. It matched each application's six ordered layers and preservation records without invoking an external command. The published v44 worktree receipt and original legacy 43.1 record still refused strict application preparation. Current source directions admit the selected notices and retain the unknown exact upstream binary revision and directions-only availability. The [focused local evidence](#2026-12-21-0145-utc) covers the source and route refusals and modeled alias policy, not a live application release.

The first `uv run --frozen --no-sync pre-commit run --all-files` passed eight hooks; Prettier changed only the acceptance table alignment in the specification. The stable run exited 0 in 150.862 seconds, with all nine hooks passing and no further changes. Final review matched the public evidence to the Publisher's separate visibility and anonymous verification stages and the local evidence to the maintained receipt and preflight consumers. There were no stock-base correctness blockers. No behavioral suite, pull, upload, registry query, rebuild, deployment or Git mutation ran during closeout.

At this checkpoint the specification stayed Ready and active. Strict packaged validation on exact v44 build `a68fb9dc839e4e12b4e619fbf79b365f` still exited 1 with 104 of 105 accepted cases, with Canary visual review pending. The [subsequent operator review and successful strict report](13-duckstation-provider.md#2026-12-21-0630-utc) closed that gap, not this ticket's stock-base evidence. See [whole-spec delivery](../completion.md) for the separate local and packaged gates. Release qualification and operator sign-off remain independent.
