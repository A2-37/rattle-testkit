"""Adversarial receipt checks for the 100-customer lab."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import reliability as r


def trace(mode="atomic", sold=10, remaining=0, counter=10):
    keys = 5 if mode in ("duplicate", "deduplicate") else 100
    lines = [f"{i} {i % 4} {i % keys} {int(i < sold)} {i + 1}" for i in reversed(range(100))]
    return ("\n".join(lines) + f"\n{remaining} {counter}\n").encode()


class Reservations(unittest.TestCase):
    def test_atomic(self):
        result = r.audit(trace(), 4, "atomic", 100)
        self.assertEqual(result["violations"], [])
        self.assertEqual((result["accepted"], result["rejected"]), (10, 90))
        self.assertEqual(result["by_worker"], [3, 3, 2, 2])
        self.assertIsNotNone(result["latency"])

    def test_lost_count(self):
        result = r.audit(trace(counter=8), 4, "lost-count", 100)
        self.assertEqual(result["violations"], ["counter"])
        self.assertIsNone(result["latency"])

    def test_stale_read(self):
        result = r.audit(trace(sold=11, counter=11), 4, "stale", 100)
        self.assertEqual(result["violations"], ["oversold", "balance"])

    def test_replayed_customer(self):
        result = r.audit(trace("duplicate"), 4, "duplicate", 100)
        self.assertEqual(result["violations"], ["duplicate"])
        self.assertEqual(result["distinct"], 5)

    def test_deduplicate(self):
        result = r.audit(trace("deduplicate", 5, 5, 5), 4, "deduplicate", 100)
        self.assertEqual(result["violations"], [])

    def test_no_progress_is_not_safe(self):
        result = r.audit(trace(sold=0, remaining=10, counter=0), 4, "atomic", 100)
        self.assertEqual(result["violations"], ["undersold"])

    def test_corrupt_receipts(self):
        for bad in (b"0 1 0 1 1", b"0 0 0 2 1", b"0 0 2 1 1", b"1 1 1 1 2",
                    b"0 0 0 1 300"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                r.audit(trace().replace(b"\n0 0 0 1 1\n", b"\n" + bad + b"\n"), 4, "atomic", 100)

    def test_truncated_or_invalid_footer(self):
        for bad in (trace()[:-5], trace() + b"private\n", trace(remaining=11)):
            with self.assertRaises(ValueError):
                r.audit(bad, 4, "atomic", 100)

    def test_driver_deadline_never_matches_mutant(self):
        with patch("reliability.execute", return_value=("process_timeout", None, 100, b"")):
            records = r.investigate("driver", 4, ["stale", "atomic"], 10)
        self.assertEqual(len(records), 1)
        self.assertFalse(records[0]["matched"])

    def test_individual_mutant_exits_one(self):
        response = ("completed", 0, 100, trace("duplicate"))
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            with patch("reliability.execute", return_value=response):
                self.assertEqual(r.main(["--driver", __file__, "--workers", "4",
                                         "--scenario", "duplicate", "--json-report",
                                         str(Path(tmp) / "test.json")]), 1)
