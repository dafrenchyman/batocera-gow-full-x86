# 20: Verify the 43.1 fixed Xwayland modeline

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Own the 43.1 resolution collector and saved evidence validator specified by the [mode contract](../spec.md#shared-case-inventory-and-command-interface). The existing authenticated X11 connection, bounded command runner and local resolution fixtures are sufficient inputs. This source and receipt change does not need the system adapter from ticket09. Ticket03 owns the focused packaged frontend comparison; ticket12 retains its full installed timing and mode matrix.

The collector and validator are verified locally. No worker or target
resources remain assigned to this ticket. Ticket03 owns the single legacy
frontend development check before packaging; ticket12 retains the full
installed mode matrix.

## Acceptance criteria

- [x] The 43.1 collector records the active fixed modeline from the authenticated display and retains the original bounded query output alongside stock mode, resolution and refresh queries.
- [x] Shared admission independently requires exact producer metadata and matching geometry. It accepts a valid fixed 60 Hz-class mode under a separately proven 120 Hz producer.
- [x] The computed rate accepts 59.86 Hz and the inclusive 59.75 and 60.25 Hz bounds. An outside rate fails even when stock correctly reports it.
- [x] Missing or ambiguous modelines, malformed or multiple stock tokens, and disagreement at stock's two-decimal precision fail closed. Accepted receipts retain original evidence. v44 behavior stays unchanged.
- [x] Focused process and receipt tests, the all-files gate and independent review pass. Installed display proof remains with tickets03 and 12.

## Blocked by

None.

## Progress

### 2026-12-09 22:39 UTC

The legacy collector retains the stock `xrandr --current --verbose`
output on the authenticated screen. The shared reducer calculates refresh
from the sole current progressive mode's clock and totals, then compares
the stock answers at their two-decimal precision. It does not compare
that rate to Wolf's independently checked producer rate.

The focused resolution process, saved review refusal and native frontend
tests passed, 34 in total. All nine `pre-commit run --all-files` hooks
passed. Review confirmed that old 43.1 receipts without modeline proof
cannot pass as revised evidence and that v44 admission is unchanged.
The process tests model X11 and stock stdout; they do not prove a real
display. No Wolf operation ran for this ticket.
