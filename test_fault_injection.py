"""Fault-injection exercises use deterministic model checks, never live network faults."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fault_injection as f


def check(plan, events, limit=3):
    return f.evaluate(plan, limit, f.decode(events, 100000000))


class Faults(unittest.TestCase):
    def test_delay_requires_time_and_recovery(self):
        self.assertEqual(check("delay", b"0 4 20 20 40000000\n1 0 20 17 42000000"), "recovered")
        self.assertEqual(check("delay", b"0 4 20 20 40\n1 0 20 17 42"), "delay_missing")

    def test_terminal_refusal(self):
        self.assertEqual(check("offline", b"0 3 20 20 0"), "unavailable")
        self.assertEqual(check("invalid", b"0 2 20 20 0"), "rejected")

    def test_idempotent_replay(self):
        self.assertEqual(check("duplicate", b"0 0 20 17 5\n1 1 17 17 9"), "deduplicated")
        self.assertEqual(check("duplicate", b"0 0 20 17 5\n1 1 17 14 9"), "state_changed")

    def test_interrupted_state(self):
        self.assertEqual(check("interrupted", b"0 6 20 20 3\n1 0 20 17 5"), "recovered")
        self.assertEqual(check("interrupted", b"0 6 20 17 3\n1 0 20 17 5"), "state_changed")

    def test_lost_acknowledgement(self):
        self.assertEqual(check("lost-reply", b"0 7 20 17 5", 1), "commit_unconfirmed")
        self.assertEqual(check("lost-reply", b"0 7 20 17 5\n1 1 17 17 6"), "recovered")

    def test_transient_is_bounded(self):
        self.assertEqual(check("transient", b"0 5 20 20 3", 1), "budget_exhausted")
        self.assertEqual(check("transient", b"0 5 20 20 3\n1 0 20 17 5"), "recovered")

    def test_exhaustion_needs_all_attempts(self):
        events = b"0 5 20 20 3\n1 5 20 20 4"
        self.assertEqual(check("exhausted", events), "unexpected_sequence")
        self.assertEqual(check("exhausted", events, 2), "budget_exhausted")
        with self.assertRaises(ValueError):
            check("exhausted", events, 1)

    def test_reject_gaps_and_false_clock(self):
        for data in (b"1 5 20 20 0", b"0 8 20 20 1", b"0 5 20 20 2\n1 0 20 17 1",
                     b"0 5 256 20 1", b"0 5 20 20 100000001", b""):
            with self.subTest(data=data), self.assertRaises(ValueError):
                check("transient", data)

    def test_deadline_cannot_substitute_for_disruption(self):
        with patch("fault_injection.execute", return_value=("process_timeout", None, 9, b"")):
            result = f.trial("driver", "delay", 3, 10)
        self.assertEqual(result["status"], "process_timeout")
        self.assertFalse(result["matched"])

    def test_individual_unavailability_is_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            with patch("fault_injection.execute", return_value=("completed", 0, 5, b"0 3 20 20 4")):
                report = Path(tmp) / "result.json"
                status = f.main(["--driver", __file__, "--scenario", "offline", "--json-report", str(report)])
                self.assertEqual(status, 1)
                self.assertNotIn(__file__, report.read_text())
