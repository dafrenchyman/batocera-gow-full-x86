# Completion: repeatable Batocera integration testing and optional diagnostics

State: Complete  
Source before completion: `docs/active/specs/optional-image-debug/` (historical)  
Delivered location: `docs/completed/specs/optional-image-debug/`  
Parent: none

## Delivered behavior

The [specification](spec.md) delivers one maintained runner for individual, grouped and complete integration selection. It uses the ordinary image startup for frontend and emulator cases, explicit lower-level adapters for system cases, and compatible read-only development snapshots over local or SSH transport. Mandatory evidence and owned cleanup are independent of optional startup-selected project logging. The runner preserves original failures and can validate complete, compatible saved packaged cases without rerunning them.

Ordinary builds reuse verified stock bases and preserve stock userspace and SHARE independently of the added layers. The two verified bases are public build inputs in a separate GHCR package. Private diagnostic retention and guarded cleanup preserve active resources and required recovery evidence. Behavior tests no longer require coverage measurement; both stock catalogs remain real selection inputs.

## Verification

- **Packaged runtime.** The maintained `batocera-gow-native report --from-run … --require all` operation exited 0 for [43.1/generic build `4460bedb242f4c3b926db5370f4d5dcc`](tickets/13-duckstation-provider.md#2026-12-15-1748-utc) and [44/v3 build `a68fb9dc839e4e12b4e619fbf79b365f`](tickets/13-duckstation-provider.md#2026-12-21-0630-utc). The retained receipts match the current manifest's ordered IDs and applicability. 43.1 passed 83/83 applicable cases with 22 inapplicable and seven accepted visual reviews. v44 passed 105/105 with 12 accepted visual reviews. Both had complete evidence, cleanup and runtime acceptance. The v44 Canary result uses the operator's title-specific Sign In judgment and original raw and mapped Start edges; the captures alone do not isolate Start. The earlier refusal remains unchanged.
- **Development and packaging.** [Debug-off/on smoke](tickets/03-project-debug.md), [cold delivery and exact resident reuse](tickets/04-image-preparation.md), [local and SSH snapshot runs and recovery](tickets/06-development-snapshots.md), and [verified bases and additive layer reuse](tickets/08-additive-image-layers.md) establish their separate boundaries. The installed matrices cover the shipped system and session inventory. [Saved review](tickets/16-saved-case-review.md), [retention](tickets/17-diagnostic-retention.md) and [guarded cleanup](tickets/18-manual-cleanup.md) retain their focused producer and consumer evidence.
- **Public stock bases.** Both [maintained `--verify-public` runs](tickets/19-public-base-publication.md#2026-12-21-0125-utc) exited 0. Independent package metadata reported Public. The anonymous digest-pinned pulls matched the original base configurations and three ordered layers without application aliases. Both base receipts also matched the original local and authenticated manifest records. The daemon already held the images, so this was not a cold blob transfer.
- **Local checks.** The final implementation gate, `uv run --frozen --no-sync pre-commit run --all-files`, passed all nine hooks after the operator staged the reviewed baseline. Explicit checks covered maintained additions omitted by that command: Ruff lint and format on 126 Python files, pinned Prettier on 53 inputs, and Detect Secrets on 185 files. The separate read-only scan of 724 tracked paths excluded only the baseline itself. The final affected regression selection passed 67 tests; the [tickets](tickets/) retain the earlier focused checks by contract. No new whole local suite was run at completion.

## Deviations and limits

The [approved stock-base-only revision](explore.md#ticket-19-accepted-stock-base-only-closeout-scope) kept GHCR's provider-side ten-minute interval unknown and moved live application publication out of scope. Observed client deadlines and successful uploads do not establish provider timing. Neither the runtime matrices nor the saved visual reviews replace separately owned exact-image qualification, physical Moonlight acceptance or release authorization. This completion did not rebuild images, rerun Wolf, publish, deploy or change the Git index.

## Current documentation

[Application state](../../../current/app.md) distinguishes the delivered debug and packaging behavior from older publication and operator records. [Tooling](../../../current/tooling.md) describes the maintained runner, saved validation and explicit-addition checks. The [operator README](../../../../README.md), [testing guide](../../../../tests/README.md) and [source directions](../../../../SOURCE.md#stock-base-recipients-and-operators) link to the delivered evidence and its limits.
