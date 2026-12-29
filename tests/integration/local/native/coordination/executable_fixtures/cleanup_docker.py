#!/usr/bin/env python3
"""Exercise Docker cleanup races against only a test-owned JSON state file."""

import json
import os
import sys
from pathlib import Path


# Keep each Docker race and its persisted effects together.
def main() -> int:  # noqa: C901, PLR0912, PLR0915
    """Apply the selected race and preserve its observable output and effects."""
    path = Path(os.environ["CLEANUP_DOCKER_STATE"])
    model = json.loads(path.read_text(encoding="utf-8"))
    containers = model["containers"]
    expected = model["container_id"]
    action, *args = sys.argv[1:]
    output, error, status = "", "", 0
    if action == "ps":
        filters = [value[3:] for value in args if value.startswith("id=")]
        if model["unknown"]:
            status = 1
        elif filters:
            if filters != [expected]:
                status = 1
            elif model["absence_ready"] and model["fault"] == "lease-still-present":
                output = expected + "\n"
            elif model["absence_ready"] and model["fault"].startswith("query-"):
                model["unknown"] = True
                fault = model["fault"]
                if fault == "query-failed":
                    status = 1
                elif fault == "query-prefix":
                    output = expected[:12] + "\n"
                elif fault == "query-foreign":
                    output = "f" * 64 + "\n"
                elif fault == "query-duplicate":
                    output = (expected + "\n") * 2
                else:
                    output = "malformed observation\n"
            else:
                if model["race"] == "before-query":
                    containers.pop(expected, None)
                output = expected + "\n" if expected in containers else ""
        else:
            output = "".join(identifier + "\n" for identifier in containers)
            output += model["wolf"]["Id"] + "\n"
    elif action == "inspect":
        if (
            model["race"] == "snapshot"
            and model["scenario"]
            and not model["absence_ready"]
        ):
            fault = model["fault"]
            missing = "f" * 64 if fault == "foreign-missing" else expected
            removed = containers[missing]
            if fault != "still-present":
                containers.pop(missing)
            model["absence_ready"] = True
            observed = {**containers, model["wolf"]["Id"]: model["wolf"]}
            rows = [
                observed[identifier] for identifier in args if identifier != missing
            ]
            if fault == "duplicate-row":
                rows.append(rows[0])
            elif fault == "missing-row":
                rows = []
            elif fault == "extra-row":
                rows.append({**removed, "Id": "d" * 64})
            elif fault == "owned-row":
                rows.append(removed)
            elif fault == "incomplete-state":
                rows[0]["State"] = {}
            elif fault == "paused-foreign":
                rows[0]["State"]["Paused"] = True
            elif fault == "running-foreign":
                rows[0]["State"]["Running"] = True
            output = json.dumps(rows)
            if fault == "malformed-json":
                output = "["
            elif fault == "nonlist-json":
                output = "{}"
            elif fault == "empty-json":
                output = ""
            error = "Error: No such object: " + missing + "\n"
            status = 1
            if fault == "unknown-missing":
                error = "Error: No such object: " + "d" * 64 + "\n"
            elif fault == "prefix-missing":
                error = "Error: No such object: " + expected[:12] + "\n"
            elif fault == "extra-error":
                error += "private daemon failure must not escape\n"
            elif fault == "duplicate-error":
                error *= 2
            elif fault == "unrelated-error":
                error = "private daemon failure must not escape\n"
            elif fault == "exit-two":
                status = 2
            elif fault == "success-missing-row":
                status, output, error = 0, "[]", ""
        elif model["race"] == "inspect" and args == [expected]:
            containers.pop(expected, None)
            model["absence_ready"] = True
            status = 1
        elif model["fault"] == "global-inspect":
            containers.pop("f" * 64, None)
            status = 1
        elif model["fault"] == "malformed-inspect" and args == [expected]:
            output = "{}"
        elif model["fault"] == "inspect-failed" and args == [expected]:
            status = 1
        elif model["fault"].startswith("changed-") and args == [expected]:
            observed = json.loads(json.dumps(containers[expected]))
            if model["fault"] == "changed-owner":
                observed["Config"]["Labels"]["io.gow.integration.owner"] = "foreign"
            elif model["fault"] == "changed-image":
                observed["Image"] = "sha256:" + "f" * 64
            else:
                observed["Mounts"][0]["Source"] = "/foreign/home"
            output = json.dumps([observed])
        elif any(
            identifier not in containers and identifier != model["wolf"]["Id"]
            for identifier in args
        ):
            status = 1
            if model["race"] == "completed-lease" and args == [expected]:
                output = "[]\n"
                error = "Error: No such object: " + expected + "\n"
                model["absence_ready"] = True
                if model["fault"] == "lease-daemon-error":
                    error = "daemon authorization failed\n"
                elif model["fault"] == "lease-foreign-id":
                    error = "Error: No such object: " + "f" * 64 + "\n"
                elif model["fault"] == "lease-extra-error":
                    error += "unknown daemon failure\n"
                elif model["fault"] == "lease-exit-two":
                    status = 2
                elif model["fault"] == "lease-malformed-output":
                    output = "{}"
        else:
            observed = {**containers, model["wolf"]["Id"]: model["wolf"]}
            output = json.dumps([observed[identifier] for identifier in args])
    elif action == "exec":
        kind = args[-1]
        tail = ["info"] if kind == "info" else ["list", kind]
        pulse = model["pulse"]
        owned = containers.get(expected)
        if owned is not None and owned["State"].get("Running") is True:
            pulse = model["pulse_live"]
        if args == [
            model["wolf"]["Id"],
            "timeout",
            "5",
            "pactl",
            "--server=" + pulse["server"],
            "--format=json",
            *tail,
        ] and kind in ("info", "sinks", "sources", "modules"):
            output = json.dumps(pulse[kind])
        else:
            status = 2
    elif action in ("stop", "rm"):
        identifier = args[-1]
        model["effects"].append({"operation": action, "id": identifier})
        if identifier != expected or identifier not in containers:
            status = 1
        elif model["race"] == action:
            containers.pop(identifier)
            model["absence_ready"] = True
            status = 1
        elif model["fault"] == action + "-failed":
            model["absence_ready"] = True
            status = 1
        elif action == "stop":
            containers[identifier]["State"]["Running"] = False
        else:
            containers.pop(identifier)
    else:
        status = 2
    path.write_text(json.dumps(model), encoding="utf-8")
    sys.stdout.write(output)
    sys.stderr.write(error)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
