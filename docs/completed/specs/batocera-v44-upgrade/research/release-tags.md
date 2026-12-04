# Research: per-release GHCR publication contracts

Privacy note: `PROJECT_OWNER` is a redacted personal account namespace, not a real replacement account.

## Question

Where should accepted `batocera-v43.1`, `batocera-v44` and future release aliases join the existing publication flow, and which historical/latest decisions remain open?

## Context

[Exploration](../explore.md) accepts moving release aliases alongside immutable references and global `latest`. It also accepts `batocera-v44-v3` and `batocera-v44-generic`, with v3 remaining the default for `batocera-v44` and eligible `latest`. A generic publication must leave both default aliases untouched, and immutable identities must distinguish variants. The initial source inventory predates that variant decision. [Disk cleanup](disk-cleanup.md) preserves immutable recovery references for removed historical images. The user subsequently authorized the bounded existing-image43.1 alias operation recorded below; this does not approve new image publication, maintenance branches or a release-management service.

## Method

The initial contract inventory read maintained publication/build/deployment/runtime code, actual release metadata, relevant tests, current documentation and retained registry proofs without remote actions. Test descriptions identify inspected contracts, not newly passing checks. For the separately authorized historical alias, inspect the live protected app and Docker image over strict-host-key, batch-mode SSH; compare retained publication evidence, registry manifests and verified image-config bytes; then upload only the unchanged manifest under the new tag. Use existing GitHub credentials in memory, reject a conflicting existing alias, and verify the alias, latest, immutable reference and protected host metadata afterward. No build, emulator test, formatter, image-layer transfer or host configuration mutation is part of this operation.

Implementation checkpoint25 rereads the saved seed, original nested `.publication` receipt and build manifest rather than querying GHCR again. It reviews the versioned policy, publisher, shared stdlib validator and actual remote producer/payload, then runs the selected local contract suite through owned modeled registry processes. These observations are not new registry publication or live deployment evidence.

## Evidence

- `src/batocera_gow/host/publish.py:94-117,120-231,248-340`: registry absence handling, source/build identity, release refusal, publication ordering and receipts.
- `src/batocera_gow/host/publish.py:345-389`, `scripts/publish-ghcr.sh:6`, `pyproject.toml:18`: actual CLI/auth entry points.
- `src/batocera_gow/host/registry_auth.py:21-76`: temporary credential configuration and cleanup.
- `build-assets/release.json`, `src/batocera_gow/host/build.py:425-531`, `src/batocera_gow/builder/assemble.py:953-960`: release metadata ownership and inconsistent hardcoded host evidence.
- `src/batocera_gow/host/remote.py:151-200,229-235,295-309`, `src/batocera_gow/host/remote_payload/operations.py:417-430`: receipt consumers and immutable/latest agreement.
- `src/batocera_gow/runtime/runtime.py:31,125-142,390-420`: release/account-bound state guards, not a migration mechanism.
- `tests/integration/local/test_delivery.py`, `test_registry_auth.py`, `test_remote_boundaries.py`, `test_builder_operation_contracts.py`, `test_runtime_state_contracts.py`: existing contract coverage and gaps.
  The prior publication and registry recovery inspection established recoverable immutable image bytes. The separately authorized alias operation below independently matched the protected live image, uploaded only its unchanged manifest and verified untouched latest/immutable references.

## Findings

### Initial inventory: release aliases absent from the maintained publisher

At the initial inventory, the publisher validated exact source/image/build evidence, published or reused an immutable `sha-*` or `worktree-*` tag, unconditionally promoted `latest`, checked digest agreement and wrote an atomic local success receipt. It had no release-alias construction, publication, validation or receipt field. That receipt did not establish whether such tags existed in GHCR.

Validation refuses releases other than literal 43.1. Assembly already records release/upstream revision from `build-assets/release.json`; host build reads that file but hardcodes 43.1 into OCI/build-manifest evidence. Merely changing the input JSON would leave inconsistent release metadata.

