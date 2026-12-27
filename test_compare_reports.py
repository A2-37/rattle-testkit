import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from compare_reports import read_counts


SCRIPT = Path(__file__).resolve().with_name("compare_reports.py")


class CompareReports(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.baseline = Path(folder.name) / "baseline.json"
        self.candidate = Path(folder.name) / "candidate.json"
        self.report = {
            "demo": False, "result": "MIXED", "passed": 1, "failed": 1,
            "runs": [{"run": 1, "exit_code": 0}, {"run": 2, "exit_code": 7}],
        }
        self.baseline.write_text(json.dumps(self.report), encoding="utf-8")

    def compare(self, expected):
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.baseline), str(self.candidate)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_compares_rates_across_different_run_counts(self):
        for codes, expected, change in [([1, 1, 0], 1, "higher"), ([0, 1, 0, 1], 0, "equal"),
                                        ([0, 1, 0, 1, 0], 0, "lower")]:
            with self.subTest(codes=codes):
                runs = [{"run": i, "exit_code": code, "seconds": 0.25}
                        for i, code in enumerate(codes, 1)]
                data = dict(self.report, runs=runs, passed=codes.count(0), failed=codes.count(1))
                self.candidate.write_text(json.dumps(data), encoding="utf-8")
                output = self.compare(expected)
                self.assertIn("1/2 failed (50.00%)", output)
                self.assertIn(change, output)

    def test_case_ids_checked_before_printing_rates(self):
        labeled = dict(self.report, case_id="stack-1")
        self.baseline.write_text(json.dumps(labeled), encoding="utf-8")
        for data in [self.report, dict(self.report, case_id="Stack-1")]:
            self.candidate.write_text(json.dumps(data), encoding="utf-8")
            output = self.compare(2)
            self.assertIn("case IDs", output)
            self.assertNotIn("Baseline:", output)
        self.candidate.write_text(json.dumps(labeled), encoding="utf-8")
        self.assertIn("equal", self.compare(0))
        for bad in (None, True, [], "", "a/b", "x" * 65):
            self.candidate.write_text(json.dumps(dict(labeled, case_id=bad)), encoding="utf-8")
            with self.assertRaises(ValueError):
                read_counts(self.candidate)

    def test_same_rate_different_bazel_outcomes_and_legacy_history(self):
        runs = [{"run": 1, "exit_code": 0}, {"run": 2, "exit_code": 3}]
        data = dict(self.report, target="//example:test", runs=runs)
        self.baseline.write_text(json.dumps(data))
        runs[0]["outcome"] = "pass"
        runs[1]["outcome"] = "timeout"
        self.candidate.write_text(json.dumps(data))
        output = self.compare(0)
        self.assertIn("Bazel outcomes unavailable", output)
        self.assertIn("Test failures: 0, timeouts: 1", output)
        runs[1]["outcome"] = "fail"
        self.baseline.write_text(json.dumps(data))
        output = self.compare(0)
        self.assertIn("Test failures: 1, timeouts: 0", output)
        self.assertIn("Test failures: 0, timeouts: 1", output)
        self.assertIn("equal", output)

    def test_reject_invalid_partial_or_contradictory_outcomes(self):
        invalid = (None, True, [], {}, "TIMEOUT", "private", "pass", "missing")
        pairs = [("pass", bad) for bad in invalid] + [("timeout", "fail"), ("fail", "timeout")]
        for first, second in pairs:
            with self.subTest(first=first, second=second):
                runs = [{"run": 1, "exit_code": 0, "outcome": first}, {"run": 2, "exit_code": 3}]
                if second != "missing":
                    runs[1]["outcome"] = second
                self.candidate.write_text(json.dumps(dict(self.report, target="//example:test", runs=runs)))
                with self.assertRaises(ValueError):
                    read_counts(self.candidate)
                self.assertNotIn("private", self.compare(2))
        runs = [{"run": 1, "exit_code": 0, "outcome": "pass"},
                {"run": 2, "exit_code": 7, "outcome": "timeout"}]
        self.candidate.write_text(json.dumps(dict(self.report, target="//example:test", runs=runs)))
        with self.assertRaises(ValueError):
            read_counts(self.candidate)

    def test_outcomes_require_a_bazel_target(self):
        runs = [{"run": 1, "exit_code": 0, "outcome": "pass"},
                {"run": 2, "exit_code": 3, "outcome": "timeout"}]
        self.candidate.write_text(json.dumps(dict(self.report, runs=runs)))
        with self.assertRaises(ValueError):
            read_counts(self.candidate)

    def test_completed_fail_fast_does_not_warn(self):
        data = dict(self.report, requested_runs=2)
        self.candidate.write_text(json.dumps(data), encoding="utf-8")
        self.assertNotIn("stopped early", self.compare(0))

    def test_accepts_one_completed_failure(self):
        data = dict(self.report, runs=[{"run": 1, "exit_code": -9}], requested_runs=10,
                    passed=0, result="ALL FAIL")
        self.candidate.write_text(json.dumps(data), encoding="utf-8")
        output = self.compare(1)
        self.assertIn("1/1 failed (100.00%)", output)
        self.assertIn("Candidate stopped early after 1 of 10", output)

    def test_rejects_demo_and_inconsistent_data(self):
        for change in ({"demo": True}, {"demo": 0}, {"failed": True}, {"passed": 2},
                       {"result": "ALL PASS"}, {"runs": []}, {"runs": [None]}, {"requested_runs": 1},
                       {"runs": [{"run": 1, "exit_code": 0}], "requested_runs": 5,
                        "failed": 0, "result": "ALL PASS"},
                       {"runs": [dict(self.report["runs"][0], seconds=-1), self.report["runs"][1]]},
                       {"runs": [{"run": 2, "exit_code": 0}, self.report["runs"][1]]},
                       {"runs": [{"run": 1, "exit_code": False}, self.report["runs"][1]]}):
            with self.subTest(change=change):
                self.candidate.write_text(json.dumps(dict(self.report, **change)), encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_counts(self.candidate)

    def test_invalid_input_returns_two_without_leaking_details(self):
        self.assertNotIn("Traceback", self.compare(2))
        for content in ("private data", json.dumps(dict(self.report, demo=True, note="private data"))):
            self.candidate.write_text(content, encoding="utf-8")
            output = self.compare(2)
            self.assertNotIn("private data", output)
            self.assertNotIn(str(self.candidate), output)
            self.assertNotIn("Traceback", output)
