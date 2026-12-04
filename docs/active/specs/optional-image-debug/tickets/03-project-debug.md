# 03: Add startup-selected bounded project diagnostics

**Status:** Pending

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Implement `GOW_DEBUG=0|1` once at startup and deliberately propagate it through environment construction, privilege drop, launchers and wrappers. Ordinary gameplay defaults off. Emit bounded newline-delimited allowlisted project events through existing stderr for startup/refusal, DuckStation renderer/platform/correction decisions and Winebus stage/result.

Required inputs are existing startup/runtime and wrapper boundaries, including `runtime/duckstation_wrapper.py` and `runtime/xenia_wrapper.py`. Reuse current errors and safe collectors. Integration CLI default-on/off wiring lands with ticket05, which consumes this real runtime policy; this ticket must independently support ordinary startup-selected diagnostics.

Keep raw attributed child output separate and private. Do not dump environments/argv/media paths, add a logging service, change stock verbosity or introduce persistent/live-toggle configuration. [Exploration](../explore.md#shared-project-debug-policy) and the parent own policy.

Owner: Unclaimed. No prerequisite ticket blocks this slice. Before claiming it, verify the required inputs and applicable resource authority; missing inputs block the affected work rather than becoming a passing skip.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Missing policy is off, valid values are resolved before startup and malformed values refuse with an actionable error.
- [ ] Actual startup and affected wrapper subprocesses receive the selected policy across exec/privilege boundaries.
- [ ] Events have bounded writers and allowlisted fields; ordinary actionable errors and mandatory failure facts remain available with debug off.
- [ ] On/off cannot alter renderer, configuration, inputs, recovery, process lifetime, deadlines or success predicates.
- [ ] Parsing/propagation/privacy tests and fresh-session affected smoke on both selections distinguish on/off without duplicating every scenario; documentation describes activation and limitations.

## Blocked by

None.

## Progress
