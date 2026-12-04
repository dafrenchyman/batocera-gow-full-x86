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

Run commands from an independent Git checkout. Downloads stay under `cache/`; builds, manifests and diagnostics stay under `output/`. Normal builds automatically retire only proven-owned, unused output payloads. Docker images, input caches, Nix storage and remote resources remain outside that policy; do not prune unrelated resources or interrupt their users.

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
uv run batocera-gow-native plan --tier regression
```

`uv sync` installs the application and its host/development dependencies from `pyproject.toml` and `uv.lock`. Python source lives in `src/batocera_gow/`; build inputs and runtime assets live in `build-assets/`. Commands that consume project inputs accept `--project-root`, defaulting to the current directory.

Build from a clean committed checkout, then inspect the publication plan:

```sh
scripts/build-image.sh
scripts/publish-ghcr.sh --dry-run
```

To build and publish current declared inputs without committing them, select working-tree mode explicitly on both commands:

```sh
scripts/build-image.sh --working-tree
scripts/publish-ghcr.sh --working-tree --dry-run
# After reviewing the plan, upload the same verified image:
scripts/publish-ghcr.sh --working-tree
```

The default build and publication require committed-source mode; use `--working-tree` for uncommitted development builds. New immutable names are `<profile>-build-<build_id>`, with a fresh build ID for each attempt. Profiles are `batocera-v43.1-generic` and `batocera-v44-v3`. Records identify the actual Docker image and optional Git revision without hashing project source, runtime files or reports. Later worktree edits do not change a built image or force a new experimental build. Existing deployed references remain untouched. Both build modes verify the official input image and preserve stock content and metadata.

Select an input explicitly with `scripts/build-image.sh --working-tree --profile batocera-v44-v3`. The default profile remains `batocera-v43.1-generic`. `--input-image cache/path/to/image.img.gz` reuses an existing compressed input without copying it, but still checks both pinned digests. It does not override the selected release. Host development/tests use Python3.14; the builder keeps3.12.8 and final images use untouched stock Python3.12 or3.14.5. Shared source and type checks retain3.12 compatibility.

Both supported session backends supply the immutable producer receipt's nominal rate as an absent `global.retroarch.video_refresh_rate` default before applications start. Legacy43 applies the same installer after output selection and before starting its private bus/window manager;44 applies it before the native application session. It updates only an unchanged project-owned key, preserves user policy and refuses unsafe direct timing conflicts in reused generated configuration. Existing stock scopes, explicit configfiles and appendconfigs retain precedence. Native evidence remains image-bound: [ticket09](docs/completed/specs/batocera-v44-upgrade/tickets/09-v44-qualification.md) records the accepted44 baseline, while [ticket10](docs/completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md) tracks corrected-source43/affected44 qualification; the new legacy startup path is not yet native-qualified.

For an authorized stock-LabWC frontend rendering diagnostic, use
`batocera-gow-native run --tier frontend-smoke --frontend-scope display` with
the normal exact-image and target/root authorization arguments. The default
`--frontend-scope full` retains the authenticated one-cycle keyboard diagnostic
and seven captures. `display` runs the existing keyboard-optional observer:
fresh frontend, Wayland and X11 NoCore menus, then the same returned frontend,
with four ordered captures and unchanged identity, integrity and cleanup gates.
It does not inject the menu-opening keyboard challenge. Reports label keyboard
`not-run` and cannot pass the full frontend/receiver or regression gate.
Display scope requires `stock-labwc`; legacy selection refuses it before native
effects. Receiver and emulator qualification are unchanged. This selector does
not make an old image current or transfer historical keyboard proof to a fresh run.

MrBoom coverage uses `--tier mrboom-smoke`. Its default display follows the
immutable selected build: X11 for43.1's Xwayland/Openbox backend and Wayland for44's
stock LabWC backend. Explicit `--mrboom-display wayland` and `--mrboom-display x11`
remain available on44;43.1 refuses an explicit Wayland route before native effects.
Maintained preparation and the installed qualifier use the same selected default.
MrBoom uses shipped core/content, not private ROM or BIOS mounts; other cases
retain their content prerequisites.
Each backend needs its own exact-current-image run with normal native
authorization. Machine success retains four unreviewed title/menu/return frames
and cannot qualify the interaction by changed hashes alone. The local
`review --review-case mrboom-mrboom` operation records explicit judgments over
those retained bytes. The installed qualifier's explicit `--resume-review` and
repeatable `--reviewed-native` mode consumes reviewed case reports without
replaying checks or changing raw reports.
See the [native testing procedure](tests/README.md) for arguments and evidence limits.
Derived review evidence depends on retaining the original evidence directories at
their recorded absolute local paths; protect them from experimental cleanup.
This source path has no new-image/native qualification until ticket05 records
the corresponding build, reviewed captures, observed exit and cleanup.

The Bash helpers locate the checkout from their own paths, change to its root and invoke the installed Python commands with `uv run --locked` and an explicit `--project-root`. They work from another directory when invoked by their absolute paths. Arguments, including `--help`, pass through to Python; the helpers do not parse environment files or duplicate build/publication logic. On NixOS, keep the `UV_PYTHON` and `UV_PYTHON_DOWNLOADS` settings above exported when invoking them.

For publication, install GitHub CLI and sign in with `gh auth login` using an account allowed to push the GHCR package and a token with `write:packages` permission. `scripts/publish-ghcr.sh` selects GitHub authentication explicitly. Use `scripts/publish-ghcr.sh --no-github-auth` to use existing Docker credentials instead. `--dry-run` does not authenticate or mutate the registry, so it needs no credentials. For the committed upload, run `scripts/publish-ghcr.sh` without `--dry-run`.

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

Building never uploads, deploys or deletes Docker images. It does retire unused generated output archives after durable replacement, and consumed or failed-attempt intermediates. Publication uploads the verified image and updates registry tags; it does not qualify the image, prepare a target, register an app or restart Wolf. Run qualification and deployment separately with their explicit authorization.

Host configuration comes from command-line options, exported environment, an explicitly selected `--env-file`, then defaults, in that order. There is no automatic dotenv discovery. Use [example.env](example.env) as a template and keep private settings in the ignored `.env`.

To inspect configured media mounts without SSH:

```sh
uv run batocera-gow-media --env-file .env mounts
```

### Qualify an explicitly built image

`batocera-gow-qualify` runs local tests and the independent 80% application-line coverage gate, checks the packaged runtime, then runs native Wolf checks. It requires a current verified build and explicit authorization for the target and shared resource root. It does not build, publish, register an app or restart Wolf.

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

## Local checks

Default `uv run pytest` selects unit and local integration tests. Builder, packaged-runtime and live-Wolf tests require separate prerequisites and explicit selection. See the [testing guide](tests/README.md) for commands and coverage acceptance.

Run the configured formatting, lint, type and secret checks separately:

```sh
uv run --frozen --no-sync pre-commit run --all-files
```

Hooks can apply formatting and safe fixes. Review their changes. They do not run tests, build images or contact Wolf; initial tool setup can download dependencies. System-tool prerequisites are listed in the [tooling guide](docs/current/tooling.md#local-hook-setup-and-executable-supply). Running checks does not install commit hooks, and `--all-files` omits untracked files.

Review secret findings privately. Do not regenerate `.secrets.baseline` just to silence a finding. A passing secret check is not a history scan or a guarantee that no secrets exist.

## Wolf activation and QA

Set `BATOCERA_GOW_SSH_TARGET` to an OpenSSH alias or a destination such as `tester@192.0.2.10`. `BATOCERA_GOW_SSH_IDENTITY_FILE` is optional; otherwise OpenSSH uses its normal configuration and agent. SSH uses batch mode and strict host-key checking. Private dotenv files and keys are not copied to the target.

Registration manages `Batocera full x86 experiment` under profile `User`, with runner `WolfExperimental`. It refuses activation while a session, lobby or app runner is active, or if the idle query fails. Registration restarts `wolf-wolf-1`; a new session can still race the final idle check. Preserve unrelated apps and persistent homes.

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
    broker["Image ENTRYPOINT: startup.py<br/>legacy selection → legacy_input.Broker<br/>outer root supervisor; launcher grants SYS_PTRACE"]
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
  broker["legacy_input.Broker<br/>legacy root supervisor"]
  discover["UI_GET_SYSNAME + sysfs event identity<br/>create missing app-local event node;<br/>track producer lifetime"]
  broker -.->|"discover descendant uinput FDs"| discover
  shortcut -.->|"make visible; no X11 relay"| discover
  final -.->|"discover final producer"| discover
  discover -.->|"verified pidfd SIGHUP reload"| hotkeys
  discover -.-> metadata["Final device only: udev_input.py<br/>stock classification + app-local udev metadata"]
  metadata -.-> native["Native emulator input consumers"]
  discover -.->|"final event FD only, SCM_RIGHTS"| worker["input_worker.py drops to app UID/GID<br/>authenticate with session Xauthority"]
  final -.->|"final events only"| worker
  worker -.-> xtest["x11_input.py<br/>XTEST keys and relative pointer;<br/>release owned holds on source loss"]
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

## Local image build

`batocera-gow-build` invokes `batocera_gow.host.build`. Workspace symbols below are `O = output/gow-full-x86`, `T = O/attempt-<attempt_id>`, `A = the attempt's assembly workspace` and `P = its packaging workspace`. Every invocation uses fresh staging. `TAG` includes profile and the unique build ID, not a source fingerprint. Nothing in this diagram deploys or changes Wolf.

