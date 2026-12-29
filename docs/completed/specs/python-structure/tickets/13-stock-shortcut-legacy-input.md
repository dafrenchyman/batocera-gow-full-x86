# 13: Stock shortcut and legacy input lifecycles

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use 11’s production device/process operations to organize the production shortcut service, worker, generation and legacy input broker. Use existing stock shortcut service admission, control and directory tests, `test_stock_shortcut_worker.py`, and affected legacy worker and lifecycle fixtures.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: InputFixtureFinalization. Ticket 13 is complete. Both approved fixture dispositions and their focused checks pass, independent correctness/security and fixture/test-quality reviews report no findings, and the final explicit-path and all-files configured gates pass without changes. The 40 authorized root parameters, current installed package and unchanged producer/staging evidence remain applicable. No ticket-local blocker or resume action remains.

Bounded work: organize the production shortcut service, worker, generation, legacy broker and their actual shared input-transport/process/device and stock lifecycle/context/hook responsibilities under cohesive input owners. Do not leave an unexplained oversized production-input module for the test audit. Preserve live peer authentication, worker confinement, original generation and descriptor ownership, lock order, commit-before-reply, dead-client refusal, lost-reply semantics, release and teardown. One owner retains each mutable lifecycle. Probe orchestration remains only its approved later responsibility. Every resulting owned source/test/helper must meet the cap; no shims, mixins, numbered chunks, duplicated state or compression.

Verification: preserve cases/parameters/markers/assertions and their original tiers. Inspect effects before focused actual socket/peer/lock/FD/process/generation/release/confinement fixtures, then current noneditable installed import/launcher/refusal proof and affected producer/validator/resource consumers. Reuse earlier proof only for unchanged actual inputs. Grants in 05 and 11 cover only their exact existing fixture identities and effects, including affected reruns; they are not blanket root authority. Any other privileged fixture needs its precise request before execution. No real device/input, Docker/image/build/transfer, network/registry, system activation, live target, production userdata, Git or hook activation is authorized. Direct caps, explicit added paths, independent review and stable mandatory all-files gates follow settled edits. Final matching stock-image proof stays with 26.

Additional permission: the user explicitly approved the exact 25 shortcut-control and 15 directory parameters enumerated in Progress. Only their maintained control/directory helpers, original modes, 35/15-second bounds, private `/run` trees, numeric credentials/confinement, modeled device boundaries, owned sockets/files/children/FDs and cleanup are authorized. Test paths may move without changing identities or effects. No real device, mount, namespace, network, daemon, Docker, production endpoint or existing user data is included.

Approved final fixture scope: retain the original malformed-wire assertions while binding and cleaning the ordinary generation's private completion datagram endpoint. Retire only the optional historical `GOW_COMPLETION_BASELINE` injection and frozen-only loader/field/liveness branches, preserving all five current completion cases, behavioral assertions and cleanup. Explicit retired-mode use must fail clearly before resource allocation rather than produce a misleading current-code pass. Original snapshots and historical RED outcomes stay untouched. No other original fixture correction, production change, compatibility shim, reconstruction or new privileged scenario is authorized.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Service, worker, generation and legacy broker responsibilities are separate without changing admission, commit-before-reply, input release or cleanup.
- [x] Worker confinement, dead-client behavior and original generation ownership remain observable in existing fixtures.

## Blocked by

- [11: Production operations shared with diagnostics](11-runtime-shared-operations.md)

## Progress

### 2026-12-22

Moved shortcut service, generation, worker and legacy broker into defining
input owners without old-path shims. The service retains admission, its inspection
lock and commit-before-reply. The generation owns its worker, pin, grant and
teardown; its route owns ordinary publication and completion. Worker confinement
still precedes import, and release precedes close. The broker retains revocation;
diagnostic control owns only its private endpoint.

- The first ordinary selection reported 336 passes and 28 failures. The focused
  rerun passed 34 after fixing moved bindings and a shadowed descriptor helper.
  The original wire case still lacked its fixture endpoint, handled below.
