"""Owned timing policy transitions and original supplier/reader refusals."""

import base64
import errno
import json
import os
from dataclasses import asdict
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.contracts import MAX_FILE_BYTES
from batocera_gow.runtime.diagnostics.system.observations import (
    failure,
    file_record,
    records,
)
from batocera_gow.runtime.display.session_timing import inspect_retroarch_timing
from batocera_gow.runtime.display.timing_default import (
    KEY,
    MARKER,
    supply_timing_default,
)
from batocera_gow.runtime.emulators.media.catalog import object_record

from .contracts import BASE_POLICY, OWNERSHIP_STEPS, READER_BOUNDARIES, REFUSAL_STEPS
from .evidence import (
    TimingObservationError,
    file_metadata,
    inspection_record,
    require_timing,
    timing_file_record,
)
from .validation import validate_timing_observation


def _refusal_records(paths: tuple[Path, ...]) -> dict[str, object]:
    observed: dict[str, object] = {}
    for path in paths:
        try:
            observed[str(path)] = file_record(path)
        except (OSError, RuntimeError) as error:
            observed[str(path)] = {
                "kind": "unavailable",
                "byte_limit": MAX_FILE_BYTES,
                "diagnostic_failure": failure(error),
            }
    return observed


def _owned_state(home: Path, refresh: int) -> dict[str, object]:
    result = supply_timing_default(home=home, producer_refresh=refresh)
    system = home / "userdata/system"
    return {
        "producer_refresh": refresh,
        "supplier": asdict(result),
        "policy": timing_file_record(system / "batocera.conf"),
        "journal": timing_file_record(system / MARKER),
    }


