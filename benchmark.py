"""Measure sequential trusted commands or verified uncached Bazel test invocations."""
import argparse
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time

import resource_monitor
from failure_stages import RUNTIME, checked_attempt
from project_cases import unique_fields
from testkit import deadline, publish_text, valid_case_id


ROOT = Path(__file__).resolve().parent
MAX_RUNS = 10000
LABELS = ("case_id", "host_id", "toolchain_id")


def count(value, low=1, high=MAX_RUNS):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("invalid count")
    return value


def validate_plan(plan):
    fields = {*LABELS, "mode", "target", "warmup", "runs", "units", "timeout_seconds"}
    if isinstance(plan, dict) and "resource_mode" in plan:
        fields.add("resource_mode")
        if plan["resource_mode"] not in ("linux-wait4", "unavailable") or plan.get("mode") == "bazel":
            raise ValueError("invalid resource scope")
    if not isinstance(plan, dict) or set(plan) != fields:
        raise ValueError("invalid plan")
    count(plan["warmup"], 0)
    count(plan["runs"])
    count(plan["units"], 1, 10**12)
    for key in LABELS:
        if plan[key] is not None and not valid_case_id(plan[key]):
            raise ValueError("invalid public ID")
    limit = plan["timeout_seconds"]
    if type(limit) not in (float, int) or not 0 < limit <= 86400:
        raise ValueError("invalid deadline")
    mode, target = plan["mode"], plan["target"]
    if mode == "bazel":
        if (not isinstance(target, str) or len(target) > 256
                or not re.fullmatch(r"//(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]*:[A-Za-z0-9_-]+", target)
                or target.endswith((":all", ":all-targets")) or plan["units"] != 1):
            raise ValueError("expected one public Bazel test label")
    elif mode == "inventory":
        if target is not None or plan["units"] > 100000:
            raise ValueError("invalid inventory plan")
    elif mode != "command" or target is not None:
        raise ValueError("invalid measurement mode")


def statistics_for(samples, units):
    """Nearest ranks, with at least one observation per tail interval."""
    times = sorted(value / 1e9 for value in samples)
    n = len(times)
    mean = statistics.mean(times)
    deviation = statistics.stdev(times) if n > 1 else None
    metrics = {"min_s": times[0], "max_s": times[-1], "mean_s": mean,
               "median_s": statistics.median(times), "stdev_s": deviation,
               "cv": deviation / mean if deviation is not None else None,
               "units_per_second": units / mean}
    for percentile in (90, 95, 99):
        index = (n * percentile + 99) // 100 - 1
        metrics[f"p{percentile}_s"] = times[index] if n * (100 - percentile) >= 100 else None
    return metrics


def validate_row(row, mode, resource_mode=None):
    fields = {"status", "exit_code", "elapsed_ns"}
    if mode == "inventory":
        fields.add("work_ns")
    if resource_mode == "linux-wait4":
        fields.add("usage")
    if not isinstance(row, dict) or set(row) != fields:
        raise ValueError("invalid observation fields")
    if resource_mode == "linux-wait4":
        resource_monitor.validate_usage(row["usage"])
    count(row["elapsed_ns"], 1, 2**63 - 1)
    status, code = row["status"], row["exit_code"]
    if mode == "inventory":
        if status == "pass":
            count(row["work_ns"], 1, row["elapsed_ns"])
        elif row["work_ns"] is not None:
            raise ValueError("unexpected driver time")
    valid = ((status == "process_timeout" and code is None)
             or (type(code) is int and (
                 (code == 0 and status == "pass")
                 or (mode in ("command", "inventory") and code != 0 and status == "fail")
                 or (mode == "bazel" and code == 3 and status in ("fail", "test_timeout")))))
    if not valid:
        raise ValueError("contradictory observation")


def assemble(plan, warmups, samples):
    validate_plan(plan)
    for name, rows in (("warmup", warmups), ("runs", samples)):
        if not isinstance(rows, list) or len(rows) != plan[name]:
            raise ValueError("incomplete sample")
        for row in rows:
            validate_row(row, plan["mode"], plan.get("resource_mode"))
    healthy = all(row["status"] == "pass" for row in warmups + samples)
    clock = "work_ns" if plan["mode"] == "inventory" else "elapsed_ns"
    summary = statistics_for([s[clock] for s in samples], plan["units"]) if healthy else None
    return {"schema": "benchmark-v1", "plan": plan, "warmups": warmups,
            "samples": samples, "statistics": summary}


