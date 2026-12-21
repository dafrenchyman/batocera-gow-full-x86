# Research: GHCR separation for stock bases and application images

## Question

How can stock bases be published separately from ordinary Batocera/GoW application images while supporting reusable-layer delivery?

## Context

[Owning exploration](../explore.md). The user accepts separate GHCR stock-base and final application packages, but subsequently rejects the proposed third candidate package and registry round trip before Wolf testing. Pre-publication development/code and complete-image delivery remain direct to Wolf. This records publishing design, not permission to use credentials, push packages, move tags or deploy.

## Method

Read GitHub's primary Container registry documentation and existing project publication policy. No registry queries, credentials, image pushes/pulls or packaging experiments ran.

## Evidence

- GitHub's [Container registry documentation](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry) distinguishes image/package names under `ghcr.io/NAMESPACE/IMAGE_NAME` from version tags, supports independent package permissions, anonymous public pulls and exact digest pulls. New packages default private. Repository association can be supplied using `org.opencontainers.image.source`.
- The same documentation states a10GB per-layer limit and a10minute upload timeout. Layer layout/compression and actual publishing must be checked against these limits; this is not proof that the current whole-root export fits every GHCR condition.
- [`publication-policy.json`](../../../../../build-assets/publication-policy.json) defines43.1/generic and44/v3 release/default variants. [Existing operations](../../../../../README.md) keep final applications under `ghcr.io/dafrenchyman/batocera-gow-full-x86`, with immutable references and separately governed moving aliases.
- Docker's [image-layer documentation](https://docs.docker.com/learn/content/how-image-layers-and-the-build-cache-work/) explains shared unchanged layers and pulling only missing layers. The current packager still exports one assembled root; registry selection alone does not implement layered builds.

## Findings

Use a different GHCR package/image name for stock bases, not merely `base-*` tags in the normal application package and not a GitHub Release. One proposed package is `ghcr.io/dafrenchyman/batocera-gow-stock-base`, with selection-specific versions for43.1/generic and44/v3. This name is a proposal, not a discovered existing package.

Pin the exact base manifest digest for derived builds. Human-readable selection tags may locate a base but must not silently change which base a recorded build used. Associate both packages with the same source repository while keeping package roles, permissions and alias policies separate. Stock bases are build inputs, not production Wolf application entries.

Development-code snapshots travel directly through SSH and do not require registry publication. The user also selects direct delivery for complete images awaiting native validation, followed by publication of the same qualified image without rebuilding. Do not create a candidate GHCR package, require a registry round trip or move production aliases before qualification. Exact maintained complete-image transfer mechanics remain open; direct delivery is not inherently layer-incremental, and no speed comparison was measured.

## Dead ends / failures

No experiment ran. Do not claim a base package already exists, assume visibility from the source repository or silently publish private/unqualified images. Do not treat GHCR layer reuse as permission to bypass stock preservation or final installed-image checks.

Rejected proposal: a third GHCR candidate package. The user sees no value in uploading an image to GHCR merely to download it to Wolf for testing, and clarifies that the objection is to storing candidates on GHCR, not to running complete images on Wolf.

## Reusable artifacts

Reuse existing publication/authentication, temporary credential handling, source labels, image identity and release eligibility rather than a second shell publisher. Distinguish stock-base and qualified application publication from direct development/complete-image test delivery. Extend maintained Wolf preparation rather than recreating private archive/upload/load scripts per ticket.

## Decision impact

Accepted: public verified stock bases and qualified final applications have separate GHCR packages; pre-publication tests use direct Wolf delivery with no candidate package or required registry round trip. Public visibility remains subject to existing redistribution/publication checks and explicit publication authorization, excluding operator-supplied media/BIOS, credentials and personal userdata. Exact package naming and transfer mechanics are technical specification work. Preserve current final application identities/aliases and publish the same image that passed final installed-image validation without rebuilding.

## Follow-up questions

- Which maintained direct image-transfer mechanism should final pre-publication validation use, preserving the exact tested image for subsequent publication without a mandatory registry round trip?
- Resolved: published verified stock bases are public for anonymous reuse, subject to existing redistribution/publication checks. Source association does not itself establish package visibility, so publication tooling must apply/verify this policy explicitly.
- What immutable base naming, dependency-layer boundaries and layer-size checks satisfy reproducibility and GHCR limits without rebuilding stock for each project change?

## Publication preflight implementation findings

The primary [Container registry limits](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#troubleshooting)
remain10GB per layer and ten minutes per upload. GitHub does not specify whether
GB is decimal, whether size means compressed or uncompressed bytes, or whether
the timeout is per request, layer or complete push. The implementation uses the
existing conservative9,000,000,000-byte physical stock-layer cap and bounds a
whole push to600seconds. Passing local size admission does not establish that
a live upload will complete in time.

GitHub's [package metadata endpoint](https://docs.github.com/en/rest/packages/packages#get-a-package-for-a-user)
reports top-level package `visibility` independently from repository association.
Its documented endpoint inventory has no visibility-update operation. The
supported [personal-package UI procedure](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility#configuring-visibility-of-packages-for-your-personal-account)
changes a package to Public, irreversibly. Linking a public source repository
does not make its package public. Authenticated metadata observation and an
isolated anonymous exact-digest pull are separate proof stages.

The existing Publisher now owns the separate immutable stock-base route.
An uploaded version remains `awaiting-public-verification` until those stages
pass. Read-only preflight validates genuine stock-only records and reports
unavailable original project-producer revision fields without inventing an
application-provenance requirement. Modern producer fields, when present,
must agree with image labels. Existing application worktree, legacy and
committed-only preparation boundaries remain unchanged.

This documentation/API investigation used public primary sources only.
It did not probe GHCR, inspect credentials, publish an image, alter visibility
or pull registry content. [Ticket 19](../tickets/19-public-base-publication.md#2026-12-21-0125-utc)
records the subsequent authorized live visibility and anonymous pull proof.

## Local upload cancellation

On Linux, a [child subreaper](https://man7.org/linux/man-pages/man2/PR_SET_CHILD_SUBREAPER.2const.html)
adopts orphaned descendants regardless of process group, but adoption does not
grant [signal permission](https://man7.org/linux/man-pages/man2/kill.2.html).
The [maintained supervisor](../../../../../src/batocera_gow/host/qualification_process.py)
can instead start at the client's privilege through the existing noninteractive
sudo authority. A local no-TTY probe observed that the current sudo policy passes
a bidirectional Unix socket on fd 0. The supervisor checks that channel before
launching the client, replaces the client's stdin with `/dev/null`, and requires
owned-child reaping before reporting settlement. It does not require sudo to relay
a signal or preserve extra descriptors. A Docker-only privilege grant or sudo
configuration that replaces stdin does not support this route. Neither blanket
sudo permission nor a different Docker endpoint was added.

The [Docker CLI](https://github.com/docker/cli/blob/v27.5.1/cli/command/image/push.go)
streams the `ImagePush` API response, while
[Moby's image route](https://github.com/moby/moby/blob/v27.5.1/api/server/router/image/image_routes.go)
calls `PushImage` on the server. The client can exit after a remote write.
Settlement evidence covers only the client and its descendants, not whether
the daemon has finished or whether blobs or a manifest were committed. The
publisher leaves an attempted push `push-unknown` on timeout or interruption.
