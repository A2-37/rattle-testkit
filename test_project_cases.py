"""Exercise project reports on every contributor host without a compiler."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import bazel_attempt
from compare_reports import matching_cases, read_report
from dashboard import render
from project_cases import read_project, write_junit
import rattle_ci
import stack_cases


ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples/projects"


class ProjectCases(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "MODULE.bazel").touch()
        self.file = self.root / "project.json"
        self.project = read_project(EXAMPLES / "admission/testkit.json")
        self.names = self.project["case_names"]
        self.target = self.project["target"]
        self.results = dict.fromkeys(self.names, "pass")
        self.report = dict(self.project, demo=False, result="ALL PASS", passed=3, failed=0,
                           runs=[dict(run=i, exit_code=0, seconds=0.1, outcome="pass",
                                      case_results=self.results.copy()) for i in range(1, 4)])

    def test_project_limits_and_duplicate_fields(self):
        for changes in [{"target": t} for t in ("--help", "//../private:x", "//p:all*", "//p:all", "//p:x/y")] + [
                {"case_id": "a b"}, {"case_names": []}, {"case_names": ["a::b"] * 2},
                {"case_names": ["x::<tag>"]}, {"case_names": [None]},
                {"case_names": ["a::b%d" % i for i in range(129)]}, {"log": "private"}]:
            self.file.write_text(json.dumps(dict(self.project, **changes)))
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                read_project(self.file)
        for raw in ['{"target":"//p:t",' + json.dumps(self.project)[1:],
                    " " * 32769 + json.dumps(self.project)]:
            self.file.write_text(raw)
            with self.assertRaises(ValueError):
                read_project(self.file)

    def test_only_declared_names_and_bounded_verdicts_survive(self):
        a, b, c = self.names
        lines = ["ok      " + a, "FAILED  " + b + ": private message", "ignored " + c,
                 "1 passed, 1 failed"]
        results = stack_cases.parse(lines, 3, self.names)
        self.assertEqual(results, {a: "pass", b: "fail", c: "ignored"})
        for bad in [lines[1:], [lines[1]] + lines[1:], ["ok secret::name"] + lines[1:],
                    lines[:-1] + ["2 passed, 1 failed"], ["noise"] + lines]:
            with self.assertRaises(ValueError):
                stack_cases.parse(bad, 3, self.names)
        lines[1] = "FAILED  " + b + ": timed out"
        results = stack_cases.parse(lines, 3, self.names)
        self.assertEqual(results[b], "timeout")
        with self.assertRaises(ValueError):
            stack_cases.parse(lines, 0, self.names)

    def test_round_trip_case_and_target_timeouts_and_recovery(self):
        a, b, c = self.names
        self.report.update(result="MIXED", passed=1, failed=2)
        self.report["runs"][0].update(exit_code=3, outcome="fail",
                                      case_results={a: "timeout", b: "ignored", c: "fail"})
        self.report["runs"][1].update(exit_code=3, outcome="timeout", case_results=None)
        self.file.write_text(json.dumps(self.report))
        data = rattle_ci.clean(read_report(self.file), self.target, self.project)
        self.assertEqual(data, self.report)
        page = render([data])
        for text in ("Project case history", "Case timeout", "Ignored", "N/A", a, b, c):
            self.assertIn(text, page)
        summary, _ = rattle_ci.summarize(data, None, "", "")
        self.assertIn("| 1 | 1 |", summary)
        write_junit(data, self.root / "junit.xml")
        suites = ET.parse(self.root / "junit.xml").getroot()
        self.assertEqual([s.get("tests") for s in suites], ["3", "1", "3"])
        self.assertEqual(len(suites.findall(".//skipped")), 1)
        self.assertEqual(len(suites.findall(".//failure")), 3)
        self.assertEqual(suites[1][0].get("name"), self.target)

    def test_invalid_case_evidence_rejected(self):
        for bad in [dict(case_results={}), dict(case_results=dict(self.results, extra="pass")),
                    dict(case_results=dict.fromkeys(self.names, "timeout")),
                    dict(case_results=dict.fromkeys(self.names, "<script>")),
                    dict(outcome="timeout", exit_code=3), dict(stack_cases=None)]:
            self.report["runs"][0] = dict(self.report["runs"][1], run=1, **bad)
            self.file.write_text(json.dumps(self.report))
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                read_report(self.file)
        for key in ("case_results", "outcome"):
            self.report["runs"][0] = dict(self.report["runs"][1], run=1)
            del self.report["runs"][0][key]
            self.file.write_text(json.dumps(self.report))
            with self.assertRaises(ValueError):
                read_report(self.file)

    def test_identity_checked_before_bazel(self):
        self.assertTrue(matching_cases([self.report, dict(self.report, case_names=self.names[::-1])]))
        for change in [dict(case_id="other"), dict(case_names=["x::other"]), dict(target="//p:test")]:
            other = dict(self.report, **change)
            self.assertFalse(matching_cases([self.report, other]))
            with self.assertRaises(ValueError):
                rattle_ci.clean(other, self.target, self.project)
        for project in (True, False):
            if project:
                data = dict(self.report, case_id="other")
            else:
                data = dict(read_report(ROOT / "examples/stack-history/baseline.json"), case_id="other")
            self.file.write_text(json.dumps(data))
            argv = ["ci", "--workspace", str(self.root), "--baseline", str(self.file),
                    "--output", str(self.root / "out")]
            if project:
                argv.extend(["--project", str(EXAMPLES / "admission/testkit.json")])
            with patch.object(sys, "argv", argv), patch("rattle_ci.measure") as run, \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(rattle_ci.main(), 2)
                run.assert_not_called()
                self.assertFalse((self.root / "out").exists())

    def test_target_pass_without_case_details_never_invents_passes(self):
        for run in self.report["runs"]:
            run["case_results"] = None
        self.assertEqual(render([self.report]).count("<b>N/A</b>"), 9)
        write_junit(self.report, self.root / "missing.xml")
        suites = ET.parse(self.root / "missing.xml").getroot()
        self.assertEqual([case.get("name") for case in suites.iter("testcase")], [self.target] * 3)

    def test_bad_manifest_fails_before_bazel_without_leaking_fields(self):
        self.file.write_text(json.dumps(dict(self.project, target="//private/location:all")))
        argv = ["ci", "--workspace", str(self.root), "--project", str(self.file),
                "--output", str(self.root / "out")]
        with patch.object(sys, "argv", argv), patch("rattle_ci.measure") as run, \
                redirect_stdout(io.StringIO()) as output:
            self.assertEqual(rattle_ci.main(), 2)
            run.assert_not_called()
            self.assertNotIn("private", output.getvalue())
            self.assertFalse((self.root / "out").exists())

    def test_two_project_manifests_through_adapter_and_ci(self):
        for folder in ("packing", "admission"):
            manifest = EXAMPLES / folder / "testkit.json"
            project = read_project(manifest)
            target, names = project["target"], project["case_names"]
            out = self.root / folder
            log = self.root / "bazel-testlogs" / target[2:].replace(":", "/") / "test.log"
            log.parent.mkdir(parents=True)
            statuses = iter([("FAILED", 3), ("TIMEOUT", 3), ("PASSED", 0)])

            def simulate(cmd, **kwargs):
                if cmd[0] == "bazel":
                    status, code = next(statuses)
                    self.assertEqual(cmd[-1], target)
                    lines = ["Executing tests from " + target, "-----"]
                    lines += ["ok " + n for n in names]
                    if code:
                        lines[-1] = "FAILED " + names[-1] + ": private detail"
                    lines.append("2 passed, 1 failed" if code else "3 passed, 0 failed")
                    log.write_text("\n".join(lines))
                    events = next(a.split("=", 1)[1] for a in cmd if a.startswith("--build_event_json_file="))
                    output = [{"name": "test.log", "uri": log.resolve().as_uri()}]
                    Path(events).write_text(json.dumps({"id": {"testResult": {"label": target}},
                        "testResult": {"status": status, "testActionOutput": output}}))
                    return subprocess.CompletedProcess(cmd, code)
                # Run both Python entry points in-process so only Bazel is simulated.
                with patch.object(sys, "argv", cmd[1:]):
                    if cmd[1].endswith("testkit.py"):
                        import testkit
                        return subprocess.CompletedProcess(cmd, testkit.main())
                    return subprocess.CompletedProcess(cmd, bazel_attempt.main())

            argv = ["ci", "--workspace", str(self.root), "--project", str(manifest), "--output", str(out)]
            with patch("subprocess.run", side_effect=simulate), patch.object(sys, "argv", argv), \
                    patch("bazel_attempt.time.time_ns", return_value=0), redirect_stdout(io.StringIO()):
                self.assertEqual(rattle_ci.main(), 1)
            runs = read_report(out / "candidate.json")["runs"]
            self.assertEqual(runs[0]["case_results"][names[-1]], "fail")
            self.assertIsNone(runs[1]["case_results"])
            self.assertEqual(runs[2]["case_results"], dict.fromkeys(names, "pass"))
            for path in out.iterdir():
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("private detail", text)
                self.assertNotIn(str(self.root), text)


if __name__ == "__main__":
    unittest.main()
