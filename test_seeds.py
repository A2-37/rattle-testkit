"""Seed plans and bounded replays for trusted commands."""
import copy
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from compare_reports import matching_cases, read_report
from dashboard import render
from rattle_ci import clean
import testkit


class Seeds(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def invoke(self, *argv):
        with patch.object(sys, "argv", ["testkit", *map(str, argv)]), redirect_stdout(io.StringIO()):
            return testkit.main()

    def test_sequence_and_replay_are_reproducible_without_parent_changes(self):
        child = """import os, sys
from pathlib import Path
value = os.environ["TESTKIT_SEED"]
(Path(os.environ["TESTKIT_ATTEMPT_DIR"]) / 'marker').touch(exist_ok=False)
with open(sys.argv[1], 'a') as f:
    f.write(value + '\\n')
sys.exit(7 if value == '12' else 0)
"""
        results = []
        with patch.dict(os.environ, {"TESTKIT_SEED": "parent", "PRIVATE": "unrelated"}):
            for i in range(2):
                log = self.root / str(i)
                path = self.root / f"{i}.json"
                self.assertEqual(self.invoke("--attempt-dir", "--seed", 11, "--replay-failure",
                                             "--json-report", path, "--", sys.executable, "-c", child, log), 1)
                self.assertEqual(log.read_text().splitlines(), ["11", "12", "13", "12"])
                self.assertEqual(os.environ["TESTKIT_SEED"], "parent")
                self.assertNotIn("unrelated", path.read_text())
                self.assertNotIn(str(log), path.read_text())
                results.append(read_report(path))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0]["replay"], {"run": 2, "seed": 12, "exit_code": 7})
        self.assertEqual(results[0]["failed"], 1)
        self.assertIn("Replay of #2 with seed 12", render(results))

    def test_recovery_does_not_erase_failure_or_extend_sample(self):
        path = self.root / "report"
        with patch("subprocess.run", side_effect=[subprocess.CompletedProcess([], n) for n in (3, 0)]):
            self.assertEqual(self.invoke("--seed", 0, "--fail-fast", "--replay-failure",
                                         "--json-report", path, "--", "child"), 1)
        report = read_report(path)
        self.assertEqual(report["replay"]["exit_code"], 0)
        self.assertEqual(len(report["runs"]), 1)
        self.assertEqual(report["result"], "ALL FAIL")

    def test_fixed_bazel_seed_uses_one_test_attempt_and_no_extra_success_run(self):
        path = self.root / "example"
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as run:
            self.assertEqual(self.invoke("--seed", 4294967295, "--fixed-seed", "--rattle-target",
                                         "//pkg:test", "--json-report", path, "--replay-failure"), 0)
        self.assertEqual(run.call_count, 3)
        for args, kwargs in run.call_args_list:
            self.assertIn("--test_env=TESTKIT_SEED=4294967295", args[0])
            self.assertIn("--flaky_test_attempts=1", args[0])
            self.assertIn("--nocache_test_results", args[0])
        self.assertNotIn("replay", read_report(path))

    def test_seed_options_rejected_before_execution(self):
        with patch("subprocess.run") as run, redirect_stderr(io.StringIO()):
            for args in [("--seed", -1), ("--seed", 4294967294), ("--replay-failure",), ("--fixed-seed",)]:
                with self.assertRaises(SystemExit):
                    self.invoke(*args, "--", "cmd")
            with self.assertRaises(SystemExit):
                self.invoke("--seed", 1, "--demo")
            self.assertEqual(self.invoke("--seed", 8, "--dry-run", "--", "cmd"), 0)
            run.assert_not_called()

    def test_invalid_or_incompatible_seed_evidence(self):
        path = self.root / "report.json"
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 3)):
            self.invoke("--seed", 1, "--replay-failure", "--json-report", path, "--", "child")
        data = read_report(path)
        for key, value in [("seed", 2), ("run", 2), ("exit_code", False), ("log", "private")]:
            bad = copy.deepcopy(data)
            bad["replay"][key] = value
            path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                read_report(path)
        for value in (None, True, -1, 99, "<script>"):
            bad = copy.deepcopy(data)
            bad["runs"][0]["seed"] = value
            path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                read_report(path)
        other = copy.deepcopy(data)
        for row in other["runs"] + [other["replay"]]:
            row["seed"] += 1
        self.assertFalse(matching_cases([data, other]))
        with self.assertRaises(ValueError):
            clean(dict(data, target="//pkg:test"), "//pkg:test")
