# 05: Cut over to the shared foreground integration command

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Own the coordinated host/runtime/caller cutover to `batocera-gow-native run SELECTOR...`, read-only `list`/basic `report`, one authoritative case manifest and installed `/opt/gow-full-x86/integration.py`. Reuse `Coordinator`, `NativeSession`, native probes and `native_matrix.py`. Migrate old --tier launch callers, pytest/qualification adapters and validators together; remove obsolete launch forms.

Deliver existing frontend, receiver, transport, parent-input and emulator/refusal/mode routes through their real bodies. Later system/provider tickets register actual implementations and requirements in this same inventory; never add placeholder passing cases or claim final all coverage before the whole specified inventory exists. Normal session ENTRYPOINT remains unchanged; explicit lower-level system adapters are distinct, with capability-specific admission.

Implement common phase/nested-operation outcomes, bounded original error/stdout/stderr preservation, required reached-stage evidence admission, source-log containment and per-artifact/case/run/history bounds from the parent. Start owned early observation before creation where needed. Qualify host interpreter/import/cwd, short paths, child umask, identity and actual fixture lifecycle. Preserve owned role/pidfd/reaping guarantees, exact legacy terminal semantics and selected-Xenia clocks.

Required inputs are ticket03's real debug policy and ticket04's admitted preparation/delivery/storage operations. Persist bounded foreground progress/context before effects; explicit collect/cleanup reconcile saved owned state with fresh authority, never resume/retry. See [failure evidence](../research/ticket10-missing-failure-evidence.md), [runtime inventory](../research/runtime-scenario-inventory.md) and [implementation boundaries](../research/implementation-boundaries.md). This ticket is integration owner for shared command/report callers; serialize overlapping edits.

The existing service-health snapshots and case ownership and cleanup records
are available to [ticket15](15-pulse-preservation.md) now. Ticket15 owns the
shared Pulse comparison and its live and saved-reader call sites. It need not
wait for this ticket's final gate. This ticket still needs ticket03 and
ticket04 for its own final acceptance.

Integration ownership clarification: this ticket owns Canary's installed `xenia-first-use.exe` build/packaging and installed-path consumption together with removal of external helper seeding. Reuse the declared Windows helper builder and normal packaging; packaged Canary must not depend on a host-supplied executable. Ticket08 preserves that compiled support in stable layers and compatibility inputs. Ticket11 owns its separate Windows SDL observer packaging and system controls. Device-free adapters must remain independent of Wolf through allocation, discovery, health and cleanup, not admission alone.

