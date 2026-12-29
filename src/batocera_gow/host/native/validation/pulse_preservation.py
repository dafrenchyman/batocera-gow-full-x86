"""Ordered service preservation and independent Pulse case witnesses."""

from collections.abc import Mapping, Sequence
from itertools import pairwise
from pathlib import PurePosixPath

from batocera_gow.host.native.validation.audio_contracts import (
    AudioObservationError,
    PulseSample,
    audio_name,
    audio_object,
    audio_rows,
)
from batocera_gow.host.native.validation.pulse_discovery import (
    idle_default_pulse_sink,
    idle_pulse_format,
    pulse_module_arguments,
    require_wolf_health,
)
from batocera_gow.host.native.validation.pulse_routes import (
    owned_pulse_sink,
    require_inspected_pulse_route,
)
from batocera_gow.host.native.validation.pulse_views import (
    clocked_pulse_module,
    default_pulse_route,
    original_pulse_default,
    protected_pulse_view,
    pulse_equal,
    pulse_preservation_assessment,
)
from batocera_gow.host.native.validation.structured_preservation import structured_equal


def _separate_idle_fallback(raw: dict[str, object]) -> list[dict[str, object]]:
    """Separate only the singleton default that Pulse17 automatically loads."""
    info = audio_object(raw["info"])
    sinks, sources, modules, routes = (
        audio_rows(raw[key]) for key in ("sinks", "sources", "modules", "routes")
    )
    if (
        info.get("server_version") != "17.0"
        or len(sinks) != 1
        or len(sources) != 1
        or len(routes) != 1
        or routes[0] != default_pulse_route(info, routes[0].get("server"))
        or not idle_default_pulse_sink(
            sink=sinks[0], source=sources[0], modules=modules, information=info
        )
    ):
        return []
    sink, source = sinks[0], sources[0]
    module = clocked_pulse_module(sink=sink, source=source, modules=modules)
    if module is None or pulse_module_arguments(module) != {
        "sink_name": "auto_null",
        "sink_properties": 'device.description="Dummy Output"',
    }:
        return []
    raw.update(
        sinks=[], sources=[], modules=[row for row in modules if row is not module]
    )
    return [sink, source, module]


def _fallback_restored(
    before: list[dict[str, object]], after: list[dict[str, object]], *, replaced: bool
) -> bool:
    """Compare the restored idle fallback; only recreation can change its rate."""
    if not replaced:
        return structured_equal(
            left=before, right=after, path=(), unordered=frozenset()
        )
    for left, right, identity in zip(
        before, after, ("owner_module", "owner_module", "index"), strict=True
    ):
        if (identity in left) != (identity in right):
            return False
        left_view = {key: value for key, value in left.items() if key != identity}
        right_view = {key: value for key, value in right.items() if key != identity}
        if identity == "owner_module":
            # Discovery validated each reciprocal idle pair at its observed rate.
            # Keep sample encoding and channel count in the comparison.
            for view in (left_view, right_view):
                spec = idle_pulse_format(view)
                view["sample_specification"] = (spec["format"], spec["channels"])
        if not structured_equal(
            left=left_view, right=right_view, path=(), unordered=frozenset()
        ):
            return False
    return True


def _fallback_hop(
    raw: dict[str, object],
    previous: list[dict[str, object]],
    *,
    owned: bool,
    replaced: bool,
) -> tuple[list[dict[str, object]], bool, bool]:
    current = _separate_idle_fallback(raw)
    if current:
        return (
            current,
            False,
            not previous
            or _fallback_restored(before=previous, after=current, replaced=replaced),
        )
    # The owned pair must be the only replacement. Other modules and
    # default and app routes still participate in comparison.
    replacement = owned and not raw["sinks"] and not raw["sources"]
    return previous, replacement, not previous or replacement


