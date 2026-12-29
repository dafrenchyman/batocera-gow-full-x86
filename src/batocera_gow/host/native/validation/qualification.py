"""Effect-free projection of admitted native qualification observations."""

from batocera_gow.common.records import number, record, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.validation.exit import MIN_EMULATOR_LIVE_SECONDS
from batocera_gow.host.qualification.signatures import NativeObservations


def qualification_observations(case: NativeCase) -> NativeObservations:
    """Summarize validated native assertions and both independent cleanup gates.

    The caller must admit the final collected probe before using this projection.
    Device consumption is backend-specific: SDL/SDL3 observations are actual
    consumption, not an inferred RetroArch final-keyboard check.
    """
    probe = record(case.report)
    transition = record(probe.get("transition"))
    display = record(transition.get("stock_launch_display"))
    chord = record(probe.get("chord"))
    consumption = record(probe.get("native_device_consumption"))
    renderer = record(probe.get("renderer") or {})
    probe_cleanup = record(probe.get("cleanup"))
    return NativeObservations(
        stock_launch_display=(
            display.get("rendered_content") is True and display.get("live") is True
        ),
        live_before_chord=number(transition.get("live_before_chord_seconds"))
        >= MIN_EMULATOR_LIVE_SECONDS,
        native_guide_start=(
            transition.get("native_guide_start") is True
            and chord.get("pressed") is True
            and chord.get("released") is True
        ),
        same_emulator_exited=transition.get("same_emulator_exited") is True,
        launcher_completed=(
            type(transition.get("launcher_code")) is int
            and transition.get("launcher_code") == 0
        ),
        native_device_consumed=(
            consumption.get("status") == "passed" if consumption else None
        ),
        stock_integrity=record(probe.get("stock_integrity")).get("unchanged") is True,
        evidence_retained=bool(case.captures) and not case.errors,
        cleanup_complete=(
            probe_cleanup.get("status") == "passed"
            and probe_cleanup.get("forced_emulator_teardown") is False
            and transition.get("forced_teardown") is False
            and case.cleanup.get("status") == "passed"
            and all(
                case.cleanup.get(key) is True
                for key in ("lobby_absent", "container_absent", "state_removed")
            )
        ),
        renderer_selected=(
            text(renderer["selected"]) if renderer.get("selected") is not None else None
        ),
        renderer_active=(
            text(renderer["active"]) if renderer.get("active") is not None else None
        ),
    )
