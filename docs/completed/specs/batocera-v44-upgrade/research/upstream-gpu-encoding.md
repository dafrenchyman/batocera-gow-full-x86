# Research: Official upstream GPU encoding on RTX 3090

## Question

Can the exact deployed official PR567 Wolf image encode real H.264 and HEVC frames with the loaded NVIDIA 570.195.03 driver and its matching payload? Why does the user's Moonlight connection fail after deployment, and does that failure require a new NVIDIA driver image?

## Context

This record belongs to the [v44 upgrade exploration](../explore.md). [Official image research](upstream-wolf-image.md) identifies the selected upstream image, config-v8 migration and compositor fix. The user reports that Moonlight fails after the operator's deployment. That report is accepted, not rerun as a confirmation exercise. This investigation changes no Wolf configuration, service selection, production container, app registration, Batocera payload or userdata.

## Method

On 2026-11-22, inspect the running Wolf's selected-encoder and failed-client logs, process library mappings, filtered GPU settings and config hash without printing private configuration. Read commit-pinned official recipes, defaults, encoder selection and GPU probe source. Measure Vulkan devices/extensions through the actual container's Vulkan loader using Python ctypes.

Run finite synthetic-frame pipelines in an independently owned, non-Wolf container using the exact deployed image and matching NVIDIA volume. Use no host network, ports, Docker socket, production configuration/home mounts, input devices or second Wolf daemon. Decode the saved encoded streams through actual NVIDIA decoder elements, retain encoded streams and frame evidence, then remove only the two owned probe containers. These are requested runtime experiments, not maintained test/build/lint runs.

## Evidence

### Exact runtime identity and payload provenance

Initial discovery and loaded-library evidence identify:

- Official linux/amd64 image `ghcr.io/games-on-whales/wolf@sha256:633a67fcda0d4ac7ce37621813c82842fd554fe3a41619c3e6d6a34d6b99cde3`.
- Image configuration ID `sha256:2baad5c315a7014abde52a4f0fbac18192254f4ee35df5d3156052131f63a9a5`, source `2438f657400a304fd4d3ac485399d568a99d9975`.
- Loaded kernel module NVIDIA `570.195.03`; mounted payload `nvidia-driver-vol-570.195.03-9c486cf9f7e2-v1` at `/usr/nvidia`.
- Actual Wolf mappings include `/usr/nvidia/lib/libGLX_nvidia.so.570.195.03`, `libcuda.so.570.195.03`, and matching NVIDIA EGL/core libraries. This is stronger evidence than the volume name alone.
- GStreamer 1.28.4, with `/usr/local/lib64/gstreamer-1.0/libgstvulkan.so` and the corresponding `libgstvulkan-1.0.so.0.2804.0`. The owned probe loads `/usr/local/lib64/gstreamer-1.0/libgstnvcodec.so`, version 1.28.4.

The Vulkan/driver inventory hashes the actual payload's `libGLX_nvidia`, `libcuda`, `libnvidia-encode` and `libnvcuvid` files. The NVIDIA ICD advertises API `1.4.303`, and the actual physical-device query independently returns that same API for `NVIDIA GeForce RTX 3090`, PCI IDs `10de:2204`. The render and card device nodes resolve to the same GPU. Device and container inspection records exact device majors/minors and isolation.

There is no observed loaded-driver/payload version mismatch. Repackaging the same 570.195.03 userspace cannot raise its advertised Vulkan API version.

### Actual failure is a Vulkan API-version gate

At startup Wolf selects `h264 = vulkan` and `h265 = vulkan`. AV1 initially selects software `aom`, then is disabled because it cannot consume the H.264-selected shared Vulkan-image producer. These are observed logs, not a deduction from config ordering.

The actual failed-client record and filtered encoder failure capture show, at 19:47:54 and 19:48:11:

```text
vulkanencoder ... Driver version [1.4.303] doesn't support required video extensions
vulkanh265enc ... Failed to retrieve vulkan encoder
videoencoder ... Failed to open encoder
[GSTREAMER] Pipeline error: Failed to retrieve vulkan encoder
```

The message's `1.4.303` is the Vulkan API version, not NVIDIA's driver release number. In [GStreamer 1.28.4 `gst_vulkan_encoder_create_from_queue`, lines 1338-1346][gst-gate], the first relevant rejection is:

```c
if (!gst_vulkan_physical_device_check_api_version (device, 1, 4, 306)) {
  /* logs the observed message and returns NULL */
}
```

