# Testing Batocera/Wolf integration

Current source is cutting over to canonical selectors. Historical image acceptance below does not qualify these edits. Integration defaults to `--debug on`; direct `NativeConfig` callers retain debug off. `list` is read-only; `run all` selects the currently implemented inventory, not unimplemented later-ticket cases. Installed/native acceptance for this cutover remains unchecked.

`batocera-gow-native run SELECTOR...` resolves one stable manifest-order union.
Use `list all --image-profile batocera-v44-v3` to inspect applicability and
required evidence without native effects. Exact leaves do not select descendants.
An explicit release selection with no applicable cases exits nonzero before
preparing an image or contacting the target.
The installed `/opt/gow-full-x86/integration.py` selects the existing scenario
body through normal session initialization. There is no launch-tier option.

`launcher-error` is a libretro-only negative control. It passes an unknown
`-emulator` to the stock launcher and keeps the selected media and core.
The live runner and saved report both require the original launcher to
report the stock lookup error and exit nonzero before readiness or cleanup.
Fallback to a playable core, an unrelated failure, a timeout or a forced exit
does not pass.

For a fresh build, check any `BATOCERA_GOW_RUNTIME_ROOT` or
`BATOCERA_GOW_IMAGE_BYTE_LIMIT` overrides in a reused settings file.
The runtime root must belong to the selected build's evidence directory.
A deliberately tiny resident-only byte limit prevents cold delivery; use the
normal transfer envelope only when delivery to that target is authorized.

Packaged runs and fresh qualification check the exact image's integration
manifest version and selected case revisions before allocating test resources.
Use an ordinary image built with the current packaged case declarations. An
older image without the manifest label can still be delivered with
`prepare-image`, but it cannot start a fresh packaged run through this runner.
Development runs instead derive the case implementation from the admitted
snapshot. Saved reports retain their original image and case-version checks.

Foreground progress and private context are committed before effects under
`output/diagnostics/integration/` by default. `report --from-run RUN_DIRECTORY`
is read-only. A partial record is incomplete, never a saved pass. Original
private errors and child bytes remain owner-only; the console/report summary
exports only allowlisted outcomes.
Published private emulator failure and cleanup-start checkpoints carry the
original probe error even when teardown leaves no final emulator report.
These checkpoints do not substitute for the final report.

After control loss, explicitly reconcile saved state with fresh authorization
and the absolute path to the run directory:

