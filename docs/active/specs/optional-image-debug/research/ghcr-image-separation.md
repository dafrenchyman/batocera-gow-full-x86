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
