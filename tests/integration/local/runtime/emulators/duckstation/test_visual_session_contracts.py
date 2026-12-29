"""Exercise LiveVisual transactions against external X11/EGL ABI responses.

These local collaborators qualify discovery policy and resource ownership, not
stock libraries, a real authenticated display, GPU support or emulator output.
"""

import ctypes

import pytest

from batocera_gow.runtime.emulators.duckstation.visual import (
    LiveVisual,
    VisualError,
    discover_visual,
)

from .display_libraries import DisplayLibraries


def test_discovery_selects_native_visual_and_releases_owned_resources(
    libraries: DisplayLibraries,
) -> None:
    """Select the driver's config visual on the live screen, then release it all."""
    libraries.versioned_only = True
    assert discover_visual() == 0x125
    assert libraries.loads == ["libX11.so.6", "libEGL.so", "libEGL.so.1"]
    assert libraries.events[0] == ("open", None, ":73.2", "/session/private.Xauthority")
    assert ("platform", 0x31D5, 0x101, False) in libraries.events
    assert ("legacy", 0x101) not in libraries.events
    assert (
        "create",
        0x202,
        0x301,
        None,
        (0x3098, 4, 0x30FB, 6, 0x3038, 0),
    ) in libraries.events
    assert ("attribute", 0x202, 0x301, 0x302E) in libraries.events
    assert libraries.events[-5:] == [
        ("screen", 0x101),
        ("visual", 0x101, 3, 0x125, 2),
        ("free", ctypes.addressof(libraries.visual)),
        ("terminate", 0x202),
        ("close", 0x101),
    ]
    assert not libraries.connections
    assert not libraries.displays
    assert not libraries.contexts
    assert not libraries.allocations


def test_discovery_requires_authenticated_x_connection(
    libraries: DisplayLibraries,
) -> None:
    """Failed X authentication never initializes EGL or manufactures a visual."""
    libraries.authenticated = False
    with pytest.raises(VisualError, match="Cannot authenticate"):
        discover_visual()
    assert libraries.events == [("open", None, ":73.2", "/session/private.Xauthority")]
    assert not libraries.connections
    assert not libraries.displays


@pytest.mark.parametrize(
    "fallback",
    ["no-extensions", "empty-extensions", "other-platform", "no-proc", "null-display"],
)
def test_platform_x11_gate_falls_back_to_native_display(
    libraries: DisplayLibraries,
    fallback: str,
) -> None:
    """Missing X11 extension support or acquisition falls back to native Xlib EGL."""
    if fallback == "no-extensions":
        libraries.extensions_present = False
    elif fallback == "empty-extensions":
        libraries.extensions = ctypes.create_string_buffer(b"")
    elif fallback == "other-platform":
        libraries.extensions = ctypes.create_string_buffer(
            b"EGL_KHR_platform_x11 EGL_EXT_platform_wayland"
        )
    elif fallback == "no-proc":
        libraries.platform_available = False
    else:
        libraries.platform_display = 0
    assert discover_visual() == 0x125
    expected: list[tuple[object, ...]] = [("extensions", None, 0x3055)]
    if fallback in {"no-proc", "null-display"}:
        expected.append(("proc", b"eglGetPlatformDisplayEXT"))
    if fallback == "null-display":
        expected.append(("platform", 0x31D5, 0x101, False))
    assert libraries.events[1 : 1 + len(expected)] == expected
    assert libraries.events[1 + len(expected) : 3 + len(expected)] == [
        ("legacy", 0x101),
        ("initialize", 0x203),
    ]
    assert libraries.events[-2:] == [("terminate", 0x203), ("close", 0x101)]
    assert not libraries.connections
    assert not libraries.displays


@pytest.mark.parametrize("failure", ["missing-display", "initialization"])
def test_uninitialized_discovery_closes_x_without_terminating_egl(
    libraries: DisplayLibraries,
    failure: str,
) -> None:
    """Partial startup releases X, but never terminates an uninitialized display."""
    libraries.platform_display = 0
    if failure == "missing-display":
        libraries.legacy_display = 0
    else:
        libraries.initialize_ok = False
    with pytest.raises(VisualError, match="Cannot initialize EGL"):
        discover_visual()
    assert libraries.events[-1] == ("close", 0x101)
    assert not any(event[0] == "terminate" for event in libraries.events)
    assert not libraries.connections
    assert not libraries.displays


