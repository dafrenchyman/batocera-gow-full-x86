# 04: Native image delivery and reception

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use 02’s checked transport and 03’s storage/target contracts to separate native delivery from coordinator and dispatch code. Keep image reception, stream admission and child ownership cohesive. Use bounded existing `test_native_delivery.py`, `test_native_transfer.py` and image archive fixtures rather than an actual remote image transfer.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: NativeImageDelivery. Both original acceptance outcomes are complete. Tickets 02 and 03 supplied the checked transport, common storage/records, owned-state and namespace inputs. No implementation resume point or missing execution input remains for this ticket; return scheduling to the coordinator.

Bounded work: separate host native delivery/admission and target reception from coordination/dispatch while keeping each stream and child lifetime cohesive. Preserve resident reuse versus cold transfer, all existing envelopes, deadlines, archive/capacity admission, original failures and unresolved reservations. No real image transfer, Docker use, image builds, privileged execution, registry, remote target or Git operation is authorized for this ticket. The earlier builder grant covered ticket 03's bounded fixture only.

Verification disposition: focused source/test/helper cutover, final affected checks, current noneditable-wheel/resource proof, direct size checks, stable explicit-path hooks, final review and the mandatory all-files gate are complete. Preserve the eight unrelated original assertion failures recorded below. They are not aggregate passing suites, new delivery behavior or permission for a semantics repair.

Plan review: the sender's pump and both children move together to `native/delivery/sender.py`; local storage admission moves separately from transport. The shared authenticated Docker storage context must stop host admission importing target dispatch. The complete receiver and its entered/settled receipts move to `remote_payload/native/image_receiver.py`, borrowing only request, remaining time, storage admission and exact-image inspection. Session-level transfer admission, receipt recovery and reservation protection move together behind an explicit borrowed session contract, without another finalizer. Archive parsing and producer metadata admission get focused owners if needed for the cap. Test families and reusable fixtures move with these owners. Retained coordinator, development/session and unrelated target observations remain assigned to tickets 07 and 05.

Existing behavior tests are the approved seams for this refactor. Capture the three affected modules' complete collection before editing, preserve their test bodies and decorators, then compare normalized test/parameter identities after the move. The focused final selections must include resident versus cold preparation, admission refusals, original failure/reservation protection, large source framing and real local exit/EOF/descendant settlement. The installed smoke must use a fresh noneditable offline wheel and both native loader modes plus the independent deployment ZIP. No actual daemon or remote transfer is needed or authorized.

## Acceptance criteria

Source obligations: [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] Exact resident-image reuse and cold transfer remain distinct; the existing size, capacity, deadline and archive admissions still apply on each side.
- [x] Cold-transfer tests preserve the admitted image, actual exits and EOF, descendant settlement, and original failure or unresolved reservation when a transfer cannot be proved complete.

## Blocked by

- [02: Native transport and checked loader cutover](02-native-transport-loaders.md)
- [03: Owned target state and dispatch](03-owned-target-dispatch.md)

## Progress

### 2026-12-22 00:10 UTC

The focused selections retain eight unrelated assertion failures, not an aggregate passing suite. Their original behavior and assertions are unchanged:

- `test_state_cleanup.py::test_real_stream_settlement_receipts_govern_owned_helper_cleanup[unreadable-receiver]` expects removal after replacing `receiver` with `None`. Before this ticket, `target.py`'s `_image_stream_receipt()` already called `record(settled.get("receiver"))` on both receipt-only and cleanup paths. That rejects `None` before removal. AST comparison of the captured pre-edit receipt and `image_remove_state()` against their current owners proves the same executable flow after the owner-call migration. This is not a new failure, a passing cleanup case or permission to change removal semantics.
- Six parameters of `test_preparation_admission.py::test_incompatible_image_refuses_before_native_allocation` and `test_preparation_admits_selected_applicable_scope_only` hard-code `frontend/full` revision 2. The unchanged case contract requires revision 3, so the original local-image admission refuses before their expected `transport/lifecycle` result. `NativeSession._inspect_selected_image()` and its admission function were not changed. No assertion, case revision or admission order was repaired.

Implemented owners:

- `host/native/delivery/{admission,archive,capability,contracts,errors,preparation,producer,sender}.py`, with an empty-export package initializer. The sender retains its pump, sole readers and both child lifetimes. Image preparation borrows current foreground state and the existing pinned-state removal callback; it neither finalizes the session nor owns a second reservation.
- `common/docker_storage.py` owns the original bounded Docker command/storage context. Host admission no longer imports target dispatch. Target operations reuse that concrete context, preserving existing endpoint/command specializations and the original deadline.
- `remote_payload/native/image_receiver.py` owns the complete receiver, decompression, bounded archive admission, child/pipe settlement and entered/settled receipts. Storage admission and entered publication still precede receiver construction. Target dispatch only admits the state and calls this owner.
- Archive parsing stays intact; durable producer metadata admission has its own owner. Shared stock path accounting uses the same parser rules rather than a second validator.

