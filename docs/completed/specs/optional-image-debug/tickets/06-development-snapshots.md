# 06: Stage coherent local and remote development snapshots

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Extract one maintained runtime/assets/scenario input manifest from `Build.stage_runtime` for both development staging and packaging. Stage once into a fresh owner-only run directory, freeze it and mount read-only locally or upload through existing structured SSH operations before remote creation.

Required inputs are ticket05's manifest, owned run context, dispatcher, case adapters and failure/cleanup contract, plus an exact compatible ordinary image. Preserve stock-share.tar, image-selection.json, bridge.env, compiled native-parent/support artifacts and dependency closure; never cover the complete mixed installation root with today's incomplete source stage.

Validate explicit selection/interpreter/layout/dependency interfaces and directly compare the bounded compiled source/header/build inputs before reusing image binaries. Describe source/build/revision without project hashes. Changed/unknown compiled inputs require an explicitly built compatible artifact; no implicit build. Exclude private settings, Git, venvs/caches, archives, unrelated diagnostics and media. See [staging constraints](../research/implementation-boundaries.md#coherent-staging-must-not-hide-image-provided-runtime-data).

Ticket 05 supplied the maintained
runner. The exact compatible ordinary image passed the local and SSH
development workflows, including outer settlement. The original failed run
and the independent recovery records remain unchanged. Ticket 17 can use the
settlement evidence below; it still owns its separate acceptance.

Explicit interrupted SSH cleanup accepts an opt-in deadline and otherwise
preserves the saved call limit and ordinary retention behavior. The
[original-context cleanup](#2026-12-15-0657-utc) removed the reservation,
uploaded snapshot and local workspace or independently confirmed their absence.
The [separate root handoff](#2026-12-15-0717-utc) verified non-use and emptiness
before removing the original SSH admin root and its empty `test-runs` parent.
Do not repeat that cleanup. The fresh run left its separately allocated admin
root with only an empty `test-runs` directory; neither is leased staging.
All nine final hooks passed after the host correction and SSH run.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contracts: [development snapshot and compatibility](../spec.md#development-snapshot-and-compatibility-contract) and [owned interruption recovery](../spec.md#isolation-prerequisites-and-interruption).

- [x] Packaging and development use one maintained runtime-input manifest. One invocation freezes one owner-only source set before upload or container creation; every read-only override is from that same set.
- [x] A real changed scenario completed the local development workflow on the same compatible ordinary image with no rebuild, full-image delivery or registry operation. The [recorded local pass](#progress) is not remote or packaged proof.
- [x] A changed scenario runs through the maintained SSH path on the same compatible image and retains required case evidence without rebuild, full delivery or registry effects. Verify outer settlement separately; a passed inner case alone is not a passed invocation.
- [x] The SSH workflow completes owned settlement. Original-context recovery joins the original allocation and upload records, checks active/stopped binds and reference visibility, and retires only safely reconciled resources with fresh authority. Unknown containing ancestry protects the original root and local workspace.
- [x] Image-provided `stock-share.tar`, `bridge.env`, `image-selection.json`, dependency closure and compatible compiled support stay visible without binding over the whole mixed installation root.
- [x] Changed or unavailable declared compiled source/header/build inputs reject binary reuse before launch without invoking an implicit build.
- [x] Wrong selection/interpreter/layout/dependency inputs and mixed snapshot mounts refuse before launch. Git, secrets, caches, venvs, archives, unrelated diagnostics and media are not staged.
- [x] Path ownership, containment and upload completeness hold when staging or transfer fails. Reconciliation cannot adopt replacement pins to retire original resources.
- [x] Packaged admission rejects actual development-code mounts; development results retain explicit override attribution and cannot qualify the packaged image.
- [x] Focused producer/consumer fixtures and the local and SSH workflows exercise these boundaries. Operator documentation describes staged inputs, preserved image files and cleanup limits.

## Blocked by

- [05: Cut over to the shared foreground integration command](05-shared-integration-runner.md)

## Progress

### 2026-12-06 05:14 UTC

Coordinator crash-recovery inventory: `host/build.py::Build.stage_runtime` currently stages runtime Python only (not host modules), runtime assets, input assets, license,44-only native-parent source, and generated bridge/selection files. `Build.package` separately calls `windows_support.stage_first_use` and records its compiled export. Extract the common manifest across these real boundaries; development staging must preserve image-provided generated/compiled data and must not invoke that compiler implicitly. Existing `tests/integration/local/test_build_boundaries.py` exercises staging/selection permissions and selected native sources. This is static inventory, not snapshot compatibility or local/remote execution proof. Resume after ticket05's verified interface handoff and a compatible ordinary image, then demonstrate a changed source set through the maintained workflow.

### 2026-12-06 09:21 UTC

Pre-code inspection consumed the actual ticket05 functional-core output:62 cases passed in25.13 seconds. LSP located `Build.stage_runtime` and its two staging-test callers. It currently copies runtime assets, the complete runtime Python package, direct input fixtures, license and selected native-parent sources, then adds generated bridge/selection files. Packaging separately compiles first-use support. This is not a complete `/opt/gow-full-x86` replacement.

The implementation will share that allowlist with packaging, preserve mixed image paths, compare bounded compiled/dependency inputs directly and refuse unknown compatibility. Public test seams are fresh snapshot creation/admission, generated mount validation and structured remote upload/retirement with real filesystem fixtures. Tests will use controlled source trees, not concurrently changing runtime modules. The installed dispatcher remains ticket09's file;06 supplies its execution-mode guard. Host hook edits await ticket05's direct ownership handoff. Docker and SSH remain unauthorized, so actual image comparison and changed MrBoom execution are not yet evidenced.

### 2026-12-06 09:56 UTC

The shared `host/runtime_inputs.py` manifest now feeds `Build.stage_runtime` and development staging. New source owners freeze complete runtime/assets/scenarios and generate precise readonly project mounts. They preserve seed, selection/bridge bindings, closure and compiled directories. Structured uploads are exclusively allocated, bounded, frozen before create and protected by actual running/stopped bind consumers. CLI/session, lower system and parent-consumer hooks retain explicit development attribution; packaged mode rejects actual code shadows.

Controlled filesystem/protocol proof passed17 tests in0.17 seconds. These fixtures cover fresh independent snapshots, permissions, changed/unknown interfaces, owned header mismatch, source escapes/exclusions, upload freeze/completeness, stopped-consumer preservation and actual mount/parent-mode refusal. A further complete server mount-set fixture is now added but not yet run. No fixture is an installed/native acceptance claim.

Bounded real Docker inspection of existing ordinary44 established its actual stock Python, unchanged mixed layout and SHARE presence. All18 owned pointer C/header/build inputs match directly. Offline Nix evaluation resolves the same intrinsic selected util-linux output, and its actual image binding exists. Missing newer `runtime-inputs.json` alone does not reject this image or trigger a build. Initial attempts exposed a `Path.open` API error and an overbroad README comparison; both were corrected, and subsequent direct compatibility admission succeeded. Inspection containers were removed normally; no image build, full delivery or registry action ran.

The source-level host handoff is integrated, but a real coherent source stage is waiting for ticket09's final runtime-source handoff. Next run the controlled complete-mount fixture and affected caller checks after source owners settle, then use an actual selected changed system scenario or shipped MrBoom case on this unchanged compatible image. Preserve development versus packaged limits and settle actual consumers before returning the resource window. Global hooks and intended packaged/native acceptance remain coordinator gates.

### 2026-12-06 10:29 UTC

The latest focused source proof passed22 cases in0.78 seconds. Review found three concrete defects, now fixed: failed multi-file uploads could leave unrecorded files; X11 parent cases unnecessarily required the Wayland native receiver; and inspection-container cleanup could replace the original failure. Uploads now prevalidate their complete batch against byte/file/path limits, persist an fsynced entered checkpoint before writes, refuse further upload/freeze after an unsettled batch, and reconcile the physical file set/bytes before freezing. A real first-write/second-exclusive-create collision proves this refusal and safe subsequent retirement. Canonical bind aliases and unavailable sources also protect snapshots. The backend-specific compiled-input/artifact requirements now live in the shared manifest; selected44 receiver project-license staging is included there too.

The installed development guard is frozen and released to08. Its mount-table read is bounded and packaged admission checks actual code shadows. Source-only Docker/Nix inspection retains bounded original process output; the primary inspection failure survives failed nonforce removal. Offline Nix evaluation now explicitly disables import-from-derivation and unsafe native evaluation. Those final Nix-option additions have not been exercised. No global static/hooks pass is claimed; earlier LSP diagnostics exposed formatting/complexity warnings, and the coordinator still owes the integrated source gate.

No real coherent application snapshot has run locally or remotely.06 returned all Docker/SSH resources to08 with no active jobs, uploaded staging or consuming containers. Inspection containers were removed normally. Ticket09 and13 have now released their guest source; this no longer blocks snapshot creation once the resource window returns.

Exact continuation:

- Implement `--target local` through the same checked payload, `Operations`, bounded exchange and `NativeSession`, without localhost SSH, SSH credentials or another runner. The agreed next effect grant is only a fresh root-owned0700 `/tmp/gow-native-<32hex>` namespace and device-free system case using the same compatible resident ordinary image. Bind target kind, actual OS machine identity and original namespace inode/owner token in durable context. No local transport module, CLI flag or root operation exists yet.
- 05 owns recovery admission for the agreed `local_namespace` record: exact root/run ID, private owner token, image/build, machine ID and original device/inode/UID/GID/mode pin. Preserve an unresolved original pin rather than inventing cleanup authority. Native integration/preparation were returned to the coordinator; `SystemReceiptFix` temporarily owns native remote/payload error-receipt and capability corrections before the local-root dispatch/loader hooks can land.
- Preserve13's provider-command protocol and migrate the shared provider settlement caller to its final API. Unresolved observer settlement must retain original partial bytes privately, mark interruption and never claim settled. Preserve14 replay bindings,15 health references and16 saved-result/review arguments.
- Run the focused snapshot tests and affected build/transport/caller checks after the source batch. Then stage one actual changed installed scenario once, execute/collect/settle locally and over the configured SSH target on a compatible unchanged image, and prove actual owned bind non-use before retirement. Keep every original acceptance checkbox unchecked until its complete promised behavior is observed.

### 2026-12-06 11:01 UTC

The local target now uses the same checked operations, bounded exchange and
native session as SSH. It executes the fixed checked helper with the qualified
virtualenv interpreter's lexical path, without localhost SSH or SSH credentials.
Each invocation commits its exact namespace plan before exclusive root allocation,
then durably records the returned root-owned0700 device/inode/owner/mode and
owner-marker pin before Docker/state effects. Root cleanup requires the original
pin/token and fresh complete bind/mount non-use. A lost allocation response
remains unresolved rather than becoming authority from a fresh stat.

Target kind, exact target, observed local machine identity and namespace context
now survive configuration, outer/case foreground contexts and explicit recovery.
Current saved contexts use schema2; missing or unknown target records refuse.
The retained SSH route has explicit transport attributes and the same loader,
request, delivery and observer protocol. Operator examples describe the local
device-free boundary and do not remove session prerequisites from other cases.

Focused local/helper, immutable-context, snapshot and real filesystem recovery
checks passed37 cases in2.03 seconds at
`/tmp/g06local-final.q4tEN0/{stdout,stderr,exit}`. Affected staging/preparation
callers passed8 cases in3.23 seconds at
`/tmp/g06callers-final.3chu4O/{stdout,stderr,exit}`. An obsolete coverage-summary
assertion was migrated to the current empty-inventory/nonacceptance/settled-cleanup
contract. Actual offline Nix evaluation with import-from-derivation and unsafe
native evaluation disabled passed at `/tmp/g06safe-eval.1HpQWO/{stdout,stderr,exit}`.
The first new context roundtrip fixture failed because it skipped real JSON
serialization; the corrected fixture exercises serialized arrays, not Python
tuples. Narrow LSP observation still reports existing/shared static warnings;
no global static or hook pass is claimed.

The coordinator has granted the next isolated local/SSH device-free window after
08/09 settlement. No root namespace, source snapshot execution or SSH upload has
yet run. Actual staging waits for09's bridge-parser fix,12's final guest freeze,
the fast-Wine child correction and13's combined caller receipt. Use the existing
ordinary44 `f58012b517ef…`, build `2e989c66fbe74d0c8a4310c89adbd660`,
for the same changed `system/userdata-lifecycle` scenario locally and over the
configured SSH target, without rebuilding or delivering the image. Retain
development attribution, protected-asset observations and actual cleanup proof.

### 2026-12-06 11:36 UTC

The first actual local invocation failed before a case ran:
`/tmp/g06-local-stage.Cm8ukx/command`, exit2. Its namespace pin was committed,
but the original exception was not retained in the stalled foreground context.
Inspection found0644 compatibility JSON and0755 nested directories inside the
strict private artifact history. Frozen source permissions also cannot share
that history. The private evidence policy was not relaxed.

Compatibility inputs now use0700 directories and0600 exclusive writes.
Immutable source staging uses a separate pinned0700 `/tmp/gow-development-*`
workspace, recorded before copying and removed after source retirement.
If original-history publication fails, an independent owner-only emergency
record preserves the primary cause separately from publication/finalization
errors. Explicit recovery accepts a new `--output` history rather than writing
through a damaged original tree. Three real filesystem/publisher regressions
passed in1.58 seconds at `/tmp/g06-publication-final.ipR0lK`.

The first original namespace was independently reconciled using its saved pin,
fresh local authority and fresh bind/mount non-use. Maintained cleanup completed
with exit0 at `/tmp/g06-local-settle.g8p2Fl`; original evidence stayed unchanged.
This did not promote that failed invocation into acceptance.

The next local invocation exercised the actual coherent development workflow on
the same unchanged ordinary44 `f58012b517ef…` image without build or image delivery.
It failed the system case, but preparation, evidence and all cleanup passed.
Fresh stock population, repeat initialization/user preservation and preexisting
library checks passed. The final application-context substep failed because the
selected stock image has no `/usr/bin/true`;09 owns the selected-interpreter
correction. Raw command/report/evidence are under
`/tmp/g06-local-stage-fixed.IzZpBS`, run `c1f13c58b48848a4b498de06b69cc556`.
The snapshot was `0d8ffa14c4e447fa8d8d804350bc9577`, explicitly development,
with packaged acceptance false. Caller UID, sudo-root identity and application
identity were distinct and observed. Uploaded source, local workspace,
case/container/state and the original local namespace were all settled and
removed through maintained checks.

The09/12 capture barrier was released immediately afterward. No remote attempt
has duplicated this known failure. Resume after09's corrected guest freeze and
04's bounded host format/caller handback, then run the same corrected scenario
locally and over configured SSH on this unchanged image. A passing whole
development case on both targets, final focused checks and broader coordinator
gates remain unmet; no native-global or new packaged-image qualification is
claimed.

### 2026-12-06 11:50 UTC

The returned04 host checkpoint and corrected09 guest freeze were exercised with
41 focused local-target, snapshot and recovery tests, all passing in4.94 seconds
at `/tmp/g06-focused-current.cEjxCy`. The fixed local helper also independently
observed the previous original namespace absent, checked fresh container binds
and mount non-use, and settled its read-only request:
`/tmp/g06-namespace-inspect.b2XX1y`, exit0. Its inspect endpoint requires the
original namespace pin and never allocates or deletes a root. Unknown,
replacement or unpinned namespace contexts refuse observation authority.

A third actual local development invocation on the same unchanged ordinary44
image completed in26.22 seconds at `/tmp/g06-local-stage-complete.T6C8Bf`,
run `bf020c5d7e3f4fb0815077184a3cf3c7`. It again passed fresh stock population,
repeat preservation and preexisting libraries. The application identity child
observed UID/GID1000, no-new-privileges, zero effective capabilities, home/cwd
and umask022. The relocated launcher then exited1 because its child import
context could not find `batocera_gow`;771 original stderr bytes were retained
without omission. This is a failed case, not development acceptance.09 has the
exact raw operation evidence for a child-context correction.

Diagnostics and evidence were complete; container, state, uploaded snapshot,
local workspace and original namespace cleanup all passed. The final mutable
foreground context has no outstanding owned requests. No remote invocation has
repeated this known failure, and no image build or delivery was performed.
Local/SSH passing-case proof and coordinator-wide acceptance remain outstanding.

### 2026-12-06 12:59 UTC

Coordinator recovered the completed worker's missing final handoff from its raw records. `/tmp/g06-all-source-ready.kTz9Rk/{ruff,types,tests}.stdout` shows full owned Ruff success, strict mypy success for four source files, and70 passed with two opt-in root controls skipped in10.33seconds. The separately authorized real-root command `GOW_LOCAL_ROOT_CHECKPOINT_TEST=1 .venv/bin/python -m pytest -q tests/integration/local/test_native_local_root_recovery.py` passed both controls in2.29seconds; original stdout and command are `/tmp/g06-real-root-controls.XRuD6E/{stdout,command}`. Those controls exercise post-reply checkpoint/deadline failure, original-pin adoption and fresh independent reconciliation, not a passing development case.

The latest actual maintained local command is retained at `/tmp/g06-local-positive.S65xqc/command`. Its stdout reports run `f782547319984279a07f5add742bb0db` failed and its exit record is1. It ran `system/userdata-lifecycle` in development mode on the unchanged ordinary44 image. Fresh/repeated userdata and preexisting-library checks passed; the application child then exited0 with complete original context output, but the fixture compared configured HOME `/userdata/system` with the imported account-home constant `/home/retro` and raised `Actual application home/cwd differs`. Cwd was `/opt/gow-full-x86`, and the resolved userdata home pointed into the owned preexisting-state fixture. The standalone direct-exec/adoption tail was not credited. No configured-SSH invocation repeated this known failure.

The worker explicitly settled and removed every owned root, snapshot, workspace, state and container, reported no active Docker/SSH jobs or native consumers, and returned its resource lease.11's source/compiled capture barrier and17's publisher schema2 window were released.11 now holds the compiler lease. Fresh09 AppContextParity must preserve configured lexical/resolved home and cwd checks, then a fresh06 worker must obtain coherent source and resource authority for positive local and SSH execution. Earlier failures, raw facts and unmet acceptance remain unchanged.

### 2026-12-06 19:15 UTC

The corrected local development case passed through the maintained CLI and NativeSession on unchanged ordinary44 image `f58012b517ef…`, original build `2e989c66fbe74d0c8a4310c89adbd660`. The selected original build/stock manifests and runtime remain under the original attempt. Exact command and original stdout/stderr are `/tmp/g06-local-fixed.mDaHw9/{command,stdout,stderr,exit}`; run `56fde5877c134677a2be5d5ce121013c` exited0. Its common report records behavior, diagnostics and cleanup passed, complete evidence and `packaged_acceptance: false`.

StockPython3.14.5 observed appUID/GID1000, groups1000, capabilities0, no-new-privileges1, umask022, lexical HOME `/userdata/system` resolving to the trusted active preexisting fixture, and cwd `/opt/gow-full-x86`. Actual direct execution from that home retained matching interpreter/context and production adoption/reaping completed. Fresh SHARE population, repeated user preservation and preexisting libraries passed. Compatibility retained seed/generated/dependency/native support without a build or full-image delivery. The immutable development snapshot was `052f41b414184835862d6fd1f797a53b`.

The first new local attempt remained failed because its fresh phase list was aliased and later acquired repeat observations.09 fixed the producer snapshot without weakening its strict final-marker consumer. Original failed run `da16aeee606f4982b5be5e826957fcc2` and diagnostics remain at `/tmp/g06-local-live.UFHT4o`. Independent collection then exposed06's exact-key recovery mismatch with actual `frozen` and `remote_runtime` fields. Recovery now admits only the original record or the complete strict upload pair bound to the original target/root/reservation/snapshot. Nine filesystem/reconciliation cases passed in1.60seconds at `/tmp/g06-upload-recovery.hpIjkD`; malformed, missing, nonboolean, foreign and unknown metadata still refuse.17 subsequently integrated its separately owned retention hook.

Configured SSH did not execute the system case. Its first maintained invocation exited2 at `image_preflight` with original `OSError` errno7, argument list too long. Raw command/context/report are under `/tmp/g06-ssh-live.szhOvA`, run `a8c500b13b0f40ae95a5443661a3edb6`. Read-only construction measured the actual checked SSH command's largest argument at146265bytes.17 owns a maintained framing correction; no private launcher or reduced source bundle substitutes for it.

Every attempted container/state/snapshot/workspace was settled and removed. The corrected local namespace was independently absent. The SSH namespace had no native allocation; its original root-owned0700 device/inode pin was rechecked before ordinary empty-directory removal, followed by observed absence and complete exit0/EOF. All failed originals remain unchanged. Source barriers were released for17's correction; Main retains06's serial lease pending corrected SSH proof. No build, image transfer, registry action, external Windows observer or Wolf mutation ran. Passing development mechanics do not qualify a newly packaged image, and broader coordinator gates remain unverified.

### 2026-12-06 19:31 UTC

The configured SSH development case passed through maintained framing, upload, installed dispatcher, typed evidence and case cleanup on the same unchanged f580 image. The outer invocation still failed during uploaded-source retirement. Exact command/raw records are `/tmp/g06-ssh-fixed.YhSoHj`; original run `23dec434048846a7a7a68e219a46381c` exited1. Its child `b2fc1a59c75c4deca69106b4d147eb5e` reports the system case passed with complete diagnostics, removed container/state and matching actual stockPython/app/direct-exec/reaping observations. This is development evidence only.

Original finalization preserved `FileNotFoundError` errno2 from strict resolution of an unrelated preexisting Docker bind source. The uploaded snapshot `366799a411d6463e80a002e0ebd28c66`, reservation and local workspace remain pinned and retained. No missing source was skipped, no production path was recreated, and the overall failure was not relabeled.17's bounded stdin-framed checked-source correction fixed the earlier E2BIG transport boundary without reducing its source bundle.

The snapshot retirement API now supports a fixed full-visibility observer checked before permission changes and immediately before removal, with original snapshot inode revalidation between checks. The generic strict bind default and vanished-alias refusal remain. Seven focused real-filesystem/maintained-scanner controls passed in0.98seconds at `/tmp/g06-snapshot-nonuse.BnLKCH`; complete unrelated absence differs from live/deleted-alias backing, partial visibility and a new consumer between checks.17 has taken full ownership of this caller, NativeRemote helper and affected tests for coherent integration and final source proof.06 retains actual cleanup/execution authority.

Next, obtain17's coherent rootfix proof/barrier, independently reconcile and clean the original failed SSH context through maintained `cleanup --from-run` with fresh output and authorization, and establish actual snapshot/reservation/workspace/root absence. Only then may a fresh corrected SSH invocation establish whole-invocation success. The source barrier was released while the rootfix lands; the resource lease remains06. All original failures and private artifacts are preserved.

### 2026-12-06 19:45 UTC

Maintained independent cleanup removed the original SSH reservation and uploaded snapshot with the new complete snapshot-only reference observer. This is actual remote cleanup, not a rerun or a promotion of the failed outer run. `/tmp/g06-ssh-original-cleanup.6Q3Tfk` retains its command, raw output and reconciliation report. The command exited1 because its separate local workspace cleanup rejected the host's valid Docker `nsfs` entry, whose kernel-object root is `net:[4026531840]`, not a filesystem path.

The recovery parser now represents structurally valid `nsfs` roots as opaque. It still requires canonical absolute mountpoints and filesystem paths, and protects unknown grammar, an opaque primary filesystem or a matching-device ambiguity. All51 recovery cases passed in14.03seconds at `/tmp/g06-nsfs-recovery.25nIR1`, including the original paired-upload cases and new valid/unrelated versus malformed/overlapping namespace controls.

The original remote allocation is now absent, but its unchanged context correctly retains the original request and authority. Source inspection found that repeating cleanup would unconditionally open that now-absent home before reaching removal.17 owns safe already-absent reconciliation using original root/parent pins and fresh complete non-use. No blind cleanup retry or case repetition ran. The original local workspace remains pinned and retained until that coherent correction permits the whole original cleanup to settle.

Main reassigned local Docker/build effects to08 while these host-only corrections land.06 retains original SSH reconciliation and guarded workspace cleanup only, not new cases, snapshots or local containers. Source barriers were released for17's correction; final positive whole-SSH invocation and actual resource handback remain outstanding.

### 2026-12-06 20:03 UTC

The next maintained original-context cleanup still refused safely. `/tmp/g06-ssh-reconciled.qMEdWO` retains the exact command, exit1 and independent reconciliation report. The native helper reached its new absent-state boundary but rejected an original capability mismatch; the local workspace remained protected rather than being removed after an unresolved remote assessment.

Direct comparison identified the two legitimate resource epochs. The original allocation envelope has no development snapshot or mounts; the same original owned finalization request has the subsequently frozen snapshot and34 mounts. All original allocation pins remain identical, the original remote machine identity is retained, and an original freeze observation independently records the uploaded snapshot pin.17 is correcting this producer/consumer binding using those separate original facts, without rewriting the allocation envelope, weakening ownership or observing a fresh grant into authority.

A separate bounded read-only SSH observation confirmed the original root pin unchanged, the original reservation absent, and its parent identity matching the saved allocation pin. That observation did not mutate resources or replace original authority. Main has additionally held new snapshots/cases for shared guest/caller lint cleanup.06 continues only original-resource reconciliation once17 supplies its coherent endpoint/host/signature proof and barrier; all actual failed cleanup records remain failed.

### 2026-12-06 20:29 UTC

The latest actual cleanup remained blocked at `Original uploaded snapshot identity cannot be replaced`. Exact command, original error and complete reconciliation records remain under `/tmp/g06-ssh-settled.tWWrRS`, report `c070ee5097e1401bae810980e1b59c1f`. The actual allocation envelope legitimately already contains the matching original freeze pin while its earlier development fields remain empty. A proposed equality correction is not sufficient evidence: fresh17 RetirementReviewFixes now owns the complete public allocation/upload/freeze/first-retirement/repeated-reconciliation regression and four independent-review blockers. No further cleanup or case ran.

All useful proof and precise producer shapes were handed to that fresh owner. Whole local development passed at `/tmp/g06-local-fixed.mDaHw9`; actual SSH guest/case passed at `/tmp/g06-ssh-fixed.YhSoHj`, but its outer finalization and later incomplete cleanup attempts remain failed. Owned recovery source proof passed51 cases after the nsfs correction. No whole-project gate, current packaged acceptance or whole-SSH invocation success is claimed.

There are no active06 jobs, containers or case-state resources. Fresh original-pin observation established the remote reservation/upload absent. The original root `/tmp/gow-native-fce244dd951844808c3fd9b231da9f10` remains with its saved authority, and local workspace `/tmp/gow-development-p2by9v9c` is still present and pinned. These are protected leftovers, not completed resource handback. The original context and `/tmp/g06-ssh-fixed.YhSoHj/root-pin.json` retain their exact identities. Local Docker/build authority is08's; the coordinator retains scheduling of original SSH reconciliation.

Resume with a fresh coherent17 proof/barrier and independently owned `cleanup --from-run` output against the unchanged original context. After maintained cleanup reports complete, verify original local workspace/snapshot absence and perform only pin-checked empty-directory removal of the SSH root. Do not repeat the guest merely to obtain cleanup. Only after that settlement and Main's new grant/current guest freeze may one fresh positive whole-SSH invocation close the remaining mechanics proof. Earlier failed originals must remain unchanged.

### 2026-12-06 20:55 UTC

The fresh independent cleanup failed safely before local deletion. The corrected allocation/upload epoch guards admitted the unchanged original context, but actual remote process visibility failed with `ProcessLookupError` errno3. No guest case was repeated and no new source snapshot was created. The exact maintained command and raw records are `/tmp/g06-original-cleanup-final.oy4ckezw/{command,stdout,stderr,exit}`, exit1, independent report `57c5dc73393f40ac80cf968ce939cf70`.

The command was `cleanup --from-run /tmp/g06-ssh-fixed.YhSoHj/evidence/23dec434048846a7a7a68e219a46381c --target ssh --env-file .env --host-root /tmp/gow-native-fce244dd951844808c3fd9b231da9f10 --native-authorized-target ops@192.168.10.55 --native-authorized-root /tmp/gow-native-fce244dd951844808c3fd9b231da9f10 --authorize-native --output /tmp/g06-original-cleanup-final.oy4ckezw/evidence`, through `.venv/bin/python -m batocera_gow.host.native_integration` with ordinary child umask0022 and private0700/0600 artifacts.

`image_remove_state` preserved the original absent-reservation `FileNotFoundError` beneath `Original absent state still has protected or unknown resource use`. The actual helper received its payload, exited1 and settled with both pipe EOFs and no timeout. The independent report durably retained `reconciliation-resources.json` before the local workspace boundary; that boundary refused because remote reconciliation was incomplete. Twenty-six original context/report/command/raw files across the original SSH attempt and three failed cleanup histories remained byte-identical.

A separate maintained read-only `retention_inspect` using the same original allocation and post-upload records returned `complete:false` with `original resource visibility incomplete: ProcessLookupError errno=3`. Its request, response, process facts and original stdio are retained in the same proof directory. This is unknown visibility, not established non-use. Source inspection identifies unwrapped proc-backed inode observations as a candidate cause; it does not establish which disappearing actor triggered the actual error.17 owns the correction and regression proof. No blind cleanup retry or bypass ran.

Fresh independent SSH observation matched the original machine, root `2050:633:0:0:700` and parent `2050:635:0:0:711`, then proved both original reservation and uploaded snapshot absent, exit0. Local workspace `/tmp/gow-development-p2by9v9c` and snapshot `366799a411d6463e80a002e0ebd28c66` remain present with their exact original device/inode/type/UID/GID pins. The SSH admin root was not removed because whole cleanup did not complete. These protected leftovers prevent a settled resource handback.

All06 commands have ended and their SSH helpers settled; this attempt created no container, case state, build or image transfer and changed no source. The earlier whole local pass remains valid, while whole SSH development success remains unmet. The coordinator receives the serial lease and source barrier with the protected original resources explicitly outstanding. After17 supplies a coherent actual-failure fix and focused proof, independently settle the unchanged original context in another fresh private report, verify absence, remove only the original pin-checked empty SSH root, and only then use a new authorized root/context for one positive whole SSH invocation. No packaged or global acceptance is claimed.

### 2026-12-06 21:24 UTC

The host-only static cleanup extracts input-fixture enumeration and frozen-mount admission into private helpers, names existing upload path/marker limits, and exposes the existing checked upload receipt through `SnapshotUpload.checked`. The native-helper owner is migrating its callers without an alias. The original manifest order, layout, compatibility inputs, upload bytes and retirement/non-use checks remain unchanged. The generated-upload regression retains its separate allocation and post-upload epochs, with repeated reconciliation moved into a focused test helper.

Final static checks await the shared scanner owner's coordinated public `scan_local` cutover for the existing synthetic-kernel test callback. No behavioral tests, source snapshot, Docker/SSH action, build, image delivery or registry effect ran in this static tranche. The earlier actual local pass, failed SSH finalization and protected original root/workspace remain unchanged. Actual cleanup and a fresh whole SSH invocation still require the coordinator's separate coherent-source and authority handoff.

### 2026-12-06 21:27 UTC

The static tranche now passes Ruff ALL and check-format for all three owned files. The coordinated shared scanner cutover uses `scan_local` in both the real synthetic-kernel callback and its native-helper monkeypatch target; the upload receipt uses `checked` without an old-name shim.

Strict mypy checked the three owned files plus Build, development-image inspection, development-snapshot admission, NativeRemote and parent-input caller context. It reported no errors in the owned files, but the combined check failed on `parent_input_remote.py:636`: `contextlib.closing` received an `Iterator` annotation that does not guarantee `close`. The coordinator owns routing that separate caller correction. These bounded static commands completed in3.09 seconds; no behavioral tests or runtime effects ran. This result does not freeze all host source, settle protected original resources or establish whole SSH development success. Resume actual operations only after the remaining host handoffs and a fresh coordinator grant.

### 2026-12-06 22:09 UTC

The independently authorized original-context cleanup failed safely again, exit1. No whole SSH development invocation ran. The exact maintained command, original stdout/stderr, timestamps and private report are under `/tmp/g06-original-cleanup-procrace.3k7gds16`; report `871d53adcb684ccaa088a4df7be9622e` remains `incomplete`. The command began at22:07:36.672403UTC and ended at22:07:43.966198UTC:

```text
.venv/bin/python -m batocera_gow.host.native_integration cleanup --from-run /tmp/g06-ssh-fixed.YhSoHj/evidence/23dec434048846a7a7a68e219a46381c --target ssh --env-file .env --host-root /tmp/gow-native-fce244dd951844808c3fd9b231da9f10 --native-authorized-target ops@192.168.10.55 --native-authorized-root /tmp/gow-native-fce244dd951844808c3fd9b231da9f10 --authorize-native --output /tmp/g06-original-cleanup-procrace.3k7gds16/evidence
```

`image_remove_state` retained the original absent-reservation `FileNotFoundError` errno2 beneath `Original absent state still has protected or unknown resource use`. Its helper received the payload, exited1 and settled with both pipe EOFs, no timeout and supervisor exit0. Remote reconciliation therefore remained incomplete; the separate local workspace boundary correctly refused deletion. The original failed outer invocation was not promoted by any earlier passing case.

A separate maintained read-only `retention_inspect`, using the saved original allocation/upload authority, identified the concrete current unknown. `reference inode visibility` raised `ProcessLookupError`, errno3, strerror `No such process`, at `/proc/678586/root/proc/507/fdinfo`. The outer scanning process was `/proc/678586`, with original device/inode/start identity `[23,20346305,42481925]`. The evidence does not establish disappearance of that outer process or the lifetime of the nested proc actor. `readonly-retention-result.json` preserves these exact operands, exception and the separate mount-visibility event at `/proc/678334/mountinfo`, errno22, including its original identity and recorded disappearance disposition. The read-only helper itself received the payload, exited0 and settled with both EOFs; this is successful diagnostic acquisition, not complete non-use or cleanup. Original request, response, raw bytes, process facts and invocation are retained privately alongside the failed cleanup.

Fresh independent read-only SSH observation matched machine `eef6b1d643234aca9a9fad005def5147`, original root `2050:633:0:0:700` and original `test-runs` parent `2050:635:0:0:711`, then observed the reservation and uploaded snapshot absent, exit0. No missing directory was recreated. Local workspace `/tmp/gow-development-p2by9v9c` and snapshot `366799a411d6463e80a002e0ebd28c66` remain present with their exact original pins `[2049,7630086,16384,1001,1000]` and `[2049,7630042,16384,1001,1000]`, both0700. They remain protected. The SSH admin root was not removed because complete fresh non-use and whole cleanup were not established.

The26 explicitly listed bounded original command/raw/context/report/pin records remained byte-identical; six additional records from the latest failed cleanup also remained byte-identical. `original-record-comparisons.json` names every comparison, and `originals-unchanged.json` records zero changes. This is a bounded byte comparison, not a source/media hash walk. Evidence directories/files retain0700/0600 and actual child commands used ordinary umask0022.

All06 commands and SSH helpers have ended. No new root, reservation, upload, container, case state, build, image delivery, registry, Wolf or local-container action occurred, and no product source changed. Main accepted the source/resource barrier return and is dispatching a fresh17 correctness worker for nested-proc lifetime attribution. Do not retry, remove the root or run a new case until that correction and fresh authority arrive. The existing local whole pass remains valid; whole SSH success, final ticket checks and independent spec gates remain unmet. Status stays In progress.

### 2026-12-06 22:43 UTC

The fresh independent original-context cleanup failed, exit1, before local deletion. No development case ran. Exact command, original stdout/stderr, timestamps and reconciliation report `0d82682e3f414e96974981c65c6ef5fb` are under `/tmp/g06-original-cleanup-current.wcrv8m9m`. The maintained command used `.venv/bin/python -m batocera_gow.host.native_integration cleanup --from-run /tmp/g06-ssh-fixed.YhSoHj/evidence/23dec434048846a7a7a68e219a46381c --target ssh --env-file .env --host-root /tmp/gow-native-fce244dd951844808c3fd9b231da9f10 --native-authorized-target ops@192.168.10.55 --native-authorized-root /tmp/gow-native-fce244dd951844808c3fd9b231da9f10 --authorize-native --output /tmp/g06-original-cleanup-current.wcrv8m9m/evidence`.

`image_remove_state` retained `NativeError: Native operation deadline expired`, with the original absent-reservation `FileNotFoundError` errno2 as its cause. The helper received its payload, exited1 and settled with both pipe EOFs,877 original stdout bytes, zero stderr bytes, no transport timeout and supervisor exit0. The invocation ran from22:40:48.335491 to22:41:04.007379UTC,15.671888 seconds. Its recorded host-monotonic transport budget was15 seconds; the maintained remote helper also installs a15-second SIGALRM. `saved-timing-stage-facts.json` records those separate facts. The actual failure names `image_remove_state`, but not the interrupted inner phase, syscall or stack. The cleanup checkpoint is `owned-resources-observed`, with `local_cleanup_started:false`; no finer completed remote phase or exact helper elapsed time was recorded. No scanner-cost cause is inferred.

Fresh bounded read-only SSH observation matched original machine `eef6b1d643234aca9a9fad005def5147`, root `2050:633:0:0:700` and parent `2050:635:0:0:711`, then observed the original reservation and upload absent, exit0. It did not establish complete non-use. Original local workspace `/tmp/gow-development-p2by9v9c` and snapshot `366799a411d6463e80a002e0ebd28c66` remain present with matching original pins `[2049,7630086,16384,1001,1000]` and `[2049,7630042,16384,1001,1000]`, both0700. No missing directory was recreated and the SSH root was not removed.

All32 explicitly bounded original command/raw/context/report/pin files remained byte-identical. `final-original-byte-comparisons.json` records each comparison and zero changes. Private proof directories/files are0700/0600; actual child commands used umask0022. Every command and helper settled. No source edit, repeated scan, new root, case, container, build, image transfer, registry or service effect occurred. The earlier failed invocation and cleanup histories remain failed; the whole local pass remains valid, but whole SSH success is still unmet.

Main accepted the new deadline failure and the source/runtime barrier return with the protected leftovers recorded in `resource-handoff.json`. Main will route a source investigation and scaled causal measurement to a fresh17 owner without extending the deadline or repeating the slow actual scan. After that correction and fresh authority, independently settle the unchanged original context first. Only complete cleanup and original-pin empty-root removal permit a new whole SSH development invocation. No packaged-image, whole-ticket or global acceptance is claimed.

### 2026-12-06 22:57 UTC

The independently authorized original-context cleanup failed, exit1, after the bounded scanner correction. Its report `619f9ef611aa4b7ebf384ea6880d7cfd` remains incomplete. Exact command, original stdout/stderr, timestamps, transport output and private reconciliation records are under `/tmp/g06-original-cleanup-budget.gl2rexuu`. The maintained command was:

```text
.venv/bin/python -m batocera_gow.host.native_integration cleanup --from-run /tmp/g06-ssh-fixed.YhSoHj/evidence/23dec434048846a7a7a68e219a46381c --target ssh --env-file .env --host-root /tmp/gow-native-fce244dd951844808c3fd9b231da9f10 --native-authorized-target ops@192.168.10.55 --native-authorized-root /tmp/gow-native-fce244dd951844808c3fd9b231da9f10 --authorize-native --output /tmp/g06-original-cleanup-budget.gl2rexuu/evidence
```

`image_remove_state` returned `NativeError: Original absent state still has protected or unknown resource use`, retaining the original absent-reservation `FileNotFoundError` errno2. The command elapsed14.352237seconds. The helper received its payload, exited1 and settled with both pipe EOFs,913 original stdout bytes, zero stderr bytes, no transport timeout and supervisor exit0. Its saved error does not identify the inner inspection result, protected reference or visibility failure. No deadline interruption or interrupted stack was observed in this attempt. The previous timeout's inner location remains unknown; this result does not establish its cause or full-host budget compliance.

`reconciliation-resources.json` was retained before the separate local boundary, with `local_cleanup_started:false`. The workspace correctly remained protected. Fresh bounded local inode observations match the original workspace pin `[2049,7630086,16384,1001,1000]` and snapshot pin `[2049,7630042,16384,1001,1000]`, both0700, at `/tmp/gow-development-p2by9v9c` and its `development-366799a411d6463e80a002e0ebd28c66` child. The SSH root `/tmp/gow-native-fce244dd951844808c3fd9b231da9f10` was not removed. Its original authority remains `/tmp/g06-ssh-fixed.YhSoHj/root-pin.json`; no new root/parent observation was adopted as authority. Remote reservation/upload absence was last independently observed in the preceding attempt and was not separately re-observed after this failure.

All44 explicitly bounded original records remained byte-identical: the existing32-file comparison list plus six records from each of the two latest failed cleanup histories. `original-byte-comparisons.json` names every comparison and records zero changes. The new evidence directories/files are0700/0600, and the actual child used ordinary umask0022. `actual-failure-facts.json` and `resource-handoff.json` retain settlement, missing inner facts and protected resource pins. All owned commands and helpers have ended.

No repeat, additional read-only full scan, new case/root/snapshot/container, image build/delivery, registry, service or source change occurred. Main accepted the stop and source/runtime barrier return. Next,17 must preserve the actual retention-inspection result at the `image_remove_state` refusal boundary before it is discarded, prove that correction, and return coherent source for a separately authorized original cleanup. Only complete settlement and original-pin empty-root removal permit one fresh whole SSH development invocation. The earlier whole local pass remains valid; whole SSH success, packaged-image acceptance and global gates remain unmet. Status stays In progress.

### 2026-12-06 23:31 UTC

The remaining development static findings are resolved without changing behavior. Snapshot admission now separates layout/interpreter inspection and compiled-artifact admission into private helpers. Existing compatibility comparisons, ELF header limits, snapshot identities, immutable mounts and development/nonacceptance attribution remain unchanged. Host child qualification retains the same interpreter/import/cwd and ordinary umask checks. Existing packaging fixtures extract support preparation and preservation assertions without dropping assertions or adding cases.

Configured Ruff ALL and format checks passed for `development_snapshot.py`, `development_consumers.py`, `development_dependencies.py`, `execution_context.py` and `test_build_boundaries.py`. Strict mypy passed those five files with Build, NativePreparation, RuntimeInputs, qualification checks and the direct snapshot/integration-command fixtures, eleven files total. The coordinator approved two local rule exceptions: explicit independent snapshot-creation arguments and the established malformed-mount `ValueError` contract.

No behavioral tests, Docker/SSH operations, builds, image transfers, registry actions or cleanup ran. The original protected root/workspace and failed historical records remain untouched. Status stays In progress. Main must integrate the remaining source handoffs and run its acceptance gates before separately authorizing original-context settlement or another whole SSH development invocation.

### 2026-12-07 00:30 UTC

The independently authorized original-context cleanup failed safely, exit1, before local deletion. No new development case ran. The maintained command, original output, timestamps and report `71d274f532f94c4997deb2c01ee976c0` are retained under `/tmp/g06-original-cleanup-journal.9reblxaa`. It used `.venv/bin/python -m batocera_gow.host.native_integration cleanup --from-run /tmp/g06-ssh-fixed.YhSoHj/evidence/23dec434048846a7a7a68e219a46381c`, explicit native authorization, the same SSH target/root and qualified `.env` key, ordinary child umask0022 and fresh private0700/0600 output. It began at00:28:52.602258UTC and ended at00:29:06.656678UTC,14.054420seconds.

The new private operation journal preserved the already-obtained inner refusal without a diagnostic rescan. `image_remove_state` retained `NativeError: Original absent state still has protected or unknown resource use` and its original absent-reservation `FileNotFoundError` errno2 cause. Its `retention_inspect` result is `complete:false`, protected by incomplete reference visibility. The actual error is `ProcessLookupError` errno3, strerror `No such process`, at `/proc/678586/root/proc/507/fdinfo`, associated with outer process `/proc/678586` and original identity `[23,20346305,42481925]`. A separate visibility event records `/proc/678334/mountinfo`, errno22, original identity `[23,20346288,42481428]`, with disposition `disappeared`. These obtained facts do not establish which nested actor disappeared or grant non-use. The settled-staging inspection was not reached; no deadline interruption or interrupted frames were observed.

The helper received its payload, exited1 and settled with both pipe EOFs,1866 original stdout bytes, zero stderr bytes, no transport timeout and supervisor exit0. Original operation/process output remains in the report's private child directory; `actual-failure-facts.json` extracts the refusal and transport facts. `reconciliation-resources.json` records phase `owned-resources-observed` and `local_cleanup_started:false`. The separate workspace boundary correctly refused deletion after incomplete remote reconciliation.

A bounded read-only SSH identity/absence observation then matched the original machine, root `2050:633:0:0:700` and original `test-runs` parent `2050:635:0:0:711`, and observed the original reservation/upload absent, exit0. It performed no reference scan and adopted no fresh pin as authority. The root was not removed. Local workspace `/tmp/gow-development-p2by9v9c` and snapshot `366799a411d6463e80a002e0ebd28c66` remain present,0700, with exact original pins `[2049,7630086,16384,1001,1000]` and `[2049,7630042,16384,1001,1000]`.

All44 records in the known bounded comparison list and six additional records from the latest failed cleanup history remained byte-identical,50 comparisons total. `original-byte-comparisons.json`, `fresh-absence-facts.json`, `fresh-local-pins.json`, `private-permissions.json` and `resource-handoff.json` retain the exact comparison and authority frame. No source/stock/media hash walk, retry, extra full scan, root removal, new root/snapshot/case/container, build, image transfer, registry or service action ran. All owned commands/helpers ended and source/runtime/job authority returned to Main immediately upon failure.

Main received the concrete visibility blocker for a fresh17 owner. No source correction is owned by this operational worker. After corrected proof and a fresh grant, independently settle the unchanged original context before original-pin empty-root removal or any new whole SSH invocation. The earlier whole local pass remains valid; whole SSH success, packaged acceptance and global native proof remain unmet. Status remains In progress.

### 2026-12-13 21:18 UTC

Original-context recovery is still incomplete. Before effects, the selected
SSH settings resolved to the same authorized target and credential selection
as the original run. The read-only preflight matched the original machine,
root and reservation-parent pins and observed the reservation/upload absent.
The local workspace and frozen snapshot matched their original pins; their
filesystem and fresh private evidence path had space and inodes. This was not
the large local build admission checked by ticket 14. The original allocation
had no development mounts; the original upload epoch had the same allocation
pins, a separately observed snapshot pin and 34 read-only sources below its
one frozen `runtime` path. The recovery did not adopt fresh authority.

The maintained `cleanup --from-run` used the exact original saved context and
target/root, the explicitly selected debug-off settings file and fresh private
output. The first attempt exited 1 in 16.094 seconds, with the helper's
deadline interruption in `Path.read_text` inside `_proc_reference_parent`.
The scanner now compares freshly read table bytes before decoding, and an
empty table refuses before forming an actor-root-qualified reference. The
scaled kernel-table control preserved all 257 reads per actor; its median was
43.03 ms before and 38.85 ms after. The [visibility record](../research/chrooted-proc-reference-visibility.md)
gives the acquisition limits and the rejected polling shortcut.

The single separately authorized check after that change also exited 1, in
16.069 seconds. Its helper hit the same existing deadline in
`_proc_reference_parent`, now in `Path.read_bytes` during descriptor ancestry.
In both reports `image_remove_state` preserved the original absent-reservation
errno 2, the helper returned its payload and exited 1 with both EOFs, and the
local cleanup checkpoint remained unentered. Neither was a transport timeout.
The raw-byte change does not close the Wolf deadline. Both original commands,
reports and settled transport facts are private under
`/tmp/g06-exact-settlement.Go3PpUBe`, reports
`e55eb6ffd2f64edf8e85c89b76db7b24` and `74afb7dd7d554c41a5d5c50ef87fd0f1`.
The 62 bounded prior records were byte-identical after the second check.

The original pinned local workspace/snapshot remain present. The original
remote root was not removed, and no new case, snapshot, root, build, image
delivery, registry or service operation ran. Earlier whole local development
on f580 remains verified. The older SSH case retains its successful inner
behavior, diagnostics, container and state teardown, not a passing outer
invocation. Nothing here qualifies a packaged image.

The shared observer/reference selection passed 220 cases with three existing
opt-in skips. The separately scoped exact-staging review found a checkout
could silently omit a native input before comparing compiled bytes. Use the
packaged runtime manifest's native footprint in both directions; older
compatible native images retain the same mixed layout via bounded direct
inventory from their exact image, without a new manifest or build. Neither
path binds over SHARE, bridge/selection metadata, compiled support or the
dependency closure. This admission change does not alter original cleanup and
was not a basis for another Wolf attempt.

### 2026-12-13 21:24 UTC

The native input regression passed with a fixture built through the shared
stager, then a changed, deleted or added header. An independent legacy
Docker-wire fixture admitted intact inputs and refused a deleted checkout
header even when the exact image could not supply `runtime-inputs.json`.
The unchanged older-image route copies only bounded native input bytes into
the private compatibility view; it does not rebuild, deliver or change
image contents. This does not verify f580 again on either target.

The broader selected staging/build/recovery and Windows-support run passed
62 cases. After extracting the new admission guard, the affected selection
passed 12 cases and strict mypy passed the staging code and direct caller.
The tests exercised the qualified producer and reducer seams without new
Docker, SSH or service effects. [Operator instructions](../../../../../tests/README.md#coherent-development-snapshots)
describe the staged inputs, mixed image paths and cleanup limits. The
host-side verification does not close either SSH acceptance item.

The 18 current native-parent compiler inputs matched both the retained f580
build stage and the original selected-image compatibility bytes directly.
The original pointer binary's AMD64 ELF header and the unchanged dependency
declaration were retained. The local success still applies as historical
development mechanics; this comparison does not assert that a Docker image
was newly inspected or run.

The first all-files check after the source change was not a pass. A concurrent
planning edit was detected during Basedpyright, which reported no diagnostics,
and the controller stopped at 45 seconds while Detect secrets was still
running. Seven hooks had separately passed. Main froze planning edits for one
independent final check. Ticket 14's independent build-space blocker remains
outside this resident-source workflow.

### 2026-12-13 21:29 UTC

The final `pre-commit run --all-files` passed all nine hooks in 140.12
seconds with no hook modifications. The command and output are retained
with the private proof. Ticket 06 remains blocked on original SSH
settlement and a passing whole SSH development invocation. The next
authorized cleanup must use the original pins after a verified reference
acquisition correction, not repeat the current source against the same
deadline.

### 2026-12-14 02:27 UTC

The reference scanner is unchanged. In a private local mount namespace,
one real actor holding 256 `/dev/null` descriptors caused 257 actual kernel
table reads per pass. Five passes at 30 rows had a median of 82.01 ms. A real
chroot with a disjoint procfs root/cwd and empty actor table still concealed
an originally pinned ordinary bind ancestor; the scanner refused. A rename
and restore changed the intervening table while leaving its endpoints
identical and never firing `POLLPRI`. Batching reads behind those checks is
not equivalent to a fresh observation.

`statx` plus `statmount` identified the actual proc mount and its containing
mount despite the empty table. An owned directory walk recovered the original
ordinary inode during the live chroot, including through a rename and an
overmount. The overmounted path still rendered identically, but reopening it
gave a different mount ID. The same walk failed with `ESRCH` after the inner
task exited, though the outer actor stayed live. In the same namespace a
separate `O_PATH` reopen of the exact proc mount root, verified by unique
mount ID and mount-root attribute, found the original ordinary parent after
the inner task died. That proof rejected stale names and overmounts. In a
foreign namespace an owned observer child returned its namespace-root handle
while the parent observer stayed outside. The same exact-mount reopen found
the original ordinary parent without an unchrooted target sibling. Scanner
integration, equivalent intervening-view refusal and strict fallback when
namespace access or kernel queries fail are unverified.

The focused `test_output_references.py` selection passed 46 cases, including
the existing changed-view and original-lifetime controls. No Wolf operation,
original resource cleanup, deadline change or acceptance promotion occurred.
The [research record](../research/chrooted-proc-reference-visibility.md#follow-up-kernel-backed-local-controls-and-a-targeted-query)
gives the next scanner-boundary experiment. Both original SSH settlement
and a passing whole SSH invocation remain unverified.

### 2026-12-14 02:56 UTC

The local scanner-boundary prototype found the original ordinary bind
ancestor after the inner proc task exited. It refused the containing rename,
early and late overmounts, and an inventory slot redirected to a second
live actor. Injected namespace `EPERM` and query `ENOSYS` returned to the
unchanged strict path. All cases still refused incomplete actor visibility;
there was no new non-use result.

An unrelated real mount rename changed the intervening table without
changing the exact mount query or reopen. A separate non-proc character
device predicate retained direct and ordinary ancestry checks and found the
protected ordinary alias in a real bind control. It cut fresh reads from
263 to 7 per pass on 256 `/dev/null` descriptors, but missed a transient
malformed table that the maintained scanner rejected. Neither route is
deployable as a replacement for the current reads. The
[research record](../research/chrooted-proc-reference-visibility.md#follow-up-exact-mount-proof-at-the-scanners-inode-boundary)
retains the fixture, output and remaining proof requirements.

Production behavior, deadline and acceptance are unchanged. No Wolf or
original-resource action ran. Original SSH settlement and a fresh passing
whole SSH invocation remain blocked.

### 2026-12-14 03:05 UTC

The bounded local measurement did not produce a usable acquisition change.
With one actor holding 256 `/dev/null` descriptors and one proc descriptor,
all readers made 264 fresh byte observations plus one text inventory read.
The 34-row scanner median was 70.02 ms with `Path.read_bytes()` and
69.08 ms with direct `FileIO.readall()`. Fixed requests of 4 to 64 KiB
gained less than 1% in the full-table read timings. They also changed
which renamed rows were returned when a real mountpoint spelling changed
inside a multi-read acquisition. Empty and intervening-view controls
preserved scanner refusal. Denied, zombie and reaped proc reads preserved
their original error facts at the acquisition boundary.

The [research record](../research/chrooted-proc-reference-visibility.md#follow-up-fresh-full-table-reads-at-the-existing-boundaries)
retains both table sizes, method, limits and private traces. Neither the
scanner nor its deadline changed. The recovery CLI uses the original
15-second call budget, not the separate 90-second cleanup budget as its
per-call limit. An override for this recovery or a partition with renewed
time must be reviewed as a contract change; no numeric increase was measured.
No Wolf or original-resource action ran. Original settlement and a passing
whole SSH invocation remain blocked.

### 2026-12-14 03:58 UTC

No scanner fallback landed. In private local namespaces a fresh
observer found the protected ordinary inode outside a live actor's
empty proc chroot and observed an intervening unrelated rename. But
joining after an overmount of `/` yielded one plausible row where
an independent census found 37. In a separate control the observer
had the complete actor table, yet a mapped hard link with the same
path, device and inode reopened under the wrong ordinary parent.
Its true mount was in a third namespace, held after its source task
was reaped. The scanner preserved strict refusal. The local
`map_files` magic-link follow and descendant `setns` each refused
with `EPERM`.

The one authorized Wolf follow-up pinned the same terminal actor and
original authority before and after a single mapping observation.
Following that map with `O_PATH` and joining its exact mount ID to
the actor's pinned namespace succeeded. This did not check the other
mappings or `setns`, run a scan or change resources. The
[research record](../research/chrooted-proc-reference-visibility.md#one-exact-wolf-mapping-was-accessible)
separates local permission, target capability and the remaining
whole-actor proof. Keep the scanner, deadline, original protected
resources and acceptance outcomes unchanged.

### 2026-12-14 04:32 UTC

A bounded local check followed one mapping through `map_files` with
`O_PATH` via the existing sudo route. The full local prototype then
refused at `unsupported observer rows` in its intended no-use control.
The worker ended before validating complete ancestry. This adds a local
capability observation, not a safe alternative scan. Production code,
the original Wolf resources and the acceptance boxes are unchanged.

### 2026-12-14 05:09 UTC

The initial prototype failure above was superseded by a later local
receipt: three no-use controls completed, and the hidden-pin control
protected the original ordinary ancestor. The foreign-reference run
refused at the descriptor check, before it tested the mapping. An
ordinary local temporary-file control verified that Python duplicates
the mapping descriptor by default and that `trackfd=False` leaves the
mapping readable without retaining the duplicate. Complete mapping
and changed-view proof is still missing. No production edit or Wolf
operation ran.

### 2026-12-14 05:17 UTC

The saved `attribution` run exited 1 at the foreign-map assertion.
Its last row is an absolute regular file at `fd/8`; there is no
mapping-only, detached, changed-view, replacement or ordinary-actor
pass in that receipt. The three 488–529 ms no-use samples each covered
one stopped fixture actor, not the target inventory. Static review
also found the adapter adds a mount table read before ordinary-actor
dispatch. Do not carry that adapter into production.

The retained exact-image local report has `status: passed` and
`cleanup_complete: true`. The SSH child has those same fields with
complete evidence, but its outer report is failed with incomplete
cleanup. The first explicit cleanup did settle the remote reservation;
its own report remained incomplete at the local workspace. The later
settled-transport refusal never entered local cleanup. Use the
existing fixtures and operator documentation for staging and recovery
mechanics; these artifacts do not close whole-SSH execution,
original-context settlement or the combined verification checkbox.

The maintained next step is complete non-use at the absent-state
consuming boundary, not `collect`, a saved receipt, or a retry with
the same unknown view. The successful state-only result would cover
the reservation and uploaded snapshot, not independent SSH admin
root removal. The original workspace and admin root stay protected.
See the [review and local test seams](../research/chrooted-proc-reference-visibility.md#follow-up-strict-recovery-without-namespace-attachment).
No production edit, prototype execution, test run, deadline change or
remote action occurred.

### 2026-12-14 05:26 UTC

The [saved-context recovery regression](../../../../../tests/integration/local/test_integration_recovery.py#L1101)
passed in 2.34 seconds. A real owned holder kept its nested proc cwd after
the inner task exited. Only the holder's `mountinfo` read was forced empty.
Recovery joined the original allocation and uploaded freeze after their
fixture paths were removed. The helper refused before looking up the
synthetic ancestry path. The private resource checkpoint retained
`mount visibility`, the holder's proc-directory identity and start tick,
`complete: false`, and the original absent-reservation `ENOENT`. The empty
view did not acquire an errno or deadline stack. The helper returned its
payload, exited 1 and settled with both pipe EOFs and no timeout. Cleanup
left the original context byte-identical and the local workspace and
snapshot intact, with no non-use claim.

The initial fixture requests failed before scanning, first at preflight
and then because the development upload was missing. The final setup uses
the coordinator's bounded preflight and a real owned upload and freeze.
The preceding focused selection passed all 30 companion cases: the
nested-proc provenance matrix, private retention refusals, the two
[helper alarm controls](../../../../../tests/integration/local/test_native_deadline.py#L31),
the unresolved-child workspace refusal and the original allocation/upload
epoch check. The genuine alarm recorded an interrupted stack without a
completed retention observation. Ruff lint and format checks passed for
the touched fixture and test files.

This is local process, filesystem and transport proof, not a real chroot
view or Wolf non-use proof. No production code, deadline or acceptance
status changed. The original workspace and SSH admin root stay protected.
Resume only once the live visibility gap is resolved and the complete
strict scan of the current inventory is shown to fit the existing
allowance. Actual reconciliation still needs independent review and a
fresh grant. No remote operation ran.

### 2026-12-14 06:01 UTC

`cleanup --from-run` now accepts `--recovery-timeout-seconds` for unsettled SSH
origins. The host uses the same monotonic cutoff for successive requests,
reply collection and process settlement. It leaves time for the existing
subreaper without renewing the budget. Omission preserves the saved limits and
normal diagnostic-history sweeps. Opt-in skips unrelated sweeps but keeps all
original ownership, bind and reference checks. The [operator guide](../../../../../tests/README.md)
describes the limits.

Local CLI cases exercised invalid bounds, disallowed modes, the 120-second
ceiling and a settled-origin refusal. The process fixture withheld exit after
printing valid-looking JSON; the exchange still failed and settled within the
shared cap. The saved-origin process tests passed after changing the deadline
assertion to compare both actual supervisor receipts. They show a lower
second-request budget, a genuine helper alarm and unchanged saved context,
reservation and snapshot. The omission control kept its saved call budget and
the two ordinary sweep observations. Companion empty-view, workspace and parent
recovery controls passed. Scoped Ruff, formatting and strict mypy passed.

The all-files hook run passed Ruff, formatting, mypy, Prettier, Alejandra,
Basedpyright, Statix and deadnix. The Detect Secrets step did not finish
before the 55-second command limit or a separate 60-second all-files attempt.
The same Detect Secrets hook passed on the changed files. No repository-wide
hook pass is claimed.

No target operation ran. These checks do not establish a complete strict scan
on Wolf. The original workspace and SSH admin root remain protected; the
blocked resume conditions above still apply.

### 2026-12-14 06:30 UTC

One authorized original-context SSH cleanup exited 1 (`incomplete`) in
40.726 seconds, from 06:30:07.643716504 to 06:30:48.370387844 UTC, with no
CLI stderr. It used the maintained `cleanup --from-run` command, the
repository's private QA `.env` and configured SSH identity, the saved
context `23dec434048846a7a7a68e219a46381c`, the original target and root
grant, fresh 0700/0600 evidence, and `--recovery-timeout-seconds 120`.
The command resumed no test and did not complete acceptance. The private
report ID is `1ac248636ef24734987e8141eec403ea`.

`image_remove_state` observed the absent reservation (`ENOENT`) but
refused with `Original absent state still has protected or unknown
resource use`. The state-only retention check was incomplete at `mount
visibility` for `/proc/1106177/mountinfo`, original identity
`[23,36214207,13667278]`. This refusal had no errno. The separate errno 22
event on `/proc/1105932/mountinfo` was classified as disappearance.
The helper returned its payload and exited 1. Both pipes reached EOF and
its supervisor exited 0 without a timeout. Process settlement did not
establish resource settlement or non-use.

The resource checkpoint retained both original contexts before local
cleanup. The workspace guard refused deletion because owned reconciliation
was incomplete. The saved outer context remained byte-identical, and the
local workspace and frozen snapshot still matched their exact original
pins and 0700 modes. No manual removal, new case, image delivery, restart,
or retry ran. The SSH admin root was not removed; no separate remote probe
was run to recheck it or unrelated resources. SSH settlement and whole-SSH
acceptance remain unchecked. Resolve the actor's incomplete mount view
before seeking any further cleanup grant.

### 2026-12-14 19:14 UTC

The exact lifetime from the 120-second refusal was still live when checked
at 19:12 UTC. The read-only SSH probe matched the saved machine, admin root
and reservation-parent pins before and after. `/proc/1106177` matched
`[23,36214207,13667278]` at both checks. Both fresh `mountinfo` opens
returned zero bytes with no errno, and its cwd and root still resolved to
the same proc-style `fdinfo` directory. This was not a changed-view refusal
or a timeout. There is no observed lifetime change on which to request
another cleanup. The probe exited 0 in 0.405 seconds with no stderr; its
private receipt is `/tmp/g06-latest-actor.in8rm6xc`.

The [API review and local control](../research/chrooted-proc-reference-visibility.md#follow-up-the-120-second-refusal-still-has-the-same-live-actor)
found no safe replacement for the missing containing-ancestry and reference
coverage. The scanner refused as designed; no production defect was shown
at this boundary. No production code, deadline or acceptance item changed.
No host-wide scan, prototype execution, cleanup or process action ran.
Keep the original workspace and SSH admin root pinned unless the visibility
input changes. If it does, the coordinator still needs independent review
and a new grant for one maintained recovery using the unchanged authority
and the complete current inventory.

### 2026-12-14 19:17 UTC

The same pinned lifetime was still live and belonged to `steamwebhelper`
in a Wolf Steam container, not to this test. The exact Docker cgroup and
parent identities matched at both boundaries, and the container lacked
the maintained integration owner label. The
[ownership probe](../research/chrooted-proc-reference-visibility.md#follow-up-the-blocking-actor-belongs-to-wolf-steam)
records the evidence and why Chromium's sandbox explains the earlier
empty mount view. No process action, namespace attachment, cleanup or
retry ran. Keep both original resource contexts pinned.

### 2026-12-15 06:31 UTC

With separate operator authorization, a fresh observation matched the
original PID `1106177` lifetime, Docker cgroup and original Steam container.
The maintained Wolf API returned one lobby with the UUID in the exact
container name and the matching Docker runner and Steam image. The lobby
was open and had no connected streams. One supported `lobbies/stop` POST
returned HTTP 200 and `success: true`. Subsequent observations confirmed
the exact lobby, original proc slot and original Docker container absent.
The unrelated stream inventory and Wolf service/socket identity were unchanged
across the stop. No direct process signal, force stop or restart was used.

One maintained SSH `cleanup --from-run` then used the byte-identical saved
run context, original target/root, fresh evidence and
`--recovery-timeout-seconds 120`. It exited 1 (`incomplete`) in 32.340 seconds
with no stderr. Report `fa246cce9f38480e824670ac7073dd21` records that
`image_remove_state` reached the inventory comparison after the strict scan
and refused with `Retention resource inventory changed during observation`.
The receipt does not identify the differing inventory row or field. The
helper returned its payload and settled without a timeout; that does not
establish non-use. The workspace guard refused deletion.

The private receipts are under `/tmp/g06-steam-recovery.rh5SrmHc`.
A final read-only check matched the original machine, SSH root and
reservation-parent pins and observed the reservation and uploaded snapshot
absent. The local workspace and frozen snapshot still matched their original
pins. Neither absence nor the end of the Steam workload proves non-use. No
manual root removal, retry, new case, build or delivery ran. Diagnose the
inventory comparison before seeking another grant; SSH acceptance remains
unchecked.

### 2026-12-15 06:37 UTC

The maintained socket showed no lobbies and one standalone stream for app
`134906179`. With operator authorization, one `POST /api/v1/sessions/stop`
returned HTTP 200 with `success: true`. The [pinned Wolf stream serializer](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/src/moonlight-server/events/reflectors.hpp)
exposes the internal session ID as `client_id`; the
[stop handler](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/src/moonlight-server/api/endpoints.cpp#L358-L379)
accepts it as `session_id`. The immediate readback and one-second recheck
both showed zero lobbies and zero streams. Wolf stayed active and running
with the same service invocation, main PID and socket identity. No host
signal, restart or force action ran.

After that verified change, one maintained SSH `cleanup --from-run` used
the original saved context, target and root, fresh private evidence and
`--recovery-timeout-seconds 120`. It exited 1 (`incomplete`) in 27.739 seconds
with no stderr. The report `3ea9e62d8a8640f8a5b49305cd8abcd7` records the
same `image_remove_state` refusal, `Retention resource inventory changed
during observation`, after reservation `ENOENT`. The receipt does not identify
the differing row or field. The helper returned its payload and exited 1;
both pipes reached EOF and its supervisor exited 0 without timing out.
The workspace guard refused deletion. No test resumed or passed acceptance.

Private receipts are in `/tmp/g06-quiet-wolf.ExlIsvV1`. The original run
context's SHA-256 matched before and after. The local workspace and frozen
snapshot matched their original pins. A read-only probe matched the SSH
machine, root and reservation-parent pins, and found the reservation and
uploaded snapshot absent. That is not proof of non-use. No manual removal
or additional cleanup ran. Diagnose the inventory difference before seeking
another grant; SSH acceptance remains unchecked.

### 2026-12-15 06:43 UTC

Original-context recovery now checkpoints the strict closing inventory refusal
with bounded private row IDs, exact changed field paths, row-order and shared
binding facts. Both historical receipts had only the generic refusal and the
reservation `ENOENT` cause. They do not identify the live change.

Seven focused local cases passed, including a closing snapshot with added,
missing and changed rows and an unchanged snapshot through the maintained
original-context cleanup path. The change case retained the workspace, frozen
snapshot and original run context, and published the comparison only in the
owner-private evidence channel. No inspect values or filesystem path values
appeared in the comparison; the public failure classification remained generic.
The unchanged case completed fixture cleanup without a mismatch receipt.
Targeted Ruff lint and format checks passed.

No Wolf action or SSH cleanup ran in this tranche. Target-specific acceptance
remains unchecked. After review and a new grant, use the original saved run,
target and root with fresh private output. Inspect the new reconciliation
checkpoint if recovery refuses again; do not infer a live cause from the fixture.

### 2026-12-15 06:45 UTC

One maintained SSH `cleanup --from-run` used the original saved context,
target and root, fresh owner-only output and `--recovery-timeout-seconds 120`.
It exited 1 (`incomplete`) in 26.295 seconds with no stderr. The absent
reservation produced `ENOENT`; `image_remove_state` then refused with
`Retention resource inventory changed during observation`. The helper
returned its payload and exited 1. Both pipes reached EOF and its
supervisor exited 0 without a timeout.

The owner-private reconciliation checkpoint retained both original contexts
before the workspace guard refused deletion. Its comparison reports no
added or missing container rows, no change to container row order and no
change to the shared binding. It lists 16 changed rows and reached its
reporting limit. Every reported field is inside the top-level `Mounts`
array: `Type`, `Source`, `Destination`, `Mode`, `RW`, `Propagation`, `Name`
or `Driver`. The checkpoint records field paths, not before and after
values, so it cannot rule out a real mount change or a difference beyond
the report limit.

[The closing check](../../../../../src/batocera_gow/host/native_remote.py#L6595-L6634)
compares the inspect arrays by index. In [Moby 27.5.1's inspect response](https://github.com/moby/moby/blob/v27.5.1/daemon/inspect.go#L74),
`Mounts` comes from [`GetMountPoints`](https://github.com/moby/moby/blob/v27.5.1/container/container_unix.go#L434-L449),
which appends entries directly from a [Go map](https://github.com/moby/moby/blob/v27.5.1/container/container.go#L89).
That makes mount order an unreliable equality check. The observed pattern
matches the [earlier Wolf order-only inventory difference](04-image-preparation.md#2026-12-07-0125-utc),
but the current receipt does not prove that order was the sole difference.

For the closing comparison, compare only the top-level `Mounts` array as
an unordered multiset of full records. Preserve every field, duplicate
count and missing versus present distinction. Keep `HostConfig.Binds`,
`HostConfig.Mounts`, all other inspect fields, row membership, and the
existing shared-binding and reference checks strict. Verify locally that
an exact permutation passes, while a changed field, added or missing mount,
changed duplicate count or incomplete view still refuses. No production
change was made in this run.

Private receipts are under `/tmp/g06-inventory-recovery.amjECScA`. The
original run context is byte-identical, and the local workspace and frozen
snapshot still match their original pins. The refusal did not remove the
SSH admin root. No separate remote probe, manual removal, retry or new case
ran. Neither non-use nor SSH acceptance is established.

### 2026-12-15 06:57 UTC

One maintained SSH `cleanup --from-run` completed with exit 0 in 29.105
seconds and no stderr. It used saved run `23dec434048846a7a7a68e219a46381c`,
the original SSH target and root authority, fresh 0700/0600 evidence and
`--recovery-timeout-seconds 120`. Report `b69db597f06e470ea4b4240237e5a5bf`
marked the image reservation and development workspace cleaned, with no
publication failures. The resource checkpoint preserved both saved
contexts before local cleanup. The workspace result records
`non_use_verified: true` and `snapshot_retired: true`.

The strict closing inventory check accepted the live observation with
only permutations of complete top-level Docker `Mounts` records ignored.
All other inventory, shared binding, ownership and reference checks stayed
strict. This establishes non-use for the recovered resources in this run;
it does not prove the earlier receipt contained only order changes.

Post-run checks found the original local workspace and frozen snapshot
absent. A read-only SSH probe matched the original machine, admin-root
and reservation-parent pins and confirmed the reservation and uploaded
snapshot absent. The SSH admin root is still present and pinned. Direct byte
comparisons found the original outer and case contexts and reports, the
allocation record and the snapshot record unchanged.

The source verification passed all 13
[recovery checkpoint cases](../../../../../tests/integration/local/test_integration_recovery.py#L1218)
and all 6 retention failure cases. The coordinator's
`pre-commit run --all-files` passed all nine hooks. No manual root removal,
retry, new case, build or delivery ran. The report records
`test_execution_resumed: false` and `acceptance_complete: false`.
Leave SSH acceptance unchecked until the separate root handoff and a
fresh whole SSH development invocation pass.

### 2026-12-15 07:17 UTC

The authorized Wolf root handoff verified machine identity, original root
`2050:633:0:0:700` and original `test-runs` parent `2050:635:0:0:711`.
The parent was empty and the only root entry. A complete scan checked
all 75 running/stopped Docker rows, mounts and kernel references and found
no users of either pinned directory. The closing inventory differed only
in top-level `Mounts` order. Two pin-checked nonrecursive `rmdir` operations
removed the empty parent and root; the original path was absent afterward.
The original reservation, uploaded source, local snapshot and workspace
remain absent, and all six original records compared byte-identical.

The preflight also found the same order-only difference in back-to-back
Docker inspections. The live `image_development_retire` guard, unlike saved
recovery, still compared the arrays by index. The frozen-upload regression
first reproduced that refusal, then passed after live retirement reused
the strict inventory comparison. Both non-use scans, ownership pins and
shared-binding checks stayed in force. Six targeted snapshot tests and
scoped Ruff lint/format passed. Main reviewed the correction before the
separate root removal and fresh case.

One maintained SSH development run `5df0e6965410469e867a86f46966dcb0`
exited 0 in 89.421 seconds with no stderr. It reused exact ordinary v44
image `sha256:f58012b517efb2a5e7e4a4d271689d2d7b7a49d3d448450884c9c911fac35410`,
build `2e989c66fbe74d0c8a4310c89adbd660`. A one-byte image envelope ruled
out delivery. The explicit 85-second call limit fit both strict scans
within the unchanged 90-second cleanup phase, without changing startup
or scenario limits. No image build, transfer, registry, Wolf restart,
catalogue change or unrelated cleanup ran.

Case `cbf90fb13fb346ddb208d3bd9a3427f9` passed fresh SHARE population,
repeat user preservation and preexisting libraries under stock Python
3.14.5. It retained the application-context and production adoption/reaping
observations, complete required diagnostics, actor settlement and final
container/state cleanup. One frozen development snapshot
`a525ab1fbe5d4fdb9ef1bd3913ab38d8` supplied 36 read-only mounts without
shadowing the mixed image root. The original passing local development run
`56fde5877c134677a2be5d5ce121013c` remains valid; neither run qualifies a
packaged image.

The outer report separately passed with evidence and cleanup complete.
Snapshot retirement and reservation removal both returned a payload,
exit 0 and EOF on both streams, with the helper settled and no timeout.
The local context records snapshot retirement and workspace removal, with
no outstanding requests. Independent readback found the case container,
case state, reservation, uploaded snapshot and local snapshot/workspace
absent. The fresh admin root remains intentionally, with only the empty
original `test-runs` parent. Protected Docker container state and mounts,
image/tag inventory, networks and volumes, Wolf service/socket and
configuration directory metadata, and lobby/session inventories matched the opening
observation. Private commands, reports and comparisons are retained under
`/tmp/g06-ssh-development.bp7mw1ee`.

### 2026-12-15 07:21 UTC

All nine hooks passed in the final `pre-commit run --all-files`, without
modifying files. The command, raw output and exit 0 are in
`/tmp/g06-ssh-development.bp7mw1ee/final-gate.*`. Final review confirmed
that live retirement still requires both complete reference scans and checks
the original snapshot and allocation identities. Its sole behavioral change
is admitting permutations of complete top-level Docker `Mounts` records.
The prior local pass remains applicable; the correction changed no guest,
image or staging inputs and the real SSH pass exercised the changed path.
