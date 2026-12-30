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
import suite_plan
from suite_report import publish_overview
from testkit import MAX_SEED, deadline, publish_text, seed_scope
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


def measure(workspace, target, testkit, label, project=None, diagnostics=None, *, plan=None, replay=False, timeout=None):
    """Keep incomplete results and Bazel's event stream out of history."""
    names = project["case_names"] if project else []
    flags = ["--diagnose"] if diagnostics is not None else []
    seed_args = []
    if plan:
        seed_args = ["--seed", str(plan[1])]
        if plan[0] == "fixed":
            seed_args.append("--fixed-seed")
        flags.append("--forward-seed")
    if timeout is not None:
        flags.extend(["--timeout", str(timeout)])
    print(f"Running {label} for {target}", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        record = Path(tmp) / "outcomes"
        report = Path(tmp) / "report.json"
        # The generic runner counts adapter errors as nonzero commands. Its
        # intermediate rate must not appear as a test rate in diagnostic mode.
        options = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL} if flags else {}
        adapter = [sys.executable, str(ROOT / "bazel_attempt.py"), *flags,
                   str(workspace), target, str(record), *names]
        proc = subprocess.run([
            sys.executable, str(testkit), "--runs", str(ATTEMPTS),
            *seed_args, "--include-timings", "--json-report", str(report), "--", *adapter,
        ], **options)
        data = read_report(report)
        runs = list(data["runs"])
        if len(runs) != ATTEMPTS or seed_scope(data) != plan or "replay" in data:
            raise ValueError("incomplete sample")
        if data.get("target", target) != target:
            raise ValueError("unexpected Testkit target")
        if proc.returncode != int(data["failed"] > 0):
            raise ValueError("unexpected Testkit exit")
        # Do not repeat setup or build failures. Validate the replay through the
        # same adapter and keep it out of the original sample and JUnit totals.
        if replay and data["failed"] and all(r["exit_code"] in (0, 3) for r in runs):
            first = next(r for r in runs if r["exit_code"])
            env = dict(os.environ, TESTKIT_SEED=str(first["seed"]))
            code = subprocess.run(adapter, env=env, **options).returncode
            data["replay"] = {"run": first["run"], "seed": first["seed"], "exit_code": code}
            runs.append(data["replay"])
        outcomes = record.read_text(encoding="utf-8").splitlines()
        if len(outcomes) != len(runs):
            raise ValueError("incomplete outcomes")
        if diagnostics is not None:
            rows = [checked_attempt(json.loads(line, object_pairs_hook=unique_fields), run)
                    for line, run in zip(outcomes, runs)]
            if any(row["kind"] not in RUNTIME for row in rows):
                raise IncompleteSample(rows)
            diagnostics[label] = rows[:ATTEMPTS]
            if len(rows) > ATTEMPTS:
                diagnostics[label + " replay"] = rows[ATTEMPTS:]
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
        if timeout is not None:
            data["timeout_seconds"] = timeout
        return clean(data, target, project, plan, timeout)


def clean(data, target, project=None, plan=None, timeout=None):
    """Project validated reports onto the fixed set of public artifact fields."""
    if (data.get("target") != target or "requested_runs" in data or seed_scope(data) != plan
            or data.get("timeout_seconds") != timeout or (plan and "outcome" not in data["runs"][0])):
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
    if timeout is not None:
        result["timeout_seconds"] = timeout
    if plan:
        result["seed_mode"] = plan[0]
        if "replay" in data:
            result["replay"] = data["replay"]
    result["runs"] = []
    for run in data["runs"]:
        if run["exit_code"] not in (0, 3) or "seconds" not in run:
            raise ValueError("incompatible evidence")
        item = {k: run[k] for k in ("run", "seconds", "exit_code")}
        if plan:
            item["seed"] = run["seed"]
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
    if "seed_mode" in current:
        lines.append("Seeds in order — " + ", ".join(str(r["seed"]) for r in current["runs"]))
        if "replay" in current:
            replay = current["replay"]
            lines.append(f'Replay of attempt {replay["run"]} (seed {replay["seed"]}) — '
                         f'{replay["outcome"]}, excluded from totals.')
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


def save_sample(output, current, previous, project, diagnostics, source, logs=""):
    output.mkdir()
    reports = [current]
    if previous:
        reports.insert(0, previous)
        publish_text(output / "baseline.json", json.dumps(previous) + "\n")
    publish_text(output / "dashboard.html", render(reports))
    if project:
        write_junit(current, output / "junit.xml")
    summary, higher = summarize(current, previous, source, logs)
    if diagnostics:
        summary += "\n" + save_diagnostics(output, diagnostics)
    publish_text(output / "summary.md", summary)
    # A candidate is consumable only once all companion files are complete.
    publish_text(output / "candidate.json", json.dumps(current) + "\n")
    return summary, higher


