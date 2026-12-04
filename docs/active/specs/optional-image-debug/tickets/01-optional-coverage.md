# 01: Remove mandatory coverage enforcement

**Status:** In progress

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Remove the numerical coverage floor and compulsory measurement/report receipts as acceptance dependencies. Migrate `pyproject.toml`, `scripts/check_python_coverage.py`, root `conftest.py`, `qualification_checks.LocalChecks`, qualifier/retained-review consumers and affected assertions together. Delete gate-only code rather than retaining a zero-percent checker or renamed measurement gate.

Keep explicit optional pytest-cov reporting. Reconcile current standards, tooling/test operations and affected lifecycle/agent references through their owning policy; preserve historical completed results, not an active eighty-percent requirement. Reuse [the coverage-owner audit](../research/behavior-based-test-audit.md#directly-found-mandatory-coverage-owners).

Required inputs are the current coverage/qualification callers and their behavioral tests. No prerequisite ticket or new image is required for this policy cutover. Coordinate shared qualification and guidance edits with their current owners.

Owner: CoverageCutover worker, coordinated by the implement-spec session. Authorized for this ticket's local source, tests, configuration and policy cutover. Inputs inspected: existing LocalChecks, retained qualification consumers, configured coverage defaults and owner audit. Own shared qualification, root configuration, current guidance and operations documentation during this tranche. Do not edit completed historical contracts or other tickets. Coordinator owns batch all-files verification. Resume by reviewing the actual coverage callers and implementing the complete optional-reporting cutover; no native, registry, deployment or Git authority is granted.

Follow the [execution and evidence lifecycle](../../../../../.agents/skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

- [ ] Ordinary behavioral tests and successful qualification do not require coverage instrumentation, JSON reports, measurement completeness or percentage receipts.
- [ ] A failing behavioral check still prevents acceptance; an absent or failed optional coverage report cannot change a successful behavioral verdict.
- [ ] Explicit optional coverage reporting remains usable without becoming a default acceptance gate.
- [ ] Gate-only implementation/tests and all directly affected enforcement callers migrate together; historical evidence retains its original meaning.
- [ ] Focused qualifier/CLI/retained-reader tests exercise missing optional measurement and real behavioral failure; current standards and command documentation agree with the cutover.

## Blocked by

None.

## Progress
