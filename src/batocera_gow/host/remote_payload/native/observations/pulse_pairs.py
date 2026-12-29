"""Bounded native pulse pairs observation."""

from batocera_gow.common.records import (
    record,
    text,
)


def listed_withdrawing_pulse_pair(
    sinks: list[dict[str, object]], sources: list[dict[str, object]], name: str
) -> bool:
    """Recognize the exact owned pair, including one surviving endpoint."""
    if len(sinks) == len(sources) == 1:
        return listed_pulse_pair(sink=sinks[0], source=sources[0], name=name)
    if len(sinks) + len(sources) != 1:
        return False
    row = (sinks or sources)[0]
    owner = row.get("owner_module")
    return (
        type(owner) is int
        and owner >= 0
        and row.get("driver") == "module-null-sink.c"
        and record(row.get("properties")).get("device.class")
        == ("abstract" if sinks else "monitor")
        and row.get("monitor_source") == (name + ".monitor" if sinks else name)
        and (bool(sinks) or row.get("monitor_of_sink", name) == name)
    )


def observed_pulse_app_exit(observed: list[dict[str, object]], container: str) -> bool:
    """Require the original Docker snapshot to show this actor exited."""
    return any(
        row.get("Id") == container
        and (state := record(row.get("State"))).get("Running") is False
        and state.get("Paused") is False
        and state.get("Status") == "exited"
        for row in observed
    )


def listed_pulse_idle_pair(
    *,
    sink: dict[str, object],
    source: dict[str, object],
    modules: list[object],
) -> bool:
    """Corroborate the PulseAudio always-sink pair without trusting stale info."""
    return listed_pulse_pair(
        sink=sink, source=source, name="auto_null"
    ) and listed_pulse_idle_modules(modules)


def listed_pulse_idle_modules(modules: list[object]) -> bool:
    """Identify the singleton idle fallback in a later module reply."""
    arguments: dict[str, list[object]] = {}
    for value in modules:
        row = record(value)
        arguments.setdefault(text(row.get("name")), []).append(row.get("argument"))
    fallback = (
        "sink_name=auto_null "
        """sink_properties='device.description="Dummy Output"'"""
    )
    return arguments.get("module-always-sink") in (
        [""],
        ["sink_name=auto_null"],
    ) and arguments.get("module-null-sink") == [fallback]


def listed_pulse_pair(
    sink: dict[str, object], source: dict[str, object], name: str
) -> bool:
    """Verify the reciprocal null-sink/monitor identity from endpoint replies."""
    monitor = name + ".monitor"
    owner = sink.get("owner_module")
    return (
        sink.get("name") == name
        and source.get("name") == monitor
        and sink.get("monitor_source") == monitor
        and source.get("monitor_source") == name
        and source.get("monitor_of_sink", name) == name
        and type(owner) is int
        and owner >= 0
        and type(source.get("owner_module")) is int
        and source["owner_module"] == owner
        and sink.get("driver") == source.get("driver") == "module-null-sink.c"
        and record(sink.get("properties")).get("device.class") == "abstract"
        and record(source.get("properties")).get("device.class") == "monitor"
    )