def run_suite(args, workspace):
    projects = suite_plan.read_suite(args.suite)
    baselines = {}
    if args.baseline:
        suite_plan.check_scope(args.baseline, projects)
        for project in projects:
            candidate = suite_plan.folder(args.baseline, project) / "candidate.json"
            baselines[project["case_id"]] = clean(read_report(candidate), project["target"], project, args.plan, args.timeout)
    if args.dry_run:
        print(f"Workspace {workspace} | Runs {ATTEMPTS} per target | Test cache disabled")
        print(f"Sequential targets {len(projects)} | Fail fast {args.fail_fast}")
        for project in projects:
            print(project["case_id"], project["target"])
        return 0

    args.output.mkdir()
    rows = []
    reports = {}
    result = 0
    for project in projects:
        target = project["target"]
        key = project["case_id"]
        row = {"case_id": key, "target": target, "status": "not_run"}
        rows.append(row)
        if result and args.fail_fast:
            continue
        output = suite_plan.folder(args.output, project)
        diagnostics = {}
        try:
            current = measure(workspace, target, ROOT / "testkit.py", "candidate", project, diagnostics, **args.options)
        except IncompleteSample as failure:
            output.mkdir()
            message = save_diagnostics(output, {"candidate": failure.rows})
            publish_text(output / "summary.md", message)
            row.update(status="incomplete", stages=sorted({r["kind"] for r in failure.rows
                                                          if r["kind"] not in RUNTIME}))
            result = 2
            continue
        reports[key] = current
        previous = baselines.get(key)
        save_sample(output, current, previous, project, diagnostics, "saved report")
        counts = outcome_counts(current)
        row.update(status="complete", passed=counts["pass"], failed=counts["fail"],
                   timeouts=counts["timeout"])
        if current["failed"]:
            result = max(result, 1)

    lines = ["### Rattle suite", ""]
    for row in rows:
        if row["status"] == "complete":
            detail = "{passed} passed, {failed} failed, {timeouts} timed out".format(**row)
        elif row["status"] == "incomplete":
            detail = "Incomplete sample (" + ", ".join(row["stages"]) + ")"
        else:
            detail = "Not run"
        lines.append(f'- `{row["target"]}` - {detail}')
    summary = "\n".join(lines) + "\n"
    publish_text(args.output / "summary.md", summary)
    publish_overview(args.output, rows, reports, baselines)
    publish_text(args.output / "suite.json", json.dumps({"schema": 1, "targets": rows}, indent=2) + "\n")
    announce(summary, "Review suite results" if result else None)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="validate inputs and show the local plan")
    parser.add_argument("--workspace", type=Path, required=True, help="inner Rattle directory")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--target", choices=TARGETS, default="stack")
    selection.add_argument("--project", type=Path, help="trusted project JSON with public case names")
    selection.add_argument("--suite", type=Path, help="trusted suite of project manifests")
    parser.add_argument("--fail-fast", action="store_true", help="stop a suite after an unsuccessful target")
    parser.add_argument("--output", type=Path, required=True, help="new results folder")
    parser.add_argument("--diagnose", action="store_true",
                        help="record sanitized failure stages and raw Bazel exit codes")
    base = parser.add_mutually_exclusive_group()
    base.add_argument("--baseline", type=Path, help="matching candidate.json or completed suite directory")
    base.add_argument("--base-testkit", type=Path, help="trusted base checkout's testkit.py")
    parser.add_argument("--seed", type=int, help="first public TESTKIT_SEED per target")
    parser.add_argument("--fixed-seed", action="store_true")
    parser.add_argument("--replay-failure", action="store_true")
    parser.add_argument("--timeout", type=deadline, metavar="SECONDS", help="Bazel client deadline")
    args = parser.parse_args()
    args.options = {}
    args.plan = None
    if args.timeout is not None:
        args.options["timeout"] = args.timeout
        args.diagnose = True
        if args.dry_run:
            print(f"Bazel process deadline {args.timeout} seconds")
    if args.seed is None and (args.fixed_seed or args.replay_failure):
        parser.error("fixed seeds and replay require --seed")
    if args.seed is not None:
        last = args.seed if args.fixed_seed else args.seed + ATTEMPTS - 1
        if args.seed < 0 or last > MAX_SEED:
            parser.error("the full seed plan must fit unsigned 32-bit integers")
        args.plan = ("fixed", args.seed, None) if args.fixed_seed else ("sequence", args.seed, ATTEMPTS)
        args.options.update(plan=args.plan, replay=args.replay_failure)
        if args.dry_run:
            print(f"Seeds {args.seed} to {last} per target | Replay first failure {args.replay_failure}")
    if args.fail_fast and not args.suite:
        parser.error("--fail-fast requires --suite")
    if args.suite and args.base_testkit:
        parser.error("a suite accepts only a saved baseline directory")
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
            if args.diagnose and not args.dry_run and not args.suite:
                raise IncompleteSample([])
            parser.error("expected an inner Rattle workspace with MODULE.bazel")
        if args.suite:
            stage = "suite"
            return run_suite(args, workspace)
        stage = "baseline"
        previous = None
        source = "saved report"
        if args.baseline:
            previous = clean(read_report(args.baseline), target, project, args.plan, args.timeout)
        if args.dry_run:
            if args.base_testkit and not args.base_testkit.is_file():
                parser.error("expected a base Testkit script")
            samples = "baseline and candidate" if args.base_testkit else "candidate"
            print(f"Workspace {workspace} | Target {target} | Test cache disabled")
            print(f"Runs {ATTEMPTS} per sample | New samples {samples}")
            return 0
        if args.base_testkit:
            source = "fresh run of the base revision"
            previous = measure(workspace, target, args.base_testkit, "baseline", project, diagnostics, **args.options)
        stage = "candidate"
        current = measure(workspace, target, ROOT / "testkit.py", "candidate", project, diagnostics, **args.options)
        stage = "report"
        summary, higher = save_sample(args.output, current, previous, project, diagnostics, source, logs)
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
        if args.suite:
            error = "Unable to verify suite. Check the workspace, manifests, baseline and output."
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
