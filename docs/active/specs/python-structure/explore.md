# Explore: Python structure

Parent epic: None

## Current Direction

The user wants the Python codebase reorganized into understandable feature subpackages and large modules split into cohesive responsibilities. Crowded directories and very long files make the current code hard to follow. Existing standards already prescribe feature subpackages and module-size review; adding another statement of those rules does not resolve the source structure.

Accepted requirements:

- Organize related files into meaningful subfolders rather than leaving features spread across crowded sibling lists.
- Split oversized Python modules into understandable parts with clear responsibilities.
- Apply the existing Python and repository-layout standards to the resulting structure.

Accepted scope: strictly behavior-preserving restructuring of maintained application code and its tests. The code must function exactly the same after cleanup. Change organization, responsibility boundaries and internal dependencies, not runtime behavior or operator interfaces. Starting with the native execution and diagnostic cluster is a proposed work order, not a restriction of the overall scope. Exact package names and extraction boundaries require dependency analysis before implementation.

### Inventory and existing boundaries

A read-only inventory of physical lines in maintained `.py` files found:

| Tree     | Python files | At least 500 lines | Over 1,000 lines |
| -------- | -----------: | -----------------: | ---------------: |
| `src/`   |          154 |                 61 |               33 |
| `tests/` |          343 |                 72 |               38 |

These counts include comments and blank lines, not just executable statements. They identify review targets, not proof that every large module has the same defect.

Largest observed modules:

- `src/batocera_gow/host/native_integration.py`: 8,721 lines.
- `src/batocera_gow/host/native_remote.py`: 7,784 lines.
- `src/batocera_gow/runtime/diagnostics/emulator_probe.py`: 7,592 lines.
- `src/batocera_gow/runtime/native_diagnostics.py`: 3,821 lines.
- `tests/integration/local/test_native_integration.py`: 12,395 lines.

Crowded directories by direct Python file count include `host/` with 62, `runtime/` with 60, and `tests/integration/local/` with 129. Existing fixture subdirectories demonstrate that grouping is already possible, but a folder move alone will not fix oversized modules.

The inspected native coordinator imports audio health, development mounts, result reduction, retention, media qualification, artifacts, delivery, freshness, case matrices and remote execution. Its opening comment also documents an import-cycle accommodation. This is a priority for dependency analysis, not evidence that every imported capability should be reimplemented or extracted again.

The remote native module is explicitly ephemeral and stdlib-only. The emulator probe combines imports for emulator lifecycle, input transport, logs, media selection, frontend observation and keyboard observation. Existing owners for these contracts should be reused. The native integration test imports coordinator, transport, remote operations, runtime diagnostics and emulator probes, so test decomposition must follow the public contracts being exercised rather than arbitrary line ranges.

[`repo-layout.md`](../../../standards/repo-layout.md#installed-application) already requires feature subpackages, with `host/native/` as its example. It also owns host/builder/runtime separation, checked remote payload placement and runtime staging. [`python.md`](../../../standards/python.md#modules-and-packages) requires responsibility review at 500 lines and justification above 1,000 lines, without arbitrary numbered-file or mixin splits.

`pyproject.toml` declares six CLI entry points, installed package discovery, importlib-mode pytest collection, Ruff and type-check targets. Moves must update actual consumers, resource paths and entry points together, not add compatibility re-exports. Default pytest selection remains local-safe.

The completed [repository-modernization exploration](../../../completed/specs/repository-modernization/explore.md) previously required behavior-preserving maintainability review and a coordinated installed-package cutover. Reuse that installed layout and boundary model. Its historical delivery is not evidence that today's expanded modules satisfy the current standards.

## Decisions

### Organization follows responsibility

The requested outcome is navigable code and sensible subfolders. Existing standards remain authoritative. No new hard line-count limit or generic `utils` package has been requested.

### Preserve behavior

The user explicitly requires identical functionality after cleanup. Preserve CLI commands and options, outputs, report and protocol formats, errors, execution ordering, deadlines, resource ownership and cleanup semantics. Internal module paths may change as part of the requested reorganization; migrate their consumers together. Preserve externally invoked entry points and packaging behavior.

Do not combine this effort with feature additions, unrelated bug fixes or behavior redesign. If analysis reveals a defect, record it separately rather than silently changing behavior during extraction. Existing behavioral assertions remain the preservation contract; moving tests must not weaken them.

## Options Considered

- Selected: behavior-preserving refactoring with feature packages, cohesive module extractions, migrated callers and matching test organization. This isolates structural risks from feature changes.
- Rejected for this effort: combine structural work with behavior redesign. The user requires identical functionality.
- Not recommended: bulk folder moves or arbitrary equal-sized files. Neither establishes coherent ownership or removes dependency cycles.

## Open Questions

- Determine extraction boundaries from symbol references and lifecycle ownership. The inventory does not yet establish a final module map.
- Identify the installed-artifact checks necessary for changed resource lookup, remote delivery and runtime imports. Local source checks cannot prove those boundaries.

## Next Discussion Queue

1. Map native host coordination, remote operations, runtime diagnostics and corresponding tests into cohesive owners. Identify shared contracts and eliminate dependency cycles without compatibility shims or behavior changes.
2. Extend the dependency-based map to remaining oversized and crowded areas; specify observable preservation checks and bounded verification before implementation.

## Assumptions

- Native execution and diagnostics are the first proposed priority because they contain the largest observed source and test modules. This order is a recommendation, not an accepted restriction of the overall cleanup.

## Risks

- A mechanical split can preserve circular dependencies while making navigation worse. Establish dependency direction and shared contract ownership before moving symbols.
- SSH source delivery, import/resource lookup, executable fixtures and in-image launchers can depend on paths. Migrate every affected consumer in each coherent cutover and verify the relevant boundary.
- Splitting stateful supervision can break deadlines, process ownership, evidence settlement or cleanup. Keep tightly coupled lifecycle invariants together.
- Large tests can hide shared mutable state and fixture/path coupling. Preserve behavioral assertions and isolation while grouping by tested contract.
- Passing local checks cannot establish packaged stock-interpreter or remote behavior. Preserve explicit authorization for builds, remote effects, service interruption and deployment; none is granted by this exploration.
