"""Keep the offline community guide usable on a standard Python checkout."""
import contextlib
from html.parser import HTMLParser
import io
from pathlib import Path
import re
import tempfile
import unittest

from docs.community import build_guide as guide
from docs.community import check_reference as reference


class GuideParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []
        self.filters = []
        self.resources = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if "href" in attributes:
            self.links.append(attributes["href"])
        if "src" in attributes:
            self.resources.append(attributes["src"])
        if "data-search" in attributes:
            self.filters.append(attributes["data-search"])


class CommunityGuide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = (guide.HERE / "index.html").read_text(encoding="utf-8")
        cls.html = GuideParser()
        cls.html.feed(cls.page)
        cls.catalog = reference.read_data(guide.HERE / "catalog.json")

    def test_offline_navigation_and_filters(self):
        self.assertFalse(self.html.resources)
        self.assertEqual(len(self.html.ids), len(set(self.html.ids)))
        for link in self.html.links:
            if link.startswith("#"):
                self.assertIn(link[1:], self.html.ids)
            else:
                self.assertTrue(link.startswith("https://"), link)
        for tag in guide.PAGES:
            self.assertIn("#" + tag, self.html.links)
        self.assertCountEqual(guide.FILTERS.values(), self.html.filters)
        self.assertEqual(self.page.count('data-answer="'), 4)

    def test_all_cookbook_recipes_have_source_links_and_answers(self):
        from cookbook import RECIPES
        source = (guide.HERE / "TECHNIQUES.md").read_text(encoding="utf-8")
        self.assertEqual(source.count("<summary>"), len(RECIPES))
        self.assertIn(guide.MUTATION_EXERCISE, self.page)
        for name, (package, _) in RECIPES.items():
            self.assertIn("--only " + name, source)
            self.assertIn(guide.KIT + "examples/projects/" + package + "/src/lib.rt", self.html.links)

    def test_performance_recipes_cover_all_profiles(self):
        from inventory_load import PROFILES
        source = (guide.HERE / "PERFORMANCE.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^## ([0-9]+)\. ", source, re.M),
                         [str(i) for i in range(1, 13)])
        for profile in PROFILES:
            self.assertIn("profile " + profile, source)
        self.assertIn("#PERFORMANCE", self.html.links)
        for script in ("action_times.py", "examples/performance/probe.py"):
            self.assertIn(guide.KIT + script, self.html.links)

    def test_reliability_lab_and_live_packages_are_linked(self):
        text = (guide.HERE / "RELIABILITY.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^## ([0-9]+)\. ", text, re.M),
                         [str(i) for i in range(1, 13)])
        self.assertIn("#RELIABILITY", self.html.links)
        self.assertIn("reliability_lab.py --demo", text)
        self.assertIn("reliability_lab.py --driver-root", text)
        for name in ("workers", "reservations", "recovery", "waitgraph", "soak", "permits"):
            self.assertIn(name, text)
            self.assertTrue((guide.ROOT / "examples" / name / "BUILD.bazel").is_file())

    def test_compiler_recipes_and_tools(self):
        source = (guide.HERE / "COMPATIBILITY.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^## ([0-9]+)\. ", source, re.M),
                         [str(i) for i in range(1, 13)])
        self.assertIn("#COMPATIBILITY", self.html.links)
        self.assertIn("compatibility_lab.py --demo", source)
        self.assertIn("compatibility_lab.py --workspace", source)
        for script in ("diagnostic_testing", "proof_regression", "differential", "metamorphic"):
            self.assertIn(guide.KIT + script + ".py", self.html.links)

    def test_page_is_current(self):
        self.assertIn("Source digest " + guide.digest(), self.page,
                      "Run docs/community/build_guide.py after changing the guide")
        self.assertIn(guide.exercise().split("<table")[0], self.page)
        self.assertEqual(self.page.count('<span class="pass">'), 22)
        self.assertEqual(self.page.count('<span class="fail">'), 2)

    def test_local_markdown_links(self):
        for tag in guide.PAGES:
            source = (guide.HERE / (tag + ".md")).read_text(encoding="utf-8")
            for link in re.findall(r"\]\(([^)]+)\)", source):
                if link.startswith("https://"):
                    continue
                path, _, anchor = link.partition("#")
                target = (guide.HERE / path).resolve()
                target.relative_to(guide.ROOT)
                self.assertTrue(target.is_file(), link)
                if anchor:
                    headings = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)
                    self.assertIn(anchor, [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                                           for h in headings], link)

    def test_catalog_matches_tables_and_recordings(self):
        with contextlib.redirect_stdout(io.StringIO()):
            reference.check_catalog(self.catalog)
            reference.check_recording(guide.ROOT)
        words = (guide.HERE / "KEYWORDS.md").read_text(encoding="utf-8")
        suites = (guide.HERE / "SUITES.md").read_text(encoding="utf-8")
        for row in self.catalog["keywords"]:
            self.assertIn("[`{word}`](".format(**row), words)
            meaning = ". ".join(filter(None, (row["meaning"], row["dialect"])))
            self.assertIn("#L{line}) | `{token}` | {description} | {exercise} |".format(
                description=meaning, **row), words)
        for row in self.catalog["families"]:
            self.assertIn("/tests/{name}) | {files} | {area} | {exercise} |".format(**row), suites)

    def test_bad_reference_data_is_rejected(self):
        with self.assertRaises(ValueError):
            reference.check_catalog(dict(self.catalog, keywords=self.catalog["keywords"][:-1]))
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "duplicate.json"
            broken.write_text('{"revision":"first","revision":"second"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                reference.read_data(broken)


if __name__ == "__main__":
    unittest.main()
