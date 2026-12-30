"""Compare observed failure rates in two real Testkit reports for the same test."""
import argparse
from collections import Counter
from fractions import Fraction
import json
import math
from pathlib import Path
import sys

import stack_cases
from project_cases import unique_fields, validate_project
from testkit import seed_scope, valid_case_id


def verified_outcome(verdict, code):
    """A Bazel exit code can confirm a verdict, never identify it on its own."""
    codes = {"pass": 0, "fail": 3, "timeout": 3}
    if not isinstance(verdict, str) or type(code) is not int or codes.get(verdict) != code:
        raise ValueError("missing or inconsistent Bazel outcome")
    return verdict


def outcome_counts(report):
    """Validate Bazel verdicts together. Older reports have none to count."""
    runs = report["runs"]
    replay = report.get("replay")
    evidence = runs + ([replay] if replay else [])
    if "case_names" in report:
        validate_project(report)
        for run in evidence:
            if "stack_cases" in run or "case_results" not in run or "outcome" not in run:
                raise ValueError("incomplete project evidence")
            if run["case_results"] is not None:
                if run["outcome"] == "timeout":
                    raise ValueError("unexpected case evidence for timeout")
                stack_cases.validate(run["case_results"], run["exit_code"], report["case_names"])
    elif any("case_results" in run for run in evidence):
        raise ValueError("missing project identity")
    if not any("outcome" in run for run in runs):
        return None
    if "target" not in report:
        raise ValueError("unexpected Bazel outcome")
    counts = Counter()
    for run in evidence:
        verdict = verified_outcome(run.get("outcome"), run["exit_code"])
        if verdict == "timeout" and run.get("stack_cases") is not None:
            raise ValueError("unexpected case evidence for timeout")
        if run is replay:
            if run.get("stack_cases") is not None:
                stack_cases.validate(run["stack_cases"], run["exit_code"])
        else:
            counts[verdict] += 1
    return counts


def read_report(path, *, allow_demo=False):
    """Validate the reported totals against the actual completed runs."""
    with path.open(encoding="utf-8") as stream:
        data = json.load(stream, object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or type(data.get("demo")) is not bool:
        raise ValueError("missing report type")
    if data["demo"] and not allow_demo:
        raise ValueError("expected a real report")
    if "case_id" in data and (data["demo"] or not valid_case_id(data["case_id"])):
        raise ValueError("invalid case ID")
    if "target" in data:
        target = data["target"]
        if (data["demo"] or not isinstance(target, str) or not target
                or not target.isprintable() or any(c.isspace() for c in target)):
            raise ValueError("invalid target")
    runs = data.get("runs")
    if not isinstance(runs, list) or not runs:
        raise ValueError("no completed runs")
    requested = data.get("requested_runs", len(runs))
    if type(requested) is not int or requested < max(2, len(runs)):
        raise ValueError("invalid requested run count")
    limit = data.get("timeout_seconds")
    if "timeout_seconds" in data and (data["demo"] or type(limit) not in (float, int)
                                    or not math.isfinite(limit) or limit <= 0):
        raise ValueError("invalid process deadline")
    failed = 0
    for index, run in enumerate(runs, 1):
        if not isinstance(run, dict) or type(run.get("run")) is not int or run["run"] != index:
            raise ValueError("invalid run sequence")
        if "process_timeout" in run:
            if (run["process_timeout"] is not True or limit is None or "target" in data
                    or "outcome" in run or "exit_code" not in run or run["exit_code"] is not None):
                raise ValueError("invalid process timeout")
        elif type(run.get("exit_code")) is not int:
            raise ValueError("invalid exit code")
        if "stack_cases" in run:
            if data.get("target") != stack_cases.TARGET:
                raise ValueError("unexpected case evidence")
            if run["stack_cases"] is not None:
                stack_cases.validate(run["stack_cases"], run["exit_code"])
        seconds = run.get("seconds", 0)
        if type(seconds) not in (int, float) or seconds < 0 or not math.isfinite(seconds):
            raise ValueError("invalid duration")
        failed += run["exit_code"] != 0

    seed_scope(data)
    outcome_counts(data)
    if "requested_runs" in data:
        if (failed and (failed != 1 or runs[-1]["exit_code"] == 0)) or (not failed and requested > len(runs)):
            raise ValueError("inconsistent early stopping")

    passed = len(runs) - failed
    label = "ALL PASS" if not failed else "ALL FAIL" if not passed else "MIXED"
    if (type(data.get("passed")) is not int or type(data.get("failed")) is not int
            or data["passed"] != passed or data["failed"] != failed or data.get("result") != label):
        raise ValueError("inconsistent summary")
    return data


def matching_cases(reports):
    # Older reports lack IDs. Never silently mix them with labeled data.
    return len({(r.get("case_id"), r.get("target"), r.get("timeout_seconds"),
                 frozenset(r.get("case_names", [])), seed_scope(r))
                for r in reports}) == 1


def read_counts(path):
    data = read_report(path)
    return data["failed"], len(data["runs"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    reports = []
    for name, path in (("Baseline", args.baseline), ("Candidate", args.candidate)):
        try:
            reports.append(read_report(path))
        except (OSError, ValueError, RecursionError, OverflowError):
            parser.error(f"{name} must be a readable, consistent, non-demo Testkit report")
    if not matching_cases(reports):
        parser.error("case IDs and targets must each match across all reports or be omitted from all. Seed plans and process deadlines must match")
    rates = []
    for name, data in zip(("Baseline", "Candidate"), reports):
        failed, total = data["failed"], len(data["runs"])
        if data.get("requested_runs", total) > total:
            print(f"Warning: {name} stopped early after {total} of {data['requested_runs']} runs",
                  file=sys.stderr)
        print(f"{name}: {failed}/{total} failed ({failed / total:.2%})")
        counts = outcome_counts(data)
        if counts is not None:
            print(f'  Test failures: {counts["fail"]}, timeouts: {counts["timeout"]}')
        elif "target" in data:
            print("  Bazel outcomes unavailable (exit codes only)")
        if "timeout_seconds" in data:
            print("  Process timeouts:", sum(bool(r.get("process_timeout")) for r in data["runs"]))
        rates.append(Fraction(failed, total))

    baseline, candidate = rates
    change = "higher" if candidate > baseline else "lower" if candidate < baseline else "equal"
    print(f"Observed candidate failure rate: {change}")
    return int(candidate > baseline)


if __name__ == "__main__":
    sys.exit(main())
