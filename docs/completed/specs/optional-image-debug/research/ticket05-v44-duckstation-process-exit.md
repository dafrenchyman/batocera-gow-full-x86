# v44 DuckStation loses its report during process discovery

Fresh packaged run `513110636674487f8c2bb857f45d6341` on build `c715a468463f492ba55a1edabf964f7c` ran all 105 cases. There were 91 automated passes, 12 cases awaiting visual review and two failures. Owned cleanup completed. Both failed cases, `duckstation/opengl` and `duckstation/opengl/refusal/pre-chord-death`, reached scenario execution but published neither the final probe nor `selected.log` before PID 1 exited. Their exact Docker containers' journals show `gow-full-x86: Missing or oversized process arguments` from PID 1. The older missing configuration-file warning is not that exit error.

[`StockGameLifecycle._emulator_selection`](../../../../../src/batocera_gow/runtime/native_stock_lifecycle.py) reads procfs argv before admitting a candidate, and repeats that read at the request/ancestry boundary. The original guard treated a malformed read as candidate loss only when the pidfd or process stat already reported departure. A `ValueError` can otherwise escape discovery and abort the dispatcher. The journal did not record the intermediate kernel flag or distinguish which of the two reads failed.

The Linux 6.12 [exit path](https://github.com/torvalds/linux/blob/v6.12/kernel/exit.c) starts exit, releases the task's memory and reports final exit separately. [`PF_EXITING`](https://github.com/torvalds/linux/blob/v6.12/include/linux/sched.h) marks the first state; the kernel exposes those flags in [`/proc/PID/stat`](https://github.com/torvalds/linux/blob/v6.12/fs/proc/array.c). [`/proc/PID/cmdline`](https://github.com/torvalds/linux/blob/v6.12/fs/proc/base.c) can no longer read arguments once the task has lost its memory map.

Discovery now refuses to adopt a candidate whose same-start stat row shows `PF_EXITING`, even before the pidfd signals. Unreadable or malformed stat data and flags from another start tick do not excuse invalid live arguments. The focused local controls cover both read positions, including a wrong-start flag and an actual zombie. This closes the identified source window; the installed replay must still establish whether it accounts for these Wolf failures.

The two OpenGL leaves passed on the corrected image, both alone and in aggregate `24ceb1ac227a4944a807acd18f4aef52`. In that aggregate, the Vulkan `wrong-window` refusal hit the same PID 1 message on the corrected image. Its last private boundary was `emulator-startup`, and no final probe was published. The fix covers the tested process-exit window, but the recurring message is not proof that the Vulkan case hit that window. Several callers use the same bounded argv reader. Preserve the exact caller and whether the read was empty, oversized, or missing its terminator before another process-ownership change. Do not retain the candidate's argv in that diagnostic.

Packaged v44 `bf58769eb56546938865450e21032226` reproduced
the PID 1 error for OpenGL `pre-chord-death`. The request
handler catches its own argument errors, but the periodic
stock lifecycle discovery tick can propagate one during
emulator startup.

There is a second procfs gap before execution, not just during
exit. Linux's [`load_elf_binary`](https://github.com/torvalds/linux/blob/v6.12/fs/binfmt_elf.c)
calls `begin_new_exec` before `create_elf_tables` fills the
argument and environment limits; [`get_mm_cmdline`](https://github.com/torvalds/linux/blob/v6.12/fs/proc/base.c)
returns zero bytes when `env_end` is still unset. The new
`exe` link can therefore match while the live candidate's
argv is temporarily empty. The old journal does not
distinguish that from malformed nonempty input.

Zero bytes now defer the entire discovery pass without
admitting a candidate. This preserves uniqueness even if
another candidate has readable arguments. Nonempty
unterminated and oversized reads still refuse, and the next
tick still requires fresh exact executable, argv, lifetime
and ancestry checks. Both local tests for the empty read
failed before the change and passed after it. The corrected
image still needs installed verification.
