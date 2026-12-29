"""Model stock43 communicate ordering with real child and launcher pipes."""

import subprocess
import sys
from pathlib import Path


def main() -> None:
    """Withhold the child's actual context output until its ordinary exit."""
    role, context, ready = sys.argv[1:]
    if role == "child":
        if context != "missing":
            marker = "GLCore" if context != "gl-only" else "GL"
            route = "gl_sdl" if context in ("gl-only", "conflicting") else context
            sys.stdout.write(f'[INFO] [{marker}] Found GL context: "{route}".\n')
            if context == "conflicting":
                sys.stdout.write('[INFO] [GL] Found GL context: "wayland".\n')
            sys.stdout.flush()
        Path(ready).write_text("ready", encoding="ascii")
        sys.stdin.read()
        return
    child = subprocess.Popen(  # noqa: S603 - this checked fixture only.
        [sys.executable, "-I", __file__, "child", context, ready],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        output, error = child.communicate(input=sys.stdin.buffer.read(), timeout=5)
        sys.stdout.buffer.write(output)
        sys.stderr.buffer.write(error)
        sys.stdout.buffer.flush()
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=5)
    raise SystemExit(child.returncode)


if __name__ == "__main__":
    main()
