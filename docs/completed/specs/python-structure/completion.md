# Completion: Python source and test structure

State: Complete  
Source before completion: `docs/active/specs/python-structure/`  
Delivered location: `docs/completed/specs/python-structure/`  
Parent: None

## Delivered behavior

The Python package and test tree are organized by responsibility within the existing host, builder, and stock-runtime boundaries. Public commands, launcher paths, and protocol and report contracts were preserved. The blocking `python-code-lines` hook enforces the 500-code-line cap for selected files under `src/` and `tests/`; the standalone checker also covers untracked files.

## Verification

- [Test-tree audit](tickets/24-test-tree-collection-audit.md#progress): accounted for test families, case and parameter identities, moved fixtures, and subprocess and packaging consumers.
- [Code-line hook](tickets/25-line-cap-hook.md#progress): tested the real hook at 500 and 501 lines, its file-selection boundary, and its failure diagnostics. The final direct inventory passed for all 1,809 maintained Python files; the explicit added-path checks and all nine `pre-commit run --all-files` hooks passed.
- [Integrated preservation](tickets/26-integrated-preservation.md#progress): the noneditable wheel passed command, delivery, selection, and no-write cleanup checks from outside the checkout. Normal 43.1 and 44 images passed 26 local startup, import, userdata, configuration, and device-free cases on their stock interpreters. The saved reader accepted 21 selected legacy and 37 selected native Wolf cases, including all 12 native parent-input cases.
- [Final mounted-runtime run](tickets/26-integrated-preservation.md#2026-12-29-1944-utc): `sh tests/integration/runtime/run-runtime-tests.sh` passed all 417 original cases with no duplicates or skips. The [earlier local suite and follow-up checks](tickets/26-integrated-preservation.md#2026-12-29-1933-utc) account for applicable host coverage and its environment limits.

## Deviations and limits

The [approved fixture corrections and retirement of optional historical injection](spec.md#testing-decisions) are recorded in the spec. Historical failures remain in the ticket records. The selected acceptance does not include the optional standalone Wolf shared-memory workload, standalone NVIDIA GPU cases, or separate host-root and sudo opt-in profiles not needed for the selected scenarios. Server-side Wolf results do not prove client audio, video, or physical input.

## Current documentation

- [Application state](../../../current/app.md) links the stock and Wolf evidence without changing release or userdata policy.
- [Tooling](../../../current/tooling.md#python-code-line-inventory) documents the hook and full filesystem inventory.
- The [test guide](../../../../tests/README.md#host-builder-and-packaged-runtime) documents the mounted-runtime command and links the completed test-tree audit.
