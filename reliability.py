"""Check the ten-unit shop against independent receipt and inventory invariants."""
import argparse
import json
from pathlib import Path

from concurrency import execute, integer, latency, rows
from testkit import deadline, publish_text


MODES = ("atomic", "stale", "duplicate", "deduplicate", "lost-count")
LAB = ("atomic", "stale", "atomic", "duplicate", "deduplicate", "lost-count", "atomic")
EXPECTED = {
    "atomic": [],
    "stale": ["oversold", "balance"],
    "duplicate": ["duplicate"],
    "deduplicate": [],
    "lost-count": ["counter"],
}


def violations(accepted, distinct, remaining, counter, keys):
    problems = []
    if accepted > 10:
        problems.append("oversold")
    if accepted + remaining != 10:
        problems.append("balance")
    if distinct != accepted:
        problems.append("duplicate")
    if accepted < min(10, keys):
        problems.append("undersold")
    if counter != accepted:
        problems.append("counter")
    return problems


def audit(raw, workers, mode, elapsed):
    lines = raw.splitlines()
    if len(lines) != 101:
        raise ValueError("incomplete trace")
    (remaining, counter), = rows(lines[-1], 2)
    integer(remaining, 0, 10)
    integer(counter, 0, 100)
    seen = set()
    grants = []
    totals = [0] * workers
    times = []
    keys = 5 if mode in ("duplicate", "deduplicate") else 100
    for index, worker, key, grant, ns in rows(b"\n".join(lines[:-1]), 5):
        if (index >= 100 or index in seen or worker != index % workers
                or key != index % keys or grant > 1 or ns > elapsed):
            raise ValueError("incorrect receipt")
        seen.add(index)
        if grant:
            grants.append(key)
            totals[worker] += 1
        times.append(ns)
    problems = violations(len(grants), len(set(grants)), remaining, counter, keys)
    return dict(accepted=len(grants), rejected=100 - len(grants), remaining=remaining,
                sold_counter=counter, distinct=len(set(grants)), by_worker=totals,
                violations=problems, latency=latency(times) if not problems and min(times) else None)


def investigate(driver, workers, scenarios, timeout):
    results = []
    for mode in scenarios:
        status, code, elapsed, raw = execute(
            [str(driver), str(workers), str(MODES.index(mode))], timeout, 14000)
        record = dict(scenario=mode, elapsed_ns=elapsed, status=status, exit_code=code)
        if status == "completed":
            details = audit(raw, workers, mode, elapsed)
            record.update(details)
            record["status"] = "violation" if details["violations"] else "pass"
        record["matched"] = record.get("violations") == EXPECTED[mode]
        results.append(record)
        if status != "completed":
            break
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--driver", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=100)
    parser.add_argument("--scenario", choices=(*MODES, "lab"), default="atomic")
    parser.add_argument("--timeout", type=deadline, default=30)
    parser.add_argument("--json-report", type=Path, required=True)
    args = parser.parse_args(argv)
    lab = args.scenario == "lab"
    scenarios = LAB if lab else (args.scenario,)
    try:
        integer(args.workers, 2 if lab else 1, 100)
        if args.timeout > 300 or args.json_report.exists() or args.json_report.is_symlink():
            raise ValueError("invalid deadline or report")
        records = investigate(args.driver.resolve(strict=True), args.workers, scenarios, args.timeout)
        data = dict(schema="reservations-v1", workers=args.workers, lab=lab, records=records)
        publish_text(args.json_report, json.dumps(data, indent=2) + "\n")
    except (OSError, RuntimeError, ValueError):
        parser.error("check worker count, trusted driver, response and output")
    for r in records:
        print(r["scenario"], r["status"], r.get("accepted"), r.get("violations", []))
    if lab:
        return int(len(records) != len(scenarios) or not all(r["matched"] for r in records))
    return int(records[0]["status"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
