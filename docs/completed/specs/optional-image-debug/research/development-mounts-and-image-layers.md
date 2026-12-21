# Research: Development mounts, final packaging and sidecars

## Question

Can development mounts or splitting Batocera/project packaging avoid full-image iteration costs, while the final tested image contains its integration code? Does this require Wolf to support sidecars?

## Context

[Owning exploration](../explore.md). The user clarifies that separately supplied code is a development/testing technique, not the final shipping arrangement. They want the final image to contain the integration code used by its last validation. They also suggest separating project code from Batocera as a sidecar and ask whether Wolf permits it. No implementation, build or runtime experiment is authorized.

## Method

Read repository layout, stock userdata initialization, image packaging and current native case construction. Read Docker's primary documentation on image layers. No performance measurement, container launch, Wolf upstream capability investigation or remote operation ran.

## Evidence

- [Repository layout](../../../../standards/repo-layout.md#final-batocera-image) places the complete official stock root and boot files in the final image, with project runtime/assets under `/opt/gow-full-x86` and dependency closure under `/nix/store`. Current packaging is additive, not a general replacement of stock root directories.
- [`StateInitializer._seed_new` and `populate`](../../../../../src/batocera_gow/runtime/runtime.py) extract the stock SHARE archive and invoke unchanged `S12populateshare` for initialization. `/userdata` points to persistent `/home/retro/userdata`. It is not regenerated wholesale from project folders each launch; user state and seeded defaults are distinct.
- [`ImagePackager.load`](../../../../../src/batocera_gow/host/image.py), lines41–113, exports the complete preassembled root as one image layer. Its manifest contains one `layer/layer.tar`; the configuration has one rootfs diff ID. Small project edits therefore do not currently become a small independently reusable project layer.
- [`Coordinator.make_case`](../../../../../src/batocera_gow/host/native_integration.py), lines1359–1444, constructs a Docker runner with one selected image and case mounts/command. This establishes current single-application-container usage, not a general finding that Wolf cannot orchestrate helpers.
- Docker's [image-layer documentation](https://docs.docker.com/learn/content/how-image-layers-and-the-build-cache-work/) describes immutable shared layers, a single merged container filesystem and pulls downloading only missing layers. It does not establish this project's build or transfer performance.

## Findings

Three different mechanisms should not be conflated:

1. Development code mounts make changed project/test code visible inside the same application container. They can reuse an existing Batocera image while running the normal startup path with disposable state. Project-only read-only overrides need explicit scope and compatible dependencies/interpreters; they are not final installed-image proof.
2. Layered packaging would retain immutable stock Batocera and stable dependencies separately from changing project integration/test code, while still producing one ordinary runnable image and one application container. Final validation can use installed files with no development-code mounts. This matches the user's final-packaging requirement without requiring a sidecar.
3. An actual sidecar is a separate running helper container. It may collect host/container evidence, but does not automatically place wrappers or libraries inside Batocera's process filesystem/environment. Sharing display/input/lifetimes or mounting its output still requires an explicit design. In-process helpers cannot move to another process merely by renaming their container arrangement.

Current one-layer packaging is a concrete structural reason to investigate layering. Expected savings are an inference, not measured. Layer reuse must cover build assembly/verification and delivery as well: continuing to serialize and stream an entire Docker-save archive can still send the base bytes despite a layered image. A faster packaging design must preserve stock bytes/metadata, release identities, dependency selection and image-bound final validation.

Wolf's general sidecar support is unresolved. The current runner uses one image. An externally orchestrated helper might be possible, but it is not required for development mounts or a layered final image. No claim that Wolf supports native sidecar declarations is established.

## Dead ends / failures

No experiment ran. Do not promise an iteration speedup or claim unsupported Wolf behavior. Do not mount over arbitrary stock directories or use production userdata to avoid rebuilds. Do not make final validation depend on external development code after the user has rejected that shipping arrangement.

## Reusable artifacts

Existing project staging paths, stock-preserving packaging checks, ordinary startup with alternative integration command, explicit experimental mounts and existing host collectors are reuse points. No new container orchestration or build cache was created.

## Decision impact

The user's final-image requirement supersedes the earlier interpretation that scenarios would remain externally supplied for final qualification. Keep externally supplied development code, then install the intended runtime/integration scenario code into the final image and validate without code overrides. Host orchestration, licensed media and disposable userdata remain separate; exact final test-code inventory still needs definition.

Recommend investigating layered single-container packaging before a runtime sidecar. Sidecars do not address the same filesystem/package reuse problem and would add orchestration boundaries. This recommendation does not authorize changing the one-layer packager or its checks.

## Follow-up questions

- Prefer the same-container model with development mounts and reusable stock/dependency image layers, rather than splitting runtime integration across sidecar containers?
- Which project runtime/assets/test scenarios may be overridden in development, and what exact code must be installed for final validation?
- What metadata-preserving base/dependency/project layer boundaries and layer-aware delivery can reuse immutable inputs without repeating full work for a small edit?
- Investigate actual Wolf sidecar support only if a separate running helper remains a required design candidate.
