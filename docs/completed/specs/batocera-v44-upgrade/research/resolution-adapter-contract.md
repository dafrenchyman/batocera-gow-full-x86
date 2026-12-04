# Research: additive resolution adapter contract

## Question

Can a narrow command adapter make unchanged Batocera resolution consumers work with nested stock LabWC under the accepted Wolf-session refresh policy? Distinguish query parsing, selection of the existing output mode and actual producer changes.

## Context

Owner: [exploration](../explore.md). The user accepts following the active Wolf producer's nominal rate, fixed for that session, with 60 FPS as the initial runtime qualification baseline. No permanent 60 FPS cap, stock patches or product implementation is authorized. [Refresh propagation](moonlight-refresh-propagation.md) establishes the intentionally unspecified inner refresh and rejects a parent-only metadata rewrite. [Normal GPU research](normal-gpu-native.md) establishes actual native/X11 diagnostic rendering and input, but stock resolution queries still fail.

## Method

Read the captured unchanged stock helper and its saved real inner `wlr-randr` output. Executed the helper through host `/bin/sh` in networkless bubblewrap with a minimal filesystem, private devices and disposable `/userdata/system/logs`. Added decimal 60 and 120 refresh values to the saved output as explicitly synthetic controls. A command recorder supplied that query fixture and refused every mutation with exit73. No compositor, GPU rendering, Wolf session, Docker, SSH or real output-mode change participated.

The twelve final invocations exercise `currentMode`, `currentResolution`, `refreshRate`, `listModes`, `setMode auto` and explicit selection of the reported current mode at both synthetic rates. The results and earlier sandbox setup failures are recorded below. TemporaryDirectory removed the fixtures and logs. No large artifacts, remote resources, image transfers, Wolf restarts or production-home changes occurred.

