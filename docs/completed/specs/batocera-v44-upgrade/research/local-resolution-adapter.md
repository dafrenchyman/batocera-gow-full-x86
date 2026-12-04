# Research: local real-compositor resolution adapter

## Question

Does an additive command adapter make unchanged stock resolution queries and current-mode selections work against real nested stock LabWC, without stock changes or false mode-change acknowledgements?

## Context

Owner: [exploration](../explore.md). [Adapter contract](resolution-adapter-contract.md) and [consumer traces](frontend-resolution-consumers.md) establish why query formatting alone is insufficient. User accepts dimensions and nominal refresh from the active Wolf session, fixed for that session, starting native qualification at60 FPS. User explicitly asks to continue research until a genuine user decision is required.

## Method

Reused local stock image `sha256:0cffe2e0dfc212197d185fe72497c8e5184c05fa05cc8bc1de8dc7db04a7710f`. Disposable networkless read-only containers run UID/GID1000 without capabilities, with bounded memory/PIDs/CPU and temporary writable runtime/userdata. Local compositor parent is stock LabWC with headless/pixman rendering; its child is actual stock LabWC using the nested Wayland backend. This is not Wolf, hardware rendering, Moonlight negotiation or an actual60 FPS producer.

The disposable command adapter reads real stock `wlr-randr --json`, requires the selected current output dimensions to agree with explicit session metadata, adds nominal refresh to command query output, maps selection of that exact virtual mode to real size-only backend selection, and independently queries state after success. Unsupported dimensions/rates are refused. The prototype is deliberately limited to one enabled output and the tested fixed-state operations, not a complete production CLI.

## Evidence

- Stock `labwc --help` executed successfully. The same initial help container's `wlr-randr --help` failed because this executable connects to a compositor before displaying help. The later live-compositor probe captured its actual options successfully.
- Initial headless/nested probe started actual stock LabWC0.20.2 and captured real zero-refresh output JSON and text, then both compositors exited0.
- The first adapter attempt failed its geometry guard. It failed rather than fabricate geometry. The parent output was1280×720, but the parent decorated/configured the nested window to1278×692. All adapter queries correctly refused the mismatch against explicit1280×720 session dimensions. The nominal invalid-rate/dimension checks reached this earlier geometry guard, so they do not yet establish their intended rejection paths.
- The corrected parent fullscreen rule produced nine passing cases. Unchanged stock helpers, with `--screen WL-1`, return `1280x720`, current mode `1280x720.60000` and nominal refresh `60.000000`. All four queries exit 0 with empty stderr. `listModes` returns `1280x720.60000:1280x720 60.000000 Hz` alongside the stock `max-1920x1080` and `max-640x480` cap entries. Those cap entries are not additional backend modes.
- AUTO requests `--output WL-1 --on --mode 1280x720@60.000000Hz`; explicit current-mode selection requests the same mode without `--on`. The adapter forwards these to real stock `wlr-randr` as `--mode 1280x720`, preserving the output and enable arguments. A direct combined enable/current-mode request using `1280x720@60Hz` takes the same size-only path. All three operations return 0 with empty stdout/stderr, record backend exit 0 and pass independent JSON readback after apply.
- Direct `1280x720@75Hz` and `640x480@60Hz` requests each exit 2 before backend apply, with `unsupported fixed-session refresh` and `unsupported fixed-session dimensions`, respectively. Unlike the first attempt, these reach their intended policy checks.
- Actual before/after state and all three post-apply readbacks show enabled `WL-1`, a sole current 1280×720 mode with refresh 0, position 0,0, normal transform, scale 1 and adaptive sync enabled. Both compositor children exit 0. Independent local Docker enumeration finds no remaining `v44-adapter-` container.

## Findings

The second real adapter trial passes its bounded one-output fixed-state contract. The parent-owned fullscreen rule provides actual1280×720 geometry, without changing the strict adapter. Nominal60Hz is translated back to the real size-only mode selection, and backend state remains enabled1280×720 with unspecified native refresh. This proves command integration against real stock LabWC, not a global native metadata rewrite, NVIDIA rendering, a Wolf-negotiated rate or application acceptance.

## Dead ends / failures

Do not mistake the first pre-configure1280×720 sample for stable nested geometry. The failing run captured the later1278×692 state. Do not advertise1280×720 while the actual nested output has different dimensions. Local pixel-only compositors cannot qualify NVIDIA EGL, Wolf lifecycle or application cadence.

## Reusable artifacts

The adapter behavior, real backend arguments and before/after state above define the reusable one-output experiment. No new image, download, archive or remote operation occurred. The `--rm` containers destroyed temporary state; compositor children exited and were reaped. Historical prototype sources are not a maintained runtime dependency.

## Decision impact

The locally passing candidate is ready for the separately owned Wolf experiment. Native integration must forward actual runner dimensions/rate, preserve the existing real graphics/input diagnostic and then launch real EmulationStation/RetroArch. No product implementation or permanent deployment is authorized by this experiment.

## Follow-up questions

The subsequent [native adapter trial](native-resolution-adapter.md) passes actual Wolf-metadata query/apply checks, unchanged EmulationStation standalone startup, native RetroArch menu rendering and the shipped MrBoom core through unchanged `/usr/bin/batocera-launch`. All three final application captures were visually inspected. A disposable runtime-directory defect caused actual hotkeygen context-persistence warnings; the corrected root-owned sticky runtime directory now passes positive persisted-context/default-reset assertions. Larger modes, higher rates, physical controllers, client-visible cadence/audio, persistent production userdata and interactive gameplay remain unqualified.