def _ownership(name: str, home: Path) -> dict[str, object]:
    system = home / "userdata/system"
    system.mkdir(parents=True)
    policy = system / "batocera.conf"
    newline = b"\r\n" if name == "ownership-crlf" else b"\n"
    original = BASE_POLICY.replace(b"\n", newline)
    if name == "equal-user":
        original += KEY + b"=120\n"
    policy.write_bytes(original)
    policy.chmod(0o640)
    xattrs = "supported"
    try:
        os.setxattr(policy, "user.gow-timing-probe", b"preserve")
    except OSError as error:
        if error.errno not in (errno.ENOTSUP, errno.EOPNOTSUPP):
            raise
        xattrs = "filesystem-unsupported"
    metadata = file_metadata(timing_file_record(policy))
    protected = home / "protected-save"
    protected.write_bytes(b"owned saved game\x00\xff\n")
    protected.chmod(0o600)
    os.utime(protected, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
    before = records((protected,))
    states: list[dict[str, object]] = []
    if name in ("ownership-lf", "ownership-crlf"):
        states.extend(_owned_state(home, rate) for rate in (60, 60, 120))
        require_timing(
            states[0]["policy"] == states[1]["policy"], "Repeated owned policy changed"
        )
        require_timing(
            states[0]["journal"] == states[1]["journal"], "Repeated journal changed"
        )
    elif name == "equal-user":
        states.extend(_owned_state(home, rate) for rate in (120, 144))
        require_timing(
            policy.read_bytes() == original, "Equal-valued user policy changed"
        )
    else:
        states.append(_owned_state(home, 60))
        edited = BASE_POLICY + (KEY + b"=107\n" if name == "edited-user" else b"")
        policy.write_bytes(edited)
        states.extend(_owned_state(home, rate) for rate in (120, 144))
        require_timing(
            policy.read_bytes() == edited, "Relinquished user policy changed"
        )
    for state in states:
        require_timing(
            file_metadata(object_record(state["policy"])) == metadata,
            "Timing policy metadata changed",
        )
    after = records((protected,))
    require_timing(before == after, "Protected save changed")
    observed: dict[str, object] = {
        "scope": "nominal-policy-fixture",
        "name": name,
        "states": states,
        "initial_policy_base64": base64.b64encode(original).decode("ascii"),
        "metadata": metadata,
        "xattr_support": xattrs,
        "protected_before": before,
        "protected_after": after,
    }
    validate_timing_observation(name, observed)
    return observed


def _refusal(name: str, home: Path) -> dict[str, object]:  # noqa: C901, PLR0912, PLR0915 - fixed independent filesystem faults retain named original refusal boundaries.
    system = home / "userdata/system"
    system.mkdir(parents=True)
    policy = system / "batocera.conf"
    journal = system / MARKER
    generated = system / "configs/retroarch/retroarchcustom.cfg"
    stock_copy = generated.parent / "config/remaps/common/common.rmp"
    outside = home / "outside"
    outside.write_bytes(b"outside must not change\n")
    policy.write_bytes(BASE_POLICY)
    if name != "unmanaged-generated":
        supply_timing_default(home=home, producer_refresh=60)
    generated.parent.mkdir(parents=True)
    generated.write_bytes(b'video_refresh_rate = "60"\n')
    if name == "pending-journal":
        data = object_record(json.loads(journal.read_bytes()))
        data["pending"] = True
        journal.write_text(json.dumps(data), encoding="utf-8")
    elif name == "invalid-journal":
        journal.write_text('{"schema": 2}', encoding="utf-8")
    elif name == "duplicate-global":
        with policy.open("ab") as stream:
            stream.write(KEY + b"=60\n")
    elif name in ("symlink-policy", "symlink-journal", "symlink-generated"):
        target = {
            "symlink-policy": policy,
            "symlink-journal": journal,
            "symlink-generated": generated,
        }[name]
        target.unlink()
        target.symlink_to(outside)
    elif name == "symlink-generated-parent":
        generated.unlink()
        generated.parent.rmdir()
        generated.parent.symlink_to(outside)
    elif name in (
        "edited-generated",
        "missing-stock-copy",
        "tampered-stock-copy",
        "removed-scoped-policy",
    ):
        generated.write_bytes(b'video_refresh_rate = "117"\n')
        if name != "edited-generated":
            with policy.open("ab") as stream:
                stream.write(b"mrboom.retroarch.video_refresh_rate=117\n")
            if name != "missing-stock-copy":
                stock_copy.parent.mkdir(parents=True)
                stock_copy.write_bytes(generated.read_bytes())
                if name == "tampered-stock-copy":
                    with stock_copy.open("ab") as stream:
                        stream.write(b"# edited full stock copy\n")
            if name == "removed-scoped-policy":
                policy.write_bytes(BASE_POLICY + KEY + b"=60\n")
    paths: tuple[Path, ...] = (
        policy,
        journal,
        generated.parent,
        generated,
        stock_copy,
        outside,
    )
    # A redirected ancestor is itself recorded without dereferencing its children.
    if name == "symlink-generated-parent":
        paths = (policy, journal, generated.parent, outside)
    before = _refusal_records(paths)
    try:
        supply_timing_default(
            home=home, producer_refresh=0 if name == "invalid-producer" else 120
        )
    except (OSError, RuntimeError, ValueError) as error:
        original_failure = failure(error)
    else:
        original_failure = failure(
            RuntimeError("Timing supplier admitted the deliberate refusal control")
        )
    after = _refusal_records(paths)
    observed: dict[str, object] = {
        "scope": "nominal-policy-fixture",
        "name": name,
        "before": before,
        "after": after,
        "original_failure": original_failure,
    }
    try:
        validate_timing_observation(name, observed)
    except ValueError as error:
        observed.update(status="failed", control_failure=failure(error))
        raise TimingObservationError(observed, error) from error
    return observed


def _reader(name: str, home: Path) -> dict[str, object]:
    home.mkdir(parents=True)
    main = home / "main.cfg"
    main.write_bytes(b'video_refresh_rate = "120"\n')
    argv = ["retroarch", "--config", str(main)]
    if name == "reader-unreadable":
        main.unlink()
    elif name == "reader-include":
        main.write_bytes(b'#include "other.cfg"\nvideo_refresh_rate = "120"\n')
    elif name == "reader-ambiguous":
        argv.extend(("-c", str(main)))
    elif name == "reader-missing-value":
        main.write_bytes(b"# deliberately no rate\n")
    elif name == "reader-invalid-number":
        main.write_bytes(b'video_refresh_rate = "auto"\n')
    before = records((main,))
    inspected = inspect_retroarch_timing(
        argv=argv,
        producer_refresh=120,
        generated_config=main,
        resolved_configfile=str(home / "different.cfg")
        if name == "reader-route-mismatch"
        else None,
        cwd=home,
    )
    observed: dict[str, object] = {
        "scope": "nominal-policy-fixture",
        "name": name,
        "before": before,
        "after": records((main,)),
        "inspection": inspection_record(inspected),
    }
    validate_timing_observation(name, observed)
    return observed


def run_policy_control(*, name: str, root: Path) -> dict[str, object]:
    """Run one allowlisted control below a fresh app-owned fixture directory.

    The caller supplies an owned disposable root. Production supplier and reader
    APIs enforce their real path/ownership rules; errors are not mocked.
    """
    if name not in (*OWNERSHIP_STEPS, *REFUSAL_STEPS):
        message = "Unknown timing policy control"
        raise ValueError(message)
    home = root / "profile"
    if name in OWNERSHIP_STEPS:
        return _ownership(name, home)
    if name in READER_BOUNDARIES:
        return _reader(name, home)
    return _refusal(name, home)
