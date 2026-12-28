"""Verify the optional attempt-level export independently of the project adapter."""
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from junit import export


class AttemptExport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "results.json"
        self.output = Path(tmp.name) / "results.xml"

    def sample(self, codes):
        runs = [dict(run=i, exit_code=c, command="private", stdout="private")
                for i, c in enumerate(codes, 1)]
        failed = sum(c != 0 for c in codes)
        label = "ALL PASS" if not failed else "ALL FAIL" if failed == len(codes) else "MIXED"
        return dict(demo=False, failed=failed, passed=len(codes)-failed, runs=runs,
                    result=label, case_id="private", path="private")

    def test_pass_mixed_and_failure(self):
        for i, codes in enumerate(((0, 0), (1, 0, 3), (3, 3))):
            data = self.sample(codes)
            data["runs"][0]["seconds"] = 0.125
            self.source.write_text(json.dumps(data))
            target = self.output.with_name(f"{i}.xml")
            export(self.source, target)
            suite = ET.parse(target).getroot()
            self.assertEqual(len(suite), len(codes))
            self.assertEqual(len(suite.findall("testcase/failure")), data["failed"])
            self.assertEqual(suite[0].get("time"), "0.125")
            self.assertIsNone(suite[1].get("time"))
            self.assertNotIn("private", target.read_text())
            self.assertNotIn("timeout", target.read_text())

    def test_reject_invalid_and_demo_and_never_overwrite(self):
        data = self.sample([0, 3])
        for wrong in (dict(data, failed=0), dict(data, demo=True), {}):
            self.source.write_text(json.dumps(wrong))
            with self.assertRaises(ValueError):
                export(self.source, self.output)
            self.assertFalse(self.output.exists())
        self.source.write_text(json.dumps(data))
        self.output.write_text("existing")
        with self.assertRaises(FileExistsError):
            export(self.source, self.output)
        self.assertEqual(self.output.read_text(), "existing")

    def test_verified_timeout_differs_from_exit_three(self):
        data = self.sample([3, 3])
        data["target"] = "//sample:target"
        data["runs"][0]["outcome"] = "fail"
        data["runs"][1]["outcome"] = "timeout"
        self.source.write_text(json.dumps(data))
        export(self.source, self.output)
        messages = [f.get("message") for f in ET.parse(self.output).findall("testcase/failure")]
        self.assertEqual(messages, ["Nonzero exit", "Test timeout"])
