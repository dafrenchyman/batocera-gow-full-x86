"""Separate shareable summaries from bounded original private probe evidence."""

import re

from batocera_gow.common.records import record, sequence

_XEMU_CONFIG_PATH = "/userdata/system/configs/xemu/xemu.toml"


def sanitize(value: object, *, media: bool = False) -> object:
    """Discard sensitive logs and private media references before publication."""
    forbidden = re.compile(
        r"(?i)(authorization|bearer\s|access[_ -]?token|password|pairing|"
        r"aes[_ -]?(?:key|iv)|client[_ -]?secret|private[_ -]?key|"
        r"gh[pousr]_[A-Za-z0-9]+|BEGIN .*PRIVATE KEY)"
    )
    if media and not isinstance(value, dict):
        return (
            value
            if isinstance(value, str) and re.fullmatch(r"[a-f0-9]{32}", value)
            else None
        )
    if isinstance(value, str):
        return "\n".join(
            "[redacted sensitive log line]" if forbidden.search(line) else line
            for line in value.splitlines()
        )
    if isinstance(value, dict):
        return {
            str(k): sanitize(v, media=str(k) == "media")
            for k, v in value.items()
            if not forbidden.search(str(k))
            and str(k) not in ("environment", "wrapper", "token")
            and (
                str(k) != "argv"
                or (
                    value.get("injection_kind") == "stock43-send-helper-source"
                    and v
                    == ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"]
                )
            )
            and not (str(k) == "arguments" and value.get("event") == "gameStop")
            and (
                not (
                    (media and str(k) == "identity")
                    or str(k) in ("media_identity", "dvd_identity")
                )
                or (isinstance(v, str) and re.fullmatch(r"[a-f0-9]{32}", v))
            )
        }
    if isinstance(value, list):
        return [sanitize(v) for v in value]
    return value


def _mrboom_probe_evidence(
    probe: dict[str, object],
    retained: dict[str, object],
) -> dict[str, object]:
    """Retain fixed nonsecret stock receipts, including malformed failure history.

    Complete fixed-route receipts stay private for independently replayed cases.
    Summary reports remain sanitized and the independent root artifact is separate.
    """
    for key in (
        "legacy_default_context",
        "legacy_stock_completion",
        "legacy_reset_helper",
        "first_use_operation",
        "backend_identity",
    ):
        if isinstance(probe.get(key), dict):
            retained[key] = probe[key]
    transition = probe.get("transition")
    if isinstance(transition, dict):
        interaction = transition.get("interaction")
        if isinstance(interaction, dict) and isinstance(
            interaction.get("hook_receipt"), dict
        ):
            retained_transition = record(retained["transition"])
            retained_interaction = record(retained_transition["interaction"])
            retained_interaction["hook_receipt"] = interaction["hook_receipt"]
            retained_transition["interaction"] = retained_interaction
            retained["transition"] = retained_transition
    completion = probe.get("stock_completion")
    if isinstance(completion, dict) and isinstance(
        completion.get("hook_receipt"), dict
    ):
        retained_completion = record(retained["stock_completion"])
        retained_completion["hook_receipt"] = completion["hook_receipt"]
        retained["stock_completion"] = retained_completion
    consumption = probe.get("native_device_consumption")
    if isinstance(consumption, dict) and isinstance(
        consumption.get("final_route"), dict
    ):
        retained_consumption = record(retained["native_device_consumption"])
        retained_consumption["final_route"] = consumption["final_route"]
        retained["native_device_consumption"] = retained_consumption
    if isinstance(probe.get("menu_chords"), list):
        retained["menu_chords"] = probe["menu_chords"]
    chord = probe.get("chord")
    if isinstance(chord, dict) and isinstance(chord.get("ordinary_forwarding"), dict):
        retained_chord = record(retained["chord"])
        retained_chord["ordinary_forwarding"] = chord["ordinary_forwarding"]
        retained["chord"] = retained_chord
    return retained


def _xenia_session_evidence(probe: dict[str, object]) -> list[object]:
    """Retain each session's private fixed-route proof without adding metadata."""
    sessions: list[object] = []
    for value in sequence(probe.get("xenia_sessions")):
        original = record(value)
        session = selected_probe_evidence({**original, "backend": "xenia-session"})
        if "backend" in original:
            session["backend"] = original["backend"]
        else:
            session.pop("backend", None)
        sessions.append(_mrboom_probe_evidence(original, session))
    return sessions