That check precedes codec-specific extension and queue checks. Thus the immediate failure is `1.4.303 < 1.4.306`, not evidence that the RTX 3090 lacks HEVC encoding. The actual NVIDIA device exposes `VK_KHR_video_encode_h264`, `VK_KHR_video_encode_h265`, `VK_KHR_video_encode_queue`, `VK_KHR_video_queue` and `VK_KHR_video_maintenance1`. It does not expose `VK_KHR_video_encode_av1`.

[Wolf's selected-GPU probe][probe] matches PCI IDs and tests the codec extension. It does not perform that GStreamer encoder-open API-version check. This explains why discovery accepts Vulkan while the real client pipeline later fails. The [official recipe][gst-recipe] builds 1.28.4 with the pinned compositor's [ordered patch chain][patches]. Its build-time Vulkan-header overlay does not upgrade runtime NVIDIA capabilities. The live error establishes that the deployed binary retains the rejecting gate.

No new client connection or duplicate Vulkan pipeline was needed to establish this failure. The existing failure is retained intact.

### Finite nvcodec encode and actual decode pass

The successful owned probe container, `v44-upstream-encoder-20261122-eq02`, starts at 19:50:42 UTC. It uses the exact official image, the matching NVIDIA volume mounted read-only, `/dev/dri/card1`, `/dev/dri/renderD128`, and the NVIDIA GPU/control/UVM nodes. It drops all capabilities, has `no-new-privileges`, private network `none`, no published ports and only disposable tmpfs state. It starts a finite `sleep`, not Wolf. It runs only the official NVIDIA initialization script through Bash before the experiments.

Exact commands, negotiation, errors and exits record this actual path for each codec:

```text
videotestsrc num-buffers=90 pattern=ball
  -> RGBA 1280x720, nominal framerate=60/1
  -> cudaupload -> cudaconvertscale add-borders=true
  -> CUDAMemory NV12 1280x720
  -> nvh264enc or nvh265enc -> codec parser -> main-profile byte stream -> file
```

Encoder properties copy the corresponding [config-v8 nvcodec defaults][v8], substituting experimental bitrate `10000` kbit/s and VBV `166` kbit. H.264 uses `preset=low-latency-hq`, `zerolatency=true`, `gop-size=0`, `rc-mode=cbr-ld-hq`, `aud=false`. HEVC uses `gop-size=-1`, `aud=false`, `rc-mode=cbr`, `zerolatency=true`, `preset=p1`, `tune=ultra-low-latency`, `multi-pass=two-pass-quarter`.

Each saved elementary stream then passes through `h264parse ! nvh264dec` or `h265parse ! nvh265dec`, `cudadownload`, `videoconvert`, I420 caps and a raw filesink. Decoder-negotiated dimensions are 1280x720. Both encode and decode processes exit 0 and reach EOS. Frame evidence records:

| Codec | Encoded bytes | Decoded dimensions | Decoded frames |   Raw bytes | Distinct decoded frame hashes |
| ----- | ------------: | ------------------ | -------------: | ----------: | ----------------------------: |
| H.264 |        73,932 | 1280x720 I420      |             90 | 124,416,000 |                            90 |
| HEVC  |        38,018 | 1280x720 I420      |             90 | 124,416,000 |                            90 |

For both, frame size is 1,382,400 bytes and the decoded-byte division has zero remainder. Both elementary streams were decoded and counted; their byte fingerprints are not needed to interpret the result.

This proves real GPU encoding and decoding with changing synthetic frames. It does not prove a 60-fps realtime cadence. The source is finite and not live; nominal `60/1` is input metadata. It does not exercise the compositor's CUDA export, interpipe context transfer, Moonlight packetization/networking or client decode/display.

### Supported selection without disabling CUDA zero-copy

The current v8 defaults put Vulkan ahead of nvcodec for both codecs. [The loader][loader] selects the first accepted entry and derives shared producer memory from the selected H.264 encoder. With nvcodec selected and `WOLF_USE_ZERO_COPY=TRUE`, it chooses `video/x-raw(memory:CUDAMemory)` and nvcodec's CUDA conversion path. [The producer][producer] sets `vulkan=true` only for Vulkan-image caps.

A narrow configuration proposal is to move the already-existing nvcodec object to the first position in **both** `gstreamer.video.h264_encoders` and `gstreamer.video.hevc_encoders`, retaining the same objects/properties and `WOLF_USE_ZERO_COPY=TRUE`. This changes encoder selection rather than the official image or compositor. It avoids the rejecting Vulkan encoder while retaining CUDA zero-copy for inherited app defaults. Existing per-app video overrides still need consideration. Moving only HEVC would conflict with the H.264-derived Vulkan producer contract and is not the proposal.

This worker does not apply that operational change. `WOLF_USE_ZERO_COPY=FALSE` is not a suitable equivalent because it also disables producer CUDA zero-copy. A new driver/payload is not required for the demonstrated nvcodec encode/decode path. If Vulkan encoding remains a requirement, it needs an actually newer matched kernel/userspace stack satisfying the runtime gate and subsequent complete pipeline qualification, not a renamed or rebuilt 570.195.03 volume.

### Cleanup and preservation

Independent cleanup/preservation evidence, captured at 19:52:51 UTC, confirms both owned containers absent after guarded removal by ownership label. No temporary image, network, named volume or host experiment directory was created. Disposable raw frames disappear with the owned tmpfs. The existing official image and driver volume remain.

At that worker cleanup boundary, Wolf retains container `4e93b7bcd805389c9187ea373b7dc689ee3fbba818f372a62cf6fa6cc10b8837`, the exact image, original start time and restart count 0. Sessions/lobbies Unix API probes return JSON successfully; PulseAudio still reports one sink and one source. Config v8 remains unchanged, with five profiles and twenty apps. This worker never mutates that file. Any subsequent parent-owned encoder-order change and restart are separate operational evidence.

## Findings

The actual default Vulkan HEVC client pipeline is incompatible with the deployed NVIDIA stack at GStreamer's minimum Vulkan API gate. The matching driver payload is present, and the codec extensions themselves exist. A same-version driver-image rebuild is not the demonstrated remedy.

The same exact official Wolf image and NVIDIA payload successfully encode and decode real H.264 and HEVC frames through nvcodec/CUDA. Prefer the narrowly scoped supported encoder-order correction over replacing the driver merely to address this failure. A worker-side GPU CLI result is not Moonlight acceptance.

RTX 3090 has no AV1 hardware encoder. Its AV1 decode extension does not change that limit. The actual default Vulkan producer also disables the software AV1 alternative.

## Dead Ends / Failures

- First owned container `v44-upstream-encoder-20261122-eq01`, started at 19:50:14 UTC, exits 126 because the NVIDIA init script is not executable directly. Failure capture preserves the refusal. The successful second container explicitly invokes `bash /etc/cont-init.d/30-nvidia.sh`; it does not modify the script or production image.
- The image warns that its baked-in `libnvrtc.so` lacks `nvrtcGetCUBINSize`. That warning is retained, but the actual CUDA conversion and both encode/decode paths succeed. It is not the causal Vulkan API-version failure.
- Plugin registration and Wolf's codec-extension probe are not complete encoder-open or streaming checks. Their success did not prevent the real client failure.

## Reusable Artifacts

The finite encode/decode pipelines, codec outcomes, frame counts and cleanup boundary above define the reusable experiment. Elementary streams and raw frames are disposable outputs, not prerequisites for the finding. No maintained implementation, driver image, stock patch or permanent runtime helper was introduced.

## Decision Impact

The official upstream compositor correction can remain selected while encoder choice avoids the observed Vulkan gate. Production selection/restart belongs to the parent/operator, not this probe. After any authorized correction, obtain actual selected nvcodec logs and validate the real client path separately. Native stock-v44 frontend/input acceptance remains owned by [the native trial](upstream-native-labwc.md).

## Follow-Up Questions

No driver-image prerequisite remains for the demonstrated nvcodec smoke. Still unqualified are actual compositor/interpipe CUDA transport under the corrected selection, end-to-end Moonlight video/client acceptance, realtime cadence and sustained behavior. This finite experiment does not answer those questions or authorize a driver update.

[gst-gate]: https://github.com/GStreamer/gstreamer/blob/1.28.4/subprojects/gst-plugins-bad/gst-libs/gst/vulkan/gstvkencoder-private.c#L1338-L1346
[gst-recipe]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/docker/gstreamer.Dockerfile
[patches]: https://github.com/games-on-whales/gst-wayland-display/blob/1c274e9b09d20487e2ba20c66d0bf1f1b75f9992/patches/series
[probe]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/vulkan-probe/vulkan-probe.cpp
[v8]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/state/default/config.v8.toml
[loader]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/state/configTOML.cpp#L313-L481
[producer]: https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/streaming/streaming.cpp
