# 14: Enforce causal media replay in the consuming context

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Implement maintained `--replay-from CASE_OR_RUN_PATH` and existing explicit per-case selection inputs through current private selection readers/preparation. Bind requested selection before guest launch/input and record it separately from what the app actually consumed.

Required inputs are ticket05's manifest/run context/adapters and explicit private saved selections or a clearly fresh request. Actual native proof needs authorized read-only media/BIOS roots; no download, stub or metadata rebind is added. Preserve exact changed-device/inode, companion/path, owner/mode and no-reroll behavior.

Paired DuckStation renderers retain the intended same-disc relationship. An early failed run with no published consumed selection must stay unobserved, not manufacture reproduction evidence. [Replay follow-up](../research/ticket10-followup-late.md) and the parent distinguish fresh additional content from matched causal comparison.

Completed on corrected ordinary v44 build `9525579a35b2486e800179291101ae2c`.
Both packaged renderers passed saved admission. The explicit stale OpenGL
case retained its original refusal and cleanup, and saved admission
correctly rejected it. No further replay is needed for this ticket.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contracts: [causal replay and consuming-context isolation](../spec.md#isolation-prerequisites-and-interruption) and [preservation of early failed reports](../spec.md#common-report-and-required-evidence). The actual native run needs an authorized compatible image, exact saved selection and admitted media roots.

- [x] `--replay-from` resolves a named case/run or explicit case selection without substituting a different backend, case or record.
- [x] The actual consuming image and mount context validates the requested record before guest launch or test-input injection.
- [x] The report keeps the requested selection and actual observed consumption distinct. An early run without consumed-selection evidence remains unobserved.
- [x] Missing, ambiguous, unsafe, stale and changed records refuse without reroll. Private-safe codes and the exact private mismatched fields survive, without disclosing media paths publicly.
- [x] Paired DuckStation renderers consume the same intended validated disc selection; a conflicting request cannot become a new eligible selection.
- [x] A deliberately fresh selection is labeled additional-content evidence; no automatic refresh, metadata rebind or content-hash continuity claim is made.
- [x] Early replay `MediaError` retains the original cause despite absent later fields or a secondary publication/reduction failure.
- [x] Actual reader, preparation, child and retained-report controls and authorized consuming-image replay verify the behavior; operations docs explain the difference between replay and fresh selection.

## Blocked by

- [05: Cut over to the shared foreground integration command](05-shared-integration-runner.md)

## Progress

### 2026-12-06 09:42 UTC

Implemented the private case/run replay loader and maintained `--replay-from`
CLI input. The loader resolves exact selected emulator rows, rejects ambiguous
or escaping origins, uses the existing owner-only artifact reader, and keeps
saved requests separate from explicit observed-selection artifacts. An early
failure's saved request remains executable intent, never prior-consumption
proof. A prepared selection alone cannot supply an observed record.

The production mounted-media reader still compares exact member metadata and
never rebinds or rerolls. Changed records now carry a fixed refusal code and
specific mismatch field names. The existing `MediaError` class remains stable.
Session reports now qualify nested coordinator artifact paths relative to the
actual session root so run-level replay can reach the intended case.

Eight focused loader and actual production-reader tests passed. The combined
check is not passing: both real isolated-probe catalog cases currently fail
before JSON publication because the concurrently edited probe imports the
removed intermediate `ReplayMediaError` name. The probe owner has the exact
correction request. An earlier run exposed that intermediate subclass changing
the child failure class; the final reader retains `MediaError` instead. The
first invocation also encountered unrelated shared pytest garbage cleanup;
subsequent checks use fresh short owner-only temporary roots.

Source handoffs were obtained from05 and06 for CLI/config and preparation;
15 currently owns the host file before13's observer hooks.13 owns actual
same-actor observed-selection publication. Host capture/provenance integration
must follow those handoffs, then run one focused caller/probe check on the
coherent result. Operations documentation describes the interface and its
unverified native limit. No native effects or private media reads ran.

Actual causal replay remains unverified.06 must finish its admitted staged
development run and08 must supply compatible self-contained ordinary images
before the coordinator grants the native resource window. All acceptance
criteria remain unchecked pending the complete consuming-context and native
proof, with no content-byte continuity or historical consumption inferred.

### 2026-12-06 09:51 UTC

The focused replay/production-reader/real isolated-probe check now passes all
14 cases. Command scope was `test_native_replay.py` plus
`test_selected_release_catalog_reaches_real_isolated_probe_and_exact_replay`;
the raw local receipt is `/tmp/g14d.sBaAki/stdout`. Both actual release catalog
children preserve the original private record and refuse changed identity.
Private parent/file modes and hard-link admission now refuse before media
access, with specific private mismatch fields.13 corrected the stale import.

Correction to the preceding entry: session row path semantics were not changed.
The loader instead consumes the existing `session-report.json` and explicit
`report_evidence` origin, then resolves the original coordinator's relative case
directory. A dedicated retained-session test covers this actual report shape.
Prepared selection may supply saved intent when no separate host request exists;
it still never supplies an observed-consumption claim.

Host configuration now preserves private original requested/observed provenance
and writes a distinct per-case replay-origin artifact. A fresh case is labeled
additional content.13's producer writes observed-selection only after the pinned
original actor has an open selected member with matching device/inode, and host
capture retains it separately. This is source integration, not native proof.

Preparation retains valid schema1 PSX intent after either GL success or failure,
checks its private case/image context, and uses that intent for the other
renderer. An early failure before selection supplies no invented intent.
Three new narrow preparation/configuration cases are written but not yet run:
failed GL with prepared intent, failure before selection, and conflicting
explicit renderer requests. They exercise real private records and later
preparation while refusing unavailable provider observation, not a fabricated
GPU pass.13 currently owns the host file for its final provider prerequisite
patch; run those cases after that coherent source handoff.

Native acceptance remains pending06's development proof,08's compatible ordinary
images and the coordinator's explicit resource window. No actual native replay,
stock-image acceptance, full suite, type/lint or all-files gate is claimed here.

### 2026-12-06 09:55 UTC

All17 focused cases now pass after the final owned source edit. The exact command
selected `test_native_replay.py`, both catalog variants of
`test_selected_release_catalog_reaches_real_isolated_probe_and_exact_replay`,
`test_failed_gl_preparation_preserves_intent_without_provider_acceptance` and
`test_conflicting_paired_requests_refuse_before_session_allocation`.
Raw output is `/tmp/g14h.zTdzgV/stdout`.

The preparation checks now prove all three requested branches. An actual
production-selected private PSX record survives a typed failed GL result and
supplies exactly the later Vulkan request. Failure before selection leaves
original consumption unobserved and the later request fresh/additional content.
Conflicting explicit renderer requests refuse at configuration admission.
The later case deliberately refuses the fixture's unavailable provider view;
none of these checks claims GPU or native acceptance. Initial fixture failures
corrected an invalid artifact run ID and ordinary library modes placed inside
the private evidence tree, without weakening either production guard.

Preparation and caller-test files are handed back to05.13 owns the host file
for provider prerequisite integration. Native replay and complete producer/
retained-consumer acceptance remain pending the ordinary-image/resource
handoffs already recorded. No global checks, native effects, media metadata
refresh or original record rewrites occurred.

### 2026-12-06 10:13 UTC

Corrected all three reviewed host consumers. Distinct positive, refusal and
mode recipes retain canonical case-ID requests and original provenance rather
than overwriting a shared backend key. Replay requirements exclude genuinely
inapplicable recipes for the selected release without removing their report
rows. Paired DuckStation prepared intent admits an actual canonical refusal
row after failure and still requires its exact renderer/image context.
Existing explicit CLI inputs and request-only unobserved history remain intact.
Device-free per-case preparation also clears unrelated media/replay/qualified
inputs at05's requested boundary.

The first bounded source check passed21 cases and failed3 caller cases. Raw
output is `/tmp/g14i.Q1vMsw/stdout`. The production reader/probe and canonical
failed-GL/refusal intent cases passed. Two existing ordinary replay caller
cases failed because their shared emulator fixture omitted the now-required
stock launcher operation artifact. The new two-recipe session check retained
both exact requests/provenance, but the refusal fixture reported default
control environment and never reached its second selection seed. These remain
failed checks, not native or GPU proof.05 owns the missing shared fixture
artifact correction;14 corrected the per-case control observation in its
owned session fixture.

No native effects or guest-source changes ran. Actual consuming-image replay,
complete retained producer/consumer acceptance, ordinary-image qualification
and the parent whole-source/type/lint/all-files gates remain owed.

### 2026-12-06 10:15 UTC

The corrected source tranche passes24 focused cases.05 handed over the shared
fixture for its final correction: generic emulator collection now declares its
opaque modeled stock-launcher operation separately from private launcher
output, and each modeled case observes its declared refusal-control
environment. No helper, GPU or native receipt was invented. An intermediate
session-only environment correction still failed because it did not republish
the copied nested configuration, recorded in `/tmp/g14j.myGBvs/stdout`. That
temporary correction was removed in favor of the owning generic fixture.

The final check covers separate positive/refusal requests through loading,
configuration, session preparation, seed requests and retained provenance.
Both original observations remain null/unobserved. Legacy43 MrBoom group
replay resolves only applicable origins, preserving visible inapplicable rows.
Actual production private PSX records from failed positive and canonical refusal
rows supply the later Vulkan intent; absence before preparation remains fresh
additional content. The provider remains explicitly unavailable in those
fixtures, so they do not qualify a renderer or GPU.

Exact final command:

```sh
RUN=$(mktemp -d /tmp/g14k.XXXXXX); printf '%s\n' "$RUN"; .venv/bin/python -m pytest -q --basetemp "$RUN/cases" tests/integration/local/test_native_replay.py tests/integration/local/test_emulator_media.py::test_selected_release_catalog_reaches_real_isolated_probe_and_exact_replay tests/integration/local/test_native_transfer.py::test_failed_gl_preparation_preserves_intent_without_provider_acceptance tests/integration/local/test_native_transfer.py::test_conflicting_paired_requests_refuse_before_session_allocation tests/integration/local/test_native_transfer.py::test_session_consumes_recorded_case_selection_without_leaking_to_other_cases tests/integration/local/test_native_transfer.py::test_same_backend_replay_requests_survive_session_and_provenance >"$RUN/stdout" 2>&1; STATUS=$?; cat "$RUN/stdout"; printf 'status=%s\n' "$STATUS"; exit "$STATUS"
```

Observed output, with raw pytest output retained at
`/tmp/g14k.VLzQd7/stdout`:

```text
/tmp/g14k.VLzQd7
........................                                                 [100%]
24 passed in 50.51s
status=0
```

Source handbacks are explicit: nativePreparation, test_native_transfer and the
shared test_native_integration fixture return to05; nativeIntegration remains
with16; native_replay, test_native_replay and the operations documentation are
released to the parent. No guest-source edit, native action, media refresh,
rebind, reroll or content hash occurred.

After that focused check,16 integrated14's fail-closed type correction at
the seed boundary: absent `NativeCase.canonical_id` raises before canonical
lookup rather than supplying a legacy fallback. The24-case receipt precedes
that guard. The parent's coherent final caller/type checks must include it.

Next, after06/08 provide coherent compatible ordinary images and the parent
grants an exclusive resource window, run actual consuming-image replay and
retain original/requested/observed records through the native producer and
saved-result consumer. Complete cross-release renderer/provider and ordinary
packaged acceptance there. Parent whole-source, typing, lint/format and
all-files gates are unrun by this worker and remain required. Ticket14 stays
In progress with its acceptance criteria unchecked until those real outcomes
are observed.

### 2026-12-06 20:00 UTC

The replay-reader static cleanup is frozen in `runtime/mounted_media.py`.
Private helpers now separate owner-only record acquisition from exact serialized
member mismatch reporting. Member and identity field layouts define their
expected widths instead of unnamed numeric literals. Exported signatures,
schema admission, refusal classes/messages, mismatch ordering and no-reroll
selection remain unchanged. No caller migration or new behavior tests were needed.

Final scoped checks passed: `.venv/bin/ruff check`,
`.venv/bin/ruff format --check`, `.venv/bin/mypy --strict` and
`.venv/bin/basedpyright --level error`, each targeting only
`src/batocera_gow/runtime/mounted_media.py`. Ruff reported all checks passed,
format reported one file already formatted, mypy reported no issues in one
source file and Basedpyright reported zero errors. Recommended-mode warnings
remain visible without the error-only output filter; none were suppressed.

An overlapping host check encountered a transient indentation error during the
edit. It is corrected in this frozen source; that failed host receipt does not
become a pass. No runtime/media access, native replay, image, SSH, Git or service
action ran. Ticket14 remains In progress with acceptance unchecked. The parent
must run coherent caller checks, final ordinary project-layer packaging and
actual consuming-context native replay acceptance.

### 2026-12-06 23:29 UTC

Completed the host replay static cleanup in `host/native_replay.py` and
`test_native_replay.py`. Original coordinator-report case resolution now has a
private helper; exported interfaces, selection records, refusal messages,
requested-versus-consumed distinctions and existing test assertions are unchanged.
The helper preserves the same original paths and private-reader calls, without
enumeration, record refresh, rebind or reroll.

Final configured Ruff ALL and format checks passed for both owned files.
Configured strict mypy passed for those files, `native_preparation.py`,
`native_integration.py` and `test_native_transfer.py`, with no issues in five
source files. No behavior tests, guest edits, media reads, runtime actions,
image changes, SSH, Docker, service or Git operations ran.

Ticket14 remains In progress and its acceptance criteria remain unchecked.
The parent owns coherent integration checks and actual consuming-image causal
replay acceptance against the frozen final images.

### 2026-12-13 20:52 UTC

The original v43.1 and v44 matrices from ticket05 each retain two positive
DuckStation cases with the same observed selection. Historical replay
`40fde6b258294d3c9f0e1e4a5746ba92` covered only the DuckStation OpenGL
pre-chord refusal, not the positive pair. The maintained reader resolved the
v44 originals from `972f5aa9b1da4969b10a66b5d9b237ce`; saved `report --require`
admitted both positive originals. The original fresh OpenGL case recorded
`additional-content`, not prior consumption.

On resident ordinary v44 build `3da4cec65ab9415db521bf50a77561f5`, packaged
debug-off replay `a51aefb50b274881a23cba14f3495697` passed both positive
renderers and cleanup with no development mounts. The private original
selection, replay request and actor observation matched for both, with one
disc across renderers. The pinned media actors matched the renderer actors,
and both provider receipts were complete. Read-only
`report --require duckstation/opengl duckstation/vulkan` returned zero.
The public export contained no selection identity or media paths.

For stale control `93a13b50bc774a39b0fa9b5c137ed512`, the explicit OpenGL
request changed only the first member's recorded device and inode in a new
private copy. No source media or original record changed. The installed
reader returned `MediaError` at `media-selection`, with code
`replay-selection-changed` and exactly `members[0].device` and
`members[0].inode` in the retained private probe. It did not publish a
prepared or consumed selection, start the guest game or inject input. The
case and cleanup settled, saved `report --require` refused it, and neither
public output included media paths or selection identity. The coordinator
row nevertheless took the secondary `Native probe did not pass` error as its
primary cause.

Review also found that the DuckStation observer accepted a newly opened
replacement inode at the selected path, then published the old selected
record. A real child holding the original while a second child opened the
replacement reproduced the false observation. DuckStation now compares the
pinned actor's open file to the device/inode admitted at selection. Xemu's
prepared-disc handling is unchanged. The host also preserves an attributable
early replay `MediaError` as primary, with the host follow-on failure kept
separately. It does not adopt a different case's report.

The local reader, preparation, isolated child and failed-report tranche
passed 26 checks before the fixes. A final focused tranche passed all 20
tests, including held-original/replacement inode, attributable and foreign
producer, real log collision, unchanged standalone paths and saved refusal
reduction. Scoped Ruff lint/format and strict mypy passed. An extra modeled
session run exceeded its time limit during the second frontend fixture.
An adjacent saved-composition fixture still expected a removed
`original_runs` field; its check failed, not the actual saved replay command.

The two packaged runs qualify only their original image. The corrected
observer is baked into both release profiles, so the old results do not
verify corrected packaged bytes. No image build, transfer, publication,
service restart or Git change ran. The next required result is the bounded
corrected-image replay described above, then the final all-files gate.

### 2026-12-13 20:54 UTC

The coordinator authorized one project-only v44 build, delivery and the three
focused replay leaves. Before building, the maintained `local_storage_admission`
guard inspected the actual Docker and project storage roles against the last
exact v44 build's recorded project, package and load phases. It refused
`minimum-state` on ext4: 84,701,552,640 bytes available versus
88,564,888,064 bytes required plus the 4,294,967,296-byte reserve.
Inodes were sufficient. The shortfall was 8,158,302,720 bytes before new
staging. This is a refusal of the unchanged prior envelope, not an estimate
from the image's compressed stream size.

The build did not start. No eviction, delivery or further Wolf action ran.
Resume once authorized capacity is available, using the same admission guard
and exact verified stock and compiled dependencies. The corrected-image
replay and final all-files gate remain unrun.

The build host puts the project output, `/tmp` and Docker data on the same
ext4 filesystem. The maintained build-output preview found no eligible
payload: it preserved the current artifact and selected dependencies and
deferred paths without proven ownership. The local image preview deferred
because observation was unsafe or incomplete. Neither preview reclaimed
space. Provision more space on the consuming filesystem; do not apply
cleanup against these unresolved candidates or lower the storage floor.

### 2026-12-13 21:10 UTC

The coordinator added the missing mapping type annotation to the replay
producer-attribution fixture. All nine all-files hooks passed after the
fix. A focused run passed 95 tests: both attribution variants and the
audio health file. A wider live/saved Pulse fixture batch exceeded its
45-second envelope after nine reported passes and supplied no final
suite verdict. No fresh live Wolf Pulse regression was run. Rebuild and
packaged replay on the corrected image remain the next gate.

### 2026-12-14 01:48 UTC

The maintained ordinary v44 build `9525579a35b2486e800179291101ae2c`
completed successfully after local filesystem capacity increased to 147.1 GB.
The build admitted package and load storage, reused the exact verified base
and the existing dependency and compiled support layers, and changed only
the sixth, project layer. It admitted 5,636 additions, preserved 121,713
verified stock paths and SHARE, and verified the loaded configuration.
The staged observer matches the corrected source.

Read-only saved admission passed for both original v44 renderer cases.
Their observed records match. The retained stale control differs from
that disc record only in the first member's device and inode. No original
record was rewritten. Wolf preparation has started for the corrected image;
delivery, corrected replay and its saved admission have not yet settled.

### 2026-12-14 01:56 UTC

Wolf did not already have the corrected image. The maintained preparation
command admitted the actual storage phases and delivered it once. The sender
and receiver agreed on 17,498,261,504 raw and 9,703,873,166 wire bytes.
Docker save, SSH and Docker load returned zero; required EOFs and descendant
settlement were observed. The loaded image matched the exact configuration
and all six ordered layers. Transfer cleanup passed.

Packaged debug-off replay `44790bb1e0b3402fbf0a88afe09b5c2a` passed
`duckstation/opengl duckstation/vulkan` with the original v44 session as
`--replay-from`. For both cases, the original observation matched the separate
request, prepared record and observed record. Each observed actor held the
selected device/inode, matched the actual renderer and had complete provider
evidence. The cases used read-only content and disposable state, with no
development mounts. Cleanup passed. Read-only `report --require` for the pair
returned zero.

The explicit stale OpenGL request `e940f309a4dd4c9999ba4386bfdcce9e`
failed as intended. The installed reader rejected the changed device and
inode before guest launch or input. It published neither a prepared nor an
observed selection. The coordinator retained the original `MediaError` at
`media-selection`, with code `replay-selection-changed` and exactly
`members[0].device` and `members[0].inode`. It kept the host follow-on error
separately. The owned container, lobby and state were removed. Both the live
run and read-only saved admission returned one. Neither shareable report
included private selection identities or media paths.

These checks qualify causal replay for the exact corrected v44 image and the
cases run. They do not establish media byte continuity, rerun the full matrix,
or qualify a corrected v43.1 image. No guest source, original record, media,
deployment or Wolf configuration changed.

The final all-files invocation reported eight passing hooks before its
95-second outer limit expired during Detect secrets. The unchanged
Detect secrets hook then passed separately with `--all-files` in 120 seconds.
All nine hooks reported passes across those two invocations.