Arrows show build dependencies. The host build runs the steps sequentially.

```mermaid
flowchart TD
  start["batocera-gow-build<br/>Default: clean committed checkout<br/>--working-tree: allow uncommitted development inputs<br/>Fresh build ID; no source hashing"]
  pin["Selected build-assets/release*.json pins official input<br/>release, CPU variant, display integration and both compressed digests"]
  download["Reuse explicitly supplied cache or curl to .img.gz.partial<br/>Verify pinned MD5 and SHA-256"]
  tools["Resolve debian:trixie to RepoDigest<br/>Build build-assets/builder.Dockerfile<br/>Stock-aligned project Python in isolated /opt/batocera-gow venv<br/>OS interpreter unchanged; record digest and packages"]
  start --> pin --> download
  start --> tools

  subgraph stock["Stock extraction in network-disabled builder; A mounted at /work"]
    disk["Read-only image mount at /inputs/release.img.gz<br/>Recheck MD5/SHA-256; decompress to A/release.img"]
    gpt["Validate GPT bounds, types and overlaps<br/>Require FAT boot + ext4 SHARE<br/>A/partitions.json"]
    fat["mcopy entire FAT partition → A/fat/"]
    layers["unsquashfs both complete roots<br/>A/fat/boot/rufomaculata → A/rufomaculata/<br/>A/fat/boot/batocera → A/batocera/"]
    merge["Reject non-directory collisions<br/>rsync -aHAX --numeric-ids, secondary then main<br/>Merge into A/root/<br/>Reject existing /nix or /opt/gow-full-x86"]
    boot["Copy entire A/fat/ → A/root/boot/<br/>Includes /boot/boot/batocera and rufomaculata<br/>Require /boot absent or an empty real directory"]
    root["Inventory every stock path → A/stock-manifest.json<br/>Archive complete tree → A/stock-root.tar<br/>Keep stock libraries, configgen and init files"]
    share["Read-only guestfish export of ext4 SHARE<br/>A/stock-share.tar<br/>Full seed inventory → A/share-manifest.json"]
    assembly["A/assembly-manifest.json: official input and stock metadata<br/>Retain original stock/SHARE archives through image verification<br/>Remove extracted trees"]
    disk --> gpt --> fat --> layers --> merge --> boot --> root
    gpt --> share
    root --> assembly
    share --> assembly
  end
  download --> disk
  tools --> disk

  subgraph bridge["Additive display closure"]
    nix["build-assets/bridge.nix pins nixpkgs commit<br/>Realize Xwayland, xauth, util-linux and Mesa"]
    closure["Query complete transitive Nix requisites<br/>Archive actual nix/store paths → T/bridge.tar<br/>T/bridge-manifest.json: outputs and size"]
    env["T/bridge.env records exact /nix/store<br/>executable and driver directory paths<br/>GOW_XWAYLAND, GOW_XAUTH, GOW_SETPRIV,<br/>GOW_MESA_DRIVERS"]
    nix --> closure --> env
  end
  start --> nix
  closure -->|"closure size feeds storage bounds"| disk
  runtime["Stage required batocera_gow runtime package and build-assets/runtime assets → T/runtime/<br/>Exclude host/builder modules, venv and bytecode<br/>Copy T/bridge.env → T/runtime/bridge.env"]
  start --> runtime
  env --> runtime

  subgraph package["Packaging in network-disabled builder; P mounted at /work"]
    restore["Extract A/stock-root.tar → P/root/<br/>Compare original TAR bytes, stock metadata and hardlinks"]
    addnix["Require bridge entries under nix/store/<br/>Extract T/bridge.tar → P/root/<br/>Result: P/root/nix/store/... → /nix/store/..."]
    addruntime["rsync T/runtime/ → P/root/opt/gow-full-x86/<br/>Includes startup and input transport helpers<br/>Set root:root; remove group/other writes and ACLs<br/>Copy A/stock-share.tar there, mode 0644"]
    gate["Restore stock directory owner, mode and mtime<br/>Compare every stock path again<br/>Only isolated /opt and /nix additions allowed"]
    archive["P/final-root.tar: complete merged root<br/>Numeric owners, ACLs, xattrs and mtimes<br/>P/package-manifest.json: official input, paths and preservation result"]
    restore --> addnix --> addruntime --> gate --> archive
  end
  assembly --> restore
  closure --> addnix
  runtime --> addruntime
  share --> addruntime

  load["ImagePackager streams Docker-save format to docker load<br/>One exact layer: final-root.tar<br/>Candidate image tag uses TAG<br/>ENTRYPOINT: python3 startup.py -- entrypoint.sh<br/>Cmd: frontend.sh, all under /opt/gow-full-x86"]
  verify["docker image save → T/verification-*/image-save.tar<br/>Require one layer; unpack and compare original stock TAR bytes<br/>Check type, owner, mode, mtime, xattrs/ACLs,<br/>links, devices, seed bytes and allowed additions<br/>Record inventory-verification.json; remove staging"]
  local["Verify build selection and actual Docker image<br/>Refuse an existing different image under this build tag<br/>Fsync payload and evidence; atomically replace O/build-manifest.json<br/>Record exact image ID and project-relative evidence_root"]
  retire["Retire superseded unused output archives<br/>Keep compact per-image evidence and exact Docker images<br/>O/retention-report.json separates completion from deferral"]
  archive --> load --> verify --> local --> retire
```

