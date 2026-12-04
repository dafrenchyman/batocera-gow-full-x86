# Research: release source access and delivery limits

Privacy note: `PROJECT_OWNER` in project URLs is a redacted personal account namespace, not a real replacement account. Source revisions and publication outcomes are unchanged.

## Question

Can the qualified v44 image be published without changing its bytes, while meeting the existing source-distribution and delivery-verification requirements?

## Context

[Ticket11](../tickets/11-v44-promotion.md) owns first v44 publication. Both final images are machine-qualified and operator-accepted; exact f580 is now published under the separate bounded grant. This record preserves the source-access investigation, corrected findings and accepted delivery-verification deferral. Runtime qualification alone did not establish the redistribution prerequisite.

## Method

The publication worker inspected retained exact-image legal/source comparisons, official source and license documents, the current registry and protected Wolf selection. The coordinator independently read actual delivery guards, the saved legacy-receipt inventory, available historical official license PDF and current compilation documentation. That initial investigation ran no publication, build, source-archive collection or deployment. Later source-guide and image publications are separately authorized and recorded below.

## Evidence

- [`remote.py::publication`](../../../../../src/batocera_gow/host/remote.py) requires committed-only publication evidence. [`operations.py::_publication_request`](../../../../../src/batocera_gow/host/remote_payload/operations.py) preserves the same boundary. [`validate_receipt`](../../../../../src/batocera_gow/host/remote_payload/publication.py) rejects obsolete fields and worktree provenance when committed-only is requested.
- Final f580 declares worktree provenance. The protected original43.1 receipt predates the modern schema, as established in [release-tag research](release-tags.md#implementation-checkpoint25-explicit-policy-and-historical-metadata). Neither may be relabeled or converted to fabricate preparation success.
- The worker's existing installed-byte evidence verifies project source, native-library source/build instructions, required license texts and sixteen public headers in exact f580. That covers the new library's supplied materials, not every stock binary's corresponding source.
- [GPLv2 section3](https://github.com/labwc/labwc/blob/0.20.2/LICENSE) and [GPLv3 section6](https://www.gnu.org/licenses/gpl-3.0.html#section6) define applicable binary/source conveyance routes. The worker identifies shipped LabWC/kernel and added Nix util-linux as concrete source-access inputs, not a demand to audit unrelated Wolf or host development dependencies.
- The [official historical license page, revision1655807521](https://www.wiki.batocera.org/license?do=export_pdf&rev=1655807521), explicitly says all Batocera project source is available in its GitHub repositories and any version can be downloaded and rebuilt. It also identifies mixed third-party licenses. This is useful upstream source-availability guidance, not an image-specific source manifest or a qualifying written offer by itself. Its actual revision is2022-06-21; the PDF render date does not make that content current.
- The [official compilation guide](https://wiki.batocera.org/compile_batocera.linux?do=export_pdf), revision2026-04-03, identifies the Batocera repository, required Buildroot submodule and source-download target. It estimates source downloads of up to120GB for older x86_64 Batocera41. That is not a measured v44 requirement or permission to download/build that volume on this host.
- The [official44 README](https://raw.githubusercontent.com/batocera-linux/batocera.linux/44/README.md) identifies package recipes, platform configurations, build scripts and Buildroot. This supplies a source starting point; the official input's exact upstream build revision remains unknown.

## Findings

Runtime/client acceptance is complete. Further investigation resolves concrete public source access for the added Nix closure:31 runtime paths,24 package derivations,22 source trees and40 patches. All26 source/patch HEADs and73 pinned recipe/patch/build-script GETs succeed; directly fetched files match local inputs. The project's already-public [bridge definition](https://raw.githubusercontent.com/PROJECT_OWNER/batocera-gow-full-x86/main/build-assets/bridge.nix) uses the same nixpkgs pin. No unavailable Nix source URL is found. Recipient-facing directions and actual configuration are now in the public source guide; a blanket source archive or rebuild is not inherently required.

Stock has the official public release-source/rebuild route. The [recorded release source](https://github.com/batocera-linux/batocera.linux/tree/1d988bbdedc1d99609891b666badcd5bf18c6e64) contains board configuration, patches and build scripts; its [Git tree](https://api.github.com/repos/batocera-linux/batocera.linux/git/trees/42c70263cae2978b0932bd92d191b04388adc453) pins Buildroot5054e58c3592fc8147335bd3f48a52cba5ebd9f4. The submodule URL is `https://github.com/batocera-linux/buildroot.git`. The actual Makefile defines `<target>-source` and the board inventory includes `batocera-zen3.board`, establishing the source-download route without running it. The current `batocera-44` tag points to a3638a9, whose [one-commit difference](https://github.com/batocera-linux/batocera.linux/compare/1d988bbdedc1d99609891b666badcd5bf18c6e64...a3638a92778e8c4a7d2e69fc329ca77e6c901e90) changes only an Odin/Qualcomm initialization script. Neither source commit is relabeled as the official binary's proven build revision.

Correction: the earlier publication hold did not demonstrate missing upstream source or a need to contact Batocera. It identified missing release-facing source directions. An exact Git commit proof, new upstream source manifest, written offer or bit-identical rebuild is not automatically required merely because the binary's upstream revision is unknown. Use the available official source route and preserve that accepted provenance limit; investigate any concrete missing source or incompatible version rather than requiring speculative new assurances.

The user approves the preparation-verification deferral as Ready. Genuine modern44 receipt validation and immutable registry/config recovery checks replace positive automated preparation for these two incompatible publications. Actual committed-only/schema refusals remain refusals.

## Dead ends / failures

The worker's primary wiki license endpoints failed with503. A distinct historical PDF URL succeeds for the coordinator; the current PDF on the `www` host still returns503. Do not substitute the historical text or a search snippet for a verified current source offer. The worker's original failed/unsupported consumer findings remain intact. No legacy receipt converter, provenance relabel, guard bypass or source rebuild is authorized.

## Reusable artifacts

Actual publication succeeded with a genuine modern44 receipt. Independent anonymous registry-manifest/config recovery confirmed published44 and unchanged original43 recovery, while committed-only preparation still refused the worktree candidate. These observations are time-bound, not reusable authorization for further publication.

## Decision impact

The authorized documentation-only publication is complete. Public commit [aef041e5959cfc6cabd5f4f3d0e5b289e28956fa](https://github.com/PROJECT_OWNER/batocera-gow-full-x86/commit/aef041e5959cfc6cabd5f4f3d0e5b289e28956fa) adds only [SOURCE.md](https://github.com/PROJECT_OWNER/batocera-gow-full-x86/blob/aef041e5959cfc6cabd5f4f3d0e5b289e28956fa/SOURCE.md) atop public main96626b5. The coordinator's independent anonymous HTTPS check verifies that parent/file list, exact40,614-byte equality with the local guide and f580/build2e989 identity. The separate checkout prevents publishing local implementation/planning history. No additional Git publication is authorized. The sole maintained Publisher subsequently publishes exact f580: immutable build2e989 and all three eligible aliases resolve to `sha256:b570c88d3caf2723414d42f7d927d4c00ab5fbbf7e2e476373b04d531c8d30a4`; original43/unrelated references remain unchanged. Actual manifests/configurations and genuine success receipt establish success; the Publisher's numeric exit remains unobserved after wrapper retirement. No build, native replay, deployment or restart occurs.

## Follow-up questions

Public source directions and actual publication/recovery verification are complete. Remaining ticket11 work is integrated documentation, final hooks and review, followed by independent whole-spec acceptance. Preserve strict preparation refusals, original failed records, the specifically classified network-label ordering difference and source-provenance limits. Do not add a source-hosting framework, bulk source download or another qualification cycle. A concrete new source-access failure would remain specific evidence, not a universal licensing allegation.
