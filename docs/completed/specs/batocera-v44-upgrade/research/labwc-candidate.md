# Research: Preparing a cause-directed LabWC candidate

## Question

How can we investigate stock LabWC past the known legacy-DRM abort without turning a disposable trial into an unrequested Wolf upgrade or changing production configuration?

## Context

The user chooses to continue investigating LabWC rather than select an X11 fallback. The [duplicate-DRM research](legacy-drm-compatibility.md) identifies upstream plugin fix55 and the old-versus-current Wolf differences. Initial permission covered one local current-stable-plus-narrow-fix image and local smoke only. After applying and personally testing the stable host upgrade, the user authorized bounded temporary native trials with stable rollback, not permanent host/app-catalogue changes or registry publication. Later permission explicitly allows shared Wolf restarts even when applications are active; activity is not an experiment refusal condition. Preserve finite rollback, protected configuration/homes and exact owned-resource cleanup.

## Method

Initial preparation read the installed and current-stable Wolf recipes and plugin hardware block, then checked local disk/cache metadata. After local build approval, pulled the pinned runtime, prepared one narrow backport in an owned source copy, built it in a separate BuildKit cache and ran baseline/candidate plugin and library checks in disposable networkless no-device containers. No remote command, publication, service activation or production configuration change ran.

## Evidence

### Narrow source correction

