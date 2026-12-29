# Tooling

This repository installs the Python/Nix packaging application from [src/batocera_gow](../../src/batocera_gow/). [Shared standards](../standards/general.md) and the [Python](../standards/python.md), [Nix](../standards/nix-nixos.md), [DI](../standards/dependency-injection.md) and [layout](../standards/repo-layout.md) standards describe policy, not measured application compliance.

The [Batocera v44 upgrade completion](../completed/specs/batocera-v44-upgrade/completion.md) records delivered outcomes and acceptance limits.

## Current configuration

| Boundary            | Configuration                                                                                                                                                                                                 | Evidence limit                                                                                                                              |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Host Python         | Root [pyproject.toml](../../pyproject.toml), [uv.lock](../../uv.lock) and [.python-version](../../.python-version); compatibility `>=3.12,<3.15`, default Python3.14.0; default uv groups `host` and `dev`    | Standard host environment uses the supplied Nix Python3.14.0; shared source/type-check targets remain3.12 for existing stock/builder paths  |
| Host dependencies   | Locked tomlkit 0.13.3 and python-dotenv 1.2.1 in the host group                                                                                                                                               | Neither belongs in the stock runtime or stdlib remote payload                                                                               |
| Builder             | [builder.Dockerfile](../../build-assets/builder.Dockerfile) provisions Python 3.12.8 and installs the package at `/opt/batocera-gow`; project tests use `/opt/batocera-gow-tests`                             | Debian OS Python remains untouched; assembly/inventory fixtures run without network access                                                  |
| Runtime Nix closure | [bridge.nix](../../build-assets/bridge.nix) selects revision-pinned x86_64-linux Xwayland, xauth, util-linux and Mesa; [host build](../../src/batocera_gow/host/build/dependencies.py) inventories requisites | Separate from optional developer tooling; no root flake exists                                                                              |
| Batocera Python     | Stock43.1 uses Python3.12.8; stock44 uses Python3.14.5. Both final images pass production imports/resources and owned state/refusal checks under their own interpreter                                        | Host/developer Python is not substituted; later runtime changes need affected image qualification                                           |
| SSH delivery        | [deployment/transport.py](../../src/batocera_gow/host/deployment/transport.py) packages checked [deployment source](../../src/batocera_gow/host/remote_payload/deployment/) per invocation                    | Ephemeral stdlib-only context, not a blanket ban on stock runtime libraries                                                                 |
| Native delivery     | [transport](../../src/batocera_gow/host/native/transport/) owns delivered requests, SSH source framing, checked source lookup and the fixed isolated local loader                                             | Transport does not import native coordination; local-native and local-storage retain separate fixed entry modes                             |
| Tests               | Root [tests](../../tests/) has unit and local/builder/runtime/Wolf integration groups; root pytest defaults to unit and local integration                                                                     | Explicit selection and prerequisites govern other environments; native execution remains separately authorized                              |
| Python checks       | Root configuration selects Ruff ALL, strict mypy and Basedpyright 1.40.2 recommended mode over the complete source/test/tool set; coverage reporting is explicitly optional                                   | Historical checks below predate the Basedpyright gate; configuration and synchronized dependencies do not establish a passing current check |

The installed entry points are `batocera-gow-build`, `batocera-gow-publish`, `batocera-gow-remote`, `batocera-gow-native`, `batocera-gow-media` and `batocera-gow-qualify`. Run them through the uv environment. Commands that consume project inputs accept `--project-root`, defaulting to the invocation's working directory, rather than inferring a checkout from installed module ancestry. [README](../../README.md#commands) and the [testing guide](../../tests/README.md) own operational commands and their exercised evidence.

Checked native target dispatch lives under
[`remote_payload/native/`](../../src/batocera_gow/host/remote_payload/native/).
`state.py` owns pinned allocation/removal, `namespace.py` owns original local
namespace authority, and `request.py` owns bounded control framing and the two
fixed local entry modes. `image_receiver.py` owns each image stream, its load
child and entered/settled receipts. Host native image admission, producer
metadata and the complete save/compression sender live under
[`native/delivery/`](../../src/batocera_gow/host/native/delivery/).
Bounded process, startup, Pulse, terminal and private evidence collection live
under `observations/`. Read-only retention bindings, history, presence and
reference inspection live under `retention/`. Neither observer owns removal.
`context.py` owns the request deadline and authenticated target queries.
`system.py` owns the complete device-free container lifetime, with checkpoint
and isolation admission in `system_policy.py`. `development.py` owns upload
and settled staging retirement; `session.py` owns leases and guarded session
stop/removal. Diagnostic publication, image observation/allocation, exact-image
cleanup and fixed local storage probing have separate defining owners.
`target.py` only admits namespaces/state and selects those operations.
Host and builder consumers import
stdlib record, descriptor-relative file and consuming-storage admission directly
from [`common/`](../../src/batocera_gow/common/), not from target dispatch.
The authenticated `common/docker_storage.py` context is shared by target and
host admission without importing target dispatch.

Host [`native/validation/`](../../src/batocera_gow/host/native/validation/)
defines effect-free input, container, frontend, keyboard, emulator, capture,
retained transport and Pulse checks. Pulse query discovery, exact owned routes
and ordered protected-service preservation use separate stdlib owners shared by
host readers and checked target source. Live coordination and saved readers use
the same defining owners.
[`native/reports/`](../../src/batocera_gow/host/native/reports/) reopens bounded
original proof without constructing a coordinator or transport. `saved.py`
owns structural admission and explicit read-only composition; `saved_origins.py`
binds exact original case publications through an explicit current-reader callback.
`case_reduction.py` and `session_summary.py` retain failure precedence and private-safe
indexes. Replay, coverage/regression, capture judgments and review publication
have separate defining owners. Host [`native/retention/`](../../src/batocera_gow/host/native/retention/)
defines finite policy and effect-free preview, bounded owner discovery,
consumer/publisher locks, review quota lifetimes, fresh authorized visibility
and explicit workflow scheduling. Its guarded operation publishes completion
and intent before pinned removal, then the actual retired or partial outcome.
Artifact publication/quota and read-only retired admission retain their own
owners. The shared case record lives in
[`native/case.py`](../../src/batocera_gow/host/native/case.py).

Native command assembly is defined by [`native/cli.py`](../../src/batocera_gow/host/native/cli.py).
Frozen configuration is separate from the typed CLI namespace. `coordination.py`
keeps the original request adoption, serial execution and independent cleanup;
`session.py` keeps preparation, the reservation and sole finalization. Focused
`acquisition/`, `preparation/` and `artifacts/` owners preserve the existing
original-evidence, quota and descriptor boundaries.

