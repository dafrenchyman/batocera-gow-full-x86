# Research: Declarative Wolf upgrade in host-config

## Question

Does the user's host-config NixOS module own the installed old Wolf, and what must change to upgrade it persistently while continuing stock Batocera v44 LabWC research?

## Context

The user identified a separately owned host-config NixOS Wolf service module, `gow-wolf.nix`. Its declaration and deployment behavior are summarized below; this record does not require access to that checkout.

host-config owns host/service configuration. This Batocera repository owns its application image and upgrade exploration. The [local patched Wolf candidate](labwc-candidate.md) remains local-only. The user has now applied the bounded Nix update through their own repository script. Read-only SSH inspection confirms published stable, embedded audio, the versioned driver volume and migrated configuration are running; no assistant restart or configuration edit was performed.

## Method

The initial investigation read the supplied module, import/settings wiring and Pulumi upload/switch implementation, then evaluated the original module through local NixOS 25.05. A second evaluation changed only Compose image content to examine restart dependencies. These were real module evaluations, not mocked lib behavior. No host build or switch ran.

Independent read-only source tracks compared pinned upstream audio/GPU/configuration requirements and legacy Wolfmanager compatibility. Bounded read-only SSH queries returned TOML structure counts and the existing NVIDIA payload layout, without exporting client identities, certificates or configuration contents. No remote write or service operation ran.

A subsequent local Docker probe exercises copy-up with two uniquely labeled disposable volumes and four no-device, networkless containers using the already-cached candidate image. It writes only its own volume, compares SHA256 against a fresh-volume and image-only control, then removes and verifies absence of all six resources. No driver installer/image was built or downloaded, and the live NVIDIA volume was not accessed.

## Evidence

### Original declaration and deployment path

- The original `gow-wolf.nix:111-115` pinned `ghcr.io/games-on-whales/wolf:sha-ee27103`, matching the installed Wolf revision recorded in earlier host research.
- The module also declares external Wolfmanager `202508.001`, API socket and runtime mounts, NVIDIA devices/driver volume, firewall ports, host PulseAudio, and the Compose systemd unit. This is not an application-image setting inside the Batocera repository.
- `config/extra_services/default.nix` imports this module. `config/configuration.nix:340-345` forwards `settings.gow_wolf`. `config/settings.nix` merges defaults with `/etc/nixos/settings.json`; `NixSettings.gow_wolf` is an optional dictionary.
- `pulumi/nixos/nixos.py:42-89` uploads the configuration tree to `/etc/nixos/`. Its setup method uploads settings JSON and invokes `nixos-rebuild switch`. Editing the source file is distinct from uploading, evaluating, switching and restarting containers.

### Original activation gap

Saved original evaluation inputs and results established, before the source change:

- Actual local input reports Nixpkgs `25.05pre-git`. This is not a measurement of the running server's channel.
- Changing the generated Compose Wolf image changes the Compose content.
- The rendered `wolf.service` remains byte-identical.
- `restartTriggers` is empty, while `restartIfChanged` is true.
- ExecStart uses `docker-compose -f /etc/wolf/docker-compose.yml up`; ExecStop uses the same file with `down`. WorkingDirectory remains `/etc/wolf`.

The original module did not couple Compose-content changes to its unit's restart identity. An image-pin edit alone was therefore not a reliable declarative application mechanism. Other unit/package changes could incidentally restart it. The local fix adds a Compose-source restart trigger while retaining `/etc/wolf` project identity; final evaluation observes the unit changing with an image override.

Stopping this unit stops the declared Wolf and Wolfmanager Compose stack. The old dynamically created Pulse sidecar is a separate lifecycle concern. No stop/switch was attempted.

### Current stable target and LabWC correction

Checked upstream stable is release `v2026.11`, Wolf `db709cfd3f0f49dfd7d00495940119309692b535`. Its linux/amd64 manifest is `sha256:944dcff8039ba905db0c9db86bc9b049abe06a2d1d88acb1dd70665c5c31d659`. Existing cached `stable` labels must not be assumed current. Prefer an explicit approved immutable reference rather than a moving alias for controlled rollout/rollback.