def test_termination_exception_still_closes_x(
    libraries: DisplayLibraries,
) -> None:
    """A teardown exception cannot strand the authenticated X connection."""
    libraries.terminate_error = True
    with pytest.raises(OSError, match="EGL termination transport failed"):
        discover_visual()
    assert libraries.events[-2:] == [("terminate", 0x202), ("close", 0x101)]
    assert not libraries.connections
    assert not libraries.displays
    assert not libraries.contexts
    assert not libraries.allocations


@pytest.mark.parametrize("es", [False, True])
def test_config_enumeration_preserves_order_filters_null_and_uses_window_rgba8(
    libraries: DisplayLibraries,
    *,
    es: bool,
) -> None:
    """Two-phase enumeration preserves driver order, not numeric config order."""
    libraries.config_values = [0x309, None, 0x301]
    with LiveVisual() as session:
        session.initialize()
        assert session.configs(es=es) == [0x309, 0x301]
    attributes = (
        0x3040,
        0x0040 if es else 0x0008,
        0x3033,
        0x0004,
        0x3024,
        8,
        0x3023,
        8,
        0x3022,
        8,
        0x3021,
        8,
        0x3038,
        0,
        0,
    )
    assert [event for event in libraries.events if event[0] == "choose"] == [
        ("choose", 0x202, attributes, 0),
        ("choose", 0x202, attributes, 3),
    ]
    assert not libraries.connections
    assert not libraries.displays


def test_config_count_at_discovery_bound_is_accepted(
    libraries: DisplayLibraries,
) -> None:
    """The inclusive allocation limit still yields the driver's usable prefix."""
    libraries.config_count = 4096
    with LiveVisual() as session:
        session.initialize()
        assert session.configs(es=False) == [0x301, 0x302]
    assert [event[3] for event in libraries.events if event[0] == "choose"] == [0, 4096]
    assert not libraries.connections
    assert not libraries.displays


@pytest.mark.parametrize("returned", [0, 2])
def test_config_fetch_may_shrink_within_allocated_bound(
    libraries: DisplayLibraries,
    returned: int,
) -> None:
    """Only the reported initialized prefix can become candidate configs."""
    libraries.returned_count = returned
    with LiveVisual() as session:
        session.initialize()
        assert session.configs(es=False) == ([] if returned == 0 else [0x301])
    assert not libraries.connections
    assert not libraries.displays


def test_empty_config_query_does_not_allocate_or_fetch(
    libraries: DisplayLibraries,
) -> None:
    """A legitimate empty candidate set remains empty without a second query."""
    libraries.config_count = 0
    with LiveVisual() as session:
        session.initialize()
        assert session.configs(es=False) == []
    assert [event[3] for event in libraries.events if event[0] == "choose"] == [0]
    assert not libraries.connections
    assert not libraries.displays


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("query-failure", "EGL config enumeration failed"),
        ("negative-count", "EGL config count exceeds discovery bound"),
        ("oversized-count", "EGL config count exceeds discovery bound"),
        ("fetch-failure", "EGL config enumeration failed"),
        ("negative-return", "EGL config enumeration changed beyond its bound"),
        ("oversized-return", "EGL config enumeration changed beyond its bound"),
    ],
)
def test_invalid_config_enumeration_refuses_visual_and_cleans_session(
    libraries: DisplayLibraries,
    fault: str,
    message: str,
) -> None:
    """Failed or impossible driver counts cannot escape as usable visual IDs."""
    if fault == "query-failure":
        libraries.query_ok = False
    elif fault == "fetch-failure":
        libraries.fetch_ok = False
    elif fault == "negative-count":
        libraries.config_count = -1
    elif fault == "oversized-count":
        libraries.config_count = 4097
    elif fault == "negative-return":
        libraries.returned_count = -1
    else:
        libraries.returned_count = 4
    with pytest.raises(VisualError, match=message):
        discover_visual()
    assert not any(event[0] in {"create", "visual"} for event in libraries.events)
    assert libraries.events[-2:] == [("terminate", 0x202), ("close", 0x101)]
    assert not libraries.connections
    assert not libraries.displays


