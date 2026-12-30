"""Check static performance output and prevent misleading comparisons."""
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest

from benchmark import assemble
from performance_dashboard import main, render
from test_benchmark import plan, row
from test_compare_performance import sample


class PerformanceDashboard(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "page.html"

    def save(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def test_signed_budget_and_private_fields(self):
        page, summary = render([sample(), sample(125)])
        for text in (page, summary):
            self.assertIn("Regression", text)
            self.assertIn("+25.00%", text)
            self.assertNotIn("toolchain_id", text)
        self.assertIn("Latest latency distribution", page)
        self.assertNotIn("<script", page)
        self.assertIn("N/A", page)

    def test_inconclusive_and_unhealthy(self):
        page, _ = render([sample(runs=3), sample(200, runs=3)])
        self.assertIn("Inconclusive", page)
        data = assemble(plan(), [row(1)], [row(1), row(5, "fail", 3), row(1)])
        page, _ = render([data])
        self.assertIn("Statistics withheld", page)
        self.assertNotIn("Latest latency", page)

    def test_profile_requires_all_stages_in_order(self):
        paths = []
        for i, size in enumerate([100, 100000, 100], 1):
            base = plan(mode="inventory", units=size, case_id=f"inventory-v1-spike-{i:02d}")
            data = assemble(base, [dict(row(3000), work_ns=50)], [dict(row(700), work_ns=20)] * 3)
            paths.append(self.save(str(i), data))
        flags = ["--profile", "spike", "-o", str(self.out)]
        for invalid in (paths[:-1], paths[::-1], [paths[0]] * 3):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(flags + invalid)
        self.assertEqual(main(flags + paths), 0)
        self.assertIn("Median by workload stage", self.out.read_text(encoding="utf-8"))

    def test_no_overwrites_or_incompatible_comparisons(self):
        path = self.save("a", sample())
        other = self.save("b", sample(host_id="other"))
        flags = ["-o", str(self.out), path]
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(flags + [other])
        self.assertFalse(self.out.exists())
        self.assertEqual(main(flags), 0)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(flags)
