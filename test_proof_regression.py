from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import compiler_lab as bazel
import proof_regression as lab

LABEL = "//lab/strong:packing"
ID = dict(label=LABEL, configuration={"id": "x"})
TEXT = """error: `boxes` has goals that its tactic doesn't prove
 --> lab/strong/src/lib.rt:2:1
    goal returns, line 5 : result
found 1 error
"""


def step(name):
    return {"id": {"actionCompleted": ID}, "action": dict(
        ID, type="Rattle" + name, startTime="1", endTime="2", success=True)}


def complete(success=True):
    return {"id": {"targetCompleted": ID}, "completed": {"success": success}}


def observe(*events):
    return lab.observe(Path("."), events, LABEL, 0)


class ProofTests(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(lab.SCENARIOS), 12)
        for name, (_, _, _, expected) in lab.SCENARIOS.items():
            self.assertIn(expected, lab.PROOFS)
            self.assertTrue(lab.matched(dict(case=name, proof=expected,
                                             runtime=lab.RUNTIME.get(name, "not_requested"))))

    def test_unexpected_acceptance(self):
        self.assertFalse(lab.matched(dict(case="strong", proof="accepted", runtime="not_requested")))

    def test_rejected_control(self):
        self.assertFalse(lab.matched(dict(case="control", proof="returns", runtime="pass")))

    def test_passing_proof_can_mask_defect(self):
        row = dict(case="weak", proof="accepted", runtime="pass")
        self.assertFalse(lab.matched(row))
        self.assertTrue(lab.matched(dict(row, runtime="boundary_failure")))

    def test_fixtures(self):
        with TemporaryDirectory() as tmp:
            for name in lab.SCENARIOS:
                package = Path(tmp) / name
                lab.stage(package, name)
                src = (package / "src/lib.rt").read_text(encoding="utf-8")
                self.assertEqual("#[test]" in src, name in lab.RUNTIME)
                self.assertIn(lab.SCENARIOS[name][0], src)

    def test_theorem_and_typing(self):
        self.assertEqual(observe(step("Theorem"), step("Typing"), complete()), "accepted")
        self.assertEqual(observe(step("Theorem"), complete()), "unobserved")

    def test_cached_build(self):
        self.assertEqual(observe(complete()), "unobserved")

    def test_duplicate_step(self):
        self.assertEqual(observe(step("Theorem"), step("Theorem"), complete()), "inconsistent")

    def test_wrong_configuration(self):
        action = step("Theorem")
        action["action"]["configuration"] = {"id": "wrong"}
        self.assertEqual(observe(action, complete()), "inconsistent")

    def test_goal_identity(self):
        for goal, result in lab.GOALS.items():
            self.assertEqual(lab.obligation(TEXT.replace("returns", goal), "lab/strong"), result)
        self.assertEqual(lab.obligation(TEXT, "other"), "other_error")
        self.assertEqual(lab.obligation(TEXT + TEXT, "lab/strong"), "other_error")

    def test_no_false_rejections(self):
        for text, result in [("out of fuel", "resource_limit"), ("timed out", "timeout"),
                             ("bad syntax", "other_error"), ("", "unobserved"), (TEXT, "returns")]:
            action = step("Theorem")
            action["action"].update(exitCode=1, success=False)
            with patch.object(lab, "local_error", return_value=text):
                self.assertEqual(observe(action, complete(False)), result)

    def test_private_or_stale_log(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root / "stderr-1"
            file.write_text("private", encoding="utf-8")
            self.assertEqual(lab.local_error(root, {"stderr": {"uri": file.as_uri()}}, 0), "")
            path = root / "bazel-out/_tmp/actions/stderr-1"
            path.parent.mkdir(parents=True)
            path.write_text("test", encoding="utf-8")
            action = {"stderr": {"uri": path.as_uri()}}
            self.assertEqual(lab.local_error(root, action, path.stat().st_mtime_ns + 1), "")

    def test_runtime_requires_exact_cases(self):
        for pattern, expected in [(["pass"] * 3, "pass"), (["pass", "fail", "fail"], "boundary_failure"),
                                  (["pass", "fail", "timeout"], "other_failure")]:
            with patch.object(lab.stack_cases, "collect", return_value=dict(zip(lab.NAMES, pattern))):
                result = lab.runtime(Path("."), LABEL, {"status": "FAILED"}, 0)
                self.assertEqual(result, expected)

    def test_uncached_consistent_results(self):
        event = {"id": {"testResult": ID}, "testResult": {"status": "PASSED"}}
        summary = {"id": {"testSummary": ID}, "testSummary": {
            "overallStatus": "PASSED", "totalRunCount": 1}}
        self.assertIsNotNone(bazel.test_result([event, summary], LABEL))
        self.assertIsNone(bazel.test_result([event, summary, event], LABEL))
        event["testResult"]["cachedLocally"] = True
        self.assertIsNone(bazel.test_result([event, summary], LABEL))
        event["testResult"] = {"status": "FAILED"}
        self.assertIsNone(bazel.test_result([event, summary], LABEL))