Other release-bound checks exist in host remote/native preparation/freshness and runtime state. Update their expected release consistently during eventual implementation; do not remove ownership/state checks or relabel a 43.1 home as 44.

### Existing safety and failure behavior

- Committed publication requires exact SHA/current HEAD/clean source; worktree publication verifies declared-input/staged-runtime fingerprints and rechecks drift after immutable publication.
- Dry-run performs local validation and Docker inspection but returns before registry mutation or deleting the previous receipt. CLI disables GitHub authentication for dry-run.
- Actual publication removes stale success evidence first. Only explicit missing-manifest errors count as immutable absence; authentication/ambiguous registry failures fail closed.
- An existing immutable tag is pulled and its image/config identity compared. Collision refuses mutation; a matching tag is reused. This can require a large pull, but no pull occurred during this research.
- Immutable upload precedes `latest`. Digest agreement is required before a success receipt. Post-immutable failure reports an immutable recovery reference and incomplete latest publication; it does not roll back tags.
- Tag mutations are non-atomic. Receipt-write failure can happen after registry changes. A failed command is not proof that nothing changed remotely.
- Existing temporary GHCR authentication can cover the additional alias. No new credentials mechanism is needed.

### Receipt/deployment contracts need the same change

The current receipt stores source identity, image ID, immutable reference, latest reference and digest. Deployment pins a digest but preparation also pulls immutable/latest and requires both to match that receipt. A release-only maintenance publication cannot truthfully reuse a receipt claiming latest was updated. An old receipt can also stop preparing once latest advances.

Any accepted latest-untouched mode must update receipt validation/preparation together. Do not silently broaden committed-only deployment support to worktree publications while adding a tag.

### Narrow proposed ordering

This is a recommendation, not an approved implementation specification:

1. Derive the alias from verified canonical release metadata and require build/OCI/runtime evidence agreement before writes. Do not infer release from architecture, filename fragments, global latest or a free-form publication override.
2. Verify/reuse or publish immutable first.
3. Publish and verify only `batocera-v<that release>`.
4. Publish global latest last only for the newest published Batocera release. The user explicitly requires older-release maintenance to leave latest untouched. If the release alias fails, do not attempt latest.
5. Verify the intended references against the immutable digest before recording success. Store the verified release alias and explicit latest disposition. Report the failed stage and actual partial state on failure; do not imply atomicity or rollback.

Keep the current manual publication model. Automatic maintenance branches, broad retries, locks, numeric release precedence and historical support commitments are not accepted requirements. If concurrent publication becomes a supported workflow, its ordering needs a separate concrete contract.

### Existing tests can be extended

`test_delivery.py` exercises real Publisher behavior with simulated registry/Git process boundaries: immutable-before-latest, exact image source, source drift, collision/reuse, partial failures, stale receipts, auth-versus-absence and dry-run. It does not prove live GHCR behavior or release aliases. `test_registry_auth.py` checks real temporary credential files/cleanup; `test_remote_boundaries.py` checks receipt-bound digest selection. Assembly tests already exercise metadata propagation with a fixture release. Runtime state tests do not establish cross-release migration.

Eventual behavioral coverage should exercise 43.1 -> 44 -> 44 update -> 45, preserving unrelated release aliases, release metadata disagreement before mutation, failures at each new alias stage and accurate receipt consumers. No permanent tests were added for this research.

### Verified historical43.1 alias

At the user's explicit request, created `ghcr.io/PROJECT_OWNER/batocera-gow-full-x86:batocera-v43.1` on2026-11-22. Before mutation, live `beta` / `Batocera v43.1` / `WolfExperimentalBeta` selected `:latest` and loaded image/config `sha256:762fb24866fd04329148c1f973d4d1df6c4e926b9170039ad492e9dae5762ff7`. Its release43.1 and source labels matched the retained publication and independently downloaded config bytes.

