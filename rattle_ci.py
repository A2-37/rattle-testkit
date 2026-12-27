"""Collect verified Bazel attempts, compare outcomes and build an offline report."""
import argparse
from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import stack_cases
from compare_reports import outcome_counts, read_report, verified_outcome
from dashboard import render


ROOT = Path(__file__).resolve().parent
TARGETS = {
    "stack": stack_cases.TARGET,
    "memory": "//bootstrap/image:memory_test",
}
ATTEMPTS = 3


def measure(workspace, target, testkit, label):
    """Keep incomplete results and Bazel's event stream out of history."""
    print(f"Running {label} for {target}", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        record = Path(tmp) / "outcomes"
        report = Path(tmp) / "report.json"
        proc = subprocess.run([
            sys.executable, str(testkit), "--runs", str(ATTEMPTS),
            "--include-timings", "--json-report", str(report), "--",
            sys.executable, str(ROOT / "bazel_attempt.py"), str(workspace), target, str(record),
        ])
        data = read_report(report)
        outcomes = record.read_text(encoding="utf-8").splitlines()
        runs = data["runs"]
        if len(runs) != ATTEMPTS or len(outcomes) != ATTEMPTS:
            raise ValueError("incomplete sample")
        if data.get("target", target) != target:
            raise ValueError("unexpected Testkit target")
        for run, outcome in zip(runs, outcomes):
            if run.get("outcome", outcome) != outcome:
                raise ValueError("conflicting attempt outcomes")
            run["outcome"] = verified_outcome(outcome, run["exit_code"])
        if proc.returncode != int(data["failed"] > 0):
            raise ValueError("unexpected Testkit exit")
        if target == stack_cases.TARGET:
            rows = record.with_suffix(".cases").read_text(encoding="utf-8").splitlines()
            if len(rows) != len(runs):
                raise ValueError("incomplete case records")
            for run, row in zip(runs, rows):
                run["stack_cases"] = json.loads(row)
        data["target"] = target
        return clean(data, target)


def clean(data, target):
    """Project validated reports onto the fixed set of public artifact fields."""
    if data.get("target") != target or "requested_runs" in data:
        raise ValueError("incompatible baseline")
    outcome_counts(data)
    result = {key: data[key] for key in ("result", "passed", "failed", "demo", "target")}
    result["runs"] = []
    for run in data["runs"]:
        if run["exit_code"] not in (0, 3) or "seconds" not in run:
            raise ValueError("incompatible evidence")
        item = {k: run[k] for k in ("run", "seconds", "exit_code")}
        if "outcome" in run:
            item["outcome"] = run["outcome"]
        if target == stack_cases.TARGET and "stack_cases" in run:
            cases = run["stack_cases"]
            if cases is not None:
                stack_cases.validate(cases, run["exit_code"])
            item["stack_cases"] = cases
        result["runs"].append(item)
    return result


def fraction(report):
    return Fraction(report["failed"], len(report["runs"]))


def summarize(current, previous, source, logs):
    lines = [f'### Rattle · `{current["target"]}`', ""]
    if previous:
        lines.append(f"Baseline source: {source}.")
    else:
        lines.append("First sample. No comparison available.")
    lines.extend(["", "| Sample | Failed / completed | Failure rate | Test failures | Timeouts | Failed attempts |",
                  "| --- | ---: | ---: | ---: | ---: | --- |"])
    for label, report in (("Baseline", previous), ("Candidate", current)):
        if report is None:
            continue
        counts = outcome_counts(report)
        split = f'{counts["fail"]} | {counts["timeout"]}' if counts is not None else "N/A | N/A"
        failures = ", ".join(
            f'{r["run"]} ({r["outcome"]})' if counts is not None else str(r["run"])
            for r in report["runs"] if r["exit_code"]) or "None"
        total = len(report["runs"])
        lines.append(f'| {label} | {report["failed"]}/{total} | '
                     f'{report["failed"] / total:.1%} | {split} | {failures} |')
    lines.extend(["", "Failure rates include test failures and timeouts. N/A means no recorded Bazel outcomes."])
    if current["target"] == stack_cases.TARGET:
        lines.extend(["", "#### Stack case results", ""])
        for run in current["runs"]:
            cases = run.get("stack_cases")
            detail = "Case evidence unavailable"
            if cases:
                failed = [name for name in stack_cases.CASES if cases[name] == "fail"]
                detail = "Failed " + ", ".join(f"`{n}`" for n in failed) if failed else "All four cases passed"
            lines.append(f'- Attempt {run["run"]} — {detail}')
    higher = previous is not None and fraction(current) > fraction(previous)
    if higher:
        lines.extend(["", "**Observed failure rate increased.** Investigate before merging."])
    lines += ["", "Three uncached attempts per new sample. A small sample cannot prove a regression."]
    if logs:
        lines.append(f"[Open Bazel job logs]({logs})")
    return "\n".join(lines) + "\n", higher


def announce(message, error=None):
    print(message)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write(message + "\n")
        if error:
            print(f"::error title=Rattle Bazel check::{error}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True, help="inner Rattle directory")
    parser.add_argument("--target", choices=TARGETS, default="stack")
    parser.add_argument("--output", type=Path, required=True, help="new results folder")
    base = parser.add_mutually_exclusive_group()
    base.add_argument("--baseline", type=Path, help="previous candidate.json for the same target")
    base.add_argument("--base-testkit", type=Path, help="trusted base checkout's testkit.py")
    args = parser.parse_args()
    target = TARGETS[args.target]
    logs = os.environ.get("RATTLE_JOB_URL", "")
    stage = "setup"
    try:
        workspace = args.workspace.resolve()
        if not (workspace / "MODULE.bazel").is_file():
            parser.error("expected an inner Rattle workspace with MODULE.bazel")
        if args.output.exists() or args.output.is_symlink():
            parser.error("choose a new output folder")
        stage = "baseline"
        previous = None
        source = "saved report"
        if args.baseline:
            previous = clean(read_report(args.baseline), target)
        elif args.base_testkit:
            source = "fresh run of the base revision"
            previous = measure(workspace, target, args.base_testkit, "baseline")
        stage = "candidate"
        current = measure(workspace, target, ROOT / "testkit.py", "candidate")
        stage = "report"
        args.output.mkdir()
        reports = []
        for name, data in (("baseline", previous), ("candidate", current)):
            if data:
                reports.append(data)
                (args.output / (name + ".json")).write_text(json.dumps(data) + "\n", encoding="utf-8")
        (args.output / "dashboard.html").write_text(render(reports), encoding="utf-8")
        summary, higher = summarize(current, previous, source, logs)
        (args.output / "summary.md").write_text(summary, encoding="utf-8")
    except (OSError, ValueError, RecursionError, OverflowError):
        error = f"Unable to verify {stage} for {target}. Check the workspace, Bazel events and logs."
        announce(error + (f" [Job log]({logs})" if logs else ""), error)
        return 2

    error = None
    if current["failed"]:
        reason = "Observed failure rate increased" if higher else "Unsuccessful test attempts"
        counts = outcome_counts(current)
        detail = f' Test failures: {counts["fail"]}, timeouts: {counts["timeout"]}.' if counts else ""
        error = f'{reason} for {target}: {current["failed"]}/{len(current["runs"])} failed.{detail} {logs}'
    announce(summary, error)
    return int(bool(error))


if __name__ == "__main__":
    sys.exit(main())