Moved the delivery and archive test families into `tests/integration/local/native/delivery/`, with `archive_fixtures.py`, `preparation_fixtures.py`, `stream_fixtures.py`, `target_fixtures.py`, `receipt_fixtures.py` and fixture-only `conftest.py`. Fifteen unrelated coordination/runtime test functions remain in `test_native_transfer.py`. Dependencies on unchanged coordinator, qualification, output and cleanup test helpers remain for their approved later tickets. Existing oversized `native_preparation.py`, target observations/dispatch and retained transfer tests are not claimed as full-tree cap delivery. Tickets 05 and 07 own those remaining responsibilities.

LSP references were reviewed before the exported archive/error/stream/admission moves. The supported archive file rename generated incorrect `host.archive` imports; these were corrected to the defining owners. Literal source names, both loader maps, dependency order, deployment ZIP membership and fixture paths were reviewed separately. All direct consumers cut over without shims or re-exports. Current tooling/layout and test selection documentation now name the delivered owners.

Collection used `.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q`. Before editing it selected `test_native_delivery.py`, `test_native_transfer.py` and `test_native_image_archive.py`. Afterward it selected the new delivery directory and retained `test_native_transfer.py`. Comparing multisets after removing only node paths gave exactly the same 207 test/parameter identities, without missing or duplicate cases. The final comparison also passed after fixture/clock migrations.

Observed behavioral commands used the same Python/pytest prefix, `-q` and independent owned temporary roots:

- Archive, capacity, reuse, preparation cleanup and state cleanup modules: **8 failed, 72 passed in 31.49 seconds**. One failure was the moved fake clock not yet reaching its new owner; seven were blocked by a malformed checked-loader dependency tuple. These extraction mistakes were corrected without changing assertions.
- The affected failures plus pipeline, deadline, stream-admission, checked-source and private-receipt modules: **31 failed, 23 passed in 39.54 seconds**. The remaining blocker was the executable peer importing an already installed synthetic receiver before restoring its real package parents. Its maintained import order was corrected. A real-stream tracer then passed in 0.58 seconds with exits, EOF and settlement.
- Only the remaining 30 failed nodes were rerun: **1 failed, 29 passed in 39.93 seconds**. The one retained failure is the unchanged unreadable-receiver assertion described above. The passes include all three escaped-descendant boundaries, backpressure versus source stall, original receiver failures, independent byte/archive/memory refusals, the large checked-source image stream and all six private receipt modes. Earlier unaffected passing cases were not repeated.
- Preflight/preparation admission and the selected deadline, fixed local/local-storage, deployment payload, additive-inventory, combined-receiver and installed-consumer callers: **7 failed, 63 passed in 57.85 seconds**. The seven retained case-revision assertion failures are described above. This batch completed without timeout and was not repeated.
- After removing the coordinator type cycle and making the existing checked-container-ID narrowing explicit, the affected reuse/cleanup, two lost-receipt modes, all checked-source cases, fixed local-storage, exact-container absence and export tracer selection had **39 passed and one fixture setup error in 34.34 seconds**. The final export node in that discontiguous mixed-path selection did not receive its feature fixture. Its standalone feature selection then passed in 0.06 seconds, exercising the moved producer helper without changing the test.

The source preservation review found the sender class/API unchanged at AST level, all 15 receiver methods unchanged apart from the borrowed-context annotation, and all 11 shared storage methods unchanged apart from the explicit consuming-state resolver. Receipt observation/removal matched the captured pre-edit executable AST. Final static review replaced the type-only coordinator dependency with narrow borrowed image contracts, not a diagnostic suppression or coordinator extraction.

The direct code-line checker passed every new focused source/test/helper owner. The largest is archive parsing at 492 code lines; sender and receiver retain their complete lifetimes below 500. The full-tree cap hook remains inactive for ticket 25.

A fresh noneditable wheel built with existing cached Hatchling 1.27.0 and trove-classifiers, without downloads or dependency installation. Offline installation used a disposable Python 3.14.0 environment. From outside the checkout, `native_executable_fixtures/installed_native_transport.py` passed installed-origin and coordinator-independent import assertions, the isolated SSH source frame, both fixed local entry modes, the separate deployment ZIP under `-I -S`, read-only native commands and no-write cleanup preview. The final callback-only source adjustment requires one last current-wheel smoke, not a Docker/image operation.

