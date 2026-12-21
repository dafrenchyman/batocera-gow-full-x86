# Research: Publish the exact ticket 19 base on the existing link

## Question and evidence

Can the existing 43.1/generic base reach `ghcr.io/dafrenchyman/batocera-gow-stock-base` on the existing uplink without rebuilding it? A faster sender is out of scope. The initial assessment used the [ticket](../tickets/19-public-base-publication.md), retained receipts and transport evidence, and public protocol, client and provider sources. Two authorized no-commit probes tested [short continuation](#2026-12-19-live-resume-probe) and [continuation past ten minutes](#2026-12-19-five-minute-window-lifetime-probe).

- The two receipts name the same immutable 43.1/generic version, `batocera-v43.1-generic-build-aee4dcfff8304c5b9965489b7513b486`. Both say `push-unknown`, with no manifest digest. The [original receipt](../tickets/19-public-base-publication.md#2026-12-16-0138-utc) did not record the cause. In the [guarded attempt](../tickets/19-public-base-publication.md#2026-12-16-0558-utc), the Publisher hit its own deadline at 600 seconds and settled the owned client. Neither receipt records a GHCR timeout response or proves rollback. The [latest retained reads](../tickets/19-public-base-publication.md#2026-12-19-0853-utc) found both immutable tags absent and the package API returned 404. These are observations from that window, not a fresh registry check.
- The [blob checks](../tickets/19-public-base-publication.md#2026-12-16-0447-utc) found `stock-001.tar` and `stock-share.tar` in the target repository by their exact compressed digests, at 3,116,606,349 and 339 bytes. The guarded reconciliation confirmed both again. `stock-000.tar` had no local compressed digest mapping, so neither its committed presence nor a partial upload is known. The two successful blob HEADs without a visible tag or package show why manifest and blob reconciliation are separate.
- The guarded connection had 2.82 GB acknowledged by 05:56:47 UTC. Its acknowledged-byte rate was 39.98 Mb/s over the preceding 269 seconds with send data queued. This shows slow progress on that connection, not a known ISP cap, a GHCR rate limit or a blob receipt. The earlier compression sample estimated 5.66 GB on the wire for `stock-000.tar` and overestimated the known `stock-001.tar` by about 0.55 GB. Treat 5.66 GB as a planning estimate, not a bound. No 44/v3 push ran.

## What the limits and protocol say

[GitHub's troubleshooting page](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#troubleshooting) says "10 GB size limit for each layer" and "10 minute timeout limit for uploads." It does not say whether ten minutes measures one HTTP request, idle time, the blob session or the full image push. It does not define the byte basis of 10 GB. GitHub's [format support](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#about-container-registry-support) lists Docker schema 2 and OCI image formats. That is not a promise about upload-session lifetime, chunk size, offset recovery or mount behavior. No GHCR entry appeared in the OCI conformance listings examined for [v1.0](https://github.com/opencontainers/oci-conformance/tree/main/distribution-spec/v1.0), [v1.1](https://github.com/opencontainers/oci-conformance/tree/main/distribution-spec/v1.1) or [live](https://github.com/opencontainers/oci-conformance/tree/main/distribution-spec/live). Absence is not evidence of non-support.

The [Publisher](../../../../../src/batocera_gow/host/publish.py#L114-L168) sets one local 600-second budget for the entire `docker push`, including five seconds reserved for client settlement. It covers all missing data sent by that invocation and the manifest write; it is not a per-blob or per-request timer. Both exact bases cleared the project's 9,000,000,000-byte physical layer check. GitHub's answer can rule a staged route in or out on the server, but cannot change the local contract. Splitting a publication into separate registry operations with more than 600 seconds of aggregate upload would change that contract, even if each operation were short. Do not reset the clock per chunk or move the same transfer into an uncapped staging step.

### Chunking and resuming one blob

[OCI Distribution v1.1.1](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#pushing-a-blob-in-chunks) specifies an empty `POST` to open an upload, ordered `PATCH` requests with inclusive `Content-Range` and `Content-Length`, and a closing `PUT` with the digest of the **whole** blob. A successful `PATCH` returns `202`, `Range` and the next `Location`. Use that location, including its query parameters, rather than reconstructing it. After a `416`, `GET` on the active session returns `204` with the accepted range and location; the next offset is the last accepted byte plus one. A registry can advertise a minimum chunk size. Resuming requires a still-valid session and the exact same bytes to seek back into. The standard does not set a GHCR session lifetime or say whether a refreshed bearer token can resume a particular GHCR session. A `201` from the closing `PUT` and a matching blob HEAD establish the blob, not an image. The [manifest write](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#pushing-manifests) is separate.

The tested classic [Moby 27.5.1 push path](https://github.com/moby/moby/blob/v27.5.1/distribution/push_v2.go#L423-L500) streams a layer through optional gzip and `ReadFrom`. The [vendored writer](https://github.com/moby/moby/blob/v27.5.1/vendor/github.com/docker/distribution/registry/client/blob_writer.go#L40-L74) sends that stream as one body-bearing `PATCH`, then [commits with an empty `PUT`](https://github.com/moby/moby/blob/v27.5.1/vendor/github.com/docker/distribution/registry/client/blob_writer.go#L123-L149). That is not a sequence of bounded range requests, and rerunning this path is not byte-offset resume. [Docker's progress numbers](https://docs.docker.com/reference/cli/docker/image/push/) count uncompressed bytes. Its concurrency option is for separate layers, not ranges of one blob. It's the wrong knob for one long, backlogged layer. [Tart's own help](https://github.com/openai/tart/blob/2.42.0/Sources/tart/Commands/Push.swift#L22-L29) reports a less-than-4-MB GHCR limit for its chunked mode. That is a client-maintainer compatibility note, not a GitHub contract or evidence about Moby's streaming `PATCH`, the current server, or the ten-minute timer.

First-hand reports point to a narrower path than either "GHCR supports OCI chunks" or "GHCR cannot append." [Lajstrom's November 2026 measurements](https://github.com/lajstrom/lajstrom/blob/809c96ca57101f36fe306c9c85bb1dd2fe02b0ac/docs/registries/ghcr.md#upload-sessions) observed cumulative ranges with explicit `Content-Range` and a maximum of 4 MiB per ranged `PATCH`. A range-free `PATCH` replaced the previous bytes. The authors also observed finalization with a ranged tail in the digest `PUT`, a session-status `GET` that redirected to a web 404, and `DELETE` returning 405. [The mise report](https://github.com/jdx/mise/issues/14016) saw 416 with its 64 MiB ranged path and [its maintainers switched to one streamed PATCH](https://github.com/jdx/mise/pull/14017). These are observations about particular clients, requests and repositories. They neither establish the timer scope nor prove that this target can recover an ambiguous in-flight `PATCH`. [Regctl v0.8.3](https://github.com/regclient/regclient/blob/v0.8.3/scheme/reg/blob.go#L434-L616) has in-process range recovery and sends an empty final `PUT`; its chunk setting alone does not supply durable resume or validate GHCR's finalization behavior.

**Ask GitHub before relying on session age.** No official clarification of the timer scope was found. The [community report that cites a support exchange](https://github.com/orgs/community/discussions/77429#discussioncomment-9759841) points back to the same two documented limits. An [accepted community answer](https://github.com/orgs/community/discussions/143356#discussioncomment-15450852) attributing a stall to a whole-push GHCR timer is not a provider clarification. With separate approval, use [GitHub Support](https://docs.github.com/en/support/contacting-github-support/creating-a-support-ticket) if eligible, or ask in the Packages community and seek a GitHub staff answer. Ask what starts or resets the ten minutes, whether there is an independent request, idle, session-age or publication limit, and whether a continuously advancing ranged session can commit after that age. Ask for the supported range format and chunk limits, authoritative offset recovery after a lost response, continuation from a new client with renewed authorization, final `PUT` and cancellation behavior, and retention of committed unreferenced blobs for a later first manifest. Provide sanitized timestamps, statuses and request IDs if available, not credentials, bodies or upload URLs.

### Reuse and cross-repository mounts

[OCI mount](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#mounting-a-blob-from-another-repository) asks the same registry to link an existing blob by digest using `POST /v2/<target>/blobs/uploads/?mount=<digest>&from=<source>`. Expect `201` and a matching target HEAD for success. A `202` is an opened upload session, not a mount; it does not distinguish unsupported mounts from a digest or repository the server cannot mount. Check source read access and target write access under the approved identity. [Registry bearer scopes](https://distribution.github.io/distribution/spec/auth/token/#requesting-a-token) are tied to resources and actions. Package association or the same account name is not equivalent to a source-read grant. No same-host mount of this exact blob was established, and no matching committed source digest has been identified. A shared DiffID alone will not do. [Moby](https://github.com/moby/moby/blob/v27.5.1/distribution/push_v2.go#L325-L394) tries known target digests first, then eligible same-registry mount candidates from its own metadata. Neither mounting nor a target `HEAD` on an already-present digest publishes a manifest. Do not seed another package to create a mount source.

## Commit complete blobs, then the immutable manifest

[OCI Distribution separates blob commit from manifest commit](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#push). A later client can reuse a complete same-repository blob by digest without the upload session. The two 43.1 blobs remained HEAD-visible across the [December 16](../tickets/19-public-base-publication.md#2026-12-16-0447-utc) and [December 19](../tickets/19-public-base-publication.md#2026-12-19-0853-utc) checks without the intended manifest or a visible package. That is direct evidence for independently committed progress on this target, not a retention guarantee. The [Lajstrom first-manifest probe](https://github.com/lajstrom/lajstrom/blob/809c96ca57101f36fe306c9c85bb1dd2fe02b0ac/docs/registries/ghcr.md#create-on-push) likewise saw separate commits and first-manifest success, but found blob `GET` could fail before that manifest even when `HEAD` worked. Do not rely on pre-manifest readback or on the package API as a blob inventory.

The exact-image route would pin the original raw config and the admitted ordered DiffIDs, then record the intended manifest bytes and its ordered descriptors, including each encoded blob's digest, length and media type. [OCI distinguishes DiffIDs from encoded digests](https://github.com/opencontainers/image-spec/blob/v1.1.1/config.md#layer-diffid). Verify any locally prepared gzip blob against the retained uncompressed TAR identity and keep the encoded bytes seekable and unchanged across requests. A different gzip encoding of the same TAR keeps the DiffID but may lose registry reuse and change the manifest digest. Use the verified mappings for the two known descriptors. Determine the exact compressed digest and size of `stock-000.tar`, then HEAD it; the missing Docker cache mapping is not evidence of registry absence. Prefer the existing Docker schema 2 representation used by [Moby](https://github.com/moby/moby/blob/v27.5.1/distribution/push_v2.go#L179-L196) and the [maintained stock-base reader](../../../../../src/batocera_gow/host/remote_payload/publication.py#L363-L389), rather than assuming an arbitrary OCI manifest is accepted end to end.

In an approved staged route, commit only missing complete blobs in the exact target. A successful closing `PUT` returns `201`; confirm the exact target digest and length with fresh `HEAD` before counting it. For a lost or uncertain final response reconcile by digest before any retry. Check every config and layer descriptor again immediately before the single manifest write. Recheck the immutable tag under exclusive publication authority: if an exact manifest already exists, verify and bind it; if it differs, refuse. Do not assume GHCR enforces immutability of the tag; the [same provider measurements](https://github.com/lajstrom/lajstrom/blob/809c96ca57101f36fe306c9c85bb1dd2fe02b0ac/docs/registries/ghcr.md#immutable-tags) observed tags being repointed. On authorized finalization, bind the observed tag and manifest digest to the admitted config and ordered layers using [the maintained verification](../../../../../src/batocera_gow/host/publish.py#L715-L745). The blob stages and manifest write alone do not establish public acceptance.

## Does the stock layout need to change?

Not on current evidence. If `stock-000.tar` already exists in the target, or an approved existing GHCR source has the exact encoded digest for a mount, avoid the bulk upload. Otherwise staging complete blobs solves the whole-image clock only if each missing blob can itself be committed within the applicable budget. At the observed 39.98 Mb/s, 540 seconds of continuous transfer carries at most about 2.7 GB before overhead. The estimated 5.66 GB `stock-000.tar` needs about 19 minutes of payload time at that rate; even the already present 3.12 GB blob would take over ten minutes if it had to be sent again. Chunking can preserve an exact layer across requests if the server keeps one session alive long enough. It does not reduce its size or make that transfer fit the current whole-push contract.

If GHCR imposes a hard per-blob deadline and cannot resume a session across the time actually needed, and exact reuse/mount and a fitting encoding are unavailable, then smaller independently committed layers are a possible fallback under a revised publication contract. Uploading byte pieces as separate blobs does not assemble the original layer; a [manifest lists complete layer descriptors in stack order](https://github.com/opencontainers/image-spec/blob/v1.1.1/manifest.md#image-manifest-property-descriptions). Repartitioning changes the ordered DiffIDs, config ID and manifest. It needs new immutable build identities, fresh ticket 07 stock/boot/SHARE and metadata proof, and fresh ticket 08 bindings or qualification for any derived images that adopt it. It cannot stand in for either ticket 19 selection under the current grant. It would not make the same total missing bytes fit an unchanged whole-push deadline.

## Smallest discriminating experiment

First ask GitHub with separate authorization, and do coordinated read-only reconciliation of both immutable tags, daemon activity and known blobs. The [exact descriptor check](#2026-12-19-exact-descriptor-reconciliation) has since pinned `stock-000.tar` and found it absent. Recheck the exact digest before any later write. Do not repeat the Docker push or the faster-sender probe.

If the exact blob is absent and support does not resolve the protocol question, the smallest live gate is one explicitly authorized ranged session in the exact 43.1 target, capped at 60 seconds including cleanup and 2 MiB of upload data. Use the exact retained config if its digest is absent by HEAD and the grant permits committing that blob. Send two small nonempty, consecutive `PATCH` ranges, keeping a nonempty tail for the closing digest `PUT`. Persist the first acknowledged offset privately, end that client, and start a fresh authenticated client. Query the session once for a server-confirmed offset; do not follow a redirect or forward credentials to a web page. If status is unavailable but the first range was definitively acknowledged, the second `PATCH` at that exact next offset can still test clean continuation. It cannot prove recovery from a lost response. Require `202` with the expected cumulative range on both chunks, then `201` for the whole config and matching target HEAD if finalization was authorized. On a failed or ambiguous range, changed session, or chunk minimum above the cap, stop without replay or a new session. If the config is already present, a two-range prefix of the admitted missing layer is the no-commit alternative, only if the grant allows leaving an incomplete session. No synthetic committed blob, manifest or tag is needed. Try session cancellation only if authorized; if unsupported or unconfirmed, record that state instead of claiming cleanup.

A short pass is evidence for append across clients and, if exercised, digest commit. The [lifetime probe below](#2026-12-19-five-minute-window-lifetime-probe) separately tested acknowledged append past ten minutes, with a short request about once a minute. It did not establish the roughly 20 minutes plus request overhead needed to send the exact 6.07 GB blob. The [proposed publication revision](../explore.md#ticket-19-proposed-publication-revision-not-approved) calls for a longer lifetime test unless GitHub confirms the needed behavior. No bulk transfer follows automatically.

### 2026-12-19 exact descriptor reconciliation

A bounded local replay read the 43.1/generic daemon's tar-split metadata and used the same Go toolchain and [Moby 27.5.1 gzip path](https://github.com/moby/moby/blob/v27.5.1/distribution/push.go#L95-L121). It matched the admitted `stock-000.tar` DiffID and reproduced the previously confirmed `stock-share.tar` compressed digest and size. The exact encoded `stock-000.tar` is 6,074,506,817 bytes, `sha256:d8abde8cf38efeb6c6f9f1915eaeef3cdff411bee6a319e7414734de9c5bea3e`. No archive was retained.

At 09:06:35 UTC, a pull-scoped [blob HEAD](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#checking-if-content-exists-in-the-registry) returned HTTP 404 for that digest in the stock-base target. No committed copy was visible at that time; any partial session remains unknown. The measured length supersedes the earlier compression estimate and implies about 20 minutes of payload time at 39.98 Mb/s, before per-request overhead. The replay and lookup changed no registry state.

### 2026-12-19 live resume probe

At 09:10:04 UTC, one authorized [OCI ranged upload session](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#pushing-a-blob-in-chunks) ran against `ghcr.io/dafrenchyman/batocera-gow-stock-base`. It used the existing GitHub CLI credential and verified TLS. The credential lookup, registry requests and cancellation response took 1.91 seconds. The two `PATCH` bodies carried 131,072 bytes of synthetic data in total, within the 2 MiB and 60-second caps.

| Request                                                          | GHCR response                                                                                                       |
| ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Empty `POST`                                                     | `202`, `Range: 0-0`, and a usable session location. No `OCI-Chunk-Min-Length` advertised.                           |
| `PATCH` with `Content-Range: 0-65535`                            | `202`, `Range: 0-65535`, same session. The acknowledged next offset was 65,536.                                     |
| Session-status `GET` after closing the first client's connection | `303` to `github.com`, with no `Range`. The redirect was not followed, so there was no independent offset readback. |
| `PATCH` on a new connection with `Content-Range: 65536-131071`   | `202`, `Range: 0-131071`, same session. This used the first `PATCH` acknowledgment, not the status `GET`.           |
| `DELETE` on the exact session                                    | `405` with `UNSUPPORTED`. Cancellation was not confirmed.                                                           |

GHCR acknowledged cumulative ranges across fresh TLS connections using the same bearer. That establishes short continuation after a known acknowledgment, not recovery after a lost or ambiguous `PATCH` response or with renewed credentials. No final `PUT`, manifest or tag request was sent. No blob was committed by the probe, and the lifetime of the incomplete session is unknown. The result does not establish large-chunk support, the scope of GHCR's ten-minute limit, or a way to publish the missing layer under the existing 600-second budget. No credentials, session URLs or identifiers were retained in the evidence.

### 2026-12-19 five-minute window lifetime probe

The short probe did not save the exact upload location, so its session could not be reused. At 09:19:58 UTC, GHCR acknowledged one new [ranged upload session](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#pushing-a-blob-in-chunks) in the same stock-base target. The probe sent eleven 64 KiB ranges of synthetic data, 720,896 bytes total. Each request used a fresh verified TLS connection with a ten-second cap. The same bearer and the latest validated location for that one session were used across all three windows. The client sent data roughly once a minute and did not poll status or retry. The run took 603.101 seconds including authentication and cancellation, within the 13-minute cap.

| Window         | Session age at acknowledgment | Sent `Content-Range` | GHCR acknowledgment      |
| -------------- | ----------------------------: | -------------------- | ------------------------ |
| 1, first chunk |                       0.477 s | `0-65535`            | `202`, `Range: 0-65535`  |
| 2, first chunk |                     301.448 s | `327680-393215`      | `202`, `Range: 0-393215` |
| 3, first chunk |                     602.437 s | `655360-720895`      | `202`, `Range: 0-720895` |

Every chunk received `202`, the exact cumulative range and the same session identity. The third-window request was sent at a session age of 602.000 seconds. Its acknowledgment advanced the known next offset from 655,360 to 720,896. This rules out an unconditional ten-minute cap on accepting further chunks for this session under the tested cadence. It does not resolve the scope of [GitHub's documented upload timeout](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#troubleshooting), show survival through a five-minute idle gap or the full planned transfer, or prove large-range support, renewed credentials, recovery after an ambiguous response or digest commit.

One [exact-session cancellation request](https://distribution.github.io/distribution/spec/api/#canceling-an-upload) returned `405 UNSUPPORTED`. Remote cleanup remains unconfirmed. The exact location and final acknowledged offset were retained in an owner-only local checkpoint outside the checkout, marked not for reuse. No credentials or upload location were included in the evidence. No final `PUT`, manifest or tag request was sent and no blob was committed. The Ready publication contract is unchanged.

### 2026-12-19 live range and exact-config commit

The limited grant covered the planned 4 MiB range check, exact small-blob
commit and the noncommitting lifetime check. Under the stock-base publication
lock, fresh source and producer admission matched the resident 43.1/generic
config ID, ordered DiffIDs and local tag. Both historical `push-unknown`
receipts were re-admitted and left intact. The authenticated registry reads
found both immutable tags absent, the 1,079-byte config and 6,074,506,817-byte
layer absent, and the other two encoded descriptors present with exact
HEAD digest and length. A same-filesystem private scratch sibling passed
the maintained admission for 6,091,284,033 bytes including metadata, with
116,839,157,760 bytes and 59,097,623 inodes observed free. This did not
reserve capacity or stage the layer.

The planned range probe stopped after one empty [upload initiation](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#pushing-a-blob-in-chunks)
returned HTTP 202. The client rejected the session location before sending
any data bytes. The earlier lifetime checkpoint confirmed that GHCR opens
on the plural `/blobs/uploads/` endpoint but returns a singular
`/blobs/upload/<id>` session path. The resumable journal and HTTPS transport
both had the plural-only assumption. They now share a validator for the
exact stock-base repository and accept both forms without relaxing origin,
opaque query or redirect checks. The regression failed for both commit
forms with the singular path before the fix. All 29 focused protocol tests
then passed, including rejection of other origins, other repositories and
path traversal. That session was never reused. No status or cancel request
ran for it, and remote cleanup is unknown. It sent no 4 MiB range.

In its separate session, the exact original config was absent by fresh HEAD.
GHCR acknowledged `0-538` and `539-1078` with HTTP 202 and the exact cumulative
offsets. One empty final `PUT` with the whole config digest returned HTTP 201.
Target HEAD returned HTTP 200 with the exact config digest and 1,079-byte
length. This proves the empty-body digest commit form on this target, not
late commit on a 45-minute session or manifest publication. No synthetic blob
was committed. Only exact-repository `pull` and `pull,push` bearers were
requested from GHCR over verified TLS; none were persisted.

Owner-only receipts are under `output/tmp/g19-qualification.bFGrzQ/` and
`output/tmp/g19-qualification-continuing.WZa2Xx/`. No bearer or session URL
appears in the sanitized receipts. Any separate private checkpoint is not
authority to continue or cancel a probe. The noncommitting lifetime lane
is separate from the exact-config session.

### 2026-12-19 45-minute exact-prefix lifetime probe

One separate session sent 46 consecutive 16,384-byte `PATCH` bodies from the
exact Go 1.24.10 gzip prefix of the admitted `stock-000.tar`. It sent 753,664
bytes total, below the 2 MiB limit. Each range used a fresh verified TLS
connection, had a request cap of 16 seconds, and required HTTP 202 with the
exact cumulative offset and unchanged session identity. The actual GHCR
session path was singular, as it was for the config commit.

| Session age at send | Age at acknowledgment | Exact cumulative `Range` |
| ------------------- | --------------------- | ------------------------ |
| 0.035 s             | 0.505 s               | `0-16383`                |
| 600.279 s           | 600.704 s             | `0-180223`               |
| 2,700.024 s         | 2,700.422 s           | `0-753663`               |

The lifetime lane took 2,700.950 seconds including scoped authentication and
local settlement, within the 46-minute limit. GHCR did not return credential
expiry metadata. Re-exchange at the clean 10-, 20-, 30- and 40-minute
boundaries returned the same bearer, and each subsequent append succeeded.
The original bearer stayed usable for the tested 45-minute cadence. This
does not establish continuation with a different bearer or after expiry.

The lifetime session was not committed, queried for status, cancelled or
reused; remote cleanup is unknown. The two live runs sent 754,743 total
body bytes, including the separate exact config commit. Neither wrote a
manifest, tag, bulk layer or application blob. The private receipt records
final local settlement and retains no credential or session URL. The
separate checkpoint is marked not for reuse.

### 2026-12-19 corrected 4 MiB range and timing

Under the existing small-check grant and publication lock, both immutable
tags again returned `404 MANIFEST_UNKNOWN`. The exact config, `stock-001.tar`
and `stock-share.tar` matched digest and length by HEAD; `stock-000.tar`
again returned 404. Source, resident image, daemon idleness and the two
historical receipts were re-admitted. Scratch admission on the private
probe directory observed 116,730,884,096 free bytes and 59,096,734 usable
inodes. This does not admit production scratch or reserve capacity.

The corrected client opened one new session and accepted its singular
location. One `PATCH` carried 4,194,304 bytes from the exact encoded layer
prefix, starting at source byte 1,048,576 so it did not reuse the bytes sent
by the lifetime test. GHCR returned `202`, exact cumulative `Range:
0-4194303`, and a validated location for the same session. The fresh TLS
request took 1.309523 seconds; the capped live probe settled locally in
4.913120 seconds. No final `PUT`, manifest or tag write, status probe or
cancel request ran. Remote cleanup remains unknown. The
[sanitized receipt](../../../../../output/tmp/g19-corrected-range.25qgqV/receipt.json)
records no credential or session location. No probe session may be reused.

The exact 6,074,506,817-byte layer needs 1,448 full ranges and a 1,154,625-byte
tail, then the empty digest commit. Reusing the observed request time for
all 1,449 requests, including the tail, gives 1,897.5 seconds for ranges
alone. The old 39.98 Mb/s continuous Docker connection implies 1,215.5
seconds of ideal payload time. That is a different transport and omits
serial TLS and acknowledgment overhead. The prior exact local encoding
replay took 133.953 seconds to a counter, without staging or verification.

The [bounded local measurements](../../../../../output/tmp/g19-corrected-range.25qgqV/timing-local.json)
read eight 8 MiB windows from the exact TAR, encoded them on the probe
filesystem, flushed each sample and ran the maintained spool verifier.
They also timed 32 cached range reads and 64 durable checkpoint writes.
The [sensitivity model](../../../../../output/tmp/g19-corrected-range.25qgqV/timing-model.json)
scales those samples to about 189 seconds for staging and verification,
and 29 seconds for local range reads and checkpoints. With an illustrative
45 seconds for other work and 273 seconds of modeled window waits, the
point result is 2,434 seconds. It misses the maximum qualifying time of
2,400 seconds by 34 seconds, leaving only 266 seconds against the 2,700-second
cap. With 10% slower ranges the model takes 2,624 seconds; with 20% slower
ranges it exceeds the cap. Neither the scaled local samples nor one
full-size live range bounds sustained transfer, full-sized staging or
finalization. No full dry replay ran.

The range gate is met; the timing gate is not. Before bulk, obtain evidence
for the exact bytes and maintained serial path within 2,400 seconds,
including staging, authentication, reconnects, checkpoints, readback and
settlement. Then obtain current exclusive bulk authority and re-admit the
actual consuming scratch and exact inputs. The separate lifetime receipt
shows the same bearer worked for the tested cadence; it does not prove
continuation with a different bearer if production needs renewal.

### 2026-12-19 admission after the two-hour cap revision

The [revised cap](../spec.md#ticket-19-bounded-resumable-upload-on-the-existing-link)
raises the local ceiling to 7,200 seconds; the unchanged 300-second margin
now puts qualifying exact-path timing at no more than 6,900 seconds. The
2,434-second point estimate above is below that threshold, but one timed
4 MiB request and bounded local samples cannot establish sustained GHCR
transfer, full staging or settlement timing. The old Docker rate cannot
substitute for measured or provider-supported timing of the serial route.

The exact 4 MiB acknowledgment and the separate exact-config commit still
prove the range size and empty digest commit form on this target. Neither
proves late-session commit. The longest live prefix test observed a
same-session acknowledgment at age 2,700.422 seconds. It saw no expiry
metadata, and the four exchanges returned the same bearer. These results
do not establish a 7,200-second session or bearer, or append with a different
bearer. [GitHub's public limits](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#troubleshooting)
still do not resolve the session or bearer lifetime.

No prior grant covers another probe. If provider evidence is unavailable,
the next live lifetime check needs separate authority for one exact-prefix,
no-commit session under the 2 MiB cap. Set a hard deadline that covers a
same-session acknowledgment at age 7,200 seconds and settlement. If the
production route needs a new bearer, establish its use at a clean reconnect.
This does not by itself meet the sustained timing gate. Do not create a
bulk grant from the older probe or point estimate.

### 2026-12-19 guarded production admission

The user superseded the advance-proof requirement above for one exact
43.1/generic attempt. Use the observed 45-minute session and bearer, the
acknowledged 4 MiB range and the verified empty digest commit form. Do not run
another lifetime check or a deliberate idle test. This approval does not
establish a two-hour GHCR lifetime, support for bearer renewal or sustained
goodput.

The retained 2,434-second point estimate leaves 4,766 seconds under the
7,200-second hard cap and 266 seconds under the observed 2,700-second
session and bearer floor. A 30-second request allowance still leaves
236 seconds against that observation. The model estimates staging,
authentication, serial ranges, checkpoints, window waits and registry
settlement. It does not establish authenticated Docker pull time, and
the final pull still has to succeed in the maintained path. Keep the
margin labeled as a projection rather than a bound on the run.

Before bulk, validate the actual scoped identity, consuming filesystem,
input, daemon idleness and both historical receipts. Under exclusive
authority, freshly reconcile both immutable tags and every exact descriptor.
Only the pinned `stock-000.tar` may be uploaded if absent. Stop on
credential expiry or unresolved offset; never reopen a failed session.

The live attempt stopped on one `PATCH` deadline after 2,696,937,472 bytes
had been acknowledged. That is a per-request failure under load, not
evidence of session or bearer expiry. The new offset was never established,
and the expected manifest and large committed blob were absent in the
[post-stop readback](../../../../../output/tmp/g19-production.NkexUg/post-stop-readback.json).
The [ticket's terminal record](../tickets/19-public-base-publication.md#2026-12-19-2158-utc)
keeps the evidence separate from the earlier timing estimate and from
unknown remote session cleanup.

### 2026-12-19 status redirect and offset recovery

**No supported read-only offset recovery was found for this session.**
The [sanitized settlement](../../../../../output/tmp/g19-production.NkexUg/settlement.json)
records 2,696,937,472 bytes acknowledged and one pending 4 MiB `PATCH`
through inclusive byte 2,701,131,775. The byte charge records the
attempted body, not bytes sent or accepted. The [retained status result](../tickets/19-public-base-publication.md#2026-12-19-2204-utc)
records one bodyless `GET` at 1,504.591 seconds on the original clock.
GHCR returned `303 See Other` to `github.com`, with no `Range` or auth
challenge. The client did not follow it. A fresh bearer passed an exact
config HEAD, proving repository read access, not authority to append to
that session. Neither the redirect nor the committed-content readback
proves session expiry, survival or cleanup.

[OCI Distribution v1.1.1](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md#pushing-a-blob-in-chunks)
uses a bodyless `GET` at the exact opaque upload location. An active
session returns `204 No Content`, its cumulative `Range`, and the next
upload `Location`. Under [RFC 9110 §15.4.4](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.4.4)
the `303` points to a different resource. It is not an upload acknowledgment
or a replacement session location. The [short probe](#2026-12-19-live-resume-probe)
got the same redirect on a session that then accepted a new chunk at a
known offset. The [Lajstrom maintainers' independent GHCR measurement](https://github.com/lajstrom/lajstrom/blob/809c96ca57101f36fe306c9c85bb1dd2fe02b0ac/docs/registries/ghcr.md#upload-sessions)
reported a web `404` after following their redirect and `405` on session
`HEAD`. Those are their observations, not reads of our session.
[GitHub's GHCR guide](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)
and [Packages REST reference](https://docs.github.com/en/rest/packages/packages)
document no alternative session-offset read. Digest HEAD and package
version lookups address committed content, not the partial upload.

Switching clients does not supply the missing read. [Regclient v0.12.0](https://github.com/regclient/regclient/blob/v0.12.0/scheme/reg/blob.go#L530-L606)
can use `Range` and `Location` on some `PATCH` errors; its
[status helper](https://github.com/regclient/regclient/blob/v0.12.0/scheme/reg/blob.go#L680-L698)
still requires `204`. An intentional `416` probe sends a write method and
OCI does not require offset headers on that error. Neither an empty or
overlapping `PATCH` nor an empty digest `PUT` is a read. The latter can
commit a blob. Moby's streamed layer and [mise's single-PATCH path](https://github.com/jdx/mise/pull/14017)
do not resume a saved session; the Lajstrom measurements saw a second
range-free `PATCH` replace the existing bytes.

Leave this attempt terminal. The [maintained reconciliation](../../../../../src/batocera_gow/host/ghcr_resume.py#L495-L516)
would need `Range: 0-2701131775` and a usable location for the same
session to advance to 2,701,131,776 without replay. A shorter range would
not prove the pending request; do not treat the last local acknowledgment
as the server's current offset. Even exact readback would not renew the
spent grant, reset the original clock or prove the bearer can append.
With separate approval, ask [GitHub Support](https://docs.github.com/en/support/contacting-github-support/creating-a-support-ticket)
for a documented read that returns durable range and a current same-session
location, and ask how that read behaves after token or session expiry.
Supply sanitized timestamps, statuses and request IDs if retained, not
credentials or upload URLs.

### Reduce uncertain writes on a future authorized attempt

First reconcile the exact tag, expected manifest digest and every exact
blob under the owner lock. Reuse a complete matching blob if one becomes
available. If it is still missing, keep the maintained Publisher's one
outstanding ranged `PATCH`, durable pending checkpoint, exact `202`
acknowledgment and no-retry/no-redirect transport. Settle locally and stop
on an unresolved response. Do not start a replacement session after that
stop or issue a commit as a probe.

The retained timeout does not distinguish connection setup, body transfer
and waiting for a final acknowledgment. Before changing the deadline, add
sanitized phase timing and byte counts to the maintained transport, where
available. Curl's [upload count](https://curl.se/libcurl/c/CURLINFO_SIZE_UPLOAD_T.html)
and [last-byte-sent timing](https://curl.se/libcurl/c/CURLINFO_POSTTRANSFER_TIME_T.html)
describe client activity, never registry acceptance. The [current exchange](../../../../../src/batocera_gow/host/ghcr_wire.py#L372-L420)
can also discard headers already received when curl times out. A narrow
improvement would preserve a complete, timely, authenticated final `202`
for a ranged `PATCH` if only draining the response body failed. Require
the exact cumulative range, a validated same-session location and a
settled client before checkpointing. Missing, partial or conflicting
headers still mean stop. There is no retained evidence that such headers
arrived in the failed request.

A smaller prequalified range caps the bytes at risk per ambiguous
request, not the chance of losing the session. At 2 MiB the cap halves,
but the exact blob needs 2,897 `PATCH` requests instead of 1,449, each
with its own acknowledgment and checkpoint. More round trips can make
the whole attempt less likely to finish. The [guarded entry point](../../../../../src/batocera_gow/host/stock_resume.py#L153-L178)
currently requires 4 MiB evidence. A different size needs separately
approved admission and timing evidence for that exact path, including any
server minimum and the original limits on per-request time, five-minute
windows, total time and bearer use. Keep the encoding, digest, manifest
and byte budget fixed. No new GHCR request ran for this research.

## Approvals before changes or effects

- **Probe scope.** Renew the ticket 19 live grant for the exact repository, selection and probe identity. Name permitted session creation, ranges, status reads, optional exact config commit and disposition of an incomplete session. A blob-only write is still a write. Authorize any support contact and any test that spans 600 seconds separately.
- **Publication contract.** Before production staging, explicitly revise the [parent publication constraints](../spec.md#reusable-stock-bases-and-additive-image-layers) and [ticket acceptance](../tickets/19-public-base-publication.md#acceptance-criteria). Keep the existing whole-push rule unless replaced by an approved stock-base-only policy with hard per-operation, total wall-clock and byte budgets, storage limits, no automatic retries, and defined settlement and recovery. Stage through the existing Publisher, with private resume state and durable exact-blob progress, not a second publishing owner. Preserve both historical `push-unknown` receipts. Do not put credentials or upload URLs in shareable evidence.
- **Identity and release scope.** Explicitly approve any change to the admitted encoding/manifest route or, separately, a new repartitioned stock-base build. Recheck source/image admission and immutable collisions at each effect boundary. Bind 43.1 before considering 44/v3. Public package visibility and an authorized anonymous exact-digest pull of each selected base remain separate acceptance steps. No candidate package, application publication, alias movement or deployment.

## 2026-12-20 exact 44/v3 timing and bearer admission

Under the publication lock, a pull-scoped reconciliation returned `404`
for both the immutable tag and the expected 758-byte schema 2 manifest
`sha256:ce7fe1d59464408be37d814dbe4a802a22db3a9a25259a5245cf510164a24459`.
Each exact config and layer HEAD also returned `404`, so there was no
target reuse. Resident Docker inspection matched the original config ID,
all supplied config fields and the three ordered DiffIDs. That was local
inspection, not a digest-pinned registry pull.

The table divides each encoded length into 4 MiB ranges, then applies
the [earlier exact range point](#2026-12-19-corrected-4-mib-range-and-timing)
of approximately 1.310 seconds per range, including tails at the same rate.
The last two columns include one full empty commit slot per blob but omit
staging, window waits, authentication, checkpoints and readback.

| Blob          | Encoded bytes | Ranges | Ranges + one 240 s slot | Left under 2,700 s |
| ------------- | ------------: | -----: | ----------------------: | -----------------: |
| Config        |         1,077 |      1 |                   241 s |            2,459 s |
| `stock-000`   | 6,010,622,153 |  1,434 |                 2,118 s |              582 s |
| `stock-001`   | 3,356,118,653 |    801 |                 1,289 s |            1,411 s |
| `stock-share` |           340 |      1 |                   241 s |            2,459 s |

One bearer cannot be admitted on the observed evidence: the 2,237 serial
ranges project to 2,929 seconds **before** staging, commit slots or reads.
The 7,200-second client deadline does not provide a longer bearer.

The largest individual blob is not the limiting factor at this point
estimate. It leaves about 582 seconds for per-bearer overhead after a full
commit slot. The slightly larger 43.1 layer also completed the approved
live route, including authenticated pull, in
[2,320 seconds](../tickets/19-public-base-publication.md#2026-12-20-0533-utc).
That is supporting evidence for a per-blob plan, not a sustained-rate
bound or a guarantee that the 44/v3 window schedule and staging will fit.

The [45-minute probe](#2026-12-19-45-minute-exact-prefix-lifetime-probe)
observed use at 2,700.422 seconds, no expiry or issue time, and the same
bearer across several exchanges. That is neither a published GHCR TTL nor
evidence that another exchange starts a fresh lifetime. The
[GHCR guide](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#authenticating-to-the-container-registry)
describes upstream credentials, not the lifetime of the exchanged bearer.
The [Distribution token format](https://distribution.github.io/distribution/spec/auth/token/#token-response-fields)
defines optional expiry and issue-time fields but does not establish a
45-minute TTL or independent issuance for this service.

At 08:37 UTC an authentication-only check under the owner lock made
two immediate exchanges for the maintained exact `pull,push` scope. Both
returned `200`, neither supplied `issued_at` or `expires_in`, and the
second returned the same opaque bearer. Each authorized a `200` HEAD
with the expected digest and 1,079-byte length for the already committed
43.1 config in the same repository. This establishes current read access,
not independent issuance, a fresh lifetime, or a write capability test.
No token, fingerprint or upload location was recorded. No deliberate
wait, credential mutation, session request or registry write ran.

A possible next admission requires separate approval, not a retry.
Obtain provider evidence or a separately scoped authentication-only check
that establishes a fresh usable lifetime for each distinct bearer on the
exact repository. An identical opaque token, or a successful HEAD with
no newly established lifetime, must not reset the clock. Project the
whole exact route on the original 7,200-second clock, including spool
work, settlement and margin, and separately project each blob's work
inside that bearer's proven validity. Exchange credentials only after a
whole-blob commit and its exact HEAD are durably recorded, with no open
or uncertain upload session, and before opening the next missing blob.
Stage the next exact spool before acquiring that next bearer where safe,
but account for staging in the original clock. Do not change bearer inside
a session, replay, or relax the immutable tag/readback gates. No live
upload is admitted on the authentication evidence above.
