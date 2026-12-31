from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import compatibility as env
import compatibility_lab as lab
import compatibility_reports as checks
from compatibility_dashboard import render


class CompilerReview(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.demo = checks.synthetic()

    def healthy(self):
        data = checks.synthetic()
        data["differential"]["mutant"] = False
        for row in data["differential"]["cases"]:
            row.update(actual=row["expected"], outcome="match")
        rel = data["relations"]
        rel.update(mutant=None, failures=dict.fromkeys(rel["failures"], 0), witness=None)
        return data

    def test_demo(self):
        html, ok = render(self.demo, demo=True)
        self.assertFalse(ok)
        for label in ("Synthetic exercise", "No compiler run", "23", "25", "--replay 0 0"):
            self.assertIn(label, html)
        self.assertEqual(html.count('<tr class="review">'), 6)
        self.assertNotIn("<script", html)

    def test_no_clobber(self):
        folder = str(self.root / "out")
        with patch("builtins.print"):
            self.assertEqual(lab.main(["--demo", "--output", folder]), 0)
            self.assertEqual(lab.main(["--demo", "--output", folder]), 2)
        self.assertEqual([p.name for p in Path(folder).iterdir()], ["index.html"])

    def test_roundtrip(self):
        data = self.healthy()
        for name, report in data.items():
            env.save_report(self.root / (name + ".json"), report)
        self.assertEqual(checks.read(self.root), data)
        with patch("builtins.print"):
            result = lab.main(["--reports", str(self.root), "--baseline", str(self.root),
                               "--output", str(self.root / "out")])
        self.assertEqual(result, 0)
        html = (self.root / "out/index.html").read_text(encoding="utf-8")
        self.assertIn("Same observations", html)
        self.assertNotIn(str(self.root), html)

    def test_foreign_binary(self):
        self.demo["diagnostics"]["compiler_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            render(self.demo)

    def test_unsupported_schema(self):
        self.demo["proofs"]["schema"] = "rattle-proofs/2"
        with self.assertRaises(ValueError):
            render(self.demo)

    def test_missing_or_duplicate_case(self):
        for name in ("diagnostics", "proofs", "differential"):
            data = checks.synthetic()
            rows = data[name]["cases"]
            rows[1] = rows[0]
            with self.assertRaises(ValueError):
                render(data)
            rows.pop()
            with self.assertRaises(ValueError):
                render(data)

    def test_no_unchecked_data(self):
        for name, key in (("diagnostics", "control"), ("proofs", "runtime"),
                          ("differential", "mode"), ("diagnostics", "log")):
            data = checks.synthetic()
            data[name]["cases"][0][key] = "<script>"
            with self.assertRaises(ValueError):
                render(data)

    def test_consistent_status(self):
        for key, value in (("actual", 25), ("outcome", "match"), ("expected", True)):
            data = checks.synthetic()
            data["differential"]["cases"][0][key] = value
            with self.assertRaises(ValueError):
                render(data)

    def test_witness_must_match_input(self):
        for key, value in (("index", 1), ("trials", 769), ("original", [5, 5]),
                           ("reduced", [144, 0]), ("violations", ["halve"])):
            data = checks.synthetic()
            data["relations"]["witness"][key] = value
            with self.assertRaises(ValueError):
                render(data)

    def test_bad_counts(self):
        for value in (-1, True, 2, 0):
            data = checks.synthetic()
            data["relations"]["failures"]["another_box"] = value
            with self.assertRaises(ValueError):
                render(data)

    def test_mismatched_inputs(self):
        result = checks.changes(self.healthy(), self.demo)
        self.assertIsNone(result["differential"])
        self.assertIsNone(result["relations"])

    def test_accepted_invalid(self):
        after = self.healthy()
        after["diagnostics"]["cases"][0]["invalid"] = "accepted"
        page, ok = render(after, self.healthy())
        self.assertFalse(ok)
        self.assertIn("Changed observations · unclosed", page)

    def test_report_revision_change(self):
        other = self.healthy()
        other["environment"]["revision"] = "d"*40
        page, ok = render(self.healthy(), other)
        self.assertFalse(ok)
        self.assertIn("Environment status · changed", page)

    def test_incomplete_identity(self):
        data = self.healthy()
        data["environment"]["revision"] = None
        page, ok = render(data)
        self.assertFalse(ok)
        self.assertIn("Missing evidence", page)

    def test_missing_report(self):
        with patch("builtins.print") as printer:
            result = lab.main(["--reports", str(self.root), "--output", str(self.root / "out")])
            self.assertEqual(result, 2)
            self.assertNotIn(str(self.root), str(printer.call_args))

    def test_incomplete_collection(self):
        with patch.object(lab.env, "observe", return_value=self.demo["environment"]), \
                patch.object(lab.diag, "run", side_effect=ValueError), patch("builtins.print"):
            result = lab.main(["--workspace", str(self.root), "--output", str(self.root / "out")])
        self.assertEqual(result, 2)
        self.assertFalse((self.root / "out/index.html").exists())
