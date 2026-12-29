# Wolf duplicate Pulse default during Atari cleanup

The v44 Atari/Stella readiness-withhold control reached its expected refusal. Cleanup was nonpassing: three consecutive snapshots reported `Configured audio module is missing or ambiguous`. Wolf's container identity and start time stayed unchanged, and its Pulse socket remained present. Each failed snapshot had two module records for the same non-test default sink. The [Pulse validator](../../../../../src/batocera_gow/host/native/validation/pulse_discovery.py) requires exactly one matching module. The [discovery owner](../../../../../src/batocera_gow/host/native/discovery.py) refuses to infer resource absence when service health is unproven.

A fresh read-only snapshot still found the same default sink and duplicate module records. Wolf listed one Steam lobby with no attached clients. The default sink did not match that lobby's ID or the Atari case's lobby ID. Wolf's exact-lobby stop API acknowledged the authorized Steam stop; an independent snapshot confirmed that lobby was gone. The Pulse health refusal persisted with no lobbies listed. Steam's presence coincided with the failure, but neither the route identity nor the stop establishes it as the cause.

Guarded recovery released the image reservation but left the Atari case unresolved for the same Pulse health failure. A subsequent authorized restart attempt entered only the [managed `wolf.service` owner](../../../../../src/batocera_gow/host/remote_payload/deployment/managed_wolf.py). It refused before restart because the loaded unit resolves through a group-writable `/nix/store` ancestor (`01775`, owner UID 0). Separate read-only metadata confirmed that ancestor. No unit or store permissions were changed, no direct Docker restart ran, and no unrelated app was stopped.

After the operator restarted Wolf, guarded recovery confirmed the original
Atari lobby and container were absent and removed the retained disposable
state. The recovery aggregate remained incomplete because it could not
recheck the original shared container for the image reservation, which the
earlier recovery had already released.

The fresh v44 Wolf pytest invocation selected only
`atari2600/stella/refusal/withhold-readiness`. It passed in 81.65 seconds.
The new session report confirms complete evidence, cleanup and acceptance.
This does not identify why Pulse created or retained the duplicate route.
The original case remains failed; subsequent cases were not rerun.
