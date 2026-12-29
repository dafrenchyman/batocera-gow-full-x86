# 03: Owned target state and dispatch

**Status:** Done

## Parent

[Python source and test structure](../spec.md)

## What to build

Use the checked module layout from 02 to give native target dispatch and owned operations explicit owners under `host/remote_payload/native/`. Keep stdlib storage and record primitives shared with host and builder separate from the dispatcher. Preserve structured operation names, original filesystem pins and request limits. Exercise the affected local-root, storage and device-free protocol fixtures.

Migrate affected callers, fixture paths and maintained documentation with the owner. Preserve existing behavior and test prerequisites; no old-path shims. Use the narrow affected checks, plus the applicable configured gate before marking the ticket Done.

Owner: NativeDispatchCap. The reopened target responsibility is complete. The retained dispatcher and every defining target-operation owner satisfy the 500-code-line cap, with current caller, checked-bundle, installed-resource and static evidence below. Earlier functional/state/storage and builder outcomes retain their stated unchanged scope.

Delivered remainder: cohesive defining owners for the complete system-container lifetime, development/staging retirement, session lease/stop/removal, diagnostic publication, image operations, exact-image cleanup and fixed local storage capability. The dispatcher is thin. Exact operation names, request admission, deadlines, adoption, leases, stop/removal guards and independent absence proof remain unchanged. There are no mixins, numbered chunks, compatibility exports or compressed source.

Verification disposition: complete. Affected collection identities and original assertions are preserved; focused unprivileged owned-state, device-free, refusal, stop/cleanup and actual caller cases pass. Fresh large checked-source frame/stream settlement, isolated local/deployment loading, noneditable-wheel resources, direct cap checks, explicit new-path static/hooks and the stable mandatory all-files gate pass. No common/builder input changed, so no redundant builder run was needed. No new privileged fixture or resource boundary was required.

The original shared state, namespace, request and common storage cutover remains evidenced below. This resumption completes the target-only defining owners after the separately delivered receiver and observation extractions. Each mutation and its settlement/removal invariant stays with one lifecycle owner; read-only retention inspection still cannot authorize removal by itself.

Permission covered only the exact cached image, tiny synthetic inputs, disposable networkless containers, read-only input mounts, offline installation of the existing wheel into container-owned scratch and owned temporary outputs. No pulls, image builds, application-image loads, registry access, Wolf operations, production-state mutations, privilege-policy changes, global cleanup or Git operations ran.

Resume: none for ticket 03. Return whole-spec scheduling to the coordinator. Ticket 06's separately owned shared-validator remainder is not delivered or waived here.

Remaining graph review: one concrete target context borrows the request and owns its original deadline, Docker/API queries and exact state/container/image admission. The dispatcher selects defining operation functions, without forwarding methods or mixins. Device-free system creation, checkpoints, start epoch, settlement, collection and removal stay in one lifecycle owner; effect-free isolation policy and create argv get a separate contract owner. Development upload and settled staging retirement retain their repeated non-use checks and restored historical request projections together. Session lease, lobby/container stop and guarded state removal retain their shared absence and revoked-grant invariants. Diagnostic seeding and selected replay publication have their own defining owner. Exact-image cleanup and fixed local storage probing remain separate bounded capabilities, not alternate dispatchers.

Bounded proof review: preserve the existing dispatcher/public operation seam and original bodies rather than add behavior tests. Capture affected collection before editing; split directly affected target/system/development tests by contract without changing decorators, parameters, assertions or prerequisites. Compare collection identities after cutover. Run unprivileged ownership, lease, refusal, stop/removal and device-free policy/cleanup cases plus actual callers once; omit known original failures and slow collision batches. Fresh large checked-source control/stream settlement, both isolated loader modes, deployment ZIP and outside-checkout noneditable-wheel smoke establish the changed checked bundle. Use cached offline tools, direct cap checks for every new owner and retained dispatcher, explicit new-path hooks and the stable all-files gate. Common/builder inputs are unchanged, so prior builder proof remains applicable. Any newly required root/resource scenario needs coordinator disposition before execution.

## Acceptance criteria

