"""Offline dashboard checks. The Bazel stand-in does not build Rattle."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import call, patch

import dashboard
import testkit


class Dashboard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.report = self.root / "private-name.json"
        self.output = self.root / "view.html"
        self.data = {
            "demo": False, "result": "MIXED", "passed": 2, "failed": 1,
            "runs": [{"run": 1, "exit_code": 0, "seconds": 9},
                     {"run": 2, "exit_code": 7, "seconds": 1},
                     {"run": 3, "exit_code": 0, "seconds": 2}],
        }
        self.write()

    def write(self):
        self.report.write_text(json.dumps(self.data), encoding="utf-8")

    def invoke(self, *extra, expected=0):
        script = Path(dashboard.__file__).resolve()
        result = subprocess.run(
            [sys.executable, str(script), str(self.report), *map(str, extra), "-o", str(self.output)],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertNotIn(str(self.root), result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return self.output.read_text(encoding="utf-8") if not expected else result.stderr

    def test_intermittent_command(self):
        # Exercise the real subprocess path with deterministic failures.
        self.report.unlink()
        program = """from pathlib import Path
count = Path("attempt")
number = int(count.read_text()) + 1 if count.exists() else 1
count.write_text(str(number))
raise SystemExit(7 if number in (2, 3, 5) else 0)
"""
        result = subprocess.run(
            [sys.executable, str(Path(testkit.__file__).resolve()), "--runs", "5",
             "--include-timings", "--json-report", str(self.report),
             "--", sys.executable, "-c", program],
            cwd=self.root, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 1, result.stderr)
        page = self.invoke()
        for text in ("60.0%", "First failure on #2.", "Next pass on #4.",
                     "Longest failure streak: 2.", "Timed 5 of 5"):
            self.assertIn(text, page)
        self.assertEqual(page.count("<td>7</td>"), 3)

    def test_no_recovery_in_observed_sample(self):
        self.assertEqual(dashboard.pattern([{"exit_code": 0, "run": 1}]), "")
        self.assertIn("No later pass recorded", dashboard.pattern(self.data["runs"][:2]))

    def test_slow_first_attempt_and_failure(self):
        self.assertEqual(dashboard.timings(self.data["runs"]), (2, 9, 1))
        page = self.invoke()
        for label in ("33.3%", "First attempt</small><strong>9.000 s", "2.000 s",
                      "#1", "Failures only", "<td>7</td>", "2 passed", "1 failed"):
            self.assertIn(label, page)

    def test_bazel_fail_timeout_and_recovery_with_legacy_history(self):
        self.data.update(target="//example:test", passed=1, failed=2)
        self.data["runs"][0]["exit_code"] = self.data["runs"][1]["exit_code"] = 3
        self.write()
        current = self.root / "current.json"
        for run, verdict in zip(self.data["runs"], ["fail", "timeout", "pass"]):
            run.update(outcome=verdict, log="private-log")
        current.write_text(json.dumps(self.data))
        page = self.invoke(current)
        legacy, latest = page.split('<section id="report-2"')
        self.assertIn("Bazel outcomes unavailable", legacy)
        self.assertNotIn("<b>Timeout</b>", legacy)
        for text in ("Test failures: 1", "Timeouts: 1", "66.7%", "Next pass on #3.",
                     "Longest failure streak: 2.", "Timed 3 of 3", 'id="failed-2"'):
            self.assertIn(text, latest)
        self.assertLess(latest.index("<b>Fail</b>"), latest.index("<b>Timeout</b>"))
        self.assertLess(latest.index("<b>Timeout</b>"), latest.index("<b>Pass</b>"))
        self.assertEqual(latest.count("<td>3</td>"), 2)
        self.assertNotIn("private-log", page)
        self.assertNotIn("//example:test", page)

    def test_bazel_timeout_only_and_untrusted_outcome(self):
        self.data.update(target="//example:test", result="ALL FAIL", passed=0, failed=3)
        for run in self.data["runs"]:
            run.update(exit_code=3, outcome="timeout")
        self.data["runs"][0]["outcome"] = "<script>private-token</script>"
        self.write()
        self.assertNotIn("private-token", self.invoke(expected=2))
        self.assertFalse(self.output.exists())
        self.data["runs"][0]["outcome"] = "timeout"
        self.write()
        page = self.invoke()
        self.assertEqual(page.count("<b>Timeout</b>"), 3)
        self.assertIn("Test failures: 0", page)
        self.assertIn("Timeouts: 3", page)
        self.assertIn("All timed out", page)
        self.assertIn("First timeout on #1.", page)

    def test_timeout_then_pass_recovers_without_a_test_failure(self):
        self.data.update(target="//example:test")
        self.data["runs"][1]["exit_code"] = 3
        for run, verdict in zip(self.data["runs"], ["pass", "timeout", "pass"]):
            run["outcome"] = verdict
        self.write()
        page = self.invoke()
        for text in ("First timeout on #2. Next pass on #3.", "Test failures: 0",
                     "Timeouts: 1", "Failures and timeouts", "33.3%"):
            self.assertIn(text, page)
        self.assertNotIn("<b>Fail</b>", page)

    def test_tied_max_and_incomplete_timings(self):
        runs = self.data["runs"]
        del runs[0]["seconds"]
        self.assertEqual(dashboard.timings(runs), (1.5, 2, 3))
        runs[1]["seconds"] = 2
        self.assertEqual(dashboard.timings(runs), (2, 2, 2))
        self.write()
        page = self.invoke()
        self.assertIn("First attempt</small><strong>Unavailable", page)
        self.assertIn("Timed 2 of 3", page)

    def test_single_stopped_attempt(self):
        self.data.update(result="ALL FAIL", passed=0, requested_runs=10,
                         runs=[{"run": 1, "exit_code": -9, "seconds": 0}])
        self.write()
        page = self.invoke()
        for label in ("1 of 10 requested", "100.0%", "<td>-9</td>", "0.000 s"):
            self.assertIn(label, page)
        self.assertNotIn("Failures only", page)

    def test_untimed_reports_are_private_and_offline(self):
        for run in self.data["runs"]:
            del run["seconds"]
            run["log"] = "private-token"
        self.data["command"] = "<script>private-token</script>"
        self.write()
        page = self.invoke()
        self.assertIn("No timings recorded", page)
        self.assertIn("default-src 'none'", page)
        for value in ("0.000 s", "private-token", "private-name", "<script", "https://"):
            self.assertNotIn(value, page)

    def test_history_uses_input_order_and_separate_denominators(self):
        second = self.root / "another.json"
        second.write_text(json.dumps(dict(self.data, runs=self.data["runs"][:2], passed=1)))
        page = self.invoke(second)
        self.assertLess(page.index("33.3% failed"), page.index("50.0% failed"))
        self.assertIn('href="#report-2"', page)

    def test_demo_is_labelled_and_cannot_be_mixed_with_real_reports(self):
        demo = self.root / "demo.json"
        demo.write_text(json.dumps(dict(self.data, demo=True)))
        self.invoke(demo, expected=2)
        self.assertFalse(self.output.exists())
        self.report = demo
        self.assertIn("Simulated demo", self.invoke())

    def test_history_requires_consistent_labels(self):
        other = self.root / "another.json"
        other.write_text(json.dumps(self.data), encoding="utf-8")
        self.data["case_id"] = "private-label"
        self.write()
        for label in (None, "different"):
            if label:
                other.write_text(json.dumps(dict(self.data, case_id=label)), encoding="utf-8")
            self.assertIn("case IDs", self.invoke(other, expected=2))
            self.assertFalse(self.output.exists())
        other.write_text(json.dumps(self.data), encoding="utf-8")
        self.assertNotIn("private-label", self.invoke(other))

    def test_reject_malformed_and_inconsistent_reports_before_writing(self):
        for raw in ("{", '{"demo":false,"demo":true}', json.dumps(dict(self.data, failed=4)),
                    json.dumps(self.data).replace('"seconds": 9', '"seconds": NaN')):
            with self.subTest(raw=raw):
                self.report.write_text(raw, encoding="utf-8")
                self.invoke(expected=2)
                self.assertFalse(self.output.exists())

    def test_preserve_existing_output(self):
        self.output.write_text("keep me")
        self.invoke(expected=2)
        self.assertEqual(self.output.read_text(), "keep me")

    def test_rattle_target_to_dashboard_with_mocked_bazel(self):
        target = "//tests/runner/stack:stack_test"
        (self.root / "MODULE.bazel").touch()
        self.report.unlink()
        argv = ["testkit.py", "--runs", "2", "--rattle-dir", str(self.root),
                "--rattle-target", target, "--json-report", str(self.report), "--include-timings"]
        command = ["bazel", "test", "--nocache_test_results", target]
        with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()), \
                patch.object(subprocess, "run", side_effect=[
                    subprocess.CompletedProcess(command, code) for code in (0, 1)]) as bazel:
            self.assertEqual(testkit.main(), 1)
        self.assertEqual(bazel.call_args_list, [call(command, cwd=self.root)] * 2)
        page = self.invoke()
        self.assertIn("50.0%", page)
        self.assertIn("Timed 2 of 2", page)
        self.assertNotIn(target, page)
        self.assertNotIn(str(self.root), page)
