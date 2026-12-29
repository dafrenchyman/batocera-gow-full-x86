"""Inspect argv-selected RetroArch timing without supplying or rewriting policy.

Stock Libretro.configure resolves Batocera's game/folder/system/global policy
before writing retroarchcustom.cfg. Reading that output avoids reimplementing
stock resolution. Explicit configfiles bypass generation, and appendconfigs
can replace its values. This module reports that selected stack only, not live
core overrides, menu changes, native refresh discovery or measured cadence.

Startup's timing_default module separately maintains the approved owned global
default. Inspection here remains read-only and does not enforce user overrides.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path


@dataclass(frozen=True)
class TimingInspection:
    """Selected configuration timing, its provenance and inspection limitations.

    A missing configured_refresh means the selected stack cannot establish a
    numeric rate. It never substitutes RetroArch's ordinary Linux default 60.
    generated_config_selected identifies the main config route, not whether
    a later appendconfig still agrees. problems prevents an agreement claim
    when any selected file or configuration route was not understood.
    """

    producer_refresh: int
    generated_config_selected: bool
    config_files: tuple[Path, ...]
    configured_refresh: Decimal | None
    refresh_source: Path | None
    problems: tuple[str, ...]

    @property
    def agrees(self) -> bool:
        """Whether the fully inspected argv-selected stack matches producer Hz."""
        return not self.problems and self.configured_refresh == self.producer_refresh


def _selected_paths(argv: Sequence[str]) -> tuple[str | None, list[str], list[str]]:
    """Extract the unambiguous stock config/appendconfig command forms."""
    configs: list[str] = []
    appends: list[str] = []
    problems: list[str] = []
    arguments = iter(argv[1:])
    for argument in arguments:
        if argument == "--":
            break
        option, separator, inline = argument.partition("=")
        if option not in {"-c", "--config", "--appendconfig"}:
            if argument.startswith("-c") and not argument.startswith("--"):
                problems.append("Unsupported compact config argument")
            continue
        value = inline if separator else next(arguments, "")
        if not value:
            problems.append(f"Missing value for {option}")
        elif option == "--appendconfig":
            appends.append(value)
        else:
            configs.append(value)
    if len(configs) != 1:
        problems.append("Expected exactly one explicit main config")
    if len(appends) > 1:
        problems.append("Repeated appendconfig arguments are unsupported")
    paths = appends[0].split("|") if len(appends) == 1 else []
    if any(not path for path in paths):
        problems.append("Empty appendconfig path is unsupported")
    return configs[0] if len(configs) == 1 else None, paths, problems


def _configured_value(
    path: Path, *, key: str = "video_refresh_rate"
) -> tuple[str | None, list[str]]:
    """Read the first selected entry, matching RetroArch's within-file priority."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None, [f"Cannot read selected config: {path}"]
    value: str | None = None
    problems: list[str] = []
    for line in text.splitlines():
        # RetroArch recognizes directives only when '#' is the first byte.
        if line.startswith("#include "):
            problems.append(f"Unsupported config include: {path}")
        match = re.match(rf'^\s*{re.escape(key)}\s+=\s*(?:"([^"]*)|([^\s#]*))', line)
        if match is not None and value is None:
            value = match[1] if match[1] is not None else match[2]
    return value, problems


def _numeric_refresh(raw: str | None) -> tuple[Decimal | None, list[str]]:
    """Interpret one effective configured value without replacing user policy."""
    if raw is None:
        return None, ["No explicit video_refresh_rate in selected configs"]
    if (
        re.fullmatch(
            r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?",
            raw,
        )
        is None
    ):
        return None, ["Selected video_refresh_rate is not numeric"]
    try:
        rate = Decimal(raw)
    except InvalidOperation:
        return None, ["Selected video_refresh_rate exceeds numeric range"]
    if rate <= 0:
        return None, ["Selected video_refresh_rate is not finite positive Hz"]
    return rate, []


def inspect_retroarch_hotkey_delay(*, argv: Sequence[str], cwd: Path) -> int:
    """Read the selected frame policy, including stock's five-frame default."""
    if not cwd.is_absolute():
        message = "RetroArch working directory must be absolute"
        raise ValueError(message)
    main, appends, problems = _selected_paths(argv)
    raw = "5"
    for selected in [main, *appends] if main is not None else appends:
        path = Path(selected)
        value, file_problems = _configured_value(
            path if path.is_absolute() else cwd / path, key="input_hotkey_block_delay"
        )
        problems.extend(file_problems)
        if value is not None:
            raw = value
    if problems or re.fullmatch(r"[0-9]+", raw) is None:
        message = "Selected RetroArch hotkey frame policy cannot be established"
        raise ValueError(message)
    return int(raw)


def inspect_retroarch_timing(
    *,
    argv: Sequence[str],
    producer_refresh: int,
    generated_config: Path,
    resolved_configfile: str | None,
    cwd: Path,
) -> TimingInspection:
    """Read timing from the actual main config and ordered appendconfig files.

    Args:
        argv: Actual RetroArch argv including executable, not a shell string.
        producer_refresh: Validated actual producer nominal rate in integer Hz.
        generated_config: Stock generator's expected retroarchcustom.cfg path.
        resolved_configfile: Actual stock-resolved configfile setting, or None
            for the generated branch. Argv path equality alone cannot prove
            generation because a user may explicitly select that same file.
        cwd: Actual process working directory for relative argv config paths.

    Returns:
        Read-only inspection of the argv-selected stack. Later append files
        win; within each file the first matching setting wins, as in the pinned
        RetroArch config parser. Explicit configfiles are inspected but never
        described as receiving the generated default. Missing files, includes,
        ambiguous command forms and nonnumeric rates prevent agreement claims.
        Live automatic core/content overrides are outside this inspection.

    Raises:
        ValueError: If producer Hz is not a positive integer or cwd is relative.
    """
    if type(producer_refresh) is not int or producer_refresh <= 0:
        message = "Producer refresh must be a positive integer"
        raise ValueError(message)
    if not cwd.is_absolute():
        message = "RetroArch working directory must be absolute"
        raise ValueError(message)
    main, appends, problems = _selected_paths(argv)
    selected = [main, *appends] if main is not None else appends
    paths = tuple(
        Path(path) if Path(path).is_absolute() else cwd / path for path in selected
    )
    expected_main = (
        generated_config if resolved_configfile is None else Path(resolved_configfile)
    )
    if not expected_main.is_absolute():
        expected_main = cwd / expected_main
    main_matches = main is not None and paths[0] == expected_main
    if main is not None and not main_matches:
        problems.append("Main config disagrees with stock-resolved configfile route")
    generated_selected = resolved_configfile is None and main_matches
    raw: str | None = None
    source: Path | None = None
    for path in paths:
        value, file_problems = _configured_value(path)
        problems.extend(file_problems)
        if value is not None:
            raw, source = value, path
    rate, numeric_problems = _numeric_refresh(raw)
    problems.extend(numeric_problems)
    # An unreadable file/include may replace an otherwise known value. Do not
    # expose a partial value as the effective selected configuration rate.
    if problems:
        rate = None
    return TimingInspection(
        producer_refresh=producer_refresh,
        generated_config_selected=generated_selected,
        config_files=paths,
        configured_refresh=rate,
        refresh_source=source,
        problems=tuple(problems),
    )
