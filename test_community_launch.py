"""Offline checks for the public contribution paths."""
from pathlib import Path
import re
import unittest
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
GITHUB = "https://github.com/karthik1219/rattle-testkit"


def read(file):
    return (ROOT / file).read_text(encoding="utf-8")


def links(file):
    return re.findall(r"\]\(([^)]+)\)", read(file))


class CommunityLaunch(unittest.TestCase):
    def test_starter_search_limits_results_to_open_issues(self):
        for file in ("README.md", "CONTRIBUTING.md", "docs/TRIAGE.md"):
            queries = [parse_qs(urlsplit(url).query).get("q", [""])[0]
                       for url in links(file) if url.startswith(GITHUB + "/issues?")]
            self.assertTrue(any(all(term in query.split() for term in ("is:issue", "is:open"))
                                and 'label:"good first issue"' in query for query in queries), file)

    def test_linked_issue_forms_exist(self):
        forms = set()
        for file in ("README.md", "SUPPORT.md", "CONTRIBUTING.md"):
            for url in links(file):
                if url.startswith(GITHUB + "/issues/new?"):
                    name, = parse_qs(urlsplit(url).query)["template"]
                    self.assertEqual(Path(name).name, name)
                    self.assertTrue((ROOT / ".github/ISSUE_TEMPLATE" / name).is_file())
                    forms.add(name)
        self.assertTrue({"bug-report.yml", "intermittent-failure.yml", "testing-recipe.yml"} <= forms)

    def test_issue_inputs_have_distinct_identifiers(self):
        for path in (ROOT / ".github/ISSUE_TEMPLATE").glob("*.yml"):
            if path.name == "config.yml":
                continue
            source = path.read_text(encoding="utf-8")
            ids = re.findall(r"^ +id: (\S+)$", source, re.M)
            self.assertEqual(len(ids), len(set(ids)), path.name)
            self.assertGreater(len(ids), 0, path.name)

    def test_discussion_forms_match_public_routes(self):
        forms = ROOT / ".github/DISCUSSION_TEMPLATE"
        prefix = GITHUB + "/discussions/categories/"
        config = read(".github/ISSUE_TEMPLATE/config.yml")
        for slug in ("q-a", "ideas", "show-and-tell"):
            target = prefix + slug
            self.assertIn(target, links("SUPPORT.md"))
            self.assertIn(target, links("README.md"))
            self.assertIn("url: " + target, config)
            template = (forms / (slug + ".yml")).read_text(encoding="utf-8")
            self.assertIn("id: source", template)
            self.assertIn("credentials", template)
        self.assertIn(prefix + "announcements", links("SUPPORT.md"))

    def test_roadmap_entry_points_and_examples(self):
        for file in ("README.md", "CONTRIBUTING.md", "SUPPORT.md"):
            self.assertIn("ROADMAP.md", links(file))
        for link in links("ROADMAP.md"):
            if link.startswith("https://"):
                continue
            path, _, anchor = link.partition("#")
            target = (ROOT / path).resolve()
            target.relative_to(ROOT)
            self.assertTrue(target.is_file(), link)
            if anchor:
                titles = re.findall(r"^#+ (.+)$", read(path), re.M)
                self.assertIn(anchor, [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                                       for h in titles], link)

    def test_roadmap_uses_the_same_starter_issues_as_contributors(self):
        def examples(file):
            return {url for url in links(file)
                    if url.startswith(GITHUB + "/issues/") and url.rsplit("/", 1)[1].isdigit()}

        self.assertTrue(examples("ROADMAP.md"))
        self.assertTrue(examples("ROADMAP.md") <= examples("CONTRIBUTING.md"))
