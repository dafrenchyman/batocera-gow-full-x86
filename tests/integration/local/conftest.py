"""Group retained local integration diagnostics by the producing pytest test."""

import os
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

import pytest

LOCAL_TESTS = Path(__file__).parent


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item: pytest.Item) -> Iterator[None]:
    """Route diagnostics for setup, the test body, and teardown together."""
    root = os.environ.get("BATOCERA_GOW_TEST_DIAGNOSTICS")
    if not root or not item.path.is_relative_to(LOCAL_TESTS):
        yield
        return

    module = item.path.relative_to(LOCAL_TESTS).with_suffix("")
    _, _, name = item.nodeid.partition("::")
    output = Path(root) / module / quote(name, safe="[]")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("BATOCERA_GOW_OUTPUT", str(output))
        yield
