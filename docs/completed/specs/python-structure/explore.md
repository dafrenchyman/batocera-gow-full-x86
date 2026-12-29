# Explore: Python structure

Parent epic: None

## Current Direction

The user wants the Python codebase reorganized into understandable feature subpackages and large modules split into cohesive responsibilities. Crowded directories and very long files make the current code hard to follow. Existing standards already prescribe feature subpackages and module-size review; adding another statement of those rules does not resolve the source structure.

Accepted requirements:

- Organize related files into meaningful subfolders rather than leaving features spread across crowded sibling lists.
- Split oversized Python modules into understandable parts with clear responsibilities.
- Apply the existing Python and repository-layout standards to the resulting structure.
- Reorganize the entire maintained `tests/` tree by the feature or process being exercised within each existing test tier. This includes test-only areas with no corresponding source move, oversized test modules, reusable fixtures, executable helpers and associated assets. A source-only cleanup or a split limited to the largest test file does not meet the requirement.
- Finish the refactor with at most 500 lines of code per maintained Python file in `src/` and `tests/`, including fixture helpers. Blank lines, comment-only lines and docstrings do not count.
- Enforce the same cap after the refactor with a blocking local pre-commit hook for maintained Python files in `src/` and `tests/`.

Accepted scope: strictly behavior-preserving restructuring of maintained application code and the full test tree. Change organization, responsibility boundaries and internal dependencies, not runtime behavior, operator interfaces or test expectations. Starting with the native execution and diagnostic cluster is a proposed work order, not a restriction of the overall scope. Exact package names and extraction boundaries require dependency analysis before implementation.

### Inventory and existing boundaries

A read-only inventory of physical lines in maintained `.py` files found:

| Tree     | Python files | At least 500 lines | Over 1,000 lines |
| -------- | -----------: | -----------------: | ---------------: |
| `src/`   |          154 |                 61 |               33 |
| `tests/` |          343 |                 72 |               38 |

These are physical-line counts, including docstrings, comments and blank lines. They identify review targets, not compliance with the 500-code-line cap. Recount using the agreed metric when scoping and accepting the work.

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

### Retained diagnostic-state recovery boundary

Integrated acceptance is blocked by retained diagnostic state, not the line-cap
hook. The normal43.1 transport failure remains unexplained. The later
development transport case passed, but its snapshot retirement did not.
The current guard requires complete reference visibility; plain saved cleanup
does not first apply that snapshot-specific guard and is not a safe fallback.

A separately authorized process observation found the pinned process live,
with one task,12 observed descriptors and empty mount views. That metadata
proves neither snapshot use nor non-use. The retained reservation also occupies
the fixed exclusive name needed by normal session preparation. Changing roots,
moving the reservation, skipping the process or forcing deletion would bypass
the current contract.