Source obligations: [Package and test ownership](../spec.md#package-and-test-ownership), [Extraction and cutover boundaries](../spec.md#extraction-and-cutover-boundaries).

- [x] Target operations use explicit owned-state, namespace, storage and request owners. Host and builder callers no longer need the dispatcher for shared primitives.
- [x] Device-free dispatch preserves exact original identity, authorization, allocation, stop and cleanup. Changed or unknown ownership still refuses without adopting or removing resources.

## Blocked by

- [02: Native transport and checked loader cutover](02-native-transport-loaders.md)

## Progress

### 2026-12-21 08:49 UTC

The target cutover is implemented and the focused preservation/resource checks pass. Final acceptance is still pending the all-files hook result and separately authorized proof on the builder's own interpreter.

Moved `host/native_remote.py` to `host/remote_payload/native/target.py` using LSP file rename after symbol-reference review. The server rewrote imported module paths to nonexistent `host.target`; all generated imports were corrected to the actual owners. Its later imported-module alias rename returned no edits, so the affected fixture alias was migrated explicitly. New `state.py`, `namespace.py` and `request.py` own original state, local namespace lifetime and bounded entry modes. `common/{records,files,storage,images}.py` own the shared stdlib operations. No compatibility modules or re-exports remain. The image receiver and observations stay intact in the moved target owner for tickets 04 and 05, not as delivery of those tickets.

Both native loader dependency maps, checked source readers and the separate deployment ZIP include the new owners. Fixed `-I` local-native/local-storage modes, source/control/image framing, byte limits and module installation order are preserved. The installed smoke now checks the origins of the new common and target modules too. Direct host, builder, deployment, test and executable-fixture consumers import their defining owners. Current tooling/layout descriptions and the maintained test selector were updated.

Collection acceptance used `.venv/bin/python -B -m pytest -p no:cacheprovider --collect-only -q` on `test_native_state.py`, `test_native_roots.py`, `test_native_local.py`, `test_native_local_storage.py`, `test_native_local_root_recovery.py`, `test_integration_system_protocol.py`, `test_remote_operation_contracts.py`, `test_remote_payload.py`, `test_native_delivery.py` and `test_builder_operation_contracts.py`, all under `tests/integration/local/`. Comparing all output lines beginning `tests/` before and after gave identical 526 test/parameter identities. No declarations, parameters, markers, assertions or existing prerequisite gates were removed or weakened.

Observed focused checks, all with the same Python/pytest prefix and `-q`:

- `test_native_roots.py test_native_state.py -k 'exclusive_allocation or traversal_never or replaced_home or symlinked_parent or directory_open or partial_allocation or owned_native_menu or shared_root or external_content or symlinked_owned_parent or replaced_owned_child'`: 17 passed, 103 deselected in 1.46 seconds.
- `test_native_delivery.py -k 'consuming_capacity or phase_peaks or tmpfs_capacity or inaccessible_consuming or image_identity or remote_capacity or checked_native_payload or local_capacity_queries or load_capacity or large_checked_source'`: 17 passed, 81 deselected in 6.53 seconds. This includes both large-source real-process control/provider and image-stream boundary cases.
- `test_builder_operation_contracts.py -k 'assembly_storage or assembly_inode or expanded_inode or unknown_share_inode or unknown_fat_inode or saved_layer_storage'`: seven passed, 47 deselected in 0.14 seconds.
- `test_remote_payload.py test_native_deadline.py test_remote_operation_contracts.py -k 'payload_diagnostics or malformed_and_failed or observed_deadline or native_state_removal or native_container_removal or native_container_cleanup or native_lobby_stop_revalidates or snapshot_requires_complete or removed_chunk_launch'`: 27 passed, 169 deselected in 1.39 seconds. Stop/remove refusal still checks exact ownership and independently proven absence.
- `test_remote_boundaries.py::test_private_evidence_rejects_hardlinks_permissions_and_oversize`, `test_native_retention_observer.py::test_absent_original_state_is_observed_without_reopening_or_effects`, `test_native_retention_observer.py::test_missing_or_changed_original_bindings_refuse`, `test_parent_input_remote.py::test_delivered_parent_payload_preserves_typed_private_refusal_through_ssh_transport` and `test_integration_system_protocol.py::test_delivered_system_failure_retains_prior_receipts_original_streams_and_siblings -k 'not timeout'`: 11 passed, two deselected in 8.69 seconds.

One overbroad behavioral selection timed out at its finite 90-second bound. It selected local-native, local-storage, the entire system-protocol module, deployment payload, remote operation contracts and deadlines, excluding the known producer-history failure. It printed 52 passing item markers before interrupting `test_system_publication_collision_retains_root_and_independent_original_evidence[case-observations.json]`. The deterministic collection order identifies the completed local-native seven, local-storage seven and first 38 system-protocol items. These are completed individual items, not a successful aggregate command. The interrupted collision case remains unverified, and the timed-out batch was not repeated. The later narrow command exercised the previously unreached request/deadline/stop/cleanup and deployment cases. Process inspection found no remaining pytest/system-protocol/deadline fixture child. No global cleanup ran. Ticket 02's producer-history fixture failure was neither rerun nor repaired.

Built a fresh noneditable wheel with cached Hatchling 1.27.0 and trove-classifiers, using their existing cache paths through `PYTHONPATH`; no build dependencies were installed or downloaded. Created an ordinary Python 3.14.0 disposable environment and installed only that wheel with `uv pip install --offline --no-deps`. From an outside working directory, ran `native_executable_fixtures/installed_native_transport.py` against its installed site-packages, borrowing only existing host dependencies without processing the developer environment's editable `.pth`. All installed-origin assertions, the isolated checked source frame, both fixed local-mode refusals, the separate deployment ZIP under `-I -S`, read-only native selection/help and no-write cleanup preview passed in 2.06 seconds. Ticket 02's old bundle/wheel proof was not reused for these changed inputs.

Ruff's first explicit-path pass fixed 92 import/unused-import findings. The remaining extraction-induced long lines, request/storage local-name collisions, fixture import ordering and renamed module shadowing were corrected without changing behavior. The settled Ruff pass passed with all 104 Python files unchanged by formatting. The full explicit-path hook supplement covered those 104 paths, the three changed current/standard/test documents and this ticket. Ruff check/format, whole-project strict mypy, Basedpyright, Prettier and Detect secrets all passed unchanged in 40.57 seconds; Nix hooks had no applicable selected files. The direct code-line checker passed every newly extracted common/state/namespace/request owner. The moved, temporarily retained target operation/observation/receiver owner is intentionally not represented as compliant with the full-tree cap.

Final implementation review compared the ASTs of all 25 moved declarations and nine retained target lifecycle/error implementations with the actual pre-extraction source: all 34 were unchanged apart from source locations. This includes complete `Operations` dispatch, allocation/stop/cleanup ordering, `OwnedState`, `LocalNamespace`, request limits/entry modes, storage admission, receiver settlement and typed private failure handling. Review found no new state owner, adoption path, removal authority, allocation or retry behavior. Real privileged namespace lifecycle and stock-image/live-target behavior were not run and are not claimed.

Changed Python paths are grouped below. Also changed `docs/current/tooling.md`, `docs/standards/repo-layout.md`, `tests/README.md` and this ticket.

- `src/batocera_gow/builder/{assemble.py}`
- `src/batocera_gow/common/{__init__.py,files.py,images.py,records.py,storage.py}`
- `src/batocera_gow/host/{build.py,cleanup.py,cleanup_images.py,development_image.py,ghcr_inputs.py,integration_evidence.py,integration_recovery.py,integration_report.py,integration_results.py,integration_retention.py,integration_review_session.py,integration_system.py,native_artifacts.py,native_delivery.py,native_freshness.py,native_integration.py,native_matrix.py,native_preparation.py,native_replay.py,native_request.py,native_review_judgments.py,native_transport.py,qualification.py,qualification_checks.py,qualify.py,remote.py}`
- `src/batocera_gow/host/native/transport/{delivered.py,loader.py,local.py,sources.py,ssh.py}`
- `src/batocera_gow/host/remote_payload/{beta_activation.py}`
- `src/batocera_gow/host/remote_payload/native/{__init__.py,namespace.py,request.py,state.py,target.py}`
- `tests/integration/builder/{assembly_fixtures.py}`
- `tests/integration/local/{audio_fixtures.py,resolution_fixtures.py,test_audio_health.py,test_builder_operation_contracts.py,test_cleanup_images.py,test_cleanup_staging.py,test_development_snapshot.py,test_emulator_media.py,test_ghcr_resume.py,test_image_qualification.py,test_integration_artifact_failures.py,test_integration_command.py,test_integration_recovery.py,test_integration_retention.py,test_integration_system_protocol.py,test_legacy_review_boundary.py,test_manual_cleanup.py,test_mrboom_host.py,test_native_deadline.py,test_native_delivery.py,test_native_integration.py,test_native_local.py,test_native_local_root_recovery.py,test_native_local_storage.py,test_native_preparation.py,test_native_replay.py,test_native_retention_failures.py,test_native_retention_observer.py,test_native_roots.py,test_native_state.py,test_native_transfer.py,test_native_transport_diagnostic.py,test_native_transport_probe.py,test_parent_input_gate.py,test_parent_input_remote.py,test_probe_behavior.py,test_remote_boundaries.py,test_remote_operation_contracts.py,test_renderer_provider.py,test_runtime_evidence_recovery.py,test_saved_integration_results.py,test_saved_proof_integrity.py,test_stock_bases.py,test_xemu_host_review.py,test_xenia_bootstrap.py,test_xenia_host_review.py}`
- `tests/integration/local/build_executable_fixtures/{local_storage_proof.py,native_delivery_peer.py}`
- `tests/integration/local/native_executable_fixtures/{installed_native_transport.py,keyboard_seed.py,legacy_init_seed.py,legacy_required_hotkeys.py,native_deadline.py,native_retention_refusal.py,stock_game_receipt.py,transport_result.py}`
- `tests/integration/local/qualification_executable_fixtures/{parent_transport.py}`
- `tests/integration/wolf/{conftest.py,test_native_scenarios.py}`
- `tests/unit/runtime/{test_native_frontend.py}`

The coordinator is obtaining separate authorization for the existing networkless builder's bounded `assembly_fixtures.py --dispatch-admission --builder EXACT_IMAGE` route. No Docker operation has run. Resume with its authorization decision, then the actual builder-interpreter result and final all-files gate result before deciding Done. Owner remains NativeTargetOwners.

### 2026-12-21 08:50 UTC

The authorized final `uv run --frozen --no-sync pre-commit run --all-files` gate passed unchanged in 147.68 seconds. Ruff check/format, strict mypy, Prettier, Alejandra, Basedpyright, Statix, deadnix and Detect secrets all passed. The explicit-path supplement already covered new files omitted by the tracked-only gate. Prettier also passed this updated ticket without changes.

The first acceptance criterion has source, caller, static and fresh installed-resource evidence. The second has focused owned allocation/refusal/removal, device-free protocol, stop/cleanup, original-error and isolated-loader evidence. The remaining required execution-boundary proof is the changed builder storage import on its own interpreter. NativeTargetOwners is waiting for the coordinator's separate bounded Docker authorization or an established non-Docker builder environment. Do not substitute host proof or mark Done before that result. Resume at the existing networkless dispatch-admission fixture with the exact retained builder image, then record its outcome and close the original criteria only if every required proof is present.

### 2026-12-21 08:51 UTC

Ticket 03 is Blocked only on builder-interpreter proof. The coordinator confirmed that no non-Docker builder interpreter has been established and is waiting for the user's separate authorization decision. All reachable implementation, focused preservation checks, new-owner line-cap checks, fresh noneditable-wheel and isolated loader/deployment proof, explicit-path hooks, final review and mandatory all-files hooks are complete as recorded above. Both original acceptance boxes remain unchecked until the required builder result exists. No Docker, image build, privilege escalation, SSH, publication, activation, hook installation or Git command was run.

### 2026-12-21 23:42 UTC

The remaining builder boundary passed. Ticket 03 is Done. Only this ticket changed during this tranche; existing source, fixture, dependency and hook inputs stayed unchanged.

Direct unprivileged `docker image inspect` failed on socket permissions. The repository's existing `docker_command()` selects `sudo -n docker` on this host. `sudo -n docker image inspect sha256:4171acecca20a587c5ac0f5178a59e019c24b0ea648c7a3baca073626faa30fc --format '{{json .Id}} {{json .Config.Entrypoint}} {{json .Config.Cmd}} {{json .Config.Env}}'` then confirmed the exact cached image and its `/opt/batocera-gow/bin/python -m batocera_gow.builder.assemble` entry point. This used existing authority, without changing permissions or policy.

Before execution, reviewed the explicit dispatch route, `project_mounts()`, `assemble_in_builder()`, synthetic disk generation and scoped retirement. The route uses read-only declared inputs, networkless disposable containers and its own temporary output, then retires only that output. It returns before the default package/image-load/save route. The 104 MiB synthetic GPT disk has tiny FAT/ext4/SquashFS contents, not an official release.

```sh
.venv/bin/python -B tests/integration/builder/assembly_fixtures.py \
  --project-root "$PWD" --dispatch-admission \
  --builder sha256:4171acecca20a587c5ac0f5178a59e019c24b0ea648c7a3baca073626faa30fc
```

This command passed in 21.33 seconds. Its real host dispatcher and mounted current assembler produced all three storage admissions, for disk, boot and expanded stock/SHARE, and matched the synthetic compressed input digest. The result explicitly reported `current_source_admissions: 3` and `official_base_proof: false`; scoped cleanup completed.

A separate `sudo -n docker run --rm --network=none` import check used the same exact image, a read-only `src` mount and `/opt/batocera-gow/bin/python -B -c`. It asserted Python 3.12.8, current `/project/src` origins for assembly/storage and identity of `assemble.storage_observation` and `assemble.admit_storage` with their defining common-storage functions. Actual interpreter output was `3.12.8 (main, Jan 14 2025, 22:49:14) [Clang 19.1.6 ]`. Assembly, inventory and storage all resolved under `/project/src`. This establishes current-source execution on the builder interpreter, not an installed-current-package result.

The previously built `/tmp/gow-target-owners.tkd838/wheel/batocera_gow-0.1.0-py3-none-any.whl` remains available. A `zipfile.ZipFile` comparison asserted exact package Python membership and byte equality with all 168 current `src/batocera_gow/**/*.py` files. No wheel was rebuilt. The separate offline installed check used the same exact cached image with only the wheel and fixture mounted read-only, no source mount or source `PYTHONPATH`:

```sh
proof=$(mktemp -d /tmp/gow-installed-builder.XXXXXX)
sudo -n docker run --rm --network=none \
  --mount "type=bind,src=$proof,dst=/work" \
  --mount type=bind,src=/tmp/gow-target-owners.tkd838/wheel/batocera_gow-0.1.0-py3-none-any.whl,dst=/inputs/current.whl,readonly \
  --mount "type=bind,src=$PWD/tests/integration/builder/assembly_fixtures.py,dst=/fixture.py,readonly" \
  --entrypoint /bin/sh \
  sha256:4171acecca20a587c5ac0f5178a59e019c24b0ea648c7a3baca073626faa30fc \
  -eu -c 'mkdir -p /work/tmp /tmp/wheels
cp /inputs/current.whl /tmp/wheels/batocera_gow-0.1.0-py3-none-any.whl
uv pip install --offline --no-deps --no-cache \
  --python /opt/batocera-gow-tests/bin/python --target /tmp/current-wheel \
  /tmp/wheels/batocera_gow-0.1.0-py3-none-any.whl
/opt/batocera-gow-tests/bin/python -I -B -c '"'"'
import sys,json,runpy,tempfile
from pathlib import Path
sys.path.insert(0,"/tmp/current-wheel")
import pytest
from batocera_gow.builder import assemble,inventory
from batocera_gow.common import storage
assert sys.version_info[:3] == (3,12,8)
assert assemble.storage_observation is storage.storage_observation
assert assemble.admit_storage is storage.admit_storage
fixture=runpy.run_path("/fixture.py")
assert all(Path(m.__file__).is_relative_to("/tmp/current-wheel") for n,m in sys.modules.items() if n == "batocera_gow" or n.startswith("batocera_gow."))
print(json.dumps({"version":sys.version,"executable":sys.executable,"assemble":assemble.__file__,"inventory":inventory.__file__,"storage":storage.__file__,"observation_owner":assemble.storage_observation.__module__,"admission_owner":assemble.admit_storage.__module__}),flush=True)
with tempfile.TemporaryDirectory(prefix="installed-builder-") as directory, pytest.MonkeyPatch.context() as patch:
 fixture["test_actual_filesystem_admission_precedes_disk_and_expanded_extraction"](Path(directory),patch)
print("PASS installed-current-wheel actual filesystem admission, unknown quota refusal, expanded inode refusal, three admissions, unchanged synthetic input")
'"'"''
result=$?
rmdir "$proof/tmp" "$proof"
exit "$result"
```

The installed check passed in 2.35 seconds, including cleanup. Offline installation resolved only the existing wheel. It reported `/opt/batocera-gow-tests/bin/python`, Python 3.12.8, assembly/inventory/storage origins under `/tmp/current-wheel`, and both storage functions owned by `batocera_gow.common.storage`. The existing fixture asserted actual filesystem admission, unknown-quota refusal before extraction, expanded inode refusal, three successful admissions and unchanged original synthetic input. This exercised installed current assembly/inventory with the builder's test interpreter, not the cached image's old application package and not host Python.

The first installed attempt used only container-layer scratch. It failed before admission because overlay mountinfo pointed to an unavailable `/docker` upper directory. This was not an application or assertion failure and was not suppressed. The successful command above instead provided an owned writable host-filesystem mount, matching the existing dispatch fixture's storage boundary. No code changed. The disposable failed container and successful container were removed by `--rm`; the successful host scratch directories were removed with `rmdir`.

Independent final review inspected current target imports, original owned-state allocation/pins/removal, local namespace admission/removal, bounded request/framing/error handling and exact lobby/container stop/removal plus independent state non-use ordering. These remain applicable to the two original criteria, alongside the recorded 79 focused passes, unchanged 526 collected identities and earlier AST preservation review. Builder imports now have both current-source dispatch and noneditable installed-current-code evidence on Python 3.12.8. No new cleanup authority, adoption route, compatibility owner or host dependency was introduced. The existing host-wheel/isolated loader/archive proof and stable explicit-path/static/all-files gates remain valid because only this execution note changed.

The final documentation-only gate is `uv run --frozen --no-sync pre-commit run prettier --files docs/active/specs/python-structure/tickets/03-owned-target-dispatch.md`. Its observed result is reported at handoff. No full suite, full benchmark, default assembly/image-load route, stock runtime, privileged namespace lifecycle or live target was run or claimed.

### 2026-12-22 09:03 UTC

Coordinator inventory used `find src tests -type f -name '*.py' -print0 | xargs -0 .venv/bin/python -B scripts/check_python_code_lines.py` after ticket 05 settled. The maintained inventory still fails the approved cap. In particular, `remote_payload/native/target.py` has 2,183 code lines after the receiver and observation extractions. Its remaining system-container, development/staging, lease/owned-container and dispatch responsibilities are not owned by a future source-cutover ticket. Reopened this original owner rather than postponing source work to the final audit or inventing an exemption. The earlier functional and builder results remain valid for their unchanged inputs; they did not establish cap completion. NativeDispatchCap owns the scoped remainder and its invalidated caller/resource proof.

### 2026-12-22 09:31 UTC

The retained target responsibility is now split into defining owners. `context.py` retains the original request deadline, authenticated queries and exact state/container/image admission. `system.py` keeps device-free creation, original identity/start checkpoints, settlement, collection and removal together; `system_policy.py` owns checkpoint reads and the fixed isolation/create contract. `development.py` keeps upload, repeated non-use admission and settled staging retirement together. `session.py` owns session admission, leases and guarded stop/removal. `diagnostics.py`, `images.py`, `cleanup.py` and `storage_probe.py` own their bounded operations. `target.py` admits namespace/state and selects those implementations without compatibility methods, mixins or re-exports.

Both checked-source manifests, dependency installation order, exact admitted bundle keys, request imports and the installed-origin fixture include every owner. The ordinary deployment ZIP consumes the same maintained source inventory. Common, builder and packaged-runtime source inputs are unchanged; the earlier builder-interpreter proof remains applicable. No new root/resource boundary was introduced.

Affected tests now live under `native/operations/`, `native/system/`, `development/`, `deployment/` and focused runtime diagnostic groups. Recovery transports no longer come from a sibling test module. Supported LSP moves completed the original state/system test moves. Remote-contract and development-file move requests timed out without moving those files, so the checked editor completed their cutover. Collection comparison preserved all 286 test/parameter identities. Review preserved all 78 moved test signatures/decorators and all 445 original assertion expressions. The directly affected image fixture now replaces actual image/inventory query boundaries rather than obsolete operation methods.

All behavioral commands used `.venv/bin/python -B -m pytest -p no:cacheprovider -q`, without coverage or privileged execution:

- `native/operations/ --ignore=tests/integration/local/native/operations/test_seed_publication.py`: 128 passed in 2.16 seconds.
- `native/system/test_lifecycle.py`, identity refusal parameters `owner`, `epoch` and `missing-created-id`, policy refusal parameters `missing-kill` and `network`, all three create-policy parameters and the unsafe-original-file case: 11 passed in 23.39 seconds.
- `test_cleanup_staging.py`, development retirement/upload, deployment transaction/container admission, explicit owned-state recovery and both original provider-allocation/preflight callers initially had two failures and 61 passes in 7.62 seconds. Both failures were staging's missed synthetic proc/sys fixture cutover, not a production refusal change. Its old dispatcher `Path` replacement no longer reached the defining retention observers. The fixture now applies the same original synthetic paths at both actual owners. The prepared-development caller's original `scan_local` control likewise moved to both defining observers. No input, assertion, prerequisite or visibility guard changed.
- After that correction, `test_cleanup_staging.py`, `development/test_image_inspection.py::test_prepared_frozen_source_does_not_poison_private_evidence` and `test_native_deadline.py` passed all 16 cases in 6.82 seconds. Only affected staging/caller selections reran.
- `native/delivery/test_checked_source.py`, fixed local-storage and local-native cases, payload diagnostics/malformed requests and delivered system failure streams, excluding the known unsafe-producer-history failure and timeout parameters: 23 passed, three deselected in 11.98 seconds. Both large checked-source real-process control/provider and image-stream settlement cases passed.
- Focused packaged evidence publication/input-lease cases and legacy integrity parameters `success`, `wrong-command` and `changed-during`: ten passed in 2.23 seconds. Their actual child/descriptor/refusal assertions ran without root, Docker or devices.

Executable-body review compared 57 moved original operation/query bodies, the complete isolation-policy body and all 11 exact-image-cleanup/local-probe methods with the captured source. They match after defining-owner, borrowed-context and unchanged keyword-call normalization. The fixed create argv is identical. The owned operation map retains all 25 original choices, including the separately dispatched collection operation. Historical request projections still restore in `finally`; no operation gains adoption, lease, stop or removal authority.

The first explicit-path hooks safely fixed import order/formatting and exposed missing public-method documentation, unused fixture arguments, fixture-registration annotations and an overbranched temporary dispatch spelling. These were corrected at their source. Final explicit hooks, current-wheel/resource smoke, final direct cap/collection comparison and the mandatory stable all-files gate remain to run. Existing root-fixture results retain their exact scope; no sudo case, Docker operation, image build/pull/transfer, registry/network/live target, production mutation, policy change, Git operation or hook activation ran.

### 2026-12-22 09:36 UTC

Final direct cap and collection checks pass. The dispatcher is 133 code lines. Its defining owners are context 374, diagnostics 199, images 44, session 353, system 414, development 300, system policy 224, exact-image cleanup 158 and local storage probe 66. There is no unexplained over-cap target remainder. All 42 extracted test/helper files also pass; the largest is deployment protocol fixtures at 262 code lines. The direct checker additionally covered the retained state/namespace/receiver/request owners, both source-loader files, four affected executable fixtures, installed smoke and staging caller.

```sh
.venv/bin/python -B scripts/check_python_code_lines.py \
  src/batocera_gow/host/remote_payload/native/*.py \
  src/batocera_gow/host/native/transport/{loader,sources}.py \
  tests/integration/local/native/operations/*.py \
  tests/integration/local/native/system/*.py \
  tests/integration/local/development/*.py \
  tests/integration/local/deployment/*.py \
  tests/integration/local/runtime/diagnostics/*.py \
  tests/integration/local/native_executable_fixtures/installed_native_transport.py \
  tests/integration/local/native/observations/executable_fixtures/{keyboard_seed,legacy_init_seed,transport_result,legacy_required_hotkeys}.py \
  tests/integration/local/test_cleanup_staging.py
```

Final collection uses `--collect-only -q` with `native/operations`, `native/system`, `development`, `deployment`, all three new runtime diagnostic test modules and `test_cleanup_staging.py`. Multiset comparison removes only node paths and still preserves exactly 286 identities. The final moved-declaration review still preserves every original signature/decorator and all 445 original assertion expressions.

The stable explicit-path gate covered all 63 added/changed Python paths plus tooling/layout/testing documentation and this ticket. Ruff check/format, whole-project strict mypy, Basedpyright, Prettier and Detect secrets passed unchanged in 33.15 seconds. Selected Nix hooks had no inputs. Static review required a shared synthetic retention-visibility binding for the two development callers and a bounded table spelling for the two read-only context operations, not a suppression, wrapper or semantics exception. After those last changes, checked-source framing/stream settlement, image admission, both changed development callers and fixed local storage passed all 26 selected cases in 5.63 seconds.

Built a fresh noneditable wheel with `UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never uv build --offline --wheel`, using only existing cached build tools. An ordinary disposable Python 3.14.0 environment installed only that wheel with `uv pip install --offline --no-deps`. Exact ZIP membership/byte comparison matched all 229 current package Python resources. From outside the checkout, the maintained installed transport fixture passed in 2.46 seconds. Every new owner resolved under installed site-packages; checked SSH framing, both fixed local modes, the separate deployment ZIP under isolated execution, read-only native selection/help and no-write cleanup preview passed. Existing host dependencies were borrowed without processing the developer environment's editable `.pth`. This is host installed/resource proof, not a builder, stock-image or live-target result.

The mandatory all-files gate remains the final execution step. Resume there, then record its actual result and disposition. No further implementation or resource authorization is missing.

### 2026-12-22 09:44 UTC

Ticket 03 is Done. The required final command passed unchanged in 162.93 seconds:

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never \
  uv run --frozen --no-sync pre-commit run --all-files
```

Ruff check/format, whole-project strict mypy, Prettier, Alejandra, Basedpyright, Statix, deadnix and Detect secrets all passed. The stable explicit 63-Python-path supplement also passed unchanged in 32.87 seconds and covered files the tracked-only gate cannot discover.

Final source review also migrated the extracted owners' existing multi-argument calls to their actual keyword parameter names, preserving expression order. LSP hover established every signature. The final counts supersede the earlier intermediate counts: dispatcher 133, context 374, diagnostics 206, images 44, session 355, system 418, development 302, system policy 224, exact-image cleanup 158 and local storage probe 66. The direct checker passed the complete focused inventory again. No target responsibility remains over-cap.

After that spelling-only adjustment, the affected owned-operation selection, device-free create/settle/collect/remove path and create-policy refusal, development retirement, all large checked-source cases and actual provider-allocation callers passed 139 cases in 10.40 seconds. The 58 original operation/query/policy bodies still match after signature-backed keyword and defining-owner normalization. Both complete cleanup/probe classes retain their 11 original executable method bodies. Final review found no changed limits, deadline, admission or failure precedence, widened adoption/removal authority, hidden host dependency, extra retry or alternate cleanup owner.

The final current wheel was rebuilt offline and reinstalled with `--reinstall --no-cache --no-deps` into the same owned ordinary-user environment. Exact membership/bytes again matched all 229 current package Python resources. The outside-checkout installed smoke passed in 2.64 seconds, including every new owner, both local entry modes, checked SSH framing, the independent deployment ZIP and read-only/no-write commands. The earlier wheel is not being represented as proof of the final source.

All original scenarios, parameter IDs, markers, assertions and prerequisite tiers remain. The two observed staging failures were fixed only by migrating their original synthetic observation bindings; no production guard or test expectation was weakened. Known unrelated failures and slow collision selections from tickets 02–06 were not rerun or repaired. Earlier exact root-file/process and builder evidence remains applicable to unchanged boundaries, not newly claimed execution.

Changed application paths are `remote_payload/native/{context,diagnostics,images,session,system_policy,system,development,cleanup,storage_probe,target,request}.py` and `native/transport/{loader,sources}.py`. Test changes are the defining groups under `local/{native/operations,native/system,development,deployment,runtime/diagnostics}/`, four observation executables, installed transport smoke and the three recovery/staging/image-cleanup import consumers. The old root-level state, remote-contract, system-protocol and development-snapshot test modules were removed. Tooling, repository-layout, test selection documentation and this ticket changed with them.

Both original acceptance criteria and the reopened cap/cutover obligation are observed. There is no remaining owned scope, blocker or resume action for this ticket. No Docker, sudo/root fixture, image build/pull/transfer, network/registry/live target, production/service/policy mutation, Git operation or hook activation ran. No broad behavior suite or full slow selection ran. The final ticket-only Markdown/secret gate is reported at handoff; this progress-only update does not invalidate the completed executable and all-files evidence.
