# Research: local Wolf testing

Privacy note: unrelated service names are redacted. The host configuration repository is outside this project and is not a dependency for reading this record.

## Question

Can the obsolete local Wolf instance be replaced with the upstream image actually running on the production host, then exercise real software-rendered app mechanics locally without touching production state or resuming ticket05 acceptance?

## Context

This is the separately authorized local-first experiment in the [v44 workspace](../spec.md), not native Batocera or NVIDIA qualification. [Existing upstream-image research](upstream-wolf-image.md) explains the image and migration. [README isolation](../../../../../README.md#isolation) and [application constraints](../../../../current/app.md) remain in force.

## Method

On 2026-11-27, inspected local Docker, hardware, capacity, Nix service ownership and configuration. Used read-only SSH to inspect the running remote Wolf container and its image. Backed up local state privately, stopped only local Wolf and its obsolete Pulse helper, selected the cached matching image, and exercised startup, API, Pulse, software encoding, EGL and an API-created disposable Wayland app. No remote mutation, application build, full suite, publication, Git operation or NixOS activation ran.

## Evidence

### Selected runtime and hardware

The remote container actually requested:

```text
ghcr.io/games-on-whales/wolf@sha256:633a67fcda0d4ac7ce37621813c82842fd554fe3a41619c3e6d6a34d6b99cde3
```

Its Docker image ID was `sha256:2baad5c315a7014abde52a4f0fbac18192254f4ee35df5d3156052131f63a9a5`, upstream revision `2438f657400a304fd4d3ac485399d568a99d9975`, created 2026-11-19, image version `feat-vulkan-encode`. This exact 3.25 GB image was already cached locally. No image or driver payload was pulled.

Remote source/configuration observations were `/etc/wolf` bound to `/etc/wolf`, `WOLF_CFG_FILE=/etc/wolf/cfg/config.toml`, shared `/tmp/sockets`, `/var/run/wolf`, Docker socket, `/dev` and `/run/udev`; a named NVIDIA 570.195.03 driver volume was mounted at `/usr/nvidia`, plus an anonymous `/run/user/wolf` volume. Remote rendering used `/dev/dri/renderD128`. None of those remote configuration files, paired-client secrets, media mounts or userdata were copied.

Locally, `lspci -nn` showed QEMU emulated VGA `1234:1111`, with no `/dev/dri/renderD128` or other render node. `/dev/uinput` and `/dev/uhid` existed. Available root/Docker space was approximately 92 GiB before the private state backup and 91 GiB afterward. This is enough for this cached-image experiment, not admission for a new Batocera build.

### Changes and persistence

- `/etc/wolf/docker-compose.yml` selects the immutable upstream image above through a generated Nix Compose file. Project `wolf`, service `wolf`, container `wolf-wolf-1`, host networking, restart policy and original device/mount permissions were retained.
- Software settings are `WOLF_RENDER_NODE=software`, `WOLF_USE_ZERO_COPY=FALSE`, `LIBGL_ALWAYS_SOFTWARE=true` and `GALLIUM_DRIVER=llvmpipe`. `software` is a selector, not a fabricated device node. Added `WOLF_SOCKET_PATH=/var/run/wolf/wolf.sock` and the matching host directory bind so the local API is accessible without entering the container.
- `wolf.service` still uses its existing Nix-owned `docker-compose -f /etc/wolf/docker-compose.yml up` / `down` commands. The service itself was not replaced. The active Compose store path has a normal GC root at `/nix/var/nix/gcroots/local-wolf-compose`, preventing garbage collection before a later system activation.
- The user identified the authoritative external host-configuration module. `/etc/nixos/extra_services/gow_wolf.nix` is only a deployed copy; the original ownership claim inferred from that path was wrong. The owning module already pinned the selected image and was updated with the software environment and API socket bind described above.
- Building only that module's Compose output with `nix-build --no-out-link` and comparing it with active `/etc/wolf/docker-compose.yml` returned byte equality and `cmp` exit0. This is not a full system build or activation. No restart or activation followed the source correction.
- Old `WolfPulseAudio` container `e83c6a697029` is stopped and retained for rollback. The new image provides embedded PulseAudio instead. Old stable image `bd149837dec2` remains cached.

Rollback material remains in a private root-owned directory, mode0700, with backup files mode0600. It retains the original configuration, pairing keys/certificate, local app state and original Compose symlink with ACLs/xattrs, plus the old resolved Compose and previous deployed `/etc/nixos` module copy. That deployed copy is not a backup of the authoritative repository module. These are operational rollback copies, not public proof artifacts or a new execution/provenance scheme.

### Actual outcomes

| Exercise                      | Observed result                                                                                                                                                                                                                                                                                |
| ----------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Replacement startup           | Container `e36c718fbde9` running, zero Docker restarts, `wolf.service` active; GStreamer 1.28.4, embedded Pulse router ready, HTTP/HTTPS/RTSP/control listeners started.                                                                                                                       |
| Local configuration migration | Version 5 to 8. In-memory parsed comparison found the original paired-client object, hostname, UUID and all ten legacy app objects unchanged. Original apps appear under `user`; the new defaults also supply their Moonlight profile. No remote catalogue was imported.                       |
| Encoder discovery             | H.264 `x264`, H.265 `x265`, AV1 `aom` selected. Only H.264 encoding was exercised; discovery is not HEVC/AV1 stream acceptance. Vulkan zero-copy was explicitly disabled.                                                                                                                      |
| Finite H.264 pipeline         | Thirty 640x360 ball frames through `videoconvert ! x264enc ! h264parse ! fakesink`, exit 0 and EOS. No decoder/client acceptance claimed.                                                                                                                                                      |
| Finite software EGL           | Three `gltestsrc` frames through `gldownload ! fakesink`, exit 0 and EOS.                                                                                                                                                                                                                      |
| Actual compositor             | `waylanddisplaysrc render-node=software` delivered three 320x240 raw frames, exit 0 and EOS despite missing DRM hardware.                                                                                                                                                                      |
| Disposable app                | `POST /api/v1/lobbies/create` returned HTTP 200. Wolf's compositor announced `wayland-1`; its process runner sent 120 live ball frames through `waylandsink`. The app pipeline reached EOS, and Wolf automatically stopped the lobby. No catalogue registration or persistent app was created. |
| Final health                  | `/api/v1/sessions`, `/lobbies`, `/profiles`, `/apps` all returned HTTP 200; sessions/lobbies empty. Embedded Pulse `pactl` succeeded with one idle sink and monitor source after cleanup.                                                                                                      |
| Protected resources           | `unrelated-service` remained container `8a97271b5091`, exited 255 as before; `batocera-hotkey-test-retained` remained `47003f39890d`, exited 1 as before. Neither was stopped, started, removed or reconfigured. No unrelated resource cleanup ran.                                            |

The finite startup, encode, software-EGL, compositor, API and Pulse observations are summarized above, including warnings below. The empty owned smoke-state directory and temporary configuration editing files were removed.

## Findings

Local software compositor and app mechanics work with the same upstream Wolf image as remote. The missing render node is not a blocker for the exercised raw software path. Local work can therefore test session startup, Wayland/application lifecycle, software EGL, API and basic encoding before returning to NVIDIA-specific validation.

This does not establish Moonlight video, heard audio, controller forwarding, Batocera startup, gameplay, native ticket05 behavior, NVIDIA driver injection, CUDA/NVENC, zero-copy or performance parity. No Moonlight client connected. The smoke app ran as a Wolf process runner rather than a Batocera Docker runner, so app-container injection remains unexercised here.

### Exact local launch and test procedure

The installed service already selects the new image. For a future authorized local restart, first check sessions/lobbies and stop only owned local work, then use `sudo systemctl restart wolf.service`. Do not operate on the remote host for these checks.

```sh
sudo curl --fail --silent --show-error \
  --unix-socket /var/run/wolf/wolf.sock \
  http://localhost/api/v1/sessions
sudo curl --fail --silent --show-error \
  --unix-socket /var/run/wolf/wolf.sock \
  http://localhost/api/v1/lobbies

sudo docker exec wolf-wolf-1 timeout 15 gst-launch-1.0 -e \
  videotestsrc num-buffers=30 pattern=ball \
  ! video/x-raw,width=640,height=360,framerate=30/1 \
  ! videoconvert ! x264enc tune=zerolatency speed-preset=ultrafast \
  ! h264parse ! fakesink sync=false

sudo docker exec wolf-wolf-1 timeout 15 gst-launch-1.0 -e \
  gltestsrc num-buffers=3 \
  ! 'video/x-raw(memory:GLMemory),width=320,height=240' \
  ! gldownload ! fakesink sync=false

sudo docker exec wolf-wolf-1 timeout 15 gst-launch-1.0 -e \
  waylanddisplaysrc render-node=software num-buffers=3 \
  ! video/x-raw,width=320,height=240,framerate=30/1 \
  ! fakesink sync=false

sudo docker exec wolf-wolf-1 \
  pactl -s unix:/tmp/sockets/pulse-socket info

# The finite compositor/encoding controls above need no saved payload.
sudo docker logs --since 30s wolf-wolf-1
```

For a separate authorized app trial, construct a fresh lobby request using the public process-runner contract linked below. Select profile `user`, a unique owned test-state directory, raw 640x360/30 software output and a finite `gst-launch-1.0` process feeding live ball frames to `waylandsink`. Mount no library or userdata. Wait for EOS and automatic lobby removal. If interrupted, stop only the returned owned lobby ID through `/api/v1/lobbies/stop`, then independently confirm absence before removing only its empty owned directory. Do not reuse a historical lobby ID or stop unrelated lobbies.

For operational rollback, interrupt only authorized local Wolf work and stop `wolf.service`. Restore the deployed `/etc/nixos/extra_services/gow_wolf.nix` copy from its protected backup, then restore the original configuration and app-state archive beneath `/etc` with ACLs/xattrs preserved. Locate and verify the intended private backup before restoration; a historical pathname is not a recovery guarantee. Restoring the config as well as the old image selection matters because stable does not reverse the v8 migration. Start the retained `WolfPulseAudio` container and then `wolf.service`. A persistent declarative rollback also needs a deliberate corresponding change in the authoritative repository module; do not overwrite that source with the deployed-copy backup. The full archive restores local app state to backup time, so do not use it after new experiments without deciding which later local state to retain. The new Compose GC root can be removed only after it is no longer selected. Rollback itself was not exercised.

## Dead ends / failures

- The obsolete Ubuntu stable container lacked `curl`; its installed Python stdlib was used for the initial local API count. Its old API had no `/lobbies` endpoint, returning 404. These were old-runtime limitations, not new-image failures.
- A trial H.264 encode/decode pipeline failed immediately because `avdec_h264` is absent. The [selected upstream recipe](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/docker/gstreamer.Dockerfile) explicitly builds with `-Dlibav=disabled`. The corrected encode-only pipeline passed. Do not install a decoder merely to hide this limitation.
- Bare `pactl info` selected the wrong default endpoint and failed. The actual embedded endpoint is `unix:/tmp/sockets/pulse-socket`; that explicit probe passed.
- The software paths log missing CUDA/DRM, an EGL warning, absent dmabuf/udmabuf support and a producer buffering warning. The actual finite pipelines and app still reached EOS. These warnings do not establish hardware support and were not suppressed.
- An explicit stop attempted after the finite app had already auto-cleaned returned HTTP 500, `Invalid lobby ID`. A preceding API read had already shown zero lobbies. Do not repeat a stop for an absent lobby.

## Reusable artifacts

Upstream [producer code](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/streaming/streaming.cpp) defines the render-node/raw-caps producer. The [process runner](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/runners/process.cpp) supplies session environment. Recreate requests against that public contract rather than depending on a saved local payload. Source alone is not runtime acceptance.

## Decision impact

Keep local-first experiments on this installed software path. Use ordinary owned disposable state and the smallest relevant live scenario, not full source verification or another provenance wrapper before each experiment. Return to the remote NVIDIA host only for behavior requiring its actual hardware or production integration, with separate authorization. At the original local-research cutoff, ticket05 remained paused and received no acceptance from this work. Its later authorized resumption is recorded below.

## Follow-up questions

The next local Batocera experiment must establish ordinary Docker-runner injection and Batocera-specific startup separately. Moonlight/client behavior and NVIDIA-specific paths remain untested. They are limits of this experiment, not reasons to discard the working local compositor.

## Ticket05 resumption, 2026-11-27

The authorized receiver experiment used cached image `05f26c6af6f5` as a stock carrier. Current `src/batocera_gow` and runtime launchers were mounted read-only at their installed paths. This does not qualify a packaged cutover image.

The first actual Docker-runner request failed before Batocera startup. Docker could not attach its veth to `docker0`, reporting `Device does not exist`. Wolf removed the owned container and lobby. The empty owned home was removed. Request, Wolf log and outcome.

A fresh request changed only the experiment's network mode from `bridge` to `none`. The real Docker runner then injected the app home, session sockets and environment, and current startup initialized isolated stock userdata. It stopped with `NVIDIA device or injected /usr/nvidia/lib GLX/EGL payload is missing`, before the receiver gate or input scenarios. The captured container configuration retains actual mounts and injected values. Request, container configuration and original stderr.

This refusal is explained by current [`prepare_native_environment`](../../../../../src/batocera_gow/runtime/labwc_session.py), which calls `nvidia_environments` and requires a matched primary/render GPU pair. [`nvidia_environments`](../../../../../src/batocera_gow/runtime/session_environment.py) requires actual `/dev/nvidiactl` and injected GLX/EGL libraries. Wolf's software compositor does not supply those Batocera prerequisites. No hardware guard, stock file or production source was changed. The generated139MiB isolated home was removed after container absence; retained logs remain local.

The next discriminator is the authorized NVIDIA target, using its resident stock-equivalent44-v3 image `275bf8ce9790` with the entire current project package and launchers mounted read-only. Its original image remains historical; any result is mounted-source mechanics, not packaged qualification. The experiment uses isolated state, an inspected root-controlled input gate, the original three-second second-command assertion and bounded log capture before cleanup. It does not modify services, catalogue, production userdata or unrelated lobbies.

### Settled remote mechanics, 2026-11-28

The local refusal was not bypassed. Fresh isolated remote runs on the actual NVIDIA target pass all five receiver scenarios/eight ordered SDL diagnostics and both complete MrBoom backends with current package/launchers/adapters mounted read-only. The historical resident275 carrier remains distinct from normal packaged cutover qualification. [Causal findings and exact runtime evidence](stock-game-input.md#settled-current-source-smokes-2026-11-28-0057-utc).

Both MrBoom runs now finish with normal container0, launcher0, no forced emulator teardown, real Quick Menu twice and visible original title return. Exact owned primary supervision resolves LabWC's normal input-close-before-compositor-exit ordering without accepting a live primary missing input. The actual SDL X11 route renders through `gl_sdl`; its generic `RetroArch` title is retained, not misreported as game identity. Modifier-first real input observes the selected RetroArch hotkey frame policy; no stock shortcut API, reset, stock patch or timeout increase supplies acceptance.

Independent Wayland and X11 before/after records preserve complete containers, all images/volumes, protected configuration bytes and unrelated sessions/lobbies, normalizing only unordered Mounts. Owned containers/lobbies/homes/source mounts are removed. The same Wolf remains running; its actual embedded Pulse socket and sink/source queries pass with4sinks/4sources unchanged. This is service health, not heard audio, physical Moonlight input or streamed video acceptance. Shared integration and a freshly admitted current-source normal build/installed/transfer/native qualification remain pending.

Final primary-edge handling also passes fresh Wayland and X11 outer0/app-pass smokes,26.202/26.190seconds. Both retain real title/menu/menu/title captures, unforced stock exit/hook and complete protected-resource/Pulse4/4 equality with exact owned cleanup. The [final causal findings](stock-game-input.md#final-primary-edge-and-shared-handoff-2026-11-28-0110-utc) retain failed experiments and distinguish optional log-parser rejection from independently proved process exit. Shared integration and normal packaged cutover qualification are still pending; no physical client or audible-output claim is added.
