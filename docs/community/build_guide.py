"""Rebuild the checked-in offline guide. Only rebuilding needs markdown-it-py."""
import hashlib
import json
from pathlib import Path
import re
from string import Template

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
KIT = "https://github.com/karthik1219/rattle-testkit/blob/b405382878205946dd0358cef9d87c67d2d76912/"
PAGES = {
    "README": "Start here",
    "COOKBOOK": "Testing cookbook",
    "TECHNIQUES": "Six techniques",
    "PERFORMANCE": "Performance lab",
    "RELIABILITY": "Reliability lab",
    "COMPATIBILITY": "Compiler lab",
    "TROUBLESHOOTING": "Troubleshooting",
    "LABS": "Evidence lab",
    "RESEARCH": "How Rattle works",
    "KEYWORDS": "56 keywords",
    "SUITES": "23 test areas",
    "RECIPE": "Add a recipe",
}
FILTERS = {"KEYWORDS": "keywords", "SUITES": "areas", "COOKBOOK": "recipes",
           "TROUBLESHOOTING": "symptoms"}
PHASES = [ROOT / "examples/stack-history" / (step + ".json")
          for step in ("baseline", "regression", "recovery")]
TEMPLATE = HERE / "guide.template.html"


def digest():
    """Detect stale generated pages on all platforms without a Markdown install."""
    h = hashlib.sha256()
    for path in [Path(__file__), TEMPLATE, *PHASES, *(HERE / (k + ".md") for k in PAGES)]:
        h.update(path.read_text(encoding="utf-8").encode("utf-8") + b"\0")
    return h.hexdigest()


def exercise():
    names = {
        "stack::joins_threads": "Thread join",
        "stack::tests::starts_empty": "Empty stack",
        "stack::tests::reads_private_fields": "Private fields",
        "stack::tests::nested::calls_both_impls_through_dyn": "Dynamic dispatch",
    }
    runs = [run for path in PHASES for run in json.loads(path.read_text(encoding="utf-8"))["runs"]]
    rows = []
    for name, label in names.items():
        cells = []
        for i in (0, 2, 4):
            badges = []
            for run in runs[i:i + 2]:
                value = run["stack_cases"][name]
                if value not in ("pass", "fail"):
                    raise ValueError("Unexpected recorded case")
                badges.append(f'<span class="{value}">{value.title()}</span>')
            cells.append("<td>" + " ".join(badges) + "</td>")
        rows.append(f'<tr><th scope="row">{label}</th>{"".join(cells)}</tr>')
    choices = "".join(f'<button aria-pressed="false" data-answer="{i}">{label}</button>'
                      for i, label in enumerate(names.values()))
    return f"""<aside class="exercise">
<div class="over">Recorded exercise · Six attempts</div>
<h2>Which stack case changed?</h2>
<p>One line was deliberately changed, then restored. Each pair shows two runs.
Choose the case that failed only during the middle phase.</p>
<table class="recording"><thead><tr><th>Case</th><th>Baseline</th>
<th>Changed</th><th>Restored</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
<div class="answers" role="group" aria-label="Choose the affected case">{choices}</div>
<p id="feedback" aria-live="polite">Select a case to check your diagnosis.</p></aside>"""


MUTATION_EXERCISE = """<aside class="exercise" id="mutants">
<div class="over">Offline exercise · Gate passes</div>
<h3>Which tests would you keep?</h3>
<p>Start with a valid guest. Add cases until both changes are detected, then
remove any redundant tests. This simulation uses the truth table above.</p>
<fieldset><legend>Include these cases</legend>
<label><input type="checkbox" checked value="11"> Both</label>
<label><input type="checkbox" value="10"> Badge only</label>
<label><input type="checkbox" value="01"> Booking only</label>
<label><input type="checkbox" value="00"> Neither</label>
</fieldset>
<p id="score" aria-live="polite"></p></aside>"""


def section(tag, md):
    source = (HERE / (tag + ".md")).read_text(encoding="utf-8")
    for other in PAGES:
        source = source.replace(f"]({other}.md)", f"](#{other})")
    source = source.replace("](../../", "](" + KIT)
    body = md.render(source)
    if tag == "README":
        heading = "<h2>Start with your task</h2>"
        body = body.replace(heading, exercise() + heading)
    if tag == "TECHNIQUES":
        body = body.replace("<!-- mutation-exercise -->", MUTATION_EXERCISE)
    if tag in FILTERS:
        field = FILTERS[tag]
        control = f"""<div class="search">
<label for="{field}">Filter {field}</label>
<input id="{field}" type="search" placeholder="Type a word, topic or test idea" autocomplete="off">
<output aria-live="polite"></output></div>
<p id="{field}-empty" hidden>No matches. Try a shorter term or clear the filter.</p>
<table data-search="{field}">"""
        body = body.replace("<table>", control, 1)
    body = re.sub(r"<table([^>]*)>", r'<div class="scroll" tabindex="0"><table\1>', body)
    body = body.replace("</table>", "</table></div>")
    return f'<section id="{tag}" tabindex="-1">{body}</section>\n'


def build():
    from markdown_it import MarkdownIt
    md = MarkdownIt("commonmark", {"html": True}).enable("table")
    template = Template(TEMPLATE.read_text(encoding="utf-8"))
    return template.substitute(
        digest=digest(),
        nav="\n".join(f'<a href="#{key}">{title}</a>' for key, title in PAGES.items()),
        sections="".join(section(tag, md) for tag in PAGES),
    )


if __name__ == "__main__":
    (HERE / "index.html").write_bytes(build().encode("utf-8"))
