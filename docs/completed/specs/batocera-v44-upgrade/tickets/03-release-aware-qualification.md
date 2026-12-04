# 03: Release-aware qualification and preparation

**Status:** Done

## Parent

[Batocera v44-v3 upgrade with shared runtime and release tags](../spec.md)

## What to build

Adapt installed qualification, native commands and pytest preparation to both verified selections from ticket 02 using the same maintained runner. Select release-specific stock catalog, imports, executable, mappings and launcher/process contracts without suppressing provenance or process binding.

Preserve 43.1's Python 3.12/configgen/emulatorlauncher path and support v44's Python 3.14/batocera_launch/batocera-launch path. Bind preparation, cases and reproduction evidence to exact source/runtime/stock input, release, variant, backend and immutable image.

Keep frontend, all five receivers and seven existing emulator variants represented. Distinguish passed, failed, blocked, skipped-no-media, interrupted and not-run. Missing/duplicate cases, required media skips, failed evidence transfer, cleanup or health cannot satisfy full acceptance.

Retain renderer identity, actual input consumption, pinned original emulator exit, launcher completion and independent cleanup barriers. Supply integration contracts for MrBoom 05 and Xenia 07 without placeholder cases, a second runner or a dependency cycle.

Select exact retained image/evidence even after archive retirement. Refuse stale or mismatched inputs rather than silently rebuilding or using historical fallback. Use isolated state and serial shared native ownership; preserve production homes and unrelated sessions. Family activity alone is not an idle-only refusal, but ownership collision or infrastructure failure stops execution.

Implementation follows [native_preparation.py](../../../../../src/batocera_gow/host/native_preparation.py) and the [qualification inventory](../research/emulator-qualification.md). This is preparation/contract implementation, not final whole-image native qualification.

## Acceptance criteria

- [x] Both supported selections use verified release-specific installed contracts with the same maintained runner, preserving43.1 behavior and refusing unsupported or ambiguous selections.
- [x] Preparation and reproduction evidence select the exact retained image and matching source/runtime/input/stock/release/variant/backend evidence. Missing artifacts, stale inputs and identity mismatches refuse rather than falling back or rebuilding silently.
- [x] All existing emulator, frontend and five-receiver contracts remain represented. Missing/duplicate cases and required media skips cannot satisfy full required coverage; failure, not-run, evidence-transfer, cleanup and health outcomes remain truthful.
- [x] Existing render/input/original-process/launcher and independent cleanup assertions are maintained across both stock launcher APIs. MrBoom and Xenia have a clear integration contract for tickets05 and07 without a second runner or ownership cycle.
- [x] Behavioral positive/refusal tests, applicable installed/packaged preparation smoke and existing gates are exercised and recorded against actual inputs, with limits and unavailable media/native authorization explicit. Relevant documentation is updated without claiming final qualification.
- [x] Shared-host resources and production43.1 state remain unchanged; native execution is bounded, owned and serial where resources overlap, with independent cleanup and health evidence.

## Blocked by

- [02: Release-aware builds and shared runtime configuration](02-release-aware-builds.md)

Both selected profiles and their matching evidence were delivered. Actual cases still require authorized native access, healthy infrastructure and eligible read-only licensed media/firmware; directory presence alone does not establish compatibility.

## Progress

### Delivered behavior

The closed `StockContract(ImageSelection)` adapter selects original stock catalogs, launcher/plugin/SDL inventory and diagnostic contracts. Required runtime-source and image-profile bindings prevent stale or cross-profile case replay.

Read-only stock inspection confirmed v44 uses asynchronous `batocera_launch` emulator classes and `hotkeygen_context`, not configgen generator constructors. Both actual stock APIs, shortcuts, SDL2/3 ABIs, launcher argument behavior and configuration/state refusals were exercised. A checker assumption was corrected because stock 43.1 Libretro declares Shift+Esc, not bare Esc.

Required-media, family-activity and unhealthy-service regressions failed before their fixes and passed afterward. The runner still requires complete case dispositions and independent cleanup; no controller or emulator case was run by this ticket.

### Verification and transfer boundary

Final fresh local verification passed 2,340 tests with 11 prerequisite skips and 80.94% canonical application-line coverage, auditing all 1,005 contribution fragments. Ruff, strict mypy, Basedpyright, configured formatting and stable all-files plus maintained-addition hooks passed.

The current normal v44 build passed complete saved-image verification for 121,713 stock paths and 21,821 additions. Packaged checks ran on that unmodified exact image with stock Python 3.14.5, no source overlay or host venv. Imports/resources, selected stock API, launcher, state and refusal checks passed. Earlier read-only runtime overlays established stock API behavior only, not current packaged-image proof.

The maintained cold chunk-transfer attempt exhausted its 900-second deadline and remains failed and unqualified. Owned transfer state and reservation cleanup passed; the image was still absent remotely. It was not relabeled a successful transfer.

A separate authorized Docker-save/gzip/SSH/load stream succeeded in 390.35 seconds with all three pipeline exits zero. Independent comparison verified remote image identity, complete Config and RootFS. With that exact input already present, unmodified maintained preparation passed its normal reuse path and independent cleanup.

This demonstrates exact-image reuse preparation for that image/connection, not repaired cold transfer. No native cases ran and aggregate full gates remained false. Shared service/session state and protected production configuration remained unchanged.

### Lessons and handoff

Earlier capacity refusal never promoted its candidate and preserved last-good selection. Separately authorized exact obsolete experimental-image removal was not pruning; compact historical evidence survived and retired availability was reported honestly.

A failed measurement exposed a verifier PATH that selected unwrapped sudo. Restoring inherited wrapper visibility and prepending only standalone GNU coreutils resolved the environment error without changing assertions or sudo policy. Failed/cancelled measurements were not used as acceptance.

[04](04-labwc-session.md) owns normal LabWC startup/display diagnostics; [05](05-stock-input-mrboom.md) owns complete shortcuts, gameStop and MrBoom; [06](06-duckstation-qualification.md) and [07](07-xenia-acceptance.md) own their emulator outcomes. Those later implementations consume the common selected-image and stock-contract seams.

At this handoff v44 LabWC startup still refused pending 04. No physical-controller, client video/audio, gameplay, final rebuilt-43.1 regression, publication or whole-native qualification is claimed. No production-home migration, service restart or catalogue mutation occurred.
