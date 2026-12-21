# 04: Maintain direct image delivery and consuming-storage admission

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Extend `NativeSession.prepare`, existing SSH transport and `native_remote.py` with resident exact-image reuse or one maintained Docker-save/compress/SSH-load path. Preserve complete config/ordered-layer verification, every pipeline exit, original errors and owned transfer cleanup. Replace private transfer drivers, not the orchestration framework.

Resolve actual local export/evidence/staging and remote image-store/backend/daemon temporary filesystems. Admit available effective-writer bytes/inodes, quota, applicable reserve and phase coexistence; group allocations sharing storage. Include source-log/tmpfs/collection allocations when requested by consuming callers. Keep the 900-second and 32 GiB ceilings; cap save/compression and remote load at 600 seconds each within the existing whole deadline, for cold full-image delivery only. Wire size or Wolf-root free space is not capacity proof.

Required inputs are an exact selected image/build record, configured Docker/SSH settings and fresh scoped authority for live delivery. Separate session-specific preparation from device-free image preparation, including allocation/discovery currently derived from frontend cases. [Implementation boundaries](../research/implementation-boundaries.md#direct-final-image-delivery-is-a-maintained-operation) describe the existing owners. Recheck actual input availability before execution.

Completion: exact cold delivery, resident reuse, scoped failure controls and the final all-files gate are verified. Persistent beta registration is not part of this ticket. The disposable native runner did not edit TOML or restart Wolf.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contract: [direct delivery and resource authority](../spec.md#direct-delivery-and-resource-authority).

- [x] The exact resident image is reused without save or transfer.
- [x] A cold v44 transfer uses the maintained save/compress/SSH-load path and independently confirms full loaded configuration and ordered layers on the intended target.
- [x] Cold save/compression and remote load each have at most 600 seconds within the 900-second whole operation, with a stream ceiling of 32 GiB. Resident reuse does not acquire cold-stream budgets.
- [x] Independent pipeline exits and required completion/settlement facts are checked. Transfer failure, timeout, identity mismatch and partial cleanup retain original and secondary facts without retries or candidate GHCR publication.
- [x] Device-free preparation and its owned-resource lifecycle need Docker, image and declared state, not Wolf, render, audio, input or media. Session routes retain their actual prerequisites.
- [x] Actual consuming Docker and temporary storage byte/inode and effective-writer quota shortfalls refuse before streaming even if wire allowance or Wolf-root space would fit. Unknown visibility does not imply capacity.
- [x] Shared versus separate storage, load/archive coexistence, source-log/tmpfs and collection peaks preserve applicable reserves; exact resident reuse excludes new-load allocation. A capacity refusal never grants eviction authority.
- [x] Focused process/remote controls and the recorded cold delivery demonstrate preparation without another tuning transfer; operations docs state the limits.
- [x] The final local all-files gate passes with the reviewed secrets baseline. No beta registration, service validation or additional upload is necessary for this gate.

## Blocked by

None.

## Progress

### 2026-12-04 08:00 UTC

The maintained code now has continuous bounded delivery, complete image identity comparison, image-only configuration/preparation/cleanup, actual consuming-storage admission and the existing subreaper's streaming client. Dedicated ownership and entered/settled records protect unresolved transfers; original failure facts remain separate from cleanup and publication errors. Preparation operations and limits are documented in tooling and the testing guide.

The first focused batch failed:87 passed and21 failed. The installed native help command returned0. Failures exposed fixture execution through a short interpreter symlink that lost the host package installation, request-derived synthetic image metadata, and missing stock admission inputs. The fixtures now use the qualified interpreter, independently fixed selected-image facts and complete required stock entries. Production admission was not weakened. A tiny direct protocol diagnostic consumed20,480 original TAR bytes and568 gzip bytes with zero exits, EOF and owned closure; this was a local fixture, not Docker or remote residency proof.

The corrected process/preparation/transfer batch, including existing SystemProcesses descendant and I/O callers, passed119 tests in34.93 seconds at08:09 UTC (`/tmp/gow-image-fixed-1YS9QG`). The installed native help command returned0. These are local code/protocol observations only.

### 2026-12-04 08:36 UTC

Final local delivery/transfer proof passed77 tests in21.63 seconds (`/tmp/gow-image-private-fcaRYv`). Actual tiny TAR producer/compressor/receiver/load processes cover bounded input settlement, generated-versus-delivered bytes, every exit/EOF, exact config and ordered layers, early receiver success, truncation, stage/absolute deadlines and escaped-descendant closure at all three external boundaries. Real helper entered/settled receipts prevent uncertain owned-state removal. Device-free preparation uses the public maintained configuration/open seam without synthetic device fields. Actual consuming-filesystem fixtures cover phase grouping, byte/inode limits, quota/unknown refusals and tmpfs-memory admission.

The qualifier's four reported privacy failures were corrected at the preparation envelope, not waived: public output now has explicit allowlisted outcome/byte/exit/EOF/settlement/class/errno/fixed-code facts. Complete bounded raw storage identities, original messages and stdout/stderr samples remain in owner-only `image-preparation-private.json`. Actual successful and failed streams emit a synthetic private stderr/path marker; the tests prove it and its base64 representation absent from public output while preserving the originals privately. Shared Images/SessionWorld fixtures and04 source are handed off; the coordinator owns the four final qualifier caller reruns.

Additional actual root-helper cleanup/caller proof yielded99 passes and19 failures in43.98 seconds (`/tmp/gow-image-state-428X9S`). The failures were all the same existing text-only stdin adapter incompatible with the maintained binary/control reader. Migrating that actual legacy public-integrity caller to binary stdin preserved its assertions: all19 corrected cases passed in13.96 seconds (`/tmp/gow-image-protocol-fixed-3IJysw`). The passing cleanup cases include a foreign container consuming a descendant bind of owned state: deletion is refused and data remains. No production Docker, real SSH, target mutation or large-image tuning transfer was performed.

Resume: complete the coordinator's shared/static/review gate, then obtain explicit fresh target authority and perform one exact selected-image absent-resident delivery with the documented limits and actual storage observations. Keep all live-dependent acceptance unchecked until that evidence exists; do not infer residency from the selected manifest or local fixtures.

### 2026-12-04 09:05 UTC

Ticket04 source cleanup and targeted proof are complete. `native_delivery.py` owns the sender's compression, backpressure, pipe readers and child settlement in one cohesive object; `native_remote.py` separately owns the receiver's decompression, load pipes and settlement checkpoint. Storage discovery and preparation summaries have bounded helpers rather than complexity suppressions. Literal exception messages and numeric bounds now follow repository rules. `qualification_process.py` retains explicitly typed settlement facts. `qualification_checks.py` accepts genuinely optional render/Wolf configuration and refuses missing values before parent-input remote effects; no substitute devices, strings, casts or `Any` were added. Existing stdin/EOF/exit, absolute deadlines, descendant cleanup and private/public evidence contracts remain exercised.

The coordinator's first shared `uv run --frozen --no-sync pre-commit run --all-files` failed Ruff. Its output was truncated after1,045 lines, and no type-pass claim followed. Hooks changed23 tracked files; the coordinator's AST review found only import sorting/removal and formatting. This worker's first narrow fix/format batch still had five remaining diagnostics after formatting. Those were corrected without rule downgrades. The first behavioral batch passed141 tests in46.78 seconds, but the added legacy-integrity supplement then failed17 of19 cases in14.05 seconds: the fd-only control reader rejected the existing real binary in-memory stdin adapter before its intended role checks. The reader now unwraps a real `BufferedReader` through an explicit type guard and reads its raw stream without read-ahead. The caller's protocol and assertions were not weakened.

Final `uv run --frozen --no-sync ruff check` and `uv run --frozen --no-sync ruff format --check` passed over these21 maintained paths, including additions that Git-based `--all-files` can omit:

- `src/batocera_gow/host/{native_delivery,native_payload,native_remote,native_preparation,native_integration,qualification_process,qualification_checks}.py`
- `tests/integration/local/{test_native_delivery,test_native_transfer,test_native_preparation,test_native_integration,test_image_qualification,test_native_state}.py`
- `tests/integration/local/build_executable_fixtures/{native_delivery_peer,native_storage_docker,descendant_command,escaped_stream_child,archive_transfer_docker,docker_save_producer}.py`
- `tests/integration/local/native_executable_fixtures/{ssh_payload,legacy_required_hotkeys}.py`

After the final executable edit, `uv run --frozen --no-sync pytest -q -o addopts= --basetemp=/tmp/gow-d04-final-llllkB` passed160 tests in60.80 seconds. Its exact selection was the complete `test_native_delivery.py`, `test_native_transfer.py` and `test_native_preparation.py` files; `test_native_state.py::test_legacy_required_hotkeys_public_integrity_pins_owned_process_roles`; and these nine `test_image_qualification.py` callers:

- `test_fast_intermediate_exit_cannot_leak_detached_descendants`
- `test_owned_supervision_preserves_command_io_settings_and_exit`
- `test_owned_supervision_delivers_large_input_after_blocked_reader`
- `test_owned_command_restores_exec_signal_defaults`
- `test_unstartable_owned_command_has_fixed_private_error`
- `test_qualification_runs_real_local_gate_and_maintained_native_service`
- `test_qualification_reduces_legacy_rows_instead_of_carried_green_flags`
- `test_qualification_automatically_stops_on_actual_parent_input_failure`
- `test_native44_qualification_retains_combined_receivers_before_backend_refusal`

The final selection includes all four qualifier/privacy callers, both public image-only configuration/refusal paths, real stream/private-marker evidence, every external descendant boundary and all19 legacy-integrity protocol cases. LSP diagnostics reported no errors for the seven owned host modules and delivery tests; recommended warnings remain visible. No whole-project mypy, hooks, large native suite, build, Docker/SSH target operation, registry action, Git operation or deployment ran in this worker. Live-dependent acceptance remains unchecked. Next, the coordinator reviews this source and independently runs integrated static/all-files gates before obtaining fresh authority for the one required absent-image target delivery.

### 2026-12-04 09:16 UTC

The public case-ID grammar now uses a named alphabet assembled from `string.digits`, `string.ascii_lowercase` and `"-"`, preserving exactly the accepted characters without a detector suppression or baseline change. The image-only public-open test asserts each absent configuration consumer separately with `is None`; it no longer compares unrelated optional types.

Review covered the sender's sole pipe readers, bounded compression/backpressure, independent child settlement, transfer ownership/cleanup and preparation's explicit public allowlists. No further correctness defect was evidenced in those boundaries. Full original records and bounded raw stream samples remain private; the public field allowlists are unchanged.

Narrow Ruff lint and format checks passed for `native_preparation.py` and `test_native_delivery.py`. The four selected image-only configuration/refusal and real private/public-summary tests passed all seven parameterized cases in1.30seconds with an isolated temporary base. The first attempt reached seven passing cases but failed during pytest's cleanup of an unrelated shared temporary directory; it was not a clean command result. The isolated rerun avoided that shared cleanup resource. The160-case batch was not repeated because these edits preserve grammar and test assertion behavior.

Handoff: run the coordinator-owned integrated static/all-files gates, including strict typing and detect-secrets, then obtain fresh target/root authority for the required absent-image delivery. No full hooks/type gate, Docker, SSH, build, registry or Git operation ran here. Runtime-dependent acceptance remains unchecked and this ticket is not Done.

### 2026-12-04 09:27 UTC

Coordinator observed final all-files Ruff, mypy, Basedpyright, Prettier, Nix and secret hooks passing, plus explicit touched-file hooks covering additions; complete temporary log is `/tmp/ig-static-jfd34jke/hooks-final.log`. Final160-case proof includes all four qualification privacy callers and19 legacy protocol cases. The last grammar-equivalent alphabet/test-absence corrections passed7 targeted cases. Read-only final review found no evidenced streaming, ownership, storage, privacy or device-free source blocker.

All live-dependent criteria remain unchecked. Actual absent-image delivery, target filesystem/quota facts and remote cleanup settlement have not run under fresh authority. The selected local build record exists, but target residency is unknown. Status is Blocked; no remote, registry, deployment or Git effects occurred. The shared runner cannot treat these local fixtures as delivery acceptance.

### 2026-12-06 02:56 UTC

The user permits a real image transfer to Wolf, a new beta catalogue entry using current v44 settings, and the managed Wolf restart needed to reload TOML. Obsolete remote images no longer used may be removed to provide capacity. This is effect authority, not evidence that any action has run. WolfDeliveryLive owns all remote image/configuration/service effects; the coordinator serializes later smoke work against that owner. Begin with real references and health, not a private replacement orchestration framework.

### 2026-12-06 03:02 UTC

Remote cleanup and resident reuse succeeded. Explicit `.env` HostSettings supplied the checked SSH configuration. Complete inspection covered139 images,79 running/stopped containers, all live and on-disk catalogue app references, Compose/service image references, active Docker operations, the managed service contract, existing profile/home identities and actual APIs/Pulse. Four containers were running with one session/lobby. Current44 app523853240, rebuilt43 app376996562, original43 and User entries retained their images/runners/homes. No home or media bytes were copied or changed.

The coordinator established that qualified rebuilt43/current44 supersede the historical rollback/reference roles of exact project images `109c14e2c097e3b53d8feef6afb65dfddae09c2e3cb3b7f5f3ce4423a7c76e9c`, `1709a0f90f08166bb84ff3919377e923e54bd75c9c4042e0267ddf83d43a376c` and `41925a2d81b18b0de2eeebb883c51861bd83846a624ef4312aeb633dd135c677`. Fresh complete Config/ordered RootFS/architecture/OS identities, container/child/reference/non-use checks preceded one ordinary `docker image rm --no-prune` call, exit0. All three configurations and their unique layers were deleted. Historical backup TOML references were not treated as current selections; backups themselves remain untouched. Five protected project images, including F recovery, remain. Independent readback found all three absent, all79 container identities and the live catalogue unchanged, with the same active Wolf service MainPID.

Actual available bytes rose from35,982,348,288 to91,292,721,152, an observed55,310,372,864-byte change. This is the measured filesystem change, not a sum of logical image sizes. The maintained native helper authenticated the rootful daemon and observed all consuming roles. State `/etc/wolf/test-runs`, Docker/image store `/docker/daemon` and daemon temporary `/docker/daemon/tmp` share ext4 device2050/mount30, quota not enabled, root writer and about90.98million free inodes. No separate image store exists for this overlay2 daemon. The absent-image phase refused before streaming because its grouped137,440,002,048-byte requirement plus4GiB reserve still exceeds available bytes. State-only admission passed.

The public `open_native_session(..., session_required=False)` reused actual selected rebuilt43 configuration `6587e01747c548849c6d71374519cb0a2267eacd876c6da407b4466d8caaca54`, build `ddb6b616697a45959967977d9fd88778`, without save, transfer, synthetic device settings or Wolf/session discovery. Its preparation passed with `reused=true` and observed reservation cleanup complete. The aggregate report remains failed because no runtime matrix was selected; this preparation-only operation is not image qualification. Remote owned test state was independently empty afterward.

The current managed `wolf.service` runs a Compose owner that waits on the Wolf container; direct container restart would end that wait and invoke Compose teardown. No restart was requested. Actual catalogue/session/lobby APIs answered, Pulse returned the two current named sink/source pairs, manager HTTP on its inspected port returned307, and the unit remained active. These are server observations, not client acceptance.

Next, supply the intended fresh ordinary-image manifest, resolve actual load capacity and the local ordinary-user daemon-observation permission boundary, then perform the single maintained absent-image stream. Only afterward add a distinct beta entry copied from current44 with unique runner/home, empty environment and default startup, preserve the rest of TOML/metadata with a just-before-edit backup, and use the managed service if reload is needed. No source edits, tests, builds, hooks, registry, config edits or service interruptions ran in this tranche. Delivery/beta acceptance and final coordinator gates remain incomplete.

### 2026-12-06 03:30 UTC

The local storage permission defect is fixed in the maintained delivery, helper and payload owners. An ordinary caller resolves its selected Unix Docker endpoint through the configured command, then invokes the fixed checked payload with a qualified interpreter under bounded passwordless sudo and the existing private process owner. Structured input contains only endpoint/namespace pins, expected daemon facts and the remaining deadline. The helper accepts no operation dispatch, source, environment or arbitrary argv. Its sole Docker operation is fixed read-only info against that endpoint. Existing rootful-writer, socket ownership, user/mount namespace, backend, quota and filesystem checks remain required.

Caller state remains observed by the ordinary caller. Daemon allocations are observed as the actual root writer, and admission uses the minimum caller/helper/daemon memory allowance. The helper has bounded input, sole bounded pipe readers, the original fifteen-second operation budget and independent descendant settlement. Missing root capability, changed endpoint/daemon/namespace and incomplete observations refuse rather than imply capacity. No privileged container, persistent helper or service was added.

After the final executable edit, twelve selected local tests passed in0.82seconds. Actual helper processes reject executable request fields, changed socket/namespace authority and unavailable root capability; existing structured payload, invocation snapshot, grouped filesystem, tmpfs-memory and inaccessible-storage callers also pass. The maintained read-only proof then ran as an ordinary user with `sudo -n docker`: actual topology admission passed, state retained the caller writer, daemon storage retained the root writer, the existing state owner remained unchanged, and an impossible byte demand refused at real capacity admission. It performed no allocation, image export/load, build, remote request or Docker mutation.

Ruff lint and format checks and strict mypy passed over the three changed source modules and two maintained proof files. LSP diagnostics show no errors for those five paths; recommended warnings remain visible. Installed native help and the proof command's help both returned zero. No whole-project hooks/type gate or broad suite ran in this tranche; final integrated gates remain the coordinator's responsibility.

The proposed invocation byte envelope is a validated integer no greater than32GiB, defaulting to32GiB, carried consistently through configuration, framed control data, sender raw/compressed counters, receiver wire/decompressed counters and all derived export/load byte allocations. Independent state, inode, source-log memory and filesystem reserve floors remain unchanged. The proposal is not implemented. Maintained packaging writes uncompressed legacy layer TARs and rejects sparse stock records, but outer raw/wire counters alone do not establish a bound for arbitrary compressed or sparse inner image formats. Resolve that admitted-format/growth contract and shared configuration ownership before reducing capacity demand. Fresh-image delivery, beta activation and full ticket acceptance remain incomplete.

### 2026-12-06 11:30 UTC

Format admission now has a bounded incremental parser and sender integration.
The parser accepts uncompressed ordinary TAR layers, rejects GNU/PAX sparse
records and hidden compressed-layer expansion, and requires the legacy load
manifest to name exactly the parsed layers before stream EOF can reach Docker.
Both historical `layer.tar` names and modern Docker's uncompressed DiffID blob
paths are covered. Receiver/configuration wiring and consuming-storage changes
are not yet implemented because06 still owns those files and all actual effects.
No reduced-capacity admission or absent-image success is claimed.

Read-only artifact analysis used the existing intermediate43 build only as a
format input, never as a delivery selection. One512-byte header from each of
its six retained producer TARs established ordinary physical TAR headers and
18,194,966,016 total physical bytes. Parsing only the small1.8MB project TAR
observed115 entries,1,715,169 payload bytes and1,986,560 bytes after4KiB file
rounding. No stock body scan, export, hash, Docker operation or SSH operation
ran. Private method/operands are in `/tmp/g04-producer-format.fpwN5o/format.json`.
The producer's existing stock split and added-layer admission remain the trusted
uncompressed/sparse-free provenance, not this one-header observation alone.

Primary-source inspection of [Moby's maintained saver](https://github.com/moby/moby/blob/master/daemon/internal/image/tarexport/save.go)
and [loader](https://github.com/moby/moby/blob/master/daemon/internal/image/tarexport/load.go)
showed why path spelling alone is insufficient. Current saves can retain a
legacy manifest while naming uncompressed layers under `blobs/sha256`; the
loader independently decompresses embedded layer data. The parser therefore
binds those blob paths to selected DiffIDs and refuses a late manifest pointing
at an unvalidated small compressed blob. These upstream sources are method
evidence, not a claim about the installed daemon version.

The first seven bounded TAR cases passed in0.15seconds after an expected
missing-module red. The expanded format run initially failed one overly narrow
error-message assertion: a compressed body shorter than a TAR header correctly
refused as incomplete TAR rather than invalid full header. The corrected
isolated format file passes all ten cases in0.05seconds. Exact commands were
`uv run --frozen --no-sync pytest -q -o addopts= --basetemp=/tmp/g04-format-reviewed.IFVagL/base tests/integration/local/test_native_image_archive.py`
and narrow Ruff lint over that test plus `native_image_archive.py` and
`native_delivery.py`; lint passed. Formatter check still reports local layout
changes. Earlier raw outputs are retained under
`/tmp/g04-format-red.30NnWr`, `/tmp/g04-format-green.JPbId3` and
`/tmp/g04-format-admission.j78klK`.

Raw size also misses filesystem block rounding for tiny files. Before reducing
load demand, add conservative data-rounding/metadata growth using actual
allocation geometry, preserving existing stream factors, inode/state/log/memory
floors and reserves. Then finish validated invocation-byte wiring through
configuration/control/sender/receiver/export/load.06 must return source ownership
first;08 must supply the final coherent selections and Main must lease live
resources before the single admitted maintained transfer. Historical refused
capacity and prior image retirement have not been repeated.

### 2026-12-06 11:50 UTC

The maintained byte/format/storage batch passes40 focused cases after the last
fixture correction, in10.68seconds. The unchanged selection was the two files
`tests/integration/local/test_native_image_archive.py` and
`tests/integration/local/test_native_delivery.py`, with:

```sh
uv run --frozen --no-sync pytest -q -o addopts= \
  --basetemp=/tmp/g04-envelope-final40-flush.yI5eJx/base \
  tests/integration/local/test_native_image_archive.py \
  tests/integration/local/test_native_delivery.py \
  -k 'delivery_format or docker_save_blob or archive_manifest or ssh_stream_preserves or pipeline_failure_never or save_failure_caps or remote_load_independently or real_transfer_retains_private or checked_native_payload or invocation_byte_envelope or smaller_invocation_limit or load_capacity or native_configuration_refuses or native_control_retains or device_free_preparation_and_finalization'
```

Ruff lint and check-format also pass for the new archive parser, delivery owner,
both test files and `build_executable_fixtures/native_delivery_peer.py`. Private
raw output is `/tmp/g04-envelope-final40-flush.yI5eJx`. Strict mypy passes the new
stdlib-only archive module; its separate narrow static output is
`/tmp/g04-format-final-static.KIe1hB`. Whole-project hooks/types and broader
integrated callers remain coordinator gates, not results of this worker.

The invocation envelope now defaults to32GiB and rejects non-integers, bool,
nonpositive values and values above that ceiling. CLI
`--image-byte-limit`, `BATOCERA_GOW_IMAGE_BYTE_LIMIT`, frozen `NativeConfig`,
private context, framed requests, local export, sender raw/gzip counters,
receiver wire/decompressed counters and load admission carry the selected bound.
06 integrated the preparation factory/export/phase callers while retaining its
exclusive source ownership. Both stream ends parse admitted uncompressed,
sparse-free layers and validate the legacy manifest before forwarding the
terminating TAR record, not merely before closing the pipe. Exact full Config
and ordered RootFS comparison and independent settlement remain required.

Storage observations now include the actual allocation unit from statvfs.
Existing load factors remain one envelope for Docker, two for image-store
coexistence and one for daemon temporary storage. Additional conservative units
charge file rounding and metadata:8192 Docker units, four units per admitted
entry for image-store coexistence and two per entry for temporary extraction.
The existing262144-entry floor, actual grouped bytes/inodes, independent case
state/log/memory floors, fifteen-second observation bound, stricter300-second
save/load bounds and900-second total ceiling remain. Unknown geometry refuses.
This establishes the maintained format/growth contract; no smaller live target
demand, fresh target capacity or full-image transfer has been observed.

The first40-case run failed nine fixture cases while31 passed. The checked
provider loader's synthetic parent packages hid the locally installed real
remote module. The fixture peer now restores that genuine installed-module
route, without changing the production loader or inventing a consumer result.
Its affected rerun passed eight cases; the ninth exposed a scheduler-specific
deadline-word assertion despite preserving an original typed timeout. Stronger
status/EOF/settlement/payload assertions then exposed that the fixture had
buffered its success JSON and closed stdout before flushing. Explicitly
flushing the real JSON now proves that success payload plus EOF cannot replace
the missing process exit. The final40 cases all pass without message pinning.
Failed raw records remain under `/tmp/g04-envelope-callers.1444z4`,
`/tmp/g04-envelope-peer-fixed.N2dAXp` and `/tmp/g04-envelope-final40.2qggYj`.

Shared remote/payload source ownership has returned to06; integration ownership
has returned to16 then17. The minimal canonical review hook preserves structured
judgment objects instead of coercing them to strings, as requested by16/Main.
The testing guide and current tooling now document byte selection, admitted
formats, geometry, unchanged floors and unqualified live delivery. No Docker,
SSH, build, catalogue, service, registry or Git effect ran in this batch.

Next, obtain Main's source ownership decision for the existing registration
owners, whose current generic user profile and direct container restart cannot
implement the requested beta-template copy or managed-service reload safely.
Finish that reusable checked operation, consume08's fresh exact images and only
then obtain the serial live lease for actual admission, one absent-image stream
and distinct beta exposure. All live-dependent acceptance remains unchecked.

### 2026-12-06 12:51 UTC

Independent review found four blockers in the earlier admitted-format claim:
consumer-normalized duplicate outer paths, conflicting GNU/PAX precedence,
uncharged implied parent directories and unbounded cumulative retained names.
The earlier40-case result did not settle those issues. The maintained parser now
admits canonical relative POSIX paths, preserves literal backslashes, rejects
ambiguous or repeated name extensions, charges implied directories and rejects
non-directory traversal across physical layers. Manifest config selection is
bounded and checked before the outer terminator, including valid forward
references. Immutable-ID delivery rejects mutable RepoTags.

Retained name state has independent pre-insertion limits:64MiB of encoded name
bytes and1048576 retained container positions. Paths are limited to4096 bytes and
128 components; the supported64-bit CPython3.12–3.14 runtime and at most128
physical layers make the conservative declared parser allowance640MiB. This is
a resource-contract estimate, not a measured target RSS result. Both maintained
local export and remote load phases request that allowance while preserving the
existing4GiB memory reserve and all byte/inode/time floors. The receiver refuses
a missing or smaller memory grant before creating its Docker load child.06
granted that bounded NativeRemote edit window and received the whole coherent
file back immediately afterward.

Producer-fit evidence uses validated compact stock inventories and direct-seek
headers from added physical TARs only. It does not walk or hash stock TARs,
export images, stream archives or tune limits by repeated transfers. Current08
43 metadata conservatively charges148392 header/implied objects,17907969 name
bytes and283020 positions;44 charges141904 objects,16012842 bytes and269245
positions. Each also reserves65536 outer name bytes and1024 outer positions.
Maximum observed path geometry is196 bytes/13 components and169 bytes/13
components respectively. Both fit the unchanged262144 object floor and the
global name limits. The retired43 project TAR is covered by a conservative
retained frozen runtime-tree metadata projection, including extra stable paths.
Private input identities, exact paths, method and raw output are in
`/tmp/g04-producer-metadata.oHWieF/producer-ram-projection-current08.json`,
`projection-current08.stdout` and `project_ram.py` in that directory. The first
old-intermediate projection encountered an already-retired project TAR; its
original failure remains in `projection.stdout`. Neither old image was exported
or transferred. These are current08 format inputs only:11's full SDL support and
the final normal rebake must supply the actual delivery selection and a fresh
metadata fit assessment.

After the last source edit,66 focused cases passed in13.28seconds;25 were
deselected. Ruff lint and check-format pass all six owned format/delivery/fixture
files, and strict mypy passes the archive module. Raw private proof:
`/tmp/g04-format-source-closed.1ONebd/{lint,format,types,tests}.stdout`.
The actual test command was:

```sh
uv run --frozen --no-sync pytest -q -o addopts= \
  --basetemp=/tmp/g04-format-source-closed.1ONebd/base \
  tests/integration/local/test_native_image_archive.py \
  tests/integration/local/test_native_delivery.py \
  -k 'native_image_archive or delivery_format or docker_save_blob or archive_manifest or ssh_stream_preserves or pipeline_failure_never or save_failure_caps or remote_load_independently or real_transfer_retains_private or checked_native_payload or invocation_byte_envelope or smaller_invocation_limit or load_capacity or native_configuration_refuses or native_control_retains or device_free_preparation_and_finalization or actual_pipeline_refuses or receiver_requires'
```

The selection includes scaled real-TAR regressions,512 representative ordinary
stock/dependency/runtime paths, cross-layer traversal in both physical orders,
and eight real process pipelines independently attacking sender and receiver.
They preserve typed original failures and owned process settlement rather than
pinning exception wording. The genuine save fixture now pins its selected image
identity separately instead of reparsing deliberately adversarial save bytes
before emitting them. A valid manifest-first fixture initially exposed an
over-strict config existence check; checking the bounded config at the archive
terminator fixes that ordering without allowing hidden data. Original31-case
failures and corrections remain in
`/tmp/g04-archive-consumers.2iYTUF` and
`/tmp/g04-archive-consumers-fixed.7xZlGU`. Subsequent39 and66 case checkpoints and
format-only corrections remain in `/tmp/g04-format-final-checkpoint.1zMaWK`
and `/tmp/g04-format-source-final.rbIyFH`.

The approved beta-template/managed-service source extension is **not integrated
or verified yet**. Template-copy and managed-service modules and their focused
tests landed, but the new beta transaction and Remote client wiring remain an
in-progress checkpoint. `remote_payload/operations.py` still needs the beta
action routing and managed-service activation cutover; the new client CLI must
not be treated as usable. Its payload ZIP list also needs the duplicate runtime
package initializer removed, followed by payload/transaction/caller checks.
Existing generic direct-container activation is not an approved substitute for
the selected managed Wolf service. No beta config or service effect occurred.

This wrap-up does not close04 or mark live acceptance. Fresh effective-writer
and daemon memory/storage observations, final selected images, Main's serial
resource lease, one admitted absent-image transfer and the verified distinct
beta entry/service/catalogue/protected-reference readback remain unmet.06 still
owns actual effects; no04 Docker/SSH query, allocation, transfer, cleanup,
catalogue edit, service restart, registry operation or Git publication ran here.

### 2026-12-06 13:21 UTC

The previously unfinished beta-copy route is now integrated through the existing
Remote, registration, stdlib payload and atomic activation owners. It selects
only `WolfBatoceraV44Beta5dbd10c7_20261128` in beta, validates explicit
schema/role/transaction-root identity and the complete delivered ordinary44
configuration/ordered layers, and requires a distinct runner and absent home.
The TOML append changes only title, runner name and image. No API application ID,
home creation, userdata or media copying is introduced.

Both beta-copy and existing generic registration now use the fixed observed
root-owned `wolf.service` contract, never direct Docker restart or a guessed
service. The copy operation checks idle/session/runner activity, source/config
metadata, image identity, protected references and the managed owner before
mutation, keeps a private original backup, atomically replaces TOML and restarts
once. It independently reads the resulting catalogue and preserves original and
secondary failures with truthful partial-effect records. It does not retry or
automatically roll back a failed managed restart. A backup is recovery evidence,
not a claim that the original catalogue is active after failure.

The final compare also refuses same-byte inode, mode or xattr changes after the
backup. Source/candidate TOML is bounded to4MiB, and no-follow regular-file
readers refuse redirected, writable or oversized sources. Existing apps,
settings and configuration metadata remain protected. The returned API identity
comes only from catalogue readback. Activation explicitly reports normal startup
as unobserved; local fixtures do not supply actual Wolf or client acceptance.

The first integrated caller batch failed10 cases while205 passed in12.61seconds.
Seven actual isolated-payload launches exposed a real Linux single-argument
`E2BIG` defect: the expanded checked source ZIP no longer fitted an argv element.
The maintained SSH transport and bootstrap now frame bounded source on stdin,
followed by the private JSON request. The remote argv contains only the fixed
bootstrap, not the ZIP or private configuration. The payload ZIP also has unique
members, with the duplicate runtime initializer removed. The other failures were
two invalid ordinary-writer/durable-publication fixture expectations and one
malformed ambiguous-template fixture; these were corrected without weakening
production admission. Original raw failures remain in
`/tmp/g04-managed-callers.UhQKw5/tests.stdout`.

After the executable changes,230 focused cases passed in15.91seconds, with111
unrelated cases deselected. This covered actual SDK/CLI dispatch, real finite
local child processes, stdlib ZIP/bootstrap execution, metadata-preserving
transactions, beta identity/configuration refusals, managed service observations,
restart failure, private failure facts and existing preparation/registration
callers. Raw output is `/tmp/g04-managed-source-final.0EmEnp/tests.stdout`.
That checkpoint had one Ruff docstring-whitespace diagnostic. Removing only that
blank line settled it. Final Ruff lint/check-format and strict mypy passed all15
selected files, and eight transaction/SDK/CLI/ZIP/metadata callers passed again
in4.17seconds under `/tmp/g04-managed-final-check.jakUs7`.

The full focused command was:

```sh
uv run --frozen --no-sync pytest -q -o addopts= \
  --basetemp=/tmp/g04-managed-source-final.0EmEnp/base \
  tests/integration/local/{test_beta_activation,test_managed_wolf,test_registration,test_remote_payload,test_remote_boundaries}.py \
  tests/integration/local/test_remote_operation_contracts.py \
  -k 'beta or managed or registration or activation or payload or local_deployment or deployment or preparation or actual_prepare or inspection_redacts or local_prepare or publication or receipt or retained_build or build_evidence or same_bytes_metadata'
```

The source/command handoff is `local://g04-managed-source-handoff.json`. The
future explicit operation is `batocera-gow-remote --local --register-copy`, with
the exact retained final44 build manifest, fresh `/tmp/gow-beta-<32hex>` root,
the current template runner above and explicit unique `--runner-name`/`--title`.
It requires an already delivered exact normal image and separate effect
authority. Do not invoke it during11's compiler lease.

All live-dependent acceptance remains unchecked. Requested next inputs are
Main's fresh serial remote/delivery/config/service lease and08's final ordinary
selections after11/rebakes. Reassess those final producers without scanning stock
TAR bodies, then observe actual memory/storage admission and perform the one
maintained absent-image transfer followed by actual distinct beta exposure,
managed restart and protected catalogue/reference/metadata/home/media readback.
README/testing-guide ownership is still requested from Main. No actual Docker,
SSH, config, service, registry or Git effect ran in this tranche, and no shared
whole-project hooks or acceptance gate was claimed.

LSP diagnostics reported no errors for Remote, beta activation, the shared atomic
transaction or managed-service admission; recommended warnings remain visible.
Source-only implementation is settled. The ticket is Blocked on the fresh
serial live lease, final post-SDL08 inputs and shared-document ownership response.
The coordinator is currently awaiting user input and cannot supply those grants
in this worker. No permission was inferred from the earlier historical grant.

### 2026-12-06 18:55 UTC

Live acceptance remains blocked, not passed. Final post-SDL ordinary-image
artifacts and Main's fresh serial delivery/config/service lease are still
required. Earlier43/44 images and the existing producer projection are not final
delivery candidates. The retained old44 development image remains unchanged.

README and the testing guide now document the maintained byte/time limits,
canonical TAR and GNU/PAX admission, implied-directory and retained-name bounds,
the640MiB parser allowance, grouped capacity/reserves and independent
exit/EOF/byte/settlement requirements. The current44 example selects the fixed
beta template, exact build manifest, unique runner/title/home identity and fresh
transaction root through explicit HostSettings/SSH configuration. It describes
bounded metadata-preserving TOML activation, the managed `wolf.service` restart
and truthful partial effects without automatic retry or rollback. Existing
local-target, static-SDL/legal, structured-review and public-base sections were
left intact. Both documentation windows have returned to Main/17.

After the documentation edits, scoped Prettier write/check passed for
`README.md` and `tests/README.md`. Actual installed
`uv run --frozen --no-sync batocera-gow-remote --help` and
`uv run --frozen --no-sync batocera-gow-native run --help` returned zero and expose
the documented options. Scoped Ruff passed `remote.py` and
`native_image_archive.py`. The prior66,230 and final8-case raw test results were
read, not rerun; no new behavioral result or whole-project gate is claimed.

Next obtain the final ordinary44 manifest/config/inventory metadata and recompute
its producer RAM projection without scanning stock TAR bodies. Then, only under
Main's fresh serial lease, observe actual local/remote consuming capacity and
memory, admit one maintained absent-image transfer, and activate the separate beta
copy with managed restart and independent protected-state readback. No Docker,
SSH, catalogue, service, registry or Git effect ran in this documentation tranche.

Fresh-worker resume requires Main's final44 exact manifest, retained evidence
root/config and stock/addition inventories, plus the explicit serial lease after
08's builds and06's unchanged-image development proof settle. Resolve
`HostSettings` with the selected private `.env` and
`BATOCERA_GOW_BUILD_MANIFEST` pinned to that final record. For the one maintained
delivery use `open_native_session(settings, project_root=PROJECT,
authorized_target=EXACT_CONFIGURED_TARGET, authorized_root=EXACT_HOST_ROOT,
enabled=True, worker_environment={}, session_required=False)`, preserving all
preparation/private transfer receipts and final cleanup facts. Do not use the old
projection script unchanged: it still names superseded08 inputs and includes
added-TAR header reads. Recompute only from the final selected compact metadata.

After actual delivery and full identity/settlement proof, invoke
`uv run --frozen --no-sync batocera-gow-remote --project-root PROJECT
--env-file PRIVATE_ENV --local --build-manifest FINAL44
--deployment-root /tmp/gow-beta-FRESH32HEX --register-copy
--template-runner WolfBatoceraV44Beta5dbd10c7_20261128
--runner-name UNIQUE_RUNNER --title UNIQUE_TITLE`.
Substitute fresh validated values, not literal placeholders. Capacity refusal
ends transfer admission without tuning retries. Any obsolete-image removal
requires fresh complete non-use/reference/recovery guards under the user grant.
Main requested this source-only worker end for fresh resumption; no live lease
was granted and all live acceptance boxes remain unchecked.

### 2026-12-06 19:06 UTC

Final ordinary44 producer metadata does not yet establish parser-memory fit.
The final build and settled build-resource handback are supplied, but the
retained compact added-layer records contain counts, not complete path/type
inventories. The image producer independently confirmed that no complete compact
dependency/compiled/project name inventory was retained. This is missing
admission evidence, not an observed image-format or memory failure.

The compact stock inventory gives a conservative stock/seed projection of
15,109,428 retained name bytes,257,985 positions and136,270 charged objects.
The5631 added-path count alone, combined with admitted4096-byte paths and128
components, permits5,904,531,456 additional retained name bytes and1,441,536
positions. Those loose bounds exceed the unchanged64MiB name and1048576-position
limits; they cannot justify the640MiB parser allowance. Actual added names may
fit, but this metadata does not prove that. Full configuration, exact final
selection and six ordered layers remain supplied by the final build evidence.

The calculation read only final compact JSON metadata. It performed no TAR
header/body read, filesystem walk, hashing, image export, Docker or SSH action.
The stale earlier projection script was not executed. Prior66,230 and final8
source checks were not repeated. No application source changed.

Next obtain complete final compact added-path/type metadata or an explicit
bounded added-header collection grant without stock-body reads. Main also must
activate the serial04 live lease after06's settled development handback before
fresh target capacity, cleanup, transfer or beta/service effects. All live
acceptance remains unchecked.

### 2026-12-06 19:08 UTC

Main authorized one bounded added-layer TAR-header pass after the compact-only
blocker.17 confirmed the maintained archive parser's coherent read window.
The supplied44 producer fits the unchanged metadata allowance:16,013,343
retained name bytes plus65,536 outer allowance,269,254 retained positions
plus1024 outer allowance, and141,908 charged objects below the262144 floor.
The640MiB parser allowance remains unchanged.

The calculation used the compact stock inventory and direct-seek headers from
the three added layers through maintained archive path/type admission. It read
no file bodies or stock archives, walked no filesystem tree and performed no
hashing, export, Docker or SSH operation. Complete compact added name/type/size
records were retained for subsequent reuse rather than repeating header scans.
This resolves the prior metadata-only insufficiency for this producer only.

This image is no longer the final delivery candidate.06's actual development
proof found a fresh-phase alias defect in09's System reporting. Main requires
the09 fix and new ordinary project-only rebakes before final delivery. No image
byte envelope was selected or tuned, and no live effect was attempted. Next
consume the corrected ordinary build and its durable compact admission inventory,
then wait for Main's explicit04 activation after settled06 handback.

### 2026-12-06 19:25 UTC

The durable producer-metadata consumer and absent-image preparation hook are
implemented, with final checks still pending.08 owns production of compact
per-layer facts during existing additive admission and binds those facts to the
actual image/build and ordered added DiffIDs.04 consumes that bound record,
replays only compact stock inventory names conservatively, and charges added
layer-local retained names twice to bound both local and global parser state.
Missing or legacy producer evidence cannot authorize a fresh stream. Exact
resident reuse remains unchanged.

The first new consumer test failed because the API did not yet exist. After
implementation the focused consumer/preparation selection reached three passes,
but its command failed during cleanup of an unrelated shared pytest temporary
directory. An isolated rerun passed three cases. The separate missing-evidence
and resident/absent preparation selection passed four cases in4.38seconds.
Initial narrow typing exposed list inference, now corrected; narrow archive
typing passes. Initial lint/format findings are being settled without changing
the admitted bounds.

Main's review found that schema comparison still admitted boolean true as
integer one. The added malformed-record regression reproduces that defect:
one failed and three passed. The one-line exact-type correction is intentionally
deferred until06 releases its renewed coherent source freeze.06's resident
development path does not consume the new absent-image gate.08 is extending
its real metadata-rich multi-layer producer test through the maintained consumer.
No final source-pass claim is made yet.

Next finish the exact-type correction after06 handback, run the final focused
consumer/producer/preparation checks, consume the corrected ordinary rebakes and
obtain Main's explicit04 live activation. No Docker, SSH, registry, Git,
configuration or service effect ran in this source tranche.

### 2026-12-06 19:31 UTC

The exact-type schema defect is fixed after06's source handback. Final focused
checks passed13 new producer-record and preparation cases in4.06seconds,
with91 unrelated cases deselected. These cover boolean schema/count rejection,
negative/over-limit/string facts, wrong ordered additions, incomplete metadata,
automatic absent-image admission and preserved resident reuse. Narrow strict
mypy, Ruff and format checks pass the archive consumer and its test file.
The exact selection was the producer-metadata tests in
`test_native_image_archive.py` and the producer-metadata/device-free preparation
tests in `test_native_delivery.py`, with an isolated pytest temporary base.

08 separately observed63 producer/Build cases passing in4.42seconds, including
its actual metadata-rich two-layer TAR through saved-image verification and this
consumer. Its four producer/build/test files passed strict typing. Those
producer results were consumed, not rerun here.

Absent-image preparation now reads the selected runtime evidence's durable build
and stock manifests, checks the snapshot image/build and actual inspected
ordered RootFS, and consumes bound producer statistics before capacity/streaming.
Missing legacy metadata refuses; resident reuse does not need that new record.
The640MiB parser allowance,262144 object floor and existing byte/storage/time
guards are unchanged. Whole-project hooks/types remain coordinator-owned, and
unrelated formatting differences in shared preparation/fixture files were not
restyled.

Archive/preparation source is coherent and returned for06's next source barrier.
The earlier supplied ordinary44 remains superseded by09's required reporting
fix. Next consume corrected ordinary rebakes with durable producer facts and
obtain Main's explicit serial04 effect activation. No Docker/SSH operation,
transfer, catalogue mutation, service restart, registry or Git effect ran here.

### 2026-12-06 19:37 UTC

Before any target observation or transfer,04 selected an18GiB invocation byte
envelope,19,327,352,832 bytes. The supplied six physical44 layer archives total
17,498,072,064 bytes, leaving1,829,280,768 bytes for conservative save framing
and metadata. This selection uses producer physical bytes, not logical Docker
Size or historical target free space. The corrected rebake must independently
fit the already selected envelope before effects; disagreement refuses rather
than silently tuning it. All raw/wire/decompressed counters,640MiB parser
admission,300-second stages,900-second total ceiling and floor/reserve guards
remain unchanged.

Fresh actual target capacity, the corrected ordinary-image selection and Main's
serial effect lease are still required. No Docker/SSH query or mutation ran.

### 2026-12-06 19:45 UTC

The later scoped preparation diagnostic found the inline producer gate exceeded
the existing method complexity/statement limits. The first helper extraction
removed complexity but still left two excess statements in `prepare`. Keeping
the producer gate inside its cohesive resident-status admission settles both
without changing behavior or adding suppressions.

After the final edit, the four actual preparation/reuse/missing-metadata cases
passed in6.77seconds. Scoped complexity/statement checking no longer reports
`prepare`; it still reports the separately owned parent-input method.17 owns
that unrelated diagnostic, existing return typing and shared import/layout
cleanup.04 returned the coherent preparation/archive source window to17.
Archive-consumer13-case/type/lint/format proof remains applicable; its source
did not change in this extraction.

Final corrected build inputs and Main's live effect lease remain unavailable.
No Docker, SSH, transfer, configuration or service effect occurred.

### 2026-12-06 19:54 UTC

Corrected final ordinary producers are supplied and admitted from their durable
compact evidence through the maintained consumer. Final44 is
`sha256:342d841b13cd9f9dab626eac99965c09d39215b94d21c35ce4b137a872551c07`,
build `fb0dd7a17cd84dc1a3a1d4794888ebb1`; final43 is
`sha256:4a9597e0ac1509411b557d2a99f02cfb8c69be555127f50722d36062d3436603`,
build `28d3354f43264f718b3718d7f0355aa2`. Both preserve their first five physical
archives/DiffIDs and change only the project layer after the reporting fix.
The builder's settled handback records no owned jobs or containers.

Final44 projects16,078,921 retained name bytes,270,286 positions and141,909
objects; final43 projects17,973,571 bytes,284,050 positions and148,386 objects.
Both retain the640MiB allowance. Their producer archive upper bounds,
17,506,468,352 and18,214,712,832 bytes respectively, fit the unchanged
19,327,352,832-byte invocation envelope. The calculation read compact JSON
manifests/config/inventories only, checked actual recorded ordered DiffIDs and
reproduced the builder's durable projection exactly. No TAR header/body read,
filesystem walk, hash, export or Docker/SSH operation ran.

The remaining prerequisite is Main's serial04 effect activation after06's
settled reconciliation. Then inspect fresh actual consuming capacity and memory,
perform the single maintained absent-image delivery, and complete the separately
authorized unique beta registration and independent protected-state readback.

### 2026-12-06 19:59 UTC

Main's runtime static review found173 guest cutover lint findings and assigned
behavior-preserving cleanup to its runtime owners. Consequently the just-supplied
44/43 producers remain composition/metadata-fit inputs, not the final intended
delivery selections. A final ordinary project-only rebake will follow that source
closure. Their recorded fit is unchanged; it does not authorize transferring
either superseded candidate or repeating a full stream later.

The18GiB envelope remains fixed. Wait for the final exact manifests and Main's
serial04 activation after06 settles. No target capacity observation, transfer,
beta registration or service effect occurred.

### 2026-12-06 20:05 UTC

Known producer overflow now refuses before capacity/load/export work. The new
regression initially failed because preparation admitted a one-byte invocation
envelope despite having a larger durable producer upper bound. Under17's bounded
preparation window, the consumer now compares that bound with the selected byte
limit and preserves its private projection before refusing. This prevents using
a real stream to discover an already known incompatible envelope.

After the last edit, five focused preparation/resident/legacy/overflow cases
passed in4.68seconds. Scoped preparation complexity and statement checks pass.
The source window returned to17 for its final host checks. This does not change
the preselected18GiB limit or any stream counter, reserve or deadline. Final
runtime-static rebakes and Main's serial effect activation remain required;
no Docker, SSH, image transfer, configuration or service operation ran.

### 2026-12-06 20:33 UTC

Source preparation is handed back; actual04 acceptance remains blocked. Main
requested this worker end so a fresh live worker can begin only when the real
prerequisites and serial effect lease exist. No passing source check or producer
projection was rerun for this handoff.

Final source proof is13 consumer/preparation cases in4.06seconds with archive
strict mypy/Ruff/check-format passing, followed by five preparation cases in
4.68seconds after the last executable edit with preparation complexity/statement
checks passing.08 independently supplied63 real producer/Build passes in
4.42seconds, including metadata-rich multi-layer saved-image verification through
the consumer, plus strict typing of its four files. Earlier missing-API,
boolean-schema, insufficient-envelope and method-complexity failures retain
their corrections and limits above. The supplied66/230/8 baseline checks were
not repeated.

The latest observed44/43 compact projections remain
17,506,468,352/18,214,712,832 archive-upper bytes,16,078,921/17,973,571
retained-name bytes,270286/284050 positions and141909/148386 objects.
They fit the unchanged19,327,352,832-byte invocation envelope and640MiB parser
allowance. Those images are now superseded. Main's later static-final pair also
predates05's newly assigned constructor primary-error-preservation fix, so it
must not be treated as final delivery authority. Require a new final ordinary
record capturing the final guest source, complete bound compact metadata,
installed evidence and independently settled build handback.

Fresh execution must wait for17's replacement safety/epoch review fixes,06's
fresh positive SSH proof and independently settled resources,05's source freeze,
and Main's explicit04 local/SSH/config/service lease. Resolve the explicit
private `.env` through `HostSettings` and preserve its `SSHConfig` identity key.
Pin the final durable build manifest, fresh private output and
`BATOCERA_GOW_IMAGE_BYTE_LIMIT=19327352832`. Use the maintained image-only
`open_native_session(settings, project_root=PROJECT,
authorized_target=EXACT_MAIN_GRANTED_CONFIGURED_TARGET,
authorized_root=EXACT_MAIN_GRANTED_HOST_ROOT, enabled=True,
worker_environment={}, session_required=False)`. Settings are not permission.

Before the single absent-image stream, observe fresh actual consuming
filesystems, grouped writer bytes/inodes/quota/allocation geometry, daemon
store/tmp, memory and save/load coexistence with unchanged floor/reserves.
Historical91GB is not authority. Any capacity cleanup needs fresh complete
running/stopped-container, binds/configuration, current/rollback/recovery/base
and active-input non-use guards, then exact owned nonforce removal only.
Preserve current f58044, all final selections, required bases/compiler,
last-good/recovery, all unrelated resources and production home/media. No prune,
tag reassignment, media enumeration or media reads are required.

After one maintained transfer proves complete actual Config and ordered layers,
every pipeline exit, EOF, raw/gzip/wire/decompressed byte counter and settlement,
run the existing registration command with fresh values:

```sh
uv run --frozen --no-sync batocera-gow-remote \
  --project-root PROJECT --env-file PRIVATE_ENV --local \
  --build-manifest NEW_FINAL44_MANIFEST \
  --deployment-root /tmp/gow-beta-FRESH32HEX \
  --register-copy \
  --template-runner WolfBatoceraV44Beta5dbd10c7_20261128 \
  --runner-name NEW_UNIQUE_RUNNER --title NEW_UNIQUE_TITLE
```

Copy only the current44 beta template through the maintained transaction.
Preserve its original runner/home, original43/rebuilt43/User entries, unrelated
TOML/settings/client pairings and all production state. The fixed managed
`wolf.service` restart is the only approved reload; direct Docker restart can
trigger Compose teardown. Preserve private original/secondary failure facts,
backup and partial effects without automatic retry/rollback. Independently read
back actual config/service/catalogue/new entry/exact image and protected
references/metadata, then hand the exact new beta/template/final-image and
settled-resource proof to03.

All source/resource ownership returns to Main. This worker owns no live jobs or
allocated Docker/remote resources. No Docker, SSH, capacity query, image
retirement/export/transfer/load, beta/config mutation, service restart, registry
or Git operation ran. Every live acceptance box remains unchecked.

### 2026-12-06 23:21 UTC

The one authorized absent-image transfer failed. Fresh metadata-only producer
admission bound final44 `2127ca3606b6…`, build
`e9e68963160c4826b71bfc2ba89ca777`, to its actual complete configuration and six
ordered layers. Its17,506,475,520-byte archive upper bound fits the unchanged
19,327,352,832-byte envelope. No archive scan, export or upward tuning supplied
that admission. Actual remote inspection first established that the image was
absent.

Maintained local export and remote load admission passed with actual effective
writers, grouped ext4 consumers,4096-byte allocation geometry, disabled quotas,
memory and inode observations. Remote load observed91,536,678,912 available
bytes and91,384,049 available inodes. Its grouped load demand plus unchanged
4GiB reserve was88,081,432,576 bytes. Local export observed about149.67GB
available. No image retirement or pruning was needed.

The public image-only `open_native_session` operation then used the maintained
Docker-save/compress/checked-SSH-load path once. Its original primary error was
`Native image save deadline expired`; the separately retained receiver error
was `Native operation deadline expired`. Sender and receiver each counted
17,498,109,440 raw bytes and9,703,811,393 compressed/wire bytes. Save exited0
with both EOFs; load exited0 but stdout/stderr EOF remained false; SSH exited255
with stdout/stderr EOF false. All three descendant boundaries settled and no
cleanup failure was reported. Numeric exits and complete byte counts do not
override the failed deadlines or missing EOFs. Original private facts, raw
command/stdout/stderr and the failed session report remain under
`/tmp/g04-ordinary-delivery.zgwzc2sy/`; the native run is
`41516315622f4556bf49a2b1aa35ccb5`.

Independent read-only reconciliation finds the exact selected image resident,
with complete Config/ordered RootFS/architecture/OS equal to the local producer.
The owned transfer directory and fixed reservation are absent. Original running
and stopped container identities, running Steam resources, every prior image
reference, complete effective configuration bytes/metadata, API profiles and
the existing current44 home identity are unchanged. Managed `wolf.service`
remains active with its original main PID and no restart. No beta entry/home,
configuration backup transaction or activation was attempted. The initial
actual session/lobby observation also establishes a separate idle prerequisite;
the maintained registration idle gate was not invoked or bypassed.

No repeat stream, retag, registry/Git operation, source edit, test, build,
unrelated cleanup or original06-resource access ran. The imported image and
private failure evidence are preserved. Main receives the settled effect lease
and compact handoff at the path above, and must route a fresh failure-analysis
owner before any further effect. This is not successful delivery, native/client
acceptance or ticket completion; every live acceptance checkbox remains open.

### 2026-12-06 23:46 UTC

The sender has a reproduced completion-accounting defect, now fixed. Save stdout
EOF can arrive before its owned supervisor exits. The former pump could observe
that exit while closing SSH input, then wait for the receiver response before
recording save completion. That receiver wait could incorrectly become a save
deadline failure. Completion is now observed and recorded before closing input
or waiting for receiver output. An unrecorded save still has its original
300-second deadline, and the whole transfer still has its900-second ceiling.
Private monotonic timing facts distinguish source EOF, observed save completion,
input closure and failure. The remote helper also retains its already obtained,
bounded SIGALRM stack in the special image-delivery failure response.

The maintained tiny executable fixtures reproduced the original false save
failure before the correction. They now cover actual EOF before supervisor
settlement, a delayed receiver response after timely save completion, rejection
of a genuinely late save exit, matching consumed raw/wire bytes, every required
exit/EOF and descendant settlement. A real receiver alarm retains the interrupted
pump frame without inventing EOF or successful load facts. The final seven
changed deadline/error/private-evidence cases pass in5.89seconds.

Direct callers exposed stale fixtures rather than permission to weaken
admission. Parent-input assertions now inspect the actual structured original
operation/class/message/errno. Tiny privacy transfers bind producer metadata to
their actual one-layer TAR selection instead of another fixture image.
Lost-allocation assertions read original private owner authority and compare its
token with retained target state; a redacted public reservation is not absence
or successful cleanup. Failed status, unresolved cleanup and protected foreign
state assertions remain required.

A focused154-case batch passed150 cases and failed four CLI callers in41.03
seconds. Adding the canonical `system` selector to their `run` invocation moved
them beyond the obsolete missing-selector failure. The isolated final eight-case
proof still has four passing session cases and four failing CLI cases in0.94
seconds: CLI stderr now contains only the generic NativeError summary, and its
invalid debug-policy case reaches the Docker fixture whereas the session case
refuses first. No private run context was created for those CLI preflight
failures. Main owns that remaining error/debug-policy contract decision; no CLI
production behavior was changed.

Ruff ALL and check-format pass all seven delivery/archive/transfer/fixture paths
and the separately granted CLI caller file. Strict mypy passed the ten scoped
source/caller paths before the shared resolution fixture changed. The final
ten-path invocation reports two new imports in that separately owned fixture
from non-exporting modules; its owner received the exact diagnostics. The first
overbroad caller batch exceeded its100-second command bound and is not a pass.
Its nine observed failures were mapped to the corrected owned fixtures and
three frontend callers missing required resolution evidence. The shared fixture
owner alone will verify those three callers after its source freeze. Whole
integration gates remain Main's responsibility.

The actual large transfer remains failed. Its missing original stage timestamps
cannot establish that this sender race caused the historical failure, nor that
the remote load completed within300seconds. No timer was raised, parser or
identity check removed, stream bound weakened, image reloaded or deleted, or
Docker/SSH/service/registry/build/Git effect performed. The18GiB envelope and
every archive, capacity and settlement guard remain unchanged. Source ownership
returns to Main. Preserve the independently resident44 image and failed history;
Main may separately authorize resident reuse and idle-gated activation, with any
later absent43 validation separately scoped. This ticket remains In progress.

### 2026-12-07 01:10 UTC

Read-only admission confirmed the two current ordinary images are absent on
the pinned Wolf Docker daemon. Local export admission passed. Remote load
observed 73,785,536,512 available bytes against 88,081,432,576 required,
including reserve. Wolf also reported an active session and lobby. Neither
delivery nor beta activation ran. Evidence: `/tmp/g04-readonly-admission.TfMYi50M.jsonl`.
Recheck admission after capacity is restored; recheck idle status before any
configuration change or managed restart.

### 2026-12-07 01:19 UTC

Pinned read-only inventory covered 137 images and 79 containers. The three previously retired images remain absent. The deployed and required recovery images remain present. The only remaining historical project candidate is the superseded 44 image from the failed transfer, with no scoped container, current TOML or live catalogue reference. An exact local copy remains. Its unshared layer chains do not by themselves establish physical reclaim or safe non-use. Next, check the complete current references and recovery role before deciding whether to retire only that Wolf copy. Preserve the failed transfer evidence either way.

### 2026-12-07 01:25 UTC

Retired only the superseded Wolf 44 copy after verifying that it has no current role and that the exact local copy remains. The Docker load filesystem gained 17,790,558,208 available bytes, reaching 91,576,074,240 bytes. Fresh poststate preserved all other image references, all 79 container records, the catalogue, configuration and home, and the running Wolf service. An initial container comparison was order-sensitive; independent readback reproduced all original fingerprints after matching mount order. The historical transfer remains failed and its evidence is unchanged. Private receipt: `/tmp/g04-retire-2127.1ugnjm7h/completed-receipt.json`. Next, perform one maintained transfer of the newer ordinary 44 build after fresh admission.

### 2026-12-07 01:37 UTC

The maintained transfer of the current ordinary 44 failed. Fresh local and Wolf storage, inode and memory admission passed, but the 300-second sender deadline fired before source EOF after 16,251,060,224 raw bytes and 9,116,728,756 compressed bytes sent. The receiver load status, receiver byte agreement and complete EOF were not observed. The image is absent, all owned transfer resources are gone, and protected references, configuration, catalogue and service are unchanged. One session and lobby remained active. No restart, activation or retry ran. Private evidence: `/tmp/g04-v44-delivery.oWeugdil/handoff.json`. Next, distinguish sender processing from downstream backpressure before considering another full stream.

### 2026-12-07 01:40 UTC

[Deadline research](../research/ticket04-v44-delivery-deadline.md) confirmed that this failure differs from the previous settlement race. Neither the current counters nor a one-second local TAR probe identify the bottleneck. The sender deadline measures a pipeline coupled by backpressure. Next, make those waits distinguishable in small local producer and consumer fixtures and preserve the receiver's available facts before cleanup. Do not tune limits or repeat the full stream on the present evidence.

### 2026-12-07 01:55 UTC

The small local fixtures distinguished a delayed producer from a backed-up receiver. Lost-response cases retained the recovered receiver facts privately before deletion and kept the original failed disposition. Final focused tests passed 12 cases; scoped static checks passed. Review found one remaining gap: a failed receipt inspection still permits subsequent removal of its unretained remote evidence. Fix that boundary before another live attempt. No Wolf operation ran in this verification.

### 2026-12-07 02:05 UTC

Failed receipt inspection, unresolved settlement and failed private publication now preserve the owned transfer state and reservation without replacing the original transfer error. A no-entry observation authorizes removal only after a fresh serialized check still finds no receiver entry. Six focused process regressions passed in 9.33 seconds (`/tmp/g04-receipt-final.fVZAQ4/pytest.log`); scoped Ruff lint, format and mypy passed. No Wolf operation ran for this fix. Next, isolate a bounded part of the transfer path before deciding whether a throughput change is justified.

### 2026-12-07 02:10 UTC

The [bounded local probe](../research/ticket04-v44-delivery-deadline.md#windows-across-the-stock-tars) sampled 128 MiB plus 20 KiB from three stock TARs. Parser and gzip CPU reached 63–148 MB/s on the large windows; gzip dominated those samples. Neither the samples nor the earlier transfer distinguish export, sustained SSH goodput or Wolf load backpressure. The fixed deadline requires about 32–33 MB/s over SSH even without startup or settlement overhead. Next, check for a noninterfering window for one short SSH route measurement. Do not repeat the full stream on the current evidence.

### 2026-12-07 02:11 UTC

The [first activity check](../research/ticket04-v44-delivery-deadline.md#fresh-wolf-activity-check) exited without an API response; it did not establish idle. It used a different remote command wrapper from the successful post-transfer observation and did not retain stderr. Next, use that known working read-only command boundary and preserve a refused observation separately. No bulk data was sent or service action taken.

### 2026-12-07 02:14 UTC

The known read-only SSH invocation succeeded and found one session and one lobby. No runner inspection was needed to refuse the probe. Private receipt: `/tmp/g04-wolf-activity-6rf6397z/receipt.json`. No bulk probe, image transfer, activation or restart ran. The verified local receipt guard remains in place. Resume with a fresh idle observation and the bounded route probe; there is still no evidence to justify a throughput change or another full stream.

### 2026-12-07 03:15 UTC

The authorized [bounded SSH and storage checks](../research/ticket04-v44-delivery-deadline.md#authorized-route-and-disk-checks) ran without restarting Wolf or loading an image. SSH delivered all 256 MiB at 262 MB/s including setup. Wolf's Docker temporary filesystem still had about 91.57 GB available, above the 88.08 GB historical admission requirement. No historical disk-rate data was available. The failed run proves the 300-second budget was insufficient for that end-to-end path, not that Docker alone needed longer. The proposed cold-delivery cap revision is open in exploration; no deadline changed.

### 2026-12-07 03:26 UTC

The [Wolf upload launcher](../../../../../README.md#upload-an-exact-local-image-to-wolf) calls `batocera-gow-native prepare-image` with an explicit build manifest and exact target/root authorization. It reuses the existing device-free pipeline, returns loaded or reused with private evidence locators, and fails on unresolved cleanup or evidence. The separate [beta registration launcher](../../../../../README.md#register-a-current-v44-beta-copy) calls the existing registration transaction, including its guarded managed restart. [Image lifecycle policy](../../../../standards/general.md#image-lifecycle) requires the checked-in commands instead of per-run drivers. Shell syntax/help and seven effect-free refusal smokes passed, along with 19 focused pytest cases and scoped Ruff checks. No live transfer, registration or restart ran. The next cold delivery uses the launcher after the deadline decision; acceptance boxes are unchanged.

### 2026-12-07 04:02 UTC

The cold sender and remote-load caps are now 600 seconds each, under the unchanged 900-second whole limit. The framed receiver already enforces its supplied duration. The private sender record now captures time to its first observed source byte. Fifteen focused deadline, settlement, transfer and admission cases passed in 14.03 seconds with an isolated pytest temp root. Scoped Ruff lint and format, mypy and Basedpyright passed. No live effects ran in this tranche. Next, make one maintained cold upload and verify the actual sender, receiver and daemon facts.

### 2026-12-07 04:12 UTC

The [cold v44 upload](../research/ticket04-v44-delivery-deadline.md#verified-cold-v44-delivery) passed through the checked-in launcher in 420.722 seconds including cleanup. Wolf passed fresh storage admission. The sender and receiver matched bytes and archive metadata; all three exits were zero, all required EOFs and owned settlement were observed, and independent inspection matched the complete config and all six ordered layers. Prior protected image references, containers, catalogue, configuration, template home, and Wolf/Pulse were unchanged. The same session and lobby remained active, so registration and restart did not run. No retry or retirement ran. Resume with the same resident image, fresh idle evidence and the guarded beta launcher. The previously reported all-files secret-baseline refusal remains a separate final gate.

### 2026-12-07 04:20 UTC

Fresh read-only Wolf observation again confirmed the resident v44 complete config and six ordered layers. One session and one lobby still prevent guarded registration. No restart or other Wolf change ran. The exact intended 43.1 was absent at the same observation. Local read-only comparison found the baseline has no changed candidate identity or review decision; only its generation timestamp and line numbers differ from the index. The configured final gate was not rerun on the same unstaged input.

### 2026-12-07 05:31 UTC

The user reaffirmed restart authority. A fresh pinned read-only check still found one session and one lobby. Registration requires idle regardless of restart authority, so no activation, restart or repeat upload ran. The public 43.1 checksum that moved in the secret baseline now has a scoped inline allowlist, and a standalone scan confirmed the line is no longer flagged. The configured hook checks for unstaged baseline changes before scanning; the pragma does not clear that separate gate.

### 2026-12-07 05:44 UTC

The beta copy now carries `--allow-session-interruption` as one strict boolean
through both checked requests and the final activity checks. The default still
refuses valid busy observations. Authorization does not waive failed or
incomplete observations or change the image, config, service or backup guards.
The isolated payload tests also caught missing imports in the packaged source;
the archive now includes the actual stdlib dependency closure for native storage
admission without adding an operation.

The final scoped beta/remote-payload and shared activation selection passed 91
tests in 23.25 seconds. The tests exercised busy activation with one fixture
managed restart and catalogue readback, default refusal in both phases, and
malformed or failed observations before config replacement. Other cases
preserved protected image/config/service refusals and partial-effect receipts.
Ruff lint and format, strict mypy and Basedpyright passed on the five changed
Python files; the launcher passed `bash -n`. No live activation, Wolf restart,
Docker, SSH or Git operation ran in this tranche. Leave the live acceptance box
unchecked until the coordinator verifies the actual service and catalogue.

### 2026-12-07 05:50 UTC

The authorized beta launcher refused during managed-service preflight, before writing configuration or restarting. It retained `ManagedServiceError` wrapping `ValueError`, but not the underlying reason. Independent readback confirmed the original service epoch, TOML, catalogue, 18 observed home identities, 79 containers and exact resident v44 were unchanged. No beta entry or home appeared. Diagnose the snapshot predicate read-only before any further effect.

### 2026-12-07 05:53 UTC

Pinned read-only diagnosis recovered the original `Writable service path` predicate. The unit resolves through root-owned `/nix/store`, mode `01775`, GID 30000. The [Nix multi-user installer](https://github.com/NixOS/nix/blob/2.34.9/scripts/install-multi-user.sh#L712-L716) deliberately sets that mode. The snapshot stopped before inspecting the runner process, so full service admission remains unverified. The original service epoch and unit bytes did not change. No restart or second activation ran.

### 2026-12-09 08:16 UTC

Reviewed the settled capacity, deadline, pipeline and identity
evidence. The exact v44 build `969a857215944ddb8912f6ac691468fd`
also supplied new cold and reuse receipts through the maintained
runner. The cold transfer settled in 280 seconds, with original save,
SSH and load exits zero, complete EOF and verified loaded image.
The next invocation reused the same image without a transfer record.
All nine configured all-files hooks, including Detect Secrets, passed.
No extra transfer, beta registration, restart or Git mutation was
needed to close this ticket.
