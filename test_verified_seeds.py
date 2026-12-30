"""Seeded adapter and CI evidence without a compiler."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import bazel_attempt
from compare_reports import outcome_counts, read_report
from dashboard import render
from project_cases import junit_tree, read_project
import rattle_ci as ci


class VerifiedSeeds(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = read_project(ci.ROOT / "examples/seeded/testkit.json")
        self.plan = ("sequence", 11, 3)

    def sample(self, result):
        def simulate(cmd, **kwargs):
            record = Path(cmd[-2])
            self.assertIn("--forward-seed", cmd)
            if "--json-report" in cmd:
                self.assertIn("--seed", cmd)
                runs = [dict(run=i, seconds=1, seed=10+i, exit_code=code)
                        for i, code in enumerate([0, 3, 0], 1)]
                data = dict(demo=False, passed=2, failed=1, runs=runs, seed_mode="sequence",
                            result="MIXED")
                Path(cmd[cmd.index("--json-report")+1]).write_text(json.dumps(data))
                values = ["pass", "fail", "pass"]
                rc = 1
            else:
                self.assertEqual(kwargs["env"]["TESTKIT_SEED"], "12")
                values = [result]
                rc = 0 if result == "pass" else 3
            with record.open("a") as outcomes, record.with_suffix(".cases").open("a") as cases:
                for value in values:
                    outcomes.write(value + "\n")
                    row = None if value == "timeout" else {"seeded::order_limit": value}
                    cases.write(json.dumps(row) + "\n")
            return subprocess.CompletedProcess(cmd, rc)

        with patch("subprocess.run", side_effect=simulate) as run, redirect_stdout(io.StringIO()):
            data = ci.measure(self.root, self.project["target"], "testkit.py", "candidate",
                              self.project, plan=self.plan, replay=True)
        self.assertEqual(run.call_count, 2)
        return data

    def test_replay_does_not_change_totals_or_junit(self):
        for status in ("pass", "fail", "timeout"):
            data = self.sample(status)
            path = self.root / status
            path.write_text(json.dumps(data))
            saved = ci.clean(read_report(path), data["target"], self.project, self.plan)
            self.assertEqual(saved, data)
            self.assertEqual(saved["replay"]["outcome"], status)
            self.assertEqual(outcome_counts(saved), {"pass": 2, "fail": 1})
            self.assertEqual(len(junit_tree(saved)), 3)
            self.assertIn("Verified replay", render([saved]))
            self.assertIn("seed 12", ci.summarize(saved, None, "", "")[0])

    def test_reject_contradictions_and_incompatible_baselines(self):
        data = self.sample("fail")
        for plan in (None, ("fixed", 11, None), ("sequence", 12, 3)):
            with self.assertRaises(ValueError):
                ci.clean(data, data["target"], self.project, plan)
        path = self.root / "report"
        for patch_data in ({"case_results": {"other": "fail"}}, {"outcome": "timeout"},
                           {"exit_code": 0}, {"log": "private"}, {"seed": 13}):
            path.write_text(json.dumps(dict(data, replay=dict(data["replay"], **patch_data))))
            with self.assertRaises(ValueError):
                read_report(path)

    def test_adapter_only_forwards_explicit_seed(self):
        for flags in ([], ["--forward-seed"]):
            argv = ["adapter", *flags, str(self.root), "//x:y", str(self.root / "out")]
            with patch.object(sys, "argv", argv), patch.dict(os.environ, TESTKIT_SEED="15"), \
                    patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1)) as run, \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(bazel_attempt.main(), 2)
            self.assertEqual("--test_env=TESTKIT_SEED=15" in run.call_args.args[0], bool(flags))

    def test_suite_preview_validates_full_plan(self):
        (self.root / "MODULE.bazel").touch()
        args = ["ci", "--dry-run", "--suite", str(ci.ROOT / "examples/seeded/suite.json"),
                "--workspace", str(self.root), "--output", str(self.root / "out")]
        with patch("subprocess.run") as child, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            for options in (["--seed", "-1"], ["--seed", "4294967295"], ["--replay-failure"]):
                with patch.object(sys, "argv", args + options), self.assertRaises(SystemExit):
                    ci.main()
            with patch.object(sys, "argv", args + ["--seed", "4294967295", "--fixed-seed"]):
                self.assertEqual(ci.main(), 0)
            child.assert_not_called()
