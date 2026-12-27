"""Offline setup checks use only disposable directories and fake tools."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("check_setup.py").resolve()


class SetupCheck(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.outer = Path(temp.name)
        self.root = self.outer / "rattle"
        self.root.mkdir()
        (self.root / "MODULE.bazel").touch()
        self.stack = self.root / "tests/runner/stack/BUILD.bazel"
        self.stack.parent.mkdir(parents=True)
        self.stack.touch()
        self.compiler = self.fake("build/rattle")
        self.bazel = self.fake("bazel.exe" if os.name == "nt" else "bazel")

    def fake(self, name):
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("#!/bin/sh\necho launched > launched\n")
        path.chmod(0o755)
        return path

    def invoke(self, expected, *args, root=True):
        env = dict(os.environ, PATH=str(self.root))
        env.pop("RATTLE_DIR", None)
        if root:
            env["RATTLE_DIR"] = str(self.root)
        proc = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *map(str, args)],
                              cwd=self.root, env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
        self.assertIn("No live tests run", proc.stdout)
        self.assertNotIn(str(self.outer), proc.stdout)
        self.assertFalse((self.root / "launched").exists())
        return proc.stdout

    def test_ready_does_not_execute_tools_or_write_files(self):
        before = sorted(self.root.rglob("*"))
        self.assertEqual(self.invoke(0).count("[OK]"), 4)
        self.assertEqual(before, sorted(self.root.rglob("*")))

    def test_missing_environment_and_explicit_override(self):
        self.assertIn("Set RATTLE_DIR", self.invoke(1, root=False))
        self.assertIn("Outer checkout", self.invoke(1, "--workspace", self.outer))
        self.assertIn("Prerequisites found", self.invoke(0, "--workspace", self.root, root=False))

    def test_missing_marker(self):
        (self.root / "MODULE.bazel").unlink()
        self.assertIn("MODULE.bazel", self.invoke(1))

    def test_missing_tools_and_bazelisk_name(self):
        self.bazel.unlink()
        self.assertIn("Bazel missing", self.invoke(1))
        self.fake("bazelisk.exe" if os.name == "nt" else "bazelisk")
        self.assertIn("Bazelisk found", self.invoke(1))

    def test_missing_compiler_and_stack(self):
        self.compiler.unlink()
        self.stack.unlink()
        output = self.invoke(1)
        self.assertIn("Missing build/rattle", output)
        self.assertIn("Missing tests/runner/stack", output)

    def test_non_executable(self):
        from unittest.mock import patch
        import check_setup
        with patch("check_setup.shutil.which", return_value="bazel"), \
                patch("check_setup.os.access", return_value=False):
            self.assertIn("not executable", list(check_setup.checks(self.root))[-1][1])
