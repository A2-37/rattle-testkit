"""Synthetic event streams. No raw compiler output, Bazel, or dependencies needed."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import bazel_attempt
from compare_reports import read_report
from failure_stages import checked_attempt, Evidence
import rattle_ci


TARGET = rattle_ci.TARGETS["memory"]
PRIVATE = "private-do-not-publish"


def events(code, kinds=(), result=None):
    """Small structural examples of the pinned Bazel JSON format."""
    stream = [{"id": {"pattern": {"pattern": [TARGET]}}, "expanded": {}}]
    children = []
    for index, kind in enumerate(kinds):
        label = "//pkg:example.tests"
        identity = {"label": label, "configuration": {"id": "cfg"}, "primaryOutput": str(index)}
        child = {"actionCompleted": identity}
        children.append(child)
        stream.append({"id": child, "action": {
            "label": label, "type": kind, "exitCode": 1, "commandLine": [PRIVATE],
            "failureDetail": {"message": PRIVATE, "spawn": {"code": "NON_ZERO_EXIT", "spawnExitCode": 1}},
        }})
    stream.append({"id": {"targetCompleted": {"label": TARGET}},
                   "completed": {"success": code != 1}, "children": children})
    if result:
        stream.append({"id": {"testResult": {"label": TARGET}},
                       "testResult": {"status": result}})
    name = {0: "SUCCESS", 1: "BUILD_FAILURE", 3: "TESTS_FAILED", 4: "NO_TESTS_FOUND"}[code]
    stream.append({"id": {"buildFinished": {}}, "finished": {"exitCode": {"name": name, "code": code}}})
    stream.append({"id": {"buildMetrics": {}}, "lastMessage": True})
    return stream


def stage(stream, code):
    evidence = Evidence()
    verdict = bazel_attempt.outcome(evidence.observe(stream), TARGET, code)
    return evidence.classify(TARGET, code, verdict)


class FailureStages(unittest.TestCase):
    def test_compile_error_also_stops_proofs_for_same_crate(self):
        for kinds in (["RattleInterface"], ["RattleBodies", "RattleTheorem", "RattleContracts"],
                      ["RattleTheorem", "RattleTestList"]):
            self.assertEqual(stage(events(1, kinds), 1), "compilation_failure")

    def test_proof_stage_needs_specific_actions_and_normal_tool_exit(self):
        for kind in ("RattleTheorem", "RattleVerdict"):
            self.assertEqual(stage(events(1, [kind]), 1), "verification_failure")
        for kinds in ([], ["RattleContracts"], ["Unrecognized"], ["RattleTheorem", "Other"]):
            self.assertEqual(stage(events(1, kinds), 1), "build_failure")
        stream = events(1, ["RattleTheorem"])
        stream[1]["action"]["failureDetail"]["spawn"]["code"] = "TIMEOUT"
        self.assertEqual(stage(stream, 1), "build_failure")

    def test_disjoint_failures_and_unlinked_actions(self):
        stream = events(1, ["RattleBodies", "RattleTheorem"])
        stream[1]["id"]["actionCompleted"]["configuration"]["id"] = "other"
        self.assertEqual(stage(stream, 1), "build_failure")
        stream[3]["children"].pop()
        self.assertEqual(stage(stream, 1), "unverified")
        stream = events(1, ["RattleBodies"])
        stream[1]["action"]["label"] = "//other:dep"
        self.assertEqual(stage(stream, 1), "unverified")

    def test_setup_no_tests_and_unconfirmed_exit(self):
        stream = events(1)
        stream[0] = {"id": stream[0]["id"], "aborted": {"reason": "LOADING_FAILURE"}}
        del stream[1]
        self.assertEqual(stage(stream, 1), "setup_failure")
        stream[0]["aborted"]["reason"] = "UNKNOWN"
        self.assertEqual(stage(stream, 1), "unverified")
        self.assertEqual(stage(events(4), 4), "no_tests")
        self.assertEqual(stage([], 4), "unverified")
        self.assertEqual(stage([], 1), "unverified")
        self.assertEqual(stage(events(3), 3), "unverified")
        self.assertEqual(stage(events(1)[:-1], 1), "unverified")

    def test_analysis_abort_is_distinct_from_incomplete_build(self):
        stream = events(1)
        stream[1].pop("completed")
        stream[1]["aborted"] = {"reason": "ANALYSIS_FAILURE"}
        self.assertEqual(stage(stream, 1), "setup_failure")
        stream[1]["completed"] = {"success": True}
        self.assertEqual(stage(stream, 1), "unverified")

    def test_runtime_requires_one_uncached_matching_test(self):
        for code, status, kind in [(0, "PASSED", "passed"), (3, "FAILED", "runtime_failure"),
                                   (3, "TIMEOUT", "test_timeout")]:
            stream = events(code, result=status)
            self.assertEqual(stage(stream, code), kind)
            self.assertEqual(stage(stream[:2] + [stream[2]] + stream[2:], code), "unverified")
            stream[2]["testResult"]["cachedLocally"] = True
            self.assertEqual(stage(stream, code), "unverified")
        stream = events(3, result="FAILED")
        stream[2]["id"]["testResult"]["label"] = "//wrong:label"
        self.assertEqual(stage(stream, 3), "unverified")

    def test_contradictions_never_become_test_failures(self):
        stream = events(3, result="FAILED")
        stream.insert(3, {"id": {"testSummary": {"label": TARGET}},
                          "testSummary": {"overallStatus": "PASSED"}})
        self.assertEqual(stage(stream, 3), "unverified")
        self.assertEqual(stage(events(1, ["RattleTheorem"], "FAILED"), 1), "unverified")
        self.assertEqual(stage(events(3, result="FAILED"), 1), "unverified")
        self.assertEqual(stage(events(3, result="PASSED"), 3), "unverified")
        stream = events(1, ["RattleTheorem"])
        stream[0]["id"]["pattern"]["pattern"] = ["//other:target"]
        self.assertEqual(stage(stream, 1), "unverified")

    def test_reject_invalid_private_adapter_records(self):
        for data in [{"kind": "passed", "bazel_exit_code": True},
                     {"kind": "runtime_failure", "bazel_exit_code": 3},
                     {"kind": "verification_failure", "bazel_exit_code": 3},
                     {"kind": PRIVATE, "bazel_exit_code": 1},
                     {"kind": "build_failure", "bazel_exit_code": 1, "message": PRIVATE}]:
            with self.assertRaises(ValueError):
                checked_attempt(data, {"run": 1, "exit_code": 2})


class DiagnosticCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "out"
        (self.root / "MODULE.bazel").touch()

    def collect(self, attempts, *flags):
        iterator = iter(attempts)

        def run(cmd, **kwargs):
            if cmd[0] == "bazel":
                self.assertIs(kwargs["stderr"], subprocess.DEVNULL)
                code, stream = next(iterator)
                path = next(v.split("=", 1)[1] for v in cmd if v.startswith("--build_event_json_file="))
                if isinstance(stream, list):
                    stream = "\n".join(json.dumps(event) for event in stream)
                Path(path).write_text(stream, encoding="utf-8")
                if isinstance(code, Exception):
                    raise code
                return subprocess.CompletedProcess(cmd, code)
            with patch.object(sys, "argv", cmd[1:]), redirect_stdout(io.StringIO()):
                if cmd[1].endswith("testkit.py"):
                    import testkit
                    return subprocess.CompletedProcess(cmd, testkit.main())
                return subprocess.CompletedProcess(cmd, bazel_attempt.main())

        argv = ["ci", "--diagnose", "--workspace", str(self.root), "--target", "memory",
                "--output", str(self.out), *flags]
        with patch.object(sys, "argv", argv), patch("subprocess.run", side_effect=run), \
                patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(self.root / "job.md")}), \
                redirect_stdout(io.StringIO()) as console:
            code = rattle_ci.main()
        for content in [console.getvalue(), (self.root / "job.md").read_text(encoding="utf-8"),
                        *(p.read_text(encoding="utf-8") for p in self.out.iterdir())]:
            self.assertNotIn(PRIVATE, content)
            self.assertNotIn(str(self.root), content)
        return code, json.loads((self.out / "diagnostics.json").read_text())

    def test_incomplete_mix_has_no_candidate_or_rate(self):
        code, data = self.collect([(1, events(1, ["RattleBodies"])), (1, events(1, ["RattleTheorem"])),
                                   (3, events(3, result="FAILED"))])
        self.assertEqual(code, 2)
        self.assertEqual([r["kind"] for r in data["samples"]["candidate"]],
                         ["compilation_failure", "verification_failure", "runtime_failure"])
        self.assertEqual([r["bazel_exit_code"] for r in data["samples"]["candidate"]], [1, 1, 3])
        self.assertEqual({p.name for p in self.out.iterdir()}, {"diagnostics.json", "summary.md"})
        self.assertNotIn("%", (self.out / "summary.md").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            read_report(self.out / "diagnostics.json")

    def test_completed_outcomes_preserve_existing_report(self):
        code, data = self.collect([(3, events(3, result="FAILED")), (3, events(3, result="TIMEOUT")),
                                   (0, events(0, result="PASSED"))])
        self.assertEqual(code, 1)
        self.assertEqual([r["kind"] for r in data["samples"]["candidate"]],
                         ["runtime_failure", "test_timeout", "passed"])
        report = read_report(self.out / "candidate.json")
        self.assertEqual([r["outcome"] for r in report["runs"]], ["fail", "timeout", "pass"])
        self.assertTrue((self.out / "dashboard.html").is_file())

    def test_process_expiry_launch_and_malformed_events(self):
        code, data = self.collect([(subprocess.TimeoutExpired("bazel", 1), events(3, result="TIMEOUT")),
                                   (FileNotFoundError(), ""), (1, "broken" + PRIVATE)])
        self.assertEqual(code, 2)
        rows = data["samples"]["candidate"]
        self.assertEqual([r["kind"] for r in rows], ["process_timeout", "setup_failure", "unverified"])
        self.assertEqual([r["bazel_exit_code"] for r in rows], [None, None, 1])

    def test_fresh_baseline_and_candidate_keep_independent_diagnostics(self):
        code, data = self.collect([(0, events(0, result="PASSED"))] * 6,
                                  "--base-testkit", "testkit.py")
        self.assertEqual(code, 0)
        self.assertEqual(set(data["samples"]), {"baseline", "candidate"})
        for name, rows in data["samples"].items():
            self.assertEqual([r["kind"] for r in rows], ["passed"] * 3)
            self.assertEqual(read_report(self.out / (name + ".json"))["passed"], 3)

    def test_baseline_failure_stops_before_candidate(self):
        code, data = self.collect([(4, events(4))] * 3, "--base-testkit", "testkit.py")
        self.assertEqual(code, 2)
        self.assertEqual(list(data["samples"]), ["baseline"])
        self.assertTrue(all(r["kind"] == "no_tests" for r in data["samples"]["baseline"]))

    def test_missing_module_is_setup_without_a_false_attempt(self):
        self.root = self.root / "unavailable"
        self.root.mkdir()
        code, data = self.collect([])
        self.assertEqual((code, data["kind"]), (2, "setup_failure"))
        self.assertEqual(data["samples"], {"setup": []})


if __name__ == "__main__":
    unittest.main()
