"""Publish a suite overview from the same verified samples as the target pages."""
from html import escape
from pathlib import Path
from string import Template
import xml.etree.ElementTree as ET

from failure_stages import LABELS
from project_cases import junit_tree
from testkit import publish_text


def status(row):
    if row["status"] == "not_run":
        return "skip", "Not run"
    if row["status"] == "incomplete":
        return "incomplete", " / ".join(LABELS[k] for k in row["stages"]) or "Incomplete sample"
    if row["failed"] and row["timeouts"]:
        return "fail", "Failure and timeout"
    if row["failed"]:
        return "fail", "Test failure"
    if row["timeouts"]:
        return "timeout", "Test timeout"
    return "pass", "Passed"


def junit(rows, reports):
    root = ET.Element("testsuites", name="Rattle suite")
    for row in rows:
        key = row["case_id"]
        if row["status"] == "complete":
            root.extend(junit_tree(reports[key]))
            continue
        # One target-level record, without inventing a runtime case or attempt.
        skip = row["status"] == "not_run"
        suite = ET.SubElement(root, "testsuite", name=key, tests="1", failures="0",
                              errors="0" if skip else "1", skipped="1" if skip else "0")
        case = ET.SubElement(suite, "testcase", classname=key, name=row["target"])
        ET.SubElement(case, "skipped" if skip else "error", message=status(row)[1])
    for field in ("tests", "failures", "errors", "skipped"):
        root.set(field, str(sum(int(s.get(field, "0")) for s in root)))
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")


def overview(rows, reports, baselines):
    lines = []
    counts = {"green": 0, "failed": 0, "incomplete": 0, "skip": 0}
    for row in rows:
        state, label = status(row)
        key = row["case_id"]
        counts[{"pass": "green", "timeout": "failed", "fail": "failed"}.get(state, state)] += 1
        link = "—"
        baseline = "—"
        if state != "skip":
            if state == "incomplete":
                link = f'<a href="target-{key}/diagnostics.json">Diagnostics</a>'
            else:
                link = f'<a href="target-{key}/dashboard.html">Case history</a>'
                if key in baselines:
                    old = baselines[key]
                    new = reports[key]
                    baseline = (f'{old["failed"]}/{len(old["runs"])} → '
                                f'{new["failed"]}/{len(new["runs"])}')
        columns = (("passed", "Passes"), ("failed", "Failures"), ("timeouts", "Timeouts"))
        nums = "".join(f'<td data-label="{title}">{row.get(field, "—")}</td>'
                       for field, title in columns)
        lines.append(f'<tr><th scope="row">{escape(key)}<code>{escape(row["target"])}</code></th>'
                     f'<td><span class="{state}">{escape(label)}</span></td>{nums}'
                     f'<td data-label="Unsuccessful · Before → now">{baseline}</td><td>{link}</td></tr>')
    template = Template(Path(__file__).with_name("suite.html").read_text(encoding="utf-8"))
    total = "1 target" if len(rows) == 1 else f"{len(rows)} targets"
    return template.substitute(total=total, rows="\n".join(lines), **counts)


def publish_overview(output, rows, reports, baselines):
    publish_text(output / "dashboard.html", overview(rows, reports, baselines))
    publish_text(output / "junit.xml", junit(rows, reports))
