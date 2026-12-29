# Research: Input fixture boundaries

## Question

Determine whether ticket 13's malformed-wire fixture failure is an extraction regression or an older setup conflict, and whether its optional frozen-source RED replay has an available, compatible input. The user subsequently approved and authorized the two narrow dispositions below.

## Context

[The Ready spec](../spec.md#testing-decisions) preserves test assertions and prerequisites, with the exact approved ticket 05 and ticket 13 exceptions. [Ticket 13](../tickets/13-stock-shortcut-legacy-input.md#progress) records implementation and verification of both input fixture dispositions. Its separate 40-parameter root grant does not authorize broader fixture changes.

## Method

Read the current worker fixture, modeled target, packet implementation and completion loader. Inspected the original project-history edits that introduced modeled terminal-event delivery on November 27 and the real malformed-wire test on December 10, before this specification. Read the completed stock-input research for the historical RED purpose. Used the implementation worker's retained pre-13 comparison and missing-input observation; did not rerun the known failure, rebuild an old producer, access an image or execute historical code.

## Evidence

### Ordinary malformed-wire fixture

- The original [ordinary generation fixture](../../../../../tests/integration/local/runtime/input/worker/fixtures.py) created the modeled stock files, directory descriptor and control socket pair without binding `completion-events`. The approved correction now binds that exact private endpoint before lifecycle construction, retains it through `owner.close`, then closes and unlinks it. Registered cleanup also releases successful allocations if later setup fails.
- [The modeled target](../../../../../tests/integration/local/runtime/input/worker/stock_fixtures.py) sends every `EV_SYN/SYN_CONFIG` marker to that private filesystem datagram endpoint. It models external event delivery, not an input device.
- [The real packet boundary](../../../../../src/batocera_gow/runtime/input/worker/protocol.py) emits that marker before receiving and validating the parent command.
- [The existing malformed-wire test](../../../../../tests/integration/local/runtime/input/worker/test_protocol.py) constructs the ordinary generation, then checks non-object JSON, an oversized packet and EOF through that boundary. Ticket 13 observed missing-endpoint failure before those assertions.
- The original November 27 model edit added the same unconditional datagram send. The December 10 test edit changed the existing case to construct the generation and call `drain_target` before each of the same three refusal assertions. The retained pre-13 fixture has no matching receiver. This setup conflict predates the structural cutover; restoring it is not merely repairing a moved binding.

The implemented correction is one ordinary-user `AF_UNIX/SOCK_DGRAM` receiver at `tmp_path/completion-events`. Every test, parameter, request, expected exception and assertion is unchanged. No application behavior, root operation, device or production endpoint changes.

### Optional frozen-source RED replay

- The former [completion fixture](../../../../../tests/integration/local/runtime/input/shortcut/test_completion.py) normally constructed the current generation. Only `GOW_COMPLETION_BASELINE` selected a separate `stock_shortcut_service.py` through an importlib loader under the current runtime package.
- That loader executed the source unchanged without supplying an isolated historical dependency tree. Old imports therefore could not be assumed compatible with the clean internal-module cutover. Compatibility aliases would contradict the approved no-shim contract. The loader and its frozen-specific field/liveness selection are now retired, not reconstructed.
- [The completed stock-input research](../../../../completed/specs/batocera-v44-upgrade/research/stock-game-input.md) records the original source221 RED result: destruction preceded consumer completion. That historical result is not new execution evidence and must not be rewritten.
- Further project-local discovery recovered the authentic four-file legacy snapshot at `output/diagnostics/v44-stock-input05/effects121/native/graceful234/baseline/`: `native_semantic.py`, `native_semantic_stock.py`, `native_ordinary.py` and `stock_hotkeys.py`. The producer is not wholly lost. The former loader requested a different, absent filename, `stock_shortcut_service.py`. The original `native_semantic.py` imports additional historical `input_transport`, diagnostic, keyboard, gamepad, lifecycle, resource and udev owners not supplied by that four-file snapshot. No complete matching dependency boundary has been recovered or executed; this is narrower than claiming every old input absent.
- All five current completion cases retain their behavioral assertions and pass after retirement. Exactly two loader-only availability assertions retire with the loader. An explicitly supplied retired setting, including an empty value, raises a clear collection-time usage error before fixture socket, descriptor or child allocation. Both negative CLI invocations exited 2, not a misleading current-source GREEN. Frozen replay interoperability remains unverified.

## Findings

The ordinary wire case has an older missing external-model endpoint. The user approved and authorized exactly that fixture correction: bind the private datagram endpoint through cleanup, with every malformed-packet assertion and all production behavior unchanged. Other old fixture repairs remain outside this exception.

The current completion guarantees have observed proof. The historical injection has a filename and incomplete dependency-boundary problem. The user approved retiring only that optional mode, retaining the five current cases and their behavioral assertions, with no old-path alias, rewritten frozen producer or new RED claim. Existing historical source and outcomes remain intact.

## Dead Ends / Failures

Do not rerun the known malformed-wire failure without restoring its setup or approving another disposition. Do not infer frozen interoperability from the five passing current cases. Do not rebuild source221 from current source or silently retain compatibility modules to make a historical snippet import.

## Reusable Artifacts

The maintained current fixtures and protocol implementation linked above are the reproduction seams. Ticket 13 retains exact command/result inventory, the unchanged wheel's applicability, focused exception-cleanup observations and final configured-gate disposition. No additional runtime experiment or permanent frozen producer was created for the historical replay.

## Decision Impact

Both narrow fixture decisions are approved, explicitly authorized and implemented. The private endpoint spans the existing fixture lifetime, and only the historical injection mode/branches are removed. All current malformed-wire and completion guarantees remain. Explicit retired-mode use fails instead of silently running current code as historical proof. The Ready spec contains these bounds; ticket 13 owns the observed final verification.

## Follow-Up Questions

None for these two fixture topics. Any future historical replay needs its own complete authentic input boundary and authorization; current completion passes do not supply historical evidence.
