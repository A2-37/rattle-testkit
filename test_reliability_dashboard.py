"""Regression checks for the standalone reliability reader and walkthrough."""
import contextlib
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import tempfile
import unittest

import reliability_dashboard as dashboard
import reliability_lab as lab
from reliability_reports import read


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.sections = []
        self.active = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "section":
            self.sections.append(attrs["id"])
        if tag == "a":
            self.links.append(attrs["href"])
        if tag in ("script", "iframe", "link", "object") or "src" in attrs:
            self.active.append(tag)


class Dashboard(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def save(self, data, name="input.json"):
        path = self.root / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_exercise_is_offline_and_explicitly_synthetic(self):
        folder = self.root / "demo"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lab.main(["--demo", "--output", str(folder)]), 0)
        html = (folder / "index.html").read_text(encoding="utf-8")
        page = Page()
        page.feed(html)
        self.assertFalse(page.active)
        self.assertEqual(len(page.sections), 5)
        self.assertEqual(page.links, ["#" + s for s in page.sections] + ["#top"])
        for term in ("Simulation", "Baseline/s", "circular wait", "oversold",
                     "P99", "Investigate four rising memory samples", "ack lost"):
            self.assertIn(term, html)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(lab.main(["--demo", "--output", str(folder)]), 2)
        self.assertEqual((folder / "index.html").read_text(encoding="utf-8"), html)

    def test_reproduction_uses_only_public_options(self):
        path = self.save(lab.demo_workers(), "not-for-publication.json")
        html = dashboard.render([path])
        self.assertIn("Reproduce the exercise", html)
        self.assertIn("--seed 11", html)
        self.assertNotIn("not-for-publication", html)

    def test_round_trip_all_five(self):
        for factory in (lab.demo_workers, lab.demo_shop, lab.demo_faults, lab.demo_progress, lab.demo_soak):
            data = factory()
            self.assertEqual(read(self.save(data)), (data, False))

    def test_cannot_merge_synthetic_and_driver_evidence(self):
        first = self.save(dict(lab.demo_shop(), simulation=True))
        second = self.save(lab.demo_progress(), "observed.json")
        with self.assertRaises(ValueError):
            dashboard.render([first, second])

    def test_incompatible_baseline(self):
        first = self.save(lab.demo_workers())
        second = self.save(dict(lab.demo_workers(), seed=42), "other.json")
        for base in (first, second):
            with self.assertRaises(ValueError):
                dashboard.render([first], base)

    def test_failure_with_no_measurements(self):
        data = lab.demo_workers()
        data["batches"] = data["batches"][:1]
        data["batches"][0].update(status="process_timeout", exit_code=None,
                                  statistics=None, workers=None)
        html = dashboard.render([self.save(data)])
        self.assertIn("process timeout", html)
        self.assertIn("N/A", html)

    def test_reject_missing_or_inconsistent_workers(self):
        data = lab.demo_workers()
        data["batches"][0]["workers"][0]["completed"] = 99
        with self.assertRaises(ValueError):
            read(self.save(data))
        data = lab.demo_workers()
        data["batches"].pop()
        with self.assertRaises(ValueError):
            read(self.save(data))

    def test_reject_invalid_timing(self):
        for metric, value in [("requests_per_s", 1), ("median_s", float("nan")),
                              ("p95_s", -1), ("p99_s", None)]:
            data = lab.demo_workers()
            data["batches"][1]["statistics"][metric] = value
            with self.assertRaises(ValueError):
                read(self.save(data))

    def test_reject_false_inventory_balance(self):
        for key, value in [("remaining", 1), ("distinct", 0), ("matched", False), ("rejected", 99)]:
            data = lab.demo_shop()
            data["records"][0][key] = value
            with self.assertRaises(ValueError):
                read(self.save(data))

    def test_waits_are_replayed(self):
        data = lab.demo_progress()
        data["events"].pop()
        with self.assertRaises(ValueError):
            read(self.save(data))

    def test_faults_are_replayed(self):
        data = lab.demo_faults()
        data["records"][-1]["events"][-1]["after"] = 14
        with self.assertRaises(ValueError):
            read(self.save(data))

    def test_endurance_counters_and_summary(self):
        for key, value in [("cpu_s", -1), ("rss_kib", 0), ("workers", [1, 2, 3, 4]),
                           ("requests_per_s", 5), ("errors", 4)]:
            data = lab.demo_soak()
            data["samples"][1][key] = value
            with self.assertRaises(ValueError):
                read(self.save(data))
        data = lab.demo_soak()
        data["summary"]["sampled_peak_kib"] = 2
        with self.assertRaises(ValueError):
            read(self.save(data))

    def test_legacy_reports_remain_separate(self):
        with self.assertRaises((KeyError, ValueError)):
            read(self.save({"runs": []}))

    def test_no_arbitrary_strings_or_filenames_in_html(self):
        data = lab.demo_shop()
        path = self.save(data, "confidential.json")
        self.assertNotIn("confidential", dashboard.render([path]))
        data["records"][0]["status"] = "<script>alert(1)</script>"
        with self.assertRaises(ValueError):
            dashboard.render([self.save(data)])

    def test_duplicate_fields(self):
        path = self.root / "duplicate.json"
        path.write_text('{"schema":"workers-v1","schema":"workers-v1"}')
        with self.assertRaises(ValueError):
            read(path)
