# 02: Simplify catalog tests without removing real stock inputs

**Status:** In progress

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Retain both full `tests/assets/media/stock-es_systems-v43.1.cfg` and `stock-es_systems-v44.cfg` for actual host consumers. Simplify redundant total assertions and research-JSON synchronization; remove `reconcile_inventory` and reconciliation-only helpers if no maintained consumer remains.

Use small representative inputs at appropriate XML/record-level seams for parsing and media rules. Do not make a small fixture pass by bypassing or weakening selected-stock admission. Keep compact per-release command/backend/format compatibility and installed-overlay protection. Preserve historical licensing and source research.

Required inputs are `runtime/media_catalog.py`, `stock_contract.py`, host preparation/media/report consumers and existing catalog/media tests. [The test audit](../research/behavior-based-test-audit.md) identifies actual consumers and useful failure contracts. No prerequisite ticket is required; coordinate shared catalog files with system-check work.

Owner: CatalogSimplification worker, coordinated by the implement-spec session. Authorized for local catalog parser/media tests and obsolete reconciliation removal. Inputs inspected: both retained catalogs, media_catalog.py and the test audit. Own media_catalog.py and its catalog/media-only tests; preserve strict selected-stock admission and full XML inputs. Shared tests/README.md belongs to CoverageCutover until explicitly released; complete source work first and obtain the documentation handoff before editing it. Coordinator owns batch all-files verification. Resume with actual symbol references and compact parser/consumer contracts. No image, remote, registry or Git effects are authorized.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Both full catalogs remain usable by actual host selection/preparation/reporting, including a real isolated EmulatorProbe selection subprocess.
- [ ] Small fixtures distinguish malformed/duplicate/missing XML fields, emulator/core shapes, non-ROM directories and both launcher forms without pretending to authenticate stock bytes.
- [ ] Redundant release-total literals and research-copy agreement no longer gate ordinary application acceptance; dead reconciliation code is removed where unused.
- [ ] Exact private replay, no-reroll, companion-file/read-only/privacy and meaningful Xenia stock-subtree protection remain covered.
- [ ] Focused parser/media and real-catalog consumer tests pass; fixture and test operations documentation explain the retained inputs and supported seams.

## Blocked by

None.

## Progress