The new alias was absent before creation. GHCR accepted the unchanged531-byte image manifest under that alias. Its verified digest is `sha256:8108835df8f5b54b89137051a6d261720f07a7f89a67d862904e2c867404a3b5`, identical to both `latest` and `worktree-8016be444e1ef9f3164d70c28aeec2057e9f01cd9d055be390412c892e9abd79` before and after. This is now an observed accepted seed, not selection of an arbitrary historical candidate.

No rebuild or image-layer download/upload occurred. The live configuration bytes remained unchanged; selected app/image metadata also matched the independent before/after inspection. No Wolf configuration edit, restart or userdata operation was performed. The retained owner-only receipt records the exact references and checks.

Creating the registry alias did not itself update the Wolf consumer. The maintained publisher still needs the planned multi-release implementation; this one-off operation does not claim that feature is delivered.

### Protected43.1 configuration reference

The user subsequently authorized changing only `beta` / `Batocera v43.1` / `WolfExperimentalBeta` in `/etc/wolf/cfg/config.toml` from `:latest` to `:batocera-v43.1`. A fresh registry check confirmed the release alias still selects the exact accepted manifest/config above. Added the same alias to the existing local Docker image without pulling layers or replacing its image ID.

The specialized remote filesystem connection could not authenticate with the explicit SSH key. Used the existing strict-host-key SSH/SCP configuration to stage a private local copy, performed the one-line change through the file-edit tool, and validated both the complete byte delta and full parsed TOML equality except the intended beta image field. Guarded copy-back refused source drift, preserved the original inode/owner/mode/xattrs and fsynced the resulting file. No catalogue/API rewrite was used; the known v8 persistence risk could drop unrelated app overrides.

The on-disk byte delta contains only the intended image-reference change. The title, runner/home selection, mounts and all other parsed values were preserved. A root-owned mode0600 rollback backup retains the exact pre-change bytes. Independent inspection confirmed the same service identity/state and all77 existing container identities, images, start times, statuses and restart counts.

