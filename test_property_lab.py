"""Check generated inputs and mutation scoring without Bazel."""
import copy
import io
from contextlib import redirect_stderr
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import property_lab as lab


class Properties(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stage = self.root / "property_test"
        self.stage.mkdir()
        self.inputs = lab.generate(42, 32)
        self.project = lab.stage_tests(self.stage, self.inputs)

    def sample(self):
        cases = {name: "pass" for name in self.project["case_names"]}
        cases["probes::orders_limit_properties"] = "fail"
        return dict(self.project, runs=[{"outcome": "fail", "case_results": cases.copy(),
                                         "exit_code": 3} for _ in range(lab.ATTEMPTS)])

    def test_unique_repeatable_inputs_and_exhaustive_mode(self):
        self.assertEqual(len(set(self.inputs)), 32)
        self.assertEqual(self.inputs, lab.generate(42, 32))
        self.assertNotEqual(self.inputs, lab.generate(43, 32))
        self.assertEqual(self.inputs[:12], list(lab.EDGES))
        self.assertEqual(set(lab.generate(0, 256)), set(range(256)))
        for seed, size in [(-1, 12), (2**32, 12), (0, 11), (1, 257)]:
            with self.assertRaises(ValueError):
                lab.generate(seed, size)

    def test_independent_models_cover_transition_points(self):
        for name, pairs in {
            "orders": [(0, False), (1, True), (12, True), (13, False)],
            "fares": [(5, 0), (6, 2), (17, 2), (18, 5)],
            "pages": [(0, 0), (10, 1), (11, 2), (201, 21), (255, 26)],
        }.items():
            for value, expected in pairs:
                self.assertEqual(lab.MODELS[name][2](value), expected)

    def test_generated_variants_share_one_table_per_model_and_suite(self):
        code = (self.stage / "src/lib.rt").read_text(encoding="utf-8")
        self.assertEqual(len(self.project["case_names"]), 24)
        self.assertEqual(code.count("#[test]"), 24)
        for name in self.project["case_names"]:
            self.assertIn("fn " + name.split("::")[1] + "()", code)
        self.assertEqual(code.count("in orders_properties()"), 4)
        self.assertEqual(code.count("rows == 201"), 1)
        self.assertIn("count > 0 && count < 12\n", code)
        self.assertIn("count > 0 && count <= 12\n", code)

    def test_score_counts_mutants_once_and_never_counts_controls(self):
        result = lab.score(self.sample(), self.project)
        self.assertEqual(result["examples"]["killed"], 0)
        self.assertEqual(result["properties"]["killed"], 1)
        self.assertEqual(result["properties"]["total"], 9)
        self.assertEqual(result["examples"]["mutants"]["orders_limit"], "survived")
        self.assertEqual(result["properties"]["mutants"]["orders_limit"], "killed")

    def test_incomplete_unstable_or_failed_controls_cannot_score(self):
        data = self.sample()
        for status in ("timeout", "ignored", "fail"):
            bad = copy.deepcopy(data)
            for row in bad["runs"]:
                row["case_results"]["probes::pages_control_properties"] = status
            with self.assertRaises(ValueError):
                lab.score(bad, self.project)
        for update in ({"case_results": None}, {"outcome": "timeout"}, {"exit_code": 1}):
            bad = copy.deepcopy(data)
            bad["runs"][1].update(update)
            with self.assertRaises(ValueError):
                lab.score(bad, self.project)
        data["runs"][0]["case_results"]["probes::fares_free_properties"] = "fail"
        with self.assertRaises(ValueError):
            lab.score(data, self.project)

    def test_refuse_git_checkout_and_existing_output(self):
        (self.root / "MODULE.bazel").touch()
        (self.root / "build").mkdir()
        (self.root / "build/rattle").touch(mode=0o755)
        args = ["--workspace", str(self.root), "--output", str(self.stage)]
        with patch("property_lab.measure") as measure, redirect_stderr(io.StringIO()):
            with patch("property_lab.os.access", return_value=True):
                self.assertEqual(lab.main(args), 2)
                (self.root / ".git").mkdir()
                with self.assertRaises(SystemExit):
                    lab.main(args)
            measure.assert_not_called()