The first explicit-path hook supplement passed Ruff check/format, strict mypy, Prettier and Detect secrets but failed Basedpyright on a new type-only coordinator cycle and the checked-ID narrowing. Those findings were addressed at their source. Whole-project mypy then passed all 562 configured source files, and Basedpyright reported zero errors. The final stable explicit-path and mandatory all-files gates remain pending. No whole behavior suite, real Docker operation, image build/transfer, builder run, privileged operation, SSH/live target, service action, hook activation or Git command ran.

### 2026-12-22 00:17 UTC

Ticket 04 is complete. Both original outcomes have directly applicable proof despite the eight preserved assertion mismatches above. No required ticket outcome remains unverified.

The final affected preparation selection passed 15 cases in 19.96 seconds. It exercised exact resident and cold paths, missing producer metadata on each path, pipeline/identity/busy failures, original cleanup-failure precedence, the original absolute deadline and actual lost-response receipt recovery. The final reservation-construction adjustment then passed five focused cases in 8.94 seconds, covering resident/cold use, lost allocation responses and original failure under failed cleanup. The reservation now receives its unchanged fixed ID at construction instead of immediately mutating it afterward; transfer case IDs and tokens are unchanged. This kept the session adapter within its configured statement limit without compressing code, suppressing a rule or adding a cleanup owner.

The final collection comparison still has all 207 original test/parameter identities. The direct checker passes every new source/test/helper owner, including `contracts.py`; archive parsing remains the largest at 492 code lines. The retained oversized session/coordinator, target observations and unrelated tests remain explicitly owned by the later approved tickets, not grandfathered under an activated cap.

Rebuilt and reinstalled the final noneditable wheel using only the same cached backend and offline tools. An exact membership/byte comparison found all 177 current package Python resources in that wheel, without project hashing. The installed smoke from an outside directory passed again in 2.99 seconds, including all new module origins, coordinator-independent imports, checked SSH framing, both fixed local modes, the isolated deployment ZIP, read-only native commands and no-write cleanup preview. Builder/runtime sources and invocations did not change; no new builder or stock-image proof is claimed or required by this cutover.

Final explicit-path hooks covered all 51 added/changed Python paths below and the four maintained Markdown paths. Ruff check/format, whole-project strict mypy, Basedpyright, Prettier and Detect secrets passed unchanged; the selected-file Nix hooks had no applicable inputs. The required final command also passed unchanged:

```sh
uv run --frozen --no-sync pre-commit run --all-files
```

Ruff check/format, strict mypy, Prettier, Alejandra, Basedpyright, Statix, deadnix and Detect secrets all passed. The supplied timers reported 36 seconds for the explicit supplement and 205 seconds for the all-files gate. No hook was weakened, installed or activated. The final documentation-only `pre-commit run prettier --files docs/active/specs/python-structure/tickets/04-native-image-delivery.md` also passed unchanged.

Final review found one owner for each sender/receiver stream and child lifetime, unchanged admission and failure precedence, original deadlines and pinned ownership, no alternate finalizer and no old-path compatibility imports. The concrete storage base owns bounded Docker/storage operations, not partial cleanup or mixins. Narrow image contracts remove the coordinator import cycle. The eight retained assertion failures still have their original prerequisites and expectations and are not reported as passes.

Exact added/changed files, using brace expansion only to shorten repeated prefixes:

```text
src/batocera_gow/common/docker_storage.py
src/batocera_gow/host/native/delivery/{__init__,admission,archive,capability,contracts,errors,preparation,producer,sender}.py
src/batocera_gow/host/native/transport/{delivered,loader,sources}.py
src/batocera_gow/host/remote_payload/native/{image_receiver,request,target}.py
src/batocera_gow/host/{build,integration_system,native_integration,native_preparation,remote}.py
tests/integration/local/native/__init__.py
tests/integration/local/native/delivery/{__init__,conftest,archive_fixtures,preparation_fixtures,receipt_fixtures,stream_fixtures,target_fixtures}.py
tests/integration/local/native/delivery/{test_archive,test_capacity,test_checked_source,test_deadlines,test_export,test_pipeline,test_preflight,test_preparation_admission,test_preparation_cleanup,test_private_receipts,test_reuse,test_state_cleanup,test_stream_admission}.py
tests/integration/local/{test_additive_inventory,test_development_snapshot,test_image_qualification,test_native_local_root_recovery,test_native_transfer,test_saved_proof_integrity}.py
tests/integration/local/build_executable_fixtures/{local_storage_proof,native_delivery_peer}.py
tests/integration/local/native_executable_fixtures/installed_native_transport.py
docs/current/tooling.md
docs/standards/repo-layout.md
tests/README.md
docs/active/specs/python-structure/tickets/04-native-image-delivery.md
```

Removed the superseded `src/batocera_gow/host/{native_delivery,native_image_archive}.py` and `tests/integration/local/{test_native_delivery,test_native_image_archive}.py`. Their consumers use the defining owners directly. No source-only tranche, required artifact proof or implementation work remains for this ticket.
