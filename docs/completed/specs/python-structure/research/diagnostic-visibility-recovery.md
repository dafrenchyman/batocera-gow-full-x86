# Research: retained diagnostic visibility recovery

## Question

Can a temporary nonshipping administrative helper obtain genuine reference
visibility and safely retire the retained diagnostic snapshot and reservation,
without changing maintained application/tests, the installed wheel, normal
images or existing non-use and ownership checks?

Recovery completed after authorized shutdown of the implicated Steam container.
The unchanged full non-use guard retired the original snapshot, then independent
admission confirmed reservation reconciliation. No reference-view replacement
or new cleanup backend was implemented. Rejected methods below stay rejected.

## Context

The [accepted design boundary](../explore.md#bounded-nonshipping-administrative-recovery-design)
permits ordinary design and a revised specification for review only. It does
not authorize helper implementation, target operations, process/service control,
forced cleanup or a completion waiver. The existing Ready specification remains
the approved implementation contract until a revision is reviewed.

[Ticket26](../tickets/26-integrated-preservation.md) has cleared this recovery
blocker. Its earlier
[process observation](execution-boundaries.md#producer-coupled-process-observation-outcome)
found a live process with empty mount views, not non-use. Later fresh ancestry
identified Steam. The operator separately authorized server-container control,
and shutdown allowed unchanged guarded retirement and reconciliation to finish.
Normal-image qualification remains incomplete and is not supplied by recovery.

## Method

Read-only repository and primary Linux reviews examined the guard and namespace
semantics. A second pass challenged a narrower actual-object/mount-ID proposal.
Coordinator inspection checked reference-view binding, checked-source delivery,
namespace installation, proc magic links and managed lookup behavior.
The source-review and local-preparation passes ran no target operation. Their
new checks and the subsequent separately authorized observation are recorded
below. No recovery implementation, namespace change or original-test replay
occurred.

Kernel-source findings below concern upstream v6.12 unless stated otherwise.
The target kernel, backports and available APIs have not been established.
Workstation kernel identity does not establish target support.

## Evidence

### The existing guard binds a table to its root and actor

`src/batocera_gow/host/output/retention_matches.py:114-225` checks the actual
object before pruning proc-internal pathname probes. Incomplete original inode
coverage, an unavailable object or a protected-device object cannot authorize
pruning. A usable proc row must identify a unique deepest covering proc mount
with the actual device. Ordinary ancestors above that mount still receive inode
probes.

The cached view binds actor, actor-root identity and raw actor table. The guard
rechecks root/table before and after probes, which run through that actor's root.
An empty table explicitly refuses because a chroot can hide the containing
mount. Replacing only table bytes would either fail those checks or misattribute
provenance. Observer-coordinate mountpoints cannot feed actor-root probes
unchanged.

The parser validates but does not retain mount IDs in its returned rows.
The cached view retains mountpoint/device/filesystem, not a complete cross-root
mount-identity proof. See `host/output/mounts.py:14-63` and
`host/output/retention_matches.py:17-24,154-168` beneath the installed package.

### Empty mountinfo does not establish an empty namespace

[Linux v6.12 proc mountinfo](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c#L133-L295)
captures the selected task's namespace/root when opened and omits mount-root
paths outside that root through
[`seq_path_root`](https://github.com/torvalds/linux/blob/v6.12/fs/seq_file.c#L507-L530).
A successful empty read can therefore coexist with a live task and retained
references. This explains a possible mechanism, not the cause of the observed
process's empty view.

### Proc readlink text is not an object-ancestry proof

[Proc FD lookup](https://github.com/torvalds/linux/blob/v6.12/fs/proc/fd.c#L175-L193)
retrieves the file's stored path.
[Proc magic-link dereference](https://github.com/torvalds/linux/blob/v6.12/fs/proc/base.c#L1790-L1855)
jumps to that path. Readlink instead formats it through
[`d_path`](https://github.com/torvalds/linux/blob/v6.12/fs/d_path.c#L250-L295),
using the caller's filesystem root. Replaying the resulting text can lose mount
placement and object identity.

Namespace equality and directory inode equality do not prove full view coverage.
Kernel reachability concerns both mount and dentry ancestry, as implemented by
[`is_path_reachable`](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L4285-L4309).
An observer root above the actor root can still hide other namespace mounts.
Readlink of one's own root producing `/` is not proof of an unrestricted root.

Even a complete attached-mount table is not a complete reference inventory.
[`chroot`](https://man7.org/linux/man-pages/man2/chroot.2.html) does not change cwd
or open FDs. [`MNT_DETACH`](https://man7.org/linux/man-pages/man2/umount.2.html)
can leave live references outside the attached table. Foreign-mount FDs, bind
aliases, overmounted objects and deleted/unreachable objects need actual-object
and mount-placement evidence. Unknown correspondence must remain incomplete.

### Possible additional evidence is platform-dependent

Upstream v6.12 provides namespace-selected metadata paths in
[`listmount`/`statmount`](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L5118-L5424)
and namespace inventory metadata in
[`nsfs`](https://github.com/torvalds/linux/blob/v6.12/fs/nsfs.c#L130-L261).
Their ABI, permissions, root selection, count convention and actual availability
need target-specific admission. Current
[`statmount` documentation](https://man7.org/linux/man-pages/man2/statmount.2.html)
and older kernel source describe different namespace-FD interfaces. Do not infer
support from a recent manual or substitute guessed structures/syscall numbers.

A disposable observer's own
[`setns`](https://man7.org/linux/man-pages/man2/setns.2.html) is a different
possibility. In
[v6.12 mount-namespace installation](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L5745-L5788),
it changes that helper's namespace/root/cwd and requires capabilities. This is
not a strictly read-only operation and is not an accepted method or authorized
effect. Entering an actor's restricted root alone would not restore full view.

### Existing guards and delivery remain separate obligations

`src/batocera_gow/host/remote_payload/native/retention/references.py` combines
original pins, machine identity, all-state container declarations, shared-root
provenance and complete local reference scanning. Snapshot retirement in
`host/development/remote.py:264-301` runs full non-use twice, including immediately
before removal. Reservation and local-workspace settlement remain separate.

Checked native delivery already uses installed dependencies and a bounded
`GOWSRC1` frame through `host/native/transport/{sources,ssh,delivered}.py`.
There is no public alternate-reference-view selection in these interfaces.
A future isolated administrative source copy would need explicit review; it must
not replace normal packaged acceptance or become a permanent alternate protocol.

### Prepared local witness and verification

The approved disposable collector and host operator are prepared. New focused
ordinary-user checks passed, 143 cases in1.93 seconds, through the genuine
noneditable verification interpreter with isolation and bytecode disabled.
They imported all five temporary Python files. The standalone collector is
29,563 bytes against the32KiB delivery bound. Local preparation ran no entry
point, default workstation observation or target operation.

The checks use synthetic kernel records and owned local files, pipes and raw
FD capture. They cover original binding, identity/root/namespace/table changes,
mount grammar and ambiguities, quota/EOF/deadline refusal, handle closure,
private projection, independent exit/EOF/settlement and late publication failure.
These are new checks, not original-test or helper-entry replay.

Source review removed a proposed table fingerprint before execution. Stability
uses direct bounded in-memory byte comparison. The parser also accepts a mount
source named `-` without mistaking it for a second grammar separator.

The prepared observation is limited to the original actor's identity
metadata and mount-namespace object, the observer's namespace/root and own
proc mountinfo/fdinfo, bounded machine identity, and kernel release/architecture.
It does not inspect actor mountinfo again, enumerate actors/tasks/FDs, follow FD
targets, traverse the snapshot, read process bodies/environment/maps/memory, or
access device/media/file contents. Kernel stat command text is discarded.

Reader bounds are4KiB input plus one overflow sentinel,5s input EOF,15s
observation and a30s alarm set before input. Mountinfo reads are at most4MiB
plus one sentinel each, with32,768 rows checked before materialization. Owned
fdinfo is4KiB, identity stat16KiB and machine identity128B. Aggregate metadata
read bytes stop at9MiB plus one overflow sentinel; at most eight owned handles
are live. Output is64KiB. Exhaustion latches and forbids further observation.

The host uses one generic SSH exchange, at most45s within a shared60s deadline,
under the proposed75s outer timeout and10s kill grace. Actual raw exchange facts
are retained before custom JSON admission. Native `payload_received` remains
unchanged. Eight fixed private regular leaves are capped at1MiB each,8MiB total.
Console descriptors and file-size limits restore on success and failure.

Source files are read-only and future invocation data belongs in a distinct
owned private sibling, allocated exclusively after fresh authorization. No
invocation or authorization data was created during preparation.

Limits remain substantial. Endpoint equality does not exclude ABA. Metadata
completion is not ancestry, namespace-wide coverage, non-use or retirement
proof. The later authorized entry/SSH boundary refused at initial actor admission,
as recorded below. Earlier private metadata records may remain after a later
failed host outcome; actual exit and final public outcome still govern
observation acceptance.

### Authorized observation refused at the saved process pin

The operator ran once and exited2 in1.32 seconds. Its structured outcome was
`refused`, with `changed-identity`; metadata completion and all non-use,
cleanup and packaged-acceptance flags remained false. The one-shot grant is
consumed. No retry or follow-on target operation ran.

Machine identity matched. The initial process sample matched the recorded proc
device and start epoch, but its proc-directory inode differed. The strict saved
tuple check therefore stopped collection before actor/observer namespaces,
observer root/table or kernel-version metadata. These missing facts stay unknown.
This does not prove process replacement or explain the inode change.

The actual SSH child returned0, with exit observed, both EOFs, local settlement,
no timeout,662 stdout bytes and no stderr bytes. Raw response matched the
retained response; admitted projection matched the final record. Native
`payload_received` remained false. Local settlement is not independent
remote-absence proof.

The first local authorization-data command had a quoting syntax error before
execution or protected reads. Corrected local preparation created the private
input; only one operator/SSH attempt ran. No maintained source, existing tests,
wheel, image, original report, snapshot or reservation was changed.

Upstream v6.12
[`proc_pid_make_inode`](https://github.com/torvalds/linux/blob/v6.12/fs/proc/base.c#L1934-L1968)
assigns a newly created proc inode through `get_next_ino()`. Its
[`pid_delete_dentry`](https://github.com/torvalds/linux/blob/v6.12/fs/proc/base.c#L2080-L2098)
distinguishes immediate dead-task removal from LRU retention. These facts do not
establish the target's actual cause or kernel version.

The maintained scanner establishes a fresh full tuple for each scan and checks
it after that scan in
`src/batocera_gow/host/output/local_references.py:141-161,251-281`.
It does not require a previous invocation's proc-directory inode. Reusing the
older tuple as a durable observation selector is an additional temporary-witness
condition, not the maintained guard's per-scan contract.

### Per-observation revision local verification

The separate revision passed221 focused cases in0.86 seconds through the
isolated genuine verification interpreter. Only the two new-copy test files
ran, importing all five temporary Python files. Collector source is31,105 bytes
against the unchanged32,768-byte bound. No entry point, default workstation
observation, original test/helper entry or target operation ran.

Private schema2 and fixed `per-observation` mode distinguish this observation
contract. The original input binding remains intact; the captured current full
tuple is separate. Selection requires recorded machine/PID/device/start epoch.
Every held and numeric-reopen sample must match the fresh in-query tuple.
Saved proc-inode comparison is informational, not admission.

Public `selection_match`, `identity_stable` and `saved_proc_inode_match` replace
the ambiguous old `identity_match` field in this separate prototype.
`historical_continuity_proven` is fixed false, alongside the existing false
non-use/cleanup/packaged-acceptance flags. Old mode/version/authority cannot
authorize or be accepted as this mode.

Checks cover changed-saved-inode admission with a stable fresh tuple, initial
device/epoch/machine refusal before unrelated reads, every full-tuple component
at both later endpoints, truthful partial data, strict binding/mode/version,
privacy and all inherited quota/EOF/deadline/capture/settlement failures.

The read/capture/budget envelope is unchanged. The new authority operation is
`namespace-root-window-metadata`; it requires a new exact grant. Source files
are read-only, with no invocation or authorization data created. The strict old
witness/refusal and all maintained code/tests, wheel, images and ownership
guards remain unchanged. CLI/target execution of this mode is still unproved.

### Per-observation target result

The separate main-user-authorized operator ran once in1.22s. Outer/operator
exit2; actual SSH/helper exit0, observed exit, both EOFs, local settlement,
no timeout, native payload flag stillfalse. Retained raw stdout833B/stderr0B
matches the saved response; reader projection matches the final result.

Machine, selected proc device/start epoch and the full current tuple were
stable. Saved proc inode comparison isfalse. Actor namespace samples match
each other; observer namespace samples match each other; their actual objects
are different. Observer root samples are stable. Result ispartial with
`mountinfo` failure: neither parsed table nor kernel metadata was retained.
No metadata query was repeated. The grant is consumed.

These are current-window metadata facts, not historical continuity, ownership
or non-use. The observed namespace difference excludes a same-namespace
observer-table fallback for this observation. It supplies no alternate
namespace view, complete ancestor coverage or safe recovery method.

Static comparison found a real temporary-parser gap: it requires every backing
root to begin with slash. The maintained parser already accepts constrained
namespace-name roots for nsfs. Linux6.12
[nsfs_show_path](https://github.com/torvalds/linux/blob/v6.12/fs/nsfs.c#L353-L366)
emits that form, and
[show_mountinfo](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c#L137-L151)
uses the filesystem-specific path. This is source evidence, not proof of the
target kernel or offending row; the collector did not retain raw table data.

A separate source copy at
`/tmp/gow26-corrected-window-witness.vbsYRMM4` now matches the maintained
constrained nsfs grammar, retains bounded kernel metadata before table parsing
and distinguishes categorical record/field/number/path/filesystem refusals.
All original identity, privacy, quota, deadline and non-use limits remain.
Its new operation is `namespace-root-window-metadata-corrected`; all previous
operations are rejected. No real invocation/authorization data was created.

After the final source edits, the genuine isolated verification interpreter
ran only this copy's `test_reader.py` and `test_proposal.py`:234 passed in0.68s.
Those checks import all five copied sources and cover eight valid namespace
name forms, rejected invalid relative roots/mountpoints, retained kernel
metadata on table refusal, in-window identity/namespace/root stability,
deadlines, quotas, output privacy and fresh authority. Standalone reader
size31,524B is within32,768B. Total check command1.86s.

All five source files are now0444 and the directory0555. Both earlier frozen
witnesses/results are unchanged. No entrypoint/default observe or target
execution occurred for this corrected copy. A new literal review and exact
main-user grant are required before invocation. This metadata-only correction
does not change maintained application code, tests or guards.

### Corrected witness target result

The separately authorized corrected operator ran once in1.17s. Outer/operator
and actual SSH/helper exit0; exit observed, both EOFs, local settled, no
timeout, native payload flagfalse. Raw stdout1300B/stderr0B matches the saved
response and the reader projection matches final. No query was repeated.
This grant, like the two earlier metadata grants, is consumed.

Metadata statusobserved/complete with no failure. Machine and selected proc
device/start epoch match; the full current tuple is stable. Saved proc inode
comparison remainsfalse. Namespace objects are individually stable but actor
and observer objects differ. Observer root is stable. Both parsed tables
are present and their raw bytes match:168 visible rows.

The root row isunique/ext, backing root and mountpoint slash, not self-parent;
parent chainmissing. The proc row isunique with root parent. This complete
bounded metadata collection is not full namespace-root visibility or ancestry
proof. It cannot admit the same-namespace/full-root observer fallback.

Kernel metadata is present. The privacy-safe reported family is6.12-6.14 and
architecture classx86_64. This selects primary-source feasibility research,
not a claim that any syscall is enabled, privileged, sufficient or safe on the
target. No new syscall, namespace entry, snapshot traversal, resource adoption,
recovery or cleanup occurred.

Successful corrected parsing does not recover the earlier offending row or
prove the historical failure cause. All frozen copies and original outcomes
remain. No maintained application/test/guard or Ready contract changed.

### Foreign metadata API and guard-equivalence review

Two independent source-only reviews and coordinator inspection compared
upstream6.12,6.13 and6.14 with the maintained matcher. No commands, target
queries, syscall probes, implementation or file changes ran in those reviews.

The upstream numeric foreign-namespace API is real, but conditional:

- Namespace identity: requests use namespace sequence ID, not nsfs inode or
  mount-link text. `NS_GET_MNTNS_ID`/`NS_MNT_GET_INFO` expose it.
- Request/admission:32-byte `mnt_id_req`, namespace-relative `CAP_SYS_ADMIN`,
  LSM and runtime availability are separate requirements. Nonzero `spare`
  fails validation, so the apparent FD branch is not usable in these versions.
- Default root: `grab_requested_root` selects an internal-root child. Default
  listing covers that subtree; root-only namespaces may return `ENOENT`.
  Capability does not remove the descendant filter.
- Broader graph: an explicit known-parent origin can broaden enumeration, but
  statmount pathnames retain the separately selected root. Basic parent IDs
  are actual, not rewritten to make that root self-parent.
- Fields: admit returned masks and bounded strings. In6.12 an unavailable
  mountpoint can be empty with its mask set;6.13/6.14 change string behavior.
- Consistency/effects: IDs are not attachment stability; locks are per call.
  Counts/pages are not atomic and equal endpoints do not exclude ABA. Storage
  limits do not bound traversal work. Some masks invoke filesystem callbacks;
  namespace handles affect lifetime.

Primary references:

- [6.12 root selection and statmount admission](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L5117-L5179);
  [listing and subtree filter](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L5364-L5423).
- [6.12 request validation/dispatch](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L5253-L5481),
  [6.13](https://github.com/torvalds/linux/blob/v6.13/fs/namespace.c#L5381-L5610),
  [6.14](https://github.com/torvalds/linux/blob/v6.14/fs/namespace.c#L5441-L5670).
- [6.12 namespace ioctls](https://github.com/torvalds/linux/blob/v6.12/fs/nsfs.c#L130-L199)
  and [ABI](https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/nsfs.h#L19-L43).
- [6.12 statmount strings/basic IDs](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L4943-L4998),
  [6.13 root selection](https://github.com/torvalds/linux/blob/v6.13/fs/namespace.c#L5231-L5262),
  [6.14](https://github.com/torvalds/linux/blob/v6.14/fs/namespace.c#L5291-L5322).

The maintained guard consumes more than mount-tree rows:

- Original authority, object/snapshot identity, Docker declarations and
  shared-root provenance: `native/retention/history.py`, `native/state.py`,
  `native/development.py`, `native/context.py`, `native/retention/references.py`
  under `host/remote_payload/`.
- Full proc/task inventory, per-scan lifetimes, cwd/exe/root/FD/mapping/argument
  observations and sys loop backing: `host/output/local_references.py:46-342`.
- Actual identity/ordinary ancestors: `host/output/retention_matches.py:101-112,192-278`.
  Descriptor stat is retained, not an actual path handle; ancestors reopen
  through actor root.
- Proc pruning: `retention_matches.py:114-190` independently reads actor bytes,
  rejects empty bytes, binds actual object/root/table and rechecks root/table
  around probes. Replacing only `_read_text` does not cover this path.
- Mount/backing/overlay aliases: `host/output/mounts.py:87-118`,
  `reference_matches.py:77-123`, with exact shared-root exemptions.
- Repeated non-use/settlement: `native/retention/references.py:84-204`,
  `host/development/remote.py:264-301`, then separate reservation/local/lease
  settlement.

Foreign or detached FD/root/cwd paths can survive outside the actor's attached
namespace tree. Direct inode equality with a candidate directory does not
cover every descendant. Proc readlink uses observer coordinates; the matcher
probes through actor root. Root-clamped ordinary parents, attachment changes
and callback/lookup effects remain independent obligations. See
[actual FD path](https://github.com/torvalds/linux/blob/v6.12/fs/proc/fd.c#L175-L193),
[root-clamped parent walk](https://github.com/torvalds/linux/blob/v6.12/fs/namei.c#L1970-L2001)
and [d_path coordinates](https://github.com/torvalds/linux/blob/v6.12/fs/d_path.c#L250-L295).

Disposition: reject observer-table substitution, text-read-only replacement,
foreign rows alone, and count/ID agreement as sufficient recovery methods.
`SnapshotUpload.retire(check_nonuse=...)` is a mechanical seam, not proof that
an alternate callback preserves the guard. Snapshot retirement also does not
settle the reservation or local workspace.

The next hypothesis was source-reviewed and rejected below: could the existing
actual-object stat observation also capture `STATX_MNT_ID_UNIQUE`, bind the
actual reference to a complete attached-parent chain, and prove all possible
ordinary ancestor devices disjoint from the complete protected-device set?
This would require exact stat/statx lookup-effect equivalence, filesystem
proof that reported inode devices agree with superblock devices, coverage of
all ordinary parents and aliases, unchanged identity/inventory/second-pass
checks, and explicit refusal for foreign/detached/unsupported cases. It is
not a claim that mount metadata alone suffices or that this target qualifies.
No FD-target observation, new helper or target probe is authorized.

### Actual-reference ancestry hypothesis disposition

An independent critical review rejected the proposed parent-chain coverage
lemma. It does not prove every alternative impossible; it proves that this
actual-mount/device inference cannot replace every existing ancestry probe.
No further target read is needed to establish that negative result.

Illustrative stable counterexample, not an observed target configuration:

- Observer root is `/`; actor root is `/jail`; namespace root device isD0.
- FilesystemA/deviceD1 is mounted at `/jail/a`; filesystemB/deviceD2 at
  `/jail/jail/a`. The protected candidate isB's root.
- Actor FD `/a/file` refers toA. Actual mount chain devicesD1/D0 excludeD2.
- Observer readlink returns `/jail/a/file`. The matcher replays its ancestors
  through actor root, so its `/jail/a` probe reaches `/jail/jail/a`: protectedB.

Thus even perfect actual-object and parent-chain identity, device semantics
and stability do not establish devices reached by the existing independent
pathname replays. Other alias checks may separately protectB; that does not
prove the proposed ancestor replacement equivalent. Mappings and container
binds also reach the ancestor path without descriptor provenance.

The distinction is explicit at
`host/output/retention_matches.py:192-236,250-279` and the kernel's
[observer-root d_path](https://github.com/torvalds/linux/blob/v6.12/fs/d_path.c#L250-L295)
versus [actual FD path](https://github.com/torvalds/linux/blob/v6.12/fs/proc/fd.c#L175-L193).

Primitive research does not repair that gap. Successful statx can associate
inode metadata and unique mount ID with one resolved kernel path, but its
expanded request mask reaches filesystem getattr and does not generally prove
unchanged lookup effects. See
[vfs_statx_path](https://github.com/torvalds/linux/blob/v6.12/fs/stat.c#L248-L271).
Prior proc admission does not constrain a later pathname lookup to proc.
No generic filesystem-device equality or effect-safe reopening is admitted.

All reviewed mount-view substitutions and this ancestry-elimination
hypothesis are rejected as sufficient methods. No recovery helper is accepted.
The existing reference-coordinate mechanics cannot simply be bypassed.

Local design is now permitted for a separately specified nonshipping
per-reference coordinate/proof backend whose ancestry mechanics may differ.
Genuine complete non-use, every reference category, original identity and
ownership, alias coverage, deadlines, both non-use passes and settlement
remain mandatory. Unsupported or missing evidence must remain protective.
No safe backend or target qualification is established. Source proof and
specification review precede implementation; new FD/root observations and
all target effects require separate precise grants. Maintained application,
tests, wheel, normal images and acceptance requirements stay unchanged.

### Supplying-proc backend source contract: provisional

Source review supports a narrower primitive than the rejected UNIQUE-mask
proposal. For an existing default-following metadata stat, request exactly
`STATX_BASIC_STATS` with `AT_NO_AUTOMOUNT` and default synchronization, using
the same pathname bytes/base. The kernel's normal stat path already uses
that mask/flag combination. Statx additionally copies the legacy mount ID
from the same resolved path without requesting an extra filesystem mask bit.
See [6.12](https://github.com/torvalds/linux/blob/v6.12/fs/stat.c#L248-L346),
[6.13](https://github.com/torvalds/linux/blob/v6.13/fs/stat.c#L285-L375)
and [6.14](https://github.com/torvalds/linux/blob/v6.14/fs/stat.c#L285-L378).

This is conditional VFS equivalence, not syscall-policy equivalence: seccomp,
libc routing, ABI, copy-out fields and missing masks still need admission.
Do not add EINTR retries, forced synchronization or UNIQUE bits. A private
typed observation should expose only admitted fields rather than fabricate
a complete Python stat result with missing timestamps or other values.

Legacy IDs are globally allocated and freed at final mount cleanup. Holding
an owned proc inventory directory FD prevents its ID from being reused.
If one successful actual-reference observation returns that pinned ID, it
identifies that exact mount, not a similarly named actor mount. This does not
freeze attachment or bind an earlier readlink result to a reused FD number.
Sources: [allocation](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L237-L251),
[held path](https://github.com/torvalds/linux/blob/v6.12/fs/open.c#L907-L925)
and [cleanup](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L1351-L1456).

The alternate inventory must explicitly retain its readable directory handle;
maintained `Path.iterdir()` does not expose one. FD-based scandir duplicates
that owned directory FD, not a target file. BASIC-only statx with
`AT_EMPTY_PATH` on the owned FD can bind its legacy ID without an own-fdinfo
pathname read. This adds an owned-FD getattr operation and extends mount/
superblock lifetime; neither effect may be called free.

The provisional actual-reference proof is restricted to the exact supplying
proc mount, admitted as namespace-attached proc root `/` at canonical `/proc`,
with no protected inode on its device. It retains direct inode matching,
shared-root translation and canonical matching; success must not return
early past those checks. Other reference categories receive no shortcut.

Root exclusion needs an implementation-specific filesystem profile, not
root-looking strings or `STATX_ATTR_MOUNT_ROOT` alone. A possible ext4 profile
uses its fixed root inode2, actual root/mount association, backing-root checks
and direct protected-inode comparison. Source:
[root constant](https://github.com/torvalds/linux/blob/v6.12/fs/ext4/ext4.h#L316),
[s_root installation](https://github.com/torvalds/linux/blob/v6.12/fs/ext4/super.c#L5454-L5473)
and [getattr](https://github.com/torvalds/linux/blob/v6.12/fs/ext4/inode.c#L5543-L5602).
Recorded `ext` is not exact profile qualification. Every higher parent needs
complete attached ancestry and admitted inode-device semantics; btrfs, for
example, can report a subvolume device rather than superblock `s_dev`.

Two whole-guard gates remain unresolved:

- Relevant placement must hold during the reference observation; endpoint
  equality alone does not exclude ABA. A source-only candidate is an owned
  observer mountinfo poll watch: its opened namespace and poll-event baseline
  can signal changes. Coverage, counter narrowing/wrap and binding must be
  audited before it can establish a stability premise.
- Every namespace-root/attachment/backing/overlay consumer still needs
  complete alias coverage. Root-only foreign queries, hidden siblings,
  missing coordinates and unknown filesystem semantics must refuse rather
  than inherit the empty-table scanner's no-op as evidence.

The poll candidate is not yet admitted. Sources:
[opened namespace/event](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c#L21-L39),
[baseline capture](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c#L250-L279)
and [event updates](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L971-L989).
The local `/proc` mountpoint cannot simply be renamed while mounted:
[vfs_rename](https://github.com/torvalds/linux/blob/v6.12/fs/namei.c#L4985-L5001).
That fact alone does not prove complete topology or ordinary-parent stability.

Integration must use an explicitly selected coherent isolated source candidate,
not alter installed resources or pretend administrative results qualify the
normal wheel/images. The installed SSH transport always assembles installed
dependencies (`host/native/transport/{sources,ssh}.py`); a changed temporary
backend therefore needs an explicit coherent bundle/loader design, not an
implicit resource overlay. Preserve normal source/control framing and genuine
payload settlement. Keep original retirement and reconciliation handlers,
both non-use calls, identity gates and snapshot-before-reservation ordering;
do not manually delete state after a partial result.

No implementation, new private observation, target probe or qualification
follows. The source contract is provisional until both whole-guard gates and
the supported profiles/effects are closed.

### Root-only task-namespace certificate

An independent source review established a narrower construction invariant
for upstream6.12-6.14: a live task-enterable, nonanonymous mount namespace's
underlying root is initial rootfs or a clone preserving that root's superblock
and dentry. Initial rootfs selects ramfs/tmpfs with an anonymous device whose
major iszero. Initial construction and namespace copying are the only
nonanonymous root constructors; arbitrary detached roots are anonymous and
cannot be installed by setns.

Sources:

- [initial root](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L5483-L5512),
  [copying](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L3877-L3994),
  [installation restrictions](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L5745-L5787).
- [rootfs selection](https://github.com/torvalds/linux/blob/v6.12/init/do_mounts.c#L500-L527)
  and [anonymous device allocation](https://github.com/torvalds/linux/blob/v6.12/fs/super.c#L1202-L1300).
- Corresponding [6.13 construction](https://github.com/torvalds/linux/blob/v6.13/fs/namespace.c#L5611-L5640)
  and [6.14](https://github.com/torvalds/linux/blob/v6.14/fs/namespace.c#L5671-L5700).

Therefore a consistently bound root-only task namespace cannot have an
attached direct alias of protected original ext4 directories whose admitted
device major ispositive. This differs from pretending a failed foreign-root
query returned an empty complete graph. `NS_MNT_GET_INFO` subtracts the root;
zero alone also permits internal countzero during teardown, so active
namespace lifetime, live-task/nonanonymous binding and consistency are required.
See [count production](https://github.com/torvalds/linux/blob/v6.12/fs/nsfs.c#L130-L152).

This lemma supplies neither interval-wide absence nor FD/cwd/root/mapping
coverage. It does not cover anonymous detached trees or arbitrary
namespace-FD consumers. Unknown applicability or binding remains protective.
Numeric foreign root-only enumeration remains unavailable; this is a distinct
source-derived certificate with its own conditions.

### Closing-boundary and watch dispositions

Critical review supports the pointwise current-ancestry lemma: a surviving
file retains its `f_path` mount, not its historical mountpoint parent chain.
The same continuously pinned proc mount's genuine current attachment can
therefore classify earlier observed files on that mount without asserting
where it stood during each earlier lookup. See
[file path lifetime](https://github.com/torvalds/linux/blob/v6.12/fs/open.c#L907-L925),
[current mount/dentry traversal](https://github.com/torvalds/linux/blob/v6.12/fs/d_path.c#L104-L195)
and [attachment updates](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L993-L1112).

It still requires actual closing parent edges, true root/profile admission,
all higher ancestors and every independent consumer check. A `/proc` lookup
returning the pinned ID can follow a symlink and is not alone an attachment
proof. Multiple closing reads are not simultaneous. Recheck every field used
by the inference, not just the final local root/proc identities.

The mountinfo poll watch is rejected as an unconditional stability proof:
its baseline/comparison narrows the global u64 event to int, so even one
watched update can alias a stale baseline after unrelated global advancement.
Short deadlines do not prove otherwise. Another namespace can also rename
the shared proc mountpoint directory without an observer mount event; the
EBUSY restriction is namespace-local. Sources:
[poll](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c#L21-L39),
[event updates](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L971-L989)
and [local mountpoint test](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L845-L875).
A detected event must latch refusal; a quiet poll is not proof.

The original guard is sequential and repeats selected root/table, process
identity, container/shared, machine and object checks, then runs two full
non-use calls before retirement. It does not repeat every PID/task/FD
inventory or freeze the host. New metadata joins need their own stable-input
and temporal argument; original races cannot justify missing provenance.

Proc ordinary ancestry also does not describe arbitrary private kernel state.
An open mountinfo file can retain an earlier task root and namespace in
`file->private_data`; see
[open/release](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c#L239-L301).
No generic proc-file classification may claim those hidden references absent.
Supported kinds and limitations must be explicit; unknown evidence protects.

### Missing descriptor input before further design

The earlier exact-process collector counted descriptors twice but did not
collect their target links or followed-target metadata. Its
`actor_metadata()` at
`/tmp/gow26-process-admission.OI7WIdso/reader.py:178-205` retains counts and
root/exe/namespace links only. Thus12 descriptors is not12 classified targets.
The failing reference has not been established to be a proc file at all.
The maintained empty-view branch can be reached for other unprotected
filesystem devices, including ordinary character-device paths.

Further proc-only design would assume a missing input. The approved narrow
next step is local preparation of a separate descriptor collector: read bounded
target links plus ordinary followed file-type/device/inode/rdev metadata for
the selected process family. Do not add namespace ioctls, mount-count/root
collection, target-file opens/duplication/content reads or a cleanup backend.
Results remain diagnostic metadata, never non-use or cleanup permission.

A real finite profile may later distinguish specifically admitted kinds,
rather than every proc file. For example, source root-directory operations
and the standard null character device have different private-state
contracts from captured mount-view files:
[proc root operations](https://github.com/torvalds/linux/blob/v6.12/fs/proc/root.c#L331-L372),
[null operations/dispatch](https://github.com/torvalds/linux/blob/v6.12/drivers/char/mem.c#L649-L736)
and [memory-device major](https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/major.h#L11).
These are candidate design distinctions, not target classification or an
accepted success domain.

The user clarified that ticket26 must continue with only necessary acceptance
work, then approved
`python_structure_minimum_recovery_preparation=prepare_only_bounded_descriptor_metadata`.
This permits the narrow local source preparation and focused ordinary checks,
not target invocation. Preserve original machine/PID/device/start-epoch
selection, establish and recheck a full current process pin within the query,
and treat the saved proc inode as informational under the already accepted
per-observation mode. No historical continuity or resource-ownership adoption
follows. Review source, private capture, metadata effects, quotas and settlement
before a separate exact target grant.

The prepared reader and host operator passed36 new focused ordinary cases.
The21,867-byte standalone reader collects no root/exe/mount/namespace/kernel
metadata. It bounds the selected family's descriptor link and ordinary followed
mode/device/inode/rdev samples, with a64-row ceiling and latched quotas.
Coordinator literal review found no blocking source issue. The reviewed future
operation is `descriptor-target-metadata`; earlier grants cannot authorize it.
No invocation or private authorization input exists yet. Local checks establish
collector behavior only, not target classification, non-use or normal-image
acceptance.

The one authorized entry ran in1.56s and returned2 because metadata was partial,
with `missing` before any actor identity, leader row or task row. Both machine
samples match the request. The actual SSH/helper status is0, with observed
exit, both EOFs, local settlement and no timeout. Private raw stdout is655bytes,
stderr0; raw JSON equals the saved response and recomputed projection equals
the saved projection/final record. The native-protocol payload flag stays false.
No descriptor targets or file kinds were observed.

This does not locate the exact missing syscall or prove the selected process
gone. It establishes that the former live process cannot now supply its initial
directory/stat pin through this query. Unlike the earlier complete live-family
observation, current admission is missing. That changed input justifies proposing
one fresh attempt through the original full guarded retirement/reconciliation,
not a replacement backend, inferred non-use or automatic retry. The descriptor
grant is consumed and all retained state remains protected.

### Fresh visibility input before descriptor collection

The fresh unchanged guarded operation also refused incomplete mount visibility.
Its SSH exited1 with both EOFs/local settlement and no timeout, but no positive
retirement or reconciliation result exists. A stale selected process cannot
identify that current refusal. Repeating the same opaque call supplies no
current process details.

The prepared pair keeps the read-only `retention_inspect` producer and descriptor
reader byte-identical. The descriptor host now reads its explicit current
sibling producer and validates original/upload/error provenance before any
second request. A new HOST authority operation rejects older grant names.
Twenty new owned-file/byte/grammar checks passed. No target query ran.

Review found the inherited visibility console lacked a byte ceiling. The
proposed caller uses `prlimit --fsize=2097152:2097152` around only its new local
process. An actual child-limit query returned2097152 for both soft and hard
limits. Thus each of its eight fixed execution leaves is at most2MiB, below the
inherited384MiB JSON writer default; quota failure is incomplete, not an accepted
truncation. Descriptor limits stay eight1MiB leaves. Sources and remote operations
are unchanged. This caller bound is explicit, not an inherited-bound claim.

Run the descriptor entry only after actual first-query exit/EOF/settlement and
fresh admissible visibility_error/original/upload binding. Complete visibility,
missing error, malformed evidence or quota failure stops that branch. The process
may still disappear between queries. No ownership adoption, non-use, cleanup,
remote absence or normal-image acceptance follows from either diagnostic.

### Browser-sandbox clue and minimal operational experiment

The current pair completed descriptor metadata with24 observations across
leader/task:12 regular, four character, four FIFO and four socket. None matches
the snapshot device/inode; not all target devices have major zero. There are
16 absolute links, four pipe and four socket observations. Two character
observations match null-device rdev and two match random-device rdev. These
do not prove ancestry, filesystem placement, ownership or non-use.

Further local-only interpretation found eight regular-file observations with
Chromium resource-name clues. Earlier retained executable metadata identified
an embedded-browser family and its root had a proc-subdirectory/fdinfo shape.
The fresh selected process differs from that earlier selection. Do not assert
current program identity, same lifetime, container ownership or authority to
terminate anything from these clues.

Chromium's primary-source
[`ChrootToSelfFdinfo` and `ChrootToSafeEmptyDir`](https://chromium.googlesource.com/chromium/src/sandbox/+/master/linux/services/credentials.cc)
explicitly chroot a shared-filesystem helper to `/proc/self/fdinfo/`, reset cwd
and let the helper die so that proc directory becomes unavailable. This
explains the observed class of root shape, not the exact deployed build or
every current mount-visibility failure. It is not a sandbox bypass proposal.

The smallest discriminating operational experiment is for the operator to
temporarily exit their embedded-browser applications in the test environment,
then retry the unchanged fully guarded cleanup under existing authority.
Closing a window may leave background processes. This can interrupt real
sessions, so it is the operator's choice, not an automatic process/service
action. Do not disable sandboxes, skip processes or force retirement. If the
guard still refuses, retain state and review the actual next refusal.

### Application shutdown and guarded settlement

Fresh bounded read-only ancestry identified the current Steam web-helper and
two Steam ancestors under one non-root account in one container cgroup. The
reader's Python3.12 syntax, ordinary owned-process metadata and three refusal
entry cases passed locally. The real metadata exchange completed in1.03seconds
with stable endpoint metadata and observed exit, both EOFs and local settlement.
This is current application attribution, not historical inode continuity or
snapshot non-use proof.

An earlier local invocation used an expired absolute deadline and refused before
spawning its exchange. A subsequent multi-field Docker metadata request exited2
without controlling a process; its internal refusal cause is unresolved. Neither
is a successful ownership or cleanup result.

The operator then authorized container termination and Wolf restart on the
configured server, explaining that children leave sessions open. The exact
Steam container selected by that cgroup was stopped using ordinary Docker stop
with a ten-second grace period. The command returned0 and independent state
inspection found it stopped. Its exit code was137, with OOMKilled false. This
was authorized container teardown, not proof of natural/graceful application
exit. The complete exchange settled in11.94seconds. No Wolf restart was commanded.

A fresh byte-identical guarded recovery invocation then completed in60.65seconds.
Independent local admission verified the original snapshot binding, removed
true, non_use_verified true and completed reconciliation. Original failures
remain failed. No guard was bypassed and no normal-image test ran in this action.
The operational obstruction is cleared; a replacement reference backend is no
longer needed to recover this reservation.

## Findings

No safe observer-byte substitution is established. A valid alternative would
need all of the following, without dropping existing reference categories:

- Pinned actor/thread lifetime and actual actor/observer namespace relationships.
- Genuine view coverage and consistent root/reference coordinates.
- Actual object and mount-placement correspondence, including aliases and
  detached/foreign references. Text, device or root inode equality alone fails.
- Before/after identity, root, namespace, table and translation checks. Equal
  endpoints must not be described as an atomic snapshot or proof against ABA.
- Complete original non-use, identity and ownership checks, followed by guarded
  snapshot retirement and independently evidenced reservation/local settlement.

The recorded observations establish none of the missing mount-placement or
coverage inputs. Same-namespace applicability itself remains unknown.

### Per-reference mount anchoring remains insufficient

The reviewed proposal acquired an actual proc reference with `O_PATH`, matched
its owned fdinfo mount ID to a real observer proc row, and compared a rooted
canonical lookup. It would then probe ordinary ancestors above that mount.
Restricting the proc mount to a direct `/proc` child did not close the proof.
No implementation or target experiment occurred.

Held handles do protect their mount ID from reuse in upstream v6.12.
[`O_PATH` opening retains a path reference](https://github.com/torvalds/linux/blob/v6.12/fs/open.c#L907-L925);
[mount cleanup frees the ID](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L1351-L1458).
That pins identity, not unchanged attachment or placement.

Three admission blockers remain:

1. The observer root can itself lie below the protected directory. A proc mount
   at its `/proc` and matching object/mount IDs still leave that unseen ordinary
   ancestor unprobed. Kernel
   [`..` handling stops at the caller root](https://github.com/torvalds/linux/blob/v6.12/fs/namei.c#L1970-L2001).
   Allocation pins in `src/batocera_gow/common/files.py:12-45` and snapshot/shared
   admission prove objects and bindings, not the missing non-ancestry relation.
2. The exact actual-reference path is lost before `_inode_ancestors` in
   `host/output/retention_matches.py:227-278`. A future isolated method would
   need to preserve that input. Reopening readlink text is not equivalent.
   References with no actual-object source cannot gain this alternative.
3. `O_PATH` is not a blanket guarantee against lookup effects.
   [`O_DIRECTORY` changes lookup intent](https://github.com/torvalds/linux/blob/v6.12/fs/open.c#L1306-L1321),
   and [managed transit precedes automount handling](https://github.com/torvalds/linux/blob/v6.12/fs/namei.c#L1371-L1443).
   Rejecting the returned mount ID cannot undo an earlier lookup effect.

A possible narrower predicate would prove that the snapshot is a proper
descendant of the pinned observer root along one held mount, with no symlink or
bind crossings. Existing pins do not supply those component mount identities.
Effect-safe acquisition and revalidation also remain unresolved. This is a
research direction, not an accepted fallback or an established target fact.

Any later method must still reach ordinary shared-root translation and
`super().add()`, inspect every independent task, retain the full second non-use
pass, and close all new owned handles before guard return. No blanket
helper-owned exemption or positive result after a late failure is allowed.

### Proposed per-observation process identity

The separately prepared metadata witness and its new focused ordinary-user
checks implement the approved local revision. Require recorded machine, PID,
proc device and start epoch, then establish, hold and recheck a fresh full
device/inode/start-epoch tuple within that invocation. Reopen the numeric PID
path before returning. Local verification is recorded above.

This explicitly replaces saved proc-inode equality for temporary observation
admission. It does not prove historical process continuity, rebind
snapshot/resource ownership, weaken maintained guards or authorize cleanup.
The strict old witness and its refusal remain unchanged. Changed device/epoch,
within-query identity changes and incomplete observations must still refuse.

Read/privacy bounds remain unchanged. Local preparation is authorized before
recovery-spec revision, but no target invocation or recovery implementation is
authorized. Any later query requires another literal review and fresh grant.
This direction avoids a broad whole-resource scan merely to obtain the missing
namespace/root metadata.

## Dead ends / failures

Do not repeat unchanged metadata observations to confirm the known empty view.
Do not treat a live actor as disappeared, omit it, whitelist its device or infer
non-use from descriptor counts. Do not use plain cleanup after failed snapshot
retirement, move/adopt the reservation, substitute roots or waive normal proof.
An attached-mount count or table alone cannot authorize deletion.

## Reusable artifacts

Existing maintained seams identify what a future isolated method must preserve.
No existing tests ran during this investigation.

- `tests/integration/local/output/test_retention_references.py` covers proc
  provenance, protected-device refusal, changed/empty views, root changes,
  stacked mounts and post-probe changes.
- `tests/integration/local/native/retention/test_references.py` covers actual
  renamed/deleted consumers. `test_snapshots.py` covers snapshot consumers,
  incomplete visibility, late consumers and snapshot-only retirement.
- `tests/integration/local/native/recovery/test_inventory_checkpoints.py` covers
  empty-view refusal through transport and prevention of dependent cleanup.
- `tests/integration/local/native/retention/test_process_visibility.py` and
  `tests/integration/local/output/test_reference_visibility.py` distinguish
  live, replaced, disappeared and terminal actor observations.

A positive alternative still needs new proof for its actual coordinate/mount
translation and refusals, not a rerun of adjacent tests alone.

## Decision impact

Keep ticket26 blocked and retain the existing Ready contract. Neither
observer-table substitution nor the reviewed mount-anchor proposal establishes
a safe recovery method. Do not synthesize either as a promised implementation.

All three metadata grants are consumed. The corrected query completed bounded
metadata collection, but no further target read, syscall probe, namespace
entry, implementation, recovery or cleanup is authorized.

Actor/observer namespace inequality and the absent root-parent witness exclude
the simple observer fallback. Reported kernel family6.12-6.14 permits a
primary-source review of foreign-namespace metadata APIs and whether their
outputs could satisfy the whole maintained guard. Availability and sufficiency
remain unproved; no snapshot ancestry or recovery admission follows.

Retain the no-snapshot-traversal, no-FD-target and no-process-content boundary.
The witness may reject a profile; it cannot authorize retirement or guarantee a
safe recovery method. Keep the implementation contract unchanged until a sound
method can be brought through revised Draft review.

## Follow-up questions

No recovery-method decision remains for this reservation. Resume the remaining
normal-image acceptance with separately authorized target/root resources. Reuse
the existing candidates and valid evidence; do not relabel recovery or container
shutdown as runtime acceptance.
