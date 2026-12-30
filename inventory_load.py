"""Run bounded sequential profiles against the prebuilt stockload Rattle driver."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time

import resource_monitor
from benchmark import collect, validate_plan
from testkit import deadline, publish_text


PROFILES = {
    "load": (1000,),
    "stress": (1000, 10000, 100000),
    "spike": (100, 100000, 100),
    "endurance": (10000,) * 10,
    "volume": (10, 100, 1000, 10000, 100000),
}


def driver_time(raw, units):
    match = re.fullmatch(rb"([1-9][0-9]{0,5}) ([1-9][0-9]{0,18})\r?\n", raw)
    if not match or int(match[1]) != units:
        raise ValueError("unexpected driver response")
    return int(match[2])


def invoke(driver, plan):
    units = plan["units"]
    measured = None
    if plan.get("resource_mode") == "linux-wait4":
        elapsed, code, raw, usage = resource_monitor.observe(
            [str(driver), str(units)], plan["timeout_seconds"], response=True)
        if code == 0:
            measured = driver_time(raw, units)
        status = "process_timeout" if code is None else "fail" if code else "pass"
        return dict(elapsed_ns=elapsed, work_ns=measured, status=status, exit_code=code, usage=usage)
    start = time.perf_counter_ns()
    try:
        child = subprocess.run([str(driver), str(units)], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, timeout=plan["timeout_seconds"])
        elapsed = time.perf_counter_ns() - start
        code = child.returncode
        status = "fail" if code else "pass"
        if code == 0:
            measured = driver_time(child.stdout, units)
    except subprocess.TimeoutExpired:
        elapsed = time.perf_counter_ns() - start
        status, code = "process_timeout", None
    return dict(status=status, exit_code=code, elapsed_ns=elapsed, work_ns=measured)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--driver", type=Path, required=True)
    parser.add_argument("--profile", choices=PROFILES, default="volume")
    parser.add_argument("--host-id", required=True)
    parser.add_argument("--toolchain-id", required=True)
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--timeout", type=deadline, default=30)
    parser.add_argument("--resources", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        driver = args.driver.resolve(strict=True)
        plans = []
        for stage, units in enumerate(PROFILES[args.profile], 1):
            plan = dict(case_id=f"inventory-v1-{args.profile}-{stage:02d}",
                        host_id=args.host_id, toolchain_id=args.toolchain_id,
                        mode="inventory", target=None, units=units, warmup=args.warmup,
                        runs=args.runs, timeout_seconds=args.timeout)
            if args.resources:
                plan["resource_mode"] = resource_monitor.method()
            validate_plan(plan)
            plans.append(plan)
        if len(plans) * (args.warmup + args.runs) > 2000:
            parser.error("at most 2000 invocations per profile")
        args.output.mkdir(mode=0o700)
        for plan in plans:
            report = collect(plan, lambda: invoke(driver, plan))
            path = args.output / (plan["case_id"] + ".json")
            publish_text(path, json.dumps(report, indent=2, allow_nan=False) + "\n")
            stats = report["statistics"]
            if stats is None:
                print("Unsuccessful stage. Stopping the profile.", file=sys.stderr)
                return 1
            if args.resources:
                print(resource_monitor.describe(report))
            print(f'{plan["case_id"]} | {plan["units"]} orders | '
                  f'{stats["median_s"] * 1e6:.3f} us median | '
                  f'{stats["units_per_second"]:.0f} orders/s', flush=True)
    except (OSError, ValueError, RuntimeError, OverflowError):
        parser.error("check driver, timings, public labels, limits and new output directory")
    return 0


if __name__ == "__main__":
    sys.exit(main())
