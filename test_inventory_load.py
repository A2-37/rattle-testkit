"""Driver protocol and bounded scheduling tests. No live timing assertions."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from benchmark import assemble, read_benchmark
import inventory_load as load
from test_benchmark import plan, row


class LoadProfiles(unittest.TestCase):
    def test_driver_must_check_the_expected_quantity(self):
        self.assertEqual(load.driver_time(b"10 430\n", 10), 430)
        for raw in (b"10 0\n", b"1 44\n", b"10 -1\n", b"10 9\nlog", b"secret", b"10 inf\n"):
            with self.assertRaises(ValueError):
                load.driver_time(raw, 10)

    def test_inventory_uses_inner_time_only(self):
        config = plan(mode="inventory", units=10, runs=1, warmup=0)
        observation = dict(row(9000), work_ns=500)
        report = assemble(config, [], [observation])
        self.assertEqual(report["statistics"]["median_s"], 500/1e9)
        for value in (None, True, 0, 10000):
            with self.assertRaises(ValueError):
                assemble(config, [], [dict(observation, work_ns=value)])

    def test_failure_discards_apparent_timing(self):
        for event in [subprocess.CompletedProcess([], 1, b"10 50\n"), subprocess.TimeoutExpired([], 1)]:
            with patch("subprocess.run", side_effect=[event]):
                data = load.invoke(Path("."), plan(units=10))
            self.assertIsNone(data["work_ns"])
            self.assertNotEqual(data["status"], "pass")

    def test_five_profiles_and_ordered_spike(self):
        self.assertEqual(set(load.PROFILES), {"load", "stress", "spike", "endurance", "volume"})
        self.assertEqual(load.PROFILES["volume"], (10, 100, 1000, 10000, 100000))
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            dest = Path(tmp) / "profile"
            args = ["--driver", sys.executable, "--profile", "spike", "--output", str(dest),
                    "--host-id", "lab", "--toolchain-id", "dev", "--runs", "3", "--warmup", "1"]
            with patch("inventory_load.invoke", return_value=dict(row(90), work_ns=25)) as run:
                self.assertEqual(load.main(args), 0)
                self.assertEqual(run.call_count, 12)
            stages = [read_benchmark(p)["plan"] for p in sorted(dest.glob("*.json"))]
            self.assertEqual([p["units"] for p in stages], [100, 100000, 100])
            self.assertEqual(len(set(p["case_id"] for p in stages)), 3)
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                load.main(args)

    def test_stop_at_failed_stage(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()):
            dest = Path(tmp) / "profile"
            args = ["--driver", sys.executable, "--profile", "volume", "--output", str(dest),
                    "--host-id", "lab", "--toolchain-id", "dev", "--runs", "2", "--warmup", "0"]
            with patch("inventory_load.invoke", return_value=dict(row(90, "fail", 1), work_ns=None)):
                self.assertEqual(load.main(args), 1)
            files = list(dest.glob("*.json"))
            self.assertEqual(len(files), 1)
            self.assertIsNone(read_benchmark(files[0])["statistics"])
