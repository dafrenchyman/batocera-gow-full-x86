# Research: Official upstream Wolf image for stock v44 LabWC

## Question

Which official Wolf image contains the duplicate-`wl_drm` correction, and what does selecting it change for the existing Batocera v43.1 catalogue and NVIDIA RTX 3090 host? A source-backed candidate and immutable registry identity answer image selection. They do not establish native rendering, encoding or teardown acceptance.

## Context

The user now chooses an official upstream image rather than a fork or locally maintained backport. No fork, submodule, commit, push or upstream PR is part of this work. The owner is the [v44 upgrade exploration](../explore.md). Earlier [DRM research](legacy-drm-compatibility.md), [narrow candidate](labwc-candidate.md) and [operator-applied stable upgrade](proxmox-wolf-upgrade.md) retain the historical diagnosis and experiments.

The running accepted baseline is official stable `db709cfd3f0f49dfd7d00495940119309692b535`, not the much older `ee271038` image that started the investigation. Preserve the existing `Batocera v43.1` app, image, runner and home. A future v44 entry must be a separate beta app with separate userdata; this image investigation does not register the raw experimental v44 payload as working.

## Method

On 2026-11-22, read the official GitHub release, branch, pull-request and commit-comparison APIs, commit-pinned Wolf build/configuration sources, the selected compositor hardware-initialization block, NVIDIA's Vulkan Video requirements and hardware encoder matrix. Read the existing local deployment evidence to separate measured driver state from source claims. The independent image-evidence task resolved the official registry branch and saved its index, platform manifest and image configuration. This source investigation ran no builds, maintained test suites, GPU experiments, remote commands or service activation. Runtime and deployment outcomes require their own evidence.

## Evidence

### Latest GitHub, stable and the open integration are different selections

| Selection at observation                      | Exact Wolf source                          | Build inputs relevant here             | Status                                             |
| --------------------------------------------- | ------------------------------------------ | -------------------------------------- | -------------------------------------------------- |
| Installed accepted stable, release `v2026.11` | `db709cfd3f0f49dfd7d00495940119309692b535` | GStreamer 1.26.7, compositor `016b4fc` | Official release, missing PR55 correction          |
| Default GitHub branch `beta`                  | `ac2461f68feda41fdc7a7c8e812b9ab4b80520b7` | GStreamer 1.26.7, compositor `016b4fc` | Newer development head, still missing correction   |
| Official branch `feat/vulkan-encode`, PR567   | `2438f657400a304fd4d3ac485399d568a99d9975` | GStreamer 1.28.4, compositor `1c274e9` | Official development image, PR open and not merged |

The [latest-release API][release] reports `v2026.11`, targeting `db709cf`, with `prerelease: false`. Its release notes define `stable` as the monthly release and `beta` as the development branch. The [beta API][beta] reports `ac2461f`; its [recipe][beta-recipe] still checks out `016b4fc`. The [PR567 API][pr567] reports `state: open`, `merged_at: null`, exact head `2438f657`, branch `feat/vulkan-encode`, and head repository `games-on-whales/wolf` with `fork: false`. It is upstream-owned, but it is not a merged stable fix. GitHub's populated `merge_commit_sha` field is not evidence of a merge when `merged_at` is null.

The existing post-deployment inspection identifies installed stable's linux/amd64 manifest as `sha256:944dcff8039ba905db0c9db86bc9b049abe06a2d1d88acb1dd70665c5c31d659` and image ID as `sha256:51f60133f43a6f4e775ef1d20d2a630b0b0e23ebfcc340255e798fbeb5625199`. Thus the host is already on the latest official release observed here, but not the latest GitHub development commit. Updating to default beta alone would not integrate the required compositor correction.

### PR55 ancestry and the meaning of DRM

The [GitHub comparison][ancestry] from merged plugin PR55 commit `f1ee637a178d64d599e4d519f0d76d50ac547f8a` to `1c274e9` returns `status: ahead`, `ahead_by: 115`, `behind_by: 0`, with the merge base equal to `f1ee637`. This proves ancestry, not merely similar patch text. The selected full plugin revision is `1c274e9b09d20487e2ba20c66d0bf1f1b75f9992`.