Host [`native/recovery/`](../../src/batocera_gow/host/native/recovery/) keeps
explicit collect/cleanup separate from execution. `operation.py` admits fresh
authority and locks originals; `reconciliation.py` owns the shared deadline,
child-first reconciliation, checkpoint and final publication.
`origins.py` revalidates original authority and foreground locks; `records.py`
admits pinned settlement without mutation. Native/parent resources, local
namespaces and development workspaces retain their separate guarded operations.
`staging.py` previews and retires only originally settled, unused staging.

Runtime [`input/`](../../src/batocera_gow/runtime/input/) owns root request and
lease admission, creator inspection locks, process receipts, device observations,
private stock-bus reads and persisted context observation. Complete legacy
broker, source/pidfd, shortcut generation, constructor grant, completion socket
and confined worker lifetimes have defining owners in that package.
`shortcut/client.py` is the fixed stock CLI target; `worker/stock.py` and
`worker/legacy.py` retain the installed worker roles. The independent
[`display/`](../../src/batocera_gow/runtime/display/) owners keep authenticated
X11 connections, resolution application, immutable producer modes and timing
defaults independent of diagnostic collection. Production
[`session/`](../../src/batocera_gow/runtime/session/) owns CLI/startup selection,
identity, marker-last userdata initialization, root handoff and legacy/LabWC
supervision. Environment, rules and privilege preparation borrow the session's
resource lifetime. Its native frontend keeps the stock command and optional
observer under one supervisor. Normal production imports do not initialize
probes; admitted diagnostic branches assemble their observers. Fixed installed
launcher paths are unchanged. The internal stock-details child uses
`-m batocera_gow.runtime.input.bus details`, with the same closed role and bounds.

Explicit diagnostic frontend capture and observation live under
`runtime/diagnostics/frontend/`. Its `input/inspection`, `input/keyboard`,
`input/receiver` and `input/transport` groups own their respective bounded
snapshots, source/control, consumer/scenario and destruction lifetimes.
`diagnostics/parent_input/` owns the installed parent consumer/session adapter.
The fixed launchers target those defining owners without old-module shims.
Parent driver selection uses `host/qualification/parent/cases.py`; retained readers also
admit the exact original saved node IDs without using them as live selectors.

Host `qualification/` separates exact build admission, case signatures, bounded
local/packaged checks and native device-free orchestration from CLI assembly.
`workflow.py` keeps phase barriers and final qualification publication;
`process.py` owns descendant settlement. The stdlib `parent/` driver keeps
resource admission, original root pins, supervised execution and saved recovery
distinct. Native frames and ordinary deployment ZIPs both carry its defining
owners without importing host configuration dependencies.

Production emulator definitions live under `runtime/emulators/`. DuckStation
keeps post-configgen renderer/visual selection separate from its installed
command. Xenia keeps the prefix/readiness lock and update admission separate
from the sole bounded command-process owner. The mounted-media library keeps
private selection records separate from discovery and host settings parsing.
Fixed launcher filenames and stock configuration assets remain unchanged.

Emulator diagnostics live under `runtime/diagnostics/emulators/`. The probe owns
launch and cleanup; borrowed feature collaborators define backend checks, pad
and stock chords, display/capture and private publication. Lifecycle transitions
and source-log adoption have separate owners. Checked renderer readers and the
Xenia bootstrap use the same defining evidence modules as installed consumers.
The fixed `emulator_probe.py` launcher enters `diagnostics.emulators.entrypoint`.

Device-free diagnostics live under `runtime/diagnostics/system/`. Setup borrows
production identity, state, loader and process owners; commands retain original
child exits, bounded output, natural waits and cleanup separately from retained
admission. Timing, Winebus and Windows SDL have independent scenario owners.
Local process/model tests live under
`tests/integration/local/runtime/diagnostics/system/`; they do not qualify a
stock interpreter, actual Wine or Windows devices.

Builder stock geometry, complete extraction and metadata-preserving layers live
under `builder/stock/`; `builder/additions/` owns compiled support and project-only
packaging. Snapshot capture, safe archive admission, additive parent protection
and saved-image verification have defining owners under `builder/inventory/`.
The command targets are `batocera_gow.builder.stock.commands` and
`batocera_gow.builder.inventory.cli`. Host dispatch explicitly selects the
builder interpreter and module, so a cached builder's former ENTRYPOINT cannot
select a removed source module. This does not rebuild or qualify that image.

Publication command assembly lives in `host/publication/cli.py`.
`operation.py` owns application immutable-first and alias sequencing; `stock/`
owns stock-base publication and scoped resume authority. `ghcr/` keeps exact
inputs, layer spooling, transfer and durable attempt checkpoints separate.
Ordinary deployment borrows `publication/commands.py` and `records.py`, not the
publication coordinator. Local tests under `tests/integration/local/publication/`
use only owned process models or explicitly selected loopback protocols.

