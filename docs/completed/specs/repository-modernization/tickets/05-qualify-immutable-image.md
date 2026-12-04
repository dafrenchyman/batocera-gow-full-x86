# 05: Qualify one immutable image

**Status:** Done

## Parent

[Repository modernization](../spec.md#one-command-image-qualification)

## What to build

Deliver the installed external `batocera-gow-qualify` command as one complete operator workflow, following the parent's approved [qualification contract](../spec.md#one-command-image-qualification) and [verification requirements](../spec.md#external-image-qualification-command). Keep pytest, coverage and development dependencies outside the final runtime image.

Select a complete successful normal build manifest and carry its exact immutable image identity and current source inputs through every phase. Reject missing, invalid, stale or conflicting provenance and a missing/wrong local image before effects. Reuse the normal build's successful full saved-image preservation evidence truthfully as reuse, not another inventory execution. Preserve the existing before-promotion inventory gate. Reuse `host/native_freshness.py`, the build boundary and current-input checks rather than inventing another fingerprint contract.

Run the full configured local-safe suite and the independent fresh complete-application line gate from `scripts/check_python_coverage.py`. Keep the minimum 80% line floor, full applicable denominator and separate branch reporting. A numerical pass does not waive incomplete, invalid or lost measurement. Do not merge historical/native runs, change source admission or run the live qualifier recursively from ordinary pytest collection.

Exercise real packaged imports, production dependencies/resources and supported command/check-runtime smoke in bounded owned disposable containers using the exact selected image. Reuse `build-assets/runtime/check-runtime.sh` and maintained runtime inspection behavior. Any additional packaged checker must be ordinary checked source delivered ephemerally, not an embedded unchecked program, host implementation substitution, development environment or new permanent helper installation. Missing mandatory prerequisites are nonpassing, not fake successful helps.

Resolve `HostSettings` once with the existing explicit dotenv/environment precedence. Require deliberate native/target/root authorization before remote activity, independently of configuration. Use `host/native_preparation.py` for one verified image preparation/reuse and its native session service for serial independent frontend, all five receivers and all seven required emulator variants across six backend rows. Preserve existing assertions, shared PSX selection, read-only media eligibility, permitted no-media dispositions, finite deadlines, ownership, interruption, evidence and cleanup. Do not replace the independent receiver runs with the CLI's combined receiver case or add retry/fallback qualification.

Publish one private sanitized image/source-bound report with actual phase outcomes and evidence references, reused preservation provenance, explicit untested media coverage, drift and owned-cleanup state. Local or packaged failure prevents native launch; later unexecuted phases remain not-run. Missing prerequisites, interruption, drift, incomplete evidence or cleanup and required failures are nonzero. Only all required phases passing under the existing no-media policy with complete cleanup may exit zero. Diagnostic/subset results never claim full qualification. Preserve all failed-attempt evidence and report server-side versus unobserved client/media limits.

Include meaningful consumer-visible regressions for refusal before effects, failed-phase barriers, between-phase input drift, interruption/cleanup failure and honest no-media outcomes. Reuse existing installed/freshness/archive/runtime/native seams; do not add wiring, mock-echo or source-spelling tests. New maintained application code joins whole-source lint/type/docstring checks and the complete coverage denominator. Update the existing README, testing guide and current application/tooling topics with the actual installed invocation, prerequisites, report, scope and observed limits once exercised. Coordinate these shared documents and source-sensitive build inputs with the integration owner before the final build.

The command must not implicitly build or download an environment, publish, deploy, register, rewrite Wolf configuration, restart services, auto-fix or retire images/output. Its permissions cover only the approved owned check containers, existing authorized native resources and private results; no Git mutation or broader host/service permission is supplied.

Creation, implementation and bounded verification were explicitly approved. The diagnostic source scheduling hold was released after independent cleanup/preservation review, not because a startup cause or ordinary-image pass had been established. Actual installed cutover/native services and coverage inputs were required, regardless of ticket labels. Final image/native and measurement outcomes were accepted only after their separate gates passed.

The dedicated host-only `qualification_process.py` supervisor fixes an observed process-ownership defect. Before repair, `SystemProcesses.run` returned zero in 0.0158 seconds after a target detached a child; that child remained alive. A separate Linux subreaper positively owned and removed the leak while preserving an unrelated guard. Sampled ancestry was insufficient. Only the dedicated supervisor now enables subreaping and resets inherited ignored `SIGCHLD` to default before spawning. Kernel-adopted children stay owned until `waitpid`; `ECHILD`, not sampled group absence, proves completion. Normal exit and control-socket EOF clean descendants. Observation/signal failures remain non-success; unresolved supervision retains ownership for deliberate recovery. Caller signal disposition and runtime `ProcessTree` are unchanged. Stdio, environment, cwd, status and SIGPIPE/SIGXFSZ defaults retain their contracts.

The ignored-SIGCHLD regression initially recorded one failed and 33 passed in 26.57 seconds, timing out instead of returning 23. After repair the actual focused `pytest --no-cov -q tests/integration/local/test_image_qualification.py` passed 34 tests in 18.15 seconds. All six default/ignored-SIGCHLD normal/timeout/interruption cases observed owned-process absence, unrelated guard survival and no guardian children. Positive/negative status, replacement decoding, environment/cwd, real shell SIGPIPE exit and fixed exec refusal passed; scoped Ruff/format/strict mypy passed. An earlier direct normal assertion remains unexplained because its ephemeral observation was unavailable; an earlier interruption fixture timeout remains failed. Those results do not become image qualification.

Final coordinator acceptance used the recorder-free normal image `sha256:1709a0f90f08166bb84ff3919377e923e54bd75c9c4042e0267ddf83d43a376c`. The actual installed `batocera-gow-qualify` returned zero in 1,646.02 seconds with every phase passed, unchanged inputs and complete cleanup. Fresh coverage was 9,885/12,236 lines, 80.78620464203988%, all 53 modules and zero exclusions; branches remained separate at 2,891/3,780. Exact-image packaged checks passed for 17 runtime modules, six production dependencies, nine resources and supported help/check-runtime; the owned container was independently absent. Preservation was truthfully reused from the successful normal saved-image gate. A coordinator wrapper caught its own `SystemExit(0)` and returned one; this was not a command failure or authorization to rerun.

All 13 separate native case reports were non-diagnostic, bound to that image and source, and complete. Independent review verified 95 artifacts, five separate receiver passes and frontend success. NES, SNES, Atari, both DuckStation variants and xemu observed stock launch/display, live pinned identity, native Guide+Start and launcher-zero termination. Mega Drive remained untested without compatible media. All 13 owned containers/state paths were absent; Wolf config and infrastructure identities/start times/restarts/images, 501 historical measurements and private settings were unchanged. Post-document verification passed 2,061 tests/11 skips and the same independent line score, with all 2,518 fresh fragments audited. Whole-source static, all-files and 240-path supplemental hooks passed; the supplement passed unchanged twice and reviewed secret classifications stayed unchanged. Review found no blocker. Ticket05 was Done for its command before the separate ordinary-native failure was resolved by [ticket04's authorized retry](04-whole-outcome-verification.md). Neither outcome establishes a historical cause, deployment or universal stability.

## Acceptance criteria

- [x] The installed command follows the existing host settings/CLI conventions; help/import/default test collection are inert, and absent/conflicting native authorization refuses before remote activity.
- [x] Real consumer checks reject missing, stale or conflicting image/source/provenance inputs before effects and detect drift before native launch and at completion. Every executed image check uses the same exact immutable ID.
- [x] The full local-safe suite and independent fresh complete-source line gate run outside the image, retain the >=80% line floor and branch reporting, and invalid/incomplete/lost evidence cannot become qualification.
- [x] Exact-image packaged imports, dependencies, resources and supported smoke checks execute with stock production dependencies in owned containers; no host/test implementation masks a missing runtime dependency, and all owned containers are removed.
- [x] The maintained native session performs verified preparation/reuse followed by independent serial frontend, five receiver and seven emulator-variant cases with unchanged assertions, PSX selection, media eligibility and safe cleanup. Permitted no-media results remain explicitly untested rather than passes.
- [x] A sanitized private aggregate binds the actual image/source and each phase's evidence, preservation reuse, drift and cleanup. Failed/interrupted/incomplete phases are nonzero, later phases are visibly not-run, and local/packaged failure prevents native effects.
- [x] Meaningful regressions cover stale/conflicting inputs, failed-phase barriers, drift, interruption/cleanup failure and no-media reporting without wiring/mock-echo/source-spelling padding or recursive live qualification in default tests.
- [x] The documented actual installed invocation runs end to end against a newly normally built current-input normal image. Independent artifact inspection proves the complete selected scope and honest limits; diagnostic or historical component success is not substituted.
- [x] Existing user-facing documentation describes the exercised invocation, required authorization, report and scope without claiming deployment, all-catalog/client coverage or spec completion. Applicable full-source/static checks, valid complete coverage, stable shared all-files verification and post-verification correctness/security review pass before Done.

## Blocked by

- Supplied: coordinator inspected the frozen diagnostic outcomes and independent cleanup guards, then released the scheduling hold. This supplied scheduling permission, not a startup cause, normal-image pass or permission to retry native.
- Actual reusable inputs from [01: installed cutover and cleanup](01-installed-cutover-and-cleanup.md) and [02: application line coverage](02-application-line-coverage.md) are present. Final qualification still requires their actual ordinary-image startup and valid fresh measurement outcomes, not just implemented interfaces.
- Final end-to-end acceptance requires a normally built current-input image with complete preservation provenance, an idle explicitly authorized native target/shared-root mapping, and prerequisites for any eligible media cases. Existing permitted no-media policy remains unchanged. Ticket04 consumes this ticket's verified result; this ticket does not depend on ticket04 being Done.

## Implementation and bounded local verification

At the initial local implementation handoff, status remained **In progress**. The worker implemented the installed command, checked ephemeral stock checker, image/source-bound aggregate and meaningful command/service consumers. Coordinator-approved `host/build.py` changes retain the actual returned full inventory result and bind the loaded/promoted immutable ID, declared inputs and exact stock/report bytes. Saved-image verification remains before promotion. Old incomplete provenance is refused; retired giant save TARs are not required. No native/runtime/coverage-service, dependency-lock or diagnostic-recorder changes belonged to that worker. The final coordinator evidence above supersedes this handoff's then-unrun gates.

The command resolves settings once and independently requires exact native target/root consent before effects. It reuses canonical freshness, full configured local pytest and the corrected canonical measurement gate, then owned networkless exact-image packaged checks and the maintained independent native session. Local measurement uses fresh private files, strips inherited measurement context and never combines historical/native runs. A dedicated host child subreaper owns bounded local command cleanup, independently of runtime ancestry tracking. A timed-out unresolved Docker create cannot become cleanup success from an empty immediate listing; only positive owned recovery/removal clears that uncertainty. Failure evidence retains safe generated ownership identifiers, not raw settings, argv/environment or arbitrary process output.

Claim26 preserved and hash-verified existing root measurements before the worker's first root targeted invocation. Verification used the explicitly selected supplied Nix Python 3.12.12, `UV_PYTHON_DOWNLOADS=never` and uv frozen/no-sync execution. One frozen/offline project-local reinstall of `batocera-gow` installed the new entry point. Observed:

- Installed `batocera-gow-qualify --help` exited 0. A real installed invocation without native opt-in exited 1 with a fixed nonsecret refusal.
- Scoped Ruff ALL/formatting and strict mypy passed for the four new host/checker modules, the existing build module and the new integration test. No unsafe fixes, shared hooks or complete-project scan ran here.
- The final serial focused command passed **71 tests in 14.46 seconds**, without coverage collection in the outer runner:

  ```sh
  uv run --frozen --no-sync pytest --no-cov -q \
    tests/integration/local/test_image_qualification.py \
    tests/integration/local/test_build_boundaries.py \
    tests/integration/local/test_native_preparation.py
  ```

- The proof exercises actual installed authorization/stale/conflicting-image consumers, real full tiny-project pytest plus the canonical independent complete-measurement/numeric gate, owned Docker process observations, real child/setsid-grandchild timeout/interruption with an unrelated-process guard, and the actual maintained native session against external transport/clock seams. Assertions require the intended phase to execute, rather than accepting an earlier accidental failure. Complete no-media results remain explicitly untested.
- Earlier failed evidence is retained: first, console pytest exited 4 before collection because the canonical adapter imported a noninstalled tooling namespace; its owner corrected loading without `sys.path` changes. Next, the focused run recorded 67 passes and 4 failures in 12.69 seconds because separated custom-option values pointing to an existing external evidence directory changed pytest's pre-conftest discovery. One authorized tiny-child diagnostic confirmed the recognized unregistered-option refusal, capturing raw output only in memory. The caller now uses the standard same-option `--coverage-evidence-dir=DIR` spelling; it does not change configured full selection or add fallback measurement. The corrected 71-test result does not erase those failures.

The initial local proof used private files with mode 0600 and directories 0700; normalized findings above are sufficient without those generated records. Existing README, testing guide and current topics describe installed flags, prerequisites and limits. These local proofs alone were not stock dependency results, actual Wolf runs, full application coverage or image qualification.

## Coordinator integration handoff

The initial worker did not run an image build, Docker/native operation, root full suite/line gate, shared hooks or final review. Those coordinator-owned gates subsequently passed as recorded above, including temporary-recorder removal and normal-image qualification. Diagnostic components and earlier numerical scores did not transfer attribution. The separate ordinary pytest failure initially blocked tickets01/04; their later authorized unchanged retry supplied that missing outcome without diagnosing its historical cause.

After those prerequisites and preserving old root/build evidence, use the same explicit Nix Python3.12.12 and `UV_PYTHON_DOWNLOADS=never` environment for the coordinator's commands:

```sh
uv run --frozen --no-sync ruff check .
uv run --frozen --no-sync ruff format --check .
uv run --frozen --no-sync mypy
uv run --frozen --no-sync pytest
uv run --frozen --no-sync python scripts/check_python_coverage.py
# Separate normal current-input build; no implicit build in the qualifier:
uv run --frozen --no-sync batocera-gow-build --project-root . \
  --env-file .env --working-tree
# Only against the separately authorized target/root and that new normal build:
uv run --frozen --no-sync batocera-gow-qualify --project-root . --env-file .env \
  --authorize-native --native-authorized-target wolf-test \
  --native-authorized-root /etc/wolf
```

Replace the neutral alias only with the already explicitly authorized destination, matching resolved settings exactly. The command's own full local measurement remains fresh/private and must independently pass; root history is not reuse evidence. Inspect retained preservation binding, actual stock checks, complete native selected-case/media matrix, drift, referenced evidence and independent cleanup. Coordinator also owns the configured stable shared all-files/supplemental verification and post-verification review. Do not mark this ticket Done until the actual normal-image end-to-end criterion and every remaining shared gate pass.