Its [hardware block][plugin] creates the GLES renderer and linux-dmabuf global, omits `bind_wl_display`, and retains its explicit `create_drm_global`. The inline explanation says the removed EGL bind only supplied an unused EGLBufferReader import route. This matches [merged PR55][pr55] and the producer mechanism recorded in [legacy DRM research](legacy-drm-compatibility.md). The [PR567 Wolf recipe][recipe] actually pins this corrected plugin revision. This is the missing Wolf integration, not a request to reimplement the fix.

DRM here means Direct Rendering Manager, Linux graphics infrastructure. `wl_drm` is its legacy Wayland buffer-sharing/device-discovery protocol. It does not mean digital rights management or content protection. The earlier failure was redundant producer registration exposing wlroots' single-device assumption, not a protected-media check. The [legacy DRM protocol XML][drm-protocol] defines device, authentication and buffer-import requests; the earlier local record contains the exact duplicate announcements and assertion.

### Exact official image identity

The upstream [publishing workflow][workflow] emits branch tags with `type=ref,event=branch`, SHA tags with `type=sha`, and an unconditional `alpha` tag. It does not emit `latest`. `alpha` can be overwritten by another branch and is the wrong controlled-rollout selector.

The registry task resolved `ghcr.io/games-on-whales/wolf:feat-vulkan-encode` and saved the raw index, linux/amd64 manifest and image configuration. Its OCI revision is exactly `2438f657400a304fd4d3ac485399d568a99d9975`.

- Observed index digest: `sha256:e9f110977fa445798b05ed3ef8bdf90013f7a6d13dd2ce007285feb2610f8fd5`.
- Selected linux/amd64 manifest digest: `sha256:633a67fcda0d4ac7ce37621813c82842fd554fe3a41619c3e6d6a34d6b99cde3`.
- Manifest's image-configuration digest: `sha256:2baad5c315a7014abde52a4f0fbac18192254f4ee35df5d3156052131f63a9a5`.
- Immutable platform reference: `ghcr.io/games-on-whales/wolf@sha256:633a67fcda0d4ac7ce37621813c82842fd554fe3a41619c3e6d6a34d6b99cde3`.

A registry label connects published metadata to source. It does not prove that GPU-dependent code works. Keep runtime findings distinct from this identity result.

### This is a broader runtime change than PR55

The [Wolf recipe][recipe] uses GStreamer 1.28.4 and builds the compositor with its CUDA feature. The [GStreamer recipe][gst-recipe] applies the compositor's ordered `patches/series`, including Vulkan H.265/AV1 encode and multi-session changes, overlays Vulkan headers `v1.4.341`, and pins the context-forwarding gst-interpipe revision `0c454917cb3cf4f2b2f2729f5f72a4dee072c7c9`. It checks for Wayland server at least 1.23 and build-time Vulkan video extension definitions. The [driver recipe][gpu-recipe] also changes Mesa packaging to RPM Fusion freeworld Vulkan drivers for AMD/Intel H.264/HEVC support. Those Mesa changes do not replace the host's proprietary NVIDIA userspace requirement.

These are build requirements and source selections, not proof of the final loaded library inventory or driver capabilities. The existing stable baseline already uses Fedora and embedded PulseAudio. Those are not newly introduced by this branch relative to the presently accepted host.

### Config v7 to v8 migration boundary

The selected [loader][config] runs migration before encoder discovery. For `config_version <= 7`, it:

1. Renames the current file to `<source>.v<version>.old`, such as `config.toml.v7.old`.
2. Writes fresh defaults and parses the old and new files.
3. Copies the complete `hostname`, `uuid`, `paired_clients` and existing `profiles` TOML nodes into the new file.
4. If only legacy top-level `apps` exists, constructs profiles instead. That is not the recorded current catalogue shape.
5. Writes the resulting new config and then loads settings and selects encoders.

