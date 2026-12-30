"""Exercise the tutorial probes and the private Bazel timing reader."""
import contextlib
from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import action_times


TARGET = "//examples/proofbench:stockload"


def action(name="RattleBodies", target=TARGET):
    identity = dict(label=target, configuration={"id": "active"})
    return {"id": {"actionCompleted": identity.copy()},
            "action": dict(identity, success=True, type=name, commandLine=["private-detail"],
                           startTime="2026-01-01T23:59:59.999999999Z", endTime="2026-01-02T00:00:00Z")}


def completed():
    return [{"id": {"targetCompleted": {"label": TARGET, "configuration": {"id": "active"}}},
             "completed": {"success": True}},
            {"id": {"buildFinished": {}}, "lastMessage": True,
             "finished": {"overallSuccess": True, "exitCode": {"name": "SUCCESS"}}}]


def events(*rows):
    return BytesIO(b"".join((json.dumps(row) + "\n").encode() for row in rows))


class BuildMeasurements(unittest.TestCase):
    def test_separate_actions_target_and_subsecond_precision(self):
        data = events(action(), action("RattleObject"), action("RattleTheorem"),
                      action("RattleTheorem", TARGET + ".tests"), action("RattleVerdict"),
                      action("Unrelated"), *completed())
        times = action_times.measurements(data, TARGET)
        self.assertEqual(times, dict(RattleBodies=[1], RattleObject=[1], RattleInterface=[],
                                     RattleTheorem=[1], RattleVerdict=[1]))
        self.assertNotIn("private-detail", json.dumps(times))

    def test_reject_failed_missing_or_ambiguous_build(self):
        failed = completed()
        failed[1]["finished"]["exitCode"]["code"] = 1
        wrong = completed()
        wrong[0]["id"]["targetCompleted"]["configuration"]["id"] = "other"
        for rows in [[], failed, wrong, completed()[:-1], completed()[1:], completed() * 2]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                action_times.measurements(events(action(), *rows), TARGET)

    def test_reject_invalid_action(self):
        for key, value in [("success", False), ("label", TARGET + ".tests"),
                           ("endTime", "bad"), ("endTime", "2026-01-01T23:59:59Z"),
                           ("configuration", {"id": "other"})]:
            row = action()
            row["action"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                action_times.measurements(events(row, *completed()), TARGET)

    def test_cached_and_malformed_streams_never_show_zero_time(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "events"
            path.write_bytes(events(*completed()).getvalue())
            out, err = StringIO(), StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(action_times.main([str(path), TARGET]), 2)
                self.assertFalse(any(json.loads(out.getvalue())["action_durations_ns"].values()))
                path.write_bytes(b'{"private-detail":')
                with self.assertRaises(SystemExit) as exc:
                    action_times.main([str(path), TARGET])
                self.assertEqual(exc.exception.code, 2)
            self.assertNotIn(str(path), err.getvalue())
            self.assertNotIn("private-detail", err.getvalue())

    def test_python_control_delay_and_allocation(self):
        probe = Path(__file__).resolve().parent / "examples/performance/probe.py"
        for variant in ("control", "delay", "allocate"):
            result = subprocess.run([sys.executable, str(probe), variant], capture_output=True,
                                    timeout=30, check=True)
            self.assertEqual((result.stdout, result.stderr), (b"", b""))


if __name__ == "__main__":
    unittest.main()
