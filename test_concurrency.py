"""Contract tests for the threaded workload protocol."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import concurrency as c


def fixture(count=100):
    for index in reversed(range(count)):
        value = (11 + index * 37) % 256
        yield f"{index} {index % 2} {value} {sum(range(value))} {index + 1}\n".encode()


class Concurrency(unittest.TestCase):
    def test_workers_and_out_of_order_operations(self):
        data = c.analyze(b"".join(fixture()), 2, 100, 11, 1000)
        self.assertEqual([w["completed"] for w in data["workers"]], [50, 50])
        self.assertEqual(data["statistics"]["p99_s"], 99e-9)
        self.assertEqual(data["statistics"]["requests_per_s"], 1e8)

    def test_small_batch_has_no_tail(self):
        metrics = c.analyze(b"".join(fixture(2)), 2, 2, 11, 100)["statistics"]
        self.assertIsNone(metrics["p95_s"])
        self.assertIsNone(metrics["p99_s"])

    def test_wrong_answer_stays_with_worker(self):
        result = c.analyze(b"0 0 11 54 1\n", 1, 1, 11, 10)
        self.assertEqual(result["status"], "wrong_answer")
        self.assertEqual(result["workers"][0]["failed"], 1)
        self.assertIsNone(result["statistics"])

    def test_timer_resolution(self):
        self.assertIsNone(c.analyze(b"0 0 11 55 0\n", 1, 1, 11, 10)["statistics"])

    def test_missing_duplicate_or_mismatched_input(self):
        for data in (b"", b"0 0 11 55 1\n" * 2, b"0 1 11 55 1", b"0 0 9 36 2",
                     b"0 0 11 55 11", b"0 0 -1 0 1", b"0 0 11 55", b"raw message"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                c.analyze(data, 1, 1, 11, 10)

    def test_limits(self):
        for args in (([], 1, 0, 1, 1), ([2], 1, 0, 1, 1), ([2, 2], 5, 0, 1, 1),
                     ([101], 150, 0, 1, 1), ([1], 10000, 0, 11, 1),
                     ([1], 5, 2**32, 1, 1), ([1], 5, 1, 1, 301)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                c.check_plan(*args)

    def test_driver_exit_is_not_a_timeout(self):
        result = c.execute([sys.executable, "-c", "raise SystemExit(3)"], 10, 100)
        self.assertEqual(result[:2], ("driver_failure", 3))

    def test_deadline_has_no_exit(self):
        result = c.execute([sys.executable, "-c", "import time; time.sleep(5)"], .05, 100)
        self.assertEqual(result[:2], ("process_timeout", None))

    def test_bounded_response(self):
        with self.assertRaises(ValueError):
            c.execute([sys.executable, "-c", "print('x'*300)"], 10, 100)

    def test_export_stops_at_failure_and_omits_program(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            path = Path(folder) / "report.json"
            args = ["--driver", sys.executable, "--json-report", str(path)]
            with patch("concurrency.execute", return_value=("driver_failure", 1, 100, b"private")):
                self.assertEqual(c.main(args), 1)
            raw = path.read_text()
            self.assertEqual(len(json.loads(raw)["batches"]), 1)
            self.assertNotIn("private", raw)
            self.assertNotIn(Path(sys.executable).name, raw)
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                c.main(args)
            self.assertEqual(path.read_text(), raw)