Consequently, the existing v43.1 app object inside `profiles` is preserved by this migration's copy operation, including runner image/name, env, mounts, render-node and app audio/video override blocks. It does not globally replace old app images with Fedora defaults or create a v44 app. [INFERENCE] With unchanged title and icon, its generated Moonlight app ID also remains unchanged because both stable and branch `generate_app_id` hash those same two values. This is source-defined behavior, not a fresh byte-for-byte comparison of the live v7 catalogue against a branch-generated v8 file.

Top-level `gstreamer` and other top-level customizations are not copied. The [v8 defaults][v8] put Vulkan first for H.264, HEVC and AV1, ahead of nvcodec/VA/QSV/software alternatives. Copying the profiles does not preserve their previous effective inherited encoder settings. App overrides can still affect pipelines and must be considered separately.

The checked-in `config.include.toml` still says v7, but the selected [CMake definition][cmake] explicitly regenerates it from `config.v8.toml` during configuration. Reading that stale include alone gives the wrong compiled-default conclusion. The serialized `WolfConfig` type also retains a default version of 7, but explicit `config_version = 8` from generated defaults controls a newly created or migrated file.

Do not confuse migration with later API persistence. The same loader file's `update_profiles` reconstructs app records without their audio/video override objects. The [existing upgrade record](proxmox-wolf-upgrade.md#external-wolfmanager-compatibility) already flags that separate persistence risk. Avoid catalogue/API rewrites as an incidental part of image selection.

### Rollback requires state as well as an image

Migration writes the live config even if subsequent encoder discovery fails. Its backup name is deterministic, not an independently versioned snapshot, and the source does not provide a reverse-v8 migration. Stable's [loader][stable-config] migrates only versions at most 6 to v7; it does not convert v8 back to v7. A service/image rollback alone therefore does not restore the previous configuration.

Before any separately authorized activation, retain an independent root-only snapshot of the current v7 config directory and compare the complete parsed `profiles`, `paired_clients`, hostname and UUID against the migrated copy without exposing private values. Retain exact stable image recovery and its matching NVIDIA payload, keys/certificates and existing migration/fake-udev recovery state. Preserve an existing `.v7.old` rather than assuming the loader's deterministic pathname is sufficient. Restore the intended config snapshot while Wolf is stopped before stable recovery. Do not overwrite production app homes or use this migration to merge v43.1 and v44 userdata.

Changing an image reference on disk without activating Wolf does not itself run this migration. Starting the selected image against the production config does. These are different operational boundaries.

### Encoder selection, controls and NVIDIA limits

The [loader][config] selects the first available encoder in each ordered list. Vulkan requires a registered plugin, constructible configured elements and a positive [selected-GPU probe][probe]. The probe resolves the encoder render node through sysfs, matches PCI vendor/device IDs to Vulkan physical devices, and checks codec-specific enabled extensions `VK_KHR_video_encode_h264`, `VK_KHR_video_encode_h265` or `VK_KHR_video_encode_av1`. It returns false when it cannot resolve the GPU or open Vulkan. Extension detection and element construction do not exercise a complete stream.

`WOLF_RENDER_NODE` selects the app render node; `WOLF_ENCODER_NODE` defaults to that node but can select another encoder GPU. Do not infer that an arbitrary Vulkan encoder registered by another GPU qualifies the selected node. The branch adds its per-GPU check for this reason.

The image default is `WOLF_USE_ZERO_COPY=TRUE`. That allows Vulkan preference; it does not force a Vulkan encoder past the capability checks. If Vulkan is unavailable at selection, the configured alternatives remain. There is no source-backed promise of retrying another encoder after an apparently available encoder fails during actual streaming.

Exact uppercase `WOLF_USE_ZERO_COPY=FALSE` removes all Vulkan entries from the default codec lists before selection. It also disables CUDA/VA zero-copy producer output, so it is not a Vulkan-only switch and can change performance. Default nvcodec fallback still uses `cudaupload` and `cudaconvertscale`; FALSE does not mean software-only encoding. Explicit app encoder overrides are not rewritten by this filter. Do not describe it as a universal ban on any manually configured Vulkan pipeline.

