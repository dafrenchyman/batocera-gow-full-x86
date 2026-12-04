# Research: stock-worker shutdown fixture

## Question

Why can the modeled shortcut child stop acknowledging TERM, and does the actual idle stock loop show the same problem through our real parent watcher?

## Context

[Ticket09](../tickets/09-v44-qualification.md) owns the integrated source gate. Its first complete-suite attempt after inspector repair stops after3544passes and one capability skip. The TERM case times out waiting five seconds for a stopped receipt. No OOM occurred. The historical child stack and signal destination were not captured.

## Method

Python3.14.0, owned local children, actual Unix sockets and thread signals. Existing production `run_child` remains real. Stock construction and kernel/device boundaries are modeled. A new routed-signal experiment captures stacks before recovery. A separate discriminator loads the entire retained unchanged stock module and exercises its actual idle `_run` with real `poll(None)` and genuine parent stop/EOF. No Docker, SSH, devices or native session is used.

Read Python's [handler execution](https://docs.python.org/3.14/library/signal.html#execution-of-python-signal-handlers), [thread rules](https://docs.python.org/3.14/library/signal.html#signals-and-threads), CPython3.14.0 [pause implementation](https://github.com/python/cpython/blob/v3.14.0/Modules/signalmodule.c#L406-L415) and Linux [signal routing](https://man7.org/linux/man-pages/man7/signal.7.html).

## Evidence

The routed-signal control captured main blocked in `signal.pause()` and the watcher in select before recovery. The corrected control exercised watcher-targeted TERM, process-directed TERM and parent EOF without recovery. A separate unchanged-stock idle discriminator captured actual `poll(None)` before real parent stop/EOF. The results and limits below preserve the causal distinction; throwaway scripts and bytecode were removed.

## Findings

The old model installs an exception-raising TERM handler, announces readiness and waits indefinitely in `signal.pause()`. Actual watcher-targeted TERM leaves a new diagnostic child blocked there. Main is in Linux pause and the watcher is in its ordinary select. Only a later main-targeted recovery signal produces stopped, normal cleanup and exit0. This supports pending Python handling behind the indefinite wait; no interpreter pending flag was directly inspected.

The existing model has active mouse movement. Exact stock `_mouse_timeout` polls finitely for that state, unlike the old fixture. Replace only the modeled indefinite wait with `select.poll().poll(50)`. Keep handlers, readiness, protocol, deadlines and assertions unchanged. Corrected routed TERM, process TERM and EOF all complete without recovery. All18 existing focused lifecycle controls pass; targeted Ruff and unchanged-format checks pass.

Stock is not universally finite. With idle mouse and no delayed work, actual `_run` uses `poll(None)`. The independent discriminator reaches that exact state, captures main at stock polling and the real watcher waiting, then exercises genuine parent stop and EOF once each. Both complete without external TERM, signal-mask changes or recovery. Stop acknowledges in0.0397seconds; EOF completes in0.0323seconds. This does not justify a production patch or guarantee every possible schedule.

The historical full-suite timeout remains unattributed. The proved fixture mismatch is corrected; a real idle-parent hang was not observed. No production or Batocera source changes were made.

## Dead Ends / Failures

- Do not replay the original failed full suite simply to confirm its failure.
- Do not infer that artificial watcher-targeted delivery proves the actual parent path hangs.
- Do not claim all stock loops poll finitely or change production deadlines.
- Focused coverage retains89 warnings for removed copied `/run` sources. Its95 validated fragments are not a complete-source line-floor result. No warning is suppressed.

## Reusable Artifacts

The existing TERM/EOF, real-parent modes, disconnected-client transitions, clear-generation and complete transport controls remain unchanged. Retained method text and stack evidence allow the causal result to be reviewed without keeping executable scaffolding.

## Decision Impact

Only `tests/integration/local/shortcut_stock_service_fixture.py` changes. The production shutdown path remains untouched. All owned experiment children, scratch and copied runtime are absent; peak observed memory274,550,784bytes and zero OOM events. Historical failed scratch is preserved.

Run the next integrated gate after this reviewed correction. Collect all test failures in that pass rather than stopping at the first one. Normal-image and physical-client qualification remain separate gates.

## Follow-Up Questions

No production shutdown change is supported by these observations. Historical signal attribution remains unknown but does not block the faithful fixture correction. Full-suite/canonical coverage results and subsequent normal-image acceptance are still required.
