"""Exercise real, trusted subprocesses and validate the environment contract."""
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

import testkit


class Isolation(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.report = self.root / "data.json"
        self.console = io.StringIO()

    def invoke(self, *args):
        with patch.object(sys, "argv", ["runner", "--json-report", str(self.report), *args]), \
                redirect_stdout(self.console), redirect_stderr(self.console):
            return testkit.main()

    def test_approved_only_across_replay_and_scratch_directories(self):
        script = """from pathlib import Path
import os,sys
env = os.environ
assert env['ALLOWED'] == 'visible-sentinel' and 'HIDDEN' not in env
assert Path(env['TESTKIT_ATTEMPT_DIR']).resolve() == Path.cwd().resolve()
Path('marker').touch(exist_ok=False)
with open(sys.argv[1], 'a') as f:
    f.write(env['TESTKIT_SEED'] + '\\n')
sys.exit(7 if env['TESTKIT_SEED']=='2' else 0)
"""
        seen = self.root / "seen"
        windows = ["--pass-env", "SystemRoot"] if os.name == "nt" else []
        with patch.dict(os.environ, ALLOWED="visible-sentinel", HIDDEN="hidden-sentinel"):
            rc = self.invoke("--seed", "1", "--replay-failure", "--clean-env", "--pass-env",
                             "ALLOWED", *windows, "--isolated-cwd", "--timeout", "20",
                             "--failure-logs", str(self.root / "private"),
                             "--", sys.executable, "-c", script, str(seen))
            self.assertEqual(rc, 1)
            self.assertEqual(os.environ["HIDDEN"], "hidden-sentinel")
        self.assertEqual(seen.read_text().splitlines(), ["1", "2", "3", "2"])
        self.assertNotIn("sentinel", self.report.read_text() + self.console.getvalue())

    def test_bazel_client_receives_only_requested_parent_keys(self):
        with patch.dict(os.environ, ALLOWED="yes", HIDDEN="no"), \
                patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as child:
            self.assertEqual(self.invoke("--clean-env", "--pass-env", "ALLOWED", "--seed", "7",
                                         "--rattle-target", "//package:test"), 0)
            self.assertEqual(child.call_args.kwargs["env"], {"ALLOWED": "yes"})
            self.assertIn("--test_env=TESTKIT_SEED=9", child.call_args.args[0])

    def test_empty_environment_and_default_inheritance(self):
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as child:
            self.assertEqual(self.invoke("--clean-env", "--", "cmd"), 0)
            self.assertEqual(child.call_args.kwargs["env"], {})
            self.report = self.root / "default.json"
            self.assertEqual(self.invoke("--", "cmd"), 0)
            self.assertNotIn("env", child.call_args.kwargs)

    def test_dry_run_and_invalid_names_never_launch(self):
        with patch("subprocess.run") as child, patch.dict(os.environ, SHOW="sentinel"):
            for args in [("--pass-env", "SHOW"), ("--clean-env", "--pass-env", "X=Y"),
                         ("--clean-env", "--pass-env", "MISSING_TESTKIT_VALUE_9"),
                         ("--clean-env", "--pass-env", "TESTKIT_SEED")]:
                with self.assertRaises(SystemExit):
                    self.invoke(*args, "--", "cmd")
            self.assertEqual(self.invoke("--clean-env", "--pass-env", "SHOW", "--dry-run",
                                         "--", "cmd"), 0)
            child.assert_not_called()
            self.assertNotIn("sentinel", self.console.getvalue())

    def test_probe_exposes_shared_working_directory(self):
        kit = Path(testkit.__file__).resolve().parent
        for mode, codes in [([], [0, 1, 1]), (["--isolated-cwd"], [0, 0, 0])]:
            report = self.root / ("isolated" if mode else "shared")
            command = [sys.executable, str(kit / "testkit.py"), *mode, "--json-report", str(report),
                       "--", sys.executable, str(kit / "examples/isolation/probe.py")]
            rc = subprocess.run(command, cwd=self.root, stdout=subprocess.PIPE).returncode
            self.assertEqual(rc, int(any(codes)))
            self.assertEqual([r["exit_code"] for r in json.loads(report.read_text())["runs"]], codes)
