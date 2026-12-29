"""Preserve native frontend keyboard configuration contracts."""

from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.frontend.keyboard_configuration import (
    inspect_keyboard_configuration,
)
from batocera_gow.runtime.input.admission import DiagnosticError


@pytest.mark.parametrize(
    ("user_xml", "expected", "error"),
    [
        (None, "stock", None),
        ("<inputList/>", "stock", None),
        (
            (
                '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
                'deviceGUID="-1"><input name="start" type="key" id="32" value="1"/>'
                "</inputConfig></inputList>"
            ),
            "userdata",
            None,
        ),
        (
            (
                '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
                'deviceGUID="-1"><input name="start" type="key" id="13" value="1"/>'
                "</inputConfig></inputList>"
            ),
            None,
            "SPACE",
        ),
        (
            (
                '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
                'deviceGUID="-1"/></inputList>'
            ),
            None,
            "SPACE",
        ),
        ("<inputList>", None, "XML"),
    ],
)
def test_effective_keyboard_selection_preserves_and_refuses_user_bindings(
    tmp_path: Path, user_xml: str | None, expected: str | None, error: str | None
) -> None:
    """User keyboard policy wins without a rewrite or an alternative diagnostic key."""
    stock = tmp_path / "stock.xml"
    stock.write_text(
        '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
        'deviceGUID="-1"><input name="start" type="key" id="32" value="1"/>'
        "</inputConfig></inputList>"
    )
    user = tmp_path / "user.xml"
    if user_xml is not None:
        user.write_text(user_xml)
    before = {path: path.read_bytes() for path in tmp_path.iterdir()}
    if error is not None:
        with pytest.raises(DiagnosticError, match=error):
            inspect_keyboard_configuration(user=user, stock=stock)
    else:
        result = inspect_keyboard_configuration(user=user, stock=stock)
        assert result["selected"] == expected
        assert result["start"] == {"type": "key", "id": 32, "value": 1}
    assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_keyboard_config_symlink_refuses_without_reading_or_rewriting_target(
    tmp_path: Path,
) -> None:
    """A redirected userdata configuration is not evidence of a selected binding."""
    stock = tmp_path / "stock.xml"
    stock.write_text("<inputList/>")
    target = tmp_path / "foreign.xml"
    target.write_bytes(b"preserve")
    user = tmp_path / "user.xml"
    user.symlink_to(target)
    with pytest.raises(OSError, match="Too many levels"):
        inspect_keyboard_configuration(user=user, stock=stock)
    assert target.read_bytes() == b"preserve"
