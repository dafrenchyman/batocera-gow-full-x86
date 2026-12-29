"""Exercise Wine-only Xbox360 commands and conservative catalog preservation."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from batocera_gow.runtime.emulators.xenia.install import command_asset, launcher_prefix
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.runtime.emulators.override_fixtures import (
    XENIA_OVERRIDE,
    file_identity,
    install_xenia,
)


def test_v44_installed_routes_preserve_stock_backend_choices(
    tmp_path: Path, pytestconfig: pytest.Config
) -> None:
    """Keep Edge native and all stock defaults while guarding only Wine commands."""
    selection = profile_selection("batocera-v44-v3")
    root = pytestconfig.rootpath / "build-assets/runtime"
    home = tmp_path / "home"
    home.mkdir()
    asset = command_asset(root, selection)
    assert install_xenia(home, asset) == "installed"
    installed = home / "userdata/system/configs/emulationstation" / XENIA_OVERRIDE
    original = ET.parse(  # noqa: S314 - Maintained original stock catalog.
        pytestconfig.rootpath / "tests/assets/media/stock-es_systems-v44.cfg"
    ).find("system[name='xbox360']/emulators")
    overlay = ET.parse(installed).find("system")  # noqa: S314 - Owned fixture.
    assert original is not None
    assert overlay is not None
    assert overlay.find("command") is None
    emulators = overlay.find("emulators")
    assert emulators is not None
    for emulator_node in emulators:
        if emulator_node.get("name") in ("xenia", "xenia-canary"):
            assert emulator_node.attrib.pop("command").startswith(
                "/usr/bin/python3 /opt/gow-full-x86/xenia_launcher.py "
                "%CONTROLLERSCONFIG%"
            )
    assert ET.canonicalize(
        ET.tostring(emulators, encoding="unicode"), strip_text=True
    ) == (ET.canonicalize(ET.tostring(original, encoding="unicode"), strip_text=True))
    for emulator, prefix in (
        ("xenia", ["/usr/bin/python3", "/opt/gow-full-x86/xenia_launcher.py"]),
        ("xenia-canary", ["/usr/bin/python3", "/opt/gow-full-x86/xenia_launcher.py"]),
        ("xenia-edge", ["/usr/bin/batocera-launch"]),
    ):
        assert (
            launcher_prefix(
                installed=installed,
                asset=asset,
                selection=selection,
                emulator=emulator,
                core=emulator,
            )
            == prefix
        )
    identity = file_identity(installed)
    assert install_xenia(home, asset) == "already-installed"
    assert file_identity(installed) == identity


@pytest.mark.parametrize(
    "customization",
    [
        "<command>user-system</command>",
        (
            '<emulators><emulator name="custom"><cores><core>mine</core>'
            "</cores></emulator></emulators>"
        ),
        '<emulators><emulator name="xenia" command="custom"/></emulators>',
        (
            '<emulators><emulator name="xenia"><cores>'
            '<core command="custom">xenia</core></cores></emulator></emulators>'
        ),
    ],
)
@pytest.mark.parametrize("already_installed", [False, True])
def test_v44_user_catalog_subtrees_are_preserved(
    tmp_path: Path,
    pytestconfig: pytest.Config,
    customization: str,
    *,
    already_installed: bool,
) -> None:
    """No command or emulator-list override may silently replace a user's list."""
    selection = profile_selection("batocera-v44-v3")
    asset = command_asset(pytestconfig.rootpath / "build-assets/runtime", selection)
    home = tmp_path / "home"
    directory = home / "userdata/system/configs/emulationstation"
    directory.mkdir(parents=True)
    installed = directory / XENIA_OVERRIDE
    if already_installed:
        assert install_xenia(home, asset) == "installed"
    user = directory / "es_systems_user.cfg"
    contents = (
        "<systemList><system><name>xbox360</name>"
        + customization
        + "</system></systemList>"
    )
    user.write_text(contents, encoding="utf-8")
    identity = file_identity(user)
    assert install_xenia(home, asset) == "preserved-conflicting-xbox360-command"
    assert user.read_text(encoding="utf-8") == contents
    assert file_identity(user) == identity
    assert installed.exists() is already_installed
    if already_installed:
        with pytest.raises(RuntimeError, match="modified or conflicting"):
            launcher_prefix(
                installed=installed,
                asset=asset,
                selection=selection,
                emulator="xenia-canary",
                core="xenia-canary",
            )


def test_legacy_xbox360_asset_and_command_remain_supported(
    tmp_path: Path, pytestconfig: pytest.Config
) -> None:
    """The same helper retains the existing43.1 system-level guard route."""
    selection = profile_selection("batocera-v43.1-generic")
    root = pytestconfig.rootpath / "build-assets/runtime"
    asset = command_asset(root, selection)
    assert asset.name == "es_systems_gow_xenia.cfg"
    home = tmp_path / "home"
    home.mkdir()
    assert install_xenia(home, asset) == "installed"
    assert launcher_prefix(
        installed=home / "userdata/system/configs/emulationstation" / XENIA_OVERRIDE,
        asset=asset,
        selection=selection,
        emulator="xenia-canary",
        core="xenia-canary",
    ) == ["/usr/bin/python3", "/opt/gow-full-x86/xenia_launcher.py"]


@pytest.mark.parametrize(
    ("emulator", "core", "message"),
    [
        ("missing", "xenia", "Selected Xbox360 emulator is absent"),
        ("xenia", "missing", "Selected Xbox360 core is absent"),
    ],
)
def test_selected_backend_must_exist_in_installed_v44_catalog(
    tmp_path: Path,
    pytestconfig: pytest.Config,
    emulator: str,
    core: str,
    message: str,
) -> None:
    """A direct receipt cannot claim a different or fabricated stock backend."""
    selection = profile_selection("batocera-v44-v3")
    asset = command_asset(pytestconfig.rootpath / "build-assets/runtime", selection)
    home = tmp_path / "home"
    home.mkdir()
    assert install_xenia(home, asset) == "installed"
    with pytest.raises(RuntimeError, match=message):
        launcher_prefix(
            installed=home
            / "userdata/system/configs/emulationstation"
            / XENIA_OVERRIDE,
            asset=asset,
            selection=selection,
            emulator=emulator,
            core=core,
        )


def test_core_command_precedence_is_not_replaced_by_emulator_command(
    tmp_path: Path, pytestconfig: pytest.Config
) -> None:
    """The core command takes priority, exactly as inspected in stock ES."""
    selection = profile_selection("batocera-v44-v3")
    source = command_asset(pytestconfig.rootpath / "build-assets/runtime", selection)
    tree = ET.parse(source)  # noqa: S314 - Trusted packaged reference.
    emulator = tree.find("system/emulators/emulator[@name='xenia-canary']")
    assert emulator is not None
    core = emulator.find("cores/core")
    assert core is not None
    core.set("command", emulator.attrib["command"])
    emulator.set("command", "must-not-be-selected")
    asset = tmp_path / "reference.cfg"
    tree.write(asset, encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    assert install_xenia(home, asset) == "installed"
    assert launcher_prefix(
        installed=home / "userdata/system/configs/emulationstation" / XENIA_OVERRIDE,
        asset=asset,
        selection=selection,
        emulator="xenia-canary",
        core="xenia-canary",
    ) == ["/usr/bin/python3", "/opt/gow-full-x86/xenia_launcher.py"]
