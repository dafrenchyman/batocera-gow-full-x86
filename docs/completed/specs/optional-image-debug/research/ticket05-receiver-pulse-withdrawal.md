# Receiver Pulse withdrawal on packaged v43.1

Build `113d140854644bb1b41ff9750f4e7543` on Wolf. All three runs used the resident image, without changing Wolf configuration or restarting the service.

- Fresh `all`, run `ba7f7dcb7d40415294287f51b53e804e`: 3 passed, 1 frontend visual review pending, 1 failed, 22 inapplicable, 78 not run. The receiver source-removal case validated its assertions, then failed the independent Pulse preservation check. All five child contexts recorded settled cleanup with no outstanding owned requests. The aggregate did not qualify. Its failed receiver sample retained the exact sink and monitor without the app route, but did not retain contemporaneous Docker state.
- Focused receiver run `0131ed67aeb148b2989e1a19210a1936`: refused a different snapshot before preservation. Replaying the original Pulse replies through `require_service_health` gives `Configured audio module is missing or ambiguous`. The owned pair and app route still appeared in earlier replies; the final module reply had already dropped the owned module. Two protected routes remained, including the default, so this is not the singleton owned-default shape covered by the existing recheck. Owned cleanup settled.
- Focused receiver run `ef4a0ea0288f4694b7e61c4f180c3fb6`: a host-only trace of `_snapshot_rows` returned the same health and actor snapshot to the unchanged runner. Two scenario samples showed the exact pinned container running with one app route. The next showed the pinned container `exited` (`running=false`, `paused=false`), lobby still present, no app route, and the original sink, monitor and module still present. All subsequent cleanup samples showed both actors and the Pulse resources absent. Receiver assertions validated; preservation still refused the intermediate sample. The private trace is `output/tmp/ticket05-pulse-withdrawal-7cGYJ14A/owned-snapshot-actor.jsonl` and joins the original private health file by `origin`.

## Source and implications

- [`Operations._snapshot_once`](../../../../../src/batocera_gow/host/native_remote.py) takes Docker activity and Pulse route inputs from the same inspect reply. `_pulse_routes` does not project app routes from stopped containers. `snapshot` can reobserve a recognized split only after exact ownership is established, within the original budget. Its current module-first detector requires the owned route to be the server default and the remainder to be the idle fallback.
- [`Coordinator.discover`](../../../../../src/batocera_gow/host/native_integration.py) requires the app route while the exact owned container is running. In the failing runner, `_snapshot_rows` stored the original health with the caller's phase, but did not store the paired actor state for the shared comparator or saved readers.
- In that runner, [`_service_views`](../../../../../src/batocera_gow/host/audio_health.py) admitted an unselected owned pair only under the `cleanup` label. A phase label cannot on its own prove that the route was lost after exit.

Keep the live route requirement. For the first shape, use a bounded original witness tied to the exact case's owned Docker identity and the health origin; a stopped observation after live proof can establish the beginning of withdrawal, but cannot substitute for the final independent absence proof. A return to running, different ownership, malformed pair or protected-route change must still refuse. For the split-read shape, a separate correction needs to establish the exact missing module was the owned one, preserve evidence of foreign routes, and require independently healthy reobservation with the owned actor and pair no longer active. Do not relabel either historical run as passing.

## Separate legacy startup failure

Corrected `all` run `0730fdd5bb034659ab175580f9b7a2ba` did not reach the
receiver withdrawal leaf. `receivers/stock_context_pointer_button`
lost its owned container during startup; the host reported an unsettled
control exchange only when its deadline expired. The owned child cleanup
settled. Querying Wolf's journald records for that exact Docker container
found `gow-runtime-startup: [Errno 13] Permission denied: '/proc/10/fd/0'`.
The earlier replay `c1df2f01dbb041cc9d802076ac0cb256` failed at
`/proc/281/fd/2` in the same startup phase. The container had already
been removed in both cases; the Docker journald driver retained the
original stderr independently of the managed collector.

[`legacy_input.Broker.discover_process`](../../../../../src/batocera_gow/runtime/legacy_input.py)
enumerates descendants before classifying their descriptors. A denied
metadata lookup on an unclassified descriptor must not abort unrelated
discovery. This does not authorize it as a source: the actual uinput
device, pinned duplication, and capability-free application identity
checks still apply, and no source still means no readiness. The journal
shows the denied paths, not the credential sequence that caused them.
