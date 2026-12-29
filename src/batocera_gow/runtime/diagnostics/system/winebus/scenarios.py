"""Installed Winebus scenarios borrowing the common setup and child lifetime."""

import base64
import json
import os
import re
import shutil
from collections.abc import Callable
from functools import partial
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.setup import SystemSetup
from batocera_gow.runtime.diagnostics.system.state import initialize
from batocera_gow.runtime.stock_contract import StockContract

from .contracts import CLASS, DEVICE, GUID, LEAVES, LIVE, ROOT, SERVICE
from .prefix import load_receipt
from .settlement import run_wine, settle_wine


def _child(setup: SystemSetup, action: str) -> dict[str, object]:
    receipt = ROOT / (action + ".json")
    result = setup.command(
        [
            "/usr/bin/python3",
            "-m",
            "batocera_gow.runtime.diagnostics.system.winebus.entrypoint",
            action,
        ],
        app=True,
    )
    value = load_receipt(receipt)
    if result.returncode or value.get("status") != "passed":
        aggregate = (
            ROOT
            / (action + "-evidence")
            / ("winebus-" + action.removeprefix("validate-") + "-private.json")
        )
        retained: dict[str, object] = {"action": action, "child": value}
        setup.observed["winebus_failed_action"] = retained
        if aggregate.exists():
            retained["readiness"] = load_receipt(aggregate)
        error = RuntimeError("Installed Wine action failed: " + action)
        error.add_note(json.dumps(value)[:8192])
        raise error
    return value


def _query_values(
    setup: SystemSetup, prefix: Path, key: str
) -> dict[str, tuple[str, str]]:
    wine = Path(StockContract(setup.selection).wine)
    observed = run_wine(
        setup, prefix=prefix, wine=wine, arguments=("reg.exe", "query", key)
    )
    payload = base64.b64decode(str(observed["stdout_base64"])).decode(
        "utf-8", errors="replace"
    )
    values: dict[str, tuple[str, str]] = {}
    for line in payload.splitlines():
        match = re.fullmatch(r"\s+(\S+)\s+(REG_[A-Z_]+)\s+(.*?)\s*", line)
        if match is not None:
            field, kind, data = match.groups()
            if field.casefold() in values:
                message = "Ambiguous actual mutation-query registry value"
                raise RuntimeError(message)
            values[field.casefold()] = (kind, data)
    return values


def _live_control(setup: SystemSetup, name: str) -> dict[str, object]:
    # Copy only a naturally settled healthy source; never reuse damaged predecessors.
    source = ROOT / "baseline"
    prefix = ROOT / name
    shutil.copytree(source, prefix, symlinks=True)
    for root, directories, files in os.walk(prefix, followlinks=False):
        for entry in (*directories, *files):
            os.chown(Path(root) / entry, setup.uid, setup.gid, follow_symlinks=False)
    os.chown(prefix, setup.uid, setup.gid)
    wine = Path(StockContract(setup.selection).wine)
    root_values = _query_values(setup, prefix, DEVICE)
    driver = root_values.get("driver")
    if (
        driver is None
        or re.fullmatch(re.escape(GUID) + r"\\[0-9]{4}", driver[1], re.IGNORECASE)
        is None
    ):
        message = "Healthy actual root driver association unavailable"
        raise RuntimeError(message)
    changes = {
        "disabled-service": (SERVICE, "Start", "REG_DWORD", "4"),
        "wrong-service-type": (SERVICE, "Type", "REG_DWORD", "16"),
        "wrong-service-image": (
            SERVICE,
            "ImagePath",
            "REG_EXPAND_SZ",
            r"C:\windows\system32\drivers\unrelated.sys",
        ),
        "wrong-root-service": (DEVICE, "Service", "REG_SZ", "unrelated"),
        "wrong-root-class": (
            DEVICE,
            "ClassGUID",
            "REG_SZ",
            "{00000000-0000-0000-0000-000000000000}",
        ),
        "missing-root-driver": (DEVICE, "Driver", "REG_SZ", ""),
        "wrong-root-driver": (DEVICE, "Driver", "REG_SZ", "unrelated"),
        "wrong-class-inf": (
            CLASS + "\\" + driver[1],
            "InfPath",
            "REG_SZ",
            "unrelated.inf",
        ),
    }
    key, field, kind, data = changes[name]
    arguments = (
        ("reg.exe", "delete", key, "/v", field, "/f")
        if name == "missing-root-driver"
        else ("reg.exe", "add", key, "/v", field, "/t", kind, "/d", data, "/f")
    )
    mutation = run_wine(setup, prefix=prefix, wine=wine, arguments=arguments)
    before = _query_values(setup, prefix, key)
    damaged = before.get(field.casefold())
    expected = (
        None
        if name == "missing-root-driver"
        else (kind, hex(int(data)) if kind == "REG_DWORD" else data)
    )
    if damaged != expected:
        message = "Actual Wine mutation did not establish intended damaged policy"
        raise RuntimeError(message)
    settled = settle_wine(setup, prefix)
    # app action must use this already damaged prefix, never copy or repair it.
    action = "validate-" + name
    result = _child(setup, action)
    after = _query_values(setup, prefix, key)
    final_settlement = settle_wine(setup, prefix)
    if after.get(field.casefold()) != damaged:
        error = RuntimeError("Wine guard repaired deliberately damaged live policy")
        error.add_note(
            json.dumps(
                {
                    "key": key,
                    "field": field,
                    "before": damaged,
                    "after": after.get(field.casefold()),
                }
            )
        )
        raise error
    result.update(
        mutation=mutation,
        damaged_value=damaged,
        retained_value=after.get(field.casefold()),
        damage_settlement=settled,
        settlement=final_settlement,
        live_policy_preserved=True,
    )
    return result


def run_case(  # noqa: C901 - one compound lifecycle retains its shared prefix identity.
    identifier: str,
    setup: SystemSetup,
    step: Callable[[str, Callable[[], dict[str, object]]], None],
) -> None:
    """Supply all four real leaves to the common installed system dispatcher."""
    names = LEAVES[identifier]
    setup.evidence.run("winebus-home-prerequisite", lambda: initialize(setup))
    ROOT.mkdir(mode=0o700)
    os.chown(ROOT, setup.uid, setup.gid)
    if identifier == "system/winebus-lifecycle":
        identity: object = None
        for name in names:

            def action(name: str = name) -> dict[str, object]:
                nonlocal identity
                if name == "independent-cold-boundary":
                    return settle_wine(setup, ROOT / "lifecycle")
                observed = _child(setup, name)
                current = observed.get("prefix_identity")
                if identity is None:
                    identity = current
                elif identity != current:
                    message = "Compound Wine lifecycle changed prefix identity"
                    raise RuntimeError(message)
                if name in ("cold", "current-lf", "current-crlf"):
                    observed["settlement"] = settle_wine(setup, ROOT / "lifecycle")
                return observed

            step(name, action)
        return

    def baseline() -> dict[str, object]:
        observed = _child(setup, "baseline")
        observed["settlement"] = settle_wine(setup, ROOT / "baseline")
        return observed

    step("healthy-settled-baseline", baseline)
    for name in names[1:]:
        if name in LIVE:
            step(name, partial(_live_control, setup=setup, name=name))
        else:
            step(name, partial(_child, setup=setup, action=name))
