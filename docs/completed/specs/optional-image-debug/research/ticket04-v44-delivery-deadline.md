# Research: Why current v44 delivery stopped at 300 seconds

## Question

Did the current v44 stream miss the payload deadline or fail after payload completion? Can short probes distinguish sender CPU cost from Docker or downstream backpressure?

## Context

[Ticket 04](../tickets/04-image-preparation.md) owns the [direct delivery contract](../spec.md#direct-delivery-and-resource-authority). [Exploration](../explore.md#technical-feasibility-and-cutover-constraints) and the [delivery boundaries](implementation-boundaries.md#direct-final-image-delivery-is-a-maintained-operation) rule out repeated full-stream tuning. The failed current selection was build `e412343c493d42f984602e1881002236`, image `sha256:d94b7d510cb8119d930c0871da7501771e62b6dbc72b0e5a946a5345da074d91`, with a 19,327,352,832-byte limit and 300/300/900-second save/load/whole limits.

## Method

Read the private delivery and cleanup receipts, the selected producer metadata, and the maintained pumps. The first local probe used two stock TAR prefixes. The second used eight 16 MiB windows at one-eighth, three-eighths, five-eighths and seven-eighths of each large stock TAR, rounded down to 512-byte boundaries, plus all 20,480 bytes of the small stock SHARE TAR. It read exactly 134,238,208 stock bytes with positioned reads and random-access advice, one window at a time. A single low-priority process had a 7-second soft and 8-second hard CPU limit, with a 12-second wall timeout and 1-second kill grace. It exited normally after 1.62 seconds including startup. No Docker, SSH, guest runtime, rebuild or source edit ran in either probe.

## Evidence

- **Current, run `a67fd7e84eeb41e4acca8b2cf3ab65ff`.** The traceback ends at `_pump` → `_remaining`, not in TAR validation, Docker, SSH, or a `select` timeout. Sender monotonic start/deadline/failure were `528686.889388728` / `528986.889388728` / `528986.889427804`; the whole deadline was `529585.2734827239`. The sender read **16,251,060,224** raw bytes, generated **9,117,044,273** gzip bytes and wrote **9,116,728,756** gzip bytes into local SSH stdin. The difference is the **315,517** bytes pending; no control-header bytes remained. No save stdout EOF, save completion, sender input closure or final archive receipt was recorded. Save/SSH exits `1`/`255` are the settlement results after cleanup was requested, not independently timed causes. The receiver returned no usable counter, EOF, exit or deadline receipt. Fresh capacity passed, the image remained absent, and independent readback confirmed that owned processes, reservation and staging were gone and protected state was unchanged. The successful `image_remove_state` calls are cleanup proof, not load receipts: [cleanup](../../../../../src/batocera_gow/host/native_remote.py#L3355) accepts either no entered checkpoint or a matching settled checkpoint and does not return the load exit.
- **Earlier, run `41516315622f4556bf49a2b1aa35ccb5`.** Sender and receiver both counted **17,498,109,440** raw and **9,703,811,393** gzip/wire bytes and agreed on the six-layer archive. Save exited `0` with both EOFs; the receiver saw stdin EOF and retained load exit `0` but neither load output EOF. SSH exited `255` without either output EOF. Primary `Native image save deadline expired` and secondary `Native operation deadline expired` still made this a failed transfer, even though independent inspection found the exact earlier image resident. The first five ordered DiffIDs match the current build, but the final project DiffID differs. The earlier raw count is a scale comparison, not the current full length; the current durable archive projection, **17,506,478,592** bytes, is only an upper bound.

### Header-dense prefixes

The first probe used CPython 3.14.0/zlib 1.3.1 and took 0.993 seconds. It read the first 31 MiB of each large stock TAR, 65,011,712 stock bytes total. It passed a 512-byte in-memory GNU TAR header naming the actual DiffID blob and full member size, then 65,536-byte chunks, through the maintained [sender compressor](../../../../../src/batocera_gow/host/native_delivery.py#L517) and [archive parser](../../../../../src/batocera_gow/host/native_image_archive.py#L467). It cleared pending output after each call without flushing, finishing the archive or involving pipes. Both timings are thread CPU time.

- `stock-000.tar`: 14,826 charged entries and 11,525,634 gzip bytes before flush. Parser CPU was 206,345,494 ns out of 457,694,221 ns for the feed loop.
- `stock-001.tar`: 17,262 charged entries and 10,582,658 gzip bytes before flush. Parser CPU was 243,281,182 ns out of 458,883,854 ns for the feed loop.

### Windows across the stock TARs

The second probe used the same Python/zlib versions. Its gzip stream for each window used only the exact sampled bytes, fed in 64 KiB chunks at the sender's gzip level 1, then flushed. The parser used an in-memory outer header naming the selected DiffID. At nonzero offsets it looked for three linked, checksummed TAR headers on 512-byte boundaries. It treated bytes before the candidate, or the whole window when no candidate was found, as one regular-file body under a synthetic inner header. The resulting body-only timing measures the parser's body path, not whether the original window contained zero headers. Timings exclude disk reads, header search and parser setup; the parser did not finish a complete outer archive.

| TAR               | Offset, bytes | Body-only prefix, bytes | Charged entries | Gzip / raw | Parser CPU, ms | Gzip CPU, ms |
| ----------------- | ------------- | ----------------------- | --------------- | ---------- | -------------- | ------------ |
| `stock-000.tar`   | 1,124,984,320 | 16,777,216              | 0               | 99.98%     | 1.38           | 257.78       |
| `stock-000.tar`   | 3,374,952,960 | 16,777,216              | 0               | 99.67%     | 1.18           | 263.10       |
| `stock-000.tar`   | 5,624,921,600 | 54,784                  | 50              | 32.24%     | 1.89           | 112.01       |
| `stock-000.tar`   | 7,874,890,240 | 12,656,128              | 12              | 38.29%     | 1.10           | 140.47       |
| `stock-001.tar`   | 1,047,107,584 | 1,650,688               | 164             | 55.30%     | 3.36           | 147.30       |
| `stock-001.tar`   | 3,141,322,752 | 849,920                 | 35              | 44.67%     | 1.32           | 158.41       |
| `stock-001.tar`   | 5,235,537,920 | 16,777,216              | 0               | 49.68%     | 0.73           | 183.36       |
| `stock-001.tar`   | 7,329,753,088 | 16,777,216              | 0               | 31.71%     | 0.55           | 112.50       |
| `stock-share.tar` | 0             | 0                       | 5               | 2.19%      | 0.13           | 0.05         |

The eight large-stock windows totalled 11.51 ms parser CPU and 1,374.93 ms gzip CPU, or 96.81 MB/s of raw data in those two functions together. Individual windows ranged from 63.48 to 148.41 MB/s. The sampled gzip fraction was 56.44%, close to the failed prefix's 56.10%, but varied from 31.71% to 99.98% between windows. The four windows with recognized headers charged 261 objects; the old 62 MiB prefix probe charged 32,088. The samples narrow the picture: gzip dominates CPU on these body-heavy windows, while header-dense input can change the split. They do not give a full-stream CPU estimate or justify optimizing either function.

## Findings

The current failure was **before observed source EOF**, not a wait attributed to an already completed save. The [sender pump](../../../../../src/batocera_gow/host/native_delivery.py#L628) now observes save completion independently of the receiver. Until then, Docker can block on stdout, and synchronous parse/gzip plus the 1 MiB pending-data gate can stop reads. The [receiver pump](../../../../../src/batocera_gow/host/native_remote.py#L6634) will not read more SSH input while decoded TAR bytes are pending a write to `docker image load`. The failed sender's final pending count does not show how often it reached its gate earlier.

The prior Wolf observations identify Docker 27.5.1 with `overlay2`; an earlier local process record also identifies Moby 27.5.1, but the producer version and backend were not queried afresh. In the [classic Moby 27.5.1 saver](https://github.com/moby/moby/blob/v27.5.1/image/tarexport/save.go#L205-L389), layer TARs are materialized in `docker-export-*` before the final outer TAR is written to stdout. A probe that truncates `docker image save` at its first few bytes can still incur that full preparation. On Wolf the [matching loader](https://github.com/moby/moby/blob/v27.5.1/image/tarexport/load.go#L33-L129) untars the incoming stream into `docker-import-*` before reading the manifest, checking for existing layer chains or registering missing layers. If that path backed up the input pipe, the classic loader's temporary archive write could contribute before sender EOF; later layer registration and identity verification cannot be diagnosed by measuring that input pipe alone. Space admission established headroom, not I/O throughput.

### Rates the deadline requires

- The selected archive upper bound of **17,506,478,592 raw bytes** needs **58.36 MB/s** (55.65 MiB/s) to fit in 300 seconds. The earlier measured archive size implies **58.33 MB/s**. At the failed current run's coupled **54.17 MB/s**, the upper bound would take about **323 seconds**, before any remaining settlement. It was at least 92.83% of the way to the raw byte count if the projection holds; the 1,255,418,368-byte difference is a bound, not a measured tail.
- The earlier matched **9,703,811,393 wire bytes** imply **32.35 MB/s** (30.85 MiB/s). Applying the current generated gzip ratio to its raw upper bound would require **32.74 MB/s** (31.22 MiB/s), a scenario, not a prediction or wire bound. The current run averaged **30.39 MB/s into local SSH stdin**; that is not measured delivery to Wolf.
- These rates allow the full 300 seconds for streaming. Any fixed time before the first byte or before required save settlement reduces the available streaming time. For example, 30 seconds not spent moving payload raises the raw upper-bound rate to **64.84 MB/s** and the prior wire-size rate to **35.94 MB/s**. The configured 18 GiB byte ceiling is not the expected archive size.

## Dead Ends / Failures

The first Wolf goodput probe was skipped because an active session and lobby were observed. The later authorized probe below isolates the route. It does not cover Python receiver decode/validation, Docker temporary writes or later load/identity work.

## Reusable Artifacts

The exact local byte ranges and measurements are above; no bulk sample or probe script was retained. [Ticket 04's progress](../tickets/04-image-preparation.md#progress) records the two delivery outcomes and the later focused sender-stage, receiver-telemetry and lost-receipt tests. The [receiver receipt guard](../../../../../src/batocera_gow/host/native_preparation.py#L620) preserves settled receiver facts before owned-state removal; it does not recover evidence from the earlier failed run.

## Decision Impact

The short route measurement below makes a fixed SSH throughput ceiling less likely. It does not quantify the pipeline under sustained export and load. The failed run's 54.17 MB/s average implies roughly 323 seconds for the projected archive, before any remaining settlement. The approved [cold-transfer revision](../spec.md#direct-delivery-and-resource-authority) allows up to 600 seconds per stage under the existing 900-second whole-transfer ceiling. Byte limits, capacity admission, exact identity, settlement and no-retry rules are unchanged. The revised timer is not a throughput fix; a qualifying run must still pass.

## Follow-Up Questions

The successful run below identifies the largest elapsed costs on that attempt without proving that earlier rates were identical. Keep the earlier attempts failed. If transfer speed becomes a priority, compare faster compression on representative stock samples before streaming another full image; the gzip/SSH tradeoff must be measured, not assumed.

## Fresh Wolf activity check

At 02:11 UTC on December 7, one read-only query used the configured SSH identity and strict host-key verification, with connection sharing disabled. It targeted the same Wolf host, with a machine-ID check before the fixed Unix-socket GETs for sessions and lobbies. These are the endpoints used by the [maintained activity check](../../../../../src/batocera_gow/host/remote_payload/operations.py#L100). The SSH invocation returned exit status `1` without a validated activity response. That status does not identify the failing step or establish whether Wolf was active or idle.

Without a fresh idle result, the null-sink probe was not admitted. No retry, bulk send, Docker operation or service action ran. There is no new throughput evidence to distinguish SSH from producer or receiver backpressure. The next probe needs a separately authorized noninterfering window and a successful fresh activity check; empty API lists alone would not establish the absence of running or paused app runners.

The previously successful read-only command boundary recovered the activity
observation at 02:14 UTC: SSH exited `0` and found one session and one lobby
on the pinned Wolf host. This was sufficient to reject the null-sink probe
without checking app runners. The private receipt is
`/tmp/g04-wolf-activity-6rf6397z/receipt.json`. No new throughput measurement or
Wolf mutation ran. Check activity again at the start of a noninterfering window.

## Authorized route and disk checks

At 03:15 UTC on December 7, the authorized probe sent 256 MiB of random bytes
through the configured pinned OpenSSH route, with SSH compression and
connection sharing disabled. The unprivileged Wolf reader checked the host
identity, consumed and discarded exactly 268,435,456 bytes, and exited `0`.
The local wall time including SSH setup was 1.023 seconds, or **262 MB/s**.
The receiver measured 0.614 seconds, or **437 MB/s** after startup. The client
had a 15-second limit and the remote reader had a 12-second alarm. No remote
files, Docker load or restart were involved. Even the lower end-to-end
measurement is about eight times the historical wire rate needed for the
300-second deadline. This is burst goodput, not a sustained-transfer guarantee.

At failed-run admission Wolf had **91,576,061,952 bytes available**, against
**88,081,432,576 required** including reserve. A separate read-only check now
finds **91,567,456,256 bytes available** and **91,384,053 free inodes** at
the Docker daemon temporary directory, on the same device as its data root.
Kernel and Docker service journal queries for the failed transfer window
returned no entries, and no daily sysstat archive was found at the two
standard locations on Wolf. Those checks cannot reconstruct historical disk
latency or prove that no transient error occurred. There is no observed
space refusal or `ENOSPC` in this failed run; no image was removed for this
investigation.

## Verified cold v44 delivery

One admitted run used `scripts/upload-image.sh`, the exact same ordinary v44
build, and the approved 600/600/900-second bounds. It passed in 420.722 seconds
including cleanup. The observed archive was 17,498,112,512 raw bytes and
9,703,808,599 wire bytes. The sender and receiver agreed on both counts and the
six-layer archive; every exit, EOF and owned process settlement was observed.
Independent Docker inspection matched the complete configuration and ordered
layers. No beta registration or restart ran.

The sender observed its first source byte at 79.446 seconds and source EOF at
330.280 seconds. Gzip occupied 192.136 seconds in that process, parsing 5.247
seconds, and SSH write waits that prevented further save reads 10.064 seconds.
The first-byte figure includes helper and Docker startup. The sender closed SSH
input at 330.332 seconds and waited another 82.209 seconds for settlement. The
receiver spent 4.204 seconds waiting to write to the load pipe, 36.388 seconds
decoding, and 82.073 seconds in settlement. The processes ran concurrently;
compare durations within each host and do not add sender and receiver totals.
On this run the save could not finish in 300 seconds even though the load path
kept up with the payload. Startup and gzip, not observed SSH backpressure,
accounted for most of the sender's time before EOF.
