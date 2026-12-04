# Research: Testing workflow intake

## Question

Why do the two stock EmulationStation catalog fixtures exist, and does verifying the official input image checksum replace their tests or the packaging checks? What evidence supports the concern that diagnostic rebuilds and the coverage floor create unnecessary work?

## Context

[Owning exploration](../explore.md). The user redirects the discussion from a debug switch to improving test/integration development. They want existing launch methods retained, fewer one-off tests and images, and removal of tests that add no useful assurance. The subsequent coverage-policy decision accepts removing the 80% floor while retaining optional reports and behavior-based regressions. No implementation or running-worker gate change is authorized by this research.

## Method

Read the two named XML fixtures, their test consumers, the catalog loader, project configuration, testing guide, Python standard, current application state and historical recorder records. No tests, builds, benchmarks or live operations ran. This is a bounded intake investigation, not a full test-suite audit or reconstruction of author intent.

## Evidence

- [`test_emulator_media.py:34-149`](../../../../../tests/integration/local/test_emulator_media.py) supplies the v43.1 fixture to an isolated subprocess that exercises project media selection/reproduction against temporary libraries. It checks absent/unsupported media, selected private identity and no false claim that selected bytes prove a working emulator.
- [`test_media_catalog.py:23-111`](../../../../../tests/integration/local/test_media_catalog.py) loads real release catalogs, checks declared mappings and count totals, refuses cross-release input, and reconciles the v43.1 XML with two retained JSON research inventories.
- [`media_catalog.py:248-338`](../../../../../src/batocera_gow/runtime/media_catalog.py) parses systems, paths, extensions, commands and emulator/core mappings. It rejects duplicate system IDs and totals differing from the selected `StockContract`; `reconcile_inventory` requires exact research ID/extension/backend equality. Totals are not a cryptographic identity check.
- [`pyproject.toml:48-59,105-118`](../../../../../pyproject.toml) enables coverage by default in pytest and declares `minimum = 80`. [Python standards](../../../../standards/python.md#application-coverage) require an independent application-line floor and measurement validation.
- [Testing guide](../../../../../tests/README.md#stock-catalog-and-local-selection) documents the stock catalog's provenance, declaration counts and research reconciliation. [Runtime staging](../../../../standards/repo-layout.md#final-batocera-image) does not stage `tests/assets/media/` as product runtime assets.
- [Build flow](../../../../../README.md#local-image-build) distinguishes official compressed-input verification from complete stock extraction, assembly, additive packaging and saved-image preservation checks.
- [Historical recorder exploration](../../../../completed/specs/repository-modernization/explore.md) required removal of a temporary recorder and a later normal-image build. [Upgrade ticket10](../../../../completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md) also contains rebuilds for real integration corrections. These are different reasons for rebuilding.

## Findings

The XML fixtures are test inputs for project code that consumes Batocera catalogs, not simply an attempt to test whether upstream's XML is correct. A checksum of an official download cannot test that the project selects the correct media, parses the correct command or preserves private selection records.

Some inspected assertions instead pin release-wide totals or synchronize multiple retained research snapshots. Their ongoing value needs review separately from the behavior-focused selection tests. A smaller representative XML fixture could cover parser behavior, while an actual-image integration check could exercise the shipped catalog. That is a proposal, not a proved drop-in replacement for every consumer.

Input identity, packaging preservation and runtime behavior answer distinct questions. A verified official compressed input can still be extracted or repackaged incorrectly. Removing repeated or redundant checks may be reasonable, but an input checksum alone cannot establish that the additive output preserved stock files or works under Wolf.

The numeric coverage requirement is real. Inspection does not establish that these fixtures or particular tests were introduced just to reach it. Percentage attainment is not evidence of test usefulness. Removing the floor can be considered independently of retaining useful regressions or optional coverage reporting.

The historical temporary recorder caused separate diagnostic and recorder-free qualification builds by design. That supports reviewing the observation workflow. Other documented rebuilds contain real source fixes; this intake does not classify all one-off builds as instrumentation-only.

## Dead ends / failures

No runtime experiment failed because none ran. Do not infer author motivation from the coverage setting or treat counts as proof of exact catalog bytes. Do not replace output-preservation verification with input verification without explicitly changing the preservation contract.

## Reusable artifacts

The existing media-selection subprocess tests and release-specific XML fixtures demonstrate current consumption. No new executable helper or experimental image was created.

## Decision impact

Debug mode is a possible observation mechanism, not the chosen solution to the user's workflow concern. Review test value and instrumentation/image boundaries first. Candidate direction: reusable external test drivers and collectors for development, ordinary-image validation after actual product changes, behavior-focused tests, and no mandatory percentage target. Final installed-image proof remains distinct from development experiments with changed or overlaid helpers.

## Follow-up questions

- Resolved in exploration: remove the mandatory numerical coverage floor, retain optional reports and useful behavior-based regression requirements. Tooling is unchanged.
- Which observations can move outside the packaged runtime without losing the actual process/environment/privilege behavior under test?
- Which catalog count/research-snapshot checks and other assertions catch a plausible project bug, versus merely synchronizing duplicated facts?
- Where are packaging/preservation checks repeated unnecessarily, and what single authoritative build boundary could retain the required guarantee?
