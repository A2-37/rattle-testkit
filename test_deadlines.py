"""A command deadline never supplies a test verdict or a guessed exit code."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from compare_reports import matching_cases, read_report
from dashboard import render
from flake_analysis import analyze
from junit import export
import testkit


class Deadlines(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "runs.json"

    def invoke(self, *args):
        argv = ["testkit", "--json-report", str(self.output), *args]
        with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()):
            return testkit.main()

    def test_sleeping_child_stops_and_replay_times_out(self):
        self.assertEqual(self.invoke("--timeout", "0.2", "--seed", "1", "--attempt-dir",
                                     "--fail-fast", "--replay-failure", "--", sys.executable,
                                     "-c", "import time; time.sleep(10)"), 1)
        data = read_report(self.output)
        self.assertEqual(data["failed"], 1)
        self.assertTrue(data["replay"]["process_timeout"])
        self.assertIsNone(data["runs"][0]["exit_code"])
        self.assertIn("Process timeouts: 1", render([data]))
        self.assertEqual(analyze([self.output])["groups"][0]["overall"]["counts"]["process_timeout"], 1)

    def test_real_success_and_ordinary_failure(self):
        code = "import sys,os;sys.exit(3 if os.environ['TESTKIT_SEED']=='3' else 0)"
        self.assertEqual(self.invoke("--timeout", "20", "--seed", "2", "--", sys.executable,
                                     "-c", code), 1)
        data = read_report(self.output)
        self.assertEqual([r["exit_code"] for r in data["runs"]], [0, 3, 0])
        self.assertNotIn("process_timeout", data["runs"][1])
        self.assertFalse(matching_cases([data, dict(data, timeout_seconds=30)]))

    def test_recovery_report_and_junit_separate_error_from_failure(self):
        events = [subprocess.TimeoutExpired([], 1), subprocess.CompletedProcess([], 3),
                  subprocess.CompletedProcess([], 0)]
        with patch("subprocess.run", side_effect=events):
            self.assertEqual(self.invoke("--timeout", "1", "--", "child"), 1)
        data = read_report(self.output)
        self.assertEqual(data["failed"], 2)
        self.assertIn("First process timeout on #1. Next pass on #3", render([data]))
        xml = self.output.with_suffix(".xml")
        export(self.output, xml)
        root = ET.parse(xml).getroot()
        self.assertEqual((root.get("failures"), root.get("errors")), ("1", "1"))
        self.assertEqual(root[0][0].get("type"), "process_timeout")
        for change in ({"exit_code": 3}, {"outcome": "timeout"}, {"process_timeout": False}):
            original = data["runs"][0].copy()
            data["runs"][0].update(change)
            self.output.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                read_report(self.output)
            data["runs"][0] = original

    def test_bad_limits_are_rejected_before_execution(self):
        with patch("subprocess.run") as child, redirect_stderr(io.StringIO()):
            for value in ("0", "-1", "inf", "nan", "oops"):
                with self.assertRaises(SystemExit):
                    self.invoke("--timeout", value, "--", "child")
            child.assert_not_called()
