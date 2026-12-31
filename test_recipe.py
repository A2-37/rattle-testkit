from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import recipe


class RecipeContributor(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "draft.md"
        self.example = (recipe.GUIDE.parents[2] / "examples/stack-history/recipe.md").read_text(
            encoding="utf-8")

    def invoke(self, *args):
        messages = io.StringIO()
        with redirect_stdout(messages), redirect_stderr(messages):
            code = recipe.main([args[0], str(self.path), *args[1:]])
        self.assertNotIn(str(self.path), messages.getvalue())
        return code, messages.getvalue()

    def test_draft_uses_guide(self):
        for label in recipe.EVIDENCE:
            draft = recipe.draft(label)
            self.assertIn(recipe.PREFIX + label, draft)
            self.assertEqual(draft.replace(recipe.PREFIX + label + "\n\n", ""), recipe.outline())
            self.assertIsNotNone(recipe.check(draft))

    def test_keep_existing_work(self):
        self.assertEqual(self.invoke("new", "--evidence", "synthetic")[0], 0)
        before = self.path.read_bytes()
        self.assertEqual(self.invoke("new", "--evidence", "live")[0], 2)
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(self.invoke("check")[0], 1)

    def test_completed_recording(self):
        self.path.write_bytes(self.example.replace("\n", "\r\n").encode("utf-8-sig"))
        self.assertEqual(self.invoke("check")[0], 0)

    def test_all_sections_required_once_in_order(self):
        for heading in recipe.SECTIONS:
            marker = "## " + heading
            for substitute in ("", marker + "\n" + marker):
                self.assertIsNotNone(recipe.check(self.example.replace(marker, substitute)))
        self.assertIsNotNone(recipe.check(self.example.replace("## Scope", "## Repair")))

    def test_empty_explanation(self):
        source = self.example.split("## Repair")[0] + "## Repair\n\n"
        self.assertIn("Repair", recipe.check(source))

    def test_prompt_left_in_draft(self):
        self.assertIn("template", recipe.check(self.example + "\n" + recipe.outline().splitlines()[3]))

    def test_evidence_required(self):
        marker = recipe.PREFIX + "recorded"
        for replacement in ("", marker + "\n" + marker, recipe.PREFIX + "unknown"):
            self.assertIsNotNone(recipe.check(self.example.replace(marker, replacement)))

    def test_headings_in_code(self):
        for fence in ("```", "~~~~"):
            snippet = "\n" + fence + "\n## Control\n## Repair\n"
            self.assertIsNotNone(recipe.check(self.example + snippet))
            self.assertIsNone(recipe.check(self.example + snippet + fence))

    def test_never_run_or_echo_example(self):
        guard = self.path.with_name("unsafe")
        self.path.write_text("# private-heading\n```python\nopen(" + repr(str(guard)) +
                             ", 'w')\n```\n", encoding="utf-8")
        code, message = self.invoke("check")
        self.assertEqual(code, 1)
        self.assertNotIn("private-heading", message)
        self.assertFalse(guard.exists())

    def test_missing_invalid_and_oversize_files(self):
        self.assertEqual(self.invoke("check")[0], 2)
        for raw in (b"\xff", b"A" * 65537):
            self.path.write_bytes(raw)
            self.assertEqual(self.invoke("check")[0], 2)
