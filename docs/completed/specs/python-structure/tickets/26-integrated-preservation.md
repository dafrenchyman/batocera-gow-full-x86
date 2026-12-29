# 26: Integrated preservation evidence

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Own combined acceptance for the completed source/test layout and line-cap gate from 24 and 25. Use the final source in a noneditable wheel outside the checkout and the matching normal 43.1 and 44 images with their own stock interpreters. Requires separately authorized image inputs and, for any affected behavior that requires live-Wolf evidence, fresh authorization for the exact target and owned root. Establish applicability through the changed consumers and the Ready spec verification boundaries. Do not substitute host, source-overlay or historical outcomes. Record missing proof as missing.

Owner: coordinator. All four acceptance criteria and the final gates passed. The [saved composition review](#2026-12-28-2313-utc) records the selected 21 legacy and 37 native cases. The [final launcher run](#2026-12-29-1944-utc) verified all 417 original cases against the current tree. No ticket-local work remains.

The optional Wolf shared-memory pytest remains unrun and is not a completion gate.

Read-only input finding from the 2026-12-23 preflight: both dependency selections name the cached builder and183/31 requisite paths for43.1/44 respectively. The four selected output directories were absent at their recorded absolute paths: `/nix/store/ij4mv4rzvd60yql6jafpmh95x3l63937-mesa-26.1.8`, `/nix/store/0bmapmnznzaxgx76jhzbznhlwq738g03-util-linux-2.42.3-bin`, `/nix/store/pmfpxll1j7kzfngy2lgh45ziwdi1fia8-xauth-1.1.5`, and `/nix/store/8irpj5qxxxjnr98lh3dcx83xa26qf44p-xwayland-24.1.14`. Command lookup found all four normal Nix programs under `/run/current-system/sw/bin`; none had run at that preflight. The separately granted 2026-12-24 metadata execution subsequently returned four null outputs. It did not evaluate or realize them and does not justify a cache-only normal-build claim.

Read-only resource preflight, 2026-12-23: current local selection records `output/gow-full-x86/selections/{batocera-v43.1-generic,batocera-v44-v3}.json` reference prior normal builds `4460bedb242f4c3b926db5370f4d5dcc` and `a68fb9dc839e4e12b4e619fbf79b365f`, with verified format2 stock-base references and the cached builder used in 18. These are candidate input records, not current-source acceptance, checked Docker residency or a new build grant. Resolve their actual protected base/layer, support and compressed-input availability before requesting the smallest matching-image work. The normal build CLI has no independent output-root option; assess its selection promotion and payload-retirement effects before proposing any build in the user's existing workspace. Prefer an explicitly authorized owned verification workspace where supported, without automatic Git initialization or hidden mutation of the existing current selections. No normal build, image query or container was executed for this preflight.

Further static preflight: `ProjectPaths.__init__` requires a private `.git` directory and rejects symlinks, worktree indirection and object alternates. Any independent verification copy therefore needs explicit authorization and real private metadata, not automatic empty-repository initialization. Both referenced stock-base generations have readable layer-directory entries for `stock-000.tar`, `stock-001.tar` and `stock-share.tar`; the four large TAR sizes total about31.8GB. This establishes directory/file metadata only, not unchanged contents, Docker residency or authority to copy/link/delete them. Account for storage and protected read-only input reuse in the eventual exact build request.

Normal-build resource preflight continued: `host/build/operation.py::_package_additions` still runs the dependency bridge, storage admission, builder selection, runtime staging and packaging; an existing stock base does not bypass those phases. `host/build/toolchain.py::builder` accepts an exact provisioned local builder image ID and avoids its pull/build branch, but still inspects that image and starts two networkless containers for package and interpreter inventories per build. Include these effects in the eventual scoped request; neither the prior single-container grants nor cached-input metadata authorize this normal-build work.

The inspected normal path calls `stock.verified_stock_base`, which explicitly avoids reading or extracting compressed official image bytes. It instead checks the selected base proof against an exact resident OCI image. `verification.selected_base_layers` checks retained layer-file bounds and saved configuration identity. Compressed-input extraction is therefore not a prerequisite for this path when those inputs remain valid; do not authorize fresh stock extraction merely because the older preflight listed compressed-input availability. Conversely, `dependencies.bridge` evaluates the selected Nix expression and invokes `nix-build` for every selected output before considering archive reuse. A cached dependency TAR does not authorize or bypass those Nix commands; assess actual cached outputs and required effects separately.

Resident base identities avoid rehashing admitted prefix bodies, not normal-build input streaming: `ImagePackager.load_layers` opens every supplied layer and writes its complete TAR body to `docker load`, including the retained stock layers. The two matching normal builds therefore still entail roughly31.8GB of protected stock-layer read/stream I/O, plus additive layers, even without compressed-image extraction or fresh copies of those stock TARs. Include that distinction in storage/time planning and the resource request; no timing or daemon-allocation measurement has been made.

## Acceptance criteria

Source obligations: [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries), [Testing Decisions](../spec.md#testing-decisions).

- [x] A noneditable wheel exercises the affected commands from outside the checkout, including read-only native selection and manual cleanup as applicable.
- [x] Normal 43.1 and 44 images exercise affected installed launch/import and behavior on their own stock interpreters.
- [x] Any affected behavior that requires live-Wolf proof is verified only with separate target/root authorization. Missing required proof stays open.
- [x] Final configured checks cover the integrated tree, including new paths. Maintained layout and operations docs match the delivered paths without rewriting historical evidence.

## Blocked by

- [24: Remaining test-tree organization and collection audit](24-test-tree-collection-audit.md)
- [25: Whole-tree line-cap audit and hook activation](25-line-cap-hook.md)

## Progress

### 2026-12-23 23:34 UTC

The installed noneditable wheel passed from outside the checkout: six console helps, checked native framing with real child settlement, both fixed local refusals, isolated ordinary deployment ZIP, read-only selection, and no-write manual-cleanup preview and refusal. The installed helper compared 684 Python resources and matched 355 legacy and 380 native staged inputs and modes. These checks did not contact Wolf or exercise stock startup. The initial configured all-files and explicit added-path gates later passed; see the final results below for the edited tree.

### 2026-12-24 01:24 UTC

Metadata preflight found four recorded Nix outputs unavailable. The reviewed signed-cache copy targeted only those paths and their closures, with a finite client deadline but no guarantee of daemon settlement, per-job storage quota or rollback. No evaluation, compilation, signature override or GC was part of that operation. The [containment research](../research/execution-boundaries.md#ticket26-substitute-only-acquisition-bounds) explains why this did not establish a bounded normal build.

### 2026-12-24 01:27 UTC

The copy imported 183 paths and all four output directories were observed afterward. It proved recorded-path availability, not current producer equality. The earlier metadata probe and copy were separate operations; neither is a reusable execution grant.

### 2026-12-24 22:11 UTC

The [normal-build investigation](../research/execution-boundaries.md#normal-image-verification) found an external proc-FD Docker bind refusal, a privileged PATH issue, missing declared support input and a separate image-load capacity refusal. The successful retry retained the ordinary guards and both exact stock bases. The normal builds were `2a86e9d5b5f34dd8afe5393d2d4ba269` for 43.1/generic and `5c833f2481fe4a62b8460a79c3d4b962` for 44/v3. Inventory and SHARE verification passed, with 112,729 and 121,713 stock paths preserved respectively. 43.1 reused admitted compiled support; 44 built a fresh compiled layer with its admitted retained receiver. All six owned builder containers were independently absent after their clients settled, and all ten temporary package aliases were released. Earlier failures stayed failures.

### 2026-12-24 22:57 UTC

Both normal images passed four startup/import/userdata/configuration cases each through the [packaged adapter](../../../../../src/batocera_gow/host/qualification/packaged.py) on their own stock interpreter, without source overlays. Both then passed nine Winebus, Windows SDL and timing cases each through the [device-free adapter](../../../../../src/batocera_gow/host/qualification/system.py), with settled actors, independent container absence and owned state removal. This is 26 exact-image local cases, not live Wolf proof.

### 2026-12-28 02:41 UTC

The first legacy transport attempt failed before acceptance. A separate development diagnostic passed receiver and transport checks but did not explain the missing historical final event or qualify the normal image. Snapshot retirement then refused incomplete process visibility. Fresh ancestry identified Steam; following an authorized stop of the implicated container, the unchanged guard verified non-use, retired the snapshot and settled the reservation. No cleanup bypass or Wolf restart was needed for this recovery. See [diagnostic and recovery findings](../research/execution-boundaries.md#transport-diagnostic-and-recovery) and [visibility recovery](../research/diagnostic-visibility-recovery.md).

### 2026-12-28 03:04 UTC

The maintained saved composer accepted all 21 selected legacy cases after isolated transport replay and seven capture reviews. Three normal43.1 MrBoom modes also showed preserved negotiated dimensions through the stock maximum-mode branch. This is not a standalone maximum-mode pytest pass or proof of a child return code. The original opt-in shared-memory test was not run; its one-page launcher smoke does not prove the full workload. See [app-test applicability](../research/execution-boundaries.md#current-actual-app-applicability-correction).

### 2026-12-28 22:39 UTC

Across the authorized runs and isolated retries, all 83 applicable 43.1 cases and 105 applicable 44 cases reached passing per-case outcomes, and 19 capture reviews were accepted. This included both DuckStation renderers. The original 44 Pulse preservation and Atari cleanup failures remain recorded; the [Pulse investigation](../research/wolf-pulse-duplicate-default.md) distinguishes the unhealthy route from the successful retry. The original 43.1 MrBoom and Xenia interruptions passed on isolated retries without a restart. Per-case successes did not repair failed parent sessions. The saved reader initially admitted 14 of the 37 required 44 reports.

The default unit/local integration batch passed 6,807 with 31 skips before later focused changes. The builder assembly fixture and its pytest case passed. The combined [mounted-runtime runner](../../../../../tests/integration/runtime/run_runtime_tests.py) failed: the older builder Python lacked `os.pidfd_open`, and a host diagnostic required a non-root observer. Separate checks passed 12 mounted session cases, 22 mounted userdata cases and 108 host diagnostics with two skips. These do not turn the combined invocation into a pass. See the [test tier guide](../../../../../tests/README.md#host-builder-and-packaged-runtime).

### 2026-12-28 22:58 UTC

The configured `pre-commit run --all-files` passed on tracked paths. The explicit supplement exposed Ruff findings that tracked discovery omitted. After the focused test-file fixes, the complete untracked supplement passed Ruff, formatting, line cap, mypy, Basedpyright, Prettier and secret scanning; 46 affected dependency-producer, host-settings and Xenia discovery tests passed. No Nix additions were selected in the supplement. Follow the [documented final gate](../../../../current/tooling.md#local-hook-setup-and-executable-supply) for tracked and added paths.

### 2026-12-28 23:13 UTC

All 23 required 44 cases with missing admissible reports passed on the retained exact image and authorized target/root, with complete evidence and cleanup. The first composition refused only a different checkout root on the old `frontend/full` report. A focused replay in the matching project context passed, as did its seven capture reviews. The [unchanged saved composer](../../../../../src/batocera_gow/host/native/reports/saved.py) then accepted all 37 selected 44 cases with complete evidence and cleanup. It did not rewrite older reports. No new upload, restart or full matrix was needed; server-side evidence does not establish physical Moonlight client behavior.

No more Wolf execution is needed for this ticket. See the [coverage reconciliation](#2026-12-29-1933-utc) for the current runner status.

### 2026-12-28 23:50 UTC

Running the unmodified [mounted-runtime runner](../../../../../tests/integration/runtime/run_runtime_tests.py) with the retained stock input returned pytest exit 4 before collection. The userdata conftest imports `batocera_gow.runtime.session`, but the runner starts the installed test interpreter in a cached builder that predates that package layout. The runner mounts the current tests and assets, not current Python source. A matching installed builder is needed before the combined run can reach the previously observed `pidfd_open` and observer-credential issues. This did not exercise a Batocera application image.

### 2026-12-29 19:33 UTC

Compared retained pytest results by file, class, test and parameter against the [combined runner's selection](../../../../../tests/integration/runtime/run_runtime_tests.py). All 417 cases have passing evidence: 12 mounted session, 22 mounted userdata, 24 session controls and 359 runtime unit cases. The 12 session cases passed again with the final fixture and a retained install whose runtime Python matched current source. The mount/process cases ran in the networkless builder; ordinary diagnostic cases used the host interpreter. This accounts for the cases, not a passing combined command.

The [separate runtime tiers](../../../../../tests/README.md#host-builder-and-packaged-runtime) added 16 passing offline parent-pointer compiler cases and three passing device-free stock 43.1 cases on stock Python 3.12.8. The two standalone NVIDIA cases require injected driver resources and were not selected. The accepted native44 composition contains all 12 parent-input cases on the exact normal image, without source or helper overlays. The operator also reported that the later GHCR v44-v3 app worked after restarting Wolf. That is separate client evidence, not a rerun of the ticket's native matrix.

The 20 X11 skips and two ALSA/SDL skips from the earlier default run passed with compatible host libraries. The four new publication node IDs passed; the prior focused publication checks cover the changed GHCR transport and CLI. Of the nine remaining default-run skips, the two runtime capability cases have passing builder evidence. The other seven require fixed-helper authority, actual root, or explicit sudo opt-in. No fresh host-root fixture or Wolf run was performed to clear a skip.

Keep the earlier wrapper failure visible. The remaining action is to make the documented command select current installed code and run its host-only cases in their supported environment, then verify that command and the applicable final gates. Do not rerun the accepted Wolf matrix.

### 2026-12-29 19:44 UTC

The documented [mounted-runtime launcher](../../../../../tests/README.md#host-builder-and-packaged-runtime) exited 0. It built and staged a noneditable wheel offline from the current checkout. Networkless builder Python 3.12.8 passed 22 userdata, 12 session and two root-only cases. Ordinary host Python 3.14.0 with the declared ALSA inputs passed 381 cases and deselected only the two run in the root container. The four JUnit reports matched the original 417 file/class/test/parameter identities exactly, with no duplicate, failed or skipped cases. Independent Docker readback found no remaining mounted-runtime fixture containers. The earlier combined failure remains recorded; the new launcher passes without rerunning Wolf.

The direct inventory passed for all 1,809 maintained Python files. The configured checks passed for the explicit changed and added paths, then `pre-commit run --all-files` passed all nine hooks without changes. Reused the recorded default and opt-in suite results and the coverage reconciliations above; no fresh full host batch, GPU-only standalone test, separately gated host-root case or live Wolf run was needed for this launcher repair. This closes ticket 26, not the whole specification.