**Activation is pending.** The healthy running `/api/v1/profiles` response still reports `:latest` for this app, while an independent disk parse reports `:batocera-v43.1`. No restart was performed. Do not promote v44 to `latest` until the running beta consumer is verified on the release alias. The [pinned endpoint implementation](https://raw.githubusercontent.com/games-on-whales/wolf/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/api/endpoints.cpp) shows `/apps` returns the reserved Moonlight profile; adding `?profile_id=beta` does not select beta. Use `/profiles` for this observation.

Temporary configuration copies were disposable after byte-delta and parsed-value verification. Retain and verify the root-only pre-change rollback backup before recovery; it is an operational recovery input, not a provenance inventory.

### Implementation checkpoint25: explicit policy and historical metadata

The saved43.1 build has release43.1, source `worktree-sha256:8016be444e1ef9f3164d70c28aeec2057e9f01cd9d055be390412c892e9abd79`, input SHA256 `7ac08d5fcf6f9c00e85e71b6d0c68ddffe710f1e0667aab2931c5bf1509018b8` and config `sha256:762fb24866fd04329148c1f973d4d1df6c4e926b9170039ad492e9dae5762ff7`, but no CPU-variant or display-backend field. The original receipt is nested under `.publication` in its deployment record; it contains source/image/immutable/latest/digest/status only, with no release/variant/backend. The independently retained seed binds the same config/source to manifest `sha256:8108835df8f5b54b89137051a6d261720f07a7f89a67d862904e2c867404a3b5`, unchanged manifest bytes and no rebuild or layer transfer. Missing fields in these historical records are not modern candidate provenance.

Ticket08's source-bound `build-assets/publication-policy.json` orders43.1/generic then44/v3 and includes an explicit default attestation for only that exact historical manifest/config/input/source. The default-image guard may supply absent historical fields from that attestation; a present conflicting label, wrong config/digest or unknown image refuses. This neither changes OCI labels nor converts legacy receipts or authorizes worktree deployment. Modern candidates/defaults retain strict provenance. Publisher calls cannot inject an alternate policy/attestation.

The current publisher observes registry `latest` through a digest-pinned image, checks its actual identity against policy and repeats eligibility after immutable publication/reuse. Eligible aliases follow immutable first, variant/release next and latest last. The one strict modern receipt records the pre-alias default, exact source/input/runtime/image, ordered alias stages and explicit latest disposition; shipped preparation uses the matching recorded immutable identity after global latest advances. Registry mutation remains non-atomic without a cross-publisher CAS/lock.

Checkpoint25's selected local suite reports1249 passed,4 failed and1 capability skip. Four installed CLI GitHub-auth smoke invocations omitted `--github-auth`; the real CLI correctly stayed opt-out. Strict mypy passes334 files;20 Basedpyright errors and remaining Ruff findings are in repair. Source/runtime/tests stayed unchanged across that run. No full-suite/coverage, live GHCR or deployment success is claimed. Checkpoint/evidence · [Current08 claim](../tickets/08-versioned-publication.md).

### Final local verification27

Ticket08's complete local contract passes:3020 tests,1 actual CAP_SETPCAP skip, independent15732/19505 application lines(80.66%), zero exclusions and1539/1539 audited fragments in one completed combination. All-files plus127 maintained additions pass unchanged twice across564 actual files, with actual source/index preserved. Separate installed publisher GitHub-auth success and release-alias failure smokes observe private credential cleanup, immutable recovery, latest-last ordering and unrelated canonical receipt preservation. Direct review found no blocking implementation finding. Final evidence and limits.

These are local modeled-registry/process and actual request/payload outcomes. They do not publish v44, qualify its runtime, activate the protected43.1 reference or establish live GHCR success. Manual serialized publication and non-atomic failure recovery remain explicit constraints.

## Dead ends / failures

Do not attach the alias only in the shell wrapper, derive it from `x86-64-v3`, weaken release validation, equate a successful push with complete publication or leave deployment consumers expecting a latest update that did not occur. Do not equate source availability with recoverable binaries.

## Reusable artifacts

The original publication identifies image/config `sha256:762fb24866fd04329148c1f973d4d1df6c4e926b9170039ad492e9dae5762ff7`, immutable `worktree-8016be444e1ef9f3164d70c28aeec2057e9f01cd9d055be390412c892e9abd79`, registry manifest `sha256:8108835df8f5b54b89137051a6d261720f07a7f89a67d862904e2c867404a3b5`. Prior cleanup verified its manifest/config/layer availability without re-downloading the roughly9.65GB layer. The bounded alias operation now independently verifies this exact publication matches the current protected43.1 image and records the created release reference in the historical diagnostic record.

## Decision impact

The maintained tag feature belongs in the existing publisher and its verified metadata/receipt consumers. The user accepts that `latest` tracks the most recent published Batocera release's default variant, not whichever image was published most recently. After45 becomes current, maintenance for44 updates its immutable reference and matching aliases, while `latest` and `batocera-v45` remain unchanged. Historical43.1 seeding and the separately authorized on-disk consumer reference change are complete. Activation of that reference remains pending; the last observed live API still reports latest. No restart occurred. Ticket08's explicit current-release/default-variant policy and matching consumers now pass final local integration27; final image qualification and release promotion remain separate.

## Follow-up questions

1. Historical43.1 seeding and on-disk beta reference change are verified complete. Obtain scoped activation permission, activate the changed configuration and verify `/api/v1/profiles` reports `:batocera-v43.1` for the same beta app/runner before v44 `latest` promotion. Preserve actual image identity, every unrelated value and persistent state.
2. Latest eligibility is settled and locally delivered through ticket08's versioned ordered current-release/default-variant policy plus verified actual published-default metadata. Ticket09 must freeze and qualify the final image after its remaining emulator inputs arrive. No further user policy choice, automatic branching or support commitment is implied.
