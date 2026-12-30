"""Render sanitized benchmark JSON as a self-contained performance report."""
import argparse
import math
from collections import Counter
from html import escape
from pathlib import Path
from string import Template
import sys

from benchmark import read_benchmark
from compare_performance import compare, ERRORS
from inventory_load import PROFILES
from resource_monitor import summary
from testkit import publish_text


TEMPLATE = Path(__file__).with_name("performance.html")


def duration(value):
    if value is None:
        return "N/A"
    for scale, unit in [(1, "s"), (1e3, "ms"), (1e6, "µs"), (1e9, "ns")]:
        if value * scale >= 1 or unit == "ns":
            return f"{value * scale:,.3f} {unit}"


def number(value, spec=",.0f", suffix=""):
    return "N/A" if value is None else format(value, spec) + suffix


def percent(value):
    return number(value, ".1%")


def load_reports(paths, profile):
    if len(paths) > 50 or len({path.resolve() for path in paths}) != len(paths):
        raise ValueError("duplicate or excessive inputs")
    reports = [read_benchmark(p) for p in paths]
    first = reports[0]["plan"]
    if profile:
        sizes = PROFILES[profile]
        if len(reports) != len(sizes) or first["mode"] != "inventory":
            raise ValueError("incomplete profile")
        for i, (report, size) in enumerate(zip(reports, sizes), 1):
            expected = dict(first, units=size, case_id=f"inventory-v1-{profile}-{i:02d}")
            if report["plan"] != expected:
                raise ValueError("incorrect profile order or settings")
    elif len(reports) > 1:
        for report in reports[1:]:
            compare(reports[0], report)
    return reports