[Observed evidence and limits](research/execution-boundaries.md#producer-coupled-process-observation-outcome)
remain authoritative. Maintained application/tests, wheel and normal images
have not changed. The user approved bounded ordinary design of a temporary
nonshipping administrative visibility/recovery helper and a revised
specification for review. No safe implementation is accepted yet.
It must obtain genuine complete reference evidence, retain every identity and
non-use check, and stop if a safe method cannot be established.

[Recovery-design research](research/diagnostic-visibility-recovery.md) found that
neither observer-table substitution nor local object/mount-ID matching closes
the ancestry and lookup-effect obligations. No safe recovery method is accepted.
The prepared witness ran once and refused a changed proc-directory inode.
Namespace/root collection did not begin, and the grant is consumed.
The first per-observation query failed table parsing. The separately authorized
corrected query completed metadata collection:168 observer rows are byte-stable,
but actor/observer namespaces differ and the observer root is non-self-parent
with a missing parent chain. All grants are consumed. No full namespace-root
coverage, non-use or safe recovery method is proved.

Source reviews reject foreign mount rows alone and actual-mount parent-chain
device disjointness as replacements for existing ancestry mechanics. Observer
readlink text and actor-root replay are different coordinates. Local design of
a separately specified nonshipping reference-coordinate/proof backend is now
permitted. It must preserve genuine non-use and all ownership/reference/alias/
deadline/settlement guarantees; no implementation or target effect follows.

Current descriptor metadata completed:24 observations across leader/task, with
Chromium resource-name clues but no exact snapshot device/inode match. Earlier
actor metadata showed an embedded-browser executable and proc-fdinfo chroot;
the current process identity differs. This supports a sandbox-class hypothesis,
not ownership or non-use. The operator authorized container termination and,
if needed, a Wolf restart on the configured server, noting that children leave
sessions open. Use the smallest affected app-container action first. This
operational permission does not authorize data/image deletion, configuration
changes or a cleanup-guard bypass.

## Decisions

### Organization follows responsibility

The requested outcome is navigable code and sensible subfolders. Split by responsibility, not by line ranges or into generic `utils` packages.

The user approved the [source and test tree preview](#accepted-tree-preview) as the direction for the refactor. Keep feature ownership and test tiers as shown. The preview is not an exhaustive file list or a freeze on private module names.

### Code-line cap

For this refactor, 500 code lines is the maximum, not the point where a file first needs review. Keep the responsibility review in the [Python standard](../../../standards/python.md#modules-and-packages). When the hook is enabled, update that standard to distinguish its review guidance from the enforced cap and document how to run the check.

Count physical lines containing Python code. Use Python's `tokenize` to distinguish comments from code and `ast` to identify actual module, class, function and async-function docstrings. Count a line if it also contains code, such as a statement with a trailing comment or a one-line definition with a docstring. Count ordinary multiline literals as code, not as docstrings. Use this measure without compressing formatting or cutting useful documentation to meet the cap.

Use one small stdlib-only checker for both the direct inventory and the hook. Proposed path: `scripts/check_python_code_lines.py`. The [layout standard](../../../standards/repo-layout.md#directory-map) puts repository tooling in `scripts/`; this checker does not belong in the installed application under `src/`.

During the cleanup, run the checker directly to find files still over the limit. Once the complete maintained `src/` and `tests/` inventory passes, enable a blocking `repo: local` hook in [`.pre-commit-config.yaml`](../../../../.pre-commit-config.yaml) after Ruff formatting. Let pre-commit pass the selected Python filenames, as it already does for formatting. Report each offending path and count, and exit nonzero for an over-cap or unreadable/unparseable input. Ordinary commits should not scan unrelated files. No baseline, exceptions for legacy modules, or changes to the runtime or its dependencies.

### Preserve behavior

The user explicitly requires identical functionality after cleanup. Preserve CLI commands and options, outputs, report and protocol formats, errors, execution ordering, deadlines, resource ownership and cleanup semantics. Internal module paths may change as part of the requested reorganization; migrate their consumers together. Preserve externally invoked entry points and packaging behavior.

Do not combine this effort with feature additions, unrelated bug fixes or behavior redesign. If analysis reveals a defect, record it separately rather than silently changing behavior during extraction. Existing behavioral assertions remain the preservation contract; moving tests must not weaken them.

### Approved correction of stale observation fixtures

The user approved a narrow fixture-only correction after reviewing ticket 05's original failures. Preserve what the tests prove, not stale response representations or an obsolete simulated success input. The application behavior remains unchanged.

For the documented durable transport and terminal collection cases, validate the existing structured refusal's operation, exception and errno instead of comparing the whole error record to `True`. Include the existing `collection_failures` field in the exact expected response. Keep every lifecycle, unsafe-evidence, ownership, pin, cleanup and descriptor assertion. For the legacy success case, model the current canonical `integration.py run` command so the original successful host-to-packaged binding assertion can execute.

This exception covers only the conflicts documented in [ticket 05](tickets/05-target-observation.md#progress). It does not authorize dropping scenarios, parameters, assertions or prerequisites, adding skips, accepting arbitrary truthy errors, changing production behavior or repairing other original failures. The user authorized implementing this correction and rerunning the same 50 already authorized root-fixture parameters. Keep their observed failures as historical failures; require new passing evidence for the corrected fixture state.

### Approved ordinary wire fixture correction

The user approved and authorized the additional fixture-only correction described in [input-fixture research](research/input-fixture-boundaries.md): bind one ordinary-user `AF_UNIX/SOCK_DGRAM` socket at `tmp_path/completion-events`, retain it through generation cleanup, then close and unlink it in that fixture lifetime. The modeled sender and malformed-wire case conflict predates this spec.

Preserve every case, parameter, request, expected exception and assertion. The existing malformed JSON, oversized packet and EOF checks must reach their real packet boundary. No application behavior, root action, device or external endpoint changes. This exception does not authorize other old fixture repairs.

### Approved retirement of historical completion injection

The user approved and authorized retiring only the optional `GOW_COMPLETION_BASELINE` test mode and its frozen-specific loader, field and liveness branches. Keep all five current completion cases, parameters, behavioral assertions and cleanup guarantees. The original four-file legacy snapshot and recorded RED results remain unchanged; no new historical replay, reconstructed producer or compatibility alias is delivered.

An explicitly supplied retired setting must not silently run current code as historical evidence. Fail clearly before allocating fixture resources rather than substitute the current implementation, including when the setting has an empty value. Only the two loader-availability assertions retire; current behavioral and cleanup assertions remain. The private historical injection setting is the only retired test interface; production behavior and other original fixture contracts remain unchanged.

### Diagnostic-only source-snapshot investigation

Permit bounded ordinary local design/preparation of a temporary diagnostic-only
source snapshot through the existing development route, using an isolated source
copy. This exception addresses the missing SPACE event in ticket26's legacy
transport phase; it does not authorize a runtime bug fix. Maintained application
and tests, the installed wheel and both normal images stay unchanged.

Add only observations needed to distinguish producer/subscription explanations.
Preserve comparisons, deadlines, refusals, ownership and cleanup. Observation
changes timing and can hide a race; diagnostic results cannot replace required
unmodified packaged acceptance or erase failed evidence. Replaying the unchanged
case without new observations and tracing only the already known failed predicate
are not sufficient diagnostic plans.

Reconcile the narrow exception through specification review before preparation.
Review literal activation, private output, writer settlement and owned cleanup
before requesting a separate target-resource grant. No Root, Docker, SSH, device,
media, live retry or completion waiver is authorized by this decision.

### Bounded nonshipping administrative recovery design

Design a temporary method for retiring only the retained diagnostic state
without changing maintained application/tests, the installed wheel or normal
images. This direction addresses the fixed-reservation blocker while keeping
the refactor's behavior-preservation and normal acceptance contracts intact.

Obtain genuine mount/reference visibility and preserve all original identity,
ownership, non-use and settlement checks. Do not skip the live process, infer
non-use from metadata, force cleanup, move/adopt state, substitute roots or
control a process/service. If sufficient visibility cannot be established,
retain the state and blocker.

Approval covers ordinary design and a revised specification for review only.
It grants no helper implementation, target effect or completion waiver.
Feasibility and the specific method remain unresolved; implementation and
resource authorization must be explicit after specification review.

### Nonshipping reference-coordinate proof design

Permit source research and a revised specification for review for a separate
temporary reference-coordinate/proof backend. Its ancestry lookup/refusal
mechanics may differ from the existing replay mechanics, but genuine complete
non-use, every reference category, original identity/ownership, alias coverage,
deadlines, both non-use passes and settlement remain required.

This is not an accepted safe method or target qualification. Unsupported or
missing evidence must remain protective. Maintained application/tests, wheel,
normal images and acceptance requirements stay unchanged.

Approval permits design only: no helper implementation, new FD/root
observations, target/syscall/namespace/process/service action or cleanup.
Source proof and specification review precede any implementation; separate
precise resource grants precede any target effects.

### Disposable read-only planning witness preparation

Prepare a bounded temporary research witness and new focused ordinary-user
checks before recovery-specification revision. Investigate the pinned
actor/observer namespace relation, observer-root/mount metadata and applicable
kernel/proc interfaces. This is a research-preparation exception to the
design-only boundary, not implementation of recovery.

Keep maintained application, existing tests, installed wheel and normal images
unchanged. Do not traverse the target snapshot, inspect FD targets, or collect
process bodies, environment, device or media contents. Preserve private
original-record admission and identity checks.

No target invocation, namespace/process/service change or cleanup is authorized.
Review the literal source, private capture, resource bounds and settlement
before requesting a fresh target grant. The witness cannot authorize retirement
or guarantee that a safe recovery method exists.

The later `python_structure_minimum_recovery_preparation` approval permits a
separate small descriptor collector only. Collect bounded target links and
followed file-type/device/inode/rdev metadata for the already selected process
family, with machine/epoch selection and full current-pin rechecks. Use ordinary
stat metadata, not new namespace ioctls or a mount-proof backend. No target-file
open/dup/content read, process control, snapshot traversal or cleanup. Keep
metadata-only and historical/non-use/cleanup/packaged-proof limits explicit.
Review literal source and focused checks before separate target authorization.

Current-input pairing reuses the existing read-only visibility producer and
descriptor reader. Only host provenance binding changes, with a new HOST
operation. The proposed visibility caller applies an explicit2MiB per-file
`prlimit` ceiling, including console captures, instead of silently accepting the
inherited uncapped console. This changes no guard or remote operation. Quota
refusal stays incomplete; new diagnostic target authority is still required.

### Current-input read-only diagnostic authority

The user authorized the reviewed current-input visibility/descriptor pair as
needed on the same original private SSH target/root. Retain the explicit2MiB
visibility caller ceiling, existing120s/shared and150s/10s outer bounds,
descriptor1MiB-per-leaf/60s shared/75s/10s outer bounds and metadata quotas.
Use fresh exclusive input/output for each pair and inspect actual results
before another attempt.

Existing reference inspection supplies current failure facts. Only actual
exit/EOF/settlement and admissible original/upload/error bindings permit the
immediate descriptor query. No stale PID, inferred continuity, non-use, cleanup
or normal-image proof. No arbitrary target-file/device/media content read,
namespace entry, guard change, process/service control, new actor/image,
deletion or normal test is authorized. Guarded-cleanup repeat authority remains
separate and unchanged.

### One-shot descriptor-target metadata observation

The one reviewed invocation of the descriptor collector on the original
private SSH target/root is consumed. It returned missing before initial
actor admission; no descriptor metadata was collected. Original-context/upload
admission and machine identity matched, with settled SSH and both EOFs.

The result is partial metadata, not historical continuity, process absence,
non-use, cleanup or normal-image proof. No retry or follow-on target grant
exists. A fresh guarded-retirement request may use this changed input, but
must retain every original identity/non-use check and the original root.

### Guarded recovery after changed process admission

The user authorized the reviewed guarded-retirement/reconciliation operation
as many times as needed on the original private target/root. Repeated authority
applies to this same operation and resources, not descriptor queries, image
tests or wider cleanup. Use exclusive fresh invocation data/output and inspect
each actual outcome before deciding another attempt is needed.

Keep the original complete non-use checks, upload/root/resource pins, positive
published remote retirement before reconciliation, local Docker/mount non-use
and independent settlement. Preserve the shared120s deadline and150s TERM/10s
KILL owner per attempt. Unknown ownership/use/settlement still refuses. No
guard change, alternate backend, process/service control, global cleanup,
image creation/deletion, actors, input, content execution or Nix follows.

### One-shot namespace/root metadata observation

The one reviewed invocation against the same private original SSH target and
owned root is consumed. It refused the saved proc-directory identity before
namespace/root collection. No further target operation is permitted by this
one-shot decision.

Use only the prepared collector's fixed read categories, capture, quotas and
deadlines recorded in recovery-design research. No retry, snapshot traversal,
FD-target inspection, process content, namespace entry, existing-process/service
control, native/Docker/Wolf/Pulse operation, recovery or cleanup follows.
Observation completion is metadata coverage only. Incomplete or changed
evidence must retain the state and blocker.

### Per-observation identity witness revision

Prepare a separate temporary witness and new focused ordinary-user checks.
Require recorded machine, PID, proc device and start epoch, then establish,
hold and recheck the full device/inode/start-epoch tuple within that invocation,
including a final numeric-PID-path reopen.

This explicitly replaces the previous invocation's saved-inode equality
condition for metadata observation admission. It does not prove historical
process continuity or rebind snapshot/resource ownership. Preserve the old
witness/refusal and every maintained ownership/non-use guard.

Read/privacy bounds stay unchanged. Local revision is authorized before
recovery-spec review; no target invocation, recovery implementation or cleanup
follows. Any later query requires a new literal review and fresh grant.

### One-shot per-observation metadata grant

Permit one reviewed invocation of the separate per-observation witness against
the same original private SSH target/root, with fresh exclusive private input
and the new authority operation. Require recorded machine/PID/device/start
epoch and full current-tuple stability within that invocation. Saved inode
comparison remains informational.

All recorded read/privacy/capture/budget limits remained. This distinct grant
is now consumed by the partial result. No retry, follow-on target operation,
ownership adoption, recovery implementation or cleanup follows. The result
is current metadata only, not historical continuity or non-use evidence.

### One-shot corrected metadata grant

Permit the reviewed corrected source copy to run once on the original private
SSH target/root with fresh exclusive private inputs and operation
`namespace-root-window-metadata-corrected`. All recorded selection, current-pin,
read/privacy/capture/resource/deadline and settlement limits remain.

This distinct grant is consumed by one observed metadata invocation; both
earlier metadata permissions remain consumed. No retry, other target action,
historical continuity, ownership adoption, non-use, recovery or cleanup follows.

## Options Considered

- Selected for local-only research preparation: revise temporary metadata admission to establish a fresh full process tuple within each query, retaining recorded machine/PID/device/start-epoch selection and complete in-query rechecks. This replaces saved proc-inode admission, not maintained ownership or cleanup guards, and proves no historical continuity.
- Selected: behavior-preserving refactoring with feature packages, cohesive module extractions, migrated callers and matching test organization. This isolates structural risks from feature changes.
- Rejected for this effort: combine structural work with behavior redesign. The user requires identical functionality.
- Not recommended: bulk folder moves or arbitrary equal-sized files. Neither establishes coherent ownership or removes dependency cycles.
- Selected design direction: bounded temporary nonshipping administrative visibility/recovery design, retaining all original checks and unchanged maintained application/tests/artifacts. Implementation and target effects remain unapproved.
- Rejected as the current work order: stop ordinary design and wait for environment-owner resolution alone. If no safe method is established, the state and ticket must still remain blocked.
- Rejected recovery shortcuts: skip the live process, infer non-use from metadata, use plain cleanup after failed snapshot retirement, move/adopt the reservation, substitute roots or waive normal acceptance.

## Proposed package map

Keep the installed `batocera_gow/{host,builder,runtime}` boundary. Paths below are proposed owners, not a requirement to move every small, shared module or create a file per class. Package initializers do not re-export old internals. Published CLI names, documented module commands and fixed in-image launcher paths remain real entry points.

| Area                      | Proposed owners and sources                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Host native execution     | `host/native/` for the CLI, configuration and case contracts, run coordination, preparation/session, delivery and transport. Replace the `native_*` sibling list with explicit owners for evidence collection, validation, saved reporting/review, recovery and retention. Keep a single serial lifecycle owner.                                                                                                                                                                                                                                                       |
| Checked target operations | `host/remote_payload/native/` for native dispatch, owned state/namespace, target observations, evidence collection, development staging operations and the image stream receiver. Group the existing deployment/activation payload separately. Place storage admission and durable record primitives used across builder and host with focused stdlib owners, not under a CLI or in a generic utility package.                                                                                                                                                         |
| Host build and delivery   | `host/build/` for official input, stock-base and derived-image workflows, runtime inputs and compiled support; `host/publication/` for publish policy and `ghcr/` transport/checkpoints; `host/deployment/` for registration and ordinary remote operations. Separate output promotion, reference observation and retention. Keep `host.cleanup` as the documented command owner, with cleanup operations alongside it. Group qualification and development snapshot modules by feature; keep the build and development users of the single runtime-input manifest.    |
| Builder                   | Separate stock geometry/extraction/layers from project additions and compiled support in `builder/`. Split `inventory.py` into snapshot model/capture, safe archive comparison, additive admission and saved-image verification. Keep CLI/invocation at the edge and exact stock preservation, layer order and metadata semantics intact.                                                                                                                                                                                                                              |
| Production runtime        | `runtime/session/` for startup, state, environment and legacy/LabWC supervision; `runtime/input/` for legacy broker/worker and production stock shortcut service, worker, generation and receipts; `runtime/display/` for production timing and resolution application; `runtime/emulators/` for installed DuckStation/Xenia adapters and media selection. Shared image selection, installed resource paths and stock contracts stay independently importable.                                                                                                         |
| Runtime diagnostics       | `runtime/diagnostics/` with feature packages for inspection/frontend, receiver/input, emulator, parent-input and device-free system cases. Put reusable production operations outside diagnostics. Scenario assembly may select diagnostic collaborators explicitly; core production operations must not import probe implementations. Split system dispatch from saved-result validators and split protected-state evidence from `SystemSetup` and command supervision.                                                                                               |
| Tests                     | Keep `unit`, `integration/local`, `integration/builder`, `integration/runtime` and `integration/wolf` tiers. Within each tier, group by the feature or process under test. For example, keep native transport, emulator lifecycle, saved evidence and stock assembly tests with their respective feature groups, even if those groups span more than one source module. Co-locate feature-specific fixtures and child executables. Keep genuinely shared fixtures and assets with their existing shared owner when that is clearer or a packaging path is contractual. |

### Accepted tree preview

```text
src/batocera_gow/
├── host/
│   ├── native/                  # Run coordination, transport, evidence, recovery
│   │   ├── transport/           # Local and SSH delivery
│   │   ├── validation/          # Checks shared by live runs and saved reports
│   │   └── reports/             # Saved results, composition, and review
│   ├── remote_payload/
│   │   ├── native/              # Checked target operations and image receiver
│   │   └── deployment/          # Checked registration and activation operations
│   ├── build/                   # Build workflow, runtime staging, compiled support
│   ├── publication/             # Publish policy and GHCR operations
│   ├── deployment/              # Host-side registration and remote commands
│   ├── output/                  # Output promotion, references, and retention
│   ├── development/             # Development snapshots
│   └── qualification/           # Installed-image checks
├── builder/
│   ├── stock/                   # Stock geometry, extraction, and layers
│   ├── additions/               # Project layers and compiled support
│   └── inventory/               # Metadata, archives, and saved-image verification
└── runtime/
    ├── session/                 # Startup, userdata, LabWC and legacy sessions
    ├── input/                   # Production input and stock shortcut forwarding
    ├── display/                 # Resolution and timing
    ├── emulators/               # Production DuckStation and Xenia adapters
    └── diagnostics/
        ├── frontend/            # Frontend observation and capture
        ├── input/               # Receiver and keyboard diagnostics
        ├── emulators/           # Launch, display, and exit probes
        ├── parent_input/        # Native parent keyboard and pointer checks
        └── system/              # Device-free state, timing, Winebus, and SDL checks

tests/
├── unit/
│   ├── host/                    # Native validation, publication, and output policy
│   ├── builder/                 # Geometry and inventory logic
│   └── runtime/                 # Session, input, display, and emulator logic
├── integration/
│   ├── local/
│   │   ├── native/              # Coordination, delivery, reports, recovery
│   │   ├── runtime/             # Startup, shortcuts, emulator and system fixtures
│   │   ├── build/               # Staging and build boundaries
│   │   ├── builder/             # Archive and assembly contracts
│   │   ├── publication/         # Registry protocol fixtures
│   │   ├── deployment/          # Registration and checked payload fixtures
│   │   ├── output/              # Promotion and retention
│   │   ├── cleanup/             # Cleanup and non-use checks
│   │   └── qualification/       # Qualification and authorization checks
│   ├── builder/                 # Tests requiring the isolated builder
│   ├── runtime/                 # Tests requiring packaged stock runtime
│   └── wolf/                    # Explicitly authorized live-Wolf tests
└── assets/                      # Shared media, input, and diagnostic assets
```

Group by process within each tier, so a local emulator fixture stays separate from a packaged emulator case. For example, `test_native_integration.py` does not move intact. Coordination and cleanup cases go with native coordination, delivery cases with transport, and direct runtime inspection cases with runtime diagnostics. Feature-specific fixtures and executable helpers move with their tests.

### First extractions

The source column uses the paths before the refactor.

| Source                                                                    | Proposed split                                                                                                                                                                                                                                                                                                                                                                            | Invariant that controls the split                                                                                                                                                                                                                                                                            |
| ------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `host/native_integration.py`                                              | Extract `Budgets`/`NativeConfig` and `NativeCase`; move `DeliveredTransport` and local/SSH implementations below the CLI. Split container, input/frontend and backend evidence validators from acquisition and report assembly. Move saved review and CLI handlers out of the coordinator.                                                                                                | `LocalTransport` currently inherits a class from the module that lazily imports it. Give that base a transport owner. `Coordinator.call` still adopts returned ownership before fallible evidence writes. Keep setup, lease and deadline handling, settlement and absence proof with the lifecycle owner.    |
| `host/native_remote.py`                                                   | Move shared errors/JSON admission and descriptor-relative filesystem operations out of `Operations`; give `OwnedState`, `LocalNamespace`, storage admission, observations/collection, retention inspection and `_ImageLoad` explicit owners. Keep dispatch/entry modes small.                                                                                                             | Host code must not import the target dispatcher to validate a record. Do not split the receiver's decompression, stream limits, pipe drain and original child settlement into independently owned actions. Update both native loaders and the ordinary deployment archive that includes native dependencies. |
| `host/native_preparation.py`, results and saved readers                   | Separate image delivery/admission, development staging and parent-case execution from `NativeSession`. Extract failure projection, `RunContext`, evidence admission/outcomes, saved origins/composition, and retention/recovery guards and operations from the `integration_*` modules.                                                                                                   | The original failure, single finalization, independent cleanup outcome and original report bindings stay intact. Retained readers call the same effect-free checks as live execution rather than reconstructing a `Coordinator`.                                                                             |
| `runtime/diagnostics/emulator_probe.py`                                   | Keep `EmulatorProbe` as orchestration and `execute_probe` at the result boundary. Extract bounded version/metadata queries, gamepad definition/discovery, backend-specific fixtures and consumption checks for DuckStation/xemu/Xenia, display/checkpoints, stock chord operations and evidence publication. Reuse the existing lifecycle and source-log owners.                          | Preserve containment, permission, stock-origin and media admission order; exact process pins and deadlines; MrBoom resolution-before-launch ordering; and DuckStation writer settlement. Forced teardown is not natural exit.                                                                                |
| `runtime/native_diagnostics.py`, `native_keyboard.py` and stock shortcuts | Separate X11 connection ownership, root admission, credential checks, input lease and inspection locks from diagnostic inspection and capture. Move production-used ioctl/udev, process receipt and D-Bus operations out of the keyboard probe. Split shortcut protocol/admission and generation ownership from service dispatch and diagnostic-only operations.                          | LabWC and shortcut production callers already use those helpers. Keep transition locks, admitted-request commit before reply, and ordered cleanup. Move producer commands and exact process/argv validators together.                                                                                        |
| `runtime/runtime.py`, LabWC and system probes                             | Extract state/account and environment setup, stock legacy startup and frontend from the CLI. Separate LabWC environment/rules/service preparation from supervision. Split system setup, command capture, retained validation and state/timing/Winebus/Windows SDL recipes.                                                                                                                | Release-specific startup and privilege/drop/import order stay unchanged. System diagnostics use production state operations without importing the CLI. Keep isolated subprocess invocation, exact gates and no-repair controls.                                                                              |
| `tests/integration/local/test_native_integration.py`                      | Split startup/cleanup, local/SSH requests, input admission, frontend/keyboard, Pulse, emulator evidence, qualification/replay and transport result cases. Move direct runtime inspection and probe checks with those runtime test groups. Extract `FakeClock`, `World`, `FixtureTransport` and reusable child launch setup into focused feature fixtures; keep scenario-only setup local. | This file is shared by host and runtime consumers. Preserve real process/descriptor tests and test parameter coverage. Do not copy shared mutable worlds or make moved tests depend on another test file.                                                                                                    |

## Proposed cutover order

1. Separate native host contracts, delivered transport and checked target source ownership. Migrate every path-sensitive reader in that cutover, including the ordinary deployment ZIP and fixed local loader. A helper move is complete only when its real loader tests pass.
2. Extract native validators and evidence/review owners, then split live session coordination, saved results, recovery and retention. Move their callers and tests with each complete responsibility. No alternate coordinator or temporary compatibility imports.
3. Extract production runtime operations used by diagnostics before splitting the runtime probes. Migrate the bundled host readers, exact argv validators, staged launchers and associated tests in the same slice when a runtime module name changes.
4. Apply the same pattern to builder/build, publication/deployment, output and cleanup, then remaining feature families. Include a pass over every test tier for files, fixtures and helpers not covered by a source cutover. Review responsibilities under the Python standard and split every maintained Python file that exceeds 500 code lines. A folder move alone does not satisfy the cap.

The shared contracts and packaging interfaces tie these slices to one cleanup outcome. Keep each cutover independently reviewable, with its actual callers migrated, rather than attempt one repository-wide rename or wait until the end to find missing resources.

## Proposed preservation checks

[Execution-boundary research](research/execution-boundaries.md) records exact resource readers, subprocess routes and existing checks. Checks below are planned, not observed.

- Audit all maintained Python files in `src/` and `tests/` with the [agreed metric](#code-line-cap), including newly added files not seen by `pre-commit --all-files`. No over-cap file passes cleanup acceptance. Exercise the checker and hook with a file at exactly 500 and one at 501, with comments and docstrings present, and with ordinary multiline strings and inline comments. Verify that the hook names the offending file, reports the counted lines and fails. Run the configured hook through the existing local verification procedure after enabling it.
- Account for every existing test family and fixture in the test layout review, including groups kept in place. For moved tests, compare affected collection by test and parameter identity, allowing node path changes but no dropped or doubled cases. Preserve markers, prerequisite tiers, default local-safe selection and behavioral assertions. Update fixture paths, executable invocations and maintained test selectors with the move. Run narrow checks for changed owners and their callers.
- For the native slice, use the large checked-source frame and real child settlement case in `test_native_delivery.py`, `test_native_deadline.py`, the local-native/storage cases, and affected deployment payload tests. For coordinator extractions, include both live-fixture and saved-reader cases. Use existing report composition, recovery and retention tests for independent original-failure and cleanup proof.
- For runtime, select affected state, shortcut lifecycle, emulator probe/lifecycle and device-free scenario tests. Check staged runtime membership and snapshot exclusion/readonly behavior. A stage listing cannot prove that an isolated stock subprocess imports the right module.
- Check the affected noneditable wheel commands from outside the checkout, the networkless builder where its boundary changes, and affected installed launchers/runtime cases on both normal profiles using their own stock interpreters. Use configured static checks and include newly added paths in the final hook gate. Live-target cases, builds and operator checks require separate authorization; without applicable proof, record the gap rather than claiming preservation at that boundary.
- Preserve data schemas, contracts and privacy even when genuine source filenames and line numbers change in diagnostic location fields. Do not synthesize old source locations or transform retained reports to make new checks pass.

## Open Questions

- Exact method and private-helper ownership inside the largest retained lifecycle classes requires reference review at each extraction. In particular, the remote Pulse transition, native retention inspector, and both diagnostic and build-output retirement workflows have coupled observations and cleanup guards. Do not choose final splits by line ranges.
- Actual availability of the builder, current normal images and separately authorized live-target resources determines which higher-tier checks can run. Their absence does not authorize skipping or substituting a different boundary.
- Normal43's explicit21-case live scope is accepted. Normal44 resumed after authorized local Vivaldi closure restored memory headroom. Run existing suites as coherent batches under their required environments and current resource grants, not per-test permission loops. The unchanged optional Wolf shared-memory test remains unrun; do not replace it with a manually configured capacity probe or invent a new refactor gate.
- Retained diagnostic-state recovery is resolved through authorized Steam-container shutdown and unchanged guarded retirement/reconciliation. The investigated replacement visibility backend is not needed for this reservation; no general future-process exemption was accepted.

## Next Discussion Queue

Continue the existing normal44 native checks and one repository-configured default unit/local-integration suite batch. Preserve real failures, skips, cleanup and environment limits in one consolidated result. Do not replay accepted43 cases, create bespoke capacity probes, expand the research ledger or ask for authority already granted. Opt-in builder/runtime/Wolf tiers still need their actual environments; do not claim the root pytest command covers them.

## Risks

- A mechanical split can preserve circular dependencies while making navigation worse. Establish dependency direction and shared contract ownership before moving symbols.
- SSH source delivery, import/resource lookup, executable fixtures and in-image launchers can depend on paths. Migrate every affected consumer in each coherent cutover and verify the relevant boundary.
- Splitting stateful supervision can break deadlines, process ownership, evidence settlement or cleanup. Keep tightly coupled lifecycle invariants together.
- Large tests can hide shared mutable state and fixture/path coupling. Preserve behavioral assertions and isolation while grouping by tested contract.
- Passing local checks cannot establish packaged stock-interpreter or remote behavior. Preserve explicit authorization for builds, remote effects, service interruption and deployment; none is granted by this exploration.
- Temporary diagnostic observation can alter scheduling or hide a race. Development/modified-source evidence must never be promoted to normal packaged acceptance, and tracing the already known final-event mismatch alone would not explain its cause.
- Earlier empty mount views and missing pins were not non-use proof. After authorized Steam-container shutdown, the unchanged full guard and independent original reconciliation passed. Preserve the historical refusals; do not apply this operational result as a general exemption for future opaque processes.
