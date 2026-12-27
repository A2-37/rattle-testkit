"""Check case attribution, privacy and older report compatibility offline."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import dashboard
from compare_reports import read_report
from rattle_ci import clean, summarize
from stack_cases import CASES, TARGET, collect, parse


ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples/stack-history"


class StackHistory(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.good = [f"ok      {name}" for name in CASES] + ["4 passed, 0 failed"]
        self.bad = self.good[:3] + [f"FAILED  {CASES[3]}: private message", "3 passed, 1 failed"]

    def test_only_fixed_names_and_outcomes_survive(self):
        self.assertEqual(parse(self.good, 0), dict.fromkeys(CASES, "pass"))
        cases = parse(self.bad, 3)
        self.assertEqual(cases[CASES[3]], "fail")
        self.assertNotIn("private message", json.dumps(cases))

    def test_reject_incomplete_ignored_duplicate_and_inconsistent(self):
        for lines, code in [
            (self.good[1:], 0), (self.good + self.good, 0),
            (["ignored " + CASES[0]] + self.good[1:], 0),
            ([self.good[1]] + self.good[1:], 0),
            (["ok      stack::other"] + self.good[1:], 0),
            (self.good[:-1] + ["3 passed, 1 failed"], 0),
            (self.good, 3), (self.bad, 0),
        ]:
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                parse(lines, code)

    def test_require_matching_local_log_and_fresh_timestamp(self):
        path = self.root / "bazel-testlogs/tests/runner/stack/stack_test/test.log"
        path.parent.mkdir(parents=True)
        path.write_text("\n".join(["Executing tests from " + TARGET, "----"] + self.bad))
        result = {"testActionOutput": [{"name": "test.log", "uri": path.resolve().as_uri()}]}
        self.assertEqual(collect(self.root, result, 3, 0), parse(self.bad, 3))
        self.assertIsNone(collect(self.root, result, 3, path.stat().st_mtime_ns + 1))
        self.assertIsNone(collect(self.root, {}, 3, 0))
        path.write_text(path.read_text().replace(TARGET, "//other:label"))
        self.assertIsNone(collect(self.root, result, 3, 0))
        path.write_text("\n".join(["Executing tests from " + TARGET, "----"] + self.bad))
        result["testActionOutput"][0]["uri"] = "https://example.org/test.log"
        self.assertIsNone(collect(self.root, result, 3, 0))

    def test_archived_regression_and_recovery(self):
        reports = [read_report(EXAMPLES / (name + ".json"))
                   for name in ("baseline", "regression", "recovery")]
        page = dashboard.render(reports)
        self.assertIn("Stack case history", page)
        self.assertEqual(page.count('<span class="fail">'), 2)
        self.assertEqual(page.count('<span class="pass">'), 22)
        self.assertIn(CASES[3], page)
        summary, higher = summarize(clean(reports[1], TARGET), reports[0], "saved report", "")
        self.assertTrue(higher)
        self.assertEqual(summary.count(CASES[3]), 2)

    def test_unavailable_and_legacy_do_not_imply_case_passes(self):
        current = read_report(EXAMPLES / "baseline.json")
        old = read_report(EXAMPLES / "baseline.json")
        for run in old["runs"]:
            del run["stack_cases"]
        self.assertNotIn("Stack case history", dashboard.render([old]))
        current["runs"][0]["stack_cases"] = None
        page = dashboard.render([old, clean(current, TARGET)])
        self.assertEqual(page.count("<b>N/A</b>"), 12)
        self.assertIn("case evidence unavailable", page)
        self.assertEqual(current["passed"], 2)

    def test_timeout_cannot_claim_stack_cases(self):
        data = read_report(EXAMPLES / "regression.json")
        for run in data["runs"]:
            run["outcome"] = "fail"
        data["runs"][0]["outcome"] = "timeout"
        path = self.root / "report.json"
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            read_report(path)
        with self.assertRaises(ValueError):
            clean(data, TARGET)
        data["runs"][0]["stack_cases"] = None
        path.write_text(json.dumps(data))
        page = dashboard.render([clean(read_report(path), TARGET)])
        self.assertEqual(page.count("<b>N/A</b>"), 4)
        self.assertEqual(page.count("<b>Timeout</b>"), 1)

    def test_no_unvalidated_html_or_extra_fields(self):
        data = read_report(EXAMPLES / "baseline.json")
        path = self.root / "report.json"
        for bad in [[], {}, dict.fromkeys(CASES, "<script>"), dict.fromkeys(CASES, "fail"),
                    dict(dict.fromkeys(CASES, "pass"), private="pass")]:
            data["runs"][0]["stack_cases"] = bad
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                read_report(path)

    def test_guard_mismatched_and_invalid_targets(self):
        left = read_report(EXAMPLES / "baseline.json")
        for run in left["runs"]:
            del run["stack_cases"]
        left["case_id"] = "same"
        a, b = self.root / "a.json", self.root / "b.json"
        a.write_text(json.dumps(left))
        html = self.root / "view.html"
        for target in ["//bootstrap/image:memory_test", None, "", [], "a b", "absent", TARGET]:
            right = dict(left, target=target)
            if target == "absent":
                del right["target"]
            b.write_text(json.dumps(right))
            for script, args in [("compare_reports.py", []), ("dashboard.py", ["-o", str(html)])]:
                proc = subprocess.run([sys.executable, str(ROOT / script), str(a), str(b), *args],
                                      capture_output=True, text=True, timeout=15)
                self.assertEqual(proc.returncode, 0 if target == TARGET else 2, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertNotIn("memory_test", proc.stderr)
                if target != TARGET:
                    self.assertFalse(html.exists())
                    self.assertEqual(proc.stdout, "")
