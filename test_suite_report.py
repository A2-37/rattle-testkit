"""The suite dashboard and XML must tell the same story as the target evidence."""
from html.parser import HTMLParser
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from suite_report import junit, overview, publish_overview


def project(key, outcomes):
    cases = ["gate::valid", "gate::invalid"]
    runs = []
    for index, (result, details) in enumerate(outcomes, 1):
        runs.append(dict(run=index, outcome=result, seconds=0.3, case_results=details))
    return dict(case_id=key, case_names=cases, target=f"//sample:{key}", runs=runs,
                failed=sum(r["outcome"] != "pass" for r in runs))


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.urls.append(dict(attrs)["href"])


class SuiteReport(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(case_id="a", target="//sample:a", status="complete", passed=1, failed=1, timeouts=1),
            dict(case_id="b", target="//sample:b", status="incomplete", stages=["verification_failure"]),
            dict(case_id="c", target="//sample:c", status="not_run"),
        ]
        self.samples = {"a": project("a", [
            ("pass", {"gate::valid": "pass", "gate::invalid": "ignored"}),
            ("fail", {"gate::valid": "pass", "gate::invalid": "timeout"}),
            ("timeout", None)])}

    def test_links_cover_only_available_evidence(self):
        page = overview(self.rows, self.samples, {})
        links = Links()
        links.feed(page)
        self.assertCountEqual(links.urls, ["target-a/dashboard.html", "target-b/diagnostics.json",
                                         "summary.md", "suite.json", "junit.xml"])
        for label in ("Failure and timeout", "Contract verification stage failed", "Not run"):
            self.assertIn(label, page)
        self.assertNotIn("http:", page)
        self.assertNotIn("<script", page)

    def test_comparison_uses_the_matching_target_and_historical_sample_size(self):
        old = {"a": project("a", [("pass", None), ("pass", None)])}
        self.assertIn("0/2 → 2/3", overview(self.rows, self.samples, old))
        self.assertNotIn("0/2 →", overview(self.rows, self.samples, {}))

    def test_xml_distinguishes_missing_and_skipped_targets_from_case_failures(self):
        root = ET.fromstring(junit(self.rows, self.samples))
        for key, expected in dict(tests=7, failures=2, errors=1, skipped=2).items():
            self.assertEqual(root.get(key), str(expected))
        self.assertEqual([node.get("name") for node in root.findall(".//testcase[failure]")],
                         ["gate::invalid", "//sample:a"])
        self.assertEqual(root.find(".//testcase[error]").get("name"), "//sample:b")
        self.assertEqual(root.find(".//testcase[error]/error").get("message"),
                         "Contract verification stage failed")
        self.assertEqual(root.find(".//testcase[@name='//sample:c']/skipped").tag, "skipped")

    def test_single_target_result_and_exclusive_publication(self):
        rows = [dict(self.rows[0], failed=0, passed=3, timeouts=0)]
        samples = {"a": project("a", [("pass", None)] * 3)}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            publish_overview(root, rows, samples, {})
            with self.assertRaises(FileExistsError):
                publish_overview(root, self.rows, self.samples, {})
            self.assertEqual(ET.parse(root / "junit.xml").getroot().get("tests"), "3")
            page = (root / "dashboard.html").read_text(encoding="utf-8")
            self.assertIn('class="pass"', page)
            self.assertNotIn("target-b/", page)
