# Research: configured Wolf host compatibility

## Question

Does the configured Wolf execution host support x86-64-v3, and which GPU, driver and Wolf image must a later session experiment qualify?

## Context

The [owning exploration](../explore.md) authorizes read-only CPU/GPU/environment inspection, but no remote writes, applications, containers, builds, userdata changes or service interruption. [Packaged display research](packaged-display.md) separately verifies the downloaded stock input. [Session contracts](session-contracts.md) compares candidate architectures using source evidence.

## Method

Resolved the explicitly selected `.env` through existing `HostSettings.resolve(env_file=Path('.env')).ssh().argv()` using the installed project interpreter. Did not print the SSH destination, identity or other settings. Used batch-mode OpenSSH with strict host-key checking and finite deadlines. Sent an ephemeral stdlib Python program over stdin. It read `/proc/cpuinfo`, selected DRM sysfs identity files, the active Python process's loader mapping, and narrowly filtered Docker inspection data. It ran read-only `nvidia-smi` and the host's existing loader with `--help`. No Docker exec, container creation, application launch, production config or userdata read, remote file write, install or service change occurred.

Separately used local `unsquashfs -cat` to inspect four actual stock hotkey Python files as text, without importing or executing them. This remains within authorized local image inspection.

## Evidence

### Effective CPU and OS support

- The configured execution environment is x86_64. Guest-visible capabilities, rather than the physical host's model or topology, determine compatibility.
- All inspected logical processors expose the Linux flag equivalents checked for v2/v3 additions, including AVX, AVX2, BMI1/2, F16C, FMA, MOVBE, LZCNT through `abm`, and XSAVE.
- The actual mapped Nix glibc 2.40 loader reports `x86-64-v3 (supported, searched)`, as well as v2 and v4. This supplies effective loader/OS support evidence beyond CPU marketing names or AVX2 alone. It does not execute or qualify Batocera binaries.
- Initial `/lib64/ld-linux-x86-64.so.2 --help` encountered NixOS's generic-loader stub. The actual loader was located through `/proc/self/maps` and queried instead; no interpreter substitution or host configuration change occurred.

### GPU and installed Wolf identity

- `nvidia-smi` reports NVIDIA GeForce RTX 3090 with driver `570.195.03`.
- `/dev/dri/renderD128` and `card1` identify NVIDIA vendor `0x10de`, device `0x2204`. `card0` identifies a separate `0x1234:0x1111` device. Selecting an arbitrary first DRM card would be incorrect.
- The inspected Wolf instance selects `ghcr.io/games-on-whales/wolf:sha-ee27103`, image ID `sha256:efa8279bf74023e5ba388e31cc1eaddc4916a4eb4a693a31ab113d276b352b42`. This is the initial inspection's image identity, not a claim about the current deployment.
- Filtered Wolf environment reports `XDG_RUNTIME_DIR=/tmp/sockets` and `WOLF_RENDER_NODE=/dev/dri/renderD128`. Its inspected runtime is `runc`, with DRM, NVIDIA, uinput and uhid device mappings.
- The installed image identity differs from the Wolf beta source examined in session-contracts research. Do not apply that source's exact protocol list to this installed binary without reconciling provenance or observing a separately authorized disposable session. No live Wayland protocol enumeration was attempted because that would connect a client outside this read-only host-inspection scope.

Only allowlisted environment fields were inspected; full container environments/configuration were not saved.

### Actual stock hotkey startup API

Read from the already verified stock `boot/batocera` layer:

- `/usr/bin/hotkeygen` is a 217-byte Python entry point importing `main` from `hotkeygen.hotkeygen`; it does not define the daemon class expected by local `runpy.run_path` integration.
- `hotkeygen/hotkeygen.py` awaits `Daemon(permanent=args.permanent, debug=args.debug).run()` and dispatches through `uvloop.run`.
- `hotkeygen/daemon.py` defines required keyword-only `debug` and `permanent` fields and an `async def run` method.
- `batocera_common/dbus/bus.py` defaults its bus type to `BusType.SYSTEM`.

These observations confirm the startup-API mismatch identified from release source. They do not establish a complete replacement system-bus/service contract or observed startup failure. No stock code ran.

## Findings

The configured execution environment has effective x86-64-v3 support according to its actual glibc loader. CPU compatibility is no longer an unresolved planning prerequisite for this target, while per-image runtime compatibility remains untested.

The GPU target is RTX 3090 on NVIDIA 570.195.03. No nested LabWC, EGL, DMA-BUF, native Wayland input or Xwayland path has been qualified on it. The installed Wolf identity must anchor later experiments rather than the separately inspected beta-source pin.

The actual image confirms a hotkeygen API change in addition to Python 3.14 and display-helper changes. An upgrade must adapt the project integration without replacing stock mappings or changing protected payload files.

## Dead ends / failures

The first host probe matched DRM connector directories as well as DRM cards and encountered an `IsADirectoryError` before printing its aggregate. It made no mutations. Corrected the read-only selector to card nodes and obtained the complete result.

NixOS's generic ELF interpreter is a stub, not the active glibc loader. Its refusal is not evidence that v3 is unsupported.

## Reusable artifacts

Repeat the bounded read-only CPU flags, active loader, DRM sysfs and filtered Wolf inspection described above when qualifying a changed host. No executable harness or application code was added. These observations describe the inspected environment, not a current runtime acceptance guarantee.

## Decision impact

Proceed to a deliberate session-design choice using the verified stock components. Nested stock LabWC is the source-backed candidate closest to the v3 stock helper contract, but it retains a compositor layer and requires proof of GPU, output-mode, focus, input and cleanup behavior. Removing a custom Nix display closure is a narrower and supportable goal than promising no intermediary compositor or no input adapter.

## Follow-up questions

- Accept nested stock LabWC as the primary design to investigate, or choose the more adaptation-heavy direct Wolf route?
- What narrowly scoped disposable runtime experiment should be authorized next? No runtime trial is authorized by the completed image/host research.
- What exact source revision produced the verified Batocera image and the installed Wolf compositor plugin? Image identities are recorded, but source correspondence remains incomplete.
