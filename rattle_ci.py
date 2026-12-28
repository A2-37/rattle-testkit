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
from testkit import publish_text
from compare_reports import outcome_counts, read_report, verified_outcome
from dashboard import render
from failure_stages import IncompleteSample, RUNTIME, checked_attempt, describe
from project_cases import read_project, unique_fields, write_junit


ROOT = Path(__file__).resolve().parent
TARGETS = {
    "stack": stack_cases.TARGET,
    "memory": "//bootstrap/image:memory_test",
}
ATTEMPTS = 3


def measure(workspace, target, testkit, label, project=None, diagnostics=None):
    """Keep incomplete results and Bazel's event stream out of history."""
    names = project["case_names"] if project else []
    flags = ["--diagnose"] if diagnostics is not None else []
    print(f"Running {label} for {target}", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        record = Path(tmp) / "outcomes"
        report = Path(tmp) / "report.json"
        # The generic runner counts adapter errors as nonzero commands. Its
        # intermediate rate must not appear as a test rate in diagnostic mode.
        options = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL} if flags else {}
        proc = subprocess.run([
            sys.executable, str(testkit), "--runs", str(ATTEMPTS),
            "--include-timings", "--json-report", str(report), "--",
            sys.executable, str(ROOT / "bazel_attempt.py"), *flags,
            str(workspace), target, str(record), *names,
        ], **options)
        data = read_report(report)
        outcomes = record.read_text(encoding="utf-8").splitlines()
        runs = data["runs"]
        if len(runs) != ATTEMPTS or len(outcomes) != ATTEMPTS:
            raise ValueError("incomplete sample")
        if data.get("target", target) != target:
            raise ValueError("unexpected Testkit target")
        if proc.returncode != int(data["failed"] > 0):
            raise ValueError("unexpected Testkit exit")
        if diagnostics is not None:
            rows = [checked_attempt(json.loads(line, object_pairs_hook=unique_fields), run)
                    for line, run in zip(outcomes, runs)]
            if any(row["kind"] not in RUNTIME for row in rows):
                raise IncompleteSample(rows)
            diagnostics[label] = rows
            outcomes = [RUNTIME[row["kind"]] for row in rows]
        for run, outcome in zip(runs, outcomes):
            if run.get("outcome", outcome) != outcome:
                raise ValueError("conflicting attempt outcomes")
            run["outcome"] = verified_outcome(outcome, run["exit_code"])
        if "case_id" in data or "case_names" in data:
            raise ValueError("unexpected identity in command report")
        if project:
            data.update(project)
        if project or target == stack_cases.TARGET:
            rows = record.with_suffix(".cases").read_text(encoding="utf-8").splitlines()
            if len(rows) != len(runs):
                raise ValueError("incomplete case records")
            for run, row in zip(runs, rows):
                run["case_results" if project else "stack_cases"] = json.loads(row, object_pairs_hook=unique_fields)
        data["target"] = target
        return clean(data, target, project)


def clean(data, target, project=None):
    """Project validated reports onto the fixed set of public artifact fields."""
    if data.get("target") != target or "requested_runs" in data:
        raise ValueError("incompatible baseline")
    if project:
        if (data.get("case_id") != project["case_id"]
                or set(data.get("case_names", [])) != set(project["case_names"])):
            raise ValueError("incompatible project baseline")
    elif "case_id" in data or "case_names" in data:
        raise ValueError("unexpected labeled baseline")
    outcome_counts(data)
    result = {key: data[key] for key in ("result", "passed", "failed", "demo", "target")}
    if project:
        result.update(project)
    result["runs"] = []
    for run in data["runs"]:
        if run["exit_code"] not in (0, 3) or "seconds" not in run:
            raise ValueError("incompatible evidence")
        item = {k: run[k] for k in ("run", "seconds", "exit_code")}
        if "outcome" in run:
            item["outcome"] = run["outcome"]
        if project:
            item["case_results"] = run["case_results"]
        elif target == stack_cases.TARGET and "stack_cases" in run:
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
    project = "case_names" in current
    if project or current["target"] == stack_cases.TARGET:
        title = "Project" if project else "Stack"
        field = "case_results" if project else "stack_cases"
        names = current.get("case_names", stack_cases.CASES)
        lines.extend(["", f"#### {title} case results", ""])
        for run in current["runs"]:
            cases = run.get(field)
            detail = "Case evidence unavailable"
            if cases:
                if project:
                    issues = [f"`{n}` ({cases[n]})" for n in names if cases[n] != "pass"]
                    detail = ", ".join(issues) if issues else "All cases passed"
                else:
                    failures = [f"`{n}`" for n in names if cases[n] == "fail"]
                    detail = "Failed " + ", ".join(failures) if failures else "All four cases passed"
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


