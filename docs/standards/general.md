# Shared coding and review standards

## Applicability and defaults

Read this standard for every change. Read [Python](python.md) for Python source, tests and tooling, [Nix](nix-nixos.md) for Nix expressions and build environments, [Batocera](batocera.md) for startup, display/input integration, emulator integration and userdata overrides, and [repository layout](repo-layout.md) when adding or reorganizing files.

This application packages complete official x86 Batocera with additive Wolf/GoW startup and input integration. Maintained Python lives in `src/batocera_gow/`, with non-Python inputs in `build-assets/` and tests in root `tests/`. Standards describe required policy for new or changed work, not measured compliance of existing code. Do not create frontend tooling, a managed host or application scaffolds to satisfy inherited template prose.

Configuration is authoritative for runtime selections, dependency pins, hook revisions, scripts, and exact rule settings. Use the documented command entry points, but read their configuration before changing behavior. Keep project dependencies and hook executables aligned. Review lockfile changes with their manifest changes and retain the applicable lockfiles in version control.

Replace a prescribed tool only through an approved policy change that preserves its relevant checks and updates configuration, locks and routing. Removing an inactive profile is different from disabling checks for existing application code.

## Code design

- Use names that describe domain concepts and observable actions. Consult root `GLOSSARY.md` once established. Use [domain-modeling](../../.agents/skills/domain-modeling/SKILL.md) when resolving terminology or considering a decision record. That skill owns ADR selection and format.
- Keep responsibilities small enough to explain without listing unrelated tasks. Put rules with the code that owns them. Separate domain decisions from filesystem, network, process, and UI operations when it makes the rules easier to test.
- Prefer existing conventions and dependencies. Introduce an abstraction for a demonstrated shared responsibility, not for hypothetical callers. Make dependencies explicit rather than hide them in mutable globals.
- Follow [dependency injection](dependency-injection.md) when passing configuration, assembling services, managing resource ownership, or creating request-scoped dependencies.
- Define boundary behavior. Handle missing values, invalid external input, cancellation, and relevant failure modes deliberately. Catch errors where the caller can recover or where a boundary can translate them into a useful result. Preserve the original cause when adding context.
- Keep a single source of truth for each fact. Derive values when practical instead of synchronizing copies. Remove obsolete callers and comments when changing an interface.
- Choose data structures and algorithms for the actual workload. Avoid needless copying, allocation, repeated I/O, and repeated computation. Measure before adding a cache or optimization that complicates correctness.
- Protect secrets and personal data at input, storage, and logging boundaries. Diagnostics should identify the failed operation without exposing credentials or sensitive payloads.

## Tests and review

Test observable behavior at the highest useful seam. Cover public outcomes, relevant boundaries, errors, invariants, state transitions, and regressions. Assertions should distinguish correct behavior from a plausible wrong implementation. Prefer a small integration test over a chain of mocks that only checks forwarding.

Keep tests independent and repeatable. Control time, randomness, filesystem state, and external services where they affect the result. Mock an expensive or nondeterministic boundary, not the rule under test. Test names should describe the condition and expected outcome. See the applicable profile for its runner and diagnostic reporting policy. Judge tests by observable behavior and regression risk; a coverage percentage does not demonstrate correctness.

