"""Exercise probe decisions with owned files, sockets and display transcripts.

Injected event transcripts do not qualify stock evmapy, X11 or native devices.
"""

import json

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    context as context_commands,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    probe as probe_owner,
)


@pytest.mark.parametrize("state", ["same", "edited", "replaced"])
def test_context_ownership_checks_bytes_and_inode_before_restoration(
    scratch_probe: probe_owner.Probe, state: str
) -> None:
    """Reject foreign context changes without invoking stock commands."""
    context = context_commands.CONTEXT
    original = b'{"name":"trial","keys":{"exit":"KEY_F12"}}'
    context.write_bytes(original)
    scratch_probe.remember_context("trial", {"exit": "KEY_F12"})
    if state == "edited":
        context.write_bytes(b'{"name":"foreign","keys":{}}')
    elif state == "replaced":
        context.rename(context.with_suffix(".old"))
        context.write_bytes(original)
    if state == "same":
        scratch_probe.require_context_ownership()
        assert context.read_bytes() == original
    else:
        with pytest.raises(evidence.ProbeError, match="changed outside"):
            scratch_probe.require_context_ownership()


@pytest.mark.parametrize(
    "keys",
    [
        {"menu": ["BTN_MOUSE"], "exit": ["KEY_LEFTCTRL", "KEY_F12"]},
        {"menu": ["BTN_LEFT"], "exit": ["KEY_LEFTCTRL", "KEY_F12"]},
    ],
)
def test_stock_key_aliases_preserve_order_and_pin_exact_file_bytes(
    scratch_probe: probe_owner.Probe, keys: dict[str, str | list[str]]
) -> None:
    """Accept equivalent event codes without rewriting the stock-owned spelling."""
    context = context_commands.CONTEXT
    saved = json.dumps({"name": "trial", "keys": keys}).encode()
    context.write_bytes(saved)
    identity = evidence.file_identity(context)
    scratch_probe.remember_context(
        "trial", {"menu": ["BTN_LEFT"], "exit": ["KEY_LEFTCTRL", "KEY_F12"]}
    )
    scratch_probe.require_context_ownership()
    assert context.read_bytes() == saved
    assert evidence.file_identity(context) == identity
    context.write_bytes(saved + b"\n")
    with pytest.raises(evidence.ProbeError, match="changed outside"):
        scratch_probe.require_context_ownership()


@pytest.mark.parametrize(
    ("name", "keys"),
    [
        ("foreign", {"menu": ["BTN_MOUSE"], "exit": ["KEY_LEFTCTRL", "KEY_F12"]}),
        ("trial", {"menu": ["BTN_MOUSE"], "exit": ["KEY_F12", "KEY_LEFTCTRL"]}),
        ("trial", {"menu": ["BTN_MOUSE"], "exit": ["KEY_LEFTCTRL", "KEY_F9"]}),
        ("trial", {"menu": "BTN_MOUSE", "exit": ["KEY_LEFTCTRL", "KEY_F12"]}),
        ("trial", {"menu": ["BTN_MOUSE"]}),
        (
            "trial",
            {
                "menu": ["BTN_MOUSE"],
                "exit": ["KEY_LEFTCTRL", "KEY_F12"],
                "command": "printf foreign",
            },
        ),
        ("trial", {"menu": ["UNKNOWN_EVENT"], "exit": ["KEY_LEFTCTRL", "KEY_F12"]}),
        ("trial", {"menu": [272], "exit": ["KEY_LEFTCTRL", "KEY_F12"]}),
    ],
)
def test_different_stock_context_shortcuts_are_never_claimed(
    scratch_probe: probe_owner.Probe, name: str, keys: dict[str, object]
) -> None:
    """Alias handling must not admit changed actions, order, types or commands."""
    context = context_commands.CONTEXT
    saved = json.dumps({"name": name, "keys": keys}).encode()
    context.write_bytes(saved)
    with pytest.raises(evidence.ProbeError):
        scratch_probe.remember_context(
            "trial", {"menu": ["BTN_LEFT"], "exit": ["KEY_LEFTCTRL", "KEY_F12"]}
        )
    assert scratch_probe.context_identity is None
    assert scratch_probe.context_bytes is None
    assert context.read_bytes() == saved


@pytest.mark.parametrize(
    ("requested", "saved", "accepted"),
    [
        ("BTN_LEFT", "BTN_LEFT", True),
        ("BTN_LEFT", "BTN_MOUSE", False),
        ("KEY_F12", "KEY_F12", True),
        ("KEY_F12", ["KEY_F12"], False),
        (["KEY_F12"], "KEY_F12", False),
    ],
)
def test_scalar_commands_and_event_sequences_keep_stock_distinctions(
    scratch_probe: probe_owner.Probe,
    requested: str | list[str],
    saved: str | list[str],
    *,
    accepted: bool,
) -> None:
    """Only KEY_ scalar names are events; other strings are exact commands."""
    context_commands.CONTEXT.write_text(
        json.dumps({"name": "trial", "keys": {"exit": saved}}), encoding="utf-8"
    )
    if accepted:
        scratch_probe.remember_context("trial", {"exit": requested})
        scratch_probe.require_context_ownership()
    else:
        with pytest.raises(evidence.ProbeError):
            scratch_probe.remember_context("trial", {"exit": requested})
