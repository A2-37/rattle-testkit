"""Read selected action wall times from a single private Bazel build event stream."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys

from project_cases import unique_fields


ACTIONS = ("RattleInterface", "RattleBodies", "RattleObject", "RattleTheorem", "RattleVerdict")
MAX_LINE = 8 * 1024 * 1024


def timestamp(value):
    """Parse Bazel UTC timestamps without rounding fractional seconds."""
    match = re.fullmatch(r"([0-9-]{10}T[0-9:]{8})(?:\.([0-9]{1,9}))?Z", value)
    if not match:
        raise ValueError("invalid timestamp")
    moment = datetime.strptime(match[1], "%Y-%m-%dT%H:%M:%S")
    delta = moment - datetime(1970, 1, 1)
    return (delta.days * 86400 + delta.seconds) * 10**9 + int((match[2] or "").ljust(9, "0"))


def measurements(events, target):
    times = {name: [] for name in ACTIONS}
    configurations = set()
    completed = None
    finished = last = False
    while True:
        line = events.readline(MAX_LINE + 1)
        if not line:
            break
        if last or len(line) > MAX_LINE:
            raise ValueError("unexpected or oversized event")
        row = json.loads(line.decode("utf-8"), object_pairs_hook=unique_fields)
        last = row.get("lastMessage") is True
        event = row["id"]
        if "finished" in row:
            result = row["finished"]
            code = result["exitCode"]
            if (finished or result["overallSuccess"] is not True or code["name"] != "SUCCESS"
                    or code.get("code", 0) != 0):
                raise ValueError("expected one successful build")
            finished = True
        done = event.get("targetCompleted", {})
        if done.get("label") == target:
            if completed is not None or row["completed"]["success"] is not True:
                raise ValueError("expected one successful target")
            completed = done["configuration"]["id"]
        action_id = event.get("actionCompleted", {})
        action = row.get("action", {})
        name = action.get("type")
        if name not in times or target not in (action_id.get("label"), action.get("label")):
            continue
        if (action_id.get("label") != target or action.get("label") != target
                or action["success"] is not True or action_id["configuration"] != action["configuration"]):
            raise ValueError("inconsistent action")
        configurations.add(action["configuration"]["id"])
        duration = timestamp(action["endTime"]) - timestamp(action["startTime"])
        if duration <= 0:
            raise ValueError("missing positive duration")
        times[name].append(duration)
    if not (last and finished and completed) or configurations - {completed}:
        raise ValueError("incomplete or mismatched evidence")
    return times


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", type=Path)
    parser.add_argument("target", help="exact Bazel label including the target name")
    args = parser.parse_args(argv)
    try:
        with args.events.open("rb") as stream:
            times = measurements(stream, args.target)
    except (OSError, KeyError, TypeError, ValueError, RecursionError, AttributeError):
        parser.error("check the private event stream, requested target and build result")
    print(json.dumps({"action_durations_ns": times}, indent=2))
    if not any(times.values()):
        print("No selected actions observed. Check caching and event settings.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
