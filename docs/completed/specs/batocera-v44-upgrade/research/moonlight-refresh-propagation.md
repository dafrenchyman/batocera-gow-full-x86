# Research: Moonlight refresh propagation into nested stock LabWC

## Question

Does stable Wolf preserve the requested stream rate while stock LabWC's nested Wayland backend publishes an unspecified refresh? Can project-owned configuration or a protocol middleman supply the rate to unchanged Batocera consumers?

A conclusive answer must identify the values and units at each boundary. A successful resolution query is not proof of encoder throughput, frame pacing, or Moonlight presentation. This record proposes verification, not an implementation or deployment.

## Context

Owner: [v44 exploration](../explore.md). Prior evidence: [patched native LabWC trial](patched-native-labwc.md), including its failed attempts 03 and 06, plus [packaged component inventory](packaged-display.md).

The current requirement excludes Batocera file patches and upstream submissions. Preserve the official input-image payload and metadata unchanged. Project-owned startup, configuration and middleman layers may be additive inputs to the image transformation.

Source scope:

- Stable Wolf `db709cfd3f0f49dfd7d00495940119309692b535`.
- Its compositor plugin `016b4fc66d62b6a34c37169ecf6d511eef140d7c`.
- wlroots release `0.20.2`, matching the actual packaged version.
- LabWC release `0.20.2`, resolved through its source tree to `97f28877a343e062f3178d201f0248cd9c2610cf`. Matching the upstream version does not prove the exact Batocera build revision or absence of downstream changes.
- Moonlight Qt source `2dc63d1f138557d15b21c051645280a58702da9d`, resolved from its public tree during this investigation. This describes a client implementation, not the identity of the operator's installed client.

The temporary duplicate-DRM-corrected candidate `sha256:2c4554f473f6ffc8f358715f1b90bc3844421a737adeaa4c4be4515344fb3c32` was used only in the prior trial. Published stable was restored, and the remote research images were removed. This research does not authorize reloading them or permanently selecting a candidate.

## Method

Read existing local trial records and captured output as data. Traced the pinned first-party sources from launch and RTSP negotiation through Wolf producer and runner startup, the plugin's negotiated video information, and wlroots/LabWC output creation and output-management publication. Consulted the versioned Wayland and presentation-time protocols for units and semantics.

The initial investigation used local reads and public primary-source HTTP requests. The parent subsequently inspected a live runner environment read-only, then the separately owned [normal-GPU native trial](normal-gpu-native.md) captured runner and inner-output metadata during its authorized temporary Wolf selections. No refresh-changing operation or metadata bridge was exercised.

## Evidence

### What the prior trial actually established

The saved lobby request contains:

```json
{
  "width": 1280,
  "height": 720,
  "refresh_rate": 60,
  "wayland_render_node": "/dev/dri/renderD128",
  "runner_render_node": "/dev/dri/renderD128",
  "video_producer_buffer_caps": "video/x-raw"
}
```

This was an explicitly constructed research lobby. It is not a captured Moonlight launch request or RTSP negotiation.

The actual inner wayland-info capture, lines 844–853, reports:

```text
interface: 'wl_output', version: 4, name: 57
    name: WL-1
    description: Wayland output 1
    ...
    mode:
        width: 1280 px, height: 720 px, refresh: 0.000 Hz,
        flags: current
```

Thus zero refresh is directly observed in the inner core output protocol. It is not merely inferred from the absence of a `wlr-randr` suffix. The captured wlr-randr output contains `1280x720 px (current)` without Hz. Attempt 03 observed the same text.

The full attempt 06 result stores the lobby process snapshot and the manually created trial container configuration. The lobby snapshot records `GAMESCOPE_WIDTH` and `GAMESCOPE_HEIGHT`, but does not record `GAMESCOPE_REFRESH`. Do not turn that omission into a claim that Wolf failed to export it. The trial container's recorded environment has no `GAMESCOPE_*` entries. The trial coordinator, lines 42–70, explicitly transfers width and height into trial arguments, not refresh. This diagnostic path did not exercise a normal Wolf Docker runner's refresh environment end to end.