The [producer][producer] sets `waylanddisplaysrc vulkan=true` only when selected producer caps contain `VulkanImage`. Otherwise it does not force that property. When H.264 selects Vulkan, HEVC/AV1 are disabled if their selected encoders cannot consume the shared Vulkan-image producer. The branch marks app HDR support false. These rules avoid known incompatible combinations, not every driver/runtime failure.

NVIDIA's [Vulkan Video system requirements][nv-vulkan] list Linux driver 550.40.07 or newer and Pascal or newer hardware. Its [support matrix][nv-matrix] identifies RTX 3090 as Ampere with H.264 and HEVC encode, but no AV1 encode. Loaded host driver 570.195.03 and its version-matched userspace volume were measured in the accepted stable deployment evidence. That driver exceeds NVIDIA's published general Vulkan Video minimum, and the GPU family meets its general hardware requirement. These facts justify qualification; they do not qualify this Wolf image or assert the installed driver exposes every extension and format needed by its patched GStreamer stack.

In particular, no source result here proves NV12 external-memory import/export, interpipe context routing, Vulkan conversion/encoding, CUDA fallback encoding, LabWC rendering or safe shutdown on 570.195.03/RTX 3090. NVIDIA's encoder hardware matrix is not a container-runtime compatibility guarantee. The previously reported upstream NVIDIA success used driver 620.70.06 and another compositor, so it cannot fill this gap.

### Observed boot abort and shared upstream audio race

The independent actual entrypoint log records a real `pa_queue_push` assertion during the first no-device, network-none Wolf start, exit status 6 and a supervisor restart. The restarted process reaches Pulse router setup and answers through embedded PulseAudio. This is not a clean boot qualification.

The stack resolves to `PulseAudioRouterState::enable_pulse_subscribe`, specifically its initial `pa_context_get_sink_input_info_list` call. The [router source][router] submits that operation through [queue_op][pulse]. Despite that name, the READY path calls the operation immediately on the caller's thread. `connect` runs a plain `pa_mainloop_run` in a separate detached thread, with no lock or mainloop-thread dispatch around the caller's `pa_context_*` accesses. PulseAudio's [official threading documentation][pa-threading] states that its objects cannot be accessed concurrently.

A direct byte comparison of the pinned stable, beta and candidate source files found the relevant lifecycle implementations identical. This establishes source correspondence, not runtime acceptance.

[Open upstream PR578][pr578] describes this same unsafe cross-thread access, similar `queue.c` assertions and occasional boot aborts, and proposes `pa_threaded_mainloop` with operation locking. The API reports open, unmerged, head `6b263794ba69ffa63db64696da781e4a9e4e70f6`. This correction is absent from each source revision compared here. Its head lives in contributor fork `xerktech/wolf`, so it is not an alternate official image selection under the user's requirement. Do not backport it or silently select that fork.

The [independent upstream test comment][audio-review] confirms other failures fixed by PR578, but explicitly did not reproduce queue assertions. Keep that limit rather than claiming independent reproduction of this exact crash. [INFERENCE] The local stack, identical unsafe source and author's queue-assert report strongly fit a preexisting audio race, not an audio code regression introduced by Vulkan encoding. The local trace does not reveal the racing thread schedule, and identical source does not rule out image-dependent timing or library effects.

Do not count the later printed stack as a second shutdown abort. The same log records the restarted process's graceful shutdown and supervisor exit status 0. [Exception handling][exceptions] saves the first abort in `cfg/backtrace.dump`; the next process calls `check_exceptions` before `run`, resolves the old stack and prints it. [INFERENCE] Buffered stdout explains why that startup stack appears beside shutdown logs. No second assertion is present there. The [mDNS thread][wolf-main] catches its own exception and logs it; a nearby network-none mDNS failure is not evidence that it corrupts PulseAudio.

