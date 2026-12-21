# Research: Chrooted proc references and retention visibility

## Question

Why did the approved proc-reference provenance correction still attempt the nested pathname lookup reported by the original06 cleanup? Identify the failing branch from original retained authority and bounded facts for the exact original actor. A causal finding does not establish non-use or authorize another cleanup.

## Context

[Ticket17](../tickets/17-diagnostic-retention.md) owns the retention observer. The [specification](../spec.md) and [exploration](../explore.md#automatic-evidence-retention-and-expiry) require actual reference protection and truthful deferral when visibility is incomplete. The original allocation and separately frozen development upload remain distinct authorities.

The latest authorized cleanup retained its incomplete observation in `/tmp/g06-original-cleanup-journal.9reblxaa/evidence/71d274f532f94c4997deb2c01ee976c0/reconciliation-report.json`. It records `ProcessLookupError`, errno3, at `/proc/678586/root/proc/507/fdinfo`, with outer identity `[23,20346305,42481925]`. It did not record reference kind, direct handle metadata, actor root or mount table. The original absent-reservation errno2 remains chained. This investigation did not repeat that cleanup.

## Method

Inspected the maintained scanner, retention matcher, every `add` route, original candidate/inode construction and saved allocation/upload records. Original authority came from `/tmp/g06-ssh-fixed.YhSoHj/evidence/23dec434048846a7a7a68e219a46381c/run-context.json` and its original root-pin record, not replacement filesystem observations.

One authorized, read-only SSH probe validated the original machine/root/parent bindings and the retained proc-directory device/inode/kernel-start identity before observing the actor. It repeated lifetime checks around the bounded reads. The probe inspected only the exact actor's allowlisted status, namespace identifiers, cwd/root/exe metadata, mountinfo and at most512 FD links. Only links matching the nested canonical reference were eligible for FD metadata. No environment, argv, media bytes or unrelated private paths were emitted. Because matching cwd/root references were found, maps were not read.

The probe settled with exit0, no stderr, in0.335872seconds. It observed12 FD entries, performed82 bounded reads and read21,924 bytes. Its configured bounds were1,800 reads,2MiB total bytes and256KiB per mountinfo read. Evidence is under `/tmp/g17-exact-proc-diagnosis.qHMZhx2E`, directory0700 and files0600. Relevant records are `facts.json`, `transport.json`, `static-shape-and-causality.json`, `review-proposal.json` and `private-permissions.json`.

No source/test changes, tests, full-host scan, process signal/ptrace/hold, cleanup, image operation, container or service change occurred. Upstream Linuxv6.12 and glibc sources were read for API semantics. The remote kernel/libc versions were not queried or asserted.

## Evidence

### Actual reference and filesystem view

The exact outer identity matched before and after observation. Current cwd **and root** magic links rendered `/proc/507/fdinfo`. Both direct stats succeeded as directory device217, inode18291972. Path-based diagnostic statfs on those exact magic links returned procfs type `0x9fa0`. The actor's mountinfo was empty before and after, byte-identical. Its12 FD links contained no matching nested reference. One stat of the exact actor-root-qualified failing pathname returned `ProcessLookupError` errno3. These are obtained current facts in `facts.json`, not reconstructed historical fields.

The fresh mount, PID and user namespace identifiers were retained privately. Numeric PID507 is not an independently validated inner lifetime. Neither its present absence nor its ownership was established.

### Original candidate and inode coverage

The original allocation has no development snapshot and no development mounts. The separately retained upload has snapshot `366799a411d6463e80a002e0ebd28c66`,34 mounts and original snapshot pin device2050/inode720. The existing historical join supplies that upload without relabeling the allocation. See [`_retention_uploaded_observation`](../../../../../src/batocera_gow/host/native_remote.py#L5418).

Both full and `state_only=True` projections contain the reservation home and the uploaded snapshot beneath its `.native-control` directory. Original inode entries are device2050 with inodes708,712,716 and709 mapped to the home, plus inode720 mapped to the snapshot. Their candidate-value set exactly covers both candidates. Thus `_complete_inodes` is true and every protected device is2050, distinct from the observed proc device217. No fresh stat was adopted as an original pin. See [`_retention_candidates` and `_retention_inodes`](../../../../../src/batocera_gow/host/native_remote.py#L6019) and `static-shape-and-causality.json`.

### Causal branch and call sites

[`_scan_process`](../../../../../src/batocera_gow/host/output_references.py#L616) observes cwd before exe/root and descriptors. For the current facts, cwd reaches [`_RetentionMatches.add`](../../../../../src/batocera_gow/host/native_remote.py#L1370) with a successful direct magic-link stat. The complete-pin and disjoint-device guards pass. However, the empty mount table supplies no proc devices or uniquely covering mount, so [`_proc_reference_parent`](../../../../../src/batocera_gow/host/native_remote.py#L1253) returns no proof.

[`_inode_ancestors`](../../../../../src/batocera_gow/host/native_remote.py#L1324) then appends the rendered `/proc/507/fdinfo` beneath an actor root which already refers to that proc object. The resulting path is the exact retained failing filename. This identifies the current failing branch; missing original pins are not the cause.

Direct FD routes carry actual inode observations. Mappings and container binds without direct proof retain strict ancestry checks. Mountpoint/backing translations do not enter this process-reference ancestry branch. Shared-root translation happens afterward and cannot prevent this lookup; the original shared-container field is null. Argument and loop reasons do not match this process-reference branch.

### Primary Linux and libc semantics

- Linux [`show_mountinfo` and `mounts_open_common`](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c) use the subject task's saved root and omit mountpoints outside that root through `seq_path_root`/`SEQ_SKIP`. An empty table for a root inside a proc directory is therefore not evidence of no mounts or no ordinary parents outside that root.
- [`do_proc_readlink`](https://github.com/torvalds/linux/blob/v6.12/fs/proc/base.c) renders an actual magic-link path with [`d_path`](https://github.com/torvalds/linux/blob/v6.12/fs/d_path.c), which uses the calling observer's filesystem root. That rendered string is not automatically relative to the subject actor's root.
- [`proc_fdinfo_permission`](https://github.com/torvalds/linux/blob/v6.12/fs/proc/fd.c) returns ESRCH when `get_proc_task` cannot obtain the task associated with that inode. This does not authorize inferring absence of either a numeric inner PID or the still-live outer actor.
- Linux [`fd_statfs`](https://github.com/torvalds/linux/blob/v6.12/fs/statfs.c) uses `fdget_raw` and the descriptor's actual `f_path`. [`open(2)`](https://man7.org/linux/man-pages/man2/open.2.html) documents fstat/fstatfs support for O_PATH descriptors and explains that O_NOFOLLOW would retain a symlink instead of its target.
- [`linux/magic.h`](https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/magic.h) defines `PROC_SUPER_MAGIC` as `0x9fa0`. The native [`statfs` ABI](https://github.com/torvalds/linux/blob/v6.12/include/uapi/asm-generic/statfs.h) varies by architecture. The glibc [field layout](https://github.com/bminor/glibc/blob/master/sysdeps/unix/sysv/linux/bits/statfs.h) and [x86-64 type definitions](https://github.com/bminor/glibc/blob/master/sysdeps/unix/sysv/linux/x86/bits/typesizes.h) establish the supported native Linux64 layout, not a portable guessed buffer.

## Findings

The approved correction requires a current unique proc mount matching the direct handle device. The exact original actor currently has a proc directory as both root and cwd, so its empty root-relative mountinfo cannot supply that proof. The strict fallback then reinterprets an observer-rendered canonical string beneath the actor root and reaches the retained ESRCH lookup.

The fresh facts explain the branch conclusively. They do not prove that cwd, root or mountinfo were unchanged during the historical cleanup. Its reference kind remains unrecorded. Current scan order reaches cwd first; historical FD-versus-cwd attribution must not be invented.

## Dead Ends / Failures

Do not repeat a full retention scan or cleanup to rediscover this branch. A proc-looking string, distinct device number, empty mountinfo, retained numeric PID or inner ESRCH alone is not non-use proof. The diagnostic path-based statfs sample is causal evidence, not the owned-descriptor implementation proof required below.

The first offline shape extraction indexed `owned_requests` as an array and failed with `KeyError`. Reading its saved shape showed an object keyed by resource role. The corrected extraction used the existing image-reservation entry; no original record changed.

## Reusable Artifacts

The private evidence directory above preserves the bounded acquisition method, obtained facts, original-only inode projection and review proposal. The maintained [`nested_proc_reference` fixture](../../../../../tests/integration/local/test_output_references.py#L813) and [`hold_proc_reference`](../../../../../tests/integration/local/output_reference_fixture.py#L91) already retain a real proc directory after its independently owned nested child exits. They lack the controlled chroot which produces this actor's empty mountinfo.

No fstatfs helper was found in maintained host/runtime sources. Reuse the existing [`CDLL(None, use_errno=True)` convention](../../../../../src/batocera_gow/host/qualification_process.py#L183) and [`O_PATH`/fstat/finally-close pattern](../../../../../src/batocera_gow/runtime/system_override.py#L136), not a new general privileged API.

## Decision Impact

The SAME_ROOT/O_PATH/fstatfs fallback is **rejected**. Specification process and
mount non-use requirements include ordinary containing ancestors outside the
actor root. Complete disjoint original pins and stable procfs identity do not
prove those ancestors absent.

The security counterexample binds protected ordinary directory H to `/alias`
inside a new private mount namespace and mounts proc at `/alias/p`. An outer
actor chroots and fchdirs to that proc mount's live N/fdinfo directory, closes
setup descriptors and keeps N alive in its independent namespace. Its root and
cwd are the same procfs object; its root-relative mountinfo is empty. Every
proposed SAME_ROOT, disjoint-pin, fstatfs and stability guard can pass while H
remains a containing ancestor omitted from the table. No fstatfs ABI helper is
needed to refuse this view.

The correction must keep such a view explicitly unknown/protected before any
actor-root-qualified canonical pathname is manufactured. Preserve the successful
unique-proc-mount route, including its ordinary mountpoint-parent ancestry
probes, original allocation/upload epochs, direct reference protection, existing
deadlines and fresh-original-lifetime absence rule. An absent synthetic pathname
does not establish complete visibility.

A strict-refusal implementation and real controlled chroot/dead-fdinfo and
private-bind/live-fdinfo observer controls were attempted with full and state-only
allocation/upload projections. The focused run had three existing changed-root/
table timing-control failures, fixture Ruff findings and formatting differences.
Pytest session-final cleanup of unrelated prior temporary garbage interrupted
its summary. Retained output is `local://368.log`.

Main paused ticket17 for dependency-order reconciliation and required restoration
of only this fresh tranche. All five source/test files were restored to their
exact recorded pre-tranche snapshots; the attempted correction and new fixtures
are not present in the frozen source. The rejected security shortcut and causal
findings remain applicable. No acceptance or operational cleanup follows.

## Follow-Up Questions

The causal question is answered and the unsafe shortcut is rejected. Main paused
ticket17 implementation pending dependency-order reconciliation. Resume only
with fresh authorization to implement and verify the strict refusal against the
restored baseline. Original06 cleanup remains blocked until trustworthy
containing-ancestry provenance or actual original actor disappearance supplies
the required proof. No further actor probe, full scan or original06 cleanup is
authorized by this research.

## Follow-up: the original actor is gone, but table acquisition still hits the deadline

On December 13, a bounded read-only observation found the original outer proc
entry absent and the original admin root unchanged. A separate bounded
preflight matched the original machine, root, reservation parent and local
workspace/snapshot pins. The original reservation and upload were absent.
Neither observation establishes complete non-use.

The first newly authorized `cleanup --from-run` failed in `image_remove_state`.
The helper's existing SIGALRM interrupted `Path.read_text` in
`_proc_reference_parent`, reached from descriptor ancestry inspection. The
original absent-state `FileNotFoundError` remained chained. This is the obtained
interruption point, not a profile of the whole host or attribution to an actor.

A scaled control used one synthetic actor, 256 descriptors to the actual
`/dev/null` device and five passes of the maintained scanner. It checked both a
513-row regular-file table and a 30-row table from the local kernel, without
scanning the host. Each pass read the actor table 257 times. Exact raw byte
comparison cut the repeated decoding but not the fresh reads:

| Actor table             | Median scan before | Median scan after |
| ----------------------- | -----------------: | ----------------: |
| Regular-file fixture    |           38.73 ms |          29.65 ms |
| Actual kernel mountinfo |           43.03 ms |          38.85 ms |

In a read-only comparison of 259 fresh kernel-table reads, text took 21.74 ms
and bytes took 21.76 ms. The improvement in the full scaled scan does not
establish a Wolf budget fix. Neither the host actor count nor the total cost of
its reference scan was measured.

The [scanner](../../../../../src/batocera_gow/host/output_references.py) checks
fresh actor root and exact table bytes at the existing boundaries. It decodes
only a new view; empty tables remain unknown before a synthetic actor-relative
pathname can be built. The existing direct inode, unique covering proc mount,
ordinary containing-ancestor, root/table-change and original-lifetime checks
remain. [The focused tests](../../../../../tests/integration/local/test_output_references.py)
keep a real nested proc descriptor or cwd after its inner task exits. They
exercise a controlled empty table and assert no synthetic lookup, not actual
Wolf chroot coverage. The observer/reference selection passed 220 tests with
three existing opt-in skips.

The single separately authorized check after the change also failed in
`image_remove_state`. The actual SIGALRM stack ended in `Path.read_bytes` at the
same descriptor-ancestry boundary. The helper returned a payload, exited 1
and settled with both pipe EOFs; SSH did not time out. The 16.069-second outer
elapsed time is not the helper deadline. Neither attempt reached local
cleanup. The private proof directory in [ticket 06](../tickets/06-development-snapshots.md#progress)
retains both commands and private reports without repeating a scan to recover
the failure location.

Do not use `poll` on an opened mountinfo descriptor as proof that a fresh table
is unchanged. Linux [`mounts_poll`](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c)
watches the captured mount namespace's event counter; `mounts_open_common`
also captures the task root at open. `show_mountinfo` renders current paths
through `seq_path_root`, so the event counter cannot attest that underlying
pathnames stayed the same. The next experiment must show which table reads can
be avoided with independently established provenance while preserving ordinary
ancestry, the intervening changed-table refusal and the chroot counterexample.
Use a bounded local actor/descriptor fixture before any new target grant. Do
not extend the deadline, infer non-use from absence or retry the same source.

## Follow-up: kernel-backed local controls and a targeted query

The full-table speed fix is not ready. Testing stayed inside private local
user and mount namespaces on Linux 6.12.63 x86-64. The scanner inventory
contained only the owned test actor, not the workstation's process list.
No retention or Wolf command ran.

- **Scaled reference acquisition.** One real child held 256 descriptors to
  `/dev/null`. Across five `scan_local` passes with an actual 30-row kernel
  table, the scanner made 256 reference table reads plus one inventory read
  per pass. Median elapsed time was 82.01 ms. `fstatfs` on an owned `O_PATH`
  descriptor reported `0x1021994`, not procfs, and the descriptor's device
  differed from the protected directory's device. These are local process
  and filesystem observations, not a Wolf timing estimate.
- **Hidden ordinary ancestor.** A private bind mounted the originally pinned
  ordinary directory at an alias, with a proc bind beneath it. An owned
  child chrooted and changed cwd to a live `fdinfo` directory there. Both
  direct `O_PATH` handles were the same inode on a disjoint device and returned
  procfs magic `0x9fa0`, but the actor's actual table was empty. The ordinary
  alias still matched the original directory pin. The maintained scanner
  refused with `mount visibility` at the actor's `mountinfo`.
- **Intervening rename.** With the alias still mounted, renaming its ordinary
  containing directory changed the exact bytes of a fresh kernel table but
  did not fire `POLLPRI` on the opened table. Renaming it back restored the
  original bytes, still without a poll event. Endpoints plus poll therefore
  missed an intervening change in a real rendered mountpoint.

The focused `test_output_references.py` selection for visibility, conclusive
provenance, ordinary inodes, changed tables, unshared descriptors and foreign
filesystems passed 46 cases. It includes the existing intervening malformed
table, changed-root, before/after table-change and original-lifetime controls.
No scanner code or test expectation was changed.

There is a narrower kernel query worth testing. In a second private
namespace, `statx(AT_EMPTY_PATH, STATX_MNT_ID_UNIQUE)` on the live actor's
`O_PATH` root identified its exact proc mount. `NS_GET_MNTNS_ID` on its
opened namespace and `statmount` of that mount ID returned procfs magic, the
mountpoint and the parent mount ID. Querying that parent returned the
ordinary alias and its original source root, though the actor's own
mountinfo was empty. A fresh `statmount` of the exact proc mount saw the
ordinary parent rename. Its unique mount ID, parent ID and filesystem
remained unchanged. Identity alone would have missed the rename.

Linux v6.12 defines those interfaces in [`stat.h`](https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/stat.h),
[`nsfs.h`](https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/nsfs.h)
and [`mount.h`](https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/mount.h).
[`grab_requested_root` and `statmount_mnt_point`](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c)
render against the caller's root in the same namespace or the base mount of
a foreign namespace, not against the subject actor's chroot. These results
locate particular mounts. They are not an actor-relative pathname, do not
prove all ordinary inode ancestors, and do not cover missing fields or older
target kernels.

A rooted follow-up tested what a targeted query does not attest. Starting
from the live actor's held `O_PATH` root, opening `..` relative to each
directory descriptor reached the original ordinary directory inode after
three steps. This held after a private bind overmounted the proc mount and
after an ordinary containing directory was renamed and replaced at the old
name. The hidden mount's `statmount` result still named the same point under
the overmount; a fresh pathname open returned a different unique mount ID.
During the rename a fresh `statmount` returned the new name and a lookup of
the stale name returned the replacement's mount ID. The held directory
walk continued to find the original protected inode. An initial setup that
tried to bind `/dev` over the proc mount failed. The discriminating run used
an ordinary scratch directory as the overmount in a private tmpfs.

After the inner proc task exited, `openat("..")` on the original `O_PATH`
root returned `ESRCH` while the outer chroot actor remained alive. A
nonexistent namespace query returned `ENOENT`, without a mount result.
An ordinary file descriptor is not a directory anchor.

A separate same-namespace control reopened the reported proc **mount root**
after the inner task exited. The descriptor returned the original unique
mount ID and `STATX_ATTR_MOUNT_ROOT`; its `..` led to the original ordinary
directory inode. Renaming and replacing the captured pathname before the
open made the stale lookup fail that identity check. A fresh query recovered
the renamed mount root. After restoring the original spelling, overmounting
it left the reported point unchanged but the reopen still refused the
different mount ID. The outer actor's start tick and empty table were
unchanged. This shows an independently anchored path for the visible
mount-root case; it is not a complete scanner fallback.

A foreign-namespace control obtained its base root without assuming an
unchrooted target sibling. A disposable observer child joined the exact
owned mount namespace, opened its `/` as `O_PATH` and passed the descriptor
to the parent using `SCM_RIGHTS`. The parent stayed in its original namespace.
An ordinary lookup there could not see the foreign mountpoint. A lookup
relative to the returned root descriptor reopened the exact proc mount
root and reached the original ordinary parent after the inner task was
reaped. Linux [`mntns_install`](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c)
sets the joining task's filesystem root and checks capability in both
contexts. This fixture used its own private user and mount namespaces. It
does not establish permission or runtime cost for that approach on Wolf.

Next, test this rooted route at the scanner boundary against the unchanged
strict scanner. Join a root handle to the actor's still-current root,
namespace and original lifetime, then check each ordinary ancestor against
the original pins. Insert a rename-and-restore or an overmount between
targeted proof and use. Deny `setns` or the targeted query and verify the
strict path with no inferred absence. A production change still needs
equivalent intervening-view refusal at consumption, not just agreement at
the ends of the actor pass. Measure read-count reduction on the same
256-descriptor fixture only after those controls pass. No new Wolf attempt
is warranted by these local findings alone.

## Follow-up: exact mount proof at the scanner's inode boundary

The prototype did not justify removing a production read. It intercepted only
ancestry acquisition under `RetentionReferenceMatches`, ran through
`scan_local` with a one-actor inventory, and left the maintained direct inode
matcher, strict fallback and mount inventory in place. The fixture used an
owned private user, PID and mount namespace on Linux 6.12.63 x86-64. No
production source or existing test changed.

The actor held a proc `fdinfo` directory as its root and cwd after the inner
task was reaped. Its actual mountinfo was empty. In the same namespace, the
prototype held the actor's namespace, root and cwd descriptors and the
observer's namespace-base root. It compared the original proc-directory
device/inode/start tick, the namespace handle identity and ID, and the fresh
root and cwd inode and unique mount ID. It used the exact `statmount` result
only to locate the mount beneath that base. A verified `O_PATH` reopen had
both the exact unique mount ID and `STATX_ATTR_MOUNT_ROOT`. Walking `..`
from that descriptor found an original protected ordinary inode through a
bind alias. The prototype rechecked the actor and reopened the visible
mount again before recording the positive. Even that positive did not
waive the strict scan, which still refused at the empty actor table.

| Control between acquisition and use                                              | Result at the consuming boundary                                                                                                                                                               |
| -------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Rename the containing directory, then restore it after the check                 | The fresh exact mount query changed. No positive was recorded.                                                                                                                                 |
| Overmount before the initial reopen                                              | The reported mountpoint still named the old mount, but the reopened mount ID differed.                                                                                                         |
| Overmount after the initial verified reopen                                      | The held descriptor still reached the protected inode. The second reopen rejected the intervening overmount before recording it.                                                               |
| Redirect the original inventory slot to a second live actor with the same chroot | The original lifetime check rejected the replacement. This was a controlled inventory substitution, not actual kernel PID reuse.                                                               |
| Inject namespace-access `EPERM` or query `ENOSYS`                                | Each returned to the unchanged strict fallback, which refused `mount visibility` at the original actor's empty table. These injections did not establish target permissions or kernel support. |

These controls cover changes present at the consumption check, not changes
made and undone entirely between observations. A separate real control
renamed the containing directory of an unrelated mount while an unchrooted
actor's view was read. Its intervening table bytes changed, but the exact
proc query and verified reopen stayed identical. Restoring the old name
restored the exact table. Exact mount identity and path observations do not
attest the view that the current fresh table checks validate. The prototype
is positive-only, same-namespace, and makes no claim for ordinary file
anchors, complete negative ancestry, or the cost of a foreign namespace
observer. It cannot replace the strict scan or reduce its reads.

### Narrow non-proc device experiment

A separate prototype skipped only proc-table selection for an absolute FD
reference with complete original pins, a disjoint `st_dev`, matching direct
device/inode from a held `O_PATH` descriptor and the maintained stat, verified
character-device mode and a known non-proc filesystem from `fstatfs`. It
still ran the normal direct inode and ordinary pathname checks and the
final mount inventory. In a real control, `/dev/null` was bind-mounted below
an ordinary alias of the pinned directory. Both paths protected the
original inode with the open-file reason. A disjoint physical-device inode
does not discharge containing ancestry.

For five passes of the same 256-descriptor `/dev/null` workload, with the
additional scratch mounts in this fixture, the actor table had 34 rows.
Counts include each fresh actor-table read through either bytes or text,
including final inventory. They exclude observer table reads and are not
estimates for Wolf.

| Path                        | Fresh actor-table reads per pass |   Median |
| --------------------------- | -------------------------------: | -------: |
| Maintained strict scanner   |                              263 | 61.58 ms |
| Device predicate experiment |                                7 | 41.11 ms |

The reduction is real but loses an existing refusal. Injecting a malformed
intervening table at the 128th actor-table read left all later reads
unchanged. The maintained scanner refused `invalid mount visibility`.
The predicate path made only seven reads and completed with no protected
matches. It is rejected, not a production optimization. A non-proc
filesystem can disprove one proc interpretation of a descriptor but cannot
prove that the actor's individual view was available and valid.

The exact prototype and successful output are private under
`/tmp/g06-consuming-proof.Q6sSmH/{proof.py,verified.txt}`. From the checkout,
the command was `PYTHONPATH="$PWD/src" unshare -Urmpf --mount-proc
.venv/bin/python /tmp/g06-consuming-proof.Q6sSmH/proof.py
/tmp/g06-consuming-proof.Q6sSmH`. The mount and actor fixtures ended with
the namespace. No target or original resource was accessed.

Next, keep per-reference observation intact and isolate its cost: compare a
small bounded acquisition path that reads the full table fresh at the same
points, preserving byte/parse checks and error admission, with the existing
Python reader on the one-actor setup. Validate deadline and read cost before
considering integration. A different view witness needs a real control
against both the unrelated rename and the transient malformed input above,
in addition to foreign namespace and older-kernel fallback. If no safe
candidate fits, leave settlement blocked; do not retry the unchanged scan
or extend its deadline.

## Follow-up: fresh full-table reads at the existing boundaries

Changing read size did not yield a useful speedup. Fixed-size reads also
changed the bytes returned during a controlled rename inside one acquisition.
Keep `Path.read_bytes()` and the existing observation cadence.

The local fixture used Linux 6.12.63, CPython 3.14.0 and 4 KiB pages inside
private user, mount and PID namespaces. It compared the existing path
reader, a direct `FileIO.readall()`, and blocking `FileIO` loops requesting
4, 8, 16 or 64 KiB. All opened the same pathname once per acquisition, read
until explicit EOF, and closed it. These sizes limited each syscall, not the
table. The text path used for mount inventory was measured separately and
left in place during scanner runs. A real chroot exposed either zero or one
row; a real actor with 256 `/dev/null` descriptors and one proc descriptor
provided the 34-row table. Private binds extended that actor's table to 115
rows, including a row longer than a page. Each scanner inventory contained
only the fixture actor.

Median elapsed milliseconds, in rotating reader order:

| Reader              | 257 reads, 77 B | 257 reads, 5,373 B | 64 reads, 79,045 B | Scanner, 34 rows | Scanner, 115 rows |
| ------------------- | --------------: | -----------------: | -----------------: | ---------------: | ----------------: |
| `Path.read_bytes()` |           5.793 |             21.669 |             50.821 |           70.022 |           392.930 |
| `FileIO.readall()`  |           5.773 |             21.307 |             51.031 |           69.077 |           385.172 |
| 4 KiB               |           5.969 |             22.286 |             51.041 |           70.139 |           376.972 |
| 8 KiB               |           5.950 |             21.518 |             51.725 |           70.280 |           377.276 |
| 16 KiB              |           6.030 |             22.226 |             50.966 |           69.501 |           378.843 |
| 64 KiB              |           5.852 |             21.784 |             50.656 |           69.583 |           404.612 |
| `Path.read_text()`  |           6.540 |             22.460 |             51.549 |        unchanged |         unchanged |

There were seven acquisition rounds per size, six scanner passes per reader
at 34 rows and three at 115 rows. The best median fixed-size acquisition
gain was 0.7% on the 34-row table and 0.3% on the 115-row table. The largest
scanner difference in favor of fixed reads was 4.1% across three passes, with
overlapping ranges and no corresponding acquisition gain. The direct
`FileIO.readall()` used the existing read schedule and saved 0.95 ms in the
34-row scanner median. None of these samples estimates Wolf's workload or
shows a way to meet its deadline.

Filtered `strace` confirmed one read-only `O_CLOEXEC` open, one `fstat` and
one close per byte reader, with the final `read()` returning zero. Proc
reported size zero and mode `0444` even for the 79,045-byte table. Every
steady sample returned the same bytes. The smallest two tables took two
and three read calls respectively, including EOF, regardless of request
size. The 115-row table took 26 calls with the path reader and direct
`readall()`, 25 with 4 KiB and 24 with each larger fixed request. In Linux
[`proc_namespace.c`](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c)
mountinfo uses [`seq_read_iter`](https://github.com/torvalds/linux/blob/v6.12/fs/seq_file.c),
whose internal buffer starts at a page and can grow for an overlong row.
A positive short read is not EOF. CPython's
[`FileIO.readall`](https://github.com/python/cpython/blob/v3.14.0/Modules/_io/fileio.c)
already loops on the same open descriptor and uses an initial 8 KiB request
for a zero-size file in this interpreter.

The controls compared actual file metadata and exact bytes across short
reads, an empty chroot table, an overlong row, and regular files on either
side of request boundaries. Error class, errno, message and filename
matched for a permission denial through an owned nondumpable actor's proc
root, an unreaped actor's `EINVAL`, a reaped actor's `ENOENT`, and a
directory's `EISDIR`. Passing `Path` directly to `FileIO` initially changed
the exception's `filename` type; the direct readers used `os.fspath(path)`
to match the existing string metadata.

Every steady scanner pass made 264 byte reads plus one unchanged text
inventory read. All readers refused the empty table, an injected malformed
128th table, and a real unrelated mountpoint rename on either of the two
guard reads bracketing the proc ancestry lookup. In each rename control
the name was restored before examination resumed, but the observed
changed table still refused at the corresponding guard, at byte read
263 or 264.

That proves parity at the exercised scanner boundaries, not for changes
inside a multi-read acquisition. In a separate control, a driver reproduced
the actual request and return lengths from `strace` on the stable 115-row
table. It then renamed a directory containing private binds for just one
`read()` and restored it before the next. At the third read the path-reader
schedule included three rows with the temporary name; each fixed schedule
included four. All results had the same length, and a fresh table after
the control exactly matched the initial one. This used real kernel reads
with replayed syscall sizing, not an atomic snapshot or a claim that a
particular Wolf change would be missed. A fixed size is not an equivalent
read schedule across in-flight mutations.

Private evidence is under `/tmp/g06-fresh-tables.MA1qb4qP`. The initial
25-second wrapper stopped the larger scan. The `initial-*` records retain
the completed small-table rounds and controls before that stop. The
`--large-only` follow-on scaled only the unfinished large experiment to 64
reads per acquisition round and three scanner passes per reader. It exited
0 in 11.49 seconds. The driver, commands, per-round samples and traces are
retained in that directory. No product source, original resource or remote
target was touched.

### Deadline and partition decision

The [approved limits](../spec.md#isolation-prerequisites-and-interruption)
distinguish the 15-second host call from the 90-second cleanup phase.
[`Coordinator.call`](../../../../../src/batocera_gow/host/native_integration.py#L2015)
caps the request by the saved call budget and reserves response time: a
full 15-second call supplies a 14.5-second operation timeout to the helper.
The helper's separate initial 15-second timer covers request intake.
Fresh `run` accepts finite budget options, but
[`cleanup --from-run`](../../../../../src/batocera_gow/host/native_integration.py#L8355)
does not forward them. It
[reconstructs the original configuration](../../../../../src/batocera_gow/host/integration_recovery.py#L294),
including saved budgets; supplying `--call-seconds` now would not adjust
this recovery. Do not rewrite the saved context.

A new finite recovery override, an increased default or dividing this scan
into successive requests with renewed time would change the approved
recovery behavior. A partition within the same call and deadline could be
an implementation change if it preserves the same fresh checks and complete
proof at consumption. A partial or earlier partition is not non-use
authority. In particular, do not move destructive settlement after a
cached result from a separate scan. The previous timeouts are censored
observations, not measurements of the time a complete target scan needs;
this experiment does not justify any new numeric budget. Keep the original
resources protected. Before any fresh effect grant, review a bounded
measurement plan and any proposed recovery-budget change against the
approved contract, or demonstrate an equivalent acquisition under the
existing limit.

## Follow-up: one read-only Wolf measurement

One authorized SSH measurement used the original ticket 06 target, `/tmp`
root and reservation. The driver compared the retained read-only request's
allocation and separate upload records against the original run context.
The allocation did not declare development mounts. Its retained snapshot
receipt agreed with the separate frozen upload, which supplied the 34
mounts and the original snapshot pin. The driver did not substitute live
directory metadata for any saved pin.

The private helper reused the maintained
[`_already_absent_image_state`](../../../../../src/batocera_gow/host/native_remote.py#L5963)
branch directly. It did not invoke the cleanup dispatcher or any removal
method. The branch checked the original root and reservation parent and
required the reservation to be absent before calling
[`_inspect_retention`](../../../../../src/batocera_gow/host/native_remote.py#L6517)
with `state_only=True` and `settled_staging=False`. The original machine
binding, historical upload join, structural checks and unmodified
[`scan_local`](../../../../../src/batocera_gow/host/output_references.py#L1153)
ran at their maintained boundaries. The driver only timed the two scan
calls and restricted external commands to Docker `ps` and `inspect`.
It did not send signals to observed actors, write Docker state, delete
anything, restart services or install remote code. Because it entered the
read-only branch directly, it did not reproduce the cleanup dispatcher's
chained absent-reservation exception.

The helper's internal operation alarm was 120 seconds, including the scan.
The SSH exchange had a 125-second deadline and up to five additional
seconds for local supervisor settlement. These were experimental bounds,
not changes to the saved recovery budgets.

| Measurement                     | Observed outcome                                                                                         |
| ------------------------------- | -------------------------------------------------------------------------------------------------------- |
| Kernel reference scan           | 37.643 s to refusal, no normal return                                                                    |
| State-only retention inspection | 37.770 s to `complete: false`                                                                            |
| Outer SSH exchange              | 38.469 s, exit 1, JSON received, both pipe EOFs, zero stderr, supervisor exit 0, settled without timeout |

The terminal result protected the scope as `original resource visibility
incomplete: mount visibility`. It supplied an actor `mountinfo` path and
the original proc-directory device, inode and start tick. It supplied no
underlying exception class or errno for that terminal refusal. A separate,
earlier visibility event retained `OSError` with `EINVAL` at a different
actor's `mountinfo`; the scanner recorded that original lifetime as
disappeared and continued. Do not attach that errno or disappearance to
the terminal actor. The raw response and settlement facts retain the
separate operands and identities.

On this run the maintained scan needed longer than the saved 14.5-second
helper allowance just to reach its refusal. It did not hit the experimental
cap. The measurement does not show how long complete visibility takes, why
the terminal actor's view was insufficient, or whether the same actor
caused a historical interruption. A larger budget alone would not make
this observation complete. There is no basis for a numeric recovery-budget
recommendation, non-use, or another cleanup.

## Follow-up: why the terminal Wolf actor refused

The terminal refusal came from a successful read of an empty actor
`mountinfo` during direct-reference ancestry inspection. In
[`_proc_reference_parent`](../../../../../src/batocera_gow/host/output_references.py#L548),
the empty-byte guard raises `mount visibility` with the actor's `mountinfo`
path and no chained syscall error. That is the only route that supplies all
three fields in the retained [private error shape](../../../../../src/batocera_gow/host/output_references.py#L85).
A syscall failure retains its cause, a malformed table says `invalid mount
visibility`, and the [changed-view guard](../../../../../src/batocera_gow/host/output_references.py#L609)
does not set a path. The earlier `EINVAL` event is from a different actor
and did not cause this refusal.

One bounded, read-only SSH probe selected the terminal `visibility_error`
record, not the earlier `visibility_events` entry. It matched the original
machine, admin root and reservation parent, then matched the actor's recorded
proc-directory device, inode and kernel start tick before and after its
observations. Both fresh `mountinfo` reads succeeded and returned zero
bytes. The actor's cwd and root links had absolute `/proc/<pid>/fdinfo`
form and their direct stats returned the same directory device and inode.
That device was disjoint from the original allocation and upload pins,
which still cover both state-only candidates. No process path, inode or
device from the probe became an original pin.

With these observations, [scan order](../../../../../src/batocera_gow/host/output_references.py#L901)
takes the cwd route first. The direct stat and complete, disjoint pins
reach the empty-table guard before any synthetic actor-relative pathname
is built. The retained error identifies that guard at measurement time,
but it does not record which direct reference reached it then. Linux
[`mounts_open_common` and `show_mountinfo`](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c)
explain how a root below the visible mountpoints yields an empty table.
The empty table does not establish what ordinary ancestors lie outside
that view.

The probe exited 0 in 0.401 seconds with no stderr, using 86 bounded
observations and 8,241 bytes. It opened no FD inventory, maps, command
line, environment or media. The private probe, original-record selection,
allowlisted facts and transport record are in
`/tmp/g06-terminal-mount-visibility.VuonLssM` with directory mode `0700`
and file modes `0600`. No full scan, cleanup, restart or resource change
ran. This explains why more time would not have made that measurement
complete. It does not prove non-use or explain either historical timeout.

## Follow-up: a complete alternate table is necessary but insufficient

A bounded fixture used private user, PID and mount namespaces on Linux
6.12.63 x86-64. The maintained `scan_local` inventory contained one live
actor. Its cwd and root were the same live proc `fdinfo` directory, bound
below an ordinary alias. The fixture pinned the original ordinary inode,
the actor start tick and proc directory, and the actor namespace and root
handles. The real actor table stayed empty. The scanner refused
`mount visibility` for the original pin, an unrelated pin and a separate
mapping control. The unrelated pin was a negative control for alias
matching, not a proof of scanner non-use.

An owned observer joined the exact namespace and opened its own
`mountinfo` through a proc directory descriptor acquired before joining.
It sent back the root descriptor and at most 256 KiB of freshly rendered
bytes. A separate foreign `listmount` census, capped below 257 entries,
translated unique IDs with `statmount(MNT_BASIC)` for exact comparison
with the legacy IDs in `mountinfo`. There was no reused actor table.

- **Visible alias.** The observer's 35 mount IDs matched the foreign
  census exactly. An inode probe through the observer root found the
  saved ordinary inode, not the unrelated pin.
- **Unrelated rename and restore.** The intervening full table changed
  and returned to the original bytes after the restore. The live proc
  root and alias inode did not change. The earlier exact-mount and poll
  experiments missed the corresponding change in the full view.
- **Proc mount overmount.** Both mount IDs remained in the full table at
  the same spelling. The pathname reopened the overmount, not the
  actor's held proc mount.
- **Namespace `/` overmount.** A fresh observer joined the same pinned
  namespace but returned a valid one-row table. It missed all 36 prior
  rows, including the protected alias and actual actor root mount. The
  foreign census returned all 37 IDs. The actor lifetime, root, cwd
  and empty table had not changed.
- **Join from a descendant user namespace.** Actual `setns` returned
  `EPERM`. The actor's view remained incomplete.

Linux v6.12
[`mntns_install`](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L5747)
uses `LOOKUP_DOWN` to choose the joining task's root and requires
`CAP_SYS_ADMIN` in both the caller and target owner user namespaces,
`CAP_SYS_CHROOT` in the caller's user namespace, and unshared filesystem
state. Proc renders relative to that chosen root. Joining the namespace
does not establish that the root covers it. The same source's
[`grab_requested_root` and `do_listmount`](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L5119)
explain why a foreign census can diagnose the observed top-root hole.
`LSMT_ROOT` is still relative to the root selected by the kernel, not a
general assertion that all mounts are reachable. In particular, a
same-namespace query uses the querying task's filesystem root.

The mapping control disproved negative ancestry even with a complete
observer table. A third private mount namespace bound an originally
pinned ordinary directory at a spelling shared with the scanner and
actor namespaces. It passed the open file to the future chroot actor.
The source task was reaped; a namespace descriptor kept its mounts
alive. The actor mapped the file and closed its descriptor. Neither the
actor's complete census nor the scanner's mount table contained the
originating bind. In both views the same spelling reopened a hard link
with the same device and inode, but its parent inode was not the
protected directory. The actual mapped mount ID was present only in the
third namespace. The actor also inherited an executable whose reopened
pathname matched its inode but had a different mount ID. These are two
ways an apparently correct namespace and file identity can still
misattribute ancestry.

The fixture could read the map's displayed symlink but following it with
`O_PATH` returned `EPERM`. Linux v6.12
[`proc_map_files_link_inode_operations`](https://github.com/torvalds/linux/blob/v6.12/fs/proc/base.c#L2297)
uses a separate `get_link` gate from `readlink`. Following the link needs
`CAP_SYS_ADMIN` or `CAP_CHECKPOINT_RESTORE` in the **initial** user
namespace, in addition to applicable proc access checks. Capabilities
inside the fixture's child user namespace do not supply this. The
fixture completed within its eight-second wrapper and did not measure
scan throughput.

### One exact Wolf mapping was accessible

One separately authorized read-only check selected the same recorded
terminal actor and used the existing host observation credentials. It
matched the original machine, admin root and reservation parent, and
the original process lifetime and its recorded mount namespace, root,
cwd and empty actor table before and after the check. It enumerated
only enough of `map_files` to select one entry. Opening that magic
link with `O_PATH` succeeded. `statx` returned its unique mount ID,
and `statmount` for that ID in the exact pinned actor namespace
returned the matching mount and namespace IDs.

The helper had a five-second alarm; the single SSH exchange exited 0
in 0.433 seconds with 221 allowlisted stdout bytes and zero stderr.
It read no mapping contents or complete mapping inventory, did not
join the target namespace, and performed no scan or resource effect.
The result distinguishes the helper's observed permission and ABI
from the local user-namespace denial. It proves access and attribution
for **one mapping**, not for other entries, `setns`, a complete
observer root, or non-use.

### Supported subset to test next

Keep the scanner unchanged until the following can be tested as one
actor pass. A narrow candidate enters at the current empty direct-cwd
guard in `_proc_reference_parent`, only when held cwd and root are the
same proc directory and original pins are complete. That identity is an
entry condition, not authority to skip any observation.

1. Bind recovery state to the original `_scan_process_family` lifetime
   and exact thread or process, with held namespace and filesystem-root
   descriptors. Use one bounded, separately settled observer for this
   actor. Join only the mount namespace, keep trusted proc access across
   the join, and execute no code from the target root. Admit the
   observer root only when fresh parsed tables match a separately
   rooted, fully accounted census and its enclosing topology. Reject
   missing or duplicate IDs, missing parents outside the proved base,
   inaccessible or changed paths, and ambiguous or unsupported roots.
   Never substitute another actor's table.
2. Route `_scan_process` and `_scan_open_files` through the alternative
   root only for this actor. Check cwd, root, exe and each filesystem
   descriptor through its actual live handle. For a file-backed mapping,
   bind the exact region to its `map_files` handle; `maps` text and
   device/inode alone cannot bind a mount. If any live reference cannot
   be opened or attributed to an attached mount in the proven table,
   refuse, including foreign or detached mounts. Do not acquire new
   privileges to follow it. Keep the existing lexical argument and
   direct original-inode checks; they do not replace handle attribution.
3. Derive lookup spelling from the held reference in the verified
   observer view, then verify a reopen against its mount and inode.
   A stable name or equal hard-link inode alone is insufficient. For
   a proc reference, verify the exact proc mount root before probing
   its ordinary containing inode chain. Use the existing mountpoint,
   translated bind/backing-source and mount-option matching in
   `_scan_mounts` at the final inventory boundary. Retain original pins
   and ordinary matching throughout. Keep fresh actor/root and full
   observer-byte checks at every consuming boundary; observe changed
   spellings and reopens as well as mount IDs. Agreement at the ends
   cannot stand in for an intervening check, and no passive sampling
   can promise to catch changes made and undone entirely between reads.
4. Exercise this through `scan_local` with an independently execed
   actor created inside the exact owned namespace before it chroots.
   Start with no foreign or detached references, and require both an
   unrelated result and the outside-root original-inode protection.
   Use the three-namespace mapping as a mandatory refusal, including
   where its map handle can be followed. Also require refusals on
   actual permission failure, root overmount, ambiguous proc reopen,
   intervening unrelated rename or malformed table, and lifetime
   replacement. The unprivileged fixture can test denied map follows,
   not the supported mapping pass.

The next discriminating local run needs the existing authorized
observation credentials that can follow a real map link, not merely
root inside `unshare`. It must exercise the complete supported actor
pass with the rename/overmount and foreign-reference controls. Set
explicit caps on rows, bytes, descriptors, mappings and observer
settlement, then measure that finite one-actor pass under the remaining
caller allowance. No new budget is established here. Ordinary actors
must retain the current table-read cadence; the previous read-size,
device-skip and poll timings do not answer this test. Leave recovery
blocked until the candidate works without widening authority or weakening
the existing failure boundaries, and review it before any further target
operation.

## Follow-up: the revised local prototype reached reference checks

The first prototype returned `unsupported observer rows`, but that
was not its final result. A later local receipt recorded three passing
no-use controls, with 3 process links, 257 descriptors, 52 mapped ranges
and 1,251 fresh view samples per pass. The hidden-pin control found the
protected ordinary ancestor through the actor's cwd. The strict
production scanner still refused the empty view in those same fixtures.

The next control was supposed to test a foreign _mapping_ with no
foreign descriptor left open. The scanner instead refused a foreign
descriptor before reaching the mapping. The actor fixture closed the
supplied descriptor after `mmap`, but
[Python's Unix mapping constructor](https://docs.python.org/3.14/library/mmap.html)
duplicates that descriptor by default. With an ordinary temporary
file on Python 3.14, closing the supplied descriptor left one matching
duplicate with `trackfd=True` and none with `trackfd=False`. The mapped
byte remained readable in both cases. The mapping-only fixture must
use `trackfd=False` and independently confirm no matching descriptor
before making claims about the mapping rejection. Keep the foreign
descriptor refusal as its own control.

The revised receipt establishes the two positive local controls and the
foreign-descriptor refusal, not the remaining mapping and changed-view
controls. It does not justify a scanner change, a new default deadline,
or a Wolf cleanup. No target or deletion operation ran in this follow-up.

## Follow-up: strict recovery without namespace attachment

The final saved prototype receipt, `/tmp/g06-actor-pass.N9EkCMQ7/attribution.{stdout,stderr,exit}`,
exited 1. Its three no-use rows took 488–529 ms each for one actor, 35
mount rows and 1,251 fresh view samples. The hidden-pin row identified
the original inode through cwd. The fifth row is an absolute regular
file at `fd/8`, not a map. The next assertion in `proof.py:584` stopped
the driver; that receipt contains no passing foreign-map, detached,
changed-view, replacement or ordinary-actor controls. Keep the earlier
reader and ancestry results separate. The measured actor was stopped for
the fixture; this timing does not include the rest of a live target
inventory. The saved adapter also reads `mountinfo` before delegating
ordinary processes to the strict scanner (`proof.py:432–435`). Merely
installing that adapter would change their read cadence. None of these
records provides a deployable negative observation.

The supported route without new namespace attachment is the existing
strict recovery operation, once it can finish a fresh, complete
observation. The [absent-state handler](../../../../../src/batocera_gow/host/native_remote.py#L5963)
joins the original allocation and upload, checks the original root and
reservation-parent pins, proves the reservation absent, and runs a
state-only retention scan. That scan brackets the kernel observations
with Docker inventory and structural checks. Only `complete: true` with
`protected: []` permits the final pin and absence check and
`non_use_verified: true`. It covers the original reservation and its
uploaded snapshot, not an independent disposition for the SSH admin
root. The [recovery host](../../../../../src/batocera_gow/host/integration_recovery.py#L1066)
publishes resource outcomes before reaching the workspace, then requires
settled resources and fresh local bind/mount non-use. SSH skips the
local namespace remover; do not treat the state-only result as root
retirement authority or send `image_local_root_remove` to SSH.

There is no safe receipt-only shortcut. The first explicit cleanup's
private report under `/tmp/g06-ssh-original-cleanup.6Q3Tfk` has
`image-reservation: cleaned` with `cleanup_complete: true`, but
`development-workspace: incomplete`. The report itself is `incomplete`.
The [staging receipt reader](../../../../../src/batocera_gow/host/integration_recovery.py#L1293)
requires a completed cleanup with matching contexts and settled
resources. `collect --from-run` selects `image_snapshot` for an image
reservation, not the state-only reference check. The maintained read-only
`retention_inspect` can explain a refusal, but neither it nor a saved
report is a negative result to consume in a later mutation.

The bounded diagnostic seam is already present. A completed incomplete
observation keeps the private visibility operation, obtained actor
identity, path and syscall cause, where applicable. A helper alarm
instead preserves the bounded interrupted stack and original cause
through the same request reducer. An empty table has no syscall errno;
a frame in `read_bytes` has no proven actor or reference kind. Preserve
the distinction rather than infer either fact or add a second scan.
For an ordinary local regression, feed the existing
[`nested_proc_reference`](../../../../../tests/integration/local/test_output_references.py#L813)
owned child into the private
[retention refusal fixture](../../../../../tests/integration/local/test_native_retention_failures.py#L154)
with a controlled empty actor-view read. Assert absence of a synthetic
pathname lookup, private actor identity and `complete: false`, the
original absent-reservation `ENOENT` cause, settled transport and
preserved originals. Use the unchanged
[deadline fixture](../../../../../tests/integration/local/test_native_deadline.py#L31)
as the other boundary: a genuine alarm must not publish an invented
completed scan. The
[workspace refusal fixture](../../../../../tests/integration/local/test_integration_recovery.py#L934)
covers the host-side protected outcome. These are useful local regression
seams, not a real alternate chroot view or a target non-use proof.

Two independent inputs are missing for the next effect grant. First,
under the existing observer credentials, all live actors in scope
must supply sufficient current views and reference attribution, or the
blocking original lifetimes must be naturally gone and the strict scan
must check the current inventory, including any replacement. Actor
disappearance alone is not a pass. Second, the complete observation
and final checks must fit the maintained allowance. The read-only Wolf
measurement reached an incomplete result in 37.643 seconds of scanning,
not a complete workload sample. [Exploration](../explore.md#long-running-test-ownership-versus-observer-lifetime)
accepts a separate finite interrupted-SSH recovery budget in principle,
but the Ready [specification](../spec.md#isolation-prerequisites-and-interruption)
and current caller still use the saved 15-second call, reserving 0.5
seconds for return. No numeric limit is justified or changed here.
Without a material change to the blocking visibility and evidence that
the strict path fits the supported limit, leave the original root and
workspace pinned. Do not schedule another cleanup to measure it.

This review read saved records and checked-in source only. It did not
execute the prototype, repeat the mapping-descriptor experiment, run
tests or access Wolf.

## Follow-up: the 120-second refusal still has the same live actor

The failed `image_remove_state` in
`/tmp/g06-original-cleanup-120.Eoc91VyN`, report
`1ac248636ef24734987e8141eec403ea`, retained `mount visibility` at
`/proc/1106177/mountinfo`, identity `[23,36214207,13667278]`, with no
syscall cause. In the [maintained scanner](../../../../../src/batocera_gow/host/output_references.py#L548)
the empty-byte guard supplies that path without an errno. The changed-view
guard has no path, and a malformed table has a different operation. The
separate `EINVAL` event for `/proc/1105932` is not this refusal. The receipt
does not record which direct reference encountered the empty table.

At 19:12 UTC one bounded SSH probe used the existing configured identity
and read-only observation credentials. It matched the saved machine and
original admin-root and reservation-parent pins before and after. The
observer opened the exact proc directory with `O_PATH`, read its kernel
start tick relative to that handle and checked the current numeric slot at
both boundaries. Both samples matched the original device, inode and
start tick and reported state `S`. Two independent `mountinfo` opens
returned zero bytes. Both cwd and root rendered in `/proc/<pid>/fdinfo`
form and had the same directory device/inode pair, `2097290:10681552`.
The mount namespace did not change between the samples. These facts match
the earlier bounded observations of this same lifetime. Linux's
[`show_mountinfo`](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c)
can omit the containing mounts when rendering below them from a chroot.
Neither the inner PID lifetime nor the workload owner was established.

The exchange exited 0 in 0.405 seconds with no stderr. It read only the
bounded authority and exact-actor inputs, not arguments, environment, FD
inventory, mappings or referenced-file contents. The probe, stdout and
transport receipt are under `/tmp/g06-latest-actor.in8rm6xc` at 0700/0600.
No full scan, namespace attachment, process action or cleanup ran.

### Why ordinary interfaces do not close this gap

- [`/proc/<pid>/root`](https://man7.org/linux/man-pages/man5/proc_pid_root.5.html)
  gives the actor's rooted view, not an independently rooted namespace
  base. A directory-relative `..` walk can give a positive inode match
  where it succeeds. The earlier private chroot control found the hidden
  original ancestor that way and got `ESRCH` after the inner task exited.
  It did not establish complete ancestry or mount inventory.
- [`statmount`](https://man7.org/linux/man-pages/man2/statmount.2.html)
  reports mount attributes and paths, not handles to the ordinary parent
  of each reference. A verified visible reopen can work in the observed
  subset. An overmount can leave the reported spelling unchanged while
  the path opens a different mount. The retained rename control also
  changed the full view without changing the particular proc mount query.
- A local unprivileged control opened two ordinary hard links under
  different parents. They had the same file device, inode and mount ID
  but different parent inodes and held spellings. `openat("..")` on the
  regular-file `O_PATH` handle returned `ENOTDIR`. The result is in
  `local-regular-file.json` in the receipt directory. Mount identity
  alone cannot replace the correctly rooted spelling and ancestry check.
  [`open_tree`](https://man7.org/linux/man-pages/man2/open_tree.2.html)
  without cloning gives another path handle, and
  [`pidfd_getfd`](https://man7.org/linux/man-pages/man2/pidfd_getfd.2.html)
  can only duplicate an existing open descriptor. Neither supplies an
  ordinary directory anchor for a regular file. Descriptor duplication
  cannot observe a mapping after its backing descriptor closes; following
  `map_files` remains a separate permission and attribution check.

The saved prototype still has three no-use controls and a hidden-pin
positive, not whole-actor acceptance. Its foreign-map case stopped on
`fd/8`; Python's mapping duplicated the input descriptor. Testing a
mapping-only reference requires `trackfd=False` and its own check that
no matching descriptor remains. The receipt also lacks passing detached,
changed-view and replacement controls. The one accessible Wolf map does
not fill those gaps. The privileged prototype was not executed.

There is no demonstrated causal production defect to patch: the scanner
refuses because it cannot prove a live actor's containing ancestry and
reference visibility. No complete target scan time is known. Keep the
original resources pinned. Wait for independently established natural
exit, or refer the exact task to its workload owner only after
independently identifying the actor, owner and impact. No process or
service action is authorized here. If a materially different view or
lifetime is later established, the coordinator must assess the unchanged
strict scan and allowance before any new grant. The current inventory,
including every replacement, still needs fresh proof at recovery.

## Follow-up: the blocking actor belongs to Wolf Steam

At 19:17:31 UTC, one read-only SSH probe matched the previous private
record's machine, admin-root and reservation-parent pins before and after.
PID `1106177` still matched `[23, 36214207, 13667278]` and reported `S`
at both boundaries. The probe pinned the proc directory and checked the
numeric slot, start tick, `comm`, parent and cgroup again before returning.
It did not repeat the mount-view observation.

The actor's `comm` was `steamwebhelper`. Its parent was also
`steamwebhelper`, followed by `steam`, `pv-adverb`, `srt-bwrap` and
`srt-client-cont`. All five parent lifetimes and their metadata were
stable. All six tasks shared one Docker cgroup. A formatted Docker
inspection of only that exact container matched a `WolfSteam` container
using the Games on Whales `steam:edge` image. It had no
`io.gow.integration.owner` label. The maintained
[system cleanup ownership check](../../../../../src/batocera_gow/host/native_remote.py#L3884-L3897)
requires the original container ID and matching owner, run and case
labels. This is a separate Wolf Steam workload, not a Ticket 06 cleanup
target. The probe did not identify the user of that Steam session. Any
decision to end or disturb it belongs to the workload owner.

The earlier same-lifetime receipt showed `root` and `cwd` resolving to
the same `fdinfo` directory. Chromium's
[`ChrootToSelfFdinfo`](https://github.com/chromium/chromium/blob/main/sandbox/linux/services/credentials.cc)
deliberately sets both there to take away ordinary filesystem access.
Its [setuid sandbox](https://github.com/chromium/chromium/blob/main/sandbox/linux/suid/sandbox.c)
can do the same. This explains the proc-rooted shape of the Steam web
helper's view without establishing which sandbox path this binary took.
Linux's [`show_mountinfo`](https://github.com/torvalds/linux/blob/v6.12/fs/proc_namespace.c)
skips mountpoints outside the task's root, so an empty table is consistent
with this sandbox and does not prove non-use.

The owner probe exited 0 in 0.530 seconds with no stderr. The private
receipt is `g06-actor-owner.k9u91hhh`, stored with directory mode 0700 and
file mode 0600. No argv, environment, unrelated process inventory or
referenced-file contents were read. No signal, restart, namespace
attachment, cleanup or retry ran. The original resources remain pinned.

## Follow-up: distinguish closing Docker inventory mismatches

The two owner-only recovery checkpoints after the Steam lobby and
standalone stream stops both record `image_remove_state` refusing with
`Retention resource inventory changed during observation`, with an original
reservation `ENOENT` in the cause chain. Both lack a comparison receipt.
Neither checkpoint can distinguish row membership, order, an inspect field,
or the shared binding. The earlier process visibility refusal does not
explain this later failure.

The [native helper](../../../../../src/batocera_gow/host/native_remote.py)
compares the full ordered opening and closing Docker inspect inventories and
the shared binding after the scan. The failure now carries a bounded private
receipt with row IDs, field paths and binding field names or an unavailable
status, without recording inspect values. The
[recovery coordinator](../../../../../src/batocera_gow/host/integration_recovery.py)
checkpoints that journal before the separate local workspace disposition.
Do not treat health or other mutable inspect fields as the cause without a
fresh receipt. Do not weaken the comparison or change the scan allowance.
