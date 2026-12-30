"""Bounded failure evidence, including replay and timeouts."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import testkit


class FailureLogs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.logs = self.root / "private"
        self.report = self.root / "report.json"
        self.console = io.StringIO()

    def invoke(self, code, *args):
        argv = ["testkit", "--failure-logs", str(self.logs), "--json-report", str(self.report),
                *args, "--", sys.executable, "-c", code, str(self.logs)]
        with patch.object(sys, "argv", argv), redirect_stdout(self.console), redirect_stderr(self.console):
            return testkit.main()

    def test_failed_middle_attempt_and_replay_only(self):
        script = """import os,sys
print('private output', flush=True)
print('second stream', file=sys.stderr)
sys.exit(3 if os.environ['TESTKIT_SEED']=='2' else 0)"""
        self.assertEqual(self.invoke(script, "--seed", "1", "--replay-failure", "--attempt-dir"), 1)
        self.assertEqual(sorted(p.name for p in self.logs.iterdir()),
                         ["attempt-000002.log", "replay-000002.log"])
        for path in self.logs.iterdir():
            self.assertIn(b"private output", path.read_bytes())
            self.assertIn(b"second stream", path.read_bytes())
        for key in ("private output", "second stream", str(self.logs)):
            self.assertNotIn(key, self.report.read_text() + self.console.getvalue())

    def test_verbose_binary_child_is_drained_with_caps(self):
        script = "import sys;sys.stdout.buffer.write(bytes([255])*2000000);sys.exit(1)"
        self.assertEqual(self.invoke(script, "--log-bytes", "50", "--log-total-bytes", "75"), 1)
        self.assertEqual(sorted(p.stat().st_size for p in self.logs.iterdir()), [25, 50])
        self.assertIn("2 truncated, 1 omitted", self.console.getvalue())

    def test_timeout_still_publishes_bounded_evidence(self):
        self.assertEqual(self.invoke("import time;time.sleep(10)", "--timeout", "0.2", "--fail-fast"), 1)
        self.assertTrue((self.logs / "attempt-000001.log").exists())
        self.assertTrue(json.loads(self.report.read_text())["runs"][0]["process_timeout"])

    def test_file_collision_never_replaces_a_winner(self):
        script = """import sys
from pathlib import Path
(Path(sys.argv[1]) / 'attempt-000001.log').write_bytes(b'first')
sys.exit(1)"""
        self.assertEqual(self.invoke(script), 2)
        self.assertEqual((self.logs / "attempt-000001.log").read_bytes(), b"first")
        self.assertFalse(self.report.exists())
        with self.assertRaises(SystemExit):
            self.invoke("pass")

    def test_preview_and_bad_limits_do_not_create_anything(self):
        self.assertEqual(self.invoke("pass", "--dry-run"), 0)
        for args in (["--log-bytes", "0"], ["--log-total-bytes", "67108865"]):
            with self.assertRaises(SystemExit):
                self.invoke("pass", *args)
        self.assertFalse(self.logs.exists())
