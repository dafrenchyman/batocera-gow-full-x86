"""Observe a real selected startup exec without a compositor or legacy worker."""

import importlib.abc
import importlib.machinery
import json
import os
import sys
from pathlib import Path
from types import ModuleType

from batocera_gow.runtime.project_debug import debug_value
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.session import startup


class NoLegacyIntegration(importlib.abc.MetaPathFinder):
    """Refuse loading the unselected integration rather than mocking its result."""

    def find_spec(
        self,
        fullname: str,
        path: object = None,
        target: ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        """Native selection must exec without importing or starting legacy policy."""
        del path, target
        if fullname == "batocera_gow.runtime.input.legacy":
            message = "native startup imported the legacy integration"
            raise AssertionError(message)
        return None


if __name__ == "__main__":
    os.environ["GOW_DEBUG"] = debug_value(os.environ)
    sys.meta_path.insert(0, NoLegacyIntegration())
    sys.stdout.write(json.dumps({"before_exec_pid": os.getpid()}) + "\n")
    sys.stdout.flush()
    raise SystemExit(
        startup.launch(
            [
                sys.executable,
                str(Path(__file__).with_name("native_stdin_consumer.py")),
                "application",
                sys.argv[1],
                "37",
            ],
            (1000, 1000),
            profile_selection("batocera-v44-v3"),
        )
    )