Maintained runtime integration cases inherit the shared manifest, reached-stage
evidence admission and result reducer. Keep behavior, diagnostics, owned cleanup
and required visual review distinct. Missing required evidence fails acceptance,
including with verbose debugging off. Preserve original operation/error/errno,
obtained role pins and bounded private child bytes before classification or
teardown. Payload receipt, process exit, pipe EOF and actual observer coverage
are separate facts. Failed early reports must retain their original refusal
without inventing later-stage arrays or replacing it with a serializer error.
Exercise these contracts through real process/filesystem/protocol boundaries,
not source-wording, forwarding-count or self-reported-pass tests.
For emulator logs that can outlive their launcher, see
[test-only emulator launch supervision](batocera.md#test-only-emulator-launch-supervision).

Review the change as a future maintainer:

- Does it implement the requested behavior, including failure paths and compatibility effects?
- Do callers, tests, documentation, configuration, and locks agree with the new behavior?
- Are the tests capable of detecting the defect or behavior change, rather than just exercising lines?
- Are security, data-loss, resource ownership, and platform assumptions explicit where relevant?
- Can unnecessary state, dependencies, abstractions, or comments be removed without losing the behavior?

Required checks must pass. Prefer correcting code over suppressing a diagnostic. If a check is genuinely inapplicable or wrong, scope the exception to the affected rule and smallest useful location, explain why, and retain unrelated checks. Reassess exceptions during tool upgrades. Blanket disables and unexplained excludes are not substitutes for review.

### Integrity checks during development

Custom integrity hashing is limited to the original official Batocera input image. Do not hash project source, staged runtime, diagnostic helpers, planning documents, reports or generated archives, or require such hashes to authorize an experiment. Use the selected release/backend, ordinary file paths, build/run records and optional Git revisions to describe development work. Do not claim that a source revision proves a later runtime result.

Docker/OCI image and manifest digests are intrinsic identifiers, not custom project-work hash gates. They may identify an image or pinned upstream dependency. Keep real behavioral checks and resource-ownership protections; successful packaging alone does not establish startup, rendering, input or cleanup behavior.

For a verified `detect-secrets` false positive, prefer a line-scoped
`# pragma: allowlist secret` with a short provenance note. Use
`# pragma: allowlist nextline secret` when the literal occupies a full line.
Confirm the value against a public source or the repository's pinned public
input first. Never allowlist credentials, unverified values or an entire file.
If the file format forbids comments, review the specific baseline entry instead.

## Environment and verification entry points

Read [current tooling](../current/tooling.md) before selecting commands. Root `pyproject.toml` and `uv.lock` own the installed project and dependency environment. The supplied [hook configuration](../../.pre-commit-config.yaml) does not establish passing application checks. uv owns project environments and dependencies, not the OS interpreter.

Use only available, applicable checks within the authorized task scope. Installation may execute third-party code; hook environments are not sandboxes. Review packages, executable configuration and plugins before trusting them. Pins identify inputs, not proof of safety.

The execution lifecycle requires this gate before a ticket is Done:

```sh
pre-commit run --all-files
```

Report missing configuration or environment prerequisites rather than installing tools, inventing configuration or skipping absent checks silently. When hooks exist, inspect permitted fixes and rerun until stable. Hooks do not replace whole-project typing, behavioral tests or applicable Nix verification. Hook installation, Git operations and deployment require their own authorization.

## Image lifecycle

For a direct upload of a local project image to Wolf, use the checked-in
[upload command](../../README.md#upload-an-exact-local-image-to-wolf). For
separately authorized v44 beta registration and its managed service restart,
use the [beta registration command](../../README.md#register-a-current-v44-beta-copy).
Reuse these commands for repeated QA and deployment work. Fix missing behavior
in their maintained owners instead of writing per-run transfer or activation
scripts. Upload alone does not authorize registration or restart.

For the project Wolf host, restart the managed `wolf.service` when authorized
work requires it. The owner accepts disconnecting active sessions; activity
alone is not a reason to wait or ask again. Use the maintained operation and
verify service and catalogue health afterward. Do not restart the Docker
container directly, restart merely to clear an activation guard, or treat
restart permission as permission to delete data or change unrelated services.
If the maintained command cannot express the restart policy, update that
command through its owning spec rather than bypassing it.

During authorized project work, retire obsolete project Docker images when their actual uses end. Keep the current working set, not a historical collection of test images or copies retained only "just in case". A currently deployed image, an active build/test input, a required reusable base/dependency or a still-required exact recovery copy has a present use.

Establish ownership and freshly inspect all running/stopped containers, effective and on-disk application/service configuration, active operations and required recovery/base references before each removal. Remove eligible exact references with ordinary nonforce Docker operations; respect dependency refusals. A tag, age or logical image size does not establish obsolescence or physical reclaim. Preserve userdata, media, unrelated resources and necessary build/qualification/recovery records. Remote removal and service interruption need their own authorization. The [manual cleanup procedure](../../README.md#guarded-manual-cleanup) routes the guarded command to these owners, not a global prune or scheduled reaper.

## Documentation

Document contracts and non-obvious reasons, not a paraphrase of the code. Explain constraints, side effects, and relevant failure behavior at public boundaries. Update descriptions of implemented behavior when a change makes them inaccurate. Keep proposed behavior in planning documents, not in claims about current behavior.

Keep verification records readable without local artifacts: summarize the command or scenario, relevant observations, outcome and limits in maintained Markdown. Cite committed files or stable public sources, not ignored result JSON, logs, screenshots, `output/` paths or session-local artifacts. This applies to plain-text filenames and paths as well as hyperlinks; replace private artifact inventories with the findings they establish. Generic command examples may show generated inputs and outputs when needed to use the tool; they are not evidence citations.

Use direct prose, sentence-case headings, and no em dashes. Keep detailed standards here and route to them from agent guidance rather than copy them into every instruction file. Repository organization belongs in [repository layout](repo-layout.md); planning and lifecycle behavior belongs to the corresponding skills.

### README content

Root and directory `README.md` files are task-oriented entry points, not execution logs. Explain the component's purpose, how to use it, expected outcomes and constraints that affect safe use. Link to detailed topic documentation rather than copying it.

Keep selected verification findings and limits in the owning ticket, research or completion record, not a README or an inventory of runs and hashes. Generated reports belong under `output/`; summarize their useful findings in the maintained record. Include an exact value in a README only when the reader needs it to perform a documented task, such as selecting an immutable deployment image or reproducing a failure.

When verification status affects use, state the current limitation briefly and link to the supporting record. Preserve the distinction between verified and unverified behavior without narrating every attempt. Update or replace stale status instead of appending another run. Current-topic documentation should describe present behavior and relevant limits, with links to historical evidence rather than a copied run diary. Follow [repository layout](repo-layout.md#documentation-and-planning) for document placement.

### Useful diagrams

Prefer a Mermaid diagram when it makes a non-obvious flow, sequence, state transition or dependency easier to understand than prose alone, including in READMEs. Each diagram should answer a concrete reader question, such as which process owns a resource or how input reaches an emulator. Omit it when a short sentence, list or table is clearer; there is no diagram quota.

Use actual component names, meaningful arrows and only the detail needed for that question. Keep diagrams consistent with current behavior and update them when that behavior changes. Let nearby prose explain constraints or exceptions instead of repeating every node and arrow. Avoid decorative diagrams, trivial linear step lists and multiple views of the same information.
