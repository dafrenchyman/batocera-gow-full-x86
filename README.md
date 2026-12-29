# Full x86 Batocera GoW

Packages complete official Batocera userspace for games-on-whales, with additive startup and stock controller-shortcut forwarding. The same runtime source supports complete, separate integrations for generic43.1/Xwayland-Openbox and44 x86-64-v3/stock LabWC. Both paths are qualified and operator-accepted; [current release and recovery records](docs/current/app.md#published-releases) identify their exact images and evidence limits.

Project home: [dafrenchyman/batocera-gow-full-x86](https://github.com/dafrenchyman/batocera-gow-full-x86).

Container image: [`ghcr.io/dafrenchyman/batocera-gow-full-x86:latest`](https://github.com/users/dafrenchyman/packages/container/package/batocera-gow-full-x86). See [publication status](docs/current/app.md) for accepted image identities, release aliases and pull status.

- [Setup and commands](#commands)
- [Wolf configuration](#wolf-activation-and-qa)
- [Runtime and input flow](#runtime-flow-on-wolf)
- [Image build flow](#local-image-build)
- [Testing guide](tests/README.md)

## Isolation

Run commands from an independent Git checkout. Downloads stay under `cache/`; builds, manifests and diagnostics stay under `output/`. Normal builds automatically retire only proven-owned, unused output payloads. Apply the [image lifecycle policy](docs/standards/general.md#image-lifecycle) during authorized work rather than accumulating obsolete project images. Docker retirement remains separate from automatic output retention; preserve current references, userdata and unrelated resources.

Wolf supplies the app home at `/home/retro`; the adapter links `/userdata` to `/home/retro/userdata`. Keep the runner identity stable to preserve its home, and do not add a manual home bind.

ROMs and BIOS can live in that persistent home or in separate host mounts. Mounts are read-only by default. Writable ROM mounts allow scraping to save media and `gamelist.xml`, but also let the container modify or delete host files. First-run initialization preserves existing libraries. Native verification requires read-only content mounts.

## Commands

```sh
git clone https://github.com/dafrenchyman/batocera-gow-full-x86.git
cd batocera-gow-full-x86
```

Use uv and Python3.14.x for host development and tests outside Docker. Image builds also require Docker access, Nix and curl. Docker uses existing socket permissions or passwordless sudo.

On NixOS, select a Nix-provided Python3.14 interpreter before setup and disable managed interpreter downloads:

```sh
export UV_PYTHON=/absolute/path/to/nix-provided-python3.14
export UV_PYTHON_DOWNLOADS=never
```

From the repository root:

```sh
mkdir -p output/tmp cache
export TMPDIR="$PWD/output/tmp" XDG_CACHE_HOME="$PWD/cache"
uv sync --locked
uv run python --version
uv run pytest
uv run batocera-gow-native list all
```

`uv sync` installs the application and its host/development dependencies from `pyproject.toml` and `uv.lock`. Python source lives in `src/batocera_gow/`; build inputs and runtime assets live in `build-assets/`. Commands that consume project inputs accept `--project-root`, defaulting to the current directory.

The native integration command uses canonical case/group selectors, for example
`batocera-gow-native run duckstation/opengl mrboom/x11`. `list all` is read-only.
Runs are foreground-only; private progress survives a crash but is not a pass
or a resumable job. Explicit `collect` and `cleanup --from-run` require fresh
target/root authorization and never rerun a test. See the [testing guide](tests/README.md)
for the selector, evidence and recovery contracts. Current source still needs
new installed-image acceptance; historical release results do not qualify it.

Device-free system cases can select `--target local` without SSH, Wolf, devices
or media. They use the same native session and checked operations through a
fixed sudo helper. Each invocation needs an explicit fresh
`/tmp/gow-native-<32hex>` root and matching target/root authorization.
`--target ssh`, the default, retains the configured remote route.
See [development snapshots](tests/README.md#coherent-development-snapshots)
for concrete commands and the distinction from packaged acceptance.

`system/windows-sdl/virtual` and `system/windows-sdl/empty` use the ordinary
image's installed static-SDL Windows observer under selected stock Wine.
They need no controller, Wolf session or external executable. Virtual proves
only in-process SDL sampling; empty is an intentional no-device control.
See [Windows SDL controls](tests/README.md#windows-sdl-controller-diagnostic)
for full support builds, packaged invocation and evidence limits.

Build from a clean committed checkout, then inspect the publication plan:

```sh
scripts/build-image.sh
scripts/publish-ghcr.sh --dry-run
```

To build and publish current declared inputs without committing them, select working-tree mode explicitly on both commands:

```sh
scripts/build-image.sh --working-tree
scripts/publish-ghcr.sh --working-tree --dry-run
# Only after qualification and separate authorization, publish that same image:
scripts/publish-ghcr.sh --working-tree
```

The default build and publication require committed-source mode; use `--working-tree` for uncommitted development builds. New immutable names are `<profile>-build-<build_id>`, with a fresh build ID for each attempt. Profiles are `batocera-v43.1-generic` and `batocera-v44-v3`. Records identify the actual Docker image and optional Git revision without hashing project source, runtime files or reports. Later worktree edits do not change a built image or force a new experimental build. Existing deployed references remain untouched. Ordinary builds reuse exact verified stock-base proof and admit all additions.

Select an input with `scripts/build-image.sh --stock-base --profile batocera-v44-v3 --builder-image sha256:PROVISIONED_ID`. Base creation accepts `--input-image cache/path/to/image.img.gz` and verifies both pinned digests. Ordinary builds consume that selection's exact verified local base instead of reading the compressed input again. Host development/tests use Python3.14; the builder keeps3.12.8 and final images use untouched stock Python3.12 or3.14.5. Shared source and type checks retain3.12 compatibility.

For the separate public stock-base package, use the [verified digest references
and source directions](SOURCE.md#stock-base-recipients-and-operators). Local
derivation does not require registry publication.

Both supported session backends supply the immutable producer receipt's nominal rate as an absent `global.retroarch.video_refresh_rate` default before applications start. Legacy43 applies the same installer after output selection and before starting its private bus/window manager;44 applies it before the native application session. It updates only an unchanged project-owned key, preserves user policy and refuses unsafe direct timing conflicts in reused generated configuration. Existing stock scopes, explicit configfiles and appendconfigs retain precedence. Native evidence remains image-bound: [ticket09](docs/completed/specs/batocera-v44-upgrade/tickets/09-v44-qualification.md) records the accepted44 baseline, while [ticket10](docs/completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md) tracks corrected-source43/affected44 qualification; the new legacy startup path is not yet native-qualified.

For an authorized stock-LabWC frontend rendering diagnostic, use
`batocera-gow-native run frontend/display` with
the normal exact-image and target/root authorization arguments. The
`frontend/full` leaf retains the authenticated one-cycle keyboard diagnostic
and seven captures. `frontend/display` runs the existing keyboard-optional observer:
fresh frontend, Wayland and X11 NoCore menus, then the same returned frontend,
with four ordered captures and unchanged identity, integrity and cleanup gates.
It does not inject the menu-opening keyboard challenge. Reports label keyboard
`not-run` and cannot stand in for `frontend/full` or complete inventory coverage.
Display scope requires `stock-labwc`; legacy selection is explicitly inapplicable.
The selector does not make an old image current or transfer historical keyboard
proof to a fresh run.

MrBoom has explicit `mrboom/x11` and `mrboom/wayland` leaves. X11 is supported
on both selected backends; Wayland is applicable only to44's stock LabWC backend.
The `mrboom` group includes its implemented refusal and timing variants; it is not
an alias for one default display. MrBoom uses shipped core/content, not private
ROM or BIOS mounts; other cases retain their content prerequisites.
Each backend needs its own exact-current-image run with normal native
authorization. Machine success retains four unreviewed title/menu/return frames
and cannot qualify the interaction by changed hashes alone. The local
`review --review-case mrboom-mrboom` operation records explicit judgments over
those retained bytes. The installed qualifier's explicit `--resume-review` and
repeatable `--reviewed-native` mode consumes reviewed case reports without
replaying checks or changing raw reports.
See the [native testing procedure](tests/README.md) for arguments and evidence limits.

The foreground command accepts individual leaves, groups, multiple selectors or
`all`, in manifest order without duplicate execution. `list` is read-only.
Integration CLI debug defaults on and supersedes `GOW_DEBUG` from the selected
settings (`--debug off` selects literal SDK debug `0`).
The SDK's `NativeConfig.debug` default remains `0`. Explicit
`report --from-run RUN --from-run OTHER_RUN --require all` validates complete
compatible packaged cases read-only. Use `--require SELECTOR...` for a subset;
missing cases and unfinished content reviews remain nonpassing. It never
retries tests, selects a newest pass or repairs a failed lifecycle.
`--export-summary FILE` exclusively writes the public allowlist on request.
Canonical `review --review-case CASE_ID` records per-capture content judgments
in a separate private child. See [saved-result operations](tests/README.md#saved-packaged-results-and-content-review).
The shared-runner cutover is in progress; its new native acceptance is not implied
by the historical image-bound results above.
Diagnostic retention runs at authorized workflow boundaries, not on a timer.
Failed, unreviewed and development-run bulky evidence becomes eligible after
three days. A reviewed packaged success may retire once actual resource and
consumer non-use is established. Use `list --from-run PATH` or
`report --from-run PATH` to see eligibility and recorded retirement without
running a cleanup. Exact prior-completion records preserve an unchanged image's
existing approval, never a new review.
See [private evidence retention](tests/README.md#private-evidence-retention).
This source path has no new-image/native qualification until ticket05 records
the corresponding build, reviewed captures, observed exit and cleanup.

CLI preparation failures retain their bounded original cause in the actual
private `run-context.json` before target allocation. If normal publication fails,
the shared emergency publisher attempts an independent `foreground-failure.json`.
The command reports the record that was actually written, or typed
publication-unavailable facts; it does not print raw private exception messages
or point to an uncreated context.

### Guarded manual cleanup

Prepare the installed environment once with `uv sync --locked`, then use:

```sh
scripts/cleanup.sh
scripts/cleanup.sh --category build-outputs --category images
scripts/cleanup.sh --category build-outputs --apply
```

The default is read-only preview of `diagnostics`, `staging`, `build-outputs`
and `images`. Repeated categories form a union. The thin wrapper uses the
already prepared interpreter with bytecode writes disabled. Unlike build and
publication wrappers, it never synchronizes the environment or creates output,
locks or receipts for preview. The maintained module entry point is
`.venv/bin/python -B -m batocera_gow.host.cleanup`; `--help` describes its options.

Apply rediscovers ownership, references and working roles under the relevant
existing locks. A saved preview is not deletion authority. Build payloads use
the existing promotion, allowlist, reference and availability owner, never a
recursive wipe of `output/`. Compact per-image selection, preservation,
qualification, publication and recovery records remain usable.

Local Docker cleanup refuses remote endpoints, including an accidentally
selected remote Docker context, and pins later host scans to that local endpoint.
Diagnostics and staging need fresh authority for the original target and resource
root. An interrupted run must first use the
[explicit native cleanup operation](tests/README.md#testing-batocerawolf-integration);
the staging sweep never stops containers or revokes a lease to make data unused.
Host diagnostics and build outputs remain local; `--target ssh` selects the
authorized target for staging and image operations. It requires `--host-root`,
`--authorize-target`, `--authorized-target` and matching `--authorized-root`.
Select a private settings file explicitly with `--env-file` when settings are not
exported. For local target-bound staging, use `--authorized-target local` with the
same root flags. Configuration and saved run records never grant authorization.
These flags do not authorize execution, deployment, publication or service changes.

Image cleanup uses exact original build/configuration/ordered-layer records and
fresh running/stopped-container, effective/on-disk configuration and recovery
checks. Unknown/custom Wolf configuration mounts refuse rather than disappearing
from the reference view. Historical publication metadata is retained and
validated, but is not a perpetual local-image role. Current per-selection,
configuration, base, active and required recovery roles still protect images.
Foreign tags, unknown ownership/use or unavailable recovery defer.
Deletion uses ordinary nonforce `docker image rm --no-prune` against the exact
ID, with durable intent before mutation and observed outcome afterward.
Apply writes a bounded owner-only
`cleanup-private.json` receipt. The console shows statuses and typed failure
facts, not original messages, subprocess output or private failure operands.
Canonical relative build payload names remain visible; other names are shown
as unnamed rows. Preview writes no receipt.
Logical image size is not measured allocated-byte reclaim. Caches, Nix storage,
registries, media, production userdata and unrelated resources are excluded.
See the [image lifecycle policy](docs/standards/general.md#image-lifecycle)
and [cleanup verification limits](docs/completed/specs/optional-image-debug/tickets/18-manual-cleanup.md).

The Bash helpers locate the checkout from their own paths and change to its root. Build and publication invoke installed Python commands with `uv run --locked`; cleanup deliberately uses the prepared interpreter without synchronization. All supply an explicit `--project-root` and forward arguments, including `--help`. They work from another directory when invoked by their absolute paths and do not parse environment files or duplicate owner logic. On NixOS, retain the environment settings above for setup, build and publication.

For publication, install GitHub CLI and sign in with `gh auth login` using an account allowed to push the GHCR package and a token with `write:packages` permission. `scripts/publish-ghcr.sh` selects GitHub authentication explicitly. To use existing Docker credentials for an application upload, pass `--no-chunked --no-github-auth`. `--dry-run` does not authenticate or mutate the registry.

GitHub authentication uses a private temporary Docker configuration and leaves saved Docker credentials unchanged. Normal completion and exception cleanup remove the temporary credentials. The Python CLI requires explicit `--github-auth`; the Bash publication helper supplies it. Publication validates the selected build/image and release policy, not a hash of today's worktree.

Publication policy is declared in [`build-assets/publication-policy.json`](build-assets/publication-policy.json). Policy orders known releases and names each default CPU variant; the last release is current. Actual publication inspects the manifest-pinned image selected by registry `latest`, verifies its input/release/variant metadata and rechecks the selection. Missing, conflicting or unknown metadata refuses mutable writes. The exact accepted historical43.1 seed has a digest/config-bound attestation for absent old metadata; this is not a general metadata fallback or legacy-receipt conversion.

| Candidate                            | Eligible mutable aliases                    |
| ------------------------------------ | ------------------------------------------- |
| 43.1 maintenance                     | `batocera-v43.1`                            |
| 44/v3 while44 is current/default     | `batocera-v44-v3`, `batocera-v44`, `latest` |
| 44/generic policy simulation only    | `batocera-v44-generic`                      |
| 44/v3 maintenance after45 is current | `batocera-v44-v3`, `batocera-v44`           |

The generic44/45 cases exercise publication policy, not supported new runtimes. Publication verifies or uploads immutable first, then eligible variant/release aliases, with eligible `latest` last. Each updated reference must resolve to the immutable manifest digest. A dry run validates local identity/policy and prints this plan without authentication or registry effects; it cannot establish current registry eligibility.

Select retained exact-image evidence explicitly when another release has replaced the canonical build:

```sh
scripts/publish-ghcr.sh --dry-run --build-manifest \
  "output/gow-full-x86/images/<image-config-sha256>.json"
```

Add `--working-tree` only for a worktree-mode build. Missing or disagreeing retained evidence refuses; selection never rebuilds or silently falls back to the current image. `publication-manifest.json` follows the selected build's `evidence_root`. It records the build ID, actual image, official input, release/variant, immutable digest and stage, ordered alias stages/digests, `latest_disposition` and any `failed_stage`. Its `published_default` is the verified pre-alias snapshot, not a claim about global `latest` afterward.

The first published44 image has honest worktree provenance; the original published43.1 has a legacy receipt. Neither supports committed-only `batocera-gow-remote --prepare`. Positive automated preparation for these two publications is explicitly deferred, not delivered. Their immutable registry/config recovery is verified without converting receipts or weakening preparation guards. Existing Wolf profiles remain usable; see [current release records](docs/current/app.md#published-releases).

Registry updates are non-atomic. A failed stage stops later stages, preserves known immutable recovery identity and invalidates selected stale success receipts. A lost push reply can leave an `unknown` mutation disposition; no rollback is implied. Inspect retained receipts and actual registry state before retrying. Run publishers serially: metadata rechecks are not a registry compare-and-swap or cross-publisher lock.

Each Docker push has a 600-second local budget, including owned client
cleanup. Use direct Docker or the noninteractive `sudo -n docker` route.
The sudo route needs existing permission to run the maintained process
supervisor at the Docker client's privilege and preserve its private control
socket on stdin. Permission for only the Docker executable is not enough.
Do not broaden sudo policy to make publication work. A push timeout records
whether the client and its descendants stopped. It establishes neither daemon
settlement nor registry rollback and must not trigger an automatic retry.

Finished application images are uploaded to GHCR in chunks by default.
Pass `--no-chunked` to use the normal Docker push instead.

```sh
scripts/publish-ghcr.sh --build-manifest \
  output/gow-full-x86/selections/batocera-v44-v3.json
```

Add `--working-tree` for a worktree build or `--dry-run` to check local inputs
and list the planned tags. This route requires GitHub CLI authentication and
the composed build's retained config and layer archives. It stages gzip layers
on disk, so allow space for a compressed copy of the image. It does not
rebuild the image or change its config ID or layer order; the compressed blob
digests can differ from a Docker push.

The chunked route allows up to two hours for staging and transfer. It sends
at most 4 MiB per range, checks acknowledgments and reuses blobs already
committed under the same digest. After exact immutable readback it updates
eligible aliases using the manifest alone. Each attempt prints a private
checkpoint directory under `output/test-runs/`. After a failure, inspect the
receipt and registry before starting another attempt. A new invocation can
reuse committed blobs, but does not reopen an unfinished upload session.
Stock-base publication and Wolf uploads use their existing commands.

Building never uploads, deploys or deletes Docker images. It does retire unused generated output archives after durable replacement, and consumed or failed-attempt intermediates. Publication uploads the verified image and updates registry tags; it does not qualify the image, prepare a target, register an app or restart Wolf. Run qualification and deployment separately with their explicit authorization.

Host configuration comes from command-line options, exported environment, an explicitly selected `--env-file`, then defaults, in that order. There is no automatic dotenv discovery. Use [example.env](example.env) as a template and keep private settings in the ignored `.env`.

To inspect configured media mounts without SSH:

```sh
uv run batocera-gow-media --env-file .env mounts
```

The host command resolves settings once, then calls the stock-safe library in
`runtime/emulators/media/`. Production DuckStation and Xenia adapters live beside
it; their fixed installed launchers and persistent configuration paths do not move.

### Qualify an explicitly built image

`batocera-gow-qualify` runs behavioral local tests without coverage instrumentation or report receipts, checks the packaged runtime, then runs native Wolf checks. It requires a current verified build and explicit authorization for the target and shared resource root. It does not build, publish, register an app or restart Wolf.

```sh
uv run batocera-gow-qualify --help
```

Follow the [full-image qualification procedure](tests/README.md#full-image-qualification) for prerequisites, authorization flags and retained reports. Missing media is reported as untested and cannot satisfy the full required matrix. Failed checks, actual Wolf/Pulse health failure or incomplete cleanup prevent a passing result. The shared runner selects verified43.1/generic or44/v3 stock contracts. [Current v44-v3 server qualification](docs/current/app.md#v44-v3-server-qualification) records the exact normal image, native/full-mode results, recovery and limits; it does not establish beta activation, physical-client acceptance or rebuilt43.1 qualification. Prove changed core mechanics first and batch complete gates afterward, not before every development experiment.

### Other remote operations

Remote operations require explicit SSH settings and an owned deployment root. These commands operate on the configured Wolf host; they are not part of local setup:

```sh
uv run batocera-gow-remote --env-file .env --deployment-root /srv/batocera-gow --prepare
uv run batocera-gow-remote --env-file .env --deployment-root /srv/batocera-gow --register
uv run batocera-gow-remote --env-file .env --deployment-root /srv/batocera-gow --inspect-session
uv run batocera-gow-remote --env-file .env --deployment-root /srv/batocera-gow --collect-logs
```

Normal `batocera-gow-remote --prepare` remains committed-only and requires the complete publication receipt matching its exact selected build. It validates release/variant/backend/source/input/runtime identity and pulls the recorded immutable reference/digest/config, not today's `latest`. Older matching committed evidence therefore remains usable after `latest` advances. `--build-manifest` selects retained evidence through the same exact-image index used by publication. Worktree publication does not broaden this delivery permission. `--prepare --local` instead verifies an image already loaded on the target; it does not transfer one. Missing, failed, mismatched or obsolete receipt contracts refuse preparation.

#### Upload an exact local image to Wolf

Use the checked-in uploader for builds that are local rather than pulling a
published image. Set `WOLF_SSH_TARGET` and `WOLF_HOST_ROOT` to the exact approved
SSH destination and resource root configured for this operation. Set
`IMAGE_MANIFEST` to the retained build manifest for the image to deliver.

```sh
scripts/upload-image.sh --env-file .env --build-manifest "$IMAGE_MANIFEST" \
  --authorize-native --native-authorized-target "$WOLF_SSH_TARGET" \
  --native-authorized-root "$WOLF_HOST_ROOT"
```

The uploader reuses the exact resident image or runs one bounded
Docker-save/gzip/SSH-load stream and verifies the loaded config and ordered
layers. It does not publish, launch cases, register an app or restart Wolf.

An admitted upload or local integration run also retires eligible local
build payloads and diagnostics through [the manual cleanup owners](#guarded-manual-cleanup).
The selected build, stock and runtime inputs remain protected. Invalid
invocations, `list` and `report` do not start this cleanup.

Ordinary uploads never remove remote images. For separately authorized Wolf
test-image retirement, add `--retire-obsolete-images` to the command above.
It applies only to a cold upload with a measured bytes or inodes shortage on
a Docker image-store filesystem of that same target. The uploader preserves
the incoming image, working selections, reusable bases and recovery roles.
It rechecks actual headroom before it starts the stream and refuses if it still
does not fit. Logical image size does not count as free space.

The uploader keeps no project gzip archive. It retires only its own scratch
after the sender and receiver settle. If settlement or original identity is
unknown, keep the preserved run context and use explicit `cleanup --from-run`
with fresh target/root authority. Never clear Docker's temporary directories
to resolve an upload failure.

On a cold delivery, save/compression and remote load each have a 600-second cap
within the 900-second whole-transfer ceiling. `--image-byte-limit` can narrow
the 32 GiB byte ceiling; it does not waive capacity reserves. Check the result
and retained private evidence on failure. See
[image preparation and capacity](tests/README.md#opt-in-pytest-preparation-and-image-selection)
for admission and diagnostic details.

#### Register a current v44 beta copy

To expose a separately authorized ordinary44 image already delivered to Wolf,
copy the current44 beta template rather than the generic `User` entry. Select its
exact retained build manifest and fresh identities:

```sh
scripts/register-beta.sh --env-file .env \
  --build-manifest "$FINAL44_MANIFEST" \
  --deployment-root "/tmp/gow-beta-$FRESH_32HEX" \
  --template-runner WolfBatoceraV44Beta5dbd10c7_20261128 \
  --runner-name "$UNIQUE_BETA_RUNNER" --title "$UNIQUE_BETA_TITLE"
```

Set those variables deliberately. The deployment-root suffix must be a fresh
32-character lowercase hexadecimal identity; the runner and title must be unique.
This operation copies current44 settings into a distinct beta entry and home
identity. It does not copy or create a production home, media or userdata.
The launcher never delivers a missing image. Registration requires separate
config and service authority. By default the transaction refuses active
sessions, lobbies and runners. If this activation is authorized to disconnect
active users, add `--allow-session-interruption` to the command above.
Unavailable or invalid activity checks still stop the operation. The
transaction reloads the catalogue once through `wolf.service` and reads back
the new entry. Do not restart Wolf first to clear the idle check.
Registration does not establish normal startup or client acceptance. See the
[transaction and recovery procedure](tests/README.md#current44-beta-template-registration).

## Local checks

Run `scripts/run-tests.sh` for unit and local integration tests without coverage instrumentation. Each invocation prints its private, UTC-timestamped directory under `output/test-runs/`, with `pytest.log`, `junit.xml`, and any native diagnostics under `diagnostics/integration/`. Pass pytest selectors for a narrower run. Builder, packaged-runtime and live-Wolf tests still require separate prerequisites and explicit selection. See the [testing guide](tests/README.md#host-builder-and-packaged-runtime).

Run the configured formatting, lint, type and secret checks separately:

```sh
uv run --frozen --no-sync pre-commit run --all-files
```

Hooks can apply formatting and safe fixes. Review their changes. They do not run tests, build images or contact Wolf; initial tool setup can download dependencies. System-tool prerequisites are listed in the [tooling guide](docs/current/tooling.md#local-hook-setup-and-executable-supply). Running checks does not install commit hooks, and `--all-files` omits untracked files.

Review secret findings privately. Do not regenerate `.secrets.baseline` just to silence a finding. A passing secret check is not a history scan or a guarantee that no secrets exist.

## Wolf activation and QA

Set `BATOCERA_GOW_SSH_TARGET` to an OpenSSH alias or a destination such as `tester@192.0.2.10`. `BATOCERA_GOW_SSH_IDENTITY_FILE` is optional; otherwise OpenSSH uses its normal configuration and agent. SSH uses batch mode and strict host-key checking. Private dotenv files and keys are not copied to the target.

Generic registration manages `Batocera full x86 experiment` under profile `User`, with runner `WolfExperimental`. It is not the current44 beta-copy operation. Both registration routes refuse active sessions, lobbies or app runners and unavailable idle observations. They validate and restart only the observed root-owned managed `wolf.service`, never `docker restart wolf-wolf-1`. The managed Compose owner waits on that container, so direct container restart can trigger teardown. A new session can still race the final idle check. Preserve unrelated apps and persistent homes.

Launch the app through Moonlight and Wolf UI. Check visible EmulationStation, GPU acceleration, heard audio, controller input, reconnect behavior, gameplay and return to the frontend. To check persistence, stop the app's lobby through Wolf UI and start a new one. Disconnecting and rejoining the same lobby is not a persistence check.

Automated diagnostics do not establish client-visible video, heard audio or physical-controller behavior. See [current application state](docs/current/app.md) for deployment records and known verification limits.

Published v44 is active under **beta → Batocera v44**, with an independent runner/home and the original43.1 entry preserved. The original43.1 version pin remains effective in the running catalogue and on disk. Current v44 and the separately exposed rebuilt43.1 both pass server qualification and have their own operator acceptance. Rebuilt43.1 is not published. Do not use the default `User` registration above as a beta-profile migration or reuse another release's userdata. Keep the exact protected images/recovery inputs in the [current deployment record](docs/current/app.md#published-releases).

### App config.toml

Adapt this block inside the existing profile whose `id = "user"`; do not replace the whole Wolf configuration or create a duplicate profile. The example's `:latest` follows the newest eligible Batocera default. Use `:batocera-v43.1` to remain on43.1 maintenance, `:batocera-v44` for44's default variant or `:batocera-v44-v3` to retain that CPU variant. These aliases still move within their scope; an immutable `ghcr.io/dafrenchyman/batocera-gow-full-x86@sha256:<manifest-digest>` pins the exact build. Adjust the Docker-host ROM/BIOS paths for your host. Keep the existing runner name to preserve its persistent home.

```toml
[[profiles.apps]]
title = "Batocera full x86 experiment"
start_virtual_compositor = true
start_audio_server = true

[profiles.apps.runner]
type = "docker"
name = "WolfExperimental"
image = "ghcr.io/dafrenchyman/batocera-gow-full-x86:latest"
mounts = [
  "/ROMs:/home/retro/userdata/roms:ro",
  "/ROMs/bioses:/home/retro/userdata/bios:ro",
]
devices = ["/dev/uinput:/dev/uinput:rwm"]
env = []
ports = []
base_create_json = '''
{
  "HostConfig": {
    "IpcMode": "private",
    "Privileged": false,
    "ShmSize": 2147483648,
    "NetworkMode": "bridge",
    "CapAdd": ["NET_ADMIN", "SYS_NICE", "SYS_PTRACE"]
  }
}
'''
```

Wolf supplies the app home, session sockets, GPU and controller devices. Do not add a host `/dev/input` mount or override the image's entrypoint. The registration tool resolves host mount sources from `BATOCERA_GOW_ROMS_ROOT` and `BATOCERA_GOW_BIOS_ROOT`; Wolf does not interpolate those variables in handwritten TOML. Apply changes while Wolf is stopped or through the idle-gated registration tool.

## Stock shortcut transport

The image entrypoint supervises session-owned uinput devices. It forwards hotkeygen's final output into X11 and publishes stock-classified keyboard metadata for native consumers. Batocera still defines the controller combinations and emulator mappings; there is no replacement hotkeygen or shortcut overlay.

The privileged fixed regression pad borrows an evdev writer using positional event type, code and value arguments. `PadEdges.edge` keeps its keyword-only request interface and validates the shipped capabilities before writing. Withdrawal releases held buttons in reverse press order, neutralizes axes and synchronizes before clearing ownership. Writer failures propagate; a failed write or synchronization does not discard the retained holds. Local pipe checks establish only this protocol contract, not stock controller delivery or native receiver qualification.

The borrowed stock shortcut target uses the same positional evdev write convention during shutdown. It releases the kernel reader's actual held keys and synchronizes before destroying the target. A release or synchronization failure remains an error, but does not skip closing the owned controller, sources, target reader or creator.

The runner must grant `SYS_PTRACE` for descendant uinput descriptor discovery. Added runtime code is root-owned and not writable by the application account. The runner uses private PID and IPC namespaces, bridge networking and default seccomp. Device-number reuse can still race stale device nodes; this is not strict device-lifetime isolation.

See the [testing guide](tests/README.md) for receiver and emulator checks, and [current application state](docs/current/app.md) for observed behavior and limitations.

## Runtime flow on Wolf

Startup and game launches run through the packaged adapter and unchanged stock configgen. All project helpers live inside the image under `/opt/gow-full-x86`. The packaged `startup.py` dispatcher selects the complete integration from immutable image configuration. The diagrams below show the retained43.1 legacy route; native44 bypasses its Broker and owns its LabWC/input lifecycle separately.

The stable image-local shell and `.py` command paths shown below are deliberate thin launchers into `batocera_gow.runtime`, not retained experiment-tree source or a second runtime implementation. They resolve the staged package beneath `/opt/gow-full-x86` without a host venv, development tools or global stock import-path changes.

Production startup, userdata and session supervision live in
`runtime/session/`; `runtime/display/` owns resolution and timing. The fixed
`startup.py` and `runtime.py` launchers target `session.startup` and
`session.cli`. Diagnostic resolution collection is separate under
`runtime/diagnostics/system/resolution/`.
Production input is grouped under `runtime/input/`: `legacy.py` owns the legacy
broker, `shortcut/` owns authenticated service/generation lifetimes, and
`worker/` owns confined stock construction and legacy XTEST delivery. Fixed
image-local launcher filenames stay unchanged.

On stock LabWC, `runtime.py native-client` gives the application and its
descendants `/dev/null` stdin, so reads return EOF. LabWC's primary-client
launch closes stdin; do not use this noninteractive entry point to pipe input
to an application. The adapter leaves its own descriptors untouched, including
an owned close-on-exec descriptor occupying fd0. The legacy Xwayland/Openbox
path keeps inherited stdin. Both paths have passed packaged and native
qualification; [current records](docs/current/app.md#published-releases) retain the exact-image scope and limits.

```mermaid
flowchart TB
  subgraph host["Moonlight and Wolf"]
    moon["Moonlight launches the experiment"] --> wolf["Wolf starts app container<br/>virtual compositor and audio server"]
    home["Native home<br/>/etc/wolf/profile-data/user/WolfExperimental"]
    library["Host /ROMs and /ROMs/bioses"]
    wolf --> inject["Inject Wayland socket, Pulse session,<br/>GPU devices and driver payload"]
  end

  subgraph adapter["Packaged startup adapter"]
    broker["Image ENTRYPOINT: startup.py<br/>legacy selection → input.legacy.Broker<br/>outer root supervisor; launcher grants SYS_PTRACE"]
    broker --> entry["entrypoint.sh → runtime.py entrypoint<br/>root account and loader setup"]
    entry --> state["init-state.sh → StateInitializer<br/>validate binds; seed SHARE once;<br/>run stock S12populateshare; link /userdata"]
    state --> drop["Private runtime and session metadata<br/>connect Wayland socket; setpriv to PUID/PGID"]
    drop --> session["session.sh → runtime.py session<br/>Xauthority cookie; authenticated Xwayland :0;<br/>wait for X and set primary RandR output"]
    session --> services["Session D-Bus, Openbox and stock hotkeygen daemon<br/>wait for bus and reload handler;<br/>select default ES context"]
    services --> frontend["Image Cmd: frontend.sh → runtime.py frontend<br/>supervise windowed EmulationStation;<br/>handle restart, suspend and shutdown flags"]
    frontend --> es["Stock EmulationStation"]
  end
  inject --> broker
  inject -->|"Wayland, GPU and Pulse audio"| session
  home -->|"automatic /home/retro bind"| state
  library -->|"read-only roms and bios binds"| state

  subgraph stock["Unchanged stock per-game path"]
    es -->|"stock system launch command"| config["emulatorlauncher / configgen<br/>load game and controller settings;<br/>select stock generator"]
    config --> prepare["Stock generator prepares emulator config and command<br/>stock evmapy mappings and hotkeygen context"]
    prepare --> emulator["Stock configgen starts emulator"]
    emulator -->|"process exits"| cleanup["Restore default hotkeygen context;<br/>stop and clear evmapy; gameStop scripts;<br/>restore changed resolution and mouse state"]
    cleanup -->|"launcher returns"| es
  end

  session -->|"X11 input and display"| emulator
  session -->|"X11 input and display"| es
```

Before ES starts, the adapter builds the loader cache and sets the session resolution in disposable `/boot/batocera-boot.conf`. Session setup separates NVIDIA bridge/application environments, selects architecture-specific CUDA preloads, normalizes ALSA/Pulse routing and forces SDL/Qt applications onto X11. Emulator children inherit that setup; it is not an added per-game hook.

`runtime.py hotkeys` runs the stock daemon through a narrow startup subclass that ignores only `FileNotFoundError` for unforwarded event nodes. It does not replace the stock executable or change mappings, contexts or action handling.

The root supervisor stays outside that launch path. Below, solid arrows carry ordinary input and dotted arrows show its added discovery, device publication and X11 forwarding. The stock per-game context changes above select hotkeygen's active mapping.

```mermaid
flowchart TB
  pad["Moonlight → Wolf virtual controller<br/>app-visible /dev/input/event*"] --> evmapy["Stock evmapy<br/>stock/user key files + ES mapping"]
  evmapy --> shortcut["Stock shortcut uinput device"]
  shortcut --> hotkeys["Stock hotkeygen<br/>mapping + active ES or emulator context"]
  hotkeys --> final["Final uinput device<br/>batocera hotkeys"]
  hotkeys -->|"context chooses command"| command["Stock command action"]
  broker["input.legacy.Broker<br/>legacy root supervisor"]
  discover["UI_GET_SYSNAME + sysfs event identity<br/>create missing app-local event node;<br/>track producer lifetime"]
  broker -.->|"discover descendant uinput FDs"| discover
  shortcut -.->|"make visible; no X11 relay"| discover
  final -.->|"discover final producer"| discover
  discover -.->|"verified pidfd SIGHUP reload"| hotkeys
  discover -.-> metadata["Final device only: input/udev.py<br/>stock classification + app-local udev metadata"]
  metadata -.-> native["Native emulator input consumers"]
  discover -.->|"final event FD only, SCM_RIGHTS"| worker["input_worker.py drops to app UID/GID<br/>authenticate with session Xauthority"]
  final -.->|"final events only"| worker
  worker -.-> xtest["input/xtest.py<br/>XTEST keys and relative pointer;<br/>release owned holds on source loss"]
  xtest -.-> display["Session Xwayland :0<br/>ES and emulator X11 consumers"]
  final -->|"kernel events where visible"| native
  pad -->|"ordinary controller input"| game["Emulator"]
  native --> game
  command -->|"configured action"| game
```

The input supervisor does not interpose between configgen and an emulator: it discovers new devices from descendants while stock launch and cleanup run normally, without hardcoding Guide combinations. Separately, the project-owned [DuckStation wrappers](docs/standards/batocera.md#duckstation-visual-selection-example) apply scoped settings after unchanged stock configgen. Native input depends on the emulator's backend; an emulator need not consume both native and X11 events.

DuckStation keeps the 43.1 X11/OpenGL visual correction. The v44 stock-selected native Qt Wayland path does not invoke that X11-only correction or force xcb; Vulkan remains independently checked without GL discovery. The [PSX smoke procedure](tests/README.md#duckstation-exit-smoke) explains disposable fixture settings, read-only firmware selection and the still-required normal-image acceptance.

Xbox360's43.1 route and44's selected Wine `xenia`/`xenia-canary` backends first run the [Winebus readiness guard](docs/standards/batocera.md#wine-prefix-initialization-and-controller-readiness), then the unchanged stock launcher. V44's native Edge default retains its stock command without checking an unused Wine prefix; backend choice and original frontend arguments remain stock-owned. The guard initializes an absent prefix once, checks existing setup without requiring a connected controller, and refuses incomplete existing prefixes rather than automatically repairing them. Modified/conflicting user commands or emulator lists are preserved. See [current application state](docs/current/app.md#xenia-winebus-readiness) for image and deployment status.

The opt-in44 `xbox360-xenia-canary` native case requires separate fresh and
same-prefix cold sessions, real Windows raw/mapped input samples, independently
reviewed guest response, ordinary stock exit and both cleanup barriers. Its
[procedure and limits](tests/README.md#selected44-canary-native-investigation)
describe the bounded Win32 observer pump and local `review --review-case
xbox360-xenia-canary` operation. Source-overlay experiments, first-use setup
and observer recognition are not normal-image or physical-controller
qualification.

### Startup-selected project diagnostics

Set `GOW_DEBUG=1` in the application container environment before starting a
fresh Batocera session to enable project diagnostics. Missing `GOW_DEBUG` or
`GOW_DEBUG=0` disables them. Only those exact values are accepted; malformed
values refuse startup with an actionable error. Reconnecting Moonlight or
restarting only EmulationStation does not select a new policy. No shared Wolf
restart is needed.

Maintained SDK/session settings use `GOW_DEBUG` from the explicitly selected
environment file or exported environment. Direct `NativeConfig` callers select
`debug="0"` or `debug="1"` and otherwise remain off. Native pytest accepts
`--native-debug 0|1` as an explicit settings override. The integration selector
CLI instead supplies its default `--debug on` or explicit `--debug off` value;
ordinary/session malformed-value validation is unchanged. Selection is frozen
before preparation and propagated through normal startup; input requires the
observed effective container environment to match.

Startup, DuckStation and Winebus emit newline-delimited JSON through their
existing stderr channel. Each writer attempts at most32 events,512 bytes per
event and8KiB total. Events contain allowlisted decisions, safe error classes,
the actor PID and the container PID-namespace inode when readable. They do not
contain raw arguments, environments, media paths or child output. Events use
a nonblocking Linux splice for inherited pipes and a nonblocking send for
the local Unix stream socket used by the v44 stock launcher. Neither reopens
stderr, changes its flags or permissions, or passes an extra descriptor
through the stock launcher. Full, broken or unsupported sinks (including
regular files, terminals and network sockets) disable optional events. There
is no blocking fallback, retry or helper service.
Ordinary errors keep their existing stderr behavior. Container logs remain
operator-controlled; raw child diagnostics require separate private evidence
handling.

This flag changes observation only, not stock verbosity, renderer/platform
selection, configuration, input, recovery, deadlines or process supervision.
Ordinary errors remain available with debug off. Both selections passed
focused [packaged debug-off/on checks](docs/completed/specs/optional-image-debug/tickets/03-project-debug.md)
with matching scenario requirements. Those checks do not establish that older
published images include this code.

## Local image build

Ordinary builds require the corresponding [verified stock base](#local-verified-stock-bases).
They preserve the normal startup configuration and compose ordered stock,
dependency, compiled-support and project layers. Both supported selections
have verified project-only reuse and packaged smoke in
[ticket 08](docs/completed/specs/optional-image-debug/tickets/08-additive-image-layers.md).
See the [completed integration workflow](docs/completed/specs/optional-image-debug/completion.md#verification)
for full packaged runtime results on the exact builds. Neither result measures
build speed or changes the published application images.

```mermaid
flowchart TD
  base["Exact selected local stock base<br/>Retained physical layers and stock/SHARE proof"]
  nix["Pinned Nix realization<br/>Actual outputs and complete requisites"]
  support["Declared compiler inputs and toolchain<br/>Canary and Windows SDL PEs, selected native support"]
  source["Shared runtime-input manifest<br/>Current Python, launchers, assets and scenarios"]
  deps["Dependency TAR<br/>Reuse unchanged selected Nix outputs"]
  compiled["Compiled-support TAR<br/>Reuse unchanged declared inputs and toolchain"]
  project["Fresh project TAR<br/>Preserve seed/generated/compiled placement"]
  admit["Admit every added TAR<br/>Protect stock paths, links and exact parent metadata"]
  load["Stream retained base plus admitted additions to Docker load<br/>Normal startup.py -- entrypoint.sh ENTRYPOINT"]
  verify["Inspect actual immutable config and ordered RootFS<br/>Bind protected-base proof and admitted additions"]
  promote["Fsync per-image evidence and current project artifact<br/>Atomically promote build-manifest.json"]
  base --> admit
  nix --> deps --> admit
  support --> compiled --> admit
  source --> project --> admit
  admit --> load --> verify --> promote
```

Base creation alone checks official input bytes, extracts complete stock and
compares its saved stock/boot/SHARE payload and metadata. A project-only build
does not repeat extraction, full stock comparison, hashing or stock export.
Retained physical stock archives are still streamed during Docker load; this
does not make image delivery incremental.

The dependency selection records actual Nix output/requisite paths, compiler
provenance and bounded source/legal inputs. Changed producer inputs invalidate
the affected outputs without a project fingerprint service. Compatible existing
compiler exports can be supplied with `--windows-support DIRECTORY` and
`--parent-support DIRECTORY`; ordinary packaging validates them against declared
inputs and retains their build/legal companions. These are compiler products,
not runtime executable mounts. `--builder-image sha256:CONFIG_ID` reuses an
explicitly provisioned local toolchain instead of provisioning another builder.

All layers preserve numeric ownership, modes, timestamps, links and applicable
ACL/xattrs. Added layers may contain only declared Nix/runtime additions and
unchanged necessary parent directories. Admission rejects protected overwrites,
whiteouts, masking and unsafe paths or link traversal. SHARE remains the
base-provided `/opt/gow-full-x86/stock-share.tar` until runtime initialization;
packaging never duplicates it or flattens it into `/userdata`.

Every build uses a fresh attempt and build ID. The canonical
`output/gow-full-x86/build-manifest.json` selects only the durably promoted image.
It retains base, dependency, composition and preservation records with the exact
image's `evidence_root`. The current final artifact is the changing project TAR,
not another complete merged-root TAR. Recovery also requires its recorded
selected base/dependency/compiled layers, or the exact resident Docker image.
Archive availability is separate from image validity.
The last verified artifact for the other profile remains a working input across
canonical rollover; older superseded payloads are not kept as recovery copies
by default.

A failed replacement preserves the previous image, current artifact and
evidence. A metadata or retention error after promotion returns nonzero while
preserving the usable selected image. Availability reports may then be stale.
Automatic output retention keeps selected reusable dependencies, retires only
proven-owned unused payloads and never deletes Docker images or operator data.
Unknown ownership/use or deletion failure defers retirement rather than
authorizing pruning.

Publication and qualification follow exact per-image evidence, including after
another profile becomes current. They do not compare today's worktree with an
older image or infer runtime success from composition proof. Build, native,
publication and deployment authorization remain separate.

The builder receives only declared read-only project mounts, never `.env`,
`.git`, host virtualenvs or media. Final images contain stock userspace plus
additions, not a Debian root or compiler. The exact upstream binary revision of44
remains unknown. Ordinary image construction uses metadata-preserving Docker
loading, not Dockerfile `ADD`.

### Local verified stock bases

Base-only creation uses the selected official compressed input and an already
provisioned, exact local builder image. It does not build dependencies, package
project runtime, push a registry image or change the application build selection.
For an explicitly admitted local build:

```sh
uv run --frozen --no-sync batocera-gow-build --stock-base \
  --profile batocera-v43.1-generic \
  --input-image cache/batocera-x86_64-43.1-20260529.img.gz \
  --builder-image sha256:YOUR_PROVISIONED_BUILDER_CONFIG_ID
```

Use `--profile batocera-v44-v3` and that selection's official input for44.
An existing `--input-image` is checksum-verified without copying it. If the
default cache input is absent, base-only downloading requires a positive finite
server length, admits the actual cache and report filesystems, and enforces that
compressed-byte ceiling while writing. Unknown length/quota/inodes refuse before
the payload request. Existing partial downloads are retained, not overwritten
or automatically resumed; recover them explicitly or select a complete input
with `--input-image`. Ordinary application downloads are unchanged.
The command discovers the selected local daemon's real temporary directory,
including `DOCKER_TMPDIR`, Docker data root and any separate image store. An
operator-supplied path or filesystem-type claim cannot establish that identity.
Unknown paths, quotas, writer identities, bytes or inode allowances refuse.
The builder checks its own consuming output mount before disk, FAT and expanded
stock/SHARE allocation; existing byte bounds remain lower bounds. Load admission
groups actual shared filesystems and preserves the five-payload plus1GiB floor
on each distinct consumer. Saved-image verification rechecks its remaining
growth after load. Shared storage reserves apply as well. A small compressed
input is not a phase-peak measurement. Capacity refusal grants no image,
archive, recovery or cache cleanup authority.

For an explicitly selected interrupted base build, add
`--stock-base-assembly PATH_TO_ITS_COMPLETED_ASSEMBLY` to reuse its complete
original extraction references. The path must be canonical, non-symlinked and
within a recognized owned build generation. Its selection, official input,
extraction/inventory contract and complete stock/SHARE archives must match.
Missing, foreign, partial or incompatible references refuse before new layers.
This option never selects the newest attempt or reuses failed packaging proof.
It still creates current-format physical layers and performs the complete
loaded/saved-image comparison. Original references mount read-only.

The base contains complete stock userspace and boot content, plus complete
SHARE at `/opt/gow-full-x86/stock-share.tar`. It contains no project startup,
Nix closure or compiled helpers. Stock files split only at archive-member
boundaries into physical layers of at most9,000,000,000 uncompressed bytes.
Original PAX metadata and directory entries survive splitting. Each stock layer
places directories before its children, allowing extraction to restore their
metadata after deferred symlinks. Final saved-image verification compares
original stock bytes, ownership, links, ACL/xattrs and complete SHARE metadata.
An indivisible oversized file refuses, never truncates.
The size bound leaves room below GHCR's10GB compressed-layer limit. No upload
timing or publication is established by a local load.

`output/gow-full-x86/stock-bases/PROFILE/base-selection.json` selects the exact
local image ID and ordered layers, official input, assembly format and retained
verification/assembly/inventory records. Verification also retains the exact
saved configuration bytes in `verification/image-config.json`, not a rebuilt
approximation of that configuration. A mutable tag is only a locator.
Unchanged exact resident bases reuse preservation proof; changed official input
or assembly format requires fresh base creation. Corrupt or unavailable evidence
refuses instead of triggering an automatic repair. Retained physical layer
archives, exact saved configuration, inventories and proof have recovery roles.
Do not delete them by prefix or treat a mutable tag as recovery. Original
extraction archives remain comparison references through full verification.
Afterward their owning guarded lifecycle may retire those duplicates while
preserving the verified image and its physical layers/configuration/proof.
An explicit assembly-recovery request refuses references already retired;
ordinary unchanged-base proof reuse does not reconstruct them.

Both official selections now have verified local bases and observed exact-base
proof reuse. [Ticket07](docs/completed/specs/optional-image-debug/tickets/07-verified-stock-bases.md)
records the base load/save proof. Ordinary builds of both profiles use those
bases without redoing that comparison. Local base verification does not
establish registry publication or application runtime acceptance.

## License

Original project contributions are licensed under [LGPL-3.0-only](LICENSE), except the new native parent-pointer input library and its build script, which use [LGPL-2.1-or-later](build-assets/native-parent-input/NOTICE). The library has [build and replacement instructions](build-assets/native-parent-input/BUILDING); this exception does not relicense existing project code. Image builds include the project license at `/opt/gow-full-x86/LICENSE`. Third-party code, assets and bundled components retain their own licenses and notices.

Packaging retains the complete stock payload, including upstream notices, and adds the project license without relicensing stock components. Redistribution still requires satisfying each bundled component's license, including applicable source-offer/source-availability obligations. A preservation pass checks bytes and metadata, not legal clearance to redistribute.

[SOURCE.md](SOURCE.md) provides the published v44 image's source, patches and build directions, including the added Nix closure and the accepted unknown upstream binary-build revision. It does not create a new written source offer or claim bit-identical rebuilding.
