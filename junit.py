"""Export a saved real Testkit report as one JUnit case per completed attempt."""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET

from compare_reports import read_report
from testkit import publish_text


def export(source, output):
    data = read_report(source)
    expired = sum(bool(r.get("process_timeout")) for r in data["runs"])
    root = ET.Element("testsuite", name="Testkit", tests=str(len(data["runs"])),
                      failures=str(data["failed"] - expired), errors=str(expired), skipped="0")
    for run in data["runs"]:
        case = ET.SubElement(root, "testcase", classname="Testkit", name=f'Attempt {run["run"]}')
        if "seconds" in run:
            case.set("time", str(run["seconds"]))
        if run.get("process_timeout"):
            ET.SubElement(case, "error", type="process_timeout", message="Process deadline exceeded")
        elif run["exit_code"] != 0:
            reason = "Test timeout" if run.get("outcome") == "timeout" else "Nonzero exit"
            ET.SubElement(case, "failure", message=reason)
    publish_text(output, ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        export(args.report, args.output)
    except (OSError, ValueError, OverflowError, RecursionError):
        parser.error("use a valid real report and a new output file on a writable volume")


if __name__ == "__main__":
    main()
