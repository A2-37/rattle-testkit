"""Offline checks for the cookbook. No Bazel or compiler required."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import cookbook
from project_cases import read_project


PROJECTS = cookbook.ROOT / "examples/projects"


class Cookbook(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = read_project(PROJECTS / "admission/testkit.json")
        self.change = cookbook.RECIPES["boundary"][1][0]

    def test_six_libraries_have_explicit_tests_and_one_edit_per_variant(self):
        self.assertEqual(set(cookbook.RECIPES), {
            "boundary", "partition", "negative", "contract", "mutation", "regression"})
        for name, (package, changes) in cookbook.RECIPES.items():
            with self.subTest(recipe=name):
                folder = PROJECTS / package
                src = (folder / "src/lib.rt").read_text(encoding="utf-8")
                project = read_project(folder / "testkit.json")
                self.assertEqual(project["target"], f"//projects/{package}:{package}_test")
                cases = re.findall(r"#\[test\]\nfn (\w+)\(", src)
                self.assertEqual([package + "::" + c for c in cases], project["case_names"])
                self.assertEqual(len(changes), 2 if name == "mutation" else 1)
                for edit in changes:
                    altered = cookbook.inject(src, edit)
                    self.assertNotEqual(altered, src)
                    self.assertEqual(altered.split("#[test]")[1:], src.split("#[test]")[1:])
                    self.assertLess(set(edit.failures), set(cases))
                    self.assertEqual(bool(edit.failures), name != "contract")

    def test_missing_or_ambiguous_edit_stops_before_testing(self):
        for source in ("#[test]", self.change.old, self.change.old * 2 + "#[test]"):
            with self.assertRaises(ValueError):
                cookbook.inject(source, self.change)

    def sample(self, kind="runtime_failure", bazel=3):
        rows = [{"run": i, "kind": kind, "bazel_exit_code": bazel} for i in (1, 2, 3)]
        diagnostics = {"schema": 1, "samples": {"candidate": rows}}
        (self.root / "diagnostics.json").write_text(json.dumps(diagnostics))
        cases = dict.fromkeys(self.project["case_names"], "pass")
        cases["admission::at_capacity"] = "fail"
        runs = [dict(run=i, exit_code=3, outcome="fail", case_results=cases.copy())
                for i in (1, 2, 3)]
        return dict(self.project, demo=False, passed=0, failed=3, result="ALL FAIL", runs=runs)

    def check_defect(self, report):
        (self.root / "candidate.json").write_text(json.dumps(report))
        return cookbook.verify(self.root, self.project, 1, self.change)

    def test_detected_boundary_regression_requires_full_evidence(self):
        report = self.sample()
        self.assertEqual(self.check_defect(report), report)
        for wrong in (None, dict.fromkeys(self.project["case_names"], "fail")):
            report["runs"][1]["case_results"] = wrong
            with self.assertRaises(ValueError):
                self.check_defect(report)

    def test_timeout_cannot_count_as_a_detected_defect(self):
        with self.assertRaises(ValueError):
            self.check_defect(self.sample("test_timeout"))

    def test_wrong_scope_is_rejected(self):
        with self.assertRaises(ValueError):
            self.check_defect(dict(self.sample(), case_id="another-v1"))

    def test_contract_needs_verification_failure_without_a_candidate(self):
        project = read_project(PROJECTS / "packing/testkit.json")
        edit = cookbook.RECIPES["contract"][1][0]
        for kind in ("setup_failure", "compilation_failure", "unverified"):
            self.sample(kind, 1)
            with self.assertRaises(ValueError):
                cookbook.verify(self.root, project, 2, edit)
        self.sample("verification_failure", 1)
        self.assertIsNone(cookbook.verify(self.root, project, 2, edit))
        (self.root / "candidate.json").touch()
        with self.assertRaises(ValueError):
            cookbook.verify(self.root, project, 2, edit)

    def test_mutants_are_independent_and_controls_are_restored(self):
        stage = self.root / "staged"
        stage.mkdir()
        source = "gatepass/src/lib.rt"
        original = (PROJECTS / source).read_bytes()
        versions = []

        def capture(command, **kwargs):
            self.assertIn("--diagnose", command)
            self.assertNotIn("GITHUB_STEP_SUMMARY", kwargs["env"])
            self.assertEqual("--baseline" in command, len(versions) in (1, 2))
            versions.append((stage / source).read_bytes())
            return subprocess.CompletedProcess(command, 0)

        with patch("subprocess.run", side_effect=capture), patch("cookbook.verify"), \
                patch("cookbook.render", return_value="history") as render, redirect_stdout(io.StringIO()):
            cookbook.exercise("mutation", self.root, stage, self.root / "results")
        self.assertEqual(versions[0], original)
        self.assertIn(b"badge || booking", versions[1])
        self.assertIn(b"badge == booking", versions[2])
        self.assertEqual(versions[3], original)
        self.assertEqual(len(render.call_args[0][0]), 4)
        project = read_project(stage / "gatepass/testkit.json")
        self.assertEqual(project["target"], "//staged/gatepass:gatepass_test")

    def test_interruption_restores_disposable_copy(self):
        stage = self.root / "staged"
        stage.mkdir()
        source = "pages/src/lib.rt"
        with patch("subprocess.run", side_effect=[subprocess.CompletedProcess([], 0),
                                                  KeyboardInterrupt]), \
                patch("cookbook.verify"), redirect_stdout(io.StringIO()), \
                self.assertRaises(KeyboardInterrupt):
            cookbook.exercise("regression", self.root, stage, self.root / "results")
        self.assertEqual((stage / source).read_bytes(), (PROJECTS / source).read_bytes())

    def test_refuse_git_checkout_and_existing_results(self):
        inner = self.root / "rattle"
        (inner / "build").mkdir(parents=True)
        (inner / "MODULE.bazel").touch()
        compiler = inner / "build/rattle"
        compiler.touch()
        compiler.chmod(0o700)
        git = self.root / ".git"
        git.touch()
        args = ["--workspace", str(inner), "--output", str(self.root / "results")]
        with patch("cookbook.exercise") as run, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                cookbook.main(args)
            git.unlink()
            (self.root / "results").mkdir()
            self.assertEqual(cookbook.main(args), 2)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
