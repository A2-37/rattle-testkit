"""Render reviewed reliability evidence as a standalone, offline HTML report."""
import argparse
from html import escape
from pathlib import Path
from string import Template

from endurance import PROFILES, assess
from performance_dashboard import duration, number
from reliability_reports import read, require
from testkit import publish_text


def label(text):
    return escape(text.replace("_", " "))


def badge(text, healthy):
    color = "good" if healthy else "warn"
    return f'<span class="{color}">{label(text)}</span>'


def table(headers, rows):
    head = "".join(f'<th scope="col">{h}</th>' for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in rows)
    return (f'<div class="scroll" tabindex="0"><table><thead><tr>{head}</tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


def details(title, html):
    return f"<details><summary>{title}</summary>{html}</details>"


def metrics(*pairs):
    return '<div class="metrics">' + "".join(
        f'<div class="metric">{title}<b>{value}</b></div>' for title, value in pairs) + "</div>"


def speed(row):
    return (row["statistics"] or {}).get("requests_per_s")


def workers(data, baseline):
    batches = data["batches"]
    if baseline:
        for key in ("schema", "requests", "runs", "levels", "seed", "timeout_s"):
            require(data[key] == baseline[key])
        require(all(speed(r) for r in baseline["batches"] + batches))
    maximum = max(speed(r) or 0 for r in batches)
    out = metrics(("Requests per trial", data["requests"]), ("Seed", data["seed"]),
                  ("Trials observed", f'{len(batches)} / {len(data["levels"]) * data["runs"]}'),
                  ("Passed", sum(r["status"] == "pass" for r in batches)))
    out += "<p>Rates include process startup. Percentiles time individual operations inside the workers.</p>"
    heads = ["Workers / trial", "Outcome", "Relative rate", "Requests/s", "P50", "P95", "P99"]
    if baseline:
        heads += ["Baseline/s", "Change"]
        out += ("<p>Change compares matching trials. Positive means higher throughput. "
                "Check the same host, workload, tools and load before attributing a difference.</p>")
    rows, breakdown = [], []
    for i, b in enumerate(batches):
        name = f'{b["worker_count"]} / {b["trial"]}'
        rate = speed(b)
        width = 100 * rate / maximum if rate else 0
        stats = b["statistics"] or {}
        row = [name, badge(b["status"], b["status"] == "pass"),
               f'<div class="bar"><span style="width:{width:.2f}%"></span></div>',
               number(rate, ",.1f")]
        row.extend(duration(stats.get(k)) for k in ("median_s", "p95_s", "p99_s"))
        if baseline:
            old = speed(baseline["batches"][i])
            row.extend((number(old, ",.1f"), f"{rate / old - 1:+.1%}"))
        rows.append(row)
        for w in b["workers"] or []:
            breakdown.append([name, w["id"], w["completed"], w["failed"]])
    return out + table(heads, rows) + details(
        "Per-worker outcomes", table(["Workers / trial", "Worker ID", "Completed", "Wrong answers"], breakdown))


def shop(data, _):
    rows, grants = [], []
    for i, r in enumerate(data["records"], 1):
        name = f'{i} · {label(r["scenario"])}'
        problems = ", ".join(map(label, r.get("violations", []))) or "—"
        row = [name, badge(r["status"], r["status"] == "pass")]
        row += [r.get(k, "N/A") for k in ("accepted", "rejected", "remaining", "distinct", "sold_counter")]
        row.extend([problems, "Yes" if r["matched"] else "No"])
        rows.append(row)
        for worker, value in enumerate(r.get("by_worker", [])):
            grants.append([name, worker, value])
    out = metrics(("Workers", data["workers"]), ("Opening stock", 10), ("Requests per stage", 100),
                  ("Expected observations", sum(r["matched"] for r in data["records"])))
    out += ("<p>Each stage starts fresh. A deliberate violation can match the exercise. "
            "Check the balance and unique grants, even when the sales counter looks correct.</p>")
    return out + table(["Scenario", "Outcome", "Granted", "Refused", "Left", "Unique",
                        "Counter", "Violations", "Matched?"], rows) + details(
                            "Grants by worker", table(["Stage", "Worker ID", "Granted"], grants))


def timeline(data, _):
    rows = []
    for e in data["events"]:
        value = e["value"]
        if e["event"] == "wait":
            value = f"Waiting for worker {value}"
        rows.append([duration(e["at_s"]), e["worker"], e["event"], value if value is not None else "—"])
    out = metrics(("Scenario", label(data["scenario"])),
                  ("Outcome", badge(data["status"], data["status"] == "pass")),
                  ("Elapsed", duration(data["elapsed_s"])), ("Progress counts", " / ".join(map(str, data["counts"]))))
    out += (f'<p>Idle limit {data["idle_s"]} s · Worker limit {data["worker_limit_s"]} s · '
            f'Process limit {data["timeout_s"]} s. Events use the parent observation clock.</p>')
    return out + table(["Observed at", "Worker", "Event", "Value"], rows)


def faults(data, _):
    out = f'<p>Up to {data["attempts"]} deliveries per scenario. Stock starts at 20. Each step shows elapsed time and the before and after balance.</p>'
    for r in data["records"]:
        out += f'<h3>{label(r["scenario"])} &nbsp; {badge(r["status"], r["matched"])}</h3>'
        steps = [f'<span>{e["attempt"]} · {duration(e["at_ns"] / 1e9)} · {label(e["event"])} '
                 f'· {e["before"]} → {e["after"]}</span>' for e in r["events"]]
        out += '<div class="steps">' + " → ".join(steps) + "</div>"
    return out + "<p>Green means the expected fault plan matched. A refusal can be the expected result.</p>"


def chart(title, pairs):
    series = [(x, v) for x, v in pairs if v is not None]
    if not series:
        return f"<figure><figcaption>{title}</figcaption>N/A</figure>"
    lo, hi = min(v for _, v in series), max(v for _, v in series)
    end = max(x for x, _ in pairs)
    lines = []
    path = []
    for x, value in pairs:
        if value is None:
            if path:
                lines.append(" ".join(path))
            path = []
            continue
        y = 50 if hi == lo else 96 - 92 * (value - lo) / (hi - lo)
        path.append(f"{400*x/end:.2f},{y:.2f}")
    if path:
        lines.append(" ".join(path))
    curves = "".join(f'<polyline fill="none" stroke="#117467" stroke-width="2" points="{line}"/>'
                     for line in lines)
    return (f'<figure><figcaption>{title} · {lo:,.2f} to {hi:,.2f}</figcaption>'
            f'<svg aria-hidden="true" viewBox="0 0 400 100" preserveAspectRatio="none">{curves}</svg>'
            f'0 to {end:,.1f} seconds</figure>')


def soak(data, _):
    samples = data["samples"]
    info = assess(samples)
    out = metrics(("Requested", f'{data["seconds"]:,} s'), ("Outcome", badge(data["status"], data["status"] == "pass")),
                  ("Orders checked", number(info["operations"])), ("Errors", number(info["errors"])))
    out += metrics(("Mean CPU", number(info["mean_cpu_pct"], ".2f", "%")),
                   ("Sampled peak RSS", number((data["summary"] or {}).get("sampled_peak_kib"), ",.0f", " KiB")),
                   ("Throughput change", number((data["summary"] or {}).get("throughput_change_pct"), "+.2f", "%")),
                   ("Error rate", number(info["error_pct"], ".4f", "%")))
    if info["investigate_rss"]:
        out += '<p class="warn">Investigate four rising memory samples. This alone cannot establish a leak.</p>'
    out += (f'<p>{info["intervals_with_quiet_worker"]} full intervals with a quiet worker. '
            "The rate chart excludes intervals under 0.9 s. Check the raw sample table for partial windows.</p>")
    cpu, rows = [], []
    prior = None
    for s in samples:
        current = s["cpu_s"]
        utilization = None
        if prior is not None and current is not None:
            utilization = (current - prior) * 100 / s["interval_s"]
        prior = current
        cpu.append((s["at_s"], utilization))
        rows.append([duration(s["at_s"]), number(s["requests_per_s"], ",.1f"), number(utilization, ".2f"),
                     number(s["rss_kib"]), *[number(n) for n in s["workers"]], s["errors"]])
    out += '<div class="charts">'
    out += chart("Orders/s", [(s["at_s"], s["requests_per_s"] if s["interval_s"] >= .9 else None) for s in samples])
    out += chart("Resident memory (KiB)", [(s["at_s"], s["rss_kib"]) for s in samples])
    out += chart("CPU (%)", cpu) + "</div>"
    return out + details("Samples and cumulative work by thread", table(
        ["At", "Orders/s", "CPU %", "RSS KiB", "W0", "W1", "W2", "W3", "Errors"], rows))


VIEWS = {"workers-v1": ("Worker scaling", workers), "reservations-v1": ("Inventory integrity", shop),
         "faults-v1": ("Recovery timeline", faults), "progress-v1": ("Worker progress", timeline),
         "endurance-v1": ("Endurance", soak)}


def reproduce(data, demo):
    if demo:
        return "python3 reliability_lab.py --demo --output another-review"
    schema = data["schema"]
    if schema == "workers-v1":
        levels = " ".join(map(str, data["levels"]))
        cmd = (f'concurrency.py --driver "$BIN/workers/workers" --workers {levels} '
               f'--runs {data["runs"]} --requests {data["requests"]} --seed {data["seed"]} '
               f'--timeout {data["timeout_s"]}')
    elif schema == "progress-v1":
        cmd = (f'watchdog.py --driver "$BIN/waitgraph/waitgraph" --scenario {data["scenario"]} '
               f'--idle {data["idle_s"]} --worker-timeout {data["worker_limit_s"]} '
               f'--timeout {data["timeout_s"]}')
    elif schema == "endurance-v1":
        profile = next(name for name, seconds in PROFILES.items() if seconds == data["seconds"])
        cmd = f'endurance.py --driver "$BIN/soak/soak" --profile {profile}'
    else:
        plan = "lab" if data["lab"] else data["records"][0]["scenario"]
        if schema == "reservations-v1":
            cmd = f'reliability.py --driver "$BIN/reservations/reservations" --workers {data["workers"]}'
        else:
            cmd = f'fault_injection.py --driver "$BIN/recovery/recovery" --attempts {data["attempts"]}'
        cmd += " --scenario " + plan
    return "python3 " + cmd + ' --json-report "$LAB/new.json"'


def render(paths, baseline=None):
    all_paths = paths + ([baseline] if baseline else [])
    require(1 <= len(paths) <= 20)
    require(all(p.is_file() and not any(p.samefile(q) for q in all_paths[:i])
                for i, p in enumerate(all_paths)))
    require(sum(p.stat().st_size for p in all_paths) <= 12000000)
    reports = [read(path) for path in paths]
    demo = reports[0][1]
    require(all(flag == demo for _, flag in reports))
    before = None
    if baseline:
        before, flag = read(baseline)
        require(flag == demo and before["schema"] == "workers-v1")
        require(sum(r["schema"] == "workers-v1" for r, _ in reports) == 1)
    links, panels = [], []
    for n, (report, _) in enumerate(reports, 1):
        title, view = VIEWS[report["schema"]]
        if report["schema"] == "progress-v1":
            title += " · " + label(report["scenario"])
        links.append(f'<a href="#report-{n}">{n:02} {title}</a>')
        intro = ("Use a fresh output folder. The offline example uses illustrative timings." if demo else
                 "Use a prepared disposable build. Set BIN to its bazel-bin/examples and LAB to a fresh "
                 "output directory. Check timeout settings against your notes. Timings and schedules vary.")
        replay = details("Reproduce the exercise", f'<p>{intro}</p><code>{escape(reproduce(report, demo))}</code>')
        panels.append(f'<section id="report-{n}"><small>Report {n:02} / {len(reports):02}</small>'
                      f'<h2>{title}</h2>{view(report, before)}{replay}</section>')
    template = Path(__file__).with_name("reliability.html").read_text(encoding="utf-8")
    return Template(template).substitute(
        source="Simulation" if demo else "Driver reports",
        context=("Python exercise with simulated outcomes. No live Rattle evidence." if demo else
                 "Check the supplied driver and host separately. Reports cannot certify their own origin."),
        links="".join(links), panels="".join(panels))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--baseline", type=Path, help="comparable worker report")
    parser.add_argument("--output", "-o", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        publish_text(args.output, render(args.reports, args.baseline))
    except (OSError, ValueError, KeyError, IndexError, OverflowError, TypeError, RecursionError, RuntimeError):
        parser.error("choose valid compatible reports and a fresh destination")


if __name__ == "__main__":
    main()