def read_benchmark(path):
    with path.open("rb") as stream:
        raw = stream.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("oversized benchmark")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or set(data) != {"schema", "plan", "warmups", "samples", "statistics"}:
        raise ValueError("invalid benchmark fields")
    canonical = assemble(data["plan"], data["warmups"], data["samples"])
    if data["schema"] != canonical["schema"]:
        raise ValueError("unknown schema")
    # Recompute from observations. Permit tiny cross-version floating-point differences.
    actual, expected = data["statistics"], canonical["statistics"]
    if expected is None:
        if actual is not None:
            raise ValueError("unhealthy sample")
    elif not isinstance(actual, dict) or actual.keys() != expected.keys():
        raise ValueError("invalid statistics")
    else:
        for key, value in expected.items():
            item = actual[key]
            if value is None and item is None:
                continue
            if (value is None or type(item) not in (float, int)
                    or not math.isclose(item, value, rel_tol=1e-12)):
                raise ValueError("inconsistent statistics")
    return canonical


def run_once(plan, command, workspace):
    """Suppress child output. Store no command, working directory or environment."""
    if plan.get("resource_mode") == "linux-wait4":
        elapsed, code, _, usage = resource_monitor.observe(command, plan["timeout_seconds"])
        status = "process_timeout" if code is None else "fail" if code else "pass"
        return dict(elapsed_ns=elapsed, exit_code=code, status=status, usage=usage)
    with tempfile.TemporaryDirectory() as folder:
        record = Path(folder) / "result"
        limit = plan["timeout_seconds"]
        bazel = plan["mode"] == "bazel"
        if bazel:
            command = [sys.executable, str(ROOT / "bazel_attempt.py"), "--diagnose",
                       "--timeout", str(limit), str(workspace), plan["target"], str(record)]
        start = time.perf_counter_ns()
        try:
            code = subprocess.run(command, timeout=limit + 10 if bazel else limit,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        except subprocess.TimeoutExpired:
            code = None
        elapsed = time.perf_counter_ns() - start
        if code is None:
            status = "process_timeout"
        elif bazel:
            value = json.loads(record.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
            kind = checked_attempt(value, {"run": 1, "exit_code": code})["kind"]
            if kind == "process_timeout":
                status, code = kind, None
            elif kind in RUNTIME:
                status = "test_timeout" if kind == "test_timeout" else RUNTIME[kind]
            else:
                raise ValueError("no verified target result")
        else:
            status = "pass" if code == 0 else "fail"
        return dict(elapsed_ns=elapsed, exit_code=code, status=status)


def collect(plan, invoke):
    validate_plan(plan)
    warmups = [invoke() for _ in range(plan["warmup"])]
    samples = [invoke() for _ in range(plan["runs"])]
    return assemble(plan, warmups, samples)


def public_ids(parser):
    for key in LABELS:
        parser.add_argument("--" + key.replace("_", "-"), help="public comparison label")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    public_ids(parser)
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--timeout", type=deadline, default=300)
    parser.add_argument("--resources", action="store_true", help="track Linux child usage for commands")
    parser.add_argument("--units", type=int, default=1, help="verified work units per command")
    parser.add_argument("--rattle-dir", type=Path)
    parser.add_argument("--rattle-target")
    parser.add_argument("--json-report", type=Path, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    target, workspace = args.rattle_target, args.rattle_dir
    if bool(command) == (target is not None) or (target is None) != (workspace is None):
        parser.error("choose a command or both Rattle workspace and target")
    if workspace and not (workspace / "MODULE.bazel").is_file():
        parser.error("expected a prepared inner Rattle module")
    path = args.json_report
    if path.exists() or path.is_symlink() or not path.parent.is_dir():
        parser.error("choose a new report file in an existing directory")
    plan = dict(mode="bazel" if workspace else "command", target=target, units=args.units,
                warmup=args.warmup, runs=args.runs, timeout_seconds=args.timeout,
                **{key: getattr(args, key) for key in LABELS})
    if args.resources:
        if target:
            parser.error("resource accounting requires a direct command or inventory driver")
        plan["resource_mode"] = resource_monitor.method()
    try:
        report = collect(plan, lambda: run_once(plan, command, workspace))
        publish_text(path, json.dumps(report, indent=2, allow_nan=False) + "\n")
    except (OSError, ValueError, OverflowError, KeyError, TypeError, RecursionError):
        parser.error("check plan limits, executable, Bazel evidence and output location")
    if report["statistics"] is None:
        print("Unsuccessful invocation. Performance statistics withheld.")
        return 1
    print(f"{args.warmup} warmups excluded, {args.runs} measured invocations")
    if args.resources:
        print(resource_monitor.describe(report))
    for name, value in report["statistics"].items():
        print(name, "insufficient samples" if value is None else f"{value:.6g}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