Current published stable and beta still lack the duplicate legacy-DRM correction. Upgrading the host declaration does not by itself resolve the LabWC startup assertion. The locally prepared candidate is current stable plus the narrow compositor correction, not the broad Vulkan-development integration. Its local-only image reference must not be placed into a persistent host declaration without an explicit image delivery/recovery plan.

### Audio and configuration migration

Pinned [current startup](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/docker/startup.sh) respects the existing `XDG_RUNTIME_DIR=/tmp/sockets`. With no explicit `PULSE_SERVER`, it selects embedded PulseAudio, sets `/tmp/sockets/pulse-socket`, and removes that path before starting supervision. An old live sidecar must not compete for that socket. A nonempty explicit `PULSE_SERVER` selects external audio instead; `WOLF_EMBED_PULSE=false` alone is overwritten and is not a control. Audio policy is a real rollout choice, not a guessed permission/ownership repair.

Pinned [configuration loading](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/state/configTOML.cpp#L213-L250) migrates config version 6 or older to v7 by renaming the original and creating defaults, then preserving hostname, UUID, paired clients and profiles, or wrapping old apps in profiles. Other top-level customizations are regenerated rather than copied wholesale. Existing profile app images are not globally changed to Fedora by that preservation step.

The pre-upgrade configuration query observed version 6, five existing profiles containing 20 apps, no legacy top-level apps, one app with video/audio override blocks, and a top-level GStreamer block. The legacy-app-to-Wolf-UI conversion branch therefore did not describe this configuration. Post-upgrade comparison below confirms the existing catalogue survived exactly.

A Nix generation rollback cannot undo the TOML rewrite or restore old audio state. Startup also rewrites the shared fake-udev executable. The automatic original-state backup is present and root-only; retain it and old image/driver recovery inputs. Owned-copy runtime migration was not exercised before the operator's activation. Actual post-upgrade comparison now establishes preservation for this boot, while the top-level GStreamer block has changed as upstream migration specifies.

### Existing GPU, state and API wiring

The current official manual NVIDIA deployment still uses `NVIDIA_DRIVER_VOLUME_NAME=nvidia-driver-vol` and the `/usr/nvidia` volume. Existing `/etc/wolf`, `/tmp/sockets` and `/var/run/wolf` identities can remain; there is no source-backed requirement to migrate app homes, runtime paths, GPU backend or host networking for this image update.

The original module's NVIDIA setup marker recorded only that a volume was built once. It did not establish compatibility after host-driver changes. The new preparation checks and observed driver identity are recorded below. Host PulseAudio may serve other consumers and was not removed merely because Wolf embeds its own server.

### External Wolfmanager compatibility

Retain external manager `202508.001`, its port3000, `NEXTAUTH_URL`, socket mount and whole persistent `/app/config` directory. Its users/database are distinct from Wolf profiles, certificates and app homes. Current Wolf's streamed Wolf UI is an app, not a required replacement for this manager or an always-on web manager.

Pinned [manager socket transport](https://github.com/games-on-whales/wolfmanager/blob/1681ecfbc794f88fc1d2d1a4686c734c6f559c05/src/lib/services/socket-service.ts) and current [Wolf API routes](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/api/unix_socket_server.cpp) retain the required socket and core client/settings/pairing/SSE contracts. No manager-specific Nix change is established. Source compatibility is not end-to-end execution.

A concrete preexisting mismatch remains: the release's [active pairing action](https://github.com/games-on-whales/wolfmanager/blob/1681ecfbc794f88fc1d2d1a4686c734c6f559c05/src/app/clients/actions/pairing.ts#L430-L470) requires a per-client detail request that neither installed nor current Wolf registers. This is not a demonstrated new upgrade regression and does not authorize changing family enrollment or fixing the manager here. Its source release points to commit `1681ecfbc794f88fc1d2d1a4686c734c6f559c05`; installed manager image bytes were not inspected.

Do not casually use profile/app API edits to repair the migrated catalogue. Current [profile persistence](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/state/configTOML.cpp#L472-L502) reconstructs persisted app records without carrying app video/audio override blocks. [INFERENCE] Such an edit can drop those overrides on disk; this has not been reproduced. The current configuration has one app with such overrides, so compare actual persistence on an owned copy before treating API editing as safe. Existing users, app titles, profiles, client folders and homes remain preservation requirements, not migration targets.

### NVIDIA regeneration and automatic freshness

The user selects embedded Wolf audio and requires NVIDIA regeneration for this upgrade, asking that code detect when preparation is necessary. This supersedes the external-audio-first recommendation. Keep the container mount at `/usr/nvidia`; the source volume's internal name need not be fixed forever.

The original setup read `/sys/module/nvidia/version` only after its permanent `/etc/wolf/.nvidia-driver-vol-ready` shortcut. It built a driver image and created a container mounting the existing `nvidia-driver-vol`, without comparing later driver identity or replacing populated volume contents. Its `RemainAfterExit=true` also prevented a Wolf-only restart from rerunning completed preparation. The local implementation below replaces that path.

[Docker's volume contract](https://docs.docker.com/engine/storage/volumes/#mounting-a-volume-over-existing-data) copies image contents into an empty volume, not a populated one. The actual local copy-up experiment passes all three checks: an existing volume retains its changed bytes; a fresh volume matches the image; reusing the existing volume does not refresh it from the image. All four probe containers and both volumes are confirmed absent afterward. Therefore deleting the marker and rebuilding an image is not a sufficient regeneration mechanism.

The original module fetched a moving upstream Dockerfile. The now-pinned [recipe](https://github.com/games-on-whales/gow/blob/9c486cf9f7e285fa041d9197e8d3a5275e51876f/images/nvidia-driver/Dockerfile) downloads the exact `NV_VERSION` installer, stages 64/32-bit userspace under `/usr/nvidia` without installing kernel modules, and includes Vulkan metadata. Pinning the recipe records the method; its floating base/package inputs do not establish bit-for-bit reproducibility.

The host's `extra_services/gpu.nix:89-120` enables the proprietary NVIDIA driver and modesetting without an explicit package override. A newly configured Nix generation and the currently loaded kernel driver need not change simultaneously. Use the loaded `/sys/module/nvidia/version` for the active userspace compatibility check; do not blindly inject libraries for a newer configured package before the kernel driver changes.

The user accepts versioned source volumes. The authorized local implementation now:

1. Runs NVIDIA preparation as the first Wolf `ExecStartPre`. Wolf's Docker restart policy is disabled; systemd owns restarts, including Docker restart propagation, so Docker does not bypass preparation at boot.
2. Derives the selected volume/image version from `config.hardware.nvidia.package.version` and compares the loaded `/sys/module/nvidia/version` at startup. A missing or mismatched module stops preparation with a reboot diagnostic rather than injecting incompatible userspace.
3. Requires managed/version/generation provenance labels, a real local volume, seven nonempty CUDA/encode/EGL/GLX/32-bit/Vulkan metadata paths, and a readiness record tied to the source image ID before reuse. The old unlabelled fixed volume is not reused or deleted.
4. Builds the driver image from the pinned recipe with an empty context and exact `NV_VERSION`. It seeds a fresh volume with `docker create`, never executes the scratch image's loader-less shell, removes the seed container, validates the payload and atomically publishes readiness. Matching owned unreferenced partial volumes can be reconstructed; foreign or referenced invalid volumes are refused.
5. Keeps `/usr/nvidia` unchanged and selects the same actual volume in Compose and `NVIDIA_DRIVER_VOLUME_NAME`. Names are static declarative values, so no runtime Compose environment-file interpolation is needed. The generation derives from the recipe revision plus setup generation `v1`.
6. Never overwrite or delete a driver volume still referenced by any container. Keep the previous selection for rollback through native acceptance; then remove only obsolete managed artifacts with no references or rollback role. This bounds retention instead of accumulating one large volume/image for every historical driver.

Versioned replacement and previous-payload preservation are accepted. The helper does not automatically prune historical versions; retirement remains a guarded operation after acceptance. The private-daemon smoke below confirms an old-style Compose `down` can read the new configuration and remove its old containers before the new external volume exists. Preparation success is not native NVIDIA or LabWC acceptance.

### Authorized local update and verification

Changed host-config files:

- `pulumi/nixos/config/extra_services/gow-wolf.nix`: configurable immutable stable Wolf selection, source-backed Compose restart trigger, NVIDIA preparation before audio handoff, systemd-owned supervision and Docker lifecycle dependencies.
- Sibling `gow-wolf-nvidia.sh`: six-argument driver preparation command with provenance/readiness checks and actual populated-volume creation. The existing recursive uploader includes this new file; upload it with the Nix module.
- `README.md`: operating procedure, rollback location, driver mismatch and LabWC limitations.
- `.secrets.baseline`: only two reviewed public recipe identifiers added, the source revision and content checksum. Existing detections/plugins/filters remain in place.

The embedded-audio helper atomically creates a root-only original-state backup, retaining config/keys/certificates, fake-udev and manager state. It preserves legacy sidecar inspect/restart metadata, disables restart and stops only a matching `WolfPulseAudio` ownership shape. Retain that backup and verify its completion/permissions before recovery; a Nix rollback alone cannot restore it. Foreign same-name containers and socket directories fail explicitly. No recursive runtime-directory ownership repair or automatic rollback is introduced.

Observed verification:

- Final Nix build/evaluation: actual software/AMD/NVIDIA unit/helper outputs built successfully; disabled mode has no Wolf unit; custom image selection changes the rendered unit. The local Nixpkgs fixture selects driver `570.144`, while the read-only server layout query reports loaded `570.195.03`. These are different machines/input sets, not a hardcoded host-driver change. The deployed module derives its value from that host's Nix configuration. No full server-system output was built.
- Driver lifecycle smoke: all 11 checks pass using the actual production helper, real Docker and explicitly synthetic tiny scratch payload files. Covers fresh build/population, unchanged warm reuse, missing-file recovery, referenced partial refusal, unreferenced recovery, foreign volume/image refusal, failed build, daemon failure and seed cleanup. This is not real NVIDIA library or GPU qualification.
- Isolated migration/supervision smoke: all 10 checks pass using the actual built helpers and runner in a private mount namespace and private Docker daemon. Covers original backup/permissions, repeat-start preservation, recognized sidecar metadata/handoff, foreign/absent sidecars, socket-directory/daemon failures, actual short-lived Wolf process exit propagation while manager remains alive, and old-unit shutdown with a changed missing external volume. No real Wolf/Pulse service was accessed by this isolated daemon. Daemon exited 0 and its private workspace was removed.
- Final static checks: Alejandra, Statix, deadnix, Bash syntax and ShellCheck all exit 0. Configured detector v1.5.0 finds only the two reviewed public pins, with zero unreviewed findings.
- Scoped hooks: formatting passes, but ordinary pre-commit refuses the unstaged baseline. No Git staging or other Git mutation was authorized or performed. Direct scanning passed without changing detector policy. Full repository hooks/Python tests and live native/GPU/audio acceptance are not claimed.

Failed verification preparations are retained, not product failures:

- The first read-only Nix evaluator could not read an unrealized source-backed Compose derivation. Building the outputs and using explicit read/write evaluation resolved the fixture prerequisite; no runtime workaround was added.
- Initial audio probe detected an existing local same-name sidecar and refused before creating a probe container or touching it. Verification moved to a private daemon.
- First private-daemon startup failed because its workspace-derived Unix-socket path was too long. Short paths under the namespace's private `/tmp` resolved startup. The failed workspace was removed.

All local driver-fixture images/volumes/containers and the isolated daemon workspace were removed with ownership checks. No real NVIDIA installer/library payload, large image archive, remote configuration write, NixOS switch, live service restart or registry publication occurred. The local patched Wolf candidate remains separate and unchanged.

### Operator-applied deployment inspection

The user reports applying their host-config update script and asks whether app image references or restarts are still needed. Read-only SSH inspection at `2026-11-21T06:41–06:47Z` observes:

- Initial inspection: running Wolf selects the exact approved manifest and revision `db709cfd3f0f49dfd7d00495940119309692b535`; loaded image is `sha256:51f60133f43a6f4e775ef1d20d2a630b0b0e23ebfcc340255e798fbeb5625199`. Docker restart policy is `no`, and the new systemd preparation/supervision commands are active.
- NVIDIA preparation built and subsequently reused `nvidia-driver-vol-570.195.03-9c486cf9f7e2-v1`. The loaded module, volume labels, readiness and `NVIDIA_DRIVER_VOLUME_NAME` agree. All seven required real payload files are nonempty. This establishes deployment of real driver files, unlike the earlier synthetic local fixtures; it is not full graphics or emulator qualification.
- Embedded `wolf` and `pulseaudio` processes are supervised and RUNNING. PulseAudio 17.0 answers a real protocol query at `/tmp/sockets/pulse-socket`; its idle sink is `auto_null`. The old `WolfPulseAudio` container is exited with restart disabled. Heard client audio remains untested.
- Configuration is now version 7. All five configured profiles, 20 apps, seven paired clients and the app-level audio/video override survive unchanged. The only differing top-level keys are `config_version` and `gstreamer`. All 29 original non-TOML files under `cfg` compare byte-for-byte equal. The original-state backup has `.complete`, root ownership and mode0700.
- Follow-up: read-only clients/apps/profiles/sessions/lobbies APIs return HTTP200 with `success=true`; there are no active sessions or lobbies at inspection. External Wolfmanager answers HTTP307 at its root, establishing HTTP availability, not authenticated browser acceptance.
- The profiles API returns four profiles while disk retains five. This is expected filtering, not catalogue loss: pinned [endpoint implementation](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/api/endpoints.cpp#L154-L164) excludes [reserved `moonlight-profile-id`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/events/events.hpp#L97). Final catalogue comparison proves the API ID set exactly matches configured non-reserved profiles. The separate apps API exposes the reserved profile's two apps.
- Wolf remains active/running with the same container start and systemd restart count1 across the inspection. The recorded previous container exit was zero and systemd restarted the stack automatically at `06:41:01Z`. This does not establish why it exited; no continuing restart loop was observed.

Existing stopped Wolf-UI containers started before the upgrade and ended during the `06:39Z` service/audio transition with exit132/139. Their retained stderr reports PulseAudio bad state and stdout reports the Wolf API SSE disconnect. These are transition-time failures, not evidence of a newly attempted UI launch against the now-running baseline. Do not blindly rerun their containers or infer that changing every app image repairs them.

Startup also reports optional VAAPI discovery failures, an NVRTC symbol warning and software AV1 selection; H.264/H.265 select `nvcodec` with the NVIDIA zero-copy pipeline. The driver recipe build emitted an old `libGL.so.1` file-properties error but completed and passed the seven required payload checks. No claim of warning-free startup, 32-bit GL acceptance or functional encode/stream coverage is made.

No blanket TOML image replacement is indicated. Every configured reference equals its pre-upgrade value, including custom Batocera images. Four optional app references are not cached locally: Firefox, Lutris, ES-DE and XFCE `:edge`. Inspection did not pull images or establish their registry/runtime availability. No evidence attributes their cache absence to this upgrade.

No additional service restart is indicated by these observations. The user subsequently reports testing through Moonlight and finding it working normally, accepting the Wolf upgrade. This supplies basic operator-observed end-to-end evidence, without an enumerated app/audio/controller matrix. No failing launch was rerun to confirm their report. The LabWC experiment still needs the separately delivered corrected-compositor image; running published stable does not contain that fix. No application was launched, session stopped, profile edited, image pulled or resource pruned by assistant inspection.

## Findings

This is the correct persistent service declaration to update. It also exposes an activation dependency gap and non-image rollback requirements. A controlled upgrade must account for configuration migration and exclusive audio ownership while preserving Compose/profile/runner/home identity.

## Dead ends / failures

Do not treat a one-line floating `stable` change, a Nix-only rollback, or the local candidate tag as a complete rollout. Do not remove host PulseAudio, move userdata, alter NVIDIA devices or replace Wolfmanager without a demonstrated requirement and decision. A successful local module evaluation is not a full NixOS build or live compatibility result.

## Reusable artifacts

The Nix evaluation, synthetic driver-volume lifecycle and isolated audio/supervision methods and outcomes are recorded above. Temporary fixture resources were removed. The operator deployed the separate host-config source; subsequent assistant inspection made no configuration changes. Private root-only operational backups remain recovery inputs, not substitutes for native acceptance.

## Decision impact

The bounded user-authorized local host update is implemented and locally verified. `wolf_image` supports deliberate future selection of a delivered corrected-compositor image; the default is the checked published stable digest. It fits the existing `gow_wolf` settings dictionary without changing Python settings abstractions. Changing the default affects enabled hosts using it, so the operator chooses which host deployment script to run.

Keep permanent host changes in host-config and application changes here. The operator owns configuration deployment and planned interruption. The temporary patched-image trial and published stable upgrade remain distinct; neither local source completion nor module builds qualify Batocera v44 graphics.

## Follow-up questions

The operator-applied Wolf upgrade has healthy observed service/driver/audio/API state and an operator-reported successful Moonlight test. No blanket app-image change or further service restart is indicated. Continue planning delivery and native selection of the corrected-compositor candidate, preserving rollback inputs. This accepts the Wolf upgrade, not Batocera v44, LabWC rendering, every emulator/controller path or teardown safety.

### Existing-beta f580 activation and supervisor coupling, 2026-12-01

Ticket10's separately authorized existing-beta activation changes only `Batocera v44` runner.image to exact `sha256:f58012b517efb2a5e7e4a4d271689d2d7b7a49d3d448450884c9c911fac35410`, build `2e989c66fbe74d0c8a4310c89adbd660`. App523853240, runner/home `WolfBatoceraV44Beta5dbd10c7_20261128`, library mounts and original43.1 app754472486/release alias→762fb248 remain unchanged. An independent byte comparison verifies the exact original configuration in a root-only pre-activation backup, which remains required for recovery. Every other config byte/comment survives.

One exact-container Docker restart with30s grace succeeds. It does not remain only one Wolf lifetime. Read-only evidence identifies the real coupling: live `wolf.service` starts the immutable `wolf-compose-runner`, which runs Compose-up then waits for that exact container to exit. The direct restart releases `docker container wait`; systemd invokes its existing `ExecStop` Compose-down with60s timeout and `Restart=always` recreates both Wolf and manager plus the project network. Journal timestamps and exact Docker lifetime events agree. This explains the named manager disappearance/recreation rather than treating it as harmless unexplained family activity or claiming every container survived. The earlier09 record had observed the same named effect without establishing this causal unit contract.

Current05:24:26Z observation has Wolf `a212a5c69a22c44e8096af0de54edef6a13c5b637242463dc526bf9f440ebfc1`, StartedAt `2026-12-01T05:23:47.937533145Z`, unchanged official image2baad5c3/revision2438. Effective f580/original43/catalogue and override-aware pipeline checks, four APIs, Pulse queries and recreated manager HTTP307 pass. One old Steam lobby is explicitly stopped by Wolf shutdown; old Wolf-UI exits137. Automatic recreation adds one anonymous runtime volume; every old volume/image remains. No additional restart, Compose/unit/audio/Nix mutation or cleanup command is issued by the worker. Coordinator accepts established supervisor cause and automatic recovery as sufficient to offer the healthy beta for actual client testing, without an infrastructure fix.

Private raw methods, exact diff classifications and limits retain the initial API curl7 before logged startup, broad-event truncation and complete narrowed lifetime events. Selected homes/recovery metadata compare equal within the stated scope; this is not recursive content preservation or physical audio/video/input acceptance. Ticket10 remains blocked for actual f580 Moonlight44 acceptance before final43. Do not reuse direct Docker restart as a promise of Wolf-only lifetime interruption on this live supervision contract.