Manual cleanup uses `scripts/cleanup.sh`, or the prepared interpreter with
`-B -m batocera_gow.host.cleanup`. The [maintained CLI](../../src/batocera_gow/host/cleanup.py)
does not synchronize uv: default preview creates no environment, bytecode,
output directory, lock or receipt. The [operator procedure](../../README.md#guarded-manual-cleanup)
describes category selection and fresh target/root authority. Its
[filesystem/protocol fixtures](../../tests/integration/local/cleanup/test_manual.py)
do not establish permission for live output/image retirement.

The same build-output and diagnostic owners run at admitted upload and local
integration preflight, with the selected inputs protected. The
[upload procedure](../../README.md#upload-an-exact-local-image-to-wolf) describes
the explicit Wolf image-retirement option, consuming-storage readmission and
interrupted scratch recovery. The
[delivery fixtures](../../tests/integration/local/native/delivery/)
exercise the command and capacity protocol with disposable inputs. They are
not measured Docker reclaim or live Wolf qualification.

On NixOS, explicitly select the supplied Nix Python3.14 through `UV_PYTHON` and set `UV_PYTHON_DOWNLOADS=never` before `uv sync --locked`. Default synchronization installs host and development groups. uv owns the project environment and lock, not OS Python. Synchronization writes `.venv` and uv caches; builds retain project-owned `cache/` downloads and `output/` staging/manifests, plus Docker/Nix managed storage. Do not copy that environment or host native extensions into Batocera. [Python3.14 compatibility research](../completed/specs/batocera-v44-upgrade/research/python314-host-tests.md) records why host3.14 selects Pillow12.0.0 while older interpreters retain11.0.0; other tool pins are unchanged.

Host `--env-file` selects a file explicitly. [HostSettings](../../src/batocera_gow/host/settings.py) snapshots CLI overrides, exported environment, selected file and safe defaults in that order without discovery, interpolation or `os.environ` mutation. Local-only commands do not need SSH configuration. Build, native CLI and native pytest inject Docker from the same resolved invocation snapshot, including explicitly selected file values. Remote commands require `BATOCERA_GOW_SSH_TARGET`; `BATOCERA_GOW_SSH_IDENTITY_FILE` is an optional path override, otherwise OpenSSH config/agent authentication applies. Configuration never grants remote authorization. ROM/BIOS source settings retain the existing read-only destinations and expose no private media in public evidence.

New [build records](../../src/batocera_gow/host/build/operation.py) use schema2, a unique build ID and the actual Docker image ID. Git revision and working-tree mode are descriptive metadata, not project-file fingerprints. Native preparation and publication select that image without comparing today's checkout to it. Official compressed checks and complete stock TAR byte/metadata comparison belong to stock-base creation. Ordinary builds reuse exact base proof, admit every added layer and inspect the actual loaded configuration and ordered layers. Bounded build declarations and `LICENSE` ship for compatibility and legal use, not as a host environment. [Ticket 08](../completed/specs/optional-image-debug/tickets/08-additive-image-layers.md) records project-only layer reuse, separate Windows support and the limits of both-release packaged smoke.

Normal builds serialize selection with an output lock and use fresh `output/gow-full-x86/attempt-*` staging. [Output promotion](../../src/batocera_gow/host/output/promotion.py) fsyncs verified archives and compact evidence before atomic canonical promotion. [Output retention](../../src/batocera_gow/host/output/retention.py) retains one locked intent, mutation, reconciliation and availability lifetime. The [read-only reference scanner](../../src/batocera_gow/host/output/references.py) inspects processes/threads, mappings, mount namespaces, loop backing files and all running/stopped container binds. Permission-limited local inspection may use its bounded isolated read-only helper. Incomplete visibility or deletion failure defers retention, not image verification.

Successful promotion also commits compact per-selection working roles. An
interrupted role update protects both the original selection and candidate;
staged dependency pointers are not current-use proof. The
[output cleanup fixtures](../../tests/integration/local/output/)
cover first cross-profile promotion, durable interruption and legacy-role
uncertainty without executing a build or deleting user output.

The reference scanner's `unknown use: read-only subprocess unavailable or timed out` disposition reports incomplete visibility, not proof of an active reader or a missed cleanup candidate. Failed-attempt payloads remain protected in that state. Do not infer deletion authority from build failure or relax the guard to obtain a one-output count.

The canonical build record's `evidence_root` binds stock inventory, runtime staging and preservation reports to that image. Superseded image indexes under `output/gow-full-x86/images/<config-sha256>.json` retain that selection. Native/qualification defaults derive stock/runtime paths from the selected build record; publication accepts `--build-manifest` too. Explicit overrides must match it. Legacy top-level stock/runtime files are not a current-image alias. `retention-report.json` and per-generation `artifact-availability.json` distinguish available and retired archives without deleting compact evidence or requiring another large archive per image.

Local tag promotion checks the actual existing Docker tag, not only the current build record. A different image or failed visibility refuses replacement. A retention/report-write failure after durable promotion returns nonzero and explicitly identifies the usable promoted selection; it does not mark that image failed or roll it back. Reports may be stale in this state, so do not infer complete retention from them.

Build profiles are explicit through `--profile batocera-v43.1-generic` or `--profile batocera-v44-v3`, with43.1 as default. Base creation accepts `--input-image` and verifies both pinned digests; ordinary builds instead require the selected exact verified base. Runtime source is shared while immutable selection and dependency records are profile-specific. `--builder-image` may select an already provisioned exact compiler image; validated `--windows-support` and `--parent-support` exports avoid needless recompilation. Normal images retain stock Python3.12 or3.14.5, without inheriting the builder's compiler or virtualenv.

The standard `.venv` uses Python3.14.0. Six installed entrypoints and local media/planning smokes have recorded proof. The final shared-source gate passed4814 tests with two recorded skips,81.00% independent application-line coverage and whole-project Ruff/check-format, strict mypy and Basedpyright. The [upgrade completion](../completed/specs/batocera-v44-upgrade/completion.md#verification) distinguishes host checks from separately qualified stock/native/operator outcomes. The earlier3515-test [host cutover](../completed/specs/batocera-v44-upgrade/research/development-verification-simplification.md) remains historical evidence, not a current native blocker. Docker's stock/builder interpreters and3.12 static source targets are unchanged.

Native pytest uses `--authorize-native`, `--native-authorized-target` and `--native-authorized-root` for explicit permission matching. Optional `--native-env-file` and `--native-project-root` select settings and inputs. Only the authorized execution fixture resolves the shared settings snapshot; collection stays inert. `tests/integration/wolf/conftest.py` delegates preparation to `batocera_gow.host.native.preparation.opening.open_native_session`. Its aggregate `session-report.json` preserves selected-case versus full-gate distinctions; passing a subset is not full migration acceptance.

A current `session-report.json` indexes compact case outcomes in manifest
order. Its `report_evidence` entries identify the original private case
reports. Keep both when reporting, reviewing or qualifying a run. The
case originals contain the observations and failure details; the index
does not duplicate them. Older embedded-report aggregates remain
historical and are not new acceptance evidence.

The shared selector interface uses `batocera-gow-native run SELECTOR...` and
read-only `list`/`report`. The [case manifest](../../src/batocera_gow/runtime/integration_cases.py)
defines runtime recipes, applicability and evidence. The installed
[dispatcher](../../src/batocera_gow/runtime/integration.py) runs those recipes.
The foreground owner commits bounded private context before effects. CLI
preparation retains its original failure in the actual private `run-context.json`
even before native preflight. Failed normal publication uses the same independent
`foreground-failure.json` publisher as NativeSession; console output identifies
an existing record or typed publication-unavailable facts without raw messages.
Early preparation and session handover share the same Artifacts/quota owner.
The selector CLI's default `--debug on` supersedes selected-file `GOW_DEBUG`;
explicit `--debug off` wins. Ordinary and SDK/session validation are unchanged.
Explicit `collect`/`cleanup --from-run` obtains fresh target/root permission,
refuses live owners and reconciles actual saved resources without resume, test
retry or success promotion. Interrupted SSH cleanup accepts an opt-in
`--recovery-timeout-seconds` of at most 120 seconds for the original run,
including helper reply and settlement. It skips unrelated history sweeps;
unknown visibility still protects resources. Omission preserves saved limits.
For a retained development snapshot after failed retirement, follow the
[retained-development recovery warning](../../tests/README.md#retained-development-recovery)
before generic cleanup; the larger timeout does not supply the missing guard.
Live development retirement and saved recovery compare the full opening and
closing Docker inventories. They ignore only permutations of complete
top-level `Mounts` records. A changed record or duplicate count, a difference
elsewhere in the inventory, or an incomplete reference scan still blocks
removal. The owner-only `reconciliation-resources.json` checkpoint can list
missing, added and changed container IDs, changed field paths and differences
in the shared binding. It omits field values, and the public summary stays
generic. The [development snapshot ticket](../completed/specs/optional-image-debug/tickets/06-development-snapshots.md#progress)
records the local and SSH development passes and the original-run recovery.
These results do not qualify a packaged image.
See [testing operations](../../tests/README.md) for scope and authorization.
`run all` executes afresh. `report --from-run … --require all` can instead
validate explicit original packaged cases with matching image and run context,
complete evidence and cleanup, and any required visual review. The
[integration workflow completion](../completed/specs/optional-image-debug/completion.md#verification)
records complete saved-case matrices on both exact ordinary builds. Neither
development runs nor a saved subset qualify a packaged image.

The owned v44 frontend diagnostic rejects a Wayland No Core capture
with a completely flat menu pane and samples again within the original
deadline. It keeps the first rejected frame as private failure evidence
if it cannot obtain a usable capture. A nonflat frame is still pending
visual review; it does not prove that the menu rendered correctly.

Live emulator polls recheck ownership and service health before renewing
the input lease. The renewal request checks the exact container and the
original evidence directory for a published final report. Bulk evidence
transfer follows completion or failure, outside the renewal path. A
terminal indication stops renewal but does not substitute for admitted
evidence or cleanup.

The same runner selects pinned stock contracts from the verified build:43.1/generic uses Python3.12/configgen/emulatorlauncher, while44/v3 uses Python3.14/batocera_launch/batocera-launch. Catalog totals, generator/plugin inputs, original launcher bytes, selected SDL libraries and actual shortcut declarations remain release-specific. Case qualifications identify the image/profile and build ID, not a runtime-source fingerprint. Preparation checks complete discovery and the configured embedded Pulse socket, validates logical routes with full server queries and pins Wolf's immutable container ID plus start time. Unrelated family activity is observed and preserved, not an idle-only gate; an owned namespace/home collision or infrastructure failure stops execution. Required media skips stay untested and cannot satisfy the full matrix. Preparation/API success alone never qualifies an image. Both final complete matrices and their native/input/mode/operator limits are recorded in [application state](app.md#published-releases).

Logical audio health uses the selected server's explicit default route and the
PULSE routes of running applications whose inspected socket mount reaches that
same server. Full `pactl --format=json` info, sink, source and module responses
establish configured names, null-sink/monitor roles, reciprocal routing, sample
format, channel map and unmuted nonzero channel volumes. Counts and numeric IDs
cannot substitute. RUNNING, IDLE and SUSPENDED are valid server endpoint states;
this does not prove heard client audio. The foreground runner binds routing
to the inspected owned container and confirms withdrawal at cleanup. If
separate Pulse queries straddle withdrawal, one fresh complete read can
confirm healthy audio after the owned container stops, even while Wolf
still lists the lobby. The lobby stays visible; cleanup must still prove
its absence.
For an exact non-default app whose module disappears between queries,
that recheck must also match the protected default, other routes, and
protected audio records from the original replies.

An original snapshot can show the owned container already exited while its
unselected sink and monitor still exist. The runner and saved admission
use the exact Docker exit receipt for that sample only, require a healthy
live route first, and still require independent final absence. An app route
that returns after exit refuses.
Saved admission compares protected routing and measured observations.
It admits the verified own-lobby lifecycle, endpoint
renumbering and `pactl info.client_index` bookkeeping, not unexplained
differences. A live
automation pass is not a saved preservation pass. Raw query bytes and derived
results remain separate. [Ticket 15](../completed/specs/optional-image-debug/tickets/15-pulse-preservation.md)
distinguishes the live and saved target cases from split-transition orderings
covered only by deterministic protocol tests.

The legacy input broker does not treat denied `/proc/<pid>/fd` metadata
as a candidate source. It still requires actual uinput identity, pinned
descriptor acquisition, and application credentials before publishing a
source. If a Wolf startup case exits before the collector can publish
its logs, use the exact owned container ID to find the original stderr
in the Docker logging driver's records; the host deadline alone does
not identify the startup failure.

Native setup requires a stock-verified selected build record and exact local immutable image. It never builds or falls back automatically. Preparation compares complete image configuration and ordered layer identity, reuses an exact resident image, or continuously streams configured Docker-save stdout through bounded gzip compression and SSH into Docker load. No local or remote image archive is retained. The raw and compressed streams each retain their 32 GiB ceiling. For cold delivery, save/compression and the concurrent remote load each have a 600-second cap within the unchanged 900-second whole-transfer ceiling. Actual sent/consumed bytes, exits, EOF and descendant settlement must agree. The checked helper ships with the existing isolated qualification subreaper; no second runner, registry round trip or root command endpoint is introduced. Original private failures survive secondary cleanup errors.

Capacity admission observes actual consuming filesystems, available writer bytes/inodes, mount identity and quota policy. It groups simultaneous allocations by storage identity and checks serial phase peaks separately. Local evidence/export, remote disposable state, Docker data/temp paths and a separate image store are not interchangeable. Unknown or inaccessible storage, quotas, daemon endpoint/writer mapping or memory allowance refuses; unsupported storage is not assumed unlimited. Existing stronger caller floors remain. Disk reserves are4GiB/4096 inodes per filesystem. Preparation admits8GiB disposable growth,256MiB collection overlap and64MiB source-log memory; absent-image load uses conservative bounded expansion allocations, not compressed size or logical Docker Size. Resident reuse adds no absent-image load allocation. No refusal authorizes eviction.

The invocation envelope is `--image-byte-limit BYTES`, or
`BATOCERA_GOW_IMAGE_BYTE_LIMIT` when the CLI option is absent.
`NativeConfig.image_byte_limit` exposes the same SDK contract. It defaults to
32GiB and accepts only positive integers no greater than that ceiling. Sender
raw/compressed counters, receiver wire/decompressed counters and export/load
demands retain the same selected value. A smaller envelope does not waive
capacity admission or permit retries.

Stream admission requires uncompressed sparse-free TAR layers and exactly one
legacy Docker load manifest naming those admitted layers. Selected uncompressed
DiffID blob paths are supported; arbitrary compressed OCI layers, sparse
extensions and unknown layouts refuse. Each end validates before forwarding the
archive terminator. Existing selected-image preservation/producer evidence is
reused without another stock-body scan or custom archive hash. Load admission
keeps its existing coexistence factors and inode floors, then charges data
rounding and metadata using observed filesystem allocation geometry. Missing
geometry refuses; byte-envelope selection cannot lower independent
state/log/memory floors or filesystem reserves.

The [Wolf upload launcher](../../README.md#upload-an-exact-local-image-to-wolf)
uses `batocera-gow-native prepare-image` to select one exact build and prepare
it without opening a Wolf session. The
[beta registration launcher](../../README.md#register-a-current-v44-beta-copy)
uses the existing `batocera-gow-remote --local --register-copy` transaction for
an already resident image. Neither launcher implements its own SSH protocol.

Maintained Python callers can select `open_native_session(..., session_required=False)` or an image-only `NativeConfig`. Device-free system cases use the same owned allocation, fixed installed dispatcher, original container ID/start epoch, stopped-writer collection and explicit cleanup without Wolf, devices or media. Session cases still refuse image-only admission. Default session preparation retains real Wolf, display/input/audio and case requirements. Source-log EOF requires ended original writer pidfds and settled authenticated creator/adoption coverage; unrelated same-UID processes are not scanned. Unreadable owned branches fail acquisition while retaining bounded original samples. The maintained launcher has verified [one cold v44 upload on Wolf](../completed/specs/optional-image-debug/research/ticket04-v44-delivery-deadline.md#verified-cold-v44-delivery). Delivery proof does not establish beta activation or runtime qualification.

Use `batocera-gow-native run system/packaged-runtime
system/userdata-lifecycle system/userdata-refusals
system/configuration-refusals` with the exact image's normal build
and stock manifests. These installed checks verify stock Python,
loader and dependencies, startup commands, fresh userdata and
reentry, and refusals under deliberate private faults. The v44
configuration case also checks refusal of the legacy session backend.
The probe uses disposable userdata and checks declared protected
paths and links, not every file a real user might keep. Its command
record distinguishes original process exit and stream EOF from
observations after cleanup.

`system/winebus-lifecycle` checks actual stock Wine against the same
disposable prefix at fresh, warm and cold readiness. It waits for
owned Wine children to settle before checking cold readiness.
The `system/winebus/refusal` group checks structural damage, update
state and live registry policy in separate disposable cases. These
checks do not repair a production prefix, start Xenia Canary, or
prove controller delivery or gameplay.

The installed Windows SDL controls use the same device-free adapter and
the ordinary image's packaged observer. `system/windows-sdl/virtual`
requires an in-process SDL controller and ordered raw/mapped samples.
`system/windows-sdl/empty` attaches none and requires an intentionally
empty summary and exit 2. Both require the original Wine exit and stdout
and stderr EOF separately from owned settlement. The corrected 43.1 and
44 images passed both controls under stock Wine. [Ticket 11](../completed/specs/optional-image-debug/tickets/11-system-windows-sdl.md#progress)
records the exact results; the [test guide](../../tests/README.md#windows-sdl-controller-diagnostic)
has invocation and compiled-support instructions. These controls do not
exercise Winebus discovery, physical input forwarding or Xenia first use.

The foreground runner retains a case's original scenario failure before
collecting more diagnostics. A later read-only collection failure does not
replace it. Saved verification matches the later failure to the original case
and cleanup operation. The case stays failed; shared ownership, Pulse and
cleanup proof still have to pass independently.

During a native full-frontend keyboard case, the runner renews the active
input lease between the ownership snapshot and live evidence collection.
Those are separate foreground exchanges and can otherwise outlast one
grant. This does not lengthen a lease or the scenario deadline. A holder
that loses its grant still exits and requires a new case.

For a parent-input case, use its exact `parent-case-report.json` path as
a `report --from-run` input. This contributes only the named case, after
the reader verifies its binding and the owning session's shared proof.
When run selections differ, composition permits extra stock inspection
entries only for those selected scenarios. Inspected shared entries and
other declared dependencies must still agree.

The session/qualification preparation envelope exposes only allowlisted image/outcome, byte counts, exits, EOF, settlement and typed refusal facts. Exact consuming paths, original messages, full image configuration and bounded original stream bytes remain in the owner-only `image-preparation-private.json` record and private ownership requests. Base64 is not redaction; those encoded samples do not enter the shareable envelope.

For a failed stream, the private record separates sender source waits, SSH
backpressure, parsing and compression from available receiver decode/load
facts. Both clocks are host-local. Use durations, not timestamp subtraction
across hosts. If the original response is lost, the host tries to retain the
receiver's owned receipt before deleting transfer state. An unresolved read,
settlement or private publication retains the transfer and reservation for
explicit reconciliation. Local SSH stdin writes do not prove remote receipt.

Historical release-aware [ticket03](../completed/specs/batocera-v44-upgrade/tickets/03-release-aware-qualification.md) exercised packaged stock APIs and exact-image reuse. Its cold chunk transfer exceeded900seconds and cleaned both owned allocations; that failed path remains unqualified on the observed connection. A separately authorized bounded Docker-save/gzip/SSH/load experiment supplied the exact input, with actual pipeline exits/metadata verified; reuse preparation then passed. This was not an automatic fallback or deadline change. That03 checkpoint ran no frontend/emulator cases. Subsequent normal-image startup, input, emulator, mode and operator gates are now complete for the exact images in the [delivery record](../completed/specs/batocera-v44-upgrade/completion.md); historical partial evidence is not substituted for those results.

`batocera-gow-qualify` is the full-image gate: selected immutable-image/preservation validation, configured full local-safe behavioral pytest, packaged stock checks, required native44 parent-input checks and the maintained full serial native session. Local behavior runs without coverage instrumentation or report receipts. [Python test policy](../standards/python.md#optional-application-coverage) owns optional reporting; unavailable reports cannot alter the behavioral verdict. Parent-input checks require the authorized remote target, exact normal candidate, stock interpreter and real Wolf/LabWC/native/Xwayland consumers. Missing required receipts, required skips or consumer source/helper overlays are nonpassing.43.1 has its own complete legacy runtime/input qualification. Packaged checks use stock production modules in an owned networkless image container, not host code. Changed source remains in whole-project lint/type/docstring scope.

Explicit native opt-in and exact target/root authorization remain independent of one resolved `HostSettings` snapshot. Missing or failed required checks stop later phases. Private qualification reports retain actual image/build outcomes, reused preservation evidence, media skips and owned cleanup. The [procedure](../../tests/README.md#full-image-qualification) owns flags and prerequisites. The earlier full qualifier passed; subsequent native pytest passed12 tests with one no-media skip. These historical results do not qualify later source changes or imply publication, deployment, registry, beta-profile or service authorization. [Modernization delivery](../completed/specs/repository-modernization/completion.md) records that earlier scope.

The first published44 worktree image and original43 legacy receipt cannot pass committed-only/modern-schema automated preparation. That exact first-promotion path is explicitly deferred, not delivered. Genuine receipt and immutable registry/config recovery pass without converting evidence or weakening guards; [current release records](app.md#published-releases) own the operational exception.

The [pre-commit configuration](../../.pre-commit-config.yaml) selects Ruff fixes/formatting, whole-project strict mypy and Basedpyright error checks, plugin-free Prettier, Alejandra, check-only Statix/deadnix and ordinary Yelp detect-secrets with the reviewed [.secrets.baseline](../../.secrets.baseline). The inactive frontend hook is removed. No frontend application or managed NixOS host is present. Tests, coverage, builds, SSH and native suites stay outside hooks.

The standalone Windows SDL diagnostic has scoped [clangd configuration](../../.clangd), separate from Python's Basedpyright configuration. Its [editor setup helper](../../scripts/setup-windows-sdl-probe-editor.sh) exports the existing diagnostic builder's CMake command and matching SDL/generated/MinGW headers to ignored `output/windows-sdl-probe-editor/`. No Linux SDL include-path workaround or diagnostic suppression is used. The setup and generated files do not alter canonical Batocera build inputs; [the testing guide](../../tests/README.md#windows-sdl-controller-diagnostic) owns invocation, refresh and cleanup.

The runtime package separates production integration from the four explicit probes in [`runtime/diagnostics/`](../../src/batocera_gow/runtime/diagnostics/). Installed probe launcher names remain stable. The fixed `stock_shortcut_service.py` and `stock_shortcut_worker.py` launchers target production `input.shortcut.client` and `input.worker.stock`. Normal startup checks configuration, required devices, state ownership and lifecycle prerequisites; it no longer executes hook admission self-tests or raw-input denial exercises. Explicit unit/integration diagnostics retain behavioral checks. [Cutover findings and observed verification](../completed/specs/batocera-v44-upgrade/research/development-verification-simplification.md) distinguish source/local smoke from packaged/native acceptance.

## Installed cutover verification

This section records the historical repository-modernization cutover. Its fingerprints, counts and manual-cleanup statements are not the current release contract; the current hash-free project provenance, automatic safe retention and qualified43/44 outcomes are described above.

At the repository-modernization cutover, complete local application measurement passed2,061 tests with11 prerequisite skips. Independent complete-source line coverage passed9,885/12,236 lines (80.79%) across53 modules with zero exclusions; branch coverage was2,891/3,780 (76.48%), with no branch floor. Historical/native measurements were not merged. Consumer regressions rejected unaudited, changed and late fragments instead of silently losing them. The historical empty fragment's producer remained unidentified and was not retrospectively accepted.

The final complete recheck passed the same2,061 tests and11 skips with unchanged line coverage. Causal controls reproduced interrupted lazy Coverage initialization in forcibly killed synthetic helpers; only those stdlib fixtures gained existing `-S` isolation. Real application payloads and SSH adapters remained measured. Earlier refused measurements remained failed; reproducing the mechanism did not identify the historical empty fragment's owner. Whole-source/static hooks passed with unchanged reviewed secret-candidate classifications. [Modernization delivery](../completed/specs/repository-modernization/completion.md) preserves the results and limits; they establish neither universal stability nor client coverage.

Local process-identity regressions wait for a readiness signal from the fixture before checking its command line. A live pidfd does not prove that Linux has finished publishing the new command line during exec. The fixture handshake removes that startup race without retries or sleeps; production executable and argument matching remains exact and fail-closed.

Local review repaired uncertain allocation cleanup accounting, injected snapshot-selected Docker throughout native consumers and the installed packaging child, and retained the first PSX selection across independent renderer cases. Combined media-validation/teardown failures retain reservations before fallible capture processing. Receiver context pinning now compares actual stock evdev codes for equivalent event aliases while preserving context/action names, chord order, scalar/list distinctions and command bytes. Later ownership checks still require the exact written inode and bytes. The earlier repaired image passed the normal full saved-layer inventory gate and actual packaged-stock CLI alias/restoration, import, resource and SDL/Wine loader checks without source injection, followed by native, local, static and coverage qualification. Those point-in-time results precede the host load-deadline repair. [Ticket04](../completed/specs/repository-modernization/tickets/04-whole-outcome-verification.md#what-to-build) retains exact identities, current qualification, historical failures and diagnostic limits.

The recorder-free normal build passed full saved-layer preservation and promotion, retaining112,729 stock paths and21,813 additions. Noneditable wheel consumers, matching-source disk/archive/load/save fixtures,84 stock-backed mounted-runtime tests and builder interpreter/module-origin proof passed. The full installed qualifier and separately authorized native pytest retry passed frontend/five-receiver cases and six eligible emulator variants; Mega Drive remained untested for absent media. Independent review confirmed owned-container/state absence and unchanged Wolf configuration/services. An earlier Atari failure remained failed: the retry selected different media and demonstrated neither its cause nor a repair. [Ticket04](../completed/specs/repository-modernization/tickets/04-whole-outcome-verification.md#what-to-build) owns the historical integrated results and scope limits. Cleanup was manual at that cutover, before current automatic safe retention.

At that historical cutover, mandatory all-files hooks and the complete explicit maintained-file supplement passed; the supplement passed unchanged twice. Whole-project Ruff check, format check and strict mypy also passed independently. Every applicable hook passed, including ordinary Yelp with unchanged reviewed candidate identities/classifications. [Ticket03](../completed/specs/repository-modernization/tickets/03-hooks-and-secret-prevention.md) retains review dispositions and [ticket04](../completed/specs/repository-modernization/tickets/04-whole-outcome-verification.md#what-to-build) owns that integrated evidence. Current qualification/gates are linked above. No hooks were installed; passing the secret gate is not a secret-free guarantee.

## Local hook setup and executable supply

Synchronize the locked project before checking files. `uv run --frozen --no-sync pre-commit run --all-files` supplies the project environment on PATH without synchronizing during the check. The mypy hook likewise uses `uv run --frozen --no-sync mypy` and checks the configured complete source set with synchronized dependencies and stubs, not only staged filenames. Its explicit empty `args` replaces the mirror's default blanket missing-import waiver. Ruff uses safe fixes and formatting under the root policy. Review automatic changes before rerunning checks.

### Basedpyright CLI and Zed

The locked development dependency pins Basedpyright to 1.40.2, matching the installed Zed language server. Root `[tool.basedpyright]` selects `src`, `tests`, `build-assets` and `scripts`, Python 3.12, Linux and the project `.venv`. Strict mypy remains unchanged. The [upstream configuration reference](https://docs.basedpyright.com/v1.40.2/configuration/config-files/) documents shared TOML configuration, environment selection and diagnostic categories. Open the repository root in Zed so its Basedpyright server reads that configuration and resolves the synchronized environment. A separate `pyrightconfig.json` takes precedence over TOML; do not introduce one that silently replaces these settings.

`typeCheckingMode = "recommended"` enables recommended diagnostics in the editor and CLI. `reportPrivateUsage` is an error, so access to private module or class internals can block a commit. With `failOnWarnings = false`, warnings remain visible in Zed but do not block commits. No diagnostic baseline or maintained-file exclusions are used.

Missing-attribute warnings (`reportUnannotatedClassAttribute`) are fixed with explicit attribute types, including assignments from typed constructor parameters. For example, [ProjectPaths](../../src/batocera_gow/host/common.py) declares its resolved root as `Path` and optional deployment root as `str | None`. Attribute types must allow their actual later assignments and inherited contracts. Classes are not marked `@final` merely to silence this warning; inheritance and runtime behavior stay unchanged.

The ctypes layout annotations preserve the complete inherited `_fields_` contract, including bitfield entries. A private stub or external ABI reference that cannot use a public contract needs a rule-specific exception at the access, with the reason documented in code.

The local system-language hook runs `uv run --frozen --no-sync basedpyright --level error` against the complete configured project, regardless of staged filenames. `--level error` hides warning diagnostics in commit output without disabling error checks or changing editor diagnostics. Run the CLI without that option to inspect warnings. Both `pass_filenames = false` and `always_run = true` matter. It uses the synchronized lock rather than another isolated checker environment. Upstream documents the [Python-package CLI](https://docs.basedpyright.com/v1.40.2/installation/command-line-and-language-server/) and [pre-commit integration](https://docs.basedpyright.com/v1.31.0/installation/pre-commit%20hook/); this project uses a local hook to share its pinned dependencies with strict mypy.

For this checkout's existing Nix Python environment, synchronize without managed interpreter downloads:

```sh
UV_PYTHON_DOWNLOADS=never uv sync --locked --python .venv/bin/python
```

The Python package supplies its own Node through `nodejs-wheel-binaries`. The synchronized bundled Node 24.19.0 successfully reported its version on this NixOS host; no system-Node substitution, installed-package patch or global package installation was needed. This is executable startup evidence only, not a type-check result. [Node wheel upstream](https://github.com/njzjz/nodejs-wheel#available-builds) lists its Linux runtime requirements. A functional system `node` on PATH alone does not replace the Python launcher's bundled executable. If that executable cannot start on another host, report the runtime prerequisite rather than disguising the failure; upstream also documents native Nix and npm installation alternatives.

Run the whole-project error gate after synchronization:

```sh
uv run --frozen --no-sync basedpyright
```

### Executable versions

| Executable     | Selected version | Supply                                                                                                  |
| -------------- | ---------------- | ------------------------------------------------------------------------------------------------------- |
| pre-commit     | 4.5.1            | Locked root `dev` group                                                                                 |
| Ruff           | 0.17.0           | Locked root `dev` group and matching immutable hook revision; hook-managed Python 3.12 environment      |
| mypy           | 2.4.0            | Locked root `dev` group; system hook intentionally uses the synchronized project                        |
| Basedpyright   | 1.40.2           | Locked root `dev` group; local system hook uses the synchronized project and bundled Node               |
| Prettier       | 3.9.10           | Immutable mirror revision declares `prettier@3.9.10`; pre-commit creates a plugin-free Node environment |
| Node           | 24.11.1          | Existing Nix system executable used by the Prettier environment's `language_version: system`            |
| Alejandra      | 4.0.0            | Existing Nix system executable, matching the immutable hook revision                                    |
| Statix         | 0.5.8            | Existing Nix system executable                                                                          |
| deadnix        | 1.2.1            | Existing Nix system executable                                                                          |
| detect-secrets | 1.5.0            | Locked root `dev` group with upstream `gibberish` extra; ordinary system-language Yelp `v1.5.0` hook    |
| uv             | 0.7.22           | Existing Nix system executable for host dependency and check commands                                   |

The Nix tools must already be on PATH at the listed versions. This setup does not install packages globally or change host configuration. A system-language hook revision does not supply its binary. Prettier is different: the mirror uses Node language and provisions its exact package inside pre-commit's cache. The host's standalone Prettier 3.5.3 is not the hook executable. No Prettier plugins or frontend dependencies are selected.

The existing Nix tool binaries resolve to these observed store packages: `alejandra-4.0.0`, `statix-0.5.8` and `deadnix-1.2.1`. Pre-commit stores its isolated Ruff and Prettier environments under its user cache. Initial environment preparation may download reviewed pinned packages; normal checks do not launch project downloads or builds. The optional developer environment is separate from runtime `build-assets/bridge.nix`; no root flake is required.

```sh
# After explicit Nix Python selection and uv sync --locked from README.
uv run --frozen --no-sync pre-commit --version
uv run --frozen --no-sync ruff --version
uv run --frozen --no-sync mypy --version
uv run --frozen --no-sync detect-secrets --version
node --version
alejandra --version
statix --version
deadnix --version
uv run --frozen --no-sync pre-commit run --all-files
```

Running hooks and installing commit hooks are different actions. No `pre-commit install` ran. The current checkout's Git metadata, index, branches and commits remain protected. Git-based `--all-files` does not include untracked additions; final cutover verification also supplies maintained added paths explicitly or uses the authorized disposable independent verification checkout. The [integration workflow completion](../completed/specs/optional-image-debug/completion.md#verification) records its tracked and explicit-addition results. Checks can format files, and first use can populate user caches, but do not authorize Git changes, builds, SSH, publication or deployment.

### Secret review and baseline maintenance

Execution-time primary release checks observed Yelp [latest stable GitHub release](https://api.github.com/repos/Yelp/detect-secrets/releases/latest) `v1.5.0`, published 2024-05-06, with `draft: false` and `prerelease: false`; [PyPI metadata](https://pypi.org/pypi/detect-secrets/json) also reported non-yanked 1.5.0. The accepted Yelp revision is a stable release tag, not an immutable commit. Other remote hooks retain reviewed immutable revisions. <!-- pragma: allowlist secret -->

The ordinary [upstream hook](https://github.com/Yelp/detect-secrets/blob/v1.5.0/.pre-commit-hooks.yaml) runs `detect-secrets-hook --baseline .secrets.baseline`. There is no custom detector, verification-policy override, history scan or added CI scope. Upstream default verification can make candidate-validation network requests. Treat candidate values as private during both scanning and audit; do not paste them into logs, tickets or chat.

This hook uses `require_serial: true`: each invocation may update the same baseline. Pre-commit's concurrent filename batches otherwise overwrite one another's line-number corrections and stale-entry removals. Serial execution preserves the ordinary upstream detector, filters and failure behavior; it does not suppress findings.

The locked `detect-secrets[gibberish]==1.5.0` development dependency includes upstream's optional `gibberish-detector` package. `uv sync --locked` installs it for the baseline's configured `detect_secrets.filters.gibberish.should_exclude_secret` filter at limit `3.7`. Keep the extra when synchronizing or changing dependencies; the baseline's detector settings and reviewed classifications are unchanged. This dependency setup is not a fresh secret-scan result.

Reviewed false positives in Python and YAML use `# pragma: allowlist secret` on the candidate line or a standalone `# pragma: allowlist nextline secret` immediately before it. Markdown uses an HTML comment. These exceptions suppress the annotated line even if its value changes, so review later edits carefully. JSON does not support comments; its reviewed exceptions remain in `.secrets.baseline`.

Baseline regeneration is a private review operation, not an automatic fix for a failing hook. Use upstream `detect-secrets scan` with the intended maintained-file scope, keep output private until reviewed, and inspect each candidate locally. Remove/remediate genuine credentials and resolve necessary revocation/rotation before declaring the gate complete. Only factually reviewed false positives belong in the baseline. The upstream `detect-secrets audit` interface labels those dispositions; avoid recording its candidate-bearing terminal output. Re-run the ordinary hook after review.

Preserve ignored `.env`, keys and private evidence. Do not force-add them for a scan or copy them into the baseline. A baseline stores hashes and locations rather than candidate plaintext, but that does not make it credential remediation. A passing hook provides no secret-free guarantee, history coverage or automatic personal-metadata removal.

Initial private review scanned 257 existing maintained tracked/untracked files selected without ignored output, caches, the virtual environment, dotenv files or key paths. It found 34 candidates across 14 files. Each received a factual false-positive disposition: public hook/source revisions and stock/catalog/launcher/media integrity digests; synthetic dotenv and udev records; explicit privacy-test markers; and public release-metadata prose. The baseline originally recorded those individual hashes/locations as reviewed false positives, without broad file or detector exclusions. No genuine credential or rotation requirement was identified in this reviewed candidate set. That statement is bounded to these findings, not a secret-cleanliness claim.

The later ticket02 test additions produced nine more candidates in four local integration test files. Individual context review classified all nine as false positives: fixture-content and empty-runner digests, a synthetic controller GUID, synthetic Docker case and Xauthority-path assignments, explicit privacy markers and a public pinned source revision. That historical baseline contained 43 findings across 18 files; the initial 34/14 counts above are unchanged. No genuine credential or rotation requirement was identified in this incremental set. The [hook ticket](../completed/specs/repository-modernization/tickets/03-hooks-and-secret-prevention.md#what-to-build) records the review dispositions and focused check evidence. This review does not cover every supplemental path or replace the coordinator's final integrated gates.

The release-aware build input change adds three individually reviewed JSON
baseline entries: the official43.1 compressed SHA-256 and official44-v3
compressed SHA-256/MD5. They are public artifact-integrity values, not credentials;
the existing MD5 and upstream43.1 source revision entries remain. No detector,
verification policy or file exclusion is weakened.

Isolated nonsecret fixtures exercised the actual1.5.0 hook entry point. A marker absent from the repository baseline blocked with exit1; the same reviewed illustrative marker passed its isolated baseline with exit0; a different new marker still blocked with exit1. The configured Yelp pre-commit hook also blocked the new marker when explicitly selected. No real credentials or candidate-bearing output were saved. The coordinator subsequently observed stable all-files and supplemental acceptance; the [hook ticket](../completed/specs/repository-modernization/tickets/03-hooks-and-secret-prevention.md) preserves the historical review scope.

## Python code-line inventory

The standalone checker accepts explicit Python filenames without activating a
hook or importing the application:

```sh
uv run --frozen --no-sync python -B scripts/check_python_code_lines.py src/batocera_gow/__init__.py
find src tests -type f -name '*.py' -exec .venv/bin/python -B scripts/check_python_code_lines.py {} +
```

The filesystem inventory includes untracked additions. Each file over 500 code
lines is reported with its path and count. Over-limit, unreadable and unparsable
inputs produce a failing exit status. Blank lines, comment-only lines and actual
module, class, function and async-function docstrings do not count. Other syntax
on a docstring line still counts, as do nonblank lines of ordinary multiline
literals, including comment-looking string data.

The blocking `python-code-lines` local hook runs after Ruff formatting and
receives only selected Python filenames under `src/` and `tests/`. It uses the
same checker and 500-code-line cap, without exemptions or a recursive scan:

```sh
uv run --frozen --no-sync pre-commit run python-code-lines --files src/batocera_gow/__init__.py
uv run --frozen --no-sync pre-commit run python-code-lines --all-files
```

The all-files hook selects tracked paths only. Run the direct filesystem
inventory above for complete coverage, including newly added paths. Hook
configuration alone is not compliance evidence. The enforced cap is separate
from the [Python standard's responsibility review](../standards/python.md#modules-and-packages),
which still applies to files below the cap. Running these commands does not
install commit hooks.

The [Python structure completion](../completed/specs/python-structure/completion.md) records the final inventory, the configured hook's pass and fail checks, and the installed checks for the reorganized package and tests.

## Historical application verification

These results describe the old layout and its exact source/image records. They neither qualify the installed cutover nor supply modernization exceptions.

The all-files execution recorded in [repository-guidance ticket 01](../completed/specs/repository-guidance/tickets/01-reconcile-standards-and-tooling.md) failed Python and Nix checks and applied automatic fixes/formatting. It did not establish compliance, stable reviewed fixes or runtime correctness. Git-tracked selection also does not guarantee coverage of untracked additions.

During Wolf integration, `uv pip` installed pytest 8.4.2 and coverage.py 7.17.0 into the ignored `.venv` using the supplied Python 3.12.12, with managed interpreter downloads disabled. That historical setup preceded root project/lock adoption.

The final old-layout integrated host verification passed **1,121 tests,11 skipped** under branch-enabled coverage. Its complete-source measurement was **40.99% application line coverage:3,452 covered/8,422 executable lines across all27 application files**, including unexecuted runtime modules. Source roots were the old experiment directory and its flat runtime directory; only tests were omitted. Coverage.py's default rules excluded39 lines; no project exclusions were added. Subprocess smoke and native/container execution were separate proof, not merged coverage. The [Wolf-integration delivery record](../completed/specs/wolf-integration/completion.md) retains the accepted shortfall and verification limits.

Wolf-integration ticket 07's changed files and new `native_matrix.py` passed configured hooks without suppression. Explicit all-operational-file checks covered 52 Python files, including untracked additions. Mandatory all-files verification remained at **50 Ruff findings, 1,843 mypy errors in 29 pre-existing files and four Statix W04 warnings**, with all formatters passing unchanged. The approved existing-file exception did not establish repository-wide compliance or apply to new files. The full native regression and six-case expanded replay passed on the unchanged packaged image; [application state](app.md) records their provenance and proof limits. [Integration delivery](../completed/specs/wolf-integration/completion.md) retains whole-outcome verification and accepted limits.

The operator's coverage exception applied only to that bounded Wolf-integration spec. Its measured shortfall remains visible, not historical coverage compliance. Modernization subsequently required and delivered its independent80% application-line gate; those completed contracts and results retain their original meaning. Current behavior-based acceptance and optional reporting follow [Python test policy](../standards/python.md#optional-application-coverage), without a numerical floor or report-receipt dependency.

## Attributed template verification

The retained [template delivery record](../completed/specs/template-standards-and-workflow/completion.md) and [whole-spec ticket](../completed/specs/template-standards-and-workflow/tickets/07-whole-spec-verification.md) record ProjectTemplate exercises, not checks against this application. Their Python coverage utility regressions, React/ESLint/Vitest fixtures, eight hooks and x86_64-linux flake checks remain historical evidence with their original platform and scenario limits. They establish no application coverage, passing hooks, remote health or credential-scan result here.

The inactive React standard has been removed from active application standards. Historical template frontend exercises are not an instruction to install frontend tooling.
