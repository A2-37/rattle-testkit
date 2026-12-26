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

from bazel_attempt import outcome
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
            with patch.dict(os.environ, env), patch.object(sys, "argv", argv), \
                    patch("rattle_ci.measure", return_value=sample(0, 3, 0)), redirect_stdout(stream):
                self.assertEqual(main(), 1)
            self.assertIn("::error", stream.getvalue())
            summary = (root / "job.md").read_text(encoding="utf-8")
            self.assertIn("Observed failure rate increased", summary)
            self.assertIn(env["RATTLE_JOB_URL"], summary)
            self.assertIn("33.3%", (out / "dashboard.html").read_text(encoding="utf-8"))
            self.assertEqual(json.loads((out / "candidate.json").read_text())["failed"], 1)
            self.assertEqual(json.loads((out / "baseline.json").read_text())["failed"], 0)