For a retained development snapshot, read the
[recovery limitation](#retained-development-recovery) before cleanup.

```sh
uv run batocera-gow-native collect --from-run "$RUN_DIRECTORY" \
  --env-file "$SETTINGS" --authorize-native \
  --native-authorized-target "$TARGET" --native-authorized-root "$OWNED_ROOT"
uv run batocera-gow-native cleanup --from-run "$RUN_DIRECTORY" \
  --env-file "$SETTINGS" --authorize-native \
  --native-authorized-target "$TARGET" --native-authorized-root "$OWNED_ROOT"
```

These operations refuse a live foreground owner and revalidate saved ownership
against the current target. They record separate private outcomes without
rewriting original reports, restarting tests, renewing input leases or granting
retries. Missing authority or unresolved resource identity preserves state.
Cleanup success is not test success.

For an interrupted SSH run, add `--recovery-timeout-seconds SECONDS` to
`cleanup --from-run` if the saved call limit is too short. Supply a positive,
finite value no greater than 120. One budget covers the original run's
requests, helper replies, exit and owned settlement. Without the flag,
cleanup uses the saved limits. The flag is rejected for local cleanup,
collection and all other commands.

The timeout does not grant authority or make an incomplete reference scan
conclusive. Expiry leaves unresolved resources protected. With the flag,
cleanup skips unrelated diagnostic-history sweeps; it still checks the
original resources and their consumers. [Ticket 06](../docs/completed/specs/optional-image-debug/tickets/06-development-snapshots.md#2026-12-15-0717-utc)
records settled original SSH recovery and a fresh passing development run.
Incomplete visibility still protects resources.

Current foreground contexts use schema2 and explicitly retain target kind,
target and local OS machine identity where applicable. Older or unknown
contexts cannot authorize recovery by inferring those fields. Local recovery
also requires the original namespace token and returned device/inode,
owner/group and mode pin. A lost allocation response remains unresolved;
a fresh filesystem observation does not replace that original authority.
For local recovery, add `--target local --host-root "$OWNED_ROOT"` and use
`--native-authorized-target local` with the same explicit root grant.

Use `--output NEW_PRIVATE_ROOT` with `collect` or `cleanup` if the original
history is unsafe or unwritable, or if an old history is slow to scan.
The new root receives the private reconciliation receipt and scopes any
automatic retention pass. It does not change which original resources are checked.
Original records remain unchanged. Failure to publish the
foreground's original cause also creates a separate owner-only
`/tmp/gow-native-failure-*` record when storage permits; the command reports
those private references. The primary cause and publication failure remain
distinct. Neither an independent cleanup report nor emergency evidence can
promote the original test into a pass.

### Retained development recovery

After a failed `image_development_retire`, retain the original snapshot,
reservation and local workspace. Plain cleanup's
[`image_remove_state` dispatch](../src/batocera_gow/host/native/recovery/resources.py)
does not run the snapshot-specific process/thread/proc/sys non-use guard used by
[`image_development_retire`](../src/batocera_gow/host/remote_payload/native/development.py).
A larger recovery timeout does not repair that ordering. There is no built-in
guarded-retire-then-recovery CLI. Require separately reviewed, freshly authorized
guarded retirement bound to the original snapshot/upload pins, with positive
published removal/non-use proof, before generic cleanup. Historical recovery
results do not establish this ordering for a retained failed retirement.

### Saved packaged results and content review

Name every original run or report explicitly. Composition uses the same case
manifest as fresh execution, with exact immutable image/build/selection,
packaged mode, no development overrides and matching target, dependency,
parameter and private-media context:

```sh
uv run batocera-gow-native report \
  --from-run "$FIRST_RUN" --from-run "$SECOND_RUN" --require all
uv run batocera-gow-native report \
  --from-run "$RUN" --require frontend/full transport/lifecycle \
  --export-summary "$SHAREABLE_SUMMARY"
```

Reporting, listing and composition create no containers or evidence records,
read no new media, obtain no grants and perform no retry, cleanup or deletion.
Conflicting duplicate case origins refuse instead of choosing a newer pass.
A complete case from a failed run may contribute only with its original valid
shared prerequisites, ownership, logical service health and settled cleanup.
Original failures and origins remain private and unchanged. Lifecycle stages
cannot be combined across attempts. Saved Pulse admission also requires the
owned container's inspected route and the original cleanup observation.
An annotation, count-only health or a sink name cannot supply missing proof.

Local saved-report cases live under `tests/integration/local/native/reports/`;
private replay cases live under `native/replay/`. Qualification build, process,
saved-proof and review-resumption families and their shared fixture owners live
under `tests/integration/local/qualification/`. These are local modeled proofs,
not permission for native execution or image qualification. A bounded reader
selection is:

```sh
uv run --frozen --no-sync pytest -q \
  tests/integration/local/native/reports/test_composition.py \
  tests/integration/local/native/reports/test_cli_privacy.py \
  tests/integration/local/native/replay/test_saved_inputs.py
```

Host parent-suite admission, resource gates, process settlement and saved
recovery models live under `tests/integration/local/qualification/parent/`.
Their executable fixtures are local models, not a live Wolf or Docker grant.
Device-free native protocol cases remain under `native/system/`. The separate
packaged suite stays under `tests/integration/runtime/parent_input/`.

For cases using Wolf audio, live runs, saved reports and visual review
use the same preservation check. It verifies the selected server, stable
routing and configuration, and the exact test route's withdrawal. For
identified PulseAudio 17 clocked null sinks and their monitors, valid
runtime latency readings, transitions between `IDLE` and `RUNNING`, and
the proven null module's stream-use count can vary. The original
readings remain private. Missing or unhealthy routes, invalid readings
and changes to protected routing or configuration still fail. Cases
without Wolf audio do not gain an audio prerequisite.
The verified idle fallback may return at a different effective sample
rate when PulseAudio recreates it after the owned test route exits. The
restored sink and monitor must be healthy and agree. Application routes
and explicitly configured rates remain strict.

Review the retained required images before recording an operator/agent judgment.
Canonical review accepts a private JSON file in a `0700` directory. Map every
required PNG name from `list` to a case-specific structured judgment, not an
arbitrary nonblank string. Each frontend capture's value has this shape:

```json
{
  "accepted": true,
  "content": "frontend menu",
  "description": "Describe the actual observed menu"
}
```

MrBoom also requires `accepted` and an observed description, with the existing
per-capture content labels `MrBoom title`, `RetroArch Quick Menu` and
`MrBoom title returned`. Xenia retains its fresh/cold `rendered_content` and
`controller_response` before/after/response objects. Xemu retains
`selected_guest: true`, `bios_only: false` and a description of the actual guest.
File existence, changed pixels or a generic pass flag cannot replace these
case-specific content judgments:

```sh
uv run batocera-gow-native review --from-run "$ORIGINAL_CASE_REPORT" \
  --review-case frontend/full --reviewer "$REVIEWER" \
  --judgments "$PRIVATE_CAPTURE_JUDGMENTS"
```

The command prints a new private child report path. It pins the explicit
original source report and validates the full retained PNG bytes. It binds
review to that image/case/capture set and cannot approve failed automation or
lost captures. Original evidence directories remain required unless a supported
validated completion/retirement record applies. Supply the child explicitly to
`report`. Specialized MrBoom/xemu/Canary review operations remain available for
retained historical contracts.

An explicit `batocera-gow-qualify --from-run PATH --from-run PATH` uses saved
cases for its full native inventory instead of opening a native/SSH session.
Qualification still executes its separate existing preservation, local and
packaged checks. This is not a side effect of `report`. Neither path grants
publication, physical-client acceptance or a preservation exception. The current
source has local producer/retention/consumer proof; new ordinary-image/native
acceptance remains owned by the active implementation tickets.

### Private evidence retention

The maintained native owner runs diagnostic retention at authorized start,
between cases, finalization, review and explicit recovery operations. No timer
or idle-time deletion is installed. An open publisher or qualification/review
consumer remains a use, so retirement can defer until a later invocation.
`list --from-run PATH` and `report --from-run PATH` show `diagnostic_retention`
entries in the order of the explicitly supplied origins. The plain `list`
command lists the case manifest and does not look for output history. The
separate `report --export-summary` format stays on the public allowlist.
Neither read-only command takes owner locks, writes records, opens new media,
or contacts a target. `unavailable` means the owner or its records could not
be admitted. `expired` eligibility alone does not mean a deletion happened.
The recorded retirement status distinguishes no outcome, `incomplete`, and
`retired`.

Reviewed packaged evidence can retire only after exact-image saved validation
and complete original resource non-use. Failed, unreviewed and development-run
evidence becomes eligible three days after its known end, regardless of free
space. The `RetentionPolicy` API accepts a positive finite interval in seconds.
An unclosed workflow reports `deferred-unreconciled` until an effectful pass
establishes released foreground locks and actual resource/reference non-use.
Only then can it use last durable activity; the original end stays unknown.
A still-live SDK creator alone is not an active operation.

New owners record bounded original target-machine, root/state, container, lobby
and snapshot identities before clearing mutable cleanup claims. Current
authorized inspection checks running and stopped containers, bind/mount aliases,
process references and original snapshot pins. An old grant, image inventory or
saved cleanup flag is not non-use. Missing historical pins, unreadable visibility,
changed ownership and active users defer. Local-only review has no remote cleanup
grant and cannot replay one from a saved report.

Completion and intent are durable before deletion; the observed outcome follows.
Interrupted or partial deletion is not completed cleanup. The first deletion
error remains immutable. If completion exists without an intent, every planned
original must still be present and unchanged before the first intent can publish.
Only an existing matching durable intent permits its exact planned absences
during reconciliation. Canonical reports, contexts, reviews, owners,
qualification records and necessary private selection records remain subject to
the original quotas. Reopening restores actual original run/sibling/case usage;
it does not reset a budget. Defaults are16MiB per JSON/PNG,256MiB per case,
1GiB per run and4GiB per history, with stricter stream limits preserved.

Supported versioned retirement preserves only already approved unchanged
whole-case results at their original owner paths. Copies reference that origin;
copying a receipt cannot adopt its identity. Expired unreviewed material,
unexpected missing bytes, failed cases and changed images cannot gain approval.
Current qualified inputs require full saved-run shared prerequisite, ownership,
health and cleanup admission, with the same validation repeated under their
original lifetime locks before effects. A complete case may survive an unrelated
behavioral failure, but never missing or contradictory shared proof.
A new visual review always needs the original actual captures. Automatic
diagnostic retention never grants image pruning, service changes or production
userdata/media cleanup.

Host retention policy/preview, original-use locks, shared quota and guarded
retirement cases live in `tests/integration/local/native/retention/` with their
owned filesystem helpers and process executable. The same directory retains
the separate checked-target non-use observer families. A focused host-only
selection is:

```sh
uv run --frozen --no-sync pytest -q \
  tests/integration/local/native/retention/test_policy_preview.py \
  tests/integration/local/native/retention/test_retirement.py \
  tests/integration/local/native/retention/test_quota.py \
  tests/integration/local/native/retention/test_authorized_observation.py
```

See [ticket 17](../docs/completed/specs/optional-image-debug/tickets/17-diagnostic-retention.md)
for acceptance evidence. A valid receipt or a read-only preview does not grant
authority to sweep historical output.

### Manual cleanup fixtures and operation

`scripts/cleanup.sh` previews every category without creating locks, records or
project output. Use repeatable `--category diagnostics|staging|build-outputs|images`
to select a union, and add `--apply` only after reviewing the actual target and
retained roles. The script requires an already installed `.venv`; it does not
run `uv sync`, and `-B` prevents incidental bytecode writes.

Diagnostics reuse the original schema2 owner, expiry, consumer and receipt
guards above. Staging sweeping accepts only originally settled runs. It does
not stop containers, revoke leases or infer non-use from a dead client. Reconcile
interrupted/incomplete runs first with the explicit native `cleanup --from-run`
operation at the start of this guide, using its fresh target/root authorization.
Apply then repeats actual creator/kernel/mount/loop/process and all-container
non-use checks. Unknown or replaced originals remain deferred.

Build cleanup uses `OutputRetention` preview without its effectful build lock;
apply acquires that existing lock and rediscovers candidates. Per-selection
successful promotion protects both retained releases independently of the
canonical build. An incomplete role update preserves its previous selection and
candidate, not just whichever file was last written. No compact retained-image
consumer record is a bulky-payload deletion target.

Image fixtures exercise exact original configuration/layer/build-label
correlation, current and required recovery roles, stopped consumers, foreign
tags, incomplete visibility and partial deletion. Genuine historical publication
records remain readable without becoming perpetual image-retention roles.
Unknown/custom Wolf config mounts refuse; the standard effective `apps`
catalogue remains a real image consumer. A durable intent is not a completed
retirement outcome. Target removal repeats actual reference checks and never
uses force or prune.

Failure fixtures preserve original bounded errors in owner-only image journals
while projecting only operation/class/errno, bounded causes and observed
maintained-code locations to the console. Private message/path markers do not
escape, and absent sites, cycles and truncation remain explicit. Preview never
writes an error journal. Tiny filesystem/daemon-protocol fixtures establish
neither installed image qualification, actual Docker reclaim nor live cleanup
permission.

Run the focused local fixtures after the source is coherent:

```sh
proof=$(mktemp -d /tmp/gow-cleanup-tests.XXXXXX)
.venv/bin/python -B -m pytest -p no:cacheprovider --basetemp "$proof/pytest" \
  tests/integration/local/cleanup \
  tests/integration/local/output \
  tests/integration/local/native/recovery/test_staging.py
scripts/cleanup.sh --help
```

The [manual cleanup procedure](../README.md#guarded-manual-cleanup) owns command
usage and exclusions. [Ticket18](../docs/completed/specs/optional-image-debug/tickets/18-manual-cleanup.md)
records observed proof and the separate independent-review/live-effect limits.

### Coherent development snapshots

Use the same foreground command with an exact already-present compatible image:

```sh
uv run batocera-gow-native run mrboom/x11 --mode development \
  --project-root "$PROJECT_ROOT" --env-file "$SETTINGS" \
  --build-manifest "$BUILD_MANIFEST" --stock-manifest "$STOCK_MANIFEST" \
  --authorize-native --native-authorized-target "$TARGET" \
  --native-authorized-root "$OWNED_ROOT"
```

MrBoom uses shipped content, not a new private disc selection. Session cases
still require their real Wolf/display/input settings. A system leaf uses its
declared lower-level adapter and does not require those session capabilities.

For an authorized device-free local case, select a fresh exact namespace:

```sh
OWNED_ROOT="/tmp/gow-native-$(uv run python -c 'import uuid; print(uuid.uuid4().hex)')"
uv run batocera-gow-native run system/userdata-lifecycle \
  --target local --host-root "$OWNED_ROOT" --mode development \
  --project-root "$PROJECT_ROOT" \
  --build-manifest "$BUILD_MANIFEST" --stock-manifest "$STOCK_MANIFEST" \
  --authorize-native --native-authorized-target local \
  --native-authorized-root "$OWNED_ROOT"
```

The command requires the selected compatible resident ordinary image and
passwordless sudo for its fixed checked helper. It preserves the qualified
virtualenv interpreter's lexical path. It neither connects to localhost SSH
nor resolves SSH credentials. The helper exclusively creates a root-owned0700
namespace and returns its original filesystem pin; context commits that pin
before further Docker or disposable-state effects. Caller UID/GID and actual
sudo-root identity are recorded separately. No existing `/tmp` directory is
adopted. Device-free admission does not imply that frontend, emulator or
parent-input cases can run without their real Wolf/display/input prerequisites.
The device-free `system/userdata-lifecycle` development case passed both
locally and over configured SSH on the same unchanged compatible image.
Both invocations retained the required case evidence and settled their
uploaded source and local workspace. The SSH admin root is provisioned
separately; case cleanup does not remove it.

The invocation compares the exact image's selection, actual stock interpreter,
fixed runtime layout, seed and compiled source/header/build inputs. Offline Nix
evaluation resolves intrinsic dependency outputs; the image's actual bindings
and paths must agree. It does not build, pull, deliver an absent image or infer
that changed C source updated a binary. Missing or changed required compiled
support refuses and identifies the incompatible component.

`host/build/inputs.py` is the shared packaging/development source manifest.
It includes the complete runtime Python package and scenarios, runtime assets,
direct input fixtures, license and selected native source/legal files. Host
modules, private environment files, caches, bytecode, archives and media are
excluded. Each invocation freezes a fresh0700 run snapshot. The same checked
operations copy it into a root-owned local namespace or upload it through SSH,
then freeze the target snapshot before container creation. Generated readonly
binds cover only its project package and mutable root assets. They preserve
image-provided `stock-share.tar`, `bridge.env`, `image-selection.json`,
`native-parent-input`, `parent-input`, `windows-support` and the dependency
closure. There is no individual-file override or live checkout synchronization.

Source snapshots use a separate pinned0700 `/tmp/gow-development-*` workspace.
Their readonly source permissions do not enter the strict0700/0600 evidence
tree. Compatibility inputs retained as evidence keep private permissions.

Private context records development attribution and snapshot identity.
Development cannot satisfy packaged qualification or the full regression gate.
Packaged execution checks actual mounts and rejects project-code shadows even
if a caller labels the run packaged. Uploaded staging is retired only after fresh
running/stopped bind and kernel-reference checks. Only the order of complete
Docker inspect `Mounts` records may vary; actual mount changes or incomplete
visibility prevent retirement. Unresolved control or use preserves staging
for explicit owned reconciliation. The [development ticket](../docs/completed/specs/optional-image-debug/tickets/06-development-snapshots.md)
records which real local and SSH paths have been exercised.

The v44 upgrade separately qualified and received operator acceptance for its
final v44-v3 and rebuilt 43.1 images. Exact v44 is published; original 43.1 remains
protected and the rebuilt 43.1 is unpublished. The [release records](../docs/current/app.md#published-releases)
own those identities, recovery and the automated-preparation deferral. The later
[packaged runtime results](../docs/completed/specs/optional-image-debug/completion.md#verification)
cover the full shared case inventory on two different exact ordinary builds.
They do not replace the upgrade's release or operator evidence.

Maintained source uses the installed `batocera_gow` package. [Local cutover verification](#installed-cutover-local-verification) describes installed commands and builder/runtime fixtures. The recorder-free normal image passed the actual installed full qualifier and the separately authorized complete native pytest retry, with 12 passes and one Mega Drive no-media skip. Frontend, five independent receivers and all eligible emulator variants passed. The earlier Atari failure remains recorded; the retry selected different media and establishes no cause or repair. These historical outcomes qualify their selected image, not later source edits. Worktree edits do not invalidate that image or prevent an experiment with it; a new image needs its own affected qualification. [Current verification evidence](../docs/current/tooling.md#installed-cutover-verification) owns exact evidence, final checks and limits.

This guide covers local mounted-media tools and the opt-in maintained native runner. [NES ticket03](../docs/completed/specs/wolf-integration/tickets/03-nes-guide-start-regression.md) records the packaged `stock-native-observed-exit-v3` pass and separate same-image normal frontend/five-receiver pass. Both retained required evidence and owned cleanup. Earlier stricter natural-exit failures keep their original assertion and result; NES success alone does not qualify other emulators.
The release-aware runner accepts only verified43.1/generic/Xwayland-Openbox or44/v3/stock-LabWC selections. Both require nine emulator variants, frontend, all five receiver assertions and the same eight independent root/app diagnostics. Stock43.1 uses Python3.12/configgen/emulatorlauncher;44 uses Python3.14/batocera_launch/batocera-launch, selected stock shortcut declarations, catalog and SDL libraries. Evidence identifies release/profile, unique build ID, actual immutable Docker image and official input. It does not hash the shared runtime or current worktree. [Ticket05](../docs/completed/specs/batocera-v44-upgrade/tickets/05-stock-input-mrboom.md) owns44 MrBoom/input acceptance; ticket07 independently owns44 Xenia, and [ticket10](../docs/completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md) owns rebuilt43 qualification. Local integration does not qualify either retained image.

Local catalog and matrix regressions cover the complete nine-variant requirement
on both selections. Canary inventories retain each release's actual Wine
frontend, preloader and generator. Shipped MrBoom refusal controls select the
named case, not its position in the expanded matrix. Legacy synchronous
MrBoom completion and required-daemon terminal input shutdown remain separate
from native44 hook, LabWC and parent-input continuation obligations.

For 43.1 mode evidence, verify Wolf's requested size and nominal refresh
independently of Xwayland's fixed mode. The runner retains the active
`xrandr` modeline and unchanged Batocera query output. The computed mode
rate must be within 59.75 to 60.25 Hz, and stock must report that modeline
at its usual two-decimal precision. This is not a tolerance on Wolf's
rate or MrBoom's configured timing. Older receipts without the original
modeline query cannot supply this revised proof.

Logical Pulse health and retained preservation checks use complete original JSON
query responses, not positive sink/source counts. The selected server's configured
default and independently mounted application routes identify the expected names.
Wrong/missing/ambiguous routes, failed queries, wrong roles/formats and muted or
zero-volume endpoints refuse. An endpoint's numeric index alone is not its
identity.

For Wolf session cases, the foreground runner joins the running lobby's route
to the owned container's inspected Pulse settings and socket bind. It observes
withdrawal within the existing cleanup deadline and checks preservation once
after owned cleanup. Saved `report` and `review` apply the same rule to the
original observations and receipts. Device-free checks do not use Pulse.

The exact owned pair and module may appear and disappear, and the owned pair may
temporarily be the default. Only PulseAudio 17's singleton `module-always-sink`
fallback `auto_null`, with no configured app route, may be absent during that
transition. Its stable endpoint and module configuration and original default
must return; other shared routes remain protected throughout.

Pulse status, endpoint and module listings are separate queries. If a
snapshot splits while the exact owned default is withdrawing, the runner
can take one new read-only snapshot within the existing deadline. When
both endpoints already disappeared, their listings must show the singleton
idle fallback. When both are still listed but the module query has moved
on, the stale pair must match and the module list must show the singleton
fallback. Neither case permits an unrelated configured app route. The new
snapshot still has to prove the owned lobby and route withdrew and shared
health is unchanged. The private transition receipt keeps the discarded
query bytes and records whether that snapshot still saw the owned
lobby or its running container. The case itself is not retried.

The comparison validates but need not match `latency.actual` and
`latency.configured` on independently identified clocked null sinks and their
monitors, their `RUNNING` versus `IDLE` stream-use state, and the corresponding
null-sink module's decimal `usage_counter`. Suspension, other fields on the
latency object, and readings from unrelated modules are still compared.
Endpoint index/link rekeying and the query client's `pactl info.client_index`
remain allowed. Old evidence without the Docker route and withdrawal receipts
cannot pass.
Unordered arrays retain complete items and duplicates; argument vectors, input
sequences and image layers stay ordered. Original bytes and result status do not
change. `report --export-summary` does not export the private observations.
Server-side checks do not establish heard client audio.

The legacy transport fixture's `legacy-no-session` mode owns real Broker/app
peers but no `LegacySession` supervision. It must retain six successful live
phases, actual final creator death/ENODEV and independently closed resources,
then refuse absent parent-stop proof. It cannot claim eight passed root rows
or successful terminal qualification. Separate real-parent/Unix-socket controls
in `native/transport/test_terminal_signal.py` retain SIGTERM before reply, reply EOF,
after reply and after actual release, with ordinary/typed-XIO versus forced or
unexplained exits. These are local signal/consumer controls, not installed
session qualification. Final rebuilt-image eight-obligation acceptance is recorded
in the release records above, independently of this unsupervised fixture.

Root keyboard-observer refusal tests provide each selected profile's real
read-only configuration in their owned runtime directory. Only unavailable
root-owner metadata is modeled; actual host PID1 procfs and kernel pidfds remain
untouched. Both profile routes must refuse asserted foreign init identity and
close the actual pidfd. A separate missing-configuration case retains the
documented `OSError` refusal and the same closure, without assuming a profile
or fabricating an init.

Current normal v44-v3 server acceptance is recorded in [current application state](../docs/current/app.md#v44-v3-server-qualification) and [ticket09](../docs/completed/specs/batocera-v44-upgrade/tickets/09-v44-qualification.md#progress): all 11 matrix cases and independent MrBoom/Xenia/native-xemu reviews pass, with full frontend/MrBoom at1080p60 and fresh720p120. This does not qualify rebuilt43.1 or physical Moonlight behavior. Older image IDs and source-overlay observations below retain their historical scope; they are not current recovery instructions.

Publication regressions in [`publication/`](integration/local/publication/) model persistent manifest/config/tag state and execute the installed publisher CLI against owned subprocess endpoints. They cover maintenance/current/default-variant transitions, stale metadata, immutable collisions/reuse, ordered partial failures and temporary credential lifetime. Stock-base and resumable GHCR cases stay in the same local tier. These endpoints never contact GHCR or use hosted credentials.

Ordinary deployment cases and their modeled worlds live under [`deployment/`](integration/local/deployment/). [`test_preparation_identity.py`](integration/local/deployment/test_preparation_identity.py) exercises the real `Remote.prepare` request and immutable preparation after global `latest` advances. [`test_publication_selection.py`](integration/local/deployment/test_publication_selection.py) requires exact retained selectors to use their matching receipt. [`test_payload.py`](integration/local/deployment/test_payload.py) executes the shipped isolated payload without an installed host package. Registration, activity, atomic activation, managed-service identity and beta-copy transactions have separate case owners and shared fixture modules in that directory. All retain the local tier, with disposable files and finite local children in place of SSH, Docker, curl and systemctl. These are local contract checks, not live publication/deployment qualification.

The [LabWC ticket04](../docs/completed/specs/batocera-v44-upgrade/tickets/04-labwc-session.md) host regressions use real child processes, `/proc` credentials/pidfds, root-owned disposable control trees and real configuration files around external GPU/device/stock-client boundaries. The frontend-name fixture clears capabilities beneath a sudo monitor inaccessible to the observer; discovery must find the owned candidate without accepting wrong ownership. A failure after synthetic display capture must remain failed. Timing restart cases require explicit scoped policy, unchanged owned global policy and the exact stock copy; unmatched copied edits refuse without writes. These fixtures do not establish native ES, graphics, selection, input or emulator acceptance. The earlier failed fixture and below-floor measurement remain historical failures, not a pending gate for the final accepted images.

Native confinement regressions pass the actual packaged inspector report through the maintained host `Coordinator.inspect` gate, using controlled proc/device observations rather than copying a credential report. Every published native app credential must contain the observed zero `CapBnd`; missing, malformed and nonzero fields refuse. Legacy inspection neither validates nor exports that field. Existing owned-init/ancestry, mandatory roots, real child lifetime, sole creator and final-descriptor negatives remain separate required checks. These local tests do not observe a real native session's kernel bounding values.

For legacy43 credential diagnostics, require zero effective, permitted,
inheritable and ambient capabilities plus `NoNewPrivs=1`; its retained bounding
ceiling is not the native44 all-zero contract. Keep native44 strict. A local
authenticated Xvfb capture smoke can exercise the installed screenshot launcher,
stock Python ABI, real selected/root pixels and stale-pin refusal without
starting `NativeSession` or bypassing its device guards. Run the fixture from
a separate private path, never over installed product files. This device-free
smoke does not qualify NVIDIA, Canary presentation or native acceptance.
[Ticket10's installed evidence](../docs/completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md#progress)
records the exact exercised image and limits.

Selected-Xenia diagnostics split fresh/cold preparation from rendering:
60seconds from phase entry to one fully validated original actor pin, then
the unchanged40-second output budget from that pin. Backend identity and
first-use work consume rendering time; callback completion, first readiness
or recovery cannot restart either deadline. The180-second host scenario,
cleanup and input/root-lease bounds remain unchanged. Other emulator startup
budgets retain their existing behavior. Local lifecycle regressions exercise
expiry boundaries, invalid clocks, immutable pins, first-use consumption and
actual owned child/pidfd/production-clock exit. Wine identity/display/input
boundaries remain modeled there; these tests are not native guest acceptance.
Changed baked diagnostics require a new normal image and affected qualification.

Legacy Xenia HOST review preserves raw Wine procfs argv, including observed
trailing NUL padding. Only the selected-command validator trims trailing
literal empty-string elements from its private list copy. Interior empties,
nontext/control elements, missing/all-empty commands and extra nonempty
arguments still fail; original selected PE/path/content, prefix, actor,
parent, loader and account joins remain required. Public review regressions
exercise both exact meaningful Wine argv and padded argv without rewriting
the raw evidence, alongside replaced-actor and malformed-command negatives.

Native lease renewal distinguishes only Docker's exact complete-ID absence
response, corroborated by a successful all-state exact-ID query and the
unchanged owned state pin. It revokes the old grant and collects the final
report within the original scenario deadline. Disappearance is not a pass:
normal original-emulator/window/launcher completion, independent stock hook
receipts where required, full report validation and owned cleanup still gate
acceptance. Unknown, authorization, malformed and unrelated Docker failures
remain fatal. Local regressions retain a real owned child's normal exit and
exercise the delivered remote helper around modeled Docker withdrawal.

Lobby stop accepts only the documented curl22/HTTP500 response with literal
`success: false` and `error: Invalid lobby ID`, then independently revalidates
the same running Wolf/Pulse service, original complete actor-ID absence,
all home/owner/lobby references, pinned paths/marker and a revoked input lease.
Every other HTTP/PIN/authentication, malformed, infrastructure or ownership
failure remains fatal. A public-dispatch regression retains a real owned
child's normal exit, the exact modeled upstream response, unrelated state
and final maintained removal. It is causal HOST proof, not historical failure
attribution or stock/native acceptance.

Native snapshot tests distinguish required actors from ordinary app candidates.
After the credential and creator audit, a real pidfd proving an ordinary
candidate has exited removes that candidate from published live credentials.
Display/input roots, owned init and an active stock shortcut worker remain mandatory.
Still-live parent/start changes refuse. The native client, stock frontend owner
and foreground-window checks retain their separate process-lifetime gates.

Native frontend freshness cases exercise the public coordinator with the actual
independent inspector and real owned child/pidfd lifetimes. A late child must be
absent initially and independently approved currently. Disappearance, replacement,
foreign ancestry, changed bounding credentials and late isolation loss fail,
while initial confinement refusal prevents the gate from creating the child.
Producer/returned identities, initial/current approval and child/FD cleanup are
behavioral assertions, not error-message matching. Docker, proc metadata,
stock rendering, GPU and input boundaries remain modeled.

Native consumer-log regressions exercise the real `probe_menu` writer and maintained private-file collector, not a copied log producer. Final selected names must remain absent while the owned child/stdout is live; only closed, reaped, bounded complete output is published as0600 single-link evidence, independent of normal0022/0077 umasks. Real credential refusal stays fatal and retains truthful diagnostic output after cleanup. Growth-limit and existing final/partial/working-name refusals preserve foreign bytes, close streams/descriptors and reap owned children. These publication fixtures do not qualify native rendering, readiness, input or stock-selected application behavior.

Native candidate/return lifecycle regressions use the public observer, real capability-free frontend proc/pidfd identities, actual owned consumer processes and closed-log publication around synthetic external displays. They distinguish initialization candidates from visual-menu/interactivity acceptance, require both NoCore groups reaped and streams closed before returning to the same ES, and retain earlier artifacts after exit/reparent/flag/status/lease/focus or late capture failure. Host regressions require the same returned identity and four ordered geometry-bound receipts; old-only completed-initialization claims refuse on native44, while legacy semantics remain unchanged. These tests do not supply the missing native admitted-source→stock-ES semantic transition or normal controller metadata/service proof.

The native X11 diagnostic distinguishes logical `display_protocol="x11"` from actual `observed_gl_context="gl_sdl"`. Its stock consumer receives child-local `SDL_VIDEODRIVER=x11`; Wayland and ordinary application environments stay unchanged. Writer/host negatives retain exact NVIDIA/context, window/PID/start/focus and listener identity requirements, including completed earlier evidence after a later consumer fails. Real authenticated Xvfb cases exercise window loss, wrong PID, focus change, stale process and Unix listener credentials through the maintained `Desktop` helper. The native-listener fixture substitutes only the owned Xvfb executable for the expected stock LabWC executable; it does not supply stock LabWC/NVIDIA proof. The single opt-in keyboard cycle now precedes both NoCore overlays under the same original deadline. Actual returned ES, input transition, stock application rendering and mode acceptance remain separate native gates.

The opt-in raw-keyboard tests add real Unix credential/control clients, process/pidfd death, descriptor inheritance, root-owned request/lock/filesystem negatives, configuration precedence/refusal and observer refusal before source admission. Maintained `unit/runtime/diagnostics/input/keyboard/executable_fixtures/client.py` and `native/observations/executable_fixtures/keyboard_seed.py` own cleanup. Host protocol cases model external source/udev receipts to test validation and failure retention; they do not manufacture kernel proof. [LabWC ticket04](../docs/completed/specs/batocera-v44-upgrade/tickets/04-labwc-session.md) records the affected local passes and earlier failures. These local controls do not exercise a real UInput source, native ES transition or Guide/controller acceptance.

Shared runtime operation cases live in `integration/local/runtime/input/` and
`runtime/display/`. Lease and creator-lock fixtures retain real files and
descriptors while modeling only unavailable root metadata. Private bus cases
own foreground Unix-only daemons and synthetic peers, never a host bus or stock
input service. Native session dependency fixtures and real frontend/observer
settlement cases live in `runtime/session/`. The direct Xlib executable and its
scenario helpers live under `runtime/frontend/`. Keyboard, shortcut and transport
CLI fixtures use their feature-owned executable directories beneath
`runtime/input/` and `runtime/diagnostics/input/`. A bounded device-free
selection is:

```sh
uv run --frozen --no-sync pytest -q \
  tests/integration/local/runtime/input/ \
  tests/integration/local/runtime/display/ \
  tests/integration/local/runtime/session/test_frontend.py \
  tests/integration/local/runtime/input/lifecycle/test_stock_details.py
```

The installed `runtime/input/installed_operations.py` helper checks defining
wheel origins, ordinary production import isolation and real owned-child and
refusal behavior from outside the checkout. It does not qualify a stock image,
real input device, private stock service or actual compositor.

Target collection and process/Pulse/terminal observation contracts live in
[`native/observations/`](integration/local/native/observations/). Original-resource
binding, snapshot and upload-epoch non-use/refusal contracts live in
[`native/retention/`](integration/local/native/retention/). Their feature fixtures
replace only the same external query boundaries. Missing or incomplete
observations still protect resources; collection never authorizes removal.

The local `runtime/diagnostics/input/keyboard/test_lifecycle.py` diagnostic-owner cases drive the actual `KeyboardDiagnostic` control/tick/close lifecycle. A separate fixed production holder writes its real KEY_MENU bytes to a harmless pipe after actual root capability confinement. Only those bytes cause the modeled kernel/stock relay's source and final FIFO observations. Tests cover one ordered cycle, held cancellation/lease/focus/request changes, frontend/client/holder death, partial allocation and ownership-safe removal/refusal, with real root files, Unix credentials/listeners, pidfds, descriptors and reap. Kernel identity/ioctls, udev delivery, stock mapping/focus and native-init/independent input admission remain explicit models. This is not kernel, consumer, UI or native acceptance. When reporting is explicitly enabled, the privileged-coverage adapter selects the fixture's confined output UID and returns private shards to that optional measurement.

Local stock-shortcut service/worker tests exercise generation growth/restart, exact owned clear, partial construction, held/delayed/mouse neutrality, grant-copy revocation, CLOEXEC exec, Unix peer credentials and exact-role diagnostics. Numeric-root fixtures own ordinary `/run` files, real processes/pidfds/SEQPACKET sockets and permanently confined app peers. Nonroot fixtures model unavailable root ownership while retaining actual files/flocks/cleanup; device metadata and ioctls remain modeled. Configured-output cases distinguish Source-derived requests from unused capabilities, current contexts, pending admission and fatal protocol/loss refusal. [Stock-input ticket05](../docs/completed/specs/batocera-v44-upgrade/tickets/05-stock-input-mrboom.md) records local controls and failed predecessors. Actual char1:3 tests prove filesystem/confinement/peer denial/unlink/use/exec, not UInput or native menu/game/receiver/MrBoom acceptance.

### Actual parent keyboard and pointer regression

`tests/integration/runtime/parent_input/` starts input in the real cached
Wolf GStreamer compositor, before the former parent-seat filter. Actual stock
LabWC delivers it to a native Wayland shm receiver or stock SDL/Xwayland.
The native receiver is not a protocol-advertisement or echo test. Both consumers
run as UID/GID1000; the display fixture selects software rendering and no libinput
devices only for this isolated seam. It does not bypass the product GPU guard.

Prerequisites are authorized local Docker/sudo, the already cached immutable
Wolf image selected in the test, and an explicitly selected already loaded
stock44 image. The producer image supplies existing gcc, wayland-scanner and
Wayland development files. No image pull, package installation, live Wolf API,
host display socket, physical input node or operator-session injection occurs.
Every container and receiver has a finite lifetime and exact owned cleanup.

After a normal candidate includes the repaired helper, run against that exact
image **without source or helper overlays**:

```sh
timeout 180s env -u GOW_PARENT_INPUT_SOURCE -u GOW_PARENT_INPUT_SHIM \
  GOW_AUTHORIZE_PARENT_INPUT=1 GOW_PARENT_INPUT_IMAGE=sha256:<normal-candidate> \
  uv run python -m pytest --no-cov -q -rs \
  tests/integration/runtime/parent_input/ \
  --basetemp=/tmp/g09-parent-candidate
```

Unset authorization/image prerequisites cause a skip, not input acceptance.
A release gate must require every required parametrized case to pass with zero
skips and retain its actual receiver/cleanup files. Default local pytest cannot
substitute for this image-bound run. `Qualification.run` automatically invokes
the maintained suite before native44 frontend/receiver/emulator execution. The
native `run parent-input` command uses the same bounded check. Both use the existing
authorized native SSH target, selected render node, installed Wolf driver volume
and fake-udev; they do not require native NVIDIA devices on the workstation.
The remote networkless diagnostic driver stages pytest and its pure Python
dependencies separately from the consumer: consumer imports remain installed
`/opt/gow-full-x86` with no source/helper overlays. Local image operations retain
the snapshot's configured Docker selection. Both gates select the verified
image/build and reject failures, skips, missing or duplicate cases and wrong
candidate receipts. Legacy43 does not acquire this LabWC-only gate.

The maintained remote pytest driver is limited to4GiB memory, equal total
memory-plus-swap (no additional swap), two CPUs and512 PIDs. Each producer,
consumer and held-source control has the same memory/swap/PID limits and four
CPUs. Before pytest starts, the driver verifies its exact Docker identity,
owner and configured limits against actual cgroup-v2 values. Each child waits
behind a one-line stdin admission gate. Its shell announces the held gate on
stdout before the driver inspects Docker identity, avoiding a race with
asynchronous container creation. Docker and kernel checks must complete before
the original graphics/input command starts. Both readiness and inspection
consume the original deadline; no timeout is reset or extended.

The producer gate uses its owned stdin pipe. The installed consumer
waits on `/shared/resource-admitted`; the driver publishes that file
atomically only after both Docker observations and kernel limits agree.
Saved recovery first projects container identities and mounts, then
inspects the full record only for containers using the retained root.
Unrelated Docker configuration does not consume the recovery query
budget or supply cleanup authority.

The parent recipe starts the fixed installed `parent_input_probe.py`
launcher. The receiver does not depend on the session working directory
being the package directory. Keep the bounded LabWC exit tail with the
private consumer streams even when LabWC exits zero; its primary child
can fail before the first receiver observation.

Retain `driver-resources.json` and every `producer-resources.json`/
`consumer-resources.json`, including the held-source consumer, alongside the
matching cleanup receipts. Retained review rejects missing, mismatched,
unbounded or unreleased child admission even if all twelve pytest cases pass.
These are resource-only diagnostic-driver changes, not application/runtime or
native-parent-input overlays. The focused local gate tests use independent
modeled Docker/kernel responses and real gated child processes to prove
admission/refusal; only the actual native image-bound run proves real Docker
and kernel enforcement.

Retain `parent-input-report.json`, its referenced pytest XML and per-case
candidate, receiver and independent container-cleanup evidence. Local review
resumption reads those original private files again. Visual acceptance cannot
replace failed parent input or missing, changed or overlay-bound evidence.
The combined stock cases must additionally retain both successful ordinary menu
chords, normal stock exit and its independent `gameStop` receipt, absence of
parent-key reflection in the final device, the single final-pointer control,
held-Guide+B source withdrawal and terminal parent-display teardown receipts.
The loss control terminates only its authenticated probe peer while the real
stock menu chord is held. Retained final events must show Shift/F1 press and
automatic release, with no fixture-generated release. Parent key/button state
must stay held through source loss and be recorded at terminal display teardown.
Missing combined/disconnect evidence remains a failed gate, even if pytest exits
zero. The terminal teardown case is not physical Moonlight-disconnect acceptance.
The remote driver currently supports the native root default Unix Docker
endpoint and its installed Nix CLI closure; explicit host/context/TLS endpoint
overrides refuse rather than silently selecting another daemon. No alternate
consumer image is substituted.

The cases cover press/release/modifiers, button/wheel, absolute and relative
movement once, actual child pointer locking and return to absolute mode, and
held-key focus loss/release/return. Source-only cases have no evdev source.
The separate combined cases retain actual stock gamepad/Guide behavior, no
final-evdev reflection and abrupt source loss while parent input remains held.
Neither seam qualifies Moonlight disconnect/reconnect or physical client input.

Ticket09's earlier ten-case experiment used an explicit source/helper overlay,
not the no-overlay command above. Original-filter failures, fixture failures
and the direct-route duplicate-pointer failure remain recorded in
[input research](../docs/completed/specs/batocera-v44-upgrade/research/client-keyboard-pointer.md).
Overlay experiments also exercised combined stock behavior, source-owner loss
and final withdrawal after whole-display teardown. They did not prove Moonlight
reconnect or baked-image acceptance. The final normal images received their own
required qualification, as recorded at the top of this guide.

Native44 packaging compiles the LGPL-2.1-or-later library with public headers,
source, notices, license texts and
[replacement instructions](../build-assets/native-parent-input/BUILDING).
Existing project code stays LGPL-3.0-only. Destroying a private producer is
whole-display teardown, not physical-client disconnect/reconnect proof.

For explicit source-mounted public-API/loader and offline compiler controls:

```sh
GOW_AUTHORIZE_PARENT_INPUT=1 uv run python -m pytest --no-cov -q \
  tests/integration/runtime/parent_pointer/test_library.py
```

These controls use the cached compiler image, not the normal candidate. They
exercise nested event contexts, non-Wayland movements, symbol/preparation refusals,
real descendant loader restoration and the actual native-library packaging
compiler. They do not count as image qualification or physical-client evidence.
The retained [integration research](../docs/completed/specs/batocera-v44-upgrade/research/client-keyboard-pointer.md#maintained-library-and-scoped-license-integration)
separates those results, actual modified-library replacement and final-image gates.

Prepared-file control cases run the real `StockShortcutService` start, stop and clear
requests against app-owned JSON beneath a private `/run` fixture. Only the fixed
installed-script path and unavailable stock/kernel input APIs are redirected.
The clear executable calls the production helper's `main`, including permanent
numeric confinement and credential checks before filesystem access. Snapshot
receipts come from the generation itself. Clear removes unchanged recorded
files and skips changed, replaced, symlinked, multiply linked or foreign-owned
files; newly created unknown files survive. Clear is not transactional and those
skips are not errors. Count, individual/aggregate byte, ownership and link-count
refusals occur before stock construction. A refused helper's nonzero exit also
causes the parent's ordered-cleanup error, which the tests retain rather than
calling it a successful generation. Process reap, grant/control/socket removal
and exact parent FD counts are checked separately. These ordinary-resource
tests do not establish real input-device, installed-stock or consumer behavior.

The stock-LabWC receiver regressions exercise the maintained fixed-pad/root-stock
producer with real Unix control packets, owned helper children and configuration
files. The positive loss/recreation case keeps the original scenario body,
observes the F9/F10 context canaries, exact disconnect releases and first-use
recreation, and forbids application-owned UInput or evmapy. SDL tests use the real
consumer event reducer around an external SDL ABI boundary; process/socket tests
independently observe backend, focus, held state and normal child reaping.

Native context tests use stock44's `/var/run/hotkeygen.state` envelope. The root
observer returns actual inode, owner, mode and bytes; the app validates
those observations directly without reading the private file. Root or the configured
app UID may own the state, while foreign-owner observations, unsafe modes,
symlinks and replacement during a read refuse. Legacy43 keeps
`/var/run/hotkeygen.context`. A real failing stock-command child must remain the
primary failure when the subsequent owned-context observation also fails.
The published `context_failures` record retains both ordinary failures without
duplicating the case error. Fresh observation cancellation propagates unchanged;
real socket and signal cases verify private publication and owned cleanup.
Failed stock commands retain separately labeled stdout and stderr tails in that
private error record. Each tail is limited to 1,024 Unicode code points, with the
original code-point count and an explicit truncation flag. The signed exit status,
five-second invocation bound and failure verdict stay unchanged; successful
commands do not retain their streams. Keep these private reports private: output
fragments can contain application data.

The finite root transport tests drive the production prepare/eight-phase/close
path, including fatal creator withdrawal and retained-duplicate refusals. Public
host coordinator tests independently join literal root/kernel and application/SDL
observations; all five ordinary receiver rows cannot replace the eight phases.
Malformed, stale, reordered, leaking, stuck, privileged, wrong-GPU and incomplete
removal evidence fails while raw bytes and independent owned cleanup survive.
Root filesystem tests collect actual root-owned0600 durable results after init
exit, refuse changed seeds, links, modes, owners and parent-directory replacement,
and retain malformed JSON without calling it a pass. These are local behavioral
tests around external kernel/display/stock boundaries, not native qualification.

The real-file collection lifecycle also starts before the diagnostic seed:
startup bytes remain available while a `None` binding and no application report
produce neither a false failure nor invented root proof. Once the legacy
transaction is bound, its durable root bytes remain collectible after actual
init exit even without an application report. Report-present and malformed
non-None-binding refusals stay strict; native early-collection policy is unchanged.
Malformed root bytes remain retained and both public host reducers reject them,
without making an incidental backend inspection flag the malformed-data contract.
Root collection refusals assert the private error's operation, exception class
and errno. The exact preseed response includes an empty `collection_failures`
list; later invalid-binding responses must still refuse root proof. The legacy
seed fixture models the canonical `integration.py run transport/lifecycle
--manifest-version 1` argv and independently rejects changed host and reader
commands, changed configuration and the wrong image selection.

Local input cases and feature-owned executable fixtures live beneath
`tests/integration/local/runtime/input/`; isolated input cases remain in
`tests/unit/runtime/input/`. Acquisition, legacy broker/worker, stock lifecycle
and shortcut protocol/generation groups retain their original prerequisites.
Numeric credential, root-directory and private mount fixtures still require
their explicit privileged authority; selecting a directory does not grant it.

The modeled-stock helper keeps normal site startup and application subprocess
tracing. It checkpoints the active Coverage collector before closing its real
parent control socket, including prepared-state refusal. Otherwise parent EOF
cleanup can send TERM during exit-time lazy database initialization. Collection
stays active through interpreter exit; the contribution audit still requires
every complete branch fragment without filtering or repairing failed shards.

`runtime/input/shortcut/test_directory.py` calls production working-directory preparation
against a fresh owned filesystem under `/run`, never the global evmapy directory.
Creation sets the actual application owner and private mode. Reuse preserves
existing content, inode and permissions. Foreign ownership, writable ancestors
or children, links and nondirectory collisions refuse without changing the
existing tree or link target. The privileged fixture checks live descriptor
closure and removes only its own temporary tree. These checks need noninteractive
sudo through the existing coverage adapter, not stock input devices or a mount.

`runtime/input/lifecycle/test_stock_details.py` runs in the default local suite with the pinned dev-only
`dbus-fast==5.2.0`, `dbus-daemon` and `dbus-send`, as an ordinary user. It owns a
private temporary Unix bus and a separate synthetic service. The public
`read_stock_details` reads daemon-derived owner/PID/UID and normalizes actual
nested Variants and uint64 dictionary keys before existing shortcut admission.
Wrong shapes, method errors and missing owners refuse; signal-driven barriers
check connection withdrawal and FD closure, followed by child/socket cleanup.
Only stock's two routing constants are modeled. A restored test-process-only
`os.defpath` adjustment supplies Nix's real `dbus-send` directory while retaining
the usual defaults. This is not unmodified-default host CLI, stock daemon,
kernel input or native evidence. No ignored research files are test inputs.
For an ordinary standalone protocol/cleanup smoke, run
`uv run python tests/integration/local/runtime/input/lifecycle/executable_fixtures/stock_details.py smoke valid`.
The same command accepts `malformed`, `error`, `missing-owner` or `cleanup-error`;
the last raises a deliberate observer failure while its real children are live.

Historical [remaining-libretro ticket04](../docs/completed/specs/wolf-integration/tickets/04-remaining-libretro-regressions.md) records SNES/Snes9x and Atari2600/Stella observed-exit passes, a genuine Mega Drive no-media skip, and separate same-image NES/frontend/receiver controls. [DuckStation ticket05](../docs/completed/specs/wolf-integration/tickets/05-duckstation-regression.md) records independent OpenGL/Vulkan passes with the supported no-bezel fixture. [Xemu ticket06](../docs/completed/specs/wolf-integration/tickets/06-xemu-regression.md) records selected startup and Guide+Start exit using stock HDD state only in owned disposable userdata. None of these subset passes alone completed the old six-backend baseline or qualified public media templates.

Default pytest selects `tests/unit/` and `tests/integration/local/`, including
local `build/`. The configured recursion exclusions preserve pytest's defaults
except the `build` name. Builder, packaged-runtime and Wolf tiers remain explicit
selections and retain their original prerequisites and authorization.

Within each tier, feature folders own their tests and executable fixtures.
Local `host/` holds shared settings and owned-root guards; `tooling/` holds the
code-line checker's command tests. Native transport, operations, coordination,
reports and validation own their corresponding helpers. Local `processes/`
contains only the executable installer, inert sleeper and existing privileged
measurement adapter shared by native and runtime tests. That adapter still
requires the original separate privilege grant. Runtime input and emulator
families share only their inert `runtime/processes/sleeper.py` child.

Keep `tests/assets/input/` at its packaging-bound path. The normal runtime-input
manifest installs its direct regular files by basename. Media catalogs and
Windows SDL source/build fixtures stay under `tests/assets/` with their shared
host, builder and packaged consumers. See the
[test-tree audit](../docs/completed/specs/python-structure/tickets/24-test-tree-collection-audit.md#progress)
for the complete family disposition and preservation evidence.

## Tiers and prerequisites

| Tier                            | Current entry point                                                                                       | Prerequisites and effects                                                                                                                                                  | Proof limit                                                                                                         |
| ------------------------------- | --------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Host logic                      | Media and native pytest commands below                                                                    | Python3.14 and pytest; temporary files, delivered stdlib helper and bounded owned subprocesses only                                                                        | Configuration, lifecycle and ownership logic; never native evidence                                                 |
| Local CLI smoke                 | `tests/integration/local/runtime/emulators/media/cli_smoke.py` and `batocera-gow-native list`             | Installed host environment; no content mount, target or SSH needed                                                                                                         | Actual local CLI behavior only                                                                                      |
| Image/runtime fixtures          | `tests/integration/builder/` and `tests/integration/runtime/`                                             | Each suite's image, builder, native-device or container prerequisites; separately authorized                                                                               | Actual loader/session/assembly checks, not a six-case native exit gate                                              |
| Native frontend/receivers       | `batocera-gow-native run --authorize-native frontend/full receivers`                                      | Separately authorized target/state/input/cleanup, exact already-loaded diagnostic image, injected content sources, existing profile and qualified native prerequisites     | Qualified normal ES plus five receiver cases only; no emulator exit coverage                                        |
| Native NES/FCEUmm smoke         | `batocera-gow-native run --authorize-native nes/fceumm`                                                   | Same inspected lifecycle plus existing read-only NES media and suite-owned pad/profile; exact verified packaged image/source required                                      | Qualified selected NES launch/display and observed Guide+Start exit only                                            |
| Native remaining libretro smoke | `batocera-gow-native run --authorize-native snes/snes9x`, `megadrive/genesisplusgx` or `atari2600/stella` | Same lifecycle, stock-declared read-only media and exact selected core; exact verified packaged image/source required                                                      | Current44 passes all three; historical legacy Mega Drive no-media skips remain untested on their recorded images    |
| Native PS1/DuckStation smoke    | `batocera-gow-native run --authorize-native duckstation/opengl` or `psx-vulkan-smoke`                     | Same inspected lifecycle, immutable image/original supported PS1 selection and read-only BIOS; independent disposable state/evidence per renderer                          | Both renderers passed observed native exit; undecorated PSX fixture, image-bound proof below                        |
| Native Xbox/xemu smoke          | `batocera-gow-native run --authorize-native xemu/stock`                                                   | Same lifecycle, mounted supported Xbox disc, read-only MCPX/compatible BIOS and verified stock seed copied only into owned userdata                                        | Current44 selected guest startup/stock exit reviewed; no menu/gameplay/client claim; legacy image-bound proof below |
| Native shipped MrBoom smoke     | `batocera-gow-native run --authorize-native mrboom/wayland` or `mrboom/x11`                               | Selected stock core/datainit, no private media mounts, original launcher/window completion and four independently reviewed captures;44 additionally requires its root hook | 43 requires X11 and synchronous stock completion; existing44 acceptance does not qualify changed sources            |
| Full native regression          | `batocera-gow-native run --authorize-native all`                                                          | Frontend/five receivers/eight diagnostics and all nine variants, including separate DuckStation GL/Vulkan, MrBoom and selected Canary                                      | Every row/evidence/cleanup and required review must pass;44 retains its independent parent-input gate               |

## Operator sequence and current verification

The historical [Wolf-integration completion](../docs/completed/specs/wolf-integration/completion.md) records complete old-layout regression and explicit expanded replay. Frontend, five receivers and six eligible emulator variants passed; Mega Drive genuinely skipped without compatible media. Expanded replay passed the same six qualifications but correctly left `full_regression_gate` false. Independent review checked captures, selected inputs, resource absence and unchanged beta configuration.

Earlier successful behavior with lossy standalone captures could not authorize replay. A separate expanded attempt failed before input because reproduction used a host-only catalog default. The repair selected the installed stock catalog and canonical mounted view, not weaker validation or changed runtime/profile state. Those failures remain unchanged. Current43/44 acceptance is separate; [current tooling](../docs/current/tooling.md) owns source-measurement scope and historical exceptions.

1. Synchronize the installed package and locked host/development dependencies with root `uv sync --locked`. Use Python3.14 for tests outside Docker; NixOS explicitly sets `UV_PYTHON` to its Nix-provided interpreter and `UV_PYTHON_DOWNLOADS=never`. Check `uv run python --version` before testing. Builder and stock container interpreters remain unchanged. Historical Python3.12/pytest8.4.2 runs below predate this host setup; current configured pins are in `pyproject.toml`.
2. Run default local-safe checks and no-effects planning. They must not contact Wolf, load native settings or launch Docker/build/native work.
3. Separately authorize builder/image checks and an explicit build. Native sessions use the selected stock-verified image's build record and original-input metadata; host source edits do not force a new image build.
4. Configure target/content/artifact settings, verify shared-root ownership and actual configured Wolf/Pulse health, and explicitly authorize the native target and resource root.
5. Retain the report and every referenced artifact. Review the full gate, independent cleanup, actual PNGs and coverage, not merely shell exit status. Preserve failed attempts; never retry or choose another candidate to erase a failure.

### Host, builder and packaged runtime

From the repository root, after the [root environment setup](../README.md#commands):

```sh
uv sync --locked
uv run python --version
# Defaults to tests/unit and tests/integration/local only.
scripts/run-tests.sh
uv run python tests/integration/local/runtime/emulators/media/cli_smoke.py
uv run batocera-gow-native list all
```

The script saves the terminal transcript as `pytest.log` and pytest's result
report as `junit.xml` in a new private `output/test-runs/<UTC time>-pytest.<suffix>/`
directory. It prints that path before running pytest, so the log can be opened
during the run. The suffix keeps simultaneous runs separate. A failed test still
returns a nonzero exit status; an interrupted run may leave only a partial log.
Local integration diagnostics without an explicit output override go in
`diagnostics/integration/<test-module>/<test-name>/` inside the run directory.
The native runner keeps its run ID one level deeper so multiple invocations
from one test don't overwrite each other. Live Wolf tests still use one shared
native session directory for the whole run. Pytest fixture scratch stays in its
usual temporary location. Direct `uv run pytest` does not use this layout.

No `PYTHONPATH`, adjacent requirements file or wrapper-created environment is needed. Root imports and collection do not load dotenv or validate SSH settings. Explicit native collection is also safe:

```sh
uv run pytest --collect-only tests/integration/wolf
```

The host suite uses owned temporary files, modelled transport/clock boundaries and bounded local subprocesses. SDL/ALSA/Xvfb prerequisites can cause explicit host skips; such skips do not prove a target capability. [Optional application coverage](#optional-application-coverage) is diagnostic information, not an acceptance gate.

On hosts whose libraries are outside the dynamic linker's search path, select
existing libraries explicitly with `GOW_TEST_LIBX11`, `GOW_TEST_LIBSDL2` and
`GOW_TEST_LIBASOUND`. `GOW_TEST_ALSA_CONFIG` selects the existing host ALSA
definitions. Unset values retain automatic discovery and the normal definition
path; a bad explicit selection fails rather than becoming a prerequisite skip.
Choose libraries matching the host Python process's architecture and glibc ABI;
a newer Nix store library is not necessarily loadable by that interpreter.
The ALSA case copies only the project configuration into its owned temporary
directory and redirects its stock-definition include there. It does not modify
host paths or packaged configuration. SDL exercises logging and logger
restoration only; ALSA evaluates session routing and hooks without opening an
audio device. Authenticated owned Xvfb tests use private authority and dynamic
display selection, not the operator's display.

Subprocess programs live in maintained `.py` fixtures beside their owning suites. Local helpers use the adjacent `*_executable_fixtures/`, `runtime/diagnostics/emulators/{media_helpers,probe_helpers}/` packages; container helpers live in `integration/runtime/executable_fixtures/`. Tests execute the files directly, or copy their unchanged bytes when an external command name or disposable package layout is part of the scenario. Scenario inputs travel through arguments, environment variables or data files, not generated Python source. The helpers retain real process trees, signals, descriptor/mapping lifetimes and interpreter isolation, and remain outside the final image. Ruff, mypy and Basedpyright check these files under the existing `tests` selection. The [Python fixture standard](../docs/standards/python.md#executable-test-fixtures) distinguishes executable programs from string test data.

Maintained packaging selects `startup.py -- entrypoint.sh` as the normal image
entrypoint. Its immutable image selection chooses a complete integration, not
only a display server. Legacy uses `legacy_input.Broker`, `LegacySession`,
stock contexts and the final-event XTEST worker. Native bypasses that worker
and retains `NativeSession` ownership of private udev, stock D-Bus/hotkeys,
controller/shortcut lifecycle, parent keyboard/mouse forwarding and final-seat
admission. Shared state, process/node ownership and publication utilities do not
select either integration implicitly. Previously published images retain their
recorded entrypoints; source tests do not update or qualify those images.

`integration/local/runtime/session/test_startup.py` observes real native exec/application/descendant I/O
without loading legacy input and real legacy Broker child cleanup without native
compositor facts. Acquisition controls exercise explicit legacy-only keyboard
publication, final/pad priority, actual creator exit and paired remove before
node/descriptor teardown. Kernel metadata/classifier boundaries are modeled:
these tests and stock-interpreter source smokes do not prove Wolf forwarding,
physical client input or installed/native acceptance. Complete image and
separate operator gates remain required for both integrations.

Local startup/state/environment/process tests and their executable fixtures live
under `integration/local/runtime/session/`; display contracts live under
`integration/local/runtime/display/` and `unit/runtime/display/`. Existing unit
LabWC privilege and keyboard-control cases retain their tier under
`unit/runtime/{session,diagnostics}/`. Packaged userdata and session cases remain
under `integration/runtime/{userdata,session}/` with their original isolation
guards and separate authorization. The normal runtime launchers keep their
installed names while selecting the defining `batocera_gow.runtime.session`
and `batocera_gow.runtime.display` modules.

Legacy withdrawal controls also retain a real acknowledged event-reader transfer,
creator SIGKILL/pidfd invalidation, publication removal and descriptor cleanup
through the public Broker loop after its original30second startup deadline.
An armed `terminal-fault` must not restart startup readiness while the actual
poll targets are still live. Nonterminal, failed and aborted diagnostics still
time out; worker EOF retains its original4second closing bound. Only diagnostic
phase completion and kernel metadata/classification are modeled. These controls
do not alter the consumer's original2second final-release/parent-stop budget or
qualify installed/native input.

The legacy `transport/lifecycle` root verifier authenticates PID 1's
ordinary startup arguments and the exact installed dispatcher command,
including the case ID and manifest version. An obsolete direct-probe
command does not establish the owned init. The v44 path keeps its own
native init check and requires a normal live withdrawal instead of the
legacy terminal fault.

Historical rebuilt43 checkpoints are summarized in
[ticket10](../docs/completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md#progress)
and [cleanup research](../docs/completed/specs/batocera-v44-upgrade/research/native-cleanup.md).
They are not the current resume point:

- StockPython3.12 installed imports/resources, selected startup, state preservation
  and refusals passed before graphical/input acceptance. Packaging alone did not
  qualify terminal withdrawal or a later source edit.
- Several frontend/five-receiver passes still failed the combined eight-obligation
  case. Retained failures included typed foreground-XIO refusal, changed final
  creator, unavailable post-terminal metadata and incorrect supplementary-group
  joins. Later absence and healthy infrastructure did not make those runs pass.
- `finish_consumers` and actual consumer/main publication regressions retain real
  authenticated Xvfb fatal-close behavior. Only a complete attributed legacy XIO
  record can explain terminal exit1 after root/app/release/parent/cleanup joins.
  Arbitrary exit1, forced kill, late release, missing parent stop and failed
  authority cleanup remain nonpassing; ordinary/native paths require zero.
- The grammar accepts LF or CRLF at the two expected line endings without
  rewriting private bytes. A controlled real-stock schedule reproduced duplicate
  registration and verified retirement of only a superseded owned registration.
  It did not reconstruct the original native callback ordering.
- Wolf can remove the whole owned `udev` tree after container exit. HOST accepts
  only whole-tree ENOENT under unchanged home/marker identity with retirement
  provenance and independent sysfs absence. DATA-only absence, replacement,
  symlinks, reappeared publication and other errors refuse.
- Receiver authorization joins the actual receiver's independently inspected
  identity/groups, not the confined Worker's groups or the supervisor pidfile.
  Missing required-exit attachments still fail even if a console contains a line.

Local controls and source/interpreter smokes remained separate from ordinary
rebuilt-image qualification. Final same-source images now have their own full
machine matrices and operator acceptance. Raw Mounts-order and Pulse endpoint
differences remain separately classified, not dropped from protection records.

Builder and packaged-runtime tests are not default host checks. Separately authorized examples:

```sh
sh tests/integration/runtime/run-runtime-tests.sh
tests/integration/builder/run-assembly-fixtures.sh
# Explicit build; native fixtures never invoke this for you.
uv run batocera-gow-build --working-tree
```

Run the mounted-runtime launcher as an ordinary user in the prepared uv environment. It builds and installs the current wheel offline into private run output, then uses it with the cached `GOW_BUILDER_IMAGE` (default `batocera-gow-full-experiment-builder:trixie`) in networkless disposable containers. `DOCKER='sudo -n docker'` selects the noninteractive Docker route when needed. Select the actual pinned archive with `GOW_STOCK_ROOT_TAR` if lookup is ambiguous. The `SYS_ADMIN`/AppArmor exception stays inside the mount-capable fixtures.

Ordinary controls and unit cases run as the invoking user, on a Linux host Python with `os.pidfd_open`. The two unit cases that clear capability bounds run in a separate builder container, without the mount exception. Supply `GOW_TEST_LIBASOUND` and `GOW_TEST_ALSA_CONFIG` when the host cannot discover compatible ALSA inputs. The launcher retains separate logs and JUnit results in one timestamped `output/test-runs/` directory. This checks the mounted fixtures and host controls, not an actual installed Batocera image or Wolf session.

Publication behavior belongs to local-safe pytest and grants no publication permission. Assembly fixtures exercise complete disk extraction, metadata, stock inventory and exact Docker-save/load comparison; no test installs host packages or prunes Docker storage.

Local builder contracts live under `tests/integration/local/builder/`, with
snapshot/archive, stock extraction, additive packaging and saved-image cases.
Host build boundaries live under `tests/integration/local/build/`. The deliberate
builder tier groups its real disk, admission, preservation and dispatch fixtures
under `tests/integration/builder/assembly/`. Its wrapper invokes `assembly.cli`.
The separate `installed/builder.py` helper accepts an explicit noneditable
installation and selected fixture tree. Its bounded mode runs only the existing
filesystem-admission and derived-save cases, not the full fixture route.

Normal builds deliberately retire consumed stock/SHARE archives and superseded final TARs when they are proven unused. Do not assume historical archives exist or recreate giant generations as fixture caches. The real assembly fixture creates its own tiny inputs; mounted stock-root fixtures still require an explicitly available owned archive. Exact-image packaged checks and normal preservation evidence use the selected Docker image and compact evidence instead.

Build lifecycle regressions cover a non-current immutable-tag collision after A -> B, tag-query failures, and actual filesystem write failures for retention/availability metadata after promotion. They assert retained exact tag identities, durable selection and matching usable preservation evidence. A nonzero post-promotion reporting error is not a failed image build or permission to discard its selected archive.

Tiny build lifecycle fixtures explicitly select owned proc/sys inventories. Proc exposes the actual test process and threads, including real open descriptors, mappings and mounts; sys has an empty loop inventory because these fixtures allocate no loop devices. The real scanner still reads those inputs and the subprocess-backed Docker store. Unrelated workstation users or unavailable sudo must not control assertions about isolated fixture cleanup. Normal CLI regressions cover failed verification with unchanged last-good selection and preservation evidence, while actual readers and incomplete owned visibility must still defer candidate retirement. Operator bytes survive cleanup after the owned reader or fault is released. Production scans remain workstation-wide and fail closed.

Release-aware build tests cover the two closed selections, release/CPU/display-bound
build IDs, immutable collisions, matching per-image evidence after global archive
retirement, and release/account-bound state preservation. Build
explicitly with `--profile batocera-v43.1-generic` or `--profile batocera-v44-v3`;
`--input-image` reuses the selected official compressed archive only after both
pinned hashes pass. Both images copy identical runtime source and a separate
root-owned `image-selection.json`. Production checks use each image's own stock
Python (3.12 for43.1,3.14 for44), launcher imports and resources. In a networkless
owned no-bind container they exercise real stock SHARE initialization, repeated
initialization, foreign release/account refusal, invalid/missing startup
configuration and unavailable prerequisites. This is packaging/state proof,
not normal44 LabWC startup or final43.1 frontend/controller regression.

Local closure artifact tests consume modeled Nix responses through actual
commands and tar/filesystem operations. Both selected profiles preserve unique
payload bytes, executable modes and recorded hashes. Native assembly supplies
only common util-linux, with no optional display outputs; missing common support
or required legacy outputs refuses configuration publication. The tests do not
pin export order or qualify Nix package contents. Actual pinned Nix roots,
requisites, exports and the exported setpriv executable require the bounded
[dependency smoke](../docs/completed/specs/batocera-v44-upgrade/research/native-display-dependencies.md).
These local closure tests alone do not establish stock preservation or native rendering.
The later [normal44 server result](../docs/current/app.md#v44-v3-server-qualification) records actual image-bound scope.

`tests/integration/runtime/stock/libraries/stock_runtime_tests.py` and `tests/integration/runtime/stock/input/stock_context_tests.py` requires an authorized disposable exact image without content/state/source binds and tests packaged loader/library/configgen behavior, not native renderer or exit. `tests/integration/runtime/session/wolf_session_tests.py` requires an actual Wolf session for shared memory and negotiated display sizing. Never run destructive mount fixtures directly on the host or treat stock/GPU/session prerequisites as host-safe. See the [root build instructions](../README.md#local-image-build). The builder project interpreter is stock-aligned 3.12.8 in `/opt/batocera-gow`; Debian's OS interpreter remains untouched. Actual disposable stock Python 3.12.8 imports of Pillow 11.0.0, evdev and pyudev 0.24.3 passed during cutover provisioning. That import observation is not a new staged-runtime build or native acceptance result.

When running standalone stock suites, copy the complete `tests/integration/runtime/stock/` hierarchy, including its shared `conftest.py` and feature-owned executable directories, into the authorized disposable container. Select `stock/libraries/stock_runtime_tests.py` and `stock/input/stock_context_tests.py` explicitly. For the separate Wolf suite, copy `session/wolf_session_tests.py` with `session/executable_fixtures/` and select that module explicitly. Do not pipe modules through stdin; helper paths are relative to `__file__`. The mount-capable runtime runner already mounts the complete tests tree read-only, so its helper files need no additional mount or image build.

The Docker context allowlist and builder read-only mounts expose only declared source, build assets, test assets and manifests. They do not expose checkout `.env`, `.git` or caches. Private settings belong to host invocation snapshots, never builder/runtime staging.

### Windows SDL controller diagnostic

[`probe.c`](assets/windows-sdl-probe/probe.c) is a standalone Windows console observer for the Wine input layer used by Xenia Canary. It statically links SDL2.32.2 from Canary's pinned SDL source, not Batocera's native Linux SDL. Its MinGW/CMake build is not byte-identical to Xenia's MSVC build. Each run reports the source revision, runtime SDL version, compiled input backends and selected backend hints. The DirectInput hint is `SDL_DIRECTINPUT_ENABLED`; an unset hint or compiled backend does not establish live device discovery.

Ordinary image builds package this observer and the separate Canary first-use helper in stable `/opt/gow-full-x86/windows-support/`. The application does not inherit the cross-builder, CMake, MinGW or pytest. To produce a separately admitted full export for `scripts/build-image.sh --windows-support PATH`, use:

```sh
# Requires a local Docker Unix socket and network access for builder dependencies.
# Select a new output directory; existing destinations are refused.
scripts/build-windows-sdl-probe.sh output/windows-sdl-probe/manual
```

The builder verifies the original upstream SDL archive checksum and exports both executables, the pinned upstream source archive, matching project source/build inputs, compiler/package information and license notices. Exports are caller-owned and private. Ordinary staging admits their PE/source/legal/build records before installing read-only application support. It does not generate a checksum of the built diagnostic. The command leaves a diagnostic artifact image and Docker build cache, but creates no Wolf application or runtime image. Generated artifacts stay under `output/` by default. The Xbox 360 XNA tester is not downloaded, bundled or required. `--first-use-only` remains a narrower helper build and cannot supply an ordinary full-support export.

For Zed or another clangd-based editor, export the matching Windows development headers and compiler settings:

```sh
scripts/setup-windows-sdl-probe-editor.sh
```

The root [`.clangd`](../.clangd) selects `output/windows-sdl-probe-editor/compile_commands.json` only for this probe. The setup helper reuses the existing diagnostic Dockerfile's `build` stage, enables CMake's compilation database inside a disposable networkless container, and exports its SDL headers, generated configuration headers and MinGW headers. Host paths are generated for the current checkout; clangd parses the original target definitions and include order with an explicit Windows target, not the host's Linux headers. No compiler or SDL package needs to be installed globally.

The helper requires the same uv/Python setup as the other scripts and Docker access; an uncached builder can download its public dependencies. Re-run it after changing the diagnostic build configuration, moving the checkout or removing its generated editor output. Previous SDK exports remain for manual cleanup, while the selected database changes atomically. The temporary container is removed. This setup does not change the diagnostic's source/build files, the selected Batocera image/build ID, GHCR or Wolf. If Zed retains an old diagnostic after setup, restart its C language server.

Run the installed controls through the maintained integration command against each intended ordinary image:

```sh
OWNED_ROOT="/tmp/gow-native-$(uv run python -c 'import uuid; print(uuid.uuid4().hex)')"
uv run batocera-gow-native run system/windows-sdl/virtual system/windows-sdl/empty \
  --target local --host-root "$OWNED_ROOT" --mode packaged \
  --project-root "$PROJECT_ROOT" \
  --build-manifest "$BUILD_MANIFEST" --stock-manifest "$STOCK_MANIFEST" \
  --authorize-native --native-authorized-target local \
  --native-authorized-root "$OWNED_ROOT"
```

Each leaf runs under the actual application account and selected stock
Wine after production loader setup. It uses its own executable home and
prefix, with PID 1 responsible for adopted children. It needs no Wolf
session, host media, input device, persistent userdata or executable
bind. Both controls set and verify `SDL_DIRECTINPUT_ENABLED=0`.

- Virtual requires one recognized in-process SDL controller and ordered
  neutral, A-plus-left-X and release samples in both raw and mapped
  records. The summary must agree and the observer must exit 0.
- Empty attaches no device. It requires only runtime and summary records
  with zero devices and transitions, and the observer must exit 2.

The runner retains the original observer exit and both stream EOFs
separately from later reaping and cleanup. A successful payload or EOF
seen only during cleanup cannot pass. Missing companions, malformed
observations and unexpected exits fail rather than skip. Neither control
proves Winebus discovery, Xenia guest response or physical Moonlight
forwarding. Source-only development checks compare the compiled inputs
used by the selected cases. Unrelated System leaves do not acquire an
SDL prerequisite.

For a separately authorized live investigation, use the selected image's inspected stock Wine command with the **actual Xenia process's application UID, supplementary groups, Wine prefix and generated environment**, including its SDL mapping and backend hints. Do not copy the device-free control's disabled-DirectInput hint into a live investigation. A default root `docker exec` shell or a newly initialized prefix is not equivalent. Do not dump that environment into logs. Wine can update prefix state even though the observer itself changes no settings, so live-prefix use requires explicit permission.

The observer accepts `--duration-ms N`, from 1 to 120000, default 15000. Hold A, release it, then move and release the left stick while it samples. JSON Lines describe device GUID/name, recognition, active mapping, open errors, initial/changed raw and mapped states, and transition counts. Keep reports private because device identities/mappings can be personal. Create evidence files with owner-only permissions. Sampling is every 10 ms, not an event-complete recorder; brief pulses can be missed and axis noise can increment counters.

The no-window observer dispatches its own thread's Win32 queue before SDL
sampling. SDL's joystick-only initialization does not run the video subsystem's
Windows message pump; RawInput enumeration can succeed while queued `WM_INPUT`
packets never update button/axis state. The drain is bounded to256 messages
and2ms per sample. Runtime metadata identifies the pump and records
`SDL_JOYSTICK_THREAD`; changed states carry `ticks_ms`, and the summary counts
dispatched Windows/RawInput messages. These timings describe observed changed
samples, not an event-complete or measured10ms sampling guarantee. No window,
foreground acquisition, SDL backend override or guest-environment change is
introduced.

- Exit 0 means observation completed after seeing a recognized controller, **not** that buttons worked.
- Exit 2 means no recognized controller was seen. Device records distinguish an unmapped joystick from no device.
- Exit 1 means an initialization, device, bounds or output error. Exit 64 means invalid arguments.
- `--self-test` creates only an in-process SDL virtual controller and validates the diagnostic. Its success is not a live-controller result.

Bounds are 16 simultaneous devices, 128 raw buttons, 64 axes and 16 hats per device. Unsupported bounds fail instead of silently truncating observations. The observer does not capture keyboard input, grab devices, vibrate controllers or override inherited SDL backend hints. It has no game window, so a passing observer does not rule out Xenia-specific focus, controller-slot or guest-input problems.

### Xenia Winebus readiness

[`test_readiness.py`](integration/local/runtime/emulators/xenia/test_readiness.py) exercises release-selected Wine/launcher paths and the guard's public readiness/launch outcomes with checked Wine-process fixtures. Cases cover fresh initialization, deferred registry persistence, normal-policy checks, damaged associations, incompatible update state, failed setup, concurrent first use and bounded failing children. [`test_install.py`](integration/local/runtime/emulators/xenia/test_install.py) verifies44's Wine-only commands, unchanged stock emulator/core/default choices and preservation of overlapping user emulator lists. [`test_overrides.py`](integration/local/runtime/emulators/test_overrides.py) covers scoped installation and preservation; startup contracts cover automatic44 installation and modified destinations, while the mount-capable suite exercises real root/app ownership and publication races.

The historical43.1 [real-Wine implementation smoke](../docs/research/xenia-controller-discovery.md#device-free-implementation-verification) used a disposable verification image on the fixed stock payload. It exercised actual SHARE/profile population and automatic catalog installation, initialized the absent prefix, checked a cold healthy prefix and refused damaged or stale setup without repair. Normal root loader-cache setup preceded application-UID execution. The installed catalog's command prefix reached actual stock launcher help, and the production dependency/resource checker passed. No controller, display, operator media, operator prefix or remote host was used.

The [v44 local mechanics](../docs/completed/specs/batocera-v44-upgrade/research/xenia-upgrade-regression.md#ticket07-actual44-local-mechanics) used a normal stock image with read-only source overlays and uniquely owned disposable state. Actual stock `bin/wine` passed fresh/warm/cold and LF/CRLF/refusal controls as UID/GID1000 after normal loader setup. Startup installed the release-specific catalog: native Edge stock help left the prefix absent; selected Canary initialized it before unchanged stock help. This source-overlay proof did not qualify a rebuilt image, NVIDIA/CUDA, real Winebus input or guest behavior.

That local proof verifies Winebus structure and launch admission, not controller discovery or guest input. Later normal-image07 and final09 acceptance independently establish their recorded controller discovery/menu response, not gameplay. An incompatible existing prefix remains a deliberate refusal, not permission to delete its update state or force an update. Follow the [prefix repair policy](../docs/standards/batocera.md#wine-prefix-initialization-and-controller-readiness).

### Selected44 Canary native investigation

The maintained runner now declares `xbox360-xenia-canary`, selected by
`xenia/canary` on44. Native Edge remains the stock default and bypasses
the unused Wine guard; this explicit Wine case does not qualify Edge or stable
Xenia. It uses existing read-only mounted-media discovery/replay, installed
catalog precedence, stock generation, process/window ownership, ordinary
Guide+Start, independent root callbacks and owned cleanup.

Normal stock `gameStart` establishes the accepted launcher. The existing service
tick then discovers exactly one selected MrBoom, DuckStation or Canary actor and
retains its original pidfd through `gameStop`. DuckStation requires the exact
stock executable, arguments and launcher ancestry. Server-parented Canary also
requires the selected PE/media, application account, exact owned Wine prefix and
accepted launch epoch. Ambiguous, stale or foreign actors cannot supply cleanup
authority. Maintained acceptance only observes that production-selected identity;
there is no diagnostic target-registration RPC. `stock-state` stays read-only.

Canary uses the ordinary image's installed
`/opt/gow-full-x86/windows-support/windows-sdl-probe.exe` and separate
`xenia-first-use.exe`. There is no host-executable setting, diagnostic PE upload
or development executable fallback. Missing or incompatible compiled support
requires an explicit compatible ordinary build. The first-use helper only
declines the exact owned Canary quickstart-browser question without pre-seeding
registry flags; its output is not SDL or guest evidence. The test waits for an
active X11 window from the pinned Canary process before it opens the first-use
Wine client. The disclaimer itself can satisfy this connection check. It cannot
satisfy the later render check. Both helper streams must still reach EOF.

The helper and observer inherit the selected guest's generated environment
except for Wine's one-shot `WINESERVERSOCKET` descriptor token. A new
subprocess cannot reuse that token and reconnects to the same disposable
prefix normally.

The case requires fresh and independently cold launches in the same owned
prefix. Real observer evidence requires ordered neutral, A-plus-left-axis and
neutral-release samples from one recognized controller, with independent raw
button and axis changes as well as mapped transitions. Each session checks live
warm readiness, actual mapped injected CUDA/NVIDIA driver dependencies, ordinary
Guide+Start press/release and neutral input, original process/window loss,
launcher0, the independent root callback/default reset, and closed process
observers. Prefix-process absence is required before the cold relaunch.

The `early-native-exit` refusal sends the stock exit chord before the startup
barrier. It does not run the ordinary Windows input observer or guest-response
capture sequence first. The refusal still requires observed premature exit;
expiration of the startup deadline is not a pass.

Before/action captures require independent guest/title/response review; neither
recognition, counters, pixel differences nor first-use setup substitutes for
guest response. Open all four `xenia-{fresh,cold}-{before,after}-input.png`
captures. In a private mode0600 JSON document, record separate `fresh` and
`cold` objects with literal `rendered_content` and `controller_response`
booleans plus nonempty `before`, `after` and `response` descriptions of those
actual frames and the defined controller action. Missing or negative judgments
cannot qualify the case. The retained selection must also pass its existing
schema/system rules and match the probe's media identity before review
publication, so a stale selection cannot produce a proof that the reusable
consumer would later refuse. Then use the local-only review operation:

```sh
uv run --frozen --no-sync batocera-gow-native review \
  --review-case xbox360-xenia-canary \
  --project-root . \
  --review-report EXACT_COORDINATOR_DIRECTORY/report.json \
  --stock-manifest EXACT_BUILD_STOCK_MANIFEST \
  --reviewer REVIEWER --judgments PRIVATE_JUDGMENTS.json
```

The reviewer replays retained raw Windows samples, both original lifecycle and
root callback records, read-only media identity, frames and exact image/stock
bindings. It publishes a separate reviewed report and reusable qualification;
the original evidence remains unchanged. Source/stock replacement binds and
experimental reports are rejected even when their machine case passed.
Unreviewed Xenia cannot pass the full regression gate or publish reusable
qualification. The installed qualifier consumes this report through the
repeatable `--reviewed-native` option described below.

Ticket07 is Done with normal no-source-bind Wine/GPU/controller/selected-guest
fresh/cold response and stock-exit evidence. Final09 independently repeats the
selected native path on normal D. [Xenia research](../docs/completed/specs/batocera-v44-upgrade/research/xenia-upgrade-regression.md#ticket07-owned-native-mechanics-2026-11-28)
retains earlier overlays, observed preloader/reparenting behavior and failures;
those are not substituted for the current normal-image proof. Physical-client
acceptance, artwork/3D gameplay and other titles remain separate. Final rebuilt43.1
has its own qualification and operator sign-off in the release records above.

### Full image qualification

The installed `batocera-gow-qualify` command owns one complete attempt against an already built immutable image. Set up the root locked host/dev environment first, retaining explicit `UV_PYTHON` and `UV_PYTHON_DOWNLOADS=never` on NixOS. It never installs pytest into Batocera, downloads an environment or builds an image implicitly.

Prerequisites are a successful normal current-input build with complete retained saved-image preservation provenance, its stock inventory and staged runtime, the exact local image, Docker access, and an authorized Wolf target with verified shared-root mapping, native capabilities and healthy actual configured Pulse socket. Unrelated family sessions do not authorize interference and do not alone block owned work. An ownership collision, incomplete discovery, changed pinned Wolf ID/start time or failed actual sink/source health stops execution. Configure the same `BATOCERA_GOW_*` native/render/content settings used by the maintained native session. `--env-file` is explicit and settings precedence remains CLI > exported environment > selected file > defaults. The file cannot authorize effects.

When Wolf has no configured app routes, PulseAudio's idle `auto_null`
sink and monitor can qualify service health. The runner checks the
selected server, module, live format, links and volume. It does not
infer an endpoint's format from the server default or treat the idle
pair as proof of a configured session or audible client output.

```sh
# Inert installed help:
uv run --frozen --no-sync batocera-gow-qualify --help
# Separately authorize this target/root and build normally before executing:
uv run --frozen --no-sync batocera-gow-qualify --env-file .env \
  --build-manifest output/gow-full-x86/build-manifest.json \
  --authorize-native \
  --native-authorized-target wolf-test \
  --native-authorized-root /etc/wolf
```

Replace the neutral target with the explicitly approved destination, exactly matching resolved SSH settings. `--image` may add an exact immutable ID conflict check, never a mutable-tag qualification. `--output` selects the private evidence root. The default build record is `output/gow-full-x86/build-manifest.json`; matching stock/runtime inputs derive from its `evidence_root`. An explicitly selected retained build record uses its own evidence, not stale top-level files. Explicit `--stock-manifest`/`--runtime-root` or corresponding settings must match that selection. Qualification output defaults to `output/qualification`.

The command checks canonical source/stage freshness and reuses the build's actual image-bound full preservation evidence. It then runs the configured full local-safe behavioral pytest selection without coverage instrumentation, JSON reports, measurement completeness or percentage receipts. Optional reporting cannot change this behavioral verdict.

Packaged checks execute ordinary checked source ephemerally through stock Python in an owned exact-image networkless container, with no host-source, content, venv or development binds. They import the installed runtime and stock production dependencies, verify the selected catalog/launcher/case inventory and actual stock shortcut APIs, check packaged resources and run supported runtime help plus `check-runtime.sh`. No fake help masks a missing prerequisite. These checks are not GPU, controller, client or live-session qualification.

Only after passing local and packaged checks may the maintained native session prepare/reuse the exact image once. It executes serial frontend, one complete `receivers` group and all nine emulator variants for either supported release. The receiver group retains all five named assertions and eight independent raw root/app diagnostics in the same owned context.43 uses two authenticated X11 roles;44 retains native/X11 roles and all LabWC barriers. Shared PSX selection, stock assertions, mounted-media eligibility, finite budgets, ownership and cleanup remain the existing service's responsibility. No-media rows remain explicitly untested and prevent full required-matrix acceptance; MrBoom cannot become a no-media skip. MrBoom and Xenia machine outcomes remain separate from required independent capture review.

Native44 first runs the maintained upstream-parent keyboard/pointer regression
on that exact normal candidate, without source/helper overlays. A failed,
skipped, incomplete or wrong-candidate parent case prevents subsequent native
cases and full qualification. Native matrix aggregation and retained-review
resumption require the same image/build-bound parent evidence, not a remembered
pass flag or the manual experimental command.

Selected43 retained review uses its X11 receiver and synchronous stock evidence;
it does not require the native44 parent-input report. Both required MrBoom and
Xenia reviews still replay their original private coordinator artifacts before
the final selected-release aggregate can pass.

MrBoom's selected legacy reducer requires the actual top-level X11 protocol to
agree with the authenticated original-window/`gl_sdl` launch observation.
Legacy consumption does not produce the native-only nested display field or
LabWC final route. Native selection still requires its own nested consumption
protocol; neither path falls back to the other path's field. Retained reduction
can diagnose an old failure, but visual review still refuses a failed machine
report. Preserve the original failure and qualify changed diagnostic bytes only
after an ordinary rebuild.

The new run directory and child evidence directories are mode0700; evidence files are mode0600. Retain `qualification-report.json`, `preservation-reuse.json`, `packaged-check.json` and `native/<run-id>/session-report.json` with its referenced required evidence. The aggregate binds source/stage/image identities, actual phase outcomes, preservation reuse, media coverage, drift and cleanup. A required behavioral failure, interruption, missing prerequisite, lost required evidence or unresolved cleanup is nonzero. Optional coverage artifacts are not required. Later unexecuted phases remain not-run. Failed attempts are retained, without retry/fallback qualification or automatic retention cleanup.

The historical [modernization completion](../docs/completed/specs/repository-modernization/completion.md#verification) records the actual installed full qualifier returning0 after local, preservation, packaged and native phases, unchanged inputs and owned cleanup. Independent review checked all13 native reports, retained captures and resource absence without changing Wolf configuration/services. Those historical artifact-hash checks are not current project-hash requirements or v44 qualification.

The temporary startup-cause recorder, relay and diagnostic-only CLI switch are removed. Permanent frontend capture, fixed startup observations, privacy and owned cleanup remain. The earlier ordinary Atari failure remains failed with unknown cause. The separately authorized unchanged full retry passed12 tests with a Mega Drive no-media skip, but selected different Atari media. It is neither exact failed-selection reproduction nor causal repair. Server pixels/synthetic input do not prove client video, heard audio, physical forwarding, gameplay or universal stability.

#### Bounded installed-command proof

[Qualification ticket05](../docs/completed/specs/repository-modernization/tickets/05-qualify-immutable-image.md) records a71-case serial local pass selecting `test_image_qualification.py`, `test_build_boundaries.py` and `test_native_preparation.py`. The installed help returned0; missing native authorization returned1. Earlier console-import exit4 with zero collection and the67-pass/four-failure discovery result remain failed.

Current qualifier regressions execute real tiny-project behavioral pytest children without measurement artifacts. They exercise phase barriers, stale/conflicting selection, behavioral failure, real child/setsid-grandchild interruption/timeout, foreign/unresolved late-created containers, cleanup and honest all-no-media outcomes. The historical ticket above retains its original coverage-consumer evidence; it is not the current reporting contract.

### Optional application coverage

Ordinary `uv run --frozen --no-sync pytest` runs behavioral tests without coverage instrumentation or receipts. [Python test policy](../docs/standards/python.md#optional-application-coverage) owns the behavior-based acceptance rule; there is no numerical coverage gate.

For explicitly requested diagnostic reports:

```sh
uv run --frozen --no-sync pytest --cov --cov-branch --cov-report=json:coverage.json --cov-report=term:skip-covered
```

The optional report includes application lines and branches, including unimported modules. Coverage.py's subprocess patch measures local children using the development environment; it does not install tools into Batocera or authorize integration effects. Reports never replace behavioral, packaged-stock or native acceptance. Qualification runs behavioral tests separately and does not read optional reports, including absent or failed reports.

Keep the Nix interpreter selection exported for uv invocations on NixOS. Without `UV_PYTHON`, the stock-aligned `.python-version` can replace the host environment; `UV_PYTHON_DOWNLOADS=never` prevents downloads but does not select the supplied interpreter.

Keep an explicitly selected `--basetemp` short, for example `/tmp/gow-tests`.
Native integration fixtures create real Unix-domain sockets beneath it; a long
temporary directory can exceed Linux's socket pathname limit before the intended
scenario runs.

The numeric-root stock-shortcut-control and keyboard-seed fixtures pass only
`COVERAGE_PROCESS_CONFIG` through sudo, following the existing envelope-test
convention. A test-only `-I -S` coordinator executes no application code; its
normal-site child retains the same Coverage configuration except for a fresh
private output directory. A UID1000-owned0700 child directory below trusted
root-owned `/run` ancestry permits saves after permanent confinement without
opening pytest's0700 evidence directory to that UID. After the fixture and its
owned descendants exit, root returns each shard as caller-owned0600 bytes to the
selected optional measurement. No `sudo -E`, production import-path change,
exclusion or historical/native merge is involved.

The keyboard-seed executable also owns the temporary parent containing
`OwnedState`'s `test-runs` directory. Removing a case alone does not remove that
root-owned parent; leaving it for unprivileged pytest retention cleanup is a
fixture leak. Existing publication/refusal cases require an empty caller
directory afterward, including the collision case's preserved foreign bytes
until its enclosing fixture lifetime ends.

Keep optional diagnostic scope separate from actual stock-library,
image-preservation and final native acceptance. Historical audited reports and
their contributing runs retain their original meaning; they are not current
acceptance dependencies.

Local boundary tests use owned temporary files, sockets, descriptors, child
processes, archives and synthetic external-service transcripts. Development-only
Pillow 11.0.0 supplies real PNG parsing for blank/content-render refusal cases.
These tests exercise maintained decisions, privacy and ownership cleanup. They
do not qualify stock libraries, GPU output, native input or the final runtime.
Neither this dependency nor the coverage tools are staged into Batocera.
Forcibly terminated standard-library-only descriptor/mmap producers and the
synthetic Docker transcript start Python with `-S`, so interrupted site hooks
cannot leave partial, unrelated coverage databases. Application payloads and SSH
adapters retain normal instrumentation; no application source is excluded.
Use a short system temporary root such as `/tmp` for local socket fixtures;
deep checkout-relative `TMPDIR` paths can exceed the kernel's Unix-socket limit.

Earlier warning-bearing measurements and an unidentified empty historical fragment
are not accepted. [Measurement ticket02](../docs/completed/specs/repository-modernization/tickets/02-application-line-coverage.md)
and [modernization completion](../docs/completed/specs/repository-modernization/completion.md)
record the completed local measurement, audited contributing fragments and
independent full-source line pass. No historical/native data was merged.
Later recorder-free source received a fresh measurement. Current configured
dependencies and later verification are owned by
[tooling](../docs/current/tooling.md#installed-cutover-verification), not by
historical report hashes or copied version inventories.

### Installed cutover local verification

The cutover exercised all five installed entry points' help and regression/expanded planning from a foreign working directory in a disposable independent checkout. Its noneditable installation used declared inputs and private fixture-only Git metadata, not original checkout metadata or a Batocera source tree. Media subprocess smoke covered catalog, ignored-dotenv, absence, private selection/reproduction, overwrite and changed-input refusal. Explicit Wolf collection found13 scenarios; selecting one without authorization failed before settings/transport. Owned paths, ancestor/outside/symlink, remote roots, settings, stdlib payload and freshness consumers were exercised without remote effects. [Modernization ticket04](../docs/completed/specs/repository-modernization/tickets/04-whole-outcome-verification.md) records that historical scope.

The networkless declared-input builder runs installed assembly/inventory with stock-aligned Python 3.12.8; Debian's `/usr/bin/python3` remains 3.13.5. Host dotenv/tomlkit/dependency-injector and pytest are absent from the application environment. A separate builder-test environment supplies fixture prerequisites. Real GPT/FAT/ext4/zstd assembly exercises both roots, FAT/SHARE, metadata/ACL/xattr/hardlinks, unsafe-input refusals and exact Docker-load/save layer comparison. Mount-capable runtime fixtures separately exercise actual stock population, state/process ownership, frontend lifecycle and libasound configuration without network, host state or the daemon socket.

Stock-image probes use unchanged stock Python, Pillow, evdev and pyudev for staged startup/input/probe imports. Packaged executable resource modes, launcher help, prerequisite checks and root-owned nonwritable ACL-free additions are checked separately. SDL privilege-drop and Wine transitive-loader/link checks do not qualify unavailable NVIDIA hardware or injected-driver discovery. Neither host models nor fixture-only mount privileges replace these stock checks or become application permissions.

Historical recorder-free verification preserved112729 stock paths and21813 isolated additions before promotion, passed matching networkless assembly/archive/load/save fixtures and84 mounted-runtime tests, and verified the installed wheel outside its checkout. The complete local line gate passed9885/12236 lines,80.79%, across53 modules with zero exclusions; branches were reported separately. The installed qualifier and complete ordinary native retry passed eligible variants, with Mega Drive untested. Independent review checked retained reports/captures, owned absence and unchanged Wolf services/configuration. [Modernization completion](../docs/completed/specs/repository-modernization/completion.md#verification) records the methods, historical measurement protocol and unresolved earlier failures. None of these results qualifies later source or v44.

Local transport models exercise full aggregation, independent PSX renderer selection reuse, uncertain allocation recovery, contention, evidence failures and cleanup reservations. Actual subprocess consumers prove snapshot-selected Docker survives ambient/file changes. The delivered stdlib archive exercises activation and restart-failure metadata preservation without host parsers. These are local ownership and boundary results, not proof of native image transfer, display/input or remote cleanup.

Local-safe native image delivery, preparation admission, exact resident reuse,
stream settlement and nested archive cases live in
`tests/integration/local/native/delivery/`. Its adjacent helpers own the synthetic
images, real child executables' inputs and private receipt assertions. Selecting
these fixtures does not invoke a real Docker daemon or authorize target transfer.

[Current tooling](../docs/current/tooling.md#installed-cutover-verification) records later measurement and integration disposition. Earlier results are point-in-time observations, not proof of subsequent edits. Only a successful explicit build's complete saved-image inventory can qualify its candidate for setup. Publication, deployment, registration and restart do not follow from verification. Server pixels/synthetic input do not qualify client video, heard audio or physical forwarding. RPCS3 and unselected mappings remain gaps; selected Wine Canary now has its separate image-bound acceptance.

### Opt-in pytest preparation and image selection

Build separately with `uv run batocera-gow-build --working-tree`, or use an authorized clean committed build. Preparation checks the selected build ID, release/profile, stock-preservation result and actual local immutable image before remote effects. Missing, invalid or disagreeing required evidence is a nonpassing setup error, never a skip, automatic rebuild, record repair or fallback. It does not hash today's source or staged runtime, and worktree changes do not require rebuilding a previously selected image merely to run an experiment. Old records do not become new-format records through relabeling. Output archives may have been deliberately retired; actual image availability remains explicit.

Native pytest resolves `HostSettings` once after authorization. Explicit CLI settings override exported environment, then the selected file, then defaults. `--native-env-file` deliberately selects a file; absent it there is no discovery. Missing/unreadable selected files and invalid supplied values fail without exposing private values. Resolution preserves `os.environ` and remains fixed for that session. Settings do not grant target/resource permission.

Supply SSH and ROM/BIOS settings above plus `BATOCERA_GOW_RENDER_NODE`, `BATOCERA_GOW_VIDEO_CAPS`, `BATOCERA_GOW_HOST_ROOT` and `BATOCERA_GOW_LOCAL_ROOT`. `BATOCERA_GOW_BUILD_MANIFEST` optionally selects a retained build record instead of the canonical current record. Matching stock/runtime paths derive from its evidence; optional `BATOCERA_GOW_STOCK_MANIFEST` and `BATOCERA_GOW_RUNTIME_ROOT` overrides must belong to that same image. Content roots name Docker-host sources. Other optional overrides are `BATOCERA_GOW_WOLF_CONTAINER`, `BATOCERA_GOW_API_SOCKET`, `BATOCERA_GOW_PROFILE`, `BATOCERA_GOW_UID`, `BATOCERA_GOW_GID` and `BATOCERA_GOW_INFRASTRUCTURE_CONTAINERS`, the latter a space-separated list of inspected complete immutable IDs. Render/caps and root mappings need actual target qualification, not copied defaults.

Example authorized invocation, not exercised post-cutover evidence:

```sh
uv run pytest tests/integration/wolf/test_native_scenarios.py \
  --authorize-native \
  --native-authorized-target wolf-test \
  --native-authorized-root /srv/wolf-state \
  --native-env-file .env \
  --native-project-root "$PWD"
```

The target and root arguments must exactly match the resolved settings and the separately authorized resources. Selecting a path alone fails closed without this opt-in. For exported-environment-only use, omit `--native-env-file`. No private `.env` modification is required.

The same file exposes `::test_frontend`, one `::test_receiver` item and `::test_backend` with all nine required variants on both supported releases. By default, `::test_receiver` runs `receivers` once, with all five named checks and eight independent raw root/app diagnostics in the same owned context. A session blocking or cleanup barrier prevents further allocations. Selecting one original receiver case remains a focused smoke, not complete regression qualification.

The old `::test_receiver[case]` node IDs are replaced by `::test_receiver --native-receiver-case=case`. The option accepts exactly `stock_combo_exit_held_and_pointer_reset`, `stock_context_pointer_button`, `context_switch_without_shortcut_leakage`, `held_graceful_source_removal_and_recreation` or `stock_command_once_per_stock_release`. For example, select `tests/integration/wolf/test_native_scenarios.py::test_receiver --native-receiver-case=stock_context_pointer_button` with the same authorization arguments. This runs only that selected case on either release; it never expands into the group or the eight diagnostics and cannot qualify full regression acceptance. Append other node selectors or `-k` to select other subsets. Native worker parallelism is refused; run serially.

After local image selection succeeds, session preparation retains real target capability, Wolf/Pulse health, discovery and ownership checks. Exact resident reuse compares complete configuration and ordered layer identity and adds no absent-image load allocation. Otherwise one continuous configured Docker-save/gzip/SSH-load path transfers the image without a retained local or remote archive. The raw and compressed streams each retain their 32 GiB ceiling. For this cold path, save/compression and the concurrent remote load each have a 600-second cap within the unchanged 900-second whole-transfer ceiling. Compression preserves the original Docker-save TAR and layers.

Absent-image preparation automatically admits the selected image/build and
ordered-layer-bound compact `archive_metadata` produced during ordinary layer
admission. Missing or legacy metadata refuses transfer before expensive work;
exact resident-image reuse remains valid and requires no new flag.
Checked native helper modules travel in a bounded stdin source frame, followed
by the original control or image-stream framing, rather than a source-sized
command argument. Child exits, EOF, limits and settlement remain required.

The sender finishes the gzip stream only after `docker image save` exits
successfully within its deadline and the archive passes validation. If the
sender fails, cancellation can still close the pipe, but that EOF cannot give
the receiver a complete gzip stream.

Use the [maintained upload command](../README.md#upload-an-exact-local-image-to-wolf)
for image-only delivery. Its `--retire-obsolete-images` flag grants optional
exact test-image retirement only on the explicitly matched Wolf target/root.
An insufficient or unknown quota is not blanket deletion authority. The
uploader uses the current Docker storage observations after any permitted
retirement, not summed logical image sizes. It does not stream when
readmission fails. The upload and local integration preflights use the same
local build-output and diagnostic owners as manual cleanup and preserve the
selected inputs. Read-only commands do not run either pass.

`--image-byte-limit BYTES` selects a smaller per-invocation envelope.
`BATOCERA_GOW_IMAGE_BYTE_LIMIT` supplies the setting when the CLI option is
absent; Python callers can set `NativeConfig.image_byte_limit`. The default and
hard ceiling are32GiB. Values must be positive integers. The same bound governs
sender raw/gzip bytes, receiver wire/decompressed bytes and export/load capacity
allocations. It is not a capacity override or an automatic tuning/retry option.

Delivery admits ordinary uncompressed, sparse-free layer TARs named by exactly
one legacy Docker load manifest. Modern Docker's uncompressed DiffID blob paths
are supported; arbitrary compressed OCI layers, GNU/PAX sparse records and
unsupported archive layouts refuse. Both stream ends require canonical relative
POSIX paths, reject normalized aliases and ambiguous/repeated GNU/PAX name
extensions, and charge implied parent directories across physical layers.
They validate framing and the selected config/manifest before forwarding a
terminating archive record. Mutable RepoTags refuse immutable-ID delivery.
This reuses trusted selected-image producer/preservation records without another
stock-body scan or custom hash.

Parser state is independently bounded to64MiB encoded retained names,
1048576 retained container positions,4096 bytes and128 components per path,
and128 physical layers. The declared parser allowance is640MiB on supported
64-bit CPython3.12–3.14, not a measured RSS claim. Both export and load admission
charge that allowance; the receiver refuses a missing or smaller grant before
starting Docker load. Final producer fit must use the selected manifest,
inventories and config metadata, not a scan of stock TAR bodies or an older
image's projection.

Capacity still charges one selected byte envelope for Docker, two for image-store
coexistence and one for daemon temporary storage. Actual allocation geometry adds
8192 Docker units, four units per admitted entry for image-store coexistence and
two per entry for temporary extraction, with the262144-entry floor retained.
Unknown geometry refuses. Reducing the byte envelope never lowers state, log,
memory, inode or filesystem reserves, including the4GiB memory reserve.

Each producer, SSH receiver and remote loader uses the existing isolated qualification subreaper. Acceptance requires actual input closure/sent and consumed byte agreement, every target exit, stdout/stderr EOF and owned-descendant settlement, not just successful JSON. Private preparation and ownership records retain the original failure and independent cleanup facts. Missing remote settlement keeps owned state for explicit authorized reconciliation. No retry, registry publication, image eviction, global prune or service restart is implied.

Capacity observes the actual local evidence/export, remote state, Docker data/temp and separate image-store filesystems. `f_bavail`, usable inodes, quota policy, daemon/writer/endpoint identity and bounded tmpfs memory govern grouped simultaneous phase peaks. Shared storage is charged once for the combined demand; separate filesystems each need room. Conservative load expansion, disposable SHARE/Wine/config, source-log memory and collection/publication overlap remain admitted even with ample wire allowance. Unknown/inaccessible quota, storage, mapping or memory refuses. Existing stricter caller floors remain; current disk reserves are4GiB/4096 inodes per filesystem.

Python callers may use `open_native_session(..., session_required=False)` for image-only admission without render/caps, Wolf/profile or media settings. Its allocation, discovery and reservation cleanup do not call Wolf or service health, and session case creation/execution refuses that admission. Default session behavior is unchanged. Local regression fixtures exercise the real stream/helper protocol and tiny owned files/processes; they do not establish actual Docker residency or qualify a live absent-image transfer. That live criterion still requires fresh scoped target authority.

`session-report.json` and its qualification consumer retain an allowlisted preparation summary, not raw storage paths, full image configuration, original messages or base64 stream samples. `image-preparation-private.json` keeps those exact bounded originals at mode0600 beneath the mode0700 run owner. Diagnose using that private record and the private allocation requests; do not publish them as the aggregate summary.

For a failed delivery, compare the private sender and receiver stage durations
and byte counters. Sender writes into SSH stdin, receiver reads, and loader
writes measure different boundaries. Neither simultaneous readiness nor totals
alone isolate a bottleneck. If receipt inspection or publication cannot be
confirmed, preserve the owned transfer and reservation; do not treat missing
facts as cleanup authority or retry the stream for tuning.

Keep the aggregate `output/integration/<session-id>/session-report.json` and referenced per-case evidence. Pytest item results cannot override aggregate provenance, evidence, interruption or cleanup failures. `Skipped: no compatible mounted media` is explicitly untested, never a passing backend/native-device observation. All six rows may skip while frontend and receivers pass, but full required-matrix acceptance must fail and report no emulator exit coverage. Permission/mount failures, missing firmware for eligible media and actual failed attempts remain blocking.

Follow `report_evidence` for each executed case. The session index holds
outcomes only; inspect the bound private report for observations, captures
and original failures. Parent-input keeps a separate raw parent report
alongside its bound case result. A missing or changed original cannot
qualify a run.

### Current44 beta template registration

Direct delivery and catalogue activation are separate authorized operations.
Use the [Wolf upload command](../README.md#upload-an-exact-local-image-to-wolf)
first for the exact final ordinary44 image. An old build or a passing local
transfer fixture is not exact residency proof.

Use the [beta registration command](../README.md#register-a-current-v44-beta-copy)
with an explicit private `--env-file`, exact retained `--build-manifest`, fresh
`/tmp/gow-beta-<32hex>` deployment root and unique runner/title. The selected
settings preserve the configured SSH identity; do not substitute a generic
SSH URI that drops the selected key. The only admitted template is
`WolfBatoceraV44Beta5dbd10c7_20261128` in profile `beta`, not the generic SDK
`User` profile. Python callers use `Remote.register_template(template_runner=...,
runner_name=..., title=...)` with `DeliverySelection(local=True)` and the same
fresh deployment-root contract.

The command refuses a busy Wolf by default. If this activation is authorized to
interrupt active users, pass `--allow-session-interruption` to the launcher
(`allow_session_interruption=True` for the Python call). This option belongs only
to the beta copy; upload and generic registration do not accept it.

The transaction validates the template and exact delivered image, then appends
only the new title, runner name and image. Current44 settings, unrelated entries
and original runner/home remain protected; the new home must be absent. It
copies no home, media or userdata. TOML apps have no API ID. Only independent
catalogue readback supplies the resulting application ID.

Source/candidate TOML is bounded to4MiB. No-follow regular-file admission and a
final byte/inode/owner/mode/time/xattr comparison protect the source through
backup and atomic replacement. The private original backup remains recovery
evidence. The transaction still requires valid sessions, lobbies and runner
observations before effects even when interruption is authorized. Protected
references and the fixed root-owned managed `wolf.service` contract still apply.
Restart uses that service once, never direct Docker restart or an unknown
service fallback. The Compose waiter can tear down Wolf after a direct container
restart.

Failure can leave the new TOML written while service restart or catalogue
readback fails. Preserve original and secondary errors, the private backup and
partial-effect receipts. There is no automatic retry, restart retry or rollback;
do not infer that the old catalogue remains active. Reconcile actual config,
managed-unit state and API catalogue before any separately authorized recovery.
Check protected image/runner/home references and unchanged unrelated config
metadata after activation. Registration reports normal startup as unobserved;
actual app startup and physical-client acceptance require separate checks.

Local transaction/CLI/stdlib-payload fixtures establish these boundaries only.
The checked payload sends bounded source and private request frames on stdin,
not an oversized argv element or an external per-run driver. They do not prove
an actual absent-image delivery, beta activation or managed service restart.

### Device-free startup system checks

The shared inventory includes `system/packaged-runtime`,
`system/userdata-lifecycle`, `system/userdata-refusals` and
`system/configuration-refusals`. Each uses a fresh owned root-PID1 container and
the selected stock interpreter. `system` and `all` include these leaves. Their
image/Docker/owned-state adapter needs no Wolf, GPU, audio, uinput or media.
This adapter is not normal frontend/game startup.

Installed `runtime/diagnostics/system/setup.py` establishes the real account,
explicit app groups, production loader cache and executable home/tmp policy.
`application.py` observes post-setpriv credentials, capabilities, NoNewPrivs and
umask. The command owner borrows the production supervisor to reap an owned
orphan control and requires no children remain.
Stock population and refusals call the real `StateInitializer`; configuration
faults invoke the installed runtime CLI in a disposable writable container layer.
The legacy-session backend refusal is44-only, not a skip of the whole leaf.

Preservation compares selected config/save/controller/catalog bytes, ownership,
mode, inode and mtime, machine identity, preexisting ROM/BIOS roots and exact
link text. It is not recursive production-home, ACL or xattr equality. Reentry
may install absent project-generated controller/catalog files, but does not
overwrite existing user changes. Identity conflicts and interrupted marker
publication refuse before stock population, relabeling or repair.

`system-probe.json` retains named entered/completed outcomes and comparisons;
`system-operations.json` retains bounded original private stdout/stderr and typed
exceptions; `system-progress.jsonl` commits operation entry before effects.
Missing original evidence or an unrelated nonzero exit cannot pass a refusal.

Device-free Winebus registry and Windows SDL tests can use the selected
stock `wineserver -w` for their private prefix when the command exits before
its pipes close. The command, waiter and original EOF checks share one
operation budget and retain separate results. A waiter exit does not
substitute for complete original output. On incomplete output,
`system-operations.json` distinguishes kernel hangup, the later bounded
writer sample and cleanup. This does not change gameplay startup or
authorize terminating a Wine process by name.
The legacy qualification adapter now invokes these installed leaves rather than
sending host checker source. Source-local tests do not establish installed stock
acceptance. Coherent development mounts remain development proof; ticket09
still requires actual43/44 installed runs in final ordinary images.

### Full release-selected native regression

First export only deliberate operator settings, for example by reviewing and explicitly sourcing an ignored `.env`:

```sh
set -a
. ./.env
set +a
uv run batocera-gow-media mounts
```

Required settings are `BATOCERA_GOW_SSH_TARGET`, `BATOCERA_GOW_ROMS_ROOT` and `BATOCERA_GOW_BIOS_ROOT`; optional `BATOCERA_GOW_SSH_IDENTITY_FILE` is a pathname, never key contents. [example.env](../example.env) has neutral examples. The content roots name Docker-host sources, not coordinator-local search paths. Their fixed native destinations are `/home/retro/userdata/roms:ro` and `/home/retro/userdata/bios:ro`. The complete effective bind observation must match before input; neither environment text nor desired TOML proves mounting.

After separately qualifying the installed target and authorizing its ephemeral native effects, use the following CLI example. Export `BATOCERA_GOW_HOST_ROOT` as the exact authorized Docker-host shared-state root first; add `--local-root` for a distinct qualified Wolf-local root. The authorization flags acknowledge that exact target/root, not merely whatever happens to be in an unreviewed file. CLI examples below use exported settings; `batocera-gow-native --env-file .env run ...` instead selects a file explicitly, while still requiring exact authorization arguments.

```sh
uv run batocera-gow-native run \
  --authorize-native --native-authorized-target "$BATOCERA_GOW_SSH_TARGET" \
  --native-authorized-root "$BATOCERA_GOW_HOST_ROOT" --host-root "$BATOCERA_GOW_HOST_ROOT" all \
  --build-manifest output/gow-full-x86/build-manifest.json \
  --render-node /dev/dri/renderD128 \
  --video-caps 'video/x-raw(memory:CUDAMemory)'
```

Those render-node/caps values describe the historically qualified NVIDIA target, not a portable default. Do not force `format=NV12`: that failed before probe startup on this pipeline. The [old-layout baseline](../docs/completed/specs/wolf-integration/completion.md) does not establish current packaged contracts or v44 acceptance. Qualify the exact selected build. Later edits do not alter an existing image or turn its scoped results into proof of new code.

Regression runs these independent owners sequentially:

| Backend row                           | Required executed variants; no-media dispositions do not satisfy the gate  |
| ------------------------------------- | -------------------------------------------------------------------------- |
| NES / libretro / fceumm               | `nes-fceumm`                                                               |
| SNES / libretro / snes9x              | `snes-snes9x`                                                              |
| Mega Drive / libretro / genesisplusgx | `megadrive-genesisplusgx`                                                  |
| Atari 2600 / libretro / stella        | `atari2600-stella`                                                         |
| PS1 / duckstation / duckstation       | `psx-duckstation` OpenGL and `psx-duckstation-vulkan`, separately required |
| Xbox / xemu / xemu                    | `xbox-xemu`                                                                |
| MrBoom / libretro / mrboom            | `mrboom-mrboom`, including independent title/Quick Menu/title review       |
| Xbox360 / xenia-canary                | `xbox360-xenia-canary`, independently reviewed fresh/cold guest response   |

Normal frontend plus ready transport and all five receiver assertions precede the selected release's emulator variants. Each has its own native lobby/home, inspected identity, input lease, finite scenario/evidence/cleanup deadlines and absence barrier. Behavioral failure remains failed even if safe cleanup permits later independent cases. Unsafe cleanup, uncertain startup ownership or discovery interruption stops later allocations and preserves all remaining `not-run` rows. There are no native assertion retries, backend fallbacks or automatic library substitutions.

For reproducibility, append repeated `--case-selection CASE=RECORD` arguments to the same full command, pointing only to exact private records already retained under owned run directories. For example:

```sh
# These variables must name existing operator-selected private records.
# Append these arguments to the complete regression invocation above:
--case-selection "nes/fceumm=$NES_SELECTION"
--case-selection "snes/snes9x=$SNES_SELECTION"
--case-selection "atari2600/stella=$ATARI_SELECTION"
--case-selection "duckstation/opengl=$PSX_SELECTION"
--case-selection "xemu/stock=$XBOX_SELECTION"
```

The same PSX record supplies both renderer variants; conflicting GL/Vulkan records are refused. Without a supplied record, a case selects once from the actual mounted stock folder. A newly selected GL record is retained and reused for Vulkan, not rerolled. Do not invent a Mega Drive record when the actual mounted folder has no compatible input. `--reproduce-selection RECORD` remains the single-emulator smoke option, not an ambiguous full-matrix input.

`run SELECTOR... --replay-from CASE_OR_RUN_PATH` resolves exact selected emulator
cases from a private case directory or its containing run report. Run inputs
must identify one unambiguous artifact directory for each applicable selected
emulator recipe. Inapplicable recipes remain visible in reports but require no
saved selection. Positive, refusal and mode recipes retain separate canonical
case-ID bindings even when they share an emulator backend.
Do not combine it with `--case-selection` or `--reproduce-selection`.
The consuming image rechecks the complete saved member identities before launch;
changed device/inode, companions or unsafe records refuse without replacement.
An original requested record can be executed again even when the original run
failed before consumption. It remains saved intent, not proof that the previous
application consumed it. Prepared `selection.json` is not observed consumption.
DuckStation consumption requires the pinned original actor to open a regular
member with the device and inode admitted before launch. A replacement at the
same path is not proof. Fresh selections are additional-content evidence, not
matched causal comparisons. Neither outcome establishes byte continuity.

After a packaged replay, use `report --from-run "$RUN" --require` with the
same exact case selectors to validate the retained whole cases without
launching them again. Compare the private requested and observed selection
records for the replay claim; a passing saved behavior report is not proof of
prior consumption by itself. Do not export private selection records.

Programmatic `NativeSession` callers can supply the same private records through
`NativeConfig.case_selections`, keyed by canonical case ID, before preparation. Each serial emulator case
consumes only its own record through the normal single-case selection validator;
frontend and receiver cases do not receive emulator overrides. An explicitly
selected PSX record supplies either renderer, and the retained first-renderer
selection still binds the second. This does not relax stock profile, media,
renderer or replay validation.

For bounded project-debug acceptance, use the existing pytest adapter with an
explicit compatible ordinary image/build manifest and settings file. Run each
selection twice in fresh sessions, with `--native-debug 0` then
`--native-debug 1`. The override wins over resolved `GOW_DEBUG`; the maintained
integration CLI and pytest adapter default on. Direct `NativeConfig` callers
default off. `--native-case-selection CASE=RECORD` accepts canonical emulator
leaf IDs and the same private strict replay records.
Parsing happens before preparation, and the selected records enter the session
configuration before any guest case starts. Missing or stale records never
authorize a reroll or metadata rebind.

```sh
# Set these to the authorized target/root and exact saved private inputs.
# The settings file selects the compatible intended build, Docker and SSH.
uv run --frozen --no-sync pytest -q \
  'tests/integration/wolf/test_native_scenarios.py::test_native_case[frontend/full]' \
  'tests/integration/wolf/test_native_scenarios.py::test_native_case[receivers/stock_context_pointer_button]' \
  'tests/integration/wolf/test_native_scenarios.py::test_native_case[duckstation/opengl]' \
  'tests/integration/wolf/test_native_scenarios.py::test_native_case[duckstation/vulkan]' \
  'tests/integration/wolf/test_native_scenarios.py::test_native_case[xenia/canary]' \
  --authorize-native --native-env-file "$SETTINGS" \
  --native-authorized-target "$TARGET" --native-authorized-root "$OWNED_ROOT" \
  --native-debug "$DEBUG" \
  --native-case-selection "duckstation/opengl=$PSX_SELECTION" \
  --native-case-selection "xenia/canary=$XENIA_SELECTION"
```

Use the same exact saved selection for both debug values and both DuckStation
renderers. A changed consuming mount identity refuses even if its title looks
unchanged. Do not substitute old images, source-file binds or a diagnostic-only
image for final packaged proof. Frontend/input, actual selected renderers,
Winebus/stock wrapper and normal exit/evidence/cleanup predicates stay unchanged.
No shared Wolf restart or stock verbosity change is part of this comparison.
Required content reviews remain separate from pytest success.

Independent root `gameStop` receipts apply only to stock-LabWC cases. Legacy43
uses its observed synchronous launcher return and, where required, the separate
live default-context challenge on the SAME final device. An absent44 callback
must not reject that legacy path, and removing that inapplicable requirement
does not turn failed default input, logging, render or guest evidence into a pass.

Legacy43's partial live-default diagnostic samples only bounded descriptor
metadata from the already-pinned final stock daemon. A readable helper-source
descriptor at an instant is not proof of an effective mapping or delivered
event; missing, stale or overflowing observations remain partial. Sampling does
not extend the original two-second challenge or add a helper/reload operation.
Path-only descriptors are reported separately and cannot establish readability.
The same descriptor's device/inode/type identity is rechecked after reading its
fdinfo; close/reuse makes the sample partial rather than borrowing another
file's access mode.

Those SAME at-most-three snapshots also join only socket inodes from the
existing256-FD scan to the pinned daemon's netlink table. Two reads, each capped
at4096bytes, must agree on one owned protocol15 socket and its multicast groups;
socket/process/node/netns/mountns changes, ambiguity and overflow stay unknown.
No unrelated socket row, event payload or constructor-time state is exported.
Fixed `/run/udev/control` metadata describes only the daemon's current mount view.
The already-admitted helper's fixed sysfs name/vendor/product and EV_KEY/KEY_MENU
bits select only its exact per-device/default mapping operands. Component
nofollow walks use the already-admitted real userdata home rather than following
the intentional `/userdata` alias. Summaries keep only KEY_MENU presence and
menu/other/absent association, never raw mapping actions or in-memory-daemon claims.
No extra input-device reader, event consumer, reload or helper delay is added.

The existing Xenia pre-stop capture child also checks the fixed portable
Canary default log beneath its owned prefix. It follows no path symlinks and
brackets regular-file ownership and metadata. At most64KiB total is retained:
the whole small file, or32KiB head plus32KiB tail with an explicit omitted gap.
Actual bytes are retained only in the owner-only
`xenia-failure-log-private.json`, using the same selected private-artifact
boundary as launcher output. Public probe/sidecar summaries contain only
metadata and status, not log content or encoded private titles. A missing
default is unknown because the exact fork's default-path binding is not proven;
changed, inaccessible or clipped logs do not establish a clean startup or a
particular guest/renderer failure. The diagnostic does not repair Xenia.
If the named log disappears after opening, already-read bounded bytes remain
private with changed/named-missing metadata. Churn in an admitted bootstrap
descendant makes tree evidence partial but does not discard this independent
log while the original launcher still passes its ownership/lifetime checks.
Wrong or dead original launchers still refuse collection.

The same child may retain a unique already-admitted setup leaf below winetricks.
Only that leaf's executable readlink and ordered NUL-delimited argv, at most
4096bytes combined, enter `xenia-failure-setup-leaf-private.json` with mode0600.
Original launcher, ancestry and leaf pid/start/parent, all UIDs, pidfd,
executable and namespace identities bracket the read. Zero or multiple leaves,
new descendants, inaccessible/changed/overflowing operands and publication
collisions remain partial unknowns, never a fallback process search.
An unknown leaf does not invalidate an otherwise complete observed tree: zero
eligible leaves, multiple unchanged leaves or a private publication collision
retain that tree classification. Actual pin/tree changes still make it partial.
Public metadata states whether raw operands were actually retained and includes
only numeric identities, counts and fixed-cache stdin inode matches. It never
contains executable paths, raw/encoded argv, environment or pipe bytes.
This is failure diagnosis, not a stage classifier or successful guest proof.

### Historical exact-input qualification artifacts

A successful validated emulator case writes `<case>-qualification.json` beside `report.json`, selected media record, sanitized diagnostics and real captures, with private modes, only when the whole requested run passes evidence and owned cleanup. It binds the actual Docker image, unique build ID, image profile, catalog, backend/core/variant, media, controller profile, assertions and firmware identities to observations derived from the validated final probe. It does not hash project source, runtime files or generated reports. Native-device consumption means the actual backend-specific observation, RetroArch devices for libretro and observed SDL/SDL3 consumption for DuckStation/xemu. A no-media case generates no qualification. A behavior pass with incomplete cleanup or a failed neighboring case remains diagnostic, not reusable qualification or qualified advertised coverage.

The final `<case>-emulator-probe.json` capture is a complete selected proof, not an arbitrary raw process report. It retains the sanitized probe plus only fixed schema-selected native consumer observations needed by the DuckStation/xemu validators: a hexadecimal SDL GUID, boolean mapping-consumption observation, fixed stock config directory and the backend's fixed HIDAPI or numeric-locale value. Values come from the actual final probe; invalid values are omitted and cannot pass replay. Arbitrary environment keys/values, argv, wrapper data and sensitive log lines remain excluded. The public/report-row summary still drops every `environment` field.

Xenia's selected private proof additionally retains both session identities,
warm/cold readiness, actual injected GPU-library observations, closed process
observers and complete raw Windows samples and independent root callbacks.
Its fixed Wine prefix/architecture/SDL policy fields support replay; arbitrary
generated environments and private callback arguments remain excluded from
public summaries.

A failed Xenia producer can stop before publishing any session proof. HOST
retention preserves its failed status and original error classes without
inventing an empty session array or replacing the failure with a serializer
error. The collection consumer retains those private failed bytes while
completion, native validation and qualification still refuse. Successful
producers retain strict fresh/cold session and independent receipt requirements.

The former expanded-launch command was removed. Historical qualification records retain their original meaning and reader; they do not authorize current selectors or satisfy the new saved-case contract.

Current commands require explicit canonical selectors and original private media selections. Do not translate an old expanded qualification into `all` or reinterpret historical proof as current acceptance.

Before any SSH, the coordinator verifies the selected image/build, required stock metadata, referenced successful report, bounded owner-only artifact records and authentic PNG structure. It loads only the exact `<case>-emulator-probe.json` named in that case's capture map, requires its sanitized form to equal the persisted case summary, then applies the native validator and derives the selected proof's recorded identities. Missing/corrupt captures, raw/summary disagreement, mismatched identities and legacy standalone captures missing selected consumer environment refuse replay. No directory search, inferred environment, fallback or historical artifact rewrite repairs missing evidence. Before the emulator's lease, read-only owned inspection revalidates the exact mounted media set, suite profile and firmware against that proof. The native probe checks its selection again; mismatches fail without replacement input and post-run identities must still match. Library changes outside the container can race those checks, so keep authorized backing inputs unchanged throughout a run. Read-only exec remains inspection only; emulator/frontend/probe commands run through normal native Wolf startup.

The pre-lease read-only helper runs as the inspected app UID under isolated Python, explicitly restores `/opt/gow-full-x86` for packaged module imports and calls `emulators.media.records.read_selection` with the installed `/usr/share/emulationstation/es_systems.cfg`. Catalog selection identifies the release/variant without a custom catalog checksum. The reader uses the canonical inspected mount destination `/home/retro/userdata/roms`, retaining no-follow path-component checks even when `/userdata` is a symlink. Replay validates all private member metadata and retains the opaque selection reference; that reference and system must match the retained qualification, so replacing the app-owned record with a different selection cannot authorize input. Suite-template/definition and firmware metadata checks still run before the coordinator may issue its lease. Missing or changed inputs return a nonmatch; no host-layout catalog asset, replacement media, firmware fallback or alternate launch path is used.

Qualification files are published before the immutable final report. A publication failure fails the returned gate and removes qualified claims from its advertised coverage. Any partial proof files lack a matching successful report and are rejected by expanded selection; neither a status flag nor a partial publication is reusable proof. Existing artifacts and historical reports are never overwritten to repair a failed run.

Every matrix report retains the advertised systems/categories and backend mappings independently of executed definitions. Public case templates remain `unqualified` with null identity; rights research grants no native qualification. RPCS3 and unexercised Xenia routes remain visible gaps. The selected Wine Canary case has separate normal-image acceptance in the release records above; registration or another backend's result cannot supply it.

### Shipped MrBoom and independent visual acceptance

Use the maintained native command with `mrboom/x11` and `--image-profile batocera-v44-v3`, retaining the same exact-build, native-target and owned-resource authorization as other tiers. This case needs no `BATOCERA_GOW_ROMS_ROOT` or `BATOCERA_GOW_BIOS_ROOT`. Its runner omits external media mounts even when they are configured for the other matrix rows. Selection requires `/userdata/roms/mrboom/MrBoom.libretro` to match the exact stock datainit marker and maps `/usr/lib/libretro/mrboom_libretro.so`; missing or changed shipped content fails instead of selecting a private alternate.

For43, select `--image-profile batocera-v43.1-generic --mrboom-display x11`.
The original stock launcher must return0 and its actual emulator/window must
be gone within10seconds, without a fabricated44 callback. All three ordinary
Guide chords retain exact same-final events, release and neutrality. Only
after original launcher completion may the independent live default-context
helper run: stock43 `--send menu` emits logical KEY_MENU139 and the daemon
maps it to SPACE57. That helper is not gameplay or physical-input proof.
Full baseline/default equality and actual helper/reader/process identities
remain required.43 Canary preserves fresh/warm/cold/no-repair, Linux input,
Windows observer and licensed-guest outcomes as separate facts; uncorroborated
PID1/server-parent ancestry refuses. Native-only Wayland/LabWC facts are
explicitly inapplicable, not passing substitutes. Current-source builds and
real-stock/native/client qualification remain required after local changes.

On44, run `--mrboom-display wayland` and `--mrboom-display x11` as separate maintained attempts on the same qualified image when establishing both native-Wayland and stock-Xwayland forwarding. Selection changes only the owned MrBoom launch subtree, never a global SDL setting. Each attempt must independently observe its actual GL context/window protocol, fresh producer dimensions/Hz and argv-selected RetroArch refresh config; an environment request alone is not protocol evidence. The exact-input qualification variant includes the observed display protocol, so one route's proof cannot authorize the other.

Keep four separate captures: `mrboom-title.png`, `mrboom-menu-open-1.png`, `mrboom-menu-open-2.png` and `mrboom-menu-closed.png`. The machine reducer requires title/menu/title transitions, actual original-emulator/window disappearance, default-context reset and launcher zero within ten seconds before forced cleanup. On44, it separately collects the root input service's stock-dispatched hook receipt and binds the same live final keyboard and unchanged LabWC FD admission. Skipped/nonexecutable hooks, refused requests, absent receipts and later observer failures remain44 failures even if initial rendering passed;44 completion is explicitly compatibility-assisted, not autonomous stock shutdown.43 instead requires the synchronous original-stock completion and independently observed post-return live-default check above, without inventing a native hook.

On44 the root service publishes its independent callback receipt once into the original root-owned control directory. Collection authenticates that directory and the bounded root-owned receipt after natural container exit. Missing, replaced or app-owned proof fails; keeping the application alive or using its report copy cannot satisfy this gate. Stock default-context comparison includes common command actions as well as keyboard mappings on either release.

The raw report can have a passing machine outcome while `visual_acceptance` remains `unreviewed` and `acceptance_complete` and the full regression gate remain false. A changed raster never proves Quick Menu content. Independently open all four retained images and identify the MrBoom title, actual RetroArch Quick Menu in both open captures, then the returned title. Record those explicit judgments with the local-only operation:

```sh
uv run --frozen --no-sync batocera-gow-native review --review-case mrboom-mrboom \
  --review-report output/integration/RUN_ID/report.json \
  --stock-manifest output/gow-full-x86/stock-manifest.json \
  --reviewer REVIEWER \
  --accept-capture mrboom-title.png \
  --accept-capture mrboom-menu-open-1.png \
  --accept-capture mrboom-menu-open-2.png \
  --accept-capture mrboom-menu-closed.png
```

Select the stock manifest belonging to that exact normal build, not an obsolete top-level path when the build uses `evidence_root`. Review validates retained evidence and the independent hook receipt again. It publishes a separate owner-only child directory with a reviewed report, exact-input MrBoom qualification and unchanged original report/evidence. It does not overwrite a failed attempt, rerun native effects, or award untested DuckStation/Xenia/whole-image acceptance. A full regression request remains failed while mandatory visual review is pending. Review can accept that pending visual disposition only when every machine row and independent evidence/cleanup gate passed.

For a completed installed qualification attempt, review each original pending MrBoom/Xenia/native-xemu coordinator report recorded under its native session, not `session-report.json` or `qualification-report.json`. Then explicitly resume the installed qualifier locally, supplying each applicable reviewed report:

```sh
uv run --frozen --no-sync batocera-gow-qualify \
  --project-root . \
  --build-manifest output/gow-full-x86/build-manifest.json \
  --stock-manifest EXACT_BUILD_STOCK_MANIFEST \
  --runtime-root EXACT_BUILD_RUNTIME \
  --resume-review output/qualification/RUN_ID/qualification-report.json \
  --reviewed-native REVIEW_DIRECTORY/report.json
```

This mode needs no native authorization or target connection. It validates the selected build/image/profile and original preservation/measurement bindings, then replays the session's retained coordinator evidence, reviewed captures and qualification through their existing validators. Project source/runtime/report hashes and current-worktree fingerprint gates are not involved. It publishes derived session and qualification reports in a fresh private directory. Raw reports remain unchanged. No local, packaged or native phase runs again; visual review cannot erase a failed exit, hook, backend, cleanup, other case or earlier phase.

Repeat `--reviewed-native` for each required selected44 case: MrBoom, Xenia
and native xemu. Duplicate, foreign, unreviewed, changed or incomplete proof
is refused; one case's visual review cannot approve another. Reusable selected
guest proof is independently replayed during publication, expanded selection
and original-attempt review resumption.

Retain and protect the original qualification/session/coordinator directories and the accepted review directory from experimental cleanup. Derived reports record their absolute local evidence origins and selected build/image identities; moving or deleting those originals breaks replay. Derived evidence is not a portable or self-contained bundle. Original coordinator documents stay separate from `reviewed_reports`. Local measurement and packaged evidence keep their explicit original phase origins, while the new native aggregate belongs to the derived directory. This is an original-attempt resumption, not chained resumption: supplying an already-derived session or qualification is rejected.

### Reading and retaining the baseline

For each invocation, retain the owner-only coordinator `report.json`, adjacent selected-run qualifications and every referenced artifact. The report records layout, selected image/build/profile/stock/catalog, requested tier, case/receiver dispositions, `regression_matrix`, expectations/observations, timings/deadlines, ownership/isolation, capture receipts, cleanup and advertised coverage. Historical old-layout reports describe their own protocol, not current hash requirements. A changed installed layout needs its own exercised gate.

`counts` counts eleven requested component cases on either supported release: frontend, receivers and nine emulator variants. `backend_counts` counts eight grouped rows; `receiver_checks` retains five independent assertions. The same-case eight diagnostics must also pass strict release/backend and private raw root/consumer replay. `passed` never includes `skipped-no-media`. Missing/duplicate rows, required media skips, blocked/not-run cases, failed eligible inputs, evidence loss, interruption, infrastructure health failure, incomplete cleanup or unreviewed required MrBoom/Xenia/native-xemu captures cannot pass `full_regression_gate`. Carried green flags cannot override re-reduced rows or original evidence.

Exit0 means the requested tier passed its machine eligibility/behavior/evidence/cleanup gate; exit1 is a nonpassing run; exit2 is an invalid/missing prerequisite. Smoke and expanded never set `full_regression_gate`, even when every executed case passes. MrBoom and selected Canary on either release, and native44 xemu, additionally require explicit independent review before acceptance or reusable qualification. Other captures retain their case-specific review policy. Server captures do not establish physical Moonlight forwarding, decoded client video, heard audio, gameplay, save persistence or frontend recovery. Logs' natural-exit classifications are diagnostic, not acceptance.

Preserve the [cleanup/recovery and privacy rules](#lifecycle-evidence-and-recovery) below. Never publish private media names, paths, identities, firmware bytes, raw logs, screenshots or credentials. Local ignored output is not publication permission. Removal is explicit and limited to the reviewed exact local run directory, after retaining needed baseline evidence; remote retained state requires independently proven ownership/absence and resolved startup, not a prefix-based deletion or restart.

From the repository root, the new deterministic tests are:

```sh
uv run pytest \
  tests/integration/local/runtime/emulators/media/test_catalog.py \
  tests/integration/local/runtime/emulators/media \
  tests/integration/local/qualification/media/test_qualification.py
uv run python tests/integration/local/runtime/emulators/media/cli_smoke.py
```

[NES ticket03](../docs/completed/specs/wolf-integration/tickets/03-nes-guide-start-regression.md) records the pre-X11-repair local checks, explicit SDL/ALSA prerequisite skips, real-X11 controls and later fixture corrections. Local media smoke and no-effects planning passed, but synthetic bytes and host controls are not native qualification. Historical inherited-file hook and below-floor coverage exceptions were bounded to that spec and retain their original meaning.

The focused Desktop regressions use real Xlib requests against a fresh Xvfb server selected by `-displayfd`. Each server requires a private random MIT cookie, disables TCP, and is reaped by its owning fixture; the tests never connect to a user display. Subprocesses contain Xlib's fatal default handler and have finite deadlines. They exercise valid/missing/malformed properties, destroyed active windows, exact-request versus foreign-display/other-request errors, previous-handler restoration and cookie rejection. Only the constructor's library/connection target is adapted. Native non-root, `DISPLAY=:0` and authentication guards are unchanged.

The shared transport receiver's managed window waits for actual X11
`IsViewable` before its single focus request. Window-manager mapping and observed
focus share the original three-second acquisition budget; `XSync` alone does not
complete a managed `MapRequest`. The unmanaged legacy receiver retains its
existing override-redirect and focus path. Real authenticated Xvfb regressions
hold a manager's genuine map request, then release it or leave the window
unmapped through refusal. They also exercise the unmanaged path and verify
window destruction while the borrowed caller connection remains usable. These
checks preserve Xlib's fatal error policy and do not inject input, qualify
native controller delivery, or resolve a separate post-report identity refusal.

The real-X11 tests skip if non-root execution, Xvfb or loadable host libX11 is unavailable. On hosts without a loader-visible libX11, supply the actual host library through `GOW_TEST_LIBX11`, never a personal store path in maintained code:

```sh
GOW_TEST_LIBX11="$HOST_LIBX11" \
  uv run pytest tests/integration/local/runtime/frontend/test_desktop.py
```

Here `HOST_LIBX11` is an explicitly discovered loadable host library, not the packaged target library. A provided but unloadable override fails rather than skips. Host-X11 success qualifies only the observation boundary; it cannot supply native emulator exit or stock launcher completion.

The scoped X11 repair and callback-typing correction subsequently passed complete local checks, including all seven real-X11 cases. [NES ticket03](../docs/completed/specs/wolf-integration/tickets/03-nes-guide-start-regression.md) retains that checkpoint and its inherited-file-only exceptions. It predates later classification diagnostics, does not explain the earlier native failure and supplies no emulator exit evidence.

## Maintained native frontend and receivers

The executable host entry point is `batocera-gow-native`, backed by `batocera_gow.host.native.cli`. It delivers maintained stdlib remote source in an ephemeral isolated Python payload with bytecode writes disabled and no persistent installation. Host logic tests exercise injected transport/clock observations, real filesystem ownership, atomic report publication, isolated delivered helpers and bounded subprocess termination. Synthetic observations and fixture PNGs are not native evidence.

The maintained v44 frontend branch uses the same coordinator, with explicit `NativeConfig.requested_mode: ProducerMode` for owned mode trials. Keep the selected release/variant, `CaseIdentity.profile` and actual prepared image/build record together; a request does not prove which producer was accepted. Native screenshots must match recorded producer geometry/rate and pass bounded private collection and PNG validation, without custom capture digests.

`NativeConfig.frontend_scope` and `batocera-gow-native --frontend-scope`
select `full` by default or the narrower `display` diagnostic. Display requires
stock LabWC and keeps four ordered captures of fresh frontend, Wayland NoCore,
X11 NoCore and the same returned frontend. It does not request, seed or accept
keyboard challenge evidence. Full mode retains its seven captures and closed
authenticated keyboard protocol. Display reports keyboard `not-run` and cannot
satisfy full frontend/receiver or regression gates, even when its own diagnostic
passes. Existing receiver/emulator assertions, independent confinement/rendering
and transferred capture checks remain unchanged. Use
`batocera-gow-native list --image-profile batocera-v44-v3 frontend/display`
to inspect the selection without effects; `run` still requires current exact-image
inputs and explicit native target/root authorization.

The native observer records real ES readiness, independently pinned app credentials/ancestry, sole-final-keyboard admission and a stock-grim capture. Its unchanged RetroArch NoCore Wayland/X11 menu diagnostics include GL-context/NVIDIA logs, captures, read-only timing-stack inspection and bounded owned-group termination. Normal D full frontend cases exercise both protocols at720p60,1080p60 and fresh720p120. These NoCore diagnostics alone are not stock-selected emulator-route, configgen/game/input, natural-exit or final in-memory timing proof; the full matrix retains separate emulator evidence. Rebuilt43.1 and physical-client acceptance remain separate.

Before applications start, both selected session backends maintain only an absent or unchanged project-owned global RetroArch refresh default. Legacy43 calls the same installer after choosing its output and before its private bus/window manager/application;44 calls it before the native application session. Both use the immutable actual producer receipt, never a separate rate. Filesystem tests and disposable actual-stock configure exercises cover ownership,60-to120 updates, unchanged-start no-op, byte/mode/xattr preservation, direct generated107 conflict refusal and ordinary scope/configfile/append precedence. An already present user key is never adopted, including an equal value; unsupported or conflicting generated timing fails before stock can overwrite it. Those fixture producers are not native120 evidence. An installed helper's correct generated60 does not qualify automatic legacy startup; rebuilt43 and affected44 still require their own unchanged-image native receipts.

Legacy reset diagnostics execute unchanged stock `hotkeygen --send menu` through the already-selected stock Python interpreter, eliminating the env-shebang's intermediate exec without relaxing parent/UID/executable/lifetime or final-event checks. Focused controls use actual owned child processes and event pipes; they do not prove GPU/uinput/native reset. Failure boundaries retain the latest readiness operands and helper identity before refusal. Xenia first-use records its actual requested command and monotonic interval, preserves the original ten-second timeout and retains bounded private partial output on timeout. Failed MrBoom retains a bounded owner-only launcher snapshot with explicit EOF/clipping metadata before cleanup. None of these diagnostic files overrides failed readiness, unknown logging classification or incomplete exit/reset evidence. Never publish their raw bytes in public reports.

Stock43's non-TTY evmapy logging expects `/dev/log`; the application-only
session does not start the packaged syslog-ng boot service. For the selected
legacy contract only, complete stdlib `handleError` blocks matching the pinned
evmapy startup call graph and SysLogHandler EBADF-send → reconnect ENOENT chain
are diagnostic `handled-stock-evmapy-syslog-unavailable` warnings. The separately
caught missing final-event configuration must match the exact pinned final
event, not the successfully loaded pad configuration. The original bytes and
logging attribution remain retained. Every logging-error marker must be consumed
by that formal grammar. A remaining marker, including a prefixed or suffixed
header beside a valid handled block, still rejects the stream. Foreign operands,
unknown frames, additional fatal output, incomplete envelopes and native44 still
fail classification. Warning interpretation never replaces original renderer,
menu, owned input, emulator/window, default reset or launcher-zero evidence.
Both `[GL]` and `[GLCore] Found GL context:` records require the actual supported,
unambiguous route. No PTY, stock patch, service or runtime endpoint is added.
The [ticket10 causal findings](../docs/completed/specs/batocera-v44-upgrade/research/emulator-qualification.md#ticket10-stock-logging-prerequisite-and-x11-capture-discriminator2026-11-29-1552utc)
record its image binding and scope.

Failed legacy Xenia captures run at the existing owner's pre-stop seam, not
from a post-failure external observer. The existing ten-second screenshot
child can retain `emulator-failure-selected.png` beside the existing root
image, with original PID/start/pidfd/window/focus/full-screen geometry guards.
`xenia-failure-captures.json` records complete, partial or invalid diagnostics
and fixed bounded errors. Root-only pixels from a rejected actor join are
marked unjoined. They are not successful rendering evidence. Capture failure
never replaces the original case failure or changes qualification; native44
keeps its original path. Local authenticated private-Xvfb controls exercise
actual XGetImage and BadWindow cleanup without bypassing the native NVIDIA
guard. Focused checks run without coverage by default.
Use a short owned basetemp when exercising real evmapy Unix sockets.

Run the new host tests and target-independent planning smoke from the repository root:

```sh
uv run pytest \
  tests/integration/local/native/operations/ \
  tests/integration/local/native/system/ \
  tests/integration/local/native/observations/ \
  tests/integration/local/native/retention/ \
  tests/integration/local/native/operations/test_shared_roots.py \
  tests/integration/local/native/coordination/ \
  tests/integration/local/native/emulators/ \
  tests/integration/local/native/frontend/ \
  tests/integration/local/native/input/ \
  tests/integration/local/native/preparation/ \
  tests/integration/local/native/replay/ \
  tests/integration/local/native/reports/ \
  tests/integration/local/runtime/frontend/ \
  tests/integration/local/runtime/input/inspection/ \
  tests/integration/local/native/emulators/ \
  tests/integration/local/native/frontend/ \
  tests/integration/local/native/input/ \
  tests/integration/local/native/preparation/ \
  tests/integration/local/native/replay/ \
  tests/integration/local/native/reports/ \
  tests/integration/local/runtime/frontend/ \
  tests/integration/local/runtime/input/inspection/
uv run batocera-gow-native list all
uv run batocera-gow-native list \
  frontend/full
```

[Frontend/receiver ticket02](../docs/completed/specs/wolf-integration/tickets/02-native-frontend-and-receivers.md) records the combined normal-ES/five-receiver pass, separate smoke passes, reviewed captures and both owned cleanup barriers. A genuine unclassified-activity control refused after preflight/snapshot without allocation/create/lease. Earlier receiver startup attempts failed before their receiver lease despite successful absence/state cleanup. Their cause remains unknown; additional observation latency may hide a timing-sensitive defect. Later success is not causal repair or emulator/physical-client acceptance.

### Explicit opt-in and prerequisites

For native operation, deliberately supply `BATOCERA_GOW_SSH_TARGET` as an OpenSSH alias, hostname or IP target. Existing SSH agent/config is the default; optional `BATOCERA_GOW_SSH_IDENTITY_FILE` is only a pathname. The installed CLI accepts an explicitly selected host dotenv file; it never discovers one, uses personal fallback targets, reads key contents or disables batch/host-key protections. Supply the two shared Docker-host content roots below. Authorized external content aliases resolve on the remote Docker host for effective bind/overlap comparison; owned state never permits symlinked roots or parents.

The operator must separately authorize ephemeral native lobbies, disposable shared state, synthetic server input and bounded owned cleanup. CLI `--authorize-native` plus exact target/root acknowledgments are necessary but do not replace the operator's resource grant. Both the normal packaged CLI and the opt-in pytest preparation interface use `NativeSession.prepare`: an exact resident image is reused, while an absent image conditionally enters maintained bounded save/compress/SSH-load after producer and storage admission. That transfer needs explicit authorization for the selected immutable image and both endpoints. Neither interface authorizes builds, explicit registry pulls/publication, persistent app registration/configuration, restart, pruning, host installation or production-userdata changes. Exact-image admission cannot prevent stock Wolf's residual automatic-pull race if another actor removes the image before app creation; disclose and separately accept that trust/network/storage risk before execution.

The current adapter admits only installed Wolf revision `2438f657400a304fd4d3ac485399d568a99d9975`. Its `HOST_APPS_STATE_FOLDER` is the Wolf-local root; Docker's effective bind supplies the distinct host root. Both default to `/etc/wolf` in the CLI but must pass backing device/inode checks, protection overlap checks and ownership checks. Runtime socket backing, native device rules, existing profile and exact image are observed through normal admission, not presumed from configuration. Current discovery observes unrelated family activity without stopping it or treating it as an idle gate. It requires complete running/paused fields and rejects collisions with the exact owned namespace or external connections to the owned lobby. The retained `--infrastructure-container` setting is not a current blanket active-container exemption gate and grants no authority over unrelated resources.

Use the current approved build outputs and an explicitly authorized render node/caps selection. Historical read-only qualification observed `WOLF_USE_ZERO_COPY=TRUE` and startup logs selecting `h264` encoder `nvcodec` and the zero-copy NVIDIA pipeline on `/dev/dri/renderD128`. Its historical pinned Wolf [configTOML.cpp](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/src/moonlight-server/state/configTOML.cpp) selects `video/x-raw(memory:CUDAMemory)` for that pipeline. The [currently required revision](https://github.com/games-on-whales/wolf/blob/2438f657400a304fd4d3ac485399d568a99d9975/src/moonlight-server/state/configTOML.cpp) has the same NVIDIA zero-copy choice. Those source and historical facts do not observe today's encoder/provider or qualify a new runner. The following explicit operands remain candidates until the authorized target and normal admission support them:

```sh
uv run batocera-gow-native run \
  --authorize-native --native-authorized-target "$BATOCERA_GOW_SSH_TARGET" \
  --native-authorized-root "$BATOCERA_GOW_HOST_ROOT" --host-root "$BATOCERA_GOW_HOST_ROOT" frontend/full \
  --build-manifest output/gow-full-x86/build-manifest.json \
  --render-node /dev/dri/renderD128 \
  --video-caps 'video/x-raw(memory:CUDAMemory)'
```

`--video-caps` explicitly supplies the installed API's `video_producer_buffer_caps`. It has no environment-derived default; another installed pipeline requires its own observed source qualification and explicit value. Supply repeated `--infrastructure-container <complete-64-hex-id>` only for inspected non-app infrastructure. Other explicit overrides are `--wolf-container`, `--api-socket`, `--host-root`, `--local-root`, `--profile`, `--uid`, `--gid` and `--output`; they do not register or modify the selected profile.

Keep producer caps distinct from an encoder's output format. On the qualified target, adding `format=NV12` to `video_producer_buffer_caps` reproduces pre-probe startup failure, including in the existing NES control. The same immutable image, Wolf instance, NES selection and budgets pass with `video/x-raw(memory:CUDAMemory)`. Do not force NV12 here to select an emulator renderer or encoder format. Other installed pipelines still require their own qualification.

Use `frontend/full receivers` for the combined selection, `receivers` for all five receiver bodies, or an exact `receivers/NAME` leaf. Groups also include their implemented variants; a leaf never silently selects refusal controls. Missing media is blocked, never passing. Exit0 requires requested behavior, diagnostics, settlement, cleanup and any required review; exit1 is nonpassing execution and exit2 is invalid invocation. Unsafe ownership, infrastructure or cleanup stops subsequent cases as not-run.

### Lifecycle, evidence and recovery

The runner exclusively allocates relative `test-runs/<suite-id>-<case>` homes below the proven shared root. A root-owned marker and pinned root, parent, home, control and evidence identities authorize only that allocation. Native Wolf supplies the automatic home/udev binds; content remains read-only and no source mount or manual home bind is added. Before a renewable input lease, effective inspection checks the immutable image, packaged supervisor/default frontend ancestry, app UID/GID and zero app capabilities, private PID/IPC/bridge networking, default seccomp, 2 GiB shared memory, approved capabilities/devices, userdata link, mounts, required installed metadata, root ownership, modes and ACLs. Native-uinput qualification requires live actors approved by the transport's application ProcessTree, valid ancestry to the packaged runtime session under PID1 and observed read/write permission. The separate XTEST worker needs no uinput permission, but still must have the confined app credentials. Actor PID, parent, start ticks and application-root evidence are retained and required by the host gate. The only `docker exec` is fixed read-only inspection, never probe/emulator launch.

The frontend keeps its normal command and adds an owned app-UID observer. Readiness requires the active approved ES window, capability-free identity, live ES/final-source pidfds, ready worker/final source and a regular app-owned private `/tmp/emulationstation.ready`. At pinned ES revision `2c29a330e487210a7d51ad2650bb7b280ea44c86`, [main.cpp](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/main.cpp) calls `setReadyFlag()` after preload/input/start-view setup and splash closure; [ApiSystem.cpp](https://github.com/batocera-linux/batocera-emulationstation/blob/2c29a330e487210a7d51ad2650bb7b280ea44c86/es-app/src/ApiSystem.cpp) creates that flag. A process, splash or arbitrary image alone cannot pass.

The receiver command is the packaged `transport_probe.py` in a separate native lobby. It reports these distinct real assertions, without assertion/create retries:

1. `stock_combo_exit_held_and_pointer_reset`
2. `stock_context_pointer_button`
3. `context_switch_without_shortcut_leakage`
4. `held_graceful_source_removal_and_recreation`
5. `stock_command_once_per_stock_release`

Stock-LabWC selects the native receiver backend from immutable image metadata,
not `DISPLAY`, an assumed X11 cookie, a worker connection or a hardcoded GPU.
The capability-free application owns stock-derived controller mapping and context
operations; the existing root service owns the fixed pad and stock generation.
The five scenario assertions above stay unchanged. Legacy43.1 keeps its existing
Xwayland/Openbox receiver route.

The installed `transport_probe.py` filename and process arguments stay unchanged.
Its package entrypoint, `batocera_gow.runtime.diagnostics.input.receiver.entrypoint`, owns
immutable selection and durable CLI failure reporting. Shared `Probe`/`Receiver`
implementations and the five scenario bodies live in `runtime.diagnostics.input.receiver`;
the native adapter imports that library, not the dispatcher. Legacy library
imports therefore do not need to load a native backend.

The unfiltered44 receiver case then requires all eight phases, in this order:

1. `normal-native-initial`
2. `normal-x11-active`
3. `normal-native-return`
4. `hold-source`
5. `remove-source`
6. `hold-final`
7. `remove-final`
8. `complete`

The selected43 legacy path preserves the first six live assertions and the
seventh same-creator withdrawal, but final-hotkeys destruction is a required
process failure, not native compositor continuation. The root receipt pins the
real hotkeys PID/start, retained creator copies, kernel device and Worker before
SIGKILL. Initial legacy diagnostic integrity independently binds that creator
and its required `LegacySession` parent to the exact installed command roles,
live PID/start, executable and PID namespace through the existing root HOST
inspection. Docker-top candidates and the stock pidfile locate processes but
do not authenticate them. Ordinary teardown must then join the same creator's
positive SIGKILL/death, stopped/absent owned namespace, and absence of that same
sysfs device and metadata in its unchanged owned home. Exact console wording
is not the required-role authority. Old evidence without the independent role
mapping cannot qualify this gate.
There is no later app `complete` request, dead-Worker check, lease renewal after
terminal intent, borrowed-child reap or teardown keepalive. The original eighth
`complete` outcome is the host-qualified terminal completion, not a dropped
criterion. All first-six live focus/input/held/admission assertions remain
mandatory. The destructive final phase qualifies ordinary shutdown, not
continued delivery through a dying X11 display. A final release is `observed`
only when every registered consumer actually supplies the exact release proof
before the first parent SIGTERM. Otherwise it remains `unobserved`; neither
device disappearance nor terminal qualification is a release-delivery pass.
Native44's eight live phases remain unchanged.

Legacy group authorization belongs to the actual receiver, not the confined
Worker or `legacy_input.pid`, which identifies the supervisor. The host joins
the authenticated root diagnostic peer with the transferred receiver PID/start,
the initial independently inspected actor PID/start/ancestry and its credentials.
Valid receiver groups may differ from Worker groups. Missing, ambiguous,
malformed or mismatched principal evidence refuses the combined gate without
waiving cleanup. The public coordinator regression uses independently modeled
transport observations and checks acceptance/refusal, not a private helper's
chosen groups. Real-process public integrity tests separately exercise live
pidfd and parent/namespace mapping; their Docker/installed-command boundaries
remain modeled, not native image acceptance.

The terminal diagnostic records its absolute two-second deadline before sending
the destructive request and latches the first ordinary parent SIGTERM without
raising through an in-flight reply. The request keeps its existing bounded
transport; a reply or phase completion outside the two-second observation
budget still fails. The diagnostic does not issue new snapshots after SIGTERM,
or promote an in-flight reply received afterward to pre-stop release proof.
Missing stop, late stop or observation, forced/late child cleanup and arbitrary
child exit failures still fail. Consumer close retains its three-second bound.

The retained `terminal_observation` records start, unchanged deadline, first
parent-stop time and a nullable actual release-observation time. If shutdown
loses the root reply, the app retains `root_reply_error`, no copied root phase,
and no claimed release. HOST must still join the independent durable root phase
to the same authenticated peer, prepared creator, actual SIGKILL/death, final
withdrawal, ordinary session stop, revoked authority and independent cleanup.
Missing or mismatched root evidence never qualifies a partial app report.
These diagnostic records do not alter production session or supervisor policy.

When release is observed, foreground must supply exactly one focused,
nonrepeat release and no held SPACE; every registered unfocused consumer must
have no events, holds or focus. Partial pre-stop samples remain subject to
identity, sequence, focus and event checks without becoming delivery passes.
The normal return already stops and unregisters cover, so the ordinary terminal
stage has only foreground. Extra-consumer controls preserve the generic
invariant, not a new role/count requirement.

The source-only local regression fixture `stock43_handled_evmapy.txt` retains
the eight formal handled logging envelopes from normal43's complete MrBoom
launcher stream, with private `Arguments` values replaced by `()`. Tests exercise
the actual public termination classifier and invalid operands/frames/fatal,
unhandled or unknown-marker output. Real-child/IPC/signal tests control deadline
crossings deterministically and reject unfocused release/hold/focus leakage;
real-pipe GL tests cover stock marker formats and conflicts.
These model/pipe tests do not qualify a rebuilt or installed image.

The44 live phases require exact same-final kernel MENU→SPACE transitions plus
consumer-visible nonrepeat SPACE events, focus exclusion and held-state changes.
The two removal phases fatally withdraw the exact creator and every retained
duplicate, require bounded kernel/publication disappearance and ENODEV, and
observe consumer cancellation. Final removal additionally records zero input FDs
and a named removal log from the same live compositor at that phase. Its
two-second bound covers the complete kernel/FD/log observation, not only the
earlier kernel-disappearance timestamp. The
`hold-final` stock API call is a separate diagnostic, not ordinary Guide proof.
Initial Wayland and X11 mapping/focus acquisition each keep the original
ten-second absolute limit. X11 acquisition is followed by a separate
three-second native focus-loss observation; after X11's normal reap within
three seconds, Wayland focus must return within five seconds. The host reduces
the actual pinned process/window/backend snapshots and monotonic stage bounds,
not an application's timing summary. Repeated polling does not reset a stage
deadline or resend an outstanding snapshot request. Both SDL children must
exit normally within three seconds.

Each SDL child retains the original 70-second finite lifetime. Readiness requires
an actual submitted frame and one validated center-pixel readback: GL error zero
and RGB channels within three of the backend's fixed color. Alpha is retained
without requiring 255. Subsequent observations resample real window/drawable
geometry; they do not repeat the readback. Host reduction checks those raw facts,
frame continuity and actual configured render-device ownership, and rejects
software renderers without hardcoding a GPU model or application UID.

The root owner retains raw phase-time facts in the single private
`.native-control/transport-result.json`. The host reads its exact root-owned0600
bytes and independently transfers the application consumer receipt; neither a
summary `passed` field nor frontend KEY_MENU alone satisfies the join. This
durable receipt does not assert the compositor remains live after session exit:
current compositor availability is reported separately as unobserved. Terminal
withdrawal is authorized only by the exact seeded finite diagnostic; ordinary
and emulator inspections retain the live-final-device guard. No added wait,
acknowledgment, privilege, input route or scenario deadline is introduced.

Stock hotkeygen may serialize an event alias, for example `BTN_LEFT` as `BTN_MOUSE`. Initial context pinning compares their actual stock evdev codes while retaining exact context/action names, ordered chords, scalar/list distinctions and non-key command bytes. Once pinned, ownership requires the exact written inode and bytes; alias acceptance does not permit later edits or replacement. The isolated stock context regression uses the actual CLI and a fixture-owned PID/context without a daemon or input device. It does not replace the complete native receiver gate.

New unrelated activity or failed discovery interrupts the run, stops later leases/cases and attempts only identity-revalidated owned cleanup. The shared-kernel discovery-to-input race is not atomic reservation. Lease expiry/revocation makes probe input fail closed; releasing held input remains allowed. Graceful source removal is not abrupt crash recovery.

Snapshots inspect every listed container, including stopped and paused foreign state. A bulk inspect may lose only the current case's previously independently bound complete Docker ID to automatic removal. Reconciliation requires exit1 with solely that exact missing-object error, one valid row for every surviving listed ID with no extras or duplicates, revalidated pinned home/owner state and a conclusive exact-ID all-state absence query. It uses the existing invocation budget, not a retry. No-case preflight, unbound identities, foreign disappearance, unrelated errors, incomplete observations and still-present or ambiguous IDs remain failures. Absence alone does not satisfy probe, missing-media or native-evidence acceptance.

All selected phase budgets are positive finite seconds and reported with observed monotonic timings. Current unqualified defaults are call 15, create 30, startup 120, scenario 180, evidence 30, absence/cleanup 90, poll 0.5 and lease 10. Override them with the corresponding `--call-seconds`, `--create-seconds`, `--startup-seconds`, `--scenario-seconds`, `--evidence-seconds`, `--cleanup-seconds`, `--poll-seconds` and `--lease-seconds`. Each remote helper and command has a finite deadline. Cleanup revokes input first, gives evidence its own fresh deadline, attempts remaining independent safe stops despite failures, and gives absence confirmation its own fresh deadline; it never inherits an expired scenario budget.

Source-backed Wolf [lobby startup](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/src/moonlight-server/sessions/lobbies.cpp) can continue asynchronously after lobby removal. Stop success plus empty lists does not cancel an unresolved create. Without an actually observed running owned container, ambiguous startup retains potentially used state, marks cleanup incomplete and prevents a next case. Do not delete retained remote state based on a name prefix, a timeout or lobby absence; further ownership/absence and startup-barrier qualification is an explicit operator recovery prerequisite. The runner has no unsafe force-cleanup or restart fallback. Local image preflight also cannot disable stock Wolf's automatic-pull fallback if another actor removes the exact image concurrently.

Pinned Wolf's [Docker runner](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/src/moonlight-server/runners/docker.cpp) names a container with `runner.name` plus its lobby UUID, and its stop handlers compare that UUID. [Runner setup](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/src/moonlight-server/sessions/common.cpp) receives each case's explicit native home and derives Pulse names from the lobby ID. The shared suite runner name alone therefore does not establish cross-case coupling and is unchanged. Asynchronous compositor/audio/runner teardown is still a hypothesis, not an attributed failure.

When an existing selected-file `collect` finds no startup JSON, the ephemeral root helper now revalidates the complete owned container ID, immutable image, owner marker and native home before read-only diagnostics. It returns only numeric/boolean Docker state, known process-role labels with numeric PID/parent/UID, and codes for exact fixed fatal lines in the packaged startup source. For example, the runtime's fixed `Wolf session Pulse server, sink and source are required` error maps to `runtime-audio-contract`; its presence has not been observed in the failed native runs. Raw logs, process arguments, environment, exception messages and filenames are never returned or saved. Logs and process-table capture each stop at 64 KiB, with 64 log lines and 64 process rows. Reads share the existing call deadline; an observation child is killed and reaped within a separate one-second bound if necessary.

Reports retain at most16 changed startup observations, preserving the first15 and latest with a truncation flag. Proven absence, unknown ownership/presence, unavailable and truncated diagnostics are distinct. Process roles/log findings grant neither input nor cleanup authority. A recognized fatal startup code makes the case nonpassing; unknown cause cannot pass without original startup/isolation/assertion evidence. Independent teardown still runs. [Ticket02](../docs/completed/specs/wolf-integration/tickets/02-native-frontend-and-receivers.md) records an intentionally interrupted forensic attempt, not a pass. Extra read-only latency is not an established repair.

Private results are exclusively published below `output/integration/<run-id>/`: sanitized machine-readable report, selected owned diagnostic log, actual PNG checkpoints and accessible failure captures. Reports, logs, selections and PNGs publish complete final names atomically. Collection selects fixed names in the pinned evidence directory, requires private regular files owned by that directory's identity and refuses symlinks, hard links, special files and partial names. Complete captures and selected evidence transfer independently of final-report publication; malformed JSON cannot discard other accessible files before cleanup. PNG structure/CRCs are checked on retention, but only a matching authenticated diagnostic capture record can satisfy an assertion. Missing/malformed reports or unverified capture identity never pass. Capture/transfer/publication failure remains nonpassing and does not suppress cleanup. Raw requests, environment/config/session dumps and media bytes are not exported. Screenshots can still reveal content and remain private; no upload or automatic pruning occurs.

Only after evidence collection and independently observed lobby/container absence may pinned state be removed. Wolf's configured automatic removal can race explicit teardown. The helper checks the previously observed complete owned Docker ID across all container states. A successful fresh exact-ID query can establish that it is already absent, including after inspect, stop or removal loses that race. Failed queries, malformed responses, prefixes, lobby absence and stop exit status alone cannot establish absence. Reports mark an attempt `already_absent` only on observed proof; genuine failures remain incomplete and unresolved absence retains state. Global discovery of unrelated resources still fails closed.

Reports separate behavior, evidence, cleanup, ownership identities, not-run cases and limitations. Locally removing retained artifacts is a separate explicit action after reviewing the exact printed run directory, for example `rm -r -- "output/integration/$RUN_ID"` with `RUN_ID` set to that one reported 32-hex identity. This command is not remote recovery and must never target content or production state.

Historical first frontend attempts failed before input on unknown native-device
access, then packaged integrity and actor-uinput admission. They retained startup
diagnostics and successful independent absence where available, not readiness
or receiver acceptance. [Ticket02](../docs/completed/specs/wolf-integration/tickets/02-native-frontend-and-receivers.md)
owns the failed checkpoints and later combined pass.

Pinned Wolf [`linked_devices`](https://github.com/games-on-whales/wolf/blob/ee271038da2b81c9e54c28c9daa7558692d415d6/src/moonlight-server/platforms/hw_linux.cpp)
emits `/dev/nvidia-modeset`, `/dev/nvidia-uvm` and `/dev/nvidia-uvm-tools`.
The host recognizes those exact paths while retaining equal host/container
paths and approved permissions; malformed/unknown devices refuse.

The host wraps packaged `inspect_runtime` in a bounded ephemeral stdlib helper,
never launching applications through Docker exec. Fixed errors map to
`Packaged inspection failed: <code>`; `app-uinput-access` denotes required
application access refusal. Unknown messages become `unknown-diagnostic`;
other exceptions expose only fixed class and numeric errno. Raw streams,
dynamic filenames and arbitrary exception text are discarded. Inspection
failure keeps input closed and enters independent teardown.

Actual read-only forensics found device-group access in runtime/frontend actors
but not a restricted support process. The sample did not identify that process
as the Worker; source separately established its deliberate group restriction.
The actor repair now consumes root-controlled approval and rechecks pidfds,
parent/start identities and credentials. Empty/malformed approval, absent
roots, denied actors or a live actor outside the app branch fail. Exited entries
grant no authority. Real temporary proc/status/package files and controlled
kernel observations exercise the actual inspector/coordinator refusal paths.

A later host parser failed on ordinary tab-delimited proc `Uid`/`Gid`; no lease
opened. Parsing now accepts exactly four equal decimal IDs separated only by
ASCII spaces/tabs. Mixed IDs, malformed/nontext/control-bearing observations
still refuse. A failed stop remained incomplete despite later absence;
automatic-removal contention was possible, not established as its cause.
Host-only fixes reused the selected image honestly; changed packaged runtime
received a new verified build rather than a provenance relabel.

## Maintained NES/FCEUmm exit smoke

`nes/fceumm` selects only `nes-fceumm`. Native Wolf launches the packaged `emulator_probe.py` through the normal image entrypoint/session `Cmd`, never Docker exec. Complete discovery, actual configured Wolf/Pulse health, ownership checks, complete effective-mount validation, exact image/source/stock inspection and input lease all precede selection or synthetic input. Selection and reproduction use the native `/home/retro/userdata/roms` view and selected unchanged stock catalog. There is no alternate host search, extra content bind, private title constant, downloaded fixture or retry after failure.

The suite owns [the gamepad definition](assets/input/suite-gamepad.json) and [ES mapping template](assets/input/suite-es-input.cfg). It discovers real SDL GUID/name/counts and exercises every declared button/axis/hat before seeding only disposable userdata. Stock configgen's actual buttons, axes, hats/player-device index and exit context must match. The [NES ticket03](../docs/completed/specs/wolf-integration/tickets/03-nes-guide-start-regression.md) pass observed packaged discovery and consumption, not just a computed GUID.

Earlier discovery attempts failed before launcher execution. One retained forwarding/SDL initialization but no enumeration metadata; a later instrumented attempt opened the expected node while SDL reported zero joysticks and app-local records were absent. Missing metadata was implicated, not established as the sole cause. Black captures did not supply emulator output. [Pinned discovery research](../docs/completed/specs/wolf-integration/research/native-lifecycle-and-actions.md#ticket-03-stock-sdl-discovery-boundary) records stock capability-classification behavior and the bounded publication correction.

The conditional repair publishes only the actual stock classifier's properties for the exact suite pad created by the already admitted live packaged NES probe. Command/executable, suite name, bus/vendor/product/version, creator/sysname/dev_t and newly created node checks constrain that publication. Stock `udevadm test-builtin input_id` must actually return `ID_INPUT=1` and `ID_INPUT_JOYSTICK=1`; no joystick or keyboard flags are invented. Publication reuses the atomic no-clobber app-local record and ownership-checked removal. Final keyboard publication still requires stock key classification; source admission, privileges, stock mappings, hints/GUIDs and final-only XTEST routing are unchanged.

`pad_discovery` retains classifier properties, runtime SDL version/init result, exact node/record observations and bounded first/latest enumeration counters. It binds actual SDL/libudev function addresses to the inventoried files' mapped device/inode and installed metadata, checked against the selected stock inventory. A no-load handle observes fixed stock SDL input-log branches; the prior callback and input priority are restored in `finally`. Libudev selection without fallback is required before discovery can qualify. Unknown modes, different mappings or mismatched metadata fail closed. Udev reads remain no-follow and limited to 4,097 bytes; only fixed classification keys and normalized values survive. No raw SDL log/error bytes, unknown paths or metadata are exported. Metadata or readability still cannot replace actual SDL rdev match/open/name/control qualification, native consumer observations or the Guide+Start exit gate.

The unchanged `emulatorlauncher -system nes -emulator libretro -core fceumm` receives the selected existing media and discovered controller arguments. Acceptance requires a pinned live RetroArch process, its exact mapped FCEUmm core and active emulator window with nonblank central rendered content throughout a two-second no-exit barrier. The content predicate excludes blank/uninitialized output and window borders; it is not a title, gameplay, menu or pixel-change oracle. Installed executable/core/info metadata, RetroArch version metadata and libretro core name/version are recorded without retaining raw metadata output or custom file hashes. The generated RetroArch input drivers, root-controlled final-source live identity, actual udev keyboard classification and emulator-opened final/pad device numbers are independent requirements, not inferred from receiver success.

If the retained pre-chord frame is blank, the probe re-establishes
continuous readiness for the same pinned emulator within the existing
startup budget. It sends no chord until a fresh, nonblank capture and
a live recheck succeed. An unavailable capture or changed process
still fails.

Only the owned native pad's Guide+Start is assertion input: synthetic gamepad → existing adapter → unchanged stock hotkeygen. Assertion `stock-native-observed-exit-v3` requires completed press/release, the same pinned emulator ending after that chord and stock launcher completion with code zero. The shared lifecycle ends on those combined observations, without starting a replacement EmulationStation. Live/output and identity barriers, actual native-device consumption, input release, stock integrity, required evidence and successful owned cleanup remain mandatory. A sent event, process disappearance, PNG or launcher zero alone cannot pass.

`termination_observation.mechanism` is `pidfd-and-stock-launcher`. Its emulator PID/start matches the transition identity and `live` is false; its distinct launcher PID/start has observed `code: 0`. Launcher/executable observations remain bound to the selected stock inventory. `kind`, `complete`, `classification` and private-stream flags describe bounded diagnostic log parsing, not generated log hashes. Neither a missing stream nor logging errors, signaled classification or unclassified records independently veto an otherwise complete observed shortcut exit. This proves no graceful shutdown mechanism, save persistence or frontend recovery.

The private pipe consumer still drains merged stdout/stderr continuously, retains at most 8 MiB in memory and discards excess while continuing to drain. Oversize, missing EOF, read failure or incomplete records make log classification unavailable, not process observations invalid. The post-launcher EOF wait remains 250 ms; cleanup cancels and joins the consumer within one second. Raw bytes are never exported or written to disk and are cleared during owned cleanup. Reader-close failure, required evidence publication/transfer loss and unsafe or failed cleanup remain nonpassing. No tracing, extra permissions, process-wide file-size limit or stock rewrite is used.

`termination_observation.classification` distinguishes `classified`, parser `rejected` and `stream-unavailable`. A classified result supplies diagnostic `exited` or `signaled` kind. Rejected complete bytes retain only a fixed predicate category such as `logging-error`, `malformed-launcher-record` or `trailing-output`, never private text. Stream-unavailable means the classifier did not run; its reason is null and bounded byte-count/EOF/overflow/read-error/cancellation/draining flags remain visible. `complete` means a log classification exists, not that shortcut acceptance passed. Final JSON and later incomplete boundaries retain the same pre-cleanup diagnostic observation.

For a diagnostic `logging-error` rejection, `classification.logging_error` describes only the first envelope. `status` is `recognized`, `unknown` or `truncated`; `exception` is a fixed builtin category or `unknown`. `condition` is `format-arguments`, `closed-stream`, `encoding-error`, `os-error` or `unknown`. Numeric errno is retained only for recognized OS exceptions with a valid 1 through 4095 prefix. Exact exception strings, traceback text, source lines, Message/Arguments, paths, filenames and function names are never exported. Up to eight exact pinned public frame locations become fixed role/line pairs; other frames set `unknown_frames`. The first-envelope scan is capped at 8 KiB and 128 lines; exceeded bounds retain no partial categories/frames. `additional_markers` records another marker only, not another proven exception. These patterns are not authenticated runtime stack provenance or proof of cause of death, and do not authorize a logging investigation or extra native campaign.

No post-exit frontend readiness or screenshot is required for any emulator. Independent normal frontend/transport readiness and all five receiver cases remain unchanged. Direct final-key injection, exit commands, test-sent signals, pre-chord death, wrong or replaced process identity, ineffective exit, pending/nonzero launcher and forced emulator teardown cannot satisfy observed shortcut exit. A stock log saying `signaled` is not itself proof that the test sent a signal; actual test-sent termination is tracked and rejected independently.

[NES ticket03](../docs/completed/specs/wolf-integration/tickets/03-nes-guide-start-regression.md)
records the historical host and packaged failure sequence:

- Incomplete fixture integrity refused before selection/input. Later import,
  typing, capture-retention and launcher-normalized-signal false passes received
  actual regression controls without weakening the production gate.
- Discovery qualified after stock-classifier publication, but a later run still
  failed RetroArch version parsing before native consumption. Actual stock output
  uses a complete `Version:` record without a required `v` prefix. Parsing now
  accepts one valid record and rejects missing, malformed or duplicate records.
- A subsequent attempt retained nonblank pre-exit output but lost final JSON/log
  at a remote-operation boundary. Its cause, chord/exit and consumer acceptance
  stayed unknown despite successful cleanup.
- Later stricter natural-exit attempts retained native consumption, both chord
  phases, pinned death and launcher zero but failed unavailable classification,
  then identified `logging-error`. The private memory-only bytes were cleared;
  their exact exception and natural exit cannot now be inferred.

The approved `stock-native-observed-exit-v3` attempt reproduced the original
selection and passed actual output/udev device/profile/configgen consumption,
the two-second live barrier, Guide+Start press/release, same-emulator exit,
launcher zero, required evidence and both cleanups without forced teardown.
Diagnostic logging rejection remained visible, not fixed. A separate same-image
normal frontend/five-receiver run passed its own gate, not post-exit recovery.
Later full/expanded support and other backends received separate acceptance.

The following commands are maintained verification entry points, not evidence
that documentation publication ran them. Historical host coverage and hook
exceptions remain in the ticket and [tooling](../docs/current/tooling.md).
Qualification publication changes metadata, not packaged source or its image.

```sh
uv run pytest \
  tests/integration/local/runtime/diagnostics/emulators/lifecycle/test_process_exit.py::test_observed_process_exit_passes_with_logging_error_and_no_frontend
uv run pytest \
  tests/integration/local/runtime/diagnostics/emulators/ \
  tests/integration/local/runtime/emulators/duckstation \
  tests/integration/local/runtime/frontend/test_desktop.py \
  tests/integration/local/native/coordination/ \
  tests/integration/local/native/emulators/ \
  tests/integration/local/native/frontend/ \
  tests/integration/local/native/input/ \
  tests/integration/local/native/preparation/ \
  tests/integration/local/native/replay/ \
  tests/integration/local/native/reports/ \
  tests/integration/local/runtime/frontend/ \
  tests/integration/local/runtime/input/inspection/ \
  tests/integration/local/qualification/media/test_qualification.py
uv run pytest
uv run pre-commit run --files \
  src/batocera_gow/host/native/*.py \
  src/batocera_gow/host/native/*/*.py \
  src/batocera_gow/host/remote_payload/native/target.py \
  src/batocera_gow/host/remote_payload/native/context.py \
  src/batocera_gow/host/remote_payload/native/session.py \
  src/batocera_gow/host/remote_payload/native/system.py \
  src/batocera_gow/host/remote_payload/native/system_policy.py \
  src/batocera_gow/host/remote_payload/native/development.py \
  src/batocera_gow/host/remote_payload/native/diagnostics.py \
  src/batocera_gow/host/remote_payload/native/images.py \
  src/batocera_gow/host/remote_payload/native/cleanup.py \
  src/batocera_gow/host/remote_payload/native/storage_probe.py \
  src/batocera_gow/host/remote_payload/native/request.py \
  src/batocera_gow/runtime/diagnostics/emulators/lifecycle/*.py \
  tests/integration/local/runtime/diagnostics/emulators/lifecycle/*.py \
  tests/README.md
pre-commit run --all-files

uv run batocera-gow-native list nes/fceumm
nes_smoke() {
  uv run batocera-gow-native run \
    --authorize-native --native-authorized-target "$BATOCERA_GOW_SSH_TARGET" \
    --native-authorized-root "$BATOCERA_GOW_HOST_ROOT" --host-root "$BATOCERA_GOW_HOST_ROOT" nes/fceumm \
    --build-manifest output/gow-full-x86/build-manifest.json \
    --render-node /dev/dri/renderD128 \
    --video-caps 'video/x-raw(memory:CUDAMemory)' "$@"
}
NES_RECORD='/path/to/private/original-run/nes-fceumm-selection.json'
nes_smoke --reproduce-selection "$NES_RECORD"
```

The helper function is only a local shell shorthand for the same explicit command, not a retry loop. Supply any independently inspected `--infrastructure-container <complete-64-hex-id>` arguments on **each** invocation when the installed target requires them. Changed diagnostics cannot use ticket 02's image identity as current-checkout evidence. Host tests exercise deterministic transition failures plus real owned subprocess/pidfd and filesystem effects; they do not establish native acceptance.

Only actual absence/empty/unsupported-only NES media produces exactly `Skipped: no compatible mounted media`, with native consumption untested, zero passing exit cases and `No emulator exit coverage`. Selection errors, missing roots/permissions/firmware, changed members, unavailable controls/core/output/readiness, ineffective exit, capture failure and incomplete cleanup are failures. Eligible media is chosen once; no custom ROM or game-specific input oracle is required. Startup failures and earlier failed attempts remain visible.

Every eligible attempt retains `nes-fceumm-selection.json` privately in its printed owner-only run directory, even on accessible failure paths. It contains private filenames/member identities, is deliberately not sanitized into an unusable record, and is never included in the sanitized summary. The required launch capture is `nes-fceumm-emulator-before-exit.png`; retain an accessible `nes-fceumm-emulator-failure.png` on failure. There is no post-exit frontend capture. PNG decoding/CRC, bounded private collection and selected capture-record checks still apply; custom capture hashes do not. No media bytes, raw logs, environment/config dumps or production profile are exported. The report binds opaque media reference, catalog/profile/assertion/backend metadata, selected image/build and cleanup observations.

The shared selection writer publishes a complete owner-only record atomically and exclusively. Collection can retain its opaque reference before the final probe report, so a later probe failure cannot erase the selected attempt's reproduction input. Immediately before stock launch, ticket 01 rechecks the same private member metadata after controller qualification. Stock launcher, executable/core/info, configgen and suite-profile metadata are checked against the selected image/inventory; custom source, backend or suite-asset digests are not required.

Incomplete causal evidence is separate from final acceptance. At most seven fixed owner-only atomic JSON publications are selected: `emulator-before-chord.json`, `emulator-chord-pressed.json`, `emulator-chord-released.json`, `emulator-launcher-exit.json`, `emulator-failure.json`, `emulator-cleanup-start.json` and `emulator-cleanup-returned.json`, each prefixed locally by `nes-fceumm-`. Every record has `status: incomplete`; none replaces `emulator-probe.json`. They retain selected media/profile/consumer observations, numeric process identities/status, authenticated capture identities and bounded private-stream flags. Raw launcher bytes and arbitrary exception messages are never exported. A press/release record alone observes source injection, not successful shortcut exit; missing later records mean unavailable evidence, not inferred completion.

Cleanup collection also requests the existing bounded owned-container/process/fixed-failure-code observer when startup exists but final JSON does not. Phase-tagged results remain in `startup_observations`, including cleanup-phase observations, without widening that fixed schema or granting authority. Auto-removal may leave only proven absence, while a failed inspection remains unknown. Helper failures expose only validated category/code and numeric errno. Neither diagnostic absence nor successful independent cleanup passes a missing final report. The real-process/filesystem/helper regressions passed within the historical 480-test host suite. They exercise incomplete evidence, stream failure reasons, full-budget missing-final progression and nonpassing aggregation. Evidence writes and read-only observations add latency and are not a demonstrated repair of the earlier unknown native cause. The later successful v3 run retained its final report; it does not repair or relabel that earlier failure.

For a separately authorized reproduction, select the original attempt's private
record rather than a new random input. Never print or publish its contents.
The bounded reader stages it only into the newly inspected disposable control
directory before leasing input; native validation refuses missing/changed files
without rerolling.

```sh
nes_smoke --reproduce-selection "$NES_RECORD"
```

The following optional, explicitly authorized native controls exercise only suite-owned lobbies, processes and input, with the **same** selected media. They are not recorded as executed by the successful normal run. Each must be nonpassing for its intended observed reason and retain successful independent owned cleanup. A prerequisite refusal or no-media skip is not execution of a control. Never redirect a control to production state or count its forced teardown as exit proof.

```sh
nes_smoke --reproduce-selection "$NES_RECORD" --negative-control launcher-error
nes_smoke --reproduce-selection "$NES_RECORD" --negative-control withhold-readiness
nes_smoke --reproduce-selection "$NES_RECORD" --negative-control withhold-chord
nes_smoke --reproduce-selection "$NES_RECORD" --negative-control wrong-window
nes_smoke --reproduce-selection "$NES_RECORD" --negative-control pre-chord-death
nes_smoke --reproduce-selection "$NES_RECORD" --negative-control early-native-exit
```

`launcher-error` asks stock configgen for a deliberately absent core. `pre-chord-death` signals only the pinned owned emulator and records forced teardown. `early-native-exit` sends the native chord before the live barrier and must fail as premature exit. Other controls withhold a required observation/action; `wrong-window` withholds active-window attribution. Existing host lifecycle/process seams cover wrong PID/PID reuse, pending/nonzero launcher, ineffective exit, missing chord, capture loss and test-sent signals even when launcher status is normalized to zero. These controls do not require a logging or frontend-return campaign. No fault mode may publish a passing normal assertion.

Selected emulator deadlines are startup40seconds, continuous live output2 and exit15, with0.05-second observations. The diagnostic retains its240-second alarm; lease/scenario/evidence/cleanup remain independently bounded. There is no frontend-return budget. The historical pass exercised those bounds for its selected route, not a general performance guarantee. Gameplay, other shortcuts and client/controller forwarding require separate evidence.

## Remaining libretro exit smoke

Each tier selects exactly one stock system/backend/core. It uses the same packaged `emulator_probe.py` command and v3 observed-exit lifecycle as NES, without widening native pad admission or changing stock configgen, hotkeygen or controller mappings.

| Tier              | Report case               | Stock system folder | Exact backend/core       |
| ----------------- | ------------------------- | ------------------- | ------------------------ |
| `snes-smoke`      | `snes-snes9x`             | `snes`              | `libretro/snes9x`        |
| `megadrive-smoke` | `megadrive-genesisplusgx` | `megadrive`         | `libretro/genesisplusgx` |
| `atari2600-smoke` | `atari2600-stella`        | `atari2600`         | `libretro/stella`        |

The folder and supported extensions come from the inspected pinned stock `es_systems.cfg`, not this table or a host directory scan. SNES accepts its stock cartridge/archive formats, including `.sfc`; Mega Drive includes `.bin`, `.gen` and `.md`; Atari 2600 includes `.a26` and `.bin`. The complete declarations remain in [cases.json](assets/media/cases.json). Ordinary cartridges need no external BIOS. Special-chip/add-on or firmware-dependent selected content still needs compatible prerequisites and actual native qualification; an eligible launch failure is not media absence.

After separately authorized packaging and exact-image inspection, use the same SSH/content settings and installed render-node/video-caps arguments as the NES command. These are invocation examples; the observed dispositions below apply only to their recorded runs:

```sh
uv run batocera-gow-native list snes/snes9x
uv run batocera-gow-native run \
  --authorize-native --native-authorized-target "$BATOCERA_GOW_SSH_TARGET" \
  --native-authorized-root "$BATOCERA_GOW_HOST_ROOT" --host-root "$BATOCERA_GOW_HOST_ROOT" snes/snes9x \
  --build-manifest output/gow-full-x86/build-manifest.json \
  --render-node /dev/dri/renderD128 \
  --video-caps "$GOW_NATIVE_VIDEO_CAPS"
```

Select `megadrive-smoke` or `atari2600-smoke` instead for those independent cases. Supply any independently inspected `--infrastructure-container` arguments on each invocation. Do not wrap attempts in a retry loop. The fixed startup/live/exit budgets are inherited from NES. The recorded SNES/Atari passes exercised them; Mega Drive has no native launch or exit qualification.

`GOW_EMULATOR_CASE` carries the selected exact case through the inspected environment while the admitted command stays unchanged. Stock launch uses that case's system and core; live observations pin `/usr/bin/retroarch`, its exact core command and mapped core, and measured executable/core/info/version identities. Actual udev backend selection, final-device keyboard classification and opened final/pad identities remain separate requirements from receiver success. The same native Guide+Start press/release, live-before-chord barrier, same-emulator exit, launcher zero, evidence and both cleanup gates apply. No natural-log classification, replacement frontend or test-sent signal can supply success.

Each case retains `<case>-selection.json`, `<case>-emulator-before-exit.png`, accessible failure captures and the existing case-prefixed final/incomplete evidence. Reproduce an attempted case with its own owner-only `--reproduce-selection output/integration/<run-id>/<case>-selection.json`, never the NES record or another case's media. Wrong-case reproduction and wrong case/system/core reports, including absence reports, fail closed. Missing/empty/unsupported-only media skips only the requested case as `Skipped: no compatible mounted media`; native consumption remains untested and the run claims no emulator exit coverage. Root/access errors, changed selected files, missing eligible prerequisites, wrong devices/core, startup/chord/launcher/evidence failures and incomplete cleanup remain nonpassing.

The existing host lifecycle and packaged-process media tests cover these bounded behaviors with synthetic non-ROM files. They establish neither native success nor native media absence. Actual qualification belongs in its private run directory, tied to the selected media, backend/profile, image/source and assertion identities. All three reusable public declarations remain unqualified/null.

### Observed ticket 04 dispositions

The historical [remaining-libretro ticket04](../docs/completed/specs/wolf-integration/tickets/04-remaining-libretro-regressions.md) records:

| Case                     | Observed disposition                         |
| ------------------------ | -------------------------------------------- |
| SNES/Snes9x              | Original-selection native observed-exit pass |
| Atari2600/Stella         | Original-selection native observed-exit pass |
| Mega Drive/GenesisPlusGX | `Skipped: no compatible mounted media`       |

SNES/Atari retained stock launch/output, actual native device/profile
consumption, the two-second live barrier, native Guide+Start press/release,
same pinned emulator exit, launcher zero and both cleanups without forced
teardown. Owner-only selected-run qualifications applied to those selections,
not public templates. Mega Drive reached mounted-media discovery but had no
compatible input; it supplied no launch/output/consumption/exit proof.
Separate same-image NES and frontend/five-receiver controls passed.
These checkpoints did not alone complete the baseline or qualify later edits.
Both final release matrices now have their own acceptance above.

## DuckStation exit smoke

`duckstation/opengl` selects only `psx-duckstation` with OpenGL; `duckstation/vulkan` selects only `psx-duckstation-vulkan` with Vulkan. These are two variants of the existing DuckStation backend, not another backend. The shared `batocera_gow.runtime.emulators.media.catalog` module supplies both host and packaged probe declarations. Selection occurs after effective inspection, under the existing lease, against the stock `/userdata/roms/psx` declaration. Supported formats are `.cue .img .mdf .pbp .toc .cbn .m3u .ccd .chd .iso`; a loose `.psexe` is not a stock launch route. CUE tracks and playlist members retain their private member metadata and relationships. Reproduction reuses the original selected record and rejects changed/missing/symlinked members rather than choosing another disc.

The probe retains the selected absolute stock launcher: `/usr/bin/emulatorlauncher` on43.1 or `/usr/bin/batocera-launch` on44, followed by `-system psx -emulator duckstation -core duckstation`. The pinned [43.1 stock generator](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/core/batocera-configgen/configgen/configgen/generators/duckstation/duckstationGenerator.py) and inspected44 plugin return bare `duckstation-qt -batch -nogui -- <disc>`, allowing the scoped PATH prefix to select the project wrapper only after stock configgen writes its final settings. Stock enables SDL, disables Evdev/XInput/RawInput, supplies `SDL_GAMECONTROLLERCONFIG` and `SDL_JOYSTICK_HIDAPI=0`, and selects the unchanged `duckstation` LeftAlt+F4 context. The test sends ordinary Guide+Start through the stock mapping, never Alt+F4 directly.

Before ES reads its catalog, normal state initialization installs the release-selected partial command into `/userdata/system/configs/emulationstation/es_systems_gow_duckstation.cfg`. The packaged43.1 asset is `/opt/gow-full-x86/es_systems_gow_duckstation.cfg`;44 selects `es_systems_gow_duckstation_v44.cfg` in that directory. The only PSX command change is `PATH=/opt/gow-full-x86/emulator-wrappers:$PATH` before the selected stock launcher, retaining normal ES placeholders. Descriptor-pinned/no-follow traversal and private publication prevent root operations from following substituted app paths. Expected bytes are a no-op; modified destinations, unsafe catalog files and conflicting user PSX commands are preserved and reported, never reordered or overwritten. The direct native launcher requires the same exact installed command and absence of conflicting user commands. It cannot qualify a test-only route absent from ES.

`emulator-wrappers/duckstation-qt` reads final `[GPU] Renderer` after configgen. OpenGL on the retained X11 path opens live EGL/X11. The policy follows pinned [EGL config selection](https://github.com/duckstation/old-releases/blob/3a08ad18406efc1ddc4927a59bea715961bb63fa/src/util/opengl_context_egl.cpp#L478-L616) and [context ordering](https://github.com/duckstation/old-releases/blob/3a08ad18406efc1ddc4927a59bea715961bb63fa/src/util/opengl_context.cpp). It discovers a live screen-compatible native visual and adds Qt's supported `-visual <id>` pair. No session visual/config ID is persisted or hardcoded. Discovery/validation failure refuses launch without an uncorrected retry, renderer substitution or loader-path rewrite. Actual44 stock selects native Qt Wayland when its Wayland environment is present. That route omits X11 discovery and visual arguments, and requires the real Wayland plugin and active DuckStation toplevel. It is not forced to xcb. Vulkan independently skips GL discovery and retains its original argv. Final exec remains absolute untouched `/usr/bin/duckstation-qt`.

Each native variant seeds its supported stock `psx.duckstation_gfxbackend` preference, `psx.bezel=none` and private INFO file/console logging in disposable userdata. The undecorated setting matches the working beta profile and excludes stock configgen's optional MangoHUD bezel insertion from this emulator/shortcut case. It does not change runtime defaults or operator userdata. MangoHUD-enabled bezels remain outside this qualification. Live readiness checks the final generated renderer and pins the bounded regular log opened by the original emulator, without waiting for buffered renderer records.

The two DuckStation integration variants run the unchanged stock launcher under a test-only supervisor. The test records the original launcher and emulator exits first. It can use the time still available on the same exit deadline to prove no adopted helper remains, without holding the stock processes or starting cleanup. Missing proof, a helper still live at the deadline, or settlement during forced teardown cannot qualify the run. The collector retains a bounded private sample and interprets the ordered device/context/framebuffer records. The supervisor does not run during ordinary gameplay or prove how container PID 1 would adopt a DuckStation helper. See [the supervision standard](../docs/standards/batocera.md#test-only-emulator-launch-supervision).

On 43.1, the test can accept the one stock `evmapy` mapper `SIGKILL`
reap after the exit chord starts. It matches the pre-chord mapper's
live process and verified script to the original wait, then still
requires both original exits, an empty tree, report EOF and the complete
log before the deadline. Neither additional abnormal reaps nor
runner-initiated cleanup qualify. The receipt does not identify who
sent the signal.

The v44 integration probe also uses stock `dbus-run-session`, as stock
EmulationStation does. Its private session bus lives outside the supervised
launcher tree so an automatically started D-Bus helper cannot keep the test's
log writers unsettled. This does not replace the hotkey system bus or change
the 43.1 probe's session setup.

OpenGL reports desktop OpenGL or the pinned renderer's negotiated OpenGLES context; Vulkan must activate Vulkan. Software fallback, missing or ambiguous activation, wrong process or wrong Qt visual arguments cannot qualify. Mode evidence supplements the selected-disc, rendered-output, live input and exit gates.

The v44-only disposable PSX fixture also seeds stock `psx.duckstation_PatchFastBoot=true` and requires actual generated `BIOS/PatchFastBoot=true` before recording `prerequisites.bios.fast_boot`. This skips firmware animation, not guest intros, and does not modify operator defaults, stock files or the read-only supplied firmware. It leaves the ordinary 2second continuously observed output barrier, 40second startup budget and 15second exit budget unchanged. Review the original frame to distinguish guest output from BIOS animation; elapsed time, a fast-boot preference or a nonblank image alone is not selected-game readiness. Original emulator/window exit, released neutral input, launcher0 and the independently read stock callback receipt remain required together. Failure capture uses the selected display path before owned teardown.

[Ticket06](../docs/completed/specs/batocera-v44-upgrade/tickets/06-duckstation-qualification.md) is Done with independent normal-image OpenGL/Vulkan guest-loading, actual provider/GPU joins and stock exit. Final09 repeats both on normal D, with same-production-actor passive provider brackets and unchanged endpoint identities. This is not atomic/exclusive provider-use or gameplay/client proof. Earlier experimental failures and content-identical mtime differences remain retained, not relabeled successes.

The passive DuckStation provider collector treats `maps` and each
`map_files` lookup as separate observations. If the failed address range
is gone and the original pidfd, executable and ancestry still match,
discard that whole sample. Only a new complete sample taken inside the
original deadline may count. A failed lookup with the range still
present, a lost actor, permission failure or a missed side of the
publication bracket cannot pass. The launcher and controller input
never wait for the collector.

Both renderer cases check provider prerequisites before allocating case
state. A missing selected render node or injected driver source blocks
that case without starting DuckStation. An invalid or unsettled helper
reply fails; it is not a missing-resource result. If the game reaches
rendering, the original actor and both provider samples are required
even with `--debug off`. See
[ticket 13](../docs/completed/specs/optional-image-debug/tickets/13-duckstation-provider.md)
for exact-image witnesses and the remaining acceptance limits.

Host regressions exercise startup filesystem effects and conflict preservation; wrapper exec/PID/argv/environment and refusal boundaries; controlled EGL policy calls; authenticated two-screen Xlib visual validation; interpreter-to-ELF/pidfd gates and pinned-process open-log observations; and separate renderer qualification. The startup reducer also recognizes only the wrapper's fixed refusal messages in the bounded stock stderr record. Actual wrapper-to-reducer tests and private/quoted/partial/unframed rejection controls cover that protocol. These host checks do not replace packaged NVIDIA rendering and native exit.

Firmware is operator-supplied through the existing read-only BIOS mount. Inspect the actual stock-selected regional/universal candidate and generated firmware route, not merely candidate presence. A supported independently owned read-only BIOS view can use the existing `BATOCERA_GOW_BIOS_ROOT` interface without modifying the operator library. Recognized availability is not boot compatibility. An eligible disc with missing/unusable firmware or failed output is nonpassing, not a no-media skip. There is no acquisition, replacement firmware, copied production configuration or custom PS1 program.

Backend evidence pins the actual Qt executable and child identity. Native consumption requires the suite pad actually open in that process, the effective SDL environment consuming the suite GUID/buttons/axes/hat, generated Pad1 mapping and unchanged stock exit context. The observed discovery count and actual opened joystick identities must establish a single suite-pad topology. The report labels its player index as configured and its index basis as that observed topology, not independently logged SDL player state. RetroArch drivers/core metadata and a final-keyboard event FD are not Qt requirements.

Display acceptance combines an open member of the selected disc with an active normal fullscreen, nonmodal, nontransient game-render window and nonblank authenticated pixels. Pinned first-party [Qt window code](https://github.com/duckstation/old-releases/blob/3a08ad18406efc1ddc4927a59bea715961bb63fa/src/duckstation-qt/mainwindow.cpp) changes the render title from its application name only for a valid running system. Private titles are checked in memory, never reported. Qt settings/error dialogs, a live PID or arbitrary nonblank windows cannot supply the observation. The existing exact-request BadWindow handler also protects the bounded property reads; destroyed windows remain unavailable.

The installed DuckStation informational command can return code1 and
`DuckStation Version  ()`. Pinned [Qt parsing](https://github.com/duckstation/old-releases/blob/3a08ad18406efc1ddc4927a59bea715961bb63fa/src/duckstation-qt/qthost.cpp)
uses `-version` and failure status for informational mode. Empty compiled
tag/branch output is retained as observed metadata, not an invented semantic
version or binary Git revision. [Batocera's recipe](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/emulators/duckstation/duckstation.mk)
records its package source separately.

[DuckStation startup research](../docs/completed/specs/wolf-integration/research/duckstation-startup-failure.md)
retains the historical failed sequence without making old image hashes a
prerequisite for using this guide:

- The first configgen `KeyError` had no exact missing-key or BIOS attribution.
  A real unchanged-stock consumer proved missing normal frontend locale defaults.
  Correcting the host launch environment advanced startup, but did not stop the
  later pre-chord emulator death.
- Early bounded private stderr had no supported role. Missing kernel/coredump
  records did not exclude a crash or graphics failure; cleared private bytes
  cannot be reclassified.
- Later fixed roles observed EGL-display/context creation failures. Passive
  first/latest samples found stock and injected providers at different instants,
  not simultaneous residency or proof of successful API use. Architecture-aware
  GLX preload still did not by itself qualify Qt surface creation.
- Read-only CHD verification and firmware readability/size checks passed, but
  did not prove guest bootability, firmware compatibility or nonsignal exit.
- A causal EGL-X11 comparison added only NVIDIA GBM selectors to a fresh child,
  changing display acquisition failure into a current matching-window context.
  That explicit-platform probe was not DuckStation's Qt launch or shortcut
  acceptance, and the requested GL version was not a queried runtime version.

The [pinned NVIDIA EGL-X11 source](https://github.com/NVIDIA/egl-x11/blob/cad025e58ac53b8a6668f573b7cf7ed36c844a38/src/x11/x11-platform.c#L1106-L1122) calls `gbm_create_device` and rejects a non-NVIDIA backend. The stock GBM library searches `/usr/lib/gbm`, where only `dri_gbm.so` is present; the injected driver supplies the valid NVIDIA allocator. The packaged GBM correction shares the existing selectors between bridge and app instead of setting them only for the bridge. It did not change other graphics/LD/JSON behavior or stock default OpenGL; the later packaged GLX preload correction is described above. This does not diagnose all Docker OpenGL. The working-app database `PermissionError` is a separate generated-output prerequisite already fixed in the updated image. The user's manual Vulkan startup is not suite qualification, and Vulkan is not the selected workaround.

Historical acquisition-only controls also reached explicit EGL-X11 under normal app identity with injected providers and normal child cleanup. They did not qualify Qt/DuckStation output, shortcuts or an X11 override. [The surface investigation](../docs/completed/specs/wolf-integration/research/duckstation-startup-failure.md#corrected-qt-visual-actual-surface-success) records the distinct later Qt result.

The acquisition executable and temporary admissions were removed. The later tracing/matching-window/corrected-Qt sequence remains in [startup research](../docs/completed/specs/wolf-integration/research/duckstation-startup-failure.md#corrected-qt-visual-actual-surface-success). HUD-disabled surface success did not resolve the separate HUD-enabled acquisition failure. The wrapper still preserves HUD settings and refuses failed OpenGL discovery. The maintained PSX fixture instead declares the supported no-bezel launch above, matching beta; its results cannot qualify MangoHUD-enabled decorations.

The [existing selected-stderr protocol](../docs/completed/specs/wolf-integration/research/duckstation-startup-failure.md#small-supported-role-protocol) separately adds fourteen fixed graphics/crash roles to the original five, with no schema change. It recognizes exact GPU-device errors, nested EGL/GLAD failures, specific EGL attempt failures and the Linux crash-handler SIGSEGV/SIGBUS/abort lines. It discards interpolated values, pointers and backtrace frames; source filenames do not prove loaded modules. A role is an untrusted observation, never authenticated cause or exit acceptance.

The extension preserves stock line596 stderr isolation, stops at the next logger envelope, and examines only complete selected payload lines within the latest 64 KiB / 256-line limits. It does not inspect stdout context-success messages, command/environment prelude or source echoes. The existing single 0.25-second settle only follows observed pre-chord death/completion; one frozen observation survives cleanup and the private buffer is cleared. Missing or unmatched roles cannot exclude EGL, GLAD, GPU, media, BIOS or other causes. No diagnostic vetoes valid combined shortcut observations or makes dead startup pass.

[DuckStation ticket05](../docs/completed/specs/wolf-integration/tickets/05-duckstation-regression.md) records complete historical host checks, real two-screen/startup/process controls and the explicit below-policy coverage/inherited-file hook exceptions. Those exceptions are not current compliance or native proof.

The ordinary maintained CLI subsequently passed OpenGL and Vulkan independently with the same supported original selection and separate disposable state. OpenGL used live visual discovery; Vulkan did not. Both retained actual backend/output, SDL consumption, native Guide+Start press/release, pinned exit, launcher zero, required evidence and independent cleanup. Packaging preserved stock before target loading. [The controlled invocation/fixture comparison](../docs/completed/specs/wolf-integration/research/duckstation-startup-failure.md#native-regression-invocation-and-fixture-correction) explains forced-NV12 and default-bezel defects; earlier failures remain failed. These passes qualify the supported `psx.bezel=none` fixture, not MangoHUD-enabled bezels or gameplay. They did not authorize a profile change or restart.

```sh
uv run batocera-gow-native list duckstation/opengl
uv run batocera-gow-native list duckstation/vulkan
uv run batocera-gow-native run \
  --authorize-native --native-authorized-target "$BATOCERA_GOW_SSH_TARGET" \
  --native-authorized-root "$BATOCERA_GOW_HOST_ROOT" --host-root "$BATOCERA_GOW_HOST_ROOT" duckstation/opengl \
  --build-manifest output/gow-full-x86/build-manifest.json \
  --render-node /dev/dri/renderD128 \
  --video-caps 'video/x-raw(memory:CUDAMemory)'
```

Supply required independently inspected `--infrastructure-container` arguments on every invocation. Use the retained owner-only `--reproduce-selection output/integration/<original-run-id>/psx-duckstation-selection.json` for both modes; do not reroll failures. Repeat the illustrated OpenGL invocation with `duckstation/vulkan` and the same verified manifests/selection; the runner allocates a separate owned run/state/report. The unchanged finite startup/live/exit budgets passed for the recorded PSX selection and image, not every disc. The same v3 live barrier, native press/release, pinned termination, launcher zero, evidence/input release and both independent cleanups apply. Gameplay, MangoHUD-enabled bezels, other shortcuts, graceful shutdown and post-exit frontend recovery remain untested. Public case templates remain unqualified/null; private qualifications distinguish `duckstation-qt/OpenGL` from `duckstation-qt/Vulkan`, while installed executable/version identity remains the unchanged stock Qt identity.

## xemu exit smoke

`xemu/stock` selects only `xbox-xemu`. It preserves all five other emulator subsets and the independent frontend/five-receiver tier. Selection uses the exact stock `/userdata/roms/xbox` folder and `.iso .squashfs` extensions under the inspected existing read-only ROM mount. Raw `.xbe`, `.xiso` and another system's disc are not eligible. Extension eligibility is not proof of XISO structure or boot compatibility. Missing/empty/unsupported-only media skips visibly without exit coverage. Eligible media with missing firmware, an unqualified HDD seed, metadata/backend/config failure or failed launch/exit remains nonpassing.

The unchanged [stock generator](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/core/batocera-configgen/configgen/configgen/generators/xemu/xemuGenerator.py) runs `/usr/bin/xemu -config_path /userdata/system/configs/xemu/xemu.toml`. The [stock configuration](https://github.com/batocera-linux/batocera.linux/blob/155c2d8d304cbb53db52e9479dcf683392821d5c/package/batocera/core/batocera-configgen/configgen/configgen/generators/xemu/xemuConfig.py) puts the disc in `sys.files.dvd_path`, not emulator argv. The probe checks that generated path and an actual open disc FD. For squashfs it observes stock's read-only mounted selection and its loop backing; it never mounts or unpacks content itself. A stock mount failure is an attempted-case failure. No extra capability or content mount is added.

Before launch output can qualify, `mounted_media.inspect_xiso` reads only the actual resolved ISO's metadata after the selected ISO or stock squashfs backing/read-only attribution. It requires a complete 2048-byte descriptor at sector 32, both `MICROSOFT*XBOX*MEDIA` signatures at descriptor offsets `0` and `0x7ec`, little-endian unsigned root-sector and byte-length fields at `0x14` and `0x18`, and a root extent within the actual image size. Variable root locations, byte lengths, empty roots and nonzero timestamp/reserved fields are allowed. No fixed sector-264 root or 64 KiB image-size alignment is imposed. An invalid eligible selection fails execution, never becomes a no-media skip and is not rerolled.

The descriptor layout and empty-root semantics follow pinned [xdvdfs volume](https://github.com/antangelo/xdvdfs/blob/6b05af7fba79d567ef8c9698c8702b8d782248b8/xdvdfs-core/src/layout/volume.rs), [volume reader](https://github.com/antangelo/xdvdfs/blob/6b05af7fba79d567ef8c9698c8702b8d782248b8/xdvdfs-core/src/read/volume.rs) and [region](https://github.com/antangelo/xdvdfs/blob/6b05af7fba79d567ef8c9698c8702b8d782248b8/xdvdfs-core/src/layout/region.rs) sources, corroborated by [extract-xiso](https://github.com/XboxDev/extract-xiso/blob/b72e5b60d598ec6df80534cda19cdcd4361aa18c/extract-xiso.c). [Official xemu disc documentation](https://xemu.app/docs/disc-images/) requires XISO rather than conventional ISO and excludes full redump images. Pinned xemu [disc attachment](https://github.com/xemu-project/xemu/blob/fc9980d2962cbec656253106ea2e121fab1e68d4/ui/xemu.c#L1396-L1412) uses raw format and [ATAPI reads](https://github.com/xemu-project/xemu/blob/fc9980d2962cbec656253106ea2e121fab1e68d4/hw/ide/atapi.c#L92-L111) use unshifted LBA times 2048. This inspector does not scan shifted game partitions, convert images, walk their filesystem or read executables.

The final pre-chord `transition.stock_launch_display.disc_format` snapshot carries those public numeric fields and the existing selected-media identity, including for a squashfs archive's actual resolved inner ISO. The host requires complete, correctly typed and bounded evidence bound to `report.media.identity`; teardown observations cannot replace this launch snapshot. This is structure proof only. Valid metadata and an open disc FD cannot establish guest bootability, selected-title rendering or gameplay, and BIOS/HDD-dashboard pixels alone do not supply that proof.

MCPX and compatible unsigned-capable BIOS are operator inputs at `/userdata/bios/mcpx_1.0.bin` and `/userdata/bios/Complex_4627.bin`. The probe observes read-only file metadata without hashing, copying or exporting firmware bytes. Readable files do not establish BIOS compatibility. After the coordinator inspection/lease establishes the owned native home, the probe exclusively seeds fresh `/userdata/saves/xbox/xbox_hdd.qcow2`. Existing HDD, EEPROM or xemu config is refused rather than adopted. Writable HDD/EEPROM/config/save/cache state remains under identity-checked disposable userdata; production state is never a source.

The sole implemented HDD route is `unchanged-stock-private-disposable-use`. It copies the selected image's `/usr/share/xemu/data/xbox_hdd.qcow2`, observing its actual metadata rather than requiring a hard-coded seed checksum. The [retained first-party research](../docs/completed/specs/wolf-integration/research/standalone-input-fixtures.md#actual-stock-hdd-follow-up-2026-10-30) describes the historical4,521,984-byte,8-GiB virtual seed with a legacy dummy dashboard, the stock recipe, intended origin and affirmative copyright-free/use statement. Complete release-byte correspondence and the embedded dashboard's redistribution terms remain unproved. This private disposable stock-use route makes no new public redistribution claim and adds no operator-HDD CLI, acquisition or public fixture.

Historical43.1 executable metadata reported `0.8.134`, commit `fc9980d2962cbec656253106ea2e121fab1e68d4` and date `Fri May 29 06:08:30 AM UTC 2026`. Its isolated headless operation exited1 because SDL X11 was unavailable; that is identity evidence, not a successful helper or native case. Current native44 independently reports `0.8.136` under the authenticated owned display. Do not replay the failed headless method or substitute package metadata for runtime records.

Before launching the game, the maintained probe independently runs `-version`
with its own temporary config under the authenticated case display. Legacy43.1
requires its X11 cookie; native44 borrows the existing root-receipt-pinned
`Desktop`/owned-listener authentication instead of inventing a cookie.
[Xemu startup](https://github.com/xemu-project/xemu/blob/fc9980d2962cbec656253106ea2e121fab1e68d4/ui/xemu.c#L1307-L1336)
registers settings-save even in informational mode, and the
[QEMU option branch](https://github.com/xemu-project/xemu/blob/fc9980d2962cbec656253106ea2e121fab1e68d4/system/vl.c#L3370-L3372)
exits0 only after SDL initialization. The helper retains its five-second bound,
private draining, strict unique version/commit/date parsing and independent
teardown. Display-free44 prints metadata but fails SDL initialization; that is
not a successful helper. Actual observed native44 metadata is0.8.136.

Native consumption requires the pinned xemu actor to map the inventoried SDL3
library (43.1:`libSDL3.so.0.4.2`;44:`libSDL3.so.0.4.14`) and actually open the
suite pad. Separate SDL2 discovery/profile recognition is not SDL3 consumption.
The bounded SDL3 observer joins the real node/GUID, unambiguous gamepad,
generated `input.bindings.port1` and effective suite mapping. Stock
`XDG_CONFIG_HOME`, `LC_NUMERIC`, firmware/HDD/EEPROM/DVD paths, selected disc FD,
button/axis/hat mapping and unchanged exit context remain required. Native44
also requires production lifecycle discovery of the original actor and the
same final keyboard/LabWC FD route; the diagnostic metadata child is excluded.

Legacy output still requires the exact-PID, active/fullscreen normal,
nonmodal/nontransient X11 SDL render window and real authenticated pixels.
Native44 instead requires the closed `app.xemu.xemu` app ID, exact
metadata-derived title, one active/fullscreen surface and unchanged pinned
actor/compositor. Foreign-toplevel does not expose a PID-window join or
modal/transient ancestry: those limits are recorded, not reported as proven.
The common two-second live barrier, unchanged native Guide+Start, original
actor termination, launcher0 and neutral-input/cleanup gates remain.
Native44 additionally requires surface absence and the independently collected
actual stock `gameStop` callback/default reset, including original actor argv.
No direct final-key input, exit command, signal or synthetic reset supplies
success. Stock exit classifications remain diagnostic.

The native44 fixture writes only `xbox.xemu_bootanim=true` into its disposable
owned `batocera.conf`; the unchanged stock generator must produce
`general.skip_boot_anim=true`. It changes no production setting, renderer,
display backend or timeout. BIOS startup pixels alone cannot qualify the
selected guest. A machine pass remains `visual_acceptance=unreviewed`,
`acceptance_complete=false`, without reusable qualification until independent
review of the retained before-exit PNG describes actual selected guest output:

```sh
uv run batocera-gow-native review \
  --review-case xbox-xemu \
  --review-report ORIGINAL_COORDINATOR_REPORT \
  --stock-manifest EXACT_BUILD_STOCK_MANIFEST \
  --project-root . --reviewer REVIEWER \
  --judgments PRIVATE_JUDGMENTS_JSON
```

The judgment object contains literal `selected_guest: true`, `bios_only: false`
and a nonempty `description` of the observed selected content. Missing,
BIOS-only, changed-artifact, source-overlay, failed native/completion or cleanup
evidence is refused. Review publishes separately, preserves raw history and
replays all native gates plus the independent stock receipt; the supported
`consume_native_review` consumer revalidates every retained byte.

The host regressions cover actual stock-format selection, read-only XDVDFS descriptor/extent validation and invalid selected-media failures, strict identity-bound host format evidence, private reproduction/change refusal, bounded runtime-record parsing, real-filesystem missing/unqualified-seed and foreign-state refusal, the standalone SDL render predicate and the shared coordinator lifecycle. Synthetic nonbootable metadata and fixture process observations do not qualify native SDL3, firmware, boot or exit. The coordinator's source checks include:

```sh
uv run pytest -q \
  tests/integration/local/native/coordination/ \
  tests/integration/local/native/emulators/ \
  tests/integration/local/native/frontend/ \
  tests/integration/local/native/input/ \
  tests/integration/local/native/preparation/ \
  tests/integration/local/native/replay/ \
  tests/integration/local/native/reports/ \
  tests/integration/local/runtime/frontend/ \
  tests/integration/local/runtime/input/inspection/ \
  tests/integration/local/runtime/emulators/media \
  tests/integration/local/test_emulator_media.py
GOW_TEST_LIBX11="$HOST_LIBX11" \
  uv run pytest -q \
  tests/integration/local/runtime/frontend/test_desktop.py
```

After separately authorized packaging and image verification, the coordinator can use the existing SSH/content settings and independently inspected infrastructure arguments:

```sh
uv run batocera-gow-native list xemu/stock
uv run batocera-gow-native run \
  --authorize-native --native-authorized-target "$BATOCERA_GOW_SSH_TARGET" \
  --native-authorized-root "$BATOCERA_GOW_HOST_ROOT" --host-root "$BATOCERA_GOW_HOST_ROOT" xemu/stock \
  --build-manifest output/gow-full-x86/build-manifest.json \
  --render-node /dev/dri/renderD128 \
  --video-caps 'video/x-raw(memory:CUDAMemory)'
```

Supply required `--infrastructure-container` arguments exactly as for the other tiers. Once media is selected, retain and reproduce `output/integration/<run-id>/xbox-xemu-selection.json`; do not reroll a failure. The passing run below exercised the common 40-second startup, two-second live barrier and 15-second exit budgets for its selected inputs only. Before-exit and accessible failure PNGs, sanitized selected logs and private records use the same owner-only transfer/cleanup gates. No post-exit frontend is required. Public case templates remain unqualified/null even when a private selected run qualifies. Guest input, gameplay, menus, other shortcuts, graceful shutdown, save persistence and physical Moonlight forwarding remain untested.

[Historical xemu ticket06](../docs/completed/specs/wolf-integration/tickets/06-xemu-regression.md) records original-selection startup and observed Guide+Start exit. Independent review saw the Xbox startup frame and joined actual SDL3/configgen consumption, selected XDVDFS, read-only firmware, owned stock HDD, the two-second live barrier, native press/release, same thread-group death, launcher zero and both cleanups without forced teardown. This was startup/shortcut evidence, not selected gameplay.

Its private qualification used0600 files within0700 run storage and applied only to that selection. An earlier `ProcessLookupError` at `chord-released` remained failed with no pinned-exit/launcher pass and forced teardown. The later thread-group lifetime repair did not retrospectively prove the old cause. Keep media names/paths private; startup and shortcut exit do not establish graceful shutdown, frontend recovery, physical Moonlight forwarding or the whole baseline.

## Explicit content configuration

`BATOCERA_GOW_ROMS_ROOT` and `BATOCERA_GOW_BIOS_ROOT` are absolute bind sources on the Docker host. They need not exist on the coordinator's local filesystem. Neither variable selects a place to search for unmounted content. Neutral values are in [example.env](../example.env).

If using an ignored operator `.env`, export it deliberately in a POSIX shell:

```sh
set -a
. ./.env
set +a
uv run batocera-gow-media mounts
```

All installed host commands, including media, load dotenv only when explicitly selected and preserve `os.environ`. `batocera-gow-media` invokes `batocera_gow.host.media`; `runtime.emulators.media` remains the shared library. For example, `uv run batocera-gow-media --env-file .env mounts` resolves one snapshot without SSH. Media `--roms-root` and `--bios-root` override exported environment, then selected-file values, then defaults. Put these host options before the subcommand. Deliberate shell sourcing above remains supported. Never put key contents in `.env`, source, reports or examples. `mounts` prints desired binds only; Wolf TOML does not expand environment variables. The shared `ContentRoots` contract constructs these fixed read-only destinations:

- `/home/retro/userdata/roms:ro`
- `/home/retro/userdata/bios:ro`

`ContentRoots.from_environment(mapping).wolf_mounts()` supplies mount construction for the native coordinator and host registration/remote tools. Before native selection, the coordinator parses the complete Docker `Mounts` observation with `EffectiveMount.from_docker(item)` and calls `roots.validate_mounts(observations)`. Missing, duplicate, non-bind, writable, source-mismatched or nested shadowing content mounts are errors. Desired TOML is not effective-mount evidence. Shared configuration adds no mounts or permission to rewrite the deployed app.

Local `catalog`, `select` and `reproduce` do not require SSH settings or connect to a target. Native execution requires `BATOCERA_GOW_SSH_TARGET` without a personal fallback; optional `BATOCERA_GOW_SSH_IDENTITY_FILE` denotes a path, never key contents. Native permissions are not granted by sourcing `.env`.

## Stock catalog and local selection

```sh
uv run batocera-gow-media catalog
uv run batocera-gow-media catalog --system psx
```

Both full stock XML inputs remain maintained host declarations: [Batocera43.1](assets/media/stock-es_systems-v43.1.cfg) and [Batocera44](assets/media/stock-es_systems-v44.cfg). Native preparation, case/backend/format admission and complete advertised reports select the release through `StockContract.catalog_asset`. The local media CLI above uses43.1. Do not replace either full input with a parser sample.

The43.1 XML was recovered read-only from the official `/usr/share/emulationstation/es_systems.cfg` during fixture preparation. Its upstream recipe revision is [155c2d8d304cbb53db52e9479dcf683392821d5c](https://github.com/batocera-linux/batocera.linux/tree/155c2d8d304cbb53db52e9479dcf683392821d5c); the exact44 binary build revision remains unknown. No historical assembly archive is needed to read these inputs; no ROM or firmware was extracted. `load_catalog(path, selection=...)` retains selected-release mapping-total admission. Those totals are coarse diagnostics, not authentication of exact XML bytes, installed executables or working games.

Current declaration views come from the selected catalog rather than duplicated test totals or synchronization with research JSON. Historical rights, source leads and unresolved prerequisites remain preserved separately:

- [Packaged inventory](../docs/completed/epics/repository-maturation/research/artifacts/packaged-system-inventory.json)
- [Candidate catalog](../docs/completed/epics/repository-maturation/research/artifacts/fixture-candidate-catalog.json)
- [Readable research index](../docs/completed/epics/repository-maturation/research/artifacts/fixture-candidate-index.md)
- [Fixture research and licensing boundaries](../docs/completed/epics/repository-maturation/research/emulator-fixtures.md)

`media_catalog.load_catalog().system(system_id)` returns the exact stock directory, extensions, command and backend/core mappings. The `imageviewer`, `library` and `recordings` categories point outside `/userdata/roms`; they remain in the catalog but cannot authorize ROM-library selection. Utilities, ports and data-dependent categories retain their research dispositions rather than invented cartridge fixtures.

Isolated XML tests use `media_catalog.parse_systems(xml_bytes)`, which returns ordered `SystemRecord` values without release provenance or stock admission. Small damaged inputs distinguish malformed XML, duplicate IDs and missing fields; representative records cover emulator/core shapes, both stock launcher forms and non-ROM directories. `inspect_media` tests use small explicit directory/format records. Neither seam admits a sample as selected stock, and private replay still validates through the stock loader.

Run the focused catalog/media checks locally:

```sh
uv run pytest tests/integration/local/runtime/emulators/media/test_catalog.py \
  tests/integration/local/runtime/emulators/media \
  tests/integration/local/qualification/media/test_qualification.py \
  tests/integration/local/runtime/emulators/xenia/test_install.py
uv run pytest tests/integration/local/test_emulator_media.py \
  -k 'selected_release_catalog or reproduction or media_errors or eligible_bytes'
```

The real isolated `EmulatorProbe.select` subprocess consumes both full release inputs and exercises exact private replay, changed-selection refusal and no reroll. Companion-file, read-only metadata and public-redaction regressions remain independent of native game acceptance. The44 Xenia installation test compares the actual stock backend subtree after removing only the intended guarded-command additions, so preserving aggregate counts cannot hide a lost backend choice.

Selection requires an explicit `--roms-view` naming the existing ROM mount as seen in the executing filesystem namespace. It is not inferred from the Docker-host source variable. For example, on a separately authorized local view of that existing mount:

```sh
# Create a fresh owner-only directory outside the media mount for each attempt.
# These neutral paths must be replaced by an authorized existing mount view.
mkdir -m 700 output/integration/local-media-attempt
uv run batocera-gow-media select \
  --system nes --roms-view /mnt/existing-roms \
  --record output/integration/local-media-attempt/selection.json
uv run batocera-gow-media reproduce \
  --roms-view /mnt/existing-roms \
  --record output/integration/local-media-attempt/selection.json
```

The parent `output/integration` must already exist; each attempt directory must be new and owner-only. Do not create an extra test-only content mount to make the example work. Use the temporary synthetic-byte smoke command above when no existing authorized view is available.

`inspect_media(stock_record, roms_view)` searches only that record's actual directory below the supplied root, including its contained subfolders. Missing, empty and unsupported-only system folders return exactly `Skipped: no compatible mounted media`. Incomplete supported descriptor sets are rejected and counted. A missing root, a non-directory system path, inaccessible entry, symlink or discovery failure is an error, not media absence. Discovery and reading reject symlinks in path components and special files. Selection is read-only.

Supported relationships include CUE `FILE` tracks, M3U playlists with nested disc descriptors, GDI tracks, TOC file references, MDF/MDS pairs and CloneCD CCD/IMG with optional SUB. Directory-format entries retain all their contained regular files and must be nonempty. Referenced entries are not independently randomized as loose components. Companions must remain within the selected system directory. Relative parent references that stay inside it are supported; absolute or escaping references, cycles, empty/malformed descriptors and incomplete sets are refused. Descriptor text is UTF-8 with optional BOM and bounded to one MiB. Unsupported legacy descriptor encodings remain ineligible, not silently rewritten.

An extension match or complete companion set is only eligibility. Discovery does not unpack or internally validate compressed archives, interpret directory data as a console filesystem, or establish Xbox XISO layout. The xemu execution path separately checks bounded XDVDFS structure on the actual ISO, including stock's mounted squashfs member. Backend compatibility, firmware and actual stock launch/display still need native qualification. Missing firmware for an eligible entry, invalid selected-image structure and actual launch/exit failures must not be changed into no-media skips.

`select_media(eligibility, choose_index)` chooses exactly once and assigns an opaque UUID reference. Selected member paths, file identities, times and lengths stay in the owner-only selection record, not the shareable reference. Callers inject deterministic choice in tests; the CLI uses `secrets.randbelow`. The selection is not retried after a read, launch or assertion failure. Keep its private record and use `reproduce`, which directly rechecks only that chosen eligible entry and all its members, retaining the original reference only if they match. It never substitutes a fresh random candidate. Independently recorded selections can identify the same files with different references; MrBoom compares their private system/entry/members rather than those independently generated IDs.

This is not an atomic library snapshot. Recheck the private selection before native use, and do not mutate host content during an attempt. A read-only container bind does not prevent an authorized host process from changing its backing files.

Private selection records contain filenames and relative paths and therefore stay private, even though they contain no media bytes. `write_selection` creates an exclusive mode-0600 file under an existing owner-only directory; it refuses overwrites and symlink paths. CLI stdout exposes only status, not selected filenames, paths or digests. Do not copy these records, screenshots, private logs, ROMs or firmware into source, images, distributed bundles or public documentation. Ignored output is not permission to publish. There is no automatic upload, pruning or private-content export.

## Executable cases and qualification

[Case declarations](assets/media/cases.json) are maintained separately from historical research. Each names its stock system/backend/core/variant, route, formats, rights disposition, firmware/data prerequisites, gaps and initial qualification. These reusable media-agnostic declarations retain `qualification: {"status": "unqualified", "identity": null}`. Actual identity-bound qualification belongs in owner-restricted run storage, not the declaration. Standalone records retain the stock catalog's core label, such as `duckstation/duckstation`; it does not mean a libretro core.

The unused `research_catalog` metadata in these frozen image-bound declarations retains its original pre-completion path as historical provenance. The [preserved catalog](../docs/completed/epics/repository-maturation/research/artifacts/fixture-candidate-catalog.json) is the current research location; lifecycle completion does not rewrite qualified build inputs.

The historical [Wolf-integration completion](../docs/completed/specs/wolf-integration/completion.md) records the six eligible variants' complete baseline and expanded replay. Their private selected-run qualifications bind actual media, renderer, firmware, profile and observed-exit assertions; public templates stay unqualified. Mega Drive's permitted absence skip was not exit coverage. RPCS3/Xenia were unrun gaps at that checkpoint. Final selected Wine Canary and the later complete43/44 matrices have separate acceptance above; these historical results do not transfer across images.

| System/backend/core                   | Maintained tier/input                         | Rights and prerequisites                                                                                                     | Recorded scope and limits                                                                                  |
| ------------------------------------- | --------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| NES / libretro / fceumm               | `nes-smoke`, stock formats                    | Authorized private media; ordinary cartridge needs no BIOS                                                                   | Historical output/native-exit pass; no gameplay or graceful-exit claim                                     |
| SNES / libretro / snes9x              | `snes-smoke`, stock formats                   | Authorized private media; special-chip content may need prerequisites; public SDK/assets review remains separate             | Historical output/native-exit pass on its selected image                                                   |
| Mega Drive / libretro / genesisplusgx | `megadrive-smoke`, stock cartridge formats    | Authorized private media; Sega CD prerequisites are not base-cartridge requirements; public build/resource rights unresolved | Historical no-media skip; final release matrices independently passed                                      |
| Atari2600 / libretro / stella         | `atari2600-smoke`, stock formats              | Authorized private media; optional public includes/build rights unresolved                                                   | Historical output/native-exit pass, not universal media qualification                                      |
| PS1 / duckstation / duckstation       | `psx-smoke` and `psx-vulkan-smoke`, same disc | Read-only compatible BIOS; public disc rights uncleared                                                                      | Independent GL/Vulkan startup/native-exit passes; no-bezel fixture only, no gameplay                       |
| Xbox / xemu / xemu                    | `xbox-smoke`, `.iso`/`.squashfs`, not raw XBE | Read-only MCPX/compatible BIOS; unchanged stock HDD only in private disposable userdata; no public fixture                   | Historical boot/exit; final native44 separately reviewed selected guest output, legacy43 remains boot-only |
| PS3 / rpcs3 / rpcs3                   | Expanded declaration, advertised formats      | Operator firmware; mixed toolchain/helper terms unresolved                                                                   | Unqualified build/profile/fixture gaps; guest self-exit is not native exit                                 |
| Xbox360 / xenia / xenia               | Expanded declaration, advertised formats      | Authorized private media; no qualified public visual fixture or invented firmware prerequisite                               | Unqualified; another Xenia backend's result does not apply                                                 |
| Xbox360 / xenia-canary / xenia-canary | `xbox360-smoke`, separate selected Wine route | Authorized private media; no qualified public visual fixture                                                                 | Final selected fresh/cold START-to-profile response and stock exit, not Edge/stable/3D gameplay            |

Maintained executable cases cover only their declared backend/variant, not every stock mapping. Complete advertised reports derive the remaining system/mapping declarations from the selected full catalog. The retained historical research separately records redistribution leads, source leads, restricted prerequisites, unresolved entries and non-ROM dispositions; none is distribution clearance or passing coverage. Do not count one fixture as qualification of all of a system's cores.

`host.qualification.signatures.evaluate_qualification` separates actual use permission, applicable public distribution clearance and already-validated native observations. Private authorized media needs no public game source or redistribution permission. Distributed fixtures require complete source/binary/component/asset clearance. No public fixture is distributed by these assets.

Qualification requires exact case/system/backend/core/variant, catalog, image, source, media, firmware, suite-profile and assertion identities. Already-validated native evidence must show stock launch/output, live pinned identity before native Guide+Start press/release, that same emulator ending, launcher code zero, applicable native-device consumption, stock integrity, retained evidence and successful owned cleanup. Natural-exit log classification and post-exit frontend readiness are not qualification fields. Missing required observations fail; rights or research alone cannot qualify. Changed identities invalidate earlier claims until requalification. The aggregation API consumes validated summaries; it does not acquire or validate processes, PNGs or input causality. The native coordinator owns those observations.

The current `all` selector expands the implemented manifest, including explicit refusal/mode routes and applicable parent-input bodies. It is not a claim that later system/provider recipes exist or that changed source has native acceptance. Missing media is blocked; missing shipped MrBoom content fails. Required visual review is separate. These server-side checks do not establish physical Moonlight/controller forwarding, gameplay, rewind, saves, client-decoded video or heard audio. Changed inputs require fresh exact-image qualification.