The final image contains extracted userspace, not a directly booted disk or a Debian root. SHARE remains `/opt/gow-full-x86/stock-share.tar` until first runtime initialization; the build does not flatten it into `/userdata`. The runtime diagram shows that initialization.

Runtime ownership normalization applies only to the added `/opt/gow-full-x86` tree. Stock metadata remains subject to complete inventory comparison. Every attempt reconstructs fresh stages from the verified official download; it does not authorize reuse through project-file or archive hashes.

The original `stock-root.tar` and `stock-share.tar` remain available until the saved Docker image passes direct stock-byte and metadata comparison. They are the bounded reference for that attempt, not a permanent duplicate stock-tree cache. Build records identify the unique attempt and actual image; native experiments and publication do not compare current worktree contents to an older build.

`O/build-manifest.json` selects the last successfully verified, durably promoted image, never the newest directory or mtime. A failed replacement preserves the prior selection, its archive if available, compact evidence and Docker image; it discards only its own proven-unused partial payloads. An output lock refuses competing builds. Peak-space admission still permits the old good archive and unverified replacement to coexist.

Local immutable tags are checked against Docker. An existing different image refuses replacement; failed tag visibility is not absence. After durable promotion, a retention or metadata-write error exits nonzero with an explicit promoted-image warning. The selected image remains usable, but retention and availability reports may be stale and must not be treated as complete cleanup.

