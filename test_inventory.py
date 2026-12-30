"""Check the reference project, its control cases and the teaching mutation."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cookbook import inject
import inventory_lab as lab
from project_cases import read_project
from suite_plan import read_suite


class Inventory(unittest.TestCase):
    def setUp(self):
        self.project = read_project(lab.EXAMPLE / "testkit.json")

    def test_manifests_match_source_and_build(self):
        projects = read_suite(lab.EXAMPLE / "suite.json")
        self.assertEqual([p["case_id"] for p in projects], ["even-v1", "inventory-v1"])
        for project in projects:
            package, target = project["target"][2:].split(":")
            root = lab.ROOT / package
            build = (root / "BUILD.bazel").read_text(encoding="utf-8")
            self.assertIn(f'name = "{target}"', build)
            source = (root / "src/lib.rt").read_text(encoding="utf-8")
            cases = re.findall(r"#\[test\]\s+fn (\w+)", source)
            self.assertEqual(project["case_names"], [root.name + "::" + c for c in cases])
            self.assertTrue((root / "proofs/Lib.antt").is_file())

    def test_exact_boundary_edit_leaves_tests_unchanged(self):
        source = (lab.EXAMPLE / "src/lib.rt").read_text(encoding="utf-8")
        mutated = inject(source, lab.LIMIT)
        self.assertEqual(mutated.replace("quantity < 12", "quantity <= 12"), source)
        self.assertEqual(mutated.partition("#[test]")[2], source.partition("#[test]")[2])

    def test_expected_failure_signature_requires_exact_inputs_and_replay(self):
        runs = []
        for i in (1, 2, 3):
            cases = dict.fromkeys(self.project["case_names"], "pass")
            cases["inventory::order_limit"] = cases["inventory::inventory_balance"] = "fail"
            if i == 2:
                cases["inventory::seeded_sale"] = "fail"
            runs.append(dict(run=i, exit_code=3, outcome="fail", case_results=cases, seed=i+10))
        data = dict(self.project, seed_mode="sequence", runs=runs, replay=runs[0].copy())
        lab.check_sample(data, self.project, True)
        for update in ({"seed_mode": "fixed"}, {"runs": runs[::-1]}, {"replay": runs[1]}):
            with self.assertRaises(ValueError):
                lab.check_sample(dict(data, **update), self.project, True)
        runs[1]["case_results"]["inventory::seeded_sale"] = "pass"
        with self.assertRaises(ValueError):
            lab.check_sample(data, self.project, True)

    def test_unexpected_result_restores_source_and_never_publishes_history(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / "out"
            output.mkdir()
            original = (lab.EXAMPLE / "src/lib.rt").read_bytes()

            def runner(command, **kwargs):
                phase = Path(command[command.index("--output") + 1])
                source = next(root.glob("warehouse_*/inventory/src/lib.rt"))
                if phase.name == "control":
                    phase.mkdir()
                    project = read_project(Path(command[command.index("--project") + 1]))
                    cases = dict.fromkeys(project["case_names"], "pass")
                    runs = [dict(run=i, exit_code=0, outcome="pass", seed=i+10, case_results=cases)
                            for i in (1, 2, 3)]
                    report = dict(project, seed_mode="sequence", runs=runs, demo=False, passed=3,
                                  failed=0, result="ALL PASS")
                    (phase / "candidate.json").write_text(json.dumps(report))
                    return subprocess.CompletedProcess([], 0)
                self.assertNotEqual(source.read_bytes(), original)
                return subprocess.CompletedProcess([], 2)

            with patch("subprocess.run", side_effect=runner), redirect_stdout(io.StringIO()), \
                    self.assertRaises(ValueError):
                lab.exercise(root, output)
            self.assertEqual(next(root.glob("warehouse_*/inventory/src/lib.rt")).read_bytes(), original)
            self.assertFalse((output / "history.html").exists())

    def test_reject_unprepared_directory(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit):
            lab.main(["--workspace", folder, "--output", folder])