def _service_views(
    samples: Sequence[tuple[str, dict[str, object]]],
    *,
    sink: str | None,
    default: dict[str, object] | None,
) -> tuple[
    list[tuple[dict[str, object], dict[str, object], dict[str, object], bool]], bool
]:
    """Validate ordered phases, retaining the protected and owned audio separately."""
    views: list[
        tuple[dict[str, object], dict[str, object], dict[str, object], bool]
    ] = []
    last_phase = -1
    phases = {
        "preflight": 0,
        "startup": 1,
        "scenario": 2,
        "withdrawal": 2,
        "cleanup": 3,
    }
    live, present, withdrawn, exiting = False, False, False, False
    fallback: list[dict[str, object]] = []
    fallback_replaced = False
    for phase, health in samples:
        order = phases.get(phase, -1)
        if order < 0 or order < last_phase:
            message = "Original Pulse lobby observations are out of phase order"
            raise AudioObservationError(message)
        last_phase = order
        require_wolf_health(health)
        view, owned, routed = protected_pulse_view(
            value=health.get("pulse_audio"),
            sink=sink,
            default=default,
            allow_unselected=phase in ("withdrawal", "cleanup"),
        )
        if owned and (phase == "preflight" or withdrawn):
            message = "Original Pulse lobby route existed outside its owned lifetime"
            raise AudioObservationError(message)
        if (phase == "withdrawal" and not live) or (
            (exiting or phase == "withdrawal") and routed
        ):
            message = "Original Pulse app route contradicts owned container exit"
            raise AudioObservationError(message)
        exiting = exiting or phase == "withdrawal"
        if routed and phase in ("startup", "scenario"):
            live = True
        if not owned and present:
            withdrawn = True
        raw = audio_object(view["raw"])
        fallback_unchanged = True
        if sink is not None and (not views or fallback):
            fallback, fallback_replaced, fallback_unchanged = _fallback_hop(
                raw=raw,
                previous=fallback,
                owned=bool(owned),
                replaced=fallback_replaced,
            )
        view["raw"] = raw
        present = bool(owned)
        other = {key: value for key, value in health.items() if key != "pulse_audio"}
        views.append((view, owned, other, fallback_unchanged))
    return views, live


def assess_service_preservation(
    samples: Sequence[tuple[str, dict[str, object]]],
    *,
    case: Mapping[str, object] | None = None,
) -> list[dict[str, object]]:
    """Compare originals in phase order and require complete owned-route proof.

    `case` is the independently bound original ownership and cleanup record.
    Without it no endpoint may appear, disappear or become the default.
    """
    if not samples:
        message = "Original shared service health observations are missing"
        raise AudioObservationError(message)
    sink = (
        owned_pulse_sink(case.get("ownership"), case.get("cleanup"))
        if case is not None
        else None
    )
    default = None
    if sink is not None:
        default = original_pulse_default(samples[0][1].get("pulse_audio"))
        if samples[0][0] != "preflight" or samples[-1][0] != "cleanup":
            message = "Original Pulse lobby observations do not bracket teardown"
            raise AudioObservationError(message)
    views, live = _service_views(samples=samples, sink=sink, default=default)
    if sink is not None and (not live or views[-1][1]):
        message = (
            "Original Pulse lobby route is missing or still present after teardown"
        )
        raise AudioObservationError(message)
    assessments = []
    for left, right in pairwise(views):
        before, owned_before, other_before, _ = left
        after, owned_after, other_after, fallback_unchanged = right
        equivalent = (
            fallback_unchanged
            and pulse_equal(before, after)
            and structured_equal(
                left=other_before, right=other_after, path=(), unordered=frozenset()
            )
            and (
                not (owned_before and owned_after)
                or structured_equal(
                    left=owned_before, right=owned_after, path=(), unordered=frozenset()
                )
            )
        )
        assessments.append(pulse_preservation_assessment(equivalent=equivalent))
    return assessments