The requested differential bridge-network experiment belongs to the image-evidence task. Neither one clean restart nor a later stable comparison can erase the observed candidate abort. They can distinguish this restrictive network envelope from a reproducible branch-specific failure.

### Actual local runtime and migration evidence

Image evidence records actual GStreamer 1.28.4 plugin loading, resolved Wolf/fake-udev dependencies, bounded software x264 and surfaceless EGL video pipelines, and a real PulseAudio pipeline. The first network-none entrypoint boot abort remains failed evidence. A subsequent paired private-bridge comparison runs exact stable and candidate images for 28 seconds each. Both answer their Unix apps API and Pulse probes with one Wolf spawn, no restart/assertion and graceful Wolf exit0. Both still log mDNS failure and reset the isolated HTTPS probe; those paths are not accepted. These short observations do not repair or rule out the known intermittent audio race.

The software x264, software GL and audio pipelines each exit0; software GL uses `LIBGL_ALWAYS_SOFTWARE=1 GST_GL_PLATFORM=egl GST_GL_WINDOW=surfaceless GST_GL_API=gles2`, and audio uses the `auto_null` sink with PulseAudio17.0. The bounded entrypoint exits124 while PulseAudio, Wolf and HTTPS have reached running/listening states, but the initial Wolf47 abort and supervisor restart to Wolf70 prevent a clean-pass claim. `wolf --version` starts the actual daemon and exits11 in the networkless, capability-dropped container; it supplies no Wolf release version. Both bridge HTTPS `serverinfo` probes reset with curl exit56.

These local tests expose no GPU/DRM or host input devices, host binds, Docker socket or published ports. Initial tests use network none; the follow-up uses only an owned internal bridge. Container writable layers/tmpfs and that bridge are removed, the existing container set and count of10 volumes remain unchanged, and the selected image is retained untagged without global pruning. Hardware plugin/driver-file presence and `waylanddisplaysrc` registration are not live `wl_drm`, Vulkan encoding, native Batocera, Moonlight, heard-audio or physical-controller proof.

The actual candidate daemon migrates a wholly synthetic v7 configuration to v8. The full parsed profiles object, hostname, UUID and paired clients remain equal; `.v7.old` is byte-identical to the input. The deliberately unknown top-level and custom GStreamer markers disappear as source predicts. No production configuration was copied into this local fixture. All owned containers and the internal bridge are removed; the reusable official image remains locally cached without moving stable tags or creating an archive.

### Requested configuration updates and activation boundary

Parent updates the separately owned host-config Wolf module to the selected linux/amd64 digest. The already-active host-config module's `wolf_image` default is updated to the same digest so the existing deployment path does not restore the old selection. Actual Nix builds materialize software/AMD/NVIDIA Compose and service outputs for both modules; evaluation observes the exact selected image in all six outputs and no Wolf service when disabled. This is module-output verification, not a full host-system build or activation. Alejandra and deadnix pass both modules; Statix passes the active host module but reports the requested legacy module's unchanged repeated-`systemd`-key warning W20. No unrelated module restructuring is performed.

The live `/etc/wolf/docker-compose.yml` was a Nix-managed symlink. Parent preserves its original target, exact old Compose and a root-only copy of the current configuration directory in an independent private rollback snapshot. The image-only candidate passes the real host Compose parser, is added as a new immutable Nix-store file and replaces the symlink atomically. No existing Nix-store file is modified. Actual selection evidence proves only `services.wolf.image` changes; manager, environment, devices, volumes and project identity remain unchanged.

The complete live configuration and parsed v43.1 app remain unchanged at this selection-only checkpoint. No `config.toml` edit, application registration, home migration, NixOS switch or service restart occurs. The running server still uses accepted stable; the new Compose selection takes effect on a later start. Before activating it, keep this rollback snapshot and qualify the actual GPU/encoder/stock-LabWC route rather than attributing the previous narrow candidate's success to this different image.