def save_diagnostics(folder, samples):
    payload = {"schema": 1, "samples": samples}
    if "setup" in samples:
        payload["kind"] = "setup_failure"
    publish_text(folder / "diagnostics.json", json.dumps(payload, indent=2) + "\n")
    return "\n".join(describe(name, rows) for name, rows in samples.items())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="validate inputs and show the local plan")
    parser.add_argument("--workspace", type=Path, required=True, help="inner Rattle directory")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--target", choices=TARGETS, default="stack")
    selection.add_argument("--project", type=Path, help="trusted project JSON with public case names")
    parser.add_argument("--output", type=Path, required=True, help="new results folder")
    parser.add_argument("--diagnose", action="store_true",
                        help="record sanitized failure stages and raw Bazel exit codes")
    base = parser.add_mutually_exclusive_group()
    base.add_argument("--baseline", type=Path, help="previous candidate.json for the same target")
    base.add_argument("--base-testkit", type=Path, help="trusted base checkout's testkit.py")
    args = parser.parse_args()
    target = TARGETS[args.target]
    logs = os.environ.get("RATTLE_JOB_URL", "")
    diagnostics = {} if args.diagnose else None
    stage = "project configuration" if args.project else "setup"
    try:
        if args.output.exists() or args.output.is_symlink() or not args.output.parent.is_dir():
            parser.error("choose a new output folder")
        project = read_project(args.project) if args.project else None
        if project:
            target = project["target"]
        stage = "setup"
        workspace = args.workspace.resolve()
        if not (workspace / "MODULE.bazel").is_file():
            if args.diagnose and not args.dry_run:
                raise IncompleteSample([])
            parser.error("expected an inner Rattle workspace with MODULE.bazel")
        stage = "baseline"
        previous = None
        source = "saved report"
        if args.baseline:
            previous = clean(read_report(args.baseline), target, project)
        if args.dry_run:
            if args.base_testkit and not args.base_testkit.is_file():
                parser.error("expected a base Testkit script")
            samples = "baseline and candidate" if args.base_testkit else "candidate"
            print(f"Workspace {workspace} | Target {target} | Test cache disabled")
            print(f"Runs {ATTEMPTS} per sample | New samples {samples}")
            return 0
        if args.base_testkit:
            source = "fresh run of the base revision"
            previous = measure(workspace, target, args.base_testkit, "baseline", project, diagnostics)
        stage = "candidate"
        current = measure(workspace, target, ROOT / "testkit.py", "candidate", project, diagnostics)
        stage = "report"
        args.output.mkdir()
        reports = [current]
        if previous:
            reports.insert(0, previous)
            publish_text(args.output / "baseline.json", json.dumps(previous) + "\n")
        publish_text(args.output / "dashboard.html", render(reports))
        if project:
            write_junit(current, args.output / "junit.xml")
        summary, higher = summarize(current, previous, source, logs)
        if diagnostics:
            summary += "\n" + save_diagnostics(args.output, diagnostics)
        publish_text(args.output / "summary.md", summary)
        # A candidate is consumable only once all companion files are complete.
        publish_text(args.output / "candidate.json", json.dumps(current) + "\n")
    except IncompleteSample as failure:
        error = f"Unable to verify {stage}. No complete sample."
        try:
            args.output.mkdir()
            summary = save_diagnostics(args.output, {stage: failure.rows})
            publish_text(args.output / "summary.md", summary)
        except OSError:
            summary = describe(stage, failure.rows) + "Unable to save diagnostics."
        announce(summary, error)
        return 2
    except (OSError, ValueError, RecursionError, OverflowError, TypeError, KeyError):
        error = ("Invalid project configuration. Check the target, case ID and public case names."
                 if stage == "project configuration" else
                 f"Unable to verify {stage} for {target}. Check the workspace, Bazel events and logs.")
        if args.dry_run:
            parser.error(error)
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
