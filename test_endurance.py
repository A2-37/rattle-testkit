"""Portable collector tests. No live resource measurements are asserted here."""
import sys
import unittest
from unittest.mock import patch

import endurance as e


def samples(rss=(5, 6, 7, 8)):
    return [dict(rss_kib=value, at_s=i * 5, interval_s=5, cpu_s=i * 1.5, workers=[i * 1000] * 4,
                 requests_per_s=1000 - i * 100, errors=4) for i, value in enumerate(rss, 1)]


class Endurance(unittest.TestCase):
    def test_profiles(self):
        self.assertEqual(e.PROFILES, dict(smoke=30, short=300, extended=1800, soak=7200))

    def test_counts_across_polls(self):
        workers = e.progress(b"3 1 5000 1\n", 10)
        e.progress(b"3 2 7000 2\n", 10, workers)
        self.assertEqual(workers[3], [2, 7000, 2])

    def test_reject_nonmonotone_progress_and_malformed_rows(self):
        for row in (b"4 2 1000 0", b"1 1 3000 1", b"1 2 1000 1", b"1 2 3000 0",
                    b"1 2 3000 1002", b"1 2 3001 1", b"1 80 3000 1"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                e.progress(b"1 1 2000 1\n" + row, 10)

    def test_resources_can_be_unavailable(self):
        with patch("pathlib.Path.read_bytes", side_effect=OSError):
            self.assertEqual(e.resources(1), (None, None))
        data = samples((None,) * 4)
        for s in data:
            s["cpu_s"] = None
        self.assertIsNone(e.assess(data)["mean_cpu_pct"])
        self.assertIsNone(e.summarize(data)["rss_change_kib"])

    def test_linux_stat_fields(self):
        raw = b"1 (child ) name) S " + b"0 " * 10 + b"17 8 " + b"0 " * 8 + b"12"
        with patch("pathlib.Path.read_bytes", return_value=raw), \
             patch("os.sysconf", create=True, side_effect=[100, 4096]):
            self.assertEqual(e.resources(1), (.25, 48))

    def test_error_rate_and_cpu_interval(self):
        data = e.assess(samples())
        self.assertEqual(data["operations"], 16000)
        self.assertEqual(data["mean_cpu_pct"], 30)
        self.assertAlmostEqual(data["error_pct"], .025)

    def test_quiet_worker(self):
        data = samples()
        data[-1]["workers"][2] = 3000
        self.assertEqual(e.assess(data)["intervals_with_quiet_worker"], 1)

    def test_growth_requires_consecutive_observations(self):
        self.assertTrue(e.assess(samples())["investigate_rss"])
        self.assertFalse(e.assess(samples((5, 6, None, 7, 8)))["investigate_rss"])
        self.assertFalse(e.assess(samples((4, 5, 4, 6)))["investigate_rss"])

    def test_early_exit(self):
        result = e.monitor([sys.executable, "-c", "print('0 1 1000 0')"], 20)
        self.assertEqual(result["status"], "incomplete")
        self.assertIsNone(result["summary"])

    def test_nonzero_status(self):
        result = e.monitor([sys.executable, "-c", "raise SystemExit(3)"], 20)
        self.assertEqual(result["status"], "driver_failure")
        self.assertEqual(result["exit_code"], 3)

    def test_tiny_last_interval_excluded_from_trend(self):
        data = samples()
        result = e.summarize(data)
        self.assertEqual(result["rss_change_kib"], 3)
        self.assertAlmostEqual(result["throughput_change_pct"], -100 / 3)
        self.assertEqual(e.summarize(data + [dict(data[0], interval_s=.01, rss_kib=None)]), result)