An independent post-update server check re-parses the real Compose file, verifies its selected digest, confirms byte-identical config and rollback snapshot, and observes accepted stable still running with healthy Unix APIs and one real Pulse sink/source. At this selection-only checkpoint the config remains v7, sessions/lobbies are both zero, and no service or NixOS activation has occurred. The later operator activation below is a separate event.

### Operator activation and NVIDIA encoder recovery

The operator subsequently deploys and rebuilds. Actual host inspection observes the exact selected official image running with config v8. All five profiles/twenty apps, paired clients, hostname and UUID equal the pre-migration snapshot; the complete v43.1 app remains unchanged. Healthy Unix APIs and PulseAudio do not establish streaming acceptance.

The operator reports failed Moonlight connections. [GPU encoding research](upstream-gpu-encoding.md) identifies the actual failed HEVC pipeline: Wolf selects Vulkan, but GStreamer requires Vulkan API1.4.306 and the matching NVIDIA570.195.03 stack exposes1.4.303. Actual H.264/HEVC codec extensions are present. This is a runtime API-version gate, not a proven driver-volume mismatch or missing HEVC hardware. A same-version payload rebuild will not raise that API version.

The exact official image and current read-only NVIDIA payload pass real finite H.264 and HEVC CUDA/NVENC encode/decode probes: ninety changing1280×720 frames each, ninety decoded frames each. Parent then moves only the complete existing nvcodec entries ahead of Vulkan in both codec preference arrays, retaining zero-copy and every other parsed configuration value. Guarded application compared parsed state and retained an independent root-only pre-correction v8 backup. Keep that snapshot distinct from the pre-v8 migration backup and verify the intended version before recovery.

The managed `wolf.service` is stopped cleanly, the configuration is replaced atomically, and the same service is started. Independent recovery health observes the unchanged official image, active service/container with zero restart count, effective H.264/HEVC `nvcodec`, NVIDIA zero-copy, RTSP/control listeners, healthy sessions/lobbies/profiles APIs and one Pulse sink/source. Profiles and paired clients remain equal; no current startup ERROR is observed. The operational correction changes no app entry, image pin, stock Batocera file or driver payload. The operator subsequently confirms Moonlight connects and runs fine, clearing the recovery blocker. This is client evidence for the existing app, not stock-v44 or measured cadence. Fresh [official-image native qualification](upstream-native-labwc.md) resumes separately.

## Findings

There is an official, published upstream branch image whose declared source pins a descendant of merged PR55. Installed stable and latest default beta still lack that fix. Use the immutable linux/amd64 branch manifest when selecting the upstream candidate, not `stable`, `beta`, `alpha`, a guessed `latest`, or the local backport.

The branch is a development integration with config-v8 and a different GStreamer/compositor/encoder stack. Actual production migration preserves full profile objects but replaces inherited GStreamer defaults. The current driver's Vulkan API fails the new encoder gate despite exposing the codec extensions. Actual CUDA/NVENC encode/decode passes; the supported encoder-order correction and managed restart are recorded above, separately from still-pending real client and native application acceptance.

## Dead Ends / Failures

- A first request for `state/default/config.toml` returned 404. The repository tree identifies versioned `config.v8.toml`, and CMake identifies which version becomes the include. No missing source was inferred from the guessed pathname.
- The checked-in v7 include and the serialized version default are not the built image's migration target. Follow generation from CMake.
- A merged dependency fix is not automatically integrated into Wolf stable or default beta. Check the recipe pin and ancestry.
- `WOLF_USE_ZERO_COPY=FALSE` avoids default Vulkan selection but does not preserve CUDA zero-copy or bypass explicit app overrides. It cannot stand in for GPU qualification.
- Native success of the temporary narrow candidate is useful diagnosis, not acceptance of this different official image. Do not repeat the rejected fork/backport path as the deployment solution.

## Reusable Artifacts

The immutable official image identity, migration results, failed boot and successful bounded controls are recorded above. Public source links below identify implementation claims; mutable API links describe status observed on the stated date. Stable migration and NVIDIA observations remain in [the deployment record](proxmox-wolf-upgrade.md). Root-only migration backups remain operational recovery inputs.

