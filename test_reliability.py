"""Exercise publication and plan validation without running Bazel."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

import rattle_ci
import testkit


class Reliability(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.report = self.root / "report.json"
        self.output = self.root / "out"
        self.job = self.root / "job.md"
        self.ci = ["ci", "--workspace", str(self.root), "--output", str(self.output)]

    def test_flush_failure_removes_only_the_private_copy(self):
        other = self.root / ".testkit-other"
        other.write_text("keep")
        with patch("os.fsync", side_effect=OSError("full")), self.assertRaises(OSError):
            testkit.publish_text(self.report, "{}")
        self.assertEqual(list(self.root.iterdir()), [other])

    def test_concurrent_writers_publish_exactly_one_complete_document(self):
        barrier = Barrier(2)
        link = os.link

        def race(source, destination):
            barrier.wait(timeout=10)
            link(source, destination)

        def write(label):
            try:
                testkit.publish_text(self.report, json.dumps([label] * 5000))
            except FileExistsError:
                return None
            return label

        with patch("os.link", race), ThreadPoolExecutor(max_workers=2) as pool:
            winners = [w for w in pool.map(write, ["left", "right"]) if w]
        self.assertEqual(len(winners), 1)
        with self.assertRaises(FileExistsError):
            testkit.publish_text(self.report, "late")
        self.assertEqual(json.loads(self.report.read_text()), winners * 5000)
        self.assertEqual(list(self.root.iterdir()), [self.report])

    def test_report_io_error_keeps_candidate_unpublished(self):
        (self.root / "MODULE.bazel").touch()
        with patch.object(sys, "argv", self.ci), patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}), \
                patch("rattle_ci.measure", return_value={"demo": False}), \
                patch("rattle_ci.render", return_value="page"), patch("os.fsync", side_effect=OSError), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(rattle_ci.main(), 2)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_command_preview_hides_arguments_and_never_launches(self):
        marker = self.root / "sensitive-marker"
        args = ["testkit", "--dry-run", "--json-report", str(self.report), "--",
                sys.executable, "-c", "import sys;open(sys.argv[1],'w').close()", str(marker)]
        with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(testkit.main(), 0)
        self.assertNotIn("sensitive-marker", out.getvalue())
        self.assertFalse(marker.exists())
        self.assertFalse(self.report.exists())

    def test_preview_validates_both_runners_and_skips_job_summary(self):
        (self.root / "MODULE.bazel").touch()
        cli = ["testkit", "--rattle-dir", str(self.root), "--rattle-target", "//tests:x"]
        for fn, args, target in [(testkit.main, cli, "//tests:x"), (rattle_ci.main, self.ci, "stack_test")]:
            with patch.object(sys, "argv", args + ["--dry-run"]), patch("subprocess.run") as run, \
                    patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(self.job)}), \
                    redirect_stdout(io.StringIO()) as out:
                self.assertEqual(fn(), 0)
                run.assert_not_called()
            for fragment in (str(self.root.resolve()), target, "Runs 3", "cache disabled"):
                self.assertIn(fragment, out.getvalue())
        self.assertFalse(self.job.exists())
        self.assertFalse(self.output.exists())

    def test_invalid_diagnostic_preview_writes_nothing(self):
        with patch.object(sys, "argv", self.ci + ["--dry-run", "--diagnose"]), \
                redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            rattle_ci.main()
        self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.output.exists())

    def test_attempt_folders_do_not_carry_over_or_change_parent(self):
        script = """import os
from pathlib import Path
scratch = Path(os.environ["TESTKIT_ATTEMPT_DIR"])
assert not (scratch / "marker").exists()
(scratch / "marker").touch()
with open('seen', 'a', encoding='utf-8') as f:
    f.write(str(scratch) + '\\n')
"""
        with patch.dict(os.environ, {"TESTKIT_ATTEMPT_DIR": "parent"}):
            for _ in range(2):
                self.assertEqual(testkit.run_command([sys.executable, "-c", script], self.root, True), 0)
            self.assertEqual(os.environ["TESTKIT_ATTEMPT_DIR"], "parent")
        paths = (self.root / "seen").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(set(paths)), 2)
        self.assertFalse(any(Path(p).exists() for p in paths))
