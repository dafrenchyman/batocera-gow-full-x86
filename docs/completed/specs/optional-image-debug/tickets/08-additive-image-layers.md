# 08: Build ordinary images from protected additive layers

**Status:** Done

## Parent

[Repeatable Batocera integration testing and optional diagnostics](../spec.md)

## What to build

Replace repeated whole-root packaging in `host/build.py`, `builder/assemble.py`, inventory and `host/image.py` with actual ordered stock/dependency/compiled/project composition. Consume ticket07's retained exact verified bases and ticket06's authoritative staging/compatibility manifest.

Separate selected stable dependencies/compiled support from changing runtime/assets/integration code. Preserve explicit seed/generated/compiled placement even under mixed /opt paths. Validate actual loaded/saved composition and every added layer, allowing only declared additions and unchanged necessary stock-parent metadata. Preserve normal startup and application identities.

Integration ownership clarification: consume ticket05's installed Canary first-use helper and declared compiled inputs when forming stable support layers; preserve its installed-path contract without restoring external seeding. Ticket11 separately supplies the Windows SDL observer and system controls. This assigns existing packaged-scenario obligations, not new helper behavior.

Retain durable per-image selection/provenance/preservation/base/dependency records, truthful artifact availability and one-current-final/last-good promotion. Bases are reusable build inputs, not permission for unlimited archives or image pruning. Reuse actual dependency inputs, not a project fingerprint/cache service. See [assembly constraints](../research/implementation-boundaries.md#metadata-preserving-layers-not-a-cosmetic-dockerfile-rewrite).

Complete. Both corrected ordinary images have exact composition and packaged
smoke evidence. Local controls verify protected-layer admission, last-good
preservation and interrupted promotion reconciliation. No new build, transfer
or remote operation was needed.

Ticket 07 supplied the verified 43.1 and v44 bases. Ticket 06 supplied
the shared runtime-input manifest and verified its compiled-input
compatibility locally. Both corrected ordinary builds retained their
manifest and layer admission. The outstanding SSH settlement does not
withhold that packaging input. Reuse the corrected builds from tickets
13 and 14 for exact composition proof; no new stock extraction is needed.

Follow the [execution and evidence lifecycle](../../../../../.agents/_skills/_shared/lifecycle.md) and parent verification contract. Ticket creation authorizes no implementation or effects. Include focused behavioral proof and relevant documentation; coordinate shared edits and final integration checks rather than running against another worker's unfinished changes.

## Acceptance criteria

Contracts: [additive layers](../spec.md#reusable-stock-bases-and-additive-image-layers) and [shared packaging/staging inputs](../spec.md#development-snapshot-and-compatibility-contract). Required inputs are the verified base/configuration/layer records from07 and the authoritative staging manifest from06. An available manifest is not a claim that SSH settlement passed.

- [x] Ordinary 43.1 and 44 builds install the intended runtime and dispatcher with normal ENTRYPOINT on their verified bases. The recorded installed checks do not qualify gameplay or visuals.
- [x] Actual project-only rebuilds reuse exact unchanged stock, dependency and compiled-support layers without re-extraction, full stock comparison or stock re-export.
- [x] Dependency-input change selects rebuilt affected dependency outputs rather than reusing proof from a different dependency selection.
- [x] Compiled support remains separate from mutable source, tied to its declared inputs, including ticket05's Canary helper and ticket11's Windows SDL observer.
- [x] Actual added-layer admission rejects stock overwrite, deletion, masking and whiteouts, preserving unchanged metadata for permitted stock parent directories.
- [x] Unsafe paths, symlinks and hard links cannot cross or escape admitted layer ownership.
- [x] Actual loaded/saved configuration and ordered layers match admitted records and meet physical layer bounds. Verified unpushed local bases remain valid inputs.
- [x] Failed replacement or reporting preserves the durably promoted last-good image and its records.
- [x] Canonical rollover and interrupted promotion/retirement preserve per-selection availability, recovery and evidence truthfully without retaining unlimited bulky payloads.
- [x] Focused real archive/image controls and both-release derived smoke prove composition/reuse; current build/staging docs describe the cutover without an unmeasured speedup claim.

## Blocked by

- [06: Stage coherent local and remote development snapshots](06-development-snapshots.md)
- [07: Produce reusable verified stock bases for both selections](07-verified-stock-bases.md)

## Progress

### 2026-12-06 06:10 UTC

Both base inputs now exist at `output/gow-full-x86/stock-bases/{batocera-v43.1-generic,batocera-v44-v3}/base-selection.json`. Their format2 saved proofs bind112,729/121,713 complete stock/boot paths, SHARE and exact ordered layers to the actual selected images; retained `verification/image-config.json` and all physical layer files were independently consumed. Each physical archive is within the recorded9,000,000,000-byte bound. Normal stock-base CLI reuse passed without selection/proof/attempt/layer identity changes, after consumed extraction references were retired. Detailed role/capacity and protected-state evidence is `output/stock-base-live/both-bases-handoff-private.json`; no coordinator stock re-walk, hash or export was repeated.

Resume after ticket05's verified interface handoff enables ticket06 to supply its real shared staging/compatibility contract. Existing ordinary images may support selected development cases only after that compatibility is established; their current-code packaged acceptance is not inferred. Ticket07 source/Docker ownership has returned to the coordinator; ticket05 currently owns its needed compiler/artifact work, so request the next resource handoff rather than allocating concurrently.

### 2026-12-06 10:02 UTC

Implemented the ordinary additive cutover in the existing build, image,
assembler, inventory and output-retention owners. Builds now consume the exact
format2 base selection, saved configuration and bounded retained physical layers.
They package dependencies, stable compiled support and changing project code
separately, preserving base SHARE and exact necessary stock-parent headers.
Current source still needs actual ordinary-image acceptance on both selections.

Admission inspects every added TAR, including protected paths, nanosecond times,
ownership/modes, ACL/xattrs, whiteouts, duplicate writes, masking and cross-layer
symlink/hardlink traversal. Loaded daemon configuration and ordered RootFS must
match the composed intrinsic identity. The derived-save reader additionally
checks actual saved config/order/physical envelopes and hashes only added layer
bodies, not reusable base payloads. Ordinary builds do not save or re-export
stock merely to verify project changes.

Nix output/requisite identities select reusable dependencies. Direct bounded
compiler/source/legal-input and toolchain comparison selects compiled support.
Existing validated Canary PE and native receiver exports are explicit packaging
inputs, not guest-side executable mounts. The shared manifest still discovers
fresh runtime modules/assets. Per-image base, dependency, composition and
preservation records remain durable; current-project artifact promotion and
retention protect selected reusable dependencies and last-good availability.
README, layout and current packaging/tooling documentation describe this source
cutover without a performance or new-image qualification claim.

The seven-file bounded archive/consumer/lifecycle batch passed274 cases and
failed seven fixtures. Two additive fixtures used root-owned input headers
under an unprivileged host; two CLI fixtures omitted the new explicit compiler
arguments; three failure fixtures incorrectly denied inspection of the previous
image as well as the candidate. These fixture faults were corrected without
weakening production ownership or preservation checks. All seven affected cases
then passed in9.18seconds. After initializing the new package CLI namespace
fields and adding its required-path guard, both package fixtures passed
in0.28seconds. This is focused local proof, not a final integrated gate.

No Docker build/load, stock extraction/export/hash, registry or SSH effect ran
for08. Ticket06 still owns the actual-resource window. The coordinator accepted
the proposed phase plan only conditionally on fresh actual consumer observation,
grouped coexistence and unchanged floors/reserves. The plan preserves current
and last-good images, both bases, the existing ordinary TAR through promotion,
and the working compiler. It counts actual dependency nodes before export and
admits package/import/store/tmp growth rather than equating wire bytes with
daemon allocation. Next, obtain06's handback and fresh admission, then run both
ordinary smokes and a changed project-only reuse build. Native/global/static
acceptance remains open; no original acceptance checkbox is newly claimed.

### 2026-12-06 10:23 UTC

Ticket06 explicitly returned the actual-resource window after settling its
containers and staging. Required guest-source freezes have since arrived from
05,06,09,13 and14;15's final corrected helper is host-only.13's separately
authorized bounded remote read-only prerequisite check has also settled and
returned its overlap window.

Fresh maintained local observation found one shared ext4 consumer, quota not
enabled, about135.02GB available to the actual writers and57.60million usable
inodes. Both provisional four-GiB-addition preflights passed with unchanged
five-payload floors and reserves. These were initial observations, not final
producer/import acceptance. Ordinary builds separately count actual dependency
nodes before export and re-admit each consuming phase.

The first normal43 command failed after47.82seconds, before image load.
Networkless additive packaging succeeded, then the host tried to reopen the
builder's root-owned manifest inode for writing. It now uses the existing
durable atomic replacement operation through the host-owned output directory.
Six bounded permission/package cases passed in1.22seconds, including a genuinely
readonly producer record. No permissions or stock checks were relaxed.

The second normal43 command failed after34.43seconds, also before image load.
Its host manifest replacement succeeded, but added-layer admission raised a
ValueError. The old build reporter retained only its class and retired the failed
TARs, so that attempt's original refusal message is unavailable. It is not
invented here. The reporter now retains bounded private original messages and
errno, subprocess status without raw argv, and explicit dependency/toolchain/
staging/layer-admission phases before cleanup. Four real archive/lifecycle
regressions passed in6.74seconds, including original protected-path refusal facts.
A new maintained ordinary attempt is acquiring the exact refusal, without
repeating stock extraction, comparison, export or hashing.

Canonical selection still identifies the prior6587 image and the settlement
report observes its original ordinary TAR as available. Retention is deferred,
not falsely reported complete. No new application image or native acceptance
exists yet. The maintained builder fixture is also migrated to actual ordered
composition instead of manufacturing a merged single-layer test output; it has
not been run against Docker in this tranche.

The coordinator separately authorized one temporary non-operative launcher
comment for actual project-only reuse proof after the first43 smoke. Its original
bytes must stay under a private temporary root, and source restoration must be
followed by a normal final-baseline build. The comment variant cannot stand in
for final selected-source/native acceptance.

### 2026-12-06 11:02 UTC

The third ordinary43 attempt retained its exact original admission refusal:
`/tmp/g08-ordinary43-cause.XBfwcd` failed after32.63seconds on a legitimate
literal backslash in a Nix systemd unit filename. POSIX archive names now treat
only slash as a separator; absolute names, traversal, whiteouts, masking and
protected-path/link refusals remain enforced. Real GNU tar fixtures also prove
that omitting a necessary protected parent header changes its metadata; admission
now requires those unchanged parent records.61 bounded archive/package/lifecycle
checks passed in4.15seconds (`/tmp/g08-posix-parents.vO4djX`).

The next maintained normal43 build succeeded in102.56seconds:
`/tmp/g08-ordinary43-posix.yusacJ`. It selected image
`sha256:38fabf58a15ca4a9fc25faf677488b1dcdf8072c2231a6a0c9d26f68f091def7`,
build `88fd02cd1a42419aa0014ab5bc0de1ab`, with durable evidence in
`output/gow-full-x86/attempt-07f6529cc5204a1ab3f972cf43e4b4d9`.
Its actual configuration and ordered six DiffIDs bind the three retained stock
layers, dependency, compiled support and fresh project layers. Admission observed
21893 added paths and reused the verified112729-path stock proof; no stock
re-export, extraction, comparison or body hashing was repeated. Retention
reported deferred cleanup truthfully and preserved prior recovery artifacts.

`/tmp/g08-smoke43.M9tniH/smoke.json` records the actual immutable-image
installed-only smoke: normal image configuration/RootFS inspection, stock
Python3.12.8, installed dispatcher manifest (96 definitions, four System leaves),
runtime CLI help, and bounded installed Windows helper/source/legal admission.
The owned stopped inspection container was removed. This is not normal
initialization, a native session, a System scenario pass or ticket acceptance.

Before any second capture, the immutable baseline was recorded at
`/tmp/g08-reuse-baseline.d5iCvv/baseline.json`: selected stock/dependency/compiled
archive identities and exact producer records, plus original captured launcher
bytes. No launcher comment was applied. A necessary coherent10/12/09/13 guest
delta will provide the project-only reuse experiment; the next normal image must
retain exact stock/dependency/compiled identities while changing the project
layer and actual loaded guest bytes.

The subsequently leased09 local installed checks all stopped at the original
`Invalid installed bridge assignment` setup error; no System leaf passed.09
removed all four owned case containers and returned its settled window. The
coordinator then leased the exclusive local/remote window to06 for corrected
staged System iteration on a compatible existing image before another ordinary
build.08 is holding Docker/SSH allocations and guest captures until explicit
resource/source handbacks.10 and12 sources are frozen;09 shared registry/parser
and13 integration hooks still gate the next coherent capture.

The CLI now accurately says that an ordinary build reused the verified
stock-base preservation proof instead of implying another full inventory walk.
Both affected focused CLI cases passed in0.16seconds
(`/tmp/g08-cli-proof-wording.RrvXwi`); no build was repeated merely for wording.
Actual ordinary44, both final coherent-source images, project-only reuse,
normal/native acceptance and coordinator integration gates remain pending.

A bounded external-command producer fixture now exercises real tiny output
directories and TARs through the maintained `Build.bridge()` path: project-byte
and irrelevant producer-expression formatting changes reuse the selected
dependency archive untouched; selecting another producer output path exports
its actual new payload. The focused case passed in0.53seconds with an isolated
pytest base directory (`/tmp/g08-producer-fixture-fixed.ZpHwIh`).
This is command-protocol fixture coverage, not an actual Nix build or an image
reuse claim. Its first run also encountered unrelated shared pytest temporary
directory cleanup failure; that private failure is retained at
`/tmp/g08-producer-fixture.J8nA0D`. Subsequent bounded checks should always use
an owned isolated pytest base directory.

09 subsequently released its corrected-source freeze after69 focused checks
passed (`/tmp/g09-final.IhcdyH`); these are09's observations, not08 System leaf
passes.09 shared guest ownership returned to the coordinator.13 then released
its coherent guest freeze at11:10UTC after consuming10/12 freezes and integrating
their hooks (`/tmp/g13m.SGruQr`, `/tmp/g13n.BpL1oA`). These source releases do
not grant08 effects:06's staged iteration and explicit settled resource handback
still precede the remaining ordinary builds.

### 2026-12-06 11:28 UTC

The replacement owner recovered the actual ordinary43 build, installed-only
smoke and retained reuse baseline without Docker/SSH effects or another stock
export, extraction, comparison or hash. The selected dependency and compiled
TARs retain their baseline inode, byte length and modification time. Direct
bounded comparison found all seven declared compiler/source/legal inputs
unchanged. Necessary runtime module changes are already present, so no temporary
launcher comment is needed for the remaining actual project-only experiment.

Delivery ownership received the schema2 boundary: the ordinary artifact is only
the project layer, while complete-image delivery uses the maintained Docker-save
stream and verifies full configuration plus ordered layer identity. Treating
the project TAR as a complete image would be incorrect.

The resource window has not returned.06's earlier failed namespace has
independent settled cleanup; corrected local and configured-SSH staging proof
still owns the lease.09's additional guest corrections and the shared fast-child
identity migration into12 require renewed coherent source freezes before capture.
No new build, container, installed acceptance or test pass is claimed here.

### 2026-12-06 12:34 UTC

Actual source-only43 reuse and ordinary44 packaging succeeded through the
maintained build command. Neither build extracted, re-exported, rehashed or
compared stock bodies. No temporary comment or private source variant was used.

| Selection    | Actual image                                                              | Build ID                           |
| ------------ | ------------------------------------------------------------------------- | ---------------------------------- |
| 43.1/generic | `sha256:b452fc9685e6a33902813b9f75cd1a76a97dbc6e7f403f64038ed90758d39335` | `2898cd717c83487e89067f52edb30d55` |
| 44/v3        | `sha256:2e37bf36010ec7c2ac187aab50bd55a8d3c9fa6ec39354336f4fb06c6950c5e4` | `b072bd10317f427c849ade433e50a187` |

The43 command completed in83 seconds. Its first five archive paths and DiffIDs
exactly match the retained baseline: three stock layers, dependency and compiled
support. All seven captured stock/proof/support file identities, including inode,
size and nanosecond timestamps, remain unchanged. All seven declared compiled
source/build/legal inputs remain byte-equal. The changed project DiffID is
`sha256:326eb33ae9391893b1d1abe9b68a10a430fef53258d2c5793e96cc982ec1702a`.
Admission reused112729 stock paths and admitted21897 additions. Raw command,
exit, duration and reuse observations are in `/tmp/g08-reuse43.3GasDQ/`.

The first44 invocation failed before load because this worker supplied the
parent runtime directory rather than its `parent-input` export. Original
stdout/stderr and traceback remain at `/tmp/g08-ordinary44-final.TEWZFc/`.
No source fix was needed. The corrected command completed in76 seconds using
the unchanged existing PE export and separate native ELF export. It reused
121713 stock paths and built three additive layers. Exact commands and raw
results are in `/tmp/g08-ordinary44-corrected.cjLijA/`. The successful command was:

```sh
PYTHONPATH=src .venv/bin/python -m batocera_gow.host.build \
  --working-tree --profile batocera-v44-v3 \
  --builder-image sha256:4171acecca20a587c5ac0f5178a59e019c24b0ea648c7a3baca073626faa30fc \
  --windows-support /tmp/g05p.g4Rvkm/export \
  --parent-support /tmp/g05n.0rysul/runtime/parent-input
```

Fresh maintained preflight, packaging and load admission observed grouped
state/daemon/import/temp consumers, effective host/root writers, ext4 allocation
geometry, available inodes and disabled quotas. Load observations were
149464608768 available bytes for43 and at least149177409536 for44 on the shared
filesystem. Five-payload floors and4GiB reserves were not reduced.

Both immutable images passed bounded networkless, read-only installed
interpreter, dispatcher/help and PE/source/legal smokes.43 used Python3.12.8;
44 used Python3.14.5. Records are `/tmp/g08-installed-go6f_uek/smoke.json` and
`/tmp/g08-installed-s3opb4ck/smoke.json`. The smoke reader's first43 attempt
failed before running a container because it assumed a fixed verification
directory; its corrected reader follows the preservation-report path.
Actual Docker Config fields and six ordered RootFS layers agree with retained
configuration bytes. Independent stopped-container reads found all71 installed
Python source files byte-equal to current source on each image, including
`system_exec_probe.py`. Owned inspection containers were removed. This is not
normal startup, System-case or native acceptance.

Per-image indexes retain both selections. Exact configuration paths are
`output/gow-full-x86/attempt-2e23606858684bb6b39bb4dc2ad9ef58/verification-b1ks9x_d/image-config.json`
and
`output/gow-full-x86/attempt-5eb3d215c1414f44a6ebf68d3a6e4ec7/verification-fvrqphr3/image-config.json`.
The full handoff with ordered archive paths, current availability, source
observations and storage reports is `/tmp/g08-final-handoff.json`. The schema2
ordinary artifact is only a project TAR, not a complete-image delivery archive.

Retention remains deferred with current output available and
`one_current_output=false`. Unknown-ownership legacy extraction payloads remain
protected. No image, stock, recovery or unrelated resource was retired manually.
Resident44 `f58012b517efb2a5e7e4a4d271689d2d7b7a49d3d448450884c9c911fac35410`
is still present. Docker/SSH/build ownership returned to the coordinator;
04/06 received the handoff. No08 jobs, containers or remote resources remain.
The coordinator still owes installed/native acceptance, retention reconciliation
and final shared review/static/all-files gates before closing08.

The subsequent AppContextParity handback freezes a newer09 trusted active-home
and direct-exec context correction together with11 SDL dispatcher hooks.
Its169 behavioral/caller checks are reported at
`/tmp/g09-context-final.5YuyBP`; they are not08 installed evidence. Both images
above predate that correction. Their source-byte comparisons describe their
capture-time source only, not the newer freeze. The43 unchanged-layer reuse
observation remains valid, but both final-source selections now need repackaging
after11's full compiled-support handback and a fresh coordinator resource lease.
No new effects or jobs were started.

### 2026-12-06 18:53 UTC

The fresh worker recovered11's complete compiler handoff and09's source freeze.
The coordinator explicitly grants exclusive local Docker/build ownership for
both ordinary selections and bounded installed-image smoke.17 confirms the
NativeArtifacts/ReferenceScanner checkpoint is coherent before Build imports;
its remaining report privacy correction is entirely host-side.

Both earlier ordinary images predate09/11 and cannot qualify this capture.
The previous real project-only reuse proof remains valid. The new full SDL
support must change compiled and project layers while reusing exact stock and
dependency archives. Next, admit current actual storage/memory/inode/quota
coexistence and invoke the maintained CLI with the complete support export.

### 2026-12-06 19:01 UTC

Both final-source ordinary builds succeeded through the maintained CLI using
`--windows-support /tmp/g11-sdl.sGpw2Y/export` and the existing provisioned
builder.44 also consumed the existing admitted native-parent export.
No external PE seed, cross-compiler rebuild or custom image variant was used.

| Selection    | Actual image                                                              | Build ID                           | Command result     |
| ------------ | ------------------------------------------------------------------------- | ---------------------------------- | ------------------ |
| 43.1/generic | `sha256:5cbd57004076e3ddf2ed4991df983f2f350b92ae40ef3682a24a249f8ab6d348` | `c82eb783a3104ebcba717dd0fe30cdbb` | exit0,90.18seconds |
| 44/v3        | `sha256:5c5c0020cfa0f176ac268e39229402d988e9abfb21a6de65ca21a27e2bd96651` | `4e23b3fd5a4f4f0d9dca6299fe99e411` | exit0,71.76seconds |

The first four archive paths, DiffIDs, inodes, sizes and nanosecond timestamps
match each selection's earlier ordinary image exactly. Base proof identities
also remain unchanged. Compiled and project DiffIDs changed on both selections,
as required for the full SDL support and newer runtime source. This complements
the earlier actual project-only first-five-layer reuse proof; neither build
repeated stock extraction, whole-stock comparison, re-export or body hashing.
Admission reused112729/121713 stock paths and admitted21902/5631 additions.

Fresh grouped admission observed actual project, daemon, image-store and daemon
temporary consumers, plus the source export and private temporary filesystem.
All shared one ext4 filesystem with disabled quotas and actual host/root writer
identities. Initial available space was148673974272bytes and57462518inodes;
memory admission observed20142391296bytes. Conservative coexistence included a
32GiB complete-archive allowance and unchanged five-payload floors/reserves.
The normal producers re-admitted every consuming phase. At actual load,
available bytes were148619702272 for43 and148533993472 for44; neither required
manual cleanup or reduced floors.

Both images passed networkless read-only installed dispatcher/manifest, runtime
help and stock-interpreter smokes. Actual Config fields and six ordered RootFS
layers agree with retained configuration. Independent stopped-container reads
found all88 installed Python files byte-equal to current source on each image,
including every runtime module, System dispatcher, direct-exec observer and
root launcher. All eleven installed Windows-support members exactly match the
admitted export, including both PEs, pinned SDL2.32.2 source archive, full source,
build information and notices. Observer size is3265148bytes; first-use size
is119296bytes. Static SDL requires no SDL2.dll.

The first inspection failed before allocating a container because its local
reader compared omitted OCI Config keys with Docker's extra inert defaults.
The corrected reader compares every encoded field and admits only those exact
observed daemon defaults. Its raw original failure remains retained; no
application or producer fix was needed. A later handoff collector was corrected
to use canonical44 metadata until rollover creates its immutable index; neither
smoke nor build was repeated for that reporting-path correction.

Exact commands, raw stdout/stderr, both configurations, ordered layer/archive
paths, runtime input inventories, source/legal observations, preservation and
phase admission paths are retained in
`/tmp/g08-fullsupport.yUSms8/handoff.json`.43's project TAR was intentionally
retired at44 promotion; its resident exact image and retained index remain
available.44's current project TAR and both selections' five reusable archives
are available. No complete save archive was generated. Schema2's project TAR
must not be treated as a complete image; use maintained exact-image delivery.

Retention remains honestly deferred with current available and
`one_current_output=false`. Independent final observation found both bases,
prior ordinary images, unchanged44 f580, provisioned builder, working SDL
compiler and both new images resident. The running/stopped container identity
set is unchanged and all owned inspection containers are absent. No08 job,
container, remote resource or shared-resource lease remains.

These are bounded installed composition/source smokes, not normal startup,
Wine execution, a System-case pass, native/game or physical-client acceptance.
Main next runs the shared installed System gates and both packaged Windows
virtual/empty controls, including the newly compiled first-use execution.
Native and shared review/static/all-files gates remain open;17 separately owns
retention reconciliation.

### 2026-12-06 19:21 UTC

Addition admission now retains versioned compact statistics during its existing
header pass. Each layer includes protected-parent headers, implied directories,
non-extension header/object charges, UTF-8 name bytes/positions, maximum path
length/depth and actual archive bytes. Late explicit directory headers still
charge objects after their names were implied. Names outside the 4096-byte,
128-component grammar refuse. Header-only seeking retains the physical
payload/padding bound, including a real truncated-payload refusal.

Ordinary preservation persists `result.archive_metadata`, bound to the actual
loaded image, build ID and exact ordered addition DiffIDs. Derived-save
verification binds its actual image and ordered additions without inventing a
build ID. Existing ordinary records remain unchanged. No stock body was scanned,
hashed, extracted or exported.

The focused real-TAR tests and two maintained synthetic Build callers passed
63 cases in 4.42 seconds. Strict mypy passed the four changed source/test files.
The metadata-rich two-layer regression exercises PAX xattr/time headers,
multibyte names, repeated protected parents, implied directories and both link
types through the actual producer, saved-image verifier, maintained projection
and streaming parser. Reordered addition identities and corrupt object facts
refuse. The normal Build caller checks durable image/build/layer binding.

The initial invocation failed three cases because its first PAX TAR expectation
was too small and relative `PYTHONPATH` redirected two synthetic children into
their miniature placeholder package. Corrected fixture size and an absolute
test import path resolved those faults without weakening admission. Narrow
typing also exposed existing fixture Mapping mutations and a reused Path/dict
variable. Their test data is unchanged. A subsequent file-descriptor annotation
error was resolved by retaining the explicitly opened source handle before the
final passing check.

This is source/fixture proof, not transfer or installed acceptance. Ticket04
still owns automatic native-preflight integration. Ticket06's corrected local
whole case passed, but its SSH path needs ticket17's request-framing correction
and fresh proof. Next, Main obtains those handbacks and a fresh resource lease,
then runs both final project-only rebakes and installed/native acceptance.
Preserve both bases, stable dependency/compiled support, current selections,
the existing f580 image and required recovery bytes. No actual build, Docker,
SSH, registry or service effect ran in this tranche.

### 2026-12-06 19:29 UTC

Coordinator pre-packaging formatting found16 unformatted runtime files from the
shared cutover. Ran `.venv/bin/ruff format src/batocera_gow/runtime
build-assets/runtime`;16 files changed and71 were unchanged. The subsequent
`.venv/bin/ruff format --check src/batocera_gow/runtime build-assets/runtime`
passed all87 files. This formatting-only shared verification step changes no
accepted behavior; final ordinary packaging must capture the formatted source
and09's fresh-phase snapshot correction.

The corrected unchanged-image local development case passed. Its configured
SSH case also passed behavior and typed evidence, but the outer run failed
source retirement on an unrelated missing Docker bind.17 owns the reused
exact-snapshot reference-inspection correction;06 retains original resources
and failure evidence pending independent maintained cleanup. No final image
transfer or beta activation is authorized by these partial results.

### 2026-12-06 19:46 UTC

Both ordinary project-only rebakes passed through the maintained build CLI with
the existing provisioned builder and full static-SDL support export.43 completed
in77.04seconds;44 completed in68.76seconds. They capture the formatted runtime
and immutable fresh-phase correction, without another compiler build.

| Selection    | Actual image                                                              | Build ID                           |
| ------------ | ------------------------------------------------------------------------- | ---------------------------------- |
| 43.1/generic | `sha256:4a9597e0ac1509411b557d2a99f02cfb8c69be555127f50722d36062d3436603` | `28d3354f43264f718b3718d7f0355aa2` |
| 44/v3        | `sha256:342d841b13cd9f9dab626eac99965c09d39215b94d21c35ce4b137a872551c07` | `fb0dd7a17cd84dc1a3a1d4794888ebb1` |

Each selection retains its previous full-support image's exact first five
archive paths and ordered DiffIDs. Their device/inode, size, ownership/mode and
nanosecond modification/change times, plus base-proof identity, remain unchanged.
Only project DiffIDs changed. No stock extraction, full comparison, body hashing
or export was repeated. Original07 base provenance remains unchanged.

Both new preservation records contain valid compact per-addition metadata bound
to the actual image, build and ordered additions. The maintained
`admit_producer_metadata` consumer passed against each actual inspected RootFS
and retained compact stock inventory without opening TAR headers after build.
Its raw archive upper bounds are18214712832bytes for43 and17506468352bytes
for44. Both fit the independently preselected19327352832-byte envelope; no
stream or deadline was enlarged and no complete save archive was generated.

Fresh pre-effect grouped admission observed148334837760available bytes on the
actual shared ext4 filesystem and19608735744available memory bytes. It inspected
state, daemon, image-store, daemon-temp, private-temp and support-export roles,
writer identities, inode allowance and disabled quotas. Conservative coexistence,
five-payload floors and reserves were retained. Both producers separately
re-admitted their consuming phases.

Both images passed bounded networkless read-only installed configuration,
six-layer, dispatcher-manifest, runtime-help and stock-interpreter inspection.
All88 installed Python files equal current source on each selection; all eleven
compiled-support/source/build/legal members equal the full export, including
the3265148-byte static-SDL observer and119296-byte first-use PE. No external
executable or source mount was used. Normal ENTRYPOINT configuration is preserved,
but these explicitly overridden inspection entrypoints do not prove normal
initialization, Wine/first-use execution, a System case, native/game or client
behavior.

Durable per-attempt records and the retained43 index/canonical44 selection
identify both images.43's superseded project TAR is retired; both exact images,
all reusable archives and44's current project TAR are available. Retention
remains deferred, current available, with `one_current_output=false`.
Independent final observation found the protected images resident, unchanged
running/stopped container identities and no owned inspection container or job.
The local Docker/build lease has returned to the coordinator. No SSH, registry,
service, beta, media or manual image-retirement effect ran.

Next,04/Main perform separately authorized automatic preparation/transfer and
installed System, Windows virtual/empty, first-use and normal/native acceptance.
Shared review/static/all-files gates and17's retention reconciliation remain
open; this tranche does not close08.

### 2026-12-06 20:20 UTC

Both ordinary images now capture the final frozen guest static cleanup through
the maintained normal producer CLI.43 completed with exit0 in77.55seconds;
44 completed with exit0 in74.13seconds. No application source was edited.

| Selection    | Actual image                                                              | Build ID                           |
| ------------ | ------------------------------------------------------------------------- | ---------------------------------- |
| 43.1/generic | `sha256:2ca11921c5b1f00df1063b5c90a44ac3b85797418aba27518e1bf3ab593cc973` | `937fbb53146f4c3eb33d8b59f7d3e21b` |
| 44/v3        | `sha256:7dd2df7611b4b1a839f1f27ae406b6044bc834b76cea2ad46d18c68597487d20` | `48b4e7ef512f4fdc8bea90117e6b2fd5` |

Both builds reuse the preceding full-SDL images' exact first five archive paths
and ordered DiffIDs. Their physical identities, ownership/modes and nanosecond
timestamps, together with the original base-proof identities, remain unchanged.
No stock body extraction, comparison, hashing or export was repeated.
The existing provisioned builder and full static-SDL export were reused.

Fresh grouped admission observed148115075072available bytes and57438128usable
inodes on the actual shared ext4 consumers, with quotas disabled and effective
host/root writers recorded. Existing conservative coexistence, five-payload
floors, memory admission and reserves were retained. Producers re-admitted
their consuming phases.

Actual configuration and six ordered layers match durable preservation records.
The maintained metadata-only projection binds each actual image/build and ordered
addition identity. Its upper bounds are18214718976bytes for43 and17506474496bytes
for44, both below the selected19327352832-byte limit. No post-build TAR-header
scan or complete-image save archive was needed.

Bounded networkless read-only installed smokes pass on stockPython3.12.8 and
3.14.5. All88 installed Python files match both captured and current source;
all eleven support members match the full export, including the3265148-byte
static-SDL observer and119296-byte first-use PE. Dispatcher manifest/help pass
without source or executable mounts. The first43 smoke used the host-only
`list all` syntax against the installed dispatcher and failed at argument
admission. Its container was removed, the original cause retained, and the
corrected `manifest` invocation passed without source changes or rebuilding.

Both exact images, previous protected images, bases, f580 and the provisioned
builder remain resident. Independent running/stopped container identity sets
are unchanged and all owned inspection containers are removed.43's superseded
project TAR is retired;44's current project TAR and reusable archives remain
available. Retention stays deferred, not complete. Local Docker/build ownership
returns to the coordinator; no SSH resources were created.

These inspections do not prove normal initialization, any System case, Wine,
first-use execution, native/game behavior or physical-client acceptance.
Next, the coordinator runs separately authorized preparation and packaged
System/native gates, with retention reconciliation and final shared checks
still open. This tranche does not close08.

### 2026-12-06 21:26 UTC

The behavior-preserving producer static tranche is complete in `host/build.py`,
`builder/inventory.py` and `host/image.py`. Addition admission now separates
header validation, bounded payload seeking and protected-parent/path
preservation without another archive walk. Dependency inode discovery and
addition packaging have private owners. Loaded identity and its actual daemon
inspection travel together into preservation reporting. Public build, image,
inventory and output-retention interfaces remain unchanged.

Error text, admission conditions, archive/configuration bytes, ordered DiffIDs,
compact addition-name/object budgets, image/build binding, deadlines, authority
and storage limits are preserved. Format2 stock/boot/SHARE proof reuse remains
unchanged. No stock body scan, comparison, extraction, export or custom source
hash was added. Existing audited annotations remain; the image inspection call
has one specific S603 annotation for configured Docker argv and its exact loaded
image argument.

The approved caller migration in `tests/integration/builder/assembly_fixtures.py`
reads three original functions from their defining public modules instead of
relying on implicit assembly exports. Removed an unused import, wrapped imports
and data, and split two type assertions without changing their conditions.
The first expanded mypy check exposed those three implicit-export references;
the first expanded caller Ruff/format check exposed five fixture findings.
All are resolved.

After the last source/caller edit, configured Ruff ALL and format checking pass
all four edited Python files. Strict mypy with `--follow-imports=silent` passes
the three owned sources and six actual caller fixtures/tests, nine files total.
Raw commands/results are retained under `/tmp/g08-layered-static.UTlReN/`,
including `ruff-closure.txt`, `format-check-closure.txt`, `mypy-closure.txt` and
`status-closure.txt`. This is bounded static evidence, not whole-project typing.

All 87 frozen guest files are untouched. No behavioral tests, builds, image
repackaging, Docker, SSH, registry, Git or service effects ran. Existing immutable
image proofs retain their historical captured-source meaning. Source ownership
returns to the coordinator for the future coherent-source freeze, normal
project-layer packaging and installed/native acceptance. Ticket08 remains
In progress; shared review, retention and final acceptance gates remain open.

### 2026-12-06 22:35 UTC

Both final ordinary project-only builds and bounded installed smokes passed.
43.1 is `sha256:97a20243af3cf78d72d546d0d013066d4047003d1e9da77cafee2f90daf464b0`,
build `2fc2c21074dc4ebea825dd5b200acb68`;44 is
`sha256:2127ca3606b6044a408aa5c7ceae06d9c2381e6f2c24fbd583a7d5f990f94b17`,
build `e9e68963160c4826b71bfc2ba89ca777`.
The private compact handoff `/tmp/g08-ordinary-final.ds2r5c2w/handoff.json`
links exact commands, stdout/stderr, immutable build/stock/runtime records,
physical metadata snapshots, actual per-selection promoted roles and raw
retention receipts. The previous44 canonical record was preserved across the
43.1 promotion; both new selection records bind their actual successful builds.

Fresh grouped local capacity admission passed before packaging. Exact first-five
archive paths, DiffIDs, inode identities and nanosecond metadata remained
unchanged. Metadata-only producer archive upper bounds are18,214,720,000 bytes
for43.1 and17,506,475,520 bytes for44, both within the unchanged
19,327,352,832-byte transfer envelope. No complete save archive or postbuild
TAR-header scan ran. Maintained output retention remained deferred and protected
unknown legacy payloads. The normal43 producer reported nixpkgs unpack into its
Git cache; no separate download, dependency build or compiler command was invoked.

Each networkless, read-only inspection container passed actual stock Python,
installed dispatcher manifest/help and exact byte comparisons of only88 owned
Python and11 full-SDL support members. Current source comparison includes the
latest emulator-probe constructor fix. Actual configuration and six ordered
layers match producer evidence. This is installation proof, not execution of
the constructor failure path, System/Winebus/SDL/first-use behavior or normal
startup/native/frontend/game/visual acceptance.

Both owned inspection containers are absent, all owned jobs settled and the
before/after actual container identity sets match. Protected bases, builder,
previous images and SDK f580 remain resident; original
`attempt-c2c7fb9412f2425a829403e40d335805` and its metadata remain present.
No source edits, SSH, Wolf/service, registry, Git or Docker image deletion ran.
Main resumes with all13 System leaves on both exact images and the remaining
native/debug/game/visual and shared final gates. Status remains In progress.

### 2026-12-06 23:31 UTC

AssemblyStaticFinal completed the source-only static tranche in the assembler
and eight assigned assembly/build fixture files. Closure packaging and durable
host manifest finalization now have cohesive private helpers; public signatures,
validation order and original refusal messages remain unchanged. The fixture
Docker inspection helper still reports stored configuration and applies the
same deliberate faults. Tiny producer output, archive metadata assertions and
external test inputs are retained. Existing broad refusal assertions now name
their expected error categories. Narrow approved exceptions cover only the
serialized abnormal WorkingDir and exact retained-parent fixture seams.

Configured Ruff ALL and format checking pass all nine owned Python files.
Strict mypy with `--follow-imports=silent` passes those files plus Build,
Inventory, Image and three direct caller fixtures/tests, 15 files total.
The first final static pass found four regex-intent annotations and a fixture
variable reused for bytes and an archive stream; both were corrected before
the clean final pass. This is bounded static proof, not whole-project typing
or behavioral acceptance.

No behavioral tests, builds, compiler, stock extraction/walk/export/hash,
Docker, SSH, image, registry, service, Git or user-output cleanup ran. Frozen
guest sources and the already proved ordinary images were not changed or
rebaked. Main resumes integration review and the outstanding whole-spec,
installed/native and retention gates. Status remains In progress.

### 2026-12-07 00:37 UTC

Both fresh ordinary project-only builds and bounded installed smokes passed.
43.1 is `sha256:6793599561ede1503ffb2056a06534d941dfedc7de9e990a6c5ef2d2ebaf1c7d`,
build `f8d05117bc57446eab22d351c09d29fb`.44 is
`sha256:d94b7d510cb8119d930c0871da7501771e62b6dbc72b0e5a946a5345da074d91`,
build `e412343c493d42f984602e1881002236`. Both actual per-selection current
roles reference these builds. Detailed commands, raw output and manifests are
in `/tmp/g08-typed-ordinary.a1pw4n8u/handoff.json`.

Fresh grouped capacity admission passed before packaging. Metadata-only
first-five archive/proof identities and ordered DiffIDs stayed unchanged.
Producer archive upper bounds are18,214,723,072 and17,506,478,592 bytes,
both within the preselected19,327,352,832-byte transfer envelope.
No complete image-save archive, stock walk/hash/extraction/export or dependency
and compiler rebuild ran. The normal43 producer reported nixpkgs archive
unpacking into its Git cache; no separate download/setup command was invoked.

Each networkless read-only container passed stock Python and installed
integration manifest/help. All88 installed Python and11 full-SDL support members
match staged/current inputs byte-for-byte, including the eight guest typing
changes. Actual six-layer/configuration and normal ENTRYPOINT/CMD match retained
producer evidence. This does not establish System, native, first-use, startup,
game, physical-input or visual acceptance.

Both owned containers are absent and original container identities match.
Preexisting image/tag rows, SDK f580 and original ticket06 output are preserved.
Maintained retention deferred safely with unknown legacy payloads protected.
No source edits, SSH, service, registry, Git or image deletion ran. Main resumes
remaining runtime and shared final gates. Status remains In progress.

### 2026-12-14 04:11 UTC

The exact corrected ordinary builds both retain their staging input and
addition admission. The saved configuration bytes identify the same loaded
image and six ordered DiffIDs as each preservation record. The first five
archive paths and DiffIDs agree with the earlier release-matched packaged
build. Only the project layer changed. The base proofs cover 112,729 and
121,713 stock paths and SHARE; all six retained physical archives per image
fit the 9,000,000,000-byte bound. Only the small compiled and project TARs
were read for membership and selected bytes.

- 43.1/generic build `efcc3601bb1c48d9b0c4ac757e0a0309` passed the
  [packaged DuckStation pair](13-duckstation-provider.md#2026-12-14-0245-utc)
  in run `98e13a6c149c45a283812ea2249b1667`.
- 44/v3 build `9525579a35b2486e800179291101ae2c` passed the
  [packaged DuckStation pair](14-causal-replay.md#2026-12-14-0156-utc)
  in run `44790bb1e0b3402fbf0a88afe09b5c2a`.

The exact runs used installed code with debug off. Both renderer cases passed
behavior, diagnostics and owned cleanup on each image. The project TARs
contain the captured dispatcher, launchers and generated bindings. Neither
includes SHARE or compiled support. All declared stable inputs in the
compiled TARs match the retained producer inputs directly, including the 11
Windows support members. Both TARs contain the 119,296-byte Canary first-use
helper and 3,265,148-byte static SDL 2.32.2 observer as AMD64 PE32+ files
with build information, source and notices. On each release the earlier
[packaged matrix](05-shared-integration-runner.md) used the same exact stock,
dependency and compiled layers. Both SDL controls passed; the original
Canary operation used the installed path and returned zero with both EOFs.
The only captured runtime delta is DuckStation's selected-media inode check.
This supplies ticket 11's stable output independently of ticket 06's SSH
settlement. It does not move the old case results to the new image or qualify
a new full runtime matrix.

The interruption controls found that normal build failure marked the staged
origin `not-promoted`, then the pending-role reader could no longer reconcile
it. The reader now accepts only that status difference and only for a
canonically proven rollback. After a durable canonical commit, a secondary
role-write failure instead reports the usable promotion and leaves its origin
intact. Real temporary-output controls cover both sides of the commit, replay
of the pending record and safe retirement. The cross-profile control verifies
both recovery archives and one canonical current role. Current real records
show 43.1 canonical, v44 available as its own working role and cleanup
deferred for unproven legacy ownership. No retirement was forced.

The local archive, assembly, retention and build fixtures also corrected
stale expectations for `/nix` refusal, installed case revisions and
cross-profile retention. The initial broad run hit its deadline; the bounded
archive/assembly/cleanup batch passed 84 checks, the non-replacement build
batch passed 53, and the final focused promotion/cleanup batch passed 30
after the correction. A separate final batch passed the 20 replacement
boundaries outside the explicit durable-write fault cases. The batches
overlap. Ruff lint and format checks passed for the five affected Python
files. No build, container, stock body walk, SSH, registry or live cleanup
ran. Final all-files verification remains the completion gate.

### 2026-12-14 04:14 UTC

All nine hooks passed in the final
`uv run --frozen --no-sync pre-commit run --all-files` invocation, with no
reported fixes. Review confirmed that rollback admits no difference other
than the traceable `not-promoted` status and that a failed secondary write
cannot put that status onto the durable canonical selection. Reconciliation
still checks the original records and retirement still requires proven non-use.
The host-only fix does not invalidate either exact packaged smoke.
