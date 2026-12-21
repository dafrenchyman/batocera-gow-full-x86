# 18: Provide guarded manual and preflight cleanup for outputs and images

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Add thin `scripts/cleanup.sh` forwarding to maintained host cleanup. Default read-only preview covers diagnostics, staging, build-outputs and images; repeated --category selects a subset and --apply requests effects. Preview creates no locks/receipts. Apply rediscovers under appropriate existing ownership/build locks; a saved preview is not authority.

Required inputs are ticket08's exact base/dependency/image/preservation/availability records and ticket17's diagnostic/staging eligibility plus migrated retained consumers. Reuse `OutputRetention` and `ReferenceScanner` for their real build/path responsibilities; exact image retirement belongs to host resource cleanup, not an invented OutputRetention image owner.

Preserve current/last-good, per-selection current images, rollback/recovery copies, required reusable bases, active inputs and necessary release records. Inspect all running/stopped container/config/role/reference identities freshly before ordinary nonforce removal. No age/tag/prefix-only adoption, global prune, force, tag reassignment or stopping containers to manufacture eligibility. Remote effects need explicit target/root authority; caches/Nix/registry/production state/media remain excluded.

Wire the same cleanup owners into `scripts/upload-image.sh` and local integration runs. Automatically retire eligible local build outputs and diagnostics before an admitted run, pinning its selected inputs. On Wolf, an upload deletes no images unless `--retire-obsolete-images` explicitly authorizes retirement on its selected target/root. Validate fresh references and recovery roles for every exact candidate, record outcomes, and recheck actual capacity before streaming. If space remains insufficient, refuse. The uploader streams gzip without retaining a project archive; remove only its own settled scratch and retain unresolved state for explicit reconciliation. Keep Docker-owned temporary files outside project removal.

