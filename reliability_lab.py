"""Create a complete reliability exercise from synthetic fixtures or trusted local drivers."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import concurrency
import endurance
import fault_injection as faults
from reliability_dashboard import render
from reliability_reports import read, require
from testkit import publish_text
from watchdog import Progress


ROOT = Path(__file__).resolve().parent


def demo_workers(extra=0):
    levels = [1, 2, 4, 8, 16]
    batches = []
    for n, elapsed in zip(levels, (12, 7, 5, 4, 5)):
        ns = (elapsed + extra) * 1000000
        lines = []
        for index in range(100):
            value = (11 + index * 37) % 256
            lines.append(f"{index} {index % n} {value} {sum(range(value))} {100 + n + index}")
        result = concurrency.analyze("\n".join(lines).encode(), n, 100, 11, ns)
        batches.append(dict(worker_count=n, trial=1, elapsed_ns=ns, exit_code=0, **result))
    return dict(schema="workers-v1", levels=levels, requests=100, runs=1, timeout_s=30,
                seed=11, batches=batches)


def demo_shop():
    records = []
    for scenario, grants, left, sold, distinct, issues in [
        ("atomic", 10, 0, 10, 10, []), ("stale", 100, 9, 100, 100, ["oversold", "balance"]),
        ("atomic", 10, 0, 10, 10, []), ("duplicate", 10, 0, 10, 5, ["duplicate"]),
        ("deduplicate", 5, 5, 5, 5, []), ("lost-count", 10, 0, 1, 10, ["counter"]),
        ("atomic", 10, 0, 10, 10, []),
    ]:
        records.append(dict(scenario=scenario, accepted=grants, remaining=left,
                            by_worker=[int(i < grants) for i in range(100)], latency=None,
                            rejected=100-grants, sold_counter=sold, distinct=distinct,
                            elapsed_ns=15000000, exit_code=0, matched=True, violations=issues,
                            status="violation" if issues else "pass"))
    return dict(schema="reservations-v1", lab=True, workers=100, records=records)


def demo_faults():
    records = []
    for plan in faults.PLANS:
        events = []
        stock = 20
        for i, event in enumerate(faults.expected(plan, 3), 1):
            before = stock
            if event in ("committed", "ack_lost"):
                stock -= 3
            events.append(dict(attempt=i, event=event, before=before, after=stock, at_ns=i*40000000))
        records.append(dict(scenario=plan, status=faults.evaluate(plan, 3, events), matched=True,
                            elapsed_ns=125000000, exit_code=0, events=events))
    return dict(schema="faults-v1", lab=True, attempts=3, records=records)


def demo_progress():
    state = Progress()
    for i, line in enumerate((b"progress 0 1", b"progress 1 1", b"wait 0 1", b"wait 1 0")):
        state.record(line, i / 100)
    return dict(schema="progress-v1", scenario="cycle", idle_s=2, worker_limit_s=5, timeout_s=15,
                status="circular_wait", exit_code=None, elapsed_s=2.05, counts=state.counts,
                events=state.events)


def demo_soak():
    samples = []
    count = 0
    for i, increment in enumerate([48, 49, 51, 46, 42, 40], 1):
        count += increment * 1000
        samples.append(dict(at_s=i*5, interval_s=5, cpu_s=i*.5, rss_kib=1000+i*100,
                            workers=[count]*4, requests_per_s=increment*800, errors=0))
    return dict(schema="endurance-v1", seconds=30, status="pass", exit_code=0,
                samples=samples, summary=endurance.summarize(samples))


def simulate(folder, timed):
    soak = demo_soak()
    if timed:
        command = [sys.executable, str(ROOT / "examples/soak/probe.py")]
        soak = endurance.monitor(command, 30)
        require(soak["status"] == "pass" and sum(soak["samples"][-1]["workers"]) == 120000)
    paths = []
    for name, report in (("baseline", demo_workers(1)), ("workers", demo_workers()),
                         ("shop", demo_shop()), ("faults", demo_faults()),
                         ("cycle", demo_progress()), ("endurance", soak)):
        path = folder / (name + ".json")
        publish_text(path, json.dumps(dict(report, simulation=True), indent=2) + "\n")
        paths.append(path)
    return paths


def live(folder, root):
    paths = []

    def run(name, program, package, *options, expected=None):
        path = folder / (name + ".json")
        command = [sys.executable, str(ROOT / (program + ".py")),
                   "--driver", str(root / package / package), "--json-report", str(path), *options]
        result = subprocess.run(command)
        require(result.returncode == int(expected is not None))
        data, simulated = read(path)
        require(not simulated and (expected is None or data["status"] == expected))
        paths.append(path)

    for name in ("baseline", "workers"):
        run(name, "concurrency", "workers", "--workers", "1", "2", "4", "8", "16")
    run("shop", "reliability", "reservations", "--scenario", "lab")
    run("faults", "fault_injection", "recovery")
    run("control", "watchdog", "waitgraph")
    run("cycle", "watchdog", "waitgraph", "--scenario", "cycle", expected="circular_wait")
    run("repair", "watchdog", "waitgraph", "--scenario", "healthy")
    run("endurance", "endurance", "soak")
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="render synthetic examples")
    mode.add_argument("--driver-root", type=Path, help="prepared bazel-bin/examples directory")
    parser.add_argument("--timed-smoke", action="store_true", help="30-second Python collector check")
    parser.add_argument("--output", type=Path, required=True, help="new private directory")
    args = parser.parse_args(argv)
    if args.timed_smoke and not args.demo:
        parser.error("timed smoke is a Python simulation")
    try:
        folder = args.output
        folder.mkdir(mode=0o700)
        paths = simulate(folder, args.timed_smoke) if args.demo else live(folder, args.driver_root)
        publish_text(folder / "index.html", render(paths[1:], paths[0]))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        print("Exercise incomplete. Check drivers, expected outcomes and new destination.", file=sys.stderr)
        return 2
    print("Python simulation." if args.demo else "Driver exercise matched.", "Open index.html locally.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
