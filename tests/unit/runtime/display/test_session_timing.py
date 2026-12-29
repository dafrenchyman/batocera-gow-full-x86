"""Inspect the actual RetroArch command/config stack without changing user policy."""

from decimal import Decimal
from pathlib import Path

import pytest

from batocera_gow.runtime.display.session_timing import inspect_retroarch_timing


def test_generated_configuration_exposes_numeric_producer_agreement(
    tmp_path: Path,
) -> None:
    """Inspect a generated 120 setting rather than assume the menu's default 60."""
    generated = tmp_path / "retroarchcustom.cfg"
    generated.write_text('video_refresh_rate = "120"\n', encoding="utf-8")

    result = inspect_retroarch_timing(
        argv=("retroarch", "-L", "mrboom.so", "--config", str(generated)),
        producer_refresh=120,
        resolved_configfile=None,
        generated_config=generated,
        cwd=tmp_path,
    )

    assert result.generated_config_selected
    assert result.configured_refresh == Decimal(120)
    assert result.refresh_source == generated
    assert result.agrees
    assert result.problems == ()


def test_later_appendconfig_wins_without_changing_any_file(tmp_path: Path) -> None:
    """A system/game/overlay stack can disagree with the generated default."""
    generated = tmp_path / "retroarchcustom.cfg"
    system = tmp_path / "snes.cfg"
    game = tmp_path / "game.cfg"
    overlay = tmp_path / "overlay.cfg"
    contents = {
        generated: 'video_refresh_rate = "120"\n',
        system: 'video_refresh_rate = "75"\n',
        game: 'video_refresh_rate = "90"\n',
        overlay: 'video_refresh_rate = "59.94"\n',
    }
    for path, text in contents.items():
        path.write_text(text, encoding="utf-8")

    result = inspect_retroarch_timing(
        argv=(
            "retroarch",
            "--config",
            str(generated),
            "--appendconfig",
            f"{system}|{game}|{overlay}",
        ),
        producer_refresh=120,
        resolved_configfile=None,
        generated_config=generated,
        cwd=tmp_path,
    )

    assert result.config_files == (generated, system, game, overlay)
    assert result.configured_refresh == Decimal("59.94")
    assert result.refresh_source == overlay
    assert not result.agrees
    assert result.problems == ()
    assert {path: path.read_text(encoding="utf-8") for path in contents} == contents


def test_explicit_configfile_bypasses_generated_default(tmp_path: Path) -> None:
    """An old explicit user config remains 60 in a fresh nominal120 session."""
    generated = tmp_path / "retroarchcustom.cfg"
    generated.write_text('video_refresh_rate = "120"\n', encoding="utf-8")
    explicit = tmp_path / "user.cfg"
    explicit.write_text('video_refresh_rate = "60"\n', encoding="utf-8")

    result = inspect_retroarch_timing(
        argv=("retroarch", "--config=user.cfg"),
        producer_refresh=120,
        resolved_configfile="user.cfg",
        generated_config=generated,
        cwd=tmp_path,
    )

    assert not result.generated_config_selected
    assert result.config_files == (explicit,)
    assert result.configured_refresh == Decimal(60)
    assert not result.agrees
    assert explicit.read_text(encoding="utf-8") == 'video_refresh_rate = "60"\n'


def test_first_within_file_entry_wins_and_unrelated_append_preserves_it(
    tmp_path: Path,
) -> None:
    """RetroArch's first-entry priority is not ConfigParser's last-entry rule."""
    generated = tmp_path / "retroarchcustom.cfg"
    generated.write_text(
        '# timing policy\nvideo_refresh_rate = "75" # user choice\n'
        'video_refresh_rate = "120"\n',
        encoding="utf-8",
    )
    extra = tmp_path / "game.cfg"
    extra.write_text('video_vsync = "true"\n', encoding="utf-8")

    result = inspect_retroarch_timing(
        argv=("retroarch", "-c", generated.name, "--appendconfig=game.cfg"),
        producer_refresh=120,
        resolved_configfile=None,
        generated_config=generated,
        cwd=tmp_path,
    )

    assert result.configured_refresh == Decimal(75)
    assert result.refresh_source == generated
    assert not result.agrees


def test_missing_refresh_does_not_infer_linux_default_agreement(tmp_path: Path) -> None:
    """The absence of a setting is not evidence that effective timing is 60."""
    generated = tmp_path / "retroarchcustom.cfg"
    generated.write_text('video_fullscreen = "true"\n', encoding="utf-8")

    result = inspect_retroarch_timing(
        argv=("retroarch", "--config", str(generated)),
        producer_refresh=60,
        resolved_configfile=None,
        generated_config=generated,
        cwd=tmp_path,
    )

    assert result.configured_refresh is None
    assert not result.agrees
    assert result.problems == ("No explicit video_refresh_rate in selected configs",)


def test_uninspected_include_cannot_claim_agreement(tmp_path: Path) -> None:
    """An include may win before a later literal matching the producer."""
    generated = tmp_path / "retroarchcustom.cfg"
    generated.write_text(
        '#include "user.cfg"\nvideo_refresh_rate = "120"\n', encoding="utf-8"
    )
    (tmp_path / "user.cfg").write_text('video_refresh_rate = "60"\n', encoding="utf-8")

    result = inspect_retroarch_timing(
        argv=("retroarch", "--config", str(generated)),
        producer_refresh=120,
        resolved_configfile=None,
        generated_config=generated,
        cwd=tmp_path,
    )

    assert result.configured_refresh is None
    assert not result.agrees
    assert result.problems == (f"Unsupported config include: {generated}",)


