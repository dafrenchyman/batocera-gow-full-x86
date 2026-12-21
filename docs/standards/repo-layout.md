# Repository layout

Read [shared standards](general.md) when adding or reorganizing files. This standard describes the installed application layout. Source placement does not establish passing migration checks or authorize builds and remote effects.

## Directory map

Selected maintained paths and generated-data locations are shown below, not every file. Local environments, tool caches and legacy workspace remnants are omitted. Keep this map aligned with directory changes; the sections below explain ownership and safety constraints.

```text
.
|-- .agents/
|   `-- skills/               # Reusable agent workflows and shared references
|-- build-assets/             # Non-Python build inputs and in-image entry points
|   |-- native-parent-input/  # Native44 pointer library, source, public headers and notices
|   |-- runtime/              # Launchers, ALSA config and stock-facing integration
|   |   `-- emulator-wrappers/ # Project-owned emulator launch wrappers
|   |-- bridge.nix            # Runtime package closure
|   |-- builder.Dockerfile    # Isolated builder environment
|   `-- release.json          # Official Batocera image selection and checksum
|-- cache/                    # Downloaded build inputs and reusable caches
|-- docs/
|   |-- active/               # Active specs and epics, as defined by the lifecycle
|   |-- adr/                  # Architectural decision records
|   |-- completed/            # Completed planning and delivery records
|   |-- current/              # Present behavior, operations and tooling
|   |-- research/             # Standalone investigations without a spec
|   `-- standards/            # Engineering and repository policy
|-- output/                   # Generated builds, manifests and diagnostic reports
|-- scripts/                  # Repository tooling and maintained command wrappers
|-- src/
|   `-- batocera_gow/          # Installed Python application
|       |-- builder/          # Stock userspace assembly and inventory verification
|       |-- host/             # Builds, publication, delivery and native coordination
|       |   `-- remote_payload/ # Checked stdlib source sent ephemerally over SSH
|       `-- runtime/          # Production startup, input and emulator integration
|           `-- diagnostics/  # Explicit receiver and emulator probes
|-- tests/
|   |-- assets/               # Maintained input/media fixtures and standalone diagnostics
|   |-- integration/
|   |   |-- builder/          # Image and container build tests
|   |   |-- local/            # Local-safe filesystem and process tests
|   |   |-- runtime/          # Packaged stock-runtime tests
|   |   `-- wolf/             # Explicitly authorized live-Wolf tests
|   |-- unit/                 # Isolated host, builder and runtime tests
|   `-- README.md             # Test prerequisites, selection and operator commands
|-- example.env               # Example operator settings, without private values
|-- GLOSSARY.md               # Domain terminology
|-- pyproject.toml            # Package, dependencies, entry points and Python checks
|-- README.md                 # Project entry point and operations
`-- uv.lock                   # Locked Python dependency resolution
```

## Installed application

One project, declared by root `pyproject.toml` and `uv.lock`, installs `batocera_gow` from `src/batocera_gow/`. Its `host` package owns build, publication, registration, SSH delivery and native coordination. `builder` owns assembly and inventory. `runtime` owns additive startup, input and emulator integration; `runtime/diagnostics/` owns explicit receiver/emulator probe implementations. Checked stdlib remote source lives under `host/remote_payload/`; it is delivered ephemerally, not installed persistently on the server.

Group multi-module features in named subpackages within `host/`, `builder/` or `runtime/` rather than repeating a feature prefix across sibling files. For example, use `host/native/` for host-side native execution and saved-evidence review. Keep checked SSH payloads under `host/remote_payload/` so their execution boundary stays visible. Name packages for the feature they own, not for generic categories such as `utils` or `services`.

Non-Python inputs live in `build-assets/`. Keep `release.json`, `builder.Dockerfile` and `bridge.nix` there, and audio configuration and shell launchers in `build-assets/runtime/`. Consumers resolve assets from the selected project/build-input root, not adjacency to Python modules. Install the package for development and tests instead of adding source directories to `sys.path`.

Keep execution boundaries explicit. Host parsers and development tools do not become builder or Batocera dependencies. The builder uses its isolated stock-aligned project interpreter. The final Batocera image receives the runtime package and selected assets beneath `/opt/gow-full-x86`, as mapped below. Stable in-image launchers invoke that implementation; they are not experiment-layout compatibility aliases.

Normal startup validates required configuration, devices, state ownership and resource cleanup prerequisites; qualification scenarios and behavioral assertions run through explicit unit/integration diagnostics. Keep production support shared with diagnostics outside the diagnostic package. In particular, stock shortcut forwarding and its service/worker are production integration, not disposable test helpers. Thin installed diagnostic launchers remain entry points into `batocera_gow.runtime.diagnostics`, not copies of the probe implementation.

### Final Batocera image

The final image does not contain the whole `src/` tree or a project virtualenv. The shared [runtime input manifest](../../src/batocera_gow/host/runtime_inputs.py) supplies both `Build.stage_runtime` and fresh development snapshots. Additive packaging places selected dependencies, stable compiled support and changing project content in separate metadata-preserving layers, without unpacking the verified stock base.

| Repository or generated input                                  | Final image destination                      | What is included                                                                                                                                                                                                  |
| -------------------------------------------------------------- | -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `src/batocera_gow/__init__.py`                                 | `/opt/gow-full-x86/batocera_gow/__init__.py` | Top-level package marker                                                                                                                                                                                          |
| `src/batocera_gow/runtime/`                                    | `/opt/gow-full-x86/batocera_gow/runtime/`    | The entire runtime package, excluding `__pycache__` and `*.pyc`, not a per-module allowlist                                                                                                                       |
| `build-assets/runtime/`                                        | `/opt/gow-full-x86/`                         | Entire asset tree with relative paths preserved, including shell and Python launchers, `alsa.conf`, the ES override and `emulator-wrappers/`                                                                      |
| Regular files directly in `tests/assets/input/`                | `/opt/gow-full-x86/<filename>`               | Suite controller definition and ES input template, currently `suite-gamepad.json` and `suite-es-input.cfg`                                                                                                        |
| Generated `output/gow-full-x86/bridge.env`                     | `/opt/gow-full-x86/bridge.env`               | Exact executable and driver paths for the Nix runtime closure                                                                                                                                                     |
| Generated `image-selection.json`                               | `/opt/gow-full-x86/image-selection.json`     | Root-owned supported release/CPU/display selection, separate from identical runtime source bytes                                                                                                                  |
| Assembled `stock-share.tar`                                    | `/opt/gow-full-x86/stock-share.tar`          | Complete stock SHARE seed, retained as an archive until runtime initialization                                                                                                                                    |
| `build-assets/native-parent-input/`, native44 only             | `/opt/gow-full-x86/native-parent-input/`     | Complete library source/build instructions, required unmodified public headers, README and license notices; assembly adds the compiled shared library and actual build metadata                                   |
| Generated Nix closure archive                                  | `/nix/store/...`                             | Realized packages and their transitive runtime dependencies, selected through `build-assets/bridge.nix`                                                                                                           |
| `build-assets/runtime/parent-input/`, native44 compiler output | `/opt/gow-full-x86/parent-input/`            | Installed real receiver, source/build instructions, generated protocol inputs and compiler/legal records; development must not hide this mixed directory                                                          |
| Ordinary-build full Windows support export                     | `/opt/gow-full-x86/windows-support/`         | Static-SDL observer and separate Canary first-use PEs, pinned upstream SDL source archive, matching project source/build inputs, build information and project/SDL notices; development never compiles implicitly |

Development snapshots generate their entire readonly mount set from this
manifest. The package subtree and mutable root assets may be mounted together,
but the mixed runtime root is never covered wholesale. Preserve image seed,
selection/dependency bindings, compatible compiled support and closure paths.
Compiled reuse compares bounded source/header/build inputs directly; dependency
admission uses selected intrinsic Nix outputs and actual image bindings rather
than project fingerprints. A snapshot is development evidence, not packaged
image acceptance.

For example, `build-assets/runtime/entrypoint.sh` becomes `/opt/gow-full-x86/entrypoint.sh`, while `build-assets/runtime/emulator-wrappers/duckstation-qt` becomes `/opt/gow-full-x86/emulator-wrappers/duckstation-qt`. The thin `.py` launchers beside them invoke the staged package using stock Python, without replacing stock Python packages.

Emulator entry-point assets use `<emulator>_launcher.py`: [DuckStation](../../build-assets/runtime/duckstation_launcher.py) and [Xenia](../../build-assets/runtime/xenia_launcher.py). They load the corresponding `<emulator>_wrapper.py` runtime modules, which own the compatibility logic. The naming does not imply identical launch timing: DuckStation wraps the generated executable after configgen, while Xenia checks Winebus before stock `emulatorlauncher` and configgen.

The [native parent-pointer library](../../build-assets/native-parent-input/README.md) is a selected native44 asset, not a second compositor or input framework. Its complete source/legal tree and compiled library live in stable support, alongside the installed parent receiver's source, generated protocol inputs, binary and build/legal records. The Windows SDL observer and separate Canary first-use helper are also image-provided stable content at `windows-support/`. Reuse requires compatible declared producer inputs and toolchain; staging new source does not update an old binary. Development admission checks only binaries and inputs actually consumed by the selected cases.

`src/batocera_gow/host/`, `src/batocera_gow/builder/` and `src/batocera_gow/provenance.py` are not staged into the final image. Neither are test suites, media catalogs, host virtualenvs or private settings. Bounded build declarations and compiled source/legal companions are installed for direct compatibility admission, not as a host development environment.

The Windows SDL diagnostic source and separate cross-builder live in `tests/assets/windows-sdl-probe/`, with the maintained exporter in `scripts/build-windows-sdl-probe.sh`. Ordinary packaging consumes its full admitted export into stable compiled support, including the checksum-verified upstream SDL archive and legal companions. The installed `system/windows-sdl/virtual` and `system/windows-sdl/empty` leaves use that observer without external executable binds. The application neither inherits the cross-builder nor receives CMake, MinGW, host pytest or a development environment.

The separate Debian builder image does copy all of `src/` into `/opt/project-source/src/` and installs the project into its own virtualenvs. That is a build environment, not a layer inherited by the final Batocera image. The final root starts from complete stock Batocera userspace and boot files, then adds the project runtime and Nix closure. See [the build flow](../../README.md#local-image-build).

Persistent userdata is separate from packaged code. At runtime, `/userdata` points to `/home/retro/userdata` in the Wolf-owned home. The SHARE archive seeds initialization there; it is not unpacked over `/userdata` during image construction. Follow [runtime operations](../../README.md#runtime-flow-on-wolf) for startup and persistence.

### Verified stock base inputs

Base-only builds use the existing host build, stock assembler, image packager
and inventory owners. Their selection lives beneath
`output/gow-full-x86/stock-bases/PROFILE/`, separate from the ordinary application
build selection. Each successful base records its exact local configuration and
ordered layer identities, official input checksums, versioned assembly format,
stock/SHARE inventories and saved-image verification. Derived consumers reuse
that proof only for the exact unchanged base and admitted composition, never a
mutable tag or a matching path count.

Complete stock userspace and boot files may span several physical,
metadata-preserving layers. Complete SHARE is a stable stock-base artifact even
though its seed archive resides at `/opt/gow-full-x86/stock-share.tar`. Do not
infer stock membership from directory prefixes. A stock base has no project
startup command, Nix closure, host binaries or project compiled support.
Dependency/project layer placement belongs to the derived-image build, not
base extraction.

Keep original extraction inputs through actual saved-image verification.
Retained layer archives, exact OCI bases and compact verification/selection
records have recovery roles. They are not candidates for blanket output cleanup.
Retire or reconstruct them only through their owning authorized lifecycle.
Capacity admission must include existing recovery bytes and actual consuming
project, daemon-store and daemon-temporary filesystems, including separate
image storage. Discover daemon locations from its authenticated process and
endpoint, not an arbitrary operator path. Check effective-writer bytes, inodes
and quota policy at each consuming phase and group shared filesystem identities.
Unknown observations refuse. Preserve existing assembly/load byte floors and
measure FAT, SquashFS and SHARE inode bounds before their extraction. Do not
lower bounds or remove stock content to make a base fit.

### Portable roots and owned destinations

Host commands accept `--project-root`, defaulting to the invocation's working directory. The selected independent checkout supplies declared build inputs and private Git metadata. No fixed checkout path or original Batocera checkout is required. Keep resolved-path containment, ancestor/root refusal, symlink-escape protection and Git-metadata protection. Remote writes also require an explicitly configured owned destination and on-host canonicalization and ownership checks immediately before mutation.

Generated build data belongs under `output/` and caches under `cache/`. Preserve upstream checkouts, operator content, deployed registry/app/runner/home identities and persistent state outside owned disposable destinations. Portable source roots do not authorize state migration.

Builder `/project` mounts expose only declared read-only source/assets/configuration paths, never private dotenv or Git state. Keep path containment, symlink/special-file refusal and restricted Docker contexts when moving callers/resources. New build attempts use independent build IDs rather than project-file fingerprints or stale generated caches; the selected Docker image identifies an actual built result. Only original official Batocera input artifacts receive custom integrity hashing. Do not hash project source, staged runtime or generated reports/archives to authorize experiments.

### Test organization

Root `tests/unit/` covers isolated logic, with host/builder/runtime groups. `tests/integration/` uses `local`, `builder`, `runtime` and `wolf` subtrees to make real filesystem/process, image/container, stock-runtime and live-server prerequisites visible. Running on the host does not make a filesystem/process integration test a unit test.

Keep live-Wolf cases and their thin fixture adapters in `tests/integration/wolf/`, with native shared setup in its `conftest.py`. Reusable image preparation, native lifecycle, assertions and reporting belong in maintained application modules, not a large test helper or duplicated coordinator. Shared image preparation is session-scoped; owned lobbies, homes, input and cleanup are case-scoped.

Ordinary root pytest runs are local-safe. Builder, packaged-runtime and real-Wolf suites require separate deliberate selection; native selection also requires explicit target/resource authorization. Collection and imports remain side-effect free and require no server credentials. The test runner does not build images implicitly. Native image-backed tests fail setup when an explicit build is missing, stale or unverified.

Root `pyproject.toml` selects unit and local integration tests by default. The [testing guide](../../tests/README.md) owns selection commands, shared configuration, expected writes, cleanup and full-gate versus selected-case reporting. Historical reports retain their original source/image bindings and do not qualify the installed cutover.

## Nix

The runtime package selection is [bridge.nix](../../build-assets/bridge.nix), consumed by [host build orchestration](../../src/batocera_gow/host/build.py). Apply the [Nix standard](nix-nixos.md) to expressions and closure changes. There is no required root flake or managed NixOS host. An optional development flake cannot replace the runtime closure.

## Documentation and planning

Keep standards in `docs/standards/`, qualifying architectural decisions in `docs/adr/`, and current behavior in `docs/current/`. The [lifecycle reference](../../.agents/skills/_shared/lifecycle.md) owns planning paths, states and whole-folder moves. The [original full-x86 workspace](../completed/specs/gow-full-x86/spec.md) retains its legacy ledger and historical evidence under the single `docs/` root.

Standalone investigations requested without a specification belong in `docs/research/`. Keep methods, findings, rejected explanations and unresolved questions there; current topics link to the relevant result and standards retain verified reusable conclusions. A research record does not require a placeholder spec or authorize implementation.

Use root `GLOSSARY.md` for domain definitions once established. Domain-modeling owns terminology and qualifying ADRs. Do not duplicate lifecycle policy or create a second execution ledger here.

## Agent guidance

Keep reusable skills in `.agents/skills/`. Root `AGENTS.md` supplies project scope and conditional routing. Detailed policy remains in standards and existing workflow owners; dependency pins and runnable commands belong in actual configuration.
