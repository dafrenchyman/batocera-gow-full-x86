#!/usr/bin/env -S python3 -S
"""Model Wine's external registry protocol against persistent prefix state."""

import json
import os
import sys
import time
from pathlib import Path

SERVICE = r"HKLM\System\CurrentControlSet\Services\winebus"
ROOT = r"HKLM\System\CurrentControlSet\Enum\ROOT\WINE\WINEBUS"
GUID = "{4D36E97D-E325-11CE-BFC1-08002BE10318}"


def initialize(prefix: Path, fault: str) -> int:
    """Persist a structurally initialized prefix, including a nonfixed driver index."""
    prefix.mkdir(exist_ok=True)
    for name in ("system.reg", "user.reg", "userdef.reg"):
        (prefix / name).write_text("WINE REGISTRY Version 2\n", encoding="utf-8")
    (prefix / ".update-timestamp").write_bytes(b"1700000000\r\n")
    driver = prefix / "drive_c/windows/system32/drivers/winebus.sys"
    driver.parent.mkdir(parents=True, exist_ok=True)
    driver.write_bytes(b"MZ\x00winebus fixture driver")
    state = {
        SERVICE: {
            "Type": ["REG_DWORD", "0x1"],
            "Start": ["REG_DWORD", "0x3"],
            "ImagePath": [
                "REG_EXPAND_SZ",
                r"C:\windows\system32\drivers\winebus.sys",
            ],
        },
        ROOT: {
            "Class": ["REG_SZ", "System"],
            "ClassGUID": ["REG_SZ", GUID],
            "ConfigFlags": ["REG_DWORD", "0x0"],
            "Driver": ["REG_SZ", GUID + r"\0042"],
            "HardwareId": ["REG_MULTI_SZ", r"root\winebus"],
            "Service": ["REG_SZ", "winebus"],
        },
        r"HKLM\System\CurrentControlSet\Control\Class" + "\\" + GUID + r"\0042": {
            "InfPath": ["REG_SZ", "winebus.inf"],
            "InfSection": ["REG_SZ", "device_section"],
        },
    }
    if fault == "missing-service":
        del state[SERVICE]
    if fault == "missing-root":
        del state[ROOT]
    if fault == "missing-driver":
        driver.unlink()
    (prefix / "fixture-registry.json").write_text(json.dumps(state), encoding="utf-8")
    return 0


def main() -> int:  # noqa: C901, PLR0911, PLR0912 - Finite external failure scenarios.
    """Run finite, failing, hanging or noisy Wine commands without host Wine."""
    prefix = Path(os.environ["WINEPREFIX"])
    fault = os.environ.get("XENIA_FIXTURE_FAULT", "")
    operation = sys.argv[1:]
    with Path(os.environ["XENIA_FIXTURE_HISTORY"]).open(
        "a", encoding="utf-8"
    ) as stream:
        stream.write(
            json.dumps(
                {
                    "argv": operation,
                    "overrides": os.environ.get("WINEDLLOVERRIDES"),
                    "loader": os.environ.get("LD_LIBRARY_PATH"),
                    "debug": os.environ.get("GOW_DEBUG"),
                },
            )
            + "\n",
        )
    sys.stderr.write(os.environ.get("XENIA_FIXTURE_STDERR", ""))
    if Path(sys.argv[0]).name == "wineserver" and operation == ["-w"]:
        for name in ("system.reg", "user.reg", "userdef.reg"):
            (prefix / (name + ".unflushed")).replace(prefix / name)
        return 0
    if operation == ["wineboot.exe", "--update"]:
        if "mscoree=" not in os.environ.get("WINEDLLOVERRIDES", ""):
            return 26
        if fault == "failed-setup":
            sys.stderr.write("PRIVATE-PREFIX-DETAILS\n")
            return 23
        if fault == "slow-setup":
            time.sleep(30)
        if fault == "delayed-setup":
            time.sleep(0.3)
        result = initialize(prefix, fault)
        for name in ("system.reg", "user.reg", "userdef.reg"):
            (prefix / name).rename(prefix / (name + ".unflushed"))
        if fault == "failed-after-setup":
            return 24
        return result
    if len(operation) != 3 or operation[:2] != ["reg.exe", "query"]:
        return 2
    if "mscoree=" in os.environ.get("WINEDLLOVERRIDES", ""):
        return 27
    if fault == "slow-query":
        time.sleep(30)
    if fault == "held-output":
        if os.fork() == 0:
            time.sleep(30)
        return 0
    if fault == "noisy-query":
        for _ in range(1024):
            sys.stdout.write("PRIVATE-DIAGNOSTIC" * 1024)
            sys.stdout.flush()
        return 0
    if fault == "normal-policy-failure" and "mscoree=" not in os.environ.get(
        "WINEDLLOVERRIDES",
        "",
    ):
        return 25
    if fault == "failed-query":
        sys.stdout.write("PRIVATE-PARTIAL-QUERY\n")
        sys.stderr.write("PRIVATE-QUERY-FAILURE\n")
        return 25
    state = json.loads((prefix / "fixture-registry.json").read_text(encoding="utf-8"))
    values = state.get(operation[2])
    if values is None:
        sys.stderr.write(
            "ERROR: The system was unable to find the specified registry key\n"
        )
        return 1
    sys.stdout.write("HKEY_LOCAL_MACHINE" + operation[2][4:] + "\n")
    for name, (kind, value) in values.items():
        sys.stdout.write(f"    {name}    {kind}    {value}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