def _selected_consumer_environment(
    environment: dict[str, object], backend: object
) -> dict[str, object]:
    """Keep only validated nonsecret values from the selected stock environment."""
    selected: dict[str, object] = {}
    guid = environment.get("sdl_mapping_guid")
    if isinstance(guid, str) and re.fullmatch(r"[a-f0-9]{32}", guid):
        selected["sdl_mapping_guid"] = guid
    consumed = environment.get("suite_mapping_consumed")
    if type(consumed) is bool:
        selected["suite_mapping_consumed"] = consumed
    if backend in ("xenia-canary", "xenia-session"):
        selected.update(
            {
                key: expected
                for key, expected in (
                    ("WINEPREFIX", "/userdata/system/wine-bottles/xbox360"),
                    ("WINEARCH", "win64"),
                    ("SDL_JOYSTICK_HIDAPI", "0"),
                )
                if environment.get(key) == expected
            }
        )
    for key, expected in (
        ("XDG_CONFIG_HOME", "/userdata/system/configs"),
        ("SDL_JOYSTICK_HIDAPI", "0")
        if backend == "duckstation"
        else ("LC_NUMERIC", "C"),
    ):
        if environment.get(key) == expected:
            selected[key] = environment[key]
    return selected


def selected_probe_evidence(probe: dict[str, object]) -> dict[str, object]:
    """Retain complete selected consumer proof without arbitrary environment data.

    The summary sanitizer stays deliberately lossy. Only the final emulator-probe
    capture retains the fixed, nonsecret SDL observations required by the native
    validators. Invalid values are omitted, never replaced with expected values.
    Failed producers may not have session data; preserve their original failure.
    Missing observations therefore still fail validation on replay.
    """
    retained = record(sanitize(probe))
    if probe.get("system") == "mrboom" and probe.get("backend") == "libretro":
        return _mrboom_probe_evidence(probe, retained)
    if probe.get("backend") in ("duckstation", "xemu", "xenia-canary"):
        # Complete route/chord observations stay in owner-only case evidence.
        # Public summary serialization still applies the normal sanitizer.
        retained = _mrboom_probe_evidence(probe, retained)
        if probe.get("backend") == "xenia-canary" and (
            probe.get("status") == "passed"
            or isinstance(probe.get("xenia_sessions"), list)
        ):
            retained["xenia_sessions"] = _xenia_session_evidence(probe)
    consumption = probe.get("native_device_consumption")
    if not isinstance(consumption, dict):
        return retained
    environment = consumption.get("environment")
    backend = probe.get("backend")
    if not isinstance(environment, dict) or backend not in (
        "duckstation",
        "xemu",
        "xenia-canary",
        "xenia-session",
    ):
        return retained
    selected = _selected_consumer_environment(environment, backend)
    retained_consumption = record(retained["native_device_consumption"])
    retained_consumption["environment"] = selected
    retained["native_device_consumption"] = retained_consumption
    return retained


def _retain_xemu_config_paths(
    probe: dict[str, object], retained: dict[str, object]
) -> None:
    """Preserve only the original fixed path in the two Xbox proof fields."""
    for section, key in (
        ("disposable_state", "config"),
        ("native_device_consumption", "config_path"),
    ):
        original, projected = probe.get(section), retained.get(section)
        if not isinstance(original, dict) or not isinstance(projected, dict):
            continue
        observed = original.get(key)
        if observed == _XEMU_CONFIG_PATH:
            projected[key] = observed
        else:
            projected.pop(key, None)


def private_probe_evidence(probe: dict[str, object]) -> dict[str, object]:
    """Project private structured proof while retaining original error causes."""
    retained = selected_probe_evidence(probe)

    def project(value: object, parent: str = "") -> object:
        if isinstance(value, list):
            return [project(item, parent) for item in value]
        if not isinstance(value, dict):
            return value
        if parent == "environment":
            return value
        return {
            str(key): project(item, str(key))
            for key, item in value.items()
            if not (
                re.search(
                    r"(?i)(?:^|_)(?:env(?:iron(?:ment)?)?|config(?:uration)?|settings)(?:$|_)",
                    str(key),
                )
                and not isinstance(item, (bool, int, float))
                and not (key == "environment" and parent == "native_device_consumption")
            )
        }

    for key in (
        "errors",
        "original_failure",
        "diagnostic_failures",
        "cleanup_failures",
    ):
        if key in probe:
            retained[key] = probe[key]
    retained = record(project(retained))
    if probe.get("system") == "mrboom" and probe.get("backend") == "libretro":
        # This disposable launch selects the generated config with no appends.
        # Admit the original ordered stack, never arbitrary configuration paths.
        timing = probe.get("session_timing")
        inspection = timing.get("inspection") if isinstance(timing, dict) else None
        expected = ["/userdata/system/configs/retroarch/retroarchcustom.cfg"]
        if isinstance(inspection, dict) and inspection.get("config_files") == expected:
            retained_timing = record(retained["session_timing"])
            retained_inspection = record(retained_timing["inspection"])
            retained_inspection["config_files"] = inspection["config_files"]
            retained_timing["inspection"] = retained_inspection
            retained["session_timing"] = retained_timing
    elif probe.get("system") == "xbox" and probe.get("backend") == "xemu":
        _retain_xemu_config_paths(probe, retained)
    return retained
