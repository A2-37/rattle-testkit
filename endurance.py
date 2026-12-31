"""Observe a single long-lived, four-worker Rattle process on Linux."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from concurrency import rows
from testkit import publish_text


PROFILES = {"smoke": 30, "short": 300, "extended": 1800, "soak": 7200}


def resources(pid):
    try:
        # comm may contain spaces or parentheses. Field 3 follows the last ')'.
        fields = (Path("/proc") / str(pid) / "stat").read_bytes().rsplit(b") ", 1)[1].split()
        cpu = (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
        rss = int(fields[21]) * os.sysconf("SC_PAGE_SIZE") // 1024
        if rss > 0 and cpu >= 0:
            return cpu, rss
    except (IndexError, OSError, ValueError):
        pass
    return None, None


def progress(raw, seconds, workers=None):
    if workers is None:
        workers = [[0, 0, 0] for _ in range(4)]
    for worker, tick, count, errors in rows(raw, 4):
        if worker >= 4:
            raise ValueError("invalid worker")
        last, old, failed = workers[worker]
        if (not last < tick <= seconds + 60 or last >= seconds or count <= old
                or count % 1000 or not 0 <= errors - failed <= count - old):
            raise ValueError("invalid worker progress")
        workers[worker] = [tick, count, errors]
    return workers


def summarize(samples):
    rates = [s["requests_per_s"] for s in samples if s["interval_s"] >= .9]
    width = len(rates) // 4
    shift = None
    if width and sum(rates[:width]):
        shift = 100 * (sum(rates[-width:]) / sum(rates[:width]) - 1)
    peaks = [s["rss_kib"] for s in samples if s["rss_kib"] is not None]
    return dict(throughput_change_pct=shift, rss_change_kib=peaks[-1] - peaks[0]
                if len(peaks) > 1 else None, sampled_peak_kib=max(peaks) if peaks else None)


def assess(samples):
    """Summarize observed controller intervals without extrapolating missing data."""
    counters = [s for s in samples if s["cpu_s"] is not None]
    cpu = None
    if len(counters) > 1:
        first, last = counters[0], counters[-1]
        cpu = 100 * (last["cpu_s"] - first["cpu_s"]) / (last["at_s"] - first["at_s"])
    rss = [s["rss_kib"] for s in samples]
    rising = any(all(x is not None and y is not None and y > x
                     for x, y in zip(rss[i:i+3], rss[i+1:i+4]))
                 for i in range(len(rss) - 3))
    completed = sum(samples[-1]["workers"]) if samples else 0
    errors = samples[-1]["errors"] if samples else 0
    quiet = sum(any(now == old for now, old in zip(right["workers"], left["workers"]))
                for left, right in zip(samples, samples[1:]) if right["interval_s"] >= 4)
    return dict(operations=completed, errors=errors, error_pct=100 * errors / completed if completed else None,
                mean_cpu_pct=cpu, intervals_with_quiet_worker=quiet, investigate_rss=rising)


def monitor(command, seconds):
    samples = []
    previous = [0] * 4
    totals = [[0, 0, 0] for _ in range(4)]
    # The trusted driver emits at most four short lines per second.
    with tempfile.TemporaryDirectory() as folder:
        events = Path(folder) / "events"
        with events.open("wb") as out, events.open("rb") as reader:
            child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out,
                                     stderr=subprocess.DEVNULL)
            start = last = time.monotonic()
            limit = start + seconds + 60
            code = None
            partial = b""
            try:
                while True:
                    remaining = limit - time.monotonic()
                    if remaining <= 0:
                        break
                    try:
                        code = child.wait(timeout=min(5, remaining))
                    except subprocess.TimeoutExpired:
                        pass
                    now = time.monotonic()
                    cpu, rss = resources(child.pid) if code is None else (None, None)
                    block = partial + reader.read(65537)
                    if len(block) > 65536:
                        raise ValueError("excess progress data")
                    cut = block.rfind(b"\n") + 1
                    partial = block[cut:]
                    if len(partial) > 128:
                        raise ValueError("invalid line")
                    progress(block[:cut], seconds, totals)
                    counts = [w[1] for w in totals]
                    interval = now - last
                    if code is None or counts != previous:
                        samples.append(dict(at_s=now-start, interval_s=interval, cpu_s=cpu,
                                            rss_kib=rss, workers=counts,
                                            requests_per_s=(sum(counts)-sum(previous))/interval,
                                            errors=sum(w[2] for w in totals)))
                    previous, last = counts, now
                    if code is not None:
                        break
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait()
    status = "pass"
    if code is None:
        status = "process_timeout"
    elif code:
        status = "driver_failure"
    elif partial or any(w[0] < seconds for w in totals) or last - start < seconds:
        status = "incomplete"
    elif any(w[2] for w in totals):
        status = "wrong_answer"
    return dict(schema="endurance-v1", seconds=seconds, status=status, exit_code=code,
                samples=samples, summary=summarize(samples) if status == "pass" else None)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--driver", type=Path, required=True)
    parser.add_argument("--profile", choices=PROFILES, default="smoke")
    parser.add_argument("--json-report", type=Path, required=True)
    args = parser.parse_args(argv)
    if not sys.platform.startswith("linux"):
        parser.error("requires Linux or WSL2")
    path = args.json_report
    if path.exists() or path.is_symlink() or not path.parent.is_dir():
        parser.error("choose a new report in an existing directory")
    try:
        seconds = PROFILES[args.profile]
        report = monitor([str(args.driver.resolve(strict=True)), str(seconds)], seconds)
        publish_text(path, json.dumps(report, indent=2) + "\n")
    except (OSError, RuntimeError, ValueError):
        parser.error("check trusted driver, progress records and report path")
    print(args.profile, report["status"], len(report["samples"]), "samples")
    print(json.dumps(assess(report["samples"]), allow_nan=False))
    return int(report["status"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