def require_pulse_case_preservation(
    samples: Sequence[PulseSample],
    *,
    preflight: Mapping[str, object],
    previous: PulseSample | None,
    case: Mapping[str, object] | None,
    witnesses: Mapping[str, object],
) -> list[dict[str, object]]:
    """Adjudicate the live or reopened original case with the same receipts."""
    runtime = PurePosixPath(audio_name(preflight.get("runtime_local")))
    server = "unix:" + str(runtime / "pulse-socket")
    if not runtime.is_absolute() or any(
        sample.health.get("wolf_id") != preflight.get("wolf_id")
        or audio_object(sample.health.get("pulse_audio")).get("server") != server
        for sample in samples
    ):
        message = "Original Wolf/Pulse observation used a different selected service"
        raise AudioObservationError(message)
    assessments = assess_service_preservation(
        _with_owned_withdrawal(samples=samples, case=case, witnesses=witnesses),
        case=case,
    )
    if previous is not None:
        assessments[:0] = assess_service_preservation(
            [("preflight", previous.health), ("preflight", samples[0].health)]
        )
    if any(item["equivalent"] is not True for item in assessments):
        message = "Original shared service health meaningfully changed"
        raise AudioObservationError(message)
    if case is not None:
        _require_pulse_witnesses(
            samples=samples, case=case, witnesses=witnesses, preflight=preflight
        )
    return assessments


def _with_owned_withdrawal(
    samples: Sequence[PulseSample],
    *,
    case: Mapping[str, object] | None,
    witnesses: Mapping[str, object],
) -> list[tuple[str, dict[str, object]]]:
    """Use only same-snapshot Docker exit receipts for an early withdrawal."""
    if any(sample.phase == "withdrawal" for sample in samples):
        message = "Original Pulse phase cannot declare owned withdrawal"
        raise AudioObservationError(message)
    exits: set[str] = set()
    rows = audio_rows(witnesses.get("pulse_exits", []))
    if rows:
        if case is None:
            message = "Original Pulse exit witness has no owned case"
            raise AudioObservationError(message)
        owner = audio_object(case.get("ownership"))
        scenario = {sample.origin for sample in samples if sample.phase == "scenario"}
        for row in rows:
            origin = audio_name(row.get("origin"))
            if (
                origin not in scenario
                or origin in exits
                or row.get("lobby_id") != owner.get("lobby_id")
                or row.get("container_id") != owner.get("container_id")
                or row.get("running") is not False
                or row.get("paused") is not False
                or row.get("status") != "exited"
            ):
                message = "Original Pulse exit witness is unbound or not terminal"
                raise AudioObservationError(message)
            exits.add(origin)
    return [
        ("withdrawal" if sample.origin in exits else sample.phase, sample.health)
        for sample in samples
    ]


def _require_pulse_witnesses(
    samples: Sequence[PulseSample],
    case: Mapping[str, object],
    witnesses: Mapping[str, object],
    preflight: Mapping[str, object],
) -> None:
    if not isinstance(witnesses.get("pulse_inspection"), dict) or not isinstance(
        witnesses.get("pulse_absence"), dict
    ):
        message = "Original Pulse Docker inspection or owned absence is unavailable"
        raise AudioObservationError(message)
    owner = audio_object(case.get("ownership"))
    lobby, container = owner.get("lobby_id"), owner.get("container_id")
    inspection = audio_object(witnesses["pulse_inspection"])
    absence = audio_object(witnesses["pulse_absence"])
    for sample in samples:
        if sample.phase == "startup" and inspection.get("origin") == sample.origin:
            require_inspected_pulse_route(
                proof=inspection,
                health=sample.health,
                preflight=preflight,
                identities=(lobby, container),
            )
            break
    else:
        message = "Original Pulse route lacks the owned Docker inspection"
        raise AudioObservationError(message)
    if (
        samples[-1].phase != "cleanup"
        or absence.get("origin") != samples[-1].origin
        or absence.get("lobby_id") != lobby
        or absence.get("container_id") != container
        or absence.get("lobbies") != []
        or absence.get("containers") != []
    ):
        message = "Original Pulse absence lacks independent owned teardown evidence"
        raise AudioObservationError(message)
