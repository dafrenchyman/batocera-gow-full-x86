"""Own the unchanged stock native frontend and its optional observation child."""

import sys
from collections.abc import Mapping

from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.session.process import ProcessSupervisor


class NativeFrontend(ProcessSupervisor):
    """Let the unchanged stock standalone script own its restart/display policy."""

    def run(self, env: Mapping[str, str]) -> int:
        """Own both stock frontend and its optional app-UID observation child."""
        self.install_signals()
        try:
            if env.get("GOW_NATIVE_RESULTS"):
                self.spawn(
                    [sys.executable, str(RUNTIME_ROOT / "native_frontend.py")], env
                )
            return self.run_child(["/usr/bin/emulationstation-standalone"], env)
        finally:
            self.close()