Owner: GuardedCleanupIntegration. Verified against the build and retention
records from tickets 08 and 17 using disposable filesystem, child-process and
target-protocol fixtures. The scoped acceptance, independent review and final
gate are recorded below. This does not authorize live apply, delivery, release
publication, historical output sweeps or mutation of real images.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contracts: the four-category cleanup matrix and preflight rules in [review, private storage and automatic retention](../spec.md#review-private-storage-and-automatic-retention).

- [x] Default and selected-category preview writes no files, locks or receipts and changes no local or remote resources.
- [x] Explicit `--apply` rediscovers eligibility under the owning locks for the requested categories; a saved preview is not deletion authority.
- [x] `diagnostics` honors owned registration, reviewed-success/expiry policy and required retained records without adopting unrelated diagnostics.
- [x] `staging` requires actual settled non-use, including live processes and running/stopped container binds. An interrupted run requires original-context reconciliation; cleanup never stops consumers to make deletion eligible.
- [x] `build-outputs` reuses ownership markers, allowed payloads, build locks and reference checks. It does not recursively clear `output/`.
- [x] `images` requires exact config/layers and corroborated project records, plus fresh complete container, effective configuration, rollback/recovery/base and active-use checks. Project-looking tags, unknown or foreign references and incomplete visibility never authorize deletion.
- [x] Current and last-good archives/images, required recovery bytes, reusable bases and required per-image records remain usable after publication and canonical rollover.
- [x] Intent is durable before deletion, exact identity is revalidated and ordinary nonforce Docker dependency refusal is respected. Interrupted intent, failed outcome publication, partial and deferred cleanup remain truthfully reconcilable without exposing private failure facts in the console summary.
- [x] Logical image Size is not actual reclaimed space. Local defaults stay local; remote effects require explicit fresh target/root authority, with no force, prune, tag reassignment or unrelated deletion.
- [x] Valid upload preflight reclaims only eligible local output and protects its selected build and required records.
- [x] Valid local integration-run preflight reclaims only eligible local output while protecting active inputs and evidence. Invalid invocations and read-only commands do not clean up.
- [x] Without `--retire-obsolete-images`, upload never deletes remote images.
- [x] With the flag and matching Wolf authority, guarded nonforce retirement only removes freshly proven obsolete exact project test images and durably records intent and outcomes.
- [x] After retirement, actual consuming-filesystem capacity is admitted again. Insufficient headroom refuses before streaming without broadening deletion.
- [x] Delivery streams gzip without a retained project gzip file and removes only its settled owned scratch. Uncertain scratch remains protected for explicit reconciliation; Docker daemon temporary paths are not project cleanup targets.
- [x] Small actual filesystem/image and producer/consumer checks exercise manual and automated entry points. Independent safety review and operator docs cover exclusions and interrupted recovery.

## Blocked by

- [08: Build ordinary images from protected additive layers](08-additive-image-layers.md)
- [17: Retire private integration evidence with bounded expiry](17-diagnostic-retention.md)

## Progress

### 2026-12-06 21:09 UTC

GuardedCleanupCommand owns the authorized source and isolated-fixture implementation.
The new manual CLI, non-synchronizing bytecode-free wrapper and separate exact-image
policy are in development. The public preview/apply and existing-owner seams have
test-first filesystem/protocol cases; no check result is claimed yet.

The shared OutputRetention window is now granted. Its read-only preview shares
the payload decision policy with apply, which records intent and repeats actual
ownership/reference checks before unlink. Successful per-selection role records
are needed because a dependency runtime pointer can describe an unpromoted
attempt. Pending promotion must preserve both the previous working selection and
the verified candidate across canonical or role-record write failure. The new
settled-staging seam reuses original foreground and resource guards without
calling container-stopping recovery.

NativeRemote and its reference scanner remain owned by the process-disappearance
correction until Main returns that window. Resume with checked image endpoint and
payload wiring after handback, then finish coherent source, focused fixtures,
owned static checks and actual help/read-only fixture preview. No actual Docker,
SSH, registry, user-output retirement or service effects are authorized.

### 2026-12-06 22:12 UTC

The checked target endpoints and payload wiring are coherent. NativeRemote has
returned to Main after `/tmp/g18-endpoint-final.qxCbNB`:13 focused staging/target
protocol cases passed in3.92s; fatal Ruff and strict mypy passed for the two
endpoint source files. The actual tiny frozen upload positive case exposed an
original readonly-root projection mismatch; the new settled-only handler now
joins the immutable original/upload epochs and carries the saved snapshot pin.
Stopped binds, active leases/process references, incomplete visibility and
replaced owners preserve staging. No Docker/SSH operations were performed.

Actual Wolf source at the qualified
[2438f657 API implementation](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/api/endpoints.cpp)
excludes the special Moonlight profile from `profiles`; therefore effective
image references require `apps` as well as `profiles` and `lobbies`, alongside
all-container and on-disk configuration observations.

The actual08 handoff records confirm format2 stock bases do not carry project
revision/source-kind labels. Their original source/version/build/input labels,
complete saved configuration and ordered verified layers are the authority; no
additional stock hashing or invented labels are required.

OutputRetention role work remains in progress. Dependency selection is persisted
before promotion, so a staged runtime cannot establish current use. Only actual
canonical, durable per-selection roles and exact pending facts do. First upgrade
must preserve the previous canonical role even across profiles; ambiguous
interrupted promotion preserves both bindings and refuses inference. Unknown
legacy profiles retain proven original recovery archives until normal builds
populate real roles. CLI/read-only preview, owned static/focused final checks and
documentation completion remain open. Ticket status remains In progress.

### 2026-12-06 23:12 UTC — owned source closure

Source and isolated proof are complete for Main's independent integration review.
Status remains In progress, not In review or Done; acceptance/global gates and
any live cleanup lease remain Main-owned.

Final proof: `/tmp/g18-owned-closure.p81NC4`.

- All four new focused fixture files:84 passed in11.35s.
- FULL owned Ruff ALL, Ruff format and strict mypy:10 Python files passed.
- Actual `scripts/cleanup.sh --help` exited0. The prepared-wrapper fixture preview
  exercised the real module and left its project tree/output/locks unchanged.
- Earlier output-owner caller proof:
  `/tmp/g18-output-closure.ovtjL3/callers.log`:3 passed,72 deselected in6.06s.
  Its21 isolated role/payload cases also passed. Main separately reviewed the
  cross-profile/pending role cutover before the final normal image builds.

The source now provides all four categories through original owners. Default
preview does not create output, locks, receipts or bytecode; apply rediscovers
under existing ownership/build guards. Host scans pin the actual local Unix
Docker endpoint. SSH staging/image operations need fresh exact target/root
authority; no saved preview or configuration supplies a grant.

Diagnostics use17's schema2 eligibility, actual observation and compact receipts.
Settled staging uses immutable original/upload epochs, foreground/lease/kernel/
process/mount/loop/all-container guards and a private intent before guarded
retirement. Interrupted/unclosed workflows require explicit original-run cleanup.
Output cleanup shares promotion/allowlist/reference/availability policy, durable
payload intents and immediate nonuse checks. Per-selection roles preserve the
previous actual canonical across first cross-profile promotion; ambiguous
pending state preserves/refuses rather than inferring current use.

Main's bounded source reviews found and approved three corrections:

- Historical publication receipts no longer create perpetual image roles.
  Existing app/base receipt validators check genuine retained metadata; the
  invented `recovery-manifest.json` authority path is removed. Current, active,
  configuration/rollback/base and required exact-recovery protections remain.
  An obsolete unreferenced image can retire while its original records remain
  readable; missing required recovery still preserves.
- CLI catches now retain safe operation/class/errno, bounded causes and actual
  maintained-code sites through the existing bounded failure contract.
  Image-removal outcomes retain full original private failures in0600 records
  before returning the safe projection. Secret-bearing messages/operands do not
  reach console output; cycle/truncation/unobserved facts remain explicit.
- Fixed Wolf config destinations are inspected before name/Compose filtering.
  Unknown/custom identities, unresolved subpaths and uninspectable mount types
  refuse instead of producing a falsely complete config view. Standard known
  Wolf binds and effective `profiles`/`apps`/`lobbies` consumers remain covered.

Changed source:
`cleanup.py`, `cleanup_errors.py`, `cleanup_images.py`, `cleanup_target.py`,
`output_retention.py`, `integration_recovery.py`, plus the checked
`native_remote.py` endpoints returned earlier to Main. HostRunnerStatic integrated
the checked bundle/transport wiring in `native_payload.py` and
`native_integration.py`;18 did not edit those files. New surface:
`scripts/cleanup.sh` and the four `test_*cleanup*.py` fixture files.

All source/tests, including target/recovery runtime bytes, are frozen and returned
to Main. The current documentation links the maintained implementation and
operator/verification limits. No actual Docker/SSH/image/user-output cleanup,
registry contact, service mutation or Git operation was performed by18. Protocol
fixtures are not installed-image qualification or actual allocated-byte
measurement. Independent whole-command review and shared/global gates remain
open; no live apply authorization is inferred from these checks.

### 2026-12-07 00:21 UTC

The cleanup argument and staging-result typing findings are fixed without changing
parser defaults, resource operations or report values. The concrete `Arguments`
namespace remains unchanged at runtime. Its parsed field contract is a private
Protocol, asserted only after successful parsing. Basedpyright narrowed an
explicitly `object`-annotated parse result back to the namespace subclass, so
Main approved the double cast at that single dynamic boundary. The staging sweep
now declares its existing result as `dict[str, object]`.

Scoped configured Ruff ALL, format check and strict mypy passed for `cleanup.py`
and `integration_recovery.py`. Basedpyright reports no remaining argument or
result-type errors, but still fails on four runtime import cycles through
`native_integration`, `native_local`, `integration_results` and
`integration_retention`. These cross-owner cycle decisions remain with Main;
no import order or checker rules were changed here. Detailed static results are
in `/tmp/g18-typing-closed.lLNYfp`.

The earlier 84-case behavioral evidence remains historical proof, not a new
execution claim. No behavioral tests, actual preview/apply, Docker, SSH, image,
registry, service, user-output cleanup or Git operation ran in this typing pass.
The frozen ordinary images were not rebuilt or requalified. Ticket status remains
In progress. Next, Main resolves the shared import-cycle gate and performs the
independent integrated checks.

### 2026-12-07 01:03 UTC

Main explicitly paused this closure before completion to reassess prerequisite
order. Source leases are returned; Status and acceptance boxes remain unchanged.
No further implementation or corrective rerun followed that instruction.

Applied source covers all five findings, but only three have new behavioral
assertions in the working tree:

- Configuration mount inspection now refuses ancestors of `/etc/wolf/cfg`,
  including `/etc` and `/`, before any service-name filtering. Existing exact,
  subpath and mount-type guards remain. Custom ancestor cases are added.
- Cleanup category results now pass through a field allowlist and bounded
  failure projection. Apply preserves the unprojected category results through
  the existing private Artifacts publisher. Preview still does not publish.
  Nested returned-failure CLI/private-preservation regressions were prepared but
  not applied before the pause. The projection needs its reported complexity and
  formatting corrections and consumer proof before acceptance.
- Image deletion now recommits even an identical existing intent under the build
  lock before invoking removal. The new fixture performs atomic replacement
  followed by an actual failed directory-fsync boundary twice, checks that the
  image survives both refusals, then observes ordinary retirement after the
  fault is removed.
- Standalone support directories and `bridge.tar` can now remain discoverable
  after disappearance through validated original intents and owned-attempt
  markers. New cases cover deletion before outcome publication, fresh absence
  reconciliation and unknown/escaping/symlink/foreign intent boundaries.
- Maintained reconciliation publications now have an explicit operation owner
  bound to original registered contexts, target boundary, operation directory,
  history, foreground lock and report/checkpoint. Image discovery dispatches
  these separately instead of inventing a RunContext or skipping unknown
  directories. This part is unfinished: the publisher currently writes a
  two-field directory pin while its validator expects the existing five-field
  native identity. Therefore genuine operation preview still refuses. Correct
  that mismatch before running recovery-to-image-preview proof. The planned
  operation tests were not applied.

Final bounded verification evidence is `/tmp/g18-review-pause.pfZwmO`.
Neither pytest command succeeded overall: the three selected image test bodies
and seven standalone test bodies reached100% without assertion failures, then
pytest session-finalization failed while automatically cleaning an unrelated
preexisting stale temporary tree with `Directory not empty`. That failure was
not rerun or suppressed. No broad baseline suite or live command ran.

Scoped Ruff reports14 errors, including projection/discovery complexity,
formatting, constants, one exception-type rule and two private test accesses.
Format check reports three unformatted files. Strict mypy over the eight owned
source/test files with imported implementations silent reports one error:
`cleanup_images.py:318` reuses the operation loop's string variable for an
unvalidated context object. These are failed gates, not a frozen passing state.
No formatter, automatic fixer, global hook or global check ran.

Resume only after Main restores eligibility and the source window. Finish the
operation pin/type mismatch and scoped lint corrections, add actual returned
nested-failure console/private preservation and maintained reconciliation-history
consumer regressions, then run affected owned checks with a fresh isolated pytest
base directory. All five findings still require independent safety review before
any live apply. Main retains integrated checks, current shared documentation,
ordinary-image qualification and operational authorization.

### 2026-12-07 01:04 UTC

Blocked on tickets08 and17. The worker restored its eight source and test
files to their pre-tranche contents; scoped Ruff lint, format and mypy
checks passed after restoration. Evidence: `/tmp/g18-own-tranche-restored.tAqyao`.
The five review findings above remain open. No live apply ran.

### 2026-12-15 08:26 UTC

The four manual-cleanup fixture files passed 111 cases on disposable state.
The five previously open findings now have behavioral proof:

- Docker configuration observation rejects mounts over `/` or `/etc` before
  any Wolf container-name filtering.
- Manual output strips private nested failures and observations. Apply retains
  the originals in an owner-only receipt. Noncanonical build payload names do
  not enter the console projection.
- Image removal recommits even an identical visible intent. The directory
  fsync fault left the fixture image present on both attempts; removal was
  permitted only after a durable intent could be written.
- Disappeared standalone support payloads keep their original intent through a
  failed outcome write. A later apply requires fresh non-use, and neither a
  stopped bind nor an unsafe replacement can be treated as settled absence.
- The saved recovery command writes a distinct reconciliation owner and final
  member pins. Image discovery admits the genuine operation but refuses
  missing/replaced records and preserves unresolved or actively used evidence.

The dedicated preflight command/protocol batch passed 12 cases. Invalid
local target authority and read-only list left the fixture payloads untouched.
Admitted upload and local execution retired only the unused payload while
preserving the selected archive and layers. Cold upload opt-in preserved
the incoming and current images; tests refused daemon, machine and root changes
between opening and fresh observations. A successful fixture removal did
not permit streaming when independent capacity remained insufficient.

Both installed wrapper help checks exited 0. The upload help used
`UV_OFFLINE=1 UV_NO_SYNC=1`. No live cleanup, remote upload or deployed-image
work ran. Final recovery/delivery checks, independent review and the all-files
gate follow below.

### 2026-12-15 08:37 UTC

The scoped recovery, delivery, preparation and retention batch passed 52 cases.
The real child transport exercised raw Docker TAR streamed as gzip, preserved
attributed private sender and receiver failures, and retained unresolved
allocations when receipts were missing or could not be published. A separate
kernel-lock fixture held the receiver's entry lock and proved that ordinary
scratch removal could not race it. The pressure fixtures separated Docker
storage from independent temporary storage, then exercised cold refusal before
streaming and success after sufficient capacity was observed.

Independent review checked the five original findings and the upload binding.
The console projection now drops payload and selected-path keys in nested
results, and shows only canonical, allowlisted paths in the top-level build
category. The targeted rerun passed 18 cases after that projection and the
fixture typing corrections. Image removal now uses nonforce
`docker image rm --no-prune IMAGE_ID` so Docker cannot delete untagged parents
as a side effect. Four targeted tests passed after the change, including a fresh
stopped reference, ordinary Docker dependency refusal and the repeated intent
fsync fault.

The first all-files run found two fixture typing issues and a static import
cycle through the invocation-only cleanup assembly. The fixtures were corrected.
The assembly documents the deferred imports with the same module-scoped
Basedpyright directive as saved recovery. No global check settings changed.
All nine hooks passed without changes on the final
`uv run --frozen --no-sync pre-commit run --all-files`. Verification logs:
`/tmp/t18-final-owners.K9TnxV`, `/tmp/t18-final-preflight.e3nWFd`,
`/tmp/t18-typing-regressions.D1lC3Z`, `/tmp/t18-exact-remove.Hxwjnd` and
`/tmp/t18-all-files-stable.W5ArXz`.

The [manual cleanup and upload procedure](../../../../../README.md#guarded-manual-cleanup)
describes authority, private receipts, capacity refusal and interrupted scratch.
The fixture evidence does not measure reclaimed Docker bytes or qualify
installed images or live Wolf behavior. No live apply, publication, deployment
or historical cleanup ran.
