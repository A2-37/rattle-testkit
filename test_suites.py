"""Synthetic observations test orchestration separately from Bazel verification."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import rattle_ci
from failure_stages import IncompleteSample
from suite_plan import read_suite


SUITES = rattle_ci.ROOT / "examples/suites"


class Suites(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "MODULE.bazel").touch()
        self.manifest = SUITES / "dependencies.json"
        self.out = self.root / "results"

    def invoke(self, observations, *options):
        events = iter(observations)

        def measure(workspace, target, script, label, project, diagnostics):
            event = next(events)
            self.assertEqual(workspace, self.root.resolve())
            self.assertEqual(target, project["target"])
            self.assertEqual(label, "candidate")
            if event == "build":
                raise IncompleteSample([{"run": n, "kind": "compilation_failure", "bazel_exit_code": 1}
                                        for n in (1, 2, 3)])
            runs = []
            diagnostics[label] = []
            for i, outcome in enumerate(event, 1):
                code = 0 if outcome == "pass" else 3
                cases = dict.fromkeys(project["case_names"], "pass")
                cases[project["case_names"][0]] = outcome
                runs.append(dict(run=i, outcome=outcome, exit_code=code, seconds=0.2,
                                 case_results=None if outcome == "timeout" else cases))
                kind = {"fail": "runtime_failure", "timeout": "test_timeout", "pass": "passed"}[outcome]
                diagnostics[label].append(dict(run=i, kind=kind, bazel_exit_code=code))
            passed = event.count("pass")
            result = ("ALL PASS" if passed == 3 else "MIXED" if passed else "ALL FAIL")
            return dict(project, demo=False, runs=runs, passed=passed, failed=3-passed, result=result)

        argv = ["ci", "--workspace", str(self.root), "--suite", str(self.manifest),
                "--output", str(self.out), *options]
        with patch.object(sys, "argv", argv), patch("rattle_ci.measure", side_effect=measure) as calls, \
                patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}), redirect_stdout(io.StringIO()) as out:
            rc = rattle_ci.main()
        self.log = out.getvalue()
        self.calls = calls.call_count
        return rc

    def rows(self):
        return json.loads((self.out / "suite.json").read_text(encoding="utf-8"))["targets"]

    def test_dry_run_has_no_effects(self):
        self.assertEqual(self.invoke([], "--dry-run"), 0)
        self.assertEqual(self.calls, 0)
        self.assertIn("Runs 3", self.log)
        self.assertLess(self.log.index("halves_test"), self.log.index("checked_test"))
        self.assertFalse(self.out.exists())

    def test_profiles_use_real_manifests(self):
        for name, count in [("smoke", 2), ("contract", 2), ("regression", 2), ("complete", 6),
                            ("dependencies", 2)]:
            self.assertEqual(len(read_suite(SUITES / (name + ".json"))), count)

    def test_failure_and_timeout_survive_a_passing_second_target(self):
        self.assertEqual(self.invoke([["pass", "fail", "timeout"], ["pass"] * 3]), 1)
        first, second = self.rows()
        self.assertEqual((first["passed"], first["failed"], first["timeouts"]), (1, 1, 1))
        self.assertEqual(second["passed"], 3)
        self.assertNotIn(str(self.root), self.log)
        for row in (first, second):
            folder = self.out / ("target-" + row["case_id"])
            for name in ("dashboard.html", "junit.xml", "candidate.json", "summary.md", "diagnostics.json"):
                self.assertTrue((folder / name).is_file())

    def test_incomplete_dominates_failure_without_fabricating_counts(self):
        for i, sequence in enumerate([["build", ["fail"] * 3], [["fail"] * 3, "build"]]):
            self.out = self.root / str(i)
            self.assertEqual(self.invoke(sequence), 2)
            self.assertEqual(self.calls, 2)
            row = self.rows()[i]
            self.assertEqual(row["stages"], ["compilation_failure"])
            self.assertNotIn("failed", row)
            folder = self.out / ("target-" + row["case_id"])
            self.assertFalse((folder / "candidate.json").exists())
            self.assertTrue((folder / "diagnostics.json").exists())

    def test_stop_only_at_target_boundary(self):
        self.assertEqual(self.invoke([["fail", "pass", "pass"]], "--fail-fast"), 1)
        self.assertEqual(self.calls, 1)
        self.assertEqual(self.rows()[0]["passed"], 2)
        self.assertEqual(self.rows()[1]["status"], "not_run")
        self.assertFalse((self.out / "target-checked-v1").exists())

    def test_all_baselines_validated_before_launch(self):
        green = [["pass"] * 3] * 2
        self.assertEqual(self.invoke(green), 0)
        base = self.out
        self.out = self.root / "second"
        self.assertEqual(self.invoke(green, "--baseline", str(base)), 0)
        self.assertTrue((self.out / "target-halves-v1/baseline.json").exists())
        path = base / "target-checked-v1/candidate.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text()), case_id="different")))
        self.out = self.root / "third"
        self.assertEqual(self.invoke([], "--baseline", str(base)), 2)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.calls, 0)

    def test_unfinished_suite_cannot_supply_baselines(self):
        self.assertEqual(self.invoke(["build"], "--fail-fast"), 2)
        base = self.out
        self.out = self.root / "new"
        self.assertEqual(self.invoke([], "--baseline", str(base)), 2)
        self.assertEqual(self.calls, 0)

    def test_reject_duplicate_keys_ids_targets_and_untrusted_labels(self):
        self.manifest = self.root / "list.json"
        for text in ['{"projects":[]}', '{"projects":[],"projects":[]}', '{"projects":["/x.json"]}',
                     '{"projects":["--private"]}', '{"projects":["a.json"],"extra":0}', " " * 32769]:
            self.manifest.write_text(text)
            with self.assertRaises(ValueError):
                read_suite(self.manifest)
        a, b = read_suite(SUITES / "dependencies.json")
        self.manifest.write_text(json.dumps({"projects": ["a.json", "b.json"]}))
        (self.root / "a.json").write_text(json.dumps(a))
        for wrong in (dict(b, target=a["target"]), dict(b, case_id=a["case_id"].upper()),
                      dict(b, target="//private:all")):
            (self.root / "b.json").write_text(json.dumps(wrong))
            self.assertEqual(self.invoke([]), 2)
            self.assertEqual(self.calls, 0)
            self.assertNotIn("private", self.log)
            self.assertFalse(self.out.exists())