@pytest.mark.parametrize("es", [False, True])
@pytest.mark.parametrize(
    "outcome", ["supported", "bind-refused", "context-refused", "release-failed"]
)
def test_context_api_version_and_release_contract(
    libraries: DisplayLibraries,
    outcome: str,
    *,
    es: bool,
) -> None:
    """Try an unshared versioned context and release it without making it current."""
    libraries.bind_ok = outcome != "bind-refused"
    libraries.context_ok = outcome != "context-refused"
    libraries.destroy_ok = outcome != "release-failed"
    with LiveVisual() as session:
        session.initialize()
        if outcome == "release-failed":
            with pytest.raises(
                VisualError, match="Cannot release the discovery EGL context"
            ):
                session.context_supported(0x301, es=es, major=3, minor=1)
        else:
            supported = session.context_supported(0x301, es=es, major=3, minor=1)
            assert supported is (outcome == "supported")
    expected: list[tuple[object, ...]] = [("bind", 0x30A0 if es else 0x30A2)]
    if outcome != "bind-refused":
        expected.append(
            ("create", 0x202, 0x301, None, (0x3098, 3, 0x30FB, 1, 0x3038, 0))
        )
    if outcome in {"supported", "release-failed"}:
        expected.append(("destroy", 0x202, 0x401))
    assert libraries.events[5:-2] == expected
    assert libraries.contexts == ({0x401} if outcome == "release-failed" else set())
    assert not libraries.connections
    assert not libraries.displays


def test_embedded_discovery_uses_es_api_and_version_attributes(
    libraries: DisplayLibraries,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The environment preference affects the real native context request."""
    monkeypatch.setenv("PREFER_GLES_CONTEXT", "1")
    assert discover_visual() == 0x125
    assert ("bind", 0x30A0) in libraries.events
    assert (
        "create",
        0x202,
        0x301,
        None,
        (0x3098, 3, 0x30FB, 2, 0x3038, 0),
    ) in libraries.events
    assert not libraries.contexts


@pytest.mark.parametrize("key", [0x3024, 0x302E])
def test_unavailable_config_attribute_refuses_discovery_and_releases_display(
    libraries: DisplayLibraries,
    key: int,
) -> None:
    """Missing color or native-visual evidence cannot produce a selected visual."""
    libraries.unavailable_attribute = key
    with pytest.raises(VisualError, match="EGL config attribute unavailable"):
        discover_visual()
    assert ("attribute", 0x202, 0x301, key) in libraries.events
    assert not any(event[0] == "visual" for event in libraries.events)
    assert (("destroy", 0x202, 0x401) in libraries.events) is (key == 0x302E)
    assert not libraries.contexts
    assert libraries.events[-2:] == [("terminate", 0x202), ("close", 0x101)]
    assert not libraries.connections
    assert not libraries.displays


@pytest.mark.parametrize(
    "fault",
    [
        "zero-id",
        "negative-id",
        "null-match",
        "no-match",
        "multiple",
        "not-truecolor",
        "zero-depth",
        "negative-depth",
    ],
)
def test_invalid_live_screen_visual_is_refused_and_match_is_freed(
    libraries: DisplayLibraries,
    fault: str,
) -> None:
    """A native visual must identify one positive-depth TrueColor screen match."""
    if fault in {"zero-id", "negative-id"}:
        libraries.visual_id = 0 if fault == "zero-id" else -1
    elif fault == "null-match":
        libraries.visual_present = False
    elif fault in {"no-match", "multiple"}:
        libraries.visual_count = 0 if fault == "no-match" else 2
    elif fault == "not-truecolor":
        libraries.visual.visual_class = 3
    else:
        libraries.visual.depth = 0 if fault == "zero-depth" else -1
    with pytest.raises(
        VisualError,
        match=r"Chosen EGL (config has no native X11 visual|visual is not valid)",
    ):
        discover_visual()
    looked_up = fault not in {"zero-id", "negative-id"}
    assert (("visual", 0x101, 3, 0x125, 2) in libraries.events) is looked_up
    freed = ("free", ctypes.addressof(libraries.visual))
    assert (freed in libraries.events) is (looked_up and libraries.visual_present)
    assert libraries.events[-2:] == [("terminate", 0x202), ("close", 0x101)]
    assert not libraries.allocations
    assert not libraries.contexts
    assert not libraries.connections
    assert not libraries.displays
