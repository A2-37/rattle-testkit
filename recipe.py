"""Start a community recipe from the field guide or check its outline offline."""
import argparse
from pathlib import Path
import re
import sys

from testkit import publish_text

GUIDE = Path(__file__).resolve().parent / "docs/community/RECIPE.md"
SECTIONS = ("Scope", "Control", "Deliberate change", "Observed result", "Repair")
EVIDENCE = ("recorded", "synthetic", "upstream fixture", "source-reviewed", "live")
PREFIX = "**Evidence** · "


def outline():
    source = GUIDE.read_text(encoding="utf-8")
    match = re.search(r"^```markdown\n(.*?)^```$", source, re.M | re.S)
    if not match:
        raise ValueError("missing recipe template")
    return match[1]


def draft(evidence):
    if evidence not in EVIDENCE:
        raise ValueError("unknown evidence")
    return outline().replace("## Scope\n", f"## Scope\n{PREFIX}{evidence}\n\n", 1)


def check(source):
    """Check the short recipe format, ignoring headings inside fenced examples."""
    original = set(outline().splitlines())
    lines = source.splitlines()
    if not lines or not re.fullmatch(r"# +\S.*", lines[0]) or lines[0].strip() in original:
        return "Replace the example title with a specific testing question."
    sections = []
    seen = set()
    fence = ""
    for line in lines[1:]:
        if fence:
            if line.strip().startswith(fence) and set(line.strip()) == {fence[0]}:
                fence = ""
            continue
        start = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if start:
            fence = start[1]
            continue
        line = line.strip()
        if not line:
            continue
        if line.startswith("## "):
            sections.append(line[3:].strip())
            continue
        if line.startswith(PREFIX):
            if sections != ["Scope"] or line[len(PREFIX):] not in EVIDENCE or "evidence" in seen:
                return "Keep one evidence label under Scope."
            seen.add("evidence")
        elif line in original:
            return "Replace every template prompt with your own observations."
        elif sections:
            seen.add(sections[-1])
    if fence:
        return "Close the fenced code example."
    if tuple(sections) != SECTIONS:
        return "Keep all five section headings in the template order."
    if "evidence" not in seen:
        return "Include the evidence label under Scope."
    for heading in SECTIONS:
        if heading not in seen:
            return "Add a short explanation under " + heading + "."
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    new = commands.add_parser("new")
    new.add_argument("path", type=Path)
    new.add_argument("--evidence", choices=EVIDENCE, required=True)
    commands.add_parser("check").add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "new":
            publish_text(args.path, draft(args.evidence))
            print("Draft created. Replace the prompts and review your evidence label.")
            return 0
        with args.path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError("oversized recipe")
        error = check(raw.decode("utf-8-sig"))
    except (OSError, ValueError):
        print("Use a readable UTF-8 recipe up to 64 KiB or a new writable filename.",
              file=sys.stderr)
        return 2
    if error:
        print(error, file=sys.stderr)
        return 1
    print("Outline complete. Review the evidence, reproduction steps and privacy before sharing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
