"""A self-contained HTML review of validated compiler lab results."""
from html import escape
from pathlib import Path
from string import Template

import compatibility as env
from compatibility_reports import changes, validate
import diagnostic_testing as diag
import metamorphic as meta
import proof_regression as proof

TEMPLATE = Path(__file__).with_name("compatibility.html")
TITLES = ("Diagnostics", "Proofs", "Execution modes", "Relations")


def text(value):
    return escape(str(value) if value is not None else "Unknown")


def table(headings, rows):
    head = "".join(f'<th scope="col">{text(k)}</th>' for k in headings)
    body = []
    for ok, cells in rows:
        mark = "good" if ok else "review"
        row = "".join(f"<td>{text(v)}</td>" for v in cells[1:])
        status = "Matched" if ok else "Review"
        body.append(f'<tr class="{mark}"><th scope="row">{text(cells[0])}</th>{row}'
                    f'<td><span>{status}</span></td></tr>')
    return ('<div class="scroll" tabindex="0"><table><thead><tr>' + head
            + '<th scope="col">Result</th></tr></thead><tbody>' + "".join(body)
            + "</tbody></table></div>")


def comparison(data, before):
    if before is None:
        return "<p>No baseline supplied. This review covers one environment.</p>", True
    validate(before)
    delta = env.compare(before["environment"], data["environment"])
    fields = delta["changed"] + delta["missing"]
    html = "<h3>Baseline comparison</h3><p>Environment status · " + text(delta["status"]) + "</p>"
    if fields:
        html += table(("Field", "Earlier", "Current"), [
            (False, (k, before["environment"][k], data["environment"][k])) for k in fields])
    differences = changes(before, data)
    html += "<ul>"
    for key, diff in differences.items():
        label = ("Different inputs. Compare separately." if diff is None else
                 "Changed observations · " + ", ".join(diff) if diff else "Same observations")
        html += f"<li><strong>{text(key.capitalize())}</strong> · {text(label)}</li>"
    html += "</ul><p>Differences need investigation. These reports cannot establish their cause.</p>"
    return html, not fields and all(items == [] for items in differences.values())


def render(data, before=None, demo=False):
    validate(data)
    snap = data["environment"]
    modes = data["differential"]
    relations = data["relations"]
    diagnostic_rows = [(diag.matched(r), (r["case"], r["control"], r["invalid"], r["repair"]))
                       for r in data["diagnostics"]["cases"]]
    proof_rows = [(proof.matched(r), (r["case"], proof.SCENARIOS[r["case"]][-1],
                                     r["proof"], r["runtime"]))
                  for r in data["proofs"]["cases"]]
    mode_rows = [(r["outcome"] == "match", (r["case"], r["mode"], r["expected"],
                                             r["actual"], r["outcome"])) for r in modes["cases"]]
    relation_rows = [(relations["failures"][k] == 0, (k, relations["count"],
                                                       relations["failures"][k]))
                     for k in meta.RELATIONS]
    summary = ""
    total = 0
    for i, rows in enumerate([diagnostic_rows, proof_rows, mode_rows, relation_rows]):
        count = sum(ok for ok, _ in rows)
        total += len(rows) - count
        state = "good" if count == len(rows) else "review"
        summary += (f'<a href="#lab{i}" class="{state}">{TITLES[i]}'
                    f'<strong>{count} <small>/ {len(rows)}</small></strong>matched</a>')
    comparison_html, comparable = comparison(data, before)
    missing = env.compare(snap, snap)["missing"]
    identity = (f'<dl><dt>Source declaration</dt><dd>{text(snap["revision"])}</dd>'
                f'<dt>Compiler SHA-256</dt><dd>{text(snap["compiler_sha256"])}</dd>'
                f'<dt>Host</dt><dd>{text(snap["os"])} · {text(snap["arch"])} · Bazel {text(snap["bazel"])}</dd>'
                f'<dt>Declared reference</dt><dd>{text(snap["target"])} · {text(snap["dialect"])} · '
                f'{text(snap["verification"])} · {text(snap["mode"])}</dd>'
                f'<dt>Advertised steps</dt><dd>{text(", ".join(snap["steps"] or []) or None)}</dd></dl>')
    if missing:
        identity += "<p>Missing evidence · " + text(", ".join(missing)) + "</p>"
    replay = "Seed " + str(relations["seed"]) if relations["seed"] is not None else (
        "Replay " + str(relations["replay"]))
    witness = relations["witness"]
    note = f'<p>{text(replay)} · Mutation {text(relations["mutant"] or "off")}</p>'
    if witness:
        prefix = "--mutant " + relations["mutant"] + " " if relations["mutant"] else ""
        a, b = witness["reduced"]
        note += (f'<aside><strong>First violation · {text(", ".join(witness["violations"]))}</strong>'
                 f'<p>Pair {witness["index"] + 1} reduced from {text(witness["original"])} to '
                 f'{text(witness["reduced"])} in {witness["trials"]} candidate trials.</p>'
                 f'<code>python3 metamorphic.py --workspace "$RATTLE_DIR" {text(prefix)}'
                 f'--replay {a} {b} --output replay.json</code></aside>')
    ok = not (total or missing or modes["mutant"] or relations["mutant"]) and comparable
    label = "Synthetic exercise · No compiler run" if demo else "Collected reports · Verify origin"
    headline = ("Investigate the packing defect" if demo else "All expectations matched"
                if ok else "Review the evidence")
    subtitle = ("Five execution modes agree on a wrong answer. Find the reduced input that exposes it."
                if demo else f"{total} rows need review. Check the environment and input settings too."
                if not ok else "All four groups matched their expected behavior, including deliberate failures.")
    return Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        label=label, headline=headline, subtitle=subtitle, cards=summary, comparison=comparison_html,
        identity=identity, diagnostics=table(("Case", "Control", "Invalid", "Repair"), diagnostic_rows),
        proofs=table(("Case", "Expected proof", "Observed proof", "Runtime"), proof_rows),
        mutant="Packing defect enabled" if modes["mutant"] else "No injected defect",
        modes=table(("Program", "Mode", "Model", "Return", "Observation"), mode_rows),
        witness=note, relations=table(("Relation", "Pairs", "Violations"), relation_rows)), ok
