# 25: Whole-tree line-cap audit and hook activation

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use the checker from 01 on the reconciled source and test inventory from 24, including new paths outside tracked-only hook selection. Enable the blocking local hook only after the direct audit passes. Exercise the real configured hook at its acceptance boundary and update the existing standards and tooling documentation.

Owner: LineCapHook. Tickets 01 and 24 are Done. Ticket24's complete family/tier audit accounts for 684 source and 1,120 test Python files, all1,804 within the cap, 6,840 default and175 opt-in identities, and preserved declarations/assertions/markers. It restored the187 default build cases hidden by recursion defaults and migrated the missed inspection-resource caller; installed/staging proof and final explicit/all-files gates passed. This satisfies the prerequisite input contract, not this ticket's own fresh direct audit or configured hook proof.

Delivered: the fresh complete direct inventory passed before registration. The selected-filename local hook is registered immediately after Ruff formatting; real 500/501, selection-isolation and scope proof, the final complete inventory, explicit maintained-path supplement, stable all-files gate and independent critical review passed. Existing Python standards and tooling explain both invocations and distinguish the cap from responsibility review. No implementation resume remains. Matching normal43/44 acceptance stays separately owned by26; no image or builder grant was used.

## Acceptance criteria

Source obligations: [Code-line checker](../spec.md#code-line-checker), [Testing Decisions](../spec.md#testing-decisions).

- [x] The complete maintained Python inventory in `src/` and `tests/`, including newly added paths, has no file over 500 code lines.
- [x] The configured local hook runs after Ruff formatting, accepts 500, rejects 501 with path and count, checks selected filenames, and has no exemptions.
- [x] Maintained Python and tooling documentation distinguishes the enforced cap from responsibility review and gives the direct checker and hook invocations.

## Blocked by

- [01: Code-line checker and inventory](01-code-line-checker.md)
- [24: Remaining test-tree organization and collection audit](24-test-tree-collection-audit.md)

## Progress

### 2026-12-23 23:24 UTC

Ticket25 is Done. Registered `python-code-lines` under `repo: local`,
immediately after Ruff formatting, using the unchanged stdlib-only checker.
The system-language entry is
`uv run --frozen --no-sync python -B scripts/check_python_code_lines.py`.
`types: [python]` and `files: '^(src|tests)/.*\.py$'` select maintained
Python files. Default filename passing stays enabled; there is no
`always_run`, recursive discovery, baseline, exemption or new dependency.
Updated the existing Python standard and tooling topic with direct and hook
commands, counting rules, tracked-only selection limits and the separate
responsibility-review requirement.

Before changing configuration, the exact direct inventory below selected684
source plus1120 test files,1804 total, including new/untracked paths. It passed
with exit0 in2.807s. After the real hook proof and removal of every temporary
boundary input, the same complete inventory again selected1804 and passed
with exit0 in2.895s. No source, checker or original test body changed.

```bash
mapfile -d '' maintained < <(find src tests -type f -name '*.py' -print0 | sort -z)
.venv/bin/python -B scripts/check_python_code_lines.py "${maintained[@]}"
```

Inspected the focused checker fixture before execution. Its36 cases use
pytest-owned files and bounded real interpreter subprocesses with `-I -S -B`;
they parse supplied Python data without importing or executing those inputs.
They require no root, device, container or external endpoint.
`UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/python -B -m pytest
-p no:cacheprovider -q tests/integration/local/tooling/test_python_code_lines.py`
passed all36 in1.67s. No broader behavioral suite or reported failure was rerun.

The real configured hook, not a copied checker entry, exercised temporary
parser inputs in an owned `tests/integration/local/tooling/line_cap25_boundary.*`
directory. `selected500.py` contained exactly500 `pass` lines.
`unselected501.py` contained501. With both present,
`pre-commit run python-code-lines --files "$boundary/selected500.py" --verbose`
passed with exit0, proving that an unselected over-cap sibling does not fail
the selection. Selecting `unselected501.py` failed with exit1 and reported
`tests/integration/local/tooling/line_cap25_boundary.FlTkxv/unselected501.py:
501 code lines (maximum 500)`. Selecting the501-line `outside501.txt` and
`scripts/check_python_code_lines.py` skipped with no matching files and exit0.
Each actual checker invocation took0.05s. A shell EXIT trap removed the whole
owned temporary directory before the final inventory and configured gates.
No synthetic source was executed.

After coherent configuration and documentation changes, the following
explicit supplement selected all1804 maintained Python paths, not merely24's
115 new paths, plus the checker and every25-owned configuration/document path.
Every applicable hook passed unchanged in58.141s. Nix-only hooks correctly
skipped. The full mandatory all-files gate then passed unchanged in134.77s,
including Ruff check/format, the new code-line hook, whole-project mypy and
Basedpyright, Prettier, Alejandra, Statix, deadnix and Detect secrets.
Both commands used finite900-second deadlines and exit0.

```bash
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
.venv/bin/pre-commit run --files "${maintained[@]}" \
  scripts/check_python_code_lines.py .pre-commit-config.yaml \
  docs/standards/python.md docs/current/tooling.md \
  docs/active/specs/python-structure/tickets/25-line-cap-hook.md
.venv/bin/pre-commit run --all-files
```

Observed hook output places the code-line check after `ruff format` and before
mypy in both configured gates. Independent final correctness, security,
maintainability and contract review found no blocker in the selector, default
filename passing, ordering, checker reuse or documentation. No source-text or
wiring test was added.

This repository-only hook does not invalidate24's unchanged684-resource
noneditable wheel,114-member deployment ZIP or355/380 staging proof, nor its
6840 default/175 opt-in identities and2083 declarations/12165 assertions.
Those remain24's observed evidence, not freshly repeated results here.
All earlier original failures, unrun conflicting cases, optional prerequisite
skips and consumed builder grants remain exactly as recorded in24 and its
prerequisites. Matching normal43/44 stock-interpreter acceptance remains
unproved under26. No hook installation, Git command/mutation, dependency
installation, build, privileged operation, live target or activation ran.

Only this Markdown completion record changed after the stable full gate.
Final `.venv/bin/pre-commit run prettier --files` and
`.venv/bin/pre-commit run detect-secrets --files`, each selecting this ticket
with the same offline environment, passed unchanged in1.01s combined.
No executable evidence was invalidated and no25 resume remains.