def test_unreadable_later_append_cannot_claim_partial_agreement(tmp_path: Path) -> None:
    """A missing selected file prevents reporting the earlier value as effective."""
    generated = tmp_path / "retroarchcustom.cfg"
    generated.write_text('video_refresh_rate = "120"\n', encoding="utf-8")
    absent = tmp_path / "missing.cfg"

    result = inspect_retroarch_timing(
        argv=("retroarch", "--config", str(generated), "--appendconfig", str(absent)),
        producer_refresh=120,
        resolved_configfile=None,
        generated_config=generated,
        cwd=tmp_path,
    )

    assert result.configured_refresh is None
    assert not result.agrees
    assert result.problems == (f"Cannot read selected config: {absent}",)


@pytest.mark.parametrize("raw", ["NaN", "Infinity", "0", "-1", "1_20", "auto", ""])
def test_invalid_rate_cannot_claim_producer_agreement(tmp_path: Path, raw: str) -> None:
    """Unsupported numeric text is reported rather than normalized into policy."""
    generated = tmp_path / "retroarchcustom.cfg"
    generated.write_text(f'video_refresh_rate = "{raw}"\n', encoding="utf-8")

    result = inspect_retroarch_timing(
        argv=("retroarch", "--config", str(generated)),
        producer_refresh=120,
        resolved_configfile=None,
        generated_config=generated,
        cwd=tmp_path,
    )

    assert result.configured_refresh is None
    assert not result.agrees
    assert result.problems


@pytest.mark.parametrize(
    "arguments",
    [
        (),
        ("--config",),
        ("--config", "custom.cfg", "-c", "other.cfg"),
        ("-ccustom.cfg",),
        ("--config", "custom.cfg", "--appendconfig"),
        ("--config", "custom.cfg", "--appendconfig", "|"),
        (
            "--config",
            "custom.cfg",
            "--appendconfig",
            "one.cfg",
            "--appendconfig",
            "two.cfg",
        ),
    ],
)
def test_ambiguous_or_missing_configuration_route_is_reported(
    tmp_path: Path, arguments: tuple[str, ...]
) -> None:
    """No fallback config is invented for argv outside the inspected stock route."""
    generated = tmp_path / "custom.cfg"
    generated.write_text('video_refresh_rate = "120"\n', encoding="utf-8")

    result = inspect_retroarch_timing(
        argv=("retroarch", *arguments),
        producer_refresh=120,
        resolved_configfile=None,
        generated_config=generated,
        cwd=tmp_path,
    )

    assert result.configured_refresh is None
    assert not result.agrees
    assert result.problems


@pytest.mark.parametrize("refresh", [0, -1])
def test_missing_producer_rate_is_not_replaced_with_sixty(
    tmp_path: Path, refresh: int
) -> None:
    """Producer validation remains mandatory even for read-only inspection."""
    with pytest.raises(ValueError, match="positive integer"):
        inspect_retroarch_timing(
            argv=("retroarch",),
            producer_refresh=refresh,
            resolved_configfile=None,
            generated_config=tmp_path / "retroarchcustom.cfg",
            cwd=tmp_path,
        )


def test_relative_working_directory_is_refused(tmp_path: Path) -> None:
    """Relative argv paths cannot silently resolve against the probe's own cwd."""
    with pytest.raises(ValueError, match="must be absolute"):
        inspect_retroarch_timing(
            argv=("retroarch",),
            producer_refresh=120,
            resolved_configfile=None,
            generated_config=tmp_path / "retroarchcustom.cfg",
            cwd=Path("relative"),
        )


def test_explicit_selection_of_generated_path_does_not_prove_generation(
    tmp_path: Path,
) -> None:
    """Only the resolved configfile policy distinguishes this bypass route."""
    generated = tmp_path / "retroarchcustom.cfg"
    generated.write_text('video_refresh_rate = "60"\n', encoding="utf-8")

    result = inspect_retroarch_timing(
        argv=("retroarch", "--config", str(generated)),
        producer_refresh=60,
        generated_config=generated,
        resolved_configfile=str(generated),
        cwd=tmp_path,
    )

    assert not result.generated_config_selected
    assert result.configured_refresh == Decimal(60)
    assert result.agrees


def test_selected_config_disagreement_with_stock_policy_is_reported(
    tmp_path: Path,
) -> None:
    """An unexpected config path cannot be attributed to normal generation."""
    generated = tmp_path / "retroarchcustom.cfg"
    unexpected = tmp_path / "other.cfg"
    unexpected.write_text('video_refresh_rate = "120"\n', encoding="utf-8")

    result = inspect_retroarch_timing(
        argv=("retroarch", "--config", str(unexpected)),
        producer_refresh=120,
        generated_config=generated,
        resolved_configfile=None,
        cwd=tmp_path,
    )

    assert not result.generated_config_selected
    assert result.configured_refresh is None
    assert not result.agrees
    assert result.problems == (
        "Main config disagrees with stock-resolved configfile route",
    )


def test_out_of_range_numeric_text_is_reported_without_crashing(tmp_path: Path) -> None:
    """Even syntactically numeric user text may exceed Decimal's exponent range."""
    generated = tmp_path / "retroarchcustom.cfg"
    generated.write_text(
        'video_refresh_rate = "1e999999999999999999999999999999999999"\n',
        encoding="utf-8",
    )

    result = inspect_retroarch_timing(
        argv=("retroarch", "--config", str(generated)),
        producer_refresh=120,
        generated_config=generated,
        resolved_configfile=None,
        cwd=tmp_path,
    )

    assert result.configured_refresh is None
    assert result.problems == ("Selected video_refresh_rate exceeds numeric range",)
    assert not result.agrees
