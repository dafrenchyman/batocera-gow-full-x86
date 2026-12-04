# 03: Deliver applicable hooks and reviewed secret prevention

**Status:** Done

## Parent

[Repository modernization](../spec.md)

## What to build

Deliver reviewed, version-aligned Python, documentation/configuration, Nix and Yelp detect-secrets checks for the installed application. Reconcile the existing root `.pre-commit-config.yaml` against real source and the [parent hook contract](../spec.md#applicable-hooks-and-secret-prevention), not the template's frontend or tooling-only package assumptions.

Retain Ruff safe fixes/formatting for Python and stubs, strict mypy with deliberate access to synchronized project dependencies/stubs, plugin-free Prettier for relevant documentation/configuration and Alejandra for actual Nix files. Statix and deadnix remain check-only; preserve Statix's serial one-filename-per-invocation behavior and deadnix failure mode. Remove the inactive frontend hook, not add frontend source. Preserve the runtime closure and keep optional development-shell composition separate.

Select reviewed compatible executable versions and hook revisions. Align executables with hook versions; a system-language hook revision does not provision or pin its binary. Retain reviewed immutable revisions for applicable remote hooks other than the accepted Yelp stable-release tag convention. Do not describe a release tag as an immutable commit.

Use the latest published stable Yelp release at execution, aligned between the managed executable and ordinary system-language hook. The saved planning evidence identifies v1.5.0, not a newly verified execution-time release. Use `args: ["--baseline", ".secrets.baseline"]`, without `--no-verify`, custom scanning, detector-verification overrides, history scanning/rewriting or new CI scope.

Review initial baseline findings privately without printing candidate credential values. Real findings require removal/remediation and credential rotation where appropriate, not acceptance into the baseline to make checks green. False-positive handling must be narrow and explained. Use synthetic nonsecret markers for detection tests. Neither a baseline nor a hook pass proves secret cleanliness or removes personal metadata automatically.

Exercise hooks only after authorized provisioning in an authorized checkout. Hook installation is a separate permission from configuration or execution. Do not initialize Git or add a worktree by assumption. Record actual tools/versions, expected fixes, permissions and limitations in current tooling/setup documentation. Coordinate shared manifest edits with ticket 02's owner; the coverage gate remains independent and outside hooks.

Final integrated hooks passed with stable all-files and supplemental selection, including ordinary Yelp, complete strict mypy and applicable Python/document/Nix hooks. The final expanded 155-path supplement passed unchanged twice. All 43 reviewed false-positive identities across 18 files retained their classifications. A bounded private scan of 268 maintained paths found only two stale factual line positions. Ordinary Yelp exit three meant "The baseline file was updated," not new unreviewed credentials. Focused detection passed after refresh without further changes. This was not a history-wide or secret-free claim.

The delivered [hook configuration](../../../../../.pre-commit-config.yaml) removes inactive ESLint and retains safe Ruff/format, plugin-free Prettier 3.9.10, Alejandra 4.0.0 and check-only Statix 0.5.8/deadnix 1.2.1. Statix stays serial, one filename per invocation. Reviewed immutable Ruff 0.17.0, mypy 2.4.0 and Alejandra revisions match executables. Mypy uses `uv run --frozen --no-sync mypy` with explicit empty args rather than the mirror's inherited missing-import waiver. Hook Prettier 3.9.10 is distinct from host Prettier 3.5.3. Pins alone did not substitute for executable observations.

Primary-source checks on 2026-11-01 observed [GitHub latest stable](https://api.github.com/repos/Yelp/detect-secrets/releases/latest) v1.5.0, published 2024-05-06, neither draft nor prerelease, and non-yanked [PyPI 1.5.0](https://pypi.org/pypi/detect-secrets/json). The ordinary system hook uses that release tag and only `[--baseline, .secrets.baseline]`; the tag is not immutable. Observed synchronized tools included detect-secrets 1.5.0, pre-commit 4.5.1, Ruff 0.17.0 and mypy 2.4.0. uv selected supplied Nix Python 3.12.12 with downloads disabled. No detector/file exclusions, custom scanner, verification override, history scan or CI expansion was added.

Initial private ordinary scanning covered 257 maintained tracked/untracked paths, excluding ignored dotenv, output/cache/environment and key inputs. All 34 candidates across 14 files were factual false positives: public hook/source revisions and stock/catalog/launcher/media digests; synthetic dotenv/udev records; explicit privacy markers; and public release metadata. Each received an individual `is_secret: false` disposition. No genuine credential or rotation requirement was identified in this bounded set. Candidate plaintext/raw requests stayed in memory rather than logs/prose; private dotenv bytes/mode and keys were unchanged.

Substantive tests later introduced nine candidates across four files, correctly blocking the 149-path supplemental gate. Private review found four Hex High Entropy String, three Base64 High Entropy String and two Secret Keyword false positives:

- Builder-operation fixture digest independently matched test-created bytes.
- Emulator-probe tests contained a synthetic controller GUID and explicit environment privacy marker.
- Remote-operation tests contained the empty-JSON digest, matching/deliberately mismatched synthetic Docker environments, a synthetic Xauthority path rather than cookie contents, and a public source revision.
- Remote-boundary tests contained an explicit nested password marker asserting redaction before persistence.

This made 43 reviewed findings across 18 files. Only individual ordinary baseline hash/location records were added; no genuine credential was accepted. Focused configured detection passed on reviewed tests, baseline and documentation. A candidate-bearing throwaway log was removed after sanitized dispositions were captured; unrelated evidence remained protected. Final all-files and 149-path supplemental checks then passed unchanged twice, without relabeling the original blocked run. Later line-only refresh preserved those identities.

Isolated ordinary 1.5.0 scenarios established block/pass/block behavior: a new synthetic marker exited one; explicit review of that nonsecret marker in an isolated baseline passed; a different marker still exited one. The configured selected hook also blocked the new synthetic fixture. No real candidate values or sensitive requests were printed/saved. Narrow review, not a blanket baseline or disabled detector, supplied acceptance.

Review removed the inherited mypy waiver and confirmed separate system/hook-managed supply and check-only Nix semantics. Setup instructions record tools, preparation, writes, permissions and limits. Hook installation, Git mutation, host changes and remote actions were not performed. Hooks do not establish native qualification or secret cleanliness; application coverage remains outside hooks. No hook/privacy blocker remained.

## Acceptance criteria

- [x] The actual hook configuration covers applicable Python/stubs, document/config formats and Nix source. The inactive frontend hook is removed without introducing frontend tooling or a mandatory flake.
- [x] Ruff uses reviewed safe fixes/formatting and strict mypy resolves synchronized project dependencies/stubs without blanket missing-import defaults or application exclusions. Hook/tool versions are aligned and recorded.
- [x] Actual Nix expressions pass Alejandra and check-only Statix/deadnix. Statix receives one filename per invocation serially; normal checks do not apply structural fixes or automatic dead-binding removal. Runtime selection and caller override contracts remain unchanged.
- [x] The ordinary Yelp stable-release/system-language hook and managed executable are aligned, use the reviewed `.secrets.baseline`, and add no prohibited verification overrides or custom/history/CI scanning scope.
- [x] Initial findings receive private factual review. Genuine findings are remediated rather than baselined as false positives; any required credential rotation is explicitly resolved without printing credential values. Narrow false-positive dispositions are explained.
- [x] Synthetic nonsecret scenarios demonstrate that a new finding blocks and reviewed false positives follow ordinary baseline handling. No private keys, real candidate values or raw sensitive requests are used in test output/evidence.
- [x] Actual `pre-commit run --all-files` succeeds in the authorized checkout after permitted fixes are reviewed and rerun until stable. Changed-path smoke checks and applicable contract checks pass, and correctness review blockers are resolved.
- [x] Hooks do not run tests, coverage, builds, downloads, SSH or native suites. Installation/configuration evidence does not imply runtime/native acceptance or a secret-free guarantee.
- [x] Current setup/tooling instructions match exercised commands, versions, executable supply and permissions. Missing capabilities are explicit; no unapproved Git initialization, hook installation, host management or remote action occurred.

## Blocked by

- [01: Deliver the installed application cutover and maintainability cleanup](01-installed-cutover-and-cleanup.md). The synchronized project environment, compliant maintained source and actual relocated paths must be available before final hook integration can pass.
- Authorized tool provisioning, private initial baseline review and an authorized checkout for all-files execution are required. Findings needing credential rotation or missing executables cannot be silently waived. Configuration work does not itself authorize installation or Git operations.
