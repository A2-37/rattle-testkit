"""Run a trusted, single-process threaded driver at several worker counts."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

from benchmark import statistics_for
from testkit import MAX_SEED, deadline, publish_text


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("integer out of bounds")
    return value


def check_plan(workers, requests, seed, runs, timeout):
    integer(requests, 1, 10000)
    integer(seed, 0, MAX_SEED)
    integer(runs, 1, 100)
    if (not workers or len(workers) > 10 or len(set(workers)) != len(workers)
            or requests * runs * len(workers) > 100000 or not 0 < timeout <= 300):
        raise ValueError("invalid workload")
    for count in workers:
        integer(count, 1, min(100, requests))


def execute(command, timeout, limit):
    """Collect only a bounded response from a trusted driver with no subprocesses."""
    with tempfile.TemporaryFile() as stream:
        start = time.monotonic_ns()
        try:
            result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=stream,
                                    stderr=subprocess.DEVNULL, timeout=timeout)
        except subprocess.TimeoutExpired:
            return "process_timeout", None, time.monotonic_ns() - start, b""
        elapsed = time.monotonic_ns() - start
        if result.returncode:
            return "driver_failure", result.returncode, elapsed, b""
        stream.seek(0)
        raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("excess driver output")
        return "completed", 0, elapsed, raw


def rows(raw, fields):
    for line in raw.splitlines():
        if len(line) > 128 or not re.fullmatch(rb"[0-9]{1,19}( [0-9]{1,19})*", line):
            raise ValueError("unexpected driver output")
        row = list(map(int, line.split()))
        if len(row) != fields:
            raise ValueError("unexpected record")
        yield row


def latency(durations):
    # Operation times can overlap. Throughput uses whole-process time instead.
    metrics = statistics_for(durations, 1)
    return {key: metrics[key] for key in ("median_s", "p95_s", "p99_s")}


def analyze(raw, workers, requests, seed, elapsed):
    completed = [0] * workers
    failed = [0] * workers
    seen = set()
    durations = []
    for index, worker, value, answer, ns in rows(raw, 5):
        if (index >= requests or index in seen or worker != index % workers
                or value != (seed + index * 37) % 256 or ns > elapsed):
            raise ValueError("mismatched operation")
        seen.add(index)
        completed[worker] += 1
        failed[worker] += int(answer != value * (value - 1) // 2)
        durations.append(ns)
    if len(seen) != requests:
        raise ValueError("missing operation")
    stats = None
    if not any(failed) and min(durations) > 0:
        stats = dict(latency(durations), requests_per_s=requests * 1e9 / elapsed)
    return dict(status="wrong_answer" if any(failed) else "pass", statistics=stats,
                workers=[dict(id=i, completed=completed[i], failed=failed[i])
                         for i in range(workers)])


def batch(driver, workers, requests, seed, timeout):
    command = [str(driver), str(workers), str(requests), str(seed)]
    status, code, elapsed, raw = execute(command, timeout, requests * 130)
    detail = dict(status=status, workers=None, statistics=None)
    if status == "completed":
        detail = analyze(raw, workers, requests, seed, elapsed)
    return dict(worker_count=workers, elapsed_ns=elapsed, exit_code=code, **detail)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--driver", required=True, type=Path)
    parser.add_argument("--workers", nargs="+", type=int, default=[1, 2, 4, 8, 16])
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--timeout", type=deadline, default=30)
    parser.add_argument("--json-report", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        check_plan(args.workers, args.requests, args.seed, args.runs, args.timeout)
        driver = args.driver.resolve(strict=True)
        if args.json_report.exists() or args.json_report.is_symlink():
            parser.error("choose a fresh report path")
        batches = []
        for count in args.workers:
            for trial in range(1, args.runs + 1):
                record = batch(driver, count, args.requests, args.seed, args.timeout)
                batches.append(dict(record, trial=trial))
                print(f"{count} workers · trial {trial} · {record['status']}")
                if record["status"] != "pass":
                    break
            if batches[-1]["status"] != "pass":
                break
        data = dict(schema="workers-v1", requests=args.requests, seed=args.seed,
                    levels=args.workers, runs=args.runs, timeout_s=args.timeout, batches=batches)
        publish_text(args.json_report, json.dumps(data, indent=2) + "\n")
        return int(batches[-1]["status"] != "pass")
    except (OSError, RuntimeError, ValueError):
        parser.error("check plan, driver response and new output path")


if __name__ == "__main__":
    raise SystemExit(main())
