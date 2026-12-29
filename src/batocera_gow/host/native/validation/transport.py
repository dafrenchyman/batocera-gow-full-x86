"""Effect-free transport evidence validation shared by live and retained readers."""

import json
from dataclasses import asdict
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.validation.contracts import ValidationSettings
from batocera_gow.host.native.validation.transport_proof import (
    validate_native_transport,
)
from batocera_gow.runtime.stock_contract import StockContract

MAX_TRANSPORT_PROOF_BYTES = 65536


def legacy_transport_credential(
    case: NativeCase, integrity: dict[str, object], native: dict[str, object]
) -> dict[str, object]:
    """Join authenticated root peer to independent live actor credentials."""
    observation = record(case.transport_observation)
    receipt = record(observation.get("receipt"))
    app = record(case.transport_consumers)
    peer, receiver = record(receipt.get("peer")), record(app.get("receiver"))
    proof = record(integrity.get("legacy_required_hotkeys"))
    creator, session = record(proof.get("creator")), record(proof.get("session"))
    sources = sequence(native.get("sources"))
    pid, start = peer.get("pid"), peer.get("start")
    if (
        case.transport_binding is None
        or any(
            value.get("binding") != case.transport_binding
            for value in (observation, receipt, app)
        )
        or proof.get("init") != case.transport_binding.get("init")
        or type(pid) is not int
        or pid <= 1
        or pid == native.get("worker_pid")
        or type(start) is not int
        or start <= 0
        or any(receiver.get(key) != peer.get(key) for key in ("pid", "start"))
        or peer.get("parent") != session.get("pid")
        or len(sources) != 1
        or creator.get("pid") != record(sources[0]).get("source_pid")
        or creator.get("start") != native.get("final_source_start")
    ):
        msg = "Legacy transport independent receiver or required-role join differs"
        raise NativeError(msg)
    actors = [record(value) for value in sequence(integrity.get("uinput_actors"))]
    for process in (peer, creator, session):
        matches = [actor for actor in actors if actor.get("pid") == process.get("pid")]
        if (
            len(matches) != 1
            or any(
                matches[0].get(actor_key) != process.get(process_key)
                for actor_key, process_key in (
                    ("start_time_ticks", "start"),
                    ("parent_pid", "parent"),
                )
            )
            or matches[0].get("application_root_pid") != session.get("pid")
        ):
            msg = (
                "Legacy transport principal lacks an exact independently "
                "inspected actor"
            )
            raise NativeError(msg)
    credentials = [
        record(value)
        for value in sequence(integrity.get("credentials"))
        if record(value).get("pid") == pid
    ]
    if len(credentials) != 1:
        msg = "Legacy transport has no sole independent receiver credential"
        raise NativeError(msg)
    return credentials[0]


def transport_expected(
    case: NativeCase, *, settings: ValidationSettings
) -> dict[str, object]:
    """Bind diagnostics to the independently inspected initial application."""
    integrity = record(record(case.isolation).get("packaged_integrity"))
    legacy = StockContract(settings.image_selection).legacy
    native = record(integrity.get("legacy_input" if legacy else "native_input"))
    observer = "worker" if legacy else "compositor"
    compositor_pid = native.get(observer + "_pid")
    worker = record(native.get("worker")) if legacy else {}
    if legacy and (
        worker.get("pid") != compositor_pid
        or worker.get("start") != native.get("worker_start")
    ):
        msg = "Legacy transport inspected Worker identity differs"
        raise NativeError(msg)
    if legacy and native.get("producer") != asdict(settings.requested_mode):
        msg = "Legacy transport inspected producer differs from selected mode"
        raise NativeError(msg)
    credential = (
        legacy_transport_credential(case=case, integrity=integrity, native=native)
        if legacy
        else next(
            (
                record(value)
                for value in sequence(integrity.get("credentials"))
                if record(value).get("pid") == compositor_pid
            ),
            {},
        )
    )
    groups = credential.get("Groups")
    if (
        not isinstance(groups, str)
        or (legacy and not groups.split())
        or any(not value.isdecimal() for value in groups.split())
    ):
        msg = "Native transport has no independently inspected application groups"
        raise NativeError(msg)
    sources = sequence(native.get("sources"))
    if len(sources) != 1:
        msg = "Native transport has no sole independently inspected final source"
        raise NativeError(msg)
    pin = record(case.pin)
    return {
        "release": settings.image_selection.release,
        "backend": "x11" if legacy else "wayland",
        "run_id": case.case_id,
        "image": settings.image,
        "build_id": settings.build_id,
        "container_id": case.container_id,
        "home": pin.get("home"),
        "control": pin.get("control"),
        "uid": settings.uid,
        "gid": settings.gid,
        "groups": sorted(int(value) for value in groups.split()),
        "final_source": record(sources[0]),
        "final_creator_start": native.get("final_source_start"),
        "initial_input_fds": native.get("input_fds"),
        observer: worker
        if legacy
        else {
            "pid": compositor_pid,
            "start": native.get(observer + "_start"),
        },
        "producer": asdict(settings.requested_mode),
        "render_node": settings.render_node,
        **(
            {
                "display": native.get("display"),
                "receiver_ancestor": native.get("receiver_ancestor"),
                "required_hotkeys": integrity.get("legacy_required_hotkeys"),
            }
            if legacy
            else {}
        ),
    }


def validate_transport_consumer(
    case: NativeCase,
    reference: dict[str, object],
    raw: bytes | None,
    *,
    settings: ValidationSettings,
) -> str:
    """Join independently retained consumer bytes and the root reference."""
    name = "native-transport-consumers.json"
    if (
        case.transport_binding is None
        or case.transport_observation is None
        or case.transport_consumers is None
        or reference.get("path") != name
        or raw is None
        or raw != case.source_bytes.get(case.name + "-" + name)
        or reference.get("status")
        != (
            "terminal-fault"
            if settings.image_selection.display_backend == "xwayland-openbox"
            else "passed"
        )
        or reference.get("binding") != case.transport_binding
        or reference.get("bytes") != len(raw)
    ):
        msg = (
            "Eight native input diagnostics lack independent retained "
            "root/consumer evidence"
        )
        raise NativeError(msg)
    root_key = text(case.transport_observation.get("raw_path"))
    if Path(root_key).name != root_key or case.captures.get(root_key) != root_key:
        message = "Independent root transport original path differs"
        raise NativeError(message)
    return root_key


def validate_transport_root(
    case: NativeCase, root_raw: bytes, *, settings: ValidationSettings
) -> None:
    """Compare the original root receipt before deriving transport outcomes."""
    if len(root_raw) > MAX_TRANSPORT_PROOF_BYTES or json.loads(root_raw) != record(
        case.transport_observation
    ).get("receipt"):
        message = "Independent root transport original bytes differ"
        raise NativeError(message)
    case.transport_expected = transport_expected(case, settings=settings)
    case.transport_checks = validate_native_transport(
        {
            "binding": case.transport_binding,
            "root": case.transport_observation,
            "consumers": case.transport_consumers,
        },
        expected=case.transport_expected,
    )
