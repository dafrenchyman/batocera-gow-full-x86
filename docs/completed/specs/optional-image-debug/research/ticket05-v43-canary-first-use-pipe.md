# v43.1 Canary first-use stderr stays open

Packaged run `cbe03e17b13c4be09722d755aafa1540` on `6c84d4a8b0ba4ac7abc2397e5ba4e3c8` reproduced `Xenia first-use output incomplete` on `xenia/canary/refusal/pre-chord-death`. The helper exited zero before its deadline and stdout reached EOF. Stderr retained 637 bytes; the zero-time kernel poll showed neither data readiness nor hangup at the original deadline. The private stderr includes Wine service, kernel, HID, setup and XInput diagnostics. These prefixes do not identify the process that held the write end.

The [census sampler](../../../../../src/batocera_gow/runtime/system_pipe_scan.py) filled its 32-row receipt with two permission denials and 30 vanished process rows. It stopped without identifying a writer. [`OwnedProcess`](../../../../../src/batocera_gow/runtime/input_transport.py) rejects exited actors when establishing a pidfd/start pin. The census now charges disappeared processes to the existing scan-entry budget, not the writer-evidence quota. Permission and descriptor inspection errors remain visible; time, entry and output limits are unchanged. A local real-pipe control with 40 unpinnable entries failed before the change and passed after it. The five existing inherited-writer controls also passed. This fixes the census limit, not the open pipe.

The ordinary case in the same packaged run passed automation and cleanup. Both original before-input captures show the Microsoft Game Studios splash; both after-input captures show the Gears of War 2 menu and Sign In dialog. That pair does not distinguish controller response from normal boot progression, so no visual acceptance was recorded. The refusal and the missing independent guest-response proof are distinct.

Packaged refusal `81336348286b44449167c7d88559afd8` on the revised scanner passed and cleaned up. Both streams reached EOF, so the census did not fire. The intermittent writer remains unattributed. If it recurs, inspect the new census before changing the helper or stream ownership. The same deadline and EOF gate still apply.

A separate ordinary run using the existing Lost Odyssey media receipt produced Press START before input and Sign In afterward in both phases. The maintained reviewer admitted those captures on the exact legacy build. This establishes the guest response for that run without treating unrelated boot progression as input evidence.

The issue recurred in ordinary packaged run
`1e268b29b2964c92999eadb7c6e1e66a`. The revised census did not
hit a quota. It identified the same stderr pipe in `wineserver`
FD 29 and in FD 2 of `services.exe`, two `winedevice.exe`
processes, `svchost.exe`, `plugplay.exe` and `rpcss.exe`.
The helper exited zero; its stdout closed. The live writers
explain why stderr did not close.

The probe ran the helper immediately after pinning the selected
Wine preloader, which does not prove Wine has connected.
[Wine's client startup](https://github.com/wine-mirror/wine/blob/wine-10.0/dlls/ntdll/unix/server.c)
can start a server if no connection is ready. The original
receipt proves descriptor inheritance, but does not identify
which client won the Wine server startup race.

The probe now waits for the active X11 window to belong to the
still-pinned Canary process before launching the first-use
helper in the same prefix. The disclaimer window qualifies for
this connection check; it is not render or guest-response proof.
The ten-second helper limit, both-stream EOF requirement and
original launch budget are unchanged. This is a test-probe
change, not a normal gameplay launcher change. Installed proof
must cover both releases.