The selected record's `evidence_root` locates its stock inventory, staged runtime, build record and saved-image preservation report. Before supersession, `O/images/<image-config-sha256>.json` indexes that image's retained evidence. Consumers follow this selection rather than assume legacy `O/runtime` or `O/stock-manifest.json` belongs to it. Publication accepts an explicit `--build-manifest`; qualification/native defaults derive matching stock/runtime paths from that selected record. Explicit native/publication authorization remains required; today's worktree is not an image-freshness gate.

Archive paths describe an artifact, not continuing availability. Consult `O/retention-report.json` and each generation's `artifact-availability.json`. A valid promoted build can report deferred retention: active processes, mappings, mounts, loop backing files, running/stopped container binds, incomplete visibility, unknown ownership, symlinks or deletion errors preserve affected payloads. Never stop those users to make the count pass. Deliberately absent historical archives remain absent; the exact surviving Docker image is reusable, not a reason to recreate a giant archive cache.

The same guards apply to failed candidates. An `unknown use: read-only subprocess unavailable or timed out` disposition means inspection did not establish non-use. Build failure alone is not authority to delete that TAR or bypass the reference check.

Docker's context allowlist and builder read-only mounts expose only declared source, build assets, test assets and manifests, never checkout `.env`, `.git` or caches. Explicit host settings are not image/build-context inputs.

Both compressed digests are pinned and verified; the build does not fetch `checksum_url`. The exact upstream build revision of the44 binary is unknown and stays null in provenance. A release-source tag is not a binary build identity. Nixpkgs remains commit-pinned. The builder resolves Debian's tag per invocation and records packages. Final images use Docker-save loading, not Dockerfile `ADD`.

## License

Original project contributions are licensed under [LGPL-3.0-only](LICENSE), except the new native parent-pointer input library and its build script, which use [LGPL-2.1-or-later](build-assets/native-parent-input/NOTICE). The library has [build and replacement instructions](build-assets/native-parent-input/BUILDING); this exception does not relicense existing project code. Image builds include the project license at `/opt/gow-full-x86/LICENSE`. Third-party code, assets and bundled components retain their own licenses and notices.

Packaging retains the complete stock payload, including upstream notices, and adds the project license without relicensing stock components. Redistribution still requires satisfying each bundled component's license, including applicable source-offer/source-availability obligations. A preservation pass checks bytes and metadata, not legal clearance to redistribute.

[SOURCE.md](SOURCE.md) provides the published v44 image's source, patches and build directions, including the added Nix closure and the accepted unknown upstream binary-build revision. It does not create a new written source offer or claim bit-identical rebuilding.