Read upstream [wlr-randr v0.5.0 source](https://gitlab.freedesktop.org/emersion/wlr-randr/-/blob/v0.5.0/main.c), specifically `print_state`, `parse_mode` and `parse_output_arg`. This source version illustrates the matching mechanism, not a proven identity of the image's binary.

Separately inspected the retained local stock image through two disposable networkless read-only Docker readers, running UID/GID 1000 with no capabilities, no-new-privileges, 16 PIDs, 128 MiB memory and one CPU. The first read actual `batocera_launch/devices/video.py` through `/bin/cat`; the second used stock `/usr/bin/sha256sum` to fingerprint that file, `launch.py` and `/usr/bin/batocera-launch`. This involved no application, compositor, emulator or Wolf session launch. Both readers exited 0 under `--rm`; independent Docker enumeration found no `v44-resolution-video-` containers. The reused image was unchanged, with no duplicate archive, extraction or remote resource.

## Evidence

- Unchanged stock `batocera-resolution` inspection: `_get_current_mode_string` lines149–180 requires a decimal Hz field even for dimensions-only queries. `WLR_RANDR` is assigned the command name at line6, permitting additive PATH selection without changing the stock file.
- Same helper, `_mode_to_wlr` lines265–276, `_get_enable_args` lines294–303 and `setMode` lines532–561. Decimal query metadata flows back into `--mode WxH@rateHz` arguments. AUTO uses the selected best mode, not merely a query.
- Same helper, AUTO branch lines543–545 and final `exit 0` at line867. The branch does not propagate the backend status. The explicit-mode branch lines555–557 does check failure.
- Real inner `wlr-randr` query: It lists only the current1280×720 mode without a Hz suffix.
- The synthetic replay produces the following query values. Each query exits 0 without a backend mutation:

  | Synthetic nominal rate | `currentMode`     | `currentResolution` | `refreshRate` | Concrete `listModes` entry               |
  | ---------------------- | ----------------- | ------------------- | ------------- | ---------------------------------------- |
  | 60 Hz                  | `1280x720.60000`  | `1280x720`          | `60.000000`   | `1280x720.60000:1280x720 60.000000 Hz`   |
  | 120 Hz                 | `1280x720.120000` | `1280x720`          | `120.000000`  | `1280x720.120000:1280x720 120.000000 Hz` |

  Both listings also contain `max-1920x1080:maximum 1920x1080` and `max-640x480:maximum 640x480`. The 120 control demonstrates parsing without a product hard-coded 60 input; neither control measures a real mode.

- At 60, AUTO sends `--output WL-1 --on --mode 1280x720@60.000000Hz`; explicit `setMode 1280x720.60000` sends the same mode without `--on`. The recorder refuses both with backend exit 73. AUTO nevertheless returns 0; explicit selection returns 1. At 120, `setMode auto` and `setMode 1280x720.120000` have the same arguments/status distinction with `120.000000Hz`. All four setters emit empty stdout, and stderr is empty for all twelve final invocations. AUTO's zero exit is error masking, not successful application.
- Upstream wlr-randr `parse_output_arg` matches an explicit refresh only when the advertised mode has that same mHz value. Omitting refresh allows a size match. Thus a query-only textual rewrite cannot safely forward its explicit-rate selection unchanged to the original zero-refresh mode table. Actual packaged behavior still needs a native exercise.
- Actual image inspection confirms that v44 contains the new `batocera_launch` package and `/usr/bin/batocera-launch`. Its observed `get_current_resolution` requires integer dimensions, so `unknown` is unusable. `change_mode` logs nonzero mode-setting status and continues game launch. `prepare_resolution` captures the original mode, can cap/select modes, queries game dimensions and restores the original when its restore flag is set. The [consumer trace](frontend-resolution-consumers.md#context) records the independent public-source correspondence for the inspected lifecycle files. Fingerprints identify inputs, not frontend/emulator execution or the whole image build.

## Findings

An additive PATH command adapter remains a narrower candidate than a general Wayland protocol bridge. Query-only formatting is insufficient. Its contract would also need to map the active producer's verified nominal mode back to the actual existing inner mode, submit the real output configuration and observe the resulting state. This is a proposal, not implemented behavior.

Selecting the already-active virtual mode can be a genuine backend operation even though the dimensions/rate remain the same. That differs from silently swallowing a requested change. An adapter must not advertise arbitrary alternate rates or claim that the producer changed because a printed value changed. Unsupported rates or dimensions require an explicit decision and real control contract before being accepted.

The stock AUTO branch masks backend failure. Preserve stock bytes; do not infer success from its exit0. Qualification must compare real inner state and producer metadata before and after apply, and inspect the adapter's actual result independently. A stock utility reporting success does not authorize a false adapter acknowledgement.

## Dead ends / failures

The first sandbox used a read-only host root and could not create the absent `/userdata` mountpoint. All twelve invocations stopped before helper execution. The minimal-root correction omitted `/dev/null`; all twelve stopped before query input reached the helper. Neither setup established a mode outcome. Adding private `--dev /dev` corrected the harness for the final run; stock files were not changed.

Do not promote the synthetic120 parsing control to120 FPS runtime qualification. Do not repeat the existing zero-refresh parsing failure as a new diagnosis. Do not call an appended Hz suffix a complete output adapter.

## Reusable artifacts

The query table, outgoing arguments, refusal statuses and sandbox failures above define the replay without historical fixture files. Recreate a one-output 1280×720 query with no refresh, then add explicitly synthetic decimal 60/120 Hz controls; refuse mutations with exit 73. This is parser and status behavior, not a real mode change. No executable scaffold persists.

## Decision impact

Keep stock Batocera unchanged and preserve truthful active-session rate attribution. [Frontend/launcher consumers](frontend-resolution-consumers.md) require real output-selection behavior even at startup. [Native refresh consumers](native-refresh-consumers.md) do not demonstrate a need for positive native mode metadata merely to initialize SDL/ES; RetroArch also requires effective configured timing to agree with the producer. Prefer investigating the narrower command adapter first. A global protocol bridge is not justified solely by the shell parser failure.

## Follow-up questions

The user accepts output width/height from the active Wolf session, normally established from Moonlight's launch request, fixed for that session alongside nominal refresh. Producer reuse must not be mistaken for renegotiation. Subsequent [local](local-resolution-adapter.md) and [native](native-resolution-adapter.md) experiments pass real current-mode apply/state checks, unchanged ES standalone, native RetroArch menu and the stock-launched MrBoom core at1280×720/60 without fake successful changes. Stock default caps and explicit lower modes still need honest handling, especially above1920×1080 pixel area. Preserve earlier focus timing risk and the unqualified Moonlight/client-visible cadence boundary. Higher-rate client timing and full startup/input acceptance remain unqualified.
