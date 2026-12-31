from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import compiler_lab as bazel
import differential as lab


class DifferentialTests(unittest.TestCase):
    def test_programs(self):
        self.assertEqual({k: v[1] for k, v in lab.PROGRAMS.items()}, {
            "inventory": 10, "packing": 25, "sorted_pair": 29, "collection": 17, "text": 5})

    def test_nonzero_program_exit(self):
        for mode in lab.MODES:
            line = "returned 25" if mode == "interpreter" else "exited with 25"
            self.assertEqual(lab.classify(mode, 25, "PASSED", line), ("match", 25))

    def test_mode_mixup(self):
        self.assertEqual(lab.classify("interpreter", 25, "PASSED", "exited with 25"),
                         ("unobserved", None))

    def test_wrong_status(self):
        self.assertEqual(lab.classify("o3", 25, "FAILED", "exited with 23"),
                         ("status_mismatch", 23))

    def test_output_difference(self):
        for error in ("files differ: byte 3", "cmp: EOF on answer"):
            self.assertEqual(lab.classify("baseline", 1, "FAILED", "exited with 1\n" + error),
                             ("output_mismatch", 1))

    def test_ambiguous(self):
        for text in ["", "returned 1\nreturned 1", "returned 256"]:
            self.assertEqual(lab.classify("interpreter", 1, "PASSED", text), ("unobserved", None))

    def test_timeout(self):
        self.assertEqual(lab.classify("o3", 1, "TIMEOUT", "exited with 1"), ("timeout", None))

    def test_contradiction(self):
        self.assertEqual(lab.classify("default", 1, "PASSED", "exited with 2"), ("inconsistent", 2))

    def test_missing_output_evidence(self):
        self.assertEqual(lab.classify("o3", 1, "FAILED", "exited with 1"), ("test_error", 1))

    def test_mutant_keeps_model(self):
        with TemporaryDirectory() as tmp:
            for name in lab.PROGRAMS:
                folder = Path(tmp) / name
                lab.stage(folder, name, True)
                self.assertEqual(int((folder / "answer").read_bytes()), lab.PROGRAMS[name][1])
                source = (folder / "src/main.rt").read_text(encoding="utf-8")
                self.assertEqual("/ 11" in source, name == "packing")

    def test_unsupported(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "build").mkdir()
            (root / "build/rattle").touch()
            report = lab.run(root)
            self.assertEqual(len(report["cases"]), 25)
            self.assertEqual({r["outcome"] for r in report["cases"]}, {"unsupported"})

    def test_batch_status_cross_check(self):
        with patch.object(bazel, "invoke", return_value=(3, [], 0)), \
                patch.object(bazel, "test_result", return_value={"status": "PASSED"}):
            self.assertEqual(bazel.test_batch(Path("."), ["//x:y"])[0], "inconsistent")

    def test_suppress_private_log(self):
        result = {"status": "FAILED", "testActionOutput": [{"name": "test.log", "uri": "private"}]}
        self.assertEqual(lab.observe(Path("."), "//a:b", "default", 25, result, 0),
                         ("unobserved", None))