- Three exact ticket 11 root transport cases passed. A completion/native session
  selection reported six passes and 11 failures at a moved `chown` patch; the
  11 passed after correcting the binding. Another 32 passed: nine ticket 05 root
  receipts, five legacy seed identities, 11 ordinary packet/capability cases,
  two staging/snapshot cases and five completion cases. The private-mount udev
  family and extra lifecycle root parameters remained unrun. The known ticket
  07 health-index failure was not rerun.
- Outside-checkout noneditable proof passed for all 397 source/wheel/installed
  resource bytes, defining imports, obsolete-owner absence, fixed launcher
  help/refusal and normal imports without probes. Actual legacy/native stages
  had 173/198 entries, each with 136 runtime modules plus the initializer.
  All five fixed launcher bytes, 53 checked host/common inputs and four runtime
  companions matched their applicable prior inputs. Prior X11 proof applies
  only to unchanged inputs.

### 2026-12-23

The exact private-root selection passed 39 of 40 on its first run. The confined
exec case failed because its extracted report file added a post-confinement
traversal requirement. Reading the report before confinement and invoking it
with the original `-c` removed that requirement. Only the affected case was
rerun and passed. Neither run skipped a case. The authorized selection was:

- [Control](../../../../../tests/integration/local/runtime/input/shortcut/test_control.py), 25 cases under the 35-second bound:
  `confined`, `unconfined`, `root`, `root-group`, `bounding-ceiling`; the single custom exec and restart cases;
  `parent-inactive`, `parent-action-only`, `parent-inactive-no-target`, `parent-action-only-no-target`, `parent-usable`;
  `disconnect-before-request`, `disconnect-peer-gone`, `disconnect-before-dispatch`, `disconnect-after-start`, `disconnect-after-stop`, `disconnect-after-clear`;
  `clear-owned`, `clear-preserve`; `prepared-count`, `prepared-total`, `prepared-size`, `prepared-owner`, `prepared-links` with `umask=0o077`.
- [Directory](../../../../../tests/integration/local/runtime/input/shortcut/test_directory.py), 15 cases under the 15-second bound:
  absent and existing safe directories; `run-owner`, `run-group-write`, `run-other-write`,
  `child-owner`, `child-group`, `child-group-write`, `child-other-write`; `run-link`, `run-file`,
  `child-link`, `child-dangling-link`, `child-file`, `child-fifo`.

Both [approved fixture dispositions](../research/input-fixture-boundaries.md)
were implemented:

- The [worker fixture](../../../../../tests/integration/local/runtime/input/worker/fixtures.py)
  binds private `completion-events` through generation teardown, then closes
  and unlinks it. Exception probes confirmed endpoint lifetime, original error
  propagation and FD restoration. All 40 focused construction, cleanup, protocol
  and completion cases passed, including the original non-object JSON, oversized
  packet and EOF assertions.
- The [completion tests](../../../../../tests/integration/local/runtime/input/shortcut/test_completion.py)
  retain all five current cases and retire the optional frozen loader and
  frozen-only branches. Both empty and nonempty `GOW_COMPLETION_BASELINE` values
  were refused at collection with exit 2, before allocation. The authentic
  four-file snapshot and historical RED outcomes are untouched and were not replayed.

Final collection retained 489 identities and their tiers. The wider audit
retained 486 test declarations and 3,340 assertions; only two approved loader
checks were retired. All 143 owned paths met the cap, with `input/lifecycle.py`
highest at 499 code lines. Independent source/security and fixture/test-quality
reviews found no remaining issues. The final 211-path supplement and all-files
gate passed unchanged after the fixture edits, superseding earlier annotation
and formatting failures.

Ticket 13 is Done. The final fixture edits left package bytes unchanged, so
installed and staging proof still applies. Matching 43/44 stock-image proof
belongs to [ticket 26](26-integrated-preservation.md).