The captured unchanged stock resolution helper, `_get_current_mode_string`, lines 149–180, requires a resolution and a decimal Hz suffix before emitting any result. Its `WLR_RANDR` variable is assigned the command name `wlr-randr` at startup. The existing isolated fixture result establishes failure with the real captured output and success with a separately labelled synthetic refresh-bearing control. That control was not a real 60 Hz output measurement or a live mode change.

### The source path preserves nominal rate through Wolf

| Boundary                             | Concrete source symbols and behavior                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | Units and limits                                                                                                                                                                                                                                                                |
| ------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Moonlight launch request             | [`NvHTTP::startApp`](https://github.com/moonlight-stream/moonlight-qt/blob/2dc63d1f138557d15b21c051645280a58702da9d/app/backend/nvhttp.cpp#L202-L251) builds `mode=<width>x<height>x<streamConfig->fps>`. It has a separate GFE-specific greater-than-60 workaround.                                                                                                                                                                                                                                  | Requested stream FPS, not measured display refresh. Do not assume every client uses the Qt implementation or GFE branch.                                                                                                                                                        |
| Wolf HTTPS launch                    | [`create_run_session`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/rest/endpoints.hpp#L378-L402) splits `mode`, uses `std::stoi`, and creates `moonlight::DisplayMode`. [`create_stream_session`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/state/sessions.hpp#L77-L132) stores that display mode.                                                                    | Integer Hz-equivalent FPS. [`DisplayMode::refreshRate`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-protocol/moonlight/data-structures.hpp#L9-L15) is `int`. No exact rational or decimal-refresh contract exists here. |
| Ordinary session producer and runner | [`setup_moonlight_handlers`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/sessions/moonlight.cpp#L91-L117) passes the launch display mode to `start_video_producer`. The `StartRunner` handler copies the same value into `VideoSettings::refresh_rate`.                                                                                                                                                                                | Both originate in the launch session, not the later encoder's actual performance.                                                                                                                                                                                               |
| Lobby producer and runner            | [`setup_lobbies_handlers`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/sessions/lobbies.cpp#L82-L153) passes the lobby's `video_settings.refresh_rate` to its producer and passes the same settings to `start_runner`. [`VideoSettings`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/events/events.hpp#L142-L163) also uses `int`.                                      | The lobby's rate is explicit configuration. Joining a lobby does not make that rate the joining client's selected FPS.                                                                                                                                                          |
| GStreamer capture/producer caps      | [`start_video_producer`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/streaming/streaming.cpp#L100-L117) constructs `waylanddisplaysrc ... ! <buffer_format>, width=..., height=..., framerate=<refreshRate>/1 ! interpipesink ...`.                                                                                                                                                                                                    | GStreamer fractional FPS, numerator/denominator. Stable Wolf constructs an integer numerator and denominator 1. `60` becomes `60/1`, not `60000/1`.                                                                                                                             |
| Runner environment                   | [`start_runner`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/sessions/common.cpp#L35-L39) sets `GAMESCOPE_WIDTH`, `GAMESCOPE_HEIGHT`, and `GAMESCOPE_REFRESH=std::to_string(refresh_rate)`. [`RunDocker::run`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/runners/docker.cpp#L34-L48) appends these generated environment entries to the configured container entries. | Textual integer FPS/Hz, `60`, not mHz. This is an available additive integration input; its name does not make LabWC consume it. Avoid duplicate configured environment keys and inspect the final child environment.                                                           |
| RTSP encoding request                | [`rtsp::commands::announce`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/rtsp/commands.hpp#L174-L251) separately reads integer `x-nv-video[0].maxFPS` into `VideoSession::display_mode`. [`start_streaming_video`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/streaming/streaming.cpp#L383-L408) substitutes this value as `{fps}` in the selected encoder pipeline.   | Encoder-side requested FPS. It need not equal a pre-existing lobby producer's rate. Pipeline configuration is not measured encoded or delivered FPS.                                                                                                                            |

Two distinctions matter here:

1. [`JoinLobbyEvent` handling](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/sessions/lobbies.cpp#L193-L273) switches a session to the lobby's producer. The streaming [`SwitchStreamProducerEvents` handler](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/streaming/streaming.cpp#L472-L493) changes the `interpipesrc` `listen-to` target. Neither block retunes the lobby rate to each joining client's request. A multi-user lobby cannot treat every client's FPS as one identical output rate.
2. [`resume`](https://github.com/games-on-whales/wolf/blob/db709cfd3f0f49dfd7d00495940119309692b535/src/moonlight-server/rest/endpoints.hpp#L442-L469) creates updated session request data but carries over the old display handle and devices. It does not fire the fresh `StreamSession` event that creates the original producer and runner. [INFERENCE] The original producer rate and runner environment can outlive a new resume request. A future bridge must not equate the latest request with a proven producer change.

### The plugin advertises a nonzero parent mode and paces separately

In the plugin's [`BaseSrcImpl::set_caps`](https://github.com/games-on-whales/gst-wayland-display/blob/016b4fc66d62b6a34c37169ecf6d511eef140d7c/gst-plugin-wayland-display/src/waylandsrc/imp.rs#L718-L765), GStreamer caps become `GstVideoInfo` and a `Command::VideoInfo` message.

[`apply_video_info`](https://github.com/games-on-whales/gst-wayland-display/blob/016b4fc66d62b6a34c37169ecf6d511eef140d7c/wayland-display-core/src/comp/mod.rs#L318-L378) reads `VideoInfo::fps()`, creates the single Smithay `HEADLESS-1` output and sets its current and preferred `OutputMode`. The refresh assignment is equivalent to:

```text
parent_mode_refresh_mHz = round(1000 * fps_numerator / fps_denominator)
```

The temporary variable named `duration` in this block contains the FPS ratio expressed as a Rust `Duration`. Its name is misleading; this block's arithmetic still produces 60000 mHz for `60/1`. It does not invert 60 into a zero or 16 mHz mode. The same function updates an already-running output when new video information actually reaches it.

The [`Command::Buffer` handler](https://github.com/games-on-whales/gst-wayland-display/blob/016b4fc66d62b6a34c37169ecf6d511eef140d7c/wayland-display-core/src/comp/mod.rs#L488-L615) computes a different quantity for frame pacing:

```text
nominal_frame_period_seconds = fps_denominator / fps_numerator
```

It waits relative to the previous render when necessary, renders, sends frame callbacks and presentation feedback, and records `last_render`. This is a source-level pacing mechanism, not proof that a real session rendered or streamed 60 frames each second. Its presentation feedback derives a nominal period from `1000 / output_mode.refresh_mHz` seconds.

[INFERENCE] With the recorded lobby request and these pinned sources, the parent output should advertise `1280x720` at `60000` mHz while the producer uses `60/1`. A direct parent output query or wire trace was not retained in the prior trial evidence. The existing proxy attributed `wl_drm`, not parent `wl_output.mode`; do not report the parent 60000 value as observed runtime evidence.

### The nested backend deliberately does not propagate the parent mode

The decisive source is wlroots [`backend/wayland/output.c` at 0.20.2](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/0.20.2/backend/wayland/output.c):

- `output_create`, lines 1108–1122, initializes a custom mode with `wlr_output_state_set_custom_mode(&state, 1280, 720, 0)`.
- `xdg_toplevel_handle_configure`, lines 1081–1092, records the configured width and height. It receives no rate argument.
- `xdg_surface_handle_configure`, lines 1040–1074, requests a custom mode with the configured width and height and an explicit refresh of `0`.
- `output_test`, lines 471–477, rejects a custom mode whose refresh is nonzero and logs `Refresh rates are not supported`.
- `surface_frame_callback`, lines 69–86, relays the parent's frame readiness to `wlr_output_send_frame`. Zero mode metadata does not mean zero frame callbacks or a stopped renderer.
- `presentation_feedback_handle_presented`, lines 101–120, relays the parent's presentation `refresh_ns` through `wlr_output_send_present`. That is a presentation-event period, not an assignment to the nested output's mode refresh.

The backend's [`registry_global`](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/0.20.2/backend/wayland/backend.c#L356-426) does not bind parent `wl_output` globals. It binds the compositor, shell, presentation, graphics and input protocols it uses. Therefore changing a parent `wl_output.mode` event alone cannot make this backend copy the rate into its own `WL-1` mode.

LabWC adds an explicit second guard. [`verify_output_config_v1`](https://github.com/labwc/labwc/blob/97f28877a343e062f3178d201f0248cd9c2610cf/src/output.c#L938-L995) rejects a nonzero custom refresh on `wlr_output_is_wl` with `Wayland backend refresh rates unsupported`. It also requires adaptive sync on this backend. Its [`handle_output_request_state`](https://github.com/labwc/labwc/blob/97f28877a343e062f3178d201f0248cd9c2610cf/src/output.c#L369-L392) copies the backend's requested custom mode, including its zero refresh, into pending state.

This is not a missing default in a project launch script. The stock nested backend has no fixed-refresh mode-setting contract.

### Why the stock query loses even the known dimensions

wlroots [`wlr_output_configuration_head_v1_create`](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/0.20.2/types/wlr_output_management_v1.c#L150-173) copies the output's custom width, height and refresh. The same file's `head_send_state`, lines 755–798, constructs a virtual mode for an output without fixed modes. `send_mode_state`, lines 709–719, sends a `zwlr_output_mode_v1.refresh` event only when refresh is greater than zero.

In upstream [`wlr-randr` v0.5.0 `print_state`](https://gitlab.freedesktop.org/emersion/wlr-randr/-/blob/v0.5.0/main.c#L128-175), a mode prints `, %f Hz` only when its refresh is greater than zero. This explains the captured output. The exact packaged tool release was not recovered; the runtime capture, not a guessed release identity, establishes its actual formatting.

The stock shell helper then requires both parsed dimensions and a decimal refresh to return its current-mode string. Consequently a valid 1280x720 nested output yields `unknown` for `currentResolution` too. The failure crosses two separate interfaces: inner `wl_output` reports zero, and inner `zwlr_output_manager_v1` omits a nonzero mode refresh. Fixing only core `wl_output` metadata does not change `wlr-randr`, which queries the output-management protocol.

### Units and meanings that must remain distinct

| Value                                                                                 | Meaning                                                                      | Example for nominal 60             |
| ------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | ---------------------------------- |
| Launch FPS, `maxFPS`, `GAMESCOPE_REFRESH`                                             | Requested or configured nominal producer/encoder rate, depending on the path | `60`                               |
| GStreamer `framerate`                                                                 | Rational frames per second                                                   | `60/1`                             |
| `wl_output.mode.refresh`, Smithay/wlroots mode refresh, `zwlr_output_mode_v1.refresh` | Integer millihertz of the published mode                                     | `60000` mHz                        |
| `wlr-randr` human text                                                                | Mode refresh converted to decimal Hz                                         | `60.000000 Hz`                     |
| `wp_presentation_feedback.presented.refresh`                                          | Predicted period until the next refresh, in nanoseconds                      | Approximately `16666667` ns        |
| Inner nested backend refresh                                                          | No fixed mode refresh specified                                              | `0`, not measured 0 FPS            |
| Actual capture, encode, receive and display cadence                                   | Separate measured event or frame rates                                       | Not measured by this investigation |

The [Wayland 1.24 core protocol](https://gitlab.freedesktop.org/wayland/wayland/-/blob/1.24.0/protocol/wayland.xml#L2868-2907) explicitly permits zero refresh for virtual outputs and says clients should use frame callbacks or presentation-time for scheduling rather than the mode rate. The [presentation-time 1.45 protocol](https://gitlab.freedesktop.org/wayland/wayland-protocols/-/blob/1.45/stable/presentation-time/presentation-time.xml#L208-270) defines its refresh argument as nanoseconds, with zero permitted when prediction is not useful. The two fields are neither the same unit nor interchangeable metadata.

A rational `60000/1001` is approximately 59.94005994 FPS, and would round to `59940` mHz in the plugin. `60/1`, `59.94`, `59940` mHz and `60000/1001` are not exact aliases. Stable Wolf's launch/lobby rate fields are integers and its producer uses `/1`. An additive layer cannot recover a fractional value that those fields never carried. Do not infer 59.94 from a 60 request, or pass mHz as `GAMESCOPE_REFRESH`.

## Findings

The source-backed answer is yes: Wolf preserves a nominal configured rate through producer caps and runner settings while wlroots' nested Wayland backend deliberately publishes a zero-refresh custom mode. The existing inner `wayland-info` capture directly confirms the zero. The parent's expected nonzero mode remains a source deduction pending direct capture.

There is no supported configuration-only fix that turns this stock Wayland backend into a nonzero-refresh backend. `GAMESCOPE_REFRESH` supplies useful project-owned session data, but exporting it to LabWC does not bypass the two explicit rejection paths. The versioned [wlroots environment controls](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/0.20.2/docs/env_vars.md) expose `WLR_WL_OUTPUTS` as an output count, not a refresh setting.

A middleman must sit at the right boundary:

| Project-owned approach                                                         | What it can do                                                                                                                                                                                                                                                                     | What it cannot establish                                                                                                                                                                                                                                          |
| ------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Parent-facing proxy between Wolf and LabWC                                     | Observe parent presentation and graphics traffic, or query the parent on a separate connection.                                                                                                                                                                                    | Rewriting parent `wl_output.mode` cannot change a backend that never binds that global. Shell configure has no refresh argument.                                                                                                                                  |
| Client-facing Wayland proxy between stock LabWC and Batocera clients           | [INFERENCE] Publish the session's verified nominal virtual refresh in both core output and wlr output-management metadata, without changing stock files. It must associate the exact output/mode objects with the session and send updates before the relevant `done` events.      | It does not change LabWC's internal `wlr_output.refresh`, its backend's accepted mode set, frame scheduling, actual GPU throughput or Moonlight display timing. Supplying nominal producer FPS is not a measurement of a fixed physical or nested output refresh. |
| Project-owned command adapter selected through `PATH` before stock `wlr-randr` | [INFERENCE] Narrower option for the shell consumer. The captured stock helper invokes a command name, so a separate project path could combine actual inner dimensions with session rate metadata while leaving `/usr/bin/wlr-randr` and `/usr/bin/batocera-resolution` unchanged. | It does not fix native client output metadata. Merely adding an Hz suffix is not an implementation of mode setting, refresh switching, output selection or the other stock helper operations.                                                                     |

A client-facing protocol bridge is technically plausible, but requires an explicit nominal-virtual-refresh contract. The output-management protocol describes its refresh event as a fixed mode rate. Advertising the requested FPS without verifying which producer is actually active would replace an honest unknown with a misleading claim. Preserve known native metadata; never insert an assumed 60 simply to satisfy the parser.

For future mode requests, the bridge must also distinguish the producer's nominal rate from the nested backend's zero-refresh custom-mode request. Forwarding a newly advertised `@60` as a nonzero custom refresh directly to stock LabWC will fail. Whether a request means selecting the existing virtual mode, resizing with unchanged producer timing, or actually changing the producer must be decided and exercised. Successful no-op acknowledgements are not acceptable.

If the requirement is that stock LabWC's own internal nested backend must genuinely store and accept a nonzero mode refresh, neither configuration nor an external protocol proxy provides that behavior in the inspected sources. That is a conclusive negative result under the no-stock-patches boundary. If the requirement is to expose the known stream's nominal rate to unchanged stock consumers, an additive consumer-facing bridge remains a candidate, not a qualified solution.

## Dead ends / failures

- Do not retry the stock resolution fixture merely with a log directory. Existing evidence already disproves that diagnosis.
- Do not hard-code a decimal Hz suffix or label the prior synthetic control as a live 60 Hz mode.
- Do not treat `WLR_WL_OUTPUTS`, parent output metadata or `GAMESCOPE_REFRESH` as an undocumented nested-refresh setting.
- Do not expect a parent-only `wl_output` rewrite or a presentation-period rewrite to update `WL-1` mode metadata.
- Do not run `wlr-randr --custom-mode ...@60Hz` as a presumed fix. Both LabWC and wlroots reject it for this backend.
- Do not apply mode-setting commands to Wolf's parent socket. The plugin's Smithay output manager is not `zwlr_output_manager_v1`; the earlier [session contract research](session-contracts.md) records that distinction.
- Do not call a lobby request a Moonlight negotiation. No Moonlight video cadence, frontend success or native SDL/EGL success is established here.

## Reusable artifacts

The query values, missing refresh forwarding, source flow and synthetic-control distinction above preserve the experiment independently of its captures. No additional image copy or runtime artifact was created.

Useful source checkpoints are `create_run_session`, `setup_moonlight_handlers`, `setup_lobbies_handlers`, `start_runner`, `start_video_producer`, `BaseSrcImpl::set_caps`, `apply_video_info`, the `Command::Buffer` handler, wlroots `output_create` / `xdg_surface_handle_configure` / `output_test`, LabWC `verify_output_config_v1`, and wlroots `send_mode_state` / `head_send_state`.

## Decision impact

Keep the no-Batocera-patches requirement. The actual refresh loss is a deliberate nested-backend representation, not evidence that Wolf dropped the request before capture.

The next useful work is to verify the complete rate tuple and then evaluate an additive consumer-facing virtual-output contract. A parent-side metadata rewrite alone is the wrong experiment. Keep the unrelated SDL/EGL investigation independent; obtaining a numeric output refresh does not fix client display initialization.

## Live runner-environment observation

Read-only inspection of the already-running `Batocera v43.1` beta container found `GAMESCOPE_WIDTH=1280`, `GAMESCOPE_HEIGHT=720` and `GAMESCOPE_REFRESH=60`. Control scope is recorded in [EGL research](native-client-egl.md#subsequent-runtime-controls). This confirms that the normal runner receives nominal refresh metadata on the actual upgraded installation.

It is not a capture of the operator's current Moonlight launch request or RTSP negotiation, a parent output-mode capture, measured FPS, or proof of rate updates after reconnect/lobby reuse. The next normal nested launcher must preserve this runner metadata before substituting the inner Wayland environment. It must not treat the inner backend's zero mode refresh as the negotiated producer rate.

The later normal-GPU trial captures `GAMESCOPE_REFRESH=60` from its actual owned runner, verifies it against that synthetic lobby's requested producer rate, and forwards it unchanged into the nested launch environment. Inner stock queries still publish unspecified mode refresh and `batocera-resolution currentResolution` returns `unknown`. Its final rendering/input diagnostic passes independently, with the overall result deliberately failed on resolution. See [normal-GPU findings](normal-gpu-native.md#findings). This adds neither a real Moonlight-request capture nor measured cadence or a tested75Hz producer.

## Follow-up verification

These controls define remaining verification under the recorded bounded-experiment permission. The later native trial exercised the inner query boundary and owned runner-rate capture, not the full fresh-Moonlight/reconnect/parent-rate tuple, a second rate or a metadata bridge. Preserve production userdata, exact identities, finite cleanup and stable rollback. Active sessions alone are not a gate; the user explicitly permits temporary shared-Wolf restarts. Keep traces limited to owned connections.

### Capture every rate before trying a middleman

At the normal runner boundary, before replacing the parent Wayland environment with the inner socket, capture:

```sh
printf 'width=%s height=%s refresh_hz=%s session=%s\n' \
  "$GAMESCOPE_WIDTH" "$GAMESCOPE_HEIGHT" "$GAMESCOPE_REFRESH" "$WOLF_SESSION_ID"
env XDG_RUNTIME_DIR="$PARENT_RUNTIME" WAYLAND_DISPLAY="$PARENT_DISPLAY" \
  /usr/bin/wayland-info
```

`PARENT_RUNTIME` and `PARENT_DISPLAY` must be the already-recorded owned parent connection, not the inner socket. The direct parent's mode should be 60000 mHz for the same `60/1` producer. This read-only query should use the eventual approved parent connection arrangement; do not bypass the independent duplicate-DRM startup problem or silently select the removed candidate.

Save the matching Wolf debug lines for `Starting video producer` and, only for a real Moonlight connection, the selected encoder pipeline. Compare launch FPS, RTSP `maxFPS`, active lobby `video_settings.refresh_rate`, actual producer caps and final child environment separately. Do not collect launch encryption keys in a durable report. Check a fresh launch and a reconnect separately because the source paths differ.

Inside that owned LabWC session, use the unmodified tools directly:

```sh
env XDG_RUNTIME_DIR="$INNER_RUNTIME" WAYLAND_DISPLAY="$INNER_DISPLAY" \
  /usr/bin/wayland-info
env XDG_RUNTIME_DIR="$INNER_RUNTIME" WAYLAND_DISPLAY="$INNER_DISPLAY" \
  WAYLAND_DEBUG=client /usr/bin/wlr-randr
env XDG_RUNTIME_DIR="$INNER_RUNTIME" WAYLAND_DISPLAY="$INNER_DISPLAY" \
  /usr/bin/batocera-resolution --screen WL-1 currentResolution
env XDG_RUNTIME_DIR="$INNER_RUNTIME" WAYLAND_DISPLAY="$INNER_DISPLAY" \
  /usr/bin/batocera-resolution --screen WL-1 refreshRate
```

Expected source-backed baseline: parent nominal 60, inner core mode zero, no nonzero output-management refresh event, stock query `unknown`. The known stock query failure need not be rerun merely to reconfirm it; include it when evaluating a new normal-runner or middleman arrangement.

### Isolate configuration rejection without applying a mode

Only if the packaged tool's recorded help confirms `--dryrun`, a bounded owned-session protocol test can document the already-predicted rejection:

```sh
env XDG_RUNTIME_DIR="$INNER_RUNTIME" WAYLAND_DISPLAY="$INNER_DISPLAY" \
  /usr/bin/wlr-randr --dryrun --output WL-1 --custom-mode 1280x720@60Hz
```

Capture the rejected configuration and LabWC's `Wayland backend refresh rates unsupported` message. `--dryrun` sends a protocol test request, not a mode apply; it is still an experiment requiring the disposable-session authorization. The source answer is already conclusive, so this probe is optional, not a prerequisite for believing the reported failure.

### Qualify an additive bridge only after the source tuple is observed

A future experiment should use two separately created producer rates, for example 60 and 75, rather than a single hard-coded 60 control. No 75 Hz mode or producer is created by this note. Record the producer caps and parent metadata for each rate. Start unchanged stock LabWC, then connect unchanged stock tools through the proposed client-facing bridge while retaining direct inner captures as controls.

Acceptance evidence must show the same actual dimensions, a rate derived from that session's active producer, correct mHz conversion, coherent core and output-management events, and stock query results. Disconnect/reconnect must not reuse stale rate metadata. Query success must remain separate from mode-change success. Measure parent frame callbacks, producer/encoder frame counts and received client statistics independently if making a cadence claim.

The user accepts following the active Wolf producer's nominal refresh rate and dimensions, fixed for that session, starting qualification at60 FPS rather than hard-coding60 independently of `GAMESCOPE_REFRESH`. [Consumer traces and shell replay](resolution-adapter-contract.md) establish mandatory output-selection writes, conditional launcher cap/set/restore paths and stock AUTO status masking. Subsequent [native adapter research](native-resolution-adapter.md) passes actual current-mode apply/state checks, unchanged ES standalone, native RetroArch menu and stock-launched MrBoom rendering at1280×720/60. Native presentation is untouched and inner mode refresh remains0; this is a command adapter, not the global bridge sketched above. RetroArch configured/effective timing must still agree with the producer, especially outside this initial nominal60 baseline. Higher rates and received Moonlight cadence remain unqualified. Real refresh-changing operations require producer control and cannot be supplied by changing a printed number.