Both exact packaged inventories passed after
visual review: v43.1 has 83 applicable cases and 22 inapplicable
cases; v44 has 105 applicable cases. The v44 composition replaces
only the three full-frontend cases with reviewed whole replays on
the same image. The failed originals remain unchanged. See
[Progress](#progress) for proof paths and the final gate.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

Xenia evidence follow-up: the ticket 05 runtime owner preserves the existing
original-error record in the private checkpoint before cleanup. The focused
checks exercise the fresh-Xenia lease refusal and the shared coordinator's
transfer and public summary when probe teardown fails and final JSON is
unavailable. This does not reopen the historical gate or
authorize image delivery, Wolf runs, or changes to the launch and review
predicates. Installed proof needs a candidate containing the runtime change.

## Acceptance criteria

Contracts: [case inventory and command](../spec.md#shared-case-inventory-and-command-interface), [isolation and interruption](../spec.md#isolation-prerequisites-and-interruption), [host execution context](../spec.md#host-execution-context-and-fixture-parity), [process roles](../spec.md#process-roles-owned-handles-and-pid1), and [required evidence](../spec.md#common-report-and-required-evidence).

- [x] An exact leaf selects only that leaf; feature groups select all applicable member variants.
- [x] Mixed group/leaf selectors resolve a deduplicated union in manifest order. Adding another selector to `all` does not duplicate execution.
- [x] Fresh `all` and read-only `list all` expose the full declared runtime inventory. Check frontend full/display, all five receiver assertions, eight transport phases, six v44 parent-input behaviors on both backends, named emulator leaves, supported refusals, mode recipes and all system leaves against the spec tables.
- [x] Release applicability is explicit, including v44-only frontend display, native parent-input and Wayland MrBoom. A selection with no applicable cases is not a successful run.
- [x] Unknown selectors, unsupported combinations such as standalone `launcher-error`, and incompatible host/image manifests refuse before allocation. An intended refusal passes only at its named boundary, not on an unrelated error or timeout.
- [x] The existing libretro `launcher-error` cases pass an unknown `-emulator` to the stock launcher without changing the media or core. On both releases the original launcher proves the stock lookup refusal and exits nonzero before readiness and cleanup. A fallback launch, unrelated error, timeout, signal or forced teardown cannot pass.
- [x] Frontend and emulator cases preserve the ordinary image ENTRYPOINT with the installed dispatcher CMD and retain actual stock initialization, launch, input, completion and exit predicates. Migrated callers have no second tier launch path.
- [x] Receiver and transport cases retain their exact assertion bodies, required captures and separate legacy terminal-shutdown versus native live-withdrawal predicates. Parent-input uses its real host adapter without shipping pytest or compiler.
- [x] The installed Canary first-use helper replaces external helper seeding. Case-specific media, timings, provider and system contracts supplied by their owning tickets are admitted by the common runner.
- [x] Integration debug defaults on; explicit off wins before ENTRYPOINT. Missing required evidence still fails with verbose debug off.
- [x] An independent case gets fresh owned container/state and read-only admitted media. Required missing media or another unavailable prerequisite is blocked, not inapplicable or a pass. Independent runnable cases continue when cleanup and shared health hold.
- [x] Behavioral or case-local diagnostic failure allows the next independent case only after safe cleanup and shared health. Unsafe infrastructure, ownership, interruption or cleanup preserves not-run rows and stops further actions.
- [x] The report distinguishes behavior, diagnostics, cleanup and visual review. Aggregate precedence is failed, incomplete, review pending, then passed; only complete required acceptance returns zero.
- [x] Original operation/error/errno/operands, acquired role pins and clock-domain deadline facts survive collection and reduction, including early failure with absent later arrays and secondary serializer/publication refusal.
- [x] Unmatched bounded original bytes survive actual child drain, private publication, remote transfer and local reduction. Payload, process exit/status, stdout/stderr EOF and observed-target coverage remain distinct.
- [x] Required capture/log acquisition, retention, transfer or admission failure is a diagnostic failure even when behavior passed. Available required visual captures await content review; optional unavailable facts are not fabricated.
- [x] Owner-only `0700`/`0600` artifact paths and configured generation/transfer quotas enforce the spec defaults of 64 KiB stream samples, 16 MiB JSON/PNG artifacts, 256 MiB per case, 1 GiB per run and 4 GiB retained history. Full disk, escaped paths and collisions cannot create a pass or skip cleanup dispatch.
- [x] Actual original source logs and rotated siblings are contained before writers start, with the default 64 MiB source capacity separately admitted. Unsupported bounds, exhaustion and escape refuse; clipping copied samples is not source containment.
- [x] Host children use the qualified interpreter/import origin and cwd, safe short socket paths and intended umask. Owned pins reject same-name/replaced actors; actual PID1 or the declared subreaper settles adopted children rather than guessing from recorded PIDs.
- [x] Foreground admission fits the selected serial plan under existing stage limits before effects. Committed context and atomic nonterminal progress distinguish a case crash from interrupted/unknown owner or control loss.
- [x] Cancellation attempts bounded owned cleanup; explicit `collect` and `cleanup` require fresh authority and reconcile the original resources without detachment, reconnection, test resume, retry or deadline extension.
- [x] Focused actual process/filesystem/protocol controls, installed-session proof and current command/standards documentation demonstrate the cutover. Whole-spec acceptance still requires both exact packaged inventories and the applicable visual review; a focused run is not a proxy.

## Blocked by

- [03: Add startup-selected bounded project diagnostics](03-project-debug.md)
- [04: Maintain direct image delivery and consuming-storage admission](04-image-preparation.md)

## Progress

### 2026-12-06 03:41 UTC

The previous coordinator note treated all native acceptance for03/04 as a prerequisite to starting consumer code. That was stricter than this ticket's declared functional inputs. The actual debug-policy/configuration interface, maintained preparation/transport interface, real resident path and ordinary-user consuming-storage observation are now supplied and verified. Their remaining image-dependent acceptance is still required; it is not waived or relabeled.

Start the code cutover against those actual inputs and integrate it before expensive ordinary packaging. Verify the shared dispatcher, selectors, phase/evidence reduction and real caller boundaries locally; later use the intended images for the required native outcomes together with03/04. This preserves the approved blocker links and every acceptance criterion while avoiding an unnecessary intermediate image solely for an ordering assumption. Ticket07 owns concurrent local capacity/build resources and build/assembler/image files; serialize the Canary packaging handoff with that owner.

### 2026-12-06 07:40 UTC

The worker ended with05 incomplete. Focused core collection failed before any tests ran because `integration_results.py` and `integration_evidence.py` import nonexistent `integer` from `native_remote`. Saved failure output is `/tmp/g05t.f1RFiX/{core.stdout,core.stderr}`. Repair the actual import/validator contract before another check; the failure itself is established.

Actual compiled inputs exist. `/tmp/g05p.g4Rvkm/` contains the real119296-byte AMD64 PE32+ first-use export and seven staged source/build/legal files. `/tmp/g05n.0rysul/` contains the compiled AMD64 ELF native receiver, build information and retained XML/generated C/header/legal inputs. Its declared toolchain image is `sha256:227fd14dc5df59d5af2da9bbab7f697a4a8b0e95be64bdc2df649905201e9263`. Compiler jobs settled and returned Docker ownership. No installed/Wine/native acceptance follows from compilation.

The handoff explicitly leaves saved-context collect/cleanup with fresh authority, bounded parent-driver capture/original errors, early observation, source-writer quota/EOF coverage, partial-report edges and remaining caller/output assertion migration incomplete. Current sources have no fresh core pass or lint claim. Finish these reachable requirements, verify after the last edit and record exact evidence here before handing off; do not treat a failed collection or unfinished code as a user blocker.

### 2026-12-06 09:02 UTC

Recovery repaired all nonexistent `integer` imports/calls with the actual
`native_remote.text_number` validator. The source cutover now includes canonical
selectors and versioned installed declarations; shared reached-stage/typed
evidence admission; private durable foreground contexts; fresh-authority explicit
collect/cleanup; nested case origins and whole-case visual review; bounded
artifact/history publication; bounded owned parent-driver transport; and migrated
qualification/public callers. This is source work, not completed acceptance.

Focused checks exposed and repaired three additional real consumer defects:
the supervisor retained duplicate target pipe ends, hiding target EOF; resolving
the configured interpreter symlink silently selected base Python instead of its
virtualenv; and updating a copied `record()` dropped acquired allocation pins
from durable context. Foreground lock ownership now closes deterministically
with the existing artifact owner. Original error operands/details/implicit causes
remain bounded and private; independent artifact retention is attempted before
reducing remote refusals. A failed required parent-input prerequisite blocks
later allocation even when its cleanup succeeded.

Actual evidence:

- `/tmp/g05z.692gd1/{core.stdout,core.stderr}`:47 selector/context/process/quota/
  real-filesystem reconciliation cases passed before genuine retained-native
  producer admission failed. The latter exposed missing retained role pins and
  original consumer bytes; those source defects were then corrected.
- `/tmp/g05a.0I7sXB/{core.stdout,core.stderr}`: the genuine maintained transport
  producer and four retained mutations passed, `4 passed in15.28s`. Mutations
  remove required evidence, corrupt process settlement, remove origin binding,
  or alter typed probe proof; no fabricated passing row supplies the baseline.
- `/tmp/g05i.SumUQA/`: selected changed-source undefined-name checks passed;
  installed CLI listing exited0; unknown selector and removed `--tier` both
  refused with exit2 before effects. `/tmp/g05s.cX3RKu/` retained the earlier
  successful installed CLI help proof. These are not full lint/type/global gates.
- `/tmp/g05x.dEohYd/`: remaining real source-EOF failure is a `PermissionError`
  reading an unrelated same-UID process's `/proc/.../fd`. Do not rerun merely to
  confirm it or ignore unreadable holders. Replace UID-wide enumeration with
  authenticated original writer pidfd/start pins and maintained descendant
  ownership coverage. An ended original pidfd proves only that actor's closure;
  incomplete descendant/adoption coverage must remain unavailable. Tests must
  use their genuine owned helper/current-process writer pins. This reachable
  runtime fix remains unfinished, not blocked on native image inputs.

The broader `/tmp/g05c.6mQIx5/` and subsequent `/tmp/g05q.vh9cEJ/` focused attempts
hit their finite command deadlines and are not passing runs. Parent-driver,
qualification/review callers, device-free full lifecycle and remaining negative
paths still need their final focused verification after the EOF correction.
`test_image_qualification.py` now uses a finite inventory of unchanged real
maintained recipes and genuine whole-case reviews; its migration landed without
a check. Full formatting/lint/types and coordinator global gates remain owed.

The actual compiled first-use admission/build information and receiver ELF/
toolchain receipts under `/tmp/g05p.g4Rvkm/` and `/tmp/g05n.0rysul/` were read,
not rebuilt. The independent compiled-support review and both07 base reviews
reported no evidence-backed blockers. Preserve those slices and current inputs.
Installed/Wine/native acceptance, including all five native smoke families,
remains unchecked and owed. Ticket05 stays **In progress**; no acceptance
checkbox, full-regression gate or native claim is awarded by this recovery.

Recovery ownership for the next worker is the ticket05 core, not compiler/base
work. Host changes are in `execution_context.py`, `integration_{results,evidence,
report,recovery,review_session}.py`, `native_{artifacts,integration,preparation,
remote}.py`, `qualification.py`, `qualification_checks.py`,
`qualification_process.py` and `parent_input_remote.py` under
`src/batocera_gow/host/`. Runtime changes are in `integration_logs.py`,
`emulator_lifecycle.py`, `duckstation_wrapper.py` and
`diagnostics/emulator_probe.py`. Existing ticket05 manifest/dispatcher sources
remain part of the cutover. Caller/test migrations are under
`tests/integration/local/`, including the new command/artifact/reconciliation/
runtime-evidence tests, native integration/transfer, parent remote/gate,
qualification/review tests and their native/qualification executable fixtures.
Documentation changes are in root `README.md`, `tests/README.md`,
`docs/current/tooling.md`, `docs/standards/general.md` and this ticket.

Exact next EOF change: replace `integration_logs.settled_source_log`'s UID-wide
`/proc` scan with explicit original owned writer handles supplied by
`EmulatorProbe` and the maintained launcher/root-owned descendant boundary.
Use the existing emulator identity/pidfd and creator-owned launcher handles;
validate original start/identity around live descriptor acquisition, and never
inspect a reused numeric PID after the original pidfd ended. Preserve rotation
directory/inode containment and bounded original samples on failed acquisition.
Unreadable admitted writers must fail acquisition. `ProcessTree.scan` currently
suppresses discovery `PermissionError`, so it alone cannot establish complete
descendant/adoption coverage; unavailable coverage cannot claim all-writer EOF.
The filesystem tests must pass genuine owned helper pins, and a genuine current-
process pin for intentionally held rotated writers. No unrelated same-UID host
process is ownership authority. This is the runtime worker's proposed recovery
boundary; it has not been implemented or verified.

All four recovery children have completed and are idle:
`IntegrationCoreRecovery.ParentDriverRecovery`,
`IntegrationCoreRecovery.ArtifactQuotaRecovery`,
`IntegrationCoreRecovery.RuntimeEvidenceRecovery` and
`IntegrationCoreRecovery.SelectorCallerRecovery`. No child is still editing.
All started check jobs have completed or reached their recorded finite deadline;
no active check/service/build job is being handed over. The final mutation-only
rerun completed successfully as recorded above. Source verdict remains incomplete
and is not an eligible ticket06/09 prerequisite.

### 2026-12-06 09:36 UTC

The UID-wide source-log scan is replaced by original emulator/launcher pidfds
and a pre-creation authenticated namespace-init adoption boundary. Bounded
task-children traversal includes all owned branches, regardless of UID, and
refuses unreadable or changing coverage. Baseline actors retain their original
pidfds so recycled identifiers cannot become exclusions. A live capable writer
without a currently writable descriptor is not terminal EOF. Rotation/inode
containment and the actual bounded tmpfs quota remain enforced. Failed
acquisition retains bounded original bytes and typed failure facts.

Observed source checks:

- The real writer/rotation/adoption/unreadable-writer, public command/context
  and owned-process selection passed62 tests in25.13seconds using a fresh
  short temporary root. An earlier invocation reached all test bodies but
  exited1 while pytest tried to retire unrelated old temporary state; it is
  not a passing invocation.
- After retaining baseline pidfds, five focused writer/quota regressions passed
  in0.41seconds. The orphan test keeps a genuine descendant writer alive after
  its original parent's pidfd ends, then admits EOF only after actual exit/reap.
- Five parent recovery regressions passed in11.21seconds. They exercise a
  genuine retained root after child cleanup, stop-time original binary bytes,
  late collection failure and safe root preservation. The fixture now uses the
  actual virtualenv executable directory instead of a relocated interpreter
  symlink that selected base Python.
- Six device-free protocol checks passed in8.06seconds. Actual owned control
  children prove binary output/exit/EOF, stopped-writer collection, exact
  original Docker ID/start epoch, isolation and replacement refusal. The
  external Docker metadata fixture deliberately emits no passing system probe.
  This is common lifecycle proof, not installed system-case acceptance.

The common host adapter now allocates owned state, creates the fixed installed
root-PID1 dispatcher without Wolf/devices/media, observes its original container
epoch, settles writers, collects declared artifacts and original console bytes,
and removes only freshly admitted unused resources. Saved collect/cleanup
uses the same boundary without rerunning the scenario.09 supplies the actual
system definitions/body/retained validator.06 now owns the shared host modules
and payload loader for coherent source staging;13 owns the runtime provider
hooks. The verified core is a functional input for06/09, correcting the previous
ineligible-input disposition without awarding native or full-ticket acceptance.

Caller verification remains unfinished. The retained review fixture initially
constructed a default selector after narrowing its finite inventory; construction
was moved before narrowing. Its next actual run still failed: transport consumer
metadata did not match the configured hardware producer, and an emulator fixture
constructed an unrelated `nes/fceumm` selector absent from that finite inventory.
Those are reachable fixture/consumer issues, not passing review coverage.
Device-free preparation also exposed an outdated refusal-message assertion,
which is migrated but awaits the final coherent caller run. Parent/global hooks,
typing, final source review and every installed/native smoke remain owed.

The retained command receipts for the verified functional inputs are:

- `/tmp/g05e.6CFSYq/{core.stdout,core.stderr}`:
  `timeout 45 .venv/bin/python -m pytest -q --basetemp /tmp/g05e.6CFSYq/t tests/integration/local/test_runtime_evidence_recovery.py tests/integration/local/test_integration_command.py tests/integration/local/test_input_transport.py`.
- `/tmp/g05r.2ngoTT/{parent.stdout,parent.stderr}`:
  `timeout 40 .venv/bin/python -m pytest -q --basetemp /tmp/g05r.2ngoTT/t tests/integration/local/test_parent_input_remote.py -k 'saved_parent_cleanup_collects_finalizer or foreground_cleanup_reconciles or saved_parent_collect_and_cleanup or saved_parent_cleanup_stops'`.
- `/tmp/g05m.JJauPV/{system.stdout,system.stderr}`:
  `timeout 35 .venv/bin/python -m pytest -q --basetemp /tmp/g05m.JJauPV/t tests/integration/local/test_integration_system_protocol.py --maxfail=1`.
- `/tmp/g05o.11nRex/{writer.stdout,writer.stderr}`:
  `timeout 35 .venv/bin/python -m pytest -q --basetemp /tmp/g05o.11nRex/t tests/integration/local/test_runtime_evidence_recovery.py -k 'source_file_eof or rotated_writer or ended_original or unreadable_original or exhausted_source'`.

These are exact completed commands, not proposed final gates. Later common
system adapter, coherent-staging and provider/audio changes need their own final
focused consumer checks before any whole-ticket verdict.

### 2026-12-06 10:18 UTC

Final05-owned source checks are complete after the last source edit. The strict
source-log boundary retains original writer pidfds/start identities and a
pre-creation `SourceLogScope(OwnedProcess)`; `settled_source_log` now receives
the original writer pins and that maintained adoption scope, not a UID filter.
The existing supervisor status consumers preserve original PID/start fields;
ordinary `ProcessTree` behavior is unchanged.13 owns subsequent probe/provider
integration. Required unknown/unreadable coverage remains acquisition failure.

The generic device-free adapter executes installed system recipes through
existing owned state and bounded structured operations, without Wolf, devices
or media. It retains each independently acquired file even when another fails.
Private artifact publication now admits the canonical `.jsonl` extension under
the existing basename/ownership/size limits: the genuine system progress file
previously failed publication, correctly preserving the remote root. Cancellation
now retains original `KeyboardInterrupt` facts, attempts owned cleanup and
prevents later cases. A real SIGINT regression verifies this boundary.

Completed exact commands and original output:

- `/tmp/g05z.DXuhia/{core.stdout,core.stderr}`:
  `timeout 45 .venv/bin/python -m pytest -q --basetemp /tmp/g05z.DXuhia/t tests/integration/local/test_runtime_evidence_recovery.py tests/integration/local/test_integration_command.py tests/integration/local/test_input_transport.py --maxfail=1`;
  **62 passed in28.00seconds**, exit0.
- `/tmp/g05v.MgnI4T/{system.stdout,system.stderr}`:
  `timeout 30 .venv/bin/python -m pytest -q --basetemp /tmp/g05v.MgnI4T/t tests/integration/local/test_integration_system_protocol.py --maxfail=1`;
  **8 passed in16.41seconds**, exit0. The maintained system producer actually
  refuses non-root-PID1 execution; the entire host failure/retention/cleanup
  lifecycle and real cancellation run without a fabricated successful report.
  Docker daemon metadata is explicitly modeled; this is not installed system
  acceptance.
- `/tmp/g05f.PpTLyC/{parent.stdout,parent.stderr}`:
  `timeout 45 .venv/bin/python -m pytest -q --basetemp /tmp/g05f.PpTLyC/t tests/integration/local/test_parent_input_remote.py tests/integration/local/test_integration_recovery.py --maxfail=1`;
  **31 passed in31.45seconds**, exit0. Real finalizer bytes and late collection
  errors survive cleanup; cleanup-complete actors do not hide a retained root.
- `/tmp/g05k.N4kFY8/{caller.stdout,caller.stderr}`:
  `timeout 15 .venv/bin/python -m pytest -q --basetemp /tmp/g05k.N4kFY8/t tests/integration/local/test_remote_operation_contracts.py -k 'native_create_keeps or native_image_status or native_json_boundary or removed_chunk or native_collect_keeps' --maxfail=1`;
  **10 passed in0.23seconds**, exit0. Removed chunk/load APIs refuse with no
  effects; private original errors and independently retained siblings remain.
- `/tmp/g05y.IXfR4e/{device.stdout,device.stderr}`:
  `timeout 35 .venv/bin/python -m pytest -q --basetemp /tmp/g05y.IXfR4e/t tests/integration/local/test_native_delivery.py -k 'device_free or image_only' --maxfail=1`;
  **5 passed in2.44seconds**, exit0.
- `/tmp/g05l.bZlW55/{writer.stdout,writer.stderr}` retains the final five bounded
  source-writer/quota checks, **5 passed in0.41seconds**; the subsequent62-test
  command above repeats those actual bodies against the final05 source.

The last attempted saved-review fixture remains a failure, not verification:
`/tmp/g05s.EzoXr6/{review.stdout,review.stderr}`, exact node
`tests/integration/local/test_image_qualification.py::test_review_resumes_qualification_without_replaying_any_phase`,
exited1 in19.01seconds. Transport and parent cases passed; xemu, MrBoom and
Xenia failed integrity with `Unknown integration selector: nes/fceumm` after
the fixture narrowed its inventory.16 received the exact raw session report
and whole-file ownership for this migration. Higher-flow component models may
use `NativeSession.run` and `Qualification._native_evidence`; strict retained
readers still require validated producer/retention inputs. Do not manufacture
helper, provider or GPU receipts to make that fixture green.

Shared hooks/types, coherent remaining caller/review checks after16 handback,
independent final review and authorized installed/native gates remain parent
work. The ticket remains **In progress**, with no whole-ticket acceptance claim.
There are no active05 check jobs or children at this handoff.

### 2026-12-06 10:34 UTC

The independent system-adapter review found a real private-evidence loss:
failed Docker children left earlier and failing operation receipts only on the
remote Operations instance. The common private-error boundary now snapshots
those bounded structured receipts before teardown, including failures after a
completed command, nonzero child status and supervision failure. Original
exception causes, private stdout/stderr samples, status, deadlines, pipe EOF and
settlement remain separate facts. Console collection uses the same mechanism;
independently acquired installed files survive its failure.

The retained consumer also needed correction. The first actual delivered
startup failure exposed the generic64-item list limit clipping the real Docker
create argv.16's receipt-aware common failure_record boundary now admits the
finite eight-receipt envelope with a2MiB aggregate limit,128KiB strings,
128-item lists and depth20, while generic failure bounds remain unchanged.
The original failed run is `/tmp/g05receipt.HakjW6/{command,stdout,stderr,exit}`:
one failed, eight passed. A second attempt,
`/tmp/g05receipt.cQLgDB/{command,stdout,stderr,exit}`, failed after12 passes
because its test incorrectly expected pipe EOF after the process-wide alarm
interrupted the drain. The producer had truthfully retained EOF=false,
exit/settlement=true and the original deadline exception. The regression now
compares the complete supervision cause with the saved failed receipt rather
than upgrading unknown EOF to observed EOF.

The directly affected system privilege declaration now grants only the missing
KILL capability in addition to its existing explicit set. Root PID1 must signal
owned children after their intentional app-UID drop. Exact readback rejects a
missing KILL capability, unexpected capabilities or changed root identity. The
protocol fixture derives capabilities from the actual create argv instead of
manufacturing the expected declaration. This is declaration/readback proof,
not installed cross-UID cleanup acceptance.

Final focused verification after the last coherent source/test edit:

```text
timeout 45 .venv/bin/python -m pytest -q --basetemp /tmp/g05receipt.Bebd7v/t tests/integration/local/test_integration_system_protocol.py tests/integration/local/test_remote_operation_contracts.py -k 'integration_system_protocol or native_create_keeps or native_image_status or native_json_boundary or removed_chunk or native_collect_keeps' --maxfail=1
```

The command exited0 with **24 passed,126 deselected in30.32seconds**.
Exact command, stdout, stderr and exit status are retained under
`/tmp/g05receipt.Bebd7v/`. Four new cases execute real owned start/logs children
with nonzero exit or supervision deadline, through unchanged native_payload,
SSHTransport, RequestError and the real retained report/collection consumer.
They retain prior create/inspect receipts, original24,000-byte stdout and
23,000-byte stderr, child status, deadline/EOF/settlement and original causes;
an unrelated live sibling survives. Logs failures preserve the genuine
non-PID1 installed-producer refusal and its manifest independently. The public
allowlist exposes no private operands, samples or paths. Docker daemon metadata
is explicitly modeled, and no fixture supplies an installed passing report.

The private contract is `private_failure.operations`, carried as
`RequestError.facts.original_failure.operations`; it is a detached snapshot,
not string notes.06's LocalStagingCompletion received both remote source files
after this proof; native_payload itself needed no receipt change.16 received
the observed retained-consumer proof. No05 check job remains active.

Recovery is not yet coherently cut over: the new explicit target guard requires
transport, RunContext and owned configuration target_kind/target_identity, but
06's production target fields/local-root endpoints had not landed when its
previous worker ended. Old untyped SSH recovery currently refuses. The focused
guard output `/tmp/g05u.u2dE2r/{target.stdout,target.stderr}` records four passes
in0.52seconds, not production recovery completion. LocalStagingCompletion owns
the remaining recovery/caller migration; the earlier31-parent-test proof
predates that guard and cannot establish the current coherent gate.

Whole-source hooks/types, coherent remaining callers, independent final review,
installed system behavior and all required native smoke families remain owed
to the parent. No Docker, SSH, media, build, Git or registry effect ran in this
correction. Ticket05 remains **In progress** with acceptance boxes unchanged.

### 2026-12-06 10:55 UTC

The generic system adapter now separates original container authentication from
execution isolation policy. Creation, start readback and active observation
still require the fixed command/root identity, application UID/GID environment,
owned writable home, admitted read-only development mounts, exact capabilities
including KILL, network/namespace/device restrictions, bounded tmpfs/logs and
resource policy. Collect, stop and remove authenticate the persisted original
creation ID, image, run/case/owner labels, root/state pins and exact target
context without requiring that failed creation policy to become valid.

Started actors require their original persisted start epoch and zero restarts.
A policy refusal before start permits cleanup only for the authenticated
never-started Docker creation. Missing original creation identity refuses even
when the daemon model reports absence. Fresh exact name and original-ID queries
reconcile absence; missing client state cannot substitute. Replacements, changed
epochs/labels/root pins/target context and unknown original identity permit no
stop, logs, removal or state retirement.

Original creation refusals and structured operation receipts survive the actual
delivered helper and saved report. Successful owned cleanup does not promote
those cases to passes. Independent artifact failures still permit sibling-file
and original-console collection. Required publication failures preserve the
remote owned state after settling/removing its authenticated container. The
case-observations file is now an explicit truthful pre-retirement snapshot;
the final row records actual state removal separately. Exclusive filesystem
collisions exercise create-receipt, probe and observation publication failure.

Ownership was serialized. LocalStagingCompletion explicitly released
native_remote.py/native_payload.py after its local-namespace batch. The parent
also granted the minimal integration_system.py correction. The remote files
were returned for06's final namespace-absence change, and06 froze its coherent
namespace/target callers before the final checks below. All three shared
modules have now been handed back to06;16 received the retained-consumer
contract and proof. No report/result/evidence consumer file changed in this
tranche. LSP references supplied all nine former `_system_owned` call sites;
the mixed function and its callers were replaced, not bypassed by a flag.

Observed focused verification:

- `/tmp/g05identity.V4cZqG/{command,stdout,stderr,exit}` records the initial
  protocol tranche, exit0, **34 passed in88.33seconds**. Its exact command was
  `timeout 90 .venv/bin/python -m pytest -q --basetemp /tmp/g05identity.V4cZqG/t tests/integration/local/test_integration_system_protocol.py --maxfail=1`.
  Further publication-order and saved-recovery regressions were added afterward;
  this is not the final source verdict.
- `/tmp/g05identityfinal.uKZHWp/{command,stdout,stderr,exit}` records
  `timeout 65 .venv/bin/python -m pytest -q --basetemp /tmp/g05identityfinal.uKZHWp/t tests/integration/local/test_integration_system_protocol.py -k 'cleanup_refuses_replaced or failed_policy_refuses_observation' --maxfail=1`.
  Exit0, **19 passed,20 deselected in41.84seconds**. Genuine owned command
  children and persisted daemon metadata distinguish strict policy refusal
  from safe original cleanup, while identity changes still forbid effects.
- `/tmp/g05policy.1PJwD1/{command,stdout,stderr,exit}` records
  `timeout 75 .venv/bin/python -m pytest -q --basetemp /tmp/g05policy.1PJwD1/t tests/integration/local/test_integration_system_protocol.py tests/integration/local/test_remote_operation_contracts.py -k '(integration_system_protocol and not cleanup_refuses_replaced and not failed_policy_refuses_observation) or native_create_keeps or native_image_status or native_json_boundary or removed_chunk or native_collect_keeps' --maxfail=1`.
  Exit0, **30 passed,145 deselected in59.74seconds**. This covers delivered
  create/start refusals and receipts, original binary stdout/stderr, independent
  live sibling survival, unsafe-file sibling collection, publication collisions,
  and actual schema2 saved cleanup with fresh authority and no scenario replay.
  The original failed saved context remains unchanged.

The two final commands cover all39 current protocol cases plus10 affected
operation consumers after the last coherent06/05 source edits. Docker daemon
metadata is explicitly modeled; command children, filesystem publications,
helper delivery and retained consumers are real. The maintained system body
still genuinely refuses non-PID1 execution. No fabricated passing system probe,
Docker daemon action, actual SSH connection, native/media/build/registry/Git
effect or global termination ran. Earlier failed baselines remain failures and
were not rerun merely to confirm them.

Next, the parent integrates06/16 and independently reviews the final source,
runs its authorized whole-source/global gates, then obtains installed system
and required native smoke acceptance. Those outcomes are not established by
this isolated protocol proof. Ticket05 remains **In progress**, acceptance
boxes unchanged, with no active05 check job at handback.

### 2026-12-06 10:59 UTC

The final safety review found a further ambiguity in the10:55 source. Losing
both creation checkpoints and the client ID could still make a dispatched
creation look absent from its old name alone.06 granted a second narrow
native_remote.py write window. Unknown/dispatched creation now refuses when
its persisted ID is missing, including after both checkpoints disappear.
Only the existing explicit never-dispatched context may admit pre-creation
absence, and that path still performs fresh daemon absence/non-use queries.
New regressions cover an absent actor and a renamed original under each
checkpoint-loss combination, plus genuine pre-creation cleanup. The reported
CapAdd typing defect was corrected with strict string admission before sorting;
no isolation policy was relaxed.

This supersedes the earlier49-test final-source statement. After the last
guard/test edit and06's coherent caller cutover, the complete focused verdict
is **53 passed**, covering all43 current protocol cases and10 affected callers:

- `/tmp/g05guardfinal.gzEQLN/{command,stdout,stderr,exit}`:
  `timeout 65 .venv/bin/python -m pytest -q --basetemp /tmp/g05guardfinal.gzEQLN/t tests/integration/local/test_integration_system_protocol.py -k 'cleanup_refuses_replaced or failed_policy_refuses_observation' --maxfail=1`;
  exit0, **19 passed,24 deselected in41.75seconds**.
- `/tmp/g05policyfinal.nbMgCi/{command,stdout,stderr,exit}`:
  `timeout 80 .venv/bin/python -m pytest -q --basetemp /tmp/g05policyfinal.nbMgCi/t tests/integration/local/test_integration_system_protocol.py tests/integration/local/test_remote_operation_contracts.py -k '(integration_system_protocol and not cleanup_refuses_replaced and not failed_policy_refuses_observation) or native_create_keeps or native_image_status or native_json_boundary or removed_chunk or native_collect_keeps' --maxfail=1`;
  exit0, **34 passed,145 deselected in61.97seconds**.

The actual source and final proof were returned to06 and16. All shared files
are released and no05 check job remains active. The earlier native/installed,
independent review, whole-source typing/hooks and parent global gates remain
owed. These isolated process/filesystem/protocol passes do not qualify a real
Docker daemon or installed system execution, and ticket05 remains In progress.

### 2026-12-06 20:08 UTC

The twelve assigned guest files are frozen after behavior-preserving static
cleanup. Cohesive helpers now separate metadata/first-use output settlement,
launch admission, renderer descriptor acquisition, source-log ancestry and
file-sample settlement, without replacing stock launch paths or adding deadline
grace. Original failures, partial evidence and cancellation remain distinct
from later diagnostic publication and cleanup. Parent-input production
invariants are explicit rather than optimization-dependent assertions.

LSP references supplied the clean API migration: `CaseDefinition.evidence()`
no longer accepts unused image selection, and `resolve_selectors(selectors)`
no longer accepts it either. All actual runtime, host and test callers were
migrated under17's shared-file barrier. The installed dispatcher and native
receiver retain their required exec/PID semantics; the parent explicitly
approved two locally documented S606 annotations for these fixed trusted
boundaries rather than subprocess replacements or lint-only forwarding code.

After the last coherent source edit, `.venv/bin/ruff check` with the configured
ALL policy passed all twelve guest files. `.venv/bin/ruff format --check`
passed those files plus the migrated integration-command test.
`.venv/bin/mypy` passed22 source files: the twelve guest modules, six host
callers and four affected test modules. The final command completed in1.23
seconds. Earlier scoped failures were corrected, not counted as passing
verification. No behavioral suite was rerun for this pure refactor.

Ticket05 remains In progress with acceptance boxes unchanged. The parent owns
independent final review, whole-source/global gates, final ordinary project-layer
packaging and installed/native acceptance for this frozen guest source.

### 2026-12-06 20:36 UTC

Both metadata and Xenia first-use command constructors now preserve the exact
original second-pipe creation exception when closing the acquired first writer
or reader also fails. One small common cleanup helper attempts both closes and
adds separately named, typed, bounded cleanup facts to the original exception.
The existing private probe publication and retained consumer preserve those
notes. Missing child identities and uncreated output remain absent.

Six deterministic regressions cover both constructors with writer failure,
reader failure and both failures. They allocate a real first pipe and reader,
inject EMFILE only at the second allocation, and perform each real close before
injecting its secondary error. Fixture finalization also owns any unfinished
resources. The assertions check exception identity, original class/errno/message,
bounded secondary facts, owner-only publication and the actual retained consumer.
Existing first-use/output assertions were separated into cohesive helpers without
weakening their checks.

After the final source/test edit, the affected test file and metadata callers
passed **55 tests,162 deselected in21.41seconds**. Configured Ruff ALL and
format-check passed both changed Python files; strict mypy passed those files
and the two affected caller test modules. Exact commands, raw stdout/stderr and
exit statuses are under `/tmp/g05-pipe-verified.nDeqMS/`. Earlier static failures
under `/tmp/g05-partial-pipe.zJY3lF/` and
`/tmp/g05-partial-pipe-final.o5bzD7/` were corrected, not counted as passing gates.

Guest source is frozen. Ticket05 remains **In progress**, acceptance boxes
unchanged. These focused process/filesystem results are not installed or native
acceptance. No whole suite, global hooks, Docker, SSH, build, service, media, Git
or registry effect ran. The parent's final ordinary packaging must include this
fix; the earlier ticket08 build evidence predates it and does not qualify it.
Next, the parent performs coherent integration/global checks and final normal
project-layer packaging before the outstanding installed/native gates.

### 2026-12-06 21:23 UTC

The assigned host orchestration sources are frozen after behavior-preserving
static cleanup. Private helpers now separate request checkpoints, returned
capability adoption, completion admission, selected artifact inventories,
startup input seeding, whole-case reduction and local CLI operations. Original
exception messages, source-frame bytes, sole-reader ownership, phase deadlines,
allocation/upload authority epochs and cleanup decisions remain unchanged.
Qualified input loading still unconditionally validates the saved shared run,
then revalidates under its evidence lifetime lock before execution.

Two coordinated interfaces landed with their owners. The review caller passes
the original snapshot, build ID and selection together in the approved frozen
`ReviewBuild`; none is derived from another. Ticket18's checked stdlib
`cleanup_target` source is included in both local and SSH bundles without
changing GOWSRC1, JSON or GOWIMG1 framing. This wiring is not cleanup-command or
native acceptance. The two caller typing repairs preserve malformed SDK input
and existing assertions; no behavioral test was added or run for this refactor.

After the last coherent source/caller edit, configured Ruff ALL and format-check
passed all five assigned host files and both affected caller test files.
Strict mypy passed15 explicitly selected source/caller files, including local
transport, review assembly and retained-result consumers. Earlier failed static
checks were corrected, not counted as passes. Existing documented complexity
exceptions were not broadened; the now-unused report-validation exception was
removed.

Ticket05 remains **In progress**, with acceptance boxes unchanged. The separately
owned492-finding NativeRemote baseline was neither rechecked nor repaired in this
tranche. Whole-source/global gates, independent review, final ordinary packaging
and installed/native acceptance remain the parent's responsibility. Actual06
execution stays paused pending the remaining coherent source handbacks. No
Docker, SSH, build, registry, service, media, userdata or Git effect ran.

### 2026-12-06 21:47 UTC

The parent-helper, device-free system adapter and native matrix static tranche
is frozen. Parent capture retains sole pipe readers, original deadlines and
first-error ownership; saved cleanup separates fresh actor admission, bounded
collection and original-root retirement. The system adapter separates actual
scenario execution, independent artifact acquisition, stopped-writer cleanup
and publication-before-state-retirement. Existing serialized errors, fixed
recipes, actor identities, source mounts and cleanup decisions are retained.
`os.fwalk` still closes deterministically through its actual generator contract.

Direct parent callers retain installed ENTRYPOINT/CMD validation, original
binary assertions and explicit fixture manifest injection. Review caught that
the imported manifest factory can bypass the qualification fixture's patched
finite inventory; the explicit manifest parameter and both existing callers
are preserved. Its independent image/build/manifest inputs have one narrowly
documented argument-count exception rather than an artificial argument bag.
Existing implicit-cause testing and trusted fixed-exec boundaries remain explicit.

After the final coherent edit, configured Ruff ALL and format-check passed
seven files: `parent_input_remote.py`, `parent_input_driver.py`,
`integration_system.py`, `native_matrix.py`, the two local parent test modules
and the runtime parent test module. Strict mypy with
`--strict --follow-imports=silent` passed those seven files plus
`native_integration.py` and `test_image_qualification.py`, nine explicit files.
Earlier static failures were corrected, not counted as passes. No behavioral
test was added or run for this static-only tranche.

NativeRemote was not edited or rechecked while18 owns its new endpoints.
Ticket05 remains **In progress**, with acceptance criteria unchanged.
The parent owns the remaining coherent NativeRemote handoff, independent
review, whole-source/global checks, ordinary packaging and installed/native
acceptance. No Docker, SSH, build, registry, service, media, userdata or Git
effect ran.

### 2026-12-06 22:03 UTC

NativeHelperStatic completed the NativeRemote whole-file static tranche after18
returned its endpoint window. Only `host/native_remote.py` changed. Capacity
accounting, original namespace checks, bounded evidence acquisition, frozen-upload
admission and repeated retention observations now have cohesive helpers.
Original resource admission still precedes expected-container admission.
The one interface cutover is `LocalNamespace.saved_pin`, retaining the same
saved-original validation without reopening paths. LSP found and migrated all
five references within NativeRemote; no alias or caller-file change was needed.

The static cleanup retains the checked stream/control protocols, private
exception classes/messages/causes and bounded output, original allocation/upload
epochs, sole-reader/deadline/settlement rules and strict repeated non-use checks.
No behavioral test was added or run. The parent approved only exact documented
temporary-path, inherited-parameter, checked-directory-fd and serialized-boundary
rule exceptions; existing intentional exceptions were not broadened.

After the final source edit, configured Ruff ALL returned no findings and
format-check passed NativeRemote unchanged. Strict mypy passed28 explicitly
selected source files: NativeRemote, its direct host import consumers, development
upload and parent-helper owners. Exact receipts are
`/tmp/g05-native-final.sTIk5Z/{ruff-all.json,format-check.stdout,format-check.stderr,mypy-files.txt,mypy.stdout,mypy.stderr}`.
Earlier failed static attempts are not passes.

NativeRemote is returned frozen to the parent. Ticket05 remains **In progress**;
acceptance boxes are unchanged. The parent still owns independent review,
whole-source/global gates, behavioral/native acceptance and final ordinary
packaging. No Docker, SSH, build, registry, service, media, userdata, cleanup or
Git effect ran.

### 2026-12-06 23:24 UTC

RunnerFixtureStatic completed the bounded local test-fixture static cleanup.
Only the ten assigned files changed: `test_integration_system_protocol.py`,
`test_native_transfer.py`, `test_integration_command.py`, `test_mrboom_host.py`,
`test_image_transport.py`, native executable fixtures `system_docker_protocol.py`
and `native_request_child.py`, and qualification executable fixtures
`parent_remote_process.py`, `parent_transport.py` and `parent_cases.py`, all under
`tests/integration/local/`.

Docker-protocol actions and failed-stream assertions now have cohesive helpers.
Original fixed commands, stdin/stdout protocols, binary stderr, operation order,
timeouts, capabilities, identity pins, private evidence and cleanup assertions
remain intact. Capability sorting uses the maintained text validator, not
coercion or filtering. Intentional fixture-only execution, temporary-path
metadata, private preparation access, empty invocation override and implicit
exception-chain boundaries retain only the parent's approved narrow exceptions.
No product source, runtime test, other fixture or behavioral scenario changed.

After the last source edit, configured Ruff ALL and format-check passed all ten
owned files. Strict mypy with `MYPYPATH=src --strict --follow-imports=silent`
passed those files plus the three direct callers `test_native_integration.py`,
`test_parent_input_gate.py` and `test_parent_input_remote.py`, thirteen explicit
files. Final receipts are under
`/tmp/gow-runner-fixture-static.Yw3tTbso/` as `final-ruff.json`,
`final-format-check.txt` and `final-mypy.txt`. The earlier mypy attempts failed;
the first lacked the source import path, and the second exposed the two typing
corrections included in the final passing check.

Ticket05 remains **In progress**, with acceptance boxes unchanged. Ownership
returns to the parent for integrated checks and behavioral/native acceptance;
04 retains exclusive Docker/SSH/Wolf delivery authority. No behavioral tests,
builds, native execution, services, registry actions or Git operations ran.

### 2026-12-06 23:33 UTC

RequestStaticFinal completed the remaining bounded request/fixture static tranche.
Only `host/native_request.py`, local `test_emulator_probe_contracts.py`,
`emulator_media_helpers/pin_wrapper.py` and Wolf `conftest.py` changed.
The request boundary now groups sole-reader registration, nonblocking I/O and
bounded buffers in one private owner. Public signatures, exception classes and
messages, original cause retention, byte limits, deadline origin, EOF/exit
observations and independent descendant settlement remain unchanged. Delivered
transport framing, private failure reduction and public summary consumers were
read, not modified.

LSP references covered the exported request API before editing. The parent
approved only narrow argument-count exceptions for the existing six-input
request API and parametrized ABI test, plus unused exact-keyword exceptions for
the isolated Popen environment and wrapper identity fixtures. No signature
workaround, test case removal or new behavior was introduced.

After the last source edit, configured Ruff ALL returned no findings and
format-check passed all four owned files. Strict mypy with
`MYPYPATH=src --strict --follow-imports=silent` passed sixteen explicit files:
the four owned files and twelve read-only source consumers, including native
delivery, NativeRemote, NativeIntegration, qualification checks, execution
context, development consumers and parent integration. Final receipts are
`/tmp/gow-request-static.FazNlzs8/{final-ruff.json,final-format.txt,final-mypy.txt,mypy-files.txt}`.

Ticket05 remains **In progress**, with acceptance boxes unchanged. Main owns
integrated/global checks and actual native acceptance. No behavioral tests,
builds, Docker, SSH, image, media, registry, service, cleanup or Git effects ran.

### 2026-12-07 00:03 UTC

CLI preparation now creates its private foreground context before native-settings
validation and immutable local-image admission. Settings resolve once. Early
failures retain the original bounded operation, class, errno, message, OS operands
and cause chain. Image, build, selected-image and target authority remain unknown
until observed; later guest/renderer arrays are not invented. Successful handover
keeps the initial preparation record on the same artifact owner and quota before
releasing that foreground handle to `NativeSession`.

The shared `native_artifacts.retain_emergency_failure` now owns the existing
independent private publication convention. Both session failure sites and CLI
preparation use it; the obsolete session-only method is removed. Original and
secondary publication failures survive without replacing the primary cause.
Public output contains safe operation/class/errno attribution and an actual
published context path, or explicitly reports unavailable publication without a
fictitious path. No original exception text or sensitive policy value is printed.

Ready97 and279 make integration CLI `--debug on` the default effective policy;
explicit `--debug off` wins. A selected-file `GOW_DEBUG` value does not override
that host option. The stale CLI caller assumption was migrated; strict ordinary
startup and `open_native_session` malformed-policy refusal remain unchanged.
Selected-file Docker argv and immutable-image refusal assertions remain intact.
The canonical collection request also admits `resolution-contract.json` only
for definitions that declare it;12 owns the associated frontend/saved proofs.

After the last source edit, configured Ruff ALL and format-check pass the four
owned Python files. Strict mypy passes nine explicit source/direct-consumer
files, including native preparation/artifacts/integration, results, retention,
recovery and their selected callers. Fifteen focused tests pass in4.61seconds:
all eight selected-settings callers, effective CLI default/on/off with retained
original ENOENT facts, final ENOSPC publication with independent retention or
truthful unavailability, the existing unsafe-history session failure and
read-only selector refusal. These are isolated process/private-filesystem proofs,
not installed-image or target acceptance.

Ticket05 remains **In progress**, with every acceptance checkbox unchanged.
Main owns documentation integration, independent review, global gates and actual
delivery/native acceptance. No Docker daemon, SSH, build, image, media, userdata,
registry, service, cleanup or Git operation ran.

### 2026-12-07 00:23 UTC

HostLifecycleTyping completed the seven-file host lifecycle typing tranche.
The original concrete argparse namespace classes and parser defaults remain
unchanged. Private protocols describe successfully parsed fields; the approved
casts occur only after parsing, through object because Basedpyright narrows
the concrete namespace even with an explicit object annotation. The unused
execution-context argument annotation is removed without changing parsing.

Read-only payload installers now accept Mapping, and parent/system observation
dictionaries have explicit owned value types. The existing implicit-cause test
initializes and narrows its captured failure while preserving all original
assertions. No scenario, failure message, debug precedence, context handover,
quota, deadline, capability, resource order or runtime API changed.

A bounded checker-only fixture established that import-local and first-line
targeted ignore comments do not suppress Basedpyright's module-level cycle
diagnostic. The parent's approved exact-module reportImportCycles setting is
therefore limited to the two reported owned modules, native_integration and
integration_system. Their comments identify the invocation-only runtime imports
and why initialization is safe. The fixture also proved that an unrelated return
type error still fails. Global configuration and other diagnostics are unchanged;
the temporary Python fixture files were removed.

After the last source edit, configured Ruff ALL and format-check passed all
seven owned files. Strict mypy passed thirteen explicit owned/direct-context
files. Scoped Basedpyright with the complete project configuration failed only
on four import-cycle diagnostics originating in the separately owned
integration_recovery module; it reported no owned-file error. Exact receipts
are under /tmp/g05-owned-typing.UEqhxSwW, with the cycle-syntax proof under
/tmp/g05-cycle-probe.mqFoiMh5.

Ticket05 remains **In progress**, acceptance boxes unchanged. The parent owns
the remaining recovery-cycle decision, integrated gates and operational
acceptance. No behavioral tests, builds, Docker, SSH, images, media, registry,
services, user-output cleanup or Git operations ran. No guest source changed.

### 2026-12-07 02:14 UTC

Local cutover and typing evidence remain valid for their stated scope. The intended v44 is not resident on Wolf after ticket04's failed bounded delivery; ticket03 also lacks the intended-image native smoke evidence. Those gaps block packaged and target acceptance here. No new acceptance box is checked; downstream tickets cannot substitute for these prerequisites.

### 2026-12-07 04:12 UTC

Ticket04's maintained cold upload now proves exact v44 residency and storage admission. This supersedes the absence observation above; it does not prove ticket03's debug smoke, the runner's packaged cases or beta activation. No acceptance box changed.

### 2026-12-10 02:35 UTC

Ticket03 is Done. The installed host command's `list all` exposed 105
unique declarations, 83 applicable to 43.1 and 105 applicable to v44.
Adding mixed groups and leaves kept the raw ordered ID list identical
on both releases. Four focused selector/system inventory checks passed.
Standalone 43.1 Wayland MrBoom refused; do not treat that as a check
of all inapplicability/refusal cases. `report --require duckstation/opengl`
admitted the actual rebuilt v44 report.

The local `system/packaged-runtime` adapter passed on 43.1
(`5eec85e2c2ef4353ac680d7f62ad51de`) and on v44
(`29d43e78b95144c5af40f244c1623e6f`), using the exact rebuilt images,
new owned local roots, no Wolf target and no media or session-device
settings. This verifies the maintained device-free entry point, not
the full system suite.

Legacy transport run `e2c7ab061e964d4f9d70e5052026add0` passed all
five receiver checks and owned cleanup, then failed all eight
transport phases before the root result was published. Its guest
report refused the owned init identity. The verifier still expected
the retired direct `transport_probe.py` startup command; it now
expects the exact ordinary startup plus maintained `transport/lifecycle`
dispatcher command and manifest version. PID, credentials, executable,
namespace and lifetime checks are unchanged.

The runner now compares the effective configured `GOW_DEBUG` against
the selected value before allowing input. The wrong-value fixture
mutates the inspected environment rather than a value overwritten by
create. The cleanup barrier asserts the status of all remaining exact
case IDs rather than the retired `regression_matrix` field. All seven
focused mismatch/barrier cases passed, including successful owned cleanup
after debug refusal and no later allocation after cleanup failure.
Ruff lint and format and mypy passed for the three affected files.

The corrected legacy development case `5c75758c8efc4fb4915652079ab67816`
passed the five receiver checks, the expected terminal fault on final
removal, evidence validation and case cleanup. The outer invocation
failed on development reservation retirement. Explicit `cleanup`
settled the reservation without resuming the test or promoting the
original report.

v44 run `c2495b77e754484e9e66a5e4d77ebaa1` passed all five receiver
checks, all eight transport phases including live final withdrawal,
owned cleanup and saved admission. It reused the exact resident image
and exercised the new host-side debug check. A rebuilt 43.1 packaged
session is the remaining transport check.

The ordinary legacy image `7ad4490d8e5b40949c5d5e72b66bb02b` passed
packaged transport (`74ac978b62d74b869eb4e06672a4d483`) and saved
admission. All five receiver checks passed, final withdrawal hit the
required legacy terminal fault, and cleanup passed. Only v44 is
expected to reach the normal `complete` phase.

The first real parent keyboard run
`27d4c22d14a34db481ca92ecc4390153` failed before input because the
consumer waits on a file while the host resource verifier required a
pipe. The gate now atomically publishes the existing marker after
Docker and kernel checks. Recovery also read full Docker inspection
records for unrelated containers, exceeding the existing byte limit.
It now reads only identity and mounts for discovery and rechecks full
identity only for containers using the retained root. The byte and
ownership limits are unchanged.

Two cleanup reports independently recorded the original image
reservation cleaned (`831ae933648c4549b987588487f48364`) and parent
root cleaned (`ea60d046695c43e79284d381d2467094`). Both overall
reconciliations remained incomplete; neither rewrote the source report
or resumed a test. The exact parent root was subsequently absent.
Ruff lint and format, mypy, and 28 focused resource-gate/recovery
checks passed after the parent fixes.

The corrected file gate reached actual packaged receiver startup, but
both the Wayland (`890c0aefa2024153932eef5682f732f0`) and X11
(`35135cab20744dc887f95ec3f4b4b8ca`) keyboard leaves exited zero before
publishing a receiver observation. The fixture now keeps failed
consumer streams and resource receipts after both actors are confirmed
absent. Those streams confirm startup and resource admission, not
why the receiver exited: the shared LabWC session redirects primary
output to a separate `labwc.log` that did not survive teardown.
Explicit recovery cleaned both original roots and reservations.
Parent behavior acceptance remains unchecked.

The bounded LabWC log in development run `d4d83f8c34da4237b579d82328a52bd2`
showed the primary Python child exited 1 with `ModuleNotFoundError:
No module named 'batocera_gow'`. LabWC itself exited 0. The parent
dispatcher invoked `python3 -m` outside the installed runtime tree.
It now invokes `parent_input_probe.py` by absolute installed path,
following the existing emulator probe launcher. Normal startup and
the original child arguments are unchanged.

Both real parent keyboard leaves passed behavior, diagnostics and
case cleanup in development run `a23eea7253a94c98b902e34c784e1fe8`.
The outer development reservation retirement timed out. Separate
recovery settled the reservation without promoting the failed original.
This supplies development proof only. The rebuilt packaged pair
remains required.

The ordinary v44 build `1a06cb66ae3f4b8591d46269c0eebe58`
passed both parent keyboard leaves on Wolf in packaged run
`6080daec1b9b4e75be6cd38f3def2dc4`. Each leaf passed behavior,
diagnostics and owned cleanup. The saved-report command admitted both.
The installed launcher also ran from `/` in the read-only local image
with no network; the image had neither importable pytest nor a compiler
on PATH. Eleven focused dispatcher and compositor-exit tests passed;
Ruff lint and format passed for the changed launcher and runtime files.
This closes the premature receiver exit, not the full runner matrix.

### 2026-12-10 — remaining parent cases and call boundaries

Read-only `list` returned the same 14 selected frontend display,
parent-input and Wayland MrBoom rows on each release: all applicable on
44, none on 43.1, with no native effects. The CLI regression confirms
nonzero exit before preparation for an explicit inapplicable release;
the refusal now names the applicability problem.

Packaged v44 run `b290bb7db5304bb3a9217fe55fb0ad80` under
`output/tmp/ticket05-parent-remaining-ACIrNwVb` passed both backends
for button/scroll, absolute and relative coordinates, held-key neutrality,
and locked motion followed by an absolute return. Each passed behavior,
diagnostics and cleanup. The combined Wayland leaf failed during receiver
admission and the combined X11 leaf stayed not-run. The original consumer
stderr shows the nested receiver could not import `batocera_gow` when
invoked with `python -m`. Both launch levels now use the installed
`parent_input_probe.py` path. Explicit cleanup completed on the failed
run without resuming or promoting acceptance.

The local late-allocation test exposed adoption of a resource identity at
the call deadline. The coordinator now checks the deadline before adopting
identities, and still adopts timely identities before fallible local
publication. The late response leaves unknown ownership and stops subsequent
leaves. The original publication-collision control still tears down acquired
resources. Ruff lint/format and 26 focused command and coordinator tests passed.

Development run `642ec434489c4bf4a12b4e8ed2154c2b` reached the combined
Wayland test's held-source substep: the preceding parent input, stock menu,
and natural emulator exit assertions passed. The held-source receiver
still invoked `python -m` and exited before readiness. It now shares the
fixed installed-path launcher. Explicit cleanup completed without resuming
the failed run.

Development run `ce95ee9f122f48d883b92fea90455d6a` passed the complete
Wayland pytest body (including held-source owner loss), but the host
correctly rejected raw adapter receipts under `.resolution-receipts` and
did not admit the overall leaf. The resolution collector now writes the
same receipts under `resolution-receipts`; no retention rule was relaxed.
The focused resolution and caller checks passed (34 tests); Ruff format
passed. Ruff lint reported the existing en dash in the legacy refresh
error string. Reconciliation of the original failed run released its
development reservation before the next pair.

Development run `fd9ece6ac5fb42c1817dcea1ef7e5e42` passed behavior,
diagnostics and owned case cleanup for both combined gamepad leaves.
The report admitted the raw receipts at the corrected path. The overall
development invocation failed because its outer snapshot retirement hit
the control deadline. Explicit cleanup settled the original snapshot;
the rebuilt packaged run was then started for both leaves.

`list all` exposed the exact 105 spec-derived leaf IDs, with no duplicates
or native effects: 83 applicable on 43.1 and 105 on 44. This admission
check does not run fresh `all` or prove the compound recipe substeps.

The rebuilt v44 build `57b83eaeab4e4ec4a84f7b78697624e0` passed both
combined leaves on Wolf in packaged run `0b89997251fa42c09fb019b49f855c05`
under `output/tmp/ticket05-parent-combined-packaged-K5oaBwlq/run`.
Behavior, diagnostics, case cleanup and run cleanup all passed. The
read-only saved report admitted the same outcome. The installed launcher
ran from `/` with a read-only filesystem and no network, pytest or compiler
on PATH. Six focused parent-driver failure and retention controls passed.
This closes the missing packaged parent-input leaves, not the five
receiver assertions or the fresh `all` gate.

### 2026-12-11 04:29 UTC

Read-only `report --require transport/lifecycle` accepted the saved 43.1
and current v44 packaged runs, with complete cleanup. Each contains all
five passing embedded receiver assertions. They do not supply standalone
`receivers/*` results. The one retained v44 standalone pass was on an
earlier build.

The v44 packaged `run receivers` attempt failed before any case or remote
allocation. The first SSH exchange reported `No route to host` and the local
neighbor entry for the configured Wolf address was `FAILED`. No image
transfer, Wolf restart or deployment ran. Resume when the approved target is
reachable; do not substitute the transport result or try the same unreachable
target again with a different release.

Ten focused local controls passed for source-log containment, writer closure,
quota and path refusal, and original failure evidence. This proves those
local boundaries only. No runtime source changed, and no remaining acceptance
box or final gate was credited.

### 2026-12-11 05:56 UTC

Wolf SSH was reachable. Packaged v44 run `018f98e58c9a4c688f9e807c4d7a06b7`
reused the exact image and was interrupted in the first receiver case.
The preserved PulseAudio snapshot still named the owned sink and monitor
but no longer listed their module. The remaining four leaves stayed
not-run. Case cleanup passed, and explicit cleanup completed the original
run reconciliation without resuming it or changing its failed verdict.

Packaged 43.1 run `17a489e5c2964e93938a32fa9c0e0049` reused its exact
image and passed all five standalone receiver leaves, including
diagnostics and cleanup. `report --require receivers` accepted the
saved result. Neither run uploaded an image or restarted Wolf.
The v44 receiver group and fresh `all` remain unverified.

### 2026-12-11 06:31 UTC

A local snapshot regression reproduced the module-first withdrawal and
failed before the fix. The host helper now takes one bounded fresh read
for the exact stale default pair only when the later module list shows the
idle fallback and no configured app route remains. The original read stays
private; a foreign route, malformed or duplicate pair, or still-present
owned lobby cannot pass. Ruff lint and format, 112 focused audio/snapshot
checks and ten saved-audio checks passed.

Packaged v44 run `49c404b4373142e58b65e19275e55642` passed all five
standalone receiver cases, including diagnostics and cleanup, and the
read-only saved report accepted them. The new module-first branch was
exercised locally; it was not observed in the passing Wolf run. The
host-only fix used the existing image, with no rebuild, upload or restart.
Fresh `all` and final acceptance remain open.

### 2026-12-11 06:50 UTC

Packaged v44 run `be8cd33b3f944926a4267f3146ae8967` failed
`mrboom/x11/refusal/launcher-error` with debug off. Stock v44 selected
the normal MrBoom core after rejecting the requested core as missing.
The probe reported a discovery timeout, not a stock launcher refusal.
The host also observed a split audio snapshot during withdrawal;
the healthy reobservation still showed the owned lobby and was not
admitted. Owned cleanup passed. The original verdict is unchanged.

An independent v44 run `6e8d3dc7d13742b18551322702520962` passed
`mrboom/x11/refusal/wrong-window` with debug off. It recorded the
declared active-window fault and readiness refusal, diagnostics and cleanup.
Read-only `report --require mrboom/x11/refusal/wrong-window` accepted it.
Both runs reused the resident image without transfer or restart.

108 local command, recovery and artifact-failure checks passed, plus two
focused checks for interruption and late ownership. Broader saved-report
and coordinator selections hit their test-command limits and are not
passing evidence. Fresh `all` and the final gate were not run. Next,
resolve the invalid-launch contract before changing code or repeating
the rejected injection.

### 2026-12-11 07:05 UTC

The revised specification is Ready. In isolated installed containers,
the original stock launcher rejected the unknown `-emulator`: exit 250
on 43.1 and exit 203 on v44. See the [lookup and direct launcher
findings](../research/runtime-proof-contracts.md#missing-libretro-core-does-not-force-a-stock-launcher-refusal).
The worker owns implementation and focused process/report checks.
The direct launcher checks do not satisfy packaged Wolf acceptance.

### 2026-12-11 07:19 UTC

Implemented the revised launcher refusal in the guest probe and the live and
saved readers. The original launcher must return the release-specific lookup
failure with complete private output before cleanup. A genuinely absent
`gameStop` receipt is allowed only for this pre-game refusal; other receipt
errors remain failures. The affected evidence contract version changed.

The final worker run passed 38 focused launcher, receipt, selector and
manifest checks across `test_runtime_evidence_recovery.py`,
`test_native_stock_lifecycle.py`, `test_mrboom_host.py` and
`test_integration_command.py`. Ruff check, Ruff format check and mypy
passed on the ten changed Python files. These checks do not establish
packaged acceptance. The maintained v44 build started for the next targeted
proof. Wolf's Docker root, service root and `/tmp` showed 225 GiB free on
their shared filesystem; effective-writer admission remains the runner's job.

### 2026-12-11 07:26 UTC

The ordinary v44 build `58775a653e644a1f804d36fb0229baa6` reused the verified
stock base and loaded locally. Two preparation attempts refused before
transfer: the selected settings pointed at an older runtime evidence tree,
then enforced a one-byte cap used to prevent cold uploads. The running
invocation explicitly pairs the new runtime/build/stock evidence and uses
the documented transfer limit. Neither refusal called for a rebuild or an
increase to the transfer ceiling.

The updated saved reader still accepted the prior packaged v44 `wrong-window`
refusal and all five prior v44 receiver cases on their original image.
These are report-reader regression checks, not proof of the new image.

### 2026-12-11 07:35 UTC

Packaged v44 run `3a95e667276b4a44b664873febcab94b` passed with debug off.
The retained launcher exited 203 before emulator readiness, its original
output reached EOF, owned cleanup passed, and `report --require
mrboom/x11/refusal/launcher-error` accepted it.

Packaged 43.1 run `a594295eb1a64645ad18812ff403cb3a` delivered successfully
and cleaned up, but failed evidence admission. The original launcher had
already returned 250 and its complete output contained the exact stock
lookup exception. Legacy configgen appended its debug exit line, which
the strict matcher did not yet admit. The matcher now accepts that exact
optional footer and still rejects unrelated trailing text. The original
bytes match after the fix; the original case remains failed because it
never published the pre-cleanup exit receipt.

Ruff lint/format, mypy and 17 focused launcher and report checks passed.
The v44 saved result still passed on the changed host reader. A corrected
ordinary 43.1 build and the single packaged refusal case are in progress.

### 2026-12-11 07:42 UTC

Corrected 43.1 build `ddbc8aa73fea4af49ab5a42f5a355873` passed the same
packaged case with debug off in run `d736e44b72da4d8587d189a3148e6c6a`.
The original launcher exited 250 with complete output before emulator
readiness; diagnostics, owned cleanup and read-only saved admission passed.
No Wolf restart, persistent configuration change or publication ran.

`list all` still exposed 105 unique declarations, with 83 applicable on
43.1 and 105 on v44. The launcher-error case counts are five and six
respectively. This was read-only enumeration, not fresh `run all`.
Keep ticket 05 in progress for the remaining acceptance and final gate.

### 2026-12-11 08:00 UTC

Ordinary images now carry a compact version label derived from their staged
integration declarations. The native runner and fresh qualifier bind the
selected applicable case revisions to the exact image config before
allocation. The installed full declaration remains a separate check.
Image-only delivery and coherent development do not depend on the baked
case revisions.

The previous unlabeled v44 image refused at `admit-local-image` in a live
local invocation, with no namespace created. New v44 build
`ac904122ee91466e8d117a50a7443ce9` and 43.1 build
`c5617e72b4db468cbf6d976127be5912` each passed local packaged
`system/packaged-runtime` with complete diagnostics and cleanup. The
43.1 saved report accepted that leaf alone. With `--require all`, it
returned incomplete: one passed, 82 not run and 22 inapplicable. This was
read-only admission, not fresh `all`.

Ruff lint and format, mypy, and 25 focused producer/consumer checks passed
after the final code edits. No Wolf transfer or service restart was needed
for this gate. The remaining runner and whole-spec acceptance are open.

### 2026-12-11 08:07 UTC

Packaged v44 run `a753a5f22e504dd99dc430006cd10171` passed the
userdata and configuration refusal leaves on the manifest-labeled image.
Both cases passed behavior, diagnostics, cleanup and read-only saved
admission. No Wolf target or media mounts were used. A separate batch of
debug and diagnostic fixtures timed out and is not passing evidence.

The all-files hooks identified a receipt-reader type annotation gap and a
complexity warning in the qualification fixture. Fixed both and passed 15
focused consumer checks. The next all-files run passed Ruff, mypy,
Basedpyright, Prettier and the Nix hooks. Detect-secrets refreshed only
baseline line numbers and its timestamp. A stable rerun remains required.

The subsequent rerun passed all hooks other than detect-secrets, which refused
the unstaged baseline. No new secret was reported or allowlisted. The
baseline change contains three line-number updates and the refresh time.
Four additional bounded cases passed for missing reached evidence, private
stderr, interruption cleanup and unknown ownership after late allocation.
The broader debug selection timed out; fresh `all` and later-ticket
acceptance remain open.

### 2026-12-11 16:48 UTC

After the operator staged the refreshed baseline, `pre-commit run
--all-files` passed every hook, including detect-secrets, without reporting
file changes. The focused Wolf run for the manifest-labeled v44 build
started with frontend display and the stock launcher refusal. This does
not execute the full case inventory.

### 2026-12-11 16:58 UTC

The real foreground command refused a deliberately insufficient invocation
limit before creating the authorized local test namespace. The private
record retained the exact preparation, cases and settlement budget refusal.

Packaged Wolf run `b6bb0b6612344d1ab80f620ed1dc047c` on manifest-labeled v44
passed frontend display and stock launcher refusal behavior, diagnostics
and cleanup with debug on by default. Its overall result and exit were
`visual review pending` and 1. All four frontend images were inspected:
initial and returned EmulationStation, and RetroArch No Core on both
Wayland and X11. The review command rejected the four judgments because
the declaration required only the startup PNG. The original remains
pending; a one-image review would not meet the specification.

The display case now requires the three later captures at the rendered
stage and has a new case contract revision. The reducer derives the
visual acceptance field from the selected case rather than the legacy
name. Ruff lint and format, mypy and three focused tests passed. The
revised v44 build and focused packaged display run are in progress.

### 2026-12-11 17:05 UTC

The revised v44 build `6008e32aea2b4c7c8b452723bf83020f` passed frontend
display behavior, diagnostics and cleanup on Wolf in run
`7509c4e9eacd411592387670d4345917`. The original exited 1 as
`visual review pending`. All four new captures were inspected. The
maintained review operation recorded the observations in a derived report,
which `report --require frontend/display` accepted. The original remained
pending and unchanged.

The CLI initially refused the judgment input because its parent was the
shared temporary directory. The private-file requirement now explicitly
mentions its owner-only parent in the testing guide. The revised display
contract invalidates old display review evidence; it does not extend to
the full frontend keyboard path. Fresh `all` remains open.

`pre-commit run --all-files` passed all nine hooks after the display changes.

### 2026-12-11 17:12 UTC

The resident v44 `frontend/full` run `32efb2dd1ec74573898bde8efeecaac1`
passed behavior, diagnostics and cleanup before visual review. Its
declaration had the same startup-only review gap as the display case.
Capture requirements now follow the stock release and case scope: seven
for v44 full, four for v44 display and one for legacy full. The live
reducer, saved reader and review operation consume the same declaration.
The full frontend revision changed. Eleven focused checks plus Ruff
lint and format and mypy passed. The rebuilt v44 full case is in progress.

### 2026-12-11 17:18 UTC

Revised v44 build `5da19e92470c46168679e7ffd799d84c` passed full frontend
behavior, diagnostics and cleanup on Wolf in run
`7e512629cbcb4b0095eb5dd1a0c213c2`. The seven captures show the initial
carousel, the unchanged carousel just before the keyboard challenge,
the opened Main Menu in both after frames, both RetroArch No Core
menus, and the returned EmulationStation Main Menu. The `review` CLI
accepted all seven judgments and `report --require frontend/full`
accepted its derived report. The original remained pending and unchanged.
This establishes the v44 full case only, not either complete inventory.

### 2026-12-11 17:24 UTC

On the same resident v44 build, packaged `xenia/canary` run
`bb31beb8b57d4812a814419d6b2b2f24` passed fresh/cold behavior, diagnostics
and cleanup and retained the first-use operation and private helper output.
All four before/after images showed the guest title changing from
`Press START` to the Sign In dialog. The CLI recorded independent review
and the saved reader admitted the case on its own.

Composition of the reviewed frontend and Canary cases refused. The image,
build, selection and target were identical, but the original contexts
had different image byte envelopes and Canary required three extra stock
inventory entries. The current comparison requires the complete
configuration to match except selectors and local namespace. Keep both
originals unchanged; assess relevant shared inputs versus proved per-case
inputs under [ticket 16](16-saved-case-review.md) when eligible. The
individual passes are not a passing aggregate.

### 2026-12-11 17:33 UTC

New legacy build `0e5a438ff8484e4da5f86f72082d6ac7` passed packaged
`frontend/full` behavior, diagnostics and cleanup on Wolf in run
`ec38444bf04f4c17aa08d6be430f7acf`. The sole required capture shows the
EmulationStation system carousel and control legend. The review CLI
recorded that judgment and the saved report accepted the case without
changing the pending original. No v44-only screenshots were required.

The v44 reviewed frontend result alone still returns incomplete for
`report --require all`: one passed, 104 not run. Fresh `run all` and
remaining runner acceptance are not established by these focused runs.

### 2026-12-11 21:37 UTC

Started fresh packaged `run all` on the resident v44 build, with no
development mounts and no cold-upload grant in the invocation. Four
independent local controls also passed for the actual host child context,
early original errors, unfinished private child output and rejection of
an uncontained source-log directory. These local results do not establish
the Wolf matrix or its review.

### 2026-12-11 21:47 UTC

The fresh v44 run recorded five passed receiver leaves and a passed
transport lifecycle. The two frontend leaves passed automation and are
pending visual review. Their captures were inspected and judgments
prepared for publication after the original run settles. The foreground
runner reached the system group. No aggregate verdict is available yet.

### 2026-12-11 21:58 UTC

The v44 run found two system failures and continued after owned cleanup.
For `system/windows-sdl/virtual`, the original SDL child exited zero and
completed stdout; stderr was still draining at the one-second checkpoint.
It reached EOF during settlement. The separate empty-device control
completed both streams before its checkpoint and passed. For
`system/winebus/refusal/live-service`, the `disabled-service` registry
query completed both streams. The following registry write exited zero,
but stderr was still open at the checkpoint and later settlement sample.
These are original `system-operations.json` observations, not a guessed
emulator failure. The records do not identify the writer.

Keep the terminal evidence requirement. For the later
[system setup work](09-system-startup-state.md), the next discriminating
experiment is to identify which owned process still holds the original
stderr pipe at the failed checkpoint. Distinguish that process from the
exited launcher and the reader before changing Wine service startup or
process settlement. Do not enlarge the deadline or reuse cleanup EOF as
original completion proof. No source or target configuration changed
while the v44 matrix continued.

### 2026-12-11 22:12 UTC

All twelve v44 parent-input reports passed. The positive NES case and
its refusal controls completed with owned cleanup. The positive SNES
case reached rendered content and transport readiness but refused at
`emulator-startup`: `Native input permission unavailable`. Cleanup
passed and the next cases ran. The recorded remote lease renewals
settled with zero exit and a 43-byte response, the size of a confirmed
renewal, not Docker withdrawal. That is transport evidence, not proof
the guest read a valid lease. The guest guard wraps lease expiry and
file, parsing, or ownership errors; the retained result drops the inner
cause. The next focused run must distinguish these before changing the
guard or its timing.

The frontend judgment files are prepared. Publication correctly
refused because the running aggregate still owns the evidence lock;
retry only after it releases ownership.

The read-only `list all` command returned 105 declared leaves for both
profiles: 105 applicable on v44 and 83 on v43.1. The local Pulse health
file passed all 86 tests. The five targeted caller and remote-operation
test selectors passed all 25 cases, including route withdrawal, idle
fallback, and cleanup deadline behavior. An initial combined invocation
was cut short by its outer 25-second deadline; the complete results
came from separate runs. At the v44 checkpoint, all 22 available
case-level Pulse health snapshots were healthy. This is not a
whole-matrix Pulse verdict.

### 2026-12-11 22:35 UTC

The v44 `run all` exited 1: 45 passed, three failed, two await visual
review, one interrupted, and 54 not run. The three local case
failures continued after safe cleanup. On the Mega Drive wrong-window
control the health check interrupted the aggregate. The original Pulse
query named that exact owned lobby's default, but the later endpoint
and module queries already showed only the valid idle fallback.
`pulse-transition-*.json` proves reobservation found healthy idle
audio, unchanged Wolf identity, and no running owned container.
Admission still refused because the same owned lobby remained listed.
Later owned cleanup passed. This is an ordering gap in the
[Pulse withdrawal handling](15-pulse-preservation.md), not evidence that
Wolf stopped or that the shared health guard should be disabled.

The next Pulse check should exercise that exact ordering: healthy
fallback returns before lobby withdrawal. Keep owned lobby absence
mandatory for cleanup and preserve the original split read. Compare
the active scenario observation and final cleanup predicates before
changing how the bounded observation handles the transition. Include a
control where the lobby lingers and one where an unrelated route is
missing.

After the aggregate released its lock, `review` still refused both
frontend origins: their parent aggregate lacks the complete cleanup
and shared-health context required by the saved validator. The cases'
own cleanup passed. Preserve the evidence and the recorded image
judgments without bypassing the validator; the earlier valid standalone
review remains independent evidence. The v43.1 aggregate was started
against the already-resident candidate; review its real result before
deciding which additional proof can be reused.

The SNES timing records identify a concrete scheduling defect: the
penultimate confirmed renewal returned at host monotonic `63640.686`,
and the final renewal's local transport supervisor did not start until
`63650.928`. That is more than the configured ten-second lease window
even before SSH transport. The serial discovery and collection path can
leave a grant gap without any renewal call reporting an error. This
does not timestamp the guest's failed read. Retain the typed inner cause
and verify a delayed collection cannot starve renewal; keep expiry,
explicit revocation, and safe cleanup behavior unchanged.

The v43.1 aggregate also exited 1 on the resident build. Run
`af8cd2ec862e4b10b1e5c7dcc0e1c60e` recorded four passes, one visual
review pending, one interruption, 77 not run and 22 inapplicable.
`receivers/stock_command_once_per_stock_release` hit the same gate as
v44. Its original sink and source were still listed, but the later
module query had already lost their module. A complete reobservation
found healthy idle audio and the owned container stopped; the lobby
was still listed. Its outer cleanup succeeded. Retain both originals.

Ticket 15 passed the v44 Mega Drive and v43.1 receiver cases on the
same resident builds with the fixed host observation. Both `report
--require` checks admitted their individual original runs. The earlier
aggregate reports remain incomplete. Ticket 05 resumes at the
independent SNES renewal scheduling defect; do not repeat either whole
matrix until that boundary has a focused disposition.

### 2026-12-11 22:47 UTC

The guest source now distinguishes a lease that reached its expiry from a
missing file or invalid contents. `runtime/native_diagnostics.py` classifies
the explicit lease cause; `runtime/diagnostics/emulator_probe.py` puts it
under `original_failure.causes` in `emulator-probe.json`. The original
operation and outer `InterruptedError` remain. The added cause has a fixed
message, a code, a bounded class name and OS errno where available. It
does not copy the path, exception text, or lease contents. Invalid
lifetimes still refuse; valid expiry, missing file after revocation and
release during cleanup do not gain input authority.

Focused checks for the coordinator in `test_native_reader_contracts.py`:
`test_emulator_startup_retains_private_safe_input_lease_cause`,
`test_permission_is_reread_after_renewal_expiry_and_revocation`,
`test_malformed_expiry_cannot_authorize_input_despite_trusted_owner` and
`test_unsafe_or_malformed_lease_is_preserved_and_refused`. The new check
enters the SNES input gate through `execute_probe` using real temporary
files. It reads the published failure report for expired, absent,
malformed expiry, unsafe mode and malformed JSON cases. No checks, build
or target run were performed in this tranche. The original failed
guest read remains unclassified.

No host code changed. `Coordinator._observe_case` waits for discovery
and full evidence collection before every renewal. Discovery checks
resource collisions and service health; collection admits a final
report or the legacy receiver's terminal-withdrawal evidence before
renewal. Either delivered call can consume the 15-second call budget,
including a synchronous exchange that waits for both EOFs and original
child exit. The exchange has separate bounded settlement; shortening
its timeout is a control failure, not an observation yield. A renewal
moved before collection would still leave a gap during a single legal
long collection and would miss terminal evidence that collection sees
today. `Operations.update_lease` checks exact Docker and control
ownership and revokes on confirmed Docker removal. It does not check
the final report or reject a stopped but still listed Docker object.
Its atomic rename is not serialized with the separate revoke unlink.
Putting the current renewal on a timer would permit a late grant after
revocation and would race the coordinator's shared call bookkeeping.

Two options to review before changing host code:

1. Prioritize a small owned scenario-status read for final-report and
   legacy terminal gates; split or defer bulk immutable artifact
   transfer so it does not block that control loop. Keep required
   live observations and the original overall collection deadlines.
   Only renew after timely discovery and nonterminal status. If a
   required control observation itself stalls, let the lease expire
   rather than grant against stale or incomplete evidence.
2. Use a bounded foreground control exchange with independently
   drained read-only collection. Keep renewal and revocation under
   one target-side writer, with irreversible completion/revocation
   for the case and rejection of late writes. Keep the existing
   ownership, health and terminal checks, and refuse renewal on loss
   of the original controlling connection or deadline. Settle the
   writer before teardown; do not reconnect or resume.

The retained SNES report for v44 run `bf00973888b8420eadd22ce8ff286a8e`
locates the delay. After the penultimate renewal returned, the host
spent 0.500 seconds polling, 2.529 in `snapshot`, 0.333 between
`snapshot` and `collect`, 3.673 in the `collect` call, and 2.724 after
that call returned before entering the next lease call. The last
transport supervisor started another 0.483 seconds later, making the
recorded host interval 10.242 seconds. The 2.724-second interval
includes work outside the collection transport call; the report does
not separately time each retention or decode step. This is host-side
scheduling evidence, not a measurement of the guest's read or expiry.

Prefer option 1 for review because both collection and its local
follow-through contributed to the delay. The public Coordinator
clock/transport regression should hold one bulk collection past ten
seconds while control remains timely. Check that
the grant does not lapse, no grant exceeds ten seconds or the
scenario budget, and completion, cancellation and revocation cannot
leave a writer that publishes a later grant. Keep
`test_completed_owned_child_during_lease_collects_final_report_without_input`
and `test_completed_lease_never_hides_missing_proof_or_docker_errors`
as existing controls.

Coordinator verification: all 46 tests in `test_native_reader_contracts.py`
passed. Focused Ruff lint and format and mypy passed the three changed
files. This verifies typed failure evidence only, not live grant timing.
The host tranche will first use the existing synchronous owner and
checked transport; do not introduce a background lease writer.

### 2026-12-11 22:55 UTC

The host no longer transfers bulk evidence on live emulator polls.
Discovery still runs before each renewal and checks ownership and shared
health. The same pinned lease request now checks the exact Docker actor
and the fixed final-report name for applicable emulator session recipes.
A stopped or exactly withdrawn actor, or a final-name entry in the
original evidence directory, revokes the old lease and returns
`confirmed: false, completed: true`. The partial name does not stop a
live grant. The report check uses metadata only: an unsafe or broken final
publication stops grants but cannot pass collection and validation.

The Coordinator still collects the original artifacts and independent
proof before report reduction and owned teardown. Frontend and receiver
live evidence, the separate DuckStation provider observer, other adapters
and all deadlines are unchanged. This removes the measured bulk transfer
from the scheduling path; it does not guarantee renewal if synchronous
discovery or control itself stalls, or synchronize Docker exit or guest
publication with the lease-file rename.

Focused checks for the coordinator, unrun in this tranche:

```sh
.venv/bin/python -m pytest -q tests/integration/local/test_remote_operation_contracts.py \
  -k 'native_lease_and_revocation_use_only_pinned_control or emulator_lease_withholds_renewal'
.venv/bin/python -m pytest -q tests/integration/local/test_native_integration.py \
  -k 'live_emulator_renews_before_large_immutable_evidence_transfer or nes_smoke_keeps_native_evidence or complete_failure_captures_survive or unsafe_capture_is_not_read or operator_interruption_revokes'
.venv/bin/python -m pytest -q tests/integration/local/test_native_integration.py \
  -k 'completed_owned_child_during_lease or (completed_lease_never_hides and (lease-bad-report or query-failed))'
```

The clock fixture charges 10.25 seconds for a legal bulk exchange and
checks that a second ten-second grant covers the emulator before
completion, with the original 512 KiB receipt still retained. The remote
operation checks the real lease and publication files with Docker state
supplied at its command boundary. No local checks, builds or target
effects were run here. After focused checks, repeat only the isolated
SNES case on the authorized compatible resident v44 image and examine the
grant intervals and original report before considering a new matrix.

### 2026-12-11: SNES control verification

All 20 focused Coordinator and remote-operation tests passed; Ruff lint
and formatting passed the four host files, and all nine all-files hooks
passed after the host and guest changes. The v44 development case passed
behavior, diagnostics and case cleanup. It used 25 lease control calls,
with a maximum 3.673-second start gap and a conservative 4.951-second
bound between successive receipt windows. The first bulk collection
in the scenario occurred only after the terminal check.

Development invocation `5d1c676d09bd459b898e0bf5d0b9c5f8` still exited 1:
outer `image_development_retire` reached its operation deadline during a
`/proc` reference scan. The explicit `cleanup --from-run` returned
`completed` with `acceptance_complete: false` and
`test_execution_resumed: false`. Neither the passed case nor recovery
turns that development invocation into a pass. This result supplies
focused behavior, not [ticket 06's](06-development-snapshots.md) whole
SSH settlement proof.

Resume on the ordinary v44 build with the changed guest source and
the fixed host. Build once from existing compatible support and run
only `snes/snes9x` first; no restart, retries, or manual deletion.

### 2026-12-11: Packaged SNES control

The ordinary v44 worktree build `7bedb11f89524f8fb29aad3734605681`
passed stock inventory verification. An initial invocation refused before
allocation because its output directory contained build logs. A separate
empty private output directory admitted the built image and the packaged
`snes/snes9x` case. Run `42343e53f7384800aaf38fb0fba1d293` exited zero:
behavior, diagnostics, case and outer cleanup passed. `report --require
snes/snes9x` independently admitted that original. No development
overlay was used. The previous interrupted originals remain unchanged.

The same resident build is now exercising the two earlier system EOF
failures and the empty-device control, DuckStation OpenGL, and a SNES
refusal. Inspect original per-command evidence on settlement rather than
retrying the full matrix first.

The five-case packaged run `f814fdd05b674c4ebc614803190616a1`
settled with four passes and one independent failure. SNES wrong-window,
DuckStation OpenGL, and both Windows SDL controls passed with cleanup.
Winebus live-service failed at `wrong-root-service` this time:
the registry query and write both exited zero, both stdout readers
finished, and the registry write's original stderr was still open.
Cleanup passed and the independent cases continued. The move from
`disabled-service` to `wrong-root-service` does not support a defect
specific to the mutated registry key. The next Wine investigation
must identify the retained writer before changing the deadline or
treating the payload as settled.

Started a fresh v44 `run all` against the same resident build to
exercise the repaired shared runner. An independent Wine failure
does not invalidate otherwise healthy execution and must stay failed.
Retain not-run rows if a shared safety gate interrupts the run.

Eight targeted Coordinator controls passed for stopped/running foreign
home references, unhealthy service, late contention and discovery loss,
unknown absence after failed stop, and operator interruption. They
preserved not-run rows and did not allocate another case. The first
v44 aggregate continued after the SNES diagnostic failure and completed
case cleanup, then preserved 54 not-run rows at shared health loss. The
five-case packaged run continued after the isolated Wine behavioral
failure with cleanup. Together these cover the continuation and stop
branches; they do not qualify either whole matrix.

Seven both-release Coordinator controls passed for effective debug
selection, missing required reports, and bad isolation. Changing debug
did not change effects or deadlines, and the create request carried
exactly the selected value. This joins the earlier on-default and
explicit-off packaged cases; a ready banner is not missing-evidence
acceptance.

Fresh aggregate `71c7004041ce4944b72d488f72003c2c` produced both
frontend reports. Visual inspection of the eleven original PNGs
confirmed the full frontend captures. The display-only Wayland frame
shows the RetroArch Main Menu heading and `No Core` footer, but its
navigation pane and highlighted row have no labels. The corresponding
X11 capture and both full-path captures have populated entries. Do
not approve the display-only case on the empty frame. Both Wayland
logs include the normal GL and playlist markers; the current
`native_frontend._wait_menu` predicate checks only GL context, vendor
and active window, not menu population. The next focused investigation
should distinguish the first presented surface from a populated
menu before changing the capture boundary. Preserve the original
deadline, captured bytes, and pending disposition.

[RetroArch 1.22.2's Ozone source](https://github.com/libretro/RetroArch/blob/v1.22.2/menu/drivers/ozone.c)
draws the current list with its own animated alpha; its rendering
code does not tie list visibility to window activation. This is a
plausible reason the header/footer are visible without menu entries,
not a measurement of stock's animation state in the failed capture.
In particular, `ozone_populate_entries` suppresses list-open animation
when the first-frame flag is set. The upstream source does not prove
that this specific frame came from that animation.
The two retained logs do not provide a distinct content-ready marker.
Use an owned bounded capture observation to distinguish the frames;
do not treat a renderer line or a fixed delay as content evidence.

An offline comparison of the four retained No Core frames also rejected
a single brightness threshold as a cross-backend readiness check. At
180 luminance the two visibly populated X11 sidebars both counted zero,
just like the blank Wayland frame; lower thresholds separate these
samples but carry no semantic guarantee. The active producer, viewport,
theme and animation affect the image. Do not add a pixel constant to
the acceptance contract from these four samples.

The aggregate recorded the same incomplete-stderr boundary in virtual
Windows SDL and the Winebus `wrong-service-image` substep. The latter
followed two completed original children in that substep. The final
child in each failure exited zero and reached EOF on stderr only during
settlement. This confirms the issue survives on the rebuilt image
and is intermittent for SDL. All twelve parent-input reports passed
and the aggregate continued into the NES cases. Use the bounded
observation described in [system research](../research/system-check-contracts.md#installed-command-eof-follow-up-2026-12-11).

### 2026-12-12 01:43 UTC

The second v44 matrix exited 2 without an aggregate verdict after
retaining 93 case reports: 58 passed, 32 failed and three awaited
review. These counts are from available case artifacts, not a terminal
inventory. The last private operation records settled reservation
removal, but the parent context is still nonterminal. The retained
reports themselves demonstrate an aggregate publication capacity defect:
serializing the case rows and embedded copies of the reports exceeds
the accepted per-artifact bound even without the other aggregate fields.
No emergency failure record for this invocation was found. Fix
publication before repeating a native matrix; do not promote the
original case rows or raise the quota.

The operation journal matches all 105 applicable manifest IDs exactly,
with no duplicates or missing operations. The separate twelve
parent-input reports passed. All 93 other retained reports mark case
cleanup complete. Explicit cleanup under the original Wolf grant wrote
a private reconciliation report with `status: completed` and no
publication failures. The outer shell command hit its 180-second
deadline, so there is no successful command exit to claim. The
reconciliation report records no resumed execution or acceptance;
the original aggregate remains unpublished.

The largest common case-failure group was independent stock `gameStop`
evidence: 13 cases reported the receipt absent and four refused its
shape. Six MrBoom cases passed behavior but failed diagnostic admission
with `Expected an array`. Reproduce one of each at its real acceptance
boundary after the compact aggregate has focused proof. Do not rerun a
whole matrix to reproduce these already retained failures.

### 2026-12-12 01:51 UTC

The source now writes a versioned session index in manifest order. It
contains outcomes and pinned paths, not complete case rows or coordinator
reports. Each parent-input case has its own canonical row file next to
the pinned raw parent report. The report, review, replay and qualification
readers use the original evidence. Existing case artifacts and the
unpublished v44 matrix remain unchanged. Cleanup runs before aggregate
publication, and a secondary publication refusal does not replace the
primary error.

The local publication regression loads a real coordinator row with
bounded stream samples that make the old representation exceed 16 MiB.
It exercises final publication under the unchanged quota and reopens the
original through the saved reader and composition. The review regression
checks a derived index and refusals for an escaped path and an edit with
the original size and modification time restored. These checks are
written, not run. Coordinator resume commands:

```sh
.venv/bin/python -m pytest -q --basetemp "$(mktemp -d)/pytest" \
  tests/integration/local/test_native_transfer.py \
  -k 'final_session_publication or session_review_reopens or session_complete_display'
.venv/bin/python -m pytest -q --basetemp "$(mktemp -d)/pytest" \
  tests/integration/local/test_native_replay.py \
  tests/integration/local/test_saved_proof_integrity.py \
  -k 'session_replay or group_replay or original_shared_parent'
.venv/bin/python -m pytest -q --basetemp "$(mktemp -d)/pytest" \
  tests/integration/local/test_image_qualification.py \
  tests/integration/local/test_parent_input_gate.py \
  -k 'retains_combined_receivers or parent_report_reopens or parent_report_refuses'
```

### 2026-12-12 02:01 UTC

The coordinator reported 22 focused passes and two failures. The review
fixture used invalid output IDs. The qualification fixture reached an
unintended NES startup manifest failure and then lost the Pulse absence
witness. The saved reader correctly refused the interrupted parent, but
qualification also marked cleanup incomplete even though the live owner
and both terminal records recorded cleanup complete.

Qualification now takes cleanup status separately from its live settled
owner. The strict saved admission path is unchanged. The fixture now
exercises an explicit backend preflight refusal at the transport boundary
after both successful case cleanups. It requires the original refusal,
no backend allocation and refusal of saved acceptance. The review
fixture now uses valid run IDs. Rerun just the two affected cases:

```sh
.venv/bin/python -m pytest -q --basetemp "$(mktemp -d)/pytest" \
  tests/integration/local/test_native_transfer.py::test_session_review_reopens_pinned_original_and_publishes_compact_result \
  tests/integration/local/test_image_qualification.py::test_native44_qualification_retains_combined_receivers_before_backend_refusal
```

### 2026-12-12 02:06 UTC

The coordinator reported both rerun cases passed. The all-files hooks
reformatted four files and reported lint and type errors. The source
fixes remove the private report-publisher patch from the capacity test.
The modeled receiver now sends populated probe provenance through the
real transport child; the normal producer retains it before the final
index is published. The test still checks the actual old serialization
against the unchanged quota and reopens the compact result through both
saved consumers. The coordinator should rerun the affected selections
above, then the verification hooks.

The 24 focused aggregate/reader tests passed, and the stable
`pre-commit run --all-files` passed all nine hooks. Packaged Wolf
run `5da05e7535df42239f362756bc97b65d` passed NES and the Wayland
parent-keyboard case with cleanup. It published a 2,557-byte session
index with both manifest-ordered rows and no embedded reports.
`report --require` reopened and admitted both pinned origins. The
original 105-case run remains unqualified.

For the next tranche, the retained MrBoom report has timing facts
but no `session_timing.inspection.config_files`. The installed
producer emits that list, `native_matrix._validate_mrboom_timing`
expects it, and `native_integration._private_probe_evidence`
drops list-valued keys matching `config_`. That resolves the
`Expected an array` observation without another remote reproduction.
The DuckStation pre-chord-death report never reached a successful
game exit. The remote collector nevertheless required
`stock-game-stop.json`, and the host promoted its absence to a
diagnostic failure. Compare the declared reached refusal stages
with both collectors before changing the requirement.

### 2026-12-12 02:21 UTC

Private probe projection now retains the exact list emitted under
`session_timing.inspection.config_files` for disposable MrBoom. The
retained stock actor arguments show a single generated RetroArch
config and no append arguments. Other paths, repeated entries and
unrelated config or environment fields do not pass the exception.

The remote reader and the Coordinator now require independent v44
`gameStop` evidence at ordinary terminal completion, not at a
pre-chord refusal. Present receipts still go through the root
ownership, shape and identity checks. Missing required receipts and
malformed reads still fail, and the Coordinator still requires the
original declared refusal and its retained diagnostics.

The retained DuckStation Vulkan refusal also carries failed source-log
settlement. The saved reducer checks ordinary source-log settlement
for any passing behavior, even though this refusal never reached the
declared rendered stage. That separate gate is unchanged. Determine
why the original writer failed to settle before changing its admission.

Focused fixtures are written, not run. The coordinator owns
verification and any packaged replay:

```sh
.venv/bin/python -m pytest -q --basetemp "$(mktemp -d)/pytest" \
  tests/integration/local/test_mrboom_host.py::test_collected_mrboom_timing_survives_private_reduction \
  tests/integration/local/test_mrboom_host.py::test_collection_preserves_required_pre_chord_refusal_evidence \
  tests/integration/local/test_mrboom_host.py::test_collection_cannot_reuse_a_stale_independent_hook_pass \
  tests/integration/local/test_native_stock_lifecycle.py::test_root_game_stop_collection_requires_only_reached_terminal_receipts \
  tests/integration/local/test_native_stock_lifecycle.py::test_independent_root_collection_outlives_container_without_app_authority
```

All 34 focused tests passed, as did Ruff and the nine all-files
hooks. Packaged run `4b24930314f2443984fe05d64458df8c` passed
MrBoom behavior, timing diagnostics and cleanup. All four actual
captures showed the title, the Quick Menu in both open frames, and
the returned title. The derived visual review and `report --require
mrboom/wayland` passed; the original is unchanged.

The same run now passes DuckStation Vulkan pre-chord-death behavior
and cleanup without requiring normal `gameStop`. It still fails
diagnostics because the retained partial source log has
`writer_settled: false`, `read_eof: false`, with no ordinary terminal
supervision or deadline entered. Do not recast that as a settled
stream. Inspect how the reducer should admit a reached refusal
without claiming a natural exit that it deliberately never reached.

### 2026-12-12 02:35 UTC

The retained v44 DuckStation refusal reached launcher and startup
observation, not the rendered or ordinary exit stage. Its private source
sample has 12,288 bytes and matches the pinned actor. The runtime used to
publish the same incomplete settlement whether containment revalidation
passed or failed after the read. It also rejected the forced branch before
checking the pinned descriptor's mount ID. The old evidence cannot rule out
late exhaustion or escape. It remains nonpassing and unchanged.

The runtime now records the containment recheck only after it validates
capacity, the writer directory and rotation paths, and checks the pinned
descriptor's mount ID. The common live and saved reducer requires that
recheck, the original startup containment, the pinned actor's private bounded
sample, the observed refusal, and settled owned cleanup. The original
`writer_settled` and `read_eof` stay false. No normal `gameStop` or exit proof
is inferred, and other source-log settlement paths are unchanged.

Focused checks are written, not run. The coordinator owns verification
and any authorized native effects:

```sh
.venv/bin/python -m pytest -q --basetemp "$(mktemp -d)/pytest" \
  tests/integration/local/test_runtime_evidence_recovery.py::test_pre_chord_partial_log_retains_only_checked_provenance \
  tests/integration/local/test_runtime_evidence_recovery.py::test_live_and_saved_pre_chord_refusal_admit_only_original_partial_log \
  tests/integration/local/test_runtime_evidence_recovery.py::test_duckstation_exit_joins_only_timely_natural_settlement \
  tests/integration/local/test_runtime_evidence_recovery.py::test_host_refuses_invalid_settlement_from_a_real_stock_launch
```

After those checks, the smallest native proof is the same exact private
selection and refusal with the updated runtime producer. Do not promote
the retained resident result or infer packaged acceptance from a source
override.

All 26 focused tests passed, with Ruff lint/format and mypy clean.
Development run `811631630f3b4779b365e45fc6b55b6d` passed the
exact Vulkan refusal behavior, diagnostics and case cleanup. It
retained a 12,288-byte partial sample and the 64 MiB mount recheck,
without claiming writer settlement or EOF. The outer
`image_development_retire` operation expired; explicit cleanup then
returned `completed`, without acceptance or a resumed test. Reuse
those facts under ticket 06, not as a whole development pass.
The ordinary v44 package build and exact refusal are now running.

The prior aggregate's xemu row also identifies a concrete host
projection defect for the next tranche: the guest emits the fixed
disposable `/userdata/system/configs/xemu/xemu.toml` as
`disposable_state.config`, but that field is absent from retained
private evidence. The xemu reducer requires that exact path along
with the other state and stock HDD facts, which are present. Keep
arbitrary configuration contents filtered; do not reclassify the
retained original after changing projection.

Packaged v44 run `6cca9e63834046f88d1f4da5824913ff` on build
`45f2531044024a1ea31729b8174f5092` passed DuckStation Vulkan
pre-chord-death behavior, diagnostics, case and outer cleanup.
`report --require duckstation/vulkan/refusal/pre-chord-death`
independently admitted the pinned original. The final 26 focused
tests and all nine all-files hooks passed. The earlier partial
receipt still lacks the containment recheck and was not promoted.

### 2026-12-12 02:54 UTC

The prior v44 xemu row passed behavior but failed diagnostics. The host
projection now keeps `/userdata/system/configs/xemu/xemu.toml` only when an
Xbox/xemu producer reports that exact value in `disposable_state.config`
or `native_device_consumption.config_path`. The strict xemu validator also
requires the latter path for its TOML and SDL3 check; the same filter had
dropped it. The other validator inputs do not match the filter or already
have a restricted projection. The HDD, actor, input and completion checks
are unchanged. Other TOML paths and arbitrary config contents stay out of
private structured evidence.

The local regression collects modeled v44 probe and root evidence, then
reopens the private probe in the normal xemu validator. It covers both
exact paths and verifies omission and refusal for unsafe values. No checks
or target operations ran in this tranche. Coordinator checks:

```sh
.venv/bin/python -m pytest -q --basetemp "$(mktemp -d)/pytest" \
  tests/integration/local/test_mrboom_host.py::test_collected_xemu_config_paths_survive_private_reduction \
  tests/integration/local/test_mrboom_host.py::test_native_xemu_requires_honest_surface_actor_and_independent_completion \
  tests/integration/local/test_mrboom_host.py::test_collected_mrboom_timing_survives_private_reduction \
  tests/integration/local/test_native_integration.py::test_xemu_observed_exit_retains_its_own_standalone_evidence
```

After local verification, run only `xemu/stock` with the original private
selection on the resident v44 image. Review the fresh selected-guest capture
before `report --from-run "$XEMU_RUN" --require xemu/stock`. The original
aggregate stays unchanged and unqualified.

### 2026-12-12 02:57 UTC

The coordinator reported that the new v44 projection regression and the
other controls passed, but both legacy standalone xemu controls failed
before launch. Their fixture's inventory observation omitted
`/usr/bin/emulatorlauncher`, which the runner expected alongside the stock
Python launcher source. The mocked startup then exhausted its clock before
the next collection. The fixture now supplies both installed paths.
Production integrity comparison and deadlines are unchanged.

Rerun the two affected fixture variants before the resident-image check:

```sh
.venv/bin/python -m pytest -q --basetemp "$(mktemp -d)/pytest" \
  tests/integration/local/test_native_integration.py::test_xemu_observed_exit_retains_its_own_standalone_evidence
```

The 27 focused tests and all nine all-files hooks passed. Resident
packaged v44 run `a4880d32af4541dab17632b8a811245c` passed xemu
behavior, diagnostics and cleanup. The capture shows the selected
disc's Buena Vista Games splash, not BIOS-only output. The derived
review and `report --require xemu/stock` passed. No image rebuild,
retransfer or restart was needed.

Both retained frontend mode cases failed during `collect` after
successful startup inspection, keyboard seeding and lease updates.
Neither returned a probe report. The remote collector reads private
case files before doing another live Docker keyboard observation,
but catches only `InspectionError`; ordinary Docker inspection can
raise `NativeError` after that read. This is a concrete loss path at
the observed boundary. The first correction must retain independent
probe files and the typed secondary refusal. Only actual pinned
keyboard evidence can admit these modes.

### 2026-12-12 03:04 UTC

The `collect` helper now returns the completed private files alongside
the typed `inspect-keyboard-source` failure when Docker, the init or
the installed reader refuses. The host publishes the originals and the
private failure receipt, then rejects the collection. Init, pidfd and
binding checks are unchanged. No visual, mode or timing code changed.

The new fixture runs the delivered SSH helper and exact pinned filesystem
collection with a local Docker command substitute. It checks bytewise
retention of the frontend report, startup and log, including when Docker
returns a failed inspect, when the reported init no longer exists, and
when the returned owner mismatches. The app's claim that the keyboard
was withdrawn does not produce independent root evidence or a pass.
The coordinator owns these unrun checks:

```sh
.venv/bin/python -m pytest -q --basetemp "$(mktemp -d)/pytest" \
  tests/integration/local/test_native_integration.py::test_frontend_collection_retains_originals_when_live_keyboard_inspection_refuses \
  tests/integration/local/test_native_integration.py::test_native_host_inspection_binds_real_init_lifetime_and_namespace \
  tests/integration/local/test_native_integration.py::test_keyboard_protocol_rejects_unbound_or_incomplete_proof_and_keeps_cleanup
.venv/bin/ruff check src/batocera_gow/host/native_remote.py \
  tests/integration/local/{test_native_integration.py,native_executable_fixtures/inspection_docker.py}
.venv/bin/ruff format --check src/batocera_gow/host/native_remote.py \
  tests/integration/local/{test_native_integration.py,native_executable_fixtures/inspection_docker.py}
```

Code inspection found that `KeyboardDiagnostic._perform` checks and
records the `live`, `down` and `up` phases before diagnostic source
withdrawal. It independently checks `withdrawn` after the source goes
away but before the final keyboard and session stop. The root receipt
lives under `/run/gow-full-x86-native`, which session teardown removes.
The report carries an app copy, not independently admissible root proof.
The full proof cannot exist before source withdrawal. Preserving the
phase-time root observations before _session_ withdrawal is a separate
change that would need a durable pinned publication and proof of how it
meets the host's live admission checks. This tranche does not do that.
No checks or target operations ran. After the focused checks, only a
fresh authorized run can show what the two mode cases actually produced.

The five focused protocol/consumer controls passed with Ruff and
mypy clean. The broader initial invocation hit its outer time limit
and is not a passing suite. Resident v44 run
`0097042b4ecd4aa4ae3fb589d7a672f8` passed the behavior, diagnostics
and cleanup of both `frontend/full@1080p60` and
`frontend/full@720p120`. Both seven-capture sets showed the
EmulationStation keyboard transition, populated RetroArch menus,
and return to EmulationStation. Independent review and
`report --require` accepted each case. Neither original report
changed. These clean live observations do not prove that late
Docker withdrawal can now produce keyboard proof; they only
confirm the proof path works when the actor is observed.

The stable `pre-commit run --all-files` passed all nine hooks after
formatting the ticket. Legacy build `8cdef7bc505c429e9dd46875b84d4fc3`
passed installed stock inventory verification and is on the focused
Wolf receiver, DuckStation and xemu path. This is not the legacy
matrix. Keep the readable case outcomes and original failure evidence
if any case refuses; do not qualify a failed run by reviewing a
different image or runtime snapshot.

Legacy run `701529d5f7c44b96856d7c1134fe7b03` passed receiver
stock-command, DuckStation Vulkan pre-chord death and xemu behavior,
diagnostics and cleanup. A single `report --require` admitted all
three original bindings. Both profiles now have focused real proof
for the shared DuckStation and xemu corrections. Do not reuse this
three-case subset as a full legacy matrix.

### 2026-12-12 03:27 UTC

The original v44 `frontend/display` Wayland frame in aggregate
`71c7004041ce4944b72d488f72003c2c` shows the heading, footer and first
highlight, but no entries. An offline Pillow read of the original PNGs
found one exact RGB color across x=3/8 to 7/8 and y=1/4 to 3/4. The same
interior contains multiple colors in the two populated aggregate X11
frames and the populated Wayland captures at 720p60, 720p120 and
1080p60. The region is inside the stock Ozone list, away from the
heading, footer, sidebar and initial highlight. This does not establish
when the list appeared in the failed run or whether any later frame was
usable.

The Wayland NoCore observer now discards a candidate with an exactly
uniform entry pane and can sample again within the original deadline.
It rechecks the pinned process, focus, input status, lease and geometry
around the captures. There is no intensity threshold or stock setting
change. A frame that escapes this negative check still needs visual
review. If capture fails after rejection, the observer keeps the first
rejected bytes in the existing private `frontend-failure.png` artifact
and does not publish them as the required Wayland capture. It retains
the original refusal if that failure artifact cannot be written. The
historical aggregate remains unchanged.

The local protocol fixture drives the public observer with real child
cleanup and PNG publication, and models the display responses. It
covers a flat pane followed by a populated one, distinct persistent
blank frames, and lease, input identity or focus loss before the
replacement frame can be published. It also checks that the X11
capture is unaffected. No tests, lint, build or target operation ran
in this tranche. Coordinator checks:

```sh
.venv/bin/python -m pytest -q --basetemp "$(mktemp -d)/pytest" \
  tests/unit/runtime/test_native_frontend.py \
  -k 'wayland_menu_capture or capture_checks_actual_output or display_observer_reviews or observer_returns_to_original_candidate or one_keyboard_cycle'
.venv/bin/ruff check src/batocera_gow/runtime/native_frontend.py \
  tests/unit/runtime/test_native_frontend.py
.venv/bin/ruff format --check src/batocera_gow/runtime/native_frontend.py \
  tests/unit/runtime/test_native_frontend.py
```

After the local checks, the smallest target proof is an authorized
`batocera-gow-native run frontend/display --mode development` on the
compatible resident v44 image with the exact build and owned-target
arguments. Inspect the retained Wayland and X11 captures before
review; they must show the populated menu. A populated first frame
does not prove a retry occurred on Wolf. Development proof does not
qualify a packaged image or satisfy either full frontend mode.

The 33 focused frontend tests and all nine all-files hooks passed.
Packaged v44 run `d66a3babf1a5444f8da72ef844e7658d` on build
`3a2da7ba84fe440a9a1a40fa495ecbaa` passed behavior, diagnostics
and cleanup for `frontend/full` and `frontend/display`. The eleven
required images show populated Wayland and X11 menus and the return
to EmulationStation. Independent content review and `report --require`
accepted each origin. The Wolf artifacts do not say whether a blank
frame was rejected before publication. The local fixtures prove that
branch; the earlier blank original remains unapproved.

Started fresh `all` on the already-resident v43.1 build
`8cdef7bc505c429e9dd46875b84d4fc3`. This is the first full legacy
run after the shared Pulse, collector and compact index fixes.
No image build, transfer or restart is required. Inspect the
terminal index and its pinned originals before moving on. The
remaining v44 system EOF failures still need their bounded
writer observation, not another uncaptured retry.

Fresh legacy run `181a4aca76854ab785b461dac6ea7077` published an
18,461-byte terminal session index. It recorded 17 passes, two
independent failures, one visual review pending, one interruption,
62 not-run and 22 inapplicable cases. NES's guest report passed;
the shared Pulse check interrupted the parent when its module
query saw the idle fallback while Docker still listed the exact
owned route. Ticket 15 now owns that shared blocking input.
The two independent failures remain transport's legacy send-helper
state check and Winebus live service. The original index is not
saved acceptance.

Ticket 15 verified the shared Pulse fix. The focused Wolf NES run
`cecde271cd5b418a88dd5e64c3c551b7` passed and was independently
admitted by the saved reader. The first explicit reconciliation of
the interrupted aggregate hit the outer 180-second deadline without
a terminal receipt; a longer foreground reconciliation is in progress.
This does not change the original index.

All five stock receiver assertions passed in the failed legacy transport
leaf. In the privileged transport receipt, `hold-final` retained exactly
the SPACE down event and no shortcut event. The helper guard rejected
before emitting the source receipt, so the original evidence does not
identify which helper predicate failed. Winebus `disabled-service`
retained the separate bounded stream EOF failure.

### 2026-12-12 04:01 UTC

The [legacy held-key comparison](../research/runtime-scenario-inventory.md#legacy-hold-final-rejects-the-intended-held-key)
found a regression in the failed packaged build. The passing build required
the live helper's held keys to equal `[KEY_MENU]`. The failed project layer
rejects any nonempty held-key list. Its teardown receipt binds the original
helper to the broker-discovered source, so the absent live receipt does not
mean discovery failed. The original receipt still cannot tell which guard
operand failed first.

Next, exercise `test_legacy_helper_receipt_observes_bound_executable_after_real_exec`
with the modeled MENU-down state, restore `!= [KEY_MENU]`, and prove the
neutral-helper refusal with final SPACE delivery unchanged. Keep the original
timeouts and terminal-shutdown proof. No executable edits, checks or target
actions ran in this research tranche.

Restored the exact held-key predicate. All three cases in
`test_legacy_helper_receipt_observes_bound_executable_after_real_exec`
passed after the fixture typing fix, and Ruff lint and format checks
passed for both touched Python files. A wider transport test-file run
hit the outer deadline and is not a pass. Original source ownership,
deadlines and terminal-fault proof are unchanged. The old image
cannot prove the changed installed code. One v43.1 application-layer
build is underway against the existing base and compiled inputs.

All nine all-files hooks passed. Build `905b73ddbd3a40528fb4c870e198b820`
reused the verified v43.1 stock base, dependencies and compiled layer.
The exact packaged transport run uses a fresh private output root.

The original legacy aggregate's 21 saved case contexts all record
complete cleanup with no outstanding owned requests. Reconciliation
`0d50d2f70e0f4130a4904c1dafbc2acf` and
`1235afa73440477abebec7686c68ceeb` each published a completed report
with no resource work or publication failures. The commands themselves
hit their outer deadlines after receipt publication; they did not exit
successfully. The remaining call on the receipt-success path is
`workflow_retention`, which traverses registered history and can inspect
original resources before testing retirement eligibility. This identifies
the remaining phase, not which specific scan blocked. No third retry
or retirement change; the original acceptance index remains interrupted.

Packaged `transport/lifecycle` run `609e8198de3644548b3c1182237fd86d`
passed on build `905b73ddbd3a40528fb4c870e198b820`. Independent
`report --require transport/lifecycle` admitted behavior, diagnostics,
and cleanup. The old failure remains in its original aggregate. The
legacy Winebus record instead failed on a registry query; the linked
EOF research identifies the missing pre-cleanup observation.

Six focused child-stream tests passed, as did Ruff lint, Ruff format and
mypy on the three changed files. Local v43.1 development run
`e00673e633de4406bc04aed3a5e8e08e` reproduced the `disabled-service`
query's stderr EOF failure. Before cleanup the census found a live PID
whose descriptors returned `EACCES` and other processes that vanished.
It correctly reported partial, not an empty writer set. Settled stderr
reached EOF; original stderr did not. The same run separately failed
`image_development_retire` at its 15-second deadline while scanning
open descriptor ancestry in `output_references.py`. Its local namespace
remains protected pending explicit settlement; no cleanup is credited.

### 2026-12-12 04:34 UTC

The pre-cleanup census now uses a fixed subprocess. For an app command it
uses the same installed `setpriv` arguments. PID 1 keeps its credentials and
does not pass either original pipe to the scanner. The scan shares the
existing 100 ms census budget and caps entries, rows and reply bytes.
Procfs refusals are separate from the original EOF failure. Successful
commands and owned cleanup keep their existing deadlines.

Coordinator local checks, not yet run:

- `tests/integration/local/test_system_probe.py::test_exited_child_with_inherited_writer_retains_original_eof_refusal`
- `tests/integration/local/test_system_probe.py::test_original_binary_child_output_and_exit_survive_operation_retention`
- Ruff lint, Ruff format check and mypy on `system_support.py`,
  `system_pipe_scan.py`, `system_probe_fixture.py` and `test_system_probe.py`.

Next, run only `system/winebus/refusal/live-service` on the same resident
v43.1 image with `--target local --mode development`, using the documented
explicit manifests and a fresh authorized host and evidence root. Compare
any original incomplete stderr and matching writer PID/start/FD/access
with the settled EOF record. If the failure does not recur, the run does
not identify the previous writer.

Seven focused process cases, Ruff lint/format and mypy passed after the
scanner startup and scan budgets were separated. The scoped basedpyright
run found zero errors and reported warnings. Local v43.1 development run
`c202afc8a8db4d779e68a9f3079c7651` reproduced the original incomplete
stderr at `disabled-service`, this time after a successful registry write.
The app UID scanner ran as `1000:1000` and returned partial visibility:
PID 1 was inaccessible by design and the observed app PIDs vanished
before attribution. It did not prove an empty writer set at timeout.

Both local development runs hit the separate reference-scan deadline at
snapshot retirement. Exact recorded-resource cleanup with a fresh
`--output` root exited zero for both. The first receipt
`38abbbb656fe4b498a6b8543df709e44` confirms reservation, workspace and
local namespace removal. Neither recovery upgrades either original result.

Seven focused process cases and scoped Ruff/mypy passed for the zero-time
kernel sample. Local development run `173973ab82d241989051966e395ef86a`
observed a successful `wrong-service-image` registry query whose stderr
timed out with `mask: 0`, `hangup: false`. At that instant an original pipe
writer was still open. Stderr later reached EOF; the app-credential census
launched after the original sample did not find the writer. Fresh-root
explicit cleanup exited zero; the original scenario remains failed.
Read-only `list all` emitted 105 manifest rows per stock profile, with
`native_effects: false`. This is not execution or whole-spec acceptance.

### 2026-12-12 04:53 UTC

The live Winebus registry queries and mutations now declare a natural
wait when either original pipe lacks kernel hangup after the leader's
exit. The independent selected-stock `wineserver -w` child gets the same
app credentials and `WINEPREFIX`. Its exit and private stream receipt
are separate from the registry leader's. The waiter consumes the
remaining 60-second command budget; final original stream observations
also share that deadline and each keeps its one-second cap. A refused
waiter, missed deadline or incomplete original stream still fails.
Cleanup EOF does not count. Gameplay, SDL, the existing independent
namespace settlement and generic command deadlines are unchanged.

Local process fixtures cover an exact inherited stderr writer that
emits late bytes and closes during the declared wait, already-closed
pipes, a zero-exit waiter leaving the writer open, nonzero waiter exit
despite original EOF, and waiter timeout. No checks or target actions
were run in this tranche. Coordinator checks:

```sh
.venv/bin/python -m pytest -q --basetemp "$(mktemp -d)/pytest" \
  tests/integration/local/test_system_probe.py::test_command_natural_wait_requires_original_eof_and_independent_waiter \
  tests/integration/local/test_system_probe.py::test_exited_child_with_inherited_writer_retains_original_eof_refusal \
  tests/integration/local/test_system_probe.py::test_original_binary_child_output_and_exit_survive_operation_retention \
  tests/integration/local/test_system_probe.py::test_sigterm_owner_cannot_pass_or_run_post_cancel_action
FILES="src/batocera_gow/runtime/system_support.py src/batocera_gow/runtime/system_winebus.py tests/integration/local/system_probe_fixture.py tests/integration/local/test_system_probe.py"
.venv/bin/ruff check $FILES
.venv/bin/ruff format --check $FILES
.venv/bin/mypy --follow-imports=silent $FILES
```

Resume with `batocera-gow-native run system/winebus/refusal/live-service
--target local --mode development` against the same resident v43.1 build,
with the explicit build and stock manifests and a fresh authorized root
from the [local device-free recipe](../../../../../tests/README.md#coherent-development-snapshots).
Compare the original failed query in `173973ab82d241989051966e395ef86a`
to the new `system-operations.json`. For a reached wait, look for the
original leader exit, the pre-wait open-pipe sample, the waiter PID/start
and exit, the same monotonic deadline on both waits, and the two original
stream completions before `settled`. If all pipes are already closed, the
run does not exercise the new wait on stock. The old writer PID is still
unknown. Explicit reconciliation is separate if snapshot retirement
fails again; it cannot promote the original result.

All 12 focused process cases passed after the fixture cleanup, and Ruff
lint/format and mypy passed on six touched source and test files.
Development run `1d372e7a56854ae49870beabde0820e5` passed all eight
live registry controls on stock v43.1. All 32 natural waiters exited
zero with both of their original streams complete. The child case
report confirms behavior, diagnostics, actor settlement, container
absence and state removal. The outer invocation still failed during
development snapshot retirement; fresh-root explicit cleanup exited
zero afterward. This is stock runtime evidence, not packaged
acceptance or a snapshot-retirement fix. Build each ordinary stock
profile once and run only the affected packaged system leaf locally.

The same stock development check passed all eight controls on v44,
with 32 successful, complete waiters. Separate explicit cleanup
settled its snapshot-retirement refusal. Fresh ordinary v44 build
`cf093c5a648a420686caf8315cad487c` passed packaged Winebus run
`169bfd8591744051a053ba684c6c8e59`; independent saved admission
accepted behavior, diagnostics and cleanup. Its 32 waiter records
all had exit zero and both original EOFs. The 17 local Winebus
consumer tests and all nine all-files hooks also passed.

The v43.1 rebuild refused at image-load storage admission. The local
filesystem had about 95.4 GB available; the existing derived-image
floor and reserve for this profile require about 96.4 GB. Guarded
preview found no eligible build payloads. Image observation stopped
on a configured local Wolf reference whose Docker image is absent.
No unproven image, old output or Nix data was removed.

Packaged v44 SDL virtual run `5f4faee69a89440697f6688e694ac640`
recorded observer exit zero, `mask: 0`, `hangup: false` at original
stderr timeout, and complete outer cleanup. The later descriptor
census was partial. Use the same natural boundary for the private SDL
prefix, and prove both observer exits and exact original receipts.

### 2026-12-12 05:17 UTC

Both SDL controls now declare the selected stock `wineserver -w` as
their natural waiter on the same private prefix and command deadline.
The observation keeps the first receipt appended by that command,
even when the waiter adds a second receipt. Saved admission checks
the observer's positive PID/start pin, exact command and exit, and
original completion and bytes for each stream. The later owned Wine
settlement substep still runs independently.

The focused retained-consumer fixture covers virtual exit 0 and empty
exit 2. It refuses a substituted waiter receipt, missing PID, late
EOF and mismatched stderr. No checks were run by the worker. Next,
the coordinator runs
`test_system_windows_sdl.py::test_retained_consumer_requires_original_child_and_output_facts`
and the scoped lint, format and type checks. Run both installed SDL
leaves with `--mode packaged` on the exact v44 ordinary image that
contains this change. Re-admit both saved results and compare each
observer receipt with the original command record in
`system-operations.json`, including PID/start, argv, exit and both
streams. If a natural waiter ran, check its separate receipt and
the later owned settlement. Neither the fixture nor a development
overlay supplies that packaged proof.

The 55 SDL consumer cases passed; scoped Ruff lint/format and mypy
passed. Fresh ordinary v44 build `4b3901e68b0f406aadba9d3951aacbc5`
passed both SDL leaves in `91efa22053224010a13ccfbd8d993a32`.
Independent `report --require` admitted each. Each saved child
matches its exact original command receipt; the empty observer
exited 2 and the virtual observer 0. Each separate waiter exited
0 and retained both original EOFs. Cleanup and owned settlement
passed. These device-free controls do not prove gameplay or physical
input.

The local filesystem later had about 95.1 GB available versus
the v43.1 build floor of about 96.4 GB. Leave both verified current
images, the prior accepted evidence and protected output in place.
No further build retry without measured capacity. The later tickets
that need this integrated runner remain blocked on their actual inputs;
the publication grant remains separate.

The final post-SDL `pre-commit run --all-files` passed all nine hooks
without changes. The operator guide records the test-only Wine boundary
and fresh-root reconciliation; it does not claim the spec is complete.

### 2026-12-12 21:06 UTC

The local filesystem had 151.4 GB available after operator cleanup.
Ordinary v43.1 build `df3e5cc249cd44d2a5d18e94e0d878eb` passed
inventory verification. Packaged run `ea9c6cd626f6414b9278de428bf04b00`
passed Winebus live-service and both Windows SDL controls.
`report --require` independently admitted each with complete cleanup.
No Wolf transfer or restart was needed.

The build's load model declared 52.2 GB of allocations or 56.5 GB
with the shared reserve. The separate full-payload floor drove
admission to 96.4 GB. Neither number measures actual peak usage.
The guard was not lowered. These three cases do not satisfy `all`.

Started fresh packaged v43.1 `all` on the exact build used for the
three local system leaves. The runner owns transfer admission and
cleanup. No registration or restart was requested. No matrix result
is credited before terminal evidence and visual review.

### 2026-12-12 21:28 UTC

Wolf run `77d71b30002f4e2f8e7a6c1ae22b10e9` exited 1 with 21 passes,
one failure, one pending visual review, 60 not run and 22 inapplicable.
`nes/fceumm/refusal/withhold-chord` had earlier proven an alive emulator,
loaded core and rendered output. The later pre-chord capture showed a
black game area with the bezel intact. It failed before recording the
intentional withheld chord. The captures do not show whether the
blanking was transient.

Separately, original Pulse observations show healthy protected routes,
an exact owned route while the app was running, then an observation
with the owned route absent but the reciprocal sink and monitor and
their module still listed. Preservation refused; it did not mark this
as the intended NES control. The existing allowance for an unselected
owned pair is cleanup-only. First identify how the late observation
was labeled and whether the stopped identity is independently proven.
Do not relax the live route or final absence requirements.

All 23 entered cases recorded complete cleanup. Explicit `cleanup
--from-run` with a fresh evidence root exited zero and found no owned
work left. The original run remains failed.

### 2026-12-13 00:02 UTC

The exact-media packaged replay `0b703b1397e04370b1cf2fe86f39f1ce`
reproduced the blank pre-chord capture without a Pulse interruption.
The [failure analysis](../research/runtime-scenario-inventory.md#nes-pre-chord-capture-and-pulse-withdrawal)
also joins the aggregate's route-less pair to its final scenario
snapshot, between the exact startup witness and final owned absence.
It cannot establish the app's running state in that sample.

The ordinary emulator lifecycle now recovers from a blank capture only
by re-establishing continuous readiness for the pinned process within
the original startup budget. It still requires a fresh nonblank frame
and live recheck before touching input. The 89 focused lifecycle,
probe and MrBoom cases passed, as did scoped Ruff and mypy.
Wolf development replay `cd05c90f7c6440499689c18bb9bebde5` reached the
intentional refusal with no chord sent. Case cleanup and diagnostics
passed. The enclosing development command failed at
`image_development_retire`; explicit cleanup with a fresh receipt
root exited zero. This does not promote the original development run
or prove the packaged build. Run only the exact leaf on the changed
ordinary image before another matrix.

### 2026-12-13 00:12 UTC

Packaged replay `8c02cacc02a140e283e5b9da095ce409` failed at screenshot
capture after the first blank frame. Pulse preservation and cleanup
passed. `Desktop.screenshot` publishes by linking to an unoccupied
destination, but the rejected frame had remained at that destination.
The probe now removes only the rejected pre-chord image, not an
accepted checkpoint. The existing failure capture remains separate.
The regression fixture uses an exclusive destination and exercises
blank, fresh nonblank, then cached success. All 89 focused cases
passed, with scoped Ruff lint/format and mypy clean. Rebuilt only
v43.1 for a focused Wolf packaged replay; no full matrix was started.

### 2026-12-13 00:19 UTC

Wolf packaged replay `e6f941309a7c4eba8019f1a7079c378a` on verified
v43.1 build `113d140854644bb1b41ff9750f4e7543` passed the exact
withhold-chord refusal. The original fault receipt records the intended
boundary with no press or release, and `report --require` admitted
behavior, diagnostics and complete cleanup. The fixture proves the
exclusive-path retry; the target result does not count rejected frames.
No Pulse interruption recurred in this leaf. All nine all-files hooks
passed after the source correction. This is not a new `all` result or
an audio admission change.

### 2026-12-13 00:21 UTC

Started the fresh v43.1 packaged matrix on resident build
`113d140854644bb1b41ff9750f4e7543`. The previous aggregate left 60
cases unrun, so the focused NES replay cannot supply this gate.
No concurrent Wolf run, rebuild, upload, or restart was requested.

Twelve focused local foreground-command tests passed. Their scope
includes original pipe bytes versus child exit, durable context,
missing capture refusal, and nested artifact quotas. These are local
fixture results, not installed or remote evidence.

Eight focused recovery cases passed, including real owned cleanup
without replay, changed-target refusal, and receipt publication when
the original producer cannot write. Nine focused runtime evidence
cases passed, covering source-log containment, path escape, exhausted
quota, original unmatched bytes, and separation of timeout evidence
from later pipe closure. Neither set replaces the running matrix.

### 2026-12-13: v43.1 aggregate interruption

The fresh aggregate stopped at
`receivers/held_graceful_source_removal_and_recreation`, leaving 78
cases unrun. Both focused receiver attempts also failed; one exposed a
split Pulse query and the other proved post-exit withdrawal using a
same-snapshot actor trace. See the linked research for private evidence
origins. All owned child cleanup contexts settled. No runtime criterion
is newly checked.

The host now records the same-snapshot Docker exit receipt with the
private case observations. The common live and saved comparator
admits an unselected owned pair at that exact origin only, after
live proof and with final independent absence. The focused audio
and saved Pulse ownership checks passed (98 cases); Ruff lint,
format check and targeted mypy passed. A broader saved review fixture
failed because its judgments omitted a required frontend capture.

The first replay with the correction (`c1df2f01dbb041cc9d802076ac0cb256`)
did not reach withdrawal. The container appeared, then disappeared
before readiness; the runner ultimately exhausted the startup budget.
There was no terminal payload or retained startup log identifying why
the container exited. Owned cleanup passed. The module-first split
with a protected default is still uncorrected.

Second corrected Wolf replay `895b1f817ae6454b9ff5d40ac9de92aa`
passed the exact receiver case and owned cleanup. The maintained
saved-result command accepted the unmodified case. No exit receipt
was needed in that run, so it confirms ordinary live/saved behavior,
not a remote hit on the newly handled sample. No rebuild, upload,
or restart was used.

Fresh aggregate `0730fdd5bb034659ab175580f9b7a2ba` stopped at
`receivers/stock_context_pointer_button` before readiness. It had
one passed case, one pending visual review, one failure, 80 unrun,
and 22 inapplicable. The exact container's original journal stderr
identifies denied `/proc/<pid>/fd` metadata; the earlier startup
failure had the same error. It is not evidence against the Pulse
rule. The owned child cleanup settled.

The legacy broker now leaves unreadable metadata unclassified but
still refuses acquisition failures on a recognized uinput descriptor.
The focused legacy acquisition checks passed (29), along with Ruff
lint, format check and targeted mypy. Wolf development run
`095c751fe8f44f19b9e4ea052d2582d2` passed the exact receiver's
startup, behavior, diagnostics and case cleanup. The outer
development reservation was unresolved; explicit maintained
`cleanup --from-run` completed without resuming the test. The
original aggregate remains failed. An ordinary v43.1 working-tree
build is now running for installed verification.

Ordinary v43.1 build `c561060b5a1c40f0997c7c5485049a71` was verified
and promoted locally with retained stock-base preservation. The
maintained direct delivery loaded the exact image on Wolf.
Packaged run `d6c2bb66dbeb45e0a7b7219640adf9a4` passed
`receivers/stock_context_pointer_button` and owned cleanup;
`report --require` independently admitted it. Fresh packaged `all`
started on that resident build with the one-byte upload envelope.
No restart, publication, or retirement was requested.

Rebuilt aggregate `ec9675189df741ab8067fc83746a48fb` passed all five
receiver leaves; `receivers/stock_command_once_per_stock_release`
retained an original exited-container Pulse receipt. Frontend awaited
visual review. Transport stopped on the independently identified
non-default owned module split; 76 applicable leaves were not run.
The interrupted case's owned cleanup passed.

The host helper now permits one bounded reobservation of that exact
split. The owned actor must be stopped and its pair absent in the fresh
read; the normalized protected portion of the original replies must
match the fresh healthy proof. The original divergent replies remain
private and unchanged. The focused audio and remote-protocol checks
passed (126), including rejection of a foreign app and protected
drift; Ruff lint, format and targeted mypy passed. Comparing the
failed transport's original protected replies against its original
final cleanup confirms they match; it does not change that outcome.

Packaged transport replay `c9b6dda96dae4a9da6fdb512349df326` passed
the leaf and owned cleanup; the maintained saved-result command
admitted the original report. That run did not produce a Pulse
transition receipt, so the split itself is presently covered by
the protocol tests and comparison of the retained Wolf operands.
Fresh `all` started on resident build
`c561060b5a1c40f0997c7c5485049a71` with the one-byte transfer envelope.

Recomputed the previous aggregate's passing
`receivers/stock_command_once_per_stock_release` directly from its
original private exit receipt and health artifacts: all nine
preservation boundaries matched. This is comparator proof, not
independent admission of the interrupted aggregate. Its frontend
capture visibly showed the EmulationStation Atari 2600 carousel.
Canonical visual review refused the contradictory foreground context,
so no visual acceptance was recorded for that run.

Fresh aggregate `a13e43c333e3413fbcebaa004f5d3e21` passed 24
cases; 57 applicable cases were not run, and frontend review stayed
pending. `nes/fceumm/refusal/early-native-exit` passed behavior and
settled owned cleanup but refused audio preservation. Its original
Docker exit receipt and healthy Pulse snapshot show the exact
unselected pair still listed after its module had gone. Recomputing
the original samples located the refusal at the post-exit sample.

The host now reobserves this shape only when original Docker rows
show the exact owned app exited, not paused or inferred absent.
It still requires complete withdrawal and equivalent protected
audio in the fresh sample. The focused audio and protocol checks
passed (131), including the exited and paused controls; scoped Ruff
lint/format and mypy passed.

Exact packaged NES replay `c2683a4eb0c543df9bf51f9c8037d2b5` passed
the early-native-exit refusal, owned cleanup and independent saved
admission on build `c561060b5a1c40f0997c7c5485049a71`. The replay did
not record a split transition. The prior Wolf split and immediately
following sample matched in the protected comparator, and the local
protocol fixture exercised the recheck. The fresh packaged v43.1
aggregate is running on the same resident build, without transfer
or restart.

Aggregate `a2b6feabf68e42d5a14df5b175399c1c` passed three cases
before receiver source removal was interrupted; 78 applicable cases
did not run. The exact app route and sink were still listed, but the
monitor and module were gone. Owned cleanup settled.

The host rechecks a verified surviving owned endpoint under the same
budget and still compares the full protected view. The retained
Wolf replies matched that view after teardown. The focused protocol
and audio run passed 134 cases, including both partial shapes and
refusal of an incorrect surviving link. Ruff and mypy passed. The
next aggregate uses the same resident v43.1 image.

Aggregate `a663071331924bdcb14e419dbb7d5acc` again interrupted
receiver source removal after three passes; 78 applicable cases did
not run. The original failure was a stale exact Docker app route
with neither owned endpoint nor module in the Pulse replies.
Owned cleanup settled. The bounded recheck now admits that shape
only after fresh Docker discovery shows the exact container exited
or absent and the complete protected Pulse view matches. The 136
focused tests passed, including refusal when the app is still
running; Ruff lint/format and targeted mypy passed. The new
aggregate reuses the same installed image.

Aggregate `9440b035b45f4f68821a117cb60f122c` reached four passes
before the snapshot for `receivers/stock_command_once_per_stock_release`
failed closed. The private operation preserved `Expected nonempty
literal text`. The new healthy-exit scan used a nonempty-text
validator for Pulse module arguments, but Wolf's `module-always-sink`
has an empty argument. The scan now treats empty arguments as not
selecting an owned sink. All 136 focused cases passed with the empty
argument included in the protocol fixture, along with scoped Ruff
and mypy. This aggregate's owned case cleanup settled. Run the
combined receivers and transport groups before another `all`.

Packaged group run `b435c8f0718b4084ae143b106248e275` passed all
five receivers and `transport/lifecycle`, with complete owned
cleanup. `report --require receivers transport` independently
admitted all six from the original run. No split transition was
recorded. Fresh v43.1 `all` is running on resident build
`c561060b5a1c40f0997c7c5485049a71` without upload or restart.

Aggregate `ab2807be608a4f36ad7c7b8da2985a1b` ran every applicable
v43.1 case: 66 passed, six await visual review, 11 failed, and 22
were inapplicable. Cleanup completed. There was no shared health
interruption. Eight failures were DuckStation refusals whose
behavior passed but whose reducer required natural log settlement.
MrBoom's withheld exit chord emitted its own transition error, not
the normal emulator error in the classifier. Both Xenia failures
were earlier: the first-use helper exited zero before its deadline
but the original stderr pipe did not reach EOF.

The runtime now retains a bounded partial DuckStation sample for an
observed refusal, and the saved reducer verifies the original
refusal actor, mount recheck and cleanup separately from ordinary
natural exit. MrBoom's exact error is recognized only for its core.
The focused runtime, retention and refusal tests passed (51), along
with Ruff lint/format and mypy. The packaged image predates these
runtime changes; test them in development mode before rebuilding.

Inspected the 15 original captures across the six pending cases:
three Atari 2600 frontend menus and three MrBoom title, Quick Menu,
returned game, and reopened Quick Menu sets. Canonical review
refused all six because the complete aggregate's original context
would not reopen. The only observed parent/child configuration
difference is `session_required` on 13 device-free children. Keep
the judgments unrecorded until that mixed-adapter binding validates.

Development run `3ec3bf9e85044249a1829a0b1b628baa` passed all
four OpenGL refusal cases and the MrBoom withheld-chord case,
including diagnostics and owned case cleanup. The development
reservation did not retire inside the run; explicit `cleanup
--from-run` completed without replay. The original outer result
stays failed and is not packaged acceptance.

Saved context comparison now first proves `session_required` for
each original set of selectors. It excludes that derived flag from
cross-adapter comparison only after the proof; other fields stay
strict. Mypy and the local saved-case union check passed. The
maintained reviewer reopened the exact original `frontend/full`
capture and published a separate accepted child. Other reviews
are pending. Scoped Ruff on `integration_report.py` still flags
two overlength lines outside the changed function.

The reviewer published all six original frontend and MrBoom
judgments. A single `report --require` invocation independently
admitted all six review children on `c561060b5a1c40f0997c7c5485049a71`.
The old aggregate remains failed. The saved rejection test also
passed: matching false session flags cannot override two original
session-backed selectors.

Xenia packaged run `9275f18688454dcf88a6eca212a7053e` settled
cleanup. The ordinary case passed automation; its first-use
stderr emitted no bytes and reached EOF. The pre-chord-death
case failed before injecting the fault: its helper still exited
zero and stdout reached EOF, but stderr retained 637 bytes and
did not close by the original deadline. No original writer
identity was captured; success on the ordinary sibling does not
explain or resolve it.

Reviewed the ordinary sibling's captures directly. Fresh starts
on a white frame and ends on the Fable II title. Cold starts
on the logo splash and ends on the sign-in prompt. These
before/after frames do not prove the specified input response;
no accepted visual receipt was written.

Built and locally verified v43.1 `97ef042d0d744c408830a7d1905de279`.
The maintained runner is cold-delivering this build and running the
eight corrected DuckStation refusals and the MrBoom withheld-chord
refusal. No restart or image retirement is needed. Do not rerun the
full matrix until the affected packaged checks and Xenia proof settle.

Packaged run `a75cb7691b0c44e59381e9351b89b2f1` passed all
eight DuckStation refusals and MrBoom's withheld chord, with
complete owned cleanup. `report --require` independently passed
all nine on `97ef042d0d744c408830a7d1905de279`.

The Xenia first-use probe now records a zero-time kernel poll
when its original stderr cannot complete. If the pipe is still
open, it uses the existing bounded procfs census to identify
writer PID/start, descriptor, access mode and short command name.
Only the private first-use receipt contains this diagnostic. It
does not extend the helper deadline or admit late EOF. The
focused live-pipe and first-use checks passed, along with scoped
Ruff and mypy. The exact Xenia development refusal is running
with the instrumentation.

Instrumented v43.1 Xenia refusal `431de61a6dbd4626bbd95792ba521b9b`
passed behavior, diagnostics and owned case cleanup, with ordinary
stdout and stderr EOF. Therefore it supplied no surviving-writer
observation. The original outer development reservation remained
unresolved; explicit `cleanup --from-run` retired it without replay.
The intermittent packaged failure and Canary visual proof remain
open. An ordinary v44 build has started for that release's independent
gate rather than repeating the successful instrumented legacy leaf.

Ordinary v44 build `c715a468463f492ba55a1edabf964f7c` passed
local inventory and retained stock-base preservation verification.
The maintained runner started cold delivery and fresh packaged
`all` on Wolf. It is the only active native run. The five existing
device-free inherited-writer checks passed with the shared census
changes. No restart or retirement was requested.

Packaged v44 aggregate `513110636674487f8c2bb857f45d6341`
reached all 105 cases: 91 passed, 12 await visual review, and two
failed with complete owned cleanup. The failures were ordinary
DuckStation OpenGL and its pre-chord-death refusal. Both original
container journals recorded a dispatcher argument-read error before
final probe publication. The exact failing kernel sample was not
retained. The focused production discovery correction checks
`PF_EXITING` on the same original start tick; it still refuses
malformed live arguments. The 24 discovery and production tick
tests passed, along with scoped Ruff and mypy. A two-case v44
development replay and the original visual reviews are running.

Development run `438a87a7561949f39328467b7d41f99d` passed both
formerly failing DuckStation OpenGL behaviors, diagnostics, and case
cleanup. The pre-chord case retained the declared launcher-exited
transition. The outer snapshot reservation did not retire inside
the run; explicit `cleanup --from-run` completed without replay.
This was not installed-image proof, so a corrected v44 build is
in progress for the two exact packaged leaves. All six Canary
first-use operations in the original v44 aggregate reached both
stream EOFs; the intermittent legacy failure remains distinct.

Corrected ordinary v44 build `b1106c71570d406bbcfef1dbc7830b44`
passed local inventory and retained stock-base verification.
The maintained runner started cold delivery and exact packaged
replays of both DuckStation OpenGL failures. No Wolf restart or
image retirement was requested.

All 12 saved visual reviews composed as `passed` on original v44
build `c715a468463f492ba55a1edabf964f7c`: four frontend cases, six
MrBoom cases, one xemu case, and Canary. This is original-build
evidence, not a passing aggregate on the corrected build.

Corrected v44 packaged run `16838ab39546409385d4857939cddf57`
passed `duckstation/opengl` and
`duckstation/opengl/refusal/pre-chord-death` with passing behavior,
diagnostics, case cleanup and complete session cleanup. It used
build `b1106c71570d406bbcfef1dbc7830b44`. A fresh packaged `all`
on that build is needed for aggregate evidence; the runner cannot
combine the original and corrected build IDs into a passing matrix.

Read-only `list all` returned 105 declared rows for each release.
The completed post-fix all-files hook run passed Ruff lint/format,
mypy, Prettier, Alejandra, basedpyright, statix, deadnix and Detect
secrets. Ordinary v43.1 build `6c84d4a8b0ba4ac7abc2397e5ba4e3c8`
passed local inventory verification and retained stock-base proof.
Its manifest is under `attempt-6b50acc80a734cfdb05c2f84bd2aab09`;
no legacy upload was started while v44 holds the Wolf reservation.

Corrected v44 run `24ceb1ac227a4944a807acd18f4aef52` reached all
105 leaves: 91 passed automation, 10 awaited review, and four
failed. No leaf was blocked or not run. Every case cleanup and
the outer cleanup passed. Both original OpenGL failures passed.

- `atari2600/stella/refusal/withhold-chord` timed out in
  `emulator-startup`, before the named refusal. The last readiness
  sample had a live RetroArch process, matching Stella toplevel,
  loaded core and ready transport, but no rendered content.
- `duckstation/vulkan/refusal/wrong-window` lost its final probe.
  The exact container journal repeats `Missing or oversized
process arguments` from PID 1 despite the prior discovery fix.
  See the [process-exit investigation](../research/ticket05-v44-duckstation-process-exit.md).
- Both explicit-mode frontend cases captured the pre-action frame
  and then reported `BrokenPipeError`. Root keyboard inspection
  subsequently failed in Docker. The 720p120 container journal
  contains PID 1's `expected one kernel event device`, which is
  emitted by the exact sysfs event-child lookup. The 1080p60
  journal has no matching runtime refusal. Do not assume the same
  cause without the source-holder evidence.

The maintained runner started exact legacy packaged
`xenia/canary` and `xenia/canary/refusal/pre-chord-death` on
`6c84d4a8b0ba4ac7abc2397e5ba4e3c8` after v44 cleanup was verified.

The ten corrected v44 capture sets show the expected frontend,
MrBoom, xemu and Canary transitions. The saved reviewer refused
to reopen them. The Vulkan child's report names the missing
final probe as its original failure. Its run context instead
names the later `collect` deadline, with a settled subprocess
receipt. The saved reducer cannot match that context failure to
the original row and refuses the shared parent rather than
admitting incomplete ownership proof. No corrected-build visual
receipt was published. Preserve the primary scenario failure in
both records and bind secondary collection evidence explicitly;
do not waive the shared-parent check or rewrite the original run.

Legacy packaged run `cbe03e17b13c4be09722d755aafa1540` settled
cleanup. Ordinary Canary passed automation but its before frames
show a boot splash, so no visual receipt was written. The
pre-chord-death case reproduced stderr still open after helper
exit zero. The kernel poll confirmed no hangup; the census filled
with departed process rows before identifying a writer. See the
[Canary pipe investigation](../research/ticket05-v43-canary-first-use-pipe.md).

The scanner now skips departed processes without spending the
receipt's row quota. The real-pipe regression failed before the
change and passed after it. Five inherited-writer controls and
scoped Ruff lint/format and mypy passed. This does not fix the
open pipe. A new legacy build is in progress for another exact
refusal after the active four-leaf v44 replay releases Wolf.

Exact v44 replay `46a03eedb5e148b99085f7576be524f6` passed
behavior, diagnostics and cleanup for all four leaves on build
`b1106c71570d406bbcfef1dbc7830b44`. This did not reproduce the
failures from `all`. Both frontend captures show Atari 2600,
both RetroArch menus and the raw-key transition into Main Menu.
Both frontend visual reviews were recorded. Saved `report --require`
independently passed all four on the same build. The latest legacy
build `52a3d33eaf0040b181e2b9aa7e6dbb40` passed local inventory
and stock-base verification; its exact refusal is in flight.

Legacy refusal `81336348286b44449167c7d88559afd8` passed on
`52a3d33eaf0040b181e2b9aa7e6dbb40`, with exit zero, both streams
at EOF and complete cleanup. No census fired, so the pass does
not explain the earlier open pipe. Ordinary Canary is running on
the same resident image for visual evidence. All-files hooks
passed after the scanner change.

Ordinary legacy run `5f45c0ccc9f7481fad725d8dcf69014c` passed
automation but its before/after frames show a warning screen and
an opening cinematic, not a controller response. A separate
exact media reproduction, `0b1ceaf2df474f3d9b42039f4ce35b98`,
used the existing immutable Lost Odyssey media selection. Both
phases show Press START before input and the green Sign In
dialog after it. The maintained reviewer accepted that exact
ordinary case. Saved `report --require` passed it and the exact
pre-chord refusal on build `52a3d33eaf0040b181e2b9aa7e6dbb40`.
The full legacy inventory is now running on that build with
only ordinary Canary's media supplied explicitly. This does not
substitute the v44 observations for fresh legacy execution.

Legacy `all` run `c0ecffd12ebc4e0582fd8b4fbb5a0a5f` on
`52a3d33eaf0040b181e2b9aa7e6dbb40` had 75 automated passes,
seven cases awaiting visual review, one failure and 22
inapplicable rows. Owned cleanup completed. Every Canary
first-use helper reached both stream EOFs. The sole failure,
`xenia/canary/refusal/early-native-exit`, sent the real native
chord, but the accepted process was still alive when startup
expired. The private `before-chord` and stock forwarding start
timestamps are 26.14 seconds apart: the early control ran the
ordinary Windows/guest input sequence before sending its chord
within the 40-second startup budget. The chord receipt itself
spanned 0.31 seconds.

The early control now sends the same stock chord without running
the ordinary guest-input observation. It still requires actual
premature exit and does not extend the deadline or change the
ordinary case. Scoped Ruff lint/format, mypy and 25 lifecycle
tests passed. Installed proof is pending.

The same-image replay `6635df2166ae47db87ab18b890dcb626`
never reached the chord. Before probe startup, the exact
container's journal recorded `gow-runtime-startup: [Errno 22]
Invalid argument`. Evidence collection then lost a complete
control exchange, but owned cleanup resolved. This is distinct
from the aggregate's late chord and does not retest it.

All seven original legacy visual cases passed saved verification
on `52a3d33eaf0040b181e2b9aa7e6dbb40`. Corrected ordinary
v43.1 build `6f66bf104ea24c9f89fc7a769cba591b` passed local
inventory and retained stock-base verification. The exact
early-exit and ordinary Canary cases are running on Wolf with
their separately retained media records. No restart was required.

Corrected run `1e268b29b2964c92999eadb7c6e1e66a` passed the
exact `early-native-exit` refusal, including diagnostics and case
cleanup. It observed the pinned emulator's premature exit after
the real chord. Ordinary Canary failed separately: the revised
census proved Wine server and service processes still held stderr
open. Session cleanup completed. See the
[Canary pipe investigation](../research/ticket05-v43-canary-first-use-pipe.md).

The first-use helper now waits for an active window from the
pinned Xenia actor, before render admission. No EOF or deadline
gate was relaxed. The 25 relevant lifecycle and four first-use
and pipe-census tests passed, along with scoped Ruff and mypy.
Validate the exact legacy pair first, then use the same gate on
v44 before a fresh aggregate.

Window-gated builds `32e234ef03614c2aa453c19f05048e80` for
v43.1 and `77cf028a277643c3ae9d7e3d0fde6744` for v44 passed
local inventory and retained stock-base verification. v43.1
now holds the sole Wolf reservation for its exact pair.

Window-gated legacy run `0ebc3f60060a4b1999abc15ed06801be`
passed both helpers with exit zero and both streams at EOF.
Owned cleanup completed. The ordinary fresh and cold frames
both show Lost Odyssey's Press START prompt followed by Sign In.
The maintained saved command passed ordinary and early-exit on
`32e234ef03614c2aa453c19f05048e80`. The same exact case pair is
running on the verified window-gated v44 build.

The foreground producer now records the original scenario
failure in both the case report and run context before cleanup.
A later `collect` failure also survives as a typed case
diagnostic. The saved reducer binds that secondary failure to
its original case and cleanup operation without accepting a
failed result or bypassing ownership checks. A local case with
real subprocess streams and a controlled late collection failed
before the change and passed after it; the mismatched-case
control remained refused. The invalid-compression cleanup test
and scoped Ruff and mypy also passed. Historical v44 reports
still lack this binding; regenerate the evidence with the fix.

The focused Pulse regressions passed: both idle fallback cases
reopened with their original proof, and unhealthy infrastructure
still refused before allocation. Post-change all-files hooks,
including Detect secrets, passed.

Window-gated v44 run `12c6c1049e334ecd9d2f20cdc56e33fd`
passed both Canary cases in automation, with exit zero and
both stream EOFs for each helper and complete owned cleanup.
The ordinary visual captures show Press START to Sign In in
both phases. The fresh v44 `all` command now holds Wolf's only
reservation on `77cf028a277643c3ae9d7e3d0fde6744`, with the exact
Canary media supplied for the two focused cases. After it settles,
run the fresh legacy aggregate on its own window-gated image.

The maintained saved command passed both v44 Canary cases,
including the reviewed fresh and cold guest-response frames,
on `77cf028a277643c3ae9d7e3d0fde6744`.

Window-gated v44 `all` run `bf58769eb56546938865450e21032226`
reached all 105 leaves: 91 automated passes, ten visual cases,
and four failures, with complete cleanup. Canary passed
automation. Both explicit frontend modes repeated the keyboard
broken pipe before the root observation; the 720p120 container
journal showed `ENOENT`, without an operation or pathname. The
default frontend passed. The new saved reporter can reopen
unrelated visual leaves while keeping the original failures.

OpenGL `pre-chord-death` repeated PID 1's argv error. The
[process-exit investigation](../research/ticket05-v44-duckstation-process-exit.md)
also identified a live exec window. Empty argv now defers the
whole stock discovery pass; truncation and malformed nonempty
argv still refuse. Both regression variants failed before the
change. The 26 discovery and production-hook tests passed,
with Ruff and mypy. The wider stock lifecycle file passed 79
tests and failed one unrelated stale keyboard fixture that
patches removed `_bits`.

Stella `wrong-window` never recorded its intentional fault.
Its retained screenshot visibly shows scores, ships, and terrain
around an otherwise black playfield. The vertical crop excluded
all of that content. The revised crop still excludes side
bezels and outer borders but admits a taller interior. Ten
focused tests passed, including a bezel-only refusal and the
dark-playfield regression. The actual retained Stella frame now
passes the pixel predicate. New v44 image
`3da4cec65ab9415db521bf50a77561f5` passed local inventory and
stock-base verification with both runtime changes.

Window-gated v43.1 `all` run `ca53d5506bcb497ca6006d81ed04d03e`
interrupted at `receivers/context_switch_without_shortcut_leakage`.
The exact container appeared running, then disappeared before
startup completed; its last journal error was PID 1 `EINVAL`.
The runner kept polling and attempted a final snapshot with 44 ms
left, losing the control exchange. The case cleaned up; the
outer result required explicit reconciliation. The host now
fails case startup promptly once the original running container
is independently gone. It does not assume completion when the
container has never been seen, grant input after exit, or
weaken the Pulse/ownership checks. The underlying legacy
runtime `EINVAL` remains unlocalized.

All ten original v44 visual cases passed saved `report --require`
on `77cf028a277643c3ae9d7e3d0fde6744`. This confirms the new saved
recorder admitted the original case-local secondary failure
without promoting the failing matrix. It does not close the two
missing explicit-mode frontend reviews.

Legacy `cleanup --from-run` completed without resuming the
interrupted matrix. The new host startup regression, late
collection regression and both Pulse fallback controls passed
with Ruff and mypy. The maintained runner started exact v44
replays on `3da4cec65ab9415db521bf50a77561f5`: the original
DuckStation and Stella media plus both explicit frontend modes.

Exact v44 replay `40fde6b258294d3c9f0e1e4a5746ba92` passed the
matched Stella and DuckStation refusals as well as both frontend
modes. Both explicit-mode captures show the Atari carousel, both
RetroArch menus and the keyboard action opening the Main Menu.
Saved `report --require` independently passed all four on
`3da4cec65ab9415db521bf50a77561f5`. The frontend pass did not
reproduce or explain the aggregate keyboard failure.

Legacy receiver replay `e343370ee9924b4ab37015996d0a2b3d`
passed behavior, diagnostics, owned cleanup and saved intake on
`32e234ef03614c2aa453c19f05048e80`. It did not reproduce the
startup `EINVAL`. The v44 `all` replay now runs on the corrected
build, pinned to the observed Stella and Canary media where
applicable. Legacy build `9332e146a3924a5196e7f4cd8e96c2d3`
passed local inventory and stock-base verification and is ready
for its next aggregate; its manifest is in
`attempt-b824f594568641a1b88e0083960442f4`.

Compared both read-only `list all` inventories against the spec's
exact leaves, refusal mapping, six mode recipes and 13 system
leaves, not just the totals. The ordered IDs match each of the
previous complete fresh `all` outputs (105 rows; 105 applicable
on v44 and 83 on v43.1), and each transport report retained all
eight named phases. This closes inventory coverage only, not
the requirement for both complete passing matrices.

Corrected v44 matrix `972f5aa9b1da4969b10a66b5d9b237ce` reached
all 105 cases with complete cleanup. Stella and DuckStation
passed. Only the explicit `frontend/full` resolutions failed:
93 passed automation and ten awaited visual review. The two
original host renewal intervals were about 11.45 and 12.07
seconds for a ten-second grant. The exact journals observed a
closed holder channel and a missing kernel source directory.
See the [keyboard lease investigation](../research/ticket05-v44-frontend-keyboard-lease.md).

The host now renews an already-open native full-frontend grant
between discovery and evidence collection. It does not change
the grant lifetime or overall deadline, or touch legacy terminal
withdrawal. The local controlled-clock regression reproduced
the old gap and passed with the new schedule. The two Pulse
restoration controls, scoped Ruff and mypy also passed.

Fresh legacy `all` started on `9332e146a3924a5196e7f4cd8e96c2d3`
after v44 released Wolf. The frontend fix is host-only. Use the
same v44 image to rerun all three affected full frontend recipes.
After review, explicitly compose those whole cases with the
unaffected original same-image cases. The spec permits compatible
saved-case coverage; do not replace or relabel a failed source.

Canonical reviews of the ten pending v44 cases passed saved
admission. Standalone selection of the twelve original parent-input
reports required a reader correction: an exact `parent-case-report.json`
now contributes its bound whole case only after its original owning
session is validated. It does not admit the parent session's other
cases. The read-only command passed the 102 cases outside the full
frontend recipes using their explicit original paths. Direct reader
checks preserved the exact parent case path and owner, excluded the
unselected frontend case, and refused duplicate origins and an
unbound copy. Two local saved-results controls, Ruff lint/format and
mypy passed. This result is not yet full v44 acceptance.

Exact v43.1 aggregate `006e4957a280477eb9056cc24483ef83`
on `9332e146a3924a5196e7f4cd8e96c2d3` completed with 76
automated passes, seven reviews pending, 22 inapplicable, and
no failed or not-run cases. Its cleanup was complete. The frontends
showed the Atari carousel, MrBoom showed the title and both menu
transitions, and both Canary states showed Lost Odyssey responding
to Start with Sign In. The seven canonical reviews and the 76
originals passed `report --require all`. Public receipt:
`output/tmp/ticket05-v43-current-candidate-matrix-9yLrXygK/composed-all.json`.

Exact v44 replay `251729f48bef45ebb12a8f0aefed162c` on
`3da4cec65ab9415db521bf50a77561f5` passed all three frontend
keyboard cases with settled cleanup. The captures show Atari,
populated RetroArch menus on Wayland and X11, the transition
from the carousel to Main Menu after keyboard input, and return
to EmulationStation. The first composition refused because the
frontend-only stock inspection omits files specific to other
recipes. The reader now shares the producer's inspection scope.
It compares every shared observation and allows a missing entry
only outside the selected scope. Other context and original-case
checks remain in force. `report --require all` passed all 105
with exact original/review paths and complete cleanup. Public
receipt: `output/tmp/ticket05-v44-keyboard-lease-lKbxzrMJ/composed-all.json`.
The private reader independently confirmed both full regression
gates and all contributing case paths.

The final targeted runner controls cover original stdout/stderr,
source quota and EOF (eight passes), quota/collision and real early
media refusal (ten passes), and original-context recovery and
interruption (six passes). The stock-inventory fixture now limits
its synthetic guest PID to actual guest inspection; host ownership
uses its real PID. Nineteen stock/reader/keyboard controls then
passed. The older DuckStation media fixture cannot model the
provider preflight; that fixture gap belongs to ticket 13.
The actual packaged DuckStation rows passed on both images.

The corrected xemu absence assertion passed, preserving both the
blocked aggregate result and the original no-media probe without
claiming exit coverage. `pre-commit run --all-files` passed all
nine hooks on the final implementation and fixtures. No Wolf
restart, image rebuild, publication or physical client acceptance
was required for these checks.

### Repaired 43.1 packaged Xenia startup follow-up

The strict composed report for build `376a2b52ccc34f64a63071c631dd7296`
failed `xenia/canary`. The first retained failure is a guest OS error during
fresh startup, before the Wine actor was pinned and with 25.5 seconds left
in preparation. The checkpoint omitted the detailed original exception.
The later collection deadline followed an already missing final report;
the last helper itself returned zero and both streams reached EOF.

Resume by retaining the original failure in the existing bounded private
checkpoint before teardown. Compare the prior passing and failing exact
saved media on the same repaired image and settings, without rerolling.
The prior pass used different media, so the current evidence cannot
attribute the failure to the image or the selected disc. Private evidence:
`/tmp/g13-repaired-43.JMJ9KRJu/`; no failed original was rewritten.

### 2026-12-15 15:33 UTC

The runtime now keeps the probe's original structured exception in the
existing owner-only `failure` and `cleanup-start` observations. These files
remain incomplete. A missing final report remains a failure even when
the coordinator collects the checkpoints and removes owned state.

Two focused controls first failed at the missing `original_failure` key.
After the change, ten controls passed: five fresh-Xenia lease refusals, three
final-report loss/refusal cases, completed-owner collection with a final
report, and fresh/cold checkpoint exclusivity. The shared coordinator control
retained the original startup `OSError` with `EIO` and its exact message and
operand after a different teardown error and a refused final write. The
copies stayed `0600`; the operand was absent from the selected log and public
summary. Fresh-Xenia checkpoints also kept the safe lease cause without
including the lease path or contents. Scoped Ruff lint/format and mypy passed.

No original was rewritten. Build `376a2b52ccc34f64a63071c631dd7296` still
has its original failed Xenia result and cannot emit the newly added field.
The source fix neither identifies the startup cause nor qualifies a new
candidate. Installed proof requires an authorized candidate with the change.
For a cause comparison, admit the two original media records without
rewriting them and hold the candidate and settings fixed, as above. No
deadlines, acceptance predicates, or review rules changed.

### Legacy container exit before runtime readiness

Build `4460bedb242f4c3b926db5370f4d5dcc` passed 82 of 83 applicable
packaged cases. In the failed NES early-native-exit case, the first
startup snapshot showed the supervisor and input worker but no runtime
entrypoint. Same-image passing NES snapshots included the entrypoint.
The child disappeared before media selection or deliberate exit input.
The later missing Pulse inspection correctly refused preservation; it
does not explain the startup exit. Independent cleanup confirmed absence
without changing the failed original.

Resume after the active v44 Wolf window. Keep the exact candidate,
selector, saved selection and settings. Capture bounded private raw
container output and its terminal Docker state before maintained cleanup,
independently of whether the runtime publishes a manifest. Do not use a
live inspect's exit code or a cleanup helper's exit as the program status.
Private comparison and receipts: `/tmp/g13-final-43.cioT8oPV/`.

### 2026-12-15 17:48 UTC

The one matched follow-up passed its intended NES fault and original
cleanup. Independently confirmed absence and strict composition brought
43.1 to 83 passing of 83 applicable cases. The private observer stopped
before attaching, so the earlier startup exit remains unexplained. No
further 43.1 run is planned. See
[ticket 13's exact reports and capture limits](13-duckstation-provider.md#2026-12-15-1748-utc).
