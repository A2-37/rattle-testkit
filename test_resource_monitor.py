"""Real foreground process checks plus portable resource fixtures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import benchmark
import resource_monitor as monitor
from compare_performance import compare
from test_benchmark import plan, row


class Resources(unittest.TestCase):
    def fixture(self, peak):
        rows = [dict(row(10**9), usage=dict(user_s=0.5, system_s=0.25, peak_kib=value))
                for value in (900, 40, peak)]
        return benchmark.assemble(plan(resource_mode="linux-wait4", runs=2), rows[:1], rows[1:])

    def test_warmup_excluded_and_memory_growth_signed(self):
        result = monitor.summary(self.fixture(30))
        self.assertEqual(result, dict(cpu_seconds=1.5, cpu_percent=75, peak_kib=40, peak_change_kib=-10))
        self.assertIsNone(monitor.summary(self.fixture(None))["peak_kib"])

    def test_invalid_and_unexpected_metrics(self):
        for peak in (-1, True, 0, 1.5):
            with self.assertRaises(ValueError):
                self.fixture(peak)
        for field in ("user_s", "system_s"):
            usage = dict(user_s=0, system_s=1, peak_kib=3)
            usage[field] = float("inf")
            with self.assertRaises(ValueError):
                monitor.validate_usage(usage)
        with self.assertRaises(ValueError):
            benchmark.validate_row(dict(row(1), usage={}), "command")

    def test_unsupported_platform_explicitly_reports_unavailable(self):
        with patch.object(monitor, "method", return_value="unavailable"), \
                tempfile.TemporaryDirectory() as temp, redirect_stdout(io.StringIO()) as log:
            path = Path(temp) / "data"
            self.assertEqual(benchmark.main(["--warmup", "0", "--runs", "2", "--resources",
                                             "--json-report", str(path), "--", sys.executable,
                                             "-c", "pass"]), 0)
            data = benchmark.read_benchmark(path)
            self.assertIn("unavailable", log.getvalue())
            self.assertNotIn("usage", data["samples"][0])
            self.assertEqual(data["plan"]["resource_mode"], "unavailable")

    def test_instrumentation_changes_scope(self):
        data = self.fixture(50)
        plain = benchmark.collect(plan(runs=2), lambda: row(12))
        with self.assertRaises(ValueError):
            compare(data, plain)

    def test_linux_exit_deadline_and_roundtrip(self):
        if monitor.method() != "linux-wait4":
            self.assertEqual(monitor.method(), "unavailable")
            return
        for script, limit, expected in (("print(1)", 10, 0), ("raise SystemExit(7)", 10, 7),
                                        ("import time;time.sleep(10)", 0.1, None)):
            ns, code, _, usage = monitor.observe([sys.executable, "-c", script], limit)
            self.assertEqual(code, expected)
            self.assertGreater(ns, 0)
            monitor.validate_usage(usage)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test"
            data = self.fixture(60)
            path.write_text(json.dumps(data))
            self.assertEqual(benchmark.read_benchmark(path), data)
