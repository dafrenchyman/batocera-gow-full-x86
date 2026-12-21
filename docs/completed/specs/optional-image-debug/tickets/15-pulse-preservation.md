# 15: Discover logical audio endpoints and compare resource semantics

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Extend existing selected-Wolf `native_remote.Operations.service_health` and preservation consumers beyond endpoint counts. Discover expected sink/source by configured logical name/role/properties on the correct audio server; use current IDs only when an operation needs them.

Required inputs are the checked-in runner's original service-health snapshots and case ownership and cleanup records, plus the configured Wolf audio server for any authorized target verification. Compare explicitly unordered structured fields by complete content and multiplicity while preserving order for argv, chords and layers. Preserve raw observations and derived semantic assessments separately.

A numeric Pulse ID change alone is not failure; missing/ambiguous endpoints, failed queries and wrong required routing/properties still fail. Saved results need sufficient original proof and cannot infer missing facts. Unknown meaningful differences remain ineligible; no general waiver/reviewed-pass mechanism. See [completed review](../research/completed-upgrade-review.md#4-semantic-protection-checks-and-reviewed-exceptions-need-separate-contracts) and the parent's final specific Pulse policy.

The [approved shared Pulse revision](../spec.md#shared-pulseaudio-preservation)
applies to live integration and the existing saved `report` and `review`
commands. Own the shared comparison and wire those callers in this ticket;
ticket16 consumes it for broader saved-result acceptance. Reuse the
observations and case records emitted by `host/native_integration.py` and the
preservation check in `host/integration_report.py`. Full ticket05 acceptance
is not a prerequisite for this change.

Owner: implement-spec coordinator; verified handoff. The shared snapshot
recognizes the module-first withdrawal with the exact owned app route
and requires the independent healthy recheck. Ticket 05 can consume the
fix; its interrupted aggregate is not acceptance.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contracts: [Pulse discovery and health](../spec.md#pulse-endpoint-discovery-and-health) and [saved validation](../spec.md#validation-of-saved-packaged-cases). In [Progress](#progress), fixtures prove renumbering behavior; the authorized selected-server observation was read-only and did not induce a renumbering or prove heard audio.

- [x] Discovery matches configured logical sink/source names and roles on the selected server. Hard-coded IDs, first-available selection and counts alone cannot pass.
- [x] Required routing, endpoint properties and query health are independently validated. Missing/ambiguous matches, wrong properties/routing and failed queries refuse.
- [x] Numeric endpoint renumbering alone is a non-failure when the required identity, routing, properties and health are unchanged.
- [x] Explicitly unordered items preserve full content and duplicate multiplicity. Ordered argv, input sequences and layers remain ordered.
- [x] Supported derived assessment uses sufficient original facts and leaves the original raw failed comparison unchanged.
- [x] Missing original proof, unknown meaningful changes and unrelated preservation failures stay ineligible; there is no general waiver.
- [x] Original snapshots and ownership and cleanup facts prove that the exact test lobby's route was healthy during the test and gone after teardown. The shared comparator admits that lifecycle only if protected routing is preserved and restored.
- [x] Verified query-only bookkeeping can change without failing preservation; the raw private observations and original result remain unchanged.
- [x] The shared comparator rejects missing, ambiguous, unhealthy, unowned or lingering test routes, failed queries, missing proof, changed protected audio, and unknown meaningful differences.
- [x] A valid, explicitly identified null-sink runtime reading can change in both live and saved acceptance without erasing it from the original evidence. Invalid readings and changes to protected routing, stable configuration, health, and unknown fields still fail.
- [x] Recreation of the verified unconfigured idle fallback permits a healthy reciprocal pair with a different rate. A change before recreation, an encoding change or a changed configured rate still refuses.
- [x] Individual, group and `all` selections use the same rule on applicable cases, without introducing audio prerequisites for device-free cases.
- [x] Focused response/retained-consumer fixtures, the selected-server observation and operational docs cover the limited rule.
- [x] Integrated callers, final all-files checks and independent review settle the live/saved-consumer cutover without expanding the scope of the observed audio proof.

## Blocked by

None. Use the existing runner artifacts described above.

## Progress

### 2026-12-06 10:01 UTC

Logical endpoint discovery and strict preservation assessment are implemented.
The selected server's explicit default and the PULSE routes of independently
inspected running applications identify required names. Socket mounts bind
application routes to that actual server. Full original `pactl --format=json`
info/sinks/sources/modules responses establish configured null-sink/monitor roles,
reciprocal links, rate/format/channel map and unmuted nonzero channel volumes.
Current indices are metadata, never fixed identities or first-available choices.

`host/audio_health.py` recomputes retained health from original query status and
bytes. Its separate `pulse-endpoint-index-v1` assessment permits only supported
endpoint-index/link rekeying with complete original proof. It preserves unknown
fields and all other meaningful differences, including module/client/latency
changes rather than silently treating them as endpoint renumbering. Declared
Pulse arrays and inspected Docker Mounts retain full item content and duplicate
multiplicity. Arbitrary unordered declarations refuse; argv, chords and layers
remain ordered. Original failed comparison/status objects are never rewritten.

The remote helper now returns logical proof rather than counts. Host discovery,
independent lobby completion and retained Xenia/native visual-review consumers
validate that proof. Each host observation is published privately before health
validation; report origins are root-relative. Existing public-summary allowlists
exclude raw queries, logical endpoint names and cookies. Current tooling and the
testing guide describe the limited rule and the distinction from heard audio.

Focused verification passed27 semantic/protocol tests in0.08seconds through
`test_audio_health.py`. Full sanitized Pulse17 responses cover wrong server,
positive counts with missing/ambiguous/wrong/muted/unhealthy endpoints, failed
queries, reciprocal numeric-link renumbering, unknown fields, complete unordered
arrays, duplicates, ordered lists and immutable original failures. All13 direct
Xenia review cases and10 actual retained-file Xemu review cases passed. Seven
affected coordinator health/frontend/delivered-cleanup cases then passed in
41.29seconds after correcting the shared fixture's independently declared
packaged mode and its obsolete global-not-run expectation. The unhealthy first
case remains failed with its original preflight cause; later work remains not-run
and no allocation/input occurs.

The first broader remote caller selection reported153 passes and19 failures.
Those failures exposed existing runner/preparation cutover fixtures, including
obsolete chunk-transfer calls, old stdin/envelope expectations and missing runner
configuration. The first coordinator/review selection reported23 passes and nine
failures, exposing the corrected fixture mode/manifest expectations and two
legacy review factories missing current artifact origins.05 owns those remaining
non-audio caller migrations. Failed results were retained; neither unchanged
failed baselines nor the whole suite were rerun to confirm them.

After the final audio code, an authorized read-only invocation delivered the
maintained SSHTransport/native payload to the configured real selected Wolf
server. All four original JSON queries returned status0; both configured logical
sink/monitor pairs validated, with the pinned Wolf running and its actual socket
present. Original private observations were retained separately from the safe
summary. No endpoint renumbering was induced on the server. Fixture rekeying
establishes that branch; this observation establishes real configuration/query
compatibility, not heard client audio or a native integration session.

The server observation window is handed back to06. No image build, registry,
container/session creation, audio input, service restart/reconfiguration or remote
staging/resource mutation occurred. All new temporary evidence is private and
local. Shared source and fixture ownership has been returned to05/13. The strict
API and evidence obligations have been handed to16 without a historical waiver.

Status remains In progress solely for the coordinator's coherent static/type,
all-files and final review gates. They were not run by this worker. Next, complete
those gates, resolve any evidenced integration finding through the current file
owner, and mark Done. Do not infer packaged runtime or other native-case success
from this host-only/read-only change.

### 2026-12-06 10:10 UTC

Corrected both confirmed review findings without querying the unchanged server.
`require_audio_health` now uses the existing recursive type-sensitive comparison
against recomputed discovery. Retained `schema=True`, `healthy=1` and nested
bool/int substitutions refuse rather than exploiting Python scalar equality.
The resource and normalized-audio assessments use that same comparator.

Normalization now recognizes sink `monitor_source` and source
`monitor_source`/`monitor_of_sink` relations only. An ordinary non-monitor
source's `n/a` stays exactly as observed. Its unrelated fields remain part of
the comparison, including nested scalar types. Required monitor sentinels,
dangling real links and ambiguous identities do not gain an exception.
Unknown sink fields are not treated as relations. Numeric endpoint renumbering
still compares equivalent while original failed reports and raw query bytes
remain untouched.

After the final source/test edit, this exact focused command exited0 with
67 tests passed in0.76seconds:

```sh
timeout 45 .venv/bin/python -m pytest -q --basetemp /tmp/g15fix.PaTWW3/t tests/integration/local/test_audio_health.py tests/integration/local/test_xenia_host_review.py::test_review_requires_independent_fresh_and_cold_render_and_response tests/integration/local/test_xemu_host_review.py
```

Raw output is retained in `/tmp/g15fix.PaTWW3/focused.stdout` and
`/tmp/g15fix.PaTWW3/focused.stderr`. The selection covers the complete helper
test file, direct retained Xenia review controls and retained-file Xemu controls.
The new retained-review regression rereads a real JSON file, reaches the
production review validator, refuses forged proof and preserves the origin bytes.
These controls address consumer-visible false admission and valid-observation
self-comparison refusal, not implementation coverage.

The original real selected-server proof at
`/tmp/g15-gdnbi_at/final-snapshot.json` was not modified or requeried. Its four
successful queries and two configured pairs keep their original read-only
meaning. There is still no induced real renumbering, heard-client-audio or
native-session acceptance. Prior failed reports and failed check outputs remain
unchanged.

The unchanged API/rule identifiers and corrected source freeze were handed to16
and08.16 was also notified that its latest-retained-health binding must compare
full content with strict types rather than ordinary dictionary equality.
Parent coherent static/type/all-files and final correctness review remain
unrun by this worker. Ticket15 stays In progress until those gates complete.

### 2026-12-06 23:32 UTC

AudioStaticFinal completed the behavior-preserving static cleanup in
`host/audio_health.py`, `test_audio_health.py` and `audio_fixtures.py`.
Exception messages and public APIs are unchanged. Complete unordered-item
matching is now a separate private helper; it retains recursive type checks,
one-to-one matching and duplicate multiplicity. The retained-proof and ordinary
non-monitor sentinel review fixes remain intact. Existing assertions and fixture
content were preserved, including unknown fields. Three long test names were
shortened through language-server renames after reference checks.

The first owned Ruff check found four remaining line-length errors after
formatting. Splitting one fixture string without changing its value and
shortening those names resolved them. Final configured Ruff ALL and format check
passed for all three owned Python files. Configured strict mypy passed for eleven
explicitly selected files: those three, direct health/report consumers
`native_remote`, `native_integration`, `native_matrix`, `integration_report`,
`integration_results`, `integration_retention`, and the retained Xenia/xemu
review tests.

No behavioral tests, server queries, endpoint renumbering, streams, media,
builds, image changes, registry actions or service effects ran. The earlier
read-only Pulse observation retains its original scope; static checks do not
establish heard audio or new native acceptance. Ticket15 remains In progress.
Next, Main completes integrated verification, all-files checks and final review
before deciding its status.

### 2026-12-09 02:12 UTC

The live session path now joins the original selected-server snapshot to the
owned Docker inspection and verifies the exact lobby's audio withdrawal after
independently settled cleanup. The saved reader requires both receipts and
compares the original case phases. It separates the verified temporary route,
allows endpoint/link renumbering and excludes the querying client's own
`pactl info.client_index`. It does not exclude latency, state, module use,
unmatched fields or protected-route changes. The
[PulseAudio 17 `pactl` callback](https://github.com/pulseaudio/pulseaudio/blob/v17.0/src/utils/pactl.c#L275)
establishes the meaning of that one bookkeeping field. Existing query artifacts
and the original result are unchanged. Device-free adapters do not enter this
path.

The read-only `report --from-run … --require xenia/canary` on retained run
`3e04757abe3e4a369dadbc6d17e93be7` exited 2. The maintained composition API
reported `Original shared service health meaningfully changed`. Both first
preflight observations have the same idle fallback sink and module IDs, but
measured sink latency already differs before allocation. Later phases have
additional changes. The original also lacks the newly joined exact Docker
route and per-snapshot owned-absence receipts. No review was written. See the
[retained Pulse findings](../research/ticket03-retained-smoke-blockers.md#pulse-snapshots-across-session-shutdown).

Strict measured equality remains a saved admission requirement. Applying it
as a new live failure gate would reject healthy independently checked samples
before the lobby starts. The safe live ownership and withdrawal checks are
wired; full live/saved preservation-disposition parity is unresolved. Resolve
that against the approved comparison contract rather than waiving a class of
measurements or treating historical live automation as saved qualification.

Coordinator verification selection, not run by this worker:

```sh
uv run --frozen --no-sync pytest -q -p no:cacheprovider \
  tests/integration/local/test_audio_health.py \
  tests/integration/local/test_native_integration.py::test_live_pulse_preservation_keeps_cleanup_and_private_evidence \
  tests/integration/local/test_native_integration.py::test_unhealthy_native_service_prevents_all_allocation_and_input \
  tests/integration/local/test_native_integration.py::test_full_regression_cleanup_barrier_preserves_all_unrun_rows \
  tests/integration/local/test_saved_integration_results.py::test_saved_audio_assessment_recomputes_complete_original_operands \
  tests/integration/local/test_saved_integration_results.py::test_saved_pulse_lifecycle_refuses_unbound_case_proof \
  tests/integration/local/test_saved_integration_results.py::test_explicit_complete_case_union_preserves_origins_and_is_read_only \
  tests/integration/local/test_saved_proof_integrity.py::test_review_entry_refuses_missing_shared_proof_before_recording_any_review \
  tests/integration/local/test_integration_command.py::test_cli_group_union_and_unsupported_refusal_are_read_only \
  tests/integration/local/test_integration_system_protocol.py::test_device_free_protocol_settles_writers_retains_bytes_and_removes_owned_state
```

Run configured static checks on the three changed host modules and four
fixture/test files, then the affected integrated checks. No new target
query, image rebuild, upload, service effect or Git operation was performed.

### 2026-12-09 02:20 UTC

Wolf removes the virtual sink after its runner exits, so the owned lobby
and container can be absent while a healthy route remains. The runner now
observes withdrawal within the original cleanup deadline and retains the
final clean snapshot for saved admission. A lingering route fails the run
without preventing independently safe disposable state removal. The saved
comparison checks the complete intermediate pair and module even after
the mounted application route is gone. Equality for measured fields is
unchanged; live and saved disposition parity remains blocked as above.

The local regression covers delayed withdrawal and persistent presence with
the same deadline through the Coordinator and saved validator. Next, run
`test_native_integration.py::test_live_pulse_withdrawal_shares_cleanup_deadline`
and the existing focused audio and saved-result checks. No checks were run
by this worker.

### 2026-12-09 02:26 UTC

The selected audio-health, live coordinator, saved composition/review,
selector and device-free protocol checks passed: 92 local tests. The
separate legacy cleanup-matrix assertion still expects the absent
`regression_matrix` report field. It is outside this change. Mypy passed
all seven checked files. Ruff lint and formatting passed the three changed
production modules and three other changed audio/saved test files. The
native test file still has two unrelated lint findings and one formatting
finding in an existing Canary receipt test. The final all-files gate was
not run. No image or Wolf operation was needed for these checks.

The original Canary report remains ineligible. Ticket03 cannot use it
as a saved pass or record visual review through the new rule. The verified
local checks do not close the live/saved comparison decision or establish
installed target acceptance.

### 2026-12-09 03:03 UTC

The live Coordinator checks preservation once after each Wolf session's owned
cleanup settles. Saved `report` and `review` use the same case check and
ownership, inspected socket/route and final absence receipts. The runner keeps
the existing withdrawal deadline; the final comparison uses its in-memory
original samples and does not reopen the saved report. The failed case and raw
private query records remain intact.

PulseAudio 17 null-sink and reciprocal monitor measurements normalize only
`latency.actual`, `latency.configured`, `IDLE` versus `RUNNING`, and their proven
null-module `usage_counter`. Query bookkeeping, stable fields, suspension, the
selected Wolf/server epoch, and other modules keep separate checks. The sole
`module-always-sink` default can disappear while the owned sink takes its place,
only if no configured app route is removed and the same fallback configuration
returns. The [upstream source and retained observations](../research/ticket03-retained-smoke-blockers.md#pulse-snapshots-across-session-shutdown)
show why this is a narrow lifecycle case. They cannot supply the original
Canary's missing receipts.

Coordinator verification selection, not run by the worker:

```sh
uv run --frozen --no-sync pytest -q -p no:cacheprovider \
  tests/integration/local/test_audio_health.py \
  tests/integration/local/test_native_integration.py::test_live_pulse_preservation_keeps_cleanup_and_private_evidence \
  tests/integration/local/test_native_integration.py::test_live_selected_session_restores_idle_pulse_fallback \
  tests/integration/local/test_native_integration.py::test_live_pulse_withdrawal_shares_cleanup_deadline \
  tests/integration/local/test_native_integration.py::test_unhealthy_native_service_prevents_all_allocation_and_input \
  tests/integration/local/test_saved_integration_results.py::test_saved_audio_assessment_recomputes_complete_original_operands \
  tests/integration/local/test_saved_integration_results.py::test_saved_pulse_lifecycle_refuses_unbound_case_proof \
  tests/integration/local/test_saved_integration_results.py::test_saved_review_uses_shared_pulse_measurements \
  tests/integration/local/test_saved_integration_results.py::test_explicit_complete_case_union_preserves_origins_and_is_read_only \
  tests/integration/local/test_saved_integration_results.py::test_complete_case_from_failed_run_keeps_original_failure_and_origin \
  tests/integration/local/test_saved_proof_integrity.py::test_review_entry_refuses_missing_shared_proof_before_recording_any_review \
  tests/integration/local/test_integration_command.py::test_exact_leaf_excludes_refusals_and_legacy_wayland_is_inapplicable \
  tests/integration/local/test_integration_system_protocol.py::test_device_free_protocol_settles_writers_retains_bytes_and_removes_owned_state
```

Run Ruff and mypy on the three host modules and changed test files. Check the
original Canary with read-only `report --from-run … --require xenia/canary`;
its result must remain nonpassing. Only then use an already authorized exact
resident image and one `transport/lifecycle` case to capture a fresh selected
Wolf lifecycle, followed by read-only validation of its report. The local
fixtures do not establish fresh target routing or heard audio. No checks,
target actions, rebuild, upload or Git mutation were performed by the worker.

### 2026-12-09 03:14 UTC

Final focused local verification passed 112 tests, including real
producer-owned visual review, saved composition, live coordinator and
device-free controls. Mypy passed seven files. Ruff flagged only the
existing unrelated Canary test's two lint findings and one formatting
finding. The final all-files gate was not run.

One authorized `transport/lifecycle` run on the exact resident v44 image
(`9a08fd00ec55448c91e169b10c98018c`) passed behavior and cleanup, but failed
diagnostics. Of its 19 adjacent preservation comparisons, one refused
when the unconfigured idle fallback returned at 48000 Hz rather than
44100 Hz. Saved `report` refused the same run with exit 2. The original
Canary also still refused with exit 2. See [the research record](../research/ticket03-retained-smoke-blockers.md#pulse-snapshots-across-session-shutdown).
Neither original result was rewritten. No rebuild, image transfer or
Wolf restart ran.

### 2026-12-09 06:31 UTC

Kept rate strict except across proven recreation of the healthy
unconfigured idle fallback. The comparator retains sample encoding and
channel count in the comparison and keeps both actual rates in the raw
snapshots. Ruff and format checks passed for the audio module and focused
audio test files. Mypy passed four files and 88 focused tests passed,
including the leaf and group live/saved consumers.

The new packaged v44 `transport/lifecycle` run
(`ccf099bc03364d35a86a1ac6e3b915ce`) passed live and through the explicit
read-only saved report command. Behavior, diagnostics, and owned cleanup
passed. Both ends of this new run were at 48000 Hz. The actual 44100-to-48000
boundary came from the previous failed Wolf run: the revised comparator
accepted all 19 of its original audio comparisons read-only, but that run's
recorded failure was not promoted or rewritten. No rebuild, upload or
restart ran. `.secrets.baseline` remains unstaged; the all-files gate was
not run in this tranche.

### 2026-12-09 06:41 UTC

After the baseline was staged, `pre-commit run --all-files` passed
Detect Secrets, Ruff format, Prettier and the Nix hooks. Ruff check
reported seven findings in the existing Canary tests. Mypy reported
three transport fixture errors; Basedpyright reported two of those.
No finding was reported in the shared Pulse implementation. The
repository gate remains open. Ticket03 can use the verified shared
audio behavior for its isolated native proof.

### 2026-12-09 06:58 UTC

Cleared the Canary lint and transport fixture typing findings. The final
`uv run --frozen --no-sync pre-commit run --all-files` passed all nine
hooks without changing files. The focused evidence covers both reader
outcomes, invalid original queries, ownership refusals, group and `all`
selection through the common session dispatch, and a device-free control.
The exact v44 lifecycle and both reviewed 43.1 Canary runs establish the
target proof. They do not qualify a complete runtime matrix or heard
client audio. No native operation was repeated for the lint gate.

### 2026-12-11 22:33 UTC

The snapshot now accepts fresh, healthy service observations when the exact
owned route is gone and its container is stopped or absent, even if Wolf
still lists the lobby. It returns the fresh lobby row and records that it
was still listed. The original split Pulse responses remain in the private
transition record. The ownership and health checks are unchanged.

The existing raw snapshot tests cover endpoint-first withdrawal with
the container absent and module-first withdrawal with a stopped container.
They check that the fresh lobby row survives and all four split query
results are retained. Additional controls exercise a still-running owned
container with otherwise healthy audio, a changed Wolf start time, and
an unrelated missing route in the fresh read. The cleanup code still
waits for independent lobby and container absence; live and saved
preservation still require the final owned-absence receipt.

No checks or target operations ran in this tranche. Next, verify the
snapshot protocol cases with
`uv run --frozen --no-sync pytest -q tests/integration/local/test_remote_operation_contracts.py -k 'snapshot and (pulse or vanished_owned_audio_route)'`
and the affected cleanup and preservation callers. Then exercise the
exact retained case from each resident image and inspect the fresh
transition and final cleanup separately. Neither interrupted aggregate
is promoted by this change.

### 2026-12-11: Regression verification

The 104 focused audio and snapshot tests and all nine all-files hooks
passed after correcting the protocol fixture's snapshot boundary and
typing. The three existing coordinator caller selectors also passed
against the same production change before the test-only corrections.
Review confirmed the fresh health can be accepted without changing
lobby visibility, cleanup dispatch, final absence, or saved admission.

Packaged Wolf runs `2d705a2b0f4849a1af895aa026783e29` (v44 Mega Drive
wrong-window control) and `9a77aed0fcba45cfbb7d3f9acc7b8b1c` (v43.1
stock-command receiver) exited zero; behavior, diagnostics, and cleanup
passed, and `report --require` admitted each separately. Neither live
run retained a split transition. The protocol cases cover that timing;
the target runs establish acceptance for these two cases only.

### 2026-12-12 03:50 UTC

The legacy NES journal `181a4aca76854ab785b461dac6ea7077` retained the
owned pair in Pulse info and endpoint lists while the module list already
showed the idle fallback. Docker still supplied the exact case app's route,
identical to the default. The module-first classifier rejected that second
route and interrupted the aggregate after the guest reported success.

Both split orders now use one route predicate where they require the
default alone or exactly one identical route from the pinned app.
The route count and original app IDs must agree. The independent
container ownership checks, fresh health and stopped/absent checks,
fallback validation, deadlines, and cleanup proof are unchanged.
The local module-first transcript models a running owned app in the
original read and healthy fallback after the app disappears. Separate
transcripts refuse a matching route from the wrong app, an unrelated
route, and multiple apps with identical routes.

Checks for the coordinator, not run by this worker:

```sh
uv run --frozen --no-sync pytest -q \
  tests/integration/local/test_remote_operation_contracts.py::test_snapshot_reobserves_after_owned_pulse_module_withdraws_first \
  tests/integration/local/test_remote_operation_contracts.py::test_snapshot_reobserves_after_both_owned_pulse_endpoints_withdraw \
  tests/integration/local/test_remote_operation_contracts.py::test_snapshot_resamples_only_a_vanished_owned_audio_route \
  tests/integration/local/test_remote_operation_contracts.py::test_snapshot_rejects_unsafe_pulse_reobservation \
  tests/integration/local/test_native_integration.py::test_live_pulse_withdrawal_shares_cleanup_deadline
```

No checks or Wolf operations ran in this tranche. The original legacy
result remains interrupted and does not count as saved acceptance.

Coordinator verification after fixture fixes: 32 protocol tests and two
shared cleanup-deadline cases passed. Eight all-files hooks completed
successfully; the outer command deadline interrupted Detect secrets, which
passed when run separately over all files. Review confirmed that the
shared snapshot path requires exact route multiplicity and app identity
without changing the subsequent ownership, health or final absence guards.

Packaged v43.1 Wolf run `cecde271cd5b418a88dd5e64c3c551b7` passed
`nes/fceumm` on the same resident build `8cdef7bc505c429e9dd46875b84d4fc3`.
`report --require nes/fceumm` independently admitted behavior, diagnostics
and cleanup. No split transition was retained on Wolf; the deterministic
protocol cases prove that ordering. No rebuild, upload or restart.