def distribution(report):
    """Ten equal-width bins over the latest measured batch latencies."""
    field = "work_ns" if report["plan"]["mode"] == "inventory" else "elapsed_ns"
    values = [r[field] for r in report["samples"]]
    low, high = min(values), max(values)
    counts = [0] * (10 if high > low else 1)
    for ns in values:
        index = min(9, (ns - low) * 10 // max(1, high - low))
        counts[index] += 1
    return bars(counts, [str(n) for n in counts], "indigo", duration(low/1e9), duration(high/1e9))


def bars(values, labels, color, left, right):
    scale = max(values) or 1
    columns = "".join(f'<div><small>{label}</small><i style="height:{v/scale:.4%}"></i></div>'
                      for v, label in zip(values, labels))
    return (f'<div class="bars {color}">{columns}</div>'
            f'<div class="axis"><span>{left}</span><span>{right}</span></div>')


def trend(reports, profile):
    if len(reports) == 1:
        report = reports[0]
        field = "work_ns" if report["plan"]["mode"] == "inventory" else "elapsed_ns"
        samples = [r[field]/1e9 for r in report["samples"]]
        width = (len(samples) + 23) // 24
        values = [max(samples[i:i+width]) for i in range(0, len(samples), width)]
        label = "Attempt time" if width == 1 else f"Peak per {width} consecutive attempts"
        left, right = "First", "Last"
    else:
        values = [r["statistics"]["median_s"] for r in reports]
        label = "Median by workload stage" if profile else "Median by run"
        left, right = ("Stage 1", f"Stage {len(values)}") if profile else ("Baseline", "Latest")
    labels = [str(i+1) if len(values) <= 10 else "" for i in range(len(values))]
    return label, bars(values, labels, "teal", left, right), duration(max(values))


def table(reports, profile):
    header = ["Stage" if profile else "Run", "Units", "Median", "P95", "Units/s", "CV",
              "CPU time", "CPU %", "Peak KiB", "Δ KiB"]
    rows = []
    for i, report in enumerate(reports, 1):
        stats = report["statistics"]
        usage = summary(report) or {}
        values = [i, number(report["plan"]["units"]), duration(stats["median_s"]),
                  duration(stats["p95_s"]), number(stats["units_per_second"], ",.2f"),
                  percent(stats["cv"]), duration(usage.get("cpu_seconds")),
                  number(usage.get("cpu_percent"), ".1f", "%"), number(usage.get("peak_kib")),
                  number(usage.get("peak_change_kib"), "+,d")]
        rows.append("<tr>" + "".join(f"<td>{v}</td>" for v in values) + "</tr>")
    return ('<div class="scroll" tabindex="0" role="region" aria-label="Performance data">'
            '<table><thead><tr>' + "".join(f'<th scope="col">{h}</th>' for h in header)
            + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")


def render(reports, profile=None, threshold=10):
    last = reports[-1]
    plan = last["plan"]
    mode = plan["mode"]
    title = f"Inventory · {profile}" if profile else plan["case_id"] or "Command benchmark"
    clock = {"inventory": "Checked inventory loop", "bazel": "Bazel end to end",
             "command": "Whole command"}[mode]
    label = f'{clock} · {plan["runs"]} measured · {plan["warmup"]} warmups per run'
    if plan["warmup"] == 1:
        label = label.replace("1 warmups", "1 warmup")
    quality = "Observed"
    detail = "Warmups are excluded. Percentiles below their sample minimum are unavailable."
    if profile:
        detail = "Stages run in order. Compare equal input sizes across equivalent profiles only."
    elif len(reports) > 1:
        verdict = compare(reports[0], last, threshold=threshold)
        quality = verdict["result"].capitalize()
        detail = (f'First to last median {verdict["change_percent"]:+.2f}% · '
                  f'{threshold:g}% budget. ' + ", ".join(verdict["warnings"]))
    elif last["statistics"] is None:
        quality = "Unsuccessful"
        counts = Counter(r["status"] for r in last["warmups"] + last["samples"])
        detail = "Statistics withheld. Including warmups: " + ", ".join(
            f"{v} {k}" for k, v in sorted(counts.items()))
    if any(r["statistics"] is None for r in reports[:-1]) or (profile and not last["statistics"]):
        raise ValueError("incomplete history")
    tone = {"Regression": "bad", "Unsuccessful": "bad", "Inconclusive": "warn"}.get(quality, "")
    body = ""
    markdown = f"### Performance · {title}\n\n{label}\n\n**{quality}** · {detail}\n"
    stats = last["statistics"]
    if stats:
        values = [("Median", duration(stats["median_s"])), ("P95", duration(stats["p95_s"])),
                  ("Units / second", number(stats["units_per_second"], ",.2f")),
                  ("Variation", percent(stats["cv"]))]
        heading, chart, peak = trend(reports, profile)
        cards = "".join(f"<div><span>{k}</span><strong>{v}</strong></div>" for k, v in values)
        markdown += "\n" + " · ".join(f"{k} {v}" for k, v in values) + "\n"
        resources = {"linux-wait4": "Linux child CPU and peak RSS",
                     "unavailable": "Resource counters unavailable on this host"}.get(
                         plan.get("resource_mode"), "Resource collection off")
        body = f"""
<section><h2>Latest measurements · {plan['units']:,} units</h2><div class="cards">{cards}</div>
<p>Min {duration(stats['min_s'])} · Mean {duration(stats['mean_s'])} · Max {duration(stats['max_s'])}
 · P90 {duration(stats['p90_s'])} · P99 {duration(stats['p99_s'])} ·
 Standard deviation {duration(stats['stdev_s'])}</p></section>
<div class="charts">
<section><h2>{heading}</h2><p>Zero to {peak} · chronological</p>{chart}</section>
<section><h2>Latest latency distribution</h2><p>Counts by equal time interval</p>{distribution(last)}</section>
</div>
<section><h2>Measurements in order</h2>{table(reports, profile)}
<p>{resources}. CPU % uses whole-process time. Δ KiB is last minus first measured peak within each run.
CV is standard deviation divided by mean. N/A means unavailable.</p></section>"""
    page = Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        title=escape(title), label=label, quality=quality, detail=escape(detail), tone=tone, body=body)
    return page, markdown


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+", help="one report or chronological series")
    parser.add_argument("--profile", choices=PROFILES, help="complete inventory profile in stage order")
    parser.add_argument("--threshold", type=float, default=10)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, help="new Markdown job summary")
    args = parser.parse_args(argv)
    if not math.isfinite(args.threshold) or args.threshold < 0:
        parser.error("use a nonnegative finite threshold")
    if args.output.suffix.lower() != ".html":
        parser.error("choose an HTML output")
    try:
        for file in (args.output, args.summary):
            if file and (file.is_symlink() or file.exists() or not file.parent.is_dir()):
                raise ValueError("invalid destination")
        if args.summary and args.output.resolve() == args.summary.resolve():
            raise ValueError("duplicate destination")
        page, markdown = render(load_reports(args.reports, args.profile), args.profile, args.threshold)
        if args.summary:
            publish_text(args.summary, markdown)
        publish_text(args.output, page)
    except ERRORS:
        parser.error("check reports, order, compatible plans and new output destinations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
