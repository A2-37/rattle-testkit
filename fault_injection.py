"""Exercise deterministic faults in a disposable single-reservation driver."""
import argparse
import json
from pathlib import Path

from concurrency import execute, rows
from testkit import deadline, publish_text


PLANS = ("control", "delay", "offline", "invalid", "duplicate",
         "interrupted", "transient", "exhausted", "lost-reply")
EVENTS = ("committed", "replayed", "rejected", "unavailable", "late",
          "retryable", "interrupted", "ack_lost")
SUCCESS = ("committed", "recovered", "deduplicated")
MATCHED = (*SUCCESS, "unavailable", "rejected", "budget_exhausted", "commit_unconfirmed")


def expected(plan, budget):
    """Independent model of one delivery key and an inclusive attempt budget."""
    if plan == "exhausted":
        return ["retryable"] * budget
    return {
        "control": ["committed"],
        "delay": ["late", "committed"],
        "offline": ["unavailable"],
        "invalid": ["rejected"],
        "duplicate": ["committed", "replayed"],
        "interrupted": ["interrupted", "committed"],
        "transient": ["retryable", "committed"],
        "lost-reply": ["ack_lost", "replayed"],
    }[plan][:budget]


def evaluate(plan, budget, events):
    if not events or len(events) > budget:
        raise ValueError("incomplete timeline")
    names = [item["event"] for item in events]
    if names != expected(plan, budget):
        return "unexpected_sequence"
    stock = 20
    for item in events:
        if item["before"] != stock:
            return "state_changed"
        if item["event"] in ("committed", "ack_lost"):
            stock -= 3
        if item["after"] != stock:
            return "state_changed"
        if item["event"] == "late" and item["at_ns"] < 40000000:
            return "delay_missing"
    if names[-1] == "replayed":
        return "deduplicated" if plan == "duplicate" else "recovered"
    if names[-1] == "committed":
        return "committed" if len(names) == 1 else "recovered"
    if names[-1] in ("rejected", "unavailable"):
        return names[-1]
    if names[-1] == "ack_lost":
        return "commit_unconfirmed"
    return "budget_exhausted"


def decode(raw, elapsed):
    events = []
    for index, code, before, after, ns in rows(raw, 5):
        if (index != len(events) or code >= len(EVENTS) or max(before, after) > 255
                or ns > elapsed or (events and ns < events[-1]["at_ns"])):
            raise ValueError("invalid fault event")
        events.append(dict(attempt=index + 1, event=EVENTS[code], before=before,
                           after=after, at_ns=ns))
    return events


def trial(driver, plan, budget, timeout):
    command = [str(driver), str(PLANS.index(plan)), str(budget)]
    status, code, elapsed, raw = execute(command, timeout, 1024)
    events = []
    if status == "completed":
        events = decode(raw, elapsed)
        status = evaluate(plan, budget, events)
    matched = status in MATCHED
    return dict(scenario=plan, status=status, matched=matched, events=events,
                elapsed_ns=elapsed, exit_code=code)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--driver", required=True, type=Path)
    parser.add_argument("--scenario", choices=(*PLANS, "lab"), default="lab")
    parser.add_argument("--attempts", type=int, choices=range(1, 6), default=3)
    parser.add_argument("--timeout", type=deadline, default=10)
    parser.add_argument("--json-report", type=Path, required=True)
    args = parser.parse_args(argv)
    lab = args.scenario == "lab"
    if args.attempts == 1 and (lab or args.scenario == "duplicate"):
        parser.error("duplicate delivery needs at least two attempts")
    try:
        if (args.timeout > 300 or args.json_report.is_symlink() or args.json_report.exists()):
            raise ValueError("invalid plan or output")
        driver = args.driver.resolve(strict=True)
        results = []
        for plan in PLANS if lab else [args.scenario]:
            result = trial(driver, plan, args.attempts, args.timeout)
            results.append(result)
            print(plan, result["status"])
            if not result["matched"]:
                break
        data = dict(schema="faults-v1", attempts=args.attempts, lab=lab, records=results)
        publish_text(args.json_report, json.dumps(data, indent=2) + "\n")
    except (OSError, RuntimeError, ValueError):
        parser.error("check fault plan, driver response and output path")
    if lab:
        return int(len(results) != len(PLANS) or not all(r["matched"] for r in results))
    return int(results[0]["status"] not in SUCCESS)


if __name__ == "__main__":
    raise SystemExit(main())