## Decision Impact

The official immutable PR567 branch image is the source-correct candidate the user requested, replacing the rejected maintained-backport approach. It is now operator-activated. The default Vulkan HEVC client pipeline fails on the current driver; the minimal NVIDIA/CUDA preference correction is applied and startup health passes. Neither that recovery nor a prior clean boot erases the observed audio abort or substitutes for client/native application acceptance. An open development PR is not a stable release.

Keep image selection, on-disk Compose/Nix edits, service activation, config migration and app registration separate. The parent owns configuration changes and any deployment outcome. Preserve accepted v43.1 and its userdata throughout. A working v44 catalogue entry requires the separately identified stock payload plus additive resolution integration and runtime acceptance; it must not be registered from an unqualified raw image.

## Follow-Up Questions

The source/identity and image-pin updates, operator activation, preserved config-v8 migration, NVIDIA encoder preference correction and successful operator Moonlight retry are recorded above. [Resumed exact-image stock-v44 research](upstream-native-labwc.md) passes initial native/X11 diagnostics, resolution checks and ES/RetroArch/MrBoom rendering. [Application interaction](stock-game-input.md) exposes a stock launcher controller-monitor shutdown hang after genuine emulator exit. An actual stock-dispatched project `gameStop` hook now releases that wait through a same-device metadata notification, with launcher zero before cleanup and no stock patch. Metadata-derived RetroArch120 configuration also passes; autonomous unchanged-stock exit, physical gameplay and measured cadence do not. Preserve finite GPU pipelines, actual server-side captures, existing-app client acceptance and future stock-v44 client acceptance as distinct evidence.

[release]: https://api.github.com/repos/games-on-whales/wolf/releases/latest
[beta]: https://api.github.com/repos/games-on-whales/wolf/branches/beta
[beta-recipe]: https://github.com/games-on-whales/wolf/blob/ac2461f68feda41fdc7a7c8e812b9ab4b80520b7/docker/wolf.Dockerfile
[pr567]: https://api.github.com/repos/games-on-whales/wolf/pulls/567
[ancestry]: https://api.github.com/repos/games-on-whales/gst-wayland-display/compare/f1ee637a178d64d599e4d519f0d76d50ac547f8a...1c274e9b09d20487e2ba20c66d0bf1f1b75f9992
[plugin]: https://github.com/games-on-whales/gst-wayland-display/blob/1c274e9b09d20487e2ba20c66d0bf1f1b75f9992/wayland-display-core/src/comp/mod.rs#L357-L407
[pr55]: https://github.com/games-on-whales/gst-wayland-display/pull/55
[drm-protocol]: https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/0.20.2/protocol/drm.xml
[workflow]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/.github/workflows/docker-build.yml
[recipe]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/docker/wolf.Dockerfile
[gst-recipe]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/docker/gstreamer.Dockerfile
[gpu-recipe]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/docker/gpu-drivers.Dockerfile
[config]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/state/configTOML.cpp
[v8]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/state/default/config.v8.toml
[cmake]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/CMakeLists.txt
[stable-config]: https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/state/configTOML.cpp
[probe]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/vulkan-probe/vulkan-probe.cpp
[producer]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/streaming/streaming.cpp
[nv-vulkan]: https://developer.nvidia.com/vulkan/video/get-started
[nv-matrix]: https://developer.nvidia.com/video-encode-decode-support-matrix
[router]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/audio/pulse_router.cpp
[pulse]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/core/src/platforms/linux/pulseaudio/pulse.cpp
[pa-threading]: https://freedesktop.org/software/pulseaudio/doxygen/threaded_mainloop.html
[pr578]: https://api.github.com/repos/games-on-whales/wolf/pulls/578
[audio-review]: https://github.com/games-on-whales/wolf/pull/578#issuecomment-7066507608
[exceptions]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/exceptions/exceptions.h
[wolf-main]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/wolf.cpp
