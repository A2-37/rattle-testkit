"""Check failure classification, history and annotations without a compiler."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bazel_attempt import main as run_bazel, outcome
from compare_reports import read_report
from rattle_ci import TARGETS, clean, main, measure, summarize


TARGET = TARGETS["stack"]


def sample(*codes):
    passed = codes.count(0)
    return dict(demo=False, passed=passed, failed=len(codes)-passed, target=TARGET,
                result="ALL PASS" if passed == len(codes) else "ALL FAIL" if not passed else "MIXED",
                runs=[dict(run=i, exit_code=code, seconds=0.2)
                      for i, code in enumerate(codes, 1)])


class BazelEvidence(unittest.TestCase):
    def test_classify_evidence(self):
        for code, status, expected in [(0, "PASSED", "pass"), (3, "FAILED", "fail"),
                                      (3, "TIMEOUT", "timeout")]:
            event = {"id": {"testResult": {"label": TARGET}}, "testResult": {"status": status}}
            self.assertEqual(outcome([event], TARGET, code), expected)
            for invalid in [[], [event] * 2, [{"id": {"buildFinished": {}}}],
                            [dict(event, testResult={"status": status, "cachedLocally": True})],
                            [dict(event, testResult={"status": status,
                                                     "executionInfo": {"cachedRemotely": True}})]]:
                self.assertNotIn(outcome(invalid, TARGET, code), ("pass", "fail", "timeout"))
            self.assertEqual(outcome([event], TARGETS["memory"], code), "wrong target")
            self.assertEqual(outcome([event], TARGET, 1), "unconfirmed test outcome")

    def measure_memory(self, codes, verdicts, report=None):
        def run(cmd):
            Path(cmd[-1]).write_text("".join(v + "\n" for v in verdicts))
            data = report or sample(*codes)
            if report is None:
                del data["target"]
            Path(cmd[cmd.index("--json-report") + 1]).write_text(json.dumps(data))
            return subprocess.CompletedProcess(cmd, int(any(codes)))

        with patch("subprocess.run", side_effect=run), redirect_stdout(io.StringIO()):
            return measure(Path("."), TARGETS["memory"], "testkit.py", "example")

    def test_verified_outcomes_survive_measure_json_and_saved_baseline(self):
        for codes, verdicts in [
            ([0, 0, 0], ["pass"] * 3),
            ([3, 3, 3], ["fail"] * 3),
            ([3, 3, 3], ["timeout"] * 3),
            ([3, 3, 0], ["fail", "timeout", "pass"]),
        ]:
            with self.subTest(verdicts=verdicts), tempfile.TemporaryDirectory() as folder:
                data = self.measure_memory(codes, verdicts)
                self.assertEqual([r["outcome"] for r in data["runs"]], verdicts)
                self.assertEqual([r["exit_code"] for r in data["runs"]], codes)
                self.assertEqual(data["failed"], codes.count(3))
                path = Path(folder) / "report.json"
                path.write_text(json.dumps(data))
                self.assertEqual(clean(read_report(path), TARGETS["memory"]), data)

    def test_missing_unverified_and_contradictory_fresh_evidence(self):
        for verdicts in (["pass", "fail"], ["pass", "", "pass"],
                         ["pass", "unconfirmed test outcome", "pass"],
                         ["pass", "pass", "pass"], ["timeout", "fail", "pass"]):
            with self.subTest(verdicts=verdicts), self.assertRaises(ValueError):
                self.measure_memory([0, 3, 0], verdicts)

    def test_conflicting_testkit_evidence_cannot_be_overwritten(self):
        data = sample(3, 3, 3)
        for run in data["runs"]:
            run["outcome"] = "fail"
        with self.assertRaises(ValueError):
            self.measure_memory([3] * 3, ["fail"] * 3, data)
        data["target"] = TARGETS["memory"]
        with self.assertRaises(ValueError):
            self.measure_memory([3] * 3, ["timeout"] * 3, data)

    def test_process_timeout_is_unverified_even_with_a_partial_event_file(self):
        target = TARGETS["memory"]

        def expire(cmd, **kwargs):
            path = next(arg.split("=", 1)[1] for arg in cmd if arg.startswith("--build_event_json_file="))
            Path(path).write_text(json.dumps({"id": {"testResult": {"label": target}},
                                             "testResult": {"status": "TIMEOUT"}}))
            raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            record = Path(folder) / "outcomes"
            argv = ["bazel_attempt.py", folder, target, str(record)]
            with patch.object(sys, "argv", argv), patch("subprocess.run", side_effect=expire):
                self.assertEqual(run_bazel(), 2)
            verdict = record.read_text().strip()
            self.assertEqual(verdict, "Bazel command timed out")
            with self.assertRaises(ValueError):
                self.measure_memory([0, 2, 0], ["pass", verdict, "pass"])

    def test_summary_separates_verified_attempts_from_legacy_failures(self):
        report = self.measure_memory([3, 3, 0], ["fail", "timeout", "pass"])
        old = dict(sample(3, 3, 0), target=TARGETS["memory"])
        summary, higher = summarize(report, old, "saved", "")
        self.assertFalse(higher)
        self.assertIn("| Test failures | Timeouts |", summary)
        self.assertIn("| Candidate | 2/3 | 66.7% | 1 | 1 | 1 (fail), 2 (timeout) |", summary)
        self.assertIn("| Baseline | 2/3 | 66.7% | N/A | N/A | 1, 2 |", summary)

    def test_infrastructure_error_cannot_be_a_failure_rate(self):
        def invalid(cmd):
            Path(cmd[-1]).write_text("pass\nmissing or multiple test results\npass\n")
            Path(cmd[cmd.index("--json-report")+1]).write_text(json.dumps(sample(0, 2, 0)))
            return subprocess.CompletedProcess(cmd, 1)
        with patch("subprocess.run", side_effect=invalid), self.assertRaises(ValueError):
            measure(Path("."), TARGET, "testkit.py", "example")

    def test_protect_baseline_and_exclude_unknown_data(self):
        base = sample(0, 0, 0)
        base["log"] = base["runs"][0]["command"] = "private"
        self.assertNotIn("private", json.dumps(clean(base, TARGET)))
        for bad in [dict(base, target=TARGETS["memory"]), dict(base, requested_runs=3)]:
            with self.assertRaises(ValueError):
                clean(bad, TARGET)

    def test_compare_rates_and_report_missing_history(self):
        report = sample(0, 3, 0)
        self.assertFalse(summarize(report, sample(0, 3), "fresh", "")[1])
        self.assertFalse(summarize(report, report, "saved", "")[1])
        self.assertTrue(summarize(report, sample(0, 0, 0, 3), "saved", "")[1])
        self.assertIn("No comparison available", summarize(report, None, "", "")[0])

    def test_failure_keeps_dashboard_and_annotates_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "MODULE.bazel").touch()
            base = root / "previous.json"
            base.write_text(json.dumps(sample(0, 0, 0)))
            out = root / "out"
            argv = ["rattle_ci.py", "--workspace", tmp, "--output", str(out), "--baseline", str(base)]
            env = {"GITHUB_STEP_SUMMARY": str(root / "job.md"),
                   "RATTLE_JOB_URL": "https://github.com/example/project/actions/runs/1/job/2"}
            stream = io.StringIO()
            candidate = sample(0, 3, 0)
            for run, verdict in zip(candidate["runs"], ["pass", "timeout", "pass"]):
                run["outcome"] = verdict
            with patch.dict(os.environ, env), patch.object(sys, "argv", argv), \
                    patch("rattle_ci.measure", return_value=candidate), redirect_stdout(stream):
                self.assertEqual(main(), 1)
            self.assertIn("::error", stream.getvalue())
            self.assertIn("Test failures: 0, timeouts: 1", stream.getvalue())
            summary = (root / "job.md").read_text(encoding="utf-8")
            self.assertIn("Observed failure rate increased", summary)
            self.assertIn(env["RATTLE_JOB_URL"], summary)
            self.assertIn("33.3%", (out / "dashboard.html").read_text(encoding="utf-8"))
            self.assertEqual(read_report(out / "candidate.json"), candidate)
            self.assertEqual(json.loads((out / "baseline.json").read_text())["failed"], 0)
