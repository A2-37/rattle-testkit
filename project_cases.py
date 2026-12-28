"""Public project identity and case allowlist for the Rattle runner."""
import json
import re
import xml.etree.ElementTree as ET

from testkit import publish_text, valid_case_id


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field")
    return fields


def validate_project(data):
    target = data.get("target")
    names = data.get("case_names")
    if (not valid_case_id(data.get("case_id"))
            or not isinstance(target, str) or len(target) > 256
            or not re.fullmatch(r"//(?:[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*)?:[A-Za-z0-9_-]+", target)
            or target.endswith((":all", ":all-targets"))
            or not isinstance(names, list) or not 1 <= len(names) <= 128
            or any(not isinstance(n, str) or len(n) > 160 or not re.fullmatch(
                r"[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)+", n) for n in names)
            or len(set(names)) != len(names)):
        raise ValueError("invalid public project fields")


def read_project(path):
    with path.open("rb") as stream:
        raw = stream.read(32769)
    if len(raw) > 32768:
        raise ValueError("oversized project")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or set(data) != {"case_id", "target", "case_names"}:
        raise ValueError("unexpected project fields")
    validate_project(data)
    return data


def junit_tree(report):
    """Emit one suite per attempt, preserving failure even without case details."""
    root = ET.Element("testsuites")
    for run in report["runs"]:
        label = report["case_id"] + "-run-" + str(run["run"])
        suite = ET.SubElement(root, "testsuite", name=label, time=str(run["seconds"]))
        cases = run["case_results"]
        if cases is None:
            # A target verdict cannot tell us which test failed.
            cases = {report["target"]: run["outcome"]}
        failed = skipped = 0
        for name, status in cases.items():
            case = ET.SubElement(suite, "testcase", classname=label, name=name)
            if status == "ignored":
                ET.SubElement(case, "skipped")
                skipped += 1
            elif status != "pass":
                ET.SubElement(case, "failure", type=status, message=status)
                failed += 1
        suite.attrib.update(tests=str(len(cases)), failures=str(failed), skipped=str(skipped), errors="0")
    return root


def write_junit(report, path):
    publish_text(path, ET.tostring(junit_tree(report), encoding="utf-8", xml_declaration=True).decode("utf-8"))
