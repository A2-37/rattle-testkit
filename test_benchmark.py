"""Benchmark plans, observations and privacy checks without Bazel."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import benchmark as bench


def plan(**changes):
    value = dict(case_id="batch", host_id="lab", toolchain_id="build", warmup=1, runs=3,
                 mode="command", target=None, units=2, timeout_seconds=30)
    value.update(changes)
    return value


def row(ns, status="pass", code=0):
    return dict(elapsed_ns=ns, status=status, exit_code=code)


class Benchmarks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "bench.json"

    def test_warmup_is_retained_but_excluded(self):
        report = bench.collect(plan(), iter(row(i * 10**9) for i in [90, 3, 1, 2]).__next__)
        stats = report["statistics"]
        self.assertEqual(stats["min_s"], 1)
        self.assertEqual(stats["max_s"], 3)
        self.assertEqual(stats["median_s"], 2)
        self.assertEqual(stats["mean_s"], 2)
        self.assertEqual(stats["stdev_s"], 1)
        self.assertEqual(stats["cv"], 0.5)
        self.assertEqual(stats["units_per_second"], 1)
        self.assertEqual(report["warmups"][0]["elapsed_ns"], 90 * 10**9)

    def test_nearest_rank_sample_requirements(self):
        for p, minimum in [(90, 10), (95, 20), (99, 100)]:
            numbers = [n * 10**9 for n in range(1, minimum + 1)]
            field = f"p{p}_s"
            self.assertIsNone(bench.statistics_for(numbers[:-1], 1)[field])
            self.assertEqual(bench.statistics_for(numbers, 1)[field], minimum-1)
        self.assertIsNone(bench.statistics_for([1], 1)["stdev_s"])

    def test_any_failure_withholds_performance(self):
        for failed in (row(1, "fail", 3), row(1, "process_timeout", None)):
            for index in (0, 2):
                values = [row(20)] * 4
                values[index] = failed
                data = bench.collect(plan(), iter(values).__next__)
                self.assertIsNone(data["statistics"])
                self.path.write_text(json.dumps(data))
                self.assertEqual(bench.read_benchmark(self.path), data)

    def test_tampering_and_invalid_inputs(self):
        for change in (dict(warmup=-1), dict(runs=True), dict(runs=0), dict(units=0),
                       dict(timeout_seconds=float("nan")), dict(host_id="private/name")):
            with self.assertRaises(ValueError):
                bench.collect(plan(**change), self.fail)
        data = bench.collect(plan(), lambda: row(5))
        for update in [dict(statistics=None), dict(schema="old"), dict(samples=[]),
                       dict(samples=[row(0)]*3), dict(log="secret"),
                       dict(samples=[row(3, "test_timeout", 3)]*3),
                       dict(statistics=dict(data["statistics"], mean_s=5))]:
            self.path.write_text(json.dumps(dict(data, **update)))
            with self.assertRaises(ValueError):
                bench.read_benchmark(self.path)

    def test_real_command_roundtrip_and_collision(self):
        command = ["--runs", "2", "--warmup", "0", "--json-report", str(self.path),
                   "--", sys.executable, "-c", "print('private marker')"]
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            self.assertEqual(bench.main(command), 0)
            with self.assertRaises(SystemExit):
                bench.main(command)
        self.assertEqual(len(bench.read_benchmark(self.path)["samples"]), 2)
        for value in ("private marker", str(self.path), sys.executable):
            self.assertNotIn(value, self.path.read_text() + out.getvalue())

    def test_deadline_and_failed_invocation_return_one(self):
        for event in (subprocess.TimeoutExpired([], 1), subprocess.CompletedProcess([], 3)):
            with patch("benchmark.subprocess.run", side_effect=[event]), redirect_stdout(io.StringIO()):
                self.assertEqual(bench.main(["--json-report", str(self.path), "--runs", "1",
                                              "--warmup", "0", "--", "child"]), 1)
            self.assertIsNone(bench.read_benchmark(self.path)["statistics"])
            self.path = self.path.with_suffix(".second")

    def test_verified_bazel_timeout_is_distinct_from_failure(self):
        for kind, status in [("test_timeout", "test_timeout"), ("runtime_failure", "fail"),
                             ("process_timeout", "process_timeout")]:
            def adapter(cmd, **kwargs):
                code = None if kind == "process_timeout" else 3
                Path(cmd[-1]).write_text(json.dumps(dict(kind=kind, bazel_exit_code=code)))
                return subprocess.CompletedProcess([], code or 2)
            with patch("subprocess.run", side_effect=adapter):
                result = bench.run_once(plan(mode="bazel", target="//a:b", units=1), [], self.path.parent)
            self.assertEqual(result["status"], status)
