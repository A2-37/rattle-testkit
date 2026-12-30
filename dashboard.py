"""Build an offline dashboard from Testkit reports in oldest-to-newest order."""
import argparse
from pathlib import Path
from statistics import median
from string import Template
import sys

import stack_cases
from testkit import publish_text
from testkit import seed_scope
from compare_reports import matching_cases, outcome_counts, read_report


def seconds(value):
    if value is None:
        return "Unavailable"
    if 0 < value < 0.001:
        return "&lt;0.001 s"
    return f"{value:.3f} s"


def timings(runs):
    """Use only measured durations. The first attempt wins ties."""
    measured = [r for r in runs if "seconds" in r]
    if not measured:
        return None, None, None
    slow = max(measured, key=lambda r: r["seconds"])
    return median(r["seconds"] for r in measured), slow["seconds"], slow["run"]


def rate(report):
    return report["failed"] / len(report["runs"])


def history(reports):
    if len(reports) == 1:
        return ""
    links = []
    for index, report in enumerate(reports, 1):
        failed = report["failed"]
        total = len(report["runs"])
        links.append(
            f'<a href="#report-{index}">Report {index} <strong>{rate(report):.1%} failed</strong>'
            f'<span class="track"><i style="width:{rate(report):.5%}"></i></span>'
            f'<small>{failed} of {total} failed</small></a>')
    return ('<nav aria-label="Failure rates in input order">' + "".join(links) + '</nav>'
            '<p>Oldest to newest as supplied. Compare the same target under similar conditions. '
            'Small samples and early stops can distort rates.</p>')


def attempt(run, maximum):
    number, code, elapsed = run["run"], run["exit_code"], run.get("seconds")
    status = {"pass": "Pass", "fail": "Fail", "timeout": "Timeout"}.get(
        run.get("outcome"), "Fail" if code else "Pass")
    seed = f'<small>Seed {run["seed"]}</small>' if "seed" in run else ""
    if run.get("process_timeout"):
        status, code = "Process timeout", "—"
    bar = ""
    if elapsed is not None:
        width = elapsed / maximum if maximum else 0
        bar = f'<span class="track"><i style="width:{width:.5%}"></i></span>'
    return (f'<tr class="{status.lower().split()[-1]}"><th scope="row">{number}{seed}</th>'
            f'<td><b>{status}</b></td><td>{code}</td><td>{seconds(elapsed)}</td>'
            f'<td aria-hidden="true">{bar}</td></tr>')


def pattern(runs):
    """Describe the observed sequence without guessing the cause."""
    first = recovery = None
    longest = streak = 0
    for run in runs:
        if run["exit_code"] != 0:
            if first is None:
                first = run
            streak += 1
            longest = max(longest, streak)
        else:
            if first is not None and recovery is None:
                recovery = run["run"]
            streak = 0
    if first is None:
        return ""
    following = (f"Next pass on #{recovery}." if recovery is not None
                 else "No later pass recorded.")
    event = "timeout" if first.get("outcome") == "timeout" else "failure"
    if first.get("process_timeout"):
        event = "process timeout"
    return (f'<p class="pattern">First {event} on #{first["run"]}. {following} '
            f'Longest failure streak: {longest}.</p>')