Current published Wolf pins plugin016b4fc. Its [hardware block](https://github.com/games-on-whales/gst-wayland-display/blob/016b4fc66d62b6a34c37169ecf6d511eef140d7c/wayland-display-core/src/comp/mod.rs#L180-L214) has the same `bind_wl_display` call immediately before explicit legacy DRM registration. [Merged fix55](https://github.com/games-on-whales/gst-wayland-display/pull/55) removes that call and its unused import/mutability, retaining the explicit global and renderer construction. The local backport builds and passes library/plugin loading checks. Hardware registration and native rendering were untested at this initial local-build stage; subsequent native evidence is linked below.

The archive-based build reports plugin version `0.4.0-RELEASE`, rather than an embedded Git revision. This is not a new official release. Identify this experimental binary by its image ID, research labels and the narrow source change described here, not that version string alone.

### Current stable is not an otherwise identical Wolf

The [installed Wolf recipe](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/docker/wolf.Dockerfile) uses an Ubuntu/apt environment, Rust1.91.1, plugin67b1183 and external PulseAudio.

The [current stable recipe](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/docker/wolf.Dockerfile) uses Fedora/dnf, Rust1.96.0, plugin016b4fc and an embedded PulseAudio server supervised inside Wolf. Both declare GStreamer1.26.7, but identical version text does not establish identical base-image bytes or package ABI. The stable recipe copies compositor artifacts from its builder into the runtime plugin directory and runs ldconfig.

Therefore a current-stable-plus-fix candidate would incorporate upstream platform/audio changes relative to the running server. Calling the source correction narrow must not imply the whole server transition is narrow. It does avoid the additional Vulkan/GStreamer1.28/config-v8 changes in the open development integration.

### Local preparation facts

- Current filesystem availability was187,868,712,960 bytes. This is headroom at observation, not a measured build-size promise.
- An existing local `ghcr.io/games-on-whales/wolf:stable` image has ID `sha256:bd149837dec2d07db2d372d463f5072c2c52ecb2ac2fce785eb62b507f15c675`, revision `b133340696e3969cbbb28d31817077d2b76c98d5`, created2025-07-08. It is not the current stable image. It was not removed or retagged.
- Its recorded registry digest is `sha256:05cd6e5e0beebbd1d89edc2a377a337d366cebbfca942b31f927e10cdd140746`. This observation does not establish fresh registry availability.
- Current stable's separately checked linux/amd64 digest is `sha256:944dcff8039ba905db0c9db86bc9b049abe06a2d1d88acb1dd70665c5c31d659`, revision `db709cf`. Future preparation should pin this identity, not assume a cached `stable` tag is current.

### Authorized local build preparation

The pinned current-stable runtime was pulled by digest without moving the existing local `stable` tag. A networkless, read-only, capability-free baseline container confirms Fedora44, actual GStreamer1.26.7 and successful `waylanddisplaysrc` registration from the expected plugin path. Its SDK probe finds missing libinput/xkbcommon development metadata, not a runtime plugin failure. The first control also reports absent GPU drivers/devices and an unwritable default registry-cache path; these are retained local-envelope observations, not renderer acceptance.

Actual runtime SDK versions include Wayland1.26.0, GBM26.2.5 and libudev259. Builder-only development packages are selected to match runtime libinput1.31.3-1.fc44 and libxkbcommon1.13.1-2.fc44. The final image recipe copies only the rebuilt compositor into the pinned runtime; it does not copy builder libraries or development packages.

The108,440-byte pinned source archive has. Comparison of66 regular files finds exactly one changed file, `wayland-display-core/src/comp/mod.rs`. The backport removes the EGL bind, unused import and mutability; the original Cargo.lock is unchanged.. The comparison establishes the bounded source change, not runtime acceptance.

Build caching used a uniquely named BuildKit instance with its own state, four CPU equivalents and12GiB memory limit. No existing builder was selected or pruned. The owned builder and its state volume are now removed.

### Build attempts and actual smoke

| Attempt | Result                                                                                                                    | Disposition                                                                                                                                                     |
| ------- | ------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 01      | Rust compilation failed in input-event-codes-sys0.1.0 because bindgen could not find libclang. No candidate was produced. | Saved full log and cause record. Added clang-libs only to the compiler stage; no source/lock/runtime-library expansion.                                         |
| 02      | Release build completed and Docker loaded the candidate in69.43 seconds.                                                  | Retained the candidate and complete build result. Three upstream lifetime-syntax warnings remain unchanged; no warning suppression or unrelated source cleanup. |

Experimental candidate image ID: `sha256:2c4554f473f6ffc8f358715f1b90bc3844421a737adeaa4c4be4515344fb3c32`., size6,248,792 bytes.

The actual local smoke passes all12 recorded checks. Baseline image configuration matches the pinned identity; candidate retains every baseline layer with one added layer. RPM package inventory and selected Wolf/startup/supervisor/OS-file hashes match the baseline. The plugin hash differs as expected; all `ldd -r` relocations resolve. GStreamer1.26.7 loads the rebuilt `waylanddisplaysrc` from its intended path and reports the CUDA-memory caps. Both actual query containers complete without host GPU/input paths. These checks establish local packaging/loading compatibility, not hardware functionality or a full filesystem inventory.

The final smoke gives GStreamer a private writable registry-cache path, correcting the first control's cache-write setup warning. Absent CUDA drivers and other no-device scan warnings remain retained in raw evidence. No GPU fallback, native rendering, LabWC startup, protocol-global count, receiver delivery or teardown pass is claimed.

### Cleanup and disk retention

the recorded observation confirms the exact builder container and its owned state volume absent, no owner-labeled containers remaining, the preexisting local `stable` tag unchanged, and the candidate retained. Measured free space rose from177,348,395,008 to183,617,982,464 bytes during cleanup, a5.84GiB increase. No broad prune or forced image deletion ran.

The generic BuildKit input image remains because its prior ownership was not established. Keep the pinned baseline and candidate, which share base layers; the candidate adds about6.25MB of file content. No duplicate image SAVE/archive was created. Small source, patch, recipes, helpers and failed/passing evidence remain under the owned output root.

The first cleanup-report parser misclassified lowercase `no such volume` as failure. Corrected the report using the retained returncode/stderr without repeating cleanup; the original parser error is recorded.

## Findings

The local candidate is built and passes the promised no-device library/plugin smoke. No runtime library or package expansion was needed; only builder-only development packages and clang-libs were added. The stock Batocera payload is untouched. Current stable's distribution/audio differences remain relevant to any later server transition.

## Dead ends / failures

Do not rebuild the installed Ubuntu recipe against today's floating GStreamer tag and assume its original environment is reproduced. Do not substitute the much older locally cached stable image. Do not copy a compositor library built against arbitrary newer GStreamer or system libraries into Wolf and call ABI compatibility proved. Do not treat a local plugin-load check as GPU, LabWC or teardown acceptance.

## Reusable artifacts

The candidate can be reconstructed from the pinned stable recipe and the narrow source change described above. Build and plugin-registration success did not qualify GPU rendering or LabWC. Rebuild intermediates were removed; the preexisting cached Wolf image was not changed. Historical local candidate availability is not a resumption prerequisite.

## Decision impact

The initial local-only build and smoke scope completed without remote selection or publication. The user subsequently authorized the [bounded patched native trial](patched-native-labwc.md), which transferred and temporarily activated this exact candidate on the existing upgraded stack. No permanent Nix selection or registry publication occurred.

The native runs attribute one parent legacy DRM global/device event and establish stock LabWC on the NVIDIA RTX 3090, a negotiated 1280×720 nested output and stock Xwayland startup. The initial observer-format and bounded-shutdown problems are corrected. The unchanged stock resolution utility rejects the refresh-less nested mode, and the real SDL Wayland client cannot acquire an EGL display. Candidate service/API/audio survive owned teardown; the older outer-Wolf crash is not reproduced. Preserve both historical failures and the remaining failed contracts.

Published stable has been restored and remains the operator-tested deployment. The existing beta app's title is now `Batocera v43.1`, with every other parsed config value unchanged. Remote trial images, archive, native state and runtime selectors are removed; compact evidence and the sole canonical SAVE remain. Continue only bounded probes for the remaining contracts; preserve production homes and recovery inputs, and do not launch a second shared stack.

A fresh read of the [Wolf PR567 API](https://api.github.com/repos/games-on-whales/wolf/pulls/567) on2026-11-22 still reports `state: open` and `merged_at: null`, with head2438f657400a304fd4d3ac485399d568a99d9975. Its body describes Vulkan encode, config-v8 migration and broader GStreamer changes. Subsequent [official-image research](upstream-wolf-image.md) verifies a published upstream branch image for that exact head; the user selects it instead of maintaining this local backport. Open PR status does not mean its branch image is unavailable or a stable release.

## Follow-up questions

The user rejects modifying stock resolution files. [Normal-GPU](normal-gpu-native.md) and [native additive adapter](native-resolution-adapter.md) research clears EGL and passes the exercised SDL/input sequence, actual resolution apply/state checks, ES standalone, RetroArch menu, stock-launched MrBoom and positive temporary hotkey-context persistence/reset at1280×720/60. Preserve the earlier focus-timing failure and corrected envelope defects. The user subsequently chooses the [official upstream image](upstream-wolf-image.md), cancelling the fork/submodule request. The operator has now activated its pinned digest; production config-v8 migration preserves all profiles. Actual Moonlight sessions fail in its default Vulkan HEVC encoder on NVIDIA570.195.03. [GPU research](upstream-gpu-encoding.md) proves finite CUDA/NVENC encoding works; the parent applies only the supported encoder-order correction and verifies restarted server health. Client retry and this different image's native application route remain unqualified. The shared PulseAudio race remains explicit. Do not revive a maintained project backport or transfer this candidate's native acceptance to the official development image.
