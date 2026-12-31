from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import diagnostic_testing as lab

MESSAGE = "this brace is never closed"
TEXT = "error: " + MESSAGE + "\n --> lib.rt:1:12\nfound 1 error\n"


class DiagnosticsTests(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(lab.CASES), 20)
        for broken, valid, expected in lab.CASES.values():
            self.assertNotEqual(broken, valid)
            self.assertTrue(expected)

    def test_control_requires_output(self):
        self.assertEqual(lab.classify(0, "", True, MESSAGE), "accepted")
        self.assertEqual(lab.classify(0, "", False, MESSAGE), "inconsistent")

    def test_primary_error(self):
        self.assertEqual(lab.classify(1, TEXT, False, MESSAGE), "expected_error")

    def test_changed_diagnostic(self):
        self.assertEqual(lab.classify(1, TEXT, False, MESSAGE[:-1]), "other_error")

    def test_extra_errors(self):
        for text in [TEXT + TEXT, TEXT.replace("1 error", "2 errors")]:
            self.assertEqual(lab.classify(1, text, False, MESSAGE), "other_error")

    def test_wrong_source(self):
        self.assertEqual(lab.classify(1, TEXT.replace("lib.rt", "core.rt"), False, MESSAGE),
                         "other_error")

    def test_failure_with_output(self):
        self.assertEqual(lab.classify(1, TEXT, True, MESSAGE), "inconsistent")

    def test_crash(self):
        for code, text in [(-11, TEXT), (1, TEXT + "panicked at")]:
            self.assertEqual(lab.classify(code, text, False, MESSAGE), "crash")

    def test_nonstandard_exit(self):
        self.assertEqual(lab.classify(3, TEXT, False, MESSAGE), "inconsistent")

    def test_timeouts_and_setup(self):
        for error, want in [(subprocess.TimeoutExpired("mir", 30), "timeout"),
                            (OSError("private"), "unavailable")]:
            with patch("subprocess.run", side_effect=error):
                self.assertEqual(lab.compile_case(Path("."), "fn a() {}", MESSAGE), want)

    def test_unexpected_acceptance(self):
        self.assertFalse(lab.matched(dict(control="accepted", invalid="accepted", repair="accepted")))

    def test_sequence(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for file in ["build/rattle", "bazel-bin/library/core/core.rti"]:
                (root / file).parent.mkdir(parents=True)
                (root / file).touch()
            with patch.object(lab, "compile_case", side_effect=[
                    "accepted", "expected_error", "accepted"] * len(lab.CASES)) as call:
                report = lab.run(root)
                self.assertTrue(all(map(lab.matched, report["cases"])))
                self.assertEqual(call.call_count, 60)
                self.assertNotIn(str(root), str(report))
                for key in ("control", "repair"):
                    self.assertFalse(lab.matched(dict(report["cases"][0], **{key: "timeout"})))