def panel(report, index):
    # Only validated numbers and fixed labels enter the output. Never copy
    # filenames, unknown report keys or user-supplied strings into HTML.
    runs = report["runs"]
    total = len(runs)
    requested = report.get("requested_runs", total)
    passed, failed = report["passed"], report["failed"]
    typical, maximum, slowest = timings(runs)
    first = seconds(runs[0].get("seconds"))
    peak = seconds(maximum)
    if slowest:
        peak += f' <small>#{slowest}</small>'
    status = "Mixed results" if failed and passed else "All failed" if failed else "All passed"
    counts = outcome_counts(report)
    breakdown = ""
    nonzero = "failed"
    if counts is not None:
        nonzero = "unsuccessful"
        if counts["timeout"] == total:
            status = "All timed out"
        elif counts["timeout"] and not passed:
            status = "Failures and timeouts"
        breakdown = (f'<div class="breakdown"><span>Test failures: {counts["fail"]}</span>'
                     f'<span>Timeouts: {counts["timeout"]}</span></div>')
    elif "target" in report:
        breakdown = '<small>Bazel outcomes unavailable. Results reflect exit codes only.</small>'
    deadlines = sum(bool(r.get("process_timeout")) for r in runs)
    if deadlines:
        breakdown = f'<div class="breakdown">Process timeouts: {deadlines}</div>'
        status = "All processes timed out" if deadlines == total else status
        nonzero = "unsuccessful"
    note = ""
    if requested > total:
        note = f'<p class="warning">Stopped early after {total} of {requested} requested attempts.</p>'
    if "timeout_seconds" in report:
        note += f'<p>Process deadline {report["timeout_seconds"]} seconds per invocation.</p>'
    if seed_scope(report) and "replay" in report:
        replay = report["replay"]
        result = "process timeout" if replay.get("process_timeout") else f'exit {replay["exit_code"]}'
        note += (f'<p>Replay of #{replay["run"]} with seed {replay["seed"]} returned '
                 f'{result}. Excluded from the sample.</p>')
        if "outcome" in replay:
            detail = replay.get("case_results", replay.get("stack_cases"))
            cases = (" · ".join(f"{k} {v}" for k, v in detail.items()) if detail
                     else "No case evidence")
            note += f'<p>Verified replay — {replay["outcome"]}. {cases}</p>'
    measured = sum("seconds" in run for run in runs)
    if measured:
        caption = (f"Timed {measured} of {total} attempts, including any build work. "
                   "Median and maximum use measured attempts only.")
    else:
        caption = "No timings recorded. Use <code>--include-timings</code> on a real run to measure duration."
    rows = "".join(attempt(run, maximum) for run in runs)
    toggle = ""
    if passed and failed:
        label = "Failures and timeouts" if deadlines or (counts and counts["timeout"]) else "Failures only"
        toggle = (f'<input id="failed-{index}" type="checkbox">'
                  f'<label for="failed-{index}">{label}</label>')
    return f"""
<section id="report-{index}" aria-labelledby="title-{index}">
  <div class="heading"><h2 id="title-{index}">Report {index}</h2><span>{status}</span></div>
  {note}
  <div class="overview">
    <div class="outcome">
      <small>Observed failure rate</small><strong>{rate(report):.1%}</strong>
      <div class="split" style="--share:{passed / total:.5%}"></div>
      <div class="legend"><span>{passed} passed</span><span>{failed} {nonzero}</span></div>
      {breakdown}
    </div>
    <div class="metrics">
      <div><small>Completed</small><strong>{total}</strong></div>
      <div><small>First attempt</small><strong>{first}</strong></div>
      <div><small>Median time</small><strong>{seconds(typical)}</strong></div>
      <div><small>Slowest</small><strong>{peak}</strong></div>
    </div>
  </div>
  {pattern(runs)}
  <p>{caption}</p>
  <div class="attempts">
    {toggle}
    <h3>Attempts</h3>
    <table aria-label="Report {index} attempts">
      <thead><tr><th>Run</th><th>Result</th><th>Exit</th><th>Duration</th>
      <th aria-hidden="true">Relative to slowest</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>
</section>"""


def case_history(reports):
    """Use only validated public names. Never interpolate log lines."""
    project = "case_names" in reports[0]
    if project:
        for report in reports:
            outcome_counts(report)
    names = reports[0].get("case_names", stack_cases.CASES)
    field = "case_results" if project else "stack_cases"
    title = "Project" if project else "Stack"
    if not any(field in run for report in reports for run in report["runs"]):
        return ""
    headings = []
    rows = {name: [] for name in names}
    missing = False
    for i, report in enumerate(reports, 1):
        headings.append(f'<th scope="col">Report {i}</th>')
        for name in names:
            badges = []
            for run in report["runs"]:
                cases = run.get(field)
                if cases is None:
                    missing = True
                    status = "unknown"
                else:
                    status = cases[name]
                label = {"pass": "Pass", "fail": "Fail", "unknown": "N/A",
                         "timeout": "Case timeout", "ignored": "Ignored"}[status]
                badges.append(f'<span class="{status}"><b>{label}</b></span>')
            rows[name].append('<td>' + " ".join(badges) + '</td>')
    body = "".join(f'<tr><th scope="row"><code>{name}</code></th>{"".join(cells)}</tr>'
                   for name, cells in rows.items())
    warning = ('<p class="warning">N/A means case evidence unavailable. '
               'Check the original runner log.</p>' if missing else "")
    return f"""
<section aria-labelledby="stack-heading">
  <h2 id="stack-heading">{title} case history</h2>
  <p>Each badge represents one attempt in run order. Target results appear below.</p>
  {warning}
  <div class="cases" tabindex="0" role="region" aria-label="{title} cases by report">
    <table aria-label="{title} cases">
      <thead><tr><th scope="col">Case</th>{"".join(headings)}</tr></thead>
      <tbody>{body}</tbody>
    </table>
  </div>
</section>"""


def render(reports):
    if len({report["demo"] for report in reports}) != 1:
        raise ValueError("cannot mix simulated and real reports")
    if not matching_cases(reports):
        raise ValueError("case IDs and targets must match")
    template = Template(Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8"))
    return template.substitute(
        source="Simulated demo" if reports[0]["demo"] else "Command results",
        history=history(reports) + case_history(reports),
        panels="".join(panel(report, i) for i, report in enumerate(reports, 1)),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    parser.add_argument("-o", "--output", type=Path, required=True, help="new .html file")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html":
        parser.error("choose a new .html output file")
    try:
        page = render([read_report(path, allow_demo=True) for path in args.reports])
    except (ValueError, OSError, OverflowError, RecursionError):
        parser.error("use consistent Testkit reports, all real or all simulated, with matching case IDs and targets or none")
    try:
        publish_text(args.output, page)
    except OSError:
        parser.error("cannot write dashboard; choose a new file in an existing directory")
    print("Dashboard saved. Open the HTML file in a browser.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
